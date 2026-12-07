# Writes the M3AT Apparel mod (the folder "M3AT Apparel/" at the repository's root): M3AT's garments made for apparel
# the base game and its expansions don't have (the skirt and dress lengths, footwear, hosiery, glasses, hair ribbons...) as real apparel a pawn can wear, each under the defName its garment's `defs` line already names, so M3AT
# draws it as that garment and the mod needs no code. Left out: gameplay gear (Combat Extended's packs, shields, vests
# and night vision, the shoulder bag), UnderWhere's underwear (that mod has the items), the baby romper (only drawn),
# fur and the skeleton (not apparel).
#
# Each item is in a group (GROUPS), and the player turns items and groups on and off in M3AT's options (the M3AT Apparel
# tab), read as the game starts by the patch Patches/M3ATCP_Choices.xml (M3AT's ClothingPackChoices, Source/ClothingPackChoices.cs).
# The footwear is off by default (Maru 2026-12-07: Boots and Stuff, Techmago.BootsnStuff, has its own, which M3AT draws as
# these garments already; OFF).
#
#   python3 anim_scripts/clothing_pack.py            # defs, About and the item pictures (renders them with Blender)
#   python3 anim_scripts/clothing_pack.py --no-icons # defs and About only
#   python3 anim_scripts/clothing_pack.py --shot <clothingpreview picture> <out.png> [left,top,right] [--no-title]
#                                                    # the in-game alternative preview, cropped from that box (shares)
#   python3 anim_scripts/clothing_pack.py --cutout <with picture> <without picture> <out.png>
#                                                    # a pawn cut out of a clothingcutout autotest pair
#   python3 anim_scripts/clothing_pack.py --combo together|sides <cutout> <cutout> <out.png>
#                                                    # two cut-out pawns with every item
#
# The item pictures are rendered from the shipped garment files by clothing_pack_icons.py. Socks go in a folder of their own,
# loaded only without Boots and Stuff, which has its own Apparel_Socks (which M3AT already draws as the socks garment).
import os
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHIBI = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", "Models", "chibi")
MOD = os.path.join(ROOT, "M3AT Apparel")
BLENDER = "/home/t/Programs/blender-5.2.3-linux-x64/blender"
TEX = "Things/M3ATApparel/"
VERSION = "0.1.0"

# The underlayer: worn under the skin layer (tights and stockings under skirts and trousers, a leotard under a shirt).
# M3AT reads a layer with "under" in its name as underwear, as the garments' own `Underwear` layer lines have it.
UNDER = "M3ATCP_Underlayer"

FABRIC = ["Fabric", "Leathery"]
LEATHER = ["Leathery", "Fabric"]

# Kinds of item: the def they take after, research, work, stats and where they sort.
KINDS = {
    "cloth": dict(parent="ApparelMakeableBase", research="ComplexClothing", stuff=FABRIC, category="ApparelMisc",
                  trade="BasicClothing", armor=0.2, hp=100),
    "tribal": dict(parent="ApparelMakeableBase", research=None, stuff=LEATHER, category="ApparelMisc",
                   trade="BasicClothing", armor=0.2, hp=100),
    "foot": dict(parent="ApparelMakeableBase", research="ComplexClothing", stuff=LEATHER, category="ApparelMisc",
                 trade="BasicClothing", armor=0.25, hp=100),
    "lens": dict(parent="ArmorSmithableBase", research="Smithing", stuff=None, category="ApparelMisc",
                 trade="Clothing", armor=0, hp=60),
    "armour": dict(parent="ArmorSmithableBase", research="Smithing", stuff=["Metallic"], category="ApparelArmor",
                   trade="Armor", armor=0.6, hp=150),
}

# Every item's commonality below is multiplied by this, so the pack's clothes stay an occasional sight on the people
# the game makes: at 1 its weights add up to more than all the vanilla clothes a woman can be given (7.05 to 6.5), so
# about half of what women wore came from the pack. At 0.2 it is about a sixth for women and a fifteenth for men.
RARITY = 0.2

# Commonality only weighs an item against the others still free to go on, and the game keeps adding clothes until a
# 10% stop chance or the money runs out. An item that nothing vanilla competes with (hands, neck, eyes, legs under the
# skin layer) stays free to the end, so it went on about two pawns in three whatever its commonality. These give the
# share of pawns allowed it at all (generateAllowChance): about 8% get gloves or a scarf, 11% glasses, 13% legwear.
# The game's flat 2D drawing (portraits, the colonist bar, the view without IsoRim's 3D) needs a worn sprite, or the item
# isn't drawn there. Our items have none of their own, so the torso ones borrow the game's basic shirt (tinted to the
# item's colour, as the shirt is): without it a pawn in only a dress or crop top showed a bare body in portraits. The
# rest go without, as the game's trousers do (the 2D body shows them little). M3AT's 3D figures draw the garment itself.
WORN_SHIRT = "Things/Pawn/Humanlike/Apparel/ShirtBasic/ShirtBasic"
WORN = {name: WORN_SHIRT for name in ["CropTop", "Tanktop", "Leotard", "DressMini", "DressShort", "Dress", "DressMidi", "DressLong",
                                      "SleevelessDressMini", "SleevelessDressShort", "SleevelessDress",
                                      "SleevelessDressMidi", "SleevelessDressLong"]}

# Gloves and scarf at 0.07 for about 3% wearing them (Maru 2026-12-07; measured in the game by the packwear autotest:
# 0.045 gave 1.5-2.3%, as only some of those allowed an item are given it before the picking stops).
ALLOW_CHANCE = {"Gloves": 0.07, "Scarf": 0.07, "Glasses": 0.08, "Sunglasses": 0.08, "Tights": 0.1, "Stockings": 0.1}

# Footwear goes on by a straight chance after the game has dressed a pawn (M3AT's PackWear, Source/ClothingPackChoices.cs)
# rather than by the game's picking, which can't reach "most of the time" (each pick may stop first) without crowding out the
# rest. Items sharing a place (shoes, boots and sandals: Middle, Feet) share one roll, so a pawn able to wear shoes and boots
# gets shoes 70% and boots 20%, footwear 90% in all; tribals, who can only wear sandals, 90%; socks 90%. Only for a pawn whose
# kind wears the item's tags and with nothing on that place already. Maru 2026-12-07: with the pack's footwear on, it stands
# in for M3AT's fake shoes, so it should be there most of the time. The game's own picking is kept off them
# (generateAllowChance 0); their commonality stays for loot.
WEAR_CHANCE = {"Shoes": 0.7, "Boots": 0.2, "Sandals": 0.9, "Socks": 0.9}
# Items that take the fake shoes' place: turning the first on turns M3AT's fake shoes off, the last off turns them back on.
FAKE_SHOES = {"Shoes", "Boots", "Sandals"}

