#if AUTOTEST
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.AI.Group;

namespace M3AT
{
    // Workshop screenshots (2026-12-10 night, 2_screenshots): whole scenes photographed offscreen (Api.CaptureView) at
    // 2560x1440, the Steam gallery's 16:9, with no interface, motes or campfire smoke.
    //
    // showbase (`./autotest.sh showbase --load "<save>" --stills`): a loaded colony, photographed as it goes about its day.
    // At each hour of M3AT_SHOW_HOURS (default 10,17,21) the save runs on a while (Superfast) so the colonists are busy at
    // something, then: wide shots round the colony's buildings (perspective, from four sides, roofs on and off), IsoRim's
    // own isometric play camera at two zooms, each room the game names (bedroom, dining room, workshop...) from above with
    // the roofs off, and every colonist and colony animal close and at middle distance, the camera turned to see their
    // face and moved round until no wall stands between. M3AT_SHOW_STAGE (default party,raid; none for nothing) stages
    // a party (the game's own gathering) and a raid at the colony's edge fought by drafted colonists, each photographed
    // as it goes. The colony's layout (rooms, colonists, bounds) is noted in the report. Nothing is saved.
    //
    // showcase[_<scene>] (quick test map): scenes staged for the gallery. Each is photographed from a low perspective
    // camera on both sides and from IsoRim's isometric camera, at golden hour or midday.
    internal static partial class AutoTest
    {
        private const int ShowWidth = 2560, ShowHeight = 1440;
        private const float ShowFov = 40f;
        private static string showDir;     // the folder this part's photos go in (under the run's)
        private static int showTaken;

        // ---- photos ----

        // A perspective camera distance cells from the target (target.y its height), turned to yaw (0 looks north) and
        // pitch degrees down. The game's own view is kept on the same place (the map's drawing of what changed is only made
        // again where that view looks, so photos elsewhere showed the old one).
        private static IsoRim.ViewPose ShowEye(Vector3 target, float yaw, float pitch, float distance, float fov = ShowFov)
        {
            Vector3 forward = new Vector3(Mathf.Sin(yaw * Mathf.Deg2Rad), 0f, Mathf.Cos(yaw * Mathf.Deg2Rad));
            Vector3 eye = target - forward * (distance * Mathf.Cos(pitch * Mathf.Deg2Rad)) + Vector3.up * (distance * Mathf.Sin(pitch * Mathf.Deg2Rad));
            lookAt = new Vector3(target.x, 0f, target.z);
            lookYaw = yaw;
            lookPitch = Mathf.Max(5f, pitch);
            lookHeight = target.y;
            lookDistance = distance;
            return IsoRim.ViewPose.FromEye(eye, yaw, pitch, fov);
        }

        // IsoRim's own play camera: orthographic, at the player's pitch, orthoSize cells from the picture's middle to its top.
        private static IsoRim.ViewPose ShowIso(Vector3 focus, float orthoSize, float yaw = 0f)
        {
            lookAt = new Vector3(focus.x, 0f, focus.z);
            lookYaw = yaw;
            lookPitch = Mathf.Clamp(IsoRim.IsoRimMod.Settings.isoPitch, 5f, 89f);
            lookHeight = 0f;
            lookDistance = orthoSize * 2f;
            return IsoRim.ViewPose.Orbit(new Vector3(focus.x, 0f, focus.z), yaw, Mathf.Clamp(IsoRim.IsoRimMod.Settings.isoPitch, 1f, 89f), false, orthoSize);
        }

        // The photos come from the main view by default (2026-12-14 night): the main camera put on the photo's pose
        // (Pose returns showMainPose) and the window's picture taken (Api.RequestSceneImage, no interface), at the window's
        // own size. IsoRim's offscreen photo (Api.CaptureView) makes no scene grabs, so our screen-space outline came out
        // there as a plain lighter silhouette with no lines inside the figure or at clothing edges: every gallery photo of
        // 2026-12-10 had it. M3AT_SHOW_VIEW=photo takes them the old way (2560x1440 whatever the window).
        private static IsoRim.ViewPose? showMainPose;

        private static bool ShowMainView()
        {
            return LaunchEnv.Get("M3AT_SHOW_VIEW") != "photo";
        }

        private static IEnumerator ShowPhoto(string name, IsoRim.ViewPose view)
        {
            ClearMotes();
            ClearFlecks();
            if (ShowMainView())
            {
                yield return ShowMainPhoto(name, view);
                yield break;
            }
            yield return null;
            yield return null;
            string file = Path.Combine(showDir, name + ".png");
            bool done = false;
            bool asked = IsoRim.Api.CaptureView(map, view, new IsoRim.CaptureViewOptions { Width = ShowWidth, Height = ShowHeight }, tex =>
            {
                if (tex != null)
                {
                    File.WriteAllBytes(file, tex.EncodeToPNG());
                    UnityEngine.Object.Destroy(tex);
                }
                done = true;
            });
            for (int i = 0; asked && i < 200 && !done; i++)
            {
                yield return null;
            }
            if (asked && done)
            {
                showTaken++;
            }
            else
            {
                Note("show: photo not taken: " + name);
            }
        }

        private static IEnumerator ShowMainPhoto(string name, IsoRim.ViewPose view)
        {
            showMainPose = view;
            float fovWas = cutViewFov;
            // A few frames for the view to settle on the pose (the map's drawing is only made again where the main view
            // looks, and the outline's grabs follow the camera).
            for (int i = 0; i < 4; i++)
            {
                yield return null;
            }
            string file = Path.Combine(showDir, name + ".png");
            bool done = false;
            bool asked = IsoRim.Api.RequestSceneImage(tex =>
            {
                if (tex != null)
                {
                    File.WriteAllBytes(file, tex.EncodeToPNG());
                    UnityEngine.Object.Destroy(tex);
                }
                done = true;
            }, new IsoRim.SceneImageOptions { IncludeOverlays = false });
            for (int i = 0; asked && i < 200 && !done; i++)
            {
                yield return null;
            }
            showMainPose = null;
            cutViewFov = fovWas;
            if (asked && done)
            {
                showTaken++;
            }
            else
            {
                Note("show: main view picture not taken: " + name);
            }
        }

        private static void ShowFolder(string name)
        {
            showDir = Path.Combine(outDir, name);
            Directory.CreateDirectory(showDir);
        }

        // The hour of the day set (the ticks moved on, nothing simulated) and a clear sky.
        private static void ShowHour(float hour)
        {
            float now = GenLocalDate.HourFloat(map);
            int ahead = Mathf.RoundToInt(((hour - now + 48f) % 24f) * GenDate.TicksPerHour);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ahead);
            ShowClearSky();
        }

        private static void ShowClearSky()
        {
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            map.weatherManager.curWeatherAge = 10000;
        }

        // The game run at Superfast for ticks game ticks (at most seconds of real time), then paused. each runs every frame.
        private static IEnumerator ShowRun(int ticks, float seconds, Action each = null)
        {
            int until = Find.TickManager.TicksGame + ticks;
            float end = Time.realtimeSinceStartup + seconds;
            while (Find.TickManager.TicksGame < until && Time.realtimeSinceStartup < end)
            {
                CloseMessageBoxes();
                Find.TickManager.CurTimeSpeed = TimeSpeed.Superfast;
                each?.Invoke();
                yield return null;
            }
            Pause();
            foreach (Pawn p in map.mapPawns.AllPawnsSpawned)
            {
                p.Drawer?.tweener?.ResetTweenedPosToRoot();
            }
        }

        // Stepped a tick a frame (each pawn put where the game has it), each run every tick.
        private static IEnumerator ShowStep(int ticks, Action each = null)
        {
            for (int t = 0; t < ticks; t++)
            {
                each?.Invoke();
                Find.TickManager.DoSingleTick();
                foreach (Pawn p in map.mapPawns.AllPawnsSpawned)
                {
                    p.Drawer?.tweener?.ResetTweenedPosToRoot();
                }
                yield return null;
            }
        }

        private static IEnumerator ShowWaitHair()
        {
            for (int wait = 0; wait < 80 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(0.25f);
            }
        }

        // Nothing tall (a wall, rock, a closed building) on the ground line from a to b, past the first and last half cell.
        private static bool ShowClear(Vector3 a, Vector3 b)
        {
            Vector3 d = b - a;
            d.y = 0f;
            float length = d.magnitude;
            for (float s = 0.6f; s < length - 0.4f; s += 0.35f)
            {
                IntVec3 c = (a + d * (s / length)).ToIntVec3();
                if (!c.InBounds(map))
                {
                    return false;
                }
                Building e = c.GetEdifice(map);
                if (e != null && (e.def.passability == Traversability.Impassable || e.def.fillPercent >= 0.75f || e is Building_Door))
                {
                    return false;
                }
            }
            return true;
        }

        // The yaw for a camera distance cells off that sees the pawn's front (turned off by up to 90 degrees each way until
        // nothing stands between), or null if every side is blocked.
        private static float? ShowFaceYaw(Pawn p, float distance, float pitch, float lean)
        {
            float facing = p.Rotation.AsAngle;
            foreach (float off in new[] { lean, -lean, 0f, lean * 2.5f, -lean * 2.5f, 70f, -70f, 95f, -95f })
            {
                float yaw = facing + 180f + off;
                Vector3 forward = new Vector3(Mathf.Sin(yaw * Mathf.Deg2Rad), 0f, Mathf.Cos(yaw * Mathf.Deg2Rad));
                Vector3 eyeGround = p.DrawPos - forward * (distance * Mathf.Cos(pitch * Mathf.Deg2Rad));
                if (ShowClear(p.DrawPos, eyeGround))
                {
                    return yaw;
                }
            }
            return null;
        }

        private static string ShowName(Pawn p)
        {
            string n = p.LabelShort ?? p.def.defName;
            return new string(n.Where(char.IsLetterOrDigit).ToArray()).ToLowerInvariant();
        }

        private static List<float> ShowHours()
        {
            string v = LaunchEnv.Get("M3AT_SHOW_HOURS");
            List<float> hours = new List<float>();
            foreach (string h in (string.IsNullOrEmpty(v) ? "10,17,21" : v).Split(','))
            {
                if (float.TryParse(h.Trim(), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f))
                {
                    hours.Add(f);
                }
            }
            return hours;
        }

        // ---- showbase: a loaded colony ----

        private sealed class ShowRoom
        {
            public Room room;
            public string role;
            public Vector3 centre;
            public float size;    // cells from the centre to its farthest corner
        }

        private static IEnumerator ShowBase()
        {
            return ShowSafe(ShowBaseRun(), "showbase");
        }

        private static IEnumerator ShowBaseRun()
        {
            Pause();
            IsoRim.Api.View3DActive = true;
            lookAt = map.Center.ToVector3Shifted();
            lookYaw = 0f;
            lookPitch = 40f;
            lookDistance = 30f;
            lookHeight = 0f;
            pose = IsoRim.Api.PushViewPose(PoseOwner, Pose, new IsoRim.ViewPoseOptions { Priority = 1000 });
            CloseMessageBoxes();
            bool roofsWas = IsoRim.Api.GetOption("showRoofs") is bool shown && shown;
            bool thinWas = IsoRim.IsoRimMod.Settings.treesNearColonists, pointerWas = IsoRim.IsoRimMod.Settings.treesNearPointer;
            IsoRim.IsoRimMod.Settings.treesNearColonists = false;
            IsoRim.IsoRimMod.Settings.treesNearPointer = false;
            HideFireSmoke(true);
            report.AppendLine("## showbase").AppendLine();
            yield return WaitReal(8f);
            CloseMessageBoxes();

            // The colony made ready: enemies gone, everyone undrafted and healed, blood mopped up; then an hour of its life.
            ShowTidyColony();
            List<Building> built = map.listerBuildings.allBuildingsColonist.Where(b => b.Spawned).ToList();
            List<Pawn> people = map.mapPawns.FreeColonistsSpawned.ToList();
            List<ShowCluster> clusters = ShowClusters(built);
            if (clusters.Count == 0)
            {
                Vector3 at = people.Count > 0 ? Centroid(people, out float unused) : map.Center.ToVector3Shifted();
                clusters.Add(new ShowCluster { centre = at, extent = 15f, count = 0 });
            }
            ShowGather(clusters[0]);
            yield return ShowRun(2500, 40f);
            foreach (ShowCluster k in clusters)
            {
                report.AppendLine("- buildings: a group of " + k.count + ", middle " + k.centre.ToString("F0") + ", half extent " + k.extent.ToString("F0"));
            }
            List<ShowRoom> rooms = new List<ShowRoom>();
            HashSet<Room> seen = new HashSet<Room>();
            foreach (Building b in built)
            {
                Room r = b.GetRoom();
                if (r == null || r.PsychologicallyOutdoors || r.TouchesMapEdge || !seen.Add(r) || r.CellCount < 6 || r.CellCount > 600)
                {
                    continue;
                }
                List<IntVec3> cells = r.Cells.ToList();
                Vector3 mid = new Vector3((float)cells.Average(c => c.x) + 0.5f, 0f, (float)cells.Average(c => c.z) + 0.5f);
                float size = cells.Max(c => (c.ToVector3Shifted() - mid).magnitude);
                rooms.Add(new ShowRoom { room = r, role = r.Role?.defName ?? "None", centre = mid, size = size });
            }
            rooms = rooms.OrderByDescending(r => r.role != "None" ? 1 : 0).ThenByDescending(r => r.room.CellCount).ToList();
            foreach (ShowRoom r in rooms)
            {
                report.AppendLine("- room " + r.role + ": " + r.room.CellCount + " cells, middle " + r.centre.ToString("F0"));
            }
            foreach (Pawn p in people)
            {
                report.AppendLine("- colonist " + p.LabelShort + " (" + p.def.defName + ", " + p.ageTracker.AgeBiologicalYears + "): at " + p.Position + ", " + (p.CurJobDef?.defName ?? "no job")
                    + ", body style " + (WalkFigures.BodyStyleOf(p) ?? "none"));
            }
            List<Pawn> pets = map.mapPawns.SpawnedColonyAnimals.ToList();
            report.AppendLine("- colony animals: " + string.Join(", ", pets.Select(p => p.LabelShort + " " + p.def.defName + " " + p.Position)));
            report.AppendLine("- isoPitch " + IsoRim.IsoRimMod.Settings.isoPitch + ", roofs shown " + roofsWas + ", map " + map.Size);
            File.WriteAllText(Path.Combine(outDir, "report.md"), report.ToString());

            List<string> stages = (LaunchEnv.Get("M3AT_SHOW_STAGE") ?? "party,raid").Split(',').Select(s => s.Trim()).ToList();
            List<float> hours = ShowHours();
            for (int h = 0; h < hours.Count; h++)
            {
                float hour = hours[h];
                string tag = "h" + Mathf.RoundToInt(hour * 10f).ToString("D3");
                ShowHour(hour - 0.5f);
                yield return ShowRun(1250, 25f);   // (half an hour of the colony's life, so the time's work is under way)
                ShowClearSky();
                yield return ShowWaitHair();
                CloseMessageBoxes();
                ShowFolder("base_" + tag);
                report.AppendLine("- " + tag + ": " + GenLocalDate.HourFloat(map).ToString("F1") + " h");
                yield return ShowSafe(ShowBaseViews(clusters, rooms, h == 0), "base views " + tag);
                ShowDrawNotes();
                report.AppendLine("  - " + showTaken + " photos so far");
                File.WriteAllText(Path.Combine(outDir, "report.md"), report.ToString());
            }
            // Staged things, at the first hour's light (the day's).
            if (stages.Contains("party"))
            {
                ShowHour(hours.Count > 0 ? hours[0] + 0.5f : 11f);
                yield return ShowSafe(ShowParty(), "party");
            }
            if (stages.Contains("raid"))
            {
                ShowHour(hours.Count > 0 ? hours[0] + 1.5f : 12f);
                yield return ShowSafe(ShowRaid(clusters[0].centre, clusters[0].extent), "raid");
            }
            IsoRim.Api.ShowRoofs(roofsWas);
            IsoRim.IsoRimMod.Settings.treesNearColonists = thinWas;
            IsoRim.IsoRimMod.Settings.treesNearPointer = pointerWas;
            HideFireSmoke(false);
            report.AppendLine("- showbase: " + showTaken + " photos in all");
        }

