"""Puts an image file in place of a garment's own image, leaving everything else in the .glb as it is (mesh, UVs, skin,
weights, keys, extras such as own_weights or hem pins). No Blender needed.

    python3 anim_scripts/v2_main/swap_image.py <garment.glb> <image.png|.jpg> [out.glb]

Made for the v2 body (2026-12-04): the loop-cut garments came without images. paint_cloth.py --kind wrap gives each its own
UVs and an image in place (keeping the rest), carry_texture.py paints the old garment's image onto those UVs (writing it
beside its out .glb), and this puts that image into the painted garment, where place_textured.py would rebuild the file
and keep weights only for its coats.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glb_edit import Prim, image_of, read_glb, write

garment, picture = sys.argv[1], sys.argv[2]
out = sys.argv[3] if len(sys.argv) > 3 else garment
j, binary = read_glb(garment)
stem = os.path.splitext(os.path.basename(garment))[0]
nodes = [nd for nd in j['nodes'] if 'mesh' in nd]
nd = next((nd for nd in nodes if nd.get('name', '').lower() == stem.lower()), None) or \
    max(nodes, key=lambda nd: j['accessors'][j['meshes'][nd['mesh']]['primitives'][0]['attributes']['POSITION']]['count'])
prim = j['meshes'][nd['mesh']]['primitives'][0]
im = image_of(j, prim)
if im is None or 'bufferView' not in j['images'][im]:
    sys.exit('swap_image.py: %s has no image of its own in the file' % garment)
data = open(picture, 'rb').read()
j['images'][im]['mimeType'] = 'image/jpeg' if picture.lower().endswith(('.jpg', '.jpeg')) else 'image/png'
write(j, binary, Prim(j, binary, nd['mesh'], prim), out, image=(im, data))
print('SWAPPED %s: %s (%d bytes)' % (stem, os.path.basename(picture), len(data)))
