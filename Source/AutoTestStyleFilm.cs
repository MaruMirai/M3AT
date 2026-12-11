#if AUTOTEST
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // stylefilm[_<take>] (2026-12-11): the cut-out takes (AutoTestCutouts.cs: walking, jogging, wading, crawling,
    // swimming, falling, hauling, the guns, the melee fighters, the benches and instruments) filmed as plain videos, one
    // per take (film_<take>.mp4), each from its scene's first side, plus a limp and a hop on one leg. Made to film every
    // clip with its props on a body style (M3AT_BODYSTYLE=Humanoid), for the review page of every clip
    // (previews/style_anim_2026-12-11/); each video's .clips.txt says which clips were posed in each frame.
    internal static partial class AutoTest
    {
        private static IEnumerator StyleFilmTest(string only)
        {
            if (only != null && only.Length == 0)
            {
                only = null;
            }
            CutDaylight();
            int filmed = 0;
            foreach ((string name, Func<CutScene> make, int ticks) in StyleFilmTakes())
            {
                if (only != null && only != name)
                {
                    continue;
                }
                CutScene scene = null;
                try
                {
                    scene = make();
                }
                catch (Exception e)
                {
                    Note("film " + name + ": failed to set up: " + e.Message);
                }
                if (scene == null)
                {
                    continue;
                }
                IEnumerator run = StyleFilm(scene, ticks);
                while (run.MoveNext())
                {
                    yield return run.Current;
                }
                filmed++;
            }
            CutEnd();
            Check("stylefilm: filmed", filmed > 0, filmed + " takes");
        }

        private static IEnumerable<(string, Func<CutScene>, int)> StyleFilmTakes()
        {
            yield return ("run", CutSceneRunAnim, 240);
            yield return ("shoot", () => CutSceneShoot(false), 300);
            yield return ("swing", () => CutSceneSwing(false), 300);
            yield return ("carry", CutSceneCarry, 300);
            yield return ("revolver", CutSceneRevolver, 300);
            yield return ("spear", CutSceneSpear, 300);
            yield return ("chop", CutSceneChop, 300);
            yield return ("mine", CutSceneMine, 300);
            yield return ("cook", CutSceneCook, 300);
            yield return ("bow", CutSceneBow, 360);
            yield return ("punch", CutScenePunch, 300);
            yield return ("marine", CutSceneMarine, 300);
            yield return ("limp", () => StyleLimper("limp", false), 300);
            yield return ("hop", () => StyleLimper("hop", true), 300);
            foreach ((string name, Func<CutScene> make, int ticks) in CutNightTakes())
            {
                yield return (name, make, Mathf.Max(ticks, 300));
            }
        }

        // Walking back and forth with the left leg hurt (limp_L) or gone (hop_R: on the right foot).
        private static CutScene StyleLimper(string name, bool gone)
        {
            CutScene s = CutMover(name, new CutLook
            {
                gender = gone ? Gender.Male : Gender.Female, age = 34, hair = gone ? "Recruit" : "Bob", hairColour = "#5a3a22", skin = "#e0b896",
                wear = new[] { ("Apparel_BasicShirt", gone ? "#7a8aa0" : "#c87050"), ("Apparel_Pants", "#4a4438") },
            }, LocomotionUrgency.Walk);
            Pawn p = s.subjects[0];
            BodyPartRecord leg = p.health.hediffSet.GetNotMissingParts().FirstOrDefault(b => b.def == BodyPartDefOf.Leg && (b.untranslatedCustomLabel ?? "").Contains("left"));
            if (leg == null)
            {
                Note("film " + name + ": no left leg found");
                return s;
            }
            if (gone)
            {
                p.health.AddHediff(HediffMaker.MakeHediff(HediffDefOf.MissingBodyPart, p, leg), leg);
            }
            else
            {
                HediffDef bruise = DefDatabase<HediffDef>.GetNamedSilentFail("Bruise");
                for (int i = 0; i < 2 && bruise != null; i++)
                {
                    Hediff h = HediffMaker.MakeHediff(bruise, p, leg);
                    h.Severity = leg.def.hitPoints * 0.3f;
                    p.health.AddHediff(h, leg);
                }
            }
            Note("film " + name + ": downed " + p.Downed + ", moving " + p.health.capacities.GetLevel(PawnCapacityDefOf.Moving).ToString("F2"));
            return s;
        }

        // One take as a plain video: the scene's own camera (its first side, a little further out than the cut-outs', as
        // the video's lens is wider), settled first, then filmed for ticks.
        private static IEnumerator StyleFilm(CutScene s, int ticks)
        {
            HoldOthersAway(s.subjects);
            yield return CutWaitBuilt(s);
            lookYaw = s.yaws[0];
            lookPitch = s.pitch;
            lookDistance = s.distance * 1.15f;
            lookHeight = s.height;
            for (int t = 0; t < s.settle; t++)
            {
                s.each?.Invoke(t - s.settle);
                yield return CutTick();
                lookAt = s.focus();
            }
            int waited = 0;
            for (; s.ready != null && !s.ready() && waited < CutReadyMost; waited++)
            {
                s.each?.Invoke(-1);
                yield return CutTick();
                lookAt = s.focus();
            }
            StopRenderer();
            StartRecording("film_" + s.name);
            yield return RecordNow();
            for (int t = 0; t < ticks; t++)
            {
                s.each?.Invoke(t);
                if (Rendering)
                {
                    yield return RenderTick();
                    lookAt = Vector3.Lerp(lookAt, s.focus(), 0.15f);
                    Probe("film_" + s.name, s.subjects[0]);
                    yield return RenderFrameDue();
                }
                else
                {
                    yield return CutTick();
                    lookAt = Vector3.Lerp(lookAt, s.focus(), 0.15f);
                }
            }
            StopRenderer();
            Note("film_" + s.name + ".mp4: " + ticks + " ticks");
            CutTidy(s);
        }
    }
}
#endif
