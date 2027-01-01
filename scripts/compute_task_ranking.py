#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compute task-adjusted coding subscription rankings using DeepSWE output token consumption."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DERIVED_DIR = ROOT / "derived"
DERIVED_DIR.mkdir(exist_ok=True)


ANNUAL_DISCOUNT_RULES = {
    # Anthropic (Pro $200/yr; Team Premium $100/mo annual vs $125/mo monthly)
    "claude_pro": {"annual_usd": 200.0, "effective_monthly_usd": 200.0 / 12.0, "discount_pct": round((1.0 - (200.0 / 12.0) / 20.0) * 100, 1)},
    "claude_team": {"annual_usd": 1200.0, "effective_monthly_usd": 100.0, "discount_pct": 20.0},
    # Google (AI Pro bills $199.99/yr vs $19.99/mo; Ultra 5x/20x are monthly only)
    "google_ai_pro_us": {"annual_usd": 199.99, "effective_monthly_usd": 199.99 / 12.0, "discount_pct": round((1.0 - (199.99 / 12.0) / 19.99) * 100, 1)},
    # xAI (all four SuperGrok tiers bill annual at 10x monthly = 2 months free)
    "supergrok_lite": {"annual_usd": 100.0, "effective_monthly_usd": 100.0 / 12.0, "discount_pct": round((1.0 - (100.0 / 12.0) / 10.0) * 100, 1)},
    "supergrok": {"annual_usd": 300.0, "effective_monthly_usd": 300.0 / 12.0, "discount_pct": round((1.0 - (300.0 / 12.0) / 30.0) * 100, 1)},
    "supergrok_plus": {"annual_usd": 1000.0, "effective_monthly_usd": 1000.0 / 12.0, "discount_pct": round((1.0 - (1000.0 / 12.0) / 100.0) * 100, 1)},
    "supergrok_heavy": {"annual_usd": 3000.0, "effective_monthly_usd": 3000.0 / 12.0, "discount_pct": round((1.0 - (3000.0 / 12.0) / 300.0) * 100, 1)},
    # Ollama (Pro has $200/yr discount; Max offers NO annual discount, billed at standard 12x monthly)
    "ollama_pro": {"annual_usd": 200.0, "effective_monthly_usd": 200.0 / 12.0, "discount_pct": round((1.0 - (200.0 / 12.0) / 20.0) * 100, 1)},
    # Cursor (20% annual discount on Pro, Pro+, Ultra)
    "cursor_pro": {"annual_usd": 192.0, "effective_monthly_usd": 16.0, "discount_pct": 20.0},
    "cursor_pro_composer_fast": {"annual_usd": 192.0, "effective_monthly_usd": 16.0, "discount_pct": 20.0},
    "cursor_pro_plus": {"annual_usd": 576.0, "effective_monthly_usd": 48.0, "discount_pct": 20.0},
    "cursor_pro_plus_composer_fast": {"annual_usd": 576.0, "effective_monthly_usd": 48.0, "discount_pct": 20.0},
    "cursor_ultra": {"annual_usd": 1920.0, "effective_monthly_usd": 160.0, "discount_pct": 20.0},
    "cursor_ultra_composer_fast": {"annual_usd": 1920.0, "effective_monthly_usd": 160.0, "discount_pct": 20.0},
    "cursor_ultra_fast": {"annual_usd": 1920.0, "effective_monthly_usd": 160.0, "discount_pct": 20.0},
    # Kimi / Moonshot AI (20% annual discount / 8折 across v1 and v2 tiers; v2 Plus/Pro/Max/Ultra include Kimi Code)
    "kimi_andante_cn": {"discount_pct": 20.0},
    "kimi_moderato_cn": {"discount_pct": 20.0},
    "kimi_allegretto_cn": {"discount_pct": 20.0},
    "kimi_allegro_cn": {"discount_pct": 20.0},
    "kimi_plus_cn": {"discount_pct": 20.0},
    "kimi_pro_cn": {"discount_pct": 20.0},
    "kimi_max_cn": {"discount_pct": 20.0},
    "kimi_ultra_cn": {"discount_pct": 20.0},
    # OpenDesign Go: $84 billed yearly ($7/mo) vs $10/mo monthly
    "opendesign_go": {"annual_usd": 84.0, "effective_monthly_usd": 7.0, "discount_pct": 30.0},
}


