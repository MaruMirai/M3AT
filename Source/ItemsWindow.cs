using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // What an items window lists: a content pack's, a race's or a mod's clothing or gene parts, all of them or only what
    // one pawn has (M3AT look). Opened by the Items buttons in the content packs' Clothing and Gene parts rows
    // (ContentView) and in the Other mods table's Gene parts and Clothes cells (RaceSupport).
    internal sealed class ItemsScope
    {
        public AddOns.AddOn pack;   // a content pack's
        public ThingDef race;       // a race's (its add-ons, its mod's genes and apparel)
        public ModContentPack mod;  // a mod's with no race of its own
        public Pawn pawn;           // only what this pawn has, if set
        public bool clothing;       // clothing, else gene parts
        public bool armour;         // a pack's clothing: its armour and helmets row's, else its clothing row's

        public string Name
        {
            get { return pack != null ? pack.name : race != null ? race.LabelCap.ToString() : mod != null ? mod.Name : "?"; }
        }

        public ModContentPack ModOf
        {
            get { return race != null ? race.modContentPack : mod; }
        }

        public bool Same(ItemsScope o)
        {
            return o != null && o.pack == pack && o.race == race && o.mod == mod && o.pawn == pawn && o.clothing == clothing && o.armour == armour;
        }
    }

    // One window for a pack's, a race's or a mod's clothing or gene parts, a line an item (2026-12-03, on Maru's ask; for a
    // day it also had a detailed tab of a box an item, PackClothesWindow's look, dropped as the lines do it all).
    // Gene parts: a tick an item, ticked drawn, unticked left off (Settings.builtPartsOff), with what M3AT draws it as.
    // Clothing: no tick, as an item is always wanted drawn as something: what it is drawn as now, in the switcher's words
    // and colours, a button naming the garments that opens a menu of the choices (a pack's garment, M3AT's automatic match,
    // any of M3AT's garments), and the paint tick. The choices are the clothing tool's (Settings.clothingChoices), so M3AT
    // look shows the same.
    public class ItemsWindow : Window
    {
        private ItemsScope scope;
        private Vector2 scroll;
        private float viewHeight;

        private const float RowHeight = 28f;

        public override Vector2 InitialSize => new Vector2(680f, 640f);

        internal static void Open(ItemsScope scope)
        {
            ItemsWindow open = Find.WindowStack.WindowOfType<ItemsWindow>();
            if (open != null)
            {
                if (!open.scope.Same(scope))
                {
                    open.scope = scope;
                    open.scroll = Vector2.zero;
                }
                return;
            }
            Find.WindowStack.Add(new ItemsWindow { scope = scope });
        }

        internal static void OpenPackClothes(AddOns.AddOn pack)
        {
            Open(new ItemsScope { pack = pack, clothing = true });
        }

        public ItemsWindow()
        {
            draggable = true;
            resizeable = true;
            doCloseX = true;
            forcePause = false;
            preventCameraMotion = false;
            absorbInputAroundWindow = false;
            closeOnClickedOutside = false;
            onlyOneOfTypeAllowed = true;
        }

        // ---- what is listed

        // The gene parts in scope, from every part the loaded mods could give (WalkFigures.AllBuiltParts): a race's add-ons
        // and its mod's genes; a mod's genes and add-ons; a pack's races' add-ons and its own genes.
        internal static List<WalkFigures.BuiltPart> PartsIn(ItemsScope s)
        {
            // Not those left out as markings (eyes, scars, emblems: PartOutcomes.cs), which M3AT doesn't draw at all.
            IEnumerable<WalkFigures.BuiltPart> all = WalkFigures.AllBuiltParts().Where(p => (p.race != null || p.modPack != null) && !WalkFigures.PartLeftOut(p));
            if (s.race != null)
            {
                all = all.Where(p => p.race == s.race.defName || (p.race == null && p.modPack != null && p.modPack == s.race.modContentPack));
            }
            else if (s.mod != null)
            {
                all = all.Where(p => p.modPack == s.mod);
            }
            else if (s.pack != null)
            {
                all = all.Where(p => (p.race != null && s.pack.races.Contains(p.race))
                    || (p.modPack != null && string.Equals(p.modPack.PackageId, s.pack.packageId, StringComparison.OrdinalIgnoreCase)));
            }
            if (s.pawn != null)
            {
                HashSet<string> has = new HashSet<string>(WalkFigures.BuiltPartsOf(s.pawn).Select(p => p.key));
                all = all.Where(p => has.Contains(p.key));
            }
            return all.ToList();
        }

        // The apparel in scope: a pack's that it has garments for; a race's mod's or a mod's apparel, less any M3AT has a
        // model of its own for (nothing to choose there); with a pawn, only what it wears.
        internal static List<ThingDef> ClothesIn(SkinnedFigure figure, ItemsScope s)
        {
            List<ThingDef> found;
            if (figure == null)
            {
                return new List<ThingDef>();
            }
            if (s.pack != null)
            {
                // The pack's Clothing and Armour rows each open their own (ContentSources.ClothingPartOf).
                ContentPart part = s.armour ? ContentPart.Armour : ContentPart.Clothing;
                found = figure.PackApparel(s.pack.packageId).Where(d => ContentSources.ClothingPartOf(d) == part).ToList();
            }
            else
            {
                ModContentPack mod = s.ModOf;
                found = mod == null ? new List<ThingDef>() : DefDatabase<ThingDef>.AllDefsListForReading
                    .Where(d => d.IsApparel && d.modContentPack == mod && (figure.PackGarmentOf(d) > 0 || figure.GarmentOf(d) <= 0))
                    .OrderBy(d => d.label ?? d.defName, StringComparer.OrdinalIgnoreCase).ToList();
            }
            if (s.pawn != null)
            {
                HashSet<ThingDef> worn = new HashSet<ThingDef>(s.pawn.apparel != null ? s.pawn.apparel.WornApparel.Select(a => a.def) : Enumerable.Empty<ThingDef>());
                found = found.Where(worn.Contains).ToList();
            }
            return found;
        }

        // The apparel listed, kept until the packs change (a mod's is found by going through every def).
        private List<ThingDef> clothes;
        private ItemsScope clothesScope;
        private int clothesVersion = -1;
        private bool clothesTuned;

        private List<ThingDef> Clothes(SkinnedFigure figure)
        {
            bool changed = clothesScope != scope || clothesVersion != AddOns.Version;
            if (clothes == null || changed || scope.pawn != null)
            {
                clothes = ClothesIn(figure, scope);
            }
            if (changed)
            {
                clothesScope = scope;
                clothesVersion = AddOns.Version;
                // A list with any tuned item (named in a garment's stands_for line, or its built hat checked) is tuned as
                // a whole: every automatic match in it says Automatched (tuned) and every built hat Autogenerated (tuned),
                // not item by item (Maru, 2026-12-03, 2026-12-10). Judged on the whole list, not only what a pawn wears
                // (M3AT look), once per scope.
                List<ThingDef> whole = scope.pawn == null ? clothes : ClothesIn(figure, new ItemsScope { pack = scope.pack, race = scope.race, mod = scope.mod, clothing = true, armour = scope.armour });
                clothesTuned = WalkFigures.ClothesTuned(whole);
            }
            return clothes;
        }

        // ---- the window

        public override void DoWindowContents(Rect inRect)
        {
            SkinnedFigure figure = WalkFigures.SkinForAddOns;
            Text.Font = GameFont.Medium;
            string title = (scope.clothing ? scope.pack != null && scope.armour ? "M3AT_PackArmourTitle" : "M3AT_PackClothesTitle" : "M3AT_ItemsTitleParts").Translate(scope.Name);
            if (scope.pawn != null)
            {
                title += " (" + scope.pawn.LabelShortCap + ")";
            }
            Widgets.Label(new Rect(inRect.x, inRect.y, inRect.width, 34f), Fit(title, inRect.width - 30f));
            Text.Font = GameFont.Small;
            if (figure == null)
            {
                return;
            }
            float y = inRect.y + 38f;

            Text.Font = GameFont.Tiny;
            GUI.color = Color.gray;
            // A pack's own gene parts (its races' ears and tail, its gene part garments), each the pack's or M3AT's, then
            // the parts M3AT builds or matches for its races, each to turn off.
            List<PackPart> packParts = !scope.clothing && scope.pack != null ? PackParts(figure) : null;
            bool packRadios = scope.pack != null && (scope.clothing || packParts.Count > 0);
            string intro = scope.clothing ? (string)(scope.pack != null ? "M3AT_ItemsIntroPackClothes" : "M3AT_ItemsIntroModClothes").Translate()
                : packParts != null && packParts.Count > 0 ? (string)"M3AT_ItemsIntroPackParts".Translate() : (string)"M3AT_BuiltPartsIntro".Translate();
            List<WalkFigures.BuiltPart> parts = scope.clothing ? null : PartsIn(scope);
            if (!scope.clothing && !WalkFigures.RacePartsOn && parts.Any(p => !p.model))
            {
                intro += "\n" + "M3AT_BuiltPartsOptionOff".Translate();
            }
            float introHeight = Text.CalcHeight(intro, inRect.width);
            Widgets.Label(new Rect(inRect.x, y, inRect.width, introHeight), intro);
            GUI.color = Color.white;
            Text.Font = GameFont.Small;
            y += introHeight + 6f;

            List<ThingDef> defs = scope.clothing ? Clothes(figure) : null;
            int packCount = packParts != null ? packParts.Count : 0;
            // Between a pack's own parts and those M3AT builds, a line saying what follows.
            int split = packCount > 0 && parts.Count > 0 ? 1 : 0;
            int count = scope.clothing ? defs.Count : packCount + split + parts.Count;
            if (count == 0)
            {
                Widgets.Label(new Rect(inRect.x, y, inRect.width, 30f), "M3AT_ItemsNone".Translate());
                return;
            }

            // Every item at once (a pack's: a row of radios, as the content packs' Every part), then the columns' heads.
            Rect heads = new Rect(inRect.x, y, inRect.width - 16f, RowHeight);
            Rect columns = new Rect(inRect.x, y, inRect.width - 16f, Text.LineHeightOf(GameFont.Tiny) + 2f);
            if (packRadios)
            {
                // The columns' heads first, over the radios they name.
                if (scope.clothing)
                {
                    ClothesColumnHeads(columns, true);
                }
                else
                {
                    PackPartColumnHeads(columns);
                }
                heads.y = columns.yMax + 2f;
                if (scope.clothing)
                {
                    EveryPackItem(figure, defs, heads);
                }
                else
                {
                    EveryPackPart(packParts, heads);
                }
                y = heads.yMax + 3f;
            }
            else
            {
                if (scope.clothing)
                {
                    ClothesHeads(figure, defs, heads);
                }
                else
                {
                    EveryPart(parts, heads);
                }
                y = heads.yMax + 4f;
                // The columns' heads, over the rows' own columns (2026-12-03, on Maru's ask).
                columns.y = y;
                if (scope.clothing)
                {
                    ClothesColumnHeads(columns, false);
                }
                else
                {
                    PartColumnHeads(columns, scope.race == null && scope.mod == null);
                }
                y = columns.yMax + 3f;
            }
            Widgets.DrawLineHorizontal(inRect.x, y - 2f, inRect.width - 16f, new Color(1f, 1f, 1f, 0.2f));

            Rect outer = new Rect(inRect.x, y, inRect.width, inRect.yMax - y);
            Rect view = new Rect(0f, 0f, outer.width - 16f, Mathf.Max(viewHeight, outer.height));
            Widgets.BeginScrollView(outer, ref scroll, view);
            // Only the rows in sight are drawn: a mod's list can be hundreds long (GrimWorld's apparel).
            float top = scroll.y - RowHeight, bottom = scroll.y + outer.height;
            for (int i = 0; i < count; i++)
            {
                float at = i * RowHeight;
                if (at < top || at > bottom)
                {
                    continue;
                }
                Rect row = new Rect(0f, at, view.width, RowHeight);
                if (scope.clothing)
                {
                    if (i % 2 == 1)
                    {
                        Widgets.DrawLightHighlight(row);
                    }
                    ThingDef def = defs[i];
                    Apparel worn = scope.pawn != null && scope.pawn.apparel != null ? scope.pawn.apparel.WornApparel.FirstOrDefault(a => a.def == def) : null;
                    ClothesRow(figure, def, worn, row, clothesTuned, scope.pack != null);
                }
                else if (i < packCount)
                {
                    if (i % 2 == 1)
                    {
                        Widgets.DrawLightHighlight(row);
                    }
                    PackPartRow(packParts[i], row);
                }
                else if (i < packCount + split)
                {
                    BuiltHeading(parts, row);
                }
                else
                {
                    if ((i - packCount - split) % 2 == 1)
                    {
                        Widgets.DrawLightHighlight(row);
                    }
                    PartRow(parts[i - packCount - split], row, scope.race == null && scope.mod == null);
                }
            }
            viewHeight = count * RowHeight;
            Widgets.EndScrollView();
        }

        // The text cut short with an ellipsis to fit width in the current font. The game's Truncate cuts a letter off
        // past the start of an empty string (a part with nothing to say beside it threw every frame), so not that.
        private static string Fit(string text, float width)
        {
            if (string.IsNullOrEmpty(text) || Text.CalcSize(text).x <= width)
            {
                return text ?? "";
            }
            const string More = "...";
            int length = text.Length;
            while (length > 0 && Text.CalcSize(text.Substring(0, length) + More).x > width)
            {
                length--;
            }
            return length > 0 ? text.Substring(0, length).TrimEnd() + More : "";
        }

        // ---- clothing

        // The columns of a clothing row: the item's name, what it is drawn as (a pack's: the pack's and M3AT's radios in
        // its place, 2026-12-06 on Maru's ask, as the content packs' rows have), the garment button, the paint tick.
        private struct ClothesColumns
        {
            public Rect name, kind, pack, ours, button, paint;
        }

        // Each radio's column (the content packs' table's RadioWidth).
        private const float RadioWidth = 58f;

        private static float kindWidth;

        private static ClothesColumns ColumnsOf(Rect row, bool radios)
        {
            if (kindWidth <= 0f)
            {
                GameFont font = Text.Font;
                Text.Font = GameFont.Small;
                kindWidth = new[] { "M3AT_ItemKindPack", "M3AT_ItemKindPick", "M3AT_NoteModelEars", "M3AT_NoteTunedClothes", "M3AT_NoteMatchedClothes", "M3AT_NoteBuiltTunedClothes", "M3AT_NoteBuiltEars", "M3AT_ItemNone", "M3AT_ItemsColDrawnAs" }
                    .Max(k => Text.CalcSize(k.Translate().CapitalizeFirst()).x) + 12f;
                Text.Font = font;
            }
            const float Paint = 30f;
            float name = Mathf.Min(220f, row.width * 0.32f);
            ClothesColumns c;
            c.name = new Rect(row.x + 4f, row.y, name - 4f, row.height);
            c.kind = new Rect(row.x + name, row.y, radios ? RadioWidth * 2f + 8f : kindWidth, row.height);
            c.pack = new Rect(c.kind.x, row.y, RadioWidth, row.height);
            c.ours = new Rect(c.kind.x + RadioWidth + 2f, row.y, RadioWidth, row.height);
            c.button = new Rect(c.kind.xMax, row.y + 2f, row.xMax - c.kind.xMax - Paint - 4f, row.height - 4f);
            c.paint = new Rect(row.xMax - Paint + 3f, row.y + 2f, 24f, 24f);
            return c;
        }

        // A pack's: every item the pack's garment, or M3AT's (custom picks too). Another mod's: every item back to the
        // automatic match. Then the columns' heads.
        private static void ClothesHeads(SkinnedFigure figure, List<ThingDef> defs, Rect r)
        {
            Settings s = SettingsMod.Settings;
            List<ThingDef> pack = defs.Where(d => figure.PackGarmentOf(d) > 0).ToList();
            List<ThingDef> mods = defs.Where(d => figure.PackGarmentOf(d) <= 0).ToList();
            float x = r.x;
            if (pack.Count > 0)
            {
                if (HeadButton(ref x, r, "M3AT_ItemsAllPack".Translate(), "M3AT_ItemsAllPackTip".Translate()))
                {
                    ClothingToolWindow.SetAllItems(figure, pack, true);
                }
                if (HeadButton(ref x, r, "M3AT_ItemsAllM3AT".Translate(), "M3AT_ItemsAllM3ATTip".Translate()))
                {
                    ClothingToolWindow.SetAllItems(figure, pack, false);
                }
            }
            if (mods.Count > 0 && mods.Any(d => s.clothingChoices.ContainsKey(d.defName))
                && HeadButton(ref x, r, "M3AT_ItemsAllAuto".Translate(), "M3AT_ItemsAllAutoTip".Translate()))
            {
                foreach (ThingDef d in mods)
                {
                    s.clothingChoices.Remove(d.defName);
                }
                s.Write();
                WalkFigures.ClothingChoicesChanged();
            }
        }

        private static void ColumnHead(Rect r, string key)
        {
            Text.Font = GameFont.Tiny;
            GUI.color = Color.gray;
            Text.Anchor = TextAnchor.LowerLeft;
            Widgets.Label(r, key.Translate());
            Text.Anchor = TextAnchor.UpperLeft;
            GUI.color = Color.white;
            Text.Font = GameFont.Small;
        }

        private static void ClothesColumnHeads(Rect r, bool radios)
        {
            ClothesColumns c = ColumnsOf(r, radios);
            ColumnHead(c.name, "M3AT_ItemsColItem");
            if (radios)
            {
                RadioHeads(c.pack, c.ours);
            }
            else
            {
                ColumnHead(c.kind, "M3AT_ItemsColDrawnAs");
            }
            ColumnHead(new Rect(c.button.x + 4f, r.y, c.button.width, r.height), "M3AT_ItemsColGarment");
            Rect paint = new Rect(c.paint.x - 6f, r.y, r.xMax - c.paint.x + 6f, r.height);
            ColumnHead(paint, "M3AT_ItemsColPaint");
            TooltipHandler.TipRegion(paint, "M3AT_ClothesPaintTip".Translate());
        }

        private static bool HeadButton(ref float x, Rect r, string label, string tip)
        {
            Rect b = new Rect(x, r.y, Text.CalcSize(label).x + 24f, r.height);
            x = b.xMax + 6f;
            TooltipHandler.TipRegion(b, tip);
            return Widgets.ButtonText(b, label);
        }

        // "Pack" and "M3AT" over the two radios, centred, as the content packs' table heads them.
        private static void RadioHeads(Rect pack, Rect ours)
        {
            Text.Font = GameFont.Tiny;
            GUI.color = Color.gray;
            Text.Anchor = TextAnchor.LowerCenter;
            Widgets.Label(pack, "M3AT_ColPack".Translate());
            Widgets.Label(ours, "M3AT_ColM3AT".Translate());
            Text.Anchor = TextAnchor.UpperLeft;
            GUI.color = Color.white;
            Text.Font = GameFont.Small;
        }

        // The Every item row over a list of radios: its name, and the two radios, each on while every item is that side's
        // (neither while mixed), a click setting them all. True for a click on the pack's, false M3AT's, null none.
        private static bool? EveryRow(Rect r, Rect pack, Rect ours, bool allPack, bool allOurs, string packTip, string oursTip)
        {
            Widgets.DrawHighlightIfMouseover(new Rect(r.x, r.y, pack.x - r.x, r.height));
            Text.Anchor = TextAnchor.MiddleLeft;
            Widgets.Label(new Rect(r.x + 4f, r.y, pack.x - r.x - 8f, r.height), "M3AT_ItemsEveryItem".Translate());
            Text.Anchor = TextAnchor.UpperLeft;
            bool? click = null;
            if (ContentView.RadioCell(pack, allPack, null, false, packTip) && !allPack)
            {
                click = true;
            }
            if (ContentView.RadioCell(ours, allOurs, null, false, oursTip) && !allOurs)
            {
                click = false;
            }
            GUI.color = new Color(1f, 1f, 1f, 0.25f);
            Widgets.DrawLineVertical(pack.xMax + 1f, r.y + 3f, r.height - 6f);
            GUI.color = Color.white;
            return click;
        }

        // A pack's clothing: every item the pack's garment, or M3AT's (custom picks too).
        private static void EveryPackItem(SkinnedFigure figure, List<ThingDef> defs, Rect r)
        {
            ClothesColumns c = ColumnsOf(r, true);
            List<ThingDef> pack = defs.Where(d => figure.PackGarmentOf(d) > 0).ToList();
            int packOn = 0;
            foreach (ThingDef d in pack)
            {
                Kind(figure, d, null, false, out Color _, out string _, out int[] _, out bool on);
                packOn += on ? 1 : 0;
            }
            bool? click = EveryRow(r, c.pack, c.ours, pack.Count > 0 && packOn == pack.Count, packOn == 0,
                "M3AT_ItemsAllPackTip".Translate(), "M3AT_ItemsAllM3ATTip".Translate());
            if (click != null)
            {
                ClothingToolWindow.SetAllItems(figure, pack, click.Value);
            }
            Widgets.DrawLineHorizontal(r.x, r.yMax, r.width, new Color(1f, 1f, 1f, 0.15f));
        }

        // What an item is drawn as, in the switcher's words and colours: the pack's garment, a pick, not drawn (a choice
        // made in M3AT look, or nothing matched), Custom models (M3AT's own), Autogenerated (a hat built from its pictures,
        // BuiltHats.cs), else Automatched; Automatched and Autogenerated say (tuned) in a tuned list, else Automatched and
        // Autogenerated (WIP). names: the garments, or "Built from its pictures"; now: the garments drawn (none for a
        // built hat).
        private static string Kind(SkinnedFigure figure, ThingDef def, Apparel worn, bool tuned, out Color colour, out string names, out int[] now, out bool packOn)
        {
            packOn = false;
            Settings s = SettingsMod.Settings;
            bool chosen = s.clothingChoices.TryGetValue(def.defName, out string choice);
            int packG = figure.PackGarmentOf(def);
            int drawn = figure.GarmentOf(def);
            now = packG > 0 && drawn == packG ? new[] { packG } : drawn > 0 ? new[] { drawn }
                : worn != null && worn.Wearer != null ? figure.StandInsOn(worn, worn.Wearer) : figure.StandInsFor(def);
            names = string.Join(" + ", now.Select(figure.GarmentLabel));
            if (packG > 0 && drawn == packG && !(chosen && choice != figure.PieceName(packG) && choice != WalkFigures.M3atAutomatic))
            {
                colour = ContentView.StrongGreen;
                packOn = true;
                return "M3AT_ItemKindPack".Translate();
            }
            if (WalkFigures.DrawnAsBuiltHat(def))
            {
                now = new int[0];
                names = "M3AT_ItemBuiltHat".Translate();
                if (chosen && choice == WalkFigures.BuiltChoice)
                {
                    colour = new Color(0.5f, 1f, 0.55f);
                    return "M3AT_ItemKindPick".Translate();
                }
                colour = tuned ? ContentView.TunedAmber : ContentView.Orange;
                return (tuned ? "M3AT_NoteBuiltTunedClothes" : "M3AT_NoteBuiltEars").Translate();
            }
            if (now.Length == 0)
            {
                colour = Color.gray;
                return "M3AT_ItemNone".Translate().CapitalizeFirst();
            }
            if (chosen && choice != WalkFigures.M3atAutomatic)
            {
                colour = new Color(0.5f, 1f, 0.55f);
                return "M3AT_ItemKindPick".Translate();
            }
            if (figure.OwnGarmentOf(def) > 0)
            {
                colour = ContentView.StrongGreen;
                return "M3AT_NoteModelEars".Translate();
            }
            colour = tuned ? ContentView.TunedAmber : Costs.Amber;
            return (tuned ? "M3AT_NoteTunedClothes" : "M3AT_NoteMatchedClothes").Translate();
        }

        private static void ClothesRow(SkinnedFigure figure, ThingDef def, Apparel worn, Rect row, bool tuned, bool radios)
        {
            int packG0 = figure.PackGarmentOf(def);
            radios &= packG0 > 0;
            ClothesColumns c = ColumnsOf(row, radios);
            string kind = Kind(figure, def, worn, tuned, out Color colour, out string names, out int[] now, out bool packOn);
            int packG = figure.PackGarmentOf(def);
            Pawn pawn = worn != null ? worn.Wearer : null;
            int[] auto = figure.OwnGarmentOf(def) > 0 ? new[] { figure.OwnGarmentOf(def) }
                : worn != null && pawn != null ? figure.AutoStandInsOn(worn, pawn) : figure.AutoStandInsFor(def);

            Widgets.DrawHighlightIfMouseover(row);
            Text.Anchor = TextAnchor.MiddleLeft;
            Widgets.Label(c.name, Fit(def.LabelCap.ToString(), c.name.width - 6f));
            if (!radios)
            {
                GUI.color = colour;
                Widgets.Label(c.kind, kind);
                GUI.color = Color.white;
            }
            Text.Anchor = TextAnchor.UpperLeft;

            // The tooltip: the item, what it is drawn as and the garments' polys (a pack garment's against its budget).
            string tip = def.LabelCap + "\n" + def.defName + (def.modContentPack != null ? " (" + def.modContentPack.Name + ")" : "")
                + "\n\n" + kind + (names.Length > 0 ? ": " + names : "");
            if (WalkFigures.DrawnAsBuiltHat(def))
            {
                int[] fallback = worn != null && pawn != null ? figure.StandInsOn(worn, pawn) : figure.StandInsFor(def);
                tip += "\n" + "M3AT_ItemBuiltHatTip".Translate(fallback.Length > 0 ? string.Join(" + ", fallback.Select(figure.GarmentLabel)) : (string)"M3AT_ClothesNotDrawn".Translate());
            }
            if (now.Length > 0)
            {
                tip += "\n" + (packG > 0 && now[0] == packG ? Costs.Tris(figure, packG) : (string)"M3AT_ItemPolys".Translate(now.Sum(figure.MadeTrianglesOf).ToString("N0")));
            }
            TooltipHandler.TipRegion(new Rect(row.x, row.y, (radios ? c.pack.x : c.button.x) - row.x, row.height), tip);
            if (radios)
            {
                // The pack's garment, or M3AT's: its automatic match, or a garment picked from the button (still M3AT's).
                bool packByDefault = ContentSources.UsesPack(figure.OwnerOf(packG), ContentSources.ClothingPartOf(def));
                string packName = figure.PieceName(packG);
                string autoNames = auto.Length > 0 ? string.Join(" + ", auto.Select(figure.GarmentLabel)) : (string)"M3AT_ClothesNotDrawn".Translate();
                if (ContentView.RadioCell(c.pack, packOn, null, packByDefault, "M3AT_ItemCellPackTip".Translate() + "\n\n" + Costs.Tris(figure, packG)) && !packOn)
                {
                    ClothingToolWindow.Set(def, packByDefault ? null : packName);
                }
                string oursTip = packOn ? (string)"M3AT_ItemCellM3ATTip".Translate(autoNames) : kind + (names.Length > 0 ? ": " + names : "");
                if (ContentView.RadioCell(c.ours, !packOn, null, !packByDefault, oursTip) && packOn)
                {
                    ClothingToolWindow.Set(def, packByDefault ? WalkFigures.M3atAutomatic : null);
                }
                GUI.color = new Color(1f, 1f, 1f, 0.25f);
                Widgets.DrawLineVertical(c.pack.xMax + 1f, row.y + 3f, row.height - 6f);
                GUI.color = Color.white;
            }

            string label = names.Length > 0 ? names : (string)"M3AT_ItemNone".Translate().CapitalizeFirst();
            TooltipHandler.TipRegion(c.button, "M3AT_ItemButtonTip".Translate());
            if (Widgets.ButtonText(c.button, Fit(label, c.button.width - 16f)))
            {
                Find.WindowStack.Add(new FloatMenu(Menu(figure, def, packG, auto)));
            }
            PaintTick(figure, def, packG, now, c.paint);
        }

        // The choices for an item: a pack's garment and M3AT's automatic match (a pack's item), or the automatic match,
        // then every garment M3AT has, the automatic picks first. No "not drawn": an item is always wanted drawn as
        // something (M3AT look still offers it).
        private static List<FloatMenuOption> Menu(SkinnedFigure figure, ThingDef def, int packG, int[] auto)
        {
            List<FloatMenuOption> options = new List<FloatMenuOption>();
            string autoNames = WalkFigures.BuildsHatByDefault(def) ? (string)"M3AT_ItemBuiltHat".Translate()
                : auto.Length > 0 ? string.Join(" + ", auto.Select(figure.GarmentLabel)) : (string)"M3AT_ClothesNotDrawn".Translate();
            if (packG > 0)
            {
                bool packByDefault = ContentSources.UsesPack(figure.OwnerOf(packG), ContentSources.ClothingPartOf(def));
                string packName = figure.PieceName(packG);
                options.Add(new FloatMenuOption("M3AT_ItemMenuPack".Translate(figure.GarmentLabel(packG)), () => ClothingToolWindow.Set(def, packByDefault ? null : packName)));
                options.Add(new FloatMenuOption("M3AT_ItemMenuAuto".Translate(autoNames), () => ClothingToolWindow.Set(def, packByDefault ? WalkFigures.M3atAutomatic : null)));
            }
            else
            {
                options.Add(new FloatMenuOption("M3AT_ItemMenuAuto".Translate(autoNames), () => ClothingToolWindow.Set(def, null)));
            }
            // Headgear M3AT can build from its pictures: that as a choice of its own, unless it is already what Automatic
            // gives (BuiltHats.cs). Picked, it is built even where a garment names it.
            if (WalkFigures.CanBuildHat(def) && WalkFigures.BuiltHatsOn && !WalkFigures.BuildsHatByDefault(def))
            {
                options.Add(new FloatMenuOption("M3AT_ItemMenuBuilt".Translate(), () => ClothingToolWindow.Set(def, WalkFigures.BuiltChoice)));
            }
            List<int> garments = figure.ChoosableGarments().Where(g => g != packG).ToList();
            Dictionary<string, int> sameLabel = new Dictionary<string, int>();
            foreach (int g in garments)
            {
                string l = figure.GarmentLabel(g);
                sameLabel[l] = sameLabel.TryGetValue(l, out int n) ? n + 1 : 1;
            }
            foreach (int g in garments.OrderBy(g => Array.IndexOf(auto, g) >= 0 ? 0 : 1).ThenBy(g => figure.GarmentLabel(g), StringComparer.OrdinalIgnoreCase))
            {
                string name = figure.PieceName(g);
                string l = figure.GarmentLabel(g);
                options.Add(new FloatMenuOption(sameLabel[l] > 1 ? l + " (" + name + ")" : l, () => ClothingToolWindow.Set(def, name)));
            }
            return options;
        }

        // Painted with the item's own art: a pack's garment only if ticked (Settings.paintedPackClothes, as it has an
        // image of its own), M3AT's garments unless unticked (Settings.plainClothes). Only where the garment drawn can
        // take the art.
        private static void PaintTick(SkinnedFigure figure, ThingDef def, int packG, int[] now, Rect r)
        {
            if (!WalkFigures.SpriteClothes || now.Length == 0)
            {
                return;
            }
            Settings s = SettingsMod.Settings;
            bool pack = packG > 0 && now[0] == packG;
            if (pack ? !figure.PaintsArt(packG, def) : !now.Any(g => figure.PaintsArt(g, def)))
            {
                return;
            }
            bool on = pack ? s.paintedPackClothes.Contains(def.defName) : !s.plainClothes.Contains(def.defName), was = on;
            Widgets.Checkbox(r.x, r.y, ref on, 24f);
            TooltipHandler.TipRegion(r, (pack ? "M3AT_PackPaintTip" : "M3AT_ClothesPaintTip").Translate());
            if (on == was)
            {
                return;
            }
            List<string> list = pack ? s.paintedPackClothes : s.plainClothes;
            if (on == pack)
            {
                list.Add(def.defName);
            }
            else
            {
                list.Remove(def.defName);
            }
            s.Write();
            WalkFigures.ClothingChoicesChanged();
        }

        // ---- gene parts

        // One tick for every part, on while every one is, else off (a click then ticks them all).
        private static void EveryPart(List<WalkFigures.BuiltPart> parts, Rect r)
        {
            bool all = parts.All(p => !WalkFigures.BuiltPartOff(p.key)), was = all;
            Widgets.DrawHighlightIfMouseover(r);
            Widgets.CheckboxLabeled(new Rect(r.x + 4f, r.y, Mathf.Min(r.width, 380f), r.height), "M3AT_ItemsEveryDrawn".Translate(), ref all);
            if (all == was)
            {
                return;
            }
            foreach (WalkFigures.BuiltPart p in parts)
            {
                WalkFigures.SetBuiltPartOff(p.key, !all, write: false);
            }
            SettingsMod.Settings.Write();
        }

        private static float partNoteWidth;

        private static float PartNoteWidth
        {
            get
            {
                if (partNoteWidth <= 0f)
                {
                    GameFont font = Text.Font;
                    Text.Font = GameFont.Small;
                    partNoteWidth = new[] { "M3AT_NoteBuiltEars", "M3AT_NoteTunedParts", "M3AT_NoteMatchedParts", "M3AT_NoteModelEars", "M3AT_ItemsColDrawnAs" }.Max(k => Text.CalcSize(k.Translate()).x) + 12f;
                    Text.Font = font;
                }
                return partNoteWidth;
            }
        }

        // The tick and name's column of a part's row.
        private static Rect PartBox(Rect row)
        {
            return new Rect(row.x + 4f, row.y, Mathf.Min(row.width - PartNoteWidth, 300f), row.height);
        }

        private static void PartColumnHeads(Rect r, bool withMod)
        {
            Rect box = PartBox(r);
            ColumnHead(new Rect(box.x + 30f, r.y, box.width - 30f, r.height), "M3AT_ItemsColPart");
            ColumnHead(new Rect(box.xMax + 12f, r.y, PartNoteWidth, r.height), "M3AT_ItemsColDrawnAs");
            ColumnHead(new Rect(box.xMax + 12f + PartNoteWidth, r.y, r.xMax - box.xMax - 12f - PartNoteWidth, r.height), withMod ? "M3AT_ItemsColModModel" : "M3AT_ItemsColModel");
        }

        // A tick a part, with what M3AT draws it as (WalkFigures.PartStatus, in the clothing's words and colours: Custom
        // models, Automatched (tuned), Automatched, Autogenerated (WIP); grey when off), then
        // the M3AT model a mapped gene is drawn as. withMod: the part's mod too (a pack's list, which may hold a race's mod's).
        private static void PartRow(WalkFigures.BuiltPart p, Rect row, bool withMod)
        {
            WalkFigures.PartStatus status = p.Status;
            float partNoteWidth = PartNoteWidth;
            Widgets.DrawHighlightIfMouseover(row);
            bool on = !WalkFigures.BuiltPartOff(p.key), was = on;
            Rect box = PartBox(row);
            Widgets.CheckboxLabeled(box, Fit(p.label, box.width - 36f), ref on);
            Text.Anchor = TextAnchor.MiddleLeft;
            GUI.color = on ? WalkFigures.PartStatusColour(status) : Color.gray;
            Widgets.Label(new Rect(box.xMax + 12f, row.y, partNoteWidth, row.height), WalkFigures.PartStatusKey(status).Translate());
            string what = PartWhat(p);
            GUI.color = Color.gray;
            Rect rest = new Rect(box.xMax + 12f + partNoteWidth, row.y, row.xMax - box.xMax - 12f - partNoteWidth, row.height);
            Widgets.Label(rest, Fit((withMod ? p.mod + (what != null ? " · " : "") : "") + (what ?? ""), rest.width));
            GUI.color = Color.white;
            Text.Anchor = TextAnchor.UpperLeft;
            TooltipHandler.TipRegion(row, "M3AT_BuiltPartTip".Translate(p.label, p.mod, WalkFigures.PartStatusTip(status), p.key));
            if (on != was)
            {
                WalkFigures.SetBuiltPartOff(p.key, !on);
            }
        }

        // ---- a pack's own gene parts

        // One of a pack's own gene parts, which the player sets to the pack's or M3AT's (ContentSources.UsesPackItem): its
        // races' ears or tail (by its patches or ExpansionApi files), or one of its gene part garments (piece).
        internal sealed class PackPart
        {
            public string item, label, tip;
            public string m3atKey;    // what M3AT draws in its place, in the clothing's words (an M3AT_Note key)
            public Color m3atColour;
        }

        private List<PackPart> packParts;
        private ItemsScope packPartsScope;
        private int packPartsVersion = -1;

        private List<PackPart> PackParts(SkinnedFigure figure)
        {
            if (packParts == null || packPartsScope != scope || packPartsVersion != AddOns.Version)
            {
                packParts = PackPartsOf(figure, scope.pack);
                packPartsScope = scope;
                packPartsVersion = AddOns.Version;
            }
            return packParts;
        }

        // A pack's own gene parts, for its items list and its Gene parts row's count.
        internal static List<PackPart> PackPartsOf(SkinnedFigure figure, AddOns.AddOn a)
        {
            List<PackPart> found = new List<PackPart>();
            if (figure == null || a == null || !a.parts.Contains(ContentPart.GeneParts))
            {
                return found;
            }
            string races = a.races.Count > 0 ? string.Join(", ", a.races.Select(r => { ThingDef d = DefDatabase<ThingDef>.GetNamedSilentFail(r); return d != null ? d.LabelCap.ToString() : r; })) : null;
            bool modelled = a.races.Count > 0 && a.races.All(ContentView.HasModelParts);
            List<MethodBase> patched = AddOns.PatchedBy(a.packageId).Select(m => m.Key).ToList();
            foreach (string item in new[] { ContentSources.EarsItem, ContentSources.TailItem })
            {
                bool tail = item == ContentSources.TailItem;
                if (!ExpansionApi.GivesEars(a.packageId, tail) && !patched.Any(m => ContentSources.ItemOfMethod(m) == item))
                {
                    continue;
                }
                string what = (tail ? "M3AT_PackPartTail" : "M3AT_PackPartEars").Translate();
                found.Add(new PackPart
                {
                    item = item,
                    label = races != null ? races + ": " + what : what.CapitalizeFirst(),
                    tip = (tail ? "M3AT_PackPartTailTip" : "M3AT_PackPartEarsTip").Translate(races ?? a.name),
                    m3atKey = a.races.Count == 0 ? "M3AT_ItemNone" : modelled ? "M3AT_NoteModelEars" : "M3AT_NoteBuiltEars",
                    m3atColour = a.races.Count == 0 ? Color.gray : modelled ? ContentView.StrongGreen : ContentView.Orange,
                });
            }
            foreach (int g in figure.PackGeneParts(a.packageId).OrderBy(g => figure.GarmentLabel(g), StringComparer.OrdinalIgnoreCase))
            {
                string[] genes = figure.GenesOf(g) ?? new string[0];
                List<string> geneLabels = genes.Select(n => { GeneDef d = DefDatabase<GeneDef>.GetNamedSilentFail(n); return d != null ? d.LabelCap.ToString() : n; }).ToList();
                PackPart p = new PackPart
                {
                    item = ContentSources.PieceItem(figure.PieceName(g)),
                    label = figure.GarmentLabel(g),
                    tip = "M3AT_PackPartGeneTip".Translate(string.Join(", ", geneLabels), figure.PieceName(g)),
                };
                OursForGenes(genes, out p.m3atKey, out p.m3atColour);
                found.Add(p);
            }
            return found;
        }

        // What M3AT draws for these genes itself, in the clothing's words: its own model (a vanilla gene's), one picked or
        // matched for the gene, built from the gene's pictures, or nothing.
        private static void OursForGenes(string[] genes, out string key, out Color colour)
        {
            if (genes.Any(PartUsers.VanillaGenes.ContainsKey))
            {
                key = "M3AT_NoteModelEars";
                colour = ContentView.StrongGreen;
            }
            else if (genes.Any(n => PartUsers.ModGenes.ContainsKey(n) && !GeneMatcher.Matched(n)))
            {
                key = "M3AT_NoteTunedParts";
                colour = ContentView.TunedAmber;
            }
            else if (genes.Any(n => GeneMatcher.Matched(n) || GeneMatcher.WingsOfGene(DefDatabase<GeneDef>.GetNamedSilentFail(n)) != null))
            {
                key = "M3AT_NoteMatchedParts";
                colour = Costs.Amber;
            }
            else if (genes.Any(n => { GeneDef d = DefDatabase<GeneDef>.GetNamedSilentFail(n); return d != null && WalkFigures.BuiltGene(d); }))
            {
                key = "M3AT_NoteBuiltEars";
                colour = ContentView.Orange;
            }
            else
            {
                key = "M3AT_ItemNone";
                colour = Color.gray;
            }
        }

        // The columns of a pack's part row: the name, the pack's and M3AT's radios, then what M3AT draws in its place.
        private static void PackPartColumns(Rect row, out Rect name, out Rect pack, out Rect ours, out Rect m3at)
        {
            float nameWidth = Mathf.Min(300f, row.width * 0.45f);
            name = new Rect(row.x + 4f, row.y, nameWidth - 4f, row.height);
            pack = new Rect(row.x + nameWidth, row.y, RadioWidth, row.height);
            ours = new Rect(pack.xMax + 2f, row.y, RadioWidth, row.height);
            m3at = new Rect(ours.xMax + 12f, row.y, Mathf.Max(0f, row.xMax - ours.xMax - 12f), row.height);
        }

        private static void PackPartColumnHeads(Rect r)
        {
            PackPartColumns(r, out Rect name, out Rect pack, out Rect ours, out Rect m3at);
            ColumnHead(name, "M3AT_ItemsColPart");
            RadioHeads(pack, ours);
            ColumnHead(m3at, "M3AT_ItemsColM3ATDraws");
        }

        private void EveryPackPart(List<PackPart> parts, Rect r)
        {
            PackPartColumns(r, out Rect _, out Rect pack, out Rect ours, out Rect _);
            string id = scope.pack.packageId;
            int packOn = parts.Count(p => ContentSources.UsesPackItem(id, p.item));
            bool? click = EveryRow(r, pack, ours, packOn == parts.Count, packOn == 0, "M3AT_PackPartsAllPackTip".Translate(), "M3AT_PackPartsAllM3ATTip".Translate());
            if (click != null)
            {
                ContentSources.SetItems(id, parts.Select(p => p.item), click.Value);
            }
            Widgets.DrawLineHorizontal(r.x, r.yMax, r.width, new Color(1f, 1f, 1f, 0.15f));
        }

        private void PackPartRow(PackPart p, Rect row)
        {
            PackPartColumns(row, out Rect name, out Rect pack, out Rect ours, out Rect m3at);
            string id = scope.pack.packageId;
            bool on = ContentSources.UsesPackItem(id, p.item);
            bool row0 = ContentSources.UsesPack(id, ContentPart.GeneParts);
            Widgets.DrawHighlightIfMouseover(row);
            Text.Anchor = TextAnchor.MiddleLeft;
            Widgets.Label(name, Fit(p.label, name.width - 6f));
            GUI.color = on ? Color.Lerp(p.m3atColour, Color.gray, 0.6f) : p.m3atColour;
            Widgets.Label(m3at, Fit(p.m3atKey.Translate().CapitalizeFirst(), m3at.width));
            GUI.color = Color.white;
            Text.Anchor = TextAnchor.UpperLeft;
            TooltipHandler.TipRegion(name, p.tip);
            if (ContentView.RadioCell(pack, on, null, row0, "M3AT_PackPartPackTip".Translate()) && !on)
            {
                ContentSources.SetItems(id, new[] { p.item }, true);
            }
            if (ContentView.RadioCell(ours, !on, null, !row0, "M3AT_PackPartM3ATTip".Translate(p.m3atKey.Translate().CapitalizeFirst())) && on)
            {
                ContentSources.SetItems(id, new[] { p.item }, false);
            }
            GUI.color = new Color(1f, 1f, 1f, 0.25f);
            Widgets.DrawLineVertical(pack.xMax + 1f, row.y + 3f, row.height - 6f);
            GUI.color = Color.white;
        }

        // Over the parts M3AT builds or matches for the pack's races, under the pack's own: what they are.
        private static void BuiltHeading(List<WalkFigures.BuiltPart> parts, Rect row)
        {
            Widgets.DrawLineHorizontal(row.x, row.y + 2f, row.width, new Color(1f, 1f, 1f, 0.2f));
            Text.Font = GameFont.Tiny;
            GUI.color = Color.gray;
            Text.Anchor = TextAnchor.LowerLeft;
            Widgets.Label(new Rect(row.x + 4f, row.y, row.width - 8f, row.height - 2f), "M3AT_PackPartsBuiltHead".Translate());
            Text.Anchor = TextAnchor.UpperLeft;
            GUI.color = Color.white;
            Text.Font = GameFont.Small;
            TooltipHandler.TipRegion(row, "M3AT_BuiltPartsIntro".Translate());
        }

        // A matched gene's part as M3AT draws it ("→ Fox ears"); null for a built one.
        private static string PartWhat(WalkFigures.BuiltPart p)
        {
            return WalkFigures.PartModelLabel(p);
        }
    }
}
