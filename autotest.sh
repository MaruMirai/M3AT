#!/bin/bash
# Runs the AutoTest scenarios (Source/AutoTest.cs) in the game, then puts the normal build back.
#   ./autotest.sh [scenario,...|all] [--stills] [--out folder] [--seed n|none]
#       (a video of each scenario by default, one .mp4 each, rendered from IsoRim's scene images a tick at a time with the
#        time frozen while each is taken, so it plays smoothly at the game's own pace however slow the capture (--fps 30,
#        the default, or 60: frames a second of game time); --screen: the game window recorded at normal speed instead;
#        --stills: paused, a tick a frame, with pictures at the scenario's Shot steps instead)
#       (--seed: IsoRim's -isorimseed (Api 72), so the quick test's world, colonists and every tick's random numbers are the
#        same each run; 1 by default, none for a new world each time)
#   ./autotest.sh shots --load <save> [--from tick] [--ticks n] [--every n] [--out folder]   (stills of a save run on, from its view)
#   ./autotest.sh perf --load <save> [--seconds s] [--rounds n] [--counts 0,5,10,20f,20s,20st] [--distance cells] [--focus k] [--capped] [--paused] [--switch frames] [--out folder]
#       (frame times with the chibi, IsoRim's figures and none; or with the chibi on that many colonists, f: fewer poses on,
#        n: a draw per face layer, as before FaceLayers.DrawStacked)
# Pictures, the probe log and report.md go to <out>/<date-time>/ (default: the game's config folder, M3AT/autotest), linked from autotest-latest.
set -e
cd "$(dirname "$0")"
which="${1:-all}"
shift || true
args=()
out=""
load=""
seed=1
stills=""
while [ $# -gt 0 ]; do
    case "$1" in
        --video) ;;   # (the default now)
        --stills) stills=1 ;;
        --screen) args+=(-m3atTestScreen) ;;
        --fps) args+=("-m3atTestTicksPerFrame=$(( 60 / $2 ))"); shift ;;
        --out) out="$2"; shift ;;
        --load) load="$2"; shift ;;
        --seed) seed="$2"; shift ;;
        --ticks) args+=("-m3atShotTicks=$2"); shift ;;
        --every) args+=("-m3atShotEvery=$2"); shift ;;
        --from) args+=("-m3atShotFrom=$2"); shift ;;
        --seconds) args+=("-m3atPerfSeconds=$2"); shift ;;
        --rounds) args+=("-m3atPerfRounds=$2"); shift ;;
        --counts) args+=("-m3atPerfCounts=$2"); shift ;;
        --switch) args+=("-m3atPerfSwitch=$2"); shift ;;
        --distance) args+=("-m3atPerfDistance=$2"); shift ;;
        --focus) args+=("-m3atPerfFocus=$2"); shift ;;
        --capped) args+=("-m3atPerfCapped=1") ;;
        --paused) args+=("-m3atPerfPaused=1") ;;
        --edgeshapes) args+=("-m3atEdgeShapes=$2"); shift ;;
        --stack) args+=("-m3atStackSize=$2"); shift ;;
    esac
    shift
done
[ -n "$out" ] && args+=("-m3atTestOut=$(realpath "$out")")
# Videos by default, to watch the animations at their own pace (stepped a tick a frame they stutter); not for the save
# runs, which take pictures of their own.
[ -z "$stills" ] && [ "$which" != shots ] && [ "$which" != perf ] && args+=(-m3atTestVideo)
# (IsoRim reads its seed from the real command line, so it stays a launch argument: -isorimseed=1 every run by default)
seed_arg=(); [ "$seed" != none ] && seed_arg=("-isorimseed=$seed")
# M3AT_* settings the game reads (LaunchEnv.cs) passed on as -M3AT_NAME=value: the game launched through Steam doesn't get
# this shell's environment. Not the ones this script reads itself.
while IFS='=' read -r name value; do
    case "$name" in M3AT_SKIP_MODS|M3AT_ADD_MODS|M3AT_MODLIST|M3AT_AUTOTEST_KEEP_DAYS) ;; *) args+=("-$name=$value") ;; esac
