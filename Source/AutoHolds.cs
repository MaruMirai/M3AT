using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;
using IsoRim;
using Verse;

namespace M3AT
{
    // Automatic holds (Maru, 2026-12-07: "switch everything over onto the auto spot system"; preview.py's Auto spots, Auto
    // place and the other hand's Automatic hold, ported). With the option on (autoHolds), a weapon drawn as its 3D model:
    //   - is held by the spots found on its model (ModelGripFinder, model_detect.py's rules), after the player's own and
    //     those set by hand in Models/weapon_spots.txt, before the posed anchors (weapon_anchors.txt);
    //   - a ranged one is placed by the rule learnt from every preset pose for its type (Models/weapon_places.txt,
    //     anim_scripts/grip_detect/learn_places.py): one feature of the model (its butt, holding spot, middle or front end)
    //     at an offset from the holding shoulder, drafted in the figure's axes with the type's own way and top, aimed in
    //     the weapon's own axes along the aim; blended between the two as the aim eases in; then lowered until it is as
    //     clear of the head as the presets keep theirs. The holding hand is turned with it. Melee weapons keep their
    //     stance's carry (their motion-captured blows start and end at it), and thrown ones theirs;
    //   - the other hand's hold on a gun is picked (OffAuto): drafted, a long gun on its own spot (the receiver's middle
    //     between the magazine and the barrel), the gun centred between the shoulders by its two spots, a handgun on the
    //     gun in line with its own shoulder, where the arm hangs to it (held round the magazine if that is where it comes,
    //     else flat under the gun); aiming, upright on
    //     a real fore grip if the arm reaches it, else flat, slid back along the gun to where the arm reaches (onto the
    //     magazine if it comes to it).
    // Keep in step with preview.py (spot_set, auto_placed, model_feature, head_gap, hold_by_spots' move_for, spot_at,
    // the drafted and aiming slides) and learn_places.py (the features).
    public static partial class WalkFigures
    {
        internal const string OffAuto = "auto";

        // Always on (Maru, 2026-12-07: "we're going to be using just the AutoSpot system from now on": its option,
        // "Hold weapons by their 3D models automatically", was taken out); AUTOTEST's <config>/M3AT/no_autoholds turns it
        // off for a run, to compare.
        internal static bool AutoHoldsOn
        {
            get
            {
#if AUTOTEST
                if (NoAutoHolds)
                {
                    return false;
                }
#endif
                return true;
            }
        }

#if AUTOTEST
        private static readonly bool NoAutoHolds = File.Exists(Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "no_autoholds"));
#endif

        // The other hand's hold when the player has picked none.
        internal static string OffDefault
        {
            get { return AutoHoldsOn ? OffAuto : OffFlat; }
        }

        // preview.py's numbers for the Automatic hold.
        private const int SlideSteps = 16;          // places tried along the gun (SLIDE_STEPS)
        private const float DraftedLiftMost = 0.08f;  // leg lengths the gun may be lifted to the other hand drafted (DRAFTED_LIFT_MOST)
        private const float MagazineGap = 2.5f;     // fists: a fore part nearer the grip than this is a magazine (MAGAZINE_GAP)
        private const float GripGap = 0.11f;        // leg lengths: the other hand never nearer the holding spot (walk.MOCAP_GRIP_GAP)
        private const float LegModel = 0.481f;      // the base body's leg (walk.LEG), model units
        private const float PlaceLowerMost = 0.6f;  // leg lengths a weapon is lowered at most to clear the head (PLACE_LOWER_MOST)
        private const int AutoHoldKeep = 15;        // frames an Automatic hold's choice of spot is kept before it is looked at again

        // The head's ball as the presets' clearance was measured (preview.head_gap, the Head mesh about
        // walk.LOVIN_HEAD_MIDDLE): its middle from the head bone's head at rest and the half-axes of the ellipsoid fitted
        // to the Head mesh about it (model axes and units; the mesh is within 0.011 of it at the median, 0.046 at most,
        // the chin), measured on Models/v2body.blend on 2026-12-07.
        private static readonly Vector3 HeadMiddleOff = new Vector3(0f, 0.1587f, -0.0192f);
        private static readonly Vector3 HeadAxes = new Vector3(0.1847f, 0.2146f, 0.2012f);
        private const string HeadBone = "spine.006";

