# The rig's animal parts (ears, tails, wings, horns): one list for every script that makes, imports, tidies or exports them.
# No bpy here, so it can be read anywhere.
#
# In the rig's .blend every part has the same structure, whoever draws it (a vanilla gene, another mod's gene, a race):
#   collection AnimalParts > Ears / Tails / Wings / Horns
#   <Look>_<Kind>        the mesh, named for what it looks like (Cat_Ears, Rat_Tail, Feather_Wing_L, Demon_Horns), kind last
#   <Look>_<Kind>_Rig    its armature, parented to a metarig bone (ears: Ear.L, Ear.L.001, ... / Ear.R, ...; tails and wings:
#                        Tail, Tail.001, ...). Horns have none: they are rigid, a mesh on the head bone.
#   m3at_file            the game file export_cat.py writes it to (in Models/chibi); variants are its shape keys,
#                        "<file>#<key>" in the game
#   m3at_used_by         a note of who draws it (genes, races), for whoever opens the .blend. The game goes by its own tables
#                        (Source/PartUsers.cs, GenePictures.cs), not by this.
# Which gene or race uses a part is the code's business (Source/PartUsers.cs), so a part made for a race is there for
# genes as well and the other way round (AFU's rat ears are Ratkin's, its fox ears Miho's).
#
# A game file has its mesh's name with the kind first, in lower case (file_for): Rat_Ears is ears_rat.txt,
# Rabbit_Small_Tail tail_rabbit_small.txt, Feather_Wing_L wing_feather_L.txt. Source/AnimalParts.cs names the same files;
# its OldNames and OLD_FILES here are the names they had before Dec 2026.

import os

COLLECTION = 'AnimalParts'
KIND_COLLECTIONS = {'ears': 'Ears', 'tail': 'Tails', 'wing': 'Wings', 'horns': 'Horns'}

