#!/bin/bash
# panel.sh NAME: screenshot, crop the parameter panel, OCR it.
cd "$(dirname "$0")"; ./shot.sh "$1" >/dev/null
ffmpeg -loglevel error -y -i "$1.png" -vf "crop=300:1700:2195:60" "$1_panel.png"
tesseract "$1_panel.png" "$1" --psm 4 >/dev/null 2>&1
