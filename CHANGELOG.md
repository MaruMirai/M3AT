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

### Highlights
- **A less chibi body to choose (experimental).** "M3AT Humanoid (experimental)" in the Body box at the top of the options' Pawns section (beside "M3AT Chibi", the default), gives pawns longer legs and arms, a slimmer build and a smaller head; it takes effect at once. Modders can make clothes and armour on it in the garment kit (M3AT fits them back down to the chibi), shape a garment by hand for the body they didn't model it on (a shape key, for armour that fits badly), or make a garment for one body only, with the other body keeping what it had. It is still being worked on, so expect some clothes, poses and races to look rough on it
- **More shape to clothes and armour.** Clothes and gear are shaded face by face, as IsoRim lights its buildings, so their shape reads instead of looking flat; armour is lit the same way. The side away from the sun is shaded deeper on clothes and hair; skin and hair stay smooth, and skin keeps IsoRim's shade. Options "Faceted clothes" (100%; 0% for the old smooth look), "Shading depth" (50% is the old look) and "Armour shading" (like clothes by default, or smooth, auto smooth, faceted or flat planes, with an armour shading depth of its own)
- **Face shading.** The face is shaded in two clean tones, sunlit and a soft rosy shadow curving round the cheeks, with a small nose mark, instead of the head's flat planes (a furred face keeps its coat's painting, the nose's dark tip included, round and between the eyes too); the hair throws a shadow on the face just under the fringe from any angle, one with the face's own; the top of the iris takes the lid's shade, cheeks get a soft blush (lighter on men) and lashes and brows are drawn a little bolder, with clean, smooth edges close up instead of blurred, stair-stepped ones ("Sharper face art"). Each can be turned off in the options' new Faces section, which holds the face options (the face tuning window stays under Advanced)
- **Metal parts keep their colour.** Zips, buttons, buckles and rivets on M3AT's clothes (jackets, shirts, vests, coats, jeans, dresses, rompers, shoes and more) no longer take the dye or stuff colour. Modders can do the same for their garments with a tint mask in the image's alpha

