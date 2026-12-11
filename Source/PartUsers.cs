using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace M3AT
{
    // Who draws which of the animal parts (AnimalParts.cs): vanilla genes, other mods' genes, cat-like races and races with
    // models of their own. Any of them can use any part, by its file, or one of its shape keys as "<file>#<key>". A gene's
    // picture can pick another part or key than its gene's here (GenePictures.cs). A class of its own, not part of
    // WalkFigures, so that its tables are made before any of WalkFigures' that are made from them.
    internal static class PartUsers
    {
        // Vanilla's genes, in the order they are looked for.
        internal static readonly Dictionary<string, string> VanillaGenes = new Dictionary<string, string>
        {
            { "Ears_Cat", AnimalParts.CatEars },
            { "Ears_Pig", AnimalParts.PigEars },
            { "Ears_Floppy", AnimalParts.FloppyEars },
            { "Tail_Furry", AnimalParts.FurryTail },
            { "Tail_Smooth", AnimalParts.CatTail },
            { "Headbone_MiniHorns", AnimalParts.MiniHorns },
            { "Headbone_CenterHorn", AnimalParts.CenterHorns },
        };

        // Vanilla's genes whose part's file passes, in that order.
        internal static string[] VanillaWith(System.Func<string, bool> kind)
        {
            return VanillaGenes.Where(kv => kind(kv.Value)).Select(kv => kv.Key).ToArray();
        }

        // Other mods' genes: a part, or the vanilla gene each is taken as (TunedGenes.cs says how they differ).
        internal static readonly Dictionary<string, string> ModGenes = new Dictionary<string, string>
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
            { "AFU_HA_LoverlyCatEar", AnimalParts.CatEars + "#kiiro" },
            { "AFU_HA_LeopardCatEar", AnimalParts.CatEars + "#maru" },
            { "AFU_BA_CatTail", "Tail_Smooth" },
            { "AFU_BA_LovelyCatTail", "Tail_Smooth" },
            { "AFU_HA_FoxEar", AnimalParts.FoxEars },
            { "AFU_HA_ShortHairFoxEar", AnimalParts.FoxEars },
            { "AFU_BA_FoxTail", AnimalParts.FoxTail },
            { "AFU_BA_FluffyFoxTail", AnimalParts.FoxTail },
            { "AFU_HA_RatEar", AnimalParts.RatEars },
            { "AFU_BA_RatTail", AnimalParts.RatTail },
            { "AFU_BA_NineTailedFox", AnimalParts.FoxTail },
            // The rest as models made after their pictures (anim_scripts/make_gene_parts.py); "#<key>" one of a file's shape keys.
            { "AFU_HA_LongHairRabbitEar", AnimalParts.RabbitEars + "#shaggy" },
            { "AFU_HA_ShortHairRabbitEar", AnimalParts.RabbitEars },
            { "AFU_HA_LoverlyRabbitEar", AnimalParts.RabbitEars + "#lean" },
            { "AFU_HA_DwarfRabbitEar", AnimalParts.RabbitEars + "#dwarf" },
            { "AFU_HA_DeerEar", AnimalParts.DeerEars },
            { "AFU_HA_LovelyDeerEar", AnimalParts.DeerEars + "#small" },
            { "AFU_HA_GoblinEar", AnimalParts.GoblinEars },
            { "AFU_HA_MerfolkEar", AnimalParts.FinEars },
            { "AFU_BA_RabbitTail", AnimalParts.RabbitTail },
            { "AFU_BA_LovelyRabbitTail", AnimalParts.RabbitSmallTail },
            { "AFU_BA_DeerTail", AnimalParts.DeerTail },
            { "AFU_BA_LionTail", AnimalParts.LionTail },
            { "AFU_BA_LovelyDevilTail", AnimalParts.DevilTail },
            { "AFU_BA_PigTail", AnimalParts.PigTail },
            { "AFU_BA_SmoothLizardTail", AnimalParts.LizardTail },
            { "AFU_BA_SpikedLizardTail", AnimalParts.LizardSpikedTail },
            { "AFU_BA_SnakeTail", AnimalParts.SnakeTail },
            { "AFU_HA_SpikedHorn", AnimalParts.SpikedHorns },
            { "AFU_HA_DemonHorn", AnimalParts.DemonHorns },
            // Vanilla Races Expanded - Insector (vanillaracesexpanded.insector; 2026-12-10): its spelopede horn, one horn up
            // from the forehead, built from its picture stood clear above the head; as the centre horn. Its megaspider
            // horns, two wide horns curving up and out, as the demon horns. Each in its cosmetic and evolution gene.
            { "VRE_SpelopedeHorn", AnimalParts.CenterHorns },
            { "VRE_SpelopedeHorn_Cosmetic", AnimalParts.CenterHorns },
            { "VRE_MegaspiderHorns", AnimalParts.DemonHorns },
            { "VRE_MegaspiderHorns_Cosmetic", AnimalParts.DemonHorns },
            // Alpha Genes (sarg.alphagenes; 2026-12-10 night): most of its parts are named as what they are and taken by
            // GeneMatcher's words. Two it can't place, by their pictures: the radyak ears stand tall and upright with
            // rounded tips, as the lean rabbit ears do; its ear wings are small membranes at the side of the head, the fin
            // ears. Its single ear, nereid (fish) tail, tentacles and eldritch horns are left built from their pictures.
            { "AG_RadYakEars", AnimalParts.RabbitEars + "#lean" },
            { "AG_EarWings", AnimalParts.FinEars },
        };

        internal sealed class CatLike
        {
            public string ears, tail;   // tail: null for the cat tail (or the pawn's gene's)
        }

        // The races whose ears and tail have been looked at and are cat-like enough to be drawn as gene ears and tails are,
        // in place of their add-ons (HairBuilder.CatLikeAddon). Any race with an ear or tail add-on would get them
        // otherwise, which for rabbit or fox ears or a lizard's tail would look like poor support rather than a stand-in,
        // so a race not here keeps neither until it is checked. Maru's tail: the cat tail 1.3 times as long, 1.55 as thick
        // and curled up at the end, a snow leopard's (anim_scripts/make_long_tail.py).
        internal static readonly Dictionary<string, CatLike> CatLikeRaces = new Dictionary<string, CatLike>
        {
            { "Kiiro_Race", new CatLike { ears = AnimalParts.CatEars + "#kiiro" } },
            { "Maru", new CatLike { ears = AnimalParts.CatEars + "#maru", tail = AnimalParts.MaruTail } },
        };

        // The races with ears and tails of their own made for them (anim_scripts/make_race_parts.py), drawn in place of
        // those built from their sprites: each a race's defName, then its ears' and tail's files (null for none). Their
        // linings and tips are the parts' own (AnimalParts.LiningOf, TipOf).
        internal sealed class RaceModel
        {
            public string ears, tail;
            public string[] wings;   // left and right, for a race whose wings are body parts (Milira's, drawn by AncotLibrary's nodes)
            // The lean out (degrees, EarLeanOf) of the race's upright ears in its front pictures: an ear whose picture leans
            // out further rests leaned out by the difference. NaN: the model's own lean always (the race's art doesn't vary).
            public float earUpright = float.NaN;
        }

        internal static readonly Dictionary<string, RaceModel> Races = new Dictionary<string, RaceModel>
        {
            { "Ratkin", new RaceModel { ears = AnimalParts.RatEars, tail = AnimalParts.RatTail } },
            { "Wolfein_Race", new RaceModel { ears = AnimalParts.WolfEars, tail = AnimalParts.WolfTail } },
            // Miho's (Miho, the celestial fox): Wolfein's ears broader, shorter and more upright, its tail longer, bushier
            // and pointed (anim_scripts/make_miho_parts.py). The art has each ear upright (Ear1) or leaning out about 31
            // degrees (Ear), picked per ear, so many Miho have one ear tilted: earUpright 0 leans those.
            { "Alien_Miho", new RaceModel { ears = AnimalParts.FoxEars, tail = AnimalParts.FoxTail, earUpright = 0f } },
            { "Milira_Race", new RaceModel { wings = new[] { AnimalParts.FeatherWingL, AnimalParts.FeatherWingR } } },
        };
    }
}
