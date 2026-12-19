"""Clasificación reproducible de arquetipos; sin red, modelos ni dependencias IA."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from creator import pokemon_asset_identity

PROFILE_FILE = "PERFILES_MOBS.json"
ARCHETYPES = {
    "melee": ("raydric", "c_raydric"),
    "ranged": ("raydric_archer", "c_raydric_archer"),
    "jumping": ("poporing",),
    "quadruped": ("cramp",),
    "flying": ("creamy",),
    "floating": ("crystal_1", "crystal_2"),
}
LABELS = {
    "melee": "Cuerpo a cuerpo", "ranged": "A distancia", "jumping": "Saltarín",
    "quadruped": "Terrestre / cuadrúpedo", "flying": "Volador", "floating": "Flotante / acuático",
}


def _key(value):
    return re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", str(value))
                  .encode("ascii", "ignore").decode().casefold()).strip("_")


def load_profiles(root):
    path = Path(root) / PROFILE_FILE
    if not path.is_file():
        return {"archetypes": ARCHETYPES, "pokemon": {}, "overrides": {}}
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    templates = {**ARCHETYPES, **raw.get("archetypes", {})}
    identities = {}
    for archetype, numbers in raw.get("pokemon", {}).items():
        if archetype not in templates:
            raise ValueError(f"Arquetipo no reconocido en {PROFILE_FILE}: {archetype}")
        for number in numbers:
            number = int(number)
            if number in identities:
                raise ValueError(f"Pokémon {number} duplicado en {PROFILE_FILE}.")
            identities[number] = archetype
    overrides = {_key(name): value for name, value in raw.get("overrides", {}).items()}
    return {"archetypes": templates, "pokemon": identities, "overrides": overrides,
            "approximate_ids": set(raw.get("approximate_ids", []))}


def classify_mob(name, profiles):
    """Prioriza perfiles explícitos; solo infiere nombres con indicios claros."""
    name = Path(str(name)).stem
    override = profiles["overrides"].get(_key(name))
    if override is not None:
        if isinstance(override, str):
            override = {"archetype": override}
        return {**override, "source": "local_override", "confidence": "explicit"}
    identity = pokemon_asset_identity(name)
    if identity and identity[0] in profiles["pokemon"]:
        number = identity[0]
        return {"archetype": profiles["pokemon"][number], "pokemon_id": number,
                "source": "local_pokemon_profile",
                "confidence": "approximate" if number in profiles.get("approximate_ids", set()) else "profile"}
    tokens = set(_key(name).split("_"))
    patterns = {
        "ranged": {"archer", "bowman", "arquero", "sniper", "gunner"},
        "jumping": {"slime", "poring", "poporing", "jumping", "blob"},
        "flying": {"bat", "bird", "butterfly", "flying", "winged", "volador"},
        "floating": {"floating", "levitating", "flotante"},
        "quadruped": {"wolf", "horse", "rat", "quadruped", "cuadrupedo"},
        "melee": {"swordsman", "knight", "warrior", "melee", "raydric"},
    }
    hits = [kind for kind, words in patterns.items() if tokens & words]
    if len(hits) == 1:
        return {"archetype": hits[0], "source": "local_name_rule", "confidence": "inferred"}
    return {"archetype": None, "source": "unclassified", "confidence": "unknown"}


def select_mob_template(name, templates, profiles):
    classification = classify_mob(name, profiles)
    archetype = classification.get("archetype")
    preferred = profiles["archetypes"].get(archetype, ())
    if classification.get("template"):
        preferred = (classification["template"],)
    valid = {_key(row["name"]): row for row in templates
             if not row.get("error") and row.get("type", "MOB") in ("MOB", "LEGACY")}
    selected = next((valid[_key(item)] for item in preferred if _key(item) in valid), None)
    if not selected:
        reason = "sin perfil compatible" if not archetype else f"sin plantilla disponible para {archetype}"
        raise ValueError(f"{name}: {reason}. Añade una regla a {PROFILE_FILE} o elige una plantilla manualmente.")
    return {**classification, "archetype": archetype, "template": selected["name"],
            "pair": (selected["spr"], selected["act"])}
