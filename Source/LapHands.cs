using System.Collections.Generic;
using UnityEngine;

namespace M3AT
{
    // Sat with the hands in the lap (the sit's palms on the thighs, walk.SIT_PALM), the hands kept on top of the thighs.
    // The sit was posed on the bare base body, whose thighs' tops stand 0.12 leg lengths over their bone line; a Fat
    // body's stand 0.2 over it (a Hulk's 0.13), so the fingers sank into them. Each hand is lifted by as much as its skin
    // lies under the top of the thigh skin straight below it, as skinned now (the CPU verts SeatOf has just worked out, so
    // this costs no more skinning), plus LapGap. Being measured, it does nothing where nothing is sunk: the base body's
    // hands, folded arms (sit~2), a meal raised to the mouth, a hand beside the thigh rather than over it.
    public sealed partial class SkinnedFigure
    {
        private const float LapCell = 0.015f;      // model units: the grid the thighs' tops are kept on, across x and z
        private const float LapGap = 0.003f;       // model units: kept between a hand's skin and the thigh's top
        private const float LapLiftMost = 0.07f;   // model units: a hand no more sunk than this is lifted; one further in is under the thigh, not on it
        private const byte LapHandL = 1, LapHandR = 2, LapLeg = 3;   // lapVerts

        private byte[] lapVerts;   // per body vertex: LapHandL, LapHandR (mostly the hand, finger or thumb bones), LapLeg (mostly a thigh, its helpers, or a shin), else 0
        private float[] lapTop;    // the grid: the highest leg skin in each cell (posed model space), NegativeInfinity for none

        // After SeatOf (its CPU verts for this pose), by w (how far it is sat). True if it moved a hand: call Reached once the
        // arms are done.
        public bool LapHands(Posed p, Matrix4x4 whole, float w)
        {
            if (w <= 0f)
            {
                return false;
            }
            Vector3[] verts = PosedOnCpu(p, 0).verts;
            if (lapVerts == null)
            {
                SortLapVerts();
            }
            int n = Mathf.Min(verts.Length, lapVerts.Length);
            float x0 = float.MaxValue, z0 = float.MaxValue, x1 = float.MinValue, z1 = float.MinValue;
            for (int i = 0; i < n; i++)
            {
                if (lapVerts[i] == LapLeg)
                {
                    x0 = Mathf.Min(x0, verts[i].x);
                    x1 = Mathf.Max(x1, verts[i].x);
                    z0 = Mathf.Min(z0, verts[i].z);
                    z1 = Mathf.Max(z1, verts[i].z);
                }
            }
            if (x0 > x1)
            {
                return false;
            }
            int across = Mathf.FloorToInt((x1 - x0) / LapCell) + 1, deep = Mathf.FloorToInt((z1 - z0) / LapCell) + 1;
            if (across * deep > 4096)
            {
                return false;   // (legs spread far wider than a sit's: not a lap)
            }
            if (lapTop == null || lapTop.Length < across * deep)
            {
                lapTop = new float[Mathf.Max(across * deep, 1024)];
            }
            for (int c = 0; c < across * deep; c++)
            {
                lapTop[c] = float.NegativeInfinity;
            }
            for (int i = 0; i < n; i++)
            {
                if (lapVerts[i] == LapLeg)
                {
                    int c = Mathf.FloorToInt((verts[i].z - z0) / LapCell) * across + Mathf.FloorToInt((verts[i].x - x0) / LapCell);
                    lapTop[c] = Mathf.Max(lapTop[c], verts[i].y);
                }
            }
            bool moved = false;
            for (int s = 0; s < 2; s++)
            {
                byte mark = s == 0 ? LapHandL : LapHandR;
                float lift = 0f;
                for (int i = 0; i < n; i++)
                {
                    if (lapVerts[i] != mark)
                    {
                        continue;
                    }
                    int cx = Mathf.FloorToInt((verts[i].x - x0) / LapCell), cz = Mathf.FloorToInt((verts[i].z - z0) / LapCell);
                    if (cx < 0 || cx >= across || cz < 0 || cz >= deep)
                    {
                        continue;
                    }
                    float need = lapTop[cz * across + cx] + LapGap - verts[i].y;
                    if (need > lift && need <= LapLiftMost)
                    {
                        lift = need;
                    }
                }
                if (lift > 1e-4f)
                {
                    ReachBy(p, whole, s == 0 ? "L" : "R", Vector3.up * lift, w);
                    moved = true;
                }
            }
            return moved;
        }

        private void SortLapVerts()
        {
            Piece body = pieces[0];
            int count = body.firstWeight.Length - 1;
            lapVerts = new byte[count];
            byte[] boneMark = new byte[boneHead.Length];
            foreach (KeyValuePair<string, int> pair in boneIndex)
            {
                string[] parts = pair.Key.Split('.');
                string limb = parts[0];
                bool left = parts.Length > 1 && parts[1] == "L";
                if (limb == "hand" || limb == "thumb")
                {
                    boneMark[pair.Value] = left ? LapHandL : LapHandR;
                }
                else if (limb == "thigh" || limb == "shin" || limb == "hip_half" || limb == "knee_half" || limb == "knee_crease")
                {
                    boneMark[pair.Value] = LapLeg;   // (the v2 rig's helpers carry much of the thigh's skin)
                }
            }
            for (int i = 0; i < count; i++)
            {
                float best = 0f;
                byte mark = 0;
                for (int k = body.firstWeight[i]; k < body.firstWeight[i + 1]; k++)
                {
                    if (body.weight[k] > best)
                    {
                        best = body.weight[k];
                        mark = boneMark[body.weightBone[k]];
                    }
                }
                lapVerts[i] = mark;
            }
        }
    }
}