        // The chest as an ellipsoid about the chest bone at rest (preview.py's TORSO_MIDDLE, TORSO_AXES, model axes and
        // units): fitted to the Body's vertices between the hips and the neck inside the shoulders on Models/v2body.blend,
        // 2026-12-07. A gun with no stock is kept TorsoClear (leg lengths) clear of it.
        private static readonly Vector3 TorsoMiddleOff = new Vector3(0f, -0.0160f, 0.0233f);
        private static readonly Vector3 TorsoAxes = new Vector3(0.1027f, 0.1010f, 0.0805f);
        private const string TorsoBone = "spine.003";
        private const float TorsoClear = 0.02f;
#if AUTOTEST
        internal static float AutoWeaponClear;   // the last move WeaponClear gave a weapon (model units)
#endif
        private const float WeaponClearMost = 0.12f;   // model units: a gun moved out of a bigger trunk no further (as ArmsOutMost)
        private const float StockTall = 5f;          // fists: a gun's rear end taller than this has no stock (STOCK_TALL)
        private const float FistModel = 0.035f;      // a fist, model units (model_detect.FIST)
        private const float DraftedStraight = 0.94f; // of the other arm's length it is stretched to as a drafted long gun is let down
        private const float DraftedDropMost = 0.5f;  // leg lengths a drafted long gun is let down at most for it
        private const float PistolSpotDown = 0.1f;   // of the art a handgun's other-hand spot is stepped down at most onto an upright part
        private const float PistolPushMost = 0.5f;   // leg lengths an aimed handgun is held out along itself at most, as far as both arms reach
        private const float PistolPullMost = 0.3f;   // leg lengths an aimed handgun is drawn back toward the body at most for the other hand
        private const float MainStretchMost = 0.97f; // the holding arm stretched no further as it is let down (SkinnedFigure.SupportReach)

        // A spot set by hand (weapon_spots.txt) for this weapon drawn so; false for none or "none".
        internal static bool SetSpotOf(ThingDef def, bool slab, string spot, out Vector2 at)
        {
            at = Vector2.zero;
            if (def == null)
            {
                return false;
            }
            if (anchors == null)
            {
                ReadAnchors();
            }
            if ((setSpots.TryGetValue(AnchorKey(def, slab, spot), out at) || setSpots.TryGetValue(def.defName + " any " + spot, out at)) && at.x >= 0f)
            {
                return true;
            }
            // (an "offpalm" line is the other hand's spot too, set exactly: OffPalmExact)
            return spot == "off" && (SetSpotOf(def, slab, "offpalm", out at) || SetSpotOf(def, slab, "offpalm_drafted", out at));
        }

        // Whether weapon_spots.txt sets this weapon's other hand by an "offpalm" line: its palm put right on the spot,
        // turned flat under the weapon, past every automatic rule (the model's surface, the nook, sliding along to reach),
        // for a model the rules read wrong: the nerve spiker's hull and tail fins make one part that isn't convex, kept as
        // its bounding box, so under its fins the palm met the box's bottom 0.2 cells below the hull (Maru, 2026-12-07:
        // "place the offhand in there directly rather than doing with auto rules"; aiming it "was fine before"); the heavy
        // SMG's model is fitted to its art turned a little, and its receiver's missing underside, put back as its bounding
        // box's, is 0.04 below the real one there. "offpalm" holds so drafted and aiming, "offpalm_drafted" drafted only
        // (aiming, its spot is taken as the auto rules take any). preview.py's off_palm_exact.
        internal static bool OffPalmExact(ThingDef def, bool slab, bool aiming)
        {
            Vector2 at;
            return SetSpotOf(def, slab, "offpalm", out at) || (!aiming && SetSpotOf(def, slab, "offpalm_drafted", out at));
        }

        // The fore grip or magazine for the other hand: weapon_spots_auto.txt's line, else the one found on the model;
        // magazine: nearer the grip than MagazineGap fists (unknown for a file line: taken as one); span: along the art (u).
        private static bool ForeOf(ThingDef def, ModelGripFinder.Spots found, out Vector2 fore, out bool magazine, out Vector2 span)
        {
            magazine = true;
            span = Vector2.zero;
            if (found != null && found.fore.HasValue)
            {
                fore = found.fore.Value;
                magazine = found.foreGap < MagazineGap;
                span = found.foreSpan;
                return true;
            }
            if (ForeSpotOf(def, out fore))
            {
                span = new Vector2(fore.x, fore.x);
                return true;
            }
            return false;
        }

