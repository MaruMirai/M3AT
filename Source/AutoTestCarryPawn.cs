#if AUTOTEST
using System.Collections;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    internal static partial class AutoTest
    {
        // A pawn carrying a person, for lining up Blender renders of the carry clips with the game (2026-12-10,
        // dev_notes/handoff_style_props.md): a colonist stood still holding a downed colonist (carry_bridal) and then a
        // downed raider (carry_fireman, WalkFigures.Fireman: the held is hostile), each put out by anaesthetic so it is
        // downed without wounds. Pictured from the side the carrier faces (south) and 90 degrees round, after the carry
        // has eased in. Run with M3AT_BODYSTYLE for a styled carrier.
        private static IEnumerator CarryPawnTest()
        {
            string[] cases = { "bridal", "fireman" };
            for (int c = 0; c < cases.Length; c++)
            {
                ClearPatch();
                Pawn carrier = NewPawn(middle, null);
                HoldOthersAway(carrier);
                Pawn held;
                if (cases[c] == "fireman")
                {
                    Faction enemy = Find.FactionManager.RandomEnemyFaction(allowNonHumanlike: false);
                    held = PawnGenerator.GeneratePawn(PawnKindDefOf.Villager, enemy);
                    held.equipment?.DestroyAllEquipment();
                    Spawn(held, middle + IntVec3.East);
                }
                else
                {
                    held = NewPawn(middle + IntVec3.East, null);
                }
                held.health.AddHediff(HediffDefOf.Anesthetic);
                yield return Ticks(5, "carrypawn_" + cases[c], carrier);
                // Stood waiting, then the downed pawn put in its hands (as a rescue or capture picks it up).
                Job wait = JobMaker.MakeJob(JobDefOf.Wait, 4000);
                wait.playerForced = true;
                carrier.jobs.StartJob(wait, JobCondition.InterruptForced);
                bool took = carrier.carryTracker.TryStartCarry(held, 1, false) > 0;   // (the count overload despawns it first; the plain one refuses a spawned thing)
                carrier.Rotation = Rot4.South;
                Look(carrier, 0f);
                yield return WaitReal(2f);
                string clip = null;
                for (int i = 0; i < 8; i++)
                {
                    yield return Ticks(15, "carrypawn_" + cases[c], carrier);
                    clip = Field<string>(carrier, "carryClip") ?? clip;
                    if (i == 3 || i == 7)
                    {
                        yield return Shot("carrypawn_" + cases[c] + "_t" + (i + 1) * 15);
                    }
                }
                string want = "carry_" + cases[c];
                Check("carrying a pawn, " + cases[c], took && clip == want, "took " + took + ", clip " + (clip ?? "none") + ", held " + held.LabelShort
                    + (held.Faction != null ? " (" + held.Faction.Name + ")" : "") + ", downed " + held.Downed + ", carrier at " + carrier.Position + ", drawn at " + carrier.DrawPos.ToString("F3"));
                carrier.carryTracker.TryDropCarriedThing(carrier.Position, ThingPlaceMode.Near, out Thing dropped);
                carrier.jobs.EndCurrentJob(JobCondition.InterruptForced);
            }
        }
    }
}
#endif
