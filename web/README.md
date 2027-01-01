# Web Frontend

This directory holds the live static page (`index.html`) for the Task-Adjusted AI Coding Subscription Rankings, its data contract (`schema.json`), and deployment notes. The page embeds `derived/task-ranking.json` at build time and is deployed to GitHub Pages by `.github/workflows/deploy-pages.yml` on every push to `main`.

## Data source

Token-consumption figures come from **DeepSWE v1.1** ([deepswe.datacurve.ai](https://deepswe.datacurve.ai)) — median output tokens per task, per model and reasoning-effort tier. Regenerate with `python3 scripts/extract_deepswe.py` (see `BUILD.md`).

## Interactive features

1. **Metric & Billing Toggles**: Switch between **Raw Token Price ($/MTok)** and **Task-Adjusted Price ($/Task)**, and between **Monthly** and **Annual** billing.
2. **All Efforts by Default**: Every evaluated reasoning-effort tier (Low, Medium, High, Extra High, Max, Standard) is included in the ranking and recomputed live from per-tier DeepSWE token data; search can filter by effort.
3. **Price Band Tabs**: Quick filters for $0–$30 (Budget), $30–$100 (Pro), and $100–$300 (Power/Enterprise).
4. **Pending Evaluation Inspector**: Chip cloud of models awaiting DeepSWE evaluation to monitor missing coverage.
5. **Search & sort**: Filter by plan or model; sort any numeric column.