        // ---- The learnt places (Models/weapon_places.txt).
        private sealed class PlaceRule
        {
            public string anchor;
            public Vector3 off, way, top;   // Blender's figure axes (x the figure's left, y back, z up), model units
        }

        private static Dictionary<string, PlaceRule> placeRules;
        private static readonly Dictionary<string, float> placeClear = new Dictionary<string, float>();

        private static void ReadPlaces()
        {
            placeRules = new Dictionary<string, PlaceRule>();
            string path = content != null ? Path.Combine(content.RootDir, "Models", "weapon_places.txt") : null;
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
                    float c;
                    if (f.Length == 3 && f[0] == "clear" && float.TryParse(f[2], NumberStyles.Float, CultureInfo.InvariantCulture, out c))
                    {
                        placeClear[f[1]] = c;
                    }
                    else if (f.Length >= 12)
                    {
                        float[] v = new float[9];
                        bool ok = true;
                        for (int i = 0; i < 9 && ok; i++)
                        {
                            ok = float.TryParse(f[3 + i], NumberStyles.Float, CultureInfo.InvariantCulture, out v[i]);
                        }
                        if (ok)
                        {
                            placeRules[f[0] + " " + f[1]] = new PlaceRule
                            {
                                anchor = f[2],
                                off = new Vector3(v[0], v[1], v[2]),
                                way = new Vector3(v[3], v[4], v[5]),
                                top = new Vector3(v[6], v[7], v[8]),
                            };
                        }
                    }
                }
            }
            catch (System.Exception e)
            {
                Log.Warning(Tag + "reading weapon_places.txt failed, weapons keep their stances' places: " + e.Message);
                placeRules.Clear();
            }
        }

        private static PlaceRule RuleOf(string stage, string type)
        {
            if (placeRules == null)
            {
                ReadPlaces();
            }
            PlaceRule r;
            if (placeRules.TryGetValue(stage + " " + type, out r))
            {
                return r;
            }
            bool gunFamily = type == "heavy" || type == "launcher" || type == "rifle" || type == "handgun";
            return gunFamily && placeRules.TryGetValue(stage + " gun", out r) ? r : null;
        }

        // Blender's figure axes to the model's, a left-handed hold mirrored: the export writes (x, y, z) as (-x, z, y) and
        // the loader flips z, so (x, y, z) is the model's (-x, z, -y) (ElbowSwivel's natural way: Blender's (s*0.3, 0.25,
        // -1) is the model's (-s*0.3, -1, -0.25)); the figure faces +z.
        private static Vector3 B2M(Vector3 v, bool left)
        {
            return new Vector3(left ? v.x : -v.x, v.z, -v.y);
        }

        private static Vector3 M2B(Vector3 v, bool left)
        {
            return new Vector3(left ? v.x : -v.x, -v.z, v.y);
        }

        // A feature of the model as a place on its art (u, v), as learn_places.py measures it: the butt and muzzle the
        // middles of its rear and front 8% (END_SLICE) across its height, the centre its box's middle, the grip the
        // holding spot.
        private static readonly Dictionary<WeaponFit.Hold, Vector3[]> featureTris = new Dictionary<WeaponFit.Hold, Vector3[]>();

        // The model's corners laid into the art's square (x, y -0.5..0.5, y up), cached by its fit; null without a model.
        private static Vector3[] ArtTrisOf(Thing weapon)
        {
            ThingModelInfo info;
            WeaponFit.Hold h;
            if (!HeldModel(weapon, out info, out h))
            {
                return null;
            }
            Vector3[] P;
            if (!featureTris.TryGetValue(h, out P))
            {
                Vector3[] soup = WeaponFit.SoupOf(info.Model);
                if (soup != null)
                {
                    P = new Vector3[soup.Length];
                    for (int i = 0; i < soup.Length; i++)
                    {
                        P[i] = h.slab.MultiplyPoint3x4(soup[i]);
                    }
                }
                featureTris[h] = P;
            }
            return P;
        }

        // How tall the rear end (its rear 8%) of a model is, fists, drawn draw (model units) tall: a gun with a stock 3.9
        // at most, the nerve spiker's tail fins 8.5, the beam guns 6.8 to 8.8 (preview.py's auto_placed).
        private static float RearFists(Thing weapon, Vector2 draw)
        {
            Vector3[] P = ArtTrisOf(weapon);
            if (P == null || P.Length == 0)
            {
                return 0f;
            }
            float lo = float.MaxValue, hi = float.MinValue;
            foreach (Vector3 p in P)
            {
                lo = Mathf.Min(lo, p.x);
                hi = Mathf.Max(hi, p.x);
            }
            float ylo = float.MaxValue, yhi = float.MinValue, end = lo + 0.08f * (hi - lo);
            foreach (Vector3 p in P)
            {
                if (p.x < end)
                {
                    ylo = Mathf.Min(ylo, p.y);
                    yhi = Mathf.Max(yhi, p.y);
                }
            }
            return yhi > ylo ? (yhi - ylo) * draw.y / FistModel : 0f;
        }

        private static bool FeatureOf(Thing weapon, string name, Vector2 main, out Vector2 at)
        {
            at = main;
            if (name == "grip")
            {
                return true;
            }
            Vector3[] P = ArtTrisOf(weapon);
            if (P == null || P.Length == 0)
            {
                return false;
            }
            float lo = float.MaxValue, hi = float.MinValue, ylo = float.MaxValue, yhi = float.MinValue;
            foreach (Vector3 p in P)
            {
                lo = Mathf.Min(lo, p.x);
                hi = Mathf.Max(hi, p.x);
                ylo = Mathf.Min(ylo, p.y);
                yhi = Mathf.Max(yhi, p.y);
            }
            if (name == "centre")
            {
                at = new Vector2(0.5f * (lo + hi) + 0.5f, 0.5f * (ylo + yhi) + 0.5f);
                return true;
            }
            // (by whole triangles, as learn_places takes the rows whose first corner is in the end slice: model_tris rows
            // are corners, so every corner in it counts)
            float end = 0.08f * (hi - lo);
            bool butt = name == "butt";
            float rlo = float.MaxValue, rhi = float.MinValue;
            foreach (Vector3 p in P)
            {
                if (butt ? p.x < lo + end : p.x > hi - end)
                {
                    rlo = Mathf.Min(rlo, p.y);
                    rhi = Mathf.Max(rhi, p.y);
                }
            }
            if (rlo > rhi)
            {
                return false;
            }
            at = new Vector2((butt ? lo : hi) + 0.5f, 0.5f * (rlo + rhi) + 0.5f);
            return true;
        }

        // How far the nearest of points is outside the head's ball (leg lengths; below 0 inside).
        private static float HeadGap(SkinnedFigure.Posed fig, List<Vector3> points)
        {
            return EllipsoidGap(fig, HeadBone, HeadMiddleOff, HeadAxes, points);
        }

        // How far the nearest of points is outside the chest's ellipsoid (leg lengths; below 0 inside): preview.torso_gap.
        private static float TorsoGap(SkinnedFigure.Posed fig, List<Vector3> points)
        {
            return EllipsoidGap(fig, TorsoBone, TorsoMiddleOff, TorsoAxes, points);
        }

        // How far the nearest of points is outside an ellipsoid riding a bone (its middle off from the bone's head at rest,
        // its half-axes, model axes and units), leg lengths; below 0 inside.
        private static float EllipsoidGap(SkinnedFigure.Posed fig, string bone, Vector3 middleOff, Vector3 axes, List<Vector3> points)
        {
            Matrix4x4 move;
            Vector3 rest;
            if (!skin.BoneOf(fig, bone, out move) || !skin.RestHeadOf(fig, bone, out rest))
            {
                return float.MaxValue;
            }
            Matrix4x4 back = move.inverse;
            Vector3 c = rest + middleOff;
            float least = float.MaxValue;
            foreach (Vector3 q in points)
            {
                Vector3 d = back.MultiplyPoint3x4(q) - c;
                float n = d.magnitude;
                if (n < 1e-6f)
                {
                    return -1f;
                }
                Vector3 u = d / n;
                float surface = 1f / Mathf.Sqrt(u.x * u.x / (axes.x * axes.x) + u.y * u.y / (axes.y * axes.y) + u.z * u.z / (axes.z * axes.z));
                least = Mathf.Min(least, n - surface);
            }
            return least / LegModel;
        }

        // Where the rule for one stage puts the weapon: its art's middle and axes (x along it to its front, y its top),
        // lowered clear of the head; false with no rule.
        private static bool PlaceByRule(string stage, ThingWithComps weapon, SkinnedFigure.Posed fig, Matrix4x4 whole, bool left,
            Vector2 main, Vector2 draw, float k, List<ModelSolids.Part> parts, Vector3 shoulder, Vector3 sx, Vector3 sy,
            out Vector3 middle, out Vector3 x, out Vector3 y, out Vector3 keepOut)
        {
            middle = x = y = keepOut = Vector3.zero;
            PlaceRule rule = RuleOf(stage, TypeOf(weapon.def));
            Vector2 at;
            if (rule == null || !FeatureOf(weapon, rule.anchor, main, out at))
            {
                return false;
            }
            Quaternion R = whole.rotation;
            Vector3 offset;
            if (stage == "drafted")
            {
                x = (R * B2M(rule.way, left)).normalized;
                Vector3 t = R * B2M(rule.top, left);
                y = (t - x * Vector3.Dot(t, x)).normalized;
                offset = R * B2M(rule.off, left);
            }
            else
            {
                x = sx;
                y = sy;
                Quaternion back = Quaternion.Inverse(R);
                Vector3 X = M2B(back * sx, left), Y = M2B(back * sy, left);
                Vector3 o = X * rule.off.x + Y * rule.off.y + Vector3.Cross(X, Y) * rule.off.z;
                offset = R * B2M(o, left);
            }
            middle = shoulder + offset - x * ((at.x - 0.5f) * draw.x) - y * ((at.y - 0.5f) * draw.y);
            List<Vector3> local = new List<Vector3>();
            if (parts != null)
            {
                Vector3 n = Vector3.Cross(x, y).normalized;
                foreach (ModelSolids.Part part in parts)
                {
                    for (int c = 0; c < 8; c++)
                    {
                        float px = (c & 1) == 0 ? part.lo.x : part.hi.x, py = (c & 2) == 0 ? part.lo.y : part.hi.y, pz = (c & 4) == 0 ? part.lo.z : part.hi.z;
                        local.Add(x * (px * draw.x) + y * (py * draw.y) + n * (pz * k));
                    }
                }
            }
            float clear;
            bool hasClear = placeClear.TryGetValue(stage, out clear);
            // A gun with no stock (its rear end taller than StockTall fists: the nerve spiker's tail fins, the beam guns)
            // pushed forward, level, until it clears the chest by TorsoClear (Maru, 2026-12-07: "spiker goes too far
            // towards the body": placed as a rifle is, rear at the shoulder, its fins went into the chest and face). The
            // chest only: pushed clear of the head too it was held too far off (Maru). Before the lowering for the head.
            // A gun with a stock is meant to sit against the body.
            if (local.Count > 0 && RearFists(weapon, draw) > StockTall)
            {
                // (the model's own corners, not its parts' boxes: a fin's box is twice the fin)
                Vector3 n = Vector3.Cross(x, y).normalized;
                List<Vector3> own = new List<Vector3>();
                foreach (ModelSolids.Part part in parts)
                {
                    if (part.pts != null)
                    {
                        foreach (Vector3 q in part.pts)
                        {
                            own.Add(x * (q.x * draw.x) + y * (q.y * draw.y) + n * (q.z * k));
                        }
                    }
                }
                Vector3 up = (R * Vector3.up).normalized;
                Vector3 ahead = R * Vector3.forward;
                ahead = (ahead - up * Vector3.Dot(ahead, up)).normalized;
                List<Vector3> tp = new List<Vector3>(own.Count);
                Vector3 from = middle;
                System.Func<float, float> tgap = push =>
                {
                    tp.Clear();
                    Vector3 m = from + ahead * (push * LegModel);
                    foreach (Vector3 l in own)
                    {
                        tp.Add(m + l);
                    }
                    return TorsoGap(fig, tp);
                };
                if (tgap(0f) < TorsoClear)
                {
                    float lo = 0f, hi = PlaceLowerMost;
                    if (tgap(hi) >= TorsoClear)
                    {
                        for (int i = 0; i < 12; i++)
                        {
                            float mid = 0.5f * (lo + hi);
                            if (tgap(mid) < TorsoClear)
                            {
                                lo = mid;
                            }
                            else
                            {
                                hi = mid;
                            }
                        }
                    }
                    middle += ahead * (hi * LegModel);
                }
                keepOut = ahead;
            }
            // lowered clear of the head as far as the presets keep theirs: the least drop that does it, by halving
            if (hasClear && local.Count > 0)
            {
                Vector3 down = stage == "drafted" ? -(R * Vector3.up) : -y;
                List<Vector3> pts = new List<Vector3>(local.Count);
                Vector3 placedAt = middle;
                System.Func<float, float> gap = drop =>
                {
                    pts.Clear();
                    Vector3 m = placedAt + down * (drop * LegModel);
                    foreach (Vector3 l in local)
                    {
                        pts.Add(m + l);
                    }
                    return HeadGap(fig, pts);
                };
                if (gap(0f) < clear)
                {
                    float lo = 0f, hi = PlaceLowerMost;
                    if (gap(hi) >= clear)
                    {
                        for (int i = 0; i < 12; i++)
                        {
                            float mid = 0.5f * (lo + hi);
                            if (gap(mid) < clear)
                            {
                                lo = mid;
                            }
                            else
                            {
                                hi = mid;
                            }
                        }
                    }
                    middle += down * (hi * LegModel);
                }
            }
            return true;
        }

        // Places a ranged weapon by the learnt rules (above), drafted and aimed blended by how far the aim is in; gives the
        // turn (whole space) it was turned by, for the holding hand. Drafted, with draftedOff (the other hand's spot under
        // the Automatic hold on a long gun), centred between the shoulders by its two spots. keepOut: for a gun with no
        // stock, the level way (whole space) it was pushed out from the chest, else zero. clearOf: how much of the move
        // keeping it out of a bigger trunk to lay on (the stance's weight). False where no rule applies:
        // melee, thrown, no rule.
        private static bool AutoPlace(WeaponPlaced placed, SkinnedFigure.Posed fig, Matrix4x4 whole, float size, Vector2 main, Vector2? draftedOff,
            float aim, List<ModelSolids.Part> parts, float clearOf, out Quaternion turnBy, out Vector3 keepOut)
        {
            turnBy = Quaternion.identity;
            keepOut = Vector3.zero;
            ThingWithComps weapon = placed.weapon;
            string type = TypeOf(weapon.def);
            if (type == "melee_1h" || type == "melee_2h" || type == "grenade" || Thrown(weapon.def))
            {
                return false;
            }
            Vector2 draw;
            if (!ArtDrawSize(weapon, size, out draw))
            {
                return false;
            }
            float k = ScaleOf(weapon) / WeaponSizeOf(size);
            Vector3 shoulder;
            if (!skin.JointOf(fig, "upper_arm." + (placed.left ? "L" : "R"), out shoulder))
            {
                return false;
            }
            Vector3 sx, sy;
            SpriteAxes(placed.a, placed.top, weapon.def.equippedAngleOffset, out sx, out sy);
            float t = Mathf.Clamp01(aim);
            Vector3 md = Vector3.zero, xd = Vector3.zero, yd = Vector3.zero, ma = Vector3.zero, xa = Vector3.zero, ya = Vector3.zero;
            Vector3 kd = Vector3.zero, ka = Vector3.zero;
            bool d = t < 1f && PlaceByRule("drafted", weapon, fig, whole, placed.left, main, draw, k, parts, shoulder, sx, sy, out md, out xd, out yd, out kd);
            bool a = t > 0f && PlaceByRule("aim", weapon, fig, whole, placed.left, main, draw, k, parts, shoulder, sx, sy, out ma, out xa, out ya, out ka);
            keepOut = d ? kd : ka;
            Vector3 otherShoulder;
            if (d && draftedOff.HasValue && skin.JointOf(fig, "upper_arm." + (placed.left ? "R" : "L"), out otherShoulder))
            {
                // Drafted, slid across the figure until the holding spot and the other hand's are as far in from their own
                // shoulders (Maru, 2026-12-07: "positioning the weapon so those two spots are equally inwards from the
                // shoulders"; the learnt place sat it a little toward the holding side): along the line between the
                // shoulders only. Faded out with the drafted place as the aim comes in.
                Vector3 sideWay = whole.MultiplyVector(Vector3.right).normalized;
                Vector3 e = sideWay * Vector3.Dot(otherShoulder - shoulder, sideWay);
                if (e.sqrMagnitude > 1e-12f)
                {
                    e.Normalize();
                    Vector2 o2 = draftedOff.Value;
                    Vector3 pinMain = md + xd * ((main.x - 0.5f) * draw.x) + yd * ((main.y - 0.5f) * draw.y);
                    Vector3 pinOff = md + xd * ((o2.x - 0.5f) * draw.x) + yd * ((o2.y - 0.5f) * draw.y);
                    float insetMain = Vector3.Dot(pinMain - shoulder, e), insetOff = Vector3.Dot(otherShoulder - pinOff, e);
                    md += e * (0.5f * (insetOff - insetMain));
                }
            }
            Vector3 middle, x, y;
            if (d && a)
            {
                // (the ways blended and made square again: drafted and aimed ways are never opposite)
                middle = Vector3.Lerp(md, ma, t);
                x = Vector3.Lerp(xd, xa, t).normalized;
                y = Vector3.Lerp(yd, ya, t);
                y = (y - x * Vector3.Dot(y, x)).normalized;
            }
            else if (d)
            {
                middle = md;
                x = xd;
                y = yd;
            }
            else if (a)
            {
                middle = ma;
                x = xa;
                y = ya;
            }
            else
            {
                return false;
            }
            // Kept out of a bigger trunk (Fat, Hulk, armour, a thick coat; SkinnedFigure.WeaponClear), clearOf of the way (the
            // stance's weight): the rules were learnt on the bare base body, so there the stock went into the chest, the hand
            // with it, losing ArmsOut's push (Maru, 2026-12-07).
            if (clearOf > 0f && parts != null)
            {
                // The weapon's own points about its middle (whole space, as placed).
                Vector3 n = Vector3.Cross(x, y).normalized;
                List<Vector3> local = new List<Vector3>();
                foreach (ModelSolids.Part part in parts)
                {
                    if (part.pts != null && part.pts.Length > 0)
                    {
                        foreach (Vector3 q in part.pts)
                        {
                            local.Add(x * (q.x * draw.x) + y * (q.y * draw.y) + n * (q.z * k));
                        }
                    }
                    else
                    {
                        for (int corner = 0; corner < 8; corner++)
                        {
                            float px = (corner & 1) == 0 ? part.lo.x : part.hi.x, py = (corner & 2) == 0 ? part.lo.y : part.hi.y, pz = (corner & 4) == 0 ? part.lo.z : part.hi.z;
                            local.Add(x * (px * draw.x) + y * (py * draw.y) + n * (pz * k));
                        }
                    }
                }
                List<Vector3> pts = new List<Vector3>(local.Count);
                foreach (Vector3 l in local)
                {
                    pts.Add(middle + l);
                }
                Vector3 cleared = skin.WeaponClear(fig, whole, pts, WeaponClearMost);
                cleared *= Mathf.Clamp01(clearOf);
                middle += cleared;
#if AUTOTEST
                AutoWeaponClear = cleared.magnitude / whole.MultiplyVector(Vector3.up).magnitude;
#endif
            }
            // the hold's a and top from the art's axes (SpriteAxes turned back), and its hand so ArtPoint gives middle
            float o = weapon.def.equippedAngleOffset * Mathf.Deg2Rad, c = Mathf.Cos(o), sn = Mathf.Sin(o);
            Vector3 na = (x * c + y * sn).normalized, ntop = (-x * sn + y * c).normalized;
            placed.a = na;
            placed.top = ntop;
            placed.hand = middle - na * (placed.hold.behind * Mathf.Max(draw.x, draw.y)) + (x * placed.slide.x + y * placed.slide.y);
            turnBy = Quaternion.LookRotation(Vector3.Cross(x, y), y) * Quaternion.Inverse(Quaternion.LookRotation(Vector3.Cross(sx, sy), sy));
            return true;
        }

        // ---- The Automatic hold's choice, kept a few frames per pawn (each try is a contact move).
        private sealed class AutoHoldKept
        {
            public int frame;
            public ThingDef def;
            public bool aiming;
            public string want;    // the grip tool's choice of turn it was picked for
            public Vector2 start;  // the spot it started from (the player's point, or the found one)
            public Vector2 off;
            public string hold;
        }

        private static readonly Dictionary<int, AutoHoldKept> autoHoldsKept = new Dictionary<int, AutoHoldKept>();

        // An aimed handgun's push along itself (leg lengths, ContactGrip) as last worked out outside a shot's kick, per pawn.
        private sealed class PushKept
        {
            public ThingDef def;
            public float t;
        }

        private static readonly Dictionary<int, PushKept> pushesKept = new Dictionary<int, PushKept>();
    }
}
