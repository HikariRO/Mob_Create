"""Entrenamiento reproducible del modelo de vecindad; solo formas sintéticas originales.
No se ejecuta en el programa ni usa datos de ENTRADA.
"""
import numpy as np
from PIL import Image,ImageDraw
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from local_superres import patch_keys
# Generate original random geometric pixel-art figures, no game assets.
R=np.random.default_rng(20261221)

def cases(n):
 for _ in range(n):
  a=Image.new('L',(48,48));d=ImageDraw.Draw(a);x,y=R.integers(3,10,2);r,b=R.integers(38,46,2)
  # silhouette with shaded outline and inset; varied rounded, polygon, capsule, irregular shape
  typ=int(R.integers(0,4)); c=list(map(int,R.choice(np.arange(1,20),size=7,replace=False)))
  def shape(box,col,t):
   x,y,r,b=box; cx=(x+r)//2;cy=(y+b)//2
   if t==0:d.ellipse(box,fill=col)
   elif t==1:d.rounded_rectangle(box,radius=int(R.integers(4,10)),fill=col)
   elif t==2:d.polygon([(cx,y),(r,cy-int(R.integers(0,5))),(r-3,b-5),(cx,b),(x+3,b-6),(x,cy)],fill=col)
   else:d.polygon([(x+int(R.integers(0,9)),y),(r-4,y+2),(r,cy),(r-6,b),(x+4,b-2),(x,cy)],fill=col)
  shape((x,y,r,b),c[0],typ);shape((x+3,y+3,r-3,b-3),c[1],typ)
  # contrasting diagonal shading + details all within silhouette
  mask=np.asarray(a).copy(); x1=int(R.integers(x+5,(x+r)//2+2));y1=int(R.integers(y+5,(y+b)//2+2));
  d.polygon([(x1,y1),(min(r-4,x1+int(R.integers(6,17))),y+4),(r-5,(y+b)//2),(x+5,(y+b)//2+int(R.integers(-4,8)))],fill=c[2])
  for j in range(int(R.integers(1,5))):
   xx=int(R.integers(x+4,r-6)); yy=int(R.integers(y+4,b-6));rr=int(R.integers(2,7))
   (d.ellipse if j%2==0 else d.rectangle)((xx,yy,xx+rr,yy+rr),fill=c[3+j%3])
  if R.random()<0.4:
   # small transparent hole
   xx=(x+r)//2;yy=(y+b)//2;d.rectangle((xx,yy,xx+2,yy+3),fill=0)
  z=np.asarray(a).copy();z[mask==0]=0; yield z

def train(output,n=2200):
 tables={2:{},4:{}}
 for i,hi in enumerate(cases(n)):
  for f in (2,4):
   lo=np.asarray(Image.fromarray(hi,'L').resize((48//f,48//f),Image.Resampling.NEAREST));keys,canon,win,_=patch_keys(lo)
   targets=hi.reshape(48//f,f,48//f,f).transpose(0,2,1,3).reshape(-1,f*f)
   classes=np.repeat(canon[:,4:5],f*f,axis=1)
   for j in range(9):classes=np.where(targets==win[:,j:j+1],canon[:,j:j+1],classes)
   # account for absent transparent in patch; if no matching target uses center
   # accumulate per unique key in image via flat bincount
   uniq,inv=np.unique(keys,return_inverse=True)
   dims=f*f
   count=np.bincount((inv[:,None]*dims*10+np.arange(dims)[None,:]*10+classes).ravel(),minlength=len(uniq)*dims*10).reshape(-1,dims,10)
   table=tables[f]
   for k,c in zip(uniq,count):
    if int(k) in table:table[int(k)]+=c.astype(np.int32)
    else:table[int(k)]=c.astype(np.int32)
  if (i+1)%500==0:print('trained',i+1,len(tables[2]),len(tables[4]),flush=True)
 out={}
 for f,table in tables.items():
  ks=np.array(sorted(table),np.uint64); c=np.stack([table[int(k)] for k in ks]);p=c.argmax(2).astype(np.uint8);total=c.sum(2);conf=np.round(c.max(2)/np.maximum(total,1)*255).astype(np.uint8)
  out.update({f'keys{f}':ks,f'pred{f}':p,f'conf{f}':conf,f'count{f}':total[:,0].astype(np.int32)})
 np.savez_compressed(output,**out)
 print('saved')

if __name__=="__main__":
 import argparse
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("output",type=Path,help="Archivo NPZ de salida (no sustituir los pesos distribuidos sin revisar SHA)")
 train(parser.parse_args().output)