### Motion
- Firing a gun, the hands stay put on it through each shot's recoil instead of shifting along the gun and back
- Meditating, and sitting cross-legged by a campfire: the hands rest on top of the knees instead of sinking into them
- Making drugs such as smokeleaf joints is done with crafting movements, not stirred like a cooking pot
- Two-handed melee weapons: the second hand stays wrapped on the hilt through the whole swing, its palm along the grip, instead of slipping through the blade mid-blow
- Running pawns' feet no longer stay flat to the ground while in the air: the foot hangs from the shin, toes down, as the heel kicks up behind, and comes level again to land.
- Ragdolls fall more cleanly: a body hit goes over its planted feet, elbows and knees no longer snap straight mid-fall, arms, hands and feet no longer spin round in a frame or kick about once down, legs no longer splay into the splits or lie bent backwards at the knee, and a body sliding no longer stops dead and bounces off an invisible wall; a body thrown by a shot or blast crumples at the knees instead of going over stiff as a board; hitting a pawn already down (beating on someone lying, two-handers most of all) pushes it a quarter as far, so it no longer slides across the floor
- Taking cover, a gunner goes down onto one knee as the crouch deepens, front foot planted out to its own side and hips square to the enemy, instead of a wide, twisted squat; crouched and not shooting, it faces the enemy it is fighting (or the nearest it can see) rather than whichever way it last walked, so it kneels toward the sandbags instead of side-on along them
- Rifles, bows and two-handed weapons drawn from the back or a backpack come round the side of the body instead of passing through the chest or head, and the arms no longer flail or flip the elbow while drawing and putting away. Rifles, bows and two-handed weapons on the back or the sides of a backpack are drawn with motion-captured movements: the gun or sword pulled up and over the shoulder, the bow swung out from under the arm into the bow hand (reaching behind the back for a low handle, the shoulder turns back and the elbow comes out to the side instead of the arm reaching straight with the elbow tucked in), a weapon drawn with the far hand passed to the other in front. Two-handed swords hang hilt up down the sides of a backpack
- Arms no longer bend into shoulder positions no real arm can reach (a throw's wind-up, butt strokes, dives and falls), and the other hand lets go of a minigun at the face during its butt stroke instead of going through the head
- Melee blows wind up and come back to the guard a little more slowly, the hit still landing when the game deals it
- Melee blows play smoothly after the hit: two-handed weapons no longer jiggle in the hands as the blow follows through and comes back
- The punch drives straight ahead from its own shoulder instead of reaching across the chest, so the shoulder no longer bends out of shape. Unarmed fighters keep both hands in proper fists, the guarding wrist no longer drooping
- Felling a tree, the axe no longer passes through the shoulder at the top of the backswing
- A person carried in someone's arms no longer has their upper arms twisted round like a corkscrew: the limp arms hang straight from the shoulders
- Mining, the miner stands over the feet with both knees a little bent, instead of on a stiff front leg that looked bent backwards, and the left hand rests on the pick's handle instead of passing into it
- Cleaning is motion-captured: the broom is swept in two short strokes in front of the right foot, the bristles brushing the floor, both hands on the handle
- Pawns turn round naturally instead of snapping: going about their day, the head turns first and the body follows, easing in and out, and the feet step round after it at an unhurried pace instead of swinging the whole lower body round in an instant (drafted, aiming and fighting pawns still turn quickly)

### Weapons
- With a Combat Extended shield, a handgun is held and aimed one-handed (the "Pistol, one-handed" stance) and drawn straight into it, and taking the shield off the back no longer pulls the left hand onto the pistol mid-reach, swinging the shield across the front before it snaps into the guard: the hand reaches down and back for the shield's edge, brings it out from under the arm and stays on it the whole way into the guard.
- At lovin, a pawn caressing its partner's face strokes more slowly and gently, and on the Humanoid body its hand no longer sinks into the partner's head.
- Arms rolled far round at the shoulder (reaching behind the back to draw a rifle, bow or shield, tied to a tree, downed, chopping wood, leading an animal, the gym bench, a caress at lovin) no longer wring into a twisted band in the upper arm.
- Handguns can be held one-handed: pick "Pistol, one-handed" under "Animate as another weapon type..." in a handgun's grip tool. Drafted it is carried low beside the right hip, the arm nearly straight, drawn from the holster straight into that carry, and it is fired with the arm fully straight, the other hand free
- Grip tool: the other hand can be set separately for aiming (Drafted and Aiming tabs; with Aiming chosen the colonist aims so you can see it), and the weapon is shown as its 3D model when that's how it's drawn. A point you set for the other hand is now where it starts: if the arm can't reach it (a Hulk, a long gun) the hand slides back along the gun instead of dragging the gun over, unless you tick "Pin the other hand exactly". "Flat under" and "On a foregrip" now only turn the hand, and "As the stance" is gone (saved choices of it become Automatic). Points set before are kept as the drafted ones

### Faces
- Ugly pawns can have uneven faces: their eyes, brows or mouth set a little off (eyes set high, to one side, wide- or close-set or small, brows low, the mouth to one side or big), a different way on each pawn and more for staggeringly ugly ones. Goes by the pawn's beauty, the trait and Biotech's genes. Off by default: option "Visible ugliness", under "Visible aging"

### Hair
- Hair looks drawn rather than pasted on: the hairstyle art's black outline no longer smears across the 3D hair (the band along fringes, the black curves over the back of ponytails and the crown), strands run out from the crown, there is a soft highlight round the top of the head, and the tips are a little darker. Lines a hairstyle draws between its locks are kept. Hair already built is made again the first time it is worn
- Flat beards (the default "Beards" setting) are painted in the toon style rather than being the beard's sprite pasted onto the face: no black band under the jaw, no smearing towards the sides, tufted ends, a band of light strands near the top that shows even on black hair and darker ends, a gap for the mouth with the moustache hanging over it, they come up to just under the eyes rather than over the lower eyelids, with a softened top edge, and they wrap round the jaw, with sideburns running up past the ear to the hair instead of stopping short of it. Stubble shows as a light shadow of specks instead of a solid black shape. The old flat look, the beard's sprite laid on the face, stays as "2D sprite" under Beards ("2D painted" is the default)
- Helmets with a glass visor no longer show a bald head through the glass: the hair is drawn squashed down inside the helmet, and long hair hangs out under an open one. Beards show behind the glass too
- Hair shows from under hoods: the fringe in the hood's face and long hair below its hem, the rest kept inside it, on the vanilla hood and on other mods' hoods built from their pictures (which hid the hair before)

### Modding
- The modding tools now come with the mod, in its `Tools` folder (they were in `Docs/Tools`), joined by the new loop tool, which cuts garments from M3AT's body along hems you name, from the command line (`Docs/Loops.md`). Nothing to download, and they always match the body of the M3AT installed

### Other mods
- Vanilla Races Expanded - Insector: the spelopede and megaspider horns are drawn as M3AT's centre and demon horns instead of being built from their pictures (the spelopede horn floated above the head)
- Hair packs made for M3AT (such as AFU Men's and Women's Hairstyles - M3AT) are listed in the content packs window, with how many styles they have and what they cost, and their hair can be switched back to M3AT's own there
- Modded hats and helmets with no 3D model of their own (Vanilla Apparel Expanded's, Vanilla Armour Expanded's and the like) are built in 3D from their own pictures, brims and all, instead of being drawn as the nearest M3AT hat. Brimmed hats (fedoras, sun and straw hats) are painted in the clothes' toon style, with clean colours, a level band and an inked brim, rather than their picture smeared over them (option "Paint brimmed hats", on); hoods and helmets are a single outer shell, with no lining turned in round the face. Built hats are kept between sessions, so they appear at once. The hair tucks under them as under M3AT's own hats (full helmets hide it; under hoods the fringe and long hair show), and a race's hats are fitted from its own head. Hats you chose a model for in the clothing tool keep it. Masks, face bandanas and half masks, and plain berets, beanies and crowns, keep the nearest M3AT garment instead, as that looks better for those. The headwear of the mods M3AT has matched clothes for (Ratkin, Miho, Kiiro, Milira, Wolfein, Maru Race, War Dogs, GrimWorld 40,000) was checked hat by hat: built where that looks more like the art (War Dogs' caps, GrimWorld's marine helmets, Kiiro's helmets and maid caps, the nuns' veils...), the nearest M3AT hat kept where that looks better (ribbons, bows, glasses, masks, vacsuit helmets, Miho's helmets). The content manager counts each mod's built hats as Autogenerated beside its Automatched clothes, and a hat's item menu offers "Built from its pictures". Option "Hats from their pictures" (on)
- Clothes from many popular apparel mods are matched to M3AT's garments by hand: Vanilla Apparel Expanded, Vanilla Armour Expanded, the Vanilla Factions Expanded Settlers, Empire, Medieval 2 and Classical, Vanilla Ideology Expanded - Hats and Rags, Medieval Overhaul, Apparello 2, Rimmu-Nation Clothing, Medieval Coastal Outfits, URMC, HLRW - The Combine, The Dead Man's Switch, Alpha Genes, Milira Imperium, Dellin's Milira Attire and more. VFE Pirates' warcaskets are drawn as power armour instead of a dress. Their shields are held as shields, hazmat and space suits are suits, shoulder pads are pauldrons, kilts are skirts, sombreros and wide hats are wide-brimmed, and each of their hats and helmets was compared with its 3D-built version, keeping whichever looks more like it. Alpha Genes' radyak ears and ear wings are drawn as M3AT's tall ears and fin ears
- Rimbody: workouts are animated: running on the treadmill, cycling, bench pressing (lying down onto the bench first), pull-ups (jumping up to the bar and dropping off), the spinning dummy, dumbbell curls and presses, kettlebell swings, the exercise ball, push-ups, planks and stone chunk squats, lifts and presses, with the bar, weights and chunk in the hands (the machines and props need Iso Rim - Rimbody Meshes); pawns walk up to where each machine's workout begins instead of jumping onto it. A grown pawn's body follows its Rimbody body fat and muscle a little at a time, slimming, filling out or bulking up as it trains, instead of jumping between body types. Option "Bodies follow Rimbody" (on, shown with Rimbody). The barbell's deadlift and back squat are animated too (picking the bar up off the floor and getting it over the head onto the back first), and on the Humanoid body the workouts are fitted to its longer arms (its arms now stand straight under its shoulders in the plank); a pawn that goes straight on with the same workout carries on without getting on again, and getting up from the plank or dropping off the pull-up bar is quick once a workout ends, so a drafted pawn is up at once; pawns climb onto the exercise bike (from whichever side is nearer) and lie down onto the weight bench from either side, and get off again the same way, quickly (straight up off the bench); the weight bench's bar rests on its hooks instead of floating above them, so it no longer drops as a pawn starts; getting up after a workout is quick and direct (from the plank, a pop-up to standing; from the bench, legs straight off and up); the exercise ball crunch is slower and holds at the top

