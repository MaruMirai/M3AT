using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;
using Verse;

namespace M3AT
{
    // The head size option (Settings.headRatios): how many heads tall a grown pawn stands, its height over its head's, chin
    // to crown. The same measure on every body, so 4.7 heads looks alike on the chibi and on a body style, where an amount
    // of the Shrinkhead key doesn't (each body is another height under the same head). Each body keeps its own choice, and
    // one with none stands at its own default: the chibi with its full head, a style with the head it was made with.
    // Saved as heads rather than as an amount of the key, so a player's choice stands if a body or its head is remade.
    // Before 2026-12-13 the option was the key's amount, for the chibi alone (WalkFigures.ConvertHeadShrink).

    // One body's heads tall for every hundredth of the Shrinkhead key, from none of it.
    internal sealed class HeadTable
    {
        private readonly float[] heads;
        public readonly float ownShrink;    // the key's amount the body is drawn at by default
        public readonly float mostShrink;   // and the most the option gives it

        private HeadTable(float[] heads, float ownShrink, float mostShrink)
        {
            this.heads = heads;
            this.ownShrink = ownShrink;
            this.mostShrink = mostShrink;
        }

        public float Own { get { return HeadsAt(ownShrink); } }
        public float Least { get { return heads[0]; } }
        public float Most { get { return HeadsAt(mostShrink); } }

        public float HeadsAt(float shrink)
        {
            float at = Mathf.Clamp(shrink * 100f, 0f, heads.Length - 1);
            int i = Mathf.Min((int)at, heads.Length - 2);
            return Mathf.Lerp(heads[i], heads[i + 1], at - i);
        }

        // The key's amount, in hundredths (as ShapeOf rounds it), that stands the body this many heads tall, as near as the
        // option lets it. More of the key is always more heads (Make turns away a body where it isn't).
        public float ShrinkAt(float tall)
        {
            int low = 0, high = Mathf.RoundToInt(mostShrink * 100f);
            while (low < high)
            {
                int mid = (low + high) / 2;
                if (heads[mid] < tall)
                {
                    low = mid + 1;
                }
                else
                {
                    high = mid;
                }
            }
            if (low > 0 && tall - heads[low - 1] < heads[low] - tall)
            {
                low--;
            }
            return low / 100f;
        }

        // From the body's rest vertices (with the style's moves, if it is one), the key's moves and which vertices are the
        // head's. Null if it can't be measured.
        public static HeadTable Make(IList<float> y, IList<float> shrinkMoves, IList<bool> head, float ownShrink, float mostShrink)
        {
            int steps = Mathf.RoundToInt(mostShrink * 100f) + 1;
            float[] heads = new float[steps];
            for (int s = 0; s < steps; s++)
            {
                float low = float.MaxValue, high = float.MinValue, chin = float.MaxValue;
                for (int i = 0; i < y.Count; i++)
                {
                    float at = y[i] + shrinkMoves[i] * (s / 100f);
                    low = Mathf.Min(low, at);
                    high = Mathf.Max(high, at);
                    if (head[i])
                    {
                        chin = Mathf.Min(chin, at);
                    }
                }
                if (chin >= high)
                {
                    return null;   // no head
                }
                heads[s] = (high - low) / (high - chin);
                if (s > 0 && heads[s] <= heads[s - 1])
                {
                    return null;
                }
            }
            return new HeadTable(heads, ownShrink, mostShrink);
        }
    }

    public sealed partial class SkinnedFigure
    {
        // The most of the Shrinkhead key the option gives: all of it on the chibi; on a style a fifth past its own head, so
        // it can go smaller than its default too. Raised from 1.2 to 1.45 (Maru, 2026-12-13); the headratio autotest saw no neck
        // showing at 1.2, and 1.45 is not yet checked.
        private const float StyleShrinkRoom = 1.45f;

