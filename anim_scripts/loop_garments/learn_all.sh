#!/bin/sh
# Re-learns loops.json from the belly-cut garments (Maru's approved level shirt hem and the re-cut tops), on the rig they
# were made on. Run from the repository's root.
B=/home/t/Programs/blender-5.2.3-linux-x64/blender
R=Models/unused/bellycut_body/pawnHumanRig.blend
G=Models/unused/bellycut_body/garments
L=anim_scripts/loop_garments/loops.json
learn() { "$B" -b "$R" --python anim_scripts/loop_garments/learn_loops.py -- "$L" "$@" 2>&1 | grep -E "^LOOP|^  as|Error|Traceback"; }
learn "$G/BasicShirt.glb" neck_crew=top hem_level=bottom sleeve_short=side
learn "$G/Jacket.glb" sleeve_long=side   # its neck_jacket was dropped 2026-12-03: the coats use neck_collar
learn "$G/Pants.glb" trouser_waist=top ankle=side
learn "$G/Tanktop.glb" tank_neck=top tank_armhole=side
learn "$G/CropTop.glb" crop_neck=top crop_hem=bottom crop_armhole=side
# The coats' hip edge (the skirt hangs from it): the -Jacket group's bottom edge, low over the buttocks at the back. The
# shirt's level hem crosses the small of the back in its hollow, and a skirt hung from there creases over the buttocks.
# Learnt on the V2 body from make_from_groups.py's Jacket (blender -b Models/v2body.blend --python
# anim_scripts/make_from_groups.py -- Models/unused/v2_group_garments Jacket).
"$B" -b Models/v2body.blend --python anim_scripts/loop_garments/learn_loops.py -- "$L" Models/unused/v2_group_garments/Jacket.glb coat_hip=bottom 2>&1 | grep -E "^LOOP|Error|Traceback"
# The dress tops (Maru's, Models/bases/skirts/, out of the pre-belly-cut body's vneckdress.blend and sleevelessdress.blend;
# learnt on the belly-cut rig, whose spine is the same) and the skirts' waist ring, from the skirt master itself, so a
# dress top cut on it meets the skirt's ring on one curve.
learn Models/bases/skirts/dresstop.glb neck_v=top sleeve_dress=side
learn Models/bases/skirts/dresstop_sleeveless.glb neck_sleeveless=top armhole_dress=side
learn Models/bases/skirts/skirt.glb skirt_waist=top
# The rest of the body-faced garments (2026-12-01), from the belly-cut archive too. A hem another garment already has
# (the shirt's hem, the jacket's sleeves, the trousers' waist and ankles) is that garment's loop, not learnt again.
learn "$G/CollarShirt.glb" neck_collar=top
learn "$G/FlakVest.glb" vest_neck=top vest_hem=bottom vest_armhole=side
learn "$G/Corset.glb" corset_top=top
learn "$G/Shorts.glb" shorts_leg=side
learn "$G/ShortShorts.glb" short_shorts_leg=side
learn "$G/Underwear.glb" underwear_leg=side
learn "$G/KidRomper.glb" neck_romper=top
learn "$G/Tights.glb" tights_waist=top
learn "$G/Stockings.glb" stocking_top=side
learn "$G/Boots.glb" boot_top=side
learn "$G/Gloves.glb" glove_wrist=side
learn "$G/Bra.glb" bra_neck=top bra_band=bottom bra_armhole=side
learn "$G/Chestwrap.glb" wrap_top=top wrap_bottom=bottom
learn "$G/Leotard.glb" leotard_neck=top leotard_armhole=side_high leotard_leg=side_low
