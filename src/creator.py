# -*- coding: utf-8 -*-
"""Herramientas de referencia online y preparación de concepto pixel-art."""
from __future__ import annotations
import json, re, urllib.request, urllib.error
from urllib.parse import urlencode
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter, ImageDraw, ImageSequence

API='https://pokeapi.co/api/v2/pokemon/{}/'
SPECIES='https://pokeapi.co/api/v2/pokemon-species/{}/'
UA='HikariRO-Automatic-Mob-Creator/6.2 (reference downloader)'

def get_json(url):
    req=urllib.request.Request(url,headers={'User-Agent':UA})
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode('utf-8'))

def download(url,path):
    req=urllib.request.Request(url,headers={'User-Agent':UA})
    with urllib.request.urlopen(req,timeout=35) as r: data=r.read()
    Path(path).write_bytes(data)

def slug(s): return re.sub(r'[^a-z0-9_-]+','_',s.lower()).strip('_') or 'mob'

def fetch_pokemon(name,root):
    """Descarga referencias y prepara automáticamente los frames PNG del sprite."""
    data=get_json(API.format(name.strip().lower()))
    species=get_json(SPECIES.format(data['id']))
    en=next((x['genus'] for x in species.get('genera',[]) if x['language']['name']=='en'),'')
    height_m=data.get('height',0)/10.0
    weight_kg=data.get('weight',0)/10.0
    folder=Path(root)/'REFERENCIAS'/f"{data['id']:03d}_{slug(data['name'])}"
    folder.mkdir(parents=True,exist_ok=True)
    sprites=data.get('sprites',{})
    other=sprites.get('other',{})
    art=other.get('official-artwork',{}).get('front_default')
    if not art: art=sprites.get('front_default')
    versions=sprites.get('versions',{})
    animated=(versions.get('generation-v',{}).get('black-white',{}).get('animated',{}))
    primary_animation=animated.get('front_default')
    front=sprites.get('front_default')
    refs={
        'official_artwork.png':art,
        'game_sprite.png':front,
        'game_sprite_back.png':sprites.get('back_default'),
        'game_sprite_shiny.png':sprites.get('front_shiny'),
        'game_sprite_shiny_back.png':sprites.get('back_shiny'),
    }
    downloaded=[]
    for filename,url in refs.items():
        if not url: continue
        try:
            path=folder/filename
            download(url,path)
            downloaded.append(filename)
        except Exception:
            pass

    # Preferir la animación real del sprite de juego. Si PokéAPI no la ofrece,
    # utilizar automáticamente el sprite frontal estático como frame único.
    frames_dir=folder/'FRAMES_AUTO'
    frames_dir.mkdir(parents=True,exist_ok=True)
    for old in frames_dir.glob('*.png'):
        old.unlink()
    animation_url=primary_animation or front
    frame_count=0
    if animation_url:
        try:
            raw_path=folder/('sprite_animado.gif' if primary_animation else 'sprite_frame.png')
            download(animation_url,raw_path)
            with Image.open(raw_path) as source:
                if getattr(source,'is_animated',False):
                    for i,frame in enumerate(ImageSequence.Iterator(source)):
                        if i>=1000: break
                        frame.convert('RGBA').save(frames_dir/f'frame_{i:04d}.png')
                        frame_count+=1
                else:
                    source.convert('RGBA').save(frames_dir/'frame_0000.png')
                    frame_count=1
        except Exception:
            # Fallback fiable: PNG frontal descargado como frame único.
            fallback=folder/'game_sprite.png'
            if fallback.is_file():
                with Image.open(fallback) as source:
                    source.convert('RGBA').save(frames_dir/'frame_0000.png')
                frame_count=1

    meta={'source':'PokéAPI','api_url':API.format(data['id']),'id':data['id'],'name':data['name'],
          'height_m':height_m,'weight_kg':weight_kg,'genus':en,
          'types':[x['type']['name'] for x in data.get('types',[])],
          'official_artwork_url':art,'game_sprite_url':front,
          'animated_sprite_url':primary_animation,
          'downloaded_files':downloaded,'automatic_frames':frame_count,
          'frames_folder':str(frames_dir),
          'note':'Los frames se extraen automáticamente de la animación del sprite cuando PokéAPI la ofrece; si no, se usa el sprite frontal estático.'}
    (folder/'DATOS.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    if art and (folder/'official_artwork.png').is_file():
        make_pixel_concept(folder/'official_artwork.png',folder/'CONCEPTO_PIXEL_ART.png')
    if frame_count<1:
        raise RuntimeError('Se descargaron referencias, pero no se pudo preparar ningún frame PNG automáticamente.')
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


COMMONS_API = 'https://commons.wikimedia.org/w/api.php'

def search_web_references(name, root, limit=10, progress=None):
    """Descarga referencias raster de Wikimedia Commons para un mob existente."""
    query = str(name).strip()
    if not query:
        raise ValueError('El mob no tiene un nombre válido para buscar referencias.')
    limit = max(1, min(int(limit), 20))
    params = {'action': 'query', 'generator': 'search',
              'gsrsearch': f'filetype:bitmap "{query}"', 'gsrnamespace': 6,
              'gsrlimit': limit, 'prop': 'imageinfo',
              'iiprop': 'url|mime|extmetadata', 'iiurlwidth': 1200,
              'format': 'json', 'formatversion': 2}
    url = COMMONS_API + '?' + urlencode(params)
    if progress:
        progress(f'Buscando referencias de "{query}" en Wikimedia Commons...')
    payload = get_json(url)
    pages = payload.get('query', {}).get('pages', [])
    folder = Path(root) / 'PROYECTOS' / slug(query) / 'REFERENCIAS_WEB'
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    allowed = {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}
    for index, page in enumerate(pages, 1):
        info_list = page.get('imageinfo') or []
        if not info_list:
            continue
        info = info_list[0]
        mime = info.get('mime', '')
        if mime not in allowed:
            continue
        image_url = info.get('thumburl') or info.get('url')
        if not image_url:
            continue
        title = page.get('title', f'referencia_{index}')
        base = re.sub(r'[^A-Za-z0-9_-]+', '_', Path(title).stem).strip('_') or f'referencia_{index}'
        suffix = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif', 'image/webp': '.webp'}[mime]
        dest = folder / f'{index:02d}_{base}{suffix}'
        try:
            if progress:
                progress(f'Descargando referencia {index}/{len(pages)}: {title}')
            download(image_url, dest)
            with Image.open(dest) as im:
                im.verify()
            ext = info.get('extmetadata', {})
            records.append({'title': title, 'file': dest.name, 'mime': mime,
                            'source_url': info.get('descriptionurl'), 'image_url': info.get('url'),
                            'license': (ext.get('LicenseShortName') or {}).get('value', ''),
                            'artist': (ext.get('Artist') or {}).get('value', ''),
                            'credit': (ext.get('Credit') or {}).get('value', '')})
        except Exception:
            dest.unlink(missing_ok=True)
    manifest = {'query': query, 'source': 'Wikimedia Commons', 'api_url': url,
                'reference_count': len(records), 'references': records,
                'important': 'Referencias visuales; no son necesariamente sprites de juego ni contienen animaciones utilizables.'}
    (folder / 'REFERENCIAS.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    if not records:
        raise RuntimeError(f'No se encontraron imágenes raster descargables para "{query}". Prueba con el nombre completo del personaje o una variante.')
    return {'name': query, 'reference_folder': str(folder), 'reference_count': len(records),
            'references': records, 'manifest': str(folder / 'REFERENCIAS.json')}
