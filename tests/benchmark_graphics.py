"""Reproducible, offline comparison using original synthetic artwork.

Run: python tests/benchmark_graphics.py
Measures the RGB error against a known 2x reference (common opaque pixels).
Neither the reference nor its reduced version is an existing game asset.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from graphic_enhancer import METHODS, filter_frame

COLORS=[(0,0,0,0),(24,38,51,255),(65,123,142,255),(96,155,167,255),
        (150,202,193,255),(225,162,82,255),(247,222,155,255),(145,85,113,255)]
PALETTE=bytes(c for color in COLORS for c in color)+bytes((256-len(COLORS))*4)
PAL=np.frombuffer(PALETTE,np.uint8).reshape(256,4)


def original_cases():
    # Two stylized original characters with diagonal edges and small details.
    shard=Image.new("L",(48,48));d=ImageDraw.Draw(shard)
    d.polygon([(24,3),(43,17),(39,37),(24,45),(6,33),(5,17)],fill=1)
    d.polygon([(24,6),(39,18),(36,34),(24,40),(10,32),(9,18)],fill=2)
    d.polygon([(24,6),(37,18),(24,29),(11,18)],fill=3)
    d.polygon([(24,8),(31,17),(24,24),(17,17)],fill=4)
    d.ellipse((14,28,19,33),fill=5);d.ellipse((28,28,33,33),fill=6)
    d.rectangle((22,34,25,36),fill=0)
    lantern=Image.new("L",(48,48));d=ImageDraw.Draw(lantern)
    d.ellipse((4,5,43,43),fill=1)
    d.ellipse((8,9,39,39),fill=7)
    d.polygon([(24,10),(34,22),(24,35),(14,22)],fill=5)
    d.polygon([(24,13),(30,22),(24,32),(18,22)],fill=6)
    d.rectangle((20,4,27,9),fill=2)
    yield "cristal indexado","indexed",np.asarray(shard)
    yield "farol indexado","indexed",np.asarray(lantern)
    # Continuous colours and fine detail, still a single isolated original.
    yy,xx=np.mgrid[0:48,0:48]
    radius=np.sqrt(((xx-24)/20)**2+((yy-24)/18)**2)
    alpha=np.clip((1-radius)*18,0,1)
    glow=np.exp(-((xx-17)**2+(yy-16)**2)/125)
    rgb=np.stack([52+160*glow,85+130*glow,116+112*glow],axis=2)
    smooth=np.dstack((rgb,np.round(alpha*255))).astype(np.uint8)
    smooth[smooth[:,:,3]==0]=0
    yield "esfera RGBA","rgba",smooth
    # Fine diagonal stripes on an otherwise smooth body.
    striped=smooth.copy()
    mask=(alpha>=1)&(((xx+yy)//3)%3==0)
    striped[mask,:3]=np.clip(striped[mask,:3].astype(int)+[50,25,-35],0,255)
    yield "esfera con vetas RGBA","rgba",striped


def run_benchmark():
    rows=[]
    for name,kind,reference in original_cases():
        mode="L" if kind=="indexed" else "RGBA"
        # Decimate high-resolution designs without blending palette indices.
        small=Image.fromarray(reference,mode).resize((24,24),Image.Resampling.NEAREST)
        truth=PAL[reference] if kind=="indexed" else reference
        near_raw=filter_frame(kind,24,24,small.tobytes(),PALETTE,"nearest")[2]
        baseline=np.frombuffer(near_raw,np.uint8).reshape(reference.shape)
        baseline=PAL[baseline] if kind=="indexed" else baseline
        # Identical comparison region for every algorithm.
        visible=(truth[:,:,3]>=128)&(baseline[:,:,3]>=128)
        row={"case":name,"bank":kind,"compared_pixels":int(visible.sum()),"methods":{}}
        for method in METHODS:
            _,_,out=filter_frame(kind,24,24,small.tobytes(),PALETTE,method)
            arr=np.frombuffer(out,np.uint8).reshape(reference.shape)
            arr=PAL[arr] if kind=="indexed" else arr
            error=np.abs(arr[visible,:3].astype(float)-truth[visible,:3])
            row["methods"][method]={
                "rgb_mae":round(float(error.mean()),4),
                "alpha_identical":bool(np.array_equal(arr[:,:,3],baseline[:,:,3])),
                "changed_pixels":int(np.any(arr!=baseline,axis=2).sum()),
            }
        rows.append(row)
    averages={kind:{method:round(float(np.mean([r["methods"][method]["rgb_mae"]
                                 for r in rows if r["bank"]==kind])),4)
                    for method in METHODS} for kind in ("indexed","rgba")}
    return {"cases":rows,"mean_error_by_bank":averages}


if __name__=="__main__":
    print(json.dumps(run_benchmark(),ensure_ascii=False,indent=2))