# name (garment and texture), defName, label, description, kind, layers, body part groups, stuff count (or a cost list
# for an item made of no stuff), work, mass, cold and heat insulation multipliers, generation tags, gender, commonality.
ITEMS = [
    # Tops
    ("CropTop", "Apparel_CropTop", "crop top", "A short, fitted top that stops above the waist.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders"], 30, 1200, 0.15, 0.12, 0.10, ["IndustrialBasic"], None, 0.5),
    ("Tanktop", "Apparel_Tanktop", "tank top", "A plain sleeveless top with wide shoulder straps.", "cloth",
     ["OnSkin"], ["Torso"], 25, 1000, 0.12, 0.10, 0.08, ["IndustrialBasic"], None, 0.5),
    ("Leotard", "Apparel_Leotard", "leotard", "A close-fitting one-piece garment of stretch fabric, worn under other clothes or on its own.",
     "cloth", [UNDER], ["Torso"], 30, 1400, 0.15, 0.10, 0.05, None, None, 1),
    # Bottoms
    ("ShortShorts", "Apparel_ShortShorts", "short shorts", "A very short pair of shorts.", "cloth",
     ["OnSkin"], ["Legs"], 20, 1000, 0.15, 0.06, 0.04, ["IndustrialBasic"], None, 0.5),
    ("SkirtMini", "Apparel_SkirtMini", "micro skirt", "A skirt barely long enough to deserve the name.", "cloth",
     ["OnSkin"], ["Legs"], 15, 900, 0.1, 0.05, 0.05, ["IndustrialBasic"], "Female", 0.15),
    ("Skirt", "Apparel_Skirt", "miniskirt", "A short skirt ending high on the thigh.", "cloth",
     ["OnSkin"], ["Legs"], 20, 1000, 0.15, 0.07, 0.06, ["IndustrialBasic"], "Female", 0.3),
    ("SkirtMedium", "Apparel_SkirtMedium", "skirt", "A simple skirt ending above the knee.", "cloth",
     ["OnSkin"], ["Legs"], 25, 1200, 0.2, 0.09, 0.07, ["IndustrialBasic"], "Female", 0.3),
    ("SkirtMidi", "Apparel_SkirtMidi", "midi skirt", "A skirt ending below the knee.", "cloth",
     ["OnSkin"], ["Legs"], 30, 1400, 0.25, 0.12, 0.08, ["IndustrialBasic"], "Female", 0.3),
    ("SkirtLong", "Apparel_SkirtLong", "long skirt", "A full skirt reaching down to the ankles.", "cloth",
     ["OnSkin"], ["Legs"], 40, 1700, 0.3, 0.16, 0.10, ["IndustrialBasic"], "Female", 0.3),
    # Dresses
    ("DressMini", "Apparel_DressMini", "micro dress", "A short-sleeved dress with a very short skirt.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders", "Legs"], 40, 2000, 0.3, 0.14, 0.12, ["IndustrialBasic"], "Female", 0.1),
    ("DressShort", "Apparel_DressShort", "short dress", "A short-sleeved dress with a short skirt.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders", "Legs"], 45, 2100, 0.3, 0.16, 0.12, ["IndustrialBasic"], "Female", 0.2),
    ("Dress", "Apparel_Dress", "dress", "A simple short-sleeved dress ending above the knee.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders", "Legs"], 50, 2200, 0.35, 0.18, 0.13, ["IndustrialBasic"], "Female", 0.25),
    ("DressMidi", "Apparel_DressMidi", "midi dress", "A short-sleeved dress ending below the knee.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders", "Legs"], 55, 2400, 0.4, 0.21, 0.14, ["IndustrialBasic"], "Female", 0.25),
    ("DressLong", "Apparel_DressLong", "long dress", "A short-sleeved dress reaching down to the ankles.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders", "Legs"], 65, 2800, 0.45, 0.25, 0.15, ["IndustrialBasic"], "Female", 0.25),
    ("SleevelessDressMini", "Apparel_SleevelessDressMini", "sleeveless micro dress", "A sleeveless dress with a very short skirt.",
     "cloth", ["OnSkin"], ["Torso", "Legs"], 35, 1800, 0.25, 0.12, 0.10, ["IndustrialBasic"], "Female", 0.1),
    ("SleevelessDressShort", "Apparel_SleevelessDressShort", "sleeveless short dress", "A sleeveless dress with a short skirt.",
     "cloth", ["OnSkin"], ["Torso", "Legs"], 40, 1900, 0.25, 0.13, 0.10, ["IndustrialBasic"], "Female", 0.2),
    ("SleevelessDress", "Apparel_SleevelessDress", "sundress", "A light sleeveless dress ending above the knee.",
     "cloth", ["OnSkin"], ["Torso", "Legs"], 45, 2000, 0.3, 0.15, 0.11, ["IndustrialBasic"], "Female", 0.25),
    ("SleevelessDressMidi", "Apparel_SleevelessDressMidi", "sleeveless midi dress", "A sleeveless dress ending below the knee.",
     "cloth", ["OnSkin"], ["Torso", "Legs"], 50, 2200, 0.35, 0.18, 0.12, ["IndustrialBasic"], "Female", 0.25),
    ("SleevelessDressLong", "Apparel_SleevelessDressLong", "sleeveless long dress", "A sleeveless gown reaching down to the ankles.",
     "cloth", ["OnSkin"], ["Torso", "Legs"], 60, 2600, 0.4, 0.22, 0.13, ["IndustrialBasic"], "Female", 0.25),
    # Hosiery
    ("Tights", "Apparel_Tights", "tights", "Thin, close-fitting legwear worn under skirts, dresses or trousers.", "cloth",
     [UNDER], ["Legs"], 15, 900, 0.1, 0.08, 0.0, ["IndustrialBasic"], "Female", 0.3),
    ("Stockings", "Apparel_Stockings", "stockings", "A pair of thigh-high stockings, worn under skirts and dresses.", "cloth",
     [UNDER], ["Legs"], 15, 900, 0.1, 0.06, 0.0, ["IndustrialBasic"], "Female", 0.3),
    ("Socks", "Apparel_Socks", "socks", "A pair of plain socks.", "cloth",
     ["OnSkin"], ["Feet"], 10, 600, 0.05, 0.05, 0.0, ["IndustrialBasic"], None, 1),
    # Footwear and gloves
    ("Shoes", "Apparel_Shoes", "shoes", "A pair of sturdy everyday shoes.", "foot",
     ["Middle"], ["Feet"], 25, 1500, 0.4, 0.08, 0.03, ["IndustrialBasic"], None, 1),
    ("Boots", "Apparel_Boots", "boots", "A pair of tall boots, laced up over the ankle.", "foot",
     ["Middle"], ["Feet"], 35, 2000, 0.6, 0.12, 0.03, ["IndustrialBasic", "IndustrialMilitaryBasic"], None, 1),
    ("Sandals", "Apparel_Sandals", "sandals", "Simple open sandals with a hide sole.", "tribal",
     ["Middle"], ["Feet"], 15, 800, 0.2, 0.02, 0.04, ["Neolithic"], None, 1),
    ("Gloves", "Apparel_Gloves", "gloves", "A pair of plain gloves.", "foot",
     ["OnSkin"], ["Hands"], 15, 1000, 0.1, 0.06, 0.0, ["IndustrialBasic"], None, 0.5),
    # Eyewear
    ("Glasses", "Apparel_Glasses", "glasses", "A pair of round-rimmed glasses.", "lens",
     ["EyeCover"], ["Eyes"], {"Steel": 10}, 1200, 0.05, 0, 0, ["IndustrialBasic"], None, 0.3),
    ("Sunglasses", "Apparel_Sunglasses", "sunglasses", "A pair of dark-lensed glasses.", "lens",
     ["EyeCover"], ["Eyes"], {"Steel": 10}, 1200, 0.05, 0, 0, ["IndustrialBasic"], None, 0.3),
    ("Goggles", "Apparel_Goggles", "goggles", "A pair of tinted goggles on a strap.", "lens",
     ["EyeCover"], ["Eyes"], {"Steel": 15}, 1500, 0.1, 0, 0, None, None, 1),
    # Hair and neck
    ("Hairband", "Apparel_Hairband", "hairband", "A thin band worn over the hair.", "cloth",
     ["Overhead"], ["UpperHead"], 5, 400, 0.02, 0, 0, ["IndustrialBasic"], "Female", 0.2),
    ("Ribbon", "Apparel_Ribbon", "hair ribbon", "A ribbon tied in a bow on top of the head.", "cloth",
     ["Overhead"], ["UpperHead"], 5, 400, 0.02, 0, 0, ["IndustrialBasic"], "Female", 0.2),
    ("MaidHeaddress", "Apparel_MaidHeaddress", "maid headdress", "A frilled headband in the style of a maid's uniform.",
     "cloth", ["Overhead"], ["UpperHead"], 10, 600, 0.03, 0, 0, None, "Female", 1),
    ("Scarf", "Apparel_Scarf", "scarf", "A long scarf wrapped around the neck.", "cloth",
     ["Belt"], ["Neck"], 20, 800, 0.1, 0.10, 0.0, ["IndustrialBasic"], None, 0.5),
    ("Gorget", "Apparel_Gorget", "gorget", "A crescent of metal worn at the throat, as much a mark of rank as protection.",
     "armour", ["Belt"], ["Neck"], {"Steel": 30}, 3000, 1.0, 0, 0, None, None, 1),
]