### Options
- Auto Optimization is now simply on or off (its button says just On or Off; the list it opens gives the limits). Other mods' garments are held to a budget by size that doesn't change: 1,000 polys for small apparel (hats, masks, gloves, footwear, belts), 3,000 for full-body apparel (armour suits, robes, dresses), 2,000 for everything else. Those set to None before are off; the other levels are on.
- "Head shrink" is now "Head ratio": how many heads tall pawns stand. It works on M3AT Humanoid as well as the chibi, and each body keeps its own setting. A head shrink you had set is carried over, so your pawns look the same. On M3AT Humanoid the slider goes up to about 7 heads tall. "Pawn size" and "Head ratio" each have a Reset button that puts them back to the default
- "Face shadow depth" (Faces section) sets how dark the face's shadow and the hair's shadow on it are compared with the rest of the body's (38% by default, lighter than before; 100% as dark as the body), and "Face shadow warmth" how rosy they are (10% by default, a little less rosy than before; 0% a plain grey shadow like the body's)
- "Faceted skin" (off by default) shades the skin face by face like the clothes, the face included (in place of its two-tone shading, as far as the slider goes)
- "Faceted hair" (off by default) does the same for hair, beards and gene and race parts (ears, tails, wings, horns)
- Helmet visors are now pale glass like IsoRim's windows and vats, so they read as glass instead of a dark tint over the face. New option "Visor glass opacity" (in Drawing) makes them clearer or more opaque. Modders can give a helmet's glass its own colour and opacity in the garment kit ("Own glass")
- New option under the screen-space outline: Outline brightness, from black to each part's own colour (10% by default, darker than before's 25%).
- Self-outlines (lines over a pawn's own body where an arm or hand is in front) are on by default, and have their own width and brightness ("Self-outline width", thinner than the outside line by default; "Self-outline brightness", 20% by default; "Self-outline close-up width limit", so they stay fine zoomed right in), and no longer blot along an arm or leg that points towards the camera: only parts that really stand out in front get a line, so "Self-outline depth" can be set lower for more detail (it is 3 by default, down from 8)
- Clothes and hair get a line where they end on the skin or on other clothes (necklines, sleeves, a shirt's or jacket's hem over trousers, boot tops), which no self-outline depth could find, as they lie right on it. Options "Lines at clothing edges" and "Lines at hair edges" under the screen-space outline (both on); they take the self-outline's width and brightness
- "First person from the pawn's eyes" is no longer an option: IsoRim's first person always looks out from the pawn's eyes
- Shadows on clothes are a little stronger by default ("Strength on clothes" 50%, was 40%)
- The M3AT button on the bottom bar now always shows, not only when content packs or other races are found, so the content manager and M3AT's options are always a click away. It is half the width of the other buttons, and can still be hidden ("Show M3AT Main Tab", at the top of the options)
- The M3AT window on the bottom bar has the same tabs as the mod options (Options, Content and, with M3AT Apparel, Apparel), so every option can be changed there with the game running behind it; it opens on Options, then on the tab last used. Its "M3AT options" button is gone

### Body
- A slightly shorter neck, with the line from it to the shoulders lower and gentler; collars, necklines, straps, scarves, hoods and capes follow it down
- Bionic and archotech limbs are painted all over instead of carrying a few stickers: bionic ones in blued steel plates with seams, rivets, vents, a lit strip down the outside and a ringed joint with a lens; archotech ones in pale olive plates covered in gold circuitry, with inset panels and a gold ring at the joint, all the way to the fingertips. Where the limb joins the body, a bionic one ends in a bolted steel socket cuff with a cyan glow ring, and an archotech one in a gold rim with gold veins running out over the skin

### Fixes
- A gunner no longer jerks sideways, nor flicks its gun aside, for an instant between shots; it keeps facing its target with the gun up until it has finished firing
- Automatic fire no longer flaps the arms with every shot: the recoil is held through a burst, with a small jolt for each shot
- With Combat Extended, a gun put away for want of ammo is slung onto its holster by hand instead of jumping there
- The parka's cuffs sit a little looser round the wrists and its sleeves follow the arm as the skin does, the cuff staying on the forearm as the hand bends, so the wrist and forearm no longer show through the sleeve as dark jagged notches; its collar turns a little with the head, so it cuts into the jaw less when the head turns
- Skin no longer shows through a shirt in slivers beside the collar under a duster or other coat
- Power armour now fills its wearer out with a broader, heavier frame under it, scaled to suit the new body's broader shoulders (cataphract armour the most, marine and plate armour half as much, recon armour a little).
- Sitting no longer pinches a deep, sharp crease across the front of the hips where the thighs meet the body; the groin bends softly
- The tribal shift no longer folds into an odd crease over the crotch, and its skirt stays over the seat when crouching, kneeling or crawling instead of the legs poking through it
- The burka no longer folds into a crease with dark marks over the hips, and its skirt follows the legs more closely, so the legs stay inside it when walking, sitting and crouching; its head cloth no longer juts out under the chin like a bib, the front tucking in to the chest
- The broadwrap's shawl sits close round the neck under the head cloth, as the hood's does, so it stays on the shoulders when the head turns or nods instead of tilting and folding with it
- The ceremonial hood's mask turns with the head as one piece: its teeth no longer stretch down to the chest when the head turns
- The chest, and the shirts, vests and jackets cut from it, shade smoothly instead of showing a star-shaped crease pattern over the chest and bust; the seat holds a rounder curve
- Another mod's masks (such as Vanilla Armour Expanded's hazmat mask from its IsoRim + M3AT pack) no longer stand in for unrelated headwear: Wolfein's eyepatch and head bandage were drawn as a full masked helmet
- Eyes show through the plate helmet's eye slit instead of the face being left off under it (Vanilla Armour Expanded's plate helmet)
- In the mod options, clicking a button or tick just under a slider no longer moves the slider; sliders sit level with their names
- The chibi size on a pawn's info card no longer overstates it when the mod options shrink the head (it counted the growth that keeps such a pawn's height as extra height); pawns were always drawn at the right height
- A pawn height of 1.30 or 1.55 chosen with a smaller head is now carried across to the new head sizing like any other, if the mod options were opened before a map loaded; until now those pawns came out taller than before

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
