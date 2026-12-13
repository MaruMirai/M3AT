using System.Collections.Generic;
using RimWorld;
using Verse;

namespace M3AT
{
    // The screen-space outline's codes for a figure's garments (ScreenOutlines.cs, CodeOf), ranked inner to outer, so where
    // two garments meet at nearly one depth MarusEdge.frag.glsl puts the line on the inner one. By depth alone it fell on
    // whichever came out a hair nearer in the pose: a shirt's hem lies 0.002 model units over the trousers' crotch, and posed
    // the crotch came through, lined on the shirt's side as if it were on top (2026-12-12, Maru).
    public sealed partial class SkinnedFigure
    {
        private readonly List<int> edgeOrder = new List<int>();

        // How high on the body a garment reaches, for which goes over which where nothing else says: the trousers over the
        // boots, the shirt over the trousers (by its outermost group; unknown groups count as the torso).
        private static int EdgeHeight(ApparelProperties ap)
        {
            int most = -1;
            for (int i = 0; ap != null && ap.bodyPartGroups != null && i < ap.bodyPartGroups.Count; i++)
            {
                string name = ap.bodyPartGroups[i].defName;
                int h = name == "Feet" ? 0 : name == "Hands" ? 1 : name == "Legs" ? 2 : name == "Waist" ? 3
                    : name == "Neck" ? 5 : name == "UpperHead" || name == "FullHead" || name == "Eyes" || name == "Teeth" || name == "Mouth" ? 6 : 4;
                most = h > most ? h : most;
            }
            return most < 0 ? 4 : most;
        }

        // Whether garment h goes over garment g, as OverOf decides which hides which.
        private bool Covers(int h, int g, GarmentMask mask, Apparel[] worn)
        {
            return h != g && (mask & (GarmentBit(h))) != 0 && (NoHideMask & (GarmentBit(h))) == 0 && worn[h] != null && worn[g] != null
                && (worn[h] != worn[g] || IsSkirt(h) != IsSkirt(g) || pieces[h].underLegwear != pieces[g].underLegwear) && PieceGoesOver(h, g, worn[h].def.apparel, worn[g].def.apparel);
        }

        // Ranks the garments worn (as HideGarments is given them) by height, then outer layer, then moves any that OverOf
        // says goes over one ranked after it past that one (a skirt over the shirt tucked into it); the first five get the
        // clothes' codes in that order, the rest the outermost one (p.edgeKinds, read by Draw).
        private void OrderEdges(Posed p, GarmentMask mask, Apparel[] worn)
        {
            edgeOrder.Clear();
            for (int g = 1; g < pieces.Length && g <= MaxHiding; g++)
            {
                if ((mask & (GarmentBit(g))) != 0 && worn[g] != null)
                {
                    edgeOrder.Add(g);
                }
            }
            edgeOrder.Sort((a, b) =>
            {
                int c = EdgeHeight(worn[a].def.apparel).CompareTo(EdgeHeight(worn[b].def.apparel));
                if (c == 0)
                {
                    c = OuterLayer(worn[a].def.apparel).CompareTo(OuterLayer(worn[b].def.apparel));
                }
                return c != 0 ? c : a.CompareTo(b);
            });
            for (int pass = 0, moved = 1; moved > 0 && pass < 32; pass++)
            {
                moved = 0;
                for (int i = 0; i < edgeOrder.Count && moved == 0; i++)
                {
                    for (int j = edgeOrder.Count - 1; j > i; j--)
                    {
                        if (Covers(edgeOrder[i], edgeOrder[j], mask, worn) && !Covers(edgeOrder[j], edgeOrder[i], mask, worn))
                        {
                            int a = edgeOrder[i];
                            edgeOrder.RemoveAt(i);
                            edgeOrder.Insert(j, a);
                            moved = 1;
                            break;
                        }
                    }
                }
            }
            if (p.edgeKinds == null || p.edgeKinds.Length != pieces.Length)
            {
                p.edgeKinds = new int[pieces.Length];
            }
            System.Array.Clear(p.edgeKinds, 0, p.edgeKinds.Length);
            for (int i = 0; i < edgeOrder.Count; i++)
            {
                p.edgeKinds[edgeOrder[i]] = EdgeClothes + (i < ClothesKinds ? i : ClothesKinds - 1);
            }
        }

        // A garment's code kind as ranked, or the next in turn for a piece not ranked (the skeleton, a gene part).
        private static int EdgeKindOf(Posed p, int piece)
        {
            return p.edgeKinds != null && piece < p.edgeKinds.Length && p.edgeKinds[piece] > 0 ? p.edgeKinds[piece] : NextClothesKind();
        }
    }
}
