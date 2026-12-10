#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // Hats built from their sprites (BuiltHats.cs, HatBuilder.cs): a man (fixed seed) with a shoulder-length
        // hairstyle wears each headgear the builder takes in turn (M3AT_HAT_ITEMS: defNames, comma separated; else every
        // loaded one, up to M3AT_HAT_MOST, 16), waits for its hat to be built (at most 20 seconds), checks it is drawn as
        // the built hat and the hair is cut under it, and pictures it close from the front, three quarters, the side and
        // behind, and from the play camera's height. Wants mods with hats: M3AT_ADD_MODS="OskarPotocki.VanillaFactionsExpanded.Core
        // VanillaExpanded.VAPPE VanillaExpanded.VARME Resurrectionem.CaneBellum".
        private static IEnumerator BuiltHatsTest()
        {
            Rand.PushState(20261111);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.apparel.DestroyAll();
            if (pawn.story != null)
            {
                pawn.story.bodyType = BodyTypeDefOf.Male;
                pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(LaunchEnv.Get("M3AT_HAT_HAIR") ?? "Bob") ?? pawn.story.hairDef;
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            yield return WaitReal(3f);
            List<ThingDef> items;
            string only = LaunchEnv.Get("M3AT_HAT_ITEMS");
            if (!string.IsNullOrEmpty(only))
            {
                items = only.Split(',').Select(n => DefDatabase<ThingDef>.GetNamedSilentFail(n.Trim())).Where(d => d != null).ToList();
            }
            else
            {
                int most;
                if (!int.TryParse(LaunchEnv.Get("M3AT_HAT_MOST"), out most))
                {
                    most = 16;
                }
                items = DefDatabase<ThingDef>.AllDefsListForReading.Where(d => d.IsApparel && WalkFigures.BuildsHat(d)).OrderBy(d => d.defName).Take(most).ToList();
            }
            Note(items.Count + " headgear to build: " + string.Join(", ", items.Select(d => d.defName)));
            // M3AT_HAT_OFF=1: the option off, so each is drawn as its stand-in (the hand-made garments' look), put back after.
            bool off = LaunchEnv.Get("M3AT_HAT_OFF") == "1", was = SettingsMod.Settings.builtHats;
            if (off)
            {
                SettingsMod.Settings.builtHats = false;
                WalkFigures.BuiltHatsChanged();
                Note("option off: stand-ins");
            }
            int built = 0;
            foreach (ThingDef def in items)
            {
                pawn.apparel.DestroyAll();
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                lookPitch = 10f;
                lookDistance = 0.9f;
                lookHeight = 1.0f;
                lookYaw = 0f;
                float waited = 0f;
                while (!off && !WalkFigures.BuiltHatShown(pawn, def) && waited < 20f)
                {
                    yield return WaitReal(0.25f);
                    waited += 0.25f;
                }
                bool shown = WalkFigures.BuiltHatShown(pawn, def);
                built += shown ? 1 : 0;
                Note(def.defName + ": " + (off ? "stand-in, face " + (WalkFigures.FaceShownForTest(pawn) ? "shown" : "hidden") : "") + (off ? "" : shown ? "built hat drawn after " + waited.ToString("F2") + " s" + (WalkFigures.BuiltHatHidesHair(pawn) ? ", hair left off (covers the head)" : WalkFigures.BuiltHatTucks(pawn) ? ", hair cut under it" : ", hair NOT cut") : "no built hat after " + waited + " s (stand-in)"));
                yield return Ticks(5, "builthats", pawn);
                foreach (float yaw in new[] { 0f, 35f, 90f, 180f })
                {
                    lookYaw = yaw;
                    yield return Shot(def.defName + "_" + (int)yaw);
                }
                lookPitch = LookPitch;
                lookDistance = 1.6f;
                lookYaw = 25f;
                yield return Shot(def.defName + "_play");
            }
            Note("built and drawn: " + built + " of " + items.Count);
            if (off)
            {
                SettingsMod.Settings.builtHats = was;
                WalkFigures.BuiltHatsChanged();
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }
    }
}
#endif