# Combat Extended (CETeam.CombatExtended) rescales armour: its stuffs' armour is in its own units, and it patches the
# game's clothes to match (T-shirt and pants 1, tribalwear 3, jacket 5, flak vest 8). Its apparel autopatcher is off by
# default, so these items would keep the game's tiny multipliers and be far weaker than its shirt. The `CE` folder,
# loaded only with CE, sets theirs on CE's scale. Items not named keep CE's light-clothing 1. Bulk is left at none, as CE
# leaves it on the shirt and pants.
CE_ARMOUR = {
    "Leotard": 0.5, "Tights": 0.5, "Stockings": 0.5, "Hairband": 0.5, "Ribbon": 0.5, "MaidHeaddress": 0.5,
    "Gloves": 1.5, "Sandals": 1.5, "Shoes": 2, "Boots": 3,
}
# Fixed armour (no stuff) on CE's scale: millimetres of steel (sharp) and megapascals (blunt). The gorget is about CE's
# steel simple helmet.
CE_FIXED = {"Gorget": (4, 8)}

# Items in a folder of their own, loaded only when the mod named is not active (it has the same defName).
# UnderWhere (Malistaticy.UnderWhere) has a tank top of its own (UnderWhere_Tanktop, as underwear), which M3AT draws as
# the same garment, so the pack's is left out with it rather than giving two.
UNLESS = {"Socks": ("Techmago.BootsnStuff", "NoBootsAndStuff"), "Tanktop": ("Malistaticy.UnderWhere", "NoUnderWhere")}

# The options tab's groups (M3AT_PackGroup_<group> names them), in the tab's order, and the items off by default.
GROUPS = {
    "Tops": ["CropTop", "Tanktop", "Leotard"],
    "Bottoms": ["ShortShorts", "SkirtMini", "Skirt", "SkirtMedium", "SkirtMidi", "SkirtLong"],
    "Dresses": ["DressMini", "DressShort", "Dress", "DressMidi", "DressLong", "SleevelessDressMini", "SleevelessDressShort",
                "SleevelessDress", "SleevelessDressMidi", "SleevelessDressLong"],
    "Hosiery": ["Tights", "Stockings"],
    "Footwear": ["Shoes", "Boots", "Sandals", "Socks"],
    "Gloves": ["Gloves"],
    "Eyewear": ["Glasses", "Sunglasses", "Goggles"],
    "Hair": ["Hairband", "Ribbon", "MaidHeaddress"],
    "Neck": ["Scarf", "Gorget"],
}
OFF = set(GROUPS["Footwear"])


