#!/usr/bin/env python3
"""
Buscador generalizado de vacantes de Becario / Practicante / Intern / Trainee
para estudiantes universitarios de cualquier carrera.

Lee la configuración de búsquedas y filtros desde config/busquedas.json
(o config/busquedas.example.json como respaldo), combina python-jobspy
(LinkedIn, Indeed), Get on Board (opcional) y APIs opcionales (JSearch, Adzuna),
deduplica resultados en data/vacantes_vistas.json y guarda los hallazgos nuevos
en data/ultimas_vacantes.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

try:
    from jobspy import scrape_jobs
except ImportError:
    scrape_jobs = None  # type: ignore

ROOT_DIR = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
SEEN_FILE = DATA_DIR / "vacantes_vistas.json"
OUTPUT_FILE = DATA_DIR / "ultimas_vacantes.json"

US_LOCATION_PATTERN = re.compile(
    r"(\bUSA\b|\bUnited States\b|,\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\b)",
    re.IGNORECASE,
)


def clean_text(value: Any, max_len: int | None = None) -> str:
    if value is None:
        return ""
    text = str(value)
    if text.lower() in ("nan", "none", "nat"):
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    if max_len and len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def make_job_id(title: str, company: str, url: str) -> str:
    base = url.split("?")[0].strip().lower() if url else f"{title.lower()}|{company.lower()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def load_config(config_path: str | None) -> tuple[dict[str, Any], Path]:
    if config_path:
        path = Path(config_path)
    elif (CONFIG_DIR / "busquedas.json").exists():
        path = CONFIG_DIR / "busquedas.json"
    else:
        path = CONFIG_DIR / "busquedas.example.json"

    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de configuración: {path}")

    return json.loads(path.read_text(encoding="utf-8")), path


def build_title_filter(cfg: dict[str, Any]):
    intern_keywords = cfg.get("intern_keywords") or [
        "intern",
        "internship",
        "becario",
        "becaria",
        "practicante",
        "trainee",
        "pasante",
    ]
    exclude_keywords = [k.lower() for k in (cfg.get("exclude_title_keywords") or [])]
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(k) for k in intern_keywords) + r")\b",
        re.IGNORECASE,
    )

    def is_intern_relevant(title: str) -> bool:
        t = title.lower()
        if any(bad in t for bad in exclude_keywords):
            return False
        return bool(pattern.search(title))

    return is_intern_relevant


def is_location_allowed(location: str, region_tag: str, exclude_us_for_non_us: bool) -> bool:
    if exclude_us_for_non_us and not region_tag.upper().startswith("US"):
        if US_LOCATION_PATTERN.search(location):
            return False
    return True


def load_seen() -> dict[str, dict[str, str]]:
    if not SEEN_FILE.exists():
        return {}
    try:
        return json.loads(SEEN_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_seen(seen: dict[str, dict[str, str]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps(seen, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_jobspy(
    cfg: dict[str, Any],
    is_intern_relevant,
    hours_old: int,
    results_wanted: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    jobs: list[dict[str, Any]] = []
    warnings: list[str] = []

    if scrape_jobs is None:
        warnings.append("python-jobspy no está instalado en el entorno actual.")
        return jobs, warnings

    exclude_us = bool(cfg.get("exclude_us_locations_for_non_us_regions", True))

    for search in cfg.get("searches", []):
        label = search.get("label", search.get("search_term", "Búsqueda"))
        try:
            df = scrape_jobs(
                site_name=search.get("sites", ["indeed", "linkedin"]),
                search_term=search["search_term"],
                location=search.get("location", ""),
                results_wanted=results_wanted,
                hours_old=hours_old,
                country_indeed=search.get("country_indeed", "Mexico"),
                is_remote=bool(search.get("is_remote", False)),
                fetch_description=True,
                verbose=0,
            )
            if df is None or df.empty:
                continue

            region = search.get("region", "LOCAL")
            for _, row in df.iterrows():
                title = clean_text(row.get("title"))
                company = clean_text(row.get("company"))
                url = clean_text(row.get("job_url") or row.get("job_url_direct"))
                if not title or not url or not is_intern_relevant(title):
                    continue
                loc = clean_text(row.get("location")) or search.get("location", "")
                if not is_location_allowed(loc, region, exclude_us):
                    continue

                jobs.append(
                    {
                        "id": make_job_id(title, company, url),
                        "title": title,
                        "company": company or "No especificada",
                        "location": loc,
                        "region_tag": region,
                        "is_remote": bool(row.get("is_remote"))
                        if row.get("is_remote") is not None
                        else bool(search.get("is_remote", False)),
                        "site": clean_text(row.get("site")),
                        "date_posted": clean_text(row.get("date_posted")),
                        "job_type": clean_text(row.get("job_type")),
                        "url": url,
                        "description": clean_text(row.get("description"), max_len=1800),
                        "source_query": label,
                    }
                )
        except Exception as exc:
            warnings.append(f"JobSpy [{label}]: {exc}")

    return jobs, warnings


def fetch_getonboard(cfg: dict[str, Any], is_intern_relevant) -> tuple[list[dict[str, Any]], list[str]]:
    """Consulta la API pública de Get on Board (ideal para roles digitales, tech, diseño y producto en LATAM)."""
    jobs: list[dict[str, Any]] = []
    warnings: list[str] = []
    if not cfg.get("enable_getonboard", False):
        return jobs, warnings

    allowed_countries = {c.lower() for c in cfg.get("getonboard_allowed_countries", ["remote", "anywhere"])}
    queries = ["becario", "practicante", "trainee", "intern"]
    seen_gob: set[str] = set()

    for q in queries:
        try:
            resp = requests.get(
                "https://www.getonbrd.com/api/v0/search/jobs",
                params={"query": q, "per_page": 25},
                timeout=15,
            )
            resp.raise_for_status()
            for item in resp.json().get("data", []):
                attrs = item.get("attributes") or {}
                title = clean_text(attrs.get("title"))
                url = clean_text((item.get("links") or {}).get("public_url"))
                if not title or not url or url in seen_gob or not is_intern_relevant(title):
                    continue

                countries = [clean_text(c) for c in (attrs.get("countries") or []) if clean_text(c)]
                is_remote = bool(attrs.get("remote"))
                countries_lower = {c.lower() for c in countries}
                if allowed_countries and not (is_remote or any(c in allowed_countries for c in countries_lower)):
                    continue

                seen_gob.add(url)
                company_data = (attrs.get("company") or {}).get("data") or {}
                company = clean_text((company_data.get("attributes") or {}).get("name")) or "Ver en Get on Board"
                loc = ", ".join(countries) if countries else ("Remoto" if is_remote else "No especificada")
                desc_parts = [
                    clean_text(attrs.get("description_headline")),
                    clean_text(attrs.get("description")),
                    clean_text(attrs.get("functions")),
                    clean_text(attrs.get("desirable")),
                ]
                description = clean_text(" ".join(p for p in desc_parts if p), max_len=1800)
                published = attrs.get("published_at")
                date_str = ""
                if isinstance(published, (int, float)) and published > 0:
                    date_str = datetime.fromtimestamp(published, tz=timezone.utc).strftime("%Y-%m-%d")

                jobs.append(
                    {
                        "id": make_job_id(title, company, url),
                        "title": title,
                        "company": company,
                        "location": loc,
                        "region_tag": "REMOTE-LATAM" if is_remote else "LOCAL",
                        "is_remote": is_remote,
                        "site": "getonboard",
                        "date_posted": date_str,
                        "job_type": clean_text(attrs.get("modality")),
                        "url": url,
                        "description": description,
                        "source_query": f"Get on Board: {q}",
                    }
                )
        except Exception as exc:
            warnings.append(f"Get on Board [{q}]: {exc}")

    return jobs, warnings


def fetch_jsearch(cfg: dict[str, Any], is_intern_relevant, api_key: str) -> tuple[list[dict[str, Any]], list[str]]:
    jobs: list[dict[str, Any]] = []
    warnings: list[str] = []
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    for qcfg in cfg.get("jsearch_queries", []):
        query = qcfg["query"]
        region = qcfg.get("region", "LOCAL")
        remote_only = bool(qcfg.get("remote_only", False))
        try:
            resp = requests.get(
                "https://jsearch.p.rapidapi.com/search",
                headers=headers,
                params={
                    "query": query,
                    "page": "1",
                    "num_pages": "1",
                    "date_posted": "week",
                    "remote_jobs_only": "true" if remote_only else "false",
                },
                timeout=20,
            )
            resp.raise_for_status()
            for item in resp.json().get("data", []):
                title = clean_text(item.get("job_title"))
                company = clean_text(item.get("employer_name"))
                url = clean_text(item.get("job_apply_link") or item.get("job_google_link"))
                if not title or not url or not is_intern_relevant(title):
                    continue
                loc_parts = [
                    clean_text(item.get("job_city")),
                    clean_text(item.get("job_state")),
                    clean_text(item.get("job_country")),
                ]
                loc = ", ".join(p for p in loc_parts if p) or region
                jobs.append(
                    {
                        "id": make_job_id(title, company, url),
                        "title": title,
                        "company": company or "No especificada",
                        "location": loc,
                        "region_tag": region,
                        "is_remote": bool(item.get("job_is_remote")),
                        "site": "jsearch",
                        "date_posted": clean_text(item.get("job_posted_at_datetime_utc"))[:10],
                        "job_type": clean_text(item.get("job_employment_type")),
                        "url": url,
                        "description": clean_text(item.get("job_description"), max_len=1800),
                        "source_query": f"JSearch: {query}",
                    }
                )
        except Exception as exc:
            warnings.append(f"JSearch [{query}]: {exc}")
    return jobs, warnings


def fetch_adzuna(
    cfg: dict[str, Any],
    is_intern_relevant,
    app_id: str,
    app_key: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    jobs: list[dict[str, Any]] = []
    warnings: list[str] = []
    for acfg in cfg.get("adzuna_queries", []):
        country = acfg.get("country", "mx")
        what = acfg["what"]
        where = acfg.get("where", "")
        region = acfg.get("region", "LOCAL")
        is_remote = bool(acfg.get("is_remote", False))
        try:
            params: dict[str, Any] = {
                "app_id": app_id,
                "app_key": app_key,
                "results_per_page": 15,
                "what": what,
                "max_days_old": 7,
            }
            if where:
                params["where"] = where
            resp = requests.get(
                f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
                params=params,
                timeout=20,
            )
            resp.raise_for_status()
            for item in resp.json().get("results", []):
                title = clean_text(item.get("title"))
                company = clean_text((item.get("company") or {}).get("display_name"))
                url = clean_text(item.get("redirect_url"))
                if not title or not url or not is_intern_relevant(title):
                    continue
                loc = clean_text((item.get("location") or {}).get("display_name")) or region
                jobs.append(
                    {
                        "id": make_job_id(title, company, url),
                        "title": title,
                        "company": company or "No especificada",
                        "location": loc,
                        "region_tag": region,
                        "is_remote": is_remote,
                        "site": "adzuna",
                        "date_posted": clean_text(item.get("created"))[:10],
                        "job_type": clean_text(item.get("contract_time")),
                        "url": url,
                        "description": clean_text(item.get("description"), max_len=1800),
                        "source_query": f"Adzuna ({country}): {what}",
                    }
                )
        except Exception as exc:
            warnings.append(f"Adzuna [{country}/{what}]: {exc}")
    return jobs, warnings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Busca vacantes de Becario / Practicante / Intern para cualquier carrera."
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Ruta al JSON de búsquedas (default: config/busquedas.json o config/busquedas.example.json)",
    )
    parser.add_argument("--hours-old", type=int, default=168, help="Antigüedad máxima en horas (default: 168)")
    parser.add_argument("--results-per-query", type=int, default=12, help="Resultados por búsqueda (default: 12)")
    parser.add_argument("--include-seen", action="store_true", help="Incluir vacantes ya vistas anteriormente")
    parser.add_argument("--no-mark-seen", action="store_true", help="No guardar resultados en vacantes_vistas.json")
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")
    cfg, used_config_path = load_config(args.config)
    is_intern_relevant = build_title_filter(cfg)

    all_jobs: list[dict[str, Any]] = []
    warnings: list[str] = []

    js_jobs, js_warn = fetch_jobspy(
        cfg=cfg,
        is_intern_relevant=is_intern_relevant,
        hours_old=args.hours_old,
        results_wanted=args.results_per_query,
    )
    all_jobs.extend(js_jobs)
    warnings.extend(js_warn)

    gob_jobs, gob_warn = fetch_getonboard(cfg=cfg, is_intern_relevant=is_intern_relevant)
    all_jobs.extend(gob_jobs)
    warnings.extend(gob_warn)

    jsearch_key = os.getenv("JSEARCH_API_KEY", "").strip()
    if jsearch_key:
        j_jobs, j_warn = fetch_jsearch(cfg=cfg, is_intern_relevant=is_intern_relevant, api_key=jsearch_key)
        all_jobs.extend(j_jobs)
        warnings.extend(j_warn)

    adzuna_id = os.getenv("ADZUNA_APP_ID", "").strip()
    adzuna_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    if adzuna_id and adzuna_key:
        a_jobs, a_warn = fetch_adzuna(
            cfg=cfg,
            is_intern_relevant=is_intern_relevant,
            app_id=adzuna_id,
            app_key=adzuna_key,
        )
        all_jobs.extend(a_jobs)
        warnings.extend(a_warn)

    seen = load_seen()
    unique_new: list[dict[str, Any]] = []
    batch_ids: set[str] = set()
    now_iso = datetime.now(timezone.utc).isoformat()

    for job in all_jobs:
        jid = job["id"]
        if jid in batch_ids:
            continue
        batch_ids.add(jid)
        if not args.include_seen and jid in seen:
            continue
        unique_new.append(job)

    if not args.no_mark_seen and unique_new:
        for job in unique_new:
            seen[job["id"]] = {
                "title": job["title"],
                "company": job["company"],
                "url": job["url"],
                "first_seen": now_iso,
            }
        save_seen(seen)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": now_iso,
        "config_used": str(used_config_path),
        "hours_old": args.hours_old,
        "total_fetched_before_dedup": len(all_jobs),
        "new_vacancies_count": len(unique_new),
        "warnings": warnings,
        "vacancies": unique_new,
    }
    OUTPUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "config_used": str(used_config_path),
                "output_file": str(OUTPUT_FILE),
                "total_fetched": len(all_jobs),
                "new_vacancies_count": len(unique_new),
                "warnings": warnings,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
