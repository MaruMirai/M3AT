# Changelog

Kept as work happens, so a release's Workshop change note (`previews/workshop_change_notes/<version>.txt`, BBCode, grouped by heading) can be written from it without digging through the history. Development only; not shipped.

How to keep it:
- Add a line under **Unreleased** in the same change as the work, under the heading that fits (add headings as needed: New, Other races, Other mods, Genes, Apparel, Weapons, Motion, Faces, Hair, Options, Fixes, Performance).
- Write for players: what they will see or notice, in plain words, not class names. Name the mod for compatibility work, and say if an option controls it.
- Work players won't see (tools, scripts, autotests, notes, refactors) goes in `dev_notes/changelog_behind_scenes.md`, not here, briefly, so it is on record without crowding what players see.
- If later work changes or undoes something already listed under Unreleased, edit that line rather than adding a contradicting one. The list is what the next release holds, not a diary.
- Compare with the last release, not with work in between: a player sees only the step from the released mod to the next one. A fault that came and went inside Unreleased (made by new work and fixed before a release, such as masks a new unreleased head poked through) is no fix to players: leave it out, or at most put it in the behind-the-scenes file. Before writing "no longer", "now" or "fixed", check the released version had the problem (the last release's git tag, e.g. `v0.4.3`).
- At a release, rename **Unreleased** to the version and date and start a new empty **Unreleased** above it.
- Each line carries its date (`2026-11-30`) at the end, so it is clear what is recent.
- Keep it short: a line is one or two sentences saying what a player sees, not how it was done or every case it covers. Add to the existing line on the same thing (a feature, a mod, a garment) rather than starting another. Fold small fixes into a line that already covers them.
- **Highlights** at the top holds the handful of changes most players will notice, each starting in bold; everything else goes under its heading below.

## Unreleased

### Highlights
- **A new body for every chibi.** Elbows and knees fold with a crease instead of pinching, shoulders lift and roll as the arm rises, wrists twist without collapsing, and the hips are rounder. Clothes that follow the skin are cut again for it. Other mods' garments made for the old body are fitted as they load, though some may show skin at the edges until their makers update them (2026-12-04)
- **A new head**: smoother, with a rounder face, a smaller nose and a fuller chin. Expressions, flat beards and the chibi's size stay as they were; hair rebuilds to fit (2026-12-05)
- **Motion-captured melee.** Every melee weapon swings a captured blow (one-handed from over the shoulder, two-handed from a raised guard) that lands the moment the hit does. Bare hands punch again, gun-clubbers keep a fighting stance, and the game's lurch toward the target becomes a lunge into the blow, the front foot stepping in. Two-handed weapons are held with the right hand above the left, the spear thrusts instead of swinging, and rifles and other long guns club with a captured butt stroke, brought up across the chest and driven out at the head (2026-12-06)
- **M3AT Clothing Pack**, an optional companion mod: the clothes M3AT has models for but the base game lacks become real apparel to make and wear: skirts and dresses in five lengths, crop top, tank top (left out with UnderWhere, which has its own), short shorts, leotard, tights, stockings, socks, shoes, boots, sandals, gloves, glasses, goggles, hairband, ribbon, maid headdress, scarf and gorget, with Combat Extended and Life Lessons support
- **Other mods' gene parts in 3D.** Ears, tails, horns and wings are drawn as M3AT's own models when their names say what animal they are (fox, rabbit, cat, deer, dragon, devil, angel, bat and more; option "Match gene parts to models by name"). The rest are built from their pictures, now sized evenly to the body. Every ear, tail and horn in AFU Cosmetic Gene Expanded has a model (2026-12-04)
- **Wounds you can see**: injuries drawn bigger, burns that look like burns, wounds on far more clothes, blood soaking through whatever is worn over them, and wounds fading round the body's curves rather than ending in a straight line

### Motion
- Bodies lie in one of eight poses instead of all the same (on the back, curled on the side or face down, each to either side), with the limbs let down onto the ground. Bodies a map starts with get them too, and with ragdolls off a pawn falls in a way that ends in its own pose and goes slack into it (2026-12-06)
- Men hold their arms closer to the body when standing, walking and running; everyone else's arms are a little less splayed (2026-12-05)
- Arms stay within what a real arm can do: no sideways elbows, wrung forearms or hunched shoulders (2026-12-04)
- Kneeling to work at the ground (building, smoothing floors, foraging, tending a Gauranlen tree) sits up straighter instead of folding over the knees (2026-12-05)
- Sitting: hands rest on the thighs, and some pawns sit with their arms folded (2026-12-04)
- Tools lie in curled fingers, and the left hand stays on an axe or pick through the whole swing (2026-12-04)
- Reading: hands no longer pass through the book, and the right hand turns the pages. Shared reading (Romance on the Rim) turns to show the book (2026-12-04)
- Climbing out of a pool no longer bends the knees backwards (2026-12-04)

### Weapons
- Hands rest on their weapons: the palm against the haft, hilt or grip at the right depth, instead of floating beside it or sinking through. With a weapon drawn as its 3D model it stays where the stance holds it and both hands come to it: a gun's grip sits between the thumb and first finger (the thumbs open a little to make room), the other hand lies flat under the gun, the fingers curl round as far as the weapon's width allows, and the elbows hang down and a little out however far the hands reach; a hand that can't reach brings the gun across to it but never pushes the stock back into the shoulder (option "Hands meet 3D weapon models") (2026-12-06)
- Weapon grip tool: for a gun drawn as its 3D model, the other hand can lie flat under it, hold a foregrip or magazine (in front of it at rest, from the side when aiming) or keep the stance's hold (2026-12-06)
- Rifles and similar guns are aimed with the trigger elbow tucked down instead of stuck out at shoulder height (2026-12-06)
- Weapons, other mods' too, are held by the same part at any weapon size, pawn size or body: the grip stays in the fist and a two-handed weapon's second hand stays on its handguard or hilt, and many guns whose second hand used to drift off them (heavy SMG, chain shotgun, LMG, beam repeater, charge rifle, incinerator, pistols' cupping hand and more) now hold on (2026-12-06)
- Other mods' rocket launchers and heavy guns are carried on the shoulder or from the hip like the game's own, with their own size sliders; launchers start at 100% (2026-12-05)
- Weapon grip tool: "Animate as another weapon type..." lets a modded weapon held the wrong way borrow another sort's animations (2026-12-01)
- Wind-ups and throws no longer bend the wrist back impossibly, and a gun blow down at someone on the ground no longer goes through the chibi's own head (2026-12-04)
- Hauled guns and long things are held in the hands, not floating in front (2026-12-01)
- Other mods' grenades kept in a category of their own (Wolfein's frag and gas grenades) are drawn as IsoRim's 3D grenade, or its molotov for fire grenades, and held and thrown like the game's frag grenade, instead of showing as a flat picture (2026-12-06)

### Apparel
- Most clothes have new hand-drawn-style textures: seams where real ones run, hems, cuffs and bands at every opening, a weave or knit, and pockets, plackets, buttons, zips, lacing and trims drawn on. Shirts, jackets, coats, robes, dresses, skirts, trousers, underwear, hosiery, footwear, gloves, vests, the vacsuit, the cape and most hats and helmets; the collar shirt and jacket have a shallower V at the neck. Plate armour (its pauldrons, knee cops and riveted skirt kept) and Combat Extended's plate helmet are redrawn the same way; flak pants get bellows pockets, strapped knee pads and creases. The foil helmet and the war mask keep their old look (2026-12-06)
- Cloth has a more natural fabric texture close up: jeans, jackets and work vests a broken diagonal twill, shirts, tops, dresses and underwear a fine knit grain, skirts, coats and robes a slightly coarser weave (2026-12-06)
- Shoulders keep their round when the arm hangs down, front and back, and sleeved clothes follow it (2026-12-06)
- 2026-12-05: 27 hats, masks, crowns, hoods, straps and other worn gear have new hand-drawn-style textures, with stitching, weaves, engraving and set stones in place of flat colour.
- The parka is remade as a quilted puffer, gently fitted at the waist and shoulders, with a new painted look (2026-12-05)
- The loincloth is remade: no skin showing through the back when sitting, cleaner flaps (2026-12-05)
- Duster and lab coat hang open right up to the collar; long coats and robes lose the spiky lumps at the hips (2026-12-05)
- Hems, necklines and armholes stay on the skin as joints bend, other mods' garments included (2026-12-02)
- Smaller fixes: tops no longer poke through the broadwrap when aiming, hoods no longer push backpacks off the back, Locust armour's boot booster stays on its leg, and clothing with invisible art is no longer drawn as something else (2026-12-05)
- M3AT Clothing Pack: choose which items are in the game, one by one or a group at a time, on its tab of M3AT's options (footwear starts off, as Boots and Stuff has more of it). The game only rarely puts them on the people it makes, and sliders on the same tab set how often, for the whole pack, each group and each item (at once, no restart); and in portraits and the flat view the crop top, leotard and dresses show as a shirt

### Other races and mods
- Maru Race (no relation) supported: 3D cat ears and a curled snow-leopard tail, its body markings and hair colours, closer clothing matches and its innerwear, eyes that glow on "Commence Hunt", and tail-biting when bored or cold (2026-11-30)
- Ascension or Fall: halos glow above the head as in 2D; other mods' glowing overlays on people show too (2026-12-02)
- ISORIM Imported Anomaly Models: ghouls and shamblers are M3AT chibis again, with a Content tab choice to use that mod's instead (2026-12-03)
- Wanted: A facial anim. Extension: stubble and moustache move with the mouth (2026-11-30)
- Cat ears remodelled and Kiiro's ears reshaped (2026-11-30)

### Faces and hair
- Pigtails, ponytails and twin tails at the sides of the head are separate tails instead of one wide mushroom of hair (2026-12-03)
- Flat beards fade out under the chin instead of smearing across it (2026-12-03)

### Head size and age
- A smaller head setting no longer makes pawns shorter (2026-12-01)
- Children keep a child's proportions and head size for their age, and look more distinct from adults (2026-12-03)

### Options
- Japanese translation of the mod options, the content manager, the clothing, grip and face tools, and the freecam keys (2026-12-06)
- The Other mods list no longer counts a mod's clothing as "Custom models" when M3AT only matches it automatically (Wolfein race), no longer splits "Automatched (tuned)" from "Automatched", and its rows are shorter. 2026-12-06
- Auto Optimization levels are now Lower poly and Higher poly, and About poly counts sits beside that option in the content window. 2026-12-06
- Content menu: an Items button lists a mod's gene parts and clothes one by one, to switch parts off or pick what each garment is drawn as. Support is shown as counts by kind, in plainer words (2026-12-04)
- Content packs, item by item: each clothing item and each of the pack's own ears, tails and gene parts has a Pack / M3AT choice of its own, as the pack's rows do, and armour and helmets have their own Items list. The Items buttons sit in a column of their own at the left of the table. Races whose ears and tails M3AT draws with its own models (cat-like races, Wolfein) now get a gene parts list too, so each can be turned off (2026-12-06)
- An "M3AT options" button in the content manager, and the M3AT look button on every person when the tools toggle is on (2026-12-03)
- New option under Advanced: the elbow and shoulder detail fades out on pawns far from the camera (only when zoomed well out by default) (2026-12-07)
- "Shoes when dressed" is now "Draw fake shoes when dressed", and says they are only drawn, give nothing, and make way for any real footwear worn

## Released

Earlier versions' notes, as published, are in `previews/workshop_change_notes/` (0.2.0 to 0.4.3).
