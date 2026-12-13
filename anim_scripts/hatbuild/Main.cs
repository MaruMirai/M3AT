// HatBuilder.cs run outside the game, so a hat built from its sprites can be looked at without starting it.
//
//   RimWorld.dll <chibi folder> <head prefix> <out folder> <name> <sprite prefix> [...]
//
// Each prefix names <prefix>_south.rgba, _east.rgba, _north.rgba (and _west.rgba), as anim_scripts/hair_sprites.py
// writes them (HairBuilder.Size square, RGBA, rows top first); <prefix>@<head prefix> fits a hat drawn for another
// head (a race's) to the human one first. The head is the one the hair builder fits sprites by.
// Writes body.obj (the chibi at rest) and, per hat, <name>.obj and <name>.png (its image), in the game's model space
// (+x the figure's right, +y up, +z the way it faces; render.py turns it into Blender's). Run by run.sh.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Runtime.Loader;
using System.Text;
using UnityEngine;

namespace M3AT
{
    public sealed partial class SkinnedFigure
    {
        internal static HairBuilder HarnessHatBuilder(string folder, out SkinnedFigure figure)
        {
            string skinPath = Path.Combine(folder, "skin.txt");
            SkinnedFigure s = new SkinnedFigure { folder = folder, stamp = Stamp(skinPath) };
            Piece body = s.ReadMesh(skinPath, true, new List<string>());
            bool turn = InsideOut(body.rest, body.tris);
            s.turnRound = turn;
            if (turn)
            {
                TurnRound(body.tris);
            }
            s.pieces = new[] { body };
            s.ReadAnim(Path.Combine(folder, "anim.txt"));
            s.ReadBoneNames(Path.Combine(folder, "anim.txt"));
            figure = s;
            return new HairBuilder(body.rest, body.tris, s.OnHead(), body.keys, turn, s.boneHead[s.headBone], "", false, s.Scalp(), s.OnArm(), s.faceFrame);
        }

        // M3AT_HAT_CACHE_TEST: the hat written to the disk cache's format and read back, compared.
        internal static string HarnessCacheRoundTrip(Piece hat, Color32[] atlas, string file)
        {
            HatToCache(file, hat, atlas);
            Color32[] back;
            Piece p = HatFromCache(file, out back);
            if (p == null)
            {
                return "cache: did not read back";
            }
            int w0, h0, w1, h1;
            AtlasSize(atlas, out w0, out h0);
            AtlasSize(back, out w1, out h1);
            bool same = p.rest.Length == hat.rest.Length && p.tris.Length == hat.tris.Length && back.Length == atlas.Length && w0 == w1 && h0 == h1;
            for (int i = 0; same && i < p.rest.Length; i++)
            {
                same = p.rest[i] == hat.rest[i] && p.uvs[i] == hat.uvs[i];
            }
            for (int i = 0; same && i < atlas.Length; i += 97)
            {
                same = atlas[i].r == back[i].r && atlas[i].a == back[i].a;
            }
            return "cache: " + (same ? "same" : "DIFFERENT") + ", " + new FileInfo(file).Length / 1024 + " KB, image " + w1 + "x" + h1;
        }

        internal Piece HarnessBody()
        {
            return pieces[0];
        }
    }

    internal static class HarnessMain
    {
        private static int Main(string[] argv)
        {
            AssemblyLoadContext.Default.Resolving += (context, name) =>
            {
                string[] where =
                {
                    "/home/t/.local/share/Steam/steamapps/workshop/content/294100/3819577715/1.7/Assemblies/",
                    "/home/t/.local/share/Steam/steamapps/workshop/content/294100/2009463077/1.7/Assemblies/",
                };
                foreach (string dir in where)
                {
                    string path = Path.Combine(dir, name.Name + ".dll");
                    if (File.Exists(path))
                    {
                        return context.LoadFromAssemblyPath(path);
                    }
                }
                return null;
            };
            try
            {
                return Run(argv);
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("hatbuild: " + e);
                return 1;
            }
        }

