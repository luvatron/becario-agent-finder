#!/usr/bin/env python3
"""
Módulo generalizado de búsqueda directa en portales propios de empresas
para estudiantes universitarios de cualquier carrera (becario-finder-agent).

Soporta APIs públicas oficiales de los principales ATS corporativos:
  - Greenhouse (boards-api.greenhouse.io)
  - Lever (api.lever.co)
  - Ashby (api.ashbyhq.com)
  - Workday (myworkdayjobs.com/wday/cxs, incluyendo descripción completa de cada vacante)
  - SmartRecruiters (api.smartrecruiters.com)
  - Amazon Jobs (amazon.jobs/en/search.json)
"""

from __future__ import annotations

import concurrent.futures
import html
import json
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import requests

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None  # type: ignore

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from filtros import classify_portal_location, make_job_id  # noqa: E402

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_WORKDAY_LOCK = threading.Lock()
_WORKDAY_LAST_CALL = 0.0
_WORKDAY_MIN_INTERVAL = 1.0


def clean_html(raw: Any, max_len: int | None = 1800) -> str:
    if raw is None:
        return ""
    text = str(raw)
    if text.lower() in ("nan", "none", "nat"):
        return ""
    text = html.unescape(text)
    if "<" in text and ">" in text:
        if BeautifulSoup is not None:
            text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
        else:
            text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if max_len and len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def _build_job(
    *,
    title: str,
    company: str,
    location: str,
    region_tag: str,
    is_remote: bool,
    ats: str,
    date_posted: str,
    job_type: str,
    url: str,
    description: str,
) -> dict[str, Any]:
    date_clean = date_posted.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", date_clean):
        date_clean = date_clean[:10]
    else:
        date_clean = date_clean[:30]
    return {
        "id": make_job_id(title, company, url),
        "title": title,
        "company": company,
        "location": location or region_tag,
        "region_tag": region_tag,
        "is_remote": is_remote,
        "site": f"portal:{ats}",
        "date_posted": date_clean,
        "job_type": job_type,
        "url": url,
        "description": clean_html(description, max_len=1800),
        "source_query": f"Portal Empresa ({ats}): {company}",
    }