done < <(env | grep '^M3AT_[A-Z0-9_]*=' || true)
# One run at a time: the test build goes into the mod's own DLL and the results are read from the one Player.log,
# so a second run (another session) waits here for the first to finish. The lock is held until the script exits,
# after the trap below has put the normal build back.
lock="${XDG_STATE_HOME:-$HOME/.local/state}/m3at-autotest.lock"
mkdir -p "$(dirname "$lock")"
exec 9>"$lock"
if ! flock -n 9; then
    echo "Another autotest is running; waiting for it to finish..."
    flock 9
fi
# (9>&-: the build leaves dotnet's compiler server running, which would otherwise keep the lock open after this exits,
# and every later run would wait on it for good)
# A failed build would leave the last DLL in place and the game launched on it, its results looking like this code's.
if ! build_out=$(dotnet build Source/M3AT.csproj -p:DefineConstants=AUTOTEST -v q -nologo 9>&-); then
    echo "$build_out" | grep -E " error " | sort -u
    echo "The test build failed; not launching the game."
    exit 1
fi
echo "$build_out" | grep -E " error |Build succeeded" | sort -u
# Mods left out of test runs, as they draw over the pictures (Center Marker's marks at the map's middle, where the test
# patch is): taken out of ModsConfig.xml for the run and the file put back as it was by the trap.
skip_mods=(jia.center.marker)
# M3AT_SKIP_MODS: more packageIds (lower case, space separated) left out of this run, e.g. barb.facetexture to see the faces without the retexture.
read -r -a more_skips <<< "${M3AT_SKIP_MODS:-}"; skip_mods+=("${more_skips[@]}")
mods_config="$HOME/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Config/ModsConfig.xml"
mods_kept="${lock%.lock}.ModsConfig.xml"
mods_ran="${lock%.lock}.ModsConfig.ran"   # the run's own mod list (its <li> lines' checksum), to tell if the player saved since
mods_sum() { grep -o '<li>[^<]*</li>' "$mods_config" | md5sum; }
# The player's list put back, unless they saved another (RimSort) while the run went on: until 2026-12-11 the whole old
# file was copied back, which undid a RimSort save made during a run (or after one killed before its trap).
put_back_mods() {
    if [ -f "$mods_kept" ]; then
        if [ ! -f "$mods_ran" ] || [ "$(mods_sum)" = "$(cat "$mods_ran")" ]; then
            cp "$mods_kept" "$mods_config"
        else
            echo "ModsConfig.xml was saved during the run: left as saved (the copy from before the run not put back)."
        fi
        rm -f "$mods_kept" "$mods_ran"
    fi
}
put_back_mods   # (a run killed before its trap ran: its copy back first, if nothing was saved since)
cp "$mods_config" "$mods_kept"
# M3AT_MODLIST: the mod list a run starts from, a RimSort list's name (~/.local/share/RimSort/modlists/<name>.xml) or a
# file: w, Maru's test list, by default (2026-12-11); "current" for the game's own list as it stands. The skips and
# M3AT_ADD_MODS below are applied to it, and the player's own list is put back after.
modlist="${M3AT_MODLIST:-w}"
if [ "$modlist" != current ]; then
    modlist_file="$modlist"; [ -f "$modlist_file" ] || modlist_file="$HOME/.local/share/RimSort/modlists/$modlist.xml"
    if [ -f "$modlist_file" ]; then
        cp "$modlist_file" "$mods_config"
        echo "Mod list: $modlist_file"
    else
        echo "No mod list $modlist: the game's own list as it is."
    fi