def choices_patch():
    # M3AT's ClothingPackChoices: every item with its group, its picture (so only the pack's own def is ever taken out),
    # its default and, for one another mod has under its defName, that mod.
    grouped = [n for g in GROUPS.values() for n in g]
    assert sorted(grouped) == sorted(i[0] for i in ITEMS), "every item in one group"
    by_name = {i[0]: i for i in ITEMS}
    out = '<?xml version="1.0" encoding="utf-8"?>\n<Patch>\n\n  <Operation Class="M3AT.ClothingPackChoices">\n    <items>\n'
    for group, names in GROUPS.items():
        for name in names:
            item = by_name[name]
            out += "      <li>\n        <defName>%s</defName>\n        <label>%s</label>\n        <group>%s</group>\n" % (item[1], escape(item[2]), group)
            out += "        <texPath>%s%s</texPath>\n" % (TEX, name)
            if name in OFF:
                out += "        <on>false</on>\n"
            if name in UNLESS:
                out += "        <unless>%s</unless>\n" % UNLESS[name][0]
            if name in FAKE_SHOES:
                out += "        <fakeShoes>true</fakeShoes>\n"
            out += "      </li>\n"
    return out + "    </items>\n  </Operation>\n\n</Patch>\n"

# Life Lessons (GhostData.lifelessons) asks for a proficiency to make things. It names the game's clothes one by one, so
# without a patch ours would need none. The `LifeLessons` folder, loaded only with it, grades each item like the nearest
# of the game's: its own apparel templates, or (None) what it gives the T-shirt, or (a list) proficiencies of our own
# choosing. All are soft, as its clothes are: an untrained maker is slower and makes no better than normal quality.
LL_TEMPLATES = {
    "ApparelKnitC1": ["Scarf", "Hairband", "Ribbon", "Socks"],  # as the tuque
    "ApparelKnitC2": ["Leotard", "Tights", "Stockings"],  # knit with seams or joints
    "ApparelTailoredC1": ["ShortShorts", "SkirtMini", "Skirt", "SkirtMedium", "SkirtMidi", "SkirtLong",  # as pants
                          "SleevelessDressMini", "SleevelessDressShort", "SleevelessDress", "SleevelessDressMidi",
                          "SleevelessDressLong", "Gloves", "MaidHeaddress"],
    "ApparelTailoredC2": ["DressMini", "DressShort", "Dress", "DressMidi", "DressLong"],  # sleeves, as the button-down
    "ApparelMetalArmorC1": ["Gorget"],
    None: ["CropTop", "Tanktop", "Shoes", "Boots", "Sandals"],  # (footwear: leatherworking, as it is made of leather first)
}
LL_OWN = {("MetalWorking", "Glassblowing"): ["Glasses", "Sunglasses", "Goggles"]}  # a frame and ground lenses


def li(tag, values, indent):
    pad = " " * indent
    inner = "".join("%s  <li>%s</li>\n" % (pad, escape(v)) for v in values)
    return "%s<%s>\n%s%s</%s>\n" % (pad, tag, inner, pad, tag)


def thing(item):
    (name, defname, label, desc, kind, layers, groups, cost, work, mass, cold, heat, tags, gender, common) = item
    k = KINDS[kind]
    out = '  <ThingDef ParentName="%s">\n' % k["parent"]
    out += "    <defName>%s</defName>\n    <label>%s</label>\n" % (defname, escape(label))
    out += "    <description>%s</description>\n" % escape(desc)
    recipe = ""
    if k["research"]:
        recipe += "      <researchPrerequisite>%s</researchPrerequisite>\n" % k["research"]
    if kind == "armour":
        recipe += "      <unfinishedThingDef>UnfinishedMetallicTechArmor</unfinishedThingDef>\n"
    if recipe:
        out += "    <recipeMaker>\n%s    </recipeMaker>\n" % recipe
    out += "    <graphicData>\n      <texPath>%s%s</texPath>\n      <graphicClass>Graphic_Single</graphicClass>\n    </graphicData>\n" % (TEX, name)
    if isinstance(cost, dict):
        out += "    <costList>\n%s    </costList>\n" % "".join("      <%s>%d</%s>\n" % (t, n, t) for t, n in cost.items())
    else:
        out += "    <costStuffCount>%d</costStuffCount>\n" % cost
        out += li("stuffCategories", k["stuff"], 4)
    out += li("thingCategories", [k["category"]], 4)
    stats = "      <MaxHitPoints>%d</MaxHitPoints>\n      <WorkToMake>%d</WorkToMake>\n      <Mass>%g</Mass>\n" % (k["hp"], work, mass)
    if isinstance(cost, dict):
        if kind == "armour":
            stats += "      <ArmorRating_Sharp>0.25</ArmorRating_Sharp>\n      <ArmorRating_Blunt>0.1</ArmorRating_Blunt>\n"
    else:
        stats += "      <StuffEffectMultiplierArmor>%g</StuffEffectMultiplierArmor>\n" % k["armor"]
        stats += "      <StuffEffectMultiplierInsulation_Cold>%g</StuffEffectMultiplierInsulation_Cold>\n" % cold
        stats += "      <StuffEffectMultiplierInsulation_Heat>%g</StuffEffectMultiplierInsulation_Heat>\n" % heat
    stats += "      <EquipDelay>%g</EquipDelay>\n" % (1 if mass < 0.5 else 2)
    out += "    <statBases>\n%s    </statBases>\n" % stats
    if common * RARITY != 1:
        out += "    <generateCommonality>%g</generateCommonality>\n" % round(common * RARITY, 4)
    if name in ALLOW_CHANCE:
        out += "    <generateAllowChance>%g</generateAllowChance>\n" % ALLOW_CHANCE[name]
    if name in WEAR_CHANCE:
        out += "    <generateAllowChance>0</generateAllowChance>\n"
        out += '    <modExtensions>\n      <li Class="M3AT.PackWear">\n        <chance>%g</chance>\n      </li>\n    </modExtensions>\n' % WEAR_CHANCE[name]
    out += "    <apparel>\n"
    out += li("bodyPartGroups", groups, 6)
    out += li("layers", layers, 6)
    if name in WORN:
        out += "      <wornGraphicPath>%s</wornGraphicPath>\n" % WORN[name]
    if tags:
        out += li("tags", tags, 6)
    if gender:
        out += "      <gender>%s</gender>\n" % gender
    out += li("defaultOutfitTags", ["Worker"] if kind != "armour" else ["Soldier"], 6)
    out += "      <canBeDesiredForIdeo>%s</canBeDesiredForIdeo>\n" % ("true" if kind == "armour" else "false")
    out += "    </apparel>\n"
    if not isinstance(cost, dict):
        out += '    <colorGenerator Class="ColorGenerator_StandardApparel" />\n'
    out += li("tradeTags", [k["trade"]], 4)
    out += "  </ThingDef>\n"
    return out