        internal static float OptionMostShrink(bool style, float ownShrink)
        {
            return style ? Mathf.Max(1f, ownShrink * StyleShrinkRoom) : 1f;
        }

        private readonly Dictionary<string, HeadTable> headTables = new Dictionary<string, HeadTable>(StringComparer.OrdinalIgnoreCase);

        // The body's heads tall by the Shrinkhead key, worked out once; style null for the chibi. Null for a body without
        // the key or a head to measure.
        internal HeadTable HeadTableOf(string style)
        {
            style = HasStyle(style) ? style : "";
            lock (headTables)
            {
                HeadTable table;
                if (!headTables.TryGetValue(style, out table))
                {
                    table = MeasureHeadTable(style);
                    headTables[style] = table;
                }
                return table;
            }
        }

        private HeadTable MeasureHeadTable(string style)
        {
            Piece body = pieces[0];
            Vector3[] shrinkMoves, styled = null;
            if (!body.keys.TryGetValue(ShrinkKey, out shrinkMoves) || shrinkMoves.Length != body.rest.Length || body.firstWeight == null
                || style.Length > 0 && (!body.keys.TryGetValue(style, out styled) || styled.Length != body.rest.Length))
            {
                return null;
            }
            int n = body.rest.Length;
            float[] y = new float[n], moves = new float[n];
            bool[] head = new bool[n];
            for (int i = 0; i < n; i++)
            {
                y[i] = body.rest[i].y + (styled != null ? styled[i].y : 0f);
                moves[i] = shrinkMoves[i].y;
                head[i] = HeadShare(body, i) >= ChinShare;
            }
            float own = StyleShrink(style);
            return HeadTable.Make(y, moves, head, own, OptionMostShrink(style.Length > 0, own));
        }

        // The same tables read straight from skin.txt, by style name ("" the chibi), for the options window opened before
        // any pawn has been drawn (loading the whole chibi there would hold the main menu up). Empty if it can't be read.
        internal static Dictionary<string, HeadTable> HeadTablesFromFile(string skinPath)
        {
            Dictionary<string, HeadTable> tables = new Dictionary<string, HeadTable>(StringComparer.OrdinalIgnoreCase);
            List<float> y = new List<float>();
            List<string[]> weights = new List<string[]>();
            Dictionary<string, float[]> keys = new Dictionary<string, float[]>(StringComparer.OrdinalIgnoreCase);
            Dictionary<string, float> styles = new Dictionary<string, float>();
            float[] key = null;
            string headBone = null;
            foreach (string line in File.ReadLines(skinPath))
            {
                string[] p = line.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                if (p.Length < 2)
                {
                    continue;
                }
                switch (p[0])
                {
                    case "v": y.Add(Num(p[2])); break;
                    case "w": weights.Add(p); break;
                    case "head": headBone = p[1]; break;
                    case "key": keys[p[1]] = key = new float[y.Count]; break;
                    case "d": key[int.Parse(p[1], CultureInfo.InvariantCulture)] = Num(p[3]); break;
                    case "style":
                        int at = Array.IndexOf(p, "shrink");
                        styles[p[1]] = at > 0 && at + 1 < p.Length ? Num(p[at + 1]) : 0f;
                        break;
                }
            }
            float[] shrinkMoves;
            if (headBone == null || weights.Count != y.Count || !keys.TryGetValue(ShrinkKey, out shrinkMoves))
            {
                return tables;
            }
            bool[] head = new bool[y.Count];
            for (int i = 0; i < head.Length; i++)
            {
                float share = 0f;
                for (int k = 1; k + 1 < weights[i].Length; k += 2)
                {
                    share += weights[i][k] == headBone ? Num(weights[i][k + 1]) : 0f;
                }
                head[i] = share >= ChinShare;
            }
            tables[""] = HeadTable.Make(y, shrinkMoves, head, 0f, OptionMostShrink(false, 0f));
            foreach (KeyValuePair<string, float> style in styles)
            {
                float[] moves;
                if (!keys.TryGetValue(style.Key, out moves))
                {
                    continue;
                }
                float[] styled = new float[y.Count];
                for (int i = 0; i < styled.Length; i++)
                {
                    styled[i] = y[i] + moves[i];
                }
                tables[style.Key] = HeadTable.Make(styled, shrinkMoves, head, style.Value, OptionMostShrink(true, style.Value));
            }
            return tables;
        }
    }

