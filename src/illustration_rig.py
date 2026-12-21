"""Rig 2D local para una ilustración propia/reutilizable de una criatura original.

La silueta alfa y el arquetipo proponen articulaciones aproximadas. Un campo
de deformación suave combina movimientos independientes de las partes, sin
cortar la imagen en rectángulos ni importar el dibujo de la plantilla ACT.
Una vista no contiene geometría 3D: las demás son proyecciones 2D aproximadas.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from hikariro_toolkit import parse_act
from procedural_creatures import Pose, _pose

CANVAS = (224,224)
ANCHOR = (112,164)
ENGINE = "illustration_soft_rig_v3_adaptive_texture"
# Recuperar el límite de textura del motor antiguo sin aumentar celdas ACT/SPR.
MAX_REFERENCE_SIDE = 128


def texture_mode(image):
    """Distinguir pixel art de una ilustración antialias; heurística conservadora."""
    rgba=np.asarray(image.convert("RGBA"))
    alpha=rgba[:,:,3]
    visible=alpha>0
    if not visible.any():
        return "illustration"
    # Una ilustración antialias o con muchos matices necesita interpolación.
    if np.any((alpha>0)&(alpha<255)):
        return "illustration"
    colors=np.unique(rgba[visible,:3],axis=0)
    return "pixel_art" if len(colors)<=64 and max(image.size)<=128 else "illustration"


def sample_texture(raw,mx,my,mode):
    """Recuperar el muestreo exacto del motor clásico para pixel art.

    En ilustraciones, usar cúbico solo en interior opaco y lineal en
    transparencia. Ambos muestrean la textura original, no dos remuestreos
    consecutivos; el alpha lineal evita halos de la interpolación cúbica.
    """
    if mode=="pixel_art":
        return cv2.remap(raw,mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT)
    linear=cv2.remap(raw,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
    cubic=cv2.remap(raw,mx,my,cv2.INTER_CUBIC,borderMode=cv2.BORDER_CONSTANT)
    mask=(linear[:,:,3]>=.999)&(cubic[:,:,3]>=.999)
    # Acotar los lóbulos de la interpolación al rango válido premultiplicado.
    color=np.clip(cubic[:,:,:3],0,linear[:,:,3:4])
    linear[:,:,:3]=np.where(mask[:,:,None],color,linear[:,:,:3])
    return linear



def restore_interior_detail(rgb,alpha,amount=.35):
    """Recuperar contraste de textura tras deformar una ilustración original.

    Filtro local conservador, solo en interior opaco. No modifica alfa,
    no añade contornos y limita cada canal al rango de colores vecinos.
    """
    opaque=cv2.erode((alpha>=.98).astype(np.uint8),np.ones((3,3),np.uint8))>0
    if not np.any(opaque):return rgb
    blur=cv2.GaussianBlur(rgb,(3,3),.65,borderType=cv2.BORDER_REPLICATE)
    low=cv2.erode(rgb,np.ones((3,3),np.uint8))
    high=cv2.dilate(rgb,np.ones((3,3),np.uint8))
    enhanced=np.clip(rgb+amount*(rgb-blur),low,high)
    return np.where(opaque[:,:,None],enhanced,rgb)

class IllustrationUnavailable(RuntimeError):
    """Una referencia no permite generar un rig utilizable."""


@dataclass(frozen=True)
class Joint:
    name: str
    role: str
    side: int
    pivot: tuple[float,float]
    tip: tuple[float,float]
    support_px: int


# Las coordenadas normalizadas son hipótesis propias por tipo de movimiento;
# se corrigen a la región opaca real. No son puntos de criaturas conocidas.
# (nombre, rol, lado, pivote, extremo, anchura relativa de influencia)
def _limb_specs(kind,wide):
    head=("cabeza","head",0,(.50,.34),(.50,.07),.19)
    if kind=="quadruped":
        if wide:
            head=("cabeza","head",0,(.30,.44),(.10,.27),.15)
            return [head,("cola","tail",1,(.78,.53),(.96,.43),.10),
                    *[(f"pata {i+1}","leg",(-1 if i%2==0 else 1),(x,.66),(x,.96),.10)
                      for i,x in enumerate((.20,.40,.65,.83))]]
        return [head,("pata izquierda","leg",-1,(.29,.62),(.20,.95),.12),
                ("pata derecha","leg",1,(.71,.62),(.80,.95),.12)]
    if kind=="flying":
        return [head,("ala izquierda","wing",-1,(.38,.49),(.06,.32),.15),
                ("ala derecha","wing",1,(.62,.49),(.94,.32),.15),
                ("cola","tail",0,(.50,.66),(.50,.94),.14)]
    if kind=="floating":
        return [("aleta izquierda","fin",-1,(.38,.50),(.06,.61),.13),
                ("aleta derecha","fin",1,(.62,.50),(.94,.61),.13),
                ("apéndice inferior","tail",0,(.50,.66),(.50,.94),.16)]
    if kind=="jumping":
        return [("apoyo izquierdo","leg",-1,(.32,.69),(.18,.95),.14),
                ("apoyo derecho","leg",1,(.68,.69),(.82,.95),.14),
                ("zona superior","head",0,(.50,.38),(.50,.10),.18)]
    return [head,("brazo izquierdo","arm",-1,(.33,.38),(.08,.70),.15),
            ("brazo derecho","arm",1,(.67,.38),(.92,.70),.15),
            ("pierna izquierda","leg",-1,(.39,.66),(.26,.97),.13),
            ("pierna derecha","leg",1,(.61,.66),(.74,.97),.13)]


def _smoothstep(a):
    t=np.clip(a,0,1)
    return t*t*(3-2*t)


class IllustrationRig:
    """Anclajes y pesos estimados en la silueta, no reconocimiento anatómico."""
    def __init__(self,image,kind,native_direction=0,texture=None):
        self.kind=kind
        self.native_direction=int(native_direction)%8
        image=image.convert("RGBA")
        bbox=image.getchannel("A").getbbox()
        if bbox is None:
            raise ValueError("Ilustración sin figura visible.")
        image=image.crop(bbox)
        if min(image.size)<4:
            raise ValueError("La figura es demasiado pequeña para sugerir articulaciones.")
        self.texture_mode=texture or texture_mode(image)
        image.thumbnail((MAX_REFERENCE_SIDE,MAX_REFERENCE_SIDE),
                        Image.Resampling.NEAREST if self.texture_mode=="pixel_art" else Image.Resampling.LANCZOS)
        w,h=image.size
        self.design_size=(w,h)
        self.bottom=ANCHOR[1]-(12 if kind in {"flying","floating"} else 0)
        left=ANCHOR[0]-w//2;top=self.bottom-h
        self.bounds=(left,top,w,h)
        # PNG aislado: descartar mosaicos/hojas de sprites sin un cuerpo principal.
        source_alpha=np.asarray(image.getchannel("A"))
        silhouette=(source_alpha>=96).astype(np.uint8)
        count,labels,stats,_=cv2.connectedComponentsWithStats(silhouette,8)
        areas=stats[1:,cv2.CC_STAT_AREA]
        total=int(areas.sum())
        if total<12 or not len(areas):
            raise ValueError("No hay una figura suficientemente visible para el rig.")
        if int(areas.max()) < .55*total:
            raise ValueError("La imagen contiene figuras separadas; se necesita una sola criatura aislada.")
        self.base=Image.new("RGBA",CANVAS)
        self.base.alpha_composite(image,(left,top))
        raw=np.asarray(self.base,dtype=np.float32)/255
        raw[:,:,:3]*=raw[:,:,3:4]
        self.raw=np.ascontiguousarray(raw)
        self.yy,self.xx=np.mgrid[0:CANVAS[1],0:CANVAS[0]].astype(np.float32)
        opaque=raw[:,:,3]>=.38
        ys,xs=np.nonzero(opaque)
        visible_points=np.column_stack((xs,ys)).astype(np.float32)
        diag=math.hypot(w,h)
        self.joints=[]
        weights=[]

        def snap(point):
            px,py=left+point[0]*(w-1),top+point[1]*(h-1)
            dist=(visible_points[:,0]-px)**2+(visible_points[:,1]-py)**2
            idx=int(np.argmin(dist))
            if dist[idx]>(.22*diag)**2:
                return None
            return tuple(float(v) for v in visible_points[idx])

        for name,role,side,pivot,target,radius in _limb_specs(kind,w/h>=1.20):
            p,t=snap(pivot),snap(target)
            if p is None or t is None:
                continue
            vx,vy=t[0]-p[0],t[1]-p[1]
            length=math.hypot(vx,vy)
            if length<max(4,.10*min(w,h)):
                continue
            dx,dy=self.xx-p[0],self.yy-p[1]
            along=(dx*vx+dy*vy)/(length*length)
            lateral=(-dx*vy+dy*vx)/length
            sigma=max(2.5,radius*min(w,h))
            # Se preserva el apoyo junto al pivote. La influencia aumenta
            # hacia el extremo y se desvanece fuera de la zona anatómica.
            weight=(_smoothstep(along/.85)*_smoothstep((2.1-along)/.8)*
                    np.exp(-.5*(lateral/sigma)**2)).astype(np.float32)
            support=int(np.count_nonzero((weight>.32)&opaque))
            if support<max(5,int(total*.012)):
                continue
            self.joints.append(Joint(name,role,side,p,t,support))
            weights.append(weight)
        if weights:
            weights=np.stack(weights)
            # Cada zona se mueve de manera independiente, con mezcla suave
            # si dos articulaciones se aproximan. El resto es el torso.
            self.weights=weights/np.maximum(1,weights.sum(axis=0))
        else:
            self.weights=np.empty((0,*self.xx.shape),np.float32)

    def metadata(self):
        return {"engine":ENGINE,"archetype":self.kind,"native_direction":self.native_direction,
                "reference_dimensions":list(self.design_size),
                "parts":[{"name":j.name,"role":j.role,"pivot":list(j.pivot),
                          "tip":list(j.tip),"support_px":j.support_px} for j in self.joints],
                "body": "zona central no deformada por articulaciones",
                "texture_sampling":"adaptive_single_pass_premultiplied_rgba",
                "texture_mode":self.texture_mode,
                "texture_detail":"original_colors" if self.texture_mode=="pixel_art" else "cubic_opaque_linear_edges",
                "confidence":"heuristic" if len(self.joints)>=2 else "body_only",
                "native_directions":[self.native_direction],
                "approximate_directions":[d for d in range(8) if d!=self.native_direction],
                "limitation":"Anclajes estimados por máscara y arquetipo; no detecta anatomía semántica ni reconstruye partes ocultas."}

    @staticmethod
    def _motion(joint,pose):
        side=joint.side or 1
        role=joint.role
        if role=="leg":
            return 15*pose.step*side-7*pose.crouch*side, 2.4*pose.step*side, -2.0*abs(pose.step)
        if role=="wing":
            return 22*pose.flap*side,0,-2.8*pose.flap
        if role=="arm":
            return (14*pose.step-19*pose.strike)*side,side*pose.strike*3,-pose.strike*3
        if role=="fin":
            return (12*pose.flap+7*pose.step)*side,0,2*pose.flap
        if role=="tail":
            return 12*pose.step+10*pose.flap,1.8*pose.step,0
        return -7*pose.strike+5*pose.recoil+2*pose.idle,1.3*pose.strike, -2.0*pose.strike+pose.recoil

    def _skin_maps(self,pose,base_x,base_y):
        if not self.joints or pose==Pose():
            return base_x,base_y
        # Campo de desplazamiento directo por rotación en el pivote.
        # Resolver inversa por iteración sobre el campo suave: evita huecos
        # de rasterizado de un corte rígido y reutiliza textura de la figura.
        ux=np.zeros_like(self.xx);uy=np.zeros_like(self.yy)
        for joint,weight in zip(self.joints,self.weights):
            angle,tx,ty=self._motion(joint,pose)
            a=math.radians(angle);c,s=math.cos(a),math.sin(a)
            x,y=self.xx-joint.pivot[0],self.yy-joint.pivot[1]
            ux+=weight*((c-1)*x-s*y+tx)
            uy+=weight*(s*x+(c-1)*y+ty)
        mx,my=base_x.copy(),base_y.copy()
        for _ in range(4):
            sx=cv2.remap(ux,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
            sy=cv2.remap(uy,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
            mx=base_x-sx;my=base_y-sy
        return mx,my

    def render(self,direction,pose=None):
        pose=pose or Pose()
        if not 0<=direction<8:
            raise ValueError("Dirección fuera del rango 0–7.")
        # La pose de referencia se conserva literalmente, sin remuestreo.
        if direction==self.native_direction and pose==Pose():
            return self.base.copy()
        rel=(direction-self.native_direction)%8
        # Perspectivas no observadas: solamente espejo/compresión horizontal.
        sx=(1,.92,.79,.87,1,.87,.79,.92)[rel]
        if rel>=5:sx=-sx
        cx=ANCHOR[0];cy=self.bottom-self.design_size[1]*.48
        # Rotación de caída y respiración/compresión corporal independiente de
        # los gestos de articulaciones. Anclaje al plano de apoyo.
        rot=cv2.getRotationMatrix2D((cx,cy),pose.fall*72-pose.recoil*5,1)
        body=np.array([[sx,0,cx*(1-sx)],
                       [0,1-pose.crouch,self.bottom*pose.crouch],
                       [0,0,1]],dtype=np.float32)
        rot=np.vstack([rot,[0,0,1]])
        matrix=(body@rot)[:2]
        # Componer la inversa del movimiento global con el campo articular.
        # Una sola lectura de la textura premultiplicada evita la pérdida de
        # detalle por remap + warpAffine consecutivos.
        inv=cv2.invertAffineTransform(matrix)
        base_x=(inv[0,0]*self.xx+inv[0,1]*self.yy+inv[0,2]).astype(np.float32)
        base_y=(inv[1,0]*self.xx+inv[1,1]*self.yy+inv[1,2]).astype(np.float32)
        mx,my=self._skin_maps(pose,base_x,base_y)
        warped=sample_texture(self.raw,mx,my,self.texture_mode)
        alpha=np.clip(warped[:,:,3],0,1)
        rgb=np.divide(warped[:,:,:3],alpha[:,:,None],out=np.zeros_like(warped[:,:,:3]),
                      where=alpha[:,:,None]>1e-5)
        if self.texture_mode!="pixel_art":
            rgb=restore_interior_detail(np.clip(rgb,0,1),alpha)
        rgba=np.dstack((np.clip(rgb,0,1),alpha))
        image=Image.fromarray(np.round(rgba*255).astype(np.uint8))
        # La caída toca el plano del suelo; el recorte SPR guarda el ancla.
        bbox=image.getchannel("A").getbbox()
        if bbox and pose.fall>.3:
            delta=ANCHOR[1]-bbox[3]
            shifted=Image.new("RGBA",CANVAS)
            shifted.paste(image,(0,delta))
            image=shifted
        bbox=image.getchannel("A").getbbox()
        if not bbox or bbox[0]<=0 or bbox[1]<=0 or bbox[2]>=CANVAS[0] or bbox[3]>=CANVAS[1]:
            raise IllustrationUnavailable("Pose de ilustración vacía o recortada.")
        return image

    def save_rig_preview(self,path):
        image=self.base.copy()
        draw=ImageDraw.Draw(image)
        colors=((255,202,87,255),(91,220,210,255),(242,134,176,255),(151,185,254,255))
        for i,joint in enumerate(self.joints):
            color=colors[i%len(colors)]
            draw.line((joint.pivot,joint.tip),fill=color,width=2)
            for x,y in (joint.pivot,joint.tip):
                draw.ellipse((x-2,y-2,x+2,y+2),fill=color,outline=(31,34,41,255))
        image.save(path)


class IllustrationFrames:
    """Ofrece cada frame ACT, usando poses locales cuantizadas y offsets."""
    def __init__(self,image,kind,native_direction,template_act,native_animation=None,texture=None):
        self.rig=IllustrationRig(image,kind,native_direction,texture=texture)
        data,info=parse_act(Path(template_act))
        self.first_visible={}
        for frame in info["frames"]:
            if any(int.from_bytes(data[off+8:off+12],"little",signed=True)>=0 for off in frame["layers"]):
                self.first_visible.setdefault(frame["action"],frame["frame"])
        self.counts=Counter(frame["action"] for frame in info["frames"])
        self.actions=info["actions"]
        self.cache={}
        self.observed=[]
        self.observed_group=None
        if native_animation and native_animation.get("direction")==native_direction:
            group=int(native_animation["group"])
            if group*8+native_direction<self.actions:
                for path in native_animation["frames"]:
                    with Image.open(path) as opened:
                        im=opened.convert("RGBA")
                    if max(im.size)>MAX_REFERENCE_SIDE or not im.getchannel("A").getbbox():continue
                    canvas=Image.new("RGBA",CANVAS)
                    canvas.alpha_composite(im,(ANCHOR[0]-im.width//2,self.rig.bottom-im.height))
                    self.observed.append(canvas)
                if len(self.observed)>1:self.observed_group=group

    def native_animation_summary(self):
        if self.observed_group is None:return None
        return {"action_group":self.observed_group,"direction":self.rig.native_direction,
                "available_observed_poses":len(self.observed),
                "policy":"solo dirección y gesto etiquetados; demás poses por rig"}

    def __call__(self,frame):
        action=frame["action"];direction=action%8;group=action//8
        count=self.counts[action]
        pos=frame["frame"]
        phase=pos/max(1,count-1) if group in (2,3,4) else pos/max(1,count)
        pose,advance,lift=_pose(group,phase,self.rig.kind)
        if group==self.observed_group and direction==self.rig.native_direction:
            index=min(len(self.observed)-1,int(phase*len(self.observed)))
            key=("observed",index)
            if key not in self.cache:self.cache[key]=self.observed[index]
        else:
            # Recuperar una pose de reposo fiel antes de animar. El selector
            # de banco conserva el primer reposo de cada dirección.
            if group==0 and pos==self.first_visible.get(action,0):
                pose=Pose()
            key=(direction,pose)
            if key not in self.cache:
                self.cache[key]=self.rig.render(direction,pose)
        angle=direction*math.pi/4
        translation=(round(advance*math.sin(angle)),round(advance*math.cos(angle)*.4-lift))
        return self.cache[key],ANCHOR,translation

    def save_preview(self,path):
        cell=112
        sheet=Image.new("RGBA",(cell*4,cell*2))
        for direction in range(8):
            image=self.rig.render(direction)
            cropped=image.crop(image.getchannel("A").getbbox())
            cropped.thumbnail((cell-8,cell-8),Image.Resampling.LANCZOS)
            x,y=direction%4*cell,direction//4*cell
            sheet.alpha_composite(cropped,(x+(cell-cropped.width)//2,y+(cell-cropped.height)//2))
        sheet.save(path)
