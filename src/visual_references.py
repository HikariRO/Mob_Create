"""Fuentes de arte para regeneración visual: recursos propios y arte reutilizable.

No extrae sprites oficiales ni convierte una licencia de alojamiento público en
permiso para recrear personajes de terceros. Los recursos importados requieren
confirmación explícita de que el usuario puede adaptarlos.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import shutil
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode, urlparse
from uuid import UUID, uuid4

from PIL import Image

from creator import COMMONS_API, _clean_mob_name, _plain_text, get_json, pokemon_asset_identity, slug

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 16_000_000
IMAGE_FORMATS = {"PNG", "GIF", "JPEG", "WEBP", "BMP", "TIFF"}
MANIFEST = "REFERENCIAS_VISUALES.json"
COMMONS_RETRY_DELAYS = (2, 4)
COMMONS_COOLDOWN = 60
_commons_available_after = 0.0
OPENVERSE_API = "https://api.openverse.org/v1/images/"
OPENVERSE_COOLDOWN = 60
OPENVERSE_INTERVAL = 12  # Conservative pacing for anonymous API requests.
_openverse_available_after = 0.0
_openverse_last_request = None


class _CommonsUnavailable(RuntimeError):
    def __init__(self, reason, retryable=True, retry_after=0):
        super().__init__(reason)
        self.retryable = retryable
        self.retry_after = retry_after


def _commons_query(url, progress=None, quick=False):
    """Retry transient failures only; respect cooldown across a whole batch."""
    global _commons_available_after
    if time.monotonic() < _commons_available_after:
        raise _CommonsUnavailable("Wikimedia en pausa temporal tras un fallo de servicio.", False)
    delays=() if quick else COMMONS_RETRY_DELAYS
    for attempt in range(len(delays)+1):
        try:
            data=get_json(url,timeout=4) if quick else get_json(url)
            error=data.get("error")
            if error:
                code=str(error.get("code","api-error")) if isinstance(error,dict) else "api-error"
                retryable=code in {"cirrussearch-too-busy-error","maxlag","ratelimited","readonly","internal_api_error"}
                raise _CommonsUnavailable(f"Wikimedia: {code}",retryable)
            return data
        except _CommonsUnavailable as exc:
            failure=exc
        except urllib.error.HTTPError as exc:
            retry_after=0
            try:
                retry_after=max(0,int(exc.headers.get("Retry-After","0"))) if exc.headers else 0
            except (TypeError,ValueError):
                # Si se usa fecha HTTP en vez de segundos, no reintentar de inmediato.
                retry_after=COMMONS_COOLDOWN
            failure=_CommonsUnavailable(f"Wikimedia: HTTP {exc.code}",exc.code in {429,500,502,503,504},retry_after)
        except (urllib.error.URLError,TimeoutError,ConnectionError,OSError) as exc:
            failure=_CommonsUnavailable(f"Wikimedia: problema de conexión ({type(exc).__name__})")
        except (ValueError,TypeError,AttributeError) as exc:
            failure=_CommonsUnavailable(f"Wikimedia: respuesta no válida ({type(exc).__name__})",False)
        if not failure.retryable or attempt>=len(delays) or failure.retry_after>10:
            _commons_available_after=time.monotonic()+max(COMMONS_COOLDOWN,failure.retry_after)
            raise failure
        delay=max(delays[attempt],failure.retry_after)
        if progress:progress(f"Wikimedia no disponible temporalmente; reintento en {delay} s ({attempt+1}/2).")
        time.sleep(delay)



class _OpenverseUnavailable(RuntimeError):
    pass


def _openverse_query(query, progress=None, quick=False):
    """Public v1 API, independent throttling; don't retry a blocked provider."""
    global _openverse_available_after, _openverse_last_request
    now=time.monotonic()
    if now < _openverse_available_after:
        raise _OpenverseUnavailable("Openverse en pausa temporal tras un fallo de servicio.")
    if _openverse_last_request is not None:
        delay=OPENVERSE_INTERVAL-(now-_openverse_last_request)
        if delay>0:
            if quick:raise _OpenverseUnavailable("Openverse en espera de su intervalo de consulta.")
            if progress:progress(f"Openverse: respetando el intervalo entre consultas ({delay:.0f} s).")
            time.sleep(delay)
    _openverse_last_request=time.monotonic()
    params={"q":query,"license":"cc0,by","category":"illustration",
            "mature":"false","page_size":15,"filter_dead":"true"}
    try:
        url=OPENVERSE_API+"?"+urlencode(params)
        data=get_json(url,timeout=4) if quick else get_json(url)
        if not isinstance(data,dict) or not isinstance(data.get("results"),list):
            raise ValueError("respuesta no válida")
        return data["results"]
    except urllib.error.HTTPError as exc:
        delay=OPENVERSE_COOLDOWN
        if exc.headers:
            try:delay=max(delay,int(exc.headers.get("Retry-After","0")))
            except (TypeError,ValueError):pass
        # A quota refusal can legitimately last longer than a minute.
        if exc.code==429 and not (exc.headers and exc.headers.get("Retry-After")):
            delay=max(delay,3600)
        _openverse_available_after=time.monotonic()+delay
        raise _OpenverseUnavailable(f"Openverse: HTTP {exc.code}") from exc
    except (OSError,ValueError,TypeError) as exc:
        _openverse_available_after=time.monotonic()+OPENVERSE_COOLDOWN
        raise _OpenverseUnavailable(f"Openverse: {type(exc).__name__}") from exc


