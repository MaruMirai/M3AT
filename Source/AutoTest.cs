#if AUTOTEST
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using HarmonyLib;
using IsoRim;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;
using Verse.AI.Group;

namespace M3AT
{
    // A test driver for features that are hard to set up by hand: each scenario spawns its own pawns on a clear patch of
    // the map, sets up what it tests through the game's own code, points IsoRim's camera at it, and writes pictures of the
    // 3D view (Api.RequestSceneImage, no interface) and a probe of the figure's state each tick, then a report of which
    // checks passed. Only in a build with AUTOTEST defined (dotnet build Source/M3AT.csproj -p:DefineConstants=AUTOTEST),
    // and only when the game is started with -m3atTest=<scenario,...> (all: every one), best with -quicktest:
    //
    //   ./RimWorld -quicktest -m3atTest=all [-m3atTestOut=<folder>] [-m3atTestVideo] [-m3atTestQuit]
    //
    // Stills mode (the default) pauses the game and moves it on one tick a frame, so every picture is at a known tick.
    // -m3atTestVideo runs it at normal speed instead and records the game window with ffmpeg (x11grab), one clip per
    // scenario, for a person to look at. -m3atTestQuit closes the game when done.
    //
    // -m3atTest=shots -m3atTestLoad=<save> loads that save instead and changes nothing in it: the camera held at the
    // freecam eye saved with the game, it steps the game a tick a frame for -m3atShotTicks (300) and writes a scene image
    // every -m3atShotEvery (2) ticks (from -m3atShotFrom ticks in, 0; each file named by its tick), for picking the best
    // still (a Workshop picture) out of a run.
    [StaticConstructorOnStartup]
    internal static partial class AutoTest
    {
        private const string Tag = "[M3AT] [AutoTest] ";
        private const float LookHeight = 0.6f;   // cells over the ground the camera looks at
        private const float LookDistance = 4.5f;   // cells from it
        private const float LookPitch = 22f;   // degrees down
        private const float LookFov = 50f;
        private const int Clear = 6;   // cells round the middle of the test patch kept clear

        private static readonly string[] All = { "hitflash", "beatfire", "horseshoes", "hunker", "cuddle" };
        private static readonly object PoseOwner = new object();

        private static List<string> wanted;

        // Whether this run asked for the scenario by name ("all" doesn't hold the ones that change what the player sees
        // over the map, as contentnotice's message box would cover the others' pictures).
        internal static bool Wants(string name) => wanted != null && wanted.Contains(name);
        private static string outDir;
        private static bool video, quit;
        private static readonly Stack<IEnumerator> stack = new Stack<IEnumerator>();
        private static bool started;
        private static string loadAfterQuickTest;   // -m3atTestLoad with -quicktest: loaded once the quick test's map is up
        private static Game quickTestGame;          // that quick test's game, until the loaded one replaces it
        private static IDisposable pose;
        private static bool poseOff;   // the test's camera pose lets go of the view (Pose gives none)
        private static bool oneView;   // Shot takes only the scenario's own side, not the second view 90 degrees round
        private static Vector3 lookAt;
        private static float lookYaw;
        private static float lookPitch = LookPitch;   // degrees down (a scenario may look down more steeply, and puts it back)
        private static float lookDistance = LookDistance, lookHeight = LookHeight;   // (a scenario may come closer, and puts them back)
        private static bool imageDone;
        private static StreamWriter probe;
        private static readonly StringBuilder report = new StringBuilder();
        private static readonly List<Thing> spawned = new List<Thing>();
        private static IntVec3 middle;
        private static Map map;
        private static Process recorder;
        // Rendered videos (the default video mode; -m3atTestScreen records the screen instead): the game stepped a tick at a
        // time with exactly a tick of frame time (Time.maximumDeltaTime, which caps Time.deltaTime, at 1/60 s), so the game
        // ticks once and whatever runs on frame time (eases, ragdolls, a draw from the holster) moves a tick's worth, then
        // frozen (paused, the cap at 0) while IsoRim's scene image of it comes back, whose pixels go to ffmpeg. Smooth
        // whatever the frame rate, at the cost of running slower than the game would.
        private static bool screen;
        private static int ticksPerFrame = 2;   // game ticks a video frame (2: 30 frames a second)
        private static string renderFile;   // the video being rendered, ffmpeg started on its first picture
        private static Process renderer;
        private static FileStream rawOut;   // in Steam's container, where ffmpeg can't run: the raw frames, encoded on the host by autotest.sh
        private static int renderWidth, renderHeight, renderFrames;
        private static readonly Stopwatch renderTickTime = new Stopwatch(), renderWaitTime = new Stopwatch(), renderWriteTime = new Stopwatch();
        private static int renderWaitFrames;
        private static float maxDeltaWas = -1f;   // Time.maximumDeltaTime as the game had it, put back after a render
        private const float TickSeconds = 1f / 60f;
        private const int RenderWidth = 1600, RenderHeight = 900;   // a rendered video's size (CaptureView)
        private static string recordPending;   // the scenario whose recording starts on its first game tick (StartRecording)
        private static List<Pawn> heldAway = new List<Pawn>();   // the map's colonists HoldOthersAway sent off, let go after

        static AutoTest()
        {
            string which;
            if (!LaunchEnv.TestArg("m3atTest", out which) || string.IsNullOrEmpty(which))
            {
                return;
            }
            wanted = new List<string>(which == "all" ? All : which.Split(','));
            video = LaunchEnv.TestFlag("m3atTestVideo");
            screen = LaunchEnv.TestFlag("m3atTestScreen");
            ticksPerFrame = Math.Min(6, Math.Max(1, IntArg("m3atTestTicksPerFrame", 2)));
            quit = LaunchEnv.TestFlag("m3atTestQuit");
            string dir;
            if (!LaunchEnv.TestArg("m3atTestOut", out dir) || string.IsNullOrEmpty(dir))
            {
                dir = Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "autotest");
            }
            outDir = Path.Combine(dir, DateTime.Now.ToString("yyyyMMdd-HHmmss"));
            Directory.CreateDirectory(outDir);
            IsoRim.Api.BeforeViewUpdate += Frame;
            // In dev mode the game opens its log window on every error or warning, over the view being watched (and any
            // error a scenario logs is in Player.log and the report anyway), so its auto-open is turned off for the run,
            // as its "Auto-open is OFF" button does; KeepLogShut closes one opened before this ran.
            AccessTools.Field(typeof(LudeonTK.EditWindow_Log), "canAutoOpen")?.SetValue(null, false);
            FaceLayers.StackSize = Math.Min(8, Math.Max(1, IntArg("m3atStackSize", 8)));
            string save;
            if (LaunchEnv.TestArg("m3atTestLoad", out save) && !string.IsNullOrEmpty(save))
            {
                // Started with -quicktest (autotest.sh since 2026-12-10, so Steam sees the usual command line): the quick
                // test's map is made first and the save loaded from it (Frame); else at once from the main menu.
                if (GenCommandLine.CommandLineArgPassed("quicktest"))
                {
                    loadAfterQuickTest = save;
                }
                else
                {
                    LongEventHandler.ExecuteWhenFinished(() => GameDataSaveLoader.LoadGame(save));
                }
            }
            Log.Message(Tag + "will run " + string.Join(", ", wanted) + (video ? " (video)" : "") + " into " + outDir);
        }

        // Steps the run once a frame. A step that yields another IEnumerator (Ticks, Shot, WaitReal, a scenario) runs that
        // to its end first; one that yields anything else waits for the next frame.
        private static void Frame()
        {
            KeepLogShut();
            if (!started)
            {
                if (Current.ProgramState != ProgramState.Playing || Find.CurrentMap == null)
                {
                    return;
                }
                if (loadAfterQuickTest != null)
                {
                    // The quick test's game is up: the save asked for loaded from it, and the run started only once that
                    // game (a new Game) is playing with its map.
                    if (quickTestGame == null)
                    {
                        quickTestGame = Current.Game;
                        Log.Message(Tag + "loading " + loadAfterQuickTest + " from the quick test's map");
                        GameDataSaveLoader.LoadGame(loadAfterQuickTest);
                        return;
                    }
                    if (Current.Game == quickTestGame)
                    {
                        return;
                    }
                }
                started = true;
                stack.Push(Run());
            }
            try
            {
                while (stack.Count > 0)
                {
                    IEnumerator top = stack.Peek();
                    if (!top.MoveNext())
                    {
                        stack.Pop();
                        continue;
                    }
                    if (top.Current is IEnumerator inner)
                    {
                        stack.Push(inner);
                        continue;
                    }
                    break;
                }
            }
            catch (Exception e)
            {
                Log.Error(Tag + "failed: " + e);
                report.AppendLine().AppendLine("**The driver failed:** " + e.Message);
                stack.Clear();
                Finish();
                if (quit)
                {
                    // (else the game stayed open until autotest.sh's 30 minutes ran out, holding the lock: 2026-12-10)
                    Root.Shutdown();
                }
            }
        }

        private static void KeepLogShut()
        {
            LudeonTK.EditWindow_Log.wantsToOpen = false;
            if (Find.WindowStack != null && Find.WindowStack.IsOpen<LudeonTK.EditWindow_Log>())
            {
                Find.WindowStack.TryRemove(typeof(LudeonTK.EditWindow_Log), doCloseSound: false);
            }
        }

        // A mod's message box at the start of a game (the Wolfein race's notice about its 1.7 update, shown in every new
        // game, GrimWorld's), or another window, which forces the pause and is drawn over the pictures and the benchmark: noted and closed,
        // before every scenario and wherever a scenario needs the game to run.
        private static void CloseMessageBoxes()
        {
            // Again until none is left: closing one can open the next (VEF's asks about each new faction in turn).
            for (int pass = 0; pass < 100 && CloseMessageBoxesOnce(); pass++)
            {
            }
        }

        private static bool CloseMessageBoxesOnce()
        {
            bool any = false;
            foreach (Window w in new List<Window>(Find.WindowStack.Windows))
            {
                if (w.GetType().Name == "Dialog_NewFactionSpawning")
                {
                    // Vanilla Expanded Framework's question about a faction new to the loaded save: answered "Ignore" (only
                    // closed, it asks again), which the test never saves.
                    System.Reflection.MethodInfo ignore = HarmonyLib.AccessTools.Method(w.GetType(), "Ignore");
                    Note("answered Ignore to VEF's new faction window");
                    if (ignore != null)
                    {
                        ignore.Invoke(w, null);
                    }
                    else
                    {
                        w.Close(false);
                    }
                    any = true;
                    continue;
                }
                if (w is Dialog_MessageBox box)
                {
                    Note("closed a message box forcing the pause: " + (box.title ?? "") + " " + Clip(box.text.ToString().Replace("\n", " "), 300));
                    box.Close(false);
                    any = true;
                }
                else if (w.forcePause && (w.GetType().Namespace ?? "") != "M3AT")
                {
                    // Any other window forcing the pause (the game's choice of what to do with factions new to a loaded
                    // save held the perf runs of 2026-12-03 still); M3AT's own windows are kept.
                    Note("closed a window forcing the pause: " + w.GetType().FullName);
                    w.Close(false);
                    any = true;
                }
            }
            return any;
        }

        private static IEnumerator Run()
        {
            map = Find.CurrentMap;
            report.AppendLine("# M3AT autotest " + DateTime.Now.ToString("yyyy-MM-dd HH:mm")).AppendLine();
            report.AppendLine(video ? "Video mode: each scenario at normal speed, recorded." : "Stills mode: paused, one tick a frame.").AppendLine();
            int? seed = IsoRim.Api.Version >= 72 ? HarnessSeedOrNull() : null;
            report.AppendLine(seed.HasValue ? "Seed: " + seed.Value + " (IsoRim's -isorimseed: the world, colonists and every tick's random numbers the same each run)."
                : "Seed: none (IsoRim older than Api 72, or no -isorimseed): the world and colonists differ each run.").AppendLine();
            probe = new StreamWriter(Path.Combine(outDir, "probe.txt"));
            if (wanted.Count == 1 && (wanted[0] == "shots" || wanted[0] == "perf" || wanted[0] == "showbase"))
            {
                // (M3AT_BODYSTYLE in a save's run too: its grown pawns drawn in that style, the player's choice put back)
                string saveStyle = WalkFigures.RenamedStyle(LaunchEnv.Get("M3AT_BODYSTYLE")), keptStyle = SettingsMod.Settings.bodyStyle;
                if (!string.IsNullOrEmpty(saveStyle))
                {
                    SettingsMod.Settings.bodyStyle = saveStyle;
                    report.AppendLine("Body style for the whole run: " + saveStyle + ".").AppendLine();
                }
                yield return wanted[0] == "perf" ? Perf() : wanted[0] == "showbase" ? ShowBase() : Shots();
                SettingsMod.Settings.bodyStyle = keptStyle;
                Finish();
                if (quit)
                {
                    yield return WaitReal(1f);
                    Root.Shutdown();
                }
                yield break;
            }
            // The 3D view itself, as IsoRim starts every game flat (before, only the freecam saved as wanted turned it on).
            IsoRim.Api.View3DActive = true;
            pose = IsoRim.Api.PushViewPose(PoseOwner, Pose, new IsoRim.ViewPoseOptions { Priority = 1000 });
            Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
            middle = FindPatch();
            Log.Message(Tag + "test patch at " + middle);
            // M3AT_BODYSTYLE: every grown pawn of the run drawn in that body style (BodyStyles.cs), to film any scenario
            // in it (with M3AT_MODELS an export that has it); the player's own choice is put back at the end.
            string runStyle = WalkFigures.RenamedStyle(LaunchEnv.Get("M3AT_BODYSTYLE"));
            string playerStyle = SettingsMod.Settings.bodyStyle;
            // ("chibi": the chibi's own body for the run, whatever the player chose, 2026-12-13)
            if (runStyle == "chibi" || runStyle == "none")
            {
                SettingsMod.Settings.bodyStyle = "";
                report.AppendLine("Body style for the whole run: the chibi's own.").AppendLine();
            }
            else if (!string.IsNullOrEmpty(runStyle))
            {
                SettingsMod.Settings.bodyStyle = runStyle;
                report.AppendLine("Body style for the whole run: " + runStyle + ".").AppendLine();
                // The models load on the first figure drawn, and a pawn's style can't be told before (NewPawn picks
                // grown ones by it): one drawn and waited for first.
                Pawn warm = NewPawn(middle, null);
                Look(warm, 0f);
                for (int i = 0; i < 60 && WalkFigures.Skin == null; i++)
                {
                    yield return WaitReal(1f);
                }
                warm.Destroy();
            }
            yield return WaitReal(1f);
            foreach (string name in wanted)
            {
                IEnumerator scenario = ScenarioOf(name);
                if (scenario == null)
                {
                    report.AppendLine("## " + name).AppendLine().AppendLine("No such scenario.").AppendLine();
                    continue;
                }
                report.AppendLine("## " + name).AppendLine();
                Log.Message(Tag + "scenario " + name);
                current = name;
                CloseMessageBoxes();
                shotCount = 0;
                ClearPatch();
                StartRecording(name);
                IEnumerator inner = scenario;
                while (true)
                {
                    bool more;
                    try
                    {
                        more = inner.MoveNext();
                    }
                    catch (Exception e)
                    {
                        Log.Error(Tag + name + " failed: " + e);
                        report.AppendLine("- **FAILED to run:** " + e.Message);
                        break;
                    }
                    if (!more)
                    {
                        break;
                    }
                    yield return inner.Current;
                }
                StopRecording();
                Pause();
                CleanUp();
                report.AppendLine();
                File.WriteAllText(Path.Combine(outDir, "report.md"), report.ToString());
            }
            SettingsMod.Settings.bodyStyle = playerStyle;
            Finish();
            if (quit)
            {
                yield return WaitReal(1f);
                Root.Shutdown();
            }
        }

        // A loaded save run on, a tick a frame, a scene image every few ticks, from the freecam's eye saved with the game
        // (else the player's view as it comes back). Nothing is spawned or cleared.
        private static IEnumerator Shots()
        {
            int ticks = IntArg("m3atShotTicks", 300), every = Math.Max(1, IntArg("m3atShotEvery", 2));
            Pause();
            // The camera held where the freecam was when the game was saved, from the first frame: as it comes back on
            // load it can start looking at the ground. Freed at Finish.
            FreecamPlaces places = Current.Game.GetComponent<FreecamPlaces>();
            if (places != null && places.TryGet(map, out FreecamPlaces.Place saved))
            {
                float fov = Mathf.Clamp(SettingsMod.Settings.freecamFov, 30f, 110f);
                pose = IsoRim.Api.PushViewPose(PoseOwner, () => IsoRim.ViewPose.FromEye(saved.eye, saved.yaw, saved.pitch, fov),
                    new IsoRim.ViewPoseOptions { Priority = 1000 });
                report.AppendLine("- camera held at the saved freecam eye " + saved.eye + ", yaw " + saved.yaw + ", pitch " + saved.pitch + ", fov " + fov);
            }
            else
            {
                report.AppendLine("- no saved freecam eye for this map: the camera is the player's view as it comes back");
            }
            // Time for the freecam to come back, the 3D view to settle and hair to build.
            yield return WaitReal(8f);
            int n = 0, from = IntArg("m3atShotFrom", 0);
            for (int t = 0; t < from; t++)
            {
                Find.TickManager.DoSingleTick();
                yield return null;
            }
            for (int t = 0; t < ticks; t++)
            {
                Find.TickManager.DoSingleTick();
                foreach (Pawn p in map.mapPawns.AllPawnsSpawned)
                {
                    p.Drawer?.tweener?.ResetTweenedPosToRoot();
                }
                yield return null;
                if (t % every != 0)
                {
                    continue;
                }
                string file = Path.Combine(outDir, "shot_t" + (from + t).ToString("D4") + ".png");
                n++;
                imageDone = false;
                bool asked = IsoRim.Api.RequestSceneImage(tex =>
                {
                    if (tex != null)
                    {
                        File.WriteAllBytes(file, tex.EncodeToPNG());
                        UnityEngine.Object.Destroy(tex);
                    }
                    imageDone = true;
                }, new IsoRim.SceneImageOptions { IncludeOverlays = false });
                for (int i = 0; asked && i < 120 && !imageDone; i++)
                {
                    yield return null;
                }
            }
            report.AppendLine("## shots").AppendLine().AppendLine("- " + n + " pictures over " + ticks + " ticks, one every " + every);
        }

        // ---- perf: the frame time with the chibi, with IsoRim's own figures (as without this mod) and with no person figures
        // at all, on a loaded save run on at normal speed, the camera following its colonists. Each is measured in turn,
        // round after round, so whatever drifts over the run (pawns walking off, the time of day) falls on all three alike.
        // Nothing is spawned or changed in the save.

        // One thing measured: which figures (WalkFigures.PerfMode), how many colonists drawn as the chibi (-1 all; the rest are
        // left to IsoRim, whose figures cost next to nothing) and whether fewerPoses is on.
        private sealed class PerfCondition
        {
            public string name;
            public int mode, chibis = -1;
            public bool fewer, unstacked, screenOutline, selfOutline, fullSearch, partsOnly, weaponBoxes, anyNear;
            public int probeDirs = 8, probeRings = 2, rings = 10, most = 16;
            public int occlusion = -1;   // %: clothesOcclusion at that strength (0 off); -1 left as saved
            public List<float> frames = new List<float>();
            public double drawerMs;
            public long draws, rigFar;
            public double distanceSum;
            public long distanceCount;
            public long faces, faceChanges, layers;
        }

        // -m3atPerfCounts=0,5,10,20f: the chibi on that many colonists (f: with fewerPoses on; n: a draw per face layer; s: the
        // screen-space outline, else the silhouette; t: with its self-outlines; x: its edge pass's full search everywhere,
        // SkinnedFigure.EdgeFullSearch; i: its parts' codes but no edge pass, EdgePartsOnly; b: a weapon's own edge box even
        // inside its figure's, EdgeWeaponBoxes; a: any other part or none near starts the full search, as before,
        // EdgeNearerOnly off; @d.r.R: the quick look's points a ring, its rings and the full search's most
        // rings, EdgeProbeDirs, EdgeProbeRings, EdgeRings, 8.2.10 by default; %p: IsoRim's occlusion on clothes at p percent,
        // clothesOcclusionStrength, %0 off, after any @); else the chibi, IsoRim's figures and none.
        private static List<PerfCondition> PerfConditions()
        {
            List<PerfCondition> list = new List<PerfCondition>();
            string counts;
            if (LaunchEnv.TestArg("m3atPerfCounts", out counts) && !string.IsNullOrEmpty(counts))
            {
                foreach (string raw in counts.Split(','))
                {
                    string t = raw.Trim();
                    string shape = null;
                    int occlusion = -1;
                    if (t.Contains("%"))
                    {
                        int.TryParse(t.Substring(t.IndexOf('%') + 1), out occlusion);
                        t = t.Substring(0, t.IndexOf('%'));
                    }
                    if (t.Contains("@"))
                    {
                        shape = t.Substring(t.IndexOf('@') + 1);
                        t = t.Substring(0, t.IndexOf('@'));
                    }
                    bool fewer = t.Contains("f"), unstacked = t.Contains("n"), screen = t.Contains("s"), self = t.Contains("t"), full = t.Contains("x");
                    bool partsOnly = t.Contains("i"), weaponBoxes = t.Contains("b"), anyNear = t.Contains("a");
                    int[] dims = { 8, 2, 10, 16 };
                    if (shape != null)
                    {
                        string[] bits = shape.Split('.');
                        for (int b = 0; b < bits.Length && b < 4; b++)
                        {
                            int.TryParse(bits[b], out dims[b]);
                        }
                    }
                    int n;
                    if (int.TryParse(t.TrimEnd('f', 'n', 's', 't', 'x', 'i', 'b', 'a'), out n))
                    {
                        list.Add(new PerfCondition { name = n + " chibis" + (fewer ? ", fewer poses" : "") + (unstacked ? ", a draw per face layer" : "")
                            + (screen ? ", screen-space outline" + (self ? " with self-outlines" : "") + (full ? ", full search" : "") + (partsOnly ? ", parts only" : "")
                                + (weaponBoxes ? ", weapon boxes" : "") + (anyNear ? ", any part starts the search" : "") + (shape != null ? ", shape " + dims[0] + "." + dims[1] + "." + dims[2] + "." + dims[3] : "") : "")
                            + (occlusion >= 0 ? ", clothes occlusion " + occlusion + "%" : ""), occlusion = occlusion,
                            mode = 0, chibis = n, fewer = fewer, unstacked = unstacked, screenOutline = screen, selfOutline = self, fullSearch = full,
                            partsOnly = partsOnly, weaponBoxes = weaponBoxes, anyNear = anyNear, probeDirs = dims[0], probeRings = dims[1], rings = dims[2], most = dims[3] });
                    }
                }
                return list;
            }
            list.Add(new PerfCondition { name = "chibi (M3AT)", mode = 0 });
            list.Add(new PerfCondition { name = "IsoRim's figures", mode = 1 });
            list.Add(new PerfCondition { name = "no person figures", mode = 2 });
            return list;
        }

        // Puts a condition in place: the mode, the colonists drawn as the chibi (those nearest the group's middle) and the option.
        private static void SetPerf(PerfCondition c, List<Pawn> colonists, bool fewerWas)
        {
            WalkFigures.PerfMode = c.mode;
            SettingsMod.Settings.fewerPoses = c.fewer;
            SettingsMod.Settings.outlineMode = c.screenOutline ? OutlineMode.ScreenSpace : OutlineMode.Silhouette;
            SettingsMod.Settings.screenSelfOutlines = c.selfOutline;
            if (c.occlusion >= 0)
            {
                SettingsMod.Settings.clothesOcclusion = c.occlusion > 0;
                SettingsMod.Settings.clothesOcclusionStrength = Mathf.Max(0.1f, c.occlusion / 100f);
            }
            SkinnedFigure.EdgeFullSearch = c.fullSearch;
            SkinnedFigure.EdgePartsOnly = c.partsOnly;
            SkinnedFigure.EdgeWeaponBoxes = c.weaponBoxes;
            SkinnedFigure.EdgeNearerOnly = !c.anyNear;
            SkinnedFigure.EdgeProbeDirs = c.probeDirs;
            SkinnedFigure.EdgeProbeRings = c.probeRings;
            SkinnedFigure.EdgeRings = c.rings;
            SkinnedFigure.EdgeShapeForced = true;
            SkinnedFigure.EdgeMostPixels = c.most;
            FaceLayers.StackLayers = !c.unstacked;
            if (c.chibis < 0)
            {
                WalkFigures.PerfAllowed = null;
                return;
            }
            Vector3 mid = Centroid(colonists, out float spread);
            List<Pawn> near = colonists.FindAll(p => p.Spawned && p.Map == map);
            near.Sort((a, b) => (a.DrawPos - mid).sqrMagnitude.CompareTo((b.DrawPos - mid).sqrMagnitude));
            WalkFigures.PerfAllowed = new HashSet<int>();
            for (int i = 0; i < c.chibis && i < near.Count; i++)
            {
                WalkFigures.PerfAllowed.Add(near[i].thingIDNumber);
            }
        }

        private static IEnumerator Perf()
        {
            if (IntArg("m3atPerfSwitch", 0) > 0)
            {
                yield return PerfSwitch(IntArg("m3atPerfSwitch", 0));
                yield break;
            }
            int seconds = IntArg("m3atPerfSeconds", 20), rounds = IntArg("m3atPerfRounds", 3);
            CloseMessageBoxes();
            List<Pawn> colonists = new List<Pawn>(map.mapPawns.FreeColonistsSpawned);
            List<PerfCondition> conditions = PerfConditions();
            bool fewerWas = SettingsMod.Settings.fewerPoses;
            OutlineMode outlineWas = SettingsMod.Settings.outlineMode;
            bool selfWas = SettingsMod.Settings.screenSelfOutlines;
            bool occlusionWas = SettingsMod.Settings.clothesOcclusion;
            float strengthWas = SettingsMod.Settings.clothesOcclusionStrength;
            // Uncapped (no vsync, no frame cap) unless -m3atPerfCapped=1, so a cost under the monitor's frame time still shows.
            bool capped = IntArg("m3atPerfCapped", 0) > 0;
            if (!capped)
            {
                Waylith.EngineWindow.TargetFrameRateOverride = 0;
                Waylith.EngineWindow.SetVSyncMode(Waylith.Graphics.VSyncMode.Off);
            }
            // A loaded save starts flat; without the 3D view no chibi is drawn and every condition measures the same.
            IsoRim.Api.View3DActive = true;
            lookPitch = 40f;
            lookYaw = 0f;
            lookHeight = 0f;
            lookAt = Centroid(colonists, out float spread);
            lookDistance = Mathf.Clamp(spread * 2.4f, 10f, 40f);
            if (IntArg("m3atPerfDistance", 0) > 0)
            {
                lookDistance = IntArg("m3atPerfDistance", 0);
            }
            // -m3atPerfFocus=k: the camera kept on one colonist, followed closely, rather than drifting after the whole group,
            // which close up left the screen empty: the one with the most others within FocusReach (k or more if any has),
            // so the others near it are in view too. (Their average wandered off between colonists working apart.)
            List<Pawn> followed = colonists;
            int focus = IntArg("m3atPerfFocus", 0);
            if (focus > 0 && colonists.Count > 0)
            {
                const float FocusReach = 4f;
                Pawn anchor = null;
                int most = -1;
                foreach (Pawn c in colonists)
                {
                    if (!c.Spawned || c.Map != map)
                    {
                        continue;
                    }
                    int near = colonists.Count(o => o != c && o.Spawned && o.Map == map && (o.DrawPos - c.DrawPos).MagnitudeHorizontal() < FocusReach);
                    if (near > most)
                    {
                        most = near;
                        anchor = c;
                    }
                }
                if (anchor != null)
                {
                    followed = new List<Pawn> { anchor };
                    report.AppendLine("- " + (most + 1) + " colonists within " + FocusReach + " cells of the one followed at the start (" + focus + " asked)");
                    lookAt = Centroid(followed, out float unused);
                    lookHeight = 0.6f;
                    followClosely = true;
                }
            }
            pose = IsoRim.Api.PushViewPose(PoseOwner, Pose, new IsoRim.ViewPoseOptions { Priority = 1000 });
            Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
            report.AppendLine("## perf").AppendLine();
            report.AppendLine("- " + colonists.Count + " colonists followed by the camera (" + map.mapPawns.AllPawnsSpawned.Count + " pawns on the map), "
                + lookDistance.ToString("F0") + " cells off, pitched " + lookPitch + "°; " + (IntArg("m3atPerfPaused", 0) > 0 ? "paused after the warm-up, the same frame for every condition" : "normal speed") + "; " + rounds + " rounds of " + seconds + " s per condition, after 3 s to settle each");
            // Warmed up first in each: hair built, IsoRim's figure looks made.
            for (int c = 0; c < conditions.Count; c++)
            {
                CloseMessageBoxes();
                SetPerf(conditions[c], colonists, fewerWas);
                yield return FollowFor(followed, c == 0 ? 15f : 5f, null);
            }
            if (followed != colonists)
            {
                // What the camera sees, to check the followed colonists are on screen.
                bool oneWas = oneView;
                oneView = true;
                yield return Shot("perf_view");
                oneView = oneWas;
            }
            // -m3atPerfPaused=1: the game paused from here, so every condition draws the very same scene (colonists walking about
            // left one condition with twice the pawns on screen of another); the figures are still drawn every frame.
            if (IntArg("m3atPerfPaused", 0) > 0)
            {
                Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
                perfPaused = true;
            }
            // (Asked once the chibi has been drawn: GPU skinning also wants our materials, made at the first draw.)
            if (followed != colonists)
            {
                report.AppendLine("- the camera on " + string.Join(", ", followed.Select(p => p.LabelShort)) + " (" + followed.Count + " colonists), followed closely");
            }
            report.AppendLine("- screen " + Screen.width + "x" + Screen.height + ", GPU skinning " + SkinnedFigure.GpuSkinning
                + ", frame cap " + (capped ? "the game's" : "off (vsync off)"));
            for (int r = 0; r < rounds; r++)
            {
                foreach (PerfCondition c in conditions)
                {
                    CloseMessageBoxes();
                    SetPerf(c, colonists, fewerWas);
                    yield return FollowFor(followed, 3f, null);
                    WalkFigures.PerfTicks = 0;
                    WalkFigures.PerfDraws = 0;
                    WalkFigures.PerfRigFar = 0;
                    WalkFigures.PerfDistanceSum = 0;
                    WalkFigures.PerfDistanceCount = 0;
                    long faces = FaceLayers.PerfFaces, changes = FaceLayers.PerfFaceChanges, layers = FaceLayers.PerfLayers;
                    int before = c.frames.Count;
                    yield return FollowFor(followed, seconds, c.frames);
                    if (!perfPaused && Find.TickManager.Paused)
                    {
                        // Left paused (a window forcing it): its figures may have stood still, so this measure is no use.
                        Note("perf: the game was paused at the end of measuring " + c.name + " (round " + (r + 1) + "); its figures may have stood still");
                    }
                    c.drawerMs += WalkFigures.PerfTicks * 1000.0 / Stopwatch.Frequency;
                    c.draws += WalkFigures.PerfDraws;
                    c.rigFar += WalkFigures.PerfRigFar;
                    c.distanceSum += WalkFigures.PerfDistanceSum;
                    c.distanceCount += WalkFigures.PerfDistanceCount;
                    c.faces += FaceLayers.PerfFaces - faces;
                    c.faceChanges += FaceLayers.PerfFaceChanges - changes;
                    c.layers += FaceLayers.PerfLayers - layers;
                    Log.Message(Tag + "perf round " + (r + 1) + " " + c.name + ": " + Summary(c.frames.GetRange(before, c.frames.Count - before)));
                }
            }
            WalkFigures.PerfMode = 0;
            WalkFigures.PerfAllowed = null;
            FaceLayers.StackLayers = true;
            SettingsMod.Settings.fewerPoses = fewerWas;
            SettingsMod.Settings.outlineMode = outlineWas;
            SettingsMod.Settings.screenSelfOutlines = selfWas;
            SettingsMod.Settings.clothesOcclusion = occlusionWas;
            SettingsMod.Settings.clothesOcclusionStrength = strengthWas;
            SkinnedFigure.EdgeFullSearch = false;
            SkinnedFigure.EdgePartsOnly = false;
            SkinnedFigure.EdgeWeaponBoxes = false;
            SkinnedFigure.EdgeNearerOnly = true;
            SkinnedFigure.EdgeProbeDirs = 8;
            SkinnedFigure.EdgeProbeRings = 2;
            SkinnedFigure.EdgeRings = 10;
            SkinnedFigure.EdgeMostPixels = 16f;
            SkinnedFigure.EdgeShapeForced = false;
            if (!capped)
            {
                Waylith.EngineWindow.TargetFrameRateOverride = null;
                Waylith.EngineWindow.SetVSyncMode(Waylith.Graphics.VSyncMode.VSync);
            }
            Pause();
            report.AppendLine().AppendLine("| condition | frames | mean ms | median ms | p95 ms | p99 ms | FPS (mean) | in our drawer, ms per frame | chibis drawn per frame |");
            report.AppendLine("|---|---|---|---|---|---|---|---|---|");
            foreach (PerfCondition c in conditions)
            {
                List<float> f = c.frames;
                f.Sort();
                float mean = Mean(f);
                int n = Math.Max(1, f.Count);
                report.AppendLine("| " + c.name + " | " + f.Count + " | " + mean.ToString("F2") + " | " + Pct(f, 0.5f).ToString("F2") + " | " + Pct(f, 0.95f).ToString("F2")
                    + " | " + Pct(f, 0.99f).ToString("F2") + " | " + (mean > 0f ? 1000f / mean : 0f).ToString("F1")
                    + " | " + (c.drawerMs / n).ToString("F2") + " | " + ((double)c.draws / n).ToString("F1") + " |");
            }
            report.AppendLine();
            foreach (PerfCondition c in conditions)
            {
                if (c.distanceCount > 0)
                {
                    report.AppendLine("- " + c.name + ": chibis on average " + (c.distanceSum / c.distanceCount).ToString("0.0") + " cells from the camera");
                }
                if (c.rigFar > 0)
                {
                    // (the body's rig of helper bones, skipped for figures far from the camera: Settings.rigDistance)
                    report.AppendLine("- " + c.name + ": the rig's helper bones skipped, too far from the camera, in " + ((float)c.rigFar / Math.Max(1, c.draws)).ToStringPercent() + " of chibi draws");
                }
            }
            if (conditions.Count == 3 && conditions[1].mode == 1)
            {
                float a = Mean(conditions[0].frames), b = Mean(conditions[1].frames), z = Mean(conditions[2].frames);
                float ma = Pct(conditions[0].frames, 0.5f), mb = Pct(conditions[1].frames, 0.5f), mz = Pct(conditions[2].frames, 0.5f);
                report.AppendLine("- the chibi over IsoRim's figures: " + Delta(a, b, ma, mb));
                report.AppendLine("- the chibi over no figures: " + Delta(a, z, ma, mz));
                report.AppendLine("- IsoRim's figures over no figures: " + Delta(b, z, mb, mz));
            }
            else
            {
                PerfFit(conditions, false);
                PerfFit(conditions, true);
            }
            foreach (PerfCondition c in conditions)
            {
                if (c.faces > 0)
                {
                    report.AppendLine("- " + c.name + ": faces drawn " + c.faces + ", " + (100.0 * c.faceChanges / c.faces).ToString("F1") + "% of them changed from the same pawn's last ("
                        + ((double)c.layers / c.faces).ToString("F1") + " layers a face)");
                }
            }
            report.AppendLine("- (the mod's other work runs throughout: its tick patches, map components and freecam, which are small)");
        }

        // --switch n: how long a switch between the chibi and IsoRim's figures takes to settle, for the benchmark's turns
        // (Benchmark.cs). The two are swapped every n frames for seconds x rounds of real time, and each frame's time is
        // averaged by how many frames after a switch it came, each way apart; the report gives each offset's mean against
        // the steady mean (the second half of the turns), so the frames to leave out after a switch can be read off.
        private static IEnumerator PerfSwitch(int every)
        {
            int seconds = IntArg("m3atPerfSeconds", 20), rounds = IntArg("m3atPerfRounds", 3);
            List<Pawn> colonists = new List<Pawn>(map.mapPawns.FreeColonistsSpawned);
            lookPitch = 40f;
            lookYaw = 0f;
            lookHeight = 0f;
            lookAt = Centroid(colonists, out float spread);
            lookDistance = Mathf.Clamp(spread * 2.4f, 10f, 40f);
            pose = IsoRim.Api.PushViewPose(PoseOwner, Pose, new IsoRim.ViewPoseOptions { Priority = 1000 });
            Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
            WalkFigures.PerfMode = 0;
            WalkFigures.PerfAllowed = null;
            yield return FollowFor(colonists, 15f, null);
            WalkFigures.PerfMode = 1;
            yield return FollowFor(colonists, 5f, null);
            double[][] sum = { new double[every], new double[every] };   // [0] after switching to the chibi, [1] to IsoRim's
            double[][] sq = { new double[every], new double[every] };
            int[][] count = { new int[every], new int[every] };
            int frame = 0, turns = 0;
            float until = Time.realtimeSinceStartup + seconds * rounds;
            WalkFigures.PerfMode = 0;
            while (Time.realtimeSinceStartup < until)
            {
                int way = WalkFigures.PerfMode == 0 ? 0 : 1, at = frame % every;
                if (frame >= every)   // the first turn follows the warm-up's long run of IsoRim's, so is left out
                {
                    float ms = Time.unscaledDeltaTime * 1000f;
                    sum[way][at] += ms;
                    sq[way][at] += ms * ms;
                    count[way][at]++;
                }
                Vector3 to = Centroid(colonists, out spread);
                lookAt = Vector3.Lerp(lookAt, to, 0.02f);
                yield return null;
                frame++;
                if (frame % every == 0)
                {
                    WalkFigures.PerfMode = 1 - WalkFigures.PerfMode;
                    turns++;
                }
            }
            WalkFigures.PerfMode = 0;
            Pause();
            report.AppendLine("## perf --switch " + every).AppendLine();
            report.AppendLine("- " + colonists.Count + " colonists followed, " + turns + " turns of " + every + " frames, normal speed; screen " + Screen.width + "x" + Screen.height
                + ", GPU skinning " + SkinnedFigure.GpuSkinning);
            report.AppendLine("- frame time (ms) by frames since the switch, against the steady mean of the turns' second halves; frame 0 is the first measured after the switch").AppendLine();
            for (int way = 0; way < 2; way++)
            {
                double steadySum = 0;
                int steadyN = 0;
                for (int i = every / 2; i < every; i++)
                {
                    steadySum += sum[way][i];
                    steadyN += count[way][i];
                }
                double steady = steadySum / Math.Max(1, steadyN);
                report.AppendLine("### to " + (way == 0 ? "the chibi" : "IsoRim's figures") + ": steady " + steady.ToString("F2") + " ms").AppendLine();
                report.AppendLine("| frame | mean ms | +/- | over steady |");
                report.AppendLine("|---|---|---|---|");
                for (int i = 0; i < every; i++)
                {
                    int n = Math.Max(1, count[way][i]);
                    double m = sum[way][i] / n, v = Math.Max(0, sq[way][i] / n - m * m);
                    report.AppendLine("| " + i + " | " + m.ToString("F2") + " | " + Math.Sqrt(v / n).ToString("F2") + " | " + (m - steady).ToString("+0.00;-0.00") + " |");
                }
                report.AppendLine();
            }
        }

        // A straight line through mean frame time against chibis drawn per frame, for the conditions with fewerPoses so: the
        // cost of a chibi on screen (its slope), its CPU share in our drawer, and the frame without any.
        private static void PerfFit(List<PerfCondition> conditions, bool fewer)
        {
            List<PerfCondition> cs = conditions.FindAll(c => c.fewer == fewer || (fewer && c.chibis == 0));
            if (cs.Count < 2 || !cs.Exists(c => c.fewer == fewer && c.chibis > 0))
            {
                return;
            }
            double sx = 0, sy = 0, sxx = 0, sxy = 0, sd = 0, sdx = 0;
            foreach (PerfCondition c in cs)
            {
                double x = (double)c.draws / Math.Max(1, c.frames.Count), y = Mean(c.frames), d = c.drawerMs / Math.Max(1, c.frames.Count);
                sx += x; sy += y; sxx += x * x; sxy += x * y; sd += d; sdx += d * x;
            }
            int k = cs.Count;
            double slope = (k * sxy - sx * sy) / Math.Max(1e-9, k * sxx - sx * sx), intercept = (sy - slope * sx) / k;
            double cpu = sdx / Math.Max(1e-9, sxx);   // our drawer's time is none at none drawn: a line through 0
            report.AppendLine("- fewer poses " + (fewer ? "on" : "off") + ": **" + slope.ToString("F3") + " ms a frame per chibi on screen** (frame "
                + intercept.ToString("F2") + " ms with none), of which about " + cpu.ToString("F3") + " ms is the CPU in our drawer, the rest the graphics side");
        }

        // Runs for seconds of real time with the camera on the colonists' middle, each frame's time (ms) into frames if given.
        private static bool followClosely, perfPaused;

        private static IEnumerator FollowFor(List<Pawn> colonists, float seconds, List<float> frames)
        {
            float until = Time.realtimeSinceStartup + seconds;
            while (Time.realtimeSinceStartup < until)
            {
                Vector3 to = Centroid(colonists, out float spread);
                lookAt = Vector3.Lerp(lookAt, to, followClosely ? 0.2f : 0.02f);   // drifting after them slowly, not jumping with each step (closely when focused)
                if (perfPaused && Find.TickManager.CurTimeSpeed != TimeSpeed.Paused)
                {
                    Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;   // kept paused (something in the save unpaused it part way)
                }
                if (frames != null)
                {
                    frames.Add(Time.unscaledDeltaTime * 1000f);
                }
                yield return null;
            }
        }

        private static Vector3 Centroid(List<Pawn> pawns, out float spread)
        {
            Vector3 sum = Vector3.zero;
            int n = 0;
            foreach (Pawn p in pawns)
            {
                if (p.Spawned && p.Map == map)
                {
                    sum += p.DrawPos;
                    n++;
                }
            }
            Vector3 mid = n > 0 ? sum / n : middle.ToVector3Shifted();
            spread = 0f;
            foreach (Pawn p in pawns)
            {
                if (p.Spawned && p.Map == map)
                {
                    spread = Mathf.Max(spread, (p.DrawPos - mid).MagnitudeHorizontal());
                }
            }
            return new Vector3(mid.x, 0f, mid.z);
        }

        private static float Mean(List<float> f)
        {
            double sum = 0;
            foreach (float v in f)
            {
                sum += v;
            }
            return f.Count > 0 ? (float)(sum / f.Count) : 0f;
        }

        // A percentile of a sorted list.
        private static float Pct(List<float> sorted, float at)
        {
            return sorted.Count == 0 ? 0f : sorted[Mathf.Clamp(Mathf.RoundToInt(at * (sorted.Count - 1)), 0, sorted.Count - 1)];
        }

        private static string Summary(List<float> f)
        {
            List<float> s = new List<float>(f);
            s.Sort();
            float mean = Mean(s);
            return s.Count + " frames, mean " + mean.ToString("F2") + " ms (" + (mean > 0f ? 1000f / mean : 0f).ToString("F1") + " FPS), median " + Pct(s, 0.5f).ToString("F2") + " ms";
        }

        private static string Delta(float meanA, float meanB, float medA, float medB)
        {
            float fpsA = meanA > 0f ? 1000f / meanA : 0f, fpsB = meanB > 0f ? 1000f / meanB : 0f;
            return (meanA - meanB).ToString("+0.00;-0.00") + " ms a frame on the mean (" + (medA - medB).ToString("+0.00;-0.00") + " on the median), "
                + fpsB.ToString("F1") + " → " + fpsA.ToString("F1") + " FPS";
        }

        private static int IntArg(string name, int fallback)
        {
            string v;
            return LaunchEnv.TestArg(name, out v) && int.TryParse(v, out int i) ? i : fallback;
        }

        private static void Finish()
        {
            StopRecording();
            if (probe != null)
            {
                probe.Close();
                probe = null;
            }
            if (pose != null)
            {
                pose.Dispose();
                pose = null;
            }
            File.WriteAllText(Path.Combine(outDir, "report.md"), report.ToString());
            Log.Message(Tag + "done: " + Path.Combine(outDir, "report.md"));
        }

        private static IEnumerator ScenarioOf(string name)
        {
            if (name.StartsWith("faceshapes_", StringComparison.Ordinal))
            {
                return FaceShapesTest(name.Substring("faceshapes_".Length).Split('+'));
            }
            if (name.StartsWith("faceanim_", StringComparison.Ordinal))
            {
                return FaceAnimTest(name.Substring("faceanim_".Length));
            }
            switch (name)
            {
                case "hitflash": return HitFlashTest();
                case "burns": return BurnsTest();
                case "woundsize": return WoundSizeTest();
                case "woundsteps": return WoundStepsTest();
                case "clothwounds": return ClothWoundsTest();
                case "explode": return ExplodeTest();
                case "ragdolls": return RagdollsTest(null);
                case "lively": return LivelyTest(null);
                case "lively_wave": return LivelyTest("wave");
                case "lively_sad": return LivelyTest("sad");
                case "lively_burning": return LivelyTest("burning");
                case "lively_catatonic": return LivelyTest("catatonic");
                case "lively_flick": return LivelyTest("flick");
                case "lively_refuel": return LivelyTest("refuel");
                case "beatfire": return BeatFireTest();
                case "hack": return HackTest();
                case "horseshoes": return TossTest();
                case "hunker": return HunkerTest();
                case "cover_old": return CoverTest(false);
                case "cover_kneel": return CoverTest(true);
                case "cuddle": return CuddleTest();
                case "read": return ReadTest();
                case "carryitems": return CarryItemsTest();
                case "hygiene": return HygieneTest(null);
                case "hygiene_toilet": return HygieneTest("toilet");
                case "hygiene_latrine": return HygieneTest("latrine");
                case "hygiene_bath": return HygieneTest("bath");
                case "hygiene_hottub": return HygieneTest("hottub");
                case "hygiene_pool": return HygieneTest("pool");
                case "hygiene_vault": return VaultTest();
                case "pray": return PrayTest();
                case "eat": return EatTest();
                case "drugs": return DrugsTest();
                case "visit": return VisitTest();
                case "talk": return TalkTest();
                case "talkvariants": return TalkVariantsTest();
                case "clips": return ClipsTest();
                case "chat": return ChatTest();
                case "music": return MusicTest();
                case "rolljoint": return RollJointTest();
                case "drunk": return DrunkTest();
                case "handholster": return HandHolsterTest();
                case "drawholster": return DrawHolsterTest(false);
                case "drawpacks": return DrawHolsterTest(true);
                case "weaponpawnheight": return WeaponPawnHeightTest();
                case "weaponlineup": return WeaponLineupTest();
                case "socialfight": return SocialFightTest();
                case "meleetiming": return MeleeTimingTest();
                case "dress": return DressTest();
                case "shields": return ShieldTest();
                case "helmetstow": return HelmetStowTest();
                case "helmetback": return HelmetBackTest();
                case "helmetpacks": return HelmetPacksTest();
                case "packhats": return PackHatsTest();
                case "cook": return CookTest();
                case "teach": return TeachTest();
                case "floordraw": return FloordrawTest();
                case "mine": return MineTest();
                case "tools": return ToolsTest();
                case "tail": return TailTest();
                case "romance": return RomanceTest(null);
                case "readroom": return ReadRoomTest();
                case "showcase": return ShowcaseTest(null);
                case "preview": return PreviewTest();
                case "gifs": return GifsTest(null);
                case "gifs_camp": return GifsTest("camp");
                case "gifs_walk": return GifsTest("walk");
                case "gifs_melee": return GifsTest("melee");
                case "gifs_mine": return GifsTest("mine");
                case "gifs_base": return GifsTest("base");
                case "gifs_duel": return GifsTest("duel");
                case "gifs_firefight": return GifsTest("firefight");
                case "bedcompare": return BedCompareTest();
                case "sharedbed": return SharedBedTest();
                case "sleepwear": return SleepWearTest();
                case "sleepside": return SleepSideTest();
                case "bedin": return BedInTest();
                case "lovin": return LovinTest();
                case "wedding": return WeddingTest();
                case "lovinbare": return LovinTest(true);
                case "kidbed": return KidBedTest();
                case "fpeye": return FirstPersonEyeTest();
                case "gibbet": return GibbetTest();
                case "corpses": return CorpsesTest();
                case "tietree": return TieTreeTest();
                case "skeletons": return SkeletonTest();
                case "ghoul": return GhoulTest();
                case "vat": return VatTest();
                case "tend": return TendTest(null);
                case "bows": return BowTest(null);
                case "weaponkinds": return WeaponKindsTest();
                case "retextured": return RetexturedTest();
                case "slabsizes": return SlabSizesTest();
                case "standins": return StandInsTest();
                case "tendbed": return TendBedTest();
                case "feed": return FeedTest(null);
                case "slicecap": return SlicecapTest();
                case "hats": return HatsTest();
                case "hatshrink": return HatsShrunkTest();
                case "masks": return MasksTest();
                case "tailorgear": return TailorGearTest();
                case "wrapaim": return WrapAimTest();
                case "devlogcast": return DevlogCastTest();
                case "devlogwear": return DevlogWearTest();
                case "griptool": return GripToolTest();
                case "shieldbelt": return ShieldBeltTest();
                case "keptheight": return KeptHeightTest();
                case "bodystyle": return BodyStyleTest();
                case "rimbodyshape": return RimbodyShapeTest();
                case "gym": return GymTest();
                case "gymvideos": return GymVideosTest();
                case "headshrinkhigh": return HeadShrinkHighTest();
                case "headratio": return HeadRatioTest();
                case "stylekids": return StyleKidsTest();
                case "beautyfaces": return BeautyFacesTest();
                case "carrypawn": return CarryPawnTest();
                case "heightconvert": return HeightConvertTest();
                case "childheads": return ChildHeadsTest();
                case "garmenttex": return GarmentTexTest();
                case "soles": return SolesTest();
                case "outlines": return OutlinesTest();
                case "prosthetics": return ProstheticsTest();
                case "aging": return AgingTest();
                case "agingstrip": return AgingStripTest("Decent", -15f, 6f);
                case "eyetypes": return EyeTypesTest();
                case "furskin": return FurskinTest();
                case "catears": return CatEarsTest("Ears_Cat");
                case "modgenes": return ModGenesTest();
                case "halos": return HalosTest();
                case "facefur": return FaceFurTest();
                case "fatseam": return FatSeamTest();
                case "tuckunder": return TuckUnderTest();
                case "cuffseam": return CuffSeamTest();
                case "hempins": return HemPinsTest();
                case "footwear": return FootwearTest();
                case "clothingpack": return ClothingPackTest();
                case "clothingpreview": return ClothingPreviewTest();
                case "clothingcutout": return ClothingPreviewTest(true);
                case "packwear": return PackWearTest();
                case "openfront": return OpenFrontTest();
                case "dmsvest": return DmsVestTest();
                case "sleeve": return SleeveTest();
                case "facets": return FacetsTest();
                case "facetgrid": return FacetGridTest();
                case "tintmask": return TintMaskTest();
                case "armourgrid": return ArmourGridTest();
                case "visorglass": return VisorGlassTest();
                case "hairglass": return HairGlassTest();
                case "seamlines": return SeamLinesTest();
                case "stylemouth": return StyleMouthTest();
                case "underwear": return UnderwearTest();
                case "raceclothes": return RaceClothesTest();
                case "clothesdevlog": return ClothesDevlogTest(DevlogOutfits, "clothesdevlog");
                case "packclothes": return ClothesDevlogTest(PackOutfits, "packclothes");
                case "milira3d": return Milira3DTest();
                case "addoncost": return AddOnCostTest(false);
                case "contentsources": return ContentSourcesTest();
                case "contentui": return ContentUiTest();
                case "contentnotice": return ContentNoticeTest();
                case "racesui": return RacesUiTest();
                case "itemsui": return ItemsUiTest();
                case "contenttabs": return ContentTabsTest();
                case "partsoff": return PartsOffTest();
                case "addoncost_moving": return AddOnCostTest(true);
                case "plainclothes": return PlainClothesTest();
                case "spriteclothes": return SpriteClothesTest();
                case "hemlengths": return HemLengthsTest();
                case "grimworld": return GrimWorldTest();
                case "armoured": return ArmouredTest();
                case "ownframe": return OwnFrameTest();
                case "builds": return BuildsTest(null, null);
                case "hulkarms": return HulkArmsTest();
                case "armourgrip": return ArmourGripTest();
                case "anchors": return AnchorsTest();
                case "gripsheet": return GripSheetTest();
                case "faceab": return FaceAbTest();
                case "beard": return BeardTest();
                case "stubble": return StubbleTest();
                case "paintedbeard": return PaintedBeardTest();
                case "beardcolours": return BeardColoursTest();
                case "fringe": return FringeTest();
                case "beardhair": return FringeTest("beardhair", new[] { "wolf2", "wolf", "loss2", "allback2", "allback3", "Smith" },
                    "Look: no beard, moustache or goatee on the face from the hair (wolf2, loss2, allback2, allback3, Smith draw one into the hair's sprites, HairBuilder.Beardless), the side locks ending in points; wolf, which has none, as before.");
                case "flarehair": return FringeTest("flarehair", FlareStyles,
                    "Look: tails and tufts past the head's sides (Ponytails, Pigtails, twinB, side_ponyA) as separate locks, not one slab across the back; no thin flat fins standing off the others (AFUf081's spike, AFUf009, Locks, AFUf023, twinC); long hair and buns as before (HairBuilder.Flared).", true);
                case "facetune": return FaceTuneTest();
                case "facepins": return FacePinsTest();
                case "racefaces": return RaceFacesTest(FaceRaces, FacesPerRace, true);
                case "humanfaces": return RaceFacesTest(new[] { "Human" }, 8, false);
                case "builthats": return BuiltHatsTest();
                case "hairshadow": return HairShadowTest();
                case "hairpack": return HairPackTest();
                case "skinshade": return SkinShadeTest();
                case "racecovers": return RaceFacesTest(new[] { "Human", "Wolfein_Race", "Ratkin" }, 2, false, true);
                case "racecovers_Wolfein": return RaceFacesTest(new[] { "Wolfein_Race" }, 2, false, true);
                case "facedev": return FaceDevTest();
                case "faceanim": return FaceAnimTest(null);
                case "faceshapes": return FaceShapesTest(null);
            }
            if (name.StartsWith("builds_"))
            {
                return BuildsTest(name.Substring("builds_".Length).Split('+'), null);   // (builds_bare+clothes: those outfits only)
            }
            if (name.StartsWith("racebuilds_"))
            {
                return BuildsTest(null, name.Substring("racebuilds_".Length));   // (racebuilds_Alien_Miho)
            }
            if (name.StartsWith("feed_"))
            {
                return FeedTest(name.Substring("feed_".Length));
            }
            if (name.StartsWith("ragdolls_"))
            {
                return RagdollsTest(name.Substring("ragdolls_".Length));
            }
            if (name.StartsWith("tend_"))
            {
                return TendTest(name.Substring("tend_".Length));
            }
            // agingstrip_<hair defName>: the devlog strip with that hairstyle, the face seen three quarters and from a little above.
            if (name.StartsWith("agingstrip_"))
            {
                return AgingStripTest(name.Substring("agingstrip_".Length), -32f, 14f);
            }
            // showcase[_<scene>]: staged scenes for the Workshop gallery (AutoTestShowcase.cs).
            if (name.StartsWith("showcase_"))
            {
                return ShowcaseTest(name.Substring("showcase_".Length));
            }
            // cutposes[_<scene>], cutanims[_<take>]: pawns photographed with and without themselves for cut-outs
            // (AutoTestCutouts.cs, dev_notes/previews.md).
            if (name == "cutposes" || name.StartsWith("cutposes_"))
            {
                return CutPosesTest(name.Length > "cutposes_".Length ? name.Substring("cutposes_".Length) : null);
            }
            if (name == "stylefilm" || name.StartsWith("stylefilm_"))
            {
                return StyleFilmTest(name.Length > "stylefilm_".Length ? name.Substring("stylefilm_".Length) : null);
            }
            if (name == "cutanims" || name.StartsWith("cutanims_"))
            {
                return CutAnimsTest(name.Length > "cutanims_".Length ? name.Substring("cutanims_".Length) : null);
            }
            if (name.StartsWith("weapons_"))
            {
                return BowRun(WeaponsNamed(name.Substring("weapons_".Length).Split('+')), false);
            }
            // slabweapons_<names>: the same with IsoRim's weapon models off, every weapon its sprite's slab, at the
            // slabScale option (M3AT_SLAB_SCALE sets it for the run), to compare with the models' pictures.
            if (name.StartsWith("slabweapons_"))
            {
                return WithSlabScale(WithoutWeaponModels(BowRun(WeaponsNamed(name.Substring("slabweapons_".Length).Split('+')), false)));
            }
            // bigweapons_<names>: the same with every weapon type's size in the options BigWeapons times the export's, so the
            // other hand's note (SupportShift) can be checked to keep to the same place on the art as at the export's size.
            if (name.StartsWith("bigweapons_"))
            {
                return WithTypeSizes(BigWeapons, BowRun(WeaponsNamed(name.Substring("bigweapons_".Length).Split('+')), false));
            }
            if (name.StartsWith("bows_"))
            {
                return BowTest(name.Substring("bows_".Length));
            }
            if (name.StartsWith("catears_"))
            {
                return CatEarsTest(name.Substring("catears_".Length));
            }
            if (name.StartsWith("race_"))
            {
                return RaceTest(name.Substring("race_".Length));
            }
            if (name == "racecoat")
            {
                return RaceCoatTest();
            }
            if (name == "maruparts")
            {
                return MaruPartsTest();
            }
            if (name == "maruhug")
            {
                return MaruHugTest();
            }
            if (name == "namedhair")
            {
                return NamedHairTest();
            }
            if (name.StartsWith("romance_"))
            {
                return RomanceTest(name.Substring("romance_".Length).Split('+'));
            }
            return null;
        }

        // ---- the scenarios ----

        // Asleep under IsoRim's blanket (the bedBlankets option, turned on for the test): two in a double bed, each in its
        // own half (its own lump, IsoRim's width kept to that half), and one alone in a single bed beside it to compare.
        // Each sleeper's figure tucked in (only the head drawn, BedTuck.cs) and IsoRim drawing its blanket (DrawTuckedIn).
        private static IEnumerator SharedBedTest()
        {
            bool was = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = true;
            try
            {
                Building_Bed MakeBed(string def, IntVec3 at)
                {
                    Thing made = ThingMaker.MakeThing(ThingDef.Named(def), ThingDefOf.WoodLog);
                    made.SetFaction(Faction.OfPlayer);
                    return (Building_Bed)Spawn(made, at, Rot4.North);
                }
                Building_Bed shared = MakeBed("DoubleBed", middle);
                Building_Bed single = MakeBed("Bed", middle + new IntVec3(3, 0, 0));
                Pawn a = NewPawn(middle + new IntVec3(-2, 0, -2), null);
                Pawn b = NewPawn(middle + new IntVec3(-1, 0, -2), null);
                Pawn c = NewPawn(middle + new IntVec3(4, 0, -2), null);
                // Three builds, so each lump's size can be seen to follow its sleeper's body (WalkFigures.BlanketScaleOf).
                BodyTypeDef[] builds = { BodyTypeDefOf.Hulk, BodyTypeDefOf.Thin, BodyTypeDefOf.Fat };
                Pawn[] built = { a, b, c };
                for (int k = 0; k < 3; k++)
                {
                    if (built[k].story != null && built[k].DevelopmentalStage.Adult())
                    {
                        built[k].story.bodyType = builds[k];
                        built[k].Drawer.renderer.SetAllGraphicsDirty();
                    }
                }
                a.relations.AddDirectRelation(PawnRelationDefOf.Spouse, b);   // (else the game won't have them share it, by their ideo)
                CompAssignableToPawn assign = shared.TryGetComp<CompAssignableToPawn>();
                assign.TryAssignPawn(a);
                assign.TryAssignPawn(b);
                single.TryGetComp<CompAssignableToPawn>().TryAssignPawn(c);
                Pawn[] sleepers = { a, b, c };
                Building_Bed[] beds = { shared, shared, single };
                void Tuck()
                {
                    for (int k = 0; k < sleepers.Length; k++)
                    {
                        Pawn p = sleepers[k];
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = 0.05f;   // (tired, so it sleeps and stays)
                        }
                        if (!p.InBed() || p.CurrentBed() != beds[k])
                        {
                            p.jobs.Notify_TuckedIntoBed(beds[k]);
                        }
                    }
                }
                Tuck();
                lookAt = shared.TrueCenter() + new Vector3(1.5f, 0f, 0f);
                lookYaw = 0f;
                yield return WaitReal(3f);
                int[] tuckedFrames = new int[3];
                int[] blanketFrames = new int[3];
                float[] starts = { float.NaN, float.NaN, float.NaN };
                for (int i = 0; i < 24; i++)
                {
                    Tuck();
                    yield return Ticks(10, "sharedbed", a);
                    lookAt = shared.TrueCenter() + new Vector3(1.5f, 0f, 0f);
                    for (int k = 0; k < 3; k++)
                    {
                        if (Field<int>(sleepers[k], "blanketFrame") >= Time.frameCount - 2)
                        {
                            blanketFrames[k]++;
                        }
                        starts[k] = Field<float>(sleepers[k], "blanketAlong");
                    }
                    if (i % 8 == 7)
                    {
                        yield return Shot("beds_t" + (i + 1) * 10);
                    }
                }
                string[] names = { "shared left", "shared right", "single" };
                for (int k = 0; k < 3; k++)
                {
                    Pawn p = sleepers[k];
                    Check(names[k] + ": in its bed, asleep", p.InBed() && p.CurrentBed() == beds[k] && !p.Awake(),
                        "at " + p.Position + ", bed " + (p.CurrentBed() != null ? p.CurrentBed().def.defName : "none") + ", awake " + p.Awake()
                        + ", posture " + p.GetPosture() + ", job " + (p.CurJobDef != null ? p.CurJobDef.defName : "none"));
                    Check(names[k] + ": blanket drawn", blanketFrames[k] >= 20, blanketFrames[k] + " of 24 looks, start " + starts[k].ToString("F2") + " cells from the head");
                }
                for (int k = 0; k < 3; k++)
                {
                    Pawn p = sleepers[k];
                    float scale = Field<float>(p, "blanketScale");
                    Check(names[k] + " (" + (p.story != null && p.story.bodyType != null ? p.story.bodyType.defName : "?") + "): blanket sized to the body",
                        !float.IsNaN(scale) && scale > 0f,
                        "scale " + scale.ToString("F2") + ", body " + Field<float>(p, "blanketDepth").ToString("F3") + " deep, "
                        + Field<float>(p, "blanketWidth").ToString("F3") + " half wide (model units)");
                }
                Check("shared: each in its own half", a.Position != b.Position, "slots " + a.Position + " and " + b.Position);
                Check("shared: both lumps start alike", !float.IsNaN(starts[0]) && !float.IsNaN(starts[1]) && Mathf.Abs(starts[0] - starts[1]) < 0.06f,
                    "starts " + starts[0].ToString("F2") + " and " + starts[1].ToString("F2") + " cells from the head");
                // A closer picture of the double bed from straight above its foot.
                lookAt = shared.TrueCenter();
                lookYaw = 0f;
                yield return Shot("double_close");
                lookYaw = 180f;
                yield return Shot("double_head");
                // From the side and higher, where the lumps' height and width over the beds show (the second picture from the foot).
                lookAt = shared.TrueCenter() + new Vector3(1.5f, 0f, 0f);
                lookYaw = 90f;
                lookPitch = 45f;
                yield return Shot("side_high");
                // Close on the single bed's sleeper's head and neck, from its side and then from over the bed's head end, where
                // the blanket's edge meets the drawn neck (SkinnedFigure.TuckFrom, WalkFigures.BlanketNeck).
                lookAt = c.DrawPos;
                lookYaw = 90f;
                lookPitch = 12f;
                lookDistance = 1.4f;
                lookHeight = 0.35f;
                yield return Shot("neck_close");
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                lookPitch = LookPitch;
                Note("Look: two sleepers in the double bed, each head on its own pillow, each body under its own lump of blanket kept to its half (no lump across the middle, none overlapping the other, no body or arms poking through); the single bed's sleeper the same.");
            }
            finally
            {
                lookPitch = LookPitch;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                SettingsMod.Settings.bedBlankets = was;
            }
        }

        // What pawns in bed are drawn wearing (the sleepWear option, SleepWear.cs): a grown pawn in a shirt, trousers, a
        // duster, a flak vest, a simple helmet and a utility belt, and a child in a shirt and trousers, each asleep in a
        // single bed, through each choice in turn.
        private static IEnumerator SleepWearTest()
        {
            SleepWear was = SettingsMod.Settings.sleepWear;
            bool blanketsWere = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = false;   // (on top of the bed, so the body shows)
            try
            {
                Building_Bed MakeBed(IntVec3 at)
                {
                    Thing made = ThingMaker.MakeThing(ThingDef.Named("Bed"), ThingDefOf.WoodLog);
                    made.SetFaction(Faction.OfPlayer);
                    return (Building_Bed)Spawn(made, at, Rot4.North);
                }
                void Dress(Pawn p, params string[] defs)
                {
                    p.apparel.DestroyAll();
                    foreach (string name in defs)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def != null)
                        {
                            p.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        }
                    }
                }
                Building_Bed bedA = MakeBed(middle);
                Building_Bed bedC = MakeBed(middle + new IntVec3(2, 0, 0));
                Pawn a = NewPawn(middle + new IntVec3(-1, 0, -2), null);
                Pawn c = NewChild(middle + new IntVec3(3, 0, -2));
                Dress(a, "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Duster", "Apparel_FlakVest", "Apparel_SimpleHelmet", "Apparel_PackBandolier", "Apparel_ShieldBelt");
                Dress(c, "Apparel_BasicShirt", "Apparel_Pants");
                bedA.TryGetComp<CompAssignableToPawn>().TryAssignPawn(a);
                bedC.TryGetComp<CompAssignableToPawn>().TryAssignPawn(c);
                Pawn[] sleepers = { a, c };
                Building_Bed[] beds = { bedA, bedC };
                void Tuck()
                {
                    for (int k = 0; k < sleepers.Length; k++)
                    {
                        Pawn p = sleepers[k];
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = 0.05f;
                        }
                        if (!p.InBed() || p.CurrentBed() != beds[k])
                        {
                            p.jobs.Notify_TuckedIntoBed(beds[k]);
                        }
                    }
                }
                lookAt = bedA.TrueCenter() + new Vector3(1f, 0f, 0f);
                lookYaw = 0f;
                foreach (SleepWear mode in new[] { SleepWear.Dressed, SleepWear.NoEquipment, SleepWear.Pajamas, SleepWear.Nothing })
                {
                    SettingsMod.Settings.sleepWear = mode;
                    Tuck();
                    yield return WaitReal(1f);
                    yield return Ticks(20, "sleepwear", a);
                    Tuck();
                    yield return Shot("sleep_" + mode);
                    Check(mode + ": both in bed", a.InBed() && c.InBed(), "a in bed " + a.InBed() + ", c in bed " + c.InBed());
                }
                Note("Look: Dressed, both in all they wear; NoEquipment, the grown pawn in its shirt and trousers only (no duster, vest, helmet, bandolier or belt); Pajamas, both in pastel romper pajamas, each its own colour; Nothing, both bare.");
            }
            finally
            {
                SettingsMod.Settings.sleepWear = was;
                SettingsMod.Settings.bedBlankets = blanketsWere;
            }
        }

        // Getting into bed (WalkFigures.BedDownOf: the getup backwards): a pawn walks from two cells off to its bed and lies
        // down in it, watched from the side at stages of the lay-down (Ease.bedded), with the blankets option as it is set.
        private static IEnumerator BedInTest()
        {
            Thing made = ThingMaker.MakeThing(ThingDef.Named("Bed"), ThingDefOf.WoodLog);
            made.SetFaction(Faction.OfPlayer);
            Building_Bed bed = (Building_Bed)Spawn(made, middle, Rot4.North);
            Pawn sleeper = NewPawn(middle + new IntVec3(0, 0, -3), null);
            bed.TryGetComp<CompAssignableToPawn>().TryAssignPawn(sleeper);
            lookAt = middle.ToVector3Shifted();
            lookYaw = 90f;
            yield return WaitReal(2f);
            sleeper.jobs.StartJob(JobMaker.MakeJob(JobDefOf.LayDown, bed), JobCondition.InterruptForced);
            int waited = 0;
            while (!sleeper.InBed() && waited < 600)
            {
                yield return Ticks(1, "bedin", sleeper);
                waited++;
            }
            Check("walked to its bed and got in", sleeper.InBed(), "after " + waited + " ticks");
            float least = Field<float>(sleeper, "bedded");
            int shot = 0;
            for (int i = 0; i < 60 && shot < 5; i++)
            {
                yield return Ticks(1, "bedin", sleeper);
                float bedded = Field<float>(sleeper, "bedded");
                least = Mathf.Min(least, bedded);
                if (bedded >= shot * 0.25f || bedded >= 1f)
                {
                    yield return Shot("bedin_" + (int)(shot * 25));
                    shot++;
                }
            }
            Check("lay down by the getup backwards", least < 0.5f, "least Ease.bedded seen " + least.ToString("0.00"));
            Note("Look: bedin_0 standing by or on the bed, then going down onto its back (the getup backwards) over the bed, bedin_100 lying in it as before.");
        }

        // The sleep clip's variants (sleep~2 and sleep~3: on either side, still, walk.SLEEP_HOLD, SLEEP_MIRROR): four pawns asleep on top of single beds
        // (the bedBlankets option off, so the body shows), each picking one by its job (WalkFigures.LieClip).
        private static IEnumerator SleepSideTest()
        {
            bool was = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = false;
            try
            {
                Pawn[] sleepers = new Pawn[4];
                Building_Bed[] beds = new Building_Bed[4];
                for (int k = 0; k < 4; k++)
                {
                    Thing made = ThingMaker.MakeThing(ThingDef.Named("Bed"), ThingDefOf.WoodLog);
                    made.SetFaction(Faction.OfPlayer);
                    beds[k] = (Building_Bed)Spawn(made, middle + new IntVec3(2 * k - 3, 0, 0), Rot4.North);
                    sleepers[k] = NewPawn(middle + new IntVec3(2 * k - 3, 0, -2), null);
                    beds[k].TryGetComp<CompAssignableToPawn>().TryAssignPawn(sleepers[k]);
                }
                void Tuck()
                {
                    for (int k = 0; k < 4; k++)
                    {
                        Pawn p = sleepers[k];
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = 0.05f;
                        }
                        if (!p.InBed() || p.CurrentBed() != beds[k])
                        {
                            p.jobs.Notify_TuckedIntoBed(beds[k]);
                        }
                    }
                }
                Tuck();
                lookAt = middle.ToVector3Shifted();
                lookYaw = 90f;
                yield return WaitReal(2f);
                for (int i = 0; i < 6; i++)
                {
                    Tuck();
                    yield return Ticks(20, "sleepside", sleepers[0]);
                    if (i % 3 == 2)
                    {
                        yield return Shot("side_t" + (i + 1) * 20);
                    }
                }
                int side = 0;
                for (int k = 0; k < 4; k++)
                {
                    string clip = Field<string>(sleepers[k], "lieNow");
                    side += clip == "sleep~2" || clip == "sleep~3" ? 1 : 0;
                    Check("sleeper " + k + ": asleep in its bed", sleepers[k].InBed() && !sleepers[k].Awake(), "clip " + (clip ?? "none"));
                }
                Note(side + " of 4 on the side (sleep~2, sleep~3). Look: those on the side lie still on top of the bed, breathing, not writhing; none through the bed.");
                lookYaw = 0f;
                yield return Shot("side_foot");
            }
            finally
            {
                SettingsMod.Settings.bedBlankets = was;
            }
        }

        // Lovin beside sleeping, under IsoRim's blanket (the bedBlankets option, on for the test): two double beds side by side,
        // one couple at lovin (awake: the lie clip) and one asleep (sleep), to see whether the heads and lumps lie as far up
        // the bed (Ease.headAlong, blanketAlong: cells from IsoRim's head place toward the feet).
        private static IEnumerator BedCompareTest()
        {
            bool was = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = true;
            try
            {
                Building_Bed MakeBed(IntVec3 at)
                {
                    Thing made = ThingMaker.MakeThing(ThingDef.Named("DoubleBed"), ThingDefOf.WoodLog);
                    made.SetFaction(Faction.OfPlayer);
                    return (Building_Bed)Spawn(made, at, Rot4.North);
                }
                Building_Bed lovinBed = MakeBed(middle);
                Building_Bed sleepBed = MakeBed(middle + new IntVec3(3, 0, 0));
                Pawn[] all = new Pawn[4];
                for (int k = 0; k < 4; k++)
                {
                    all[k] = NewPawn(middle + new IntVec3(-2 + k * 2, 0, -3), null);
                }
                all[0].relations.AddDirectRelation(PawnRelationDefOf.Spouse, all[1]);
                all[2].relations.AddDirectRelation(PawnRelationDefOf.Spouse, all[3]);
                foreach (int k in new[] { 0, 1 })
                {
                    lovinBed.TryGetComp<CompAssignableToPawn>().TryAssignPawn(all[k]);
                }
                foreach (int k in new[] { 2, 3 })
                {
                    sleepBed.TryGetComp<CompAssignableToPawn>().TryAssignPawn(all[k]);
                }
                void Keep()
                {
                    for (int k = 0; k < 4; k++)
                    {
                        Pawn p = all[k];
                        bool lovin = k < 2;
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = lovin ? 1f : 0.05f;
                        }
                        if (lovin && p.CurJobDef != JobDefOf.Lovin)
                        {
                            p.jobs.StartJob(JobMaker.MakeJob(JobDefOf.Lovin, all[1 - k], lovinBed), JobCondition.InterruptForced);
                        }
                        else if (!lovin && (!p.InBed() || p.CurrentBed() != sleepBed))
                        {
                            p.jobs.Notify_TuckedIntoBed(sleepBed);
                        }
                    }
                }
                Keep();
                lookAt = sleepBed.TrueCenter() + new Vector3(-1.5f, 0f, 0f);
                lookYaw = 0f;
                yield return WaitReal(3f);
                float[] head = new float[4], lump = new float[4];
                for (int i = 0; i < 30; i++)
                {
                    Keep();
                    yield return Ticks(10, "bedcompare", all[0]);
                    lookAt = sleepBed.TrueCenter() + new Vector3(-1.5f, 0f, 0f);
                    for (int k = 0; k < 4; k++)
                    {
                        head[k] = Field<float>(all[k], "headAlong");
                        lump[k] = Field<float>(all[k], "blanketAlong");
                    }
                    if (i % 15 == 14)
                    {
                        yield return Shot("beds_t" + (i + 1) * 10);
                        lookYaw = 90f;
                        yield return Shot("beds_side_t" + (i + 1) * 10);
                        lookYaw = 0f;
                    }
                }
                string[] names = { "lovin left", "lovin right", "asleep left", "asleep right" };
                for (int k = 0; k < 4; k++)
                {
                    Pawn p = all[k];
                    Note(names[k] + ": job " + (p.CurJobDef != null ? p.CurJobDef.defName : "none") + ", awake " + p.Awake()
                        + ", head " + head[k].ToString("F3") + ", lump starts " + lump[k].ToString("F3") + " cells down the bed");
                }
                Check("lovin heads as far up the bed as sleeping ones", Mathf.Abs((head[0] + head[1]) - (head[2] + head[3])) / 2f < 0.03f,
                    "lovin " + ((head[0] + head[1]) / 2f).ToString("F3") + ", asleep " + ((head[2] + head[3]) / 2f).ToString("F3"));
                Check("lovin lumps start where sleeping ones do", Mathf.Abs((lump[0] + lump[1]) - (lump[2] + lump[3])) / 2f < 0.03f,
                    "lovin " + ((lump[0] + lump[1]) / 2f).ToString("F3") + ", asleep " + ((lump[2] + lump[3]) / 2f).ToString("F3"));
            }
            finally
            {
                SettingsMod.Settings.bedBlankets = was;
            }
        }

        // Lovin under IsoRim's blanket (the bedBlankets option, on for the test): two spouses in a double bed, each head and
        // lump drawn across toward the other and the heads turned to face each other (WalkFigures.LovinOf).
        // lovinbare: the same with no blanket (the bedBlankets option off): the two on their sides facing each other
        // (lovin_L, lovin_R), drawn toward each other (WalkFigures.LovinBareOf), the heads not turned.
        // The marriage ceremony's MarryAdjacentPawn job, given straight to two fiancés a cell apart (east and west, as the
        // game's marriage spot without one puts the second), its countdown cut to WeddingTicks so the run sees a round of
        // vows each, the kiss and the marriage: checks each holds hands as one of wed_under and wed_over facing the other,
        // talks in turn, goes into the kiss for the end and is married after.
        private const int WeddingTicks = 1300;

        private static IEnumerator WeddingTest()
        {
            Pawn a = NewPawn(middle + new IntVec3(-1, 0, 0), null);
            Pawn b = NewPawn(middle, null);
            a.relations.AddDirectRelation(PawnRelationDefOf.Fiance, b);
            Pawn[] two = { a, b };
            Note("Wedding: " + a.LabelShort + " (" + a.gender + ", id " + a.thingIDNumber + ") and " + b.LabelShort + " (" + b.gender
                + ", id " + b.thingIDNumber + ")");
            for (int k = 0; k < 2; k++)
            {
                Pawn p = two[k];
                p.jobs.StartJob(JobMaker.MakeJob(JobDefOf.MarryAdjacentPawn, two[1 - k]), JobCondition.InterruptForced);
                if (p.jobs.curDriver is JobDriver_MarryAdjacentPawn driver)
                {
                    typeof(JobDriver_MarryAdjacentPawn).GetField("ticksLeftToMarry", BindingFlags.NonPublic | BindingFlags.Instance)
                        .SetValue(driver, WeddingTicks);
                }
            }
            lookAt = (a.TrueCenter() + b.TrueCenter()) * 0.5f;
            lookYaw = 0f;
            lookPitch = 25f;
            lookDistance = 2.4f;
            lookHeight = 0.6f;
            string[] clips = new string[2];
            float[] faced = new float[2], eat = new float[2], kissed = new float[2];
            bool[] spoke = new bool[2], spokeBoth = { false };
            bool kissShot = false;
            for (int i = 0; i < WeddingTicks / 10 + 30; i++)
            {
                yield return Ticks(10, "wedding", a);
                bool marrying = a.CurJobDef == JobDefOf.MarryAdjacentPawn && b.CurJobDef == JobDefOf.MarryAdjacentPawn;
                bool talking = false;
                for (int k = 0; k < 2; k++)
                {
                    Pawn p = two[k];
                    if (!marrying)
                    {
                        continue;
                    }
                    string clip = Field<string>(p, "eatClip");
                    clips[k] = clip ?? clips[k];
                    eat[k] = Mathf.Max(eat[k], Field<float>(p, "eat"));
                    kissed[k] = Mathf.Max(kissed[k], Field<float>(p, "wedKiss"));
                    object face = WalkFigures.AutoField(p, "wedFace");
                    if (face is float f)
                    {
                        faced[k] = Mathf.Abs(Mathf.DeltaAngle(f, (two[1 - k].DrawPos - p.DrawPos).AngleFlat()));
                    }
                    if (WalkFigures.VowsOf(p) > 0f)
                    {
                        spoke[k] = true;
                        if (talking)
                        {
                            spokeBoth[0] = true;
                        }
                        talking = true;
                    }
                }
                if (i == 20 || i == 60)
                {
                    yield return Shot("wedding_hands_t" + i * 10);
                }
                if (marrying && !kissShot && Field<float>(a, "wedKiss") > 0.95f)
                {
                    kissShot = true;
                    yield return Shot("wedding_kiss");
                }
            }
            for (int k = 0; k < 2; k++)
            {
                Check("fiancé " + k + ": holding hands", eat[k] > 0.9f && clips[k] != null && clips[k].StartsWith("wed_"),
                    "clip " + (clips[k] ?? "none") + ", taken up " + eat[k].ToString("F2"));
                Check("fiancé " + k + ": facing the other", faced[k] < 20f, faced[k].ToString("F0") + " degrees off");
                Check("fiancé " + k + ": said vows", spoke[k], spoke[k] ? "yes" : "never");
                Check("fiancé " + k + ": into the kiss at the end", kissed[k] > 0.9f, "kiss " + kissed[k].ToString("F2"));
            }
            Check("fiancés: one holds from under, one over", clips[0] != clips[1], clips[0] + " and " + clips[1]);
            Check("fiancés: never both talking at once", !spokeBoth[0], spokeBoth[0] ? "both at once" : "in turn");
            Check("married", a.relations.DirectRelationExists(PawnRelationDefOf.Spouse, b), a.relations.DirectRelationExists(PawnRelationDefOf.Spouse, b) ? "spouses" : "not");
            Note("Look: the two facing each other holding both hands between them, one pair palms up under the other's, "
                + "swaying together the same way; the mouths moving in turn; the kiss at the end, drawn together.");
            lookPitch = LookPitch;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }

        private static IEnumerator LovinTest(bool bare = false)
        {
            bool was = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = !bare;
            WalkFigures.LovinSpoonTest = 0;   // (face to face, then spooning forced below)
            try
            {
                Thing made = ThingMaker.MakeThing(ThingDef.Named("DoubleBed"), ThingDefOf.WoodLog);
                made.SetFaction(Faction.OfPlayer);
                Building_Bed bed = (Building_Bed)Spawn(made, middle, Rot4.North);
                Pawn a = NewPawn(middle + new IntVec3(-2, 0, -2), null);
                Pawn b = NewPawn(middle + new IntVec3(-1, 0, -2), null);
                a.relations.AddDirectRelation(PawnRelationDefOf.Spouse, b);
                CompAssignableToPawn assign = bed.TryGetComp<CompAssignableToPawn>();
                assign.TryAssignPawn(a);
                assign.TryAssignPawn(b);
                Pawn[] two = { a, b };
                void Start()
                {
                    for (int k = 0; k < 2; k++)
                    {
                        Pawn p = two[k], other = two[1 - k];
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = 1f;   // (awake throughout)
                        }
                        if (p.CurJobDef != JobDefOf.Lovin)
                        {
                            p.jobs.StartJob(JobMaker.MakeJob(JobDefOf.Lovin, other, bed), JobCondition.InterruptForced);
                        }
                    }
                }
                Start();
                lookAt = bed.TrueCenter();
                lookYaw = 0f;
                float[] shifts = new float[2], looks = new float[2];
                for (int i = 0; i < 40; i++)
                {
                    Start();
                    yield return Ticks(10, "lovin", a);
                    lookAt = bed.TrueCenter();
                    for (int k = 0; k < 2; k++)
                    {
                        shifts[k] = Field<float>(two[k], "lovinShift");
                        looks[k] = Field<float>(two[k], "look");
                    }
                    if (i % 20 == 19)
                    {
                        yield return Shot("lovin_t" + (i + 1) * 10);
                    }
                }
                for (int k = 0; k < 2; k++)
                {
                    Pawn p = two[k];
                    Check("lover " + k + ": in the bed at lovin", p.InBed() && p.CurrentBed() == bed && p.CurJobDef == JobDefOf.Lovin,
                        "at " + p.Position + ", job " + (p.CurJobDef != null ? p.CurJobDef.defName : "none") + ", posture " + p.GetPosture());
                    Check("lover " + k + ": drawn toward the other", shifts[k] > (bare ? 0.02f : 0.1f), "shift " + shifts[k].ToString("F2") + " cells");
                    if (bare)
                    {
                        string clip = Field<string>(p, "lieNow");
                        Check("lover " + k + ": on the side", clip != null && clip.StartsWith("lovin_"), "clip " + (clip ?? "none"));
                    }
                    else
                    {
                        Check("lover " + k + ": head turned", Mathf.Abs(looks[k]) > 40f, "look " + looks[k].ToString("F0") + " degrees");
                    }
                }
                if (bare)
                {
                    Check("lovers: facing opposite ways", (Field<string>(a, "lieNow") ?? "").Split('~')[0] != (Field<string>(b, "lieNow") ?? "").Split('~')[0],
                        Field<string>(a, "lieNow") + " and " + Field<string>(b, "lieNow"));
                }
                else
                {
                    Check("lovers: heads turned opposite ways", looks[0] * looks[1] < 0f, looks[0].ToString("F0") + " and " + looks[1].ToString("F0"));
                }
                lookYaw = 180f;
                yield return Shot("lovin_head");
                lookAt = bed.TrueCenter() + new Vector3(0f, 0f, 0.5f);
                lookYaw = 0f;
                lookPitch = 30f;
                lookDistance = 1.8f;
                lookHeight = 0.4f;
                yield return Shot("lovin_close");
                if (bare)
                {
                    // The caress (lovin_L~2, lovin_R~2: the upper hand on the partner's cheek), both at once, forced.
                    WalkFigures.LovinCaressTest = 3;
                    for (int i = 0; i < 12; i++)
                    {
                        Start();
                        yield return Ticks(10, "caress", a);
                    }
                    for (int k = 0; k < 2; k++)
                    {
                        string clip = Field<string>(two[k], "lieNow");
                        Check("lover " + k + ": caressing", clip != null && clip.EndsWith("~2"), "clip " + (clip ?? "none"));
                    }
                    yield return Shot("caress_close");
                    lookAt = bed.TrueCenter();
                    lookPitch = LookPitch;
                    lookDistance = LookDistance;
                    lookHeight = LookHeight;
                    yield return Shot("caress");
                    Note("Look (caress): each one's upper hand laid on the other's cheek, not through the head, the arms crossing between them.");
                    // Spooning (spoon_big_<side>, spoon_little_<side>), forced: one behind the other facing the same way.
                    WalkFigures.LovinSpoonTest = 1;
                    for (int i = 0; i < 12; i++)
                    {
                        Start();
                        yield return Ticks(10, "spoon", a);
                    }
                    string sa = Field<string>(a, "lieNow") ?? "none", sb = Field<string>(b, "lieNow") ?? "none";
                    Check("lovers: spooning, one big spoon and one little", sa.StartsWith("spoon_") && sb.StartsWith("spoon_")
                        && sa.StartsWith("spoon_big_") != sb.StartsWith("spoon_big_"), sa + " and " + sb);
                    yield return Shot("spoon");
                    lookAt = bed.TrueCenter() + new Vector3(0f, 0f, 0.3f);
                    lookPitch = 60f;
                    lookDistance = 1.8f;
                    lookHeight = 0.4f;
                    yield return Shot("spoon_close");
                    Note("Look (spoon): both on their sides facing the same way, the big spoon a little lower behind, its arm over the other's waist with the other's hand on it, knees nested, not through each other.");
                }
                Note(bare ? "Look: the two on their sides on top of the bed, close and facing each other, not through each other or the bed."
                    : "Look: the two heads close together on the pillows, turned to face each other, each lump of blanket moved with its head, no body poking through.");
            }
            finally
            {
                lookPitch = LookPitch;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                SettingsMod.Settings.bedBlankets = was;
                WalkFigures.LovinCaressTest = -1;
                WalkFigures.LovinSpoonTest = -1;
            }
        }

        // Children and a baby asleep under IsoRim's blanket (the bedBlankets option, on for the test), each alone in a single
        // bed, beside a grown sleeper to compare: the lump's size (BlanketScaleOf, measured from the body in its shape) and where it starts
        // (the neck, BlanketNeck), and where the head lies against the pillow.
        // Corpses on the ground with ragdolls off (2026-12-06): first one for each corpse pose (dead and its variants: the falls'
        // ends; picked
        // by the pawn: colonists made until each pose has one), killed before they are ever drawn, as a map's own corpses
        // lie; then three more killed where they stand, each falling by the die variant that ends in its corpse's pose
        // (WalkFigures.DieInto) and easing into it, filmed through the fall.
        private static IEnumerator CorpsesTest()
        {
            bool was = SettingsMod.Settings.ragdolls;
            SettingsMod.Settings.ragdolls = false;
            try
            {
                // (the models load on the first figure drawn: one stood here until they have)
                Pawn first = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, developmentalStages: DevelopmentalStage.Adult));
                Spawn(first, middle + new IntVec3(0, 0, -7));
                lookAt = middle.ToVector3Shifted();
                for (int wait = 0; wait < 20 && WalkFigures.CorpseClipOf(first) == null; wait++)
                {
                    yield return Ticks(5, "corpses loading", null);
                }
                first.Destroy();
                Dictionary<string, Pawn> byPose = new Dictionary<string, Pawn>();
                for (int tries = 0; tries < 400; tries++)
                {
                    Pawn made = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, developmentalStages: DevelopmentalStage.Adult));
                    string pose = WalkFigures.CorpseClipOf(made);
                    if (pose == null || byPose.ContainsKey(pose))
                    {
                        made.Destroy();
                        continue;
                    }
                    byPose[pose] = made;
                }
                Check("corpses: a pawn for each corpse pose (8)", byPose.Count >= 8, byPose.Count + " poses: " + string.Join(", ", byPose.Keys));
                List<string> poses = byPose.Keys.OrderBy(k => k.Length).ThenBy(k => k).ToList();
                for (int k = 0; k < poses.Count; k++)
                {
                    Pawn pawn = byPose[poses[k]];
                    pawn.equipment.DestroyAllEquipment();
                    Spawn(pawn, middle + new IntVec3(3 * (k % 7) - 9, 0, 3 * (k / 7) - 3));
                    pawn.Kill(null);
                    Note(poses[k] + ": " + pawn.LabelShort);
                }
                lookAt = middle.ToVector3Shifted();
                lookYaw = 0f;
                yield return WaitReal(2f);
                yield return Ticks(30, "corpses", null);
                yield return Shot("all");
                float wasDistance = lookDistance;
                lookDistance = 3.5f;
                for (int k = 0; k < poses.Count; k++)
                {
                    Pawn pawn = byPose[poses[k]];
                    if (pawn.Corpse != null && pawn.Corpse.Spawned)
                    {
                        lookAt = pawn.Corpse.DrawPos;
                        yield return Shot(poses[k].Replace('~', '_'));
                    }
                }
                lookDistance = wasDistance;
                // Killed standing: the fall into each one's own pose.
                Pawn[] standing = new Pawn[3];
                for (int k = 0; k < standing.Length; k++)
                {
                    standing[k] = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, developmentalStages: DevelopmentalStage.Adult));
                    standing[k].equipment.DestroyAllEquipment();
                    Spawn(standing[k], middle + new IntVec3(3 * k - 3, 0, -7));
                }
                lookAt = middle.ToVector3Shifted() + new Vector3(0f, 0f, -7f);
                yield return Ticks(60, "corpses standing", null);
                yield return Shot("standing");
                foreach (Pawn pawn in standing)
                {
                    Note("killed standing: " + pawn.LabelShort + " into " + WalkFigures.CorpseClipOf(pawn));
                    pawn.Kill(null);
                }
                for (int step = 0; step < 6; step++)
                {
                    yield return Ticks(8, "corpses falling", null);
                    yield return Shot("falling_" + step);
                }
                yield return Ticks(150, "corpses fallen", null);   // (the longest fall, electrocuted, is about 140 ticks)
                yield return Shot("fallen");
                Note("Look at: 8 different corpse poses (the falls' ends: on the back, curled on the side, face down; each also mirrored), "
                    + "every limb down on the ground, none floating or sunk in; the three killed standing fall and ease into "
                    + "their own pose without a jump at the end.");
            }
            finally
            {
                SettingsMod.Settings.ragdolls = was;
            }
        }

        // Corpses hung in Ideology's gibbet cages (a grown man, a grown woman, a child), which the chibi draws slumped upright
        // on the cage floor (WalkFigures.DrawCaged) where it used to leave them to IsoRim's figure.
        private static IEnumerator GibbetTest()
        {
            ThingDef cageDef = DefDatabase<ThingDef>.GetNamedSilentFail("GibbetCage");
            if (cageDef == null || !ModsConfig.IdeologyActive)
            {
                Check("gibbet: Ideology's gibbet cage", false, "not loaded");
                yield break;
            }
            float[] ages = { 30f, 30f, 9f };
            Gender[] genders = { Gender.Male, Gender.Female, Gender.Male };
            string[] names = { "man", "woman", "child 9" };
            Building_GibbetCage[] cages = new Building_GibbetCage[ages.Length];
            for (int k = 0; k < ages.Length; k++)
            {
                Thing made = ThingMaker.MakeThing(cageDef, cageDef.MadeFromStuff ? ThingDefOf.Steel : null);
                made.SetFaction(Faction.OfPlayer);
                cages[k] = (Building_GibbetCage)Spawn(made, middle + new IntVec3(3 * k - 3, 0, 0), Rot4.South);
                DevelopmentalStage stage = ages[k] < 13f ? DevelopmentalStage.Child : DevelopmentalStage.Adult;
                Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: ages[k], fixedChronologicalAge: ages[k], fixedGender: genders[k], developmentalStages: stage));
                pawn.equipment.DestroyAllEquipment();
                Spawn(pawn, middle + new IntVec3(3 * k - 3, 0, -3));
                pawn.Kill(null);
                Corpse corpse = pawn.Corpse;
                if (corpse != null && corpse.Spawned)
                {
                    corpse.DeSpawn();
                }
                // (straight into the cage's container: its storage filter turns colonists' corpses away)
                bool inside = corpse != null && (cages[k].TryAcceptThing(corpse) || cages[k].GetDirectlyHeldThings().TryAdd(corpse));
                Check(names[k] + ": corpse hung in the cage", inside && corpse.ParentHolder == cages[k], corpse == null ? "no corpse" : "in " + corpse.ParentHolder);
            }
            lookAt = middle.ToVector3Shifted();
            lookYaw = 0f;
            yield return WaitReal(3f);
            yield return Ticks(30, "gibbet", null);
            yield return Shot("cages");
            float wasDistance = lookDistance;
            lookDistance = 3f;
            for (int k = 0; k < ages.Length; k++)
            {
                lookAt = cages[k].TrueCenter();
                yield return Shot("cage_" + names[k].Replace(' ', '_'));
            }
            lookDistance = wasDistance;
            Note("Look at: each corpse slumped upright in its cage, feet on the cage floor, its head bowed and under the dome, "
                + "no part through the bars; the child smaller.");
        }

        // Tie to Tree (wants M3AT_ADD_MODS="sk.ttt"): a warden carries an anaesthetised prisoner to a grown oak and ties it
        // there by the mod's own job (TietoTree_TieToTree), and a second prisoner, awake, is bound straight to another oak
        // by its map component. Checks each lies in the mod's restraint and is drawn tied (WalkFigures.tiedDrawn), sat
        // against its trunk (TieToTree.cs).
        private static IEnumerator TieTreeTest()
        {
            ThingDef oak = DefDatabase<ThingDef>.GetNamedSilentFail("Plant_TreeOak");
            JobDef tieJob = DefDatabase<JobDef>.GetNamedSilentFail("TietoTree_TieToTree");
            Type bindings = GenTypes.GetTypeInAnyAssembly("Tie_to_Tree.MapComponent_TreeBindings");
            MapComponent component = bindings != null ? map.components.FirstOrDefault(c => bindings.IsInstanceOfType(c)) : null;
            MethodInfo bind = bindings != null ? AccessTools.Method(bindings, "Bind") : null;
            if (oak == null || tieJob == null || component == null || bind == null)
            {
                Check("tietree: Tie to Tree loaded", false, "not loaded (M3AT_ADD_MODS=\"sk.ttt\")");
                yield break;
            }
            Plant[] trees = new Plant[2];
            Pawn[] prisoners = new Pawn[2];
            Faction other = Find.FactionManager.AllFactionsListForReading.FirstOrDefault(f => !f.IsPlayer && !f.Hidden && f.def.humanlikeFaction);
            for (int k = 0; k < 2; k++)
            {
                trees[k] = (Plant)ThingMaker.MakeThing(oak);
                trees[k].Growth = 1f;
                Spawn(trees[k], middle + new IntVec3(4 * k - 2, 0, 2));
                prisoners[k] = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Villager, other, fixedGender: k == 0 ? Gender.Male : Gender.Female));
                prisoners[k].equipment?.DestroyAllEquipment();
                Spawn(prisoners[k], middle + new IntVec3(4 * k - 2, 0, -3));
                prisoners[k].guest.SetGuestStatus(Faction.OfPlayer, GuestStatus.Prisoner);
            }
            Pawn warden = NewPawn(middle + new IntVec3(-4, 0, -3), null);
            HoldOthersAway(warden);
            prisoners[0].health.AddHediff(HediffDefOf.Anesthetic);
            // (Bind ties it where it stands: the mod's job carries it onto the tree's cell first, and its integrity check
            // unties one found anywhere else)
            prisoners[1].pather.StopDead();
            prisoners[1].Position = trees[1].Position;
            object bound = bind.Invoke(component, new object[] { prisoners[1], trees[1], trees[1].Position });
            Check("awake prisoner bound to its oak", bound != null, bound == null ? "Bind gave null" : "bound");
            prisoners[1].jobs.EndCurrentJob(JobCondition.InterruptForced);
            Job job = JobMaker.MakeJob(tieJob, prisoners[0], trees[0], trees[0].Position);
            job.count = 1;
            warden.jobs.StartJob(job, JobCondition.InterruptForced);
            lookAt = middle.ToVector3Shifted();
            lookYaw = 0f;
            yield return WaitReal(2f);
            for (int i = 0; i < 40 && !TiedNow(prisoners[0]); i++)
            {
                yield return Ticks(50, "tietree", warden);
            }
            Check("anaesthetised prisoner carried and tied by the warden", TiedNow(prisoners[0]),
                prisoners[0].CurJob != null ? prisoners[0].CurJob.def.defName : "no job");
            yield return Ticks(180, "tietree", prisoners[1]);
            for (int k = 0; k < 2; k++)
            {
                int frame;
                bool drawn = WalkFigures.tiedDrawn.TryGetValue(prisoners[k].thingIDNumber, out frame) && Time.frameCount - frame <= 2;
                Check((k == 0 ? "anaesthetised" : "awake") + " prisoner drawn tied", drawn, TiedNow(prisoners[k]) ? "in the restraint" : "not in the restraint");
            }
            yield return Shot("tied");
            float wasDistance = lookDistance;
            lookDistance = 3f;
            for (int k = 0; k < 2; k++)
            {
                lookAt = trees[k].TrueCenter();
                yield return Shot("tied_" + (k == 0 ? "asleep" : "awake"));
            }
            lookDistance = wasDistance;
            Note("Look at: each prisoner sat on the ground south of its oak, its back to the trunk, knees up, hands behind it, "
                + "a rope round its chest and belly and the trunk; the anaesthetised one's head hung; no flat rope sprite.");
        }

        // Anomaly's living mutants (ghouls, with and without barbs and plating, and a shambler) beside a plain colonist, each
        // checked drawn by the chibi (WalkFigures.DrawnAs), pictured from the front and close.
        private static IEnumerator GhoulTest()
        {
            if (!ModsConfig.AnomalyActive)
            {
                Note("ghoul: Anomaly not active");
                yield break;
            }
            string[] labels = { "plain", "ghoul", "ghoul_armoured", "shambler" };
            List<Pawn> watched = new List<Pawn>();
            for (int k = 0; k < labels.Length; k++)
            {
                Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, developmentalStages: DevelopmentalStage.Adult));
                pawn.equipment.DestroyAllEquipment();
                if (k == 1 || k == 2)
                {
                    MutantUtility.SetPawnAsMutantInstantly(pawn, MutantDefOf.Ghoul);
                }
                else if (k == 3)
                {
                    MutantUtility.SetPawnAsMutantInstantly(pawn, MutantDefOf.Shambler);
                }
                if (k == 2)
                {
                    pawn.health.AddHediff(HediffDefOf.GhoulBarbs, pawn.health.hediffSet.GetNotMissingParts().FirstOrDefault(p => p.def == BodyPartDefOf.Torso));
                    pawn.health.AddHediff(HediffDefOf.GhoulPlating, pawn.health.hediffSet.GetNotMissingParts().FirstOrDefault(p => p.def == BodyPartDefOf.Torso));
                }
                Spawn(pawn, middle + new IntVec3(2 * k - 3, 0, 0));
                Note(labels[k] + ": mutant " + (pawn.IsMutant ? pawn.mutant.Def.defName : "none") + ", colonist " + pawn.IsColonist
                    + ", faction " + pawn.Faction + ", head " + (pawn.story.headType != null ? pawn.story.headType.defName : "none")
                    + ", figure mode " + Api.FigureModeOf(pawn));
                watched.Add(pawn);
            }
            lookAt = middle.ToVector3Shifted();
            lookYaw = 0f;
            // A mod with its own figure drawer for people (ISORIM Imported Anomaly Models claims ghouls and shamblers):
            // first with its Humanlikes part the pack's, where the mutants are its; then M3AT's (that mod's default),
            // where every one is the chibi's; the choice put back after, and the default checked.
            List<AddOns.AddOn> drawers = ContentSources.Packs().Where(a => a.parts.Contains(ContentPart.Humanlikes)).ToList();
            Note("ghoul: mods with their own figure drawer for people: " + (drawers.Count > 0 ? string.Join(", ", drawers.Select(a => a.name + " (" + a.packageId + ")")) : "none"));
            if (drawers.Count > 0)
            {
                foreach (AddOns.AddOn a in drawers)
                {
                    ContentSources.Set(a.packageId, ContentPart.Humanlikes, true);
                }
                yield return WaitReal(1f);
                WalkFigures.DrawnAs.Clear();
                yield return WaitReal(2f);
                yield return Ticks(30, "ghoul_pack", null);
                yield return Shot("ghoul_pack");
                for (int k = 0; k < watched.Count; k++)
                {
                    string how;
                    WalkFigures.DrawnAs.TryGetValue(watched[k].thingIDNumber, out how);
                    Note(labels[k] + " with the pack's whole figures: drawn as " + (how ?? "nothing (not offered to the chibi)"));
                }
                foreach (AddOns.AddOn a in drawers)
                {
                    ContentSources.Set(a.packageId, ContentPart.Humanlikes, false);
                }
                yield return WaitReal(1f);
                WalkFigures.DrawnAs.Clear();
            }
            yield return WaitReal(3f);
            yield return Ticks(30, "ghoul", null);
            yield return Shot("ghoul");
            for (int k = 0; k < watched.Count; k++)
            {
                string how;
                WalkFigures.DrawnAs.TryGetValue(watched[k].thingIDNumber, out how);
                Check(labels[k] + ": drawn by the chibi", how == "chibi", "drawn as " + (how ?? "nothing (never offered to the chibi)"));
            }
            foreach (AddOns.AddOn a in drawers)
            {
                ContentSources.Set(a.packageId, ContentPart.Humanlikes, null);
                if (string.Equals(a.packageId, "hsk.importedmodels.anomaly", StringComparison.OrdinalIgnoreCase))
                {
                    Check(a.name + ": Humanlikes M3AT's by default", !ContentSources.UsesPack(a.packageId, ContentPart.Humanlikes), "the pack's");
                }
            }
            float wasDistance = lookDistance;
            lookDistance = 2.5f;
            for (int k = 0; k < watched.Count; k++)
            {
                lookAt = watched[k].DrawPos;
                yield return Shot("close_" + labels[k]);
            }
            lookDistance = wasDistance;
        }

        private static bool TiedNow(Pawn pawn)
        {
            Building_Bed bed = pawn.CurrentBed();
            return bed != null && bed.def.defName == "TietoTree_TreeRestraint";
        }

        // People gone to bones drawn as the chibi's skeleton (Skeletons.cs): a naked man's, a dressed woman's and a child's
        // corpse dried out where they fell, and with Anomaly a shambler raised from a dried corpse walking, and one from a
        // rotting corpse (drawn in the rotten skin colour), each checked drawn by the chibi, not IsoRim's skeleton.
        private static IEnumerator SkeletonTest()
        {
            float[] ages = { 30f, 30f, 9f };
            Gender[] genders = { Gender.Male, Gender.Female, Gender.Male };
            string[] names = { "man_naked", "woman_dressed", "child_9" };
            List<Pawn> watched = new List<Pawn>();
            List<string> labels = new List<string>();
            for (int k = 0; k < ages.Length; k++)
            {
                DevelopmentalStage stage = ages[k] < 13f ? DevelopmentalStage.Child : DevelopmentalStage.Adult;
                Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: ages[k], fixedChronologicalAge: ages[k], fixedGender: genders[k], developmentalStages: stage));
                pawn.equipment.DestroyAllEquipment();
                if (k == 0)
                {
                    pawn.apparel.DestroyAll();
                }
                Spawn(pawn, middle + new IntVec3(2 * k - 2, 0, -2));
                pawn.Kill(null);
                Corpse corpse = pawn.Corpse;
                CompRottable rot = corpse != null ? corpse.TryGetComp<CompRottable>() : null;
                if (rot != null)
                {
                    rot.RotProgress = rot.PropsRot.TicksToDessicated + 10;
                }
                Check(names[k] + ": dried to bones", pawn.Drawer.renderer.CurRotDrawMode == RotDrawMode.Dessicated,
                    "rot " + pawn.Drawer.renderer.CurRotDrawMode);
                watched.Add(pawn);
                labels.Add(names[k]);
            }
            Pawn walker = null;
            if (ModsConfig.AnomalyActive)
            {
                RotStage[] stages = { RotStage.Dessicated, RotStage.Rotting };
                string[] shamblers = { "shambler_bones", "shambler_rotting" };
                for (int k = 0; k < stages.Length; k++)
                {
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: 35f, fixedChronologicalAge: 35f, developmentalStages: DevelopmentalStage.Adult));
                    pawn.equipment.DestroyAllEquipment();
                    MutantUtility.SetPawnAsMutantInstantly(pawn, MutantDefOf.Shambler, stages[k]);
                    Spawn(pawn, middle + new IntVec3(2 * k - 1, 0, 2));
                    Check(shamblers[k] + ": drawn " + stages[k], pawn.Drawer.renderer.CurRotDrawMode == RottableUtility.GetRotDrawMode(stages[k]),
                        "rot " + pawn.Drawer.renderer.CurRotDrawMode + ", faction " + pawn.Faction);
                    watched.Add(pawn);
                    labels.Add(shamblers[k]);
                    if (k == 0)
                    {
                        walker = pawn;
                    }
                }
            }
            else
            {
                Note("skeletons: Anomaly not active, so no shamblers");
            }
            lookAt = middle.ToVector3Shifted();
            lookYaw = 0f;
            yield return WaitReal(3f);
            yield return Ticks(30, "skeletons", null);
            yield return Shot("skeletons");
            // (once drawn: the chibi's models are read on the first draw)
            Check("skeletons: the export has the skeleton", WalkFigures.Skeletons && WalkFigures.Skin != null && WalkFigures.Skin.SkeletonPiece > 0,
                "option " + WalkFigures.Skeletons + ", loaded " + (WalkFigures.Skin != null));
            for (int k = 0; k < watched.Count; k++)
            {
                string how;
                WalkFigures.DrawnAs.TryGetValue(watched[k].thingIDNumber, out how);
                Check(labels[k] + ": drawn by the chibi", how == "chibi", "drawn as " + (how ?? "nothing yet"));
            }
            float wasDistance = lookDistance;
            lookDistance = 2.5f;
            for (int k = 0; k < watched.Count; k++)
            {
                lookAt = watched[k].DrawPos;
                yield return Shot("close_" + labels[k]);
            }
            lookDistance = wasDistance;
            if (walker != null && walker.Spawned && !walker.Dead)
            {
                IntVec3 to = walker.Position + new IntVec3(5, 0, 0);
                Job walk = JobMaker.MakeJob(JobDefOf.Goto, to);
                walk.playerForced = true;
                walker.jobs.StartJob(walk, JobCondition.InterruptForced);
                for (int i = 0; i < 20 && (i == 0 || walker.pather.Moving); i++)
                {
                    yield return Ticks(8, "skeleton_walk", walker);
                    lookAt = walker.DrawPos;
                    if (i == 4 || i == 10)
                    {
                        yield return Shot("shambler_walk_" + i);
                    }
                }
            }
            Note("Look at: each corpse a cartoon skeleton lying where it fell (the woman's still in her clothes over the bones), "
                + "the shamblers on their feet, the dried one a skeleton walking, the rotting one in the rotten skin colour; "
                + "no IsoRim skeleton.");
        }

        // People in Biotech's growth vats (a baby, a child, a teen) and in Ideology's biosculpter pod (a grown pawn), to see
        // how each is drawn: the chibi on the vat's couch, or IsoRim's own figure (WalkFigures leaves InVat to it). Put
        // straight into each container, as the test map has no power to load them the game's way; the vat's clock is
        // started so the game counts it working (it ages its child 20 ticks a tick, which this short test hardly shows).
        private static IEnumerator VatTest()
        {
            List<Thing> holders = new List<Thing>();
            List<string> names = new List<string>();
            List<Pawn> occupants = new List<Pawn>();
            ThingDef vatDef = DefDatabase<ThingDef>.GetNamedSilentFail("GrowthVat");
            if (vatDef == null || !ModsConfig.BiotechActive)
            {
                Check("vat: Biotech's growth vat", false, "not loaded");
            }
            else
            {
                float[] ages = { 1f, 7f, 15f };
                string[] labels = { "baby 1", "child 7", "teen 15" };
                FieldInfo startTick = typeof(Building_Enterable).GetField("startTick", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
                FieldInfo selected = typeof(Building_Enterable).GetField("selectedPawn", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
                for (int k = 0; k < ages.Length; k++)
                {
                    Thing made = ThingMaker.MakeThing(vatDef, vatDef.MadeFromStuff ? ThingDefOf.Steel : null);
                    made.SetFaction(Faction.OfPlayer);
                    Building_GrowthVat vat = (Building_GrowthVat)Spawn(made, middle + new IntVec3(3 * k - 4, 0, 1), Rot4.South);
                    DevelopmentalStage stage = ages[k] < 3f ? DevelopmentalStage.Baby : ages[k] < 13f ? DevelopmentalStage.Child : DevelopmentalStage.Adult;
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: ages[k], fixedChronologicalAge: ages[k], developmentalStages: stage));
                    pawn.equipment.DestroyAllEquipment();
                    bool inside = vat.innerContainer.TryAdd(pawn);
                    if (inside)
                    {
                        selected?.SetValue(vat, pawn);
                        startTick?.SetValue(vat, Find.TickManager.TicksGame);
                    }
                    Check(labels[k] + ": in the growth vat", inside && pawn.ParentHolder == vat, "in " + pawn.ParentHolder);
                    holders.Add(vat);
                    occupants.Add(pawn);
                    names.Add("vat_" + labels[k].Replace(' ', '_'));
                }
            }
            ThingDef podDef = DefDatabase<ThingDef>.GetNamedSilentFail("BiosculpterPod");
            if (podDef == null || !ModsConfig.IdeologyActive)
            {
                Check("vat: Ideology's biosculpter pod", false, "not loaded");
            }
            else
            {
                Thing made = ThingMaker.MakeThing(podDef, podDef.MadeFromStuff ? ThingDefOf.Steel : null);
                made.SetFaction(Faction.OfPlayer);
                Thing pod = Spawn(made, middle + new IntVec3(5, 0, 1), Rot4.South);
                CompBiosculpterPod comp = pod.TryGetComp<CompBiosculpterPod>();
                Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: 30f, fixedChronologicalAge: 30f));
                pawn.equipment.DestroyAllEquipment();
                FieldInfo cycle = typeof(CompBiosculpterPod).GetField("currentCycleKey", BindingFlags.Instance | BindingFlags.NonPublic);
                ThingOwner owner = comp?.GetDirectlyHeldThings();
                bool inside = owner != null && owner.TryAdd(pawn);
                if (inside && cycle != null && comp.AvailableCycles.Count > 0)
                {
                    cycle.SetValue(comp, comp.AvailableCycles[0].Props.key);
                }
                Check("grown 30: in the biosculpter pod", inside && pawn.ParentHolder != null, "in " + pawn.ParentHolder
                    + ", state " + (comp != null ? comp.State.ToString() : "no comp"));
                holders.Add(pod);
                occupants.Add(pawn);
                names.Add("pod_grown_30");
            }
            if (holders.Count == 0)
            {
                yield break;
            }
            lookAt = middle.ToVector3Shifted() + new Vector3(0.5f, 0f, 1f);
            lookYaw = 0f;
            yield return WaitReal(3f);
            yield return Ticks(30, "vat", null);
            yield return Shot("vats");
            for (int k = 0; k < occupants.Count; k++)
            {
                Vector2 fit;
                bool fitted = WalkFigures.glassFits.TryGetValue(occupants[k].thingIDNumber, out fit);
                Check(names[k] + ": fitted under the glass (WalkFigures.UnderGlass)", fitted, fitted
                    ? string.Format("let down {0:F3} cells, slid {1:F3} cells along the glass", fit.x, fit.y) : "never fitted");
            }
            float wasDistance = lookDistance;
            lookDistance = 3f;
            for (int k = 0; k < holders.Count; k++)
            {
                lookAt = holders[k].TrueCenter();
                yield return Shot(names[k]);
            }
            lookDistance = wasDistance;
            Note("Look at: who draws each occupant (the chibi or IsoRim's figure), how it lies or floats in the vat or pod, "
                + "whether it shows through the glass, and its size against the vat.");
        }

        // IsoRim's first person from the chibi's eyes (Api 77, FirstPersonEye.cs): a grown pawn, a child and a grown pawn on
        // a chair, each eye against IsoRim's own (the option off) while drawn, a photo through each one's eyes (Api 76), then
        // first person in each in turn (IsoRim's FirstPerson.Toggle by reflection, with only it selected): it is no longer
        // drawn, and the eye keeps the height last drawn for what it does.
        private static IEnumerator FirstPersonEyeTest()
        {
            if (IsoRim.Api.Version < 77)
            {
                Check("IsoRim Api 77", false, "Api " + IsoRim.Api.Version);
                yield break;
            }
            Thing chair = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
            chair.SetFaction(Faction.OfPlayer);
            Spawn(chair, middle + new IntVec3(2, 0, 0), Rot4.South);
            Pawn grown = NewPawn(middle + new IntVec3(-2, 0, 0), null);
            Pawn child = NewChild(middle);
            Pawn sitter = NewPawn(middle + new IntVec3(2, 0, 0), null);
            Pawn[] who = { grown, child, sitter };
            string[] names = { "grown", "child", "seated" };
            foreach (Pawn p in who)
            {
                Hold(p);
                p.Rotation = Rot4.South;
            }
            lookAt = middle.ToVector3Shifted();
            lookYaw = 0f;
            yield return WaitReal(2f);
            yield return Ticks(30, "fpeye", grown);
            yield return Shot("three");
            Vector3[] ours = new Vector3[3];
            for (int k = 0; k < 3; k++)
            {
                Vector3? mine = IsoRim.ViewPose.FirstPersonOf(who[k]).Eye;
                WalkFigures.FirstPersonEye = false;
                Vector3? iso = IsoRim.ViewPose.FirstPersonOf(who[k]).Eye;
                WalkFigures.FirstPersonEye = true;
                ours[k] = mine ?? Vector3.zero;
                Check(names[k] + ": an eye of ours while drawn", mine.HasValue && WalkFigures.EyesFrame(who[k]) >= Time.frameCount - 1 && iso.HasValue && (mine.Value - iso.Value).sqrMagnitude > 1e-6f,
                    "ours " + (mine.HasValue ? mine.Value.ToString("F3") : "null") + ", IsoRim's " + (iso.HasValue ? iso.Value.ToString("F3") : "null")
                    + ", drawn at " + who[k].DrawPos.ToString("F3") + ", size " + WalkFigures.SizeOfForTest(who[k]).ToString("F3"));
            }
            Check("the child's eyes lower than the grown pawn's", ours[1].y < ours[0].y - 0.15f, ours[1].y.ToString("F3") + " against " + ours[0].y.ToString("F3"));
            Check("the seated eyes lower than the standing", ours[2].y < ours[0].y - 0.1f, ours[2].y.ToString("F3") + " against " + ours[0].y.ToString("F3"));
            // Photos through each one's eyes, the pawn itself left out.
            for (int k = 0; k < 3; k++)
            {
                string file = Path.Combine(outDir, CurrentPrefix() + "eyes_" + names[k] + ".png");
                bool done = false;
                bool asked = IsoRim.Api.CaptureView(who[k].Map, IsoRim.ViewPose.FirstPersonOf(who[k], 15f),
                    new IsoRim.CaptureViewOptions { Width = 960, Height = 540, FirstPersonPawn = who[k] }, tex =>
                    {
                        if (tex != null)
                        {
                            File.WriteAllBytes(file, tex.EncodeToPNG());
                            UnityEngine.Object.Destroy(tex);
                        }
                        done = true;
                    });
                for (int i = 0; asked && i < 120 && !done; i++)
                {
                    yield return null;
                }
                if (asked)
                {
                    report.AppendLine("- picture `" + Path.GetFileName(file) + "`");
                }
            }
            // First person in each: not drawn there, and the eye at the height last drawn (IsoRim's across the ground).
            Type firstPerson = typeof(IsoRim.Api).Assembly.GetType("IsoRim.FirstPerson");
            MethodInfo toggle = firstPerson != null ? firstPerson.GetMethod("Toggle", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static) : null;
            MethodInfo leave = firstPerson != null ? firstPerson.GetMethod("Leave", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static) : null;
            PropertyInfo viewing = firstPerson != null ? firstPerson.GetProperty("ViewingPawn", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static) : null;
            if (toggle == null || leave == null || viewing == null)
            {
                Check("IsoRim's FirstPerson found", false, firstPerson == null ? "no type" : "no Toggle, Leave or ViewingPawn");
                yield break;
            }
            poseOff = true;
            for (int k = 0; k < 3; k++)
            {
                Find.Selector.ClearSelection();
                Find.Selector.Select(who[k], false, false);
                toggle.Invoke(null, null);
                yield return Ticks(20, "fpeye", who[k]);
                yield return WaitReal(0.5f);
                Pawn on = viewing.GetValue(null) as Pawn;
                int last = WalkFigures.EyesFrame(who[k]);
                Vector3? mine = WalkFigures.EyeForTest(who[k]);
                Check(names[k] + ": first person on", on == who[k], "viewing " + (on != null ? on.LabelShort : "nobody"));
                Check(names[k] + ": not drawn in first person, the eye kept", Time.frameCount - last > 2 && mine.HasValue && Mathf.Abs(mine.Value.y - ours[k].y) < 0.03f,
                    "last drawn " + (Time.frameCount - last) + " frames ago, eye " + (mine.HasValue ? mine.Value.ToString("F3") : "null") + ", drawn " + ours[k].ToString("F3"));
                if (k == 0)
                {
                    // The shown first-person view, as the player sees it.
                    string file = Path.Combine(outDir, CurrentPrefix() + "firstperson_" + names[k] + ".png");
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
                    for (int i = 0; asked && i < 120 && !done; i++)
                    {
                        yield return null;
                    }
                    if (asked)
                    {
                        report.AppendLine("- picture `" + Path.GetFileName(file) + "`");
                    }
                }
                leave.Invoke(null, new object[] { null });
                yield return Ticks(5, "fpeye", who[k]);
            }
            poseOff = false;
            Find.Selector.ClearSelection();
        }

        private static IEnumerator KidBedTest()
        {
            bool was = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = true;
            try
            {
                float[] ages = { 25f, 13f, 8f, 4f, 1f };
                string[] names = { "grown 25", "teen 13", "child 8", "child 4", "baby 1" };
                int n = ages.Length;
                Pawn[] sleepers = new Pawn[n];
                Building_Bed[] beds = new Building_Bed[n];
                for (int k = 0; k < n; k++)
                {
                    Thing made = ThingMaker.MakeThing(ThingDef.Named("Bed"), ThingDefOf.WoodLog);
                    made.SetFaction(Faction.OfPlayer);
                    beds[k] = (Building_Bed)Spawn(made, middle + new IntVec3(2 * k - 4, 0, 0), Rot4.North);
                    DevelopmentalStage stage = ages[k] < 3f ? DevelopmentalStage.Baby : ages[k] < 13f ? DevelopmentalStage.Child : DevelopmentalStage.Adult;
                    PawnGenerationRequest request = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: ages[k], fixedChronologicalAge: ages[k], developmentalStages: stage);
                    Pawn pawn = PawnGenerator.GeneratePawn(request);
                    pawn.equipment.DestroyAllEquipment();
                    Spawn(pawn, middle + new IntVec3(2 * k - 4, 0, -3));
                    beds[k].TryGetComp<CompAssignableToPawn>().TryAssignPawn(pawn);
                    sleepers[k] = pawn;
                }
                void Tuck()
                {
                    for (int k = 0; k < n; k++)
                    {
                        Pawn p = sleepers[k];
                        if (p.needs.rest != null)
                        {
                            p.needs.rest.CurLevel = 0.05f;
                        }
                        if (!p.InBed() || p.CurrentBed() != beds[k])
                        {
                            p.jobs.Notify_TuckedIntoBed(beds[k]);
                        }
                    }
                }
                Tuck();
                lookAt = middle.ToVector3Shifted();
                lookYaw = 0f;
                yield return WaitReal(3f);
                int[] blanketFrames = new int[n];
                for (int i = 0; i < 16; i++)
                {
                    Tuck();
                    yield return Ticks(10, "kidbed", sleepers[2]);
                    lookAt = middle.ToVector3Shifted();
                    for (int k = 0; k < n; k++)
                    {
                        if (Field<int>(sleepers[k], "blanketFrame") >= Time.frameCount - 2)
                        {
                            blanketFrames[k]++;
                        }
                    }
                }
                yield return Shot("row_foot");
                lookYaw = 180f;
                yield return Shot("row_head");
                for (int k = 0; k < n; k++)
                {
                    Pawn p = sleepers[k];
                    Building_Bed bed = beds[k];
                    IntVec3 slot = BedUtility.GetSleepingSlotPos(0, bed.Position, bed.Rotation, bed.def.size);
                    Vector3 toFeet = -Field<Vector3>(p, "lyingAlong");   // (from the head toward the hips, as drawn)
                    Vector3 headEdge = bed.TrueCenter() - toFeet * (bed.def.size.z * 0.5f);
                    Vector3[] joints = Field<Vector3[]>(p, "lyingJoints");
                    float size = Field<float>(p, "lyingSize");
                    float start = Field<float>(p, "blanketAlong");
                    string head = "none";
                    if (joints != null && joints.Length > 3)
                    {
                        Vector3 h = joints[3];   // spine.006, the head bone's joint (LyingBones)
                        Vector3 hips = joints[0];
                        head = "head joint " + Vector3.Dot(h - headEdge, toFeet).ToString("F2") + " cells from the bed's head end, "
                            + (h.x - slot.ToVector3Shifted().x).ToString("F2") + " across, hips " + Vector3.Dot(hips - headEdge, toFeet).ToString("F2")
                            + ", height " + h.y.ToString("F2");
                    }
                    Check(names[k] + ": in its bed, asleep", p.InBed() && p.CurrentBed() == bed && !p.Awake(),
                        "posture " + p.GetPosture() + ", job " + (p.CurJobDef != null ? p.CurJobDef.defName : "none") + ", awake " + p.Awake());
                    Check(names[k] + ": blanket drawn", blanketFrames[k] >= 12,
                        blanketFrames[k] + " of 16 looks; size " + size.ToString("F3") + ", blanket scale " + Field<float>(p, "blanketScale").ToString("F2") + ", neck " + Field<float>(p, "tuckNeck").ToString("F2") + " cells down the bed, moved " + Field<float>(p, "tuckShift").ToString("F2") + ", lump start " + start.ToString("F2")
                        + " cells from the head's middle; " + head);
                    lookAt = bed.TrueCenter();
                    lookYaw = 90f;
                    yield return Shot("side_" + k);
                    lookYaw = 0f;
                    yield return Shot("foot_" + k);
                }
                Note("Look: each sleeper's head on its pillow (not floating over it, sunk into it or down the bed), the lump starting at its neck with no gap and no body poking through, the lump's size in step with the sleeper (a baby's small, not a grown body's), and the bed's foot flat past the feet.");
            }
            finally
            {
                SettingsMod.Settings.bedBlankets = was;
            }
        }

        // A lesson at a school desk (Biotech's Lessongiving and Lessontaking), the teacher and a child pupil side by side
        // at its two spots, standing and then each on a dining chair: the teacher gesturing (teach, through the eating
        // slot), its head turned toward the pupil and the pupil's back toward it (Ease.look, LessonLookOf).
        private static IEnumerator TeachTest()
        {
            ThingDef deskDef = DefDatabase<ThingDef>.GetNamedSilentFail("SchoolDesk");
            if (deskDef == null || !ModsConfig.BiotechActive)
            {
                Check("teach", false, "no SchoolDesk (Biotech off?)");
                yield break;
            }
            foreach (string where in new[] { "standing", "seated" })
            {
                ClearPatch();
                Thing desk = ThingMaker.MakeThing(deskDef, deskDef.MadeFromStuff ? ThingDefOf.WoodLog : null);
                desk.SetFaction(Faction.OfPlayer);
                desk = Spawn(desk, middle, Rot4.North);
                IntVec3 pupilAt = SchoolUtility.DeskSpotStudent(desk), teacherAt = SchoolUtility.DeskSpotTeacher(desk);
                if (where == "seated")
                {
                    foreach (IntVec3 c in new[] { pupilAt, teacherAt })
                    {
                        Thing chair = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                        chair.SetFaction(Faction.OfPlayer);
                        Spawn(chair, c, Rot4.North);
                    }
                }
                Pawn teacher = NewPawn(teacherAt, null);
                Pawn pupil = NewChild(pupilAt);
                // As the game does it: the pupil sat down to wait with no teacher, then the teacher set on its job as the
                // teacher is given the lesson (WorkGiver_Teach), as each job fails while the other isn't on its own.
                Job taking = JobMaker.MakeJob(JobDefOf.Lessontaking, desk);
                taking.playerForced = true;
                pupil.jobs.StartJob(taking, JobCondition.InterruptForced);
                pupil.CurJob.SetTarget(TargetIndex.B, teacher);
                Job giving = JobMaker.MakeJob(JobDefOf.Lessongiving, desk, pupil);
                giving.playerForced = true;
                teacher.jobs.StartJob(giving, JobCondition.InterruptForced);
                Look(teacher, 210f);
                float most = 0f, teacherLook = 0f, pupilLook = 0f;
                bool lasted = true;
                for (int i = 0; i < 48; i++)
                {
                    KeepLearning(teacher, pupil);
                    yield return Ticks(15, "teach_" + where, teacher);
                    if (teacher.CurJobDef != JobDefOf.Lessongiving || pupil.CurJobDef != JobDefOf.Lessontaking)
                    {
                        lasted = false;
                        break;
                    }
                    if (Field<string>(teacher, "eatClip") == "teach")
                    {
                        most = Mathf.Max(most, Field<float>(teacher, "eat"));
                    }
                    float tl = Field<float>(teacher, "look"), pl = Field<float>(pupil, "look");
                    teacherLook = Mathf.Abs(tl) > Mathf.Abs(teacherLook) ? tl : teacherLook;
                    pupilLook = Mathf.Abs(pl) > Mathf.Abs(pupilLook) ? pl : pupilLook;
                    if (i % 6 == 5)
                    {
                        yield return Shot(where + "_t" + (i + 1) * 15);
                    }
                }
                string jobs = "teacher " + (teacher.CurJobDef != null ? teacher.CurJobDef.defName : "none") + ", pupil "
                    + (pupil.CurJobDef != null ? pupil.CurJobDef.defName : "none") + ", postures " + teacher.GetPosture() + "/" + pupil.GetPosture();
                Check(where + ": the lesson goes on", lasted, jobs);
                Check(where + ": teaching", most >= 0.99f, "teach weight " + most.ToString("F2") + ", " + jobs);
                Check(where + ": the teacher looks at the pupil", Mathf.Abs(teacherLook) > 20f, "teacher's look " + teacherLook.ToString("F1") + " degrees");
                Check(where + ": the pupil looks back", Mathf.Abs(pupilLook) > 10f && Mathf.Sign(pupilLook) != Mathf.Sign(teacherLook),
                    "pupil's look " + pupilLook.ToString("F1") + " degrees, the teacher's " + teacherLook.ToString("F1"));
                foreach (Pawn p in new[] { teacher, pupil })
                {
                    if (p.jobs != null)
                    {
                        p.jobs.EndCurrentJob(JobCondition.InterruptForced);
                    }
                }
            }
            Note("Look: the teacher at the desk's left spot, explaining with the hands (palm up, beating a point, opened out to the pupil, both spread, patting the desk), its head turned part way toward the child on its right, which looks part way back; seated the same over the sit.");
        }

        // Floordrawing (Biotech's learning job): a child stood on its cell drawing in chalk on the cell beside it, south (toward
        // the camera's side) and then east, knelt with the chalk in its right fist (work_chalk, the tool chalk line) and drawn
        // shuffled up to the drawing (WalkFigures.ChalkCloser).
        private static IEnumerator FloordrawTest()
        {
            JobDef draw = DefDatabase<JobDef>.GetNamedSilentFail("Floordrawing");
            if (draw == null || !ModsConfig.BiotechActive)
            {
                Check("floordraw", false, "no Floordrawing job (Biotech off?)");
                yield break;
            }
            foreach (string way in new[] { "south", "east" })
            {
                ClearPatch();
                IntVec3 from = middle, on = middle + (way == "south" ? IntVec3.South : IntVec3.East);
                Pawn child = NewChild(from + new IntVec3(-1, 0, 1));
                Job job = JobMaker.MakeJob(draw, from, on);
                job.playerForced = true;
                KeepDrawing(child);
                child.jobs.StartJob(job, JobCondition.InterruptForced);
                Look(child, way == "south" ? 330f : 30f);
                string kind = null;
                float shown = 0f;
                bool lasted = true;
                for (int i = 0; i < 40; i++)
                {
                    KeepDrawing(child);
                    yield return Ticks(15, "floordraw_" + way, child);
                    if (child.CurJobDef != draw)
                    {
                        lasted = false;
                        break;
                    }
                    string k = Field<string>(child, "workKind");
                    if (k != null && Field<float>(child, "work") > 0.5f)
                    {
                        kind = k;
                    }
                    shown = Mathf.Max(shown, Field<float>(child, "shownWork"));
                    if (i % 8 == 7)
                    {
                        yield return Shot(way + "_t" + (i + 1) * 15);
                    }
                }
                Check(way + ": the drawing goes on", lasted, "job " + (child.CurJobDef != null ? child.CurJobDef.defName : "none"));
                Check(way + ": knelt drawing in chalk", kind == "chalk" && shown > 0.5f, "work kind " + (kind ?? "none") + ", shown " + shown.ToString("F2"));
                if (child.jobs != null)
                {
                    child.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
            Note("Look: the child knelt on its cell edge facing the drawing, the left palm propped on the floor, the chalk upright in its right fist, the tip on the floor scribbling loops and sweeping side to side, lifted once a loop; the head bowed to it.");
        }

        // A colonist mining a block of granite in the next cell north (JobDriver_Mine), checking it plays work_pickaxe (the
        // mocap mining stroke, with work_pickaxe_idle, the pick held ready, between strokes), and pictured through one stroke, timed from the game's own count to its next
        // strike (ticksToPickHit, which WalkFigures.PickPhase plays the stroke by), the point meant to go in on the strike.
        private static IEnumerator MineTest()
        {
            ThingDef granite = DefDatabase<ThingDef>.GetNamedSilentFail("Granite");
            if (granite == null)
            {
                Check("mine", false, "no Granite def");
                yield break;
            }
            ClearPatch();
            Thing rock = Spawn(ThingMaker.MakeThing(granite), middle + IntVec3.North);
            map.designationManager.AddDesignation(new Designation(rock, DesignationDefOf.Mine));
            Pawn miner = NewPawn(middle, null);
            miner.skills.GetSkill(SkillDefOf.Mining).Level = 2;   // (a strike about every 6 s: the 2.9 s stroke, then the pick held ready)
            HoldOthersAway(miner);
            Job job = JobMaker.MakeJob(JobDefOf.Mine, rock, 20000, true);
            job.playerForced = true;
            miner.jobs.StartJob(job, JobCondition.InterruptForced);
            Look(miner, 270f);
            lookDistance = 4f;
            lookHeight = 0.5f;
            Func<int> until = () => miner.jobs.curDriver is JobDriver_Mine d ? Traverse.Create(d).Field("ticksToPickHit").GetValue<int>() : -1;
            string kind = null;
            float shown = 0f;
            for (int i = 0; i < 20; i++)
            {
                yield return Ticks(10, "mine", miner);
                string k = Field<string>(miner, "workKind");
                if (k != null && Field<float>(miner, "work") > 0.5f)
                {
                    kind = k;
                }
                shown = Mathf.Max(shown, Field<float>(miner, "work"));
            }
            Check("mining with the pick", kind == "pickaxe" && miner.CurJobDef == JobDefOf.Mine,
                  "work kind " + (kind ?? "none") + ", work " + shown.ToString("F2") + ", job " + (miner.CurJobDef != null ? miner.CurJobDef.defName : "none"));
            // Up to a strike (the count runs out and starts again), then one whole stroke in eighths.
            int last = until(), period = 0;
            for (int i = 0; i < 1200 && period == 0; i++)
            {
                yield return Ticks(1, "mine", miner);
                int now = until();
                if (now > last)
                {
                    period = now + 1;
                }
                last = now;
            }
            Check("the game strikes the rock", period > 0, "ticksToPickHit " + last);
            if (period > 0)
            {
                Note("strikes every " + period + " ticks; pictures at eighths of the stroke after one, `hit` on the strike");
                int step = Mathf.Max(1, period / 8);
                for (int at = step; at <= period; at += step)
                {
                    yield return Ticks(step, "mine", miner);
                    yield return Shot(until() > period - step ? "hit" : "t" + at);
                }
                // And on the very tick of the next strike, where the point should be in the rock's face.
                last = until();
                for (int i = 0; i < period + 5; i++)
                {
                    yield return Ticks(1, "mine", miner);
                    int now = until();
                    if (now > last)
                    {
                        yield return Shot("strike");
                        break;
                    }
                    last = now;
                    if (now == 2)
                    {
                        yield return Shot("strike_less2");
                    }
                }
            }
            if (video)
            {
                yield return Ticks(600, "mine", miner);   // (more strokes to watch)
            }
            miner.jobs.EndCurrentJob(JobCondition.InterruptForced);
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: the pick held ready over the right shoulder (shifting a little, not frozen) between strokes, wound up, swung down fast into the rock's face ahead, the point going in on `hit` (the strike's sound and flash), then brought back up to the ready hold; the ready hold and the stroke blending without a jump; facing the rock at the blow; both hands round the handle; the pick clear of the head.");
        }

        // The other tool strokes from Maru's tracker takes (walk.TOOL_TAKES): a colonist felling a grown oak in the next
        // cell (CutPlant: the axe) and one sowing potatoes in a growing zone (Sow: the spade's dig), each checked for its work
        // kind and pictured through a few strokes.
        private static IEnumerator ToolsTest()
        {
            ThingDef oak = DefDatabase<ThingDef>.GetNamedSilentFail("Plant_TreeOak");
            ThingDef potato = DefDatabase<ThingDef>.GetNamedSilentFail("Plant_Potato");
            if (oak == null || potato == null)
            {
                Check("tools", false, "no Plant_TreeOak or Plant_Potato");
                yield break;
            }
            ClearPatch();
            Plant tree = (Plant)Spawn(ThingMaker.MakeThing(oak), middle + IntVec3.North);
            tree.Growth = 1f;
            Pawn feller = NewPawn(middle, null);
            HoldOthersAway(feller);
            Job chop = JobMaker.MakeJob(JobDefOf.CutPlant, tree);
            chop.playerForced = true;
            feller.jobs.StartJob(chop, JobCondition.InterruptForced);
            Look(feller, 270f);
            lookDistance = 4f;
            lookHeight = 0.5f;
            string kind = null;
            int steps = video ? 50 : 12;   // (in a video about 8 s of chopping to watch)
            for (int i = 0; i < steps; i++)
            {
                yield return Ticks(10, "chop", feller);
                string k = Field<string>(feller, "workKind");
                if (k != null && Field<float>(feller, "work") > 0.5f)
                {
                    kind = k;
                }
                if (i >= 6)
                {
                    yield return Shot("chop_" + i);
                }
            }
            Check("felling with the axe", kind == "axe", "work kind " + (kind ?? "none") + ", job " + (feller.CurJobDef != null ? feller.CurJobDef.defName : "none"));
            feller.jobs.EndCurrentJob(JobCondition.InterruptForced);
            feller.DeSpawn();
            if (!tree.Destroyed)
            {
                tree.Destroy();
            }

            ClearPatch();
            IntVec3 cell = middle + IntVec3.North;
            // A row of five cells, so a video can watch it sow one after another (each takes the game a couple of seconds).
            List<IntVec3> row = new List<IntVec3>();
            for (int dx = -2; dx <= 2; dx++)
            {
                row.Add(cell + new IntVec3(dx, 0, 0));
            }
            Zone_Growing zone = new Zone_Growing(map.zoneManager);
            map.zoneManager.RegisterZone(zone);
            foreach (IntVec3 c in row)
            {
                floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                map.terrainGrid.SetTerrain(c, TerrainDefOf.Soil);
                zone.AddCell(c);
            }
            zone.SetPlantDefToGrow(potato);
            Pawn sower = NewPawn(middle, null);
            HoldOthersAway(sower);
            sower.skills.GetSkill(SkillDefOf.Plants).Level = 10;
            Job sow = JobMaker.MakeJob(JobDefOf.Sow, cell);
            sow.plantDefToSow = potato;
            sow.playerForced = true;
            sower.jobs.StartJob(sow, JobCondition.InterruptForced);
            Look(sower, 270f);
            kind = null;
            for (int i = 0; i < steps; i++)
            {
                if (sower.CurJobDef != JobDefOf.Sow)
                {
                    IntVec3 next = row.Find(c => c.GetPlant(map) == null);
                    if (next.IsValid && next != IntVec3.Zero)
                    {
                        Job again = JobMaker.MakeJob(JobDefOf.Sow, next);
                        again.plantDefToSow = potato;
                        again.playerForced = true;
                        sower.jobs.StartJob(again, JobCondition.InterruptForced);
                    }
                }
                yield return Ticks(10, "sow", sower);
                string k = Field<string>(sower, "workKind");
                if (k != null && Field<float>(sower, "work") > 0.5f)
                {
                    kind = k;
                }
                if (i >= 6)
                {
                    yield return Shot("sow_" + i);
                }
            }
            Check("sowing with the spade", kind == "dig", "work kind " + (kind ?? "none") + ", job " + (sower.CurJobDef != null ? sower.CurJobDef.defName : "none"));
            sower.jobs.EndCurrentJob(JobCondition.InterruptForced);
            zone.Delete();
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: the axe swung over the right shoulder and level into the trunk ahead at about waist height; the spade driven into the ground ahead, levered, lifted out in front and let down again, the right hand at its top; both hands round each handle, the right above, the thumbs toward the head.");
        }

        // A child with each cat tail gene knelt stooped over its chalk drawing (the pluck kneel, bent forward from the hips),
        // seen from behind and the side, to see the tail stays on the skin over the tailbone (CatTail.cs, OnSkin).
        private static IEnumerator TailTest()
        {
            JobDef draw = DefDatabase<JobDef>.GetNamedSilentFail("Floordrawing");
            if (draw == null || !ModsConfig.BiotechActive)
            {
                Check("tail", false, "no Floordrawing job (Biotech off?)");
                yield break;
            }
            foreach (string geneName in new[] { "Tail_Furry", "Tail_Smooth" })
            {
                GeneDef gene = DefDatabase<GeneDef>.GetNamedSilentFail(geneName);
                if (gene == null)
                {
                    Note(geneName + ": skipped, no such gene");
                    continue;
                }
                ClearPatch();
                IntVec3 from = middle, on = middle + IntVec3.South;
                Pawn child = NewChild(from + new IntVec3(-1, 0, 1));
                child.genes.AddGene(gene, true);
                child.apparel.DestroyAll();   // bare, so the root shows
                Job job = JobMaker.MakeJob(draw, from, on);
                job.playerForced = true;
                KeepDrawing(child);
                child.jobs.StartJob(job, JobCondition.InterruptForced);
                Look(child, 150f);
                lookDistance = 1.6f;
                lookHeight = 0.25f;
                lookPitch = 15f;
                SkinnedFigure.TailRootGap = 0f;
                for (int i = 0; i < 24; i++)
                {
                    KeepDrawing(child);
                    yield return Ticks(15, "tail_" + geneName, child);
                    if (i % 8 == 7)
                    {
                        yield return Shot(geneName + "_t" + (i + 1) * 15);
                    }
                }
                Note(geneName + ": the root moved onto the skin by at most " + SkinnedFigure.TailRootGap.ToString("F3") + " model units");
                Check(geneName + ": knelt drawing", Field<string>(child, "workKind") == "chalk", "work kind " + (Field<string>(child, "workKind") ?? "none"));
                if (child.jobs != null)
                {
                    child.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
                child.Destroy();
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: the tail's root on the skin over the tailbone in every picture, no gap between it and the body as the child stoops.");
        }

        // Kept from ending the floordrawing: the learning need kept low (the job ends once it is met) and the basic needs full
        // (FailOnChildLearningConditions ends it when one will soon come up).
        private static void KeepDrawing(Pawn child)
        {
            if (child.needs.learning != null)
            {
                child.needs.learning.CurLevel = 0.1f;
            }
            if (child.needs.food != null)
            {
                child.needs.food.CurLevel = child.needs.food.MaxLevel;
            }
            if (child.needs.rest != null)
            {
                child.needs.rest.CurLevel = 1f;
            }
            if (child.needs.joy != null)
            {
                child.needs.joy.CurLevel = 1f;
            }
        }

        // Kept from ending the lesson for a need (the game ends it when a basic need comes up, or the child has learnt enough).
        private static void KeepLearning(Pawn teacher, Pawn pupil)
        {
            foreach (Pawn p in new[] { teacher, pupil })
            {
                if (p.needs.food != null)
                {
                    p.needs.food.CurLevel = p.needs.food.MaxLevel;
                }
                if (p.needs.rest != null)
                {
                    p.needs.rest.CurLevel = 1f;
                }
            }
            if (pupil.needs.learning != null)
            {
                pupil.needs.learning.CurLevel = 0f;
            }
        }

        // A new colonist child (about nine) standing at a cell.
        private static Pawn NewChild(IntVec3 at)
        {
            PawnGenerationRequest request = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                fixedBiologicalAge: 9f, fixedChronologicalAge: 9f, developmentalStages: DevelopmentalStage.Child);
            Pawn pawn = PawnGenerator.GeneratePawn(request);
            pawn.equipment.DestroyAllEquipment();
            Spawn(pawn, at);
            pawn.Rotation = Rot4.North;
            return pawn;
        }

        // Playing music: the piano and harpsichord (at the keys), the harp and the drum, stood at each and sat on a chair
        // put at it, each drawn stepped up to the instrument (WalkFigures.InstrumentCloser).
        private static IEnumerator MusicTest()
        {
            JobDef play = DefDatabase<JobDef>.GetNamedSilentFail("Play_MusicalInstrument");
            string[] instruments = { "Piano", "Harpsichord", "Harp", "Drum" };
            string[] wantKind = { "piano", "piano", "harp", "drum" };
            for (int n = 0; n < instruments.Length; n++)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(instruments[n]);
                if (play == null || def == null)
                {
                    Check(instruments[n], false, play == null ? "no Play_MusicalInstrument job" : "no such def (DLC off?)");
                    continue;
                }
                foreach (string where in new[] { "standing", "seated" })
                {
                    ClearPatch();
                    Thing instrument = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                    instrument.SetFaction(Faction.OfPlayer);
                    instrument = Spawn(instrument, middle, Rot4.South);
                    IntVec3 cell = instrument.InteractionCell;
                    Pawn pawn = NewPawn(cell, null);
                    if (pawn.needs.joy != null)
                    {
                        pawn.needs.joy.CurLevel = 0f;
                    }
                    Job job = JobMaker.MakeJob(play, instrument, cell);
                    if (where == "seated")
                    {
                        Thing chair = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                        chair.SetFaction(Faction.OfPlayer);
                        // (facing the instrument: the keyboards' cell is north of them, the harp's and drum's south)
                        Spawn(chair, cell, cell.z > middle.z ? Rot4.South : Rot4.North);
                    }
                    job.playerForced = true;
                    job.ignoreJoyTimeAssignment = true;
                    pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                    Look(pawn, cell.z > middle.z ? 150f : 330f);
                    yield return WaitReal(3f);
                    string want = wantKind[n] + (where == "seated" ? "_sit" : "");
                    string kind = null;
                    float shown = 0f;
                    for (int i = 0; i < 12; i++)
                    {
                        yield return Ticks(15, "music_" + instruments[n] + "_" + where, pawn);
                        string k = Field<string>(pawn, "workKind");
                        if (k != null && Field<float>(pawn, "work") > 0.5f)
                        {
                            kind = k;
                        }
                        shown = Mathf.Max(shown, Field<float>(pawn, "shownWork"));
                        if (i % 6 == 5)
                        {
                            yield return Shot(instruments[n] + "_" + where + "_t" + (i + 1) * 15);
                        }
                    }
                    Check(instruments[n] + " " + where + ": " + want, kind == want && shown > 0.5f, "work kind " + (kind ?? "none") + ", shown " + shown.ToString("F2"));
                    if (pawn.jobs != null)
                    {
                        pawn.jobs.EndCurrentJob(JobCondition.InterruptForced);
                    }
                }
            }
            Note("Look: stepped up to each instrument, the hands on the keys, the palms toward the harp's strings, beating the drum's head; seated on the chair, leant in.");
        }

        // Chosen clips (M3AT_CLIPS, comma separated; by default ones whose arms roll a lot: work_pickaxe, work_axe, read,
        // eat_sit, dress_coat, the strikes and throw) played on one pawn stood in one place under one close camera, one video
        // each (clips_<clip>.mp4), to compare two model folders (M3AT_MODELS) run for run: each eased in, played through
        // twice from its start, eased out, by the talk hook (TalkTestPawn/TalkTestClip). Laid on as talk is, from the
        // waist up over the idle. A clip not on the clock (a strike, a draw) is played over M3AT_CLIP_SECONDS (1.5).
        // M3AT_CLIP_YAW turns the camera round the pawn (degrees, default 35: its right side, a little in front).
        private static IEnumerator ClipsTest()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle, null);
            // M3AT_CLIP_WEAR: apparel defNames put on over what the pawn came with (a garment's sleeves through the clips).
            string wear = LaunchEnv.Get("M3AT_CLIP_WEAR");
            if (!string.IsNullOrEmpty(wear) && pawn.apparel != null)
            {
                foreach (string name in wear.Split(new[] { ' ', ',' }, System.StringSplitOptions.RemoveEmptyEntries))
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def == null || !def.IsApparel)
                    {
                        Note("M3AT_CLIP_WEAR: no apparel " + name);
                        continue;
                    }
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
            }
            Hold(pawn);
            HoldOthersAway(pawn);
            pawn.Rotation = Rot4.South;
            float yaw;
            if (!float.TryParse(LaunchEnv.Get("M3AT_CLIP_YAW") ?? "35", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out yaw))
            {
                yaw = 35f;
            }
            float slow;
            if (!float.TryParse(LaunchEnv.Get("M3AT_CLIP_SECONDS") ?? "1.5", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out slow))
            {
                slow = 1.5f;
            }
            Look(pawn, yaw);
            lookAt = pawn.DrawPos;
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight;
            lookPitch = 15f;
            lookDistance = 2.6f;
            lookHeight = 0.6f;
            yield return WaitReal(3f);
            string list = LaunchEnv.Get("M3AT_CLIPS") ?? "work_pickaxe,work_axe,read,eat_sit,dress_coat,melee_1h,melee_2h_MeleeWeapon_LongSword,throw_R,draw_hip_L_handgun";
            int played = 0;
            foreach (string raw in list.Split(','))
            {
                string clip = raw.Trim();
                if (clip.Length == 0)
                {
                    continue;
                }
                if (!WalkFigures.AutoHas(clip))
                {
                    Note("no clip " + clip);
                    continue;
                }
                float seconds = WalkFigures.AutoClipSeconds(clip);
                float played_s = seconds > 0f ? seconds : slow;
                StopRenderer();
                StartRecording("clips_" + clip.Replace('~', '-'));
                WalkFigures.TalkTestPawn = pawn.thingIDNumber;
                WalkFigures.TalkTestClip = clip;
                WalkFigures.TalkTestSeconds = seconds > 0f ? 0f : slow;
                WalkFigures.AutoTalkAfresh(pawn);
                int clipTicks = Mathf.RoundToInt(played_s * 2f * 60f);
                SkinnedFigure.StyleArmsMostFace[0] = SkinnedFigure.StyleArmsMostFace[1] = -1f;
                SkinnedFigure.StyleArmsNearest[0] = SkinnedFigure.StyleArmsNearest[1] = 9f;
                SkinnedFigure.StyleArmsTrace = LaunchEnv.Get("M3AT_STYLE_TRACE") == "1" ? new List<string>() : null;
                SkinnedFigure.StyleArmsTraceId = pawn.thingIDNumber;
                yield return Ticks(clipTicks * 3 / 8, "clip_" + clip, pawn);
                if (SkinnedFigure.StyleArmsProbe != null)
                {
                    Note("style arms in " + clip + " (3/8 through): " + SkinnedFigure.StyleArmsProbe);   // a body style's (StyleArms.cs)
                }
                yield return Ticks(clipTicks - clipTicks * 3 / 8, "clip_" + clip, pawn);
                if (SkinnedFigure.StyleArmsTrace != null)
                {
                    File.WriteAllLines(Path.Combine(outDir, "style_trace_" + clip + ".txt"), SkinnedFigure.StyleArmsTrace);
                    SkinnedFigure.StyleArmsTrace = null;
                }
                if (SkinnedFigure.StyleArmsMostFace[0] >= 0f)
                {
                    Note("style arms in " + clip + ", strongest face weight: L " + SkinnedFigure.StyleArmsMost[0] + "; R " + SkinnedFigure.StyleArmsMost[1]
                         + "; nearest a chibi hand came to its head: L " + SkinnedFigure.StyleArmsNearest[0].ToString("0.000") + ", R " + SkinnedFigure.StyleArmsNearest[1].ToString("0.000") + " head heights");
                }
                WalkFigures.TalkTestClip = null;
                WalkFigures.TalkTestSeconds = 0f;
                yield return Ticks(45, "clip_" + clip + "_after", pawn);
                Note("clips_" + clip.Replace('~', '-') + ".mp4: " + clip + ", " + played_s.ToString("F2") + " s a play, played twice" + (seconds > 0f ? "" : " (not on the clock)"));
                played++;
            }
            WalkFigures.TalkTestPawn = -1;
            lookPitch = pitchWas;
            lookDistance = distanceWas;
            lookHeight = heightWas;
            Check("clips: played", played > 0, played + " clips");
            Note("Look: the same pawn and camera for each clip; run once per M3AT_MODELS folder to compare.");
        }

        // Drunk: a pawn given AlcoholHigh as hammered swaying standing, then weaving as it walks off (DrunkOf, Ease.drunk,
        // Ease.weave).
        // Each talk variant (talk, talk~2, ...) played on the same pawn stood in the same place under the same camera, one
        // video each (talkvariants_1.mp4 ...), to compare them: eased in from standing, played through twice from its start,
        // eased out (WalkFigures.TalkTestPawn/TalkTestClip in place of a job that talks).
        private static IEnumerator TalkVariantsTest()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle, null);
            Hold(pawn);
            HoldOthersAway(pawn);
            pawn.Rotation = Rot4.South;
            Look(pawn, 25f);
            lookAt = pawn.DrawPos;
            // (close, the whole figure in the frame, a little above its middle, looking down a little)
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight;
            lookPitch = 20f;
            lookDistance = 3.2f;
            lookHeight = 0.6f;
            yield return WaitReal(3f);
            int played = 0;
            for (int n = 1; n <= 9; n++)
            {
                string clip = n == 1 ? "talk" : "talk~" + n;
                if (!WalkFigures.AutoHas(clip))
                {
                    break;
                }
                float seconds = WalkFigures.AutoClipSeconds(clip);
                StopRenderer();
                StartRecording("talkvariants_" + n);
                WalkFigures.TalkTestPawn = pawn.thingIDNumber;
                WalkFigures.TalkTestClip = clip;
                WalkFigures.AutoTalkAfresh(pawn);
                yield return Ticks(Mathf.RoundToInt(seconds * 2f * 60f), "talk_" + clip, pawn);
                WalkFigures.TalkTestClip = null;
                yield return Ticks(60, "talk_" + clip + "_after", pawn);
                Note("talkvariants_" + n + ".mp4: " + clip + ", " + seconds.ToString("F2") + " s a loop, played twice");
                played++;
            }
            WalkFigures.TalkTestPawn = -1;
            lookPitch = pitchWas;
            lookDistance = distanceWas;
            lookHeight = heightWas;
            Check("talk variants: played", played >= 2, played + " variants");
            Note("Look: each the same pawn and camera; compare the hands, the trunk and the head.");
        }

        // The free hands kept out of holstered weapons (HandsClear.cs): a pawn in a duster with an autopistol (on the hip)
        // and a knife and grenades in its inventory, standing at ease, close on its hips from each side and the front. Run
        // with M3AT_HANDCLEAR=1 to have the hands kept clear (off by default).
        private static IEnumerator HandHolsterTest()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle, "Gun_Autopistol");
            Hold(pawn);
            ThingDef duster = ThingDef.Named("Apparel_Duster");
            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(duster, GenStuff.DefaultStuffFor(duster)), false);
            pawn.inventory.innerContainer.TryAdd(ThingMaker.MakeThing(ThingDef.Named("MeleeWeapon_Knife"), ThingDefOf.Steel));
            pawn.inventory.innerContainer.TryAdd(ThingMaker.MakeThing(ThingDef.Named("Weapon_GrenadeFrag")));
            lookAt = pawn.DrawPos;
            yield return Ticks(60, "handholster", pawn);
            yield return WaitReal(1f);
            float most = 0f;
            try
            {
                lookPitch = 15f;
                lookDistance = 2.2f;
                lookHeight = 0.45f;
                foreach (float yaw in new[] { 0f, 90f, 180f, 270f })
                {
                    lookYaw = yaw;
                    for (int i = 0; i < 3; i++)
                    {
                        yield return Ticks(40, "handholster", pawn);
                        most = Mathf.Max(most, Field<Vector3>(pawn, "clearR").magnitude, Field<Vector3>(pawn, "clearL").magnitude);
                    }
                    yield return Shot("hips_" + (int)yaw);
                }
            }
            finally
            {
                lookPitch = LookPitch;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
            }
            Note("handholster: a wrist moved out of a holstered weapon by up to " + most.ToString("F3") + " model units");
            Note("Look: hips_*: neither hand through the pistol on the hip or the knife or grenades; the hands hanging naturally just clear of them.");
        }

        // Drawing from the holster and putting away (StepDraw, DrawWeapon): a rifle, a pistol, a longsword and a knife,
        // drafted and undrafted at normal speed. Each tick notes where each weapon is drawn (Ease.heldAt) and how far into
        // its draw it is, and the run notes each weapon's path against the straight line from slot to hand, and its biggest
        // jump in a tick, so a weapon swinging about on the way shows as a long path.
        // packs (drawpacks): a bow on the back, then a bow, a rifle and a longsword down the sides of a pack, worn with Combat
        // Extended's backpack and a jump pack (WalkFigures.OnPackSides), the take draws of 2026-12-13; wants Combat Extended.
        private static IEnumerator DrawHolsterTest(bool packs)
        {
            ClearPatch();
            string[] guns = packs ? new[] { "Bow_Recurve", "Bow_Recurve", "Gun_AssaultRifle", "MeleeWeapon_LongSword" }
                : new[] { "Gun_AssaultRifle", "Gun_Autopistol", "MeleeWeapon_LongSword", "MeleeWeapon_Knife" };
            if (packs && DefDatabase<ThingDef>.GetNamedSilentFail("CE_Apparel_Backpack") == null)
            {
                Note("drawpacks: Combat Extended's backpack isn't loaded, so nothing goes on a pack's sides; skipped");
                yield break;
            }
            Pawn[] pawns = new Pawn[guns.Length];
            Rand.PushState(20261205);
            try
            {
                for (int k = 0; k < pawns.Length; k++)
                {
                    pawns[k] = NewPawn(middle + IntVec3.East * (2 * k - pawns.Length + 1), guns[k]);
                    for (int w = 0; packs && k > 0 && w < 2; w++)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(w == 0 ? "CE_Apparel_Backpack" : "Apparel_PackJump");
                        if (def != null)
                        {
                            pawns[k].apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
                        }
                    }
                    Hold(pawns[k]);
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns);
            lookAt = Centre(pawns);
            lookDistance = 6f;
            lookHeight = 0.6f;
            lookPitch = 15f;
            try
            {
                // (M3AT_DRAWHOLSTER_MODES: also with the arm corrections off, "noout,noclear,none", to tell which shakes it)
                string modes = "all," + (LaunchEnv.Get("M3AT_DRAWHOLSTER_MODES") ?? "");
                foreach (string mode in modes.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    float yaw = packs ? 150f : 0f;   // (the pack draws from behind)
                    lookYaw = yaw;
                    WalkFigures.ArmsOutOn = mode != "noout" && mode != "none";
                    WalkFigures.ArmsClearOn = mode != "noclear" && mode != "none";
                    yield return Ticks(30, "drawholster", pawns[0]);
                    foreach (bool draft in new[] { true, false })
                    {
                        string run = (draft ? "draw_" : "holster_") + mode;
                        List<Vector3>[] paths = new List<Vector3>[pawns.Length];
                        List<string>[] lines = new List<string>[pawns.Length];
                        for (int k = 0; k < pawns.Length; k++)
                        {
                            paths[k] = new List<Vector3>();
                            lines[k] = new List<string>();
                            pawns[k].drafter.Drafted = draft;
                            pawns[k].Rotation = Rot4.South;
                            if (!draft)
                            {
                                Hold(pawns[k]);
                            }
                        }
                        yield return Unpaused(pawns[0], () =>
                        {
                            for (int k = 0; k < pawns.Length; k++)
                            {
                                float at = Field<float>(pawns[k], "drawAt");
                                if (at >= 0f)
                                {
                                    Vector3 held = Field<Vector3>(pawns[k], "heldAt");
                                    paths[k].Add(held);
                                    lines[k].Add(at.ToString("F2") + " " + held.ToString("F3"));
                                }
                            }
                            return false;
                        }, 2.5f);
                        for (int k = 0; k < pawns.Length; k++)
                        {
                            List<Vector3> p = paths[k];
                            float length = 0f, jump = 0f;
                            for (int i = 1; i < p.Count; i++)
                            {
                                length += (p[i] - p[i - 1]).magnitude;
                                jump = Mathf.Max(jump, (p[i] - p[i - 1]).magnitude);
                            }
                            float straight = p.Count > 1 ? (p[p.Count - 1] - p[0]).magnitude : 0f;
                            Note("drawholster " + run + " " + guns[k] + ": " + p.Count + " ticks drawing, path " + length.ToString("F3")
                                + " cells against " + straight.ToString("F3") + " straight, biggest jump " + jump.ToString("F3"));
                            Note("drawholster " + run + " " + guns[k] + " path: " + string.Join(" | ", lines[k]));
                        }
                        yield return Shot("drawholster_" + run);
                    }
                }
            }
            finally
            {
                lookPitch = LookPitch;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                WalkFigures.ArmsOutOn = true;
                WalkFigures.ArmsClearOn = true;
            }
            Note("Look: each weapon goes smoothly from its holster to the hands and back, without swinging about on the way.");
        }

        // Weapons following the pawn height option (WalkFigures.WeaponSizeOf): two drafted rifle holders, one drawn at 0.7
        // of its size, each with a knife and a pistol holstered, pictured at the standard pawn height and at 1.4 times it.
        private static IEnumerator WeaponPawnHeightTest()
        {
            ClearPatch();
            List<Pawn> pawns = new List<Pawn>();
            for (int i = 0; i < 2; i++)
            {
                Pawn pawn = NewPawn(middle + new IntVec3(i * 2 - 1, 0, 0), "Gun_AssaultRifle");
                Hold(pawn);
                pawn.inventory.innerContainer.TryAdd(ThingMaker.MakeThing(ThingDef.Named("MeleeWeapon_Knife"), ThingDefOf.Steel));
                pawn.inventory.innerContainer.TryAdd(ThingMaker.MakeThing(ThingDef.Named("Gun_Autopistol")));
                pawn.drafter.Drafted = true;
                pawns.Add(pawn);
            }
            WalkFigures.AutoSizes[pawns[1].thingIDNumber] = 0.7f;
            float heightWas = SettingsMod.Settings.pawnHeight;
            try
            {
                lookAt = (pawns[0].DrawPos + pawns[1].DrawPos) * 0.5f;
                lookPitch = 15f;
                lookDistance = 4.5f;
                lookHeight = 0.8f;
                foreach (string run in new[] { "standard", "tall" })
                {
                    SettingsMod.Settings.pawnHeight = run == "standard" ? -1f : WalkFigures.StandardHeight * 1.4f;
                    foreach (float yaw in new[] { 0f, 90f })
                    {
                        lookYaw = yaw;
                        yield return Ticks(60, "weaponpawnheight", pawns[0]);
                        yield return Shot("weaponpawnheight_" + run + "_" + (int)yaw);
                    }
                }
            }
            finally
            {
                SettingsMod.Settings.pawnHeight = heightWas;
                lookPitch = LookPitch;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                WalkFigures.AutoSizes.Remove(pawns[1].thingIDNumber);
            }
            Note("Look: in each picture both pawns' rifles, knives and pistols are the same size as each other. tall: the weapons 1.4 times standard's, in the same proportion to the pawns as in standard.");
        }

        // The dev menu's Weapon size lineup (WalkFigures.WeaponLineupAt): a row of drafted pawns per weapon type, pictured
        // from the front and from each side.
        private static IEnumerator WeaponLineupTest()
        {
            ClearPatch();
            List<Pawn> pawns = new List<Pawn>(WalkFigures.WeaponLineupAt(map, middle + new IntVec3(0, 0, -6)));
            spawned.AddRange(pawns.Cast<Thing>());
            Check("weaponlineup_pawns", pawns.Count >= 30, pawns.Count + " pawns");
            int ceGuns = 0, loaded = 0;
            foreach (Pawn pawn in pawns)
            {
                ThingWithComps gun = pawn.equipment.Primary;
                ThingComp ammo = gun?.AllComps.FirstOrDefault(c => c.GetType().Name == "CompAmmoUser");
                string mag = "";
                if (ammo != null && (bool)AccessTools.Property(ammo.GetType(), "UseAmmo").GetValue(ammo))
                {
                    int count = (int)AccessTools.Property(ammo.GetType(), "CurMagCount").GetValue(ammo);
                    int size = (int)AccessTools.Property(ammo.GetType(), "MagSize").GetValue(ammo);
                    ceGuns++;
                    loaded += count > 0 || size <= 0 ? 1 : 0;
                    mag = ", magazine " + count + "/" + size;
                }
                Note("weaponlineup: " + gun?.def.defName + " at " + (pawn.Position - middle) + mag + ", carrying "
                    + string.Join(", ", pawn.inventory.innerContainer.Select(t => t.def.defName + " x" + t.stackCount)));
            }
            if (ceGuns > 0)
            {
                Check("weaponlineup_ammo", loaded == ceGuns, loaded + " of " + ceGuns + " Combat Extended guns loaded");
            }
            try
            {
                // The whole lineup, then each row side on (the pawns face east), close enough to judge, from high enough
                // to see over the row in front.
                lookAt = middle.ToVector3Shifted() + new Vector3(0f, 0f, 8f);
                lookYaw = 0f;
                lookPitch = 40f;
                lookDistance = 24f;
                lookHeight = 0.6f;
                yield return Ticks(60, "weaponlineup", pawns[0]);
                yield return Shot("weaponlineup_all");
                lookPitch = 30f;
                lookDistance = 10f;
                foreach (IGrouping<int, Pawn> row in pawns.GroupBy(p => p.Position.z).OrderBy(g => g.Key))
                {
                    List<Pawn> across = row.OrderBy(p => p.Position.x).ToList();
                    Pawn mid = across[across.Count / 2];   // the camera follows the pawn it is given
                    yield return Ticks(20, "weaponlineup", mid);
                    yield return Shot("weaponlineup_" + WalkFigures.TypeOfForTest(mid.equipment.Primary.def));
                }
            }
            finally
            {
                lookPitch = LookPitch;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                WalkFigures.ClearWeaponLineup();
            }
            Note("Look: every row's weapons in proportion to the pawns and to each other; handguns in front, then the options' order.");
        }

        private static IEnumerator DrunkTest()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle + new IntVec3(-3, 0, 0), null);
            Hold(pawn);
            Look(pawn, 0f);
            yield return WaitReal(2f);
            Hediff high = pawn.health.AddHediff(DefDatabase<HediffDef>.GetNamed("AlcoholHigh"));
            high.Severity = 0.8f;
            float drunk = 0f;
            yield return Ticks(130, "drunk_stand", pawn);   // (looked at with the legs, every LimpCheck ticks)
            yield return WaitReal(5f);   // (the sway comes on over real time, DrunkEase)
            // A picture every quarter of the sway's loop (DRUNK_SECONDS, 4 s).
            for (int i = 0; i < 4; i++)
            {
                yield return Ticks(60, "drunk_stand", pawn);
                drunk = Mathf.Max(drunk, Field<float>(pawn, "drunk"));
                yield return Shot("drunk_stand_" + i);
            }
            Check("drunk: swaying", drunk > 0.9f, "drunk " + drunk.ToString("F2") + ", severity " + high.Severity.ToString("F2"));
            IntVec3 to = middle + new IntVec3(4, 0, 0);
            Job walk = JobMaker.MakeJob(JobDefOf.Goto, to);
            walk.playerForced = true;
            pawn.jobs.StartJob(walk, JobCondition.InterruptForced);
            Note("drunk: walking to " + to + ": job " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none") + ", moving "
                + pawn.pather.Moving + ", standable " + to.Standable(map));
            float weave = 0f;
            for (int i = 0; i < 24 && (i == 0 || pawn.pather.Moving); i++)
            {
                yield return Ticks(8, "drunk_walk", pawn);
                lookAt = pawn.DrawPos;
                weave = Mathf.Max(weave, Mathf.Abs(Field<float>(pawn, "weave")));
                if (i == 6 || i == 12)
                {
                    yield return Shot("drunk_walk_" + i);
                }
            }
            Check("drunk: weaving on the move", weave > 0.01f, "weave up to " + weave.ToString("F3") + " cells");
            Note("Look: drunk_stand_* leant to a side with the head lolling, the arms hanging; drunk_walk_* off its straight path.");
        }

        // A social fight between two armed colonists, one with a knife and one with a rifle (WalkFigures.SocialFighting):
        // the game fights it with the body's own verbs, so each should punch bare-handed, its weapon left where it is
        // carried, never shown in the hands or aimed (IsoRim takes the busy stance of a punch for aiming). Stepped a tick at
        // a time, with a picture at each pawn's first two blows.
        private static IEnumerator SocialFightTest()
        {
            ClearPatch();
            Pawn a = NewPawn(middle + new IntVec3(-1, 0, 0), "MeleeWeapon_Knife");
            Pawn b = NewPawn(middle + new IntVec3(0, 0, 0), "Gun_AssaultRifle");
            Hold(a);
            Hold(b);
            lookAt = (a.DrawPos + b.DrawPos) * 0.5f;
            lookYaw = 0f;
            yield return Ticks(30, "socialfight_before", a);
            yield return WaitReal(2f);
            yield return Shot("socialfight_before");
            a.interactions.StartSocialFight(b);
            Check("socialfight: started", a.MentalStateDef == MentalStateDefOf.SocialFighting && b.MentalStateDef == MentalStateDefOf.SocialFighting,
                "states " + (a.MentalStateDef != null ? a.MentalStateDef.defName : "none") + ", " + (b.MentalStateDef != null ? b.MentalStateDef.defName : "none"));
            Pawn[] both = { a, b };
            int[] blows = new int[2], shown = new int[2], aimed = new int[2], armedStance = new int[2], shots = new int[2];
            string[] clips = { "", "" };
            string[] lastClip = new string[2];
            for (int t = 0; t < 900 && (a.MentalStateDef == MentalStateDefOf.SocialFighting || b.MentalStateDef == MentalStateDefOf.SocialFighting); t++)
            {
                yield return Ticks(1, "socialfight", a);
                lookAt = (a.DrawPos + b.DrawPos) * 0.5f;
                bool picture = false;
                for (int i = 0; i < 2; i++)
                {
                    Pawn p = both[i];
                    if (!p.Spawned || p.Downed)
                    {
                        continue;
                    }
                    string clip = Field<string>(p, "strikeClip");
                    if (clip != null && clip != lastClip[i])
                    {
                        blows[i]++;
                        if (!clips[i].Contains(clip))
                        {
                            clips[i] += (clips[i].Length > 0 ? " " : "") + clip;
                        }
                    }
                    lastClip[i] = clip;
                    if (WalkFigures.AutoWeaponShows(p) || Field<bool>(p, "handHeld"))
                    {
                        shown[i]++;
                    }
                    if (Field<float>(p, "aim") > 0.01f)
                    {
                        aimed[i]++;
                    }
                    string stance = Field<string>(p, "stance");
                    if (clip != null && stance != null && !stance.Contains("unarmed"))
                    {
                        armedStance[i]++;
                    }
                    if (clip != null && Field<float>(p, "strikePhase") > 0.3f && shots[i] < 2 && blows[i] > shots[i])
                    {
                        picture = true;
                        shots[i]++;
                    }
                }
                if (picture)
                {
                    yield return Shot("socialfight_blow_" + (shots[0] + shots[1]));
                }
            }
            for (int i = 0; i < 2; i++)
            {
                string who = i == 0 ? "knife" : "rifle";
                Check("socialfight (" + who + "): threw blows", blows[i] > 0, blows[i] + " blows: " + (clips[i].Length > 0 ? clips[i] : "none"));
                Check("socialfight (" + who + "): bare-handed blows", clips[i].Length > 0 && !clips[i].Replace("melee_fist", "").Contains("melee_"), clips[i]);
                Check("socialfight (" + who + "): weapon never in the hands", shown[i] == 0, shown[i] + " ticks shown");
                Check("socialfight (" + who + "): never aimed", aimed[i] == 0, aimed[i] + " ticks aimed");
                Check("socialfight (" + who + "): unarmed stance in blows", armedStance[i] == 0, armedStance[i] + " ticks in an armed stance");
            }
            yield return Ticks(60, "socialfight_after", a);
            yield return Shot("socialfight_after");
            Note("Look: socialfight_blow_* fists up, no knife or rifle in the hands (each on its holster); _before and _after the same.");
        }

        // Melee blows wound up ahead of the hit (WalkFigures.MeleeOf): a colonist with a longsword, then one bare-handed,
        // ordered to hit a granite wall (it never falls, flees or hits back) for a while, stepped a tick at a time. On the
        // tick each blow lands (its cool-down starts) the drawn blow should be at the hit (StrikeHit, 0.5), and the tick
        // before nearly there; only the first of each run, with nothing to foresee it by, is caught up from the guard.
        // Each blow's foreseen landing tick against the real one, and its clip, go in the report.
        // A meleetiming camera setting from the launch settings (MeleeTimingTest), else the view's own.
        private static float MeleeView(string name, float own)
        {
            float v;
            return float.TryParse(LaunchEnv.Get(name) ?? "", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out v) ? v : own;
        }

        private static IEnumerator MeleeTimingTest()
        {
            ClearPatch();
            PutOutSmoke(60);
            ClearRock(8);
            // M3AT_MELEE_WEAPONS: the weapons swung, comma separated defNames ("fists" bare-handed), in place of the
            // longsword and fists.
            string[] weapons = (LaunchEnv.Get("M3AT_MELEE_WEAPONS") ?? "MeleeWeapon_LongSword,fists").Split(',');
            for (int run = 0; run < weapons.Length; run++)
            {
                weapons[run] = weapons[run].Trim() == "fists" ? null : weapons[run].Trim();
                string name = weapons[run] ?? "fists";
                Pawn pawn = NewPawn(middle + new IntVec3(-1, 0, 0), weapons[run]);
                pawn.skills.GetSkill(SkillDefOf.Melee).Level = 10;
                // Something low to hit, so the swing shows over it (a granite wall hid most of it): sandbags, which like
                // the wall never fall, flee or hit back; M3AT_MELEE_TARGET names another building (Wall for the old one).
                // M3AT_MELEE_DOWN=1: a person lying downed (anaesthetised, its wounds taken off each tick) in place of the
                // sandbags, for the blows at a body on the ground (melee_down_*, LowBlows; 2026-12-07).
                bool down = LaunchEnv.Get("M3AT_MELEE_DOWN") == "1";
                Thing wall;
                if (down)
                {
                    Pawn lying = NewPawn(middle, null);
                    Faction enemy = Find.FactionManager.RandomEnemyFaction(false, false, true);
                    if (enemy != null)
                    {
                        lying.SetFaction(enemy);   // (an own colonist lying down isn't attacked: the job ends at once)
                    }
                    lying.health.AddHediff(HediffDefOf.Anesthetic);
                    wall = lying;
                }
                else
                {
                    ThingDef targetDef = DefDatabase<ThingDef>.GetNamedSilentFail(LaunchEnv.Get("M3AT_MELEE_TARGET") ?? "Sandbags") ?? ThingDefOf.Wall;
                    wall = ThingMaker.MakeThing(targetDef, targetDef.MadeFromStuff ? (targetDef == ThingDefOf.Wall ? ThingDefOf.BlocksGranite : GenStuff.DefaultStuffFor(targetDef)) : null);
                    wall.SetFaction(Faction.OfPlayer);
                    wall = Spawn(wall, middle + new IntVec3(0, 0, 0));
                }
                Hold(pawn);
                // M3AT_MELEE_YAW turns the camera round the pawn (degrees, default 0: from the south, the pawn's right
                // side); M3AT_MELEE_CLOSE=1 brings it in to the clips test's close view, to judge the swing itself.
                float meleeYaw;
                if (!float.TryParse(LaunchEnv.Get("M3AT_MELEE_YAW") ?? "0", System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out meleeYaw))
                {
                    meleeYaw = 0f;
                }
                Look(pawn, meleeYaw);
                if (LaunchEnv.Get("M3AT_MELEE_CLOSE") == "1")
                {
                    lookPitch = 15f;
                    lookDistance = 2.6f;
                    lookHeight = 0.6f;
                }
                // Closer still, to judge the hands on the weapon (2026-12-09): M3AT_MELEE_DISTANCE (cells from the pawn),
                // M3AT_MELEE_HEIGHT (cells up it looks at) and M3AT_MELEE_PITCH (degrees down), each in place of the
                // view's own; e.g. 1.1, 0.5 and 5 frames a grown pawn's hands at the guard side on.
                lookDistance = MeleeView("M3AT_MELEE_DISTANCE", lookDistance);
                lookHeight = MeleeView("M3AT_MELEE_HEIGHT", lookHeight);
                lookPitch = MeleeView("M3AT_MELEE_PITCH", lookPitch);
                yield return Ticks(30, "meleetiming_" + name, pawn);
                Job job = JobMaker.MakeJob(JobDefOf.AttackMelee, wall);
                job.playerForced = true;
                job.expiryInterval = 100000;
                job.killIncappedTarget = down;   // (else the job ends at once on a target already down)
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                int landed = 0, onTime = 0, foreseen = 0, pictures = 0;
                int lastDealt = -1, windLand = -1;
                float before = 0f;
                StringBuilder seen = new StringBuilder();
                for (int t = 0; t < 900 && landed < 8; t++)
                {
                    yield return Ticks(1, "meleetiming_" + name, pawn);
                    if (wall.Destroyed)
                    {
                        break;
                    }
                    if (wall is Pawn hurt)
                    {
                        foreach (Hediff h in hurt.health.hediffSet.hediffs.Where(x => x is Hediff_Injury || x is Hediff_MissingPart).ToList())
                        {
                            hurt.health.RemoveHediff(h);
                        }
                    }
                    else
                    {
                        wall.HitPoints = wall.MaxHitPoints;
                    }
                    int now = Find.TickManager.TicksGame;
                    float phase;
                    string clip = WalkFigures.AutoStrike(pawn, out phase);
                    Stance_Cooldown cooldown = pawn.stances.curStance as Stance_Cooldown;
                    if (cooldown != null && cooldown.verb != null && cooldown.verb.IsMeleeAttack && cooldown.startedTick != lastDealt)
                    {
                        lastDealt = cooldown.startedTick;
                        landed++;
                        bool hit = clip != null && Mathf.Abs(phase - 0.5f) < 0.03f;
                        onTime += landed > 1 && hit ? 1 : 0;
                        foreseen += landed > 1 && windLand == cooldown.startedTick ? 1 : 0;
                        seen.Append(" #" + landed + " at " + cooldown.startedTick + " (foreseen " + windLand + ") " + (clip ?? "none")
                            + " " + before.ToString("F2") + "->" + phase.ToString("F2") + " [" + cooldown.verb.maneuver?.defName + "];");
                        if (pictures < 2 && landed > 1)
                        {
                            pictures++;
                            yield return Shot("meleetiming_" + name + "_hit" + pictures);
                        }
                    }
                    else if (clip != null && pictures < 2 && landed > 1 && Mathf.Abs(phase - 0.2f) < 0.03f)
                    {
                        yield return Shot("meleetiming_" + name + "_wound" + (pictures + 1));   // (wound up, a few ticks before the hit)
                    }
                    before = clip != null ? phase : 0f;
                    windLand = WalkFigures.AutoWindLand(pawn);
                    if (landed == 2 && LaunchEnv.Get("M3AT_MELEE_FISTS") == "1")
                    {
                        // Where the fists are on the weapon each tick of the second blow (2026-12-08: the weapon sat off the hands, toward the body, in blows).
                        Note("meleetiming (" + name + ") fists t" + t + " " + (clip ?? "-") + "@" + phase.ToString("F2") + ": "
                            + (WalkFigures.AutoFistArt.TryGetValue(pawn.thingIDNumber, out string fa) ? fa : "-"));
                    }
                    if ((down || LaunchEnv.Get("M3AT_MELEE_WHY") == "1") && landed == 2 && (t % 10 == 0 || LaunchEnv.Get("M3AT_MELEE_WHY") == "1" && t >= 85))
                    {
                        Note("meleetiming (" + name + ") wind t" + t + ": " + WalkFigures.AutoWindWhy(pawn));
                    }
                }
                Note("meleetiming (" + name + "):" + seen);
                Check("meleetiming (" + name + "): blows landed", landed >= 4, landed + " blows");
                Check("meleetiming (" + name + "): blows after the first drawn at the hit on the tick they land", landed > 1 && onTime >= (landed - 1) * 0.8f, onTime + " of " + (landed - 1));
                Check("meleetiming (" + name + "): landing tick foreseen", landed > 1 && foreseen >= (landed - 1) * 0.8f, foreseen + " of " + (landed - 1));
                pawn.Destroy();
                wall.Destroy();
            }
            lookPitch = LookPitch;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: meleetiming_*_wound* the weapon or fist drawn back, part way into the swing; _hit* the blade or fist at the wall, on the tick the game deals the blow.");
        }

        // Combat Extended's shields (Shields.cs): each worn by a colonist with an autopistol, carried on the back undrafted,
        // then drafted, taken off the back into the guard by its shield_draw clip, and undrafted, put back. The clip runs on
        // frame time times the game's speed (StepShield), none while stepped paused, so it is played at normal speed and
        // stopped part way for pictures: as the hand reaches the edge (SHIELD_GRAB, about 0.4) and as it comes round.
        private static IEnumerator ShieldTest()
        {
            ClearPatch();
            string[] shields = { "CE_Apparel_MeleeShield", "CE_Apparel_BallisticShield" };
            int x = -3;
            foreach (string defName in shields)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                string name = defName.Substring("CE_Apparel_".Length);
                if (def == null)
                {
                    Note("shields: no " + defName + " (Combat Extended not active?), left out");
                    continue;
                }
                Pawn pawn = NewPawn(middle + new IntVec3(x, 0, 0), "Gun_Autopistol");
                x += 3;
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                Hold(pawn);
                Look(pawn, 0f);
                yield return Ticks(30, "shield_" + name, pawn);
                yield return WaitReal(2f);
                Check(name + ": on the back undrafted", Field<float>(pawn, "shieldOut") <= 0f, "shieldOut " + Field<float>(pawn, "shieldOut").ToString("F2"));
                yield return Shot("shield_" + name + "_back");

                pawn.drafter.Drafted = true;
                string clip = null;
                float most = 0f;
                foreach (float stop in new[] { 0.42f, 0.75f, 1f })
                {
                    yield return Unpaused(pawn, () =>
                    {
                        clip = clip ?? Field<string>(pawn, "shieldClip");
                        most = Mathf.Max(most, Field<float>(pawn, "shieldOut"));
                        return Field<float>(pawn, "shieldOut") >= stop;
                    }, 4f);
                    if (stop < 1f)
                    {
                        yield return Shot("shield_" + name + "_draw_" + (int)(stop * 100f));
                    }
                }
                yield return Unpaused(pawn, () => Field<float>(pawn, "shield") >= 0.99f, 3f);
                Check(name + ": taken off the back by its clip", clip != null && clip.StartsWith("shield_draw_"), "clip " + (clip ?? "none"));
                Check(name + ": in the guard drafted", most >= 1f && Field<float>(pawn, "shield") > 0.9f,
                    "shieldOut " + Field<float>(pawn, "shieldOut").ToString("F2") + ", guard " + Field<float>(pawn, "shield").ToString("F2"));
                yield return Shot("shield_" + name + "_guard");

                pawn.drafter.Drafted = false;
                Hold(pawn);
                foreach (float stop in new[] { 0.6f, 0f })
                {
                    yield return Unpaused(pawn, () => Field<float>(pawn, "shieldOut") <= stop, 4f);
                    if (stop > 0f)
                    {
                        yield return Shot("shield_" + name + "_stow_" + (int)(stop * 100f));
                    }
                }
                Check(name + ": put back undrafted", Field<float>(pawn, "shieldOut") <= 0f, "shieldOut " + Field<float>(pawn, "shieldOut").ToString("F2"));
                yield return Shot("shield_" + name + "_back_again");
                pawn.DeSpawn();
            }
            Note("Look: _back the shield on the back, clear of the pistol's holster; _draw_42 the left hand closed on the shield's"
                + " left edge with the elbow out to the side (SHIELD_DRAW_POLE), not folded in behind the shoulder blade; _draw_75"
                + " coming round the left side; _guard in the left fist out in front; _stow_60 on its way back the same way.");
        }

        // The helmetStow option's helmets on the back over what else is carried there: an open (simple) and a full (marine)
        // helmet on a colonist with an assault rifle slung on the back, alone, with Combat Extended's backpack, its radio
        // pack, its melee shield (with a pistol, as a rifle can't go with it), and a backpack with the shield; pictured
        // from behind (_a) and the side (_b), the helmet's push noted. Wants Combat Extended for all but the first.
        private static IEnumerator HelmetPacksTest()
        {
            ClearPatch();
            HelmetStow was = SettingsMod.Settings.helmetStow;
            SettingsMod.Settings.helmetStow = HelmetStow.OnBack;
            string[][] cases =
            {
                new[] { "rifle", "Gun_AssaultRifle" },
                new[] { "backpack", "Gun_AssaultRifle", "CE_Apparel_Backpack" },
                new[] { "radiopack", "Gun_AssaultRifle", "CE_Apparel_RadioPack" },
                new[] { "shield", "Gun_Autopistol", "CE_Apparel_MeleeShield" },
                new[] { "backpack_shield", "Gun_Autopistol", "CE_Apparel_Backpack", "CE_Apparel_MeleeShield" },
            };
            foreach (string helmetName in new[] { "Apparel_SimpleHelmet", "Apparel_PowerArmorHelmet" })
            {
                ThingDef helmet = DefDatabase<ThingDef>.GetNamedSilentFail(helmetName);
                if (helmet == null)
                {
                    continue;
                }
                foreach (string[] c in cases)
                {
                    bool missing = false;
                    for (int i = 2; i < c.Length; i++)
                    {
                        missing |= DefDatabase<ThingDef>.GetNamedSilentFail(c[i]) == null;
                    }
                    if (missing)
                    {
                        Note("helmetpacks: " + c[0] + " needs Combat Extended, left out");
                        continue;
                    }
                    Pawn pawn = NewPawn(middle, c[1]);
                    pawn.apparel.DestroyAll();
                    List<string> wear = new List<string> { "Apparel_Pants", "Apparel_CollarShirt", "Apparel_FlakVest", helmetName };
                    for (int i = 2; i < c.Length; i++)
                    {
                        wear.Add(c[i]);
                    }
                    foreach (string defName in wear)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
                        }
                    }
                    Hold(pawn);
                    Look(pawn, 180f);
                    yield return Ticks(3, "helmetpacks", pawn);
                    WalkFigures.HelmetToBack(pawn);
                    yield return Ticks(3, "helmetpacks", pawn);
                    string name = helmetName.Substring("Apparel_".Length) + "_" + c[0];
                    Note(name + ": " + WalkFigures.HelmetReport(pawn) + "; worn " + string.Join(", ", pawn.apparel.WornApparel.ConvertAll(a => a.def.defName)));
                    yield return Shot("helmetpacks_" + name);
                    pawn.DeSpawn();
                }
            }
            SettingsMod.Settings.helmetStow = was;
            Note("Look: each helmet clear of what is under it on the back (the rifle, the pack, the radio pack's antenna, the shield),"
                + " lying on it rather than through it or floating far off.");
        }

        // Combat Extended's backpack under headwear, which goes with the head and so is left out of what pushes a pack off
        // the back (SkinnedFigure.IsHeadwear): bare-headed, then the hood (its drape over the back of the neck pushed the
        // pack ~0.06 off), the tribal headdress, the cowboy hat and the simple helmet, pictured from behind (_a) and the side (_b).
        // Then the robe and the burka (Ideology), whose head piece is a loose part on the head left out the same way
        // (Holsters.ClearTris): the pack should lie on the burka as on the robe, not on its cape.
        private static IEnumerator PackHatsTest()
        {
            ClearPatch();
            if (DefDatabase<ThingDef>.GetNamedSilentFail("CE_Apparel_Backpack") == null)
            {
                Note("packhats: needs Combat Extended, left out");
                yield break;
            }
            foreach (string hat in new[] { "none", "Apparel_HatHood", "Apparel_TribalHeaddress", "Apparel_CowboyHat", "Apparel_SimpleHelmet",
                "Apparel_Robe", "Apparel_Burka" })
            {
                if (hat != "none" && DefDatabase<ThingDef>.GetNamedSilentFail(hat) == null)
                {
                    continue;
                }
                Pawn pawn = NewPawn(middle, null);
                pawn.apparel.DestroyAll();
                foreach (string defName in new[] { "Apparel_Pants", "Apparel_BasicShirt", "CE_Apparel_Backpack", hat })
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                    if (def != null)
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
                    }
                }
                Hold(pawn);
                Look(pawn, 180f);
                yield return Ticks(3, "packhats", pawn);
                Note("packhats " + hat + ": worn " + string.Join(", ", pawn.apparel.WornApparel.ConvertAll(a => a.def.defName)));
                yield return Shot("packhats_" + (hat == "none" ? "bare" : hat.Substring("Apparel_".Length)));
                pawn.DeSpawn();
            }
            Note("Look: the backpack lies on the back at the same place under every hat as bare-headed, not standing off it.");
        }

        // Every armour helmet loaded (the ArmorHeadgear category) carried on the back by the helmetStow option at OnBack:
        // one colonist in a flak vest with an assault rifle (slung on the back), each helmet in turn, undrafted, pictured
        // from behind (_a) and the side (_b). Each one's garment noted (none: not drawn on the back).
        private static IEnumerator HelmetBackTest()
        {
            ClearPatch();
            HelmetStow was = SettingsMod.Settings.helmetStow;
            SettingsMod.Settings.helmetStow = HelmetStow.OnBack;
            Pawn pawn = NewPawn(middle, "Gun_AssaultRifle");
            pawn.apparel.DestroyAll();
            foreach (string defName in new[] { "Apparel_Pants", "Apparel_CollarShirt", "Apparel_FlakVest" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                if (def != null)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
                }
            }
            Hold(pawn);
            List<ThingDef> helmets = DefDatabase<ThingDef>.AllDefsListForReading.FindAll(d => d.IsApparel && SkinnedFigure.IsHelmet(d));
            helmets.SortBy(d => d.modContentPack != null ? d.modContentPack.loadOrder : 0, d => d.defName);
            Note("helmetback: " + helmets.Count + " helmets");
            Apparel last = null;
            foreach (ThingDef def in helmets)
            {
                if (last != null)
                {
                    pawn.apparel.Remove(last);
                    last.Destroy();
                }
                last = (Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                pawn.apparel.Wear(last, false);
                Look(pawn, 180f);
                yield return Ticks(3, "helmetback", pawn);
                WalkFigures.HelmetToBack(pawn);
                yield return Ticks(3, "helmetback", pawn);
                Note(def.defName + " (" + (def.modContentPack != null ? def.modContentPack.Name : "?") + "): " + WalkFigures.HelmetReport(pawn));
                yield return Shot("helmetback_" + def.defName);
            }
            SettingsMod.Settings.helmetStow = was;
            pawn.DeSpawn();
        }

        // The helmetStow option (HelmetStow.cs): a colonist in a flak vest and helmet with an assault rifle, with the option
        // at OnBack, undrafted (the helmet on the back, smaller), drafted (taken off the back and put on, then the rifle
        // drawn), undrafted again standing (the rifle away, then the helmet off onto the back) and drafted and undrafted
        // walking off; then the option at Hidden (no helmet, none on the back) and Worn. Pictures at stages.
        private static IEnumerator HelmetStowTest()
        {
            ClearPatch();
            HelmetStow was = SettingsMod.Settings.helmetStow;
            SettingsMod.Settings.helmetStow = HelmetStow.OnBack;
            Pawn pawn = NewPawn(middle, "Gun_AssaultRifle");
            pawn.apparel.DestroyAll();
            foreach (string defName in new[] { "Apparel_Pants", "Apparel_CollarShirt", "Apparel_FlakVest", "Apparel_AdvancedHelmet" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                if (def != null)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
                }
            }
            Hold(pawn);
            Look(pawn, 0f);
            yield return Ticks(30, "helmet", pawn);
            yield return WaitReal(2f);
            Note("helmetstow: " + WalkFigures.HelmetReport(pawn));
            Check("undrafted: helmet on the back", Field<float>(pawn, "helmOut") <= 0f && !WalkFigures.HelmetDrawnWorn(pawn),
                "helmOut " + Field<float>(pawn, "helmOut").ToString("F2"));
            yield return Shot("helmet_back");
            Look(pawn, 180f);
            yield return Ticks(2, "helmet", pawn);
            yield return Shot("helmet_back_behind");
            Look(pawn, 0f);

            pawn.drafter.Drafted = true;
            bool weaponFirst = false;
            foreach (float stop in new[] { 0.07f, 0.3f, 0.55f, 1f })
            {
                yield return Unpaused(pawn, () =>
                {
                    weaponFirst |= Field<float>(pawn, "helmOut") < 1f && (Field<bool>(pawn, "handHeld") || Field<float>(pawn, "drawAt") >= 0f);
                    return Field<float>(pawn, "helmOut") >= stop;
                }, 4f);
                if (stop < 1f)
                {
                    yield return Shot("helmet_on_" + (int)(stop * 100f));
                }
            }
            Check("drafted: helmet put on", Field<float>(pawn, "helmOut") >= 1f && WalkFigures.HelmetDrawnWorn(pawn), "helmOut " + Field<float>(pawn, "helmOut").ToString("F2"));
            Check("drafted: the rifle waits for the helmet", !weaponFirst, weaponFirst ? "drawn while the helmet was going on" : "after it");
            yield return Unpaused(pawn, () => Field<float>(pawn, "drafted") >= 0.99f, 4f);
            yield return Shot("helmet_drafted");

            pawn.drafter.Drafted = false;
            Hold(pawn);
            bool helmFirst = false;
            foreach (float stop in new[] { 0.5f, 0.2f, 0.05f, 0f })
            {
                yield return Unpaused(pawn, () =>
                {
                    helmFirst |= Field<float>(pawn, "helmOut") < 1f && Field<bool>(pawn, "handHeld");
                    return Field<float>(pawn, "helmOut") <= stop;
                }, 6f);
                if (stop > 0f)
                {
                    yield return Shot("helmet_off_" + (int)(stop * 100f));
                }
            }
            Check("undrafted: helmet taken off onto the back", Field<float>(pawn, "helmOut") <= 0f && !WalkFigures.HelmetDrawnWorn(pawn),
                "helmOut " + Field<float>(pawn, "helmOut").ToString("F2"));
            Check("undrafted: the rifle away first", !helmFirst, helmFirst ? "the helmet came off with the rifle in hand" : "it was");
            yield return Shot("helmet_back_again");

            // Walking: drafted, then undrafted and sent off, the helmet coming off on the move.
            pawn.drafter.Drafted = true;
            yield return Unpaused(pawn, () => Field<float>(pawn, "helmOut") >= 1f && Field<float>(pawn, "drafted") >= 0.99f, 6f);
            pawn.drafter.Drafted = false;
            Job walk = JobMaker.MakeJob(JobDefOf.Goto, middle + IntVec3.North * 6);
            walk.playerForced = true;
            pawn.jobs.StartJob(walk, JobCondition.InterruptForced);
            yield return Unpaused(pawn, () => Field<float>(pawn, "helmOut") <= 0.35f, 6f);
            yield return Shot("helmet_walk_off");
            yield return Unpaused(pawn, () => Field<float>(pawn, "helmOut") <= 0f, 6f);
            Check("walking: helmet taken off on the move", Field<float>(pawn, "helmOut") <= 0f, "helmOut " + Field<float>(pawn, "helmOut").ToString("F2"));
            Hold(pawn);
            yield return Ticks(10, "helmet", pawn);
            yield return Shot("helmet_walked");

            SettingsMod.Settings.helmetStow = HelmetStow.Hidden;
            yield return Ticks(5, "helmet", pawn);
            Check("hidden: not drawn undrafted", !WalkFigures.HelmetDrawnWorn(pawn), WalkFigures.HelmetReport(pawn));
            yield return Shot("helmet_hidden");
            pawn.drafter.Drafted = true;
            yield return Ticks(5, "helmet", pawn);
            Check("hidden: worn drafted at once", WalkFigures.HelmetDrawnWorn(pawn), WalkFigures.HelmetReport(pawn));
            SettingsMod.Settings.helmetStow = HelmetStow.AlwaysHidden;
            yield return Ticks(5, "helmet", pawn);
            Check("always hidden: not drawn drafted", !WalkFigures.HelmetDrawnWorn(pawn), WalkFigures.HelmetReport(pawn));
            yield return Shot("helmet_always_hidden");
            pawn.drafter.Drafted = false;
            SettingsMod.Settings.helmetStow = HelmetStow.Worn;
            yield return Ticks(5, "helmet", pawn);
            Check("worn: worn undrafted", WalkFigures.HelmetDrawnWorn(pawn), WalkFigures.HelmetReport(pawn));
            SettingsMod.Settings.helmetStow = was;
            pawn.DeSpawn();
            Note("Look: _back the helmet on the upper back, smaller, its top out and front up, clear of the rifle on the back;"
                + " _on_07 sliding from the back to the right hand; _on_30 held by the brim in front of the face; _on_55 flying"
                + " onto the head; _off_ the same backwards; _walk_off taken off while walking.");
        }

        // Putting clothes on and taking them off (Dressing.cs): a stripped colonist puts on trousers, a shirt, a duster and a
        // cowboy hat in turn from the ground beside it (dress_legs, dress_over, dress_coat, dress_head), then power armour
        // (Royalty's; taking off the duster, trousers and shirt it replaces first, then dress_legs and dress_coat, the
        // tugging repeated over its long EquipDelay), then takes the hat off (dress_head backwards). Each checked for the
        // clips played, the garment drawn on the body partway (Dressing's onBody) and the apparel worn at the end.
        private static IEnumerator DressTest()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle, null);
            pawn.apparel.DestroyAll();
            Hold(pawn);
            Look(pawn, 0f);
            yield return WaitReal(2f);
            foreach (string defName in new[] { "Apparel_Pants", "Apparel_BasicShirt", "Apparel_Duster", "Apparel_CowboyHat", "Apparel_PowerArmor", "-Apparel_CowboyHat" })
            {
                bool off = defName.StartsWith("-");
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName.TrimStart('-'));
                if (def == null)
                {
                    Note("dress: no " + defName + ", left out");
                    continue;
                }
                string name = def.defName.Substring("Apparel_".Length) + (off ? "_off" : "");
                Job job;
                Apparel apparel;
                if (off)
                {
                    apparel = pawn.apparel.WornApparel.Find(a => a.def == def);
                    if (apparel == null)
                    {
                        Check("dress " + name, false, "not worn");
                        continue;
                    }
                    job = JobMaker.MakeJob(JobDefOf.RemoveApparel, apparel);
                }
                else
                {
                    apparel = (Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                    Spawn(apparel, middle + new IntVec3(0, 0, -1));
                    job = JobMaker.MakeJob(JobDefOf.Wear, apparel);
                }
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                HashSet<string> clips = new HashSet<string>();
                bool onBody = false, inHands = false;
                int shots = 0, ticks = 0;
                for (int i = 0; i < 1200 && pawn.CurJob == job; i++)
                {
                    yield return Ticks(off || !def.apparel.layers.Contains(ApparelLayerDefOf.Overhead) ? 5 : 3, "dress_" + name, pawn);
                    ticks += off || !def.apparel.layers.Contains(ApparelLayerDefOf.Overhead) ? 5 : 3;
                    string kind = Field<string>(pawn, "workKind");
                    if (kind != null && kind.StartsWith("dress_") && Field<float>(pawn, "work") > 0f)
                    {
                        clips.Add(kind);
                    }
                    Apparel dressed;
                    bool body, hands;
                    if (WalkFigures.DressingNow(pawn, out dressed, out body, out hands))
                    {
                        onBody |= body && dressed == apparel;
                        inHands |= hands;
                        if (i % (def.apparel.layers.Contains(ApparelLayerDefOf.Overhead) ? 2 : 6) == 0 && shots < 12)
                        {
                            yield return Shot("dress_" + name + "_" + shots++);
                        }
                    }
                }
                yield return Ticks(30, "dress_" + name + "_done", pawn);
                bool worn = pawn.apparel.WornApparel.Contains(apparel);
                Check("dress " + name, clips.Count > 0 && worn != off && (off ? inHands : onBody),
                    "clips " + string.Join(", ", clips) + " over " + ticks + " ticks, seen on the body " + onBody + ", in the hands " + inHands
                    + ", worn after " + worn);
                Hold(pawn);
                Look(pawn, 0f);
                yield return WaitReal(1f);
                yield return Shot("dress_" + name + "_after");
            }
            Note("Look: dress_Pants_* squatting with the waistband at the knees and stepping in, then pulled up; dress_BasicShirt_* "
                + "raised beside the head and drawn down; dress_Duster_* an arm back into each sleeve; dress_CowboyHat_* the hat "
                + "held up and set on; dress_PowerArmor_* the old clothes taken off first, backwards, then stepped into and the "
                + "arms in, tugging meanwhile; the apparel in the hands before it is on, then on the body.");
        }

        // Stirring while cooking: a simple meal cooked at a fueled stove (stood at it, a bout of work_stir now and then
        // between the bench work: StirOf, Ease.stirAt), at a campfire (sat cross-legged holding a roasting stick out the whole time, the
        // work kind stir_campfire) and sat on a chair at a campfire (hunched forward holding the stick out, stir_campfire_sit).
        private static IEnumerator CookTest()
        {
            RecipeDef recipe = DefDatabase<RecipeDef>.GetNamedSilentFail("CookMealSimple");
            ThingDef food = DefDatabase<ThingDef>.GetNamedSilentFail("RawPotatoes");
            if (recipe == null || food == null)
            {
                Check("cook", false, "no CookMealSimple recipe or RawPotatoes");
                yield break;
            }
            foreach (var (benchName, want, onChair) in new[] { ("FueledStove", "work_stir", false), ("Campfire", "stir_campfire", false), ("Campfire", "stir_campfire_sit", true) })
            {
                string caseName = benchName + (onChair ? "_chair" : "");
                ThingDef benchDef = DefDatabase<ThingDef>.GetNamedSilentFail(benchName);
                if (benchDef == null)
                {
                    Check(benchName, false, "no such def");
                    continue;
                }
                ClearPatch();
                Thing bench = ThingMaker.MakeThing(benchDef, benchDef.MadeFromStuff ? GenStuff.DefaultStuffFor(benchDef) : null);
                bench.SetFaction(Faction.OfPlayer);
                bench = Spawn(bench, middle, Rot4.South);
                bench.TryGetComp<CompRefuelable>()?.Refuel(50f);
                IntVec3 spot = bench.InteractionCell;
                if (onChair)
                {
                    Thing chair = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                    chair.SetFaction(Faction.OfPlayer);
                    IntVec3 toBench = bench.Position - spot;   // (facing the bench, as the game sits the pawn)
                    Spawn(chair, spot, toBench.z > 0 ? Rot4.North : toBench.z < 0 ? Rot4.South : toBench.x > 0 ? Rot4.East : Rot4.West);
                }
                Thing raw = ThingMaker.MakeThing(food);
                raw.stackCount = 60;
                Spawn(raw, spot + (spot - bench.Position) + new IntVec3(-1, 0, 0));
                IBillGiver giver = bench as IBillGiver;
                if (giver == null)
                {
                    Check(benchName, false, "the bench takes no bills");
                    continue;
                }
                Bill_Production bill = (Bill_Production)recipe.MakeNewBill();
                bill.repeatCount = 4;
                giver.BillStack.AddBill(bill);
                WorkGiverDef workGiver = null;
                foreach (WorkGiverDef wg in DefDatabase<WorkGiverDef>.AllDefsListForReading)
                {
                    if (typeof(WorkGiver_DoBill).IsAssignableFrom(wg.giverClass) && wg.fixedBillGiverDefs != null && wg.fixedBillGiverDefs.Contains(benchDef))
                    {
                        workGiver = wg;
                        break;
                    }
                }
                Pawn pawn = null;
                for (int i = 0; i < 20; i++)
                {
                    pawn = NewPawn(spot + new IntVec3(1, 0, -1), null);
                    if (workGiver == null || !pawn.WorkTypeIsDisabled(workGiver.workType))
                    {
                        break;
                    }
                    pawn.Destroy();
                }
                IntVec3 away = spot - bench.Position;   // (the camera across the bench, at the pawn's front, a little to the side)
                float across = Mathf.Atan2(away.x, away.z) * Mathf.Rad2Deg + 25f;
                Look(pawn, across);
                lookDistance = 2.2f;
                lookHeight = 0.6f;
                yield return WaitReal(2f);
                string kind = null, stirClip = null;
                float stirred = -1f;
                int shots = 0, jobs = 0, atWork = 0;
                bool bouts = want != null && want.StartsWith("work_");   // (stirred in bouts; else the work kind itself, or pictures only)
                string why = "";
                for (int i = 0; i < 400 && shots < 3; i++)
                {
                    if (pawn.CurJobDef != JobDefOf.DoBill)
                    {
                        JobFailReason.Clear();
                        Job job = workGiver != null && jobs < 4 ? ((WorkGiver_Scanner)workGiver.Worker).JobOnThing(pawn, bench, true) : null;
                        if (job == null)
                        {
                            why = ", the work giver " + (workGiver != null ? workGiver.defName : "none") + " gave none" + (JobFailReason.HaveReason ? ": " + JobFailReason.Reason : "");
                            break;
                        }
                        jobs++;
                        job.playerForced = true;
                        pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    yield return Ticks(10, "cook_" + caseName, pawn);
                    string k = Field<string>(pawn, "workKind");
                    kind = k ?? kind;
                    stirClip = Field<string>(pawn, "stirClip") ?? stirClip;
                    float at = Field<float>(pawn, "stirAt");
                    stirred = Mathf.Max(stirred, at);
                    // (at the work: a picture every 6 game seconds or so, once it has settled into it)
                    bool working = k != null && Field<float>(pawn, "work") > 0.9f;
                    atWork = working ? atWork + 1 : 0;
                    if (bouts ? at > 0.3f && at < 0.7f : working && atWork % 36 == 6)
                    {
                        Look(pawn, across);
                        yield return WaitReal(0.5f);
                        yield return Shot(caseName + (bouts ? "_stir_" : "_work_") + shots++);
                    }
                }
                if (bouts)
                {
                    Check(caseName + ": " + want, stirClip == want, "work kind " + (kind ?? "none") + ", stirring clip " + (stirClip ?? "none") + ", jobs " + jobs + why);
                    Check(caseName + ": stirred", stirred > 0.3f, "stirAt reached " + stirred.ToString("F2"));
                }
                else if (want != null)
                {
                    Check(caseName + ": " + want, kind == want && shots > 0, "work kind " + (kind ?? "none") + ", pictures " + shots + ", jobs " + jobs + why);
                }
                else
                {
                    Note(caseName + ": work kind " + (kind ?? "none") + ", stirring clip " + (stirClip ?? "none") + ", pictures " + shots + ", jobs " + jobs + why);
                }
                lookDistance = LookDistance;
                lookHeight = LookHeight;
            }
            Note("Look: FueledStove_stir_* the spoon in the right fist down into the pot, the left hand on its rim; Campfire_work_* sat " +
                 "cross-legged, the right arm reached out with the spoon toward the fire, the head short of its stones; " +
                 "Campfire_chair_work_* sat on a chair at it hunched forward, the spoon reached out to the fire.");
        }

        // Rolling smokeleaf joints (a Make_SmokeleafJoint bill, WalkFigures.DrawRolledJoint): at the drug lab stood and sat
        // on a chair at its spot, at a crafting spot knelt and sat. The bill's own work giver gives the job, so the pawn
        // fetches the leaves laid beside it and carries them over first. The joint is checked drawn seated only, on the
        // bench's top within its cells at the lab, in the lap at the spot, and not drawn stood or knelt.
        private static IEnumerator RollJointTest()
        {
            RecipeDef recipe = DefDatabase<RecipeDef>.GetNamedSilentFail("Make_SmokeleafJoint");
            ThingDef leaves = DefDatabase<ThingDef>.GetNamedSilentFail("SmokeleafLeaves");
            if (recipe == null || leaves == null)
            {
                Check("rolljoint", false, "no Make_SmokeleafJoint recipe or SmokeleafLeaves");
                yield break;
            }
            var cases = new[] { ("DrugLab", false, "bench"), ("DrugLab", true, "bench_sit"), ("CraftingSpot", false, "crouch"), ("CraftingSpot", true, "chair") };
            foreach (var (benchName, seated, want) in cases)
            {
                ThingDef benchDef = DefDatabase<ThingDef>.GetNamedSilentFail(benchName);
                if (benchDef == null)
                {
                    Check(benchName, false, "no such def");
                    continue;
                }
                ClearPatch();
                string name = benchName + (seated ? "_seated" : "_standing");
                Thing bench = ThingMaker.MakeThing(benchDef, benchDef.MadeFromStuff ? GenStuff.DefaultStuffFor(benchDef) : null);
                bench.SetFaction(Faction.OfPlayer);
                bench = Spawn(bench, middle, Rot4.South);
                IntVec3 spot = bench.InteractionCell;
                if (seated)
                {
                    Thing chair = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                    chair.SetFaction(Faction.OfPlayer);
                    IntVec3 toBench = bench.Position - spot;   // (facing the bench, as the game sits the pawn)
                    Spawn(chair, spot, toBench.z > 0 ? Rot4.North : toBench.z < 0 ? Rot4.South : toBench.x > 0 ? Rot4.East : Rot4.West);
                }
                Thing leaf = ThingMaker.MakeThing(leaves);
                leaf.stackCount = 20;
                Spawn(leaf, spot + (spot - bench.Position) + new IntVec3(-1, 0, 0));   // (behind the spot, off the bench)
                IBillGiver giver = bench as IBillGiver;
                if (giver == null)
                {
                    Check(name, false, "the bench takes no bills");
                    continue;
                }
                giver.BillStack.AddBill(recipe.MakeNewBill());
                // (anything lying on the bench's cells is hauled off first, which the work giver gives in the bill's place)
                foreach (IntVec3 c in giver.IngredientStackCells)
                {
                    foreach (Thing t in new List<Thing>(c.GetThingList(map)))
                    {
                        if (t.def.category == ThingCategory.Item)
                        {
                            Note(name + ": cleared " + t.LabelShort + " off the bench at " + c);
                            t.Destroy();
                        }
                    }
                }
                WorkGiverDef workGiver = null;
                foreach (WorkGiverDef wg in DefDatabase<WorkGiverDef>.AllDefsListForReading)
                {
                    if (typeof(WorkGiver_DoBill).IsAssignableFrom(wg.giverClass) && wg.fixedBillGiverDefs != null && wg.fixedBillGiverDefs.Contains(benchDef))
                    {
                        workGiver = wg;
                        break;
                    }
                }
                Pawn pawn = null;
                for (int i = 0; i < 20; i++)
                {
                    pawn = NewPawn(spot + new IntVec3(1, 0, -1), null);
                    if (workGiver == null || !pawn.WorkTypeIsDisabled(workGiver.workType))
                    {
                        break;
                    }
                    pawn.Destroy();
                }
                IntVec3 away = spot - bench.Position;   // (the camera across the bench, at the pawn's front, a little to the side)
                float across = Mathf.Atan2(away.x, away.z) * Mathf.Rad2Deg + 25f;
                Look(pawn, across);
                lookDistance = 2.2f;
                lookHeight = 0.6f;
                yield return WaitReal(2f);
                Job job = workGiver != null ? ((WorkGiver_Scanner)workGiver.Worker).JobOnThing(pawn, bench, true) : null;
                if (job == null)
                {
                    Check(name + ": a job", false, "the work giver " + (workGiver != null ? workGiver.defName : "none") + " gave no job");
                    lookDistance = LookDistance;
                    lookHeight = LookHeight;
                    continue;
                }
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                string kind = null;
                int drawn = 0, shots = 0;
                bool onTop = true;
                string where = "never drawn";
                int stepsAtWork = 0;
                for (int i = 0; i < 200 && pawn.CurJobDef == JobDefOf.DoBill && shots < 4 && stepsAtWork < 40; i++)
                {
                    yield return Ticks(10, "rolljoint_" + name, pawn);
                    string k = Field<string>(pawn, "workKind");
                    if (k != null && Field<float>(pawn, "work") > 0.5f)
                    {
                        kind = k;
                        stepsAtWork++;
                        if (!seated && stepsAtWork % 10 == 5)
                        {
                            Look(pawn, across);
                            yield return WaitReal(0.5f);
                            yield return Shot(name + "_" + shots++);
                        }
                    }
                    if (WalkFigures.rolledJointFrame >= Time.frameCount - 1)
                    {
                        drawn++;
                        Vector3 j = WalkFigures.rolledJointAt;
                        float over = j.y - (benchName == "DrugLab" ? IsoRim.Api.SurfaceHeight(bench) : 0f);
                        bool inside = bench.OccupiedRect().Contains(j.ToIntVec3());
                        where = "at " + j.ToString("F2") + ", " + over.ToString("F3") + " cells over the " + (benchName == "DrugLab" ? "bench top" : "ground")
                            + (benchName == "DrugLab" ? (inside ? ", over the bench" : ", off the bench") : "");
                        if (want != "chair" && (Mathf.Abs(over) > 0.05f || benchName == "DrugLab" && !inside))
                        {
                            onTop = false;
                        }
                        if (drawn % 10 == 1)
                        {
                            Look(pawn, across);
                            yield return WaitReal(0.5f);
                            yield return Shot(name + "_" + shots++);
                        }
                    }
                }
                Check(name + ": " + want, kind == want, "work kind " + (kind ?? "none") + ", job " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none"));
                if (seated)
                {
                    Check(name + ": the joint drawn", drawn > 0, "drawn on " + drawn + " steps");
                    Check(name + ": where it lies", drawn > 0 && onTop, where);
                }
                else
                {
                    Check(name + ": no joint stood or knelt", drawn == 0 && kind == want, "drawn on " + drawn + " steps" + (kind == want ? "" : ", never at the work"));
                }
                if (pawn.jobs != null)
                {
                    pawn.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
                lookDistance = LookDistance;
                lookHeight = LookHeight;
            }
            Note("Look: sat at the drug lab, an unlit joint (no ember) lying across on its top in front of the hands; sat at the crafting spot, in the lap; stood at the lab and knelt at the spot, none (the game's leaves on the spot).");
        }

        // The slicecap (Ideology's), a crescent of shell over the left of the scalp, worn over the hair (over_hair,
        // HatOverHair.cs): the hair left whole and the cap pushed out past it, on a few styles from short to big.
        // One bare pawn given each set of added parts in turn (Prosthetics.cs), seen from the front and the back: the
        // limbs coloured as what they are made of, the joints darker, a peg leg a peg down to the ground.
        // A bare grown pawn with the Furskin gene, close from the front, side, back and the other side: the painted coat
        // (FurCoat.cs) all over, its tufts coloured as the skin they grow from; then in trousers, which leave the coat's legs out.
        // A bald Furskin pawn's face close up, from above the brow and the front: Facial Animation's lid cover drawn in the
        // coat's colours (FaceLayers.Coat), not flat skin across the eyes.
        private static IEnumerator FaceFurTest()
        {
            GeneDef gene = DefDatabase<GeneDef>.GetNamedSilentFail("Furskin");
            Rand.PushState(20261115);
            Pawn pawn;
            try { pawn = NewPawn(middle, null); } finally { Rand.PopState(); }
            pawn.genes.AddGene(gene, true);
            pawn.apparel.DestroyAll();
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            lookDistance = 0.8f;
            lookHeight = 1.15f;
            lookPitch = 40f;
            Look(pawn, 0f);
            yield return Ticks(10, "facefur", pawn);
            yield return Shot("forehead");
            lookDistance = 0.9f;
            lookHeight = 0.95f;
            lookPitch = 15f;
            yield return Ticks(2, "facefur", pawn);
            yield return Shot("face");
            Note("Look: the coat (its strand grain, the pale front about the nose) right across the face, the band about the eyes too, not a flat strip of the skin's colour (FaceLayers.CoatedMask).");
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
        }

        // Facial Animation's face part types on the pawn (each controller comp's FaceType), or none without its comps.
        // How many of Facial Animation's face type defs name this race (raceName), by type: none means the race is given the
        // defs that name no race (a human's), as FaceTypeGenerator does.
        private static string FaRaceDefsOf(string race)
        {
            List<string> found = new List<string>();
            foreach (Type t in GenDefDatabase.AllDefTypesWithDatabases())
            {
                if (t.Namespace != "FacialAnimation" || !t.Name.EndsWith("TypeDef"))
                {
                    continue;
                }
                FieldInfo raceName = t.GetField("raceName", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                if (raceName == null)
                {
                    continue;
                }
                int n = 0;
                foreach (Def d in GenDefDatabase.GetAllDefsInDatabaseForDef(t))
                {
                    if (raceName.GetValue(d) as string == race)
                    {
                        n++;
                    }
                }
                found.Add(t.Name + " " + n);
            }
            return string.Join(", ", found);
        }

        private static string FaceTypesOf(Pawn pawn)
        {
            List<string> types = new List<string>();
            foreach (ThingComp c in pawn.AllComps)
            {
                if (c.GetType().Namespace != "FacialAnimation")
                {
                    continue;
                }
                FieldInfo f = null;
                for (Type t = c.GetType(); t != null && f == null; t = t.BaseType)
                {
                    f = t.GetField("faceType", BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Instance | BindingFlags.DeclaredOnly);
                }
                Def d = f != null ? f.GetValue(c) as Def : null;
                if (d != null)
                {
                    types.Add(d.defName);
                }
            }
            int nodes = 0;
            List<string> labels = new List<string>();
            ThingComp drawComp = pawn.AllComps.FirstOrDefault(c => c.GetType().Name == "DrawFaceGraphicsComp");
            if (drawComp != null)
            {
                PropertyInfo enable = drawComp.GetType().GetProperty("EnableDrawing");
                PropertyInfo ready = drawComp.GetType().GetProperty("isInitialized");
                labels.Add("draw comp initialized " + (ready != null ? ready.GetValue(drawComp) : "?") + ", enabled " + (enable != null ? enable.GetValue(drawComp) : "?"));
            }
            else
            {
                labels.Add("no draw comp");
            }
            PawnRenderTree tree = pawn.Drawer != null && pawn.Drawer.renderer != null ? pawn.Drawer.renderer.renderTree : null;
            if (tree != null && tree.rootNode != null)
            {
                Stack<PawnRenderNode> open = new Stack<PawnRenderNode>();
                open.Push(tree.rootNode);
                while (open.Count > 0)
                {
                    PawnRenderNode n = open.Pop();
                    if (n.GetType().Namespace == "FacialAnimation")
                    {
                        nodes++;
                    }
                    else if (n.Props != null && n.Props.tagDef == PawnRenderNodeTagDefOf.Head)
                    {
                        labels.Add("head node " + n.GetType().Name + " with " + (n.children != null ? n.children.Length : 0) + " children");
                    }
                    if (n.children != null)
                    {
                        foreach (PawnRenderNode child in n.children)
                        {
                            open.Push(child);
                        }
                    }
                }
            }
            return (types.Count == 0 ? "none" : string.Join(" ", types)) + " (" + nodes + " FA nodes; " + string.Join("; ", labels) + ")";
        }

        // A race's pawns (race_<defName>, e.g. race_Kiiro_Race): four of its kind spawned in a row, each pictured close
        // from the front, three quarters, the side, behind and IsoRim's camera, once its hair is built (a Humanoid Alien
        // Races race's hair add-ons, AddonHair.cs; its face mod's layers).
        private static IEnumerator RaceTest(string race) => RaceStills(race);

        // Maru Race as a cat-like race (the chibi's ears and its own long tail, RaceCoats.cs), its tail hug (TailHug.cs), hunt
        // eye glow (EyeGlow.cs), vacsuit helmet and a child. Checks no Maru ear or tail add-on is built as a part (the chibi's
        // own instead), nor its helmet add-on. Wants M3AT_ADD_MODS="erdelf.humanoidalienraces vamv.maruracemod
        // nslm.maru.facialanimation" (and Odyssey for the helmet).
        private static IEnumerator MaruPartsTest()
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Maru");
            PawnKindDef kind = RaceKindOf(def);
            if (kind == null)
            {
                Check("maruparts", false, "needs Maru Race: M3AT_ADD_MODS=\"erdelf.humanoidalienraces vamv.maruracemod\"");
                yield break;
            }
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            string[] names = { "plain", "hug", "glow", "helmet", "child" };
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261201);
            try
            {
                for (int i = 0; i < names.Length; i++)
                {
                    bool child = names[i] == "child";
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedGender: Gender.Female,
                        fixedBiologicalAge: child ? 8f : 24f, fixedChronologicalAge: child ? 8f : 24f, developmentalStages: child ? DevelopmentalStage.Child : DevelopmentalStage.Adult));
                    pawn.equipment.DestroyAllEquipment();
                    foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                    {
                        if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead))
                        {
                            pawn.apparel.Remove(worn);
                            worn.Destroy();
                        }
                    }
                    if (names[i] == "helmet")
                    {
                        ThingDef helmet = DefDatabase<ThingDef>.GetNamedSilentFail("MR_Apparel_VacsuitHelmet");
                        Note("vacsuit helmet " + (helmet != null ? "worn" : "not loaded (Odyssey off?)"));
                        if (helmet != null)
                        {
                            Apparel a = (Apparel)ThingMaker.MakeThing(helmet, helmet.MadeFromStuff ? GenStuff.DefaultStuffFor(helmet) : null);
                            pawn.apparel.Wear(a, false);
                        }
                    }
                    Spawn(pawn, middle + new IntVec3(3 * i, 0, 0));   // (where modgenes puts its first row: no trees in view)
                    pawn.Rotation = Rot4.South;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    Hold(pawn);
                    pawns.Add(pawn);
                    if (names[i] == "hug")
                    {
                        WalkFigures.TestTailHug.Add(pawn.thingIDNumber);
                    }
                    if (names[i] == "glow")
                    {
                        WalkFigures.TestEyeGlow.Add(pawn.thingIDNumber);
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            Look(pawns[0], 0f);
            yield return Ticks(120, "maruparts", pawns[0]);   // (the hug eases in with the carry)
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            for (int i = 0; i < pawns.Count; i++)
            {
                string parts = WalkFigures.RacePartNames(pawns[i]);
                Note(names[i] + ": race parts " + (parts.Length > 0 ? parts.Split(new[] { " f0" }, StringSplitOptions.None)[0] : "none") + "; tail hug " + WalkFigures.TailHugging(pawns[i])
                    + ", eye glow " + WalkFigures.EyeGlowOf(pawns[i]).HasValue + ", coat " + (WalkFigures.RaceCoatOf(pawns[i]) ?? "none"));
                Check("maruparts_" + names[i] + "_no_addon_ears_tail", !parts.Contains("Ear") && !parts.Contains("MRTail") && !parts.Contains("Spacehead"), parts.Length > 0 ? parts.Substring(0, Math.Min(200, parts.Length)) : "none built");
            }
            Check("maruparts_hug", WalkFigures.TailHugging(pawns[1]), "the hug pawn holds its tail");
            // Framed as the modgenes test frames its pawns (same distances, angles and head close), so the stills of the two
            // sit side by side in one sheet (anim_scripts/afu_contact_sheet.py --rows).
            oneView = true;
            float[] yaws = { 0f, 35f, 90f, 180f };
            string[] views = { "front", "three_quarter", "side", "back" };
            for (int i = 0; i < pawns.Count; i++)
            {
                bool child = names[i] == "child";
                lookDistance = child ? 1.6f : 2.2f;
                lookHeight = child ? 0.55f : 0.8f;
                lookPitch = 12f;
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawns[i], yaws[k]);
                    yield return Ticks(2, "maruparts", pawns[i]);
                    ClearMotes();
                    yield return Shot(names[i] + "_" + views[k]);
                }
                lookDistance = child ? 0.95f : 1.25f;
                lookHeight = child ? 0.9f : 1.3f;
                lookPitch = 8f;
                Look(pawns[i], 30f);
                yield return Ticks(2, "maruparts", pawns[i]);
                ClearMotes();
                yield return Shot(names[i] + "_head");
            }
            // The face close for the glow, and the hugging one's face.
            lookDistance = 0.8f;
            lookHeight = 1.0f;
            lookPitch = 5f;
            Look(pawns[2], 0f);
            yield return Ticks(2, "maruparts", pawns[2]);
            yield return Shot("glow_face");
            Look(pawns[1], 20f);
            yield return Ticks(2, "maruparts", pawns[1]);
            yield return Shot("hug_face");
            oneView = false;
            WalkFigures.TestTailHug.Clear();
            WalkFigures.TestEyeGlow.Clear();
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
        }

        // A Maru holding its tail (TailHug.cs, carry_tail) on video: standing, walking, drafted (both arms and
        // tail let go together), undrafted, hit (a flinch laid over the arms), then given a load to carry. Notes the tail's
        // hug and the arms' carry at each step and checks they go together. Wants Maru Race (see maruparts).
        private static IEnumerator MaruHugTest()
        {
            PawnKindDef kind = RaceKindOf(DefDatabase<ThingDef>.GetNamedSilentFail("Maru"));
            if (kind == null)
            {
                Check("maruhug", false, "needs Maru Race: M3AT_ADD_MODS=\"erdelf.humanoidalienraces vamv.maruracemod\"");
                yield break;
            }
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            Rand.PushState(20261202);
            Pawn pawn;
            try
            {
                pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedGender: Gender.Female,
                    fixedBiologicalAge: 24f, fixedChronologicalAge: 24f, developmentalStages: DevelopmentalStage.Adult));
            }
            finally
            {
                Rand.PopState();
            }
            pawn.equipment.DestroyAllEquipment();
            foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
            {
                if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead))
                {
                    pawn.apparel.Remove(worn);
                    worn.Destroy();
                }
            }
            Spawn(pawn, middle);
            pawn.Rotation = Rot4.South;
            Hold(pawn);
            WalkFigures.TestTailHug.Add(pawn.thingIDNumber);
            lookDistance = 1.7f;
            lookHeight = 0.7f;
            lookPitch = 8f;
            Look(pawn, 20f);
            yield return Ticks(60, "maruhug", pawn);
            Note("held: " + WalkFigures.TailHugStateForTest(pawn));
            Check("maruhug_held", WalkFigures.TailHugForTest(pawn) > 0.9f, WalkFigures.TailHugStateForTest(pawn));
            yield return Ticks(180, "maruhug_stand", pawn);   // the hold, close
            // Walking: the hug kept on the move.
            Job walk = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(5, 0, 0));
            walk.playerForced = true;
            pawn.jobs.StartJob(walk, JobCondition.InterruptForced);
            lookDistance = 2.4f;
            float leastWalking = 1f;
            for (int i = 0; i < 20 && (i == 0 || pawn.pather.Moving); i++)
            {
                yield return Ticks(8, "maruhug_walk", pawn);
                if (pawn.pather.Moving)
                {
                    leastWalking = Mathf.Min(leastWalking, WalkFigures.TailHugForTest(pawn));
                }
            }
            Note("walking: least tail hug " + leastWalking.ToString("F2") + "; stopped: " + WalkFigures.TailHugStateForTest(pawn));
            Check("maruhug_walking", leastWalking > 0.9f, "least " + leastWalking.ToString("F2"));
            Hold(pawn);
            yield return Ticks(30, "maruhug", pawn);
            // Drafted: the hug gives way, arms and tail together.
            pawn.drafter.Drafted = true;
            yield return Ticks(12, "maruhug_draft", pawn);
            Note("drafted, 12 ticks: " + WalkFigures.TailHugStateForTest(pawn));
            yield return Ticks(80, "maruhug_draft", pawn);
            Note("drafted: " + WalkFigures.TailHugStateForTest(pawn));
            Check("maruhug_drafted_lets_go", WalkFigures.TailHugForTest(pawn) < 0.05f, WalkFigures.TailHugStateForTest(pawn));
            pawn.drafter.Drafted = false;
            Hold(pawn);
            yield return Ticks(12, "maruhug_undraft", pawn);
            Note("undrafted, 12 ticks: " + WalkFigures.TailHugStateForTest(pawn));
            yield return Ticks(100, "maruhug_undraft", pawn);
            Note("undrafted: " + WalkFigures.TailHugStateForTest(pawn));
            Check("maruhug_back", WalkFigures.TailHugForTest(pawn) > 0.9f, WalkFigures.TailHugStateForTest(pawn));
            // Hit: a flinch laid over the arms while the tail stays.
            pawn.TakeDamage(new DamageInfo(DamageDefOf.Blunt, 1f));
            yield return Ticks(6, "maruhug_hit", pawn);
            Note("hit, 6 ticks: " + WalkFigures.TailHugStateForTest(pawn));
            yield return Ticks(60, "maruhug_hit", pawn);
            // A load: the carry takes the arms and the tail lets go.
            Thing steel = ThingMaker.MakeThing(ThingDefOf.Steel);
            steel.stackCount = 20;
            bool took = pawn.carryTracker.innerContainer.TryAdd(steel);
            yield return Ticks(3, "maruhug_load", pawn);
            Note("carrying (" + took + ", " + (pawn.carryTracker.CarriedThing != null ? pawn.carryTracker.CarriedThing.LabelShort : "nothing") + "), 3 ticks: " + WalkFigures.TailHugStateForTest(pawn));
            yield return Ticks(60, "maruhug_load", pawn);
            Note("carrying: " + WalkFigures.TailHugStateForTest(pawn));
            Check("maruhug_load_lets_go", WalkFigures.TailHugForTest(pawn) < 0.05f, WalkFigures.TailHugStateForTest(pawn));
            Thing dropped;
            pawn.carryTracker.TryDropCarriedThing(pawn.Position, ThingPlaceMode.Near, out dropped);
            yield return Ticks(100, "maruhug_after", pawn);
            Note("set down: " + WalkFigures.TailHugStateForTest(pawn));
            WalkFigures.TestTailHug.Clear();
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
        }

        // Maru Race's fur legs (RaceCoats.cs): two undressed Maru, the second given Gene_Maru_nonfur (Ancestral Form, no fur),
        // from the front, side and back, with the hand-made coat, the coat painted from the body sprite and the plain body.
        // Wants M3AT_ADD_MODS="erdelf.humanoidalienraces vamv.maruracemod nslm.maru.facialanimation".
        private static IEnumerator RaceCoatTest()
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Maru");
            PawnKindDef kind = RaceKindOf(def);
            GeneDef nonfur = DefDatabase<GeneDef>.GetNamedSilentFail("Gene_Maru_nonfur");
            if (kind == null)
            {
                Check("racecoat", false, "needs Maru Race: M3AT_ADD_MODS=\"erdelf.humanoidalienraces vamv.maruracemod\"");
                yield break;
            }
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            int modeWas = WalkFigures.RaceCoatMode;
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261130);
            try
            {
                for (int i = 0; i < 2; i++)
                {
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedGender: Gender.Female));
                    pawn.equipment.DestroyAllEquipment();
                    foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                    {
                        pawn.apparel.Remove(worn);
                        worn.Destroy();
                    }
                    if (nonfur != null && pawn.genes != null)
                    {
                        Gene has = pawn.genes.GetGene(nonfur);
                        if (i == 1 && has == null)
                        {
                            pawn.genes.AddGene(nonfur, false);
                        }
                        else if (i == 0 && has != null)
                        {
                            pawn.genes.RemoveGene(has);
                        }
                    }
                    Spawn(pawn, middle + new IntVec3(6 * i - 3, 0, 0));
                    pawn.Rotation = Rot4.South;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    Hold(pawn);
                    pawns.Add(pawn);
                }
            }
            finally
            {
                Rand.PopState();
            }
            Check("racecoat_furred", WalkFigures.RaceCoatOf(pawns[0]) == "maru", "pawn 0's coat " + (WalkFigures.RaceCoatOf(pawns[0]) ?? "none"));
            Check("racecoat_nonfur", nonfur == null || WalkFigures.RaceCoatOf(pawns[1]) == null, "pawn 1 (Ancestral Form) " + (WalkFigures.RaceCoatOf(pawns[1]) ?? "none"));
            Look(pawns[0], 0f);
            yield return Ticks(30, "racecoat", pawns[0]);
            string[] modes = { "made", "sprite", "plain" };
            float[] yaws = { 0f, 90f, 180f };
            string[] views = { "front", "side", "back" };
            lookDistance = 2.2f;
            lookHeight = 0.6f;
            lookPitch = 12f;
            oneView = true;
            for (int mode = 0; mode < 3; mode++)
            {
                WalkFigures.RaceCoatMode = mode;
                yield return Ticks(5, "racecoat", pawns[0]);   // (the sprite painting is made on the first draw)
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawns[0], yaws[k]);
                    yield return Ticks(2, "racecoat", pawns[0]);
                    yield return Shot(modes[mode] + "_" + views[k]);
                }
            }
            WalkFigures.RaceCoatMode = 0;
            Look(pawns[1], 0f);
            yield return Ticks(2, "racecoat", pawns[1]);
            yield return Shot("ancestral_front");
            oneView = false;
            WalkFigures.RaceCoatMode = modeWas;
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
        }

        // A Milira as generated and one given a named character's backstory (Milira Imperium's Amy), with its expansions'
        // named hair add-ons loaded (player report, Nov 2026): HAR makes every add-on's graphic whatever its conditions, so
        // each was laid with all ~15 named characters' hair, under a 543 character cache name Windows couldn't save, and
        // rebuilt every frame. Checks each stand-in is only its own add-ons (HairBuilder.DrawsFor), the name is short, and
        // the hair is built and read back from the cache once.
        private static IEnumerator NamedHairTest()
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Milira_Race");
            PawnKindDef kind = RaceKindOf(def);
            BackstoryDef amy = DefDatabase<BackstoryDef>.GetNamedSilentFail("Milira_ImperiumBackstoryAdult_04_OC");
            if (kind == null || amy == null)
            {
                Check("namedhair", false, "needs Milira and Milira Imperium: M3AT_ADD_MODS=\"ancot.milirarace ariandel.miliraimperium ...\" (race " + (kind != null) + ", Amy's backstory " + (amy != null) + ")");
                yield break;
            }
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261130);
            try
            {
                for (int i = 0; i < 2; i++)
                {
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedGender: Gender.Female));
                    pawn.equipment.DestroyAllEquipment();
                    foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                    {
                        if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead))
                        {
                            pawn.apparel.Remove(worn);
                            worn.Destroy();
                        }
                    }
                    if (i == 1)
                    {
                        pawn.story.Adulthood = amy;
                    }
                    else if (pawn.story.Adulthood != null && pawn.story.Adulthood.defName.EndsWith("_OC"))
                    {
                        pawn.story.Adulthood = null;   // (not a named character's by chance)
                    }
                    Spawn(pawn, middle + new IntVec3(2 * i - 1, 0, 0));
                    pawn.Rotation = Rot4.South;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    Hold(pawn);
                    pawns.Add(pawn);
                }
            }
            finally
            {
                Rand.PopState();
            }
            Look(pawns[0], 0f);
            yield return Ticks(30, "namedhair", pawns[0]);   // (HAR makes its add-on graphics as the pawn is first rendered)
            string[] names = { "plain", "amy" };
            HairDef[] drawn = new HairDef[2];
            for (int i = 0; i < 2; i++)
            {
                drawn[i] = HairBuilder.HairOf(pawns[i]);
                string path = drawn[i] != null ? drawn[i].texPath : "";
                string file = System.IO.Path.GetFileName(path);
                Note(names[i] + ": " + pawns[i].LabelShort + ", adulthood " + (pawns[i].story.Adulthood != null ? pawns[i].story.Adulthood.defName : "none") + ", hair drawn as " + path);
                Check("namedhair_" + names[i] + "_short", file.Length > 0 && file.Length <= 120, file.Length + " characters: " + file);
                bool hasAmy = path.Contains("MiliraHairAmy");
                bool hasOthers = new[] { "Dellin", "Lumi", "Kindseal", "Remiel", "Christina", "Huibing", "Katia", "Linhe", "Luselyte", "Lydia", "Micha", "QingNiao", "Sariel" }.Any(n => path.Contains("MiliraHair" + n) || path.Contains("MiliraHairBG" + n));
                Check("namedhair_" + names[i] + "_own", path.StartsWith("M3AT_HAR/") && !hasOthers && (i == 1 ? hasAmy : !hasAmy), path);
            }
            for (int wait = 0; wait < 90; wait++)
            {
                bool all = true;
                for (int i = 0; i < 2; i++)
                {
                    all &= drawn[i] != null && WalkFigures.HairBuilt(drawn[i]);
                }
                if (all)
                {
                    break;
                }
                yield return Ticks(1, "namedhair", pawns[0]);
                yield return WaitReal(1f);
            }
            for (int i = 0; i < 2; i++)
            {
                Check("namedhair_" + names[i] + "_built", drawn[i] != null && WalkFigures.HairBuilt(drawn[i]), "built and read back from the cache");
            }
            lookDistance = 1.3f;
            lookHeight = 0.9f;
            lookPitch = 12f;
            float[] yaws = { 0f, 35f, 90f, 180f };
            string[] views = { "front", "three_quarter", "side", "back" };
            for (int i = 0; i < 2; i++)
            {
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawns[i], yaws[k]);
                    yield return Ticks(2, "namedhair", pawns[i]);
                    yield return Shot(names[i] + "_" + views[k]);
                }
            }
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
        }

        // A pawn kind of the race, or null.
        private static PawnKindDef RaceKindOf(ThingDef def)
        {
            PawnKindDef kind = def == null ? null : DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race == def);
            if (kind == null && def != null && def.race != null && def.race.Humanlike)
            {
                // A race no kind spawns (Milira's Milian_Race, made only when a Milian mech is humanized, by a kind
                // retargeted at runtime): a copy of a kind from its mod with the race swapped, not added to the database.
                PawnKindDef from = DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race != null && k.race.race != null && k.race.race.Humanlike
                    && k.race.modContentPack == def.modContentPack);
                if (from != null)
                {
                    kind = (PawnKindDef)typeof(object).GetMethod("MemberwiseClone", BindingFlags.NonPublic | BindingFlags.Instance).Invoke(from, null);
                    kind.race = def;
                }
            }
            return kind;
        }

        private static IEnumerator RaceStills(string race)
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(race);
            PawnKindDef kind = RaceKindOf(def);
            if (kind == null)
            {
                Check("race", false, "no race " + race + " with a pawn kind (its mod off?)");
                yield break;
            }
            Note("race " + race + ", kind " + kind.defName);
            // A race with no IsoRim alien pack is a card unless the otherRaces option makes it a figure (OtherRaces.cs).
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261117);
            try
            {
                for (int i = 0; i < 4; i++)
                {
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true));
                    pawn.equipment.DestroyAllEquipment();
                    // Bare heads, so the race's ears (AddonParts.cs) and hair show.
                    foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                    {
                        if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead))
                        {
                            pawn.apparel.Remove(worn);
                            worn.Destroy();
                        }
                    }
                    Spawn(pawn, middle + new IntVec3(2 * i - 3, 0, 0));
                    pawn.Rotation = Rot4.South;
                    Hold(pawn);
                    pawns.Add(pawn);
                    HairDef drawn = HairBuilder.HairOf(pawn);
                    Note("pawn " + i + ": hairstyle " + (pawn.story.hairDef != null ? pawn.story.hairDef.defName : "none") + ", drawn as " + (drawn != null ? drawn.texPath : "none")
                        + ", head " + (pawn.story.headType != null ? pawn.story.headType.graphicPath : "none")
                        + ", body type " + (pawn.story.bodyType != null ? pawn.story.bodyType.defName : "none") + ", " + pawn.gender
                        + ", FA faces: " + FaceTypesOf(pawn));
                    Check("race_figure_" + i, IsoRim.Api.FigureModeOf(pawn) != IsoRim.FigureMode.Card, "IsoRim draws it as " + IsoRim.Api.FigureModeOf(pawn));
                    // A grown pawn is drawn grown: a race whose life stage list ends in one no pawn ages into (Character
                    // Editor's at float.MaxValue, Maru Race's eternal child at 9999) once drew every grown pawn as a newborn.
                    float grownAge;
                    float growth = WalkFigures.GrowthForTest(pawn, out grownAge);
                    string stage = pawn.ageTracker.CurLifeStage != null ? pawn.ageTracker.CurLifeStage.defName + " (" + pawn.ageTracker.CurLifeStage.developmentalStage + ")" : "none";
                    Note("pawn " + i + ": age " + pawn.ageTracker.AgeBiologicalYearsFloat.ToString("0.0") + ", stage " + stage + ", grown at " + grownAge.ToString("0.##")
                        + ", growth " + growth.ToStringPercent() + ", size " + WalkFigures.SizeOfForTest(pawn).ToString("F3"));
                    if (pawn.DevelopmentalStage.Adult() && grownAge > 0f && pawn.ageTracker.AgeBiologicalYearsFloat >= grownAge)
                    {
                        Check("race_grown_" + i, growth > 0.99f, "growth " + growth.ToStringPercent() + " at " + pawn.ageTracker.AgeBiologicalYearsFloat.ToString("0.0") + ", grown at " + grownAge);
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            // A human with the cat ears gene beside them, to compare the ears in the same light.
            GeneDef catEars = DefDatabase<GeneDef>.GetNamedSilentFail("Ears_Cat");
            Pawn human = null;
            if (catEars != null)
            {
                human = NewPawn(middle + new IntVec3(5, 0, 0), null);
                human.genes.AddGene(catEars, true);
                Hold(human);
            }
            Look(pawns[0], 0f);
            yield return Ticks(5, "race", pawns[0]);
            for (int i = 0; i < pawns.Count; i++)
            {
                Note("pawn " + i + " drawn: FA faces " + FaceTypesOf(pawns[i]));
            }
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            // Each pawn's face close from the front, and the mod each face part's art comes from (FaceLayers.ModOf).
            for (int i = 0; i < pawns.Count; i++)
            {
                lookDistance = 0.7f;
                lookHeight = 1.05f;
                lookPitch = 5f;
                Look(pawns[i], 0f);
                FaceLayers.TuneWatched = pawns[i];
                yield return Ticks(3, "race", pawns[i]);
                FaceLayers.TakeTuneNotes();
                foreach (KeyValuePair<FaceLayers.FaceMod, List<string>> n in FaceLayers.TuneNotes)
                {
                    Note("pawn " + i + " face from " + n.Key.key + " (" + (n.Key.label ?? "unknown") + "): " + string.Join(", ", n.Value));
                }
                yield return Shot(i + "_face");
            }
            FaceLayers.TuneWatched = null;
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                HairDef drawn = HairBuilder.HairOf(pawn);
                string parts = WalkFigures.RacePartNames(pawn);
                Note("pawn " + i + " race parts: " + (parts.Length > 0 ? parts : "none"));
                if (i == 0)
                {
                    WalkFigures.SaveRaceParts(pawn, outDir, "part");   // the pictures each was built from
                }
                // A race whose hair is HAR add-ons (Kiiro) is drawn by a stand-in hairstyle; any other by its own.
                Check("race_hair_" + i, drawn != null, "drawn as " + (drawn != null ? drawn.texPath : "none") + (drawn != null && drawn != pawn.story.hairDef ? " (add-on hair)" : ""));
                lookDistance = 1.3f;
                lookHeight = 0.9f;
                lookPitch = 12f;
                float[] yaws = { 0f, 35f, 90f, 180f };
                string[] names = { "front", "three_quarter", "side", "back" };
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawn, yaws[k]);
                    yield return Ticks(2, "race", pawn);
                    yield return Shot(i + "_" + names[k]);
                }
                lookDistance = 2.2f;
                lookHeight = 0.6f;
                lookPitch = 55f;
                Look(pawn, 20f);
                yield return Ticks(2, "race", pawn);
                yield return Shot(i + "_isorim");
                if (i < 2)
                {
                    // The ears close, and the tail from behind and the side.
                    lookDistance = 0.8f;
                    lookHeight = 1.2f;
                    lookPitch = 15f;
                    Look(pawn, 25f);
                    yield return Ticks(2, "race", pawn);
                    yield return Shot(i + "_ears");
                    lookDistance = 1.3f;
                    lookHeight = 0.5f;
                    lookPitch = 10f;
                    Look(pawn, 140f);
                    yield return Ticks(2, "race", pawn);
                    yield return Shot(i + "_tail");
                }
            }
            if (human != null)
            {
                lookDistance = 0.8f;
                lookHeight = 1.2f;
                lookPitch = 15f;
                Look(human, 25f);
                yield return Ticks(2, "race", human);
                yield return Shot("human_cat_ears");
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
        }

        // Faces only (racefaces): three pawns of each race the test runs know (those loaded) and two humans beside them,
        // each face close from the front and three quarters, to compare how each race's face mod reads on the chibi.
        private static readonly string[] FaceRaces = { "Human", "Ratkin", "Wolfein_Race", "Milira_Race", "Kiiro_Race" };
        private const int FacesPerRace = 2;

        // humanfaces: eight humans alone, each face from the front and with the mouth open (run with M3AT_SKIP_MODS to see the
        // faces some face mod leaves, the retexture's left out).
        // covers: racecovers, the lid cover and each head cover and emotion forced, in Facial Animation's skin colour and in
        // the head's (FaceLayers.TestFaCover, SkinOverlays), close up and from the play camera.
        // Mod options set for one run from a launch setting (name: e.g. M3AT_FACEOPTS="sharpFaceArt=false,celFace=false"),
        // each a Settings field by its name, noted in the report; returns what they were, for PutTestOptionsBack.
        private static Dictionary<System.Reflection.FieldInfo, object> SetTestOptions(string name)
        {
            Dictionary<System.Reflection.FieldInfo, object> were = new Dictionary<System.Reflection.FieldInfo, object>();
            string spec = LaunchEnv.Get(name);
            if (string.IsNullOrEmpty(spec))
            {
                return were;
            }
            foreach (string pair in spec.Split(','))
            {
                string[] kv = pair.Split('=');
                System.Reflection.FieldInfo f = kv.Length == 2 ? typeof(Settings).GetField(kv[0].Trim()) : null;
                if (f == null)
                {
                    Note("no option " + pair + " (" + name + ")");
                    continue;
                }
                were[f] = f.GetValue(SettingsMod.Settings);
                f.SetValue(SettingsMod.Settings, Convert.ChangeType(kv[1].Trim(), f.FieldType, System.Globalization.CultureInfo.InvariantCulture));
                Note("option " + f.Name + " = " + f.GetValue(SettingsMod.Settings) + " for the run (" + name + ")");
            }
            return were;
        }

        private static void PutTestOptionsBack(Dictionary<System.Reflection.FieldInfo, object> were)
        {
            foreach (KeyValuePair<System.Reflection.FieldInfo, object> kv in were)
            {
                kv.Key.SetValue(SettingsMod.Settings, kv.Value);
            }
        }

        private static IEnumerator RaceFacesTest(string[] faceRaces, int perRace, bool compare, bool covers = false)
        {
            Dictionary<System.Reflection.FieldInfo, object> optionsWere = SetTestOptions("M3AT_FACEOPTS");
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            // covers: the faces Facial Animation's, through FaceLayers, not a race pack's own (the Wolfein pack's flat face
            // is the default for its race); every pack's Face choice back to its default at the end.
            List<string> facePacks = covers ? ContentSources.Packs().Select(a => a.packageId).ToList() : new List<string>();
            foreach (string id in facePacks)
            {
                ContentSources.Set(id, ContentPart.Face, false);
                Note("face of " + id + " set to M3AT's for the run");
            }
            List<Pawn> pawns = new List<Pawn>();
            List<string> labels = new List<string>();
            Rand.PushState(20261122);
            try
            {
                int n = 0;
                foreach (string race in faceRaces)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(race);
                    PawnKindDef kind = def == null ? null : race == "Human" ? PawnKindDefOf.Colonist : DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race == def);
                    if (kind == null)
                    {
                        Note("no race " + race);
                        continue;
                    }
                    for (int i = 0; i < (race == "Human" && compare ? 1 : perRace); i++)
                    {
                        Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true,
                            fixedBiologicalAge: 22f + 4f * (i % 3), fixedChronologicalAge: 22f + 4f * (i % 3), fixedGender: i % 2 == 1 ? Gender.Male : Gender.Female));
                        pawn.equipment.DestroyAllEquipment();
                        foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                        {
                            if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead) || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead)
                                || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.Eyes))
                            {
                                pawn.apparel.Remove(worn);
                                worn.Destroy();
                            }
                        }
                        Spawn(pawn, middle + new IntVec3(2 * (n % 8) - 7, 0, 3 * (n / 8) - 2));
                        pawn.Rotation = Rot4.South;
                        Hold(pawn);
                        pawns.Add(pawn);
                        labels.Add(race + "_" + i);
                        n++;
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            Look(pawns[0], 0f);
            yield return Ticks(5, "racefaces", pawns[0]);
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            for (int i = 0; i < pawns.Count; i++)
            {
                lookDistance = 0.75f;
                lookHeight = 1.05f;
                lookPitch = 5f;
                Look(pawns[i], 0f);
                FaceLayers.TuneWatched = pawns[i];
                FaceLayers.TestPaths.Clear();
                FaceLayers.TuneNotes.Clear();   // else a face a race pack draws shows the last pawn's mods
                yield return Ticks(3, "racefaces", pawns[i]);
                foreach (string path in FaceLayers.TestPaths.Distinct())
                {
                    Note(labels[i] + " layer " + path);
                }
                Note(labels[i] + " FA face types: " + FaceTypesOf(pawns[i]) + "; FA defs for its race: " + FaRaceDefsOf(pawns[i].def.defName));
                FaceLayers.TakeTuneNotes();
                foreach (KeyValuePair<FaceLayers.FaceMod, List<string>> note in FaceLayers.TuneNotes)
                {
                    Note(labels[i] + " face from " + note.Key.key + ": " + string.Join(", ", note.Value));
                }
                // Before (the mouths as the race's mod draws them, at its size) and after (FaceRestyle.cs).
                bool inkWas = SettingsMod.Settings.raceMouthInk;
                if (compare)
                {
                    SettingsMod.Settings.raceMouthInk = false;
                    FaceLayers.TestNoMouthFit = true;
                    yield return Ticks(2, "racefaces", pawns[i]);
                    yield return Shot(labels[i] + "_before");
                    SettingsMod.Settings.raceMouthInk = inkWas;
                    FaceLayers.TestNoMouthFit = false;
                }
                if (covers)
                {
                    string[] shapes = { "none", "blush", "cold", "hot", "cheerful", "gloomy" };
                    foreach (string shape in shapes)
                    {
                        bool emotion = shape == "cheerful" || shape == "gloomy";
                        FaceLayers.TestHeadShape = shape != "none" && !emotion ? shape : null;
                        FaceLayers.TestEmotionShape = emotion ? shape : null;
                        foreach (bool fixedColour in new[] { false, true })
                        {
                            FaceLayers.TestFaCover = !fixedColour;
                            FaceLayers.SkinOverlays = fixedColour;
                            yield return Ticks(2, "racefaces", pawns[i]);
                            yield return Shot(labels[i] + "_" + shape + (fixedColour ? "_head" : "_fa"));
                        }
                    }
                    FaceLayers.TestHeadShape = FaceLayers.TestEmotionShape = null;
                    FaceLayers.TestFaCover = false;
                    FaceLayers.SkinOverlays = false;
                    lookDistance = 1.6f;
                    lookHeight = 0.8f;
                    lookPitch = 30f;
                    Look(pawns[i], 25f);
                    foreach (bool fixedColour in new[] { false, true })
                    {
                        FaceLayers.TestFaCover = !fixedColour;
                        yield return Ticks(2, "racefaces", pawns[i]);
                        yield return Shot(labels[i] + "_play" + (fixedColour ? "_head" : "_fa"));
                    }
                    FaceLayers.TestFaCover = false;
                    continue;
                }
                FaceLayers.TestMouthOpen = true;
                yield return Ticks(2, "racefaces", pawns[i]);
                yield return Shot(labels[i] + "_open");
                FaceLayers.TestMouthOpen = false;
                yield return Ticks(2, "racefaces", pawns[i]);
                yield return Shot(labels[i] + "_front");
                if (!compare)
                {
                    // The blush and the gloomy shadow forced, with their eye areas moved with the eyes and as Facial
                    // Animation places them (FaceAreas.cs).
                    // Only some head types have a blush picture (Experimentals' and the retexture's Normal, Pointy and Square),
                    // so the head is made Normal for these shots.
                    foreach (ThingComp comp in pawns[i].AllComps)
                    {
                        if (comp.GetType().Name == "HeadControllerComp")
                        {
                            comp.GetType().GetProperty("FaceTypeDefName").SetValue(comp, "HeadNormal");
                            comp.GetType().GetMethod("ReloadIfNeed").Invoke(comp, null);
                        }
                    }
                    foreach (string shape in new[] { "blush", "gloomy" })
                    {
                        FaceLayers.TestHeadShape = shape == "blush" ? shape : null;
                        FaceLayers.TestEmotionShape = shape == "gloomy" ? shape : null;
                        foreach (bool areas in new[] { true, false })
                        {
                            FaceLayers.TestNoAreas = !areas;
                            yield return Ticks(2, "racefaces", pawns[i]);
                            yield return Shot(labels[i] + "_" + shape + (areas ? "" : "_unmoved"));
                        }
                    }
                    FaceLayers.TestHeadShape = FaceLayers.TestEmotionShape = null;
                    FaceLayers.TestNoAreas = false;
                    continue;
                }
                lookDistance = 1.6f;
                lookHeight = 0.8f;
                lookPitch = 30f;
                Look(pawns[i], 25f);
                yield return Ticks(2, "racefaces", pawns[i]);
                yield return Shot(labels[i] + "_play");
            }
            FaceLayers.TuneWatched = null;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            PutTestOptionsBack(optionsWere);
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
            foreach (string id in facePacks)
            {
                ContentSources.Set(id, ContentPart.Face, null);
            }
        }

        // The dev window's all-faces sliders (FaceDevTune.cs): a human and a Wolfein (else any other race) close from the
        // front, untouched, then with each group pushed, so each picture should differ from the first only in that group.
        private static IEnumerator FaceDevTest()
        {
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            SettingsMod.Settings.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261122);
            try
            {
                foreach (string race in new[] { "Human", "Wolfein_Race" })
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(race);
                    PawnKindDef kind = def == null ? null : race == "Human" ? PawnKindDefOf.Colonist : DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race == def);
                    if (kind == null)
                    {
                        continue;
                    }
                    Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true, fixedBiologicalAge: 22f, fixedChronologicalAge: 22f, fixedGender: Gender.Female));
                    pawn.equipment.DestroyAllEquipment();
                    pawn.apparel.DestroyAll();
                    pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;   // nothing over the eyes
                    Spawn(pawn, middle + new IntVec3(3 * pawns.Count, 0, 0));
                    pawn.Rotation = Rot4.South;
                    Hold(pawn);
                    pawns.Add(pawn);
                }
            }
            finally
            {
                Rand.PopState();
            }
            Vector3 none = new Vector3(0f, 0f, 1f);
            Vector3[][] cases =
            {
                new[] { none, none, none },
                new[] { none, new Vector3(0.02f, 0.015f, 1.3f), none },
                new[] { new Vector3(0.03f, 0.03f, 1.15f), none, none },
                new[] { none, none, new Vector3(0.02f, -0.02f, 1.6f) },
            };
            string[] names = { "untouched", "eyes_up_out_bigger", "face_right_up_bigger", "mouth_right_down_bigger" };
            for (int i = 0; i < pawns.Count; i++)
            {
                lookDistance = 0.75f;
                lookHeight = 1.05f;
                lookPitch = 5f;
                Look(pawns[i], 0f);
                yield return Ticks(5, "facedev", pawns[i]);
                for (int c = 0; c < cases.Length; c++)
                {
                    FaceLayers.DevFace = cases[c][0];
                    FaceLayers.DevEyes = cases[c][1];
                    FaceLayers.DevMouth = cases[c][2];
                    yield return Ticks(2, "facedev", pawns[i]);
                    yield return Shot(pawns[i].def.defName + "_" + names[c]);
                }
            }
            FaceLayers.DevFace = FaceLayers.DevEyes = FaceLayers.DevMouth = none;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            SettingsMod.Settings.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
        }

        // The cat ears gene's ears (CatEars.cs, EarLining.cs) on a dark-haired and a ginger pawn, close from the front, three
        // quarters, the side and above, to see the lining's pale patch fade out toward the rim and the tip.
        // catears_<gene> (catears_Ears_Floppy, catears_Ears_Pig): the same with that ear gene.
        private static IEnumerator CatEarsTest(string geneName)
        {
            GeneDef gene = DefDatabase<GeneDef>.GetNamedSilentFail(geneName);
            if (gene == null)
            {
                Check("catears", false, "no " + geneName + " gene (Biotech off?)");
                yield break;
            }
            Color[] hairs = { new Color(0.2f, 0.16f, 0.14f), new Color(0.85f, 0.45f, 0.2f) };
            string[] names = { "dark", "ginger" };
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261124);
            try
            {
                for (int i = 0; i < hairs.Length; i++)
                {
                    pawns.Add(NewPawn(middle + new IntVec3(3 * (i % 6), 0, 3 * (i / 6)), null));   // rows of six
                }
            }
            finally
            {
                Rand.PopState();
            }
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                pawn.genes.AddGene(gene, true);
                pawn.story.HairColor = hairs[i];
                pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bob") ?? pawn.story.hairDef;
                foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                {
                    if (worn.def.apparel.layers.Any(l => l == ApparelLayerDefOf.Overhead || l == ApparelLayerDefOf.EyeCover))
                    {
                        pawn.apparel.Remove(worn);
                        worn.Destroy();
                    }
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                pawn.Rotation = Rot4.South;
                Hold(pawn);
            }
            Look(pawns[0], 0f);
            yield return Ticks(5, "catears", pawns[0]);
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            float[] yaws = { 0f, 30f, 60f, 90f, 150f };
            string[] views = { "front", "three_quarter", "turned", "side", "behind" };   // (behind: a floppy ear's lining faces the head)
            for (int i = 0; i < pawns.Count; i++)
            {
                lookDistance = 0.75f;
                lookHeight = 1.2f;
                lookPitch = 8f;
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawns[i], yaws[k]);
                    yield return Ticks(3, "catears", pawns[i]);
                    yield return Shot(names[i] + "_" + views[k]);
                }
                lookPitch = 35f;
                Look(pawns[i], 20f);
                yield return Ticks(3, "catears", pawns[i]);
                yield return Shot(names[i] + "_above");
                Check("catears_" + names[i], pawns[i].genes.HasActiveGene(gene), geneName + " active");
            }
        }

        // Another mod's gene parts built from their pictures (AddonParts.cs, BuiltGene) on humans: AFU Cosmetic Gene
        // Expanded's ears, horns and tails (wants M3AT_ADD_MODS="telardo.BetterGeneGraphicsFramework
        // JintuziLamian.Gene.XenoCosmetic"), else any loaded mod's genes with parts. A pawn a pair (a head part and a body
        // part), bareheaded, from the front, three quarters, the side and behind; each part's triangles in the report and
        // its pictures saved for the first pawn; checks something was built (or, for genes mapped to M3AT's own parts,
        // TunedGenes.cs, that those are drawn) and the chibi's own ears are off under built or mapped ears. The last four
        // pairs are mapped: cat ears and the lovely cat tail as ours, the lovely and leopard cat ears as Kiiro's and
        // Maru's, fox parts as Miho's, rat parts as Ratkin's.
        private static readonly string[][] ModGenePairs =
        {
            new[] { "AFU_HA_LongHairRabbitEar", "AFU_BA_RabbitTail" },
            new[] { "AFU_HA_ElfEar", "AFU_BA_NineTailedFox" },
            new[] { "AFU_HA_SpikedHorn", "AFU_BA_SpikedLizardTail" },
            new[] { "AFU_HA_CatEar", "AFU_BA_LovelyCatTail" },
            new[] { "AFU_HA_LoverlyCatEar", "AFU_BA_FoxTail" },
            new[] { "AFU_HA_LeopardCatEar", "AFU_BA_RatTail" },
            new[] { "AFU_HA_RatEar", "AFU_BA_FluffyFoxTail" },
        };

        private static void ModGeneNodes(PawnRenderNode n, List<string> into)
        {
            if (n == null)
            {
                return;
            }
            if (n.gene != null || n.hediff != null || n.GetType().Assembly != typeof(PawnRenderNode).Assembly)
            {
                Graphic g = n.PrimaryGraphic;
                into.Add(n.GetType().Name + (n.gene != null ? " gene " + n.gene.def.defName : "") + (n.hediff != null ? " hediff " + n.hediff.def.defName : "")
                    + " " + (g != null ? g.path : "no graphic"));
            }
            if (n.children != null)
            {
                foreach (PawnRenderNode c in n.children)
                {
                    ModGeneNodes(c, into);
                }
            }
        }

        // Ascension or Fall's halos (Workshop 3730650298, wants M3AT_ADD_MODS="com.ascensionandfall.rimworld.mod"): its own
        // render nodes (HaloCore, HaloOutline), glowing, on a human's head, drawn as glow cards (ForeignNode in
        // AddonParts.cs). A pawn each: ascended with a circle and a crown, fallen with a spiral, unstable, and one with
        // none, from four sides and close on the head.
        private static IEnumerator HalosTest()
        {
            string[][] cases = { new[] { "AF_Ascension", "Circle" }, new[] { "AF_Ascension", "Crown" }, new[] { "AF_Fall", "Spiral" }, new[] { "AF_UnstableHalo", "" }, new[] { "", "" } };
            if (DefDatabase<HediffDef>.GetNamedSilentFail("AF_Ascension") == null)
            {
                Check("halos", false, "Ascension or Fall isn't loaded");
                yield break;
            }
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261202);
            try
            {
                for (int i = 0; i < cases.Length; i++)
                {
                    pawns.Add(NewPawn(middle + new IntVec3(3 * i, 0, 0), null));
                }
            }
            finally
            {
                Rand.PopState();
            }
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                {
                    if (worn.def.apparel.layers.Any(l => l == ApparelLayerDefOf.Overhead || l == ApparelLayerDefOf.EyeCover))
                    {
                        pawn.apparel.Remove(worn);
                        worn.Destroy();
                    }
                }
                if (cases[i][0].Length > 0)
                {
                    Hediff h = HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamed(cases[i][0]), pawn);
                    FieldInfo shape = h.GetType().GetField("shape");
                    if (shape != null && cases[i][1].Length > 0)
                    {
                        shape.SetValue(h, Enum.Parse(shape.FieldType, cases[i][1]));
                    }
                    pawn.health.AddHediff(h);
                    if (shape != null && cases[i][1].Length > 0)
                    {
                        shape.SetValue(h, Enum.Parse(shape.FieldType, cases[i][1]));   // (again, in case adding it picked one)
                    }
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                pawn.Rotation = Rot4.South;
                Hold(pawn);
            }
            Look(pawns[0], 0f);
            yield return Ticks(5, "halos", pawns[0]);
            float[] yaws = { 0f, 35f, 90f, 180f };
            string[] views = { "front", "three_quarter", "side", "back" };
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                List<string> nodes = new List<string>();
                ModGeneNodes(pawn.Drawer.renderer.renderTree.rootNode, nodes);
                Note("nodes " + i + " (" + string.Join(" ", cases[i]) + "): " + string.Join("; ", nodes));
                lookDistance = 2.2f;
                lookHeight = 0.8f;
                lookPitch = 12f;
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawn, yaws[k]);
                    yield return Ticks(3, "halos", pawn);
                    yield return Shot(i + "_" + views[k]);
                }
                lookDistance = 1.25f;
                lookHeight = 1.3f;
                lookPitch = 8f;
                Look(pawn, 30f);
                yield return Ticks(3, "halos", pawn);
                yield return Shot(i + "_head");
                // As the game is played: IsoRim's usual camera, high and pitched down.
                lookDistance = 5f;
                lookHeight = 0.8f;
                lookPitch = 50f;
                Look(pawn, 20f);
                yield return Ticks(3, "halos", pawn);
                yield return Shot(i + "_play");
                string parts = WalkFigures.RacePartNames(pawn);
                Note("pawn " + i + " parts: " + (parts.Length > 0 ? parts : "none"));
                bool glows = parts.Contains("a glow card");
                Check("halos_" + i, cases[i][0].Length > 0 ? glows : !glows, string.Join(" ", cases[i]) + ": " + (parts.Length > 0 ? parts : "nothing gathered"));
            }
        }

        private static IEnumerator ModGenesTest()
        {
            List<GeneDef[]> pairs = new List<GeneDef[]>();
            // M3AT_GENES="A+B C@Thin ...": the genes to try instead, a pawn a group (genes of the same pawn joined by +),
            // with @ and a BodyTypeDef's name after a group for that body type (parts are laid on the body's own sprite).
            // A gene can have =<picture's file name> after it, for the model that picture picks (GenePictures.cs).
            // M3AT_NO_GENE_MODELS=1: without M3AT's models of mods' genes, to compare. M3AT_GENES_DOWN=1: also lying downed.
            if (LaunchEnv.Get("M3AT_NO_GENE_MODELS") == "1")
            {
                WalkFigures.DropGeneModels();
            }
            List<string[]> pictures = new List<string[]>();
            List<BodyTypeDef> bodies = new List<BodyTypeDef>();
            string chosen = LaunchEnv.Get("M3AT_GENES");
            string[][] groups = string.IsNullOrEmpty(chosen) ? ModGenePairs
                : chosen.Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries).Select(g => g.Split('+')).ToArray();
            foreach (string[] pair in groups)
            {
                string[] last = pair[pair.Length - 1].Split('@');
                GeneDef[] defs = pair.Select(n => DefDatabase<GeneDef>.GetNamedSilentFail(n.Split('@', '=')[0])).Where(d => d != null).ToArray();
                if (defs.Length > 0)
                {
                    pairs.Add(defs);
                    pictures.Add(pair.Select(n => n.Split('@')[0]).Where(n => n.Contains('=')).ToArray());
                    bodies.Add(last.Length > 1 ? DefDatabase<BodyTypeDef>.GetNamedSilentFail(last[1]) : null);
                }
            }
            if (pairs.Count == 0)
            {
                // No AFU: up to four of any mod's genes with parts, one a pawn.
                foreach (GeneDef d in DefDatabase<GeneDef>.AllDefsListForReading.Where(WalkFigures.BuiltGene).Take(4))
                {
                    pairs.Add(new[] { d });
                }
            }
            if (pairs.Count == 0)
            {
                Check("modgenes", false, "no mod's gene with parts loaded (AFU Cosmetic Gene Expanded off?)");
                yield break;
            }
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261129);
            try
            {
                for (int i = 0; i < pairs.Count; i++)
                {
                    pawns.Add(NewPawn(middle + new IntVec3(3 * (i % 6), 0, 3 * (i / 6)), null));   // rows of six
                }
            }
            finally
            {
                Rand.PopState();
            }
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                foreach (GeneDef d in pairs[i])
                {
                    pawn.genes.AddGene(d, true);
                }
                if (i < pictures.Count)
                {
                    foreach (string p in pictures[i])
                    {
                        WalkFigures.TestGenePictures[pawn.thingIDNumber + p.Split('=')[0]] = p.Split('=')[1];
                    }
                }
                if (i < bodies.Count && bodies[i] != null)
                {
                    pawn.story.bodyType = bodies[i];
                }
                pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bob") ?? pawn.story.hairDef;
                foreach (Apparel worn in pawn.apparel.WornApparel.ToList())
                {
                    // Anything over the head (hats, and hoods and masks on other layers) would hide the ears and horns.
                    if (worn.def.apparel.layers.Any(l => l == ApparelLayerDefOf.Overhead || l == ApparelLayerDefOf.EyeCover)
                        || worn.def.apparel.bodyPartGroups.Any(g => g == BodyPartGroupDefOf.FullHead || g == BodyPartGroupDefOf.UpperHead || g == BodyPartGroupDefOf.Eyes))
                    {
                        pawn.apparel.Remove(worn);
                        worn.Destroy();
                    }
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                pawn.Rotation = Rot4.South;
                Hold(pawn);
            }
            Look(pawns[0], 0f);
            yield return Ticks(5, "modgenes", pawns[0]);
            for (int i = 0; i < pawns.Count; i++)
            {
                // The render nodes not the game's own for every pawn, to see why a part wasn't gathered.
                List<string> nodes = new List<string>();
                ModGeneNodes(pawns[i].Drawer.renderer.renderTree.rootNode, nodes);
                Note("nodes " + i + " (" + pawns[i].def.defName + ", " + pawns[i].story.bodyType.defName + "): " + string.Join("; ", nodes));
            }
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            float[] yaws = { 0f, 35f, 90f, 180f };
            string[] views = { "front", "three_quarter", "side", "back" };
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                string label = string.Join("+", pairs[i].Select(d => d.defName));
                lookDistance = 2.2f;   // wide enough for tall ears and a fan of tails
                lookHeight = 0.8f;
                lookPitch = 12f;
                for (int k = 0; k < yaws.Length; k++)
                {
                    Look(pawn, yaws[k]);
                    yield return Ticks(3, "modgenes", pawn);
                    yield return Shot(i + "_" + views[k]);
                }
                lookDistance = 1.25f;
                lookHeight = 1.3f;
                lookPitch = 8f;
                Look(pawn, 30f);
                yield return Ticks(3, "modgenes", pawn);
                yield return Shot(i + "_head");
                string parts = WalkFigures.RacePartNames(pawn);
                Note("pawn " + i + " (" + label + ") parts: " + (parts.Length > 0 ? parts : "none"));
                if (i == 0)
                {
                    WalkFigures.SaveRaceParts(pawn, outDir, "part");
                }
                string mapped = WalkFigures.MappedPartsNote(pawn);
                Note("pawn " + i + " (" + label + ") mapped: " + mapped);
                if (pairs[i].Any(WalkFigures.BuiltGene))
                {
                    Check("modgenes_built_" + i, parts.Contains("triangles") || parts.Contains("wing models"), label + ": " + (parts.Length > 0 ? parts : "nothing gathered"));
                }
                if (pairs[i].Any(d => !WalkFigures.BuiltGene(d) && d.modContentPack != null && !d.modContentPack.IsOfficialMod))
                {
                    // (AFU's elf ears are mapped to the pointed ears key, not an ear file.)
                    Check("modgenes_mapped_" + i, mapped != "none" || WalkFigures.GeneKeysFor(pawn).Contains("Ears_Pointed"), label + ": " + mapped);
                }
                bool ears = pairs[i].Any(d => d.exclusionTags != null && d.exclusionTags.Contains("Ears"));
                if (ears)
                {
                    // Built ears take the chibi's own off; ears mapped to the pointed ears key (AFU's elf ears) reshape them.
                    List<string> keys = WalkFigures.GeneKeysFor(pawn);
                    Check("modgenes_ears_" + i, keys.Contains("No_Human_Ears") || keys.Contains("Ears_Pointed"), label + ": keys " + string.Join(", ", keys));
                }
            }
            if (LaunchEnv.Get("M3AT_GENES_DOWN") == "1")
            {
                // Each downed on the ground, where its tails drape (or fan over it), from its side and above.
                foreach (Pawn pawn in pawns)
                {
                    HealthUtility.AdjustSeverity(pawn, HediffDefOf.Anesthetic, 1f);
                }
                yield return Ticks(240, "modgenes", pawns[0]);
                for (int i = 0; i < pawns.Count; i++)
                {
                    lookDistance = 2.2f;
                    lookHeight = 0.2f;
                    lookPitch = 35f;
                    Look(pawns[i], 60f);
                    // A ragdoll moves on frame time, so stepped paused it stays standing at the start of its fall.
                    yield return Unpaused(pawns[i], () => false, 3f);
                    yield return Shot(i + "_downed");
                    Check("modgenes_downed_" + i, pawns[i].Downed, string.Join("+", pairs[i].Select(d => d.defName)));
                }
            }
        }

        private static IEnumerator FurskinTest()
        {
            GeneDef gene = DefDatabase<GeneDef>.GetNamedSilentFail("Furskin");
            if (gene == null)
            {
                Check("furskin", false, "no Furskin gene (Biotech off?)");
                yield break;
            }
            Rand.PushState(20261115);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.genes.AddGene(gene, true);
            // M3AT_FUR_SKIN=r,g,b (0 to 1): the coat's colour, to see the painting (a dark fur hides it).
            string furSkin = LaunchEnv.Get("M3AT_FUR_SKIN");
            if (!string.IsNullOrEmpty(furSkin))
            {
                string[] c = furSkin.Split(',');
                pawn.story.skinColorOverride = new Color(float.Parse(c[0], System.Globalization.CultureInfo.InvariantCulture),
                    float.Parse(c[1], System.Globalization.CultureInfo.InvariantCulture), float.Parse(c[2], System.Globalization.CultureInfo.InvariantCulture));
            }
            pawn.apparel.DestroyAll();
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 2.0f;
            lookHeight = 0.65f;
            lookPitch = 12f;
            yield return Ticks(10, "furskin", pawn);
            yield return Shot("bare_front");
            Look(pawn, 180f);
            yield return Ticks(2, "furskin", pawn);
            yield return Shot("bare_back");
            lookDistance = 1.1f;
            lookHeight = 0.95f;
            Look(pawn, 0f);
            yield return Ticks(2, "furskin", pawn);
            yield return Shot("bare_close");
            // Bald, so the head's tufts show, close from behind and three quarters, and the arm from the side.
            HairDef hadHair = pawn.story.hairDef;
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? hadHair;
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            lookDistance = 0.9f;
            lookHeight = 1.0f;
            lookPitch = 25f;
            Look(pawn, 150f);
            yield return Ticks(5, "furskin", pawn);
            yield return Shot("bald_head_back");
            Look(pawn, 30f);
            yield return Ticks(2, "furskin", pawn);
            yield return Shot("bald_head_front");
            // The forehead from above the brow, from the front and the side (make_fur_edges.py's FOREHEAD, --forehead).
            lookDistance = 0.8f;
            lookHeight = 1.15f;
            lookPitch = 40f;
            Look(pawn, 0f);
            yield return Ticks(2, "furskin", pawn);
            yield return Shot("bald_forehead");
            Look(pawn, 90f);
            yield return Ticks(2, "furskin", pawn);
            yield return Shot("bald_forehead_side");
            lookDistance = 1.0f;
            lookHeight = 0.75f;
            lookPitch = 12f;
            Look(pawn, 90f);
            yield return Ticks(2, "furskin", pawn);
            yield return Shot("bald_arm");
            pawn.story.hairDef = hadHair;
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            lookPitch = 12f;
            ThingDef pants = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Pants");
            if (pants != null)
            {
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(pants, GenStuff.DefaultStuffFor(pants)), false);
                Hold(pawn);
                lookDistance = 2.0f;
                lookHeight = 0.65f;
                Look(pawn, 0f);
                yield return Ticks(5, "furskin", pawn);
                yield return Shot("trousers");
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: the painted coat (pale front, stripes on the back, thighs and upper arms, strand grain) all over, no seams; "
                + "the tufts the colour of the skin under them, lighter at their tips; in trousers no coat through them.");
        }

        // The Hulk and Fat keys (made stronger) on the move: a Hulk man, a Hulk woman, a Fat man and a Fat woman in a row
        // three cells apart, the varied builds off, bare, in a shirt and trousers and with a parka over them, each at body
        // shape strengths 1 and 1.5, through standing, carrying, walking, running, drafted with a rifle, aiming it, seated
        // on a chair and downed under anaesthetic: for limbs going into the trunk or each other, garments torn through or
        // folded, the hands off what they hold and the feet off the ground. Each stage the row from the front, then each
        // one close from the front and its right side (from the west, so the next in the row is behind the camera).
        // racebuilds_<defName> (racebuilds_Alien_Miho): the same stages for four adults of another race, as generated
        // (their own builds and genders), in a shirt and trousers with nothing on the head, at strength 1 only: its ears,
        // tail and hair (RaceTails.cs, AddonHair.cs) walking, running, drafted, seated and lying.
        private static IEnumerator BuildsTest(string[] only, string raceName)
        {
            string[] outfits = { "bare", "clothes", "parka" };
            BodyTypeDef[] bodies = { BodyTypeDefOf.Hulk, BodyTypeDefOf.Hulk, BodyTypeDefOf.Fat, BodyTypeDefOf.Fat };
            Gender[] genders = { Gender.Male, Gender.Female, Gender.Male, Gender.Female };
            string[] names = { "hulk_m", "hulk_f", "fat_m", "fat_f" };
            PawnKindDef raceKind = null;
            bool otherRacesWas = SettingsMod.Settings.otherRaces;
            if (raceName != null)
            {
                raceKind = RaceKindOf(DefDatabase<ThingDef>.GetNamedSilentFail(raceName));
                if (raceKind == null)
                {
                    Check("racebuilds", false, "no race " + raceName + " with a pawn kind (its mod off?)");
                    yield break;
                }
                only = new[] { "clothes" };
                names = new[] { "a", "b", "c", "d" };
                SettingsMod.Settings.otherRaces = true;   // (a race with no IsoRim pack is a card otherwise)
                WalkFigures.OtherRacesChanged();
            }
            float strength = SettingsMod.Settings.bodyShapeStrength;
            bool varied = SettingsMod.Settings.variedBodies;
            SettingsMod.Settings.variedBodies = false;
            oneView = true;
            const int Front = 2;   // the row's z off the middle, so it can walk south past it
            Func<int, int> column = k => middle.x + 3 * k - 4;
            foreach (string outfit in outfits)
            {
                if (only != null && Array.IndexOf(only, outfit) < 0)
                {
                    continue;
                }
                foreach (float s in raceKind != null ? new[] { 1f } : new[] { 1f, 1.5f })
                {
                    SettingsMod.Settings.bodyShapeStrength = s;
                    string run = outfit + "_s" + Mathf.RoundToInt(s * 100f) + "_";
                    ClearPatch();
                    // (the map's own colonists kept out of the pictures)
                    foreach (Pawn other in new List<Pawn>(map.mapPawns.FreeColonistsSpawned))
                    {
                        if (other.Position.InHorDistOf(middle, Clear + 10))
                        {
                            other.Position = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(0, 0, Clear + 14), map, 4);
                            other.Notify_Teleported();
                        }
                        Hold(other);
                    }
                    Pawn[] pawns = new Pawn[4];
                    Rand.PushState(20261117);
                    try
                    {
                        for (int k = 0; k < 4; k++)
                        {
                            for (int tries = 0; tries < 20; tries++)
                            {
                                PawnGenerationRequest request = raceKind != null
                                    ? new PawnGenerationRequest(raceKind, Faction.OfPlayer, forceGenerateNewPawn: true, developmentalStages: DevelopmentalStage.Adult)
                                    : new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                                        fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: genders[k],
                                        developmentalStages: DevelopmentalStage.Adult, forcedXenotype: XenotypeDefOf.Baseliner);
                                pawns[k] = PawnGenerator.GeneratePawn(request);
                                if (!pawns[k].WorkTagIsDisabled(WorkTags.Violent))
                                {
                                    break;   // (so each shoots)
                                }
                            }
                        }
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    for (int k = 0; k < 4; k++)
                    {
                        Pawn p = pawns[k];
                        if (raceKind == null)
                        {
                            p.story.bodyType = bodies[k];
                        }
                        p.equipment.DestroyAllEquipment();
                        p.apparel.DestroyAll();
                        p.inventory.innerContainer.ClearAndDestroyContents();
                        string[] worn = outfit == "bare" ? new string[0]
                            : outfit == "clothes" ? new[] { "Apparel_BasicShirt", "Apparel_Pants" }
                            : new[] { "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Parka" };
                        foreach (string w in worn)
                        {
                            p.apparel.Wear((Apparel)ThingMaker.MakeThing(ThingDef.Named(w), ThingDefOf.Cloth), false);
                        }
                        Spawn(p, new IntVec3(column(k), 0, middle.z + Front));
                        p.Rotation = Rot4.South;
                        p.Drawer.renderer.SetAllGraphicsDirty();
                        Hold(p);
                        Note(run + names[k] + ": " + p.LabelShort + ", " + p.gender + ", body " + p.story.bodyType.defName + ", head " + p.story.headType?.defName);
                    }
                    Action<IntVec3[]> place = cells =>
                    {
                        for (int k = 0; k < 4; k++)
                        {
                            pawns[k].Position = cells[k];
                            pawns[k].Notify_Teleported();
                            pawns[k].Rotation = Rot4.South;
                            Hold(pawns[k]);
                        }
                    };
                    Func<int, IntVec3[]> row = z => Enumerable.Range(0, 4).Select(k => new IntVec3(column(k), 0, z)).ToArray();

                    // Standing, and from the back too.
                    yield return Ticks(30, "builds_idle", null);
                    string[] firstHair = new string[4];
                    for (int k = 0; raceKind != null && k < 4; k++)
                    {
                        // (once drawn: HAR makes its add-on graphics as the pawn is first rendered)
                        HairDef drawn = HairBuilder.HairOf(pawns[k]);
                        firstHair[k] = drawn != null ? drawn.texPath : null;
                        Check(run + names[k] + "_hair", drawn != null, "drawn as " + (drawn != null ? drawn.texPath : "none"));
                    }
                    // The same hair once the render tree is built again (as after a change of apparel or a wound): HAR then
                    // lists in AlienComp.addonGraphics only the add-ons whose graphic changed, which left Milira bald.
                    for (int k = 0; raceKind != null && k < 4; k++)
                    {
                        pawns[k].Drawer.renderer.SetAllGraphicsDirty();
                        pawns[k].Drawer.renderer.renderTree.EnsureInitialized(PawnRenderFlags.None);
                    }
                    yield return Ticks(10, "builds_reresolved", null);
                    for (int k = 0; raceKind != null && k < 4; k++)
                    {
                        HairDef again = HairBuilder.HairOf(pawns[k]);
                        string path = again != null ? again.texPath : null;
                        Check(run + names[k] + "_hair_again", path == firstHair[k], "after the render tree is built again: " + (path ?? "none") + (path == firstHair[k] ? "" : ", was " + (firstHair[k] ?? "none")));
                    }
                    yield return WaitReal(1f);
                    yield return BuildsShots(run + "idle", pawns, names, 0.65f, 10f);
                    lookYaw = 180f;
                    yield return Shot(run + "idle_back");

                    // Carrying a stack (carry_item: the forearms across in front of the belly).
                    foreach (Pawn p in pawns)
                    {
                        Thing steel = ThingMaker.MakeThing(ThingDefOf.Steel);
                        steel.stackCount = 30;
                        p.carryTracker.TryStartCarry(steel);
                    }
                    yield return Ticks(60, "builds_carry", null);
                    yield return WaitReal(1f);
                    yield return BuildsShots(run + "carry", pawns, names, 0.65f, 10f);
                    foreach (Pawn p in pawns)
                    {
                        p.carryTracker.DestroyCarriedThing();
                    }

                    // Walking, then running, south toward the camera; part way, the row and each close.
                    foreach (bool running in new[] { false, true })
                    {
                        string gait = running ? "run" : "walk";
                        place(row(middle.z + Front + 1));
                        yield return Ticks(20, "builds_" + gait, null);
                        for (int k = 0; k < 4; k++)
                        {
                            Job go = JobMaker.MakeJob(JobDefOf.Goto, new IntVec3(column(k), 0, middle.z - 4));
                            go.playerForced = true;
                            go.locomotionUrgency = running ? LocomotionUrgency.Sprint : LocomotionUrgency.Walk;
                            pawns[k].jobs.StartJob(go, JobCondition.InterruptForced);
                        }
                        bool pictured = false;
                        int[] stops = { 17, 23 };   // (two moments, a part stride apart)
                        int stop = 0;
                        for (int i = 0; i < 60 && stop < stops.Length; i++)
                        {
                            yield return Ticks(1, "builds_" + gait, null);
                            if (i == stops[stop])
                            {
                                if (pawns.All(p => p.pather.Moving))
                                {
                                    pictured = true;
                                    yield return BuildsShots(run + gait + "_" + stop, pawns, names, 0.65f, 10f);
                                }
                                stop++;
                            }
                        }
                        Check(run + gait + ": pictured on the move", pictured, "moving " + string.Join(", ", pawns.Select(p => p.pather.Moving)));
                    }

                    // Drafted with an assault rifle (on the back first), then shooting it at a wall each, south of it.
                    place(row(middle.z + Front));
                    Thing[] walls = new Thing[4];
                    for (int k = 0; k < 4; k++)
                    {
                        pawns[k].equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named("Gun_AssaultRifle")));
                        GiveAmmo(pawns[k]);
                        Thing wall = ThingMaker.MakeThing(ThingDefOf.Wall, ThingDefOf.BlocksGranite);
                        wall.SetFaction(Faction.OfPlayer);
                        walls[k] = Spawn(wall, new IntVec3(column(k), 0, middle.z - 5));
                    }
                    yield return Ticks(10, "builds_holster", null);
                    lookAt = Centre(pawns);
                    lookDistance = 8f;
                    lookYaw = 180f;
                    yield return Shot(run + "holstered_back");
                    foreach (Pawn p in pawns)
                    {
                        p.drafter.Drafted = true;
                        p.Rotation = Rot4.South;
                    }
                    // (the draw from the holster runs on frame time, StepDraw: played out at normal speed, as at the start
                    // it reads as not drawing yet)
                    yield return Unpaused(null, () => false, 3f);
                    foreach (Pawn p in pawns)
                    {
                        p.Rotation = Rot4.South;
                    }
                    // (Combat Extended reloads a drafted pawn's empty rifle first, the reload clip: waited out)
                    for (int i = 0; i < 60 && pawns.Any(p => p.CurJobDef?.defName == "ReloadWeapon"); i++)
                    {
                        yield return Ticks(10, "builds_reload", null);
                    }
                    foreach (Pawn p in pawns)
                    {
                        p.Rotation = Rot4.South;
                    }
                    yield return Ticks(90, "builds_drafted", null);
                    yield return BuildsShots(run + "drafted", pawns, names, 0.65f, 10f);
                    float[] aims = new float[4];
                    for (int i = 0; i < 80 && aims.Min() < 0.99f; i++)
                    {
                        for (int k = 0; k < 4; k++)
                        {
                            Pawn p = pawns[k];
                            if (p.CurJobDef != JobDefOf.AttackStatic && p.CurJobDef?.defName != "ReloadWeapon")
                            {
                                Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, walls[k]);
                                job.playerForced = true;
                                p.jobs.StartJob(job, JobCondition.InterruptForced);
                            }
                        }
                        yield return Ticks(3, "builds_aim", null);
                        for (int k = 0; k < 4; k++)
                        {
                            aims[k] = Field<float>(pawns[k], "aim");
                        }
                    }
                    yield return BuildsShots(run + "aim", pawns, names, 0.65f, 10f);
                    Check(run + "aiming", aims.Min() >= 0.99f, string.Join(", ", Enumerable.Range(0, 4).Select(k => names[k] + " " + aims[k].ToString("F2")
                        + " " + (pawns[k].CurJobDef?.defName ?? "no job"))));
                    foreach (Pawn p in pawns)
                    {
                        p.drafter.Drafted = false;
                        p.jobs.StopAll();
                        p.equipment.DestroyAllEquipment();
                    }
                    foreach (Thing w in walls)
                    {
                        if (w != null && !w.Destroyed)
                        {
                            w.Destroy();
                        }
                    }

                    // Seated on a dining chair each (IsoRim seats a figure stood still on a seat).
                    ThingDef chair = DefDatabase<ThingDef>.GetNamed("DiningChair");
                    IntVec3[] seats = row(middle.z);
                    foreach (IntVec3 seat in seats)
                    {
                        Thing c = ThingMaker.MakeThing(chair, ThingDefOf.WoodLog);
                        c.SetFaction(Faction.OfPlayer);
                        Spawn(c, seat, Rot4.South);
                    }
                    place(seats);
                    yield return Ticks(90, "builds_sit", null);
                    yield return WaitReal(1f);
                    yield return BuildsShots(run + "seated", pawns, names, 0.5f, 10f);

                    // Downed under anaesthetic, off the chairs (the fall, then lying asleep on the ground).
                    place(row(middle.z - 2));
                    yield return Ticks(30, "builds_stand", null);
                    foreach (Pawn p in pawns)
                    {
                        HealthUtility.AdjustSeverity(p, HediffDefOf.Anesthetic, 1f);
                    }
                    yield return Ticks(5, "builds_down", null);
                    yield return Unpaused(null, () => false, 4f);   // (the fall and any ragdoll run on frame time)
                    yield return Ticks(120, "builds_down", null);
                    yield return BuildsShots(run + "downed", pawns, names, 0.2f, 35f);
                    Check(run + "downed", pawns.All(p => p.Downed), string.Join(", ", pawns.Select(p => p.GetPosture().ToString())));
                }
            }
            CleanUp();
            oneView = false;
            SettingsMod.Settings.bodyShapeStrength = strength;
            SettingsMod.Settings.variedBodies = varied;
            if (raceKind != null)
            {
                SettingsMod.Settings.otherRaces = otherRacesWas;
                WalkFigures.OtherRacesChanged();
                Note("Look: a, b, c, d left to right from the front. The ears on the head and moving (perked drafted, flat downed), the tail "
                    + "swinging clear of the legs walking and running, out of the chair seated and on the ground lying; the hair whole, "
                    + "no bald crown, no sheet over the face.");
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: hulk_m, hulk_f, fat_m, fat_f left to right from the front. Arms clear of the trunk and the thighs clear of each other standing, "
                + "walking and running; the hands on the load, the rifle and the stock; nothing poking through the shirt, trousers or parka; "
                + "seated on the chair, not sunk through it; lying on the ground, not under it.");
        }

        private static Vector3 Centre(Pawn[] pawns)
        {
            Vector3 sum = Vector3.zero;
            foreach (Pawn p in pawns)
            {
                sum += p.DrawPos;
            }
            return sum / pawns.Length;
        }

        // The row from the front, then each close from the front and from its right (west), the camera looking at the given
        // height and pitch; the camera put back to the row's after.
        private static IEnumerator BuildsShots(string name, Pawn[] pawns, string[] names, float height, float pitch)
        {
            lookAt = Centre(pawns);
            lookDistance = 8f;
            lookHeight = 0.6f;
            lookPitch = Mathf.Max(pitch, 14f);
            lookYaw = 0f;
            yield return Shot(name);
            lookDistance = 2.2f;
            lookHeight = height;
            lookPitch = pitch;
            for (int k = 0; k < pawns.Length; k++)
            {
                Probe(name, pawns[k]);
                lookAt = pawns[k].DrawPos;
                lookYaw = 0f;
                yield return Shot(name + "_" + names[k] + "_front");
                lookYaw = 90f;
                yield return Shot(name + "_" + names[k] + "_side");
            }
            lookAt = Centre(pawns);
            lookDistance = 8f;
            lookHeight = 0.6f;
            lookPitch = 14f;
            lookYaw = 0f;
        }

        // The arms of a drafted stance on a Hulk: the stances were posed on the base body, and the Hulk key widens the chest
        // and shoulders, so the arms holding a weapon go into it. A plain Male (to compare), a Hulk man and a Hulk woman, bare,
        // the varied builds off, at body shape strengths 1 and 1.5, drafted with an assault rifle, an autopistol and a
        // knife, each close from the front, three quarters, the side and above.
        private static IEnumerator HulkArmsTest()
        {
            BodyTypeDef[] bodies = { BodyTypeDefOf.Male, BodyTypeDefOf.Hulk, BodyTypeDefOf.Hulk };
            Gender[] genders = { Gender.Male, Gender.Male, Gender.Female };
            string[] names = { "male", "hulk_m", "hulk_f" };
            string[] weapons = { "Gun_AssaultRifle", "Gun_Autopistol", "MeleeWeapon_Knife" };
            float strength = SettingsMod.Settings.bodyShapeStrength;
            bool varied = SettingsMod.Settings.variedBodies;
            SettingsMod.Settings.variedBodies = false;
            oneView = true;
            ClearPatch();
            foreach (Pawn other in new List<Pawn>(map.mapPawns.FreeColonistsSpawned))
            {
                if (other.Position.InHorDistOf(middle, Clear + 10))
                {
                    other.Position = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(0, 0, Clear + 14), map, 4);
                    other.Notify_Teleported();
                }
                Hold(other);
            }
            Pawn[] pawns = new Pawn[3];
            Rand.PushState(20261123);
            try
            {
                for (int k = 0; k < 3; k++)
                {
                    for (int tries = 0; tries < 20; tries++)
                    {
                        PawnGenerationRequest request = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                            fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: genders[k],
                            developmentalStages: DevelopmentalStage.Adult, forcedXenotype: XenotypeDefOf.Baseliner);
                        pawns[k] = PawnGenerator.GeneratePawn(request);
                        if (!pawns[k].WorkTagIsDisabled(WorkTags.Violent))
                        {
                            break;
                        }
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            for (int k = 0; k < 3; k++)
            {
                Pawn p = pawns[k];
                p.story.bodyType = bodies[k];
                p.equipment.DestroyAllEquipment();
                p.apparel.DestroyAll();
                p.inventory.innerContainer.ClearAndDestroyContents();
                Spawn(p, new IntVec3(middle.x + 3 * k - 3, 0, middle.z));
                p.Rotation = Rot4.South;
                p.Drawer.renderer.SetAllGraphicsDirty();
                Hold(p);
            }
            foreach (float s in new[] { 1f, 1.5f })
            {
                SettingsMod.Settings.bodyShapeStrength = s;
                foreach (string weapon in weapons)
                {
                    string run = "s" + Mathf.RoundToInt(s * 100f) + "_" + weapon + "_";
                    foreach (Pawn p in pawns)
                    {
                        p.drafter.Drafted = false;
                        p.jobs.StopAll();
                        p.equipment.DestroyAllEquipment();
                        p.inventory.innerContainer.ClearAndDestroyContents();
                        p.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named(weapon),
                            ThingDef.Named(weapon).MadeFromStuff ? ThingDefOf.Steel : null));
                        GiveAmmo(p);
                    }
                    yield return Ticks(10, "hulkarms_swap", null);
                    foreach (Pawn p in pawns)
                    {
                        p.drafter.Drafted = true;
                        p.Rotation = Rot4.South;
                    }
                    yield return Unpaused(null, () => false, 3f);
                    for (int i = 0; i < 60 && pawns.Any(p => p.CurJobDef?.defName == "ReloadWeapon"); i++)
                    {
                        yield return Ticks(10, "hulkarms_reload", null);
                    }
                    foreach (Pawn p in pawns)
                    {
                        p.Rotation = Rot4.South;
                    }
                    yield return Ticks(90, "hulkarms_drafted", null);
                    yield return WaitReal(0.5f);
                    lookDistance = 2f;
                    lookHeight = 0.75f;
                    for (int k = 0; k < 3; k++)
                    {
                        Probe(run + names[k], pawns[k]);
                        Note(run + names[k] + ": " + Field<string>(pawns[k], "armsClear") + "; arms: "
                            + (WalkFigures.AutoArms.TryGetValue(pawns[k].thingIDNumber, out string arms) ? arms : "-"));
                        lookAt = pawns[k].DrawPos;
                        foreach (float yaw in new[] { 0f, 35f, 90f, -35f })
                        {
                            lookPitch = 10f;
                            lookYaw = yaw;
                            yield return Shot(run + names[k] + "_y" + Mathf.RoundToInt(yaw));
                        }
                        lookPitch = 60f;
                        lookYaw = 20f;
                        yield return Shot(run + names[k] + "_above");
                    }
                }
            }
            foreach (Pawn p in pawns)
            {
                p.drafter.Drafted = false;
            }
            SettingsMod.Settings.bodyShapeStrength = strength;
            SettingsMod.Settings.variedBodies = varied;
            lookPitch = LookPitch;
            Note("Look: the Hulks' upper arms, elbows and forearms against the chest's sides and front, beside the plain Male's.");
        }

        // The rifle's grip in armour: a bare Male, a bare Hulk and a bare Fat man (body shape strength 1.5) and the
        // Male in power, cataphract and recon armour, drafted with an assault rifle: ArmsClear by the old rule (the wrists
        // moved for the upper arm too, out from the chest's line), without the upper arm, moved only forward too, and ArmsOut
        // alone, close from the front, three quarters, the side and
        // at the game's pitch, noting the chest's clearance ArmsOut found and what ArmsClear moved.
        // anchors: writes Models/weapon_anchors.txt (WalkFigures.AnchorsProbe, Source/WeaponAnchors.cs): every weapon of the
        // game's (Core and DLCs) held by a bare man, drawn as its model and as its sprite's slab, at the defaults (the
        // options' weapon sizes, grips and pawn height left out for the run), where its drafted stance puts the other hand on
        // its art. No pictures.
        private static IEnumerator AnchorsTest()
        {
            ClearPatch();
            Pawn p;
            Rand.PushState(20261206);
            try
            {
                PawnGenerationRequest request = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: Gender.Male,
                    developmentalStages: DevelopmentalStage.Adult, forcedXenotype: XenotypeDefOf.Baseliner);
                p = PawnGenerator.GeneratePawn(request);
            }
            finally
            {
                Rand.PopState();
            }
            p.story.bodyType = BodyTypeDefOf.Male;
            p.story.traits.allTraits.RemoveAll(t => t.def.disabledWorkTags.HasFlag(WorkTags.Violent));
            p.equipment.DestroyAllEquipment();
            p.apparel.DestroyAll();
            p.inventory.innerContainer.ClearAndDestroyContents();
            Spawn(p, middle);
            Hold(p);
            yield return Ticks(5, "anchors_spawn", null);
            Settings set = SettingsMod.Settings;
            Dictionary<string, float> scales = set.weaponScales;
            Dictionary<string, Vector3> grips = set.gripOverrides;
            Dictionary<string, Vector2> offs = set.offHandGrips;
            float height = set.pawnHeight, slabScale = set.slabScale;
            IsoRim.IsoRimSettings iso = IsoRim.IsoRimMod.Settings;
            bool models = iso.weaponModels3D;
            List<KeyValuePair<string, Vector2>> found = new List<KeyValuePair<string, Vector2>>();
            int one = 0;
            WalkFigures.anchorsHeld = true;   // placed the old way, the table unused
            try
            {
                set.weaponScales = new Dictionary<string, float>();
                set.gripOverrides = new Dictionary<string, Vector3>();
                set.offHandGrips = new Dictionary<string, Vector2>();
                set.pawnHeight = -1f;
                set.slabScale = Settings.DefaultSlabScale;
                List<ThingDef> weapons = DefDatabase<ThingDef>.AllDefs.Where(d => d.IsWeapon && d.equipmentType == EquipmentType.Primary
                    && d.graphicData != null && d.modContentPack != null && d.modContentPack.IsOfficialMod).OrderBy(d => d.defName).ToList();
                foreach (ThingDef def in weapons)
                {
                    ThingWithComps w;
                    try
                    {
                        w = (ThingWithComps)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                    }
                    catch (Exception e)
                    {
                        Note(def.defName + ": couldn't be made (" + e.Message + ")");
                        continue;
                    }
                    p.equipment.DestroyAllEquipment();
                    p.equipment.AddEquipment(w);
                    foreach (bool asModel in new[] { true, false })
                    {
                        iso.weaponModels3D = asModel;
                        bool slab = WalkFigures.AutoAsSlab(w);
                        if (asModel && slab)
                        {
                            continue;   // no model: only its slab, the next round
                        }
                        int before = found.Count;
                        Note(def.defName + (slab ? " (slab)" : " (model)") + ": " + WalkFigures.AnchorsProbe(p, WalkFigures.AutoSizeOf(p), found));
                        one += found.Count - before;
                    }
                }
                p.equipment.DestroyAllEquipment();
            }
            finally
            {
                set.weaponScales = scales;
                set.gripOverrides = grips;
                set.offHandGrips = offs;
                set.pawnHeight = height;
                set.slabScale = slabScale;
                iso.weaponModels3D = models;
                WalkFigures.anchorsHeld = false;
            }
            string path = WalkFigures.WriteAnchors(found);
            Check("anchors written", one > 0, one + " spots to " + path + ", at size " + WalkFigures.AutoSizeOf(p).ToString("F3"));
            yield return Ticks(1, "anchors_done", null);
        }

        // gripsheet: every weapon loaded (the game's, and any mod's put in with M3AT_ADD_MODS), held by a bare man drawn as its
        // model and as its sprite's slab, written to grip_review.json in the run's folder (WalkFigures.GripSheetEntry) for
        // the grip review page: python3 anim_scripts/grip_review.py. No pictures.
        private static IEnumerator GripSheetTest()
        {
            ClearPatch();
            Pawn p;
            Rand.PushState(20261206);
            try
            {
                p = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                    fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: Gender.Male,
                    developmentalStages: DevelopmentalStage.Adult, forcedXenotype: XenotypeDefOf.Baseliner));
            }
            finally
            {
                Rand.PopState();
            }
            p.story.bodyType = BodyTypeDefOf.Male;
            p.story.traits.allTraits.RemoveAll(t => t.def.disabledWorkTags.HasFlag(WorkTags.Violent));
            p.equipment.DestroyAllEquipment();
            p.apparel.DestroyAll();
            p.inventory.innerContainer.ClearAndDestroyContents();
            Spawn(p, middle);
            Hold(p);
            yield return Ticks(5, "gripsheet_spawn", null);
            IsoRim.IsoRimSettings iso = IsoRim.IsoRimMod.Settings;
            bool models = iso.weaponModels3D;
            List<string> entries = new List<string>();
            try
            {
                List<ThingDef> weapons = DefDatabase<ThingDef>.AllDefs.Where(d => d.IsWeapon && d.equipmentType == EquipmentType.Primary
                    && d.graphicData != null && d.modContentPack != null).OrderBy(d => d.defName).ToList();
                foreach (ThingDef def in weapons)
                {
                    ThingWithComps w;
                    try
                    {
                        w = (ThingWithComps)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                    }
                    catch (Exception e)
                    {
                        Note(def.defName + ": couldn't be made (" + e.Message + ")");
                        continue;
                    }
                    p.equipment.DestroyAllEquipment();
                    p.equipment.AddEquipment(w);
                    foreach (bool asModel in new[] { true, false })
                    {
                        iso.weaponModels3D = asModel;
                        if (asModel && WalkFigures.AutoAsSlab(w))
                        {
                            continue;   // no model: only its slab, the next round
                        }
                        string entry = null;
                        try
                        {
                            entry = WalkFigures.GripSheetEntry(p);
                        }
                        catch (Exception e)
                        {
                            Note(def.defName + ": " + e.Message);
                        }
                        if (entry != null)
                        {
                            entries.Add(entry);
                        }
                    }
                }
                p.equipment.DestroyAllEquipment();
            }
            finally
            {
                iso.weaponModels3D = models;
            }
            string path = Path.Combine(outDir, "grip_review.json");
            File.WriteAllText(path, "[\n" + string.Join(",\n", entries) + "\n]\n");
            Check("grip sheet written", entries.Count > 0, entries.Count + " entries to " + path);
            yield return Ticks(1, "gripsheet_done", null);
        }

        private static IEnumerator ArmourGripTest()
        {
            string[] armours = { null, null, null, "Apparel_PowerArmor", "Apparel_ArmorCataphract", "Apparel_ArmorRecon" };
            string[] names = { "bare", "hulk", "fat", "power", "cataphract", "recon" };
            bool varied = SettingsMod.Settings.variedBodies;
            float strength = SettingsMod.Settings.bodyShapeStrength;
            SettingsMod.Settings.variedBodies = false;
            SettingsMod.Settings.bodyShapeStrength = 1.5f;
            oneView = true;
            ClearPatch();
            foreach (Pawn other in new List<Pawn>(map.mapPawns.FreeColonistsSpawned))
            {
                if (other.Position.InHorDistOf(middle, Clear + 10))
                {
                    other.Position = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(0, 0, Clear + 14), map, 4);
                    other.Notify_Teleported();
                }
                Hold(other);
            }
            Pawn[] pawns = new Pawn[armours.Length];
            for (int k = 0; k < pawns.Length; k++)
            {
                Rand.PushState(20261123);
                try
                {
                    PawnGenerationRequest request = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: Gender.Male,
                        developmentalStages: DevelopmentalStage.Adult, forcedXenotype: XenotypeDefOf.Baseliner);
                    pawns[k] = PawnGenerator.GeneratePawn(request);
                }
                finally
                {
                    Rand.PopState();
                }
                Pawn p = pawns[k];
                p.story.bodyType = names[k] == "hulk" ? BodyTypeDefOf.Hulk : names[k] == "fat" ? BodyTypeDefOf.Fat : BodyTypeDefOf.Male;
                p.story.traits.allTraits.RemoveAll(t => t.def.disabledWorkTags.HasFlag(WorkTags.Violent));
                p.equipment.DestroyAllEquipment();
                p.apparel.DestroyAll();
                p.inventory.innerContainer.ClearAndDestroyContents();
                Spawn(p, new IntVec3(middle.x + 3 * k - 7, 0, middle.z));
                ThingDef def = armours[k] != null ? DefDatabase<ThingDef>.GetNamedSilentFail(armours[k]) : null;
                if (def != null)
                {
                    p.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                p.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named("Gun_AssaultRifle")));
                GiveAmmo(p);
                p.Rotation = Rot4.South;
                p.Drawer.renderer.SetAllGraphicsDirty();
                Hold(p);
            }
            yield return Ticks(10, "armourgrip_spawn", null);
            foreach (Pawn p in pawns)
            {
                p.drafter.Drafted = true;
                p.Rotation = Rot4.South;
            }
            yield return Unpaused(null, () => false, 3f);
            for (int i = 0; i < 60 && pawns.Any(p => p.CurJobDef?.defName == "ReloadWeapon"); i++)
            {
                yield return Ticks(10, "armourgrip_reload", null);
            }
            bool clearWas = WalkFigures.ArmsClearOn, upperWas = WalkFigures.WristsByUpperArm, forwardWas = WalkFigures.WristsForwardOnly;
            string[] configs = { "forward", "outonly", "none" };
            foreach (string run0 in configs)
            {
                WalkFigures.ArmsClearOn = run0 == "forward" || run0 == "old";
                WalkFigures.ArmsOutOn = run0 != "none";
                WalkFigures.WristsByUpperArm = run0 == "old";
                WalkFigures.WristsForwardOnly = run0 == "forward";
                string run = run0 + "_";
                foreach (Pawn p in pawns)
                {
                    p.Rotation = Rot4.South;
                }
                yield return Ticks(30, "armourgrip_settle", null);
                yield return WaitReal(0.3f);
                lookDistance = 2f;
                lookHeight = 0.75f;
                for (int k = 0; k < pawns.Length; k++)
                {
                    Probe(run + names[k], pawns[k]);
                    float handScale;
                    Note(run + names[k] + ": " + Field<string>(pawns[k], "armsClear") + "; hand scale "
                        + (WalkFigures.AutoHandScale.TryGetValue(pawns[k].thingIDNumber, out handScale) ? handScale.ToString("F3") : "-")
                        + "; " + (WalkFigures.AutoHandGap.TryGetValue(pawns[k].thingIDNumber, out string gap) ? gap : "-")
                        + "; arms: " + (WalkFigures.AutoArms.TryGetValue(pawns[k].thingIDNumber, out string arms) ? arms : "-")
                        + "; hands on the model: " + (WalkFigures.AutoContact.TryGetValue(pawns[k].thingIDNumber, out string contact) ? contact : "-"));
                    lookAt = pawns[k].DrawPos;
                    foreach (float yaw in new[] { 0f, 35f, 90f })
                    {
                        lookPitch = 10f;
                        lookYaw = yaw;
                        yield return Shot(run + names[k] + "_y" + Mathf.RoundToInt(yaw));
                    }
                    lookPitch = 55f;
                    lookYaw = 0f;
                    yield return Shot(run + names[k] + "_game");
                }
            }
            WalkFigures.ArmsClearOn = clearWas;
            WalkFigures.ArmsOutOn = true;
            WalkFigures.WristsByUpperArm = upperWas;
            WalkFigures.WristsForwardOnly = forwardWas;
            SettingsMod.Settings.bodyShapeStrength = strength;
            foreach (Pawn p in pawns)
            {
                p.drafter.Drafted = false;
            }
            SettingsMod.Settings.variedBodies = varied;
            lookPitch = LookPitch;
            Note("Look: where each armoured pawn's fists sit on the rifle against the bare one's, and the Hulk's arms kept out of its chest, by each rule.");
        }

        // A Fat woman in a basic shirt and trousers, alone, under a jacket and under a duster, then in tribalwear, at body shape strengths 1 and
        // 1.5, from the front and the back: nothing under a garment should come out through it (the shirt through the
        // jacket or duster, the trousers through the duster, the body through any), as when the garments kept their own
        // copies of the body's old Thin, Fat and Hulk keys.
        private static IEnumerator FatSeamTest()
        {
            Rand.PushState(20261116);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.gender = Gender.Female;
            pawn.story.bodyType = BodyTypeDefOf.Fat;
            float strength = SettingsMod.Settings.bodyShapeStrength;
            bool varied = SettingsMod.Settings.variedBodies;
            SettingsMod.Settings.variedBodies = false;
            lookDistance = 1.6f;
            lookHeight = 0.6f;
            lookPitch = 10f;
            foreach (string over in new[] { null, "Apparel_Jacket", "Apparel_Duster", "Apparel_TribalA", "Apparel_Robe" })
            {
                pawn.apparel.DestroyAll();
                // (the tribalwear alone, its skirt hung from its own weights over the legs)
                string[] worn = over == "Apparel_TribalA" ? new[] { over } : new[] { "Apparel_Pants", "Apparel_BasicShirt", over };
                foreach (string name in worn)
                {
                    ThingDef def = name == null ? null : DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def != null)
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                }
                Hold(pawn);
                string outfit = over == null ? "shirt" : over.Substring("Apparel_".Length).ToLowerInvariant();
                foreach (float s in new[] { 1f, 1.5f })
                {
                    SettingsMod.Settings.bodyShapeStrength = s;
                    foreach (float yaw in new[] { 0f, 180f })
                    {
                        Look(pawn, yaw);
                        yield return Ticks(5, "fatseam", pawn);
                        yield return Shot(outfit + "_s" + Mathf.RoundToInt(s * 100f) + "_" + Mathf.RoundToInt(yaw));
                    }
                }
            }
            SettingsMod.Settings.bodyShapeStrength = strength;
            SettingsMod.Settings.variedBodies = varied;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: nothing under a garment showing through it: no shirt through the jacket or duster, no trousers through the duster, no skin on the back.");
        }

        // A shirt kept under the garment over it in every body shape (TuckUnder.cs): a plain man, a Hulk man and a Fat woman in a T-shirt and
        // trousers under a parka, a duster and a jacket, at body shape strengths 1 and 1.5, from the front and from above to
        // one side, each with the tuck off and on. The parka's open collar, cuffs and armpits leave the shirt drawn under it,
        // and the Hulk key brought its neckline out through the parka's chest.
        private static IEnumerator TuckUnderTest()
        {
            Rand.PushState(20261126);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            float strength = SettingsMod.Settings.bodyShapeStrength;
            bool varied = SettingsMod.Settings.variedBodies;
            SettingsMod.Settings.variedBodies = false;
            lookDistance = 1.5f;
            lookHeight = 0.7f;
            // M3AT_TUCK_SHIRT: the shirt under the coats (Apparel_CollarShirt, for its collar beside a duster's lapels);
            // M3AT_TUCK_OVERS: the coats, comma separated.
            string shirt = LaunchEnv.Get("M3AT_TUCK_SHIRT") ?? "Apparel_BasicShirt";
            string[] overs = (LaunchEnv.Get("M3AT_TUCK_OVERS") ?? "Apparel_Parka,Apparel_Duster,Apparel_Jacket").Split(',');
            // (a plain Male first, as the shapes are measured against: what shows on him is the garments as made)
            foreach (BodyTypeDef body in new[] { BodyTypeDefOf.Male, BodyTypeDefOf.Hulk, BodyTypeDefOf.Fat })
            {
                pawn.gender = body == BodyTypeDefOf.Fat ? Gender.Female : Gender.Male;
                pawn.story.bodyType = body;
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                foreach (string over in overs)
                {
                    pawn.apparel.DestroyAll();
                    foreach (string name in new[] { "Apparel_Pants", shirt, over })
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        }
                    }
                    Hold(pawn);
                    string outfit = body.defName.ToLowerInvariant() + "_" + over.Substring("Apparel_".Length).ToLowerInvariant();
                    foreach (float s in new[] { 1f, 1.5f })
                    {
                        SettingsMod.Settings.bodyShapeStrength = s;
                        SkinnedFigure.TuckNotes.Clear();
                        foreach (bool off in new[] { true, false })
                        {
                            SkinnedFigure.TuckOff = off;
                            foreach (float yaw in new[] { 0f, 30f })
                            {
                                lookPitch = yaw == 0f ? 10f : 40f;
                                Look(pawn, yaw);
                                yield return Ticks(3, "tuckunder", pawn);
                                yield return Shot(outfit + "_s" + Mathf.RoundToInt(s * 100f) + "_" + Mathf.RoundToInt(yaw) + (off ? "_off" : "_on"));
                            }
                        }
                        foreach (string line in SkinnedFigure.TuckNotes)
                        {
                            Note("  " + outfit + " s" + s + ": " + line);
                        }
                    }
                }
            }
            SkinnedFigure.TuckOff = false;
            SettingsMod.Settings.bodyShapeStrength = strength;
            SettingsMod.Settings.variedBodies = varied;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: in each _on picture no shirt through the parka's, duster's or jacket's chest, collar or sides, where the _off one has it.");
        }

        // The trousers' cuffs where they meet the shoes (export_frames.py SEAMS): a woman in a basic shirt and trousers
        // (so the shoes are drawn) in each body type, Fat and Thin also at body shape strength 1.5, seen from above the
        // feet, where a gap between the two rings showed as a see-through line.
        private static IEnumerator CuffSeamTest()
        {
            Rand.PushState(20261125);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.gender = Gender.Female;
            pawn.ageTracker.AgeBiologicalTicks = 25L * GenDate.TicksPerYear;   // grown, so a body style (M3AT_BODYSTYLE) is drawn
            float strength = SettingsMod.Settings.bodyShapeStrength;
            bool varied = SettingsMod.Settings.variedBodies;
            SettingsMod.Settings.variedBodies = false;
            // M3AT_CUFF_NOSHOES=1: the fake shoes off, to tell what is the trousers' own at the cuff from the shoes'.
            bool shoesWere = SettingsMod.Settings.shoes;
            if (LaunchEnv.Get("M3AT_CUFF_NOSHOES") == "1")
            {
                SettingsMod.Settings.shoes = false;
            }
            pawn.apparel.DestroyAll();
            // M3AT_CUFF_WEAR: more apparel defNames worn too (a mod's shoes or boots, to see the trousers over or under them).
            List<string> names = new List<string> { "Apparel_Pants", "Apparel_BasicShirt" };
            string more = LaunchEnv.Get("M3AT_CUFF_WEAR");
            if (!string.IsNullOrEmpty(more))
            {
                names.AddRange(more.Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries));
            }
            foreach (string name in names)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def != null)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                else
                {
                    Note("M3AT_CUFF_WEAR: no apparel " + name);
                }
            }
            Hold(pawn);
            lookDistance = 1.1f;
            lookHeight = 0.12f;
            lookPitch = 40f;
            foreach (BodyTypeDef body in new[] { BodyTypeDefOf.Female, BodyTypeDefOf.Thin, BodyTypeDefOf.Fat, BodyTypeDefOf.Hulk })
            {
                pawn.story.bodyType = body;
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                float[] strengths = body == BodyTypeDefOf.Fat || body == BodyTypeDefOf.Thin ? new[] { 1f, 1.5f } : new[] { 1f };
                foreach (float s in strengths)
                {
                    SettingsMod.Settings.bodyShapeStrength = s;
                    foreach (float yaw in new[] { 30f, 210f })
                    {
                        Look(pawn, yaw);
                        yield return Ticks(5, "cuffseam", pawn);
                        yield return Shot(body.defName.ToLowerInvariant() + "_s" + Mathf.RoundToInt(s * 100f) + "_" + Mathf.RoundToInt(yaw));
                    }
                }
            }
            SettingsMod.Settings.bodyShapeStrength = strength;
            // M3AT_CUFF_WALK=1: then walking, close from the front quarter, where a stride lifts the cuff off the shoe's top
            // (SkinnedFigure.KeepCuffBand; M3AT_CUFF_BAND=0 for the band hidden as before).
            if (LaunchEnv.Get("M3AT_CUFF_WALK") == "1")
            {
                pawn.story.bodyType = BodyTypeDefOf.Female;
                // Pale skin and green trousers, as the screenshot: a gap shows plain against them.
                pawn.story.skinColorOverride = new Color(0.96f, 0.84f, 0.72f);
                foreach (Apparel worn in pawn.apparel.WornApparel)
                {
                    if (worn.def.defName == "Apparel_Pants")
                    {
                        worn.SetColor(new Color(0.55f, 0.62f, 0.5f), false);
                    }
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                lookDistance = 0.8f;
                lookPitch = 25f;
                for (int leg = 0; leg < 2; leg++)
                {
                    Job walk = JobMaker.MakeJob(JobDefOf.Goto, middle + new IntVec3(leg == 0 ? 6 : 0, 0, 0));
                    walk.playerForced = true;
                    pawn.jobs.StartJob(walk, JobCondition.InterruptForced);
                    for (int i = 0; i < 60 && (i == 0 || pawn.pather.Moving); i++)
                    {
                        Look(pawn, leg == 0 ? 60f : 240f);
                        yield return Ticks(2, "cuffseam_walk", pawn);
                        if (i % 3 == 1)
                        {
                            yield return Shot("walk" + leg + "_" + i);
                        }
                    }
                }
                Hold(pawn);
            }
            SettingsMod.Settings.variedBodies = varied;
            SettingsMod.Settings.shoes = shoesWere;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: the trousers' cuffs over the shoes' tops (boots over the trousers), no see-through line or gap, in any body type.");
        }

        // Pinned hems (PinnedHems.cs, found as the models load; wants UnderWhere): a woman in a tank top and panties held in a
        // few clips' poses, each pictured with the game stopped, so the pose is the same: posed on the graphics card with the
        // pins off, then on, and posed here with them on, then off. The two pinned pictures should be alike, as should the
        // two unpinned, and a pinned and an unpinned one differ only round the hems. Then as Hulk and Fat (the edges taken
        // from the body in that shape, and the garment's own keys, which could move a hem point off its edge), on the card
        // off and on, and here on.
        private static IEnumerator HemPinsTest()
        {
            string[] wear = { "UnderWhere_Panties", "UnderWhere_Tanktop" };
            if (DefDatabase<ThingDef>.GetNamedSilentFail(wear[0]) == null)
            {
                Check("hempins: UnderWhere active", false, "add it with M3AT_ADD_MODS=malistaticy.underwhere");
                yield break;
            }
            Rand.PushState(20261201);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.gender = Gender.Female;
            pawn.story.bodyType = BodyTypeDefOf.Female;
            pawn.apparel.DestroyAll();
            foreach (string name in wear)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null), false);
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            bool gpu = SettingsMod.Settings.gpuSkinning;
            lookDistance = 2.2f;
            Look(pawn, 20f);
            yield return WaitReal(3f);
            int garments = WalkFigures.AutoPins(true);
            Check("hempins: garments with pins", garments >= 20, garments + " garments, " + SkinnedFigure.PinPoints + " points, found in "
                + SkinnedFigure.PinSeconds.ToString("0.000") + " s as the models loaded");
            foreach (string clip in new[] { null, "throw_R", "work_reach", "work_axe", "work_crouch", "work_meditate" })
            {
                if (clip != null && !WalkFigures.AutoHas(clip))
                {
                    Note("no clip " + clip);
                    continue;
                }
                WalkFigures.TalkTestPawn = clip != null ? pawn.thingIDNumber : -1;
                WalkFigures.TalkTestClip = clip;
                WalkFigures.AutoTalkAfresh(pawn);
                yield return Ticks(45, "hempins_" + (clip ?? "stand"), pawn);
                foreach (string how in new[] { "gpu_off", "gpu_on", "cpu_on", "cpu_off" })
                {
                    // Posed there, then here, with the pins as they now are: leaving the card poses the meshes again
                    // though the pose is the same, and going back to it sets their bones again.
                    WalkFigures.AutoPins(how.EndsWith("_on"));
                    SettingsMod.Settings.gpuSkinning = true;
                    yield return null;
                    yield return null;
                    SettingsMod.Settings.gpuSkinning = false;
                    yield return null;
                    yield return null;
                    SettingsMod.Settings.gpuSkinning = how.StartsWith("gpu");
                    yield return null;
                    yield return null;
                    yield return Shot((clip ?? "stand") + "_" + how);
                }
            }
            foreach (BodyTypeDef build in new[] { BodyTypeDefOf.Hulk, BodyTypeDefOf.Fat })
            {
                pawn.story.bodyType = build;
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                foreach (string clip in new[] { null, "work_axe", "work_crouch" })
                {
                    if (clip != null && !WalkFigures.AutoHas(clip))
                    {
                        continue;
                    }
                    WalkFigures.TalkTestPawn = clip != null ? pawn.thingIDNumber : -1;
                    WalkFigures.TalkTestClip = clip;
                    WalkFigures.AutoTalkAfresh(pawn);
                    string name = build.defName.ToLowerInvariant() + "_" + (clip ?? "stand");
                    yield return Ticks(45, "hempins_" + name, pawn);
                    foreach (string how in new[] { "gpu_off", "gpu_on", "cpu_on" })
                    {
                        WalkFigures.AutoPins(how.EndsWith("_on"));
                        SettingsMod.Settings.gpuSkinning = true;
                        yield return null;
                        yield return null;
                        SettingsMod.Settings.gpuSkinning = false;
                        yield return null;
                        yield return null;
                        SettingsMod.Settings.gpuSkinning = how.StartsWith("gpu");
                        yield return null;
                        yield return null;
                        yield return Shot(name + "_" + how);
                    }
                }
            }
            WalkFigures.TalkTestPawn = -1;
            WalkFigures.TalkTestClip = null;
            WalkFigures.AutoPins(true);
            SettingsMod.Settings.gpuSkinning = gpu;
            lookDistance = LookDistance;
            Note("Look: hempins_*_gpu_on like _cpu_on, _gpu_off like _cpu_off, and on against off differing only at the hems; in Hulk and Fat too.");
        }

        // Footwear and gloves (Boots and Stuff, Techmago.BootsnStuff): a pawn in a shirt and trousers with each of its shoes,
        // boots, sandals, socks, feet wraps and gloves in turn, close on the feet and hands from the front and the side, noting
        // what each is drawn as and checking the shoes, boots, sandals and socks each go to their own garment.
        private static IEnumerator FootwearTest()
        {
            Rand.PushState(20261122);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            string[][] sets =
            {
                new[] { null, "plain" },
                new[] { "Apparel_shoes", "Shoes" }, new[] { "Apparel_fancy_heels", "Shoes" }, new[] { "Apparel_boots", "Boots" },
                new[] { "Apparel_military_Boots", "Boots" }, new[] { "Apparel_sandals", "Sandals" }, new[] { "Apparel_Socks", "Socks" },
                new[] { "Apparel_feetwraps", "Socks" }, new[] { "Apparel_work_gloves", "Gloves" }, new[] { "Apparel_handwraps", "Gloves" },
            };
            foreach (string[] set in sets)
            {
                ThingDef def = set[0] == null ? null : DefDatabase<ThingDef>.GetNamedSilentFail(set[0]);
                if (set[0] != null && def == null)
                {
                    Note(set[0] + ": not loaded (Boots and Stuff inactive?)");
                    continue;
                }
                pawn.apparel.DestroyAll();
                foreach (string name in new[] { "Apparel_Pants", "Apparel_BasicShirt" })
                {
                    ThingDef d = DefDatabase<ThingDef>.GetNamed(name);
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(d, GenStuff.DefaultStuffFor(d)), false);
                }
                if (def != null)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    string drawn = WalkFigures.AutoStandIns(def);
                    Check("footwear_" + set[0], drawn.Contains(set[1]), drawn);
                }
                Hold(pawn);
                string tag = set[0] == null ? "plain" : set[0].Substring("Apparel_".Length).ToLowerInvariant();
                bool hands = set[1] == "Gloves";
                lookDistance = hands ? 1.0f : 1.1f;
                lookHeight = hands ? 0.45f : 0.15f;
                lookPitch = 15f;
                foreach (float yaw in new[] { 0f, 90f })
                {
                    Look(pawn, yaw);
                    yield return Ticks(5, "footwear", pawn);
                    yield return Shot(tag + "_" + Mathf.RoundToInt(yaw));
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: the shoes in the apparel's colour, the boots up over the trousers' cuffs, the sandals' straps on bare feet, the gloves' cuff past the wrist, no skin poking through.");
        }

        // A picture for M3AT Apparel's alternative Workshop preview: four pawns side by side facing the camera, in
        // outfits of the pack's apparel dyed in cloth colours, each pawn's hair, skin and age set, from two distances at three
        // moments (python3 anim_scripts/clothing_pack.py
        // --shot <picture> crops one to 1280 by 720 with the title).
        private static IEnumerator ClothingPreviewTest(bool cutout = false)
        {
            if (DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_SkirtMini") == null)
            {
                Check("clothing pack loaded", false, "run with M3AT_ADD_MODS=\"marumirai.m3atapparel\"");
                yield break;
            }
            // The footwear (lower-case names) is Boots and Stuff's, as the pack has none: add Techmago.BootsnStuff to
            // M3AT_ADD_MODS to have it on, else it is left off.
            string[][] outfits =
            {
                new[] { "Dress", "Tights", "shoes", "MaidHeaddress" },
                new[] { "CropTop", "SkirtMini", "Stockings", "boots", "Hairband", "Glasses" },
                new[] { "SleevelessDressLong", "sandals", "Ribbon", "Sunglasses" },
                new[] { "BasicShirt", "ShortShorts", "Socks", "boots", "Gloves", "Scarf", "Goggles" },
            };
            // Cloth colours per outfit, a colour a piece in turn (the preview's sample colours).
            Color[][] colours =
            {
                new[] { new Color(0.22f, 0.24f, 0.32f), new Color(0.95f, 0.93f, 0.90f), new Color(0.25f, 0.20f, 0.18f), new Color(0.97f, 0.97f, 0.97f) },
                new[] { new Color(0.86f, 0.36f, 0.38f), new Color(0.30f, 0.30f, 0.34f), new Color(0.95f, 0.93f, 0.90f), new Color(0.45f, 0.30f, 0.20f), new Color(0.86f, 0.36f, 0.38f), Color.white },
                new[] { new Color(0.36f, 0.52f, 0.80f), new Color(0.78f, 0.62f, 0.42f), new Color(0.95f, 0.90f, 0.78f), Color.white },
                new[] { new Color(0.42f, 0.62f, 0.44f), new Color(0.40f, 0.45f, 0.60f), new Color(0.95f, 0.93f, 0.90f), new Color(0.40f, 0.28f, 0.18f), new Color(0.40f, 0.28f, 0.18f), new Color(0.93f, 0.70f, 0.40f), Color.white },
            };
            Gender[] genders = { Gender.Female, Gender.Female, Gender.Female, Gender.Male };
            // Each pawn's look set, so the picture doesn't hang on what the generator gave (scars, grey hair, a beard).
            string[] hairs = { "Bob", "Ponytails", "Long", "Mop" };
            Color[] hairColours = { new Color(0.32f, 0.20f, 0.13f), new Color(0.75f, 0.30f, 0.16f), new Color(0.90f, 0.78f, 0.52f), new Color(0.12f, 0.10f, 0.10f) };
            Color[] skins = { new Color(0.98f, 0.86f, 0.74f), new Color(0.95f, 0.80f, 0.66f), new Color(0.86f, 0.68f, 0.52f), new Color(0.62f, 0.45f, 0.33f) };
            List<Pawn> pawns = new List<Pawn>();
            Rand.PushState(20261206);
            try
            {
                for (int k = 0; k < outfits.Length; k++)
                {
                    Pawn pawn = NewPawn(middle + new IntVec3(k - 1, 0, 0), null);
                    pawn.gender = genders[k];
                    pawn.story.bodyType = genders[k] == Gender.Male ? BodyTypeDefOf.Male : BodyTypeDefOf.Female;
                    pawn.ageTracker.AgeBiologicalTicks = (22L + 2 * k) * GenDate.TicksPerYear;
                    pawn.health.RemoveAllHediffs();
                    pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(hairs[k]) ?? pawn.story.hairDef;
                    pawn.story.HairColor = hairColours[k];
                    pawn.story.skinColorOverride = skins[k];
                    if (pawn.style != null)
                    {
                        pawn.style.beardDef = BeardDefOf.NoBeard;
                        pawn.style.FaceTattoo = TattooDefOf.NoTattoo_Face;
                        pawn.style.BodyTattoo = TattooDefOf.NoTattoo_Body;
                    }
                    pawn.apparel.DestroyAll();
                    for (int n = 0; n < outfits[k].Length; n++)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_" + outfits[k][n]);
                        if (def == null)
                        {
                            continue;
                        }
                        Apparel a = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                        CompColorable dye = a.TryGetComp<CompColorable>();
                        if (dye != null && def.MadeFromStuff)
                        {
                            dye.SetColor(colours[k][n]);
                        }
                        pawn.apparel.Wear(a, false);
                    }
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    pawn.Rotation = Rot4.South;
                    pawns.Add(pawn);
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns.ToArray());
            foreach (Pawn p in pawns)
            {
                Hold(p);
                p.Rotation = Rot4.South;
            }
            // Long enough for every pawn's hair and garments to be built before the pictures.
            yield return Ticks(30, "clothingpreview", pawns[0]);
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return Ticks(5, "clothingpreview", pawns[0]);
            }
            yield return Ticks(60, "clothingpreview", pawns[0]);
            if (cutout)
            {
                // clothingcutout: each of the left two close up, then the same view on the same paused frame with that
                // pawn taken away, so the pawn is cut out by the difference (python3 anim_scripts/clothing_pack.py --cutout).
                // Nothing moves between the two: stills are paused and no tick is run between them.
                // Every pairing of three heights (level, a little above, well above) and three sides (straight on, a
                // quarter turn each way), each pawn facing south, so the best angle can be picked.
                oneView = true;
                lookHeight = 0.6f;
                lookDistance = 2.0f;
                for (int k = 0; k < 2; k++)
                {
                    Pawn pawn = pawns[k];
                    IntVec3 at = pawn.Position;
                    foreach (float pitch in new[] { 4f, 15f, 28f })
                    {
                        foreach (float yaw in new[] { 0f, -25f, 25f })
                        {
                            ClearMotes();
                            pawn.Rotation = Rot4.South;
                            lookAt = pawn.DrawPos;
                            lookPitch = pitch;
                            lookYaw = yaw;
                            yield return Ticks(2, "clothingcutout", pawn);
                            string tag = "cut" + k + "_p" + Mathf.RoundToInt(pitch) + "_y" + Mathf.RoundToInt(yaw);
                            yield return Shot(tag + "_with");
                            pawn.DeSpawn();
                            yield return Shot(tag + "_without");
                            GenSpawn.Spawn(pawn, at, map, Rot4.South);
                            Hold(pawn);
                            yield return Ticks(20, "clothingcutout", pawns[2]);
                        }
                    }
                }
                oneView = false;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                lookPitch = LookPitch;
                yield break;
            }
            oneView = true;
            lookAt = (pawns[1].DrawPos + pawns[2].DrawPos) / 2f;
            lookYaw = 0f;
            lookPitch = 6f;
            lookHeight = 0.6f;
            // Two distances, three moments each (the idle fidgets: a hand to the hair, a look round), to pick from.
            for (int moment = 0; moment < 3; moment++)
            {
                foreach (float distance in new[] { 2.8f, 3.3f })
                {
                    ClearMotes();
                    lookDistance = distance;
                    yield return Ticks(2, "clothingpreview", pawns[0]);
                    yield return Shot("four_" + Mathf.RoundToInt(distance * 10) + "_" + moment);
                }
                yield return Ticks(90, "clothingpreview", pawns[0]);
            }
            // The left three alone, closer (the Workshop's thumbnails are small): the fourth sent away, the camera on
            // the middle one, straight on and turned a little away from the sun.
            pawns[3].DeSpawn();
            Hold(pawns[0]);
            Hold(pawns[1]);
            Hold(pawns[2]);
            yield return Ticks(5, "clothingpreview", pawns[0]);
            for (int moment = 0; moment < 2; moment++)
            {
                foreach (float yaw in new[] { 0f, -12f })
                {
                    foreach (float distance in new[] { 2.1f, 2.4f })
                    {
                        ClearMotes();
                        foreach (Pawn p in pawns.Take(3))
                        {
                            p.Rotation = Rot4.South;
                        }
                        lookAt = pawns[1].DrawPos;
                        lookYaw = yaw;
                        lookDistance = distance;
                        yield return Ticks(2, "clothingpreview", pawns[0]);
                        yield return Shot("three_" + Mathf.RoundToInt(distance * 10) + "_yaw" + Mathf.RoundToInt(-yaw) + "_" + moment);
                    }
                }
                yield return Ticks(90, "clothingpreview", pawns[0]);
            }
            oneView = false;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            foreach (Pawn p in pawns.Take(3))
            {
                Note(p.gender + ": " + string.Join(", ", p.apparel.WornApparel.Select(a => a.def.defName + " " + WalkFigures.AutoStandIns(a.def))));
            }
        }

        // How often the people the game makes wear M3AT Apparel's footwear (PackRarity.WearPostfix), gloves and scarf: a few
        // hundred pawns of three kinds generated (not spawned), counted among those the game dressed at all. Wants the
        // footwear loaded: M3AT_PACK_ON="Apparel_Shoes,Apparel_Boots,Apparel_Sandals,Apparel_Socks". Then the fake shoes'
        // switch (ClothingPackChoices.Set): off when a shoe item is turned on, on again when the last is turned off; the
        // player's choices and setting put back.
        private static IEnumerator PackWearTest()
        {
            // Other mods' footwear (ShoeMods): with Boots and Stuff loaded it is found and the fake shoes' default is off, with
            // the note under the option saying why; without it, neither it nor M3AT Apparel's footwear counts as another mod's.
            bool bootsAndStuff = ModsConfig.IsActive("Techmago.BootsnStuff");
            Note("Footwear mods found: " + (ShoeMods.OtherMods.Count > 0 ? string.Join(", ", ShoeMods.OtherMods) : "none")
                 + "; fake shoes default " + (ShoeMods.FakeShoesDefault ? "on" : "off") + ", now " + (SettingsMod.Settings.shoes ? "on" : "off")
                 + (SettingsMod.Settings.shoesChosen ? " (the player's choice)" : " (automatic)") + "; note: " + (ShoeMods.OffReason() ?? "none"));
            if (bootsAndStuff)
            {
                Check("shoemods_found", ShoeMods.OtherMods.Any(n => n.Contains("Boots")), string.Join(", ", ShoeMods.OtherMods));
                Check("shoemods_default_off", !ShoeMods.FakeShoesDefault && ShoeMods.OffReason() != null
                      && (SettingsMod.Settings.shoesChosen || !SettingsMod.Settings.shoes), ShoeMods.OffReason() ?? "no note");
            }
            else
            {
                Check("shoemods_none", ShoeMods.OtherMods.Count == 0, string.Join(", ", ShoeMods.OtherMods));
            }
            if (DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Shoes") == null)
            {
                Check("packwear_loaded", false, "no Apparel_Shoes: run with M3AT_ADD_MODS=\"marumirai.m3atapparel\" and M3AT_PACK_ON");
                yield break;
            }
            string[] kinds = { "Colonist", "Villager", "Tribal_Warrior" };
            string[] items = { "Apparel_Shoes", "Apparel_Boots", "Apparel_Sandals", "Apparel_Socks", "Apparel_Gloves", "Apparel_Scarf" };
            const int Count = 400;
            Rand.PushState(20261207);
            try
            {
                foreach (string kindName in kinds)
                {
                    PawnKindDef kind = DefDatabase<PawnKindDef>.GetNamedSilentFail(kindName);
                    if (kind == null)
                    {
                        Note(kindName + ": no such kind");
                        continue;
                    }
                    Faction faction = kind.defaultFactionDef != null ? Find.FactionManager.FirstFactionOfDef(kind.defaultFactionDef) : null;
                    if (kindName == "Colonist")
                    {
                        faction = Faction.OfPlayer;
                    }
                    int dressed = 0, shod = 0, anyShod = 0, anySocks = 0;
                    Dictionary<string, int> wearing = new Dictionary<string, int>();
                    Dictionary<string, int> extremities = new Dictionary<string, int>();   // every item on the feet, hands or neck, any mod's
                    for (int n = 0; n < Count; n++)
                    {
                        Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, faction, forceGenerateNewPawn: true,
                            developmentalStages: DevelopmentalStage.Adult));
                        if (pawn.apparel == null || pawn.apparel.WornApparelCount == 0)
                        {
                            continue;
                        }
                        dressed++;
                        bool feet = false;
                        foreach (string item in items)
                        {
                            if (pawn.apparel.WornApparel.Any(a => a.def.defName == item))
                            {
                                wearing[item] = wearing.TryGetValue(item, out int c) ? c + 1 : 1;
                                feet |= item == "Apparel_Shoes" || item == "Apparel_Boots" || item == "Apparel_Sandals";
                            }
                        }
                        if (feet)
                        {
                            shod++;
                        }
                        bool middleFeet = false, skinFeet = false;
                        foreach (Apparel a in pawn.apparel.WornApparel)
                        {
                            List<BodyPartGroupDef> g = a.def.apparel.bodyPartGroups;
                            if (g.Any(x => x.defName == "Feet" || x.defName == "Hands" || x.defName == "Neck"))
                            {
                                string key = a.def.defName + (a.def.modContentPack != null ? " (" + a.def.modContentPack.Name + ")" : "");
                                extremities[key] = extremities.TryGetValue(key, out int c) ? c + 1 : 1;
                            }
                            if (g.Any(x => x.defName == "Feet"))
                            {
                                middleFeet |= a.def.apparel.layers.Contains(ApparelLayerDefOf.Middle);
                                skinFeet |= a.def.apparel.layers.Contains(ApparelLayerDefOf.OnSkin);
                            }
                        }
                        anyShod += middleFeet ? 1 : 0;
                        anySocks += skinFeet ? 1 : 0;
                    }
                    string Share(int k) => dressed == 0 ? "-" : (100f * k / dressed).ToString("F0") + "%";
                    Note(kindName + ": " + dressed + " of " + Count + " dressed; shoes, boots or sandals " + Share(shod) + "; "
                         + string.Join(", ", items.Select(it => it.Substring("Apparel_".Length) + " " + Share(wearing.TryGetValue(it, out int c) ? c : 0))));
                    Note(kindName + ", any mod's: footwear " + Share(anyShod) + ", socks or wraps " + Share(anySocks) + "; "
                         + string.Join(", ", extremities.OrderByDescending(kv => kv.Value).Select(kv => kv.Key + " " + Share(kv.Value))));
                    float Frac(string it) => dressed == 0 ? 0f : (wearing.TryGetValue(it, out int c) ? c : 0) / (float)dressed;
                    // Any mod's footwear counts (with Boots and Stuff its boots take some of the places ours would).
                    float shodShare = dressed == 0 ? 0f : anyShod / (float)dressed;
                    Check("packwear_" + kindName + "_shod", shodShare > 0.84f && shodShare < 0.96f, (100f * shodShare).ToString("F0") + "%, want about 90%");
                    if (kindName != "Tribal_Warrior")
                    {
                        Check("packwear_" + kindName + "_mostly_shoes", Frac("Apparel_Shoes") > 2f * Frac("Apparel_Boots"),
                              "shoes " + (100f * Frac("Apparel_Shoes")).ToString("F0") + "%, boots " + (100f * Frac("Apparel_Boots")).ToString("F0") + "%");
                        if (!bootsAndStuff)   // (with it our socks aren't loaded, and its own never generate: noted above)
                        {
                            Check("packwear_" + kindName + "_socks", Frac("Apparel_Socks") > 0.84f && Frac("Apparel_Socks") < 0.96f,
                                  (100f * Frac("Apparel_Socks")).ToString("F0") + "%, want about 90%");
                        }
                        Check("packwear_" + kindName + "_gloves_scarf", Frac("Apparel_Gloves") < 0.07f && Frac("Apparel_Scarf") < 0.07f,
                              "gloves " + (100f * Frac("Apparel_Gloves")).ToString("F1") + "%, scarf " + (100f * Frac("Apparel_Scarf")).ToString("F1") + "%, want about 3%");
                    }
                    // (No frame waited inside the pushed Rand state: the game empties Rand's state stack every frame.)
                }
            }
            finally
            {
                Rand.PopState();
            }
            yield return null;
            // The fake shoes' switch, on the tab's own path.
            Settings settings = SettingsMod.Settings;
            bool shoesWas = settings.shoes;
            Dictionary<string, bool> choicesWas = new Dictionary<string, bool>(settings.packItems);
            ClothingPackChoices.SetForcingAside(true);   // (M3AT_PACK_ON would keep the footwear on throughout)
            List<ClothingPackChoices.Item> shoeItems = ClothingPackChoices.Listed().Where(it => it.fakeShoes).ToList();
            foreach (ClothingPackChoices.Item it in shoeItems)
            {
                settings.packItems[it.defName] = false;
            }
            settings.shoes = true;
            ClothingPackChoices.Set(shoeItems[0], true);
            bool offAfterOn = !settings.shoes;
            ClothingPackChoices.Set(shoeItems[1], true);
            ClothingPackChoices.Set(shoeItems[0], false);
            bool stillOffWithOne = !settings.shoes;
            ClothingPackChoices.Set(shoeItems[1], false);
            bool onAfterAllOff = settings.shoes;
            Check("packwear_fake_shoes_switch", offAfterOn && stillOffWithOne && onAfterAllOff,
                  "off after the first on " + offAfterOn + ", off with one left " + stillOffWithOne + ", on after the last off " + onAfterAllOff);
            settings.packItems.Clear();
            foreach (KeyValuePair<string, bool> kv in choicesWas)
            {
                settings.packItems[kv.Key] = kv.Value;
            }
            settings.shoes = shoesWas;
            ClothingPackChoices.SetForcingAside(false);
        }

        // M3AT Apparel (marumirai.M3ATApparel, the "M3AT Apparel" folder, anim_scripts/clothing_pack.py): its apparel worn in
        // outfits, checking every piece of each outfit stays on (the layers and body part groups let them be worn together)
        // and each is drawn as its own garment, then every skirt and dress alone over tights; front and side pictures.
        private static IEnumerator ClothingPackTest()
        {
            Rand.PushState(20261205);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.gender = Gender.Female;
            pawn.story.bodyType = BodyTypeDefOf.Female;
            if (DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_SkirtMini") == null)
            {
                Check("clothing pack loaded", false, "no Apparel_SkirtMini: run with M3AT_ADD_MODS=\"marumirai.m3atapparel\"");
                yield break;
            }
            // The options' item choices (ClothingPackChoices): the pack's patch listed its items for the tab, and the footwear,
            // off by default, was left out unless the player turned it on.
            Check("clothingpack_choices_listed", ClothingPackChoices.Items.Count == 34, ClothingPackChoices.Items.Count + " items listed");
            foreach (ClothingPackChoices.Item item in ClothingPackChoices.Items)
            {
                if (item.group == "Footwear" && (item.unless == null || !ModsConfig.IsActive(item.unless)))
                {
                    bool loaded = DefDatabase<ThingDef>.GetNamedSilentFail(item.defName) != null;
                    Check("clothingpack_choice_" + item.defName, loaded == ClothingPackChoices.IsOn(item), (loaded ? "loaded" : "left out") + ", " + (ClothingPackChoices.IsOn(item) ? "on" : "off"));
                }
            }
            // The how-often sliders (PackRarity): the whole pack's share times a group's goes into a weighed item's commonality,
            // and into an item's allow chance where the pack limits that (gloves); 0 is never. The player's own values put back after.
            {
                Settings settings = SettingsMod.Settings;
                float packWas = settings.packGenerate;
                Dictionary<string, float> groupsWas = new Dictionary<string, float>(settings.packGroupGenerate);
                ThingDef dress = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Dress");
                ThingDef gloves = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Gloves");
                settings.packGenerate = 1f;
                settings.packGroupGenerate.Clear();
                PackRarity.Apply();
                float dressOwn = dress.generateCommonality, glovesOwn = gloves.generateAllowChance;
                settings.packGenerate = 0.5f;
                PackRarity.SetGroupShare("Dresses", 3f);
                PackRarity.Apply();
                Check("clothingpack_generate_dress", Mathf.Abs(dress.generateCommonality - dressOwn * 1.5f) < 0.0001f, dressOwn + " -> " + dress.generateCommonality + " at 50% x 300%");
                Check("clothingpack_generate_gloves", Mathf.Abs(gloves.generateAllowChance - glovesOwn * 0.5f) < 0.0001f, glovesOwn + " -> " + gloves.generateAllowChance + " allowed at 50%");
                // An item's own value (the tab's item sliders): the dress's weight and the gloves' share allowed, then the
                // multipliers on top of it.
                ClothingPackChoices.Item dressItem = ClothingPackChoices.Items.Find(i => i.defName == "Apparel_Dress");
                ClothingPackChoices.Item glovesItem = ClothingPackChoices.Items.Find(i => i.defName == "Apparel_Gloves");
                Dictionary<string, float> itemsWas = new Dictionary<string, float>(settings.packItemValues);
                PackRarity.SetItemValue(dressItem, 0.4f);
                PackRarity.SetItemValue(glovesItem, 0.5f);
                Check("clothingpack_item_dress", Mathf.Abs(dress.generateCommonality - 0.4f * 1.5f) < 0.0001f, "own 0.4 -> " + dress.generateCommonality + " at 50% x 300%");
                Check("clothingpack_item_gloves", Mathf.Abs(gloves.generateAllowChance - 0.25f) < 0.0001f, "own 50% -> " + gloves.generateAllowChance + " at 50%");
                bool shown = PackRarity.ItemValues(dressItem, out bool byAllow, out float own, out float pack, out float used);
                Check("clothingpack_item_values", shown && !byAllow && Mathf.Abs(own - 0.4f) < 0.0001f && Mathf.Abs(pack - dressOwn) < 0.0001f && Mathf.Abs(used - 0.6f) < 0.0001f,
                    "own " + own + ", pack " + pack + ", used " + used);
                settings.packItemValues.Clear();
                foreach (KeyValuePair<string, float> v in itemsWas)
                {
                    settings.packItemValues[v.Key] = v.Value;
                }
                // The tank top (the pack's own without UnderWhere, else UnderWhere's) is drawn as the tank top garment.
                ThingDef tank = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Tanktop");
                Check("clothingpack_tanktop", (tank != null) != ModsConfig.IsActive("Malistaticy.UnderWhere"), tank != null ? "loaded" : "not loaded");
                settings.packGenerate = 0f;
                PackRarity.Apply();
                Check("clothingpack_generate_never", dress.generateCommonality == 0f && gloves.generateAllowChance == 0f, "dress " + dress.generateCommonality + ", gloves " + gloves.generateAllowChance + " at 0%");
                settings.packGenerate = packWas;
                settings.packGroupGenerate.Clear();
                foreach (KeyValuePair<string, float> g in groupsWas)
                {
                    settings.packGroupGenerate[g.Key] = g.Value;
                }
                PackRarity.Apply();
            }
            List<string[]> outfits = new List<string[]>
            {
                new[] { "CropTop", "SkirtMini", "Stockings", "Hairband" },
                new[] { "Dress", "Tights", "Scarf", "Glasses" },
                new[] { "SleevelessDressLong", "Ribbon", "Sunglasses" },
                new[] { "Leotard", "Tights", "MaidHeaddress", "Gloves" },
                new[] { "Tanktop", "ShortShorts", "Goggles" },
                new[] { "BasicShirt", "Pants", "Leotard", "Tights" },
                new[] { "BasicShirt", "Pants", "Gorget" },
            };
            // With Combat Extended: a dress under its tactical vest and backpack (its Webbing and Backpack layers), and the
            // CE patch's armour (M3AT Apparel's CE folder) checked on a few items.
            bool ce = ModsConfig.IsActive("CETeam.CombatExtended");
            if (ce)
            {
                outfits.Add(new[] { "DressMidi", "Tights", "Scarf", "CE:CE_Apparel_TacVest", "CE:CE_Apparel_Backpack" });
                foreach (KeyValuePair<string, float> want in new Dictionary<string, float> { { "Apparel_Dress", 1f }, { "Apparel_Tights", 0.5f }, { "Apparel_Gloves", 1.5f } })
                {
                    ThingDef d = DefDatabase<ThingDef>.GetNamedSilentFail(want.Key);
                    float got = d == null ? -1f : d.GetStatValueAbstract(StatDefOf.StuffEffectMultiplierArmor);
                    Check("clothingpack_ce_" + want.Key, Mathf.Approximately(got, want.Value), "armour multiplier " + got + ", want " + want.Value);
                }
                ThingDef gorget = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Gorget");
                float sharp = gorget == null ? -1f : gorget.GetStatValueAbstract(StatDefOf.ArmorRating_Sharp);
                Check("clothingpack_ce_gorget", Mathf.Approximately(sharp, 4f), "sharp " + sharp);
            }
            Note("Combat Extended " + (ce ? "active" : "not active"));
            foreach (string length in new[] { "SkirtMini", "Skirt", "SkirtMedium", "SkirtMidi", "SkirtLong", "DressMini", "DressShort",
                "Dress", "DressMidi", "DressLong", "SleevelessDressMini", "SleevelessDressShort", "SleevelessDress",
                "SleevelessDressMidi", "SleevelessDressLong" })
            {
                outfits.Add(length.StartsWith("Skirt") ? new[] { "BasicShirt", length, "Tights" } : new[] { length, "Tights" });
            }
            string[] vanilla = { "BasicShirt", "Pants" };
            lookPitch = 10f;
            foreach (string[] outfit in outfits)
            {
                pawn.apparel.DestroyAll();
                List<ThingDef> defs = new List<ThingDef>();
                foreach (string name in outfit)
                {
                    string defName = name.StartsWith("CE:") ? name.Substring(3) : "Apparel_" + name;
                    if (name == "Tanktop" && ModsConfig.IsActive("Malistaticy.UnderWhere"))
                    {
                        defName = "UnderWhere_Tanktop";   // the pack leaves its own out for UnderWhere's
                    }
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                    if (def == null)
                    {
                        Check("clothingpack_" + name + "_loaded", false, "no " + defName);
                        continue;
                    }
                    defs.Add(def);
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                string tag = string.Join("_", outfit).Replace("CE:CE_Apparel_", "");
                List<string> off = defs.FindAll(d => !pawn.apparel.WornApparel.Any(a => a.def == d)).ConvertAll(d => d.defName);
                Check("clothingpack_worn_" + tag, off.Count == 0, off.Count == 0 ? "all worn" : "taken off: " + string.Join(", ", off));
                List<string> drawnAs = new List<string>();
                foreach (ThingDef def in defs)
                {
                    string drawn = WalkFigures.AutoStandIns(def);
                    bool ours = def.defName.StartsWith("Apparel_");
                    string name = ours ? def.defName.Substring("Apparel_".Length) : def.defName;
                    drawnAs.Add(name + " as " + drawn);
                    if (ours && System.Array.IndexOf(vanilla, name) < 0)
                    {
                        Check("clothingpack_own_" + name, drawn == "own " + name, drawn);
                    }
                }
                Hold(pawn);
                yield return Ticks(5, "clothingpack", pawn);
                Note(tag + ": " + string.Join("; ", drawnAs) + "; drawn: " + WalkFigures.AutoHidingReport(pawn));
                foreach (float yaw in new[] { 0f, 60f })
                {
                    Look(pawn, yaw);
                    yield return Ticks(5, "clothingpack", pawn);
                    yield return Shot(tag + "_" + Mathf.RoundToInt(yaw));
                }
            }
            lookPitch = LookPitch;
            Note("Look: each skirt and dress at its own length over the tights, the stockings and tights under the skirts and trousers, the leotard under the shirt, the hair pieces over the hair, the gorget over the shirt; with CE, the vest and backpack over the dress.");
            // The game's own 2D portrait (the colonist bar's) in the torso items alone, which borrow the basic shirt's worn
            // sprite so the pawn isn't drawn bare there (clothing_pack.py, WORN).
            foreach (string torso in new[] { "Dress", "CropTop", "Leotard" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_" + torso);
                if (def == null)
                {
                    continue;
                }
                pawn.apparel.DestroyAll();
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                Check("clothingpack_worn_sprite_" + torso, def.apparel.wornGraphicPath != null, def.apparel.wornGraphicPath ?? "none");
                PortraitsCache.SetDirty(pawn);
                RenderTexture rt = PortraitsCache.Get(pawn, new Vector2(512f, 512f), Rot4.South, default(Vector3), 1f, false, false);
                for (int i = 0; i < 4; i++)
                {
                    yield return null;
                }
                rt = PortraitsCache.Get(pawn, new Vector2(512f, 512f), Rot4.South, default(Vector3), 1f, false, false);
                Color32[] px = rt != null ? IsoRim.Api.ReadSpritePixels(rt, 512) : null;
                if (px != null && px.Length == 512 * 512)
                {
                    Texture2D tex = new Texture2D(512, 512, TextureFormat.RGBA32, false);
                    tex.SetPixels32(px);
                    tex.Apply();
                    string file = Path.Combine(outDir, "clothingpack_portrait_" + torso + ".png");
                    File.WriteAllBytes(file, tex.EncodeToPNG());
                    UnityEngine.Object.Destroy(tex);
                    report.AppendLine("- picture `" + Path.GetFileName(file) + "`");
                }
            }
            // The options' Apparel tab, pictured from the game window (SnapWindow: autotest.sh takes it).
            SettingsMod.OpenOptions(2);
            yield return WaitReal(1.5f);
            yield return SnapWindow("clothingpack_tab");
            // Again with three groups opened to their items and sliders, one item away from the pack's value (gold, with Reset).
            ClothingPackTab.open.Add("Tops");
            ClothingPackTab.open.Add("Gloves");
            ClothingPackTab.open.Add("Footwear");
            ClothingPackChoices.Item cropItem = ClothingPackChoices.Items.Find(i => i.defName == "Apparel_CropTop");
            bool cropHad = SettingsMod.Settings.packItemValues.TryGetValue(cropItem.defName, out float cropWas);
            PackRarity.SetItemValue(cropItem, 0.5f);
            yield return WaitReal(1f);
            yield return SnapWindow("clothingpack_tab_open");
            if (cropHad)
            {
                SettingsMod.Settings.packItemValues[cropItem.defName] = cropWas;
            }
            else
            {
                SettingsMod.Settings.packItemValues.Remove(cropItem.defName);
            }
            PackRarity.Apply();
            ClothingPackTab.open.Clear();
            Find.WindowStack.TryRemove(typeof(RimWorld.Dialog_ModSettings), false);
        }

        // Combat Extended's tactical vest (Webbing, let out over what is under it, LetOut.cs) over The Dead Man's Switch's
        // apparel, each alone and with the vest, front, back and side: a report had the vest pushed far out over some
        // of it (the uniform?). Notes what each is drawn as and every let-out worked out with how far it went.
        private static IEnumerator DmsVestTest()
        {
            Rand.PushState(20261122);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.gender = Gender.Male;
            pawn.story.bodyType = BodyTypeDefOf.Male;
            bool varied = SettingsMod.Settings.variedBodies;
            SettingsMod.Settings.variedBodies = false;
            Hold(pawn);
            Look(pawn, 0f);
            for (int k = 0; k < 20 && WalkFigures.Skin == null; k++)
            {
                yield return Ticks(5, "dmsvest", pawn);
            }
            SkinnedFigure fig = WalkFigures.Skin;
            ThingDef vest = DefDatabase<ThingDef>.GetNamedSilentFail("CE_Apparel_TacVest");
            if (fig == null || vest == null)
            {
                Check("chibi and CE's tactical vest loaded", false, fig == null ? "no skinned figure" : "no CE_Apparel_TacVest");
                yield break;
            }
            string[][] outfits =
            {
                new[] { "DMS_Apparel_UnitSuit" },
                new[] { "DMS_Apparel_UnitSuit", "DMS_Apparel_TacticalVest" },
                new[] { "DMS_Apparel_BionicSuit" },
                new[] { "DMS_Apparel_BionicSuitHeavy" },
                new[] { "DMS_Apparel_UnitSuit", "DMS_Apparel_TacticalCloak" },
                new[] { "DMS_Apparel_UnitSuit", "DMS_Apparel_GarrisonCoat" },
                new[] { "DMS_Apparel_HazardSuit" },
                new[] { "DMS_Apparel_UnitSuit", "DMS_Apparel_PowerSkeleton" },
            };
            lookDistance = 1.8f;
            lookHeight = 0.6f;
            lookPitch = 10f;
            foreach (string[] outfit in outfits)
            {
                List<string> drawnAs = new List<string>();
                foreach (string name in outfit)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def == null)
                    {
                        drawnAs.Add(name + " not loaded");
                        continue;
                    }
                    List<string> names = new List<string>();
                    foreach (int g in fig.GarmentOf(def) >= 0 ? new[] { fig.GarmentOf(def) } : fig.StandInsFor(def))
                    {
                        names.Add(fig.PieceName(g));
                    }
                    drawnAs.Add(name + " (" + string.Join(", ", def.apparel.layers.ConvertAll(l => l.defName)) + ") as " + (names.Count > 0 ? string.Join("+", names) : "none"));
                }
                Note(string.Join("; ", drawnAs));
                string tag = string.Join("_", System.Array.ConvertAll(outfit, n => n.Replace("DMS_Apparel_", "")));
                foreach (bool withVest in new[] { false, true })
                {
                    pawn.apparel.DestroyAll();
                    foreach (string name in outfit)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        }
                    }
                    if (withVest)
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(vest, GenStuff.DefaultStuffFor(vest)), false);
                    }
                    SkinnedFigure.LetOutNotes.Clear();
                    foreach (float yaw in new[] { 0f, 180f, 90f })
                    {
                        Look(pawn, yaw);
                        yield return Ticks(3, "dmsvest", pawn);
                        yield return Shot(tag + (withVest ? "_vest_" : "_") + Mathf.RoundToInt(yaw));
                    }
                    foreach (string line in SkinnedFigure.LetOutNotes)
                    {
                        Note("  " + line);
                    }
                }
            }
            SettingsMod.Settings.variedBodies = varied;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: the tactical vest lying on what is under it, not stood off it.");
        }

        // Open-fronted garments stand in only for apparel drawn open down the front (OpenFronts.cs): the game's own duster
        // and lab coat measured open and the robe closed, every apparel with no garment of its own noted with its front's
        // gap and what is drawn for it, checking none drawn as an open-fronted garment has a closed front; then a pawn in
        // the first loaded of some closed outfits the duster stood in for (mods' tribal cloak, maid dress, fatigues,
        // vacsuit), front and three quarters.
        private static IEnumerator OpenFrontTest()
        {
            Rand.PushState(20261120);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            Hold(pawn);
            Look(pawn, 0f);
            for (int k = 0; k < 20 && WalkFigures.Skin == null; k++)
            {
                yield return Ticks(5, "openfront", pawn);   // (the chibi loads on its first draw)
            }
            SkinnedFigure fig = WalkFigures.Skin;
            if (fig == null)
            {
                Check("chibi loaded", false, "no skinned figure");
                yield break;
            }
            const float least = 0.45f;   // SkinnedFigure.OpenFrontLeast
            foreach (string name in new[] { "Apparel_Duster", "Apparel_LabCoat", "Apparel_Robe" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note(name + ": not loaded");
                    continue;
                }
                float share = SkinnedFigure.OpenFrontShare(def);
                bool open = name != "Apparel_Robe";
                Check(name + " measured " + (open ? "open" : "closed"), open ? share >= least : share >= 0f && share < least, share.ToString("F2"));
            }
            List<string> lines = new List<string>(), wrong = new List<string>();
            foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
            {
                if (def.apparel == null || fig.GarmentOf(def) >= 0)
                {
                    continue;
                }
                int[] drawn = fig.AutoStandInsFor(def);
                List<string> names = new List<string>();
                bool openDrawn = false;
                foreach (int g in drawn)
                {
                    names.Add(fig.PieceName(g));
                    openDrawn |= fig.PieceName(g) == "Duster" || fig.PieceName(g) == "LabCoat";
                }
                float share = SkinnedFigure.OpenFrontShare(def);
                if (openDrawn || share >= 0.1f)
                {
                    lines.Add(def.defName + " [" + (def.modContentPack != null ? def.modContentPack.PackageId : "?") + "] front gap "
                        + share.ToString("F2") + " -> " + (names.Count > 0 ? string.Join("+", names) : "none"));
                }
                if (openDrawn && share < least)
                {
                    wrong.Add(def.defName);
                }
            }
            lines.Sort(StringComparer.Ordinal);
            foreach (string line in lines)
            {
                Note(line);
            }
            Check("no closed apparel drawn as an open-fronted garment", wrong.Count == 0, string.Join(", ", wrong));
            ThingDef cloak = null;
            foreach (string name in new[] { "Apparel_TribalCloak", "Kiiro_MaidDressI", "pphhyy_BHFatigue", "Kiiro_Vacsuit" })
            {
                cloak = cloak ?? DefDatabase<ThingDef>.GetNamedSilentFail(name);
            }
            if (cloak == null)
            {
                Note("none of the closed outfits the duster stood in for is loaded (their mods are off), so no pictures");
                yield break;
            }
            pawn.apparel.DestroyAll();
            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(cloak, GenStuff.DefaultStuffFor(cloak)), false);
            lookDistance = 2f;
            lookHeight = 0.6f;
            foreach (float yaw in new[] { 0f, 35f })
            {
                Look(pawn, yaw);
                yield return Ticks(3, "openfront", pawn);
                yield return Shot(cloak.defName + "_" + Mathf.RoundToInt(yaw));
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: " + cloak.defName + " drawn closed, no skin down its front.");
        }

        // Looking into a sleeve's cuff: a drafted rifleman in trousers, a shirt and a parka close up from the front and
        // above, where the parka's right cuff swings off the wrist (hide_edges.py), with the clothes' occlusion full, at half
        // strength (the blended redraw, MarusSmoothSoftAfterAO) and off.
        private static IEnumerator SleeveTest()
        {
            Rand.PushState(20261119);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, "Gun_AssaultRifle");
            }
            finally
            {
                Rand.PopState();
            }
            bool outlines = SettingsMod.Settings.outlines;
            bool occlusion = SettingsMod.Settings.clothesOcclusion;
            float strength = SettingsMod.Settings.clothesOcclusionStrength;
            lookDistance = 1.3f;
            lookHeight = 0.65f;
            // A short-sleeved shirt under the parka (the skin fills its cuff, hide_edges.py's opens) and a long-sleeved one
            // (the shirt's cuff does, UnderOf's OverOpens).
            foreach (string shirt in new[] { "Apparel_BasicShirt", "Apparel_CollarShirt" })
            {
                pawn.apparel.DestroyAll();
                foreach (string name in new[] { "Apparel_Pants", shirt, "Apparel_Parka" })
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                pawn.drafter.Drafted = true;
                pawn.Rotation = Rot4.South;
                lookPitch = 25f;
                Look(pawn, 0f);
                yield return WaitReal(2f);
                yield return Ticks(60, "sleeve", pawn);
                string outfit = shirt.Substring("Apparel_".Length).ToLowerInvariant();
                foreach (string run in new[] { "occlusion", "halfocclusion", "noocclusion" })
                {
                    SettingsMod.Settings.outlines = true;
                    SettingsMod.Settings.clothesOcclusion = run != "noocclusion";
                    SettingsMod.Settings.clothesOcclusionStrength = run == "halfocclusion" ? 0.5f : 1f;
                    foreach (float pitch in new[] { 25f, 50f })
                    {
                        lookPitch = pitch;
                        Look(pawn, 0f);
                        yield return Ticks(3, "sleeve", pawn);
                        yield return Shot(outfit + "_" + run + "_p" + Mathf.RoundToInt(pitch));
                    }
                }
            }
            SettingsMod.Settings.outlines = outlines;
            SettingsMod.Settings.clothesOcclusion = occlusion;
            SettingsMod.Settings.clothesOcclusionStrength = strength;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: into the right cuff: the wrist (or the collared shirt's cuff) fills it, no dark hole into the hand; no skin through the parka.");
        }

        // Faceting, a trial (OutlineOrder.cs Facet, MarusSmooth.frag.glsl _MarusFacet): one pawn in cloth (a collared shirt,
        // trousers, a jacket) and then in plate armour, standing close and then walking east and back, lit smooth (as now),
        // half faceted, faceted, and faceted on IsoRim's 26 snapped directions (the old look), to judge which reads best.
        private static IEnumerator FacetsTest()
        {
            Rand.PushState(20261207);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            bool? snap = SkinnedFigure.FacetSnapOverride;
            string[][] outfits =
            {
                new[] { "cloth", "Apparel_Pants", "Apparel_CollarShirt", "Apparel_Jacket" },
                new[] { "plate", "Apparel_Pants", "Apparel_BasicShirt", "Apparel_PlateArmor", "Apparel_SimpleHelmet" },
            };
            var variants = new[] { ("smooth", 0f, false), ("half", 0.5f, false), ("faceted", 1f, false), ("snapped", 1f, true) };
            foreach (string[] outfit in outfits)
            {
                pawn.apparel.DestroyAll();
                for (int i = 1; i < outfit.Length; i++)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(outfit[i]);
                    if (def != null)
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                }
                // Standing, drafted (so it holds still and faces south): every variant on the same pose, a few frames apart.
                pawn.jobs.StopAll();
                pawn.drafter.Drafted = true;
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.Rotation = Rot4.South;
                lookDistance = 1.8f;
                lookHeight = 0.6f;
                Look(pawn, 30f);
                yield return Ticks(40, "facets_" + outfit[0], pawn);
                foreach (var (name, amount, snapped) in variants)
                {
                    SkinnedFigure.Facet = amount;
                    SkinnedFigure.FacetSnapOverride = snapped;
                    yield return Ticks(1, "facets_" + outfit[0] + "_" + name, pawn);
                    yield return Shot(outfit[0] + "_" + name);
                }
                // Then walking east and back in each, for the shimmer (video runs).
                foreach (var (name, amount, snapped) in variants)
                {
                    SkinnedFigure.Facet = amount;
                    SkinnedFigure.FacetSnapOverride = snapped;
                    foreach (IntVec3 to in new[] { middle + new IntVec3(5, 0, 0), middle })
                    {
                        Job walk = JobMaker.MakeJob(JobDefOf.Goto, to);
                        walk.playerForced = true;
                        pawn.jobs.StartJob(walk, JobCondition.InterruptForced);
                        for (int i = 0; i < 30 && (i == 0 || pawn.pather.Moving); i++)
                        {
                            yield return Ticks(4, "facets_" + outfit[0] + "_" + name + "_walk", pawn);
                            lookAt = pawn.DrawPos;
                        }
                    }
                }
            }
            SkinnedFigure.Facet = -1f;   // back to the option
            SkinnedFigure.FacetSnapOverride = snap;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: smooth is today's shading; half and faceted show the triangles; snapped is the figure as IsoRim lit it before MarusSmooth. Judge cloth and plate, standing and walking (shimmer).");
        }

        // A grid of outfits at faceting 0, 50% and 100% (the facetedClothes option's range), one view each at 11:00 in clear
        // weather, the pawn drafted and still, so the three of an outfit are the same pose: anim_scripts' grid is made from
        // the pictures afterwards. An item not loaded is noted and left out.
        private static IEnumerator FacetGridTest()
        {
            bool oneWas = oneView;
            oneView = true;
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            Rand.PushState(20261208);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            string[][] outfits =
            {
                new[] { "shirt", "Apparel_BasicShirt", "Apparel_Pants" },
                new[] { "dark", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Jacket" },   // dyed near black (below)
                new[] { "jacket", "Apparel_CollarShirt", "Apparel_Pants", "Apparel_Jacket", "Apparel_CowboyHat" },
                new[] { "duster", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Duster", "Apparel_BowlerHat" },
                new[] { "parka", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Parka", "Apparel_Tuque" },
                new[] { "tribal", "Apparel_TribalA", "Apparel_WarMask" },
                new[] { "robe", "Apparel_Robe", "Apparel_HatHood" },
                new[] { "flak", "Apparel_BasicShirt", "Apparel_FlakPants", "Apparel_FlakVest", "Apparel_AdvancedHelmet" },
                new[] { "plate", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_PlateArmor", "Apparel_SimpleHelmet" },
                new[] { "marine", "Apparel_PowerArmor", "Apparel_PowerArmorHelmet" },
                new[] { "cataphract", "Apparel_ArmorCataphract", "Apparel_ArmorHelmetCataphract" },
            };
            // Each column: its name, faceting, snapping (null: the options, armour only by default), the shade facing away from
            // the sun (IsoRim's 0.5; -1 the options) and the rim light. By default: the old smooth look, faceted at IsoRim's shade, and
            // the options as set. M3AT_FACETGRID=amounts shoots faceting 0, 50%, 100% and all snapped; =contrast the 2026-12-08 shade trials; =crease
            // auto smooth at 30, 45 and 60 degrees (the last value the crease there), unfaceted, against smooth and the options.
            var columns = LaunchEnv.Get("M3AT_FACETGRID") == "amounts"
                ? new[] { ("0", 0f, (bool?)null, 0.5f, 0f), ("50", 0.5f, (bool?)null, 0.5f, 0f), ("100", 1f, (bool?)null, 0.5f, 0f), ("snapped", 1f, (bool?)true, 0.5f, 0f) }
                : LaunchEnv.Get("M3AT_FACETGRID") == "contrast"
                ? new[] { ("now", 1f, (bool?)null, 0.5f, 0f), ("low35", 1f, (bool?)null, 0.35f, 0f), ("low25", 1f, (bool?)null, 0.25f, 0f),
                    ("rim", 1f, (bool?)null, 0.5f, 0.6f), ("low35rim", 1f, (bool?)null, 0.35f, 0.6f) }
                : LaunchEnv.Get("M3AT_FACETGRID") == "crease"
                ? new[] { ("smooth", 0f, (bool?)false, -1f, 0f), ("crease30", 0f, (bool?)false, -1f, 30f), ("crease45", 0f, (bool?)false, -1f, 45f),
                    ("crease60", 0f, (bool?)false, -1f, 60f), ("options", -1f, (bool?)null, -1f, -1f) }
                : new[] { ("smooth", 0f, (bool?)false, 0.5f, 0f), ("isorim", 1f, (bool?)null, 0.5f, 0f), ("options", -1f, (bool?)null, -1f, 0f) };
            Note("facetgrid columns: " + string.Join(", ", columns.Select(c => c.Item1)));
            string play = Path.Combine(outDir, "facetgrid_play");
            Directory.CreateDirectory(play);
            float isoPitch = Mathf.Clamp(IsoRim.IsoRimMod.Settings.isoPitch, 1f, 89f);
            foreach (string[] outfit in outfits)
            {
                pawn.apparel.DestroyAll();
                List<string> missing = new List<string>();
                for (int i = 1; i < outfit.Length; i++)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(outfit[i]);
                    if (def == null)
                    {
                        missing.Add(outfit[i]);
                        continue;
                    }
                    Apparel worn = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                    if (outfit[0] == "dark")
                    {
                        worn.SetColor(new Color(0.13f, 0.13f, 0.14f), false);
                    }
                    pawn.apparel.Wear(worn, false);
                }
                if (missing.Count > 0)
                {
                    Note("facetgrid " + outfit[0] + ": not loaded: " + string.Join(", ", missing));
                }
                pawn.jobs.StopAll();
                pawn.drafter.Drafted = true;
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.Rotation = Rot4.South;
                lookDistance = 2.0f;
                lookHeight = 0.6f;
                Look(pawn, 30f);
                yield return Ticks(40, "facetgrid_" + outfit[0], pawn);
                foreach (var (tag, amount, snapped, low, rim) in columns)
                {
                    SkinnedFigure.Facet = amount;
                    SkinnedFigure.FacetSnapOverride = snapped;
                    SkinnedFigure.ShadeLow = low;
                    bool creaseRun = LaunchEnv.Get("M3AT_FACETGRID") == "crease";
                    SkinnedFigure.RimLight = creaseRun ? 0f : rim;
                    SkinnedFigure.Crease = creaseRun ? Mathf.Max(0f, rim) : 0f;
                    yield return Ticks(1, "facetgrid_" + outfit[0], pawn);
                    yield return Shot(outfit[0] + "_" + tag);
                    // And as the game shows it: IsoRim's isometric camera at the player's pitch, looking north, at play zoom
                    // (3.5 cells from the picture's middle to its top).
                    Vector3 f = pawn.DrawPos;
                    yield return Photo(Path.Combine(play, outfit[0] + "_" + tag + ".png"),
                        IsoRim.ViewPose.Orbit(new Vector3(f.x, 0f, f.z + 0.4f), 0f, isoPitch, false, 3.5f));
                }
            }
            SkinnedFigure.FacetSnapOverride = null;
            SkinnedFigure.ShadeLow = -1f;   // back to the options
            SkinnedFigure.RimLight = 0f;
            SkinnedFigure.Crease = 0f;
            SkinnedFigure.Facet = -1f;   // back to the option
            oneView = oneWas;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }

        // Helmet visors' glass (SkinnedFigure.DrawVisor) at trial looks, for choosing its defaults: each helmet with glass on
        // one pawn facing south-east, close and as the game shows it (IsoRim's camera at the player's pitch and play zoom),
        // at 11:00 in clear weather. Columns: opacity where the glass faces the camera, and how much more opaque toward its
        // edges; "was" is the look before 2026-12-09; the last two the visorOpacity option at 50% and 0% of the new default.
        private static IEnumerator VisorGlassTest()
        {
            bool oneWas = oneView;
            oneView = true;
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            Rand.PushState(20261209);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            string[] helmets = { "Apparel_ArmorHelmetRecon", "Apparel_PowerArmorHelmet", "Apparel_ArmorHelmetMechCommander", "Apparel_VacsuitHelmet", "Apparel_ArmorHelmetReconPrestige" };
            Color tint = new Color(0.10f, 0.17f, 0.23f, 1f);
            // M3AT_VISORGLASS=isorim: our look against IsoRim's own glass (IsoRim.Glass: its pale tint at its opacity, no
            // edge), that with our edge, and at a lower opacity (2026-12-09, a Discord suggestion).
            bool isoRimSet = LaunchEnv.Get("M3AT_VISORGLASS") == "isorim";
            Color iso = IsoRim.Glass.Tint;
            var columns = isoRimSet
                ? new[] { ("now", -1f, -1f, -1f), ("isorim30", 0.30f, 0f, -1f), ("isorim40", IsoRim.Glass.Opacity, 0f, -1f) }
                : new[] { ("was", 0.35f, 0.55f, -1f), ("a35e30", 0.35f, 0.30f, -1f), ("a25e30", 0.25f, 0.30f, -1f),
                ("a25e15", 0.25f, 0.15f, -1f), ("a20e00", 0.20f, 0.0f, -1f), ("now", -1f, -1f, -1f), ("now50", -1f, -1f, 0.5f), ("now0", -1f, -1f, 0f) };
            Note("visorglass columns: " + string.Join(", ", columns.Select(c => c.Item1)));
            string play = Path.Combine(outDir, "visorglass_play");
            Directory.CreateDirectory(play);
            string free = Path.Combine(outDir, "visorglass_free");
            Directory.CreateDirectory(free);
            float isoPitch = Mathf.Clamp(IsoRim.IsoRimMod.Settings.isoPitch, 1f, 89f);
            ThingDef shirt = DefDatabase<ThingDef>.GetNamed("Apparel_BasicShirt"), pants = DefDatabase<ThingDef>.GetNamed("Apparel_Pants");
            foreach (string name in helmets)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note("visorglass: not loaded: " + name);
                    continue;
                }
                pawn.apparel.DestroyAll();
                foreach (ThingDef under in new[] { shirt, pants })
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(under, GenStuff.DefaultStuffFor(under)), false);
                }
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                pawn.jobs.StopAll();
                pawn.drafter.Drafted = false;
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.Rotation = Rot4.South;
                lookDistance = 1.3f;
                lookHeight = 1.0f;
                Look(pawn, 30f);
                yield return Ticks(30, "visorglass_" + name, pawn);
                foreach (var (tag, alpha, edge, option) in columns)
                {
                    Color look = tag.StartsWith("isorim") ? iso : tint;
                    SkinnedFigure.GlassTestColour = alpha >= 0f ? new Color(look.r, look.g, look.b, alpha) : (Color?)null;
                    SkinnedFigure.GlassTestEdge = edge;
                    SkinnedFigure.VisorOpacityOverride = option >= 0f ? option : 1f;
                    yield return Ticks(1, "visorglass_" + name, pawn);
                    yield return Shot(name + "_" + tag);
                    Vector3 f = pawn.DrawPos;
                    yield return Photo(Path.Combine(play, name + "_" + tag + ".png"),
                        IsoRim.ViewPose.Orbit(new Vector3(f.x, 0f, f.z + 0.4f), 0f, isoPitch, false, 3.5f));
                    if (isoRimSet)
                    {
                        // Free camera eyes (perspective): near and mid distance, from the front and three quarters round.
                        foreach (var (view, yaw, back, up, pitch) in new[] { ("near", 0f, 1.6f, 1.25f, 10f), ("near35", 35f, 1.6f, 1.25f, 10f),
                            ("mid", 0f, 4f, 2.6f, 25f), ("mid35", 35f, 4f, 2.6f, 25f) })
                        {
                            Vector3 eye = new Vector3(f.x, 0f, f.z) + Quaternion.Euler(0f, yaw, 0f) * new Vector3(0f, up, -back);
                            yield return Photo(Path.Combine(free, name + "_" + tag + "_" + view + ".png"), IsoRim.ViewPose.FromEye(eye, yaw, pitch, 50f));
                        }
                    }
                }
            }
            SkinnedFigure.GlassTestColour = null;
            SkinnedFigure.GlassTestEdge = -1f;
            SkinnedFigure.VisorOpacityOverride = -1f;
            oneView = oneWas;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }

        // Every armour with a garment of its own (the game's body armour and armour headgear, SkinnedFigure.IsArmour's rule),
        // one at a time over a shirt and trousers, in each way of lighting it: smooth, auto smooth at 30 and 45 degrees,
        // faceted, and faceted in IsoRim's flat planes; the shading depth as the options have it. For choosing armour's
        // lighting. One picture of each from the front three quarters and one 90 degrees round, at 11:00 in clear weather.
        private static IEnumerator ArmourGridTest()
        {
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            Rand.PushState(20261208);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            Look(pawn, 30f);
            for (int i = 0; i < 40 && WalkFigures.Skin == null; i++)
            {
                yield return Ticks(3, "armourgrid", pawn);   // the models load on the first figure drawn
            }
            SkinnedFigure skin = WalkFigures.Skin;
            Note("armourgrid: models " + (skin != null ? "loaded" : "NOT loaded") + "; body armour defs "
                + DefDatabase<ThingDef>.AllDefsListForReading.Count(d => d.IsApparel && d.thingCategories != null && d.thingCategories.Any(c => c.defName == "ApparelArmor")));
            ThingCategoryDef body = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("ApparelArmor");
            ThingCategoryDef head = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("ArmorHeadgear");
            List<ThingDef> armours = new List<ThingDef>();
            HashSet<int> seen = new HashSet<int>();
            // M3AT_ARMOURS (defNames, comma-separated) shoots only those, in that order (the kid helmet takes the simple
            // helmet's garment first in name order, and the adult can't wear it).
            string[] only = (LaunchEnv.Get("M3AT_ARMOURS") ?? "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
            IEnumerable<ThingDef> candidates = only.Length > 0
                ? only.Select(n => DefDatabase<ThingDef>.GetNamedSilentFail(n.Trim())).Where(d => d != null)
                : DefDatabase<ThingDef>.AllDefsListForReading.OrderBy(d => d.defName);
            foreach (ThingDef def in candidates)
            {
                if (!def.IsApparel || skin == null || !((body != null && def.IsWithinCategory(body)) || (head != null && def.IsWithinCategory(head))))
                {
                    continue;
                }
                int g = skin.GarmentOf(def);
                if (g >= 0 && seen.Add(g))
                {
                    armours.Add(def);
                }
            }
            Note("armourgrid: " + armours.Count + " armours: " + string.Join(", ", armours.Select(d => d.defName + "=" + skin.PieceName(skin.GarmentOf(d)))));
            // 2026-12-13 (the coarse helmet domes): auto smooth at 30, 45 and 60, and smooth. The 2026-12-08 run had faceted
            // and flat planes in place of the last (previews/armour_shading_2026-12-08/); a two-tone trial column was run and
            // taken out (previews/armour_toon_2026-12-13/). M3AT_ARMOURGRID=clothes: armour lit as the clothes are (the
            // clothes' faceting, with armour's and with the clothes' shading depth) beside 30 and 45, and as the options
            // have it ("options"; like clothes by default). Last field: the shading depth (-1 the options').
            SkinnedFigure.Facet = -1f;
            float clothesFacet = SkinnedFigure.Facet, clothesShade = SkinnedFigure.ShadeLowClothes;
            var columns = LaunchEnv.Get("M3AT_ARMOURGRID") == "clothes"
                ? new[] { ("auto30", 0f, false, 30f, -1f), ("auto45", 0f, false, 45f, -1f),
                    ("clothesfacet", clothesFacet, false, 180f, -1f), ("asclothes", clothesFacet, false, 180f, clothesShade),
                    ("options", -1f, false, 0f, -1f) }
                : new[] { ("auto30", 0f, false, 30f, -1f), ("auto45", 0f, false, 45f, -1f), ("auto60", 0f, false, 60f, -1f),
                    ("smooth", 0f, false, 180f, -1f) };   // 180: no edge hard (0 would hand back the option's)
            float shadeWas = SkinnedFigure.ShadeLow;
            ThingDef shirt = DefDatabase<ThingDef>.GetNamed("Apparel_BasicShirt"), pants = DefDatabase<ThingDef>.GetNamed("Apparel_Pants");
            foreach (ThingDef def in armours)
            {
                pawn.apparel.DestroyAll();
                foreach (ThingDef under in new[] { shirt, pants })
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(under, GenStuff.DefaultStuffFor(under)), false);
                }
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                pawn.jobs.StopAll();
                pawn.drafter.Drafted = true;
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.Rotation = Rot4.South;
                bool helmet = head != null && def.IsWithinCategory(head);
                lookDistance = helmet ? 1.3f : 2.0f;
                lookHeight = helmet ? 1.0f : 0.6f;
                Look(pawn, 30f);
                yield return Ticks(30, "armourgrid_" + def.defName, pawn);
                foreach (var (tag, amount, snapped, crease, shadeLow) in columns)
                {
                    SkinnedFigure.ShadeLow = shadeLow;
                    SkinnedFigure.Facet = amount;
                    SkinnedFigure.FacetSnapOverride = snapped;
                    SkinnedFigure.Crease = crease;
                    yield return Ticks(1, "armourgrid_" + def.defName, pawn);
                    yield return Shot(def.defName + "_" + tag);
                }
            }
            SkinnedFigure.Facet = -1f;
            SkinnedFigure.FacetSnapOverride = null;
            SkinnedFigure.Crease = 0f;
            SkinnedFigure.ShadeLow = shadeWas;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }

        // Material separation (a garment's tint_mask: its image's alpha as the apparel colour's share): outfits whose zips,
        // pulls, rivets, buckles and buttons keep their own colour, each dyed a strong red and then a blue so the cloth
        // shows the colour and the hardware doesn't, close from the front and side at 11:00 in clear weather.
        private static IEnumerator TintMaskTest()
        {
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            Rand.PushState(20261208);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            string[][] outfits =
            {
                new[] { "jacket", "Apparel_CollarShirt", "Apparel_Pants", "Apparel_Jacket" },
                new[] { "shirt", "Apparel_CollarShirt", "Apparel_Pants" },
                new[] { "flak", "Apparel_BasicShirt", "Apparel_FlakPants", "Apparel_FlakVest" },
                new[] { "flakjacket", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_FlakJacket" },
                new[] { "duster", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Duster" },
            };
            Color[] dyes = { new Color(0.75f, 0.12f, 0.1f), new Color(0.15f, 0.3f, 0.75f) };
            foreach (string[] outfit in outfits)
            {
                for (int k = 0; k < dyes.Length; k++)
                {
                    pawn.apparel.DestroyAll();
                    for (int i = 1; i < outfit.Length; i++)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(outfit[i]);
                        if (def == null)
                        {
                            Note("tintmask " + outfit[0] + ": not loaded: " + outfit[i]);
                            continue;
                        }
                        Apparel worn = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                        worn.SetColor(dyes[k], false);
                        pawn.apparel.Wear(worn, false);
                    }
                    pawn.jobs.StopAll();
                    pawn.drafter.Drafted = true;
                    pawn.Position = middle;
                    pawn.Notify_Teleported();
                    pawn.Rotation = Rot4.South;
                    lookDistance = 1.6f;
                    lookHeight = 0.55f;
                    Look(pawn, 20f);
                    yield return Ticks(30, "tintmask_" + outfit[0], pawn);
                    yield return Shot(outfit[0] + (k == 0 ? "_red" : "_blue"));
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: the cloth in the dye's colour; zip teeth and pulls, rivets, buckles and snaps grey; buttons a pale mix.");
        }

        // UnderWhere's underwear and Kiiro's (Kiiro_Race) light clothes on the new garments (briefs, bandeau, crop top,
        // shorts, short shorts, tank top, bra, loincloth, Models/garments): a woman and a man in each set, alone and under a shirt and trousers,
        // from the front, the side and the back. Wants UnderWhere active; Kiiro's sets are passed over without it. Each
        // apparel is checked for the garment it should get, "own <garment>" or "stand-in <garment>+<garment>"
        // (WalkFigures.AutoStandIns).
        private static IEnumerator UnderwearTest()
        {
            string[][] sets =
            {
                new[] { "UnderWhere_Panties", "own Underwear", "UnderWhere_Bra", "own Bra" },
                new[] { "UnderWhere_Boxers", "own Shorts", "UnderWhere_Tanktop", "own Tanktop" },
                new[] { "UnderWhere_Loincloth", "own Loincloth", "UnderWhere_Chestwrap", "own Chestwrap" },
                new[] { "UnderWhere_LongJohns", "own LongJohns" },
                new[] { "UnderWhere_Panties", null, "UnderWhere_Bra", null, "Apparel_BasicShirt", null, "Apparel_Pants", null },
                new[] { "UnderWhere_LongJohns", null, "Apparel_BasicShirt", null, "Apparel_Pants", null },
                new[] { "UnderWhere_Loincloth", null, "UnderWhere_Tanktop", null, "Apparel_BasicShirt", null, "Apparel_Pants", null },
                new[] { "Kiiro_Underwear_Normal", "stand-in Bra+Underwear" },
                new[] { "Kiiro_SimpleUnderwear", "stand-in Chestwrap+Underwear" },
                new[] { "Kiiro_Stocking_Black", "stand-in Bra+Underwear+Stockings" },
                new[] { "Kiiro_Pantynose_White", "stand-in Bra+Tights" },
                new[] { "Kiiro_HotPant", "stand-in ShortShorts", "Kiiro_RunningShirt", "stand-in CropTop" },
                new[] { "Kiiro_Shorts", null, "Kiiro_TShirtShort", "stand-in CropTop" },
                new[] { "Kiiro_ShortDressII", "stand-in ShortShorts", "Kiiro_TShirt", "stand-in BasicShirt" },
                new[] { "Kiiro_Underwear_Normal", null, "Kiiro_HotPant", null, "Kiiro_TShirt", null },
            };
            if (DefDatabase<ThingDef>.GetNamedSilentFail("UnderWhere_Panties") == null)
            {
                Check("UnderWhere active", false, "no UnderWhere_Panties def: activate UnderWhere (Malistaticy.UnderWhere) to run this");
                yield break;
            }
            Rand.PushState(20261119);
            Pawn woman, man;
            try
            {
                woman = NewPawn(middle, null);
                man = NewPawn(middle + IntVec3.East * 2, null);
            }
            finally
            {
                Rand.PopState();
            }
            woman.gender = Gender.Female;
            woman.story.bodyType = BodyTypeDefOf.Female;
            man.gender = Gender.Male;
            man.story.bodyType = BodyTypeDefOf.Male;
            Pawn[] pawns = { woman, man };
            lookDistance = 4f;
            lookHeight = 0.6f;
            lookPitch = 10f;
            for (int k = 0; k < sets.Length; k++)
            {
                if (DefDatabase<ThingDef>.GetNamedSilentFail(sets[k][0]) == null)
                {
                    Note("set" + k + ": no " + sets[k][0] + " (its mod isn't active), passed over");
                    continue;
                }
                foreach (Pawn pawn in pawns)
                {
                    pawn.apparel.DestroyAll();
                    for (int i = 0; i + 1 < sets[k].Length; i += 2)
                    {
                        string name = sets[k][i];
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def == null)
                        {
                            continue;
                        }
                        // (Wear, not the game's checks: UnderWhere gives the panties and bra to women only, Kiiro its
                        // clothes to its own race)
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        if (pawn == woman && sets[k][i + 1] != null)
                        {
                            string got = WalkFigures.AutoStandIns(def);
                            Check(name + ": " + sets[k][i + 1], SameGarments(got, sets[k][i + 1]), got);
                        }
                    }
                    Hold(pawn);
                }
                foreach (float yaw in new[] { 0f, 90f, 180f })
                {
                    lookAt = Centre(pawns);
                    lookYaw = yaw;
                    yield return Ticks(5, "underwear", woman);
                    yield return Shot("set" + k + "_" + Mathf.RoundToInt(yaw));
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: each set drawn alone (sets 0-3, 6-12); under the shirt and trousers (sets 4, 5) and under Kiiro's hotpants and T-shirt (set 13) none of the underwear showing through, the long johns' waffle knit, placket and ribbed cuffs at the wrists and ankles.");
        }

        // The race mods' clothes (Ratkin, Kiiro, Milira, Wolfein) on the garments made for them (skirts and dresses, glasses
        // and sunglasses, the goggles, a hairband, ribbon and maid's headdress pushed out over the hair,
        // stockings, tights, a leotard, a shoulder bag) and the matcher's rules for them (StandIns.cs's Hints, HelmetWords,
        // BagWords): rows of four women of the outfits' race (the race mods take their clothes off anyone else), each in an outfit, pictured from the front, three quarters
        // and behind. Each apparel worn is noted with what it is drawn as, and the ones the rules were made for checked.
        // An outfit whose mod isn't active is passed over. (Wear, not the game's checks: the race mods keep their clothes
        // to their own race.)
        // A pawn kind of the race whose clothes these are, by the defName's prefix (RK_ Ratkin, Kiiro, Milira and Milian,
        // Wolfein), else the colonist.
        // For the devlog: race mods' outfits drawn as their sprites and as the chibi's stand-in garments painted with them
        // (SpriteClothes.cs). One pawn of the outfit's race at a time, bareheaded: the game's own 2D portrait of it
        // (PortraitsCache, as the colonist bar draws it) facing south, east and north, written as
        // clothesdevlog_sprite_<outfit>_<facing>.png, then close 3D pictures from the front, three quarters, the side and
        // behind painted with the art, and one from the front plain (the spriteClothes option off).
        private static readonly string[][] DevlogOutfits =
        {
            new[] { "Kiiro_MaidDressII" }, new[] { "Kiiro_LaceDress" }, new[] { "Kiiro_DarkSkirt", "Kiiro_WorkerShirt" },
            new[] { "RK_FrillOnepiece" }, new[] { "RK_SummerDress" }, new[] { "RK_SistersDerss" },
            new[] { "Milira_DelicateDressA" }, new[] { "Milira_BasicDressI" }, new[] { "Wolfein_NunOutfit" },
        };

        // packclothes: the same pictures for outfits the race packs on IsoRim's side model for M3AT (the Wolfein 3D Pack's
        // M3ATgarments, the Miho 3D Pack's garments made from Miho's art), to set their garments beside ours: run once as
        // is (our stand-ins painted with the art) and once with the packs added (M3AT_ADD_MODS="aalummi.isorimwaylith.wolfeinpack
        // saiha.isorimwaylith.mihopack.loadtimeart"). Each outfit's race parts are noted, as the packs give ears and tails too.
        private static readonly string[][] PackOutfits =
        {
            new[] { "Wolfein_NunOutfit", "Wolfein_NunHeaddress" }, new[] { "Wolfein_MaidOutfit", "Wolfein_MaidHeadband" },
            new[] { "Wolfein_Shirt_Skirt", "Wolfein_Black_Stocking" }, new[] { "Wolfein_SailorSuit" },
            new[] { "Wolfein_Sweater", "Wolfein_SquareGlasses" }, new[] { "Wolfein_Wintercoat", "Wolfein_Shirt_Trousers" },
            new[] { "Wolfein_HeavyPowerArmor", "Wolfein_HeavyPowerArmorHelmet" }, new[] { "Wolfein_BunnyGirlOutfit", "Wolfein_BunnyHeadband" },
            new[] { "Wolfein_Hoodie", "Wolfein_Beret" },
            new[] { "Miho_Apparel_OnSkin_Maid", "Miho_Apparel_Special_Maid" }, new[] { "Miho_Apparel_OnSkin_OrnatedMiho" },
            new[] { "Miho_Apparel_OnSkin_Hoodie" }, new[] { "Miho_Apparel_OnSkin_Simple" },
            new[] { "Miho_Apparel_Shell_PMC", "Miho_Apparel_OnSkin_Regular", "Miho_Apparel_Hat_ShooterCap" },
            new[] { "Miho_Apparel_Middle_Powered", "Miho_Apparel_OnSkin_PMC", "Miho_Apparel_Hat_PMC" },
            new[] { "Miho_Apparel_Shell_Sorceress", "Miho_Apparel_OnSkin_OrnatedTwo", "Miho_Apparel_Hat_Sorceress" },
            new[] { "Miho_Apparel_Shell_Winter", "Miho_Apparel_OnSkin_Shirt", "Miho_Apparel_Hat_Winter" },
            new[] { "Miho_Apparel_Under_Industrial" },
        };

        private static IEnumerator ClothesDevlogTest(string[][] outfits, string tag)
        {
            bool artWas = SettingsMod.Settings.spriteClothes;
            bool oneWas = oneView;
            oneView = true;
            // Midday, so the light is the same plain daylight in every picture.
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((12 - hour + 24) % 24) * GenDate.TicksPerHour);
            lookDistance = 2.5f;
            lookHeight = 0.6f;
            lookPitch = 8f;
            Pawn shown = null;
            int done = 0;
            foreach (string[] outfit in outfits)
            {
                if (DefDatabase<ThingDef>.GetNamedSilentFail(outfit[0]) == null)
                {
                    Note(outfit[0] + ": not loaded, passed over");
                    continue;
                }
                if (shown != null)
                {
                    shown.Destroy();
                }
                PawnKindDef kind = RaceKindFor(outfit[0]);
                Rand.PushState(20261124 + done);
                try
                {
                    shown = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true,
                        fixedGender: Gender.Female, fixedBiologicalAge: 22f, fixedChronologicalAge: 22f));
                }
                finally
                {
                    Rand.PopState();
                }
                shown.equipment.DestroyAllEquipment();
                Spawn(shown, middle);
                shown.Rotation = Rot4.South;
                shown.apparel.DestroyAll();
                foreach (string name in outfit)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def != null)
                    {
                        shown.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                }
                Hold(shown);
                HoldOthersAway(shown);
                lookAt = shown.DrawPos;
                lookYaw = 0f;
                yield return Ticks(60, tag, shown);   // its face mod's layers made and drawn
                foreach (string name in outfit)
                {
                    ThingDef worn = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (worn != null)
                    {
                        Note(outfit[0] + ": " + kind.race.defName + ", " + name + " drawn as " + WalkFigures.AutoStandIns(worn));
                    }
                }
                Note(outfit[0] + ": race parts " + WalkFigures.RacePartNames(shown));
                // The game's own 2D portrait, each facing.
                foreach (Rot4 rot in new[] { Rot4.South, Rot4.East, Rot4.North })
                {
                    RenderTexture rt = PortraitsCache.Get(shown, new Vector2(512f, 512f), rot, default(Vector3), 1f, false, false);
                    for (int i = 0; i < 4; i++)
                    {
                        yield return null;
                    }
                    rt = PortraitsCache.Get(shown, new Vector2(512f, 512f), rot, default(Vector3), 1f, false, false);
                    Color32[] px = rt != null ? IsoRim.Api.ReadSpritePixels(rt, 512) : null;
                    if (px != null && px.Length == 512 * 512)
                    {
                        Texture2D tex = new Texture2D(512, 512, TextureFormat.RGBA32, false);
                        tex.SetPixels32(px);
                        tex.Apply();
                        string file = Path.Combine(outDir, tag + "_sprite_" + outfit[0] + "_" + rot.ToStringHuman().ToLowerInvariant() + ".png");
                        File.WriteAllBytes(file, tex.EncodeToPNG());
                        UnityEngine.Object.Destroy(tex);
                        report.AppendLine("- picture `" + Path.GetFileName(file) + "`");
                    }
                    else
                    {
                        Check(outfit[0] + " portrait " + rot.ToStringHuman(), false, "couldn't read the portrait");
                    }
                }
                // The 3D figure, painted with the art, then plain.
                lookAt = shown.DrawPos;
                foreach (bool art in new[] { true, false })
                {
                    SettingsMod.Settings.spriteClothes = art;
                    foreach (float yaw in art ? new[] { 0f, 40f, 90f, 180f } : new[] { 0f })
                    {
                        lookYaw = yaw;
                        yield return Ticks(art ? 20 : 5, tag, shown);
                        yield return Shot(outfit[0] + "_" + Mathf.RoundToInt(yaw) + (art ? "_art" : "_plain"));
                    }
                }
                done++;
            }
            SettingsMod.Settings.spriteClothes = artWas;
            oneView = oneWas;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Check("some outfits loaded", done > 0, done + " pictured");
        }

        // addoncost: the add-ons' share of the benchmark (AddOns.cs) and the garment budget (GarmentBudget.cs). A crowd of
        // Miho in the Miho 3D Pack's helmets and suits (its helmets came at 17,000 to 20,000 triangles) and Wolfein in the
        // Wolfein 3D Pack's outfits, in view, and the player's benchmark run on them with the add-ons measured apart.
        // Run with M3AT_ADD_MODS="aalummi.isorimwaylith.wolfeinpack saiha.isorimwaylith.mihopack.loadtimeart", once as
        // is (the packs' garments over budget optimized) and once with <config>/M3AT/full_detail_garments (kept as made).
        // Checks every patch taken off M3AT's methods for a turn is back after.
        private static readonly string[][] CostOutfits =
        {
            new[] { "Miho_Apparel_Hat_Vacsuit", "Miho_Apparel_OnSkin_Vacsuit" },
            new[] { "Miho_Apparel_Hat_PMC", "Miho_Apparel_OnSkin_PMC", "Miho_Apparel_Middle_Powered" },
            new[] { "Miho_Apparel_Hat_Militia", "Miho_Apparel_OnSkin_Militia", "Miho_Apparel_Middle_Militia" },
            new[] { "Miho_Apparel_Hat_MilitiaMedic", "Miho_Apparel_OnSkin_Militia", "Miho_Apparel_Middle_MilitiaMedic" },
            new[] { "Miho_Apparel_Hat_Worker", "Miho_Apparel_OnSkin_Regular", "Miho_Apparel_Middle_PoweredWorker" },
            new[] { "Miho_Apparel_Hat_MilitiaShoot", "Miho_Apparel_OnSkin_Pariah", "Miho_Apparel_Shell_PMC" },
            new[] { "Wolfein_HeavyPowerArmor", "Wolfein_HeavyPowerArmorHelmet" }, new[] { "Wolfein_NunOutfit", "Wolfein_NunHeaddress" },
            new[] { "Wolfein_MaidOutfit", "Wolfein_MaidHeadband" }, new[] { "Wolfein_Wintercoat", "Wolfein_Shirt_Trousers" },
            new[] { "Wolfein_RebelHeavyPowerArmor", "Wolfein_RebelHeavyPowerArmorHelmet" }, new[] { "Wolfein_SailorSuit", "Wolfein_Beret" },
        };

        // addoncost_moving: the same with the game at normal speed, the crowd walking about the patch, and drafted and
        // undrafted every MoveToggle seconds with the helmets on the back while undrafted (helmetStow), so what each wears
        // changes and the work that follows (the hiding between garments, a shape set again) is in the measured frames,
        // the 1% low most of all, as a still crowd never does it.
        private const float MoveToggle = 4f;

        private static IEnumerator AddOnCostTest(bool moving)
        {
            const int PerOutfit = 2;
            List<Pawn> crowd = new List<Pawn>();
            int k = 0;
            foreach (string[] outfit in CostOutfits)
            {
                if (DefDatabase<ThingDef>.GetNamedSilentFail(outfit[0]) == null)
                {
                    Note(outfit[0] + ": not loaded, passed over");
                    continue;
                }
                for (int n = 0; n < PerOutfit; n++, k++)
                {
                    PawnKindDef kind = RaceKindFor(outfit[0]);
                    Pawn pawn;
                    Rand.PushState(20261125 + k);
                    try
                    {
                        pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true,
                            fixedBiologicalAge: 22f, fixedChronologicalAge: 22f));
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    pawn.equipment.DestroyAllEquipment();
                    Spawn(pawn, middle + new IntVec3(k % 6 - 3, 0, k / 6 - 2));
                    pawn.Rotation = Rot4.South;
                    pawn.apparel.DestroyAll();
                    foreach (string name in outfit)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        }
                    }
                    Hold(pawn);
                    crowd.Add(pawn);
                }
            }
            if (crowd.Count == 0)
            {
                Check("a pack's outfits loaded", false, "neither the Miho nor the Wolfein outfits are loaded");
                yield break;
            }
            HoldOthersAway(crowd.ToArray());
            lookAt = Centre(crowd.ToArray());
            lookDistance = 9f;
            lookHeight = 0.6f;
            lookPitch = 25f;
            lookYaw = 0f;
            yield return Ticks(60, "addoncost", crowd[0]);
            yield return Shot("crowd");
            foreach (AddOns.AddOn a in AddOns.Find())
            {
                Note("add-on " + a.name + " (" + a.packageId + "): " + a.garments + " garments, " + a.patches + " patches on M3AT's code, " + a.posers + " posers");
            }
            Note("garments optimized: " + SkinnedFigure.Optimized.Count + "; over budget kept: " + SkinnedFigure.OverBudget.Count);
            foreach (string g in SkinnedFigure.Optimized)
            {
                Note("optimized: " + g);
            }
            foreach (string g in SkinnedFigure.OverBudget)
            {
                Note("kept: " + g);
            }
            int patchesBefore = PatchesOnOurs();
            HelmetStow stowWas = SettingsMod.Settings.helmetStow;
            if (moving)
            {
                SettingsMod.Settings.helmetStow = HelmetStow.OnBack;
                Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
            }
            CloseMessageBoxes();
            int ticksAtStart = Find.TickManager.TicksGame;
            BenchmarkWindow w = BenchmarkWindow.StartForTest(1);
            float until = Time.realtimeSinceStartup + 400f, nextToggle = 0f;
            bool drafted = false;
            int toggles = 0;
            while (!w.TestDone && Time.realtimeSinceStartup < until)
            {
                if (moving)
                {
                    Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
                    if (Time.realtimeSinceStartup >= nextToggle)
                    {
                        nextToggle = Time.realtimeSinceStartup + MoveToggle;
                        drafted = !drafted;
                        toggles++;
                        foreach (Pawn p in crowd)
                        {
                            if (p.drafter != null)
                            {
                                p.drafter.Drafted = drafted;
                            }
                            IntVec3 to = CellFinder.RandomClosewalkCellNear(middle, map, 4);
                            Job go = JobMaker.MakeJob(JobDefOf.Goto, to);
                            go.locomotionUrgency = Rand.Bool ? LocomotionUrgency.Walk : LocomotionUrgency.Jog;
                            p.jobs.StartJob(go, JobCondition.InterruptForced);
                        }
                    }
                }
                yield return null;
            }
            if (moving)
            {
                Pause();
                SettingsMod.Settings.helmetStow = stowWas;
                foreach (Pawn p in crowd)
                {
                    if (p.drafter != null)
                    {
                        p.drafter.Drafted = false;
                    }
                }
                Note("moving: drafted and undrafted " + toggles + " times, every " + MoveToggle + " s, helmets on the back while undrafted");
                int ran = Find.TickManager.TicksGame - ticksAtStart;
                Check("moving: the game ran during the benchmark", ran > 600, ran + " ticks");
            }
            Check("benchmark finished", w.TestDone, w.TestDone ? "" : "still running after 400 s");
            if (w.TestSummary != null)
            {
                foreach (string line in w.TestSummary)
                {
                    Note("summary: " + line);
                }
            }
            report.AppendLine();
            report.AppendLine(w.TestReport ?? "(no report)");
            w.Close();
            int patchesAfter = PatchesOnOurs();
            Check("patches on M3AT's methods put back", patchesAfter == patchesBefore, patchesBefore + " before, " + patchesAfter + " after");
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
        }

        // contentsources: choosing a content pack's or M3AT's content part by part (ContentSources.cs), with the Miho and
        // Wolfein 3D packs (M3AT_ADD_MODS="aalummi.isorimwaylith.wolfeinpack saiha.isorimwaylith.mihopack.loadtimeart").
        // A Miho in the maid outfit and a Wolfein in the nun's and one in heavy power armour. Checks the defaults (Wolfein's
        // face M3AT's, as Facial Animation has Wolfein faces; Miho's the pack's; the nun's outfit the pack's garment, the
        // power armour M3AT's), then for each part of each pack sets M3AT's and the pack's, checking that pack's patches on
        // that part's methods go and come back, with pictures of the two races; then a per-item choice each way; and that
        // every patch is back as it was at the end.
        // The Miho in the maid outfit and two Wolfein (nun, heavy power armour) that contentsources and contentui show,
        // side by side about the patch's middle, those not loaded passed over.
        private static List<Pawn> PackPeople()
        {
            string[][] people =
            {
                new[] { "Miho_Apparel_OnSkin_Maid", "Miho_Apparel_Special_Maid" },
                new[] { "Wolfein_NunOutfit", "Wolfein_NunHeaddress" },
                new[] { "Wolfein_HeavyPowerArmor", "Wolfein_HeavyPowerArmorHelmet" },
            };
            List<Pawn> shown = new List<Pawn>();
            int k = 0;
            foreach (string[] outfit in people)
            {
                if (DefDatabase<ThingDef>.GetNamedSilentFail(outfit[0]) == null)
                {
                    Note(outfit[0] + ": not loaded, passed over");
                    continue;
                }
                Pawn pawn;
                Rand.PushState(20261126 + k);
                try
                {
                    pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(RaceKindFor(outfit[0]), Faction.OfPlayer, forceGenerateNewPawn: true,
                        fixedGender: Gender.Female, fixedBiologicalAge: 22f, fixedChronologicalAge: 22f));
                }
                finally
                {
                    Rand.PopState();
                }
                pawn.equipment.DestroyAllEquipment();
                Spawn(pawn, middle + new IntVec3(k * 2 - 2, 0, 0));
                pawn.Rotation = Rot4.South;
                pawn.apparel.DestroyAll();
                foreach (string name in outfit)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def != null)
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                }
                Hold(pawn);
                shown.Add(pawn);
                k++;
            }
            return shown;
        }

        // racesui: the content switcher's races and mods (RaceSupport.cs) open on the bottom bar for a --screen
        // recording, each row's notes written to the report.
        private static IEnumerator RacesUiTest()
        {
            RaceSupport.Rows();   // asked for before the figure loads, as the bottom-bar button does
            Check("figure loads", WalkFigures.AutoReady(), "");
            MainButtonDef button = DefDatabase<MainButtonDef>.AllDefs.FirstOrDefault(d => d.tabWindowClass == typeof(ContentTabWindow));
            if (button == null)
            {
                Check("content button def", false, "no MainButtonDef for ContentTabWindow");
                yield break;
            }
            Find.MainTabsRoot.SetCurrentTab(button, false);
            yield return WaitReal(5f);
            // Read with the window open, after the figure has loaded: the clothing notes need its garments.
            List<RaceSupport.Row> rows = RaceSupport.Rows();
            Check("races and mods listed", rows.Count > 0, rows.Count + " rows, figure " + (WalkFigures.SkinForAddOns != null ? "loaded" : "not loaded"));
            foreach (RaceSupport.Row r in rows)
            {
                Note("race " + (r.race != null ? r.race.defName : "(mod)") + " (" + r.mod + "): " + string.Join(" | ", r.Cells.Select(n => n.text)) + " | " + r.status.text
                    + (r.packs.Count > 0 ? " | pack: " + string.Join(", ", r.packs) : ""));
            }
            Find.MainTabsRoot.EscapeCurrentTab(false);
        }

        // itemsui: the items window (ItemsWindow.cs) over the bottom-bar switcher, for a content pack's
        // clothing and gene parts and the Other mods table's rows (the first race and mod rows with gene parts, the first
        // with clothing), each pictured from the game window (SnapWindow, taken by autotest.sh, so the interface shows; the
        // game must be on screen). Checks each row's Items counts match what the window lists. Changes no choice.
        // contenttabs (2026-12-13): the bottom-bar M3AT window has the mod options' tabs (SettingsMod.DrawTabs). Opens it,
        // checks it starts on Options and opens again on the tab last shown, pictures each tab, closes it, then pictures the mod options for comparison.
        private static IEnumerator ContentTabsTest()
        {
            Check("figure loads", WalkFigures.AutoReady(), "");
            MainButtonDef button = DefDatabase<MainButtonDef>.AllDefs.FirstOrDefault(d => d.tabWindowClass == typeof(ContentTabWindow));
            if (button == null)
            {
                Check("content button def", false, "no MainButtonDef for ContentTabWindow");
                yield break;
            }
            Find.MainTabsRoot.SetCurrentTab(button, false);
            yield return WaitReal(2f);
            ContentTabWindow window = Find.WindowStack.WindowOfType<ContentTabWindow>();
            Check("window opens", window != null, "");
            if (window == null)
            {
                yield break;
            }
            Check("opens on Options", window.Tab == 0, "tab " + window.Tab);
            Note("options tab width " + window.windowRect.width.ToString("0") + " px");
            yield return SnapWindow("contenttabs_options");
            window.Tab = 1;
            yield return WaitReal(1.5f);
            yield return SnapWindow("contenttabs_content");
            if (ClothingPackChoices.Active)
            {
                window.Tab = 2;
                yield return WaitReal(1.5f);
                yield return SnapWindow("contenttabs_apparel");
            }
            window.Tab = 1;
            yield return WaitReal(1f);
            Note("content tab width " + window.windowRect.width.ToString("0") + " px");
            Find.MainTabsRoot.EscapeCurrentTab(false);
            yield return WaitReal(1f);
            Check("window closes", Find.WindowStack.WindowOfType<ContentTabWindow>() == null, "");
            // Opened again, it remembers the tab last shown.
            Find.MainTabsRoot.SetCurrentTab(button, false);
            yield return WaitReal(1f);
            ContentTabWindow again = Find.WindowStack.WindowOfType<ContentTabWindow>();
            Check("opens again on the tab last shown", again != null && again.Tab == 1, "tab " + (again != null ? again.Tab.ToString() : "none"));
            Find.MainTabsRoot.EscapeCurrentTab(false);
            yield return WaitReal(1f);
            SettingsMod.OpenOptions(0);
            yield return WaitReal(2f);
            yield return SnapWindow("contenttabs_modoptions");
            Find.WindowStack.TryRemove(typeof(RimWorld.Dialog_ModSettings), false);
        }

        private static IEnumerator ItemsUiTest()
        {
            Check("figure loads", WalkFigures.AutoReady(), "");
            MainButtonDef button = DefDatabase<MainButtonDef>.AllDefs.FirstOrDefault(d => d.tabWindowClass == typeof(ContentTabWindow));
            if (button != null)
            {
                Find.MainTabsRoot.SetCurrentTab(button, false);
            }
            yield return WaitReal(3f);
            yield return SnapWindow("itemsui_switcher");
            SkinnedFigure figure = WalkFigures.SkinForAddOns;
            List<KeyValuePair<string, ItemsScope>> scopes = new List<KeyValuePair<string, ItemsScope>>();
            foreach (AddOns.AddOn a in ContentSources.Packs().Take(2))
            {
                scopes.Add(new KeyValuePair<string, ItemsScope>("pack_" + a.packageId + "_clothes", new ItemsScope { pack = a, clothing = true }));
                // Armour and helmets have their own list (2026-12-06), and gene parts the pack's own items with radios.
                if (ItemsWindow.ClothesIn(figure, new ItemsScope { pack = a, clothing = true, armour = true }).Count > 0)
                {
                    scopes.Add(new KeyValuePair<string, ItemsScope>("pack_" + a.packageId + "_armour", new ItemsScope { pack = a, clothing = true, armour = true }));
                }
                List<ItemsWindow.PackPart> own = ItemsWindow.PackPartsOf(figure, a);
                Note("pack " + a.name + " own gene parts: " + string.Join(", ", own.Select(p => p.label + " (" + p.item + ", " + (ContentSources.UsesPackItem(a.packageId, p.item) ? "pack" : "M3AT") + ")")));
                if (own.Count > 0 || ItemsWindow.PartsIn(new ItemsScope { pack = a }).Count > 0)
                {
                    scopes.Add(new KeyValuePair<string, ItemsScope>("pack_" + a.packageId + "_parts", new ItemsScope { pack = a }));
                }
            }
            List<RaceSupport.Row> rows = RaceSupport.Rows();
            foreach (RaceSupport.Row r in rows)
            {
                List<WalkFigures.BuiltPart> parts = ItemsWindow.PartsIn(r.Scope(false, null));
                List<ThingDef> clothes = ItemsWindow.ClothesIn(figure, r.Scope(true, null));
                Note("row " + r.label + ": " + r.partItems + " parts, " + r.clothItems + " clothes");
                Check("itemsui_counts_" + r.label, parts.Count == r.partItems && clothes.Count == r.clothItems,
                    "row says " + r.partItems + "/" + r.clothItems + ", window lists " + parts.Count + "/" + clothes.Count);
                // The Gene parts cell's lines, a status each with how many (RaceSupport.PartLines): they add up to the
                // window's list, and a race's own models.
                List<RaceSupport.Note> lines = r.parts.lines ?? new List<RaceSupport.Note> { r.parts };
                int counted = lines.Sum(l => CountIn(l.text));
                int own = r.race != null ? WalkFigures.OwnRaceModelParts(r.race) : 0;
                Note("row " + r.label + " cells: parts " + string.Join(" / ", lines.Select(l => l.text)) + "; clothes "
                    + string.Join(" / ", (r.clothes.lines ?? new List<RaceSupport.Note> { r.clothes }).Select(l => l.text)));
                if (lines.Any(l => CountIn(l.text) > 0))
                {
                    Check("itemsui_lines_" + r.label, counted == parts.Count + own, "lines count " + counted + ", the window " + parts.Count + " and own models " + own);
                }
                // The clothes cell: a tuned mod's lines all say (tuned), never beside an untuned Automatched or
                // Autogenerated (WIP) line (Maru, 2026-12-10).
                List<RaceSupport.Note> clothLines = r.clothes.lines ?? new List<RaceSupport.Note> { r.clothes };
                string tunedMatch = "M3AT_NoteTunedClothes".Translate(), tunedBuilt = "M3AT_NoteBuiltTunedClothes".Translate();
                string plainMatch = "M3AT_NoteMatchedClothes".Translate(), plainBuilt = "M3AT_NoteBuiltEars".Translate();
                bool anyTuned = clothLines.Any(l => l.text != null && (l.text.StartsWith(tunedMatch) || l.text.StartsWith(tunedBuilt)));
                bool anyPlain = clothLines.Any(l => l.text != null && ((l.text.StartsWith(plainMatch) && !l.text.StartsWith(tunedMatch)) || l.text.StartsWith(plainBuilt)));
                Check("itemsui_clothes_" + r.label, !(anyTuned && anyPlain), string.Join(" / ", clothLines.Select(l => l.text)));
            }
            RaceSupport.Row raceParts = rows.FirstOrDefault(r => r.race != null && r.partItems > 0);
            RaceSupport.Row modParts = rows.FirstOrDefault(r => r.race == null && r.partItems > 0);
            RaceSupport.Row modClothes = rows.FirstOrDefault(r => r.race == null && r.clothItems > 0) ?? rows.FirstOrDefault(r => r.clothItems > 0);
            foreach (RaceSupport.Row r in new[] { raceParts, modParts })
            {
                if (r != null)
                {
                    scopes.Add(new KeyValuePair<string, ItemsScope>("row_" + r.label + "_parts", r.Scope(false, null)));
                }
            }
            if (modClothes != null)
            {
                scopes.Add(new KeyValuePair<string, ItemsScope>("row_" + modClothes.label + "_clothes", modClothes.Scope(true, null)));
            }
            foreach (KeyValuePair<string, ItemsScope> kv in scopes)
            {
                string name = new string(kv.Key.Select(c => char.IsLetterOrDigit(c) || c == '_' ? c : '-').ToArray());
                ItemsWindow.Open(kv.Value);
                yield return WaitReal(2f);
                yield return SnapWindow("itemsui_" + name);
                Find.WindowStack.TryRemove(typeof(ItemsWindow), false);
            }
            Find.MainTabsRoot.EscapeCurrentTab(false);
        }

        // The count in a note's "Label (n)", 0 for none.
        private static int CountIn(string text)
        {
            int open = text.LastIndexOf('('), close = text.LastIndexOf(')');
            return open >= 0 && close > open && int.TryParse(text.Substring(open + 1, close - open - 1), out int n) ? n : 0;
        }

        // A picture of the game window as it is on screen, interface and all, into the run's folder. ffmpeg can't run inside
        // Steam's container, so the game leaves a request (<config>/M3AT/snap/<name>.req naming the picture's path) and
        // autotest.sh, polling each second outside it, takes it (ffmpeg x11grab of the window) and deletes the request.
        // Waits for that, up to 10 s.
        private static IEnumerator SnapWindow(string name)
        {
            string file = Path.Combine(outDir, name + ".png");
            string dir = Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "snap");
            string req = Path.Combine(dir, name + ".req");
            try
            {
                Directory.CreateDirectory(dir);
                File.WriteAllText(req, file);
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                Log.Warning(Tag + "could not ask for a picture: " + e.Message);
                yield break;
            }
            for (int wait = 0; wait < 40 && File.Exists(req); wait++)
            {
                yield return WaitReal(0.25f);
            }
            Note("picture " + name + (File.Exists(file) ? "" : " (not taken: is autotest.sh running it?)"));
        }

        // partsoff: parts built from pictures turned off one by one (BuiltPartsOff.cs). A human with a mod's built gene (AFU
        // Cosmetic Gene Expanded's that M3AT has no model for) and a pawn of each other humanlike race whose add-ons are
        // built; every part listed for M3AT look, each pawn pictured with its parts on, then off (checking none is gathered),
        // then on again. Then M3AT look on the first pawn and the bottom-bar window with the section open, for a --screen
        // recording. Leaves the player's list as it was.
        private static IEnumerator PartsOffTest()
        {
            List<string> offWas = SettingsMod.Settings.builtPartsOff.ToList();
            foreach (WalkFigures.BuiltPart part in WalkFigures.AllBuiltParts())
            {
                Note("listed: " + part.mod + " | " + part.label + " | " + part.key);
            }
            List<Pawn> pawns = new List<Pawn>();
            GeneDef gene = DefDatabase<GeneDef>.AllDefsListForReading.FirstOrDefault(WalkFigures.BuiltGene);
            if (gene != null)
            {
                Pawn human = NewPawn(middle, null);
                human.genes.AddGene(gene, true);
                pawns.Add(human);
                Note("gene " + gene.defName);
            }
            // A human with mod genes drawn as M3AT's models (AFU's rabbit ears and tail, spiked horns).
            List<GeneDef> mappedGenes = new[] { "AFU_HA_LongHairRabbitEar", "AFU_BA_RabbitTail", "AFU_HA_SpikedHorn" }
                .Select(n => DefDatabase<GeneDef>.GetNamedSilentFail(n)).Where(d => d != null).ToList();
            if (mappedGenes.Count > 0)
            {
                Pawn mappedPawn = NewPawn(middle + new IntVec3(3 * pawns.Count, 0, 0), null);
                foreach (GeneDef d in mappedGenes)
                {
                    mappedPawn.genes.AddGene(d, true);
                }
                pawns.Add(mappedPawn);
                Note("mapped genes " + string.Join(", ", mappedGenes.Select(d => d.defName)));
            }
            foreach (ThingDef race in DefDatabase<ThingDef>.AllDefsListForReading.Where(d => d.race != null && d.race.Humanlike && d.defName != "Human"
                && d.defName != "CreepJoiner" && WalkFigures.AllBuiltParts().Any(b => b.key.StartsWith(d.defName + "/", StringComparison.Ordinal))).Take(3))
            {
                PawnKindDef kind = RaceKindOf(race);
                if (kind != null)
                {
                    Pawn p = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true));
                    GenSpawn.Spawn(p, middle + new IntVec3(3 * pawns.Count, 0, 0), Find.CurrentMap);
                    pawns.Add(p);
                    Note("race " + race.defName + ", kind " + kind.defName);
                }
            }
            if (pawns.Count == 0)
            {
                Check("partsoff", false, "no built gene or race add-on loaded");
                yield break;
            }
            foreach (Pawn p in pawns)
            {
                foreach (Apparel worn in p.apparel.WornApparel.ToList())
                {
                    if (worn.def.apparel.layers.Any(l => l == ApparelLayerDefOf.Overhead || l == ApparelLayerDefOf.EyeCover))
                    {
                        p.apparel.Remove(worn);
                        worn.Destroy();
                    }
                }
                p.Drawer.renderer.SetAllGraphicsDirty();
                p.Rotation = Rot4.South;
                Hold(p);
            }
            lookDistance = 2.2f;
            lookHeight = 0.8f;
            lookPitch = 12f;
            Look(pawns[0], 30f);
            yield return Ticks(5, "partsoff", pawns[0]);
            for (int wait = 0; wait < 60 && WalkFigures.HairBuilding > 0; wait++)
            {
                yield return WaitReal(1f);
            }
            for (int i = 0; i < pawns.Count; i++)
            {
                Pawn pawn = pawns[i];
                Look(pawn, 30f);
                yield return Ticks(3, "partsoff", pawn);
                List<WalkFigures.BuiltPart> parts = WalkFigures.BuiltPartsOf(pawn);
                string before = WalkFigures.RacePartNames(pawn);
                Note(pawn.def.defName + " parts for M3AT look: " + string.Join(", ", parts.Select(b => b.label + " (" + b.key + ")")));
                Note(pawn.def.defName + " gathered on: " + (before.Length > 0 ? before : "none") + "; mapped: " + WalkFigures.MappedPartsNote(pawn));
                bool mappedOn = WalkFigures.MappedPartsNote(pawn) != "none";
                yield return Shot(i + "_on");
                if (parts.Count == 0)
                {
                    Check("partsoff_listed_" + i, false, pawn.def.defName + ": nothing built to list");
                    continue;
                }
                Check("partsoff_listed_" + i, true, pawn.def.defName + ": " + parts.Count);
                foreach (WalkFigures.BuiltPart b in parts)
                {
                    WalkFigures.SetBuiltPartOff(b.key, true);
                }
                yield return Ticks(3, "partsoff", pawn);
                string off = WalkFigures.RacePartNames(pawn);
                int stillThere = off.Length == 0 ? 0 : off.Split(new[] { ", " }, StringSplitOptions.None).Count(n => !n.Contains("a glow card"));
                string mappedOff = WalkFigures.MappedPartsNote(pawn);
                Check("partsoff_off_" + i, stillThere == 0 && WalkFigures.BuiltPartsOf(pawn).Count == parts.Count && (!mappedOn || !parts.Any(b => b.model) || mappedOff == "none"),
                    pawn.def.defName + " gathered off: " + (off.Length > 0 ? off : "none") + "; mapped: " + mappedOff);
                yield return Shot(i + "_off");
                foreach (WalkFigures.BuiltPart b in parts)
                {
                    WalkFigures.SetBuiltPartOff(b.key, false);
                }
                yield return Ticks(3, "partsoff", pawn);
                string again = WalkFigures.RacePartNames(pawn);
                Check("partsoff_on_" + i, again.Length > 0 || (mappedOn && WalkFigures.MappedPartsNote(pawn) != "none"),
                    pawn.def.defName + " gathered on again: " + (again.Length > 0 ? again : "none") + "; mapped: " + WalkFigures.MappedPartsNote(pawn));
            }
            // The two menus, for a --screen recording: M3AT look with the first part off, then the bottom-bar window.
            List<WalkFigures.BuiltPart> first = WalkFigures.BuiltPartsOf(pawns[0]);
            if (first.Count > 0)
            {
                WalkFigures.SetBuiltPartOff(first[0].key, true);
            }
            Find.WindowStack.Add(new ClothingToolWindow { pawn = pawns[0] });
            yield return WaitReal(4f);
            Find.WindowStack.TryRemove(typeof(ClothingToolWindow), false);
            MainButtonDef button = DefDatabase<MainButtonDef>.AllDefs.FirstOrDefault(d => d.tabWindowClass == typeof(ContentTabWindow));
            if (button != null)
            {
                Find.MainTabsRoot.SetCurrentTab(button, false);
                yield return WaitReal(4f);
                Find.MainTabsRoot.EscapeCurrentTab(false);
            }
            // The items window (ItemsWindow.cs) for the first pawn's race, as the Other mods table's Gene parts button opens
            // it, checking it lists the part turned off.
            ItemsScope scope = new ItemsScope { race = pawns[0].def };
            List<WalkFigures.BuiltPart> listed = ItemsWindow.PartsIn(scope);
            Check("partsoff_window", first.Count == 0 || listed.Any(p => p.key == first[0].key) || first[0].race == null,
                pawns[0].def.defName + " lists " + listed.Count + " parts: " + string.Join(", ", listed.Select(p => p.key)));
            ItemsWindow.Open(scope);
            yield return WaitReal(3f);
            Find.WindowStack.TryRemove(typeof(ItemsWindow), false);
            // AFU's genes have models made for them, so every one of its parts M3AT draws as a model is listed as Custom
            // models, not Mapped (WalkFigures.HasCustomModels), in M3AT look's list and the mod's own.
            foreach (Pawn p in pawns)
            {
                List<WalkFigures.BuiltPart> afu = WalkFigures.BuiltPartsOf(p).Where(b => b.model && b.key.StartsWith("gene:AFU_", StringComparison.Ordinal)).ToList();
                if (afu.Count > 0)
                {
                    List<WalkFigures.BuiltPart> inMod = afu[0].modPack != null ? ItemsWindow.PartsIn(new ItemsScope { mod = afu[0].modPack }) : new List<WalkFigures.BuiltPart>();
                    Check("partsoff_custom", afu.All(b => b.custom) && inMod.Where(b => b.model).All(b => b.custom),
                        string.Join(", ", afu.Select(b => b.key + (b.custom ? " custom" : " mapped"))) + "; the mod's list: "
                        + string.Join(", ", inMod.Select(b => b.key + (b.custom ? " custom" : b.model ? " mapped" : " built"))));
                    ItemsWindow.Open(new ItemsScope { mod = afu[0].modPack, pawn = p });
                    yield return WaitReal(3f);
                    Find.WindowStack.TryRemove(typeof(ItemsWindow), false);
                }
            }
            SettingsMod.Settings.builtPartsOff.Clear();
            SettingsMod.Settings.builtPartsOff.AddRange(offWas);
        }

        // contentnotice: the content manager's notice (ContentSources.QueueNotice), for a --screen recording, as the videos
        // are IsoRim photos without the interface: the shown flag cleared and the notice queued again, checking the box
        // comes up after the delay, and that its button opens the content manager. Left marked shown.
        private static IEnumerator ContentNoticeTest()
        {
            List<Pawn> shown = PackPeople();
            List<AddOns.AddOn> packs = ContentSources.Packs();
            if (packs.Count == 0)
            {
                Check("content packs active", false, "no content pack found");
                yield break;
            }
            if (shown.Count > 0)
            {
                HoldOthersAway(shown.ToArray());
                lookAt = Centre(shown.ToArray());
                lookDistance = 7f;
                lookHeight = 0.6f;
                lookPitch = 10f;
            }
            Settings settings = SettingsMod.Settings;
            settings.contentNoticeShown = false;
            yield return Ticks(5, "contentnotice", shown.FirstOrDefault());   // (the recording starts at the first Ticks)
            ContentSources.QueueNotice();
            yield return WaitReal(1f);
            Check("notice held for its delay", !Find.WindowStack.Windows.Any(w => w is Dialog_MessageBox), "");
            yield return WaitReal(5f);
            Dialog_MessageBox box = Find.WindowStack.WindowOfType<Dialog_MessageBox>();
            string text = box != null ? box.text.RawText : "";
            Check("notice shown", box != null && box.title == "M3AT_NoticeTitle".Translate(), box?.title ?? "none");
            Check("notice says how to open it", text.Contains("M3AT_NoticeText".Translate().RawText.Split('\n').Last()), text);
            Check("marked shown", settings.contentNoticeShown, "");
            Note("notice text: " + text.Replace("\n", " / "));
            yield return WaitReal(4f);
            if (box != null)
            {
                box.buttonAAction?.Invoke();
                box.Close(false);
                yield return Ticks(5, "contentnotice", shown.FirstOrDefault());
                Check("its button opens the content manager", Find.WindowStack.IsOpen<ContentTabWindow>(), "");
                yield return WaitReal(3f);
                Find.MainTabsRoot.EscapeCurrentTab(false);
            }
            settings.contentNoticeShown = true;   // as the player would have it once seen
            settings.Write();
        }

        // contentui: the content switcher as players see it (ContentWindow.cs), for a --screen recording: the bottom-bar
        // window open over the pack people (PackPeople, with the same M3AT_ADD_MODS as contentsources), held a few seconds
        // in each state: the defaults, each pack compared to M3AT's (ContentView.Swap) and back, whole packs by column
        // (ContentSources.SetMany), and one part changed. Checks the swap shows M3AT's for every part that shows at once,
        // and that a second swap brings back the mix as it was. The player's choices are put back at the end.
        private static IEnumerator ContentUiTest()
        {
            List<Pawn> shown = PackPeople();
            List<AddOns.AddOn> packs = ContentSources.Packs().Where(a => a.garments > 0 || a.races.Count > 0).ToList();
            if (shown.Count == 0 || packs.Count == 0)
            {
                Check("content packs active", false, "no Miho or Wolfein pack content found");
                yield break;
            }
            HoldOthersAway(shown.ToArray());
            lookAt = Centre(shown.ToArray());
            lookDistance = 7f;
            lookHeight = 0.6f;
            lookPitch = 10f;
            Settings settings = SettingsMod.Settings;
            Dictionary<string, string> choicesWas = new Dictionary<string, string>(settings.contentChoices);
            settings.contentChoices.Clear();
            ContentSources.Apply();
            MainButtonDef button = DefDatabase<MainButtonDef>.AllDefs.FirstOrDefault(d => d.tabWindowClass == typeof(ContentTabWindow));
            if (button == null)
            {
                Check("content button def", false, "no MainButtonDef for ContentTabWindow");
                yield break;
            }
            Find.MainTabsRoot.SetCurrentTab(button, false);
            yield return Ticks(10, "contentui", shown[0]);
            yield return WaitReal(3f);
            // The About poly counts message keeps M3AT's own reference counts whatever body is in use, with a line under
            // them when a pack (Miho's) changed the body.
            Costs.ShowAbout();
            Dialog_MessageBox about = Find.WindowStack.WindowOfType<Dialog_MessageBox>();
            string aboutText = about != null ? about.text.RawText : "";
            SkinnedFigure aboutSkin = WalkFigures.SkinForAddOns;
            Check("about: M3AT's body count", aboutText.Contains("Pawn body: " + (aboutSkin != null ? aboutSkin.BodyFileTriangles : 1200).ToString("N0")), aboutText);
            Check("about: body change noted", aboutSkin == null || !aboutSkin.BodyChanged
                || aboutText.Contains(SkinnedFigure.BodyChangerName()) && aboutText.Contains(aboutSkin.TrianglesOf(0).ToString("N0")), aboutText);
            Note("about text: " + aboutText.Replace("\n", " / "));
            yield return WaitReal(2f);
            if (about != null)
            {
                about.Close(false);
            }
            foreach (AddOns.AddOn a in packs)
            {
                List<ContentPart> parts = ContentSources.Shown.Where(p => a.parts.Contains(p)).ToList();
                // A mix first, so the swap has something to bring back: the first part the other way from its default.
                ContentSources.Set(a.packageId, parts[0], !ContentSources.Default(a.packageId, parts[0]));
                Dictionary<ContentPart, bool> mix = parts.ToDictionary(p => p, p => ContentSources.UsesPack(a.packageId, p));
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(2f);
                ContentView.Swap(a);
                List<ContentPart> live = parts.Where(p => p != ContentPart.BodyShape || !AddOns.ChangesBodyMesh(a.packageId)).ToList();
                bool allOurs = live.All(p => !ContentSources.UsesPack(a.packageId, p));
                Check(a.name + ": compare shows M3AT's", allOurs, string.Join(", ", live.Where(p => ContentSources.UsesPack(a.packageId, p))) );
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(3f);
                ContentView.Swap(a);
                List<ContentPart> differ = live.Where(p => ContentSources.UsesPack(a.packageId, p) != mix[p]).ToList();
                Check(a.name + ": compare again brings the mix back", differ.Count == 0, string.Join(", ", differ));
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(3f);
                ContentSources.SetMany(a.packageId, parts.Select(p => new KeyValuePair<ContentPart, bool?>(p, false)));
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(2f);
                ContentSources.SetMany(a.packageId, parts.Select(p => new KeyValuePair<ContentPart, bool?>(p, true)));
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(2f);
            }
            // The pack's clothing list (ItemsWindow): one item a custom pick, then every item M3AT's and the pack's
            // by the heads (ClothingToolWindow.SetAllItems), checking the pick is a custom one and goes with the heads.
            Dictionary<string, string> clothesWas = new Dictionary<string, string>(settings.clothingChoices);
            SkinnedFigure figure = WalkFigures.SkinForAddOns;
            foreach (AddOns.AddOn a in packs.Where(p => p.garments > 0))
            {
                List<ThingDef> defs = figure.PackApparel(a.packageId);
                if (defs.Count == 0)
                {
                    continue;
                }
                ItemsWindow.OpenPackClothes(a);
                int other = figure.ChoosableGarments().FirstOrDefault(g => g != figure.PackGarmentOf(defs[0]));
                ClothingToolWindow.Set(defs[0], figure.PieceName(other));
                Check(a.name + ": a custom pick drawn", figure.GarmentOf(defs[0]) != figure.PackGarmentOf(defs[0]), defs[0].defName + " as " + figure.PieceName(other));
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(3f);
                ClothingToolWindow.SetAllItems(figure, defs, false);
                Check(a.name + ": all M3AT's by the head", defs.All(d => figure.GarmentOf(d) != figure.PackGarmentOf(d)), "");
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(2f);
                ClothingToolWindow.SetAllItems(figure, defs, true);
                Check(a.name + ": all the pack's by the head", defs.All(d => figure.GarmentOf(d) == figure.PackGarmentOf(d)), "");
                yield return Ticks(5, "contentui", shown[0]);
                yield return WaitReal(2f);
                Find.WindowStack.TryRemove(typeof(ItemsWindow), false);
            }
            settings.clothingChoices.Clear();
            foreach (KeyValuePair<string, string> c in clothesWas)
            {
                settings.clothingChoices[c.Key] = c.Value;
            }
            WalkFigures.ClothingChoicesChanged();
            Find.MainTabsRoot.EscapeCurrentTab(false);
            settings.contentChoices.Clear();
            foreach (KeyValuePair<string, string> c in choicesWas)
            {
                settings.contentChoices[c.Key] = c.Value;
            }
            settings.Write();
            ContentSources.Apply();
            yield return Ticks(5, "contentui", shown[0]);
        }

        private static IEnumerator ContentSourcesTest()
        {
            List<Pawn> shown = PackPeople();
            List<AddOns.AddOn> packs = ContentSources.Packs().Where(a => a.garments > 0 || a.races.Count > 0).ToList();
            if (shown.Count == 0 || packs.Count == 0)
            {
                Check("content packs active", false, "no Miho or Wolfein pack content found");
                yield break;
            }
            HoldOthersAway(shown.ToArray());
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((12 - hour + 24) % 24) * GenDate.TicksPerHour);   // midday light
            lookAt = Centre(shown.ToArray());
            lookDistance = 7f;
            lookHeight = 0.6f;
            lookPitch = 10f;
            Settings settings = SettingsMod.Settings;
            Dictionary<string, string> choicesWas = new Dictionary<string, string>(settings.contentChoices);
            Dictionary<string, string> clothesWas = new Dictionary<string, string>(settings.clothingChoices);
            settings.contentChoices.Clear();
            ContentSources.Apply();
            int patchesBefore = PatchesOnOurs();
            yield return Ticks(30, "contentsources", shown[0]);
            yield return Shot("defaults_front");
            lookYaw = 90f;
            yield return Ticks(5, "contentsources", shown[0]);
            yield return Shot("defaults_side");
            lookYaw = 0f;

            foreach (AddOns.AddOn a in packs)
            {
                Note(a.name + " (" + a.packageId + "): races " + string.Join(", ", a.races) + "; parts "
                    + string.Join(", ", ContentSources.Shown.Where(a.parts.Contains).Select(part => part + " " + (ContentSources.UsesPack(a.packageId, part) ? "pack" : "M3AT"))));
            }
            AddOns.AddOn wolf = packs.Find(a => a.races.Contains("Wolfein_Race"));
            AddOns.AddOn miho = packs.Find(a => a.races.Contains("Alien_Miho"));
            if (wolf != null)
            {
                // Every part the pack's by default, M3AT's a click away (ContentSources.Default).
                Check("Wolfein's face the pack's by default", ContentSources.UsesPack(wolf.packageId, ContentPart.Face),
                    "FA has Wolfein: " + ContentSources.FacialAnimationHas("Wolfein_Race"));
            }
            if (miho != null)
            {
                Check("Miho's face the pack's by default", ContentSources.UsesPack(miho.packageId, ContentPart.Face), "");
            }
            SkinnedFigure figure = WalkFigures.Skin;
            ThingDef nun = DefDatabase<ThingDef>.GetNamedSilentFail("Wolfein_NunOutfit"), armour = DefDatabase<ThingDef>.GetNamedSilentFail("Wolfein_HeavyPowerArmor");
            if (figure != null && nun != null && armour != null)
            {
                Check("nun's outfit drawn as the pack's garment by default", figure.GarmentOf(nun) == figure.PackGarmentOf(nun) && figure.PackGarmentOf(nun) > 0,
                    "drawn " + WalkFigures.AutoStandIns(nun));
                Check("heavy power armour drawn as the pack's garment by default", figure.GarmentOf(armour) == figure.PackGarmentOf(armour),
                    "armour " + ContentSources.ArmourByDefault(armour) + ", drawn " + WalkFigures.AutoStandIns(armour));
            }

            foreach (AddOns.AddOn a in packs)
            {
                foreach (ContentPart part in ContentSources.Shown.Where(a.parts.Contains).ToList())
                {
                    foreach (bool pack in new[] { false, true })
                    {
                        ContentSources.Set(a.packageId, part, pack);
                        int on = PatchesOf(a.packageId, part), all = PatchesOf(a.packageId, null);
                        // Gene parts may be garments only (no patches): checked only that M3AT's side takes the patches off.
                        if (part != ContentPart.Clothing && part != ContentPart.Poses && (part != ContentPart.GeneParts || !pack))
                        {
                            Check(a.name + " " + part + " " + (pack ? "pack" : "M3AT") + ": its patches " + (pack ? "on" : "off"), pack ? on > 0 : on == 0, on + " on (" + all + " of the pack's in all)");
                        }
                        if (part == ContentPart.GeneParts || part == ContentPart.Face || part == ContentPart.Hair || part == ContentPart.SkinColour || part == ContentPart.Clothing)
                        {
                            // Close on each of the pack's race (or wearing its clothes), from the front and three quarters.
                            lookDistance = 2.6f;
                            foreach (Pawn p in shown.Where(p => ContentView.Covers(a, p)))
                            {
                                foreach (float yaw in new[] { 0f, 40f })
                                {
                                    Look(p, yaw);
                                    yield return Ticks(10, "contentsources", p);
                                    yield return Shot(a.name.Replace(" ", "").Replace("IsoRimWaylith-", "") + "_" + part + "_" + (pack ? "pack" : "m3at")
                                        + "_" + p.def.defName + "_" + p.apparel.WornApparel.FirstOrDefault()?.def.defName + "_" + Mathf.RoundToInt(yaw));
                                }
                            }
                            lookDistance = 7f;
                            lookAt = Centre(shown.ToArray());
                            lookYaw = 0f;
                        }
                        foreach (Pawn p in shown)
                        {
                            if (part == ContentPart.GeneParts && a.races.Contains(p.def.defName))
                            {
                                Note(p.def.defName + " " + part + " " + (pack ? "pack" : "M3AT") + ": race parts " + WalkFigures.RacePartNames(p));
                            }
                        }
                    }
                    ContentSources.Set(a.packageId, part, null);
                }
            }
            if (figure != null && nun != null && armour != null)
            {
                settings.clothingChoices[nun.defName] = WalkFigures.M3atAutomatic;
                settings.clothingChoices[armour.defName] = figure.PieceName(figure.PackGarmentOf(armour));
                WalkFigures.ClothingChoicesChanged();
                Check("per item: the nun's outfit as M3AT's automatic", figure.GarmentOf(nun) != figure.PackGarmentOf(nun)
                    && !WalkFigures.AutoStandIns(nun).Contains(figure.PieceName(figure.PackGarmentOf(nun))), "drawn " + WalkFigures.AutoStandIns(nun));
                Check("per item: the power armour as the pack's", figure.GarmentOf(armour) == figure.PackGarmentOf(armour), "drawn " + WalkFigures.AutoStandIns(armour));
                lookDistance = 7f;
                lookAt = Centre(shown.ToArray());
                lookYaw = 0f;
                yield return Ticks(10, "contentsources", shown[0]);
                yield return Shot("per_item_swapped");
            }
            // What the content switcher shows of each pack's cost (ContentWindow.cs, Costs), and its pack report.
            foreach (AddOns.AddOn a in packs)
            {
                figure.PackStats(a.packageId, out int count, out int mean, out int cut, out int over, out int shrunk);
                Note(a.name + " costs: " + count + " pieces, mean " + mean + " triangles as made, " + cut + " cut, " + over + " over kept, " + shrunk
                    + " images shrunk (optimizing " + SkinnedFigure.Optimizing + ", images at most " + SkinnedFigure.TextureMost + " px)");
                foreach (int g in figure.PackPieces(a.packageId).OrderByDescending(g => figure.MadeTrianglesOf(g)).Take(3))
                {
                    Note("  fit checksum " + figure.PieceName(g) + ": " + figure.FitChecksum(g).ToString("0.000"));
                    Note("  heaviest: " + figure.PieceName(g) + " " + figure.MadeTrianglesOf(g) + " -> " + figure.TrianglesOf(g) + " triangles, image "
                        + figure.MadeTextureOf(g) + " -> " + figure.TextureOf(g) + " px, band " + (Costs.Band(figure.MadeTrianglesOf(g), figure.BudgetOf(g)) == Costs.Red ? "red" : "not red"));
                }
                string report = System.IO.Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "pack_report_" + a.packageId.Replace('.', '_') + ".md");
                if (System.IO.File.Exists(report))
                {
                    System.IO.File.Delete(report);
                }
                PackReport.Write(a);
                Check(a.name + ": pack report written", System.IO.File.Exists(report), report);
                if (System.IO.File.Exists(report))
                {
                    System.IO.File.Copy(report, System.IO.Path.Combine(outDir, System.IO.Path.GetFileName(report)), true);
                }
            }
            foreach (Pawn p in shown)
            {
                int t = WalkFigures.DrawnTriangles(p);
                Check(p.def.defName + " " + p.apparel.WornApparel.FirstOrDefault()?.def.defName + ": drawn triangles counted", t > figure.TrianglesOf(0), t + " (body " + figure.TrianglesOf(0) + ")");
            }
            settings.clothingChoices.Clear();
            foreach (KeyValuePair<string, string> e in clothesWas)
            {
                settings.clothingChoices[e.Key] = e.Value;
            }
            settings.contentChoices.Clear();
            foreach (KeyValuePair<string, string> e in choicesWas)
            {
                settings.contentChoices[e.Key] = e.Value;
            }
            WalkFigures.ClothingChoicesChanged();
            ContentSources.Apply();
            settings.contentChoices.Clear();
            ContentSources.Apply();
            Check("every patch back at the defaults", PatchesOnOurs() == patchesBefore, patchesBefore + " at the start, " + PatchesOnOurs() + " now");
            foreach (KeyValuePair<string, string> e in choicesWas)
            {
                settings.contentChoices[e.Key] = e.Value;
            }
            ContentSources.Apply();
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
        }

        // A mod's patches on M3AT's methods on now, for one part (null: all).
        private static int PatchesOf(string packageId, ContentPart? part)
        {
            int n = 0;
            ModContentPack mod = AddOns.ModById(packageId);
            if (mod == null || mod.assemblies == null)
            {
                return 0;
            }
            foreach (System.Reflection.MethodBase m in HarmonyLib.Harmony.GetAllPatchedMethods())
            {
                if (m.DeclaringType == null || m.DeclaringType.Assembly != typeof(WalkFigures).Assembly || (part != null && ContentSources.PartOf(m) != part.Value))
                {
                    continue;
                }
                HarmonyLib.Patches info = HarmonyLib.Harmony.GetPatchInfo(m);
                foreach (HarmonyLib.Patch p in info.Prefixes.Concat(info.Postfixes).Concat(info.Transpilers).Concat(info.Finalizers))
                {
                    if (mod.assemblies.loadedAssemblies.Contains(p.PatchMethod.DeclaringType.Assembly))
                    {
                        n++;
                    }
                }
            }
            return n;
        }

        private static int PatchesOnOurs()
        {
            int n = 0;
            foreach (System.Reflection.MethodBase m in HarmonyLib.Harmony.GetAllPatchedMethods())
            {
                if (m.DeclaringType != null && m.DeclaringType.Assembly == typeof(WalkFigures).Assembly)
                {
                    HarmonyLib.Patches info = HarmonyLib.Harmony.GetPatchInfo(m);
                    n += info.Prefixes.Count + info.Postfixes.Count + info.Transpilers.Count + info.Finalizers.Count;
                }
            }
            return n;
        }

        private static PawnKindDef RaceKindFor(string apparel)
        {
            string race = apparel.StartsWith("RK_") ? "Ratkin" : apparel.StartsWith("Kiiro") ? "Kiiro_Race"
                : apparel.StartsWith("Mili") ? "Milira_Race" : apparel.StartsWith("Wolfein") ? "Wolfein_Race"
                : apparel.StartsWith("Miho_") ? "Alien_Miho" : apparel.StartsWith("MR_") ? "Maru" : null;
            ThingDef def = race == null ? null : DefDatabase<ThingDef>.GetNamedSilentFail(race);
            return (def == null ? null : DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race == def)) ?? PawnKindDefOf.Colonist;
        }

        // Skirts and dresses drawn at the length of their own art (HemLengths.cs): the race mods' skirts and dresses on
        // women of their race, a row of four at a time (a top with a skirt), each one's hem noted as a share down the
        // body with the garment drawn, the clear ones checked (a mini skirt short, a gown long), pictured from the front and
        // the side. Wants any of Ratkin, Kiiro, Milira or Wolfein active.
        // Dresses whose art is plainly sleeveless, and plainly sleeved (or covering the arms).
        private static readonly string[] SleevelessArt = { "Kiiro_CasualDress", "Kiiro_HighWaistedDress", "Milira_DelicateDressB",
            "Milira_DelicateDressC", "Milira_BasicDressI", "RK_SummerDress" };
        private static readonly string[] SleevedArt = { "Kiiro_MaidDressV", "Kiiro_DressUniform", "Kiiro_MintDress", "Wolfein_MaidOutfit",
            "RK_FrillOnepiece", "Milira_SisterDressI" };

        private static IEnumerator HemLengthsTest()
        {
            string[][] outfits =
            {
                new[] { "Kiiro_ShortDress", "Kiiro_TShirt" }, new[] { "Kiiro_MaidDressV" }, new[] { "Kiiro_CasualDress" },
                new[] { "Kiiro_LongSkirt", "Kiiro_TShirt" }, new[] { "Kiiro_LaceDressShort" }, new[] { "Kiiro_LaceDress" },
                new[] { "Kiiro_DarkSkirt", "Kiiro_TShirt" }, new[] { "Kiiro_MintDress" },
                new[] { "Milira_DelicateDressA" }, new[] { "Milira_DelicateDressE" }, new[] { "Milira_DelicateDressB" },
                new[] { "Milira_BasicDressI" },
                new[] { "Wolfein_Shirt_Skirt" }, new[] { "Wolfein_LonguetteStaffUniform" }, new[] { "Wolfein_NunOutfit" },
                new[] { "Wolfein_SleepGown" },
                new[] { "RK_SummerDress" }, new[] { "RK_ApronSkirt" }, new[] { "RK_FrillOnepiece" }, new[] { "RK_SistersDerss" },
                new[] { "Kiiro_HighWaistedDress" }, new[] { "Kiiro_DressUniform" }, new[] { "Kiiro_GraduationGown" },
                new[] { "Wolfein_MaidOutfit" },
                new[] { "Milira_DelicateDressD" }, new[] { "Milira_DelicateDressG" }, new[] { "Milira_SisterDressI" },
                new[] { "Milira_DelicateDressC" },
            };
            // The clear ones: a mini skirt is the short skirt, a gown down to the feet the long dress.
            Dictionary<string, string> want = new Dictionary<string, string>
            {
                { "Wolfein_Shirt_Skirt", "Skirt" }, { "Kiiro_LaceDress", "DressLong" },
                { "Milira_DelicateDressB", "SleevelessDressLong" },
            };
            List<string[]> loaded = outfits.Where(o => DefDatabase<ThingDef>.GetNamedSilentFail(o[0]) != null).ToList();
            if (loaded.Count == 0)
            {
                Check("a race mod active", false, "none of Ratkin, Kiiro, Milira, Wolfein or Miho is active");
                yield break;
            }
            const int Row = 4;
            lookDistance = 9f;
            lookHeight = 0.6f;
            lookPitch = 12f;
            List<Pawn> pawns = new List<Pawn>();
            for (int row = 0; row * Row < loaded.Count; row++)
            {
                foreach (Pawn old in pawns)
                {
                    old.Destroy();
                }
                pawns.Clear();
                Rand.PushState(20261123 + row);
                try
                {
                    for (int k = 0; k < Row && row * Row + k < loaded.Count; k++)
                    {
                        PawnKindDef kind = RaceKindFor(loaded[row * Row + k][0]);   // (each its own race: they keep their clothes to it)
                        Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true,
                            fixedGender: Gender.Female));
                        pawn.equipment.DestroyAllEquipment();
                        Spawn(pawn, middle + IntVec3.East * (2 * k - Row + 1));
                        pawn.Rotation = Rot4.South;
                        pawns.Add(pawn);
                    }
                }
                finally
                {
                    Rand.PopState();
                }
                List<string> order = new List<string>();
                for (int k = 0; k < pawns.Count; k++)
                {
                    Pawn pawn = pawns[k];
                    pawn.apparel.DestroyAll();
                    Apparel main = null;
                    foreach (string name in loaded[row * Row + k])
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def == null)
                        {
                            continue;
                        }
                        Apparel a = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                        pawn.apparel.Wear(a, false);
                        main = main ?? a;
                    }
                    Hold(pawn);
                    if (main == null)
                    {
                        order.Add("?");
                        continue;
                    }
                    string got = WalkFigures.AutoStandInsOn(main, pawn);
                    string label = main.def.defName;
                    order.Add(label);
                    Note(label + " (" + main.def.label + ", " + pawn.def.defName + "): " + got + " (scoring alone: "
                        + WalkFigures.AutoStandIns(main.def) + ")");
                }
                Note("row" + row + ", left to right: " + string.Join(", ", order));
                Pawn[] shown = pawns.ToArray();
                foreach (float yaw in new[] { 0f, 90f })
                {
                    lookAt = Centre(shown);
                    lookYaw = yaw;
                    yield return Ticks(5, "hemlengths", shown[0]);
                    if (yaw == 0f)
                    {
                        // Again once drawn, as the body's picture is made with the pawn's render tree.
                        foreach (Pawn pawn in shown)
                        {
                            Apparel main = pawn.apparel.WornApparel.FirstOrDefault(a => a.def.defName == order[pawns.IndexOf(pawn)]);
                            if (main == null)
                            {
                                Check(order[pawns.IndexOf(pawn)] + " still worn", false, "taken off");
                                continue;
                            }
                            string got = WalkFigures.AutoStandInsOn(main, pawn);
                            Note(main.def.defName + " once drawn: " + got + (SkinnedFigure.LegwearDrawnIn(main, pawn) ? "; legwear drawn in" : "") + "; sleeves stand out "
                                + SkinnedFigure.SleeveOverhangOn(main, pawn).ToString("0.000") + "; " + SkinnedFigure.HemDiagnosis(main, pawn));
                            // Sleeved or sleeveless as their art is (HemLengths.cs's SleeveOverhangOn).
                            bool sleeveless = got.StartsWith("SleevelessDress");
                            if (Array.IndexOf(SleevelessArt, main.def.defName) >= 0 || Array.IndexOf(SleevedArt, main.def.defName) >= 0)
                            {
                                bool wanted3 = Array.IndexOf(SleevelessArt, main.def.defName) >= 0;
                                Check(main.def.defName + (wanted3 ? " sleeveless" : " sleeved"), sleeveless == wanted3, got);
                            }
                            Check(main.def.defName + " hem measured once drawn", !got.EndsWith("NaN"), got);
                            string drawn = WalkFigures.AutoDrawnReport(pawn);
                            string first = got.Split('@')[0].Split('+')[0];
                            Check(main.def.defName + " drawn as measured (" + first + ")", drawn.Contains(" " + first + " (stand-in)"), drawn.Trim());
                            Note(main.def.defName + " hiding: " + WalkFigures.AutoHidingReport(pawn));
                            string wanted2;
                            if (want.TryGetValue(main.def.defName, out wanted2))
                            {
                                Check(main.def.defName + " once drawn: " + wanted2, got.Split('@')[0].Split('+').Contains(wanted2), got);
                            }
                        }
                    }
                    yield return Shot("row" + row + "_" + Mathf.RoundToInt(yaw));
                }
                // Each close from the front, to set beside its sprite (pawn_<apparel>).
                lookDistance = 3.2f;
                lookPitch = 6f;
                lookYaw = 0f;
                for (int k = 0; k < shown.Length; k++)
                {
                    lookAt = Centre(new[] { shown[k] });
                    yield return Ticks(3, "hemlengths", shown[k]);
                    yield return Shot("pawn_" + order[k]);
                }
                lookDistance = 9f;
                lookPitch = 12f;
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: each skirt and dress about as long on the chibi as in its own art (the notes give each one's hem as a share down the body: about 0.62 the crotch, 0.81 the knee, 1 the feet).");
        }

        private static IEnumerator RaceClothesTest()
        {
            string[][] outfits =
            {
                new[] { "RK_FrillOnepiece", "RK_RibbonHairBand" },
                new[] { "RK_SummerDress", "RK_StrawHat" },
                new[] { "RK_SistersDerss", "RK_SistersVeil" },
                new[] { "RK_ResearchGown", "RK_ResearchGlasses", "RK_ExplorerHat" },
                new[] { "Kiiro_LaceDress", "Kiiro_BowHairtieFront", "Kiiro_Stocking_White" },
                new[] { "Kiiro_DarkSkirt", "Kiiro_WorkerShirt", "Kiiro_Glasses", "Kiiro_HairBand" },
                new[] { "Kiiro_MaidDressII", "Kiiro_MaidCapII", "Kiiro_Pantynose_Black" },
                new[] { "Kiiro_LongSkirt", "Kiiro_TShirt", "Kiiro_Goggle", "Kiiro_MessengerBag", "Kiiro_MilitaryHelmet" },
                new[] { "Milira_SisterDressI", "Milira_SisterHatI" },
                new[] { "Milira_DelicateDressA", "Milira_SunHat", "Milira_Sunglasses" },
                new[] { "Milira_BasicDressI", "Milian_KnightHeadset", "Milira_Glasses" },
                new[] { "Milira_ValkyrArmor", "Milira_ValkyrHelmet" },
                new[] { "Wolfein_NunOutfit", "Wolfein_NunHeaddress" },
                new[] { "Wolfein_Swimsuit", "Wolfein_RoundGlasses" },
                new[] { "Wolfein_Shirt_Skirt", "Wolfein_Black_Stocking" },
                new[] { "Wolfein_HeavyPowerArmor", "Wolfein_HeavyPowerArmorHelmet" },
                new[] { "Wolfein_MaidOutfit", "Wolfein_MaidHeadband", "Wolfein_White_Pantynose" },
                new[] { "Wolfein_BunnyGirlOutfit", "Wolfein_BunnyHeadband" },
                new[] { "Wolfein_Sweater", "Wolfein_SquareGlasses", "Wolfein_SafetyHelmet" },
                new[] { "Wolfein_Wintercoat", "Wolfein_Shirt_Trousers", "Wolfein_MilitaryBackpack" },
                // Matched by hand (export_frames.py's STANDS_FOR, 2026-11-26), four a race so each row is one race's.
                new[] { "RK_FlatColorCoat", "RK_Mask" },
                new[] { "RK_GaurdenUniform", "RK_BulletProofHelmet", "RK_CrossBack" },
                new[] { "RK_OrderUniform" },
                new[] { "RK_WorkerWear", "RK_MaskB" },
                new[] { "Wolfein_OLSuit", "Wolfein_Helmet_Filter" },
                new[] { "Wolfein_SailorSuit", "Wolfein_Scarf" },
                new[] { "Wolfein_Labgown", "Wolfein_CombatUnitExciter" },
                new[] { "Wolfein_VanguardUniform", "Wolfein_RedCombatHelmet" },
                new[] { "Wolfein_Red-EyedArmor", "Wolfein_Red-EyedHelmet" },
                new[] { "Wolfein_CroppedJacket", "Wolfein_MetalDogMuzzle" },
                new[] { "Wolfein_SpecialmilitaryUniform", "Wolfein_HeavyFlakJacket" },
                new[] { "Wolfein_LightweightCombatUniform", "Wolfein_PsionicCombatHelmet" },
                new[] { "Milira_ArtemisArmor", "Milira_ArtemisHelmet" },
                new[] { "Milira_PathfinderCloak", "Milira_HunterCap" },
                new[] { "Milira_Cloak", "Milira_PsychicDefensePendant" },
                new[] { "Milira_BasicDressIII" },
                new[] { "Kiiro_SuspenderTrousers", "Kiiro_LoadCarrier" },
                new[] { "Kiiro_Penance" },
                new[] { "Kiiro_GuerrillaUniform", "Kiiro_ChestPlate" },
                new[] { "Kiiro_WhiteGown", "Kiiro_Apparel_DorsalCrossbow" },
                // Miho, matched by hand (2026-11-27), three rows of four.
                new[] { "Miho_Apparel_OnSkin_Maid", "Miho_Apparel_Special_Maid" },
                // (Its glasses and headpieces are all on its Miho_Special layer, so one at a time.)
                new[] { "Miho_Apparel_OnSkin_Regular", "Miho_Apparel_Hat_ShooterCap", "Miho_Apparel_Special_RoundGlasses" },
                new[] { "Miho_Apparel_OnSkin_Hoodie", "Miho_Apparel_Hat_Winter", "Miho_Apparel_Special_SunGlasses" },
                new[] { "Miho_Apparel_OnSkin_Pariah", "Miho_Apparel_Hat_Pariah" },
                new[] { "Miho_Apparel_OnSkin_Simple", "Miho_Apparel_Middle_MilitiaVest", "Miho_Apparel_Hat_MilitiaEar" },
                new[] { "Miho_Apparel_OnSkin_PMC", "Miho_Apparel_Middle_Militia", "Miho_Apparel_Hat_PMC" },
                new[] { "Miho_Apparel_OnSkin_OrnatedCaptain", "Miho_Apparel_Hat_EltexCaptain", "Miho_Apparel_Mask_Eltex" },
                new[] { "Miho_Apparel_OnSkin_OrnatedNomadic", "Miho_Apparel_Shell_Winter" },
                new[] { "Miho_Apparel_OnSkin_Shirt", "Miho_Apparel_Under_IndustrialBear", "Miho_Apparel_Special_Glasses" },
                new[] { "Miho_Apparel_OnSkin_OrnatedTwo", "Miho_Apparel_Shell_Sorceress", "Miho_Apparel_Hat_Sorceress" },
                new[] { "Miho_Apparel_Middle_Powered", "Miho_Apparel_Hat_Worker", "Miho_Apparel_Special_Visor" },
                new[] { "Miho_Apparel_Under_Tribal", "Miho_Apparel_Shell_Padding", "Miho_Apparel_Special_Toxmask" },
                // Maru Race, matched by hand (2026-11-30), six rows of four.
                new[] { "MR_Decipherslifeclothes", "MR_DeciphersLC" },
                new[] { "MR_sanitaryclothing", "MR_Musicianhat" },
                new[] { "MR_farmclothes", "MR_Gadabouthat" },
                new[] { "MR_merchantsclothes", "MR_thermalhat" },
                new[] { "MR_cookclothes", "MR_controldevice" },
                new[] { "MR_workclothes", "MR_huntingmask" },
                new[] { "MR_engineeringclothes", "MR_huntingmaskR" },
                new[] { "MR_MaruCustomCasual", "MR_DeciphersHD" },
                new[] { "MR_Innerwear" },
                new[] { "MR_successorclothes", "MR_successorhat" },
                new[] { "MR_Musicianclo" },
                new[] { "MR_GadaboutClo", "MR_Gadabouthel" },
                new[] { "MR_RangedCombatSuit" },
                new[] { "MR_MeleeCombatSuit" },
                new[] { "MR_huntingsuit", "MR_HuntingCoat" },
                new[] { "MR_workclothes", "MR_GadaboutCoa" },
                new[] { "MR_Decipherslifeclothes", "MR_durumagi" },
                new[] { "MR_sanitaryclothing", "MR_sanitarycoat" },
                new[] { "MR_successorclothes", "MR_successorcoat" },
                new[] { "MR_Musicianclo", "MR_Musiciancoat" },
                new[] { "MR_Innerwear", "MR_workclothes" },   // (the innerwear under it)
                new[] { "MR_workclothes", "MR_EBF" },         // (clear art: drawn as nothing)
                new[] { "MR_workclothes", "MR_NFG" },
                new[] { "MR_Apparel_Vacsuit", "MR_Apparel_VacsuitHelmet" },
            };
            // What the rules were made for: the apparel and the garments it should be drawn as.
            Dictionary<string, string> want = new Dictionary<string, string>
            {
                { "RK_RibbonHairBand", "Ribbon|Hairband" }, { "RK_SummerDress", "Dress" }, { "RK_StrawHat", "HatLadies" },
                { "RK_SistersVeil", "Broadwrap" }, { "RK_ResearchGlasses", "Glasses" }, { "RK_ExplorerHat", "BowlerHat" },
                { "Kiiro_BowHairtieFront", "Ribbon" }, { "Kiiro_DarkSkirt", "Skirt" }, { "Kiiro_Glasses", "Glasses" },
                { "Kiiro_HairBand", "Hairband" }, { "Kiiro_MaidCapII", "MaidHeaddress" }, { "Kiiro_LongSkirt", "SkirtLong" },
                { "Kiiro_Goggle", "Goggles" }, { "Kiiro_MessengerBag", "ShoulderBag" }, { "Kiiro_MilitaryHelmet", "SimpleHelmet" },
                { "Kiiro_Stocking_White", "Bra+Underwear+Stockings" }, { "Kiiro_Pantynose_Black", "Bra+Tights" },
                { "Milira_SisterHatI", "Broadwrap" }, { "Milira_SunHat", "HatLadies" }, { "Milira_Sunglasses", "Sunglasses" },
                { "Milian_KnightHeadset", "IntegratorHeadset" }, { "Milira_Glasses", "Glasses" },
                { "Wolfein_NunHeaddress", "Broadwrap" }, { "Wolfein_Swimsuit", "Leotard" }, { "Wolfein_RoundGlasses", "Glasses" },
                { "Wolfein_Black_Stocking", "Stockings+Bra" }, { "Wolfein_HeavyPowerArmorHelmet", "PowerArmorHelmet" },
                { "Wolfein_MaidHeadband", "MaidHeaddress" }, { "Wolfein_White_Pantynose", "Tights+Bra" },
                { "Wolfein_BunnyGirlOutfit", "Leotard" }, { "Wolfein_BunnyHeadband", "Hairband" },
                { "Wolfein_SquareGlasses", "Glasses" }, { "Wolfein_SafetyHelmet", "SimpleHelmet" },
                { "Wolfein_Wintercoat", "Parka" },
                { "RK_ResearchGown", "LabCoat+Skirt" }, { "RK_FlatColorCoat", "Dress" }, { "RK_Mask", "SimpleHelmet+GasMask" },
                { "RK_GaurdenUniform", "Dress+Cape" }, { "RK_BulletProofHelmet", "SimpleHelmet+Goggles" },
                { "RK_CrossBack", "BodyStrap" }, { "RK_OrderUniform", "Robe" }, { "RK_WorkerWear", "Dress" },
                { "RK_MaskB", "SimpleHelmet+GasMask" },
                { "Wolfein_OLSuit", "CollarShirt+Skirt" }, { "Wolfein_Helmet_Filter", "SimpleHelmet+GasMask" },
                { "Wolfein_SailorSuit", "BasicShirt+Skirt" }, { "Wolfein_Scarf", "Scarf" },
                { "Wolfein_Labgown", "LabCoat+Pants" }, { "Wolfein_CombatUnitExciter", "Goggles" },
                { "Wolfein_VanguardUniform", "Jacket+Shorts" }, { "Wolfein_RedCombatHelmet", "HatHood+GasMask" },
                { "Wolfein_Red-EyedArmor", "PowerArmor" }, { "Wolfein_Red-EyedHelmet", "AdvancedHelmet+GasMask" },
                { "Wolfein_CroppedJacket", "Jacket+ShortShorts" }, { "Wolfein_MetalDogMuzzle", "ClothMask" },
                { "Wolfein_SpecialmilitaryUniform", "Tanktop+Pants" }, { "Wolfein_HeavyFlakJacket", "FlakJacket" },
                { "Wolfein_LightweightCombatUniform", "Leotard+BodyStrap" }, { "Wolfein_PsionicCombatHelmet", "Shadecone+GasMask" },
                { "Milira_ArtemisArmor", "Duster" }, { "Milira_ArtemisHelmet", "IntegratorHeadset" },
                { "Milira_PathfinderCloak", "Duster+Shorts" }, { "Milira_HunterCap", "HatHood" }, { "Milira_Cloak", "Robe" },
                { "Milira_BasicDressIII", "CropTop+Skirt" },
                { "Kiiro_SuspenderTrousers", "CollarShirt+Shorts+BodyStrap" }, { "Kiiro_LoadCarrier", "CE_TacVest" },
                { "Kiiro_Penance", "Robe" }, { "Kiiro_GuerrillaUniform", "Dress" }, { "Kiiro_ChestPlate", "FlakVest" },
                { "Kiiro_WhiteGown", "LabCoat" }, { "Kiiro_Apparel_DorsalCrossbow", "BodyStrap" },
                { "Miho_Apparel_OnSkin_Maid", "Dress" }, { "Miho_Apparel_Special_Maid", "MaidHeaddress" },
                { "Miho_Apparel_Special_RoundGlasses", "Glasses" }, { "Miho_Apparel_OnSkin_Regular", "Dress" },
                { "Miho_Apparel_Hat_ShooterCap", "AirwireHeadset+AuthorityCap" }, { "Miho_Apparel_OnSkin_Hoodie", "Dress" },
                { "Miho_Apparel_Hat_Winter", "Tuque" }, { "Miho_Apparel_Special_SunGlasses", "Sunglasses" },
                { "Miho_Apparel_OnSkin_Pariah", "Leotard+Stockings" }, { "Miho_Apparel_Hat_Pariah", "AirwireHeadset+GasMask" },
                { "Miho_Apparel_OnSkin_Simple", "Dress" }, { "Miho_Apparel_Middle_MilitiaVest", "CE_TacVest" },
                { "Miho_Apparel_Hat_MilitiaEar", "SimpleHelmet" }, { "Miho_Apparel_OnSkin_PMC", "Dress" },
                { "Miho_Apparel_Middle_Militia", "FlakVest" }, { "Miho_Apparel_Hat_PMC", "AdvancedHelmet" },
                { "Miho_Apparel_OnSkin_OrnatedCaptain", "Dress" }, { "Miho_Apparel_Hat_EltexCaptain", "AuthorityCap" },
                { "Miho_Apparel_Mask_Eltex", "VisageMask" }, { "Miho_Apparel_OnSkin_OrnatedNomadic", "LongJohns" },
                { "Miho_Apparel_Shell_Winter", "Cape" }, { "Miho_Apparel_OnSkin_Shirt", "CollarShirt" },
                { "Miho_Apparel_Under_IndustrialBear", "CropTop+Underwear" }, { "Miho_Apparel_Special_Glasses", "Glasses" },
                { "Miho_Apparel_OnSkin_OrnatedTwo", "Dress" }, { "Miho_Apparel_Shell_Sorceress", "Duster" },
                { "Miho_Apparel_Hat_Sorceress", "HatHood" }, { "Miho_Apparel_Middle_Powered", "CE_ExoFrame+FlakVest" },
                { "Miho_Apparel_Hat_Worker", "SimpleHelmet" }, { "Miho_Apparel_Special_Visor", "Goggles" },
                { "Miho_Apparel_Under_Tribal", "Chestwrap+Underwear" }, { "Miho_Apparel_Shell_Padding", "Parka" },
                { "Miho_Apparel_Special_Toxmask", "GasMask" },
                { "MR_Decipherslifeclothes", "Tanktop+SkirtMini+Tights" },
                { "MR_sanitaryclothing", "CollarShirt+SkirtMedium+Tights" },
                { "MR_farmclothes", "BasicShirt+SkirtMedium+Tights" },
                { "MR_merchantsclothes", "BasicShirt+Skirt+Tights" },
                { "MR_cookclothes", "CollarShirt+SkirtMini+Tights" },
                { "MR_workclothes", "Tanktop+Pants" },
                { "MR_engineeringclothes", "CropTop+Pants" },
                { "MR_MaruCustomCasual", "CropTop+ShortShorts" },
                { "MR_Innerwear", "Chestwrap+ShortShorts" },
                { "MR_successorclothes", "Tanktop+SkirtLong" },
                { "MR_Musicianclo", "Tanktop+Pants+Sash" },
                { "MR_GadaboutClo", "FlakJacket+FlakPants" },
                { "MR_RangedCombatSuit", "Cape+BasicShirt+Pants" },
                { "MR_MeleeCombatSuit", "Jacket+Pants" },
                { "MR_HuntingCoat", "Scarf+Bandolier" },
                { "MR_GadaboutCoa", "Cape" },
                { "MR_durumagi", "LabCoat" },
                { "MR_sanitarycoat", "LabCoat" },
                { "MR_successorcoat", "Duster" },
                { "MR_DeciphersLC", "HatHood" },
                { "MR_thermalhat", "HatHood" },
                { "MR_Musicianhat", "Headwrap" },
                { "MR_Gadabouthat", "Shadecone" },
                { "MR_Gadabouthel", "SimpleHelmet+WarMask" },
                { "MR_huntingmask", "WarMask" },
                { "MR_huntingmaskR", "GasMask" },
                { "MR_DeciphersHD", "IntegratorHeadset" },
                { "MR_successorhat", "EltexSkullcap" },
                { "MR_controldevice", "Coronet" },
                { "MR_Apparel_Vacsuit", "Vacsuit" },
                { "MR_Apparel_VacsuitHelmet", "VacsuitHelmet" },
                { "MR_EBF", "none" }, { "MR_NFG", "none" },
            };
            List<string[]> loaded = new List<string[]>();
            foreach (string[] outfit in outfits)
            {
                if (DefDatabase<ThingDef>.GetNamedSilentFail(outfit[0]) == null)
                {
                    Note(outfit[0] + ": not loaded (its mod isn't active), passed over");
                    continue;
                }
                loaded.Add(outfit);
            }
            if (loaded.Count == 0)
            {
                Check("a race mod active", false, "none of Ratkin, Kiiro, Milira, Wolfein, Miho or Maru Race is active");
                yield break;
            }
            const int Row = 4;
            lookDistance = 9f;
            lookHeight = 0.6f;
            lookPitch = 12f;
            List<Pawn> pawns = new List<Pawn>();
            for (int row = 0; row * Row < loaded.Count; row++)
            {
                foreach (Pawn old in pawns)
                {
                    old.Destroy();
                }
                pawns.Clear();
                // The row's pawns of its outfits' race, as the race mods take their clothes off anyone else.
                PawnKindDef kind = RaceKindFor(loaded[row * Row][0]);
                Note("row" + row + ": " + kind.defName + " (" + kind.race.defName + ")");
                Rand.PushState(20261123 + row);
                try
                {
                    for (int k = 0; k < Row && row * Row + k < loaded.Count; k++)
                    {
                        Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true,
                            fixedGender: Gender.Female));
                        pawn.equipment.DestroyAllEquipment();
                        Spawn(pawn, middle + IntVec3.East * (2 * k - Row + 1));
                        pawn.Rotation = Rot4.South;
                        pawns.Add(pawn);
                    }
                }
                finally
                {
                    Rand.PopState();
                }
                for (int k = 0; k < pawns.Count; k++)
                {
                    Pawn pawn = pawns[k];
                    pawn.apparel.DestroyAll();
                    foreach (string name in loaded[row * Row + k])
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                        if (def == null)
                        {
                            Note(name + ": not loaded");
                            continue;
                        }
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                        string got = WalkFigures.AutoStandIns(def);
                        string wanted;
                        if (want.TryGetValue(name, out wanted))
                        {
                            bool ok = Array.Exists(wanted.Split('|'), w => w == got || SameGarments(got, "stand-in " + w));
                            Check(name + ": " + wanted, ok, got);
                            if (!ok)
                            {
                                Note(name + " scores: " + WalkFigures.AutoStandInScores(def, (wanted + "|Tuque|Beret").Split('|')));
                            }
                        }
                        else
                        {
                            Note(name + " (" + def.label + "): " + got);
                        }
                    }
                    Hold(pawn);
                }
                Pawn[] shown = pawns.ToArray();
                // Each way with the stand-ins plain and then painted with their apparel's own art (SpriteClothes.cs,
                // made one a frame, so given the frames to make them all).
                bool artWas = SettingsMod.Settings.spriteClothes;
                foreach (float yaw in new[] { 0f, 35f, 180f })
                {
                    lookAt = Centre(shown);
                    lookYaw = yaw;
                    foreach (bool art in new[] { false, true })
                    {
                        SettingsMod.Settings.spriteClothes = art;
                        yield return Ticks(art ? 30 : 5, "raceclothes", shown[0]);
                        yield return Shot("row" + row + "_" + Mathf.RoundToInt(yaw) + (art ? "_art" : "_plain"));
                    }
                }
                SettingsMod.Settings.spriteClothes = artWas;
                foreach (Pawn pawn in shown)
                {
                    // A skirt named with legwear keeps its length (HemLengths.cs's LegwearNames), read now its body is drawn.
                    foreach (Apparel a in pawn.apparel.WornApparel)
                    {
                        string named;
                        if (want.TryGetValue(a.def.defName, out named) && named.Contains("Skirt") && named.Contains("+Tights"))
                        {
                            string on = WalkFigures.AutoStandInsOn(a, pawn);
                            Check(a.def.defName + " drawn at its named length", SameGarments("on " + on.Split('@')[0], "on " + named), on);
                        }
                    }
                    Note("row" + row + " " + pawn.LabelShort + " drawn: " + WalkFigures.AutoDrawnReport(pawn).Trim());
                    Check("row" + row + " " + pawn.LabelShort + " still dressed", pawn.apparel.WornApparelCount > 0,
                        pawn.apparel.WornApparelCount + " worn");
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: each dress and skirt hangs from the waist or the shirt's hem, clear of the legs; the hairband, ribbon and maid's headdress lie on the hair, not in it; the glasses and goggles over the eyes; the broadwrap round a nun's face; no skin through a garment.");
        }

        // Stand-ins painted with their apparel's art (SpriteClothes.cs) on people of each body type: the Cane Aternitigno
        // (War Dogs) shirt and vest, whose neck hole and collar lie where the game's head covers the body, on all four, then
        // its other tops, plain and painted from the front, three quarters and behind. Wants that mod active (its apparel
        // not loaded is passed over).
        private static IEnumerator SpriteClothesTest()
        {
            string[][] rows =
            {
                new[] { "CG_ShirtVest", "CG_ShirtVest", "CG_ShirtVest", "CG_ShirtVest" },
                new[] { "CG_Hoodie", "CG_Sweater", "CGSuit", "CG_ArmyUniform" },
            };
            BodyTypeDef[] bodies = { BodyTypeDefOf.Thin, BodyTypeDefOf.Female, BodyTypeDefOf.Male, BodyTypeDefOf.Hulk };
            Gender[] genders = { Gender.Female, Gender.Female, Gender.Male, Gender.Male };
            lookDistance = 7f;
            lookHeight = 0.6f;
            lookPitch = 12f;
            List<Pawn> pawns = new List<Pawn>();
            bool artWas = SettingsMod.Settings.spriteClothes;
            for (int row = 0; row < rows.Length; row++)
            {
                foreach (Pawn old in pawns)
                {
                    old.Destroy();
                }
                pawns.Clear();
                Rand.PushState(20261126 + row);
                try
                {
                    for (int k = 0; k < 4; k++)
                    {
                        ThingDef top = DefDatabase<ThingDef>.GetNamedSilentFail(rows[row][k]);
                        if (top == null)
                        {
                            Note(rows[row][k] + ": not loaded, passed over");
                            continue;
                        }
                        Pawn pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer, forceGenerateNewPawn: true,
                            fixedBiologicalAge: 30f, fixedChronologicalAge: 30f, fixedGender: genders[k],
                            developmentalStages: DevelopmentalStage.Adult, forcedXenotype: XenotypeDefOf.Baseliner));
                        pawn.story.bodyType = bodies[k];
                        pawn.equipment.DestroyAllEquipment();
                        pawn.apparel.DestroyAll();
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(top, GenStuff.DefaultStuffFor(top)), false);
                        ThingDef pants = DefDatabase<ThingDef>.GetNamedSilentFail("CG_CargoPants") ?? ThingDef.Named("Apparel_Pants");
                        if (top.apparel.CoversBodyPartGroup(BodyPartGroupDefOf.Legs) == false)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(pants, GenStuff.DefaultStuffFor(pants)), false);
                        }
                        Spawn(pawn, middle + IntVec3.East * (2 * k - 3));
                        pawn.Rotation = Rot4.South;
                        pawn.Drawer.renderer.SetAllGraphicsDirty();
                        Hold(pawn);
                        pawns.Add(pawn);
                        Note("row" + row + " " + pawn.LabelShort + ": " + bodies[k].defName + ", head " + pawn.story.headType?.defName + ", " + top.defName
                            + " as " + WalkFigures.AutoStandIns(top));
                    }
                }
                finally
                {
                    Rand.PopState();
                }
                if (pawns.Count == 0)
                {
                    continue;
                }
                Pawn[] shown = pawns.ToArray();
                foreach (float yaw in new[] { 0f, 35f, 180f })
                {
                    lookAt = Centre(shown);
                    lookYaw = yaw;
                    foreach (bool art in new[] { false, true })
                    {
                        SettingsMod.Settings.spriteClothes = art;
                        yield return Ticks(art ? 30 : 5, "spriteclothes", shown[0]);
                        yield return Shot("row" + row + "_" + Mathf.RoundToInt(yaw) + (art ? "_art" : "_plain"));
                    }
                }
            }
            // Close up on the last row, the art laid on as before 2026-11-27 (edges a pixel at a time), with smooth edges,
            // and smooth edges with each view upscaled along its edges (SkinnedFigure.clothStyle).
            if (pawns.Count > 0)
            {
                SettingsMod.Settings.spriteClothes = true;
                lookDistance = 2.2f;
                lookHeight = 0.55f;
                lookPitch = 8f;
                foreach (int style in new[] { 1, 0, 2 })
                {
                    SkinnedFigure.RestyleCloth(style);
                    string name = style == 1 ? "before" : style == 0 ? "edges" : "upscaled";
                    foreach (Pawn pawn in pawns)
                    {
                        lookAt = pawn.DrawPos;
                        foreach (float yaw in new[] { 0f, 35f })
                        {
                            lookYaw = yaw;
                            yield return Ticks(20, "spriteclothes", pawn);
                            yield return Shot("close_" + pawn.apparel.WornApparel[0].def.defName + "_" + Mathf.RoundToInt(yaw) + "_" + name);
                        }
                    }
                }
                SkinnedFigure.RestyleCloth(0);
            }
            SettingsMod.Settings.spriteClothes = artWas;
            Check("a Cane Aternitigno top loaded", pawns.Count > 0, pawns.Count + " pawns");
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: no neck hole or collar's back on the chest (the shirt and vest's V collar just under the chin); no dark ink smears across the painted tops; cloth_debug's .txt notes each view's chin.");
        }

        // The clothing tool's Paint with its own art box (Settings.plainClothes): a pawn in a shirt and trousers and the
        // first loaded apparel of another mod (else of the game) whose stand-in takes its art, pictured painted, then with
        // that apparel left plain, then painted again, checking each way by how many garments were drawn painted.
        private static IEnumerator PlainClothesTest()
        {
            Rand.PushState(20261124);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            Hold(pawn);
            Look(pawn, 0f);
            for (int k = 0; k < 20 && WalkFigures.Skin == null; k++)   // the chibi loads on its first draw
            {
                yield return Ticks(5, "plainclothes", pawn);
            }
            SkinnedFigure figure = WalkFigures.Skin;
            if (figure == null)
            {
                Check("the chibi loaded", false, "WalkFigures.Skin is null");
                yield break;
            }
            Apparel found = null;
            foreach (bool modded in new[] { true, false })
            {
                foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
                {
                    if (found != null)
                    {
                        break;
                    }
                    if (def.apparel == null || def.modContentPack == null || def.modContentPack.IsOfficialMod == modded
                        || figure.GarmentOf(def) >= 0 || def.apparel.layers.NullOrEmpty())
                    {
                        continue;
                    }
                    Apparel a;
                    try
                    {
                        a = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                    }
                    catch (Exception)
                    {
                        continue;
                    }
                    if (!pawn.apparel.CanWearWithoutDroppingAnything(def) && pawn.apparel.WornApparelCount > 0)
                    {
                        pawn.apparel.DestroyAll();
                    }
                    bool paints;
                    try
                    {
                        pawn.apparel.Wear(a, false);
                        paints = WalkFigures.StandInApparel(pawn).Contains(a) && Array.Exists(figure.StandInsOn(a, pawn), g => figure.PaintsArt(g, a));
                    }
                    catch (Exception e)
                    {
                        Note(def.defName + ": " + e.GetType().Name + " " + e.Message);
                        paints = false;
                    }
                    if (paints)
                    {
                        found = a;
                    }
                    else if (pawn.apparel.Contains(a))
                    {
                        pawn.apparel.Remove(a);
                        a.Destroy();
                    }
                }
            }
            if (found == null)
            {
                Check("apparel with a paintable stand-in", false, "none found");
                yield break;
            }
            ThingDef chosen = found.def;
            Note("apparel: " + chosen.defName + " (" + chosen.label + ", " + chosen.modContentPack.Name + "): " + WalkFigures.AutoStandIns(chosen));
            Hold(pawn);
            Settings s = SettingsMod.Settings;
            bool artWas = s.spriteClothes;
            bool plainWas = s.plainClothes.Contains(chosen.defName);
            s.spriteClothes = true;
            foreach (string way in new[] { "painted", "plain", "again" })
            {
                s.plainClothes.Remove(chosen.defName);
                if (way == "plain")
                {
                    s.plainClothes.Add(chosen.defName);
                }
                Check(way + ": PaintedArt", WalkFigures.PaintedArt(chosen) == (way != "plain"), WalkFigures.PaintedArt(chosen).ToString());
                yield return Ticks(30, "plainclothes", pawn);
                WalkFigures.ClothPaintedDraws = 0;
                foreach (float yaw in new[] { 0f, 180f })
                {
                    Look(pawn, yaw);
                    yield return Ticks(5, "plainclothes", pawn);
                    yield return Shot(way + "_" + Mathf.RoundToInt(yaw));
                }
                int draws = WalkFigures.ClothPaintedDraws;
                Check(way + ": drawn " + (way == "plain" ? "plain" : "painted"), way == "plain" ? draws == 0 : draws > 0, draws + " painted draws");
            }
            s.spriteClothes = artWas;
            s.plainClothes.Remove(chosen.defName);
            if (plainWas)
            {
                s.plainClothes.Add(chosen.defName);
            }
            Note("Look: the painted shots carry the apparel's own colours and trim, the plain one the garment's plain texture in its colour.");
        }

        // GrimWorld 40,000 (its 1.7 uploads active): a row of grown men, a plain colonist, a Cadian, a Death Korps of Krieg
        // guardsman, a Space Marine, an Astartes scout, a Custodian and Valdor, each checked for what its apparel is drawn as
        // (its stands_for lines and the matcher's rules) and for its size against its own before it was dressed (the
        // marineBulk and armourDrawScale options, ArmourSize.cs); pictured as a row from the front, three quarters and the
        // side, then each close, then the Marine drafted with its storm shield up; then a roof put over the Marine and Valdor
        // checking both stand at full height under it (Ease.ceilingDrop), as no floor above is drawn over a plain roof.
        // Power armour's frame: a man in a shirt and trousers, then in the plate, recon, marine and cataphract armour with
        // their helmets, side by side, in four ways: as now, bulked up by powerArmourBulk alone, with the Armoured key alone
        // (the recon a quarter of it, the plate and marine half, the cataphract all) and with both. Each way the row at about IsoRim's
        // play camera and close, standing and drafted with a charge rifle, so the silhouettes and the hands on the rifle
        // can be compared.
        private static IEnumerator ArmouredTest()
        {
            string[] names = { "plain", "plate", "recon", "marine", "cataphract" };
            string[][] outfits =
            {
                new[] { "Apparel_BasicShirt", "Apparel_Pants" },
                new[] { "Apparel_BasicShirt", "Apparel_Pants", "Apparel_PlateArmor", "Apparel_SimpleHelmet" },
                new[] { "Apparel_ArmorRecon", "Apparel_ArmorHelmetRecon" },
                new[] { "Apparel_PowerArmor", "Apparel_PowerArmorHelmet" },
                new[] { "Apparel_ArmorCataphract", "Apparel_ArmorHelmetCataphract" },
            };
            Pawn[] pawns = new Pawn[names.Length];
            Rand.PushState(20261122);
            try
            {
                for (int k = 0; k < pawns.Length; k++)
                {
                    pawns[k] = NewPawn(middle + IntVec3.East * (2 * k - pawns.Length + 1), "Gun_ChargeRifle");
                    pawns[k].gender = Gender.Male;
                    pawns[k].story.bodyType = BodyTypeDefOf.Male;
                    pawns[k].apparel.DestroyAll();
                    foreach (string a in outfits[k])
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(a);
                        if (def == null)
                        {
                            Check(names[k] + ": " + a + " loaded", false, "not loaded (Royalty for the cataphract armour)");
                            continue;
                        }
                        pawns[k].apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns);
            foreach (Pawn p in pawns)
            {
                Hold(p);
                p.Rotation = Rot4.South;
            }
            // Trees out to where the camera stands taken away (past the cleared patch, one stood in front of the row).
            foreach (IntVec3 cell in GenRadial.RadialCellsAround(middle, 14f, true))
            {
                if (cell.InBounds(map))
                {
                    List<Thing> things = cell.GetThingList(map);
                    for (int i = things.Count - 1; i >= 0; i--)
                    {
                        if (things[i] is Plant)
                        {
                            things[i].Destroy();
                        }
                    }
                }
            }
            bool frames = WalkFigures.ArmouredFrames, bulk = WalkFigures.PowerArmourBulk;
            Note("armourBulk " + SettingsMod.Settings.armourBulk.ToString("F2") + " (the bulk ways' size)");
            object[][] ways =
            {
                new object[] { "now", false, false }, new object[] { "bulk", false, true },
                new object[] { "key", true, false }, new object[] { "both", true, true },
            };
            try
            {
                foreach (object[] way in ways)
                {
                    WalkFigures.ArmouredFrames = (bool)way[1];
                    WalkFigures.PowerArmourBulk = (bool)way[2];
                    string w = (string)way[0];
                    for (int drafted = 0; drafted < 2; drafted++)
                    {
                        foreach (Pawn p in pawns)
                        {
                            p.drafter.Drafted = drafted == 1;
                            if (drafted == 0)
                            {
                                Hold(p);
                            }
                            p.Rotation = Rot4.South;
                        }
                        string state = drafted == 1 ? "drafted" : "standing";
                        lookAt = Centre(pawns);
                        yield return Unpaused(pawns[3], () => false, 2.5f);   // (the draw from the holster and back runs on frame time)
                        foreach (Pawn p in pawns)
                        {
                            p.Rotation = Rot4.South;
                        }
                        yield return Ticks(10, "armoured", pawns[3]);
                        for (int k = 0; k < pawns.Length; k++)
                        {
                            Note(w + " " + state + " " + names[k] + ": size " + WalkFigures.SizeOfForTest(pawns[k]).ToString("F3"));
                        }
                        // About IsoRim's play camera: well above, looking down.
                        lookAt = Centre(pawns);
                        lookDistance = 12f;
                        lookHeight = 0.5f;
                        lookPitch = 50f;
                        lookYaw = 0f;
                        oneView = true;
                        yield return Shot(w + "_" + state + "_play");
                        lookDistance = 10f;
                        lookHeight = 0.7f;
                        lookPitch = 8f;
                        yield return Shot(w + "_" + state + "_front");
                        lookYaw = 30f;
                        yield return Shot(w + "_" + state + "_three");
                        oneView = false;
                    }
                    foreach (Pawn p in pawns)
                    {
                        p.drafter.Drafted = false;
                        Hold(p);
                    }
                }
            }
            finally
            {
                WalkFigures.ArmouredFrames = frames;
                WalkFigures.PowerArmourBulk = bulk;
            }
            Note("Look: the four ways side by side (now, bulk, key, both), each standing and drafted: whether the marine and "
                + "cataphract read as heavier than the recon and the plain man; the armour whole over the broader frame, nothing "
                + "of the body through it; the hands still on the charge rifle drafted.");
        }

        // A garment's own frame (Frames.cs): a plain man, and two in a test suit for Apparel_PowerArmor whose frame lengthens
        // the thighs, broadens the shoulders and enlarges the hands (garment_FrameTestSuit.txt, put in
        // <config>/M3AT/M3ATgarments by hand for the run, as the garment kit's frame_test writes it), one with the
        // marine helmet and one bare-headed. Checks the suited ones' shapes have the frame and the plain man's not;
        // pictured standing from the front and side, drafted with a charge rifle, and walking.
        private static IEnumerator OwnFrameTest()
        {
            string[] names = { "plain", "framed_helmet", "framed_bare" };
            string[][] outfits =
            {
                new[] { "Apparel_BasicShirt", "Apparel_Pants" },
                new[] { "Apparel_PowerArmor", "Apparel_PowerArmorHelmet" },
                new[] { "Apparel_PowerArmor" },
            };
            Pawn[] pawns = new Pawn[names.Length];
            Rand.PushState(20261126);
            try
            {
                for (int k = 0; k < pawns.Length; k++)
                {
                    pawns[k] = NewPawn(middle + IntVec3.East * (2 * k - pawns.Length + 1), "Gun_ChargeRifle");
                    pawns[k].gender = Gender.Male;
                    pawns[k].story.bodyType = BodyTypeDefOf.Male;
                    pawns[k].apparel.DestroyAll();
                    foreach (string a in outfits[k])
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(a);
                        pawns[k].apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns);
            foreach (IntVec3 cell in GenRadial.RadialCellsAround(middle, 12f, true))
            {
                if (cell.InBounds(map))
                {
                    List<Thing> things = cell.GetThingList(map);
                    for (int i = things.Count - 1; i >= 0; i--)
                    {
                        if (things[i] is Plant)
                        {
                            things[i].Destroy();
                        }
                    }
                }
            }
            foreach (Pawn p in pawns)
            {
                Hold(p);
                p.Rotation = Rot4.South;
            }
            yield return Ticks(10, "ownframe", pawns[1]);
            lookAt = Centre(pawns);
            lookDistance = 7f;
            lookHeight = 0.7f;
            lookPitch = 8f;
            lookYaw = 0f;
            oneView = true;
            yield return Shot("standing_front");
            // (after a picture: the chibi loads on the first figure drawn)
            for (int k = 0; k < pawns.Length; k++)
            {
                string keys = WalkFigures.ShapeKeysForTest(pawns[k]);
                bool framed = keys.Contains("Frame_");
                Check(names[k] + (k == 0 ? ": no frame" : ": in its suit's frame"), framed == (k > 0), keys);
                Note(names[k] + ": size " + WalkFigures.SizeOfForTest(pawns[k]).ToString("F3") + ", shape " + keys);
            }
            lookYaw = 90f;
            yield return Shot("standing_side");
            lookYaw = 30f;
            lookPitch = 35f;
            yield return Shot("standing_three");
            foreach (Pawn p in pawns)
            {
                p.drafter.Drafted = true;
                p.Rotation = Rot4.South;
            }
            yield return Unpaused(pawns[1], () => false, 2.5f);
            foreach (Pawn p in pawns)
            {
                p.Rotation = Rot4.South;
            }
            yield return Ticks(10, "ownframe_drafted", pawns[1]);
            lookAt = Centre(pawns);
            lookYaw = 0f;
            lookPitch = 8f;
            yield return Shot("drafted_front");
            lookYaw = 60f;
            yield return Shot("drafted_side");
            oneView = false;
            foreach (Pawn p in pawns)
            {
                p.drafter.Drafted = false;
                Job walk = JobMaker.MakeJob(JobDefOf.Goto, p.Position + IntVec3.South * 6);
                walk.playerForced = true;
                p.jobs.StartJob(walk, JobCondition.InterruptForced);
            }
            lookYaw = 70f;
            lookPitch = 12f;
            for (int i = 0; i < 30 && (i == 0 || pawns[1].pather.Moving); i++)
            {
                yield return Ticks(6, "ownframe_walk", pawns[1]);
                lookAt = Centre(pawns);
                if (i == 6 || i == 12)
                {
                    yield return Shot("walk_" + i);
                }
            }
            Note("Look: the framed suits taller in the leg, broader at the shoulder, with bigger hands, the feet on the ground; "
                + "the suit whole over the frame, the helmet and the bare head on the neck; the hands on the rifle drafted; the "
                + "walk's feet not sliding much.");
        }

        private static IEnumerator GrimWorldTest()
        {
            if (DefDatabase<ThingDef>.GetNamedSilentFail("GW_SM_TacticusArmor") == null)
            {
                Check("GrimWorld active", false, "no GW_SM_TacticusArmor: activate GrimWorld 40,000's Angels of Death and the rest");
                yield break;
            }
            // Each outfit: apparel, then what it should be drawn as (WalkFigures.AutoStandIns' answer, any order), or null.
            object[][] outfits =
            {
                new object[] { "plain", new[] { "Apparel_BasicShirt", null, "Apparel_Pants", null }, 1f },
                new object[] { "cadian", new[] { "GW_HOI_Cadian_Fatigues", "stand-in CollarShirt+Pants", "GW_HOI_Cadian_FlakArmor", "stand-in FlakVest",
                    "GW_HOI_Cadian_Helmet", "stand-in SimpleHelmet", "GW_HOI_BattlelineBackpack", "stand-in CE_Backpack",
                    "GW_HOI_CadianCombatWebbing", "stand-in CE_TacVest" }, 1f },
                new object[] { "krieg", new[] { "GW_HOI_DM_KriegUniform", "stand-in CollarShirt+Pants",
                    "GW_HOI_DM_KriegGuardHelmet", "stand-in AdvancedHelmet+GasMask", "GW_HOI_DM_KriegBelt", "stand-in CE_TacVest" }, 1f },
                new object[] { "marine", new[] { "GW_SM_FibroVest", null, "GW_SM_TacticusArmor", "stand-in PowerArmor",
                    "GW_SM_TacticusHelmet_Simple", "stand-in PowerArmorHelmet", "GW_SM_TacticusShoulderPads_TypeA", "stand-in Pauldrons",
                    "GW_SM_TacticusBackpack", "none", "GW_SM_StormShieldA", "stand-in CE_BallisticShield" }, 1.25f },
                new object[] { "scout", new[] { "GW_SM_FibroVest", null, "GW_SM_Scout", "stand-in PowerArmor", "GW_SM_ScoutHelmet_B", "stand-in Gunlink",
                    "GW_SM_ScoutCape", "stand-in Cape", "GW_SM_ScoutShoulderPads_TypeA", "stand-in Pauldrons" }, 1f },
                new object[] { "custodian", new[] { "GW_TotE_CustodesGuardArmor", "stand-in PowerArmor",
                    "GW_TotE_CustodesGuardHelmet", "stand-in PowerArmorHelmet", "GW_TotE_CustodesGuardShoulder", "stand-in Pauldrons" }, 1.25f },
                new object[] { "valdor", new[] { "GW_Rulers_ValdorArmor", "stand-in PowerArmor", "GW_Rulers_ValdorHelmet", "stand-in PowerArmorHelmet",
                    "GW_Rulers_ValdorShoulder", "stand-in Pauldrons" }, 1.4f },
                // After the rest, so the Marine and Valdor keep their places: the Cadian officer's and commissar's gorgets
                // (on GrimWorld's Belt layer, by stands_for), the Tallarn desert goggles alone and with their headwrap, and
                // the Tanith monocular.
                new object[] { "officer", new[] { "GW_HOI_Cadian_Fatigues", "stand-in CollarShirt+Pants", "GW_HOI_Cadian_FlakArmor", "stand-in FlakVest",
                    "GW_HOI_Cadian_OfficerGorget", "stand-in Gorget" }, 1f },
                new object[] { "commissar", new[] { "GW_HOI_Cadian_Fatigues", "stand-in CollarShirt+Pants",
                    "GW_HOI_Cadian_CommissarGorget", "stand-in Gorget" }, 1f },
                new object[] { "tallarn", new[] { "GW_AM_TDR_Goggles", "stand-in Goggles", "Apparel_BasicShirt", null, "Apparel_Pants", null }, 1f },
                new object[] { "tallarnwrap", new[] { "GW_AM_TDR_GogglesHeadwrap", "stand-in ClothMask+Goggles+Headwrap",
                    "Apparel_BasicShirt", null, "Apparel_Pants", null }, 1f },
                new object[] { "tanith", new[] { "GW_HOI_ROR_Tanith1stGoggle", "stand-in CE_SimpleNightVision",
                    "Apparel_BasicShirt", null, "Apparel_Pants", null }, 1f },
            };
            Pawn[] pawns = new Pawn[outfits.Length];
            float[] before = new float[outfits.Length];
            Rand.PushState(20261121);
            try
            {
                for (int k = 0; k < outfits.Length; k++)
                {
                    pawns[k] = NewPawn(middle + IntVec3.East * (2 * k - outfits.Length + 1), null);
                    pawns[k].gender = Gender.Male;
                    pawns[k].story.bodyType = BodyTypeDefOf.Male;
                    pawns[k].apparel.DestroyAll();
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns);
            for (int k = 0; k < pawns.Length; k++)
            {
                Hold(pawns[k]);
            }
            yield return Ticks(5, "grimworld", pawns[3]);
            for (int k = 0; k < outfits.Length; k++)
            {
                before[k] = WalkFigures.SizeOfForTest(pawns[k]);
                string[] worn = (string[])outfits[k][1];
                if (DefDatabase<ThingDef>.GetNamedSilentFail(worn[0]) == null)
                {
                    Note((string)outfits[k][0] + ": no " + worn[0] + " (its mod isn't active: the Death Korps of Krieg are in Dead Men, 1.6 only), left bare");
                    continue;
                }
                for (int i = 0; i + 1 < worn.Length; i += 2)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(worn[i]);
                    if (def == null)
                    {
                        Check((string)outfits[k][0] + ": " + worn[i] + " loaded", false, "not loaded");
                        continue;
                    }
                    pawns[k].apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    if (worn[i + 1] != null)
                    {
                        string got = WalkFigures.AutoStandIns(def);
                        Check((string)outfits[k][0] + ": " + worn[i] + " is " + worn[i + 1], SameGarments(got, worn[i + 1]), got);
                    }
                }
                bool wearing = true;
                for (int i = 0; i + 1 < worn.Length; i += 2)
                {
                    wearing &= pawns[k].apparel.WornApparel.Exists(a => a.def.defName == worn[i]);
                }
                Check((string)outfits[k][0] + ": wears all of it", wearing, string.Join(", ", pawns[k].apparel.WornApparel.ConvertAll(a => a.def.defName)));
                float after = WalkFigures.SizeOfForTest(pawns[k]);
                float want = (float)outfits[k][2];
                Check((string)outfits[k][0] + ": drawn " + want.ToString("0.00") + " of its own size", Mathf.Abs(after / before[k] - want) < 0.01f,
                    (after / before[k]).ToString("F3") + " (" + before[k].ToString("F3") + " to " + after.ToString("F3") + ")");
                Hold(pawns[k]);
            }
            lookDistance = 16f;   // a row of twelve
            lookHeight = 0.9f;
            lookPitch = 12f;
            foreach (float yaw in new[] { 0f, 35f, 90f })
            {
                lookAt = Centre(pawns);
                lookYaw = yaw;
                yield return Ticks(10, "grimworld", pawns[3]);
                yield return Shot("row_" + Mathf.RoundToInt(yaw));
            }
            lookDistance = 3.2f;
            lookHeight = 0.9f;
            lookPitch = 10f;
            for (int k = 0; k < pawns.Length; k++)
            {
                foreach (float yaw in new[] { 20f, 160f })
                {
                    Look(pawns[k], yaw);
                    yield return Ticks(3, "grimworld", pawns[k]);
                    yield return Shot((string)outfits[k][0] + "_" + Mathf.RoundToInt(yaw));
                }
            }
            // The Marine drafted: its storm shield (CE's ballistic shield standing in) out of the back and into the guard,
            // played at normal speed as the draw runs on frame time.
            Pawn marine = pawns[3];
            CloseMessageBoxes();
            marine.drafter.Drafted = true;
            Look(marine, 0f);   // (drawn, so its figure is stepped: off camera it isn't)
            yield return Unpaused(marine, () => false, 2.5f);
            Note("marine's shield: " + WalkFigures.ShieldReport(marine) + "; shieldClip " + WalkFigures.AutoField(marine, "shieldClip") + ", shield " + WalkFigures.AutoField(marine, "shield")
                + ", drafted " + marine.Drafted + ", tick " + Find.TickManager.TicksGame);
            object shieldOut = WalkFigures.AutoField(marine, "shieldOut");
            Check("marine: the storm shield taken into the guard drafted", shieldOut is float f && f >= 0.99f, shieldOut == null ? "null" : shieldOut.ToString());
            foreach (float yaw in new[] { 0f, 50f })
            {
                Look(marine, yaw);
                yield return Ticks(3, "grimworld", marine);
                yield return Shot("marine_drafted_" + Mathf.RoundToInt(yaw));
            }
            marine.drafter.Drafted = false;
            Hold(marine);
            // Ceilings: a roof over the Marine (1.25 of a grown pawn, just over the wall height) and Valdor (1.4).
            Pawn valdor = pawns[6];
            foreach (Pawn p in new[] { marine, valdor })
            {
                foreach (IntVec3 c in GenAdj.CellsAdjacent8Way(p).Concat(new[] { p.Position }))
                {
                    if (c.InBounds(map))
                    {
                        map.roofGrid.SetRoof(c, RoofDefOf.RoofConstructed);
                    }
                }
            }
            Note("wall height " + IsoRim.Api.WallHeight.ToString("F2") + " cells; Marine stands " + (1.25f * WalkFigures.SizeOfForTest(marine)).ToString("F2")
                + ", Valdor " + (1.25f * WalkFigures.SizeOfForTest(valdor)).ToString("F2"));
            yield return Unpaused(marine, () => false, 2f);
            foreach (Pawn p in new[] { marine, valdor })
            {
                // No floor above is drawn over a plain roof (only IsoRimZ's upper floors, viewed, are), so they stand.
                object drop = WalkFigures.AutoField(p, "ceilingDrop");
                Check(p.LabelShort + " stands at full height under a plain roof", p.Position.Roofed(map) && drop is float d && d < 0.01f, drop == null ? "null" : ((float)drop).ToString("F3"));
            }
            lookDistance = 5f;
            lookHeight = 0.8f;
            lookPitch = 6f;
            lookAt = (marine.DrawPos + valdor.DrawPos) * 0.5f;
            lookYaw = 90f;
            yield return Ticks(3, "grimworld", valdor);
            yield return Shot("ceiling_roofed_90");
            foreach (Pawn p in new[] { marine, valdor })
            {
                foreach (IntVec3 c in GenAdj.CellsAdjacent8Way(p).Concat(new[] { p.Position }))
                {
                    if (c.InBounds(map))
                    {
                        map.roofGrid.SetRoof(c, null);
                    }
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: the Marine, Custodian and Valdor bigger and broader with heads of a normal size; the pauldrons over the armour's shoulders; the Krieg gas mask under the helmet; the scout's gunlink and cape; the storm shield in the left fist drafted; the Marine and Valdor crouched and stooped under the roof with Always.");
        }

        private static string Clip(string s, int most)
        {
            return s.Length > most ? s.Substring(0, most) + "..." : s;
        }

        // The same garments in any order: a stand-in pair or set is listed by score, or a stands_for set by the export's order.
        private static bool SameGarments(string got, string want)
        {
            if (got == null || want == null)
            {
                return got == want;
            }
            int a = got.IndexOf(' '), b = want.IndexOf(' ');
            if (a < 0 || b < 0 || got.Substring(0, a) != want.Substring(0, b))
            {
                return got == want;
            }
            List<string> x = new List<string>(got.Substring(a + 1).Split('+')), y = new List<string>(want.Substring(b + 1).Split('+'));
            x.Sort(StringComparer.Ordinal);
            y.Sort(StringComparer.Ordinal);
            return string.Join("+", x) == string.Join("+", y);
        }

        // Old age (Aging.cs): one bald pawn at each age, close on the face and from the side for the stoop, then old with a
        // bad back and a cataract in each eye, and with the agingLooks option off.
        // Every Facial Animation eye type loaded for the pawn's gender (its own, Experimentals', UNAGI's, ... as the running
        // face mods give them), each on a bald pawn with a bionic eye on its left and a cataract on its right: pictured close
        // from the front, then with the gaze forced right, and checked that both irises were found and measured
        // (FaceGaze.IrisOn), so the prosthetic eye and the cataract are fitted to that type's iris and move with it.
        private static IEnumerator EyeTypesTest()
        {
            Rand.PushState(20261120);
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
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 1.2f;
            lookHeight = 1.0f;
            lookPitch = 20f;
            ThingComp eyes = null;
            foreach (ThingComp c in pawn.AllComps)
            {
                if (c.GetType().Name == "EyeballControllerComp")
                {
                    eyes = c;
                }
            }
            if (eyes == null)
            {
                Check("Facial Animation's eyes found", false, "no EyeballControllerComp: is Facial Animation active?");
                yield break;
            }
            Type comp = eyes.GetType();
            while (comp != null && !comp.IsGenericType)
            {
                comp = comp.BaseType;
            }
            Type typeDef = comp.GetGenericArguments()[0];
            IEnumerable all = (IEnumerable)typeof(DefDatabase<>).MakeGenericType(typeDef).GetProperty("AllDefs").GetValue(null);
            PropertyInfo name = eyes.GetType().GetProperty("FaceTypeDefName");
            MethodInfo init = eyes.GetType().GetMethod("InitializeIfNeed");
            MethodInfo dirty = eyes.GetType().GetMethod("SetDirty");
            MethodInfo reload = eyes.GetType().GetMethod("ReloadIfNeed");
            init.Invoke(eyes, null);
            // Each gender in turn, as Experimentals' Dull, Sanpaku and Dragon are a woman's only.
            foreach (Gender gender in new[] { Gender.Male, Gender.Female })
            {
                pawn.gender = gender;
                pawn.story.bodyType = gender == Gender.Male ? BodyTypeDefOf.Male : BodyTypeDefOf.Female;
                reload.Invoke(eyes, null);   // takes the gender change (Facial Animation picks a random type for it)
                List<Def> types = new List<Def>();
                foreach (object o in all)
                {
                    Def d = (Def)o;
                    Gender g = (Gender)Traverse.Create(d).Field("gender").GetValue();
                    string race = (string)Traverse.Create(d).Field("raceName").GetValue();
                    if ((g == Gender.None || g == gender) && (string.IsNullOrEmpty(race) || race == pawn.def.defName))
                    {
                        types.Add(d);
                    }
                }
                Note(types.Count + " eye types for a " + gender + " " + pawn.def.defName);
                for (int k = 0; k < types.Count; k++)
                {
                    Def d = types[k];
                    // Every other type the archotech eye and a blind (not cataract) eye, so each of the four looks is seen.
                    string[][] adds = k % 2 == 0
                        ? new[] { new[] { "BionicEye", "L" }, new[] { "Cataract", "R" } }
                        : new[] { new[] { "ArchotechEye", "L" }, new[] { "Blindness", "R" } };
                    pawn.health.RemoveAllHediffs();
                    foreach (string[] added in adds)
                    {
                        HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(added[0]);
                        BodyPartRecord part = pawn.RaceProps.body.AllParts.Find(p => p.def.defName == "Eye" && WalkFigures.SideOf(p) == added[1]);
                        if (def != null && part != null)
                        {
                            pawn.health.AddHediff(def, part);
                        }
                        else
                        {
                            Note("no " + added[0] + " or no " + added[1] + " eye");
                        }
                    }
                    name.SetValue(eyes, d.defName);
                    dirty.Invoke(eyes, null);
                    reload.Invoke(eyes, null);
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    yield return Ticks(3, "eyetypes", pawn);
                    string mask = (string)Traverse.Create(d).Field("altMaskPath").GetValue();
                    string shot = "eye_" + gender + "_" + d.defName + "_" + (k % 2 == 0 ? "bionic_cataract" : "archotech_blind");
                    yield return Shot(shot);
                    FaceLayers.TestGaze = new Vector3(0.015f, 0f, 0f);
                    yield return Ticks(2, "eyetypes", pawn);
                    yield return Shot(shot + "_look_right");
                    FaceLayers.TestGaze = Vector3.zero;
                    string irises = FaceLayers.IrisReport();
                    Note(gender + " " + d.defName + " (" + d.modContentPack?.Name + ", " + (string.IsNullOrEmpty(mask) ? "one Basic layer" : "L/R layers") + "): " + irises);
                    Check(gender + " " + d.defName + ": both irises measured", irises.Contains(" left ") && irises.Contains(" right ") && !irises.Contains("not fitted"), irises);
                }
            }
            // Age's haze on the eyes (Aging.cs HazeOf), on the last type with no eye hediffs: none at 55, faint by 65, most at 85.
            pawn.health.RemoveAllHediffs();
            int lastHaze = -1;
            foreach (float age in new[] { 55f, 65f, 72f, 85f })
            {
                pawn.ageTracker.AgeBiologicalTicks = (long)(age * GenDate.TicksPerYear);
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(3, "eyetypes", pawn);
                string seen = WalkFigures.AutoAging(pawn);
                int at = seen.IndexOf("eye haze ", StringComparison.Ordinal);
                int haze = at < 0 ? -1 : seen[at + 9] - '0';
                Note((int)age + ": " + seen);
                Check((int)age + (age < 60f ? ": no haze on the eyes" : ": haze no fainter than younger"), age < 60f ? haze == 0 : haze >= lastHaze && haze > 0, seen);
                lastHaze = haze;
                yield return Shot("haze_" + (int)age);
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
        }

        private static IEnumerator AgingTest()
        {
            Rand.PushState(20261120);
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
            // A mohawk, so the face stays clear and the hair's colour shows on the scalp and the crest.
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Mohawk") ?? DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            pawn.style.beardDef = BeardDefOf.NoBeard;
            pawn.health.RemoveAllHediffs();
            Hold(pawn);
            Look(pawn, 0f);
            yield return Ticks(5, "aging", pawn);
            yield return WaitReal(4f);   // the mohawk built (drawn bald until then)
            // Dark hair, drawn greyer by age alone (GreyingHair.cs).
            pawn.story.HairColor = new Color(0.2f, 0.12f, 0.08f);   // not a game colour: greys, as another mod's natural shade would
            float lastGrey = -1f;
            int lastLevel = -1;
            float[] ages = { 25f, 40f, 52f, 62f, 85f };
            for (int i = 0; i < ages.Length; i++)
            {
                pawn.ageTracker.AgeBiologicalTicks = (long)(ages[i] * GenDate.TicksPerYear);
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(5, "aging", pawn);
                string seen = WalkFigures.AutoAging(pawn);
                Note((int)ages[i] + ": " + seen);
                int at = seen.IndexOf("wrinkles age", StringComparison.Ordinal);
                int level = at < 0 ? 0 : seen[at + 12] - '0';
                Check((int)ages[i] + (ages[i] < 45f ? ": no wrinkles" : ": wrinkles no fainter than younger"), ages[i] < 45f ? level == 0 : level >= lastLevel && level > 0, seen);
                lastLevel = level;
                string grey = WalkFigures.AutoGrey(pawn);
                float g = float.Parse(grey.Substring(5, 4), System.Globalization.CultureInfo.InvariantCulture);
                Note((int)ages[i] + ": " + grey);
                Check((int)ages[i] + ": hair no less grey than younger", g >= lastGrey, grey);
                lastGrey = g;
                foreach (string shot in AgingShots(pawn, ((int)ages[i]).ToString()))
                {
                    yield return Shot(shot);
                }
            }
            foreach (string disease in new[] { "BadBack", "Cataract" })
            {
                HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(disease);
                if (def == null)
                {
                    Note("no " + disease);
                    continue;
                }
                if (disease == "Cataract")
                {
                    foreach (BodyPartRecord part in pawn.RaceProps.body.AllParts)
                    {
                        if (part.def.defName == "Eye")
                        {
                            pawn.health.AddHediff(def, part);
                        }
                    }
                }
                else
                {
                    pawn.health.AddHediff(def, pawn.RaceProps.body.AllParts.Find(p => p.def.defName == "Spine"));
                }
            }
            Check("85: hair grey", lastGrey > 0.95f, WalkFigures.AutoGrey(pawn));
            // Dyed at 85 in a styling station colour (the first of the palette that isn't a natural one): shown as chosen.
            ColorDef dye = DefDatabase<ColorDef>.AllDefsListForReading.Find(d => d.defName == "Structure_Blue") ?? DefDatabase<ColorDef>.AllDefsListForReading.Find(d => d.colorType == ColorType.Ideo);
            pawn.style.nextHairColor = dye != null ? dye.color : new Color(0.6f, 0.1f, 0.5f);
            pawn.style.FinalizeHairColor();
            Note("dyed " + (dye != null ? dye.defName : "(none found)"));
            yield return Ticks(3, "aging", pawn);
            string dyed = WalkFigures.AutoGrey(pawn);
            Check("dyed at 85: shown as dyed", dyed.StartsWith("grey 0.00", StringComparison.Ordinal), dyed);
            foreach (string shot in AgingShots(pawn, "85_dyed"))
            {
                yield return Shot(shot);
            }
            pawn.story.HairColor = PawnHairColors.DarkBrown;   // a natural colour that is also in the palette (Burnt Umber): greyed by age
            pawn.ageTracker.AgeBiologicalTicks = (long)(70f * GenDate.TicksPerYear);
            yield return Ticks(5, "aging", pawn);
            string sick = WalkFigures.AutoAging(pawn);
            Note("70, bad back and cataracts: " + sick);
            string undyed = WalkFigures.AutoGrey(pawn);
            Check("70, a natural colour again: greyed by age", !undyed.StartsWith("grey 0.00", StringComparison.Ordinal), undyed);
            foreach (string shot in AgingShots(pawn, "70_sick"))
            {
                yield return Shot(shot);
            }
            if (SettingsMod.Settings != null)
            {
                SettingsMod.Settings.agingLooks = false;
                yield return Ticks(5, "aging", pawn);
                string off = WalkFigures.AutoAging(pawn);
                Check("option off: nothing shown", off.Contains("wrinkles none,") && off.Contains("stoop 0.0"), off);
                foreach (string shot in AgingShots(pawn, "70_off"))
                {
                    yield return Shot(shot);
                }
                SettingsMod.Settings.agingLooks = true;
            }
        }

        // Pictures for a devlog: one dressed pawn with its own hair (dark brown, so the greying shows) at each of several
        // ages, a three-quarter view of the whole figure and the face close, the same spot and light each time.
        private static IEnumerator AgingStripTest(string hairName, float faceYaw, float facePitch)
        {
            Rand.PushState(20261120);
            Pawn pawn;
            try
            {
                pawn = NewPawn(middle, null);
            }
            finally
            {
                Rand.PopState();
            }
            pawn.health.RemoveAllHediffs();
            HairDef hair = DefDatabase<HairDef>.GetNamedSilentFail(hairName);
            if (hair != null)
            {
                pawn.story.hairDef = hair;
            }
            pawn.style.beardDef = BeardDefOf.NoBeard;
            pawn.story.HairColor = PawnHairColors.DarkBrown;
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            Note("hair " + pawn.story.hairDef.defName + ", " + pawn.gender + ", " + pawn.story.bodyType.defName);
            yield return Ticks(5, "agingstrip", pawn);
            yield return WaitReal(5f);   // the hairstyle built
            foreach (float age in new[] { 20f, 45f, 55f, 62f, 70f, 85f })
            {
                pawn.ageTracker.AgeBiologicalTicks = (long)(age * GenDate.TicksPerYear);
                yield return Ticks(5, "agingstrip", pawn);
                Note((int)age + ": " + WalkFigures.AutoAging(pawn) + "; " + WalkFigures.AutoGrey(pawn));
                lookYaw = -35f;
                lookDistance = 2.6f;
                lookHeight = 0.62f;
                lookPitch = 10f;
                yield return Shot("body_" + (int)age);
                lookYaw = faceYaw;
                lookDistance = 1.4f;
                lookHeight = 1.0f;
                lookPitch = facePitch;
                yield return Shot("face_" + (int)age);
            }
            lookYaw = 0f;
            lookPitch = LookPitch;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }

        // Each shot's name for one age, setting the camera before each: the face close, then the whole figure from the side.
        private static IEnumerable<string> AgingShots(Pawn pawn, string name)
        {
            lookYaw = 0f;
            lookDistance = 1.2f;
            lookHeight = 0.85f;   // the eyes of a stooped figure too
            lookPitch = 5f;
            yield return name + "_face";
            lookYaw = 90f;
            lookDistance = 2.4f;
            lookHeight = 0.6f;
            lookPitch = 8f;
            yield return name + "_side";
            lookYaw = 0f;
            lookPitch = LookPitch;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }

        // Burns drawn on the skin (Wounds.cs, the sheet's burn row): a bare colonist burnt on the face, neck, chest, an
        // arm, a hand and a leg, fresh, then tended (clean bandages), then scarred (the scar filter); then fresh again in
        // a shirt and trousers (burns are marked onClothes, so laid on the cloth that follows the skin too), then with a flak
        // vest over them (the middle layer carries them too), in tribalwear (its loose skirt stays clean) and in a parka (the
        // shell carries none).
        private static IEnumerator BurnsTest()
        {
            Rand.PushState(20261204);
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
            pawn.health.RemoveAllHediffs();
            HoldOthersAway(pawn);
            Hold(pawn);
            HediffDef burn = DefDatabase<HediffDef>.GetNamed("Burn");
            // Part, side ("" for either), severity.
            (string part, string side, float severity)[] burns =
            {
                ("Head", "", 3f), ("Neck", "", 2.5f), ("Torso", "", 5f), ("Shoulder", "L", 3.5f), ("Arm", "R", 3f),
                ("Hand", "L", 2f), ("Leg", "R", 4.5f), ("Leg", "L", 2.5f),   // (twice these put it in pain shock, lying down)
            };
            List<Hediff_Injury> added = new List<Hediff_Injury>();
            foreach (var b in burns)
            {
                BodyPartRecord part = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == b.part && (b.side == "" || WalkFigures.SideOf(p) == b.side));
                if (part == null)
                {
                    Note("no " + b.side + " " + b.part);
                    continue;
                }
                Hediff_Injury injury = (Hediff_Injury)HediffMaker.MakeHediff(burn, pawn, part);
                injury.Severity = b.severity;
                pawn.health.AddHediff(injury);
                added.Add(injury);
            }
            Check("burns: all added", added.Count == burns.Length && pawn.health.hediffSet.hediffs.Count(h => h.def == burn) == burns.Length,
                pawn.health.hediffSet.hediffs.Count(h => h.def == burn) + " of " + burns.Length + " on the pawn");
            Check("burns: wounds shown", WalkFigures.VisibleWounds, "visibleWounds off in the settings");
            Look(pawn, 0f);
            lookDistance = 2.2f;
            lookHeight = 0.7f;
            Dictionary<string, string[]> outfits = new Dictionary<string, string[]>
            {
                { "dressed", new[] { "Apparel_Pants", "Apparel_BasicShirt" } },
                { "vest", new[] { "Apparel_Pants", "Apparel_BasicShirt", "Apparel_FlakVest" } },
                { "tribal", new[] { "Apparel_TribalA" } },
                { "parka", new[] { "Apparel_Pants", "Apparel_BasicShirt", "Apparel_Parka" } },
            };
            foreach (string stage in new[] { "fresh", "tended", "scarred", "dressed", "vest", "tribal", "parka" })
            {
                if (stage == "tended")
                {
                    foreach (Hediff_Injury injury in added)
                    {
                        injury.Tended(0.6f, 0.6f);
                    }
                }
                else if (stage == "scarred")
                {
                    foreach (Hediff_Injury injury in added)
                    {
                        HediffComp_GetsPermanent permanent = injury.TryGetComp<HediffComp_GetsPermanent>();
                        if (permanent != null)
                        {
                            permanent.IsPermanent = true;
                        }
                    }
                    Check("burns: can scar", added.All(i => i.IsPermanent()), added.Count(i => i.IsPermanent()) + " of " + added.Count + " permanent");
                }
                else if (stage == "dressed")
                {
                    pawn.health.RemoveAllHediffs();
                    added.Clear();
                    foreach (var b in burns)
                    {
                        BodyPartRecord part = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == b.part && (b.side == "" || WalkFigures.SideOf(p) == b.side));
                        if (part != null)
                        {
                            Hediff_Injury injury = (Hediff_Injury)HediffMaker.MakeHediff(burn, pawn, part);
                            injury.Severity = b.severity;
                            pawn.health.AddHediff(injury);
                        }
                    }
                }
                if (outfits.ContainsKey(stage))
                {
                    pawn.apparel.DestroyAll();
                    foreach (string worn in outfits[stage])
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(worn);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                        }
                    }
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(3, "burns", pawn);
                Check("burns: standing " + stage, !pawn.Downed, "downed: " + pawn.health.hediffSet.PainTotal.ToString("F2") + " pain");
                lookDistance = 2.2f;
                lookHeight = 0.7f;
                lookPitch = LookPitch;
                foreach (float yaw in new[] { 0f, 90f, 180f, 270f })
                {
                    lookYaw = yaw;
                    yield return Shot("burns_" + stage + "_" + (int)yaw);
                }
                lookYaw = 0f;
                lookDistance = 1.2f;
                lookHeight = 1.0f;
                lookPitch = 20f;
                yield return Shot("burns_" + stage + "_face");
            }
            // One at a time, bigger (one alone is no pain shock), bald so a burn on the head isn't under the hair: which part
            // each mark above is, and whether any is lost.
            pawn.apparel.DestroyAll();
            HairDef hair = pawn.story.hairDef;
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? hair;
            foreach (var b in burns)
            {
                pawn.health.RemoveAllHediffs();
                BodyPartRecord part = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == b.part && (b.side == "" || WalkFigures.SideOf(p) == b.side));
                if (part == null)
                {
                    continue;
                }
                Hediff_Injury injury = (Hediff_Injury)HediffMaker.MakeHediff(burn, pawn, part);
                injury.Severity = b.severity * 2.5f;
                pawn.health.AddHediff(injury);
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(3, "burns", pawn);
                lookDistance = 1.8f;
                lookHeight = 0.75f;
                lookPitch = 15f;
                foreach (float yaw in new[] { 0f, 180f })
                {
                    lookYaw = yaw;
                    yield return Shot("burns_only_" + b.part + b.side + "_" + (int)yaw);
                }
            }
            lookYaw = 0f;
            pawn.story.hairDef = hair;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: burns_only_<part>_* one burn each, on that part, bald; burns_fresh_* dark scorched patches on the face, neck, chest, left shoulder, right arm, left hand and both legs, none floating or cut off; "
                + "burns_tended_* clean white bandages over each; burns_scarred_* pale scar marks in the skin's colour; burns_dressed_* the burns on the shirt and trousers where they cover them, the face and hand bare; "
                + "burns_vest_* the chest burn on the flak vest; burns_tribal_* burns on the tribalwear's body, its skirt clean; burns_parka_* none on the parka.");
        }

        // Wound sizes (Wounds.TestScale): a colonist with a fight's usual spread of injuries (a gunshot, a cut, a stab, a
        // scratch, a bruise and a burn, at the damage each usually does), bare and then in a shirt and trousers, each at
        // three sizes, from close and from two play-like distances.
        // Wounds and blood on the clothes (SkinnedWounds.cs, SkinOf and LooseSkinOf): bleeding gunshots on the chest and
        // left thigh, a cut on the right thigh and a stab on the left arm, bare, then in a shirt and trousers, with a jacket,
        // a duster (its open skirt over the trousers: blood on both where each lies over the spot), power armour (the
        // wounds stay off it, the blood goes on) and a parka (built too far off the body for wounds; blood only).
        private static IEnumerator ClothWoundsTest()
        {
            Rand.PushState(20261204);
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
            pawn.health.RemoveAllHediffs();
            HoldOthersAway(pawn);
            Hold(pawn);
            (string hurt, string part, string side, float severity)[] injuries =
            {
                ("Gunshot", "Torso", "", 8f), ("Gunshot", "Leg", "L", 6f), ("Cut", "Leg", "R", 6f), ("Stab", "Arm", "L", 5f),
            };
            foreach (var w in injuries)
            {
                BodyPartRecord part = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == w.part && (w.side == "" || WalkFigures.SideOf(p) == w.side));
                HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(w.hurt);
                if (part == null || def == null)
                {
                    Note("no " + w.hurt + " or " + w.side + " " + w.part);
                    continue;
                }
                Hediff_Injury injury = (Hediff_Injury)HediffMaker.MakeHediff(def, pawn, part);
                injury.Severity = w.severity;
                pawn.health.AddHediff(injury);
            }
            Check("clothwounds: bleeding", pawn.health.hediffSet.hediffs.Count(h => h is Hediff_Injury i && i.Bleeding) == injuries.Length,
                pawn.health.hediffSet.hediffs.Count(h => h is Hediff_Injury i && i.Bleeding) + " of " + injuries.Length + " bleeding");
            (string name, string[] worn)[] outfits =
            {
                ("bare", new string[0]),
                ("shirt", new[] { "Apparel_Pants", "Apparel_BasicShirt" }),
                ("jacket", new[] { "Apparel_Pants", "Apparel_BasicShirt", "Apparel_Jacket" }),
                ("duster", new[] { "Apparel_Pants", "Apparel_BasicShirt", "Apparel_Duster" }),
                ("powerarmor", new[] { "Apparel_PowerArmor" }),
                ("parka", new[] { "Apparel_Pants", "Apparel_BasicShirt", "Apparel_Parka" }),
            };
            Look(pawn, 0f);
            foreach (var outfit in outfits)
            {
                pawn.apparel.DestroyAll();
                foreach (string worn in outfit.worn)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(worn);
                    if (def != null)
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                    }
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(3, "clothwounds", pawn);
                Check("clothwounds: standing " + outfit.name, !pawn.Downed, "downed: " + pawn.health.hediffSet.PainTotal.ToString("F2") + " pain");
                lookDistance = 2.2f;
                lookHeight = 0.7f;
                lookPitch = LookPitch;
                foreach (float yaw in new[] { 0f, 45f, 180f })
                {
                    lookYaw = yaw;
                    yield return Shot("clothwounds_" + outfit.name + "_" + (int)yaw);
                }
            }
            lookYaw = 0f;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: clothwounds_<outfit>_*: wounds with blood under them on the chest, both thighs and the left arm; on the shirt, trousers, jacket and the duster's top; "
                + "blood alone (no wound) on the duster's skirt where it hangs over a thigh and on the power armour and parka; nothing floating off the cloth.");
        }

        private static IEnumerator WoundSizeTest()
        {
            Rand.PushState(20261204);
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
            pawn.health.RemoveAllHediffs();
            HoldOthersAway(pawn);
            Hold(pawn);
            (string hurt, string part, string side, float severity)[] injuries =
            {
                ("Gunshot", "Torso", "", 10f), ("Cut", "Arm", "L", 6f), ("Stab", "Leg", "R", 8f), ("Scratch", "Leg", "L", 4f),
                ("Bruise", "Head", "", 5f), ("Burn", "Shoulder", "R", 4f), ("Burn", "Torso", "", 3f),
            };
            foreach (var w in injuries)
            {
                BodyPartRecord part = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == w.part && (w.side == "" || WalkFigures.SideOf(p) == w.side));
                HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(w.hurt);
                if (part == null || def == null)
                {
                    Note("no " + w.hurt + " or " + w.side + " " + w.part);
                    continue;
                }
                Hediff_Injury injury = (Hediff_Injury)HediffMaker.MakeHediff(def, pawn, part);
                injury.Severity = w.severity;
                pawn.health.AddHediff(injury);
            }
            foreach (bool dressed in new[] { false, true })
            {
                if (dressed)
                {
                    foreach (string worn in new[] { "Apparel_Pants", "Apparel_BasicShirt" })
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(worn);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                        }
                    }
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                }
                foreach (float scale in new[] { 1f, 1.4f, 1.8f })
                {
                    Wounds.TestScale = scale;
                    yield return Ticks(3, "woundsize", pawn);
                    Check("woundsize: standing", !pawn.Downed, pawn.health.hediffSet.PainTotal.ToString("F2") + " pain");
                    string name = (dressed ? "dressed" : "bare") + "_x" + Mathf.RoundToInt(scale * 10);
                    Look(pawn, 0f);
                    foreach (var (tag, distance, pitch, height) in new[] { ("close", 2.2f, 15f, 0.7f), ("play6", 6f, 45f, 0.5f), ("play12", 12f, 50f, 0.5f) })
                    {
                        lookDistance = distance;
                        lookPitch = pitch;
                        lookHeight = height;
                        yield return Shot("woundsize_" + name + "_" + tag);
                    }
                }
            }
            Wounds.TestScale = 1f;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: at which size (x10, x14, x18) the wounds read at play6 and play12 without swamping the figure at close.");
        }

        // The same wounds at rising severities, to judge how their size grows with damage (Wounds' Span, clamped to
        // LeastSize and MostSize: under about 3.6 damage all are the least, past 22.5 all the most). A painstopper keeps
        // the pawn standing however bad they are; each severity is kept under its part's health so none is destroyed.
        private static IEnumerator WoundStepsTest()
        {
            Rand.PushState(20261204);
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
            HoldOthersAway(pawn);
            Hold(pawn);
            (string hurt, string part, string side)[] injuries =
            {
                ("Gunshot", "Torso", ""), ("Cut", "Arm", "L"), ("Stab", "Leg", "R"), ("Scratch", "Leg", "L"),
                ("Bruise", "Head", ""), ("Burn", "Shoulder", "R"),
            };
            // Made once and only their severity changed after, so each keeps its spot (seeded by its load ID) at every step.
            pawn.health.RemoveAllHediffs();
            HediffDef stopper = DefDatabase<HediffDef>.GetNamedSilentFail("Painstopper");
            BodyPartRecord brain = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == "Brain");
            if (stopper != null && brain != null)
            {
                pawn.health.AddHediff(stopper, brain);
            }
            List<Hediff_Injury> made = new List<Hediff_Injury>();
            foreach (var w in injuries)
            {
                BodyPartRecord part = pawn.RaceProps.body.AllParts.FirstOrDefault(p => p.def.defName == w.part && (w.side == "" || WalkFigures.SideOf(p) == w.side));
                HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(w.hurt);
                if (part == null || def == null)
                {
                    Note("no " + w.hurt + " or " + w.side + " " + w.part);
                    continue;
                }
                Hediff_Injury injury = (Hediff_Injury)HediffMaker.MakeHediff(def, pawn, part);
                injury.Severity = 2f;
                pawn.health.AddHediff(injury);
                made.Add(injury);
            }
            foreach (float severity in new[] { 2f, 4f, 7f, 10f, 15f, 24f })
            {
                foreach (Hediff_Injury injury in made)
                {
                    injury.Severity = Mathf.Min(severity, injury.Part.def.GetMaxHealth(pawn) - 1f);
                }
                pawn.health.hediffSet.DirtyCache();
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(3, "woundsteps", pawn);
                string name = "s" + Mathf.RoundToInt(severity).ToString("00");
                Check("woundsteps: standing at " + name, !pawn.Downed && !pawn.Dead, pawn.health.hediffSet.PainTotal.ToString("F2") + " pain");
                Look(pawn, 0f);
                foreach (var (tag, distance, pitch, height, yaw) in new[] { ("close", 2.2f, 15f, 0.7f, 0f), ("close_back", 2.2f, 15f, 0.7f, 180f), ("play6", 6f, 45f, 0.5f, 0f), ("play12", 12f, 50f, 0.5f, 0f) })
                {
                    lookDistance = distance;
                    lookPitch = pitch;
                    lookHeight = height;
                    lookYaw = yaw;
                    yield return Shot("woundsteps_" + name + "_" + tag);
                }
            }
            lookYaw = 0f;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            Note("Look: woundsteps_s<damage>_*: a gunshot (chest), cut (left arm), stab (right leg), scratch (left leg), bruise (head) and burn (right shoulder) "
                + "at 2, 4, 7, 10, 15 and 24 damage (head capped at 24); sizes run from the least (0.6 of Span, to about 3.6) to the most (1.5, from 22.5).");
        }

        private static IEnumerator ProstheticsTest()
        {
            Rand.PushState(20261112);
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
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 2.2f;
            lookHeight = 0.7f;
            // Each set: its name, then added part, body part, side.
            string[][] sets =
            {
                new[] { "wood", "PegLeg", "Leg", "left", "WoodenHand", "Hand", "right", "WoodenFoot", "Foot", "right" },
                new[] { "simple", "SimpleProstheticLeg", "Leg", "left", "SimpleProstheticArm", "Shoulder", "right" },
                new[] { "bionic", "BionicLeg", "Leg", "right", "BionicArm", "Shoulder", "left", "PowerClaw", "Hand", "right", "BionicEye", "Eye", "left" },
                new[] { "archotech", "ArchotechLeg", "Leg", "left", "ArchotechLeg", "Leg", "right", "ArchotechArm", "Shoulder", "left", "ArchotechArm", "Shoulder", "right", "ArchotechEye", "Eye", "right" },
            };
            foreach (string[] set in sets)
            {
                pawn.health.RemoveAllHediffs();
                int wanted = 0;
                for (int i = 1; i + 2 < set.Length; i += 3)
                {
                    HediffDef def = DefDatabase<HediffDef>.GetNamedSilentFail(set[i]);
                    BodyPartRecord part = null;
                    foreach (BodyPartRecord p in pawn.RaceProps.body.AllParts)
                    {
                        if (p.def.defName == set[i + 1] && WalkFigures.SideOf(p) == (set[i + 2] == "left" ? "L" : "R"))
                        {
                            part = p;
                            break;
                        }
                    }
                    if (def == null || part == null)
                    {
                        Note(set[0] + ": no " + set[i] + " or no " + set[i + 2] + " " + set[i + 1]);
                        continue;
                    }
                    pawn.health.AddHediff(def, part);
                    wanted++;
                }
                yield return Ticks(5, "prosthetics", pawn);
                string limbs = WalkFigures.AutoLimbs(pawn);
                int found = 0;
                foreach (char c in limbs)
                {
                    found += c != '0' ? 1 : 0;
                }
                bool eyed = set[0] == "bionic" || set[0] == "archotech";
                if (eyed || set[0] == "wood")
                {
                    found += eyed ? 1 : 0;   // its eye, which is not a limb: seen in the face shots
                    Look(pawn, 0f);
                    HairDef hair = pawn.story.hairDef;
                    pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? hair;   // so it hides neither eye
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    yield return Ticks(2, "prosthetics", pawn);
                    lookDistance = 1.2f;
                    lookHeight = 1.0f;
                    lookPitch = 20f;
                    yield return Shot(set[0] + "_eye");
                    // Facial Animation's gaze (FaceGaze.cs), forced well past its own: right (x), then up (z), in its units.
                    foreach (KeyValuePair<string, Vector3> gaze in new[] { new KeyValuePair<string, Vector3>("right", new Vector3(0.015f, 0f, 0f)), new KeyValuePair<string, Vector3>("up", new Vector3(0f, 0f, 0.015f)) })
                    {
                        FaceLayers.TestGaze = gaze.Value;
                        yield return Ticks(2, "prosthetics", pawn);
                        yield return Shot(set[0] + "_eye_look_" + gaze.Key);
                    }
                    FaceLayers.TestGaze = Vector3.zero;
                    Note(set[0] + " irises: " + FaceLayers.IrisReport());
                    if (eyed && SettingsMod.Settings != null)
                    {
                        SettingsMod.Settings.prostheticEyes = false;
                        yield return Ticks(3, "prosthetics", pawn);
                        yield return Shot(set[0] + "_eye_off");
                        SettingsMod.Settings.prostheticEyes = true;
                    }
                    pawn.story.hairDef = hair;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    lookDistance = 2.2f;
                    lookHeight = 0.7f;
                    lookPitch = LookPitch;
                }
                Check(set[0] + ": every added part has a look", found == wanted, limbs + ", " + wanted + " parts added");
                string hurt = WalkFigures.AutoHurt(pawn);
                Check(set[0] + ": no hurt place held", hurt.StartsWith("hold 0.00", StringComparison.Ordinal), hurt);
                // A limp only where one leg works worse than the other: the peg, and a simple leg beside a natural one.
                bool limps = set[0] == "wood" || set[0] == "simple";
                Check(set[0] + (limps ? ": limps" : ": walks evenly"), hurt.Contains(", limp 0.00") != limps, hurt);
                foreach (float yaw in new[] { 0f, 180f })
                {
                    lookYaw = yaw;
                    yield return Shot(set[0] + "_" + (int)yaw);
                }
                lookYaw = 0f;
                if (set[0] == "wood" || set[0] == "simple")
                {
                    // Dressed: what a trouser leg or sleeve does over a peg or a pylon.
                    foreach (string worn in new[] { "Apparel_Pants", "Apparel_BasicShirt" })
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(worn);
                        if (def != null)
                        {
                            pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                        }
                    }
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    yield return Ticks(3, "prosthetics", pawn);
                    foreach (float yaw in new[] { 0f, 180f })
                    {
                        lookYaw = yaw;
                        yield return Shot(set[0] + "_dressed_" + (int)yaw);
                    }
                    lookYaw = 0f;
                    pawn.apparel.DestroyAll();
                }
                if (set[0] == "archotech" && SettingsMod.Settings != null)
                {
                    SettingsMod.Settings.archotechProsthetics = false;
                    yield return Ticks(3, "prosthetics", pawn);
                    Check("archotech off: drawn as flesh", WalkFigures.AutoLimbs(pawn) == "00000000", WalkFigures.AutoLimbs(pawn));
                    yield return Shot("archotech_off");
                    SettingsMod.Settings.archotechProsthetics = true;
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: in the _eye_look_right shots both irises (and a prosthetic one) moved to the picture's right, in _eye_look_up up, within the eye's white; ");
            Note("Look: the bionic eye (the pawn's left) dark steel with a cyan iris, the archotech eye (its right) olive with a yellow iris; both blink with the lids. Then wood brown, simple a beige socket and foot or hand on a thin steel pylon, bionic dark blue metal with panel seams and cyan lights, archotech pale olive with yellow circuit traces and inset panels, each with darker joints; the peg leg a thin peg reaching the ground.");
        }

        private static IEnumerator SlicecapTest()
        {
            ThingDef cap = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_Slicecap");
            if (cap == null)
            {
                Check("slicecap", false, "no Apparel_Slicecap (Ideology off?)");
                yield break;
            }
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
            }
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 1.6f;
            lookHeight = 1.0f;
            foreach (string style in new[] { "Bob", "Afro", "Spikes", "FancyBun" })
            {
                HairDef hair = DefDatabase<HairDef>.GetNamedSilentFail(style);
                if (hair == null || pawn.story == null)
                {
                    continue;
                }
                pawn.apparel.DestroyAll();
                pawn.story.hairDef = hair;
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                lookPitch = 30f;
                lookYaw = 0f;
                yield return WaitReal(4f);   // its hair built
                yield return Shot(style + "_bare");
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(cap, GenStuff.DefaultStuffFor(cap)));
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(5, "slicecap", pawn);
                foreach (float yaw in new[] { 0f, 180f })
                {
                    lookYaw = yaw;
                    yield return Shot(style + "_cap_" + (int)yaw);
                }
                lookPitch = 70f;
                lookYaw = 0f;
                yield return Shot(style + "_cap_above");
                string over = WalkFigures.AutoOverHair(cap, hair);
                Check(style + ": the cap clears the hair, the hair whole", over != null && over.StartsWith("ok"), over ?? "no garment");
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            string far = WalkFigures.AutoFarHides(cap, 0.06f);
            Check("slicecap hides only body triangles it is near", far != null && far.StartsWith("0 "), far ?? "no garment for it");
            Note("Look: no scalp showing round the cap (cap_0, cap_180, cap_above), the cap lying on the hair, not floating far off it.");
        }

        // Every hat that tucks the hair under it (hide_hair tuck), worn in turn by one pawn with hair, the same pawn each run
        // (a fixed seed), so a run with M3AT_LEGACY_HATS=1 (the rims and scalp hiding before the slicecap's fix) can be
        // compared picture by picture with one without. The report gives each hat's rim both ways and what it hides.
        // Garments whose image is another's (the exporter writes one file for images of the same pixels, as the make
        // scripts copy the base garment's): each pair worn in turn on one pawn, checking each garment's texture loaded
        // from the file its texture line names and that the two of a pair hold the one texture, pictured front and back.
        private static IEnumerator GarmentTexTest()
        {
            string[][] pairs =
            {
                new[] { "Apparel_CollarShirt", "Apparel_ShirtRuffle" },
                new[] { "Apparel_ArmorRecon", "Apparel_ArmorLocust", "Apparel_MechlordSuit" },
                new[] { "Apparel_PowerArmor", "Apparel_ArmorMarineGrenadier" },
                new[] { "Apparel_ArmorCataphract", "Apparel_ArmorCataphractPhoenix" },
                new[] { "Apparel_ArmorHelmetMechCommander", "Apparel_ArmorHelmetMechlordHelmet" },
                new[] { "Apparel_Gunlink", "Apparel_AirwireHeadset" },
                new[] { "Apparel_CultistMask", "Apparel_CeremonialCultistMask" },
                new[] { "CE_Apparel_SimpleNightVision", "CE_Apparel_AdvancedNightVision" },
                new[] { "CE_Apparel_MeleeShield", "CE_Apparel_BallisticShield" },
            };
            Rand.PushState(20261117);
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
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 2.2f;
            yield return WaitReal(3f);
            foreach (string[] pair in pairs)
            {
                List<string> files = new List<string>();
                foreach (string name in pair)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def == null)
                    {
                        Note(name + ": not loaded, skipped.");
                        continue;
                    }
                    pawn.apparel.DestroyAll();
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    yield return Ticks(5, "garmenttex", pawn);
                    string tex = WalkFigures.AutoGarmentTexture(def);
                    Note(name + ": " + tex);
                    Check(name + ": its garment's texture loaded", tex != null && !tex.StartsWith("none") && !tex.StartsWith("no "), tex);
                    files.Add(tex);
                    lookYaw = 0f;
                    yield return Shot(name + "_front");
                    lookYaw = 180f;
                    yield return Shot(name + "_back");
                }
                if (files.Count > 1)
                {
                    Check(pair[0] + " and the rest share one texture", files.TrueForAll(f => f == files[0]), string.Join(", ", files));
                }
            }
            lookDistance = LookDistance;
            lookYaw = 0f;
        }

        // Armour on thick soles (SoleOf): a plain pawn beside one in each of the cataphract, marine and recon armour, standing
        // and then walking, checking each armoured one is drawn its garment's sole times its size above the plain one's
        // height, and none lifted kneeling or lying. Pictured low from the side and the front, to see the soles on the ground.
        // The outline modes side by side: a rifleman, one in power armour (its pauldrons, made as one open sheet each) and
        // one with a pistol, drafted, pictured from the front and close up in each mode, and the screen-space mode at two
        // width settings. Stills only: IsoRim's photos (the videos) make no scene grabs, so they keep the shell outline.
        private static IEnumerator OutlinesTest()
        {
            Settings st = SettingsMod.Settings;
            OutlineMode modeWas = st.outlineMode;
            float pawnWas = st.pawnOutlineWidth, weaponWas = st.weaponOutlineWidth, stepWas = st.selfOutlineStep;
            float selfWidthWas = st.selfOutlineWidth, selfShadeWas = st.selfOutlineBrightness, selfReachWas = st.selfOutlineReach;
            bool outlinesWas = st.outlines, selfWas = st.screenSelfOutlines;
            string[] guns = { "Gun_AssaultRifle", "Gun_AssaultRifle", "Gun_Autopistol" };
            Pawn[] pawns = new Pawn[guns.Length];
            Rand.PushState(20261122);
            try
            {
                for (int k = 0; k < pawns.Length; k++)
                {
                    pawns[k] = NewPawn(middle + IntVec3.East * (2 * k - pawns.Length + 1), guns[k]);
                }
            }
            finally
            {
                Rand.PopState();
            }
            ThingDef armour = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_PowerArmor");
            if (armour != null)
            {
                pawns[1].apparel.Wear((Apparel)ThingMaker.MakeThing(armour, GenStuff.DefaultStuffFor(armour)), false);
                pawns[1].Drawer.renderer.SetAllGraphicsDirty();
            }
            HoldOthersAway(pawns);
            for (int k = 0; k < pawns.Length; k++)
            {
                pawns[k].drafter.Drafted = true;
            }
            yield return Unpaused(pawns[0], () => Field<float>(pawns[0], "drafted") >= 0.99f && Field<float>(pawns[2], "drafted") >= 0.99f, 6f);
            Check("screen-space outline available", SkinnedFigure.ScreenOutlinesAvailable, SkinnedFigure.ScreenOutlinesAvailable ? "yes" : "no");
            st.outlines = true;
            try
            {
                OutlineMode[] modes = { OutlineMode.Silhouette, OutlineMode.Lines, OutlineMode.ScreenSpace };
                foreach (OutlineMode mode in modes)
                {
                    st.outlineMode = mode;
                    st.pawnOutlineWidth = Settings.DefaultPawnOutlineWidth;
                    st.weaponOutlineWidth = Settings.DefaultWeaponOutlineWidth;
                    int covers = SkinnedFigure.ScreenCovers;
                    yield return OutlineShots(pawns, mode.ToString(), mode == OutlineMode.ScreenSpace);
                    int drawn = SkinnedFigure.ScreenCovers - covers;
                    if (mode == OutlineMode.ScreenSpace)
                    {
                        Check("screen-space: edge pass drawn", drawn > 0, drawn + " boxes over the shots");
                    }
                    else
                    {
                        Check(mode + ": no edge pass", drawn == 0, drawn + " boxes");
                    }
                }
                st.outlineMode = OutlineMode.ScreenSpace;
                st.pawnOutlineWidth = 0.05f;
                st.weaponOutlineWidth = 0.005f;
                yield return OutlineShots(pawns, "wide_pawn_thin_weapon");
                st.pawnOutlineWidth = 0.015f;
                st.weaponOutlineWidth = 0.03f;
                yield return OutlineShots(pawns, "thin_pawn_wide_weapon");
                st.pawnOutlineWidth = Settings.DefaultPawnOutlineWidth;
                st.weaponOutlineWidth = Settings.DefaultWeaponOutlineWidth;
                st.screenSelfOutlines = true;
                st.selfOutlineStep = Settings.DefaultSelfOutlineStep;
                yield return OutlineShots(pawns, "self", true);
                st.selfOutlineStep = 0.04f;
                yield return OutlineShots(pawns, "self_shallow");
                // The same, the step measured from the pixel's depth as before the slope: lines along limbs facing the camera.
                SkinnedFigure.SelfSlope = false;
                yield return OutlineShots(pawns, "self_shallow_noslope");
                SkinnedFigure.SelfSlope = true;
                st.selfOutlineStep = Settings.DefaultSelfOutlineStep;
                st.selfOutlineWidth = 0.04f;
                st.selfOutlineBrightness = 0.6f;
                yield return OutlineShots(pawns, "self_wide_soft");
                st.selfOutlineWidth = 0.01f;
                st.selfOutlineBrightness = 0f;
                yield return OutlineShots(pawns, "self_thin_black");
                // Wide self-lines held to 2 pixels close up, then let out to 32 (the outside line's own limit still bounds them).
                st.selfOutlineWidth = 0.06f;
                st.selfOutlineReach = 2f;
                yield return OutlineShots(pawns, "self_wide_capped");
                st.selfOutlineReach = 32f;
                yield return OutlineShots(pawns, "self_wide_uncapped");
            }
            finally
            {
                st.outlineMode = modeWas;
                st.pawnOutlineWidth = pawnWas;
                st.weaponOutlineWidth = weaponWas;
                st.outlines = outlinesWas;
                st.screenSelfOutlines = selfWas;
                st.selfOutlineStep = stepWas;
                st.selfOutlineWidth = selfWidthWas;
                st.selfOutlineBrightness = selfShadeWas;
                st.selfOutlineReach = selfReachWas;
                SkinnedFigure.SelfSlope = true;
                SkinnedFigure.EdgeFullSearch = false;
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: in ScreenSpace, a line round the rifles and pistol where they cross the body (none in Silhouette), round the "
                + "power armour's pauldrons at their outer edges (broken in Silhouette), and the two width shots each changing only its kind.");
        }

        // -m3atEdgeShapes=8.2.10,6.2.6 (autotest.sh --edgeshapes): the same picture again with each such edge pass shape (the quick look's points a ring
        // and rings, the full search's most rings: SkinnedFigure.EdgeProbeDirs, EdgeProbeRings, EdgeRings), to diff with the
        // full search.
        private static IEnumerator EdgeShapeShots(string name)
        {
            string shapes;
            LaunchEnv.TestArg("m3atEdgeShapes", out shapes);
            if (string.IsNullOrEmpty(shapes))
            {
                yield break;
            }
            foreach (string shape in shapes.Split(','))
            {
                string[] bits = shape.Trim().Split('.');
                int dirs, rings, full, most = 16;
                if (bits.Length < 3 || !int.TryParse(bits[0], out dirs) || !int.TryParse(bits[1], out rings) || !int.TryParse(bits[2], out full))
                {
                    continue;
                }
                if (bits.Length > 3)
                {
                    int.TryParse(bits[3], out most);
                }
                SkinnedFigure.EdgeProbeDirs = dirs;
                SkinnedFigure.EdgeProbeRings = rings;
                SkinnedFigure.EdgeRings = full;
                SkinnedFigure.EdgeShapeForced = true;
                SkinnedFigure.EdgeMostPixels = most;
                yield return Shot(name + "_shape_" + dirs + "_" + rings + "_" + full + "_" + most);
            }
            SkinnedFigure.EdgeMostPixels = 16f;
            SkinnedFigure.EdgeProbeDirs = 8;
            SkinnedFigure.EdgeProbeRings = 2;
            SkinnedFigure.EdgeRings = 10;
            SkinnedFigure.EdgeShapeForced = false;
        }

        // The three pawns from the front, then close on the rifle across the body and on the pauldrons. compare: each picture
        // again with the edge pass's full search everywhere (SkinnedFigure.EdgeFullSearch), at the same tick, to diff with
        // its quick look first.
        private static IEnumerator OutlineShots(Pawn[] pawns, string name, bool compare = false)
        {
            lookAt = Centre(pawns);
            lookDistance = 7f;
            lookHeight = 0.6f;
            lookPitch = 20f;
            lookYaw = 0f;
            yield return Ticks(3, "outlines", pawns[0]);
            yield return Shot(name + "_all");
            if (compare)
            {
                SkinnedFigure.EdgeFullSearch = true;
                yield return Shot(name + "_all_full");
                SkinnedFigure.EdgeFullSearch = false;
                yield return EdgeShapeShots(name + "_all");
            }
            lookDistance = 2.2f;
            lookHeight = 0.7f;
            lookPitch = 25f;
            Look(pawns[0], 0f);
            yield return Ticks(2, "outlines", pawns[0]);
            yield return Shot(name + "_rifle");
            if (compare)
            {
                SkinnedFigure.EdgeFullSearch = true;
                yield return Shot(name + "_rifle_full");
                SkinnedFigure.EdgeFullSearch = false;
                yield return EdgeShapeShots(name + "_rifle");
            }
            Look(pawns[1], 20f);
            yield return Ticks(2, "outlines", pawns[1]);
            yield return Shot(name + "_pauldrons");
            if (compare)
            {
                SkinnedFigure.EdgeFullSearch = true;
                yield return Shot(name + "_pauldrons_full");
                SkinnedFigure.EdgeFullSearch = false;
                yield return EdgeShapeShots(name + "_pauldrons");
            }
        }

        private static IEnumerator SolesTest()
        {
            string[] armour = { null, "Apparel_ArmorCataphract", "Apparel_PowerArmor", "Apparel_ArmorRecon" };
            Pawn[] pawns = new Pawn[armour.Length];
            Rand.PushState(20261122);
            try
            {
                for (int k = 0; k < armour.Length; k++)
                {
                    pawns[k] = NewPawn(middle + IntVec3.East * (2 * k - armour.Length + 1), null);
                    pawns[k].apparel.DestroyAll();
                    ThingDef def = armour[k] != null ? DefDatabase<ThingDef>.GetNamedSilentFail(armour[k]) : null;
                    if (def != null)
                    {
                        pawns[k].apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                    }
                    pawns[k].Drawer.renderer.SetAllGraphicsDirty();
                }
            }
            finally
            {
                Rand.PopState();
            }
            HoldOthersAway(pawns);
            for (int k = 0; k < pawns.Length; k++)
            {
                Hold(pawns[k]);
            }
            lookAt = Centre(pawns);
            lookDistance = 8f;
            lookHeight = 0.3f;
            lookPitch = 4f;
            lookYaw = 0f;
            yield return Ticks(10, "soles", pawns[1]);
            float plain = Field<Vector3>(pawns[0], "drawnAt").y;
            for (int k = 1; k < armour.Length; k++)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(armour[k]);
                float sole = def != null ? WalkFigures.AutoSole(def) : -1f;
                float size = WalkFigures.SizeOfForTest(pawns[k]);
                float drawn = Field<Vector3>(pawns[k], "drawnAt").y - plain;
                Check(armour[k] + ": stood on its soles", sole > 0f && Mathf.Abs(drawn - sole * size) < 0.004f,
                    "sole " + sole.ToString("F4") + " x size " + size.ToString("F3") + " = " + (sole * size).ToString("F4") + ", drawn " + drawn.ToString("F4") + " over the plain pawn");
            }
            foreach (float yaw in new[] { 0f, 90f })
            {
                lookYaw = yaw;
                yield return Ticks(3, "soles", pawns[1]);
                yield return Shot("stand_" + Mathf.RoundToInt(yaw));
            }
            lookDistance = 2.4f;
            lookHeight = 0.15f;
            lookPitch = 2f;
            for (int k = 0; k < armour.Length; k++)
            {
                Look(pawns[k], 70f);
                yield return Ticks(3, "soles", pawns[k]);
                yield return Shot("feet_" + k);
            }
            // Walking north side by side: the soles on the ground through the stride.
            for (int k = 0; k < pawns.Length; k++)
            {
                Job walk = JobMaker.MakeJob(JobDefOf.Goto, pawns[k].Position + IntVec3.North * 5);
                walk.playerForced = true;
                pawns[k].jobs.StartJob(walk, JobCondition.InterruptForced);
            }
            lookDistance = 8f;
            lookHeight = 0.3f;
            lookYaw = 90f;
            for (int i = 0; i < 12; i++)
            {
                yield return Ticks(8, "soles_walk", pawns[1]);
                lookAt = Centre(pawns);
                if (i == 6)
                {
                    yield return Shot("walk_side");
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
            Note("Look: the armoured soles on the ground, not sunk into it or floating, standing (feet_1..3) and walking (walk_side).");
        }

        // The hats test at the whole Shrinkhead key, as a player reported hats cutting the hair off a shrunk head.
        // One pawn side on at head shrink 0, 0.5 and 1 under the same camera: with the height kept (KeptHeightScale) its
        // crown stays at the same height in each picture while its head gets smaller and its body bigger.
        private static IEnumerator KeptHeightTest()
        {
            float was = WalkFigures.HeadShrinkForTest;
            Rand.PushState(20261201);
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
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 3.2f;
            lookHeight = 0.75f;
            lookPitch = 0f;
            try
            {
                foreach (float shrink in new[] { 0f, 0.5f, 1f })
                {
                    WalkFigures.HeadShrinkForTest = shrink;
                    yield return WaitReal(shrink == 0f ? 4f : 1f);   // its hair built (and rebuilt for the shape)
                    yield return Ticks(5, "keptheight", pawn);
                    Note("shrink " + shrink + ": size " + WalkFigures.SizeForApi(pawn).ToString("0.000"));
                    lookYaw = 90f;
                    yield return Shot("shrink_" + shrink.ToString("0.0") + "_side");
                    lookYaw = 0f;
                    yield return Shot("shrink_" + shrink.ToString("0.0") + "_front");
                }
            }
            finally
            {
                WalkFigures.HeadShrinkForTest = was;
            }
        }

        // Run with a settings file from before the height was kept (no heightSettings, a height chosen and the head
        // shrunk): WalkFigures.ConvertKeptHeight should have lowered the height when the chibi loaded. One pawn under one
        // camera as 0.4.3 drew it (the old height, no KeptHeight), converted, as it would be unconverted, and as a player on
        // the default height sees it: the first two should match.
        private static IEnumerator HeightConvertTest()
        {
            Settings s = SettingsMod.Settings;
            Rand.PushState(20261201);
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
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 3.2f;
            lookHeight = 0.8f;
            lookPitch = 0f;
            lookYaw = 90f;
            yield return WaitReal(4f);   // the chibi loaded (on the first figure drawn, converting the height) and its hair built
            yield return Ticks(5, "heightconvert", pawn);
            float converted = s.pawnHeight;
            float before = WalkFigures.HeightBeforeConvert;
            Note("Settings: pawnHeight " + converted.ToString("0.000") + ", head ratio " + s.HeadRatio(null).ToString("0.00")
                + ", heightSettings " + s.heightSettings + ", converted from " + before.ToString("0.000") + ".");
            Check("the chosen height was converted", before > 0f, before.ToString("0.000") + " to " + converted.ToString("0.000"));
            float[] sizes = new float[4];
            string[] names = { "a_as_0.4.3", "b_converted", "c_unconverted", "d_default_height" };
            try
            {
                for (int k = 0; k < 4; k++)
                {
                    WalkFigures.NoKeptHeightForTest = k == 0;
                    s.pawnHeight = k == 1 ? converted : k == 3 ? -1f : before;
                    yield return Ticks(5, "heightconvert", pawn);
                    sizes[k] = WalkFigures.SizeForApi(pawn);
                    Note(names[k] + ": pawnHeight " + s.pawnHeight.ToString("0.000") + ", size " + sizes[k].ToString("0.000"));
                    yield return Shot(names[k]);
                }
            }
            finally
            {
                WalkFigures.NoKeptHeightForTest = false;
                s.pawnHeight = converted;
            }
            Check("converted stands as tall as 0.4.3 drew it", Mathf.Abs(sizes[1] - sizes[0]) < 0.005f * sizes[0],
                sizes[1].ToString("0.000") + " against " + sizes[0].ToString("0.000"));
            Note("Look: a and b the same height, c taller (what players would have got), d the standard height.");
        }

        // Pawns of 1, 3, 4, 5, 6, 8, 10, 13 and 25 in a row, bare, from the front, at head shrink 1 and 0.5, each with the
        // old ease of the shrink by the limbs alone and the old straight-line limbs and baby fat, and the new ones by age
        // (ChildHeads.cs, BabyLimbsByAge, BabyFatByAge), as a player found children at a high shrink looked like grown
        // pawns made smaller. The baby (lying down) also from close above at shrink 1.
        private static IEnumerator ChildHeadsTest()
        {
            float was = WalkFigures.HeadShrinkForTest;
            float[] ages = { 1f, 3f, 4f, 5f, 6f, 8f, 10f, 13f, 25f };
            Pawn[] pawns = new Pawn[ages.Length];
            Rand.PushState(20261203);
            try
            {
                for (int k = 0; k < ages.Length; k++)
                {
                    DevelopmentalStage stage = ages[k] < 3f ? DevelopmentalStage.Baby : ages[k] < 13f ? DevelopmentalStage.Child : DevelopmentalStage.Adult;
                    PawnGenerationRequest request = new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                        fixedBiologicalAge: ages[k], fixedChronologicalAge: ages[k], developmentalStages: stage, fixedGender: Gender.Female);
                    Pawn pawn = PawnGenerator.GeneratePawn(request);
                    pawn.equipment.DestroyAllEquipment();
                    pawn.apparel.DestroyAll();
                    pawn.health.RemoveAllHediffs();
                    pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bob") ?? pawn.story.hairDef;
                    if (stage == DevelopmentalStage.Adult)
                    {
                        pawn.story.bodyType = BodyTypeDefOf.Female;
                    }
                    Spawn(pawn, middle + new IntVec3(k - ages.Length / 2, 0, 0));
                    pawn.Rotation = Rot4.South;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    Hold(pawn);
                    pawns[k] = pawn;
                }
            }
            finally
            {
                Rand.PopState();
            }
            // Nothing standing between the camera and the row (the patch is kept clear only so far round its middle).
            foreach (IntVec3 cell in CellRect.CenteredOn(middle + new IntVec3(0, 0, -4), 7, 5))
            {
                if (!cell.InBounds(map))
                {
                    continue;
                }
                List<Thing> things = cell.GetThingList(map);
                for (int i = things.Count - 1; i >= 0; i--)
                {
                    if (things[i] is Plant || things[i].def.category == ThingCategory.Building && !(things[i] is Pawn))
                    {
                        things[i].Destroy();
                    }
                }
            }
            lookAt = middle.ToVector3Shifted();
            lookYaw = 0f;
            lookDistance = 6.5f;
            lookHeight = 0.7f;
            lookPitch = 0f;
            oneView = true;
            try
            {
                foreach (float shrink in new[] { 1f, 0.5f })
                {
                    foreach (bool legacy in new[] { true, false })
                    {
                        WalkFigures.HeadShrinkForTest = shrink;
                        WalkFigures.LegacyYoungHeads = legacy;
                        yield return WaitReal(3f);   // the hair built (and rebuilt for each shape)
                        yield return Ticks(5, "childheads", pawns[ages.Length / 2]);
                        string name = "shrink_" + shrink.ToString("0.0") + (legacy ? "_old" : "_new");
                        for (int k = 0; k < ages.Length; k++)
                        {
                            pawns[k].Position = middle + new IntVec3(k - ages.Length / 2, 0, 0);   // (back in the row, should one have wandered)
                            pawns[k].Notify_Teleported();
                            Hold(pawns[k]);
                            pawns[k].Rotation = Rot4.South;
                            Note(name + " age " + ages[k] + ": " + WalkFigures.YoungHeadsForTest(pawns[k]));
                        }
                        yield return Ticks(2, "childheads", pawns[ages.Length / 2]);
                        lookYaw = 0f;
                        yield return Shot(name + "_front");
                        if (shrink == 1f)
                        {
                            // The baby lies on the ground: from close above, to see its limbs and fat.
                            Vector3 rowAt = lookAt;
                            float wasPitch = lookPitch, wasDistance = lookDistance;
                            lookAt = pawns[0].DrawPos;
                            lookPitch = 70f;
                            lookDistance = 2f;
                            lookHeight = 0.1f;
                            yield return Shot(name + "_baby");
                            lookAt = rowAt;
                            lookPitch = wasPitch;
                            lookDistance = wasDistance;
                            lookHeight = 0.7f;
                        }
                    }
                }
            }
            finally
            {
                WalkFigures.HeadShrinkForTest = was;
                WalkFigures.LegacyYoungHeads = false;
                oneView = false;
            }
        }

        private static IEnumerator HatsShrunkTest()
        {
            float was = WalkFigures.HeadShrinkForTest;
            WalkFigures.HeadShrinkForTest = 1f;
            Note("Head shrink 1 for the run.");
            IEnumerator inner = HatsTest();
            try
            {
                while (inner.MoveNext())
                {
                    yield return inner.Current;
                }
            }
            finally
            {
                WalkFigures.HeadShrinkForTest = was;
            }
        }

        // Every face garment in turn on a bald man (fixed seed), close up from the front, three-quarters and the side, the
        // face's layers on: masks, veils, glasses and blindfolds sit just off the face, so a change of head (the no-neck
        // head, 2026-12-05) shows here first. Run once with M3AT_MODELS at the old export to compare.
        private static IEnumerator MasksTest()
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
                pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 0.9f;
            lookHeight = 1.0f;
            lookPitch = 10f;
            yield return WaitReal(3f);
            string[] masks = { "Apparel_WarVeil", "Apparel_Blindfold", "Apparel_Glasses", "Apparel_Goggles", "Apparel_Sunglasses",
                "Apparel_VisageMask", "Apparel_GasMask", "Apparel_ClothMask", "Apparel_WarMask", "Apparel_CultistMask",
                "Apparel_CeremonialCultistMask" };
            foreach (string mask in masks)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(mask);
                if (def == null)
                {
                    Note(mask + ": not loaded, skipped.");
                    continue;
                }
                pawn.apparel.DestroyAll();
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(5, "masks", pawn);
                lookYaw = 0f;
                yield return Shot(mask + "_front");
                lookYaw = 40f;
                yield return Shot(mask + "_three");
                lookYaw = 90f;
                yield return Shot(mask + "_side");
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }

        // The headwear and gear the tailor painted (2026-12-05) in turn on a bald man (fixed seed): close from the front
        // and from behind, then from further off, to see which details last at a playing distance.
        private static IEnumerator TailorGearTest()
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
                pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            lookPitch = 15f;
            yield return WaitReal(3f);
            string[] head = { "Headwrap", "Broadwrap", "HatHood", "CeremonialCultistMask", "ClothMask", "Blindfold", "Flophat",
                "Slicecap", "Hairband", "Ribbon", "MaidHeaddress", "EltexSkullcap", "Crown", "CrownStellic", "Coronet",
                "VisageMask", "PsyfocusHelmet", "Shadecone", "Tailcap", "AuthorityCap", "Collar", "Scarf" };
            string[] body = { "ShoulderBag", "Bandolier", "BodyStrap" };
            // M3AT_TAILOR_ITEMS (comma separated def names without "Apparel_") pictures those instead, e.g. a garment
            // whose tailor image was just installed; any not in the head list is framed as body wear.
            IEnumerable<string> items = head.Concat(body);
            string only = LaunchEnv.Get("M3AT_TAILOR_ITEMS");
            if (!string.IsNullOrEmpty(only))
            {
                items = only.Split(',').Select(n => n.Trim()).Where(n => n.Length > 0).ToArray();
                body = items.Where(n => !head.Contains(n)).ToArray();
            }
            foreach (string name in items)
            {
                // (A full defName works too, for other mods' apparel: 2026-12-10 night.)
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Apparel_" + name) ?? DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note(name + ": not loaded, skipped.");
                    continue;
                }
                bool onBody = body.Contains(name);
                pawn.apparel.DestroyAll();
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                lookDistance = onBody ? 1.5f : 0.9f;
                lookHeight = onBody ? 0.65f : 1.0f;
                yield return Ticks(5, "tailorgear", pawn);
                lookYaw = 30f;
                yield return Shot(name + "_front");
                lookYaw = 150f;
                yield return Shot(name + "_back");
                lookDistance = 3f;
                lookYaw = 30f;
                yield return Shot(name + "_far");
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }

        // The shield belt over recon, power and cataphract armour and over a shirt and trousers, four men (fixed seed) in a
        // row: the ring should hug each one's waist (2026-12-07: the armours' gauntlets, weighted to the v2 rig's arm
        // helpers, were read as the waist's sides and the belt came out twice as wide).
        private static IEnumerator ShieldBeltTest()
        {
            string[][] outfits =
            {
                new[] { "Apparel_ArmorRecon", "Apparel_ShieldBelt" },
                new[] { "Apparel_PowerArmor", "Apparel_ShieldBelt" },
                new[] { "Apparel_ArmorCataphract", "Apparel_ShieldBelt" },
                new[] { "Apparel_BasicShirt", "Apparel_Pants", "Apparel_ShieldBelt" },
            };
            string[] names = { "recon", "power", "cataphract", "shirt" };
            Pawn[] pawns = new Pawn[outfits.Length];
            for (int i = 0; i < outfits.Length; i++)
            {
                Rand.PushState(20261111 + i);
                try
                {
                    pawns[i] = NewPawn(middle + new IntVec3(i * 2 - 3, 0, 0), null);
                }
                finally
                {
                    Rand.PopState();
                }
                Pawn pawn = pawns[i];
                pawn.apparel.DestroyAll();
                if (pawn.story != null)
                {
                    pawn.story.bodyType = BodyTypeDefOf.Male;
                }
                foreach (string name in outfits[i])
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    if (def == null)
                    {
                        Note(names[i] + ": " + name + " not loaded.");
                        continue;
                    }
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)), false);
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                pawn.Rotation = Rot4.South;
                Hold(pawn);
                Check(names[i] + ": wears the shield belt", pawn.apparel.WornApparel.Any(a => a.def.defName == "Apparel_ShieldBelt"),
                      string.Join(", ", pawn.apparel.WornApparel.Select(a => a.def.defName)));
            }
            yield return WaitReal(3f);
            yield return Ticks(10, "shieldbelt", pawns[0]);
            lookAt = (pawns[1].DrawPos + pawns[2].DrawPos) / 2f;
            lookDistance = 5f;
            lookHeight = 0.6f;
            lookPitch = 15f;
            foreach (float yaw in new[] { 0f, 45f, 90f })
            {
                lookYaw = yaw;
                yield return Shot("row_" + (int)yaw);
            }
            lookPitch = 50f;
            lookYaw = 20f;
            yield return Shot("row_above");
            for (int i = 0; i < pawns.Length; i++)
            {
                Look(pawns[i], 0f);
                lookDistance = 1.6f;
                lookHeight = 0.55f;
                lookPitch = 15f;
                yield return Shot(names[i] + "_front");
                lookYaw = 90f;
                yield return Shot(names[i] + "_side");
                lookPitch = 55f;
                lookYaw = 20f;
                yield return Shot(names[i] + "_above");
            }
            Note("Look: each shield belt a ring close round its wearer's waist, just outside the armour or shirt, not standing out past the hanging hands; the armoured ones a little wider than the shirt's.");
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }

        // devlogwear (2026-12-12, devlog pictures of 0.5.0 against now): one man and one woman (fixed seeds) in vanilla
        // outfits and armour, each close from the front and three quarters at 11:00 in clear weather. Cloth dyed a fixed
        // colour; armour left in its stuff's colour. The same code runs in the 0.5.0 worktree.
        private static IEnumerator DevlogWearTest()
        {
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            string[][] outfits =
            {
                new[] { "jacket", "dye", "Apparel_CollarShirt", "Apparel_Pants", "Apparel_Jacket", "Apparel_CowboyHat" },
                new[] { "duster", "dye", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Duster" },
                new[] { "parka", "dye", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Parka", "Apparel_Tuque" },
                new[] { "flak", "", "Apparel_BasicShirt", "Apparel_FlakPants", "Apparel_FlakVest", "Apparel_AdvancedHelmet" },
                new[] { "plate", "", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_PlateArmor", "Apparel_SimpleHelmet" },
                new[] { "recon", "", "Apparel_ArmorRecon", "Apparel_ArmorHelmetRecon" },
                new[] { "marine", "", "Apparel_PowerArmor", "Apparel_PowerArmorHelmet" },
                new[] { "cataphract", "", "Apparel_ArmorCataphract", "Apparel_ArmorHelmetCataphract" },
            };
            Color dye = new Color(0.25f, 0.45f, 0.7f);
            int[] seeds = { 20261212, 20261213 };
            foreach (int seed in seeds)
            {
                Pawn pawn = null;
                for (int tries = 0; tries < 20; tries++)
                {
                    Rand.PushState(seed + tries * 101);
                    try
                    {
                        pawn = NewPawn(middle, null);
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    bool wanted = seed == seeds[0] ? pawn.gender == Gender.Male : pawn.gender == Gender.Female;
                    if (wanted && pawn.ageTracker.AgeBiologicalYears >= 20)
                    {
                        break;
                    }
                    pawn.Destroy();
                    pawn = null;
                }
                if (pawn == null)
                {
                    Note("devlogwear: no pawn for seed " + seed);
                    continue;
                }
                string who = pawn.gender == Gender.Male ? "m" : "f";
                foreach (string[] outfit in outfits)
                {
                    pawn.apparel.DestroyAll();
                    for (int i = 2; i < outfit.Length; i++)
                    {
                        ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(outfit[i]);
                        if (def == null)
                        {
                            Note("devlogwear " + outfit[0] + ": not loaded: " + outfit[i]);
                            continue;
                        }
                        Apparel worn = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                        if (outfit[1] == "dye")
                        {
                            worn.SetColor(dye, false);
                        }
                        pawn.apparel.Wear(worn, false);
                    }
                    pawn.jobs.StopAll();
                    pawn.drafter.Drafted = false;
                    pawn.Position = middle;
                    pawn.Notify_Teleported();
                    pawn.Rotation = Rot4.South;
                    lookDistance = 2.2f;
                    lookHeight = 0.6f;
                    Look(pawn, 0f);
                    yield return Ticks(40, "devlogwear_" + outfit[0], pawn);
                    yield return Shot(who + "_" + outfit[0] + "_front");
                    Look(pawn, 35f);
                    yield return Ticks(10, "devlogwear_" + outfit[0], pawn);
                    yield return Shot(who + "_" + outfit[0] + "_34");
                }
                pawn.Destroy();
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }


        // devlogcast (2026-12-12, devlog pictures of the released 0.5.0 against now, Chibi and Humanoid): seven grown people
        // (fixed seeds, men and women by turn) in different outfits, some bare-headed to show the hair, two in armour, at
        // 11:00 in clear weather. Each whole from the front, three quarters, the side and the back, then the face close from
        // the front and three quarters. Written only from helpers 0.5.0 also has, so the same code runs in its worktree.
        // M3AT_CAST_FACE_HEIGHT: the face shots' look height over the pawn's drawn size (1.12 by default, the chibi's face; 1.23 the Humanoid's).
        private static IEnumerator DevlogCastTest()
        {
            int hour = GenLocalDate.HourOfDay(map);
            Find.TickManager.DebugSetTicksGame(Find.TickManager.TicksGame + ((11 - hour + 24) % 24) * GenDate.TicksPerHour);
            map.weatherManager.curWeather = WeatherDefOf.Clear;
            map.weatherManager.lastWeather = WeatherDefOf.Clear;
            float faceHeight = 1.12f;
            float.TryParse(LaunchEnv.Get("M3AT_CAST_FACE_HEIGHT") ?? "", System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out faceHeight);
            if (faceHeight <= 0f)
            {
                faceHeight = 1.12f;
            }
            // name, cloth colour (r,g,b or empty for the stuff's own), apparel
            string[][] cast =
            {
                new[] { "jacket", "0.25,0.45,0.70", "Apparel_CollarShirt", "Apparel_Pants", "Apparel_Jacket" },
                new[] { "duster", "0.55,0.35,0.20", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Duster" },
                new[] { "parka", "0.70,0.25,0.25", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Parka", "Apparel_Tuque" },
                new[] { "shirt", "0.30,0.55,0.35", "Apparel_CollarShirt", "Apparel_Pants" },
                new[] { "cowboy", "0.60,0.50,0.30", "Apparel_BasicShirt", "Apparel_Pants", "Apparel_CowboyHat" },
                new[] { "tribal", "", "Apparel_TribalA" },
                new[] { "flak", "", "Apparel_BasicShirt", "Apparel_FlakPants", "Apparel_FlakVest" },
                new[] { "marine", "", "Apparel_PowerArmor", "Apparel_PowerArmorHelmet" },
            };
            for (int c = 0; c < cast.Length; c++)
            {
                string[] look = cast[c];
                Gender want = c % 2 == 0 ? Gender.Male : Gender.Female;
                Pawn pawn = null;
                for (int tries = 0; tries < 30; tries++)
                {
                    Rand.PushState(20261212 + c * 1009 + tries * 101);
                    try
                    {
                        pawn = NewPawn(middle, null);
                    }
                    finally
                    {
                        Rand.PopState();
                    }
                    if (pawn.gender == want && pawn.ageTracker.AgeBiologicalYears >= 20)
                    {
                        break;
                    }
                    pawn.Destroy();
                    pawn = null;
                }
                if (pawn == null)
                {
                    Note("devlogcast: no pawn for " + look[0]);
                    continue;
                }
                Color dye = Color.white;
                bool dyed = false;
                if (look[1].Length > 0)
                {
                    string[] rgb = look[1].Split(',');
                    dye = new Color(float.Parse(rgb[0], System.Globalization.CultureInfo.InvariantCulture),
                        float.Parse(rgb[1], System.Globalization.CultureInfo.InvariantCulture),
                        float.Parse(rgb[2], System.Globalization.CultureInfo.InvariantCulture));
                    dyed = true;
                }
                pawn.apparel.DestroyAll();
                for (int i = 2; i < look.Length; i++)
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(look[i]);
                    if (def == null)
                    {
                        Note("devlogcast " + look[0] + ": not loaded: " + look[i]);
                        continue;
                    }
                    Apparel worn = (Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def));
                    if (dyed)
                    {
                        worn.SetColor(dye, false);
                    }
                    pawn.apparel.Wear(worn, false);
                }
                Note("devlogcast " + look[0] + ": " + pawn.LabelShort + ", " + pawn.gender + ", hair " + (pawn.story.hairDef?.defName ?? "-")
                    + ", beard " + (pawn.style?.beardDef?.defName ?? "-"));
                pawn.jobs.StopAll();
                pawn.drafter.Drafted = true;
                pawn.Position = middle;
                pawn.Notify_Teleported();
                pawn.Rotation = Rot4.South;
                string who = (c + 1) + "_" + look[0];
                float[] yaws = { 0f, 35f, 90f, 180f };
                string[] views = { "front", "34", "side", "back" };
                lookDistance = 2.6f;
                lookHeight = 0.72f;
                for (int v = 0; v < yaws.Length; v++)
                {
                    Look(pawn, yaws[v]);
                    yield return Ticks(v == 0 ? 60 : 8, "devlogcast_" + look[0], pawn);
                    yield return Shot(who + "_body_" + views[v]);
                }
                // The face's height goes with the pawn's drawn size (women and some bodies stand smaller).
                float size = WalkFigures.SizeForApi(pawn);
                Note("devlogcast " + look[0] + ": size " + size.ToString("0.000"));
                float faceDistance = 0.85f;
                float.TryParse(LaunchEnv.Get("M3AT_CAST_FACE_DISTANCE") ?? "", System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out faceDistance);
                lookDistance = (faceDistance > 0f ? faceDistance : 0.85f) * size;
                lookHeight = faceHeight * size;
                lookPitch = 10f;   // nearly level, so the face isn't seen from above its fringe
                Look(pawn, 0f);
                yield return Ticks(8, "devlogcast_" + look[0], pawn);
                yield return Shot(who + "_face_front");
                Look(pawn, 35f);
                yield return Ticks(8, "devlogcast_" + look[0], pawn);
                yield return Shot(who + "_face_34");
                lookPitch = LookPitch;
                pawn.Destroy();
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
        }


        // The broadwrap over a shirt on a man, a woman, a hulk and a thin pawn, aiming an assault rifle at a wall to the
        // south, close up from round about: its hem lies on the shoulders, which the aim lifts and draws forward
        // (2026-12-05, the shirt's shoulder showed through the hem).
        private static IEnumerator WrapAimTest()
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
            // M3AT_WRAPAIM_WEAR: other apparel, comma separated defNames (e.g. Apparel_Burka, 2026-12-13).
            string wear = LaunchEnv.Get("M3AT_WRAPAIM_WEAR");
            foreach (string name in string.IsNullOrEmpty(wear) ? new[] { "Apparel_BasicShirt", "Apparel_Pants", "Apparel_Broadwrap" } : wear.Split(','))
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def != null)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                }
            }
            pawn.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named("Gun_AssaultRifle")));
            GiveAmmo(pawn);
            Thing wall = ThingMaker.MakeThing(ThingDefOf.Wall, ThingDefOf.BlocksGranite);
            wall.SetFaction(Faction.OfPlayer);
            Spawn(wall, new IntVec3(middle.x, 0, middle.z - 5));
            pawn.drafter.Drafted = true;
            pawn.Rotation = Rot4.South;
            yield return Unpaused(null, () => false, 3f);
            for (int i = 0; i < 60 && pawn.CurJobDef?.defName == "ReloadWeapon"; i++)
            {
                yield return Ticks(10, "wrapaim_reload", pawn);
            }
            lookDistance = 1.1f;
            lookHeight = 0.85f;
            lookPitch = 15f;
            foreach (BodyTypeDef body in new[] { BodyTypeDefOf.Male, BodyTypeDefOf.Female, BodyTypeDefOf.Hulk, BodyTypeDefOf.Thin })
            {
                if (pawn.story != null)
                {
                    pawn.story.bodyType = body;
                }
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                float aim = 0f;
                for (int i = 0; i < 80 && aim < 0.99f; i++)
                {
                    if (pawn.CurJobDef != JobDefOf.AttackStatic && pawn.CurJobDef?.defName != "ReloadWeapon")
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, wall);
                        job.playerForced = true;
                        pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    yield return Ticks(3, "wrapaim_aim", pawn);
                    aim = Field<float>(pawn, "aim");
                }
                Check("wrapaim_" + body.defName + "_aiming", aim >= 0.99f, "aim " + aim.ToString("F2"));
                foreach (float yaw in new[] { 0f, 45f, 180f })
                {
                    Look(pawn, yaw);
                    yield return Shot(body.defName + "_" + (int)yaw);
                }
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }

        // The grip tool (2026-12-08, Maru): each game weapon's 3D model as the window pictures it (griptool_pictures/), the
        // window's Aiming tab showing a drafted pawn aiming with no target (ToolAim), and the other hand's point as a start
        // for the automatic hold: on a Male and a Hulk, with an assault rifle and an LMG, drafted and aiming, none set (the
        // automatic spot), a point near the front (slid back where the arm can't reach it) and the same point pinned (held
        // on it). Notes each hold (AutoContact); checks the pinned point is kept.
        private static IEnumerator GripToolTest()
        {
            string pics = Path.Combine(outDir, "griptool_pictures");
            Directory.CreateDirectory(pics);
            int drawn = 0;
            foreach (ThingDef def in DefDatabase<ThingDef>.AllDefs.Where(d => d.IsRangedWeapon && d.equipmentType == EquipmentType.Primary
                && d.graphicData != null && d.modContentPack != null && d.modContentPack.IsOfficialMod).OrderBy(d => d.defName))
            {
                try
                {
                    Thing w = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                    byte[] png = WalkFigures.AutoModelPicturePng(w, def.graphicData.drawSize);
                    if (png != null)
                    {
                        File.WriteAllBytes(Path.Combine(pics, def.defName + ".png"), png);
                        drawn++;
                    }
                }
                catch (Exception e)
                {
                    Note(def.defName + ": its picture failed (" + e.Message + ")");
                }
            }
            Check("griptool_pictures", drawn > 0, drawn + " model pictures in griptool_pictures/");

            Rand.PushState(20261208);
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
            foreach (string name in new[] { "Apparel_BasicShirt", "Apparel_Pants" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                if (def != null)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                }
            }
            pawn.drafter.Drafted = true;
            pawn.Rotation = Rot4.South;
            Settings set = SettingsMod.Settings;
            Dictionary<string, Vector2> offs = set.offHandGrips, aimOffs = set.aimOffHandGrips;
            List<string> pins = set.offHandPins;
            Dictionary<string, string> holds = set.offHolds;
            set.offHandGrips = new Dictionary<string, Vector2>();
            set.aimOffHandGrips = new Dictionary<string, Vector2>();
            set.offHandPins = new List<string>();
            set.offHolds = new Dictionary<string, string>();
            GripToolWindow.Open(pawn);
            GripToolWindow tool = Find.WindowStack.WindowOfType<GripToolWindow>();
            lookDistance = 1.3f;
            lookHeight = 0.85f;
            lookPitch = 15f;
            System.Text.RegularExpressions.Regex otherAt = new System.Text.RegularExpressions.Regex(@"other (\w+) \(([-0-9.]+), ([-0-9.]+)\)");
            try
            {
                foreach (string gun in new[] { "Gun_AssaultRifle", "Gun_LMG" })
                {
                    ThingDef gunDef = DefDatabase<ThingDef>.GetNamedSilentFail(gun);
                    if (gunDef == null)
                    {
                        Note(gun + ": not loaded, skipped.");
                        continue;
                    }
                    pawn.equipment.DestroyAllEquipment();
                    pawn.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(gunDef));
                    foreach (BodyTypeDef body in new[] { BodyTypeDefOf.Male, BodyTypeDefOf.Hulk })
                    {
                        if (pawn.story != null)
                        {
                            pawn.story.bodyType = body;
                        }
                        pawn.Drawer.renderer.SetAllGraphicsDirty();
                        foreach (bool aiming in new[] { false, true })
                        {
                            if (tool != null)
                            {
                                tool.AimTab = aiming;
                            }
                            set.offHandGrips.Clear();
                            set.aimOffHandGrips.Clear();
                            set.offHandPins.Clear();
                            string label = gun + "_" + body.defName + "_" + (aiming ? "aiming" : "drafted");
                            yield return Ticks(40, "griptool_" + label, pawn);
                            float aim = Field<float>(pawn, "aim");
                            Check("griptool_" + label + "_pose", aiming ? aim >= 0.99f : aim <= 0.01f, "aim " + aim.ToString("F2")
                                + (aiming ? " (the window's Aiming tab, no target)" : ""));
                            float autoY = 0.45f;
                            foreach (string kind in new[] { "auto", "far", "pinned" })
                            {
                                if (kind != "auto")
                                {
                                    (aiming ? set.aimOffHandGrips : set.offHandGrips)[gunDef.defName] = new Vector2(0.97f, autoY);
                                }
                                if (kind == "pinned")
                                {
                                    set.offHandPins.Add(gunDef.defName);
                                }
                                yield return Ticks(20, "griptool_" + label + "_" + kind, pawn);
                                string contact;
                                if (!WalkFigures.AutoContact.TryGetValue(pawn.thingIDNumber, out contact))
                                {
                                    contact = "none";
                                }
                                System.Text.RegularExpressions.Match m = otherAt.Match(contact);
                                float ox = -1f, oy = -1f;
                                if (m.Success)
                                {
                                    float.TryParse(m.Groups[2].Value, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out ox);
                                    float.TryParse(m.Groups[3].Value, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out oy);
                                }
                                if (kind == "auto" && m.Success)
                                {
                                    autoY = oy;
                                }
                                Note(label + " " + kind + ": " + contact);
                                if (kind == "pinned")
                                {
                                    Check("griptool_" + label + "_pinned_kept", m.Success && Mathf.Abs(ox - 0.97f) < 0.002f, "other hand at u " + ox.ToString("F3"));
                                }
                                else if (kind == "far")
                                {
                                    Note(label + " far: " + (m.Success && ox < 0.965f ? "slid back to u " + ox.ToString("F3") : "kept at u " + ox.ToString("F3")));
                                }
                                Look(pawn, 45f);
                                yield return Shot(label + "_" + kind);
                            }
                        }
                    }
                }
            }
            finally
            {
                if (tool != null)
                {
                    tool.Close(false);
                }
                set.offHandGrips = offs;
                set.aimOffHandGrips = aimOffs;
                set.offHandPins = pins;
                set.offHolds = holds;
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                lookPitch = LookPitch;
                lookYaw = 0f;
            }
        }

        private static IEnumerator HatsTest()
        {
            Note(SkinnedFigure.Legacy ? "Legacy rims (M3AT_LEGACY_HATS=1)." : "Current rims.");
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
                // M3AT_HAT_HAIR picks the style (as builthats'), Bob by default.
                pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail(LaunchEnv.Get("M3AT_HAT_HAIR") ?? "Bob") ?? DefDatabase<HairDef>.GetNamedSilentFail("Mop") ?? pawn.story.hairDef;
            }
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Hold(pawn);
            Look(pawn, 0f);
            lookDistance = 1.6f;
            lookHeight = 1.0f;
            lookPitch = 30f;
            yield return WaitReal(4f);   // its hair built
            List<string> hats = WalkFigures.AutoTuckers();
            // and the full helmets, which leave the hair off but are weighted partly to the neck (EvenShrink.cs)
            hats.AddRange(new[] { "Apparel_PowerArmorHelmet", "Apparel_ArmorHelmetRecon", "Apparel_ArmorHelmetCataphract", "Apparel_VacsuitHelmet" });
            // M3AT_HATS_ONLY: only these apparel defNames (comma separated).
            string hatsOnly = LaunchEnv.Get("M3AT_HATS_ONLY");
            if (!string.IsNullOrEmpty(hatsOnly))
            {
                hats = hatsOnly.Split(',').Select(h => h.Trim()).ToList();
            }
            Note("hair " + (pawn.story != null && pawn.story.hairDef != null ? pawn.story.hairDef.defName : "none") + ", " + hats.Count + " tucking hats");
            foreach (string hat in hats)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(hat);
                if (def == null)
                {
                    Note(hat + ": not loaded, skipped.");
                    continue;
                }
                pawn.apparel.DestroyAll();
                pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(def, GenStuff.DefaultStuffFor(def)));
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                yield return Ticks(5, "hats", pawn);
                Note(hat + ": " + WalkFigures.AutoRim(def));
                lookPitch = 30f;
                lookYaw = 0f;
                yield return Shot(hat + "_front");
                lookYaw = 180f;
                yield return Shot(hat + "_back");
                lookPitch = 70f;
                lookYaw = 0f;
                yield return Shot(hat + "_above");
                // From under the brim, as a player in the freecam sees it: the eye below the head looking up at it, the
                // target lower for a shrunk head.
                float height = lookHeight;
                Vector3? eye = WalkFigures.EyeForTest(pawn);
                lookHeight = eye.HasValue ? eye.Value.y + 0.08f : 0.9f;   // a little over the eyes, toward the brim
                Note(hat + ": looking up at " + lookHeight.ToString("0.00") + (eye.HasValue ? "" : " (no eye noted)"));
                lookPitch = -20f;
                lookYaw = 0f;
                yield return Shot(hat + "_below");
                lookYaw = 180f;
                yield return Shot(hat + "_belowback");
                lookHeight = height;
            }
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            lookPitch = LookPitch;
            lookYaw = 0f;
        }

        // The red flash of a hit: the figure is flashed by HitFlash.Of, 16 game ticks from full to none, the outlines never.
        // The face drawn eight layers a draw (FaceLayers.DrawStacked) against a draw per layer, close up, the same frame each
        // time (paused, so Facial Animation's face is the same in both): the pictures in each pair should match.
        // A bald man with nothing on in a few beards with a gap round the mouth, close up from the front, as the flat
        // beard (on the face patch) and the 3D one, the mouth shut and forced open (FaceLayers.TestMouthOpen), the face's
        // layers stacked and drawn one by one: Facial Animation's mouth should show in the beard's gap.
        private static IEnumerator BeardTest()
        {
            Rand.PushState(20261113);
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
            Hold(pawn);
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            Note("Pawn: " + pawn.gender + ", head " + pawn.story.headType?.defName + ", body " + pawn.story.bodyType?.defName);
            string widen = LaunchEnv.Get("M3AT_WIDEN");   // HairBuilder.WidenEyes, to compare (the cache keeps the first built)
            if (!string.IsNullOrEmpty(widen))
            {
                HairBuilder.WidenEyes = float.Parse(widen, System.Globalization.CultureInfo.InvariantCulture);
            }
            Note("Beards widened " + HairBuilder.WidenEyes + " at the eyes");
            BeardMode mode = SettingsMod.Settings.beardMode;
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            lookDistance = 1.0f;
            lookHeight = 0.95f;
            lookPitch = 10f;
            Look(pawn, 0f);
            string only = LaunchEnv.Get("M3AT_BEARDS");   // other beards' defNames, comma separated
            string[] names = string.IsNullOrEmpty(only) ? new[] { "Circle", "Anchor", "Full", "Moustache", "MuttonChops", "SideWhiskers", "Wizard" }
                : only.Split(',');
            foreach (string name in names)
            {
                BeardDef def = DefDatabase<BeardDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note("no " + name);
                    continue;
                }
                pawn.style.beardDef = def;
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                foreach (BeardMode m in new[] { BeardMode.Flat, BeardMode.ThreeD })
                {
                    SettingsMod.Settings.beardMode = m;
                    yield return Ticks(3, "beard", pawn);
                    yield return WaitReal(3f);   // the 3D beard built
                    yield return Ticks(3, "beard", pawn);
                    string tag = name + "_" + (m == BeardMode.Flat ? "flat" : "3d");
                    FaceLayers.TestMouthOpen = false;
                    yield return Shot(tag + "_shut");
                    FaceLayers.TestMouthOpen = true;
                    yield return Ticks(2, "beard", pawn);
                    yield return Shot(tag + "_open");
                    FaceLayers.StackLayers = false;
                    yield return Ticks(2, "beard", pawn);
                    yield return Shot(tag + "_open_layers");
                    FaceLayers.StackLayers = true;
                    FaceLayers.TestMouthOpen = false;
                }
            }
            SettingsMod.Settings.beardMode = mode;
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            Note("Look: the mouth (shut, then open) in the gap between the moustache and the chin beard of Circle and Anchor, under Moustache, the same in _flat and _3d and in _open and _open_layers.");
        }

        // Flat beards painted on their own patch round the jaw (FlatBeards.cs) against the sprite laid on the face patch as
        // before (the Beards option's 2D sprite) and the 3D beard: a man with nothing on, bald and then in a short
        // hairstyle, in each beard from the front, 45 degrees and the side close up, and from further off at a play-like
        // pitch. M3AT_BEARDS: other defNames, comma separated.
        private static IEnumerator PaintedBeardTest()
        {
            Rand.PushState(20261208);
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
            Hold(pawn);
            Note("Pawn: " + pawn.gender + ", head " + pawn.story.headType?.defName + ", body " + pawn.story.bodyType?.defName);
            BeardMode mode = SettingsMod.Settings.beardMode;
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            string only = LaunchEnv.Get("M3AT_BEARDS");
            string[] names = string.IsNullOrEmpty(only)
                ? new[] { "Full", "MuttonChops", "SideWhiskers", "Stubble", "Circle", "Anchor", "Moustache", "Boxed", "Wizard" }
                : only.Split(',');
            // M3AT_BEARD_HOWS: which drawings, comma separated, of old (the 2D sprite), was (painted as before
            // 2026-12-09, without the cheek line), painted and 3d.
            string howsOnly = LaunchEnv.Get("M3AT_BEARD_HOWS");
            string[] hows = string.IsNullOrEmpty(howsOnly) ? new[] { "old", "painted", "3d" } : howsOnly.Split(',');
            HairDef bald = DefDatabase<HairDef>.GetNamedSilentFail("Bald");
            HairDef hair = DefDatabase<HairDef>.GetNamedSilentFail("Mop") ?? pawn.story.hairDef;
            foreach (HairDef h in new[] { bald, hair })
            {
                if (h == null)
                {
                    continue;
                }
                pawn.story.hairDef = h;
                foreach (string name in names)
                {
                    BeardDef def = DefDatabase<BeardDef>.GetNamedSilentFail(name);
                    if (def == null)
                    {
                        Note("no " + name);
                        continue;
                    }
                    pawn.style.beardDef = def;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    foreach (string how in hows)
                    {
                        SettingsMod.Settings.beardMode = how == "3d" ? BeardMode.ThreeD : how == "old" ? BeardMode.Sprite : BeardMode.Flat;
                        HairBuilder.CheekLine = how != "was";
                        yield return Ticks(3, "paintedbeard", pawn);
                        if (how == "3d")
                        {
                            yield return WaitReal(3f);   // the 3D beard built
                            yield return Ticks(3, "paintedbeard", pawn);
                        }
                        string tag = h.defName + "_" + name + "_" + how;
                        lookDistance = 1.0f;
                        lookHeight = 0.95f;
                        lookPitch = 10f;
                        foreach (float yaw in new[] { 0f, 45f })   // each Shot also takes one 90 degrees round
                        {
                            Look(pawn, yaw);
                            yield return Ticks(1, "paintedbeard", pawn);
                            yield return Shot(tag + "_" + (int)yaw);
                        }
                        lookDistance = 3f;
                        lookHeight = 0.8f;
                        lookPitch = 45f;
                        Look(pawn, 20f);
                        yield return Ticks(1, "paintedbeard", pawn);
                        yield return Shot(tag + "_play");
                    }
                }
            }
            SettingsMod.Settings.beardMode = mode;
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            lookYaw = 0f;
            HairBuilder.CheekLine = true;
            Note("Look: _painted against _was (the cheek line, 2026-12-09) and _old: no black band under the jaw, no smear or slicing at the sides, sideburns running past the ear to the hair (MuttonChops, SideWhiskers, Boxed), stubble as specks not a black shape; _play: the beard still reads at play distance.");
        }

        // The painted flat beard's texturing (its tone and sheen, FlatBeards.cs) in a range of hair colours: a bald man in
        // Full, MuttonChops, Moustache, Circle and Stubble (M3AT_BEARDS), black, dark brown, brown, auburn, blonde and grey,
        // close from the front and 45 degrees and from 3 cells at 45 degrees pitch.
        private static IEnumerator BeardColoursTest()
        {
            Rand.PushState(20261208);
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
            Hold(pawn);
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            BeardMode mode = SettingsMod.Settings.beardMode;
            SettingsMod.Settings.beardMode = BeardMode.Flat;
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            Color hairWas = pawn.story.HairColor;
            string only = LaunchEnv.Get("M3AT_BEARDS");
            string[] names = string.IsNullOrEmpty(only) ? new[] { "Full", "MuttonChops", "Moustache", "Circle", "Stubble" } : only.Split(',');
            var colours = new[]
            {
                ("black", new Color(0.12f, 0.1f, 0.09f)), ("darkbrown", new Color(0.28f, 0.17f, 0.1f)), ("brown", new Color(0.5f, 0.28f, 0.14f)),
                ("auburn", new Color(0.6f, 0.27f, 0.12f)), ("blonde", new Color(0.85f, 0.7f, 0.45f)), ("grey", new Color(0.72f, 0.72f, 0.72f)),
            };
            foreach (string name in names)
            {
                BeardDef def = DefDatabase<BeardDef>.GetNamedSilentFail(name);
                if (def == null)
                {
                    Note("no " + name);
                    continue;
                }
                pawn.style.beardDef = def;
                foreach (var (label, colour) in colours)
                {
                    pawn.story.HairColor = colour;
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    yield return Ticks(3, "beardcolours", pawn);
                    lookDistance = 1.0f;
                    lookHeight = 0.95f;
                    lookPitch = 10f;
                    Look(pawn, 0f);
                    yield return Ticks(1, "beardcolours", pawn);
                    yield return Shot(name + "_" + label + "_0");   // and from 90 degrees round
                    Look(pawn, 45f);
                    yield return Ticks(1, "beardcolours", pawn);
                    yield return Shot(name + "_" + label + "_45");
                    lookDistance = 3f;
                    lookHeight = 0.8f;
                    lookPitch = 45f;
                    Look(pawn, 20f);
                    yield return Ticks(1, "beardcolours", pawn);
                    yield return Shot(name + "_" + label + "_play");
                }
            }
            pawn.story.HairColor = hairWas;
            SettingsMod.Settings.beardMode = mode;
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            lookYaw = 0f;
            Note("Look: the beard's sheen (a band of light strands near the top of each mass) and its darker ends show on black and dark brown hair as on the lighter ones; no patch of it reads as a smudge.");
        }

        // Facial Animation skin types drawn round the mouth and jaw (Wanted: A facial anim. Extension's stubble, run with
        // M3AT_ADD_MODS="stom13.wantedfacialanim.fr"; M3AT_SKINS for other defNames, comma separated), each on a bald man
        // with no beard, close from the front, from below (as a freecam often sees a face) and at IsoRim's pitch, then
        // the skin type he had. Each is set on FA's skin controller by name and its textures reloaded.
        private static IEnumerator StubbleTest()
        {
            Rand.PushState(20261129);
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
            Hold(pawn);
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            pawn.style.beardDef = BeardDefOf.NoBeard;
            pawn.gender = Gender.Male;   // the stubble is for men only (its textures are in Male folders alone)
            pawn.story.headType = DefDatabase<HeadTypeDef>.GetNamedSilentFail("Male_AverageNormal") ?? pawn.story.headType;
            pawn.story.skinColorOverride = new Color(0.96f, 0.84f, 0.72f);   // light, so the stubble shows
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            Look(pawn, 0f);
            yield return Ticks(3, "stubble", pawn);   // FA's controllers set up on the first draws
            ThingComp skin = pawn.AllComps.FirstOrDefault(c => c.GetType().Name == "SkinControllerComp");
            if (skin == null)
            {
                Note("no Facial Animation skin controller on the pawn");
                yield break;
            }
            Type st = skin.GetType();
            PropertyInfo byName = st.GetProperty("FaceTypeDefName");
            MethodInfo dirty = st.GetMethod("SetDirty"), reload = st.GetMethod("ReloadIfNeed");
            string had = (string)byName.GetValue(skin);
            Note("Pawn: " + pawn.gender + ", head " + pawn.story.headType?.defName + ", skin type " + had);
            string only = LaunchEnv.Get("M3AT_SKINS");
            List<string> names = new List<string>(string.IsNullOrEmpty(only) ? new[] { "SkinUnshavenA_M", "SkinUnshavenB_M" } : only.Split(','));
            names.Add(had);
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            lookDistance = 0.9f;
            lookHeight = 0.95f;
            foreach (string name in names)
            {
                byName.SetValue(skin, name);
                if ((string)byName.GetValue(skin) != name)
                {
                    Note("no skin type " + name);
                    continue;
                }
                dirty.Invoke(skin, null);
                reload.Invoke(skin, null);
                Note(name + ": FA faces " + FaceTypesOf(pawn));
                foreach (float p in new[] { 10f, -20f, LookPitch })
                {
                    lookPitch = p;
                    Look(pawn, 0f);
                    yield return Ticks(3, "stubble", pawn);
                    yield return Shot(name + "_pitch" + Mathf.RoundToInt(p));
                    if (p < 0f)
                    {
                        FaceLayers.StackLayers = false;   // the layers drawn one by one (MarusFace) as well as stacked
                        yield return Ticks(2, "stubble", pawn);
                        yield return Shot(name + "_pitch" + Mathf.RoundToInt(p) + "_layers");
                        FaceLayers.StackLayers = true;
                        FaceLayers.TestNoUnder = true;   // as before the overlays faded where the patch turns under
                        yield return Ticks(2, "stubble", pawn);
                        yield return Shot(name + "_pitch" + Mathf.RoundToInt(p) + "_nofade");
                        FaceLayers.TestNoUnder = false;
                    }
                }
            }
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            Note("Look: the stubble on the jaw and round the mouth, as on Facial Animation's own head (FaceAreas.cs).");
        }

        // Hairstyles with a fringe, worn in turn by one pawn with no beard, to see where each fringe ends against the eyes
        // (HairBuilder's row mapping): close from the front, from three quarters, and at IsoRim's own pitch. A style is
        // found by defName or by the end of its texPath (a mod's, AFUf040 or LongE); one not loaded is noted and passed.
        // The hair cache keeps what was built, so compare runs across a HairBuilder.Version change. beardhair: the same
        // pictures of styles that draw a beard into the hair's own sprites, which the builder clears (Beardless).
        private static readonly string[] FringeStyles = { "Bob", "Mop", "Pigtails", "Curly", "Burgundy", "Wavy", "FancyBun", "Princess", "Mary", "Lisa", "LongE", "AFUf040", "AFUf017", "AFUf011" };
        // flarehair: the styles HairBuilder.Flared changes most, and some it should leave alone, also from the side and the
        // back three quarters (around).
        private static readonly string[] FlareStyles = { "Ponytails", "Pigtails", "twinB", "side_ponyA", "twinC", "twinD", "AFUf081", "AFUf009", "AFUf023", "Locks", "LongA", "FancyBun", "Afro" };
        private static IEnumerator FringeTest(string tag = "fringe", string[] styles = null, string look = null, bool around = false)
        {
            Rand.PushState(20261120);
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
            Hold(pawn);
            pawn.style.beardDef = BeardDefOf.NoBeard;
            string colour = LaunchEnv.Get("M3AT_HAIR_COLOUR");   // r,g,b in 0..1: a lighter colour shows the hair's shape (devlog pictures)
            if (!string.IsNullOrEmpty(colour))
            {
                string[] c = colour.Split(',');
                pawn.story.HairColor = new Color(float.Parse(c[0], System.Globalization.CultureInfo.InvariantCulture), float.Parse(c[1], System.Globalization.CultureInfo.InvariantCulture), float.Parse(c[2], System.Globalization.CultureInfo.InvariantCulture));
            }
            Note("Pawn: " + pawn.gender + ", head " + pawn.story.headType?.defName + ", body " + pawn.story.bodyType?.defName + "; HairBuilder version " + HairBuilder.Version + ", eye match " + HairBuilder.EyeMatch + ", flare " + HairBuilder.FlareMode + " (lock " + HairBuilder.FlareMinLock + ")");
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            bool views = oneView;
            oneView = true;
            Look(pawn, 0f);
            foreach (string name in styles ?? FringeStyles)
            {
                HairDef hair = DefDatabase<HairDef>.GetNamedSilentFail(name)
                    ?? DefDatabase<HairDef>.AllDefs.FirstOrDefault(h => h.texPath != null && h.texPath.EndsWith("/" + name));
                if (hair == null)
                {
                    Note("no hairstyle " + name);
                    continue;
                }
                pawn.story.hairDef = hair;
                pawn.Drawer.renderer.SetAllGraphicsDirty();
                lookDistance = 1.0f;
                lookHeight = 0.95f;
                lookPitch = 10f;
                lookYaw = 0f;
                yield return Ticks(3, tag, pawn);
                yield return WaitReal(4f);   // its hair built
                yield return Ticks(3, tag, pawn);
                yield return Shot(name + "_front");
                lookYaw = 35f;
                yield return Shot(name + "_three_quarter");
                if (around)
                {
                    lookYaw = 90f;
                    yield return Shot(name + "_side");
                    lookYaw = 145f;
                    yield return Shot(name + "_back_three_quarter");
                    lookYaw = 180f;
                    yield return Shot(name + "_back");
                }
                lookDistance = 2.2f;
                lookHeight = 0.8f;
                lookPitch = 55f;
                lookYaw = 0f;
                yield return Shot(name + "_game");
            }
            oneView = views;
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            lookYaw = 0f;
            Note(look ?? "Look: where each fringe ends against the eyes and brows (_front), compared with the style's sprite.");
        }

        // The face tool (FaceTuning.cs): a bald pawn close up from the front, its face as drawn, then its eyes' mod's face
        // moved up and enlarged and its mouth moved down and enlarged, stacked and drawn a layer at a time (the pairs should
        // match), noting which mod each of its parts was found in. The settings are put back after, never written.
        // facepins: a tuned face mod keeps the automatic fit it was tuned on (FacePins.cs). A Wolfein (its own face mod,
        // fitted) and a human: an old tuning of the race's mod (no pin) is cleared; an old one of the human's mod is kept and
        // pinned to no fit; a new tuning of the race's mod pins the fit it is drawn with; a change to the measuring leaves the
        // pinned face as it was and moves an untuned one; Back to automatic (its tuning reset) unpins it. Wants Wolfein Race
        // and its Facial Animation mod.
        private static IEnumerator FacePinsTest()
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail("Wolfein_Race");
            PawnKindDef kind = def == null ? null : DefDatabase<PawnKindDef>.AllDefs.FirstOrDefault(k => k.race == def);
            if (kind == null)
            {
                Check("facepins", false, "no Wolfein_Race (its mod off?)");
                yield break;
            }
            Settings s = SettingsMod.Settings;
            bool otherRacesWas = s.otherRaces;
            s.otherRaces = true;
            WalkFigures.OtherRacesChanged();
            Dictionary<string, Vector3> faces = new Dictionary<string, Vector3>(s.faceTunes), mouths = new Dictionary<string, Vector3>(s.mouthTunes), fits = new Dictionary<string, Vector3>(s.faceFits);
            Dictionary<string, Vector2> rows = new Dictionary<string, Vector2>(s.faceFitRows);
            s.faceTunes.Clear();
            s.mouthTunes.Clear();
            s.faceFits.Clear();
            s.faceFitRows.Clear();
            Pawn wolf = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kind, Faction.OfPlayer, forceGenerateNewPawn: true));
            wolf.equipment.DestroyAllEquipment();
            Spawn(wolf, middle);
            wolf.Rotation = Rot4.South;
            Hold(wolf);
            Pawn human = NewPawn(middle + new IntVec3(2, 0, 0), null);
            Hold(human);
            Look(wolf, 0f);
            yield return Ticks(5, "facepins", wolf);
            string wolfMod = FaceLayers.TestEyeModOf(def);
            string humanMod = FaceLayers.TestEyeModOf(ThingDefOf.Human);
            float measured = FaceLayers.TestRaceEyeScale(def);
            Note("Wolfein's eyes from " + wolfMod + ", measured scale " + measured.ToString("F2") + "; the human's from " + humanMod);
            Check("mods found", wolfMod != null && humanMod != null && wolfMod != humanMod, wolfMod + " / " + humanMod);
            if (wolfMod == null || humanMod == null)
            {
                yield break;
            }
            // Old tunings, unpinned.
            s.faceTunes[wolfMod] = new Vector3(0f, 0.02f, 1.1f);
            s.faceTunes[humanMod] = new Vector3(0f, 0.01f, 1.05f);
            yield return Ticks(3, "facepins", wolf);
            Check("old race tuning cleared", !s.faceTunes.ContainsKey(wolfMod) && !s.faceFits.ContainsKey(wolfMod), "tuned " + s.faceTunes.ContainsKey(wolfMod));
            Vector3 humanFit;
            Check("old human tuning kept, pinned to no fit", s.faceTunes.ContainsKey(humanMod) && s.faceFits.TryGetValue(humanMod, out humanFit) && Mathf.Abs(humanFit.x - 1f) < 1e-4f,
                "tuned " + s.faceTunes.ContainsKey(humanMod) + ", pinned " + s.faceFits.ContainsKey(humanMod));
            // A new tuning, as the tool makes it: pinned to the fit drawn now.
            s.faceTunes[wolfMod] = new Vector3(0f, 0.01f, 1.0f);
            FaceLayers.Pin(wolf, wolfMod);
            Vector3 pinned;
            s.faceFits.TryGetValue(wolfMod, out pinned);
            Check("new tuning pinned to the fit drawn", Mathf.Abs(pinned.x - measured) < 1e-4f, "pinned scale " + pinned.x.ToString("F2") + ", measured " + measured.ToString("F2"));
            yield return Ticks(2, "facepins", wolf);
            yield return Shot("tuned");
            // The measuring changes (an update): the tuned face keeps its pinned fit.
            FaceLayers.TestSetRaceEyeScale(def, measured * 0.7f);
            yield return Ticks(3, "facepins", wolf);
            float drawn;
            FaceLayers.TestEyeScales.TryGetValue(wolf.thingIDNumber, out drawn);
            Check("pinned face ignores a new fit", Mathf.Abs(drawn - measured) < 1e-4f, "drawn " + drawn.ToString("F2") + ", pinned " + measured.ToString("F2"));
            // Back to automatic: the tuning reset unpins it, and it takes the new fit.
            s.faceTunes.Remove(wolfMod);
            FaceLayers.Unpin(wolfMod);
            yield return Ticks(3, "facepins", wolf);
            FaceLayers.TestEyeScales.TryGetValue(wolf.thingIDNumber, out drawn);
            Check("untuned face follows the new fit", Mathf.Abs(drawn - measured * 0.7f) < 1e-4f && !s.faceFits.ContainsKey(wolfMod), "drawn " + drawn.ToString("F2"));
            yield return Shot("automatic_new_fit");
            FaceLayers.TestSetRaceEyeScale(def, measured);
            s.faceTunes.Clear();
            s.mouthTunes.Clear();
            s.faceFits.Clear();
            s.faceFitRows.Clear();
            foreach (KeyValuePair<string, Vector3> k in faces) s.faceTunes[k.Key] = k.Value;
            foreach (KeyValuePair<string, Vector3> k in mouths) s.mouthTunes[k.Key] = k.Value;
            foreach (KeyValuePair<string, Vector3> k in fits) s.faceFits[k.Key] = k.Value;
            foreach (KeyValuePair<string, Vector2> k in rows) s.faceFitRows[k.Key] = k.Value;
            s.otherRaces = otherRacesWas;
            WalkFigures.OtherRacesChanged();
            s.Write();   // the player's tunings back in the file too, which clearing the old one wrote over
        }

        private static IEnumerator FaceTuneTest()
        {
            Rand.PushState(20261120);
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
            Hold(pawn);
            pawn.story.hairDef = DefDatabase<HairDef>.GetNamedSilentFail("Bald") ?? pawn.story.hairDef;
            pawn.style.beardDef = BeardDefOf.NoBeard;
            pawn.Drawer.renderer.SetAllGraphicsDirty();
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            lookDistance = 1.0f;
            lookHeight = 0.95f;
            lookPitch = 10f;
            Look(pawn, 0f);
            FaceLayers.TuneWatched = pawn;
            Settings s = SettingsMod.Settings;
            Dictionary<string, Vector3> faces = new Dictionary<string, Vector3>(s.faceTunes), mouths = new Dictionary<string, Vector3>(s.mouthTunes);
            s.faceTunes.Clear();
            s.mouthTunes.Clear();
            yield return Ticks(5, "facetune", pawn);
            FaceLayers.TakeTuneNotes();
            List<KeyValuePair<FaceLayers.FaceMod, List<string>>> notes = new List<KeyValuePair<FaceLayers.FaceMod, List<string>>>(FaceLayers.TuneNotes);
            foreach (KeyValuePair<FaceLayers.FaceMod, List<string>> n in notes)
            {
                Note("Face mod " + n.Key.key + " (" + (n.Key.label ?? "unknown") + "): " + string.Join(", ", n.Value));
            }
            Check("every face part's mod found", notes.Count > 0 && notes.All(n => n.Key.key != "?"), notes.Count + " mods");
            string eyes = notes.Where(n => n.Value.Contains("Eyeball")).Select(n => n.Key.key).FirstOrDefault();
            string mouth = notes.Where(n => n.Value.Contains("Mouth")).Select(n => n.Key.key).FirstOrDefault();
            yield return Shot("untuned");
            FaceLayers.StackLayers = false;
            yield return Ticks(2, "facetune", pawn);
            yield return Shot("untuned_layers");
            FaceLayers.StackLayers = true;
            if (eyes != null)
            {
                s.faceTunes[eyes] = new Vector3(0f, 0.05f, 1.3f);
                yield return Ticks(2, "facetune", pawn);
                yield return Shot("eyes_mod_up_bigger");
                FaceLayers.StackLayers = false;
                yield return Ticks(2, "facetune", pawn);
                yield return Shot("eyes_mod_up_bigger_layers");
                FaceLayers.StackLayers = true;
                s.faceTunes.Clear();
            }
            if (mouth != null)
            {
                // The mouth's mod's whole face moved with no mouth numbers of its own: the mouth goes with the face (it
                // once vanished here, its missing numbers read as a size of none).
                s.faceTunes[mouth] = new Vector3(0.02f, 0.02f, 1.1f);
                yield return Ticks(2, "facetune", pawn);
                yield return Shot("mouth_mod_face_moved");
                s.faceTunes.Clear();
                s.mouthTunes[mouth] = new Vector3(0.02f, 0.02f, 1.4f);
                yield return Ticks(2, "facetune", pawn);
                yield return Shot("mouth_up_bigger");
                FaceLayers.StackLayers = false;
                yield return Ticks(2, "facetune", pawn);
                yield return Shot("mouth_up_bigger_layers");
                FaceLayers.StackLayers = true;
            }
            s.faceTunes.Clear();
            s.mouthTunes.Clear();
            foreach (KeyValuePair<string, Vector3> kv in faces) { s.faceTunes[kv.Key] = kv.Value; }
            foreach (KeyValuePair<string, Vector3> kv in mouths) { s.mouthTunes[kv.Key] = kv.Value; }
            FaceLayers.TuneWatched = null;
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            Note("Look: eyes_mod_up_bigger has every part of the eyes' mod moved up and larger than untuned (other mods' parts where they were), mouth_mod_face_moved the brows and mouth higher and a little larger, the mouth still there; mouth_up_bigger the mouth alone higher, a little to the pawn's right and larger; each _layers picture the same as the one before it.");
        }

        private static IEnumerator FaceAbTest()
        {
            List<Pawn> pawns = new List<Pawn>();
            for (int i = 0; i < 4; i++)
            {
                Pawn pawn = NewPawn(middle + new IntVec3(2 * i - 3, 0, 0), null);
                Hold(pawn);
                pawns.Add(pawn);
            }
            yield return WaitReal(4f);   // their hair built
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            lookPitch = 20f;
            lookDistance = 1.3f;
            lookHeight = 1.0f;
            for (int k = 0; k < pawns.Count; k++)
            {
                Look(pawns[k], 0f);
                for (int sample = 0; sample < 3; sample++)
                {
                    yield return Ticks(40 + 37 * sample, "faceab", pawns[k]);
                    FaceLayers.StackLayers = true;
                    yield return Shot("p" + k + "_s" + sample + "_stacked");
                    FaceLayers.StackLayers = false;
                    yield return Shot("p" + k + "_s" + sample + "_layers");
                    FaceLayers.StackLayers = true;
                }
            }
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            Note("Look: each _stacked picture the same as the _layers one after it: the eyes, lids, brows, mouth and blush in the same places and colours.");
        }

        // The same check through what Facial Animation and its Experimentals animate: a pawn put in each state in turn, its
        // face taken stacked and a draw per layer the same frame, three times over the state's animation. Also the stacked
        // drawing's own odd cases: a missing eye (its halves cut, the closed lid on its own), a wound on the eye (drawn a
        // layer at a time), the pig snout (the lowered mouth) and red eyes (Facial Animation's colours reloaded).
        private static IEnumerator FaceAnimTest(string only)
        {
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            string[] cases = { "idle", "drafted", "eating", "pain", "naked", "gloomy", "hopeless", "cheerful", "asleep", "anaesthetic", "painshock",
                "missing_eye", "eye_wound", "pig_snout", "red_eyes" };
            foreach (string what in cases)
            {
                if (only != null && what != only)
                {
                    continue;
                }
                Pawn pawn = NewPawn(middle, null);
                Pawn other = null;
                Hold(pawn);
                bool lying = false;
                string skipped = null;
                switch (what)
                {
                    case "drafted":
                        pawn.drafter.Drafted = true;
                        break;
                    case "talking":
                        other = NewPawn(middle + new IntVec3(1, 0, 0), null);   // beside it, out of the camera's way
                        Hold(other);
                        pawn.Rotation = Rot4.South;
                        other.Rotation = Rot4.West;
                        break;
                    case "eating":
                        if (pawn.needs.food != null)
                        {
                            pawn.needs.food.CurLevel = 0.05f;
                        }
                        Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + new IntVec3(1, 0, 0));
                        pawn.jobs.StartJob(JobMaker.MakeJob(JobDefOf.Ingest, meal), JobCondition.InterruptForced);
                        break;
                    case "pain":
                        // Pain 0.5 (Experimentals' tears from 0.4), short of the pain shock that downs it at 0.8.
                        for (int k = 0; k < 40 && pawn.health.hediffSet.PainTotal < 0.5f && !pawn.Downed; k++)
                        {
                            FaceHurt(pawn, 1, 3f);
                        }
                        break;
                    case "naked":
                        pawn.apparel.DestroyAll();
                        break;
                    case "gloomy":
                    case "hopeless":
                    case "cheerful":
                        break;   // the mood is set before each sample, below
                    case "asleep":
                        Thing bed = ThingMaker.MakeThing(ThingDef.Named("Bed"), ThingDefOf.WoodLog);
                        bed.SetFaction(Faction.OfPlayer);
                        Building_Bed b = (Building_Bed)Spawn(bed, middle + new IntVec3(0, 0, 2), Rot4.North);
                        b.TryGetComp<CompAssignableToPawn>().TryAssignPawn(pawn);
                        if (pawn.needs.rest != null)
                        {
                            pawn.needs.rest.CurLevel = 0.05f;
                        }
                        pawn.jobs.Notify_TuckedIntoBed(b);
                        lying = true;
                        break;
                    case "anaesthetic":
                        pawn.health.AddHediff(HediffDefOf.Anesthetic);
                        lying = true;
                        break;
                    case "painshock":
                        FaceHurt(pawn, 12, 9f);
                        lying = true;
                        break;
                    case "missing_eye":
                    case "eye_wound":
                        BodyPartRecord eye = pawn.health.hediffSet.GetNotMissingParts().FirstOrDefault(p => p.def.defName == "Eye");
                        if (eye == null)
                        {
                            skipped = "no eye part";
                        }
                        else if (what == "missing_eye")
                        {
                            pawn.health.AddHediff(HediffDefOf.MissingBodyPart, eye);
                        }
                        else
                        {
                            Hediff_Injury cut = (Hediff_Injury)HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamed("Cut"), pawn, eye);
                            cut.Severity = 3f;
                            pawn.health.AddHediff(cut);
                        }
                        break;
                    case "pig_snout":
                    case "red_eyes":
                        GeneDef gene = DefDatabase<GeneDef>.GetNamedSilentFail(what == "pig_snout" ? "Nose_Pig" : "Eyes_Red");
                        if (gene == null || pawn.genes == null)
                        {
                            skipped = "no " + (what == "pig_snout" ? "Nose_Pig" : "Eyes_Red") + " gene (Biotech)";
                        }
                        else
                        {
                            pawn.genes.AddGene(gene, true);
                        }
                        break;
                }
                if (skipped != null)
                {
                    Note(what + ": skipped, " + skipped);
                    DestroyAll(pawn, other);
                    continue;
                }
                yield return WaitReal(3f);   // its hair built
                for (int sample = 0; sample < 3; sample++)
                {
                    // (Downed where it stood it falls as a ragdoll: let it settle first.)
                    if (other != null)
                    {
                        // A word each sample, so the mouth has something to say (Facial Animation's talking).
                        pawn.interactions.TryInteractWith(other, InteractionDefOf.Chitchat);
                    }
                    // Mood as Experimentals reads it (its share of the most), held there, as it drifts back to what the thoughts make it.
                    float mood = what == "gloomy" ? 0.3f : what == "hopeless" ? 0.1f : what == "cheerful" ? 0.9f : -1f;
                    if (mood >= 0f && pawn.needs.mood != null)
                    {
                        pawn.needs.mood.CurLevelPercentage = mood;
                    }
                    yield return Ticks(sample == 0 ? (what == "painshock" ? 600 : 130) : 65, "faceanim " + what, pawn);
                    Note(what + " " + sample + ": " + FaceLayers.FaState(pawn));
                    // Framed on the face: from the front standing, from above the head lying on its back.
                    lookAt = pawn.DrawPos;
                    // (In bed the head lies at the bed's north end: seen from beyond it, looking back down the bed.)
                    lookYaw = what == "asleep" ? 180f : lying ? 0f : 180f + pawn.Rotation.AsAngle;
                    lookPitch = what == "asleep" ? 50f : lying ? 70f : 20f;
                    lookDistance = what == "painshock" ? 2.2f : lying ? 1.2f : 1.3f;
                    lookHeight = lying ? 0.3f : 1.0f;
                    FaceLayers.StackLayers = true;
                    yield return Shot(what + "_" + sample + "_stacked");
                    FaceLayers.StackLayers = false;
                    yield return Shot(what + "_" + sample + "_layers");
                    FaceLayers.StackLayers = true;
                }
                Probe("faceanim " + what + " end", pawn);
                DestroyAll(pawn, other);
            }
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            Note("Look: each _stacked picture the same as the _layers one after it, in every state: blinking and looking about, drafted, talking, eating, pain, the naked blush, sad, asleep, unconscious, downed in pain, a missing eye, a wounded eye, the pig snout's lowered mouth and red eyes.");
        }

        // Every Facial Animation animation both mods define, played on one pawn as its face editor previews them, its face
        // taken stacked and a draw per layer the same frame: tears, blush, sweat, cold, the moods, the mouth shapes, flinching.
        private static IEnumerator FaceShapesTest(string[] only)
        {
            float distance = lookDistance, pitch = lookPitch, height = lookHeight;
            Pawn pawn = NewPawn(middle, null);
            Hold(pawn);
            yield return WaitReal(3f);   // its hair built
            lookAt = pawn.DrawPos;
            lookYaw = 0f;
            lookPitch = 20f;
            lookDistance = 1.3f;
            lookHeight = 1.0f;
            List<string> all = only != null ? new List<string>(only) : FaceLayers.FaAnimations();
            int[] at = only != null ? new[] { 1, 4, 15 } : new[] { 1 };   // ticks into it each picture is taken at
            Note(all.Count + " animations: " + string.Join(", ", all));
            yield return Shot("neutral_stacked");
            foreach (string anim in all)
            {
                // From the next tick, then that one tick stepped: a one-tick animation shows and is held, the game paused.
                if (!FaceLayers.FaPlay(pawn, Find.TickManager.TicksGame + 1, anim))
                {
                    Note(anim + ": wouldn't play");
                    continue;
                }
                int done = 0;
                foreach (int t in at)
                {
                    yield return Ticks(t - done, "faceshapes " + anim, pawn);
                    done = t;
                    Note(anim + " +" + t + ": " + FaceLayers.FaState(pawn));
                    FaceLayers.StackLayers = true;
                    yield return Shot(anim + "_t" + t + "_stacked");
                    FaceLayers.StackLayers = false;
                    yield return Shot(anim + "_t" + t + "_layers");
                    FaceLayers.StackLayers = true;
                }
            }
            lookDistance = distance;
            lookPitch = pitch;
            lookHeight = height;
            Note("Look: each _stacked picture the same as its _layers one, and each animation's face different from neutral where it changes the face.");
        }

        private static int hurtNext;

        private static void FaceHurt(Pawn pawn, int count, float severity)
        {
            List<BodyPartRecord> parts = pawn.health.hediffSet.GetNotMissingParts().Where(p => p.depth == BodyPartDepth.Outside && p.def.hitPoints >= 20 && p.def.defName != "Eye").ToList();
            for (int i = 0; i < count && parts.Count > 0; i++)
            {
                hurtNext++;   // each cut on another part, so none is cut away
                Hediff_Injury cut = (Hediff_Injury)HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamed("Cut"), pawn, parts[(hurtNext * 5) % parts.Count]);
                cut.Severity = severity;
                pawn.health.AddHediff(cut);
            }
        }

        private static void DestroyAll(params Pawn[] pawns)
        {
            foreach (Pawn p in pawns)
            {
                if (p != null && !p.Destroyed)
                {
                    p.Destroy();
                }
            }
        }

        // N of IsoRim's -isorimseed=N (Api 72), which autotest.sh passes; called only on version 72 or later.
        [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
        private static int? HarnessSeedOrNull() => IsoRim.Api.HarnessSeed;

        // IsoRim's 3D explosions (Api 74) beside the chibi: a frag-sized blast watched from a few cells off (the fireball
        // through its life, pictures at set ticks), a shell-sized one on two colonists (the burst with the flings and
        // ragdolls), and a flame blast, which IsoRim leaves flat. The bursts age on game ticks, so stepping holds each still.
        private static IEnumerator ExplodeTest()
        {
            float distanceWas = lookDistance, heightWas = lookHeight, pitchWas = lookPitch;
            lookDistance = 9f;
            lookHeight = 0.8f;
            lookPitch = 24f;
            int madeBefore = IsoRim.Api.Dev.ExplosionBursts, heldBefore = IsoRim.Api.Dev.ExplosionFlecksHeld;

            // 1. Watched: a frag grenade's blast (Bomb, 1.9 cells) four cells from a colonist standing, out of its reach.
            IntVec3 blast = middle + new IntVec3(1, 0, 0);
            Pawn watcher = NewPawn(middle + new IntVec3(-4, 0, 0), null);
            Hold(watcher);
            watcher.Rotation = Rot4.East;
            lookAt = blast.ToVector3Shifted();
            lookYaw = 0f;
            yield return WaitReal(3f);   // its hair built
            yield return Shot("watch_before");
            GenExplosion.DoExplosion(blast, map, 1.9f, DamageDefOf.Bomb, null);
            int born = Find.TickManager.TicksGame, live = 0, drawn = 0, lasted = -1;
            int[] at = { 1, 4, 10, 20, 40, 70, 110 };
            foreach (int t in at)
            {
                yield return Ticks(born + t - Find.TickManager.TicksGame, "explode", null);
                live = Math.Max(live, IsoRim.Api.Dev.ExplosionBurstsLive);
                yield return Shot("watch_t" + t.ToString("D3"));
                drawn = Math.Max(drawn, IsoRim.Api.Dev.ExplosionPartsDrawn);
                Note("tick " + t + ": " + IsoRim.Api.Dev.ExplosionBurstsLive + " burst(s) alive, " + IsoRim.Api.Dev.ExplosionPartsDrawn + " parts drawn");
            }
            for (int i = 0; i < 600 && IsoRim.Api.Dev.ExplosionBurstsLive > 0; i++)
            {
                yield return Ticks(1, "explode", null);
            }
            lasted = IsoRim.Api.Dev.ExplosionBurstsLive == 0 ? Find.TickManager.TicksGame - born : -1;
            yield return Shot("watch_after");
            int made = IsoRim.Api.Dev.ExplosionBursts - madeBefore;
            Check("watched: a 3D burst made", made == 1, made + " made (0: IsoRim's \"3D explosions\" option is off, or it failed; see the log)");
            Check("watched: the game's flash and dust flecks held back", IsoRim.Api.Dev.ExplosionFlecksHeld > heldBefore, (IsoRim.Api.Dev.ExplosionFlecksHeld - heldBefore) + " held");
            Check("watched: drawn", drawn > 0, "most parts drawn in a frame " + drawn);
            Check("watched: over", lasted > 0, lasted > 0 ? "gone after " + lasted + " ticks" : "still alive 600 ticks on");
            Check("watched: the colonist unhurt", !watcher.Dead && !watcher.Downed, watcher.Dead ? "dead" : watcher.Downed ? "downed" : "standing");

            // 2. Caught: a mortar shell's blast (Bomb, 2.9 cells) between two colonists, one a cell from it, one two cells.
            ClearPatch();
            ClearBodies();
            Pawn near = NewPawn(blast + new IntVec3(-1, 0, 0), null);
            Pawn far = NewPawn(blast + new IntVec3(0, 0, 2), null);
            Hold(near);
            Hold(far);
            lookAt = blast.ToVector3Shifted();
            yield return WaitReal(3f);
            yield return Shot("caught_before");
            IntVec3 nearFrom = near.Position, farFrom = far.Position;
            madeBefore = IsoRim.Api.Dev.ExplosionBursts;
            GenExplosion.DoExplosion(blast, map, 2.9f, DamageDefOf.Bomb, null, damAmount: 60);
            born = Find.TickManager.TicksGame;
            // Run at normal speed in short slices, paused for each picture: a ragdoll steps on frame time times the game's
            // speed, so stepped ticks alone leave the bodies standing as they were hit. The pictures go by the tick reached.
            foreach (int t in new[] { 2, 6, 14, 30, 60, 120, 240 })
            {
                int until = born + t;
                yield return Unpaused(null, () => Find.TickManager.TicksGame >= until, 10f);
                yield return Shot("caught_t" + (Find.TickManager.TicksGame - born).ToString("D3"));
            }
            Check("caught: a 3D burst made", IsoRim.Api.Dev.ExplosionBursts - madeBefore == 1, (IsoRim.Api.Dev.ExplosionBursts - madeBefore) + " made");
            Check("caught: the near colonist went down", near.Dead || near.Downed, near.Dead ? "dead" : near.Downed ? "downed" : "standing");
            IntVec3 nearNow = near.Dead && near.Corpse != null ? near.Corpse.Position : near.Position;
            IntVec3 farNow = far.Dead && far.Corpse != null ? far.Corpse.Position : far.Position;
            Note("near: " + (near.Dead ? "dead" : near.Downed ? "downed" : "standing") + ", " + nearFrom + " -> " + nearNow
                + "; far: " + (far.Dead ? "dead" : far.Downed ? "downed" : "standing") + ", " + farFrom + " -> " + farNow
                + " (flingBodies " + WalkFigures.FlingBodies + ", ragdolls " + WalkFigures.Ragdolls + ")");
            if (WalkFigures.FlingBodies && (near.Dead || near.Downed))
            {
                Check("caught: the near colonist thrown", nearNow != nearFrom, nearFrom + " -> " + nearNow);
            }

            // 3. Flat: a flame blast, which IsoRim leaves as the game's.
            ClearPatch();
            ClearBodies();
            lookAt = blast.ToVector3Shifted();
            madeBefore = IsoRim.Api.Dev.ExplosionBursts;
            GenExplosion.DoExplosion(blast, map, 1.9f, DamageDefOf.Flame, null, damAmount: 1);
            yield return Ticks(6, "explode", null);
            yield return Shot("flame_t006");
            Check("flame: left flat", IsoRim.Api.Dev.ExplosionBursts == madeBefore, (IsoRim.Api.Dev.ExplosionBursts - madeBefore) + " 3D bursts made");
            ClearBodies();
            Note("Look: in watch_t* the fireball swells and cools, smoke rises from its top and a dust ring spreads, next to the chibi "
                + "(outlines, light and sizes alike: the burst is about 1.9 cells across at most); in caught_t* the colonists thrown "
                + "and falling limp through the fire; flame_t006 the game's flat flame.");
            lookDistance = distanceWas;
            lookHeight = heightWas;
            lookPitch = pitchWas;
        }

        // Corpses and dropped things the patch's blasts left (ClearPatch moves pawns off and clears items, not corpses).
        private static void ClearBodies()
        {
            foreach (Thing t in new List<Thing>(map.listerThings.ThingsInGroup(ThingRequestGroup.Corpse)))
            {
                if (t.Position.InHorDistOf(middle, Clear + 6))
                {
                    t.Destroy();
                }
            }
        }

        private static IEnumerator HitFlashTest()
        {
            Pawn pawn = NewPawn(middle, null);
            Hold(pawn);
            Look(pawn, 0f);
            yield return WaitReal(3f);   // its hair built
            yield return Shot("before");
            pawn.TakeDamage(new DamageInfo(DamageDefOf.Blunt, 1f));
            float first = HitFlash.Of(pawn, false);
            Probe("hitflash", pawn);
            yield return Shot("hit_0");
            yield return Ticks(4, "hitflash", pawn);
            float mid = HitFlash.Of(pawn, false);
            yield return Shot("hit_4");
            yield return Ticks(6, "hitflash", pawn);
            yield return Shot("hit_10");
            yield return Ticks(10, "hitflash", pawn);
            float last = HitFlash.Of(pawn, false);
            yield return Shot("hit_20");
            Check("flash full on the hit", first > 0.8f, "HitFlash.Of " + first.ToString("F2"));
            Check("flash fading", mid > 0f && mid < first, "after 4 ticks " + mid.ToString("F2"));
            Check("flash gone after 20 ticks", last <= 0.001f, "after 20 ticks " + last.ToString("F2"));
            Note("Look: the figure is tinted red in hit_0, less in hit_4, none in hit_20; the outline never red.");
        }

        // The everyday life clips: a wave and a glance at a chat in passing (wave), a sad wander slumped (sad), patting at
        // the flames on itself while on fire (burning), a catatonic breakdown lying still rather than writhing
        // (catatonic), a lamp flicked by reaching to it (flick) and a generator and a campfire refuelled at their height
        // (refuel). only: one of those, or all.
        private static IEnumerator LivelyTest(string only)
        {
            if (only == null || only == "wave")
            {
                ClearPatch();
                Pawn a = NewPawn(middle + new IntVec3(-1, 0, 0), null);
                Pawn b = NewPawn(middle + new IntVec3(1, 0, 1), null);
                Hold(a);
                Hold(b);
                Look(a, 0f);
                yield return WaitReal(3f);
                bool done = a.interactions.TryInteractWith(b, InteractionDefOf.Chitchat);
                float wave = -1f, look = 0f, lookB = 0f;
                for (int i = 0; i < 8; i++)
                {
                    yield return Ticks(12, "wave", a);
                    wave = Mathf.Max(wave, Field<float>(a, "waveAt"));
                    look = Mathf.Max(look, Mathf.Abs(Field<float>(a, "look")));
                    lookB = Mathf.Max(lookB, Mathf.Abs(Field<float>(b, "look")));
                    if (i == 2 || i == 4)
                    {
                        yield return Shot("wave_t" + (i + 1) * 12);
                    }
                }
                Check("wave: interaction made", done, done ? "chitchat" : "the game refused it");
                Check("wave: played", wave > 0.3f, "waveAt reached " + wave.ToString("F2"));
                Check("wave: the initiator glances", look > 5f, look.ToString("F0") + " degrees");
                Check("wave: the recipient glances back", lookB > 5f, lookB.ToString("F0") + " degrees");
            }
            if (only == null || only == "sad")
            {
                ClearPatch();
                Pawn pawn = NewPawn(middle, null);
                Look(pawn, 0f);
                yield return WaitReal(3f);
                bool started = pawn.mindState.mentalStateHandler.TryStartMentalState(DefDatabase<MentalStateDef>.GetNamed("Wander_Sad"), forced: true);
                float sad = 0f;
                for (int i = 0; i < 12; i++)
                {
                    yield return Ticks(15, "sad", pawn);
                    lookAt = pawn.DrawPos;
                    sad = Mathf.Max(sad, Field<float>(pawn, "sad"));
                    if (i == 7 || i == 11)
                    {
                        yield return Shot("sad_t" + (i + 1) * 15);
                    }
                }
                Check("sad: mental state", started, started ? "Wander_Sad" : "not started");
                Check("sad: slumped", sad > 0.5f, "sad " + sad.ToString("F2"));
                pawn.mindState.mentalStateHandler.Reset();
            }
            if (only == null || only == "burning")
            {
                ClearPatch();
                Pawn pawn = NewPawn(middle, null);
                pawn.drafter.Drafted = true;
                Look(pawn, 0f);
                yield return WaitReal(3f);
                pawn.TryAttachFire(0.4f, null);
                float burn = 0f;
                for (int i = 0; i < 8; i++)
                {
                    yield return Ticks(8, "burning", pawn);
                    burn = Mathf.Max(burn, Field<float>(pawn, "burn"));
                    if (i == 3 || i == 6)
                    {
                        yield return Shot("burning_t" + (i + 1) * 8);
                    }
                }
                Check("burning: on fire", pawn.IsBurning() || burn > 0f, pawn.IsBurning() ? "burning" : "the fire went out");
                Check("burning: patting", burn > 0.5f, "burn " + burn.ToString("F2") + ", job " + pawn.CurJobDef?.defName);
                (pawn.GetAttachment(ThingDefOf.Fire) as Fire)?.Destroy();
            }
            if (only == null || only == "catatonic")
            {
                ClearPatch();
                Pawn pawn = NewPawn(middle, null);
                Look(pawn, 0f);
                yield return WaitReal(3f);
                pawn.health.AddHediff(DefDatabase<HediffDef>.GetNamed("CatatonicBreakdown"));
                yield return Ticks(60, "catatonic", pawn);
                yield return WaitReal(2f);
                yield return Ticks(30, "catatonic", pawn);
                MethodInfo lieClip = typeof(WalkFigures).GetMethod("LieClip", BindingFlags.NonPublic | BindingFlags.Static);
                string clip = lieClip != null ? (string)lieClip.Invoke(null, new object[] { pawn, false, false, false }) : null;
                yield return Shot("catatonic");
                Check("catatonic: downed", pawn.Downed, "downed " + pawn.Downed + ", awake " + pawn.Awake());
                Check("catatonic: lies still as asleep", clip != null && clip.StartsWith("sleep"), "lying clip " + (clip ?? "none"));
            }
            if (only == null || only == "flick")
            {
                ClearPatch();
                ThingDef lampDef = DefDatabase<ThingDef>.GetNamed("StandingLamp");
                Thing lamp = ThingMaker.MakeThing(lampDef, lampDef.MadeFromStuff ? ThingDefOf.Steel : null);
                lamp.SetFaction(Faction.OfPlayer);
                Spawn(lamp, middle + new IntVec3(1, 0, 0), Rot4.North);
                Pawn pawn = NewPawn(middle + new IntVec3(-1, 0, 0), null);
                Look(pawn, 0f);
                yield return WaitReal(3f);
                string kind = null;
                for (int i = 0; i < 4 && kind == null; i++)
                {
                    lamp.Map.designationManager.RemoveAllDesignationsOn(lamp);
                    lamp.Map.designationManager.AddDesignation(new Designation(lamp, DesignationDefOf.Flick));
                    Job job = JobMaker.MakeJob(JobDefOf.Flick, lamp);
                    job.playerForced = true;
                    pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                    for (int t = 0; t < 30; t++)
                    {
                        yield return Ticks(2, "flick", pawn);
                        string k = Field<string>(pawn, "workKind");
                        if (k != null && Field<float>(pawn, "work") > 0.3f)
                        {
                            kind = k;
                            yield return Shot("flick");
                            break;
                        }
                    }
                }
                Check("flick: reaching to a standing lamp", kind == "reach", "work kind " + (kind ?? "none"));
            }
            if (only == null || only == "refuel")
            {
                foreach (string what in new[] { "WoodFiredGenerator", "Campfire" })
                {
                    ClearPatch();
                    ThingDef def = DefDatabase<ThingDef>.GetNamed(what);
                    Thing built = ThingMaker.MakeThing(def, def.MadeFromStuff ? ThingDefOf.WoodLog : null);
                    built.SetFaction(Faction.OfPlayer);
                    Spawn(built, middle + new IntVec3(2, 0, 0), Rot4.North);
                    CompRefuelable fuel = built.TryGetComp<CompRefuelable>();
                    fuel?.ConsumeFuel(fuel.Fuel);
                    Thing logs = ThingMaker.MakeThing(ThingDefOf.WoodLog);
                    logs.stackCount = 75;
                    Spawn(logs, middle + new IntVec3(-1, 0, -1));
                    Pawn pawn = NewPawn(middle + new IntVec3(-1, 0, 0), null);
                    Look(pawn, 0f);
                    yield return WaitReal(3f);
                    Job job = RefuelWorkGiverUtility.RefuelJob(pawn, built, forced: true);
                    if (job == null)
                    {
                        Check("refuel " + what + ": job", false, "no refuel job");
                        continue;
                    }
                    pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                    string kind = null;
                    for (int t = 0; t < 60 && kind == null; t++)
                    {
                        yield return Ticks(5, "refuel_" + what, pawn);
                        lookAt = pawn.DrawPos;
                        string k = Field<string>(pawn, "workKind");
                        if (k != null && Field<float>(pawn, "work") > 0.5f)
                        {
                            kind = k;
                            yield return Shot("refuel_" + what);
                        }
                    }
                    string want = what == "Campfire" ? "crouch" : "bench";
                    Check("refuel " + what + ": " + want, kind == want, "work kind " + (kind ?? "none"));
                }
            }
            Note("Look: wave_t36 the right hand up beside the head waving at the other, both heads turned to each other; " +
                 "sad_* slumped with the head hung on the walk; burning_* both hands patting at the chest and belly; " +
                 "catatonic lying still on the side, not writhing; flick the right hand out to the lamp; refuel_* stood at " +
                 "the generator and knelt at the campfire.");
        }

        // Hacking (JobDriver_Hack) the things the game lets be hacked: Ideology's ancient terminal and enemy terminal (1x1,
        // fillPercent 0.2 but IsoRim's model 0.83 tall) and comms console (3x2) from their interaction cells. (Odyssey's
        // uplink spawned on its own drops the hack job at once, so it isn't here.) Walked there, so it faces as the game turns it.
        // Pictured once the work is on, from the side and from behind, to see the hands at the screen and not in it.
        private static IEnumerator HackTest()
        {
            foreach (string what in new[] { "AncientTerminal", "AncientEnemyTerminal", "AncientCommsConsole" })
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(what);
                if (def == null)
                {
                    Note("hack " + what + ": not loaded");
                    continue;
                }
                ClearPatch();
                Thing built = Spawn(ThingMaker.MakeThing(def, def.MadeFromStuff ? ThingDefOf.Steel : null), middle, Rot4.North);
                Pawn pawn = NewPawn(middle + new IntVec3(-3, 0, 4), null);
                pawn.skills.GetSkill(SkillDefOf.Intellectual).Level = 12;
                Look(pawn, 90f);
                lookAt = built.TrueCenter();
                yield return WaitReal(3f);
                Job job = JobMaker.MakeJob(JobDefOf.Hack, built);
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                string kind = null;
                for (int t = 0; t < 120 && kind == null; t++)
                {
                    yield return Ticks(5, "hack_" + what, pawn);
                    string k = Field<string>(pawn, "workKind");
                    if (k != null && Field<float>(pawn, "work") > 0.9f && pawn.CurJobDef == JobDefOf.Hack)
                    {
                        kind = k;
                        lookAt = (pawn.DrawPos + built.TrueCenter()) * 0.5f;
                        Look2(pawn, built);
                        yield return Ticks(60, "hack_" + what, pawn);
                        yield return Shot("hack_" + what);
                    }
                }
                Note("hack " + what + ": work kind " + (kind ?? "none") + ", stood at " + pawn.Position + " by " + built.Position + " (" + def.size + ")"
                    + ", ModelHeight " + Api.ModelHeight(def).ToString("0.00") + ", fill " + def.fillPercent.ToString("0.00"));
                Check("hack " + what + ": stood at it (bench)", kind == "bench", "work kind " + (kind ?? "none"));
            }
            Note("Look: hack_* stood at each machine, the hands at its screen or keys and not inside it, the head short of it.");
        }

        // The camera side on to the line from the hacker to what it hacks, so the gap between them shows.
        private static void Look2(Pawn pawn, Thing built)
        {
            Vector3 way = built.TrueCenter() - pawn.DrawPos;
            lookYaw = way.AngleFlat() + 90f;
        }

        // Beating out fires: on an item on the floor (stomp), on tall furniture (pat), on a person standing (pat) and on
        // a person lying (crouch).
        private static IEnumerator BeatFireTest()
        {
            string[] cases = { "floor", "furniture", "standing", "lying" };
            string[] wantKind = { "stomp", "pat", "pat", "crouch" };
            for (int c = 0; c < cases.Length; c++)
            {
                ClearPatch();
                Pawn beater = NewPawn(middle + new IntVec3(-1, 0, 0), null);
                Fire fire = null;
                IntVec3 at = middle + new IntVec3(1, 0, 0);
                if (cases[c] == "floor")
                {
                    Thing logs = ThingMaker.MakeThing(ThingDefOf.WoodLog);
                    logs.stackCount = 40;
                    Spawn(logs, at);
                    fire = StartFire(at);
                }
                else if (cases[c] == "furniture")
                {
                    ThingDef shelf = DefDatabase<ThingDef>.GetNamed("Shelf");
                    Thing built = ThingMaker.MakeThing(shelf, ThingDefOf.WoodLog);
                    built.SetFaction(Faction.OfPlayer);
                    Spawn(built, at, Rot4.North);
                    fire = StartFire(at);
                }
                else
                {
                    Pawn burning = NewPawn(at, null);
                    if (cases[c] == "lying")
                    {
                        HealthUtility.AdjustSeverity(burning, HediffDefOf.Anesthetic, 1f);
                    }
                    else
                    {
                        Hold(burning);
                    }
                    burning.TryAttachFire(0.6f, null);
                    fire = burning.GetAttachment(ThingDefOf.Fire) as Fire;
                }
                Look(beater, 0f);
                yield return WaitReal(3f);
                if (fire == null || !fire.Spawned)
                {
                    Check(cases[c] + ": fire started", false, "no fire");
                    continue;
                }
                fire.fireSize = 1f;
                beater.jobs.StartJob(JobMaker.MakeJob(JobDefOf.BeatFire, fire), JobCondition.InterruptForced);
                string kind = null;
                int beats = 0;
                for (int i = 0; i < 16; i++)
                {
                    yield return Ticks(10, "beatfire_" + cases[c], beater);
                    string k = Field<string>(beater, "workKind");
                    if (k != null && Field<float>(beater, "work") > 0.5f)
                    {
                        kind = k;
                    }
                    beats = Math.Max(beats, Field<int>(beater, "beatCount"));
                    if (i % 4 == 3)
                    {
                        yield return Shot(cases[c] + "_t" + (i + 1) * 10);
                    }
                    if (!fire.Spawned)
                    {
                        break;
                    }
                }
                Check(cases[c] + ": " + wantKind[c], kind == wantKind[c], "work kind " + (kind ?? "none"));
                if (wantKind[c] != "crouch")   // the crouch is ground work on the clock, not beaten
                {
                    // On a person, a pat or two puts it out.
                    int least = cases[c] == "standing" ? 1 : 2;
                    Check(cases[c] + ": beats counted", beats >= least, beats + " beats");
                }
            }
            Note("Look: one blow a beat, the stomping foot or patting palm landing on the fire.");
        }

        // Horseshoes and hoopstone: the toss timed so the thing leaves the hand on the game's throw tick.
        private static IEnumerator TossTest()
        {
            foreach (string game in new[] { "HorseshoesPin", "HoopstoneRing" })
            {
                ClearPatch();
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(game);
                if (def == null)
                {
                    Check(game, false, "no such def");
                    continue;
                }
                Thing pin = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                pin.SetFaction(Faction.OfPlayer);
                Spawn(pin, middle + new IntVec3(0, 0, 3), Rot4.North);
                Pawn pawn = NewPawn(middle, null);
                IntVec3 spot;
                Building chair;
                if (!WatchBuildingUtility.TryFindBestWatchCell(pin, pawn, false, out spot, out chair))
                {
                    Check(game + ": a spot to throw from", false, "none found");
                    continue;
                }
                pawn.Position = spot;
                pawn.Notify_Teleported();
                if (pawn.needs.joy != null)
                {
                    pawn.needs.joy.CurLevel = 0f;
                }
                JobDef jobDef = DefDatabase<JobDef>.GetNamed(game == "HorseshoesPin" ? "Play_Horseshoes" : "Play_Hoopstone");
                Job job = JobMaker.MakeJob(jobDef, pin, spot);
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                // Side on to the throw, then from behind the thrower.
                IntVec3 toPin = pin.Position - spot;
                Look(pawn, Mathf.Atan2(toPin.x, toPin.z) * Mathf.Rad2Deg - 90f);
                yield return WaitReal(3f);
                float most = 0f;
                int shots = 0;
                float lastAt = -1f;
                for (int i = 0; i < 440; i++)
                {
                    yield return Ticks(1, game, pawn);
                    most = Mathf.Max(most, Field<float>(pawn, "toss"));
                    float at = Field<float>(pawn, "tossAt");
                    if (at >= 0f && shots < 6 && (lastAt < 0f || at - lastAt >= 0.15f || (lastAt < 0.5f && at >= 0.5f)))
                    {
                        lastAt = at;
                        shots++;
                        yield return Shot(game + "_toss_" + at.ToString("F2"));
                    }
                }
                Check(game + ": tossing", most > 0.9f, "toss weight reached " + most.ToString("F2"));
                Check(game + ": a throw played", shots > 0, shots + " pictures during a throw");
            }
            Note("Look: the underhand pitch, the step onto the left foot, the hand opening as the game's horseshoe or stone leaves.");
        }

        // Reading a book (the game's Reading job): standing in the open, then sat on a chair at a table. The read clip is
        // laid over the idle or the sit (Ease.eatClip "read") and the open book drawn on the left hand; one loop is
        // READ_SECONDS (8 s), with a page turned over 0.55 .. 0.85 of it.
        private static IEnumerator ReadTest()
        {
            foreach (bool seated in new[] { false, true })
            {
                ClearPatch();
                string name = seated ? "seated" : "standing";
                Pawn pawn = NewPawn(middle, null);
                if (seated)
                {
                    ThingDef chair = DefDatabase<ThingDef>.GetNamed("DiningChair");
                    ThingDef table = DefDatabase<ThingDef>.GetNamed("Table1x2c");
                    Thing c = ThingMaker.MakeThing(chair, ThingDefOf.WoodLog);
                    c.SetFaction(Faction.OfPlayer);
                    Spawn(c, middle + new IntVec3(1, 0, 0), Rot4.North);
                    Thing t = ThingMaker.MakeThing(table, ThingDefOf.WoodLog);
                    t.SetFaction(Faction.OfPlayer);
                    Spawn(t, middle + new IntVec3(1, 0, 1), Rot4.North);
                }
                Thing book = Spawn(BookUtility.MakeBook(ThingDefOf.Novel, ArtGenerationContext.Colony), middle + new IntVec3(-1, 0, 0));
                if (pawn.needs.joy != null)
                {
                    pawn.needs.joy.CurLevel = 0.1f;
                }
                Job job = JobMaker.MakeJob(JobDefOf.Reading, book);
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                float most = 0f;
                for (int i = 0; i < 60 && most < 0.99f; i++)
                {
                    yield return Ticks(10, "read_" + name, pawn);
                    if (Field<string>(pawn, "eatClip") == "read")
                    {
                        most = Mathf.Max(most, Field<float>(pawn, "eat"));
                    }
                }
                Look(pawn, 0f);
                yield return WaitReal(2f);
                Check(name + ": reading", most >= 0.99f, "read weight " + most.ToString("F2") + ", job " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none")
                    + ", posture " + pawn.GetPosture() + ", book open " + ((book as Book) != null && ((Book)book).IsOpen));
                Building under = pawn.Position.GetEdifice(map);
                Note(name + ": pawn at " + pawn.Position + " (patch middle " + middle + "), on " + (under != null ? under.def.defName : "nothing")
                    + ", target B " + pawn.CurJob?.targetB + ", facing " + pawn.Rotation.ToStringHuman());
                for (int i = 0; i < 8; i++)
                {
                    yield return Shot(name + "_" + i);
                    yield return Ticks(60, "read_" + name, pawn);
                }
            }
            Note("Look: the open book on the left palm under the chin, tipped up to the face, the head bowed to it; the right hand on the right page, once a loop lifted over to the left and back. Seated the same over the sit.");
        }

        // Hauled things of several sizes held in turn (carry_item): guns, whose models are long across the arms, a stack of
        // steel and a meal. Notes how far each is held out (WalkFigures.CarriedBackOf, against its longest reach, which held a
        // rifle half its length out in front of the hands), pictured from the front and the side.
        private static IEnumerator CarryItemsTest()
        {
            ClearPatch();
            Pawn pawn = NewPawn(middle, null);
            MethodInfo back = AccessTools.Method(typeof(WalkFigures), "CarriedBackOf");
            MethodInfo reach = AccessTools.Method(typeof(WalkFigures), "CarriedReachOf");
            string[] defs = { "Gun_AssaultRifle", "Gun_SniperRifle", "Gun_Autopistol", "Gun_ChainShotgun", "MeleeWeapon_LongSword", "Steel", "MealSimple" };
            foreach (string defName in defs)
            {
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
                if (def == null)
                {
                    Note(defName + ": not loaded");
                    continue;
                }
                Thing t = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                if (def.stackLimit > 1)
                {
                    t.stackCount = Mathf.Min(10, def.stackLimit);
                }
                pawn.carryTracker.TryStartCarry(t);
                yield return Ticks(60, "carry_" + defName, pawn);
                Check(defName + ": carried", pawn.carryTracker.CarriedThing == t, "carrying " + (pawn.carryTracker.CarriedThing != null ? pawn.carryTracker.CarriedThing.def.defName : "nothing"));
                Note(defName + ": held back reach " + ((float)back.Invoke(null, new object[] { t })).ToString("F3") + " cells (longest reach "
                    + ((float)reach.Invoke(null, new object[] { t })).ToString("F3") + ")");
                Look(pawn, 0f);
                yield return WaitReal(1f);
                yield return Shot(defName + "_front");
                Look(pawn, 90f);
                yield return WaitReal(0.5f);
                yield return Shot(defName + "_side");
                // Close on the hands, from the front quarter and the side: rested on the palms, then as before (at the
                // wrists, WalkFigures.TestPalmRestOff) to compare.
                lookDistance = 1.6f;
                lookHeight = 0.45f;
                lookPitch = 12f;
                try
                {
                    foreach (bool off in new[] { false, true })
                    {
                        WalkFigures.TestPalmRestOff = off;
                        string how = off ? "_wrists" : "_palms";
                        Look(pawn, 30f);
                        yield return WaitReal(0.5f);
                        yield return Shot(defName + how + "_close");
                        Look(pawn, 90f);
                        yield return WaitReal(0.5f);
                        yield return Shot(defName + how + "_closeside");
                    }
                }
                finally
                {
                    WalkFigures.TestPalmRestOff = false;
                    lookDistance = LookDistance;
                    lookHeight = LookHeight;
                    lookPitch = LookPitch;
                }
                pawn.carryTracker.DestroyCarriedThing();
                yield return Ticks(10, "carry_none", pawn);
            }
            Note("Look: each thing on the palms, centred between the hands, its back edge just off the chest; the guns across the arms, not floating out in front or sunk through the hands (_palms against _wrists, the hold before).");
        }

        // Dubs Bad Hygiene (Dubwise.DubsBadHygiene): a colonist on a toilet, a pit latrine, in a bath, a hot tub and a swimming
        // pool, through the mod's own jobs, each fixture filled with water by reflection where it would wait on plumbing.
        // Checks the chibi draws the pawn throughout (WalkFigures.DrawnAs: never IsoRim's figure), and notes how (the chibi's
        // rules, or plainly) with the posture and job, and any drawing error.
        private static IEnumerator HygieneTest(string only)
        {
            if (!ModsConfig.IsActive("Dubwise.DubsBadHygiene"))
            {
                Check("hygiene: Dubs Bad Hygiene active", false, "not active (M3AT_ADD_MODS=Dubwise.DubsBadHygiene)");
                yield break;
            }
            string[][] cases =
            {
                new[] { "toilet", "ToiletStuff", "UseToilet" },
                new[] { "latrine", "PitLatrine", "UseToilet" },
                new[] { "bath", "BathtubStuff", "takeBath" },
                new[] { "hottub", "HotTub", "UseHotTub" },
                new[] { "pool", "DBHSwimmingPool", "DBHGoSwimming" },
            };
            foreach (string[] c in cases)
            {
                if (only != null && c[0] != only)
                {
                    continue;
                }
                string name = c[0];
                ClearPatch();
                ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(c[1]);
                JobDef jobDef = DefDatabase<JobDef>.GetNamedSilentFail(c[2]);
                if (def == null || jobDef == null)
                {
                    Check(name + ": defs", false, "no " + (def == null ? "ThingDef " + c[1] : "JobDef " + c[2]));
                    continue;
                }
                Thing fixture = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                fixture.SetFaction(Faction.OfPlayer);
                Spawn(fixture, middle, Rot4.South);
                FillTub(fixture);
                // (outside the pool, which is 9 by 5 cells about the middle, so it climbs in)
                IntVec3 outside = middle + (name == "pool" ? new IntVec3(0, 0, -5) : new IntVec3(-2, 0, -2));
                Pawn pawn = NewPawn(outside, null);
                foreach (Need need in pawn.needs.AllNeeds)
                {
                    if (need.def.defName == "Bladder" || need.def.defName == "Hygiene")
                    {
                        need.CurLevel = 0.05f;
                    }
                }
                if (pawn.needs.joy != null)
                {
                    pawn.needs.joy.CurLevel = 0.1f;
                }
                int failuresBefore = WalkFigures.DrawFailures;
                Job job = JobMaker.MakeJob(jobDef, fixture);
                job.playerForced = true;
                job.ignoreJoyTimeAssignment = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                Dictionary<string, int> seen = new Dictionary<string, int>();
                HashSet<string> postures = new HashSet<string>();
                int steps = 0;
                int vaultsIn = 0, vaultsOut = 0;
                bool wasVault = false;
                int most = name == "pool" ? 300 : 90;
                int swum = 0;
                for (int i = 0; i < most; i++)
                {
                    // The pool: after a while swimming, ordered back out to where it came from, so it climbs out too.
                    if (name == "pool" && pawn.CurJobDef == jobDef && Api.AttachmentOf(pawn).HasValue && ++swum == 60)
                    {
                        Job leave = JobMaker.MakeJob(JobDefOf.Goto, outside);
                        leave.playerForced = true;
                        pawn.jobs.StartJob(leave, JobCondition.InterruptForced);
                    }
                    FillTub(fixture);
                    yield return Ticks(10, "hygiene_" + name, pawn);
                    string how;
                    if (!WalkFigures.DrawnAs.TryGetValue(pawn.thingIDNumber, out how))
                    {
                        how = "not offered";
                    }
                    Attachment? on = Api.AttachmentOf(pawn);
                    string key = how + " (" + pawn.GetPosture() + ", " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none")
                        + (on.HasValue ? ", attached " + on.Value.pose : "")
                        + (pawn.Spawned ? "" : ", not spawned") + ")";
                    int n;
                    seen.TryGetValue(key, out n);
                    seen[key] = n + 1;
                    postures.Add(pawn.GetPosture().ToString());
                    bool vaulting = how == "vault";
                    if (vaulting && !wasVault)
                    {
                        vaultsIn += swum < 60 ? 1 : 0;   // (before or after it was ordered out)
                        vaultsOut += swum >= 60 ? 1 : 0;
                    }
                    wasVault = vaulting;
                    if (pawn.CurJobDef == jobDef && steps++ % 15 == 5)
                    {
                        Look(pawn, 30f);
                        yield return Shot(name + "_" + steps / 15);
                    }
                    if (pawn.CurJobDef != jobDef && i > 10 && WalkFigures.ClimbPhase(pawn) < 0f && (name != "pool" || swum >= 60 && !pawn.pather.Moving))
                    {
                        break;
                    }
                }
                bool isorim = false;
                foreach (string key in seen.Keys)
                {
                    isorim |= key.StartsWith("isorim", StringComparison.Ordinal);
                }
                Check(name + ": never IsoRim's figure", !isorim, string.Join("; ", seen.Select(kv => kv.Key + " x" + kv.Value)));
                if (name == "pool")
                {
                    Check(name + ": vaulted in over the wall", vaultsIn >= 1, vaultsIn + " vaults in");
                    Check(name + ": vaulted out over the wall", vaultsOut >= 1, vaultsOut + " vaults out");
                }
                Check(name + ": no drawing errors", WalkFigures.DrawFailures == failuresBefore,
                    (WalkFigures.DrawFailures - failuresBefore) + " errors, last " + (WalkFigures.LastDrawFailure ?? "none"));
                Note(name + ": the job ran " + steps + " steps of 10 ticks, postures " + string.Join(", ", postures) + ", the pawn at " + pawn.Position
                    + " (the fixture at " + fixture.Position + ")");
            }
            Note("Look: the pawn drawn as the chibi on the toilet and latrine, in the bath and hot tub, and in the pool, never as IsoRim's figure.");
        }

        // Dubs Bad Hygiene's swimming pool crossed in passing: a colonist ordered from one side of it to the other, straight
        // across (the pool is passable at no cost), checking it is drawn vaulting the wall on the way in and out
        // (WalkFigures.DrawnAs "vault", sampled every two ticks), and never IsoRim's figure.
        private static IEnumerator VaultTest()
        {
            if (!ModsConfig.IsActive("Dubwise.DubsBadHygiene"))
            {
                Check("vault: Dubs Bad Hygiene active", false, "not active (M3AT_ADD_MODS=dubwise.dubsbadhygiene james.isorimwaylith.dbhmodels)");
                yield break;
            }
            ClearPatch();
            ThingDef def = DefDatabase<ThingDef>.GetNamed("DBHSwimmingPool");
            Thing pool = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
            pool.SetFaction(Faction.OfPlayer);
            Spawn(pool, middle, Rot4.South);
            FillTub(pool);
            IntVec3 from = middle + new IntVec3(0, 0, -5), to = middle + new IntVec3(0, 0, 5);
            Pawn pawn = NewPawn(from, null);
            // From the side, close and low, so the hop over the wall shows (put back at the end).
            lookDistance = 4.5f;
            lookPitch = 12f;
            Look(pawn, 90f);
            Job job = JobMaker.MakeJob(JobDefOf.Goto, to);
            job.playerForced = true;
            pawn.jobs.StartJob(job, JobCondition.InterruptForced);
            int vaults = 0, runs = 0;
            bool was = false, isorim = false;
            Dictionary<string, int> seen = new Dictionary<string, int>();
            for (int i = 0; i < 400 && (pawn.Position != to || pawn.pather.Moving); i++)
            {
                yield return Ticks(2, "hygiene_vault", pawn);
                string how;
                WalkFigures.DrawnAs.TryGetValue(pawn.thingIDNumber, out how);
                how = how ?? "not offered";
                int n;
                seen.TryGetValue(how, out n);
                seen[how] = n + 1;
                isorim |= how.StartsWith("isorim", StringComparison.Ordinal);
                bool vaulting = how == "vault";
                vaults += vaulting ? 1 : 0;
                runs += vaulting && !was ? 1 : 0;
                was = vaulting;
            }
            yield return Ticks(30, "hygiene_vault", pawn);
            lookDistance = LookDistance;
            lookPitch = LookPitch;
            Check("vault: over the wall in and out", runs >= 2, runs + " vaults, " + vaults + " samples vaulting; " + string.Join("; ", seen.Select(kv => kv.Key + " x" + kv.Value)));
            Check("vault: never IsoRim's figure", !isorim, string.Join("; ", seen.Select(kv => kv.Key + " x" + kv.Value)));
            Note("vault: walked from " + from + " to " + pawn.Position + " across the pool at " + pool.Position + ". Look: a crouch, the hands on the rim, a tucked hop over and a landing, going in and coming out, wading across between.");
        }

        // A Dubs Bad Hygiene bath or hot tub filled, so the job doesn't wait on plumbing (WaterInTub, by reflection).
        private static void FillTub(Thing fixture)
        {
            FieldInfo water = AccessTools.Field(fixture.GetType(), "WaterInTub");
            if (water != null && water.FieldType == typeof(float))
            {
                FieldInfo usage = AccessTools.Field(fixture.GetType(), "usage");
                water.SetValue(fixture, Mathf.Max(500f, usage != null && usage.FieldType == typeof(float) ? (float)usage.GetValue(fixture) : 0f));
            }
            // A pool's water (Building_FillableThing.fuel, out of its capacity).
            FieldInfo fuel = AccessTools.Field(fixture.GetType(), "fuel");
            PropertyInfo capacity = AccessTools.Property(fixture.GetType(), "capacity");
            if (fuel != null && fuel.FieldType == typeof(float) && capacity != null)
            {
                fuel.SetValue(fixture, (float)capacity.GetValue(fixture));
            }
            // With no pipe a fixture counts as working (Building_AssignableFixture.Working), so a toilet doesn't need plumbing.
            FieldInfo pipe = AccessTools.Field(fixture.GetType(), "pipe");
            if (pipe != null && !pipe.FieldType.IsValueType)
            {
                pipe.SetValue(fixture, null);
            }
        }

        // Praying (Ideology's MeditatePray) on the bare floor, sat cross-legged (work_meditate, as meditating), then on a
        // dining chair (work_meditate_sit: the palms together and the head bowed, laid over the sit); and visiting a
        // grave (VisitGrave), sat cross-legged beside it facing it (work_meditate).
        private static IEnumerator PrayTest()
        {
            foreach (string name in new[] { "floor", "chair", "grave" })
            {
                ClearPatch();
                if (name != "grave" && !ModsConfig.IdeologyActive)
                {
                    Check(name + ": praying", false, "Ideology not active");
                    continue;
                }
                Pawn pawn = NewPawn(middle + new IntVec3(-2, 0, -2), null);
                if (pawn.needs.joy != null)
                {
                    pawn.needs.joy.CurLevel = 0.1f;
                }
                Job job;
                string want;
                if (name == "grave")
                {
                    Thing grave = ThingMaker.MakeThing(ThingDefOf.Grave);
                    grave.SetFaction(Faction.OfPlayer);
                    Spawn(grave, middle + new IntVec3(1, 0, 0), Rot4.North);
                    job = JobMaker.MakeJob(DefDatabase<JobDef>.GetNamed("VisitGrave"), grave);
                    want = "meditate";
                }
                else
                {
                    if (name == "chair")
                    {
                        Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                        c.SetFaction(Faction.OfPlayer);
                        Spawn(c, middle, Rot4.South);
                    }
                    job = JobMaker.MakeJob(JobDefOf.MeditatePray, middle);
                    want = name == "chair" ? "meditate_sit" : "meditate";
                }
                job.playerForced = true;
                job.ignoreJoyTimeAssignment = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                float most = 0f;
                string seen = null;
                for (int i = 0; i < 80 && most < 0.99f; i++)
                {
                    yield return Ticks(10, "pray_" + name, pawn);
                    seen = Field<string>(pawn, "workKind") ?? seen;
                    if (Field<string>(pawn, "workKind") == want)
                    {
                        most = Mathf.Max(most, Field<float>(pawn, "work"));
                    }
                }
                Look(pawn, 0f);
                yield return WaitReal(2f);
                Check(name + ": " + want, most >= 0.99f, "work weight " + most.ToString("F2") + ", kind " + (seen ?? "none") + ", job "
                    + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none") + ", posture " + pawn.GetPosture());
                Building under = pawn.Position.GetEdifice(map);
                Note(name + ": pawn at " + pawn.Position + " (patch middle " + middle + "), on " + (under != null ? under.def.defName : "nothing")
                    + ", facing " + pawn.Rotation.ToStringHuman());
                for (int i = 0; i < 3; i++)
                {
                    yield return Shot(name + "_" + i);
                    yield return Ticks(60, "pray_" + name, pawn);
                }
            }
            Note("Look: on the floor sat cross-legged, hands on the knees; on the chair the plain sit with the palms pressed together in front of the chest, fingers up, head bowed; by the grave sat cross-legged facing it.");
        }

        // Eating (the game's Ingest job, given a meal on the floor a few cells off): with a dining chair at a table, it picks
        // the meal up, carries it there (carry_item over the walk), sits and eats at the table (eat_sit, or its knife and fork
        // variant, laid over the sit); with no furniture it eats standing (eat_stand, the meal in the left palm).
        private static IEnumerator EatTest()
        {
            foreach (bool atTable in new[] { true, false })
            {
                ClearPatch();
                string name = atTable ? "table" : "standing";
                IntVec3 chairAt = middle + new IntVec3(1, 0, 0);
                if (atTable)
                {
                    Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                    c.SetFaction(Faction.OfPlayer);
                    Spawn(c, chairAt, Rot4.North);
                    Thing t = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("Table1x2c"), ThingDefOf.WoodLog);
                    t.SetFaction(Faction.OfPlayer);
                    Spawn(t, middle + new IntVec3(1, 0, 1), Rot4.North);
                }
                Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + new IntVec3(-3, 0, -1));
                Pawn pawn = NewPawn(middle + new IntVec3(-2, 0, -2), null);
                if (pawn.needs.food != null)
                {
                    pawn.needs.food.CurLevel = 0.1f;
                }
                Look(pawn, 0f);
                yield return WaitReal(2f);
                Job job = JobMaker.MakeJob(JobDefOf.Ingest, meal);
                job.count = 1;
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                bool carriedMoving = false, walkShot = false, sat = false;
                float carryMost = 0f, most = 0f;
                string clip = null;
                for (int i = 0; i < 120 && most < 0.99f; i++)
                {
                    yield return Ticks(5, "eat_" + name, pawn);
                    bool holding = pawn.carryTracker != null && pawn.carryTracker.CarriedThing != null;
                    bool moving = pawn.pather != null && pawn.pather.Moving;
                    if (holding && moving)
                    {
                        carriedMoving = true;
                        carryMost = Mathf.Max(carryMost, Field<float>(pawn, "carry"));
                        if (!walkShot && carryMost > 0.9f)
                        {
                            walkShot = true;
                            yield return Shot(name + "_carrying");
                            // Close up from in front and the side, to see how the meal sits on the hands and against the chest.
                            IntVec3 step = pawn.pather.nextCell - pawn.Position;
                            float heading = step.x != 0 || step.z != 0 ? Mathf.Atan2(step.x, step.z) * Mathf.Rad2Deg : pawn.Rotation.AsAngle;
                            Look(pawn, heading + 180f);
                            lookPitch = 15f;
                            lookDistance = 1.6f;
                            lookHeight = 0.55f;
                            yield return Shot(name + "_carrying_close");
                            lookPitch = LookPitch;
                            lookDistance = LookDistance;
                            lookHeight = LookHeight;
                            Look(pawn, 0f);
                        }
                    }
                    if (atTable && pawn.Position == chairAt && !moving)
                    {
                        sat = true;
                    }
                    string c = Field<string>(pawn, "eatClip");
                    if (c != null && c.StartsWith("eat_"))
                    {
                        clip = c;
                        most = Mathf.Max(most, Field<float>(pawn, "eat"));
                    }
                }
                Check(name + ": carried the meal on the move", carriedMoving && carryMost > 0.9f,
                    "carry weight " + carryMost.ToString("F2") + (carriedMoving ? "" : ", never seen carrying it while moving"));
                if (atTable)
                {
                    Check("table: sat on the chair", sat, "at " + pawn.Position + " (chair " + chairAt + "), posture " + pawn.GetPosture());
                }
                string want = atTable ? "eat_sit" : "eat_stand";
                Check(name + ": eating (" + want + ")", most >= 0.99f && clip != null && clip.StartsWith(want),
                    "clip " + (clip ?? "none") + ", weight " + most.ToString("F2") + ", job " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none")
                    + ", target B " + pawn.CurJob?.targetB + ", holding " + (pawn.carryTracker?.CarriedThing?.LabelShort ?? "nothing"));
                Look(pawn, atTable ? 90f : 0f);   // (at the table from the side, then from across it: from behind the chair's back hides it)
                yield return WaitReal(1f);
                for (int i = 0; i < 8 && pawn.CurJobDef == JobDefOf.Ingest; i++)
                {
                    yield return Shot(name + "_" + i);
                    yield return Ticks(40, "eat_" + name, pawn);
                }
            }
            Note("Look: the meal carried between the hands on the walk over; at the table sat facing it, the right hand going from the plate to the mouth (or knife and fork, eat_sit~2) with the meal on the table; standing, the meal on the left palm, the right hand to the mouth.");
        }

        // Taking drugs (the Ingest job on a drug by its feet): a smokeleaf joint smoked standing and with a dining chair at
        // a table near (smoke, the joint on the right hand), a pill (wake-up) and a powder (yayo) taken standing (pill, once
        // through over the chew, what it takes on the left palm).
        private static IEnumerator DrugsTest()
        {
            var cases = new[] { ("SmokeleafJoint", false, "smoke"), ("SmokeleafJoint", true, "smoke"), ("WakeUp", false, "pill"), ("Yayo", false, "pill") };
            foreach (var (drugName, seated, want) in cases)
            {
                ThingDef drug = DefDatabase<ThingDef>.GetNamedSilentFail(drugName);
                if (drug == null)
                {
                    Note(drugName + ": not in this game; skipped");
                    continue;
                }
                ClearPatch();
                string name = drugName + (seated ? "_seated" : "");
                IntVec3 chairAt = middle + new IntVec3(1, 0, 0);
                if (seated)
                {
                    Thing c = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("DiningChair"), ThingDefOf.WoodLog);
                    c.SetFaction(Faction.OfPlayer);
                    Spawn(c, chairAt, Rot4.North);
                    Thing t = ThingMaker.MakeThing(DefDatabase<ThingDef>.GetNamed("Table1x2c"), ThingDefOf.WoodLog);
                    t.SetFaction(Faction.OfPlayer);
                    Spawn(t, middle + new IntVec3(1, 0, 1), Rot4.North);
                }
                Thing taken = Spawn(ThingMaker.MakeThing(drug), middle + new IntVec3(-1, 0, 0));
                Pawn pawn = NewPawn(middle, null);
                Look(pawn, 0f);
                yield return WaitReal(1f);
                Job job = JobMaker.MakeJob(JobDefOf.Ingest, taken);
                job.count = 1;
                job.playerForced = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                float most = 0f;
                string clip = null;
                int shots = 0;
                bool sat = false;
                for (int i = 0; i < 400 && pawn.CurJobDef == JobDefOf.Ingest; i++)
                {
                    yield return Ticks(5, "drug_" + name, pawn);
                    string c = Field<string>(pawn, "eatClip");
                    float w = Field<float>(pawn, "eat");
                    if (c != null && pawn.CurJobDef == JobDefOf.Ingest)
                    {
                        clip = c;
                        most = Mathf.Max(most, w);
                    }
                    if (seated && pawn.Position == chairAt)
                    {
                        sat = true;
                    }
                    // A pill's chew is only 100 ticks or so: a picture every 15 of them once it is in; a joint's, every 60.
                    if (c == want && w > 0.5f && shots < 8 && i % (want == "pill" ? 3 : 12) == 0)
                    {
                        yield return Shot(name + "_" + shots++);
                    }
                }
                Check(name + ": " + want, clip == want && most >= 0.9f, "clip " + (clip ?? "none") + ", weight " + most.ToString("F2")
                    + ", pill at " + Field<float>(pawn, "pillAt").ToString("F2"));
                if (seated)
                {
                    Note(name + ": " + (sat ? "sat on the chair" : "did not sit (at " + pawn.Position + ")"));
                }
                if (drugName == "SmokeleafJoint" && !seated)
                {
                    // The eyes reddened while high (FaceLayers.WhiteTintOf), close up, stacked and layer by layer; then
                    // with the high taken away, to compare.
                    Hold(pawn);
                    pawn.Rotation = Rot4.South;
                    // Both eyes, whatever the colony's ideoligion did with them (Ideology's blindness takes them out).
                    foreach (BodyPartRecord eye in pawn.RaceProps.body.AllParts.Where(b => b.def == BodyPartDefOf.Eye).ToList())
                    {
                        if (pawn.health.hediffSet.PartIsMissing(eye))
                        {
                            pawn.health.RestorePart(eye);
                        }
                    }
                    HediffDef highDef = DefDatabase<HediffDef>.GetNamedSilentFail("SmokeleafHigh");
                    Hediff high = highDef != null ? pawn.health.hediffSet.GetFirstHediffOfDef(highDef) : null;
                    Check("stoned: high on smokeleaf", high != null, high != null ? "severity " + high.Severity.ToString("F2") : "no SmokeleafHigh");
                    float distance = lookDistance, pitch = lookPitch, height = lookHeight;
                    lookPitch = 15f;
                    lookDistance = 1.4f;
                    lookHeight = 1.0f;
                    Look(pawn, 0f);
                    foreach (bool stoned in new[] { true, false })
                    {
                        if (!stoned && high != null)
                        {
                            pawn.health.RemoveHediff(high);
                        }
                        pawn.Rotation = Rot4.South;
                        yield return Ticks(90, "drug_eyes", pawn);   // (turned round to the camera)
                        FaceLayers.StackLayers = true;
                        yield return Shot("eyes_" + (stoned ? "stoned" : "sober") + "_stacked");
                        FaceLayers.StackLayers = false;
                        yield return Shot("eyes_" + (stoned ? "stoned" : "sober") + "_layers");
                        FaceLayers.StackLayers = true;
                    }
                    lookDistance = distance;
                    lookPitch = pitch;
                    lookHeight = height;
                }
            }
            Note("Look: smoking, the joint across the right hand's fingers, held up by the chest, to the lips for a drag, lowered as the head tips back to blow; the left arm hanging (seated, the sit's). A pill or powder: the drug on the left palm, the right fingers pinching from it up to the mouth, the head tipped back to swallow.");
        }

        // Visiting the sick (VisitSickPawn, which the game allows only for a patient awake in a bed): by one on a sleeping
        // spot sat cross-legged beside them talking (work_visit), by one in a bed stood talking (talk over the idle).
        private static IEnumerator VisitTest()
        {
            foreach (string where in new[] { "spot", "bed" })
            {
                ClearPatch();
                ThingDef bedDef = DefDatabase<ThingDef>.GetNamed(where == "spot" ? "SleepingSpot" : "Bed");
                Thing made = ThingMaker.MakeThing(bedDef, bedDef.MadeFromStuff ? ThingDefOf.WoodLog : null);
                made.SetFaction(Faction.OfPlayer);
                Building_Bed bed = (Building_Bed)Spawn(made, middle + new IntVec3(1, 0, 0), Rot4.North);
                Pawn patient = NewPawn(middle + new IntVec3(1, 0, -1), null);
                Pawn visitor = NewPawn(middle + new IntVec3(-2, 0, 0), null);
                if (visitor.needs.joy != null)
                {
                    visitor.needs.joy.CurLevel = 0f;
                }
                if (patient.needs.joy != null)
                {
                    patient.needs.joy.CurLevel = 0f;
                }
                // (a tended cut on a leg: the game keeps a pawn with a tended, healing injury on medical rest, so it lies on
                // awake once rested, as a visited patient does, rather than getting up out of bed; tended, so no doctor
                // comes for it)
                BodyPartRecord leg = patient.RaceProps.body.AllParts.FirstOrDefault(r => r.def == BodyPartDefOf.Leg);
                if (leg != null)
                {
                    Hediff_Injury cut = (Hediff_Injury)HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamed("Cut"), patient, leg);
                    cut.Severity = 2f;
                    patient.health.AddHediff(cut);
                    cut.Tended(1f, 1f);
                }
                patient.jobs.Notify_TuckedIntoBed(bed);
                Look(patient, 0f);
                yield return WaitReal(3f);
                string kind = null;
                float work = 0f, talk = 0f;
                bool visited = false, placed = false;
                float standOff = 0f;   // cells: the furthest the talking visitor stood from the bed's edge
                HashSet<string> standCells = new HashSet<string>();
                float nearest = float.MaxValue;   // cells from where the sat visitor is drawn to the patient's nearest joint
                int patientUp = 0;   // ticks the patient was on its feet (out of bed)
                List<Vector3> drawnPlaces = new List<Vector3>();   // where the visitor was drawn each tick, after it came within reach
                for (int i = 0; i < 36; i++)
                {
                    if (patient.needs.rest != null)
                    {
                        patient.needs.rest.CurLevel = 1f;   // (kept awake, or the visit ends)
                    }
                    if (!patient.InBed())
                    {
                        patient.jobs.Notify_TuckedIntoBed(bed);
                    }
                    if (visitor.CurJobDef != JobDefOf.VisitSickPawn)   // (the game ends a visit soon; begun again)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.VisitSickPawn, patient);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        visitor.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    Vector3? drawnAt = Field<Vector3?>(visitor, "workBeside");
                    lookAt = drawnAt ?? visitor.DrawPos;
                    for (int t = 0; t < 15; t++)
                    {
                        yield return Ticks(1, "visit_" + where, visitor);
                        if (patient.GetPosture() == PawnPosture.Standing)
                        {
                            patientUp++;
                        }
                        if (visitor.CurJobDef == JobDefOf.VisitSickPawn && (visitor.DrawPos - patient.DrawPos).MagnitudeHorizontal() < 2.5f)
                        {
                            drawnPlaces.Add(Field<Vector3>(visitor, "drawnAt"));
                        }
                    }
                    if (visitor.CurJobDef == JobDefOf.VisitSickPawn && (visitor.pather == null || !visitor.pather.Moving))
                    {
                        visited = true;
                    }
                    string k = Field<string>(visitor, "workKind");
                    float w = Field<float>(visitor, "work");
                    if (k != null && w > 0.5f)
                    {
                        kind = k;
                    }
                    work = Mathf.Max(work, k == "visit" ? w : 0f);
                    if (visitor.CurJobDef == JobDefOf.VisitSickPawn && visitor.jobs.curDriver != null && visitor.jobs.curDriver.CurToilIndex >= 1
                        && (visitor.pather == null || !visitor.pather.Moving))
                    {
                        // (how far from the bed it stands talking: its drawn place to the nearest point of the bed's cells)
                        CellRect r = bed.OccupiedRect();
                        Vector3 v = visitor.DrawPos;
                        float dx = Mathf.Max(r.minX - v.x, 0f, v.x - (r.maxX + 1));
                        float dz = Mathf.Max(r.minZ - v.z, 0f, v.z - (r.maxZ + 1));
                        float off = Mathf.Sqrt(dx * dx + dz * dz);
                        standOff = Mathf.Max(standOff, off);
                        standCells.Add(visitor.Position + " (bed " + r.minX + ".." + r.maxX + ", " + r.minZ + ".." + r.maxZ + ")");
                    }
                    Vector3? beside = Field<Vector3?>(visitor, "workBeside");
                    Vector3[] joints = Field<Vector3[]>(patient, "lyingJoints");
                    if (k == "visit" && w > 0.9f && beside.HasValue && joints != null)
                    {
                        placed = true;
                        foreach (Vector3 j in joints)
                        {
                            Vector3 d = j - beside.Value;
                            d.y = 0f;
                            nearest = Mathf.Min(nearest, d.magnitude);
                        }
                    }
                    talk = Mathf.Max(talk, Field<float>(visitor, "talk"));
                    if (i % 6 == 5)
                    {
                        yield return Shot(where + "_t" + (i + 1) * 15);
                    }
                }
                Check(where + ": the patient stays in bed", patientUp == 0, patientUp + " ticks on its feet");
                Check(where + ": visiting", visited, "job " + (visitor.CurJobDef != null ? visitor.CurJobDef.defName : "none") + ", patient in bed " + patient.InBed() + ", awake " + patient.Awake());
                if (where == "spot")
                {
                    Check("spot: work_visit", kind == "visit" && work > 0.9f, "work kind " + (kind ?? "none") + ", weight " + work.ToString("F2"));
                    Check("spot: sat beside, off the patient", placed && nearest > 0.35f && nearest < 1f,   // (0.35: sat by the head, the nearest joint, to talk)
                         placed ? "hips " + nearest.ToString("F2") + " cells from the patient's nearest joint" : "not placed beside (KneelBeside)");
                    // (never drawn past the patient's middle to the far side from where it sits: walked over them and slid back)
                    Vector3? sat = Field<Vector3?>(visitor, "workBeside");
                    Vector3[] body = Field<Vector3[]>(patient, "lyingJoints");
                    if (sat.HasValue && body != null && body.Length > 0)
                    {
                        Vector3 bodyMiddle = Vector3.zero;
                        foreach (Vector3 j in body)
                        {
                            bodyMiddle += j;
                        }
                        bodyMiddle /= body.Length;
                        Vector3 side = sat.Value - bodyMiddle;
                        side.y = 0f;
                        side.Normalize();
                        float far = 0f;
                        foreach (Vector3 d in drawnPlaces)
                        {
                            Vector3 o = d - bodyMiddle;
                            o.y = 0f;
                            far = Mathf.Max(far, -Vector3.Dot(o, side));
                        }
                        Check("spot: never drawn across the patient", far < 0.15f, "at most " + far.ToString("F2") + " cells past their middle on the far side, over " + drawnPlaces.Count + " ticks");
                    }
                }
                else
                {
                    Check("bed: stood talking", kind == null && talk > 0.9f, "work kind " + (kind ?? "none") + ", talk " + talk.ToString("F2"));
                    Check("bed: stood by the bed", standOff < 0.6f, "at most " + standOff.ToString("F2") + " cells off the bed's edge, at " + string.Join(", ", standCells));
                }
                if (visitor.jobs != null)
                {
                    visitor.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
            Note("Look: by the sleeping spot sat cross-legged beside the patient, upright, talking with the hands toward them; by the bed stood beside it, talking.");
        }

        // Talking mouth: a visitor stood talking to a patient in a bed (the talk clip) and sat by one on a sleeping spot
        // (work_visit), watched for Ease.speaking and for the mouth swapping between Facial Animation's open and normal
        // shapes (FaceLayers.TalkOpenDraws/TalkShutDraws), with close pictures of the face, and a pawn not talking for
        // contrast, whose mouth must never open.
        private static IEnumerator TalkTest()
        {
            foreach (string where in new[] { "bed", "spot" })
            {
                ClearPatch();
                ThingDef bedDef = DefDatabase<ThingDef>.GetNamed(where == "spot" ? "SleepingSpot" : "Bed");
                Thing made = ThingMaker.MakeThing(bedDef, bedDef.MadeFromStuff ? ThingDefOf.WoodLog : null);
                made.SetFaction(Faction.OfPlayer);
                Building_Bed bed = (Building_Bed)Spawn(made, middle + new IntVec3(1, 0, 0), Rot4.North);
                Pawn patient = NewPawn(middle + new IntVec3(1, 0, -1), null);
                Pawn visitor = NewPawn(middle + new IntVec3(-2, 0, 0), null);
                Hold(visitor);
                patient.jobs.Notify_TuckedIntoBed(bed);
                yield return WaitReal(3f);
                float speaking = 0f;
                FaceLayers.TalkOpenDraws = FaceLayers.TalkShutDraws = FaceLayers.TalkNoOpen = 0;
                FaceLayers.TalkTextures.Clear();
                for (int i = 0; i < 24; i++)
                {
                    if (patient.needs.rest != null)
                    {
                        patient.needs.rest.CurLevel = 1f;
                    }
                    if (!patient.InBed())
                    {
                        patient.jobs.Notify_TuckedIntoBed(bed);
                    }
                    if (visitor.CurJobDef != JobDefOf.VisitSickPawn)
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.VisitSickPawn, patient);
                        job.playerForced = true;
                        job.ignoreJoyTimeAssignment = true;
                        visitor.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    // Framed on the visitor's face, from the front of the way it faces.
                    lookAt = visitor.DrawPos;
                    lookYaw = 180f + visitor.Rotation.AsAngle;
                    lookPitch = 15f;
                    lookDistance = 1.3f;
                    lookHeight = where == "spot" ? 0.7f : 1.0f;
                    yield return Ticks(10, "talk_" + where, visitor);
                    speaking = Mathf.Max(speaking, Field<float>(visitor, "speaking"));
                    if (i % 4 == 3)
                    {
                        yield return Shot(where + "_face" + (i + 1));
                    }
                }
                int open = FaceLayers.TalkOpenDraws, shut = FaceLayers.TalkShutDraws;
                Check(where + ": speaking", speaking > 0.9f, "Ease.speaking reached " + speaking.ToString("F2"));
                Check(where + ": mouth opens and shuts", open > 0 && shut > 0, open + " frames open, " + shut + " shut while talking");
                float share = open + shut > 0 ? open / (float)(open + shut) : 0f;
                Check(where + ": open about half the time", share > 0.25f && share < 0.75f, "open " + share.ToString("P0") + " of " + (open + shut) + " frames");
                Note(where + " mouth layers: " + string.Join("; ", FaceLayers.TalkTextures));
                Check(where + ": the open mouth is a picture of its own", open > 0 && FaceLayers.TalkNoOpen == 0, FaceLayers.TalkNoOpen + " of " + open + " open draws had no open mouth texture different from the normal one");
                // The patient, not talking, keeps its mouth: no frame of it counted.
                if (visitor.jobs != null)
                {
                    visitor.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
                yield return Ticks(60, "talk_" + where + "_after", visitor);
                int before = FaceLayers.TalkOpenDraws + FaceLayers.TalkShutDraws;
                yield return Ticks(30, "talk_" + where + "_quiet", visitor);
                Check(where + ": quiet once it stops", FaceLayers.TalkOpenDraws + FaceLayers.TalkShutDraws == before, "talking frames counted after the visit ended: " + (FaceLayers.TalkOpenDraws + FaceLayers.TalkShutDraws - before));
            }
            Note("Look: the _face pictures, the visitor's mouth open in some and closed in others, never stuck either way.");
        }

        // Talking in a social interaction (WalkFigures.SayOf): two pawns stood side by side, a chitchat and then a deep
        // talk between a new pair, the face draws counted per pawn (FaceLayers.TalkDrawsOf) in 5 tick steps, so it shows
        // who talks when: the one who began it for SayTicks (times SayLong for a deep talk), then after ReplyGap the other
        // for ReplyTicks, then neither.
        private static IEnumerator ChatTest()
        {
            foreach (string kind in new[] { "Chitchat", "DeepTalk" })
            {
                float length = kind == "DeepTalk" ? 1.6f : 1f;   // WalkFigures.SayLong
                int said = Mathf.RoundToInt(120 * length), replyFrom = said + 25, replyTo = replyFrom + Mathf.RoundToInt(90 * length);
                ClearPatch();
                Pawn a = NewPawn(middle + new IntVec3(-1, 0, 0), null);
                Pawn b = NewPawn(middle + new IntVec3(1, 0, 0), null);
                Hold(a);
                Hold(b);
                a.Rotation = b.Rotation = Rot4.South;
                lookAt = (a.DrawPos + b.DrawPos) * 0.5f;
                lookYaw = 0f;
                lookPitch = 15f;
                lookDistance = 3f;
                lookHeight = 0.9f;
                yield return WaitReal(3f);
                FaceLayers.TalkDrawsOf.Clear();
                int start = Find.TickManager.TicksGame;
                bool done = a.interactions.TryInteractWith(b, DefDatabase<InteractionDef>.GetNamed(kind));
                Check(kind + ": interaction made", done, done ? kind : "the game refused it");
                if (!done)
                {
                    continue;
                }
                // Draws by each pawn in windows wholly inside each stretch (a step's slack either side of the edges).
                int aSaying = 0, aAfter = 0, bBefore = 0, bReplying = 0, bAfter = 0;
                int lastA = 0, lastB = 0;
                while (Find.TickManager.TicksGame - start < replyTo + 40)
                {
                    int from = Find.TickManager.TicksGame - start;
                    yield return Ticks(5, "chat_" + kind, a);
                    int to = Find.TickManager.TicksGame - start;
                    int nowA, nowB;
                    FaceLayers.TalkDrawsOf.TryGetValue(a.thingIDNumber, out nowA);
                    FaceLayers.TalkDrawsOf.TryGetValue(b.thingIDNumber, out nowB);
                    int da = nowA - lastA, db = nowB - lastB;
                    lastA = nowA;
                    lastB = nowB;
                    if (to <= said - 5) { aSaying += da; }
                    if (from >= said + 5) { aAfter += da; }
                    if (to <= replyFrom - 5) { bBefore += db; }
                    if (from >= replyFrom + 5 && to <= replyTo - 5) { bReplying += db; }
                    if (from >= replyTo + 5) { bAfter += db; }
                    if (from < 30 && to >= 30) { yield return Shot(kind + "_says"); }
                    if (from < replyFrom + 30 && to >= replyFrom + 30) { yield return Shot(kind + "_replies"); }
                }
                Check(kind + ": the one who began it talks", aSaying > 0, aSaying + " talking draws in its first " + said + " ticks");
                Check(kind + ": then stops", aAfter == 0, aAfter + " talking draws after tick " + said);
                Check(kind + ": the other waits", bBefore == 0, bBefore + " talking draws before tick " + replyFrom);
                Check(kind + ": then answers", bReplying > 0, bReplying + " talking draws between ticks " + replyFrom + " and " + replyTo);
                Check(kind + ": then stops", bAfter == 0, bAfter + " talking draws after tick " + replyTo);
            }
            lookPitch = LookPitch;
            lookDistance = LookDistance;
            lookHeight = LookHeight;
            Note("Look: in _says the left pawn's mouth moves (open or shut, it swaps on syllables), in _replies the right one's.");
        }

        // Tending a patient (TendPatient): in a bed (stood at it, bench), on a sleeping spot and lying on the bare floor
        // (knelt beside them, crouch), each with medicine fetched first and without. The floor is tended drafted, as the
        // game only lets a doctor tend someone on the ground by order; and a warg downed on the floor (animal: drawn by
        // IsoRim, so knelt beside its drawn body by AnimalLyingOf, not on its cell facing anywhere). tend_<where> (bed,
        // spot, floor, animal) for one place.
        private static IEnumerator TendTest(string only)
        {
            string[] places = { "bed", "spot", "floor", "animal" };
            string[] wantKind = { "bench", "crouch", "crouch", "crouch" };
            for (int c = 0; c < places.Length; c++)
            {
                string where = places[c];
                if (only != null && only != where)
                {
                    continue;
                }
                foreach (bool meds in new[] { true, false })
                {
                    if (meds && where == "animal")
                    {
                        continue;   // (a drafted doctor ordered to tend an animal with medicine never starts: Wait_Combat)
                    }
                    ClearPatch();
                    string name = where + (meds ? "_meds" : "_nomeds");
                    Building_Bed bed = null;
                    bool animal = where == "animal";
                    bool ground = where == "floor" || animal;
                    if (!ground)
                    {
                        ThingDef bedDef = DefDatabase<ThingDef>.GetNamed(where == "spot" ? "SleepingSpot" : "Bed");
                        Thing made = ThingMaker.MakeThing(bedDef, bedDef.MadeFromStuff ? ThingDefOf.WoodLog : null);
                        made.SetFaction(Faction.OfPlayer);
                        bed = (Building_Bed)Spawn(made, middle + new IntVec3(1, 0, 0), Rot4.North);
                        bed.Medical = true;
                    }
                    Pawn patient;
                    if (animal)
                    {
                        PawnKindDef kindDef = DefDatabase<PawnKindDef>.GetNamedSilentFail("Warg") ?? PawnKindDefOf.Thrumbo;
                        patient = PawnGenerator.GeneratePawn(new PawnGenerationRequest(kindDef, Faction.OfPlayer, fixedBiologicalAge: 5f));
                        Spawn(patient, middle + new IntVec3(1, 0, 0));
                    }
                    else
                    {
                        patient = NewPawn(middle + new IntVec3(1, 0, ground ? 0 : -1), null);
                    }
                    Pawn doctor = NewDoctor(middle + new IntVec3(-2, 0, -1));
                    Wound(patient, animal ? 3 : 8);   // (a warg dies of eight)
                    if (bed != null)
                    {
                        HealthUtility.AdjustSeverity(patient, HediffDefOf.Anesthetic, 1f);   // (down and kept there)
                        patient.jobs.Notify_TuckedIntoBed(bed);
                    }
                    else
                    {
                        // On the floor it goes down where it stands, as in play, so it falls and lies as a ragdoll (which
                        // steps by frame time, none while the test steps the game paused: so that runs at normal speed).
                        if (patient.jobs != null)
                        {
                            Hold(patient);
                        }
                        Look(patient, 0f);
                        yield return WaitReal(2f);
                        HealthUtility.AdjustSeverity(patient, HediffDefOf.Anesthetic, 1f);
                        yield return Unpaused(patient, () => false, 4f);
                        Note(name + ": fallen, " + WalkFigures.AutoLying(patient));
                        yield return Shot(name + "_fallen");
                    }
                    Thing medicine = null;
                    if (meds)
                    {
                        Thing m = ThingMaker.MakeThing(ThingDefOf.MedicineIndustrial);
                        m.stackCount = 10;
                        medicine = Spawn(m, middle + new IntVec3(-3, 0, 2));
                    }
                    if (ground && doctor.drafter != null)
                    {
                        doctor.drafter.Drafted = true;
                    }
                    Look(patient, 0f);
                    yield return WaitReal(3f);
                    int untendedBefore = Untended(patient);
                    string kind = null;
                    float work = 0f, carried = 0f;
                    int tendTicks = 0;
                    bool tending = false, placed = false, topShot = false;
                    float nearest = float.MaxValue;
                    float facingOff = 0f;
                    for (int i = 0; i < 200; i++)
                    {
                        if (bed != null && !patient.InBed())
                        {
                            patient.jobs.Notify_TuckedIntoBed(bed);
                        }
                        if (doctor.CurJobDef != JobDefOf.TendPatient && Untended(patient) > 0)
                        {
                            // (begun again after each tend, as the game would have the doctor go on to the next wound)
                            Job job = JobMaker.MakeJob(JobDefOf.TendPatient, patient, medicine != null && medicine.Spawned ? medicine : null);
                            job.count = 1;
                            job.playerForced = true;
                            job.draftedTend = ground;
                            doctor.jobs.StartJob(job, JobCondition.InterruptForced);
                        }
                        yield return Ticks(15, "tend_" + name, doctor);
                        Vector3? beside = Field<Vector3?>(doctor, "workBeside");
                        lookAt = Vector3.Lerp(beside ?? doctor.DrawPos, patient.DrawPos, 0.5f);
                        if (doctor.CurJobDef == JobDefOf.TendPatient && (doctor.pather == null || !doctor.pather.Moving))
                        {
                            tending = true;
                            tendTicks += 15;
                        }
                        carried = Mathf.Max(carried, Field<float>(doctor, "carry"));
                        string k = Field<string>(doctor, "workKind");
                        float w = Field<float>(doctor, "work");
                        if (k != null && w > 0.5f)
                        {
                            kind = k;
                        }
                        work = Mathf.Max(work, w);
                        Vector3[] joints = animal ? new[] { patient.DrawPos } : Field<Vector3[]>(patient, "lyingJoints");
                        if (animal && k == "crouch" && w > 0.9f && beside.HasValue)
                        {
                            // (facing the animal's body: its workFace against the way from where it kneels to the animal)
                            Vector3 to = patient.DrawPos - beside.Value;
                            to.y = 0f;
                            facingOff = Mathf.Max(facingOff, Mathf.Abs(Mathf.DeltaAngle(Field<float>(doctor, "workFace"), to.AngleFlat())));
                        }
                        if (k == "crouch" && w > 0.9f && beside.HasValue && joints != null)
                        {
                            placed = true;
                            foreach (Vector3 j in joints)
                            {
                                Vector3 d = j - beside.Value;
                                d.y = 0f;
                                nearest = Mathf.Min(nearest, d.magnitude);
                            }
                        }
                        if (i % 20 == 19)
                        {
                            yield return Shot(name + "_t" + (i + 1) * 15);
                        }
                        if (!topShot && w > 0.95f && (doctor.pather == null || !doctor.pather.Moving))
                        {
                            // (from above, where the knees and hands show against the body)
                            topShot = true;
                            float was = lookPitch, wasD = lookDistance;
                            lookPitch = 75f;
                            lookDistance = 3f;
                            lookAt = patient.DrawPos;
                            yield return Shot(name + "_above");
                            lookPitch = was;
                            lookDistance = wasD;
                            Note(name + ": patient " + WalkFigures.AutoLying(patient));
                        }
                        if (Untended(patient) == 0 && i > 20)
                        {
                            yield return Shot(name + "_done");
                            break;
                        }
                    }
                    int untendedAfter = Untended(patient);
                    if (where == "floor")
                    {
                        // (the doctor gone: still on its back, not curled on its side again)
                        if (doctor.jobs != null)
                        {
                            doctor.jobs.EndCurrentJob(JobCondition.InterruptForced);
                        }
                        doctor.Position = middle + new IntVec3(-4, 0, -3);
                        doctor.Notify_Teleported();
                        if (doctor.drafter != null)
                        {
                            doctor.drafter.Drafted = false;
                        }
                        Hold(doctor);
                        yield return Ticks(120, "tend_" + name + "_after", patient);
                        lookAt = patient.DrawPos;
                        string after = WalkFigures.AutoLying(patient);
                        Check(name + ": stays on its back after", (after.Contains("lying clip sleep") || after.Contains("lying clip downed,")) && after.Contains("ragdoll False"), after);
                        yield return Shot(name + "_after");
                    }
                    Check(name + ": tended", untendedAfter < untendedBefore,
                        untendedBefore + " wounds untended before, " + untendedAfter + " after; job " + (doctor.CurJobDef != null ? doctor.CurJobDef.defName : "none")
                        + ", " + tendTicks + " ticks at it, patient " + patient.GetPosture() + (bed != null ? ", in bed " + patient.InBed() : ""));
                    Check(name + ": work_" + wantKind[c], kind == wantKind[c] && work > 0.9f, "work kind " + (kind ?? "none") + ", weight " + work.ToString("F2"));
                    if (animal)
                    {
                        Check(name + ": faces the animal", placed && facingOff < 60f, "most off the way to its middle " + facingOff.ToString("F0") + " degrees");
                        Check(name + ": knelt off the animal's middle", placed && nearest > 0.3f && nearest < 1.6f,
                            placed ? "hips " + nearest.ToString("F2") + " cells from its middle" : "not placed beside (KneelBeside)");
                    }
                    else if (wantKind[c] == "crouch")
                    {
                        Check(name + ": knelt beside, off the patient", placed && nearest > 0.3f && nearest < 1f,
                            placed ? "hips " + nearest.ToString("F2") + " cells from the patient's nearest joint" : "not placed beside (KneelBeside)");
                    }
                    if (meds)
                    {
                        Check(name + ": medicine carried over", carried > 0.5f, "carry weight reached " + carried.ToString("F2")
                            + ", medicine left " + (medicine != null && !medicine.Destroyed ? medicine.stackCount.ToString() : "none"));
                    }
                    Note(name + ": doctor at " + doctor.Position + ", patient at " + patient.Position + ", tending " + tending + ", drafted " + doctor.Drafted);
                    if (doctor.jobs != null)
                    {
                        doctor.jobs.EndCurrentJob(JobCondition.InterruptForced);
                    }
                }
            }
            Note("Look: in a bed stood at its side working over the patient; by the spot and on the floor knelt beside them, hands at the body, not inside it. With medicine it is carried over first, and not left floating in the hands at the work.");
        }

        // A hungry patient fed in a bed, on a sleeping spot and downed on the floor (feed_<where> for one), pictures from
        // two sides and from above while it is at it. Run with M3AT_FEED_TAME=1 to see the taming clips in its place
        // (tame at the bed, tame_kneel on the ground).
        private static IEnumerator FeedTest(string only)
        {
            string[] places = { "bed", "spot", "floor" };
            foreach (string where in places)
            {
                if (only != null && only != where)
                {
                    continue;
                }
                ClearPatch();
                Building_Bed bed = null;
                if (where != "floor")
                {
                    ThingDef bedDef = DefDatabase<ThingDef>.GetNamed(where == "spot" ? "SleepingSpot" : "Bed");
                    Thing made = ThingMaker.MakeThing(bedDef, bedDef.MadeFromStuff ? ThingDefOf.WoodLog : null);
                    made.SetFaction(Faction.OfPlayer);
                    bed = (Building_Bed)Spawn(made, middle + new IntVec3(1, 0, 0), Rot4.North);
                    bed.Medical = true;
                }
                Pawn patient = NewPawn(middle + new IntVec3(1, 0, where == "floor" ? 0 : -1), null);
                Pawn feeder = NewDoctor(middle + new IntVec3(-2, 0, -1));
                if (bed != null)
                {
                    HealthUtility.AdjustSeverity(patient, HediffDefOf.Anesthetic, 1f);
                    patient.jobs.Notify_TuckedIntoBed(bed);
                }
                else
                {
                    Hold(patient);
                    Look(patient, 0f);
                    yield return WaitReal(2f);
                    HealthUtility.AdjustSeverity(patient, HediffDefOf.Anesthetic, 1f);
                    yield return Unpaused(patient, () => false, 4f);
                }
                if (patient.needs.food != null)
                {
                    patient.needs.food.CurLevel = 0.05f;
                }
                Thing meal = Spawn(ThingMaker.MakeThing(ThingDefOf.MealSimple), middle + new IntVec3(-3, 0, 1));
                if (where == "floor" && feeder.drafter != null)
                {
                    feeder.drafter.Drafted = true;
                }
                Look(patient, 0f);
                yield return WaitReal(2f);
                Dictionary<string, int> kinds = new Dictionary<string, int>();
                int atWork = 0;
                bool shot = false;
                for (int i = 0; i < 160; i++)
                {
                    if (bed != null && !patient.InBed())
                    {
                        patient.jobs.Notify_TuckedIntoBed(bed);
                    }
                    if (patient.needs.food != null)
                    {
                        patient.needs.food.CurLevel = Mathf.Min(patient.needs.food.CurLevel, 0.05f);
                    }
                    if (feeder.CurJobDef != JobDefOf.FeedPatient)
                    {
                        if (meal == null || meal.Destroyed)
                        {
                            break;
                        }
                        Job job = JobMaker.MakeJob(JobDefOf.FeedPatient, meal, patient);
                        job.count = 1;
                        job.playerForced = true;
                        feeder.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    yield return Ticks(15, "feed_" + where, feeder);
                    Vector3? beside = Field<Vector3?>(feeder, "workBeside");
                    lookAt = Vector3.Lerp(beside ?? feeder.DrawPos, patient.DrawPos, 0.5f);
                    string k = Field<string>(feeder, "workKind");
                    float w = Field<float>(feeder, "work");
                    if (k != null && w > 0.5f)
                    {
                        kinds[k] = kinds.TryGetValue(k, out int n) ? n + 1 : 1;
                        atWork++;
                    }
                    if (!shot && k != null && w > 0.95f && (feeder.pather == null || !feeder.pather.Moving))
                    {
                        shot = true;
                        yield return Shot(where);
                        yield return Ticks(30, "feed_" + where, feeder);
                        yield return Shot(where + "_later");
                        float was = lookPitch, wasD = lookDistance;
                        lookPitch = 75f;
                        lookDistance = 3f;
                        lookAt = patient.DrawPos;
                        yield return Shot(where + "_above");
                        lookPitch = was;
                        lookDistance = wasD;
                    }
                    if (shot && atWork > 12)
                    {
                        break;
                    }
                }
                string want = WalkFigures.FeedAsTame ? (where == "bed" ? "tame" : "tame_kneel") : (where == "bed" ? "bench" : "crouch");
                Check(where + ": work_" + want, kinds.ContainsKey(want), atWork > 0 ? "work kinds " + string.Join(", ", kinds.Keys) : "never at work; job "
                    + (feeder.CurJobDef != null ? feeder.CurJobDef.defName : "none") + ", patient " + patient.GetPosture() + (bed != null ? ", in bed " + patient.InBed() : ""));
                if (feeder.jobs != null)
                {
                    feeder.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
            Note("Look: the meal in hand, held out to the patient's face; at the bed stood, on the ground knelt beside them, not inside them.");
        }

        // A patient in a bed in each state the game puts one in, and whoever sees to them: they should be stood at the
        // bed (bench), never knelt as on the floor (crouch). Looking for the case seen in play of a doctor kneeling at a
        // bed patient.
        private static IEnumerator TendBedTest()
        {
            string[] cases = { "awake", "asleep", "anesthetic", "painshock", "feed", "downed_on_bed", "hospital" };
            foreach (string c in cases)
            {
                ClearPatch();
                ThingDef bedDef = DefDatabase<ThingDef>.GetNamed(c == "hospital" ? "HospitalBed" : "Bed");
                Thing made = ThingMaker.MakeThing(bedDef, bedDef.MadeFromStuff ? ThingDefOf.WoodLog : ThingDefOf.Steel);
                made.SetFaction(Faction.OfPlayer);
                Building_Bed bed = (Building_Bed)Spawn(made, middle + new IntVec3(1, 0, 0), Rot4.North);
                bed.Medical = true;
                Pawn patient = NewPawn(middle + new IntVec3(1, 0, c == "downed_on_bed" ? 0 : -1), null);
                Pawn doctor = NewDoctor(middle + new IntVec3(-2, 0, -1));
                if (c != "painshock")
                {
                    Wound(patient, 6);
                }
                else
                {
                    // (bruises enough for pain shock, awake; no bleeding to kill it meanwhile)
                    HediffDef bruise = DefDatabase<HediffDef>.GetNamed("Bruise");
                    int added = 0;
                    foreach (BodyPartRecord part in patient.health.hediffSet.GetNotMissingParts())
                    {
                        if (part.depth == BodyPartDepth.Outside && part.def.GetMaxHealth(patient) >= 15f && added < 16
                            && part.def.defName != "Head" && part.def.defName != "Neck")
                        {
                            Hediff_Injury hurt = (Hediff_Injury)HediffMaker.MakeHediff(bruise, patient, part);
                            hurt.Severity = part.def.GetMaxHealth(patient) * 0.35f;
                            patient.health.AddHediff(hurt);
                            added++;
                        }
                    }
                }
                if (patient.Dead)
                {
                    Check(c + ": patient alive", false, "died of its wounds");
                    continue;
                }
                if (c == "anesthetic" || c == "feed" || c == "hospital" || c == "downed_on_bed")
                {
                    HealthUtility.AdjustSeverity(patient, HediffDefOf.Anesthetic, 1f);
                }
                if (c != "downed_on_bed")
                {
                    patient.jobs.Notify_TuckedIntoBed(bed);
                }
                if (patient.needs.rest != null)
                {
                    patient.needs.rest.CurLevel = c == "asleep" ? 0.05f : 1f;
                }
                Thing meal = null;
                if (c == "feed")
                {
                    if (patient.needs.food != null)
                    {
                        patient.needs.food.CurLevel = 0.05f;
                    }
                    Thing m = ThingMaker.MakeThing(ThingDefOf.MealSimple);
                    meal = Spawn(m, middle + new IntVec3(-3, 0, 1));
                }
                Look(patient, 0f);
                yield return WaitReal(2f);
                Dictionary<string, int> kinds = new Dictionary<string, int>();
                int atWork = 0;
                string fill = null;
                for (int i = 0; i < 80; i++)
                {
                    if (patient.needs.rest != null && c != "asleep")
                    {
                        patient.needs.rest.CurLevel = 1f;
                    }
                    if (c != "downed_on_bed" && !patient.InBed() && patient.Downed)
                    {
                        patient.jobs.Notify_TuckedIntoBed(bed);
                    }
                    JobDef want = c == "feed" ? JobDefOf.FeedPatient : JobDefOf.TendPatient;
                    if (doctor.CurJobDef != want)
                    {
                        Job job = c == "feed" ? JobMaker.MakeJob(JobDefOf.FeedPatient, meal, patient) : JobMaker.MakeJob(JobDefOf.TendPatient, patient);
                        job.count = 1;
                        job.playerForced = true;
                        if (c == "feed" && (meal == null || meal.Destroyed))
                        {
                            break;
                        }
                        doctor.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    yield return Ticks(15, "tendbed_" + c, doctor);
                    lookAt = Vector3.Lerp(doctor.DrawPos, patient.DrawPos, 0.5f);
                    string k = Field<string>(doctor, "workKind");
                    if (k != null && Field<float>(doctor, "work") > 0.5f)
                    {
                        kinds[k] = kinds.TryGetValue(k, out int n) ? n + 1 : 1;
                        atWork++;
                        if (atWork == 4)
                        {
                            yield return Shot(c);
                            fill = "patient " + patient.GetPosture() + ", in bed " + patient.InBed() + ", current bed "
                                + (patient.CurrentBed() != null ? patient.CurrentBed().def.defName : "none") + ", doctor job "
                                + doctor.CurJobDef?.defName + " A " + doctor.CurJob?.targetA + " B " + doctor.CurJob?.targetB
                                + ", lying " + WalkFigures.AutoLying(patient);
                        }
                    }
                    if (atWork > 12)
                    {
                        break;
                    }
                }
                string seen = string.Join(", ", kinds.Keys);
                Check(c + ": stood at the bed", atWork > 0 && !kinds.ContainsKey("crouch") && kinds.ContainsKey("bench"),
                    (atWork > 0 ? "work kinds " + seen : "never at work") + "; " + (fill ?? "patient " + patient.GetPosture() + ", in bed " + patient.InBed()
                    + ", doctor job " + (doctor.CurJobDef != null ? doctor.CurJobDef.defName : "none")));
                if (doctor.jobs != null)
                {
                    doctor.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
            Note("Look: in every case the doctor stood at the bed's side working over the patient, not knelt on the floor.");
        }

        private static Pawn NewDoctor(IntVec3 at)
        {
            Pawn pawn = null;
            for (int i = 0; i < 30; i++)
            {
                pawn = PawnGenerator.GeneratePawn(PawnKindDefOf.Colonist, Faction.OfPlayer);
                if (!pawn.WorkTypeIsDisabled(WorkTypeDefOf.Doctor) && !pawn.WorkTagIsDisabled(WorkTags.Violent))
                {
                    break;
                }
            }
            pawn.equipment.DestroyAllEquipment();
            Spawn(pawn, at);
            pawn.Rotation = Rot4.South;
            return pawn;
        }

        // Cuts on the outside parts, none bleeding much, a few of each so a tend or two leaves more to do.
        private static void Wound(Pawn pawn, int count)
        {
            List<BodyPartRecord> parts = new List<BodyPartRecord>();
            foreach (BodyPartRecord part in pawn.health.hediffSet.GetNotMissingParts())
            {
                if (part.depth == BodyPartDepth.Outside && part.def.hitPoints >= 15)
                {
                    parts.Add(part);
                }
            }
            for (int i = 0; i < count && parts.Count > 0; i++)
            {
                Hediff_Injury cut = (Hediff_Injury)HediffMaker.MakeHediff(DefDatabase<HediffDef>.GetNamed(i % 2 == 0 ? "Cut" : "Bruise"), pawn, parts[(i * 7) % parts.Count]);
                cut.Severity = 2f;
                pawn.health.AddHediff(cut);
            }
        }

        private static int Untended(Pawn pawn)
        {
            int n = 0;
            foreach (Hediff h in pawn.health.hediffSet.hediffs)
            {
                if (h.TendableNow())
                {
                    n++;
                }
            }
            return n;
        }

        // Each bow (Bow_Short, Bow_Recurve, Bow_Great, Biotech's Flamebow): drafted holding it, then shooting at a wall
        // (AttackStatic, as a forced attack), drawn from nock_ to aim_ over the warm-up and loosed into fire_. Under
        // Combat Extended the bow is given its arrows. bows_<defName> for one, bows_parka for all of them in a parka. One archer shoots them all.
        // bows_slab: all of them drawn as their sprites' slabs (IsoRim's "Weapons as 3D models" off for the run, not saved),
        // checking the left fist closes on the stave about its middle (WalkFigures.AutoSlabGrip) held and drawn.
        private static IEnumerator BowTest(string only)
        {
            bool slab = only == "slab";
            if (!slab)
            {
                return BowRun(BowList(only), false, only == "parka");
            }
            return WithoutWeaponModels(BowRun(BowList(null), true));
        }

        private static List<string> BowList(string only)
        {
            List<string> bows = new List<string>();
            foreach (string bow in new[] { "Bow_Short", "Bow_Recurve", "Bow_Great", "Flamebow" })
            {
                if (only == null || only == "parka" || only == "slab" || only == bow)
                {
                    bows.Add(bow);
                }
            }
            return bows;
        }

        // weapons_<name>+<name>...: each a weapon's defName, or a mod's packageId for every weapon that mod adds (a mod's
        // weapons, sorted by WalkFigures.KindOf and TypeOf as the export doesn't name them). Run as the bows are: held
        // drafted, then a ranged one shot at the wall (a thrown one thrown), a melee one only held.
        private static List<string> WeaponsNamed(string[] names)
        {
            List<string> found = new List<string>();
            foreach (string name in names)
            {
                bool mod = false;
                foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
                {
                    if (def.IsWeapon && !def.destroyOnDrop && def.equipmentType == EquipmentType.Primary && def.modContentPack != null
                        && string.Equals(def.modContentPack.PackageId, name, StringComparison.OrdinalIgnoreCase) && !found.Contains(def.defName))
                    {
                        found.Add(def.defName);
                        mod = true;
                    }
                }
                if (!mod)
                {
                    found.Add(name);
                }
            }
            return found;
        }

        // Runs a scenario with the slabScale option at M3AT_SLAB_SCALE if that is set (put back after; never written to disk).
        private static IEnumerator WithSlabScale(IEnumerator inner)
        {
            float was = SettingsMod.Settings.slabScale, set;
            string env = LaunchEnv.Get("M3AT_SLAB_SCALE");
            if (env != null && float.TryParse(env, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out set))
            {
                SettingsMod.Settings.slabScale = set;
            }
            Note("Sprite slabs at " + SettingsMod.Settings.slabScale.ToString("F2") + " of their type's size.");
            try
            {
                while (inner.MoveNext())
                {
                    yield return inner.Current;
                }
            }
            finally
            {
                SettingsMod.Settings.slabScale = was;
            }
        }

        private const float BigWeapons = 1.4f;

        // Runs a scenario with every weapon type's size in the options times their export's (put back after; never
        // written to disk).
        private static IEnumerator WithTypeSizes(float times, IEnumerator inner)
        {
            Dictionary<string, float> was = new Dictionary<string, float>(SettingsMod.Settings.weaponScales);
            foreach (KeyValuePair<string, float> t in WalkFigures.TypeDefaults())
            {
                SettingsMod.Settings.weaponScales[t.Key] = t.Value * times;
            }
            Note("Weapon type sizes " + times.ToString("F2") + " times the export's.");
            try
            {
                while (inner.MoveNext())
                {
                    yield return inner.Current;
                }
            }
            finally
            {
                SettingsMod.Settings.weaponScales = was;
            }
        }

        // Runs a scenario with IsoRim's weapon models off (its setting, put back after; never written to disk).
        private static IEnumerator WithoutWeaponModels(IEnumerator inner)
        {
            IsoRim.IsoRimSettings st = IsoRim.IsoRimMod.Settings;
            bool was = st.weaponModels3D;
            st.weaponModels3D = false;
            Note("IsoRim's weapon models off for this run (was " + (was ? "on" : "off") + ").");
            try
            {
                while (inner.MoveNext())
                {
                    yield return inner.Current;
                }
            }
            finally
            {
                st.weaponModels3D = was;
            }
        }

        // The slab's grip, checked: the fist on the art (within SlabGripPixels of a solid pixel of a 128 px read) and within
        // SlabGripAlong of the art's middle along its length.
        private const float SlabGripPixels = 3f;
        private const float SlabGripAlong = 0.25f;

        private static void CheckSlabGrip(Pawn pawn, string what)
        {
            float nearest, along, across;
            string text;
            bool read = WalkFigures.AutoSlabGrip(pawn, out nearest, out along, out across, out text);
            Check(what + ": fist on the art", read && nearest <= SlabGripPixels, text);
            Check(what + ": fist near the middle", read && Mathf.Abs(along) <= SlabGripAlong, text);
        }

        // Where IsoRim starts a shot's drawn flight now (Projectiles.Muzzle, as Begin asks it) against the barrel end we last
        // reported (Projectiles.LastTip), true space.
        private static string MuzzleNote(Pawn pawn, ThingDef gun, out float off)
        {
            off = float.PositiveInfinity;
            Type t = AccessTools.TypeByName("IsoRim.Projectiles");
            object[] last = { pawn, Vector3.zero, 0 };
            bool had = (bool)AccessTools.Method(t, "LastTip").Invoke(null, last);
            Vector3 dir = pawn.stances.curStance is Stance_Busy b && b.focusTarg.IsValid ? (b.focusTarg.Cell.ToVector3Shifted() - pawn.DrawPos).normalized : Vector3.forward;
            dir.y = 0f;
            Vector3 m = (Vector3)AccessTools.Method(t, "Muzzle", new[] { typeof(Thing), typeof(ThingDef), typeof(Vector3), typeof(Vector3) })
                .Invoke(null, new object[] { pawn, gun, pawn.DrawPos, dir.normalized });
            Vector3 tip = (Vector3)last[1];
            if (had)
            {
                off = (m - tip).magnitude;
            }
            return "IsoRim muzzle " + m.ToString("F3") + ", our tip " + (had ? tip.ToString("F3") + " age " + last[2] + ", off " + off.ToString("F3") : "none")
                + ", pawn " + pawn.DrawPos.ToString("F3");
        }

        private static IEnumerator BowRun(List<string> weapons, bool slab, bool parka = false)
        {
            Pawn pawn = null;
            Thing wall = null;
            bool parkaOn = false;
            bool bows = weapons.Count > 0 && weapons[0].StartsWith("Bow_");
            if (weapons.Count == 0)
            {
                Check("weapons found", false, "no weapon by those names or mods");
            }
            foreach (string bow in weapons)
            {
                if (DefDatabase<ThingDef>.GetNamedSilentFail(bow) == null)
                {
                    Note(bow + ": not loaded, skipped.");
                    continue;
                }
                // (one archer for every bow, so they are compared on the same body and clothes; parka: in a parka, as the
                // arms are pushed out past a thick garment, ArmsOut)
                // (or downed: the doomsday rocket's blast at the wall downed its shooter, and every weapon after it failed)
                if (pawn == null || !pawn.Spawned || pawn.Downed || pawn.Dead)
                {
                    if (pawn != null && pawn.Spawned)
                    {
                        pawn.Destroy();
                    }
                    ClearPatch();
                    pawn = NewPawn(middle, null);
                    if (pawn.story != null)
                    {
                        pawn.story.bodyType = BodyTypeDefOf.Male;
                    }
                    pawn.apparel.DestroyAll();
                    foreach (string worn in new[] { "Apparel_BasicShirt", "Apparel_Pants" })
                    {
                        pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(ThingDef.Named(worn), ThingDefOf.Cloth));
                    }
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    wall = ThingMaker.MakeThing(ThingDefOf.Wall, ThingDefOf.BlocksGranite);
                    wall.SetFaction(Faction.OfPlayer);
                    wall = Spawn(wall, middle + new IntVec3(0, 0, -7));   // (south, so the shooter faces the camera's side)
                }
                if (wall != null && (wall.Destroyed || !wall.Spawned))
                {
                    wall = ThingMaker.MakeThing(ThingDefOf.Wall, ThingDefOf.BlocksGranite);   // (shot or blown down by the last one)
                    wall.SetFaction(Faction.OfPlayer);
                    wall = Spawn(wall, middle + new IntVec3(0, 0, -7));
                }
                else if (wall != null)
                {
                    wall.HitPoints = wall.MaxHitPoints;
                }
                if (parka && !parkaOn)
                {
                    pawn.apparel.Wear((Apparel)ThingMaker.MakeThing(ThingDef.Named("Apparel_Parka"), ThingDefOf.Cloth));
                    pawn.Drawer.renderer.SetAllGraphicsDirty();
                    parkaOn = true;
                }
                pawn.drafter.Drafted = false;
                pawn.equipment.DestroyAllEquipment();
                pawn.inventory.innerContainer.ClearAndDestroyContents();
                pawn.equipment.AddEquipment((ThingWithComps)ThingMaker.MakeThing(ThingDef.Named(bow)));
                string ammo = GiveAmmo(pawn);
                pawn.jobs.StopAll();
                yield return Ticks(30, bow + "_swap", pawn);
                // (holstered, close up: from the side and the front)
                Look(pawn, 0f);
                lookDistance = 2.2f;
                lookHeight = 0.75f;
                lookYaw = 90f;
                yield return Shot(bow + "_holstered_close");
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                lookYaw = 0f;
                pawn.drafter.Drafted = true;
                Look(pawn, 0f);
                yield return WaitReal(1f);
                // (the draw from the holster runs on frame time times the game's speed, StepDraw, which is none while the
                // test steps the game paused: so run it at normal speed until the bow is in the hands)
                yield return Unpaused(pawn, () => Field<float>(pawn, "drawAt") < 0f && Field<bool>(pawn, "handHeld"), 4f);
                float drafted = 0f;
                string stance = null;
                // (Combat Extended reloads a weapon given ammo as it is drafted: its hold pictures and notes were of the
                // reload, the hands at the magazine, until 2026-12-06; waited out, as armourgrip does)
                for (int i = 0; i < 60 && pawn.CurJobDef?.defName == "ReloadWeapon"; i++)
                {
                    yield return Ticks(10, bow + "_reload", pawn);
                }
                for (int i = 0; i < 8; i++)
                {
                    yield return Ticks(15, bow + "_hold", pawn);
                    drafted = Mathf.Max(drafted, Field<float>(pawn, "drafted"));
                    stance = Field<string>(pawn, "stance") ?? stance;
                }
                WalkFigures.AutoSlabFist.Remove(pawn.thingIDNumber);
                yield return Ticks(2, bow + "_hold", pawn);
                yield return Shot(bow + "_hold");
                Note(bow + ": " + WalkFigures.AutoWeapon(pawn));
                if (slab)
                {
                    Check(bow + ": drawn as a slab", WalkFigures.AutoWeapon(pawn).StartsWith("slab True"), WalkFigures.AutoWeapon(pawn));
                    CheckSlabGrip(pawn, bow + " held");
                }
                lookDistance = 2.2f;
                lookHeight = 0.75f;
                lookYaw = 90f;
                yield return Shot(bow + "_hold_close");
                lookDistance = LookDistance;
                lookHeight = LookHeight;
                lookYaw = 0f;
                Check(bow + ": drafted stance", drafted >= 0.99f && stance != null && stance.StartsWith("drafted_"),
                    "drafted " + drafted.ToString("F2") + ", stance " + (stance ?? "none") + ", held " + (pawn.equipment.Primary != null ? pawn.equipment.Primary.def.defName : "nothing"));
                ThingDef held = ThingDef.Named(bow);
                if (held.IsMeleeWeapon)
                {
                    pawn.drafter.Drafted = false;
                    continue;   // (only held: a blow at a wall wants a target to walk to)
                }
                bool thrown = WalkFigures.AutoThrown(held);
                Verb verb = pawn.equipment.PrimaryEq != null ? pawn.equipment.PrimaryEq.PrimaryVerb : null;
                int lastShot = verb != null ? verb.LastShotTick : -1;
                int shots = 0;
                float aim = 0f;
                string aimName = null;
                bool warmShot = false, fireShot = false;
                // A beam (Verb_ShootBeam: the beam graser) is watched from the side and close, through the whole sweep, to see
                // the barrel against the beam.
                bool beam = verb is Verb_ShootBeam;
                float kickMost = 0f;
                if (beam)
                {
                    lookDistance = 3f;
                    lookHeight = 0.75f;
                    lookYaw = 90f;
                }
                for (int i = 0; i < 160; i++)
                {
                    if (pawn.CurJobDef != JobDefOf.AttackStatic && pawn.CurJobDef?.defName != "ReloadWeapon")
                    {
                        Job job = JobMaker.MakeJob(JobDefOf.AttackStatic, wall);
                        job.playerForced = true;
                        pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                    }
                    yield return Ticks(5, bow + "_fire", pawn);
                    Look(pawn, beam ? 90f : 0f);
                    kickMost = Mathf.Max(kickMost, WalkFigures.AutoKick(pawn));
                    if (beam)
                    {
                        lookDistance = 3f;   // (the warm-up's close shots put the camera back)
                        lookHeight = 0.75f;
                    }
                    aim = Mathf.Max(aim, Field<float>(pawn, "aim"));
                    aimName = Field<string>(pawn, "aimName") ?? aimName;
                    if (verb != null && verb.LastShotTick != lastShot)
                    {
                        lastShot = verb.LastShotTick;
                        shots++;
                        float off;
                        string muzzle = MuzzleNote(pawn, held, out off);
                        Check(bow + ": shot " + shots + " leaves the drawn barrel end", off < 0.01f, muzzle);
                        KeyValuePair<float, string> front;
                        if (WalkFigures.AutoFront.TryGetValue(pawn.thingIDNumber, out front))
                        {
                            // (the barrel end against the drawn model's front: right however the grip tool turns it)
                            Check(bow + ": shot " + shots + " barrel end at the model's front", Mathf.Abs(front.Key) < 0.05f, front.Value);
                        }
                        if (!fireShot)
                        {
                            fireShot = true;
                            yield return Shot(bow + "_loosed");
                        }
                    }
                    if (pawn.Dead || pawn.Downed || !pawn.Spawned)
                    {
                        Note(bow + ": its shooter " + (pawn.Dead ? "killed" : "downed") + " by its own shot; a new one for the next");
                        break;   // (the doomsday rocket at the wall: the next weapon gets a new pawn)
                    }
                    if (!warmShot && pawn.stances.curStance is Stance_Warmup warm && warm.ticksLeft < 20)
                    {
                        warmShot = true;
                        WalkFigures.AutoSlabFist.Remove(pawn.thingIDNumber);
                        yield return Shot(bow + "_drawn");
                        Note(bow + " aiming: " + WalkFigures.AutoWeapon(pawn));
                        if (slab)
                        {
                            CheckSlabGrip(pawn, bow + " drawn");
                        }
                        lookDistance = 2.2f;
                        lookHeight = 0.75f;
                        lookYaw = 90f;
                        yield return Shot(bow + "_drawn_close");
                        lookDistance = LookDistance;
                        lookHeight = LookHeight;
                        lookYaw = 0f;
                    }
                    if (beam ? shots >= 5 && !(pawn.stances.curStance is Stance_Warmup) && verb.state != VerbState.Bursting : shots >= 3 || thrown && shots >= 1)
                    {
                        break;
                    }
                }
                Note(bow + ": most kick while firing " + kickMost.ToString("F2") + (beam ? " (a beam; held steady unless beam_kick)" : ""));
                if (beam)
                {
                    lookDistance = LookDistance;
                    lookHeight = LookHeight;
                    lookYaw = 0f;
                }
                Check(bow + ": aimed", thrown || aim >= 0.99f && aimName != null, "aim " + aim.ToString("F2") + ", aim clips " + (aimName ?? "none"));
                Check(bow + ": shooting", shots >= (thrown ? 1 : 2), shots + " shots, job " + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none")
                    + ", stance " + pawn.stances?.curStance?.GetType().Name + (ammo != null ? ", ammo " + ammo : ""));
                if (!pawn.Dead && pawn.Spawned && pawn.drafter != null)
                {
                    pawn.drafter.Drafted = false;
                    pawn.jobs.StopAll();
                }
            }
            if (!bows)
            {
                Note("Look: each weapon held in its kind's drafted stance, the model (or slab) in the fist the right way round and about the size of the kind's own; aimed along the barrel at the wall.");
                yield break;
            }
            Note("Look: drafted the bow held low in front in the left hand; shooting side on, the string drawn back to the face (drawn), the arrow loosed (loosed); the bow model in the left fist throughout.");
        }

        // Every gun loaded (not thrown), with how long its art is drawn and the kind it is sorted as, to set
        // WalkFigures.PistolLongest between the sidearms and the long guns. No pawn; notes only, and one check that
        // the game's own pistols and long guns fall either side of it.
        // retextured: no pawn. Every weapon of the game's own (Core and the DLCs) a pawn can hold, with how IsoRim binds its
        // model (Api.HowBound), what WeaponRule answers and whether it is drawn as its model (WalkFigures.ShowsModel), with the
        // retexturedWeaponModels option on and then off (put back after; not saved). With the IsoRim Waylith CE pack keeping
        // the vanilla ModelDefs (since its release of 2026-11-18), every weapon CE redraws should be bound by its own name and
        // drawn as its model with the option on, and as CE's sprite with it off; other weapons the same both ways.
        private static IEnumerator RetexturedTest()
        {
            yield return WaitReal(1f);
            Settings st = SettingsMod.Settings;
            bool was = st.retexturedWeaponModels;
            int official = 0, modelOn = 0, spriteOff = 0, unbound = 0, flipped = 0, restoredSeen = 0;
            List<string> wrong = new List<string>();
            try
            {
                foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
                {
                    if (!def.IsWeapon || def.equipmentType != EquipmentType.Primary || def.graphicData == null || def.destroyOnDrop
                        || def.modContentPack == null || !def.modContentPack.IsOfficialMod
                        || !def.IsWithinCategory(ThingCategoryDefOf.Weapons))   // (CE makes a wood log and beer weapons too)
                    {
                        continue;
                    }
                    official++;
                    Thing thing = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                    string how = IsoRim.Api.HowBound(def);
                    st.retexturedWeaponModels = true;
                    bool? ruleOn = WalkFigures.AutoWeaponRule(def);
                    bool onModel = WalkFigures.AutoShowsModel(thing);
                    st.retexturedWeaponModels = false;
                    bool? ruleOff = WalkFigures.AutoWeaponRule(def);
                    bool offModel = WalkFigures.AutoShowsModel(thing);
                    if (how == null)
                    {
                        unbound++;
                    }
                    if (onModel)
                    {
                        modelOn++;
                    }
                    if (!offModel)
                    {
                        spriteOff++;
                    }
                    if (onModel != offModel)
                    {
                        flipped++;
                    }
                    Note(def.defName + " [" + def.modContentPack.PackageId + "] bound by " + (how ?? "nothing") + "; on: rule "
                        + (ruleOn.HasValue ? ruleOn.Value.ToString() : "null") + ", " + (onModel ? "model" : "sprite") + "; off: rule "
                        + (ruleOff.HasValue ? ruleOff.Value.ToString() : "null") + ", " + (offModel ? "model" : "sprite"));
                    // A weapon bound by its own name keeps its model with the option on; off, it is never forced to the
                    // model (the rule says nothing, or false), and the option never makes one the sprite.
                    bool own = how == "thingDef" || (how != null && how.StartsWith("rule:"));   // a rule: RestoredModels' (an older CE pack)
                    if (own && !onModel)
                    {
                        wrong.Add(def.defName + ": bound by its own name but no model with the option on");
                    }
                    if (how != null && how.StartsWith("rule:M3AT_Restored_"))
                    {
                        restoredSeen++;
                    }
                    if (offModel && !onModel)
                    {
                        wrong.Add(def.defName + ": a model only with the option off");
                    }
                    if (ruleOff.HasValue && ruleOff.Value && !how.StartsWith("category:"))
                    {
                        wrong.Add(def.defName + ": the rule forces its model with the option off");
                    }
                }
            }
            finally
            {
                st.retexturedWeaponModels = was;
            }
            Note(restoredSeen + " given back their model by RestoredModels (an older IsoRim Waylith CE pack removed it; none with the Workshop pack).");
            Note(official + " official weapons: " + unbound + " bound by nothing; " + modelOn + " drawn as models with the option on, "
                + spriteOff + " as sprites with it off, " + flipped + " changed by the option.");
            Check("official weapons found", official > 0, official.ToString());
            Check("every weapon bound by its own name has its model with the option on, and the option off never adds one",
                wrong.Count == 0, string.Join("; ", wrong));
        }

        // slabsizes: no pawn. Every weapon of the game's own with an IsoRim model, not thrown: how long its model is drawn held
        // against how long its sprite's slab would be at the same type size, to set the slab's own scale (slabScale). The
        // held size is the type's over the weapon's GroundRatio for a model and over 1 for a slab, so a slab is drawn as
        // long as its art while the model is fitted to the art and then shrunk by the ratio. Each weapon's "match" is the
        // slab scale that would draw its slab as long as its model: its model's length over the ratio, over its art's,
        // for the art drawn now (another mod's, Combat Extended's, where it supplies one) and the game's own.
        private static IEnumerator SlabSizesTest()
        {
            yield return WaitReal(1f);
            Dictionary<string, List<float>> nowByType = new Dictionary<string, List<float>>(), ownByType = new Dictionary<string, List<float>>();
            List<float> allNow = new List<float>(), allOwn = new List<float>(), allNowOther = new List<float>();
            foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
            {
                if (!def.IsWeapon || def.equipmentType != EquipmentType.Primary || def.graphicData == null || def.destroyOnDrop
                    || def.modContentPack == null || !def.modContentPack.IsOfficialMod || !def.IsWithinCategory(ThingCategoryDefOf.Weapons)
                    || WalkFigures.AutoThrown(def))
                {
                    continue;
                }
                Thing thing = ThingMaker.MakeThing(def, def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null);
                float ratio, model, now, own;
                string type;
                if (!WalkFigures.AutoSlabMeasure(thing, out ratio, out model, out now, out own, out type))
                {
                    continue;
                }
                float matchNow = now > 0f ? model / ratio / now : 0f, matchOwn = own > 0f ? model / ratio / own : 0f;
                Note(def.defName + " (" + type + "): model " + model.ToString("F2") + " cells fitted, ground ratio " + ratio.ToString("F2")
                    + ", art now " + now.ToString("F2") + ", game's art " + own.ToString("F2") + "; slab scale to match: "
                    + matchNow.ToString("F2") + " (art now), " + matchOwn.ToString("F2") + " (game's art)");
                if (matchNow > 0f)
                {
                    allNow.Add(matchNow);
                    if (!nowByType.ContainsKey(type)) nowByType[type] = new List<float>();
                    nowByType[type].Add(matchNow);
                    if (Mathf.Abs(now - own) > 0.01f)
                    {
                        allNowOther.Add(matchNow);
                    }
                }
                if (matchOwn > 0f)
                {
                    allOwn.Add(matchOwn);
                    if (!ownByType.ContainsKey(type)) ownByType[type] = new List<float>();
                    ownByType[type].Add(matchOwn);
                }
            }
            Note("All: slab scale to match, art now " + Spread(allNow) + "; game's art " + Spread(allOwn)
                + "; only those whose art another mod changed " + Spread(allNowOther));
            foreach (KeyValuePair<string, List<float>> t in nowByType)
            {
                Note("  " + t.Key + ": art now " + Spread(t.Value) + "; game's art " + Spread(ownByType.ContainsKey(t.Key) ? ownByType[t.Key] : new List<float>()));
            }
            Check("weapons with models measured", allNow.Count > 0, allNow.Count.ToString());
        }

        // A list's median and quartiles, as "median 0.73 (0.70 .. 0.76, n 20)".
        private static string Spread(List<float> v)
        {
            if (v.Count == 0)
            {
                return "none";
            }
            List<float> s = new List<float>(v);
            s.Sort();
            Func<float, float> at = q => s[Mathf.Clamp(Mathf.RoundToInt(q * (s.Count - 1)), 0, s.Count - 1)];
            return "median " + at(0.5f).ToString("F2") + " (" + at(0.25f).ToString("F2") + " .. " + at(0.75f).ToString("F2")
                + ", n " + s.Count + ")";
        }

        private static IEnumerator WeaponKindsTest()
        {
            yield return WaitReal(1f);
            List<string> lines = new List<string>();
            List<string> wrong = new List<string>();
            float longestPistol = 0f, shortestLong = float.MaxValue;
            foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
            {
                if (!def.IsRangedWeapon || def.equipmentType != EquipmentType.Primary || WalkFigures.AutoThrown(def) || def.graphicData == null
                    || def.destroyOnDrop)   // (turret and mechanoid guns: no pawn holds them)
                {
                    continue;
                }
                string mod = def.modContentPack != null ? def.modContentPack.PackageId : "?";
                float length;
                string kind, named;
                WalkFigures.AutoKind(def, out length, out kind, out named);
                string classes = def.weaponClasses != null ? string.Join(",", def.weaponClasses.ConvertAll(c => c.defName)) : "";
                lines.Add(length.ToString("F2") + " " + kind + (named != null ? " (" + named + ")" : "") + " " + def.defName + " [" + mod + "] "
                    + def.GetStatValueAbstract(StatDefOf.Mass).ToString("F1") + " kg, " + classes
                    + ", tags " + (def.weaponTags != null ? string.Join(",", def.weaponTags) : ""));
                if (def.modContentPack != null && def.modContentPack.IsOfficialMod && named != "bow")
                {
                    string want = named ?? "rifle";
                    if (kind != want)
                    {
                        wrong.Add(def.defName + " " + kind + " (" + length.ToString("F2") + ")");
                    }
                    if (want == "pistol")
                    {
                        longestPistol = Mathf.Max(longestPistol, length);
                    }
                    else
                    {
                        shortestLong = Mathf.Min(shortestLong, length);
                    }
                }
            }
            lines.Sort(StringComparer.Ordinal);
            foreach (string line in lines)
            {
                Note(line);
            }
            Check("the game's guns sorted as their names say", wrong.Count == 0,
                (wrong.Count > 0 ? "wrong: " + string.Join(", ", wrong) + "; " : "") + "longest sidearm " + longestPistol.ToString("F2")
                + ", shortest long gun " + shortestLong.ToString("F2") + ", PistolLongest " + WalkFigures.AutoPistolLongest.ToString("F2"));
            ThingDef stunner = DefDatabase<ThingDef>.GetNamedSilentFail("DV_Gun_SonicStunner");
            if (stunner != null)
            {
                float length;
                string kind, named;
                WalkFigures.AutoKind(stunner, out length, out kind, out named);
                Check("Spacer Arsenal's sonic stunner held as a pistol", kind == "pistol", kind + ", art " + length.ToString("F2"));
            }
        }

        // Every apparel loaded, with the garment drawn for it: its own, else its stand-ins (StandIns.cs), else none. No pawn;
        // notes only, and checks that belts and shields get none and that the game's own body and head wear is all drawn.
        private static IEnumerator StandInsTest()
        {
            yield return WaitReal(1f);
            List<string> lines = new List<string>();
            List<string> beltsDrawn = new List<string>();
            List<string> undrawn = new List<string>();
            foreach (ThingDef def in DefDatabase<ThingDef>.AllDefsListForReading)
            {
                if (def.apparel == null || def.apparel.layers == null || def.apparel.bodyPartGroups == null)
                {
                    continue;
                }
                string mod = def.modContentPack != null ? def.modContentPack.PackageId : "?";
                string drawn = WalkFigures.AutoStandIns(def);
                lines.Add(def.defName + " [" + mod + "] " + string.Join(",", def.apparel.layers.ConvertAll(l => l.defName)) + " / "
                    + string.Join(",", def.apparel.bodyPartGroups.ConvertAll(g => g.defName)) + " -> " + drawn);
                bool belt = def.apparel.layers.Exists(l => l.defName == "Belt" || l.defName.Contains("Shield")) || def.HasComp(typeof(CompShield));
                if (belt && drawn.StartsWith("stand-in") && !WalkFigures.AutoNamedOutright(def))
                {
                    beltsDrawn.Add(def.defName + " " + drawn);
                }
                if (!belt && drawn == "none" && def.modContentPack != null && def.modContentPack.IsOfficialMod
                    && def.apparel.bodyPartGroups.Exists(g => g.defName == "Torso" || g.defName == "Legs" || g.defName == "UpperHead" || g.defName == "FullHead"))
                {
                    undrawn.Add(def.defName);
                }
            }
            lines.Sort(StringComparer.Ordinal);
            foreach (string line in lines)
            {
                Note(line);
            }
            Check("no belt or shield drawn as clothes", beltsDrawn.Count == 0, string.Join(", ", beltsDrawn));
            Check("the game's own body and head wear all drawn", undrawn.Count == 0, string.Join(", ", undrawn));
        }

        // Combat Extended's arrows (or whatever ammo the weapon takes) put in the inventory, found by reflection so CE is
        // not referenced; null without it.
        private static string GiveAmmo(Pawn pawn)
        {
            ThingWithComps weapon = pawn.equipment.Primary;
            if (weapon == null)
            {
                return null;
            }
            foreach (ThingComp comp in weapon.AllComps)
            {
                if (comp.GetType().Name != "CompAmmoUser")
                {
                    continue;
                }
                object props = comp.props;
                object set = props.GetType().GetField("ammoSet")?.GetValue(props);
                IList types = set?.GetType().GetField("ammoTypes")?.GetValue(set) as IList;
                if (types == null || types.Count == 0)
                {
                    return "none in its set";
                }
                ThingDef ammo = types[0].GetType().GetField("ammo")?.GetValue(types[0]) as ThingDef;
                if (ammo == null)
                {
                    return "unreadable";
                }
                Thing stack = ThingMaker.MakeThing(ammo);
                stack.stackCount = 60;
                pawn.inventory.innerContainer.TryAdd(stack);
                return ammo.defName;
            }
            return null;
        }

        // Taking cover (WalkFigures.CoverOf, SkinnedFigure.LetDown): three drafted colonists (autopistol, assault rifle, LMG)
        // behind a row of sandbags facing two unarmed raiders held eight cells north (in the autopistol's range), then with the sandbags taken away (the
        // full crouch), each first waiting (fire at will off: the drafted stance) and then shooting (the aim's turned stance),
        // the camera going once round each. kneel: the one-knee kneel (SkinnedFigure.KneelShare 1) or the old crouch over
        // the stance's own feet (0), to set side by side.
        private static IEnumerator CoverTest(bool kneel)
        {
            float shareWas = SkinnedFigure.KneelShare;
            SkinnedFigure.KneelShare = kneel ? 1f : 0f;
            ClearPatch();
            List<Thing> bags = new List<Thing>();
            for (int x = -4; x <= 4; x++)
            {
                Thing t = ShowBags(new IntVec3(x, 0, 0), Faction.OfPlayer);
                if (t != null)
                {
                    bags.Add(t);
                }
            }
            string[] guns = { "Gun_Autopistol", "Gun_AssaultRifle", "Gun_LMG" };
            Pawn[] ours = new Pawn[guns.Length];
            for (int i = 0; i < guns.Length; i++)
            {
                ours[i] = NewPawn(middle + new IntVec3(-2 + 2 * i, 0, -1), guns[i]);
                GiveAmmo(ours[i]);
            }
            Pawn[] theirs = { NewRaider("Mercenary_Gunner", middle + new IntVec3(-2, 0, 8), false), NewRaider("Mercenary_Gunner", middle + new IntVec3(2, 0, 8), false) };
            foreach (Pawn r in theirs)
            {
                r.equipment.DestroyAllEquipment();
            }
            HoldOthersAway(ours);
            foreach (Pawn p in ours)
            {
                p.drafter.Drafted = true;
                p.drafter.FireAtWill = false;
                p.Rotation = Rot4.East;   // side-on to the sandbags, as after walking along them: crouched, it turns to the enemy
            }
            float pitchWas = lookPitch, distanceWas = lookDistance, heightWas = lookHeight;
            lookAt = middle.ToVector3Shifted() + new Vector3(0f, 0f, -1f);
            lookPitch = 10f;
            lookDistance = 4.6f;
            lookHeight = 0.35f;
            lookYaw = 200f;
            Action keep = () =>
            {
                foreach (Pawn r in theirs)
                {
                    ShowHeal(r);
                    if (r.Spawned && !r.Dead && r.CurJobDef != JobDefOf.Wait)
                    {
                        Hold(r);
                    }
                }
                foreach (Pawn p in ours)
                {
                    ShowHeal(p);
                }
            };
            string[] phases = { "behind sandbags, waiting", "behind sandbags, shooting", "in the open, waiting", "in the open, shooting" };
            for (int phase = 0; phase < phases.Length; phase++)
            {
                if (phase == 2)
                {
                    foreach (Thing t in bags)
                    {
                        if (t.Spawned)
                        {
                            t.Destroy();
                        }
                    }
                }
                bool shooting = phase % 2 == 1;
                foreach (Pawn p in ours)
                {
                    p.drafter.FireAtWill = shooting;
                    if (!shooting && p.CurJobDef == JobDefOf.AttackStatic)
                    {
                        p.jobs.EndCurrentJob(JobCondition.InterruptForced);
                    }
                }
                Log.Message(Tag + "at cover " + (kneel ? "kneel" : "old") + ": " + phases[phase]);
                for (int i = 0; i < 60; i++)
                {
                    keep();
                    if (shooting)
                    {
                        foreach (Pawn p in ours)
                        {
                            KeepAttacking(p, theirs, false);
                        }
                    }
                    yield return Ticks(2, "cover", null);
                }
                // Once round, 8 game seconds.
                for (int i = 0; i < 240; i++)
                {
                    keep();
                    if (shooting)
                    {
                        foreach (Pawn p in ours)
                        {
                            KeepAttacking(p, theirs, false);
                        }
                    }
                    lookYaw += 1.5f;
                    yield return Ticks(2, "cover", null);
                    if (i == 120)
                    {
                        Note("cover " + (kneel ? "kneel" : "old") + ", " + phases[phase] + ": " + string.Join(", ", ours.Select(p => p.LabelShort + " "
                            + (p.CurJobDef?.defName ?? "none") + " cover " + Field<float>(p, "cover").ToString("F2"))) + "; last kneel " + SkinnedFigure.lastKneel.ToString("F2"));
                    }
                }
                Check("cover " + (kneel ? "kneel" : "old") + ": crouched, " + phases[phase], ours.Any(p => Field<float>(p, "cover") > 0.2f),
                    string.Join(", ", ours.Select(p => Field<float>(p, "cover").ToString("F2"))));
                // Turned east to begin with, each faces the raiders north (within 40 degrees: they stand 2 cells either side).
                Check("cover " + (kneel ? "kneel" : "old") + ": facing the enemy, " + phases[phase],
                    ours.All(p => Mathf.Abs(Mathf.DeltaAngle(Field<float>(p, "stepYaw"), 0f)) < 40f),
                    string.Join(", ", ours.Select(p => Field<float>(p, "stepYaw").ToString("F0"))));
            }
            lookPitch = pitchWas;
            lookDistance = distanceWas;
            lookHeight = heightWas;
            SkinnedFigure.KneelShare = shareWas;
        }

        // Hunkering under fire (Combat Extended's HunkerDown) and stop, drop and roll (ExtinguishSelf).
        private static IEnumerator HunkerTest()
        {
            Pawn pawn = NewPawn(middle, "Gun_AssaultRifle");
            Look(pawn, 0f);
            yield return WaitReal(3f);
            JobDef hunker = DefDatabase<JobDef>.GetNamedSilentFail("HunkerDown");
            if (hunker == null)
            {
                Check("hunker: Combat Extended loaded", false, "no HunkerDown job");
            }
            else
            {
                Suppress(pawn, middle + new IntVec3(0, 0, 10));
                yield return Ticks(5, "hunker", pawn);
                if (pawn.CurJobDef != hunker)
                {
                    pawn.jobs.StartJob(JobMaker.MakeJob(hunker, pawn), JobCondition.InterruptForced);
                    Note("CE did not hunker the pawn by itself; the job was started by hand.");
                }
                float most = 0f;
                string loop = null;
                for (int i = 0; i < 12; i++)
                {
                    Suppress(pawn, middle + new IntVec3(0, 0, 10));
                    yield return Ticks(10, "hunker", pawn);
                    most = Mathf.Max(most, Field<float>(pawn, "duck"));
                    loop = Field<string>(pawn, "duckLoop") ?? loop;
                    if (i % 3 == 2)
                    {
                        yield return Shot("hunker_t" + (i + 1) * 10);
                    }
                }
                Check("hunker: down", most >= 0.99f, "duck reached " + most.ToString("F2"));
                Check("hunker: duck loop", loop != null && loop.StartsWith("duck_"), "loop " + (loop ?? "none"));
            }
            ClearPatch();
            Pawn burning = NewPawn(middle, null);
            Look(burning, 0f);
            yield return WaitReal(3f);
            burning.TryAttachFire(0.4f, null);
            Fire fire = burning.GetAttachment(ThingDefOf.Fire) as Fire;
            if (fire == null)
            {
                Check("roll: fire on the pawn", false, "no fire");
                yield break;
            }
            burning.jobs.StartJob(JobMaker.MakeJob(JobDefOf.ExtinguishSelf, fire), JobCondition.InterruptForced);
            float down = 0f;
            string rollLoop = null;
            for (int i = 0; i < 18; i++)
            {
                yield return Ticks(10, "roll", burning);
                down = Mathf.Max(down, Field<float>(burning, "duck"));
                rollLoop = Field<string>(burning, "duckLoop") ?? rollLoop;
                if (i % 3 == 2)
                {
                    yield return Shot("roll_t" + (i + 1) * 10);
                }
            }
            Check("roll: down", down >= 0.99f, "duck reached " + down.ToString("F2"));
            Check("roll: rolling", rollLoop == "roll", "loop " + (rollLoop ?? "none"));
            Note("Look: hunkered flat on the front, face down, facing the suppressing fire (north); the roll over each side.");
        }

        // Romance on the Rim's dates (Workshop 2654432921, telardo.RomanceOnTheRim), each started through its own lord
        // job by reflection, so the mod is not referenced, and with none of the conditions its workers wait for (the
        // weather, the romance need, idle partners): a kiss, skygazing, a musical performance, pillow talk, a snowball
        // fight and shared reading. A survey of how each is drawn now; it checks only that the date got going.
        private static IEnumerator RomanceTest(string[] only)
        {
            if (GenTypes.GetTypeInAnyAssembly("RomanceOnTheRim.LordJob_Kiss") == null)
            {
                Check("romance: the mod loaded", false, "no RomanceOnTheRim.LordJob_Kiss");
                yield break;
            }
            bool blankets = SettingsMod.Settings.bedBlankets;
            SettingsMod.Settings.bedBlankets = true;   // (pillow talk lies close under the blanket as lovin does)
            foreach (string date in only ?? new[] { "kiss", "skygaze", "music", "pillow", "pillowbare", "snowball", "shareread" })
            {
                ClearPatch();
                // (pillowbare: pillow talk with no blanket, so on the sides facing each other, plainly: lovin_L, lovin_R)
                SettingsMod.Settings.bedBlankets = date != "pillowbare";
                IEnumerator run = RomanceDate(date);
                while (true)
                {
                    bool more;
                    try
                    {
                        more = run.MoveNext();
                    }
                    catch (Exception e)
                    {
                        Log.Error(Tag + "romance " + date + " failed: " + e);
                        Check(date + ": ran", false, e.GetType().Name + ": " + e.Message);
                        break;
                    }
                    if (!more)
                    {
                        break;
                    }
                    yield return run.Current;
                }
                foreach (Lord lord in new List<Lord>(map.lordManager.lords))
                {
                    if (lord.LordJob != null && lord.LordJob.GetType().Namespace == "RomanceOnTheRim")
                    {
                        map.lordManager.RemoveLord(lord);
                    }
                }
                CleanUp();
            }
            SettingsMod.Settings.bedBlankets = blankets;
            Note("Look: what each figure does in each date; the romance mod moves only the sprite's head and body (AnimationDefs), which the chibi doesn't take.");
        }

        private static IEnumerator RomanceDate(string date)
        {
            Pawn a = NewPawn(middle + new IntVec3(-1, 0, 0), null);
            Pawn b = NewPawn(middle + new IntVec3(1, 0, 0), null);
            foreach (Pawn p in new[] { a, b })
            {
                if (p.needs.joy != null)
                {
                    p.needs.joy.CurLevel = 0.2f;
                }
                if (p.needs.rest != null)
                {
                    p.needs.rest.CurLevel = 0.9f;
                }
            }
            // (spouses for pillow talk, as an ideoligion may not let lovers share a bed, and the game refuses the bed)
            PawnRelationDef couple = date == "pillow" || date == "pillowbare" ? PawnRelationDefOf.Spouse : PawnRelationDefOf.Lover;
            if (!a.relations.DirectRelationExists(couple, b))
            {
                a.relations.AddDirectRelation(couple, b);
            }
            Hold(a);
            Hold(b);
            object lordJob = null;
            Pawn watch = a;
            float yaw = 0f;
            Thing book = null;
            switch (date)
            {
                case "kiss":
                    b.Position = middle + new IntVec3(2, 0, 0);
                    b.Notify_Teleported();
                    // As though both had last worked stood at a bench: Ease.workKind is kept after the work ends, and a
                    // stale one once took the drawing's place chain ahead of the kiss, which then left them a cell apart.
                    WalkFigures.AutoSetField(a, "workKind", "bench");
                    WalkFigures.AutoSetField(b, "workKind", "bench");
                    // One drawn well shorter, so each must tip its head to look at the other's face (KissNodOf).
                    WalkFigures.AutoSizes[b.thingIDNumber] = 0.7f;
                    lordJob = MakeLordJob("LordJob_Kiss", a, b, Enum.ToObject(GenTypes.GetTypeInAnyAssembly("RomanceOnTheRim.KissUtility").GetNestedType("KissType"), 1), 3f);
                    break;
                case "skygaze":
                    lordJob = MakeLordJob("LordJob_SkygazeTogether", a, b, middle, middle + new IntVec3(1, 0, 0));
                    yaw = 330f;
                    break;
                case "music":
                {
                    Thing piano = ThingMaker.MakeThing(ThingDef.Named("Piano"), GenStuff.DefaultStuffFor(ThingDef.Named("Piano")));
                    piano.SetFaction(Faction.OfPlayer);
                    piano = Spawn(piano, middle + new IntVec3(0, 0, 2), Rot4.South);
                    lordJob = MakeLordJob("LordJob_MusicalPerformance", a, b, piano);
                    yaw = 200f;   // (from the far side of the piano, so the listener's face shows)
                    break;
                }
                case "pillow":
                case "pillowbare":
                {
                    ThingDef bedDef = ThingDef.Named("DoubleBed");
                    Thing bed = ThingMaker.MakeThing(bedDef, ThingDefOf.WoodLog);
                    bed.SetFaction(Faction.OfPlayer);
                    bed = Spawn(bed, middle + new IntVec3(0, 0, 1), Rot4.South);
                    CompAssignableToPawn assign = bed.TryGetComp<CompAssignableToPawn>();
                    assign.TryAssignPawn(a);
                    assign.TryAssignPawn(b);
                    lordJob = MakeLordJob("LordJob_PillowTalk", a, b, bed);
                    yaw = 330f;
                    break;
                }
                case "snowball":
                    a.Position = middle + new IntVec3(-2, 0, 0);
                    a.Notify_Teleported();
                    b.Position = middle + new IntVec3(2, 0, 0);
                    b.Notify_Teleported();
                    lordJob = MakeLordJob("LordJob_SnowballFight", a, b, middle + new IntVec3(-2, 0, 0), middle + new IntVec3(2, 0, 0));
                    yaw = 0f;
                    break;
                case "shareread":
                {
                    // b reads seated at a table; a comes to stare at it, then sits on the chair beside it.
                    ThingDef chairDef = ThingDef.Named("DiningChair");
                    Thing table = ThingMaker.MakeThing(ThingDef.Named("Table2x2c"), ThingDefOf.WoodLog);
                    table.SetFaction(Faction.OfPlayer);
                    Spawn(table, middle + new IntVec3(0, 0, 1), Rot4.North);
                    foreach (int x in new[] { 0, 1 })
                    {
                        Thing chair = ThingMaker.MakeThing(chairDef, ThingDefOf.WoodLog);
                        chair.SetFaction(Faction.OfPlayer);
                        Spawn(chair, middle + new IntVec3(x, 0, 0), Rot4.North);
                    }
                    if (furnished)
                    {
                        BuildReadingRoom();
                    }
                    if (furnished)
                    {
                        // (bare heads, as the faces are the point: quicktest colonists often wear the same hat)
                        foreach (Pawn p in new[] { a, b })
                        {
                            foreach (Apparel worn in new List<Apparel>(p.apparel.WornApparel))
                            {
                                if (worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.UpperHead)
                                    || worn.def.apparel.bodyPartGroups.Contains(BodyPartGroupDefOf.FullHead))
                                {
                                    p.apparel.Remove(worn);
                                    worn.Destroy();
                                }
                            }
                        }
                    }
                    if (furnished)
                    {
                        // (the map's own colonists kept out of the picture: one came in to plant the pot)
                        foreach (Pawn other in new List<Pawn>(map.mapPawns.FreeColonistsSpawned))
                        {
                            if (other != a && other != b && other.Position.InHorDistOf(middle, Clear + 8))
                            {
                                other.Position = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(0, 0, Clear + 14), map, 4);
                                other.Notify_Teleported();
                            }
                            if (other != a && other != b)
                            {
                                Hold(other);
                            }
                        }
                    }
                    b.Position = middle;
                    b.Notify_Teleported();
                    a.Position = middle + new IntVec3(-3, 0, -1);
                    a.Notify_Teleported();
                    book = Spawn(BookUtility.MakeBook(ThingDefOf.Novel, ArtGenerationContext.Colony), middle + new IntVec3(-1, 0, -1));
                    Job read = JobMaker.MakeJob(JobDefOf.Reading, book, middle);
                    read.playerForced = true;
                    b.jobs.StartJob(read, JobCondition.InterruptForced);
                    for (int i = 0; i < 40 && !(b.jobs.curDriver is JobDriver_Reading r && r.IsReading); i++)
                    {
                        yield return Ticks(10, "romance_shareread_setup", b);
                    }
                    read.playerForced = false;   // (the romance mod calls off a date with a pawn on a forced job)
                    lordJob = MakeLordJob("LordJob_SharedReading", a, b, middle + new IntVec3(1, 0, 0), middle);
                    if (lordJob == null)
                    {
                        Note("shareread: no LordJob_SharedReading(initiator, recipient, cell, cell); tried the worker");
                    }
                    yaw = 180f;   // (from across the table, so the book and the faces show)
                    break;
                }
            }
            if (lordJob == null)
            {
                Check(date + ": lord job made", false, "constructor not found");
                yield break;
            }
            // (a kiss's and a shared reading's lord has the initiator alone, as the mod's workers make them: the kiss is
            // called off for a recipient in a lord, the reading once the reader leaves its Reading job)
            LordMaker.MakeNewLord(Faction.OfPlayer, (LordJob)lordJob, map, date == "kiss" || date == "shareread" ? new[] { a } : new[] { a, b });
            Note(date + ": outdoors " + map.mapTemperature.OutdoorTemp.ToString("F0") + " C, enjoyable outside " + JoyUtility.EnjoyableOutsideNow(map)
                + ", comfortable " + GenTemperature.ComfortableTemperatureRange(a) + " / " + GenTemperature.ComfortableTemperatureRange(b)
                + ", weather " + map.weatherManager.curWeather.defName);
            foreach (Pawn p in date == "kiss" ? new[] { a } : new[] { a, b })
            {
                if (p.CurJobDef == JobDefOf.Wait)
                {
                    p.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
            Look(watch, yaw);
            yield return WaitReal(2f);
            var seenA = new HashSet<string>();
            var seenB = new HashSet<string>();
            bool interacted = false;
            float kissGap = float.MaxValue;
            float nodA = 0f, nodB = 0f;   // degrees each kisser's head is tipped down, B drawn shorter (AutoSizes)
            float kissed = 0f, kissedB = 0f, pillowA = 0f, pillowB = 0f, looked = 0f;
            var liesA = new HashSet<string>();
            var liesB = new HashSet<string>();
            int throwsA = 0, throwsB = 0;
            float listened = 0f, listenLook = 0f, shown = 0f;
            string shownSide = null;
            string played = null;
            int seated = 0;
            int steps = date == "kiss" ? 40 : date == "shareread" ? (furnished ? 300 : 110) : 60;   // (shared reading: the watcher stares 500 ticks before it sits)
            for (int i = 0; i < steps; i++)
            {
                yield return Ticks(15, "romance_" + date, a);
                Probe("romance_" + date, b);
                seenA.Add((a.CurJobDef != null ? a.CurJobDef.defName : "none") + "/" + a.GetPosture());
                seenB.Add((b.CurJobDef != null ? b.CurJobDef.defName : "none") + "/" + b.GetPosture());
                interacted |= Traverse.Create(lordJob).Field("Interacted").GetValue<bool>();
                if (Field<string>(a, "eatClip") == "kiss")
                {
                    kissed = Mathf.Max(kissed, Field<float>(a, "eat"));
                }
                if (Field<string>(b, "eatClip") == "kiss")
                {
                    kissedB = Mathf.Max(kissedB, Field<float>(b, "eat"));
                }
                if (date == "kiss" && Field<float>(a, "eat") > 0.95f && Field<float>(b, "eat") > 0.95f)
                {
                    Vector3 apart = Field<Vector3>(a, "drawnAt") - Field<Vector3>(b, "drawnAt");
                    kissGap = Mathf.Min(kissGap, new Vector2(apart.x, apart.z).magnitude);
                    nodA = Field<float>(a, "nod");
                    nodB = Field<float>(b, "nod");
                }
                pillowA = Mathf.Max(pillowA, Field<float>(a, "lovinShift"));
                pillowB = Mathf.Max(pillowB, Field<float>(b, "lovinShift"));
                if (a.CurJobDef != null && a.CurJobDef.defName == "RomanceOnTheRim_PillowTalk" && a.InBed() && Field<string>(a, "lieNow") != null)
                {
                    liesA.Add(Field<string>(a, "lieNow"));   // (none until it is first drawn lying)
                }
                if (b.CurJobDef != null && b.CurJobDef.defName == "RomanceOnTheRim_PillowTalk" && b.InBed() && Field<string>(b, "lieNow") != null)
                {
                    liesB.Add(Field<string>(b, "lieNow"));   // (none until it is first drawn lying)
                }
                looked = Mathf.Max(looked, Mathf.Abs(Field<float>(a, "look")));
                listened = Mathf.Max(listened, Field<float>(b, "listen"));
                listenLook = Mathf.Max(listenLook, Mathf.Abs(Field<float>(b, "look")));
                shown = Mathf.Max(shown, Field<float>(b, "readShow"));
                shownSide = Field<string>(b, "readShowSide") ?? shownSide;
                throwsA += Field<string>(a, "tossClip") == "snowball" && Field<float>(a, "tossAt") >= 0f ? 1 : 0;
                throwsB += Field<string>(b, "tossClip") == "snowball" && Field<float>(b, "tossAt") >= 0f ? 1 : 0;
                if (Field<float>(a, "work") > 0.5f)
                {
                    played = Field<string>(a, "workKind") ?? played;
                }
                lookAt = Vector3.Lerp(a.DrawPos, b.DrawPos, 0.5f);
                if (furnished)
                {
                    // For stills: every other step once the watcher sits beside the reader, from four ways round in turn.
                    if (a.Position == middle + new IntVec3(1, 0, 0) && i % 2 == 0)
                    {
                        lookYaw = StillYaws[seated++ % StillYaws.Length];
                        yield return Shot(date + "_t" + (i + 1) * 15 + "_y" + lookYaw.ToString("F0"));
                        if (seated >= 20)
                        {
                            break;
                        }
                    }
                }
                else if (i % 20 == 19)
                {
                    yield return Shot(date + "_t" + (i + 1) * 15);
                }
            }
            Check(date + ": the date got going", interacted, "A " + string.Join(", ", seenA) + "; B " + string.Join(", ", seenB));
            switch (date)
            {
                case "kiss":
                    Check("kiss: both kiss", kissed > 0.9f && kissedB > 0.9f, "kiss weight " + kissed.ToString("F2") + " / " + kissedB.ToString("F2"));
                    // Drawn KissGap (0.42 for grown pawns) apart, not the cell the mod stands them apart.
                    Check("kiss: the taller looks down, the shorter up", nodA > 3f && nodB < -3f, "nod " + nodA.ToString("F1") + " / " + nodB.ToString("F1") + " degrees (B drawn 0.7 of its size; " + WalkFigures.AutoSizeReport(a) + "; " + WalkFigures.AutoSizeReport(b) + ")");
                    WalkFigures.AutoSizes.Remove(b.thingIDNumber);
                    Check("kiss: drawn together", kissGap < 0.6f, "nearest drawn apart " + (kissGap < float.MaxValue ? kissGap.ToString("F2") + " cells" : "never both kissing"));
                    break;
                case "music":
                    Check("music: the player at the keys", played == "piano", "work kind " + (played ?? "none"));
                    Check("music: the listener steps in", listened > 0.9f, "step weight " + listened.ToString("F2") + ", head turned up to " + listenLook.ToString("F0") + " degrees");
                    break;
                case "pillow":
                    Check("pillow: close under the blanket", pillowA > 0.1f && pillowB > 0.1f, "shift " + pillowA.ToString("F2") + " / " + pillowB.ToString("F2"));
                    break;
                case "pillowbare":
                {
                    // Plainly face to face, never the caress (~2) or spooning, which are lovin's alone.
                    string all = string.Join(", ", liesA) + " / " + string.Join(", ", liesB);
                    Check("pillowbare: on the sides, drawn together", pillowA > 0.2f && pillowB > 0.2f, "shift " + pillowA.ToString("F2") + " / " + pillowB.ToString("F2"));
                    Check("pillowbare: plainly face to face", liesA.Count > 0 && liesB.Count > 0
                        && liesA.All(c => c == "lovin_L" || c == "lovin_R") && liesB.All(c => c == "lovin_L" || c == "lovin_R")
                        && liesA.First() != liesB.First(), "lying " + all);
                    break;
                }
                case "snowball":
                    Check("snowball: throwing", throwsA > 0 && throwsB > 0, "frames mid-throw (of every 15 ticks) " + throwsA + " / " + throwsB);
                    break;
                case "shareread":
                    Check("shareread: looks at the book", looked > 10f, "head turned up to " + looked.ToString("F0") + " degrees");
                    Check("shareread: the reader holds the book out", shown > 0.9f, "show weight " + shown.ToString("F2") + " to the " + (shownSide ?? "none"));
                    break;
            }
            foreach (Pawn p in new[] { a, b })
            {
                if (p.jobs != null && p.Spawned)
                {
                    p.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
        }

        // Romance on the Rim's shared reading in a furnished room rather than on the bare ground, for Workshop stills:
        // the same table and chairs as romance_shareread, with a wood floor, walls on three sides (the camera's, north,
        // left open) and a bookcase, lamp, plant and armchair, and the camera a little closer.
        private static bool furnished;
        private static readonly float[] StillYaws = { 160f, 205f, 135f, 180f };   // (the second picture of each 90 more)

        private static IEnumerator ReadRoomTest()
        {
            furnished = true;
            float distance = lookDistance, height = lookHeight, pitch = lookPitch;
            lookDistance = 3.2f;
            lookHeight = 0.6f;
            lookPitch = 24f;
            // Interaction Bubbles' speech bubbles are drawn into the scene image: off meanwhile (its play settings toggle).
            FieldInfo bubbles = AccessTools.Field(AccessTools.TypeByName("Bubbles.Settings"), "Activated");
            object bubblesWere = bubbles?.GetValue(null);
            bubbles?.SetValue(null, false);
            IEnumerator run = RomanceTest(new[] { "shareread" });
            while (run.MoveNext())
            {
                yield return run.Current;
            }
            lookDistance = distance;
            lookHeight = height;
            lookPitch = pitch;
            furnished = false;
            if (bubbles != null)
            {
                bubbles.SetValue(null, bubblesWere);
            }
            Note("Look: Workshop stills of the shared reading indoors; pick the best of the pictures from t480 on.");
        }

        // The room round the reading table (the table at +(0..1, 1..2), the chairs at +(0, 0) and +(1, 0)): inside x -3..4,
        // z -2..4 from the middle, walls round it but on the north. The floor is put back by CleanUp.
        private static void BuildReadingRoom()
        {
            TerrainDef floor = DefDatabase<TerrainDef>.GetNamedSilentFail("WoodPlankFloor");
            for (int x = -3; x <= 4; x++)
            {
                for (int z = -2; z <= 5; z++)
                {
                    IntVec3 c = middle + new IntVec3(x, 0, z);
                    if (c.InBounds(map))
                    {
                        map.zoneManager.ZoneAt(c)?.RemoveCell(c);   // (a zone's tiles are drawn in the pictures)
                    }
                    if (floor != null && c.InBounds(map))
                    {
                        floors.Add(new KeyValuePair<IntVec3, TerrainDef>(c, c.GetTerrain(map)));
                        map.terrainGrid.SetTerrain(c, floor);
                    }
                }
            }
            for (int x = -4; x <= 5; x++)
            {
                Build("Wall", ThingDefOf.WoodLog, new IntVec3(x, 0, -3), Rot4.North);
            }
            for (int z = -2; z <= 5; z++)
            {
                Build("Wall", ThingDefOf.WoodLog, new IntVec3(-4, 0, z), Rot4.North);
                Build("Wall", ThingDefOf.WoodLog, new IntVec3(5, 0, z), Rot4.North);
            }
            Build("Bookcase", ThingDefOf.WoodLog, new IntVec3(-2, 0, -2), Rot4.North);
            Build("StandingLamp", null, new IntVec3(3, 0, -2), Rot4.North);
            Build("EndTable", ThingDefOf.WoodLog, new IntVec3(-3, 0, -2), Rot4.North);
            Build("Armchair", ThingDefOf.Cloth, new IntVec3(4, 0, 0), Rot4.West);
            Thing pot = Build("PlantPot", ThingDefOf.WoodLog, new IntVec3(-3, 0, 3), Rot4.North);
            ThingDef rose = DefDatabase<ThingDef>.GetNamedSilentFail("Plant_Rose");
            if (pot != null && rose != null)
            {
                Plant plant = (Plant)ThingMaker.MakeThing(rose);
                plant.Growth = 1f;
                Spawn(plant, pot.Position);
            }
        }

        private static readonly List<KeyValuePair<IntVec3, TerrainDef>> floors = new List<KeyValuePair<IntVec3, TerrainDef>>();

        private static Thing Build(string defName, ThingDef stuff, IntVec3 offset, Rot4 rot)
        {
            ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(defName);
            IntVec3 at = middle + offset;
            if (def == null || !at.InBounds(map) || at.GetEdifice(map) != null)
            {
                return null;
            }
            Thing made = ThingMaker.MakeThing(def, def.MadeFromStuff ? stuff ?? GenStuff.DefaultStuffFor(def) : null);
            made.SetFaction(Faction.OfPlayer);
            return Spawn(made, at, rot);
        }

        private static object MakeLordJob(string name, params object[] args)
        {
            Type type = GenTypes.GetTypeInAnyAssembly("RomanceOnTheRim." + name);
            if (type == null)
            {
                return null;
            }
            foreach (ConstructorInfo ctor in type.GetConstructors())
            {
                ParameterInfo[] ps = ctor.GetParameters();
                if (ps.Length != args.Length)
                {
                    continue;
                }
                bool fits = true;
                for (int i = 0; i < ps.Length && fits; i++)
                {
                    fits = args[i] == null || ps[i].ParameterType.IsInstanceOfType(args[i]);
                }
                if (fits)
                {
                    return ctor.Invoke(args);
                }
            }
            return null;
        }

        // Cuddling a pet ([DG]Lovly Animal Cuddling's AC_CuddleAnimal): picked up into carry_cuddle, the pet on the left
        // forearm, and stroked (carry_cuddle_stroke, Ease.play) while still, standing (the job ambles about with it between
        // strokes) and sat on a chair.
        private static IEnumerator CuddleTest()
        {
            JobDef cuddle = DefDatabase<JobDef>.GetNamedSilentFail("AC_CuddleAnimal");
            PawnKindDef catKind = DefDatabase<PawnKindDef>.GetNamedSilentFail("Cat");
            if (cuddle == null || catKind == null)
            {
                Check("cuddle: the mod loaded", false, cuddle == null ? "no AC_CuddleAnimal job" : "no Cat");
                yield break;
            }
            foreach (string where in new[] { "standing", "seated" })
            {
                ClearPatch();
                Pawn pawn = NewPawn(middle, null);
                if (pawn.needs.joy != null)
                {
                    pawn.needs.joy.CurLevel = 0f;
                }
                Pawn cat = PawnGenerator.GeneratePawn(new PawnGenerationRequest(catKind, Faction.OfPlayer, fixedBiologicalAge: 3f, fixedChronologicalAge: 3f));
                Spawn(cat, middle + new IntVec3(1, 0, 0));
                Job job = JobMaker.MakeJob(cuddle, cat);
                if (where == "seated")
                {
                    ThingDef chairDef = DefDatabase<ThingDef>.GetNamed("DiningChair");
                    Thing chair = ThingMaker.MakeThing(chairDef, ThingDefOf.WoodLog);
                    chair.SetFaction(Faction.OfPlayer);
                    chair = Spawn(chair, middle + new IntVec3(0, 0, -1), Rot4.South);
                    job.targetB = chair.Position;
                    job.targetC = chair;
                }
                job.playerForced = true;
                job.ignoreJoyTimeAssignment = true;
                pawn.jobs.StartJob(job, JobCondition.InterruptForced);
                Look(pawn, 0f);
                yield return WaitReal(3f);
                string clip = null;
                float stroked = 0f, carried = 0f;
                bool sat = false;
                // Standing, it ambles about between stops of 125 to 200 ticks, so it is watched longer.
                int steps = where == "standing" ? 48 : 24;
                for (int i = 0; i < steps; i++)
                {
                    // A tick at a time, so a short stop's stroke (eased in only while still) is seen at its peak.
                    for (int j = 0; j < 15 && pawn.CurJobDef == cuddle; j++)
                    {
                        yield return Ticks(1, "cuddle_" + where, pawn);
                        stroked = Mathf.Max(stroked, Field<float>(pawn, "play"));
                    }
                    if (pawn.CurJobDef != cuddle)
                    {
                        Note(where + ": the job ended at " + (i + 1) * 15 + " ticks (" + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none") + ")");
                        break;
                    }
                    string c = Field<string>(pawn, "carryClip");
                    float w = Field<float>(pawn, "carry");
                    if (w > 0.5f)
                    {
                        clip = c ?? clip;
                    }
                    carried = Mathf.Max(carried, w);
                    stroked = Mathf.Max(stroked, Field<float>(pawn, "play"));
                    sat |= pawn.GetPosture() == PawnPosture.Standing && pawn.Position == middle + new IntVec3(0, 0, -1);
                    if (i % (steps / 6) == steps / 6 - 1)
                    {
                        yield return Shot(where + "_t" + (i + 1) * 15);
                    }
                }
                Check(where + ": carry_cuddle", clip == "carry_cuddle" && carried > 0.9f, "clip " + (clip ?? "none") + ", carry " + carried.ToString("F2"));
                Check(where + ": stroked", stroked > 0.9f, "stroke weight reached " + stroked.ToString("F2"));
                if (where == "seated")
                {
                    Check("seated: on the chair", sat, "at " + pawn.Position);
                }
                if (pawn.jobs != null)
                {
                    pawn.jobs.EndCurrentJob(JobCondition.InterruptForced);   // the cat set down, so it can be cleaned up
                }
            }
            Note("Look: the cat sat along the left forearm, head to the carrier's left; the right palm on its back, stroking it neck to rump while still; seated on the chair too.");
        }

        // CE's CompSuppressable.AddSuppression, by reflection, enough to hunker.
        private static void Suppress(Pawn pawn, IntVec3 from)
        {
            foreach (ThingComp comp in pawn.AllComps)
            {
                if (comp.GetType().Name == "CompSuppressable")
                {
                    MethodInfo add = AccessTools.Method(comp.GetType(), "AddSuppression");
                    if (add != null)
                    {
                        add.Invoke(comp, new object[] { 500f, from });
                    }
                }
            }
        }

        // ---- the map ----

        // The nearest patch to the map's middle with every cell within Clear standable, unroofed, dry and built on by nothing.
        private static IntVec3 FindPatch()
        {
            IntVec3 centre = map.Center;
            foreach (IntVec3 c in GenRadial.RadialCellsAround(centre, 60f, true))
            {
                if (PatchFits(c))
                {
                    return c;
                }
            }
            return centre;
        }

        private static bool PatchFits(IntVec3 c)
        {
            foreach (IntVec3 cell in GenRadial.RadialCellsAround(c, Clear, true))
            {
                if (!cell.InBounds(map) || !cell.Standable(map) || cell.Roofed(map) || cell.GetTerrain(map).IsWater
                    || cell.GetTerrain(map).defName.Contains("Marsh") || cell.GetTerrain(map).defName.Contains("Mud")
                    || cell.GetEdifice(map) != null)
                {
                    return false;
                }
            }
            return true;
        }

        // Plants, items, filth and fires on the patch taken away; pawns not ours moved off it.
        private static void ClearPatch()
        {
            CleanUp();
            foreach (IntVec3 cell in GenRadial.RadialCellsAround(middle, Clear, true))
            {
                List<Thing> things = cell.GetThingList(map);
                for (int i = things.Count - 1; i >= 0; i--)
                {
                    Thing t = things[i];
                    if (t is Plant || t is Fire || t is Filth || t.def.category == ThingCategory.Item || t.def.category == ThingCategory.Mote)
                    {
                        t.Destroy();
                    }
                    else if (t is Pawn p && !p.Dead)
                    {
                        IntVec3 away = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(Clear + 4, 0, 0), map, 3);
                        p.Position = away;
                        p.Notify_Teleported();
                    }
                }
            }
        }

        private static void CleanUp()
        {
            foreach (Thing t in spawned)
            {
                if (!t.Destroyed)
                {
                    t.Destroy();
                }
            }
            spawned.Clear();
            foreach (KeyValuePair<IntVec3, TerrainDef> f in floors)
            {
                map.terrainGrid.SetTerrain(f.Key, f.Value);
            }
            floors.Clear();
            foreach (Thing fire in new List<Thing>(map.listerThings.ThingsOfDef(ThingDefOf.Fire)))
            {
                if (fire.Position.InHorDistOf(middle, Clear + 3))
                {
                    fire.Destroy();
                }
            }
        }

        private static Thing Spawn(Thing thing, IntVec3 at, Rot4? rot = null)
        {
            Thing made = GenSpawn.Spawn(thing, at, map, rot ?? Rot4.North);
            spawned.Add(made);
            return made;
        }

        private static Fire StartFire(IntVec3 at)
        {
            Fire fire = (Fire)ThingMaker.MakeThing(ThingDefOf.Fire);
            fire.fireSize = 1f;
            GenSpawn.Spawn(fire, at, map, Rot4.North);
            return fire;
        }

        // A new grown colonist who can fight fires, standing at a cell, with a weapon if named.
        private static Pawn NewPawn(IntVec3 at, string weapon)
        {
            Pawn pawn = null;
            for (int i = 0; i < 20; i++)
            {
                pawn = PawnGenerator.GeneratePawn(PawnKindDefOf.Colonist, Faction.OfPlayer);
                // With a run-wide body style (M3AT_BODYSTYLE) only a grown pawn, as a teenager keeps the chibi's body.
                bool grownWanted = !string.IsNullOrEmpty(LaunchEnv.Get("M3AT_BODYSTYLE")) && WalkFigures.Skin != null && i < 19;
                if (!pawn.WorkTagIsDisabled(WorkTags.Firefighting) && !pawn.WorkTagIsDisabled(WorkTags.Violent)
                    && (!grownWanted || WalkFigures.BodyStyleOf(pawn) != null))
                {
                    break;
                }
            }
            pawn.equipment.DestroyAllEquipment();
            Spawn(pawn, at);
            if (weapon != null)
            {
                ThingWithComps gun = (ThingWithComps)ThingMaker.MakeThing(ThingDef.Named(weapon));
                pawn.equipment.AddEquipment(gun);
            }
            pawn.Rotation = Rot4.South;
            if (!string.IsNullOrEmpty(LaunchEnv.Get("M3AT_BODYSTYLE")))
            {
                Note(pawn.LabelShort + ": " + pawn.ageTracker.AgeBiologicalYears + " years, body style " + (WalkFigures.BodyStyleOf(pawn) ?? "none (the chibi's)"));
            }
            return pawn;
        }

        // The map's other colonists sent well off the test patch and kept waiting there, so they don't walk through a
        // video; let go when the scenario ends (StopRecording).
        private static void HoldOthersAway(params Pawn[] keep)
        {
            foreach (Pawn p in new List<Pawn>(map.mapPawns.FreeColonistsSpawned))
            {
                if (Array.IndexOf(keep, p) >= 0 || spawned.Contains(p))
                {
                    continue;
                }
                IntVec3 away = CellFinder.RandomClosewalkCellNear(middle + new IntVec3(Clear + 12, 0, 12), map, 4);
                p.Position = away;
                p.Notify_Teleported();
                Hold(p);
                heldAway.Add(p);
            }
        }

        // Kept standing where it is, doing nothing, until another job is given.
        // Campfires, torches, fires and steam geysers within radius cells of the patch taken away, so their smoke doesn't drift across the
        // camera (the start colony's campfire, outside the cleared patch, hid meleetiming's swings: Maru 2026-12-07).
        private static void PutOutSmoke(float radius)
        {
            foreach (Thing t in map.listerThings.AllThings.ToList())
            {
                bool smokes = t is Fire || t.TryGetComp<CompFireOverlay>() != null || t.TryGetComp<CompGlower>() != null && t.def.defName.IndexOf("Torch", StringComparison.OrdinalIgnoreCase) >= 0
                    || t.def.defName.IndexOf("Campfire", StringComparison.OrdinalIgnoreCase) >= 0 || t.def == ThingDefOf.SteamGeyser;
                if (!t.Destroyed && smokes)
                {
                    float far = (t.Position - middle).LengthHorizontal;
                    Note("smoke source: " + t.def.defName + " " + far.ToString("0") + " cells off" + (far <= radius ? ", put out" : ""));
                    if (far <= radius)
                    {
                        if (t.def.destroyable)
                        {
                            t.Destroy();
                        }
                        else
                        {
                            t.DeSpawn();   // (a steam geyser can't be destroyed)
                        }
                    }
                }
            }
            ClearMotes();
        }

        // Natural rock and rock chunks within radius cells of the patch taken away (a boulder between the camera and
        // meleetiming's pawn hid a third of the picture, 2026-12-07).
        private static void ClearRock(float radius)
        {
            foreach (Thing t in GenRadial.RadialDistinctThingsAround(middle, map, radius, true).ToList())
            {
                if (!t.Destroyed && (t.def.building != null && t.def.building.isNaturalRock || t.def.thingCategories != null && t.def.thingCategories.Contains(ThingCategoryDefOf.StoneChunks)))
                {
                    t.Destroy();
                }
            }
        }

        // Motes taken off the map (the pawns' social interaction bubbles, which would cover a still).
        private static void ClearMotes()
        {
            // (Motes aren't in the map's thing lists; every spawned one is in its dynamic drawer's.)
            foreach (Thing t in map.dynamicDrawManager.DrawThings.Where(t => t.def.category == ThingCategory.Mote && t.Spawned).ToList())
            {
                t.Destroy();
            }
        }

        private static void Hold(Pawn pawn)
        {
            Job wait = JobMaker.MakeJob(JobDefOf.Wait);
            wait.expiryInterval = 100000;
            pawn.jobs.StartJob(wait, JobCondition.InterruptForced);
        }

        // ---- the camera and pictures ----

        private static void Look(Pawn pawn, float yaw)
        {
            lookAt = pawn.DrawPos;
            lookYaw = yaw;
        }

        private static IsoRim.ViewPose? Pose()
        {
            if (poseOff)
            {
                return null;   // (fpeye: IsoRim's first person has the view)
            }
            float pitch = lookPitch * Mathf.Deg2Rad;
            float yaw = lookYaw * Mathf.Deg2Rad;
            Vector3 forward = new Vector3(Mathf.Sin(yaw), 0f, Mathf.Cos(yaw));
            Vector3 target = new Vector3(lookAt.x, lookHeight, lookAt.z);
            Vector3 eye = target - forward * (lookDistance * Mathf.Cos(pitch)) + Vector3.up * (lookDistance * Mathf.Sin(pitch));
            return IsoRim.ViewPose.FromEye(eye, lookYaw, lookPitch, cutViewFov > 0f ? cutViewFov : LookFov);   // (the cut-outs' own, AutoTestCutouts.cs)
        }

        // A picture from the scenario's side (its yaw) and one from 90 degrees round, so a move seen end-on in one shows in
        // the other.
        private static IEnumerator Shot(string name)
        {
            if (video)
            {
                Log.Message(Tag + "at " + name);
                yield break;
            }
            string prefix = CurrentPrefix();
            float yaw = lookYaw;
            for (int view = 0; view < (oneView ? 1 : 2); view++)
            {
                lookYaw = yaw + view * 90f;
                yield return null;
                yield return null;
                string file = Path.Combine(outDir, prefix + name + (view == 0 ? "_a" : "_b") + ".png");
                imageDone = false;
                bool asked = IsoRim.Api.RequestSceneImage(tex =>
                {
                    if (tex != null)
                    {
                        File.WriteAllBytes(file, tex.EncodeToPNG());
                        UnityEngine.Object.Destroy(tex);
                    }
                    imageDone = true;
                }, new IsoRim.SceneImageOptions { IncludeOverlays = false });
                for (int i = 0; asked && i < 120 && !imageDone; i++)
                {
                    yield return null;
                }
                if (asked)
                {
                    report.AppendLine("- picture `" + Path.GetFileName(file) + "`");
                }
            }
            lookYaw = yaw;
        }

        private static string current = "";
        private static int shotCount;

        private static string CurrentPrefix()
        {
            // (a scenario named by a list, weapons_<a>+<b>+..., keeps only its first part, as a file name has 255 bytes)
            string scenario = current != null && current.Length > 40 ? current.Substring(0, 40).Split('+')[0] : current;
            return scenario + "_" + (shotCount++).ToString("D2") + "_";
        }

        // Game ticks moved on: one a frame while paused (stills), or at normal speed (video). Each tick probed.
        private static IEnumerator Ticks(int ticks, string what, Pawn pawn)
        {
            yield return RecordNow();
            int until = Find.TickManager.TicksGame + ticks;
            while (Find.TickManager.TicksGame < until)
            {
                if (Rendering)
                {
                    yield return RenderTick();
                }
                else if (video)
                {
                    Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
                }
                else
                {
                    Find.TickManager.DoSingleTick();
                    // The game eases each pawn's drawn place toward its cell by the tick rate, which is 0 while paused,
                    // so stepped here a pawn that walked would be drawn where it started: put each where the game has it.
                    foreach (Pawn p in map.mapPawns.AllPawnsSpawned)
                    {
                        p.Drawer?.tweener?.ResetTweenedPosToRoot();
                    }
                }
                if (pawn != null && pawn.Spawned)
                {
                    lookAt = Vector3.Lerp(lookAt, DrawnAt(pawn), 0.1f);
                }
                if (Rendering)
                {
                    Probe(what, pawn);
                    yield return RenderFrameDue();
                    continue;
                }
                yield return null;
                Probe(what, pawn);
            }
            Pause();
        }

        // The game at normal speed (for what moves on frame time, which is none while paused) until done says so or the
        // real seconds are up, then paused again.
        private static IEnumerator Unpaused(Pawn pawn, Func<bool> done, float seconds)
        {
            yield return RecordNow();
            if (Rendering)
            {
                // (rendered: the same game time, a tick at a time, as frame time then moves with the ticks)
                int left = Mathf.RoundToInt(seconds * 60f);
                yield return RenderTick();
                while (left-- > 0 && !done())
                {
                    Probe("unpaused", pawn);
                    yield return RenderFrameDue();
                    yield return RenderTick();
                }
                Pause();
                yield break;
            }
            float until = Time.realtimeSinceStartup + seconds;
            int ticked = Find.TickManager.TicksGame;
            Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
            yield return null;
            while (Time.realtimeSinceStartup < until && !done())
            {
                Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
                yield return null;
                Probe("unpaused", pawn);
            }
            if (Find.TickManager.TicksGame == ticked && Time.realtimeSinceStartup >= until)
            {
                // (the game never ran: say what held it, a window forcing the pause most likely)
                List<string> windows = new List<string>();
                foreach (Window w in Find.WindowStack.Windows)
                {
                    windows.Add(w.GetType().FullName + (w.forcePause ? " (forces pause)" : ""));
                }
                Note("unpaused: the game didn't tick in " + seconds.ToString("0.0") + " s; paused " + Find.TickManager.Paused + ", forced "
                    + Find.WindowStack.WindowsForcePause + ", windows: " + string.Join(", ", windows));
            }
            Pause();
        }

        private static void Pause()
        {
            Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
            if (maxDeltaWas >= 0f)
            {
                Time.maximumDeltaTime = maxDeltaWas;   // (frame time as the game has it, outside a render's steps)
            }
        }

        // ---- rendered video ----

        private static bool Rendering
        {
            get { return video && !screen && renderFile != null; }
        }

        // One game tick with exactly a tick of frame time: this frame (begun with the time frozen) held a tick long, so the
        // next one's Time.deltaTime is at least a tick, capped at it, and the game ticks once at normal speed; then frozen
        // again at the start of the frame after, before the game ticks or draws. The test runs from BeforeViewUpdate,
        // early in a frame, before the game's tick and draw. (RealTime.deltaTime is read before that, so the pawn tweener
        // lags a frame: each pawn is put where the game has it, as the stills mode does.)
        private static IEnumerator RenderTick()
        {
            if (maxDeltaWas < 0f)
            {
                maxDeltaWas = Time.maximumDeltaTime;
            }
            Time.maximumDeltaTime = 0f;
            Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
            int before = Find.TickManager.TicksGame;
            renderTickTime.Start();
            System.Threading.Thread.Sleep(18);
            yield return null;
            Time.maximumDeltaTime = TickSeconds;
            Find.TickManager.CurTimeSpeed = TimeSpeed.Normal;
            yield return null;
            Time.maximumDeltaTime = 0f;
            Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
            if (Find.TickManager.TicksGame == before)
            {
                Find.TickManager.DoSingleTick();   // (never seen; then only the frame time is off)
            }
            foreach (Pawn p in map.mapPawns.AllPawnsSpawned)
            {
                p.Drawer?.tweener?.ResetTweenedPosToRoot();
            }
            renderTickTime.Stop();
        }

        // A video frame once every ticksPerFrame ticks: IsoRim's scene image of the view, the time frozen until it comes.
        private static IEnumerator RenderFrameDue()
        {
            if (Find.TickManager.TicksGame % ticksPerFrame != 0)
            {
                yield break;
            }
            Texture2D got = null;
            imageDone = false;
            renderWaitTime.Start();
            // (a photo from the scenario's camera pose, drawn offscreen at the video's size, back a frame later (Api 76),
            // else the screen's picture, back about five frames later at the screen's size)
            IsoRim.ViewPose? pose = Pose();
            bool asked = pose.HasValue && IsoRim.Api.Version >= 76 && IsoRim.Api.CaptureView(map, pose.Value,
                new IsoRim.CaptureViewOptions { Width = RenderWidth, Height = RenderHeight }, tex =>
                {
                    got = tex;
                    imageDone = true;
                });
            if (!asked)
            {
                asked = IsoRim.Api.RequestSceneImage(tex =>
                {
                    got = tex;
                    imageDone = true;
                }, new IsoRim.SceneImageOptions { IncludeOverlays = false });
            }
            for (int i = 0; asked && i < 240 && !imageDone; i++)
            {
                renderWaitFrames++;
                yield return null;
            }
            renderWaitTime.Stop();
            if (got == null)
            {
                yield break;
            }
            renderWriteTime.Start();
            try
            {
                byte[] pixels = got.GetRawTextureData();
                if (renderer == null && rawOut == null)
                {
                    StartRenderer(got.width, got.height);
                }
                if (rawOut != null && got.width == renderWidth && got.height == renderHeight && pixels.Length == renderWidth * renderHeight * 4)
                {
                    rawOut.Write(pixels, 0, pixels.Length);
                    renderFrames++;
                    ClipsLine();
                }
                else if (renderer != null && got.width == renderWidth && got.height == renderHeight && pixels.Length == renderWidth * renderHeight * 4)
                {
                    renderer.StandardInput.BaseStream.Write(pixels, 0, pixels.Length);
                    renderFrames++;
                    ClipsLine();
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "rendering a frame: " + e.Message);
                StopRenderer();
            }
            renderWriteTime.Stop();
            UnityEngine.Object.Destroy(got);
        }

        // The game runs inside Steam's Linux runtime container, where the host's /usr is under /run/host and its PATH
        // has no ffmpeg.
        private static string FfmpegPath()
        {
            foreach (string path in new[] { "/usr/bin/ffmpeg", "/run/host/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg" })
            {
                if (System.IO.File.Exists(path))
                {
                    return path;
                }
            }
            return "ffmpeg";
        }

        private static void StartRenderer(int width, int height)
        {
            renderWidth = width;
            renderHeight = height;
            renderFrames = 0;
            string fps = (60f / ticksPerFrame).ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
            if (Directory.Exists("/run/host"))
            {
                // (ffmpeg dies in the container on the host's libraries: the frames go to a file beside the video, with
                // its size and rate in the name, for autotest.sh to encode)
                rawOut = new FileStream(renderFile + "." + width + "x" + height + "@" + fps + ".rgba", FileMode.Create, FileAccess.Write);
                return;
            }
            ProcessStartInfo start = new ProcessStartInfo(FfmpegPath())
            {
                UseShellExecute = false,
                RedirectStandardInput = true,
            };
            foreach (string a in new[] { "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", width + "x" + height,
                "-r", fps, "-i", "-", "-vf", width > RenderWidth ? "vflip,scale=" + RenderWidth + ":-2" : "vflip", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-pix_fmt", "yuv420p", renderFile })
            {
                start.ArgumentList.Add(a);
            }
            try
            {
                renderer = Process.Start(start);
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "could not start ffmpeg: " + e.Message);
                renderer = null;
                renderFile = null;
            }
        }

        private static void StopRenderer()
        {
            clipsOut?.Dispose();
            clipsOut = null;
            if (rawOut != null)
            {
                rawOut.Dispose();
                Log.Message(Tag + "wrote " + renderFrames + " raw frames for " + Path.GetFileName(renderFile));
                rawOut = null;
            }
            if (renderer != null)
            {
                try
                {
                    renderer.StandardInput.Close();
                    renderer.WaitForExit(120000);
                }
                catch (Exception e)
                {
                    Log.Warning(Tag + "finishing the video: " + e.Message);
                }
                Log.Message(Tag + "rendered " + renderFrames + " frames into " + Path.GetFileName(renderFile) + ": ticks "
                    + renderTickTime.Elapsed.TotalSeconds.ToString("F1") + " s, waiting for pictures " + renderWaitTime.Elapsed.TotalSeconds.ToString("F1")
                    + " s (" + renderWaitFrames + " frames), reading and encoding " + renderWriteTime.Elapsed.TotalSeconds.ToString("F1") + " s");
                renderTickTime.Reset();
                renderWaitTime.Reset();
                renderWriteTime.Reset();
                renderWaitFrames = 0;
            }
            renderer = null;
            renderFile = null;
            if (maxDeltaWas >= 0f)
            {
                Time.maximumDeltaTime = maxDeltaWas;
            }
        }

        private static IEnumerator WaitReal(float seconds)
        {
            float until = Time.realtimeSinceStartup + seconds;
            while (Time.realtimeSinceStartup < until)
            {
                yield return null;
            }
        }

        // ---- what is written ----

        private static string probeWhat;   // the step last probed, for the video's .clips.txt (ClipsLine)
        private static StreamWriter clipsOut;   // beside a rendered video: each frame's tick, step and the clips posed in it

        // A frame of the video written: its tick, the scenario's step and every clip posed since the last (weight over 0.05).
        private static void ClipsLine()
        {
            try
            {
                if (clipsOut == null && renderFile != null)
                {
                    clipsOut = new StreamWriter(renderFile + ".clips.txt");
                }
                if (clipsOut != null)
                {
                    StringBuilder line = new StringBuilder();
                    line.Append(renderFrames).Append(' ').Append(Find.TickManager.TicksGame).Append(' ').Append(probeWhat ?? "-");
                    foreach (KeyValuePair<string, float> seen in SkinnedFigure.AutoClipsSeen)
                    {
                        if (seen.Value > 0.05f)
                        {
                            line.Append(' ').Append(seen.Key).Append('=').Append(seen.Value.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture));
                        }
                    }
                    clipsOut.WriteLine(line.ToString());
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "writing the clips line: " + e.Message);
            }
            SkinnedFigure.AutoClipsSeen.Clear();
        }

        private static void Probe(string what, Pawn pawn)
        {
            if (probe == null || pawn == null)
            {
                return;
            }
            probeWhat = what;
            probe.WriteLine(Find.TickManager.TicksGame + " " + what + " " + pawn.LabelShort + " " + WalkFigures.AutoProbe(pawn));
        }

        // Where the pawn is drawn (Ease.drawnAt: after the moves for work, kneeling beside a patient and the like), else
        // where the game has it: the camera follows that, as following the game's cell it swung away from a visitor drawn
        // sat beside a patient and was set back each time the scenario aimed it.
        private static Vector3 DrawnAt(Pawn pawn)
        {
            Vector3 game = pawn.DrawPos;
            object v = WalkFigures.AutoField(pawn, "drawnAt");
            if (v is Vector3 drawn && drawn != Vector3.zero)
            {
                Vector3 flat = new Vector3(drawn.x - game.x, 0f, drawn.z - game.z);
                if (flat.sqrMagnitude < 4f)
                {
                    return new Vector3(drawn.x, game.y, drawn.z);
                }
            }
            return game;
        }

        private static T Field<T>(Pawn pawn, string name)
        {
            object v = WalkFigures.AutoField(pawn, name);
            return v is T t ? t : default(T);
        }

        private static void Check(string what, bool passed, string seen)
        {
            report.AppendLine("- " + (passed ? "PASS" : "**FAIL**") + " " + what + ": " + seen);
            Log.Message(Tag + (passed ? "PASS " : "FAIL ") + what + ": " + seen);
        }

        private static void Note(string text)
        {
            report.AppendLine("- " + text);
        }

        // ---- video ----

        // Video mode: the recording waits for the scenario's first game tick (Ticks, Unpaused), by when it has set its
        // camera, so a video doesn't open on the view as it was before (the map's edge, looking out).
        private static void StartRecording(string name)
        {
            recordPending = video ? name : null;
        }

        // The pending recording begun, a couple of frames after the camera was posed.
        private static IEnumerator RecordNow()
        {
            if (recordPending == null)
            {
                yield break;
            }
            string name = recordPending;
            recordPending = null;
            yield return null;
            yield return null;
            BeginRecording(name);
        }

        private static void BeginRecording(string name)
        {
            string file = Path.Combine(outDir, name + ".mp4");
            if (!screen)
            {
                renderFile = file;   // (ffmpeg started on the first picture, when its size is known)
                report.AppendLine("- video `" + Path.GetFileName(file) + "` (rendered, " + (60 / ticksPerFrame) + " frames a second of game time)");
                return;
            }
            string cmd = "id=$(xdotool search --name '^RimWorld by Ludeon Studios$' | head -1); "
                + "exec ffmpeg -loglevel error -y -f x11grab -framerate 30 -window_id $id -i :0 -t 300 "
                + "-vf 'scale=trunc(iw/4)*2:-2' -c:v libx264 -preset veryfast -crf 26 -pix_fmt yuv420p '" + file + "'";
            try
            {
                ProcessStartInfo start = new ProcessStartInfo("bash")
                {
                    UseShellExecute = false,
                    RedirectStandardInput = true,
                };
                start.ArgumentList.Add("-c");
                start.ArgumentList.Add(cmd);
                recorder = Process.Start(start);
                report.AppendLine("- video `" + Path.GetFileName(file) + "`");
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "could not record: " + e.Message);
                recorder = null;
            }
        }

        private static void StopRecording()
        {
            recordPending = null;
            foreach (Pawn p in heldAway)
            {
                if (p.Spawned && p.jobs != null)
                {
                    p.jobs.EndCurrentJob(JobCondition.InterruptForced);
                }
            }
            heldAway.Clear();
            StopRenderer();
            if (recorder == null)
            {
                return;
            }
            try
            {
                if (!recorder.HasExited)
                {
                    recorder.StandardInput.Write("q");
                    recorder.StandardInput.Flush();
                    recorder.WaitForExit(5000);
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "stopping the recording: " + e.Message);
            }
            recorder = null;
        }
    }

    public sealed partial class SkinnedFigure
    {
        // The sole line of the garment for this apparel (model units below the body's soles), -1 with no garment.
        internal float SoleReport(ThingDef def)
        {
            int g = GarmentOf(def);
            return g < 0 ? -1f : pieces[g].sole;
        }

        // Each worn garment, the garments over it (OverOf) and how many of its triangles they hide.
        internal string HidingReport(GarmentMask mask, Apparel[] worn)
        {
            List<string> parts = new List<string>();
            for (int g = 1; g < pieces.Length && g <= MaxHiding; g++)
            {
                if ((mask & GarmentBit(g)) == 0 || worn[g] == null)
                {
                    continue;
                }
                GarmentMask over = OverOf(g, mask, worn);
                List<string> overs = new List<string>();
                for (int h = 1; h < pieces.Length && h <= MaxHiding; h++)
                {
                    if ((over & GarmentBit(h)) != 0)
                    {
                        overs.Add(pieces[h].name);
                    }
                }
                bool[] hidden = over == 0 ? null : GarmentHidden(g, over);
                int n = hidden == null ? 0 : hidden.Count(x => x);
                parts.Add(pieces[g].name + " (" + worn[g].def.defName + ") under [" + string.Join(",", overs) + "] hides " + n + "/" + pieces[g].tris.Length / 3);
            }
            return string.Join("; ", parts);
        }

        internal string TextureReport(ThingDef def)
        {
            int g = GarmentOf(def);
            if (g < 0)
            {
                return "no garment";
            }
            Piece piece = pieces[g];
            return piece.texture == null ? "none (" + piece.textureFile + ")" : piece.textureFile + " (" + piece.texture.name + " " + piece.texture.GetInstanceID() + ")";
        }

        // A hat worn over the hair, in the base shape: whether the hair is left whole under it, and how far each of the
        // hat's places is outside the hair's outermost on its line from the head's middle once pushed (the least, cells),
        // and the most it was pushed.
        internal string OverHairReport(ThingDef def, HairDef style)
        {
            int g = GarmentOf(def);
            if (g < 0)
            {
                return null;
            }
            Piece hair = Hair(style);
            if (hair == null)
            {
                return "no hair built";
            }
            GarmentMask mask = GarmentBit(g);
            bool whole = WornHair(hair, mask, null) == hair;
            Vector3[] pushed = PushedOver(pieces[g].rest, faceCentre, hair.rest, hair.tris);
            float least = float.PositiveInfinity, most = 0f;
            for (int i = 0; i < pushed.Length; i++)
            {
                Vector3 way = pushed[i] - faceCentre;
                float r = way.magnitude;
                float outer = OutermostAlong(faceCentre, way / r, hair.rest, hair.tris, r + OverHairReach);
                least = Mathf.Min(least, r - outer);
                most = Mathf.Max(most, (pushed[i] - pieces[g].rest[i]).magnitude);
            }
            bool ok = whole && pieces[g].overHair && least >= 0f;
            return (ok ? "ok" : "BAD") + ": over_hair " + pieces[g].overHair + ", hair whole " + whole + ", least clear " + least.ToString("F3")
                + " cells, pushed up to " + most.ToString("F3") + " cells";
        }

        // The apparel each hat that tucks the hair is drawn for (its first loaded def).
        internal List<string> Tuckers()
        {
            List<string> all = new List<string>();
            for (int g = 1; g < pieces.Length; g++)
            {
                if ((pieces[g].hideHair == 2 || pieces[g].hideHair == 3) && pieces[g].defs != null)   // (3: a hood the hair is squashed under)
                {
                    foreach (string d in pieces[g].defs)
                    {
                        if (DefDatabase<ThingDef>.GetNamedSilentFail(d) != null)
                        {
                            all.Add(d);
                            break;
                        }
                    }
                }
            }
            return all;
        }

        // A hat's rim both ways (before the slicecap's fix and now): the ways round that differ, the ways with no rim, the
        // lowest share of the skin's reach a measured rim point has (RimCrown), and how many body triangles it hides.
        internal string RimReport(ThingDef def)
        {
            int g = GarmentOf(def);
            if (g < 0)
            {
                return "no garment";
            }
            Rim old = MeasureRim(pieces[g].rest, pieces[g].tris, true), now = MeasureRim(pieces[g].rest, pieces[g].tris, false);
            int differ = 0, emptyOld = 0, emptyNow = 0;
            string moved = "";
            float least = float.PositiveInfinity;
            for (int b = 0; b < RimBins; b++)
            {
                bool same = old.height[b] == now.height[b] && old.radius[b] == now.radius[b];
                differ += same ? 0 : 1;
                if (!same && !float.IsPositiveInfinity(now.height[b]))
                {
                    moved += " " + (b * 360 / RimBins) + "°: " + (old.height[b] - faceCentre.y).ToString("F3") + " -> " + (now.height[b] - faceCentre.y).ToString("F3");
                }
                emptyOld += float.IsPositiveInfinity(old.height[b]) ? 1 : 0;
                emptyNow += float.IsPositiveInfinity(now.height[b]) ? 1 : 0;
                if (!float.IsPositiveInfinity(old.height[b]))
                {
                    least = Mathf.Min(least, old.radius[b] / Mathf.Max(SkinMost(b), 1e-4f));
                }
            }
            return "rim ways differing " + differ + " of " + RimBins + ", empty " + emptyOld + " -> " + emptyNow
                + ", least reach share " + least.ToString("F2") + ", hides " + (pieces[g].hides != null ? pieces[g].hides.Length : 0)
                + " (hash " + HideHash(pieces[g].hides) + ")" + (moved.Length > 0 ? "; moved (cells over the head's middle):" + moved : "");
        }

        private static int HideHash(int[] hides)
        {
            int h = 17;
            foreach (int k in hides ?? new int[0])
            {
                h = h * 31 + k;
            }
            return h;
        }

        internal string FarHides(ThingDef def, float reach)
        {
            int g = GarmentOf(def);
            if (g < 0)
            {
                return null;
            }
            Piece body = pieces[0], cloth = pieces[g];
            int[] hides = cloth.hides ?? new int[0];
            int far = 0;
            float farthest = 0f;
            foreach (int k in hides)
            {
                Vector3 mid = (body.rest[body.tris[3 * k]] + body.rest[body.tris[3 * k + 1]] + body.rest[body.tris[3 * k + 2]]) / 3f;
                float near = float.PositiveInfinity;
                foreach (Vector3 v in cloth.rest)
                {
                    near = Mathf.Min(near, (v - mid).magnitude);
                }
                farthest = Mathf.Max(farthest, near);
                far += near > reach ? 1 : 0;
            }
            return far + " of " + hides.Length + " far, farthest " + farthest.ToString("F3") + " cells";
        }
    }

    public static partial class WalkFigures
    {
        // (PerfMode and its counters are in Benchmark.cs, as the players' benchmark uses them too.)

        // The figure's state as AutoTest probes it: one line of the Ease fields the scenarios look at.
        // Where the holding fist was in the last slab drawn for each pawn: its place in the sprite (u, v from 0 to 1, v up, as
        // SpriteBarrelEnd reads it) and its depth off the picture's plane (the slab's own z, model cells), by pawn id. Set by
        // DrawWeapon whenever the weapon is drawn as its sprite's slab and fully in the hand.
        internal static readonly Dictionary<int, SlabFist> AutoSlabFist = new Dictionary<int, SlabFist>();

        internal class SlabFist
        {
            public Vector3 uv;          // u, v and the depth off the picture (the slab's z)
            public Matrix4x4 world;     // the slab's picture space to true cells
            public Matrix4x4 figure;    // the figure's model space to true cells
            public Matrix4x4 turn;      // the holding hand's bone (model space), zero if the hold isn't on the hand
            public Vector3 at;          // the hold's at (game model space, the hand's frame)
        }

        private static void NoteSlabFist(Pawn pawn, Matrix4x4 world, Matrix4x4 figure, Vector3 fist, Matrix4x4 turn, Vector3 at)
        {
            Vector3 l = world.inverse.MultiplyPoint3x4(figure.MultiplyPoint3x4(fist));
            AutoSlabFist[pawn.thingIDNumber] = new SlabFist { uv = new Vector3(l.x + 0.5f, l.y + 0.5f, l.z), world = world, figure = figure, turn = turn, at = at };
        }

        // How the fist sits on the slab's sprite: on its art (the alpha there, else how far the nearest solid pixel is, in
        // pixels of a 128 px read), and along the art's long axis from its middle (a share of its half length, so 0 is the
        // middle and 1 an end: a bow's grip is about its middle) and across it (a share of its half width: a bow's stave is
        // to one side and its string the other). False if nothing was recorded.
        internal static bool AutoSlabGrip(Pawn pawn, out float nearestPx, out float along, out float across, out string text)
        {
            nearestPx = float.MaxValue;
            along = across = 0f;
            text = "no slab drawn";
            ThingWithComps w = pawn.equipment != null ? pawn.equipment.Primary : null;
            SlabFist rec;
            if (w == null || !AutoSlabFist.TryGetValue(pawn.thingIDNumber, out rec))
            {
                return false;
            }
            Vector3 f = rec.uv;
            Graphic g = w.Graphic;
            Material mat = g != null ? g.MatSingleFor(w) : null;
            const int n = 128;
            Color32[] px = mat != null && mat.mainTexture != null ? IsoRim.Api.ReadSpritePixels(mat.mainTexture, n) : null;
            if (px == null || px.Length < n * n)
            {
                text = "fist at uv (" + f.x.ToString("F3") + ", " + f.y.ToString("F3") + "), sprite unreadable";
                return false;
            }
            // The solid pixels' middle and long axis, in cells as drawn (the sprite's drawSize), so a long thin sprite's axis
            // is its length whatever its picture's shape.
            Vector2 cells = g.drawSize;
            float sx = 0f, sy = 0f, count = 0f;
            for (int j = 0; j < n; j++)
            {
                for (int i = 0; i < n; i++)
                {
                    if (px[j * n + i].a >= 128)
                    {
                        sx += (i + 0.5f) / n * cells.x;
                        sy += (j + 0.5f) / n * cells.y;
                        count++;
                    }
                }
            }
            if (count < 1f)
            {
                text = "sprite has no solid pixels";
                return false;
            }
            Vector2 mid = new Vector2(sx / count, sy / count);
            float cxx = 0f, cyy = 0f, cxy = 0f;
            for (int j = 0; j < n; j++)
            {
                for (int i = 0; i < n; i++)
                {
                    if (px[j * n + i].a >= 128)
                    {
                        float dx = (i + 0.5f) / n * cells.x - mid.x, dy = (j + 0.5f) / n * cells.y - mid.y;
                        cxx += dx * dx;
                        cyy += dy * dy;
                        cxy += dx * dy;
                    }
                }
            }
            float angle = 0.5f * Mathf.Atan2(2f * cxy, cxx - cyy);
            Vector2 axis = new Vector2(Mathf.Cos(angle), Mathf.Sin(angle)), side = new Vector2(-axis.y, axis.x);
            float lo = float.MaxValue, hi = float.MinValue, sLo = float.MaxValue, sHi = float.MinValue;
            int fi = Mathf.FloorToInt(f.x * n), fj = Mathf.FloorToInt(f.y * n);
            for (int j = 0; j < n; j++)
            {
                for (int i = 0; i < n; i++)
                {
                    if (px[j * n + i].a < 128)
                    {
                        continue;
                    }
                    Vector2 d = new Vector2((i + 0.5f) / n * cells.x, (j + 0.5f) / n * cells.y) - mid;
                    float t = Vector2.Dot(d, axis), s = Vector2.Dot(d, side);
                    lo = Mathf.Min(lo, t);
                    hi = Mathf.Max(hi, t);
                    sLo = Mathf.Min(sLo, s);
                    sHi = Mathf.Max(sHi, s);
                    nearestPx = Mathf.Min(nearestPx, Mathf.Sqrt((i - fi) * (i - fi) + (j - fj) * (j - fj)));
                }
            }
            Vector2 fc = new Vector2(f.x * cells.x, f.y * cells.y) - mid;
            float ft = Vector2.Dot(fc, axis), fs = Vector2.Dot(fc, side);
            along = (ft - 0.5f * (lo + hi)) / Mathf.Max(1e-4f, 0.5f * (hi - lo));
            across = (fs - 0.5f * (sLo + sHi)) / Mathf.Max(1e-4f, 0.5f * (sHi - sLo));
            byte alpha = fi >= 0 && fi < n && fj >= 0 && fj < n ? px[fj * n + fi].a : (byte)0;
            // The stave at the fist: the runs of solid pixels across the art at the fist's place along it, the widest taken
            // as the stave (a string is a pixel or two), and the shift that puts its middle, on the picture's plane, at the
            // fist, as a change to the hold's at in the hand's frame (walk.py's at is (-x, -z, y) of the game's).
            string stave = "";
            if (rec.turn != Matrix4x4.zero)
            {
                float step = Mathf.Min(cells.x, cells.y) / n * 0.5f;
                float bestFrom = 0f, bestTo = -1f, runFrom = 0f;
                bool inRun = false;
                List<string> runs = new List<string>();
                for (float s = sLo - step; s <= sHi + 2f * step; s += step)
                {
                    Vector2 c = mid + axis * ft + side * s;
                    int i = Mathf.FloorToInt(c.x / cells.x * n), j = Mathf.FloorToInt(c.y / cells.y * n);
                    bool solid = i >= 0 && i < n && j >= 0 && j < n && px[j * n + i].a >= 128;
                    if (solid && !inRun)
                    {
                        runFrom = s;
                        inRun = true;
                    }
                    else if (!solid && inRun)
                    {
                        inRun = false;
                        runs.Add(runFrom.ToString("F3") + ".." + s.ToString("F3"));
                        if (s - runFrom > bestTo - bestFrom)
                        {
                            bestFrom = runFrom;
                            bestTo = s;
                        }
                    }
                }
                if (bestTo > bestFrom)
                {
                    float target = 0.5f * (bestFrom + bestTo);
                    Vector2 tc = mid + axis * ft + side * target;
                    Vector3 local = new Vector3(tc.x / cells.x - 0.5f, tc.y / cells.y - 0.5f, 0f);
                    Vector3 fl = new Vector3(f.x - 0.5f, f.y - 0.5f, f.z);
                    Vector3 model = rec.figure.inverse.MultiplyVector(rec.world.MultiplyVector(fl - local));
                    Vector3 dAt = rec.turn.inverse.MultiplyVector(model);
                    Vector3 na = rec.at + dAt;
                    stave = "; runs across at the fist (cells from the art's middle) " + string.Join(", ", runs) + ", fist at " + fs.ToString("F3")
                        + ", stave " + bestFrom.ToString("F3") + ".." + bestTo.ToString("F3") + "; off the stave's middle by "
                        + (model.magnitude).ToString("F3") + " model cells; at would be game (" + na.x.ToString("F4") + ", " + na.y.ToString("F4") + ", " + na.z.ToString("F4")
                        + "), walk.py at=(" + (-na.x).ToString("F4") + ", " + (-na.z).ToString("F4") + ", " + na.y.ToString("F4") + ")";
                }
            }
            text = "fist at uv (" + f.x.ToString("F3") + ", " + f.y.ToString("F3") + "), " + f.z.ToString("F3") + " off the picture; alpha there "
                + alpha + ", nearest solid pixel " + nearestPx.ToString("F1") + " px of " + n + "; along the art " + along.ToString("F2")
                + " of its half length from the middle, across " + across.ToString("F2") + " of its half width (axis "
                + (angle * Mathf.Rad2Deg).ToString("F0") + " deg in the picture, drawSize " + cells.x.ToString("F2") + "x" + cells.y.ToString("F2") + ")" + stave;
            return true;
        }

        internal const float AutoPistolLongest = PistolLongest;

        // A gun's art length, its kind and, if the name or a tag already made it one-handed or a bow, that ("pistol",
        // "bow"); null when only the art length decides.
        internal static void AutoKind(ThingDef def, out float length, out string kind, out string named)
        {
            length = ArtLength(def);
            kind = KindOf(def);
            string name = (def.defName + " " + def.label).ToLowerInvariant();
            bool tagged = OneHandedByTag(def);
            for (int i = 0; def.weaponTags != null && i < def.weaponTags.Count; i++)
            {
                tagged |= def.weaponTags[i].Contains("Pistol") || def.weaponTags[i].Contains("Revolver");
            }
            named = kind == "bow" ? "bow" : name.Contains("pistol") || name.Contains("revolver") || tagged ? "pistol" : null;
        }

        internal static bool? AutoWeaponRule(ThingDef def)
        {
            return WeaponRule(def);
        }

        internal static bool AutoShowsModel(Thing weapon)
        {
            return ShowsModel(weapon);
        }

        // For slabsizes: a weapon's GroundRatio, its model's length as fitted to its sprite (cells, at a scale of 1), its art's
        // length as drawn now and the game's own art's (cells), and its type. False with no model to fit.
        internal static bool AutoSlabMeasure(Thing weapon, out float ratio, out float model, out float now, out float own, out string type)
        {
            ratio = model = now = own = 0f;
            type = TypeOf(weapon.def);
            IsoRim.ThingModelInfo info;
            WeaponFit.Hold h;
            if (!HeldModel(weapon, out info, out h))
            {
                return false;
            }
            Vector3[] soup = WeaponFit.SoupOf(info.Model);
            if (soup == null || soup.Length == 0)
            {
                return false;
            }
            Graphic g = weapon.Graphic;
            Matrix4x4 drawn = Matrix4x4.Scale(new Vector3(g.drawSize.x, g.drawSize.y, 1f)) * h.slab;
            float least = float.MaxValue, most = float.MinValue;
            for (int i = 0; i < soup.Length; i++)
            {
                least = Mathf.Min(least, soup[i].x);
                most = Mathf.Max(most, soup[i].x);
            }
            model = (most - least) * ((Vector3)drawn.GetColumn(0)).magnitude;
            ratio = GroundRatio(weapon);
            Material mat = g.MatSingleFor(weapon);
            now = ArtLengthOf(mat, g.drawSize, weapon.def.equippedAngleOffset);
            own = ArtLengthOf(FitArt(weapon.def, mat), g.drawSize, weapon.def.equippedAngleOffset);
            return true;
        }

        internal static bool AutoThrown(ThingDef def)
        {
            return Thrown(def);
        }

        internal static string AutoWeapon(Pawn pawn)
        {
            ThingWithComps w = pawn.equipment != null ? pawn.equipment.Primary : null;
            if (w == null)
            {
                return "no weapon";
            }
            SkinnedFigure.Hold hold = HoldOf(WeaponName(w.def), AsSlab(w));
            return "slab " + AsSlab(w) + ", name " + WeaponName(w.def) + ", kind " + KindOf(w.def) + ", type " + TypeOf(w.def) + ", drafted clip " + DraftedClip(pawn)
                + ", aim clips " + AimName(pawn) + ", own hold " + (hold != null) + ", fitted to " + FitArtOf(w) + ", " + AutoGripOf(pawn, w)
                + ", thrown " + Thrown(w.def) + " (" + ThrownWhy(w.def) + ")";
        }

        // What Thrown goes by, for the notes: each verb's class and fire log, and the weapon's tags.
        private static string ThrownWhy(ThingDef def)
        {
            List<string> parts = new List<string>();
            for (int i = 0; def.Verbs != null && i < def.Verbs.Count; i++)
            {
                VerbProperties v = def.Verbs[i];
                parts.Add("verb " + (v.verbClass != null ? v.verbClass.Name : "?") + " log " + (v.rangedFireRulepack != null ? v.rangedFireRulepack.defName : "none"));
            }
            parts.Add("tags " + (def.weaponTags != null ? string.Join(" ", def.weaponTags) : "none"));
            return string.Join("; ", parts);
        }

        // The last grip slide DrawWeapon gave this pawn's weapon (GripSlide, in cells of the art's own axes, before the
        // figure's size), and the grips found in its art and the kind's.
        internal static readonly Dictionary<int, Vector2> AutoGripSlide = new Dictionary<int, Vector2>();
        internal static readonly Dictionary<int, string> AutoHandGap = new Dictionary<int, string>();
        internal static readonly Dictionary<int, string> AutoFistArt = new Dictionary<int, string>();   // DrawWeapon's fists on the art (meleetiming)   // PlaceWeapon's fist and slab against the hand's skin (SkinnedFigure.HandGapOf)
        internal static readonly Dictionary<int, float> AutoHandScale = new Dictionary<int, float>();   // the holding hand's size against the base body's, as PlaceWeapon last placed it
        // The other hand's fist on the drawn slab's sprite (x, y as uv; z model units off its face), DrawWeapon's.
        internal static readonly Dictionary<int, Vector3> AutoOffFist = new Dictionary<int, Vector3>();
        // How the other hand was last moved to hold the same part of the weapon (SupportShift), by the weapon's thingIDNumber.
        internal static readonly Dictionary<int, string> AutoSupportShift = new Dictionary<int, string>();

        private static string AutoGripOf(Pawn pawn, ThingWithComps w)
        {
            Vector2 slide;
            string text = AutoGripSlide.TryGetValue(pawn.thingIDNumber, out slide) && slide != Vector2.zero
                ? "grip slide (" + slide.x.ToString("F3") + ", " + slide.y.ToString("F3") + ")" : "no grip slide";
            Material mat = w.Graphic != null ? w.Graphic.MatSingleFor(w) : null;
            string kind = KindOf(w.def);
            string find = kind == "rifle" ? "gun" : kind == "melee" ? (TypeOf(w.def) == "melee_2h" ? "melee2" : "melee") : null;
            Vector2 grip;
            if (find != null && mat != null)
            {
                text += GripFinder.Find(mat.mainTexture, find, w.def.equippedAngleOffset, out grip)
                    ? ", grip found at (" + grip.x.ToString("F2") + ", " + grip.y.ToString("F2") + ")" : ", no clear grip";
            }
            SlabFist rec;
            if (AutoSlabFist.TryGetValue(pawn.thingIDNumber, out rec))
            {
                text += ", fist on the sprite at (" + rec.uv.x.ToString("F3") + ", " + rec.uv.y.ToString("F3") + ")";
            }
            Vector3 off;
            if (AutoOffFist.TryGetValue(pawn.thingIDNumber, out off))
            {
                text += ", other fist on the sprite at (" + off.x.ToString("F3") + ", " + off.y.ToString("F3") + "), " + off.z.ToString("F3") + " off its face (slab units)";
            }
            string shifted;
            if (AutoSupportShift.TryGetValue(w.thingIDNumber, out shifted))
            {
                text += ", other hand kept on it by " + shifted;
            }
            string contact;
            if (AutoContact.TryGetValue(pawn.thingIDNumber, out contact))
            {
                text += "; hands on the model: " + contact;
            }
            string arms;
            if (AutoArms.TryGetValue(pawn.thingIDNumber, out arms) && arms != null)
            {
                text += "; arms: " + arms;
            }
            string down;
            if (AutoElbowsDown.TryGetValue(pawn.thingIDNumber, out down))
            {
                text += " (elbows down: " + down + ")";
            }
            Vector2 vMain, vOff;
            if (VirtualGrips(pawn, out vMain, out vOff))
            {
                text += "; the grip tool's drafted-stance fists at (" + vMain.x.ToString("F3") + ", " + vMain.y.ToString("F3") + ") and ("
                    + vOff.x.ToString("F3") + ", " + vOff.y.ToString("F3") + ")";
            }
            return text;
        }

        private static string FitArtOf(ThingWithComps w)
        {
            Material mat = w.Graphic != null ? w.Graphic.MatSingleFor(w) : null;
            Material art = mat != null ? FitArt(w.def, mat) : null;
            if (art == null || art.mainTexture == null)
            {
                return "nothing";
            }
            return (art == mat ? "its own sprite " : "the game's art ") + art.mainTexture.width + "x" + art.mainTexture.height
                + (mat.mainTexture != null ? " (sprite " + mat.mainTexture.width + "x" + mat.mainTexture.height + ")" : "");
        }

        internal static string AutoLying(Pawn pawn)
        {
            Ease e;
            if (!eases.TryGetValue(pawn.thingIDNumber, out e))
            {
                return "not drawn";
            }
            return "posture " + pawn.GetPosture() + ", downed " + pawn.Downed + ", asleep " + !pawn.Awake() + ", in bed " + pawn.InBed()
                + ", lying clip " + LieClip(pawn, pawn.Dead, pawn.InBed(), false) + ", ragdoll " + (e.doll != null) + ", fall " + (e.fallClip ?? "none") + " " + e.fallen.ToString("F2");
        }

        // Mining: where the stroke is (PickPhase), how much of it shows against the ready hold, the game's own count to the
        // strike and the ticks since the pawn's interval work last ran, so a hold at the blow shows as the phase standing.
        private static string PickProbe(Pawn pawn, Ease e)
        {
            JobDriver_Mine mine = pawn.jobs != null ? pawn.jobs.curDriver as JobDriver_Mine : null;
            if (mine == null || !skin.Has("work_pickaxe"))
            {
                return "";
            }
            float stroke;
            float phase = PickPhase(pawn, e, "work_pickaxe", out stroke);
            return " pick=" + phase.ToString("F3") + " pickStroke=" + stroke.ToString("F2") + " pickLeft=" + pickHitIn(mine)
                + " pickSince=" + tickDeltaOf(pawn) + " pickPeriod=" + e.pickPeriod;
        }

        internal static string AutoProbe(Pawn pawn)
        {
            Ease e;
            if (!eases.TryGetValue(pawn.thingIDNumber, out e))
            {
                return "job=" + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none") + " (not drawn)";
            }
            return "job=" + (pawn.CurJobDef != null ? pawn.CurJobDef.defName : "none") + " posture=" + pawn.GetPosture()
                + " flash=" + HitFlash.Of(pawn, false).ToString("F2")
                + " duck=" + e.duck.ToString("F2") + " duckLoop=" + (e.duckLoop ?? "-") + " work=" + e.work.ToString("F2")
                + " workKind=" + (e.workKind ?? "-") + PickProbe(pawn, e) + " beats=" + e.beatCount + " beatPeriod=" + e.beatPeriod
                + " toss=" + e.toss.ToString("F2") + " tossAt=" + e.tossAt.ToString("F2") + " fallen=" + e.fallen.ToString("F2")
                + " carry=" + e.carry.ToString("F2") + " carryClip=" + (e.carryClip ?? "-") + " play=" + e.play.ToString("F2")
                + " drafted=" + e.drafted.ToString("F2") + " stance=" + (e.stance ?? "-") + " handHeld=" + e.handHeld + " drawAt=" + e.drawAt.ToString("F2")
                + " drawClip=" + (e.drawClip ?? "-") + " aim=" + e.aim.ToString("F2") + " aimName=" + (e.aimName ?? "-")
                + " shows=" + WeaponShows(pawn) + " draftedP=" + (pawn.Drafted)
                + " eatClip=" + (e.eatClip ?? "-") + " eat=" + e.eat.ToString("F2") + " look=" + e.look.ToString("F1")
                + " share=" + e.share.ToString("F2") + " readShow=" + e.readShow.ToString("F2") + " rot=" + pawn.Rotation.AsInt
                + " at=" + pawn.Position + " toil=" + (pawn.jobs != null && pawn.jobs.curDriver != null ? pawn.jobs.curDriver.CurToilString : "-")
                + " strike=" + (e.strikeClip ?? "-") + "@" + e.strikePhase.ToString("F2") + " catch=" + CatchWeight(pawn).ToString("F2")
                + " strikeFace=" + (e.strikeFace.HasValue ? e.strikeFace.Value.ToString("F0") : "-")
                + " jitter=" + (pawn.DrawPos - pawn.Position.ToVector3Shifted()).ToString("F2")
                + " busy=" + (pawn.stances != null && pawn.stances.curStance != null ? pawn.stances.curStance.GetType().Name : "-")
                + " game=" + Find.TickManager.TicksGame
                + PetProbe(pawn) + BowProbe(pawn, e);
        }

        // A bow's draw as LayAim plays it: the game's stance (a warm-up's ticks done of its whole), DrawOf, KickOf and the
        // last shot's tick.
        private static string BowProbe(Pawn pawn, Ease e)
        {
            if (e.aimName == null || !skin.Has("nock_" + e.aimName))
            {
                return "";
            }
            Stance st = pawn.stances != null ? pawn.stances.curStance : null;
            Stance_Warmup warm = st as Stance_Warmup;
            Stance_Busy busy = st as Stance_Busy;
            Verb verb = busy != null && busy.verb != null ? busy.verb : pawn.equipment?.PrimaryEq?.PrimaryVerb;
            return " gameStance=" + (st != null ? st.GetType().Name : "-")
                + (warm != null ? " warm=" + (Find.TickManager.TicksGame - warm.startedTick) + "/" + (Find.TickManager.TicksGame - warm.startedTick + warm.ticksLeft) : "")
                + " bowDrawn=" + DrawOf(pawn, e).ToString("F2") + " kick=" + KickOf(pawn, true).ToString("F2")
                + " lastShot=" + (verb != null ? verb.LastShotTick : -1) + " verb=" + (verb != null ? verb.GetType().Name : "-");
        }

        // A carried animal's drawn back (IsoRim's Api.ReadHost), cells, for fitting the cuddle.
        private static string PetProbe(Pawn pawn)
        {
            Thing load = pawn.carryTracker != null ? pawn.carryTracker.CarriedThing : null;
            return load is Pawn animal ? " petBack=" + PetBackOf(animal).ToString("F3") + " size=" + SizeOf(pawn).ToString("F2") : "";
        }

        // Loads the figure as the first draw would, for a scenario that draws nobody (racesui).
        internal static bool AutoReady()
        {
            return Ready();
        }

        // The garment drawn for this apparel: "own <name>", "stand-in <name>+<name>" or "none".
        internal static string AutoStandIns(ThingDef def)
        {
            if (!Ready() || skin == null)
            {
                return "no model";
            }
            int own = skin.GarmentOf(def);
            if (own > 0)
            {
                return "own " + skin.PieceName(own);
            }
            int[] all = skin.StandInsFor(def);
            if (all.Length == 0)
            {
                return "none";
            }
            List<string> names = new List<string>();
            for (int i = 0; i < all.Length; i++)
            {
                names.Add(skin.PieceName(all[i]));
            }
            return "stand-in " + string.Join("+", names);
        }

        // The garments drawn for apparel on this pawn (a skirt or dress at its art's length, HemLengths.cs), "+" joined,
        // and the hem's share down the body: "SkirtMidi@0.88".
        internal static string AutoStandInsOn(Apparel apparel, Pawn pawn)
        {
            if (!Ready() || skin == null)
            {
                return "no model";
            }
            int[] all = skin.StandInsOn(apparel, pawn);
            List<string> names = new List<string>();
            for (int i = 0; i < all.Length; i++)
            {
                names.Add(skin.PieceName(all[i]));
            }
            return string.Join("+", names) + "@" + SkinnedFigure.HemShareOn(apparel, pawn).ToString("0.00");
        }

        internal static string AutoHidingReport(Pawn pawn)
        {
            if (!Ready() || skin == null)
            {
                return "no model";
            }
            Apparel[] worn = new Apparel[skin.Pieces];
            GarmentMask mask = WornGarments(pawn, worn);
            return skin.HidingReport(mask, worn);
        }

        // The bug report's apparel lines for a pawn: what each worn apparel is drawn as (WornGarments, cache and all).
        internal static string AutoDrawnReport(Pawn pawn)
        {
            return Ready() && skin != null ? ApparelReport(pawn) : "no model";
        }

        internal static string AutoStandInScores(ThingDef def, string[] names)
        {
            return Ready() && skin != null ? skin.StandInScores(def, names) : "no model";
        }

        // Whether a garment's stands_for line names this apparel, which draws it even on the Belt layer.
        internal static bool AutoNamedOutright(ThingDef def)
        {
            return Ready() && skin != null && skin.StandsFor(def).Length > 0;
        }

        internal static string AutoOverHair(ThingDef def, HairDef style)
        {
            return skin != null ? skin.OverHairReport(def, style) : null;
        }

        // The garment for this apparel's image: "<file> (<texture name> <id>)", "none" without one.
        internal static float AutoSole(ThingDef def)
        {
            return skin != null ? skin.SoleReport(def) : -1f;
        }

        internal static string AutoGarmentTexture(ThingDef def)
        {
            return skin != null ? skin.TextureReport(def) : "no figure";
        }

        internal static List<string> AutoTuckers()
        {
            return skin != null ? skin.Tuckers() : new List<string>();
        }

        internal static string AutoRim(ThingDef def)
        {
            return skin != null ? skin.RimReport(def) : "no figure";
        }

        // How many of the body triangles the garment for this apparel hides have no point of the garment within reach
        // (cells, at rest), of how many it hides, and the farthest.
        internal static string AutoFarHides(ThingDef def, float reach)
        {
            return skin != null ? skin.FarHides(def, reach) : null;
        }

        // The blow StrikeOf draws for the pawn now and how far through (meleetiming).
        internal static string AutoStrike(Pawn pawn, out float phase)
        {
            phase = 0f;
            float? face;
            return skin != null ? StrikeOf(pawn, out phase, out face) : null;
        }

        // Why a blow is or isn't wound up (meleetiming with M3AT_MELEE_DOWN): the landing tick foreseen, the target, the
        // guessed blow and its clip.
        internal static string AutoWindWhy(Pawn pawn)
        {
            Thing target;
            Stance_Cooldown cooldown = pawn.stances != null ? pawn.stances.curStance as Stance_Cooldown : null;
            int land = BlowLands(pawn, cooldown, out target);
            Verb v = land >= 0 ? GuessVerb(pawn, target, land) : null;
            string clip = v != null ? BlowClipOf(pawn, v, land, Low(target)) : null;
            return "land " + land + " now " + Find.TickManager.TicksGame + " target " + (target != null ? target.LabelShort : "none")
                + " verb " + (v != null ? (v.maneuver != null ? v.maneuver.defName : v.GetType().Name) + "/" + (v.EquipmentSource != null ? v.EquipmentSource.def.defName : "body") : "none")
                + " clip " + (clip ?? "none") + " job " + (pawn.CurJob != null ? pawn.CurJob.def.defName : "none")
                + " stance " + (pawn.stances != null && pawn.stances.curStance != null ? pawn.stances.curStance.GetType().Name : "none")
                + (cooldown != null ? " left " + cooldown.ticksLeft + " started " + cooldown.startedTick + " melee " + (cooldown.verb != null && cooldown.verb.IsMeleeAttack) : "")
                + " rate " + pawn.UpdateRateTicks + " every " + CheckEvery(pawn) + " delta " + AccessTools.Field(typeof(Thing), "tickDelta").GetValue(pawn)
                + " dest " + (pawn.pather != null ? pawn.pather.Destination.ToString() + (pawn.pather.Moving ? " moving" : "") : "none")
                + (meleeBlows.TryGetValue(pawn.thingIDNumber, out MeleeBlow b) ? " blow dealt " + b.dealt + " windClip " + (b.windClip ?? "none") + " windLand " + b.windLand + " shown " + b.shownTick : " no blow");
        }

        // The tick the pawn's wound-up blow is foreseen to land on, -1 none (meleetiming).
        internal static int AutoWindLand(Pawn pawn)
        {
            MeleeBlow b;
            return meleeBlows.TryGetValue(pawn.thingIDNumber, out b) && b.windClip != null ? b.windLand : -1;
        }

        // One Ease field by name, null when the pawn hasn't been drawn.
        internal static bool AutoWeaponShows(Pawn pawn)
        {
            return WeaponShows(pawn);
        }

        // The autotest's pinned hems (hempins): on or off; how many garments have them.
        internal static int AutoPins(bool on)
        {
            return skin != null ? skin.AutoPins(on) : 0;
        }

        // The autotest's talk variants: the pawn's talk started afresh, with the variant now set (TalkTestClip).
        internal static void AutoTalkAfresh(Pawn pawn)
        {
            Ease e;
            if (eases.TryGetValue(pawn.thingIDNumber, out e))
            {
                e.talkClip = null;
                e.talkPrev = null;
            }
        }

        internal static float AutoClipSeconds(string clip)
        {
            return skin != null ? skin.SecondsOf(clip) : 0f;
        }

        internal static bool AutoHas(string clip)
        {
            return skin != null && skin.Has(clip);
        }

        internal static object AutoField(Pawn pawn, string name)
        {
            Ease e;
            if (!eases.TryGetValue(pawn.thingIDNumber, out e))
            {
                return null;
            }
            FieldInfo field = typeof(Ease).GetField(name);
            return field != null ? field.GetValue(e) : null;
        }

        // A pawn drawn this much bigger or smaller than its own size (SizeOf), by id: two of different heights.
        internal static readonly Dictionary<int, float> AutoSizes = new Dictionary<int, float>();
        internal static string AutoSizeReport(Pawn pawn)
        {
            return pawn.LabelShort + " " + pawn.gender + " age " + pawn.ageTracker.AgeBiologicalYears + " size " + SizeOf(pawn).ToString("F3") + " head " + skin.HeadHeight(ShapeFor(pawn)).ToString("F3");
        }

        // Sets one of the pawn's Ease fields (making its Ease if it has none yet), to stage what it was doing before.
        internal static void AutoSetField(Pawn pawn, string name, object value)
        {
            Ease e;
            if (!eases.TryGetValue(pawn.thingIDNumber, out e))
            {
                e = new Ease();
                eases[pawn.thingIDNumber] = e;
            }
            FieldInfo field = typeof(Ease).GetField(name);
            if (field != null)
            {
                field.SetValue(e, value);
            }
        }
    }
}
#endif
