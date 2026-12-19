# -*- coding: utf-8 -*-
"""Herramientas de referencia online y preparación de concepto pixel-art."""
from __future__ import annotations
import json, re, unicodedata, urllib.request, urllib.error
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin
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


def _read_cached_manifest(folder, manifest_name, query=None):
    """Lee un manifiesto local y comprueba que las referencias descargadas siguen disponibles."""
    folder = Path(folder)
    path = folder / manifest_name
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if query is not None and _normal_size_name(data.get("query", "")) != _normal_size_name(query):
            return None
        for record in data.get("references", []):
            filename = record.get("file")
            if filename and not (folder / filename).is_file():
                return None
        return data
    except (OSError, ValueError, TypeError):
        return None


def _cache_progress(progress, label, count):
    if progress:
        progress(f"PROYECTOS: reutilizando {count} referencia(s) guardadas para {label}; no se consulta Internet.")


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


def _normal_size_name(value):
    return re.sub(r"[^a-z0-9]+", " ", _plain_text(value).casefold()).strip()


# Estimaciones proporcionadas para calibración del proyecto. No son alturas SPR.
_PROJECT_HEIGHT_ESTIMATES_CM = {
    "arch mage gray": 170,
    "arch mage": 170,
    "cardinal": 168,
    "arch bishop": 168,
    "deep sea sedora": 128,
}


def _lookup_character_height_online(name, progress=None):
    """Busca altura física en fuentes públicas; devuelve cm + fuente o None.

    PokéAPI aporta la altura de Pokédex. Para otras criaturas se consulta Wikidata
    y solo se acepta una entidad con etiqueta coincidente y propiedad de altura.
    Las categorías Small/Medium/Large de RO no se convierten en centímetros.
    """
    identity = pokemon_asset_identity(name)
    if identity:
        number, canonical = identity
        try:
            payload = get_json(f"https://pokeapi.co/api/v2/pokemon/{number}/")
            height_dm = payload.get("height")
            if isinstance(height_dm, int) and height_dm > 0:
                return {
                    "height_cm": height_dm * 10,
                    "source": "PokeAPI",
                    "source_url": f"https://pokeapi.co/api/v2/pokemon/{number}/",
                    "matched_name": canonical,
                    "confidence": "official_pokedex",
                }
        except Exception as exc:
            if progress:
                progress(f"PokéAPI no disponible para {name}: {exc}")

    clean = _clean_mob_name(name) or str(name).strip()
    try:
        search = get_json("https://www.wikidata.org/w/api.php?" + urlencode({
            "action": "wbsearchentities", "search": clean, "language": "en",
            "format": "json", "limit": 8, "type": "item",
        }))
    except Exception as exc:
        search = {}
        if progress:
            progress(f"Wikidata no disponible para {name}: {exc}")
    target = _normal_size_name(clean)
    for result in search.get("search", []):
        label = _normal_size_name(result.get("label", ""))
        if not label or (label != target and target not in label and label not in target):
            continue
        entity_id = result.get("id")
        if not entity_id:
            continue
        entity_url = f"https://www.wikidata.org/wiki/Special:EntityData/{entity_id}.json"
        entity_payload = get_json(entity_url)
        entity = entity_payload.get("entities", {}).get(entity_id, {})
        claims = entity.get("claims", {}).get("P2048", [])
        for claim in claims:
            amount = claim.get("mainsnak", {}).get("datavalue", {}).get("value", {})
            try:
                value = float(amount.get("amount"))
            except (TypeError, ValueError):
                continue
            unit = str(amount.get("unit", ""))
            if unit.endswith("/Q11573"):  # metre
                value *= 100
            elif unit.endswith("/Q174728"):  # centimetre
                pass
            else:
                continue
            if 1 <= value <= 3000:
                return {
                    "height_cm": round(value, 2),
                    "source": "Wikidata",
                    "source_url": f"https://www.wikidata.org/wiki/{entity_id}",
                    "matched_name": result.get("label", clean),
                    "confidence": "entity_height_property",
                }

    estimate_key = _normal_size_name(clean)
    for known_name, height in _PROJECT_HEIGHT_ESTIMATES_CM.items():
        if estimate_key == known_name or estimate_key.endswith(" " + known_name):
            return {
                "height_cm": height,
                "source": "project_estimate",
                "source_url": "",
                "matched_name": known_name,
                "confidence": "estimated_user_reference",
                "uncertainty": "±5–15% (captura/perspectiva)",
            }
    if progress:
        progress(f"No se encontró una altura física verificable online para {name}.")
    return None