def ce_patch():
    # One replace per armour multiplier, over every stuff-made item that takes it; MayRequire-free, as the folder only
    # loads with CE. Items in UNLESS are left out (with that mod loaded the defName is its). Each operation is wrapped
    # in a PatchOperationConditional so a missing def (one turned off in the options) isn't an error.
    groups = {}
    for item in ITEMS:
        if isinstance(item[7], dict) or item[0] in UNLESS:
            continue
        groups.setdefault(CE_ARMOUR.get(item[0], 1), []).append(item[1])
    out = '<?xml version="1.0" encoding="utf-8"?>\n<Patch>\n\n'
    for value, defs in sorted(groups.items()):
        where = " or ".join('defName="%s"' % d for d in defs)
        path = 'Defs/ThingDef[%s]/statBases/StuffEffectMultiplierArmor' % where
        out += ('  <Operation Class="PatchOperationConditional">\n    <xpath>%s</xpath>\n    <match Class="PatchOperationReplace">\n'
                '      <xpath>%s</xpath>\n      <value>\n        <StuffEffectMultiplierArmor>%g</StuffEffectMultiplierArmor>\n'
                '      </value>\n    </match>\n  </Operation>\n\n') % (path, path, value)
    for name, (sharp, blunt) in CE_FIXED.items():
        defname = next(i[1] for i in ITEMS if i[0] == name)
        for stat, v in (("ArmorRating_Sharp", sharp), ("ArmorRating_Blunt", blunt)):
            path = 'Defs/ThingDef[defName="%s"]/statBases/%s' % (defname, stat)
            out += ('  <Operation Class="PatchOperationReplace">\n    <xpath>%s</xpath>\n    <value>\n      <%s>%g</%s>\n'
                    '    </value>\n  </Operation>\n\n') % (path, stat, v, stat)
    return out + "</Patch>\n"


def ll_patch():
    graded = {name: t for t, names in LL_TEMPLATES.items() for name in names}
    own = {name: needs for needs, names in LL_OWN.items() for name in names}
    # Every item must be graded, so a new one isn't left needing nothing.
    missing = [i[0] for i in ITEMS if i[0] not in graded and i[0] not in own]
    if missing:
        raise SystemExit("no Life Lessons grade for: " + ", ".join(missing))
    out = '<?xml version="1.0" encoding="utf-8"?>\n<Patch>\n\n'
    for item in ITEMS:
        name, defname = item[0], item[1]
        if name in UNLESS:
            continue
        if name in own:
            body = li("requirements", own[name], 8)
            body += ("        <unqualifiedPenalty>\n          <statModifiers>\n            <li>\n"
                     "              <stat>GeneralLaborSpeed</stat>\n              <applyGlobally>True</applyGlobally>\n"
                     "              <modifier>0.5</modifier>\n            </li>\n          </statModifiers>\n"
                     "          <qualityCap>Normal</qualityCap>\n        </unqualifiedPenalty>\n")
        elif graded[name]:
            body = "        <templateDef>%s</templateDef>\n" % graded[name]
        else:
            # The T-shirt's: tailoring or leatherworking by what it is made of, with no penalty for lacking it.
            body = "        <stuffRequirements>\n"
            for stuff, need in (("Leathery", "Leatherworking"), ("Fabric", "Tailoring")):
                body += "          <li>\n            <stuffCategory>%s</stuffCategory>\n" % stuff
                body += li("requirements", [need], 12) + "          </li>\n"
            body += ("        </stuffRequirements>\n        <unqualifiedPenalty>\n"
                     "          <qualityCap>Legendary</qualityCap>\n        </unqualifiedPenalty>\n")
        # In a conditional, as an item turned off in M3AT's options (ClothingPackChoices) has no def to patch.
        body = "\n".join(("    " + line) if line else line for line in body.split("\n"))
        out += ('  <Operation Class="PatchOperationConditional">\n    <xpath>Defs/ThingDef[defName="%s"]</xpath>\n'
                '    <match Class="LifeLessons.PatchOperationAddProficiencyExtension">\n'
                '      <xpath>Defs/ThingDef[defName="%s"]</xpath>\n      <value>\n'
                '        <li Class="LifeLessons.BillProficiencyExtension">\n%s'
                '            <hardRequirement>False</hardRequirement>\n        </li>\n      </value>\n    </match>\n'
                '  </Operation>\n\n') % (defname, defname, body)
    return out + "</Patch>\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


ABOUT = """<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <name>M3AT Apparel</name>
  <author>maru mirai</author>
  <packageId>marumirai.M3ATApparel</packageId>
  <modVersion>%s</modVersion>
  <supportedVersions>
    <li>1.7</li>
  </supportedVersions>
  <modDependencies>
    <li>
      <packageId>marumirai.M3AT</packageId>
      <displayName>M3AT: Maru's 3D Animated Toons</displayName>
      <steamWorkshopUrl>steam://url/CommunityFilePage/3839520750</steamWorkshopUrl>
    </li>
  </modDependencies>
  <loadAfter>
    <li>marumirai.M3AT</li>
    <li>Techmago.BootsnStuff</li>
    <li>GhostData.lifelessons</li>
  </loadAfter>
  <description>
Clothes for M3AT's 3D toons that the base game doesn't have, to wear and make at the tailoring bench: skirts and dresses in five lengths (with and without sleeves), crop tops, tank tops, short shorts, a leotard, tights, stockings, socks, shoes, boots, sandals, gloves, glasses, sunglasses, goggles, hairbands, hair ribbons, a maid headdress, a scarf and a gorget.

Each is drawn on the 3D figure as its own garment. They're made from cloth or leather (the eyewear and gorget from steel) and work like the game's own clothes, with no special abilities. Some show up on people the game makes, now and then.

With Life Lessons, making them calls on its tailoring, knitting and metalworking proficiencies, much as the game's own clothes do.

Tights, stockings and the leotard go on a new layer under the skin layer, so they can be worn under skirts, dresses and trousers.

Choose which items are in the game in M3AT's options, on the Apparel tab, item by item or a group at a time (the game needs restarting after). The footwear starts turned off, as Boots and Stuff has more of it and M3AT draws its footwear in 3D: turn it on there if you'd like the pack's. Then it takes the place of M3AT's plain shoes (turned off for you): most people wear the pack's shoes or boots and socks, tribals sandals.

Without the 3D view the clothes are not drawn on pawns (the game's flat pawns have no art for them).

Needs M3AT: Maru's 3D Animated Toons.
  </description>
</ModMetaData>
"""

