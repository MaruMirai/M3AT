using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Other mods' ear and tail genes drawn as one of M3AT's own gene parts, picked by hand from their pictures: each is
    // taken as the vanilla gene whose part it is drawn as (EarFileOf, HasCatTail, the furry tail), so it moves, hides and
    // colours as that one does, or drawn as one of M3AT's model files outright (a value with ".txt" in it: a race's ears
    // or tail in Models/chibi, the cat ears' variants "ears_cat.txt#<key>" among them), moved as the gene's ears and tail
    // are (EarFileOf, packTail in DrawCatTail) and coloured as the gene's own picture is (its colorType: the skin's or
    // the hair's, PartColourOf; or its own, GenePartColour), or one of its horns (Horns.cs). The table is PartUsers.ModGenes, the files AnimalParts. The
    // picture a pawn got can pick another model, lean its ears, or add horns or tails (GenePictures.cs). Shown in the content views as "Custom models" where M3AT has models made for the mod's genes, else "Automatched (tuned)" (BuiltPart.Status, HasCustomModels, RaceSupport.cs, ItemsWindow.cs). A gene not here and not
    // vanilla with parts of its own is built from its pictures, as a race's add-ons are (AddonParts.cs, BuiltGene).
    public static partial class WalkFigures
    {
        // For the autotest (M3AT_NO_GENE_MODELS=1): the parts as they were before make_gene_parts.py's models, for
        // before and after pictures. Those genes are built from their pictures again, and no picture picks a model.
        internal static void DropGeneModels()
        {
            foreach (string gene in PartUsers.ModGenes.Where(kv => (IsModelFile(kv.Value) && !AnimalParts.BeforeGeneModels(kv.Value))
                || kv.Key == "AFU_BA_NineTailedFox" || kv.Key == "AFU_HA_GnomeEar" || kv.Key == "AFU_HA_HalfDemonEar").Select(kv => kv.Key).ToList())
            {
                PartUsers.ModGenes.Remove(gene);
            }
            genePicturesFailed = true;
            modelGenes = null;
            customModelMods = null;
            tunedBy = null;
            earGenesTuned = tailGenesTuned = hornGenesTuned = null;
            builtGenes.Clear();
            anyBuiltGenes = -1;
        }

        // PartUsers.ModGenes changed (GeneMatcher.Apply): what was worked out from it is worked out again.
        internal static int GeneTablesVersion;   // raised at each change, for what lists the genes (RaceSupport.Rows)

        internal static void GeneTablesChanged()
        {
            GeneTablesVersion++;
            modelGenes = null;
            customModelMods = null;
            tunedBy = null;
            earGenesTuned = tailGenesTuned = hornGenesTuned = null;
            builtGenes.Clear();
            anyBuiltGenes = -1;
            raceParts.Clear();
            ForgetBuiltParts();
        }

        // Whether a PartUsers.ModGenes value is a model file (else a vanilla gene's defName), and if so whether ears.
        private static bool IsModelFile(string part)
        {
            return part.IndexOf(".txt", System.StringComparison.Ordinal) >= 0;
        }

        internal enum GenePartKind { Ears, Tail, Horns }

        private static GenePartKind KindOfModel(string file)
        {
            return AnimalParts.IsHorns(file) ? GenePartKind.Horns : AnimalParts.IsEars(file) ? GenePartKind.Ears : GenePartKind.Tail;
        }

        // What a tuned gene is drawn as, for the content switcher: the vanilla gene's label or the model's name.
        internal static string TunedPartLabel(string part)
        {
            string key;
            if (AnimalParts.Labels.TryGetValue(part, out key))
            {
                return key.Translate();
            }
            if (IsModelFile(part))
            {
                // A model with no name of its own: its file's name without the variant or ".txt" ("tail_wolf.txt#long"
                // as "tail wolf"), by the whole file's name where that has one.
                int hash = part.IndexOf('#');
                string file = hash >= 0 ? part.Substring(0, hash) : part;
                if (AnimalParts.Labels.TryGetValue(file, out key))
                {
                    return key.Translate();
                }
                return System.IO.Path.GetFileNameWithoutExtension(file).Replace('_', ' ');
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
                foreach (KeyValuePair<string, string> kv in PartUsers.ModGenes)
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
                if (all.TryGetValue(genes[i].def, out file) && KindOfModel(file) == kind && genes[i].Active && !GenePartOff(genes[i].def))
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
                foreach (KeyValuePair<string, string> kv in PartUsers.ModGenes)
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
                if (pawn.genes.HasActiveGene(tuned[i]) && !GenePartOff(tuned[i]))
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
            return vanilla.Concat(PartUsers.ModGenes.Where(kv => vanilla.Contains(kv.Value) || (IsModelFile(kv.Value) && KindOfModel(kv.Value) == kind))
                .Select(kv => kv.Key)).ToArray();
        }

        // The loaded genes of a mod that M3AT draws as its own parts, with the vanilla gene each is drawn as (for the
        // content switcher's notes).
        internal static List<KeyValuePair<GeneDef, string>> TunedGenesOf(ModContentPack mod)
        {
            List<KeyValuePair<GeneDef, string>> found = new List<KeyValuePair<GeneDef, string>>();
            foreach (KeyValuePair<string, string> kv in PartUsers.ModGenes)
            {
                GeneDef d = DefDatabase<GeneDef>.GetNamedSilentFail(kv.Key);
                if (d != null && d.modContentPack == mod)
                {
                    found.Add(new KeyValuePair<GeneDef, string>(d, kv.Value));
                }
            }
            return found;
        }

        private static Dictionary<ModContentPack, bool> customModelMods;

        // Whether M3AT has models made for a mod's genes (any of them drawn as one of its model files, as AFU's rabbit and
        // deer ears are, or the cat ears' Kiiro key), so the content views call all its genes Custom models, as they do
        // Kiiro's and Maru's parts. A mod whose genes only take a vanilla gene's part (War Dogs' dog ears as the floppy
        // ears) stays Mapped.
        internal static bool HasCustomModels(ModContentPack mod)
        {
            if (mod == null)
            {
                return false;
            }
            if (customModelMods == null)
            {
                customModelMods = new Dictionary<ModContentPack, bool>();
            }
            if (!customModelMods.TryGetValue(mod, out bool has))
            {
                has = TunedGenesOf(mod).Any(kv => IsModelFile(kv.Value) && !GeneMatcher.Matched(kv.Key.defName));   // not those matched by name
                customModelMods[mod] = has;
            }
            return has;
        }

        // Every loaded mod with a gene M3AT draws as its own part.
        internal static IEnumerable<ModContentPack> ModsWithTunedGenes()
        {
            return PartUsers.ModGenes.Keys.Select(k => DefDatabase<GeneDef>.GetNamedSilentFail(k)).Where(d => d != null && d.modContentPack != null)
                .Select(d => d.modContentPack).Distinct();
        }
    }
}
