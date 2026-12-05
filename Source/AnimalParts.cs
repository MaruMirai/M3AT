using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace M3AT
{
    // The animal parts (ears, tails, wings, horns) in Models/chibi, and what each is like whoever draws it; who draws
    // which is PartUsers.cs. They all come from the rig's AnimalParts collection and are listed in
    // anim_scripts/animal_parts.py too: the mesh Rat_Ears is ears_rat.txt, the kind first. A part's shape key applied in
    // full is "<file>#<key>".
    internal static class AnimalParts
    {
        internal const string CatEars = "ears_cat.txt";
        internal const string PigEars = "ears_pig.txt";
        internal const string FloppyEars = "ears_floppy.txt";
        internal const string RatEars = "ears_rat.txt";
        internal const string WolfEars = "ears_wolf.txt";
        internal const string FoxEars = "ears_fox.txt";
        internal const string RabbitEars = "ears_rabbit.txt";
        internal const string DeerEars = "ears_deer.txt";
        internal const string GoblinEars = "ears_goblin.txt";
        internal const string FinEars = "ears_fin.txt";
        internal const string CatTail = "tail_cat.txt";
        internal const string RatTail = "tail_rat.txt";
        internal const string WolfTail = "tail_wolf.txt";
        internal const string FoxTail = "tail_fox.txt";
        internal const string FurryTail = "tail_furry.txt";
        internal const string MaruTail = "tail_maru.txt";
        internal const string RabbitTail = "tail_rabbit.txt";
        internal const string RabbitSmallTail = "tail_rabbit_small.txt";
        internal const string DeerTail = "tail_deer.txt";
        internal const string LionTail = "tail_lion.txt";
        internal const string DevilTail = "tail_devil.txt";
        internal const string PigTail = "tail_pig.txt";
        internal const string LizardTail = "tail_lizard.txt";
        internal const string LizardSpikedTail = "tail_lizard_spiked.txt";
        internal const string SnakeTail = "tail_snake.txt";
        internal const string FeatherWingL = "wing_feather_L.txt";
        internal const string FeatherWingR = "wing_feather_R.txt";
        internal const string MembraneWingL = "wing_membrane_L.txt";   // other mods' bat, demon and dragon wings (GeneMatcher.MembraneWings)
        internal const string MembraneWingR = "wing_membrane_R.txt";
        internal const string SpikedHorns = "horns_spiked.txt";
        internal const string SpikedRightHorns = "horns_spiked_right.txt";
        internal const string DemonHorns = "horns_demon.txt";
        internal const string Antlers = "horns_antlers.txt";
        internal const string MiniHorns = "horns_mini.txt";
        internal const string CenterHorns = "horns_center.txt";
        internal const string AntlersSmall = "horns_antlers_small.txt";

        internal static bool IsEars(string file)
        {
            return file.StartsWith("ears_", StringComparison.Ordinal);
        }

        internal static bool IsTail(string file)
        {
            return file.StartsWith("tail_", StringComparison.Ordinal);
        }

        internal static bool IsHorns(string file)
        {
            return file.StartsWith("horns_", StringComparison.Ordinal);
        }

        // The files' names before December 2026. Content packs give a file's name relative to Models/chibi (ExpansionApi),
        // and published ones return "ears.txt" from their patches on EarFileOf (the Miho and Wolfein packs), so the old
        // names go on working: leave them here.
        private static readonly Dictionary<string, string> OldNames = new Dictionary<string, string>
        {
            { "ears.txt", CatEars },
            { "race_ratkin_ears.txt", RatEars },
            { "race_wolfein_ears.txt", WolfEars },
            { "race_miho_ears.txt", FoxEars },
            { "gene_rabbit_ears.txt", RabbitEars },
            { "gene_deer_ears.txt", DeerEars },
            { "gene_goblin_ears.txt", GoblinEars },
            { "gene_merfolk_ears.txt", FinEars },
            { "tail.txt", CatTail },
            { "race_ratkin_tail.txt", RatTail },
            { "race_wolfein_tail.txt", WolfTail },
            { "race_miho_tail.txt", FoxTail },
            { "gene_rabbit_tail.txt", RabbitTail },
            { "gene_rabbit_small_tail.txt", RabbitSmallTail },
            { "gene_deer_tail.txt", DeerTail },
            { "gene_lion_tail.txt", LionTail },
            { "gene_devil_tail.txt", DevilTail },
            { "gene_pig_tail.txt", PigTail },
            { "gene_lizard_tail.txt", LizardTail },
            { "gene_lizard_spiked_tail.txt", LizardSpikedTail },
            { "gene_snake_tail.txt", SnakeTail },
            { "race_milira_wing_L.txt", FeatherWingL },
            { "race_milira_wing_R.txt", FeatherWingR },
        };

        // A part's file by its name now, any "#<key>" kept; anything else (a pack's own file, by its path) as it is.
        internal static string Current(string file)
        {
            int hash = file.IndexOf('#');
            string now;
            return OldNames.TryGetValue(hash >= 0 ? file.Substring(0, hash) : file, out now) ? (hash >= 0 ? now + file.Substring(hash) : now) : file;
        }

        // Where a part's file is: in folder (Models/chibi), or where its path says. A pack's path into our folder may
        // still have an old name, so one that isn't there is looked for by its name now.
        internal static string PathOf(string folder, string file)
        {
            string path = Path.Combine(folder, Current(file)), now;
            if (!File.Exists(path) && OldNames.TryGetValue(Path.GetFileName(path), out now))
            {
                string moved = Path.Combine(Path.GetDirectoryName(path), now);
                return File.Exists(moved) ? moved : path;
            }
            return path;
        }

        internal const string FluffyLining = "ear_fluffy.png", MouseLining = "ear_mouse.png";

        // The ears with a lining texture (EarLining.cs); the pig's are bare skin, as are files marked `plain` whatever this says.
        private static readonly Dictionary<string, string> LiningTextures = new Dictionary<string, string>
        {
            { CatEars, FluffyLining },
            { FloppyEars, FluffyLining },
            { WolfEars, FluffyLining },
            { FoxEars, FluffyLining },
            { RabbitEars, FluffyLining },
            { DeerEars, FluffyLining },
            { GoblinEars, FluffyLining },
            { FinEars, FluffyLining },
            { RatEars, MouseLining },
        };

        // The lining texture of the ears at this path, null for none. Only a file in our folder goes by its name now: a
        // pack's own can have one of these names (the Miho pack's ears_fox.txt) without being that part. A pack's file
        // named as one of ours was before December 2026 takes that one's lining, as it always has.
        internal static string LiningOf(string folder, string path)
        {
            string name = Path.GetFileName(path), lining;
            if (!string.Equals(Path.GetFullPath(Path.GetDirectoryName(path)), Path.GetFullPath(folder), StringComparison.OrdinalIgnoreCase))
            {
                if (name.StartsWith("gene_", StringComparison.Ordinal))
                {
                    return FluffyLining;
                }
                string now;
                name = OldNames.TryGetValue(name, out now) ? now : name == FloppyEars ? name : "";
            }
            return LiningTextures.TryGetValue(name, out lining) ? lining : null;
        }

        // A colour a part's inner vertices (the ears' lining, a tail's tip) are drawn in: from the skin's or the part's own
        // colour, this share of the way to colour. Set per part, so it is the same whoever draws the part (a race or a gene).
        internal sealed class Shade
        {
            public bool fromSkin;
            public Color colour;
            public float share;

            internal Color Of(Color part, Color skin)
            {
                Color c = Color.Lerp(fromSkin ? skin : part, colour, share);
                c.a = part.a;
                return c;
            }
        }

        // The ears' lining where it is a colour (ears with a fluffy lining texture are paled by the shader instead, from
        // the ears' own colour). Ears not here: the skin's, halfway to a soft pink (the pig's, the goblin's, the fin ears).
        private static readonly Shade EarLining = new Shade { fromSkin = true, colour = new Color(1f, 0.74f, 0.72f), share = 0.5f };
        private static readonly Dictionary<string, Shade> Linings = new Dictionary<string, Shade>
        {
            // Big round mouse ears: until December 2026 Ratkin's had this strong pink, and the AFU rat ear gene EarLining.
            { RatEars, new Shade { colour = new Color(1f, 0.55f, 0.55f), share = 0.9f } },
        };

        // A tail's or wing's tip (its inner vertices); a part not here has none.
        private static readonly Dictionary<string, Shade> Tips = new Dictionary<string, Shade>
        {
            { WolfTail, new Shade { colour = new Color(0.97f, 0.95f, 0.92f), share = 0.75f } },   // a pale tip
            { LionTail, new Shade { colour = Color.black, share = 0.66f } },                     // a dark tuft
            { LizardSpikedTail, new Shade { colour = Color.black, share = 0.58f } },             // dark spikes
            { FeatherWingL, new Shade { colour = new Color(0.82f, 0.84f, 0.9f), share = 0.35f } },
            { FeatherWingR, new Shade { colour = new Color(0.82f, 0.84f, 0.9f), share = 0.35f } },
        };

        private static string Bare(string file)
        {
            int cut = file.IndexOfAny(new[] { '#' });
            return cut >= 0 ? file.Substring(0, cut) : file;
        }

        internal static Color LiningColourOf(string file, Color part, Color skin)
        {
            Shade s;
            return (TestShade(file) ?? (Linings.TryGetValue(Bare(file), out s) ? s : EarLining)).Of(part, skin);
        }

        // Null: no tip of its own.
        internal static Color? TipOf(string file, Color part, Color skin)
        {
            Shade s = file != null ? TestShade(file) ?? (Tips.TryGetValue(Bare(file), out s) ? s : null) : null;
            return s != null ? s.Of(part, skin) : (Color?)null;
        }

        // For pictures to compare: M3AT_SHADE="ears_rat.txt=skin,1,0.74,0.72,0.5;..." (skin or part, the colour, the share)
        // in place of a part's lining or tip.
        private static Dictionary<string, Shade> testShades;

        private static Shade TestShade(string file)
        {
            if (testShades == null)
            {
                testShades = new Dictionary<string, Shade>();
                foreach (string one in (LaunchEnv.Get("M3AT_SHADE") ?? "").Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    string[] kv = one.Split('='), v = kv.Length == 2 ? kv[1].Split(',') : new string[0];
                    if (v.Length == 5)
                    {
                        System.Globalization.CultureInfo inv = System.Globalization.CultureInfo.InvariantCulture;
                        testShades[kv[0].Trim()] = new Shade { fromSkin = v[0].Trim() == "skin",
                            colour = new Color(float.Parse(v[1], inv), float.Parse(v[2], inv), float.Parse(v[3], inv)), share = float.Parse(v[4], inv) };
                    }
                }
            }
            Shade s;
            return testShades.Count > 0 && testShades.TryGetValue(Bare(file), out s) ? s : null;
        }

        // The content switcher's name for a model file a gene is drawn as (M3AT_Part*), by the file.
        internal static readonly Dictionary<string, string> Labels = new Dictionary<string, string>
        {
            { CatEars + "#kiiro", "M3AT_PartCatEarsPointed" },
            { CatEars + "#maru", "M3AT_PartCatEarsRounded" },
            { FoxEars, "M3AT_PartFoxEars" },
            { FoxTail, "M3AT_PartFoxTail" },
            { RatEars, "M3AT_PartRatEars" },
            { RatTail, "M3AT_PartRatTail" },
            { RabbitEars + "#shaggy", "M3AT_PartRabbitEarsShaggy" },
            { RabbitEars, "M3AT_PartRabbitEars" },
            { RabbitEars + "#lean", "M3AT_PartRabbitEarsLean" },
            { RabbitEars + "#dwarf", "M3AT_PartRabbitEarsDwarf" },
            { DeerEars, "M3AT_PartDeerEars" },
            { DeerEars + "#small", "M3AT_PartDeerEarsSmall" },
            { GoblinEars, "M3AT_PartGoblinEars" },
            { FinEars, "M3AT_PartFinEars" },
            { RabbitTail, "M3AT_PartRabbitTail" },
            { RabbitSmallTail, "M3AT_PartRabbitTailSmall" },
            { DeerTail, "M3AT_PartDeerTail" },
            { LionTail, "M3AT_PartLionTail" },
            { DevilTail, "M3AT_PartDevilTail" },
            { PigTail, "M3AT_PartPigTail" },
            { LizardTail, "M3AT_PartLizardTail" },
            { LizardSpikedTail, "M3AT_PartLizardTailSpiked" },
            { SnakeTail, "M3AT_PartSnakeTail" },
            { SpikedHorns, "M3AT_PartSpikedHorns" },
            { DemonHorns, "M3AT_PartDemonHorns" },
        };

        // Whether other mods' genes could be drawn as this part before make_gene_parts.py's models (the autotest's "before").
        internal static bool BeforeGeneModels(string file)
        {
            return file.StartsWith(CatEars, StringComparison.Ordinal) || file == FoxEars || file == FoxTail || file == RatEars || file == RatTail;
        }
    }
}