        // Colonists not near the largest group of buildings (the main hall) moved into its indoor cells (or near its middle),
        // rested and fed, so its rooms have people in them; the game then gives them their own work.
        private static void ShowGather(ShowCluster main)
        {
            List<IntVec3> inside = new List<IntVec3>();
            foreach (IntVec3 c in GenRadial.RadialCellsAround(main.centre.ToIntVec3(), Mathf.Min(main.extent + 2f, 40f), true))
            {
                if (c.InBounds(map) && c.Standable(map) && c.GetEdifice(map) == null)
                {
                    Room r = c.GetRoom(map);
                    if (r != null && !r.PsychologicallyOutdoors && r.CellCount <= 600)
                    {
                        inside.Add(c);
                    }
                }
            }
            int moved = 0;
            Rand.PushState(20261210);
            try
            {
                foreach (Pawn p in map.mapPawns.FreeColonistsSpawned.ToList())
                {
                    if (p.needs?.rest != null)
                    {
                        p.needs.rest.CurLevel = 1f;
                    }
                    if (p.needs?.food != null)
                    {
                        p.needs.food.CurLevel = Mathf.Max(p.needs.food.CurLevel, 0.6f);
                    }
                    if (p.Position.InHorDistOf(main.centre.ToIntVec3(), main.extent + 4f) || p.Downed || p.InBed() && p.health.hediffSet.HasNaturallyHealingInjury())
                    {
                        continue;
                    }
                    IntVec3 to = inside.Count > 0 ? inside.RandomElement() : CellFinder.StandableCellNear(main.centre.ToIntVec3(), map, 6f);
                    if (!to.IsValid)
                    {
                        continue;
                    }
                    p.jobs.StopAll();
                    p.Position = to;
                    p.Notify_Teleported();
                    moved++;
                }
                foreach (Pawn a in map.mapPawns.SpawnedColonyAnimals.ToList())
                {
                    if (!a.Position.InHorDistOf(main.centre.ToIntVec3(), main.extent + 4f) && a.BodySize < 2.5f)
                    {
                        IntVec3 to = CellFinder.StandableCellNear(main.centre.ToIntVec3(), map, 8f);
                        if (to.IsValid)
                        {
                            a.Position = to;
                            a.Notify_Teleported();
                        }
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            report.AppendLine("- gathered: " + moved + " colonists moved into the main group's rooms (" + inside.Count + " indoor cells), everyone rested");
        }

        // What each colonist was last drawn as (chibi, plain, isorim...), and any drawing errors.
        private static void ShowDrawNotes()
        {
            List<string> how = new List<string>();
            foreach (Pawn p in map.mapPawns.FreeColonistsSpawned)
            {
                how.Add(p.LabelShort + " " + (WalkFigures.DrawnAs.TryGetValue(p.thingIDNumber, out string d) ? d : "not offered"));
            }
            report.AppendLine("  - drawn as: " + string.Join(", ", how));
            report.AppendLine("  - drawing errors " + WalkFigures.DrawFailures + ", last " + (WalkFigures.LastDrawFailure ?? "none"));
        }

        // Runs a step and everything it yields, catching what throws: noted in the report (with where), and the step
        // given up, without stopping the run.
        private static IEnumerator ShowSafe(IEnumerator root, string what)
        {
            Stack<IEnumerator> st = new Stack<IEnumerator>();
            st.Push(root);
            while (st.Count > 0)
            {
                IEnumerator top = st.Peek();
                bool more;
                object cur = null;
                try
                {
                    more = top.MoveNext();
                    if (more)
                    {
                        cur = top.Current;
                    }
                }
                catch (Exception e)
                {
                    report.AppendLine("- **" + what + " failed:** " + e.GetType().Name + ": " + e.Message + " at " + Clip((e.StackTrace ?? "").Replace("\n", " | "), 600));
                    Log.Error(Tag + what + " failed: " + e);
                    Pause();
                    yield break;
                }
                if (!more)
                {
                    st.Pop();
                    continue;
                }
                if (cur is IEnumerator inner)
                {
                    st.Push(inner);
                    continue;
                }
                yield return cur;
            }
        }

        private sealed class ShowCluster
        {
            public Vector3 centre;
            public float extent;
            public int count;
        }

        // The colony's buildings in groups (each within 6 cells of another of its group), the big ones (25 or more),
        // largest first, at most three; each one's middle and half its extent (5th to 95th percentile).
        private static List<ShowCluster> ShowClusters(List<Building> built)
        {
            int n = built.Count;
            int[] parent = new int[n];
            for (int i = 0; i < n; i++)
            {
                parent[i] = i;
            }
            int Root(int i)
            {
                while (parent[i] != i)
                {
                    parent[i] = parent[parent[i]];
                    i = parent[i];
                }
                return i;
            }
            Dictionary<long, List<int>> grid = new Dictionary<long, List<int>>();
            long Key(int bx, int bz) => (long)bx * 100000L + bz;
            for (int i = 0; i < n; i++)
            {
                IntVec3 c = built[i].Position;
                for (int dx = -1; dx <= 1; dx++)
                {
                    for (int dz = -1; dz <= 1; dz++)
                    {
                        if (!grid.TryGetValue(Key(c.x / 6 + dx, c.z / 6 + dz), out List<int> near))
                        {
                            continue;
                        }
                        foreach (int j in near)
                        {
                            if ((built[j].Position - c).LengthHorizontalSquared <= 36)
                            {
                                parent[Root(i)] = Root(j);
                            }
                        }
                    }
                }
                long k = Key(c.x / 6, c.z / 6);
                if (!grid.TryGetValue(k, out List<int> list))
                {
                    grid[k] = list = new List<int>();
                }
                list.Add(i);
            }
            List<ShowCluster> found = new List<ShowCluster>();
            foreach (IGrouping<int, int> g in Enumerable.Range(0, n).GroupBy(Root).Where(g => g.Count() >= 25).OrderByDescending(g => g.Count()).Take(3))
            {
                List<int> xs = g.Select(i => built[i].Position.x).OrderBy(x => x).ToList(), zs = g.Select(i => built[i].Position.z).OrderBy(z => z).ToList();
                int lo = xs.Count / 20, hi = xs.Count - 1 - xs.Count / 20;
                found.Add(new ShowCluster
                {
                    centre = new Vector3((xs[lo] + xs[hi]) / 2f + 0.5f, 0f, (zs[lo] + zs[hi]) / 2f + 0.5f),
                    extent = Mathf.Max(6f, Mathf.Max(xs[hi] - xs[lo], zs[hi] - zs[lo]) / 2f),
                    count = xs.Count,
                });
            }
            return found;
        }

        // Enemies taken off the map, colonists undrafted, out of mental breaks and healed of their wounds, blood and vomit
        // mopped up, so the colony goes about an ordinary day.
        private static void ShowTidyColony()
        {
            int enemies = 0, healed = 0, filth = 0;
            foreach (Pawn p in map.mapPawns.AllPawnsSpawned.ToList())
            {
                try
                {
                    if (p.Faction != null && !p.IsPrisoner && p.HostileTo(Faction.OfPlayer))
                    {
                        p.Destroy();
                        enemies++;
                    }
                }
                catch (Exception e)
                {
                    report.AppendLine("- tidy: " + p.LabelShort + ": " + e.GetType().Name + " " + Clip(e.StackTrace ?? "", 300));
                }
            }
            foreach (Pawn p in map.mapPawns.FreeColonistsSpawned.ToList())
            {
                try
                {
                    ShowTidyPawn(p, ref healed);
                }
                catch (Exception e)
                {
                    report.AppendLine("- tidy: " + p.LabelShort + ": " + e.GetType().Name + " " + Clip(e.StackTrace ?? "", 300));
                }
            }
            foreach (Thing t in map.listerThings.ThingsInGroup(ThingRequestGroup.Filth).ToList())
            {
                if (t.def.defName.Contains("Blood") || t.def.defName.Contains("Vomit"))
                {
                    t.Destroy();
                    filth++;
                }
            }
            report.AppendLine("- tidied: " + enemies + " enemies taken off, " + healed + " wounds healed, " + filth + " blood and vomit gone");
        }

        private static void ShowTidyPawn(Pawn p, ref int healed)
        {
            {
                if (p.drafter != null)
                {
                    p.drafter.Drafted = false;
                }
                p.MentalState?.RecoverFromState();
                foreach (Hediff hd in p.health.hediffSet.hediffs.Where(hd => hd is Hediff_Injury || hd.def == HediffDefOf.Anesthetic || hd.def.defName == "BloodLoss").ToList())
                {
                    p.health.RemoveHediff(hd);
                    healed++;
                }
            }
        }

        // One hour's set: wide, isometric, rooms, people, animals.
        private static IEnumerator ShowBaseViews(List<ShowCluster> clusters, List<ShowRoom> rooms, bool full)
        {
            // Wide, for each group of buildings: four sides at 40 degrees down (roofs on, then off), and a lower, closer set.
            for (int k = 0; k < clusters.Count; k++)
            {
                Vector3 centre = clusters[k].centre;
                float extent = clusters[k].extent;
                Vector3 c = new Vector3(centre.x, 0.5f, centre.z);
                string g = "g" + k + "_";
                IsoRim.Api.ShowRoofs(true);
                yield return WaitReal(1f);
                foreach (float yaw in new[] { 20f, 200f })
                {
                    yield return ShowPhoto(g + "wide_roofs_y" + yaw.ToString("000"), ShowEye(c, yaw, 38f, extent * 2.3f + 6f));
                }
                yield return ShowPhoto(g + "iso_roofs", ShowIso(centre, extent * 0.7f + 3f));
                IsoRim.Api.ShowRoofs(false);
                yield return WaitReal(1f);
                foreach (float yaw in new[] { 20f, 110f, 200f, 290f })
                {
                    yield return ShowPhoto(g + "wide_y" + yaw.ToString("000"), ShowEye(c, yaw, 42f, extent * 2.1f + 6f));
                    yield return ShowPhoto(g + "low_y" + yaw.ToString("000"), ShowEye(c, yaw + 15f, 24f, extent * 1.4f + 5f));
                }
                yield return ShowPhoto(g + "iso", ShowIso(centre, extent * 0.7f + 3f));
                yield return ShowPhoto(g + "iso_near", ShowIso(centre, extent * 0.4f + 2f));
            }
            // Rooms from above (roofs off).
            int roomsShown = 0;
            foreach (ShowRoom r in rooms)
            {
                if (roomsShown >= 10)
                {
                    break;
                }
                bool busy = map.mapPawns.AllPawnsSpawned.Any(p => p.GetRoom() == r.room);
                if (!busy && !full)
                {
                    continue;
                }
                roomsShown++;
                string name = "room_" + r.role.ToLowerInvariant() + "_" + roomsShown;
                Vector3 rc = new Vector3(r.centre.x, 0.4f, r.centre.z);
                yield return ShowPhoto(name + "_a", ShowEye(rc, 15f, 52f, r.size * 2.3f + 4f));
                yield return ShowPhoto(name + "_b", ShowEye(rc, 200f, 40f, r.size * 2.0f + 3.5f));
                yield return ShowPhoto(name + "_iso", ShowIso(r.centre, r.size * 0.75f + 2.5f));
            }
            // People, close and at middle distance, facing the camera where a clear line lets it.
            int peopleShown = 0;
            foreach (Pawn p in map.mapPawns.FreeColonistsSpawned.OrderBy(p => p.thingIDNumber).ToList())
            {
                if (peopleShown >= 16 || !p.Spawned)
                {
                    continue;
                }
                peopleShown++;
                string who = ShowName(p) + "_" + (p.CurJobDef?.defName ?? "idle").ToLowerInvariant();
                report.AppendLine("  - facing " + ShowName(p) + ": rotation " + p.Rotation.AsAngle + ", drawn yaw " + (WalkFigures.AutoField(p, "stepYaw") ?? "none"));
                Vector3 at = DrawnAt(p);
                float? near = ShowFaceYaw(p, 3.2f, 13f, 22f);
                if (near.HasValue)
                {
                    yield return ShowPhoto("pawn_" + who + "_close", ShowEye(new Vector3(at.x, p.InBed() ? 0.35f : 0.62f, at.z), near.Value, p.InBed() ? 35f : 13f, 3.2f));
                }
                else
                {
                    yield return ShowPhoto("pawn_" + who + "_above", ShowEye(new Vector3(at.x, 0.5f, at.z), p.Rotation.AsAngle + 200f, 55f, 4.5f));
                }
                float? mid = ShowFaceYaw(p, 7f, 26f, 30f);
                yield return ShowPhoto("pawn_" + who + "_mid", ShowEye(new Vector3(at.x, 0.5f, at.z), mid ?? p.Rotation.AsAngle + 190f, mid.HasValue ? 26f : 50f, 7f));
            }
            int petsShown = 0;
            foreach (Pawn a in map.mapPawns.SpawnedColonyAnimals.ToList())
            {
                if (petsShown >= 4 || !a.Spawned || a.BodySize > 2.5f)
                {
                    continue;
                }
                petsShown++;
                Vector3 at = DrawnAt(a);
                float? yaw = ShowFaceYaw(a, 4f, 18f, 25f);
                yield return ShowPhoto("animal_" + ShowName(a), ShowEye(new Vector3(at.x, 0.4f, at.z), yaw ?? 0f, yaw.HasValue ? 18f : 50f, 4f));
            }
        }

        // The game's own party, its spot photographed while the guests gather and once they are there.
        private static IEnumerator ShowParty()
        {
            ShowFolder("party");
            GatheringDef party = DefDatabase<GatheringDef>.GetNamedSilentFail("Party");
            bool began = false;
            try
            {
                Pawn organizer = map.mapPawns.FreeColonistsSpawned.FirstOrDefault(p => p.ageTracker.Adult && !p.Downed && !p.Drafted && p.MentalState == null);
                began = party != null && organizer != null && party.Worker.TryExecute(map, organizer);
            }
            catch (Exception e)
            {
                Note("show party: " + e.Message);
            }
            Lord lord = map.lordManager.lords.FirstOrDefault(l => l.LordJob is LordJob_Joinable_Gathering);
            Check("showbase party: begun", began && lord != null, began ? "lord " + (lord?.LordJob.GetType().Name ?? "none") : "TryExecute said no");
            if (lord == null)
            {
                yield break;
            }
            IntVec3 spot = (IntVec3)HarmonyLib.AccessTools.Field(typeof(LordJob_Joinable_Gathering), "spot").GetValue(lord.LordJob);
            Vector3 at = spot.ToVector3Shifted();
            for (int round = 0; round < 4; round++)
            {
                yield return ShowRun(round == 0 ? 1500 : 500, 25f);
                ShowClearSky();
                yield return ShowWaitHair();
                List<Pawn> guests = lord.ownedPawns.Where(p => p.Spawned && p.Position.InHorDistOf(spot, 10f)).ToList();
                Vector3 mid = guests.Count > 0 ? Centroid(guests, out float unused) : at;
                report.AppendLine("- party round " + round + ": " + guests.Count + " guests near the spot " + spot);
                Vector3 m = new Vector3(mid.x, 0.5f, mid.z);
                foreach (float yaw in new[] { 0f, 120f, 240f })
                {
                    float y = yaw + round * 25f;
                    if (ShowClear(m, m - new Vector3(Mathf.Sin(y * Mathf.Deg2Rad), 0f, Mathf.Cos(y * Mathf.Deg2Rad)) * 5f))
                    {
                        yield return ShowPhoto("party_r" + round + "_y" + y.ToString("000"), ShowEye(m, y, 24f, 7f));
                    }
                }
                yield return ShowPhoto("party_r" + round + "_above", ShowEye(m, 30f + round * 40f, 48f, 10f));
                yield return ShowPhoto("party_r" + round + "_iso", ShowIso(mid, 7f));
                if (lord.ownedPawns.Count == 0 || !map.lordManager.lords.Contains(lord))
                {
                    break;
                }
            }
        }

        // A raid at the colony's edge: four drafted colonists with rifles between the buildings and four raiders 9 cells out,
        // each kept attacking the nearest foe; photographed every 45 ticks from behind the colonists, the side and above.
        private static IEnumerator ShowRaid(Vector3 centre, float extent)
        {
            ShowFolder("raid");
            IntVec3 c = centre.ToIntVec3();
            IntVec3 front = IntVec3.Invalid, back = IntVec3.Invalid;
            Vector3 dir = Vector3.zero;
            foreach (Rot4 side in new[] { Rot4.South, Rot4.East, Rot4.West, Rot4.North })
            {
                IntVec3 v = side.FacingCell;
                for (int out_ = Mathf.RoundToInt(extent) + 2; out_ < extent + 14; out_++)
                {
                    IntVec3 near = c + v * out_, far = c + v * (out_ + 9);
                    if (ShowOpen(near, 2) && ShowOpen(far, 2))
                    {
                        front = far;
                        back = near;
                        dir = new Vector3(v.x, 0f, v.z);
                        break;
                    }
                }
                if (front.IsValid)
                {
                    report.AppendLine("- raid on the " + side + " side: colonists at " + back + ", raiders at " + front);
                    break;
                }
            }
            if (!front.IsValid)
            {
                Check("showbase raid: a place", false, "no open ground round the colony");
                yield break;
            }
            IntVec3 across = new IntVec3(Mathf.RoundToInt(dir.z), 0, Mathf.RoundToInt(dir.x));
            List<Pawn> ours = map.mapPawns.FreeColonistsSpawned.Where(p => !p.Downed && p.ageTracker.Adult && !p.WorkTagIsDisabled(WorkTags.Violent)).Take(4).ToList();
            string[] guns = { "Gun_AssaultRifle", "Gun_BoltActionRifle", "Gun_SniperRifle", "Gun_HeavySMG" };
            for (int i = 0; i < ours.Count; i++)
            {
                Pawn p = ours[i];
                p.jobs.StopAll();
                p.Position = CellFinder.StandableCellNear(back + across * (i * 2 - 3), map, 2f);
                p.Notify_Teleported();
                if (p.equipment.Primary == null || !p.equipment.Primary.def.IsRangedWeapon)
                {
                    p.equipment.DestroyAllEquipment();
                    ThingDef gun = DefDatabase<ThingDef>.GetNamedSilentFail(guns[i]);
                    if (gun != null)
                    {
                        p.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(gun, gun.MadeFromStuff ? GenStuff.DefaultStuffFor(gun) : null));
                    }
                }
                GiveAmmo(p);
                p.drafter.Drafted = true;
            }
            List<Pawn> theirs = new List<Pawn>();
            string[] kinds = { "Pirate", "Mercenary_Gunner", "Grenadier_Smoke", "Mercenary_Slasher" };
            for (int i = 0; i < 4; i++)
            {
                IntVec3 at = CellFinder.StandableCellNear(front + across * (i * 2 - 3), map, 2f);
                Pawn raider = NewRaider(kinds[i] == "Grenadier_Smoke" || kinds[i] == "Mercenary_Slasher" ? "Mercenary_Gunner" : kinds[i], at, true);
                theirs.Add(raider);
            }
            yield return ShowWaitHair();
            Vector3 mid = (back.ToVector3Shifted() + front.ToVector3Shifted()) / 2f;
            float facing = Mathf.Atan2(dir.x, dir.z) * Mathf.Rad2Deg;   // the way the colonists look, at the raiders
            int moment = 0;
            for (int t = 0; t < 540; t += 45)
            {
                yield return ShowStep(45, () =>
                {
                    foreach (Pawn p in ours)
                    {
                        ShowHeal(p);
                        p.MentalState?.RecoverFromState();
                        if (p.drafter != null && !p.drafter.Drafted && !p.Downed)
                        {
                            p.drafter.Drafted = true;
                        }
                        KeepAttacking(p, theirs, false);
                    }
                    foreach (Pawn p in theirs)
                    {
                        ShowHeal(p);
                        KeepAttacking(p, ours, false);
                    }
                });
                if (t < 90)
                {
                    continue;   // (the aims drawn first)
                }
                string m = "m" + moment++;
                Vector3 behind = new Vector3(back.x + 0.5f, 0.7f, back.z + 0.5f) + dir * 1.5f;
                yield return ShowPhoto("raid_" + m + "_behind", ShowEye(behind, facing + 18f, 14f, 5.5f));
                yield return ShowPhoto("raid_" + m + "_side", ShowEye(new Vector3(mid.x, 0.6f, mid.z), facing + 90f, 20f, 9f));
                yield return ShowPhoto("raid_" + m + "_front", ShowEye(new Vector3(back.x + 0.5f, 0.7f, back.z + 0.5f), facing + 180f + 20f, 12f, 4.5f));
                if (moment % 3 == 1)
                {
                    yield return ShowPhoto("raid_" + m + "_iso", ShowIso(mid, 8f));
                }
            }
            Check("showbase raid: shooting", ours.Any(p => p.CurJobDef == JobDefOf.AttackStatic) || theirs.All(p => p.Downed || p.Dead),
                "ours " + string.Join(", ", ours.Select(p => p.CurJobDef?.defName ?? "none")) + "; raiders down " + theirs.Count(p => p.Downed || p.Dead));
        }

        // Every cell within radius standable, unroofed and not water.
        private static bool ShowOpen(IntVec3 c, int radius)
        {
            foreach (IntVec3 cell in GenRadial.RadialCellsAround(c, radius, true))
            {
                if (!cell.InBounds(map) || !cell.Standable(map) || cell.Roofed(map) || cell.GetTerrain(map).IsWater)
                {
                    return false;
                }
            }
            return true;
        }

        // ---- showcase: staged scenes on the quick test map ----

        private sealed class ShowScene
        {
            public string name;
            public Pawn hero;                     // framed close (may be null)
            public Func<Vector3> focus;           // the scene's middle, on the ground
            public Action each;                   // every tick
            public List<(string tag, Func<IsoRim.ViewPose> view)> views = new List<(string, Func<IsoRim.ViewPose>)>();
            public float iso = 5.5f;              // the isometric camera's orthoSize
            public int settle = 120, gap = 80, moments = 2;
            public float[] hours = { 10.5f, 18.8f };
            public float? heroYaw;                // the hero's camera turned so (else found from its facing)
            public Func<bool> ready;
            public float realRun;                 // seconds run unpaused after settling (a weapon's draw from its holster moves only so)
        }

        // A perspective view of the scene's focus (lifted height), yaw, pitch, distance; shift moves the point looked at.
        private static void ShowView(ShowScene s, string tag, float yaw, float pitch, float distance, float height = 0.6f, Vector3 shift = default)
        {
            s.views.Add((tag, () =>
            {
                Vector3 f = s.focus() + shift;
                return ShowEye(new Vector3(f.x, height, f.z), yaw, pitch, distance);
            }));
        }

        private static IEnumerator ShowcaseTest(string only)
        {
            bool thinWas = IsoRim.IsoRimMod.Settings.treesNearColonists, pointerWas = IsoRim.IsoRimMod.Settings.treesNearPointer;
            IsoRim.IsoRimMod.Settings.treesNearColonists = false;
            IsoRim.IsoRimMod.Settings.treesNearPointer = false;
            HideFireSmoke(true);
            bool oneWas = oneView;
            oneView = true;
            // On a loaded save (`showcase --load <save>`, 2026-12-14 night): the scenes staged in its own land, the colony
            // tidied first (enemies gone, its people undrafted and healed) and kept out of the way by HoldOthersAway.
            bool onSave = quickTestGame != null;
            if (onSave)
            {
                CloseMessageBoxes();
                ShowTidyColony();
                Note("showcase on a loaded save: patch at " + middle);
            }
            if (only == "knockback")
            {
                yield return ShowSafe(ShowKnockback(onSave), "showcase knockback");
                File.WriteAllText(Path.Combine(outDir, "report.md"), report.ToString());
            }
            foreach ((string name, Func<ShowScene> make) in ShowScenes())
            {
                if (only != null && only != name)
                {
                    continue;
                }
                ClearPatch();
                ClearRock(18f);
                ShowEndZone();
                if (onSave)
                {
                    ShowClearTrees(14f);   // (the colony and its forest kept as the background)
                }
                else
                {
                    ShowClearAround(18f);
                    if (ShowMainView())
                    {
                        CutClearBuildings(45f);   // (the quick test base's grey walls filled the backgrounds)
                    }
                }
                PutOutSmoke(20f);
                PreviewAnimalsAway();
                ShowScene s = null;
                try
                {
                    s = make();
                    if (s != null)
                    {
                        if (onSave)
                        {
                            ShowSendAway();
                        }
                        ShowSowGrass(18f);
                        showGrassClear = 0f;
                    }
                }
                catch (Exception e)
                {
                    Check("showcase " + name + ": set up", false, e.GetType().Name + ": " + e.Message);
                    Log.Error(Tag + "showcase " + name + ": " + e);
                }
                if (s == null)
                {
                    continue;
                }
                ShowFolder("show_" + name);
                int before = showTaken;
                yield return ShowSafe(ShowScenePhotos(s), "showcase " + name);
                Note("showcase " + name + ": " + (showTaken - before) + " photos in `show_" + name + "/`");
                WalkFigures.TalkTestPawn = -1;
                WalkFigures.TalkTestClip = null;
                File.WriteAllText(Path.Combine(outDir, "report.md"), report.ToString());
            }
            ShowEndZone();
            oneView = oneWas;
            HideFireSmoke(false);
            IsoRim.IsoRimMod.Settings.treesNearColonists = thinWas;
            IsoRim.IsoRimMod.Settings.treesNearPointer = pointerWas;
            CutEnd();
        }

        // One scene's photos: at each of its hours (settled and ready the first time), its moments, each from its views,
        // the hero close and IsoRim's isometric camera.
        private static IEnumerator ShowScenePhotos(ShowScene s)
        {
            string name = s.name;
            // M3AT_SHOW_SCENE_HOURS (2026-12-14 night): every scene's hours, comma separated, in place of its own (14.5 is
            // midday-bright with the sun in the west, so the cameras looking north miss IsoRim's sun glare rings).
            string hoursArg = LaunchEnv.Get("M3AT_SHOW_SCENE_HOURS");
            if (!string.IsNullOrEmpty(hoursArg))
            {
                List<float> wanted = new List<float>();
                foreach (string part in hoursArg.Split(','))
                {
                    if (float.TryParse(part.Trim(), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float h))
                    {
                        wanted.Add(h);
                    }
                }
                if (wanted.Count > 0)
                {
                    s.hours = wanted.ToArray();
                }
            }
            for (int h = 0; h < s.hours.Length; h++)
            {
                ShowHour(s.hours[h]);
                if (h == 0)
                {
                    lookAt = s.focus();
                    lookYaw = 0f;
                    lookPitch = 20f;
                    lookDistance = 8f;
                    lookHeight = 0.6f;
                    yield return ShowStep(s.settle, s.each);
                    for (int wait = 0; s.ready != null && wait < 900 && !s.ready(); wait += 10)
                    {
                        yield return ShowStep(10, s.each);
                    }
                    yield return ShowWaitHair();
                    yield return WaitReal(1f);
                    if (s.realRun > 0f)
                    {
                        float end = Time.realtimeSinceStartup + s.realRun;
                        yield return Unpaused(null, () => Time.realtimeSinceStartup >= end, s.realRun + 1f);
                        s.each?.Invoke();
                    }
                }
                string hour = "h" + Mathf.RoundToInt(s.hours[h] * 10f).ToString("D3");
                for (int m = 0; m < s.moments; m++)
                {
                    if (m > 0)
                    {
                        yield return ShowStep(s.gap, s.each);
                    }
                    ShowClearSky();
                    PreviewAnimalsAway();
                    foreach ((string tag, Func<IsoRim.ViewPose> view) in s.views)
                    {
                        yield return ShowPhoto(name + "_" + hour + "_m" + m + "_" + tag, view());
                    }
                    if (s.hero != null && s.hero.Spawned)
                    {
                        Note("facing " + name + " hero: rotation " + s.hero.Rotation.AsAngle + ", drawn yaw " + (WalkFigures.AutoField(s.hero, "stepYaw") ?? "none"));
                        Vector3 at = DrawnAt(s.hero);
                        float? yaw = s.heroYaw ?? ShowFaceYaw(s.hero, 2.6f, 8f, 20f);
                        yield return ShowPhoto(name + "_" + hour + "_m" + m + "_hero", ShowEye(new Vector3(at.x, 0.62f, at.z), yaw ?? 0f, 8f, 2.6f));
                        if (ShowMainView())
                        {
                            // (the gallery's close shots: a three-quarter view a little from above, as a player's freecam)
                            yield return ShowPhoto(name + "_" + hour + "_m" + m + "_hero2", ShowEye(new Vector3(at.x, 0.6f, at.z), (yaw ?? 0f) + 32f, 16f, 3.1f));
                        }
                    }
                    if (m == 0)
                    {
                        Vector3 f = s.focus();
                        yield return ShowPhoto(name + "_" + hour + "_m" + m + "_iso", ShowIso(f + new Vector3(0f, 0f, 0.6f), s.iso));
                        yield return ShowPhoto(name + "_" + hour + "_m" + m + "_isonear", ShowIso(f + new Vector3(0f, 0f, 0.5f), s.iso * 0.6f));
                    }
                }
            }
        }

        // Plants (trees and bushes stood in front of the cameras) and the quick test map's own buildings (its grey walls
        // filled the backgrounds) within radius cells taken away; the scenes' own things are kept.
        private static void ShowClearAround(float radius)
        {
            foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, radius, true).ToList())
            {
                if (!t.Destroyed && !spawned.Contains(t) && t.def.destroyable && (t is Plant || t is Building))
                {
                    t.Destroy();
                }
            }
        }

