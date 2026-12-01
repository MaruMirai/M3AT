using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // A race whose body sprite has markings the chibi's plain skin would lose (Maru Race's snow-leopard fur from mid-thigh
    // down) is drawn with a race coat in place of the body: the Furskin coat's mesh and atlas with an image of its own,
    // coloured, white where it is plain skin (FurCoat.cs, ReadRaceCoats; painted by anim_scripts/make_fur_texture.py's
    // racecoat command into Models/chibi/coat_<name>.png). A gene can take it off, as the race's own sprite does
    // (Maru's Gene_Maru_nonfur, "Ancestral Form", draws Naked_FemaleN, without the fur).
    //
    // RaceCoatPainted (autotest and comparison) paints the same coat from the pawn's own body sprite instead
    // (SpriteClothes.cs, RaceSkinImageOf): the legs below the crotch as the sprite has them, divided by its skin colour.
    public static partial class WalkFigures
    {
        private sealed class RaceCoat
        {
            public string race;        // the race's defName
            public string unlessGene;  // a gene that takes the coat off (null: none)
            public string coat;        // coat_<coat>.png
        }

        private static readonly RaceCoat[] RaceCoatTable =
        {
            new RaceCoat { race = "Maru", unlessGene = "Gene_Maru_nonfur", coat = "maru" },
        };

        // A cat-like race's own tail (HairBuilder.CatLikeRaces, which takes the chibi's cat tail in place of its add-on):
        // a file in Models/chibi read as a content pack's tail is (CatTail.cs, packTail). Maru's: the cat tail 1.3 times as
        // long, 1.55 as thick and curled up at the end, a snow leopard's (anim_scripts/make_long_tail.py).
        private static readonly Dictionary<string, string> RaceTailFiles = new Dictionary<string, string> { { "Maru", "tail_maru.txt" } };

        // The colour a race's chibi ears and tail are drawn in, where its hair is painted in its own colours (base-channel
        // add-ons, drawn white: HairBuilder.UntintedHair) and the pawn's hair colour says nothing: its art's (Maru's pale
        // grey-white hair, tail and ears, read off its sprites, about 0.8 to 0.85 of white, a little blue).
        private static readonly Dictionary<string, Color> RacePartColours = new Dictionary<string, Color> { { "Maru", new Color(0.83f, 0.83f, 0.855f) } };

        internal static string RaceTailFile(Pawn pawn)
        {
            string file;
            return pawn != null && RaceTailFiles.TryGetValue(pawn.def.defName, out file) ? file : null;
        }

        // The colour the pawn's cat ears and tail are drawn in: its race's own (RacePartColours), else its hair's.
        internal static Color PartColourOf(Pawn pawn)
        {
            Color c;
            return pawn != null && RacePartColours.TryGetValue(pawn.def.defName, out c) ? c : HairColourOf(pawn);
        }

        // 0: the hand-made coat image; 1: painted from the pawn's body sprite (SpriteClothes.cs); 2: none, the plain body.
        internal static int RaceCoatMode;

        // The race coat's name for this pawn, or null.
        internal static string RaceCoatOf(Pawn pawn)
        {
            if (RaceCoatMode == 2 || pawn == null)
            {
                return null;
            }
            foreach (RaceCoat c in RaceCoatTable)
            {
                if (pawn.def.defName != c.race)
                {
                    continue;
                }
                if (c.unlessGene != null && pawn.genes != null && pawn.genes.GenesListForReading.Exists(g => g.Active && g.def.defName == c.unlessGene))
                {
                    return null;
                }
                return c.coat;
            }
            return null;
        }

        // The coat piece to draw this pawn's body with (-1: the plain body) and, painted from its sprite, the image to draw it
        // with (null: the coat's own). Until the painted image is made the plain body is drawn.
        private static int RaceCoatFor(SkinnedFigure skin, Pawn pawn, out SkinnedFigure.ClothImage art)
        {
            art = null;
            int coat = skin.RaceCoatPiece(RaceCoatOf(pawn));
            if (coat < 0 || RaceCoatMode != 1)
            {
                return coat;
            }
            art = skin.RaceSkinImageOf(coat, pawn);
            return art != null ? coat : -1;
        }
    }
}