LOAD_FOLDERS = """<?xml version="1.0" encoding="utf-8"?>
<loadFolders>
  <v1.7>
    <li>/</li>
%s  </v1.7>
</loadFolders>
"""

LAYER = """  <ApparelLayerDef>
    <defName>%s</defName>
    <label>underlayer</label>
    <drawOrder>-10</drawOrder>
  </ApparelLayerDef>
""" % UNDER


def main():
    icons = "--no-icons" not in sys.argv
    main_items = [i for i in ITEMS if i[0] not in UNLESS]
    defs = '<?xml version="1.0" encoding="utf-8"?>\n<Defs>\n\n' + LAYER + "\n" + "\n".join(thing(i) for i in main_items) + "\n</Defs>\n"
    write(os.path.join(MOD, "Defs", "ThingDefs", "M3ATCP_Apparel.xml"), defs)
    folders = ""
    for name, (package, folder) in UNLESS.items():
        item = next(i for i in ITEMS if i[0] == name)
        write(os.path.join(MOD, folder, "Defs", "ThingDefs", "M3ATCP_%s.xml" % name),
              '<?xml version="1.0" encoding="utf-8"?>\n<Defs>\n\n' + thing(item) + "\n</Defs>\n")
        folders += '    <li IfModNotActive="%s">%s</li>\n' % (package, folder)
    folders += '    <li IfModActive="CETeam.CombatExtended">CE</li>\n'
    write(os.path.join(MOD, "CE", "Patches", "M3ATCP_CombatExtended.xml"), ce_patch())
    write(os.path.join(MOD, "Patches", "M3ATCP_Choices.xml"), choices_patch())
    folders += '    <li IfModActive="GhostData.lifelessons,GhostData.lifelessons_steam">LifeLessons</li>\n'
    write(os.path.join(MOD, "LifeLessons", "Patches", "M3ATCP_LifeLessons.xml"), ll_patch())
    write(os.path.join(MOD, "LoadFolders.xml"), LOAD_FOLDERS % folders)
    write(os.path.join(MOD, "About", "About.xml"), ABOUT % VERSION)
    if icons:
        # Raw renders and pictures of items no longer in the table are cleared first, so a removed item doesn't come back.
        import shutil
        raw = os.path.join(MOD, "..", "previews", "clothing_pack_raw")
        shutil.rmtree(raw, ignore_errors=True)
        shutil.rmtree(os.path.join(MOD, "Textures", TEX), ignore_errors=True)
        os.makedirs(raw, exist_ok=True)
        script = os.path.join(ROOT, "anim_scripts", "clothing_pack_icons.py")
        subprocess.run([BLENDER, "-b", "-P", script, "--", CHIBI, raw] + [i[0] for i in ITEMS], check=True,
                       stdout=subprocess.DEVNULL)
        subprocess.run([sys.executable, script, "outline", raw, os.path.join(MOD, "Textures", TEX)], check=True)
        # The shipped preview: the two cut-out pawns either side of every item (Maru's pick, 2026-12-07), else the plain
        # item grid if the cut-outs (previews/, not in git; the clothingcutout autotest and --cutout) are missing.
        pawns = [os.path.join(ROOT, "previews", "clothing_pack", "cutouts", n) for n in PREVIEW_PAWNS]
        if all(os.path.exists(p) for p in pawns):
            combo_preview("sides", pawns, os.path.join(MOD, "About", "Preview.png"))
        else:
            print("cut-outs missing (%s): Preview.png is the item grid" % ", ".join(PREVIEW_PAWNS))
            preview(raw, os.path.join(MOD, "About", "Preview.png"))
    print("wrote %s: %d items" % (MOD, len(ITEMS)))


# The cut-out pawns on the shipped preview, left then right: the crop-top pawn facing right (-25 degrees), the maid
# facing left (+25), both from 15 degrees up.
PREVIEW_PAWNS = ("cut1_p15_y-25.png", "cut0_p15_y25.png")

# Cloth colours the preview tints the stuff-made items with, as the game multiplies their pictures by the stuff's colour.
SAMPLE_COLOURS = [(0.86, 0.36, 0.38), (0.36, 0.52, 0.80), (0.95, 0.90, 0.78), (0.42, 0.62, 0.44), (0.62, 0.45, 0.70),
                  (0.30, 0.30, 0.34), (0.93, 0.70, 0.40)]


def tinted(name):
    # Whether the game tints this garment by the apparel's colour: its `tint` line if it has one, else yes for an item
    # made of stuff (SkinnedFigure's Tinted).
    for line in open(os.path.join(CHIBI, "garment_%s.txt" % name)):
        if line.startswith("tint "):
            return line.split()[1] == "yes"
    return True