def get_annual_pricing(plan_id: str, price_usd: float):
    """Return (annual_fee_usd, effective_monthly_fee_usd, discount_pct)."""
    if plan_id in ANNUAL_DISCOUNT_RULES:
        rule = ANNUAL_DISCOUNT_RULES[plan_id]
        if "effective_monthly_usd" in rule:
            return rule["annual_usd"], rule["effective_monthly_usd"], rule["discount_pct"]
        disc = rule["discount_pct"]
        eff_m = price_usd * (1.0 - disc / 100.0)
        return eff_m * 12.0, eff_m, disc
    # GLM Global USD Coding Plans: 30% discount on annual billing ($80 -> $56/mo for Pro, $18 -> $12.60 for Lite, $168 -> $117.60 for Max)
    if plan_id.startswith("glm_coding_") and "_global_" in plan_id:
        eff_m = price_usd * 0.7  # 30% discount
        ann_usd = eff_m * 12.0
        return ann_usd, eff_m, 30.0
    # GLM CN Coding Plans: 20% discount on continuous annual commitment across all CN tiers (Lite, Pro, Max)
    if plan_id.startswith("glm_coding_") and "_cn_" in plan_id:
        eff_m = price_usd * 0.8  # 20% discount (8折包年)
        ann_usd = eff_m * 12.0
        return ann_usd, eff_m, 20.0
    # MiniMax M Plan CN monthly rows: annual price equals 10 monthly payments (exact 1/6 off;
    # Go ¥49→¥490, Explore ¥119→¥1190, Build ¥469→¥4690, Scale ¥1299→¥12990). Explicit
    # *_annual rows already store annual/12 as their monthly-equivalent price and fall through.
    if plan_id.startswith("minimax_m_plan_") and "_annual" not in plan_id and ("_cn_" in plan_id or plan_id.endswith("_cn")):
        ann_usd = price_usd * 10.0
        eff_m = ann_usd / 12.0
        return ann_usd, eff_m, round((1.0 - 10.0 / 12.0) * 100, 1)
    # StepFun Step Plan CN exact official annual prices (CNY/yr): Plus 936, Pro 1860,
    # Max ¥399 4266, legacy Mini ¥49 456, legacy Max ¥699 6666. Off-peak/peak rows are
    # the same tier, so match by base plan id.
    stepfun_annual_cny = {
        "stepfun_mini_cn": 456.0,
        "stepfun_plus_cn": 936.0,
        "stepfun_pro_cn": 1860.0,
        "stepfun_max_cn": 4266.0,
        "stepfun_max_old_cn": 6666.0,
    }
    if plan_id.startswith("stepfun_"):
        base_id = plan_id
        for suffix in ("_offpeak", "_peak"):
            if base_id.endswith(suffix):
                base_id = base_id[: -len(suffix)]
        if base_id in stepfun_annual_cny:
            monthly_cny = {
                "stepfun_mini_cn": 49.0,
                "stepfun_plus_cn": 99.0,
                "stepfun_pro_cn": 199.0,
                "stepfun_max_cn": 399.0,
                "stepfun_max_old_cn": 699.0,
            }[base_id]
            ratio = stepfun_annual_cny[base_id] / (monthly_cny * 12.0)
            eff_m = price_usd * ratio
            ann_usd = eff_m * 12.0
            return ann_usd, eff_m, round((1.0 - ratio) * 100, 1)
    # Other Chinese subscriptions offering 20% annual discount (8折)
    if plan_id.startswith("aliyun_coding_") or plan_id.startswith("minimax_token_"):
        eff_m = price_usd * 0.8
        ann_usd = eff_m * 12.0
        return ann_usd, eff_m, 20.0
    # Default: 12x monthly, 0% discount (e.g. OpenAI ChatGPT, Ollama Max, Command Code, OpenCode, Claude Max)
    return price_usd * 12.0, price_usd, 0.0


