// Built hats kept on disk (2026-12-10): a hat takes 0.3-2 s to build (the painting most of it), on a background thread,
// and was built again every session, the stand-in drawn meanwhile. Kept at <config>/M3AT/hat_cache/hat_<key>.hat, the
// key a hash of everything the build depends on: the sprites as given (placed by the apparel's drawData and fitted to a
// race's head), the hat's name (its material), the body (its file's stamp), HatCacheVersion and the options and settings
// that change it. A file that doesn't read is built again and written over.
using System;
using System.IO;
using System.IO.Compression;
using UnityEngine;
using Verse;

namespace M3AT
{
    public sealed partial class SkinnedFigure
    {
        private const int HatCacheVersion = 1;   // raise when the hat build or its painting changes, so kept hats are built again
        internal static bool HatCacheOn = true;   // the harness turns it off

        private string HatCachePath(string name, HairBuilder.Sprites sp)
        {
            if (!HatCacheOn || sp == null || stamp == null)
            {
                return null;
            }
            try
            {
                ulong h = 14695981039346656037UL;
                Action<int> add = b => { h ^= (byte)b; h *= 1099511628211UL; };
                Action<string> addText = t => { foreach (char c in t) { add(c); add(c >> 8); } };
                addText(name + "|" + stamp + "|" + HatCacheVersion + "|" + HairBuilder.Version + "|" + PaintsHats + "|" + HatPaintAll + "|" + HatPaintSize
                    + "|" + HatSmooth + "|" + HatTriangles + "|" + HatOuterOnly + "|" + HatGrid + "|" + HatBrims);
                for (int v = 0; v < 4; v++)
                {
                    Color32[] px = sp.px[v];
                    add(px == null ? 0 : 1);
                    if (px == null || (v == 3 && px == sp.px[1]))
                    {
                        continue;
                    }
                    foreach (Color32 c in px)
                    {
                        add(c.r);
                        add(c.g);
                        add(c.b);
                        add(c.a);
                    }
                }
                return Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "hat_cache", "hat_" + h.ToString("x16") + ".hat");
            }
            catch (Exception)
            {
                return null;   // no config folder (the harness)
            }
        }

        private static Piece HatFromCache(string file, out Color32[] atlas)
        {
            atlas = null;
            if (!File.Exists(file))
            {
                return null;
            }
            try
            {
                using (BinaryReader r = new BinaryReader(new DeflateStream(File.OpenRead(file), CompressionMode.Decompress)))
                {
                    string name = r.ReadString();
                    int n = r.ReadInt32(), t = r.ReadInt32(), bone = r.ReadInt32();
                    Piece p = new Piece
                    {
                        name = name,
                        defs = new string[0],
                        groups = new string[0],
                        rest = new Vector3[n],
                        normal = new Vector3[n],
                        uvs = new Vector2[n],
                        tris = new int[t],
                        firstWeight = new int[n + 1],
                        weightBone = new int[n],
                        weight = new float[n],
                    };
                    for (int i = 0; i < n; i++)
                    {
                        p.rest[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                        p.normal[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                        p.uvs[i] = new Vector2(r.ReadSingle(), r.ReadSingle());
                        p.firstWeight[i + 1] = i + 1;
                        p.weightBone[i] = bone;
                        p.weight[i] = 1f;
                    }
                    for (int i = 0; i < t; i++)
                    {
                        p.tris[i] = r.ReadInt32();
                    }
                    p.mean = new Color(r.ReadSingle(), r.ReadSingle(), r.ReadSingle(), 1f);
                    int w = r.ReadInt32(), h = r.ReadInt32();
                    byte[] raw = r.ReadBytes(w * h * 4);
                    if (raw.Length != w * h * 4)
                    {
                        return null;
                    }
                    atlas = new Color32[w * h];
                    for (int i = 0; i < atlas.Length; i++)
                    {
                        atlas[i] = new Color32(raw[4 * i], raw[4 * i + 1], raw[4 * i + 2], raw[4 * i + 3]);
                    }
                    if (w == h && w != HairBuilder.Size)
                    {
                        paintedSide.Add(atlas, w);   // a painted hat's square image (AtlasSize)
                    }
                    return p;
                }
            }
            catch (Exception)
            {
                atlas = null;
                return null;
            }
        }

        private static void HatToCache(string file, Piece p, Color32[] atlas)
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                int w, h;
                AtlasSize(atlas, out w, out h);
                string temp = file + ".part";
                using (BinaryWriter wr = new BinaryWriter(new DeflateStream(File.Create(temp), CompressionLevel.Fastest)))
                {
                    wr.Write(p.name ?? "");
                    wr.Write(p.rest.Length);
                    wr.Write(p.tris.Length);
                    wr.Write(p.weightBone.Length > 0 ? p.weightBone[0] : 0);
                    for (int i = 0; i < p.rest.Length; i++)
                    {
                        wr.Write(p.rest[i].x); wr.Write(p.rest[i].y); wr.Write(p.rest[i].z);
                        Vector3 nm = p.normal != null ? p.normal[i] : Vector3.up;
                        wr.Write(nm.x); wr.Write(nm.y); wr.Write(nm.z);
                        wr.Write(p.uvs[i].x); wr.Write(p.uvs[i].y);
                    }
                    foreach (int t in p.tris)
                    {
                        wr.Write(t);
                    }
                    wr.Write(p.mean.r); wr.Write(p.mean.g); wr.Write(p.mean.b);
                    wr.Write(w);
                    wr.Write(h);
                    byte[] raw = new byte[atlas.Length * 4];
                    for (int i = 0; i < atlas.Length; i++)
                    {
                        raw[4 * i] = atlas[i].r; raw[4 * i + 1] = atlas[i].g; raw[4 * i + 2] = atlas[i].b; raw[4 * i + 3] = atlas[i].a;
                    }
                    wr.Write(raw);
                }
                if (File.Exists(file))
                {
                    File.Delete(file);
                }
                File.Move(temp, file);
            }
            catch (Exception)
            {
                // Not kept: built again next time.
            }
        }
    }
}
