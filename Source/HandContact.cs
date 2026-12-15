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

        // The way a handle runs through the closed fist toward the thumb's end, in the hand's rest frame (the right; the left
        // mirrored): walk.tool_fist's way (TOOL_FIST_TILT, TOOL_FIST_CANT), what the tools' handles were fitted to on the v2
        // hand, the armature's (x, y, z) as (-x, z, -y). Keep in step with walk.py.
        private static readonly Vector3 HandleLineR = new Vector3(0.5965f, 0.1784f, 0.7826f);

        internal static Vector3 HandleLine(string side)
        {
            return side == "L" ? new Vector3(-HandleLineR.x, HandleLineR.y, HandleLineR.z) : HandleLineR;
        }

        // A two-handed melee weapon's other hand (2026-12-13, Maru: "the offhand palm sets at the wrong angle relative to the
        // blade and clips even further through it during the swing, should keep the palm locked holding the hilt the whole
        // time"): turned with its handle line along the grip (ContactGrip's otherAt), and kept on its spot through a blow
        // (OffLockedInBlow), where the blow had let both hands go and the other followed the clip's own hand, posed against
        // walk.py's weapon rather than the one the game draws. M3AT_MELEE_OFF=old (AUTOTEST) for the old hold, to compare.
#if AUTOTEST
        private static readonly bool MeleeOffOld = LaunchEnv.Get("M3AT_MELEE_OFF") == "old";
        private static bool MeleeOffAlong => !MeleeOffOld;
#else
        private const bool MeleeOffAlong = true;
#endif

        // Whether a weapon's other hand stays on it through a blow (above): two-handed melee weapons.
        internal static bool OffLockedInBlow(ThingWithComps weapon)
        {
            return MeleeOffAlong && weapon != null && !GunHeld(weapon.def) && !OneHanded(weapon.def) && TypeOf(weapon.def) == "melee_2h";
        }

        internal static Vector3 NookPoint(string side)
        {
            return side == "L" ? new Vector3(-NookPointR.x, NookPointR.y, NookPointR.z) : NookPointR;
        }

        internal static Vector3 NookOpens(string side)
        {
            return side == "L" ? new Vector3(-NookOpensR.x, NookOpensR.y, NookOpensR.z) : NookOpensR;
        }

        // Always on (Maru, 2026-12-07: integral to the weapon holds, so its option, "Hands meet 3D weapon models", was taken
        // out); AUTOTEST's <config>/M3AT/no_contact turns it off for a run, to compare.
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
                return true;
            }
        }

#if AUTOTEST
        private static readonly bool NoContact = System.IO.File.Exists(System.IO.Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "no_contact"));
        internal static readonly Dictionary<int, string> AutoContact = new Dictionary<int, string>();
        private static readonly string OffHoldTest = LaunchEnv.Get("M3AT_OFFHOLD_TEST");
