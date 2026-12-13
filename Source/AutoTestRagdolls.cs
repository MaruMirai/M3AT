#if AUTOTEST
using System.Collections;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // ragdolls: one colonist at a time felled where it stands, filmed close at normal speed through the fall and until it
    // lies still, to judge the ragdoll (Source/Ragdoll.cs): killed with no blow, shot in the head from in front, behind
    // and the side, clubbed, put down by anaesthetic after a light knock (downed, not dead: the livelier tone), and caught
    // in a shell's blast (flung). Each case films about four seconds of game time.
    internal static partial class AutoTest
    {
        private struct DollCase
        {
            public string name;
            public float angle;   // the blow's way, degrees clockwise from north (the way it travels); -1: none
            public int kind;      // 0 killed, no blow; 1 shot; 2 clubbed; 3 knocked and anaesthetised; 4 blast
        }

        private static IEnumerator RagdollsTest(string only)
        {
            DollCase[] cases =
            {
                new DollCase { name = "killed", angle = -1f, kind = 0 },
                new DollCase { name = "shot_front", angle = 0f, kind = 1 },
                new DollCase { name = "shot_back", angle = 180f, kind = 1 },
                new DollCase { name = "shot_side", angle = 90f, kind = 1 },
                new DollCase { name = "clubbed", angle = 0f, kind = 2 },
                new DollCase { name = "downed", angle = 270f, kind = 3 },
                new DollCase { name = "blast", angle = -1f, kind = 4 },
            };
            float distanceWas = lookDistance, heightWas = lookHeight, pitchWas = lookPitch;
            lookDistance = 4.5f;
            float.TryParse(LaunchEnv.Get("M3AT_DOLL_DIST") ?? "4.5", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out lookDistance);
            lookHeight = 0.4f;
            lookPitch = 18f;
            float yaw = 0f;
            float.TryParse(LaunchEnv.Get("M3AT_DOLL_YAW") ?? "60", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out yaw);
            try
            {
                foreach (DollCase c in cases)
                {
                    if (only != null && only != c.name)
                    {
                        continue;
                    }
                    ClearPatch();
                    ClearBodies();
                    Pawn pawn = NewPawn(middle, null);
                    Hold(pawn);
                    pawn.Rotation = Rot4.South;
                    Look(pawn, yaw);
                    lookAt = middle.ToVector3Shifted();
                    yield return WaitReal(3f);   // its hair built
                    yield return Ticks(20, "ragdolls " + c.name, pawn);
                    Note(c.name + ": " + pawn.LabelShort + ", body " + pawn.story?.bodyType?.defName);
                    yield return RecordNow();
                    // (the heart: a bullet to the brain took the head off)
                    BodyPartRecord heart = pawn.RaceProps.body.AllParts.FirstOrDefault(part => part.def == BodyPartDefOf.Heart);
                    switch (c.kind)
                    {
                        case 0:
                            pawn.Kill(null);
                            break;
                        case 1:
                            pawn.TakeDamage(new DamageInfo(DamageDefOf.Bullet, 40f, 99f, c.angle, null, heart));
                            break;
                        case 2:
                            pawn.TakeDamage(new DamageInfo(DamageDefOf.Blunt, 60f, 99f, c.angle, null, heart));
                            break;
                        case 3:
                            pawn.TakeDamage(new DamageInfo(DamageDefOf.Blunt, 3f, 0f, c.angle, null));
                            pawn.health.AddHediff(HediffDefOf.Anesthetic);
                            break;
                        case 4:
                            GenExplosion.DoExplosion(middle + new IntVec3(-1, 0, 1), map, 1.9f, DamageDefOf.Bomb, null, damAmount: 60);
                            break;
                    }
                    if (!pawn.Dead && c.kind != 3 && c.kind != 4)
                    {
                        pawn.Kill(null);   // (the hit didn't kill: dead anyway, its blow still recorded)
                    }
                    int born = Find.TickManager.TicksGame;
                    // The camera follows the body (a shot or blast throws it cells away).
                    yield return Unpaused(pawn, () =>
                    {
                        Thing body = pawn.Dead ? (Thing)pawn.Corpse : pawn;
                        if (body != null && body.Spawned)
                        {
                            lookAt = Vector3.Lerp(lookAt, body.DrawPos, 0.15f);
                        }
                        return Find.TickManager.TicksGame >= born + 240;
                    }, 12f);
                    yield return Shot(c.name + "_rest");   // (the body as it came to rest: with --stills, close with M3AT_DOLL_DIST)
                    Note(c.name + ": " + (pawn.Dead ? "dead" : pawn.Downed ? "downed" : "standing") + " after " + (Find.TickManager.TicksGame - born) + " ticks");
                    Check(c.name + ": went down", pawn.Dead || pawn.Downed, pawn.Dead ? "dead" : pawn.Downed ? "downed" : "standing");
                }
                ClearBodies();
                Note("Look at: each body falls under its own weight, the way it was hit, without limbs snapping, twisting forearms "
                    + "or shins, jitter or sliding once down, and comes to rest without a jump.");
            }
            finally
            {
                lookDistance = distanceWas;
                lookHeight = heightWas;
                lookPitch = pitchWas;
            }
        }
    }
}
#endif
