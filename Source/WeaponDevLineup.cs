using System.Collections.Generic;
using System.Linq;
using LudeonTK;
using RimWorld;
using UnityEngine;
using Verse;
using Verse.AI;

namespace M3AT
{
    // A dev tool for judging the weapon type sizes (the mod options' Weapon sizes): M3AT > Weapon size lineup spawns a row
    // of drafted pawns for each weapon type, in the options' order from the camera back, each holding a different
    // weapon of that type, picked across the loaded ones from the smallest sprite to the largest, so a size can be set
    // that suits the whole type. They face east, so the weapons are seen side on. Under Combat Extended the guns are
    // loaded and carry spare ammo (ArmForLineup), so they can be set fighting. "Weapon size lineup: remove" takes them
    // away. The options' sizes take effect at once, so the window can be opened over them and the sliders moved.
    public static partial class WalkFigures
    {
        private const int LineupPerType = 5;
        private const int LineupApart = 3;   // cells between the pawns of a row (a rifle side on is about a cell long)
        private const int LineupRows = 4;   // cells between the rows (room to see each over the one in front)
        private static readonly List<Pawn> weaponLineup = new List<Pawn>();

        [DebugAction("M3AT", "Weapon size lineup", allowedGameStates = AllowedGameStates.PlayingOnMap)]
        private static void WeaponLineup()
        {
            WeaponLineupAt(Find.CurrentMap, Find.CameraDriver.MapPosition);
        }

        // The lineup with its first row's middle at origin, the rows going north (away from the camera). Also the
        // autotest's weaponlineup. Returns the pawns spawned.
        internal static List<Pawn> WeaponLineupAt(Map map, IntVec3 origin)
        {
            ClearWeaponLineup();
            Ready();   // the types (TypeOf) as drawn need the figure loaded: before, another mod's launcher can come out a rifle
            // Any weapon in the Weapons category (not beer or a log, which can be swung), not a mech's (destroyOnDrop), and not
            // a unique or persona copy of another (the same sprite again).
            List<ThingDef> weapons = DefDatabase<ThingDef>.AllDefs.Where(d => d.IsWeapon && d.equipmentType == EquipmentType.Primary
                && !d.destroyOnDrop && d.graphicData != null && !d.IsApparel && d.IsWithinCategory(ThingCategoryDefOf.Weapons)
                && (d.comps == null || !d.comps.Any(c => c.compClass != null && (c.compClass.Name.Contains("Unique") || c.compClass.Name.Contains("Bladelink"))))).ToList();
            List<string> rows = new List<string>();
            int row = 0;
            foreach (KeyValuePair<string, float> type in TypeDefaults())
            {
                List<ThingDef> ofType = weapons.Where(d => TypeOf(d) == type.Key)
                    .OrderBy(d => Mathf.Max(d.graphicData.drawSize.x, d.graphicData.drawSize.y)).ThenBy(d => d.defName).ToList();
                if (ofType.Count == 0)
                {
                    continue;
                }
                // Spread evenly from the smallest sprite to the largest.
                List<ThingDef> picked = new List<ThingDef>();
                int count = Mathf.Min(LineupPerType, ofType.Count);
                for (int i = 0; i < count; i++)
                {
                    ThingDef def = ofType[count == 1 ? 0 : Mathf.RoundToInt(i * (ofType.Count - 1) / (float)(count - 1))];
                    if (!picked.Contains(def))
                    {
                        picked.Add(def);
                    }
                }
                for (int i = 0; i < picked.Count; i++)
                {
                    IntVec3 want = origin + new IntVec3(LineupApart * (2 * i - LineupPerType + 1) / 2, 0, LineupRows * row);
                    IntVec3 cell = CellFinder.StandableCellNear(want, map, 2f);
                    if (!cell.IsValid)
                    {
                        continue;
                    }
                    Pawn pawn;
                    try
                    {
                        pawn = PawnGenerator.GeneratePawn(new PawnGenerationRequest(PawnKindDefOf.Colonist, Faction.OfPlayer,
                            forceGenerateNewPawn: true, mustBeCapableOfViolence: true, fixedBiologicalAge: 25f, fixedChronologicalAge: 25f,
                            fixedGender: i % 2 == 0 ? Gender.Female : Gender.Male));
                    }
                    catch (System.Exception e)
                    {
                        Log.Warning(Tag + "the weapon lineup couldn't make a pawn: " + e.Message);
                        continue;
                    }
                    pawn.equipment.DestroyAllEquipment();
                    pawn.inventory.DestroyAll();
                    GenSpawn.Spawn(pawn, cell, map, Rot4.East);
                    ThingWithComps weapon = (ThingWithComps)ThingMaker.MakeThing(picked[i], GenStuff.DefaultStuffFor(picked[i]));
                    pawn.equipment.AddEquipment(weapon);
                    ArmForLineup(pawn, weapon);
                    pawn.drafter.Drafted = true;
                    pawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(JobDefOf.Wait_Combat, 120000));
                    pawn.Rotation = Rot4.East;
                    weaponLineup.Add(pawn);
                }
                rows.Add(type.Key + " (" + TypeSize(type.Key).ToStringPercent() + "): " + string.Join(", ", picked.Select(d => d.defName)));
                row++;
            }
            Log.Message(Tag + "weapon size lineup, front to back:\n" + string.Join("\n", rows));
            Messages.Message("M3AT: " + weaponLineup.Count + " drafted pawns in " + row + " rows by the camera, one a weapon type"
                + " (handguns in front), smallest sprite to largest; each row is in the log.", MessageTypeDefOf.NeutralEvent, false);
            return weaponLineup;
        }

