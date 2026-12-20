#!/usr/bin/env python3
"""
Buscador generalizado de vacantes de Becario / Practicante / Intern / Trainee
para estudiantes universitarios de cualquier carrera.

Combina dos grupos independientes de fuentes:
  1. Portales propios de empresas (Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Amazon)
     configurados en config/portales_empresas.json (respaldo: config/portales_empresas.example.json).
  2. Bolsas de trabajo (LinkedIn, Indeed vía python-jobspy; Get on Board opcional;
     JSearch y Adzuna opcionales) configuradas en config/busquedas.json
     (respaldo: config/busquedas.example.json).

Guarda resultados separados para generar dos reportes independientes:
  - data/ultimas_vacantes_bolsas.json
  - data/ultimas_vacantes_portales_empresas.json
  - data/ultimas_vacantes.json (resumen combinado)

Las vacantes NO se marcan como vistas durante la búsqueda para evitar perderlas si falla
la generación del reporte; se marcan después ejecutando `--mark-seen`.
"""

from __future__ import annotations

import argparse
import json
import logging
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

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from filtros import (  # noqa: E402
    build_title_filter,
    coerce_bool,
    is_allowed_board_location,
    make_job_id,
    make_title_company_key,
)
from portales_empresas import (  # noqa: E402
    fetch_company_portals,
    load_portals_config,
    resolve_portals_config_path,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
SEEN_FILE = DATA_DIR / "vacantes_vistas.json"
OUTPUT_FILE = DATA_DIR / "ultimas_vacantes.json"
OUTPUT_BOARDS_FILE = DATA_DIR / "ultimas_vacantes_bolsas.json"
OUTPUT_PORTALS_FILE = DATA_DIR / "ultimas_vacantes_portales_empresas.json"


def clean_text(value: Any, max_len: int | None = None) -> str:
    if value is None:
        return ""
    text = str(value)
    if text.lower() in ("nan", "none", "nat", "<na>"):
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    if max_len and len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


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


class _JobSpyErrorCollector(logging.Handler):
    """Captura errores que JobSpy registra en su logger (ej. bloqueos HTTP 429 de LinkedIn)."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        msg = record.getMessage()
        if record.levelno >= logging.ERROR or "skipping job" not in msg:
            self.messages.append(f"{record.name}: {msg}")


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

    jobspy_logger = logging.getLogger("jobspy")
    collector = _JobSpyErrorCollector()
    jobspy_logger.addHandler(collector)

    try:
        for search in cfg.get("searches", []):
            label = search.get("label", search.get("search_term", "Búsqueda"))
            collector.messages.clear()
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
            except Exception as exc:
                warnings.append(f"JobSpy [{label}]: {exc}")
                continue
            finally:
                for msg in dict.fromkeys(collector.messages):
                    warnings.append(f"JobSpy [{label}]: {msg}")

            if df is None or df.empty:
                continue

            region = search.get("region", "LOCAL")
            default_remote = bool(search.get("is_remote", False))

            for _, row in df.iterrows():
                title = clean_text(row.get("title"))
                company = clean_text(row.get("company"))
                url = clean_text(row.get("job_url") or row.get("job_url_direct"))
                if not title or not url or not is_intern_relevant(title):
                    continue
                loc = clean_text(row.get("location")) or search.get("location", "")
                is_remote = coerce_bool(row.get("is_remote"), default=default_remote)
                if not is_allowed_board_location(loc, region, cfg, is_remote=is_remote):
                    continue

                jobs.append(
                    {
                        "id": make_job_id(title, company, url),
                        "title": title,
                        "company": company or "No especificada",
                        "location": loc,
                        "region_tag": region,
                        "is_remote": is_remote,
                        "site": clean_text(row.get("site")),
                        "date_posted": clean_text(row.get("date_posted")),
                        "job_type": clean_text(row.get("job_type")),
                        "url": url,
                        "description": clean_text(row.get("description"), max_len=1800),
                        "source_query": label,
                    }
                )
    finally:
        jobspy_logger.removeHandler(collector)

    return jobs, warnings


def fetch_getonboard(cfg: dict[str, Any], is_intern_relevant) -> tuple[list[dict[str, Any]], list[str]]:
    """Consulta la API pública de Get on Board (ideal para roles digitales, diseño, marketing, producto y TI)."""
    jobs: list[dict[str, Any]] = []
    warnings: list[str] = []
    if not cfg.get("enable_getonboard", False):
        return jobs, warnings

    allowed_raw = cfg.get("getonboard_allowed_countries", ["mexico", "méxico", "remote", "anywhere"])
    allowed_all = {str(c).strip().lower() for c in allowed_raw if str(c).strip()}
    allow_global_remote = bool(allowed_all & {"remote", "anywhere", "latam"})
    allowed_specific_countries = allowed_all - {"remote", "anywhere", "latam"}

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
                countries_lower = {c.lower() for c in countries}
                remote_modality = clean_text(attrs.get("remote_modality")).lower()
                is_remote = bool(attrs.get("remote")) and remote_modality in ("", "fully_remote", "remote")

                in_allowed_country = bool(countries_lower & allowed_specific_countries) if allowed_specific_countries else True

                if is_remote and (in_allowed_country or (allow_global_remote and not countries)):
                    region_tag = "REMOTE-LATAM"
                elif in_allowed_country and countries:
                    region_tag = "LOCAL-POR-CONFIRMAR"
                else:
                    continue

                seen_gob.add(url)
                company_data = (attrs.get("company") or {}).get("data") or {}
                company = clean_text((company_data.get("attributes") or {}).get("name")) or "Ver en Get on Board"
                loc = ", ".join(countries) if countries else "Remoto LATAM"
                if region_tag == "LOCAL-POR-CONFIRMAR":
                    loc = f"{loc} ({remote_modality or 'presencial'}; ciudad por confirmar en el enlace)"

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
                        "region_tag": region_tag,
                        "is_remote": is_remote,
                        "site": "getonboard",
                        "date_posted": date_str,
                        "job_type": remote_modality or ("remote" if is_remote else "on_site"),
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
                is_remote_job = coerce_bool(item.get("job_is_remote"), default=remote_only)
                if not is_allowed_board_location(loc, region, cfg, is_remote=is_remote_job):
                    continue
                jobs.append(
                    {
                        "id": make_job_id(title, company, url),
                        "title": title,
                        "company": company or "No especificada",
                        "location": loc,
                        "region_tag": region,
                        "is_remote": is_remote_job,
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
                if not is_allowed_board_location(loc, region, cfg, is_remote=is_remote):
                    continue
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


def mark_last_results_as_seen() -> int:
    """Marca como vistas las vacantes de la última búsqueda después de guardar los reportes."""
    if not OUTPUT_FILE.exists():
        print(
            json.dumps(
                {"status": "error", "message": f"No existe {OUTPUT_FILE}; corre primero la búsqueda."},
                ensure_ascii=False,
            )
        )
        return 1
    payload = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    vacancies = payload.get("vacancies", [])
    seen = load_seen()
    now_iso = datetime.now(timezone.utc).isoformat()
    added = 0
    for job in vacancies:
        jid = job.get("id")
        if not jid or jid in seen:
            continue
        seen[jid] = {
            "title": job.get("title", ""),
            "company": job.get("company", ""),
            "url": job.get("url", ""),
            "first_seen": now_iso,
        }
        added += 1
    save_seen(seen)
    print(json.dumps({"status": "ok", "marked_as_seen": added, "total_seen": len(seen)}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Busca vacantes de Becario / Practicante / Intern para cualquier carrera."
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Ruta al JSON de búsquedas en bolsas (default: config/busquedas.json o config/busquedas.example.json)",
    )
    parser.add_argument(
        "--portals-config",
        type=str,
        default=None,
        help="Ruta al JSON de portales de empresas (default: config/portales_empresas.json o config/portales_empresas.example.json)",
    )
    parser.add_argument("--hours-old", type=int, default=168, help="Antigüedad máxima en horas para bolsas (default: 168)")
    parser.add_argument("--results-per-query", type=int, default=12, help="Resultados por búsqueda en bolsas (default: 12)")
    parser.add_argument("--include-seen", action="store_true", help="Incluir vacantes ya vistas anteriormente")
    parser.add_argument(
        "--no-mark-seen",
        action="store_true",
        help="(Obsoleto, se ignora) La búsqueda ya no marca vacantes automáticamente; usa --mark-seen después de reportar.",
    )
    parser.add_argument(
        "--mark-seen",
        action="store_true",
        help="Marcar como vistas las vacantes de la última búsqueda (data/ultimas_vacantes.json) y salir.",
    )
    parser.add_argument("--only-portals", action="store_true", help="Consultar únicamente portales propios de empresas")
    parser.add_argument("--skip-portals", action="store_true", help="Omitir la consulta a portales propios de empresas")
    parser.add_argument(
        "--companies",
        type=str,
        default="",
        help="Filtrar empresas específicas de portales_empresas.json separadas por coma (ej. 'P&G,Amazon,BBVA')",
    )
    parser.add_argument("--list-portals", action="store_true", help="Mostrar los portales de empresas configurados y salir")
    args = parser.parse_args()

    if args.mark_seen:
        return mark_last_results_as_seen()

    portals_config_path = resolve_portals_config_path(CONFIG_DIR, args.portals_config)

    if args.list_portals:
        companies, loc_cfg = load_portals_config(portals_config_path)
        summary = [
            {
                "name": c.get("name"),
                "ats": c.get("ats"),
                "category": c.get("category", ""),
                "enabled": c.get("enabled", True),
            }
            for c in companies
        ]
        print(
            json.dumps(
                {
                    "config": str(portals_config_path),
                    "location_filter": loc_cfg,
                    "total": len(summary),
                    "companies": summary,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    load_dotenv(ROOT_DIR / ".env")
    cfg, used_config_path = load_config(args.config)
    is_intern_relevant = build_title_filter(cfg)

    portal_jobs_raw: list[dict[str, Any]] = []
    board_jobs_raw: list[dict[str, Any]] = []
    portal_warnings: list[str] = []
    board_warnings: list[str] = []
    portals_stats: dict[str, int] = {
        "portals_checked": 0,
        "portals_ok": 0,
        "portals_failed": 0,
        "jobs_found": 0,
    }

    if not args.skip_portals:
        only_companies = [c.strip() for c in args.companies.split(",") if c.strip()] if args.companies else None
        p_jobs, p_warn, portals_stats = fetch_company_portals(
            config_path=portals_config_path,
            is_intern_relevant=is_intern_relevant,
            only_companies=only_companies,
        )
        portal_jobs_raw.extend(p_jobs)
        portal_warnings.extend(p_warn)

    if not args.only_portals:
        js_jobs, js_warn = fetch_jobspy(
            cfg=cfg,
            is_intern_relevant=is_intern_relevant,
            hours_old=args.hours_old,
            results_wanted=args.results_per_query,
        )
        board_jobs_raw.extend(js_jobs)
        board_warnings.extend(js_warn)

        gob_jobs, gob_warn = fetch_getonboard(cfg=cfg, is_intern_relevant=is_intern_relevant)
        board_jobs_raw.extend(gob_jobs)
        board_warnings.extend(gob_warn)

        jsearch_key = os.getenv("JSEARCH_API_KEY", "").strip()
        if jsearch_key:
            j_jobs, j_warn = fetch_jsearch(cfg=cfg, is_intern_relevant=is_intern_relevant, api_key=jsearch_key)
            board_jobs_raw.extend(j_jobs)
            board_warnings.extend(j_warn)

        adzuna_id = os.getenv("ADZUNA_APP_ID", "").strip()
        adzuna_key = os.getenv("ADZUNA_APP_KEY", "").strip()
        if adzuna_id and adzuna_key:
            a_jobs, a_warn = fetch_adzuna(
                cfg=cfg,
                is_intern_relevant=is_intern_relevant,
                app_id=adzuna_id,
                app_key=adzuna_key,
            )
            board_jobs_raw.extend(a_jobs)
            board_warnings.extend(a_warn)

    seen = load_seen()
    seen_tc_keys = {
        k
        for entry in seen.values()
        if isinstance(entry, dict)
        and (k := make_title_company_key(entry.get("title", ""), entry.get("company", "")))
    }
    now_iso = datetime.now(timezone.utc).isoformat()

    def _dedup(
        raw_list: list[dict[str, Any]],
        seen_ids_batch: set[str],
        seen_tc_batch: set[str],
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for job in raw_list:
            jid = job["id"]
            tc_key = make_title_company_key(job.get("title", ""), job.get("company", ""))
            if jid in seen_ids_batch or (tc_key and tc_key in seen_tc_batch):
                continue
            seen_ids_batch.add(jid)
            if tc_key:
                seen_tc_batch.add(tc_key)
            if not args.include_seen:
                if jid in seen or (tc_key and tc_key in seen_tc_keys):
                    continue
            out.append(job)
        return out

    batch_ids: set[str] = set()
    batch_tc: set[str] = set()
    unique_portals = _dedup(portal_jobs_raw, batch_ids, batch_tc)
    unique_boards = _dedup(board_jobs_raw, batch_ids, batch_tc)
    unique_all = unique_portals + unique_boards
    all_warnings = portal_warnings + board_warnings

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not args.skip_portals:
        portals_payload = {
            "generated_at": now_iso,
            "source_group": "company_portals",
            "portals_config_used": str(portals_config_path),
            "company_portals_stats": portals_stats,
            "total_fetched_before_dedup": len(portal_jobs_raw),
            "new_vacancies_count": len(unique_portals),
            "warnings": portal_warnings,
            "vacancies": unique_portals,
        }
        OUTPUT_PORTALS_FILE.write_text(json.dumps(portals_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.only_portals:
        boards_payload = {
            "generated_at": now_iso,
            "source_group": "job_boards",
            "config_used": str(used_config_path),
            "hours_old": args.hours_old,
            "total_fetched_before_dedup": len(board_jobs_raw),
            "new_vacancies_count": len(unique_boards),
            "warnings": board_warnings,
            "vacancies": unique_boards,
        }
        OUTPUT_BOARDS_FILE.write_text(json.dumps(boards_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    combined_payload = {
        "generated_at": now_iso,
        "config_used": str(used_config_path),
        "portals_config_used": str(portals_config_path),
        "hours_old": args.hours_old,
        "output_files": {
            "job_boards": None if args.only_portals else str(OUTPUT_BOARDS_FILE),
            "company_portals": None if args.skip_portals else str(OUTPUT_PORTALS_FILE),
        },
        "company_portals_stats": portals_stats,
        "job_boards_new_count": len(unique_boards),
        "company_portals_new_count": len(unique_portals),
        "total_fetched_before_dedup": len(portal_jobs_raw) + len(board_jobs_raw),
        "new_vacancies_count": len(unique_all),
        "warnings": all_warnings,
        "vacancies": unique_all,
    }
    OUTPUT_FILE.write_text(json.dumps(combined_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "config_used": str(used_config_path),
                "portals_config_used": str(portals_config_path),
                "output_files": {
                    "combined": str(OUTPUT_FILE),
                    "job_boards": None if args.only_portals else str(OUTPUT_BOARDS_FILE),
                    "company_portals": None if args.skip_portals else str(OUTPUT_PORTALS_FILE),
                },
                "company_portals_stats": portals_stats,
                "job_boards_new_count": len(unique_boards),
                "company_portals_new_count": len(unique_portals),
                "total_fetched": len(portal_jobs_raw) + len(board_jobs_raw),
                "new_vacancies_count": len(unique_all),
                "warnings": all_warnings,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
