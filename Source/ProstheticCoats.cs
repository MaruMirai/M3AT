using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Bionic and archotech limbs drawn with a painted image (2026-12-14, Maru: the decals came out sparse on the v2 body's
    // longer limbs; "something like the fur coat or the Maru race's legs"). The images are race coats of their own,
    // coat_prosthetic_bionic.png and coat_prosthetic_archotech.png beside fur.png (anim_scripts/make_fur_texture.py
    // racecoat ... prosthetic_bionic / prosthetic_archotech): the whole body painted as that kind of limb is, plates, seams,
    // rivets, light strips or circuit traces running round and along the nearest arm or leg. ReadRaceCoats reads them as
    // copies of the coat; here each copy is lifted ProstheticLift off the skin, and drawn after the body (DrawBody, DrawCoat)
    // with only the triangles on a fitted bionic or archotech arm, hand, leg or foot (all three corners LimbShare or more on
    // its bones, OnLimbs), less those the clothes hide as they hide the body's (CoatTris), and no outline of its own (the
    // body's goes round it). The body under it is left plain skin (PaintOf, HasProstheticCoat), which shows past the image's cut-out edge.
    // With the images there the old decals are left off (Wounds.LimbDecals); without them, nothing changes.
    public sealed partial class SkinnedFigure
    {
        public const string ProstheticCoatPrefix = "prosthetic_";
        private const float ProstheticLift = 0.0025f;   // cells off the skin along its normal, so the image is drawn over the body's own surface

        private readonly Dictionary<(GarmentMask, int, int, int), int[]> prostheticTris = new Dictionary<(GarmentMask, int, int, int), int[]>();
        private readonly Dictionary<PieceMeshes, (GarmentMask, int, int, int)> prostheticSet = new Dictionary<PieceMeshes, (GarmentMask, int, int, int)>();
        private static readonly int[] NoTris = new int[0];

        // Whether this export has the images: the decals are then left off.
        public bool HasProstheticCoats
        {
            get { return raceCoats.ContainsKey(ProstheticCoatPrefix + "bionic") || raceCoats.ContainsKey(ProstheticCoatPrefix + "archotech"); }
        }

        // Whether a look (LimbLook) has its image in this export: the body under such a limb is then left skin (PaintOf).
        private bool HasProstheticCoat(int look)
        {
            return (look == (int)LimbLook.Bionic || look == (int)LimbLook.Archotech)
                && raceCoats.ContainsKey(ProstheticCoatPrefix + (look == (int)LimbLook.Bionic ? "bionic" : "archotech"));
        }

        // A prosthetic coat's copy lifted off the skin along its smooth normals (its own rest array: the copy shares the
        // coat's), so it is drawn over the body rather than fighting it for the same depth.
        private void LiftProstheticCoat(Piece copy)
        {
            Vector3[] rest = copy.rest;
            int[] tris = copy.tris;
            Vector3[] normal = new Vector3[rest.Length];
            for (int k = 0; k + 2 < tris.Length; k += 3)
            {
                Vector3 a = rest[tris[k]], b = rest[tris[k + 1]], c = rest[tris[k + 2]];
                Vector3 n = Vector3.Cross(b - a, c - a);
                normal[tris[k]] += n;
                normal[tris[k + 1]] += n;
                normal[tris[k + 2]] += n;
            }
            // Vertices split at the image's seams share a place: their normals summed by place, so a seam doesn't open.
            Dictionary<Vector3, Vector3> byPlace = new Dictionary<Vector3, Vector3>();
            for (int v = 0; v < rest.Length; v++)
            {
                Vector3 sum;
                byPlace.TryGetValue(rest[v], out sum);
                byPlace[rest[v]] = sum + normal[v];
            }
            Vector3[] lifted = new Vector3[rest.Length];
            for (int v = 0; v < rest.Length; v++)
            {
                Vector3 n = byPlace[rest[v]];
                lifted[v] = rest[v] + (n.sqrMagnitude > 1e-12f ? n.normalized * ProstheticLift : Vector3.zero);
            }
            copy.rest = lifted;
        }

        // Draws the bionic and archotech limbs' images over the body just drawn (DrawBody or DrawCoat; HideUnder first).
        internal void DrawProstheticCoats(Posed p, Vector3 position, float yaw, float size)
        {
            if (p.limbs == 0 || coatFrom == null || raceCoats.Count == 0)
            {
                return;
            }
            PieceMeshes body = Pose(p, 0);
            for (int look = (int)LimbLook.Bionic; look <= (int)LimbLook.Archotech; look++)
            {
                int limbs = 0;
                for (int slot = 0; slot < LimbBones.Length; slot++)
                {
                    int bits = p.limbs >> (slot * 4) & 15;
                    if (bits != 0 && (bits & LimbPeg) == 0 && (bits & 7) - 1 == look)
                    {
                        limbs |= bits << (slot * 4);
                    }
                }
                if (limbs == 0)
                {
                    continue;
                }
                int coat = RaceCoatPiece(ProstheticCoatPrefix + (look == (int)LimbLook.Bionic ? "bionic" : "archotech"));
                if (coat < 0)
                {
                    continue;
                }
                Piece g = pieces[coat];
                Material textured = TexturedMaterial(g);
                if (textured == null)
                {
                    continue;
                }
                PieceMeshes m = Pose(p, coat);
                (GarmentMask, int, int, int) key = (body.hidden, body.bare, limbs, p.tucked ? 1 : 0);
                (GarmentMask, int, int, int) had;
                if (!prostheticSet.TryGetValue(m, out had) || had != key)
                {
                    m.solid.SetTriangles(Tucked(p, ProstheticTris(body.hidden, body.bare, limbs), g), 0, false);
                    m.outline.SetTriangles(NoTris, 0, false);
                    prostheticSet[m] = key;
                }
                DrawMeshes(p, m, g.rest.Length, textured, position, yaw, size, Color.white, null, default(Color), null, default(Color), g.mean);
            }
        }

        // The coat's triangles on these prosthetic limbs (a corner ProstheticDrawnFrom or more on them: the image is cut out
        // at its edge, where ProstheticShare is, and the archotech's traces run out past it), less those the body leaves
        // out under the garments in mask.
        private int[] ProstheticTris(GarmentMask mask, int bare, int limbs)
        {
            (GarmentMask, int, int, int) key = (mask, bare, limbs, 0);
            int[] tris;
            if (prostheticTris.TryGetValue(key, out tris))
            {
                return tris;
            }
            float[] on = OnProstheticLimbs(pieces[0], limbs);
            int[] all = CoatTris(mask, null, bare, false);
            List<int> kept = new List<int>();
            for (int k = 0; k + 2 < all.Length; k += 3)
            {
                int a = coatFrom[all[k]], b = coatFrom[all[k + 1]], c = coatFrom[all[k + 2]];
                if (a < on.Length && b < on.Length && c < on.Length
                    && (on[a] >= ProstheticDrawnFrom || on[b] >= ProstheticDrawnFrom || on[c] >= ProstheticDrawnFrom))
                {
                    kept.Add(all[k]);
                    kept.Add(all[k + 1]);
                    kept.Add(all[k + 2]);
                }
            }
            tris = kept.ToArray();
            prostheticTris[key] = tris;
            return tris;
        }

        // The image's edge is where a whole limb has ProstheticShare of a vertex's weight (make_fur_texture.py's EDGE_SHARE),
        // cut out there in a clean curve with the body's own skin past it; triangles with a corner ProstheticDrawnFrom or
        // more on the limb (DRAWN_FROM) are drawn, so the curve isn't cut short by the triangles and the archotech's traces
        // can run out onto the skin (2026-12-15, Maru: a fade into the skin, tried first, looked worse).
        private const float ProstheticShare = 0.35f;
        private const float ProstheticDrawnFrom = 0.10f;
        // The v2 rig's helper bones that move an arm or a leg (RigProgram.cs, rig.txt) without being below its upper_arm or
        // thigh in the skeleton: the upper arm's rings and middle, the elbow's and knee's halves and creases, the forearm's
        // twist and roll. OnLimbs, going by the skeleton alone, left the top of an upper arm or thigh out.
        private static readonly string[] ArmHelpers = { "arm_", "elbow_", "fore_", "wrist_half" };
        private static readonly string[] LegHelpers = { "knee_" };

        // How much of each of a piece's vertices' weight is on the prosthetic limbs' bones, below a root in the skeleton or
        // one of its side's helpers by name.
        private float[] OnProstheticLimbs(Piece piece, int limbs)
        {
            bool[] bone = new bool[boneParent.Length];
            for (int slot = 0; slot < LimbBones.Length; slot++)
            {
                int b;
                if ((limbs >> (slot * 4) & 15) == 0 || !boneIndex.TryGetValue(LimbBones[slot], out b))
                {
                    continue;
                }
                bone[b] = true;
                string root = LimbBones[slot];
                string side = root.Substring(root.Length - 2);
                string[] helpers = root.StartsWith("upper_arm", StringComparison.Ordinal) ? ArmHelpers
                    : root.StartsWith("thigh", StringComparison.Ordinal) ? LegHelpers : null;
                if (helpers == null)
                {
                    continue;
                }
                foreach (KeyValuePair<string, int> named in boneIndex)
                {
                    if (!named.Key.EndsWith(side, StringComparison.Ordinal))
                    {
                        continue;
                    }
                    foreach (string h in helpers)
                    {
                        if (named.Key.StartsWith(h, StringComparison.Ordinal))
                        {
                            bone[named.Value] = true;
                        }
                    }
                }
            }
            for (int i = 0; i < boneOrder.Length; i++)
            {
                int b = boneOrder[i];
                bone[b] |= boneParent[b] >= 0 && bone[boneParent[b]];
            }
            int n = piece.rest.Length;
            float[] on = new float[n];
            for (int v = 0; v < n; v++)
            {
                float w = 0f;
                for (int k = piece.firstWeight[v]; k < piece.firstWeight[v + 1]; k++)
                {
                    w += bone[piece.weightBone[k]] ? piece.weight[k] : 0f;
                }
                on[v] = w;
            }
            return on;
        }
    }
}
