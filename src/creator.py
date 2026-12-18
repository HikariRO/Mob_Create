# -*- coding: utf-8 -*-
"""Herramientas de referencia online y preparación de concepto pixel-art."""
from __future__ import annotations
import json, re, unicodedata, urllib.request, urllib.error
from urllib.parse import urlencode
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter, ImageDraw, ImageSequence

def get_json(url):
    req=urllib.request.Request(url,headers={'User-Agent':'HikariRO-Automatic-Mob-Creator/6.14'})
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode('utf-8'))

def download(url,path):
    req=urllib.request.Request(url,headers={'User-Agent':'HikariRO-Automatic-Mob-Creator/6.14'})
    with urllib.request.urlopen(req,timeout=35) as r: data=r.read()
    Path(path).write_bytes(data)

def slug(s): return re.sub(r'[^a-z0-9_-]+','_',s.lower()).strip('_') or 'mob'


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
    folder = Path(root) / "PROYECTOS" / slug(str(name)) / "REFERENCIAS_WEB"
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
