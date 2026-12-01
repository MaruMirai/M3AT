#!/bin/bash
# Pictures every AFU Cosmetic Gene Expanded ear, tail and horn gene in the game (the modgenes autotest), a pawn a head part
# and a tail, for a contact sheet (anim_scripts/afu_contact_sheet.py):
#   anim_scripts/afu_genes_run.sh <out folder> [after|before|variants]
# after (the default): as they are drawn; before: without M3AT's models of them, built from their pictures; variants: every
# picture that picks another model, lean, horns or number of tails (Source/GenePictures.cs), each also lying downed.
# Wants both AFU mods subscribed (Better Gene Graphics Framework and AFU); they are turned on for the run only.
set -e
cd "$(dirname "$0")/.."
export M3AT_ADD_MODS="telardo.bettergenegraphicsframework jintuzilamian.gene.xenocosmetic"
export M3AT_GENES="AFU_HA_LongHairRabbitEar+AFU_BA_RabbitTail,AFU_HA_ShortHairRabbitEar+AFU_BA_LovelyRabbitTail,AFU_HA_LoverlyRabbitEar+AFU_BA_DeerTail,AFU_HA_DwarfRabbitEar+AFU_BA_LovelyCatTail,AFU_HA_DeerEar+AFU_BA_FoxTail,AFU_HA_LovelyDeerEar+AFU_BA_FluffyFoxTail,AFU_HA_GoblinEar+AFU_BA_SmoothLizardTail,AFU_HA_MerfolkEar+AFU_BA_SpikedLizardTail,AFU_HA_GnomeEar+AFU_BA_SnakeTail,AFU_HA_HalfDemonEar+AFU_BA_LovelyDevilTail,AFU_HA_ElfEar+AFU_BA_PigTail,AFU_HA_FoxEar+AFU_BA_NineTailedFox,AFU_HA_RatEar+AFU_BA_RatTail,AFU_HA_ShortHairFoxEar+AFU_BA_LionTail,AFU_HA_LoverlyCatEar,AFU_HA_CatEar,AFU_HA_LeopardCatEar,AFU_HA_SpikedHorn,AFU_HA_DemonHorn"
if [ "$2" = before ]; then
    export M3AT_NO_GENE_MODELS=1
elif [ "$2" = variants ]; then
    export M3AT_GENES_DOWN=1
    export M3AT_GENES="AFU_HA_LoverlyRabbitEar=LovelyRabbitEarA+AFU_BA_NineTailedFox=NineTailedFoxThreeA,AFU_HA_LoverlyRabbitEar=LovelyRabbitEarB+AFU_BA_NineTailedFox=NineTailedFoxFiveA,AFU_HA_LoverlyRabbitEar=LovelyRabbitEarC+AFU_BA_NineTailedFox=NineTailedFoxSevenA,AFU_HA_DwarfRabbitEar=DwarfRabbitEarB+AFU_BA_NineTailedFox=NineTailedFoxNineA,AFU_HA_FoxEar=FoxEarA+AFU_BA_SmoothLizardTail,AFU_HA_FoxEar=FoxEarB+AFU_BA_SpikedLizardTail,AFU_HA_FoxEar=FoxEarC+AFU_BA_SnakeTail,AFU_HA_GoblinEar=GoblinEarA+AFU_BA_RabbitTail,AFU_HA_GoblinEar=GoblinEarB+AFU_BA_LovelyDevilTail,AFU_HA_DeerEar=DeerEarChildA+AFU_BA_LionTail,AFU_HA_SpikedHorn=SpikedHornB+AFU_BA_PigTail,AFU_HA_DemonHorn=DemonHornA,AFU_HA_DemonHorn=DemonHornG,AFU_HA_DemonHorn=DemonHornK,AFU_HA_DemonHorn=DemonHornChildA"
fi
mkdir -p "$1"
exec ./autotest.sh modgenes --stills --out "$1"
