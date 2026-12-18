# -*- coding: utf-8 -*-
"""Herramientas de referencia online y preparación de concepto pixel-art."""
from __future__ import annotations
import json, re, unicodedata, urllib.request, urllib.error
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

# Nombres localizados frecuentes de Pokémon: permiten buscar el nombre de la
# criatura aunque el archivo SPR use una denominación francesa u otra variante.
_POKEMON_ALIASES = {
    'salameche': 'charmander', 'reptincel': 'charmeleon', 'dracaufeu': 'charizard',
    'carapuce': 'squirtle', 'carabaffe': 'wartortle', 'tortank': 'blastoise',
    'bulbizarre': 'bulbasaur', 'herbizarre': 'ivysaur', 'florizarre': 'venusaur',
    'chenipan': 'caterpie', 'chrysacier': 'metapod', 'papilusion': 'butterfree',
    'rattata': 'rattata', 'roucool': 'pidgey', 'piafabec': 'spearow',
    'abo': 'ekans', 'pikachu': 'pikachu', 'rondoudou': 'jigglypuff',
    'miaouss': 'meowth', 'caninos': 'growlithe', 'ponyta': 'ponyta',
    'ramoloss': 'slowpoke', 'magicarpe': 'magikarp', 'lokhlass': 'lapras',

}

# Resolución local de Pokémon por número/nombre. Los recursos se descargan como
# archivos estáticos desde el repositorio público de sprites; no se llama a una API.
_POKEMON_NUMBERS = {
    "bulbasaur": 1, "ivysaur": 2, "venusaur": 3,
    "charmander": 4, "charmeleon": 5, "charizard": 6,
    "squirtle": 7, "wartortle": 8, "blastoise": 9,
    "caterpie": 10, "metapod": 11, "butterfree": 12,
    "pikachu": 25, "raichu": 26, "jigglypuff": 39, "meowth": 52,
    "growlithe": 58, "ponyta": 77, "slowpoke": 79,
    "magikarp": 129, "lapras": 131, "eevee": 133, "snorlax": 143,
    "mewtwo": 150, "mew": 151,
}
_STATIC_SPRITE_BASE = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon"


def pokemon_asset_identity(name):
    """Devuelve (número, nombre inglés) cuando el mob identifica un Pokémon."""
    raw = Path(str(name).strip()).stem
    number_match = re.match(r"^(?:poke(?:mon)?)[_ -]?(\d{1,3})(?:[_ -]|$)", raw, re.I)
    clean = _clean_mob_name(raw)
    plain = _plain_text(clean).casefold()
    key = re.sub(r"[^a-z0-9]+", "", plain)
    canonical = _POKEMON_ALIASES.get(key, key)
    number = int(number_match.group(1)) if number_match else _POKEMON_NUMBERS.get(canonical)
    if not number or not 1 <= number <= 1025:
        return None
    known_name = next((n for n, n_id in _POKEMON_NUMBERS.items() if n_id == number), canonical)
    return number, known_name


def fetch_static_pokemon_references(name, root, progress=None):
    """Descarga sprite animado/estático por ID conocido, sin búsquedas ambiguas ni API."""
    identity = pokemon_asset_identity(name)
    if not identity:
        return None
    number, canonical = identity
    folder = Path(root) / "REFERENCIAS" / f"{number:03d}_{slug(canonical)}"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    candidates = [
        (f"{_STATIC_SPRITE_BASE}/other/showdown/{number}.gif", "pokemon_showdown.gif", "image/gif"),
        (f"{_STATIC_SPRITE_BASE}/{number}.png", "pokemon_front.png", "image/png"),
        (f"{_STATIC_SPRITE_BASE}/back/{number}.png", "pokemon_back.png", "image/png"),
    ]
    for url, filename, mime in candidates:
        target = folder / filename
        try:
            if progress:
                progress(f"Descargando sprite de Pokémon #{number:03d} ({canonical}): {filename}")
            download(url, target)
            with Image.open(target) as image:
                image.verify()
            records.append({
                "title": f"{canonical.title()} #{number:03d} - {filename}",
                "file": filename, "mime": mime, "search_term": f"Pokemon {canonical}",
                "source_url": url, "image_url": url, "license": "Repositorio público PokeAPI/sprites",
                "artist": "", "credit": "PokeAPI/sprites",
            })
        except Exception:
            target.unlink(missing_ok=True)
    if not records:
        raise RuntimeError(f"No se pudieron descargar sprites estáticos para Pokémon #{number:03d} ({canonical}).")
    manifest = {
        "query": str(name), "canonical_name": canonical, "pokemon_id": number,
        "source": "PokeAPI sprites repository (raw static files; no API)",
        "reference_count": len(records), "references": records,
    }
    manifest_path = folder / "REFERENCIAS.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "name": str(name), "clean_name": canonical.title(), "reference_folder": str(folder),
        "reference_count": len(records), "references": records, "manifest": str(manifest_path),
        "source_type": "pokemon_static_repository", "pokemon_id": number,
        "canonical_name": canonical,
    }


