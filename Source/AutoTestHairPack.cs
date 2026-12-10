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
        // Hair packs: another mod's M3AThair folder listed as a content pack with a Hair part, and that part switching the
        // hair drawn between the pack's models and M3AT's built hair (Dec 2026; the first such pack, Roland's AFU hair for
        // M3AT, Workshop 3853436672, was drawn but never listed). Wants that pack and the AFU hair it is for:
        // M3AT_ADD_MODS="JintuziLamian.Hairstyle.AFUMenshairstyles JintuziLamian.Hairstyle.AFUWomenshairstyles Roland.AFUHair.M3AT".
        // M3AT_HAIR picks the style (a HairDef's defName; AFUhairF080, a high bun, by default). A woman with it, close from
        // the front and the side: the pack's, then M3AT's, then the pack's again, the choice cleared after.
        private static IEnumerator HairPackTest()
        {
            bool oneWas = oneView;
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight;
            AddOns.AddOn pack = ContentSources.Packs().FirstOrDefault(a => a.hairStyles > 0);
            Check("hairpack_listed", pack != null && pack.parts.Contains(ContentPart.Hair),
                pack == null ? "no content pack with hair styles (" + ContentSources.Packs().Count + " packs)"
                    : pack.name + " (" + pack.packageId + "): " + pack.hairStyles + " styles, parts " + string.Join(", ", pack.parts));
            if (pack == null)
            {
                yield break;
            }
            HairDef hair = DefDatabase<HairDef>.GetNamedSilentFail(LaunchEnv.Get("M3AT_HAIR") ?? "AFUhairF080");
            if (hair == null)
            {
                Check("hairpack_style", false, "no such HairDef");
                yield break;
            }
            Pawn pawn;
            Rand.PushState(20261209);
            try
            {
                pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer, forceGenerateNewPawn: true,
                    fixedBiologicalAge: 25f, fixedChronologicalAge: 25f, fixedGender: Gender.Female));
            }
            finally
            {
                Rand.PopState();
            }
            pawn.story.hairDef = hair;
            pawn.story.HairColor = new Color(0.75f, 0.45f, 0.25f);
            pawn.equipment.DestroyAllEquipment();
            foreach (Apparel worn in new List<Apparel>(pawn.apparel.WornApparel))
            {
                if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead))
                {
                    pawn.apparel.Remove(worn);
                    worn.Destroy();
                }
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Spawn(pawn, middle);
            pawn.Rotation = Rot4.South;
            Hold(pawn);
            try
            {
                oneView = true;
                lookDistance = 1.3f;
                lookHeight = 0.9f;
                lookPitch = 15f;
                string[] sides = { "pack", "m3at", "packagain" };
                for (int i = 0; i < sides.Length; i++)
                {
                    bool usePack = i != 1;
                    ContentSources.Set(pack.packageId, ContentPart.Hair, usePack);
                    Look(pawn, 0f);
                    yield return Ticks(5, "hairpack", pawn);
                    for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
                    {
                        yield return WaitReal(1f);
                    }
                    yield return Ticks(5, "hairpack", pawn);
                    foreach (float turn in new[] { 0f, 35f, 90f, 180f })
                    {
                        Look(pawn, turn);
                        yield return Ticks(2, "hairpack", pawn);
                        yield return Shot(sides[i] + "_turn" + turn.ToString("0"));
                    }
                    // Asked after the pictures: in stills mode the figure may be drawn only for them.
                    SkinnedFigure figure = WalkFigures.SkinForAddOns;   // here, as the models load on the first draw
                    Note(figure == null ? "no figure" : figure.HairStylesReadForTest(hair));
                    string from = figure != null ? figure.HairSourceOf(hair) : null;
                    bool fromPack = from != null && from != "built";
                    Check("hairpack_" + sides[i], from != null && fromPack == usePack,
                        hair.defName + " (" + hair.texPath + ") drawn from " + (from ?? "nothing yet") + ", Hair part set to " + (usePack ? "the pack's" : "M3AT's"));
                }
            }
            finally
            {
                ContentSources.Set(pack.packageId, ContentPart.Hair, null);
                oneView = oneWas;
                lookPitch = pitchWas;
                lookDistance = distanceWas;
                lookHeight = heightWas;
            }
        }
    }
}
#endif
