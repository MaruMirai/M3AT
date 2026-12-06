# Grip check scripts (2026-12-06)

Kept from the weapon spots work (`dev_notes/handoff_model_grips.md`). The Blender ones run after preview.py in a headless Blender:

    /home/t/Programs/blender-5.2.3-linux-x64/blender -b Models/v2body.blend --python anim_scripts/preview.py --python anim_scripts/grip_tests/<script>.py -- <WEAPONS entry> [out prefix]

- `size_check.py <entry>`: both fists' places on the slab (u, v) at the type's size, x1.4 and x0.7 (should not move).
- `depth_check.py <entry>`: each fist's place and depth against the model's middle under it, and where the model has thickness.
- `render_hands.py <entry> <out prefix>`: workbench renders of the hands and weapon from the front and side (`<prefix>_front.png`, `_side.png`).
- `palm_closeup.py <entry> <out prefix>`: x-ray close-ups of the holding hand with the palm point (red) and fist point (blue).

Plain Python, on autotest output:

- `sheet_grid.py <run dir> <out prefix> [a|b]`: contact sheets of every weapon's hold_close and drawn_close stills.
- `sheet_before_after.py <before dir> <after dir> <out.png> <still kind> <a|b> <weapons...>`.
- `arms_table.py <report.md>`: each weapon's elbows against its shoulders (the `arms:` notes), highest first.
- `spots_compare.py <report A> <report B>`: both fists' places on the art per weapon in two runs (e.g. normal and bigweapons).
