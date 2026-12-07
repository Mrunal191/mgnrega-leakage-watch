"""Real MGNREGA MIS data: polite scraper + manual-export importer.

Reality check (tested 2026-12-07):
* nrega.nic.in now redirects to nrega.dord.gov.in; MIS reports live on mnregaweb*.dord.gov.in.
* Most MIS reports are ASP.NET pages that need form post-backs (state -> district -> block ...) and
  some load numbers with JavaScript or behind a captcha, so a plain HTTP scraper often gets an
  empty shell. The scraper therefore (1) fetches each configured URL politely with retries,
  (2) caches the raw HTML, (3) extracts every HTML table it finds, and (4) logs what happened.
* The reliable route is the importer: open an MIS report in a browser (e.g. the panchayat-wise
  employment / payment-timeliness reports), use the site's Excel/print export, save the file in
  backend/data/raw/, then run:   python -m app.data.mis_import <file>

    python -m app.data.scraper                    # try all configured report URLs
    python -m app.data.scraper <url> [<url> ...]  # try specific report URLs
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import sys
import time

import httpx
import pandas as pd

from ..config import RAW_DIR

REPORTS = {
    "at_a_glance": "https://mnregaweb2.dord.gov.in/netnrega/nrega_ataglance/At_a_glance.aspx",
    "mis_index": "https://mnregaweb4.dord.gov.in/netnregarep/MISreport4.aspx",
    "dashboard": "https://mnregaweb4.nic.in/netnrega/all_lvl_details_dashboard_new.aspx",
}
LOG = RAW_DIR / "scrape_log.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (academic research; MGNREGA leakage analytics project)"}


def _slug(url: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", url.split("//")[-1])[:80]


def fetch(url: str, retries: int = 3, delay: float = 3.0) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rec = {"url": url, "at": dt.datetime.now().isoformat(timespec="seconds"), "ok": False, "tables": 0, "files": [], "error": None}
    for attempt in range(1, retries + 1):
        try:
            r = httpx.get(url, headers=HEADERS, timeout=40, follow_redirects=True)
            rec["status"] = r.status_code
            r.raise_for_status()
            html = r.text
            raw = RAW_DIR / f"{_slug(url)}.html"
            raw.write_text(html, encoding="utf-8")
            rec["files"].append(raw.name)
            try:
                tables = pd.read_html(io.StringIO(html))
            except ValueError:
                tables = []
            useful = [t for t in tables if t.shape[0] >= 3 and t.shape[1] >= 3 and
                      not any("screen reader" in str(c).lower() for c in t.columns)]
            for i, t in enumerate(useful):
                f = RAW_DIR / f"{_slug(url)}_t{i}.csv"
                t.to_csv(f, index=False)
                rec["files"].append(f.name)
            rec["tables"] = len(useful)
            rec["ok"] = True
            if not useful:
                rec["error"] = ("Page downloaded but contains no data tables (it needs browser form post-backs / JavaScript). "
                                "Use the site's Excel export and the importer instead.")
            break
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"[:300]
            time.sleep(delay * attempt)
    return rec


def run(urls: list[str] | None = None) -> list[dict]:
    targets = urls or list(REPORTS.values())
    results = []
    for u in targets:
        rec = fetch(u)
        print(f"{'OK ' if rec['ok'] else 'ERR'} tables={rec['tables']} {u}\n    {rec['error'] or ''}")
        results.append(rec)
        time.sleep(2)              # be polite to a government server
    history = json.loads(LOG.read_text()) if LOG.exists() else []
    LOG.write_text(json.dumps((history + results)[-50:], indent=1))
    return results


def status() -> dict:
    from .. import db
    history = json.loads(LOG.read_text()) if LOG.exists() else []
    imported = db.query("SELECT * FROM mis_import_log ORDER BY at DESC") if db.table_exists("mis_import_log") else []
    return {"reports": REPORTS, "scrape_log": history[-10:][::-1], "imports": imported,
            "has_mis_scores": db.table_exists("mis_scores"),
            "mis_scores": db.query("SELECT * FROM mis_scores ORDER BY risk DESC LIMIT 200") if db.table_exists("mis_scores") else []}


if __name__ == "__main__":
    run(sys.argv[1:] or None)
