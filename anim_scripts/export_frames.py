# Exports the walk cycle as one posed OBJ per frame (plus a standing pose) for the game.
#   blender -b Models/v2body.blend --python anim_scripts/export_frames.py -- "M3AT: Maru's 3D Animated Toons/Models/chibi" [garment .glb files or folders] [--fit]
# Garments in Models/garments/*.glb are always brought in (import_garments), as well as any named.
# Writes walk_00.obj .. walk_23.obj, run1_00.obj .. run6_23.obj (walk.RUN blended in by sixths: run6 is the full run),
# idle.obj, <folder>.mtl and clip.txt into that folder, and for each of them a face_*.obj (face_idle.obj, face_walk_00.obj,
# ...): the front of the head as posed in that frame, with texture coordinates for the game's face layers (FaceLayers.cs).
#
# IsoRim's model space: one unit = one map cell, +Y up, the figure facing -Z in the file (north once IsoRim flips z).
# Blender's model faces -Y with +Z up, so (x, y, z) -> (-x, z, y): a half turn as well as the axis swap. IsoRim's loader
# mirrors z and takes its face normals from the winding, so the triangles are written in reverse order to come out facing out.
import bpy, fnmatch, hashlib, json, math, numpy, os, shutil, sys, tempfile, time
from mathutils import Euler, Matrix, Quaternion, Vector, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk

FIGURE_HEIGHT = 1.25   # top of IsoRim's person_head.obj, cells (its People.FigureHeight, 1.12, falls short of its own head)
MATERIAL = 'stuff_skin'   # "stuff..." faces take the colour IsoRim is given when drawing (the skin colour)
RUN_LEVELS = 6   # steps from the walk to the run, so the game can ease between them
WORK_FRAMES = 24   # frames a work stroke is baked with (the blow is a seventh of it, so a few frames of its own)

# The face. The game draws Facial Animation's face layers (eyes, lids, brows, mouth) on the front of the head, each
# layer's south texture projected straight from the front. The projection is made once, in the standing pose and in the
# head bone's own frame, and kept with the vertices, so the face turns and bobs with the head in every frame.
FACE_GROUP = 'face'      # a vertex group on the body that picks the face by hand; without one, the head's front is used
HAIRLINE = 'Hairline'   # a curve on the head (anim_scripts/make_hairline.py): the line the hair's walls hang from, skin.txt's hairline line
SCALP_GROUP = 'Scalp'    # a vertex group on the body: the scalp drawn in the hair colour (any weight counts); without one, the game's own hairline
FACE_FACING = 0.05       # least share of a triangle's normal that points forward to count as the front of the head
FACE_SPAN = 3.0         # the face texture's width and height, in head heights (IsoRim's own head: 2.9)
FACE_EYES = 0.31         # the eye line's height above the chin, in head heights
EYE_V = 1 - 70.6 / 128   # where the eyes are in Facial Animation's textures (pixel row 70.6 of 128), v from the bottom
FACE_LIFT = 0.002        # cells the face stands off the head, along the normals
# The face frame pinned: the Head object's custom properties "face_chin" and "face_top" (the rig's units, in the head
# bone's frame, standing pose: what find_face would measure as the lowest and highest head vertex) are used in place of
# the measured ones, so a new head mesh keeps Facial Animation's layers, the flat beards and the face's middle where they
# were (the noneck head of 2026-12-05 carries the old head's). skin.txt's faceframe line gives the game the pinned less
# the measured, in cells, for the flat beards (HairBuilder.FlatFace measures the chin and top itself).
FACE_CHIN_PROP, FACE_TOP_PROP = 'face_chin', 'face_top'
# Likewise "figure_top" (the rig's units, standing pose): the figure's top that FIGURE_HEIGHT scales to, so a new head with
# its crown a little higher or lower doesn't resize the whole figure (and every garment, clip and hair with it).
FIGURE_TOP_PROP = 'figure_top'

# Body types and garments. The body is walk.BODY_PARTS, joined into one mesh if it is split into parts. Its shape keys
# (Male, Female, Thin, Fat, Hulk: the game's body type names; Shrinkhead, a smaller head) are written as moves of the vertices they change, and the skeleton is moved with them: each joint is
# tied to the body vertices nearest it, so a key moves it as it moves the flesh round it. Every other mesh on the rig is
# a garment. Its keys are fitted from the body: each garment vertex follows the body surface under it, unless the garment
# has its own key of that name with something in it (a hand fix).
JOINT_NEAREST = 16       # body vertices each joint is tied to
# Which apparel each garment is drawn for. A garment named X is drawn for the apparel Apparel_X, one named after a mod's
# prefix (DEF_PREFIXES) as CE_X for that mod's CE_Apparel_X, and one with Apparel_ in its name for the apparel of that very
# name; this goes for a mesh, a .glb's file name and a dashed vertex group alike. Its custom property "defs" (defNames,
# comma separated) names others instead, such as a variant of the same shape. A garment listed here (or given custom
# properties "layer" and "groups", comma separated) also stands in for any apparel with no garment of its own that is
# worn on that layer (or one of those, space separated) and covers one of those body part groups.
GARMENTS = {'BasicShirt': ('OnSkin', 'Torso'), 'Pants': ('OnSkin', 'Legs')}
DEF_PREFIXES = ('CE_',)   # Combat Extended's

def default_defs(name):
    """The defName of the apparel a garment of this name is drawn for, with no "defs" property to say otherwise."""
    if 'Apparel_' in name:
        return name
    for prefix in DEF_PREFIXES:
        if name.startswith(prefix):
            return prefix + 'Apparel_' + name[len(prefix):]
    return 'Apparel_' + name

# Custom properties for garments kept here rather than on the object in the .blend (an object's own win).
GARMENT_PROPS = {
    # The three sealed armour families, each with its helmet, also drawn for their variants (by the game's own parent defs):
    # recon for the prestige recon, cataphract for the prestige cataphract. The marine family's variants have garments of
    # their own: the prestige marine armour (prestige_paint.py) and the grenadier armour, with a launcher over its shoulder
    # (make_grenadier.py); so do the phoenix armour, a cataphract base with a flamebolt launcher (make_grenadier.py
    # --phoenix), the locust armour, a recon base, with boosters on its boots (make_locust.py), and Biotech's mechlord
    # suit, a recon base with fins, blades and a core (make_mechlord.py). Marine armour's helmet also stands in for
    # Odyssey's vacsuit helmet (its suit has a garment of its own, make_from_groups.py's WHOLE).
    'PowerArmor': {'hide_body': True, 'sole': True, 'pads': True, 'hard': True, 'solid_parts': 'marine_backpack',
                   'defs': 'Apparel_PowerArmor'},
    # The grenadier armour (make_grenadier.py): the marine armour with a launcher tube over the left shoulder, weighted as
    # one piece to the chest in the file.
    'ArmorMarineGrenadier': {'hide_body': True, 'sole': True, 'pads': True, 'hard': True, 'part_weights': True, 'solid_parts': 'marine_backpack'},
    # Prestige marine armour: the marine armour's mesh with gold scrollwork painted on (prestige_paint.py), its own file.
    'PowerArmorPrestige': {'hide_body': True, 'sole': True, 'pads': True, 'hard': True, 'solid_parts': 'marine_backpack',
                           'defs': 'Apparel_ArmorMarinePrestige'},
    # The vacsuit helmet has a garment of its own (VacsuitHelmet), so this is the marine helmet's only.
    'PowerArmorHelmet': {'hard': True, 'defs': 'Apparel_PowerArmorHelmet'},
    'ArmorRecon': {'hide_body': True, 'sole': True, 'hard': True, 'solid_parts': 'recon_backpack',
                   'defs': 'Apparel_ArmorRecon'},
    # Prestige recon armour: the recon armour's mesh with gold scrollwork painted on (prestige_paint.py), its own file.
    'ArmorReconPrestige': {'hide_body': True, 'sole': True, 'hard': True, 'solid_parts': 'recon_backpack',
                           'defs': 'Apparel_ArmorReconPrestige'},
    # The locust armour (make_locust.py): the recon armour with a booster on the outside of each boot, weighted whole to
    # its shin in the file.
    'ArmorLocust': {'hide_body': True, 'sole': True, 'hard': True, 'part_weights': True, 'solid_parts': 'recon_backpack'},
    # The mechlord suit (make_mechlord.py): the recon armour with a fin up from each shoulder, a blade from each side of
    # the waist, a core on the belly and a disc on the back, each weighted as one piece in the file.
    'MechlordSuit': {'hide_body': True, 'sole': True, 'hard': True, 'part_weights': True, 'solid_parts': 'recon_backpack'},
    # The recon helmet has a glass visor (VISOR), so the head is not hidden whole: the face shows through it.
    'ArmorHelmetRecon': {'hard': True, 'hide_hair': True, 'hide_face': False},
    # Biotech's mechanitor helmets, children of the recon helmet in the game (make_mech_helmets.py): the recon helmet with
    # a signal fin over each ear (the mechcommander's) or a ribbed fan behind the head and a chevron on the brow (the
    # mechlord's), its visor kept.
    'ArmorHelmetMechCommander': {'hard': True, 'hide_hair': True, 'hide_face': False},
    'ArmorHelmetMechlordHelmet': {'hard': True, 'hide_hair': True, 'hide_face': False},
    'ArmorCataphract': {'hide_body': True, 'sole': True, 'pads': True, 'hard': True, 'solid_parts': 'cataphract_backpack',
                        'defs': 'Apparel_ArmorCataphract'},
    # Prestige cataphract armour: the cataphract armour's mesh with gold scrollwork painted on (prestige_paint.py).
    'ArmorCataphractPrestige': {'hide_body': True, 'sole': True, 'pads': True, 'hard': True, 'solid_parts': 'cataphract_backpack',
                                'defs': 'Apparel_ArmorCataphractPrestige'},
    # The phoenix armour (make_grenadier.py --phoenix): the cataphract armour with a flamebolt launcher behind the left
    # shoulder, weighted as one piece to the chest in the file.
    'ArmorCataphractPhoenix': {'hide_body': True, 'sole': True, 'pads': True, 'hard': True, 'part_weights': True, 'solid_parts': 'cataphract_backpack'},
    'ArmorHelmetCataphract': {'hide_head': True, 'hard': True},
    # The prestige helmets (make_prestige_helmets.py): the plain ones with gold added after the game's sprites, a crest
    # across the marine's, wings on the recon's, the cataphract's face gilded with a fin on top. Each is drawn for the
    # apparel of its own name.
    'ArmorMarineHelmetPrestige': {'hard': True},
    'ArmorHelmetReconPrestige': {'hard': True, 'hide_hair': True, 'hide_face': False},
    'ArmorHelmetCataphractPrestige': {'hide_head': True, 'hard': True},
    'PlateArmor': {'hide_body': True, 'hard': True},
    # Odyssey's vacsuit, gloves and boots included (make_from_groups.py's WHOLE), so it hides the body whole; soft, so it takes the keys.
    'Vacsuit': {'hide_body': True},
    'CE_PlateHelmet': {'hide_hair': 'tuck'},
}
# The frame a suit of armour gives its wearer: the body's Armoured key (make_armoured.py) at this amount on whoever wears
# it, written as the garment's wearer_key line (WalkFigures.WornKeysOf), so another mod's armour can say the same in its
# own file. The recon armour and its family a little, the plate and marine armour half, the cataphract all. The body under
# such armour is never seen, so the key is the suit's volume; hard armour is fitted to it from the body (HARD_FITTED).
ARMOURED_FRAME = {
    'ArmorRecon': 0.25, 'ArmorReconPrestige': 0.25, 'ArmorLocust': 0.25, 'MechlordSuit': 0.25,
    'PlateArmor': 0.5,
    'PowerArmor': 0.5, 'PowerArmorPrestige': 0.5, 'ArmorMarineGrenadier': 0.5,
    'ArmorCataphract': 1.0, 'ArmorCataphractPrestige': 1.0, 'ArmorCataphractPhoenix': 1.0,
}
for _name, _amount in ARMOURED_FRAME.items():
    GARMENT_PROPS[_name]['wearer_key'] = 'Armoured %g' % _amount
# The hats anim_scripts/make_hats.py makes: on the head bone, keeping their shape, the hair cut at their rim.
for _hat in ('SimpleHelmet', 'AdvancedHelmet', 'Tuque', 'CowboyHat', 'BowlerHat', 'HatHood', 'TribalHeaddress', 'PsychicFoilHelmet',
             'Beret', 'HatTop', 'HatLadies', 'AuthorityCap', 'Flophat', 'Headwrap', 'Shadecone', 'Slicecap', 'Tailcap'):
    GARMENT_PROPS[_hat] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': 'tuck'}
# The slicecap covers only a slice of the scalp, standing off it, so the body triangles it would hide left the inside
# of the head showing past its edge: it hides none ('hides' False: no hide lines). Nor does it tuck the hair, which cut
# it where the cap isn't and showed the scalp round it: the hair stays whole and the game pushes the cap out past the
# style worn ('over_hair', an over_hair line; Source/HatOverHair.cs).
GARMENT_PROPS['Slicecap'].update({'hides': False, 'hide_hair': False, 'over_hair': True})
# The hood's cowl hangs to the shoulders, which a whole hat on the head bone would sink into as the head bows, so it takes
# the body's weights: the head's over the head, the neck's and chest's round the neck.
# The hair is squashed inside it ('squash', Source/HairUnderGlass.cs), so the fringe shows in its face and long hair below.
GARMENT_PROPS['HatHood'] = {'hide_hair': 'squash'}
# The headwrap is wound over all the hair, so the hair is left off under it rather than tucked.
GARMENT_PROPS['Headwrap'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': True}
# The crowns: the crown and the stellic crown are closed over the top, so the hair is tucked under them as under a hat;
# the coronet is an open band stood off the head over the hair, which it leaves on.
GARMENT_PROPS['Crown'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': 'tuck'}
GARMENT_PROPS['CrownStellic'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': 'tuck'}
GARMENT_PROPS['Coronet'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False}
# The torture crown is an open spiked band stood off the head over the hair, as the coronet.
GARMENT_PROPS['TortureCrown'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False}
# The eltex helmet and skullcap (Royalty's psychic headgear) are cut in arches over the eyes and stop above them, so the
# face layers stay; the hair is tucked under them as under a hat (it shows through the skullcap's cut-outs).
for _hat in ('PsyfocusHelmet', 'EltexSkullcap'):
    GARMENT_PROPS[_hat] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': 'tuck', 'hide_face': False}
# The gunlink (make_hats.py) is a unit over the right ear with an arm round to the eye: it leaves the hair and the face on.
GARMENT_PROPS['Gunlink'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False}
# So is the airwire headset (make_hats.py): a unit over the right ear, an antenna up from it and a boom round the temple.
GARMENT_PROPS['AirwireHeadset'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False}
# And Biotech's other two headsets (make_hats.py): the array headset, a visor over the eyes with an antenna up from each
# end, which stands in front of the face rather than leaving it off, and the integrator headset, a bar over the right of
# the crown down to the ear and a boom round the jaw to a microphone.
for _set in ('ArrayHeadset', 'IntegratorHeadset'):
    GARMENT_PROPS[_set] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False}
# Combat Extended's night vision monocular and goggles (make_hats.py): a head strap and one over the crown, over the hair,
# and tubes standing in front of the eyes, so the hair and the face stay.
for _set in ('CE_SimpleNightVision', 'CE_AdvancedNightVision'):
    GARMENT_PROPS[_set] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False}
# The masks and the veil make_hats.py makes ride the head as the hats do, but the hair and the face stay: the mesh is over
# the mouth and nose and the eyes show (through the war mask's eye holes). They take the Nose_Pig key from the body (as a
# hard garment's keys are otherwise only its bones' moves), so the muzzle pushes the mask out as it does the face.
# So do the visage mask (a rigid shield over the face with eye holes) and the gas mask (its lenses glass, VISOR, so the
# eyes show behind them), and Anomaly's ritual mask (a skull's face with fangs, scowling eye sockets and a nose hole).
for _mask in ('WarMask', 'WarVeil', 'ClothMask', 'Blindfold', 'VisageMask', 'GasMask', 'CultistMask'):
    GARMENT_PROPS[_mask] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False, 'fit': 'nose_pig'}
# Combat Extended's gas mask is drawn as the gas mask, and its improvised gas mask (a cloth over the mouth and nose) as
# the cloth mask.
GARMENT_PROPS['GasMask']['defs'] = 'Apparel_GasMask, CE_Apparel_GasMask'
GARMENT_PROPS['ClothMask']['defs'] = 'Apparel_ClothMask, CE_Apparel_ImprovGasMask'
# The broadwrap (make_hats.py) is a cloth over the head, the neck and the shoulders with an opening for the face: as the
# hood's cowl, it takes the body's weights, so it bends at the neck and lies on the shoulders, and it leaves the hair off
# under it (none of it shows round the face in the game's sprite) but the face on.
GARMENT_PROPS['Broadwrap'] = {'hide_hair': True, 'hide_face': False}
# Anomaly's ceremonial hood (make_hats.py) is the broadwrap's cloth drawn up into a point and open down the front, with a
# dark mask in the opening whose eye sockets the pawn's eyes look out of: soft, as the broadwrap, the hair left off.
GARMENT_PROPS['CeremonialCultistMask'] = {'hide_hair': True, 'hide_face': False, 'head_parts': 0.9}   # its mask whole on the head
# The burka (make_duster.py --burka) has the broadwrap's cloth joined on as its head piece, closed but for a slit over the
# eyes: the hair left off, the face on, so the eyes look out of the slit (the rest of the face is behind the cloth).
GARMENT_PROPS['Burka'] = {'hide_hair': True, 'hide_face': False}
# The slave collar (make_hats.py) is a band round the neck: it takes the body's weights rather than riding a bone, so it
# bends with the neck and the body keys fatten it with the neck, and it leaves the hair and the face on.
GARMENT_PROPS['Collar'] = {'hide_hair': False, 'hide_face': False}
# The scarf (make_hats.py): built and weighted as the collar. The game has no scarf, so it stands in for other mods' (by
# name only, StandIns.cs's NoStandIn and NameAlike) on whatever layer they are worn (its layer line names them all); its
# palette is pale, so always tinted, as a mod's scarf may be neither made of stuff nor dyed.
GARMENT_PROPS['Scarf'] = {'hide_hair': False, 'hide_face': False, 'tint': True}
GARMENTS['Scarf'] = ('Overhead OnSkin Middle Shell', 'Neck')
# Goggles (make_hats.py): two cups over the eyes, their lenses glass (VISOR), on a strap over the hair. The game has
# none, so they stand in for other mods' named goggles (StandIns.cs's NoStandIn and NameAlike), worn over the eyes.
GARMENT_PROPS['Goggles'] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False, 'tint': False}
GARMENTS['Goggles'] = ('EyeCover Overhead', 'Eyes')
# Glasses and sunglasses (make_hats.py): a frame round two lenses, glass (VISOR) for the glasses so the eyes show,
# dark for the sunglasses; arms back over the ears. The game has none: they stand in for other mods' named so (Ratkin's,
# Kiiro's, Milira's, Wolfein's), as the goggles do. Coloured, never tinted.
for _specs in ('Glasses', 'Sunglasses'):
    GARMENT_PROPS[_specs] = {'bone': walk.HEAD, 'hard': True, 'hide_hair': False, 'hide_face': False, 'tint': False}
    GARMENTS[_specs] = ('EyeCover Overhead', 'Eyes')
# A hairband, a ribbon (the hairband with a bow) and a maid's headdress (the hairband with a frill), for other mods' (the
# race mods' many bows and hairbands, drawn as a tuque before): laid on the bare head and pushed out past the hair worn
# in the game, which they leave whole, as the slicecap is ('over_hair'), hiding nothing. In the apparel's colour.
for _band in ('Hairband', 'Ribbon', 'MaidHeaddress'):
    GARMENT_PROPS[_band] = {'bone': walk.HEAD, 'hard': True, 'hides': False, 'hide_hair': False, 'hide_face': False,
                            'over_hair': True}
    GARMENTS[_band] = ('Overhead', 'UpperHead')
# Never tinted, as GrimWorld gives its goggles and gorgets an olive colour that buried the gorgets' steel and brass
# against its fatigues. The gorget (make_hats.py): a crescent at the throat on a chain round the neck, taking the body's weights as the collar
# does; let out over coats and armour (SkinnedFigure.LetOutDefs) and in no clearance (Holsters.cs's NoClearanceDefs).
# GrimWorld's are on its Belt layer, which never takes a stand-in, so they are drawn by stands_for (below); the layer
# line is what the gorget goes over as (LetOut.cs's FromLines).
GARMENT_PROPS['Gorget'] = {'hide_hair': False, 'hide_face': False, 'tint': False}
GARMENTS['Gorget'] = ('Belt', 'Neck')
# Combat Extended's packs and tactical vest also stand in for other mods' packs and webbing without CE loaded, when no
# def of theirs is there to describe them (StandIns.cs's AsWhatItIs matches any pack as on the Backpack layer, webbing
# as on the Webbing layer over the Torso); without CE's defs the plain pack wins a tie (GENERIC).
GARMENTS['CE_Backpack'] = ('Backpack', 'Shoulders')
GARMENTS['CE_TribalBackpack'] = ('Backpack', 'Shoulders')
GARMENTS['CE_RadioPack'] = ('Backpack', 'Shoulders')
GARMENTS['CE_TacVest'] = ('Webbing', 'Torso')
# GrimWorld 40,000's shoulder pads (its GW_Shoulder layer, over its power armour): make_pauldrons_from.py's pads (Maru's
# own, mirrored), each one piece on its shoulder and upper arm (part_weights), stand in for anything worn only on a
# shoulder layer (StandIns.cs's AsWhatItIs matches it as on the Shoulder layer over the Shoulders). PauldronsBig, the pad's
# Big key, is no stand-in itself (no layer line, no def of its own): its marine_of line has it drawn in Pauldrons' place on
# a pawn in Space Marine armour (WalkFigures.MarinePads), whose shoulders are bulked up.
# The marine and cataphract armour and their variants (their 'pads' property) are drawn with the Pauldrons too, without
# GrimWorld (WalkFigures.ArmourPads), in the armour's colour.
GARMENTS['Pauldrons'] = ('Shoulder', 'Shoulders')
# Gloves, socks, boots and sandals (make_from_groups.py's cut garments) and the shoes stand in for apparel worn on the hands or
# feet: the shoes for any footwear, boots, sandals and socks only for apparel named so (StandIns.cs's NoStandIn). The shoes
# drawn with legwear are left off once other footwear is drawn (WalkFigures.WornGarmentsNow), and take the apparel's colour
# when drawn for footwear (WalkFigures.DrawGarments).
GARMENTS['Gloves'] = ('OnSkin', 'Hands')
GARMENTS['Socks'] = ('OnSkin', 'Feet')
GARMENTS['Boots'] = ('Middle', 'Feet')
GARMENTS['Sandals'] = ('Middle', 'Feet')
GARMENTS['Shoes'] = ('Middle', 'Feet')
# The sandals' straps are narrower than the body's faces under them, so they hide none of the foot (a hidden face beside a
# strap would be a hole).
GARMENT_PROPS['Sandals'] = {'hides': False}
# The parka's quilting stands 0.04-0.07 cells off the trunk (make_parka.py's OFFSET and PUFF), past HIDE_REACH, so most
# of the skin under it was drawn, and a Hulk's trunk, grown under it, came through it as the figure moved: 'hide_reach'
# (cells) is how near the garment must be for hidden_under, the line out from the skin still keeping the cuffs and
# collar's openings.
GARMENT_PROPS['Parka'] = {'hide_reach': 0.1}
# Its sleeves (pieces of their own) take the body's weights, the barrel keeping its own: body_weight_pieces().
GARMENT_PROPS['Parka']['body_weight_pieces'] = True
# Its collar takes a share of the head: collar_head().
GARMENT_PROPS['Parka']['collar_head'] = 0.5
GARMENT_PROPS['Pauldrons'] = {'hard': True, 'part_weights': True}
GARMENT_PROPS['PauldronsBig'] = {'hard': True, 'part_weights': True, 'marine_of': 'Pauldrons'}
# The Furskin gene's tufts (anim_scripts/make_fur_edges.py): drawn for the gene, not for apparel (its def is no apparel's, and
# SkinnedFigure.FurPiece finds it by that name). "fur": the body stays whole under it, as its skin is the undercoat, and
# it is written with the normals of the skin under each vertex, so the tufts are lit as the skin is and their roots melt into it.
GARMENT_PROPS['Furskin'] = {'defs': 'Gene_Furskin', 'fur': True}
# The skeleton (anim_scripts/make_skeleton.py): drawn in place of the body for a person gone to bones (a dessicated corpse, a
# shambler raised from one; SkinnedFigure.SkeletonPiece finds it by this def, no apparel's). Its own weights, each piece
# whole on one bone (KEEP_WEIGHTS), so it stays rigid; hard, so the body types move it with its bones rather than fattening
# it, but the Babylimbs key fitted from the body, so a child's shorter limbs take their bones with them (and ShrinkHead,
# HARD_FITTED, the skull). Its colours are its own; it hides nothing, as the body is not drawn under it.
# "inside": it lies under the skin, so a fitted key moves it as the skin nearest it moves and nothing more (a garment
# that ends up under the reshaped skin is pushed back out past it, which took every bone out through the skin).
GARMENT_PROPS['Skeleton'] = {'defs': 'M3AT_Skeleton', 'hard': True, 'fit': 'babylimbs', 'tint': False, 'hides': False, 'inside': True,
                             'cutout': True}
# The shoes (make_from_groups.py's BELOW: the feet below the trousers): the game has no footwear, so "with_legwear" has
# them worn with any apparel that covers the legs and nothing else (trousers, not a duster or a tribal wrap), and
# "colour" (r, g, b, 0 to 1) is theirs in place of that apparel's. Apparel_Shoes, if a mod has it, also gets them.
# The robe (make_duster.py --robe) is also drawn for Royalty's eltex robe, the same long robe. The prestige robe is the
# same mesh with an image of its own (RobeRoyal: Robe.glb's mesh retextured by anim_scripts/generation/textures/prompts.py).
GARMENT_PROPS['Robe'] = {'defs': 'Apparel_Robe, Apparel_PsyfocusRobe'}
GARMENT_PROPS['RobeRoyal'] = {'defs': 'Apparel_RobeRoyal'}
# The collared shirt is also drawn for Royalty's eltex shirt.
GARMENT_PROPS['CollarShirt'] = {'defs': 'Apparel_CollarShirt, Apparel_PsyfocusShirt'}
GARMENT_PROPS['TribalA'] = {'bridge': True}   # cut skin-tight from the body, so lifted out of its creases (bridged)
GARMENT_PROPS['Shoes'] = {'with_legwear': True, 'colour': (0.30, 0.21, 0.15), 'style_carry': 'hem'}
# Footwear on a body style (2026-12-12, Maru: the tops of the shoes and boots on Humanoid tangled and spiky): see
# STYLE_CARRY. The shoes, boots and socks also have their top ring levelled; the sandals' strap edges are left as carried.
for _name in ('Boots', 'Socks'):
    GARMENT_PROPS.setdefault(_name, {})['style_carry'] = 'hem'
GARMENT_PROPS.setdefault('Sandals', {})['style_carry'] = True
# Under what is worn on the legs (2026-12-12, Maru: shoes inside the trousers, boots outside): the game draws legwear
# over these, whatever the apparel's layer (SkinnedFigure.PieceGoesOver); the boots go over trousers by their layer.
for _name in ('Shoes', 'Socks', 'Sandals'):
    GARMENT_PROPS.setdefault(_name, {})['under_legwear'] = True
# Garments that meet edge to edge: each vertex of the garment named here that sits on one of the other's (within
# SEAM_NEAR at rest) takes the other's move in every key; the other is written first. None now: the trousers' cuffs
# were cut on the shoes' top ring (loop_cut's "meet") and shared their moves, a holdover from the first body, where
# clothes had to be the body's own faces; since 2026-12-12 (Maru) the trousers have a loop of their own
# (trouser_cuff), a little below the shoes' top, so the shoes go over the cuff and no gap can open.
SEAMS = {}
SEAM_NEAR = 1e-4   # Blender units: how near at rest a vertex must be to the other garment's to share its moves
seam_fits = {}     # a SEAMS source written so far: (its rest places, {key: its moves})
# The baby romper (make_baby_romper.py: the kid romper sleeveless and short in the leg) is apparel of no def: "baby_romper"
# has the game put it on a baby a few hours old wearing nothing over its trunk or legs (WalkFigures.BabyRomperOf), in its
# own colour.
GARMENT_PROPS['BabyRomper'] = {'baby_romper': True, 'colour': (0.95, 0.88, 0.64)}
# Combat Extended's shields: placed on the back in their .glb, riding the pack's bone whole, and "held": the game
# carries one there, pushed out past everything else on the back (SkinnedFigure.ShieldPush), and takes it into the left
# fist while CE would draw it (drafted, or a job or duty that shows the weapon), laying the guard (walk.shield_at) over
# the rest meanwhile; it hides nothing of the body or the clothes, nor counts in a holster's or pack's clearance. The
# fist's place is the held_at line (shield_held_at): standoff is how far behind the back of the shield's middle the
# grip is, armature units, as the archived make_shields.py's STANDOFF.
for _shield, _standoff in (('CE_MeleeShield', 1.25), ('CE_BallisticShield', 1.75)):
    GARMENT_PROPS[_shield] = {'bone': walk.GEAR['pack']['bone'], 'hard': True, 'held': True, 'standoff': _standoff}
# Combat Extended's powered exoframe (Maru's edit of the archived make_exoframe.py's): a load-carrying exoskeleton, each vertex on the trunk weighted
# in the file (the body's less the arms', neck's and head's, as the skin over the shoulder blades is mostly the arms'),
# the leg struts and joint discs whole on their bones, so "part_weights" keeps them all but the belt's and cuffs'.
GARMENT_PROPS['CE_ExoFrame'] = {'hard': True, 'part_weights': True}
# Underwear and light clothes (Models/garments: briefs, a bandeau, a sleeveless crop top, mid-thigh shorts and short
# shorts, a tank top, a bra and a loincloth). Each of UnderWhere's (Malistaticy.UnderWhere: its Underwear and
# UnderwearTop layers, under the skin layer) has its own: the briefs its panties, the shorts its boxers, the bandeau its
# chest wrap, and make_underwear.py's tank top (the crop top carried down to the basic shirt's hem, as its sprite:
# the crop top bared the midriff), bra (plain, as the bandeau) and loincloth (the briefs with a ragged flap hung
# front and back, with weights of their own, part_weights) its tank top, bra and loincloth. The long johns (make_underwear.py's, the collared shirt's and trousers' body faces whole,
# painted a waffle-knit union suit by paint_long_johns.py) are its long johns. Each also stands in for other mods' apparel by its layer and groups
# (GARMENTS; the game takes any layer drawn under OnSkin as "Underwear", StandIns.cs), the crop top and shorts as
# outer clothes too. A garment whose def is loaded is described by that def, its layer line adding layers, as
# StandIns.cs does; one without takes its kind (tech level, stuff) from its "like" def, so the shorts aren't behind the
# trousers on those alone.
for _under, _def, _layers, _groups, _like in (('Underwear', 'UnderWhere_Panties', 'Underwear', 'Legs', 'Apparel_Pants'),
                                              ('Shorts', 'UnderWhere_Boxers', 'Underwear OnSkin', 'Legs', 'Apparel_Pants'),
                                              ('CropTop', None, 'Underwear OnSkin', 'Torso,Shoulders', 'Apparel_BasicShirt'),
                                              ('Tanktop', 'UnderWhere_Tanktop, Apparel_Tanktop', 'Underwear OnSkin', 'Torso', 'Apparel_BasicShirt'),
                                              ('Bra', 'UnderWhere_Bra', 'Underwear', 'Torso', 'Apparel_BasicShirt'),
                                              ('Loincloth', 'UnderWhere_Loincloth', 'Underwear', 'Legs', 'Apparel_TribalA'),
                                              ('Chestwrap', 'UnderWhere_Chestwrap', 'Underwear', 'Torso', 'Apparel_BasicShirt'),
                                              ('ShortShorts', None, 'OnSkin', 'Legs', 'Apparel_Pants'),
                                              ('LongJohns', 'UnderWhere_LongJohns', 'Underwear', 'Torso,Legs', 'Apparel_Pants')):
    GARMENT_PROPS[_under] = {'like': _like}
    if _def:
        GARMENT_PROPS[_under]['defs'] = _def
    GARMENTS[_under] = (_layers, _groups)
GARMENT_PROPS['Loincloth']['part_weights'] = True
# The trousers' cuffs are on the body's cuff ring (trouser_cuff), which the shoes have too: 'cuffs' carries their low
# rings with it, the rest of them fitted as before. (Set here, after the underwear's entries above, which replace LongJohns'.)
for _name in ('Pants', 'FlakPants', 'LongJohns'):
    GARMENT_PROPS.setdefault(_name, {})['style_carry'] = 'cuffs'
# Its flaps hang clear of the thighs, which swing out from under them: skin hidden under a flap would show as a hole, so
# only the briefs hide the body (parts_hide: triangles wholly of vertices keeping their own weights hide nothing).
GARMENT_PROPS['Loincloth']['parts_hide'] = False
# Hosiery and a leotard (make_underwear.py, from the body), for other mods' stockings, tights and pantyhose, leotards,
# swimsuits and bodysuits: on the underwear layer, so under everything, and as outer clothes too.
for _under, _layers, _groups, _like in (('Stockings', 'Underwear OnSkin', 'Legs', 'Apparel_Pants'),
                                        ('Tights', 'Underwear OnSkin', 'Legs', 'Apparel_Pants'),
                                        ('Leotard', 'Underwear OnSkin', 'Torso,Legs', 'Apparel_BasicShirt')):
    GARMENT_PROPS[_under] = {'like': _like}
    GARMENTS[_under] = (_layers, _groups)
# Skirts and dresses at each length (./make_skirts.sh: Maru's skirts in Models/bases/skirts/ weighted, and the dress top
# joined on, by reweight_skirt.py), for other mods' (the race mods' dresses
# were drawn as a collared shirt and trousers): on the skin layer, kinds of the trousers and the shirt.
SKIRTS = ('SkirtMini', 'Skirt', 'SkirtMedium', 'SkirtMidi', 'SkirtLong')
DRESSES = ('DressMini', 'DressShort', 'Dress', 'DressMidi', 'DressLong',
           'SleevelessDressMini', 'SleevelessDressShort', 'SleevelessDress', 'SleevelessDressMidi', 'SleevelessDressLong')
# A hem's height (rig units over the body's lowest point) to its share down the body from the top (0) to the feet (1), as
# the game's body sprites and the race mods' have it: the crotch at about 0.62, the knee 0.81 (HemLengths.cs); straight
# between, and on past the crotch at the thigh's rate.
HEM_ANCHORS = ((9.2, 0.62), (6.5, 0.81), (1.0, 1.0))

def hem_share(height):
    (z0, s0), (z1, s1), (z2, s2) = HEM_ANCHORS
    if height >= z1:
        return s1 + (height - z1) * (s0 - s1) / (z0 - z1)
    return s1 + (height - z1) * (s2 - s1) / (z2 - z1)
for _skirt in SKIRTS + DRESSES:
    _dress = _skirt in DRESSES
    GARMENT_PROPS[_skirt] = {'like': 'Apparel_BasicShirt' if _dress else 'Apparel_Pants'}
    GARMENTS[_skirt] = ('OnSkin', 'Torso,Legs' if _dress else 'Legs')
