# -*- coding: utf-8 -*-
"""Herramientas de referencia online y preparación de concepto pixel-art."""
from __future__ import annotations
import json, re, urllib.request, urllib.error
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter, ImageDraw

API='https://pokeapi.co/api/v2/pokemon/{}/'
SPECIES='https://pokeapi.co/api/v2/pokemon-species/{}/'
UA='HikariRO-Automatic-Mob-Creator/6.1 (reference downloader)'

def get_json(url):
    req=urllib.request.Request(url,headers={'User-Agent':UA})
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode('utf-8'))

def download(url,path):
    req=urllib.request.Request(url,headers={'User-Agent':UA})
    with urllib.request.urlopen(req,timeout=35) as r: data=r.read()
    Path(path).write_bytes(data)

def slug(s): return re.sub(r'[^a-z0-9_-]+','_',s.lower()).strip('_') or 'mob'

def fetch_pokemon(name,root):
    """Descarga datos y referencias de PokéAPI; devuelve carpeta y metadatos."""
    data=get_json(API.format(name.strip().lower()))
    species=get_json(SPECIES.format(data['id']))
    en=next((x['genus'] for x in species.get('genera',[]) if x['language']['name']=='en'),'')
    height_m=data.get('height',0)/10.0 # PokéAPI expresa height en decímetros
    weight_kg=data.get('weight',0)/10.0
    folder=Path(root)/'REFERENCIAS'/f"{data['id']:03d}_{slug(data['name'])}"
    folder.mkdir(parents=True,exist_ok=True)
    sprites=data.get('sprites',{})
    art=sprites.get('other',{}).get('official-artwork',{}).get('front_default')
    if not art: art=sprites.get('front_default')
    pixel=sprites.get('versions',{}).get('generation-v',{}).get('black-white',{}).get('animated',{}).get('front_default')
    if not pixel: pixel=sprites.get('front_default')
    downloaded=[]
    if art:
        p=folder/'referencia_oficial.png'; download(art,p); downloaded.append(str(p))
    if pixel:
        p=folder/'sprite_juego.png'; download(pixel,p); downloaded.append(str(p))
    meta={'source':'PokéAPI','api_url':API.format(data['id']),'id':data['id'],'name':data['name'],'height_m':height_m,'weight_kg':weight_kg,'genus':en,'types':[x['type']['name'] for x in data.get('types',[])], 'official_artwork_url':art,'game_sprite_url':pixel,'downloaded_files':[Path(x).name for x in downloaded], 'note':'Altura y peso son datos de Pokédex; no equivalen directamente a píxeles RO.'}
    (folder/'DATOS.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    if art:
        make_pixel_concept(folder/'referencia_oficial.png',folder/'CONCEPTO_PIXEL_ART.png')
    return folder,meta

def make_pixel_concept(source,dest,max_height=112):
    """Boceto pixelado no generativo: conserva el arte de referencia, no inventa anatomía."""
    im=Image.open(source).convert('RGBA')
    # Recortar transparencia sin perder el canal alfa.
    alpha=im.getchannel('A'); bbox=alpha.getbbox()
    if bbox: im=im.crop(bbox)
    im.thumbnail((112,max_height),Image.Resampling.LANCZOS)
    # Paleta reducida y bordes limpios; el original se conserva aparte.
    rgb=Image.new('RGB',im.size,(255,255,255)); rgb.paste(im,mask=im.getchannel('A'))
    small=rgb.quantize(colors=32,method=Image.Quantize.MEDIANCUT).convert('RGBA')
    small.putalpha(im.getchannel('A'))
    small.save(dest)
    return dest
