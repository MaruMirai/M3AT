using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace M3AT
{
    // Clips another mod brings (ExpansionApi.AddClips), read into the chibi's own set after anim.txt. The file is in
    // anim.txt's form, written by export_frames.py's writer, and only its bone, keyed, clip, k and over lines are taken.
    // Its bones are matched to the chibi's by name: the turns are in model space, so a clip made on another rig with the
    // same bone names (the body until 2026-12-04, before the v2 body and its helper bones) still poses this one, its
    // feet perhaps a little off. A bone only the file has (that body's thumb.X.001) is dropped; a clip bone only the
    // chibi has turns with its parent; the rig's helpers rest on their parents until the rig moves them, as in ReadAnim.
    // A clip whose name the chibi already has is skipped, so an expansion can't change M3AT's own.
    public partial class SkinnedFigure
    {
        // The number of clips added, or -1 if the file doesn't fit this rig (logged by the caller). note: set when it
        // was made on another rig (bones matched by name), for the caller to log.
        public int AddClips(string path, out string problem)
        {
            string note;
            return AddClips(path, out problem, out note);
        }

        public int AddClips(string path, out string problem, out string note)
        {
            problem = note = null;
            List<int> fileBones = new List<int>();   // each of the file's bones: the chibi's bone by that name, -1 for none
            List<string> dropped = new List<string>();
            int keyed = -1;   // k lines a frame: every bone of the file's (-1), or its first keyed
            Dictionary<string, Clip> read = new Dictionary<string, Clip>();
            Dictionary<string, bool[]> given = new Dictionary<string, bool[]>();   // the chibi's bones each clip poses
            Dictionary<string, float[]> overs = new Dictionary<string, float[]>();
            Clip clip = null;
            bool[] has = null;
            int frame = 0, bone = 0, bones = boneHead.Length;
            bool sameOrder = true;
            foreach (string raw in File.ReadAllLines(path))
            {
                string[] p = raw.Trim().Split((char[])null, System.StringSplitOptions.RemoveEmptyEntries);
                if (p.Length == 0 || p[0].StartsWith("#"))
                {
                    continue;
                }
                if (p[0] == "bone")
                {
                    int b;
                    if (!boneIndex.TryGetValue(p[1], out b))
                    {
                        b = -1;
                        dropped.Add(p[1]);
                    }
                    sameOrder &= b == fileBones.Count;
                    fileBones.Add(b);
                }
                else if (p[0] == "keyed")
                {
                    keyed = int.Parse(p[1]);
                }
                else if (p[0] == "clip")
                {
                    if (fileBones.Count == 0)
                    {
                        problem = "it names no bones";
                        return -1;
                    }
                    int frames = int.Parse(p[2]);
                    clip = new Clip { turn = new Quaternion[frames][], head = new Vector3[frames][], seconds = p.Length > 3 ? Num(p[3]) : 0f };
                    for (int f = 0; f < frames; f++)
                    {
                        clip.turn[f] = new Quaternion[bones];
                        clip.head[f] = new Vector3[bones];
                        for (int b = 0; b < bones; b++)
                        {
                            clip.turn[f][b] = Quaternion.identity;
                            clip.head[f][b] = boneHead[b];
                        }
                    }
                    read[p[1]] = clip;
                    given[p[1]] = has = new bool[bones];
                    frame = bone = 0;
                }
                else if (p[0] == "k" && clip != null)
                {
                    if (bone == (keyed < 0 ? fileBones.Count : keyed))
                    {
                        frame++;
                        bone = 0;
                    }
                    int b = fileBones[bone];
                    if (b >= 0 && frame < clip.turn.Length)
                    {
                        clip.turn[frame][b] = new Quaternion(Num(p[2]), Num(p[3]), Num(p[4]), Num(p[1]));
                        clip.head[frame][b] = Vec(p, 5);
                        has[b] = true;
                    }
                    bone++;
                }
                else if (p[0] == "over")
                {
                    float[] over = new float[bones];
                    for (int f = 0; f < fileBones.Count && f + 2 < p.Length; f++)
                    {
                        if (fileBones[f] >= 0)
                        {
                            over[fileBones[f]] = Num(p[f + 2]);
                        }
                    }
                    overs[p[1]] = over;
                }
            }
            if (!sameOrder || fileBones.Count != bones)
            {
                note = "made on another rig (" + fileBones.Count + " bones, this one " + bones + "): its bones matched by name"
                    + (dropped.Count > 0 ? ", " + string.Join(", ", dropped.ToArray()) + " left out" : "");
            }
            List<string> added = new List<string>();
            foreach (KeyValuePair<string, Clip> pair in read)
            {
                if (clips.ContainsKey(pair.Key))
                {
                    continue;
                }
                bool[] posed = given[pair.Key];
                // Each bone's turn on top of its parent's, as ReadAnim keeps them. A bone the clip doesn't pose turns with
                // its parent (parents come first); a helper is then left at rest on it, for the rig.
                foreach (Quaternion[] turn in pair.Value.turn)
                {
                    Quaternion[] model = (Quaternion[])turn.Clone();
                    for (int b = 0; b < turn.Length; b++)
                    {
                        if ((!posed[b] || b >= keyedBones) && boneParent[b] >= 0)
                        {
                            model[b] = model[boneParent[b]];
                        }
                    }
                    for (int b = 0; b < turn.Length; b++)
                    {
                        if (b >= keyedBones || !posed[b])
                        {
                            turn[b] = Quaternion.identity;
                        }
                        else if (boneParent[b] >= 0)
                        {
                            turn[b] = Quaternion.Inverse(model[boneParent[b]]) * model[b];
                        }
                    }
                }
                float[] laid;
                if (overs.TryGetValue(pair.Key, out laid))
                {
                    pair.Value.over = laid;
                }
                clips[pair.Key] = pair.Value;
                added.Add(pair.Key);
            }
            // Variants (<clip>~2 ...) added, of clips from either file.
            foreach (string name in added)
            {
                int mark = name.IndexOf('~');
                if (mark > 0 && clips.ContainsKey(name.Substring(0, mark)))
                {
                    string own = name.Substring(0, mark);
                    int count;
                    variants.TryGetValue(own, out count);
                    variants[own] = Mathf.Max(count, 1) + 1;
                }
            }
            return added.Count;
        }
    }
}