# A shoulder bag (make_bandolier.py --bag), for other mods' messenger bags and satchels: a strap across the chest to a bag
# at the hip, matched as a pack (StandIns.cs's AsWhatItIs), but only for apparel named one (its NoStandIn and Hints).
GARMENTS['ShoulderBag'] = ('Backpack', 'Shoulders')
# Apparel stood in for by name, whatever the scoring says (a "stands_for" line; every garment naming it is drawn): what
# the defs can't tell apart. Kiiro's (Kiiro_Race) underwear is a bra and briefs, its simple underwear a bandeau and
# briefs, its stockings a bra, briefs and thigh-high stockings and its pantyhose a bra and tights, and
# its short T-shirt and running shirt cropped tops (the running shirt took the crop top by its scores only while the crop
# top was described by UnderWhere's tank top), by their sprites.
STANDS_FOR = {
    'Bra': ('Kiiro_Underwear_Normal', 'Kiiro_Stocking_Black', 'Kiiro_Stocking_White', 'Kiiro_Pantynose_Black',
            'Kiiro_Pantynose_White'),
    'CropTop': ('Kiiro_TShirtShort', 'Kiiro_RunningShirt'),
    'Chestwrap': ('Kiiro_SimpleUnderwear',),
    'Underwear': ('Kiiro_Underwear_Normal', 'Kiiro_SimpleUnderwear', 'Kiiro_Stocking_Black', 'Kiiro_Stocking_White'),
    'Stockings': ('Kiiro_Stocking_Black', 'Kiiro_Stocking_White'),
    'Tights': ('Kiiro_Pantynose_Black', 'Kiiro_Pantynose_White'),
    # Vanilla Weapons Expanded - Heavy Weapons' exoskeleton frame, on the Belt layer, which is never otherwise stood in for.
    'CE_ExoFrame': ('VWE_Apparel_Exoframe',),
}
# GrimWorld 40,000's headgear the scoring can't place, by their sprites: its scout helmets are an ear piece with an
# antenna and a mic (the airwire headset), with a rangefinder over the eye (the gunlink) or with twin lenses (CE's
# advanced night vision); the Emperor's laurels a band; its masks over the face or its lower half; the Death Korps of
# Krieg's stahlhelm and gas mask the gas mask with the advanced helmet (its sides and back come down as a stahlhelm's
# do; the simple helmet's brim is flat all round), its commissar's the gas mask with the peaked cap; the Kasrkin's
# helmet, goggles and rebreather the gas mask with the simple helmet, as the Cadian helmet is.
_GW_KRIEG = ('GW_HOI_DM_KriegGuardHelmet', 'GW_HOI_DM_KriegGrenadierHelmet', 'GW_HOI_DM_KriegEngineerHelmet',
             'GW_HOI_DM_KriegOfficerHelmet')