def compute_task_rankings():
    # Load model token consumption mapping
    with open(DATA_DIR / "model-token-consumption.json", "r", encoding="utf-8") as f:
        model_map = json.load(f)

    # Load adopted subscription data
    with open(DATA_DIR / "adopted.csv", "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    # Raw ranking by $/MTok for delta comparison
    # Only consider metered subscriptions (price_usd > 0, monthly_tokens > 0, real price > 0);
    # unmetered/promo rows (real_usd_per_mtok == 0) never enter the raw $/MTok ordering
    valid_subs = [r for r in rows
                  if float(r.get("monthly_tokens") or 0) > 0
                  and float(r.get("price_usd") or 0) > 0
                  and float(r.get("real_usd_per_mtok") or 0) > 0]
    valid_subs.sort(key=lambda x: float(x["real_usd_per_mtok"]))
    raw_rank_map = {f"{r['plan_id']}__{r['served_model']}": idx + 1 for idx, r in enumerate(valid_subs)}

    benchmarked_points = []
    unbenchmarked_points = []

    for r in rows:
        model = r["served_model"]
        plan_id = r["plan_id"]
        key = f"{plan_id}__{model}"
        m_tokens = float(r.get("monthly_tokens") or 0)
        p_usd = float(r.get("price_usd") or 0)
        raw_price_mtok = float(r.get("real_usd_per_mtok") or 0)
        raw_rank = raw_rank_map.get(key)

        m_info = model_map.get(model, {})
        status = m_info.get("deepswe_status", "pending")
        unmetered = r.get("unmetered") == "true"
        promo_until = r.get("promo_until") or None
        extra_fields = {
            "plan_name_en": r.get("plan_name_en", ""),
            "plan_gen": r.get("plan_gen", ""),
            "workload": r.get("workload", ""),
            "unmetered": unmetered,
            "promo_until": promo_until,
        }

        if unmetered:
            # Token denominator is unbounded -> cost-per-task tends to $0, so the row is
            # unrankable; surface it as a promo flag rather than "[Pending DeepSWE]".
            entry = {
                "plan_id": plan_id,
                "plan_name": r["plan_name"],
                "billing": r["billing"],
                "price": float(r["price"]) if r.get("price") else 0,
                "currency": r["currency"],
                "price_usd": p_usd,
                "annual_fee_usd": None,
                "effective_monthly_fee_usd": None,
                "annual_discount_pct": None,
                "served_model": model,
                "benchmark_status": "unmetered",
                "benchmarked_model_name": m_info.get("benchmarked_name"),
                "benchmark_note": f"[Unmetered until {promo_until}]" if promo_until else "[Unmetered]",
                "benchmark_score_pct": m_info.get("default_score_pct"),
                "output_tokens_per_task": m_info.get("default_output_tokens_per_task"),
                "monthly_tokens": None,
                "monthly_tasks": None,
                "cost_per_task_usd": 0.0,
                "tasks_per_dollar": None,
                "cost_per_task_annual_usd": None,
                "tasks_per_dollar_annual": None,
                "raw_usd_per_mtok": 0.0,
                "raw_token_rank": None,
                "confidence": r.get("confidence", "medium"),
                "chart_tier": r.get("chart_tier", "main"),
                "source": r.get("source", ""),
                **extra_fields,
            }
            unbenchmarked_points.append(entry)
        elif status == "available" and m_tokens > 0 and p_usd > 0:
            default_tier = m_info.get("default_tier", "Medium")
            out_tokens = m_info.get("default_output_tokens_per_task")
            score_pct = m_info.get("default_score_pct")

            monthly_tasks = m_tokens / out_tokens
            cost_per_task = p_usd / monthly_tasks
            tasks_per_dollar = monthly_tasks / p_usd

            # Annual pricing
            ann_fee_usd, eff_monthly_usd, ann_disc_pct = get_annual_pricing(plan_id, p_usd)
            cost_per_task_ann = eff_monthly_usd / monthly_tasks
            tasks_per_dollar_ann = monthly_tasks / eff_monthly_usd

            # Also compute for all tiers
            tier_computations = {}
            for t_name, t_tokens in m_info.get("all_tiers", {}).items():
                t_tasks = m_tokens / t_tokens
                t_cost = p_usd / t_tasks
                t_tasks_per_usd = t_tasks / p_usd
                t_cost_ann = eff_monthly_usd / t_tasks
                t_tasks_per_usd_ann = t_tasks / eff_monthly_usd
                t_score = m_info.get("all_scores", {}).get(t_name)
                tier_computations[t_name] = {
                    "output_tokens_per_task": t_tokens,
                    "score_pct": t_score,
                    "monthly_tasks": round(t_tasks, 1),
                    "cost_per_task_usd": round(t_cost, 6),
                    "tasks_per_dollar": round(t_tasks_per_usd, 1),
                    "cost_per_task_annual_usd": round(t_cost_ann, 6),
                    "tasks_per_dollar_annual": round(t_tasks_per_usd_ann, 1),
                }

            entry = {
                "plan_id": plan_id,
                "plan_name": r["plan_name"],
                "billing": r["billing"],
                "price": float(r["price"]),
                "currency": r["currency"],
                "price_usd": p_usd,
                "annual_fee_usd": round(ann_fee_usd, 2),
                "effective_monthly_fee_usd": round(eff_monthly_usd, 2),
                "annual_discount_pct": ann_disc_pct,
                "served_model": model,
                "benchmarked_model_name": m_info.get("benchmarked_name"),
                "benchmark_status": "available",
                "default_tier": default_tier,
                "benchmark_score_pct": score_pct,
                "output_tokens_per_task": out_tokens,
                "monthly_tokens": int(m_tokens),
                "monthly_tasks": round(monthly_tasks, 1),
                "cost_per_task_usd": round(cost_per_task, 6),
                "tasks_per_dollar": round(tasks_per_dollar, 1),
                "cost_per_task_annual_usd": round(cost_per_task_ann, 6),
                "tasks_per_dollar_annual": round(tasks_per_dollar_ann, 1),
                "raw_usd_per_mtok": raw_price_mtok,
                "raw_token_rank": raw_rank,
                "confidence": r.get("confidence", "medium"),
                "chart_tier": r.get("chart_tier", "main"),
                "source": r.get("source", ""),
                "tier_computations": tier_computations,
                **extra_fields,
            }
            benchmarked_points.append(entry)
        else:
            ann_fee_usd, eff_monthly_usd, ann_disc_pct = get_annual_pricing(plan_id, p_usd) if p_usd > 0 else (0, 0, 0)
            # Metered API rows of DeepSWE-evaluated models are unrankable only because they
            # carry no monthly quota — the model itself is NOT pending evaluation.
            benchmark_note = ("[Metered API — no monthly quota]" if status == "available"
                              else "[Pending DeepSWE]")
            entry = {
                "plan_id": plan_id,
                "plan_name": r["plan_name"],
                "billing": r["billing"],
                "price": float(r["price"]) if r.get("price") else 0,
                "currency": r["currency"],
                "price_usd": p_usd,
                "annual_fee_usd": round(ann_fee_usd, 2) if p_usd > 0 else None,
                "effective_monthly_fee_usd": round(eff_monthly_usd, 2) if p_usd > 0 else None,
                "annual_discount_pct": ann_disc_pct if p_usd > 0 else None,
                "served_model": model,
                "benchmark_status": "pending",
                "benchmarked_model_name": m_info.get("benchmarked_name"),
                "benchmark_score_pct": m_info.get("default_score_pct"),
                "benchmark_note": benchmark_note,
                "output_tokens_per_task": None,
                "monthly_tokens": int(m_tokens) if m_tokens else None,
                "monthly_tasks": None,
                "cost_per_task_usd": None,
                "tasks_per_dollar": None,
                "cost_per_task_annual_usd": None,
                "tasks_per_dollar_annual": None,
                "raw_usd_per_mtok": raw_price_mtok if raw_price_mtok else None,
                "raw_token_rank": raw_rank,
                "confidence": r.get("confidence", "medium"),
                "chart_tier": r.get("chart_tier", "main"),
                "source": r.get("source", ""),
                **extra_fields,
            }
            unbenchmarked_points.append(entry)

    # Sort benchmarked points by cost_per_task_usd ascending (cheapest task first)
    benchmarked_points.sort(key=lambda x: x["cost_per_task_usd"])
    for rank, p in enumerate(benchmarked_points, 1):
        p["task_rank"] = rank

    # Recompute relative rank among benchmarked cohort
    benchmarked_by_raw = sorted(benchmarked_points, key=lambda x: x["raw_usd_per_mtok"])
    benchmarked_raw_order = {p["plan_id"] + "__" + p["served_model"]: idx + 1 for idx, p in enumerate(benchmarked_by_raw)}
    for p in benchmarked_points:
        cohort_raw_rank = benchmarked_raw_order[p["plan_id"] + "__" + p["served_model"]]
        p["cohort_raw_rank"] = cohort_raw_rank
        # rank delta = cohort_raw_rank - task_rank (positive = climbed in rank due to low verbosity)
        p["rank_delta"] = cohort_raw_rank - p["task_rank"]

    # Compute annual ranking and annual shift
    benchmarked_by_ann = sorted(benchmarked_points, key=lambda x: x["cost_per_task_annual_usd"])
    for rank, p in enumerate(benchmarked_by_ann, 1):
        p["annual_task_rank"] = rank
        # Shift vs monthly task rank (positive = climbed higher under annual pricing due to discount)
        p["annual_rank_shift"] = p["task_rank"] - rank

    # Compute All-Efforts dataset (all combinations of benchmarked plans x available effort tiers)
    tier_order = ["Low", "Medium", "High", "Extra High", "Max", "Standard"]
    all_efforts_points = []
    for p in benchmarked_points:
        m_info = model_map.get(p["served_model"], {})
        tiers_dict = m_info.get("all_tiers", {})
        scores_dict = m_info.get("all_scores", {})
        sorted_tiers = sorted(tiers_dict.keys(), key=lambda t: tier_order.index(t) if t in tier_order else 99)
        for t_name in sorted_tiers:
            t_tokens = tiers_dict[t_name]
            t_score = scores_dict.get(t_name)
            t_tasks = p["monthly_tokens"] / t_tokens
            t_cost = p["price_usd"] / t_tasks
            t_tpd = t_tasks / p["price_usd"]
            t_cost_ann = p["effective_monthly_fee_usd"] / t_tasks
            t_tpd_ann = t_tasks / p["effective_monthly_fee_usd"]
            all_efforts_points.append({
                "plan_id": p["plan_id"],
                "plan_name": p["plan_name"],
                "billing": p["billing"],
                "price": p["price"],
                "currency": p["currency"],
                "price_usd": p["price_usd"],
                "annual_fee_usd": p["annual_fee_usd"],
                "effective_monthly_fee_usd": p["effective_monthly_fee_usd"],
                "annual_discount_pct": p["annual_discount_pct"],
                "served_model": p["served_model"],
                "benchmarked_model_name": p["benchmarked_model_name"],
                "effort_tier": t_name,
                "benchmark_score_pct": t_score,
                "output_tokens_per_task": t_tokens,
                "monthly_tokens": p["monthly_tokens"],
                "monthly_tasks": round(t_tasks, 1),
                "cost_per_task_usd": round(t_cost, 6),
                "tasks_per_dollar": round(t_tpd, 1),
                "cost_per_task_annual_usd": round(t_cost_ann, 6),
                "tasks_per_dollar_annual": round(t_tpd_ann, 1),
                "raw_usd_per_mtok": p["raw_usd_per_mtok"],
                "confidence": p["confidence"],
                "chart_tier": p["chart_tier"],
                "source": p["source"],
                "plan_name_en": p["plan_name_en"],
                "plan_gen": p["plan_gen"],
                "workload": p["workload"],
                "unmetered": p["unmetered"],
                "promo_until": p["promo_until"],
            })

    # Rank all-efforts points by cost_per_task_usd
    all_efforts_points.sort(key=lambda x: x["cost_per_task_usd"])
    for rank, p in enumerate(all_efforts_points, 1):
        p["task_rank"] = rank

    all_by_raw = sorted(all_efforts_points, key=lambda x: (x["raw_usd_per_mtok"], x["cost_per_task_usd"]))
    all_raw_order = {f"{p['plan_id']}__{p['served_model']}__{p['effort_tier']}": idx + 1 for idx, p in enumerate(all_by_raw)}
    for p in all_efforts_points:
        key = f"{p['plan_id']}__{p['served_model']}__{p['effort_tier']}"
        cohort_raw_rank = all_raw_order[key]
        p["cohort_raw_rank"] = cohort_raw_rank
        p["rank_delta"] = cohort_raw_rank - p["task_rank"]

    all_by_ann = sorted(all_efforts_points, key=lambda x: x["cost_per_task_annual_usd"])
    for rank, p in enumerate(all_by_ann, 1):
        p["annual_task_rank"] = rank
        p["annual_rank_shift"] = p["task_rank"] - rank

    # Save benchmarked ranking
    out_json = DERIVED_DIR / "task-ranking.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({
            "metadata": {
                "benchmark": "DeepSWE v1.1 (deepswe.datacurve.ai)",
                "metric": "Output token consumption (median output tokens / task)",
                "default_reasoning_tier": "Medium / nearest available",
                "reference_data": "FeiZhuLulu/real-api-pricing",
                "annual_pricing_rules": "12x monthly default; Claude Pro $200/yr, Claude Team Premium $100/mo annual (20% off), Google AI Pro $199.99/yr (16.6% off; Ultra 5x/20x monthly only), SuperGrok Lite/SuperGrok/SuperGrok Plus/SuperGrok Heavy annual at 10x monthly (16.7% off), Ollama Pro $200/yr, Cursor Pro/Pro+/Ultra 20% off, Kimi v1+v2 all tiers 20% off, GLM Global USD 30% off ($56/mo Pro), GLM CN 20% off, Aliyun Coding/MiniMax Token 20% off, StepFun official annual prices (CNY/yr: Plus 936, Pro 1860, Max 4266, legacy Mini 456, legacy Max 6666), MiniMax M Plan CN 1/6 off on monthly rows (10 monthly payments; explicit annual rows also present), OpenDesign Go $84/yr (30% off); MiMo 88折/annual-first-purchase deliberately NOT adopted upstream",
                "total_benchmarked_plans": len(benchmarked_points),
                "total_unbenchmarked_plans": len(unbenchmarked_points),
                "total_all_efforts_configurations": len(all_efforts_points)
            },
            "rankings": benchmarked_points
        }, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(benchmarked_points)} task-ranked points to {out_json}")

    # Save benchmarked CSV
    csv_fields = [
        "task_rank", "cohort_raw_rank", "rank_delta", "annual_task_rank", "annual_rank_shift",
        "plan_name", "price_usd", "effective_monthly_fee_usd", "annual_fee_usd", "annual_discount_pct",
        "served_model", "output_tokens_per_task", "benchmark_score_pct",
        "monthly_tokens", "monthly_tasks", "cost_per_task_usd", "tasks_per_dollar",
        "cost_per_task_annual_usd", "tasks_per_dollar_annual",
        "raw_usd_per_mtok", "confidence", "plan_id",
        "plan_name_en", "plan_gen", "workload", "unmetered", "promo_until",
    ]
    out_csv = DERIVED_DIR / "task-ranking.csv"
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(benchmarked_points)
    print(f"Saved {len(benchmarked_points)} task-ranked points to {out_csv}")

    # Save all-efforts JSON & CSV
    out_all_json = DERIVED_DIR / "task-ranking-all-efforts.json"
    with open(out_all_json, "w", encoding="utf-8") as f:
        json.dump({
            "metadata": {
                "benchmark": "DeepSWE v1.1 (deepswe.datacurve.ai)",
                "metric": "Output token consumption (median output tokens / task) across all evaluated reasoning tiers",
                "reference_data": "FeiZhuLulu/real-api-pricing",
                "total_configurations": len(all_efforts_points)
            },
            "rankings": all_efforts_points
        }, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(all_efforts_points)} all-efforts points to {out_all_json}")

    csv_fields_all = [
        "task_rank", "cohort_raw_rank", "rank_delta", "annual_task_rank", "annual_rank_shift",
        "plan_name", "price_usd", "effective_monthly_fee_usd", "annual_fee_usd", "annual_discount_pct",
        "served_model", "effort_tier", "output_tokens_per_task", "benchmark_score_pct",
        "monthly_tokens", "monthly_tasks", "cost_per_task_usd", "tasks_per_dollar",
        "cost_per_task_annual_usd", "tasks_per_dollar_annual",
        "raw_usd_per_mtok", "confidence", "plan_id",
        "plan_name_en", "plan_gen", "workload", "unmetered", "promo_until",
    ]
    out_all_csv = DERIVED_DIR / "task-ranking-all-efforts.csv"
    with open(out_all_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields_all, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_efforts_points)
    print(f"Saved {len(all_efforts_points)} all-efforts points to {out_all_csv}")

    # Save unbenchmarked models
    unbench_json = DERIVED_DIR / "unbenchmarked-models.json"
    with open(unbench_json, "w", encoding="utf-8") as f:
        json.dump(unbenchmarked_points, f, indent=2, ensure_ascii=False)

    unbench_csv = DERIVED_DIR / "unbenchmarked-models.csv"
    with open(unbench_csv, "w", encoding="utf-8", newline="") as f:
        unbench_fields = ["plan_name", "price_usd", "effective_monthly_fee_usd", "annual_fee_usd", "annual_discount_pct", "served_model", "monthly_tokens", "raw_usd_per_mtok", "benchmark_note", "confidence", "plan_id",
                          "plan_name_en", "plan_gen", "workload", "unmetered", "promo_until"]
        writer = csv.DictWriter(f, fieldnames=unbench_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(unbenchmarked_points)
    print(f"Saved {len(unbenchmarked_points)} unbenchmarked points to {unbench_csv}")

    return benchmarked_points, unbenchmarked_points, all_efforts_points


if __name__ == "__main__":
    compute_task_rankings()
