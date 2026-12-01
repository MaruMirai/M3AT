using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Other mods' ear and tail genes drawn as one of M3AT's own gene parts, picked by hand from their pictures: each is
    // taken as the vanilla gene whose part it is drawn as (EarFileOf, HasCatTail, the furry tail), so it moves, hides and
    // colours as that one does, or drawn as one of M3AT's model files outright (a value with ".txt" in it: a race's ears
    // or tail in Models/chibi, the cat ears' variants "ears.txt#<key>" among them), moved as the gene's ears and tail
    // are (EarFileOf, packTail in DrawCatTail) and coloured as the gene's own picture is (its colorType: the skin's or
    // the hair's, PartColourOf; or its own, GenePartColour), or one of its horns ("horns_<name>.txt", Horns.cs). The
    // picture a pawn got can pick another model, lean its ears, or add horns or tails (GenePictures.cs). Shown in the content switcher as "Mapped" (RaceSupport.cs). A gene not here and not
    // vanilla with parts of its own is built from its pictures, as a race's add-ons are (AddonParts.cs, BuiltGene).
    public static partial class WalkFigures
    {
        private static readonly Dictionary<string, string> TunedGeneParts = new Dictionary<string, string>
        {
            // Cane Aternitigno (War Dogs, Resurrectionem.CaneBellum): its short, long and curly (Maltese) dog ears all hang
            // at the sides of the head as the floppy ears do (the short ones shorter and closer, the Maltese fluffier); its
            // dog tail is long with a fur fringe, as the furry tail is.
            { "CGEars_FloppyShort", "Ears_Floppy" },
            { "CGEars_FloppyLong", "Ears_Floppy" },
            { "CGEars_MalteseEars", "Ears_Floppy" },
            { "CGTail_Dog", "Tail_Furry" },
            // AFU Cosmetic Gene Expanded (JintuziLamian.Gene.XenoCosmetic): its elf ears are small skin-coloured points
            // that, built from their pictures, were lost inside the chibi's hair; the pointed ears key (a gene key,
            // GeneKeysOf) is the chibi's own ear drawn out to a point. Its small gnome and half demon ears too.
            { "AFU_HA_ElfEar", "Ears_Pointed" },
            { "AFU_HA_GnomeEar", "Ears_Pointed" },
            { "AFU_HA_HalfDemonEar", "Ears_Pointed" },
            // Its cat ears as the cat ears; its lovely cat ears (small and rounded) as Kiiro's; its leopard cat ears (small,
            // blunt and round) as Maru's, a snow leopard's; its cat tails (on 1.5 and later only the lovely one) as the cat
            // tail. Its fox ears and tails (short-haired and fluffy too) as Miho's, the fox race's; its rat ears and tail
            // as Ratkin's (the tail in the skin's colour, as its picture is). Its nine-tailed fox has one to nine of Miho's
            // tails, by age (GenePictures.cs).
            { "AFU_HA_CatEar", "Ears_Cat" },
            { "AFU_HA_LoverlyCatEar", SkinnedFigure.RaceEarFile },
            { "AFU_HA_LeopardCatEar", SkinnedFigure.MaruEarFile },
            { "AFU_BA_CatTail", "Tail_Smooth" },
            { "AFU_BA_LovelyCatTail", "Tail_Smooth" },
            { "AFU_HA_FoxEar", "race_miho_ears.txt" },
            { "AFU_HA_ShortHairFoxEar", "race_miho_ears.txt" },
            { "AFU_BA_FoxTail", "race_miho_tail.txt" },
            { "AFU_BA_FluffyFoxTail", "race_miho_tail.txt" },
            { "AFU_HA_RatEar", "race_ratkin_ears.txt" },
            { "AFU_BA_RatTail", "race_ratkin_tail.txt" },
            { "AFU_BA_NineTailedFox", "race_miho_tail.txt" },
            // The rest as models made after their pictures (anim_scripts/make_gene_parts.py); "#<key>" one of a file's shape keys.
            { "AFU_HA_LongHairRabbitEar", "gene_rabbit_ears.txt#shaggy" },
            { "AFU_HA_ShortHairRabbitEar", "gene_rabbit_ears.txt" },
            { "AFU_HA_LoverlyRabbitEar", "gene_rabbit_ears.txt#lean" },
            { "AFU_HA_DwarfRabbitEar", "gene_rabbit_ears.txt#dwarf" },
            { "AFU_HA_DeerEar", "gene_deer_ears.txt" },
            { "AFU_HA_LovelyDeerEar", "gene_deer_ears.txt#small" },
            { "AFU_HA_GoblinEar", "gene_goblin_ears.txt" },
            { "AFU_HA_MerfolkEar", "gene_merfolk_ears.txt" },
            { "AFU_BA_RabbitTail", "gene_rabbit_tail.txt" },
            { "AFU_BA_LovelyRabbitTail", "gene_rabbit_small_tail.txt" },
            { "AFU_BA_DeerTail", "gene_deer_tail.txt" },
            { "AFU_BA_LionTail", "gene_lion_tail.txt" },
            { "AFU_BA_LovelyDevilTail", "gene_devil_tail.txt" },
            { "AFU_BA_PigTail", "gene_pig_tail.txt" },
            { "AFU_BA_SmoothLizardTail", "gene_lizard_tail.txt" },
            { "AFU_BA_SpikedLizardTail", "gene_lizard_spiked_tail.txt" },
            { "AFU_BA_SnakeTail", "gene_snake_tail.txt" },
            { "AFU_HA_SpikedHorn", "horns_spiked.txt" },
            { "AFU_HA_DemonHorn", "horns_demon.txt" },
        };

        // For the autotest (M3AT_NO_GENE_MODELS=1): the parts as they were before make_gene_parts.py's models, for
        // before and after pictures. Those genes are built from their pictures again, and no picture picks a model.
        internal static void DropGeneModels()
        {
            foreach (string gene in TunedGeneParts.Where(kv => kv.Value.StartsWith("gene_") || kv.Value.StartsWith(HornPrefix)
                || kv.Key == "AFU_BA_NineTailedFox" || kv.Key == "AFU_HA_GnomeEar" || kv.Key == "AFU_HA_HalfDemonEar").Select(kv => kv.Key).ToList())
            {
                TunedGeneParts.Remove(gene);
            }
            genePicturesFailed = true;
            modelGenes = null;
            tunedBy = null;
            earGenesTuned = tailGenesTuned = hornGenesTuned = null;
            builtGenes.Clear();
            anyBuiltGenes = -1;
        }

        // The content switcher's name for a model file a gene is drawn as (M3AT_Part*), by the file.
        private static readonly Dictionary<string, string> ModelFileLabels = new Dictionary<string, string>
        {
            { SkinnedFigure.RaceEarFile, "M3AT_PartKiiroEars" },
            { SkinnedFigure.MaruEarFile, "M3AT_PartMaruEars" },
            { "race_miho_ears.txt", "M3AT_PartMihoEars" },
            { "race_miho_tail.txt", "M3AT_PartMihoTail" },
            { "race_ratkin_ears.txt", "M3AT_PartRatkinEars" },
            { "race_ratkin_tail.txt", "M3AT_PartRatkinTail" },
            { "gene_rabbit_ears.txt#shaggy", "M3AT_PartRabbitEarsShaggy" },
            { "gene_rabbit_ears.txt", "M3AT_PartRabbitEars" },
            { "gene_rabbit_ears.txt#lean", "M3AT_PartRabbitEarsLean" },
            { "gene_rabbit_ears.txt#dwarf", "M3AT_PartRabbitEarsDwarf" },
            { "gene_deer_ears.txt", "M3AT_PartDeerEars" },
            { "gene_deer_ears.txt#small", "M3AT_PartDeerEarsSmall" },
            { "gene_goblin_ears.txt", "M3AT_PartGoblinEars" },
            { "gene_merfolk_ears.txt", "M3AT_PartFinEars" },
            { "gene_rabbit_tail.txt", "M3AT_PartRabbitTail" },
            { "gene_rabbit_small_tail.txt", "M3AT_PartRabbitTailSmall" },
            { "gene_deer_tail.txt", "M3AT_PartDeerTail" },
            { "gene_lion_tail.txt", "M3AT_PartLionTail" },
            { "gene_devil_tail.txt", "M3AT_PartDevilTail" },
            { "gene_pig_tail.txt", "M3AT_PartPigTail" },
            { "gene_lizard_tail.txt", "M3AT_PartLizardTail" },
            { "gene_lizard_spiked_tail.txt", "M3AT_PartLizardTailSpiked" },
            { "gene_snake_tail.txt", "M3AT_PartSnakeTail" },
            { "horns_spiked.txt", "M3AT_PartSpikedHorns" },
            { "horns_demon.txt", "M3AT_PartDemonHorns" },
        };

        // Whether a TunedGeneParts value is a model file (else a vanilla gene's defName), and if so whether ears.
        private static bool IsModelFile(string part)
        {
            return part.IndexOf(".txt", System.StringComparison.Ordinal) >= 0;
        }

        internal enum GenePartKind { Ears, Tail, Horns }

        private const string HornPrefix = "horns_";

        private static GenePartKind KindOfModel(string file)
        {
            return file.StartsWith(HornPrefix, System.StringComparison.Ordinal) ? GenePartKind.Horns
                : file.IndexOf("ears", System.StringComparison.OrdinalIgnoreCase) >= 0 ? GenePartKind.Ears : GenePartKind.Tail;
        }

        // What a tuned gene is drawn as, for the content switcher: the vanilla gene's label or the model's name.
        internal static string TunedPartLabel(string part)
        {
            string key;
            if (ModelFileLabels.TryGetValue(part, out key))
            {
                return key.Translate();
            }
            GeneDef d = DefDatabase<GeneDef>.GetNamedSilentFail(part);
            return d != null ? d.label : part;
        }

        private static Dictionary<GeneDef, string> modelGenes;   // the loaded genes drawn as a model file, with it

        private static Dictionary<GeneDef, string> ModelGenes()
        {
            if (modelGenes == null)
            {
                modelGenes = new Dictionary<GeneDef, string>();
                foreach (KeyValuePair<string, string> kv in TunedGeneParts)
                {
                    GeneDef d = IsModelFile(kv.Value) ? DefDatabase<GeneDef>.GetNamedSilentFail(kv.Key) : null;
                    if (d != null)
                    {
                        modelGenes[d] = kv.Value;
                    }
                }
            }
            return modelGenes;
        }

        // The model file of a kind one of the pawn's active genes is drawn as (by the picture it got, GenePictures.cs), and
        // that gene; null for none. Asked several times a draw, so it goes through the pawn's few genes, not all tuned ones.
        internal static string ModelPartOf(Pawn pawn, GenePartKind kind, out GeneDef gene)
        {
            gene = null;
            Dictionary<GeneDef, string> all = ModelGenes();
            if (all.Count == 0 || pawn == null || pawn.genes == null)
            {
                return null;
            }
            List<Gene> genes = pawn.genes.GenesListForReading;
            for (int i = 0; i < genes.Count; i++)
            {
                string file;
                if (all.TryGetValue(genes[i].def, out file) && KindOfModel(file) == kind && genes[i].Active)
                {
                    gene = genes[i].def;
                    GenePick pick = GenePickOf(pawn, gene);
                    return pick != null && pick.file != null ? pick.file : file;
                }
            }
            return null;
        }

        // For the autotest: the gene ears, tail and horns the pawn is drawn with (EarFileOf; the tail's file, or "cat" or
        // "furry"), "none" for neither.
        internal static string MappedPartsNote(Pawn pawn)
        {
            List<string> found = new List<string>();
            string ears = EarFileOf(pawn);
            if (ears != null)
            {
                found.Add("ears " + ears);
            }
            if (HasCatTail(pawn))
            {
                string tail = ModelPartOf(pawn, GenePartKind.Tail, out GeneDef tailGene);
                GenePick tailPick = GenePickOf(pawn, tailGene);
                if (tailPick != null && tailPick.tails > 1)
                {
                    found.Add(tailPick.tails + " tails");
                }
                found.Add("tail " + (tail ?? (HasGeneOrTuned(pawn, null, "Tail_Furry") ? "furry" : "cat")));
            }
            string horns = HornsOf(pawn, out Color? _);
            if (horns != null)
            {
                found.Add("horns " + horns);
            }
            foreach (GenePartKind kind in new[] { GenePartKind.Ears, GenePartKind.Tail, GenePartKind.Horns })
            {
                ModelPartOf(pawn, kind, out GeneDef gene);
                GenePicture picture = GenePictureOf(pawn, gene);
                if (picture != null)
                {
                    found.Add("picture " + (picture.name ?? "not found")
                        + (picture.pick != null && picture.pick.leanL + picture.pick.leanR > 0f ? " (lean L " + picture.pick.leanL + ", R " + picture.pick.leanR + ")" : ""));
                }
            }
            return found.Count > 0 ? string.Join(", ", found) : "none";
        }

        // The colour a gene's part is drawn in, as its own picture's: the skin's (AFU's rat tail), a fixed one (its horns and
        // devil tail: the gene's colour times its art's own, GeneArtShade), else the pawn's part colour (PartColourOf).
        internal static Color GenePartColour(Pawn pawn, GeneDef gene)
        {
            List<PawnRenderNodeProperties> nodes = gene != null ? gene.renderNodeProperties : null;
            if (nodes != null && nodes.Count > 0 && nodes[0].colorType == PawnRenderNodeProperties.AttachmentColorType.Skin && pawn.story != null)
            {
                return pawn.story.SkinColor;
            }
            float shade;
            if (nodes != null && nodes.Count > 0 && nodes[0].colorType == PawnRenderNodeProperties.AttachmentColorType.Custom
                && GeneArtShade.TryGetValue(gene.defName, out shade))
            {
                Color fixedColour = (nodes[0].color ?? Color.white) * shade;
                fixedColour.a = 1f;
                return fixedColour;
            }
            return PartColourOf(pawn);
        }

        private static Dictionary<string, List<GeneDef>> tunedBy;   // a vanilla gene's defName to the loaded genes drawn as it

        // The loaded genes drawn as the vanilla gene named, none if no mod with one is loaded.
        private static List<GeneDef> TunedAs(string vanilla)
        {
            if (tunedBy == null)
            {
                tunedBy = new Dictionary<string, List<GeneDef>>();
                foreach (KeyValuePair<string, string> kv in TunedGeneParts)
                {
                    GeneDef d = IsModelFile(kv.Value) ? null : DefDatabase<GeneDef>.GetNamedSilentFail(kv.Key);
                    if (d == null)
                    {
                        continue;
                    }
                    if (!tunedBy.TryGetValue(kv.Value, out List<GeneDef> list))
                    {
                        tunedBy[kv.Value] = list = new List<GeneDef>();
                    }
                    list.Add(d);
                }
            }
            return tunedBy.TryGetValue(vanilla, out List<GeneDef> found) ? found : NoGenes;
        }

        private static readonly List<GeneDef> NoGenes = new List<GeneDef>();
        private static string[] earGenesTuned, tailGenesTuned, hornGenesTuned;   // EarGenes, TailGenes and HornGenes WithTuned, made on first use

        // Whether the pawn has the vanilla gene (may be null, its expansion off) or a gene drawn as it.
        private static bool HasGeneOrTuned(Pawn pawn, GeneDef vanilla, string vanillaName)
        {
            if (pawn.genes == null)
            {
                return false;
            }
            if (vanilla != null && pawn.genes.HasActiveGene(vanilla))
            {
                return true;
            }
            List<GeneDef> tuned = TunedAs(vanillaName);
            for (int i = 0; i < tuned.Count; i++)
            {
                if (pawn.genes.HasActiveGene(tuned[i]))
                {
                    return true;
                }
            }
            return false;
        }

        // The gene lists GenePartCovers takes (EarGenes, TailGenes) with the tuned genes drawn as theirs and those drawn as
        // a model file of that kind, so a content pack's part for a tuned gene is drawn in place of ours as
        // for the vanilla gene.
        internal static string[] WithTuned(string[] vanilla, GenePartKind kind)
        {
            return vanilla.Concat(TunedGeneParts.Where(kv => vanilla.Contains(kv.Value) || (IsModelFile(kv.Value) && KindOfModel(kv.Value) == kind))
                .Select(kv => kv.Key)).ToArray();
        }

        // The loaded genes of a mod that M3AT draws as its own parts, with the vanilla gene each is drawn as (for the
        // content switcher's notes).
        internal static List<KeyValuePair<GeneDef, string>> TunedGenesOf(ModContentPack mod)
        {
            List<KeyValuePair<GeneDef, string>> found = new List<KeyValuePair<GeneDef, string>>();
            foreach (KeyValuePair<string, string> kv in TunedGeneParts)
            {
                GeneDef d = DefDatabase<GeneDef>.GetNamedSilentFail(kv.Key);
                if (d != null && d.modContentPack == mod)
                {
                    found.Add(new KeyValuePair<GeneDef, string>(d, kv.Value));
                }
            }
            return found;
        }

        // Every loaded mod with a gene M3AT draws as its own part.
        internal static IEnumerable<ModContentPack> ModsWithTunedGenes()
        {
            return TunedGeneParts.Keys.Select(k => DefDatabase<GeneDef>.GetNamedSilentFail(k)).Where(d => d != null && d.modContentPack != null)
                .Select(d => d.modContentPack).Distinct();
        }
    }
}
