#!/usr/bin/env python3
"""
Filtros y utilidades compartidas para becario-finder-agent (multicarrera).
Usado tanto por scripts/buscar_vacantes.py (bolsas de trabajo) como por
scripts/portales_empresas.py (portales corporativos directos).
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Filtro de títulos de Becario / Practicante / Intern (adaptable a cualquier área)
# ---------------------------------------------------------------------------

DEFAULT_INTERN_KEYWORDS = (
    "intern",
    "interns",
    "internship",
    "internships",
    "becario",
    "becaria",
    "becarios",
    "practicante",
    "practicantes",
    "prácticas",
    "practicas",
    "trainee",
    "pasante",
    "semillero",
    "co-op",
    "apprentice",
    "apprenticeship",
    "estudiante",
    "working student",
    "student intern",
    "student program",
    "student trainee",
    "early career program",
    "early talent program",
)

# Palabras demasiado amplias si el usuario dejó la plantilla vieja en busquedas.json:
# - "student" suelto deja pasar puestos de staff como "Student Success Specialist".
# - "manager" / "architect" / "lead" en exclusiones descartaban internships reales de
#   Marketing, Producto, Operaciones, Finanzas o TI ("Brand Management Intern",
#   "Product Manager Intern", "Project Manager Intern", "Solutions Architect Intern").
_UNSAFE_STANDALONE_INTERN_WORDS = {"student", "early career", "early talent", "coop"}
_ROLE_WORDS_VALID_IN_INTERNSHIPS = {"manager", "architect", "lead", "lead "}

SENIORITY_PATTERN = re.compile(
    r"(\bsenior\b|\bsr\.?(?:\s|$)|\bstaff\b|\bprincipal\b|\bdirector\b|\bvp\b|\bhead of\b|"
    r"\bjefe\b|\bgerente\b|\bcoordinador\s+senior\b)",
    re.IGNORECASE,
)

# Puestos de quien coordina o recluta el programa de becarios, no para el becario.
PROGRAM_ADMIN_PATTERN = re.compile(
    r"\b(intern(ship)?s?|becarios?|early career|campus|university)\s+"
    r"(program\s+|relations\s+)?(manager|coordinator|recruiter|lead|specialist|advisor)\b",
    re.IGNORECASE,
)


def build_title_filter(cfg: dict[str, Any]) -> Callable[[str], bool]:
    """
    Construye el filtro is_intern_relevant(title) a partir de config/busquedas.json.
    Protege vacantes válidas de todas las carreras (ej. 'Brand Management Intern',
    'Project Manager Intern', 'Product Manager Intern') sin dejar pasar vacantes senior
    ni reclutadores universitarios.
    """
    raw_keywords = cfg.get("intern_keywords")
    if raw_keywords:
        cleaned_kw: list[str] = []
        for k in raw_keywords:
            ks = str(k).strip()
            if not ks:
                continue
            if ks.lower() in _UNSAFE_STANDALONE_INTERN_WORDS:
                continue
            cleaned_kw.append(ks)
        for safe_extra in (
            "working student",
            "student intern",
            "student program",
            "student trainee",
            "early career program",
            "early talent program",
        ):
            if safe_extra not in {c.lower() for c in cleaned_kw}:
                cleaned_kw.append(safe_extra)
        intern_keywords = tuple(cleaned_kw) if cleaned_kw else DEFAULT_INTERN_KEYWORDS
    else:
        intern_keywords = DEFAULT_INTERN_KEYWORDS

    raw_excludes = [str(k).strip().lower() for k in (cfg.get("exclude_title_keywords") or []) if str(k).strip()]
    custom_excludes = [
        k for k in raw_excludes if k not in _ROLE_WORDS_VALID_IN_INTERNSHIPS
    ]

    intern_pattern = re.compile(
        r"\b(" + "|".join(re.escape(k) for k in intern_keywords) + r")\b",
        re.IGNORECASE,
    )

    def is_intern_relevant(title: str) -> bool:
        if not title or not intern_pattern.search(title):
            return False
        if SENIORITY_PATTERN.search(title):
            return False
        if PROGRAM_ADMIN_PATTERN.search(title):
            return False
        t_low = title.lower()
        for bad in custom_excludes:
            if re.search(r"\b" + re.escape(bad.strip()) + r"\b", t_low):
                return False
        return True

    return is_intern_relevant


# ---------------------------------------------------------------------------
# Ubicaciones generalizables (cualquier país/ciudad configurada por el estudiante)
# ---------------------------------------------------------------------------

NEW_MEXICO_PATTERN = re.compile(r"\bnew\s+m[eé]xico\b|,\s*NM\b", re.IGNORECASE)

REMOTE_PATTERN = re.compile(
    r"\b(remote|remoto|home office|teletrabajo|anywhere|distributed|virtual)\b",
    re.IGNORECASE,
)

LATAM_PATTERN = re.compile(
    r"\b(latam|latin america|latinoam[eé]rica|americas|am[eé]rica latina|anywhere|worldwide|global)\b",
    re.IGNORECASE,
)

US_STATE_SUFFIX_PATTERN = re.compile(
    r",\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|"
    r"MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\b"
)

US_COUNTRY_PATTERN = re.compile(
    r"(\bUSA\b|\bUnited States\b|\bU\.S\.A\.?\b|\bU\.S\.\b|(?:^|[\s,(\-/])US(?:$|[\s,)\-/]))"
)

FOREIGN_OTHER_PATTERN = re.compile(
    r"\b(canada|united kingdom|\buk\b|emea|europe|apac|india|brazil|brasil|argentina|"
    r"colombia|chile|peru|per[uú]|spain|espa[ñn]a|germany|france|singapore|australia|"
    r"japan|china|ireland|netherlands|poland|costa rica|guatemala|uruguay|ecuador|philippines)\b",
    re.IGNORECASE,
)


def _compile_word_list(words: list[str]) -> re.Pattern[str] | None:
    cleaned = [w.strip() for w in words if w and w.strip()]
    if not cleaned:
        return None
    return re.compile(r"\b(" + "|".join(re.escape(w) for w in cleaned) + r")\b", re.IGNORECASE)


def _split_locations(location: str) -> list[str]:
    parts = re.split(r"\s*(?:;|\||\n| / | or )\s*", location or "")
    return [p.strip() for p in parts if p and p.strip()]


def is_us_only_location(location: str, target_is_mexico: bool = True) -> bool:
    """Detecta ubicaciones de EE. UU. (incluyendo 'New Mexico' / ', NM' cuando el país objetivo es México)."""
    loc = (location or "").strip()
    if not loc:
        return False
    segments = _split_locations(loc) or [loc]
    any_us = False
    for seg in segments:
        seg_check = NEW_MEXICO_PATTERN.sub(" ", seg) if target_is_mexico else seg
        if target_is_mexico and re.search(r"\b(m[eé]xico|mexico|cdmx|edomex)\b", seg_check, re.IGNORECASE):
            return False
        if (
            (target_is_mexico and NEW_MEXICO_PATTERN.search(seg))
            or US_STATE_SUFFIX_PATTERN.search(seg)
            or US_COUNTRY_PATTERN.search(seg_check)
        ):
            any_us = True
    return any_us


def is_allowed_board_location(
    location: str,
    region_tag: str,
    cfg: dict[str, Any],
    is_remote: bool = False,
) -> bool:
    """
    Valida ubicaciones provenientes de bolsas (LinkedIn, Indeed, JSearch, Adzuna):
      - Respeta exclude_us_locations_for_non_us_regions (incluyendo el caso 'New Mexico').
      - Respeta listas opcionales allowed_cities_or_zones y excluded_cities en busquedas.json
        cuando la vacante NO es remota.
    """
    loc = (location or "").strip()
    if not loc:
        return True

    exclude_us = bool(cfg.get("exclude_us_locations_for_non_us_regions", True))
    if exclude_us and not region_tag.upper().startswith("US"):
        if is_us_only_location(loc, target_is_mexico=True):
            return False

    effective_remote = is_remote or "REMOTE" in region_tag.upper() or bool(REMOTE_PATTERN.search(loc))
    if not effective_remote:
        allowed_pat = _compile_word_list(cfg.get("allowed_cities_or_zones") or [])
        excluded_pat = _compile_word_list(cfg.get("excluded_cities") or [])
        loc_clean = NEW_MEXICO_PATTERN.sub(" ", loc)
        if excluded_pat and excluded_pat.search(loc_clean):
            if not (allowed_pat and allowed_pat.search(loc_clean)):
                return False
        if allowed_pat and not allowed_pat.search(loc_clean):
            # Si solo dice el país (ej. "México") sin ciudad específica, no descartar a ciegas
            if not re.fullmatch(r"\s*(m[eé]xico|mexico)\s*", loc_clean, re.IGNORECASE):
                return False

    return True


def classify_portal_location(
    location: str,
    loc_cfg: dict[str, Any],
    is_remote_flag: bool = False,
    context: str = "",
    title_hint: str = "",
) -> tuple[bool, str, bool]:
    """
    Evalúa si la ubicación de un portal corporativo coincide con la configuración
    geográfica del estudiante (config/portales_empresas.json -> location_filter).
    Retorna (es_relevante, region_tag, is_remote).
    """
    target_countries = loc_cfg.get("target_countries") or ["México", "Mexico", "MX", "MEX"]
    target_lower = {c.strip().lower() for c in target_countries if c.strip()}
    target_is_mx = bool(target_lower & {"mexico", "méxico", "mx", "mex"})

    country_pat = _compile_word_list(target_countries)
    allowed_zones_pat = _compile_word_list(loc_cfg.get("allowed_cities_or_zones") or [])
    excluded_cities_pat = _compile_word_list(loc_cfg.get("excluded_cities") or [])
    allow_remote_latam = bool(loc_cfg.get("allow_remote_latam", True))
    tag_local = str(loc_cfg.get("region_tag_local") or "LOCAL")
    tag_remote = str(loc_cfg.get("region_tag_remote") or "LOCAL-REMOTE")

    loc = (location or "").strip()
    is_remote = is_remote_flag or bool(REMOTE_PATTERN.search(loc))

    for seg in _split_locations(loc) or [loc]:
        seg_remote = is_remote_flag or bool(REMOTE_PATTERN.search(seg))
        seg_clean = NEW_MEXICO_PATTERN.sub(" ", seg) if target_is_mx else seg

        has_us = bool(
            (target_is_mx and NEW_MEXICO_PATTERN.search(seg))
            or US_STATE_SUFFIX_PATTERN.search(seg)
            or US_COUNTRY_PATTERN.search(seg_clean)
        )
        # Otros países que NO están dentro de target_countries
        foreign_match = FOREIGN_OTHER_PATTERN.search(seg_clean)
        has_other_foreign = bool(foreign_match and foreign_match.group(0).lower() not in target_lower)

        has_target_country = bool(country_pat and country_pat.search(seg_clean))
        has_allowed_zone = bool(allowed_zones_pat and allowed_zones_pat.search(seg_clean))

        if (has_us or has_other_foreign) and not has_target_country:
            continue

        if has_target_country or (has_allowed_zone and not has_us and not has_other_foreign):
            if seg_remote:
                return True, tag_remote, True
            combined_hint = f"{seg_clean} {title_hint}".strip()
            if excluded_cities_pat and excluded_cities_pat.search(combined_hint) and not has_allowed_zone:
                continue
            if allowed_zones_pat and not allowed_zones_pat.search(combined_hint):
                # Si la vacante solo dice el país ("Mexico") sin ciudad, se acepta con aviso de confirmar
                if re.fullmatch(r"\s*(" + "|".join(re.escape(c) for c in target_countries) + r")\s*", seg_clean, re.IGNORECASE):
                    return True, f"{tag_local}-POR-CONFIRMAR", False
                continue
            return True, tag_local, False

        if seg_remote and allow_remote_latam and LATAM_PATTERN.search(seg_clean) and not has_us and not has_other_foreign:
            return True, tag_remote, True

    # "Remote" sin país ni región: solo se acepta si la descripción menciona el país objetivo o LATAM
    loc_clean = NEW_MEXICO_PATTERN.sub(" ", loc) if target_is_mx else loc
    has_any_foreign = bool(
        (target_is_mx and NEW_MEXICO_PATTERN.search(loc))
        or US_STATE_SUFFIX_PATTERN.search(loc)
        or US_COUNTRY_PATTERN.search(loc_clean)
        or (FOREIGN_OTHER_PATTERN.search(loc_clean) and FOREIGN_OTHER_PATTERN.search(loc_clean).group(0).lower() not in target_lower)  # type: ignore[union-attr]
    )
    if is_remote and not has_any_foreign:
        stripped = REMOTE_PATTERN.sub("", loc).strip(" ,-–()")
        if not stripped and context:
            if (country_pat and country_pat.search(context)) or (
                allow_remote_latam and re.search(r"\b(latam|latin america|latinoam[eé]rica|am[eé]rica latina)\b", context, re.IGNORECASE)
            ):
                return True, tag_remote, True

    return False, "", False


# ---------------------------------------------------------------------------
# Booleanos seguros y llaves de deduplicación entre fuentes
# ---------------------------------------------------------------------------


def coerce_bool(value: Any, default: bool = False) -> bool:
    """Convierte valores de pandas/JSON a bool sin tratar NaN como True."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if math.isnan(value):
            return default
        return bool(value)
    if isinstance(value, int):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("", "nan", "none", "nat", "<na>", "null"):
        return default
    if text in ("true", "1", "yes", "si", "sí"):
        return True
    if text in ("false", "0", "no"):
        return False
    return default


_GENERIC_COMPANIES = {
    "",
    "no especificada",
    "ver en get on board",
    "confidencial",
    "importante empresa",
}


def _normalize_key_part(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", ascii_only.lower()).strip()


def make_job_id(title: str, company: str, url: str) -> str:
    base = url.split("?")[0].strip().lower() if url else f"{title.lower()}|{company.lower()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def make_title_company_key(title: str, company: str) -> str:
    """Llave secundaria (empresa + título normalizados) para evitar duplicados entre portales y bolsas."""
    comp_raw = (company or "").strip().lower()
    if comp_raw in _GENERIC_COMPANIES:
        return ""
    c_norm = _normalize_key_part(company)
    t_norm = _normalize_key_part(title)
    if not c_norm or not t_norm:
        return ""
    return f"{c_norm}|{t_norm}"
