#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Globalization;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // The look a devlog2 pawn is given whatever the generator made of it (the same seed gave other people from run
        // to run, as the names taken already in the world change what it draws next): skin, hair colour, head, body
        // and age, picked by k from short lists of natural ones, so 0.5.0, the Chibi and the Humanoid show the same person.
        private static readonly Color[] PinSkins =
        {
            new Color(0.96f, 0.83f, 0.71f), new Color(0.80f, 0.60f, 0.45f), new Color(0.99f, 0.89f, 0.80f),
            new Color(0.55f, 0.37f, 0.25f), new Color(0.90f, 0.74f, 0.60f), new Color(0.38f, 0.25f, 0.17f),
        };
        private static readonly Color[] PinHairs =
        {
            new Color(0.30f, 0.20f, 0.12f), new Color(0.13f, 0.11f, 0.10f), new Color(0.62f, 0.45f, 0.24f),
            new Color(0.48f, 0.22f, 0.11f), new Color(0.82f, 0.70f, 0.45f), new Color(0.22f, 0.15f, 0.10f),
            new Color(0.58f, 0.57f, 0.55f),
        };
        private static readonly int[] PinAges = { 26, 34, 29, 41, 23, 37, 31 };

        private static void PinLook(Pawn pawn, int k)
        {
            pawn.story.skinColorOverride = PinSkins[k % PinSkins.Length];
            pawn.story.HairColor = PinHairs[k % PinHairs.Length];
            bool male = pawn.gender == Gender.Male;
            string[] heads = male ? new[] { "Male_AverageNormal", "Male_NarrowNormal", "Male_AveragePointy", "Male_AverageWide" }
                : new[] { "Female_AverageNormal", "Female_NarrowNormal", "Female_AveragePointy", "Female_AverageWide" };
            HeadTypeDef headType = DefDatabase<HeadTypeDef>.GetNamedSilentFail(heads[k % heads.Length]);
            if (headType != null)
            {
                pawn.story.headType = headType;
            }
            pawn.story.bodyType = male ? BodyTypeDefOf.Male : BodyTypeDefOf.Female;
            pawn.ageTracker.AgeBiologicalTicks = PinAges[k % PinAges.Length] * (long)GenDate.TicksPerYear + 100000;
        }

        // devlog2_<part> (2026-12-14 night, the 0.5.0 devlog pictures redone to Maru's notes): whole people and close
        // heads at fixed seeds, for 0.5.0 (this file copied into a worktree of the tag: written only from helpers 0.5.0
        // also has) against today's Chibi and Humanoid (M3AT_BODYSTYLE). Parts:
        //   faces   - six people in plain shirts, the face close from the front and three quarters (11:00).
        //   beards  - five bearded men, close from the front and three quarters, under a low morning sun from their left
        //             (07:00, M3AT_DEVLOG_HOUR to change it).
        //   clothes - fourteen outfits and armours in their stuffs' own colours, whole from three quarters and the front.
        //   helmets - visored helmets and hoods over long fringes, close from the front and three quarters.
        //   hair    - eight hairstyles bare-headed, close from three quarters, the side, the back and three quarters
        //             from above.
        // The camera's heights go with the pawn's drawn size and, for the Humanoid (a smaller head higher up), its own.
        private static IEnumerator DevlogTwoTest(string part)
        {
            bool humanoid = string.Equals(LaunchEnv.Get("M3AT_BODYSTYLE") ?? "", "Humanoid", System.StringComparison.OrdinalIgnoreCase);
            float hourWanted = part == "beards" ? 7f : 11f;
            float parsed;
            if (float.TryParse(LaunchEnv.Get("M3AT_DEVLOG_HOUR") ?? "", NumberStyles.Float, CultureInfo.InvariantCulture, out parsed))
            {
                hourWanted = parsed;
            }
            float hourNow = GenLocalDate.DayPercent(map) * 24f;
            float ahead = (hourWanted - hourNow + 48f) % 24f;
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + Mathf.RoundToInt(ahead * GenDate.TicksPerHour));
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            Note("devlog2 " + part + ": " + (humanoid ? "Humanoid" : "chibi") + ", hour " + (GenLocalDate.DayPercent(map) * 24f).ToString("0.0"));
            bool oneWas = oneView;
            oneView = true;
            // Face and head heights over the drawn size: the chibi's eyes at 1.12 (devlogcast); the Humanoid's head, since the
            // head ratio option (2026-12-13) about two thirds of the chibi's, its eyes at about 1.10 (not devlogcast's 1.23).
            float eyes = humanoid ? 1.10f : 1.12f;
            float head = humanoid ? 1.13f : 1.04f;   // the middle of the head with its hair
            float near = humanoid ? 0.55f : 0.85f;   // the face shots' distance over the size (the Humanoid's head is smaller)

            // Each look: name, gender (m/f), hair (or "" for the pawn's own), beard ("" none, "-" keep), apparel as
            // Def or Def@Stuff (the stuff's own colour; no dyes).
            string[][] looks;
            switch (part)
            {
                case "faces":
                    looks = new[]
                    {
                        new[] { "f1", "f", "Bob", "", "Apparel_BasicShirt@Cloth", "Apparel_Pants@Leather_Plain" },
                        new[] { "m1", "m", "Mop", "", "Apparel_CollarShirt@WoolSheep", "Apparel_Pants@Synthread" },
                        new[] { "f2", "f", "Long", "", "Apparel_CollarShirt@Synthread", "Apparel_Pants@Leather_Plain" },
                        new[] { "m2", "m", "Curly", "", "Apparel_BasicShirt@DevilstrandCloth", "Apparel_Pants@Cloth" },
                        new[] { "f3", "f", "Ponytails", "", "Apparel_BasicShirt@WoolAlpaca", "Apparel_Pants@Leather_Bear" },
                        new[] { "m3", "m", "Afro", "", "Apparel_CollarShirt@Cloth", "Apparel_Pants@Leather_Plain" },
                    };
                    break;
                case "beards":
                    looks = new[]
                    {
                        new[] { "full", "m", "Mop", "Full", "Apparel_BasicShirt@Cloth" },
                        new[] { "moustache", "m", "ShortCut", "Moustache", "Apparel_CollarShirt@WoolSheep" },
                        new[] { "muttonchops", "m", "Curly", "MuttonChops", "Apparel_BasicShirt@Synthread" },
                        new[] { "anchor", "m", "Parted", "Anchor", "Apparel_CollarShirt@Cloth" },
                        new[] { "wizard", "m", "Long", "Wizard", "Apparel_BasicShirt@WoolAlpaca" },
                    };
                    break;
                case "clothes":
                    looks = new[]
                    {
                        new[] { "rancher", "m", "ShortCut", "Boxed", "Apparel_CollarShirt@Cloth", "Apparel_Pants@Synthread", "Apparel_Jacket@Leather_Plain", "Apparel_CowboyHat@Leather_Plain" },
                        new[] { "duster", "f", "Long", "", "Apparel_BasicShirt@WoolSheep", "Apparel_Pants@Leather_Bear", "Apparel_Duster@Leather_Plain" },
                        new[] { "parka", "m", "Curly", "", "Apparel_BasicShirt@Cloth", "Apparel_Pants@Leather_Plain", "Apparel_Parka@WoolMuffalo", "Apparel_Tuque@WoolSheep" },
                        new[] { "ruffle", "f", "Bob", "", "Apparel_ShirtRuffle@Cloth", "Apparel_Pants@DevilstrandCloth", "Apparel_HatLadies@Cloth" },
                        new[] { "labcoat", "m", "Parted", "", "Apparel_CollarShirt@Synthread", "Apparel_Pants@Cloth", "Apparel_LabCoat@Synthread" },
                        new[] { "robe", "f", "Ponytails", "", "Apparel_Robe@WoolAlpaca", "Apparel_Flophat@Cloth" },
                        new[] { "tribal", "m", "Mop", "", "Apparel_TribalA@Leather_Plain", "Apparel_TribalHeaddress@Leather_Bear" },
                        new[] { "royal", "f", "FancyBun", "", "Apparel_CollarShirt@Hyperweave", "Apparel_Pants@Synthread", "Apparel_VestRoyal@Hyperweave", "Apparel_Cape@Hyperweave", "Apparel_Coronet@Gold" },
                        new[] { "headwrap", "m", "ShortCut", "", "Apparel_BasicShirt@Cloth", "Apparel_Pants@Leather_Camel", "Apparel_Broadwrap@Cloth", "Apparel_Headwrap@Cloth" },
                        new[] { "flak", "f", "Bob", "", "Apparel_BasicShirt@Cloth", "Apparel_FlakPants", "Apparel_FlakJacket", "Apparel_AdvancedHelmet" },
                        new[] { "plate", "m", "Curly", "Full", "Apparel_BasicShirt@Cloth", "Apparel_Pants@Leather_Plain", "Apparel_PlateArmor@Steel", "Apparel_SimpleHelmet@Steel" },
                        new[] { "recon", "f", "Long", "", "Apparel_ArmorRecon", "Apparel_ArmorHelmetRecon" },
                        new[] { "marine", "m", "Mop", "", "Apparel_PowerArmor", "Apparel_PowerArmorHelmet" },
                        new[] { "cataphract", "f", "Bob", "", "Apparel_ArmorCataphract", "Apparel_ArmorHelmetCataphract" },
                    };
                    break;
                case "helmets":
                    looks = new[]
                    {
                        new[] { "recon", "f", "Bob", "", "Apparel_BasicShirt@Cloth", "Apparel_ArmorHelmetRecon" },
                        new[] { "vacsuit", "m", "Afro", "", "Apparel_BasicShirt@Synthread", "Apparel_VacsuitHelmet" },
                        new[] { "marine", "f", "Long", "", "Apparel_BasicShirt@Cloth", "Apparel_PowerArmorHelmet" },
                        new[] { "hood", "m", "Mop", "", "Apparel_BasicShirt@WoolSheep", "Apparel_HatHood@Cloth" },
                        new[] { "cataphract", "f", "Ponytails", "", "Apparel_BasicShirt@Cloth", "Apparel_ArmorHelmetCataphract" },
                        new[] { "mechcommander", "m", "Curly", "", "Apparel_BasicShirt@Cloth", "Apparel_ArmorHelmetMechCommander" },
                    };
                    break;
                case "hair":
                    looks = new[]
                    {
                        new[] { "long", "f", "Long", "", "Apparel_BasicShirt@Cloth" },
                        new[] { "afro", "m", "Afro", "", "Apparel_BasicShirt@WoolSheep" },
                        new[] { "ponytails", "f", "Ponytails", "", "Apparel_BasicShirt@Synthread" },
                        new[] { "mop", "m", "Mop", "", "Apparel_BasicShirt@Cloth" },
                        new[] { "braidedknot", "f", "BraidedKnot", "", "Apparel_BasicShirt@WoolAlpaca" },
                        new[] { "curly", "m", "Curly", "", "Apparel_BasicShirt@Cloth" },
                        new[] { "pigtails", "f", "Pigtails", "", "Apparel_BasicShirt@Cloth" },
                        new[] { "mohawk", "m", "Mohawk", "", "Apparel_BasicShirt@Synthread" },
                        new[] { "wavy", "f", "Wavy", "", "Apparel_BasicShirt@Cloth" },
                        new[] { "locks", "m", "Locks", "", "Apparel_BasicShirt@WoolSheep" },
                        new[] { "fancybun", "f", "FancyBun", "", "Apparel_BasicShirt@Synthread" },
                        new[] { "senorita", "f", "Senorita", "", "Apparel_BasicShirt@Cloth" },
                        new[] { "flowy", "f", "Flowy", "", "Apparel_BasicShirt@WoolAlpaca" },
                        new[] { "princess", "f", "Princess", "", "Apparel_BasicShirt@Cloth" },
                    };
                    break;
                default:
                    Note("devlog2: no part " + part);
                    oneView = oneWas;
                    yield break;
            }
            for (int c = 0; c < looks.Length; c++)
            {
                string[] look = looks[c];
                Gender want = look[1] == "m" ? Gender.Male : Gender.Female;
                Pawn pawn = null;
                for (int tries = 0; tries < 40; tries++)
                {
                    Rand.PushState(20261214 + c * 1013 + tries * 101 + part.Length * 7919);
                    try
                    {
                        pawn = NewPawn(middle, null);
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    if (pawn.gender == want && pawn.ageTracker.AgeBiologicalYears >= 20 && pawn.ageTracker.AgeBiologicalYears <= 55)
                    {
                        break;
                    }
                    pawn.Destroy();
                    pawn = null;
                }
                if (pawn == null)
                {
                    Note("devlog2 " + part + ": no pawn for " + look[0]);
                    continue;
                }
                PinLook(pawn, c + part.Length);
                if (look[2].Length > 0)
                {
                    HairDef hair = DefDatabase<HairDef>.GetNamedSilentFail(look[2]);
                    if (hair != null)
                    {
                        pawn.story.hairDef = hair;
                    }
                    else
                    {
                        Note("devlog2 " + look[0] + ": no hair " + look[2]);
                    }
                }
                if (look[3] != "-" && pawn.style != null)
                {
                    BeardDef beard = look[3].Length > 0 ? DefDatabase<BeardDef>.GetNamedSilentFail(look[3]) : BeardDefOf.NoBeard;
                    if (beard != null)
                    {
                        pawn.style.beardDef = beard;
                    }
                }
                pawn.apparel.DestroyAll();
                for (int i = 4; i < look.Length; i++)
                {
                    string[] bits = look[i].Split('@');
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(bits[0]);
                    if (def == null)
                    {
                        Note("devlog2 " + look[0] + ": not loaded: " + bits[0]);
                        continue;
                    }
                    ThingDef stuff = null;
                    if (def.MadeFromStuff)
                    {
                        stuff = bits.Length > 1 ? DefDatabase<ThingDef>.GetNamedSilentFail(bits[1]) : null;
                        if (stuff == null || !GenStuff.AllowedStuffsFor(def).Contains(stuff))
                        {
                            stuff = GenStuff.DefaultStuffFor(def);
                        }
                    }
                    // Seeded, so pieces whose colour is drawn at random (armour, helmets) come out alike in every run.
                    Apparel worn;
                    Rand.PushState(GenText.StableStringHash(def.defName) + c * 31);
                    try
                    {
                        worn = (Apparel)ThingMaker.MakeThing(def, stuff);
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    pawn.apparel.Wear(worn, false);
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                Note("devlog2 " + part + " " + look[0] + ": " + pawn.LabelShort + ", " + pawn.gender + ", age " + pawn.ageTracker.AgeBiologicalYears
                    + ", hair " + (pawn.story.hairDef?.defName ?? "-") + ", beard " + (pawn.style?.beardDef?.defName ?? "-")
                    + ", worn " + string.Join(" ", pawn.apparel.WornApparel.ConvertAll(a => a.def.defName + (a.Stuff != null ? "@" + a.Stuff.defName : ""))));
                pawn.jobs.StopAll();
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.drafter.Drafted = true;   // standing up and looking ahead (held waiting, the head hung)
                pawn.Rotation = Rot4.South;
                float size = WalkFigures.SizeForApi(pawn);
                string scen = "devlog2_" + part;
                Look(pawn, 0f);
                yield return Ticks(30, scen, pawn);
                yield return WaitReal(3f);   // built hair and beards
                yield return Ticks(20, scen, pawn);
                string who = (c + 1).ToString("00") + "_" + look[0];
                if (part == "clothes")
                {
                    lookDistance = 2.5f;
                    lookHeight = 0.62f * size;
                    lookPitch = 14f;
                    Look(pawn, 35f);
                    yield return Ticks(8, scen, pawn);
                    yield return Shot(who + "_body_34");
                    Look(pawn, 0f);
                    yield return Ticks(8, scen, pawn);
                    yield return Shot(who + "_body_front");
                    Look(pawn, -35f);
                    yield return Ticks(8, scen, pawn);
                    yield return Shot(who + "_body_34r");
                }
                else if (part == "hair")
                {
                    lookDistance = (humanoid ? 0.45f : 0.85f) * size;
                    lookHeight = head * size;
                    float[] yaws = { 35f, 90f, 180f, -35f, 0f };
                    float[] pitches = { 8f, 8f, 10f, 26f, 6f };
                    string[] views = { "34", "side", "back", "34high", "front" };
                    for (int v = 0; v < yaws.Length; v++)
                    {
                        lookPitch = pitches[v];
                        Look(pawn, yaws[v]);
                        yield return Ticks(8, scen, pawn);
                        yield return Shot(who + "_" + views[v]);
                    }
                }
                else
                {
                    // faces, beards, helmets: the face close
                    lookDistance = near * size * (part == "helmets" ? 1.15f : 1f);
                    lookHeight = (part == "helmets" ? (eyes + head) * 0.5f : eyes) * size;
                    // Today's idle holds the head a little bowed: a camera a little under the eyes and nearly level
                    // still sees the face whole.
                    lookPitch = part == "helmets" ? 14f : 3f;
                    if (part != "helmets")
                    {
                        lookHeight -= 0.03f * size;
                    }
                    Look(pawn, 0f);
                    yield return Ticks(8, scen, pawn);
                    yield return Shot(who + "_front");
                    Look(pawn, 35f);
                    yield return Ticks(8, scen, pawn);
                    yield return Shot(who + "_34");
                    if (part == "helmets")
                    {
                        lookPitch = 32f;
                        Look(pawn, 20f);
                        yield return Ticks(8, scen, pawn);
                        yield return Shot(who + "_above");
                    }
                }
                lookPitch = LookPitch;
                pawn.Destroy();
            }
            oneView = oneWas;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }
    }
}
#endif