        private static (string, Func<ShowScene>)[] ShowScenes()
        {
            return new (string, Func<ShowScene>)[]
            {
                ("firefight", ShowFirefight), ("duel", ShowDuel), ("squad", ShowSquad), ("tribal", ShowTribal),
                ("mechs", ShowMechs), ("room", ShowRoomLife), ("work", ShowWork), ("bodies", ShowBodies),
                ("fashion", ShowFashion), ("wedding", ShowWedding), ("carry", ShowCarry), ("children", ShowChildren),
                ("xenotypes", ShowXenotypes), ("races", ShowRaces), ("pool", ShowPool), ("wade", ShowWade),
                ("baby", ShowBaby), ("hurt", ShowHurt), ("beards", ShowBeards), ("hats", ShowHats), ("fish", ShowFish),
                ("limbs", ShowLimbs),
            };
        }

        private static Thing ShowBags(IntVec3 offset, Faction faction)
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Sandbags") ?? ThingDefOf.Wall;
            if ((middle + offset).GetEdifice(map) != null)
            {
                return null;
            }
            Thing bags = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
            bags.SetFaction(faction);
            return Spawn(bags, middle + offset);
        }

        // Wounds healed through the health tracker (so a downed pawn stands again), and nothing dropped: kept fighting for the pictures.
        private static void ShowHeal(Pawn p)
        {
            if (p.Dead || p.health?.hediffSet == null)
            {
                return;
            }
            foreach (Hediff hd in p.health.hediffSet.hediffs.Where(hd => hd is Hediff_Injury || hd.def.defName == "BloodLoss").ToList())
            {
                p.health.RemoveHediff(hd);
            }
        }

        private static void ShowWeapon(Pawn p, string weapon)
        {
            ThingDef wd = DefDatabase<ThingDef>.GetNamedSilentFail(weapon);
            if (wd == null)
            {
                return;
            }
            p.equipment.DestroyAllEquipment();
            p.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(wd, wd.MadeFromStuff ? GenStuff.DefaultStuffFor(wd) : null));
            GiveAmmo(p);
        }

        // Three drafted colonists behind sandbags trading fire with three mercenaries behind theirs nine cells north.
        private static ShowScene ShowFirefight()
        {
            for (int x = -3; x <= 3; x++)
            {
                ShowBags(new IntVec3(x, 0, 0), Faction.OfPlayer);
                if (x >= -2 && x <= 2)
                {
                    ShowBags(new IntVec3(x, 0, 9), Raiders());
                }
            }
            Pawn a = CutPawn(middle + new IntVec3(-2, 0, -1), new CutLook { gender = Gender.Male, body = "Hulk", age = 34, hair = "Burgundy", hairColour = "#3a2a20", beard = "Full",
                wear = new[] { ("Apparel_BasicShirt", "#6f7a52"), ("Apparel_Pants", "#4f5638"), ("Apparel_FlakVest", null), ("Apparel_AdvancedHelmet", null) }, weapon = "Gun_AssaultRifle" });
            Pawn b = CutPawn(middle + new IntVec3(0, 0, -1), new CutLook { gender = Gender.Female, body = "Thin", age = 24, hair = "Ponytails", hairColour = "#c8a060",
                wear = new[] { ("Apparel_CollarShirt", "#8a8f99"), ("Apparel_ArmorRecon", null) }, weapon = "Gun_SniperRifle" });
            Pawn c = CutPawn(middle + new IntVec3(2, 0, -1), new CutLook { gender = Gender.Male, age = 29, xenotype = "Yttakin",
                wear = new[] { ("Apparel_BasicShirt", "#9a8a70"), ("Apparel_Pants", "#5a4632"), ("Apparel_FlakJacket", null), ("Apparel_SimpleHelmet", null) }, weapon = "Gun_LMG" });
            Pawn[] ours = { a, b, c };
            Pawn[] theirs = { NewRaider("Mercenary_Gunner", middle + new IntVec3(-2, 0, 10), true), NewRaider("Mercenary_Gunner", middle + new IntVec3(0, 0, 10), true),
                NewRaider("Mercenary_Gunner", middle + new IntVec3(2, 0, 10), true) };
            HoldOthersAway(ours);
            foreach (Pawn p in ours)
            {
                p.drafter.Drafted = true;
            }
            ShowScene s = new ShowScene
            {
                name = "firefight",
                hero = b,
                heroYaw = 200f,
                focus = () => middle.ToVector3Shifted() + new Vector3(0f, 0f, -0.5f),
                each = () =>
                {
                    foreach (Pawn p in ours)
                    {
                        KeepAttacking(p, theirs, false);
                        ShowHeal(p);   // (kept standing for the pictures)
                    }
                    foreach (Pawn p in theirs)
                    {
                        KeepAttacking(p, ours, false);
                    }
                },
                ready = () => ours.Count(p => CutAiming(p)) >= 2,
                gap = 50, moments = 3, iso = 7f,
            };
            ShowView(s, "front", 180f + 25f, 12f, 6.5f, 0.7f);
            ShowView(s, "frontb", 180f - 30f, 16f, 7.5f, 0.7f);
            ShowView(s, "across", 60f, 18f, 11f, 0.6f, new Vector3(0f, 0f, 4.5f));
            ShowView(s, "behind", 15f, 10f, 5f, 0.9f, new Vector3(0f, 0f, 1f));
            return s;
        }

        // Two duels side by side: a plate-armoured swordswoman against a mercenary slasher, and a tribal with a spear against
        // a pirate with a mace.
        private static ShowScene ShowDuel()
        {
            Pawn a = CutPawn(middle + new IntVec3(-3, 0, 0), new CutLook { gender = Gender.Female, age = 27, hair = "Bob", hairColour = "#2a2028",
                wear = new[] { ("Apparel_BasicShirt", "#e0d6c0"), ("Apparel_Pants", "#3b3550"), ("Apparel_PlateArmor", null) }, weapon = "MeleeWeapon_LongSword" });
            Pawn b = CutPawn(middle + new IntVec3(2, 0, 0), new CutLook { gender = Gender.Male, age = 31, hair = "Shaved", hairColour = "#1a1612", skin = "#8a5a3a",
                wear = new[] { ("Apparel_TribalA", "#a0784a"), ("Apparel_WarVeil", "#6a2a2a") }, weapon = "MeleeWeapon_Spear" });
            a.skills.GetSkill(SkillDefOf.Melee).Level = 14;
            b.skills.GetSkill(SkillDefOf.Melee).Level = 14;
            Pawn ra = NewRaider("Mercenary_Slasher", middle + new IntVec3(-2, 0, 0), false);
            Pawn rb = NewRaider("Pirate", middle + new IntVec3(3, 0, 0), false);
            ShowWeapon(rb, "MeleeWeapon_Mace");
            foreach (Pawn r in new[] { ra, rb })
            {
                r.Rotation = Rot4.West;
            }
            HoldOthersAway(a, b);
            a.drafter.Drafted = true;
            b.drafter.Drafted = true;
            ShowScene s = new ShowScene
            {
                name = "duel",
                hero = a,
                heroYaw = 245f,
                focus = () => middle.ToVector3Shifted(),
                each = () =>
                {
                    KeepAttacking(a, new[] { ra }, true);
                    KeepAttacking(ra, new[] { a }, true);
                    KeepAttacking(b, new[] { rb }, true);
                    KeepAttacking(rb, new[] { b }, true);
                    foreach (Pawn p in new[] { a, b, ra, rb })
                    {
                        ShowHeal(p);
                    }
                },
                settle = 90, gap = 37, moments = 4, iso = 5f,
            };
            ShowView(s, "a", -10f, 10f, 4.2f, 0.65f, new Vector3(-2.5f, 0f, 0f));
            ShowView(s, "b", 15f, 10f, 4.2f, 0.65f, new Vector3(2.5f, 0f, 0f));
            ShowView(s, "both", 0f, 16f, 8.5f, 0.6f);
            return s;
        }

        // A squad in power, marine, cataphract and recon armour firing at sandbags ten cells west.
        private static ShowScene ShowSquad()
        {
            for (int z = -2; z <= 3; z++)
            {
                ShowBags(new IntVec3(-11, 0, z), Raiders());
            }
            Thing target = ShowBags(new IntVec3(-10, 0, 0), Raiders());
            (string armour, string helmet, string gun)[] kits =
            {
                ("Apparel_PowerArmor", "Apparel_PowerArmorHelmet", "Gun_ChargeRifle"), ("Apparel_ArmorCataphract", "Apparel_ArmorHelmetCataphract", "Gun_Minigun"),
                ("Apparel_ArmorMarineGrenadier", "Apparel_PowerArmorHelmet", "Gun_ChargeLance"), ("Apparel_ArmorRecon", "Apparel_ArmorHelmetRecon", "Gun_AssaultRifle"),
            };
            List<Pawn> squad = new List<Pawn>();
            for (int i = 0; i < kits.Length; i++)
            {
                Pawn p = CutPawn(middle + new IntVec3(i % 2 == 0 ? 0 : 1, 0, i * 1 - 1), new CutLook { gender = i == 3 ? Gender.Female : Gender.Male, age = 26 + i * 3,
                    hair = i == 3 ? "Bob" : "Military", wear = new[] { ("Apparel_BasicShirt", "#5a6050"), ("Apparel_Pants", "#3a3e34"), (kits[i].armour, null), (kits[i].helmet, null) },
                    weapon = kits[i].gun });
                squad.Add(p);
            }
            HoldOthersAway(squad.ToArray());
            foreach (Pawn p in squad)
            {
                p.drafter.Drafted = true;
            }
            ShowScene s = new ShowScene
            {
                name = "squad",
                hero = squad[0],
                heroYaw = 70f,
                focus = () => middle.ToVector3Shifted() + new Vector3(0.5f, 0f, 0.5f),
                each = () =>
                {
                    foreach (Pawn p in squad)
                    {
                        if (target.Spawned)
                        {
                            CutShootAt(p, target);
                        }
                    }
                },
                ready = () => squad.Count(p => CutAiming(p)) >= 3,
                gap = 40, moments = 3, iso = 5f,
            };
            ShowView(s, "front", -60f, 10f, 5.5f, 0.75f);
            ShowView(s, "side", 0f, 12f, 6.5f, 0.7f);
            ShowView(s, "low", -95f, 6f, 5f, 0.8f);
            ShowView(s, "faces", 80f, 8f, 5f, 0.75f);
            return s;
        }

        // A tribal camp: a cook roasting at a campfire, an archer drafted with a recurve bow, a warrior with a spear, and a
        // child of the tribe beside the fire.
        private static ShowScene ShowTribal()
        {
            ThingDef fireDef = ThingDef.Named("Campfire");
            IntVec3 firePos = middle + new IntVec3(0, 0, 1);
            Rot4 fireRot = Rot4.South;
            foreach (Rot4 r in new[] { Rot4.North, Rot4.South, Rot4.East, Rot4.West })
            {
                if (ThingUtility.InteractionCellWhenAt(fireDef, firePos, r, map).x < firePos.x)
                {
                    fireRot = r;
                }
            }
            Thing fire = ThingMaker.MakeThing(fireDef, fireDef.MadeFromStuff ? GenStuff.DefaultStuffFor(fireDef) : null);
            fire.SetFaction(Faction.OfPlayer);
            fire = Spawn(fire, firePos, fireRot);
            fire.TryGetComp<CompRefuelable>()?.Refuel(50f);
            Thing raw = ThingMaker.MakeThing(ThingDef.Named("RawPotatoes"));
            raw.stackCount = 75;
            Spawn(raw, firePos + new IntVec3(0, 0, 1));
            Bill_Production bill = (Bill_Production)DefDatabase<RecipeDef>.GetNamed("CookMealSimple").MakeNewBill();
            bill.repeatCount = 10;
            ((IBillGiver)fire).BillStack.AddBill(bill);
            Pawn cook = CutPawn(fire.InteractionCell, new CutLook { gender = Gender.Female, age = 38, hair = "Braids", hairColour = "#2a1a12", skin = "#a06a48",
                wear = new[] { ("Apparel_TribalA", "#b08850"), ("Apparel_TribalHeaddress", null) } });
            cook.skills.GetSkill(SkillDefOf.Cooking).Level = 10;
            cook.jobs.StopAll();
            Pawn archer = CutPawn(middle + new IntVec3(-3, 0, -1), new CutLook { gender = Gender.Male, age = 24, hair = "Wavy", hairColour = "#3a2416", skin = "#b07a52",
                wear = new[] { ("Apparel_TribalA", "#8a6a40"), ("Apparel_WarMask", null) }, weapon = "Bow_Recurve" });
            Pawn warrior = CutPawn(middle + new IntVec3(3, 0, -1), new CutLook { gender = Gender.Female, age = 29, hair = "Mohawk", hairColour = "#5a2a1a", skin = "#c08a62",
                wear = new[] { ("Apparel_TribalA", "#6a5a3a"), ("Apparel_WarVeil", "#7a3a2a") }, weapon = "MeleeWeapon_Spear" });
            Pawn child = NewChild(middle + new IntVec3(-1, 0, -1));
            PreviewDress(child, ("Apparel_KidTribal", "#a08060"));
            Hold(child);
            Thing target = ShowBags(new IntVec3(-12, 0, -1), Raiders());
            HoldOthersAway(cook, archer, warrior, child);
            archer.drafter.Drafted = true;
            warrior.drafter.Drafted = true;
            ShowScene s = new ShowScene
            {
                name = "tribal",
                hero = warrior,
                heroYaw = -15f,
                focus = () => middle.ToVector3Shifted() + new Vector3(0f, 0f, 0f),
                each = () =>
                {
                    if (target != null && target.Spawned)
                    {
                        CutShootAt(archer, target);
                    }
                    warrior.Rotation = Rot4.South;
                    child.Rotation = Rot4.East;
                },
                settle = 200, gap = 60, moments = 2, iso = 5f,
                hours = new[] { 10.5f, 18.8f, 19.8f },
            };
            ShowView(s, "front", -12f, 10f, 6.5f, 0.6f);
            ShowView(s, "frontb", 20f, 14f, 7f, 0.6f);
            ShowView(s, "fire", 70f, 8f, 4f, 0.6f, new Vector3(-0.5f, 0f, 1f));
            return s;
        }

        // A mechanitor in the mechlord suit with her mechs: two militors, a lifter, a scyther, a lancer, all held standing round her.
        private static ShowScene ShowMechs()
        {
            Pawn boss = CutPawn(middle, new CutLook { gender = Gender.Female, age = 33, hair = "Bob", hairColour = "#d0d0d8",
                wear = new[] { ("Apparel_BasicShirt", "#303038"), ("Apparel_Pants", "#202028"), ("Apparel_MechlordSuit", null), ("Apparel_ArmorHelmetMechlordHelmet", null) } });
            HediffDef link = DefDatabase<HediffDef>.GetNamedSilentFail("MechlinkImplant");
            if (link != null)
            {
                boss.health.AddHediff(link, boss.health.hediffSet.GetBrain());
            }
            List<Pawn> all = new List<Pawn> { boss };
            (string kind, IntVec3 at)[] mechs = { ("Mech_Militor", new IntVec3(-2, 0, 0)), ("Mech_Militor", new IntVec3(2, 0, 0)), ("Mech_Lifter", new IntVec3(-1, 0, 2)),
                ("Mech_Scyther", new IntVec3(1, 0, 2)), ("Mech_Lancer", new IntVec3(3, 0, 2)), ("Mech_Constructoid", new IntVec3(-3, 0, 2)) };
            foreach ((string kind, IntVec3 at) in mechs)
            {
                PawnKindDef def = DefDatabase<PawnKindDef>.GetNamedSilentFail(kind);
                if (def == null)
                {
                    continue;
                }
                Pawn mech = PawnGenerator.GeneratePawn(new PawnGenerationRequest(def, Faction.OfPlayer));
                Spawn(mech, middle + at, Rot4.South);
                try
                {
                    boss.relations.AddDirectRelation(PawnRelationDefOf.Overseer, mech);
                }
                catch (Exception e)
                {
                    Note("showcase mechs: overseer " + e.Message);
                }
                Hold(mech);
                mech.Rotation = Rot4.South;
                all.Add(mech);
            }
            HoldOthersAway(all.ToArray());
            ShowScene s = new ShowScene
            {
                name = "mechs",
                hero = boss,
                heroYaw = -12f,
                focus = () => middle.ToVector3Shifted() + new Vector3(0f, 0f, 0.8f),
                each = () =>
                {
                    foreach (Pawn p in all)
                    {
                        if (p.CurJobDef != JobDefOf.Wait)
                        {
                            Hold(p);
                        }
                        p.Rotation = Rot4.South;
                    }
                },
                settle = 60, gap = 60, moments = 2, iso = 5f,
            };
            ShowView(s, "front", -15f, 9f, 7f, 0.7f);
            ShowView(s, "frontb", 22f, 14f, 8f, 0.7f);
            return s;
        }

        // gifs_base's room (readroom's furnished room, a dining table, a bed): one eating at the table, one sweeping, one asleep,
        // one in the armchair; seen from the open north side.
        private static ShowScene ShowRoomLife()
        {
            BuildReadingRoom();
            Build("Table2x2c", ThingDefOf.WoodLog, new IntVec3(0, 0, 1), Rot4.North);
            Build("DiningChair", ThingDefOf.WoodLog, new IntVec3(0, 0, 0), Rot4.North);
            Build("DiningChair", ThingDefOf.WoodLog, new IntVec3(1, 0, 3), Rot4.South);
            Building_Bed bed = Build("Bed", ThingDefOf.Cloth, new IntVec3(3, 0, 3), Rot4.South) as Building_Bed;
            Pawn eater = CutPawn(middle + new IntVec3(-1, 0, 4), new CutLook { gender = Gender.Female, age = 26, hair = "Long", hairColour = "#6a3a22",
                wear = new[] { ("Apparel_ShirtRuffle", "#f1ecdf"), ("Apparel_Pants", "#5a4a6e") } });
            Pawn sweeper = CutPawn(middle + new IntVec3(-2, 0, 0), new CutLook { gender = Gender.Male, age = 45, hair = "Curly", hairColour = "#4a3a2a", beard = "Anchor",
                wear = new[] { ("Apparel_BasicShirt", "#9cc0a8"), ("Apparel_Pants", "#4a4038") } });
            Pawn sleeper = CutPawn(middle + new IntVec3(2, 0, 2), new CutLook { gender = Gender.Female, age = 30, hair = "Pigtails", hairColour = "#d8b070",
                wear = new[] { ("Apparel_BasicShirt", "#d8c4e0"), ("Apparel_Pants", "#3a3a48") } });
            HoldOthersAway(eater, sweeper, sleeper);
            Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + new IntVec3(-2, 0, 4));
            List<Thing> dirt = new List<Thing>();
            ThingDef dirtDef = DefDatabase<ThingDef>.GetNamedSilentFail("Filth_Dirt");
            for (int x = -3; x <= -1 && dirtDef != null; x++)
            {
                for (int z = -2; z <= 0; z++)
                {
                    Filth f = (Filth)ThingMaker.MakeThing(dirtDef);
                    f.thickness = 3;
                    dirt.Add(Spawn(f, middle + new IntVec3(x, 0, z)));
                }
            }
            if (eater.needs.food != null)
            {
                eater.needs.food.CurLevel = 0.1f;
            }
            if (sleeper.needs.rest != null)
            {
                sleeper.needs.rest.CurLevel = 0.05f;
            }
            if (bed != null)
            {
                bed.TryGetComp<CompAssignableToPawn>()?.TryAssignPawn(sleeper);
                Job lay = JobMaker.MakeJob(JobDefOf.LayDown, bed);
                lay.playerForced = true;
                sleeper.jobs.StartJob(lay, JobCondition.InterruptForced);
            }
            Job eat = JobMaker.MakeJob(JobDefOf.Ingest, meal);
            eat.count = 1;
            eat.playerForced = true;
            eater.jobs.StartJob(eat, JobCondition.InterruptForced);
            ShowScene s = new ShowScene
            {
                name = "room",
                hero = eater,
                focus = () => middle.ToVector3Shifted() + new Vector3(0.5f, 0f, 1.2f),
                each = () =>
                {
                    List<Thing> left = dirt.Where(d => d.Spawned).ToList();
                    if (left.Count > 0 && sweeper.CurJobDef != JobDefOf.Clean)
                    {
                        Job clean = JobMaker.MakeJob(JobDefOf.Clean);
                        foreach (Thing d in left)
                        {
                            clean.AddQueuedTarget(TargetIndex.A, d);
                        }
                        clean.playerForced = true;
                        sweeper.jobs.StartJob(clean, JobCondition.InterruptForced);
                    }
                },
                settle = 260, gap = 70, moments = 2, iso = 5.5f,
                hours = new[] { 10.5f, 20.5f },
            };
            ShowView(s, "north", 180f, 30f, 8.5f, 0.5f);
            ShowView(s, "northb", 150f, 22f, 7.5f, 0.5f);
            ShowView(s, "above", 200f, 50f, 9f, 0.4f);
            return s;
        }

        // A work yard: a miner at a granite face, a feller at an oak, a hauler carrying wood past.
        private static ShowScene ShowWork()
        {
            ThingDef granite = DefDatabase<ThingDef>.GetNamedSilentFail("Granite");
            Thing rock = null;
            for (int dz = -1; dz <= 1 && granite != null; dz++)
            {
                Thing r = Spawn(ThingMaker.MakeThing(granite), middle + new IntVec3(-4, 0, dz));
                rock = dz == 0 ? r : rock;
            }
            if (rock != null)
            {
                map.designationManager.AddDesignation(new Designation(rock, DesignationDefOf.Mine));
            }
            Pawn miner = CutPawn(middle + new IntVec3(-3, 0, 0), new CutLook { gender = Gender.Male, age = 40, xenotype = "Dirtmole", hair = "Shaved",
                wear = new[] { ("Apparel_BasicShirt", "#d8c690"), ("Apparel_Pants", "#5a4632"), ("Apparel_SimpleHelmet", null) } });
            miner.skills.GetSkill(SkillDefOf.Mining).Level = 12;
            Plant tree = PreviewTree(middle + new IntVec3(3, 0, 1));
            Pawn feller = CutPawn(middle + new IntVec3(2, 0, 1), new CutLook { gender = Gender.Female, age = 28, hair = "Ponytails", hairColour = "#8a4a2a",
                wear = new[] { ("Apparel_CollarShirt", "#b8473c"), ("Apparel_Pants", "#5b4a3a"), ("Apparel_Tuque", "#2f6b5e") } });
            feller.skills.GetSkill(SkillDefOf.Plants).Level = 0;
            Pawn hauler = CutPawn(middle + new IntVec3(-1, 0, -3), new CutLook { gender = Gender.Male, age = 22, hair = "Mop", hairColour = "#b89060",
                wear = new[] { ("Apparel_BasicShirt", "#7090b0"), ("Apparel_Pants", "#3a3a48") } });
            Thing wood = ThingMaker.MakeThing(ThingDefOf.WoodLog);
            wood.stackCount = 60;
            Spawn(wood, middle + new IntVec3(-1, 0, -3));
            HoldOthersAway(miner, feller, hauler);
            bool goingEast = true;
            ShowScene s = new ShowScene
            {
                name = "work",
                hero = feller,
                focus = () => middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, 0f),
                each = () =>
                {
                    if (rock != null && rock.Spawned && miner.CurJobDef != JobDefOf.Mine)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.Mine, rock, 20000, true);
                        job.playerForced = true;
                        miner.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    if (tree != null && tree.Spawned && feller.CurJobDef != JobDefOf.CutPlant)
                    {
                        map.designationManager.TryRemoveDesignationOn(tree, DesignationDefOf.CutPlant);
                        map.designationManager.AddDesignation(new Designation(tree, DesignationDefOf.CutPlant));
                        Job job = JobMaker.MakeJob(JobDefOf.CutPlant, tree);
                        job.playerForced = true;
                        feller.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    if (tree != null && tree.Spawned && tree.Growth < 0.9f)
                    {
                        tree.Growth = 1f;
                    }
                    if (hauler.carryTracker.CarriedThing == null && wood.Spawned)
                    {
                        hauler.carryTracker.TryStartCarry(wood, 30, false);
                    }
                    if (hauler.carryTracker.CarriedThing != null && !hauler.pather.Moving)
                    {
                        goingEast = !goingEast;
                        Job go = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(goingEast ? 4 : -2, 0, -3));
                        go.playerForced = true;
                        go.locomotionUrgency = LocomotionUrgency.Walk;
                        hauler.jobs.StartJob(go, JobCondition.InterruptForced, null, false, false);
                    }
                },
                settle = 120, gap = 41, moments = 3, iso = 5.5f,
            };
            ShowView(s, "front", 0f, 12f, 8f, 0.6f);
            ShowView(s, "miner", -40f, 10f, 4f, 0.6f, new Vector3(-3f, 0f, 0f));
            ShowView(s, "feller", 35f, 10f, 4f, 0.6f, new Vector3(2.5f, 0f, 1f));
            return s;
        }

        // Bodies: thin, female, male, hulk and fat grown-ups, an elder and a child in a row, in everyday clothes.
        private static ShowScene ShowBodies()
        {
            CutLook[] looks =
            {
                new CutLook { gender = Gender.Female, body = "Thin", age = 22, hair = "Long", hairColour = "#1a1a22", wear = new[] { ("Apparel_ShirtRuffle", "#f0e8f0"), ("Apparel_Pants", "#4a3a5a") } },
                new CutLook { gender = Gender.Male, body = "Hulk", age = 35, hair = "Military", hairColour = "#3a2a1a", beard = "Boxed", wear = new[] { ("Apparel_BasicShirt", "#b04a3a"), ("Apparel_Pants", "#3a3a40") } },
                new CutLook { gender = Gender.Female, body = "Female", age = 27, hair = "Ponytails", hairColour = "#d0a050", wear = new[] { ("Apparel_CollarShirt", "#6a9ac8"), ("Apparel_Pants", "#5a4632"), ("Apparel_Jacket", "#3a4a6a") } },
                new CutLook { gender = Gender.Male, age = 9, hair = "Mop", hairColour = "#8a5a2a", wear = new[] { ("Apparel_KidShirt", "#e8c040"), ("Apparel_KidPants", "#3a5a8a") } },
                new CutLook { gender = Gender.Male, body = "Fat", age = 48, hair = "Curly", hairColour = "#5a4a3a", beard = "Full", wear = new[] { ("Apparel_BasicShirt", "#c8b890"), ("Apparel_Pants", "#4a5a3a"), ("Apparel_CowboyHat", "#5a3a22") } },
                new CutLook { gender = Gender.Female, body = "Thin", age = 79, hair = "Bun", hairColour = "#d8d8d8", wear = new[] { ("Apparel_Robe", "#7a5a8a") } },
                new CutLook { gender = Gender.Male, body = "Male", age = 30, hair = "Afro", hairColour = "#1a1410", skin = "#5a3a28", wear = new[] { ("Apparel_CollarShirt", "#e8e0d0"), ("Apparel_Pants", "#2a2a30"), ("Apparel_Duster", "#7a4e2d") } },
            };
            List<Pawn> row = new List<Pawn>();
            for (int i = 0; i < looks.Length; i++)
            {
                row.Add(CutPawn(middle + new IntVec3(i - 3, 0, 0), looks[i]));
            }
            HoldOthersAway(row.ToArray());
            ShowScene s = new ShowScene
            {
                name = "bodies",
                hero = row[2],
                heroYaw = -10f,
                focus = () => middle.ToVector3Shifted(),
                each = () =>
                {
                    foreach (Pawn p in row)
                    {
                        p.Rotation = Rot4.South;
                    }
                },
                settle = 30, gap = 90, moments = 2, iso = 4.5f,
            };
            ShowView(s, "front", 0f, 8f, 8.5f, 0.6f);
            ShowView(s, "left", -28f, 10f, 8f, 0.6f);
            ShowView(s, "right", 28f, 10f, 8f, 0.6f);
            ShowView(s, "closeL", -10f, 7f, 4.3f, 0.62f, new Vector3(-2f, 0f, 0f));
            ShowView(s, "closeR", 10f, 7f, 4.3f, 0.62f, new Vector3(2f, 0f, 0f));
            return s;
        }

        // M3AT Apparel's skirts, dresses, glasses and the like (if loaded) with the base game's hats, five in a row, two
        // chatting.
        private static ShowScene ShowFashion()
        {
            bool pack = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Dress") != null;
            CutLook[] looks = pack ? new[]
            {
                new CutLook { gender = Gender.Female, age = 23, hair = "Long", hairColour = "#c87a3a", wear = new[] { ("Apparel_Dress", "#7f5aa8"), ("Apparel_Tights", "#2a2a33"), ("Apparel_Shoes", "#2a2020"), ("Apparel_Hairband", "#e8e0f0") } },
                new CutLook { gender = Gender.Male, age = 28, hair = "Rockstar", hairColour = "#1a1a1a", wear = new[] { ("Apparel_CollarShirt", "#f0f0f0"), ("Apparel_Pants", "#30303a"), ("Apparel_Jacket", "#802a2a"), ("Apparel_Sunglasses", null), ("Apparel_Boots", "#3a2a1a") } },
                new CutLook { gender = Gender.Female, age = 21, hair = "Pigtails", hairColour = "#f0d080", wear = new[] { ("Apparel_CropTop", "#f0a0b8"), ("Apparel_SkirtMini", "#3a4a8a"), ("Apparel_Stockings", "#f8f8f8"), ("Apparel_Shoes", "#802040"), ("Apparel_Ribbon", "#e04060") } },
                new CutLook { gender = Gender.Female, age = 34, hair = "Bun", hairColour = "#2a1a12", wear = new[] { ("Apparel_SleevelessDressLong", "#1a5a5a"), ("Apparel_Gloves", "#f0f0f0"), ("Apparel_HatLadies", "#1a5a5a"), ("Apparel_Shoes", "#202020") } },
                new CutLook { gender = Gender.Male, age = 40, hair = "Curly", hairColour = "#4a3a2a", beard = "Moustache", wear = new[] { ("Apparel_CollarShirt", "#e8dcc0"), ("Apparel_Pants", "#4a3a2a"), ("Apparel_Scarf", "#a03030"), ("Apparel_BowlerHat", "#2a2a2a"), ("Apparel_Glasses", null), ("Apparel_Boots", "#3a2a1a") } },
                new CutLook { gender = Gender.Female, age = 26, hair = "Bob", hairColour = "#3a2a3a", wear = new[] { ("Apparel_ShirtRuffle", "#f8f0e8"), ("Apparel_SkirtMidi", "#6a3a2a"), ("Apparel_MaidHeaddress", null), ("Apparel_Shoes", "#202020") } },
            } : new[]
            {
                new CutLook { gender = Gender.Female, age = 23, hair = "Long", hairColour = "#c87a3a", wear = new[] { ("Apparel_ShirtRuffle", "#f1ecdf"), ("Apparel_Pants", "#5a4a6e"), ("Apparel_HatLadies", "#7f5aa8") } },
                new CutLook { gender = Gender.Male, age = 28, hair = "Rockstar", hairColour = "#1a1a1a", wear = new[] { ("Apparel_CollarShirt", "#f0f0f0"), ("Apparel_Pants", "#30303a"), ("Apparel_Jacket", "#802a2a") } },
                new CutLook { gender = Gender.Male, age = 40, hair = "Curly", hairColour = "#4a3a2a", beard = "Moustache", wear = new[] { ("Apparel_CollarShirt", "#e8dcc0"), ("Apparel_Pants", "#4a3a2a"), ("Apparel_Duster", "#6a4a2a"), ("Apparel_HatTop", "#2a2a2a") } },
            };
            List<Pawn> row = new List<Pawn>();
            for (int i = 0; i < looks.Length; i++)
            {
                row.Add(CutPawn(middle + new IntVec3(i - looks.Length / 2, 0, i % 2), looks[i]));
            }
            HoldOthersAway(row.ToArray());
            int turn = -1;
            ShowScene s = new ShowScene
            {
                name = "fashion",
                hero = row[0],
                heroYaw = 245f,
                focus = () => middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, 0.5f),
                each = () =>
                {
                    int now = Find.TickManager.TicksGame / 150;
                    if (now != turn && row.Count >= 2)
                    {
                        turn = now;
                        Pawn talker = turn % 2 == 0 ? row[0] : row[1];
                        WalkFigures.TalkTestPawn = talker.thingIDNumber;
                        WalkFigures.TalkTestClip = turn % 2 == 0 ? "talk" : "talk~2";
                    }
                    row[0].Rotation = Rot4.East;
                    row[1].Rotation = Rot4.West;
                },
                settle = 40, gap = 75, moments = 2, iso = 4.5f,
            };
            ShowView(s, "front", 0f, 8f, 8f, 0.6f);
            ShowView(s, "left", -25f, 12f, 7.5f, 0.6f);
            ShowView(s, "closeL", -10f, 7f, 4.3f, 0.62f, new Vector3(-1.5f, 0f, 0f));
            ShowView(s, "closeR", 10f, 7f, 4.3f, 0.62f, new Vector3(2f, 0f, 0f));
            ShowView(s, "pair", 10f, 8f, 4f, 0.65f, new Vector3(-2f, 0f, -0.5f));
            return s;
        }

        // A wedding: the two at their vows (the countdown held long), five guests in a half ring watching.
        private static ShowScene ShowWedding()
        {
            Pawn a = CutPawn(middle + new IntVec3(-1, 0, 0), new CutLook { gender = Gender.Female, age = 26, hair = "Long", hairColour = "#d8a050",
                wear = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_DressLong") != null ? new[] { ("Apparel_DressLong", "#f8f8f8"), ("Apparel_Shoes", "#f0f0f0") } : new[] { ("Apparel_ShirtRuffle", "#f8f8f8"), ("Apparel_Pants", "#f0f0f0") } });
            Pawn b = CutPawn(middle, new CutLook { gender = Gender.Male, age = 29, hair = "Rockstar", hairColour = "#2a1a12",
                wear = new[] { ("Apparel_CollarShirt", "#f8f8f8"), ("Apparel_Pants", "#202028"), ("Apparel_Jacket", "#202028") } });
            a.relations.AddDirectRelation(PawnRelationDefOf.Fiance, b);
            Pawn[] two = { a, b };
            for (int k = 0; k < 2; k++)
            {
                two[k].jobs.StartJob(JobMaker.MakeJob(JobDefOf.MarryAdjacentPawn, two[1 - k]), JobCondition.InterruptForced);
                if (two[k].jobs.curDriver is JobDriver_MarryAdjacentPawn driver)
                {
                    typeof(JobDriver_MarryAdjacentPawn).GetField("ticksLeftToMarry", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)
                        ?.SetValue(driver, 100000);
                }
            }
            string[] colours = { "#a0c0e0", "#e0a0b0", "#c0e0a0", "#e0d0a0", "#b0a0e0" };
            List<Pawn> guests = new List<Pawn>();
            IntVec3[] spots = { new IntVec3(-3, 0, -2), new IntVec3(-2, 0, -3), new IntVec3(0, 0, -3), new IntVec3(1, 0, -3), new IntVec3(2, 0, -2) };
            for (int i = 0; i < spots.Length; i++)
            {
                Pawn g = CutPawn(middle + spots[i], new CutLook { gender = i % 2 == 0 ? Gender.Female : Gender.Male, age = 20 + i * 9, hair = i % 2 == 0 ? "Bob" : "Mop",
                    hairColour = i == 4 ? "#d8d8d8" : "#4a3020", wear = new[] { ("Apparel_CollarShirt", colours[i]), ("Apparel_Pants", "#303038") } });
                guests.Add(g);
            }
            HoldOthersAway(guests.Concat(two).ToArray());
            ShowScene s = new ShowScene
            {
                name = "wedding",
                hero = a,
                heroYaw = 245f,
                focus = () => middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, -1f),
                each = () =>
                {
                    Vector3 mid = (a.DrawPos + b.DrawPos) / 2f;
                    foreach (Pawn g in guests)
                    {
                        Vector3 d = mid - g.DrawPos;
                        g.Rotation = Mathf.Abs(d.x) > Mathf.Abs(d.z) ? (d.x > 0 ? Rot4.East : Rot4.West) : (d.z > 0 ? Rot4.North : Rot4.South);
                    }
                },
                settle = 200, gap = 120, moments = 2, iso = 4.5f,
                hours = new[] { 11f, 18.8f },
            };
            ShowView(s, "north", 180f + 10f, 14f, 6.5f, 0.6f);
            ShowView(s, "couple", 180f - 25f, 8f, 3.5f, 0.7f, new Vector3(0f, 0f, 1f));
            ShowView(s, "south", 15f, 18f, 7f, 0.6f);
            ShowView(s, "vows", 180f, 9f, 3.6f, 0.7f, new Vector3(0f, 0f, 1f));
            return s;
        }

        // cutposes' carry: a rescuer carrying a downed woman to a bed, another colonist walking beside.
        private static ShowScene ShowCarry()
        {
            Building_Bed bed = Build("Bed", ThingDefOf.Cloth, new IntVec3(9, 0, 0), Rot4.South) as Building_Bed;
            Pawn carrier = CutPawn(middle + new IntVec3(-7, 0, 0), new CutLook { gender = Gender.Male, age = 30, hair = "Rockstar", hairColour = "#2b2b30", skin = "#d8a888",
                wear = new[] { ("Apparel_CollarShirt", "#c8c0b0"), ("Apparel_FlakPants", null), ("Apparel_FlakJacket", null), ("Apparel_SimpleHelmet", null) } });
            Pawn downed = CutPawn(middle + new IntVec3(-6, 0, 0), new CutLook { gender = Gender.Female, age = 22, xenotype = "Genie", hair = "Fringe", hairColour = "#e0a060",
                wear = new[] { ("Apparel_BasicShirt", "#7fa8d8"), ("Apparel_Pants", "#40404a") } });
            downed.health.AddHediff(HediffDefOf.Anesthetic);
            HoldOthersAway(carrier, downed);
            if (bed == null)
            {
                return null;
            }
            bool started = false;
            ShowScene s = new ShowScene
            {
                name = "carry",
                hero = carrier,
                focus = () => DrawnAt(carrier),
                each = () =>
                {
                    if (!started && downed.Downed)
                    {
                        started = true;
                        Job job = JobMaker.MakeJob(JobDefOf.Rescue, downed, bed);
                        job.count = 1;
                        job.playerForced = true;
                        carrier.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                },
                ready = () => carrier.carryTracker.CarriedThing == downed && carrier.pather.Moving,
                settle = 10, gap = 40, moments = 3, iso = 4f,
                hours = new[] { 10.5f },
            };
            ShowView(s, "a", -30f, 10f, 4.5f, 0.65f);
            ShowView(s, "b", 25f, 12f, 5f, 0.65f);
            return s;
        }

        // Children (Biotech): one drawing in chalk, one running round, a teenager and a parent watching.
        private static ShowScene ShowChildren()
        {
            JobDef draw = DefDatabase<JobDef>.GetNamedSilentFail("Floordrawing");
            Pawn chalker = NewChild(middle + new IntVec3(-1, 0, 1));
            PreviewDress(chalker, ("Apparel_KidShirt", "#f0a040"), ("Apparel_KidPants", "#4060a0"));
            Pawn runner = CutPawn(middle + new IntVec3(2, 0, -1), new CutLook { gender = Gender.Female, age = 8, hair = "Pigtails", hairColour = "#c08040",
                wear = new[] { ("Apparel_KidShirt", "#e060a0"), ("Apparel_KidPants", "#40a080") } });
            Pawn parent = CutPawn(middle + new IntVec3(-3, 0, 2), new CutLook { gender = Gender.Female, age = 36, hair = "Bun", hairColour = "#5a3a22",
                wear = new[] { ("Apparel_CollarShirt", "#c8d8a0"), ("Apparel_Pants", "#4a3a2a") } });
            HoldOthersAway(chalker, runner, parent);
            IntVec3[] loop = { new IntVec3(2, 0, -1), new IntVec3(4, 0, 2), new IntVec3(1, 0, 3), new IntVec3(-1, 0, -2) };
            int leg = 0;
            ShowScene s = new ShowScene
            {
                name = "children",
                hero = runner,
                focus = () => middle.ToVector3Shifted() + new Vector3(0.5f, 0f, 0.5f),
                each = () =>
                {
                    if (draw != null && chalker.CurJobDef != draw)
                    {
                        Job job = JobMaker.MakeJob(draw, chalker.Position, chalker.Position + IntVec3.South);
                        job.playerForced = true;
                        chalker.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    if (!runner.pather.Moving)
                    {
                        leg = (leg + 1) % loop.Length;
                        Job go = JobMaker.MakeJob(JobDefOf.Goto, middle + loop[leg]);
                        go.playerForced = true;
                        go.locomotionUrgency = LocomotionUrgency.Sprint;
                        runner.jobs.StartJob(go, JobCondition.InterruptForced);
                    }
                    parent.Rotation = Rot4.South;
                },
                settle = 90, gap = 35, moments = 3, iso = 4.5f,
            };
            ShowView(s, "front", 0f, 12f, 6.5f, 0.5f);
            ShowView(s, "side", 35f, 14f, 5.5f, 0.5f);
            return s;
        }

        // Biotech's xenotypes in a row: Highmate, Yttakin, Impid, Hussar, Sanguophage, Genie, Neanderthal, Pigskin, Waster, Dirtmole.
        private static ShowScene ShowXenotypes()
        {
            string[] xenos = { "Highmate", "Yttakin", "Impid", "Hussar", "Sanguophage", "Genie", "Neanderthal", "Pigskin", "Waster", "Dirtmole" };
            string[] colours = { "#e8d0e8", "#a07850", "#c04030", "#404850", "#301820", "#80a0d0", "#8a7050", "#e0b0a0", "#6a7a5a", "#a09070" };
            List<Pawn> row = new List<Pawn>();
            for (int i = 0; i < xenos.Length; i++)
            {
                row.Add(CutPawn(middle + new IntVec3(i - xenos.Length / 2, 0, i % 2 == 0 ? 0 : 1), new CutLook { gender = i % 2 == 0 ? Gender.Female : Gender.Male, age = 25 + i,
                    xenotype = xenos[i], wear = new[] { ("Apparel_BasicShirt", colours[i]), ("Apparel_Pants", "#3a3a40") } }));
            }
            HoldOthersAway(row.ToArray());
            ShowScene s = new ShowScene
            {
                name = "xenotypes",
                hero = row[0],
                focus = () => middle.ToVector3Shifted() + new Vector3(-0.5f, 0f, 0.5f),
                each = () =>
                {
                    foreach (Pawn p in row)
                    {
                        p.Rotation = Rot4.South;
                    }
                },
                settle = 30, gap = 90, moments = 1, iso = 5.5f,
            };
            ShowView(s, "front", 0f, 8f, 10f, 0.6f);
            ShowView(s, "left", -25f, 10f, 7f, 0.6f, new Vector3(-2.5f, 0f, 0f));
            ShowView(s, "right", 25f, 10f, 7f, 0.6f, new Vector3(2.5f, 0f, 0f));
            ShowView(s, "closeL", -8f, 7f, 4.3f, 0.62f, new Vector3(-3f, 0f, 0f));
            ShowView(s, "closeM", 0f, 7f, 4.3f, 0.62f);
            ShowView(s, "closeR", 8f, 7f, 4.3f, 0.62f, new Vector3(3f, 0f, 0f));
            return s;
        }

        // The loaded race mods (Kiiro, Milira, Miho, Ratkin, Wolfein, Maru) two each, in a loose group chatting; none: skipped.
        private static ShowScene ShowRaces()
        {
            string[] races = { "Kiiro_Race", "Milira_Race", "Alien_Miho", "Ratkin", "Wolfein_Race", "Maru" };
            List<Pawn> group = new List<Pawn>();
            int slot = 0;
            foreach (string race in races)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(race);
                PawnKindDef kind = def == null ? null : DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race == def);
                if (kind == null)
                {
                    continue;
                }
                for (int n = 0; n < 2; n++)
                {
                    Pawn p = null;
                    for (int attempt = 0; attempt < 4 && p == null; attempt++)
                    {
                        try
                        {
                            p = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedGender: n == 0 ? Gender.Female : (Gender?)null,
                                developmentalStages: DevelopmentalStage.Adult, allowAddictions: false));
                        }
                        catch (Exception e)
                        {
                            Note("showcase races: " + race + " " + e.GetType().Name);
                        }
                    }
                    if (p == null)
                    {
                        continue;
                    }
                    p.health.RemoveAllHediffs();
                    p.equipment.DestroyAllEquipment();
                    // (hoods, masks and hats off: the race mods' own hooded robes hid six faces of twelve)
                    foreach (Apparel worn in p.apparel.WornApparel.ToList())
                    {
                        List<BodyPartGroupDef> groups = worn.def.apparel.bodyPartGroups;
                        if (worn.def.apparel.layers.Contains(ApparelLayerDefOf.Overhead) || worn.def.apparel.layers.Contains(ApparelLayerDefOf.EyeCover)
                            || groups.Contains(BodyPartGroupDefOf.FullHead) || groups.Contains(BodyPartGroupDefOf.UpperHead) || groups.Contains(BodyPartGroupDefOf.Eyes))
                        {
                            p.apparel.Remove(worn);
                            worn.Destroy();
                        }
                    }
                    // (and anyone left bare by that given a shirt and trousers in a colour of the race's own)
                    string[] tones = { "#c05a5a", "#5a8ac0", "#6aa060", "#c0a050", "#8a60b0", "#50a0a0" };
                    string tone = tones[slot / 2 % tones.Length];
                    foreach ((string wearDef, BodyPartGroupDef wearGroup) in new[] { ("Apparel_BasicShirt", BodyPartGroupDefOf.Torso), ("Apparel_Pants", BodyPartGroupDefOf.Legs) })
                    {
                        ThingDef wd = DefDatabase<ThingDef>.GetNamedSilentFail(wearDef);
                        if (wd != null && !p.apparel.WornApparel.Any(w => w.def.apparel.bodyPartGroups.Contains(wearGroup)))
                        {
                            Apparel worn = (Apparel)ThingMaker.MakeThing(wd, GenStuff.DefaultStuffFor(wd));
                            if (ColorUtility.TryParseHtmlString(wearDef == "Apparel_Pants" ? "#3a3a44" : tone, out Color c))
                            {
                                worn.SetColor(c, false);
                            }
                            p.apparel.Wear(worn, false);
                        }
                    }
                    int col = slot % 6, line = slot / 6;
                    Spawn(p, middle + new IntVec3(col * 2 - 5 + line, 0, line * 2 - 1), Rot4.South);
                    p.Rotation = Rot4.South;
                    Hold(p);
                    group.Add(p);
                    slot++;
                }
            }
            if (group.Count == 0)
            {
                Note("showcase races: no race mod loaded");
                return null;
            }
            Note("showcase races: " + string.Join(", ", group.Select(p => p.def.defName)));
            HoldOthersAway(group.ToArray());
            int turn = -1;
            ShowScene s = new ShowScene
            {
                name = "races",
                hero = group[0],
                focus = () => middle.ToVector3Shifted() + new Vector3(0f, 0f, 0f),
                each = () =>
                {
                    int now = Find.TickManager.TicksGame / 160;
                    if (now != turn)
                    {
                        turn = now;
                        Pawn talker = group[turn % group.Count];
                        WalkFigures.TalkTestPawn = talker.thingIDNumber;
                        WalkFigures.TalkTestClip = turn % 2 == 0 ? "talk" : "talk~2";
                    }
                    foreach (Pawn p in group)
                    {
                        p.Rotation = Rot4.South;
                    }
                },
                settle = 30, gap = 80, moments = 2, iso = 6f,
            };
            ShowView(s, "front", 0f, 9f, 10f, 0.6f);
            ShowView(s, "left", -22f, 10f, 7f, 0.6f, new Vector3(-3f, 0f, 0f));
            ShowView(s, "right", 22f, 10f, 7f, 0.6f, new Vector3(3f, 0f, 0f));
            ShowView(s, "closeL", -8f, 7f, 4.5f, 0.62f, new Vector3(-3.5f, 0f, 0f));
            ShowView(s, "closeM", 0f, 7f, 4.5f, 0.62f);
            ShowView(s, "closeR", 8f, 7f, 4.5f, 0.62f, new Vector3(3.5f, 0f, 0f));
            return s;
        }

        // Dubs Bad Hygiene's swimming pool with three swimmers and its hot tub with one (skipped without the mod).
        private static ShowScene ShowPool()
        {
            ThingDef poolDef = DefDatabase<ThingDef>.GetNamedSilentFail("DBHSwimmingPool");
            JobDef swimJob = DefDatabase<JobDef>.GetNamedSilentFail("DBHGoSwimming");
            if (poolDef == null || swimJob == null)
            {
                Note("showcase pool: Dubs Bad Hygiene not loaded");
                return null;
            }
            Thing pool = ThingMaker.MakeThing(poolDef, poolDef.MadeFromStuff ? GenStuff.DefaultStuffFor(poolDef) : null);
            pool.SetFaction(Faction.OfPlayer);
            Spawn(pool, middle, Rot4.South);
            FillTub(pool);
            CutLook[] looks =
            {
                new CutLook { gender = Gender.Female, age = 24, hair = "Ponytails", hairColour = "#c08040", wear = new[] { ("Apparel_BasicShirt", "#40a0d0") } },
                new CutLook { gender = Gender.Male, age = 30, hair = "Mop", hairColour = "#2a1a12", wear = new[] { ("Apparel_Pants", "#d04040") } },
                new CutLook { gender = Gender.Female, age = 28, hair = "Bob", hairColour = "#1a1a1a", wear = new[] { ("Apparel_BasicShirt", "#f0d040") } },
            };
            List<Pawn> swimmers = new List<Pawn>();
            for (int i = 0; i < looks.Length; i++)
            {
                Pawn p = CutPawn(middle + new IntVec3(i * 2 - 2, 0, -5), looks[i]);
                p.jobs.StopAll();
                if (p.needs.joy != null)
                {
                    p.needs.joy.CurLevel = 0.1f;
                }
                swimmers.Add(p);
            }
            HoldOthersAway(swimmers.ToArray());
            ShowScene s = new ShowScene
            {
                name = "pool",
                hero = swimmers[0],
                focus = () => middle.ToVector3Shifted(),
                each = () =>
                {
                    FillTub(pool);
                    foreach (Pawn p in swimmers)
                    {
                        if (p.CurJobDef != swimJob)
                        {
                            Job job = JobMaker.MakeJob(swimJob, pool);
                            job.playerForced = true;
                            job.ignoreJoyTimeAssignment = true;
                            p.jobs.StartJob(job, JobCondition.InterruptForced);
                        }
                    }
                },
                settle = 400, gap = 60, moments = 3, iso = 6f,
            };
            ShowView(s, "front", 0f, 38f, 9f, 0.2f);
            ShowView(s, "side", 40f, 32f, 7.5f, 0.2f);
            ShowView(s, "close", -30f, 40f, 5f, 0.2f);
            return s;
        }

        // Wading: a strip of shallow and chest-deep water laid across the patch, two colonists walking through it and back.
        private static ShowScene ShowWade()
        {
            TerrainDef shallow = DefDatabase<TerrainDef>.GetNamedSilentFail("WaterShallow");
            TerrainDef deep = DefDatabase<TerrainDef>.GetNamedSilentFail("WaterMovingChestDeep") ?? DefDatabase<TerrainDef>.GetNamedSilentFail("WaterChestDeep");
            if (shallow == null)
            {
                return null;
            }
            for (int x = -6; x <= 6; x++)
            {
                for (int z = -9; z <= 10; z++)
                {
                    IntVec3 c = middle + new IntVec3(x, 0, z);
                    if (!c.InBounds(map) || c.GetEdifice(map) != null)
                    {
                        continue;
                    }
                    TerrainDef t = Mathf.Abs(x) <= 1 && deep != null ? deep : Mathf.Abs(x) <= 4 ? shallow : null;
                    if (t != null)
                    {
                        floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                        map.terrainGrid.SetTerrain(c, t);
                    }
                }
            }
            Pawn a = CutPawn(middle + new IntVec3(-6, 0, 0), new CutLook { gender = Gender.Male, age = 27, hair = "Wavy", hairColour = "#4a2a1a",
                wear = new[] { ("Apparel_CollarShirt", "#d8d0c0"), ("Apparel_Pants", "#3a4a6a"), ("Apparel_CowboyHat", "#6a4a2a") }, weapon = "Gun_BoltActionRifle" });
            Pawn b = CutPawn(middle + new IntVec3(-6, 0, 2), new CutLook { gender = Gender.Female, age = 25, hair = "Long", hairColour = "#d8b070",
                wear = new[] { ("Apparel_BasicShirt", "#c06040"), ("Apparel_Pants", "#4a3a2a") } });
            HoldOthersAway(a, b);
            bool east = false;
            ShowScene s = new ShowScene
            {
                name = "wade",
                hero = a,
                focus = () => (DrawnAt(a) + DrawnAt(b)) / 2f,
                each = () =>
                {
                    foreach (Pawn p in new[] { a, b })
                    {
                        if (!p.pather.Moving)
                        {
                            east = p.Position.x < middle.x;
                            Job go = JobMaker.MakeJob(JobDefOf.Goto, new IntVec3(middle.x + (east ? 6 : -6), 0, p.Position.z));
                            go.playerForced = true;
                            p.jobs.StartJob(go, JobCondition.InterruptForced);
                        }
                    }
                },
                settle = 150, gap = 50, moments = 3, iso = 4.5f,
            };
            ShowView(s, "a", -20f, 10f, 5f, 0.5f);
            ShowView(s, "b", 25f, 14f, 6f, 0.5f);
            return s;
        }
        // ---- 2026-12-14 night (2_screenshots): grass, and scenes for the rest of the current gallery ----

        private static Zone showZone;
        private static float showGrassClear;   // (cells round the middle left without sown grass: the limbs and the knockback, so the legs and the thrown body show)   // (the fishing scene's zone, taken away before the next scene)

        private static void ShowEndZone()
        {
            if (showZone != null)
            {
                showZone.Delete(false);
                showZone = null;
            }
        }

        // On a save: its own colonists sent well out of the pictures (HoldOthersAway's place, 18 cells off, was in the
        // wide views' backgrounds as a crowd), and the filth of earlier scenes (blood) mopped up round the patch.
        private static void ShowSendAway()
        {
            foreach (Pawn p in map.mapPawns.FreeColonistsSpawned.ToList())
            {
                if (spawned.Contains(p) || p.carryTracker == null)
                {
                    continue;
                }
                if (p.Position.DistanceTo(middle) < 40f)
                {
                    IntVec3 far = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(middle.x > map.Size.x / 2 ? -50 : 50, 0, 0), map, 8);
                    p.Position = far;
                    p.Notify_Teleported();
                }
                Hold(p);
            }
            foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, 16f, true).ToList())
            {
                if (t is Filth && !t.Destroyed)
                {
                    t.Destroy();
                }
            }
        }

        // Trees and bushes within radius taken away (they stood in front of the cameras); grass and the colony's buildings kept.
        private static void ShowClearTrees(float radius)
        {
            foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, radius, true).ToList())
            {
                if (!t.Destroyed && !spawned.Contains(t) && t is Plant plant && plant.def.plant != null
                    && (plant.def.plant.IsTree || plant.def.plant.visualSizeRange.max > 0.9f && !plant.def.defName.Contains("Grass")))
                {
                    t.Destroy();
                }
            }
        }

        // Grass sown round the scene after it is set up (the gallery's pictures stand in grass; the scenes cleared every
        // plant within 18 cells, which left bare ground). Thinner near the middle, so less of the figures is hidden.
        // M3AT_SHOW_GRASS=0 leaves the ground bare as before.
        private static void ShowSowGrass(float radius)
        {
            if (LaunchEnv.Get("M3AT_SHOW_GRASS") == "0")
            {
                return;
            }
            ThingDef grass = DefDatabase<ThingDef>.GetNamedSilentFail("Plant_Grass");
            ThingDef tall = DefDatabase<ThingDef>.GetNamedSilentFail("Plant_TallGrass");
            if (grass == null)
            {
                return;
            }
            if (showGrassClear > 0f)
            {
                // (the land's own grass there too: on the save the meadow's hid the legs)
                foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, showGrassClear, true).ToList())
                {
                    if (t is Plant && !t.Destroyed && !spawned.Contains(t))
                    {
                        t.Destroy();
                    }
                }
            }
            Rand.PushState(20261214);
            try
            {
                foreach (IntVec3 c in GenRadial.RadialCellsAround(middle, radius, true))
                {
                    if (!c.InBounds(map) || c.GetEdifice(map) != null || c.GetPlant(map) != null || c.GetFirstPawn(map) != null
                        || c.GetFirstItem(map) != null || c.GetTerrain(map).IsWater || c.GetTerrain(map).fertility < 0.5f)
                    {
                        continue;
                    }
                    if (c.DistanceTo(middle) < showGrassClear || !Rand.Chance(c.DistanceTo(middle) < 5f ? 0.3f : 0.6f))
                    {
                        continue;
                    }
                    bool far = c.DistanceTo(middle) > 7f;   // (tall grass near the middle stood in front of the close cameras)
                    Plant plant = (Plant)GenSpawn.Spawn(ThingMaker.MakeThing(far && tall != null && Rand.Chance(0.15f) ? tall : grass), c, map);
                    plant.Growth = far ? Rand.Range(0.45f, 1f) : Rand.Range(0.3f, 0.6f);
                }
            }
            finally
            {
                Rand.PopState();
            }
        }

        // A mother holding her baby (Biotech), the father beside her talking.
        private static ShowScene ShowBaby()
        {
            if (!ModsConfig.BiotechActive)
            {
                return null;
            }
            Pawn mother = CutPawn(middle, new CutLook { gender = Gender.Female, age = 27, hair = "Bob", hairColour = "#2a1a12", skin = "#c08a62",
                wear = new[] { ("Apparel_BasicShirt", "#7a9ab0"), ("Apparel_Pants", "#4a3a2a") } });
            Pawn father = CutPawn(middle + new IntVec3(-1, 0, 1), new CutLook { gender = Gender.Male, age = 30, hair = "Wavy", hairColour = "#3a2416", beard = "Full",
                wear = new[] { ("Apparel_CollarShirt", "#d8d0b8"), ("Apparel_Pants", "#3a4a3a") } });
            Pawn baby = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                fixedBiologicalAge: 0.6f, fixedChronologicalAge: 0.6f, developmentalStages: DevelopmentalStage.Baby));
            Spawn(baby, middle + IntVec3.East);
            HoldOthersAway(mother, father, baby);
            Job wait = JobMaker.MakeJob(JobDefOf.Wait, 100000);
            wait.playerForced = true;
            mother.jobs.StartJob(wait, JobCondition.InterruptForced);
            mother.carryTracker.TryStartCarry(baby, 1, false);
            Hold(father);
            int turn = -1;
            ShowScene s = new ShowScene
            {
                name = "baby",
                hero = mother,
                heroYaw = 15f,
                focus = () => DrawnAt(mother) + new Vector3(-0.4f, 0f, 0.3f),
                each = () =>
                {
                    mother.Rotation = Rot4.South;
                    father.Rotation = Rot4.East;
                    int now = Find.TickManager.TicksGame / 160;
                    if (now != turn)
                    {
                        turn = now;
                        WalkFigures.TalkTestPawn = father.thingIDNumber;
                        WalkFigures.TalkTestClip = turn % 2 == 0 ? "talk" : "talk~2";
                    }
                },
                settle = 60, gap = 80, moments = 2, iso = 4f,
                hours = new[] { 10.5f, 18.6f },
            };
            ShowView(s, "front", 10f, 8f, 3.6f, 0.6f);
            ShowView(s, "close", -20f, 10f, 2.6f, 0.65f, new Vector3(0.4f, 0f, -0.3f));
            ShowView(s, "pair", 35f, 12f, 4.2f, 0.6f);
            return s;
        }

        // A wounded colonist limping along (cuts on the chest, a cracked jaw, a bruised leg), a friend walking beside her.
        private static ShowScene ShowHurt()
        {
            Pawn hurt = CutPawn(middle + new IntVec3(-3, 0, 0), new CutLook { gender = Gender.Female, age = 23, hair = "Bob", hairColour = "#6a6a70",
                wear = new[] { ("Apparel_BasicShirt", "#6a90a8"), ("Apparel_Pants", "#5a7088") } });
            Pawn friend = CutPawn(middle + new IntVec3(-3, 0, 1), new CutLook { gender = Gender.Male, age = 31, hair = "Military", hairColour = "#2a1a12",
                wear = new[] { ("Apparel_CollarShirt", "#c8b8a0"), ("Apparel_Pants", "#4a4030"), ("Apparel_FlakVest", null) } });
            BodyPartRecord torso = hurt.RaceProps.body.corePart;
            for (int k = 0; k < 3; k++)
            {
                Hediff cut = HediffMaker.MakeHediff(HediffDefOf.Cut, hurt, torso);
                cut.Severity = 2.5f;
                hurt.health.AddHediff(cut, torso);
            }
            List<BodyPartRecord> parts = hurt.health.hediffSet.GetNotMissingParts().ToList();
            BodyPartRecord jaw = parts.FirstOrDefault(r => r.def.defName == "Jaw");
            HediffDef crack = DefDatabase<HediffDef>.GetNamedSilentFail("Crack");
            if (jaw != null && crack != null)
            {
                Hediff h = HediffMaker.MakeHediff(crack, hurt, jaw);
                h.Severity = 2f;
                hurt.health.AddHediff(h, jaw);
            }
            BodyPartRecord leg = parts.FirstOrDefault(r => r.def.defName == "Leg");
            HediffDef bruise = DefDatabase<HediffDef>.GetNamedSilentFail("Bruise");
            if (leg != null && bruise != null)
            {
                Hediff h = HediffMaker.MakeHediff(bruise, hurt, leg);
                h.Severity = 6f;
                hurt.health.AddHediff(h, leg);
            }
            HoldOthersAway(hurt, friend);
            bool east = true;
            ShowScene s = new ShowScene
            {
                name = "hurt",
                hero = hurt,
                focus = () => DrawnAt(hurt),
                each = () =>
                {
                    if (!hurt.pather.Moving)
                    {
                        east = hurt.Position.x < middle.x;
                        Job go = JobMaker.MakeJob(JobDefOf.Goto, new IntVec3(middle.x + (east ? 3 : -3), 0, middle.z));
                        go.playerForced = true;
                        go.locomotionUrgency = LocomotionUrgency.Amble;
                        hurt.jobs.StartJob(go, JobCondition.InterruptForced);
                    }
                    if (!friend.pather.Moving || friend.Position.DistanceTo(hurt.Position) > 2.5f)
                    {
                        Job go = JobMaker.MakeJob(JobDefOf.Goto, hurt.Position + new IntVec3(east ? -1 : 1, 0, 1));
                        go.playerForced = true;
                        go.locomotionUrgency = LocomotionUrgency.Amble;
                        friend.jobs.StartJob(go, JobCondition.InterruptForced);
                    }
                },
                settle = 90, gap = 60, moments = 3, iso = 4f,
                hours = new[] { 10.5f, 18.6f },
            };
            ShowView(s, "a", -25f, 9f, 3.8f, 0.6f);
            ShowView(s, "b", 30f, 12f, 4.2f, 0.6f);
            return s;
        }

        // Three bearded men talking round a campfire (the painted beards and the face shading in a low sun).
        private static ShowScene ShowBeards()
        {
            ThingDef fireDef = ThingDef.Named("Campfire");
            Thing fire = ThingMaker.MakeThing(fireDef, fireDef.MadeFromStuff ? GenStuff.DefaultStuffFor(fireDef) : null);
            fire.SetFaction(Faction.OfPlayer);
            fire = Spawn(fire, middle + new IntVec3(0, 0, 1));
            fire.TryGetComp<CompRefuelable>()?.Refuel(50f);
            Pawn a = CutPawn(middle + new IntVec3(-1, 0, 0), new CutLook { gender = Gender.Male, age = 34, hair = "Wavy", hairColour = "#a04a20", beard = "Full",
                wear = new[] { ("Apparel_CollarShirt", "#c8c0a8"), ("Apparel_Pants", "#4a4030"), ("Apparel_Parka", "#5a6a4a") } });
            Pawn b = CutPawn(middle + new IntVec3(1, 0, 0), new CutLook { gender = Gender.Male, age = 41, hair = "Military", hairColour = "#2a1a12", beard = "Boxed", skin = "#a06a48",
                wear = new[] { ("Apparel_BasicShirt", "#8a3a2a"), ("Apparel_Pants", "#3a3a40") } });
            Pawn c = CutPawn(middle + new IntVec3(0, 0, 2), new CutLook { gender = Gender.Male, age = 66, hair = "Curly", hairColour = "#c8c8c8", beard = "Anchor",
                wear = new[] { ("Apparel_CollarShirt", "#e0d8c8"), ("Apparel_Pants", "#4a3a2a"), ("Apparel_Duster", "#6a4a2a"), ("Apparel_CowboyHat", "#5a3a22") } });
            HoldOthersAway(a, b, c);
            Hold(a);
            Hold(b);
            Hold(c);
            int turn = -1;
            ShowScene s = new ShowScene
            {
                name = "beards",
                hero = a,
                heroYaw = 250f,
                focus = () => middle.ToVector3Shifted() + new Vector3(0f, 0f, 0.8f),
                each = () =>
                {
                    a.Rotation = Rot4.East;
                    b.Rotation = Rot4.West;
                    c.Rotation = Rot4.South;
                    int now = Find.TickManager.TicksGame / 150;
                    if (now != turn)
                    {
                        turn = now;
                        Pawn talker = turn % 3 == 0 ? a : turn % 3 == 1 ? b : c;
                        WalkFigures.TalkTestPawn = talker.thingIDNumber;
                        WalkFigures.TalkTestClip = turn % 2 == 0 ? "talk" : "talk~2";
                    }
                },
                settle = 60, gap = 80, moments = 2, iso = 4f,
                hours = new[] { 10.5f, 18.6f, 18.9f },
            };
            ShowView(s, "front", 0f, 9f, 4.6f, 0.62f);
            ShowView(s, "left", -28f, 8f, 4.2f, 0.62f);
            ShowView(s, "right", 28f, 8f, 4.2f, 0.62f);
            return s;
        }

        // Headgear from other mods built from their sprites (BuiltHats.cs), one per mod as far as there are mods, five people
        // chatting in a loose row. Skipped when no loaded mod has such headgear.
        private static ShowScene ShowHats()
        {
            // (the models load on the first figure drawn, and BuildsHat needs them: a run starting with this scene had none)
            HarmonyLib.AccessTools.Method(typeof(WalkFigures), "Ready")?.Invoke(null, null);
            List<ThingDef> all = DefDatabase<ThingDef>.AllDefsListForReading.Where(d => d.IsApparel && WalkFigures.BuildsHat(d)).ToList();
            if (all.Count == 0)
            {
                Note("showcase hats: no headgear built from sprites in the loaded mods");
                return null;
            }
            List<ThingDef> hats = new List<ThingDef>();
            foreach (IGrouping<string, ThingDef> g in all.GroupBy(d => d.modContentPack?.PackageId ?? ""))
            {
                hats.Add(g.OrderBy(d => d.defName).First());
            }
            foreach (ThingDef d in all.OrderBy(d => d.defName))
            {
                if (hats.Count >= 5)
                {
                    break;
                }
                if (!hats.Contains(d))
                {
                    hats.Add(d);
                }
            }
            hats = hats.Take(5).ToList();
            Note("showcase hats: " + string.Join(", ", hats.Select(d => d.defName + " (" + d.modContentPack?.PackageId + ")")));
            string[] hairs = { "Long", "Wavy", "Bob", "Rockstar", "Braids" };
            string[] colours = { "#c87a3a", "#2a1a12", "#e0c080", "#4a3020", "#1a1a1a" };
            string[] shirts = { "#c8b8a0", "#7a9ab0", "#a05a4a", "#6a8a5a", "#d8d0c0" };
            List<Pawn> row = new List<Pawn>();
            for (int i = 0; i < hats.Count; i++)
            {
                row.Add(CutPawn(middle + new IntVec3(i - hats.Count / 2, 0, i % 2), new CutLook { gender = i % 2 == 0 ? Gender.Female : Gender.Male, age = 24 + 4 * i,
                    hair = hairs[i], hairColour = colours[i], wear = new[] { ("Apparel_CollarShirt", shirts[i]), ("Apparel_Pants", "#3a3a40"), (hats[i].defName, (string)null) } }));
            }
            HoldOthersAway(row.ToArray());
            foreach (Pawn p in row)
            {
                Hold(p);
            }
            int turn = -1;
            ShowScene s = new ShowScene
            {
                name = "hats",
                hero = row[0],
                heroYaw = 20f,
                focus = () => middle.ToVector3Shifted() + new Vector3(0f, 0f, 0.5f),
                each = () =>
                {
                    foreach (Pawn p in row)
                    {
                        p.Rotation = Rot4.South;
                    }
                    int now = Find.TickManager.TicksGame / 150;
                    if (now != turn && row.Count >= 2)
                    {
                        turn = now;
                        Pawn talker = row[turn % row.Count];
                        WalkFigures.TalkTestPawn = talker.thingIDNumber;
                        WalkFigures.TalkTestClip = turn % 2 == 0 ? "talk" : "talk~2";
                    }
                },
                settle = 60, gap = 80, moments = 2, iso = 4.5f,
            };
            ShowView(s, "front", 0f, 8f, 6.5f, 0.62f);
            ShowView(s, "closeL", -10f, 7f, 3.6f, 0.65f, new Vector3(-1.5f, 0f, 0f));
            ShowView(s, "closeR", 10f, 7f, 3.6f, 0.65f, new Vector3(1.5f, 0f, 0f));
            return s;
        }

        // Fishing (Odyssey): a pond laid north of the patch with a fishing zone on it, two colonists fishing from its bank.
        private static ShowScene ShowFish()
        {
            JobDef fishJob = DefDatabase<JobDef>.GetNamedSilentFail("Fish");
            TerrainDef deep = DefDatabase<TerrainDef>.GetNamedSilentFail("WaterDeep") ?? DefDatabase<TerrainDef>.GetNamedSilentFail("WaterChestDeep");
            TerrainDef shallow = DefDatabase<TerrainDef>.GetNamedSilentFail("WaterShallow");
            if (!ModsConfig.OdysseyActive || fishJob == null || deep == null || shallow == null)
            {
                return null;
            }
            Zone_Fishing zone = new Zone_Fishing(map.zoneManager);
            map.zoneManager.RegisterZone(zone);
            showZone = zone;
            for (int x = -7; x <= 7; x++)
            {
                for (int z = 1; z <= 9; z++)
                {
                    IntVec3 c = middle + new IntVec3(x, 0, z);
                    if (!c.InBounds(map) || c.GetEdifice(map) != null)
                    {
                        continue;
                    }
                    bool edge = Mathf.Abs(x) == 7 || z == 9;   // (deep right up to the bank: the spot must touch the stand cell)
                    floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                    map.terrainGrid.SetTerrain(c, edge ? shallow : deep);
                    if (!edge)
                    {
                        zone.AddCell(c);
                    }
                }
            }
            Pawn a = CutPawn(middle + new IntVec3(-1, 0, 0), new CutLook { gender = Gender.Female, age = 22, hair = "Braids", hairColour = "#d0d0d8",
                wear = new[] { ("Apparel_BasicShirt", "#4a4a50"), ("Apparel_Pants", "#6a5a40"), ("Apparel_Parka", "#8a2a2a") } });
            Pawn b = CutPawn(middle + new IntVec3(3, 0, 0), new CutLook { gender = Gender.Male, age = 52, hair = "Curly", hairColour = "#8a8a8a", beard = "Full",
                wear = new[] { ("Apparel_CollarShirt", "#d0c8b0"), ("Apparel_Pants", "#3a4a3a"), ("Apparel_CowboyHat", "#6a4a2a") } });
            HoldOthersAway(a, b);
            a.jobs.debugLog = LaunchEnv.Get("M3AT_SHOW_FISHLOG") == "1";   // (the game's own log of a's jobs starting and ending)
            int fishTries = 0;
            ShowScene s = new ShowScene
            {
                name = "fish",
                hero = a,
                heroYaw = 205f,
                focus = () => middle.ToVector3Shifted() + new Vector3(1f, 0f, 0.8f),
                each = () =>
                {
                    foreach ((Pawn p, int x) in new[] { (a, -1), (b, 3) })
                    {
                        // (Dubs Bad Hygiene's needs kept full: its washAtCell job took both into the pond instead)
                        foreach (Need need in p.needs?.AllNeeds ?? new List<Need>())
                        {
                            if (need.def.defName == "Hygiene" || need.def.defName == "Bladder" || need.def.defName == "DBHThirst")
                            {
                                need.CurLevelPercentage = 1f;
                            }
                        }
                        if (p.CurJobDef != fishJob)
                        {
                            fishTries++;
                            if (fishTries == 3 || fishTries == 60)
                            {
                                Note("showcase fish: " + p.LabelShort + " not fishing (try " + fishTries + "): job " + (p.CurJobDef?.defName ?? "none")
                                    + ", at " + p.Position + ", spot " + (middle + new IntVec3(x, 0, 1)).GetTerrain(map)?.defName + " zone "
                                    + ((middle + new IntVec3(x, 0, 1)).GetZone(map)?.label ?? "none") + ", can reserve "
                                    + p.CanReserve(middle + new IntVec3(x, 0, 1), 1, -1, ReservationLayerDefOf.Floor));
                            }
                            Job job = JobMaker.MakeJob(fishJob, middle + new IntVec3(x, 0, 1), middle + new IntVec3(x, 0, 0));
                            job.playerForced = true;
                            p.jobs.StartJob(job, JobCondition.InterruptForced);
                        }
                    }
                },
                ready = () => a.CurJobDef == fishJob && !a.pather.Moving,
                settle = 120, gap = 80, moments = 2, iso = 5f,
                hours = new[] { 10.5f, 18.6f },
            };
            ShowView(s, "bank", 200f, 12f, 5f, 0.5f);
            ShowView(s, "side", 255f, 10f, 4.5f, 0.5f, new Vector3(-1f, 0f, 0f));
            ShowView(s, "back", 20f, 16f, 5.5f, 0.5f);
            return s;
        }
        // ---- 2026-12-14 (Maru, after the night): the knockback and the prosthetic limbs of the current gallery ----

        // Facial Animation's face parts set by their controllers' FaceTypeDefName (as CutSetMouths does a mouth), once its
        // controllers exist (they are made on the first draws): true when every controller was found.
        private static int showFaceTries;

        private static bool ShowFaceParts(Pawn p, params (string comp, string def)[] parts)
        {
            bool all = true;
            List<string> done = new List<string>();
            foreach ((string comp, string def) in parts)
            {
                ThingComp c = p.AllComps.FirstOrDefault(x => x.GetType().Name == comp);
                System.Reflection.PropertyInfo byName = c?.GetType().GetProperty("FaceTypeDefName");
                if (byName == null)
                {
                    all = false;
                    continue;
                }
                string had = null;
                try
                {
                    had = (string)byName.GetValue(c);
                    byName.SetValue(c, def);
                    c.GetType().GetMethod("SetDirty")?.Invoke(c, null);
                    c.GetType().GetMethod("ReloadIfNeed")?.Invoke(c, null);
                    done.Add(comp + " " + had + " -> " + byName.GetValue(c));
                }
                catch (Exception e)
                {
                    // (its controllers aren't ready until the face has been drawn: tried again next tick, the failure
                    // noted only if it goes on)
                    all = false;
                    if (++showFaceTries != 300)
                    {
                        continue;
                    }
                    Exception inner = e.InnerException ?? e;
                    // (which face type defs of that kind are loaded, by their class's name: LidTypeDef for the lids)
                    string kind = comp.Replace("ControllerComp", "TypeDef");
                    List<string> loaded = new List<string>();
                    foreach (Type dt in GenTypes.AllSubclassesNonAbstract(typeof(Def)).Where(dt => dt.Name == kind))
                    {
                        System.Collections.IEnumerable defsOf = (System.Collections.IEnumerable)typeof(DefDatabase<>).MakeGenericType(dt).GetProperty("AllDefs").GetValue(null);
                        foreach (Def d in defsOf)
                        {
                            loaded.Add(d.defName);
                        }
                    }
                    Note("face part " + comp + " " + def + " not set (had " + had + "): " + inner.GetType().Name + ": " + inner.Message
                        + "; loaded " + kind + ": " + string.Join(" ", loaded));
                }
            }
            if (all)
            {
                Note("face parts of " + p.LabelShort + ": " + string.Join(", ", done));
            }
            return all;
        }

        // Her hair, of her length and look, from the test mod list's hair mods: Gloomy Hair mk2's longB (brown, wavy, shoulder
        // length, the closest of those tried: AFU's F012 and F035 and Gloomy's longF hung over the eyes), else AFU's F012;
        // M3AT_SHOW_LIMBS_HAIR another; Cleopatra or Bob without the mods.
        private static string LimbsHair()
        {
            foreach (string name in new[] { LaunchEnv.Get("M3AT_SHOW_LIMBS_HAIR"), "longB", "AFUhairF012", "Cleopatra", "Bob" })
            {
                if (!string.IsNullOrEmpty(name) && DefDatabase<HairDef>.GetNamedSilentFail(name) != null)
                {
                    return name;
                }
            }
            return "Bob";
        }

        // A body part of this pawn by its def's name and side ("L"/"R"), or null.
        private static BodyPartRecord ShowPart(Pawn p, string def, string side)
        {
            foreach (BodyPartRecord part in p.RaceProps.body.AllParts)
            {
                if (part.def.defName == def && WalkFigures.SideOf(part) == side)
                {
                    return part;
                }
            }
            return null;
        }

        // One woman in only a shirt with archotech and bionic parts alternating (Maru's own gallery picture): left arm
        // archotech, right arm bionic, left leg bionic, right leg archotech, an eye of each; drafted with a sword.
        private static ShowScene ShowLimbs()
        {
            string sword = DefDatabase<ThingDef>.GetNamedSilentFail("MeleeWeapon_MonoSword") != null ? "MeleeWeapon_MonoSword" : "MeleeWeapon_LongSword";
            // (as Maru's "Hermine" of the current gallery, read off the picture: dark brown bob with a fringe, pale skin, a navy
            // shirt and nothing else; she was a quick test colonist, in no save)
            // Hair of her length (shoulder length with a fringe); her face parts from Facial Animation - Retexture, matched to the
            // picture: the flat half-closed lid, the short brow, the small wavy mouth (ShowFaceParts, once the face is drawn).
            Pawn a = CutPawn(middle, new CutLook { gender = Gender.Female, body = "Female", age = 22,
                hair = LimbsHair(), hairColour = "#5a3822", skin = "#f0d6c4",
                wear = new[] { ("Apparel_BasicShirt", "#2c3654"), ("Apparel_ShortShorts", "#3a3a42") }, weapon = sword });   // (shorts: Maru, 2026-12-14)
            bool faced = false;
            string[][] parts =
            {
                new[] { "ArchotechArm", "Shoulder", "L" }, new[] { "BionicArm", "Shoulder", "R" },
                new[] { "BionicLeg", "Leg", "L" }, new[] { "ArchotechLeg", "Leg", "R" },
                new[] { "ArchotechEye", "Eye", "L" }, new[] { "BionicEye", "Eye", "R" },
            };
            List<string> fitted = new List<string>();
            foreach (string[] f in parts)
            {
                HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(f[0]);
                BodyPartRecord part = ShowPart(a, f[1], f[2]);
                if (def != null && part != null)
                {
                    a.health.AddHediff(def, part);
                    fitted.Add(f[0] + " " + f[2]);
                }
            }
            showGrassClear = 3.5f;
            Note("showcase limbs: " + string.Join(", ", fitted) + "; " + WalkFigures.AutoLimbs(a) + "; body " + a.story?.bodyType?.defName
                + ", hair " + a.story?.hairDef?.defName);
            a.skills.GetSkill(SkillDefOf.Melee).Level = 20;
            HoldOthersAway(a);
            a.drafter.Drafted = true;
            ShowScene s = new ShowScene
            {
                name = "limbs",
                hero = a,
                heroYaw = 190f,
                focus = () => DrawnAt(a),
                each = () =>
                {
                    if (!faced)
                    {
                        faced = ShowFaceParts(a, ("LidControllerComp", LaunchEnv.Get("M3AT_SHOW_LIMBS_LID") ?? "LidSharpest"), ("BrowControllerComp", "BrowShort"),
                            ("MouthControllerComp", "MouthImpish"));
                    }
                    // (kept drafted and standing: in one run she undrafted and walked off with the sword on her back)
                    if (!a.Drafted)
                    {
                        a.drafter.Drafted = true;
                    }
                    if (a.pather.Moving)
                    {
                        a.pather.StopDead();
                    }
                    a.Rotation = Rot4.North;
                },
                settle = 60, gap = 60, moments = 2, iso = 3.5f, realRun = 2.5f,
            };
            ShowView(s, "front", 180f, 10f, 2.8f, 0.6f);
            ShowView(s, "left", 145f, 11f, 2.8f, 0.6f);
            ShowView(s, "right", 215f, 11f, 2.8f, 0.6f);
            ShowView(s, "full", 195f, 13f, 3.6f, 0.55f);
            return s;
        }

        // The knockback (Maru: show off the ragdoll fling): a knight with a legendary plasteel warhammer and melee 20 strikes
        // down hurt, unarmed raiders one after another; each falling blow throws the body (Flings, the ragdoll). The game
        // runs at normal speed in slices, paused for each photo, as a ragdoll steps on frame time times the game's speed
        // (stepped ticks leave it standing). Each round is seen from one of three cameras across the blow's way.
        private static IEnumerator ShowKnockback(bool onSave)
        {
            ClearPatch();
            ClearRock(18f);
            if (onSave)
            {
                ShowClearTrees(14f);
            }
            else
            {
                ShowClearAround(18f);
                CutClearBuildings(45f);
            }
            PutOutSmoke(20f);
            PreviewAnimalsAway();
            ShowFolder("show_knockback");
            List<float> hours = new List<float>();
            foreach (string part in (LaunchEnv.Get("M3AT_SHOW_SCENE_HOURS") ?? "14.5").Split(','))
            {
                if (float.TryParse(part.Trim(), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float h))
                {
                    hours.Add(h);
                }
            }
            ShowHour(hours.Count > 0 ? hours[0] : 14.5f);
            IntVec3 knightAt = middle + new IntVec3(-2, 0, 0);
            Pawn knight = CutPawn(knightAt, new CutLook { gender = Gender.Male, age = 35, hair = "Military", hairColour = "#2a1a12", beard = "Full",
                wear = new[] { ("Apparel_BasicShirt", "#d8d0c0"), ("Apparel_Pants", "#3a3a40"), ("Apparel_PlateArmor", null) } });
            ThingDef hammerDef = DefDatabase<ThingDef>.GetNamedSilentFail("MeleeWeapon_Warhammer") ?? DefDatabase<ThingDef>.GetNamedSilentFail("MeleeWeapon_Mace");
            if (hammerDef != null)
            {
                ThingWithComps hammer = (ThingWithComps)ThingMaker.MakeThing(hammerDef, hammerDef.MadeFromStuff ? (ThingDefOf.Plasteel.stuffProps != null ? ThingDefOf.Plasteel : GenStuff.DefaultStuffFor(hammerDef)) : null);
                hammer.TryGetComp<CompQuality>()?.SetQuality(QualityCategory.Legendary, ArtGenerationContext.Colony);
                knight.equipment.DestroyAllEquipment();
                knight.equipment.AddEquipment(hammer);
            }
            knight.skills.GetSkill(SkillDefOf.Melee).Level = 20;
            HoldOthersAway(knight);
            if (onSave)
            {
                ShowSendAway();
            }
            showGrassClear = 4.5f;
            ShowSowGrass(18f);
            showGrassClear = 0f;
            knight.drafter.Drafted = true;
            yield return ShowStep(30);
            yield return ShowWaitHair();
            int rounds = 8;
            int.TryParse(LaunchEnv.Get("M3AT_SHOW_KNOCKS"), out int asked);
            if (asked > 0)
            {
                rounds = asked;
            }
            float[] yaws = { 180f, 150f, 210f };   // (from the north: the afternoon sun's glare rings were in the views from the south)
            for (int r = 0; r < rounds; r++)
            {
                if (knight.Dead || knight.Downed)
                {
                    Note("knockback: the knight went down");
                    break;
                }
                ShowHeal(knight);
                ShowClearSky();
                // (loose items gone first: dropped gear and ammo stood under the knight's feet)
                foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, 12f, true).ToList())
                {
                    if (t.def.category == ThingCategory.Item && !t.Destroyed)
                    {
                        t.Destroy();
                    }
                }
                // A raider two cells east, unarmed and hurt (pain near the edge), so one hammer blow puts him down.
                Pawn victim = NewRaider(r % 2 == 0 ? "Pirate" : "Mercenary_Slasher", knight.Position + new IntVec3(2, 0, 0), false);
                victim.equipment?.DestroyAllEquipment();
                BodyPartRecord torso = victim.RaceProps.body.corePart;
                for (int k = 0; k < 12 && victim.health.hediffSet.PainTotal < 0.55f; k++)
                {
                    Hediff bruise = HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamedSilentFail("Bruise") ?? HediffDefOf.Cut, victim, torso);
                    bruise.Severity = 3f;
                    victim.health.AddHediff(bruise, torso);
                }
                victim.Rotation = Rot4.West;
                Hold(victim);
                knight.Rotation = Rot4.East;
                float yaw = yaws[r % yaws.Length];
                Vector3 mid = knightAt.ToVector3Shifted() + new Vector3(2.2f, 0f, 0f);
                // The camera set before the blow (the main view waits on its pose), the knight sent at him.
                IsoRim.ViewPose view = ShowEye(new Vector3(mid.x, 0.6f, mid.z), yaw, 9f, 5.2f);
                yield return ShowPhoto("knock_r" + r + "_y" + yaw.ToString("000") + "_ready", view);
                KeepAttacking(knight, new[] { victim }, true);
                yield return Unpaused(null, () => victim.Dead || victim.Downed || knight.Downed, 25f);
                if (!(victim.Dead || victim.Downed))
                {
                    Note("knockback: round " + r + ": the raider stayed up");
                    victim.Destroy();
                    continue;
                }
                int hit = Find.TickManager.TicksGame;
                IntVec3 from = victim.Position;
                yield return ShowPhoto("knock_r" + r + "_y" + yaw.ToString("000") + "_t00", view);
                foreach (int t in new[] { 3, 6, 10, 15, 22, 32, 50 })
                {
                    int until = hit + t;
                    yield return Unpaused(null, () => Find.TickManager.TicksGame >= until, 5f);
                    Vector3 at = victim.Dead && victim.Corpse != null ? victim.Corpse.DrawPos : victim.DrawPos;
                    // (the camera follows the body a little, so a long throw stays in the picture)
                    Vector3 f = Vector3.Lerp(mid, new Vector3(at.x, 0f, at.z), 0.4f);
                    yield return ShowPhoto("knock_r" + r + "_y" + yaw.ToString("000") + "_t" + (Find.TickManager.TicksGame - hit).ToString("D2"),
                        ShowEye(new Vector3(f.x, 0.6f, f.z), yaw, 9f, 5.2f));
                }
                IntVec3 to = victim.Dead && victim.Corpse != null ? victim.Corpse.Position : victim.Position;
                Note("knockback round " + r + ": " + (victim.Dead ? "killed" : "downed") + ", thrown " + from + " -> " + to
                    + " (flingBodies " + WalkFigures.FlingBodies + ", ragdolls " + WalkFigures.Ragdolls + ")");
                if (victim.Dead)
                {
                    victim.Corpse?.Destroy();
                }
                else if (!victim.Destroyed)
                {
                    victim.Destroy();
                }
                ClearBodies();
                foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, 12f, true).ToList())
                {
                    if ((t is Filth || t.def.category == ThingCategory.Item) && !t.Destroyed && !spawned.Contains(t))
                    {
                        t.Destroy();
                    }
                }
                knight.jobs.EndCurrentJob(JobCondition.InterruptForced);
                knight.Position = knightAt;
                knight.Notify_Teleported();
                yield return ShowStep(10);
            }
        }
    }
}
#endif