for _name, _defs in {
        'AirwireHeadset': ('GW_SM_ScoutHelmet_A', 'GW_SM_ScoutHelmet_C'),
        'Gunlink': ('GW_SM_ScoutHelmet_B', 'GW_SM_ScoutHelmet_D'),
        'CE_AdvancedNightVision': ('GW_SM_ScoutHelmet_E',),
        'Coronet': ('GW_Rulers_EmperorHelmet', 'GW_Rulers_EmperorHelmetW'),
        'VisageMask': ('GW_HOI_ROR_LuciferBlackMask',),
        'ClothMask': ('GW_TotE_VenatariHelmet', 'GW_TotE_SoSHelmetB', 'GW_AM_TDR_GogglesHeadwrap'),
        'GasMask': _GW_KRIEG + ('GW_HOI_DM_KriegCommissarHelmet', 'GW_HOI_CadianKasrkin_Helmet'),
        'AdvancedHelmet': _GW_KRIEG,
        'AuthorityCap': ('GW_HOI_DM_KriegCommissarHelmet',),
        'SimpleHelmet': ('GW_HOI_CadianKasrkin_Helmet',),
        # The Cadian officer's and the commissar's gorgets, one garment (its Belt layer); the Tallarn desert goggles,
        # also with the Tallarn headwrap (a wrap round the head, the face covered below the goggles); the Tanith monocular, a dark band with a scope over one eye, as CE's monocular.
        'Gorget': ('GW_HOI_Cadian_OfficerGorget', 'GW_HOI_Cadian_CommissarGorget'),
        'Goggles': ('GW_AM_TDR_Goggles', 'GW_AM_TDR_GogglesHeadwrap'),
        'Headwrap': ('GW_AM_TDR_GogglesHeadwrap',),
        'CE_SimpleNightVision': ('GW_HOI_ROR_Tanith1stGoggle',),
        # Its hand-held shields (the shield layer, which never takes a stand-in): the small combat shields as CE's melee
        # shield, the rest, storm shields and the tall plates of the Custodes and Primaris, as its ballistic shield.
        'CE_MeleeShield': ('GW_SM_CombatShieldA', 'GW_SM_CombatShieldB', 'GW_SM_CombatShieldC', 'GW_SM_CombatShieldD'),
        'CE_BallisticShield': ('GW_SM_StormShieldA', 'GW_SM_StormShieldB', 'GW_SM_StormShieldC', 'GW_SM_StormShieldD',
                               'GW_SM_PrimarisShield', 'GW_SM_SalamanderShield', 'GM_SS_ShieldLionsC', 'GM_SS_ShieldLionsW',
                               'GM_TotE_ShieldPraesidium', 'GM_TotE_ShieldSCaptain'),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Cane Aternitigno (War Dogs)'s apparel the scoring can't place, by their sprites: its psyker hat is a peaked cap, its
# mechanitor's visor a peaked cap with a headset's boom mic; its suits a double-breasted jacket over trousers (the scoring
# took the collared shirt); its heavy bulletproof set a vest with pouches and a groin plate, modern flak, not plate armour;
# its space army's armour (labelled in Italian, "armatura motorizzata") a white powered suit, not plate armour.
for _name, _defs in {
        'AuthorityCap': ('CG_PsykerHat', 'CG_MechVisor'),
        'AirwireHeadset': ('CG_MechVisor',),
        'Jacket': ('CGSuit', 'CGSingleSuit'),
        'Pants': ('CGSuit', 'CGSingleSuit'),
        'FlakVest': ('CG_HFA',),
        'FlakPants': ('CG_HFA',),
        'PowerArmor': ('CG_SpaceArmor',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# The race mods' apparel the scoring can't place, by their sprites (2026-11-26; a dress or skirt's length and sleeves are
# then picked from the art, HemLengths.cs). NewRatkinPlus (Ratkin): its flat-colour coat, apron skirts and red work outfit
# are dresses (the scoring took a shirt and trousers), its garden uniform a dress under a hooded cape, its order uniform
# a long closed coat (it is in the armour category: plate armour), its research gown a lab coat over a skirt, its cross
# back a strap harness (not a pack); its mask helmets a helmet over a gas mask (CE's plate helmet alone), its bulletproof
# helmet a helmet with goggles on it.
for _name, _defs in {
        'Dress': ('RK_ApronSkirt', 'RK_ApronSkirtChildren', 'RK_FlatColorCoat', 'RK_GaurdenUniform', 'RK_WorkerWear'),
        'Cape': ('RK_GaurdenUniform',),
        'Robe': ('RK_OrderUniform',),
        'LabCoat': ('RK_ResearchGown',),
        'Skirt': ('RK_ResearchGown',),
        'BodyStrap': ('RK_CrossBack',),
        'SimpleHelmet': ('RK_Mask', 'RK_MaskB', 'RK_BulletProofHelmet'),
        'GasMask': ('RK_Mask', 'RK_MaskB'),
        'Goggles': ('RK_BulletProofHelmet',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Wolfein: its business, office-lady and staff uniforms a shirt over a skirt, its sailor suit a sailor top over a pleated
# skirt (all took trousers); its youth outfit (a pinafore), sleep gown (a sheer babydoll, on its own underwear layer:
# long johns), AIPT combat suit (a belted tunic) and suit with sweater (a sweater dress under an open jacket) dresses;
# its cropped jacket and vanguard uniform a jacket over shorts, its guerrilla uniform a wrap top over shorts, its special
# military uniform a sleeveless turtleneck over cargo trousers (a robe); its flak jacket (no sleeves) the flak vest and
# heavy flak jacket the flak jacket (both took the plain jacket); its lab gown and medical gowns a lab coat over trousers
# (on OnSkin, so the lab coat's Shell layer never matched); its lightweight and tight combat uniforms bodysuits with
# straps, its mechanitor suit a bodysuit (a robe); its bandage a chest wrap (long johns), its mesh socks fishnet tights;
# its muzzle a mask over the mouth and its warm scarf a scarf (both on its own layers: nothing); its combat unit exciter
# and mech signal booster bands over the eyes (nothing); its helmet with filter and red-eyed helmet (a stahlhelm, as the
# Death Korps') a helmet over a gas mask, its red combat helmet a hood over a gas mask, its psionic combat helmet a
# conical hat over a mask with lit eyes (all took one helmet or the gas mask alone); its red-eyed armour power armour
# (a robe), its rebel dustproof cloak a one-sided cape (the jacket).
for _name, _defs in {
        'CollarShirt': ('Wolfein_BusinessUniform', 'Wolfein_OLSuit', 'Wolfein_StaffUniform'),
        'Skirt': ('Wolfein_BusinessUniform', 'Wolfein_OLSuit', 'Wolfein_StaffUniform', 'Wolfein_SailorSuit'),
        'BasicShirt': ('Wolfein_SailorSuit', 'Wolfein_RebelGuerrillaUniform'),
        'Dress': ('Wolfein_YouthOutfit', 'Wolfein_SleepGown', 'Wolfein_AIPTCombatSuit', 'Wolfein_SuitWithSweater'),
        'Jacket': ('Wolfein_CroppedJacket', 'Wolfein_VanguardUniform', 'Wolfein_SuitWithSweater'),
        'ShortShorts': ('Wolfein_CroppedJacket',),
        'Shorts': ('Wolfein_VanguardUniform', 'Wolfein_RebelGuerrillaUniform'),
        'Tanktop': ('Wolfein_SpecialmilitaryUniform',),
        'Pants': ('Wolfein_SpecialmilitaryUniform', 'Wolfein_Labgown', 'Wolfein_MedicalUniform'),
        'FlakVest': ('Wolfein_FlakJacket',),
        'FlakJacket': ('Wolfein_HeavyFlakJacket',),
        'LabCoat': ('Wolfein_Labgown', 'Wolfein_MedicalUniform'),
        'Leotard': ('Wolfein_LightweightCombatUniform',),
        'LongJohns': ('Wolfein_TightCombatUniform', 'Wolfein_MechanitorSuit'),
        'BodyStrap': ('Wolfein_LightweightCombatUniform', 'Wolfein_TightCombatUniform'),
        'Chestwrap': ('Wolfein_Bandage',),
        'Tights': ('Wolfein_MeshSocks',),
        'ClothMask': ('Wolfein_MetalDogMuzzle',),
        'Scarf': ('Wolfein_Scarf',),
        'Goggles': ('Wolfein_CombatUnitExciter', 'Wolfein_PrototypicalMechSignalBooster'),
        'SimpleHelmet': ('Wolfein_Helmet_Filter',),
        'AdvancedHelmet': ('Wolfein_Red-EyedHelmet',),
        'HatHood': ('Wolfein_RedCombatHelmet',),
        'Shadecone': ('Wolfein_PsionicCombatHelmet',),
        'GasMask': ('Wolfein_Helmet_Filter', 'Wolfein_Red-EyedHelmet', 'Wolfein_RedCombatHelmet',
                    'Wolfein_PsionicCombatHelmet'),
        'PowerArmor': ('Wolfein_Red-EyedArmor',),
        'Cape': ('Wolfein_RebelDustproofCloak',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Milira: its Milian units' armour is their whole mech body (a robe and shoes), so power armour; the Milian light armour
# a chest plate on a belt (the psyfocus vest), the bishop's cloak a wide cape; its traditional attire a bandeau over a
# split skirt (a dress); its Artemis armour and pathfinder cloak long coats open down the front (a shirt and trousers;
# the pathfinder's over shorts), its traveller cloak a long hooded cloak; its Milian lining a bodysuit (the shirt); its
# Artemis eye an ear piece with an eye lens (the power armour helmet) and its hunter cap a feathered hood.
for _name, _defs in {
        'PowerArmor': ('Milian_CitadelArmor', 'Milian_FortressArmor', 'Milian_GuardArmor', 'Milian_GuardianArmor',
                       'Milian_PaladinArmor', 'Milian_RangerArmor', 'Milian_RookArmor', 'Milian_StalkerArmor',
                       'Milian_StrikerArmor'),
        'FlakVest': ('Milian_LightArmor',),
        'Cape': ('Milian_BishopCloak',),
        'CropTop': ('Milira_BasicDressI', 'Milira_BasicDressII', 'Milira_BasicDressIII'),
        'Skirt': ('Milira_BasicDressI', 'Milira_BasicDressII', 'Milira_BasicDressIII'),
        'Duster': ('Milira_ArtemisArmor', 'Milira_ArtemisArmorII', 'Milira_PathfinderCloak'),
        'Shorts': ('Milira_PathfinderCloak',),
        'Robe': ('Milira_Cloak',),
        'Leotard': ('Milian_Lining',),
        'IntegratorHeadset': ('Milira_ArtemisHelmet',),
        'HatHood': ('Milira_HunterCap',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Kiiro (beyond its underwear, above): its guerrilla uniform (sleeveless, belted), logistics uniform "skirt" (a full
# dress) and valor armour (a breastplate over a skirt) dresses; its judge's coat and simple coat long closed coats (a
# shirt and trousers, and the long dress); its phantom cloak a cape (the duster); its white gown an open white coat (the
# jacket); its chest plate and simple leather armour light cuirasses and its waistcoat a vest (the royal vest, and the
# plain shirt); its suspender trousers a shirt and shorts on suspenders; its dorsal crossbow worn on a strap harness
# (the royal vest).
for _name, _defs in {
        'Dress': ('Kiiro_GuerrillaUniform', 'Kiiro_NoelleDress', 'Kiiro_ValorArmor'),
        'Robe': ('Kiiro_Penance', 'Kiiro_SimpleCoat'),
        'Cape': ('Kiiro_PhantomCloak',),
        'LabCoat': ('Kiiro_WhiteGown',),
        'FlakVest': ('Kiiro_ChestPlate', 'Kiiro_SimpleLeatherArmor'),
        'VestRoyal': ('Kiiro_Waistcoat',),
        'CollarShirt': ('Kiiro_SuspenderTrousers',),
        'Shorts': ('Kiiro_SuspenderTrousers',),
        'BodyStrap': ('Kiiro_SuspenderTrousers', 'Kiiro_Apparel_DorsalCrossbow'),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Miho, the celestial fox (2026-11-27; its defs are labelled in Korean, the English labels in its translation files):
# its outfits are short dresses over boots, sailor tops over pleated skirts, a maid's dress, an oversized hoodie and
# wrap robes (the scoring took a shirt and trousers), its officer's uniform a long-skirted coat (a dress); its
# northern Eltex garment a white bodysuit (long johns), its Pariah battle suit a high-cut bodysuit over thigh-high
# stockings; its shirt an open shirt with no trousers; its padding a puffer (a robe), its winter poncho a hooded
# capelet (the jacket); its trooper and medic armour plate carriers (the psyfocus vest), its tactical vest a chest rig
# (the royal vest), its exoskeleton heavy armour an exoframe under plates; its trooper and safety helmets steel
# helmets (CE's plate helmet with CE, a tuque without), its elite trooper helmet a closed visored helmet, its Pariah
# helmet ear guards and a respirator, its tactical cap a cap with a headset, its sorceress hat a hood and its vacsuit
# helmet a vacsuit helmet (both labelled only in Korean: a tuque); its fox mask, glasses, magnifier, visor, aiming
# computer and maid headpiece, on its own Miho_Special layer, took nothing; its gas mask took the cloth mask; its
# protective, Eltex, bear, Santa and tribal underwear a leotard, a corset over briefs and stockings, a crop top, a
# bikini and a chest wrap over briefs.
for _name, _defs in {
        'Dress': ('Miho_Apparel_OnSkin_Celestial', 'Miho_Apparel_OnSkin_Hoodie', 'Miho_Apparel_OnSkin_Maid',
                  'Miho_Apparel_OnSkin_Militia', 'Miho_Apparel_OnSkin_OrnatedCaptain',
                  'Miho_Apparel_OnSkin_OrnatedMiho', 'Miho_Apparel_OnSkin_OrnatedOne',
                  'Miho_Apparel_OnSkin_OrnatedTwo', 'Miho_Apparel_OnSkin_PMC', 'Miho_Apparel_OnSkin_Regular',
                  'Miho_Apparel_OnSkin_Simple'),
        'CollarShirt': ('Miho_Apparel_OnSkin_Shirt',),
        'LongJohns': ('Miho_Apparel_OnSkin_OrnatedNomadic',),
        'Leotard': ('Miho_Apparel_OnSkin_Pariah', 'Miho_Apparel_Under_Armor'),
        'Stockings': ('Miho_Apparel_OnSkin_Pariah', 'Miho_Apparel_Under_EltexOne'),
        'Parka': ('Miho_Apparel_Shell_Padding',),
        'Cape': ('Miho_Apparel_Shell_Winter',),
        'FlakVest': ('Miho_Apparel_Middle_Militia', 'Miho_Apparel_Middle_MilitiaMedic',
                     'Miho_Apparel_Middle_Militia_Tan', 'Miho_Apparel_Middle_Powered'),
        'CE_TacVest': ('Miho_Apparel_Middle_MilitiaVest',),
        'CE_ExoFrame': ('Miho_Apparel_Middle_Powered', 'Miho_Apparel_Middle_PoweredMechanitor',
                        'Miho_Apparel_Middle_PoweredWorker'),
        'SimpleHelmet': ('Miho_Apparel_Hat_Militia', 'Miho_Apparel_Hat_MilitiaEar', 'Miho_Apparel_Hat_MilitiaMedic',
                         'Miho_Apparel_Hat_MilitiaShoot', 'Miho_Apparel_Hat_MilitiaVegi', 'Miho_Apparel_Hat_Worker'),
        'AdvancedHelmet': ('Miho_Apparel_Hat_PMC',),
        'GasMask': ('Miho_Apparel_Hat_Pariah', 'Miho_Apparel_Special_Toxmask'),
        'AirwireHeadset': ('Miho_Apparel_Hat_Pariah', 'Miho_Apparel_Hat_ShooterCap'),
        'AuthorityCap': ('Miho_Apparel_Hat_ShooterCap',),
        'HatHood': ('Miho_Apparel_Hat_Sorceress',),
        'VacsuitHelmet': ('Miho_Apparel_Hat_Vacsuit',),
        'VisageMask': ('Miho_Apparel_Mask_Eltex',),
        'Glasses': ('Miho_Apparel_Special_Glasses', 'Miho_Apparel_Special_RoundGlasses'),
        'Sunglasses': ('Miho_Apparel_Special_SunGlasses',),
        'Goggles': ('Miho_Apparel_Special_Magnifier', 'Miho_Apparel_Special_Visor'),
        'Gunlink': ('Miho_Apparel_Special_TacticalAssist',),
        'MaidHeaddress': ('Miho_Apparel_Special_Maid',),
        'Corset': ('Miho_Apparel_Under_EltexOne',),
        'Underwear': ('Miho_Apparel_Under_EltexOne', 'Miho_Apparel_Under_IndustrialBear',
                      'Miho_Apparel_Under_SeasonalSanta', 'Miho_Apparel_Under_Tribal'),
        'CropTop': ('Miho_Apparel_Under_IndustrialBear',),
        'Bra': ('Miho_Apparel_Under_SeasonalSanta',),
        'Chestwrap': ('Miho_Apparel_Under_Tribal',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Maru Race (2026-11-30; a dress or skirt worn over leggings keeps the length named here, HemLengths.cs's LegwearNames,
# as its art always comes down to the feet): its decipherer's, forager's, sanitary, cook's and caravan outfits are a top
# over a short or knee skirt (a poncho, a wrap, an apron or a peplum) over leggings, the successor's a sleeveless top over
# a long tiered skirt, its work outfit a camisole over loose trousers, its engineering outfit a cropped top and trousers,
# its casuals a cropped top and dolphin shorts, its musician's a sleeveless top with a sash (all took the collared shirt
# and trousers); its innerwear a chest wrap and short shorts (nothing). Its ranged suit a pelt cape over trousers, its
# melee suit a belted jacket, its clown's outfit padded armour with knee plates (the collared shirt and trousers), its
# clown's coat a ragged cape (the duster), its hunting coat only a fur collar and a strap with pouches (the robe), its
# durumagi and sanitary coat open coats to the thigh or knee (the robe, the duster), its successor's coat a long open one
# (the jacket). Its life cap and caravan hat are fur-edged hoods to the neck (the authority cap and the tuque), as is the
# one on its children's clothes and space suit, whose art is the same cloak (the tuque; the suit a vacsuit); its
# musician's hat a cloth draped over the head, its clown's hat conical, its clown's helmet a brimmed helmet over a cat
# mask, as its plain hunting mask is (the gas mask; the other two have filters, so keep it); its decipherer's headdress
# ear pieces, its successor's hat a small close cap (both the psyfocus helmet), its control device a floating ring on the
# Belt layer (nothing). Its space helmet's own art is clear, as the race draws it as an add-on (DrawnClear would leave it).
for _name, _defs in {
        'CollarShirt': ('MR_sanitaryclothing', 'MR_cookclothes'),
        'BasicShirt': ('MR_farmclothes', 'MR_merchantsclothes', 'MR_RangedCombatSuit'),
        'Tanktop': ('MR_Decipherslifeclothes', 'MR_successorclothes', 'MR_workclothes', 'MR_Musicianclo'),
        'CropTop': ('MR_engineeringclothes', 'MR_MaruCustomCasual'),
        'Chestwrap': ('MR_Innerwear',),
        'SkirtMini': ('MR_Decipherslifeclothes', 'MR_cookclothes'),
        'Skirt': ('MR_merchantsclothes',),
        'SkirtMedium': ('MR_farmclothes', 'MR_sanitaryclothing'),
        'SkirtLong': ('MR_successorclothes',),
        'Tights': ('MR_Decipherslifeclothes', 'MR_cookclothes', 'MR_farmclothes', 'MR_merchantsclothes',
                   'MR_sanitaryclothing'),
        'Pants': ('MR_workclothes', 'MR_engineeringclothes', 'MR_Musicianclo', 'MR_RangedCombatSuit',
                  'MR_MeleeCombatSuit'),
        'ShortShorts': ('MR_MaruCustomCasual', 'MR_Innerwear'),
        'Sash': ('MR_Musicianclo',),
        'Cape': ('MR_RangedCombatSuit', 'MR_GadaboutCoa'),
        'Jacket': ('MR_MeleeCombatSuit',),
        'FlakJacket': ('MR_GadaboutClo',),
        'FlakPants': ('MR_GadaboutClo',),
        'Scarf': ('MR_HuntingCoat',),
        'Bandolier': ('MR_HuntingCoat',),
        'LabCoat': ('MR_durumagi', 'MR_sanitarycoat'),
        'Duster': ('MR_successorcoat',),
        'Robe': ('MR_ChildAPP', 'MR_ChildAPP_Vacsuit'),
        'HatHood': ('MR_DeciphersLC', 'MR_thermalhat', 'MR_ChildAPP', 'MR_ChildAPP_Vacsuit'),
        'Headwrap': ('MR_Musicianhat',),
        'Shadecone': ('MR_Gadabouthat',),
        'SimpleHelmet': ('MR_Gadabouthel',),
        'WarMask': ('MR_Gadabouthel', 'MR_huntingmask'),
        'IntegratorHeadset': ('MR_DeciphersHD',),
        'EltexSkullcap': ('MR_successorhat',),
        'Coronet': ('MR_controldevice',),
        'VacsuitHelmet': ('MR_Apparel_VacsuitHelmet',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Headwear judged against the hats built from their sprites (BuiltHats.cs), 2026-12-10: every hat-layer item of the
# tuned mods pictured in the game as its stand-in and as its built hat (builthats with M3AT_HAT_BOTH; the sheets and each
# verdict in previews/hat_tuning_2026-12-10/). BUILT_HATS, written to built_hats.txt, names the ones whose built hat was
# judged better than (or as good as) their stand-in: built even where a stands_for line names them (the stand-in is then
# what is drawn with the option off or while the hat is being built), and counted as checked by hand (Autogenerated
# (tuned)) rather than not looked at (Autogenerated (WIP)) in the content view.
# - Tuned above, the built hat better: the art's own badges, goggles, colours and shapes (Ratkin's military helmet,
#   Maru's musician hat, War Dogs' psyker cap, Milira's hunter cap, Wolfein's exciter band and its red-eyed, psionic and
#   red combat helmets, GrimWorld's Kasrkin helmet and the Emperor's laurels).
BUILT_HATS = (
    'RK_BulletProofHelmet', 'MR_Musicianhat', 'CG_PsykerHat', 'Milira_HunterCap', 'Wolfein_CombatUnitExciter',
    'Wolfein_PsionicCombatHelmet', 'Wolfein_Red-EyedHelmet', 'Wolfein_RedCombatHelmet',
    'GW_HOI_CadianKasrkin_Helmet', 'GW_Rulers_EmperorHelmet', 'GW_Rulers_EmperorHelmetW',
)
# - Not tuned, the built hat better or as good: the scoring's stand-in kept as the fallback. Mostly helmets, caps and hats with
#   clear art (War Dogs' caps and helmets, GrimWorld's marine and Custodes helmets, Kiiro's helmets and maid caps, the
#   nuns' veils). Not here, as both are wrong and the builder should be fixed for them: marine helmets whose cheek guards
#   are taken for a brim (built as a bowler hat), winged helmets built sitting low with the face showing over them
#   (Imperial Warden, Lion, Castellan), Wolfein's eyepatch and head bandage.
BUILT_HATS += (
    'RK_Apparel_SpaceArmorHelmet', 'RK_ChefHat', 'RK_Coif', 'RK_PlateHelmA', 'RK_PlateHelmB', 'RK_PlateHelmC',
    'RK_SantaHat', 'RK_SistersVeil', 'RK_StrawHat', 'Kiiro_Beret', 'Kiiro_GraduationCap', 'Kiiro_HeadclothI',
    'Kiiro_MaidCapI', 'Kiiro_MaidCapII', 'Kiiro_MaidCapIII', 'Kiiro_MaidCapIV', 'Kiiro_Melonik',
    'Kiiro_MelonikWideEdge', 'Kiiro_MilitaryHelmet', 'Kiiro_MilitaryHelmetII', 'Kiiro_MilitaryHelmetMedic',
    'Kiiro_MinerHat', 'Kiiro_PhantomHood', 'Kiiro_SunHatGauze', 'Kiiro_TieHeadbond', 'Kiiro_ValorTiara',
    'Kiiro_WinterHats', 'CG_ArditiHelmet', 'CG_ArditiMask', 'CG_ArmyPowerArmourHelmet', 'CG_CaraVisor',
    'CG_Fedora', 'CG_FieldCap', 'CG_Garrison', 'CG_HeavyMask', 'CG_MaidHeaddress', 'CG_NewHelmet', 'CG_NunVeil',
    'CG_OfficerVisor', 'CG_Oldhelmet', 'CG_SniperHelmet', 'CG_SpaceArmorHelmet', 'CG_TurnoutHelmet',
    'Milira_DaedalusHelmet', 'Milira_PhaseControlMatrix', 'Milira_SisterHatI', 'Milira_SisterHatII',
    'Milira_SisterHatIII', 'Milira_ValkyrHelmet', 'Wolfein_AIPTGoggle', 'Wolfein_AIPTHeavyPowerArmorHelmet',
    'Wolfein_ArrayGlass', 'Wolfein_Beret', 'Wolfein_BunnyHeadband', 'Wolfein_HeavyPowerArmorHelmet',
    'Wolfein_Helmet', 'Wolfein_ImperialGuardPowerArmorMask', 'Wolfein_MaidHeadband', 'Wolfein_NewsboyCap',
    'Wolfein_NunHeaddress', 'Wolfein_PowerArmorHelmet', 'Wolfein_RebelHeavyPowerArmorHelmet', 'Wolfein_SchoolCap',
    'Wolfein_ShooterCap', 'Wolfein_SpaceSuitHelmet', 'GW_HOI_CadianOfficerCap', 'GW_HOI_CadianPsyker_Helmet',
    'GW_HOI_Cadian_Fieldcap', 'GW_HOI_CommissarCap', 'GW_HOI_EngineseererHood', 'GW_HOI_PriestHat',
    'GW_HOI_PriestHood', 'GW_HOI_PriestHoodDown', 'GW_Rulers_GravisHelmet', 'GW_Rulers_MalcadorHelmet',
    'GW_Rulers_PrimarisHelmet', 'GW_Rulers_ValdorHelmet', 'GW_Rulers_ValdorHelmetW', 'GW_Rulers_Xth_Helmet',
    'GW_AM_SL_GasMask', 'GW_SM_ChapterMasterHelmet', 'GW_SM_GuillimanHelmet', 'GW_SM_ImperialWardenHood',
    'GW_SM_ImperialWardenHooded', 'GW_SM_LionArmorHood', 'GW_SM_LionArmorHooded', 'GW_TotE_AllarusHelmet',
    'GW_TotE_BladeChampHelmet', 'GW_TotE_CustodesGuardHelmet', 'GW_TotE_CustodesWardenHelmet',
    'GW_TotE_EyeOfTheEmperorHelmet', 'GW_TotE_SagittarumHelmet', 'GW_TotE_ShieldCaptianHelmet',
    'GW_TotE_SoSHelmetA', 'GW_CM_DAngelHelmet_A', 'GW_CM_DAngelHelmet_B', 'GW_CM_DAngelHelmet_C',
    'GW_CM_DAngelHelmet_D', 'GW_CM_UMHelmet_A', 'GW_CM_UMngelHelmet_B', 'GW_CM_UMngelHelmet_C',
    'GW_CM_UMngelHelmet_D', 'GW_CM_UMngelHelmet_E', 'GW_SM_AquillaHelmet_Laurels', 'GW_SM_AquillaHelmet_Winged',
    'GW_SM_CorvusHelmet_Laurels', 'GW_SM_CorvusHelmet_Simple', 'GW_SM_CorvusHelmet_Skull',
    'GW_SM_GravisHelmet_ClosedInterceptor', 'GW_SM_GravisHelmet_Laurels', 'GW_SM_GravisHelmet_Winged',
    'GW_SM_MaximusHelmet_Laurels', 'GW_SM_MaximusHelmet_Studs', 'GW_SM_PhobosHelmet_Simple',
    'GW_SM_PhobosHelmet_Skull', 'GW_SM_ReiverHelmet_Studs', 'GW_SM_SalamanderHelmet', 'GW_SM_ScoutHood_A',
    'GW_SM_ScoutHood_B', 'GW_SM_ScoutHood_C', 'GW_SM_ScoutHood_D', 'GW_SM_TacticusHelmet_Laurels',
    'GW_SM_TacticusHelmet_Winged', 'GW_SM_TerminatorHelmet_Lensed', 'GW_SM_TerminatorHelmet_Simple',
)
# - Not tuned (so built), the stand-in better: named by a stands_for line here, so not built. Mostly small things the builder makes a lump or nothing of
#   (ribbons, bows, hairbands, glasses, goggles, a scarf, a gunlink, a headset), masks and glasses that bare the scalp, race helmets
#   built broken or as blobs (vacsuit helmets, Wolfein's safety helmet), and a few the garment simply draws better
#   (Ratkin's explorer hat, wool hat and crown, Miho's beanie, Kiiro's rain hat and Noelle cap, Milira's hood, beret
#   and sun hat). Each is the stand-in the scoring already gave it.
for _name, _defs in {
        'VacsuitHelmet': ('RK_Apparel_VacsuitHelmet', 'Kiiro_VacsuitHelmet'),
        'BowlerHat': ('RK_ExplorerHat',),
        'Ribbon': ('RK_HairCorsage', 'RK_RibbonHairBand', 'Kiiro_BigBowHairtieFront', 'Kiiro_BlackRibbon',
                   'Kiiro_BowHairtieFront', 'Kiiro_MintHeadwear', 'Kiiro_SideBowknot'),
        'Hairband': ('RK_HeadBand', 'Kiiro_HairBand'),
        'Crown': ('RK_RoyalCrown',),
        'Tuque': ('RK_WoolenHat', 'Miho_Apparel_Hat_Winter'),
        'GasMask': ('MR_huntingmaskM', 'MR_huntingmaskR', 'Wolfein_GasMask', 'Kiiro_GasMask'),
        'AirwireHeadset': ('Kiiro_AirwireHeadset',),
        'ClothMask': ('Kiiro_BlackMask',),
        'AuthorityCap': ('Kiiro_NoelleHat',),
        'Shadecone': ('Kiiro_RainHat',),
        'HatHood': ('Milira_Hood',),
        'Beret': ('Milira_PlushBeret',),
        'HatLadies': ('Milira_SunHat',),
        'Gunlink': ('Wolfein_AIPTGunlink',),
        'Glasses': ('Wolfein_RoundGlasses', 'Wolfein_SquareGlasses', 'Kiiro_Glasses', 'Kiiro_SingleGlass'),
        'SimpleHelmet': ('Wolfein_SafetyHelmet',),
        'Goggles': ('Wolfein_ThermalGoggle', 'Kiiro_Goggle', 'Kiiro_GoggleII'),
        'Scarf': ('Kiiro_CounterScarf',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Popular apparel mods tuned on the 2026-12-10 night (dev_notes/apparel.md, Tuning another mod; sheets and every
# hat's verdict in previews/night_2026-12-10/1_item_tuning/). General rules came first (StandIns.cs's Hints and shoulder
# pads); these are what no rule should decide, item by item, by their sprites:
# - Shields held in the left hand (VEF's shield layer, which never takes a stand-in), as GrimWorld's: modern riot and
#   barricade shields as CE's ballistic shield, the medieval ones (round, heater, kite, scutum, tower) as its melee shield.
# - Suits: VAE Armour's HAZMAT suit and VRE Fungoid's ancient astrosuit the vacsuit (they took power armour: the hints
#   lose to its coverage), The Dead Man's Switch's hooded hazard suit the vacsuit and its helmet; skin-tight bodysuits
#   (Eltex Bodysuit, DMS's bionic suit, Apparello's union suit) long johns, not a shirt and trousers.
# - Coats and tops: DMS's hooded garrison coat the parka; Dellin's Milira raincoat (and Milira Imperium's legacy copy)
#   the duster, open down the front; VAE's builder's jacket (a sleeveless hi-vis vest) the flak vest; VAE's overalls and
#   Apparello's stablehand trousers trousers and braces (the bib's straps; they took a royal vest and flak trousers, and
#   stockings by "suspender" in the defName); VAE's bib apron the sleeveless midi dress over the clothes (nothing nearer;
#   it took the royal vest and flak trousers); Apparello's mesh shirt the tank top; URMC's BH fatigue the collared shirt
#   and trousers as its colonial fatigue (it took the robe).
# - Armour: Apparello's medic's powered armour and wanderer's chestplate the flak jacket (they took the parka), its
#   steamhull power armour, its scyther frame CE's exoframe, its spacemarine leggings flak trousers, its enviro-leggings
#   trousers; Medieval Overhaul's brigandine and lindwurm scale armour plate armour (they took the robe).
# - Over the shoulders: Medieval Overhaul's fur padding and bone plating (two shoulder pieces) the pauldrons, its pelts and
#   cloaks on its own ShellAttachment layer the cape (they took the jacket, sleeves and all); VFE Medieval 2's mantle the
#   cape (it took the jacket).
# - Packs and bags: URMC's bandwidth enhancer (a radio backpack on the belt) CE's radio pack; VAE Accessories' medic bag
#   the shoulder bag (it took CE's backpack).
# - Medieval Overhaul's hoods on its own Hood layer, which takes nothing and isn't built: the bear and wolf hoods the
#   hood, the zweihander's hat (a puffed, feathered cap) the beret. Its arming caps and coifs on its InnerHelmet layer are
#   left without, as they are worn under its helmets.
for _name, _defs in {
        'CE_BallisticShield': ('VAE_Apparel_Shield_Riot', 'pphhyy_BarricadeMKI', 'pphhyy_BarricadeMKII', 'pphhyy_BarricadeMKIII',
                               'pphhyy_URMCB2Shield'),
        'CE_MeleeShield': ('VFEC_Shield_Heavy_CE', 'VFEC_Shield_Heavy', 'VFEM2_Shield_Heater', 'VFEM2_Shield_Round',
                           'Apparello_Tribalshield', 'DankPyon_Shield', 'DankPyon_ShieldHeater', 'DankPyon_ShieldHeater_Amboise',
                           'DankPyon_ShieldHeater_Hesse', 'DankPyon_ShieldHeater_Oswin', 'DankPyon_ShieldHeater_Soren',
                           'DankPyon_ShieldKite', 'DankPyon_ShieldLindwurm', 'DankPyon_ShieldLiving'),
        'Vacsuit': ('VAE_Apparel_HAZMATSuit', 'VRE_AncientAstrosuit', 'DMS_Apparel_HazardSuit'),
        'VacsuitHelmet': ('DMS_Apparel_HazardSuit',),
        'LongJohns': ('Apparel_EltexBodysuit', 'DMS_Apparel_BionicSuit', 'Apparel_UniPjays', 'GW_SM_FibroVest'),
        'Parka': ('DMS_Apparel_GarrisonCoat',),
        'Duster': ('DL_Milira_DellinAttire', 'Milira_DellinAttire'),
        'FlakVest': ('VAE_Apparel_BuildersJacket',),
        'Pants': ('VAE_Apparel_Overalls', 'Apparello_Suspender', 'Apparello_Spacerpants'),
        'BodyStrap': ('VAE_Apparel_Overalls', 'Apparello_Suspender'),
        'SleevelessDressMidi': ('VAE_Apparel_Apron',),
        'Tanktop': ('Apparello_Urbulence',),
        # VAE's tribal kilt is short; by the hint alone it took the plain skirt, drawn to the ankles in the game.
        'SkirtMedium': ('VAE_Apparel_TribalKilt',),
        'CollarShirt': ('pphhyy_BHFatigue',),
        'FlakJacket': ('Apparello_GShellII', 'Apparello_Syndicatellorare'),
        'PowerArmor': ('Apparello_Steamhull', 'GW_TotE_CastellanArmor'),
        'CE_ExoFrame': ('Apparello_Scytherframe',),
        'FlakPants': ('Apparello_Spacemarinepants',),
        'PlateArmor': ('DankPyon_Apparel_Brigandine', 'DankPyon_Apparel_Lindwurm'),
        'Pauldrons': ('DankPyon_Apparel_AdditionalFurPadding', 'DankPyon_Apparel_BonePlating'),
        'Cape': ('DankPyon_Apparel_FurCloak', 'DankPyon_Apparel_LindwurmCloak', 'DankPyon_Apparel_DirewolfPelt',
                 'DankPyon_Apparel_HyenaPelt', 'VFEM2_Apparel_Mantle'),
        'CE_RadioPack': ('pphhyy_BandwidthEnhancer',),
        'ShoulderBag': ('VAEA_Apparel_MedicBag',),
        'HatHood': ('DankPyon_Headgear_BearGrizzly', 'DankPyon_Headgear_BearPolar', 'DankPyon_Headgear_WolfArctic',
                    'DankPyon_Headgear_WolfTimber'),
        # GrimWorld's body armour (its headwear was tuned before): matched well by the rules (power armour, pauldrons,
        # packs, webbing); its fibrovest (the black under-suit) long johns, the Castellan plate power armour as every
        # other Custodes armour (it took plate armour), the Cadian medicae backpack, drawn as webbing, CE's vest.
        'CE_TacVest': ('GW_HOI_MedicalBackpack',),
        'Beret': ('DankPyon_Headgear_ZweihandersHat',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# VFE Pirates' warcaskets (their ThingDefs are made in the game from its warcasket defs, so stand_ins.py never sees
# them; the standins autotest did): the body took a dress and shoes, the shoulder units a lab coat and gloves. A
# warcasket is a walking suit of armour: power armour, its shoulders the pauldrons (drawn big on bulked armour, marine_of). Its helmets take the power
# armour helmet already.
for _name, _defs in {
        'PowerArmor': ('VFEP_Warcasket_Aerial', 'VFEP_Warcasket_Barrage', 'VFEP_Warcasket_Brute',
                       'VFEP_Warcasket_Cataphract', 'VFEP_Warcasket_Controller', 'VFEP_Warcasket_Guardian',
                       'VFEP_Warcasket_Hazard', 'VFEP_Warcasket_Marine', 'VFEP_Warcasket_Recon',
                       'VFEP_Warcasket_Sarcophagus', 'VFEP_Warcasket_Shock', 'VFEP_Warcasket_Siegebreaker',
                       'VFEP_Warcasket_Warcasket'),
        'Pauldrons': ('VFEP_WarcasketShoulders_Aerial', 'VFEP_WarcasketShoulders_Barrage',
                      'VFEP_WarcasketShoulders_Brute', 'VFEP_WarcasketShoulders_Cataphract',
                      'VFEP_WarcasketShoulders_Controller', 'VFEP_WarcasketShoulders_Guardian',
                      'VFEP_WarcasketShoulders_Hazard', 'VFEP_WarcasketShoulders_Marine',
                      'VFEP_WarcasketShoulders_Recon', 'VFEP_WarcasketShoulders_Sarcophagus',
                      'VFEP_WarcasketShoulders_Shock', 'VFEP_WarcasketShoulders_Siegebreaker',
                      'VFEP_WarcasketShoulders_Warcasket'),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# [CP] Rimmu-Nation - Clothing (matched well by the rules: vests the flak vest, rigs CE's vest, jackets, trench coats the
# duster) and Medieval Coastal Outfits: Rimmu-Nation's tank tops ("tank explorer", the striped telnyashka) and gym outfit
# (a white tank top and shorts) took a T-shirt and trousers; Coastal's captain's coat, open with lapels, took the robe.
for _name, _defs in {
        'Tanktop': ('RNApparel_Tank_ExplorerB', 'RNApparel_Tank_Tenlyashka', 'RNApparel__Tank_ExplorerA',
                    'RNApparel_GymOutfit_Blank'),
        'Pants': ('RNApparel_Tank_ExplorerB', 'RNApparel_Tank_Tenlyashka', 'RNApparel__Tank_ExplorerA'),
        'Shorts': ('RNApparel_GymOutfit_Blank',),
        'Duster': ('MCO_CaptainCoat',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# Milira Imperium (Milira's and Kiiro's clothes; worn only by those races), by the sprites: its armour dresses
# (Sigrun, Poseidon, Selene: plate over a skirt to the ankles; they took power armour) and its attire, ceremonial attire
# and priest uniform long dresses; the Asteria uniform a dress; its long-tailed coats open down the front (Lydia's navy
# uniform, the alchemist's attire, the retro hunter suit and naval uniform, Katia's Artemis armour, as Milira's own
# Artemis armour is) the duster; the retro knight armour a long cloak (the robe); the ghost combat suits a bodysuit under
# a cape; the dagger combat suit a leotard over tights; the thermal jumpsuit a catsuit (long johns); the institute
# uniform a jacket over a pleated skirt and tights; the Callisto and Nemesis armour a short dress under a hooded cloak
# (the cape); Kiiro's casual attire a collared shirt, a short skirt and its shoulder bag. They took power armour, a
# shirt and trousers or a robe and shoes.
for _name, _defs in {
        'DressLong': ('Kiiro_MarinePowerArmor', 'Milira_MarinePowerArmor', 'Milira_HeavyPowerArmor', 'Milira_NavalUniform',
                      'Milira_ImperiumOrdinaryI', 'Milira_ImperiumOrdinaryIII', 'Milira_Priest_Uniform'),
        'Dress': ('Milira_NavigatorUniform',),
        'DressShort': ('Milira_PirateArmor', 'Milira_ElitePirateArmor'),
        'Duster': ('Milira_DarkWarriorAttire', 'Milira_ImperiumOrdinaryIV', 'Milira_RetroHunterSuit', 'Milira_RetroNavalUniform',
                   'Milira_Artemis_Katia'),
        'Robe': ('Kiiro_RetroKnightArmor', 'Milira_RetroKnightArmor'),
        'LongJohns': ('Kiiro_ShadowCombatSuit', 'Milira_ShadowCombatSuit', 'Milira_ThermalJumpsuit'),
        'Cape': ('Kiiro_ShadowCombatSuit', 'Milira_ShadowCombatSuit', 'Milira_PirateArmor', 'Milira_ElitePirateArmor'),
        'Leotard': ('Milira_CombatantSuit',),
        'Tights': ('Milira_CombatantSuit', 'Milira_ImperiumOrdinaryV', 'Milira_PirateArmor'),
        'Jacket': ('Milira_ImperiumOrdinaryV',),
        'Skirt': ('Milira_ImperiumOrdinaryV',),
        'CollarShirt': ('Kiiro_Kipfei_Attire',),
        'SkirtMini': ('Kiiro_Kipfei_Attire',),
        'ShoulderBag': ('Kiiro_Kipfei_Attire',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
# The same night's headwear, each judged in the game as its stand-in and as its built hat (builthats with
# M3AT_HAT_BOTH; verdicts.txt there). Built better or as good: BUILT_HATS. The stand-in better: a stands_for line, mostly
# the stand-in the scoring gives (masks built as a lump over the whole head, plain helmets and berets the garments draw
# cleaner, a siege helmet whose horns the build lost); VAE Armour's HAZMAT hood, built as a faceless blob and stood in by
# a gas mask that leaves the hair out, the vacsuit helmet instead.
BUILT_HATS += (
    'VAE_Headgear_BaseballCap', 'VAE_Headgear_ChefsToque', 'VAE_Headgear_Fedora', 'VAE_Headgear_Hardhat',
    'VAE_Headgear_SurgicalMask', 'VAE_Apparel_PlateHelmet', 'VAE_Apparel_RiotHelmet', 'VAE_Headgear_GhillieHood',
    'VAE_Headgear_HeavyMarineHelmet', 'VAE_Headgear_RoyalTrooperHelmet', 'DV_Apparel_EnsignHelmet', 'pphhyy_Bandana',
    'pphhyy_ColonialBeret', 'pphhyy_ColonialBeretNot', 'pphhyy_EnforcerHelmet', 'pphhyy_M10HazHelmet',
    'pphhyy_M10PatternMarineHelmet', 'pphhyy_M10PatternMedicHelmet', 'pphhyy_M10PatternOfficerHelmet',
    'pphhyy_M10PatternTechHelmet', 'pphhyy_M10VeteranHelmet', 'pphhyy_M3-G4Helmet', 'pphhyy_M3-SHazHelmet',
    'pphhyy_M3-SHelmet', 'pphhyy_M3-SLightHelmet', 'pphhyy_MarauderHelmet', 'pphhyy_OfficerBeret',
    'pphhyy_OfficerBeretNot', 'pphhyy_RaiderHelmet', 'pphhyy_ReaverHelmet', 'pphhyy_ScorcherHelmet',
    'pphhyy_ScrapperHelmet', 'pphhyy_TorchRatHelmet', 'pphhyy_TyrantHelmet', 'pphhyy_UtilityCover',
    'pphhyy_UtilityCoverNot',
    'VFES_Headgear_FlatCap', 'VIEHAR_Apparel_BishopHat', 'VIEHAR_Apparel_BrimlessHat', 'VIEHAR_Apparel_CommisarHat',
    'VIEHAR_Apparel_Fez', 'VIEHAR_Apparel_Headbag', 'VIEHAR_Apparel_HorseMask', 'VIEHAR_Apparel_Skullcap',
    'VIEHAR_Apparel_SpikedSkullcap', 'VIEHAR_Apparel_WideHat', 'VFEC_Apparel_CenturionHelmet',
    'VFEC_Apparel_LegionnaireHelmet', 'VFEC_Wreath', 'AG_ForsakenMarineHelmet', 'AG_ForsakenMarineHelmetPsy',
    'VFEE_Apparel_AbsolverHelmet', 'VFEE_Apparel_JanissaryHelmet', 'VFEE_Apparel_TechfriarCrown', 'VFEM2_Apparel_Cap',
    'VFEM2_Apparel_Chaperon', 'VFEM2_Apparel_DameHat', 'VFEM2_Apparel_HeavyLeatherHelmet', 'VFEM2_Apparel_JesterHat',
    'VFEM2_Apparel_LeatherHelmet', 'VFEM2_Apparel_PaddedHelmet', 'VFEM2_Apparel_PlagueMask',
    'CGF1_HLRW_Combine_Apparel_Assassin_Helmet', 'CGF1_HLRW_Combine_Apparel_Elite_Helmet',
    'CGF1_HLRW_Combine_Apparel_Grunt_Helmet', 'CGF1_HLRW_Combine_Apparel_Ordinal_Helmet',
    'CGF1_HLRW_Combine_Apparel_PrisonGuard_Helmet', 'CGF1_HLRW_Combine_Apparel_PrisonGuard_Shotgunner_Helmet',
    'CGF1_HLRW_Combine_Apparel_Shotgunner_Helmet', 'CGF1_HLRW_Combine_Apparel_Sniper_Helmet',
    'CGF1_HLRW_Combine_Apparel_Soldier_Helmet', 'CGF1_HLRW_Combine_Apparel_Suppressor_Helmet',
    'CGF1_HLRW_Combine_Apparel_Wallhammer_Helmet', 'DMS_Apparel_ArmyCap', 'DMS_Apparel_ArrayHelmet', 'DMS_Apparel_Beret',
    'DMS_Apparel_GarrisonCap', 'DMS_Apparel_SoftKepi', 'DMS_Apparel_TacticalHelmet',
    'Apparello_Bandal', 'Apparello_Cardshark', 'Apparello_Chefhat', 'Apparello_Chefhatplus', 'Apparello_Commissar',
    'Apparello_Cybissar', 'Apparello_Doom', 'Apparello_Furhat', 'Apparello_Hardhat', 'Apparello_Kurt',
    'Apparello_Kurtlite', 'Apparello_Lecap', 'Apparello_Medihelmet', 'Apparello_Meffect', 'Apparello_MojoFeather',
    'Apparello_Moron', 'Apparello_Plainhat', 'Apparello_ProtoFin', 'Apparello_Quotee', 'Apparello_Raz',
    'Apparello_Rockman', 'Apparello_Sombrero', 'Apparello_Tophat', 'Apparello_TriMeCornMatey', 'Apparello_Wendywelder',
    'Apparello_Yi', 'Apparello_Zorro',
    'DankPyon_Adorned_FlatTop', 'DankPyon_Adorned_GreatHelm', 'DankPyon_Adorned_HeavyMailCoif',
    'DankPyon_Headgear_Armet', 'DankPyon_Headgear_ArmetGilded', 'DankPyon_Headgear_ArmetNamed',
    'DankPyon_Headgear_Bascinet_KlappvisierHelmetClosed', 'DankPyon_Headgear_ChainClosedFlatTopHelmet',
    'DankPyon_Headgear_ChainCoif', 'DankPyon_Headgear_ChainCoifClosed', 'DankPyon_Headgear_ChainCoifFull',
    'DankPyon_Headgear_ChainKettleHelmet', 'DankPyon_Headgear_ChainNasalHelmet',
    'DankPyon_Headgear_ChainNasalRedHelmet', 'DankPyon_Headgear_Chain_FlatTopHelmet',
    'DankPyon_Headgear_ClosedBascinetHelmet', 'DankPyon_Headgear_ClosedChain_FlatTopHelmet',
    'DankPyon_Headgear_CultistHood', 'DankPyon_Headgear_GreatHelm', 'DankPyon_Headgear_HeavyBarbrute',
    'DankPyon_Headgear_HeraldicGreatHelm1c', 'DankPyon_Headgear_HeraldicGreatHelm2c',
    'DankPyon_Headgear_HeraldicGreatHelm3c', 'DankPyon_Headgear_HeraldicGreatHelm4c', 'DankPyon_Headgear_Hood',
    'DankPyon_Headgear_HounskullHelmet', 'DankPyon_Headgear_KlappvisorBascinet', 'DankPyon_Headgear_Lindwurm',
    'DankPyon_Headgear_OpenBascinet', 'DankPyon_Headgear_PaddedFlatTopHelmet', 'DankPyon_Headgear_PaddedKettleHelmet',
    'DankPyon_Headgear_PaddedNasalHelmet', 'DankPyon_Headgear_RedBandana', 'DankPyon_Headgear_SalletBellowFace',
    'DankPyon_Headgear_SalletGryphon', 'DankPyon_Headgear_SalletHelmet', 'DankPyon_Headgear_ZweihanderHelm',
    'DankPyon_Headgear_ZweihanderHelmAmboise', 'DankPyon_Headgear_ZweihanderHelmHesse',
    'DankPyon_Headgear_ZweihanderHelmOswin', 'DankPyon_Headgear_ZweihanderHelmSoren',
    'RNApparel_AceCap', 'RNApparel_BackwardsCap', 'RNApparel_Balaclava', 'RNApparel_BalaclavaKeegan',
    'RNApparel_BalaclavaRiley', 'RNApparel_BalaclavaSkully', 'RNApparel_BeanieDivision', 'RNApparel_BeretSOG',
    'RNApparel_BrownCap', 'RNApparel_ChickenHatMGSV', 'RNApparel_CryeAirframeHelmet_Tan', 'RNApparel_FASTHelmetBlack',
    'RNApparel_FASTHelmetMulticam', 'RNApparel_FASTHelmetPMC', 'RNApparel_GP5Gasmask',
    'RNApparel_HunterReactiveHelmet', 'RNApparel_K63Helmet', 'RNApparel_K63HelmetOpen', 'RNApparel_LegendCap',
    'RNApparel_LynxTHelmet', 'RNApparel_LynxTHelmetOpen', 'RNApparel_M1Helmet', 'RNApparel_M81Boonie',
    'RNApparel_M81Cap', 'RNApparel_M81Tuque', 'RNApparel_MAGACap', 'RNApparel_MASKA1Helmet',
    'RNApparel_MICHHelmet_DPM', 'RNApparel_MICHHelmet_Tan', 'RNApparel_MilitaryCap_DCU',
    'RNApparel_MilitaryCap_M81cam', 'RNApparel_MilitaryCap_Multicam', 'RNApparel_MulticamBoonie',
    'RNApparel_MulticamCap', 'RNApparel_MulticamTuque', 'RNApparel_NomadCap', 'RNApparel_PASGTDCUHelmet',
    'RNApparel_PASGTM81Helmet', 'RNApparel_PTABravoHelmetBlack', 'RNApparel_PTABravoHelmetOperator',
    'RNApparel_PatchCap', 'RNApparel_PlainBoonie', 'RNApparel_PunisherCap', 'RNApparel_ShemaghBlank',
    'MCO_CoastalHood', 'MCO_Garland',
)
for _name, _defs in {
        'Beret': ('VAE_Headgear_Beret', 'Apparello_Beret', 'RNApparel_Beret'),
        'PowerArmorHelmet': ('VAE_Headgear_RoyalSiegeHelmet', 'VFEE_Apparel_DeserterHelmet'),
        'WarMask': ('VAE_Headgear_StoneWarMask', 'Apparello_Mojo', 'Apparello_Mojotwo'),
        'SimpleHelmet': ('VAE_Headgear_TrooperHelmet',),
        'GasMask': ('VPE_Apparel_EltexMask', 'RNApparel_4A1Gasmask', 'RNApparel_GTAHalfMask'),
        'VacsuitHelmet': ('VAE_Headgear_HAZMATMask',),
        'CowboyHat': ('VFES_Headgear_Sombrero',),
        'AuthorityCap': ('VIEHAR_Apparel_MilitaryCap',),
        'HatHood': ('AG_Forsaken_Hood', 'AG_Forsaken_Hood_Child', 'Apparello_Hoood', 'RNApparel_NewGhillieHood'),
        'Crown': ('VFEM2_Apparel_KingsCrown',),
        'CE_PlateHelmet': ('VFEM2_Apparel_PlateHelmetHeavy', 'DankPyon_Headgear_WolfBascinet'),
        # VFE Settlers' bandana is worn over the mouth (Teeth), which the builder doesn't take: the cloth mask.
        'ClothMask': ('VFES_Headgear_Bandana', 'RNApparel_BandanaRed', 'RNApparel_BandanaTan'),
        'Scarf': ('Apparello_Bandit',),
        'BowlerHat': ('Apparello_Fedora',),
        'VisageMask': ('Apparello_Raideroos',),
        'Shadecone': ('Apparello_Tradecone',),
        'Tuque': ('RNApparel_Beanie',),
        }.items():
    STANDS_FOR[_name] = STANDS_FOR.get(_name, ()) + _defs
for _name, _defs in STANDS_FOR.items():
    GARMENT_PROPS.setdefault(_name, {})['stands_for'] = ' '.join(_defs)
# Garments that keep the weights on them: loose ones standing well off the skin, which on the body's weights stretch
# badly (a long skirt would follow each thigh and tear between the legs). Every other garment's are ignored.
KEEP_WEIGHTS = ('Duster', 'TribalA', 'Parka', 'Cape', 'Robe', 'RobeRoyal', 'Burka', 'LabCoat', 'Skeleton') + SKIRTS + DRESSES
# Of those, the ones cut from the body's own faces (a tunic, a coat's top) with a skirt or hood of their own built on: the
# faces on the skin always take the body's weights as they are now (body_cut_weights), so a re-weighted body can't leave
# them bending as the skin used to (the tribalwear's bodice went with the raised arm and the chest came through it). On
# the skin is within BODY_CUT_BAND of the distance off it most of the garment's vertices share (the make script's offset).
BODY_CUT = ('Duster', 'TribalA', 'Robe', 'RobeRoyal', 'Burka', 'LabCoat') + SKIRTS + DRESSES
BODY_CUT_BAND = 1.25
# Textured garments: a garment with a UV map and an image on its material's Base Color is drawn with that image. It is
# written as garment_<name>.png, at most TEXTURE_SIZE pixels across, opaque unless the garment has the custom property
# "cutout" (then cut out below alpha 0.5, as the hair is). In the game it is tinted by the apparel's colour if the apparel
# is made from stuff or has been dyed, else drawn as it is (power armour); the custom property "tint" (true or false)
# decides instead. With the custom property "tint_mask" (true) the image keeps its alpha, which is then not a cut-out but how
# much of that colour each pixel takes (0: none, so buttons, zips and buckles keep their painted colour; the tailor writes
# it, tailor.py's Canvas.keep); the file gets a tint_mask line.
TEXTURE_SIZE = 1024
# Hiding whole parts of the body (armour, full helmets): the garment's custom property "hide_groups" names vertex groups
# of the body (comma separated; bone groups work too). A body triangle whose three corners are all in one of them at
# HIDE_GROUP_WEIGHT or more is left out while it is worn, as well as what lies under it. The game also leaves the hair off
# when a worn garment hides most of the scalp, and the face layers when it hides most of the face; the custom properties
# "hide_hair" and "hide_face" (true or false) decide instead; "hide_hair" can also be "tuck": the hair is cut where the
# garment ends and comes out from under it (Source/HairUnderHat.cs), for what rides the head bone, or "squash": pushed
# inside it, showing only where it is open (a hood's face and hem; Source/HairUnderGlass.cs). The custom properties "hide_body" and "hide_head" (true)
# hide the body's mesh parts HIDE_BODY and HIDE_HEAD whole (walk.BODY_PARTS, told apart once joined by their
# walk.PART_GROUP groups; body armour, a full helmet). A garment with "hide_body" also
# leaves out the garments worn under it (on a lower apparel layer, covering a body part group it covers), so a shirt
# can't poke through armour; the custom property "hide_clothes" (true or false) decides instead.
HIDE_GROUP_WEIGHT = 0.5
HIDE_BODY = 'Body'
HIDE_HEAD = 'Head'
# Hard armour: a garment with the custom property "hard" keeps its own shape through the body types and genders. Each
# vertex only moves as its bones do (the middle of each bone, by its weights), so a plate stays on a limb that a key
# moves (a Hulk's wider shoulders) without growing or shrinking with the flesh. Keys in HARD_FITTED are fitted from the
# body as on any garment (a smaller head takes a smaller helmet).
# Armoured too: that key is a suit's volume, made for the armour over it to follow (by its bones alone, the plates only
# moved apart with the wider shoulders, the suit no bigger).
HARD_FITTED = ('shrinkhead', 'armoured')   # lower case: matched without regard to case, as the rig's key has been spelt both ways
# Hard body armour on a body style (2026-12-12, Maru): moved by its bones' middles, the power armour's collar (on the
# head bone) rose with the Humanoid's head and its chest less, so the plates between were drawn in to the neck, a pinch
# round the collar and shoulders. Fitting from the skin as soft garments are tore plates that stand off it. So a style
# key (and its corrections, Humanoid_Hulk...) is fitted as a whole body: each point carried by the skin under it onto the
# style's body as the game draws it (with its head, ShrinkHead at the style's shrink; a correction on top of its plain
# key), keeping its gap; the moves smoothed STYLE_FIT_PASSES times over the garment, so neighbouring plates move
# together; kept at least STYLE_FIT_KEEP cells off the skin (or its own gap if less); a separate piece or part_weights
# piece (a launcher, a booster) moved whole. A garment's own key by that name still wins (a hand edit). Applies to hard
# garments with hide_body (suits of armour), or any garment whose custom property "style_fit" says so (true or false).
# Before: worst 1% of the power armour's upper triangles stretched 1.97x, 8 vertices under the skin; after: 1.54x, none.
# Only when the environment has M3AT_STYLE_FIT=1 (Maru, 2026-12-12: each garment carries its own keys, to edit): an
# export made so writes the fitted keys, and anim_scripts/style_keys_to_glb.py puts them into the garments' .glb files
# as their own, which every export then takes as they are. Run it again after the body style changes.
STYLE_FIT_PASSES = 30
STYLE_FIT_KEEP = 0.03   # cells
STYLE_FIT = os.environ.get('M3AT_STYLE_FIT') == '1'
# With M3AT_STYLE_REFIT=1 as well, a garment's own style keys are passed over and fitted again (after the body style
# changes, to write them back with style_keys_to_glb.py; 2026-12-12, the Humanoid head lowered and its neck narrowed).
STYLE_REFIT = STYLE_FIT and os.environ.get('M3AT_STYLE_REFIT') == '1'

def style_fit_wanted(props, hard):
    if not STYLE_FIT:
        return False
    if 'style_fit' in props:
        return bool(props.get('style_fit'))
    return hard and bool(props.get('hide_body', False)) and not props.get('held', False) and not props.get('bone')

# Footwear on a body style (a garment whose property "style_carry" is set): its style key (not the style's corrections) is
# each point carried by the skin triangle under it at rest, at its own gap along that triangle's new normal, and nothing
# more. The plain fit's push back out of the reshaped skin snapped half the shoe's points to the nearest skin of the
# Humanoid's longer, taller foot, which jumps between faces: folds down the sides (46 of 95 points a foot off their skin
# by up to 0.034 cells). With "hem", each open ring (the top) then keeps the heights it has at rest, raised by its mean
# rise, and is laid back on the reshaped skin at its gap: it sits across the band from the foot's top ring (barely moved
# on Humanoid) to the ankle ring (lifted 0.046 cells), and carried it climbed with the band, most at the front, where it
# lies highest up it (2026-12-12, Maru: the tongue's front went up far too high; 0.135 cells at the front, 0.086 at the
# heel, against the chibi's 0.113 and 0.104). Then its moves are smoothed along it STYLE_CARRY_HEM times. (Giving the
# ring inside it a share of the change pulled that ring down into the Humanoid's flat instep, and the skin showed through.)
# With "cuffs" (trousers), only open rings lower than STYLE_CARRY_LOW (rig units at rest; the ankle's are about 2.5,
# the knee about 9) are carried, and only their points are taken; the rest of the garment keeps its fit. They aren't
# levelled: the cuff is on a ring of the body's own (trouser_cuff, the cuff ring cut 2026-12-13), which the shoes share.
STYLE_CARRY_HEM = 6
STYLE_CARRY_LOW = 6.0

def vertex_normals(places):
    out = [Vector() for _ in places]
    for i, j, k in rest_tris:
        n = (places[j] - places[i]).cross(places[k] - places[i])
        for v in (i, j, k):
            out[v] += n
    return [n.normalized() for n in out]

def style_carried(deltas, g_rest, over, place, hem, low=None):
    """The moves (see STYLE_CARRY), and the vertices on the rings levelled (low given: on the low rings, not levelled)."""
    shape = [p + d for p, d in zip(rest, deltas)]
    was_out, now_out = vertex_normals(rest), vertex_normals(shape)
    first = {}
    for v, k in enumerate(place):
        first.setdefault(k, v)
    mv, gaps = [None] * len(first), [0.0] * len(first)
    for k, v in first.items():
        tri, bw = over[v]
        # Over a body vertex: along the skin's own way out there, not that of whichever triangle beside it was found
        # nearest, so two garments on one ring (the trousers' cuff over the shoe) stay one outside the other.
        corner = next((i for i, x in zip(tri, bw) if x > 0.999), None)
        if corner is not None:
            gaps[k] = (g_rest[v] - rest[corner]).dot(was_out[corner])
            mv[k] = shape[corner] + now_out[corner] * gaps[k] - g_rest[v]
            continue
        a, b, c = (rest[i] for i in tri)
        loc = a * bw[0] + b * bw[1] + c * bw[2]
        gap = gaps[k] = (g_rest[v] - loc).dot((b - a).cross(c - a).normalized())
        a, b, c = (shape[i] for i in tri)
        mv[k] = a * bw[0] + b * bw[1] + c * bw[2] + (b - a).cross(c - a).normalized() * gap - g_rest[v]
    if hem:
        # (open edges: those of one triangle, by place)
        count = {}
        for t in hem:
            for x, y in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                x, y = place[x], place[y]
                if x != y:
                    e = (min(x, y), max(x, y))
                    count[e] = count.get(e, 0) + 1
        ring = {}
        for (x, y), n in count.items():
            if n == 1:
                ring.setdefault(x, []).append(y)
                ring.setdefault(y, []).append(x)
        tree = BVHTree.FromPolygons(shape, rest_tris)
        seen, levelled = set(), set()
        for start in list(ring):
            if start in seen:
                continue
            loop, todo = [], [start]
            while todo:
                k = todo.pop()
                if k not in seen:
                    seen.add(k)
                    loop.append(k)
                    todo += ring[k]
            if low is not None and sum(g_rest[first[k]].z for k in loop) / len(loop) > low:
                for k in loop:
                    del ring[k]
                continue
            levelled.update(loop)
            if low is not None:
                for k in loop:   # (the cuff is on a ring of the body's, and stays on it)
                    del ring[k]
                continue
            rise = sum(mv[k].z for k in loop) / len(loop)   # (Blender's z is up)
            for k in loop:
                v = first[k]
                q = g_rest[v] + mv[k]
                q.z = g_rest[v].z + rise
                loc, _, ti, _ = tree.find_nearest(q)
                a, b, c = (shape[i] for i in rest_tris[ti])
                mv[k] = loc + (b - a).cross(c - a).normalized() * gaps[k] - g_rest[v]
        for _ in range(STYLE_CARRY_HEM):
            mv = [m * 0.5 + sum((mv[j] for j in ring[k]), Vector()) / len(ring[k]) * 0.5 if k in ring else m
                  for k, m in enumerate(mv)]
    else:
        levelled = set()
    return [mv[place[v]] for v in range(len(g_rest))], {v for v in range(len(g_rest)) if place[v] in levelled}

def style_parts(name):
    """(style, None) for a body style's key, (style, plain key) for one of its corrections, else None."""
    if name in BODY_STYLES:
        return name, None
    for style in BODY_STYLES:
        if name.startswith(style + '_') and name[len(style) + 1:] in body_keys:
            return style, name[len(style) + 1:]
    return None

def shrink_key_name():
    return next((k for k in body_keys if k.lower() == 'shrinkhead'), None)

def style_fitted(name, g_rest, over, outward, place, near, pieces, fit_of, cache):
    """A hard armour's move in a body style key or a correction of one (STYLE_FIT): the move from the shape the game
    draws without it to the shape with it, each fitted whole from the skin (style_soft), less the garment's other keys'."""
    style, plain = style_parts(name)
    shrink = float(BODY_STYLES[style].get('shrink', 0.0))
    sk = shrink_key_name()
    base = [style]
    if sk and shrink:
        base.append((sk, shrink))
    def soft(keys):
        tag = tuple(keys)
        if tag not in cache:
            cache[tag] = style_soft(keys, g_rest, over, outward, place, near, pieces)
        return cache[tag]
    whole = soft(base)
    if plain is None:
        less = [shrink * d for d in fit_of(sk)] if sk and shrink else [Vector()] * len(g_rest)
        return [w - l for w, l in zip(whole, less)]
    corrected = soft(base + [plain, name])
    mine = fit_of(plain)
    return [c - w - m for c, w, m in zip(corrected, whole, mine)]

def style_soft(keys, g_rest, over, outward, place, near, pieces):
    """Each garment vertex's move from rest onto the body with these keys (names, or (name, amount)): see STYLE_FIT."""
    shape = list(rest)
    for k in keys:
        name, amount = (k, 1.0) if isinstance(k, str) else k
        shape = [p + d * amount for p, d in zip(shape, body_keys[name])]
    first = {}
    for v, k in enumerate(place):
        first.setdefault(k, v)
    n = len(first)
    mv, gaps = [None] * n, [0.0] * n
    for k, v in first.items():
        tri, bw = over[v]
        loc = sum((rest[i] * w for i, w in zip(tri, bw)), Vector())
        off = g_rest[v] - loc
        gap = off.length if off.dot(outward[v]) >= 0 else -off.length
        a, b, c = (shape[i] for i in tri)
        q = a * bw[0] + b * bw[1] + c * bw[2]
        mv[k] = q + (b - a).cross(c - a).normalized() * gap - g_rest[v]
        gaps[k] = gap
    for _ in range(STYLE_FIT_PASSES):
        mv = [m * 0.5 + sum((mv[j] for j in near[k]), Vector()) / len(near[k]) * 0.5 if near[k] else m
              for k, m in enumerate(mv)]
    tree = BVHTree.FromPolygons(shape, rest_tris)
    for k, v in first.items():
        q = g_rest[v] + mv[k]
        loc, _, ti, _ = tree.find_nearest(q)
        a, b, c = (shape[i] for i in rest_tris[ti])
        nrm = (b - a).cross(c - a).normalized()
        least = min(gaps[k], STYLE_FIT_KEEP / scale) if gaps[k] > 0 else gaps[k]
        if nrm.dot(q - loc) < least:
            mv[k] = loc + nrm * least - g_rest[v]
    # (the pieces apart from the main shell, and part_weights pieces, whole)
    root = list(range(n))
    def find(a):
        while root[a] != a:
            root[a] = root[root[a]]
            a = root[a]
        return a
    for k in range(n):
        for j in near[k]:
            root[find(j)] = find(k)
    groups = {}
    for k in range(n):
        groups.setdefault(find(k), []).append(k)
    solid = sorted(groups.values(), key=len, reverse=True)[1:]
    solid += [sorted({place[i] for i in piece}) for piece in pieces.values()]
    for group in solid:
        mean = sum((mv[k] for k in group), Vector()) / len(group)
        for k in group:
            mv[k] = mean
    return [mv[place[v]] for v in range(len(g_rest))]

# Keys always fitted from the body, whatever a garment has of its own by that name. The make scripts (make_from_groups,
# make_duster, make_parka, ...) write a copy of each body key into the garment as the body had it then, which then
# counts as a hand fix and wins; when the body's Thin, Fat and Hulk were made stronger (Hulk about three times, over the
# whole body) those copies stayed as they were, and a basic shirt or the body fitted anew came out through a jacket or
# duster still on the old ones. A garment whose GARMENT_PROPS (or custom property) "own_keys" names keys keeps its own of
# those (comma separated, any case).
ALWAYS_FITTED = ('thin', 'fat', 'hulk')   # lower case
# A garment's own key that is a copy of the body's (the make scripts and loop_cut.py write one of each) goes stale when
# the body's key changes after the garment was built, and wins over the body's all the same (2026-12-14: the hip ring's
# keys held an old Basis, and 29 garments' copies with them). For body-faced garments a fresh copy follows the body
# more closely than the fit, so they are kept, and checked for the mark a Basis moved under them leaves: a vertex within
# STALE_NEAR cells of the skin whose own move is off the body's move under it (the place the fit reads) by the same
# amount, over STALE_OFF, in STALE_BODY_KEYS or more different keys (within STALE_SAME of each other), named in one STALE line a
# garment. A copy only off the body's by small amounts that differ key to key (an edge, a collar, a hand tweak; 0.004
# to 0.019 cells in the installed set) isn't a stale Basis and isn't named. Refresh with fix_stale_garment_keys.py or a
# rebuild.
STALE_BODY_KEYS = 4  # keys (the body's check, below, too)
STALE_NEAR = 0.02    # cells
STALE_OFF = 0.002    # cells
STALE_SAME = 0.0005  # cells
stale_devs = {}      # vertex: [(key, its own move less the body's under it, cells)] for the garment being written

def stale_copy(name, mine, deltas, over, gap):
    # (keys identical to each other count once: the trousers' six Humanoid corrections are one style fit, so its
    # difference from the body's corrections came out "alike in six keys")
    same = hash(tuple(round(c, 6) for d in mine for c in d))
    for v, d in enumerate(gap):
        if d * scale < STALE_NEAR:
            off = (mine[v] - sum((deltas[i] * w for i, w in zip(*over[v])), Vector())) * scale
            if off.length > STALE_OFF:
                stale_devs.setdefault(v, []).append((same, off))

def stale_report(garment):
    found = []
    for v, offs in stale_devs.items():
        best = max((len({k for k, o in offs if (o - a).length < STALE_SAME}), a.length) for _, a in offs)
        if best[0] >= STALE_BODY_KEYS:
            found.append((v, best[0], best[1]))
    stale_devs.clear()
    if found:
        found.sort(key=lambda f: -f[2])
        print('STALE %s: %d vertices off the body alike in %d or more of its own keys, as copies made on a Basis since '
              'moved (up to %.4f cells; vertex %s)' % (garment, len(found), STALE_BODY_KEYS, found[0][2],
                                                     ' '.join('%d' % f[0] for f in found[:12])))

# A fitted key on what hangs clear of the body (a skirt, a coat's tail, a parka's puff) is smoothed over the garment, as
# each vertex following the patch of body nearest it pulled a skirt's neighbours over the two thighs apart or folded them
# together (edges a tenth or three times their length in Fat). Only over the legs (by the body's weights on HANG_BONES
# under it), as what stands off the trunk (a parka) has to keep the belly's growth, which smoothing spread round it.
# Nothing within HANG_FROM cells of the skin is touched, so what lies on the body keeps its fit; from HANG_FULL off it
# is smoothed fully, HANG_PASSES times.
HANG_BONES = ('thigh', 'shin', 'foot', 'toe')   # bone names starting with these
HANG_NOT = ('shoulder', 'upper_arm', 'forearm', 'hand', 'palm', 'thumb', 'f_')   # nor where the garment's own weights are half or more on these
HANG_FROM = 0.02
HANG_FULL = 0.05
HANG_PASSES = 30
HANG_KEEP = 0.03   # cells: the least a smoothed vertex is kept off the reshaped body (its own gap if less)
# A fitted key's dents filled: where a vertex's move falls behind its neighbours' mean (along the skin's outward way under
# it), it is lifted that share of the way toward it, FILL_PASSES times; never pulled in. Cloth bridges a crease the body
# deepens (the cleft between the buttocks in Fat, which the skin-tight tribalwear and the robe's back sank 0.06 cells into),
# where following each vertex's patch of skin pressed it in.
FILL_SHARE = 0.5
FILL_PASSES = 8
BURIED = 0.005   # cells: a garment vertex this far under the skin at rest is buried, and a key never pushes it out (write_garment)
BRIDGE_BONES = ('thigh',)   # with walk.HIPS: where bridged() lifts a garment out of the body's creases
BRIDGE_SLACK = 0.004   # cells: a curve in no deeper than this is left (the garment's own shape)
BRIDGE_SHARE = 0.5
BRIDGE_PASSES = 30
FILL_WAY_PASSES = 4   # the outward ways averaged over neighbours this many times first
# Glass visors: a garment's triangles on a material named VISOR (any case, ".001" and so on after it allowed) are its
# glass, written as visor lines and drawn see-through in the game (SkinnedFigure.DrawVisor). They hide nothing of the
# body, so the face behind them is drawn (and the face layers, which go by how much of the face is hidden).
VISOR = 'visor'
# Cut-out parts: a garment's triangles on a material named UNLINED (any case) are left out of its outline shell (written
# as unlined lines), as the shell can't follow what the image's alpha cuts away (the skeleton's painted ribs, hands and
# feet): their outline is painted in the image instead.
UNLINED = 'unlined'
HIDE_REACH = 0.04        # cells: the body under a garment this close (outside it, or inside where it already pokes through) is left out while it is worn
HIDE_LOOK = 0.25         # cells: how far out from the skin the garment must lie in front of it to hide it, so an opening (an open coat's chest, a collar) shows skin

out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
os.makedirs(out, exist_ok=True)
MTL = os.path.basename(out) + '.mtl'
# --fit (anywhere after the output folder): also check how far each garment sinks into the body in every frame (the FIT
# lines). It writes nothing the game reads and takes a couple of minutes, so it is left out unless asked for: run it after
# changing a garment or the body.
CHECK_FITS = '--fit' in sys.argv[sys.argv.index('--') + 2:]
# --only-clips NAMES (after the output folder; comma-separated, shell wildcards: --only-clips carried_bridal,work_*): bakes
# only the clips named (and idle, which clip_pass measures every hand's roll against) and puts them into the output
# folder's anim.txt in place of the ones there, every other clip and line kept as it was; writes nothing else (no skin,
# garments, rig, OBJ frames or clip.txt). Minutes, not the whole export's 40, and it ships no other work in walk.py: a
# full export bakes every clip from walk.py as it stands, other sessions' unfinished work too (dev_notes/clips.md). The
# anim.txt before it is kept in Models/unused (anim_before_only_<time>.txt). It says how far each clip it put in moved,
# and which lines it kept that walk.py would now write otherwise (weapon, holster, gear lines...: a full export's work).
# A clip's tool line goes with it (work_<kind>), as do a gym clip's prop lines; the shield draws need the garments, so
# they can't be baked alone. ./export_clips.sh wraps it for the mod's folder.
_after = sys.argv[sys.argv.index('--') + 2:]
ONLY = [p for p in _after[_after.index('--only-clips') + 1].split(',') if p] if '--only-clips' in _after else None
# --no-clips: writes skin.txt, rig.txt, the garments, ears, tails and horns, then stops, without baking a clip (the slower
# half, and the half a body or garment change doesn't need): the output folder's anim.txt, clip.txt and frames stay as
# they are, and hide_edges.py is run against that anim.txt (so it must be there; copy the mod's in for a new folder).
# Not with --fit (it measures the garments in the clips' frames) or --only-clips. ./export_clips.sh bakes clips alone.
NO_CLIPS = '--no-clips' in _after
# --resume: a run stopped part way (the memory guard, 2026-12-12) picks up where it stopped: a garment whose file is
# there, written whole (each goes to a .part file first) after the .blend, the scripts and its own .glb last changed, by
# a run with the same arguments and M3AT_ settings (RESUME_MARK), is kept as written, not done again. Shields and
# SEAMS garments are always written (the clips and other garments take numbers from writing them). A kept garment
# has no FIT line.
RESUME = '--resume' in _after
RESUME_MARK = '.export_args'
if NO_CLIPS and (CHECK_FITS or ONLY is not None):
    raise SystemExit('--no-clips: not with --fit (it needs the clips\' frames) or --only-clips')
if NO_CLIPS and not os.path.exists(os.path.join(out, 'anim.txt')):
    raise SystemExit('--no-clips: no anim.txt in %s for hide_edges.py to read (copy the mod\'s in)' % out)
_mark = repr(sorted(a for a in _after if a != '--resume')) + repr(sorted((k, v) for k, v in os.environ.items() if k.startswith('M3AT_')))
_mark_path = os.path.join(out, RESUME_MARK)
RESUME_OK = RESUME and os.path.exists(_mark_path) and open(_mark_path).read() == _mark
if RESUME and not RESUME_OK:
    print('RESUME nothing kept: no earlier run here with the same arguments and M3AT_ settings')
with open(_mark_path, 'w') as _f:
    _f.write(_mark)
ONLY_MATCHED = set()

def wanted(clip):
    """Whether this export puts the clip into anim.txt (always, without --only-clips)."""
    if ONLY is None:
        return True
    hit = [p for p in ONLY if fnmatch.fnmatchcase(clip, p)]
    ONLY_MATCHED.update(hit)
    return bool(hit)

def baked(clip):
    """Whether this export bakes the clip: those it puts in, and idle (clip_pass measures the hands against it)."""
    return wanted(clip) or clip == 'idle'

if ONLY is not None:
    if not ONLY or CHECK_FITS:
        raise SystemExit('--only-clips needs clip names, and not --fit (a garment check: a full export)')
    if any(fnmatch.fnmatchcase('shield_draw_x', p) for p in ONLY):
        raise SystemExit('--only-clips: the shield draws (shield_draw_*) take their shield\'s edge from the garments; use a full export')
    if not os.path.exists(os.path.join(out, 'anim.txt')):
        raise SystemExit('--only-clips: no anim.txt in %s to put the clips into' % out)
    ONLY_T0 = time.time()
rig = walk.arm
# The bones the clips pose (walk.py's): every other deforming bone is a helper of the rig's own (Models/v2body.blend's
# crease, lift, roll and push bones), worked out in the game from rig.txt (export_rig.py), so anim.txt has no turns for it.
import export_rig
CLIP_BONES = set(walk.stand_pose()) | set(walk.FINGERS)

def import_garments(paths):
    """Brings in garments kept as their own .glb files: each mesh in them is put on the rig as one drawn in the .blend
    is (an Armature modifier on it, so it takes the body's weights, whatever weights the file has, unless it is in KEEP_WEIGHTS). A file with
    one mesh names it after the file, its first letter made a capital (duster.glb is the garment Duster, for
    Apparel_Duster); one with more keeps their own names. One already in the .blend by that name is replaced. Each must
    be exported from the rest pose, where it sits on the body in the .blend, with its shape keys if it has its own."""
    for path in paths:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)   # else a skinned file brings a bone shape mesh
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new if o.type == 'MESH']
        for o in meshes:
            name = os.path.splitext(os.path.basename(path))[0] if len(meshes) == 1 else o.name
            name = name[:1].upper() + name[1:]
            old = bpy.data.objects.get(name)
            if old is not None and old not in new:
                bpy.data.objects.remove(old)
            o.name = name
            world = o.matrix_world.copy()
            o.parent = rig
            o.matrix_world = world
            for m in [m for m in o.modifiers if m.type == 'ARMATURE']:   # a rig the file brought along
                o.modifiers.remove(m)
            o.modifiers.new('Armature', 'ARMATURE').object = rig
            print('GLB %s from %s' % (name, path))
        for o in new:
            if o.type != 'MESH':
                bpy.data.objects.remove(o)

# The garment .glb files: those in GARMENT_FOLDER, and any named (or any folder of them) after the output folder.
GARMENT_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Models', 'garments')
# M3AT_GARMENTS: another folder in its place, for a body the installed garments weren't made on (the v2 body's
# loop-cut set, export_v2.sh).
GARMENT_FOLDER = os.environ.get('M3AT_GARMENTS') or GARMENT_FOLDER
glbs = []
for a in [GARMENT_FOLDER] + sys.argv[sys.argv.index('--') + 2:]:
    if os.path.isdir(a):
        glbs += sorted(os.path.join(a, f) for f in os.listdir(a) if f.lower().endswith('.glb'))
    elif a.lower().endswith('.glb'):
        glbs.append(os.path.abspath(a))
# The body is picked before the garments come in, as an imported garment can have more vertices than the body.
# The pinned face frame, read before the join takes the Head away.
_head_part = bpy.data.objects.get(HIDE_HEAD)
FACE_PIN = (_head_part.get(FACE_CHIN_PROP), _head_part.get(FACE_TOP_PROP)) if _head_part is not None else (None, None)
FIGURE_TOP_PIN = _head_part.get(FIGURE_TOP_PROP) if _head_part is not None else None
body = walk.join_body()
if ONLY is None:
    import_garments(glbs)

skinned = walk.skinned_meshes()
garments = [o for o in skinned if o is not body]
if ONLY is not None:   # (nothing of theirs is written, and each frame would pose them too)
    for o in garments:
        o.hide_viewport = True
    garments = []
for o in skinned:
    if o.mode != 'OBJECT':   # a mesh saved in Edit Mode skips its Armature modifier: every frame would come out in the rest pose
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode='OBJECT')
    if o.data.shape_keys:   # exported in the base shape; the keys go out as moves
        for k in o.data.shape_keys.key_blocks:
            k.value = 0.0
sc = bpy.context.scene

def posed_triangles():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    mw = body.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    normals = [(mw.to_3x3() @ v.normal).normalized() for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    ev.to_mesh_clear()
    return verts, normals, tris

def head_frame():
    """The head bone's place and turn as posed now (world units, the rig's scale left out): x the figure's left, y up
    the head, z the way it faces."""
    loc, turn, _ = (rig.matrix_world @ rig.pose.bones[walk.HEAD].matrix).decompose()
    return loc, turn

def in_head(p, frame):
    loc, turn = frame
    return turn.inverted() @ (p - loc)

def write_obj(path, verts, tris, scale):
    with open(path, 'w') as f:
        f.write('# M3AT: %s. One unit = one map cell, +Y up, -Z = the way the figure faces.\n' % os.path.basename(path))
        f.write('mtllib %s\nusemtl %s\n' % (MTL, MATERIAL))
        for v in verts:
            f.write('v %.4f %.4f %.4f\n' % (-v.x * scale, v.z * scale, v.y * scale))
        for a, b, c in tris:
            f.write('f %d %d %d\n' % (a + 1, c + 1, b + 1))   # reversed: IsoRim's z flip on loading reverses it back

def find_face(verts, tris):
    """The triangles of the face (standing pose), their texture coordinates by vertex, and the head's middle in the
    head frame."""
    group = body.vertex_groups.get(FACE_GROUP)
    head_group = body.vertex_groups[walk.HEAD].index
    bone_groups = {g.index for g in body.vertex_groups if g.name in rig.data.bones}
    def on_head(i):
        # The bone that moves the vertex most is the head's (groups that are not bones, such as selections, left out).
        gs = [g for g in body.data.vertices[i].groups if g.group in bone_groups]
        return bool(gs) and max(gs, key=lambda g: g.weight).group == head_group
    def chosen(i):
        if group is not None:
            return any(g.group == group.index and g.weight > 0.5 for g in body.data.vertices[i].groups)
        return on_head(i)
    frame = head_frame()
    local = [in_head(v, frame) for v in verts]
    head = [local[i] for i in range(len(verts)) if on_head(i)]
    chin, top = min(p.y for p in head), max(p.y for p in head)
    global face_shift
    face_shift = (0.0, 0.0)
    if FACE_PIN[0] is not None and FACE_PIN[1] is not None:
        face_shift = (FACE_PIN[0] - chin, FACE_PIN[1] - top)
        print('SKIN face frame pinned: chin %.4f top %.4f (the head measures %.4f, %.4f)' % (FACE_PIN[0], FACE_PIN[1], chin, top))
        chin, top = FACE_PIN
    height = top - chin
    face = []
    for t in tris:
        if not all(chosen(i) for i in t):
            continue
        a, b, c = (local[i] for i in t)
        n = (b - a).cross(c - a)
        if n.length > 1e-9 and n.normalized().z > FACE_FACING:
            face.append(t)
    # Seen from the front, the viewer's right is the figure's left (+x).
    uvs = {}
    for t in face:
        for i in t:
            p = local[i]
            uvs[i] = (0.5 + p.x / (FACE_SPAN * height), EYE_V + (p.y - chin - FACE_EYES * height) / (FACE_SPAN * height))
    return face, uvs, Vector((0.0, (chin + top) / 2, 0.0))

def write_face(path, verts, normals, scale):
    """The face patch as posed now, lifted off the head, and the head's middle (the game grows each face layer a
    little further out from it) on a "# centre" line."""
    loc, turn = head_frame()
    centre = loc + turn @ face_middle
    used = sorted(face_uvs)
    index = {v: n + 1 for n, v in enumerate(used)}
    lift = FACE_LIFT / scale
    with open(path, 'w') as f:
        f.write('# M3AT: %s, the face patch of the frame of the same name (FaceLayers.cs).\n' % os.path.basename(path))
        f.write('# centre %.4f %.4f %.4f\n' % (-centre.x * scale, centre.z * scale, centre.y * scale))
        for i in used:
            v = verts[i] + normals[i] * lift
            f.write('v %.4f %.4f %.4f\n' % (-v.x * scale, v.z * scale, v.y * scale))
        for i in used:
            f.write('vt %.4f %.4f\n' % face_uvs[i])
        for a, b, c in face_tris:
            f.write('f %d/%d %d/%d %d/%d\n' % (index[a], index[a], index[c], index[c], index[b], index[b]))

def write_frame(name, scale, files=True):
    """Checks the pose now against the skinning and the garments and keeps its bone moves for anim.txt; with files, also
    writes it as <name>.obj and face_<name>.obj for the baked figure."""
    global skin_worst
    verts, normals, tris = posed_triangles()
    if files:
        write_obj(os.path.join(out, name + '.obj'), verts, tris, scale)
        write_face(os.path.join(out, 'face_' + name + '.obj'), verts, normals, scale)
    ks = skin_matrices()
    skin_worst = max(skin_worst, skin_error(ks, verts))
    if CHECK_FITS:
        check_fits(ks, verts, name)
    clip_frames.append(ks)
    return tris

# The skinned figure (SkinnedFigure.cs): the body once, in its rest pose with its bone weights (skin.txt), and every frame
# as one move per bone (anim.txt), which the game blends and applies itself. So a new garment needs one mesh, not one per
# frame. Both files are in the game's model space: Blender's (x, y, z) -> (-x, z, -y), the OBJ files' axes with z already
# flipped, and the triangles in the same order as the OBJ files.
GAME = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
deform = [b.name for b in rig.data.bones if b.use_deform]
# The clip bones first, so anim.txt's frames need lines for those alone (its keyed line); the helpers after.
deform = [n for n in deform if n in CLIP_BONES] + [n for n in deform if n not in CLIP_BONES]
KEYED = sum(1 for n in deform if n in CLIP_BONES)
bone_index = {n: i for i, n in enumerate(deform)}
RIG_HELPERS = export_rig.has_helpers(rig, deform, CLIP_BONES)
if RIG_HELPERS:
    # Baked with the helpers muted and at rest: the game puts their work back on whatever pose it ends up with.
    export_rig.neutral(rig, CLIP_BONES)
    print('EXPORT rig with helpers: %d clip bones, %d helper bones deforming (%s)'
          % (KEYED, len(deform) - KEYED, ', '.join(n for n in deform[KEYED:])))
skin_worst = 0.0
clip_frames = []

def to_game(v):
    return Vector((-v.x, v.z, -v.y)) * scale

def skin_matrices():
    """Each deforming bone's move from the rest pose to the pose now (world space), as the Armature modifier applies it."""
    bpy.context.view_layer.update()
    return [(rig.matrix_world @ rig.pose.bones[n].matrix) @ (rig.matrix_world @ rig.data.bones[n].matrix_local).inverted()
            for n in deform]

def skin_error(ks, verts):
    """The furthest any vertex skinned with ks is from where Blender put it, in cells."""
    worst = 0.0
    for i, ws in enumerate(weights):
        p = Vector()
        for b, w in ws:
            p += (ks[b] @ rest[i]) * w
        worst = max(worst, (p - verts[i]).length)
    return worst * scale

def hairline_points():
    """The Hairline curve's points in order, world space (its first spline: poly, NURBS or Bézier control points), or
    a mesh's loop of edges walked from its first vertex; [] without one."""
    ob = bpy.data.objects.get(HAIRLINE)
    if ob is None:
        return []
    m = ob.matrix_world
    if ob.type == 'CURVE' and ob.data.splines:
        sp = ob.data.splines[0]
        if sp.type == 'BEZIER':
            return [m @ p.co for p in sp.bezier_points]
        return [m @ Vector(p.co[:3]) for p in sp.points]
    if ob.type == 'MESH' and ob.data.edges:
        nxt = {}
        for e in ob.data.edges:
            a, b = e.vertices
            nxt.setdefault(a, []).append(b)
            nxt.setdefault(b, []).append(a)
        order, prev, at = [], None, ob.data.edges[0].vertices[0]
        while at not in order:
            order.append(at)
            ways = [w for w in nxt[at] if w != prev]
            if not ways:
                break
            prev, at = at, ways[0]
        return [m @ ob.data.vertices[i].co for i in order]
    print('WARNING: %s is neither a curve nor a mesh of edges; no hairline written' % HAIRLINE)
    return []

# The body's generation, skin.txt's generation line. Raise it by hand when the body's surface or rest pose moves enough
# that a garment made on the last one could clip or float (a reshape, a cut that moves skin outward; not a re-weighting,
# new edges or vertices moved along the skin): other mods' garments carry the generation they were made on (the
# kit's body line), and M3AT notes in the log any made on an older one. skin.txt's hash changes with every export, so it
# can't say this. dev_notes/garment_scripts.md, Docs/Apparel.md. 1: the body until 2026-12-04; 2: the v2 body
# (Models/v2body.blend: new mesh, joint rings and helper bones), the main one since 2026-12-04.
BODY_GENERATION = 2

def write_skin(path):
    lift = FACE_LIFT / scale
    head = bone_index[walk.HEAD]
    # The head's middle as it is in the rest pose, so the game can move it with the head bone.
    loc, turn = head_frame()
    centre = skin_matrices()[head].inverted() @ (loc + turn @ face_middle)
    with open(path, 'w') as f:
        f.write('# M3AT: the chibi in its rest pose with its bone weights (SkinnedFigure.cs), game model space.\n')
        f.write('# v x y z: a vertex. w bone weight ...: its weights (bones as in anim.txt). f a b c: a triangle.\n')
        f.write('# fv i u v x y z: a face patch vertex, made from vertex i, its texture place and its rest place lifted off the head.\n')
        f.write('# ff a b c: a face patch triangle (vertex numbers). centre x y z: the head\'s middle. head b: the head bone.\n')
        f.write('# generation n: the body\'s generation, raised when it changes enough to move garments made on it (Docs/Apparel.md).\n')
        f.write('generation %d\n' % BODY_GENERATION)
        for v in rest:
            f.write('v %.5f %.5f %.5f\n' % tuple(to_game(v)))
        for ws in weights:
            f.write('w %s\n' % ' '.join('%d %.5f' % bw for bw in ws))
        for a, b, c in rest_tris:
            f.write('f %d %d %d\n' % (a, c, b))
        fixes = normal_fixes(body, NORMAL_FIX)
        if fixes:
            f.write('# nfix i x y z: added to vertex i\'s worked-out normal in every shape (normal_fix.py: a cut\'s creases).\n')
            for i, d in fixes:
                f.write('nfix %d %.5f %.5f %.5f\n' % ((i,) + tuple(d)))
            print('SKIN normal fix on %d vertices' % len(fixes))
        for i in sorted(face_uvs):
            p = to_game(rest[i] + rest_normals[i] * lift)
            f.write('fv %d %.5f %.5f %.5f %.5f %.5f\n' % ((i,) + face_uvs[i] + tuple(p)))
        for a, b, c in face_tris:
            f.write('ff %d %d %d\n' % (a, c, b))
        f.write('centre %.5f %.5f %.5f\n' % tuple(to_game(centre)))
        if face_shift != (0.0, 0.0):
            f.write('# faceframe dchin dtop: the face frame\'s chin and top (the face patch\'s texture places) less the head\'s lowest and highest points, cells.\n')
            f.write('faceframe %.5f %.5f\n' % (face_shift[0] * scale, face_shift[1] * scale))
        f.write('head %d\n' % head)
        scalp_group = body.vertex_groups.get(SCALP_GROUP)
        if scalp_group is not None:
            # By membership, not weight: assigning in Edit Mode with the weight at 0 still puts a vertex in it.
            scalp = [v.index for v in body.data.vertices if any(g.group == scalp_group.index for g in v.groups)]
            f.write('# scalp i ...: the body vertices drawn in the hair colour under hair (the Scalp group).\n')
            f.write('scalp %s\n' % ' '.join(map(str, scalp)))
            print('SKIN scalp: %d vertices from the %s group' % (len(scalp), SCALP_GROUP))
        line = hairline_points()
        if line:
            f.write('# hairline x y z ...: the line the hair\'s walls hang from (the Hairline curve), in order round it.\n')
            f.write('hairline %s\n' % ' '.join('%.5f %.5f %.5f' % tuple(to_game(p)) for p in line))
            print('SKIN hairline: %d points from the %s curve' % (len(line), HAIRLINE))
        # Each key: the vertices it moves, the joints (bone heads) moved with them, and the head's middle.
        f.write('# key name: then d i x y z (vertex i moves), db b x y z (bone b\'s head moves), dc x y z (the head\'s middle), cells.\n')
        joint_anchors = [anchor(rig.matrix_world @ rig.data.bones[n].head_local) for n in deform]
        centre_anchor = anchor(centre)
        for name, deltas in body_keys.items():
            f.write('key %s\n' % name)
            for i, d in enumerate(deltas):
                if d.length > 1e-7:
                    f.write('d %d %.5f %.5f %.5f\n' % ((i,) + tuple(game_vector(d))))
            for b, a in enumerate(joint_anchors):
                d = style_joint_move(name, deform[b]) if name in BODY_STYLES else moved(a, deltas)
                if d.length > 1e-7:
                    f.write('db %d %.5f %.5f %.5f\n' % ((b,) + tuple(game_vector(d))))
            f.write('dc %.5f %.5f %.5f\n' % tuple(game_vector(moved(centre_anchor, deltas))))
        if BODY_STYLES:
            f.write('# style name shrink s: a body key that is a whole body of its own (a body style, chosen in the game for\n')
            f.write('# adults), drawn with s of the ShrinkHead key as its own head size. Its joints are its own saved moves.\n')
            for name, st in BODY_STYLES.items():
                if name in body_keys:
                    # (rig.<bone> f: a factor on the pushes of that bone's drivers for the style's flesh, the game's
                    # RigProgram.StyleScales, as build_blend.py scales a posable copy's)
                    pushes = ''.join(' rig.%s %.4f' % (b, float(v)) for b, v in sorted(st.get('rig', {}).items()))
                    f.write('style %s shrink %.4f%s\n' % (name, float(st.get('shrink', 0.0)), pushes))
        f.write('# garment name file: a garment mesh on the same rig (its own file).\n')
        for g in garments:
            f.write('garment %s garment_%s.txt\n' % (g.name, g.name))

NORMAL_FIX = 'normal_fix'          # the body's point attribute (Blender axes), from anim_scripts/normal_fix.py
NORMAL_FIX_GLB = '_NORMAL_FIX'     # a garment's, from its .glb (glTF axes: Blender imports a custom attribute unturned)

def normal_fixes(o, name, gltf=False):
    """The object's normal fixes as [(vertex, game-axes vector)], those not zero; [] if it has none. Directions only:
    the game adds them to unit normals, so they are not scaled to cells."""
    a = o.data.attributes.get(name)
    if a is None or a.domain != 'POINT':
        return []
    m3 = o.matrix_world.to_3x3()
    out = []
    for i, d in enumerate(a.data):
        v = Vector(d.vector)
        if v.length < 1e-6:
            continue
        if gltf:
            v = Vector((v.x, -v.z, v.y))
        v = m3 @ v
        out.append((i, Vector((-v.x, v.z, -v.y))))
    return out

def game_vector(d):
    """A move (world units) in the game's axes and cells."""
    return Vector((-d.x, d.z, -d.y)) * scale

def shield_held_at(name, g_rest, standoff):
    """A shield placed on the back (its rest places, world): the matrix (game model space) from there to its place at
    rest in the left fist, as walk.shield_rest() holds a shield made in its own frame (the grip's middle at the origin, x
    to the figure's left, y back, z up, its face toward -y). That frame is found from the shield itself: its face's way
    is its thinnest, the one pointing away from the back (+y), so -y in its frame; up is the world's up laid in its
    plane; the grip is behind the middle of its outline, standoff (armature units) back from the back of its middle."""
    MW = rig.matrix_world
    pts = numpy.array([tuple(MW.inverted() @ p) for p in g_rest])
    c = pts.mean(0)
    w, v = numpy.linalg.eigh(numpy.cov((pts - c).T))
    n = Vector(v[:, 0]).normalized()   # the thinnest way
    if n.y < 0:
        n = -n
    y = -n
    z = (Vector((0, 0, 1)) - n * n.z).normalized()
    x = y.cross(z)
    R = Matrix((x, y, z)).transposed()   # its frame's axes as columns, in armature space
    q = (pts - c) @ numpy.array(R)       # each place in its frame, from c
    lo, hi = q.min(0), q.max(0)
    mid = (lo + hi) / 2
    half = (hi - lo) / 2
    near = (abs(q[:, 0] - mid[0]) < 0.25 * half[0]) & (abs(q[:, 2] - mid[2]) < 0.25 * half[2])
    back = q[near, 1].max() if near.any() else hi[1]
    grip = Vector(c) + R @ Vector((mid[0], back + standoff, mid[2]))
    frame = Matrix.Translation(grip) @ R.to_4x4()   # its frame to armature space
    held, _ = walk.shield_rest()
    world = MW @ held @ frame.inverted() @ MW.inverted()
    print('SHIELD %s: on the back, its face toward (%.2f, %.2f, %.2f), %.2f wide, %.2f high, %.2f deep; grip at (%.2f, %.2f, %.2f)'
          % ((name,) + tuple(n) + (2 * half[0], 2 * half[2], 2 * half[1]) + tuple(grip)))
    return Matrix.Scale(scale, 4) @ GAME @ world @ GAME.inverted() @ Matrix.Scale(1.0 / scale, 4)

# Each shield carried on the back that the left hand takes by its edge (walk.shield_rim, armature space): name -> edge.
# Its shield_draw_<name> clip is exported with the rest (walk.shield_draw_at).
shield_rims = {}

def shield_held_grip(name, g_rest):
    """A shield placed on the back (its rest places, world): the matrix (game model space) from there to its place at rest
    on hand.L as shield_draw's hand closes on its edge (walk.shield_grip_rest), which the game moves it onto before
    turning it into the guard's grip (held_at). Records its edge in shield_rims."""
    MW = rig.matrix_world
    rim = walk.shield_rim([tuple(MW.inverted() @ p) for p in g_rest])
    shield_rims[name] = rim
    world = MW @ walk.shield_grip_rest(rim) @ MW.inverted()
    print('SHIELD %s: taken by its edge at (%.2f, %.2f, %.2f), the hand %.4f leg lengths short of it, the trunk turned %.0f'
          % ((name,) + tuple(rim) + (walk.shield_draw_keys(rim)['gap'], walk.shield_draw_keys(rim)['twist'])))
    return Matrix.Scale(scale, 4) @ GAME @ world @ GAME.inverted() @ Matrix.Scale(1.0 / scale, 4)

# Solid parts: a garment whose custom property "solid_parts" names sets in SOLID_PARTS (comma separated) has the vertices at
# those rest places (within SOLID_REACH, so every copy split at a texture seam) weighted alike, the mean of their own
# weights less the arm's, the neck's and the head's (SOLID_NOT: a backpack's top edge is by the neck, where the skin
# is mostly the head's, which would turn it with the head), so the part moves as one piece with the chest rather than
# bending with the body under it: the armours' backpacks.
SOLID_PARTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'solid_parts.json')
SOLID_REACH = 1e-3
SOLID_NOT = ('upper_arm', 'forearm', 'hand', 'spine.004', 'spine.005', 'spine.006')

def solid_weights(name, part, rest, weights):
    """Gives the vertices of rest at the places of SOLID_PARTS' set part one set of weights, in place in weights."""
    with open(SOLID_PARTS) as f:
        places = json.load(f).get(part)
    if not places:
        print('WARNING: %s names the solid part %s, which %s has not' % (name, part, SOLID_PARTS))
        return
    tree = kdtree.KDTree(len(places))
    for i, p in enumerate(places):
        tree.insert(p, i)
    tree.balance()
    piece, found = [], set()
    for i, p in enumerate(rest):
        _, k, d = tree.find(p)
        if d <= SOLID_REACH:
            piece.append(i)
            found.add(k)
    if len(found) < len(places):
        print('WARNING: %s has only %d of the %d places of its solid part %s (moved since they were taken?)'
              % (name, len(found), len(places), part))
    if not piece:
        return
    names = {i: n for n, i in bone_index.items()}
    mean = {}
    for i in piece:
        for b, w in weights[i]:
            if not names[b].startswith(SOLID_NOT):
                mean[b] = mean.get(b, 0.0) + w
    total = sum(mean.values())
    mean = [(b, w / total) for b, w in sorted(mean.items(), key=lambda bw: -bw[1]) if w / total > 0.01]
    total = sum(w for _, w in mean)
    mean = [(b, w / total) for b, w in mean]
    for i in piece:
        weights[i] = list(mean)
    print('SOLID %s %s: %d vertices at %d places, weights %s'
          % (name, part, len(piece), len(found), ', '.join('%s %.2f' % (names[b], w) for b, w in mean)))

# Head parts: a soft garment with the custom property "head_parts" has each loose part of it (not joined to the rest by
# triangles, vertices at one place counted as one) whose vertices are mostly the head's (more than HEAD_PART_SHARE of
# them more than half on walk.HEAD) put wholly on the head, so it turns with the head as one hard piece while the rest
# keeps the body's weights: the ceremonial hood's mask, whose teeth hang below the chin over the cloth, took the chest's
# weights at their tips and the head's at their roots, and stretched as the head turned (2026-12-12, Maru). A number
# for the property is the share to pass instead: the ceremonial hood's cloth, fitted to the head mesh over the skull,
# is 0.75 on the head and its mask 0.94, so it takes 0.9.
HEAD_PART_SHARE = 0.5

def head_part_weights(name, rest, weights, tris, share=HEAD_PART_SHARE):
    """Puts the loose parts of rest that mostly ride the head wholly on it, in place in weights."""
    head = bone_index[walk.HEAD]
    root = list(range(len(rest)))
    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x
    first = {}
    for i, p in enumerate(rest):
        k = tuple(round(c, 5) for c in p)
        if k in first:
            root[find(i)] = find(first[k])
        else:
            first[k] = i
    for t in tris:
        root[find(t[0])] = find(t[1])
        root[find(t[1])] = find(t[2])
    count, on_head = {}, {}
    for i in range(len(rest)):
        r = find(i)
        count[r] = count.get(r, 0) + 1
        if sum(w for b, w in weights[i] if b == head) > 0.5:
            on_head[r] = on_head.get(r, 0) + 1
    parts = {r for r, k in on_head.items() if k > share * count[r]}
    if len(parts) == len(count):
        print('HEAD PARTS %s: all of it rides the head; left as it is' % name)
        return
    moved = 0
    for i in range(len(rest)):
        if find(i) in parts:
            weights[i] = [(head, 1.0)]
            moved += 1
    print('HEAD PARTS %s: %d of %d loose parts (%d vertices) put wholly on the head' % (name, len(parts), len(count), moved))

def base_shape(o):
    """The mesh's vertices in its base shape (world), whatever its keys are set to."""
    keys = o.data.shape_keys
    co = [k.co for k in keys.reference_key.data] if keys else [v.co for v in o.data.vertices]
    return [o.matrix_world @ c for c in co]

def key_deltas(o):
    """Each shape key's move of every vertex (world units), by key name."""
    keys = o.data.shape_keys
    if not keys:
        return {}
    ref = keys.reference_key
    m3 = o.matrix_world.to_3x3()
    return {k.name: [m3 @ (k.data[i].co - ref.data[i].co) for i in range(len(o.data.vertices))]
            for k in keys.key_blocks if k != ref}

def anchor(p):
    """Ties the point p to the body vertices nearest it: weights adding up to 1 whose weighted mean of those vertices
    is exactly p, as close to plain inverse-distance weights as that allows. A key then moves p with the flesh round it,
    and a key that scales or shifts the whole mesh scales or shifts p exactly the same."""
    near = rest_tree.find_n(p, JOINT_NEAREST)
    w0 = [1.0 / (d * d + 1e-6) for _, _, d in near]
    total = sum(w0)
    w0 = [w / total for w in w0]
    # In doubles, not mathutils' floats: this matrix is badly conditioned for a small cluster of vertices far from the
    # origin, and in floats the weights for the fingertip joint added up to nearly 10, which threw that joint a tenth of
    # a cell or more in the Male, Fat and Babylimbs keys and stretched the hand wherever the fingers curled.
    cs = numpy.array([(co.x, co.y, co.z, 1.0) for co, _, _ in near])
    start = numpy.array(w0)
    try:
        w = start + cs @ numpy.linalg.solve(cs.T @ cs, numpy.array((p.x, p.y, p.z, 1.0)) - cs.T @ start)
        if abs(w.sum() - 1.0) < 1e-6 and numpy.abs(w).max() < 3.0:
            return [(i, x) for (_, i, _), x in zip(near, w.tolist())]
    except numpy.linalg.LinAlgError:   # the nearest vertices lie in a plane
        pass
    return [(i, x) for (_, i, _), x in zip(near, w0)]

def moved(a, deltas):
    return sum((deltas[i] * w for i, w in a), Vector())

HIDE_RIDES_WITH = 0.5    # a garment riding one bone whole hides only skin with this share of its weights on that bone or below

def hidden_under(g_rest, tris, bone=None, reach=HIDE_REACH):
    """The body triangles (numbered as in skin.txt) under the garment, which the game leaves out while it is worn so the
    skin can't show through it. Tested once, at rest: the garment follows the skin, so what it covers stays covered.
    A body vertex is under it if the nearest point of the garment is within HIDE_REACH (outside the skin, or inside
    where the skin already pokes through) and the garment also lies straight out from the skin there: a line along the
    skin's normal, from HIDE_REACH inside it to HIDE_LOOK out, meets it. Nearness alone hid the skin in an opening (an
    open coat's chest, a collar, past a hem), which the folded lapel or hem beside it is near but nothing is in front of.
    A triangle is hidden if its corners and middle are all under it.
    A garment riding one bone whole (bone: a hat or a mask on the head) moves apart from skin that moves with other bones,
    so it hides only skin with HIDE_RIDES_WITH of its weights on that bone or below (the game's UnderOf has the same rule
    for a garment under it): a mask reaching down over the neck would otherwise open a hole there when the head turned."""
    tree = BVHTree.FromPolygons(g_rest, tris)
    riding = None
    if bone:
        riding = {bone_index[n] for n in [bone] + [b.name for b in rig.data.bones[bone].children_recursive] if n in bone_index}
    reach = reach / scale
    look = HIDE_LOOK / scale
    def covered(p, n):
        if tree.find_nearest(p, reach)[0] is None:
            return False
        return tree.ray_cast(p - n * reach, n, reach + look)[0] is not None
    under = [(riding is None or sum(w for b, w in weights[i] if b in riding) >= HIDE_RIDES_WITH) and covered(p, n)
             for i, (p, n) in enumerate(zip(rest, rest_normals))]
    hide = []
    for k, t in enumerate(rest_tris):
        if all(under[i] for i in t):
            middle = sum((rest[i] for i in t), Vector()) / 3
            normal = sum((rest_normals[i] for i in t), Vector()).normalized()
            if covered(middle, normal):
                hide.append(k)
    return hide

def base_colour_image(g):
    """The image feeding the Base Color of the garment's material (through any nodes between), or None."""
    def upstream(socket, seen):
        for link in socket.links:
            n = link.from_node
            if n in seen:
                continue
            seen.add(n)
            if n.type == 'TEX_IMAGE' and n.image:
                return n.image
            for s in n.inputs:
                found = upstream(s, seen)
                if found:
                    return found
        return None
    for slot in g.material_slots:
        m = slot.material
        if not m or not m.use_nodes:
            continue
        for n in m.node_tree.nodes:
            if n.type == 'BSDF_PRINCIPLED':
                found = upstream(n.inputs['Base Color'], set())
                if found:
                    return found
    return None

written_textures = {}   # image name: the file it was written to, so garments sharing an image share the file
written_pixels = {}     # the written pixels' hash: the file, so a copy of an image (a make script's) shares it too

def write_texture(image, path, opaque):
    """Writes the image as a PNG no more than TEXTURE_SIZE across (the pixels as stored, so sRGB stays sRGB). A garment
    whose image is the same pixels as one already written (the make scripts copy the base garment's image: the ruffled
    shirt the collared shirt's, the locust armour the recon's) shares that file, as the game loads each file once."""
    if image.name in written_textures:
        return written_textures[image.name]
    key, px, w, h = texture_pixels(image, opaque)
    if key in written_pixels:
        written_textures[image.name] = written_pixels[key]
        return written_pixels[key]
    out_image = bpy.data.images.new(os.path.basename(path), w, h, alpha=True)
    out_image.pixels.foreach_set(px)
    out_image.filepath_raw = path
    out_image.file_format = 'PNG'
    out_image.save()
    bpy.data.images.remove(out_image)
    written_textures[image.name] = written_pixels[key] = os.path.basename(path)
    return written_textures[image.name]

def texture_pixels(image, opaque):
    """The pixels write_texture writes for the image, and their hash (the key of written_pixels)."""
    copy = image.copy()
    w, h = copy.size
    if max(w, h) > TEXTURE_SIZE:
        copy.scale(max(1, w * TEXTURE_SIZE // max(w, h)), max(1, h * TEXTURE_SIZE // max(w, h)))
    w, h = copy.size
    px = numpy.empty(w * h * 4, dtype=numpy.float32)
    copy.pixels.foreach_get(px)
    bpy.data.images.remove(copy)
    if opaque:
        px[3::4] = 1.0
    key = (w, h, hashlib.sha1(px.tobytes()).hexdigest())
    return key, px, w, h

class Props:
    """A garment's custom properties: its own, else GARMENT_PROPS'."""
    def __init__(self, g):
        self.g, self.table = g, GARMENT_PROPS.get(g.name, {})
    def __contains__(self, k):
        return k in self.g or k in self.table
    def __getitem__(self, k):
        return self.g[k] if k in self.g else self.table[k]
    def get(self, k, default=None):
        return self[k] if k in self else default

bone_anchor_list = None

def bone_anchors():
    """Each deforming bone's middle tied to the body vertices round it (anchor), so a key moves it as the flesh round it."""
    global bone_anchor_list
    if bone_anchor_list is None:
        bone_anchor_list = [anchor(rig.matrix_world @ ((rig.data.bones[n].head_local + rig.data.bones[n].tail_local) / 2))
                            for n in deform]
    return bone_anchor_list

def hung(moves, hang, neighbours):
    """A fitted key's moves smoothed over the garment where it hangs clear of the body (hang, 0 .. 1 a vertex), each
    pass moving a vertex that share of the way to its neighbours' mean."""
    moves = list(moves)
    if not any(h > 0.0 for h in hang):
        return moves
    for _ in range(HANG_PASSES):
        moves = [m + (sum((moves[j] for j in nb), Vector()) / len(nb) - m) * h if h > 0.0 and nb else m
                 for m, h, nb in zip(moves, hang, neighbours)]
    return moves

def bridged(places, over, outward, neighbours):
    """A garment's rest places lifted out of the creases it follows over the hips and thighs (BRIDGE_BONES), as cloth
    lies across them: each place further in than its neighbours' mean by more than BRIDGE_SLACK cells, along the outward
    way averaged over the garment (FILL_WAY_PASSES), lifted BRIDGE_SHARE of the rest of the way, BRIDGE_PASSES times; never
    lowered. For a garment cut skin-tight from the body (the tribalwear, which dipped into the cleft between the buttocks
    and the groin's creases, dark dimples at any body shape); a garment's "bridge" prop."""
    bones = {i for i, n in enumerate(deform) if n == walk.HIPS or n.startswith(BRIDGE_BONES)}
    share = [min(1.0, sum(bw * w for i, bw in zip(tri, bws) for b, w in weights[i] if b in bones)) for tri, bws in over]
    for _ in range(FILL_WAY_PASSES):
        outward = [(n + sum((outward[j] for j in nb), Vector())).normalized() for n, nb in zip(outward, neighbours)]
    places = list(places)
    slack = BRIDGE_SLACK / scale
    for _ in range(BRIDGE_PASSES):
        out = []
        for p, n, nb, h in zip(places, outward, neighbours, share):
            if nb and h > 0.0:
                behind = (sum((places[j] for j in nb), Vector()) / len(nb) - p).dot(n) - slack
                if behind > 0.0:
                    p = p + n * (behind * BRIDGE_SHARE * h)
            out.append(p)
        places = out
    return places

def filled(moves, outward, neighbours):
    """A fitted key's moves with its dents filled (FILL_SHARE, FILL_PASSES): each lifted along its outward way toward its
    neighbours' mean move where that is further out, never lowered."""
    moves = list(moves)
    # (the outward ways averaged over the garment first: in a crease the skin faces across it, each side the other way,
    # and only together do they face out of it)
    for _ in range(FILL_WAY_PASSES):
        outward = [(n + sum((outward[j] for j in nb), Vector())).normalized() for n, nb in zip(outward, neighbours)]
    for _ in range(FILL_PASSES):
        out = []
        for m, n, nb in zip(moves, outward, neighbours):
            if nb:
                behind = (sum((moves[j] for j in nb), Vector()) / len(nb) - m).dot(n)
                if behind > 0.0:
                    m = m + n * (behind * FILL_SHARE)
            out.append(m)
        moves = out
    return moves

def body_cut_weights(name, own, over, gap, neighbours):
    """A BODY_CUT garment's weights: each vertex on the skin (its distance off it within BODY_CUT_BAND of the commonest,
    the offset its make script pushed the body's faces out by) the body's at the place under it, as they are now; every
    other vertex (the skirt, the hood) its own, moved by as much of the change its nearest such vertex got (through the
    mesh) as it still carries of that vertex's weights, so a skirt blended from its top edge's weights to the thighs goes
    on from the edge's new ones."""
    def body_under(tri, bws):
        ws = {}
        for i, t in zip(tri, bws):
            for b, w in weights[i]:
                ws[b] = ws.get(b, 0.0) + w * t
        total = sum(ws.values())
        return {b: w / total for b, w in ws.items() if w > 1e-4}
    cells = [d * scale for d in gap]
    step = 0.0005
    counts = {}
    for d in cells:
        counts[int(d / step)] = counts.get(int(d / step), 0) + 1
    mode = (max(counts, key=counts.get) + 0.5) * step
    on = [d <= mode * BODY_CUT_BAND for d in cells]
    old = [dict(ws) for ws in own]
    new = [body_under(tri, bws) if o else None for o, (tri, bws) in zip(on, over)]
    # Each other vertex's nearest vertex on the skin, by steps through the mesh.
    source = [v if o else None for v, o in enumerate(on)]
    front = [v for v, o in enumerate(on) if o]
    while front:
        nxt = []
        for v in front:
            for j in neighbours[v]:
                if source[j] is None:
                    source[j] = source[v]
                    nxt.append(j)
        front = nxt
    for v in range(len(source)):   # (a copy at a texture seam is no one's neighbour, as neighbours go by place)
        if source[v] is None:
            source[v] = next((source[j] for j in neighbours[v] if source[j] is not None), None)
    changed = []
    out = []
    for v, ws in enumerate(old):
        if on[v]:
            out.append(sorted(new[v].items()))
            changed.append(sum(abs(new[v].get(b, 0.0) - ws.get(b, 0.0)) for b in set(new[v]) | set(ws)))
            continue
        s = source[v]
        if s is None:   # (a piece joined to nothing on the skin keeps its own)
            out.append(sorted(ws.items()))
            continue
        carried = sum(min(w, old[s].get(b, 0.0)) for b, w in ws.items())
        moved = dict(ws)
        for b in set(new[s]) | set(old[s]):
            moved[b] = moved.get(b, 0.0) + carried * (new[s].get(b, 0.0) - old[s].get(b, 0.0))
        moved = {b: w for b, w in moved.items() if w > 1e-4}
        total = sum(moved.values())
        out.append(sorted((b, w / total) for b, w in moved.items()))
    print('BODY_CUT %s: %d of %d vertices on the skin (within %.4f cells) take the body\'s weights, %d of them changed '
          'by over 0.05 (most %.2f); the rest moved with them' % (name, sum(on), len(on), mode * BODY_CUT_BAND,
          sum(1 for c in changed if c > 0.05), max(changed, default=0.0)))
    return out

# body_weight_pieces (a KEEP_WEIGHTS garment's property): every piece but the largest (a parka's sleeves beside its
# barrel) takes the body's weights, by how much of them is the arm's (BODY_PIECE_ARM: all from BODY_PIECE_FULL, its own
# below BODY_PIECE_FROM, eased between: a sleeve's root starts inside the barrel on the skin by the armpit, whose weights
# are the trunk's, and on them it would stay with the chest as the arm lifts), the hand's and thumb's share moved to
# wrist_half so a cuff rides the forearm (following the hand, it closed onto the wrist on the inside of a bend). The
# barrel keeps its own, which keep its hem from tearing between the legs. Measured over 1200 poses with the rig's
# helpers (anim_scripts/parka_cuff/posed_rig.py): arm skin through the parka's sleeves in 233 poses on its own weights,
# 118 on these (2026-12-12; anim_scripts/parka_cuff/sleeve_weights.py does the same to a shipped garment file).
BODY_PIECE_ARM = ('upper_arm', 'forearm', 'hand', 'thumb', 'fore_', 'wrist_half', 'arm_', 'elbow_')
BODY_PIECE_FROM, BODY_PIECE_FULL = 0.5, 0.95

def body_weight_pieces(name, own, over, neighbours):
    """own (a KEEP_WEIGHTS garment's weights) with every piece but the largest on the body's weights, as above."""
    names = {i: n for n, i in bone_index.items()}
    piece = list(range(len(own)))
    def find(a):
        while piece[a] != a:
            piece[a] = piece[piece[a]]
            a = piece[a]
        return a
    for v, near in enumerate(neighbours):
        for u in near:
            piece[find(v)] = find(u)
    roots = [find(v) for v in range(len(own))]
    largest = max(set(roots), key=roots.count)
    out, moved, blended = [], 0, 0
    for v, ws in enumerate(own):
        if roots[v] == largest:
            out.append(ws)
            continue
        tri, bws = over[v]
        body_ws = {}
        for i, t in zip(tri, bws):
            for b, w in weights[i]:
                body_ws[b] = body_ws.get(b, 0.0) + w * t
        total = sum(body_ws.values())
        body_ws = {b: w / total for b, w in body_ws.items() if w > 1e-4}
        share = sum(w for b, w in body_ws.items() if names.get(b, '').startswith(BODY_PIECE_ARM))
        a = min(1.0, max(0.0, (share - BODY_PIECE_FROM) / (BODY_PIECE_FULL - BODY_PIECE_FROM)))
        a = a * a * (3 - 2 * a)
        mix = {b: (1 - a) * w for b, w in ws}
        for b, w in body_ws.items():
            mix[b] = mix.get(b, 0.0) + a * w
        cuffed = {}
        for b, w in mix.items():
            n = names.get(b, '')
            if n.startswith(('hand.', 'thumb.')):
                b = bone_index['wrist_half.' + n.split('.')[1]]
            cuffed[b] = cuffed.get(b, 0.0) + w
        cuffed = [(b, w) for b, w in cuffed.items() if w > 1e-4]
        total = sum(w for _, w in cuffed)
        out.append(sorted((b, w / total) for b, w in cuffed))
        moved += 1
        blended += a < 1
    print('BODY_WEIGHT_PIECES %s: %d of %d vertices off its largest piece take the body\'s weights (%d blended with '
          'their own by the arm\'s share)' % (name, moved, len(own), blended))
    return out

# collar_head (a share, 0 to 1; with a 'quilt' property's collar_z, make_parka.py's): a collar's vertices (above
# collar_z, within COLLAR_HEAD_HALF of the middle; the parka's sleeves stay below it) take that share of the head bone at its top edge, eased
# from none at collar_z. On the chest's weights alone the parka's collar stayed put as the head turned or tipped, and cut
# into the jaw's underside: over 1200 poses with the rig's helpers (anim_scripts/parka_cuff/collar_posed.py), jaw skin
# outside the collar in 388 poses, 310 with 0.5 (most of the head turns; the lying poses, the head pressed onto the
# chest, barely change), 304 with 0.7, which squashes a collar edge to 2% of its length (2026-12-12; the shipped file
# by anim_scripts/parka_cuff/collar_weights.py's way, the same numbers). The body's weights under it (the neck's) did
# nothing: they are the chest's and neck's, as its own were.
COLLAR_HEAD_HALF = 4.72   # Blender units across from the middle (0.2 cells), to leave the shoulders out

def collar_head(name, own, g_rest, share, quilt):
    try:
        low = float(json.loads(quilt)['collar_z']) if isinstance(quilt, str) else float(quilt['collar_z'])
    except Exception:
        print('WARNING: %s has collar_head but no quilt collar_z; left as it is' % name)
        return own
    head = bone_index[walk.HEAD]
    near = [k for k, p in enumerate(g_rest) if p.z > low and abs(p.x) < COLLAR_HEAD_HALF]
    if not near:
        return own
    top = max(g_rest[k].z for k in near)
    out = list(own)
    for k in near:
        t = min(1.0, max(0.0, (g_rest[k].z - low) / (top - low)))
        t = t * t * (3 - 2 * t) * share
        mix = {b: (1 - t) * w for b, w in own[k]}
        mix[head] = mix.get(head, 0.0) + t
        out[k] = sorted(mix.items())
    print('COLLAR_HEAD %s: %d collar vertices take up to %.2f of the head' % (name, len(near), share))
    return out

def write_garment(g, path):
    """A garment: its base shape, its bone weights, its triangles, and a move per vertex for every body key."""
    stale_devs.clear()
    props = Props(g)
    g_rest = base_shape(g)
    own = key_deltas(g)
    kept = set(x.strip().lower() for x in str(props.get('own_keys', '')).split(',') if x.strip())
    own = {name: d for name, d in own.items() if name.lower() not in ALWAYS_FITTED or name.lower() in kept}
    defs = [x.strip() for x in props.get('defs', default_defs(g.name)).split(',') if x.strip()]
    layer, groups = GARMENTS.get(g.name, (None, ''))
    layer = props.get('layer', layer)
    groups = [x.strip() for x in props.get('groups', ','.join(groups) if not isinstance(groups, str) else groups).split(',') if x.strip()]
    rigid = bool(props.get('rigid', False))   # moved whole by a key (a helmet or a plate), not reshaped with the body
    hard = bool(props.get('hard', False))     # moved with its bones by a key, not reshaped with the body (hard armour)
    fit = [x.strip().lower() for x in props.get('fit', '').split(',') if x.strip()]   # keys a hard garment still takes from the body
    # Where each vertex sits over the body: the nearest triangle and the place on it.
    over, gap = [], []
    for p in g_rest:
        loc, _, ti, dist = body_tree.find_nearest(p)
        tri = rest_tris[ti]
        over.append((tri, poly_3d_calc([rest[i] for i in tri], loc)))
        gap.append(dist)
    # How far each vertex hangs clear of the body (0 .. 1, HANG_FROM .. HANG_FULL), and its neighbours, for hung().
    # (the skin's outward way under each vertex, for filled())
    outward = [sum((rest_normals[i] * w for i, w in zip(tri, bws)), Vector()).normalized() for tri, bws in over]
    legs = {i for i, n in enumerate(deform) if n.startswith(HANG_BONES)}
    hang = [walk.smooth(min(1.0, max(0.0, (d * scale - HANG_FROM) / (HANG_FULL - HANG_FROM))))
            * sum(bw * w for i, bw in zip(tri, bws) for b, w in weights[i] if b in legs)
            for d, (tri, bws) in zip(gap, over)]
    # (by place: copies split at a texture seam share their neighbours, so they move alike and the seam holds)
    at = {}
    place = [at.setdefault(tuple(round(c, 5) for c in p), len(at)) for p in g_rest]
    near = [set() for _ in at]
    for e in g.data.edges:
        a, b = (place[v] for v in e.vertices)
        if a != b:
            near[a].add(b)
            near[b].add(a)
    first = {}
    for v, k in enumerate(place):
        first.setdefault(k, v)
    neighbours = [[first[k] for k in near[place[v]]] for v in range(len(g_rest))]
    cut_gap = list(gap)   # (body_cut_weights: how far off the skin as made, before any bridging)
    # (inside the body at rest, more than BURIED cells under the skin: a parka sleeve's end, started inside the trunk)
    buried = []
    for p in g_rest:
        loc, nrm, _, dist = body_tree.find_nearest(p)
        buried.append(dist * scale > BURIED and nrm.dot(p - loc) < 0)
    if any(buried):
        print('BURIED %s: %d of %d vertices inside the body at rest, never pushed out by a key' % (g.name, sum(buried), len(buried)))
    if props.get('bridge', False):
        # Its rest shape lifted out of the body's creases over the hips (bridged()), then laid over the body again.
        g_rest = bridged(g_rest, over, outward, neighbours)
        over, gap = [], []
        for p in g_rest:
            loc, _, ti, dist = body_tree.find_nearest(p)
            tri = rest_tris[ti]
            over.append((tri, poly_3d_calc([rest[i] for i in tri], loc)))
            gap.append(dist)
        outward = [sum((rest_normals[i] * w for i, w in zip(tri, bws)), Vector()).normalized() for tri, bws in over]
        hang = [walk.smooth(min(1.0, max(0.0, (d * scale - HANG_FROM) / (HANG_FULL - HANG_FROM))))
                * sum(bw * w for i, bw in zip(tri, bws) for b, w in weights[i] if b in legs)
                for d, (tri, bws) in zip(gap, over)]
    g.data.calc_loop_triangles()
    tris = [tuple(t.vertices) for t in g.data.loop_triangles]
    glass = {i for i, slot in enumerate(g.material_slots) if slot.material and slot.material.name.lower().split('.')[0] == VISOR}
    visor = [k for k, t in enumerate(g.data.loop_triangles) if t.material_index in glass]
    glass_tris = set(visor)
    cut = {i for i, slot in enumerate(g.material_slots) if slot.material and slot.material.name.lower().split('.')[0] == UNLINED}
    unlined = [k for k, t in enumerate(g.data.loop_triangles) if t.material_index in cut]
    # The texture, if it has one. A vertex with more than one place on it (a UV seam) is written once per place; copy i
    # is of the garment's vertex order[i], and the game welds the copies back together by place for the shading.
    image = base_colour_image(g) if g.data.uv_layers.active else None
    order, uvs, out_tris = list(range(len(g_rest))), None, tris
    if image:
        uv_data = g.data.uv_layers.active.data
        uvs = [None] * len(g_rest)
        copies = {}
        out_tris = []
        for t in g.data.loop_triangles:
            tri = []
            for li in t.loops:
                vi = g.data.loops[li].vertex_index
                uv = tuple(round(c, 6) for c in uv_data[li].uv)
                if uvs[vi] is None:
                    uvs[vi] = uv
                    copies[(vi, uv)] = vi
                elif (vi, uv) not in copies:
                    copies[(vi, uv)] = len(order)
                    order.append(vi)
                    uvs.append(uv)
                tri.append(copies[(vi, uv)])
            out_tris.append(tuple(tri))
        uvs = [uv if uv is not None else (0.0, 0.0) for uv in uvs]
        texture = write_texture(image, os.path.join(os.path.dirname(path), 'garment_%s.png' % g.name), not (props.get('cutout', False) or props.get('tint_mask', False)))
    # The weights: any on the garment are ignored, but for KEEP_WEIGHTS. They are the body's, blended from the place under
    # each vertex, so the garment bends exactly as the skin under it does and can't sink into it at a bent knee or elbow.
    # A garment with the custom property "bone" (a hat on the head bone) rides that bone whole instead: the skin under
    # a helmet's back edge is partly the neck's, which would bend it.
    # (Or a garment saying so itself, the custom properties "own_weights" and "body_cut": make_duster.py --spec writes
    # them, so a coat or skirt made from loop_garments/garments.json needs no entry in these lists.)
    own_weights = g.name in KEEP_WEIGHTS or bool(props.get('own_weights', False))
    if own_weights and not any(g.vertex_groups[x.group].name in bone_index for v in g.data.vertices for x in v.groups if x.weight > 0):
        # A .glb written with no skin has lost them. Left on the hips, the whole garment would stand still as the figure moves.
        print('WARNING: %s is in KEEP_WEIGHTS but has no weights on it, so it takes the body\'s' % g.name)
        own_weights = False
    g_weights = []
    pieces = {}   # part_weights: the vertices that kept their own weights, by those weights (each one a solid piece)
    own_parts = set()   # part_weights: the vertices that kept their own weights (for parts_hide)
    if props.get('bone'):
        g_weights = [[(bone_index[props['bone']], 1.0)] for _ in g_rest]
    elif own_weights:
        for v in g.data.vertices:
            ws = [(bone_index[g.vertex_groups[x.group].name], x.weight) for x in v.groups
                  if x.weight > 0 and g.vertex_groups[x.group].name in bone_index]
            total = sum(w for _, w in ws)
            g_weights.append([(b, w / total) for b, w in ws] if total > 0 else [(bone_index[walk.HIPS], 1.0)])
        if g.name in BODY_CUT or props.get('body_cut', False):
            g_weights = body_cut_weights(g.name, g_weights, over, cut_gap, neighbours)
        if props.get('body_weight_pieces', False):
            g_weights = body_weight_pieces(g.name, g_weights, over, neighbours)
        if props.get('collar_head', 0):
            g_weights = collar_head(g.name, g_weights, g_rest, float(props['collar_head']), props.get('quilt'))
    else:
        # A garment with the custom property "part_weights" keeps the weights on the vertices that have any (the
        # locust armour's boosters, whole on their shins, so they stay straight as the knee and ankle bend); the rest
        # take the body's as below.
        part = bool(props.get('part_weights', False))
        for vi, (v, (tri, bw)) in enumerate(zip(g.data.vertices, over)):
            if part:
                ws = [(bone_index[g.vertex_groups[x.group].name], x.weight) for x in v.groups
                      if x.weight > 0 and g.vertex_groups[x.group].name in bone_index]
                total = sum(w for _, w in ws)
                if total > 0:
                    g_weights.append([(b, w / total) for b, w in ws])
                    own_parts.add(vi)
                    pieces.setdefault(tuple(sorted((b, round(w / total, 4)) for b, w in ws)), []).append(vi)
                    continue
            ws = {}
            for i, t in zip(tri, bw):
                for b, w in weights[i]:
                    ws[b] = ws.get(b, 0.0) + w * t
            ws = [(b, w) for b, w in ws.items() if w > 1e-4]
            total = sum(w for _, w in ws)
            g_weights.append([(b, w / total) for b, w in ws])
    for part in [x.strip() for x in props.get('solid_parts', '').split(',') if x.strip()]:
        solid_weights(g.name, part, g_rest, g_weights)
    if props.get('head_parts', False):
        hp = props['head_parts']
        head_part_weights(g.name, g_rest, g_weights, tris, HEAD_PART_SHARE if hp is True else float(hp))
    garment_fits.append({'name': g.name, 'rest': g_rest, 'weights': g_weights, 'over': over, 'gap': gap, 'sink': 0.0})
    hide = [] if props.get('fur', False) or props.get('held', False) or not props.get('hides', True) else hidden_under(g_rest, [t for k, t in enumerate(tris) if k not in glass_tris and (props.get('parts_hide', True) or not all(i in own_parts for i in t))], props.get('bone'), props.get('hide_reach', HIDE_REACH))
    hide_groups = [x.strip() for x in props.get('hide_groups', '').split(',') if x.strip()]
    hide_parts = [x for flag, x in (('hide_body', HIDE_BODY), ('hide_head', HIDE_HEAD)) if props.get(flag, False)]
    hide_groups += [walk.PART_GROUP % x for x in hide_parts if walk.PART_GROUP % x not in hide_groups]
    if hide_groups:
        missing = [x for x in hide_groups if x not in body.vertex_groups]
        if missing:
            print('WARNING: %s hides the body groups %s, which the body has not (hide_body and hide_head need the body '
                  'split into Body and Head)' % (g.name, ', '.join(missing)))
        index = {body.vertex_groups[x].index for x in hide_groups if x in body.vertex_groups}
        inside = [any(e.group in index and e.weight >= HIDE_GROUP_WEIGHT for e in v.groups) for v in body.data.vertices]
        hide = sorted(set(hide) | {k for k, t in enumerate(rest_tris) if all(inside[i] for i in t)})
    stretch, hand = 0.0, []
    with open(path, 'w') as f:
        f.write('# M3AT: the garment %s on the chibi (SkinnedFigure.cs), game model space, as skin.txt.\n' % g.name)
        f.write('# defs: the apparel it is drawn for. layer and groups (if any): it also stands in for apparel with no garment of\n')
        f.write('# its own worn on that layer and covering one of those body part groups.\n')
        f.write('defs %s\n' % ' '.join(defs))
        if layer:
            f.write('layer %s\ngroups %s\n' % (layer, ' '.join(groups)))
        if props.get('like'):
            f.write('# like: the apparel its kind (tech level, stuff) is taken from when none of its defs is loaded.\n')
            f.write('like %s\n' % props['like'])
        if props.get('stands_for'):
            f.write('# stands_for: apparel it is drawn for as a stand-in whatever the scoring says.\n')
            f.write('stands_for %s\n' % props['stands_for'])
        if image:
            f.write('# texture: its image (t lines, a place on it per vertex); tint: whether the apparel\'s colour tints it.\n')
            f.write('texture %s\n' % texture)
            if 'tint' in props:
                f.write('tint %s\n' % ('yes' if props['tint'] else 'no'))
            if props.get('tint_mask'):
                f.write('# tint_mask: the image\'s alpha is how much of the apparel\'s colour each pixel takes (0 keeps its own).\n')
                f.write('tint_mask yes\n')
        for prop in ('hide_hair', 'hide_face'):
            if prop in props:
                f.write('%s %s\n' % (prop, props[prop] if props[prop] in ('tuck', 'squash') else 'yes' if props[prop] else 'no'))
        if props.get('over_hair', False):
            f.write('# over_hair: worn over the hair, pushed out past the style worn rather than cutting it.\n')
            f.write('over_hair yes\n')
        if props.get('hide_clothes', props.get('hide_body', False)):
            f.write('hide_clothes yes\n')
        if props.get('with_legwear', False):
            f.write('# with_legwear: also drawn under apparel covering only the legs; colour: its own, not the apparel\'s.\n')
            f.write('with_legwear yes\n')
        if props.get('under_legwear', False):
            f.write('# under_legwear: apparel on the legs is drawn over it (trousers over the shoes\' tops), unless it reaches the floor itself.\n')
            f.write('under_legwear yes\n')
        if props.get('baby_romper', False):
            f.write('# baby_romper: worn by a baby a few hours old with nothing over its trunk or legs.\n')
            f.write('baby_romper yes\n')
        if props.get('pads', False):
            f.write('# pads: worn with the Pauldrons garment (its own colour), unless apparel of its own has them drawn.\n')
            f.write('pads yes\n')
        if props.get('wearer_key'):
            f.write('# wearer_key: the wearer takes at least this much of that body key (its frame, Armoured) while it is worn.\n')
            for _wk in props['wearer_key'].split(','):
                f.write('wearer_key %s\n' % _wk.strip())
        if props.get('marine_of'):
            f.write('# marine_of: drawn in place of that garment on a pawn in Space Marine armour.\n')
            f.write('marine_of %s\n' % props['marine_of'])
        if props.get('sole', False):
            # How far the garment reaches below the body's soles at rest (model units): armour built standing on
            # thick soles under the feet, which lift the wearer by that much while it is on its feet (SkinnedFigure.SoleOf).
            sole = max(0.0, (min(p.z for p in rest) - min(p.z for p in g_rest)) * scale)
            f.write('# sole: how far it reaches below the body\'s soles at rest; the wearer is lifted by it on its feet.\n')
            f.write('sole %.5f\n' % sole)
            print('SOLE %s %.4f cells under the feet' % (g.name, sole))
        if g.name in SKIRTS + DRESSES:
            # How far down the body its hem comes, as the game measures an apparel's sprite down its body's (HemLengths.cs):
            # from the body's top (0) to its feet (1), by HEM_ANCHORS (heights over the body's lowest point, the rig's units).
            share = hem_share(min(p.z for p in g_rest) - min(p.z for p in rest))
            f.write('# hem_share: how far down the body its hem comes (0 the top, 1 the feet), for picking a length by the art.\n')
            f.write('hem_share %.3f\n' % share)
            print('HEM %s %.3f of the body' % (g.name, share))
        if 'colour' in props:
            f.write('colour %.3f %.3f %.3f\n' % tuple(props['colour'])[:3])
        if props.get('held', False):
            f.write('# held: a shield, carried on the back as placed here and in the hand while the game shows the weapon; it\n')
            f.write('# hides nothing. held_at: the matrix (top three rows) from its place here to its place at rest in the left\n')
            f.write('# fist, which hand.L then moves.\n')
            f.write('held yes\n')
            m = shield_held_at(g.name, g_rest, props.get('standoff', 1.5))
            f.write('held_at %s\n' % ' '.join('%.5f' % (m[r][c] + 0.0) for r in range(3) for c in range(4)))
            if hasattr(walk, 'shield_draw_at'):
                f.write('# held_grip: the same to its place at rest on hand.L as shield_draw_<name>\'s hand takes it by its edge, and\n')
                f.write('# held_rim the edge (model space), where the hand closes on it.\n')
                m = shield_held_grip(g.name, g_rest)
                f.write('held_grip %s\n' % ' '.join('%.5f' % (m[r][c] + 0.0) for r in range(3) for c in range(4)))
                f.write('held_rim %.5f %.5f %.5f\n' % tuple(to_game(rig.matrix_world @ shield_rims[g.name])))
        if visor:
            f.write('# visor k ...: its own triangles (its f lines, from 0) that are glass, drawn see-through.\n')
            for k in range(0, len(visor), 32):
                f.write('visor %s\n' % ' '.join(str(x) for x in visor[k:k + 32]))
        if unlined:
            f.write('# unlined k ...: its own triangles (its f lines, from 0) cut out by the image\'s alpha, left out of its outline.\n')
            for k in range(0, len(unlined), 32):
                f.write('unlined %s\n' % ' '.join(str(x) for x in unlined[k:k + 32]))
        f.write('# hide k ...: body triangles (skin.txt\'s f lines, from 0) left out while it is worn.\n')
        for k in range(0, len(hide), 32):
            f.write('hide %s\n' % ' '.join(str(x) for x in hide[k:k + 32]))
        if hide_groups:
            f.write('hide_edges no\n')   # its hiding is chosen (hide_groups, hide_body, hide_head): hide_edges.py leaves it be
        for i in order:
            f.write('v %.5f %.5f %.5f\n' % tuple(to_game(g_rest[i])))
        for i in order:
            f.write('w %s\n' % ' '.join('%d %.5f' % bw for bw in g_weights[i]))
        if uvs:
            for uv in uvs:
                f.write('t %.6f %.6f\n' % uv)
        if props.get('fur', False):
            for i in order:
                tri, bw = over[i]
                f.write('n %.5f %.5f %.5f\n' % tuple(game_vector(sum((rest_normals[k] * b for k, b in zip(tri, bw)), Vector()).normalized())))
        for a, b, c in out_tris:
            f.write('f %d %d %d\n' % (a, c, b))
        fixes = dict(normal_fixes(g, NORMAL_FIX_GLB, gltf=True))
        if fixes:
            f.write('# nfix i x y z: added to vertex i\'s worked-out normal in every shape (normal_fix.py: a cut\'s creases).\n')
            for k, i in enumerate(order):
                if i in fixes:
                    f.write('nfix %d %.5f %.5f %.5f\n' % ((k,) + tuple(fixes[i])))
        # (not a sleeve: at rest the arms hang by the hips, so the body nearest a sleeve's end can be the thigh)
        arms = {i for i, n in enumerate(deform) if n.startswith(HANG_NOT)}
        hang = [h * max(0.0, 1.0 - 2.0 * sum(w for b, w in ws if b in arms)) for h, ws in zip(hang, g_weights)]
        # (SEAMS: which of its vertices sit on the other garment's, and which of the other's each one sits on)
        shared = {}
        if g.name in SEAMS:
            if SEAMS[g.name] not in seam_fits:
                print('WARNING: %s meets %s (SEAMS), which is not written before it, so their seam may show' % (g.name, SEAMS[g.name]))
            else:
                other = seam_fits[SEAMS[g.name]][0]
                seam_tree = kdtree.KDTree(len(other))
                for j, p in enumerate(other):
                    seam_tree.insert(p, j)
                seam_tree.balance()
                for i, p in enumerate(g_rest):
                    _, j, dist = seam_tree.find(p)
                    if dist < SEAM_NEAR:
                        shared[i] = j
                print('SEAM %s: %d vertices take %s\'s moves in every key' % (g.name, len(shared), SEAMS[g.name]))
        if g.name in SEAMS.values():
            seam_fits[g.name] = (list(g_rest), {})
        def fit_one(name, deltas):
            """The garment's move in the body key name (deltas: the body's), before seams: its own key, or fitted."""
            mine = own.get(name)
            if mine and any(d.length > 1e-6 for d in mine):
                fitted = mine
                hand.append(name)
                stale_copy(name, mine, deltas, over, gap)
            elif hard and (props.get('held', False) or (name.lower() not in HARD_FITTED and name.lower() not in fit)):
                # (a held one, a shield, takes no key from the body at all: at rest the hand hangs by the hip and the
                # head, whose skin under it would tear it)
                bone_moves = [moved(a, deltas) for a in bone_anchors()]
                fitted = [sum((bone_moves[b] * w for b, w in g_weights[i]), Vector()) for i in range(len(g_rest))]
            else:
                fitted = [sum((deltas[i] * w for i, w in zip(tri, bw)), Vector()) for tri, bw in over]
                if rigid:
                    mean = sum(fitted, Vector()) / len(fitted)
                    fitted = [mean] * len(fitted)
                elif props.get('inside', False):
                    pass   # inside the body (the skeleton): each vertex as the skin nearest it moves, never pushed out past it
                else:
                    fitted = hung(fitted, hang, neighbours)
                    # Where the body under a vertex changed which way it faces (between the thighs), following the
                    # nearest triangle can leave it under the reshaped skin: pushed back out to the gap it had. Not
                    # one buried in the body at rest (a parka sleeve's end, started inside the trunk): pushed out by
                    # its gap, it came through the coat's front in Hulk and turned its triangles over, a hole there.
                    followed = list(fitted)
                    shaped = [p + d for p, d in zip(rest, deltas)]
                    tree = BVHTree.FromPolygons(shaped, rest_tris)
                    for i, p in enumerate(g_rest):
                        if buried[i]:
                            continue
                        q = p + fitted[i]
                        loc, _, ti, dist = tree.find_nearest(q)
                        a, b, c = (shaped[j] for j in rest_tris[ti])
                        n = (b - a).cross(c - a).normalized()
                        # (a smoothed one kept as far off as it stood, up to HANG_KEEP, so the legs and what is
                        # worn on them don't come through a skirt drawn in by its neighbours)
                        least = min(gap[i], HANG_KEEP / scale) if hang[i] > 0.0 else 0.0
                        if n.dot(q - loc) < least:
                            fitted[i] = loc + n * (gap[i] if least == 0.0 else least) - p
                    # (after the push, which in a deepened crease shoves a vertex across it, as the skin there faces
                    # sideways; filling only lifts, so nothing goes back under)
                    fitted = [f if buried[i] else d for i, (f, d) in enumerate(zip(followed, filled(fitted, outward, neighbours)))] \
                        if any(buried) else filled(fitted, outward, neighbours)
                # A piece with its own weights (a launcher, a booster) is solid: each key moves it whole, by the mean of
                # what the skin under it does, as fitting each vertex bent the grenadier's tube near the shrunk head.
                for piece in pieces.values():
                    mean = sum((fitted[i] for i in piece), Vector()) / len(piece)
                    for i in piece:
                        fitted[i] = mean
            return fitted
        fits = {}
        def fit_of(name):
            if name not in fits:
                fits[name] = fit_one(name, body_keys[name])
            return fits[name]
        # Hard body armour on a body style (STYLE_FIT): its style keys fitted from the skin, smoothed, kept off it.
        styled = style_fit_wanted(props, hard) and {name for name in body_keys if style_parts(name) is not None}
        carry = props.get('style_carry', False)
        soft_cache = {}
        for name, deltas in body_keys.items():
            if carry and name in BODY_STYLES and not any(d.length > 1e-6 for d in own.get(name, ())):
                if carry == 'cuffs':
                    cuffs, on = style_carried(deltas, g_rest, over, place, tris, STYLE_CARRY_LOW)
                    fitted = [cuffs[i] if i in on else d for i, d in enumerate(fit_of(name))]
                else:
                    fitted = style_carried(deltas, g_rest, over, place, tris if carry == 'hem' else None)[0]
            elif styled and name in styled and (STYLE_REFIT or not any(d.length > 1e-6 for d in own.get(name, ()))):
                fitted = style_fitted(name, g_rest, over, outward, place, near, pieces, fit_of, soft_cache)
            else:
                fitted = fit_of(name)
            if shared:
                theirs = seam_fits[SEAMS[g.name]][1].get(name)
                fitted = list(fitted)
                for i, j in shared.items():
                    fitted[i] = theirs[j].copy() if theirs else Vector()
            if g.name in seam_fits:
                seam_fits[g.name][1][name] = list(fitted)
            f.write('key %s\n' % name)
            for i, vi in enumerate(order):
                d = fitted[vi]
                if d.length > 1e-7:
                    f.write('d %d %.5f %.5f %.5f\n' % ((i,) + tuple(game_vector(d))))
            for e in g.data.edges:   # how far the fit pulls neighbours apart or together (a tear shows as a big one)
                a, b = e.vertices
                before = (g_rest[a] - g_rest[b]).length
                stretch = max(stretch, abs(((g_rest[a] + fitted[a]) - (g_rest[b] + fitted[b])).length - before) * scale)
    stale_report(g.name)
    print('GARMENT %s: %d vertices (%d written), for %s%s%s, %s weights%s, hides %d of %d body triangles, keys fitted from the body%s; edge lengths change by at most %.4f cells'
          % (g.name, len(g_rest), len(order), '+'.join(defs), (' and in for %s %s' % (layer, '+'.join(groups))) if layer else '',
             ((', textured %s' % texture) if image else '') + ((', %d glass' % len(visor)) if visor else ''), props['bone'] if props.get('bone') else 'own' if own_weights else 'body',
             ', hard (only %s fitted)' % ', '.join(list(HARD_FITTED) + fit) if hard else '', len(hide), len(rest_tris),
             (' (own: %s)' % ', '.join(hand)) if hand else '', stretch))

garment_fits = []
fit_arrays = None

def fit_setup():
    """Every garment vertex of garment_fits as numpy arrays, all garments in one run (the order of garment_fits): its rest
    place, its weight on each bone, the body triangle under it and its place in that triangle, and where each garment
    starts."""
    rest_at, weight, tri, bary, starts = [], [], [], [], []
    for fit in garment_fits:
        starts.append(len(rest_at))
        for p, ws, (t, bw) in zip(fit['rest'], fit['weights'], fit['over']):
            rest_at.append((p.x, p.y, p.z, 1.0))
            row = numpy.zeros(len(deform))
            for b, w in ws:
                row[b] += w
            weight.append(row)
            tri.append(t)
            bary.append(bw)
    return (numpy.array(rest_at).reshape(-1, 4), numpy.array(weight).reshape(-1, len(deform)),
            numpy.array(tri, dtype=numpy.int64).reshape(-1, 3), numpy.array(bary).reshape(-1, 3), numpy.array(starts))

def check_fits(ks, verts, frame=None):
    """For each garment, skins it with ks and keeps the furthest any vertex gets below the body triangle it was over at
    rest (cells, along that triangle's posed normal; nothing if it stays outside). verts: the body as Blender posed it.
    In numpy over every garment at once, as it runs on every frame of every clip."""
    global fit_arrays
    if not garment_fits:
        return
    if fit_arrays is None:
        fit_arrays = fit_setup()
    rest_at, weight, tri, bary, starts = fit_arrays
    if len(rest_at) == 0:
        return
    bones = numpy.array([[m[r][c] for r in range(3) for c in range(4)] for m in ks])   # each bone's top three rows
    blended = (weight @ bones).reshape(-1, 3, 4)   # each vertex's own blend of them, as linear skinning makes it
    q = numpy.einsum('nij,nj->ni', blended, rest_at)
    body_at = numpy.array([(v.x, v.y, v.z) for v in verts])
    a, b, c = body_at[tri[:, 0]], body_at[tri[:, 1]], body_at[tri[:, 2]]
    n = numpy.cross(b - a, c - a)
    length = numpy.linalg.norm(n, axis=1)
    usable = length >= 1e-12
    on = a * bary[:, 0:1] + b * bary[:, 1:2] + c * bary[:, 2:3]
    depth = numpy.full(len(q), -numpy.inf)
    depth[usable] = -numpy.einsum('ni,ni->n', n[usable] / length[usable, None], (q - on)[usable]) * scale
    ends = list(starts[1:]) + [len(q)]
    for fit, s, e in zip(garment_fits, starts, ends):
        if e > s:
            k = int(depth[s:e].argmax())
            if float(depth[k + s]) > fit['sink']:   # and where: the vertex's rest place (body units) and the frame
                fit['sink'] = float(depth[k + s])
                fit['where'] = (tuple(round(float(x), 2) for x in rest_at[k + s][:3]), frame)

def write_anim(path, clips):
    """Each clip's frames, one line per bone: the rotation (w x y z) and where the bone's rest head ends up, in cells."""
    flip = GAME.inverted()
    with open(path, 'w') as f:
        f.write('# M3AT: the clips for the skinned chibi (SkinnedFigure.cs), game model space.\n')
        f.write('# bone name x y z: a deforming bone and its rest head. clip name frames: then frames x bones lines of\n')
        f.write('# k qw qx qy qz x y z: the bone\'s turn from rest and where its head goes, in cells.\n')
        f.write('# (bone lines end with the parent bone\'s number, -1 for none)\n')
        f.write('# A clip line ends with its length in game seconds when it is timed by the clock (0: by the ground covered).\n')
        f.write('# over name w ...: how much of each bone the clip takes when laid over another (the drafted arms over the walk).\n')
        f.write('# keyed n: each frame has k lines for the first n bones only; the rest (the rig\'s helpers, rig.txt) keep their rest.\n')
        for n in deform:
            b = rig.data.bones[n]
            parent = b.parent
            while parent is not None and parent.name not in bone_index:
                parent = parent.parent
            f.write('bone %s %.5f %.5f %.5f %d\n' % ((n,) + tuple(to_game(rig.matrix_world @ b.head_local))
                                                     + (bone_index[parent.name] if parent is not None else -1,)))
        if KEYED < len(deform):
            f.write('keyed %d\n' % KEYED)
        for name, frames, seconds in clips:
            f.write('clip %s %d %.3f\n' % (name, len(frames), seconds))
            for ks in frames:
                for n, k in zip(deform[:KEYED], ks):
                    g = GAME @ k @ flip
                    q = g.to_quaternion()
                    h = to_game(k @ (rig.matrix_world @ rig.data.bones[n].head_local))
                    f.write('k %.6f %.6f %.6f %.6f %.5f %.5f %.5f\n' % (q.w, q.x, q.y, q.z, h.x, h.y, h.z))
        for name, _, _ in clips:
            mask = masks.get(name.split('~')[0])   # a variant takes its clip's
            if mask is not None:
                f.write('over %s %s\n' % (name, ' '.join('%.3f' % mask[n] for n in deform)))
        f.write('# weapon_hold grip scale lift out forward: walk.HAND_GRIP, WEAPON_SCALE, WEAPON_LIFT, WEAPON_OUT, WEAPON_FORWARD.\n')
        f.write('# aim_pitch degrees: walk.AIM_PITCH, how far up and down the aim_, fire_ and nock_ clips\' frames reach.\n')
        f.write('aim_pitch %.3f\n' % walk.AIM_PITCH)
        f.write('# weapon kind hand line behind drop roll x y z ax ay az scale: walk.WEAPONS, the aim and at turned into model space,\n')
        f.write('# scale its type\'s (walk.weapon_scale).\n')
        f.write('# weapon_grip side x y z: the way that fist closes from the wrist at rest (along the hand bone), model space;\n')
        f.write('# a weapon on the "hand" line is held there and turns with the hand.\n')
        f.write('weapon_hold %.4f %.4f %.4f %.4f %.4f\n' % (walk.HAND_GRIP, walk.WEAPON_SCALE, walk.WEAPON_LIFT, walk.WEAPON_OUT,
                                                    walk.WEAPON_FORWARD))
        for side in ('L', 'R'):
            bone = rig.data.bones['hand.' + side]
            d = (rig.matrix_world.to_3x3() @ (bone.tail_local - bone.head_local)).normalized()
            f.write('weapon_grip %s %.4f %.4f %.4f\n' % (side, -d.x + 0.0, d.z + 0.0, -d.y + 0.0))
        for kind, w in walk.WEAPONS.items():
            # (A melee weapon's handle laid through the fist: walk.weapon_at, MELEE_AT_ON_FIST.)
            a, at = w.get('aim', (0.0, 0.0, 0.0)), tuple(walk.weapon_at(w, kind)) if hasattr(walk, 'weapon_at') else w.get('at', (0.0, 0.0, 0.0))
            f.write('weapon %s %s %s %.4f %.4f %.3f %.4f %.4f %.4f %.4f %.4f %.4f %.4f\n'
                    % (kind, w['hand'], w['line'], w['behind'], w['drop'], w['roll'], -a[0] + 0.0, a[2] + 0.0, -a[1] + 0.0,
                       -at[0] + 0.0, at[2] + 0.0, -at[1] + 0.0, walk.weapon_scale(kind)))
        # The sprite slab's holds (walk.SLAB_WEAPONS) where they differ, as '<name>_slab', its type's scale.
        for kind, w in getattr(walk, 'SLAB_WEAPONS', {}).items():
            if w == walk.WEAPONS.get(kind):
                continue
            a, at = w.get('aim', (0.0, 0.0, 0.0)), tuple(walk.weapon_at(w, kind)) if hasattr(walk, 'weapon_at') else w.get('at', (0.0, 0.0, 0.0))
            f.write('weapon %s %s %s %.4f %.4f %.3f %.4f %.4f %.4f %.4f %.4f %.4f %.4f\n'
                    % (kind + walk.SLAB, w['hand'], w['line'], w['behind'], w['drop'], w['roll'], -a[0] + 0.0, a[2] + 0.0,
                       -a[1] + 0.0, -at[0] + 0.0, at[2] + 0.0, -at[1] + 0.0, walk.weapon_scale(kind)))
        if hasattr(walk, 'WEAPON_TYPES'):
            f.write('# weapon_type name type: walk.WEAPON_TYPES (by defName or drafted kind). type_scale type scale holster: each\n')
            f.write('# type\'s size against the floor (walk.TYPE_SCALE, the default of the mod option) and the holster slots it takes (walk.TYPE_HOLSTER).\n')
            for name, kind in walk.WEAPON_TYPES.items():
                f.write('weapon_type %s %s\n' % (name, kind))
            for kind, scale in walk.TYPE_SCALE.items():
                f.write('type_scale %s %.4f %s\n' % (kind, scale, walk.TYPE_HOLSTER.get(kind, 'big')))
            # holster_weapon type name: the weapon each type's holster slots and draw clips are posed for
            # (walk.HOLSTER_WEAPON); WalkFigures.AsHeld lays another of its type in a slot by its hold against this one's.
            for kind, name in getattr(walk, 'HOLSTER_WEAPON', {}).items():
                f.write('holster_weapon %s %s\n' % (kind, name))
        # weapon_kind name kind: each weapon's drafted kind (walk.DRAFTED's 'kind'), so the game falls back to the right
        # kind's clips for one with none of its own (the triple rocket launcher plays drafted_launcher) and sorts it as
        # that kind (WalkFigures.KindOf); '<name>_slab' where its sprite slab's entry names another (walk.SLAB_DRAFTED).
        f.write('# weapon_kind name kind: walk.DRAFTED\'s kind per weapon; <name>_slab where SLAB_DRAFTED names another.\n')
        model_kinds = {n: e['kind'] for n, e in walk.DRAFTED.items() if e.get('kind') and not n.startswith(walk.SHIELD)}
        for name, kind in model_kinds.items():
            f.write('weapon_kind %s %s\n' % (name, kind))
        for name, e in getattr(walk, 'SLAB_DRAFTED', {}).items():
            if e.get('kind') and name in model_kinds and e['kind'] != model_kinds[name]:
                f.write('weapon_kind %s%s %s\n' % (name, walk.SLAB, e['kind']))
        if hasattr(walk, 'HOLSTERS'):
            f.write('# holster slot size bone x y z ax ay az roll behind ox oy oz: walk.HOLSTERS, where a\n')
            f.write('# weapon not held is drawn: its place at rest (model space, model units) and its line, out the way the game\n')
            f.write('# pushes it clear of garments.\n')
            f.write('# holster_melee slot x y z ax ay az roll: its melee_ place, aim and roll, for a melee weapon.\n')
            f.write('# holster_pack slot yes|no: the slot is used only with, or only without, a pack worn. holster_packs def ...: the\n')
            f.write('# apparel that counts as a pack (walk.HOLSTER_PACKS). holster_belt slot yes|no: the same with a belt.\n')
            if getattr(walk, 'HOLSTER_PACKS', None):
                f.write('holster_packs %s\n' % ' '.join(walk.HOLSTER_PACKS))
            hips = to_game(rig.matrix_world @ rig.data.bones[walk.HIPS].head_local)
            def game_dir(v):
                return (-v[0] + 0.0, v[2] + 0.0, -v[1] + 0.0)
            for slot, h in walk.HOLSTERS.items():
                line = [slot, h['size'], h['bone']]
                at, aim, roll = walk.holster_place(slot)
                p = hips + Vector(game_dir(at))
                nums = [p.x, p.y, p.z] + list(game_dir(aim)) + [roll, h.get('behind', 0.0)] + list(game_dir(h.get('out', (0.0, 1.0, 0.0))))
                line += ['%.4f' % (v + 0.0) for v in nums]
                f.write('holster %s\n' % ' '.join(line))
                if any(k in h for k in ('melee_at', 'melee_aim', 'melee_roll')):
                    at, aim, roll = walk.holster_place(slot, True)
                    p = hips + Vector(game_dir(at))
                    f.write('holster_melee %s %s\n' % (slot, ' '.join('%.4f' % (v + 0.0) for v in [p.x, p.y, p.z] + list(game_dir(aim)) + [roll])))
                if 'pack' in h:
                    f.write('holster_pack %s %s\n' % (slot, 'yes' if h['pack'] else 'no'))
                if 'belt' in h:
                    f.write('holster_belt %s %s\n' % (slot, 'yes' if h['belt'] else 'no'))
            if hasattr(walk, 'GEAR'):
                f.write('# gear mount bone x y z ox oy oz scale depth qx qy qz qw: walk.GEAR, where IsoRim\'s worn packs, belts and hip tools go: the\n')
                f.write('# model\'s reference point at rest (model space, model units), the way out past garments, the model\'s size (a share of\n')
                f.write('# IsoRim\'s), a belt\'s extra depth stretch and the model\'s turn at rest about its reference point (model space).\n')
                axes = Matrix(((-1, 0, 0), (0, 0, 1), (0, -1, 0)))   # as game_dir
                for mount, g in walk.GEAR.items():
                    p = hips + Vector(game_dir(g['at']))
                    q = (axes @ Euler([math.radians(v) for v in g.get('turn', (0.0, 0.0, 0.0))], 'XYZ').to_matrix() @ axes.transposed()).to_quaternion()
                    nums = [p.x, p.y, p.z] + list(game_dir(g['out'])) + [g['scale'], g.get('depth', 1.0), q.x, q.y, q.z, q.w]
                    f.write('gear %s %s %s\n' % (mount, g['bone'], ' '.join('%.4f' % (v + 0.0) for v in nums)))
            if hasattr(walk, 'HELMET_BACK'):
                f.write('# helmet_back kind bone x y z scale qx qy qz qw: walk.HELMET_BACK, where a helmet is carried on the back while\n')
                f.write('# undrafted (the helmetStow option), open or full (covering the whole head): its middle at rest (model space) before\n')
                f.write('# the push past what is worn, its size on top of the half-shrunk head\'s, and its turn from upright facing forward.\n')
                axes = Matrix(((-1, 0, 0), (0, 0, 1), (0, -1, 0)))   # as game_dir
                for kind, hb in walk.HELMET_BACK.items():
                    q = (axes @ Euler([math.radians(v) for v in hb['turn']], 'XYZ').to_matrix() @ axes.transposed()).to_quaternion()
                    p = hips + Vector(game_dir(hb['at']))
                    f.write('helmet_back %s %s %s\n' % (kind, hb['bone'], ' '.join('%.4f' % (v + 0.0) for v in [p.x, p.y, p.z, hb['scale'], q.x, q.y, q.z, q.w])))
            if hasattr(walk, 'PET_BACK'):
                f.write('# cuddle_pet along lift back: a cuddled pet (carry_cuddle) sits with its trunk\'s middle walk.PET_ALONG of the way\n')
                f.write('# from the left elbow to the wrist, walk.PET_LIFT (model units) over that line; the clips lay the right hand on\n')
                f.write('# a back walk.PET_BACK (model units) over that again.\n')
                f.write('cuddle_pet %.4f %.4f %.4f\n' % (walk.PET_ALONG, walk.PET_LIFT * walk.MODEL_LEG, walk.PET_BACK * walk.MODEL_LEG))
            if hasattr(walk, 'LOVIN_CLOSER'):
                f.write('# lovin_pair closer splay: at lovin with no blanket (lovin_L, lovin_R) each is drawn walk.LOVIN_CLOSER cells across\n')
                f.write('# the bed toward the other and turned walk.LOVIN_SPLAY degrees about its head, its hips away from the other\'s.\n')
                f.write('# Then r_along r_splay: the one playing lovin_R lies walk.LOVIN_R_ALONG cells further toward the foot and is\n')
                f.write('# turned walk.LOVIN_R_SPLAY degrees more.\n')
                f.write('lovin_pair %.4f %.4f %.4f %.4f\n' % (walk.LOVIN_CLOSER, walk.LOVIN_SPLAY, getattr(walk, 'LOVIN_R_ALONG', 0.0),
                                                           getattr(walk, 'LOVIN_R_SPLAY', 0.0)))
            if hasattr(walk, 'SPOON_ALONG'):
                f.write('# spoon_pair along big_closer little_closer: spooning at lovin (spoon_big_<side>, spoon_little_<side>) the big\n')
                f.write('# spoon lies walk.SPOON_ALONG cells further toward the foot of the bed, and each is drawn its closer cells across\n')
                f.write('# the bed toward the other (walk.SPOON_BIG_CLOSER, SPOON_LITTLE_CLOSER), not turned.\n')
                f.write('spoon_pair %.4f %.4f %.4f\n' % (walk.SPOON_ALONG, walk.SPOON_BIG_CLOSER, walk.SPOON_LITTLE_CLOSER))
            f.write('# draw_timing at: walk.DRAW_AT, where a draw clip\'s hand closes on the handle. draw_slide clip share: the share\n')
            f.write('# of the clip the game swings the weapon to the hand over, ending there (walk.DRAW_SIZES).\n')
            f.write('draw_timing %.4f\n' % walk.DRAW_AT)
            f.write('# game_scale scale height: walk.GAME_SCALE, cells per model unit for a grown pawn of the standard size (the\n')
            f.write('# size the clips aimed at things in the world were made for), and FIGURE_HEIGHT, the idle\'s height in model\n')
            f.write('# units, so the standard pawn stands scale times height cells tall (WalkFigures.ScaleUp, StandardHeight).\n')
            f.write('game_scale %.4f %.4f\n' % (walk.GAME_SCALE, FIGURE_HEIGHT))
            pick = getattr(walk, 'TOOL_CLIPS', {}).get('pickaxe')
            if pick is not None and 'hit' in pick:
                f.write('# pick_hit share: where the blow falls in work_pickaxe, 0 .. 1 through it (walk.TOOL_TAKES\' pickaxe), which the\n')
                f.write('# game lays on its strike (WalkFigures.PickPhase), work_pickaxe_idle looped between strokes.\n')
                f.write('pick_hit %.4f\n' % (pick['hit'] / pick['frames']))
            if hasattr(walk, 'HIP_GRAB'):
                f.write('# hip_timing grab slide: walk.HIP_GRAB, where hip_draw\'s hand closes on the hip gear in its slot, and\n')
                f.write('# walk.HIP_SLIDE, the share of the clip after that the game moves it from the slot into the hand over.\n')
                f.write('hip_timing %.4f %.4f\n' % (walk.HIP_GRAB, walk.HIP_SLIDE))
            if hasattr(walk, 'DRESS'):
                f.write('# dress_loop clip from to: the stretch of a dress_<kind> clip (shares of it, walk.DRESS[kind][\'loop\']\'s\n')
                f.write('# keys, the same pose at both ends) the game keeps at its own pace in a long EquipDelay, slowing the rest.\n')
                for kind, d in walk.DRESS.items():
                    f.write('dress_loop dress_%s %.4f %.4f\n' % (kind, d['at'][d['loop'][0]], d['at'][d['loop'][1]]))
            if hasattr(walk, 'SHIELD_GRAB'):
                f.write('# shield_timing grab slide: walk.SHIELD_GRAB, where shield_draw\'s hand closes on a shield\'s edge on the back,\n')
                f.write('# and walk.SHIELD_SLIDE, the share of the clip after that the game takes it from the back onto the hand over.\n')
                f.write('shield_timing %.4f %.4f\n' % (walk.SHIELD_GRAB, walk.SHIELD_SLIDE))
            for clip, (slot, _) in walk.draw_names().items():
                f.write('draw_slide %s %.4f\n' % (clip, walk.draw_slide(clip)))
            f.write('# draw_take clip grab join pass_from pass_to: a draw played from a tracker take (walk.DRAW_TAKE_SLOTS), shares\n')
            f.write('# of the clip: where its hand closes on the handle (in place of draw_timing), where the game starts easing its\n')
            f.write('# own hold in (both hands onto the weapon, HandContact.cs), and where the weapon goes from the left hand that\n')
            f.write('# drew it to the right hand (-1 -1: drawn by the hand that holds it).\n')
            for clip in walk.draw_names():
                if walk.draw_take(clip):
                    grab, join, pass_from, pass_to = walk.draw_shares(clip)
                    f.write('draw_take %s %.4f %.4f %.4f %.4f\n' % (clip, grab, join, -1.0 if pass_from is None else pass_from,
                                                                   -1.0 if pass_to is None else pass_to))
        f.write('# tool kind model side m00 m01 m02 m03 m10 .. m23: the work_<kind> clip\'s tool, IsoRim\'s Models/<model>.obj, riding\n')
        f.write('# that hand bone: the rows of its place in the rest pose (model space, model units), moved by the bone as posed.\n')
        for kind, model, side, m in tools:
            f.write('tool %s %s %s %s\n' % (kind, model, side, ' '.join('%.5f' % (m[r][c] + 0.0) for r in range(3) for c in range(4))))
        # The Rimbody gym clips' props and machines (gym_export.py).
        if GYM_LINES:
            f.write('# gym_prop clip slot model frames, then a p line a frame: the prop\'s placing (3x4 rows) of its model\'s points as\n')
            f.write('# IsoRim loads them, in the clips\' model space. gym_fixed clip model 3x4: the machine\'s placing. gym_once clip: a\n')
            f.write('# one-shot clip, not a loop. Models: pack:<the Rimbody meshes pack\'s OBJ>, carried (the carried thing).\n')
            for line in GYM_LINES:
                f.write(line)

def anim_parts(lines):
    """anim.txt's lines as {clip: its clip line and k lines}, {clip: [its over, gym_prop (with its p lines), gym_fixed and
    gym_once lines]}, {tool kind: its tool line}, and the other lines, a clip's block, a clip line or a tool line as the
    markers ('clip', name), ('of', name, i), ('tool', kind) where they were."""
    blocks, of, tools, rest = {}, {}, {}, []
    i = 0
    while i < len(lines):
        l = lines[i]
        word = l.split(' ', 2)
        if word[0] == 'clip':
            j = i + 1
            while j < len(lines) and lines[j].startswith('k '):
                j += 1
            blocks[word[1]] = lines[i:j]
            rest.append(('clip', word[1]))
            i = j
            continue
        if word[0] in ('over', 'gym_prop', 'gym_fixed', 'gym_once'):
            j = i + 1
            if word[0] == 'gym_prop':
                while j < len(lines) and lines[j].startswith('p '):
                    j += 1
            of.setdefault(word[1], []).append(lines[i:j])
            rest.append(('of', word[1], len(of[word[1]]) - 1))
            i = j
            continue
        if word[0] == 'tool':
            tools[word[1]] = l
            rest.append(('tool', word[1]))
        else:
            rest.append(l)
        i += 1
    return blocks, of, tools, rest

def clip_moved(a, b):
    """The most any bone of one clip block turns between two versions of it (degrees), or None if they differ in length."""
    if len(a) != len(b):
        return None
    most = 0.0
    for la, lb in zip(a[1:], b[1:]):
        qa = Quaternion([float(x) for x in la.split()[1:5]])
        qb = Quaternion([float(x) for x in lb.split()[1:5]])
        r = qa.conjugated() @ qb   # (its angle by atan2: acos near 1 reads the files' rounding as 0.2 degrees)
        most = max(most, 2.0 * math.degrees(math.atan2(Vector((r.x, r.y, r.z)).length, abs(r.w))))
    return most

def splice_anim(path, clips):
    """--only-clips: the clips baked put into anim.txt at path, each in place of the one of that name (a new one after the
    last clip), with its over and gym lines and its tool line (work_<kind>); every other line kept. The file before is
    kept in Models/unused. Refuses if the bones differ from the file's (a full export is needed)."""
    with open(path) as f:
        old = f.read().split('\n')
    tmp = tempfile.mkdtemp()
    try:
        write_anim(os.path.join(tmp, 'anim.txt'), clips)
        with open(os.path.join(tmp, 'anim.txt')) as f:
            new = f.read().split('\n')
    finally:
        shutil.rmtree(tmp)
    head = lambda L: [l for l in L if l.startswith(('bone ', 'keyed '))]
    if head(old) != head(new):
        raise SystemExit('ONLY: the bones in %s differ from the rig\'s now: a full export is needed' % path)
    ob, oo, ot, orest = anim_parts(old)
    nb, no, nt, nrest = anim_parts(new)
    names = [n for n, _, _ in clips]
    kinds = {n.split('~')[0][len('work_'):] + ('~' + n.split('~')[1] if '~' in n else '') for n in names if n.startswith('work_')}
    out_lines, placed = [], set()
    last_clip = max((i for i, r in enumerate(orest) if isinstance(r, tuple) and r[0] == 'clip'), default=-1)
    last_of = max((i for i, r in enumerate(orest) if isinstance(r, tuple) and r[0] == 'of'), default=last_clip)
    for i, r in enumerate(orest):
        if isinstance(r, tuple) and r[0] == 'clip':
            out_lines += nb[r[1]] if r[1] in names else ob[r[1]]
        elif isinstance(r, tuple) and r[0] == 'of':
            if r[1] not in names:
                out_lines += oo[r[1]][r[2]]
            elif r[1] not in placed:   # all the clip's own lines where its first was
                placed.add(r[1])
                for block in no.get(r[1], []):
                    out_lines += block
        elif isinstance(r, tuple) and r[0] == 'tool':
            out_lines.append(nt.get(r[1], ot[r[1]]) if r[1] in kinds else ot[r[1]])
        else:
            out_lines.append(r)
        if i == last_clip:   # clips new to the file after the last one
            for n in names:
                if n not in ob:
                    out_lines += nb[n]
        if i == last_of:   # over and gym lines of clips that had none before
            for n in names:
                if n not in placed and n in no and n not in oo:
                    placed.add(n)
                    for block in no[n]:
                        out_lines += block
    kept_tools = [k for k in kinds if k in nt and k not in ot]
    if kept_tools:   # a tool line new to the file, after the last tool line or at the end
        at = max((i for i, l in enumerate(out_lines) if l.startswith('tool ')), default=len(out_lines) - 1)
        out_lines[at + 1:at + 1] = [nt[k] for k in kept_tools]
    keep = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Models', 'unused',
                        'anim_before_only_%s.txt' % time.strftime('%Y-%m-%d_%H%M%S'))
    shutil.copyfile(path, keep)
    with open(path, 'w') as f:
        f.write('\n'.join(out_lines))
    for n in names:
        moved = clip_moved(ob[n], nb[n]) if n in ob else None
        print('ONLY %s: %s' % (n, 'new to anim.txt' if n not in ob else 'frames %d -> %d' % (len(ob[n]) - 1, len(nb[n]) - 1)
                                  if moved is None else 'a bone turns at most %.1f degrees from before' % moved))
    differ = [l for l in nrest if isinstance(l, str) and l not in set(r for r in orest if isinstance(r, str))]
    differ += ['tool %s' % k for k in nt if k not in kinds and nt[k] != ot.get(k)]
    if differ:
        print('ONLY kept %d line(s) of anim.txt as they were that walk.py would now write otherwise (a full export ships '
              'them): %s' % (len(differ), ' | '.join(l[:70] for l in differ[:8])))
    unmatched = [p for p in ONLY if p not in ONLY_MATCHED]
    if unmatched:
        print('ONLY WARNING: no clip is called %s' % ', '.join(unmatched))
    print('ONLY put %d clip(s) into %s in %.0f s; the file before is %s' % (len(names), path, time.time() - ONLY_T0, keep))

def upper_mask(hands, upper=None):
    """walk.UPPER (or upper) for every deforming bone: its own share, or its nearest listed parent's, or none; none either for
    the arm of a side hands (a walk.DRAFTED or walk.CARRY entry) leaves free (shoulder to hand), so it keeps the gait's
    swing."""
    free = [side for side in ('L', 'R') if side not in hands]
    upper = upper or walk.UPPER
    mask = {}
    for n in deform:
        b = rig.data.bones[n]
        while b is not None and b.name not in upper:
            b = b.parent
        mask[n] = upper[b.name] if b is not None else 0.0
        if any(n.split('.')[0] in ('shoulder', 'upper_arm', 'forearm', 'hand') and n.endswith('.' + side) for side in free):
            mask[n] = 0.0
    return mask

# Scale from the standing pose, so the figure is as tall as IsoRim's.
rig.animation_data_create()
rig.animation_data.action = None
walk.apply_pose(walk.stand_pose())
verts, normals, tris = posed_triangles()
top = max(v.z for v in verts)
if FIGURE_TOP_PIN is not None:
    print('SKIN figure height pinned: top %.5f (the figure measures %.5f)' % (FIGURE_TOP_PIN, top))
    top = FIGURE_TOP_PIN
scale = FIGURE_HEIGHT / top
face_tris, face_uvs, face_middle = find_face(verts, tris)

# The rest pose the weights are bound to: the mesh's own vertices (the Armature modifier is the body's only one).
if any(m.type != 'ARMATURE' for m in body.modifiers):
    raise SystemExit('the body has modifiers besides its Armature; apply them so the skin matches the frames')
if any(m.type == 'ARMATURE' and m.use_deform_preserve_volume for m in body.modifiers):
    print('WARNING: Preserve Volume is on; the game skins linearly, so the skinned figure will differ a little')
deforming = {g.index for g in body.vertex_groups if g.name in rig.data.bones and rig.data.bones[g.name].use_deform}
unweighted = [v.index for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in deforming) <= 1e-6]
if unweighted:   # Blender leaves these at rest while the body moves, so the SKIN check below fails by far
    print('WARNING: %d body vertices have no bone weights (%s)' % (len(unweighted), ', '.join(map(str, unweighted[:20]))))
rest = base_shape(body)
rest_normals = [(body.matrix_world.to_3x3() @ v.normal).normalized() for v in body.data.vertices]
rest_tris = tris
weights = []
for v in body.data.vertices:
    ws = [(bone_index[body.vertex_groups[g.group].name], g.weight) for g in v.groups
          if g.weight > 0 and body.vertex_groups[g.group].name in bone_index]
    total = sum(w for _, w in ws)
    weights.append([(b, w / total) for b, w in ws] if total > 0 else [(bone_index[walk.HIPS], 1.0)])
body_keys = key_deltas(body)
# A Basis moved without its keys (2026-12-14: the hip ring 557-570, moved on the Basis after the keys were made, so every
# key took it back to its old place, a notch at the top of the buttocks' cleft in every body type, and the garments'
# copies with it): a vertex that STALE_BODY_KEYS or more keys move by the same amount, as no shape would, is named in a
# STALE body line. Mend with anim_scripts/fix_stale_key_ring.py, then fix_stale_garment_keys.py.
def stale_body():
    found = []
    for v in range(len(rest)):
        moves = {}
        for name, ds in body_keys.items():
            d = ds[v]
            if d.length * scale > 1e-5:
                k = tuple(round(c * scale, 5) for c in d)
                moves.setdefault(k, []).append(name)
        same = max(moves.values(), key=len, default=[])
        if len(same) >= STALE_BODY_KEYS:
            found.append((v, len(same), Vector(next(k for k, n in moves.items() if n is same)).length))
    if found:
        print('STALE body: %d vertices moved alike by %d or more keys, as by a Basis moved without them (up to %.4f '
              'cells; %s)' % (len(found), STALE_BODY_KEYS, max(f[2] for f in found),
                              ' '.join('%d' % f[0] for f in found[:30])))
stale_body()
# Body styles (dev_notes/body_v2.md, "Body styles"): keys that are a whole body of their own, listed in the text block
# STYLE_TEXT as {"Name": {"shrink": s, "moves": {bone: [x, y, z]}}} (each bone's head's move at the whole key, Blender
# units, world; anim_scripts/curvy/export_blend.py writes it). Their joints are those moves, not anchor()'s guess from the
# flesh: such a key lengthens and shortens whole limbs, which the flesh round a joint doesn't say exactly. With no block
# (the shipped body), nothing changes.
STYLE_TEXT = 'M3AT body styles (json)'
BODY_STYLES = json.loads(bpy.data.texts[STYLE_TEXT].as_string()) if STYLE_TEXT in bpy.data.texts else {}
for _n in list(BODY_STYLES):
    if _n not in body_keys:
        print('WARNING body style %s has no key on the body: left out' % _n)
        del BODY_STYLES[_n]
if BODY_STYLES:
    print('SKIN body styles: %s' % ', '.join('%s (head %.3f)' % (n, st.get('shrink', 0.0)) for n, st in BODY_STYLES.items()))

def style_joint_move(key, bone):
    """A body style's saved move of the bone's head, Blender units and axes as body_keys' moves (write_skin turns it into
    the game's); zero for a bone it doesn't list."""
    m = BODY_STYLES[key].get('moves', {}).get(bone)
    return Vector(m) if m else Vector()

def style_world_move(key, p):
    """The same for the rig's bone whose rest head (armature space) is p, in Blender units (export_rig's head_move)."""
    for b in rig.data.bones:
        if (b.head_local - p).length < 1e-6:
            m = BODY_STYLES[key].get('moves', {}).get(b.name)
            return Vector(m) if m else Vector()
    return moved(anchor(rig.matrix_world @ p), body_keys[key])
rest_tree = kdtree.KDTree(len(rest))
for i, p in enumerate(rest):
    rest_tree.insert(p, i)
rest_tree.balance()
body_tree = BVHTree.FromPolygons(rest, rest_tris)
if ONLY is None:
    write_skin(os.path.join(out, 'skin.txt'))
rig_file = os.path.join(out, 'rig.txt')
if ONLY is not None:
    pass
elif RIG_HELPERS:
    export_rig.write(rig_file, rig, deform, CLIP_BONES, scale, list(body_keys),
                     lambda key, p: style_world_move(key, p) if key in BODY_STYLES else moved(anchor(rig.matrix_world @ p), body_keys[key]))
elif os.path.exists(rig_file):
    os.remove(rig_file)   # an older export's, from a rig that had helpers
# (a SEAMS garment moved to just after its source, the rest in their order, as which garment is written first names an
# image shared by several)
write_order = [g for g in garments if g.name not in SEAMS]
for g in garments:
    if g.name in SEAMS:
        at = next((k + 1 for k, s in enumerate(write_order) if s.name == SEAMS[g.name]), len(write_order))
        write_order.insert(at, g)
_scripts_dir = os.path.dirname(os.path.abspath(__file__))
_inputs_time = max([os.path.getmtime(bpy.data.filepath)] + [os.path.getmtime(os.path.join(_scripts_dir, n))
                   for n in os.listdir(_scripts_dir) if n.endswith('.py')])
_glb_of = {}
for _path in glbs:
    _n = os.path.splitext(os.path.basename(_path))[0]
    _glb_of[_n[:1].upper() + _n[1:]] = _path
kept_garments = []
for _n in os.listdir(out):
    if _n.endswith('.part'):
        os.remove(os.path.join(out, _n))   # a garment a stopped run was writing
for g in write_order:
    path = os.path.join(out, 'garment_%s.txt' % g.name)
    if RESUME_OK and os.path.exists(path) and g.name not in SEAMS and g.name not in SEAMS.values() \
            and not Props(g).get('held', False) \
            and os.path.getmtime(path) > max(_inputs_time, os.path.getmtime(_glb_of[g.name]) if g.name in _glb_of else 0.0):
        # (its image and pixels noted as written_texture would, so a garment after it sharing either shares the file)
        tex = next((l.split()[1] for l in open(path) if l.startswith('texture ')), None)
        image = base_colour_image(g) if g.data.uv_layers.active else None
        if tex and image is not None:
            props = Props(g)
            written_textures.setdefault(image.name, tex)
            written_pixels.setdefault(texture_pixels(image, not (props.get('cutout', False) or props.get('tint_mask', False)))[0], tex)
        if tex:
            written_textures['kept ' + g.name] = tex
        kept_garments.append(g.name)
        continue
    # (written whole or not at all: a run stopped part way leaves no half-written garment for --resume to keep)
    write_garment(g, path + '.part')
    os.replace(path + '.part', path)
if kept_garments:
    print('RESUME kept %d garment(s) from the run before: %s' % (len(kept_garments), ', '.join(kept_garments)))
# What an older export wrote for a garment since renamed or removed: skin.txt no longer lists it, so the game never reads
# it, but it ships, and a name differing from a kept one only by case is one file on Windows, which may keep either.
written = {'garment_%s.txt' % g.name for g in garments} | set(written_textures.values())
for name in sorted(os.listdir(out)) if ONLY is None else ():
    if name.startswith('garment_') and name.endswith(('.txt', '.png')) and name not in written:
        os.remove(os.path.join(out, name))
        print('GARMENT removed %s, left by an older export' % name)
# The cat ears and tail: parts with armatures of their own, not garments (export_cat.py).
import export_cat
if ONLY is None:
    export_cat.write(out, scale)

# The horns, made from the head in skin.txt (make_horns.py).
import make_horns
if ONLY is None:
    make_horns.write(out)
if NO_CLIPS:
    import hide_edges
    hide_edges.run(out)
    print('EXPORT --no-clips: skin, rig, garments, ears, tails and horns written; anim.txt, clip.txt and the frames left as they were')
    sys.exit(0)

clips = []
masks = {}
write_frame('idle', scale, files=ONLY is None)   # the still pose: idle.obj for the baked figure; the skinned one takes the loop below

def export_cycle(prefix, gait, files=True):
    global clip_frames
    walk.set_gait(gait)
    if not baked(prefix):   # (--only-clips: its ground per cycle is still worked out, which needs no bake)
        return walk.ground_per_cycle() * rig.matrix_world.to_scale().y * scale, 0.0, 0
    files = files and ONLY is None
    act, worst = walk.bake(prefix)
    clip_frames = []
    for f in range(walk.FRAMES):
        sc.frame_set(f + 1)
        tris = write_frame('%s_%02d' % (prefix, f) if files else prefix, scale, files=files)
    clips.append((prefix, clip_frames, 0.0))
    # cells an adult covers in one cycle (two steps): armature units -> world -> cells
    return walk.ground_per_cycle() * rig.matrix_world.to_scale().y * scale, worst, len(tris)

ground, worst, count = export_cycle('walk', 0.0)
grounds = [ground]
for level in range(1, RUN_LEVELS + 1):
    g, w, _ = export_cycle('run%d' % level, level / RUN_LEVELS)
    grounds.append(g)
    worst = max(worst, w)
# The men's walk and run levels (walk.MALE_*: the arms splayed less), for the skinned figure only. The arms don't change
# the ground covered, so they share the walk's and run's ground_per_cycle.
MALE = hasattr(walk, 'as_male')
if MALE:
    with walk.as_male():
        export_cycle('walk_m', 0.0, files=False)
        for level in range(1, RUN_LEVELS + 1):
            worst = max(worst, export_cycle('run%d_m' % level, level / RUN_LEVELS, files=False)[1])


def export_loop(name, at, n, seconds):
    """A clip for the skinned figure only (no OBJ frames): n frames of at round one loop, timed by the clock (seconds) or
    by the ground covered (0). Then each of its walk.VARIANTS as name~2, name~3 and so on, posed with that variant's
    numbers (n and seconds may be functions of nothing, so a variant with another mocap clip has its own). Returns the
    worst overreach."""
    global clip_frames
    worst = 0.0
    for i, numbers in enumerate([{}] + walk.variants(name)):
        clip = name if i == 0 else '%s~%d' % (name, i + 1)
        if not baked(clip):
            continue
        with walk.varied(numbers):
            frames = n() if callable(n) else n
            walk.set_gait(0.0)
            _, w = walk.bake_loop(clip, at, frames)
            worst = max(worst, w)
            clip_frames = []
            for f in range(frames):
                sc.frame_set(f + 1)
                write_frame(clip, scale, files=False)
            clips.append((clip, clip_frames, seconds() if callable(seconds) else seconds))
    return worst

# Sitting, lying (also the dead) and crawling: the game lays the lying and crawling clips down itself.
# Standing: the idle, and one drafted loop per weapon kind, each with the bones it takes when laid over a gait. A weapon
# posed just as its kind is gets none (the game falls back to the kind's clip).
pose_worst = export_loop('idle', walk.stand_at, walk.loop_frames(walk.IDLE_SECONDS), walk.IDLE_SECONDS)
if MALE:
    with walk.as_male():   # the men's idle (above)
        pose_worst = max(pose_worst, export_loop('idle_m', walk.stand_at, walk.loop_frames(walk.IDLE_SECONDS), walk.IDLE_SECONDS))
drafted_clips = [k for k in walk.DRAFTED
                 if 'kind' not in walk.DRAFTED[k] or walk.drafted_entry(k) != walk.drafted_entry(walk.DRAFTED[k]['kind'])]
# With a shield up: each one-handed weapon held otherwise than its kind gets its kind's shield stance with its own grip
# (walk.shielded_entry), drafted_shield_<defName>. A shield stance takes the left arm too (the guard).
drafted_clips += [walk.SHIELD + n for n in walk.shielded_names()] if hasattr(walk, 'shielded_names') else []
for kind in drafted_clips:
    pose_worst = max(pose_worst, export_loop('drafted_' + kind, lambda t, k=kind: walk.stand_at(t, k),
                                             walk.loop_frames(walk.DRAFT_SECONDS), walk.DRAFT_SECONDS))
    hands = walk.drafted_entry(kind)
    masks['drafted_' + kind] = upper_mask(dict(hands, L=True) if hands.get('shield') else hands)
# Aiming: per aimed weapon (and kind), aim_ and fire_ (and a bow's nock_), one frame per pitch from the lowest aim to the
# highest, laid over the gait from the waist up with both hands taken; the game picks between frames by the pitch.
aim_worst = 0.0
for name in walk.aimed_names():
    for stage in walk.aim_stages(name):
        clip = '%s_%s' % (stage, name)
        aim_worst = max(aim_worst, export_loop(clip, lambda t, n=name, s=stage: walk.aim_at(t, n, s), walk.AIM_PITCHES, 0.0))
        masks[clip] = upper_mask('LR', walk.AIM_UPPER)
# The sprite slab's stances and aims (walk.SLAB_DRAFTED, SLAB_AIMED: as they were before the holds were redone for IsoRim's
# weapon models), as '<clip>_slab'. The game takes a weapon's own slab clip, else its kind's, else the clip it plays with
# the model (WalkFigures.SlabClip), so one is written only where that chain would pose it otherwise. Unarmed is never a
# slab.
if getattr(walk, 'SLAB_DRAFTED', None) is not None:
    def drafted_key(name):
        return repr(walk.drafted_entry(name))

    def aim_key(name):
        return repr((walk.aimed_entry(name), walk.WEAPONS[name]))

    def kinds_first(names):
        return sorted(names, key=lambda k: 'kind' in walk.DRAFTED.get(k, {}))

    model_drafted = {k: drafted_key(k) for k in walk.DRAFTED}
    model_aimed = walk.aimed_names()
    model_aim = {k: aim_key(k) for k in model_aimed}
    slab_drafted, slab_aims = {}, {}
    with walk.varied(walk.slab_numbers()):
        for name in kinds_first(walk.DRAFTED):
            kind = walk.DRAFTED[name].get('kind', name)
            if kind == 'unarmed':
                continue
            own = drafted_key(name)
            fallback = slab_drafted.get(kind) or model_drafted[name if name in drafted_clips else kind]
            if own != fallback:
                slab_drafted[name] = own
                pose_worst = max(pose_worst, export_loop('drafted_' + name + walk.SLAB, lambda t, k=name: walk.stand_at(t, k),
                                                         walk.loop_frames(walk.DRAFT_SECONDS), walk.DRAFT_SECONDS))
                masks['drafted_' + name + walk.SLAB] = upper_mask(walk.drafted_entry(name))
        for name in kinds_first(walk.aimed_names()):
            kind = walk.DRAFTED.get(name, {}).get('kind', name)
            own = aim_key(name)
            fallback = slab_aims.get(kind) or model_aim.get(name if name in model_aimed else kind)
            if own != fallback:
                slab_aims[name] = own
                for stage in walk.aim_stages(name):
                    clip = '%s_%s%s' % (stage, name, walk.SLAB)
                    aim_worst = max(aim_worst, export_loop(clip, lambda t, n=name, s=stage: walk.aim_at(t, n, s),
                                                           walk.AIM_PITCHES, 0.0))
                    masks[clip] = upper_mask('LR', walk.AIM_UPPER)
    print('SLAB drafted %s; aimed %s' % (', '.join(slab_drafted), ', '.join(slab_aims)))
# Striking: one melee blow per kind (and per weapon held too differently to swing in them) and one throw per hand, from
# the guard round to it again, laid over the gait from the waist up with both hands taken. The game plays each by the
# blow's timing, not on the clock.
strikes = walk.strike_names()
for clip in strikes:
    aim_worst = max(aim_worst, export_loop(clip, lambda t, c=clip: walk.strike_at(t, c), getattr(walk, 'STRIKE_BAKE_FRAMES', walk.STRIKE_FRAMES), 0.0))
    masks[clip] = upper_mask('LR', walk.STRIKE_UPPER)
# Drawing from each holster slot, for each type of weapon that goes in it, laid on from the waist up with only the hand
# that draws taken (the fingers of the other are its own too). The game plays each by how far through the draw it is, and
# backwards to holster it.
draws = walk.draw_names()
draw_worst = {}
# A draw played from a tracker take (walk.DRAW_TAKE_SLOTS) takes both arms: the other hand comes to the weapon as the
# performer's did.
for clip in draws:
    draw_worst[clip] = export_loop(clip, lambda t, c=clip: walk.draw_at(t, c), walk.draw_frames(clip), walk.draw_seconds(clip))
    side = walk.draw_hands(clip)
    free = '' if side == 'LR' else 'L' if side == 'R' else 'R'
    masks[clip] = {n: 0.0 if n.split('.')[0] in ('hand', 'thumb') and n.split('.')[1] == free else v
                   for n, v in upper_mask(side, walk.DRAW_UPPER).items()}
# Carrying: one loop per load, laid over the gait as the drafted stance is (the fireman's left arm keeps the gait's
# swing); the carried person has a loop of its own, in the carrier's rest space.
for kind in walk.CARRY:
    seconds = walk.carry_seconds(kind)   # the play loop (rocking a baby) is longer
    pose_worst = max(pose_worst, export_loop('carry_' + kind, lambda t, k=kind: walk.carry_at(t, k),
                                             walk.loop_frames(seconds), seconds))
    masks['carry_' + kind] = upper_mask(walk.CARRY[kind].get('hands', walk.CARRY[kind]))
    if kind != 'item' and not walk.CARRY[kind].get('pet') and not walk.CARRY[kind].get('self'):
        export_loop('carried_' + kind, lambda t, k=kind: (walk.carried_at(k, t), 0.0),
                    walk.loop_frames(seconds), seconds)
# Hurt: one loop per wounded place and side, from the waist up over whatever the legs do; the arm it leaves free keeps
# the gait's swing.
for kind in walk.hurt_kinds():
    pose_worst = max(pose_worst, export_loop('hurt_' + kind, lambda t, k=kind: walk.hurt_at(t, k),
                                             walk.loop_frames(walk.HURT_SECONDS), walk.HURT_SECONDS))
    masks['hurt_' + kind] = upper_mask(walk.hurt_hands(kind), walk.HURT_UPPER)
# Cowering (FleeAndCower): hunched with both hands drawn up in front of the chest, from the waist up over the run (the legs keep their
# gait); standing still, the whole figure crouched on bent knees as well.
pose_worst = max(pose_worst, export_loop('cower', walk.cower_at, walk.loop_frames(walk.CRY_SECONDS), walk.CRY_SECONDS),
                 export_loop('hunker', walk.hunker_at, walk.loop_frames(walk.CRY_SECONDS), walk.CRY_SECONDS))
masks['cower'] = upper_mask('LR', walk.CRY_UPPER)
# Taking cover: crouched low on the drafted stance's feet, the whole figure, the drafted stance or the aim laid over it from
# the waist up in the game (WalkFigures.CoverOf), at a share by the cover beside the pawn.
if hasattr(walk, 'cover_at'):
    pose_worst = max(pose_worst, export_loop('cover', walk.cover_at, walk.loop_frames(walk.COVER_SECONDS), walk.COVER_SECONDS))
# Leading on a rope: the right arm only, reached a little back, over whatever the rest is doing.
pose_worst = max(pose_worst, export_loop('lead', walk.lead_at, walk.loop_frames(walk.LEAD_SECONDS), walk.LEAD_SECONDS))
masks['lead'] = upper_mask('R', walk.LEAD_UPPER)
# Rubbing the hands for warmth: both arms and the trunk from the waist up, over whatever the legs do.
if getattr(walk, 'RUB_CLIP', None) is not None:
    pose_worst = max(pose_worst, export_loop('rub', walk.rub_at, walk.RUB_CLIP['frames'], walk.RUB_SECONDS))
    masks['rub'] = upper_mask('LR', walk.RUB_UPPER)
# Talking: the same, over the idle, the sit or the walk.
if getattr(walk, 'TALK_CLIP', None) is not None:
    pose_worst = max(pose_worst, export_loop('talk', walk.talk_at, lambda: walk.TALK_CLIP['frames'], lambda: walk.TALK_SECONDS))
    masks['talk'] = upper_mask('LR', walk.TALK_UPPER)
# Teaching a lesson at a school desk: the same, over the idle or the sit (the game turns the head to the pupil).
if hasattr(walk, 'teach_at'):
    pose_worst = max(pose_worst, export_loop('teach', walk.teach_at, walk.loop_frames(walk.TEACH_SECONDS), walk.TEACH_SECONDS))
    masks['teach'] = upper_mask('LR', walk.TEACH_UPPER)
# A wave in passing (a social interaction): the right arm only, once through, its first and last frames hanging.
if hasattr(walk, 'wave_at'):
    wave_frames = walk.loop_frames(walk.WAVE_SECONDS)
    pose_worst = max(pose_worst, export_loop('wave', lambda t: walk.wave_at(t * wave_frames / (wave_frames - 1)),
                                             wave_frames, walk.WAVE_SECONDS))
    masks['wave'] = upper_mask('R', walk.WAVE_UPPER)
# Sad (a sad wander): slumped from the waist up over the gait, the arms only part of the way, so the walk still swings
# them a little.
if hasattr(walk, 'sad_at'):
    pose_worst = max(pose_worst, export_loop('sad', walk.sad_at, walk.loop_frames(walk.SAD_SECONDS), walk.SAD_SECONDS))
    masks['sad'] = {n: w * (walk.SAD_ARMS if n.split('.')[0] in ('shoulder', 'upper_arm', 'forearm', 'hand', 'thumb')
                            else 1.0)
                    for n, w in upper_mask('LR', walk.SAD_UPPER).items()}
# Drunk: a sway on the plain stance, every turn none at the first frame, which the game adds on top of whatever the
# figure does (SkinnedFigure.Nudge): drunk the trunk, neck and head (the arms riding the chest), drunk_arms the upper
# arms hanging back against it, only with the hands free. One clip posed once, written twice with each one's bones.
if hasattr(walk, 'drunk_at'):
    pose_worst = max(pose_worst, export_loop('drunk', walk.drunk_at, walk.loop_frames(walk.DRUNK_SECONDS), walk.DRUNK_SECONDS),
                     export_loop('drunk_arms', walk.drunk_at, walk.loop_frames(walk.DRUNK_SECONDS), walk.DRUNK_SECONDS))
    masks['drunk'] = upper_mask('', walk.DRUNK_UPPER)
    masks['drunk_arms'] = {n: 1.0 if n.split('.')[0] == 'upper_arm' else 0.0 for n in deform}
# On fire: patting at the flames on itself, from the waist up over the run.
if hasattr(walk, 'burn_at'):
    pose_worst = max(pose_worst, export_loop('burning', walk.burn_at, walk.loop_frames(walk.BURN_SECONDS), walk.BURN_SECONDS))
    masks['burning'] = upper_mask('LR', walk.BURN_UPPER)
# Reloading: the same, over the drafted stance (the game stretches it over the reload's time).
if getattr(walk, 'RELOAD_CLIP', None) is not None:
    pose_worst = max(pose_worst, export_loop('reload', walk.reload_at, walk.RELOAD_CLIP['frames'], walk.RELOAD_SECONDS))
    masks['reload'] = upper_mask('LR', walk.RELOAD_UPPER)
# Eating: both arms and the trunk from the waist up, over the sit (at a table) or the idle (the meal in hand).
for name, at in (('eat_sit', getattr(walk, 'eat_sit_at', None)), ('eat_stand', getattr(walk, 'eat_stand_at', None))):
    clip = getattr(walk, name.upper() + '_CLIP', None)
    if clip is not None:
        # As functions, so a variant with another mocap clip (walk.VARIANTS) has its own length.
        pose_worst = max(pose_worst, export_loop(name, at, lambda n=name: getattr(walk, n.upper() + '_CLIP')['frames'],
                                                 lambda n=name: getattr(walk, n.upper() + '_SECONDS')))
        masks[name] = upper_mask('LR', walk.EAT_UPPER)
# Taking drugs, the same way: smoking a joint (a loop, its joint on the right hand by its tool line, below; the left arm
# left to the idle or the sit) and taking a pill or a powder (once through, the game playing it over the chew, as the
# toss is played).
if hasattr(walk, 'smoke_at'):
    pose_worst = max(pose_worst, export_loop('smoke', walk.smoke_at, walk.loop_frames(walk.SMOKE_SECONDS), walk.SMOKE_SECONDS))
    masks['smoke'] = upper_mask('R', walk.EAT_UPPER)
if hasattr(walk, 'pill_at'):
    pose_worst = max(pose_worst, export_loop('pill', lambda t: walk.pill_at(t * walk.PILL_FRAMES / (walk.PILL_FRAMES - 1)),
                                             walk.PILL_FRAMES, walk.PILL_SECONDS))
    masks['pill'] = upper_mask('LR', walk.EAT_UPPER)
# Reading: the same, over the sit or the idle, the open book on the left hand (its tool line, below).
if hasattr(walk, 'read_at'):
    pose_worst = max(pose_worst, export_loop('read', walk.read_at, walk.loop_frames(walk.READ_SECONDS), walk.READ_SECONDS))
    masks['read'] = upper_mask('LR', walk.EAT_UPPER)
    # The book held out to someone sat beside, on its left or right (Romance on the Rim's shared reading).
    if hasattr(walk, 'read_show_L_at'):
        for side in ('L', 'R'):
            name = 'read_show_' + side
            pose_worst = max(pose_worst, export_loop(name, getattr(walk, name + '_at'), walk.loop_frames(walk.READ_SECONDS), walk.READ_SECONDS))
            masks[name] = upper_mask('LR', walk.EAT_UPPER)
# Researching sat at the bench: both arms and the trunk from the waist up, over the sit.
if getattr(walk, 'RESEARCH_CLIP', None) is not None:
    # (poring over papers, walk.PORE, 2026-12-14 night: a loop of its own length; else the inspect clip's)
    pore = getattr(walk, 'PORE', False)
    pose_worst = max(pose_worst, export_loop('work_research', walk.research_at, walk.PORE_FRAMES if pore else walk.RESEARCH_CLIP['frames'],
                                             walk.PORE_SECONDS if pore else walk.RESEARCH_SECONDS))
    masks['work_research'] = upper_mask('LR', walk.EAT_UPPER)
    # Standing at the bench, the same on the standing pose, the whole figure in place of the idle.
    if hasattr(walk, 'research_stand_at'):
        pose_worst = max(pose_worst, export_loop('work_research_stand', walk.research_stand_at, walk.RESEARCH_CLIP['frames'],
                                                 walk.RESEARCH_SECONDS))
    # With no seat, sat cross-legged on the floor, the whole figure in place of the idle.
    if hasattr(walk, 'research_floor_at') and getattr(walk, 'MEDITATE_CLIP', None) is not None:
        pose_worst = max(pose_worst, export_loop('work_research_floor', walk.research_floor_at, walk.RESEARCH_CLIP['frames'],
                                                 walk.RESEARCH_SECONDS))
# Generic work by where it is done: knelt at the ground (plant, knelt on both knees planting, from Maru's own tracker
# take; sow, crouched hunched over, and its bent-over variant are left out for now, as no job plays them) and stood at
# a bench, the whole figure in place of the idle; sat at a bench and sat with no bench, from the waist up over the sit,
# as researching is.
for name in ('crouch', 'plant', 'bench', 'bench_sit', 'chair'):
    clip = getattr(walk, name.upper() + '_CLIP', None)
    if clip is not None:
        # Read at each variant, which may play another mocap clip (sow's bent-over one).
        pose_worst = max(pose_worst, export_loop('work_' + name, getattr(walk, name + '_at'),
                                                 lambda n=name: getattr(walk, n.upper() + '_CLIP')['frames'],
                                                 lambda n=name: getattr(walk, n.upper() + '_SECONDS')))
        if name in ('bench_sit', 'chair'):
            masks['work_' + name] = upper_mask('LR', walk.EAT_UPPER)
# Taming: the right hand held out to the animal palm up (walk.tame_at), stood at a tall one, knelt on the ground work's
# kneel by a low one; the whole figure in place of the idle.
if hasattr(walk, 'tame_at'):
    pose_worst = max(pose_worst, export_loop('work_tame', walk.tame_at, walk.loop_frames(walk.TAME_SECONDS), walk.TAME_SECONDS))
    if getattr(walk, 'CROUCH_CLIP', None) is not None:
        pose_worst = max(pose_worst, export_loop('work_tame_kneel', walk.tame_kneel_at, walk.CROUCH_CLIP['frames'],
                                                 walk.CROUCH_SECONDS))
# Reaching to a switch, a lamp or a lid (Flick, Open): the right hand pressed out in front, the whole figure in place of
# the idle.
if hasattr(walk, 'reach_at'):
    pose_worst = max(pose_worst, export_loop('work_reach', walk.reach_at, walk.loop_frames(walk.REACH_SECONDS), walk.REACH_SECONDS))
# Beating out a fire: stomping it out on the floor (work_stomp, and work_stomp~2 with the other foot) and patting it
# out on a structure or furniture (work_pat), each a loop of one beat a foot or hand, the whole figure in place of the
# idle; the game plays them by its beats (WalkFigures.BeatPhase), not the clock.
if hasattr(walk, 'stomp_at'):
    pose_worst = max(pose_worst, export_loop('work_stomp', walk.stomp_at, walk.STOMP_FRAMES, walk.BEAT_SECONDS),
                     export_loop('work_pat', walk.pat_at, walk.PAT_FRAMES, walk.BEAT_SECONDS * walk.PAT_HITS))
# Playing music (walk.MUSIC): the keyboard (the piano and harpsichord), the harp and the drum, stood at it (the whole
# figure in place of the idle) or sat on a seat at it (from the waist up over the sit, as working sat at a bench is).
if hasattr(walk, 'MUSIC'):
    for name in ('piano', 'harp', 'drum'):
        seconds = walk.MUSIC[name]['seconds']
        pose_worst = max(pose_worst, export_loop('work_' + name, getattr(walk, name + '_at'), walk.loop_frames(seconds), seconds),
                         export_loop('work_%s_sit' % name, getattr(walk, name + '_sit_at'), walk.loop_frames(seconds), seconds))
        masks['work_%s_sit' % name] = upper_mask('LR', walk.EAT_UPPER)
# Casting: the left hand raised to the target (or reached out to touch it), over whatever the rest is doing; the right arm
# keeps its own (a weapon's stance, or the gait's swing).
pose_worst = max(pose_worst, export_loop('cast', walk.cast_at, walk.loop_frames(walk.CAST_SECONDS), walk.CAST_SECONDS),
                 export_loop('cast_touch', walk.cast_touch_at, walk.loop_frames(walk.CAST_SECONDS), walk.CAST_SECONDS))
masks['cast'] = masks['cast_touch'] = upper_mask('L', walk.CAST_UPPER)
# Hip gear (a psychic lance, orbital targeter or tornado generator): taken from its slot on the right shoulder with the
# left hand (the game plays hip_draw backwards to put it back), held ready with that arm only while drafted, and pointed
# at the target by the pitch while it is used (hip_aim, and hip_fire as it goes off), the trunk and head coming too. It
# rides the left hand as one place in the hand's rest frame (its tool line, below).
if hasattr(walk, 'shield_at'):
    pose_worst = max(pose_worst, export_loop('shield', walk.shield_at, walk.loop_frames(walk.SHIELD_SECONDS), walk.SHIELD_SECONDS))
    masks['shield'] = upper_mask('L', walk.SHIELD_UPPER)
# Taking each shield carried on the back into the guard (shield_draw_<name>, the game plays it backwards to put it back):
# the left hand round to its edge and back into the guard, the trunk turning to meet it.
for _name, _rim in sorted(shield_rims.items()):
    draw_worst['shield_draw_' + _name] = export_loop('shield_draw_' + _name, lambda t, r=_rim: walk.shield_draw_at(t, r),
                                                     walk.SHIELD_DRAW_FRAMES, walk.SHIELD_DRAW_SECONDS)
    masks['shield_draw_' + _name] = upper_mask('L', walk.SHIELD_DRAW_UPPER)
if hasattr(walk, 'hip_hold_at'):
    pose_worst = max(pose_worst, export_loop('hip_hold', walk.hip_hold_at, walk.loop_frames(walk.HIP_SECONDS), walk.HIP_SECONDS))
    masks['hip_hold'] = upper_mask('L', walk.HIP_UPPER)
    for stage, at in (('aim', walk.hip_aim_at), ('fire', walk.hip_fire_at)):
        aim_worst = max(aim_worst, export_loop('hip_' + stage, at, walk.AIM_PITCHES, 0.0))
        masks['hip_' + stage] = upper_mask('L', walk.HIP_AIM_UPPER)
    draw_worst['hip_draw'] = export_loop('hip_draw', walk.hip_draw_at, walk.HIP_DRAW_FRAMES, walk.HIP_DRAW_SECONDS)
    masks['hip_draw'] = upper_mask('L', walk.HIP_AIM_UPPER)
    print('HIP gear: the hand %.4f leg lengths short of the slot' % walk.hip_draw_keys()['gap'])
# Flinching: one jolt per way the figure is pushed, from the plain stance (the first frame) and back; the game adds each
# bone's turn from that first frame on top of any pose (its over line: the bones it nudges), by the ticks since the hit.
for way in walk.FLINCH_WAYS:
    pose_worst = max(pose_worst, export_loop('flinch_' + way, lambda t, w=way: walk.flinch_at(t, w), walk.FLINCH_FRAMES, 0.0))
    masks['flinch_' + way] = upper_mask('LR', walk.FLINCH_UPPER)
# Staggered: a stumble to one knee and back up, once through, its first and last frames standing (the game plays it by
# how far through the stagger the pawn is), the whole figure standing still and from the waist up over the slowed gait.
# Stunned: dazed, the whole figure in place of the idle, from the waist up on the move.
pose_worst = max(pose_worst, export_loop('reel', lambda t: walk.reel_at(t * walk.REEL_FRAMES / (walk.REEL_FRAMES - 1)),
                                         walk.REEL_FRAMES, walk.REEL_SECONDS),
                 export_loop('daze', walk.daze_at, walk.loop_frames(walk.DAZE_SECONDS), walk.DAZE_SECONDS))
masks['reel'] = upper_mask('LR', walk.REEL_UPPER)
masks['daze'] = upper_mask('LR', walk.DAZE_UPPER)
# Tossing a horseshoe or a hoopstone stone: one underhand pitch, once through, its first and last frames the idle's first
# (the game plays it round the tick it throws the fleck, WalkFigures.TossOf), the whole figure standing, from the waist up
# seated.
if hasattr(walk, 'toss_at'):
    pose_worst = max(pose_worst, export_loop('toss', lambda t: walk.toss_at(t * walk.TOSS_FRAMES / (walk.TOSS_FRAMES - 1)),
                                             walk.TOSS_FRAMES, walk.TOSS_SECONDS))
    masks['toss'] = upper_mask('LR', walk.TOSS_UPPER)
# Throwing a snowball (Romance on the Rim's snowball fight): one quick overhand throw, as the toss is played.
if hasattr(walk, 'snowball_at'):
    pose_worst = max(pose_worst, export_loop('snowball', lambda t: walk.snowball_at(t * walk.SNOW_FRAMES / (walk.SNOW_FRAMES - 1)),
                                             walk.SNOW_FRAMES, walk.SNOW_SECONDS))
    masks['snowball'] = upper_mask('LR', walk.SNOW_UPPER)
# Putting on apparel (the Wear job; taking it off, RemoveApparel, is the same played backwards): one clip per kind,
# once through, its first and last frames the idle's first, the whole figure standing (WalkFigures.DressOf). Each with a
# stretch the game keeps at its own pace in a long EquipDelay, its `dress_loop` line below.
if hasattr(walk, 'dress_at'):
    for kind in walk.DRESS:
        n = walk.dress_frames(kind)
        pose_worst = max(pose_worst, export_loop('dress_' + kind, lambda t, k=kind, n=n: walk.dress_at(t * n / (n - 1), k),
                                                 n, walk.DRESS[kind]['seconds']))
        masks['dress_' + kind] = upper_mask('LR', walk.DRESS_UPPER)
# Climbing out of a raised pool over its wall (Dubs Bad Hygiene's, the IsoRim pack's model): once through, the whole
# figure, from the water to standing outside; the game plays it backwards to get in (WalkFigures.PoolClimb).
if hasattr(walk, 'climb_at'):
    n = walk.climb_frames()
    pose_worst = max(pose_worst, export_loop('pool_climb', lambda t, n=n: walk.climb_at(t * n / (n - 1)), n, walk.CLIMB['seconds']))
    masks['pool_climb'] = upper_mask('LR', walk.DRESS_UPPER)
if hasattr(walk, 'vault_at'):
    # Vaulting the same wall in passing: the game plays it by where the pawn is across it (WalkFigures.PoolVault).
    n = walk.vault_frames()
    pose_worst = max(pose_worst, export_loop('pool_vault', lambda t, n=n: walk.vault_at(t * n / (n - 1)), n, walk.VAULT['seconds']))
    masks['pool_vault'] = upper_mask('LR', walk.DRESS_UPPER)
# Kissing (Romance on the Rim's kiss): a loop laid over the idle from the waist up.
if hasattr(walk, 'kiss_at'):
    pose_worst = max(pose_worst, export_loop('kiss', walk.kiss_at, walk.loop_frames(walk.KISS_SECONDS), walk.KISS_SECONDS))
    masks['kiss'] = upper_mask('LR', walk.KISS_UPPER)
    if hasattr(walk, 'wed_at'):
        # Getting married: both hands held with the partner's, palms up (under) or down on them (over).
        for role in ('under', 'over'):
            pose_worst = max(pose_worst, export_loop('wed_' + role, lambda t, u=(role == 'under'): walk.wed_at(t, u),
                                                     walk.loop_frames(walk.WED_SECONDS), walk.WED_SECONDS))
            masks['wed_' + role] = upper_mask('LR', walk.WED_UPPER)
# Jumping: one pass from take-off to landing, its first frame the take-off and its last the landing (the game plays it by
# how far through the flight the pawn is, never round past the end); and the crouch held before it and after, one still
# frame the game eases in and out (its length, LAND_SECONDS, is how long coming up out of a landing takes).
pose_worst = max(pose_worst, export_loop('jump', lambda t: walk.jump_at(t * walk.JUMP_FRAMES / (walk.JUMP_FRAMES - 1)),
                                         walk.JUMP_FRAMES, 0.0),
                 export_loop('land', lambda t: walk.land_pose(), 1, walk.LAND_SECONDS))
# Bending to the ground: one still frame, which the game blends in and out over its length (BEND_SECONDS) when a pawn
# picks something up or sets it down; on the move, bend_walk instead, from the waist up over the stride.
pose_worst = max(pose_worst, export_loop('bend', lambda t: walk.bend_pose(), 1, walk.BEND_SECONDS),
                 export_loop('bend_walk', lambda t: walk.bend_walk_pose(), 1, walk.BEND_SECONDS))
masks['bend_walk'] = upper_mask('LR', walk.BEND_WALK_UPPER)
# Working: one stroke of each tool, the whole figure standing at the work (a seated kind from the waist up), looped on the clock; its tool rides the right
# hand, held the same way all through the stroke, so one place in the hand's rest frame (tool lines) puts it there.
tools = []
tool_drift = 0.0
for kind, w in walk.WORK.items():
    # A kind or variant with a mocap clip (walk.work_mocap) plays that clip, at its own length.
    pose_worst = max(pose_worst, export_loop('work_' + kind, lambda t, k=kind: walk.work_at(t, k),
                                             lambda k=kind: walk.work_mocap(k)['frames'] if walk.work_mocap(k) else WORK_FRAMES,
                                             lambda k=kind: walk.work_seconds(k)))
    if w.get('seated'):
        masks['work_' + kind] = upper_mask('LR', walk.EAT_UPPER)   # sat: laid over the sit from the waist up
    if w['tool'] is None or not baked('work_' + kind):   # (--only-clips: its tool line kept as it was)
        continue
    held = []
    take = getattr(walk, 'TOOL_CLIPS', {}).get(kind)
    if take is not None and walk.work_mocap(kind) is take:
        # A stroke from a tracker take holds its tool its own way (walk.take_holds), so its tool line is its own.
        for f in range(0, take['frames'], 4):
            X, _ = walk.take_at(kind, f / take['frames'])
            held.append(X['hand.R'].inverted() @ walk.take_matrix(kind, f / take['frames']))
    else:
        for f in range(WORK_FRAMES):
            X, _ = walk.tool_stroke_at(f / WORK_FRAMES, kind)
            held.append(X['hand.R'].inverted() @ walk.tool_matrix(kind, walk.work_key(w, walk.work_stroke(f / WORK_FRAMES, w))))
    tool_drift = max(tool_drift, max((m.translation - held[0].translation).length for m in held) * rig.matrix_world.to_scale().x * scale)
    # From the tool's own model space (cells, as IsoRim loads it) to the rest pose's, in the game's axes.
    game = Matrix.Scale(scale, 4) @ GAME @ rig.matrix_world @ held[0] @ GAME.inverted()
    tools.append((kind, w['tool'], 'R', game))
    # A variant holds the tool in the hand as the stroke does (the same place in the hand's rest frame), unless it puts
    # it down (WORK_MOCAP_TOOL); its tool line is named as its clip is, less work_.
    for i, numbers in enumerate(walk.variants('work_' + kind)):
        if numbers.get('WORK_MOCAP_TOOL', True):
            tools.append(('%s~%d' % (kind, i + 2), w['tool'], 'R', game))
# The hip gear in the left hand, as walk.hip_rest holds it (the model is the gear worn, so the line names none).
if hasattr(walk, 'hip_rest'):
    tools.append(('hip', 'gear', 'L', Matrix.Scale(scale, 4) @ GAME @ rig.matrix_world @ walk.hip_rest() @ GAME.inverted()))
# The open book read (walk.read_rest), on the left hand; the game picks IsoRim's open book, map or schematic by the book.
if hasattr(walk, 'read_rest'):
    tools.append(('read', 'open_book', 'L', Matrix.Scale(scale, 4) @ GAME @ rig.matrix_world @ walk.read_rest() @ GAME.inverted()))
# The joint smoked (walk.smoke_rest), across the right hand's fingers: this mod's own Models/tool_joint.obj (make_joint.py).
if hasattr(walk, 'smoke_rest'):
    tools.append(('smoke', 'tool_joint', 'R', Matrix.Scale(scale, 4) @ GAME @ rig.matrix_world @ walk.smoke_rest() @ GAME.inverted()))
# Stirring a pot (walk.stir_at), the whole figure, made on the bench work (work_stir) or the ground work
# (work_stir_crouch), which the game plays now and then while cooking, with the wooden spoon (Models/tool_spoon.obj,
# make_spoon.py); or at a campfire, sat cross-legged (work_stir_campfire) or on a chair (work_stir_campfire_sit, over the
# sit from the waist up), played the whole time, holding a roasting stick out over the fire (Models/tool_stick.obj,
# make_stick.py; walk.stir_tool). In the right fist, the same place in the hand all through.
if hasattr(walk, 'stir_at'):
    for kind, work in walk.STIR_KINDS.items():
        if work != 'fire_sit' and (walk.BENCH_CLIP if work == 'bench' else walk.MEDITATE_CLIP if work == 'fire' else walk.CROUCH_CLIP) is None:
            continue
        pose_worst = max(pose_worst, export_loop('work_' + kind, lambda t, k=kind: walk.stir_at(t, k),
                                                 walk.loop_frames(walk.STIR_SECONDS), walk.STIR_SECONDS))
        if work == 'fire_sit':
            masks['work_' + kind] = upper_mask('LR', walk.EAT_UPPER)   # (laid over the sit from the waist up, as seated work is)
        if not baked('work_' + kind):   # (--only-clips: the stroke, and so its tool line, comes from the bake)
            continue
        held = [X['hand.R'].inverted() @ spoon for X, _, spoon in
                (walk.stir_frames(kind, f / 8, walk.stir_made[kind][2]) for f in range(8))]
        tool_drift = max(tool_drift, max((m.translation - held[0].translation).length for m in held) * rig.matrix_world.to_scale().x * scale)
        tools.append((kind, walk.stir_tool(kind) if hasattr(walk, 'stir_tool') else 'tool_spoon', 'R', Matrix.Scale(scale, 4) @ GAME @ rig.matrix_world @ walk.stir_rest(kind) @ GAME.inverted()))
        print('STIR %s: the fist turned %.0f degrees round the handle' % (kind, walk.stir_made[kind][2]))
# Kneeling at work on the ground (walk.pluck_at), from the mocap clip, with bare hands; a kind of its own for the game.
if walk.PLUCK_CLIP is not None:
    pose_worst = max(pose_worst, export_loop('work_pluck', walk.pluck_at, walk.PLUCK_CLIP['frames'], walk.PLUCK_SECONDS))
    # Drawing on the floor in chalk (walk.chalk_at, Biotech's Floordrawing): the same kneel, the chalk's tip kept on the
    # floor, in the right fist (Models/tool_chalk.obj, make_chalk.py; walk.chalk_rest).
    if hasattr(walk, 'chalk_at'):
        pose_worst = max(pose_worst, export_loop('work_chalk', walk.chalk_at, walk.PLUCK_CLIP['frames'], walk.PLUCK_SECONDS))
        tools.append(('chalk', 'tool_chalk', 'R', Matrix.Scale(scale, 4) @ GAME @ rig.matrix_world @ walk.chalk_rest() @ GAME.inverted()))
# Kneeling by a patient (walk.tend_at), the mocap kneel as it is.
if walk.TEND_CLIP is not None:
    pose_worst = max(pose_worst, export_loop('work_tend', walk.tend_at, walk.TEND_CLIP['frames'], walk.TEND_SECONDS))
    # Playing with a baby on the floor by a toy box (walk.toys_at): the same kneel, a hand waved over it.
    if getattr(walk, 'MEDITATE_CLIP', None) is not None and 'play' in walk.CARRY:
        # Sat cross-legged rocking the baby (walk.play_sit_at), on the play carry's clock.
        pose_worst = max(pose_worst, export_loop('work_play', walk.play_sit_at, walk.loop_frames(walk.carry_seconds('play')),
                                                 walk.carry_seconds('play')))
    pose_worst = max(pose_worst, export_loop('work_toys', walk.toys_at, walk.TEND_CLIP['frames'], walk.TEND_SECONDS))
# Sat cross-legged talking by a patient on the ground (walk.visit_sit_at, VisitSickPawn), on the talk's clock.
if getattr(walk, 'MEDITATE_CLIP', None) is not None and getattr(walk, 'TALK_CLIP', None) is not None and hasattr(walk, 'visit_sit_at'):
    pose_worst = max(pose_worst, export_loop('work_visit', walk.visit_sit_at, walk.TALK_CLIP['frames'], walk.TALK_SECONDS))
# Sat cross-legged meditating (walk.meditate_at), the mocap sit as it is; a work kind for the game, as it sits at a spot.
if getattr(walk, 'MEDITATE_CLIP', None) is not None:
    pose_worst = max(pose_worst, export_loop('work_meditate', walk.meditate_at, walk.MEDITATE_CLIP['frames'], walk.MEDITATE_SECONDS))
# Praying sat on a chair or throne (walk.pray_sit_at, MeditatePray on a seat): the palms together and the head bowed,
# from the waist up over the sit, as seated work is.
if hasattr(walk, 'pray_sit_at'):
    pose_worst = max(pose_worst, export_loop('work_meditate_sit', walk.pray_sit_at, walk.loop_frames(walk.PRAY_SECONDS), walk.PRAY_SECONDS))
    masks['work_meditate_sit'] = upper_mask('LR', walk.EAT_UPPER)
# Bent over vomiting (walk.vomit_at), the mocap pant with a heave; a work kind for the game, as it stands at a cell.
if getattr(walk, 'VOMIT_CLIP', None) is not None:
    pose_worst = max(pose_worst, export_loop('work_vomit', walk.vomit_at, walk.VOMIT_CLIP['frames'], walk.VOMIT_SECONDS))
# Getting up, once through from lying on the back to standing, its last frame the standing one (the game plays it by how
# far through it is, never round past the end).
if getattr(walk, 'GETUP_CLIP', None) is not None:
    def getup_frames():
        return walk.GETUP_CLIP['frames']
    pose_worst = max(pose_worst, export_loop('getup', lambda t: walk.getup_at(t * getup_frames() / (getup_frames() - 1)),
                                             getup_frames, lambda: walk.GETUP_SECONDS))
# The dive to the ground that hunkering and the roll go down by, once through (the game plays it backwards to get up);
# and flat under fire (hunkering). Each by the hand that holds the weapon, posed where they are, not made upright.
if hasattr(walk, 'dive_at'):
    for side in ('R', 'L'):
        pose_worst = max(pose_worst,
                         export_loop('dive_' + side, lambda t, s=side: walk.dive_at(t * walk.DIVE_FRAMES / (walk.DIVE_FRAMES - 1), s),
                                     walk.DIVE_FRAMES, walk.DIVE_SECONDS),
                         export_loop('duck_' + side, lambda t, s=side: walk.duck_at(t, s), walk.duck_frames(), walk.DUCK_SECONDS))
# Stop, drop and roll (ExtinguishSelf): down by the same dive, then rolled over each way, posed where it lies.
if hasattr(walk, 'roll_at'):
    pose_worst = max(pose_worst, export_loop('roll', lambda t: walk.roll_at(t), walk.roll_frames(), walk.ROLL_SECONDS))
# Lying from mocap clips, made upright as the lie is (the game lays them down the same way): asleep, downed in bed and
# downed on the ground; a corpse (one frame); and the two falls from standing, once through, each ending as the loop it
# falls into (walk.FALL_INTO) begins.
if walk.SLEEP_CLIP is not None and hasattr(walk, 'sleep_frames'):
    # By functions, so the still variant on the side (walk.SLEEP_HOLD) has its own length.
    pose_worst = max(pose_worst, export_loop('sleep', walk.sleep_at, walk.sleep_frames, walk.sleep_seconds))
for name, clip, at in ((('sleep', walk.SLEEP_CLIP, walk.sleep_at),) if not hasattr(walk, 'sleep_frames') else ()) + (('downed', walk.DOWNED_CLIP, walk.downed_at),
                       ('downed_side', walk.DOWNED_SIDE_CLIP, walk.downed_side_at)):
    if clip is not None:
        pose_worst = max(pose_worst, export_loop(name, at, clip['frames'], clip['frames'] / clip['fps']))
# At lovin on the side, facing the partner on the figure's left or right (a bed with no blanket over it).
if hasattr(walk, 'lovin_at') and walk.DOWNED_SIDE_CLIP is not None:
    for side in ('L', 'R'):
        pose_worst = max(pose_worst, export_loop('lovin_' + side, lambda t, s=side: walk.lovin_at(t, s),
                                                 walk.loop_frames(walk.LOVIN_SECONDS), walk.LOVIN_SECONDS))
# Spooning at lovin: the big spoon behind, the little one facing away, the partner on the figure's left or right.
if hasattr(walk, 'spoon_at') and walk.DOWNED_SIDE_CLIP is not None:
    for role in ('big', 'little'):
        for side in ('L', 'R'):
            pose_worst = max(pose_worst, export_loop('spoon_%s_%s' % (role, side), lambda t, s=side, r=role: walk.spoon_at(t, s, r),
                                                     walk.loop_frames(walk.LOVIN_SECONDS), walk.LOVIN_SECONDS))
# A baby awake on its back, waving and kicking (arms posed by hand and the crawl's legs on the lie).
if hasattr(walk, 'baby_at') and walk.CRAWL_CLIP is not None:
    pose_worst = max(pose_worst, export_loop('baby', walk.baby_at, walk.loop_frames(walk.BABY_SECONDS), walk.BABY_SECONDS))
if walk.DIE_CLIP is not None:
    pose_worst = max(pose_worst, export_loop('dead', walk.dead_at, 1, 1.0))
    # Which die variant ends as each corpse lies (WalkFigures.DieInto, with ragdolls off): the one with the same fall
    # clip and mirroring (a ragdoll's rest, walk.DEAD_DOLLS, eases from the fall it was dropped from).
    def fall_key(numbers):
        return (id(numbers.get('DIE_CLIP', walk.DIE_CLIP)), bool(numbers.get('FALL_MIRROR', False)))
    dies = {}
    for i, numbers in enumerate([{}] + walk.variants('die')):
        dies.setdefault(fall_key(numbers), 'die' if i == 0 else 'die~%d' % (i + 1))
    with open(os.path.join(out, 'dead_falls.txt') if ONLY is None else os.devnull, 'w') as f:
        f.write('# Each corpse pose (dead and its variants) and the death fall that ends in it or eases into it (export_frames.py).\n')
        for i, numbers in enumerate([{}] + walk.variants('dead')):
            f.write('%s %s\n' % ('dead' if i == 0 else 'dead~%d' % (i + 1), dies.get(fall_key(numbers), 'die')))
# The ragdoll's neutral pose (one frame): what a limp body's joints are pulled toward (Ragdoll.cs), by each bone's turn on
# its parent's only.
pose_worst = max(pose_worst, export_loop('ragdoll', lambda t: walk.ragdoll_pose(), 1, 1.0))
# A corpse slumped in a gibbet cage (one frame, standing; WalkFigures.DrawCaged).
pose_worst = max(pose_worst, export_loop('caged', lambda t: walk.caged_pose(), 1, 1.0))
# Sat tied with the back to a tree (Tie to Tree's prisoner; WalkFigures.DrawTied, which draws the rope).
if hasattr(walk, 'tied_at'):
    pose_worst = max(pose_worst, export_loop('tied_tree', walk.tied_at, walk.loop_frames(walk.TIED_SECONDS), walk.TIED_SECONDS))
for name in ('knockdown', 'die'):
    if walk.fall_clip(name) is not None and (walk.FALL_INTO[name] != 'downed_side' or walk.DOWNED_SIDE_CLIP is not None):
        # By functions, so a variant with another mocap clip has its own length.
        def fall_frames(k=name):
            return walk.fall_clip(k)['frames']
        pose_worst = max(pose_worst, export_loop(name, lambda t, n=fall_frames, k=name: walk.fall_at(t * n() / (n() - 1), k), fall_frames,
                                                 lambda n=fall_frames, k=name: n() / walk.fall_clip(k)['fps']))
pose_worst = max(pose_worst, export_loop('sit', walk.sit_at, walk.loop_frames(walk.SIT_SECONDS), walk.SIT_SECONDS),
                 export_loop('lie', walk.lie_at, walk.loop_frames(walk.LIE_SECONDS), walk.LIE_SECONDS),
                 export_loop('crawl', walk.crawl_at, walk.CRAWL_FRAMES, 0.0))
# Walking with a bad leg and hopping with one missing (one clip per side) and through water, by the ground covered like the walk; swimming laid down
# by the game as the crawl is, and treading water on the clock.
pose_worst = max(pose_worst, export_loop('limp_L', lambda t: walk.limp_at(t, 'L'), walk.FRAMES, 0.0),
                 export_loop('limp_R', lambda t: walk.limp_at(t, 'R'), walk.FRAMES, 0.0),
                 export_loop('hop_L', lambda t: walk.hop_at(t, 'L'), walk.FRAMES, 0.0),
                 export_loop('hop_R', lambda t: walk.hop_at(t, 'R'), walk.FRAMES, 0.0),
                 export_loop('wade', walk.wade_at, walk.FRAMES, 0.0),
                 export_loop('swim', walk.swim_at, walk.SWIM_FRAMES, 0.0),
                 export_loop('tread', walk.tread_at, walk.loop_frames(walk.TREAD_SECONDS), walk.TREAD_SECONDS))
# The Rimbody gym clips (anim_scripts/mocap/gym_export.py), approved in Blender renders: the procedural ones and the pose
# dumps of the fits, each with its props' placings (gym_prop, gym_fixed and gym_once lines). M3AT_NO_GYM=1 leaves them out.
GYM_LINES = []
if os.environ.get('M3AT_NO_GYM') != '1':
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mocap'))
    import gym_export
    import gym_procedural as GP
    S_CELL = Matrix.Diagonal((GP.CELL, GP.CELL, GP.CELL, 1))   # a placing in cells as Blender units (render_gym.in_blender)

    def gym_bake(name, at, n, seconds, once, held=False, fresh_limits=False):
        """Bakes one gym clip through export_loop, with the hands held as its setup left them; returns its recorder."""
        global pose_worst
        rec = gym_export.Recorder(at, once, n)
        orig = walk.hands_held
        walk.hands_held = lambda nm, o=orig, h=held, c=name: h if nm == c else o(nm)
        # (fresh_limits: each frame's arm limits from scratch instead of carried from the frame before. Off: tried 2026-12-13
        # for the plank's get-down, it changed nothing there (that fault was the renders' reading of anim.txt, not the clip)
        # and turned the pull-up's ways in and out half round)
        limits = walk.limit_arms
        if fresh_limits:
            walk.limit_arms = lambda X, seen=None, held=None, f=limits: f(X, None, held)
        try:
            pose_worst = max(pose_worst, export_loop(name, rec, n, seconds))
        finally:
            walk.hands_held = orig
            walk.limit_arms = limits
            walk.HANDS_HELD = False
        if once:
            GYM_LINES.append('gym_once %s\n' % name)
        return rec

    def gym_props(name, rec, n, blender_units=False):
        tracks = {}
        for f in range(n):
            for slot, spec in rec.calls[f].items():
                L = spec[1] if blender_units else S_CELL @ spec[1]
                model = spec[0] if blender_units else gym_export.SLOT_MODELS.get(slot, gym_export.model_name(spec[0]))
                tracks.setdefault(slot, (model, []))[1].append(gym_export.to_game(L, scale))
        for slot, (model, Ms) in tracks.items():
            if len(Ms) != n:
                print('GYM %s: prop %s in %d of %d frames, left out' % (name, slot, len(Ms), n))
                continue
            GYM_LINES.append('gym_prop %s %s %s %d\n' % (name, slot, model, n))
            GYM_LINES.extend('p %s\n' % gym_export.rows(M) for M in Ms)

    for name, key, at, seconds, setup, fixed, once in gym_export.procedural(walk, GP.CELL):
        if not baked(name):
            continue
        if setup:
            setup()
        n = max(2, round(seconds * gym_export.GYM_FPS))
        rec = gym_bake(name, at, n, seconds, once, walk.HANDS_HELD)
        gym_props(name, rec, n)
        for path, at_cells, yaw, s in fixed:
            at_cells = at_cells() if callable(at_cells) else at_cells
            M = Matrix.Translation(Vector(at_cells)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z') @ Matrix.Scale(s, 4)
            GYM_LINES.append('gym_fixed %s %s %s\n' % (name, gym_export.model_name(path), gym_export.rows(gym_export.to_game(S_CELL @ M, scale))))
        print('GYM %s: %d frames, %.2f s%s' % (name, n, seconds, ', once' if once else ''))
    for name, stem, slot, model in gym_export.DUMPS:
        if not baked(name):
            continue
        d = gym_export.load_dump(stem)
        if d is None:
            print('GYM %s: no pose dump %s.json, left out' % (name, stem))
            continue
        poses = [{b: Matrix([v[0:4], v[4:8], v[8:12], v[12:16]]) for b, v in fr['bones'].items()} for fr in d['frames']]
        props = [Matrix([fr['prop'][0:4], fr['prop'][4:8], fr['prop'][8:12], fr['prop'][12:16]]) if fr['prop'] else None
                 for fr in d['frames']]
        n = len(poses)
        once = not d.get('loop', True)

        if name == 'gym_deadlift':   # (the hands brought onto the bar, gym_procedural.deadlift_touch; 2026-12-12)
            GP._deadlift['low'] = min(p.translation.z for p in props if p is not None)

        def dump_at(t, poses=poses, props=props, n=n, name=name):
            i = min(n - 1, int(round(t * n))) if t < 1.0 else n - 1
            i %= n
            X, M = GP.deadlift_touch(poses[i], props[i]) if name == 'gym_deadlift' else (poses[i], props[i])
            return X, ({slot: (model, M)} if M is not None else {})
        rec = gym_bake(name, dump_at, n, n / float(d.get('fps', 30)), once)
        gym_props(name, rec, n, blender_units=True)
        print('GYM %s: %d frames from the pose dump, %.2f s%s' % (name, n, n / float(d.get('fps', 30)), ', once' if once else ''))
cells = rig.matrix_world.to_scale().y * scale   # armature units -> cells
crawl_ground = walk.crawl_ground_per_cycle() * cells
limp_ground, hop_ground, wade_ground, swim_ground = (walk.limp_ground_per_cycle() * cells, walk.hop_ground_per_cycle() * cells,
                                                     walk.wade_ground_per_cycle() * cells, walk.swim_ground_per_cycle() * cells)

with open(os.path.join(out, 'built_hats.txt') if ONLY is None else os.devnull, 'w') as f:
    f.write('# Headwear built from its sprites, checked by hand against its stand-in (export_frames.py BUILT_HATS): built\n'
            '# even if a garment names it (stands_for), and shown as Autogenerated (tuned). One defName a line.\n')
    for name in BUILT_HATS:
        f.write(name + '\n')
with open(os.path.join(out, MTL) if ONLY is None else os.devnull, 'w') as f:
    f.write('newmtl %s\nKd 1.000 1.000 1.000\n' % MATERIAL)
with open(os.path.join(out, 'clip.txt') if ONLY is None else os.devnull, 'w') as f:
    f.write('# Read by the game (WalkFigures.cs). Written by anim_scripts/export_frames.py.\n')
    f.write('frames %d\n' % walk.FRAMES)
    f.write('ground_per_cycle %.4f\n' % ground)   # cells an adult covers in one walk cycle (two steps)
    f.write('run_levels %d\n' % RUN_LEVELS)
    f.write('run_ground_per_cycle %s\n' % ' '.join('%.4f' % g for g in grounds[1:]))   # the same for run1 .. runN
    f.write('crawl_ground_per_cycle %.4f\n' % crawl_ground)   # and for anim.txt's crawl
    f.write('limp_ground_per_cycle %.4f\n' % limp_ground)   # limp_L and limp_R
    f.write('hop_ground_per_cycle %.4f\n' % hop_ground)   # hop_L and hop_R
    f.write('wade_ground_per_cycle %.4f\n' % wade_ground)
    f.write('swim_ground_per_cycle %.4f\n' % swim_ground)
# Passes over whole clips (the forearm's roll set to half the hand's, kept continuous; a check for jumps): clip_pass.py.
import clip_pass
clip_pass.run(clips, deform, KEYED, {n: rig.matrix_world @ rig.data.bones[n].head_local for n in deform})
if ONLY is None:
    write_anim(os.path.join(out, 'anim.txt'), clips)
else:
    splice_anim(os.path.join(out, 'anim.txt'), [(n, f, s) for n, f, s in clips if wanted(n)])
# The body under a garment's edges that a pose brings out from under it, kept drawn (hide_edges.py: rewrites the
# garments' hide lines and adds opens lines, from the clips just written).
import hide_edges
hide_edges.run(out)
print('SKIN %s: %d vertices, %d bones, keys %s; skinning matches Blender within %.5f cells'
      % (body.name, len(rest), len(deform), ', '.join(body_keys) or 'none', skin_worst))
if not CHECK_FITS:
    print('FIT not checked (export with --fit to see how far each garment sinks into the body)')
for fit in garment_fits if CHECK_FITS else []:
    print('FIT %s: in every frame, sinks at most %.4f cells into the body (stands %.4f to %.4f off it at rest)%s'
          % (fit['name'], fit['sink'], min(fit['gap']) * scale, max(fit['gap']) * scale,
             ', deepest at rest place %s in %s' % fit['where'] if fit.get('where') else ''))
print('STAND idle over %.1f s; drafted %s over %.1f s each, laid over the gait from %s (a free arm keeps the gait\'s)'
      % (walk.IDLE_SECONDS, ', '.join(drafted_clips), walk.DRAFT_SECONDS, ', '.join('%s %.1f' % kv for kv in walk.UPPER.items())))
print('AIM %s, %d pitches %.0f .. %.0f degrees; overreach %.4f' % (', '.join(walk.aimed_names()), walk.AIM_PITCHES,
                                                                 -walk.AIM_PITCH, walk.AIM_PITCH, aim_worst))
print('STRIKE %s, %d frames each, the hit at %.2f; overreach (with the aim) %.4f' % (', '.join(strikes), getattr(walk, 'STRIKE_BAKE_FRAMES', walk.STRIKE_FRAMES),
                                                                                  walk.STRIKE_AT[1], aim_worst))
for clip in draws:
    g = walk.draw_keys(clip)
    print('DRAW %s (%s): trunk twist %.0f lean %.0f side %.0f, shoulder %.0f; the handle %.3f leg lengths out of reach for the game to swing to the hand; overreach %.4f'
          % (clip, g['guard'], g['body']['twist'], g['body']['lean'], g['body']['side'], g['shoulder'], g['gap'], draw_worst[clip]))
for _name in sorted(shield_rims):
    print('SHIELD_DRAW %s over %.1f s, the edge taken at %.2f; overreach %.4f'
          % (_name, walk.SHIELD_DRAW_SECONDS, walk.SHIELD_GRAB, draw_worst['shield_draw_' + _name]))
print('CARRY %s, carried %s' % (', '.join('%s %.1f s' % (k, walk.carry_seconds(k)) for k in walk.CARRY), ', '.join(k for k in walk.CARRY if k != 'item' and not walk.CARRY[k].get('pet'))))
print('HURT %s over %.1f s each, laid over the gait from the waist up' % (', '.join(walk.hurt_kinds()), walk.HURT_SECONDS))
print('COWER cower and hunker over %.1f s, cower laid over the gait from the waist up' % walk.CRY_SECONDS)
if hasattr(walk, 'cover_at'):
    print('COVER over %.1f s, hips down %.2f leg lengths, the drafted stance laid over it from the waist up' % (walk.COVER_SECONDS, walk.COVER_DROP))
print('LEAD over %.1f s, laid over the gait on the right arm only' % walk.LEAD_SECONDS)
if getattr(walk, 'RUB_CLIP', None) is not None:
    print('RUB %d frames over %.2f s from %s (frames %d .. %d), laid over the gait from the waist up'
          % (walk.RUB_CLIP['frames'], walk.RUB_SECONDS, walk.RUB_CLIP['source'], walk.RUB_CLIP['first'], walk.RUB_CLIP['last']))
if getattr(walk, 'TALK_CLIP', None) is not None:
    print('TALK %d frames over %.2f s from %s (frames %d .. %d), laid over the gait or the sit from the waist up'
          % (walk.TALK_CLIP['frames'], walk.TALK_SECONDS, walk.TALK_CLIP['source'], walk.TALK_CLIP['first'], walk.TALK_CLIP['last']))
if getattr(walk, 'RELOAD_CLIP', None) is not None:
    print('RELOAD %d frames over %.2f s from %s (frames %d .. %d), laid over the drafted stance from the waist up'
          % (walk.RELOAD_CLIP['frames'], walk.RELOAD_SECONDS, walk.RELOAD_CLIP['source'], walk.RELOAD_CLIP['first'], walk.RELOAD_CLIP['last']))
for name in ('eat_sit', 'eat_stand'):
    clip = getattr(walk, name.upper() + '_CLIP', None)
    if clip is not None:
        print('%s %d frames over %.2f s from %s (frames %d .. %d), laid over the %s from the waist up'
              % (name.upper(), clip['frames'], clip['frames'] / clip['fps'], clip['source'], clip['first'], clip['last'],
                 'sit' if name == 'eat_sit' else 'idle'))
if hasattr(walk, 'smoke_at'):
    print('SMOKE over %.1f s, a drag a loop, the joint on the right hand; PILL over %.2f s once through (the game plays it '
          'over the chew), both laid over the sit or the idle from the waist up' % (walk.SMOKE_SECONDS, walk.PILL_SECONDS))
if hasattr(walk, 'read_at'):
    print('READ over %.1f s, the book on the left hand, laid over the sit or the idle from the waist up' % walk.READ_SECONDS)
print('CAST cast and cast_touch over %.1f s, laid over the gait with the left arm; FLINCH %s, %d frames each, added on top'
      % (walk.CAST_SECONDS, ', '.join('flinch_' + w for w in walk.FLINCH_WAYS), walk.FLINCH_FRAMES))
print('REEL over %.1f s, a stumble to one knee, from the waist up on the move; DAZE over %.1f s' % (walk.REEL_SECONDS, walk.DAZE_SECONDS))
if hasattr(walk, 'toss_at'):
    print('TOSS over %.1f s, an underhand pitch let go at %.2f of the way, from the waist up seated' % (walk.TOSS_SECONDS, walk.TOSS_RELEASE))
if hasattr(walk, 'snowball_at'):
    print('SNOWBALL over %.2f s, an overhand throw let go at %.2f of the way; KISS over %.1f s, from the waist up'
          % (walk.SNOW_SECONDS, walk.SNOW_RELEASE, walk.KISS_SECONDS))
if hasattr(walk, 'stomp_at'):
    print('BEAT work_stomp over %.2f s (stamped at %.2f), work_pat over %.2f s (%d slaps from %.2f)'
          % (walk.BEAT_SECONDS, walk.STOMP_HIT, walk.BEAT_SECONDS * walk.PAT_HITS, walk.PAT_HITS, walk.PAT_HIT))
print('WORK %s, %d frames a stroke; tools held within %.4f cells of one place in the hand; %.4f model units a leg length (walk.MODEL_LEG %.4f)'
      % (', '.join('%s %.2f s' % (k, walk.work_seconds(k)) for k in walk.WORK), WORK_FRAMES, tool_drift,
         walk.LEG * rig.matrix_world.to_scale().x * scale, walk.MODEL_LEG))
if walk.PLUCK_CLIP is not None:
    print('PLUCK %d frames over %.2f s from %s (frames %d .. %d), leant %.0f degrees right, %d paws a loop'
          % (walk.PLUCK_CLIP['frames'], walk.PLUCK_SECONDS, walk.PLUCK_CLIP['source'], walk.PLUCK_CLIP['first'],
             walk.PLUCK_CLIP['last'], walk.PLUCK_LEAN, walk.PLUCK_PAWS))
if walk.TEND_CLIP is not None:
    print('TEND %d frames over %.2f s from %s (frames %d .. %d)'
          % (walk.TEND_CLIP['frames'], walk.TEND_SECONDS, walk.TEND_CLIP['source'], walk.TEND_CLIP['first'], walk.TEND_CLIP['last']))
if getattr(walk, 'MEDITATE_CLIP', None) is not None:
    print('MEDITATE %d frames over %.2f s from %s (frames %d .. %d)'
          % (walk.MEDITATE_CLIP['frames'], walk.MEDITATE_SECONDS, walk.MEDITATE_CLIP['source'], walk.MEDITATE_CLIP['first'],
             walk.MEDITATE_CLIP['last']))
if getattr(walk, 'VOMIT_CLIP', None) is not None:
    print('VOMIT %d frames over %.2f s from %s (frames %d .. %d), a heave of %.0f/%.0f degrees a loop'
          % (walk.VOMIT_CLIP['frames'], walk.VOMIT_SECONDS, walk.VOMIT_CLIP['source'], walk.VOMIT_CLIP['first'],
             walk.VOMIT_CLIP['last'], walk.VOMIT_HEAVE[0], walk.VOMIT_HEAVE[1]))
print('JUMP %d frames over the flight; land over %.1f s' % (walk.JUMP_FRAMES, walk.LAND_SECONDS))
for name in ('sleep', 'downed', 'downed_side', 'knockdown', 'die', 'electrocuted', 'shot_fall', 'falling_down', 'chop', 'gather', 'inspect', 'crouch', 'sow', 'bendsow', 'plant',
             'bench', 'bench_sit', 'chair'):
    clip = walk.clip_file(name)
    if clip is not None:
        print('MOCAP %s: %d frames over %.2f s from %s (%s, frames %d .. %d)'
              % (name, clip['frames'], clip['frames'] / clip['fps'], clip['source'], clip['action'], clip['first'], clip['last']))
print('VARIANTS %s' % ', '.join(n for n, _, _ in clips if '~' in n))
print('POSES idle, drafted, bend, sit, lie and crawl (%d frames, %.3f cells per cycle); overreach %.4f' % (walk.CRAWL_FRAMES, crawl_ground, pose_worst))
print('MOVES limp %.3f, hop %.3f, wade %.3f, swim %.3f cells per cycle; tread over %.1f s' % (limp_ground, hop_ground, wade_ground, swim_ground, walk.TREAD_SECONDS))
print('EXPORT %d walk frames, %d run levels + idle, %d triangles each (face %d), scale %.4f, ground per cycle %s cells, overreach %.4f'
      % (walk.FRAMES, RUN_LEVELS, count, len(face_tris), scale, ' '.join('%.3f' % g for g in grounds), worst))
