# Writes the M3AT Clothing Pack mod (the folder "M3AT Clothing Pack/" at the repository's root): M3AT's garments made for apparel
# the base game and its expansions don't have (the skirt and dress lengths, footwear, hosiery, glasses, hair ribbons...) as real apparel a pawn can wear, each under the defName its garment's `defs` line already names, so M3AT
# draws it as that garment and the mod needs no code. Left out: gameplay gear (Combat Extended's packs, shields, vests
# and night vision, the shoulder bag), UnderWhere's underwear (that mod has the items), the baby romper (only drawn),
# fur and the skeleton (not apparel).
#
#   python3 anim_scripts/clothing_pack.py            # defs, About and the item pictures (renders them with Blender)
#   python3 anim_scripts/clothing_pack.py --no-icons # defs and About only
#   python3 anim_scripts/clothing_pack.py --shot <clothingpreview picture> <out.png> [left,top,right] [--no-title]
#                                                    # the in-game alternative preview, cropped from that box (shares)
#
# The item pictures are rendered from the shipped garment files by clothing_pack_icons.py. Socks go in a folder of their own,
# loaded only without Boots and Stuff, which has its own Apparel_Socks (which M3AT already draws as the socks garment).
import os
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHIBI = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", "Models", "chibi")
MOD = os.path.join(ROOT, "M3AT Clothing Pack")
BLENDER = "/home/t/Programs/blender-5.2.3-linux-x64/blender"
TEX = "Things/M3ATClothingPack/"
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

# name (garment and texture), defName, label, description, kind, layers, body part groups, stuff count (or a cost list
# for an item made of no stuff), work, mass, cold and heat insulation multipliers, generation tags, gender, commonality.
ITEMS = [
    # Tops
    ("CropTop", "Apparel_CropTop", "crop top", "A short, fitted top that stops above the waist.", "cloth",
     ["OnSkin"], ["Torso", "Shoulders"], 30, 1200, 0.15, 0.12, 0.10, ["IndustrialBasic"], None, 0.5),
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
UNLESS = {"Socks": ("Techmago.BootsnStuff", "NoBootsAndStuff")}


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
    if common != 1:
        out += "    <generateCommonality>%g</generateCommonality>\n" % common
    out += "    <apparel>\n"
    out += li("bodyPartGroups", groups, 6)
    out += li("layers", layers, 6)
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
    # loads with CE. The socks are matched only when ours are loaded (no Boots and Stuff), so the xpath may find
    # nothing. The socks are left out: with Boots and Stuff loaded the defName is that mod's. Each operation is wrapped in a PatchOperationConditional so a missing def isn't an error.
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


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


ABOUT = """<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <name>M3AT Clothing Pack</name>
  <author>maru mirai</author>
  <packageId>marumirai.M3ATClothingPack</packageId>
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
  </loadAfter>
  <description>
Clothes for M3AT's 3D toons that the base game doesn't have, to wear and make at the tailoring bench: skirts and dresses in five lengths (with and without sleeves), crop tops, short shorts, a leotard, tights, stockings, socks, shoes, boots, sandals, gloves, glasses, sunglasses, goggles, hairbands, hair ribbons, a maid headdress, a scarf and a gorget.

Each is drawn on the 3D figure as its own garment. They're made from cloth or leather (the eyewear and gorget from steel) and work like the game's own clothes, with no special abilities. Some show up on people the game makes, now and then.

Tights, stockings and the leotard go on a new layer under the skin layer, so they can be worn under skirts, dresses and trousers.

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
        preview(raw, os.path.join(MOD, "About", "Preview.png"))
    print("wrote %s: %d items" % (MOD, len(ITEMS)))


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
    tw = d.textlength("M3AT Clothing Pack", font=font)
    d.text(((w - tw) / 2, title // 4), "M3AT Clothing Pack", fill=(240, 236, 228, 255), font=font)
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
    text = "M3AT Clothing Pack"
    tw = d.textlength(text, font=font)
    x, y = (size[0] - tw) / 2, title // 5
    for dx, dy in ((2, 2), (1, 1)):
        d.text((x + dx, y + dy), text, fill=(10, 12, 16, 200), font=font)
    d.text((x, y), text, fill=(244, 240, 232, 255), font=font)
    im.convert("RGB").save(out, optimize=True)


if __name__ == "__main__":
    if "--shot" in sys.argv:
        args = sys.argv[sys.argv.index("--shot") + 1:]
        box = tuple(float(v) for v in args[2].split(",")) if len(args) > 2 else (0.17, 0.02, 0.99)
        shot_preview(args[0], args[1], box, title_on="--no-title" not in sys.argv)
    else:
        main()
