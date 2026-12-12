using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using IsoRim;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // A race's own parts on the chibi (the raceParts mod option): every Humanoid Alien Races body add-on the game draws on
    // the pawn (ears, tails, horns, wings, ...) built in 3D from its pictures (AddonBuilder.cs), as hair is built from its
    // sprites, so a race with no models of its own still has its look. Read from the game's own render tree, as IsoRim's
    // addon cards are (AlienCards.cs there): each add-on node's picture, mesh and matrix against the race's head or body
    // node, per facing, with HAR's offsets, sizes, mirroring and its own hiding (CanDrawNow: a hat over the ears) all in
    // them. Left out: the hair add-ons (AddonHair.cs builds them into the hair), a cat-like race's ears and tail (the
    // chibi's own, CatEars.cs, CatTail.cs), and an add-on that lies on the head or body in every picture it has, as face
    // markings do, which a hull would stand out of the face as a lump. Looked at again every AddonLook ticks or when what
    // is worn changes. The chibi's own ears are taken off (No_Human_Ears) for a race with ears among them.
    // Other mods' gene parts (BuiltGene: AFU Cosmetic Gene Expanded's ears and tails) are built the same way, on humans too.
    public static partial class WalkFigures
    {
        private const int AddonLook = 600;           // ticks between looks at a pawn's add-ons
        private const float AddonDecalShare = 0.85f; // of an add-on's pixels on the head (body) in every picture: a marking, left out

        private sealed class RaceParts
        {
            public int tick;
            public int worn;
            public int version;   // AddOns.Version they were gathered for (a content pack's source changed: gathered again)
            public readonly List<SkinnedFigure.AddonSource> sources = new List<SkinnedFigure.AddonSource>();
            public readonly List<Color> tints = new List<Color>();
            public readonly List<bool> tails = new List<bool>();   // a body part below the waist the armour option hides, as the cat tail
            public bool ears;
            public string modelEars, modelTail;   // the race's own model ears and tail drawn in place of those add-ons (PartUsers.Races), null for none
            public Color earTint, tailTint;       // in the add-on's colour times its art's
            public readonly float[] earLean = new float[2];   // degrees each model ear rests leaned out, by its add-on's picture (EarLeanOf)
            public bool wingL, wingR;             // a winged race's model wings (PartUsers.Races' wings), by its wing parts
            public string geneWings;              // a gene's wings drawn as M3AT's wing models (GeneMatcher.WingsOf: <name>_L.txt, _R.txt), null for none
            public Color wingTint;
            public List<string> offList;          // the player's list of parts turned off, and its length, they were gathered for (BuiltPartsOff.cs)
            public int offCount;
            public readonly List<string> offered = new List<string>();   // the keys of the parts built for the pawn, those turned off too
        }

        private static readonly Dictionary<int, RaceParts> raceParts = new Dictionary<int, RaceParts>();
        private static bool racePartsFailed;

        private delegate void AdjustParmsCall(PawnRenderTree tree, ref PawnDrawParms parms);
        private static AdjustParmsCall adjustParms;
        private static bool adjustLooked;
        private static FieldInfo addonField;

        internal static bool RacePartsOn
        {
            get { return SettingsMod.Settings == null || SettingsMod.Settings.raceParts; }
        }

        // Another mod's gene with parts of its own in the render tree (its renderNodeProperties: AFU Cosmetic Gene
        // Expanded's ears, tails and horns, through Better Gene Graphics Framework's nodes), built from its pictures as a
        // race's add-ons are, on any pawn, humans too. Not an official gene: M3AT draws the vanilla parts itself (CatEars.cs,
        // CatTail.cs, Horns.cs, the gene keys) and leaves out the rest, as before. Nor one TunedGenes.cs draws as M3AT's own.
        private static readonly Dictionary<GeneDef, bool> builtGenes = new Dictionary<GeneDef, bool>();
        private static int anyBuiltGenes = -1;   // whether any loaded gene is one (-1: not looked yet)

        internal static bool BuiltGene(GeneDef d)
        {
            if (d == null)
            {
                return false;
            }
            bool built;
            if (!builtGenes.TryGetValue(d, out built))
            {
                built = d.renderNodeProperties != null && d.renderNodeProperties.Count > 0 && d.modContentPack != null
                    && !d.modContentPack.IsOfficialMod && !PartUsers.ModGenes.ContainsKey(d.defName);
                builtGenes[d] = built;
            }
            return built;
        }

        // Every loaded gene that is one, by mod (for the content switcher's notes).
        internal static List<GeneDef> BuiltGenesOf(ModContentPack mod)
        {
            return DefDatabase<GeneDef>.AllDefsListForReading.Where(d => d.modContentPack == mod && BuiltGene(d)).ToList();
        }

        internal static IEnumerable<ModContentPack> ModsWithBuiltGenes()
        {
            return DefDatabase<GeneDef>.AllDefsListForReading.Where(BuiltGene).Select(d => d.modContentPack).Distinct();
        }

        // True if the pawn has an active gene whose parts are built (BuiltGene).
        private static bool HasBuiltGenes(Pawn pawn)
        {
            if (anyBuiltGenes < 0)
            {
                anyBuiltGenes = DefDatabase<GeneDef>.AllDefsListForReading.Any(BuiltGene) ? 1 : 0;
            }
            if (anyBuiltGenes == 0 || pawn.genes == null)
            {
                return false;
            }
            List<Gene> genes = pawn.genes.GenesListForReading;
            for (int i = 0; i < genes.Count; i++)
            {
                if (genes[i].Active && BuiltGene(genes[i].def))
                {
                    return true;
                }
            }
            return false;
        }

        // Another mod's own part of the render tree that is neither a race's add-on nor a gene's: a node of the mod's own
        // class (Ascension or Fall's halos, Workshop 3730650298, added to every halo bearer's head in code), or a node of a
        // mod's hediff (its renderNodeProperties). Gathered with the race parts, but only a glowing one (a halo, an aura) is
        // drawn, as a glow card (AddonGlowOf); anything solid is left out, as an implant or a wound's picture built into a
        // lump would stand off the chibi wrongly. Not Facial Animation's nodes (the face draws them), nor HAR's (BodyAddon).
        private static bool ForeignNode(PawnRenderNode n)
        {
            if (n.gene != null || n.apparel != null)
            {
                return false;
            }
            if (n.hediff != null)
            {
                return n.hediff.def != null && n.hediff.def.modContentPack != null && !n.hediff.def.modContentPack.IsOfficialMod;
            }
            Assembly a = n.GetType().Assembly;
            if (a == typeof(PawnRenderNode).Assembly || a == typeof(WalkFigures).Assembly || a == typeof(Api).Assembly)
            {
                return false;
            }
            string type = n.GetType().FullName ?? "";
            return !type.StartsWith("FacialAnimation", StringComparison.Ordinal) && !type.StartsWith("AlienRace", StringComparison.Ordinal);
        }

        private static readonly Dictionary<int, int> foreignLooked = new Dictionary<int, int>();   // pawn → tick looked, negated (less one) if it has none

        // True if a human's render tree has another mod's node (ForeignNode), looked at every AddonLook ticks: humans are
        // otherwise kept out of the race parts.
        private static bool HasForeignNodes(Pawn pawn)
        {
            int now = Find.TickManager != null ? Find.TickManager.TicksGame : 0;
            int seen;
            if (foreignLooked.TryGetValue(pawn.thingIDNumber, out seen))
            {
                int at = seen >= 0 ? seen : -seen - 1;
                if (now - at < AddonLook && now >= at)
                {
                    return seen >= 0;
                }
            }
            if (foreignLooked.Count > 1024)
            {
                foreignLooked.Clear();
            }
            PawnRenderTree tree = pawn.Drawer != null && pawn.Drawer.renderer != null ? pawn.Drawer.renderer.renderTree : null;
            bool has = tree != null && tree.rootNode != null && AnyForeign(tree.rootNode);
            foreignLooked[pawn.thingIDNumber] = has ? now : -now - 1;
            return has;
        }

        private static bool AnyForeign(PawnRenderNode n)
        {
            if (ForeignNode(n))
            {
                return true;
            }
            if (n.children != null)
            {
                for (int i = 0; i < n.children.Length; i++)
                {
                    if (n.children[i] != null && AnyForeign(n.children[i]))
                    {
                        return true;
                    }
                }
            }
            return false;
        }

        // True if the pawn's race parts (as last looked at) have ears, so the chibi's own are taken off.
        private static bool HasRaceEars(Pawn pawn)
        {
            RaceParts r;
            return raceParts.TryGetValue(pawn.thingIDNumber, out r) && ((RacePartsOn && r.ears) || (RaceModelsOn && r.modelEars != null));
        }

        // For the autotest: the race parts as last looked at, by name, "" for none.
        internal static string RacePartNames(Pawn pawn)
        {
            RaceParts r;
            if (!raceParts.TryGetValue(pawn.thingIDNumber, out r))
            {
                return "";
            }
            List<string> names = new List<string>();
            foreach (SkinnedFigure.AddonSource s in r.sources)
            {
                SkinnedFigure.Piece built = s.glow != null ? null : skin.AddonPiece(s);
                System.Text.StringBuilder boxes = new System.Text.StringBuilder();
                for (int f = 0; f < 4; f++)
                {
                    Vector4 b = s.reference[f];
                    boxes.Append(" f").Append(f).Append(s.px[f] == null ? " -" : " ref " + b.x.ToString("0.00") + ".." + b.y.ToString("0.00") + " x " + b.z.ToString("0.00") + ".." + b.w.ToString("0.00")
                        + " uv " + string.Join(",", Array.ConvertAll(s.toUv[f], a => a.ToString("0.00"))));
                }
                names.Add(s.name.Substring(s.name.IndexOf('/') + 1) + (s.onHead ? " (head" : " (body") + (s.glow != null ? ", a glow card" + GlowNote(s) : built != null ? ", " + built.tris.Length / 3 + " triangles" : ", nothing built") + boxes + ")");
            }
            if (r.geneWings != null)
            {
                names.Add(r.geneWings + " wing models (a gene's, matched by name)");
            }
            return string.Join(", ", names);
        }

        private static string GlowNote(SkinnedFigure.AddonSource s)
        {
            SkinnedFigure.AddonGlow g = skin.AddonGlowOf(s);
            return g == null ? " (unplaced)" : " at " + g.middle.ToString("F2") + " size " + g.size.ToString("F2") + (s.floats ? " floating" : "");
        }

        // For the autotest: each race part's picture atlas (north, east, south, west) written into folder.
        internal static void SaveRaceParts(Pawn pawn, string folder, string prefix)
        {
            RaceParts r;
            if (!raceParts.TryGetValue(pawn.thingIDNumber, out r))
            {
                return;
            }
            foreach (SkinnedFigure.AddonSource s in r.sources)
            {
                SkinnedFigure.Piece built = s.glow != null ? null : skin.AddonPiece(s);
                if (built != null && built.texture != null)
                {
                    System.IO.File.WriteAllBytes(System.IO.Path.Combine(folder, prefix + "_" + GenText.SanitizeFilename(s.name.Replace('/', '_')) + ".png"), built.texture.EncodeToPNG());
                }
            }
        }

        private static RaceParts RacePartsOf(Pawn pawn, int worn)
        {
            RaceParts r;
            int now = Find.TickManager != null ? Find.TickManager.TicksGame : 0;
            if (raceParts.TryGetValue(pawn.thingIDNumber, out r) && r.worn == worn && r.version == AddOns.Version && now - r.tick < AddonLook && now >= r.tick
                && !BuiltPartsOffChanged(r.offList, r.offCount))
            {
                return r;
            }
            r = new RaceParts { tick = now, worn = worn, version = AddOns.Version };
            BuiltPartsOffNow(out r.offList, out r.offCount);
            if (raceParts.Count > 512)
            {
                raceParts.Clear();
            }
            raceParts[pawn.thingIDNumber] = r;
            try
            {
                Gather(pawn, r);
            }
            catch (Exception e)
            {
                racePartsFailed = true;
                Log.Warning(Tag + "couldn't read the race parts of " + pawn.def.defName + " from the game, so race parts are left off: " + e.Message);
            }
            return r;
        }

        private static void Gather(Pawn pawn, RaceParts r)
        {
            PawnRenderTree tree = pawn.Drawer != null && pawn.Drawer.renderer != null ? pawn.Drawer.renderer.renderTree : null;
            if (tree == null)
            {
                return;
            }
            if (!tree.Resolved)
            {
                tree.EnsureInitialized(PawnRenderFlags.Clothes | PawnRenderFlags.Headgear);
            }
            if (tree.rootNode == null)
            {
                return;
            }
            PartUsers.RaceModel winged;
            if (RaceModelsOn && PartUsers.Races.TryGetValue(pawn.def.defName, out winged) && winged.wings != null && skin.HasModelTail(winged.wings[0]) && skin.HasModelTail(winged.wings[1]))
            {
                WingsOf(pawn, tree, out r.wingL, out r.wingR, out r.wingTint);
            }
            List<PawnRenderNode> nodes = new List<PawnRenderNode>();
            Walk(tree.rootNode, nodes);
            if (nodes.Count == 0)
            {
                return;
            }
            PawnRenderNode headNode, bodyNode;
            tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.Head, out headNode);
            tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.Body, out bodyNode);
            SkinnedFigure.AddonSource[] made = new SkinnedFigure.AddonSource[nodes.Count];
            Color[] colours = new Color[nodes.Count];
            bool[] onHead = new bool[nodes.Count];
            string[] skip = new string[nodes.Count];
            bool[] hairAddon = new bool[nodes.Count];
            bool[] headAddon = new bool[nodes.Count];   // the race's head drawn as an add-on (Maru's): read for the head's box, never built
            string[] model = new string[nodes.Count];
            bool[] modelIsEars = new bool[nodes.Count];
            bool[] foreign = new bool[nodes.Count];   // another mod's node (ForeignNode): kept only if it glows
            string[] partKey = new string[nodes.Count];   // what the player turns it off by (BuiltPartsOff.cs)
            bool[] ownModel = new bool[nodes.Count];   // a cat-like race's ears or tail, drawn as the chibi's own: listed in M3AT look
            string[] geneWing = new string[nodes.Count];   // a gene's wings, matched by name: drawn as the wing models, not built
            // Ears or a tail the pawn has already, from its genes or a content pack (its ears and tail for the race, by
            // ExpansionApi or its patches on EarFileOf and HasCatTail): the race's ear and tail add-ons are left out, so
            // they aren't drawn twice.
            bool earsElsewhere = EarFileOf(pawn) != null, tailElsewhere = HasCatTail(pawn);
            for (int i = 0; i < nodes.Count; i++)
            {
                PawnRenderNode n = nodes[i];
                onHead[i] = headNode != null && Under(n, headNode);
                foreign[i] = ForeignNode(n);
                GeneDef fromGene = n.gene != null ? n.gene.def : null;   // a gene's part (BuiltGene), not a HAR add-on
                object addon = fromGene == null ? AddonOf(n) : null;
                Graphic g = n.PrimaryGraphic;
                string path = g != null ? g.path : n.Props != null ? n.Props.texPath : null;
                List<string> named = path != null ? HairBuilder.AddonWords(System.IO.Path.GetFileName(path)) : new List<string>();
                partKey[i] = fromGene != null ? KnowBuiltGenePart(fromGene) : KnowBuiltAddonPart(pawn.def, HairBuilder.AddonPathOf(addon) ?? path);
                // An ear or tail by its file's name, or for a gene also by the exclusion tags the vanilla ear and tail genes
                // share (Ears, Tail), which a mod's ear and tail genes carry so they can't be had with them.
                // (Maru's MRTailbitU/D, its tail curled to the mouth while it bites it, count as its tail: TailHug.cs)
                bool isTail = named.Contains("tail") || named.Contains("tails") || named.Contains("tailbit") || (fromGene != null && !onHead[i] && fromGene.exclusionTags != null && fromGene.exclusionTags.Contains("Tail"));
                bool isEar = named.Contains("ear") || named.Contains("ears") || (fromGene != null && onHead[i] && fromGene.exclusionTags != null && fromGene.exclusionTags.Contains("Ears"));
                if (fromGene == null && ((addon != null && HairBuilder.HairAddon(addon)) || HairBuilder.HairGraphic(pawn.def, path)))
                {
                    skip[i] = "hair";   // unless it is small (below), which the hair leaves out: a tuft (an ahoge) is built as a part
                    hairAddon[i] = true;
                }
                else if (fromGene == null && onHead[i] && addon != null && HairBuilder.HeadAddon(addon))
                {
                    skip[i] = "the race's head";   // the chibi's head is its head
                    headAddon[i] = true;
                }
                else if (path != null)
                {
                    foreach (string w in new[] { "ear", "tail" })
                    {
                        bool part = w == "ear" ? isEar : isTail;
                        if (part && fromGene == null && HairBuilder.CatLikeAddon(pawn.def, w))
                        {
                            skip[i] = "the chibi's own " + w;
                            ownModel[i] = true;
                        }
                        else if (part && (w == "ear" ? earsElsewhere : tailElsewhere))
                        {
                            skip[i] = w + " from genes or a content pack";
                        }
                    }
                }
                if (skip[i] == null && path != null && fromGene == null && onHead[i] && named.Exists(w => w.EndsWith("eye", StringComparison.Ordinal) || w.EndsWith("eyes", StringComparison.Ordinal)))
                {
                    skip[i] = "eyes, which the face draws";   // (Maru's hunt glints, Female_MReye: an eye glow, EyeGlow.cs)
                }
                if (skip[i] == null && path != null && fromGene == null
                    && (path.IndexOf("apparel", StringComparison.OrdinalIgnoreCase) >= 0 || path.IndexOf("helmet", StringComparison.OrdinalIgnoreCase) >= 0))
                {
                    // A garment drawn as an add-on (Maru's vacsuit helmet, MR_SpaceheadA, shown while its apparel is worn):
                    // the apparel is drawn as a garment, so its picture is not built as a part of the body as well.
                    skip[i] = "apparel, drawn as a garment";
                }
                if (skip[i] == null && path != null && fromGene == null && !foreign[i])
                {
                    model[i] = ModelFileFor(pawn.def, System.IO.Path.GetFileName(path), out modelIsEars[i]);   // its pictures still read, for its colour
                }
                geneWing[i] = fromGene != null && skip[i] == null ? GeneMatcher.WingsOf(fromGene, n.Props) : null;
                if (geneWing[i] != null && !(skin.HasModelTail(geneWing[i] + "_L.txt") && skin.HasModelTail(geneWing[i] + "_R.txt")))
                {
                    geneWing[i] = null;   // the models didn't load: built from its pictures
                }
                bool thin = isEar || named.Exists(w => w == "wing" || w == "wings" || w == "fin" || w == "fins" || w == "feather" || w == "feathers");
                made[i] = new SkinnedFigure.AddonSource { onHead = onHead[i], thin = thin, tail = isTail, ear = isEar, name = pawn.def.defName + "/" + (path != null ? System.IO.Path.GetFileName(path) : "addon" + i) };
            }
            for (int f = 0; f < 4; f++)
            {
                PawnDrawParms parms = StandingParms(pawn, tree, f);
                Matrix4x4 headM = Matrix4x4.identity, bodyM = Matrix4x4.identity;
                bool haveHead = headNode != null && tree.TryGetMatrix(headNode, parms, out headM);
                bool haveBody = bodyNode != null && tree.TryGetMatrix(bodyNode, parms, out bodyM);
                Vector4 headBox = haveHead ? ReferenceBox(pawn, headNode, parms, f, true) : default(Vector4);
                Vector4 bodyBox = haveBody ? ReferenceBox(pawn, bodyNode, parms, f, false) : default(Vector4);
                for (int i = 0; i < nodes.Count; i++)
                {
                    PawnRenderNode n = nodes[i];
                    if ((skip[i] != null && !hairAddon[i] && !headAddon[i]) || (onHead[i] && !haveHead) || (!onHead[i] && !haveBody) || !n.Worker.CanDrawNow(n, parms))
                    {
                        continue;
                    }
                    Material mat = n.Worker.GetFinalizedMaterial(n, parms);
                    Mesh mesh = n.GetMesh(parms);
                    Matrix4x4 nm;
                    if (mat == null || mat.mainTexture == null || mesh == null || !tree.TryGetMatrix(n, parms, out nm))
                    {
                        continue;
                    }
                    float[] toUv = UvMap(mesh, (onHead[i] ? headM : bodyM).inverse * nm);
                    Color32[] px = toUv != null ? PixelsOf(mat.mainTexture) : null;
                    if (px == null)
                    {
                        continue;
                    }
                    made[i].px[f] = px;
                    string shader = mat.shader != null ? mat.shader.name : "";
                    if (shader.IndexOf("Glow", StringComparison.OrdinalIgnoreCase) >= 0 || shader.IndexOf("Mote", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        if (f == 2 || made[i].glow == null)
                        {
                            made[i].glow = mat;   // a glow (a halo): drawn as a glow card of its own material
                        }
                    }
                    made[i].toUv[f] = toUv;
                    if (f == 2 || colours[i].a == 0f)
                    {
                        colours[i] = mat.color;
                    }
                }
                // A race whose head node and head type both draw nothing (Maru Race: its head types' art is an invisible
                // picture, the head itself an add-on) takes the head's box from its head add-on, the largest if there are
                // several (HAR makes every add-on's graphic, a ghoul's or a blank one among them). Without it every head
                // part (Maru's ears) was built against no head and came out as nothing.
                if (haveHead && headBox.y <= headBox.x)
                {
                    float most = 0f;
                    for (int i = 0; i < nodes.Count; i++)
                    {
                        if (headAddon[i] && made[i].px[f] != null)
                        {
                            Vector4 b = BoxOn(made[i].px[f], made[i].toUv[f]);
                            float area = (b.y - b.x) * (b.w - b.z);
                            if (area > most)
                            {
                                most = area;
                                headBox = b;
                            }
                        }
                    }
                }
                // Else (Maru with its Facial Animation patch, which blanks the head add-on too) Facial Animation's head.
                if (haveHead && headBox.y <= headBox.x)
                {
                    Color32[] faPx;
                    float[] faMap;
                    if (FaHeadPicture(tree, headNode, headM, parms, out faPx, out faMap))
                    {
                        headBox = BoxOn(faPx, faMap);
                    }
                }
                for (int i = 0; i < nodes.Count; i++)
                {
                    made[i].reference[f] = onHead[i] ? headBox : bodyBox;
                }
            }
            for (int i = 0; i < nodes.Count; i++)
            {
                SkinnedFigure.AddonSource s = made[i];
                if (hairAddon[i] && SmallTuft(s))
                {
                    skip[i] = null;
                }
                if (foreign[i] && s.glow == null)
                {
                    skip[i] = "another mod's part that doesn't glow";
                }
                if (ownModel[i] && partKey[i] != null && !r.offered.Contains(partKey[i]))
                {
                    r.offered.Add(partKey[i]);   // turned off by RaceEars and HasCatTail (OwnRacePartOff)
                }
                s.floats = foreign[i];
                if (skip[i] != null || (s.px[0] == null && s.px[1] == null && s.px[2] == null && s.px[3] == null))
                {
                    continue;
                }
                if (geneWing[i] != null)
                {
                    // In the gene's colour times its art's, most of the way to white for feathers, as the race wings' art
                    // (WingsOf: the shading lines take the art's mean down to a mid grey); a third of the way for membrane
                    // wings, whose grey and black art came out a washed-out beige at 0.7.
                    if (partKey[i] != null && !r.offered.Contains(partKey[i]))
                    {
                        r.offered.Add(partKey[i]);
                    }
                    if (partKey[i] == null || !BuiltPartOff(partKey[i]))
                    {
                        r.geneWings = geneWing[i];
                        r.wingL = r.wingR = true;
                        r.wingTint = colours[i] * Color.Lerp(SkinnedFigure.AddonMean(s), Color.white, geneWing[i] == GeneMatcher.FeatherWings ? 0.7f : 0.3f);
                    }
                    continue;
                }
                if (model[i] != null)
                {
                    // M3AT's model of the race's part (Custom models in the Items list): it too can be turned off.
                    if (partKey[i] != null && !r.offered.Contains(partKey[i]))
                    {
                        r.offered.Add(partKey[i]);
                    }
                    if (partKey[i] != null && BuiltPartOff(partKey[i]))
                    {
                        continue;
                    }
                    Color tint = colours[i] * SkinnedFigure.AddonMean(s);
                    if (modelIsEars[i])
                    {
                        r.modelEars = model[i];
                        r.earTint = tint;
                        PartUsers.RaceModel lean;
                        if (PartUsers.Races.TryGetValue(pawn.def.defName, out lean))
                        {
                            int side;
                            float by = EarLeanOf(lean, s, out side);
                            r.earLean[side] = Mathf.Max(r.earLean[side], by);   // (each ear its own add-on: Miho's EarLeft, EarRight)
                        }
                    }
                    else
                    {
                        r.modelTail = model[i];
                        r.tailTint = tint;
                    }
                    continue;
                }
                if (s.glow == null && Marking(pawn, s, onHead[i] ? headNode : bodyNode, tree))
                {
                    if (!foreign[i])
                    {
                        NotePartOutcome(partKey[i], false);   // for the content views' counts (PartOutcomes.cs)
                    }
                    continue;
                }
                if (!foreign[i])
                {
                    NotePartOutcome(partKey[i], true);
                }
                // A part the player turned off (the content view's Autogenerated gene parts) is listed for M3AT look and
                // left out. Another mod's glow (a halo) isn't one of them.
                if (!foreign[i] && partKey[i] != null)
                {
                    if (!r.offered.Contains(partKey[i]))
                    {
                        r.offered.Add(partKey[i]);
                    }
                    if (BuiltPartOff(partKey[i]))
                    {
                        continue;
                    }
                }
                System.Text.StringBuilder key = new System.Text.StringBuilder(s.name).Append(s.onHead ? "|h" : "|b");
                for (int f = 0; f < 4; f++)
                {
                    if (s.px[f] == null)
                    {
                        key.Append("|-");
                        continue;
                    }
                    key.Append('|').Append(Hash(s.px[f]));
                    foreach (float a in s.toUv[f])
                    {
                        key.Append(',').Append(a.ToString("0.###"));
                    }
                    Vector4 b = s.reference[f];
                    key.Append(';').Append(b.x.ToString("0.###")).Append(',').Append(b.y.ToString("0.###")).Append(',').Append(b.z.ToString("0.###")).Append(',').Append(b.w.ToString("0.###"));
                }
                s.key = key.ToString();
                r.sources.Add(s);
                r.tints.Add(colours[i]);
                r.tails.Add(!s.onHead && s.tail);
                r.ears |= s.onHead && s.ear;
            }
        }

        private const float TuftShare = 0.15f;   // AddonHair's AddonLeast: a hair add-on under this of the head's area in front is a tuft

        // A hair add-on the hair leaves out as too small (AddonHair.cs), by its front picture against the head's box there
        // (about three quarters of which the head fills).
        private static bool SmallTuft(SkinnedFigure.AddonSource s)
        {
            int f = s.px[2] != null ? 2 : 0;
            Vector4 box = s.reference[f];
            if (s.px[f] == null || box.y <= box.x)
            {
                return false;
            }
            float[] a = s.toUv[f];
            float pixelArea = 1f / (SkinnedFigure.AddonTexSize * SkinnedFigure.AddonTexSize * Mathf.Abs(a[1] * a[5] - a[2] * a[4]));
            int n = 0;
            foreach (Color32 c in s.px[f])
            {
                n += c.a >= 128 ? 1 : 0;
            }
            return n * pixelArea < TuftShare * 0.75f * (box.y - box.x) * (box.w - box.z);
        }

        private static readonly Dictionary<Texture, Color32[]> addonPixels = new Dictionary<Texture, Color32[]>();

        // A texture's pixels at AddonTexSize, read once (IsoRim may read them back from the graphics card).
        private static Color32[] PixelsOf(Texture t)
        {
            Color32[] px;
            if (t == null)
            {
                return null;
            }
            if (!addonPixels.TryGetValue(t, out px))
            {
                if (addonPixels.Count > 1024)
                {
                    addonPixels.Clear();
                }
                px = Api.ReadSpritePixels(t, SkinnedFigure.AddonTexSize);
                addonPixels[t] = px;
            }
            return px;
        }

        private static int Hash(Color32[] px)
        {
            int h = 17;
            for (int i = 0; i < px.Length; i += 7)
            {
                h = h * 31 + px[i].a + (px[i].r << 8);
            }
            return h;
        }

        // Every HAR body add-on node under the root, and every node of an active gene whose parts are built (BuiltGene).
        // The parameters the race parts are read with in facing f (Rot4 order): standing, dressed, as the game would draw it.
        private static PawnDrawParms StandingParms(Pawn pawn, PawnRenderTree tree, int f)
        {
            if (!adjustLooked)
            {
                adjustLooked = true;
                MethodInfo m = AccessTools.Method(typeof(PawnRenderTree), "AdjustParms");
                adjustParms = m != null ? (AdjustParmsCall)Delegate.CreateDelegate(typeof(AdjustParmsCall), null, m) : null;
            }
            PawnDrawParms parms = PawnDrawParms.Default;
            parms.pawn = pawn;
            parms.matrix = Matrix4x4.identity;
            parms.facing = new Rot4(f);
            parms.rotDrawMode = RotDrawMode.Fresh;
            parms.posture = PawnPosture.Standing;
            parms.flags = PawnRenderFlags.Clothes | PawnRenderFlags.Headgear;
            parms.dead = false;
            if (adjustParms != null)
            {
                adjustParms(tree, ref parms);
            }
            return parms;
        }

        // ---- Facial Animation's head, for a race whose head is FA's alone. Maru Race's head types' art is an invisible
        // picture and its head an add-on, which both its FA patches (Maru Facial Animation 512 and Continued) replace with
        // a clear picture, so the head drawn is FA's blank head and nothing else: the race parts are laid by it and the
        // add-on hair fitted to it (AddonHair.cs).

        private static Type faPartType;
        private static FieldInfo faControllerField, faLayerField;
        private static bool faLooked;

        // FA's head shape (the head controller's Basic layer) under the head node, or null.
        private static PawnRenderNode FaHeadNode(PawnRenderNode headNode)
        {
            if (!faLooked)
            {
                faLooked = true;
                faPartType = GenTypes.GetTypeInAnyAssembly("FacialAnimation.NLFacialAnimationPartNode");
                faControllerField = faPartType != null ? faPartType.GetField("controller") : null;
                faLayerField = faPartType != null ? faPartType.GetField("layerType") : null;
            }
            if (headNode == null || faControllerField == null || faLayerField == null)
            {
                return null;
            }
            Stack<PawnRenderNode> open = new Stack<PawnRenderNode>();
            open.Push(headNode);
            while (open.Count > 0)
            {
                PawnRenderNode n = open.Pop();
                if (faPartType.IsInstanceOfType(n))
                {
                    object controller = faControllerField.GetValue(n);
                    object layer = faLayerField.GetValue(n);
                    if (controller != null && controller.GetType().Name == "HeadControllerComp" && layer != null && layer.ToString() == "Basic")
                    {
                        return n;
                    }
                }
                if (n.children != null)
                {
                    for (int i = 0; i < n.children.Length; i++)
                    {
                        open.Push(n.children[i]);
                    }
                }
            }
            return null;
        }

        // FA's head picture as drawn with parms (rows bottom first, AddonTexSize) and the map from the head node's frame to
        // its uv; false if the pawn has none.
        private static bool FaHeadPicture(PawnRenderTree tree, PawnRenderNode headNode, Matrix4x4 headM, PawnDrawParms parms, out Color32[] px, out float[] map)
        {
            px = null;
            map = null;
            PawnRenderNode fa = FaHeadNode(headNode);
            Matrix4x4 fm;
            if (fa == null || fa.Worker == null || !tree.TryGetMatrix(fa, parms, out fm))
            {
                return false;
            }
            Material mat = fa.Worker.GetFinalizedMaterial(fa, parms);
            Mesh mesh = fa.GetMesh(parms);
            if (mat == null || mat.mainTexture == null || mesh == null)
            {
                return false;
            }
            map = UvMap(mesh, headM.inverse * fm);
            px = map != null ? PixelsOf(mat.mainTexture) : null;
            return px != null;
        }

        // For the hair builder (AddonHair.cs): FA's head as drawn, laid in the frame of a hair add-on's pictures (each
        // texel of the add-on's picture taken back through its node's map to the head node's frame, then on to FA's
        // picture), its south, east and north views, size x size, rows top first as the builder reads sprites; null if
        // the pawn has no FA head or the add-on isn't in its render tree.
        internal static Color32[][] FaHeadInFrameOf(Pawn pawn, Graphic g, int size)
        {
            PawnRenderTree tree = pawn.Drawer != null && pawn.Drawer.renderer != null ? pawn.Drawer.renderer.renderTree : null;
            if (tree == null || g == null || g.path == null)
            {
                return null;
            }
            if (!tree.Resolved)
            {
                tree.EnsureInitialized(PawnRenderFlags.None);
            }
            PawnRenderNode headNode;
            if (tree.rootNode == null || !tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.Head, out headNode))
            {
                return null;
            }
            List<PawnRenderNode> nodes = new List<PawnRenderNode>();
            Walk(tree.rootNode, nodes);
            PawnRenderNode addon = nodes.Find(n => n.PrimaryGraphic != null && n.PrimaryGraphic.path == g.path);
            if (addon == null)
            {
                return null;
            }
            int[] facings = { Rot4.SouthInt, Rot4.EastInt, Rot4.NorthInt };
            int s = SkinnedFigure.AddonTexSize;
            Color32[][] views = new Color32[3][];
            for (int v = 0; v < 3; v++)
            {
                PawnDrawParms parms = StandingParms(pawn, tree, facings[v]);
                Matrix4x4 headM, nm;
                Color32[] faPx;
                float[] faMap;
                if (!tree.TryGetMatrix(headNode, parms, out headM) || !tree.TryGetMatrix(addon, parms, out nm)
                    || !FaHeadPicture(tree, headNode, headM, parms, out faPx, out faMap))
                {
                    return null;
                }
                Mesh mesh = addon.GetMesh(parms);
                float[] a = mesh != null ? UvMap(mesh, headM.inverse * nm) : null;
                float det = a != null ? a[1] * a[5] - a[2] * a[4] : 0f;
                if (Mathf.Abs(det) < 1e-9f)
                {
                    return null;
                }
                Color32[] px = new Color32[size * size];
                for (int r = 0; r < size; r++)
                {
                    for (int c = 0; c < size; c++)
                    {
                        float u = (c + 0.5f) / size - a[0], w = 1f - (r + 0.5f) / size - a[3];
                        float X = (a[5] * u - a[2] * w) / det, Z = (-a[4] * u + a[1] * w) / det;
                        float fu = faMap[0] + faMap[1] * X + faMap[2] * Z, fv = faMap[3] + faMap[4] * X + faMap[5] * Z;
                        if (fu >= 0f && fu < 1f && fv >= 0f && fv < 1f)
                        {
                            px[r * size + c] = faPx[(int)(fv * s) * s + (int)(fu * s)];
                        }
                    }
                }
                views[v] = px;
            }
            return views;
        }

        private static void Walk(PawnRenderNode n, List<PawnRenderNode> into)
        {
            if (n == null)
            {
                return;
            }
            if (n.GetType().Name.IndexOf("BodyAddon", StringComparison.Ordinal) >= 0
                || (n.gene != null && n.gene.Active && BuiltGene(n.gene.def)) || ForeignNode(n))
            {
                into.Add(n);
            }
            if (n.children != null)
            {
                for (int i = 0; i < n.children.Length; i++)
                {
                    Walk(n.children[i], into);
                }
            }
        }

        // A HAR add-on node's BodyAddon: on its properties (AlienPawnRenderNodeProperties_BodyAddon.addon), not the node,
        // which has no such field, so this gave null for every add-on until 2026-11-30 and the hair add-ons were found by
        // their paths alone (HairGraphic).
        private static object AddonOf(PawnRenderNode n)
        {
            object props = n.Props;
            if (props == null)
            {
                return null;
            }
            if (addonField == null || !addonField.DeclaringType.IsInstanceOfType(props))
            {
                addonField = AccessTools.Field(props.GetType(), "addon");
            }
            return addonField != null ? addonField.GetValue(props) : null;
        }

        private static bool Under(PawnRenderNode n, PawnRenderNode ancestor)
        {
            for (PawnRenderNode p = n.parent; p != null; p = p.parent)
            {
                if (p == ancestor)
                {
                    return true;
                }
            }
            return false;
        }

        // Where the pawn's head lies over its body picture as the game draws it, per facing (SpriteClothes.cs: what the head
        // hides there in the game, a shirt's neck hole or a collar's back, is left off the painted garment): the head's
        // picture (its node's, and its head type's in case that one is blank, as Facial Animation's can be) and the map
        // from a place on the body's picture to one on the head's: hu = m0 + m1 u + m2 v, hv = m3 + m4 u + m5 v. Through the
        // render tree, as the race parts are, so the body type's head offset, a child's head size and HAR's offsets and
        // sizes are all in it. A facing left null can't be told (then nothing is taken as covered).
        internal sealed class HeadCover
        {
            public readonly Texture[] art = new Texture[4];
            public readonly Texture[] typeArt = new Texture[4];
            public readonly float[][] map = new float[4][];
        }

        internal static HeadCover HeadCoverOf(Pawn pawn)
        {
            PawnRenderTree tree = pawn?.Drawer?.renderer?.renderTree;
            if (tree == null || tree.rootNode == null)
            {
                return null;
            }
            PawnRenderNode headNode, bodyNode;
            if (!tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.Head, out headNode) || !tree.TryGetNodeByTag(PawnRenderNodeTagDefOf.Body, out bodyNode)
                || headNode == null || bodyNode == null)
            {
                return null;
            }
            HeadCover cover = new HeadCover();
            string[] suffix = { "_north", "_east", "_south", "_west" };
            for (int f = 0; f < 4; f++)
            {
                PawnDrawParms parms = StandingParms(pawn, tree, f);
                Matrix4x4 headM, bodyM;
                Mesh headMesh = headNode.GetMesh(parms), bodyMesh = bodyNode.GetMesh(parms);
                if (headMesh == null || bodyMesh == null || !tree.TryGetMatrix(headNode, parms, out headM) || !tree.TryGetMatrix(bodyNode, parms, out bodyM))
                {
                    continue;
                }
                float[] body = UvMap(bodyMesh, Matrix4x4.identity);              // body uv from the body's frame
                float[] head = UvMap(headMesh, bodyM.inverse * headM);         // head uv from the body's frame
                if (body == null || head == null)
                {
                    continue;
                }
                float det = body[1] * body[5] - body[2] * body[4];
                if (Mathf.Abs(det) < 1e-9f)
                {
                    continue;
                }
                // The body's frame from its uv: X = (b5 (u - b0) - b2 (v - b3)) / det, Z = (-b4 (u - b0) + b1 (v - b3)) / det.
                float xu = body[5] / det, xv = -body[2] / det, x0 = -(xu * body[0] + xv * body[3]);
                float zu = -body[4] / det, zv = body[1] / det, z0 = -(zu * body[0] + zv * body[3]);
                cover.map[f] = new[]
                {
                    head[0] + head[1] * x0 + head[2] * z0, head[1] * xu + head[2] * zu, head[1] * xv + head[2] * zv,
                    head[3] + head[4] * x0 + head[5] * z0, head[4] * xu + head[5] * zu, head[4] * xv + head[5] * zv,
                };
                Material mat = headNode.Worker.GetFinalizedMaterial(headNode, parms);
                cover.art[f] = mat != null ? mat.mainTexture : null;
                if (pawn.story != null && pawn.story.headType != null)
                {
                    cover.typeArt[f] = ContentFinder<Texture2D>.Get(pawn.story.headType.graphicPath + suffix[f], false)
                        ?? (f == 3 ? ContentFinder<Texture2D>.Get(pawn.story.headType.graphicPath + suffix[1], false) : null);
                }
            }
            return cover;
        }

        // A drawn quad's map from its parent's frame (X across, Z up the picture, cells) to its texture's uv, from three
        // of its corners: u = a0 + a1 X + a2 Z, v = a3 + a4 X + a5 Z. Null if its corners can't be read or lie on a line.
        private static float[] UvMap(Mesh mesh, Matrix4x4 rel)
        {
            Vector3[] v;
            Vector2[] uv;
            try
            {
                v = mesh.vertices;
                uv = mesh.uv;
            }
            catch (Exception)
            {
                return null;
            }
            if (v == null || uv == null || v.Length < 3 || uv.Length != v.Length)
            {
                return null;
            }
            for (int a = 0; a < v.Length; a++)
            {
                for (int b = a + 1; b < v.Length; b++)
                {
                    for (int c = b + 1; c < v.Length; c++)
                    {
                        Vector3 p = rel.MultiplyPoint3x4(v[a]), q = rel.MultiplyPoint3x4(v[b]), s = rel.MultiplyPoint3x4(v[c]);
                        float x1 = q.x - p.x, z1 = q.z - p.z, x2 = s.x - p.x, z2 = s.z - p.z;
                        float det = x1 * z2 - x2 * z1;
                        if (Mathf.Abs(det) < 1e-6f)
                        {
                            continue;
                        }
                        // Solve [x1 z1; x2 z2] [du/dX du/dZ]' = [du1 du2]'.
                        float du1 = uv[b].x - uv[a].x, du2 = uv[c].x - uv[a].x, dv1 = uv[b].y - uv[a].y, dv2 = uv[c].y - uv[a].y;
                        float ux = (du1 * z2 - du2 * z1) / det, uz = (x1 * du2 - x2 * du1) / det;
                        float vx = (dv1 * z2 - dv2 * z1) / det, vz = (x1 * dv2 - x2 * dv1) / det;
                        return new[] { uv[a].x - ux * p.x - uz * p.z, ux, uz, uv[a].y - vx * p.x - vz * p.z, vx, vz };
                    }
                }
            }
            return null;
        }

        // The race's head (body) as drawn in facing f: its picture's opaque box in its own node's frame (x0, x1, z0, z1),
        // from its node's material, else (Facial Animation may draw the head with nothing of its own) the head type's art.
        private static Vector4 ReferenceBox(Pawn pawn, PawnRenderNode node, PawnDrawParms parms, int f, bool head)
        {
            Mesh mesh = node.GetMesh(parms);
            float[] map = mesh != null ? UvMap(mesh, Matrix4x4.identity) : null;
            if (map == null)
            {
                return default(Vector4);
            }
            Material mat = node.Worker.GetFinalizedMaterial(node, parms);
            Vector4 box = mat != null && mat.mainTexture != null ? BoxOn(PixelsOf(mat.mainTexture), map) : default(Vector4);
            if (box.y <= box.x && head && pawn.story != null && pawn.story.headType != null)
            {
                string[] suffix = { "_north", "_east", "_south", "_east" };
                Texture2D t = ContentFinder<Texture2D>.Get(pawn.story.headType.graphicPath + suffix[f], false);
                box = t != null ? BoxOn(PixelsOf(t), map) : box;
            }
            return box;
        }

        private static Vector4 BoxOn(Color32[] px, float[] a)
        {
            if (px == null)
            {
                return default(Vector4);
            }
            int s = SkinnedFigure.AddonTexSize;
            int c0 = s, c1 = -1, r0 = s, r1 = -1;
            for (int r = 0; r < s; r++)
            {
                for (int c = 0; c < s; c++)
                {
                    if (px[r * s + c].a >= 128)
                    {
                        c0 = Mathf.Min(c0, c);
                        c1 = Mathf.Max(c1, c);
                        r0 = Mathf.Min(r0, r);
                        r1 = Mathf.Max(r1, r);
                    }
                }
            }
            if (c1 < 0)
            {
                return default(Vector4);
            }
            float det = a[1] * a[5] - a[2] * a[4];
            if (Mathf.Abs(det) < 1e-9f)
            {
                return default(Vector4);
            }
            float x0 = float.MaxValue, x1 = float.MinValue, z0 = float.MaxValue, z1 = float.MinValue;
            foreach (Vector2 uv in new[] { new Vector2(c0, r0), new Vector2(c1 + 1, r0), new Vector2(c0, r1 + 1), new Vector2(c1 + 1, r1 + 1) })
            {
                float u = uv.x / s - a[0], v = uv.y / s - a[3];
                float X = (a[5] * u - a[2] * v) / det, Z = (-a[4] * u + a[1] * v) / det;
                x0 = Mathf.Min(x0, X);
                x1 = Mathf.Max(x1, X);
                z0 = Mathf.Min(z0, Z);
                z1 = Mathf.Max(z1, Z);
            }
            return new Vector4(x0, x1, z0, z1);
        }

        // True if in every picture it has, nearly all of it lies on the race's head (body) as drawn: a marking.
        private static bool Marking(Pawn pawn, SkinnedFigure.AddonSource s, PawnRenderNode refNode, PawnRenderTree tree)
        {
            for (int f = 0; f < 4; f++)
            {
                if (s.px[f] == null)
                {
                    continue;
                }
                Vector4 box = s.reference[f];
                if (box.y <= box.x)
                {
                    return false;
                }
                float[] a = s.toUv[f];
                float det = a[1] * a[5] - a[2] * a[4];
                int on = 0, all = 0, n = SkinnedFigure.AddonTexSize;
                for (int r = 0; r < n; r++)
                {
                    for (int c = 0; c < n; c++)
                    {
                        if (s.px[f][r * n + c].a < 128)
                        {
                            continue;
                        }
                        float u = (c + 0.5f) / n - a[0], v = (r + 0.5f) / n - a[3];
                        float X = (a[5] * u - a[2] * v) / det, Z = (-a[4] * u + a[1] * v) / det;
                        all++;
                        if (X >= box.x && X <= box.y && Z >= box.z && Z <= box.w)
                        {
                            on++;
                        }
                    }
                }
                if (all > 0 && on < AddonDecalShare * all)
                {
                    return false;   // this picture has it standing out past the head (body)
                }
            }
            return true;
        }

        // Whether a race part built from pictures is an ear (for a pack's ears set apart from its other gene parts).
        private static bool IsEarSource(SkinnedFigure.AddonSource s)
        {
            if (s.glow != null)
            {
                return false;
            }
            SkinnedFigure.Piece piece = skin.AddonPiece(s);
            return piece != null && skin.IsRaceEar(piece);
        }

        // Draws the pawn's race parts (from DrawDressed): the head's left off under what hides the ears (as the gene's ears)
        // or with no head; a tail under the armour that hides the cat tail; none under a blanket.
        private static void DrawRaceParts(Pawn pawn, SkinnedFigure.Posed fig, GarmentMask mask, int worn, bool headless, Vector3 at, float yaw, float size, float sat, float tailFloor, bool tailOnGround)
        {
            // The pack's race with its gene parts on: only the pack's are drawn. Its ears or tail may be set apart from the
            // rest (the pack's gene parts items), so those go by their own.
            bool packEars = ContentSources.PackOwnsGeneParts(pawn, ContentSources.EarsItem);
            bool packTail = ContentSources.PackOwnsGeneParts(pawn, ContentSources.TailItem);
            bool packRest = ContentSources.PackOwnsGeneParts(pawn);
            if ((!RacePartsOn && !RaceModelsOn) || racePartsFailed || fig.tucked || !(pawn.def is ThingDef) || (pawn.def.defName == "Human" && !HasBuiltGenes(pawn) && !HasForeignNodes(pawn))
                || (packEars && packTail && packRest))
            {
                return;
            }
            RaceParts r = RacePartsOf(pawn, worn);
            if (r.sources.Count == 0 && r.modelEars == null && r.modelTail == null && !r.wingL && !r.wingR)
            {
                return;
            }
            bool raceWings = false;
            bool earsHidden = EarHiding != EarHiding.Never && skin.HidesEars(mask, wornBuffer, EarHiding == EarHiding.Helmets);
            bool tailHidden = ArmourHidesTail && skin.HidesTail(mask, wornBuffer);
            PartUsers.RaceModel m;
            if (RaceModelsOn && (r.modelEars != null || r.modelTail != null || r.wingL || r.wingR) && PartUsers.Races.TryGetValue(pawn.def.defName, out m))
            {
                if (r.modelEars != null && !headless && !earsHidden && !packEars)
                {
                    DrawModelEars(pawn, fig, r.modelEars, r.earLean, at, yaw, size, r.earTint);
                }
                if (r.modelTail != null && !packTail)
                {
                    DrawModelTail(pawn, fig, r.modelTail, r.modelTail, tailHidden, at, yaw, size, sat, tailFloor, tailOnGround, r.tailTint, AnimalParts.TipOf(r.modelTail, r.tailTint, r.tailTint) ?? r.tailTint);
                }
                // Wings: both on one set of springs, mirrored, so they open and close together.
                raceWings = m.wings != null;
                if (r.wingL && m.wings != null && !packRest)
                {
                    DrawModelTail(pawn, fig, m.wings[0], "wings", false, at, yaw, size, sat, tailFloor, tailOnGround, r.wingTint, AnimalParts.TipOf(m.wings[0], r.wingTint, r.wingTint) ?? r.wingTint);
                }
                if (r.wingR && m.wings != null && !packRest)
                {
                    DrawModelTail(pawn, fig, m.wings[1], "wings", false, at, yaw, size, sat, tailFloor, tailOnGround, r.wingTint, AnimalParts.TipOf(m.wings[1], r.wingTint, r.wingTint) ?? r.wingTint);
                }
            }
            if (r.geneWings != null && !raceWings && RacePartsOn && !packRest)
            {
                // A gene's wings (GeneMatcher.cs), on the race wings' springs.
                string left = r.geneWings + "_L.txt", right = r.geneWings + "_R.txt";
                DrawModelTail(pawn, fig, left, "wings", false, at, yaw, size, sat, tailFloor, tailOnGround, r.wingTint, AnimalParts.TipOf(left, r.wingTint, r.wingTint) ?? r.wingTint);
                DrawModelTail(pawn, fig, right, "wings", false, at, yaw, size, sat, tailFloor, tailOnGround, r.wingTint, AnimalParts.TipOf(right, r.wingTint, r.wingTint) ?? r.wingTint);
            }
            for (int i = 0; RacePartsOn && i < r.sources.Count; i++)
            {
                SkinnedFigure.AddonSource s = r.sources[i];
                // An ear is told apart only where the pack's ears are set apart from the rest.
                bool ear = !r.tails[i] && s.onHead && packEars != packRest && IsEarSource(s);
                if (r.tails[i] ? packTail : ear ? packEars : packRest)
                {
                    continue;   // the pack's
                }
                if (s.glow == null && r.tails[i])
                {
                    // A tail moves on its springs (RaceTails.cs), stepped hidden too.
                    SkinnedFigure.Piece built = skin.AddonPiece(s);
                    if (built != null && skin.IsRaceTail(built))
                    {
                        DrawRaceTail(pawn, fig, built, tailHidden, at, yaw, size, sat, tailFloor, tailOnGround, r.tints[i]);
                        continue;
                    }
                }
                if ((s.onHead && (headless || earsHidden)) || (r.tails[i] && tailHidden))
                {
                    continue;
                }
                if (s.glow != null)
                {
                    SkinnedFigure.AddonGlow g = skin.AddonGlowOf(s);
                    if (g != null)
                    {
                        Api.DrawGlowCard(skin.AddonGlowAt(fig, g, at, yaw, size), g.size * size, s.glow);
                    }
                    continue;
                }
                SkinnedFigure.Piece piece = skin.AddonPiece(s);
                if (piece != null && skin.IsRaceEar(piece))
                {
                    DrawRaceEar(pawn, fig, piece, at, yaw, size, r.tints[i]);
                }
                else if (piece != null)
                {
                    skin.DrawAddon(fig, piece, s.onHead, at, yaw, size, r.tints[i], bodyPart: true);
                }
            }
        }
    }
}
