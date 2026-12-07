using System.Collections.Generic;
using IsoRim;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Both hands meeting a held 3D model (Maru, 2026-12-06; anim_scripts/preview.py's hold_by_spots, reach_main,
    // contact_move, curl_fingers: change the two together). Where the weapon is drawn as IsoRim's model and it has spots:
    //   - the weapon stays where the stance's hold puts it (PlaceWeapon), sized about the middle of its two spots rather
    //     than about the holding fist, so a weapon drawn smaller or bigger than its stance was posed for has both hands
    //     come in toward it, not the other hand pulled in past its place;
    //   - each hand is brought to its spot: its fist to the spot's line through the weapon, then along the way its palm
    //     faces until the palm meets the model's surface, then, on a gun, across the part under the spot until its side is
    //     in the nook between the opened thumb (walk.THUMB_OPEN) and the index finger; the holding hand a little back
    //     along a gun after (GripBack);
    //   - on a gun the other hand's turn is the hold the player picks in the grip tool (OffHoldOf): flat under the gun,
    //     palm up, fingers square to its length (the default); upright on a fore grip or magazine (in front of it at rest,
    //     round to its side aiming); or as the stance turns it;
    //   - each hand's fingers curl round the model as far as they go before going into it (SkinnedFigure.CurlFingers).
    // IsoRim's models leave faces off (most boxes have no underside), so the model is rebuilt as solid parts first
    // (ModelSolids, anim_scripts/grip_detect/model_parts.py). The weapon placed so is kept for DrawWeapon (contactHeld),
    // as placing it again from the moved holding hand would put the spot back in the fist.
    public static partial class WalkFigures
    {
        // The nook between the thumb, opened as weapon clips open it, and the index finger: its point from the fist and the
        // way it opens, in the hand's rest frame, model units for the base hand (the right; the left mirrored, as
        // PalmPoint). Measured by anim_scripts/nook_point.py (its game numbers); copied into preview.py's NOOK_POINT and
        // NOOK_OPENS too. Run it again when the hand mesh or walk.THUMB_OPEN changes.
        private static readonly Vector3 NookPointR = new Vector3(0.0071f, 0.0056f, 0.0198f);
        private static readonly Vector3 NookOpensR = new Vector3(0.9982f, 0.0496f, -0.0347f);
        private const float NookMost = 0.035f;     // model units: the most the nook moves a hand (a fist's depth)
        private const float GripBack = 0.005f;     // model units the holding hand goes back along a gun from its nook (Maru)
        private const float FingerHalf = 0.006f;   // model units: a finger's palm side from its bone line
        private const float FingerTip = 1.109f;    // the finger's last bone against the first's length (v2 rig)
        private const float UprightAim = 0.5f;     // aimed this far, an upright other hand comes round to the fore grip's side
        // Degrees an arm the clip has nearly straight has its elbow lifted out from the natural way when its hand is
        // brought to the model (ReachKeepingSwivel): the aims' own lifts are 30 and 10 on the rifle, 15 and 10 on the
        // pistol. preview.py's STRAIGHT_LIFT.
        private const float StraightLiftMain = 30f, StraightLiftOther = 10f;
        // The pawn size the spots were posed at (a grown man's at the default options: the anchors autotest's SizeOf),
        // against which a weapon's size now is measured.
        private const float AnchorPosedSize = 1.118f;

        internal static Vector3 NookPoint(string side)
        {
            return side == "L" ? new Vector3(-NookPointR.x, NookPointR.y, NookPointR.z) : NookPointR;
        }

        internal static Vector3 NookOpens(string side)
        {
            return side == "L" ? new Vector3(-NookOpensR.x, NookOpensR.y, NookOpensR.z) : NookOpensR;
        }

        // The mod option (on), and AUTOTEST's <config>/M3AT/no_contact to compare.
        internal static bool ContactOn
        {
            get
            {
#if AUTOTEST
                if (NoContact)
                {
                    return false;
                }
#endif
                return SettingsMod.Settings == null || SettingsMod.Settings.modelHands;
            }
        }

#if AUTOTEST
        private static readonly bool NoContact = System.IO.File.Exists(System.IO.Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "no_contact"));
        internal static readonly Dictionary<int, string> AutoContact = new Dictionary<int, string>();
        private static readonly string OffHoldTest = LaunchEnv.Get("M3AT_OFFHOLD_TEST");
#endif

        // How the other hand holds a gun drawn as its model (the grip tool's choice, Settings.offHolds by defName).
        internal const string OffFlat = "flat", OffUpright = "upright", OffStance = "stance";

        internal static string OffHoldOf(ThingDef def)
        {
            string hold;
#if AUTOTEST
            if (OffHoldTest != null)
            {
                return OffHoldTest;   // M3AT_OFFHOLD_TEST=flat|upright|stance: every gun so held for the run, nothing saved
            }
#endif
            Settings s = SettingsMod.Settings;
            return def != null && s != null && s.offHolds != null && s.offHolds.TryGetValue(def.defName, out hold) ? hold : OffFlat;
        }

        // A weapon's art laid where it is placed (PlaceWeapon's space: model units, the whole move in): its middle, its
        // own axes (x toward its front, y its top), the face normal the model's z goes along, its size, and the model's z
        // scale (slab z to model units, as SpotSpan has it).
        private struct ArtFrame
        {
            public Vector3 middle, sx, sy, n;
            public Vector2 draw;
            public float k;

            public Vector3 ToSlab(Vector3 p)
            {
                Vector3 r = p - middle;
                return new Vector3(Vector3.Dot(r, sx) / draw.x, Vector3.Dot(r, sy) / draw.y, Vector3.Dot(r, n) / k);
            }

            public Vector3 SlabWay(Vector3 v)
            {
                return new Vector3(Vector3.Dot(v, sx) / draw.x, Vector3.Dot(v, sy) / draw.y, Vector3.Dot(v, n) / k);
            }

            public Vector3 Point(Vector2 spot)
            {
                return middle + sx * ((spot.x - 0.5f) * draw.x) + sy * ((spot.y - 0.5f) * draw.y);
            }
        }

        private static bool FrameOf(WeaponPlaced placed, float size, out ArtFrame f)
        {
            f = new ArtFrame();
            Vector2 draw;
            if (!ArtDrawSize(placed.weapon, size, out draw))
            {
                return false;
            }
            SpriteAxes(placed.a, placed.top, placed.weapon.def.equippedAngleOffset, out f.sx, out f.sy);
            f.n = Vector3.Cross(f.sx, f.sy).normalized;
            f.draw = draw;
            f.middle = ArtPoint(placed, draw, new Vector2(0.5f, 0.5f));
            f.k = ScaleOf(placed.weapon) / WeaponSizeOf(size);
            return f.k > 0f;
        }

        // A spot's line through the weapon, at its middle there (the pin the preview draws).
        private static Vector3 PinOf(WeaponPlaced placed, ArtFrame f, Vector2 spot, float size)
        {
            return f.Point(spot) + f.n * SpotDepth(placed.weapon, AsSlab(placed.weapon), spot, size);
        }

        // For the grip tool: a gun drawn as its 3D model, whose other hand's hold can be picked.
        internal static bool ModelGunHeld(ThingWithComps weapon)
        {
            return weapon != null && ContactOn && GunHeld(weapon.def) && !AsSlab(weapon) && ModelSolids.Of(weapon) != null;
        }

        private static bool GunHeld(ThingDef def)
        {
            string type = TypeOf(def);
            return type != "melee_1h" && type != "melee_2h" && type != "bow" && type != "grenade" && !Thrown(def);
        }

        // How far to move a hand whose fist is at fist (turned by turn, whole space: rest frame to as placed) so it holds
        // the weapon at spot: contact_move's, above.
        private static Vector3 ContactMove(WeaponPlaced placed, ArtFrame f, List<ModelSolids.Part> parts, float size, string side, Vector2 spot,
            Vector3 fist, Quaternion turn, float handScale, bool nook)
        {
            Vector3 pin = PinOf(placed, f, spot, size);
            Vector3 palm = fist + turn * PalmPoint(side) * handScale;
            Vector3 facing = (turn * PalmFacing(side)).normalized;
            Vector3 move = pin - fist;
            float mu;
            if (parts != null && ModelSolids.SurfaceAlong(parts, f.ToSlab(pin), f.SlabWay(facing), out mu))
            {
                move += facing * Vector3.Dot(pin + facing * mu - (palm + move), facing);
            }
            else
            {
                float want = Vector3.Dot(pin, f.n) - Vector3.Dot(facing, f.n) * SpotHalf(placed.weapon, AsSlab(placed.weapon), spot, size);
                move += f.n * (want - Vector3.Dot(palm + move, f.n));
            }
            if (nook && parts != null)
            {
                Vector3 nookAt = fist + move + turn * NookPoint(side) * handScale;
                Vector3 way = turn * NookOpens(side);
                Vector2 bar;
                if (ModelSolids.BarAxis(parts, f.ToSlab(pin), out bar))
                {
                    Vector3 h = (f.sx * bar.x + f.sy * bar.y).normalized;
                    way = way - facing * Vector3.Dot(way, facing) - h * Vector3.Dot(way, h);
                    if (way.magnitude > 0.3f)   // (a nook opening along the part: nothing to move)
                    {
                        way.Normalize();
                        if (ModelSolids.SurfaceAlong(parts, f.ToSlab(pin), f.SlabWay(way), out mu))
                        {
                            float d = Mathf.Clamp(Vector3.Dot(pin + way * mu - nookAt, way), -NookMost * handScale, NookMost * handScale);
                            move += way * d;
                        }
                    }
                }
            }
            return move;
        }

        // A hand turned so its fingers point fingers and its palm faces palm (whole space, unit; palm made square to
        // fingers): its turn in model space before the whole move (Posed.turn's), as HoldSupport takes it.
        private static Quaternion HandTurnTo(string side, Vector3 fingers, Vector3 palm, Matrix4x4 whole)
        {
            Vector3 along;
            if (!skin.GripOf(side, out along))
            {
                along = Vector3.down;
            }
            Vector3 f0 = Vector3.ProjectOnPlane(PalmFacing(side), along.normalized);
            Quaternion back = Quaternion.Inverse(whole.rotation);
            Vector3 F = (back * fingers).normalized;
            Vector3 U = Vector3.ProjectOnPlane(back * palm, F);
            return Quaternion.LookRotation(F, U) * Quaternion.Inverse(Quaternion.LookRotation(along.normalized, f0));
        }

        // Which side of the hand its thumb is on at rest (+1: along Cross(along, palm facing)), from where the thumb's
        // root is (its bone head) against the wrist; 0 for a rig without a thumb.
        private static float ThumbSide(SkinnedFigure.Posed fig, string side)
        {
            Vector3 along, thumb, wrist;
            if (!skin.GripOf(side, out along) || !skin.RestHeadOf(fig, "thumb." + side, out thumb) || !skin.RestHeadOf(fig, "hand." + side, out wrist))
            {
                return 0f;
            }
            return Mathf.Sign(Vector3.Dot(thumb - wrist, Vector3.Cross(along.normalized, PalmFacing(side))));
        }

        private sealed class ContactHold
        {
            public int frame;
            public WeaponPlaced placed;
        }

        // The weapon as ContactGrip placed it this frame, by pawn, for DrawWeapon.
        private static readonly Dictionary<int, ContactHold> contactHeld = new Dictionary<int, ContactHold>();

        private static WeaponPlaced ContactPlaced(Pawn pawn)
        {
            ContactHold h;
            return contactHeld.TryGetValue(pawn.thingIDNumber, out h) && h.frame == Time.frameCount ? h.placed : null;
        }

        // Both hands to a held model (above), between Chain and Finish, w of the way; false where it doesn't apply (drawn
        // as its slab, no model, no spot for the holding hand, a hold not on the hand), to be held the old way.
        private static bool ContactGrip(Pawn pawn, Ease ease, SkinnedFigure.Posed fig, Matrix4x4 whole, float size, float w)
        {
            if (!ContactOn || ease.stance == null)
            {
                return false;
            }
            WeaponPlaced placed = PlaceWeapon(pawn, ease.stance, fig, size, ease);
            if (placed == null || placed.hold.line != "hand")
            {
                return false;
            }
            ThingWithComps weapon = placed.weapon;
            bool slab = AsSlab(weapon);
            List<ModelSolids.Part> parts = slab ? null : ModelSolids.Of(weapon);
            if (parts == null)
            {
                return false;
            }
            Vector3 own;
            Vector2 main;
            if (GripOverrideOf(weapon.def, out own) && own.x >= 0f)
            {
                main = new Vector2(own.x, own.y);
            }
            else if (!MainAnchorOf(weapon.def, slab, out main))
            {
                return false;
            }
            string side = placed.left ? "L" : "R", other = placed.left ? "R" : "L";
            bool gun = GunHeld(weapon.def);

            // The other hand's spot: the player's, else (held upright) the fore grip or magazine found, else the anchors'.
            string hold = gun ? OffHoldOf(weapon.def) : OffStance;
            Vector2 off = Vector2.zero;
            bool two = !SpotSetNone(weapon.def, slab, "off");
            Vector2 fore;
            if (two && OffHandOf(weapon.def, out off))
            {
            }
            else if (two && hold == OffUpright && ForeSpotOf(weapon.def, out fore))
            {
                off = fore;
            }
            else
            {
                two = two && OffAnchorOf(weapon.def, slab, out off);
            }

            // Sized about the middle of its spots: as placed, the holding spot is in the fist at the size drawn now; moved so
            // the middle is where it was at the size the spots were posed at.
            Graphic g = weapon.Graphic;
            float posedScale;
            Vector2 draw;
            if (g != null && AnchorScaleOf(weapon.def, slab, out posedScale) && ArtDrawSize(weapon, size, out draw))
            {
                Vector2 posed = g.drawSize * posedScale / (AnchorPosedSize / PawnSize);
                Vector2 pivot = two ? (main + off) * 0.5f : main;
                Vector3 sx, sy;
                SpriteAxes(placed.a, placed.top, weapon.def.equippedAngleOffset, out sx, out sy);
                placed.hand += sx * ((pivot.x - main.x) * (posed.x - draw.x)) + sy * ((pivot.y - main.y) * (posed.y - draw.y));
            }
            ArtFrame f;
            if (!FrameOf(placed, size, out f))
            {
                return false;
            }

            // Both hands' targets from the pose as Chain left it (the other hand's stance place is kept against the holding
            // hand's, SupportOf, so it is read before that hand moves).
            Vector3 fist, wrist;
            Matrix4x4 bone;
            if (!FistOf(fig, side, out fist) || !skin.JointOf(fig, "hand." + side, out wrist) || !skin.BoneOf(fig, "hand." + side, out bone))
            {
                return false;
            }
            float hs = skin.HandScaleOf(fig, side);
            Vector3 move = ContactMove(placed, f, parts, size, side, main, fist, bone.rotation, hs, gun);
            if (gun)
            {
                move -= f.sx * (GripBack * hs);   // a little back along the gun (its art's front is +x)
            }
            Vector3 mainWrist = wrist + move;

            bool otherOn = false;
            Vector3 otherWrist = Vector3.zero;
            Quaternion otherTurn = Quaternion.identity;
            if (two)
            {
                Vector3 aim = (placed.hold.aim.normalized + Vector3.down * placed.hold.drop).normalized;
                Vector3 oWrist, oFist, oWristNow;
                Quaternion oTurn;
                if (skin.SupportOf(fig, ease.stance, other, aim, out oWrist, out oTurn, true) && FistOf(fig, other, out oFist)
                    && skin.JointOf(fig, "hand." + other, out oWristNow))
                {
                    Vector3 pin = PinOf(placed, f, off, size);
                    Vector3 shoulder;
                    skin.JointOf(fig, "upper_arm." + other, out shoulder);
                    float near = Vector3.Dot(shoulder - pin, f.n) > 0f ? 1f : -1f;   // the side of the weapon the arm comes from
                    Vector2 bar;
                    bool upright = hold == OffUpright && ModelSolids.BarAxis(parts, f.ToSlab(pin), out bar) && Mathf.Abs(bar.y) > Mathf.Abs(bar.x);
                    if (gun && hold != OffStance)
                    {
                        float thumb = ThumbSide(fig, other);
                        if (upright && (ease.aim < UprightAim))
                        {
                            // at rest, in front of it: the palm on its front face (toward the stock), the fingers round it
                            // across the gun, the thumb up
                            oTurn = HandTurnTo(other, -f.n * near, -f.sx, whole);
                            if (Vector3.Dot(whole.rotation * oTurn * Vector3.Cross(Grip(other), PalmFacing(other)) * thumb, f.sy) < 0f)
                            {
                                oTurn = HandTurnTo(other, f.n * near, -f.sx, whole);
                            }
                        }
                        else if (upright)
                        {
                            // aiming, round to its side: the palm on the gun's face, the fingers along it, the thumb up
                            oTurn = HandTurnTo(other, f.sx, -f.n * near, whole);
                            if (Vector3.Dot(whole.rotation * oTurn * Vector3.Cross(Grip(other), PalmFacing(other)) * thumb, f.sy) < 0f)
                            {
                                oTurn = HandTurnTo(other, -f.sx, -f.n * near, whole);
                            }
                        }
                        else
                        {
                            // flat under it, palm up, the fingers square to its length away from the arm
                            oTurn = HandTurnTo(other, -f.n * near, f.sy, whole);
                        }
                    }
                    // its fist as it will be turned, from where the stance puts its wrist
                    Quaternion turnNow = whole.rotation * oTurn;
                    float ohs = skin.HandScaleOf(fig, other);
                    Vector3 fistThen = oWrist + turnNow * Grip(other) * (skin.HandGrip >= 0f ? skin.HandGrip : HandGrip) * ohs;
                    otherWrist = oWrist + ContactMove(placed, f, parts, size, other, off, fistThen, turnNow, ohs, gun && upright);   // (the nook only held upright round a part: a flat palm was slid off to the side under the gun; preview.py)
                    otherTurn = oTurn;
                    otherOn = true;
                }
            }

            // Each elbow kept at its swivel, not in the plane it bent in (SkinnedFigure.ReachKeepingSwivel): the hands can
            // be taken far from where the clip put them.
            skin.ReachKeepingSwivel(fig, whole, side, mainWrist, w, StraightLiftMain);
            if (otherOn)
            {
                skin.HoldSupport(fig, whole, other, otherWrist, otherTurn, w, new Vector2(StraightLiftMain, StraightLiftOther),
                                 gun && ease.aim >= UprightAim && TypeOf(weapon.def) != "handgun" ? whole.inverse.MultiplyVector(f.sx) : (Vector3?)null);   // (aiming a gun with a stock only: preview.py)
            }
            if (FingerCurlOn)
            {
                System.Func<Vector3, bool> inside = p => ModelSolids.Inside(parts, f.ToSlab(p));
                skin.CurlFingers(fig, whole, side, PalmFacing(side), FingerHalf * hs, FingerTip, inside, w);
                if (otherOn)
                {
                    skin.CurlFingers(fig, whole, other, PalmFacing(other), FingerHalf * skin.HandScaleOf(fig, other), FingerTip, inside, w);
                }
            }
            skin.Reached(fig, whole);
            contactHeld[pawn.thingIDNumber] = new ContactHold { frame = Time.frameCount, placed = placed };
#if AUTOTEST
            AutoContact[pawn.thingIDNumber] = "main (" + main.x.ToString("F3") + ", " + main.y.ToString("F3") + ") moved " + move.magnitude.ToString("F3")
                + (otherOn ? ", other " + hold + " (" + off.x.ToString("F3") + ", " + off.y.ToString("F3") + ")" : ", one hand");
#endif
            return true;
        }

        // The way the hand's fist closes from its wrist at rest (along the hand bone), unit.
        private static Vector3 Grip(string side)
        {
            Vector3 along;
            return skin.GripOf(side, out along) ? along.normalized : Vector3.down;
        }

        private static bool FingerCurlOn
        {
            get { return SettingsMod.Settings == null || SettingsMod.Settings.modelHands; }
        }

        // The fore grip or magazine found on a weapon's model for the other hand held upright: Models/weapon_spots_auto.txt's
        // fore line (anim_scripts/grip_detect/model_detect.py --spots), as for the anchors a place on the art.
        private static Dictionary<string, Vector2> foreSpots;

        internal static bool ForeSpotOf(ThingDef def, out Vector2 at)
        {
            at = Vector2.zero;
            if (foreSpots == null)
            {
                foreSpots = new Dictionary<string, Vector2>();
                string path = content != null ? System.IO.Path.Combine(content.RootDir, "Models", "weapon_spots_auto.txt") : null;
                if (path != null && System.IO.File.Exists(path))
                {
                    try
                    {
                        foreach (string raw in System.IO.File.ReadAllLines(path))
                        {
                            int hash = raw.IndexOf('#');
                            string[] w = (hash >= 0 ? raw.Substring(0, hash) : raw).Split((char[])null, System.StringSplitOptions.RemoveEmptyEntries);
                            float u, v;
                            if (w.Length == 5 && w[2] == "fore" && float.TryParse(w[3], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out u)
                                && float.TryParse(w[4], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out v))
                            {
                                foreSpots[w[0]] = new Vector2(u, v);
                            }
                        }
                    }
                    catch (System.Exception e)
                    {
                        Log.Warning(Tag + "reading weapon_spots_auto.txt failed: " + e.Message);
                    }
                }
            }
            return def != null && foreSpots.TryGetValue(def.defName, out at);
        }
    }

    // IsoRim's weapon models as solid parts laid into the art's square and the slab's z (anim_scripts/grip_detect/
    // model_parts.py; change the two together). The faces are grouped by touching corners; a group all in one plane (the
    // outline shell, a decal) is left out; a part is the intersection of its faces' planes, outward from its middle, and
    // its bounding box's six planes, which put back a face left off (always square to the model's axes). A part not
    // convex keeps its box alone.
    internal static class ModelSolids
    {
        internal sealed class Part
        {
            public Vector3[] n;
            public float[] d;
            public Vector3 lo, hi;
            public Vector2 axis;   // its corners' long axis across the art's face

            public bool Contains(Vector3 p)
            {
                for (int i = 0; i < n.Length; i++)
                {
                    if (Vector3.Dot(n[i], p) + d[i] > 1e-6f)
                    {
                        return false;
                    }
                }
                return true;
            }

            public bool Span(Vector3 P, Vector3 f, out float a, out float b)
            {
                a = -1e9f;
                b = 1e9f;
                for (int i = 0; i < n.Length; i++)
                {
                    float nf = Vector3.Dot(n[i], f), rhs = -(Vector3.Dot(n[i], P) + d[i]);
                    if (nf > 1e-9f)
                    {
                        b = Mathf.Min(b, rhs / nf);
                    }
                    else if (nf < -1e-9f)
                    {
                        a = Mathf.Max(a, rhs / nf);
                    }
                    else if (rhs < -1e-9f)
                    {
                        return false;
                    }
                }
                return a <= b;
            }
        }

        private static readonly Dictionary<WeaponFit.Hold, List<Part>> made = new Dictionary<WeaponFit.Hold, List<Part>>();

        // The held weapon's parts, made once per model and fit; null for a weapon without a model.
        internal static List<Part> Of(Thing weapon)
        {
            ThingModelInfo info;
            WeaponFit.Hold h;
            if (!WalkFigures.HeldModelOf(weapon, out info, out h))
            {
                return null;
            }
            List<Part> parts;
            if (made.TryGetValue(h, out parts))
            {
                return parts;
            }
            Vector3[] soup = WeaponFit.SoupOf(info.Model);
            Matrix4x4 m = h.slab;
            if (Vector3.Dot(Vector3.Cross(m.GetColumn(0), m.GetColumn(1)), m.GetColumn(2)) < 0f)   // (as SpotSpan has it)
            {
                m = m * Matrix4x4.Scale(new Vector3(1f, 1f, -1f));
            }
            parts = soup != null ? Build(soup, m) : null;
            if (parts != null && parts.Count == 0)
            {
                parts = null;
            }
            made[h] = parts;
            return parts;
        }

        private static List<Part> Build(Vector3[] soup, Matrix4x4 m)
        {
            int faces = soup.Length / 3;
            Vector3[] P = new Vector3[faces * 3];
            for (int i = 0; i < P.Length; i++)
            {
                P[i] = m.MultiplyPoint3x4(soup[i]);
            }
            // faces joined by touching corners
            int[] parent = new int[faces];
            for (int i = 0; i < faces; i++)
            {
                parent[i] = i;
            }
            System.Func<int, int> root = null;
            root = i =>
            {
                while (parent[i] != i)
                {
                    parent[i] = parent[parent[i]];
                    i = parent[i];
                }
                return i;
            };
            Dictionary<long, int> owner = new Dictionary<long, int>();
            const float eps = 2e-4f;
            for (int i = 0; i < faces; i++)
            {
                for (int c = 0; c < 3; c++)
                {
                    Vector3 p = P[i * 3 + c];
                    long key = ((long)Mathf.RoundToInt(p.x / eps) * 73856093L) ^ ((long)Mathf.RoundToInt(p.y / eps) * 19349663L) ^ ((long)Mathf.RoundToInt(p.z / eps) * 83492791L);
                    int j;
                    if (owner.TryGetValue(key, out j))
                    {
                        int a = root(i), b = root(j);
                        if (a != b)
                        {
                            parent[a] = b;
                        }
                    }
                    else
                    {
                        owner[key] = i;
                    }
                }
            }
            Dictionary<int, List<int>> groups = new Dictionary<int, List<int>>();
            for (int i = 0; i < faces; i++)
            {
                int r = root(i);
                List<int> g;
                if (!groups.TryGetValue(r, out g))
                {
                    groups[r] = g = new List<int>();
                }
                g.Add(i);
            }
            List<Part> parts = new List<Part>();
            foreach (List<int> g in groups.Values)
            {
                Part part = PartOf(P, g);
                if (part != null)
                {
                    parts.Add(part);
                }
            }
            return parts;
        }

        private static Part PartOf(Vector3[] P, List<int> g)
        {
            Vector3 lo = Vector3.one * float.MaxValue, hi = Vector3.one * float.MinValue, mid = Vector3.zero;
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    Vector3 p = P[f * 3 + c];
                    lo = Vector3.Min(lo, p);
                    hi = Vector3.Max(hi, p);
                    mid += p;
                }
            }
            mid /= g.Count * 3;
            // all in one plane: a sheet with no inside
            Vector3 n0 = Vector3.Cross(P[g[0] * 3 + 1] - P[g[0] * 3], P[g[0] * 3 + 2] - P[g[0] * 3]);
            if (n0.sqrMagnitude > 1e-20f)
            {
                n0.Normalize();
                bool flat = true;
                foreach (int f in g)
                {
                    for (int c = 0; c < 3 && flat; c++)
                    {
                        flat = Mathf.Abs(Vector3.Dot(P[f * 3 + c] - P[g[0] * 3], n0)) < 1e-4f;
                    }
                }
                if (flat)
                {
                    return null;
                }
            }
            List<Vector3> ns = new List<Vector3>();
            List<float> ds = new List<float>();
            HashSet<long> seen = new HashSet<long>();
            System.Action<Vector3, float> add = (n, d) =>
            {
                long key = ((long)Mathf.RoundToInt(n.x * 1000f) * 73856093L) ^ ((long)Mathf.RoundToInt(n.y * 1000f) * 19349663L)
                    ^ ((long)Mathf.RoundToInt(n.z * 1000f) * 83492791L) ^ ((long)Mathf.RoundToInt(d * 10000f) * 2654435761L);
                if (seen.Add(key))
                {
                    ns.Add(n);
                    ds.Add(d);
                }
            };
            foreach (int f in g)
            {
                Vector3 a = P[f * 3], b = P[f * 3 + 1], c = P[f * 3 + 2];
                Vector3 n = Vector3.Cross(b - a, c - a);
                if (n.sqrMagnitude < 1e-20f)
                {
                    continue;
                }
                n.Normalize();
                float d = -Vector3.Dot(n, a);
                if (Vector3.Dot(n, mid) + d > 0f)   // outward: the middle is inside
                {
                    n = -n;
                    d = -d;
                }
                add(n, d);
            }
            add(Vector3.right, -hi.x);
            add(Vector3.up, -hi.y);
            add(Vector3.forward, -hi.z);
            add(Vector3.left, lo.x);
            add(Vector3.down, lo.y);
            add(Vector3.back, lo.z);
            Part part = new Part { n = ns.ToArray(), d = ds.ToArray(), lo = lo, hi = hi };
            bool convex = true;
            foreach (int f in g)
            {
                for (int c = 0; c < 3 && convex; c++)
                {
                    for (int i = 0; i < part.n.Length && convex; i++)
                    {
                        convex = Vector3.Dot(part.n[i], P[f * 3 + c]) + part.d[i] < 1e-3f;
                    }
                }
            }
            if (!convex)
            {
                part.n = new[] { Vector3.right, Vector3.up, Vector3.forward, Vector3.left, Vector3.down, Vector3.back };
                part.d = new[] { -hi.x, -hi.y, -hi.z, lo.x, lo.y, lo.z };
            }
            // its corners' long axis across the art's face (x, y)
            float sxx = 0f, sxy = 0f, syy = 0f;
            int count = 0;
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    Vector3 p = P[f * 3 + c] - mid;
                    sxx += p.x * p.x;
                    sxy += p.x * p.y;
                    syy += p.y * p.y;
                    count++;
                }
            }
            float angle = 0.5f * Mathf.Atan2(2f * sxy, sxx - syy);
            part.axis = new Vector2(Mathf.Cos(angle), Mathf.Sin(angle));
            return part;
        }

        internal static bool Inside(List<Part> parts, Vector3 p)
        {
            for (int i = 0; i < parts.Count; i++)
            {
                if (parts[i].Contains(p))
                {
                    return true;
                }
            }
            return false;
        }

        // The model's surface met coming along the line P + mu f from the -f side, near P (model_parts.surface_along): where
        // the run of solid the line is in at P begins (the parts' spans joined where they touch); for P outside the model,
        // the nearest run's start. False where the line misses the model.
        internal static bool SurfaceAlong(List<Part> parts, Vector3 P, Vector3 f, out float mu)
        {
            mu = 0f;
            List<Vector2> spans = new List<Vector2>();
            float a, b;
            for (int i = 0; i < parts.Count; i++)
            {
                if (parts[i].Span(P, f, out a, out b))
                {
                    spans.Add(new Vector2(a, b));
                }
            }
            if (spans.Count == 0)
            {
                return false;
            }
            spans.Sort((x, y) => x.x.CompareTo(y.x));
            List<Vector2> runs = new List<Vector2>();
            foreach (Vector2 s in spans)
            {
                if (runs.Count > 0 && s.x <= runs[runs.Count - 1].y + 1e-6f)
                {
                    Vector2 last = runs[runs.Count - 1];
                    runs[runs.Count - 1] = new Vector2(last.x, Mathf.Max(last.y, s.y));
                }
                else
                {
                    runs.Add(s);
                }
            }
            float best = float.MaxValue;
            foreach (Vector2 r in runs)
            {
                if (r.x - 1e-6f <= 0f && 0f <= r.y + 1e-6f)
                {
                    mu = r.x;
                    return true;
                }
                float near = Mathf.Min(Mathf.Abs(r.x), Mathf.Abs(r.y));
                if (near < best)
                {
                    best = near;
                    mu = r.x;
                }
            }
            return true;
        }

        // The long axis of the part P is in (the smallest such), else of the nearest part (preview.py's bar_axis).
        internal static bool BarAxis(List<Part> parts, Vector3 P, out Vector2 axis)
        {
            axis = Vector2.right;
            Part best = null;
            float bestSize = float.MaxValue, bestGap = float.MaxValue;
            bool inside = false;
            foreach (Part part in parts)
            {
                if (part.Contains(P))
                {
                    Vector3 e = part.hi - part.lo;
                    float sz = e.x * e.y * e.z;
                    if (!inside || sz < bestSize)
                    {
                        best = part;
                        bestSize = sz;
                    }
                    inside = true;
                }
                else if (!inside)
                {
                    float gap = (Vector3.Max(part.lo, Vector3.Min(part.hi, P)) - P).magnitude;
                    if (gap < bestGap)
                    {
                        best = part;
                        bestGap = gap;
                    }
                }
            }
            if (best == null)
            {
                return false;
            }
            axis = best.axis;
            return true;
        }
    }
}