def _openverse_record(item, query):
    """Normaliza los metadatos de Openverse; no confía en la licencia del buscador a ciegas."""
    if not isinstance(item,dict) or item.get("mature") or item.get("category")!="illustration":
        return None
    if item.get("license") not in {"cc0","by"}:
        return None
    try:
        identity=str(UUID(str(item.get("id",""))))
    except (ValueError,TypeError,AttributeError):
        return None
    source=item.get("foreign_landing_url") or ""
    try:
        site=urlparse(source)
        if not isinstance(source,str) or site.scheme!="https" or not site.hostname or site.username or site.password:
            return None
    except (ValueError,TypeError,AttributeError):
        return None
    tags=" ".join(str(tag.get("name","")) for tag in (item.get("tags") or []) if isinstance(tag,dict))
    # La miniatura se solicita al endpoint oficial con ID validado, nunca a
    # URLs de miniatura de terceros aportadas libremente por un resultado.
    thumb=OPENVERSE_API+identity+"/thumb/"
    return {"title":str(item.get("title") or ""),"source_url":source,
            "image_url":str(item.get("url") or ""),"download_url":thumb,
            "license":str(item.get("license","")).upper()+" "+str(item.get("license_version") or ""),
            "license_url":str(item.get("license_url") or ""),"artist":str(item.get("creator") or ""),
            "description":"illustration "+tags,"search_term":query,"direction":0,
            "search_provider":"Openverse","provider_source":str(item.get("source") or ""),
            "openverse_id":identity,"license_metadata_requires_review":True}


def _likely_isolated(path):
    """Lightweight check matching the local pose preparer's basic requirements."""
    with Image.open(path) as source:
        for i in range(min(int(getattr(source,"n_frames",1)),8)):
            source.seek(i)
            image=source.convert("RGBA")
            if max(image.size)>512:
                image.thumbnail((512,512),Image.Resampling.LANCZOS)
            alpha=image.getchannel("A")
            bbox=alpha.getbbox()
            if not bbox or min(bbox[2]-bbox[0],bbox[3]-bbox[1])<4:
                continue
            if alpha.getextrema()[0]<255:
                return True
            corners=[image.getpixel(xy)[:3] for xy in
                     [(0,0),(image.width-1,0),(0,image.height-1),(image.width-1,image.height-1)]]
            if any(max(c[i] for c in corners)-min(c[i] for c in corners)>34 for i in range(3)):
                continue
            # A flat block with no visible subject will not survive background removal.
            if any(hi-lo>34 for lo,hi in image.convert("RGB").getextrema()):
                return True
    return False


