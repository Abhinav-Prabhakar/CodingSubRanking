# Keeping the Ranking Up to Date

Runbook for refreshing this dataset. Two data sources feed the ranking:

1. **Quota/pricing layer** — synced from [`FeiZhuLulu/real-api-pricing`](https://github.com/FeiZhuLulu/real-api-pricing) (`data/adopted.csv` via `scripts/build_adopted.py`). This repo's file is an **intentional fork** of theirs: same schema, same values on shared rows, plus 18 local-only GLM global-tier rows (`glm_coding_*_global_*`) upstream doesn't carry.
2. **Verbosity layer** — DeepSWE v1.1 artifact (`data/deepswe.json` → `deepswe-configs.json` → `model-token-consumption.json`). Only rows whose `served_model` has a DeepSWE config with `median_output_tokens` get a task-adjusted rank.

## 1. Check freshness (start here)

```bash
python3 scripts/check_upstream.py
```

Fetches upstream `adopted.csv` + `conventions.json` into `.upstream-cache/` (gitignored) and reports missing rows, unexpected extras, value diffs, and convention drift. Prints `IN SYNC` (exit 0) or `OUT OF SYNC` (exit 1). If in sync, skip to step 3 — quota work is done.

## 2. Port upstream changes

When the diff shows new/changed rows:

```bash
curl -sL https://raw.githubusercontent.com/FeiZhuLulu/real-api-pricing/main/scripts/build_adopted.py -o /tmp/upstream_build_adopted.py
diff scripts/build_adopted.py /tmp/upstream_build_adopted.py
```

Upstream's builder is the same file this repo forked — port the diff hunks (new constants, helper functions, `SUBS`/`DERIVED`/`METERED` rows, `workload_of` tags) into ours. **Do not copy the file wholesale** — our local-only GLM global block in `glm_rows()` and any local edits must survive.

For every new/changed row, upstream's `source`/`decision_note` cites a file under `data/research/` — copy those evidence files into our `data/research/` verbatim so citations resolve:

```bash
curl -sL https://raw.githubusercontent.com/FeiZhuLulu/real-api-pricing/main/data/research/<file>.json -o data/research/<file>.json
```

If `conventions.json` drifts (token mix, FX rate, `monthWeeks`, promotions), port the change into our `data/conventions.json` — derived constants in `build_adopted.py` pick it up automatically. Also update the workload figures quoted in `CREDITS.md`.

## 3. Refresh the benchmark layer

```bash
rm data/deepswe.json && python3 scripts/extract_deepswe.py
```

`data/deepswe.json` is a fetch cache — delete it to pull the live artifact (`https://deepswe.datacurve.ai/artifacts/v1.1/leaderboard-live.json`). If the artifact grew, new model ids will fail `MODEL_ID_MAP` — add entries to `MODEL_ID_MAP` + `DISPLAY_NAMES` in `extract_deepswe.py` (DeepSWE ids use dashes, e.g. `gpt-5-6-luna` → `gpt-5.6-luna`).

**Policy — self-reported scores:** upstream ingests vendor self-reported DeepSWE rows (e.g. MiMo V2.6, Grok 4.7, DeepSeek V4.1 Flash) that carry a score but **no `median_output_tokens`**. Score alone cannot produce a task-adjusted rank, and we do not proxy-estimate consumption from other models. Those models stay `[Pending DeepSWE]` until an official row with token data appears — this is deliberate, not a gap to fill.

## 4. Manual research (the part that can't be automated)

Subscription prices, plan tiers, and quota changes require web research. When something changed:

1. Gather evidence (vendor docs, panel screenshots, community saturation tests) and drop a dated JSON into `data/research/` following the existing naming/style (`<topic>-round<N>-<date>.json`).
2. Encode the adopted value in `scripts/build_adopted.py` — a `SUBS` row for measured pools, a `DERIVED` ratio for same-plan model variants, `METERED` for API baselines, or a per-plan helper (`opencode_go_rows`, `mimo_rows`, …). Write `source`/`decision_note` in the existing Chinese style citing the research file.
3. New subscription plans need a `plan_id`, possibly a `KIMI_INTL`-style merge rule, `MAIN_PLANS`/`is_main` chart-tier membership, and (if it bills annually at a discount) an entry in `ANNUAL_DISCOUNT_RULES` or a plan-specific branch of `get_annual_pricing()` in `compute_task_ranking.py`.

## 5. Rebuild everything

```bash
python3 scripts/build_adopted.py                 # data/adopted.csv
python3 scripts/extract_deepswe.py               # data/deepswe-configs.json
python3 scripts/build_model_consumption_map.py   # data/model-token-consumption.json
python3 scripts/compute_task_ranking.py          # derived/*
python3 scripts/build_readme.py                  # README.md
python3 scripts/build_web_data.py                # web/index.html
```

Then re-run `check_upstream.py` — expect `IN SYNC` (0 missing, 0 value diffs; the 18 GLM global extras are expected).

## 6. Checklist for narrative/count drift

Generated docs auto-update, but a few hardcoded spots don't:

- `BUILD.md` — adopted.csv row counts and derived counts in "Generated Assets".
- `scripts/build_readme.py` — annual-pricing bullets, verbosity/workhorse takeaways, the pending-models name lists in sections 5 and 7, and the unmetered/IMPORTANT notes.
- `CREDITS.md` — upstream coverage figures (point counts, token workload tiers).
- `web/index.html` — hero badge date, showcase leaderboard rows, takeaway numbers/names, pending-model note, coverage chips and unmetered note. `build_web_data.py` auto-updates configuration/config/model counts, terra shift, and chips; the rest is manual.
- `SOURCES.md` — snapshot date, row counts, conversion tiers and pending-model summary.

## 7. Verify & ship

- `git diff data/adopted.csv` and eyeball changed rows; check `derived/task-ranking.csv` top ~10 for sane ordering.
- `web/index.html` is a self-contained static page; push to `main` → GitHub Pages deploys automatically (`.github/workflows/deploy-pages.yml`). Confirm `build_web_data.py` ran after the last `compute_task_ranking.py`.
- Note: `scripts/checks/verify_publication.py`, `verify_benchmark_configs.py`, `verify_four_boards.py`, `verify_fee_bands.py` are upstream leftovers referencing artifacts this repo doesn't produce (`derived/points.json`, matplotlib charts) — they fail here by design, not a regression.

## Cadence & traps

- Upstream snapshots move roughly weekly; the DeepSWE artifact regenerates sporadically. A weekly `check_upstream.py` + cache refresh is a reasonable rhythm.
- **Unmetered row:** `devin_pro × swe-2` is unmetered (`≈$0/MTok`) under Devin’s standing Desktop/CLI policy (`conventions.json → promotions.devin_swe2.endDate = null`; a stale docs page still mentions 2026-11-30). Re-verify if the policy changes; if a finite promo end date reappears, populate `promo_until` and re-check after expiry.
- Metered API rows can never be task-ranked (no monthly pool); they're labeled `[Metered API — no monthly quota]` when the model is evaluated, `[Pending DeepSWE]` when it isn't.
