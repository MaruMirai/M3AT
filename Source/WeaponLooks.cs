using System;
using System.Collections.Generic;
using RimWorld;
using Verse;

namespace M3AT
{
    // Borrowed animations: the player picks, in the grip tool, whose animations a weapon plays (a modded heavy gun not
    // told apart from a rifle, held like the minigun). Kept per weapon defName (Settings.weaponLooks) beside its grip, so
    // the grip set on this weapon stays this weapon's: the one it borrows from keeps its own animations and grip.
    //
    // A choice is "kind:<kind>" (a generic drafted kind: drafted_pistol, drafted_rifle, drafted_launcher, drafted_heavy,
    // drafted_bow, drafted_melee, with their holds) or another weapon's name in the export (its drafted_, aim_, fire_, melee_ clips, hold, type and holster
    // size). WeaponName answers it and KindOf answers its kind, so every lookup by name or by kind follows it, as the
    // built-in stand-ins (StandInTube, StandInGrenade) already do. A weapon with no grip of its own then has the grip
    // found in its art put where the borrowed weapon's art has it under that hold (GripSlide).
    public static partial class WalkFigures
    {
        internal const string LookKindPrefix = "kind:";

        // The one-handed pistol (walk.ONE_HAND): not a weapon of the game's but a name in the export with clips of its own
        // (drafted_, aim_, fire_: the low ready by the right hip, the arm straight out at the target), of the pistol kind,
        // so everything else (holster, blows, reload, shield stance) is the pistol's. Offered for handguns only.
        internal const string OneHandPistol = "OneHandedPistol";

        // Whether this weapon plays the one-handed pistol: its other hand is kept off it (ContactGrip, GripOffHand), as
        // its clips leave that arm free.
        internal static bool OneHanded(ThingDef def)
        {
            return def != null && WeaponName(def) == OneHandPistol;
        }

        // The generic choices the grip tool offers first, each a drafted kind or the game's weapon whose animations stand
        // for that sort of weapon, with its label key. Ranged and melee apart: a weapon is offered only its own sort's.
        internal struct LookPreset
        {
            public string look;    // as kept in Settings.weaponLooks
            public string label;   // translation key
            public bool melee;
        }

        internal static readonly LookPreset[] LookPresets =
        {
            new LookPreset { look = LookKindPrefix + "pistol", label = "M3AT_LookPistol" },
            new LookPreset { look = OneHandPistol, label = "M3AT_LookPistol1h" },
            new LookPreset { look = LookKindPrefix + "rifle", label = "M3AT_LookRifle" },
            new LookPreset { look = LookKindPrefix + "heavy", label = "M3AT_LookMinigun" },
            new LookPreset { look = LookKindPrefix + "launcher", label = "M3AT_LookRocketLauncher" },
            new LookPreset { look = StandInTube, label = "M3AT_LookTubeLauncher" },
            new LookPreset { look = LookKindPrefix + "bow", label = "M3AT_LookBow" },
            new LookPreset { look = LookKindPrefix + "melee", label = "M3AT_LookMelee1h", melee = true },
            new LookPreset { look = "MeleeWeapon_LongSword", label = "M3AT_LookMelee2h", melee = true },
            new LookPreset { look = "MeleeWeapon_Spear", label = "M3AT_LookSpear", melee = true },
            new LookPreset { look = "MeleeWeapon_Warhammer", label = "M3AT_LookHammer", melee = true },
        };

        // The player's choice for this weapon; false for none (its own animations). Never for a thrown weapon, which is
        // thrown, not held.
        internal static bool LookOf(ThingDef def, out string look)
        {
            look = null;
#if AUTOTEST
            if (def != null && LookTest.TryGetValue(def.defName, out look))
            {
                return true;   // M3AT_LOOK_TEST=<defName>=<look>;...: so for the run, nothing saved
            }
#endif
            Settings s = SettingsMod.Settings;
            return def != null && s != null && s.weaponLooks != null && s.weaponLooks.Count > 0
                && s.weaponLooks.TryGetValue(def.defName, out look) && !string.IsNullOrEmpty(look) && !Thrown(def);
        }

#if AUTOTEST
        private static readonly Dictionary<string, string> LookTest = ReadLookTest();

        private static Dictionary<string, string> ReadLookTest()
        {
            Dictionary<string, string> looks = new Dictionary<string, string>();
            foreach (string pair in (LaunchEnv.Get("M3AT_LOOK_TEST") ?? "").Split(';'))
            {
                int at = pair.IndexOf('=');
                if (at > 0)
                {
                    looks[pair.Substring(0, at).Trim()] = pair.Substring(at + 1).Trim();
                }
            }
            return looks;
        }
#endif

