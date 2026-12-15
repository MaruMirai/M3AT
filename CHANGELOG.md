# Changelog

Kept as work happens, so a release's Workshop change note (`previews/workshop_change_notes/<version>.txt`, BBCode, grouped by heading) can be written from it without digging through the history. Development only; not shipped.

How to keep it:
- Add a line under **Unreleased** in the same change as the work, under the heading that fits (add headings as needed: New, Other races, Other mods, Genes, Apparel, Weapons, Motion, Faces, Hair, Options, Fixes, Performance).
- Write for players: what they will see or notice, in plain words, not class names. Name the mod for compatibility work, and say if an option controls it.
- Work players won't see (tools, scripts, autotests, notes, refactors) is left out: the notes files and git history record it.
- If later work changes or undoes something already listed under Unreleased, edit that line rather than adding a contradicting one. The list is what the next release holds, not a diary.
- Compare with the last release, not with work in between: a player sees only the step from the released mod to the next one. A fault that came and went inside Unreleased (made by new work and fixed before a release, such as masks a new unreleased head poked through) is no fix to players: leave it out. Before writing "no longer", "now" or "fixed", check the released version had the problem (the last release's git tag, e.g. `v0.4.3`).
- At a release, rename **Unreleased** to the version and date and start a new empty **Unreleased** above it.
- No dates on the lines: player change notes don't carry them (git history has when).
- Keep it short: a line is one or two sentences saying what a player sees, not how it was done or every case it covers. Add to the existing line on the same thing (a feature, a mod, a garment) rather than starting another. Fold small fixes into a line that already covers them.
- **Highlights** at the top holds the handful of changes most players will notice, each starting in bold; everything else goes under its heading below.

## Unreleased

## 0.6.0 (2026-12-15)

### Highlights
- **A less chibi body to choose (experimental).** Pick "M3AT Humanoid" in the Body box at the top of the options' Pawns section for longer limbs, a slimmer build and a smaller head. Still being worked on, so some clothes, poses and races may look rough on it. Modders can make clothes for it, or for one body only, in the garment kit
- **Cleaner outlines.** Darker by default ("Outline brightness"); self-outlines are on, thinner and no longer blot along limbs pointing at the camera; and new lines mark where clothes and hair end on the skin ("Lines at clothing edges", "Lines at hair edges")
- **More shape to clothes and armour.** Shaded face by face, as IsoRim lights its buildings, with deeper shade on the side away from the sun. Options "Faceted clothes", "Shading depth" and "Armour shading"
- **Face shading.** Two clean tones with a soft rosy shadow, a shadow under the fringe, a light blush, and bolder lashes and brows with clean edges close up. Each can be turned off in the options' new Faces section
- **Hair looks drawn rather than pasted on**: no black outline smeared across it, strands running from the crown, a soft highlight and darker tips (hair already built is remade when next worn). Flat beards are painted in the same style
- **Modded hats in 3D.** Hats and helmets from other mods with no 3D model are built from their pictures, brims included, instead of drawn as the nearest M3AT hat, and hair tucks under them. Options "Hats from their pictures" and "Paint brimmed hats" (toon style)

### Motion
- Pawns turn round naturally: the head first, the body following, the feet stepping round after (drafted and fighting pawns still turn quickly)
- Ragdolls fall cleanly: no limbs snapping straight, spinning or bending backwards, no invisible walls; blasts crumple a body at the knees, and hits no longer slide a downed pawn across the floor
- Rifles, bows and two-handed weapons on the back are drawn with motion-captured movements, round the side of the body instead of through it. Two-handed swords hang hilt up on a backpack's sides
- Melee: smoother wind-ups and recoveries, the second hand stays on a two-handed hilt, and punches drive straight from the shoulder with proper fists
- Arms no longer twist into impossible shoulder positions or wring into a band when rolled far round (throws, butt strokes, falls, drawing from the back, chopping wood)
- Taking cover, a gunner kneels on one knee facing the enemy instead of squatting side-on to the sandbags
- Firing, the hands stay on the gun through the recoil, and automatic fire no longer flaps the arms
- Mining with bent knees and a hand on the handle; sweeping is motion-captured, two short strokes with both hands
- Running toes hang down as the heel kicks up instead of staying flat
- Smaller fixes: hands rest on the knees when meditating or sitting cross-legged; making drugs uses crafting movements; the felling axe no longer passes through the shoulder; a pawn carried in someone's arms hangs its arms straight; a caress at lovin is slower and gentler

### Hair and faces
- Hair shows under helmets with a glass visor and from under hoods (fringe in the face, long hair below) instead of a bald head
- Flat beards wrap round the jaw up to the sideburns with tufted ends and a gap for the mouth; stubble is a light shadow. The old look is "2D sprite" under Beards
- Ugly pawns can have slightly misplaced/missized facial features, more so the uglier they are. Off by default: "Visible ugliness", under "Visible aging"

### Weapons
- Handguns can be held one-handed: "Pistol, one-handed" under "Animate as another weapon type..." in the grip tool. With a Combat Extended shield they always are, and the shield comes off the back cleanly
- Grip tool: the other hand can be set separately for aiming, weapons show as their 3D model, and a hand that can't reach its point slides along the gun instead of dragging it over ("Pin the other hand exactly" to keep it)

### Body and apparel
- Bionic and archotech limbs are painted all over: bionics in blued steel plates with a cyan-lit socket, archotech in pale olive plates with gold circuitry
- Zips, buttons, buckles and rivets on M3AT's clothes keep their metal colour instead of taking the dye (modders: use a tint mask)
- Shoulders slightly less sloped, and women's a little narrower
- (Fix) Power armour correctly fills its wearer out slightly with a broader frame under it (cataphract the most, recon a little)

### Other mods
- IsoRim Project Z: shooters on an upper floor now crouch behind cover when they see enemies on the floor below, as they do on the ground, and stand facing a target on another floor instead of twisting round from due north or south. Pawns on an upper floor also keep their full shoulder and elbow shapes: their arms no longer pinch at the shoulder (a rifle's stock showing through it) or swell at the upper arm when they hold weapons
- Clothes from many popular apparel mods get AI match tuning: Vanilla Apparel and Armour Expanded, several Vanilla Factions Expanded, Vanilla Ideology Expanded - Hats and Rags, Medieval Overhaul, Apparello 2, Rimmu-Nation Clothing, URMC, Alpha Genes, Milira Imperium and more. VFE Pirates' warcaskets are drawn as power armour
- Rimbody: workouts are animated (treadmill, bike, bench press, pull-ups, barbell, push-ups, planks and more), and bodies slim or bulk up gradually with Rimbody fat and muscle ("Bodies follow Rimbody"). The machines and props need Iso Rim - Rimbody Meshes
- Hair packs made for M3AT are listed in the content packs window, where M3AT's own hair can be switched back on
- Vanilla Races Expanded - Insector: spelopede and megaspider horns use M3AT's horn models instead of floating above the head

### Options
- The M3AT button on the bottom bar always shows (half width; "Show M3AT Main Tab" hides it) and opens a window with all the options and content tabs, so changes show live on your pawns
- "Head shrink" is now "Head ratio" (heads tall), set per body; your old setting carries over. "Pawn size" and "Head ratio" have Reset buttons
- Helmet visors are pale glass like IsoRim's windows ("Visor glass opacity")
- New: "Face shadow depth" and "Face shadow warmth" (lighter and less rosy by default), "Faceted skin" and "Faceted hair" (both off)
- Shadows on clothes are a little stronger by default; Auto Optimization is simply on or off
- "First person from the pawn's eyes" is gone: IsoRim's first person always uses the eyes

### Modding
- The modding tools come with the mod, in its `Tools` folder, with a new loop tool for cutting garments from M3AT's body (`Docs/Loops.md`)

### Fixes
- Gunners no longer jerk aside between shots; with Combat Extended, a gun put away for lack of ammo is holstered by hand instead of jumping there
- Sitting no longer pinches a sharp crease across the hips
- Clothes: the parka's wrists no longer show through its sleeves, no skin slivers by a shirt's collar under coats, shirt, vest and jacket chests shade smoothly, and the tribal shift, burka, broadwrap and ceremonial hood fold and move properly
- Other mods' masks no longer stand in for unrelated headwear, and eyes show through the plate helmet's slit
- Clicking just under an options slider no longer moves it; the info card's chibi size is right with a smaller head, and heights of 1.30 and 1.55 with a smaller head carry over correctly

## 0.5.0 (2026-12-07)

### Highlights
- **A new body for every chibi.** Elbows and knees fold with a crease instead of pinching, shoulders lift, roll and keep their round, wrists twist without collapsing, and the hips are rounder. Clothes that follow the skin are cut again for it, and their hems, necklines and armholes stay on the skin as joints bend, other mods' garments included. Other mods' garments made for the old body are fitted as they load, though some may show skin at the edges until their makers update them
- **Clothes retextured.** Most clothes, hats, helmets and worn gear have new hand-drawn-style textures: seams, hems and cuffs where real ones run, pockets, buttons, zips, lacing, stitching and set stones drawn on, and a twill, knit or weave close up. Plate armour, Combat Extended's plate helmet and flak pants are redrawn too; the foil helmet and the war mask keep their old look
- **Motion-captured melee.** Every melee weapon swings a captured blow that lands the moment the hit does, with the game's lurch toward the target turned into a lunge into it. Spears thrust, long guns club with a butt stroke, pistols whip, bare hands punch, and blows at someone on the ground are bent down onto the body
- **M3AT Apparel**, an optional companion mod: the clothes M3AT has models for but the base game lacks become real apparel to make and wear: skirts and dresses in five lengths, crop top, tank top (left out with UnderWhere, which has its own), short shorts, leotard, tights, stockings, socks, shoes, boots, sandals, gloves, glasses, goggles, hairband, ribbon, maid headdress, scarf and gorget, with Combat Extended and Life Lessons support
- **Other mods' gene parts in 3D.** Ears, tails, horns and wings are drawn as M3AT's own models when their names say what animal they are (fox, rabbit, cat, deer, dragon, devil, angel, bat and more; option "Match gene parts to models by name"). The rest are built from their pictures, now sized evenly to the body. Every ear, tail and horn in AFU Cosmetic Gene Expanded has a model
- **Wounds you can see**: injuries drawn bigger, burns that look like burns, wounds on far more clothes, blood soaking through whatever is worn over them, and wounds fading round the body's curves rather than ending in a straight line

### Motion
- Bodies lie in one of eight poses instead of all the same (on the back, curled on the side or face down), limbs let down onto the ground, and with ragdolls off a pawn falls into its pose
- Arms stay within what a real arm can do: no sideways elbows, wrung forearms, hunched shoulders or wrists bent back in wind-ups and throws. Men hold their arms closer to the body; everyone else's are a little less splayed
- Crouching behind cover spreads the knees over the feet; kneeling to work at the ground sits up straighter
- Sitting: hands rest on the thighs, and some pawns sit with their arms folded
- Reading: hands no longer pass through the book, and the right hand turns the pages. Shared reading (Romance on the Rim) turns to show the book
- Climbing out of a pool no longer bends the knees backwards

### Weapons
- Hands hold weapons by the weapon's own shape, other mods' weapons too: the grip sits in the fist, the second hand finds a foregrip, magazine or handguard (or lies flat under the gun), fingers curl round as far as the width allows, and the hold stays put at any weapon size, pawn size or body. Many guns whose second hand used to drift off now hold on
- Guns are carried and aimed where guns of their kind usually are, clear of the head, with the trigger elbow tucked down; guns with no stock are held out clear of the chest. Swords like the monosword are held in a proper guard, and tools lie in curled fingers with both hands staying on an axe or pick through the swing
- Weapon grip tool: an "Automatic" hold, a choice of where the other hand goes on a 3D gun, and "Animate as another weapon type..." for a modded weapon held the wrong way
- Other mods' rocket launchers and heavy guns are carried on the shoulder or from the hip like the game's own, with their own size sliders
- Combat Extended's disposable rocket launcher is carried with the other hand resting flat under the tube, as rifles are
- Other mods' grenades kept in a category of their own (Wolfein's frag and gas grenades) are drawn and thrown as IsoRim's 3D grenade or molotov instead of a flat picture
- Hauled guns and long things are held in the hands, not floating in front

### Apparel
- The parka is remade as a quilted puffer; the loincloth is remade with no skin showing through the back when sitting; the duster and lab coat hang open up to the collar, and long coats and robes lose the spiky lumps at the hips
- Smaller fixes: tops no longer poke through the broadwrap when aiming, hoods and the burka's head cloth no longer push backpacks off the back, Locust armour's boot booster stays on its leg, and clothing with invisible art is no longer drawn as something else
- M3AT Apparel: choose which items are in the game, one by one or a group at a time, and how often the game puts them on the people it makes, on its tab of M3AT's options. The game uses them sparingly (gloves and scarves on about 3 in 100). The footwear starts off, as Boots and Stuff has more of it; turned on, it takes the place of M3AT's plain drawn shoes, with most people in shoes or boots and socks, and tribals in sandals. In portraits and the flat view the crop top, leotard and dresses show as a shirt

### Other races and mods
- Maru Race (no relation) supported: 3D cat ears and a curled snow-leopard tail, its body markings and hair colours, closer clothing matches and its innerwear, eyes that glow on "Commence Hunt", and tail-biting when bored or cold
- Ascension or Fall: halos glow above the head as in 2D; other mods' glowing overlays on people show too
- ISORIM Imported Anomaly Models: ghouls and shamblers are M3AT chibis again, with a Content tab choice to use that mod's instead
- Wanted: A facial anim. Extension: stubble and moustache move with the mouth
- Cat ears remodelled and Kiiro's ears reshaped

### Faces and hair
- Pigtails, ponytails and twin tails at the sides of the head are separate tails instead of one wide mushroom of hair
- Flat beards fade out under the chin instead of smearing across it
- Furskin pawns no longer have fur tufts across the corners of their eyes

### Head size and age
- A smaller head setting no longer makes pawns shorter (a pawn height you had moved is adjusted once so your pawns stay as tall as they were)
- Children keep a child's proportions and head size for their age, and look more distinct from adults
- Old pawns' knees bend forward as they stoop standing still, instead of splaying outward

### Options
- Japanese translation of the mod options and tools
- Content menu: an Items button lists a mod's gene parts, clothes, armour and helmets one by one, to switch parts off, pick what each garment is drawn as, or choose Pack or M3AT per item for a content pack. Races whose ears and tails M3AT draws itself (cat-like races, Wolfein) get the list too. Support is shown as counts by kind, in plainer words, and the Other mods list labels and rows are clearer and shorter
- An "M3AT options" button in the content manager, and the M3AT look button on every person when the tools toggle is on
- New option under Advanced: the elbow and shoulder detail fades out on pawns far from the camera (only when zoomed well out by default). Auto Optimization levels are renamed Lower poly and Higher poly
- "Shoes when dressed" is now "Draw fake shoes when dressed", and says they are only drawn, give nothing, and make way for any real footwear worn. It starts off with Boots and Stuff or M3AT Apparel's shoes, whose real shoes are drawn instead; once you set it yourself, your choice is kept
- The Drawing options are folded away like Outlines and Weapon sizes, and Advanced is now the last of the folded sections

## Released

Earlier versions' notes, as published, are in `previews/workshop_change_notes/` (0.2.0 to 0.4.3; 0.5.0's too).
