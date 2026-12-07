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
            return AnchorOf(def, slab, "off", out off);
        }

        // The scale a weapon was drawn at when the table was made (ScaleOf's, at the export's sizes), for DesignDrawSize.
        internal static bool AnchorScaleOf(ThingDef def, bool slab, out float scale)
        {
            Vector2 v;
            bool found = AnchorOf(def, slab, "scale", out v);
            scale = v.x;
            return found && scale > 0f;
        }

        // The holding hand's spot (where the fist closes on the art), likewise.
        internal static bool MainAnchorOf(ThingDef def, bool slab, out Vector2 main)
        {
            return AnchorOf(def, slab, "main", out main);
        }

        private static bool AnchorOf(ThingDef def, bool slab, string spot, out Vector2 at)
        {
            at = Vector2.zero;
#if AUTOTEST
            if (NoAnchors || anchorsHeld)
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
            // The spots set by hand (weapon_spots.txt, the grip review page) first: for this way of drawing it, else for
            // either; one given as "none" (below 0) says the weapon has no such spot (held in one hand).
            if (setSpots.Count > 0 && (setSpots.TryGetValue(AnchorKey(def, slab, spot), out at) || setSpots.TryGetValue(def.defName + " any " + spot, out at)))
            {
                return at.x >= 0f;
            }
            return anchors.Count > 0 && anchors.TryGetValue(AnchorKey(def, slab, spot), out at);
        }

        // Whether the hand-set spots say this weapon has no such spot ("none": the other hand off it, one-handed).
        internal static bool SpotSetNone(ThingDef def, bool slab, string spot)
        {
            Vector2 at;
            if (anchors == null)
            {
                ReadAnchors();
            }
            return def != null && (setSpots.TryGetValue(AnchorKey(def, slab, spot), out at) || setSpots.TryGetValue(def.defName + " any " + spot, out at)) && at.x < 0f;
        }

        // Models/weapon_spots.txt: the spots set by hand, kept apart from the posed table (which ./autotest.sh anchors
        // writes over): "<defName> <any|slab|model> <main|off> <u> <v>", or "none" for u and v. Written by the grip review
        // page (anim_scripts/grip_review.py); any line may be changed by hand. Read with the anchors.
        private const string SpotFile = "weapon_spots.txt";
        private static readonly Dictionary<string, Vector2> setSpots = new Dictionary<string, Vector2>();

        private static void ReadSetSpots()
        {
            setSpots.Clear();
            string path = content != null ? Path.Combine(content.RootDir, "Models", SpotFile) : null;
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
                    if (f.Length >= 4 && (f[1] == "slab" || f[1] == "model" || f[1] == "any") && f[3] == "none")
                    {
                        setSpots[f[0] + " " + f[1] + " " + f[2]] = new Vector2(-1f, -1f);
                    }
                    else if (f.Length == 5 && (f[1] == "slab" || f[1] == "model" || f[1] == "any")
                        && float.TryParse(f[3], NumberStyles.Float, CultureInfo.InvariantCulture, out u)
                        && float.TryParse(f[4], NumberStyles.Float, CultureInfo.InvariantCulture, out v))
                    {
                        setSpots[f[0] + " " + f[1] + " " + f[2]] = new Vector2(u, v);
                    }
                }
            }
            catch (System.Exception e)
            {
                Log.Warning(Tag + "reading " + SpotFile + " failed, the hand-set weapon spots are left out: " + e.Message);
                setSpots.Clear();
            }
        }

        // The slide (GripSlide's, in the art's own axes) that puts the holding hand's spot in the fist; false for none. Only
        // the place on the art's face: how far off the face the hold has the fist stays.
        private static bool MainAnchorSlide(Thing weapon, bool slab, Vector3 fist, Vector3 hand, Vector3 a, Vector3 top, float behind, float size, out Vector2 slide)
        {
            slide = Vector2.zero;
            Vector2 main, drawn;
            if (Thrown(weapon.def))
            {
                return false;
            }
            // With Automatic holds, a model's holding spot as ContactGrip takes it (a hand-set one, else the one found on
            // the model), so the weapon is slid to put that spot in the fist and the hand hardly moves to it.
            ModelGripFinder.Spots found;
            if (!slab && AutoHoldsOn && !SetSpotOf(weapon.def, slab, "main", out main) && (found = AutoSpotsOf(weapon, size)) != null && found.main.HasValue)
            {
                main = found.main.Value;
            }
            else if (!MainAnchorOf(weapon.def, slab, out main))
            {
                return false;
            }
            if (!ArtDrawSize(weapon, size, out drawn))
            {
                return false;
            }
            Vector2 now = FistOnSprite(fist, hand, a, top, behind, weapon.def.equippedAngleOffset, drawn);
            slide = Vector2.Scale(new Vector2(main.x - 0.5f, main.y - 0.5f), drawn) - now;
            return true;
        }

        // Models/weapon_anchors.txt: a line a spot, "<defName> <slab|model> <spot> <u> <v>"; # starts a comment.
        private static void ReadAnchors()
        {
            anchors = new Dictionary<string, Vector2>();
            ReadSetSpots();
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

        // The weapon's middle (z, along the slab's face normal, in the figure's units) under a spot on its art, as it is
        // drawn: its model's nearest and furthest faces over the spot, halfway between (a fist closes round a handle there);
        // the slab's own face (0) for a weapon drawn as its sprite or a spot no face is over. Model z goes through DrawModel's
        // placing: the slab's z is its scale over the weapon size share, and a model fitted mirrored is flipped (det < 0).
        private static readonly Dictionary<long, float> spotDepths = new Dictionary<long, float>();

        private static readonly Dictionary<long, float> spotHalves = new Dictionary<long, float>();

        internal static float SpotDepth(Thing weapon, bool slab, Vector2 spot, float size)
        {
            float mid, half;
            return SpotSpan(weapon, slab, spot, size, out mid, out half) ? mid : 0f;
        }

        // The model's middle and half thickness under a spot (figure units); false drawn as its slab, thrown, or where no
        // face of its model is over the spot.
        internal static bool SpotSpan(Thing weapon, bool slab, Vector2 spot, float size, out float mid, out float half)
        {
            mid = half = 0f;
            IsoRim.ThingModelInfo info;
            WeaponFit.Hold h;
            if (slab || Thrown(weapon.def) || !HeldModel(weapon, out info, out h))
            {
                return false;
            }
            long key = ((long)weapon.def.shortHash << 40) ^ ((long)Mathf.RoundToInt(spot.x * 2000f) << 20) ^ Mathf.RoundToInt(spot.y * 2000f) ^ ((long)h.GetHashCode() << 8);
            float z, zh;
            if (!spotDepths.TryGetValue(key, out z) || !spotHalves.TryGetValue(key, out zh))
            {
                z = 0f;
                zh = -1f;
                Vector3[] soup = WeaponFit.SoupOf(info.Model);
                Matrix4x4 m = h.slab;
                if (Vector3.Dot(Vector3.Cross(m.GetColumn(0), m.GetColumn(1)), m.GetColumn(2)) < 0f)   // (as DrawModel tells it)
                {
                    m = m * Matrix4x4.Scale(new Vector3(1f, 1f, -1f));
                }
                float lo = float.MaxValue, hi = float.MinValue, x = spot.x - 0.5f, y = spot.y - 0.5f;
                for (int i = 0; soup != null && i + 2 < soup.Length; i += 3)
                {
                    Vector3 p0 = m.MultiplyPoint3x4(soup[i]), p1 = m.MultiplyPoint3x4(soup[i + 1]), p2 = m.MultiplyPoint3x4(soup[i + 2]);
                    float d = (p1.y - p2.y) * (p0.x - p2.x) + (p2.x - p1.x) * (p0.y - p2.y);
                    if (Mathf.Abs(d) < 1e-9f)
                    {
                        continue;
                    }
                    float l1 = ((p1.y - p2.y) * (x - p2.x) + (p2.x - p1.x) * (y - p2.y)) / d;
                    float l2 = ((p2.y - p0.y) * (x - p2.x) + (p0.x - p2.x) * (y - p2.y)) / d;
                    float l3 = 1f - l1 - l2;
                    if (l1 < -0.01f || l2 < -0.01f || l3 < -0.01f)
                    {
                        continue;
                    }
                    float pz = l1 * p0.z + l2 * p1.z + l3 * p2.z;
                    lo = Mathf.Min(lo, pz);
                    hi = Mathf.Max(hi, pz);
                }
                if (lo <= hi)
                {
                    z = (lo + hi) * 0.5f;
                    zh = (hi - lo) * 0.5f;
                }
                spotDepths[key] = z;
                spotHalves[key] = zh;
            }
            if (zh < 0f)
            {
                return false;
            }
            float k = ScaleOf(weapon) / WeaponSizeOf(size);
            mid = z * k;
            half = zh * k;
            return true;
        }

        // The palm: a point on its skin, from the fist (FistOf, the HandGrip point on the hand bone's line), and the way it
        // faces, in the hand's rest frame, model units for the base hand (the right hand; the left mirrored, x being the
        // figure's right). Measured on the v2 body's hand mesh at rest by anim_scripts/palm_point.py (the hand's vertices'
        // thinnest axis, toward the thumb and the fingers' droop; the furthest skin along it from the hand's middle): run it
        // again and copy its numbers here and into preview.py's PALM when the hand mesh changes. A held weapon is put with its
        // surface on the palm (Maru, 2026-12-06): its middle half its thickness out from the palm along the palm's facing,
        // whatever the fingers do. A hollow fitted to the holds' at instead (where most closed hands had the handle, 0.025 out
        // along the palm's facing) left an open hand's palm off the weapon, the warhammer's haft passing in front of both.
        private static readonly Vector3 PalmPointR = new Vector3(0.0033f, -0.0117f, -0.0034f);
        private static readonly Vector3 PalmFacingR = new Vector3(0.3207f, -0.9469f, -0.0227f);

        internal static Vector3 PalmPoint(string side)
        {
            return side == "L" ? new Vector3(-PalmPointR.x, PalmPointR.y, PalmPointR.z) : PalmPointR;
        }

        internal static Vector3 PalmFacing(string side)
        {
            return side == "L" ? new Vector3(-PalmFacingR.x, PalmFacingR.y, PalmFacingR.z) : PalmFacingR;
        }

        // The weapon's half thickness under a spot (figure units): its model's, from its nearest face to its furthest over
        // the spot; a slab's own (SlabHalfDepth) drawn as its sprite or where no face is over the spot.
        internal static float SpotHalf(Thing weapon, bool slab, Vector2 spot, float size)
        {
            float mid, half;
            return SpotSpan(weapon, slab, spot, size, out mid, out half) ? half : SlabHalfDepth / WeaponSizeOf(size);
        }

        // Where the weapon's middle along its face normal has to be (its dot with n) for its surface under the spot to be on
        // the palm at palm (figure units, as placed) facing facing: half its thickness out from the palm, as far as the palm
        // faces along n; less its model's own middle there (SpotDepth), as the slab's face is what is placed.
        private static float OnPalm(Thing weapon, bool slab, Vector2 spot, float size, Vector3 n, Vector3 palm, Vector3 facing)
        {
            return Vector3.Dot(palm, n) + Vector3.Dot(facing, n) * SpotHalf(weapon, slab, spot, size) - SpotDepth(weapon, slab, spot, size);
        }

        // The hold's place (PlaceWeapon's hand) moved along the slab's face normal so the weapon's surface under the holding
        // hand's spot (the player's grip, else the weapon anchors) is on the palm (OnPalm; handTurn, the hand bone's move:
        // zero for a hold not on the hand, whose fist is then the weapon's middle); as it was without a spot.
        private static Vector3 SpotDepthPlaced(ThingWithComps weapon, bool slab, Vector3 closed, Vector3 hand, Vector3 a, Vector3 top, float size,
            Matrix4x4 handTurn, string side, float handScale)
        {
            Vector3 own;
            Vector2 main;
            if (GripOverrideOf(weapon.def, out own) && own.x >= 0f)
            {
                main = new Vector2(own.x, own.y);
            }
            else if (Thrown(weapon.def) || !MainAnchorOf(weapon.def, slab, out main))
            {
                return hand;
            }
            Vector3 sx, sy;
            SpriteAxes(a, top, weapon.def.equippedAngleOffset, out sx, out sy);
            Vector3 n = Vector3.Cross(sx, sy).normalized;
            Vector3 palm = closed, facing = Vector3.zero;
            if (handTurn != Matrix4x4.zero)
            {
                palm = closed + handTurn.MultiplyVector(PalmPoint(side) * handScale);
                facing = handTurn.MultiplyVector(PalmFacing(side)).normalized;
            }
            return hand + n * (OnPalm(weapon, slab, main, size, n, palm, facing) - Vector3.Dot(hand, n));
        }

        // How far to move the other hand's wrist from where the stance puts it (fist: its fist then) so it holds its spot on
        // the weapon: to the anchor, and to the weapon's middle there (SpotDepth; until 2026-12-06 how far off the face the
        // stance had the fist was kept, and hands floated off a warhammer's haft or sank through a gladius's hilt); else
        // SupportShift's.
        private static Vector3 OffShift(WeaponPlaced placed, string stance, Vector3 fist, float size, Vector3 palmOff, Vector3 facing)
        {
            Vector2 spot, draw;
            if (OffAnchorOf(placed.weapon.def, AsSlab(placed.weapon), out spot) && ArtDrawSize(placed.weapon, size, out draw))
            {
                Vector3 sx, sy;
                SpriteAxes(placed.a, placed.top, placed.weapon.def.equippedAngleOffset, out sx, out sy);
                // to the spot on the art, and through the weapon to its middle there (its fist closed round it)
                Vector3 n = Vector3.Cross(sx, sy).normalized;
                // (its fist on the spot across the art's face, as the spots were taken; its palm on the weapon's surface
                // there, as the holding hand's: OnPalm, here solved for the hand's move along n)
                Vector3 target = ArtPoint(placed, draw, spot);
                Vector3 off = fist - target;
                bool sl = AsSlab(placed.weapon);
                float middleN = Vector3.Dot(target, n);   // the slab's face, along n
                float wantPalmN = middleN + SpotDepth(placed.weapon, sl, spot, size) - Vector3.Dot(facing, n) * SpotHalf(placed.weapon, sl, spot, size);
                Vector3 shift = -(off - n * Vector3.Dot(off, n)) + n * (wantPalmN - Vector3.Dot(fist + palmOff, n));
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

        // For the anchors autotest: the spots of the weapon this pawn holds, in its drafted stance's first frame on the base
        // body at size (a grown man's, with the pawn height option left out: the size the stances were posed for; at 1 the
        // weapons came out too big against the body and every spot slid toward the holding fist), placed the old way (the
        // table unused, anchorsHeld): where the holding fist closes on the art ("main"), and the other hand's fist ("off",
        // moved by SupportShift where SupportOf's own test passes) if the stance holds the weapon in both hands. Adds them
        // to found and gives a note of how each came out.
        internal static bool anchorsHeld;

        internal static string AnchorsProbe(Pawn pawn, float size, List<KeyValuePair<string, Vector2>> found)
        {
            ThingWithComps weapon = HeldWeapon(pawn);
            if (!Ready() || skin == null || weapon == null)
            {
                return skin == null ? "the models aren't loaded" : "not in the hands";
            }
            string stance = DraftedClip(pawn);
            if (stance == null || !skin.Has(stance))
            {
                return "no drafted stance (" + (stance ?? "none") + ")";
            }
            bool slab = AsSlab(weapon);
            SkinnedFigure.Posed fig = skin.For(~pawn.thingIDNumber, skin.ShapeOf(null, null, 0f, 0f));
            skin.Begin(fig);
            skin.Add(fig, stance, 0f, 1f);
            skin.Chain(fig, Matrix4x4.identity);
            WeaponPlaced placed;
            Vector3 wrist, fist, palmOff, facing;
            Quaternion turn;
            bool two = StanceSupport(pawn, stance, fig, Matrix4x4.identity, size, null, out placed, out wrist, out turn, out fist, out palmOff, out facing, true);
            if (placed == null)
            {
                return stance + ": not placed";
            }
            string note = stance + " (hold line " + placed.hold.line + ")";
            // The size it is drawn at as the stance was posed for it (DesignDrawSize's, frozen), for another weapon held
            // by this stance: the old way's measure, kept from changing with the export's sizes.
            found.Add(new KeyValuePair<string, Vector2>(AnchorKey(weapon.def, slab, "scale"), new Vector2(ScaleOf(weapon), 0f)));
            // And its type's size then (the export's TYPE_SCALE): the preview (preview.py) sizes a weapon about its fist by
            // its type's size now against this, as the game does by its spots.
            found.Add(new KeyValuePair<string, Vector2>(AnchorKey(weapon.def, slab, "type"), new Vector2(TypeSize(TypeOf(weapon.def)), 0f)));
            if (!Thrown(weapon.def))
            {
                Vector2 main = FistOnArt(weapon, placed.closed, placed.hand, placed.a, placed.top, placed.hold.behind, size, placed.slide);
                found.Add(new KeyValuePair<string, Vector2>(AnchorKey(weapon.def, slab, "main"), main));
                note += ", main (" + main.x.ToString("F3") + ", " + main.y.ToString("F3") + ")" + (placed.slide != Vector2.zero ? " slid" : "");
            }
            if (!two)
            {
                return note + ", one hand";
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
            note += onLine ? ", " + (AutoSupportShift.TryGetValue(weapon.thingIDNumber, out how) ? how : "as posed") : ", off SupportOf's line, as posed";
            Vector2 spot = FistOnArt(weapon, fist + shift, placed.hand, placed.a, placed.top, placed.hold.behind, size, placed.slide);
            // How far the fist is off the art's face, and whether it is over the art: a fist on the weapon holds it.
            Vector2 draw;
            if (!ArtDrawSize(weapon, size, out draw))
            {
                return note + ", no art";
            }
            Vector3 sx, sy;
            SpriteAxes(placed.a, placed.top, weapon.def.equippedAngleOffset, out sx, out sy);
            float face = Mathf.Abs(Vector3.Dot(fist + shift - ArtPoint(placed, draw, spot), Vector3.Cross(sx, sy).normalized));
            bool over = spot.x >= -AnchorOverArt && spot.x <= 1f + AnchorOverArt && spot.y >= -AnchorOverArt && spot.y <= 1f + AnchorOverArt;
            // Not a bow (the other hand draws its string) nor anything thrown (that hand is the throw's).
            bool own = KindOf(weapon.def) == "bow" || Thrown(weapon.def);
            note += ", other fist " + face.ToString("F3") + " off the art's face" + (over ? "" : ", not over the art") + (own ? ", a bow or thrown" : "");
            if (!own && over && face <= AnchorOffFace)
            {
                found.Add(new KeyValuePair<string, Vector2>(AnchorKey(weapon.def, slab, "off"), spot));
                note += ", off (" + spot.x.ToString("F3") + ", " + spot.y.ToString("F3") + ")";
            }
            return note;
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

        // Each elbow against its shoulder as the figure is drawn holding a weapon (model units): how far above it, and how
        // far out to that side past it; for spotting elbows thrown up or out by a stance or the other hand's reach.
        internal static readonly Dictionary<int, string> AutoArms = new Dictionary<int, string>();

        private static string ArmsNote(SkinnedFigure.Posed fig)
        {
            Vector3 sr, sl, er, el, wr, wl;
            if (!skin.JointOf(fig, "upper_arm.R", out sr) || !skin.JointOf(fig, "upper_arm.L", out sl) || !skin.JointOf(fig, "forearm.R", out er)
                || !skin.JointOf(fig, "forearm.L", out el) || !skin.JointOf(fig, "hand.R", out wr) || !skin.JointOf(fig, "hand.L", out wl))
            {
                return null;
            }
            Vector3 across = sr - sl;
            across.y = 0f;
            across = across.normalized;   // toward the right shoulder
            return "R elbow " + (er.y - sr.y).ToString("+0.000;-0.000") + " up " + Vector3.Dot(er - sr, across).ToString("+0.000;-0.000") + " out, wrist "
                + (wr.y - sr.y).ToString("+0.000;-0.000") + " up; L elbow " + (el.y - sl.y).ToString("+0.000;-0.000") + " up "
                + Vector3.Dot(el - sl, -across).ToString("+0.000;-0.000") + " out, wrist " + (wl.y - sl.y).ToString("+0.000;-0.000") + " up";
        }

        internal static float AutoSizeOf(Pawn pawn)
        {
            return SizeOf(pawn);
        }

        // For the gripsheet autotest (the grip review page, anim_scripts/grip_review.py): the weapon this pawn holds, drawn
        // as it is drawn now (slab or model), as a JSON object: its art, its model's faces laid into the art's square (x, y
        // the art's -0.5 .. 0.5, y up; z out of its face, in the same units), and its spots from each source: posed (the
        // anchors table), set (weapon_spots.txt), used (what the game holds it by now) and detected (GripFinder, from its
        // art). null for a weapon not in the hands.
        internal static string GripSheetEntry(Pawn pawn)
        {
            ThingWithComps weapon = HeldWeapon(pawn);
            Graphic g = weapon != null ? weapon.Graphic : null;
            Material mat = g != null ? g.MatSingleFor(weapon) : null;
            if (weapon == null || mat == null || !Ready())
            {
                return null;
            }
            ThingDef def = weapon.def;
            bool slab = AsSlab(weapon);
            CultureInfo ci = CultureInfo.InvariantCulture;
            System.Func<float, string> f = x => x.ToString("0.####", ci);
            System.Func<string, string> q = x => "\"" + (x ?? "").Replace("\\", "/").Replace("\"", "'") + "\"";
            StringBuilder j = new StringBuilder();
            string kind = KindOf(def);
            j.Append("{\"def\":").Append(q(def.defName)).Append(",\"label\":").Append(q(def.label))
                .Append(",\"variant\":").Append(q(slab ? "slab" : "model"))
                .Append(",\"mod\":").Append(q(def.modContentPack != null ? def.modContentPack.PackageId : ""))
                .Append(",\"root\":").Append(q(def.modContentPack != null ? def.modContentPack.RootDir : ""))
                .Append(",\"official\":").Append(def.modContentPack != null && def.modContentPack.IsOfficialMod ? "true" : "false")
                .Append(",\"texPath\":").Append(q(def.graphicData != null ? def.graphicData.texPath : ""))
                .Append(",\"texName\":").Append(q(mat.mainTexture != null ? mat.mainTexture.name : ""))
                .Append(",\"drawSize\":[").Append(f(g.drawSize.x)).Append(",").Append(f(g.drawSize.y)).Append("]")
                .Append(",\"offset\":").Append(f(def.equippedAngleOffset))
                // figure units per weapon cell as drawn now (the model's x, y times drawSize, z as it is), so the model grip
                // detector (anim_scripts/grip_detect/model_detect.py) can size a hand on it
                .Append(",\"scale\":").Append(f(ScaleOf(weapon) / WeaponSizeOf(SizeOf(pawn))))
                .Append(",\"kind\":").Append(q(kind)).Append(",\"type\":").Append(q(TypeOf(def)))
                .Append(",\"stance\":").Append(q(DraftedClip(pawn)))
                .Append(",\"thrown\":").Append(Thrown(def) ? "true" : "false");
            System.Func<string, Vector2?, string> spotJson = (name, v) => "\"" + name + "\":" + (v.HasValue ? "[" + f(v.Value.x) + "," + f(v.Value.y) + "]" : "null");
            Vector2 at;
            System.Func<Dictionary<string, Vector2>, string, Vector2?> look = (table, key) => table.TryGetValue(key, out at) ? (Vector2?)at : null;
            if (anchors == null)
            {
                ReadAnchors();
            }
            j.Append(",\"posed\":{").Append(spotJson("main", look(anchors, AnchorKey(def, slab, "main")))).Append(",")
                .Append(spotJson("off", look(anchors, AnchorKey(def, slab, "off")))).Append("}");
            Vector2? setMain = look(setSpots, AnchorKey(def, slab, "main")) ?? look(setSpots, def.defName + " any main");
            Vector2? setOff = look(setSpots, AnchorKey(def, slab, "off")) ?? look(setSpots, def.defName + " any off");
            j.Append(",\"set\":{").Append(spotJson("main", setMain)).Append(",").Append(spotJson("off", setOff)).Append("}");
            Vector2 usedMain, usedOff;
            j.Append(",\"used\":{").Append(spotJson("main", MainAnchorOf(def, slab, out usedMain) ? (Vector2?)usedMain : null)).Append(",")
                .Append(spotJson("off", OffAnchorOf(def, slab, out usedOff) ? (Vector2?)usedOff : null)).Append("}");
            Vector2 grip = Vector2.zero, fore = Vector2.zero;
            string find = kind != "melee" ? "gun" : TypeOf(def) == "melee_2h" ? "melee2" : "melee";
            bool found = mat.mainTexture != null && GripFinder.Find(mat.mainTexture, find, def.equippedAngleOffset, out grip);
            bool foundFore = mat.mainTexture != null && GunKind(kind) && GripFinder.FindFore(mat.mainTexture, def.equippedAngleOffset, out fore);
            j.Append(",\"detected\":{").Append(spotJson("main", found ? (Vector2?)grip : null)).Append(",")
                .Append(spotJson("off", foundFore ? (Vector2?)fore : null)).Append("}");
            IsoRim.ThingModelInfo info;
            WeaponFit.Hold h;
            j.Append(",\"tris\":[");
            if (!slab && HeldModel(weapon, out info, out h))
            {
                Vector3[] soup = WeaponFit.SoupOf(info.Model);
                for (int i = 0; soup != null && i < soup.Length; i++)
                {
                    Vector3 p = h.slab.MultiplyPoint3x4(soup[i]);
                    j.Append(i > 0 ? "," : "").Append(f(p.x)).Append(",").Append(f(p.y)).Append(",").Append(f(p.z));
                }
            }
            j.Append("]");
            // each face's colour as the game draws it (r, g, b 0..255), in the same order as the faces
            j.Append(",\"cols\":[");
            if (!slab && HeldModel(weapon, out info, out h))
            {
                List<Color32> cols = FaceColours(info.Model);
                for (int i = 0; i < cols.Count; i++)
                {
                    j.Append(i > 0 ? "," : "").Append(cols[i].r).Append(",").Append(cols[i].g).Append(",").Append(cols[i].b);
                }
            }
            j.Append("]}");
            return j.ToString();
        }

        // A model's faces' colours, in WeaponFit.SoupOf's order (its solid parts, three corners a face): the corners' own
        // colours times the material's, and the material's texture at the face's middle where it has one it can read.
        private static List<Color32> FaceColours(IsoRim.ModelHandle m)
        {
            List<Color32> out_ = new List<Color32>();
            List<IsoRim.FigureMeshPart> parts = new List<IsoRim.FigureMeshPart>();
            IsoRim.Api.ModelParts(m, Color.white, null, parts);
            foreach (IsoRim.FigureMeshPart part in parts)
            {
                if (part.Outline || part.Mesh == null)
                {
                    continue;
                }
                Mesh mesh = part.Mesh;
                int[] tris = mesh.triangles;
                Color32[] corner = null;
                Vector2[] uv = null;
                try
                {
                    corner = mesh.colors32;
                    uv = mesh.uv;
                }
                catch (System.Exception)
                {
                }
                Color tint = part.Material != null ? part.Material.color : Color.white;
                Texture2D tex = part.Material != null ? part.Material.mainTexture as Texture2D : null;
                for (int k = 0; k + 2 < tris.Length; k += 3)
                {
                    Color c = Color.white;
                    if (corner != null && corner.Length == mesh.vertexCount)
                    {
                        c = ((Color)corner[tris[k]] + (Color)corner[tris[k + 1]] + (Color)corner[tris[k + 2]]) / 3f;
                    }
                    if (tex != null && uv != null && uv.Length == mesh.vertexCount)
                    {
                        try
                        {
                            Vector2 mid = (uv[tris[k]] + uv[tris[k + 1]] + uv[tris[k + 2]]) / 3f;
                            c *= tex.GetPixelBilinear(mid.x, mid.y);
                        }
                        catch (System.Exception)
                        {
                            tex = null;   // not readable: the colours alone
                        }
                    }
                    c *= tint;
                    out_.Add(new Color32((byte)Mathf.Clamp(Mathf.RoundToInt(c.r * 255f), 0, 255), (byte)Mathf.Clamp(Mathf.RoundToInt(c.g * 255f), 0, 255),
                        (byte)Mathf.Clamp(Mathf.RoundToInt(c.b * 255f), 0, 255), 255));
                }
            }
            return out_;
        }

        internal static bool AutoAsSlab(Thing weapon)
        {
            return AsSlab(weapon);
        }

#endif
    }
}
