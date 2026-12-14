using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Garments made on another body than the chibi's rest one, and garments drawn on one body only (Docs/Apparel.md,
    // "Made on another body"; dev_notes/apparel.md, "Made on and only on").
    //
    //   made_on Humanoid          modelled on a body style (its key whole, with its own head size, as the game draws it)
    //   made_on Hulk 1 Female 0.5 modelled on body keys at those amounts (a body style's name with no amount: the style)
    //   own_bodies Humanoid chibi its key lines of these names are its own places on those bodies (OwnPlaces), set by hand
    //                             in place of the fit's (on the chibi, a made_on garment's in place of BackToRest's)
    //   only_on Humanoid chibi    drawn only on these bodies: a body style, "chibi" for M3AT's own (no style), or a
    //                             content pack's packageId while its body mesh is in use; on any other, whatever would have
    //                             been drawn without the file (another garment, M3AT's own, a stand-in or a built hat)
    //
    // A made_on garment is worked back to the chibi's rest body as it loads (BackToRest): each vertex is moved by the move
    // of the body's surface under it from that body to the chibi's, so it keeps its distance off the skin; hard ones by
    // their bones (as FitKeys fits them), soft by the skin. It is then fitted as any garment, and its first made_on key
    // is set so that the mix it was made on gives back exactly the mesh as modelled (KeepMadeShape). So it looks as made
    // on that body and follows the chibi (and every other shape) by the fit, scaled down where that body is bigger.
    public sealed partial class SkinnedFigure
    {
        private const string ChibiBody = "chibi";   // only_on's name for M3AT's own body, with no body style

        // Apparel's garments drawn on some bodies only (only_on), by defName, in load order; kept out of garmentOf so that
        // on any other body the apparel goes on as if they weren't there.
        private readonly Dictionary<string, List<int>> onlyOnOf = new Dictionary<string, List<int>>();
        private bool anyOnlyOn;   // any garment or gene part has an only_on line

        // Whether any piece is drawn on some bodies only: if not, the pawn's body style needn't be asked.
        public bool HasOnlyOn
        {
            get { return anyOnlyOn; }
        }

        // Puts a just-read garment with an only_on line on its apparel's list (AddModGarments).
        private void AddOnlyOn(Piece g, int index)
        {
            anyOnlyOn = true;
            foreach (string def in g.defs)
            {
                List<int> list;
                if (!onlyOnOf.TryGetValue(def, out list))
                {
                    onlyOnOf[def] = list = new List<int>();
                }
                list.Add(index);
            }
        }

        // The garment drawn for this apparel on a pawn of this body style (null: M3AT's own body): one made for that body
        // only (only_on) if there is one and its pack is drawn, else GarmentOf's.
        public int GarmentOn(ThingDef def, string style)
        {
            if (anyOnlyOn && def != null && onlyOnOf.Count > 0)
            {
                int g = OnlyOnFor(def, def.defName, style);
                string adult;
                if (g < 0 && AdultOf.TryGetValue(def.defName, out adult))
                {
                    g = OnlyOnFor(def, adult, style);
                }
                if (g > 0)
                {
                    return g;
                }
            }
            return GarmentOf(def);
        }

        private int OnlyOnFor(ThingDef def, string defName, string style)
        {
            List<int> list;
            if (!onlyOnOf.TryGetValue(defName, out list))
            {
                return -1;
            }
            for (int i = 0; i < list.Count; i++)
            {
                int g = list[i];
                if (g > 0 && g < pieces.Length && OnBody(pieces[g], style)
                    && (pieces[g].owner == null || PackGarmentWanted(def, pieces[g].owner, g)))
                {
                    return g;
                }
            }
            return -1;
        }

        // Whether a piece is drawn on a pawn of this body style (null: M3AT's own body): always, without an only_on line.
        internal static bool OnBody(Piece p, string style)
        {
            if (p.onlyOn == null || p.onlyOn.Length == 0)
            {
                return true;
            }
            foreach (string name in p.onlyOn)
            {
                if (style != null ? string.Equals(name, style, StringComparison.OrdinalIgnoreCase) : string.Equals(name, ChibiBody, StringComparison.OrdinalIgnoreCase))
                {
                    return true;
                }
                if (name.IndexOf('.') > 0 && AddOns.ChangesBodyMesh(name) && !AddOns.IsOff(name) && ContentSources.UsesPack(name, ContentPart.BodyShape))
                {
                    return true;   // a pack's body mesh, in use (for every pawn: it changes the body as it is read)
                }
            }
            return false;
        }

        // The body a made_on line names, as body keys at amounts (the first is the one KeepMadeShape makes exact). A body
        // style's name alone is the style as the game draws it: its key whole, with ShrinkHead at its own head size.
        private List<KeyValuePair<string, float>> MadeOnMix(Piece g, Piece body)
        {
            List<KeyValuePair<string, float>> mix = new List<KeyValuePair<string, float>>();
            string[] p = g.madeOn;
            for (int i = 0; i < p.Length; i++)
            {
                string name = p[i];
                float amount = 1f;
                bool given = i + 1 < p.Length && float.TryParse(p[i + 1], NumberStyles.Float, CultureInfo.InvariantCulture, out amount);
                if (given)
                {
                    i++;
                }
                else
                {
                    amount = 1f;   // (TryParse sets it to 0 when it fails)
                }
                if (!given && string.Equals(name, ChibiBody, StringComparison.OrdinalIgnoreCase))
                {
                    continue;   // (the chibi's rest body: nothing to work back)
                }
                if (!body.keys.ContainsKey(name))
                {
                    throw new InvalidDataException("its made_on line names " + name + ", which this M3AT's body has not (no body style or body key of that name)");
                }
                if (given)
                {
                    mix.Add(new KeyValuePair<string, float>(name, amount));
                }
                else
                {
                    mix.AddRange(StyleMixOf(name, body));
                }
            }
            return mix;
        }

        // A body style as the game draws it, as body keys at amounts: its key whole, with ShrinkHead at its own head size
        // (a body key that is no style: that key whole).
        private List<KeyValuePair<string, float>> StyleMixOf(string style, Piece body)
        {
            List<KeyValuePair<string, float>> mix = new List<KeyValuePair<string, float>>();
            mix.Add(new KeyValuePair<string, float>(style, 1f));
            if (styleShrink.ContainsKey(style) && body.keys.ContainsKey(ShrinkKey) && StyleShrink(style) > 0f)
            {
                mix.Add(new KeyValuePair<string, float>(ShrinkKey, StyleShrink(style)));
            }
            return mix;
        }

        // A garment's own places on other bodies (own_bodies), by body ("chibi" for M3AT's own, else a body style's name
        // as the body has it): each of its v lines moved by its key line of that body's name. Made in the kit as a shape
        // key named for the body, so a maker can set by hand how it sits on the body it wasn't modelled on, where the fit
        // (or a made_on garment's work back to the chibi) doesn't suit it: armour round the Humanoid's narrower shoulders.
        // A body it names that this M3AT hasn't, or with no key line, is skipped with a note, and fitted as before.
        private Dictionary<string, Vector3[]> OwnPlaces(Piece g, Piece body)
        {
            Dictionary<string, Vector3[]> places = new Dictionary<string, Vector3[]>();
            if (g.ownBodies == null || g.baseName != null)
            {
                return places;
            }
            string madeOnStyle = g.madeOn != null && g.madeOn.Length == 1 ? g.madeOn[0] : null;
            foreach (string asked in g.ownBodies)
            {
                string name = asked;
                if (string.Equals(asked, ChibiBody, StringComparison.OrdinalIgnoreCase))
                {
                    name = ChibiBody;
                    if (g.madeOn == null)
                    {
                        continue;   // (made on the chibi: its v lines are its places there already)
                    }
                }
                else
                {
                    name = null;
                    foreach (string key in body.keys.Keys)
                    {
                        if (string.Equals(key, asked, StringComparison.OrdinalIgnoreCase) && styleShrink.ContainsKey(key))
                        {
                            name = key;
                        }
                    }
                    if (name == null)
                    {
                        Log.Message(Tag + "garment " + g.name + ": its own_bodies line names " + asked + ", which is no body style of this M3AT's; fitted there as any garment.");
                        continue;
                    }
                    if (madeOnStyle != null && string.Equals(name, madeOnStyle, StringComparison.OrdinalIgnoreCase))
                    {
                        continue;   // (made on it: drawn there as modelled anyway)
                    }
                }
                Vector3[] moves = null;
                foreach (KeyValuePair<string, Vector3[]> k in g.keys)
                {
                    if (string.Equals(k.Key, asked, StringComparison.OrdinalIgnoreCase))
                    {
                        moves = k.Value;
                    }
                }
                if (moves == null || moves.Length != g.rest.Length)
                {
                    Log.Message(Tag + "garment " + g.name + ": its own_bodies line names " + asked + ", but it has no key line of that name; fitted there as any garment.");
                    continue;
                }
                Vector3[] at = new Vector3[g.rest.Length];
                for (int i = 0; i < at.Length; i++)
                {
                    at[i] = g.rest[i] + moves[i];
                }
                places[name] = at;
            }
            return places;
        }

        // A made_on garment's rest from its own place on the chibi (own_bodies chibi), in place of BackToRest's: g.rest
        // becomes that place, its places as made are returned.
        private static Vector3[] OwnRest(Piece g, Vector3[] onChibi)
        {
            Vector3[] madeAs = g.rest;
            g.rest = onChibi;
            g.madeOnFitted = true;
            return madeAs;
        }

        // Works a made_on garment's mesh back from the body it was made on to the chibi's rest body: g.rest becomes its
        // rest place, its places as made are returned. thisBody: as FitToBody's (for its weights).
        private Vector3[] BackToRest(Piece g, Piece body, List<KeyValuePair<string, float>> mix, bool thisBody)
        {
            int bodyCount = body.rest.Length, count = g.rest.Length;
            // The made-on body's move from the rest body, and the part of it hard garments take as the flesh does.
            Vector3[] all = new Vector3[bodyCount], soft = new Vector3[bodyCount];
            foreach (KeyValuePair<string, float> k in mix)
            {
                Vector3[] d = body.keys[k.Key];
                bool asFlesh = Array.IndexOf(HardFitted, k.Key.ToLowerInvariant()) >= 0;
                for (int j = 0; j < bodyCount; j++)
                {
                    all[j] += d[j] * k.Value;
                    if (asFlesh)
                    {
                        soft[j] += d[j] * k.Value;
                    }
                }
            }
            Piece made = new Piece { rest = new Vector3[bodyCount], tris = body.tris };
            for (int j = 0; j < bodyCount; j++)
            {
                made.rest[j] = body.rest[j] + all[j];
            }
            Vector3[] madeNormal = Normals(made.rest, body.tris), restNormal = Normals(body.rest, body.tris);
            int[] over = new int[count];
            Vector3[] share = new Vector3[count];
            float[] gap = new float[count];
            bool[] outside = new bool[count];
            for (int i = 0; i < count; i++)
            {
                Vector3 on;
                gap[i] = Mathf.Sqrt(NearestTriangle(made, g.rest[i], out over[i], out on));
                int t = 3 * over[i];
                share[i] = Barycentric(g.rest[i], made.rest[body.tris[t]], made.rest[body.tris[t + 1]], made.rest[body.tris[t + 2]]);
                outside[i] = Vector3.Dot(SkinNormal(made, madeNormal, over[i], share[i]), g.rest[i] - on) > 0f;
            }
            g.hard = g.hardLine == 1 || (g.hardLine == -1 && g.boneName != null);
            Vector3[] back = new Vector3[count];
            if (g.hard)
            {
                // By its bones, as FitKeys moves a hard garment in a key: each bone's middle tied to the skin round it.
                // The body's weights under it are the same on any of its shapes, so they can be had from the made-on body.
                FitWeights(g, body, over, share, thisBody);
                Vector3[] byBones = new Vector3[bodyCount];
                for (int j = 0; j < bodyCount; j++)
                {
                    byBones[j] = all[j] - soft[j];
                }
                KeyValuePair<int, float>[][] anchors = BoneAnchors(g, body);
                Vector3[] moved = new Vector3[boneNames.Length];
                for (int b = 0; b < moved.Length; b++)
                {
                    moved[b] = AnchorMove(body, anchors[b], byBones);
                }
                for (int i = 0; i < count; i++)
                {
                    Vector3 m = Under(soft, body.tris, over[i], share[i]);
                    for (int k = g.firstWeight[i]; k < g.firstWeight[i + 1]; k++)
                    {
                        m += moved[g.weightBone[k]] * g.weight[k];
                    }
                    back[i] = m;
                }
            }
            else
            {
                for (int i = 0; i < count; i++)
                {
                    back[i] = Under(all, body.tris, over[i], share[i]);
                }
            }
            if (g.rigid)
            {
                Vector3 mean = Vector3.zero;
                for (int i = 0; i < count; i++)
                {
                    mean += back[i];
                }
                mean /= Mathf.Max(1, count);
                for (int i = 0; i < count; i++)
                {
                    back[i] = mean;
                }
            }
            Vector3[] madeAs = g.rest;
            Vector3[] rest = new Vector3[count];
            int pushed = 0;
            for (int i = 0; i < count; i++)
            {
                rest[i] = madeAs[i] - back[i];
                if (g.hard || !outside[i] || gap[i] < 1e-4f)
                {
                    continue;
                }
                // Outside the skin as made, so outside it at rest too, as far off as it was (where the rest body is fuller
                // than the one it was made on, the skin's move under it can leave it inside).
                int t;
                Vector3 on;
                NearestTriangle(body, rest[i], out t, out on);
                int c = 3 * t;
                Vector3 s = Barycentric(rest[i], body.rest[body.tris[c]], body.rest[body.tris[c + 1]], body.rest[body.tris[c + 2]]);
                Vector3 n = SkinNormal(body, restNormal, t, s);
                if (Vector3.Dot(n, rest[i] - on) < 0f)
                {
                    rest[i] = on + n * gap[i];
                    pushed++;
                }
            }
            g.rest = rest;
            g.madeOnFitted = true;
            if (pushed > 0)
            {
                Log.Message(Tag + "garment " + g.name + ": " + pushed + " of its vertices pushed back out of the rest body as it was worked back from the body it was made on.");
            }
            return madeAs;
        }

        // A body key's move (or any per-vertex move of the body) at a place over triangle tri with shares s.
        private static Vector3 Under(Vector3[] moves, int[] tris, int tri, Vector3 s)
        {
            int t = 3 * tri;
            return moves[tris[t]] * s.x + moves[tris[t + 1]] * s.y + moves[tris[t + 2]] * s.z;
        }

        // After FitKeys: the first made_on key takes whatever the fitted keys at the made_on amounts miss of the mesh as
        // modelled, so that on that body it is drawn exactly as made.
        private static void KeepMadeShape(Piece g, Vector3[] madeAs, List<KeyValuePair<string, float>> mix)
        {
            if (mix.Count == 0 || Mathf.Abs(mix[0].Value) < 1e-3f)
            {
                return;
            }
            int count = g.rest.Length;
            string first = mix[0].Key;
            Vector3[] had;
            Vector3[] key = g.keys.TryGetValue(first, out had) ? (Vector3[])had.Clone() : new Vector3[count];
            for (int i = 0; i < count; i++)
            {
                Vector3 drawn = g.rest[i];
                foreach (KeyValuePair<string, float> k in mix)
                {
                    Vector3[] d;
                    if (g.keys.TryGetValue(k.Key, out d))
                    {
                        drawn += d[i] * k.Value;
                    }
                }
                key[i] += (madeAs[i] - drawn) / mix[0].Value;
            }
            g.keys[first] = key;
        }
    }
}
