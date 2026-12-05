using System;
using System.Collections.Generic;
using System.Linq;
using Verse;

namespace M3AT
{
    // Other mods' gene parts matched to M3AT's own models by the words of their names (Maru, 2026-12-04), so a "vulpine
    // ears" or "gecko tail" gene is drawn as the fox ears or lizard tail rather than built from its pictures. Tried first
    // by shape (anim_scripts/gene_match/match.py): the right model's silhouette won for about a third of AFU's pictures,
    // though those models were made from them, as the 2D art and the chibi's models differ too much in proportion; the
    // names were right for 95 of 97, and matched 64 of 107 parts in 15 other gene mods, the rest left built (flesh bulbs,
    // tentacles, insect wings and the like, which no model is near). The rules are kept in step by hand with
    // anim_scripts/gene_match/namematch.py, which pictures every match (previews/gene_match/namematch_<kind>.png).
    //
    // Ears, tails and horns are added to PartUsers.ModGenes at startup (Apply), so they take the hand-mapped genes' whole
    // path: springs, the chibi's own ears hidden, colour by the gene's colorType, the content switcher, turning a part off.
    // Only a gene all of whose pictured nodes match the same model, so no part of it is lost. Wings (feathered: the Milira
    // race's model wings; membrane: bat, demon and dragon wings, make_gene_parts.py) are matched per node in
    // AddonParts.Gather (WingsOf below). The geneMatching option.
    internal static class GeneMatcher
    {
        internal const string FeatherWings = "wing_feather", MembraneWings = "wing_membrane";   // a pair: <name>_L.txt and _R.txt

        private sealed class Rule
        {
            public string[] anyOf;    // one of these words
            public string[] needs;    // and, if any, one of these
            public string model;      // a model file in Models/chibi ("#key" a variant) or a vanilla gene's defName
        }

        private static Rule R(string model, string[] anyOf, params string[] needs)
        {
            return new Rule { model = model, anyOf = anyOf, needs = needs };
        }