        private const int LineupMagazines = 5;   // spare magazines' worth of Combat Extended ammo each gun's pawn carries
        private const int LineupSpareThrown = 4;   // more of a thrown weapon in the inventory
        private const int LineupLoose = 30;   // rounds for a gun with no magazine (a bow's arrows)

        // So the lineup can be set fighting (to see the aim, shots, reloads and throws at each size): under Combat Extended
        // each gun with an ammo set (CompAmmoUser, by reflection, as CE is not required) is loaded with a full magazine of
        // its selected ammo and its pawn given LineupMagazines more; a thrown weapon gets LineupSpareThrown more. Without
        // CE's ammo system (or a gun without ammo) nothing is needed.
        private static void ArmForLineup(Pawn pawn, ThingWithComps weapon)
        {
            if (Thrown(weapon.def))
            {
                GiveLineup(pawn, weapon.def, weapon.Stuff, LineupSpareThrown);
                return;
            }
            ThingComp ammo = weapon.AllComps.FirstOrDefault(c => c.GetType().Name == "CompAmmoUser" || (c.GetType().BaseType != null && c.GetType().BaseType.Name == "CompAmmoUser"));
            if (ammo == null)
            {
                return;
            }
            try
            {
                System.Type t = ammo.GetType();
                if (!(bool)HarmonyLib.AccessTools.Property(t, "UseAmmo").GetValue(ammo))
                {
                    return;
                }
                ThingDef round = HarmonyLib.AccessTools.Property(t, "SelectedAmmo").GetValue(ammo) as ThingDef
                    ?? HarmonyLib.AccessTools.Property(t, "CurrentAmmo").GetValue(ammo) as ThingDef;
                HarmonyLib.AccessTools.Method(t, "ResetAmmoCount").Invoke(ammo, new object[] { round });
                if (round == null)
                {
                    return;
                }
                int mag = (int)HarmonyLib.AccessTools.Property(t, "MagSize").GetValue(ammo);
                GiveLineup(pawn, round, null, mag > 0 ? mag * LineupMagazines : LineupLoose);
            }
            catch (System.Exception e)
            {
                Log.Warning(Tag + "the weapon lineup couldn't load " + weapon.def.defName + " with Combat Extended ammo: " + e.Message);
            }
        }

        // count of a thing into the pawn's inventory, in stacks as big as the def lets them be (vanilla grenades don't stack).
        private static void GiveLineup(Pawn pawn, ThingDef def, ThingDef stuff, int count)
        {
            while (count > 0)
            {
                Thing stack = ThingMaker.MakeThing(def, stuff);
                stack.stackCount = Mathf.Min(count, Mathf.Max(1, def.stackLimit));
                count -= stack.stackCount;
                pawn.inventory.innerContainer.TryAdd(stack);
            }
        }

        internal static string TypeOfForTest(ThingDef def)
        {
            return TypeOf(def);
        }

        [DebugAction("M3AT", "Weapon size lineup: remove", allowedGameStates = AllowedGameStates.PlayingOnMap)]
        internal static void ClearWeaponLineup()
        {
            // Only pawns still on a map of this game: the list outlives a new or loaded game, whose old pawns were never
            // destroyed, and destroying one on its gone map threw (Combat Extended's inventory patch), stopping the action.
            foreach (Pawn pawn in weaponLineup)
            {
                if (pawn != null && !pawn.Destroyed && pawn.Spawned && Find.Maps.Contains(pawn.Map))
                {
                    pawn.Destroy();
                }
            }
            weaponLineup.Clear();
        }
    }
}