def _bundled_pokemon_height(name, root):
    """Alturas de Pokédex verificadas, distribuidas localmente para el catálogo inicial."""
    identity = pokemon_asset_identity(name)
    if root is None or not identity:
        return None
    path = Path(root) / "ALTURAS_POKEMON.json"
    if not path.is_file():
        return None
    try:
        catalog = json.loads(path.read_text(encoding="utf-8-sig"))
        row = catalog["pokemon"].get(str(identity[0]))
        if row and catalog["unit"] == "cm" and 1 <= float(row["height_cm"]) <= 3000:
            return {
                "height_cm": row["height_cm"], "source": "PokeAPI_local_catalogue",
                "source_url": catalog["source"], "source_blob_sha": catalog["source_blob_sha"],
                "matched_name": row["name"], "confidence": "official_pokedex",
            }
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return None


def cache_character_height(name, root, result):
    if root is None:
        return
    folder = Path(root) / "PROYECTOS" / slug(str(name))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ALTURA_FISICA.json").write_text(json.dumps({
        "query": str(name), "height_cm": result.get("height_cm") if result else None,
        "source": result.get("source") if result else None, "result": result,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def lookup_character_height(name, progress=None, root=None, force_refresh=False):
    """Reutiliza caché o catálogo local; consulta la red solo si es necesario."""
    if root is not None and not force_refresh:
        cache_file = Path(root) / "PROYECTOS" / slug(str(name)) / "ALTURA_FISICA.json"
        if cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                result = cached.get("result")
                if (_normal_size_name(cached.get("query", "")) == _normal_size_name(name)
                        and result and 1 <= float(result["height_cm"]) <= 3000):
                    if progress:
                        progress(f"PROYECTOS: altura de {name} reutilizada ({result['height_cm']} cm; {result.get('source')}).")
                    return result
            except (OSError, ValueError, TypeError, KeyError):
                pass
    bundled = _bundled_pokemon_height(name, root)
    if bundled and not force_refresh:
        result = bundled
        if progress:
            progress(f"Catálogo local: {name}, {result['height_cm']} cm (Pokédex).")
    else:
        try:
            result = _lookup_character_height_online(name, progress=progress)
        except Exception:
            if bundled is None:
                raise
            result = None
        if bundled and (result is None or result.get("source") != "PokeAPI"):
            result = bundled
    cache_character_height(name, root, result)
    return result


def pokemon_height_cm(name, timeout=12):
    """Compatibilidad: devuelve solo la altura Pokémon en centímetros."""
    identity = pokemon_asset_identity(name)
    if not identity:
        return None
    return lookup_character_height(name).get("height_cm")