def _plain_text(value):
    value = unicodedata.normalize('NFKD', str(value))
    return ''.join(ch for ch in value if not unicodedata.combining(ch))


def _clean_mob_name(name):
    """Quita prefijos técnicos, IDs y separadores de los nombres de SPR."""
    value = Path(str(name).strip()).stem
    value = re.sub(r'([a-z])([A-Z])', r'\1 \2', value)
    value = re.sub(r'[_\-]+', ' ', value)
    value = re.sub(r'\s+', ' ', value).strip()
    # Prefijos de exportación habituales: Poke_004_X, Mob_001_Poring, etc.
    value = re.sub(r'^(?:poke(?:mon)?|mob|monster|monstre)\s*\d*\s*', '', value, flags=re.I)
    # Elimina IDs numéricos aislados sin tocar números integrados en palabras.
    value = re.sub(r'\b\d{1,6}\b', ' ', value)
    value = re.sub(r'\s+', ' ', value).strip()
    return value


def _reference_queries(name):
    """Devuelve búsquedas ordenadas: nombre limpio, alias y contexto del juego."""
    clean = _clean_mob_name(name)
    if not clean:
        clean = str(name).strip()
    plain = _plain_text(clean).strip()
    key = re.sub(r'[^a-z0-9]+', '', plain.casefold())
    alias = _POKEMON_ALIASES.get(key)
    if alias:
        alias = alias.title()
    names = []
    for value in (clean, plain, alias, f'{clean} Pokemon' if alias else None,
                  f'{alias} Pokemon' if alias else None):
        if value:
            value = re.sub(r'\s+', ' ', value).strip()
            if value.casefold() not in {x.casefold() for x in names}:
                names.append(value)
    queries = []
    for value in names:
        for term in (value, f'{value} Ragnarok Online', f'{value} sprite'):
            if term.casefold() not in {x.casefold() for x in queries}:
                queries.append(term)
    return queries

