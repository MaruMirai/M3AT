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
                // M3AT_HAT_BOTH=1: tuned headgear too. M3AT_HAT_MODS: only these mods' (packageIds, comma separated).
                WalkFigures.BuildTunedHats = LaunchEnv.Get("M3AT_HAT_BOTH") == "1";
                WalkFigures.BuiltHatsChanged();
                string[] mods = (LaunchEnv.Get("M3AT_HAT_MODS") ?? "").ToLowerInvariant().Split(new[] { ',' }, System.StringSplitOptions.RemoveEmptyEntries);
                items = DefDatabase<ThingDef>.AllDefsListForReading.Where(d => d.IsApparel && WalkFigures.BuildsHat(d)
                    && (mods.Length == 0 || (d.modContentPack != null && mods.Contains(d.modContentPack.PackageId.ToLowerInvariant()))))
                    .OrderBy(d => d.defName).Take(most).ToList();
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
            // M3AT_HAT_BOTH=1: each pictured first as its stand-in (the option off for it) and then as the hat built
            // for it, tuned or not (BuildTunedHats), close from the front and three quarters (and 90 degrees round
            // each) and from the play camera: to judge the tuned matches against the built hats.
            if (LaunchEnv.Get("M3AT_HAT_BOTH") == "1")
            {
                WalkFigures.BuildTunedHats = true;
                // A race mod's headgear on a woman of its race, as the race mods take their clothes off anyone else
                // (RaceKindFor); the hat is then built for that race's head, as a player would see it.
                PawnKindDef kindNow = PawnKindDefOf.Colonist;
                foreach (ThingDef def in items)
                {
                    PawnKindDef kind = RaceKindFor(def.defName);
                    if (kind != kindNow)
                    {
                        pawn.Destroy();
                        Rand.PushState(20261210);
                        try
                        {
                            pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedGender: Gender.Female));
                        }
                        finally
                        {
                            Rand.PopState();
                        }
                        pawn.equipment.DestroyAllEquipment();
                        Spawn(pawn, middle);
                        pawn.Rotation = Rot4.South;
                        Hold(pawn);
                        Look(pawn, 0f);
                        kindNow = kind;
                        yield return WaitReal(2f);
                    }
                    pawn.apparel.DestroyAll();
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    if (!pawn.apparel.WornApparel.Any(a => a.def == def))
                    {
                        Note(def.defName + ": NOT WORN by " + pawn.kindDef.defName);
                    }
                    for (int pass = 0; pass < 2; pass++)
                    {
                        SettingsMod.Settings.builtHats = pass == 1;
                        WalkFigures.BuiltHatsChanged();
                        pawn.Drawer.renderer.SetAllGraphicsDirty();
                        float waited = 0f;
                        while (pass == 1 && !WalkFigures.BuiltHatShown(pawn, def) && waited < 20f)
                        {
                            yield return WaitReal(0.25f);
                            waited += 0.25f;
                        }
                        bool shown = pass == 1 && WalkFigures.BuiltHatShown(pawn, def);
                        built += shown ? 1 : 0;
                        if (pass == 0)
                        {
                            yield return Ticks(5, "builthats", pawn);
                            Note(def.defName + ": option off, drawn " + WalkFigures.GarmentsDrawnForTest(pawn));
                        }
                        if (pass == 1)
                        {
                            Note(def.defName + " (" + (def.modContentPack != null ? def.modContentPack.PackageId : "?") + "): " + (shown ? "built hat drawn" + (WalkFigures.BuiltHatHidesHair(pawn) ? ", hair left off" : ", hair tucked") : "NO built hat after " + waited + " s"));
                        }
                        string tag = pass == 0 ? "_si" : "_bh";
                        yield return Ticks(5, "builthats", pawn);
                        lookPitch = 10f;
                        lookDistance = 0.9f;
                        lookHeight = 1.0f;
                        foreach (float yaw in new[] { 0f })
                        {
                            lookYaw = yaw;
                            yield return Shot(def.defName + tag + "_" + (int)yaw);
                        }
                        lookPitch = LookPitch;
                        lookDistance = 1.6f;
                        lookYaw = 25f;
                        yield return Shot(def.defName + tag + "_play");
                    }
                }
                Note("built and drawn: " + built + " of " + items.Count);
                SettingsMod.Settings.builtHats = was;
                WalkFigures.BuildTunedHats = false;
                WalkFigures.BuiltHatsChanged();
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                lookPitch = LookPitch;
                lookYaw = 0f;
                yield break;
            }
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
                Note(def.defName + ": " + (off ? "stand-in, face " + (WalkFigures.FaceShownForTest(pawn) ? "shown" : "hidden") + ", drawn " + WalkFigures.GarmentsDrawnForTest(pawn) : "") + (off ? "" : shown ? "built hat drawn after " + waited.ToString("F2") + " s" + (WalkFigures.BuiltHatHidesHair(pawn) ? ", hair left off (covers the head)" : WalkFigures.BuiltHatTucks(pawn) ? ", hair cut under it" : ", hair NOT cut") : "no built hat after " + waited + " s (stand-in)"));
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