        // Per kind, in order: the first rule with a word among the part's words wins.
        private static readonly Dictionary<string, Rule[]> Rules = new Dictionary<string, Rule[]>
        {
            {
                "ear", new[]
                {
                    R(AnimalParts.RabbitEars + "#fold", new[] { "lop", "lopped", "floppy", "droopy" }, "rabbit", "bunny", "hare", "lagomorph"),
                    R(AnimalParts.RabbitEars + "#dwarf", new[] { "dwarf" }, "rabbit", "bunny"),
                    R(AnimalParts.RabbitEars, new[] { "rabbit", "bunny", "hare", "lagomorph", "leporine" }),
                    R(AnimalParts.FoxEars, new[] { "fox", "vulpine", "kitsune", "fennec", "bat" }),
                    R(AnimalParts.RatEars, new[] { "rat", "mouse", "murine", "rodent", "ratkin" }),
                    R("Ears_Floppy", new[] { "curly", "maltese", "floppy", "droopy", "lop", "lopped", "spaniel", "beagle" }),
                    R(AnimalParts.WolfEars, new[] { "wolf", "canine", "lupine", "dog", "jackal", "husky", "lycan", "lycanthrope", "werewolf", "animus", "furry" }),
                    R(AnimalParts.CatEars + "#maru", new[] { "leopard", "snow" }, "cat", "feline"),
                    R("Ears_Cat", new[] { "cat", "feline", "kitty", "lynx", "neko", "tiger", "lion" }),
                    R(AnimalParts.DeerEars, new[] { "deer", "cervine", "elk", "reindeer", "moose", "fawn" }),
                    R(AnimalParts.PigEars, new[] { "pig", "boar", "swine", "porcine", "hog", "pigskin" }),
                    R(AnimalParts.FinEars, new[] { "fin", "fins", "frilled", "frill", "merfolk", "mermaid", "nereid", "fish", "aquatic", "axolotl", "dragon", "draconic" }),
                    R(AnimalParts.GoblinEars, new[] { "goblin", "troll", "ogre", "orc", "large", "big", "great", "long" }),
                    R("Ears_Pointed", new[] { "elf", "elven", "pointed", "pointy", "dryad", "gnome", "fairy", "fae", "demon", "imp", "devil" }),
                }
            },
            {
                "tail", new[]
                {
                    R(AnimalParts.FoxTail, new[] { "fox", "vulpine", "kitsune", "fennec" }),
                    R(AnimalParts.WolfTail, new[] { "wolf", "canine", "lupine", "dog", "jackal", "husky", "lycan", "lycanthrope", "werewolf" }),
                    R(AnimalParts.RatTail, new[] { "rat", "mouse", "murine", "rodent", "ratkin" }),
                    R(AnimalParts.RabbitTail, new[] { "rabbit", "bunny", "hare", "lagomorph", "leporine" }),
                    R(AnimalParts.DeerTail, new[] { "deer", "cervine", "elk", "reindeer", "fawn" }),
                    R(AnimalParts.PigTail, new[] { "pig", "boar", "swine", "porcine", "hog", "curled", "curly", "pigskin" }),
                    R(AnimalParts.SnakeTail, new[] { "snake", "serpent", "naga", "lamia", "eel" }),
                    R(AnimalParts.LizardSpikedTail, new[] { "dragon", "draconic", "drakonori", "drake", "wyvern", "kobold", "dino", "spiked" }),
                    R(AnimalParts.LizardTail, new[] { "lizard", "gecko", "reptile", "reptilian", "saurid", "salamander", "iguana", "crocodile" }),
                    R(AnimalParts.DevilTail, new[] { "devil", "demon", "imp", "succubus", "incubus", "fiend" }),
                    R(AnimalParts.LionTail, new[] { "lion", "whip", "cow", "bovine", "ox", "elephant" }),
                    R("Tail_Furry", new[] { "furry", "fluffy", "squirrel", "bushy" }),
                    R("Tail_Smooth", new[] { "cat", "feline", "kitty", "lynx", "neko", "leopard", "tiger" }),
                    R(AnimalParts.RabbitSmallTail, new[] { "small", "stub", "stubby", "short" }),
                }
            },
            {
                "horn", new[]
                {
                    R(AnimalParts.Antlers, new[] { "antler", "antlers", "deer", "cervine", "elk", "reindeer", "moose" }),
                    R("horns_center.txt", new[] { "centre", "center", "single", "unicorn", "uni", "mono" }),
                    R(AnimalParts.DemonHorns + "#ram", new[] { "ram", "sheep", "goat", "devilsheep", "ovine", "caprine", "ibex", "rox" }),
                    R(AnimalParts.DemonHorns + "#back", new[] { "dragon", "draconic", "drakonori", "drake", "reptilian", "wyvern" }),
                    R(AnimalParts.SpikedHorns, new[] { "spiked", "spiky", "spike" }),
                    R("horns_mini.txt", new[] { "small", "young", "little" }, "jotun"),
                    R(AnimalParts.DemonHorns, new[] { "demon", "devil", "bull", "yak", "ox", "bovine", "cow", "buffalo", "bison", "minotaur", "bendy", "arching", "jotun" }),
                    R("horns_mini.txt", new[] { "oni", "small", "mini", "little", "nub", "nubs", "imp" }),
                }
            },
            {
                "wing", new[]
                {
                    R(FeatherWings, new[] { "feather", "feathered", "feathery", "angel", "angelic", "holy", "pegasus", "phoenix", "bird", "avian", "harpy", "fluffy" }),
                    R(MembraneWings, new[] { "bat", "demon", "demonic", "devil", "imp", "succubus", "dragon", "draconic", "drakonori", "drake", "wyvern", "hidebound", "membrane", "leathery", "vampire", "gargoyle" }),
                }
            },
        };

        // Words that keep a part out whatever else it says: more to it than one model, or nothing like an animal's part.
        private static readonly HashSet<string> Never = new HashSet<string>
        {
            "tentacle", "tentacles", "tentacled", "eldritch", "flesh", "crown", "quadruple", "quad", "chin", "malformed",
            "megaspider", "spelopede", "insect", "insectoid", "moth", "wasp", "bumbledrone", "drainer", "rainbow", "nereid",
        };

        private static readonly Dictionary<string, string> added = new Dictionary<string, string>();   // the genes Apply put in ModGenes
        private static bool applied;

        internal static bool On
        {
            get { return SettingsMod.Settings == null || SettingsMod.Settings.geneMatching; }
        }

        // What a part is by the words of its picture's file: ear, tail, horn, wing or null.
        private static string KindOf(List<string> fileWords)
        {
            foreach (string w in fileWords)
            {
                if (w == "ear" || w == "ears") return "ear";
                if (w == "tail" || w == "tails") return "tail";
                if (w == "wing" || w == "wings") return "wing";
                if (w == "horn" || w == "horns" || w == "antler" || w == "antlers" || w == "roothorns") return "horn";
            }
            return null;
        }

