import sys, json
from PIL import Image, ImageDraw
rows=sys.argv[2].split(','); out=sys.argv[1]; prefixes=sys.argv[3:]
angs=[0,45,90,120,145]; W=260
img=Image.new('RGB',(W*len(angs),W*len(rows)*len(prefixes)+20*len(prefixes)),'white'); d=ImageDraw.Draw(img); y0=0
for p in prefixes:
    M=json.load(open(p+'_marks.json')); d.text((5,y0+4),p.split('/')[-1],fill='black'); y0+=20
    for r in rows:
        for k,a in enumerate(angs):
            im=Image.open(f'{p}_{a}_{r}.png').convert('RGB'); dd=ImageDraw.Draw(im)
            for name,col in [('A',(255,80,80)),('B',(60,160,255))]:
                for u,v in M[f'{a}_{r}'][name]: x,y=u*520,(1-v)*520; dd.ellipse((x-4,y-4,x+4,y+4),fill=col)
            img.paste(im.resize((W,W)),(k*W,y0))
        y0+=W
img.save(out)