def preview(raw, out, size=(1280, 720), cols=9):
    # The mod's preview picture (About/Preview.png), at the Workshop's 16:9 and M3AT's own preview's size: the title,
    # then every item on a grid (the last row centred), from the raw renders so the tailoring shows, tinted with sample
    # cloth colours as the game would tint it. Steam refuses a preview over 1 MB; this one is well under.
    import tempfile
    from PIL import Image, ImageChops, ImageDraw, ImageFont
    sys.path.insert(0, os.path.join(ROOT, "anim_scripts"))
    from clothing_pack_icons import outline_icons
    w, h = size
    rows = (len(ITEMS) + cols - 1) // cols
    title = h // 8
    cell = min(w // cols, (h - title - h // 40) // rows)
    big = tempfile.mkdtemp()
    outline_icons(raw, big, cell)
    sheet = Image.new("RGBA", (w, h), (52, 56, 62, 255))
    d = ImageDraw.Draw(sheet)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=(52 + y * 20 // h, 56 + y * 20 // h, 62 + y * 22 // h, 255))
    top = title + (h - title - rows * cell) // 2
    for i, item in enumerate(ITEMS):
        row, col = divmod(i, cols)
        in_row = min(cols, len(ITEMS) - row * cols)
        left = (w - in_row * cell) // 2
        im = Image.open(os.path.join(big, item[0] + ".png")).convert("RGBA")
        if not isinstance(item[7], dict) and tinted(item[0]):
            c = SAMPLE_COLOURS[i % len(SAMPLE_COLOURS)]
            tint = Image.new("RGBA", im.size, tuple(int(v * 255) for v in c) + (255,))
            a = im.getchannel("A")
            im = ImageChops.multiply(im, tint)
            im.putalpha(a)
        sheet.alpha_composite(im, (left + col * cell, top + row * cell))
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", title * 11 // 20)
    except OSError:
        font = None
    tw = d.textlength("M3AT Apparel", font=font)
    d.text(((w - tw) / 2, title // 4), "M3AT Apparel", fill=(240, 236, 228, 255), font=font)
    sheet.convert("RGB").save(out, optimize=True)


def shot_preview(shot, out, box=(0.17, 0.02, 0.99), size=(1280, 720), title_on=True):
    # The alternative preview: a picture from the `clothingpreview` autotest (four pawns in the pack's clothes) cropped to
    # the Workshop's 16:9 from box (left, top, right as shares of the picture; the bottom follows from the ratio) and
    # scaled to size, with the title over the sky on a soft dark band.
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(shot).convert("RGB")
    w, h = im.size
    left, top, right = (int(box[0] * w), int(box[1] * h), int(box[2] * w))
    bottom = top + round((right - left) * size[1] / size[0])
    im = im.crop((left, top, right, min(h, bottom))).resize(size, Image.LANCZOS).convert("RGBA")
    if not title_on:
        im.convert("RGB").save(out, optimize=True)
        return
    band = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(band)
    title = size[1] // 6
    for y in range(title + title // 2):
        a = int(150 * max(0.0, 1 - y / (title + title // 2)) ** 1.4)
        d.line([(0, y), (size[0], y)], fill=(20, 24, 32, a))
    im = Image.alpha_composite(im, band)
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", title * 9 // 20)
    except OSError:
        font = None
    text = "M3AT Apparel"
    tw = d.textlength(text, font=font)
    x, y = (size[0] - tw) / 2, title // 5
    for dx, dy in ((2, 2), (1, 1)):
        d.text((x + dx, y + dy), text, fill=(10, 12, 16, 200), font=font)
    d.text((x, y), text, fill=(244, 240, 232, 255), font=font)
    im.convert("RGB").save(out, optimize=True)



def cutout(with_png, without_png, out, threshold=10, small_hole=50):
    # A pawn cut out of a `clothingcutout` autotest pair: the same paused view with and without it.
    # A pixel is ground if it is the same in both or only darker in the same colour (the pawn's sun shadow and ambient
    # occlusion: each channel scaled alike), else pawn when it changed by more than threshold (0-255, largest channel)
    # or by a lot whatever its colour. Holes inside the pawn (cloth or skin the colour of the ground behind it) are
    # filled unless they are mostly ground and larger than small_hole pixels: the gaps between the legs and between
    # an arm and the body (narrow ones too: in a three-quarter view the near arm hangs close, and the sand behind
    # it, skin-coloured, was kept while holes under 1500 px were all filled). Specks are cleared, only the piece nearest the middle kept, the edge feathered a pixel, and
    # the picture cropped to the pawn. Writes an RGBA PNG.
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    a = np.asarray(Image.open(with_png).convert("RGB")).astype(np.float32)
    b = np.asarray(Image.open(without_png).convert("RGB")).astype(np.float32)
    diff = np.abs(a - b).max(axis=2)
    ratio = (a + 4) / (b + 4)
    spread = ratio.max(axis=2) - ratio.min(axis=2)
    # Ambient occlusion darkens the ground round the feet, which the picture shows from about the shins down; higher up
    # (the horizon's sand behind a face is skin-coloured) a slight change of colour is always the pawn.
    rough = diff > 40
    h, w = diff.shape
    band = rough[:, int(w * 0.35):int(w * 0.65)]
    rows = np.nonzero(band.any(axis=1))[0]
    knee = int(rows.min() + 0.78 * (rows.max() - rows.min()))   # (the chibi's shins: at 0.55, thigh skin over sand went)
    low = np.zeros_like(diff, dtype=bool)
    low[knee:, :] = True
    # A sun shadow dims the ground evenly at any height (from high up, a low sun's long shadow reaches the ground behind
    # the pawn's shoulders); round the feet (ambient occlusion, softer edges) a less even dimming counts too.
    # Measured (2026-12-07): a shadow keeps the ground's colour to within a few hundredths a channel and dims it to 0.75-0.97;
    # the pawn's dark hair and outline over bright sky can be as even but dim it far more (0.1-0.7).
    dim = ratio.mean(axis=2)
    mild = (dim > 0.72) & (dim < 0.97) & (diff < 60)
    shadow = mild & ((spread < 0.06) | ((spread < 0.12) & low))
    # Ground for judging holes: the floor seen through a gap is the same in both pictures to the level (measured: 0),
    # skin over a sandy floor only close to it, so a hole on the belly or thighs is not taken for a gap.
    unchanged = diff <= 2
    ground = shadow | unchanged
    pawn = ((diff > threshold) & ~shadow).astype(np.uint8) * 255
    mask = Image.fromarray(pawn).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    # Small notches at the edge (a bit of skin or hair that dims the ground behind it evenly enough to pass for shadow)
    # closed again, taking back only pixels that did change: a closing of 15 px, so a broad shadow stays out.
    shut = mask.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.MinFilter(15))
    mask = Image.fromarray(((np.asarray(mask) > 0) | ((np.asarray(shut) > 0) & (diff > threshold))).astype(np.uint8) * 255)
    # Work in the pawn's neighbourhood only (the piece nearest the middle, grown a little), for speed.
    m = np.asarray(mask)
    ys, xs = np.nonzero(m)
    seed = int(np.argmin((xs - w / 2) ** 2 + (ys - h / 2) ** 2))
    piece = mask.copy()   # (a picture made from an array shares it, and a fill on it would not write)
    ImageDraw.floodfill(piece, (int(xs[seed]), int(ys[seed])), 128)
    body = np.asarray(piece) == 128
    bx0, by0, bx1, by1 = Image.fromarray(body.astype(np.uint8) * 255).getbbox()
    bx0, by0, bx1, by1 = max(0, bx0 - 4), max(0, by0 - 4), min(w, bx1 + 4), min(h, by1 + 4)
    body = body[by0:by1, bx0:bx1]
    gnd = ground[by0:by1, bx0:bx1]
    # Holes: what the outside can't reach by flood from a border round the box, each judged on its own.
    bh, bw = body.shape
    padded = Image.new("L", (bw + 2, bh + 2), 0)
    padded.paste(Image.fromarray(body.astype(np.uint8) * 255), (1, 1))
    ImageDraw.floodfill(padded, (0, 0), 128)
    holes = np.asarray(padded)[1:-1, 1:-1] == 0
    keep = body.copy()
    label = Image.fromarray(holes.astype(np.uint8) * 255).copy()
    while True:
        hy, hx = np.nonzero(np.asarray(label) == 255)
        if len(hy) == 0:
            break
        ImageDraw.floodfill(label, (int(hx[0]), int(hy[0])), 64)
        one = np.asarray(label) == 64
        # A hole in the top third (head and neck: skin can match a sandy floor exactly) is always the pawn; the gaps
        # that show ground are lower, between the arms and the waist and between the legs.
        head = np.nonzero(one)[0].mean() < bh / 3
        if head or one.sum() < small_hole or gnd[one].mean() < 0.5:
            keep |= one
        label = Image.fromarray(np.where(one, 0, np.asarray(label)).astype(np.uint8)).copy()
    # Slivers under 7 px thick taken off (the end of a glasses arm past the hair reads as a stray mark), then the piece
    # nearest the middle again, so a sliver cut loose goes with it.
    opened = Image.fromarray(keep.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(7))
    op = np.asarray(opened) > 0
    ys, xs = np.nonzero(op)
    seed = int(np.argmin((xs - bw / 2) ** 2 + (ys - bh / 2) ** 2))
    again = opened.copy()
    ImageDraw.floodfill(again, (int(xs[seed]), int(ys[seed])), 128)
    solid = (np.asarray(again) == 128).astype(np.uint8) * 255
    alpha = Image.fromarray(solid).filter(ImageFilter.GaussianBlur(0.8))
    im = Image.open(with_png).convert("RGBA").crop((bx0, by0, bx1, by1))
    im.putalpha(alpha)
    im.crop(Image.fromarray(solid).getbbox()).save(out)
    return out


def combo_preview(layout, cutouts, out, size=(1280, 720), brighten=1.1):
    # A Workshop preview with cut-out pawns (`cutout`) as large as the picture allows beside every item, from the raw
    # renders: layout "together" sets the pawns side by side on the left and the items in a grid on the right under the
    # title; "sides" puts the first pawn on the left, the second on the right, the items between. A pawn on the left
    # should face right (the autotest's -25 degree views) and one on the right left (+25), so they face the middle.
    import tempfile
    from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    sys.path.insert(0, os.path.join(ROOT, "anim_scripts"))
    from clothing_pack_icons import outline_icons
    w, h = size
    sheet = Image.new("RGBA", (w, h), (52, 56, 62, 255))
    d = ImageDraw.Draw(sheet)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=(52 + y * 20 // h, 56 + y * 20 // h, 62 + y * 22 // h, 255))
    pawn_h = h - h // 24
    pawns = []
    for path in cutouts:
        im = Image.open(path).convert("RGBA")
        im = im.resize((round(im.width * pawn_h / im.height), pawn_h), Image.LANCZOS)
        a = im.getchannel("A")
        im = ImageEnhance.Brightness(im.convert("RGB")).enhance(brighten).convert("RGBA")
        im.putalpha(a)
        pawns.append(im)

    def place(im, x):
        # The pawn standing at the bottom on a soft shadow, x its left edge.
        y = h - im.height - h // 60
        shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse([x + im.width * 0.12, y + im.height - h * 0.035, x + im.width * 0.88,
                                        y + im.height + h * 0.012], fill=(0, 0, 0, 110))
        sheet.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(h // 80)))
        sheet.alpha_composite(im, (int(x), y))

    gap = w // 80
    if layout == "together":
        overlap = int(pawns[0].width * 0.12)
        x = gap
        for im in pawns:
            place(im, x)
            x += im.width - overlap
        region = (x + overlap + gap, w - gap)
    else:
        place(pawns[0], gap)
        place(pawns[1], w - gap - pawns[1].width)
        region = (gap + pawns[0].width, w - gap - pawns[1].width)
    # The title over the item grid, then the largest square cells that fit the count.
    rw = region[1] - region[0]
    title = h // 7
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", min(title // 2, int(rw / 10.5)))
    except OSError:
        font = None
    text = "M3AT Apparel"
    tw = d.textlength(text, font=font)
    d.text((region[0] + (rw - tw) / 2, title // 4), text, fill=(244, 240, 232, 255), font=font)
    gh = h - title - gap
    best = None
    for cols in range(3, 12):
        rows = (len(ITEMS) + cols - 1) // cols
        cell = min(rw // cols, gh // rows)
        if best is None or cell > best[0]:
            best = (cell, cols, rows)
    cell, cols, rows = best
    big = tempfile.mkdtemp()
    outline_icons(os.path.join(ROOT, "previews", "clothing_pack_raw"), big, cell)
    top = title + (gh - rows * cell) // 2
    for i, item in enumerate(ITEMS):
        row, col = divmod(i, cols)
        in_row = min(cols, len(ITEMS) - row * cols)
        left = region[0] + (rw - in_row * cell) // 2
        im = Image.open(os.path.join(big, item[0] + ".png")).convert("RGBA")
        if not isinstance(item[7], dict) and tinted(item[0]):
            c = SAMPLE_COLOURS[i % len(SAMPLE_COLOURS)]
            tint = Image.new("RGBA", im.size, tuple(int(v * 255) for v in c) + (255,))
            a = im.getchannel("A")
            im = ImageChops.multiply(im, tint)
            im.putalpha(a)
        sheet.alpha_composite(im, (left + col * cell, top + row * cell))
    sheet.convert("RGB").save(out, optimize=True)


if __name__ == "__main__":
    if "--combo" in sys.argv:
        args = sys.argv[sys.argv.index("--combo") + 1:]
        combo_preview(args[0], args[1:3], args[3])
    elif "--cutout" in sys.argv:
        args = sys.argv[sys.argv.index("--cutout") + 1:]
        cutout(args[0], args[1], args[2])
    elif "--shot" in sys.argv:
        args = sys.argv[sys.argv.index("--shot") + 1:]
        box = tuple(float(v) for v in args[2].split(",")) if len(args) > 2 else (0.17, 0.02, 0.99)
        shot_preview(args[0], args[1], box, title_on="--no-title" not in sys.argv)
    else:
        main()