def _download_reference(record,url,folder,records,errors,quick=False):
    global _openverse_available_after
    dest=folder/f"{uuid4().hex[:12]}.img"
    try:
        if quick:_download_image(url,dest,timeout=4)
        else:_download_image(url,dest)
        w,h,digest=_image_info(dest)
        if not _likely_isolated(dest):
            raise ValueError("La imagen no contiene una figura aislada con fondo simple.")
        if any(other.get("sha256")==digest for other in records):
            dest.unlink(missing_ok=True)
            return
        records.append({**record,"file":dest.name,"width":w,"height":h,"sha256":digest})
    except Exception as exc:
        dest.unlink(missing_ok=True)
        errors.append(f"{record.get('search_provider','Web')} · {record['title']}: {exc}")
        if record.get("search_provider")=="Openverse" and isinstance(exc,urllib.error.HTTPError) and exc.code==429:
            wait=3600
            if exc.headers and exc.headers.get("Retry-After"):
                try:wait=max(OPENVERSE_COOLDOWN,int(exc.headers["Retry-After"]))
                except (TypeError,ValueError):pass
            _openverse_available_after=time.monotonic()+wait
            raise _OpenverseUnavailable("Openverse alcanzó su cuota de miniaturas.") from exc


def _catalogue_identity(name,root):
    identity=pokemon_asset_identity(name)
    try:
        catalog=json.loads((Path(root)/"ALTURAS_POKEMON.json").read_text(encoding="utf-8-sig"))["pokemon"]
        if identity:
            return identity[0],catalog.get(str(identity[0]),{}).get("name",identity[1])
        clean=_plain(_clean_mob_name(name) or name)
        for key,row in catalog.items():
            if clean==_plain(row["name"]):
                return int(key),row["name"]
    except (OSError,ValueError,TypeError,KeyError):
        pass
    return identity


def name_variants(name, root):
    clean = _clean_mob_name(name) or str(name)
    variants = [clean, _plain_text(clean)]
    identity = _catalogue_identity(name,root)
    if identity:variants.append(identity[1])
    return list({v.strip().casefold():v.strip() for v in variants if v.strip()}.values())


def _plain(value):
    return re.sub(r"[^a-z0-9]+"," ",_plain_text(re.sub(r"<[^>]*>"," ",str(value))).casefold()).strip()


def _licensed(record):
    """Metadatos mínimos para uso automático; no certifican derechos de terceros."""
    try:
        license_url = urlparse(record.get("license_url",""))
    except (TypeError,ValueError,AttributeError):
        return False
    if license_url.scheme not in ("https","http") or license_url.hostname not in (
            "creativecommons.org","www.creativecommons.org"):
        return False
    path = license_url.path.strip("/").lower()
    public = path.startswith("publicdomain/zero/")
    by = bool(re.fullmatch(r"licenses/by/[0-9.]+(?:/[a-z-]+)?",path))
    if not (public or by) or not record.get("source_url") or not record.get("license"):
        return False
    return public or bool(_plain(record.get("artist","")))


def _appropriate(record, variants):
    title = _plain(record.get("title",""))
    desc = _plain(record.get("description",""))
    # Se requiere coincidencia explícita del nombre, no una coincidencia
    # de la consulta de búsqueda en un archivo sin relación con el mob.
    if not any(f" {_plain(v)} " in f" {title} " for v in variants if _plain(v)):
        return False
    text = title+" "+desc
    blocked = ("screenshot","video game sprite","sprite sheet","spritesheet","game screenshot",
               "official artwork","game asset","ragnarok online","pokemon","pokémon","fan art",
               "fanart","cosplay","photograph","photography","logo","trademark")
    if any(_plain(word) in text for word in blocked):
        return False
    return any(token in text for token in ("illustration","drawing","pixel art","clip art",
                                          "clipart","cartoon","creature","monster","character","original art"))


