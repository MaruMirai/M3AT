# Anime faces: a study of avatar faces, and a procedural face

Maru's ask (2026-12-12): study the anime avatar models in `/media/t/1A/3D Objects/Model`, learn and write down how their faces are made, and start a system that makes faces like them procedurally, on the full-poly chibi head or a head made per pawn. Matching every FA eye texture exactly would matter less; FA's art could instead be read for parameters of the new face. Nothing here is in the game yet. The current faces (FA's layers on the face patch) are in `faces.md`.

**Licences.** These are bought or free VRChat avatars (Bea, Chocolat, HAOLAN, Liqu, Rinaly Coco, RadDoll V2, Nyasuka, Ookami Luu). All forbid redistribution, and Coco's terms also forbid reusing parts of them (mesh pieces, textures, recoloured textures). So they are only studied: their meshes, textures and renders stay in `previews/` (not in git) and nothing of theirs is shipped. The procedural face below draws everything itself, from numbers; its proportions are averages over all of them.

Everything is in `anim_scripts/anime_face/`; the outputs (inventories, exported heads as npz, renders) are in `previews/anime_faces_2026-12-12/` (`inv/`, `renders/`, `tex/`).

## Tools

- `inventory.py` (Blender): every mesh, material, image, shape key and head/eye bone of one model, as JSON (`inv/<model>.json`).
- `export_head.py` (Blender): one model's face mesh as npz: positions at rest, triangles, materials, UVs, Head/eye weights, every shape key's moved vertices (sparse), the eye bones. The FBXs' image paths don't load ("file24"), so `study.py`'s `TEX` maps materials to the textures by hand.
- `study.py`: loads an npz (`Head`), poses shape keys (`posed`), and draws it with its textures by a small numpy rasteriser (`render`: z-buffer, then a blended pass for soft alpha), the same way for every model; `gbuffer` rasterises positions and normals for deferred shading; `sheet` lays pictures out. Views: `yaw`, `pitch` (35 = IsoRim's default camera).
- `sheets.py` (`renders/views_*.png`), `islands.py` (each mesh split into its connected pieces, with what moves them: `inv/islands.json`, `.txt`), `holes.py` (the skin's open edges), `eye_closeups.py` (`renders/eye_*.png`: one eye, each piece its own colour, front, 35 degrees, side), `measure.py` (landmarks and sections in IPD: `inv/measurements.json`, `renders/sections.png`).
- `ours.py`: our own heads as study objects (`Models/unused/v2bodyHead.blend`'s `HeadFull_reshaped` and the rig's `Head`, from `inv/ours_*.npz`; both face -Y in Blender like the avatars).
- The prototype: `face_art.py` (the painter), `on_head.py` (painted on our heads), `flat_sheet.py`, `fa_params.py` (FA lid covers measured into parameters: `inv/fa_lids.json`), `fa_compare.py`, `population.py`.

## How these faces are built

Nine heads studied (Haolan full and low poly; Bea's eye bones are odd, so it is left out of the numbers). Pictures: `renders/views_<model>.png`, `renders/eye_<model>.png`.

**One "Body" mesh is the whole face**, 3.4k (Liqu) to 20k (Haolan) triangles, 2.4k on Haolan's low-poly face. In it, many separate pieces (islands): 33 (Liqu) to 60 (Chocolat).

- **The skin has no eye holes.** Its only open edges are the cut crown (hair covers it) and the neck. Painted on it (`tex/`): soft skin shading, hatched blush ovals, a dot of a nose, a short mouth line, often the white of the eye. Never the eyes themselves.
- **The white is the skin dipped into a bowl.** At the iris's middle the skin lies 0.13 IPD (median) *behind* the iris; just above, below and on the nose side it stands 0.1-0.37 IPD *in front* of it. **On the outer side the skin falls away behind it** (+0.1 to +0.3), so the bowl is lopsided, open toward the outer corner (`renders/sections.png`, `measure.py`'s `skin_ring`).
- **The iris is a card floating in the bowl**, behind the lid's rim: a disc or radial fan (Coco 280 triangles, Liqu 30, RadDoll 154, Haolan low 100), its middle on the eye bone's line (the bone sits behind it as the pivot). **Turned 10-20 degrees outward (median 13) and 0-10 down (median 8).** Outward turn plus the open outer side is what keeps the iris visible in three-quarter and side views; our flat or evenly recessed trial on 2026-12-09 lost the iris side-on (`faces.md`, Socket eyes).
- **Highlights are often their own cards** a hair in front of the iris (Liqu's `M_fx` layers), so keys can hide, move or grow them (`ハイライト_上`, `eye_Hilight1_Up`, `Eye_Other_HighlightOff`).
- **Lid and lash strips stand off the skin** (100-170 triangles each eye), carrying the thick upper lash line, its flick and points; a separate thin lower lash; a double-lid line; brows as their own strips. The blink and eye expressions move these strips (and the rim of the bowl), not the iris.
- **Special eyes wait hidden.** Heart, star, swirl, "dead", cat-slit, cartoon eyes are copies of the iris card stacked *behind* it inside the head (Coco 0.25-0.35 IPD back; RadDoll has eight), each brought forward by its own key. Face effects (pale "aozame" shading, extra blush, shadow lines, tears, sweat) likewise wait inside the head (Coco's `aozame` piece sits inside the skull).
- **The mouth's inside is pieces hidden behind the lips**: tongue, upper and lower teeth, a dark back. The lips' keys open over them.
- **Brows and lashes are drawn over the hair** with stencil materials (`Face_stencil`, `Hair_stencil`, Luu's `Hair_Trans`: a see-through copy of the fringe so the lashes show through it). This "brows through the fringe" look is a hallmark of anime rendering.
- **Shading is mostly painted.** Two of five measured (Coco, Luu) point their face normals out from a ball about 1.2 IPD behind the eyes (custom normals 17-19 degrees from the ball's, against 27-28 from the faces' own), the trick our `CelFace` does; the others keep plain smooth normals and paint gradients, or use shadow masks (Nyasuka's `Body_ShadowMask`, RadDoll's `shadowmask`).

**Expressions are shape keys**: 54 (Liqu) to 619 (Chocolat). The usual sets: the 15 VRChat visemes; blink both, left, right and lower lid; eye shapes (smile arcs "^ ^", half-closed "jito", angry, wide, sad); brows (joy, angry, sad, troubled, up, down, thick, thin); a dozen to forty mouths (a, i, u, e, o, cat "ω", triangle, grin, pout, tongue, fang); the hidden special eyes and effects; gaze keys (`Eye_Move_*`, `lookUp`); RadDoll also the 52 ARKit "perfect sync" keys. Most are split into left and right.

**Age is a few small keys.** Haolan's 童顔 目大 (baby face, big eyes), 童顔 丸顎 (round chin), 青年顔 目小 (young adult, small eyes), 青年顔 顎鋭 (sharp chin) move at most 0.05-0.08 IPD: the whole eye unit scaled about ±10%, the chin rounded or pointed (`renders/haolan_age_keys.png`).

### The iris recipe

Every iris texture (`tex/`) follows one recipe, so it can be drawn from a colour and a few numbers:

- a tall oval (taller than wide), a darker rim line;
- a **dark band across the top** (the lid's shadow), the colour **lightening downward**;
- a **tall pupil**, a little above the middle;
- **one big soft highlight** high on the light's side (often tinted toward violet or blue), **both eyes on the same side of the screen**;
- **a small sparkle** low on the other side;
- **a bright crescent or glow low in the iris**, a lighter, more saturated tint of its colour;
- optional faint rings and streaks.

The white is shaded grey-blue under the upper lid. Lashes are painted as a thick dark band, thickest at the outer end, with a flick past the outer corner and a few points standing off it.

### Proportions (in IPD: the distance between the iris centres; from the eyes' middle, up positive)

| | range over the 7 measured | median |
|---|---|---|
| iris width | 0.29-0.43 | 0.36 |
| iris height | 0.33-0.48 | 0.45 |
| iris turned outward / down | 10-20 / 0-10 degrees | 13 / 8 |
| brows (middle) | +0.19 to +0.53 | +0.37 |
| nose tip | -0.27 to -0.39 | -0.33 |
| mouth | -0.59 to -0.72 | -0.66 |
| chin | -0.96 to -1.31 | -1.01 |
| face half width at eye height | 0.91-1.18 | 0.95 |

From the 82 FA lid covers measured (below): the opening 0.45-0.56 wide (median 0.52), 0.19-0.42 tall (median 0.33), tilted -6 to +22 degrees (median +3, outer corner up).

### Our head against theirs

`renders/ours.png`. Our full-poly head (`HeadFull_reshaped`, 6.5k vertices) is a smooth baby face low on a big cranium: a little chin and a mouth dimple, no nose, no sockets. The rig's `Head` is 203 vertices. FA's face patch puts the eye line 0.31 head heights over the chin (`export_frames.py` `FACE_EYES`), and FA's south irises are 61 of 512 texels apart on a texture three head heights wide, so on our heads **IPD = 0.357 head heights, the chin 0.87 IPD under the eyes, FA's iris 0.41 IPD wide**: FA's framing is already close to the avatars' (chin 1.0). The face is narrower than the cranium (the avatars' 1.9 IPD across).

### The camera from above

At IsoRim's 35 degrees every avatar face squashes its eyes and its brows come down on them (`renders/views_*.png`, second column): they are made to be seen level. Our chibi head is worse: its mouth is on the underside of the head and **does not show at all at 35 degrees** (`renders/proc_on_head_v1.png`). A face for this game has to be laid out for the view from above (next section).

## A procedural face (prototype, offline)

The avatars put their detail in geometry (bowls, cards, strips, hundreds of keys) because VR is seen close, in stereo, from every side. At IsoRim's scale the same look can be **drawn per pixel from a few numbers per pawn**, as a face shader would, on the face patch we already have. Sharp at any zoom, no textures, and blinks, glances and expressions are the numbers moving. `face_art.py` is that shader written in numpy (each step a line of GLSL): `paint(u, v, params)` gives RGBA for places in the face frame.

- **Frame**: IPD units from the eyes' middle, u to the viewer's right, v up. On our heads (`on_head.frame`) the eye line and IPD are FA's (above), so the new face sits where FA's does.
- **Eye opening**: two lid curves from the inner to the outer corner, each `sin(pi t^k)` with its peak where the artist puts it (`upper_peak`, `lower_peak`) and a fullness exponent (`upper_pow`, `lower_pow`: under 1 boxier, a flat lash bar; over 1 pointed); `open_w`, `open_h`, `lower_share` (how much hangs under the corner line), `tilt` (tsurime up, tareme down), `inner_drop`.
- **White**: inside the opening, grey-blue under the upper lid (`sclera_shadow`).
- **Iris**: the recipe above from one colour (`iris_rgb`; dark, light, glow and rim tints worked out from it), `iris_w`, `iris_h`, `iris_up` (tucked under the upper lid), `pupil_w`, `pupil_h`, `highlight_side` (one side for both eyes), `highlight`, `sparkle`, `glow`; clipped by the opening; the lid's shadow over it.
- **Lids**: the upper lash line thickening outward (`lash_w`, `lash_outer`), its flick (`wing`, `wing_up`), points (`spikes`), the lower lash on the outer part (`lower_lash`), the double-lid crease (`crease`).
- **Brows** (`brow_v`, `brow_len`, `brow_w`, `brow_arch`, `brow_tilt`), **nose** mark, **mouth** (`mouth_v`, `mouth_w`, `smile`, `mouth_open`: a line, an open "D" with a tongue, a small "o"), **blush** with hatching.
- **Expression state** (0 to 1, animated): `blink` (the upper lid comes down to a closed curve; the eye drawn as a lash line), `happy_eyes` (the lower lid rises into "^"), `angry` (inner lid and brows down), `sad` (outer lid down, inner brows up), `surprise` (wider, smaller iris and pupil, round mouth), `gaze_u`, `gaze_v` (the iris shifted within the opening).
- `renders/proc_flat.png`: the expressions and three styles flat; `renders/proc_on_head_v1.png`: on both our heads.

**Tilting the projection toward the camera** fixes the view from above (`on_head.draw`'s `tilt_frame`: the face frame projected along a direction tipped that many degrees up from the front). `renders/proc_tilt.png`: at tilt 25-35 the 35-degree view reads as a proper anime face, three-quarter views too, and the mouth comes up into sight; the cost is taller features seen dead level, which the game rarely shows. In the game the tilt can follow IsoRim's camera pitch (a uniform), e.g. three quarters of it, so it is right at every zoom and in freecam.

**FA styles as parameters** (`fa_params.py`): each FA lid cover (`normal_cover_south.png`; 86 in FA Experimentals and its addition, 82 measured) has its openings found (clear pixels the border can't reach) and measured on the screen-left one, in units of the openings' spacing: width, tallest height, tilt (corner to corner), where each lid peaks, how much hangs under the corner line, how box-like each lid is (`up_full`, `lo_full`, turned into `upper_pow`/`lower_pow` by `full_to_pow`), lash ink thickness in the middle and at the outer end, the flick's reach, how much of the lower rim is inked. `to_params` clamps them into the painter's ranges. `renders/fa_vs_proc.png`: FA beside the face made from its numbers. The broad character carries (narrow Kitune, round Lemon, low Sleepy, flat Heikou); what doesn't yet: very thick lash bars, eyeshadow colour, decorations (Crown's dots), FA's very short openings (some come out drowsy). A style table (named lash looks) and a floor on the opening's height would cover most of it.

`renders/population.png`: twelve pawns, each an FA style plus random eye, skin and hair colours, men with fewer lashes, no points, heavier brows, less blush; at 35 degrees and three-quarter, tilt 28. `renders/population_gamesize.png`: the same at 60 pixels a head, three times enlarged: iris colour, highlight and lash line all still read.

## The painted face, set aside

The painted face above was the first try. Maru (2026-12-12) prefers to move away from painted faces to **generated 3D faces like the avatars'**, kitsu showing it can be done in low poly. The painter's numbers, lid curves and iris recipe are reused by the 3D face (next section); `on_head.py` and the camera-tilted projection are kept as a record.

## kitsu: a low-poly anime head

`/media/t/1A/3D Objects/Model/kitsu/Character Export.blend`, made and given to Maru by a Discord member who wants it in the mod: **free to use, parts and all** (unlike the other avatars). No rig, no keys, one 1024 texture (packed; saved to `tex/kitsu_Character_001.png`). `renders/views_kitsu.png`, `renders/eye_kitsu.png`.

- **The skin is 296 triangles for the whole head, and has real eye holes**: an 8-vertex loop each, 0.52 IPD wide, 0.33 tall. Its head has our proportions (chin 0.96 IPD under the eyes, head 2.7 IPD tall; ours 0.87 and 2.8).
- Per eye (IPD): a **white cup** behind the hole, 78 triangles, 0.26 deep, flat white (all its texture places on one texel); an **iris disc** (radial fan, 60 triangles, 0.31 x 0.40) at the hole's plane, turned 11 degrees out and 8 down, its art a small square of the texture; a **pupil disc** (20); **two highlight discs** (18 each: a big one high on the outer side, a small one low on the inner); the **upper lash as a solid black ribbon** with its flick and points modelled (251 triangles, more than half the eye; standing up to 0.2 IPD in front of the hole at the outer end); a crease strip (20) and a brow strip (24), solid black. About 470 triangles an eye.
- The mouth and nose are only painted on the skin's texture. The hair is cards (25-90 triangles each).

## 3D faces (generated geometry, prototype, offline)

`face3d.py` builds kitsu's kind of face from face_art.py's numbers (so FA's covers, measured by `fa_params.py`, still give each pawn its style), on one of our heads with a hole cut each side. Every piece is generated per pawn; nothing is modelled by hand.

- **The hole** (`cut_eye_holes.py`, Blender): a generous ellipse in front projection (0.64 x 0.50 IPD, wider and taller than any opening), at FA's eye places, cut by a boolean with an elliptic prism and the prism's faces deleted. The rig's `Head` goes from 402 to 456 triangles (`inv/holed_rig.npz`); the full-poly head too (`holed_full.npz`). `renders/holed_heads.png`. In the game the hole would be cut once, in the rig, the same for every pawn.
- **Each eye's frame** (`EyeFrame`): its plane is **fitted to the skin round the opening** (`FIT_KEEP` 0.3 of the designed outward turn kept, then tipped `EYE_UP_EXTRA` up toward the camera). Laid on the curved skin, the opening wrapped round the head and looked tall and narrow from the front; fixed at a designed angle, the brow's skin stood in front of the upper rim and skin showed between the white and the lash.
- **The opening's rim lies flat in that plane**, as the avatars' does: sunk behind the skin on the inner and upper side (the socket), standing proud of it on the outer side. Lashes and crease go on the plane or the skin, whichever is further out (`EyeFrame.proud`), so they never sink and hover off the face at the outer end as kitsu's do. Closing, the rim comes out onto the skin (a shut eye sunk in its plane showed as a dent).
- Pieces per eye: **lid ring** (skin: the opening, a middle ring halfway to the hole, then zipped to the hole's loop by angle, `zip_loops`; a bevel, as eased toward the skin it folded over the opening on the outer side); **white cup** (two shrinking rings and a middle, `CUP_DEPTH` 0.20 on the inner side and `CUP_OPEN` 0.55 of that on the outer side, open toward the corner; its texture place by height under the upper lid, for the lid's shadow); **iris disc** (16 x 2 rings, upright, `IRIS_BACK` behind the rim's plane, the lid ring in front hiding what is outside the opening); **highlight discs** on the light's side of the screen for both eyes; **upper lash ribbon** along the upper lid (thickening outward, the flick, points), its top edge leaning out `LASH_LEAN` (a visor); lower lash; crease. **Brows, mouth and nose** are ribbons and fans laid on the skin from slightly above (`face_on_skin`, `MOUTH_TIP` 40 degrees, brows 10).
- **One small atlas per pawn** (`atlas`, 512): the iris painted by face_art's recipe (upright, symmetric, so both eyes share it; the highlights are geometry), the white's gradient, and flat colours (skin, lash, brow, mouth, tongue...). In the game it could be 128 or 256, or the iris alone with vertex colours for the rest.
- **Triangles** (rig head): head 456 (+54 for the holes), lid rings 150, whites 160, irises 96, highlights 40, lashes 102, creases 28, brows 36, mouth and nose 28: **about 640 for the face**, against kitsu's 470 an eye.
- Shading in the renders: face pieces unlit (as the avatars' eyes are); skin by a ball's normal in two tones, as the game's face patch (`study.render`'s `ball`, `lit`).

### The camera from above, again

`renders/face3d_eye.png`, `renders/face3d_shape.png`. **On our chibi head the skin round the eyes faces about 31 degrees outward and 20 degrees down** (`EyeFrame.fit_deg`): the eyes sit on the lower front of the ball, under the cranium. Seen from IsoRim's 35 degrees that is about 55 degrees off, so a 3D eye squashes as the painted one did, and the mouth, further down, is barely in sight.

**An "anime face" head key fixes it in the geometry** (`anime_shape`, `shaped`): the band from the brows down brought forward (none 0.6 IPD over the eye line, `FACE_SLOPE` x 0.85 IPD = 0.31 IPD from just under the eyes down; only on the front of the head) so the face becomes a near-vertical mask under the forehead, like the avatars'. At full strength the eyes' skin faces 2 degrees down instead of 20, and the 35-degree view reads as a proper anime face. The cost: a flatter, more grown-up profile (the side view shows the mask's edge). The push here is a smooth formula; a real key would be shaped by hand, and kitsu's own face is one to fit to.

`renders/face3d_expressions.png`: neutral, blink, half, happy, angry, surprised, sad, glance, at 35 degrees and three-quarter, all as geometry (rebuilt here; bones in the game). `renders/face3d_population.png` and `_gamesize.png`: twelve pawns from FA styles and random colours (a floor of 0.30 IPD on the opening's height, as FA's shortest covers came out drowsy); at 60 pixels a head the eyes read clearly.

Faults seen and left: a happy eye's closed lid shows a soft shadow under its arch, and a blink a faint sliver (the lid ring's shading); some lash points look blocky close up; very light brows nearly vanish (true to the hair colour).

## A plan for the game (3D faces)

1. **The head**: cut the eye holes in the rig's `Head` once (the boolean above, or by hand: kitsu's 8-vertex loops show how little it needs), and add the anime face key (shaped by hand, perhaps fitted to kitsu's face). Everything fitted to the head (garments, masks, hair, hats, the face patch's frame, beards) is checked against the key; masks and visors over the eyes are the likely clashes, the lash ribbons standing off the face too.
2. **`FaceBuilder.cs`** (like `HairBuilder.cs`): per pawn, from its numbers, builds the face pieces of `face3d.py` as one mesh weighted to the head bone, plus a small atlas (or the iris alone); cached by the numbers. The hole's loops come from `skin.txt` (a new `eyehole` line), the skin to lay things on is the head's own mesh in the pawn's shape.
3. **Animation by bones, not vertices** (setting a mesh's vertices rebuilds it and its GPU buffers, CLAUDE.md engine notes): give the face its own bones in `_MarusBones` (per draw, already sent): upper and lower lid each side (the lid ring's opening vertices, the lashes and crease weighted to them, turning round the eye's middle as real lids round an eyeball), an iris bone each side (gaze), brows, mouth corners and opening. Blink and expressions are then bone turns; the shapes a turn can't make (happy arches, the "^") are a second baked set swapped in, or an extra morph in a free texture channel (uv1).
4. **Parameters**: FA's styles measured (`fa_params.py` in C#), eye colour from FA or genes, hair and skin colours, gender touches, a seeded jitter. Races' covers the same way.
5. **States**: FA's blink timing and mood faces drive the bones where FA is loaded, else our own blink timer and mood map; gaze from `FaceGaze`.
6. **Shading and outlines**: face pieces unlit or lightly lit; the skin's face part by the ball normal as now; outlines off the lash and brow ribbons (they are already lines).
7. Later: wounds and eye patches on the new eyes, the hair-over-brows see-through, special eyes (hearts, swirls) as extra discs swapped in.

Not yet checked: the cost (about 640 more triangles a pawn, the atlas memory), how it looks with hair, hats, outlines and the game's lighting; an autotest beside FA's faces would show it.

## Anime heads from scratch (2026-12-12, prototype, offline; `anim_scripts/anime_head/`)

Maru, after the 3D face on our head: still too close to the painted/FA system; wanted a from-scratch approach aimed at great-looking 3D models like the avatars, rebuilding the rest around it later. So `gen_head.py` builds a whole head in Blender from nothing but numbers, takes nothing from FA, our head or the face patch, and renders it in EEVEE with toon shading. `run_heads.sh <name> '<json>' ...` (four at a time: eight Blenders at once lost renders), `sheet.py` (a row of views a head), `wire.py` (wireframes from the exported OBJ). Output: `previews/anime_faces_2026-12-12/heads/` (`sheet_*.png`, each head's `.blend` and `.obj`).

**The head is lofted from measured design curves** (`curves.json`, written by `anime_face/head_curves.py`): per height, half width and the midline's front depth as medians over the avatars (sections through their triangles), and the cranium (crown, back), which the avatars hide under hair, from kitsu. Kitsu matches the medians closely. In IPD from the eye line: half width 0.93 at the eyes, 0.83 at -0.3, 0.69 at -0.6, 0.49 at -0.8, 0.21 at -1.0 (a round jaw, not a V); the profile: forehead 0.1 forward of the eye line, nose tip 0.15-0.18 out at -0.3, mouth about level at -0.6, chin set back 0.1-0.2 at its bottom; head 2.2-2.3 deep, crown about 1.73 up.
- Each ring is a cross-section: the front half `x = hw sin a`, its depth easing back from the face plane as `|sin a|^flat` to the widest place; the back half an ellipse. **Measured**: the widest place is only 0.35-0.55 IPD behind the face at cheek height (my first guess, 0.92, made the sides turn too sharply), growing to about 1.0 over the cranium (else the head is an egg from above); the face's curve across is flat over the forehead (about `s^2.3`), rounder over the cheeks (`s^1.15`), between at the jaw (`s^1.5`) (`flat_at`).
- The crown closes as an ellipsoid dome (else it closed to a ridge); the chin closes round over `chin_round` (else a flat stub).
- **Rings and columns on the features** (`row_heights`): a centre column; rings at the brows, through the eyes, at the nose's tip and wings, round the mouth, at the jaw and the chin, packed toward the crown. Without them the nose fell between rings and columns and vanished; this is the avatars' topology lesson. The nose, cheeks and a shallow socket are bumps over the lofted surface (the nose taken out of the measured profile so it isn't a ridge across the face).
- **Eyes, kitsu's way**: the opening cut as a hole in the opening's own shape (a boolean with a prism along the eye's facing); a **white cup** extruded from the hole's rim in two rings and a middle (0.22 deep, open toward the outer corner), its texture place by height for the lid's shadow; an **iris disc** (24-fan, the avatars' recipe painted into a 256 image, highlights not painted), the eye's plane turned 13 out and 4 down; **highlight discs** on the screen's light side; a **lash ribbon** along the upper lid (thickening outward, a flick, points), its top edge leaning out; lower lash; crease; brows laid on the skin.
- **Lids as skin flaps** (`build_flaps`, `lid_edges`): the expression moves the lids' edges (blink: both lids meet low; half; happy: both meet on an arch, the "^"; angry and sad drop the inner or outer upper lid), and a skin strip fills from the hole's rim to each edge, riding a slight ball in front of the iris. The lash rides the upper edge; through the hole it sits at the rim's depth (else it fell behind the lids). Brows tilt and lift (angry, sad, surprise); the iris moves for the gaze and shrinks for surprise. In the game these would be lid, iris and brow bones.
- **Look**: toon materials (a diffuse through Shader to RGB, a constant two-tone ramp at 0.35, shadow 0.80; no cast shadows, which painted EEVEE's shadow-map blocks on the skin), a blush from object coordinates in the skin shader, eyes, lashes and brows unlit, inverted-hull outlines (solidify, flipped, back faces culled). A neck and ears are placeholders.

`heads/sheet_h1..h7.png`: the steps above; `sheet_expr.png`/`sheet_expr2.png`: expressions; `sheet_variants.png`: six characters from numbers alone (default; boy: smaller eyes, heavy brows, longer fuller jaw, less blush; child: big eyes, short round face; sharp red tsurime; gentle violet tareme; darker skin, older).

Triangles now: skin about 1650 (32 round x 25 rings, plus the cut), each eye about 400 with its cup, iris, discs, lashes and lids; far over kitsu's 296-triangle skin. Next, if Maru likes the direction: hair (it makes or breaks the look; generated clumps over the cranium); real ears and mouth (open shapes, teeth, tongue as kitsu-like pieces); a lower-poly pass (fewer columns off the face, rings only where features are); bones for lids, irises, brows and mouth instead of rebuilt geometry; a game-size look; then fitting it to the body and rebuilding the rest round it.

### Closer to the sources (2026-12-12, second round; Maru: "get the face as close as possible to the sources, paying close attention to every aspect of their geometry")

**Comparing like for like** (`anime_face/compare.py <tag> [models]`): our skin (from the OBJ) and each source's skin piece normalised the same way (IPD, origin the eyes' middle, depth 0 at the midline's front at the eye line), drawn as plain shaded geometry side by side (`heads/cmp_<tag>.png`), and sections overlaid: across at seven heights, profiles at four x (`heads/sec_<tag>.png`; heights a hair off the rings' own, as a section exactly on a ring finds nothing). `anime_head/look_compare.py <tag>`: our toon render beside the sources' textured faces (`heads/look_<tag>.png`). `anime_head/zoom.sh <tag>` (`closeup.py`): one eye close, front and from above (`heads/sheetz_<tag>.png`).

What the comparison showed and what changed (`heads/sheet_n1..n12.png`, `cmp_n*.png`):
- **The eye socket is the skin itself**, carried into a bowl that is the white, not a hole with a cup behind (kitsu is the exception): 0.35-0.45 IPD deep, deepest on the inner and upper side, open toward the outer corner, a soft lid fold only over the upper lid, and the white bowl seen as a notch in every profile through the eye. Now each eye is a **patch of concentric loops** (`build_eye_patches`): the hole's edge (the skin's faces deleted inside a superellipse round the opening, `outer_shape`, `patch`; the hole's vertices moved onto it, `cut_eyes`), three loops laid on the skin (the nearest the rim carrying the upper lid's fold, `lid_fold`), the rim turned in (`rim_in`), then three loops sinking into the bowl (`cup` 0.38) round a middle a little inward and up; the bowl's faces take the white material (slot 1) with its gradient by height; stitched to the head in the same mesh so the shading runs on.
  - A Blender boolean for the hole lost a band right round the face (EXACT, with open prisms); deleting faces by a test and snapping the hole's vertices is deterministic.
  - **The eye's centre must be on the face's surface** (from the head's curves, `Eye.C`), not at the eye line's middle inside the head: turned 13 degrees out from 0.9 deep, the patch slid toward the nose and ate the bridge.
  - Stitching the hole to a ring laid on the same curve made triangles of no area; their normals threw the outline's hull out in a brown loop round each eye. The hole is stitched to the next ring in.
  - The outline fades to nothing toward the rim (a vertex group `outline`: 0 on the bowl and the first two loops, 0.5 the third), as the sources' line masks do.
- **Openings**: wider and lower than first set, the lids' curves fuller (`upper_full` 0.8, `lower_full` 0.85 as sin^k): 0.62 x 0.40, the iris filling its height (0.38 x 0.48), white only at the sides.
- **Topology on the features**: columns dense over the face (`column_angles`: x at 0, 0.05, 0.11 ... of the half width, sparse round the back); rings at the nose's bridge, tip and underside and round the lips (`row_heights`).
- **Nose**: a wedge, the bridge rising to the tip and a short steep underside, wider at the tip (`nose_mouth`); **mouth**: a groove with a slight upper and lower lip (`lips`).
- **Chin**: the back curve kept 0.35 behind the front, or the last rings turned inside out into slivers.
- **Face normals from a ball** (`ball_normals`, centre 1.25 behind the face front): the lower face had a heavy flat shadow from mouth to jaw; with the ball (as Coco's and Luu's custom normals) it lights cleanly like the sources'.
- **Lashes** (`build_lashes`): the ribbon on the upper lid's edge (its foot a little over the edge so no rim shows between lash and white), thickening as t^1.6 to the outer end and running on into a flick that rises and ends in a point; points over the outer half sweeping out at falling angles and curling (two segments), short (`point_len` 0.6); the lower lash thin, the outer part, tapered both ends; every lash vertex placed at the frontmost of the skin there and the skin just outside the opening (else points inside the opening fell into the bowl and the line went jagged).
- **Ears** (`build_ear`, measured on Luu: centred 0.13 under the eye line, 0.8 behind the face, 0.62 tall, 0.36 front to back): an outline wider at the top narrowing to a lobe, a raised rim round its back and top, a hollow bowl, the back closed toward the head; seated on the skin where a ray from the side meets it, turned 30 degrees forward, standing 0.2 off, outlined.

`heads/sheet_x.png`: expressions on the new eyes (open, blink, happy, half-angry, surprised); `heads/sheet_w.png`: variants. Left: the boy's thin lash loses its flick and leaves a stray wedge at one outer corner (the flick at `wing` 0.04); happy arches a little jagged; mouth only closed (the sources open theirs over hidden teeth and tongue); the jaw meets the neck by a placeholder cylinder. Skin now about 2,900 triangles with the patches.

## VRoid (2026-12-13)

Maru's idea: VRoid Studio (Steam app 1486350, a Windows Unity build run through Proton; its exports land in the Proton prefix: `~/.local/share/Steam/steamapps/compatdata/1486350/pfx/drive_c/users/steamuser/Desktop/`) as the source of anime faces, rather than training on downloaded models. Work folder `previews/vroid_2026-12-13/` (`vrm/` the exports, `faces.png`, `moved.png`).

- **Terms** (from the guidelines and search; vroid.com refuses automated reading, so Article 11's exact wording on shipping mesh data in game files is unread): the meshes, textures and preset items VRoid provides may be used, sold and used commercially, models made from them too, in games among other things, unless an item carries a special clause. **Reverse engineering, decompiling or disassembling the program is forbidden (Article 5)**, so nothing is taken from the app's asset bundles (`VRoidStudio_Data/StreamingAssets/aa`): everything comes through VRoid's own VRM export. The VRM's own licence fields (`VRMC_vrm.meta`: personalNonProfit, no redistribution, no modification on the first exports) are the export dialog's defaults, which Maru left as they were; set them when exporting our own.
- **The face is one shared mesh** (checked on AvatarSample_A untouched and with face sliders moved, `anim_scripts/anime_head/vrm_read.py`, which reads a VRM's glTF without Blender): `Face (merged)` 4,060 vertices in seven parts (skin 4,232 triangles, mouth with its inside 1,696, eye white 528, iris 402, highlight 72, eyeline 140, brows 52); **the same triangles in every part and identical UVs**; the slider changes only moved vertices (1,277 of them, up to 1.4 cm, as a smooth field). So any VRoid face is the same vertices in other places: a face space needs no fitting.
- **57 expression targets** (`Fcl_ALL_*`, `Fcl_BRW_*`, `Fcl_EYE_*` with blink L/R, joy, surprise, iris and highlight hide; `Fcl_MTH_*` with A I U E O; `Fcl_HA_*` fangs and teeth). They differ between the two exports: VRoid recomputes them for each face's shape, so a face space carries its expressions with it (each slider's export brings its own set; the expressions are then also a sum over the sliders, if VRoid's sliders are linear).
- The skin has real eye holes, the white and iris separate parts behind them; the face reads well at IsoRim's 35 degrees out of the box (`faces.png`). `vrm_render.py` renders VRMs through Blender's glTF import with their own textures unlit (MToon isn't imported; dithered transparency, as blended drew the white over the iris).
- At 7,100 triangles the face alone is several times our whole figure: a reduction pass made once on the base (each kept vertex remembering its original) would carry every slider's moves across.

- **The samples share the face too** (AvatarSample_P, a young man, against A; `faces_AP.png`): the skin (2,266 vertices), eye white (290) and mouth with its inside (1,053) have the same triangles and UVs; P's head sits 0.24 m lower on a smaller body and is 8.6% smaller; with that taken out its shape differs by 0.6 cm on average, 1.6 cm at most (a 22 cm head), nearly every vertex: slider variation. **The eye details are swappable preset meshes**, each its own small mesh: iris (A 232 vertices, P 218), highlight (55, 42), brows (50, 58), eyeline (114, 156), and P has an eyelash part A lacks. So a face is the shared skin, white and mouth shaped by sliders, plus a choice from a library of eye, brow and lash parts (pixiv's presets; collected through exports).

- **Night run 2026-12-13** (report `~/.local/state/m3at-night/2026-12-13/reports/vroid_exports.md`; exports in `previews/vroid_2026-12-13/exports/`; scripts `anim_scripts/vroid_auto/`): all 92 face sliders exported one step each from sample A (`sliders_log.csv`, basis `slider_basis.npz`, table `slider_table.tsv`, sheets `slider_maps.png`/`slider_strongest.png`), drift-checked; 25 of 26 samples (D missing) with their panel values (`sample_values/`). Samples share only skin, mouth and eye white with A (iris, highlight, brows, eyeline are presets). 22 sliders run 0..100. The sliders are not linear through their range (fit weights disagree with panel values): linearity exports (`lin.py`) not yet run.
Next: a base export and one export per face slider (pushed to its end) give VRoid's sliders as shapes, and a test of whether two sliders add (Maru's `Achanged` moved several at once); then a face space in our pipeline (base + weights), reduced, fitted to our rig.
