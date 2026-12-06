#!/usr/bin/env bash
# Opens Models/v2body.blend in Blender with the live pose preview (anim_scripts/preview.py): the "Pose" tab in the
# 3D view's sidebar (N). Pick a clip (walk, idle, drafted, carry, sit, lie, crawl, limp, wade, swim, tread, jump, work), tune walk.py's numbers there,
# "Write to walk.py", then ./export_model.sh for the game.
# Holsters, worn gear and the helmet on the back start hidden; ./preview_model.sh --gear shows them from the start.
set -euo pipefail

BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender
cd "$(dirname "$0")"

# Blender's output also goes to previews/preview_model.log (the last session's, overwritten on each start), so errors
# can be read after the terminal's scrollback has lost them.
mkdir -p previews
"$BLENDER" Models/v2body.blend --python anim_scripts/preview.py -- "$@" 2>&1 | tee previews/preview_model.log
