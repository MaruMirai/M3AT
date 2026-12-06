using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Weapon anchors: spots on a weapon where a hand holds it, as a place on its art (0..1 each way, y up, in the
    // sprite's own axes). A model is fitted into the same slab as its sprite (WeaponFit), so the spot is the same part of
    // the weapon drawn either way. Being a share of the art, a spot stays on the same part of the weapon at any size: the
    // options' type sizes, the slab's share, the pawn height option, a child's or a woman's size, or new defaults in the
    // export (walk.TYPE_SCALE). A stance's hand, placed in the figure's own units, does not: at another size it lands on
    // another part of the weapon, which SupportShift could only partly mend (along the weapon, against the size in the
    // export, so not when the export's own sizes changed).
    //
    // So far only the other hand's spot ("off"), looked up in order:
    // - the player's (the grip tool's Other hand, Settings.offHandGrips; ReachOffHand bends the arm to it),
    // - the shipped table (Models/weapon_anchors.txt in the mod's folder, by defName, drawn as a slab or a model),
    // - else as before (SupportShift: along the weapon by its length against the one the stance was set on, or to a gun's
    //   fore grip found in its art, GripFinder.FindFore).
    // The stance still says whether the other hand holds the weapon at all (SupportOf: its fist on the weapon's line on
    // the base body), and how the hand is turned, and how far off the art's face the fist is (only the place on the art is
    // moved to the spot).
    //
    // The table was written by the `anchors` autotest (AnchorsProbe): each of the game's weapons in its own drafted stance,
    // posed on the base body at the standard size and the export's type size, the other hand put by the old way, and where
    // its fist came out on the art written down; so at those sizes nothing moved. Run it again after a stance's other
    // hand is moved in walk.py (and before walk.TYPE_SCALE is changed, if both: a stance is posed at the export's sizes).
    public static partial class WalkFigures
    {
        private const string AnchorFile = "weapon_anchors.txt";   // in the mod folder's Models

        private static Dictionary<string, Vector2> anchors;   // "<defName> slab|model off" to its spot on the art

        private static string AnchorKey(ThingDef def, bool slab, string spot)
        {
            return def.defName + " " + (slab ? "slab" : "model") + " " + spot;
        }

        // The other hand's spot on this weapon's art from the shipped table, drawn as a slab or not; false for none.
        internal static bool OffAnchorOf(ThingDef def, bool slab, out Vector2 off)
        {
            off = Vector2.zero;
#if AUTOTEST
            if (NoAnchors)
            {
                return false;
            }
#endif
            if (def == null)
            {
                return false;
            }
            if (anchors == null)
            {
                ReadAnchors();
            }
            return anchors.Count > 0 && anchors.TryGetValue(AnchorKey(def, slab, "off"), out off);
        }

        // Models/weapon_anchors.txt: a line a spot, "<defName> <slab|model> <spot> <u> <v>"; # starts a comment.
        private static void ReadAnchors()
        {
            anchors = new Dictionary<string, Vector2>();
            string path = content != null ? Path.Combine(content.RootDir, "Models", AnchorFile) : null;
            if (path == null || !File.Exists(path))
            {
                return;
            }
            try
            {
                foreach (string raw in File.ReadAllLines(path))
                {
                    int hash = raw.IndexOf('#');
                    string[] f = (hash >= 0 ? raw.Substring(0, hash) : raw).Split((char[])null, System.StringSplitOptions.RemoveEmptyEntries);
                    float u, v;
                    if (f.Length == 5 && (f[1] == "slab" || f[1] == "model")
                        && float.TryParse(f[3], NumberStyles.Float, CultureInfo.InvariantCulture, out u)
                        && float.TryParse(f[4], NumberStyles.Float, CultureInfo.InvariantCulture, out v))
                    {
                        anchors[f[0] + " " + f[1] + " " + f[2]] = new Vector2(u, v);
                    }
                }
            }
            catch (System.Exception e)
            {
                Log.Warning(Tag + "reading " + AnchorFile + " failed, the other hand goes by the stances alone: " + e.Message);
                anchors.Clear();
            }
        }

        // A place on the weapon's art (0..1, y up) as the weapon is placed (PlaceWeapon's space), its art draw big.
        private static Vector3 ArtPoint(WeaponPlaced placed, Vector2 draw, Vector2 spot)
        {
            Vector3 sx, sy;
            SpriteAxes(placed.a, placed.top, placed.weapon.def.equippedAngleOffset, out sx, out sy);
            Vector3 middle = placed.hand + placed.a * (placed.hold.behind * Mathf.Max(draw.x, draw.y)) - (sx * placed.slide.x + sy * placed.slide.y);
            return middle + sx * ((spot.x - 0.5f) * draw.x) + sy * ((spot.y - 0.5f) * draw.y);
        }

        // How far to move the other hand's wrist from where the stance puts it (fist: its fist then) so it holds its spot on
        // the weapon: to the anchor, on the art's face only (how far off the face the stance has the fist is kept); else
        // SupportShift's.
        private static Vector3 OffShift(WeaponPlaced placed, string stance, Vector3 fist, float size)
        {
            Vector2 spot, draw;
            if (OffAnchorOf(placed.weapon.def, AsSlab(placed.weapon), out spot) && ArtDrawSize(placed.weapon, size, out draw))
            {
                Vector3 sx, sy;
                SpriteAxes(placed.a, placed.top, placed.weapon.def.equippedAngleOffset, out sx, out sy);
                Vector3 shift = Vector3.ProjectOnPlane(ArtPoint(placed, draw, spot) - fist, Vector3.Cross(sx, sy).normalized);
#if AUTOTEST
                AutoSupportShift[placed.weapon.thingIDNumber] = "anchor (" + spot.x.ToString("F3") + ", " + spot.y.ToString("F3") + ")";
#endif
                return shift;
            }
            return SupportShift(placed, stance, fist, size);
        }

#if AUTOTEST
        // <config>/M3AT/no_anchors: the shipped anchors left unused, to compare with the old way.
        private static readonly bool NoAnchors = File.Exists(Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "no_anchors"));

        // For the anchors autotest: where the other hand's fist comes out on the art of the weapon this pawn holds, put the
        // old way (SupportShift) in its drafted stance's first frame on the base body, at size (a grown man's, with the
        // pawn height option left out: the size the stances were posed for; at 1 the weapons came out too big against the
        // body and every spot slid toward the holding fist); false, with why, for a weapon the stance holds in one hand.
        internal static bool AnchorsProbe(Pawn pawn, float size, out Vector2 spot, out string why)
        {
            spot = new Vector2(-1f, -1f);
            ThingWithComps weapon = HeldWeapon(pawn);
            if (!Ready() || skin == null || weapon == null)
            {
                why = skin == null ? "the models aren't loaded" : "not in the hands";
                return false;
            }
            string stance = DraftedClip(pawn);
            if (stance == null || !skin.Has(stance))
            {
                why = "no drafted stance (" + (stance ?? "none") + ")";
                return false;
            }
            SkinnedFigure.Posed fig = skin.For(~pawn.thingIDNumber, skin.ShapeOf(null, null, 0f, 0f));
            skin.Begin(fig);
            skin.Add(fig, stance, 0f, 1f);
            skin.Chain(fig, Matrix4x4.identity);
            WeaponPlaced placed;
            Vector3 wrist, fist;
            Quaternion turn;
            if (!StanceSupport(pawn, stance, fig, Matrix4x4.identity, size, null, out placed, out wrist, out turn, out fist, true))
            {
                why = stance + ": the other hand isn't posed";
                return false;
            }
            // Whether the game draws it held in both hands now (SupportOf's own test): then the hand was moved the old way
            // (SupportShift), else it is where the stance has it.
            string side = placed.left ? "R" : "L";
            Vector3 aim = (placed.hold.aim.normalized + Vector3.down * placed.hold.drop).normalized;
            Vector3 w0;
            Quaternion t0;
            bool onLine = skin.SupportOf(fig, stance, side, aim, out w0, out t0);
            AutoSupportShift.Remove(weapon.thingIDNumber);
            Vector3 shift = onLine ? SupportShift(placed, stance, fist, size) : Vector3.zero;
            string how;
            why = stance + (onLine ? ", " + (AutoSupportShift.TryGetValue(weapon.thingIDNumber, out how) ? how : "as posed") : ", off SupportOf's line, as posed");
            spot = FistOnArt(weapon, fist + shift, placed.hand, placed.a, placed.top, placed.hold.behind, size, placed.slide);
            // How far the fist is off the art's face, and whether it is over the art: a fist on the weapon holds it.
            Vector2 draw;
            if (!ArtDrawSize(weapon, size, out draw))
            {
                return false;
            }
            Vector3 sx, sy;
            SpriteAxes(placed.a, placed.top, weapon.def.equippedAngleOffset, out sx, out sy);
            float face = Mathf.Abs(Vector3.Dot(fist + shift - ArtPoint(placed, draw, spot), Vector3.Cross(sx, sy).normalized));
            bool over = spot.x >= -AnchorOverArt && spot.x <= 1f + AnchorOverArt && spot.y >= -AnchorOverArt && spot.y <= 1f + AnchorOverArt;
            // Not a bow (the other hand draws its string) nor anything thrown (that hand is the throw's).
            bool own = KindOf(weapon.def) == "bow" || Thrown(weapon.def);
            why += ", " + face.ToString("F3") + " off the art's face" + (over ? "" : ", not over the art") + (own ? ", a bow or thrown" : "");
            return !own && over && face <= AnchorOffFace;
        }

        // A fist this far off the art's face (model units) or out past its edges (a share of it) doesn't hold the weapon. On
        // 2026-12-06 the game's two-handed holds had the other fist 0.012 to 0.086 off it, one-handed melee 0.18 and more.
        private const float AnchorOffFace = 0.10f, AnchorOverArt = 0.05f;

        // Writes the table (see above) into the mod's folder and reads it again.
        internal static string WriteAnchors(List<KeyValuePair<string, Vector2>> found)
        {
            StringBuilder text = new StringBuilder();
            text.AppendLine("# M3AT weapon anchors: where a hand holds each of the game's weapons, as a place on its art");
            text.AppendLine("# (0..1 each way, y up). <defName> <slab|model> <spot> <u> <v>. Written by ./autotest.sh anchors");
            text.AppendLine("# (Source/WeaponAnchors.cs); a line may be changed by hand.");
            foreach (KeyValuePair<string, Vector2> f in found)
            {
                text.AppendLine(f.Key + " " + f.Value.x.ToString("F4", CultureInfo.InvariantCulture) + " " + f.Value.y.ToString("F4", CultureInfo.InvariantCulture));
            }
            string path = Path.Combine(content.RootDir, "Models", AnchorFile);
            File.WriteAllText(path, text.ToString());
            anchors = null;
            return path;
        }

        internal static float AutoSizeOf(Pawn pawn)
        {
            return SizeOf(pawn);
        }

        internal static bool AutoAsSlab(Thing weapon)
        {
            return AsSlab(weapon);
        }

        internal static string AnchorKeyOf(ThingDef def, bool slab, string spot)
        {
            return AnchorKey(def, slab, spot);
        }
#endif
    }
}