def fetch_static_pokemon_references(name, root, progress=None, force_refresh=False):
    """Descarga sprite animado/estático por ID conocido, sin búsquedas ambiguas ni API."""
    identity = pokemon_asset_identity(name)
    if not identity:
        return None
    number, canonical = identity
    folder = Path(root) / "PROYECTOS" / slug(str(name)) / "REFERENCIAS_WEB"
    folder.mkdir(parents=True, exist_ok=True)
    cached = _read_cached_manifest(folder, "REFERENCIAS.json", query=name)
    if cached is not None and not force_refresh:
        _cache_progress(progress, name, len(cached.get("references", [])))
        return {
            "name": str(name), "clean_name": cached.get("canonical_name", canonical.title()),
            "reference_folder": str(folder), "reference_count": len(cached.get("references", [])),
            "references": cached.get("references", []), "manifest": str(folder / "REFERENCIAS.json"),
            "source_type": "pokemon_static_repository", "pokemon_id": number,
            "canonical_name": canonical,
        }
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
    for value in (clean, plain, alias, f'{clean} idle animation sprite', f'{clean} Pokemon' if alias else None,
                  f'{alias} Pokemon' if alias else None):
        if value:
            value = re.sub(r'\s+', ' ', value).strip()
            if value.casefold() not in {x.casefold() for x in names}:
                names.append(value)
    queries = []
    # Solo se consultan el nombre técnico limpio y, si existe, su alias canónico.
    # Evita repetir búsquedas equivalentes y ralentizar lotes grandes.
    for value in names[:2]:
        for term in (f'{value} idle animation sprite', f'{value} walk animation sprite', f'{value} attack animation sprite',
                     f'{value} hurt animation sprite', f'{value} death animation sprite',
                     f'{value} sprite', value, f'{value} Ragnarok Online', f'{value} Pokemon'):
            if term.casefold() not in {x.casefold() for x in queries}:
                queries.append(term)
    return queries


SPRITERS_RESOURCE_GAME_URL = "https://www.spriters-resource.com/pc_computer/ragnarokonline/"
SPRITERS_RESOURCE_TERMS_URL = "https://www.spriters-resource.com/page/tou/"


