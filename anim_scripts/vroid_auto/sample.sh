#!/bin/bash
# sample.sh LETTER: from the editor, back to the home screen (Don't Save if asked), open AvatarSample_LETTER
# (it may download first), wait for the editor, screenshot it, export sample_LETTER.vrm.
cd "$(dirname "$0")"; L=$1
OUT=/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports
SH=/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/sample_shots; mkdir -p $SH
ocr() { ./shot.sh _w >/dev/null; tesseract _w.png - --psm 11 2>/dev/null; }
# already on the home screen (a retry)? then the menu clicks would land on "Create New": skip them
if ! ocr | grep -q "Sample Models"; then
  ./click.sh 28 24; sleep 1.5; ./click.sh 104 258; sleep 2.5
fi
if ocr | grep -q "Unsaved"; then ./click.sh 1244 981; sleep 4; fi
ok=0; for i in 1 2 3 4 5; do ocr | grep -q "Sample Models" && { ok=1; break; }; sleep 2; done
[ $ok = 1 ] || { echo "not on the home screen"; exit 1; }
i=$(( $(printf '%d' "'$L") - 65 )); XS=(67 183 298 414 529 645 760 876 991 1107); YS=(285 430 573)
TX=$(( ${XS[$((i % 10))]} * 2 )); TY=$(( ${YS[$((i / 10))]} * 2 ))
./click.sh $TX $TY
# the first click on a sample not yet downloaded only downloads it: click again while still on the home screen
ok=0; for t in $(seq 1 60); do sleep 5; ./shot.sh _w >/dev/null
  python3 rows.py _w.png | grep -q "Eye Size" && { ok=1; break; }
  if [ $((t % 6)) = 0 ] && tesseract _w.png - --psm 11 2>/dev/null | grep -q "Sample Models"; then ./click.sh $TX $TY; fi; done
[ $ok = 1 ] || { echo "editor did not open for $L"; ./shot.sh $SH/fail_$L >/dev/null; exit 1; }
sleep 10; ./shot.sh $SH/sample_$L >/dev/null; rm -f $SH/sample_$L.png
./export.sh sample_$L || exit 1
mkdir -p $OUT/sample_values; python3 values.py $OUT/sample_values/$L.tsv
