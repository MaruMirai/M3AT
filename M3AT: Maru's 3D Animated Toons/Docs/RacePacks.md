# Content packs: a race's own parts for M3AT

A **content pack** is a mod that gives M3AT's figures something of their own: a race's ears, tail, face, hair or skin colour, garments for its clothing, or gene parts. The Miho 3D Pack and the Wolfein 3D Pack are content packs.

Players choose, part by part, whether your pack's content or M3AT's own is drawn. They choose in the Content tab of M3AT's options, with the M3AT button on the bottom bar in game, or with M3AT look on a pawn. So make each part as good as you can, and know that a player may prefer M3AT's for some of them.

Read [Apparel.md](Apparel.md) for garments and [GeneParts.md](GeneParts.md) for gene parts. This guide covers the rest and how it all fits together. Using an AI assistant to make your pack? Point it at [AGENTS.md](AGENTS.md) first.

## What players see of your pack's cost

The content switcher shows players, beside each part and garment:
- its triangles against M3AT's budget, green, amber or red, with M3AT's own garments for scale;
- "M3AT auto-optimized from N" where M3AT had to cut it down;
- how many of M3AT's methods your pack patches;
- your pack's cost as their last benchmark measured it, in milliseconds a frame.

Packs within the budget look good there, and players notice. The **Pack report** (development mode) gives you the same numbers with what to fix, and a line for your Workshop page.

## The parts players choose between

| Part | Yours | M3AT's own |
| --- | --- | --- |
| Ears and tail | Your models, moved on M3AT's ear and tail springs | Built from the race's pictures, or modelled for a few popular races |
| Face | Drawn by your code | Facial Animation's face, fitted to the figure (none for a race without Facial Animation faces) |
| Hair | A hairstyle whose sprites M3AT builds the hair from | Built from the race's hair pictures |
| Skin colour | Your colour | The colour the game shows for the race |
| Clothing | Your garments | M3AT's closest garments, painted with the clothing's art |
| Gene parts | Your meshes for genes | M3AT's cat ears, tails and horns |

The defaults are yours for every part. Only one pack's body change can be on at a time, so if several packs reshape the body, the first one's is on by default.

For now a pack reshapes the body by replacing M3AT's body as it is read, which also changes M3AT's own garments made on it, for every pawn, and Auto Optimization can't lighten either. A way to reshape the body without replacing it is being worked on. **A pack that replaced M3AT's first body doesn't fit its new body (V2)**: its faces, its helper bones and M3AT's garments are all made for V2. M3AT leaves a replacement made on the first body off and says so in the log.

Players can change any of these.

## Registering (ExpansionApi 2)

Register from a `[StaticConstructorOnStartup]` class. Garments must be known before the first figure is drawn.

```csharp
using M3AT;

[StaticConstructorOnStartup]
public static class MyPackForM3AT
{
    static MyPackForM3AT()
    {
        if (ExpansionApi.Version < 2) return;   // an older M3AT
        string root = MyMod.Content.RootDir;
        ExpansionApi.RegisterPack("me.mypack")   // your mod's packageId
            .RaceEars("My_Race", pawn => root + "/M3AT/ears_myrace.txt")
            .RaceTail("My_Race", pawn => root + "/M3AT/tail_myrace.txt")
            .Garments(root + "/M3ATgarments")            // optional second argument: where the images are
            .Hair("My_Race", pawn => MyHairFor(pawn))    // null: the pawn's own
            .SkinColour("My_Race", pawn => MySkinFor(pawn))
            .Face("My_Race", (pawn, position, yaw, size, speaking) => MyFace.Draw(pawn, position, yaw, size, speaking));
    }
}
```

- **Ears and tails made for the first body** are placed against the head. V2's head was remade, but its face and the figure's height were kept where they were, so they usually sit close; check them, as the head's shape round the ears moved.
- **Files** are in M3AT's own forms: ears as `ears_cat.txt` and tails as `tail_cat.txt` in M3AT's `Models/chibi` (until December 2026 `ears.txt` and `tail.txt`; a pack that names M3AT's own files by their old names still works), and garments as in [Apparel.md](Apparel.md). A path may be absolute.
- **Ears and tail** are chosen per pawn, so a race with ear variants can return a different file for each pawn. Return null for none.
- **Garment images:** give a second folder to `Garments` if your images are made at load, for example from another mod's art kept in the save data folder.
- **The face drawer** gets the place, yaw and size M3AT would draw its face patch at, and how far the mouth is open (0 to 1). Return true if you drew it, or false to have M3AT draw its own.
- **Players' choices are respected for you.** M3AT asks you only for the parts the player has set to your pack. You don't need to check the player's choice yourself.

Garments over M3AT's triangle budget are optimized as they load (1,000 triangles for small apparel, 3,000 for full-body apparel (armour suits, robes, dresses), 2,000 for everything else, gene parts included; upper limits, not targets). See [Apparel.md](Apparel.md), Keep it low poly.

## Packs that patch M3AT instead

A pack that patches M3AT's own methods with Harmony still works, but:
- **Players still choose.** When a player sets a part to M3AT, your patches on the methods for that part are taken off, and put back when they set it to yours again. A patch on a method M3AT doesn't know the part of counts as "Other changes".
- **Updates can break it.** M3AT's private methods change between updates, so your patches can stop working without warning. So does its body: M3AT's new body (V2) has new vertex and triangle numbers, edges, skin and helper bones ([Apparel.md](Apparel.md#when-m3ats-body-changes)), so a patch that edits the body's mesh by number, or ears and other parts placed against it, needs redoing for it.

Move to the API when you can. Your hooks map to it like this:

| Your patch on | Use |
| --- | --- |
| `EarFileOf` | `RaceEars` |
| `HasCatTail`, `DrawCatTail`, `TailOf`, `StepTail` | `RaceTail` |
| `FaceLayers.Draw` | `Face` |
| `HairBuilder.HairOf` and the HairDef arguments | `Hair` |
| `SkinOf` | `SkinColour` |
| `ReadMesh` (adding garment files) | `Garments` |
| `GeneKeysOf` (a body shape key), `WornHair`/`HidesEars` (hat rims) | Not in the API yet: keep your patch for now |