def fetch_greenhouse(
    cfg: dict[str, Any],
    is_intern_relevant: Callable[[str], bool],
    loc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    company = cfg["name"]
    token = cfg["board_token"]
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
    resp = requests.get(
        url,
        params={"content": "true"},
        headers={"User-Agent": USER_AGENT},
        timeout=14,
    )
    resp.raise_for_status()
    results: list[dict[str, Any]] = []

    for item in resp.json().get("jobs", []):
        title = clean_html(item.get("title"), max_len=240)
        job_url = clean_html(item.get("absolute_url"), max_len=None)
        if not title or not job_url or not is_intern_relevant(title):
            continue

        loc = clean_html((item.get("location") or {}).get("name"), max_len=200)
        ok, region_tag, is_remote = classify_portal_location(
            loc,
            loc_cfg=loc_cfg,
            context=clean_html(item.get("content"), max_len=6000),
            title_hint=title,
        )
        if not ok:
            continue

        results.append(
            _build_job(
                title=title,
                company=company,
                location=loc,
                region_tag=region_tag,
                is_remote=is_remote,
                ats="greenhouse",
                date_posted=clean_html(item.get("first_published") or item.get("updated_at"), max_len=30),
                job_type="internship",
                url=job_url,
                description=item.get("content") or "",
            )
        )
    return results


def fetch_lever(
    cfg: dict[str, Any],
    is_intern_relevant: Callable[[str], bool],
    loc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    company = cfg["name"]
    token = cfg["board_token"]
    url = f"https://api.lever.co/v0/postings/{token}"
    resp = requests.get(
        url,
        params={"mode": "json"},
        headers={"User-Agent": USER_AGENT},
        timeout=14,
    )
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, list):
        return []

    results: list[dict[str, Any]] = []
    for item in data:
        title = clean_html(item.get("text"), max_len=240)
        job_url = clean_html(item.get("hostedUrl") or item.get("applyUrl"), max_len=None)
        if not title or not job_url or not is_intern_relevant(title):
            continue

        cats = item.get("categories") or {}
        loc = clean_html(cats.get("location") or "", max_len=200)
        workplace = clean_html(item.get("workplaceType") or "", max_len=60).lower()
        ok, region_tag, is_remote = classify_portal_location(
            loc,
            loc_cfg=loc_cfg,
            is_remote_flag=(workplace == "remote"),
            context=str(item.get("descriptionPlain") or "")[:6000],
            title_hint=title,
        )
        if not ok:
            continue

        created_at = item.get("createdAt")
        date_str = ""
        if isinstance(created_at, (int, float)) and created_at > 0:
            date_str = datetime.fromtimestamp(created_at / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")

        desc_parts = [
            item.get("descriptionPlain") or item.get("description") or "",
            item.get("additionalPlain") or item.get("additional") or "",
        ]
        results.append(
            _build_job(
                title=title,
                company=company,
                location=loc,
                region_tag=region_tag,
                is_remote=is_remote,
                ats="lever",
                date_posted=date_str,
                job_type=clean_html(cats.get("commitment") or "internship", max_len=60),
                url=job_url,
                description=" ".join(p for p in desc_parts if p),
            )
        )
    return results


def fetch_ashby(
    cfg: dict[str, Any],
    is_intern_relevant: Callable[[str], bool],
    loc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    company = cfg["name"]
    token = cfg["board_token"]
    url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=14)
    resp.raise_for_status()
    results: list[dict[str, Any]] = []

    for item in resp.json().get("jobs", []):
        title = clean_html(item.get("title"), max_len=240)
        job_url = clean_html(item.get("jobUrl") or item.get("applyUrl"), max_len=None)
        if not title or not job_url or not is_intern_relevant(title):
            continue

        loc = clean_html(item.get("location") or "", max_len=200)
        is_remote_flag = bool(item.get("isRemote"))
        ok, region_tag, is_remote = classify_portal_location(
            loc,
            loc_cfg=loc_cfg,
            is_remote_flag=is_remote_flag,
            context=str(item.get("descriptionPlain") or "")[:6000],
            title_hint=title,
        )
        if not ok:
            continue

        results.append(
            _build_job(
                title=title,
                company=company,
                location=loc,
                region_tag=region_tag,
                is_remote=is_remote,
                ats="ashby",
                date_posted=clean_html(item.get("publishedAt"), max_len=30),
                job_type=clean_html(item.get("employmentType") or "internship", max_len=60),
                url=job_url,
                description=item.get("descriptionPlain") or item.get("descriptionHtml") or "",
            )
        )
    return results


def _workday_post(api_url: str, payload: dict[str, Any]) -> requests.Response:
    global _WORKDAY_LAST_CALL
    for attempt in range(2):
        with _WORKDAY_LOCK:
            wait = _WORKDAY_MIN_INTERVAL - (time.monotonic() - _WORKDAY_LAST_CALL)
            if wait > 0:
                time.sleep(wait)
            resp = requests.post(
                api_url,
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": USER_AGENT,
                },
                timeout=14,
            )
            _WORKDAY_LAST_CALL = time.monotonic()
        if resp.status_code == 429 and attempt == 0:
            time.sleep(2.5)
            continue
        resp.raise_for_status()
        return resp
    resp.raise_for_status()
    return resp


def _workday_get_detail(detail_api_url: str) -> dict[str, Any]:
    global _WORKDAY_LAST_CALL
    try:
        with _WORKDAY_LOCK:
            wait = _WORKDAY_MIN_INTERVAL - (time.monotonic() - _WORKDAY_LAST_CALL)
            if wait > 0:
                time.sleep(wait)
            resp = requests.get(
                detail_api_url,
                headers={"Accept": "application/json", "User-Agent": USER_AGENT},
                timeout=14,
            )
            _WORKDAY_LAST_CALL = time.monotonic()
        if resp.status_code == 200:
            return resp.json().get("jobPostingInfo") or {}
    except Exception:
        pass
    return {}


def fetch_workday(
    cfg: dict[str, Any],
    is_intern_relevant: Callable[[str], bool],
    loc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    company = cfg["name"]
    tenant = cfg["tenant"]
    wd = cfg["wd"]
    site = cfg["site"]
    base_cxs = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
    api_url = f"{base_cxs}/jobs"
    base_web = f"https://{tenant}.{wd}.myworkdayjobs.com/{site}"

    default_country = (loc_cfg.get("target_countries") or ["Mexico"])[0]
    search_terms = cfg.get("queries") or [f"intern {default_country}"]
    seen_paths: set[str] = set()
    results: list[dict[str, Any]] = []

    for term in search_terms:
        resp = _workday_post(api_url, {"limit": 20, "offset": 0, "searchText": str(term)})
        for item in resp.json().get("jobPostings", []):
            ext_path = clean_html(item.get("externalPath"), max_len=None)
            if not ext_path or ext_path in seen_paths:
                continue
            title = clean_html(item.get("title"), max_len=240)
            if not title or not is_intern_relevant(title):
                continue

            loc = clean_html(item.get("locationsText") or "", max_len=200)
            ok, region_tag, is_remote = classify_portal_location(
                loc, loc_cfg=loc_cfg, title_hint=title
            )
            if not ok:
                continue

            seen_paths.add(ext_path)
            job_url = f"{base_web}{ext_path}"
            detail = _workday_get_detail(f"{base_cxs}{ext_path}")

            posted = clean_html(
                detail.get("startDate") or item.get("postedOn") or detail.get("postedOn") or "",
                max_len=40,
            )
            job_type = clean_html(detail.get("timeType") or "internship", max_len=60)
            detail_desc = detail.get("jobDescription") or ""
            bullet_fields = item.get("bulletFields") or []
            summary = " | ".join(clean_html(b, max_len=120) for b in bullet_fields if b)

            results.append(
                _build_job(
                    title=title,
                    company=company,
                    location=clean_html(detail.get("location") or loc, max_len=200),
                    region_tag=region_tag,
                    is_remote=is_remote,
                    ats="workday",
                    date_posted=posted,
                    job_type=job_type,
                    url=job_url,
                    description=detail_desc or summary or f"Vacante directa en el portal corporativo de {company} ({loc}).",
                )
            )
    return results


def fetch_smartrecruiters(
    cfg: dict[str, Any],
    is_intern_relevant: Callable[[str], bool],
    loc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    company = cfg["name"]
    company_id = cfg["company_id"]
    url = f"https://api.smartrecruiters.com/v1/companies/{company_id}/postings"
    sr_country = str(cfg.get("country") or loc_cfg.get("smartrecruiters_country") or "mx").lower()

    seen_ids: set[str] = set()
    results: list[dict[str, Any]] = []

    for q in ("intern", "becario", "practicante"):
        params: dict[str, Any] = {"q": q, "limit": 25}
        if sr_country:
            params["country"] = sr_country
        resp = requests.get(
            url,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=14,
        )
        resp.raise_for_status()
        for item in resp.json().get("content", []):
            pid = str(item.get("id") or "")
            if not pid or pid in seen_ids:
                continue
            title = clean_html(item.get("name"), max_len=240)
            if not title or not is_intern_relevant(title):
                continue

            loc_obj = item.get("location") or {}
            loc_parts = [
                clean_html(loc_obj.get("city"), max_len=80),
                clean_html(loc_obj.get("region"), max_len=80),
                clean_html(loc_obj.get("country"), max_len=40),
            ]
            loc = ", ".join(p for p in loc_parts if p) or sr_country.upper()
            is_remote_flag = bool(loc_obj.get("remote"))
            ok, region_tag, is_remote = classify_portal_location(
                loc, loc_cfg=loc_cfg, is_remote_flag=is_remote_flag, title_hint=title
            )
            if not ok:
                continue

            seen_ids.add(pid)
            job_url = f"https://jobs.smartrecruiters.com/{company_id}/{pid}"
            dept = clean_html((item.get("department") or {}).get("label"), max_len=120)
            exp = clean_html((item.get("experienceLevel") or {}).get("label"), max_len=80)
            desc = f"Departamento: {dept}. Nivel: {exp}. Portal directo de {company}."

            results.append(
                _build_job(
                    title=title,
                    company=company,
                    location=loc,
                    region_tag=region_tag,
                    is_remote=is_remote,
                    ats="smartrecruiters",
                    date_posted=clean_html(item.get("releasedDate"), max_len=30),
                    job_type=clean_html((item.get("typeOfEmployment") or {}).get("label") or "internship", max_len=60),
                    url=job_url,
                    description=desc,
                )
            )
    return results


def fetch_amazon(
    cfg: dict[str, Any],
    is_intern_relevant: Callable[[str], bool],
    loc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    company = cfg.get("name", "Amazon")
    country = cfg.get("country_code", "MEX")
    url = "https://www.amazon.jobs/en/search.json"

    seen_ids: set[str] = set()
    results: list[dict[str, Any]] = []

    queries = [
        {"country[]": country, "category_type": "studentprograms", "result_limit": 25},
        {"country[]": country, "base_query": "intern", "result_limit": 25},
    ]

    for params in queries:
        resp = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=14)
        resp.raise_for_status()
        for item in resp.json().get("jobs", []):
            jid = str(item.get("id_icims") or item.get("id") or "")
            if not jid or jid in seen_ids:
                continue
            title = clean_html(item.get("title"), max_len=240)
            if not title or not is_intern_relevant(title):
                continue

            loc = clean_html(
                item.get("normalized_location") or item.get("location") or country,
                max_len=200,
            )
            ok, region_tag, is_remote = classify_portal_location(
                loc, loc_cfg=loc_cfg, title_hint=title
            )
            if not ok:
                continue

            seen_ids.add(jid)
            path = clean_html(item.get("job_path"), max_len=None)
            job_url = f"https://www.amazon.jobs{path}" if path.startswith("/") else f"https://www.amazon.jobs/en/jobs/{jid}"
            desc_parts = [
                item.get("description_short") or item.get("description") or "",
                item.get("basic_qualifications") or "",
            ]
            results.append(
                _build_job(
                    title=title,
                    company=company,
                    location=loc,
                    region_tag=region_tag,
                    is_remote=is_remote,
                    ats="amazon",
                    date_posted=clean_html(item.get("posted_date"), max_len=30),
                    job_type=clean_html(item.get("job_schedule_type") or "internship", max_len=60),
                    url=job_url,
                    description=" ".join(p for p in desc_parts if p),
                )
            )
    return results


ATS_FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "workday": fetch_workday,
    "smartrecruiters": fetch_smartrecruiters,
    "amazon": fetch_amazon,
}


def resolve_portals_config_path(config_dir: Path, custom_path: str | None = None) -> Path:
    if custom_path:
        return Path(custom_path)
    personal = config_dir / "portales_empresas.json"
    if personal.exists():
        return personal
    return config_dir / "portales_empresas.example.json"


def load_portals_config(config_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not config_path.exists():
        return [], {}
    data = json.loads(config_path.read_text(encoding="utf-8"))
    companies = [c for c in data.get("companies", []) if isinstance(c, dict)]
    loc_cfg = data.get("location_filter") or {}
    return companies, loc_cfg


def fetch_company_portals(
    config_path: Path,
    is_intern_relevant: Callable[[str], bool],
    only_companies: list[str] | None = None,
    max_workers: int = 8,
) -> tuple[list[dict[str, Any]], list[str], dict[str, int]]:
    """Consulta en paralelo los portales corporativos configurados en config_path."""
    companies, loc_cfg = load_portals_config(config_path)
    if not companies:
        return [], [f"No se encontraron empresas configuradas en {config_path}"], {
            "portals_checked": 0,
            "portals_ok": 0,
            "portals_failed": 0,
            "jobs_found": 0,
        }

    filter_set = {c.strip().lower() for c in (only_companies or []) if c.strip()}
    active: list[dict[str, Any]] = []
    for cfg in companies:
        if not cfg.get("enabled", True):
            continue
        if filter_set and cfg.get("name", "").strip().lower() not in filter_set:
            continue
        active.append(cfg)

    all_jobs: list[dict[str, Any]] = []
    warnings: list[str] = []
    ok_count = 0
    fail_count = 0

    def _run_one(cfg: dict[str, Any]) -> tuple[str, list[dict[str, Any]], str | None]:
        name = cfg.get("name", "Desconocida")
        ats = str(cfg.get("ats", "")).strip().lower()
        fetcher = ATS_FETCHERS.get(ats)
        if fetcher is None:
            return name, [], f"Portal [{name}]: ATS no soportado '{ats}'"
        try:
            found = fetcher(cfg, is_intern_relevant, loc_cfg)
            return name, found, None
        except Exception as exc:
            return name, [], f"Portal [{name} / {ats}]: {exc}"

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(_run_one, cfg) for cfg in active]
        for fut in concurrent.futures.as_completed(futures):
            _, found, err = fut.result()
            if err:
                fail_count += 1
                warnings.append(err)
            else:
                ok_count += 1
                all_jobs.extend(found)

    stats = {
        "portals_checked": len(active),
        "portals_ok": ok_count,
        "portals_failed": fail_count,
        "jobs_found": len(all_jobs),
    }
    return all_jobs, warnings, stats