        // The drafted kind a choice names ("kind:rifle": rifle); null for a weapon's name.
        internal static string LookKind(string look)
        {
            return look != null && look.StartsWith(LookKindPrefix) ? look.Substring(LookKindPrefix.Length) : null;
        }

        // The weapon a choice borrows from, if the game has it loaded (CE's tube launcher only with CE); null for a kind.
        private static ThingDef LookDef(string look)
        {
            return look == null || LookKind(look) != null ? null : DefDatabase<ThingDef>.GetNamedSilentFail(look);
        }

        // Whether a choice has anything to play in the export: the kind's drafted stance, or the weapon's own stance or hold.
        internal static bool LookUsable(string look)
        {
            if (skin == null || look == null)
            {
                return false;
            }
            string kind = LookKind(look);
            return kind != null ? skin.Has("drafted_" + kind) : skin.Has("drafted_" + look) || skin.HoldOf(look) != null;
        }

        // Whether a choice suits this weapon: melee for melee, ranged for ranged; not itself.
        internal static bool LookSuits(ThingDef def, string look)
        {
            if (def == null || look == null || look == OwnName(def))
            {
                return false;
            }
            if (look == OneHandPistol)
            {
                // a handgun: of the pistol kind by the export (the game's own) or by its own signs, and not thrown (a grenade)
                string own = skin != null ? skin.WeaponKindOf(OwnName(def)) : null;
                return (own ?? OwnKindOf(def)) == "pistol" && !Thrown(def);
            }
            return LookMelee(look) == def.IsMeleeWeapon;
        }

        // Whether a choice is a melee one: the melee kind, a melee weapon, or (its def not loaded) a melee type in the export.
        private static bool LookMelee(string look)
        {
            string kind = LookKind(look);
            if (kind != null)
            {
                return kind == "melee";
            }
            ThingDef def = LookDef(look);
            if (def != null)
            {
                return def.IsMeleeWeapon;
            }
            string type = skin != null ? skin.WeaponTypeOf(look) : null;
            return type != null && type.StartsWith("melee");
        }

        // A drafted kind's own name, not a weapon's (drafted_rifle ...): those are the generic choices.
        private static bool KindName(string name)
        {
            return name == "pistol" || name == "rifle" || name == "launcher" || name == "heavy" || name == "bow" || name == "melee" || name == "unarmed";
        }

        // A choice as the player reads it: a generic one's label, else (a choice kept from before the list was cut down) the
        // weapon's own.
        internal static string LookLabel(string look)
        {
            for (int i = 0; i < LookPresets.Length; i++)
            {
                if (LookPresets[i].look == look)
                {
                    return LookPresets[i].label.Translate();
                }
            }
            ThingDef def = LookDef(look);
            return def != null ? def.LabelCap.ToString() : look;
        }

        // What a weapon plays now, for the grip tool, as the player reads it: the choice made, else its own animations,
        // a stand-in's (a plain tube launcher), or its kind's.
        internal static string LookNow(ThingDef def)
        {
            string look;
            if (LookOf(def, out look))
            {
                return LookLabel(look);
            }
            string name = WeaponName(def);
            if (name != OwnName(def))
            {
                return LookLabel(name);
            }
            if (skin != null && (skin.Has("drafted_" + name) || skin.HoldOf(name) != null))
            {
                return "M3AT_LookOwn".Translate();
            }
            return LookLabel(LookKindPrefix + KindOf(def));
        }

        // Whether a weapon is thrown (the grip tool offers no animations to borrow for it).
        internal static bool ThrownWeapon(ThingDef def)
        {
            return Thrown(def);
        }

        // Sets (or with null, drops) a weapon's choice, and forgets what was worked out from the old one.
        internal static void SetLook(ThingDef def, string look)
        {
            Settings s = SettingsMod.Settings;
            if (def == null || s == null)
            {
                return;
            }
            if (look == null)
            {
                s.weaponLooks.Remove(def.defName);
            }
            else
            {
                s.weaponLooks[def.defName] = look;
            }
            ForgetWeaponLooks();
        }

        // Everything cached per weapon by its name or kind, worked out again on the next draw (a choice made or cleared).
        internal static void ForgetWeaponLooks()
        {
            borrowed.Clear();
            typeOf.Clear();
            stanceOf.Clear();
            aimOf.Clear();
            slabStanceOf.Clear();
            slabAimOf.Clear();
            shieldStanceOf.Clear();
            shieldUnarmedKnown = false;
        }
    }
}
