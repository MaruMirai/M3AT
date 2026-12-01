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
#                        (Source/CatEars.cs, CatTail.cs, TunedGenes.cs, GenePictures.cs, RaceTails.cs), not by this.
# Which gene or race uses a part is the code's business, so a part made for a race is there for genes as well and the
# other way round (AFU's rat ears are Ratkin's, its fox ears Miho's).
#
# The game files keep their old names (ears.txt, race_ratkin_ears.txt, gene_rabbit_ears.txt, horns_demon.txt), which
# the game's tables refer to.

COLLECTION = 'AnimalParts'
KIND_COLLECTIONS = {'ears': 'Ears', 'tail': 'Tails', 'wing': 'Wings', 'horns': 'Horns'}

# (mesh name, kind, game file, the mesh's and its rig's names before Dec 2026, who draws it)
PARTS = [
    ('Cat_Ears', 'ears', 'ears.txt', 'Cat_Ears_Gene', 'Cat_Ears_Rig',
     'Ears_Cat gene; AFU cat ears. Keys: kiiro (Kiiro race, AFU lovely cat ears), maru (AFU leopard cat ears)'),
    ('Pig_Ears', 'ears', 'ears_pig.txt', 'Pig_Ears_Gene', 'Pig_Ears_Rig', 'Ears_Pig gene'),
    ('Floppy_Ears', 'ears', 'ears_floppy.txt', 'Floppy_Ears_Gene', 'Floppy_Ears_Rig',
     'Ears_Floppy gene; War Dogs floppy, short and Maltese ears'),
    ('Rat_Ears', 'ears', 'race_ratkin_ears.txt', 'Ratkin_Ears_Race', 'Ratkin_Ears_Rig', 'Ratkin race; AFU rat ears'),
    ('Wolf_Ears', 'ears', 'race_wolfein_ears.txt', 'Wolfein_Ears_Race', 'Wolfein_Ears_Rig', 'Wolfein race'),
    ('Fox_Ears', 'ears', 'race_miho_ears.txt', 'Miho_Ears_Race', 'Miho_Ears_Rig', 'Miho race; AFU fox and short-haired fox ears'),
    ('Rabbit_Ears', 'ears', 'gene_rabbit_ears.txt', 'Gene_Rabbit_Ears_Race', 'Gene_Rabbit_Ears_Rig',
     'AFU rabbit ears: short-haired; keys shaggy (long-haired), lean (lovely), dwarf, fold/fold_right/fold_left (by picture)'),
    ('Deer_Ears', 'ears', 'gene_deer_ears.txt', 'Gene_Deer_Ears_Race', 'Gene_Deer_Ears_Rig', 'AFU deer ears; key small (lovely deer ears)'),
    ('Goblin_Ears', 'ears', 'gene_goblin_ears.txt', 'Gene_Goblin_Ears_Race', 'Gene_Goblin_Ears_Rig', 'AFU goblin ears'),
    ('Fin_Ears', 'ears', 'gene_merfolk_ears.txt', 'Gene_Merfolk_Ears_Race', 'Gene_Merfolk_Ears_Rig', 'AFU merfolk ears'),
    ('Cat_Tail', 'tail', 'tail.txt', 'Tail', 'Cat_Tail_Rig',
     'Tail_Smooth gene (Tail_Furry is tail_furry.txt, made from Wolf_Tail by make_fluffy_tail.py); AFU cat tails'),
    ('Rat_Tail', 'tail', 'race_ratkin_tail.txt', 'Ratkin_Tail_Race', 'Ratkin_Tail_Rig', 'Ratkin race; AFU rat tail'),
    ('Wolf_Tail', 'tail', 'race_wolfein_tail.txt', 'Wolfein_Tail_Race', 'Wolfein_Tail_Rig', 'Wolfein race'),
    ('Fox_Tail', 'tail', 'race_miho_tail.txt', 'Miho_Tail_Race', 'Miho_Tail_Rig',
     'Miho race; AFU fox, fluffy fox and nine-tailed fox tails'),
    ('Rabbit_Tail', 'tail', 'gene_rabbit_tail.txt', 'Gene_Rabbit_Tail_Race', 'Gene_Rabbit_Tail_Rig', 'AFU rabbit tail'),
    ('Small_Rabbit_Tail', 'tail', 'gene_rabbit_small_tail.txt', 'Gene_Rabbit_Small_Tail_Race', 'Gene_Rabbit_Small_Tail_Rig',
     'AFU lovely rabbit tail'),
    ('Deer_Tail', 'tail', 'gene_deer_tail.txt', 'Gene_Deer_Tail_Race', 'Gene_Deer_Tail_Rig', 'AFU deer tail'),
    ('Lion_Tail', 'tail', 'gene_lion_tail.txt', 'Gene_Lion_Tail_Race', 'Gene_Lion_Tail_Rig', 'AFU lion tail'),
    ('Devil_Tail', 'tail', 'gene_devil_tail.txt', 'Gene_Devil_Tail_Race', 'Gene_Devil_Tail_Rig', 'AFU lovely devil tail'),
    ('Pig_Tail', 'tail', 'gene_pig_tail.txt', 'Gene_Pig_Tail_Race', 'Gene_Pig_Tail_Rig', 'AFU pig tail'),
    ('Lizard_Tail', 'tail', 'gene_lizard_tail.txt', 'Gene_Lizard_Tail_Race', 'Gene_Lizard_Tail_Rig', 'AFU smooth lizard tail'),
    ('Spiked_Lizard_Tail', 'tail', 'gene_lizard_spiked_tail.txt', 'Gene_Lizard_Spiked_Tail_Race', 'Gene_Lizard_Spiked_Tail_Rig',
     'AFU spiked lizard tail'),
    ('Snake_Tail', 'tail', 'gene_snake_tail.txt', 'Gene_Snake_Tail_Race', 'Gene_Snake_Tail_Rig', 'AFU snake tail'),
    ('Feather_Wing_L', 'wing', 'race_milira_wing_L.txt', 'Milira_Wing_L_Race', 'Milira_Wing_L_Rig', 'Milira race (left wing)'),
    ('Feather_Wing_R', 'wing', 'race_milira_wing_R.txt', 'Milira_Wing_R_Race', 'Milira_Wing_R_Rig', 'Milira race (right wing)'),
    ('Spiked_Horns', 'horns', 'horns_spiked.txt', 'Gene_Horns_Spiked', None, 'AFU spiked horns'),
    ('Spiked_Horn_Right', 'horns', 'horns_spiked_right.txt', 'Gene_Horns_Spiked_Right', None, 'AFU spiked horns (one-sided pictures)'),
    ('Demon_Horns', 'horns', 'horns_demon.txt', 'Gene_Horns_Demon', None,
     'AFU demon horns; keys back, ram, sickle, young (by picture)'),
    ('Antler_Horns', 'horns', 'horns_antlers.txt', 'Gene_Horns_Antlers', None, 'AFU antlers'),
    ('Small_Antler_Horns', 'horns', 'horns_antlers_small.txt', 'Gene_Horns_Antlers_Small', None, 'AFU small antlers'),
]
BY_NAME = {p[0]: p for p in PARTS}
BY_FILE = {p[2]: p for p in PARTS}
# The parts made as copies of the cat ears and reshaped by hand (import_race_parts.py's copy_cat_ears).
CAT_EAR_COPIES = ('Rat_Ears', 'Wolf_Ears')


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
            return objects.get(p[3])
        if name == rig_name(p[0]) and p[4]:
            return objects.get(p[4])
    return None
