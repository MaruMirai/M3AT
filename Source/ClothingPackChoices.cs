using System.Collections.Generic;
using System.Xml;
using HarmonyLib;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Which of the M3AT Apparel's items the game loads, chosen in the options' Apparel tab. The pack (a defs-only
    // companion mod, written by anim_scripts/clothing_pack.py) ships one patch of this class, listing its items with their
    // group and whether each is on by default. The game makes the mods' Mod classes, and so reads M3AT's settings, before it
    // applies patches, so an item turned off is taken out of the defs here before they are read, as if the pack never had it.
    // A choice therefore takes effect when the game next starts. Off, a worn item is gone from a save on loading (the game
    // logs the missing def and drops it), which the tab's tooltip warns of.
    public class ClothingPackChoices : PatchOperation
    {
        public class Item
        {
            public string defName;
            public string label;
            public string group;
            public string texPath;   // the pack's picture for the item, so only its def is ever removed, never another mod's of that name
            public bool on = true;   // the default, before the player chooses
            public string unless;    // a packageId: with that mod active the item isn't the pack's (it has the defName), so it isn't listed
            public bool fakeShoes;   // footwear that takes the place of M3AT's fake shoes (Settings.shoes): shoes, boots, sandals
        }

        public List<Item> items = new List<Item>();

        // The pack's items as this session's patch listed them (none without the pack), for the tab.
        internal static readonly List<Item> Items = new List<Item>();
        // Whether each item was loaded this session, to tell the player a change waits for a restart.
        internal static readonly Dictionary<string, bool> Loaded = new Dictionary<string, bool>();

        internal static bool Active => Items.Count > 0;

        // For autotests: items named in the M3AT_PACK_ON launch setting (defNames, comma separated) count as on, so a run can
        // load items that are off by default without touching the player's settings.
        private static HashSet<string> forcedOn;

        // For the packwear autotest: the launch setting set aside (true) or read again (false), so the fake shoes' switch can
        // be tried on the player's own choices.
        internal static void SetForcingAside(bool aside)
        {
            forcedOn = aside ? new HashSet<string>() : null;
        }

        internal static bool IsOn(Item item)
        {
            if (forcedOn == null)
            {
                forcedOn = new HashSet<string>((LaunchEnv.Get("M3AT_PACK_ON") ?? "").Split(new[] { ',' }, System.StringSplitOptions.RemoveEmptyEntries));
            }
            if (forcedOn.Contains(item.defName))
            {
                return true;
            }
            Settings settings = SettingsMod.Settings;
            return settings != null && settings.packItems.TryGetValue(item.defName, out bool on) ? on : item.on;
        }

        internal static void Set(Item item, bool on)
        {
            bool shodBefore = item.fakeShoes && AnyFakeShoesOn();
            SetChoice(item, on);
            // With the pack's footwear on it stands in for the fake shoes (Maru 2026-12-07): turning the first such item on
            // turns the fake shoes off, turning the last one off turns them back on. (They work at once; the items at the
            // next start.)
            if (item.fakeShoes && SettingsMod.Settings != null)
            {
                bool shodNow = AnyFakeShoesOn();
                if (shodNow && !shodBefore)
                {
                    SettingsMod.Settings.shoes = false;
                }
                else if (shodBefore && !shodNow)
                {
                    SettingsMod.Settings.shoes = ShoeMods.OtherMods.Count == 0;   // (still off with another mod's footwear)
                }
            }
        }

        internal static bool AnyFakeShoesOn()
        {
            foreach (Item item in Listed())
            {
                if (item.fakeShoes && IsOn(item))
                {
                    return true;
                }
            }
            return false;
        }

        private static void SetChoice(Item item, bool on)
        {
            if (on == item.on)
            {
                SettingsMod.Settings.packItems.Remove(item.defName);   // only choices away from the default are kept
            }
            else
            {
                SettingsMod.Settings.packItems[item.defName] = on;
            }
        }

        // Items the tab lists: all but those another active mod has under the same defName.
        internal static IEnumerable<Item> Listed()
        {
            foreach (Item item in Items)
            {
                if (item.unless == null || !ModsConfig.IsActive(item.unless))
                {
                    yield return item;
                }
            }
        }

        internal static bool RestartNeeded()
        {
            foreach (Item item in Listed())
            {
                if (Loaded.TryGetValue(item.defName, out bool was) && was != IsOn(item))
                {
                    return true;
                }
            }
            return false;
        }

        protected override bool ApplyWorker(XmlDocument xml)
        {
            Items.Clear();
            Loaded.Clear();
            foreach (Item item in items)
            {
                Items.Add(item);
                bool on = IsOn(item);
                Loaded[item.defName] = on;
                if (on)
                {
                    continue;
                }
                string path = string.Format("Defs/ThingDef[defName=\"{0}\" and graphicData/texPath=\"{1}\"]", item.defName, item.texPath);
                foreach (XmlNode node in xml.SelectNodes(path).ToListOfNodes())
                {
                    node.ParentNode.RemoveChild(node);
                }
            }
            return true;
        }
    }

    internal static class XmlNodeListExtensions
    {
        // A copy, as removing nodes while walking the live list skips some.
        internal static List<XmlNode> ToListOfNodes(this XmlNodeList nodes)
        {
            List<XmlNode> list = new List<XmlNode>();
            foreach (XmlNode node in nodes)
            {
                list.Add(node);
            }
            return list;
        }
    }

    // On a pack item worn by a straight chance after the game has dressed a pawn (the footwear: clothing_pack.py's
    // WEAR_CHANCE), rather than by the game's picking, which stops before each pick with a chance of its own and so can't
    // put an item on most people without crowding out the rest of their clothes. chance is the pack's; used is what the
    // sliders make of it (PackRarity.Apply).
    public class PackWear : DefModExtension
    {
        public float chance;
        [Unsaved] internal float used = -1f;
        internal float Used => used >= 0f ? used : chance;
    }

    // How often the people the game makes wear the pack's clothes (the tab's sliders: Settings.packGenerate for the whole pack,
    // packGroupGenerate per group), written into the pack's own defs. The game reads an item's generateCommonality and
    // generateAllowChance afresh each time it picks clothes for a pawn (ThingStuffPair.Commonality, PawnApparelGenerator.CanUsePair),
    // so a change works at once, for the people made from then on, with no restart. Each def's values as the pack wrote them are
    // kept the first time, so the sliders scale those and never their own last result.
    [StaticConstructorOnStartup]
    internal static class PackRarity
    {
        private class Original
        {
            public ThingDef def;
            public string group;
            public float commonality;
            public float allowChance;
            public PackWear wear;   // worn by a straight chance (the footwear), else null
            // The pack limits how many people are allowed it rather than weighing it (gloves, scarf, glasses, hosiery): its
            // value is that share; otherwise its weight.
            public bool ByWear => wear != null;
            public bool ByAllowChance => !ByWear && allowChance < 1f;
            public float PackValue => ByWear ? wear.chance : ByAllowChance ? allowChance : commonality;
        }

        private static List<Original> originals;

        static PackRarity()
        {
            Apply();
            PatchWear();
        }

        // Whether an item can be put on generated people at all: it is in the game and has generation tags (the leotard,
        // goggles, maid headdress and gorget have none).
        internal static bool Generates(ClothingPackChoices.Item item)
        {
            ThingDef def = DefOf(item);
            return def != null && def.apparel != null && !def.apparel.tags.NullOrEmpty();
        }

        // The pack's own def of an item: matched by its picture too, as another mod (Boots and Stuff's socks) can have the defName.
        private static ThingDef DefOf(ClothingPackChoices.Item item)
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(item.defName);
            return def != null && def.graphicData != null && def.graphicData.texPath == item.texPath ? def : null;
        }

        internal static float GroupShare(string group)
        {
            Settings settings = SettingsMod.Settings;
            return settings != null && settings.packGroupGenerate.TryGetValue(group, out float share) ? share : 1f;
        }

        internal static void SetGroupShare(string group, float share)
        {
            if (Mathf.Approximately(share, 1f))
            {
                SettingsMod.Settings.packGroupGenerate.Remove(group);   // only shares away from the pack's own are kept
            }
            else
            {
                SettingsMod.Settings.packGroupGenerate[group] = share;
            }
        }

        internal static void Apply()
        {
            Settings settings = SettingsMod.Settings;
            if (settings == null || !ClothingPackChoices.Active)
            {
                return;
            }
            if (originals == null)
            {
                originals = new List<Original>();
                foreach (ClothingPackChoices.Item item in ClothingPackChoices.Items)
                {
                    ThingDef def = DefOf(item);
                    if (def != null)
                    {
                        originals.Add(new Original { def = def, group = item.group, commonality = def.generateCommonality,
                                                     allowChance = def.generateAllowChance, wear = def.GetModExtension<PackWear>() });
                    }
                }
            }
            foreach (Original o in originals)
            {
                float share = Mathf.Max(0f, settings.packGenerate * GroupShare(o.group));
                float own = OwnValue(o);
                // An item that nothing else competes with for its place (gloves, scarf, glasses, hosiery) goes on nearly every
                // pawn allowed it whatever its weight, so its pack limits the share of pawns allowed it; that share is what
                // scales. The rest are weighed against the other clothes, so their weight scales.
                if (o.ByWear)
                {
                    o.wear.used = Mathf.Min(1f, own * share);
                }
                else if (o.ByAllowChance)
                {
                    o.def.generateCommonality = share > 0f ? o.commonality : 0f;
                    o.def.generateAllowChance = Mathf.Min(1f, own * share);
                }
                else
                {
                    o.def.generateCommonality = own * share;
                    o.def.generateAllowChance = o.allowChance;
                }
            }
        }

        private static Original OriginalOf(ClothingPackChoices.Item item)
        {
            if (originals == null)
            {
                return null;
            }
            ThingDef def = DefOf(item);
            return originals.Find(o => o.def == def);
        }

        private static float OwnValue(Original o)
        {
            Settings settings = SettingsMod.Settings;
            return settings != null && settings.packItemValues.TryGetValue(o.def.defName, out float v) ? v : o.PackValue;
        }

        // An item's slider: whether it is a share allowed (else a weight), its own value, the pack's, and the value the game
        // uses now (after the multipliers). False for an item that isn't loaded or can't be generated.
        internal static bool ItemValues(ClothingPackChoices.Item item, out bool byAllow, out float own, out float pack, out float used)
        {
            Original o = Generates(item) ? OriginalOf(item) : null;
            byAllow = o != null && (o.ByAllowChance || o.ByWear);   // both are shares of people, shown as percentages
            own = o != null ? OwnValue(o) : 0f;
            pack = o != null ? o.PackValue : 0f;
            used = o == null ? 0f : o.ByWear ? o.wear.Used : byAllow ? o.def.generateAllowChance : o.def.generateCommonality;
            return o != null;
        }

        internal static bool ByWear(ClothingPackChoices.Item item)
        {
            Original o = OriginalOf(item);
            return o != null && o.ByWear;
        }

        // After the game has dressed a pawn it made: each place the pack's wear-chance items go (shoes, boots and sandals
        // share one; socks another) gets one roll, and the first item the pawn can wear whose running total of chances passes
        // it goes on. An item counts only if the pawn's kind wears one of its tags (shoes for industrial people, sandals for
        // tribals), the pawn can wear it (age, gender, body), and nothing it already wears is in the way (another mod's
        // footwear, the game's own). A pawn the game left naked gets none.
        private static void WearPostfix(Pawn pawn)
        {
            try
            {
                if (originals == null || pawn?.apparel == null || pawn.kindDef?.apparelTags == null || pawn.apparel.WornApparelCount == 0)
                {
                    return;
                }
                Dictionary<string, float> rolls = new Dictionary<string, float>();
                Dictionary<string, float> totals = new Dictionary<string, float>();
                foreach (Original o in originals)
                {
                    if (!o.ByWear || o.wear.Used <= 0f || o.def.apparel == null)
                    {
                        continue;
                    }
                    string place = string.Join(",", o.def.apparel.layers.ConvertAll(l => l.defName)) + "|"
                                   + string.Join(",", o.def.apparel.bodyPartGroups.ConvertAll(g => g.defName));
                    if (!rolls.TryGetValue(place, out float roll))
                    {
                        rolls[place] = roll = Rand.Value;
                        totals[place] = 0f;
                    }
                    if (roll < 0f || !CanWearNow(o.def, pawn))
                    {
                        continue;
                    }
                    totals[place] += o.wear.Used;
                    if (roll < totals[place])
                    {
                        rolls[place] = -1f;   // this place is settled
                        ThingDef stuff = o.def.MadeFromStuff ? GenStuff.RandomStuffByCommonalityFor(o.def, pawn.Faction?.def.techLevel ?? TechLevel.Undefined) : null;
                        Apparel apparel = ThingMaker.MakeThing(o.def, stuff) as Apparel;
                        if (apparel != null)
                        {
                            PawnGenerator.PostProcessGeneratedGear(apparel, pawn);
                            pawn.apparel.Wear(apparel, false);
                        }
                    }
                }
            }
            catch (System.Exception e)
            {
                Log.ErrorOnce(WalkFigures.Tag + "putting the pack's footwear on a generated pawn failed: " + e, 0x4D334157);
            }
        }

        private static bool CanWearNow(ThingDef def, Pawn pawn)
        {
            if (!def.apparel.tags.Any(t => pawn.kindDef.apparelTags.Contains(t)) || !def.apparel.PawnCanWear(pawn)
                || !ApparelUtility.HasPartsToWear(pawn, def))
            {
                return false;
            }
            foreach (Apparel worn in pawn.apparel.WornApparel)
            {
                if (!ApparelUtility.CanWearTogether(def, worn.def, pawn.RaceProps.body))
                {
                    return false;
                }
            }
            return true;
        }

        // The postfix goes in once the pack's defs are known and it has a wear-chance item (none without the pack).
        private static bool patched;

        private static void PatchWear()
        {
            if (patched || originals == null || !originals.Exists(o => o.ByWear))
            {
                return;
            }
            patched = true;
            new Harmony("MaruMirai.M3AT.ApparelWear").Patch(
                AccessTools.Method(typeof(PawnApparelGenerator), nameof(PawnApparelGenerator.GenerateStartingApparelFor)),
                postfix: new HarmonyMethod(typeof(PackRarity), nameof(WearPostfix)));
        }

        internal static void SetItemValue(ClothingPackChoices.Item item, float value)
        {
            Original o = OriginalOf(item);
            if (o == null)
            {
                return;
            }
            if (Mathf.Abs(value - o.PackValue) < 0.0001f)
            {
                SettingsMod.Settings.packItemValues.Remove(item.defName);   // only values away from the pack's are kept
            }
            else
            {
                SettingsMod.Settings.packItemValues[item.defName] = value;
            }
            Apply();
        }
    }

    // The options' Apparel tab: at the top, the master multiplier for how often generated people wear the pack's clothes;
    // under it one full-width bar per group with its name, how many of its items are on and a checkbox for the whole group
    // (all on, all off, a dash when they differ). A bar's arrow opens the group: its chance multiplier, then each item's
    // checkbox with the item's own spawn chance slider.
    internal class ClothingPackTab
    {
        private Vector2 scroll;
        private float height;
        // Groups opened (by group name; not saved).
        internal static readonly HashSet<string> open = new HashSet<string>();

        private const float Head = 28f, SliderRow = 26f, Row = 24f, Pad = 6f, GroupGap = 4f, OpenGap = 10f, Indent = 26f;
        private const float ValueColumn = 100f;   // room for "0.05 → 0.075" at the right of a slider
        internal const float MostShare = 3f;   // the multipliers reach three times the pack's own weights

        internal void Draw(Rect rect)
        {
            Settings settings = SettingsMod.Settings;
            List<(string group, List<ClothingPackChoices.Item> items)> groups = Groups();
            Listing_Standard top = new Listing_Standard();
            top.Begin(rect);
            Text.Font = GameFont.Medium;
            Rect title = top.GetRect(Text.LineHeight);
            Widgets.Label(title, "M3AT_PackTitle".Translate());
            Text.Font = GameFont.Small;
            // Open all and Close all, at the title's right.
            string closeAll = "M3AT_PackCloseAll".Translate(), openAll = "M3AT_PackOpenAll".Translate();
            float closeWidth = Text.CalcSize(closeAll).x + 20f, openWidth = Text.CalcSize(openAll).x + 20f;
            if (Widgets.ButtonText(new Rect(title.xMax - closeWidth, title.y + 2f, closeWidth, 26f), closeAll))
            {
                open.Clear();
            }
            if (Widgets.ButtonText(new Rect(title.xMax - closeWidth - 6f - openWidth, title.y + 2f, openWidth, 26f), openAll))
            {
                foreach (var g in groups)
                {
                    open.Add(g.group);
                }
            }
            GUI.color = Color.gray;
            top.Label("M3AT_PackLine".Translate());
            GUI.color = Color.white;
            top.Gap(4f);
            if (settings != null)
            {
                Rect line = top.GetRect(SliderRow);
                float share = ShareSlider(line, "M3AT_PackGenerate".Translate(), settings.packGenerate, line.width * 0.4f, 0f);
                if (!Mathf.Approximately(share, settings.packGenerate))
                {
                    settings.packGenerate = share;
                    PackRarity.Apply();
                }
            }
            if (ClothingPackChoices.RestartNeeded())
            {
                GUI.color = ColorLibrary.Gold;
                top.Label("M3AT_PackRestart".Translate());
                GUI.color = Color.white;
            }
            top.GapLine(8f);
            float used = top.CurHeight;
            top.End();

            Rect outer = new Rect(rect.x, rect.y + used, rect.width, rect.height - used);
            Rect view = new Rect(0f, 0f, outer.width - 16f, Mathf.Max(height, outer.height - 4f));
            Widgets.BeginScrollView(outer, ref scroll, view);
            float y = 0f;
            foreach (var g in groups)
            {
                y = DrawGroup(new Rect(0f, y, view.width, 0f), g.group, g.items);
                y += open.Contains(g.group) ? OpenGap : GroupGap;
            }
            height = y;
            Widgets.EndScrollView();
        }

        // A labelled multiplier slider on one line, its value as a percentage of the pack's own weights at the right; returns the
        // new value, rounded to 5%. The label takes labelWidth; right is kept clear at the line's end (for the items' Reset), so
        // the bars and values line up with the items' below.
        private static float ShareSlider(Rect line, string label, float value, float labelWidth, float right)
        {
            Widgets.DrawHighlightIfMouseover(line);
            TooltipHandler.TipRegion(line, "M3AT_PackGenerateTip".Translate());
            string shown = value <= 0f ? "M3AT_PackNever".Translate().Resolve() : Mathf.RoundToInt(value * 100f) + "%";
            Rect name = new Rect(line.x, line.y, labelWidth, line.height);
            Text.Anchor = TextAnchor.MiddleLeft;
            Widgets.Label(name, label.Truncate(name.width - 6f));
            Text.Anchor = TextAnchor.MiddleRight;
            float valueRight = line.xMax - right - (right > 0f ? 6f : 0f);
            Widgets.Label(new Rect(valueRight - ValueColumn, line.y, ValueColumn, line.height), shown);
            Text.Anchor = TextAnchor.UpperLeft;
            Rect bar = new Rect(name.xMax, line.y + 7f, valueRight - ValueColumn - 8f - name.xMax, line.height - 7f);
            float result = Widgets.HorizontalSlider(bar, value, 0f, MostShare, middleAlignment: true);
            return Mathf.Round(result * 20f) / 20f;
        }

        private static List<(string, List<ClothingPackChoices.Item>)> Groups()
        {
            List<(string, List<ClothingPackChoices.Item>)> groups = new List<(string, List<ClothingPackChoices.Item>)>();
            foreach (ClothingPackChoices.Item item in ClothingPackChoices.Listed())
            {
                int at = groups.FindIndex(g => g.Item1 == item.group);
                if (at < 0)
                {
                    groups.Add((item.group, new List<ClothingPackChoices.Item>()));
                    at = groups.Count - 1;
                }
                groups[at].Item2.Add(item);
            }
            return groups;
        }

        // A group's name, M3AT_PackGroup_<group> where translated, else as the pack wrote it.
        private static string GroupName(string group)
        {
            string key = "M3AT_PackGroup_" + group.Replace(" ", "");
            return key.CanTranslate() ? key.Translate().Resolve() : group;
        }

        private static bool HasSlider(List<ClothingPackChoices.Item> items)
        {
            return items.Exists(PackRarity.Generates);
        }

        private static float ResetWidth()
        {
            Text.Font = GameFont.Tiny;
            float w = Text.CalcSize("M3AT_PackItemReset".Translate()).x + 12f;
            Text.Font = GameFont.Small;
            return w;
        }

        // Weights run 0.001 to 5 along the slider on a log scale (the pack's are 0.01-0.2, the game's own clothes 1), with the
        // far left 0; shares allowed run 0-100% evenly.
        private const float LeastWeight = 0.001f, MostWeight = 5f;

        private static float WeightToSlider(float w)
        {
            return w <= 0f ? 0f : Mathf.Lerp(0.02f, 1f, Mathf.InverseLerp(Mathf.Log10(LeastWeight), Mathf.Log10(MostWeight), Mathf.Log10(w)));
        }

        private static float SliderToWeight(float t)
        {
            if (t < 0.01f)
            {
                return 0f;
            }
            float w = Mathf.Pow(10f, Mathf.Lerp(Mathf.Log10(LeastWeight), Mathf.Log10(MostWeight), Mathf.InverseLerp(0.02f, 1f, t)));
            float step = Mathf.Pow(10f, Mathf.Floor(Mathf.Log10(w)) - 1f);   // two significant figures
            return Mathf.Round(w / step) * step;
        }

        private static string WeightText(float w)
        {
            return w <= 0f ? "0" : w.ToString(w < 0.01f ? "0.####" : w < 0.1f ? "0.###" : "0.##");
        }

        private static string ShareText(float a)
        {
            return Mathf.RoundToInt(a * 100f) + "%";
        }

        // One item's own value from bar.x on: a slider, the value and (if the multipliers change it) the value the game uses,
        // and a Reset while it differs from the pack's. An item that can't be generated says so instead.
        private static void ItemSlider(Rect line, ClothingPackChoices.Item item)
        {
            if (!PackRarity.ItemValues(item, out bool byAllow, out float own, out float pack, out float used))
            {
                GUI.color = Color.gray;
                Text.Anchor = TextAnchor.MiddleLeft;
                Widgets.Label(line, (ClothingPackChoices.IsOn(item) ? "M3AT_PackNotGenerated" : "M3AT_PackNotLoaded").Translate());
                Text.Anchor = TextAnchor.UpperLeft;
                GUI.color = Color.white;
                return;
            }
            string tip = PackRarity.ByWear(item) ? "M3AT_PackItemWearTip" : byAllow ? "M3AT_PackItemAllowTip" : "M3AT_PackItemWeightTip";
            TooltipHandler.TipRegion(line, tip.Translate(byAllow ? ShareText(pack) : WeightText(pack)));
            bool changed = Mathf.Abs(own - pack) > 0.0001f;
            float resetWidth = ResetWidth();
            Rect reset = new Rect(line.xMax - resetWidth, line.y + 2f, resetWidth, line.height - 4f);
            Text.Font = GameFont.Tiny;
            if (changed && Widgets.ButtonText(reset, "M3AT_PackItemReset".Translate()))
            {
                PackRarity.SetItemValue(item, pack);
                own = pack;
                changed = false;
            }
            Text.Font = GameFont.Small;
            string shown = byAllow ? ShareText(own) : WeightText(own);
            if (Mathf.Abs(used - own) > 0.00005f)
            {
                shown += " → " + (byAllow ? ShareText(used) : WeightText(used));
            }
            float valueRight = reset.x - 6f;
            Text.Anchor = TextAnchor.MiddleRight;
            if (changed)
            {
                GUI.color = ColorLibrary.Gold;   // away from the pack's
            }
            Widgets.Label(new Rect(valueRight - ValueColumn - 20f, line.y, ValueColumn + 20f, line.height), shown);
            GUI.color = Color.white;
            Text.Anchor = TextAnchor.UpperLeft;
            Rect bar = new Rect(line.x, line.y + 7f, Mathf.Max(40f, valueRight - ValueColumn - 8f - line.x), line.height - 7f);
            if (byAllow)
            {
                float now = Mathf.Round(Widgets.HorizontalSlider(bar, own, 0f, 1f, middleAlignment: true) * 100f) / 100f;
                if (Mathf.Abs(now - own) > 0.0001f)
                {
                    PackRarity.SetItemValue(item, now);
                }
            }
            else
            {
                float at = WeightToSlider(own);
                float t = Widgets.HorizontalSlider(bar, at, 0f, 1f, middleAlignment: true);
                if (Mathf.Abs(t - at) > 0.0001f)
                {
                    PackRarity.SetItemValue(item, SliderToWeight(t));
                }
            }
        }

        // Draws a group from the top of at, returning where it ends: its bar, and if open its multiplier and items.
        private static float DrawGroup(Rect at, string group, List<ClothingPackChoices.Item> items)
        {
            int on = items.FindAll(ClothingPackChoices.IsOn).Count;
            MultiCheckboxState state = on == items.Count ? MultiCheckboxState.On : on == 0 ? MultiCheckboxState.Off : MultiCheckboxState.Partial;
            bool opened = open.Contains(group);
            Rect head = new Rect(at.x, at.y, at.width, Head);
            Widgets.DrawLightHighlight(head);
            Widgets.DrawHighlightIfMouseover(head);
            Rect name = new Rect(head.x, head.y, head.width - 36f, head.height);
            const float icon = 14f;
            GUI.DrawTexture(new Rect(head.x + Pad, head.y + (Head - icon) / 2f, icon, icon), opened ? TexButton.Collapse : TexButton.Reveal);
            TooltipHandler.TipRegion(name, "M3AT_PackGroupOpenTip".Translate());
            if (Widgets.ButtonInvisible(name))
            {
                if (opened)
                {
                    open.Remove(group);
                }
                else
                {
                    open.Add(group);
                }
            }
            Text.Anchor = TextAnchor.MiddleLeft;
            Widgets.Label(new Rect(head.x + Pad + 20f, head.y, head.width - 80f, head.height), GroupName(group));
            GUI.color = Color.gray;
            Text.Anchor = TextAnchor.MiddleRight;
            Widgets.Label(new Rect(head.x, head.y, head.width - 36f, head.height), on + " / " + items.Count);
            GUI.color = Color.white;
            Text.Anchor = TextAnchor.UpperLeft;
            Rect groupBox = new Rect(head.xMax - 26f, head.y + 2f, 24f, 24f);
            TooltipHandler.TipRegion(groupBox, "M3AT_PackGroupTip".Translate());
            MultiCheckboxState picked = Widgets.CheckboxMulti(groupBox, state);
            if (picked != state)
            {
                bool all = state != MultiCheckboxState.On;   // any off: all on; all on: all off
                foreach (ClothingPackChoices.Item item in items)
                {
                    ClothingPackChoices.Set(item, all);
                }
            }
            if (!opened)
            {
                return head.yMax;
            }

            float y = head.yMax + 4f;
            float x = at.x + Indent, width = at.xMax - x;
            // The names take as much of the line as the group's longest (or the multiplier's label) needs, the sliders the rest,
            // each ending at the same place.
            float labelWidth = 0f;
            foreach (ClothingPackChoices.Item item in items)
            {
                labelWidth = Mathf.Max(labelWidth, Text.CalcSize(item.label.CapitalizeFirst()).x + 34f);
            }
            bool sliders = HasSlider(items) && SettingsMod.Settings != null;
            if (sliders)
            {
                labelWidth = Mathf.Max(labelWidth, Text.CalcSize("M3AT_PackGroupGenerate".Translate()).x + 12f);
            }
            labelWidth = Mathf.Min(labelWidth, width * 0.45f);
            if (sliders)
            {
                float was = PackRarity.GroupShare(group);
                float now = ShareSlider(new Rect(x, y, width, SliderRow), "M3AT_PackGroupGenerate".Translate(), was, labelWidth, ResetWidth());
                if (!Mathf.Approximately(now, was))
                {
                    PackRarity.SetGroupShare(group, now);
                    PackRarity.Apply();
                }
                y += SliderRow;
            }
            foreach (ClothingPackChoices.Item item in items)
            {
                Rect line = new Rect(x, y, width, Row);
                Rect box = sliders ? new Rect(x, y, labelWidth - 10f, Row) : new Rect(x, y, labelWidth, Row);
                bool was = ClothingPackChoices.IsOn(item);
                bool now = was;
                Widgets.CheckboxLabeled(box, item.label.CapitalizeFirst().Truncate(box.width - 30f), ref now);
                Widgets.DrawHighlightIfMouseover(box);
                TooltipHandler.TipRegion(box, "M3AT_PackItemTip".Translate(item.defName));
                if (now != was)
                {
                    ClothingPackChoices.Set(item, now);
                }
                if (sliders)
                {
                    ItemSlider(new Rect(x + labelWidth, y, width - labelWidth, Row), item);
                }
                y += Row;
            }
            // Under the footwear, the same option as the Options tab's "Draw fake shoes when dressed" (Settings.shoes): the plain shoes
            // M3AT puts on a pawn whose clothes cover body and legs, whatever it wears on its feet. It works at once.
            if (group == "Footwear" && SettingsMod.Settings != null)
            {
                y += 6f;
                string label = "M3AT_Shoes".Translate();
                Rect line = new Rect(x, y, Mathf.Min(width, Text.CalcSize(label).x + 40f), Row);
                bool shoesWas = SettingsMod.Settings.shoes;
                Widgets.CheckboxLabeled(line, label, ref SettingsMod.Settings.shoes);
                if (SettingsMod.Settings.shoes != shoesWas)
                {
                    SettingsMod.Settings.shoesChosen = true;
                }
                Widgets.DrawHighlightIfMouseover(line);
                TooltipHandler.TipRegion(line, "M3AT_ShoesTip".Translate() + "\n\n" + "M3AT_PackShoesTip".Translate());
                y += Row;
                string why = ShoeMods.OffReason();
                if (why != null)
                {
                    Text.Font = GameFont.Tiny;
                    GUI.color = Color.gray;
                    float h = Text.CalcHeight(why, width);
                    Widgets.Label(new Rect(x, y, width, h), why);
                    GUI.color = Color.white;
                    Text.Font = GameFont.Small;
                    y += h + 2f;
                }
            }
            return y;
        }
    }
}
