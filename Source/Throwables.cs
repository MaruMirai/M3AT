using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using IsoRim;
using RimWorld;
using Verse;

namespace M3AT
{
    // Which weapons are thrown, and which of those are grenades, plus the IsoRim model rule that gives another mod's
    // grenade IsoRim's own grenade model. A class of its own, not WalkFigures: the rule is asked while IsoRim builds its
    // model table at startup, before WalkFigures' static constructor may run (as RestoredModels).
    public static class Throwables
    {
        private const string Tag = "[M3AT] ";
        private const string FragModel = "R3D_Weapon_GrenadeFrag", MolotovModel = "R3D_Weapon_GrenadeMolotov";

        private static readonly List<string> given = new List<string>();

        // A weapon that is itself thrown: the vanilla verb's throw log (as IsoRim marks one), or Combat
        // Extended's grenades and pila, whose verbs CE replaces with its own and marks by tag instead. CE's disposable
        // launchers (its M72 LAW, other mods' AT4s) share the grenades' verb, Verb_ShootCEOneUse, and in the game that verb
        // carries the throw log too, so a CE verb's log is not gone by: only its tags or the game's Grenades category,
        // which CE's grenades are in and its launchers aren't (they were thrown like grenades, the rocket flicked from the hand).
        public static bool Thrown(ThingDef weapon)
        {
            if (weapon == null)
            {
                return false;
            }
            bool ceVerb = false;
            for (int i = 0; weapon.IsWeapon && weapon.Verbs != null && i < weapon.Verbs.Count; i++)
            {
                VerbProperties verb = weapon.Verbs[i];
                if (verb.verbClass != null && verb.verbClass.Namespace == "CombatExtended")
                {
                    ceVerb = true;
                    continue;
                }
                RulePackDef log = verb.rangedFireRulepack;
                if (log != null && log.defName == "Combat_RangedFire_Thrown")
                {
                    return true;   // the vanilla verb's throw log, as IsoRim tells a thrown weapon
                }
            }
            for (int i = 0; weapon.weaponTags != null && i < weapon.weaponTags.Count; i++)
            {
                string tag = weapon.weaponTags[i];
                if (tag == "CE_AI_Grenade" || tag == "CE_Pila")
                {
                    return true;
                }
            }
            if (ceVerb)
            {
                ThingCategoryDef grenades = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("Grenades");
                return grenades != null && weapon.IsWithinCategory(grenades);
            }
            return false;
        }

        // A thrown weapon that is a grenade, not a pilum or javelin: in the game's Grenades category (vanilla's and Combat
        // Extended's), tagged as one by CE, or one whose throw explodes (its projectile blasts an area, or it is explosive
        // itself). The last is for mods that put their grenades in a category of their own (Wolfein's, in
        // Wolfein_WeaponsRanged), which were held and drawn as their sprite, not as a grenade.
        public static bool Grenade(ThingDef weapon)
        {
            if (!Thrown(weapon))
            {
                return false;
            }
            ThingCategoryDef grenades = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("Grenades");
            if (grenades != null && weapon.IsWithinCategory(grenades))
            {
                return true;
            }
            if (weapon.weaponTags != null && weapon.weaponTags.Contains("CE_Pila"))
            {
                return false;
            }
            if (weapon.weaponTags != null && weapon.weaponTags.Contains("CE_AI_Grenade"))
            {
                return true;
            }
            return Explodes(weapon);
        }

        private static bool Explodes(ThingDef weapon)
        {
            if (weapon.GetCompProperties<CompProperties_Explosive>() != null)
            {
                return true;
            }
            for (int i = 0; weapon.Verbs != null && i < weapon.Verbs.Count; i++)
            {
                ThingDef shot = weapon.Verbs[i].defaultProjectile;
                if (shot != null && shot.projectile != null && shot.projectile.explosionRadius > 0f)
                {
                    return true;
                }
            }
            return false;
        }

        // From SettingsMod's constructor, beside RestoredModels.Register.
        internal static void Register()
        {
            try
            {
                if (Api.Version >= 42)
                {
                    AddRule();
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "other mods' grenades keep their sprites: " + e.Message);
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static void AddRule()
        {
            Api.AddModelRule(new Func<ThingDef, string>(Rule));
        }

        // Asked by IsoRim for every thing no ModelDef names by its thingDef, once, while it builds its model table. Another
        // mod's grenade that IsoRim doesn't bind already (BoundOtherwise; a pack made for it wins) gets IsoRim's frag
        // grenade, or its molotov for one that burns, so it is drawn as a grenade in the hand, thrown and on the ground.
        // The game's own grenades have their own entries (or RestoredModels' copies).
        private static string Rule(ThingDef thing)
        {
            if (thing == null || !thing.IsWeapon || (thing.modContentPack != null && thing.modContentPack.IsOfficialMod)
                || !Grenade(thing) || BoundOtherwise(thing))
            {
                return null;
            }
            string name = Burns(thing) ? MolotovModel : FragModel;
            if (DefDatabase<ModelDef>.GetNamedSilentFail(name) == null)
            {
                name = FragModel;
                if (DefDatabase<ModelDef>.GetNamedSilentFail(name) == null)
                {
                    return null;
                }
            }
            given.Add(thing.defName);
            if (given.Count == 1)
            {
                LongEventHandler.ExecuteWhenFinished(Report);
            }
            return name;
        }

        private static void Report()
        {
            Log.Message(Tag + "other mods' grenades drawn with IsoRim's grenade model: " + string.Join(", ", given) + ".");
        }

        // A grenade IsoRim binds already: by a ModelDef for its art path (a pack made for it), or by the game's Grenades
        // category, which WeaponRule shows. Other categories don't count: IsoRim shows a weapon's model bound by a
        // category (WeaponsRanged has one) only for that very weapon, so a rule here takes their place.
        private static bool BoundOtherwise(ThingDef thing)
        {
            ThingCategoryDef grenades = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("Grenades");
            if (grenades != null && thing.IsWithinCategory(grenades))
            {
                return true;
            }
            string path = thing.graphicData != null ? Norm(thing.graphicData.texPath) : null;
            foreach (ModelDef md in DefDatabase<ModelDef>.AllDefsListForReading)
            {
                if (md.style.NullOrEmpty() && path != null && md.graphicPath != null && Norm(md.graphicPath) == path)
                {
                    return true;
                }
            }
            return false;
        }

        private static string Norm(string path)
        {
            return path.Replace('\\', '/').TrimEnd('/').ToLowerInvariant();
        }

        // A fire grenade: named a molotov or incendiary, or its throw does fire damage.
        private static bool Burns(ThingDef weapon)
        {
            string name = (weapon.defName + " " + weapon.label).ToLowerInvariant();
            if (name.Contains("molotov") || name.Contains("incendiar"))
            {
                return true;
            }
            for (int i = 0; weapon.Verbs != null && i < weapon.Verbs.Count; i++)
            {
                ThingDef shot = weapon.Verbs[i].defaultProjectile;
                if (shot != null && shot.projectile != null && shot.projectile.damageDef == DamageDefOf.Flame)
                {
                    return true;
                }
            }
            return false;
        }
    }
}
