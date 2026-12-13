"""ocrbox.py SHOT.png X Y: read the number box at window coords X Y. The crop takes the box's text
only (22 px tall, from the box's left edge: long labels reached into a wider crop), and blue pixels (the slider knob, which sits under the box at high values and
read as a minus sign) are whitened first."""
import sys, subprocess
import numpy as np
from PIL import Image
x, y = int(sys.argv[2]), int(sys.argv[3])
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(int)[y - 12:y + 10, x - 34:x + 45].copy()
a[(a[..., 2] - a[..., 0]) > 30] = 255
im = Image.fromarray(a.astype(np.uint8)); im = im.resize((im.width * 3, im.height * 3), Image.LANCZOS)
out = sys.argv[1].replace(".png", "_box.png"); im.save(out)
print(subprocess.run(["tesseract", out, "-", "--psm", "7", "-c", "tessedit_char_whitelist=-0123456789."],
                     capture_output=True, text=True).stdout.replace(" ", "").strip())