        private static string Match(string kind, HashSet<string> words)
        {
            Rule[] rules;
            if (kind == null || words.Overlaps(Never) || !Rules.TryGetValue(kind, out rules))
            {
                return null;
            }
            foreach (Rule r in rules)
            {
                if (r.anyOf.Any(words.Contains) && (r.needs.Length == 0 || r.needs.Any(words.Contains)))
                {
                    return r.model;
                }
            }
            return null;
        }

        private static string TexOf(PawnRenderNodeProperties p)
        {
            if (!string.IsNullOrEmpty(p.texPath))
            {
                return p.texPath;
            }
            return p.texPaths != null && p.texPaths.Count > 0 ? p.texPaths[0] : null;
        }

        // The model a gene's render node is drawn as, and its kind; null if none.
        private static string MatchNode(GeneDef gene, PawnRenderNodeProperties p, out string kind)
        {
            kind = null;
            string tex = TexOf(p);
            if (tex == null)
            {
                return null;
            }
            List<string> fileWords = HairBuilder.AddonWords(System.IO.Path.GetFileName(tex));
            kind = KindOf(fileWords);
            if (kind == null && gene.exclusionTags != null)
            {
                // As AddonParts.Gather tells an ear or a tail: by the vanilla ear and tail genes' exclusion tags.
                kind = gene.exclusionTags.Contains("Ears") ? "ear" : gene.exclusionTags.Contains("Tail") ? "tail" : null;
            }
            HashSet<string> words = new HashSet<string>(fileWords);
            words.UnionWith(HairBuilder.AddonWords(gene.defName));
            words.UnionWith(HairBuilder.AddonWords(gene.label ?? ""));
            return Match(kind, words);
        }

        // Puts the matched ears, tails and horns in PartUsers.ModGenes (or takes them out with the option off). Called at
        // startup and when the option changes; the caches built from ModGenes are dropped.
        internal static void Apply()
        {
            bool on = On;
            if (applied && on == (added.Count > 0))
            {
                return;
            }
            applied = true;
            try
            {
                foreach (string g in added.Keys)
                {
                    PartUsers.ModGenes.Remove(g);
                }
                added.Clear();
                if (on)
                {
                    foreach (GeneDef d in DefDatabase<GeneDef>.AllDefsListForReading)
                    {
                        if (d.renderNodeProperties == null || d.renderNodeProperties.Count == 0 || d.modContentPack == null || d.modContentPack.IsOfficialMod
                            || PartUsers.ModGenes.ContainsKey(d.defName))
                        {
                            continue;
                        }
                        string model = null;
                        bool all = true;
                        foreach (PawnRenderNodeProperties p in d.renderNodeProperties)
                        {
                            if (TexOf(p) == null)
                            {
                                continue;
                            }
                            string m = MatchNode(d, p, out string kind);
                            if (m == null || IsWings(m) || (model != null && m != model))
                            {
                                all = false;
                                break;
                            }
                            model = m;
                        }
                        if (all && model != null)
                        {
                            added[d.defName] = model;
                            PartUsers.ModGenes[d.defName] = model;
                        }
                    }
                    if (added.Count > 0)
                    {
                        Log.Message(WalkFigures.Tag + "matched " + added.Count + " gene parts of other mods to M3AT's models by their names: "
                            + string.Join(", ", added.Select(kv => kv.Key + " as " + kv.Value)));
                    }
                }
            }
            catch (Exception e)
            {
                Log.Warning(WalkFigures.Tag + "couldn't match other mods' gene parts to models, they are built from their pictures: " + e.Message);
            }
            WalkFigures.GeneTablesChanged();
        }

        internal static bool Matched(string geneDefName)
        {
            return added.ContainsKey(geneDefName);
        }

        internal static bool IsWings(string model)
        {
            return model == FeatherWings || model == MembraneWings;
        }

        // The wing models a gene is drawn with (FeatherWings or MembraneWings), null for none (for the content views).
        internal static string WingsOfGene(GeneDef gene)
        {
            if (gene == null || gene.renderNodeProperties == null)
            {
                return null;
            }
            foreach (PawnRenderNodeProperties p in gene.renderNodeProperties)
            {
                string w = WingsOf(gene, p);
                if (w != null)
                {
                    return w;
                }
            }
            return null;
        }

        // For AddonParts.Gather: the wing models a gene's render node is drawn as (FeatherWings or MembraneWings), null if
        // it isn't wings M3AT has a model for.
        internal static string WingsOf(GeneDef gene, PawnRenderNodeProperties p)
        {
            if (!On || gene == null || p == null)
            {
                return null;
            }
            try
            {
                string m = MatchNode(gene, p, out string _);
                return IsWings(m) ? m : null;
            }
            catch (Exception)
            {
                return null;
            }
        }
    }
}
