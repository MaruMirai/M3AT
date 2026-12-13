using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Hats built from their sprites in the game (HatBuilder.cs; the builtHats option, on). Headgear on the hat layer
    // (Overhead) with no garment of its own is drawn as a hat built from its own sprites rather than the nearest garment
    // standing in for it, unless the player chose garments for it in the clothing tool or a garment names it (stands_for):
    // those are tuned matches, made by hand. A hat whose built hat was judged against its stand-in and kept
    // (SkinnedFigure.BuiltHatChecked, built_hats.txt) is built even where a garment names it: the garment is then the
    // fallback, drawn with the option off or until the hat is made. Each is built once per sprite and wearer's head (a race's head another size
    // is fitted to the human one first, as its hairstyles are: HairBuilder.HatForHead), on another thread (a few tenths
    // of a second each), at most HatBuildsAtOnce at a time; until it is made the stand-in is drawn. The built hat rides
    // the head bone, drawn as a race part is (DrawAddon), in the apparel's colour, and the hair is tucked under it as
    // under a hand-made hat (SkinnedFigure.UnderBuiltHat).
    public static partial class WalkFigures
    {
        private const int HatBuildsAtOnce = 2;
        // A built hat whose back (north) sprite covers at least this share of the 2D head leaves the hair off, as the 2D
        // art shows none: hoods, the plate helmet and full helmets (0.93-1.00 over VAE's, War Dogs', DMS's and URMC's;
        // caps and hats 0.40-0.89, which tuck it). Tucked, the fringe, standing 0.07 cells off the forehead, came through
        // a hood or helmet lying 0.015 off it (Maru, 2026-12-09: VAE's plate helmet and ghillie hood).
        private const float HatHidesHair = 0.92f;

        private sealed class BuiltHat
        {
            public volatile bool done;
            public bool counted;                // its end seen on the main thread (Finish)
            public ThingDef def;                // the apparel it was started for, for the log
            public bool hidesHair;              // its back sprite covers the 2D head (HatHidesHair): no hair under it
            public SkinnedFigure.Piece piece;   // null if it built nothing (or failed)
            public Color32[] atlas;             // its image, made a texture on the main thread
            public string error;
            public long ms;
        }

        private static readonly Dictionary<string, BuiltHat> builtHats = new Dictionary<string, BuiltHat>();
        private static readonly Dictionary<ThingDef, bool> buildsHat = new Dictionary<ThingDef, bool>();
        private static SkinnedFigure builtFor;   // the model they were built on: another, and they are built again
        private static int hatBuildsRunning;
        internal static int BuiltHatsVersion;    // raised as each is made, so the worn garments are worked out again (WornGarments)
        private static int pending;               // builds started and not yet seen finished on the main thread

        // Any build that has finished since the last look is taken in (texture, log, BuiltHatsVersion raised), so the
        // pawns wearing it work their garments out again. Each draw, before the worn garments (WornGarments): their
        // cached answer is only worked out again once a build is taken in, so it can't wait for that.
        internal static void TakeInBuiltHats()
        {
            if (pending == 0)
            {
                return;
            }
            foreach (BuiltHat b in builtHats.Values)
            {
                if (b.done && !b.counted)
                {
                    Finish(b);
                }
            }
        }

        internal static bool BuiltHatsOn
        {
            get { return SettingsMod.Settings == null || SettingsMod.Settings.builtHats; }
        }

        // Autotest only (builthats with M3AT_HAT_BOTH): tuned headgear (stands_for, the clothing tool's choices) is built
        // too, to judge the tuned match against the built hat.
        internal static bool BuildTunedHats;

        // The clothing tool's choice of the hat built from the apparel's sprites (Items window, "Built from its
        // pictures"): built even where a garment names it. No garment has this name, so ChosenStandIns takes it as none.
        public const string BuiltChoice = "^";

        // Headgear whose build gave nothing (Finish): drawn as its stand-in all the same, so counted as matched.
        private static readonly HashSet<string> builtNothing = new HashSet<string>();

        // Stand-ins by rule (2026-12-11, Maru: the builder stays the default, with rules for when the stand-in reads
        // better). Tested on the 333 hats judged by hand both ways (tonight's and the 12-10 pass's human-headed ones; the
        // measures and scoring in previews/night_2026-12-10/1_item_tuning/autorules/): together they take 15 of the 33
        // whose stand-in was judged better and 5 judged alike, and none of the 239 whose built hat was better.
        // - Face-only headgear: the south sprite covers FaceOnlyFace of the 2D face below the eyes, while the north covers
        //   under FaceOnlyBack of the head and the east under FaceOnlySide (masks, face bandanas, half masks, scout
        //   visors; built, a lump over the whole head or a bared scalp). Balaclavas, full gas masks and hooded helmets
        //   cover the back and stay built. The back's cutoff has little room: at 0.75 two hats built better were lost. Such
        //   headgear is scored as a mask from then on (SkinnedFigure.WornOverFace), so its stand-in is a mask, not a hat.
        // - Plain hats named as one of our garments (SkinnedFigure.NamedPlainHat: a beret, beanie, tuque or crown) and
        //   not over the face (FaceOnlyFace): the garment is cleaner; a "crown" that is a closed helmet stays built.
        // Tried and dropped: a front sprite dark over the face (a hood's shadowed opening) took 8 helmets built better
        // with black visors. Not for a hat checked by hand (built_hats.txt), the player's choice of its built hat, the
        // autotest's BuildTunedHats, or headgear with no stand-in to draw. Worked out once per build (sprite and head),
        // from the placed sprites as the builder would take them.
        private const float FaceOnlyFace = 0.4f, FaceOnlyBack = 0.65f, FaceOnlySide = 0.85f;
        private const string FaceOnlyRule = "face-only headgear";
        private static readonly HashSet<string> ruledKeys = new HashSet<string>();      // builds (sprite and head) a rule took
        private static readonly HashSet<string> ruledStandIn = new HashSet<string>();   // their apparel, for the content view

        // Whether the stand-in rules may decide for this apparel now (not checked by hand, not the player's pick).
        private static bool RulesMayDecide(ThingDef def)
        {
            return !BuildTunedHats && !skin.BuiltHatChecked(def) && !PickedBuilt(def);
        }

        private static string StandInRule(ThingDef def, HairBuilder.Sprites sprites, HairBuilder frame)
        {
            if (sprites == null || frame == null || !RulesMayDecide(def)
                || (skin.StandsFor(def).Length == 0 && skin.AutoStandInsFor(def).Length == 0))
            {
                return null;
            }
            float face = SkinnedFigure.FaceCoverShare(sprites, frame);
            if (face >= FaceOnlyFace && HeadCoverShare(sprites.px[2], frame.HeadMask(2)) < FaceOnlyBack
                && HeadCoverShare(sprites.px[1], frame.HeadMask(1)) < FaceOnlySide)
            {
                return FaceOnlyRule;
            }
            if (face < FaceOnlyFace && SkinnedFigure.NamedPlainHat(def))
            {
                return "named as a plain garment";
            }
            return null;
        }

        private static bool PickedBuilt(ThingDef def)
        {
            string choice;
            return SettingsMod.Settings != null && SettingsMod.Settings.clothingChoices != null
                && SettingsMod.Settings.clothingChoices.TryGetValue(def.defName, out choice) && choice == BuiltChoice;
        }
        internal static int BuiltNothingVersion;

        // Whether this apparel could be built as a hat at all: headgear on the hat layer with a worn sprite and no
        // garment of its own. The Items window offers "Built from its pictures" for these.
        internal static bool CanBuildHat(ThingDef def)
        {
            return def != null && def.apparel != null && skin != null && def.apparel.layers != null
                && def.apparel.layers.Contains(ApparelLayerDefOf.Overhead) && !string.IsNullOrEmpty(def.apparel.wornGraphicPath)
                && skin.GarmentOf(def) < 0;
        }

        // Whether it is built with no choice made for it in the clothing tool: what Automatic gives.
        internal static bool BuildsHatByDefault(ThingDef def)
        {
            return BuiltHatsOn && CanBuildHat(def) && (skin.StandsFor(def).Length == 0 || skin.BuiltHatChecked(def));
        }

        // Whether it is drawn as its built hat, as the content view counts it: built by the rules (BuildsHat) and not
        // known to have built nothing.
        internal static bool DrawnAsBuiltHat(ThingDef def)
        {
            return BuildsHat(def) && !builtNothing.Contains(def.defName) && !(ruledStandIn.Contains(def.defName) && RulesMayDecide(def));
        }

        // Whether a mod's (or race's) apparel was tuned by hand: any of it with no garment of its own named by a
        // garment's stands_for line, or its built hat checked and kept (built_hats.txt). A tuned mod's matches and built
        // hats all say (tuned), as the whole mod was checked over (Maru, 2026-12-10).
        internal static bool ClothesTuned(IEnumerable<ThingDef> apparel)
        {
            if (skin == null || apparel == null)
            {
                return false;
            }
            foreach (ThingDef d in apparel)
            {
                if (skin.GarmentOf(d) <= 0 && (skin.StandsFor(d).Length > 0 || skin.BuiltHatChecked(d)))
                {
                    return true;
                }
            }
            return false;
        }

        // Whether this apparel is drawn as a hat built from its sprites.
        internal static bool BuildsHat(ThingDef def)
        {
            if (!BuiltHatsOn || def == null || def.apparel == null || skin == null)
            {
                return false;
            }
            bool yes;
            if (buildsHat.TryGetValue(def, out yes))
            {
                return yes;
            }
            int[] chosen;
            string choice;
            bool picked = SettingsMod.Settings != null && SettingsMod.Settings.clothingChoices != null
                && SettingsMod.Settings.clothingChoices.TryGetValue(def.defName, out choice) && choice == BuiltChoice;
            yes = CanBuildHat(def)
                && (BuildTunedHats || picked || (!ChosenStandIns(skin, def, out chosen) && (skin.StandsFor(def).Length == 0 || skin.BuiltHatChecked(def))));
            buildsHat[def] = yes;
            return yes;
        }

        // The painting option changed: every built hat is built again (the next draw starts each anew).
        internal static void BuiltHatsRebuild()
        {
            builtHats.Clear();
            pending = 0;
            BuiltHatsChanged();
        }

        // The clothing tool's choices or the option changed: what is built is looked at again.
        internal static void BuiltHatsChanged()
        {
            buildsHat.Clear();
            BuiltHatsVersion++;
        }

        // The hat built for this apparel on this pawn, or null: not a built hat's, not made yet (it is started), or it
        // built nothing. Main thread.
        internal static SkinnedFigure.Piece BuiltHatOf(Pawn pawn, Apparel a)
        {
            if (a == null || !BuildsHat(a.def))
            {
                return null;
            }
            if (builtFor != skin)
            {
                builtHats.Clear();
                ruledKeys.Clear();
                pending = 0;
                builtFor = skin;
            }
            string path = a.def.apparel.wornGraphicPath;
            ApparelGraphicRecord rec;
            if (pawn?.story?.bodyType != null && ApparelGraphicRecordGetter.TryGetGraphicApparel(a, pawn.story.bodyType, false, out rec) && rec.graphic != null && !string.IsNullOrEmpty(rec.graphic.path))
            {
                path = rec.graphic.path;   // (a style's or variant's art)
            }
            string head = pawn?.story?.headType?.graphicPath ?? "";
            string key = path + "|" + head;
            if (ruledKeys.Contains(key) && RulesMayDecide(a.def))
            {
                return null;   // its stand-in, by rule (StandInRule)
            }
            BuiltHat b;
            if (builtHats.TryGetValue(key, out b))
            {
                if (!b.done)
                {
                    return null;
                }
                if (!b.counted)
                {
                    Finish(b);
                }
                return b.piece;
            }
            if (hatBuildsRunning >= HatBuildsAtOnce)
            {
                return null;   // asked again on a later draw
            }
            b = new BuiltHat { def = a.def };
            builtHats[key] = b;
            pending++;
            HairBuilder frame = null;
            HairBuilder.Sprites sprites = null;
            string rule = null;
            try
            {
                frame = skin.PrepareHatBuilds();
                sprites = frame != null ? HairBuilder.Read(path) : null;
                float drawScale;
                sprites = SkinnedFigure.HatSpritesPlaced(sprites, SkinnedFigure.HatOffsets(a.def, out drawScale), drawScale);   // as the game places it (drawData)
                string headKey;
                sprites = HairBuilder.HatForHead(sprites, pawn, out headKey);
                b.hidesHair = sprites != null && frame != null && CoversHead(sprites.px[2], frame.HeadMask(2));
                rule = StandInRule(a.def, sprites, frame);
            }
            catch (Exception e)
            {
                b.error = e.Message;
            }
            if (frame == null || sprites == null)
            {
                b.done = true;
                b.counted = true;
                pending = Math.Max(0, pending - 1);
                Log.Message(Tag + "the hat " + a.def.defName + " (" + path + ") can't be built from its sprites" + (b.error != null ? ": " + b.error : frame == null ? " (no hair builder)" : " (its sprites don't all read)") + ", so it is drawn as the garment standing in for it.");
                return null;
            }
            if (rule != null)
            {
                // Drawn as its stand-in by rule (StandInRule): not built, and not kept as a build, so a later pick of its built hat
                // in the clothing tool builds it.
                builtHats.Remove(key);
                ruledKeys.Add(key);
                if (rule == FaceOnlyRule && SkinnedFigure.WornOverFace.Add(a.def.defName))
                {
                    skin.ForgetStandIns(a.def);   // scored as a mask from now on (a face bandana took the tuque)
                    BuiltHatsVersion++;           // (the worn garments worked out again)
                }
                pending = Math.Max(0, pending - 1);
                if (ruledStandIn.Add(a.def.defName))
                {
                    BuiltNothingVersion++;   // (the content view counts it again)
                }
                Log.Message(Tag + "the hat " + a.def.defName + " is drawn as the garment standing in for it rather than built from its sprites (" + rule + ").");
                return null;
            }
            SkinnedFigure figure = skin;
            string name = a.def.defName;
            System.Threading.Interlocked.Increment(ref hatBuildsRunning);
            Task.Run(() =>
            {
                System.Diagnostics.Stopwatch watch = System.Diagnostics.Stopwatch.StartNew();
                try
                {
                    Color32[] atlas;
                    b.piece = figure.BuildHat(name, sprites, frame, out atlas);
                    b.atlas = b.piece != null ? atlas : null;
                }
                catch (Exception e)
                {
                    b.piece = null;
                    b.error = e.Message;
                }
                b.ms = watch.ElapsedMilliseconds;
                System.Threading.Interlocked.Decrement(ref hatBuildsRunning);
                b.done = true;
            });
            return null;
        }

        // A build that has finished, seen on the main thread: its texture made, the worn garments looked at again, and a
        // line in the log.
        private static void Finish(BuiltHat b)
        {
            ThingDef def = b.def;
            pending = Math.Max(0, pending - 1);
            Color32[] atlas = b.atlas;
            b.atlas = null;
            b.counted = true;
            BuiltHatsVersion++;
            if (b.piece == null)
            {
                if (builtNothing.Add(def.defName))
                {
                    BuiltNothingVersion++;
                }
                Log.Message(Tag + "the hat " + def.defName + " built nothing from its sprites" + (b.error != null ? " (" + b.error + ")" : "") + ", so it is drawn as the garment standing in for it.");
                return;
            }
            SkinnedFigure.HatTexture(b.piece, atlas, def.defName);
            // 2: tucked under it; 3: a hood, the hair squashed inside it, showing at its face and below it (HairUnderGlass.cs).
            b.piece.hideHair = SkinnedFigure.IsHood(def) ? 3 : b.hidesHair ? 1 : 2;
            Log.Message(Tag + "built the hat " + def.defName + " from its sprites in " + b.ms + " ms: " + b.piece.tris.Length / 3 + " triangles.");
        }

        // Whether a sprite covers at least HatHidesHair of the drawn-over head's outline (both Size square, rows top first).
        private static bool CoversHead(Color32[] px, bool[] head)
        {
            return HeadCoverShare(px, head) >= HatHidesHair;
        }

        // The share of the drawn-over head's outline a sprite covers (alpha 128 and up); 0 without either.
        private static float HeadCoverShare(Color32[] px, bool[] head)
        {
            if (px == null || head == null)
            {
                return 0f;
            }
            int all = 0, covered = 0;
            for (int i = 0; i < head.Length && i < px.Length; i++)
            {
                if (head[i])
                {
                    all++;
                    covered += px[i].a >= 128 ? 1 : 0;
                }
            }
            return all > 0 ? (float)covered / all : 0f;
        }

        // The built hat this pawn wears, as WornGarments last worked it out (call it first), and its apparel.
        private static SkinnedFigure.Piece BuiltHatOn(Pawn pawn, out Apparel apparel)
        {
            WornCache c;
            if (wornCaches.TryGetValue(pawn.thingIDNumber, out c) && c.builtHat != null && c.builtApparel != null)
            {
                apparel = c.builtApparel;
                return c.builtHat;
            }
            apparel = null;
            return null;
        }

#if AUTOTEST
        internal static bool BuiltHatShown(Pawn pawn, ThingDef def)
        {
            Apparel a;
            return BuiltHatOn(pawn, out a) != null && a.def == def;
        }

        // The garments drawn on the pawn for each worn apparel, named: "Def=Garment+Garment" ("own" first when it has its
        // own garment, as another mod's pack may give it), for the report.
        internal static string GarmentsDrawnForTest(Pawn pawn)
        {
            Apparel[] worn = new Apparel[skin.Pieces];
            WornGarments(pawn, worn);
            List<string> parts = new List<string>();
            foreach (Apparel a in pawn.apparel.WornApparel)
            {
                List<string> names = new List<string>();
                for (int g = 1; g < skin.Pieces; g++)
                {
                    if (worn[g] == a)
                    {
                        names.Add((skin.GarmentOf(a.def) == g ? "own " : "") + skin.PieceName(g));
                    }
                }
                parts.Add(a.def.defName + "=" + (names.Count > 0 ? string.Join("+", names.ToArray()) : "none"));
            }
            return string.Join(", ", parts.ToArray());
        }

        // Whether the face's layers are drawn on it with what it wears (HidesFace).
        internal static bool FaceShownForTest(Pawn pawn)
        {
            Apparel[] worn = new Apparel[skin.Pieces];
            GarmentMask mask = WornGarments(pawn, worn);
            return !skin.HidesFace(mask, worn);
        }

        internal static bool BuiltHatHidesHair(Pawn pawn)
        {
            Apparel a;
            SkinnedFigure.Piece hat = BuiltHatOn(pawn, out a);
            return hat != null && (hat.hideHair == 1 || (hat.hideHair == 3 && !SkinnedFigure.UnderGlass));
        }

        // Whether the hair drawn on it was cut under its built hat (the hair piece the figure drew isn't the style's whole).
        internal static bool BuiltHatTucks(Pawn pawn)
        {
            SkinnedFigure.Posed fig = skin.PosedFor(pawn.thingIDNumber);
            return fig != null && fig.builtHat != null && skin.HairCut(fig);
        }
#endif

        // The worn apparel drawn as a built hat and its hat (the first such), or null.
        // style: as WornGarmentsNow's; apparel with a garment made for this body only (only_on) is drawn as that.
        private static Apparel BuiltHatWorn(Pawn pawn, List<Apparel> all, string style, out SkinnedFigure.Piece hat)
        {
            hat = null;
            for (int i = 0; all != null && i < all.Count; i++)
            {
                if (skin.HasOnlyOn && skin.GarmentOn(all[i].def, style) > 0)
                {
                    continue;
                }
                SkinnedFigure.Piece built = BuiltHatOf(pawn, all[i]);
                if (built != null)
                {
                    hat = built;
                    return all[i];
                }
            }
            return null;
        }
    }
}
