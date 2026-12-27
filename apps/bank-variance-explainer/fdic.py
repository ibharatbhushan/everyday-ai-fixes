"""Read bank financials from the FDIC BankFind API, or from a saved file in the same shape.

The API is public and needs no key. Amounts are in thousands of US dollars.
Income fields are year to date, which variance.py converts to single quarters.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.fdic.gov/banks"
FIELDS = ["CERT", "NAME", "REPDTE", "ASSET", "CHBAL", "SC", "LNLSNET", "DEP", "LIAB", "EQTOT",
          "INTINC", "EINTEXP", "NONII", "NONIX", "ELNATR", "NETINC"]
AMOUNTS = FIELDS[3:]


class DataError(Exception):
    """A problem the user can act on: bad input, missing quarter, unreachable source."""


def _get(path: str, params: dict) -> tuple[str, bytes]:
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "bank-variance-explainer"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return url, resp.read()
    except urllib.error.HTTPError as e:
        raise DataError(f"FDIC API returned HTTP {e.code} for {url}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise DataError(f"Could not reach the FDIC API: {e}") from e


def _records(raw: bytes) -> list[dict]:
    try:
        return [row["data"] for row in json.loads(raw)["data"]]
    except (ValueError, KeyError, TypeError) as e:
        raise DataError("The data is not in the FDIC BankFind format") from e


def find_banks(name: str, limit: int = 10) -> list[dict]:
    name = name.replace('"', "").strip()
    _, raw = _get("institutions", {"search": f'NAME:"{name}"', "filters": "ACTIVE:1",
                                   "fields": "NAME,CERT,CITY,STALP,ASSET", "limit": limit,
                                   "format": "json"})
    return _records(raw)


def _index(raw: bytes, source: str) -> dict:
    quarters: dict[str, dict] = {}
    name = cert = None
    for rec in _records(raw):
        date = str(rec.get("REPDTE", ""))
        missing = [f for f in AMOUNTS if not isinstance(rec.get(f), (int, float))]
        if missing:
            raise DataError(f"{date or 'A record'} has no value for: {', '.join(missing)}")
        quarters[date] = {f: rec[f] for f in AMOUNTS}
        name, cert = name or rec.get("NAME"), cert or rec.get("CERT")
    if not quarters:
        raise DataError("No filings found. Check the certificate number with --find.")
    return {"name": name or f"FDIC certificate {cert}", "cert": cert, "quarters": quarters,
            "source": source, "sha256": hashlib.sha256(raw).hexdigest(),
            "retrieved": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}


def load_live(cert: int, limit: int = 9) -> dict:
    url, raw = _get("financials", {"filters": f"CERT:{int(cert)}", "fields": ",".join(FIELDS),
                                   "sort_by": "REPDTE", "sort_order": "DESC", "limit": limit,
                                   "format": "json"})
    return _index(raw, url)


def load_file(path) -> dict:
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise DataError(f"Could not read {path}: {e.strerror}") from e
    return _index(raw, f"file: {getattr(path, 'name', path)}")