#endif

        // How the other hand holds a gun drawn as its model (the grip tool's choice, Settings.offHolds by defName): Automatic,
        // flat or upright. Only the hand's turn: where it goes is the Automatic hold's in every case (AutoOffHold). The
        // stance's own turn (OffStance) is a melee weapon's alone; offered for guns until 2026-12-08 (Maru: "we're doing
        // everything with the auto system now"), a choice of it saved since is read as Automatic.
        internal const string OffFlat = "flat", OffUpright = "upright", OffStance = "stance";

        internal static string OffHoldOf(ThingDef def)
        {
            string hold = null;
#if AUTOTEST
            if (OffHoldTest != null)
            {
                hold = OffHoldTest;   // M3AT_OFFHOLD_TEST=auto|flat|upright: every gun so held for the run, nothing saved
            }
#endif
            Settings s = SettingsMod.Settings;
            if (hold == null && (def == null || s == null || s.offHolds == null || !s.offHolds.TryGetValue(def.defName, out hold)))
            {
                hold = null;
            }
            return hold == OffFlat || hold == OffUpright || (hold == OffAuto && AutoHoldsOn) ? hold : OffDefault;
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
            public float w;   // how far the hands were brought onto it (ContactGrip's w)
        }

        // The weapon as ContactGrip placed it this frame, by pawn, for DrawWeapon.
        private static readonly Dictionary<int, ContactHold> contactHeld = new Dictionary<int, ContactHold>();

        private static WeaponPlaced ContactPlaced(Pawn pawn, out float w)
        {
            ContactHold h;
            bool now = contactHeld.TryGetValue(pawn.thingIDNumber, out h) && h.frame == Time.frameCount;
            w = now ? h.w : 0f;
            return now ? h.placed : null;
        }

        // The weapon w of the way from where the holding hand's clip hold puts it (plain) to where ContactGrip placed it
        // (contact): its place, its way and top, its slide. The hands are brought onto the model only w of the way (as a
        // blow eases back into the stance, HeldWeight), so drawn wholly at the contact place the weapon jumped in the
        // hands on the tick the hold took over again, eight ticks after every two-handed hit (2026-12-08, Maru: the
        // weapon "jumps/jiggles in the hands just after the swing hits"; the meleetiming film's outline changed 2.8 times
        // as much on that tick as on the one before).
        private static WeaponPlaced BlendPlaced(WeaponPlaced plain, WeaponPlaced contact, float w)
        {
            if (plain == null || plain.weapon != contact.weapon || w >= 1f)
            {
                return contact;
            }
            w = Mathf.Clamp01(w);
            Quaternion from = Quaternion.LookRotation(plain.a, plain.top), to = Quaternion.LookRotation(contact.a, contact.top);
            Quaternion turn = Quaternion.Slerp(from, to, w);
            return new WeaponPlaced
            {
                weapon = contact.weapon, hold = contact.hold, left = contact.left,
                hand = Vector3.Lerp(plain.hand, contact.hand, w), closed = Vector3.Lerp(plain.closed, contact.closed, w),
                a = turn * Vector3.forward, top = turn * Vector3.up, slide = Vector2.Lerp(plain.slide, contact.slide, w),
                fist = contact.fist, handTurn = contact.handTurn
            };
        }

        // Both hands to a held model (above), between Chain and Finish, w of the way; false where it doesn't apply (drawn
        // as its slab, no model, no spot for the holding hand, a hold not on the hand), to be held the old way. With
        // Automatic holds on (AutoHolds.cs), the spots found on the model, the learnt place and the Automatic hold.
        // offLock: the other hand held at least this far (OffLockedInBlow, through a blow that lets the hands go by w), on
        // its spot of the weapon as DrawWeapon will draw it (w of the way from the plain hold to this one, BlendPlaced).
        private static bool ContactGrip(Pawn pawn, Ease ease, SkinnedFigure.Posed fig, Matrix4x4 whole, float size, float w, float offLock = 0f)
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
            bool auto = AutoHoldsOn;
            ModelGripFinder.Spots found = auto ? AutoSpotsOf(weapon, size) : null;
            // The holding hand's spot: the player's, else one set by hand (weapon_spots.txt), else the one found on the
            // model, else the posed anchors'.
            Vector3 own;
            Vector2 main;
            if (GripOverrideOf(weapon.def, out own) && own.x >= 0f)
            {
                main = new Vector2(own.x, own.y);
            }
            else if (SetSpotOf(weapon.def, slab, "main", out main))
            {
            }
            else if (found != null && found.main.HasValue)
            {
                main = found.main.Value;
            }
            else if (!MainAnchorOf(weapon.def, slab, out main))
            {
                return false;
            }
            string side = placed.left ? "L" : "R", other = placed.left ? "R" : "L";
            bool gun = GunHeld(weapon.def);

            // The other hand's spot likewise (the player's first, drafted or aiming); the found ones say "one hand" by having
            // none. The player's is where the Automatic hold starts from, unless pinned (OffPinned).
            string hold = gun ? OffHoldOf(weapon.def) : OffStance;
            Vector2 off = Vector2.zero;
            bool two = !SpotSetNone(weapon.def, slab, "off") && !OneHanded(weapon.def);   // (the one-handed pistol: none)
            bool playerOff = false, pinned = false;
            bool aiming = ease.aim >= UprightAim;
            Vector2 fore = Vector2.zero, foreSpan = Vector2.zero;
            bool magazine = true;
            bool hasFore = gun && ForeOf(weapon.def, found, out fore, out magazine, out foreSpan);
            bool exactOff = gun && OffPalmExact(weapon.def, slab, ease.aim >= UprightAim);
            bool handgun = gun && TypeOf(weapon.def) == "handgun";
            // In a shot's kick the fire_ clip draws the arms back, so the spots the hands held a moment before seemed out
            // of reach, and the searches below slid the other hand back along the gun (and drew a handgun in) for the
            // length of each kick, the hands shifting about on the gun at every shot (Maru, 2026-12-14). Through a kick
            // the choices made before it are kept.
            bool kicking = gun && aiming && KickOf(pawn, false) > 0f;
            bool twoAsked = two;
            if (two && hold == OffUpright && hasFore)
            {
                off = fore;
            }
            else if (two && SetSpotOf(weapon.def, slab, "off", out off))
            {
            }
            else if (two && found != null && found.main.HasValue)
            {
                two = found.off.HasValue;
                off = two ? found.off.Value : Vector2.zero;
            }
            else
            {
                two = two && OffAnchorOf(weapon.def, slab, out off);
            }
            // The player's point over it (one set makes the weapon two-handed though the model's spots say one hand); the
            // spot it would have had kept, for the Automatic hold to fall back on where no place reaches (AutoOffHold).
            Vector2 autoOff = off;
            bool autoTwo = two;
            Vector2 point;
            if (twoAsked && OffHandOf(weapon.def, aiming, out point))
            {
                off = point;
                two = true;
                playerOff = true;
                pinned = OffPinned(weapon.def);
            }

            // Placed by the learnt rule (AutoHolds.cs), the holding hand turned with it; else sized about the middle of
            // its spots: as placed, the holding spot is in the fist at the size drawn now; moved so the middle is where it
            // was at the size the spots were posed at.
            // Drafted, a long gun's other hand takes its spot (on the magazine or fore grip if it is there; a point the
            // player set is where it starts, AutoOffHold), and the gun is placed centred between the shoulders by the two spots (AutoPlace; preview.py's
            // drafted_off). Whatever the hold's turn: until 2026-12-08 a point set in the grip tool, or a hold other than
            // Automatic, left all this out and the hand went for the spot whether or not the arm reached it, the gun dragged
            // to the hand where it didn't.
            // The gun is centred by the automatic spot even with a point set: centred by a point at the front (u 0.97),
            // a Hulk's rifle was thrown up over its shoulder (griptool autotest, 2026-12-08). The point then only says
            // where on the gun so placed the hand goes.
            Vector2? draftedOff = null;
            if (auto && gun && autoTwo && TypeOf(weapon.def) != "handgun")
            {
                draftedOff = hasFore && foreSpan.x - 0.02f <= autoOff.x && autoOff.x <= foreSpan.y + 0.02f ? fore : autoOff;
            }
            Quaternion turnBy = Quaternion.identity;
            Vector3 keepOut = Vector3.zero;