def search_web_references(name, root, limit=20, progress=None):
    """Busca imágenes en Wikimedia Commons con consultas amplias y registra los fallos."""
    query = str(name).strip()
    if not query:
        raise ValueError('El mob no tiene un nombre válido para buscar referencias.')
    limit = max(1, min(int(limit), 30))
    folder = Path(root) / 'PROYECTOS' / slug(query) / 'REFERENCIAS_WEB'
    folder.mkdir(parents=True, exist_ok=True)
    records, seen, errors = [], set(), []
    allowed = {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}
    clean_name = _clean_mob_name(query) or query
    searches = _reference_queries(query)
    for search_index, search_term in enumerate(searches, 1):
        if len(records) >= limit:
            break
        # No se fuerza filetype:bitmap: ese operador puede excluir imágenes válidas
        # de Commons aunque estén correctamente indexadas en el espacio de archivos.
        params = {
            'action': 'query',
            'generator': 'search',
            'gsrsearch': search_term,
            'gsrnamespace': 6,
            'gsrlimit': min(50, max(20, limit * 3)),
            'gsrwhat': 'text',
            'prop': 'imageinfo',
            'iiprop': 'url|mime|extmetadata',
            'iiurlwidth': 1200,
            'format': 'json',
            'formatversion': 2,
        }
        url = COMMONS_API + '?' + urlencode(params)
        if progress:
            progress(f'Búsqueda {search_index}/{len(searches)}: {search_term}')
        try:
            payload = get_json(url)
            if payload.get('errors'):
                errors.append(f"{search_term}: {payload['errors'][0].get('text', 'error de Wikimedia')}")
                continue
        except Exception as exc:
            errors.append(f'{search_term}: {exc}')
            if progress:
                progress(f'No se pudo consultar "{search_term}": {exc}')
            continue
        pages = payload.get('query', {}).get('pages', [])
        if isinstance(pages, dict):
            pages = list(pages.values())
        for page in pages:
            if len(records) >= limit:
                break
            info_list = page.get('imageinfo') or []
            if not info_list:
                continue
            info = info_list[0]
            mime = info.get('mime', '')
            if mime not in allowed:
                continue
            image_url = info.get('thumburl') or info.get('url')
            source_url = info.get('descriptionurl')
            identity = source_url or image_url
            if not image_url or identity in seen:
                continue
            seen.add(identity)
            title = page.get('title', 'referencia')
            base = re.sub(r'[^A-Za-z0-9_-]+', '_', Path(title).stem).strip('_') or f'referencia_{len(records)+1}'
            suffix = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif', 'image/webp': '.webp'}[mime]
            dest = folder / f'{len(records)+1:02d}_{base}{suffix}'
            try:
                if progress:
                    progress(f'Descargando {len(records)+1}: {title}')
                download(image_url, dest)
                with Image.open(dest) as im:
                    im.verify()
                ext = info.get('extmetadata', {})
                records.append({
                    'title': title,
                    'file': dest.name,
                    'mime': mime,
                    'search_term': search_term,
                    'source_url': source_url,
                    'image_url': info.get('url'),
                    'license': (ext.get('LicenseShortName') or {}).get('value', ''),
                    'artist': (ext.get('Artist') or {}).get('value', ''),
                    'credit': (ext.get('Credit') or {}).get('value', ''),
                })
            except Exception as exc:
                errors.append(f'{title}: descarga/imagen no válida ({exc})')
                dest.unlink(missing_ok=True)
    manifest = {
        'query': query,
        'clean_name': clean_name,
        'search_variants': searches,
        'source': 'Wikimedia Commons',
        'reference_count': len(records),
        'references': records,
        'search_errors': errors,
        'important': 'Resultados de búsqueda visual; pueden no corresponder al mob y no son necesariamente sprites de juego ni animaciones utilizables.',
    }
    (folder / 'REFERENCIAS.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return {
        'name': query,
        'clean_name': clean_name,
        'reference_folder': str(folder),
        'reference_count': len(records),
        'references': records,
        'manifest': str(folder / 'REFERENCIAS.json'),
        'search_variants': searches,
        'search_errors': errors,
    }

def search_all_mob_references(mobs, root, limit_per_mob=12, progress=None):
    """Busca referencias para todos los mobs; un fallo individual no detiene el lote."""
    results, errors = [], []
    total = len(mobs)
    for index, mob_name in enumerate(mobs, 1):
        if progress:
            progress(f'[{index}/{total}] Buscando referencias de {mob_name}...')
        try:
            result = search_web_references(mob_name, root, limit=limit_per_mob, progress=progress)
            results.append(result)
        except Exception as exc:
            errors.append({'name': str(mob_name), 'error': str(exc)})
        if progress:
            count = results[-1]['reference_count'] if results and results[-1]['name'] == str(mob_name) else 0
            progress(f'[{index}/{total}] {mob_name}: {count} referencia(s).')
    return {'searched': total, 'successful': sum(1 for x in results if x['reference_count']),
            'empty': sum(1 for x in results if not x['reference_count']),
            'references': sum(x['reference_count'] for x in results),
            'results': results, 'errors': errors}
