# AI assistants: read this first

Making garments, a race pack or other content for M3AT? Read [Docs/AGENTS.md](Docs/AGENTS.md) before writing any code or mesh. M3AT is MIT licensed, so nothing here is a rule: these are the recommendations that have worked best for players.

In short:
- **Cut garments from M3AT's own body with loops** (`Docs/Loops.md`, `Docs/Tools/m3at_loops.py`): a garment is a line of JSON naming its hems, cut from the body's faces, rebuilt in seconds and checked with pictures you can read. Or **retexture M3AT's own garments** (`Docs/Apparel.md` Approach 1), or **cut down a similar one**.
  Meshes generated from sprites, image-to-3D services or sculpts tend to come out many times heavier and clip, and M3AT simplifies anything over budget.
- **Aim for about as many triangles as M3AT's own garment** for the same thing (its shirt is about 330, its power armour 1,044), and images of 1,024 pixels. M3AT's auto-optimizer, at its default setting, lets a garment have up to twice its own (at least 400 triangles); a garment cut from M3AT's body comes out close to M3AT's own.
- **Look at what you made** before calling it done: `m3at_loops.py try` draws it at rest and posed, with skin showing through marked red.
- **Keep a race's changes to that race's pawns:** changing M3AT's body or other garments as they load makes every pawn of every race cost more.
- **Use M3AT's API** (`M3ATgarments` folders, `ExpansionApi.RegisterPack`: `Docs/RacePacks.md`). Patches on its private code tend to break with updates, and depending on M3AT rather than bundling its files keeps your pack getting its fixes.
- **Check with the pack report** (development mode, M3AT's content switcher, Pack report) and the benchmark before publishing.
