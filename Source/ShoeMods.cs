using System.Collections.Generic;
using System.Linq;
using RimWorld;
using Verse;

namespace M3AT
{
    // Boots and Stuff (Techmago.BootsnStuff): with it in the game, M3AT's fake shoes (Settings.shoes, drawn on a pawn
    // dressed in body and legs) are off by default, as its real footwear is worn and drawn instead. Only that mod, named
    // here: a search of every mod's defs for footwear (the first version) risked false hits, and it is the one that matters
    // (Maru 2026-12-07). M3AT Apparel's footwear has its own switch (ClothingPackChoices.Set). Until the player sets the
    // option themselves (Settings.shoesChosen), it follows the default, worked out at each start.
    [StaticConstructorOnStartup]
    internal static class ShoeMods
    {
        private static readonly string[][] Known = { new[] { "Techmago.BootsnStuff", "Boots and Stuff" } };

        // The names of the known footwear mods that are active.
        internal static readonly List<string> OtherMods = new List<string>();

        static ShoeMods()
        {
            foreach (string[] mod in Known)
            {
                if (ModsConfig.IsActive(mod[0]))
                {
                    OtherMods.Add(mod[1]);
                }
            }
            Settings settings = SettingsMod.Settings;
            if (settings != null && !settings.shoesChosen)
            {
                settings.shoes = FakeShoesDefault;
            }
        }

        // On unless Boots and Stuff is in the game or M3AT Apparel's shoes, boots or sandals are on.
        internal static bool FakeShoesDefault => OtherMods.Count == 0 && !ClothingPackChoices.AnyFakeShoesOn();

        // The note under the option when its default is off, saying why; else null.
        internal static string OffReason()
        {
            if (OtherMods.Count > 0)
            {
                string names = OtherMods.Count <= 3 ? string.Join(", ", OtherMods) : string.Join(", ", OtherMods.Take(3)) + "...";
                return "M3AT_ShoesOffForMods".Translate(names);
            }
            if (ClothingPackChoices.AnyFakeShoesOn())
            {
                return "M3AT_ShoesOffForPack".Translate();
            }
            return null;
        }
    }
}
