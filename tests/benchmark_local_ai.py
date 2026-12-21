"""Comparación offline con dibujos originales. Ejecutar python tests/benchmark_local_ai.py."""
import sys
import json
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from local_superres import (_load_pixel, learned_indices, _network, _neural_rgb)
from pixel_filters import _scale2x,filter_frame
from benchmark_graphics import original_cases, PALETTE
import train_pixel_shape as training

def benchmark():
    model=_load_pixel(ROOT/"MODELOS_IA"/"pixel_shape_model.npz")
    alpha=np.full(256,255,np.uint8);alpha[0]=0
    report={}
    for f in (2,4):
        rows=[]
        # Semilla independiente de las 2200 figuras de entrenamiento.
        training.R=np.random.default_rng(42)
        for ref in training.cases(200):
            a=np.asarray(Image.fromarray(ref).resize((48//f,48//f),Image.Resampling.NEAREST))
            near=np.repeat(np.repeat(a,f,0),f,1)
            base=_scale2x(a);base=base if f==2 else _scale2x(base)
            base=np.where((base==0)==(near==0),base,near)
            out=learned_indices(a,f,model,alpha)
            rows.append([float(np.mean(base!=ref)),float(np.mean(out!=ref))])
        base,ai=np.mean(rows,axis=0)
        report[f"pixel_{f}x"]={"scale2x_error":float(base),"learned_error":float(ai),
                                "relative_error_reduction":float(1-ai/base)}
    import cv2
    if hasattr(cv2,"dnn_superres"):
        cv2.setNumThreads(2)
        def composite(a):
            ratio=a[:,:,3:4]/255.
            return a[:,:,:3]*ratio+np.array([45,52,60])*(1-ratio)
        for size in (12,24):
            factor=48//size
            net=_network(ROOT/"MODELOS_IA"/f"ESPCN_x{factor}.pb",factor,
                         cv2.dnn.DNN_BACKEND_OPENCV,cv2.dnn.DNN_TARGET_CPU)
            for name,kind,ref in original_cases():
                if kind!="rgba":continue
                a=np.asarray(Image.fromarray(ref).resize((size,size),Image.Resampling.NEAREST))
                base=filter_frame("rgba",size,size,a.tobytes(),PALETTE,"soft")[2]
                base=np.frombuffer(base,np.uint8).reshape(size*2,size*2,4)
                base=np.asarray(Image.fromarray(base).resize((48,48),Image.Resampling.NEAREST))
                out=_neural_rgb(net,a,factor)
                err=lambda b:float(np.abs(composite(b)-composite(ref)).mean())
                report[f"{name}_{size}"]={"soft_mae":err(base),"espcn_mae":err(out)}
    return report

if __name__=="__main__":
    print(json.dumps(benchmark(),ensure_ascii=False,indent=2))