fi
for m in "${skip_mods[@]}"; do sed -i "/<li>$m<\/li>/d" "$mods_config"; done
# The test build goes into the local copy, so the run must load that, not the Workshop one: with both installed the game
# calls the Workshop copy marumirai.m3at_steam (and M3AT Apparel's ..._steam), and a mod list set to it loaded the published
# DLL, with no autotest in it: the game came up and nothing ran (2026-12-07). Put back with the rest by the trap.
sed -i 's#<li>marumirai\.m3at_steam</li>#<li>marumirai.m3at</li>#; s#<li>marumirai\.m3atapparel_steam</li>#<li>marumirai.m3atapparel</li>#' "$mods_config"
# M3AT_ADD_MODS: mods turned on for this run only, each a packageId (lower case) or packageId=folder (a mod not in the
# Workshop or Mods/, e.g. a dependency fetched from GitHub, linked into Mods/ for the run), in load order, put just
# before this mod; the links are taken away by the trap.
mods_dir="$HOME/.local/share/Steam/steamapps/common/RimWorld/Mods"
added_links=()
read -r -a add_mods <<< "${M3AT_ADD_MODS:-}"
for m in "${add_mods[@]}"; do
    # Lower case, as the game keeps ids: one written as Maux36.Rimbody loads the mod, but ModsConfig.IsActive (which looks up
    # the lower-cased id) then says it isn't on, and M3AT's code behind that check stays off (2026-12-14: the barbell hiding).
    id="${m%%=*}"; id="${id,,}"
    if [[ "$m" == *=* ]]; then
        link="$mods_dir/m3at-test-$(basename "${m#*=}")"
        ln -sfn "$(realpath "${m#*=}")" "$link" && added_links+=("$link")
    fi
    grep -q "<li>$id</li>" "$mods_config" || sed -i "0,/<li>marumirai.m3at<\/li>/s//<li>$id<\/li>\n    <li>marumirai.m3at<\/li>/" "$mods_config"
done
mods_sum > "$mods_ran"
trap 'put_back_mods; for l in "${added_links[@]}"; do rm -f "$l"; done; dotnet build Source/M3AT.csproj -v q -nologo 9>&- | grep -E " error |Build succeeded" | sort -u' EXIT
log="$HOME/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Logs/Player.log"
# A save to load (--load) goes in the arguments file too, not on the command line, which stays the usual one (a new
# argument there has Steam ask the player to allow it, and unanswered the game started without it): the game makes the
# quick test's map first, then AutoTest loads the save and waits for it (2026-12-10).
start=(-quicktest); [ -n "$load" ] && args+=("-m3atTestLoad=$load")
# Through Steam (steam -applaunch, its own launch options added), when it is running: since the update of 2026-11-19 the
# launcher links libsteamoverlayxlib.so, a stand-in Xlib that passes calls on only once Steam's overlay has hooked it,
# so started any other way NVIDIA's driver calls through a null pointer in Vulkan's start-up. Straight otherwise.
steam_bin=$(command -v steam || true)
launch=(./RimWorld); [ -n "$steam_bin" ] && pgrep -x steam >/dev/null && launch=("$steam_bin" -applaunch 294100)
# The run's own arguments go in a file the game reads (LaunchEnv.cs, -m3atTestArgs), so the arguments Steam sees are the
# same every run: Steam asks the player to allow launch arguments it hasn't seen before, and unanswered it started the game
# without them (or with the last allowed), so each new scenario list or M3AT_ setting stalled the run.
args_file="$HOME/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Config/M3AT/autotest_args.txt"
mkdir -p "$(dirname "$args_file")"
printf '%s\n' "-m3atTest=$which" "${args[@]}" -m3atTestQuit > "$args_file"
launched=$(date +%s)
(cd ~/.local/share/Steam/steamapps/common/RimWorld && timeout 1800 "${launch[@]}" "${start[@]}" "${seed_arg[@]}" -m3atTestArgs >/dev/null 2>&1) || true
# The launcher can hand the game on to another process and return at once (Waylith's Vulkan fallback relaunch), which
# would put the normal build back while the game still loads mods, so the test never runs: wait for the game itself.
# Since the 2026-11-19 update the game's process shows no arguments, so it is known by the pid its Player.log names, once a
# log of this run's (written since the launch, its command line with -m3atTest=) is there; a relaunch writes a new one.
gamepid() {
    [ "$(stat -c %Y "$log" 2>/dev/null || echo 0)" -ge "$launched" ] || return 1
    head -12 "$log" | grep -aq -- "-m3atTest" || return 1
    head -12 "$log" | sed -n 's/^Process: *pid \([0-9]*\).*/\1/p'
}
# Pictures of the game window the game asks for (AutoTest.SnapWindow: <config>/M3AT/snap/<name>.req holding the picture's
# path), taken here as ffmpeg can't run inside Steam's container.
snap_dir="$HOME/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Config/M3AT/snap"
rm -f "$snap_dir"/*.req 2>/dev/null
snaps() {
    for req in "$snap_dir"/*.req; do
        [ -e "$req" ] || continue
        id=$(xdotool search --name '^RimWorld by Ludeon Studios$' | head -1)
        [ -n "$id" ] && ffmpeg -loglevel error -y -f x11grab -window_id "$id" -i :0 -frames:v 1 "$(cat "$req")" </dev/null
        rm -f "$req"
    done
}
gone=0
for _ in $(seq 1 1800); do
    snaps
    pid=$(gamepid || true)
    if [ -n "$pid" ]; then
        # (Over only once the pid the log names has stayed gone a while: a process can write it and hand on to another,
        # whose own log comes after.)
        if kill -0 "$pid" 2>/dev/null; then gone=0; else gone=$((gone + 1)); [ "$gone" -ge 15 ] && break; fi
    elif ! pgrep -f -- "^[^ ]*RimWorld[^ ]* .*-m3atTest" >/dev/null && [ $(( $(date +%s) - launched )) -gt 60 ]; then
        break   # no log of this run's within a minute, and no game: it never started
    fi
    sleep 1
done
# A log older than the launch is the last run's: the game never started (Steam busy, a prompt unanswered), and reading it
# reported that run's results as this one's (2026-12-07). Say so and stop.
if [ "$(stat -c %Y "$log" 2>/dev/null || echo 0)" -lt "$launched" ]; then
    echo "The game never started (no new Player.log since the launch): is Steam showing a prompt, or still running the game?"
    exit 1
fi
# Raw frames the game wrote because ffmpeg can't run inside Steam's container (name.mp4.<w>x<h>@<fps>.rgba): encoded here.
done_dir=$(grep -a "\[AutoTest\] done: " "$log" | tail -1 | sed 's/^.*\[AutoTest\] done: //; s#/report.md$##')
if [ -n "$done_dir" ]; then
    for raw in "$done_dir"/*.rgba; do
        [ -e "$raw" ] || continue
        base="${raw%.rgba}"; mp4="${base%.*}"; spec="${base##*.mp4.}"
        ffmpeg -loglevel error -y -f rawvideo -pix_fmt rgba -s "${spec%@*}" -r "${spec#*@}" -i "$raw" -vf vflip -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p "$mp4" && rm -f "$raw"
    done
fi
grep -a "\[AutoTest\]" "$log" | sed 's/^.*\[AutoTest\] //'
# The newest run's folder linked at the repository's root as autotest-latest (git-ignored), so its videos and pictures
# can be opened from links to files in the workspace; only for a run in the default folder, as a run with --out (another
# session's, into its own scratch folder) re-pointed it away from the run being looked at.
done_dir=$(grep -a "\[AutoTest\] done: " "$log" | tail -1 | sed 's/^.*\[AutoTest\] done: //; s#/report.md$##')
[ -z "$out" ] && [ -n "$done_dir" ] && [ -d "$done_dir" ] && ln -sfn "$done_dir" autotest-latest || true
# autotest-latest is re-pointed by every run, so a clip being looked at went with the next one. Every run is also linked
# under autotest-runs/<date-time>, and each scenario it ran under autotest-by-scenario/<scenario> (its newest run), so a
# run of other scenarios leaves those alone.
if [ -z "$out" ] && [ -n "$done_dir" ] && [ -d "$done_dir" ]; then
    mkdir -p autotest-runs autotest-by-scenario
    ln -sfn "$done_dir" "autotest-runs/$(basename "$done_dir")"
    if [ "$which" != all ]; then
        IFS=',' read -ra ran <<< "$which"
        for s in "${ran[@]}"; do ln -sfn "$done_dir" "autotest-by-scenario/$s"; done
    fi
fi
# Old runs pruned (2026-12-09: a month of runs had filled /home, 200 GB, mostly full-size stills): a run in the default
# folder older than M3AT_AUTOTEST_KEEP_DAYS (7) is deleted, unless a file named keep is in it or autotest-by-scenario
# points to it (each scenario's newest run stays however old). Links left pointing at nothing are taken away.
runs_dir="$HOME/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Config/M3AT/autotest"
if [ -z "$out" ] && [ -d "$runs_dir" ]; then
    declare -A held=()
    for l in autotest-by-scenario/*; do [ -L "$l" ] && held["$(readlink "$l")"]=1; done
    [ -L autotest-latest ] && held["$(readlink autotest-latest)"]=1
    while IFS= read -r -d '' run; do
        [ -e "$run/keep" ] || [ -n "${held[$run]:-}" ] || rm -rf -- "$run"
    done < <(find "$runs_dir" -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime +"${M3AT_AUTOTEST_KEEP_DAYS:-7}" -print0)
    find autotest-runs autotest-by-scenario -maxdepth 1 -xtype l -delete 2>/dev/null || true
fi