#if AUTOTEST
            AutoWeaponClear = 0f;
#endif
            // (not the one-handed pistol: the learnt rule is the two-handed pistol's, and laid the gun across the belly in
            // its low ready by the hip; its own hold puts it in the fist as its clips were posed)
            bool autoPlaced = auto && !OneHanded(weapon.def) && AutoPlace(placed, fig, whole, size, main, draftedOff, ease.aim, parts,
                ArmsOutOn ? ease.armsOut : 0f, out turnBy, out keepOut);
            if (!autoPlaced)
            {
                keepOut = Vector3.zero;
            }
            if (!autoPlaced)
            {
                turnBy = Quaternion.identity;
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
            Quaternion mainTurn = bone.rotation;
            if (autoPlaced)
            {
                // the holding hand turned with the weapon about its wrist (keeping how it holds it)
                fist = wrist + turnBy * (fist - wrist);
                mainTurn = turnBy * mainTurn;
            }
            Vector3 move = ContactMove(placed, f, parts, size, side, main, fist, mainTurn, hs, gun);
            if (gun)
            {
                move -= f.sx * (GripBack * hs);   // a little back along the gun (its art's front is +x)
            }
            Vector3 mainWrist = wrist + move;

#if AUTOTEST
            string pullSeen = "", reachSeen = "";
#endif
            bool otherOn = false;
            Vector3 otherWrist = Vector3.zero;
            Quaternion otherTurn = Quaternion.identity;
            if (two)
            {
                Vector3 aim = (placed.hold.aim.normalized + Vector3.down * placed.hold.drop).normalized;
                Vector3 oWrist, oFist, oWristNow, shoulder;
                Quaternion oTurn;
                if (skin.SupportOf(fig, ease.stance, other, aim, out oWrist, out oTurn, true) && FistOf(fig, other, out oFist)
                    && skin.JointOf(fig, "hand." + other, out oWristNow) && skin.JointOf(fig, "upper_arm." + other, out shoulder))
                {
                    float thumb = ThumbSide(fig, other);
                    float ohs = skin.HandScaleOf(fig, other);
                    Quaternion stanceTurn = oTurn;
                    // Where the other wrist goes, and its turn, to hold the weapon at spot held how (flat, upright or the
                    // stance's turn): preview.py's move_for.
                    System.Func<Vector2, string, Quaternion, Vector3> otherAt = null;
                    Quaternion lastTurn = stanceTurn;
                    otherAt = (spot, how, turn0) =>
                    {
                        Vector3 pin = PinOf(placed, f, spot, size);
                        float near = Vector3.Dot(shoulder - pin, f.n) > 0f ? 1f : -1f;   // the side of the weapon the arm comes from
                        Vector2 bar;
                        bool upright = how == OffUpright && !exactOff && ModelSolids.BarAxis(parts, f.ToSlab(pin), out bar) && Mathf.Abs(bar.y) > Mathf.Abs(bar.x);
                        Quaternion t = turn0;
                        if (!gun && MeleeOffAlong)
                        {
                            // A two-handed melee weapon: the hand turned the least from the stance's so its fist's handle
                            // line (HandleLine, walk.tool_fist's) runs along the grip, the thumb toward the blade, as the
                            // holding hand's does (Maru, 2026-12-13: the stance's own turn set the palm at an angle to the
                            // blade, the grip passing through it). The blade's way on the weapon: from this spot to the
                            // holding hand's.
                            Vector3 blade = PinOf(placed, f, main, size) - PinOf(placed, f, spot, size);
                            if (blade.sqrMagnitude > 1e-10f)
                            {
                                Vector3 want = Quaternion.Inverse(whole.rotation) * blade.normalized;
                                t = Quaternion.FromToRotation(turn0 * HandleLine(other), want) * turn0;
                            }
                        }
                        else if (gun && how != OffStance)
                        {
                            if (upright && (!aiming || handgun))
                            {
                                // at rest, in front of it: the palm on its front face (toward the stock), the fingers round
                                // it across the gun, the thumb up; a handgun so aiming too, wrapped round the front of its grip
                                t = HandTurnTo(other, -f.n * near, -f.sx, whole);
                                if (Vector3.Dot(whole.rotation * t * Vector3.Cross(Grip(other), PalmFacing(other)) * thumb, f.sy) < 0f)
                                {
                                    t = HandTurnTo(other, f.n * near, -f.sx, whole);
                                }
                            }
                            else if (upright)
                            {
                                // aiming, round to its side: the palm on the gun's face, the fingers along it, the thumb up
                                t = HandTurnTo(other, f.sx, -f.n * near, whole);
                                if (Vector3.Dot(whole.rotation * t * Vector3.Cross(Grip(other), PalmFacing(other)) * thumb, f.sy) < 0f)
                                {
                                    t = HandTurnTo(other, -f.sx, -f.n * near, whole);
                                }
                            }
                            else
                            {
                                // flat under it, palm up, the fingers square to its length away from the arm
                                t = HandTurnTo(other, -f.n * near, f.sy, whole);
                            }
                        }
                        lastTurn = t;
                        // its fist as it will be turned, from where the stance puts its wrist
                        Quaternion turnNow = whole.rotation * t;
                        Vector3 fistThen = oWrist + turnNow * Grip(other) * (skin.HandGrip >= 0f ? skin.HandGrip : HandGrip) * ohs;
                        if (exactOff)
                        {
                            // the palm right on the spot (OffPalmExact)
                            return oWrist + PinOf(placed, f, spot, size) - (fistThen + turnNow * PalmPoint(other) * ohs);
                        }
                        // (the nook only held upright round a part: a flat palm was slid off to the side under the gun)
                        return oWrist + ContactMove(placed, f, parts, size, other, spot, fistThen, turnNow, ohs, gun && upright);
                    };

                    string how = hold;
                    if (gun)
                    {
                        // Drafted, a long gun is let down until the other arm is only just bent (Maru, 2026-12-07: "shift
                        // the weapon down until the offhand is just barely bent"): straight down the figure, the least drop
                        // that stretches it to DraftedStraight of its length, by halving; the holding arm never past
                        // MainStretchMost. Where the arm can't reach the spot at all, raised instead by the least that brings
                        // it to DraftedStraight (at most DraftedDropMost): the nerve spiker, let down for its tall fins to
                        // clear the head, had its other hand slid back to the holding hand, the hands crossed (Maru). Only
                        // past that is the hand slid back (AutoOffHold). preview.py's DRAFTED_STRAIGHT.
                        bool letDown = autoPlaced && draftedOff.HasValue && !aiming;
                        Vector3 leg = -whole.MultiplyVector(Vector3.up) * LegModel;   // one leg length down, whole space
                        Vector3 hand0 = placed.hand, mainWrist0 = mainWrist;
                        System.Func<float, Vector2, string, bool> fits = (drop, at, h) =>
                        {
                            placed.hand = hand0 + leg * drop;
                            FrameOf(placed, size, out f);
                            bool ok = skin.ArmStretch(fig, whole, other, otherAt(at, h, stanceTurn)) < DraftedStraight
                                && skin.ArmStretch(fig, whole, side, mainWrist0 + leg * drop) < MainStretchMost;
                            placed.hand = hand0;
                            FrameOf(placed, size, out f);
                            return ok;
                        };
                        System.Func<Vector2, string, bool> reachesRaised = (at, h) => letDown && fits(-DraftedDropMost, at, h);
#if AUTOTEST
                        {
                            float sc = whole.MultiplyVector(Vector3.up).magnitude;
                            Vector3 wr0 = otherAt(off, hold == OffAuto ? OffFlat : hold, stanceTurn);
                            reachSeen = ", at (" + off.x.ToString("F3") + ") spot " + ((PinOf(placed, f, off, size) - shoulder).magnitude / sc).ToString("F3")
                                + " wrist " + ((wr0 - shoulder).magnitude / sc).ToString("F3") + " lack " + skin.ArmLack(fig, whole, other, wr0).ToString("F3")
                                + " stretch " + skin.ArmStretch(fig, whole, other, wr0).ToString("F3")
                                + " stance wrist " + ((oWrist - shoulder).magnitude / sc).ToString("F3") + " now " + ((oWristNow - shoulder).magnitude / sc).ToString("F3");
                        }
#endif
                        AutoOffHold(pawn, weapon.def, fig, whole, f, parts, main, gun, aiming, hasFore, fore, magazine, foreSpan,
                                    shoulder, other, stanceTurn, otherAt, reachesRaised, exactOff || pinned, hold, playerOff, autoTwo ? autoOff : off, kicking, ref off, out how);
                        if (handgun && aiming)
                        {
                            // Aiming a handgun, held out along itself as far as both arms reach (Maru, 2026-12-07: "hold
                            // the weapon as far outwards as it can as the arms can reach"), the other hand kept on its own
                            // spot ("rather than falling back to the main grip"), at most PistolPushMost; where it can't
                            // reach even so, drawn back along itself toward the body until it can ("pulled back towards the
                            // body slightly until they can"), at most PistolPullMost. By halving; the holding hand with it,
                            // never past SupportReach of its arm. preview.py's PISTOL_PUSH_MOST, PISTOL_PULL_MOST.
                            Vector3 ahead = f.sx.normalized * (LegModel * whole.MultiplyVector(Vector3.up).magnitude);
                            Vector2 at_ = off;
                            string h_ = how;
                            System.Func<float, bool> reachedAt = t =>
                            {
                                placed.hand = hand0 + ahead * t;
                                FrameOf(placed, size, out f);
                                bool got = skin.ArmLack(fig, whole, other, otherAt(at_, h_, stanceTurn)) <= 0f
                                    && skin.ArmLack(fig, whole, side, mainWrist0 + ahead * t) <= 0f;
                                placed.hand = hand0;
                                FrameOf(placed, size, out f);
                                return got;
                            };
                            float t0;
                            PushKept pushKept;
                            if (kicking && pushesKept.TryGetValue(pawn.thingIDNumber, out pushKept) && pushKept.def == weapon.def)
                            {
                                t0 = pushKept.t;   // (held where it was before the shot)
                            }
                            else if (reachedAt(0f))
                            {
                                t0 = PistolPushMost;
                                if (!reachedAt(t0))
                                {
                                    float lo = 0f, hi = t0;
                                    for (int i = 0; i < 10; i++)
                                    {
                                        float mid = 0.5f * (lo + hi);
                                        if (reachedAt(mid))
                                        {
                                            lo = mid;
                                        }
                                        else
                                        {
                                            hi = mid;
                                        }
                                    }
                                    t0 = lo;
                                }
                            }
                            else
                            {
                                t0 = -PistolPullMost;
                                if (reachedAt(t0))
                                {
                                    float lo = t0, hi = 0f;
                                    for (int i = 0; i < 10; i++)
                                    {
                                        float mid = 0.5f * (lo + hi);
                                        if (reachedAt(mid))
                                        {
                                            lo = mid;
                                        }
                                        else
                                        {
                                            hi = mid;
                                        }
                                    }
                                    t0 = lo;
                                }
                            }
                            if (!kicking)
                            {
                                pushesKept[pawn.thingIDNumber] = new PushKept { def = weapon.def, t = t0 };
                                if (pushesKept.Count > 400)
                                {
                                    pushesKept.Clear();
                                }
                            }
                            placed.hand = hand0 + ahead * t0;
                            FrameOf(placed, size, out f);
                            mainWrist = mainWrist0 + ahead * t0;
                        }
                        if (letDown)
                        {
                            Vector2 off_ = off;
                            string how_ = how;
                            System.Func<float, float, float> edge = (ok, bad) =>
                            {
                                for (int i = 0; i < 10; i++)
                                {
                                    float mid = 0.5f * (ok + bad);
                                    if (fits(mid, off_, how_))
                                    {
                                        ok = mid;
                                    }
                                    else
                                    {
                                        bad = mid;
                                    }
                                }
                                return ok;
                            };
                            float drop = 0f;
                            if (fits(0f, off_, how_))
                            {
                                drop = fits(DraftedDropMost, off_, how_) ? DraftedDropMost : edge(0f, DraftedDropMost);
                            }
                            else if (fits(-DraftedDropMost, off_, how_))
                            {
                                drop = edge(-DraftedDropMost, 0f);
                            }
                            placed.hand = hand0 + leg * drop;
                            FrameOf(placed, size, out f);
                            mainWrist = mainWrist0 + leg * drop;
                        }
                    }
                    otherWrist = otherAt(off, how, stanceTurn);
                    otherTurn = lastTurn;
                    hold = how;
                    otherOn = true;
                }
            }

            // Each elbow kept at its swivel, not in the plane it bent in (SkinnedFigure.ReachKeepingSwivel): the hands can
            // be taken far from where the clip put them. The holding hand first turned with an automatically placed weapon.
            if (autoPlaced)
            {
                Quaternion back = Quaternion.Inverse(whole.rotation);
                skin.TurnHand(fig, side, back * turnBy * whole.rotation, w);
            }

            skin.ReachKeepingSwivel(fig, whole, side, mainWrist, w, StraightLiftMain);
            float otherW = Mathf.Max(w, offLock);
            if (otherOn && otherW > w + 1e-4f)
            {
                // Held on through a blow: the other hand's place on the weapon carried to where the weapon will be drawn,
                // w of the way from its plain hold (the holding hand as the blow has it now) to this one.
                WeaponPlaced plainNow = PlaceWeapon(pawn, ease.stance, fig, size, ease);
                if (plainNow != null && plainNow.weapon == placed.weapon)
                {
                    WeaponPlaced drawn = BlendPlaced(plainNow, placed, w);
                    Quaternion by = Quaternion.LookRotation(drawn.a, drawn.top) * Quaternion.Inverse(Quaternion.LookRotation(placed.a, placed.top));
                    otherWrist = drawn.hand + by * (otherWrist - placed.hand);
                    otherTurn = Quaternion.Inverse(whole.rotation) * by * whole.rotation * otherTurn;
                }
            }
            if (otherOn)
            {
                // (the weapon moved with the holding hand where the other arm fell short and HoldSupport brought that hand
                // toward the other shoulder: placed apart from the hand, it was left behind, the palm off the gun, Maru
                // 2026-12-07, once AutoPlace's bulk push set guns further out)
#if AUTOTEST
                float stretchSeen = skin.ArmStretch(fig, whole, other, otherWrist);
#endif
                Vector3 pulled = skin.HoldSupport(fig, whole, other, otherWrist, otherTurn, otherW, new Vector2(StraightLiftMain, StraightLiftOther),
                                 gun && aiming && TypeOf(weapon.def) != "handgun" ? whole.inverse.MultiplyVector(f.sx) : (Vector3?)null,   // (aiming a gun with a stock only: preview.py)
                                 keepOut.sqrMagnitude > 1e-8f ? whole.inverse.MultiplyVector(keepOut) : (Vector3?)null);
                placed.hand += pulled;
                FrameOf(placed, size, out f);
#if AUTOTEST
                pullSeen = ", cleared " + AutoWeaponClear.ToString("F3") + ", other arm stretch " + stretchSeen.ToString("F3") + ", main pulled " + (pulled.magnitude / whole.MultiplyVector(Vector3.up).magnitude).ToString("F3") + " (model units)";
#endif
            }
            System.Func<Vector3, bool> inside = p => ModelSolids.Inside(parts, f.ToSlab(p));
            skin.CurlFingers(fig, whole, side, PalmFacing(side), FingerHalf * hs, FingerTip, inside, w);
            if (otherOn)
            {
                skin.CurlFingers(fig, whole, other, PalmFacing(other), FingerHalf * skin.HandScaleOf(fig, other), FingerTip, inside, otherW);
            }
            skin.Reached(fig, whole);
            contactHeld[pawn.thingIDNumber] = new ContactHold { frame = Time.frameCount, placed = placed, w = w };
#if AUTOTEST
            AutoContact[pawn.thingIDNumber] = "main (" + main.x.ToString("F3") + ", " + main.y.ToString("F3") + ") moved " + move.magnitude.ToString("F3")
                + (otherOn ? ", other " + hold + " (" + off.x.ToString("F3") + ", " + off.y.ToString("F3") + ")" : ", one hand")
                + (auto ? (found != null ? ", found" : ", none found") + (autoPlaced ? ", placed by rule" : "") : ", auto off") + pullSeen + reachSeen;
#endif
            return true;
        }

        // The Automatic hold (AutoHolds.cs; preview.py's hold_by_spots): which spot the other hand takes and how it holds
        // it. Drafted, a long gun on its own spot (AutoPlace centres the gun on it), a handgun in line with its own shoulder
        // where the arm hangs to it; aiming, upright on a real fore
        // grip it reaches, else flat, slid back to where it reaches. Kept AutoHoldKeep frames per pawn.
        // want: the grip tool's choice of the hand's turn (OffHoldOf); Automatic picks it as above, flat or upright keep it
        // wherever the hand goes. own: off is the player's point (drafted or aiming), kept where the arm reaches it and slid
        // back along the gun from it where it doesn't, never moved onto the found fore grip (Maru, 2026-12-08: a point set
        // is a start, the automatic rules still mend one the arm can't reach). exact: the palm set exactly, or the player's
        // point pinned: never slid. autoOff: the spot the hand would have had with no point set; drafted, where no place from
        // the player's point back reaches, the hand goes there rather than staying on the point with the gun dragged to it
        // (a Hulk's rifle pulled 0.10 model units with a point at its front, the griptool autotest 2026-12-08). kicking: in
        // a shot's kick, when the last choice is kept whatever its age.
        private static void AutoOffHold(Pawn pawn, ThingDef def, SkinnedFigure.Posed fig, Matrix4x4 whole, ArtFrame f, List<ModelSolids.Part> parts,
            Vector2 main, bool gun, bool aiming, bool hasFore, Vector2 fore, bool magazine, Vector2 foreSpan, Vector3 shoulder, string other,
            Quaternion stanceTurn, System.Func<Vector2, string, Quaternion, Vector3> otherAt, System.Func<Vector2, string, bool> reachesRaised,
            bool exact, string want, bool own, Vector2 autoOff, bool kicking, ref Vector2 off, out string how)
        {
            bool picks = want != OffFlat && want != OffUpright;   // the turn is the Automatic hold's to pick
            how = picks ? OffFlat : want;
            if (!gun || exact)
            {
                // (a palm set exactly, or the player's point pinned: on its spot, never slid; a pinned point on the fore
                // grip or magazine held upright round it, as the Automatic hold would)
                if (gun && picks && hasFore && foreSpan.x - 0.02f <= off.x && off.x <= foreSpan.y + 0.02f)
                {
                    how = OffUpright;
                }
                return;
            }
            Vector2 start = off;
            AutoHoldKept kept;
            if (autoHoldsKept.TryGetValue(pawn.thingIDNumber, out kept) && kept.def == def && kept.aiming == aiming && kept.want == want
                && kept.start == start && ((Time.frameCount - kept.frame < AutoHoldKeep && Time.frameCount >= kept.frame) || kicking))
            {
                // (through a shot's kick, however old: ContactGrip's kicking)
                off = kept.off;
                how = kept.hold;
                return;
            }
            if (TypeOf(def) == "handgun")
            {
                // A handgun, drafted and aiming, held as on a fore grip (Maru, 2026-12-07: "strongly prefer to do a foregrip
                // style offhand for both carrying and aiming"; "wrap the grip"): upright round the magazine if one hangs
                // ahead of the grip (the machine pistol), else round the front of the grip at its foot (the found spot), over
                // the holding hand's fingers; on the upright part (a short magazine's spot came where it meets the body,
                // read as a bar along the gun, and the hand went flat: stepped down it by a hundredth of the art, at most
                // PistolSpotDown). preview.py's pistol.
                // (the player's point kept as set)
                if (hasFore && !own)
                {
                    off = fore;
                }
                for (int i = 0; !own && i <= Mathf.RoundToInt(PistolSpotDown / 0.01f); i++)
                {
                    Vector2 bar;
                    if (ModelSolids.BarAxis(parts, new Vector3(off.x - 0.5f, off.y - 0.01f * i - 0.5f, 0f), out bar) && Mathf.Abs(bar.y) > Mathf.Abs(bar.x))
                    {
                        off = new Vector2(off.x, off.y - 0.01f * i);
                        break;
                    }
                }
                how = picks ? OffUpright : want;
                autoHoldsKept[pawn.thingIDNumber] = new AutoHoldKept { frame = Time.frameCount, def = def, aiming = aiming, want = want, start = start, off = off, hold = how };
                return;
            }
            System.Func<Vector3, bool> reaches = wr => skin.ArmLack(fig, whole, other, wr) <= 0f;
            float least = main.x + GripGap * LegModel / Mathf.Max(f.draw.x, 1e-4f);
            float v0 = off.y;
            System.Func<float, Vector2> spotAt = u =>
            {
                // at the height the detector put the spot where the gun is there, else on the middle of the lowest part
                ModelSolids.Part low = null;
                bool atHeight = false;
                foreach (ModelSolids.Part pt in parts)
                {
                    if (pt.lo.x <= u - 0.5f && u - 0.5f <= pt.hi.x)
                    {
                        atHeight |= pt.lo.y <= v0 - 0.5f && v0 - 0.5f <= pt.hi.y;
                        if (low == null || pt.lo.y < low.lo.y)
                        {
                            low = pt;
                        }
                    }
                }
                return low == null || atHeight ? new Vector2(u, v0) : new Vector2(u, 0.5f * (low.lo.y + low.hi.y) + 0.5f);
            };
            System.Func<float, bool> onFore = u => hasFore && foreSpan.x - 0.02f <= u && u <= foreSpan.y + 0.02f;
            bool slid = false;   // moved off the player's point (own) to where the arm reaches
            if (aiming && !own && want != OffFlat && hasFore && !magazine && reaches(otherAt(fore, OffUpright, stanceTurn)))
            {
                off = fore;
                how = OffUpright;
            }
            if (!aiming && TypeOf(def) != "handgun")
            {
                // drafted, a long gun: its own spot (the receiver's middle between the magazine and the barrel,
                // ModelGripFinder.ReceiverMiddle), upright on the magazine or fore grip if it is there; AutoPlace centred the
                // gun on it and the holding spot (Maru, 2026-12-07)
                if (!reaches(otherAt(off, how, stanceTurn)) && !reachesRaised(off, how) && off.x > least)
                {
                    // out of the arm's reach even with the gun raised (ContactGrip): slid back along the gun to the
                    // furthest place it reaches (as aiming, below), rather than the whole gun hauled up to that shoulder.
                    // Where no place reaches, kept on its own spot, and HoldSupport brings the gun the rest of the way
                    // toward that shoulder: slid to the last place, beside the holding hand, it was laid flat through the
                    // magazine (Maru, 2026-12-07, a Hulk's wide shoulders and the gun kept off its chest: "the left hand
                    // could easily reach the normal receiver spot ... which would be a more suitable spot with the wide
                    // shoulders").
                    float from = off.x;
                    for (int i = 1; i <= SlideSteps; i++)
                    {
                        Vector2 cand = spotAt(from + (least - from) * i / SlideSteps);
                        if (reaches(otherAt(cand, picks ? OffFlat : want, stanceTurn)))
                        {
                            off = cand;
                            how = picks ? OffFlat : want;
                            slid = true;
                            break;
                        }
                    }
                    if (own && !slid && autoOff.x < off.x)
                    {
                        off = autoOff;
                        how = picks ? OffFlat : want;
                        slid = true;
                    }
                }
                if (want != OffFlat && onFore(off.x))
                {
                    off = own && !slid ? off : fore;   // (the player's point on it kept as set)
                    how = OffUpright;
                }
            }
            else if (!aiming)
            {
                // drafted, a handgun: the place on the gun nearest the other shoulder's line across the figure, among those
                // the arm reaches with the gun lifted to it at most DraftedLiftMost
                float front = float.MinValue;
                foreach (ModelSolids.Part pt in parts)
                {
                    front = Mathf.Max(front, pt.hi.x);
                }
                front = front + 0.5f - (least - main.x);
                Vector3 sideWay = whole.MultiplyVector(Vector3.right).normalized;
                float bestNear = float.MaxValue, bestLack = float.MaxValue;
                Vector2 pickNear = off, pickLack = off;
                for (int i = 0; i <= SlideSteps; i++)
                {
                    float u = least + (front - least) * i / SlideSteps;
                    Vector2 cand = spotAt(u);
                    float lack = skin.ArmLack(fig, whole, other, otherAt(cand, OffFlat, stanceTurn)) / LegModel;
                    float across = Mathf.Abs(Vector3.Dot(f.Point(cand) - shoulder, sideWay));
                    if (lack <= DraftedLiftMost && across < bestNear)
                    {
                        bestNear = across;
                        pickNear = cand;
                    }
                    if (lack < bestLack)
                    {
                        bestLack = lack;
                        pickLack = cand;
                    }
                }
                Vector2 pick = bestNear < float.MaxValue ? pickNear : pickLack;
                if (onFore(pick.x))
                {
                    off = fore;
                    how = OffUpright;
                }
                else
                {
                    off = pick;
                    how = OffFlat;
                }
            }
            else if (!reaches(otherAt(off, how, stanceTurn)) && off.x > least)
            {
                // aiming, a spot of its own it can reach: slid back along the gun to the furthest place it reaches
                string h = !picks ? want : how == OffUpright ? OffFlat : how;
                Vector2 best = spotAt(least);
                float from = off.x;
                for (int i = 1; i <= SlideSteps; i++)
                {
                    Vector2 cand = spotAt(from + (least - from) * i / SlideSteps);
                    if (reaches(otherAt(cand, h, stanceTurn)))
                    {
                        best = cand;
                        break;
                    }
                }
                off = best;
                how = h;
                slid = true;
                if (want != OffFlat && onFore(off.x))
                {
                    off = fore;
                    how = OffUpright;
                }
            }
            else if (aiming && own && picks && onFore(off.x))
            {
                how = OffUpright;   // the player's point on the fore grip or magazine it reaches: held upright round it
            }
            autoHoldsKept[pawn.thingIDNumber] = new AutoHoldKept { frame = Time.frameCount, def = def, aiming = aiming, want = want, start = start, off = off, hold = how };
            if (autoHoldsKept.Count > 400)
            {
                autoHoldsKept.Clear();
            }
        }

        // The way the hand's fist closes from its wrist at rest (along the hand bone), unit.
        private static Vector3 Grip(string side)
        {
            Vector3 along;
            return skin.GripOf(side, out along) ? along.normalized : Vector3.down;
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
            public Vector3[] pts;  // its corners (the model's own, not its box's): the chest clearance (AutoHolds.PlaceByRule)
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
            // the model's own axes in the art's square (PartFrame.Frame, model_parts.model_frame)
            double[,] Td = new double[P.Length, 3];
            for (int i = 0; i < P.Length; i++)
            {
                Td[i, 0] = P[i].x;
                Td[i, 1] = P[i].y;
                Td[i, 2] = P[i].z;
            }
            double[][] frame = PartFrame.Frame(Td, faces);
            List<Part> parts = new List<Part>();
            foreach (List<int> g in groups.Values)
            {
                Part part = PartOf(P, g, frame);
                if (part != null)
                {
                    parts.Add(part);
                }
            }
            return parts;
        }

        private static Part PartOf(Vector3[] P, List<int> g, double[][] frame)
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
            // its box square to the model's own axes (PartFrame), which puts back a face IsoRim left off
            List<double[]> cornersD = new List<double[]>();
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    Vector3 q = P[f * 3 + c];
                    cornersD.Add(new double[] { q.x, q.y, q.z });
                }
            }
            foreach (double[] q in PartFrame.Box(cornersD, frame))
            {
                add(new Vector3((float)q[0], (float)q[1], (float)q[2]), (float)q[3]);
            }
            List<Vector3> corners = new List<Vector3>();
            foreach (int f in g)
            {
                for (int c = 0; c < 3; c++)
                {
                    corners.Add(P[f * 3 + c]);
                }
            }
            Part part = new Part { n = ns.ToArray(), d = ds.ToArray(), lo = lo, hi = hi, pts = corners.ToArray() };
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
                // not convex: its outline across the art, times its depth (PartFrame.Outline)
                List<double[]> outline = PartFrame.Outline(cornersD, frame);
                part.n = new Vector3[outline.Count];
                part.d = new float[outline.Count];
                for (int i = 0; i < outline.Count; i++)
                {
                    part.n[i] = new Vector3((float)outline[i][0], (float)outline[i][1], (float)outline[i][2]);
                    part.d[i] = (float)outline[i][3];
                }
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
