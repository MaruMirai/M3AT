using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // What a tuned gene's model is by the picture the pawn got (TunedGenes.cs). A mod's gene often has several pictures:
    // the game picks one for each pawn (AFU's ears folded or upright, one ear out to the side, a claw on one side only),
    // and Better Gene Graphics Framework picks others by age (antlers and grown horns, one to nine tails). Going by the
    // picture's file name keeps each pawn's own look, and follows the mod's ages with no ages here. A picture not listed is
    // its gene's plain part in TunedGeneParts. The models are anim_scripts/make_gene_parts.py's.
    public static partial class WalkFigures
    {
        private sealed class GenePick
        {
            public string file;      // the model in place of the gene's, null for that
            public float leanL, leanR;   // degrees each ear rests leaned out, past its model's own lean
            public string horns;     // horns as well, by horns_<name>.txt's name (a deer's antlers)
            public int tails = 1;    // how many of its tail, fanned out (FanTail)
        }

        private static readonly Dictionary<string, GenePick> GenePictures = new Dictionary<string, GenePick>
        {
            // The picture's left is the pawn's right. Fox ears: either or both out to the side, nearly flat (C: both, drooped).
            // Leaned less than drawn, about as far as EarLeanMost: at 62 to 72 degrees they went into the hair.
            { "FoxEarA", new GenePick { leanR = 48f } },
            { "FoxEarB", new GenePick { leanL = 48f } },
            { "FoxEarC", new GenePick { leanL = 54f, leanR = 54f } },
            { "FoxEarF", new GenePick { leanL = 48f, leanR = 48f } },
            { "DwarfRabbitEarB", new GenePick { leanR = 35f } },
            { "DwarfRabbitEarC", new GenePick { leanL = 35f } },
            { "LovelyRabbitEarA", new GenePick { file = "gene_rabbit_ears.txt#fold" } },
            { "LovelyRabbitEarC", new GenePick { file = "gene_rabbit_ears.txt#fold_right" } },
            { "LovelyRabbitEarD", new GenePick { file = "gene_rabbit_ears.txt#fold_left" } },
            { "GoblinEarB", new GenePick { leanL = 12f, leanR = 12f } },
            { "GoblinEarC", new GenePick { leanL = 16f, leanR = 16f } },
            { "GoblinEarD", new GenePick { leanL = 38f, leanR = 38f } },
            { "DeerEarAdultA", new GenePick { horns = "antlers" } },
            { "LovelyDeerEarAdultA", new GenePick { horns = "antlers_small" } },
            { "SpikedHornA", new GenePick { file = "horns_spiked_right.txt" } },
            { "DemonHornChildA", new GenePick { file = "horns_demon.txt#young" } },
            { "DemonHornChildB", new GenePick { file = "horns_demon.txt#young" } },
            { "DemonHornChildC", new GenePick { file = "horns_demon.txt#young" } },
            { "DemonHornA", new GenePick { file = "horns_demon.txt#back" } },
            { "DemonHornB", new GenePick { file = "horns_demon.txt#back" } },
            { "DemonHornC", new GenePick { file = "horns_demon.txt#back" } },
            { "DemonHornG", new GenePick { file = "horns_demon.txt#ram" } },
            { "DemonHornH", new GenePick { file = "horns_demon.txt#ram" } },
            { "DemonHornM", new GenePick { file = "horns_demon.txt#ram" } },
            { "DemonHornK", new GenePick { file = "horns_demon.txt#sickle" } },
            { "NineTailedFoxThreeA", new GenePick { tails = 3 } },
            { "NineTailedFoxFiveA", new GenePick { tails = 5 } },
            { "NineTailedFoxSevenA", new GenePick { tails = 7 } },
            { "NineTailedFoxNineA", new GenePick { tails = 9 } },
        };

        private const int GenePictureLook = 600;   // ticks between looks at a pawn's pictures (they change with its age)
        private const int GenePictureRetry = 30;   // and while the gene's node isn't in its render tree yet

        private sealed class GenePicture
        {
            public int tick;
            public GeneDef gene;
            public GenePick pick;
            public string name;
        }

        private static readonly Dictionary<int, List<GenePicture>> genePictures = new Dictionary<int, List<GenePicture>>();
        private static bool genePicturesFailed;

        // For the autotest: a pawn's picture for a gene in place of its own, by its id and the gene's defName, to see them all.
        internal static readonly Dictionary<string, string> TestGenePictures = new Dictionary<string, string>();

        // The pick for the picture this pawn has for a gene, null for none.
        private static GenePick GenePickOf(Pawn pawn, GeneDef gene)
        {
            GenePicture p = GenePictureOf(pawn, gene);
            return p != null ? p.pick : null;
        }

        private static GenePicture GenePictureOf(Pawn pawn, GeneDef gene)
        {
            if (gene == null || genePicturesFailed)
            {
                return null;
            }
            List<GenePicture> seen;
            if (!genePictures.TryGetValue(pawn.thingIDNumber, out seen))
            {
                if (genePictures.Count > 512)
                {
                    genePictures.Clear();
                }
                genePictures[pawn.thingIDNumber] = seen = new List<GenePicture>();
            }
            GenePicture found = null;
            for (int i = 0; i < seen.Count && found == null; i++)
            {
                found = seen[i].gene == gene ? seen[i] : null;
            }
            int now = Find.TickManager != null ? Find.TickManager.TicksGame : 0;
            if (found != null && now >= found.tick && now - found.tick < (found.name != null ? GenePictureLook : GenePictureRetry))
            {
                return found;
            }
            if (found == null)
            {
                found = new GenePicture { gene = gene };
                seen.Add(found);
            }
            found.tick = now;
            try
            {
                PawnRenderTree tree = pawn.Drawer != null && pawn.Drawer.renderer != null ? pawn.Drawer.renderer.renderTree : null;
                if (tree != null && !tree.Resolved)
                {
                    tree.EnsureInitialized(PawnRenderFlags.Clothes | PawnRenderFlags.Headgear);
                }
                PawnRenderNode node = tree != null ? GeneNode(tree.rootNode, gene) : null;
                if (node != null)   // else as last seen, for a tree being made again
                {
                    found.name = System.IO.Path.GetFileName(node.PrimaryGraphic.path);
                    string test;
                    if (TestGenePictures.Count > 0 && TestGenePictures.TryGetValue(pawn.thingIDNumber + gene.defName, out test))
                    {
                        found.name = test;
                    }
                    found.pick = null;
                    GenePictures.TryGetValue(found.name, out found.pick);
                }
            }
            catch (Exception e)
            {
                genePicturesFailed = true;
                Log.Warning(Tag + "couldn't read the picture of " + gene.defName + " from the game, so genes' parts don't go by their pictures: " + e.Message);
            }
            return found;
        }

        private static PawnRenderNode GeneNode(PawnRenderNode n, GeneDef gene)
        {
            if (n == null || (n.gene != null && n.gene.def == gene && n.PrimaryGraphic != null && n.PrimaryGraphic.path != null))
            {
                return n;
            }
            for (int i = 0; n.children != null && i < n.children.Length; i++)
            {
                PawnRenderNode found = GeneNode(n.children[i], gene);
                if (found != null)
                {
                    return found;
                }
            }
            return null;
        }

        // One of several tails spread in a fan: the tail's file with how far round from upright it is (roll) and how far up
        // its root is turned first (pitch), which SkinnedFigure.LoadTail turns it by as it is read, joints and all. So each
        // is a tail of its own, on its own springs. The middle one (at count / 2) stands up the most.
        private const float FanRoll = 118f;                        // degrees the outer ones of nine are round from the middle one
        private const float FanPitchMiddle = 62f, FanPitchOut = 74f;   // degrees up, before the roll

        private static string FanTail(string file, int at, int count)
        {
            if (count < 2)
            {
                return file;
            }
            float half = (count - 1) / 2f, u = (at - half) / half;       // -1 .. 1
            float roll = u * FanRoll * Mathf.Lerp(0.6f, 1f, (count - 3) / 6f);
            float pitch = Mathf.Lerp(FanPitchMiddle, FanPitchOut, Mathf.Abs(u));
            return file + SkinnedFigure.FanMark + roll.ToString("0", System.Globalization.CultureInfo.InvariantCulture) + ","
                + pitch.ToString("0", System.Globalization.CultureInfo.InvariantCulture);
        }

        // A fixed-colour part's art (colorType Custom) inside its ink, as a share of white, by its gene's defName: the
        // picture is painted in its own greys and the game multiplies it by the gene's colour (white if it gives none).
        private static readonly Dictionary<string, float> GeneArtShade = new Dictionary<string, float>
        {
            { "AFU_HA_SpikedHorn", 0.36f },
            { "AFU_HA_DemonHorn", 0.76f },
            { "AFU_BA_LovelyDevilTail", 0.27f },
        };

        // A model tail's tip (its inner vertices: the lion's tuft, the lizard's spikes), as a share of the tail's colour.
        private static readonly Dictionary<string, float> TailTipShade = new Dictionary<string, float>
        {
            { "gene_lion_tail.txt", 0.34f },
            { "gene_lizard_spiked_tail.txt", 0.42f },
        };

        private const float AntlerShade = 0.78f;   // antlers, of the gene's colour, so they stand out from the hair and ears

        private static Color? TailTipOf(string file, Color tint)
        {
            float shade;
            if (file == null || !TailTipShade.TryGetValue(file, out shade))
            {
                return null;
            }
            Color tip = tint * shade;
            tip.a = tint.a;
            return tip;
        }

        // The horns a tuned gene gives the pawn (horns_<name>.txt's name) and their colour; null for none.
        private static string TunedHornsOf(Pawn pawn, out Color colour)
        {
            colour = Color.white;
            string file = ModelPartOf(pawn, GenePartKind.Horns, out GeneDef gene);
            if (file != null)
            {
                colour = GenePartColour(pawn, gene);
                return file.Substring(HornPrefix.Length).Replace(".txt", "");   // ("horns_demon.txt#ram": "demon#ram")
            }
            // Horns that come with a gene's ears (a deer's antlers).
            if (ModelPartOf(pawn, GenePartKind.Ears, out gene) != null)
            {
                GenePick pick = GenePickOf(pawn, gene);
                if (pick != null && pick.horns != null)
                {
                    colour = GenePartColour(pawn, gene) * AntlerShade;
                    colour.a = 1f;
                    return pick.horns;
                }
            }
            return null;
        }
    }
}