    public static partial class WalkFigures
    {
        private static Dictionary<string, HeadTable> fileHeadTables;   // HeadTablesFromFile's, until the chibi loads

        // The body the head size option is for, as the options show it: the style chosen, or null for the chibi; and its
        // heads tall (null if they can't be measured: no option then).
        internal static HeadTable HeadTableForOptions(out string style)
        {
            style = SettingsMod.Settings.bodyStyle;
            if (skin != null)
            {
                style = skin.HasStyle(style) ? style : null;
                return skin.HeadTableOf(style);
            }
            if (fileHeadTables == null)
            {
                fileHeadTables = new Dictionary<string, HeadTable>();
                try
                {
                    string path = content != null ? Path.Combine(content.RootDir, Folder, "skin.txt") : null;
                    if (path != null && File.Exists(path))
                    {
                        fileHeadTables = SkinnedFigure.HeadTablesFromFile(path);
                    }
                }
                catch (Exception e)
                {
                    Log.Warning(Tag + "reading the head sizes from skin.txt failed: " + e.Message);
                }
            }
            style = !string.IsNullOrEmpty(style) && fileHeadTables.ContainsKey(style) ? style : null;
            HeadTable table;
            return fileHeadTables.TryGetValue(style ?? "", out table) ? table : null;
        }

        // The Shrinkhead amount the options give a grown pawn's head on a body (style null: the chibi's).
        internal static float HeadShrinkFor(string style)
        {
#if AUTOTEST
            if (HeadShrinkForTest >= 0f)
            {
                return HeadShrinkForTest;
            }
#endif
            if (skin == null)
            {
                return 0f;
            }
            HeadTable table = skin.HeadTableOf(style);
            float heads = SettingsMod.Settings != null ? SettingsMod.Settings.HeadRatio(style) : -1f;
            return heads > 0f && table != null ? table.ShrinkAt(heads) : skin.StyleShrink(style);
        }
#if AUTOTEST
        internal static float HeadShrinkForTest = -1f;   // an amount of the Shrinkhead key for every body in place of the options' head size (the tests that go by the key); -1 for none

        internal static void ConvertHeadShrinkForTest()
        {
            ConvertHeadShrink();
        }

        internal static Dictionary<string, HeadTable> HeadTablesFromFileForTest()
        {
            return SkinnedFigure.HeadTablesFromFile(Path.Combine(content.RootDir, Folder, "skin.txt"));
        }
#endif

        // Once, for a file from when the option was an amount of the Shrinkhead key: the heads tall the chibi stood at that
        // amount, so its pawns look as they did. Styles are left at their own heads, which the old option never changed. Run
        // when the chibi loads, after ConvertKeptHeight, which needs the old amount. Saved with the options next time they
        // are; until then each launch works it out again from the same file.
        private static void ConvertHeadShrink()
        {
            Settings s = SettingsMod.Settings;
            HeadTable table = s != null && s.headShrink > 0f ? skin.HeadTableOf(null) : null;
            if (table == null)
            {
                return;
            }
            if (s.HeadRatio(null) <= 0f)   // (else the slider was moved before the chibi loaded)
            {
                s.SetHeadRatio(null, table.HeadsAt(Mathf.Clamp01(s.headShrink)));
                Log.Message(Tag + "head shrink " + s.headShrink.ToString("0.00") + " is now a head ratio of " + s.HeadRatio(null).ToString("0.00") + " heads tall.");
            }
            s.headShrink = 0f;
        }
    }
}
