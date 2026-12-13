#!/bin/bash
# reload_a.sh: editor -> Back to model selection -> Don't Save -> open sample A again.
cd "$(dirname "$0")"
./click.sh 28 24; sleep 1.5; ./click.sh 104 258; sleep 2.5
./click.sh 1244 981; sleep 5
./click.sh 134 570; sleep 12
./scroll.sh 2330 900 -300; ./getval.sh 2430 146
