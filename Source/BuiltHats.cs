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
    // those are tuned matches, made by hand. Each is built once per sprite and wearer's head (a race's head another size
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
            yes = def.apparel.layers != null && def.apparel.layers.Contains(ApparelLayerDefOf.Overhead)
                && !string.IsNullOrEmpty(def.apparel.wornGraphicPath)
                && skin.GarmentOf(def) < 0
                && !ChosenStandIns(skin, def, out chosen)
                && skin.StandsFor(def).Length == 0;
            buildsHat[def] = yes;
            return yes;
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
            try
            {
                frame = skin.PrepareHatBuilds();
                sprites = frame != null ? HairBuilder.Read(path) : null;
                string headKey;
                sprites = HairBuilder.HatForHead(sprites, pawn, out headKey);
                b.hidesHair = sprites != null && frame != null && CoversHead(sprites.px[2], frame.HeadMask(2));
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
                Log.Message(Tag + "the hat " + def.defName + " built nothing from its sprites" + (b.error != null ? " (" + b.error + ")" : "") + ", so it is drawn as the garment standing in for it.");
                return;
            }
            SkinnedFigure.HatTexture(b.piece, atlas, def.defName);
            b.piece.hideHair = b.hidesHair ? 1 : 2;   // (2: tucked under it)
            Log.Message(Tag + "built the hat " + def.defName + " from its sprites in " + b.ms + " ms: " + b.piece.tris.Length / 3 + " triangles.");
        }

        // Whether a sprite covers at least HatHidesHair of the drawn-over head's outline (both Size square, rows top first).
        private static bool CoversHead(Color32[] px, bool[] head)
        {
            if (px == null || head == null)
            {
                return false;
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
            return all > 0 && covered >= HatHidesHair * all;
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
            return hat != null && hat.hideHair == 1;
        }

        // Whether the hair drawn on it was cut under its built hat (the hair piece the figure drew isn't the style's whole).
        internal static bool BuiltHatTucks(Pawn pawn)
        {
            SkinnedFigure.Posed fig = skin.PosedFor(pawn.thingIDNumber);
            return fig != null && fig.builtHat != null && skin.HairCut(fig);
        }
#endif

        // The worn apparel drawn as a built hat and its hat (the first such), or null.
        private static Apparel BuiltHatWorn(Pawn pawn, List<Apparel> all, out SkinnedFigure.Piece hat)
        {
            hat = null;
            for (int i = 0; all != null && i < all.Count; i++)
            {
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
