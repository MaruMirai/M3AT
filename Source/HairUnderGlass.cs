using System;
using System.Collections.Generic;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Hair under a helmet's glass. A helmet that leaves the hair off but has a visor (glass lines) showed a bald head through
    // the glass (Heinrich, Discord, 2026-12-10). Under one the hair is drawn squashed inside it instead: each way out from the
    // head's middle, the hair between the skin and its outermost is scaled down to fit between the skin and a little inside
    // the helmet, so its layers keep their order (nothing flattened onto one surface to flicker) and a style keeps its parts
    // where there is room for them, pressed flat on the scalp where the helmet lies close. Where the shell is solid the hair
    // is hidden by it anyway; what shows is what is behind the glass. Hair below the helmet (a way out that never meets it)
    // is left as it was, so a long style hangs out under an open helmet. A 3D beard is squashed the same way.
    // Hoods (hide_hair squash, and hoods built from their sprites) are squashers too, with no glass: what shows is the hair
    // in the face's opening (the fringe) and below the hem (2026-12-12, Maru: hair showing from under hoods). Before, the
    // garment hood cut the hair at its rim (nothing showed in its face) and a built hood left it off.
    // Worked out once per style and helmet, at rest in the base shape, as HairUnderHat's tuck is: hair and helmets ride the
    // head bone, and the body keys move the vertices as they moved them before.
    public sealed partial class SkinnedFigure
    {
        private const int SquashAround = 72;   // ways round the head's middle the helmet, skin and hair are measured at
        private const int SquashUp = 36;       // and ways from straight up to straight down
        private const float SquashClear = 0.012f;   // cells inside the helmet's inside the hair's outermost is put
        private const float SquashLeast = 0.04f;    // the least share of its depth the hair keeps (where the helmet lies on the scalp)

        private GarmentMask hairSquashers;   // garments (bit g: garment g) that would leave the hair off but have glass, and hoods (hide_hair squash): squashed under them

        // Off at launch with M3AT_HAIR_UNDER_GLASS=0, or by the autotest, to compare with the old look (hair left off under
        // every full helmet).
        internal static bool UnderGlass = LaunchEnv.Get("M3AT_HAIR_UNDER_GLASS") != "0";

        // What a helmet is like each way out from the head's middle (SquashAround by SquashUp ways).
        private sealed class Bowl
        {
            public float[] inner = new float[SquashAround * SquashUp];   // how far out its inside is; PositiveInfinity: it isn't that way
            public float[] skin = new float[SquashAround * SquashUp];    // and the head's skin at its furthest
            // and whether hair that way can be seen: the nearest of the helmet there (or beside it) is its glass, or none
            // of it is there (hair hanging out below it). Hair behind the solid shell never shows, and pressed in under a
            // shell lying close on the head it came through it (the recon helmet's sides), so it is left out.
            public bool[] seen = new bool[SquashAround * SquashUp];
        }

        private readonly Dictionary<Piece, Bowl> bowls = new Dictionary<Piece, Bowl>();
        private readonly Dictionary<KeyValuePair<Piece, Piece>, Piece> squashed = new Dictionary<KeyValuePair<Piece, Piece>, Piece>();

        // Whether a garment in mask leaves the hair off altogether: one that hides it with no glass to see it through.
        public bool LeavesHairOff(GarmentMask mask)
        {
            return (mask & hairHiders & (UnderGlass ? ~hairSquashers : ~(GarmentMask)0)) != 0;
        }

        // The first garment in mask the hair is squashed under, or -1.
        private int SquasherIn(GarmentMask mask)
        {
            GarmentMask under = mask & hairSquashers;
            if (under == 0 || !UnderGlass)
            {
                return -1;
            }
            int g = 1;
            while ((under & GarmentBit(g)) == 0)
            {
                g++;
            }
            return g;
        }

        // Whether the beard stays on under this apparel though the game's rule leaves it off (SkinnedFigure.HidesBeard): one
        // of the garments it is worn as (worn[g], those in mask) squashes the hair under its glass.
        public bool BeardUnderGlass(GarmentMask mask, Apparel[] worn, Apparel apparel)
        {
            GarmentMask under = UnderGlass ? mask & hairSquashers : 0;
            for (int g = 1; under != 0 && g < pieces.Length && g <= MaxHiding && worn != null && g < worn.Length; g++)
            {
                if ((under & GarmentBit(g)) != 0 && worn[g] == apparel && pieces[g].visor != null)
                {
                    return true;
                }
            }
            return false;
        }

        // The beard to draw with the garments in mask worn: squashed under a helmet's glass if one is worn.
        private Piece WornBeard(Piece beard, GarmentMask mask)
        {
            int g = beard == null ? -1 : SquasherIn(mask);
            // Only under glass: a hood (hide_hair squash) leaves the beard as it was, as its cowl round the chin and neck
            // would hide it.
            return g < 0 || pieces[g].visor == null ? beard : SquashedUnder(beard, pieces[g]);
        }

        // A hair (or beard) piece squashed inside a helmet or hood (a garment's piece, or a built hat's), with its shell the
        // same way (cached).
        private Piece SquashedUnder(Piece hair, Piece helmet)
        {
            KeyValuePair<Piece, Piece> key = new KeyValuePair<Piece, Piece>(hair, helmet);
            Piece done;
            if (squashed.TryGetValue(key, out done))
            {
                return done;
            }
            Bowl bowl = BowlOf(helmet);
            // The hair's outermost each way, its shell's too: the outline is drawn from the shell, and a shell left standing
            // out past the helmet would draw its black edge over it.
            float[] outer = new float[SquashAround * SquashUp];
            Action<Vector3> outermost = point =>
            {
                float r;
                int b = SquashBin(point, out r);
                outer[b] = Mathf.Max(outer[b], r);
            };
            Sample(hair.rest, hair.tris, null, outermost);
            if (hair.shell != null)
            {
                Sample(hair.shell.rest, hair.shell.tris, null, outermost);
            }
            float[] share = SquashShares(bowl, outer);
            done = Squashed(hair, bowl, share);
            // No shell: drawn out by the outline's width, it came through the helmet's sides as flecks of its skin-coloured
            // edge, and through the glass it isn't needed; the hair is outlined from its own mesh.
            done.shell = null;
            if (squashed.Count > 256)
            {
                squashed.Clear();
            }
            squashed[key] = done;
            return done;
        }

        // The helmet's inside and the head's skin each way out from the head's middle.
        private Bowl BowlOf(Piece helmet)
        {
            Bowl bowl;
            if (bowls.TryGetValue(helmet, out bowl))
            {
                return bowl;
            }
            bowl = new Bowl();
            for (int b = 0; b < bowl.inner.Length; b++)
            {
                bowl.inner[b] = float.PositiveInfinity;
            }
            float[] glassInner = new float[bowl.inner.Length];
            for (int b = 0; b < glassInner.Length; b++)
            {
                glassInner[b] = float.PositiveInfinity;
            }
            List<int> solid = new List<int>(), glass = new List<int>();
            for (int k = 0; k + 2 < helmet.tris.Length; k += 3)
            {
                List<int> to = helmet.glass != null && k / 3 < helmet.glass.Length && helmet.glass[k / 3] ? glass : solid;
                to.Add(helmet.tris[k]);
                to.Add(helmet.tris[k + 1]);
                to.Add(helmet.tris[k + 2]);
            }
            Sample(helmet.rest, solid.ToArray(), null, point =>
            {
                float r;
                int b = SquashBin(point, out r);
                bowl.inner[b] = Mathf.Min(bowl.inner[b], r);
            });
            Sample(helmet.rest, glass.ToArray(), null, point =>
            {
                float r;
                int b = SquashBin(point, out r);
                glassInner[b] = Mathf.Min(glassInner[b], r);
            });
            float[] seen = new float[bowl.inner.Length];
            for (int b = 0; b < seen.Length; b++)
            {
                seen[b] = glassInner[b] <= bowl.inner[b] ? 1f : 0f;
                bowl.inner[b] = Mathf.Min(bowl.inner[b], glassInner[b]);
            }
            seen = Spread(seen, false);   // the glass's edge, and a way beside it
            float[] whole = Spread(bowl.inner, true);
            for (int b = 0; b < seen.Length; b++)
            {
                bowl.seen[b] = seen[b] > 0f || float.IsPositiveInfinity(whole[b]);
            }
            float[] skin = new float[bowl.skin.Length];
            Sample(pieces[0].rest, pieces[0].tris, OnHead(), point =>
            {
                float r;
                int b = SquashBin(point, out r);
                skin[b] = Mathf.Max(skin[b], r);
            });
            // A way between two of the helmet's sample points (a low-poly helmet's) takes the nearest round it; the skin the
            // furthest round it, as a point between the samples may stand that far out.
            bowl.inner = Spread(bowl.inner, true);
            bowl.skin = Spread(skin, false);
            if (bowls.Count > 64)
            {
                bowls.Clear();   // built hats come and go with the option and new builds
            }
            bowls[helmet] = bowl;
            return bowl;
        }

        // Each way, the least (inner) or most of it and the ways beside it; a way with nothing (PositiveInfinity for inner, 0
        // for the skin) takes what its neighbours have.
        private static float[] Spread(float[] values, bool least)
        {
            float[] spread = new float[values.Length];
            for (int u = 0; u < SquashUp; u++)
            {
                for (int a = 0; a < SquashAround; a++)
                {
                    float v = least ? float.PositiveInfinity : 0f;
                    for (int du = -1; du <= 1; du++)
                    {
                        int uu = u + du;
                        if (uu < 0 || uu >= SquashUp)
                        {
                            continue;
                        }
                        for (int da = -1; da <= 1; da++)
                        {
                            float n = values[uu * SquashAround + (a + da + SquashAround) % SquashAround];
                            v = least ? Mathf.Min(v, n) : Mathf.Max(v, n);
                        }
                    }
                    spread[u * SquashAround + a] = v;
                }
            }
            return spread;
        }

        // Each way, the share of its depth over the skin the hair keeps: 1 where it fits inside the helmet or the helmet isn't
        // that way, down to SquashLeast. The least of each way and the ways beside it, so a way the helmet lies close on pulls
        // its neighbours in too (no hair poking out between two measured ways).
        private static float[] SquashShares(Bowl bowl, float[] outer)
        {
            float[] share = new float[outer.Length];
            for (int b = 0; b < share.Length; b++)
            {
                float room = bowl.inner[b] - SquashClear - bowl.skin[b];
                float depth = outer[b] - bowl.skin[b];
                share[b] = float.IsPositiveInfinity(bowl.inner[b]) || depth <= room ? 1f
                    : depth <= 0f ? 1f : Mathf.Clamp(room / depth, SquashLeast, 1f);
            }
            return Spread(share, true);
        }

        // A copy of a piece with every vertex squashed along its way out from the head's middle (the share read between the
        // four ways round it, so neighbouring vertices are squashed alike).
        private Piece Squashed(Piece from, Bowl bowl, float[] share)
        {
            Piece p = from.Copy();
            p.material = from.material;
            p.mark = from.mark;
            p.rest = new Vector3[from.rest.Length];
            for (int i = 0; i < from.rest.Length; i++)
            {
                Vector3 point = from.rest[i];
                Vector3 way = point - faceCentre;
                float r = way.magnitude;
                if (r < 1e-4f)
                {
                    p.rest[i] = point;
                    continue;
                }
                float k = Between(share, bowl.skin, way / r, out float skin);
                float floor = skin + SkinClear;
                float drawn = r <= floor ? r : floor + (r - floor) * k;
                p.rest[i] = faceCentre + way * (drawn / r);
            }
            bool[] hidden = new bool[from.rest.Length];
            for (int i = 0; i < hidden.Length; i++)
            {
                float r;
                hidden[i] = !bowl.seen[SquashBin(from.rest[i], out r)];
            }
            List<int> tris = new List<int>(from.tris.Length);
            int wallsFrom = -1;
            for (int k = 0; k + 2 < from.tris.Length; k += 3)
            {
                if (k / 3 == from.wallsFrom)
                {
                    wallsFrom = tris.Count / 3;   // the walls' first, renumbered
                }
                if (!(hidden[from.tris[k]] && hidden[from.tris[k + 1]] && hidden[from.tris[k + 2]]))
                {
                    tris.Add(from.tris[k]);
                    tris.Add(from.tris[k + 1]);
                    tris.Add(from.tris[k + 2]);
                }
            }
            p.tris = tris.ToArray();
            p.wallsFrom = wallsFrom;
            // The head's shrink moves a place by (scale - 1) times its distance from the head's middle, so a place squashed
            // in takes that much less of its old place's move (as HairUnderHat's Clipped).
            p.keys = new Dictionary<string, Vector3[]>(StringComparer.OrdinalIgnoreCase);
            foreach (KeyValuePair<string, Vector3[]> key in from.keys)
            {
                if (!string.Equals(key.Key, ShrinkKey, StringComparison.OrdinalIgnoreCase))
                {
                    p.keys[key.Key] = key.Value;
                    continue;
                }
                Vector3[] moves = new Vector3[key.Value.Length];
                for (int i = 0; i < moves.Length; i++)
                {
                    moves[i] = key.Value[i] + (headScale - 1f) * (p.rest[i] - from.rest[i]);
                }
                p.keys[key.Key] = moves;
            }
            return p;
        }

        // The ways bin of a point, and its distance from the head's middle.
        private int SquashBin(Vector3 point, out float r)
        {
            Vector3 way = point - faceCentre;
            r = way.magnitude;
            if (r < 1e-6f)
            {
                return 0;
            }
            way /= r;
            int a = Mathf.Clamp((int)AroundOf(way), 0, SquashAround - 1);
            int u = Mathf.Clamp((int)UpOf(way), 0, SquashUp - 1);
            return u * SquashAround + a;
        }

        private static float AroundOf(Vector3 way)
        {
            float a = (Mathf.Atan2(way.z, way.x) / (2f * Mathf.PI) + 1f) % 1f * SquashAround;
            return a >= SquashAround ? 0f : a;
        }

        private static float UpOf(Vector3 way)
        {
            return Mathf.Acos(Mathf.Clamp(way.y, -1f, 1f)) / Mathf.PI * SquashUp;
        }

        // A share read between the ways round a way (unit), and the skin's furthest there (the most of those ways').
        private static float Between(float[] share, float[] skins, Vector3 way, out float skin)
        {
            float a = AroundOf(way) - 0.5f, u = Mathf.Clamp(UpOf(way) - 0.5f, 0f, SquashUp - 1.001f);
            int a0 = Mathf.FloorToInt(a), u0 = (int)u;
            float fa = a - a0, fu = u - u0;
            a0 = (a0 + SquashAround) % SquashAround;
            int a1 = (a0 + 1) % SquashAround, u1 = Mathf.Min(u0 + 1, SquashUp - 1);
            int i00 = u0 * SquashAround + a0, i01 = u0 * SquashAround + a1, i10 = u1 * SquashAround + a0, i11 = u1 * SquashAround + a1;
            skin = Mathf.Max(Mathf.Max(skins[i00], skins[i01]), Mathf.Max(skins[i10], skins[i11]));
            return Mathf.Lerp(Mathf.Lerp(share[i00], share[i01], fa), Mathf.Lerp(share[i10], share[i11], fa), fu);
        }

#if AUTOTEST
        // A mock-up of a helmet with a big face glass (Heinrich's, forehead to chin), to try the squash on: with
        // M3AT_TEST_GLASS=<garment name or apparel defName>, every triangle of that garment within M3AT_TEST_GLASS_DEGREES (default 60) of
        // ahead round the head's middle, and between 45 degrees below level and M3AT_TEST_GLASS_UP (50) above, becomes glass, and the body triangles it hid there are drawn again (the
        // skin behind clear glass would otherwise be a hole).
        private void TestGlassFront()
        {
            string name = LaunchEnv.Get("M3AT_TEST_GLASS");
            if (string.IsNullOrEmpty(name) || faceTris == null || faceTris.Length == 0)
            {
                return;
            }
            float degrees;
            if (!float.TryParse(LaunchEnv.Get("M3AT_TEST_GLASS_DEGREES") ?? "", System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out degrees))
            {
                degrees = 60f;
            }
            float cos = Mathf.Cos(degrees * Mathf.Deg2Rad);
            Piece body = pieces[0];
            Vector3 face = Vector3.zero;
            foreach (int f in faceTris)
            {
                face += body.rest[faceFrom[f]];
            }
            Vector3 ahead = face / faceTris.Length - faceCentre;
            ahead.y = 0f;
            ahead.Normalize();
            float up;
            if (!float.TryParse(LaunchEnv.Get("M3AT_TEST_GLASS_UP") ?? "", System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out up))
            {
                up = 50f;
            }
            // Within degrees of ahead round the head's vertical line, and from 45 degrees below level to up above it.
            Func<Vector3, bool> inFront = c =>
            {
                Vector3 d = c - faceCentre, flat = new Vector3(d.x, 0f, d.z);
                float rise = Mathf.Atan2(d.y, flat.magnitude) * Mathf.Rad2Deg;
                return flat.sqrMagnitude > 1e-8f && Vector3.Dot(flat.normalized, ahead) > cos && rise > -45f && rise < up;
            };
            for (int g = 1; g < pieces.Length; g++)
            {
                Piece p = pieces[g];
                if (!string.Equals(p.name, name, StringComparison.OrdinalIgnoreCase) && (p.defs == null || Array.IndexOf(p.defs, name) < 0))
                {
                    continue;
                }
                int count = p.tris.Length / 3, made = 0;
                bool[] glass = p.glass != null ? (bool[])p.glass.Clone() : new bool[count];
                for (int k = 0; k < count; k++)
                {
                    if (!glass[k] && inFront((p.rest[p.tris[3 * k]] + p.rest[p.tris[3 * k + 1]] + p.rest[p.tris[3 * k + 2]]) / 3f))
                    {
                        glass[k] = true;
                        made++;
                    }
                }
                p.glass = glass;
                p.shellTris = Kept(p.tris, glass);
                p.visor = VisorOf(p);
                List<int> hides = new List<int>(p.hides.Length);
                foreach (int k in p.hides)
                {
                    if (!inFront((body.rest[body.tris[3 * k]] + body.rest[body.tris[3 * k + 1]] + body.rest[body.tris[3 * k + 2]]) / 3f))
                    {
                        hides.Add(k);
                    }
                }
                Log.Message(Tag + "test glass: " + p.name + " given " + made + " more glass triangles, " + (p.hides.Length - hides.Count) + " body triangles under it drawn again");
                p.hides = hides.ToArray();
                return;
            }
            Log.Warning(Tag + "test glass: no garment named " + name);
        }
#endif
    }
}
