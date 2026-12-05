"""How often the matcher's first pick is the model Maru chose by hand for AFU's genes (PartUsers.ModGenes and
GenePictures.cs, copied here). An upper bound: those models were made from these very pictures.

python3 anim_scripts/gene_match/check_afu.py <folder with matches.json>
"""
import json
import sys

GENE = {
    "AFU_HA_CatEar": "ears_cat.txt", "AFU_HA_LoverlyCatEar": "ears_cat.txt#kiiro", "AFU_HA_LeopardCatEar": "ears_cat.txt#maru",
    "AFU_BA_CatTail": "tail_cat.txt", "AFU_BA_LovelyCatTail": "tail_cat.txt", "AFU_HA_FoxEar": "ears_fox.txt",
    "AFU_HA_ShortHairFoxEar": "ears_fox.txt", "AFU_BA_FoxTail": "tail_fox.txt", "AFU_BA_FluffyFoxTail": "tail_fox.txt",
    "AFU_HA_RatEar": "ears_rat.txt", "AFU_BA_RatTail": "tail_rat.txt", "AFU_BA_NineTailedFox": "tail_fox.txt",
    "AFU_HA_LongHairRabbitEar": "ears_rabbit.txt#shaggy", "AFU_HA_ShortHairRabbitEar": "ears_rabbit.txt",
    "AFU_HA_LoverlyRabbitEar": "ears_rabbit.txt#lean", "AFU_HA_DwarfRabbitEar": "ears_rabbit.txt#dwarf",
    "AFU_HA_DeerEar": "ears_deer.txt", "AFU_HA_LovelyDeerEar": "ears_deer.txt#small", "AFU_HA_GoblinEar": "ears_goblin.txt",
    "AFU_HA_MerfolkEar": "ears_fin.txt", "AFU_BA_RabbitTail": "tail_rabbit.txt", "AFU_BA_LovelyRabbitTail": "tail_rabbit_small.txt",
    "AFU_BA_DeerTail": "tail_deer.txt", "AFU_BA_LionTail": "tail_lion.txt", "AFU_BA_LovelyDevilTail": "tail_devil.txt",
    "AFU_BA_PigTail": "tail_pig.txt", "AFU_BA_SmoothLizardTail": "tail_lizard.txt", "AFU_BA_SpikedLizardTail": "tail_lizard_spiked.txt",
    "AFU_BA_SnakeTail": "tail_snake.txt", "AFU_HA_SpikedHorn": "horns_spiked.txt", "AFU_HA_DemonHorn": "horns_demon.txt",
}
PICTURE = {"LovelyRabbitEarA": "ears_rabbit.txt#fold", "LovelyRabbitEarC": "ears_rabbit.txt#fold_right",
           "LovelyRabbitEarD": "ears_rabbit.txt#fold_left", "SpikedHornA": "horns_spiked_right.txt",
           "DemonHornChildA": "horns_demon.txt#young", "DemonHornChildB": "horns_demon.txt#young", "DemonHornChildC": "horns_demon.txt#young",
           "DemonHornA": "horns_demon.txt#back", "DemonHornB": "horns_demon.txt#back", "DemonHornC": "horns_demon.txt#back",
           "DemonHornG": "horns_demon.txt#ram", "DemonHornH": "horns_demon.txt#ram", "DemonHornM": "horns_demon.txt#ram",
           "DemonHornK": "horns_demon.txt#sickle"}


def base(n):
    return n.split("#")[0]


def main():
    rows = json.load(open(sys.argv[1] + "/matches.json"))
    top1 = top3 = file1 = n = 0
    for r in rows:
        if r["mod"] != "AFU Cosmetic Gene Expanded" or not r.get("best"):
            continue
        want = PICTURE.get(r["tex"].split("/")[-1]) or GENE.get(r["gene"])
        if want is None:
            continue
        names = [b[0] for b in r["best"]]
        n += 1
        top1 += names[0] == want
        top3 += want in names
        file1 += base(names[0]) == base(want)
        if base(names[0]) != base(want):
            print("  miss %-28s want %-26s got %s" % (r["tex"].split("/")[-1], want, ", ".join("%s %.2f" % (b[0], b[1]) for b in r["best"])))
    print("AFU pictures %d: first pick exact %d, right file %d, in top three %d" % (n, top1, file1, top3))


if __name__ == "__main__":
    main()
