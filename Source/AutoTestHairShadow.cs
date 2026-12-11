#if AUTOTEST
using System.Collections;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // The hair's shadow on the face (HairShadow.cs, MarusFace.frag.glsl mode 8) with the camera close, low and to the
        // side: Maru's close-up (Dec 9 2026) had it cut off in a straight line where the camera came level with the face's
        // front, his head bowed. A man with a fringe (Bob, or the hairstyle M3AT_HAIR names), his head bowed over a book (the read clip, held by the talk
        // hook), stills from a grid of pitches (degrees down; below zero from under the face) and turns round from in
        // front (degrees), close.
        private static IEnumerator HairShadowTest()
        {
            bool oneWas = oneView;
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight;
            Pawn pawn;
            Rand.PushState(20261210);
            try
            {
                pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer, forceGenerateNewPawn: true,
                    fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: Gender.Male));
            }
            finally
            {
                Rand.PopState();
            }
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(LaunchEnv.Get("M3AT_HAIR") ?? "Bob") ?? pawn.story.hairDef;
            pawn.equipment.DestroyAllEquipment();
            foreach (Apparel worn in new List<Apparel>(pawn.apparel.WornApparel))
            {
                if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead)
                    || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.Eyes))
                {
                    pawn.apparel.Remove(worn);
                    worn.Destroy();
                }
            }
            Spawn(pawn, middle);
            pawn.Rotation = Rot4.South;
            Hold(pawn);
            // M3AT_FACEOPTS sets face options for the run (e.g. celFace=false,hairShadow=false), put back after.
            Dictionary<System.Reflection.FieldInfo, object> optionsWere = SetTestOptions("M3AT_FACEOPTS");
            try
            {
                oneView = true;
                lookDistance = 0.85f;
                lookHeight = 0.95f;
                lookPitch = 20f;
                Look(pawn, 0f);
                yield return Ticks(5, "hairshadow", pawn);
                for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
                {
                    yield return WaitReal(1f);
                }
                WalkFigures.TalkTestPawn = pawn.thingIDNumber;
                WalkFigures.TalkTestClip = "read";
                WalkFigures.TalkTestSeconds = 0f;
                WalkFigures.AutoTalkAfresh(pawn);
                yield return Ticks(60, "hairshadow", pawn);
                Note("hair " + (pawn.story.hairDef != null ? pawn.story.hairDef.defName : "none"));
                foreach (float pitch in new[] { 20f, 0f, -20f })
                {
                    foreach (float turn in new[] { 0f, 30f, 55f, 75f, 90f })
                    {
                        lookPitch = pitch;
                        Look(pawn, turn);
                        yield return Ticks(2, "hairshadow", pawn);
                        yield return Shot("pitch" + pitch.ToString("0") + "_turn" + turn.ToString("0"));
                    }
                }
                Check("hairshadow", true, "Look: the hair's shadow a band under the fringe in every view, no straight hard edge across the face and no blotchy shade over most of it.");
            }
            finally
            {
                PutTestOptionsBack(optionsWere);
                WalkFigures.TalkTestClip = null;
                WalkFigures.TalkTestPawn = -1;
                oneView = oneWas;
                lookPitch = pitchWas;
                lookDistance = distanceWas;
                lookHeight = heightWas;
            }
        }
    }
}
#endif
