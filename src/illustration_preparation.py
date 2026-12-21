"""Preparación gráfica del motor de ilustraciones ya autorizadas.

Comparte únicamente filtros raster con el tratamiento de SPR existentes.
"""
import numpy as np
from PIL import Image

from pixel_filters import filter_frame, DEFAULT_METHOD


def prepare_illustration(image):
    """Mejora automática antes del rig, solo para una referencia ya validada.

    Amplía únicamente una figura pequeña. Se compara con nearest; si no hay
    diferencias el resultado es equivalente a una ampliación normal.
    Las referencias de resolución suficiente no precisan otro escalado.
    """
    image=image.convert("RGBA")
    before=list(image.size)
    report={"method":"native_resolution","label":"Resolución nativa; sin ampliación innecesaria",
            "source_dimensions":before,"changed_pixels_vs_nearest":0,"alpha_preserved":True}
    if max(image.size)<=64:
        w,h=image.size
        raw=image.tobytes()
        nw,nh,pix=filter_frame("rgba",w,h,raw,b"",DEFAULT_METHOD)
        near=filter_frame("rgba",w,h,raw,b"","nearest")[2]
        changed=int(np.any(np.frombuffer(pix,np.uint8).reshape(-1,4)!=
                           np.frombuffer(near,np.uint8).reshape(-1,4),axis=1).sum())
        image=Image.frombytes("RGBA",(nw,nh),pix)
        report.update(method=DEFAULT_METHOD,label="Bordes adaptativos 2x antes del rig",
                      changed_pixels_vs_nearest=changed)
    report["prepared_dimensions"]=list(image.size)
    return image,report
