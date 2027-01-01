#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diff this repo's adopted dataset against upstream FeiZhuLulu/real-api-pricing.

Fetches upstream's data/adopted.csv and data/conventions.json into
.upstream-cache/ (gitignored) and reports:

  1. (plan_id, served_model) rows upstream has that we lack
  2. rows we have that upstream dropped (expected: our local-only GLM global tiers)
  3. field-level value diffs on shared rows (price_usd, monthly_tokens,
     real_usd_per_mtok, confidence, workload)
  4. upstream conventions.json changes (token mixes, FX, monthWeeks)

Exit code is 1 when the diff is non-empty (excluding known local-only rows),
so it can gate CI or a scheduled freshness check. Usage:

    python3 scripts/check_upstream.py            # full report
    python3 scripts/check_upstream.py --quiet    # only print whether in sync
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE = ROOT / ".upstream-cache"

UPSTREAM_BASE = "https://raw.githubusercontent.com/FeiZhuLulu/real-api-pricing/main"
UPSTREAM_FILES = {
    "adopted.csv": f"{UPSTREAM_BASE}/data/adopted.csv",
    "conventions.json": f"{UPSTREAM_BASE}/data/conventions.json",
}

# plan_id prefixes that exist only in this fork (GLM USD tiers are not upstream).
LOCAL_ONLY_PREFIXES = ("glm_coding_",)
LOCAL_ONLY_SUFFIXES = ("_global_peak", "_global_mid", "_global_offpeak")
COMPARE_FIELDS = ("price_usd", "monthly_tokens", "real_usd_per_mtok", "confidence", "workload")
# conventions.json keys that change computed output (metadata/labels/timestamps ignored)
CONVENTION_KEYS = ("standardTokenMix", "lowCacheTokenMix", "anthropicTokenMix",
                   "geminiTokenMix", "geminiHeliumTokenMix", "usdPerCny",
                   "exchangeRate", "monthWeeks", "monthWeeksAlt", "unmeteredPolicy", "promotions")


def fetch(name: str, url: str, refresh: bool) -> Path:
    CACHE.mkdir(exist_ok=True)
    dest = CACHE / name
    if refresh or not dest.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "CodingSubRanking/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            dest.write_bytes(resp.read())
    return dest


def load_rows(path: Path) -> dict[tuple[str, str], dict]:
    with open(path, encoding="utf-8-sig") as f:
        return {(r["plan_id"], r["served_model"]): r for r in csv.DictReader(f)}


def is_local_only(plan_id: str) -> bool:
    return plan_id.startswith(LOCAL_ONLY_PREFIXES) and plan_id.endswith(LOCAL_ONLY_SUFFIXES)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quiet", action="store_true", help="print only the summary verdict")
    ap.add_argument("--no-refresh", action="store_true", help="reuse cached upstream files")
    args = ap.parse_args()

    up_csv = fetch("adopted.csv", UPSTREAM_FILES["adopted.csv"], not args.no_refresh)
    up_conv = fetch("conventions.json", UPSTREAM_FILES["conventions.json"], not args.no_refresh)

    ours = load_rows(DATA_DIR / "adopted.csv")
    ups = load_rows(up_csv)

    missing = sorted(set(ups) - set(ours))
    extra = sorted(set(ours) - set(ups))
    unexpected_extra = [k for k in extra if not is_local_only(k[0])]

    diffs = []
    for k in sorted(set(ours) & set(ups)):
        for f in COMPARE_FIELDS:
            if (ours[k].get(f) or "") != (ups[k].get(f) or ""):
                diffs.append((k, f, ours[k].get(f), ups[k].get(f)))

    # conventions drift (functional keys only — token mixes, FX, monthWeeks, promotions)
    conv_diffs = []
    local_conv = json.loads((DATA_DIR / "conventions.json").read_text(encoding="utf-8"))
    remote_conv = json.loads(up_conv.read_text(encoding="utf-8"))
    for key in CONVENTION_KEYS:
        if local_conv.get(key) != remote_conv.get(key):
            conv_diffs.append(key)

    in_sync = not missing and not unexpected_extra and not diffs and not conv_diffs

    if not args.quiet:
        print(f"ours: {len(ours)} rows | upstream: {len(ups)} rows\n")
        print(f"== rows upstream has that we lack ({len(missing)}) ==")
        for k in missing:
            r = ups[k]
            print(f"  {k[0]}::{k[1]}  yi={r.get('monthly_yi')} conf={r.get('confidence')}")
        print(f"\n== local-only rows ({len(extra)}; expected GLM global tiers) ==")
        for k in extra:
            flag = "" if is_local_only(k[0]) else "  <-- UNEXPECTED, investigate"
            print(f"  {k[0]}::{k[1]}{flag}")
        print(f"\n== value diffs on shared rows ({len(diffs)}) ==")
        for k, f, o, u in diffs:
            print(f"  {k[0]}::{k[1]}  {f}: ours={o} upstream={u}")
        print(f"\n== conventions.json keys differing ({len(conv_diffs)}) ==")
        for key in conv_diffs:
            print(f"  {key}: ours={json.dumps(local_conv.get(key), ensure_ascii=False)[:120]}")
            print(f"  {' ' * len(key)}   upstream={json.dumps(remote_conv.get(key), ensure_ascii=False)[:120]}")
        print()

    print("IN SYNC" if in_sync else "OUT OF SYNC — port upstream changes into scripts/build_adopted.py, then rebuild")
    return 0 if in_sync else 1


if __name__ == "__main__":
    sys.exit(main())