class _SpritersAssetParser(HTMLParser):
    """Extrae únicamente nombres y enlaces de fichas; nunca descarga los sprites."""
    def __init__(self):
        super().__init__()
        self.assets = []
        self._active = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href", "")
        if tag == "a" and re.search(r"/asset/\d+/?", href):
            self._active = {"url": urljoin(SPRITERS_RESOURCE_GAME_URL, href), "text": []}

    def handle_data(self, data):
        if self._active is not None:
            self._active["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._active is not None:
            name = re.sub(r"\s+", " ", " ".join(self._active["text"])).strip()
            if name:
                self.assets.append({"name": name, "url": self._active["url"]})
            self._active = None


def _catalogue_key(value):
    value = _plain_text(value).casefold()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def rank_spriters_resource_assets(name, assets, limit=12):
    """Coincidencia conservadora: evita devolver monstruos con nombres parecidos."""
    clean = _clean_mob_name(name) or str(name).strip()
    query = _catalogue_key(clean)
    if not query:
        return []
    query_tokens = set(query.split())
    ranked = []
    for asset in assets:
        asset_name = str(asset.get("name", "")).strip()
        candidate = _catalogue_key(asset_name)
        if not candidate:
            continue
        tokens = set(candidate.split())
        if candidate == query:
            score = 100
        elif candidate.startswith(query + " ") or query.startswith(candidate + " "):
            score = 85
        elif query_tokens and query_tokens.issubset(tokens):
            score = 75
        else:
            overlap = len(query_tokens & tokens) / max(1, len(query_tokens))
            score = int(overlap * 50) if overlap >= 0.8 else 0
        if score:
            ranked.append({**asset, "match_score": score})
    ranked.sort(key=lambda item: (-item["match_score"], item["name"].casefold()))
    return ranked[:max(1, min(int(limit), 30))]


def search_spriters_resource(name, root, limit=12, progress=None, force_refresh=False):
    """Busca nombres de mobs en el catálogo RO; solo conserva metadatos y enlaces."""
    query = str(name).strip()
    if not query:
        return {"source": "The Spriters Resource", "reference_count": 0, "references": [], "error": "Nombre vacío"}
    folder = Path(root) / "PROYECTOS" / slug(query) / "REFERENCIAS_WEB"
    folder.mkdir(parents=True, exist_ok=True)
    cached = _read_cached_manifest(folder, "SPRITERS_RESOURCE_CATALOGO.json", query=query)
    if cached is not None and not force_refresh:
        _cache_progress(progress, query, len(cached.get("references", [])))
        cached["manifest"] = str(folder / "SPRITERS_RESOURCE_CATALOGO.json")
        return cached
    result = {
        "source": "The Spriters Resource",
        "source_url": SPRITERS_RESOURCE_GAME_URL,
        "terms_url": SPRITERS_RESOURCE_TERMS_URL,
        "query": query,
        "reference_count": 0,
        "references": [],
        "usage_note": "Solo identificación y enlace. No descargar, extraer ni incorporar los archivos de esta web sin autorización escrita de los titulares.",
    }
    try:
        if progress:
            progress("Consultando catálogo de Ragnarok Online en The Spriters Resource (solo nombres y enlaces)...")
        request = urllib.request.Request(
            SPRITERS_RESOURCE_GAME_URL,
            headers={"User-Agent": "HikariRO-Mob-Create/6.15 (catalogue lookup; no asset downloads)", "Accept": "text/html"},
        )
        with urllib.request.urlopen(request, timeout=25) as response:
            html = response.read().decode("utf-8", errors="replace")
        parser = _SpritersAssetParser()
        parser.feed(html)
        # El catálogo puede repetir enlaces en bloques responsive; deduplicar por URL.
        unique = {asset["url"]: asset for asset in parser.assets}
        matches = rank_spriters_resource_assets(query, list(unique.values()), limit=limit)
        result["catalogue_assets_scanned"] = len(unique)
        result["references"] = matches
        result["reference_count"] = len(matches)
        if progress:
            progress(f"The Spriters Resource: {len(matches)} coincidencia(s) de nombre en {len(unique)} fichas examinadas.")
    except Exception as exc:
        result["error"] = str(exc)
        if progress:
            progress(f"No se pudo consultar The Spriters Resource: {exc}")
    manifest = folder / "SPRITERS_RESOURCE_CATALOGO.json"
    manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    result["manifest"] = str(manifest)
    return result


def search_web_references(name, root, limit=20, progress=None, manifest_name='REFERENCIAS.json', force_refresh=False):
    """Busca imágenes en Wikimedia Commons con consultas amplias y registra los fallos."""
    query = str(name).strip()
    if not query:
        raise ValueError('El mob no tiene un nombre válido para buscar referencias.')
    limit = max(1, min(int(limit), 30))
    folder = Path(root) / 'PROYECTOS' / slug(query) / 'REFERENCIAS_WEB'
    folder.mkdir(parents=True, exist_ok=True)
    cached = _read_cached_manifest(folder, manifest_name, query=query)
    if cached is not None and not force_refresh:
        _cache_progress(progress, query, len(cached.get("references", [])))
        return {
            "name": query, "clean_name": cached.get("clean_name", _clean_mob_name(query)),
            "reference_folder": str(folder), "reference_count": len(cached.get("references", [])),
            "references": cached.get("references", []), "manifest": str(folder / manifest_name),
            "search_variants": cached.get("search_variants", []),
            "search_errors": cached.get("search_errors", []),
        }
    records, seen, errors = [], set(), []
    allowed = {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}
    clean_name = _clean_mob_name(query) or query
    searches = _reference_queries(query)
    per_query_limit = max(2, limit // max(1, len(searches)))
    for search_index, search_term in enumerate(searches, 1):
        if len(records) >= limit:
            break
        query_start_count = len(records)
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
            if len(records) >= limit or len(records) - query_start_count >= per_query_limit:
                break
            info_list = page.get('imageinfo') or []
            if not info_list:
                continue
            info = info_list[0]
            mime = info.get('mime', '')
            if mime not in allowed:
                continue
            # Las miniaturas de Wikimedia pueden aplanar o perder la animación GIF; descargar siempre el original GIF.
            image_url = info.get('url') if mime == 'image/gif' else (info.get('thumburl') or info.get('url'))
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
    (folder / manifest_name).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return {
        'name': query,
        'clean_name': clean_name,
        'reference_folder': str(folder),
        'reference_count': len(records),
        'references': records,
        'manifest': str(folder / manifest_name),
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