def _public_https(url):
    info=urlparse(str(url))
    if info.scheme!="https" or not info.hostname or info.username or info.password or info.port not in (None,443):
        raise ValueError("Solo se admiten URL HTTPS públicas de imágenes.")
    addresses=socket.getaddrinfo(info.hostname,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("La URL no apunta a una dirección pública.")
    return info


class _PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public_https(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def _download_image(url,dest,timeout=25):
    _public_https(url)
    opener=urllib.request.build_opener(_PublicRedirect())
    req=urllib.request.Request(url,headers={"User-Agent":"HikariRO-Mob-Create/6.22 (reference images)"})
    with opener.open(req,timeout=timeout) as response:
        _public_https(response.geturl())
        size=response.headers.get("Content-Length")
        if size and int(size)>MAX_BYTES:
            raise ValueError("Imagen demasiado grande (máximo 20 MiB).")
        data=response.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("Imagen demasiado grande (máximo 20 MiB).")
    dest.write_bytes(data)


def _image_info(path):
    if path.stat().st_size>MAX_BYTES:
        raise ValueError("Imagen demasiado grande (máximo 20 MiB).")
    with Image.open(path) as image:
        if image.format not in IMAGE_FORMATS or image.width*image.height>MAX_PIXELS:
            raise ValueError("Formato o resolución de imagen no admitidos.")
        width,height=image.size
        image.verify()
    return width,height,hashlib.sha256(path.read_bytes()).hexdigest()


def _save(folder,name,records,source_type,variants=None,errors=None,candidates=None,search_status=None,providers=None):
    manifest={
        "query":str(name),"source_type":source_type,
        "reference_count":len(records),"references":records,
        "search_variants":variants or [],"search_errors":errors or [],
        "candidates":candidates or [],
        "search_status":search_status or ("found" if records else "no_reusable_reference"),
        "search_providers":providers or {},
    }
    path=folder/MANIFEST
    path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    return {**manifest,"name":str(name),"reference_folder":str(folder),"manifest":str(path)}


def _cached(folder,name,kind,variants=None,third_party=False):
    path=folder/MANIFEST
    if not path.is_file():
        return None
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
        if data.get("query","").casefold()!=str(name).casefold() or data.get("source_type")!=kind:
            return None
        # Un resultado vacío, incluido el guardado por versiones anteriores
        # durante una caída de Wikimedia, no es una caché gráfica válida.
        if not data.get("references"):
            return None
        for record in data["references"]:
            file=folder/record["file"]
            if file.parent.resolve()!=folder.resolve() or not file.is_file():
                return None
            if _image_info(file)[2]!=record.get("sha256"):
                return None
            if kind=="user_authorized_image" and record.get("authorized") is not True:
                return None
            if kind=="licensed_web_illustration" and (
                    third_party or not _licensed(record) or not _appropriate(record,variants or [name])):
                return None
        return {**data,"name":str(name),"reference_folder":str(folder),"manifest":str(path)}
    except (OSError,ValueError,TypeError,KeyError):
        return None


def import_visual_reference(name,root,source,source_type,authorized):
    """Guarda el recurso proporcionado explícitamente con su autorización."""
    if authorized is not True:
        raise ValueError("Confirma que tienes permiso para usar y adaptar la imagen.")
    # Nueva ejecución para no destruir la referencia autorizada anterior si
    # se produce un fallo de descarga o validación.
    base=Path(root)/"PROYECTOS"/slug(name)/"REFERENCIAS_PROPIAS"
    folder=base/"EJECUCIONES"/uuid4().hex[:12]
    folder.mkdir(parents=True,exist_ok=False)
    file=folder/"imagen"
    try:
        if source_type=="url":
            _download_image(source,file)
        elif source_type=="pc":
            src=Path(source)
            if not src.is_file() or src.stat().st_size>MAX_BYTES:
                raise ValueError("No se encontró la imagen o supera 20 MiB.")
            shutil.copyfile(src,file)
        else:
            raise ValueError("Origen de imagen no válido.")
        w,h,digest=_image_info(file)
        with Image.open(file) as im:
            extension={"JPEG":"jpg","TIFF":"tif"}.get(im.format,im.format.lower())
        final=file.with_suffix("."+extension)
        file.rename(final)
        record={"file":final.name,"title":str(name),"source_url":str(source) if source_type=="url" else "",
                "source_type":source_type,"authorized":True,"license":"autorización declarada por el usuario",
                "width":w,"height":h,"sha256":digest,"direction":0}
        result=_save(folder,name,[record],"user_authorized_image")
        (base/"ACTIVA.json").write_text(json.dumps({"folder":folder.name}),encoding="utf-8")
        return result
    except Exception:
        shutil.rmtree(folder,ignore_errors=True)
        raise


def _own_reference(name,root):
    base=Path(root)/"PROYECTOS"/slug(name)/"REFERENCIAS_PROPIAS"
    try:
        active=json.loads((base/"ACTIVA.json").read_text(encoding="utf-8"))["folder"]
        if not re.fullmatch(r"[a-f0-9]{12}",active):
            return None
        return _cached(base/"EJECUCIONES"/active,name,"user_authorized_image")
    except (OSError,KeyError,ValueError,TypeError):
        return None


def search_visual_references(name,root,progress=None,force_refresh=False,catalogue_lookup=True,quick=False):
    """Selecciona arte original reutilizable; no usa bancos de sprites de juegos."""
    prior=_own_reference(name,root)
    if prior and prior["reference_count"]:
        if progress:progress(f"{name}: usando la imagen propia/autorizada importada anteriormente.")
        return prior
    variants=name_variants(name,root)
    folder=Path(root)/"PROYECTOS"/slug(name)/"REFERENCIAS_VISUALES_WEB"
    folder.mkdir(parents=True,exist_ok=True)
    third_party=bool(_catalogue_identity(name,root))
    if third_party and not catalogue_lookup:
        # La generación no puede utilizar fichas de personajes existentes.
        # No gastar cientos de llamadas buscando sprites de un juego.
        return _save(folder,name,[],"licensed_web_illustration",variants,
                     search_status="requires_authorized_image",providers={"Wikimedia":"not_applicable","Openverse":"not_applicable"})
    cached=_cached(folder,name,"licensed_web_illustration",variants,third_party)
    if cached is not None and not force_refresh:
        if progress:progress(f"{name}: {cached['reference_count']} referencias visuales en caché.")
        return cached
    # Para identidades conocidas de juegos, la búsqueda sirve de catálogo de
    # referencias; no se descarga/reconstruye automáticamente arte del personaje.
    queries=list(dict.fromkeys(f"{v} {suffix}" for v in variants for suffix in
                               (("illustration",) if third_party or quick else ("pixel art","creature illustration"))))[:2 if quick else 6]
    max_records=1 if quick else 6
    records,errors,candidates,seen=[],[],[],set()
    unavailable=False
    providers={"Wikimedia":"searched"}
    for query in queries:
        if progress:progress(f"Wikimedia · {query}")
        params={"action":"query","generator":"search","gsrsearch":query,"gsrnamespace":6,
                "gsrlimit":15,"prop":"imageinfo","iiprop":"url|mime|extmetadata|size",
                "iiurlwidth":1200,"format":"json","formatversion":2}
        try:
            url=COMMONS_API+"?"+urlencode(params)
            data=_commons_query(url,progress,quick=True) if quick else _commons_query(url,progress)
        except _CommonsUnavailable as exc:
            errors.append(f"{query}: {exc}")
            unavailable=True
            providers["Wikimedia"]="unavailable"
            if progress:progress(f"{name}: Wikimedia no disponible ({exc}); probando fuentes alternativas.")
            break
        pages=data.get("query",{}).get("pages",[])
        if isinstance(pages,dict):pages=list(pages.values())
        attempted=0
        for page in pages:
            infos=page.get("imageinfo") or []
            if not infos:continue
            info=infos[0]; ext=info.get("extmetadata",{})
            source=info.get("descriptionurl","")
            if not source or source in seen:continue
            seen.add(source)
            record={"title":page.get("title",""),"source_url":source,
                    "image_url":info.get("url",""),"license":(ext.get("LicenseShortName") or {}).get("value",""),
                    "license_url":(ext.get("LicenseUrl") or {}).get("value",""),
                    "artist":(ext.get("Artist") or {}).get("value",""),
                    "description":(ext.get("ImageDescription") or {}).get("value",""),
                    "search_term":query,"direction":0,"search_provider":"Wikimedia","provider_source":"Wikimedia Commons"}
            candidates.append(record)
            if third_party or len(records)>=max_records or (quick and attempted>=1) or not _licensed(record) or not _appropriate(record,variants):
                continue
            mime=info.get("mime","")
            if mime not in ("image/png","image/webp","image/jpeg","image/gif"):continue
            url=info.get("url") if mime=="image/gif" else (info.get("thumburl") or info.get("url"))
            if not url or urlparse(url).hostname!="upload.wikimedia.org":continue
            attempted+=1
            if quick:_download_reference(record,url,folder,records,errors,quick=True)
            else:_download_reference(record,url,folder,records,errors)
        if len(records)>=max_records:break
    if records:
        providers["Wikimedia"]="found"
    # Búsqueda secundaria para arte original: Openverse indexa múltiples
    # colecciones. No se repiten llamadas para personajes de juegos conocidos.
    if not records and not third_party:
        providers["Openverse"]="searched"
        # Una consulta por alias principal, hasta dos nombres, sin páginas extra.
        openverse_queries=list(dict.fromkeys(f"{v} illustration" for v in variants))[:2]
        seen_openverse=set()
        for query in openverse_queries:
            if progress:progress(f"Openverse · {query}")
            try:
                items=_openverse_query(query,progress,quick=True) if quick else _openverse_query(query,progress)
            except _OpenverseUnavailable as exc:
                errors.append(f"{query}: {exc}")
                providers["Openverse"]="unavailable"
                unavailable=True
                if progress:progress(f"{name}: {exc}")
                break
            attempted=0
            for item in items:
                record=_openverse_record(item,query)
                if record is None:continue
                source=record["source_url"]
                if source in seen_openverse:continue
                # Permite reintentar mediante una miniatura de Openverse si
                # falló la descarga directa de un resultado de Commons.
                if (quick and attempted>=1) or not _licensed(record) or not _appropriate(record,variants):continue
                seen_openverse.add(source)
                candidates.append(record)
                try:
                    attempted+=1
                    if quick:_download_reference(record,record["download_url"],folder,records,errors,quick=True)
                    else:_download_reference(record,record["download_url"],folder,records,errors)
                except _OpenverseUnavailable as exc:
                    providers["Openverse"]="unavailable"
                    unavailable=True
                    if progress:progress(str(exc))
                    break
                if len(records)>=max_records:break
            if records or providers["Openverse"]=="unavailable":break
        if records:providers["Openverse"]="found"
    if unavailable and not records and cached is not None:
        # Una actualización fallida no debe invalidar arte previamente validado.
        if progress:progress(f"{name}: se conserva la referencia gráfica válida anterior; actualización pendiente.")
        return {**cached,"refresh_status":"service_unavailable","refresh_errors":errors}
    status=("found" if records else "requires_authorized_image" if third_party else
            "service_unavailable" if unavailable else "no_reusable_reference")
    return _save(folder,name,records,"licensed_web_illustration",queries,errors,candidates,status,providers)


def missing_reference_message(name,refs):
    status=refs.get("search_status")
    if status=="requires_original_design":
        return (f"«{name}» identifica un personaje de un juego conocido. Utiliza una criatura original y su ilustración propia o reutilizable; no se reconstruye el personaje existente.")
    if status=="service_unavailable":
        unavailable=", ".join(k for k,v in (refs.get("search_providers") or {}).items() if v=="unavailable")
        return (f"No se pudo completar la búsqueda de «{name}»: {unavailable or 'un buscador'} no está disponible temporalmente. "
                "Vuelve a intentarlo más tarde o importa una imagen propia/autorizada. "
                "No se ha modificado el SPR original ni se ha generado una salida.")
    if status=="requires_authorized_image":
        return (f"«{name}» necesita una referencia gráfica propia o autorizada. "
                "Las fichas online no aportan permiso de adaptación. "
                "Usa CREAR DESDE IMAGEN o IMPORTAR CARPETA DE REFERENCIAS.")
    return (f"No hay referencias gráficas reutilizables para «{name}». "
            "Importa una imagen propia/autorizada desde CREAR DESDE IMAGEN "
            "o vuelve a buscar más tarde. No se reutiliza el SPR original.")


class MissingVisualReference(RuntimeError):
    def __init__(self,name,refs):
        self.status=refs.get("search_status","no_reusable_reference")
        self.providers=refs.get("search_providers",{})
        super().__init__(missing_reference_message(name,refs))


def import_reference_folder(names,root,folder,authorized,progress=None):
    """Asocia imágenes propias/autorizadas por nombre exacto, alias o ID."""
    if authorized is not True:
        raise ValueError("Confirma que puedes utilizar y adaptar todas las imágenes de la carpeta.")
    folder=Path(folder)
    if not folder.is_dir():
        raise ValueError("Selecciona una carpeta válida.")
    extensions={".png",".jpg",".jpeg",".webp",".gif",".bmp",".tif",".tiff"}
    files=sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in extensions)
    # Indexar los nombres para no buscar archivos en Internet ni adivinar.
    indexed=[]
    for path in files:
        variants={_plain(v) for v in name_variants(path.stem,root)}
        identity=_catalogue_identity(path.stem,root)
        indexed.append((path,variants,identity[0] if identity else None))
    imported,pending=[],[]
    names=list(dict.fromkeys(str(name) for name in names))
    for name in names:
        exact=[path for path,_,_ in indexed if path.stem.casefold()==name.casefold()]
        variants={_plain(v) for v in name_variants(name,root)}
        identity=_catalogue_identity(name,root)
        identifier=identity[0] if identity else None
        candidates=exact or [path for path,alias,number in indexed
            if ((identifier is not None and number==identifier) or bool(variants & alias))
            and not (identifier is not None and number is not None and identifier!=number)]
        if len(candidates)!=1:
            reason=("No hay imagen con nombre o alias coincidente." if not candidates else
                    "Hay varias imágenes coincidentes; deja solo una o usa el nombre exacto del SPR.")
            pending.append({"mob":name,"error":reason})
            continue
        try:
            result=import_visual_reference(name,root,str(candidates[0]),"pc",True)
            imported.append({"mob":name,"file":str(candidates[0]),"manifest":result["manifest"]})
            if progress:progress(f"{name}: referencia importada ({candidates[0].name}).")
        except (OSError,ValueError,Image.DecompressionBombError) as exc:
            pending.append({"mob":name,"error":str(exc)})
    return {"reference_import":True,"imported":imported,"pending":pending,"total_mobs":len(names)}