        private static void Knob(string name, Action<float> set)
        {
            string v = Environment.GetEnvironmentVariable(name);
            if (!string.IsNullOrEmpty(v))
            {
                set(float.Parse(v, CultureInfo.InvariantCulture));
            }
        }

        private static int Run(string[] args)
        {
            if (args.Length < 5 || (args.Length - 3) % 2 != 0)
            {
                Console.Error.WriteLine("usage: RimWorld.dll <chibi folder> <head prefix> <out folder> <name> <sprite prefix> [...]");
                return 2;
            }
            Knob("M3AT_HAT_GRID", x => SkinnedFigure.HatGrid = (int)x);
            Knob("M3AT_HAT_INSET", x => SkinnedFigure.HatInset = (int)x);
            Knob("M3AT_HAT_ROUND", x => SkinnedFigure.HatRound = x);
            Knob("M3AT_HAT_TRIS", x => SkinnedFigure.HatTriangles = (int)x);
            Knob("M3AT_HAT_EYE_LIFT", x => HairBuilder.HatEyeLift = x);
            Knob("M3AT_HAT_FACE_COVER", x => SkinnedFigure.FaceCover = x);
            Knob("M3AT_HAT_GAP", x => SkinnedFigure.HatGap = x);
            Knob("M3AT_HAT_CLEAR", x => SkinnedFigure.HatClear = x);
            Knob("M3AT_HAT_BRIM_THICK", x => SkinnedFigure.HatBrimThick = x);
            Knob("M3AT_HAT_BRIM_OVER", x => SkinnedFigure.BrimOverHead = x);
            Knob("M3AT_HAT_INNER_REACH", x => SkinnedFigure.HatInnerReach = x);
            Knob("M3AT_HAT_INNER_FACING", x => SkinnedFigure.HatInnerFacing = x);
            Knob("M3AT_HAT_PAINT", x => SkinnedFigure.HatPaint = x != 0f);
            Knob("M3AT_HAT_PAINT_ALL", x => SkinnedFigure.HatPaintAll = x != 0f);
            Knob("M3AT_HAT_PAINT_SIZE", x => SkinnedFigure.HatPaintSize = (int)x);
            SkinnedFigure.HatMaterial = Environment.GetEnvironmentVariable("M3AT_HAT_MATERIAL");
            Knob("M3AT_HAT_FACE_FRONT", x => SkinnedFigure.HatFaceFront = x);
            Knob("M3AT_HAT_SMOOTH", x => SkinnedFigure.HatSmooth = (int)x);
            Knob("M3AT_HAT_BRIM_FLAT", x => SkinnedFigure.BrimFlat = x);
            SkinnedFigure.HatCacheOn = false;   // every run builds afresh
            Knob("M3AT_HAT_OUTER", x => SkinnedFigure.HatOuterOnly = x != 0f);
            if (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("M3AT_HAT_DEBUG")) || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("M3AT_HAT_SAY")))
            {
                SkinnedFigure.HatSay = m => Console.WriteLine("  " + m);
            }
            SkinnedFigure.HatBrims = string.IsNullOrEmpty(Environment.GetEnvironmentVariable("M3AT_HAT_NO_BRIMS"));
            SkinnedFigure figure;
            HairBuilder frame = SkinnedFigure.HarnessHatBuilder(args[0], out figure);
            if (!frame.UseHead(Sprites(args[1])))
            {
                Console.Error.WriteLine("hatbuild: the head sprites are empty");
                return 1;
            }
            string outDir = args[2];
            Directory.CreateDirectory(outDir);
            // M3AT_HAT_DEBUG: each hat's voxels seen from the front and the side (the most in any line), the body's core grey.
            if (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("M3AT_HAT_DEBUG")))
            {
                SkinnedFigure.HatDebug = (name, occ, core, nx, ny, nz) =>
                {
                    int w = nx + 2 + nz;
                    Color32[] px = new Color32[w * ny];
                    for (int j = 0; j < ny; j++)
                    {
                        for (int i = 0; i < nx; i++)
                        {
                            int n = 0; bool c = false;
                            for (int k = 0; k < nz; k++) { int q = (k * ny + j) * nx + i; n += occ[q] ? 1 : 0; c |= core[q]; }
                            byte v = (byte)Math.Min(255, n * 12);
                            px[j * w + (nx - 1 - i)] = n > 0 ? new Color32(v, 255, v, 255) : c ? new Color32(90, 90, 90, 255) : new Color32(0, 0, 0, 255);
                        }
                        for (int k = 0; k < nz; k++)
                        {
                            int n = 0; bool c = false;
                            for (int i = 0; i < nx; i++) { int q = (k * ny + j) * nx + i; n += occ[q] ? 1 : 0; c |= core[q]; }
                            byte v = (byte)Math.Min(255, n * 12);
                            px[j * w + nx + 2 + k] = n > 0 ? new Color32(v, 255, v, 255) : c ? new Color32(90, 90, 90, 255) : new Color32(0, 0, 0, 255);
                        }
                    }
                    File.WriteAllBytes(Path.Combine(outDir, "debug_" + name + ".png"), Png(px, w, ny));
                };
            }
            SkinnedFigure.Piece body = figure.HarnessBody();
            WriteObj(Path.Combine(outDir, "body.obj"), body.rest, body.tris, null, null);
            int failed = 0;
            for (int k = 3; k + 1 < args.Length; k += 2)
            {
                string name = args[k];
                System.Diagnostics.Stopwatch watch = System.Diagnostics.Stopwatch.StartNew();
                Color32[] atlas;
                // <prefix>@<head prefix>: the hat is drawn for another head (a race's, as Kiiro's hats are), so it is fitted
                // from that head's box to the human one first, as the game fits a race's hairstyle (HairBuilder.FitToHuman).
                string[] parts = args[k + 1].Split('@');
                // <prefix>#x,z: the apparel's drawData offset (cells, every view), as the game places the sprite.
                string[] shift = parts[0].Split('#');
                parts[0] = shift[0];
                HairBuilder.Sprites sprites = Sprites(parts[0]);
                if (shift.Length > 1)
                {
                    string[] xz = shift[1].Split(',');
                    Vector3 off = new Vector3(float.Parse(xz[0], CultureInfo.InvariantCulture), 0f, float.Parse(xz[1], CultureInfo.InvariantCulture));
                    sprites = SkinnedFigure.HatSpritesPlaced(sprites, new[] { off, off, off, off }, 1f);
                }
                if (parts.Length > 1)
                {
                    HairBuilder.Sprites race = Sprites(parts[1]), human = Sprites(args[1]);
                    int[][] boxes = new int[3][];
                    for (int v = 0; v < 3; v++)
                    {
                        boxes[v] = HairBuilder.BoxOf(human.px[v]);
                    }
                    bool ownWest = sprites.px[3] != null && sprites.px[3] != sprites.px[1];
                    Color32[][] fitted = HairBuilder.FitHatToHuman(new[] { sprites.px[0], sprites.px[1], sprites.px[2], ownWest ? sprites.px[3] : null },
                        new[] { race.px[0], race.px[1], race.px[2] }, boxes);
                    sprites = HairBuilder.From(fitted[0], fitted[1], fitted[2], false, fitted[3]);
                    Console.WriteLine(name + ": fitted from the head " + Path.GetFileName(parts[1]));
                }
                // M3AT_HAT_MEASURE: the sprite measures the stand-in rules go by, one line a hat (MEASURE name key=value...):
                // each view's share of the drawn-over head its sprite covers (as BuiltHats.CoversHead, alpha >= 128) and the
                // share of the 2D face below the eyes the south sprite covers (CoversFace's "face covered").
                string faceSaid = null;
                bool measure = !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("M3AT_HAT_MEASURE"));
                Action<string> said = SkinnedFigure.HatSay;
                if (measure)
                {
                    SkinnedFigure.HatSay = m =>
                    {
                        if (m.StartsWith("face covered") && faceSaid == null)
                        {
                            faceSaid = m.Substring("face covered ".Length);
                        }
                        said?.Invoke(m);
                    };
                }
                SkinnedFigure.Piece hat = figure.BuildHat(name, sprites, frame, out atlas);
                if (measure)
                {
                    SkinnedFigure.HatSay = said;
                    StringBuilder line = new StringBuilder("MEASURE " + name + " face=" + (faceSaid ?? "-"));
                    string[] viewNames = { "south", "east", "north" };
                    for (int v = 0; v < 3; v++)
                    {
                        bool[] head = frame.HeadMask(v);
                        int all = 0, covered = 0;
                        for (int i = 0; head != null && sprites.px[v] != null && i < head.Length && i < sprites.px[v].Length; i++)
                        {
                            if (head[i])
                            {
                                all++;
                                covered += sprites.px[v][i].a >= 128 ? 1 : 0;
                            }
                        }
                        line.Append(" " + viewNames[v] + "=" + ((float)covered / Math.Max(1, all)).ToString("F3", CultureInfo.InvariantCulture));
                    }
                    // dark=: of the 2D face below the eyes (CoversFace's rows) that the south sprite covers, the share drawn dark
                    // (luminance under 60): a hood's shadowed opening is dark all over, a visor a band of it.
                    bool[] face0 = frame.HeadMask(0);
                    int chin = 0, dark = 0, solid = 0;
                    for (int i = 0; face0 != null && i < face0.Length; i++)
                    {
                        if (face0[i])
                        {
                            chin = Math.Max(chin, i / HairBuilder.Size);
                        }
                    }
                    int from = Mathf.RoundToInt(HairBuilder.HatEyeRow) - 4, to = from + Mathf.RoundToInt(0.4f * (chin - from));
                    for (int r = Math.Max(0, from); face0 != null && sprites.px[0] != null && r <= to && r < HairBuilder.Size; r++)
                    {
                        for (int c = 0; c < HairBuilder.Size; c++)
                        {
                            int i = r * HairBuilder.Size + c;
                            if (face0[i] && sprites.px[0][i].a >= 128)
                            {
                                solid++;
                                Color32 q = sprites.px[0][i];
                                dark += 0.299f * q.r + 0.587f * q.g + 0.114f * q.b < 60f ? 1 : 0;
                            }
                        }
                    }
                    line.Append(" dark=" + ((float)dark / Math.Max(1, solid)).ToString("F3", CultureInfo.InvariantCulture));
                    line.Append(" built=" + (hat != null ? "yes" : "no"));
                    Console.WriteLine(line.ToString());
                }
                if (hat == null)
                {
                    Console.WriteLine(name + ": nothing built");
                    failed++;
                    continue;
                }
                if (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("M3AT_HAT_CACHE_TEST")))
                {
                    Console.WriteLine(name + ": " + SkinnedFigure.HarnessCacheRoundTrip(hat, atlas, Path.Combine(outDir, name + ".hat")));
                }
                WriteObj(Path.Combine(outDir, name + ".obj"), hat.rest, hat.tris, hat.uvs, name + ".png");
                int aw, ah;
                SkinnedFigure.AtlasSize(atlas, out aw, out ah);
                File.WriteAllBytes(Path.Combine(outDir, name + ".png"), Png(atlas, aw, ah));
                Console.WriteLine(name + ": " + (SkinnedFigure.LastBrim ? "brim, " : "") + hat.tris.Length / 3 + " triangles, " + hat.rest.Length + " vertices, " + watch.ElapsedMilliseconds + " ms");
            }
            return failed > 0 ? 1 : 0;
        }

        private static void WriteObj(string path, Vector3[] v, int[] tris, Vector2[] uvs, string image)
        {
            StringBuilder b = new StringBuilder();
            CultureInfo ci = CultureInfo.InvariantCulture;
            if (image != null)
            {
                b.Append("# image ").Append(image).Append('\n');
            }
            foreach (Vector3 p in v)
            {
                b.AppendFormat(ci, "v {0} {1} {2}\n", p.x, p.y, p.z);
            }
            if (uvs != null)
            {
                foreach (Vector2 t in uvs)
                {
                    b.AppendFormat(ci, "vt {0} {1}\n", t.x, t.y);
                }
            }
            for (int k = 0; k + 2 < tris.Length; k += 3)
            {
                if (uvs != null)
                {
                    b.AppendFormat("f {0}/{0} {1}/{1} {2}/{2}\n", tris[k] + 1, tris[k + 1] + 1, tris[k + 2] + 1);
                }
                else
                {
                    b.AppendFormat("f {0} {1} {2}\n", tris[k] + 1, tris[k + 1] + 1, tris[k + 2] + 1);
                }
            }
            File.WriteAllText(path, b.ToString());
        }

        private static HairBuilder.Sprites Sprites(string prefix)
        {
            string[] views = { "south", "east", "north" };
            int n = HairBuilder.Size * HairBuilder.Size;
            Color32[][] px = new Color32[3][];
            for (int v = 0; v < 3; v++)
            {
                byte[] b = File.ReadAllBytes(prefix + "_" + views[v] + ".rgba");
                if (b.Length != n * 4)
                {
                    throw new InvalidDataException(prefix + "_" + views[v] + ".rgba is " + b.Length + " bytes, not " + n * 4);
                }
                px[v] = new Color32[n];
                for (int i = 0; i < n; i++)
                {
                    px[v][i] = new Color32(b[4 * i], b[4 * i + 1], b[4 * i + 2], b[4 * i + 3]);
                }
            }
            Color32[] west = null;
            if (File.Exists(prefix + "_west.rgba"))
            {
                byte[] b = File.ReadAllBytes(prefix + "_west.rgba");
                west = new Color32[b.Length / 4];
                for (int i = 0; i < west.Length; i++)
                {
                    west[i] = new Color32(b[4 * i], b[4 * i + 1], b[4 * i + 2], b[4 * i + 3]);
                }
            }
            return HairBuilder.From(px[0], px[1], px[2], false, west);
        }

        // An RGBA PNG of pixels given rows bottom first.
        private static byte[] Png(Color32[] px, int w, int h)
        {
            MemoryStream raw = new MemoryStream();
            for (int y = h - 1; y >= 0; y--)
            {
                raw.WriteByte(0);
                for (int x = 0; x < w; x++)
                {
                    Color32 c = px[y * w + x];
                    raw.WriteByte(c.r);
                    raw.WriteByte(c.g);
                    raw.WriteByte(c.b);
                    raw.WriteByte(c.a);
                }
            }
            MemoryStream z = new MemoryStream();
            using (ZLibStream zs = new ZLibStream(z, CompressionLevel.Optimal, true))
            {
                raw.Position = 0;
                raw.CopyTo(zs);
            }
            MemoryStream png = new MemoryStream();
            png.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 }, 0, 8);
            byte[] ihdr = new byte[13];
            BigEndian(ihdr, 0, w);
            BigEndian(ihdr, 4, h);
            ihdr[8] = 8;
            ihdr[9] = 6;
            Chunk(png, "IHDR", ihdr);
            Chunk(png, "IDAT", z.ToArray());
            Chunk(png, "IEND", new byte[0]);
            return png.ToArray();
        }

        private static void BigEndian(byte[] b, int at, int v)
        {
            b[at] = (byte)(v >> 24);
            b[at + 1] = (byte)(v >> 16);
            b[at + 2] = (byte)(v >> 8);
            b[at + 3] = (byte)v;
        }

        private static void Chunk(Stream s, string type, byte[] data)
        {
            byte[] len = new byte[4], crc = new byte[4];
            BigEndian(len, 0, data.Length);
            s.Write(len, 0, 4);
            byte[] t = Encoding.ASCII.GetBytes(type);
            s.Write(t, 0, 4);
            s.Write(data, 0, data.Length);
            uint c = 0xFFFFFFFFu;
            foreach (byte[] part in new[] { t, data })
            {
                foreach (byte x in part)
                {
                    c ^= x;
                    for (int k = 0; k < 8; k++)
                    {
                        c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
                    }
                }
            }
            BigEndian(crc, 0, (int)(c ^ 0xFFFFFFFFu));
            s.Write(crc, 0, 4);
        }
    }
}