# (mesh name, kind, game file, the mesh's and its rig's names before Dec 2026, who draws it)
PARTS = [
    ('Cat_Ears', 'ears', 'ears_cat.txt', 'Cat_Ears_Gene', 'Cat_Ears_Rig',
     'Ears_Cat gene; AFU cat ears. Keys: kiiro (Kiiro race, AFU lovely cat ears), maru (Maru race, AFU leopard cat ears)'),
    ('Pig_Ears', 'ears', 'ears_pig.txt', 'Pig_Ears_Gene', 'Pig_Ears_Rig', 'Ears_Pig gene'),
    ('Floppy_Ears', 'ears', 'ears_floppy.txt', 'Floppy_Ears_Gene', 'Floppy_Ears_Rig',
     'Ears_Floppy gene; War Dogs floppy, short and Maltese ears'),
    ('Rat_Ears', 'ears', 'ears_rat.txt', 'Ratkin_Ears_Race', 'Ratkin_Ears_Rig', 'Ratkin race; AFU rat ears'),
    ('Wolf_Ears', 'ears', 'ears_wolf.txt', 'Wolfein_Ears_Race', 'Wolfein_Ears_Rig', 'Wolfein race'),
    ('Fox_Ears', 'ears', 'ears_fox.txt', 'Miho_Ears_Race', 'Miho_Ears_Rig', 'Miho race; AFU fox and short-haired fox ears'),
    ('Rabbit_Ears', 'ears', 'ears_rabbit.txt', 'Gene_Rabbit_Ears_Race', 'Gene_Rabbit_Ears_Rig',
     'AFU rabbit ears: short-haired; keys shaggy (long-haired), lean (lovely), dwarf, fold/fold_right/fold_left (by picture)'),
    ('Deer_Ears', 'ears', 'ears_deer.txt', 'Gene_Deer_Ears_Race', 'Gene_Deer_Ears_Rig', 'AFU deer ears; key small (lovely deer ears)'),
    ('Goblin_Ears', 'ears', 'ears_goblin.txt', 'Gene_Goblin_Ears_Race', 'Gene_Goblin_Ears_Rig', 'AFU goblin ears'),
    ('Fin_Ears', 'ears', 'ears_fin.txt', 'Gene_Merfolk_Ears_Race', 'Gene_Merfolk_Ears_Rig', 'AFU merfolk ears'),
    ('Cat_Tail', 'tail', 'tail_cat.txt', 'Tail', 'Cat_Tail_Rig',
     'Tail_Smooth gene; Kiiro race; AFU cat tails'),
    ('Rat_Tail', 'tail', 'tail_rat.txt', 'Ratkin_Tail_Race', 'Ratkin_Tail_Rig', 'Ratkin race; AFU rat tail'),
    ('Wolf_Tail', 'tail', 'tail_wolf.txt', 'Wolfein_Tail_Race', 'Wolfein_Tail_Rig', 'Wolfein race'),
    ('Fox_Tail', 'tail', 'tail_fox.txt', 'Miho_Tail_Race', 'Miho_Tail_Rig',
     'Miho race; AFU fox, fluffy fox and nine-tailed fox tails'),
    ('Furry_Tail', 'tail', 'tail_furry.txt', None, None, 'Tail_Furry gene; War Dogs dog tail'),
    ('Maru_Tail', 'tail', 'tail_maru.txt', None, None, 'Maru race'),
    ('Rabbit_Tail', 'tail', 'tail_rabbit.txt', 'Gene_Rabbit_Tail_Race', 'Gene_Rabbit_Tail_Rig', 'AFU rabbit tail'),
    ('Rabbit_Small_Tail', 'tail', 'tail_rabbit_small.txt', 'Gene_Rabbit_Small_Tail_Race', 'Gene_Rabbit_Small_Tail_Rig',
     'AFU lovely rabbit tail'),
    ('Deer_Tail', 'tail', 'tail_deer.txt', 'Gene_Deer_Tail_Race', 'Gene_Deer_Tail_Rig', 'AFU deer tail'),
    ('Lion_Tail', 'tail', 'tail_lion.txt', 'Gene_Lion_Tail_Race', 'Gene_Lion_Tail_Rig', 'AFU lion tail'),
    ('Devil_Tail', 'tail', 'tail_devil.txt', 'Gene_Devil_Tail_Race', 'Gene_Devil_Tail_Rig', 'AFU lovely devil tail'),
    ('Pig_Tail', 'tail', 'tail_pig.txt', 'Gene_Pig_Tail_Race', 'Gene_Pig_Tail_Rig', 'AFU pig tail'),
    ('Lizard_Tail', 'tail', 'tail_lizard.txt', 'Gene_Lizard_Tail_Race', 'Gene_Lizard_Tail_Rig', 'AFU smooth lizard tail'),
    ('Lizard_Spiked_Tail', 'tail', 'tail_lizard_spiked.txt', 'Gene_Lizard_Spiked_Tail_Race', 'Gene_Lizard_Spiked_Tail_Rig',
     'AFU spiked lizard tail'),
    ('Snake_Tail', 'tail', 'tail_snake.txt', 'Gene_Snake_Tail_Race', 'Gene_Snake_Tail_Rig', 'AFU snake tail'),
    ('Feather_Wing_L', 'wing', 'wing_feather_L.txt', 'Milira_Wing_L_Race', 'Milira_Wing_L_Rig', 'Milira race (left wing)'),
    ('Feather_Wing_R', 'wing', 'wing_feather_R.txt', 'Milira_Wing_R_Race', 'Milira_Wing_R_Rig', 'Milira race (right wing)'),
    ('Membrane_Wing_L', 'wing', 'wing_membrane_L.txt', None, None, "other mods' bat, demon and dragon wing genes (GeneMatcher.cs, left wing)"),
    ('Membrane_Wing_R', 'wing', 'wing_membrane_R.txt', None, None, "other mods' bat, demon and dragon wing genes (GeneMatcher.cs, right wing)"),
    ('Spiked_Horns', 'horns', 'horns_spiked.txt', 'Gene_Horns_Spiked', None, 'AFU spiked horns'),
    ('Spiked_Right_Horns', 'horns', 'horns_spiked_right.txt', 'Gene_Horns_Spiked_Right', None, 'AFU spiked horns (one-sided pictures)'),
    ('Demon_Horns', 'horns', 'horns_demon.txt', 'Gene_Horns_Demon', None,
     'AFU demon horns; keys back, ram, sickle, young (by picture)'),
    ('Antlers_Horns', 'horns', 'horns_antlers.txt', 'Gene_Horns_Antlers', None, 'AFU deer ears (an adult picture)'),
    ('Mini_Horns', 'horns', 'horns_mini.txt', None, None, 'Headbone_MiniHorns gene'),
    ('Center_Horns', 'horns', 'horns_center.txt', None, None, 'Headbone_CenterHorn gene'),
    ('Antlers_Small_Horns', 'horns', 'horns_antlers_small.txt', 'Gene_Horns_Antlers_Small', None, 'AFU lovely deer ears (an adult picture)'),
]
# Game files' (and the snake tail's image's) names before Dec 2026, which a rig not yet tidied may still carry.
OLD_FILES = {
    'ears.txt': 'ears_cat.txt',
    'race_ratkin_ears.txt': 'ears_rat.txt',
    'race_wolfein_ears.txt': 'ears_wolf.txt',
    'race_miho_ears.txt': 'ears_fox.txt',
    'gene_rabbit_ears.txt': 'ears_rabbit.txt',
    'gene_deer_ears.txt': 'ears_deer.txt',
    'gene_goblin_ears.txt': 'ears_goblin.txt',
    'gene_merfolk_ears.txt': 'ears_fin.txt',
    'tail.txt': 'tail_cat.txt',
    'race_ratkin_tail.txt': 'tail_rat.txt',
    'race_wolfein_tail.txt': 'tail_wolf.txt',
    'race_miho_tail.txt': 'tail_fox.txt',
    'gene_rabbit_tail.txt': 'tail_rabbit.txt',
    'gene_rabbit_small_tail.txt': 'tail_rabbit_small.txt',
    'gene_deer_tail.txt': 'tail_deer.txt',
    'gene_lion_tail.txt': 'tail_lion.txt',
    'gene_devil_tail.txt': 'tail_devil.txt',
    'gene_pig_tail.txt': 'tail_pig.txt',
    'gene_lizard_tail.txt': 'tail_lizard.txt',
    'gene_lizard_spiked_tail.txt': 'tail_lizard_spiked.txt',
    'gene_snake_tail.txt': 'tail_snake.txt',
    'race_milira_wing_L.txt': 'wing_feather_L.txt',
    'race_milira_wing_R.txt': 'wing_feather_R.txt',
    'gene_snake_tail.png': 'tail_snake.png',
}
BY_NAME = {p[0]: p for p in PARTS}
BY_FILE = {p[2]: p for p in PARTS}
# The parts made as copies of the cat ears and reshaped by hand (import_race_parts.py's copy_cat_ears).
CAT_EAR_COPIES = ('Rat_Ears', 'Wolf_Ears')


def file_for(name):
    """The game file a mesh name stands for: its kind first, the rest in lower case, a side (L, R) last."""
    words = name.split('_')
    side = '_' + words.pop() if words[-1] in ('L', 'R') else ''
    kind = words.pop().lower()
    return '%s_%s%s.txt' % (kind, '_'.join(words).lower(), side)


def current_file(file):
    return OLD_FILES.get(file, file)


def made_in_blend(path):
    """Whether a game file was written from the rig (export_cat.py's header), so a make script should leave it alone."""
    if not os.path.exists(path):
        return False
    with open(path) as f:
        return '(anim_scripts/export_cat.py)' in f.readline()


def rig_name(name):
    return name + '_Rig'


def old_names(name):
    p = BY_NAME.get(name)
    return (p[3], p[4]) if p else (None, None)


def find(objects, name):
    """The object named so, or the part's (or its rig's) old name in a rig not yet tidied (tidy_animal_parts.py)."""
    o = objects.get(name)
    if o is not None:
        return o
    for p in PARTS:
        if name == p[0]:
            return objects.get(p[3]) if p[3] else None
        if name == rig_name(p[0]) and p[4]:
            return objects.get(p[4])
    return None
