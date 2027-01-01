# -*- coding: utf-8 -*-
"""生成 data/adopted.csv：每个 (套餐, 实际服务模型) 一行，一个采用值。

所有取舍在这里写死并注明理由；原始多源数据留在 data/subscription-quotas*.json 不动。
真实单价 = 月费(USD) / 月 token（全口径：输入+缓存读+缓存写+输出一视同仁；默认月=4周，厂商独立月池除外；饱和使用）。
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "adopted.csv"
CONVENTIONS = json.loads((OUT.parent / "conventions.json").read_text(encoding="utf-8"))
USD_PER_CNY = CONVENTIONS["usdPerCny"]
MONTH_WEEKS = CONVENTIONS["monthWeeks"]
YI = 1e8
CURSOR_ULTRA_STANDARD_YI = 77.37
CURSOR_ULTRA_FAST_YI = 30.74
# Cursor Ultra × Opus 5.5（Other Models 池）—— X @xuanwo usage-events CSV 导出（2026-10-05，维护者
#   转交截图）：账期内 Other Models 用量全程 claude-opus-5-5-high，导出 9/14–10/5 共 176 条、
#   778,341,121 tok（cache读748,779,006/写24,358,860/普通输入9,402/输出5,193,853，hit 96.85%）；
#   CSV 无账期边界与 % 字段，按整份导出即该账期 Other Models 全部用量统计（≈月池用尽，见 worth 对账）。
CURSOR_ULTRA_OPUS55_SEGMENT = {"cache_read": 748_779_006, "cache_create": 24_358_860,
                             "input": 9_402, "output": 5_193_853}
CURSOR_ULTRA_OPUS55_USED_TOKENS = 778_341_121
assert sum(CURSOR_ULTRA_OPUS55_SEGMENT.values()) == CURSOR_ULTRA_OPUS55_USED_TOKENS
# Other Models 月池社区口径美元（官方页现仅写 Included；Wayback 2026-08-19 计划表 Ultra $400 有档，
#   CellCog 仪表盘曾示 $500）：Pro $20 / Pro+ $70 / Ultra $400——仅作 Ultra 用尽判断的对账；
#   Pro / Pro+ 按池比跨档派生 2026-10-08 裁定不画（无独立实测）
CLAUDE_MAX_20X_YI = round(47.2 * MONTH_WEEKS / 1.5 * 1.25)
CLAUDE_WEEKLY_20X_TO_5X = 2
# Grok 4.6 周池 —— 2026-09-30 裁定带分项实测统一折算（此前为 raw 合计口径）：
#   issue #56（Grok Build _x.ai/billing 每 5 分钟轮询周额度 %，对照 unified.jsonl）两个完整平常周
#   cache 206.4M / 入 15.3M / 出 1.29M = +193 个百分点，按 Grok API 价折 worth $141.54；
#   V2EX 受控打满 127,272,629 token（整周 100%）无分项，按已是标准档计 worth $71.909；
#   两样本按百分点合并 ÷293pp → 周 worth ÷ 标准档混合价 $0.565/MTok = 周池 token
#   （计算在 SUPERGROK_WEEKLY_TOKENS，定义于 blended 之后）；疑似双倍活动周（236M、274M）与低命中周未计入。
SUPERGROK46_ISSUE56_SEGMENT = {"cache_read": 206_400_000, "input": 15_300_000, "output": 1_290_000}
SUPERGROK_V2EX_WEEK_TOKENS = 127_272_629
# Grok 4.7 周池：round2 维护者本机实测（Grok Build CLI，xhigh）——「这次」窗 cache 51,728,640 /
#   未缓存入 4,621,905 / 出 278,838 = 56,629,383 tok = 周额度 +45.5475%（裁定三窗中该窗最可信：
#   消耗份额最大、读数取整误差占比最小；「之前」8% 窗反推 176.1M、汇总 132.1M 不采）。
#   round1（三会话 13.44M/约8%→168.0M/周）删除版份额系推断，偏高约 35%，已被本轮取代。
#   「之前」窗已确认为 round1 三会话之和：删除版实得 628,541 tok、实占约 0.36% 周池（round1 按约 1% 估）。
#   2026-09-30 起按标价折 worth ÷45.5475% ÷ 标准档混合价换算（见 SUPERGROK47_WEEKLY_TOKENS）。
SUPERGROK47_ROUND2_SEGMENT = {"cache_read": 51_728_640, "input": 4_621_905, "output": 278_838}
SUPERGROK47_ROUND2_FRACTION = 0.455475
SUPERGROK_PANEL_USD = 25
CHATGPT_PLUS_LUNA_USED_TOKENS = 112_666_769
CHATGPT_PLUS_LUNA_USED_FRACTION = 0.06
CHATGPT_PLUS_ASTRA_USED_TOKENS = 10_336_745
CHATGPT_PLUS_ASTRA_USED_FRACTION = 0.26
# GPT-6 Sol（9/22 新发）Plus —— 2026-09-24 维护者本机 Codex 实测：当日增量 15,716,975 tok（全 gpt-6-sol）= 周额度约 6%
CHATGPT_PLUS_SOL6_SEGMENT = {"input": 693_878, "output": 46_713, "cache_read": 14_976_384}
CHATGPT_PLUS_SOL6_USED_TOKENS = 15_716_975
CHATGPT_PLUS_SOL6_USED_FRACTION = 0.06
assert sum(CHATGPT_PLUS_SOL6_SEGMENT.values()) == CHATGPT_PLUS_SOL6_USED_TOKENS
# GPT-6 Luna（9/22 新发）Plus —— round2：2026-09-28 维护者本机 Codex 实测（effort=max）：
#   新一周窗 09-27 22:09 97% → 09-28 20:44 91%（6pp），段内 +137,648,446 tok 全为 gpt-6-luna
#   （gpt-5.6-luna 累计 205,934,189 未动、6sol/astra 计数未动）。本周 22.94M tok/pp ≈ round1 合并样本
#   11.01M 的 2.08×（standard 段 10.20M 的 2.25×），两侧取整区间不重叠，判周池放大或 effort 计权变化而非噪声；
#   裁定新一周分开记，采用本周样本，round1（48%→35%，143,157,917 tok/13pp→44.05亿）留作对照不合并不平均
CHATGPT_PLUS_LUNA6_SEGMENT = {"input": 3_129_683, "output": 757_355, "cache_read": 133_761_408}
CHATGPT_PLUS_LUNA6_USED_TOKENS = 137_648_446
CHATGPT_PLUS_LUNA6_USED_FRACTION = 0.06
assert sum(CHATGPT_PLUS_LUNA6_SEGMENT.values()) == CHATGPT_PLUS_LUNA6_USED_TOKENS
# GPT-6.1 Sol（GPT-6 Sol 后继）Plus —— 2026-09-30 维护者本机 Codex 实测：周窗剩余 81%→50%（31pp），
#   整段 55,532,850 tok 全为 gpt-6.1-sol（=81%→65% + 65%→60% + 60%→50% 三段边界拼合；截图标题 82%/32pp，
#   起始读数更正为 81%）
CHATGPT_PLUS_SOL61_SEGMENT = {"input": 2_742_389, "output": 254_397, "cache_read": 52_536_064,
                              "cache_write": 0}
CHATGPT_PLUS_SOL61_USED_TOKENS = 55_532_850
CHATGPT_PLUS_SOL61_USED_FRACTION = 0.31
assert sum(CHATGPT_PLUS_SOL61_SEGMENT.values()) == CHATGPT_PLUS_SOL61_USED_TOKENS
# 2026-11-09 本机 Codex 周窗（2026-11-04 21:02 PT → 2026-11-11 21:02 PT），22:11 PT 读到 67% used。
# 67pp 是 Plus 共享周条。分子是该窗口全部模型的 API list-worth $25.77（其中 Sol $23.157456），
# 与上面的纯 Sol 段按百分点合并。不把 $23.16 单独除以 67%。
CHATGPT_PLUS_SOL61_WEEK_20261109_WORTH_USD = 25.77
CHATGPT_PLUS_SOL61_WEEK_20261109_PP = 67.0
# GPT-5.6 Luna Plus —— chatgpt-luna-adoption-round6 样本分项（cache_read 109,356,416 / input 2,941,040 / output 369,313）
CHATGPT_PLUS_LUNA_SEGMENT = {"input": 2_941_040, "output": 369_313, "cache_read": 109_356_416}
assert sum(CHATGPT_PLUS_LUNA_SEGMENT.values()) == CHATGPT_PLUS_LUNA_USED_TOKENS
# GPT-6.3 Astra（2026-12-11 发布，官方公告 Plus/Pro/Business 额度为 6.2 Astra 的 3×）Plus ——
#   2026-12-26 19:28 PST 基线零起点（5h 100%、周 100%）→ 2026-12-27 05:52 PST 实打满 5h 窗（5h 0%、周 84%，Δ7d=16pp）；
#   按 token_usage_record 唯一 response_id 去重（272 次，含 1 次被 token_count 漏记的 250,206 tok compaction 调用，0 次超 272K）：
#   uncached 386,388 / cached 33,937,928（命中 98.87%）/ output 80,842（含 reasoning 10,677）= 34,405,158 tok，
#   按短上下文官方标价 $0.40/$8/$40 折 list-worth $19.9000；整窗 ÷16% ×4周 = $497.50 ÷ 标准档 $0.788 = 6.31 亿/月。
CHATGPT_PLUS_ASTRA63_SEGMENT = {"input": 386_388, "output": 80_842, "cache_read": 33_937_928}
CHATGPT_PLUS_ASTRA63_USED_TOKENS = 34_405_158
CHATGPT_PLUS_ASTRA63_USED_FRACTION = 0.16
assert sum(CHATGPT_PLUS_ASTRA63_SEGMENT.values()) == CHATGPT_PLUS_ASTRA63_USED_TOKENS
# 实测样本统一折算价目（cached, input, output，USD/MTok）——2026-09-30 裁定：
#   带 token 分项的实测样本按该模型标价折 list-worth 再按负载档混合价换算
GPT6_SOL_LIST = (0.2, 2.0, 10.0)       # $2/$10 为 AA 页标价；cached 按 0.1× 推定
GPT6_LUNA_LIST = (0.01, 0.1, 0.5)      # scores-gpt6luna-round1 存档 AA 标价；cached 按 0.1× 推定
GPT61_SOL_LIST = (0.1, 2.0, 10.0)      # GPT-6.1 Sol 官方价：learn.chatgpt.com token rates credits 2.5/50/250 ÷25；developers.openai.com $2/$0.10/$10（cached=输入5%，写$2.5段内为0）
GPT63_ASTRA_LIST = (0.4, 8.0, 40.0)    # GPT-6.3 Astra 官方标价（≤272K）：developers.openai.com/api/docs/models/gpt-6.3-astra.md（与 6.2 Astra 同价，标准混合 $0.788/MTok）
GPT56_LUNA_LIST = (0.02, 0.2, 1.2)     # METERED openai_luna_api（1:10:60）
GROK_LIST = (0.5, 2.0, 6.0)            # Grok 4.6/4.7 <200K 官方 API 价（docs.x.ai）
GEMINI_FLASH_LIST = (0.075, 0.75, 3.75)  # Gemini Flash 引入价至 2026-12-31（gemini-weekly-round7）
# Astra Pro20x 周池 —— round14 后按实测源加权（round10 的 10% 与 Pro20x 档位经确认属实）：
#   Observatory 8.53×3 + round10 13.8×3 + g5a 7.52×3 + msg7086 8.07×2 + 图1维护者面板 10.0×3
#   + 图4(2/3周) 8.18×2 + 图2 X自述 9.25×1 + 图3 sub2后台 10.3×1 = 171.6/18 = 9.53 亿/周；
#   维护者自测≈32亿/月与 lichengzhe 网关 21~23 亿按裁定不入权；纯口述与下限源不进均值
CHATGPT_PRO20X_ASTRA_WEEK_YI = 9.53
CHATGPT_PRO20X_ASTRA_MONTHLY_YI = round(CHATGPT_PRO20X_ASTRA_WEEK_YI * MONTH_WEEKS, 2)
# Sol Pro20x —— 2026-09-21 裁定由 Plus×20 派生值改五源实测加权（权重同 Astra round14 惯例：
#   连续序列/受控打满×3、自述份额×2、社区口述×1；Plus×20=123.2 派生值不入权仅对照）：
#   Observatory 遥测 143.6×3 + 《财经》打满 109×3 + 网关 139.5×2（含两段Astra，混合负载降权不剔除）
#   + 社区健康周 131.2×2 + imon139 口述 120×1 = 1419.2/11
CHATGPT_PRO20X_SOL_MONTHLY_YI = round(1419.2 / 11, 2)
# Devin Max —— 同账号 cc usage 两段实测：Astra 段为 round4 87pt 近满周（305,025,580 tok/667 calls，
#   剩余100%→13%）；Opus 5.5 段为双检查点增量（2026-09-23，云端剩余75%→27% 差48pt，
#   xhigh +1,142 calls/+512,221,810 tok hit 92.38%、high +118/+13,111,946 hit 89.32%，合计525,333,756）；
#   裁定各段 pp 全归对应模型增量（swe-2 等免费不占额度）。
#   2026-09-24 裁定：两段实测负载均偏离标准档，入库按标价折 list-worth 再按统一负载档换算
#   （Opus 5.5 用 Anthropic 档、Astra 用标准档——OpenAI 无缓存写费，cache_create 按普通输入计）；
#   raw total 口径留作对照见各行注。worth 对账（恒定池假说）：Opus5.5 段 $336.4(5m写)~$457.2(1h写)
#   →池$700.8~952.5；Astra 段 $356.6~365.8→池$409.8~420.5——恒定池成立须 Opus5.5 按 ~0.6× 标价计，
#   折算只依赖标价比例，不依赖绝对值。
DEVIN_MAX_ASTRA_SEGMENT = {"cache_read": 300_944_710, "cache_create": 3_708_954, "input": 1_998, "output": 369_918}
DEVIN_MAX_ASTRA_USED_TOKENS = 305_025_580
DEVIN_MAX_ASTRA_USED_FRACTION = 0.87
DEVIN_MAX_OPUS55_SEGMENT = {"cache_read": 483_137_835, "cache_create": 40_275_697, "input": 2_672, "output": 1_917_552}
DEVIN_MAX_OPUS55_USED_TOKENS = 525_333_756
DEVIN_MAX_OPUS55_USED_FRACTION = 0.48
OPUS55_LIST = (0.2, 4.0, 20.0)  # cached/input/output 官方标价；5 分钟缓存写价见 ANTHROPIC_CACHE_WRITE_5M
# Haiku 5.5 分段价（platform.claude.com pricing，2026-10-08 核对）：≤100K / >100K（5×）两档 (cached, 写5m, 出)。
#   90/10 混合口径的理由见下文 RATIO_HAIKU55 注释；因 SUBS 在 import 阶段求值，此处先定义。
HAIKU55_LE100K = (0.01, 0.125, 0.5)
HAIKU55_GT100K = (0.05, 0.625, 2.5)
assert sum(DEVIN_MAX_ASTRA_SEGMENT.values()) == DEVIN_MAX_ASTRA_USED_TOKENS
assert sum(DEVIN_MAX_OPUS55_SEGMENT.values()) == DEVIN_MAX_OPUS55_USED_TOKENS
# Devin Pro $20 × Claude Sonnet 5.5 (High) —— 维护者 Devin CLI 两个 /usage 检查点（2026-10-31）：
#   会话开始 Daily 0% / Weekly 47%，结束 Daily 13% / Weekly 53%；同一 /session-stats 记
#   in 321,872 / out 41,557 / cache_read 8,035,217 = 8,398,646 tok（8.4M，100% Sonnet 5.5 High）。
#   采用周窗 6pp（月按通用 4 周）：Daily 13pp 反推日池 64.6M、×7=452M/周 > 周池约 140M，
#   日上限更宽松，饱和使用时绑定约束是周池，故按周窗入账、Daily 只作一致性旁证。
#   CLI /session-stats 不单列 cache_create：按 Anthropic 档口径，非缓存输入按 5 分钟写价 $2.5 计；
#   若按普通输入价 $2.0 计得 5.93 亿（敏感性，不采）。
DEVIN_PRO_SONNET55_SEGMENT = {"cache_read": 8_035_217, "input": 321_872, "output": 41_557}
DEVIN_PRO_SONNET55_USED_TOKENS = 8_398_646
DEVIN_PRO_SONNET55_WEEKLY_FRACTION = 0.06
SONNET55_LIST = (0.1, 2.0, 10.0)  # cached/input/output 官方标价（降价后）；5 分钟缓存写价 $2.5 见 ANTHROPIC_CACHE_WRITE_5M
assert sum(DEVIN_PRO_SONNET55_SEGMENT.values()) == DEVIN_PRO_SONNET55_USED_TOKENS
# Devin Pro $20 × Claude Haiku 5.5 (Max) —— 同一账号 2026-10-31 第二个 /usage 双检查点，紧接 Sonnet 5.5 段：
#   开始 Daily 13% / Weekly 53%，结束 Daily 17% / Weekly 55%（周 +2pp、日 +4pp）；/session-stats
#   in 1,076,726 / out 531,852 / cache_read 22,846,818 = 24,455,396 tok（Tokens by model：Haiku 5.5 Max
#   24M 98%、Compactor (Luna) 57k、Unknown 544k 2%）。Haiku 价格低、2pp 整数读数误差大，故 low；
#   与 Sonnet 段同一周窗且两段连续，池 worth 可互证（本段 $31.45/周 vs Sonnet $33.73/周）。
DEVIN_PRO_HAIKU55_SEGMENT = {"cache_read": 22_846_818, "input": 1_076_726, "output": 531_852}
DEVIN_PRO_HAIKU55_USED_TOKENS = 24_455_396
DEVIN_PRO_HAIKU55_WEEKLY_FRACTION = 0.02
assert sum(DEVIN_PRO_HAIKU55_SEGMENT.values()) == DEVIN_PRO_HAIKU55_USED_TOKENS
# Devin Pro $20 × Muse Wonder (High) —— 同一账号 2026-10-31 第三个 /usage 双检查点，紧接 Haiku 5.5 段：
#   开始 Daily 17% / Weekly 55%，结束 Daily 47% / Weekly 70%（周 +15pp、日 +30pp）；/session-stats
#   in 141,745 / out 44,428 / cache_read 7,501,572 = 7,687,745 tok（Tokens by model：Muse Wonder High
#   7.7M 100%、Unknown 0）。Muse Wonder 尚无已采用 API 标价 → 无法按标价折 worth，本行记 raw total
#   （workload=measured）；本段实测负载 97.6%/1.8%/0.58% 与标准档 97%/2.5%/0.5% 极接近，两口径差 <2%。
DEVIN_PRO_MUSE_SEGMENT = {"cache_read": 7_501_572, "input": 141_745, "output": 44_428}
DEVIN_PRO_MUSE_USED_TOKENS = 7_687_745
DEVIN_PRO_MUSE_WEEKLY_FRACTION = 0.15
assert sum(DEVIN_PRO_MUSE_SEGMENT.values()) == DEVIN_PRO_MUSE_USED_TOKENS
# Devin Pro $20 × Claude Fable 5.1 (High) —— 同一账号 2026-10-31 第四个 /usage 双检查点，紧接 Muse Wonder 段：
#   开始 Daily 47% / Weekly 70%，结束 Daily 72% / Weekly 83%（周 +13pp、日 +25pp）；/session-stats
#   in 154,966 / out 16,322 / cache_read 4,295,480 = 4,466,768 tok（Tokens by model：Fable 5.1 High
#   4.5M 98%、Unknown 103k 2%）。Fable 5.1 官方价：in $10 / out $50 / cache读 $0.25 / 5m写 $12.5
#   （claude-fable51-round1-2026-09-13.json）；按 Anthropic 档把非缓存输入按 5m 写价计。
DEVIN_PRO_FABLE51_SEGMENT = {"cache_read": 4_295_480, "input": 154_966, "output": 16_322}
DEVIN_PRO_FABLE51_USED_TOKENS = 4_466_768
DEVIN_PRO_FABLE51_WEEKLY_FRACTION = 0.13
FABLE51_LIST = (0.25, 10.0, 50.0)  # cached/input/output；5m 写价 $12.5 见 ANTHROPIC_CACHE_WRITE_5M
assert sum(DEVIN_PRO_FABLE51_SEGMENT.values()) == DEVIN_PRO_FABLE51_USED_TOKENS
# Devin Pro $20 × Claude Opus 5.5 (High) —— 维护者 2026-11-01 新周窗从 0% 起跑的干净样本：
#   开始 Daily 0% / Weekly 0%（限流已重置），结束 Daily 56% / Weekly 28%；/session-stats
#   in 849,951 / out 82,888 / cache_read 13,374,805 = 14,307,644 tok（Tokens by model：Opus 5.5 High
#   15M 100%）。按 Opus 5.5 标价 cached$0.2 / 写5m $5 / in$4 / out$20 折 worth（非缓存输入按写价计）。
#   28pp 大信号、单模型、零起点无污染 → high；池 worth $30.65/周落在其余四段的 $29.44~33.73 区间中部。
DEVIN_PRO_OPUS55_SEGMENT = {"cache_read": 13_374_805, "input": 849_951, "output": 82_888}
DEVIN_PRO_OPUS55_USED_TOKENS = 14_307_644
DEVIN_PRO_OPUS55_WEEKLY_FRACTION = 0.28
assert sum(DEVIN_PRO_OPUS55_SEGMENT.values()) == DEVIN_PRO_OPUS55_USED_TOKENS
# Devin Pro $20 × Gemini 4 Neon (XHigh) —— 维护者 Devin CLI 两段连续 /usage 检查点（2026-11-26，同一周窗）：
#   ①会话开始 Daily 0% / Weekly 42%（周条 Nov 29 11:00 AM UTC+3 重置），结束 Daily 12% / Weekly 48%；
#   in 233,424 / out 13,529 / cache_read 1,913,565 = 2,160,518 tok（Tokens by model：Neon XHigh 2.2M 100%）。
#   ②紧接第二段 Daily 12%→76% / Weekly 48%→81%；in 792,467 / out 126,708 / cache_read 13,566,967
#   = 14,486,142 tok（Neon XHigh 15M 99%、Compactor (Luna) 95k 1%）。两段合计 39pp，合并缓存读取 93.0%。
#   按现行 Gemini 94% 负载档（conventions.geminiTokenMix，$0.381/MTok）折算为 2.02 亿/月（2026-11-27/12-05 由 90% 档 1.55 亿上调）。
DEVIN_PRO_NEON_1_SEGMENT = {"cache_read": 1_913_565, "input": 233_424, "output": 13_529}
DEVIN_PRO_NEON_1_USED_TOKENS = 2_160_518
DEVIN_PRO_NEON_1_WEEKLY_PP = 6
DEVIN_PRO_NEON_2_SEGMENT = {"cache_read": 13_566_967, "input": 792_467, "output": 126_708}
DEVIN_PRO_NEON_2_USED_TOKENS = 14_486_142
DEVIN_PRO_NEON_2_WEEKLY_PP = 33
DEVIN_PRO_NEON_WEEKLY_FRACTION = (DEVIN_PRO_NEON_1_WEEKLY_PP + DEVIN_PRO_NEON_2_WEEKLY_PP) / 100
DEVIN_PRO_NEON_USED_TOKENS = DEVIN_PRO_NEON_1_USED_TOKENS + DEVIN_PRO_NEON_2_USED_TOKENS
assert sum(DEVIN_PRO_NEON_1_SEGMENT.values()) == DEVIN_PRO_NEON_1_USED_TOKENS
assert sum(DEVIN_PRO_NEON_2_SEGMENT.values()) == DEVIN_PRO_NEON_2_USED_TOKENS
# Droid Max × Opus 5.5 —— 维护者 Factory Droid 本机 /limits 周窗（7-day rolling）已用 1%→9% 两段增量直测：
#   1→5（xhigh）+35,598,616 tok、5→9（high，新会话 47f9711d）+36,567,946 tok，合计 72,166,562 tok ÷ 8pp；
#   段内 auto 0 增量、glm-5.3-flash +50,317（占 0.14%，Droid Core 免费池不进 Opus 速率）；
#   1→9 合计分拆 in 793,017/out 375,172/cache_create 3,640,056/cache_read 67,311,924/thinking 46,393
#   （hit 93.82%，factoryCredits 16,935,482）；同 devin_max×opus-5.5 口径按标价折 worth 再按 Anthropic 档换算，
#   thinking 不计费（2026-09-29 裁定；factoryCredits 对账亦不含 thinking）。
DROID_MAX_OPUS55_SEGMENTS = {"1to5_xhigh": 35_598_616, "5to9_high": 36_567_946}
DROID_MAX_OPUS55_SEGMENT = {"cache_read": 67_311_924, "cache_create": 3_640_056, "input": 793_017,
                            "output": 375_172, "thinking": 46_393}
DROID_MAX_OPUS55_USED_TOKENS = 72_166_562
DROID_MAX_OPUS55_USED_FRACTION = 0.08
assert sum(DROID_MAX_OPUS55_SEGMENTS.values()) == DROID_MAX_OPUS55_USED_TOKENS
assert sum(DROID_MAX_OPUS55_SEGMENT.values()) == DROID_MAX_OPUS55_USED_TOKENS
# Droid Pro × Opus 5.5 —— 社区口述（X @SnowyWar36965，2026-09-28）：Pro $20 跑 Opus 5.5 小动画用掉 5h 窗约 70%，
#   帖主按等价 API 消耗折算 5h≈$15.4 / 周≈$45 / 月≈$160（Max 10x 对应 $154/$450/$1,600）；
#   无 token 分拆与面板截图，只取帖主月值 list-worth，按 Anthropic 档换算（同 droid_max 口径）。
DROID_PRO_OPUS55_COMMUNITY_WORTH_USD = {"5h": 15.4, "week": 45.0, "month": 160.0}
# Factory 30 天滚动窗 = 2× 7 天窗（2026-10-03 维护者裁定）：Droid 月额度按周 ×2，不用通用 ×4 周。
DROID_MONTH_WEEKS = 2
# Google AI Pro 周帽 —— round7 维护者本地实测：B 整段 55.343M raw = 周条 +9.88%。
#   官方按 API worth 合池计权（实证：B1/B2 的 %比 0.405≈worth比 0.407，非 raw比 0.448）；
#   实测 cache 82.6% 打不到标准 97% cache——2026-09-30 裁定带分项样本按标价折 worth 后用低缓存档
#   换算（标准档口径 44.78 亿不采，raw 口径 20.70 亿留作对照）
GOOGLE_PRO_B_TOTAL_TOKENS = 55_343_000
GOOGLE_PRO_B_WEEKLY_FRACTION = 0.0988
GOOGLE_PRO_B_SEGMENT = {"cache_read": 45_688_000, "input": 9_258_000, "output": 398_000}
# issue #54（NTRYourWaifu，agy /quota 每 5 分钟轮询周额度 %）：三个周窗、只计 3.8 Flash ≥95% 区段
#   853.43M raw = +165.77 个百分点，与维护者本机样本按百分点合并（2026-09-29 裁定）
GOOGLE_PRO_ISSUE54_TOKENS = 853_430_000
GOOGLE_PRO_ISSUE54_WEEKLY_PP = 165.77
GOOGLE_PRO_ISSUE54_SEGMENT = {"cache_read": 695_700_000, "input": 146_250_000, "output": 11_480_000}
# issue #55（NTRYourWaifu，agy CLI 同法）：只计 3.6 Flash ≥95% 区段，95.60M raw = +21.70pp
GOOGLE_PRO_ISSUE55_WEEKLY_PP = 21.70
GOOGLE_PRO_ISSUE55_SEGMENT = {"cache_read": 78_320_000, "input": 14_950_000, "output": 2_330_000}
# Gemini 4 Argon —— Pro 独立周池（官方论坛 2026-10-15：weekly-only Argon quota，不与 3.8 Flash
#   合池）。X @leo114119 推文截图第三方网关面板：Argon·7天 已用 15.1%，网关统计 23 次调用
#   输入 109K / 输出 75.1K（含推理 28K）/ 缓存读 955K；其余各池 0%，段用量全归 Argon（推断）。
#   帖主反推周限≈$10；按官方引入价逐项折 worth $1.0645 ÷15.1pp → $7.05/周。
GOOGLE_PRO_ARGON_SEGMENT = {"cache_read": 955_000, "input": 109_000, "output": 75_100}
GOOGLE_PRO_ARGON_WEEKLY_PP = 15.1
GEMINI_ARGON_LIST = (0.10, 2.0, 10.0)  # Gemini 4 Argon 引入价至 2026-11-30（ai.google.dev pricing；输出含 thinking，缓存仅隐式读价），其后 $0.2/$4/$20 须复核
# Gemini 4 Neon —— Google AI Pro 的 Gemini 周表，与 Ultra 5x、已采用 Argon 行分开（issue #248 + 社区 issue #279 两段按百分点合池，共 109pp）：
#   1) #248 维护者本机（2026-11-20 7:51 AM–6:40 PM PT，37pp，277 次纯 Neon，raw 55,958,318，命中 88.04%，worth $31.631193 → 周 $85.49）；
#   2) #279 社区样本（2026-12-01 21:31Z–12-03 01:00Z，周余 72%→0% = 72pp，881 次 Neon 占 raw 99.98%，raw 194,308,190，命中 95.87%，worth $64.171645 → 周 $89.13；起点 72%/71% 与 0% 截断留作敏感性）。
#   两段合池 worth $95.802838 ÷ 109pp = $87.89251/周（与 Ultra 20x 实测 $1,751.72/周吻合至 19.93×）。
GOOGLE_PRO_NEON_R2_SEGMENT = {"cache_read": 49_013_359, "input": 6_657_933, "output": 287_026}
GOOGLE_PRO_NEON_R2_RAW_TOKENS = 55_958_318
GOOGLE_PRO_NEON_R2_WEEKLY_PP = 37
GOOGLE_PRO_NEON_ISSUE279_SEGMENT = {"cache_read": 185_496_966, "input": 7_985_105, "output": 826_119}
GOOGLE_PRO_NEON_ISSUE279_RAW_TOKENS = 194_308_190
GOOGLE_PRO_NEON_ISSUE279_WEEKLY_PP = 72
GOOGLE_PRO_NEON_RAW_TOKENS = GOOGLE_PRO_NEON_R2_RAW_TOKENS + GOOGLE_PRO_NEON_ISSUE279_RAW_TOKENS
GOOGLE_PRO_NEON_WEEKLY_PP = GOOGLE_PRO_NEON_R2_WEEKLY_PP + GOOGLE_PRO_NEON_ISSUE279_WEEKLY_PP
GEMINI_NEON_LIST = (0.15, 3.0, 15.0)  # Gemini Developer API，2026-11-18：cache read $0.15 / input $3 / output $15；无显式 cache write，两段写 0
GEMINI_HELIUM_LIST = (0.075, 1.5, 7.5)  # Gemini 4 Helium 扁平 1M 单价：cache read $0.075 / input $1.5 / output $7.5（恰好为 Neon 1:2；local-samples-round7-2026-12-19.json）
assert sum(GOOGLE_PRO_NEON_R2_SEGMENT.values()) == GOOGLE_PRO_NEON_R2_RAW_TOKENS
assert sum(GOOGLE_PRO_NEON_ISSUE279_SEGMENT.values()) == GOOGLE_PRO_NEON_ISSUE279_RAW_TOKENS
# Google AI Ultra 5x × Gemini 4 Neon —— 2026-12-05 换池后维护者本机四段独立完成周窗按百分点合池（共 352.392972pp，跨 2 个独立 Ultra 5x 账号，纯本地订阅）：
#   1) Account B W1（2026-12-05 19:44–12-07 11:22 PT，HTTP 429 周打空 100pp，7,494 次，raw 1,627,820,493，命中 95.65%，worth $570.501138）；
#   2) Account A W1（2026-12-08 08:20–12-12 15:50 PT，HTTP 429 周打空 100pp，7,148 次，raw 1,673,722,687，命中 95.99%，worth $557.310277）；
#   3) Account B W2（round7 Sample C，2026-12-12 19:44–12-19 09:38 PT，API 精确 52.392972pp，3,747 次含 467 次 Helium，raw 737,383,023，命中 93.91%，worth $303.947252 → 周 $580.13）；
#   4) Account A W2（2026-12-14 03:52–12-19 19:25 PT，HTTP 429 周打空 100pp 且 12-20 00:30 PT 面板 0%，4,987 次含 173 次 Helium / 19 次 Hydrogen，raw 1,039,488,608，命中 90.60%，worth $567.471034）。
#   四段合池 worth $1,999.229702 ÷ 352.392972pp ＝ $567.32962/周（较 12-05 前 208pp 旧池 $536.15 +5.8%，段间 CV 1.6%；12-05 前旧池留作历史不混池）。
GEMINI_HYDROGEN_LIST = (0.075, 1.5, 7.5)  # Gemini Developer API，2026-11-18：cache read $0.075 / input $1.5 / output $7.5
GEMINI_CARBON_REG_LIST = (0.20, 4.0, 20.0)  # Gemini 4 Carbon 2026-12-01 起常设标价（非 Devin Max 11/20–21 引入价）
GEMINI_35_FLASH_LITE_LIST = (0.03, 0.30, 2.50)  # Gemini 3.5 Flash-Lite 官方标价
GOOGLE_ULTRA5X_R8_B_W1_NEON_SEGMENT = {"cache_read": 1_548_962_003, "input": 70_393_376, "output": 8_465_114}
GOOGLE_ULTRA5X_R8_B_W1_WEEKLY_PP = 100.0
GOOGLE_ULTRA5X_R8_A_W1_NEON_SEGMENT = {"cache_read": 1_599_115_590, "input": 66_805_293, "output": 7_801_804}
GOOGLE_ULTRA5X_R8_A_W1_WEEKLY_PP = 100.0
GOOGLE_ULTRA5X_R8_B_W2_NEON_SEGMENT = {"cache_read": 610_131_322, "input": 36_207_127, "output": 5_443_451}
GOOGLE_ULTRA5X_R8_B_W2_HELIUM_SEGMENT = {"cache_read": 76_758_579, "input": 8_320_261, "output": 522_283}
GOOGLE_ULTRA5X_R8_B_W2_WEEKLY_PP = 52.392972
GOOGLE_ULTRA5X_R8_A_W2_NEON_SEGMENT = {"cache_read": 906_091_789, "input": 92_859_095, "output": 9_495_119}
GOOGLE_ULTRA5X_R8_A_W2_HELIUM_SEGMENT = {"cache_read": 26_093_670, "input": 3_658_164, "output": 343_811}
GOOGLE_ULTRA5X_R8_A_W2_HYDROGEN_SEGMENT = {"cache_read": 664_083, "input": 273_507, "output": 9_370}
GOOGLE_ULTRA5X_R8_A_W2_WEEKLY_PP = 100.0
GOOGLE_ULTRA5X_NEON_RAW_TOKENS = 5_078_414_811
GOOGLE_ULTRA5X_NEON_WEEKLY_PP = (
    GOOGLE_ULTRA5X_R8_B_W1_WEEKLY_PP
    + GOOGLE_ULTRA5X_R8_A_W1_WEEKLY_PP
    + GOOGLE_ULTRA5X_R8_B_W2_WEEKLY_PP
    + GOOGLE_ULTRA5X_R8_A_W2_WEEKLY_PP
)
assert (
    sum(GOOGLE_ULTRA5X_R8_B_W1_NEON_SEGMENT.values())
    + sum(GOOGLE_ULTRA5X_R8_A_W1_NEON_SEGMENT.values())
    + sum(GOOGLE_ULTRA5X_R8_B_W2_NEON_SEGMENT.values())
    + sum(GOOGLE_ULTRA5X_R8_B_W2_HELIUM_SEGMENT.values())
    + sum(GOOGLE_ULTRA5X_R8_A_W2_NEON_SEGMENT.values())
    + sum(GOOGLE_ULTRA5X_R8_A_W2_HELIUM_SEGMENT.values())
    + sum(GOOGLE_ULTRA5X_R8_A_W2_HYDROGEN_SEGMENT.values())
) == GOOGLE_ULTRA5X_NEON_RAW_TOKENS
# Google AI Ultra 20x × Gemini 4 Neon —— 2026-12-05 换池后维护者本机连续两整周 100% 打空合池（共 200pp，纯本地订阅，全本地根按 response ID 全局去重）：
#   1) Account E W1（2026-12-05 13:52–12-10 19:21 PT，HTTP 429 周打空 100pp，24,774 次，raw 6,157,979,176，命中 94.98%，worth $2,244.707304）；
#   2) Account E W2（2026-12-12 13:52–12-19 07:27 PT，HTTP 429 周打空 100pp，29,433 次，raw 6,575,463,080，命中 95.45%，worth $2,326.357730）。
#   两周合池 worth $4,571.065034 ÷ 200pp ＝ $2,285.53252/周（较 12-05 前 #258 39pp $1,751.72 +30.5%，精确回复 4.03× Ultra 5x；12-05 前旧池留作历史不混池）。
GOOGLE_ULTRA20X_R8_W1_NEON_SEGMENT = {"cache_read": 5_818_772_217, "input": 307_134_130, "output": 29_916_829}
GOOGLE_ULTRA20X_R8_W1_HYDROGEN_SEGMENT = {"cache_read": 1_409_502, "input": 581_110, "output": 76_004}
GOOGLE_ULTRA20X_R8_W1_CARBON_SEGMENT = {"cache_read": 54_095, "input": 32_960, "output": 2_329}
GOOGLE_ULTRA20X_R8_W1_WEEKLY_PP = 100.0
GOOGLE_ULTRA20X_R8_W2_NEON_SEGMENT = {"cache_read": 6_070_388_556, "input": 281_863_938, "output": 34_137_713}
GOOGLE_ULTRA20X_R8_W2_HELIUM_SEGMENT = {"cache_read": 161_056_454, "input": 14_069_271, "output": 2_787_467}
GOOGLE_ULTRA20X_R8_W2_HYDROGEN_SEGMENT = {"cache_read": 9_632_563, "input": 1_307_659, "output": 180_116}
GOOGLE_ULTRA20X_R8_W2_FLASH_LITE_SEGMENT = {"cache_read": 0, "input": 36_529, "output": 2_814}
GOOGLE_ULTRA20X_R8_W2_WEEKLY_PP = 100.0
GOOGLE_ULTRA20X_NEON_RAW_TOKENS = 12_733_442_256
GOOGLE_ULTRA20X_NEON_WEEKLY_PP = GOOGLE_ULTRA20X_R8_W1_WEEKLY_PP + GOOGLE_ULTRA20X_R8_W2_WEEKLY_PP
assert (
    sum(GOOGLE_ULTRA20X_R8_W1_NEON_SEGMENT.values())
    + sum(GOOGLE_ULTRA20X_R8_W1_HYDROGEN_SEGMENT.values())
    + sum(GOOGLE_ULTRA20X_R8_W1_CARBON_SEGMENT.values())
    + sum(GOOGLE_ULTRA20X_R8_W2_NEON_SEGMENT.values())
    + sum(GOOGLE_ULTRA20X_R8_W2_HELIUM_SEGMENT.values())
    + sum(GOOGLE_ULTRA20X_R8_W2_HYDROGEN_SEGMENT.values())
    + sum(GOOGLE_ULTRA20X_R8_W2_FLASH_LITE_SEGMENT.values())
) == GOOGLE_ULTRA20X_NEON_RAW_TOKENS
# Devin Max 共享周池 —— 维护者把周 API 等价定为 $200（月 $800；issue #251，2026-11-24 确认适用于 Devin Max 全模型重算）。
#   锚点：Gemini 4 Carbon（2026-11-20~21），不把 7%（$201.21）与 9%（$191.07）两次拉伸加权，也不取中点；+2pp 隐含 $155.55 不采。
#   TokenView prices.json：cache read $0.10 / input $2 / output $10，cache write $0（Gemini 94% 负载档混合价 $0.254/MTok，2026-11-27/12-05 由 90% 档 $0.33 上调）。
#   其余 6 款 Devin Max 主力模型（重算 Astra / Opus 5.5 + 新增 Sonnet 5.5 / Fable 5.2 / Gemini 4 Neon / GPT-6.1 Sol）
#   统一按周 $200 × 4 = 月 $800 ÷ 各自所属负载档混合价派生（置信度 low，数据日期沿用 Carbon 锚点）。
DEVIN_MAX_WEEKLY_USD = 200
DEVIN_MAX_CARBON_WEEKLY_USD = DEVIN_MAX_WEEKLY_USD
GEMINI_CARBON_LIST = (0.10, 2.0, 10.0)  # cache read, input, output；cache write $0，不进混合价
GPT6_ASTRA_LIST = (1.0, 10.0, 50.0)     # GPT-6 Astra 官方标价：cache read $1 / input $10 / output $50
KIMI_199_USED_TOKENS = 37_362_656
KIMI_199_MONTHLY_FRACTION = 0.0192
KIMI_199_WEEKLY_FRACTION = 0.0961
KIMI_MONTHLY_TO_WEEKLY = 5
# issue #182（2026-11-02）：旧 699 Allegro × k3.1-pro 控制台周面板，周额度 99%（约 3h50min 后重置）；
#   Usage over time：Input 784.9M（含 Cache 读 761.6M、97%）、Output 2.2M、Total 787.1M、5552 requests；
#   作者另称有对话消耗未计入统计 → 99% 含未计入用量，按本面板推出的周池是下限。
KIMI_699_SEGMENT = {"cache_read": 761_600_000, "input": 23_300_000, "output": 2_200_000}
KIMI_699_TOTAL_TOKENS = 787_100_000
KIMI_699_WEEKLY_FRACTION = 0.99
KIMI_K31_PRO_LIST = (0.2, 2.0, 10.0)  # k3.1-pro 官方标价（$0.2/$2/$10，issue #151）；k3 的 0.3/3/15 恰为 1.5×，折算结果不变
KIMI_K27_199_USED_TOKENS = 11_913_113
KIMI_K27_199_MONTHLY_USED_FRACTION = 0.0076
CLAUDE_PRO_SESSION_TOKENS = 32_868_513
CLAUDE_PRO_WEEKLY_FRACTION = 0.07
# issue #53（NTRYourWaifu，2026-09-30 裁定改用）：两个 Pro 账号 9/14~9/22（均在永久 +25% 之后）每 5 分钟轮询
#   /api/oauth/usage seven_day %、按 message.id 去重 —— Opus 5 共 1,022.02M raw = 周 +148 个百分点；
#   两个整周分别 24.60 / 28.96 亿。取代 @shownotover 单读数 7%（疑似 9/14 前口径），不与之合并
CLAUDE_PRO_OPUS5_ISSUE53_TOKENS = 1_022_020_000
CLAUDE_PRO_OPUS5_ISSUE53_WEEKLY_PP = 148.0
# issue #53 段分项（百万 token）；缓存写全为 1h 档（按实际档位计价，同 #52 口径）
CLAUDE_PRO_OPUS5_ISSUE53_SEGMENT_M = {"cache_read": 1004.96, "cache_write_1h": 12.99,
                                    "input": 0.01, "output": 4.06}
# Opus 5 价目：cache 读 $0.5 / 1h 写 $10 / 入 $5 / 出 $25 → 段 worth $733.93
CLAUDE_PRO_OPUS5_ISSUE53_WORTH_USD = round(
    CLAUDE_PRO_OPUS5_ISSUE53_SEGMENT_M["cache_read"] * 0.5
    + CLAUDE_PRO_OPUS5_ISSUE53_SEGMENT_M["cache_write_1h"] * 10.0
    + CLAUDE_PRO_OPUS5_ISSUE53_SEGMENT_M["input"] * 5.0
    + CLAUDE_PRO_OPUS5_ISSUE53_SEGMENT_M["output"] * 25.0, 4)
# Fable 5.1 —— 首个 token×周% 同框样本（round3，维护者提供的 Max 账号同日日志）：
#   2443 轮 cache读283M+输出2.6M=285.6M raw → /usage 周额度(all models) 0%→19%；次日3017轮→24%线性互验
CLAUDE_FABLE51_DAY_TOKENS = 285_600_000
CLAUDE_FABLE51_DAY_WEEKLY_FRACTION = 0.19
CLAUDE_FABLE_WEEKLY_CAP = 0.5  # 官方：Fable 系列最多占周额度 50%（5 与 5.1 同规则）
CLAUDE_MAX_20X_WEEKLY_BOOST_YI = 47.2  # skipbit 活动期（+50% boost）周池，round6 永久换算的原始基准
# 2026-09-21 时间线校正：该样本实测于 9/4~9/5 促销期，19% 分母是活动期池 47.2亿/周（非永久池 39.25亿）。
#   会话消耗 0.19×47.2=8.97亿 Opus当量；Opus5 部分 raw≈1.13亿（cache读1.12亿+输出110万，input/write未单列→略低估Opus份额→权重略高估）；
#   Fable5.1 部分 1.725亿 raw 承担其余 → 隐含权重≈4.54×Opus，落在 Fable5 实测 4.25~6.5 区间内自洽。
#   交叉验证：按美元计权同会话≈$201→永久周池$882→纯Fable $1.04/M混合价→17.0亿/月，与权重法 17.3亿 收敛。
CLAUDE_FABLE51_OPUS_SHARE_YI = 1.131
CLAUDE_FABLE51_W = (
    CLAUDE_MAX_20X_WEEKLY_BOOST_YI * CLAUDE_FABLE51_DAY_WEEKLY_FRACTION
    - CLAUDE_FABLE51_OPUS_SHARE_YI
) / (CLAUDE_FABLE51_DAY_TOKENS / YI - CLAUDE_FABLE51_OPUS_SHARE_YI)  # ≈4.54

# Opus 5.5 —— round1 社区窗池样本（维护者提供 X @MiaAI_lab 推文截图）：xHigh 1h2m 烧 10.305亿 raw
#   (in 1.4M / out 8.0M / cache读 1.0B / cache写 21.1M) ＝ ~75% of 5h limit → raw 5h池 13.74亿。
#   档位裁定挂 Max 20x（推文未标档；隐含加权窗池量级仅与 Max20x 簇自洽）。
#   月额 = 采用月池(加权) ÷ 隐含权重；权重由样本自解，恰与官方标价混合比 0.5143 收敛
#   （差 1.2%，标价权重法 305.28亿 留作备选不采）。官方发布(9/22)同步上调 Pro/Max/Team
#   5h 上限并发放 rate-limit reset——窗池为发布期口径；公告仅提 5h 调整，周池沿用采用值。
#   交叉验证：13.74亿×0.5143=7.07亿加权 ≈ chudi 反推 Opus5 5h池 7.15亿(-1.1%) 自洽；
#   样本按新价计 $471.1 ≈ 推文 $482.63(+2.4%，token 取整内闭合)。
CLAUDE_OPUS55_SESSION_TOKENS = 1_030_500_000
CLAUDE_OPUS55_5H_FRACTION = 0.75
CLAUDE_OPUS55_POOL5H_YI = CLAUDE_OPUS55_SESSION_TOKENS / CLAUDE_OPUS55_5H_FRACTION / YI  # ≈13.74
CLAUDE_OPUS55_5H_WEIGHTED_YI = 7.15  # chudi 检查点反推 Opus5 5h池（round9 口径之一），作隐含权重锚
CLAUDE_OPUS55_W = CLAUDE_OPUS55_5H_WEIGHTED_YI / CLAUDE_OPUS55_POOL5H_YI  # ≈0.5204
CLAUDE_OPUS55_MAX20X_RAW_MONTHLY_YI = round(CLAUDE_MAX_20X_YI / CLAUDE_OPUS55_W, 2)  # ≈301.7，2026-09-30 前采用值（raw 未折算），留作对照
CLAUDE_OPUS55_SESSION = {"input": 1_400_000, "output": 8_000_000, "cache_read": 1_000_000_000, "cache_write": 21_100_000}
CLAUDE_MAX20X_WINDOWS_PER_WEEK = 5.5  # round10 条目#15 同账号多周 /usage 截图：Max 20x ≈5.5 满窗/周
CLAUDE_MAX20X_TO_PRO_WEEKLY = 10.0  # Max 20x 周额度 = Pro ×10（5h 窗 20×、20x 周池 = 5x 的 2 倍）
# Claude Team Premium 席（推文/社区称「6.25x」，非官方口径；官方 claude.com/pricing：Premium 席 = 5× Standard 席用量，
#   Standard 仅写「多于 Pro」；$125/月付、$100/月年付）× Opus 5.5 —— X @leo114119 推文（2026-10-06，维护者提供截图）：第三方 relay
#   使用统计面板 7d 窗满打 4,091,470,718 raw tokens（12,836 次请求，hit 98.8%），面板总成本
#   $1,320.3794 与 Opus 5.5 标价逐项闭合（写按 5m $5）→ 直接采面板 worth 为周池 list-worth。
#   分项为面板显示取整值（万/亿），cache_read 取残差。
CLAUDE_TEAM_OPUS55_WEEK_TOKENS = 4_091_470_718
CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD = 1320.3794
CLAUDE_TEAM_OPUS55_WEEK_SEGMENT = {"cache_read": 4_028_789_718, "cache_write": 49_239_000,
                                 "input": 26_000, "output": 13_416_000}
assert sum(CLAUDE_TEAM_OPUS55_WEEK_SEGMENT.values()) == CLAUDE_TEAM_OPUS55_WEEK_TOKENS

# Kimi 国内外同名档并为一点（2026-09-14 裁定）：月费/单价统一按国际版美元标价，
# 国内实付价保留在 price/currency 供展示层注明差价；额度仍国内档实测/派生口径，
# 海外同名档绝对 token 未实测（国际 Code 倍率 1/5/15/30× ≠ 国内 1/4/20/60×），并点仅作价位展示。
# Andante ¥49 无海外同名档，保持国内口径；Vivace $199 仅海外且无额度证据，不画。
# MiMo Token Plan：mimo.mi.com 同档同池双币种标价（¥ 国内 / $ 国际），国内外并点口径与 Kimi 相同
KIMI_INTL = {  # plan_id -> (国际版展示名, 国际版月费 USD)
    "mimo_token_lite_day": ("MiMo Token Plan Lite (Day)", 6),
    "mimo_token_lite_night": ("MiMo Token Plan Lite (Night 0.8x)", 6),
    "mimo_token_standard_day": ("MiMo Token Plan Standard (Day)", 16),
    "mimo_token_standard_night": ("MiMo Token Plan Standard (Night 0.8x)", 16),
    "mimo_token_pro_day": ("MiMo Token Plan Pro (Day)", 50),
    "mimo_token_pro_night": ("MiMo Token Plan Pro (Night 0.8x)", 50),
    "mimo_token_max_day": ("MiMo Token Plan Max (Day)", 100),
    "mimo_token_max_night": ("MiMo Token Plan Max (Night 0.8x)", 100),
    "kimi_moderato_cn": ("Kimi Moderato", 19),
    "kimi_allegretto_cn": ("Kimi Allegretto", 39),
    "kimi_allegro_cn": ("Kimi Allegro", 99),
    "kimi_plus_cn": ("Kimi Plus", 19),
    "kimi_pro_cn": ("Kimi Pro", 39),
    "kimi_max_cn": ("Kimi Max", 99),
    "kimi_ultra_cn": ("Kimi Ultra", 199),
}

STANDARD_MIX = CONVENTIONS["standardTokenMix"]


def blended(cached: float, inp: float, out: float) -> float:
    return STANDARD_MIX["cache"] * cached + STANDARD_MIX["input"] * inp + STANDARD_MIX["output"] * out


LOW_CACHE_MIX = CONVENTIONS["lowCacheTokenMix"]


def blended_low(cached: float, inp: float, out: float) -> float:
    # 低缓存负载（85/14.5/0.5）：用于 Step 全系与即将下架的 Gemini 3.6 Flash
    return LOW_CACHE_MIX["cache"] * cached + LOW_CACHE_MIX["input"] * inp + LOW_CACHE_MIX["output"] * out


GEMINI_MIX = CONVENTIONS["geminiTokenMix"]


def blended_gemini(cached: float, inp: float, out: float) -> float:
    # Gemini 负载（94/5.5/0.5，2026-11-27/12-05 上调）：用于 Gemini 订阅实测与共享池换算（不含按量 API、独立 90% 档 Helium 与待下架 3.6 Flash）
    return GEMINI_MIX["cache"] * cached + GEMINI_MIX["input"] * inp + GEMINI_MIX["output"] * out


GEMINI_HELIUM_MIX = CONVENTIONS["geminiHeliumTokenMix"]


def blended_gemini_helium(cached: float, inp: float, out: float) -> float:
    # Gemini Helium 独立负载（90/9.5/0.5，2026-12-19 裁定）：依据 local-samples-round7-2026-12-19.json 全量实测缓存占比 90.29%
    return (GEMINI_HELIUM_MIX["cache"] * cached
            + GEMINI_HELIUM_MIX["input"] * inp
            + GEMINI_HELIUM_MIX["output"] * out)


ANTHROPIC_MIX = CONVENTIONS["anthropicTokenMix"]
# 份额与标准档联动防漂移：Anthropic 档 = 标准档的普通输入份额改按缓存写价
assert (ANTHROPIC_MIX["cache"], ANTHROPIC_MIX["cacheWrite"], ANTHROPIC_MIX["output"]) == (
    STANDARD_MIX["cache"], STANDARD_MIX["input"], STANDARD_MIX["output"])
# Anthropic 5 分钟缓存写入价（platform.claude.com pricing；Fable 5.1 见 claude-fable51-round1-2026-09-13.json）
ANTHROPIC_CACHE_WRITE_5M = {"claude-opus-5": 6.25, "claude-sonnet-5": 2.5, "claude-fable-5": 12.5,
                          "claude-fable-5.1": 12.5, "claude-fable-5.2": 10.0, "claude-opus-5.5": 5.0,
                          "claude-sonnet-5.5": 2.5, "claude-haiku-5.5": 0.125,
                          "claude-opus-5.6": 5.0, "claude-sonnet-5.6": 2.5}


def blended_anthropic(cached: float, write: float, out: float) -> float:
    # Anthropic 档混合价：缓存读 + 缓存写(5m) + 输出（CONVENTIONS §2.4，2026-09-24 裁定）
    return ANTHROPIC_MIX["cache"] * cached + ANTHROPIC_MIX["cacheWrite"] * write + ANTHROPIC_MIX["output"] * out


def worth_usd(seg: dict, price: tuple) -> float:
    # 段 list-worth（USD）：(cached, input, output) 价目
    return (seg["cache_read"] * price[0] + seg["input"] * price[1] + seg["output"] * price[2]) / 1e6


# Grok 4.6 周池（折算口径）：(V2EX worth $71.909 + #56 worth $141.54) ÷293pp ×100 = 周 $72.85 ÷ $0.565
SUPERGROK_WEEKLY_TOKENS = round(
    (SUPERGROK_V2EX_WEEK_TOKENS * blended(*GROK_LIST) / 1e6
     + worth_usd(SUPERGROK46_ISSUE56_SEGMENT, GROK_LIST))
    / (100 + 193) * 100 / blended(*GROK_LIST) * 1e6)
# Grok 4.7 周池（折算口径）：「这次」窗 worth $36.78 ÷45.5475% = 周 $80.75 ÷ 标准档 $0.565
SUPERGROK47_WEEKLY_TOKENS = round(
    worth_usd(SUPERGROK47_ROUND2_SEGMENT, GROK_LIST) / SUPERGROK47_ROUND2_FRACTION
    / blended(*GROK_LIST) * 1e6)


def supergrok_monthly_yi(panel_usd: float, digits: int, weekly: float = SUPERGROK_WEEKLY_TOKENS) -> float:
    return round(weekly * MONTH_WEEKS / YI * panel_usd / SUPERGROK_PANEL_USD, digits)


def chatgpt_luna_monthly_yi(plan_multiplier: float = 1) -> float:
    # 段 worth $3.2185 ÷6% ×4周 = 月 $214.57 ÷ 标准档混合价 $0.0304/MTok（2026-09-30 统一折算）
    return round(
        worth_usd(CHATGPT_PLUS_LUNA_SEGMENT, GPT56_LUNA_LIST) / CHATGPT_PLUS_LUNA_USED_FRACTION
        * MONTH_WEEKS / blended(*GPT56_LUNA_LIST) * 1e6 * plan_multiplier / YI,
        2,
    )


def chatgpt_luna_raw_monthly_yi() -> float:
    # raw total 口径 75.11 亿，留作对照
    return round(
        CHATGPT_PLUS_LUNA_USED_TOKENS / CHATGPT_PLUS_LUNA_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def chatgpt_astra_monthly_yi() -> float:
    return round(
        CHATGPT_PLUS_ASTRA_USED_TOKENS / CHATGPT_PLUS_ASTRA_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def chatgpt_astra63_monthly_yi(plan_multiplier: float = 1) -> float:
    # 段 worth $19.9000 ÷16% ×4周 = 月 $497.50 ÷ 标准档混合价 $0.788/MTok（整窗口径，2026-12-27 维护者拍板）
    return round(
        worth_usd(CHATGPT_PLUS_ASTRA63_SEGMENT, GPT63_ASTRA_LIST) / CHATGPT_PLUS_ASTRA63_USED_FRACTION
        * MONTH_WEEKS / blended(*GPT63_ASTRA_LIST) * 1e6 * plan_multiplier / YI,
        2,
    )


def chatgpt_astra63_raw_monthly_yi() -> float:
    # raw total 口径 8.60 亿，留作对照
    return round(
        CHATGPT_PLUS_ASTRA63_USED_TOKENS / CHATGPT_PLUS_ASTRA63_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


GPT63_TO_GPT62_ASTRA_USAGE_RATIO = 3


def chatgpt_astra62_monthly_yi(plan_multiplier: float = 1) -> float:
    # 官方宣布 GPT-6.3 Astra 在 ChatGPT Plus/Pro 标速额度为 GPT-6.2 Astra 的 3×，
    # 且短上下文 API 标价持平（$0.40/$8/$40，标准档混合价 $0.788/MTok）；
    # 由 2026-12-27 维护者 Plus 6.3 Astra 整窗未舍入月池（$497.50 ÷ $0.788 = 6.3134 亿/月）÷3 再乘官方档位倍率反向派生。
    return round(
        worth_usd(CHATGPT_PLUS_ASTRA63_SEGMENT, GPT63_ASTRA_LIST) / CHATGPT_PLUS_ASTRA63_USED_FRACTION
        * MONTH_WEEKS / blended(*GPT63_ASTRA_LIST) * 1e6 / GPT63_TO_GPT62_ASTRA_USAGE_RATIO * plan_multiplier / YI,
        2,
    )


def chatgpt_sol6_monthly_yi() -> float:
    # 段 worth $4.8502 ÷6% ×4周 = 月 $323.34 ÷ 标准档 $0.294/MTok（2026-09-30 统一折算）
    return round(
        worth_usd(CHATGPT_PLUS_SOL6_SEGMENT, GPT6_SOL_LIST) / CHATGPT_PLUS_SOL6_USED_FRACTION
        * MONTH_WEEKS / blended(*GPT6_SOL_LIST) * 1e6 / YI,
        2,
    )


def chatgpt_sol6_raw_monthly_yi() -> float:
    # raw total 口径 10.48 亿，留作对照
    return round(
        CHATGPT_PLUS_SOL6_USED_TOKENS / CHATGPT_PLUS_SOL6_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def chatgpt_luna6_monthly_yi() -> float:
    # 段 worth $2.0293 ÷6% ×4周 = 月 $135.28 ÷ 标准档 $0.0147/MTok（2026-09-30 统一折算）
    return round(
        worth_usd(CHATGPT_PLUS_LUNA6_SEGMENT, GPT6_LUNA_LIST) / CHATGPT_PLUS_LUNA6_USED_FRACTION
        * MONTH_WEEKS / blended(*GPT6_LUNA_LIST) * 1e6 / YI,
        2,
    )


def chatgpt_luna6_raw_monthly_yi() -> float:
    # raw total 口径 91.77 亿，留作对照
    return round(
        CHATGPT_PLUS_LUNA6_USED_TOKENS / CHATGPT_PLUS_LUNA6_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


# 两条标准负载周读数等权。旧 31pp / 8.70 亿不入权。
# 整周按 67% used 外推的 2.151 亿 / $38.47 已丢弃，不是输入。
# 标准负载亿数是已经给出的周池，不再除以 $0.197。
CHATGPT_PLUS_SOL61_NEW_WEEKS = (
    {"standard_load_yi": 4.08, "api_usd": 73.17},  # 日志 6 点，65%→71%
    {"standard_load_yi": 3.50, "api_usd": 62.71},  # 7 点下降
)


def chatgpt_sol61_weekly_standard_load_yi() -> float:
    vals = [w["standard_load_yi"] for w in CHATGPT_PLUS_SOL61_NEW_WEEKS]
    return round(sum(vals) / len(vals), 2)


def chatgpt_sol61_weekly_api_usd() -> float:
    vals = [w["api_usd"] for w in CHATGPT_PLUS_SOL61_NEW_WEEKS]
    return round(sum(vals) / len(vals), 2)


def chatgpt_sol61_monthly_yi() -> float:
    # 周标准负载中点 × 4 周
    return round(chatgpt_sol61_weekly_standard_load_yi() * MONTH_WEEKS, 2)


assert chatgpt_sol61_weekly_standard_load_yi() == 3.79
assert chatgpt_sol61_weekly_api_usd() == 67.94
assert chatgpt_sol61_monthly_yi() == 15.16


def chatgpt_sol61_raw_monthly_yi() -> float:
    # raw total 口径 7.17 亿（整段 55,532,850÷31%×4周），留作对照
    return round(
        CHATGPT_PLUS_SOL61_USED_TOKENS / CHATGPT_PLUS_SOL61_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_max_astra_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ÷ 段占比 ×4周），入库后留作对照
    return round(
        DEVIN_MAX_ASTRA_USED_TOKENS / DEVIN_MAX_ASTRA_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_max_astra_segment_worth_usd() -> float:
    # 段 list-worth：OpenAI 无缓存写费，cache_create 按普通输入 $10 计
    s = DEVIN_MAX_ASTRA_SEGMENT
    return (s["cache_read"] * 1.0 + (s["cache_create"] + s["input"]) * 10.0 + s["output"] * 50.0) / 1e6


def devin_max_astra_monthly_yi() -> float:
    # 段 worth ÷87% ×4周 ÷ 标准负载混合价 $1.47/MTok（2026-09-24 裁定）
    return round(
        devin_max_astra_segment_worth_usd() / DEVIN_MAX_ASTRA_USED_FRACTION
        * MONTH_WEEKS / blended(1.0, 10.0, 50.0) / 100,
        2,
    )


def devin_max_opus55_raw_monthly_yi() -> float:
    return round(
        DEVIN_MAX_OPUS55_USED_TOKENS / DEVIN_MAX_OPUS55_USED_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_max_opus55_segment_worth_usd() -> float:
    # 段 list-worth：cache_create 按 Opus 5.5 的 5 分钟缓存写价 $5/MTok
    s = DEVIN_MAX_OPUS55_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_create"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def devin_max_opus55_monthly_yi() -> float:
    # 段 worth ÷48% ×4周 ÷ Anthropic 档混合价 $0.419/MTok（2026-09-24 裁定）
    return round(
        devin_max_opus55_segment_worth_usd() / DEVIN_MAX_OPUS55_USED_FRACTION
        * MONTH_WEEKS / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


def devin_pro_sonnet55_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ÷ 段占比 ×4周），入库后留作对照
    return round(
        DEVIN_PRO_SONNET55_USED_TOKENS / DEVIN_PRO_SONNET55_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_pro_sonnet55_segment_worth_usd(input_price: float | None = None) -> float:
    # 段 list-worth：CLI 不单列 cache_create，非缓存输入默认按 5 分钟缓存写价 $2.5 计（Anthropic 档口径）
    s = DEVIN_PRO_SONNET55_SEGMENT
    inp = ANTHROPIC_CACHE_WRITE_5M["claude-sonnet-5.5"] if input_price is None else input_price
    return (s["cache_read"] * SONNET55_LIST[0] + s["input"] * inp + s["output"] * SONNET55_LIST[2]) / 1e6


def devin_pro_sonnet55_monthly_yi(input_price: float | None = None) -> float:
    # 段 worth ÷6% ×4周 ÷ Anthropic 档混合价 $0.2095/MTok（同 devin_max×opus-5.5 口径）
    return round(
        devin_pro_sonnet55_segment_worth_usd(input_price) / DEVIN_PRO_SONNET55_WEEKLY_FRACTION
        * MONTH_WEEKS / blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-sonnet-5.5"], SONNET55_LIST[2]) / 100,
        2,
    )


def devin_pro_haiku55_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ÷ 段占比 ×4周），入库后留作对照
    return round(
        DEVIN_PRO_HAIKU55_USED_TOKENS / DEVIN_PRO_HAIKU55_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_pro_haiku55_segment_worth_usd() -> float:
    # 段 list-worth：≤100K 档 (cached, 写5m, 出)；非缓存输入按 Anthropic 档 5 分钟写价计。
    # >100K 档为统一 5×，对 segment worth 与混合价同比相消，不影响 token 结果。
    s = DEVIN_PRO_HAIKU55_SEGMENT
    return (s["cache_read"] * HAIKU55_LE100K[0] + s["input"] * HAIKU55_LE100K[1]
            + s["output"] * HAIKU55_LE100K[2]) / 1e6


def devin_pro_haiku55_monthly_yi() -> float:
    # 段 worth ÷2% ×4周 ÷ Anthropic 档混合价 $0.015325/MTok
    return round(
        devin_pro_haiku55_segment_worth_usd() / DEVIN_PRO_HAIKU55_WEEKLY_FRACTION
        * MONTH_WEEKS / blended_anthropic(*HAIKU55_LE100K) / 100,
        2,
    )


def devin_pro_muse_raw_monthly_yi() -> float:
    # Muse Wonder 无已采用标价，未折算：raw token ÷ 周占比 ×4周（workload=measured）
    return round(
        DEVIN_PRO_MUSE_USED_TOKENS / DEVIN_PRO_MUSE_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_pro_fable51_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ÷ 段占比 ×4周），入库后留作对照
    return round(
        DEVIN_PRO_FABLE51_USED_TOKENS / DEVIN_PRO_FABLE51_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_pro_fable51_segment_worth_usd() -> float:
    # 段 list-worth：cached $0.25 / 写5m $12.5 / 出 $50，非缓存输入按 Anthropic 档 5 分钟写价计
    s = DEVIN_PRO_FABLE51_SEGMENT
    return (s["cache_read"] * FABLE51_LIST[0] + s["input"] * ANTHROPIC_CACHE_WRITE_5M["claude-fable-5.1"]
            + s["output"] * FABLE51_LIST[2]) / 1e6


def devin_pro_fable51_monthly_yi() -> float:
    # 段 worth ÷13% ×4周 ÷ Anthropic 档混合价 $0.805/MTok
    return round(
        devin_pro_fable51_segment_worth_usd() / DEVIN_PRO_FABLE51_WEEKLY_FRACTION
        * MONTH_WEEKS / blended_anthropic(FABLE51_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-fable-5.1"], FABLE51_LIST[2]) / 100,
        2,
    )


def devin_pro_opus55_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ÷ 段占比 ×4周），入库后留作对照
    return round(
        DEVIN_PRO_OPUS55_USED_TOKENS / DEVIN_PRO_OPUS55_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_pro_opus55_segment_worth_usd() -> float:
    # 段 list-worth：cache $0.2 / 写5m $5 / 出 $20，非缓存输入按 Anthropic 档 5 分钟写价计
    s = DEVIN_PRO_OPUS55_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["input"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["output"] * OPUS55_LIST[2]) / 1e6


def devin_pro_opus55_monthly_yi() -> float:
    # 段 worth ÷28% ×4周 ÷ Anthropic 档混合价 $0.419/MTok
    return round(
        devin_pro_opus55_segment_worth_usd() / DEVIN_PRO_OPUS55_WEEKLY_FRACTION
        * MONTH_WEEKS / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


def devin_pro_neon_raw_monthly_yi() -> float:
    return round(
        DEVIN_PRO_NEON_USED_TOKENS / DEVIN_PRO_NEON_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def devin_pro_neon_segment_worth_usd() -> float:
    return (worth_usd(DEVIN_PRO_NEON_1_SEGMENT, GEMINI_NEON_LIST)
            + worth_usd(DEVIN_PRO_NEON_2_SEGMENT, GEMINI_NEON_LIST))


def _devin_pro_neon_monthly_yi_raw() -> float:
    # 两段 worth 合计 ÷39pp ×4周 ÷ Gemini 94% 负载档混合价 $0.381/MTok（未舍入原值，防灵敏度区间双重舍入）
    return (devin_pro_neon_segment_worth_usd() / DEVIN_PRO_NEON_WEEKLY_FRACTION
            * MONTH_WEEKS / blended_gemini(*GEMINI_NEON_LIST) / 100)


def devin_pro_neon_monthly_yi() -> float:
    return round(_devin_pro_neon_monthly_yi_raw(), 2)


assert devin_pro_neon_monthly_yi() == 2.02


def droid_max_opus55_raw_monthly_yi() -> float:
    return round(
        DROID_MAX_OPUS55_USED_TOKENS / DROID_MAX_OPUS55_USED_FRACTION
        * DROID_MONTH_WEEKS / YI,
        2,
    )


def droid_max_opus55_segment_worth_usd() -> float:
    # 段 list-worth：cache_create 按 Opus 5.5 的 5 分钟缓存写价 $5/MTok，thinking 不计
    s = DROID_MAX_OPUS55_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_create"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def droid_max_opus55_monthly_yi() -> float:
    # 段 worth ÷8% ×2（月＝2×周）÷ Anthropic 档混合价 $0.419/MTok
    return round(
        droid_max_opus55_segment_worth_usd() / DROID_MAX_OPUS55_USED_FRACTION
        * DROID_MONTH_WEEKS / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


def cursor_ultra_opus55_segment_worth_usd() -> float:
    # 段 list-worth：cache_create 按 Opus 5.5 的 5 分钟缓存写价 $5/MTok（CSV 未标缓存有效期，1h $8 为敏感性）
    s = CURSOR_ULTRA_OPUS55_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_create"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def cursor_ultra_opus55_monthly_yi() -> float:
    # 段 worth＝账期 Other Models 全部用量（≈月池）÷ Anthropic 档混合价 $0.419/MTok
    return round(
        cursor_ultra_opus55_segment_worth_usd()
        / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


def droid_pro_opus55_monthly_yi() -> float:
    # 帖主周 list-worth $45 ×2（月＝2×周）÷ Anthropic 档混合价 $0.419/MTok
    return round(
        DROID_PRO_OPUS55_COMMUNITY_WORTH_USD["week"] * DROID_MONTH_WEEKS
        / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


def google_ai_pro_monthly_yi() -> float:
    # 两样本 worth 按百分点合并（B $11.8626 + #54 $204.915）÷175.65pp → 周 worth ×4周
    #   ÷ Gemini 94% 负载档混合价 $0.1305/MTok（2026-11-24 由低缓存 85% 档 $0.19125 迁入 90% 档 $0.1575，2026-11-27/12-05 上调至 94% 档）
    weekly_worth = (worth_usd(GOOGLE_PRO_B_SEGMENT, GEMINI_FLASH_LIST)
                    + worth_usd(GOOGLE_PRO_ISSUE54_SEGMENT, GEMINI_FLASH_LIST)) / (
                        GOOGLE_PRO_B_WEEKLY_FRACTION * 100 + GOOGLE_PRO_ISSUE54_WEEKLY_PP) * 100
    return round(
        weekly_worth * MONTH_WEEKS / blended_gemini(*GEMINI_FLASH_LIST) * 1e6 / YI,
        2,
    )


def google_ai_pro_raw_monthly_yi() -> float:
    # raw 合计口径 20.70 亿，留作对照
    return round(
        (GOOGLE_PRO_B_TOTAL_TOKENS + GOOGLE_PRO_ISSUE54_TOKENS)
        / (GOOGLE_PRO_B_WEEKLY_FRACTION * 100 + GOOGLE_PRO_ISSUE54_WEEKLY_PP)
        * 100 * MONTH_WEEKS / YI,
        2,
    )


def google_ai_pro_36_monthly_yi() -> float:
    # issue #55 段 worth $25.824 ÷21.70pp → 周 worth ×4周 ÷ 低缓存档 $0.19125/MTok（3.6 Flash 即将下架，维持低缓存档不迁入 Gemini 负载档）
    return round(
        worth_usd(GOOGLE_PRO_ISSUE55_SEGMENT, GEMINI_FLASH_LIST) / GOOGLE_PRO_ISSUE55_WEEKLY_PP
        * 100 * MONTH_WEEKS / blended_low(*GEMINI_FLASH_LIST) * 1e6 / YI,
        2,
    )


def google_ai_pro_argon_monthly_yi() -> float:
    # Argon 段 worth $1.0645 ÷15.1pp → 周 worth $7.05 ×4周 ÷ Gemini 94% 负载档 $0.254/MTok（2026-11-24 迁入 90% 档 $0.33，2026-11-27/12-05 上调至 94% 档）
    return round(
        worth_usd(GOOGLE_PRO_ARGON_SEGMENT, GEMINI_ARGON_LIST) / GOOGLE_PRO_ARGON_WEEKLY_PP
        * 100 * MONTH_WEEKS / blended_gemini(*GEMINI_ARGON_LIST) * 1e6 / YI,
        2,
    )


def google_ai_pro_neon_r2_worth_usd() -> float:
    return worth_usd(GOOGLE_PRO_NEON_R2_SEGMENT, GEMINI_NEON_LIST)


def google_ai_pro_neon_issue279_worth_usd() -> float:
    return worth_usd(GOOGLE_PRO_NEON_ISSUE279_SEGMENT, GEMINI_NEON_LIST)


def google_ai_pro_neon_worth_usd() -> float:
    return google_ai_pro_neon_r2_worth_usd() + google_ai_pro_neon_issue279_worth_usd()


def google_ai_pro_neon_weekly_worth_usd() -> float:
    # 两段合池 worth $95.802838 ÷109pp → $87.89251/周。
    return google_ai_pro_neon_worth_usd() / GOOGLE_PRO_NEON_WEEKLY_PP * 100


def google_ai_pro_neon_weekly_tokens() -> int:
    # 未舍入周美元 ÷ Gemini 94% 负载混合价 $0.381/MTok，四舍五入（≈230,689,007 token；×4 = 9.228 亿 → 9.23 亿）。
    return round(google_ai_pro_neon_weekly_worth_usd() / blended_gemini(*GEMINI_NEON_LIST) * 1e6)


def google_ai_pro_neon_monthly_yi() -> float:
    # 未舍入周 worth ×4周 ÷ Gemini 94% 负载档 $0.381/MTok（#248 37pp + #279 72pp 合池 109pp → 9.23 亿）。
    return round(
        google_ai_pro_neon_weekly_worth_usd() * MONTH_WEEKS
        / blended_gemini(*GEMINI_NEON_LIST) * 1e6 / YI,
        2,
    )


def google_ai_pro_neon_raw_week_tokens() -> int:
    return round(GOOGLE_PRO_NEON_RAW_TOKENS / GOOGLE_PRO_NEON_WEEKLY_PP * 100)


def google_ai_ultra_5x_neon_worth_usd() -> float:
    return (
        worth_usd(GOOGLE_ULTRA5X_R8_B_W1_NEON_SEGMENT, GEMINI_NEON_LIST)
        + worth_usd(GOOGLE_ULTRA5X_R8_A_W1_NEON_SEGMENT, GEMINI_NEON_LIST)
        + worth_usd(GOOGLE_ULTRA5X_R8_B_W2_NEON_SEGMENT, GEMINI_NEON_LIST)
        + worth_usd(GOOGLE_ULTRA5X_R8_B_W2_HELIUM_SEGMENT, GEMINI_HELIUM_LIST)
        + worth_usd(GOOGLE_ULTRA5X_R8_A_W2_NEON_SEGMENT, GEMINI_NEON_LIST)
        + worth_usd(GOOGLE_ULTRA5X_R8_A_W2_HELIUM_SEGMENT, GEMINI_HELIUM_LIST)
        + worth_usd(GOOGLE_ULTRA5X_R8_A_W2_HYDROGEN_SEGMENT, GEMINI_HYDROGEN_LIST)
    )


def google_ai_ultra_5x_neon_weekly_worth_usd() -> float:
    # 2026-12-05 换池后四段合池 worth $1,999.229702 ÷352.392972pp → $567.32962/周。
    return google_ai_ultra_5x_neon_worth_usd() / GOOGLE_ULTRA5X_NEON_WEEKLY_PP * 100


def google_ai_ultra_5x_neon_weekly_tokens() -> int:
    return round(google_ai_ultra_5x_neon_weekly_worth_usd() / blended_gemini(*GEMINI_NEON_LIST) * 1e6)


def google_ai_ultra_5x_neon_monthly_tokens() -> int:
    return round(google_ai_ultra_5x_neon_weekly_worth_usd() * MONTH_WEEKS / blended_gemini(*GEMINI_NEON_LIST) * 1e6)


def google_ai_ultra_5x_neon_monthly_yi() -> float:
    # 未舍入周 worth ×4周 ÷ Gemini 94% 负载档 $0.381/MTok → 59.562 亿 → 59.56 亿。
    return round(
        google_ai_ultra_5x_neon_weekly_worth_usd() * MONTH_WEEKS
        / blended_gemini(*GEMINI_NEON_LIST) * 1e6 / YI,
        2,
    )


def google_ai_ultra_5x_neon_raw_week_tokens() -> int:
    return round(GOOGLE_ULTRA5X_NEON_RAW_TOKENS / GOOGLE_ULTRA5X_NEON_WEEKLY_PP * 100)


def google_ai_ultra_20x_neon_worth_usd() -> float:
    return (
        worth_usd(GOOGLE_ULTRA20X_R8_W1_NEON_SEGMENT, GEMINI_NEON_LIST)
        + worth_usd(GOOGLE_ULTRA20X_R8_W1_HYDROGEN_SEGMENT, GEMINI_HYDROGEN_LIST)
        + worth_usd(GOOGLE_ULTRA20X_R8_W1_CARBON_SEGMENT, GEMINI_CARBON_REG_LIST)
        + worth_usd(GOOGLE_ULTRA20X_R8_W2_NEON_SEGMENT, GEMINI_NEON_LIST)
        + worth_usd(GOOGLE_ULTRA20X_R8_W2_HELIUM_SEGMENT, GEMINI_HELIUM_LIST)
        + worth_usd(GOOGLE_ULTRA20X_R8_W2_HYDROGEN_SEGMENT, GEMINI_HYDROGEN_LIST)
        + worth_usd(GOOGLE_ULTRA20X_R8_W2_FLASH_LITE_SEGMENT, GEMINI_35_FLASH_LITE_LIST)
    )


def google_ai_ultra_20x_neon_weekly_worth_usd() -> float:
    # 2026-12-05 换池后两整周合池 worth $4,571.065034 ÷200pp → $2,285.53252/周（4.03× Ultra 5x）。
    return google_ai_ultra_20x_neon_worth_usd() / GOOGLE_ULTRA20X_NEON_WEEKLY_PP * 100


def google_ai_ultra_20x_neon_weekly_tokens() -> int:
    return round(google_ai_ultra_20x_neon_weekly_worth_usd() / blended_gemini(*GEMINI_NEON_LIST) * 1e6)


def google_ai_ultra_20x_neon_monthly_tokens() -> int:
    return round(google_ai_ultra_20x_neon_weekly_worth_usd() * MONTH_WEEKS / blended_gemini(*GEMINI_NEON_LIST) * 1e6)


def google_ai_ultra_20x_neon_monthly_yi() -> float:
    # 未舍入周 worth ×4周 ÷ Gemini 94% 负载档 $0.381/MTok → 239.951 亿 → 239.95 亿。
    return round(
        google_ai_ultra_20x_neon_weekly_worth_usd() * MONTH_WEEKS
        / blended_gemini(*GEMINI_NEON_LIST) * 1e6 / YI,
        2,
    )


def google_ai_ultra_20x_neon_raw_week_tokens() -> int:
    return round(GOOGLE_ULTRA20X_NEON_RAW_TOKENS / GOOGLE_ULTRA20X_NEON_WEEKLY_PP * 100)


# Gemini 4 Helium 派生值：同池 1:2 官方标价（round7 Ultra 5x Sample C + round8 Ultra 5x/20x 同步 25m 精确增量验证），独立 90% 负载档 $0.2475/MTok。


def google_ai_pro_helium_weekly_tokens() -> int:
    return round(google_ai_pro_neon_weekly_worth_usd() / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6)


def google_ai_pro_helium_monthly_tokens() -> int:
    return round(google_ai_pro_neon_weekly_worth_usd() * MONTH_WEEKS / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6)


def google_ai_pro_helium_monthly_yi() -> float:
    return round(
        google_ai_pro_neon_weekly_worth_usd() * MONTH_WEEKS
        / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6 / YI,
        2,
    )


def google_ai_ultra_5x_helium_weekly_tokens() -> int:
    return round(google_ai_ultra_5x_neon_weekly_worth_usd() / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6)


def google_ai_ultra_5x_helium_monthly_tokens() -> int:
    return round(google_ai_ultra_5x_neon_weekly_worth_usd() * MONTH_WEEKS / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6)


def google_ai_ultra_5x_helium_monthly_yi() -> float:
    return round(
        google_ai_ultra_5x_neon_weekly_worth_usd() * MONTH_WEEKS
        / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6 / YI,
        2,
    )


def google_ai_ultra_20x_helium_weekly_tokens() -> int:
    return round(google_ai_ultra_20x_neon_weekly_worth_usd() / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6)


def google_ai_ultra_20x_helium_monthly_tokens() -> int:
    return round(google_ai_ultra_20x_neon_weekly_worth_usd() * MONTH_WEEKS / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6)


def google_ai_ultra_20x_helium_monthly_yi() -> float:
    return round(
        google_ai_ultra_20x_neon_weekly_worth_usd() * MONTH_WEEKS
        / blended_gemini_helium(*GEMINI_HELIUM_LIST) * 1e6 / YI,
        2,
    )


def devin_max_pool_monthly_yi(blend_usd_per_mtok: float) -> float:
    # Devin Max $200/周 × 4 周 = $800/月 ÷ 各模型所属负载档混合价，round(..., 2) 存亿。
    return round(DEVIN_MAX_WEEKLY_USD * MONTH_WEEKS / blend_usd_per_mtok * 1e6 / YI, 2)


def devin_max_carbon_weekly_tokens() -> int:
    # 200 / $0.254 × 1e6，四舍五入。未舍入商约 787,401,574.80。
    return round(DEVIN_MAX_CARBON_WEEKLY_USD / blended_gemini(*GEMINI_CARBON_LIST) * 1e6)


def devin_max_carbon_monthly_tokens() -> int:
    # 未舍入的周美元 ×4 再取最近整数。
    return round(DEVIN_MAX_CARBON_WEEKLY_USD / blended_gemini(*GEMINI_CARBON_LIST) * 1e6 * MONTH_WEEKS)


def devin_max_carbon_monthly_yi() -> float:
    # 未舍入月 token / 1e8，round(..., 2)。31.4960… → 31.50。
    return devin_max_pool_monthly_yi(blended_gemini(*GEMINI_CARBON_LIST))


assert round(blended_gemini(*GEMINI_FLASH_LIST), 6) == 0.1305
assert round(blended_gemini(*GEMINI_CARBON_LIST), 6) == 0.254
assert round(blended_gemini(*GEMINI_NEON_LIST), 6) == 0.381
assert round(blended_gemini_helium(*GEMINI_HELIUM_LIST), 6) == 0.2475
assert google_ai_pro_monthly_yi() == 37.83
assert google_ai_pro_36_monthly_yi() == 24.89
assert google_ai_pro_argon_monthly_yi() == 1.11
assert google_ai_pro_neon_monthly_yi() == 9.23
assert google_ai_ultra_5x_neon_monthly_yi() == 59.56
assert google_ai_ultra_20x_neon_monthly_yi() == 239.95
assert google_ai_pro_helium_monthly_yi() == 14.2
assert google_ai_ultra_5x_helium_monthly_yi() == 91.69
assert google_ai_ultra_20x_helium_monthly_yi() == 369.38
assert devin_max_carbon_weekly_tokens() == 787_401_575
assert devin_max_carbon_monthly_tokens() == 3_149_606_299
assert devin_max_carbon_monthly_yi() == 31.5
assert round(devin_max_carbon_weekly_tokens() / YI, 2) == 7.87
assert round(devin_max_carbon_monthly_tokens() / YI, 3) == 31.496
assert devin_max_pool_monthly_yi(blended(*GPT6_ASTRA_LIST)) == 5.44
assert devin_max_pool_monthly_yi(blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2])) == 19.09
assert devin_max_pool_monthly_yi(blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-sonnet-5.5"], SONNET55_LIST[2])) == 38.19
assert devin_max_pool_monthly_yi(blended_gemini(*GEMINI_NEON_LIST)) == 21.0
assert devin_max_pool_monthly_yi(blended(*GPT61_SOL_LIST)) == 40.61


def kimi_199_monthly_yi() -> float:
    # 2026-10-27 换基：Allegretto(赠送)账号 k3.1-pro 单日 37.36M ÷ 控制台月总1.92% 直推月池；
    # 同窗 7天9.61% 得周池3.89亿，月/周=5.005 与月池=周池×5 吻合（kimi-allegretto-quota-round2-2026-10-27.json）
    return round(
        KIMI_199_USED_TOKENS / KIMI_199_MONTHLY_FRACTION / YI,
        2,
    )


def kimi_699_monthly_yi() -> float:
    # issue #182：段 list-worth ÷99% ×5 周（Kimi 月池=周池×5）÷ 标准负载混合价；
    #   k3.1-pro 与 k3 三段价成 1.5× 比例，两套价目折算结果相同
    seg = KIMI_699_SEGMENT
    worth = (seg["cache_read"] * KIMI_K31_PRO_LIST[0] + seg["input"] * KIMI_K31_PRO_LIST[1]
             + seg["output"] * KIMI_K31_PRO_LIST[2]) / 1e6
    return round(worth / KIMI_699_WEEKLY_FRACTION * KIMI_MONTHLY_TO_WEEKLY
                 / blended(*KIMI_K31_PRO_LIST) / 100, 2)


def kimi_k27_199_monthly_yi() -> float:
    return round(
        KIMI_K27_199_USED_TOKENS
        / KIMI_K27_199_MONTHLY_USED_FRACTION / YI,
        2,
    )


# Kimi Allegretto (旧版 ¥199 v1) 社区受控正交探针 + LP 拟合系数（每百万 token 消耗 5h 窗比例；
#   月池 = 5 个 5h 窗/周 × 5 周/月 = 25 个 5h 窗；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json）
KIMI_ALLEGRETTO_5H_PER_MONTH = 25
KIMI_ALLEGRETTO_COEF = {
    "kimi-k3.1-pro": (0.001407, 0.281, 2.247),           # (cache_read, input, output)
    "kimi-k3.1-pro-highspeed": (0.002814, 0.562, 4.494), # 精确 2× k3.1-pro
    "kimi-k2.8": (0.001, 0.20, 2.0),                     # kimi-for-coding（K2.8 Preview）原价系数
}


def kimi_allegretto_probe_monthly_yi(model: str) -> float:
    return round(KIMI_ALLEGRETTO_5H_PER_MONTH / blended(*KIMI_ALLEGRETTO_COEF[model]) / 100, 2)


assert kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") == 12.74
assert kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro-highspeed") == 6.37
assert kimi_allegretto_probe_monthly_yi("kimi-k2.8") == 15.65


# Kimi K3.2 Flash（2026-12-22 发布；同期 Kimi 窗口调整：5h 窗翻倍至月池 8%、即月池 = 12.5 个 5h 窗，7 天限额取消）：
#   - Allegretto (v1 ¥199)：2 日 26 次受控探针拟合 5h 窗系数 (0.0008, 0.04, 0.16)（严格匹配官方标价 1:1/50:4），
#     等效 $93.75/月（¥625/月）；kimi-allegretto-k32-flash-round1-2026-12-23.json
#   - Allegro (v1 ¥699)：K01 7 段干净月池 105.41pp 得 $224.70/月（wCV=0.88%），reset 后 84.22pp 得 $225.01/月（¥1,500.06/月，
#     wCV=0.55%），取整 $225/月（¥1,500/月），精确 2.40× Allegretto（非 k3.1-pro 的 3.00×）；kimi-allegro-k32-flash-round1-2026-12-27.json
KIMI_ALLEGRETTO_5H_PER_MONTH_DEC2026 = 12.5
KIMI_ALLEGRETTO_K32_FLASH_COEF = (0.0008, 0.04, 0.16)  # (cache_read, input, output)
KIMI_K32_FLASH_LIST = (0.006, 0.30, 1.20)              # USD/MTok: (cache_read, input, output)
KIMI_ALLEGRO_K32_FLASH_MONTHLY_USD = 225.0


def kimi_allegretto_k32_flash_monthly_yi() -> float:
    return round(KIMI_ALLEGRETTO_5H_PER_MONTH_DEC2026 / blended(*KIMI_ALLEGRETTO_K32_FLASH_COEF) / 100, 2)


def kimi_allegro_k32_flash_monthly_yi() -> float:
    return round(KIMI_ALLEGRO_K32_FLASH_MONTHLY_USD / blended(*KIMI_K32_FLASH_LIST) / 100, 2)


assert kimi_allegretto_k32_flash_monthly_yi() == 48.52
assert kimi_allegro_k32_flash_monthly_yi() == 116.46


def claude_pro_opus5_panel_monthly_yi() -> float:
    # 旧 @shownotover 面板口径（18.78），仅作对照
    return round(
        CLAUDE_PRO_SESSION_TOKENS / CLAUDE_PRO_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def claude_pro_opus5_monthly_yi() -> float:
    # 段 worth $733.93 ÷148pp = 每 1% $4.96 → 周 worth ×4周 ÷ Anthropic 档混合价 $0.76625/MTok
    #   （2026-09-30 裁定带分项实测统一折算，替换 raw total 口径 27.62）
    return round(
        CLAUDE_PRO_OPUS5_ISSUE53_WORTH_USD / CLAUDE_PRO_OPUS5_ISSUE53_WEEKLY_PP * 100
        * MONTH_WEEKS
        / blended_anthropic(0.5, ANTHROPIC_CACHE_WRITE_5M["claude-opus-5"], 25.0) / 100,
        2,
    )


def claude_pro_opus5_raw_monthly_yi() -> float:
    # issue #53 raw total 口径 27.62 亿（1,022.02M÷148pp×100×4周），留作对照
    return round(
        CLAUDE_PRO_OPUS5_ISSUE53_TOKENS / CLAUDE_PRO_OPUS5_ISSUE53_WEEKLY_PP * 100
        * MONTH_WEEKS / YI,
        2,
    )


# Opus 5.5 × Pro —— round10 Reddit 满窗样本（2026-09-25 裁定按标价折 worth 再按 Anthropic 档负载换算）：
#   r/ClaudeCode 帖 Pro $20 打满 5h 窗 = 151,193,723 raw（读149.82M/写1.13M/入458/出242k）＝周额度 13.333%（周池=7.5窗）
CLAUDE_PRO_OPUS55_SEGMENT = {"cache_read": 149_816_660, "cache_write": 1_134_356, "input": 458, "output": 242_249}
CLAUDE_PRO_OPUS55_5H_TOKENS = 151_193_723
CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION = 0.13333
assert sum(CLAUDE_PRO_OPUS55_SEGMENT.values()) == CLAUDE_PRO_OPUS55_5H_TOKENS
# issue #52（NTRYourWaifu，2026-09-29 裁定并入）：两个 Pro 账号每 5 分钟轮询 /api/oauth/usage
#   seven_day %、按 message.id 去重、只计 Opus 5.5 ≥95% 区段 —— 1,396.81M raw = 周 +183 个百分点，
#   标价 worth $587.52（读 $0.2 / 1h 写 $8 / 5m 写 $5 / 入 $4 / 出 $20）
CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD = 587.52
CLAUDE_PRO_OPUS55_ISSUE52_WEEKLY_PP = 183.0
# 维护者本机 TokenView 满 5h 窗（issue #206，2026-11-07 22:22–23:38 PT，508 次）。
# 面板整数读数是周额度 13%；本轮周份额取 12.5%。写入实际是 1h，worth 仍按 5 分钟写价 $5
# （与 Reddit 段、ANTHROPIC_CACHE_WRITE_5M 同一档），不改按 1h $8。
CLAUDE_PRO_OPUS55_MAINTAINER_SEGMENT = {"cache_read": 133_100_000, "cache_write": 924_800, "input": 0, "output": 359_000}
CLAUDE_PRO_OPUS55_MAINTAINER_WEEKLY_PP = 12.5


def claude_pro_opus55_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ÷ 周占比 ×4周），入库后留作对照
    return round(
        CLAUDE_PRO_OPUS55_5H_TOKENS / CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION
        * MONTH_WEEKS / YI,
        2,
    )


def claude_pro_opus55_segment_worth_usd() -> float:
    # 段 list-worth：cache_write 按 Opus 5.5 的 5 分钟缓存写价 $5/MTok
    s = CLAUDE_PRO_OPUS55_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_write"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def claude_pro_opus55_maintainer_worth_usd(write_price: float | None = None) -> float:
    # 维护者 5h 窗 list-worth。默认写价 $5；1h $8 只作不采用的敏感性。
    s = CLAUDE_PRO_OPUS55_MAINTAINER_SEGMENT
    write = ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"] if write_price is None else write_price
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_write"] * write
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def claude_pro_opus55_monthly_yi() -> float:
    # （Reddit 段 + #52 + 维护者 5h 窗）按周百分点合并 → ×100 ×4周 ÷ Anthropic 档 $0.419/MTok。
    # 维护者窗单独（29.35 亿）不替换前两源。Max 20x 的 Pro 腿仍只用前两源。
    worth_per_pp = (
        claude_pro_opus55_segment_worth_usd() + CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD
        + claude_pro_opus55_maintainer_worth_usd()
    ) / (
        CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION * 100 + CLAUDE_PRO_OPUS55_ISSUE52_WEEKLY_PP
        + CLAUDE_PRO_OPUS55_MAINTAINER_WEEKLY_PP)
    return round(
        worth_per_pp * 100 * MONTH_WEEKS
        / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


# Sonnet 5.5 × Pro —— 维护者本机 Claude Desktop（100% Claude Code）2026-12-06 19:09–12-08 00:26 PT 实测：
#   plan-usage-history.json 12-06 19:09 周进度 9% → 12-08 01:36 截图周进度 31%（+22pp），
#   930 次调用（929 次 Sonnet 5.5 + 1 次 Opus 5.5 占 $0.215338 / 0.50%），写入全为 1h TTL（$4/MTok）。
#   同周前半段（12-06 06:17–19:09，+9pp，271 次 Opus 5.5 + 1 次 Sonnet 5.5）反推周池 $299.68 与 adopted 一致；
#   当前 5h 窗（12-07 23:50–12-08 00:26，10pp，55 次纯 Sonnet 5.5）反推 $24.76/5h 独立交叉印证。
CLAUDE_PRO_SONNET55_SEGMENT = {"cache_read": 202_249_114, "cache_write": 3_315_176, "input": 1_908, "output": 1_038_366}
CLAUDE_PRO_SONNET55_OPUS_EXTRA_SEGMENT = {"cache_read": 37_548, "cache_write": 25_730, "input": 2, "output": 99}
CLAUDE_PRO_SONNET55_WEEKLY_PP = 22.0
CLAUDE_SONNET55_CACHE_WRITE_1H = 4.0


def claude_pro_sonnet55_segment_worth_usd(write_price: float = CLAUDE_SONNET55_CACHE_WRITE_1H, include_opus: bool = True) -> float:
    s = CLAUDE_PRO_SONNET55_SEGMENT
    w = (s["cache_read"] * SONNET55_LIST[0] + s["cache_write"] * write_price
         + s["input"] * SONNET55_LIST[1] + s["output"] * SONNET55_LIST[2]) / 1e6
    if include_opus:
        o = CLAUDE_PRO_SONNET55_OPUS_EXTRA_SEGMENT
        ow = CLAUDE_OPUS55_CACHE_WRITE_1H if write_price == CLAUDE_SONNET55_CACHE_WRITE_1H else ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
        w += (o["cache_read"] * OPUS55_LIST[0] + o["cache_write"] * ow
              + o["input"] * OPUS55_LIST[1] + o["output"] * OPUS55_LIST[2]) / 1e6
    return w


def claude_pro_sonnet55_monthly_yi(pp: float = CLAUDE_PRO_SONNET55_WEEKLY_PP,
                                   write_price: float = CLAUDE_SONNET55_CACHE_WRITE_1H,
                                   include_opus: bool = True) -> float:
    # 段 worth ÷ 22pp × 100 × 4周 ÷ Anthropic 档混合价 $0.2095/MTok
    return round(
        claude_pro_sonnet55_segment_worth_usd(write_price, include_opus) / pp * 100
        * MONTH_WEEKS / blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-sonnet-5.5"], SONNET55_LIST[2]) / 100,
        2,
    )


def claude_pro_sonnet55_raw_monthly_yi() -> float:
    tot = sum(CLAUDE_PRO_SONNET55_SEGMENT.values()) + sum(CLAUDE_PRO_SONNET55_OPUS_EXTRA_SEGMENT.values())
    return round(tot / CLAUDE_PRO_SONNET55_WEEKLY_PP * 100 * MONTH_WEEKS / YI, 2)


# Fable 5.2 官方三段价（Devin Max 派生与按量 API 共用）；
# 原 Claude Pro × Fable 5.2 仅在 2026-11-09~11-16 发布周促销期计入主周池，已于 2026-12-03 下架移除
# （历史单段实测仍保留于 data/research/local-samples-round1-2026-11-09.json）。
FABLE52_LIST = (0.2, 8.0, 40.0)  # cached / input / output


def claude_opus55_max20x_session_worth_usd() -> float:
    # MiaAI 样本 list-worth（写按 5m $5，与推文 $482.63 闭合）
    s = CLAUDE_OPUS55_SESSION
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_write"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def claude_max20x_opus55_sources() -> dict:
    # 两路各自折成「Max 20x 周额度百分点」：MiaAI 75% 窗 ÷ 5.5 窗/周；Pro 196.333pp ÷ 10
    mia_pp = CLAUDE_OPUS55_5H_FRACTION * 100 / CLAUDE_MAX20X_WINDOWS_PER_WEEK
    pro_pp = (CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION * 100 + CLAUDE_PRO_OPUS55_ISSUE52_WEEKLY_PP) / CLAUDE_MAX20X_TO_PRO_WEEKLY
    pro_worth = claude_pro_opus55_segment_worth_usd() + CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD
    return {"mia": (claude_opus55_max20x_session_worth_usd(), mia_pp), "pro10": (pro_worth, pro_pp)}


def claude_max20x_opus55_yi(worth: float, pp: float) -> float:
    return round(worth / pp * 100 * MONTH_WEEKS
                 / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100, 2)


# 2026-09-30 裁定：MiaAI 窗 ×5.5 窗/周 与 Pro ×10 按 Max 20x 周百分点加权合并（Anthropic 档）
CLAUDE_OPUS55_MAX20X_MONTHLY_YI = claude_max20x_opus55_yi(
    sum(w for w, _ in claude_max20x_opus55_sources().values()),
    sum(p for _, p in claude_max20x_opus55_sources().values()),
)  # ≈315.38

# Max 5x × Opus 5.5 —— 社区截图（维护者提供，2026-10-03）：Claude Code /usage 单会话 claude-opus-5-5
#   in 23.0k / out 3.0m / cache读 1.3b / cache写 5.6m（CC 标 $366.96，即按 1h 写价）＝周额度（all models）19%；
#   同框 Fable 周 0%，haiku-4-5 55.3k/1.1k（$0.06）不计。19% 是否全归本会话未知——若周内另有用量，
#   Opus 实占 pp 更少、周池更大，本值偏保守。截图为 1h TTL，缓存写按实际 1h 档计 worth（同 issue #52/#53 口径），再按 Anthropic 档换算。
CLAUDE_MAX5X_OPUS55_SEGMENT = {"cache_read": 1_300_000_000, "cache_write": 5_600_000, "input": 23_000, "output": 3_000_000}
CLAUDE_MAX5X_OPUS55_WEEKLY_FRACTION = 0.19
CLAUDE_OPUS55_CACHE_WRITE_1H = 8.0  # 1h 写价（本段实际写档）


def claude_max5x_opus55_segment_worth_usd(write_price: float = CLAUDE_OPUS55_CACHE_WRITE_1H) -> float:
    s = CLAUDE_MAX5X_OPUS55_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_write"] * write_price
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def claude_max5x_opus55_monthly_yi(fraction: float = CLAUDE_MAX5X_OPUS55_WEEKLY_FRACTION,
                                   write_price: float = CLAUDE_OPUS55_CACHE_WRITE_1H) -> float:
    # 段 worth ÷19% ×4周 ÷ Anthropic 档混合价 $0.419/MTok
    return round(
        claude_max5x_opus55_segment_worth_usd(write_price) / fraction
        * MONTH_WEEKS / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2]) / 100,
        2,
    )


def claude_max5x_opus55_raw_monthly_yi() -> float:
    return round(sum(CLAUDE_MAX5X_OPUS55_SEGMENT.values()) / CLAUDE_MAX5X_OPUS55_WEEKLY_FRACTION * MONTH_WEEKS / YI, 2)


def claude_team_opus55_segment_worth_usd() -> float:
    # 面板分项按 5m 写价折 worth 的闭合校验（应 ≈ CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD）
    s = CLAUDE_TEAM_OPUS55_WEEK_SEGMENT
    return (s["cache_read"] * OPUS55_LIST[0] + s["cache_write"] * ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"]
            + s["input"] * OPUS55_LIST[1] + s["output"] * OPUS55_LIST[2]) / 1e6


def claude_team_opus55_monthly_yi() -> float:
    # 周池 list-worth ×4周 ÷ Anthropic 档混合价 $0.419/MTok（同 devin_max/droid 2026-09-24 口径）
    return round(CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD * MONTH_WEEKS
                 / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2])
                 / 100, 2)


def claude_team_opus55_raw_monthly_yi() -> float:
    # 原始 total 口径（raw token ×4周），留作对照
    return round(CLAUDE_TEAM_OPUS55_WEEK_TOKENS * MONTH_WEEKS / YI, 2)


def claude_team_opus55_monthly_yi_1h() -> float:
    # 敏感性（不采）：缓存写全按 1h $8（面板按 5m 闭合，故采用 5m 口径）
    return round((CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD
                  + CLAUDE_TEAM_OPUS55_WEEK_SEGMENT["cache_write"] * 3 / 1e6)
                 * MONTH_WEEKS
                 / blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2])
                 / 100, 2)


def claude_fable51_max_monthly_yi() -> float:
    # 纯 Fable5.1 月额度 = 月池 × 50%周帽 ÷ 订阅内权重（round9 起按分解权重，不再用混合当量池直推）
    return round(
        CLAUDE_MAX_20X_YI * CLAUDE_FABLE_WEEKLY_CAP / CLAUDE_FABLE51_W,
        2,
    )


# OpenCode Go 官方给的是共享美元池、每模型月 Usage 和三段价格；按项目统一标准负载折 token。
# 元组：(model, per-model Usage USD, cached read, input, output, 采用价档说明)
# 证据全量快照：data/research/opencode-go-round5-2026-09-06.json（当时 28 个模型）。
# DeepSeek 2026-09-10 增量：opencode-go-deepseek-round6-2026-09-10.json。
# 2026-09-30 full re-verification: goat-opencode-catalogs-round3-2026-09-30.json —
#   V4 Flash / Vision Exp back in the official catalog, re-adopted; gpt-6-luna added;
#   glm-5.3-flash and deepseek-v4.1-flash Usage raised to $60; omen-alpha, glm-5.1,
#   minimax-m2.5, qwen3.7-max, qwen3.6-plus delisted (absent from official tables); now 28 models.
# 2026-10-20 re-verification: goat-opencode-catalogs-round4-2026-10-20.json — the shared
#   $12/$30/$60 pool is gone from the docs (each model's monthly limit stands alone, 5h=20%,
#   week=50%); deepseek-v4.1-flash $60->$80; claude-haiku-5.5 added; grok-4.6, kimi-k2.6,
#   minimax-m2.7, deepseek-v4-flash, deepseek-v4-flash-vision-exp delisted.
OPENCODE_GO_MODELS = (
    ("grok-4.7", 15, 0.5, 2.0, 6.0, "≤200K 标价；>200K 价翻倍，保留在 research variants；mimo-v26-grok47-catalogs-round1-2026-09-22.json"),
    ("gpt-5.6-luna", 15, 0.02, 0.2, 1.2, "≤272K 标价；>272K 档保留在 research variants"),
    ("claude-haiku-5.5", 15, 0.01, 0.1, 0.5, "new official row; <=100K list price; >100K band kept in research variants; goat-opencode-catalogs-round4-2026-10-20.json"),
    ("gpt-6-luna", 15, 0.01, 0.1, 0.5, "new official row; <=272K list price; >272K band kept in research variants; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("glm-5.3-flash", 60, 0.03, 0.15, 0.5, "official Usage $15->$60 (reverified 2026-09-30); goat-opencode-catalogs-round3-2026-09-30.json"),
    ("glm-5.3", 200, 0.26, 1.4, 4.4, "2026-11-18 官网无截止日常设月限额 $15→$200（至 2026-11-22 的 4 天 $500 短期活动按临时促销规则留注不采）；opencode-go-glm53-limit-round1-2026-11-18.json；opencode-go-glm53-limit-round2-2026-11-19.json"),
    ("glm-5.4", 15, 0.26, 1.4, 4.4, "2026-12-04 新增付费行；Go 月限额 $15（Plus $60 / Teams $20），三段价 $0.26/$1.40/$4.40；opencode-go-glm54-m4-round1-2026-12-04.json"),
    ("kimi-k3", 15, 0.3, 3.0, 15.0, "官网单档"),
    ("kimi-k3.1-pro", 60, 0.2, 2.0, 10.0, "2026-11-25 models API 月限额 $15→$60，2026-12-02 落地页同步追平（Go $60 / Plus $120 / Teams $65）；cache write $2/MTok 不进标准负载；opencode-go-kimi-k31-pro-limit-round2-2026-11-25.json；opencode-go-beam-landing-round1-2026-12-02.json"),
    ("longcat-2.5", 60, 0.006, 0.3, 1.2, "2026-11-23 新增付费行（替代下架的 longcat-2.0）；Go 月限额 $60（Plus $240 / Teams $65），三段价 $0.006/$0.30/$1.20（cache write $0）；opencode-go-longcat25-round1-2026-11-23.json"),
    ("mimo-v2.5", 60, 0.0028, 0.14, 0.28, "官网单档"),
    ("mimo-v2.5-pro", 15, 0.003625, 0.435, 0.87, "官网单档"),
    ("mimo-v2.6-flash", 60, 0.0028, 0.14, 0.28, "官网单档；Usage $60"),
    ("mimo-v2.6-pro", 15, 0.003625, 0.435, 0.87, "官网单档；Usage $15；与 v2.5-pro 同 Usage 档"),
    ("minimax-m3", 60, 0.06, 0.3, 1.2, "官网单档"),
    ("minimax-m4", 15, 0.05, 0.8, 3.1, "2026-12-04 新增付费行；Go 月限额 $15（Plus $60 / Teams $20），三段价 $0.05/$0.80/$3.10；opencode-go-glm54-m4-round1-2026-12-04.json"),
    ("minimax-m3.1-flash", 20, 0.015, 0.15, 0.60, "Official $20 per-model limit; distinct from the previously adopted preview model"),
    ("muse-spark-1.3-contributor", 60, 0.002, 0.1, 0.2, "官网单档"),
    ("muse-spark-1.2-contributor", 60, 0.002, 0.1, 0.2, "官网单档"),
    ("qwen4-max", 15, 0.075, 1.5, 4.5, "new official row (2026-11-17); Go monthly $15; cache write $1.875/5m excluded from standard workload; opencode-go-qwen4-max-round2-2026-11-17.json"),
    ("qwen3.8-max", 15, 0.25, 2.0, 6.0, "官网单档"),
    ("qwen3.8-flash", 30, 0.016, 0.15, 0.47, "官网单档"),
    ("qwen3.7-plus", 60, 0.04, 0.4, 1.6, "≤256K 标价；>256K 档保留在 research variants"),
    ("deepseek-v4.1-flash", 100, 0.003, 0.15, 0.60, "Official monthly limit $100 (2026-10-30); off-peak; peak prices are 2x"),
    ("deepseek-v4-pro", 15, 0.022, 0.66, 1.98, "Off-Peak；Peak 额度为其一半，保留在 research variants；OpenCode 价表未改"),
    ("hy4", 60, 0.042, 0.834, 2.501, "new official row (2026-11-05); Go monthly $60; opencode-go-hy4-round1-2026-11-05.json"),
    ("hy4-flash", 100, 0.003, 0.07, 0.281, "2026-12-01 由限时免费转为正式付费行；Go 月限额 $100（Plus $200 / Teams $105），三段价 $0.003/$0.07/$0.281；opencode-go-hy4-flash-step5-round1-2026-12-01.json"),
    ("gemini-4-argon-contributor", 15, 0.20, 4.0, 20.0, "2026-12-03 models API 与落地页双双将月限额减半：Go $30→$15（Plus $120→$60 / Teams $35→$20），三段价 $0.20/$4/$20 不变；Not ZDR；opencode-go-gemini4-argon-round4-2026-12-03.json"),
    ("step-5", 15, 0.10, 1.0, 2.7, "2026-12-01 正式版替代 step-5-preview；Go 月限额 $15（Plus $60 / Teams $20）、三段价 $0.10/$1/$2.70 不变；opencode-go-hy4-flash-step5-round1-2026-12-01.json"),
    # 2026-12-08：hy3 与 hy4-preview 已从 models API、落地页与文档下架移除；同日 Step 5 月限额 $15→$60（Plus $60→$180 / Teams $20→$65）标有 Limited time，按临时促销规则留 research-only 不改常设值（opencode-go-step5-limit-round1-2026-12-08.json）。
    # 限时免费条目（如 2026-12-06 上线的 subq-savant-1.4-free，opencode-go-subq-savant-free-round1-2026-12-06.json）按 hy4-flash / ling-3.1-flash-1019 先例暂不入 adopted.csv，留 research 证据。
)

OPENCODE_GO_OLD_YI = {
    "grok-4.6": 0.279, "gpt-5.6-luna": 5.25, "glm-5.3-flash": 4.44, "glm-5.3": 0.571,
    "kimi-k3": 0.381, "kimi-k2.7-code": 3.785, "minimax-m3": 9.072, "qwen3.7-plus": 12.461,
    "deepseek-v4-pro": 4.318, "mimo-v2.5-pro": 14.196,
}


OPENCODE_GO_DEFAULT_SOURCE = (
    "https://opencode.ai/docs/go/ official per-model Usage and three-part pricing; opencode-go-round5-2026-09-06.json; "
    "goat-opencode-catalogs-round3-2026-09-30.json"
)
OPENCODE_GO_DEEPSEEK_SOURCE = (
    "https://opencode.ai/docs/go/ 官方每模型 Usage 与三段价格；"
    "opencode-go-deepseek-round7-2026-09-30.json"
)
OPENCODE_GO_NOTES = {
    "gemini-4-argon-contributor": (
        "旧0.761亿→0.381亿（2026-12-03）：models API 与落地页双双将月限额减半，Go $30→$15（Plus $120→$60 / Teams $35→$20）÷ 统一标准负载加权价 $0.394/MTok；"
        "三段价 $0.20/$4/$20 不变；Not ZDR；官方请求估算 5h 283→142（Plus 1,130→566）仅作交叉检查；同套餐各模型额度不可相加。"
        "证据：opencode-go-gemini4-argon-round4-2026-12-03.json"
    ),
    "kimi-k3.1-pro": (
        "旧0.51亿→2.041亿（2026-12-02）：官方单模型月限额由 $15 提升至 $60（2026-11-25 models API 先行调整，2026-12-02 落地页同步追平为 Go $60 / Plus $120）÷ 统一标准负载加权价 $0.294/MTok；"
        "标准负载不含缓存写入，渠道标价缓存写入 $2/MTok，实际可用量可能略低；同套餐各模型额度不可相加。"
        "证据：opencode-go-kimi-k31-pro-limit-round2-2026-11-25.json；opencode-go-beam-landing-round1-2026-12-02.json"
    ),
    "minimax-m3.1-flash": (
        "939 million monthly tokens: $20 per-model limit divided by the standard-workload "
        "price $0.0213/MTok, rounded to 9.390 hundred million tokens. This paid model is "
        "kept distinct from the previously adopted preview model. Per-model allowances "
        "cannot be added. Evidence: opencode-go-minimax-m31-flash-round1-2026-10-23.json"
    ),
    "deepseek-v4.1-flash": (
        "8.2816B to 10.352B monthly tokens: $100 per-model monthly limit divided by "
        "the standard-workload blended off-peak price $0.00966/MTok. Official peak prices "
        "are twice off-peak; actual usage and cache mix vary. The official estimate is "
        "216,670 requests/month using its own request mix, not the project standard workload. "
        "Per-model allowances within this plan cannot be added. "
        "Evidence: opencode-go-deepseek-v41-round7-2026-10-30.json"
    ),
}


def opencode_go_rows() -> list[tuple]:
    rows = []
    for model, usage, cached, inp, out, variant_note in OPENCODE_GO_MODELS:
        effective_usage = usage
        yi = round(effective_usage / blended(cached, inp, out) / 100, 3)
        old = OPENCODE_GO_OLD_YI.get(model)
        change = f"旧{old:g}亿（请求估算）→{yi:g}亿" if old is not None else f"新增{yi:g}亿"
        source = OPENCODE_GO_DEEPSEEK_SOURCE if model.startswith("deepseek-") else OPENCODE_GO_DEFAULT_SOURCE
        if model == "deepseek-v4.1-flash":
            source = "https://opencode.ai/v2/docs/console/go/; opencode-go-deepseek-v41-round7-2026-10-30.json"
        elif model == "kimi-k3.1-pro":
            source = "https://opencode.ai/docs/console/go；https://opencode.ai/inference/go/v1/models；opencode-go-kimi-k31-pro-limit-round2-2026-11-25.json；opencode-go-beam-landing-round1-2026-12-02.json"
        elif model == "minimax-m3.1-flash":
            source = "https://opencode.ai/v2/docs/console/go/"
        note = OPENCODE_GO_NOTES.get(
            model,
            f"{change}：模型月Usage ${usage:g} ÷ 统一标准负载加权价；{variant_note}。"
            "官方请求数仅作交叉检查，不再作为额度主值；同套餐各模型额度不可相加",
        )
        rows.append((
            "opencode_go", "OpenCode Go", 10, "USD", model, yi, "medium",
            source, note,
        ))
    return rows


# Command Code GOAT：共享月池 $70 + 每模型 monthly allowance；effective=min(70, allowance)。
# 元组：(model, allowance USD, cached, input, output, 采用价档说明)
# 证据：https://commandcode.ai/docs/plans/goat 完整两表（Every model + New models）；
#       data/research/code-subscriptions-round1-2026-09-06.json。cache write 不进统一标准负载。
COMMAND_CODE_GOAT_SHARED_USD = 70
COMMAND_CODE_GOAT_MODELS = (
    # —— Every model 表（含既有 11 行，勿删）——
    ("gpt-5.6-sol", 20, 0.5, 5.0, 30.0, "官网三段价；credits $70→$20（2026-10-20）"),
    ("glm-5.2", 70, 0.26, 1.4, 4.4, "官网三段价"),
    ("hy3", 70, 0.035, 0.14, 0.58, "官网三段价"),
    ("qwen3.8-27b", 70, 0.04, 0.4, 3.0, "官网三段价"),
    ("deepseek-v4.1-flash", 100, 0.003, 0.15, 0.60, "官网 allowance $80→$100（2026-10-31），受 $70 共享池封顶；Off-Peak；Peak=2×保留在 research variants；goat-deepseek-glm-boost-round1-2026-10-31.json"),
    ("kimi-k2.7-code", 60, 0.19, 0.95, 4.0, "官网三段价"),
    ("deepseek-v4-flash", 60, 0.003, 0.15, 0.60, "back in official catalog as 'V4 Flash (latest)' at $60 (restored after the 9/10 removal); Off-Peak; Peak=2x kept in research variants; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("deepseek-v4.1-flash-fast", 60, 0.016, 0.16, 0.58, "new official row 'V4.1 Flash Fast' at $60 (off-peak $0.016/$0.16/$0.58, 57,500 requests/mo); goat-opencode-catalogs-round3-2026-09-30.json"),
    ("minimax-m3", 47, 0.06, 0.3, 1.2, "官网页成交/折扣三段价（-50%类）"),
    ("glm-5.3-flash", 100, 0.03, 0.15, 0.5, "官网三段价；credits $80→$100（2026-10-31），受 $70 共享池封顶；goat-deepseek-glm-boost-round1-2026-10-31.json"),
    ("gemini-3.8-flash", 40, 0.15, 1.5, 7.5, "官网三段价"),
    ("qwen3.7-max", 33, 0.5, 2.5, 7.5, "官网三段价"),
    ("qwen3.7-plus", 33, 0.08, 0.4, 1.6, "官网三段价（本渠道 cache read=$0.08）"),
    ("qwen3.6-plus", 33, 0.1, 0.5, 3.0, "官网三段价（本渠道 cache read=$0.10）"),
    ("mimo-v2.5", 30, 0.0028, 0.14, 0.28, "官网页成交/折扣三段价"),
    ("deepseek-v4-pro", 20, 0.022, 0.66, 1.98, "Off-Peak；Peak≈2×（01–04 & 06–10 UTC weekdays），与OpenCode口径一致"),
    ("gpt-5.6-luna", 20, 0.02, 0.2, 1.2, "官网三段价"),
    ("qwen3.8-max", 20, 0.25, 2.0, 6.0, "官网三段价"),
    ("mimo-v2.5-pro", 20, 0.0036, 0.435, 0.87, "官网页成交/折扣三段价"),
    ("grok-4.7", 20, 0.5, 2.0, 6.0, "official three-part price; $20 (moved to the New models table on 2026-09-30)"),
    # —— New models 表（新模型默认 2× credits，Gemini 3.7 Flash 例外 $40）——
    ("gpt-6-luna", 20, 0.01, 0.1, 0.5, "official three-part price; New models table $20 (cache write $0.125); goat-opencode-catalogs-round3-2026-09-30.json"),
    ("qwen3.8-omni-flash", 20, 0.016, 0.15, 0.47, "official three-part price; New models table $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("qwen3.8-max-0902", 20, 0.25, 2.0, 6.0, "官网三段价；New models 默认$20"),
    ("hy4-preview", 20, 0.042, 0.834, 2.501, "官网三段价；New models 默认$20"),
    ("qwen3.8-flash", 20, 0.016, 0.16, 0.47, "官网三段价（本渠道 input=$0.16）；New models 默认$20"),
    ("glm-5.3-flashx", 20, 0.075, 0.37, 1.25, "official three-part price; New models table $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("deepseek-v4-flash-vision-exp", 20, 0.003, 0.15, 0.60, "back in official catalog as 'V4 Flash Vision (exp)' at $20 (restored after the 9/10 removal); Off-Peak; Peak=2x kept in research variants; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("deepseek-v4-flash-fast", 20, 0.07, 0.28, 0.56, "官网三段价；New models 默认$20；与Flash额度分开"),
    ("deepseek-v4.1-flash-ultrafast", 20, 0.048, 2.4, 9.6, "new official row (2026-11-07); New models table $20; goat-dsv41-flash-ultrafast-round1-2026-11-07.json"),
    ("glm-5.3", 70, 0.26, 1.4, 4.4, "官网三段价；per-model credits $20→$70（2026-11-13 无截止日常设档）；goat-glm53-boost-round1-2026-11-13.json"),
    ("muse-ember", 20, 0.004, 0.1, 0.5, "new official row (2026-11-10); New models table $20; goat-muse-ember-round1-2026-11-10.json"),
    ("qwen4-max", 15, 0.075, 1.5, 4.5, "new official row (2026-11-17); $15 per-model credits; cache write $1.875 excluded from standard workload; goat-qwen4-max-round1-2026-11-17.json"),
    ("hy4-flash", 15, 0.003, 0.07, 0.281, "new official row (2026-11-17); $15 per-model credits; goat-hy4-flash-round1-2026-11-17.json"),
    ("hy4", 20, 0.042, 0.834, 2.501, "new official row (2026-11-18); $20 per-model credits; goat-hy4-round1-2026-11-18.json"),
    ("muse-spark-1.3", 20, 0.15, 1.25, 4.25, "官网标准档三段价；New models 默认$20"),
    ("muse-spark-1.3-contributor", 20, 0.002, 0.1, 0.2, "官网 contributor 三段价；New models 默认$20"),
    ("muse-spark-1.2", 20, 0.15, 1.25, 4.25, "官网标准档三段价；New models 默认$20"),
    ("muse-spark-1.2-contributor", 20, 0.002, 0.1, 0.2, "官网 contributor 三段价；New models 默认$20"),
    ("kimi-k3", 20, 0.3, 3.0, 15.0, "official three-part price; New models table $20 (temporary $60 promo through 10/7, not adopted per temp-promo policy)"),
    ("kimi-k2.7-code-highspeed", 20, 0.38, 1.9, 8.0, "官网三段价；速度变体独立$20，不继承K2.7 Code的$60"),
    ("grok-4.5", 20, 0.5, 2.0, 6.0, "官网三段价；New models 默认$20"),
    ("grok-4.6", 20, 0.5, 2.0, 6.0, "官网三段价；New models 默认$20"),
    ("mimo-v2.6-pro", 20, 0.0036, 0.435, 0.87, "官网三段价；New models 默认$20"),
    ("mimo-v2.6-flash", 20, 0.0028, 0.14, 0.28, "official three-part price; moved to New models table at $20 (no longer in the Every model $30 table); goat-opencode-catalogs-round3-2026-09-30.json"),
    ("mimo-v2.6-pro-ultraspeed", 10, 0.036, 4.35, 8.70, "官网三段价；官方明示按Pro价10×故仅配$10 credits"),
    ("gemini-3.7-flash", 40, 0.15, 1.5, 7.5, "官网三段价；New models 表写$40"),
    ("glm-5.2-fast", 20, 0.5, 3.0, 10.25, "官网三段价；速度变体独立$20，不继承GLM-5.2的$70"),
    ("inkling", 20, 0.17, 1.0, 4.05, "官网三段价；New models 默认$20"),
    ("inkling-small", 20, 0.1, 0.5, 1.2, "官网三段价；New models 默认$20"),
    ("step-5", 20, 0.10, 1.0, 2.7, "2026-12-01 正式版替代 step-5-preview，缓存读 $0.05→$0.10（输入 $1 / 输出 $2.70 与月额 $20 不变；最低档 Go→GOAT）；旧 preview 口径 2.299 亿→1.476 亿；goat-step5-round1-2026-12-01.json"),
    ("step-3.7-flash", 20, 0.04, 0.2, 1.15, "官网三段价；New models 默认$20"),
    ("step-3.5-flash", 20, 0.02, 0.09, 0.3, "official three-part price, input $0.10->$0.09 (reverified 2026-09-30); New models default $20"),
    ("nemotron-3-ultra", 20, 0.12, 0.6, 2.4, "官网三段价；New models 默认$20"),
    ("jev", 20, 0.0, 0.042, 0.0, "new official row; New models table $20; input $0.042, cache read/output free; Decision model (typesafe/jev); goat-opencode-catalogs-round3-2026-09-30.json"),
    ("longcat-2.0", 50, 0.006, 0.3, 1.2, "official three-part price; Every model table $50; goat-opencode-catalogs-round3-2026-09-30.json"),
    # -- standalone tier --
    ("claude-sonnet-5.5", 10, 0.1, 2.0, 10.0, "official three-part price; standalone table $10 (launched 2026-09-28); cache write $2.50 excluded from standard workload; cached read $0.20->$0.10 (channel now follows the 2026-10-08 vendor cut, reverified 2026-10-20); goat-opencode-catalogs-round4-2026-10-20.json"),
    ("claude-haiku-5.5", 20, 0.01, 0.1, 0.5, "new official row; premium table $20 (cache write $0.125 excluded from standard workload); goat-opencode-catalogs-round4-2026-10-20.json"),
    # -- Older models table (all $20) --
    ("kimi-k2.6", 20, 0.16, 0.95, 4.0, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("kimi-k2.5", 20, 0.1, 0.6, 3.0, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("glm-5.1", 20, 0.26, 1.4, 4.4, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("glm-5", 20, 0.2, 1.0, 3.2, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("qwen3.7-flash", 20, 0.006, 0.03, 0.13, "official three-part price (<=32K band; <=256K/>256K bands kept in research); Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("qwen3.6-max-preview", 20, 0.26, 1.3, 7.8, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("minimax-m2.7", 20, 0.06, 0.3, 1.2, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("minimax-m2.5", 20, 0.03, 0.3, 1.2, "official three-part price; Older models all $20; goat-opencode-catalogs-round3-2026-09-30.json"),
    ("ling-3.1-flash", 100, 0.06, 0.3, 0.9, "new official row; per-model credits $20->$100 (reverified 2026-10-16 ~10:36 Beijing: credits table shows a flat $100 with no was/through/creditDeal wording, and RSC budgetUsd=100 with budgetSteps carrying no down-step, so the $100 tier is adopted as the standing tier per the no-end-marker precedent, same as DeepSeek V4.1 Flash $15->$60; effective = min($70 shared pool, $100) = $70; the 2026-10-15T12:30Z scheduled $100 step that was not live at the round1 capture is now live and permanent; three-part price unchanged cached/input/output=$0.06/$0.30/$0.90; goat-ling31-flash-round1-2026-10-15.json; goat-ling31-flash-round2-2026-10-16.json"),
    ("ling-3.1-flash-1019", 100, 0.06, 0.3, 0.9, "new official paid row (2026-11-04, after free trial ended Nov 3); per-model credits $100 with no end date, capped at $70 shared pool; goat-ling31-flash-1019-round1-2026-11-04.json"),
    ("glm-5.4", 15, 0.26, 1.4, 4.4, "2026-12-03 新增付费行；每模型月额 $15，三段价 $0.26/$1.40/$4.40；goat-glm54-round1-2026-12-03.json"),
    ("minimax-m4", 20, 0.05, 0.8, 3.1, "2026-12-04 新增付费行；每模型月额 $20，三段价 $0.05/$0.80/$3.10；goat-inkling-m4-savant-round1-2026-12-04.json"),
    ("inkling-2-small", 20, 0.03, 0.3, 1.0, "2026-12-04 新增付费行；每模型月额 $20，三段价 $0.03/$0.30/$1.00；goat-inkling-m4-savant-round1-2026-12-04.json"),
    ("ergo-1.0", 20, 0.03, 1.0, 3.0, "2026-12-02 新增付费行，2026-12-05 取消原 $1.25 缓存写入标价；每模型月额 $20，三段价 $0.03/$1.00/$3.00；goat-ergo-round1-2026-12-02.json；goat-ergo-cache-write-round2-2026-12-05.json"),
    # subq-savant-1.4 于 2026-12-04 上线付费行（$15，$0.01/$0.10/$0.50），2026-12-07 转为限时免费（Free while the free tier lasts，1000 req/天，无截止日），按限时免费先例暂不入 adopted.csv；证据：goat-inkling-m4-savant-round1-2026-12-04.json；goat-subq-savant-free-round1-2026-12-07.json。
)


COMMAND_CODE_GOAT_DEFAULT_SOURCE = (
    "https://commandcode.ai/docs/plans/goat official per-model allowance and three-part pricing; "
    "https://commandcode.ai/pricing; $10->$70 credits; code-subscriptions-round1-2026-09-06.json; "
    "goat-opencode-catalogs-round3-2026-09-30.json"
)
COMMAND_CODE_GOAT_DEEPSEEK_SOURCE = (
    "https://commandcode.ai/docs/plans/goat 官方每模型 allowance 与三段价；"
    "https://commandcode.ai/pricing；$10→$70 credits；command-code-goat-deepseek-round2-2026-09-30.json"
)
COMMAND_CODE_GOAT_NOTES = {
    "deepseek-v4.1-flash": (
        "62.112→72.464亿：min(共享月池$70, 模型allowance $100) ÷ 统一标准负载加权价；"
        "官网闲时 cached/input/output=$0.003/$0.15/$0.60，高峰2×。"
        "模型月allowance由$60→$80（2026-10-20）→$100（2026-10-31），均受$70共享月池封顶，有效额度维持$70；goat-deepseek-glm-boost-round1-2026-10-31.json。"
        "官方请求数仅作交叉检查，不作为额度主值；忽略 processing fee；同套餐各模型额度不可相加"
    ),
    "deepseek-v4-flash": (
        "restored: official 'V4 Flash (latest)' allowance $60 (reverified 2026-09-30; removed 09-10 as confirmed offline); "
        "min(shared monthly pool $70, model allowance $60) / standard-workload blended price; "
        "off-peak cached/input/output=$0.003/$0.15/$0.60, peak 2x; official estimate 154,000 requests/mo. "
        "Processing fee ignored; per-model allowances within the plan do not add"
    ),
    "deepseek-v4-flash-vision-exp": (
        "restored: official 'V4 Flash Vision (exp)' allowance $20 (reverified 2026-09-30; removed 09-10 as confirmed offline); "
        "min(shared monthly pool $70, model allowance $20) / standard-workload blended price; "
        "off-peak cached/input/output=$0.003/$0.15/$0.60, peak 2x. "
        "Processing fee ignored; per-model allowances within the plan do not add"
    ),
}


def command_code_goat_rows() -> list[tuple]:
    rows = []
    for model, allowance, cached, inp, out, variant_note in COMMAND_CODE_GOAT_MODELS:
        effective_usage = min(COMMAND_CODE_GOAT_SHARED_USD, allowance)
        yi = round(effective_usage / blended(cached, inp, out) / 100, 3)
        source = COMMAND_CODE_GOAT_DEEPSEEK_SOURCE if model.startswith("deepseek-") else COMMAND_CODE_GOAT_DEFAULT_SOURCE
        note = COMMAND_CODE_GOAT_NOTES.get(
            model,
            f"新增{yi:g}亿：min(共享月池$70, 模型allowance ${allowance:g}) ÷ 统一标准负载加权价；{variant_note}。"
            "忽略 processing fee；同套餐各模型额度不可相加；无面板 token+% 截图，按官方绝对credits+价表",
        )
        rows.append((
            "command_code_goat", "Command Code GOAT", 10, "USD", model, yi, "medium",
            source, note,
        ))
    return rows


# Ollama Cloud Pro/Max：官方月度 usage credits × 公开 $/1M；无每模型 cap，共享池打满单模型。
# 元组：(model, cached, input, output, 采用价档说明)
# 证据：data/research/code-subscriptions-round1-2026-09-06.json（ollama.com/pricing 当前有明确 input/cache/output 的模型）。
OLLAMA_PRO_CREDITS_USD = 60
OLLAMA_MAX_CREDITS_USD = 300
OLLAMA_MODELS = (
    ("deepseek-v4.1-flash", 0.003, 0.15, 0.60, "Off-Peak；Peak=2×（Ollama 峰窗 12:00–18:00 UTC Mon–Fri，金额对齐 DeepSeek 官方 V4.1 Flash 但窗口不同）；2026-09-10 起分批上线；Ollama 仅此一个 V4.1 变体；ollama-deepseek-v41-round1-2026-09-11.json"),
    ("deepseek-v4-flash", 0.007, 0.22, 0.66, "Off-Peak；Peak=2×（12:00–18:00 UTC Mon–Fri），与项目/OpenCode DeepSeek 峰谷口径一致"),
    ("deepseek-v4-pro", 0.022, 0.66, 1.98, "Off-Peak；Peak=2×（12:00–18:00 UTC Mon–Fri），与项目/OpenCode DeepSeek 峰谷口径一致"),
    ("glm-5.3", 0.26, 1.4, 4.4, "官网三段价"),
    ("glm-5.3-flash", 0.03, 0.15, 0.5, "官网三段价"),
    ("glm-5.2", 0.26, 1.4, 4.4, "官网三段价"),
    ("glm-5.1", 0.2, 1.0, 3.2, "官网三段价"),
    ("kimi-k3", 0.3, 3.0, 15.0, "官网三段价"),
    ("kimi-k2.7-code", 0.19, 0.95, 4.0, "官网三段价"),
    ("minimax-m3", 0.12, 0.6, 2.4, "官网三段价（Ollama 标价约为 OpenCode/Command 常见成交价 2×，用本渠道价表）"),
    ("minimax-m2.7", 0.06, 0.3, 1.2, "官网三段价"),
)


def ollama_rows(plan_id: str, plan_name: str, price_usd: float, credits_usd: float) -> list[tuple]:
    rows = []
    for model, cached, inp, out, variant_note in OLLAMA_MODELS:
        yi = round(credits_usd / blended(cached, inp, out) / 100, 3)
        rows.append((
            plan_id, plan_name, price_usd, "USD", model, yi, "medium",
            "https://ollama.com/pricing 官方 usage credits 与三段价；"
            "https://ollama.com/blog/transparent-pricing；code-subscriptions-round1-2026-09-06.json；"
            "ollama-deepseek-v41-round1-2026-09-11.json",
            f"新增{yi:g}亿：共享月池 ${credits_usd:g} ÷ 统一标准负载加权价；{variant_note}。"
            "同套餐各模型额度不可相加（共享池按单模型打满）；无面板 token+% 截图，按官方绝对credits+价表",
        ))
    return rows


GLM_WEEKLY_CREDITS = {"lite": 10_000, "pro": 60_000, "max": 140_000}
GLM_CREDIT_RATES = {"glm-5.3": (1.7, 6.9, 24), "glm-5.3-flash": (0.56, 2.3, 8)}


# 阶跃 Step Plan 国内站：官方 Credit 月池，1M Credit = ¥1，按开放平台人民币三段价折 token。
# 2026-12-02 更新（issue #276 + 官网 2026-10-14/10-15/11-20 三份公告）：
#   - 2026-10-14 起 step-5 / step-5-preview 缓存命中价 ¥0.35 → ¥0.70/M（未命中 ¥7 / 输出 ¥20 不变）；
#   - 2026-10-15 起调用 Step 5 / Step 5 Preview 实行分时段扣减：高峰（工作日 09:00–12:00、14:00–18:00 北京时间）2×，
#     其余时段 1×（2026-10-15 前已付费老订阅续期保留 1× 全时段）；仿照 GLM 拆为闲时（1×）与忙时（2×）两独立情景点；
#   - 2026-11-20 起在售档位调整为 Plus ¥99 (1,600M) / Pro ¥199 (8,000M) / Max ¥399 (20,000M)，
#     Mini ¥49 (400M) 与老 Max ¥699 (40,000M) 停售新购但保留老客权益；
#   - #276 维护者 Plus 账单 6 行 step-5 逐行验算误差 ≤0.01M、反推总池 1,583.6M≈1,600M（差 1.0%），且实测缓存命中率达 97.6%
#     （92.16M/94.41M），故 step-5 迁回项目标准负载档 standardTokenMix（97%/2.5%/0.5%，混合价 ¥0.954/M）；
#     step-3.5-flash / step-3.7-flash 无新缓存实测与峰谷规则，保持 lowCacheTokenMix（85%）单点。
STEPFUN_TIERS = (
    ("stepfun_plus_cn", "Step Plan Plus (¥99)", 99, 1600, False),
    ("stepfun_pro_cn", "Step Plan Pro (¥199)", 199, 8000, False),
    ("stepfun_max_cn", "Step Plan Max (¥399)", 399, 20000, False),
    ("stepfun_mini_cn", "Step Plan Mini (老客 ¥49)", 49, 400, True),
    ("stepfun_max_old_cn", "Step Plan Max (老客 ¥699)", 699, 40000, True),
)
STEPFUN_MODELS = (
    ("step-3.5-flash", 0.14, 0.7, 2.1),
    ("step-3.7-flash", 0.27, 1.35, 8.1),
    ("step-5", 0.70, 7.0, 20.0),
)
STEPFUN_SOURCE = (
    "https://platform.stepfun.com/docs/zh/step-plan/pricing.md 官方 Credit 月池 1M Credit=¥1；"
    "https://platform.stepfun.com/docs/zh/guides/pricing/details.md 人民币三段价；"
    "stepfun-step-plan-round1-2026-09-10.json；stepfun-step-plan-round3-2026-09-10.json；"
    "stepfun-step-plan-round4-2026-09-10.json；stepfun-step5-panel-round5-2026-09-21.json"
)
STEPFUN_STEP5_SOURCE = (
    "https://platform.stepfun.com/docs/zh/step-plan/pricing.md 官方 Credit 月池与峰谷 2× 扣减；"
    "https://platform.stepfun.com/docs/zh/guides/pricing/details.md 人民币三段价（缓存 ¥0.70/M）；"
    "issue #276 Plus 逐小时账单 158.36M Credit 实测验算；stepfun-step5-plan-round6-2026-12-02.json"
)
STEPFUN_DEEPSEEK_EVIDENCE = "deepseek-v41-flash-minimax-m-plan-step-plan-2026-12-24.json"
STEPFUN_DEEPSEEK_SOURCE = (
    "https://platform.stepfun.com/docs/zh/step-plan/pricing.md 官方 Credit 月池与 DeepSeek V4.1 Flash 月上限 10%；"
    "https://platform.stepfun.com/docs/zh/guides/pricing/details.md DeepSeek V4.1 Flash 人民币三段价"
    "（闲时 ¥0.02/¥1/¥4，忙时 2×）；"
    f"{STEPFUN_DEEPSEEK_EVIDENCE}"
)


def stepfun_rows() -> list[tuple]:
    rows = []
    for pid, name, price, credit_m, is_legacy in STEPFUN_TIERS:
        legacy_tag = "（2026-11-20 停止新购，老客续期保留原价与原额度）" if is_legacy else ""
        for model, cached, inp, out in STEPFUN_MODELS:
            if model == "step-5":
                blended_cny = blended(cached, inp, out)
                conf = "high" if pid == "stepfun_plus_cn" else "medium"
                for band, band_label, burn_mult in (("offpeak", "闲时", 1), ("peak", "忙时", 2)):
                    yi = round(credit_m / (blended_cny * burn_mult) / 100, 3)
                    period_desc = (
                        "闲时 1× 常规扣减（非工作日或工作日非 09:00–12:00 / 14:00–18:00 北京时间；2026-10-15 前已付费老订阅全时段同 1×）"
                        if burn_mult == 1 else
                        "忙时 2× 扣减（周一至周五 09:00–12:00、14:00–18:00 北京时间，同等用量扣 2 倍 Credit）"
                    )
                    verify_desc = (
                        "Plus 账单实测闭环（#276）：6 行 step-5 逐行验算误差 ≤0.01M Credit，面板 94%→90% 反推总池 1,583.6M≈官方 1,600M（差 1.0%），"
                        "实测缓存命中率 97.6%（92.16M/94.41M）；对照：#276 峰多混合实测 0.596 tok/Credit 对应 9.5 亿、旧低缓存 85% 档混合价 ¥1.710/M。"
                        if pid == "stepfun_plus_cn" else
                        "借用 Plus (#276) 实测验证的 Credit 扣减公式与 97.6% 缓存口径，本档池额取官方表值、未独立面板验证。"
                    )
                    note = (
                        f"2026-12-02 更新为 Step 5 正式版 {yi:g}亿（{band_label}）：国内站月度 {credit_m:g}M Credit{legacy_tag} ÷ "
                        f"标准负载混合价 ¥{blended_cny:.3f}/M × {burn_mult}×（cached/input/output=¥{cached:g}/{inp:g}/{out:g}，"
                        f"conventions.standardTokenMix {STANDARD_MIX['cache']:.0%}/{STANDARD_MIX['input']:.1%}/{STANDARD_MIX['output']:.1%}，"
                        f"2026-12-02 依据 #276 实测 97.6% 缓存命中由 lowCache 迁回标准档）。{period_desc}。{verify_desc}"
                    )
                    rows.append((f"{pid}_{band}", f"{name} {band_label}", price, "CNY", model, yi, conf, STEPFUN_STEP5_SOURCE, note))
            else:
                blended_cny = blended_low(cached, inp, out)
                yi = round(credit_m / blended_cny / 100, 3)
                conf = "medium"
                note = (
                    f"{round(credit_m / blended(cached, inp, out) / 100, 3):g}→{yi:g}亿："
                    "Step 3.5/3.7 Flash 暂无新缓存实测，维持低缓存统一负载"
                    f"（conventions.lowCacheTokenMix {LOW_CACHE_MIX['cache']:.0%}/{LOW_CACHE_MIX['input']:.1%}/{LOW_CACHE_MIX['output']:.1%}）混合价¥{blended_cny:.3f}/M；"
                    f"国内站月度{credit_m:g}M Credit{legacy_tag}÷该价，1M Credit=¥1，cached/input/output=¥{cached:g}/{inp:g}/{out:g}，不适用 Step 5 峰谷 2× 扣减。"
                    "英文 $1≈7M 与人民币口径对 3.5 差 0%、对 3.7 因美元价四舍五入少 3.2%，采用中文精确口径。"
                    "未采用旧 Coding Plan Prompt/5h 表；未加 Studio 40% 创作额度；"
                    "step-3.5-flash-2603 与 3.5 同价不单列；step-router-v1 不画独立点。"
                    "无面板 token+% 或打满实测，按官方绝对 Credit+价表+统一低缓存口径"
                )
                rows.append((pid, name, price, "CNY", model, yi, conf, STEPFUN_SOURCE, note))
        # DeepSeek V4.1 Flash：独立月上限 = 总 Credit 的 10%，分闲时（1×）/忙时（2×）两个情景点。
        ds_cap_credit_m = credit_m * 0.10
        for band, band_label, burn_mult in (("offpeak", "闲时", 1), ("peak", "忙时", 2)):
            ds_cached, ds_inp, ds_out = 0.02, 1.0, 4.0
            blend_cny = blended(ds_cached, ds_inp, ds_out)
            yi = round(ds_cap_credit_m / (blend_cny * burn_mult) / 100, 3)
            period_desc = (
                "闲时 1× 扣减（非工作日或工作日非 09:00–12:00 / 14:00–18:00 北京时间）"
                if burn_mult == 1 else
                "忙时 2× 扣减（周一至周五 09:00–12:00、14:00–18:00 北京时间，节假日除外）"
            )
            note = (
                f"新增{yi:g}亿（2026-12-23 官方）：Step Plan 国内站月度 {credit_m:g}M Credit{legacy_tag}，"
                f"DeepSeek V4.1 Flash 独立月上限为总 Credit 的 10% = {ds_cap_credit_m:g}M Credit"
                "（与 Step 模型共用余额但该模型上限独立，不跨模型相加）；"
                f"1M Credit=¥1，开放平台{band_label}三段价 cached/input/output="
                f"¥{ds_cached * burn_mult:g}/{ds_inp * burn_mult:g}/{ds_out * burn_mult:g}/M，"
                f"标准负载 {STANDARD_MIX['cache']:.0%}/{STANDARD_MIX['input']:.1%}/{STANDARD_MIX['output']:.1%} "
                f"混合价 ¥{blend_cny * burn_mult:.4f}/M，{period_desc}；"
                f"{ds_cap_credit_m:g}M ÷ ¥{blend_cny * burn_mult:.4f}/M = {yi:g}亿/月。"
                "全部 Credit 套餐均实行峰谷 2×/1×、无老客豁免；本模型无独立面板实测，按官方绝对 Credit 与价表，"
                f"置信 medium。证据：{STEPFUN_DEEPSEEK_EVIDENCE}"
            )
            rows.append((f"{pid}_{band}", f"{name} {band_label}", price, "CNY", "deepseek-v4.1-flash",
                         yi, "medium", STEPFUN_DEEPSEEK_SOURCE, note))
    return rows


def glm_rows() -> list[tuple]:
    rows = []
    prices = {"new": {"lite": 118, "pro": 538, "max": 1078}, "old": {"lite": 49, "pro": 149, "max": 469}}
    for tier, credits in GLM_WEEKLY_CREDITS.items():
        for who, label in (("new", "新客"), ("old", "老客")):
            for model, rates in GLM_CREDIT_RATES.items():
                peak_week_yi = credits * 10_000 / blended(*rates) / YI
                for band, band_label, multiplier in (("peak", "忙时", 1), ("mid", "中间值", 1.5), ("offpeak", "闲时", 2)):
                    monthly_yi = round(peak_week_yi * multiplier * MONTH_WEEKS, 2)
                    rows.append((
                        f"glm_coding_{tier}_cn_{who}_{band}", f"GLM Coding {tier.title()} ({label} ¥{prices[who][tier]}) {band_label}",
                        prices[who][tier], "CNY", model, monthly_yi, "high",
                        "docs.bigmodel.cn 官方周积分与三段积分系数；standard-token-mix-round1-2026-09-07.json",
                        f"统一标准负载；周积分{credits:g}，{band_label}系数{multiplier:g}×，周{peak_week_yi * multiplier:.3f}亿×{MONTH_WEEKS:g}周={monthly_yi:g}亿；不再取峰谷中位",
                    ))
    # Local-only rows (not upstream): Z.ai 国际版美元套餐，同周积分；verified still sold at these prices
    prices_usd = {"lite": 18, "pro": 80, "max": 168}
    for tier, credits in GLM_WEEKLY_CREDITS.items():
        for model, rates in GLM_CREDIT_RATES.items():
            peak_week_yi = credits * 10_000 / blended(*rates) / YI
            for band, band_label, multiplier in (("peak", "忙时", 1), ("mid", "中间值", 1.5), ("offpeak", "闲时", 2)):
                monthly_yi = round(peak_week_yi * multiplier * MONTH_WEEKS, 2)
                p_usd = prices_usd[tier]
                rows.append((
                    f"glm_coding_{tier}_global_{band}", f"GLM Coding {tier.title()} (${p_usd}) {band_label}",
                    p_usd, "USD", model, monthly_yi, "high",
                    "https://z.ai 官方 GLM Coding Plan 美元标价与周积分体系",
                    f"Z.ai 官方国际版美元套餐（Lite $18 / Pro $80 / Max $168）；周积分{credits:g}，{band_label}系数{multiplier:g}×，周{peak_week_yi * multiplier:.3f}亿×{MONTH_WEEKS:g}周={monthly_yi:g}亿；年付享30%折扣（如Pro $56/月）",
                ))
    return rows


# 小米 MiMo Token Plan：官方月度 Credits 池 ÷ 分模型分类型 burn 率折 token（mimo.mi.com 订阅文档）。
# Credits 为虚拟计量单位（cached/input/output 每 token 所扣 credits 各不相同），非固定美元面值。
# 套餐覆盖 8 款：v2.6-pro / v2.6-flash / v2.5-pro / v2.5 / v2.5-asr / tts×3（ASR 按时长、TTS 免费不入图）；
# V2.6 于 2026-09-22 列入官方支持清单（发布次日文档更新，维护者面板截图互证），burn 率与 v2.5 对应档一致。
# 夜间 00:00-08:00（北京）consumption 0.8× → 同 credits 多换 25% token，与 GLM/DeepSeek 闲时同型，
# 按惯例拆独立情景点（日间基准 / 夜间0.8×）。首购88折、年付88折不采（一次性/换约折扣）。
# ¥价与$价同档同池：国内外并点、月费按国际版美元标价（Kimi 并点口径），¥价记入决策注。
# 证据：data/research/mimo-token-plan-round1-2026-09-22.json
MIMO_TOKEN_TIERS = (
    # (tier_slug, name, price_cny, price_usd, monthly_credits)
    ("lite", "Lite", 39, 6, 4_100_000_000),
    ("standard", "Standard", 99, 16, 11_000_000_000),
    ("pro", "Pro", 329, 50, 38_000_000_000),
    ("max", "Max", 659, 100, 82_000_000_000),
)
MIMO_CREDIT_RATES = {  # model -> (cached_input, input, output) credits/token
    "mimo-v2.6-pro": (2.5, 300, 600),
    "mimo-v2.6-flash": (2, 100, 200),
    "mimo-v2.5-pro": (2.5, 300, 600),
    "mimo-v2.5": (2, 100, 200),
}
MIMO_SOURCE = (
    "https://mimo.mi.com/docs Token Plan 官方档位/Credits池/burn率/夜间0.8×/首购88折；"
    "mimo-token-plan-round1-2026-09-22.json"
)
MIMO_OPENCODE_TOKENS = (67_848_448, 4_479_135, 1_388_760)  # OpenCode harness 单日 cache读/缓外输入/输出，对照保留
MIMO_OPENCODE_MIX = tuple(t / sum(MIMO_OPENCODE_TOKENS) for t in MIMO_OPENCODE_TOKENS)


def mimo_rows() -> list[tuple]:
    rows = []
    for slug, name, price_cny, price_usd, credits in MIMO_TOKEN_TIERS:
        for model, rates in MIMO_CREDIT_RATES.items():
            burn = blended(*rates)
            oc_burn = sum(m * r for m, r in zip(MIMO_OPENCODE_MIX, rates))
            base_yi = credits / burn / YI
            for band, band_label, factor in (("day", "日间", 1.0), ("night", "夜间0.8×", 1 / 0.8)):
                monthly_yi = round(base_yi * factor, 2)
                oc_yi = round(credits / oc_burn / YI * factor, 2)
                rows.append((
                    f"mimo_token_{slug}_{band}", f"MiMo Token Plan {name} {band_label}",
                    price_cny, "CNY", model, monthly_yi, "medium", MIMO_SOURCE,
                    f"新增{monthly_yi:g}亿：月池{credits / 1e9:g}B Credits÷统一标准负载混合burn {burn:g} credits/token"
                    f"（该模型 cached/input/output={rates[0]:g}/{rates[1]:g}/{rates[2]:g} credits/token）"
                    + ("；夜间00:00-08:00（北京）consumption×0.8，同credits多换25% token" if band == "night" else "；日间基准消耗档")
                    + "；套餐覆盖 v2.6-pro/v2.6-flash/v2.5-pro/v2.5 共4款文本模型（2026-09-22文档更新+维护者面板互证）；"
                    "耗尽即停不透支；同套餐各模型额度不可相加（共享 Credits 池按单模型打满）；"
                    "面板互证：2026-09-22 单日按官方 burn 率应扣 23.47 亿 vs 面板实扣 21.91 亿"
                    "（−6.6%，夜间0.8×与时区归属解释），burn 率获面板级互证；"
                    f"对照：OpenCode harness 单日实测 mix（cache读{MIMO_OPENCODE_MIX[0]:.2%}/输入{MIMO_OPENCODE_MIX[1]:.2%}/输出{MIMO_OPENCODE_MIX[2]:.2%}）"
                    f"下为 {oc_yi:g}亿，不采用——2026-09-23 裁定低缓存系 OpenCode harness 所致，"
                    "另一客户端两题 35.72M tok 实测 cache 95.0%，按标准负载；"
                    "证据 mimo-token-plan-panel-round2-2026-09-23.json、mimo-client-sample-round3-2026-09-23.json",
                ))
    return rows


# 千问 / 阿里云百炼 Token Plan 个人版国内站（2026-11-09 20:00 UTC+8 扩容调价口径）：
# 官方月度 Credits 池 × 1 Credit=¥0.01（100 Credits=¥1 实时推理人民币标价），按项目统一标准负载折算。
# 双向互证：①官方《用量与额度》qwen3.6-plus 示例（入 8,349/缓存 40,794/出 573 tok × ¥2/¥0.2/¥12 = ¥0.0317328 ≈ 3.18 Credits）；
#           ②@mamaruo #247 忙时 4h 整点遥测（deepseek-v4.1-flash-1017 7,886,665 tok × ¥0.04/¥2/¥8 = ¥1.67926848 = 167.926848 Credits）。
# 新客首月半价（Lite ¥19.5、Essential ¥39.5，至 11-30）属一次性首购优惠，不入常设月费；
# 官方标「限时夜间折扣」（22:00-08:00 qwen3.8 4折、deepseek-v4 5折）无截止日，按临时活动规则留决策注不入主值；
# qwen4-max-preview（#240，11-25 24:00 下线、无独立按量标价且处于 0.8 折叠加态）留 research-only。
ALIYUN_TOKEN_TIERS = (
    ("aliyun_token_lite_cn", "阿里云百炼 Token Plan Lite (¥39)", 39, 6, 20_000, "新客首月¥19.5（至11-30）不计入常设月费"),
    ("aliyun_token_essential_cn", "阿里云百炼 Token Plan Essential (¥79)", 79, 10, 45_000, "新客首月¥39.5（至11-30）不计入常设月费"),
    ("aliyun_token_standard_cn", "阿里云百炼 Token Plan Standard (¥139)", 139, 18, 80_000, "附赠独立 Harness 权益不计入模型池"),
    ("aliyun_token_pro_cn", "阿里云百炼 Token Plan Pro (¥312)", 312, 43, 200_000, "2026-11-09 目录价由¥499降至¥312、额度由18万升至20万 Credits；附赠独立 Harness 权益不计入"),
)
ALIYUN_TOKEN_MODELS = (
    ("qwen4-max", 0.5, 10.0, 30.0, "千问实时推理标价不分区间（隐式/显式缓存命中¥0.5、输入¥10、输出¥30，显式缓存创建¥12.5不进标准负载）；11-25下线的 qwen4-max-preview（#240）分开留 research"),
    ("qwen3.8-max", 1.5, 12.0, 36.0, "千问实时推理标价不分区间（隐式缓存命中¥1.5、输入¥12、输出¥36）；官方「限时夜间折扣」22:00-08:00 享4折无截止日，留注不入主值"),
    ("qwen3.8-flash", 0.1, 0.8, 2.7, "千问实时推理标价不分区间（隐式缓存命中¥0.1、输入¥0.8、输出¥2.7）；官方「限时夜间折扣」22:00-08:00 享4折无截止日，留注不入主值"),
    ("deepseek-v4.1-flash", 0.04, 2.0, 8.0, "忙时（08:00-22:00）标价¥0.04/¥2/¥8（与 deepseek-v4.1-flash-1017 同价，#247 遥测逐位闭环）；闲时标价减半且另有无限时截止日的夜间5折说明，留注不叠加"),
    ("glm-5.3", 2.0, 8.0, 28.0, "千问实时推理标价不分区间（隐式缓存命中¥2、输入¥8、输出¥28）"),
)
ALIYUN_TOKEN_SOURCE = (
    "https://platform.qianwenai.com/docs/token-plan/personal/token-plan-personal-overview 官方四档 Credits；"
    "https://platform.qianwenai.com/docs/token-plan/token-plan-usage-quota 官方 Credits 示例；"
    "https://platform.qianwenai.com/docs/developer-guides/getting-started/model-prices 人民币三段价；"
    "aliyun-token-plan-credits-2026-11-11.json；aliyun-token-plan-adoption-round1-2026-11-21.json；"
    "mamaruo-qwen-tokenplan-lite-deepseek-v41-flash-1017-2026-11-19.json"
)


def aliyun_token_rows() -> list[tuple]:
    rows = []
    for pid, name, price_cny, intl_usd, credits, tier_note in ALIYUN_TOKEN_TIERS:
        worth_cny = credits / 100
        for model, cached, inp, out, model_note in ALIYUN_TOKEN_MODELS:
            blended_cny = blended(cached, inp, out)
            yi = round(worth_cny / blended_cny / 100, 3)
            is_verified = (pid == "aliyun_token_lite_cn" and model == "deepseek-v4.1-flash")
            conf = "high" if is_verified else "medium"
            verify_note = (
                "Lite×DeepSeek V4.1 Flash 双向闭环（#247）：18:00-22:00 忙时整点 7,886,665 tok（读7.354M/入0.479M/出0.053M）×忙时价=¥1.67926848，面板月额度+0.83963424%×20,000=167.926848 Credits，1 Credit=¥0.01 逐位成立（按20,000 Credits官方满池折标准负载，不用0.84%小段直接外推）"
                if is_verified else
                "借用官方 qwen3.6-plus 示例与 #247 双向闭环验证的 1 Credit=¥0.01 计费口径，池额与三段价取官方表值"
            )
            note = (
                f"新增{yi:g}亿：国内站月度{credits:,} Credits（=¥{worth_cny:g} 标价等值）÷统一标准负载混合价¥{blended_cny:.4g}/M；"
                f"{model_note}；{tier_note}；国际站同名档 ${intl_usd:g}/月同 Credits 池但美元模型单价未验证，按国内人民币口径计；"
                f"{verify_note}；耗尽即停不自动转按量；同套餐各模型额度不可相加"
            )
            rows.append((pid, name, price_cny, "CNY", model, yi, conf, ALIYUN_TOKEN_SOURCE, note))
    return rows


# OpenDesign Go：官方 $10/月 = 月度 $60 基础 Coding Plan credits（7 天窗 $15、5 小时窗 $5），
# 每模型按官方 credit multiplier 扣 credits：0.5× 模型同一份 credits 换 2 倍用量，4× 模型换 1/4。
# 饱和使用口径：单模型打满整月 credits → 月 token = min($220, $60 ÷ multiplier) ÷ 标准负载混合价。
# 卡片上的 $220 / $55 / $18 是 0.27×（Eco）档的等效上限：60÷0.27≈222→220、15÷0.27≈55、5÷0.27≈18，
# 不能再除以倍率（2026-11-24 维护者裁定；旧口径误把 $220 当基础池再除倍率，全部虚高 3.67×）。
# multiplier 与模型清单：https://open-design.ai/model-credits/（2026-11-23 抓取，11 款全量收录）。
# 列价（cached/input/output，USD/MTok）取 OpenDesign 云端目录价（2026-11-18 抓取、2026-11-23 逐行复核；
# GLM-5.3 Flash 在其目录为厂商价的一半），只用于把 credits 折成 token，不另作按量 API 行。
OPEN_DESIGN_PLAN = ("opendesign_go", "OpenDesign Go", 10, "USD", 60.0)
OPEN_DESIGN_CAP_USD = 220.0
OPEN_DESIGN_MODELS = (
    # (model, multiplier, cached, input, output, 采用说明)
    ("deepseek-v4.1-flash", 0.5, 0.006, 0.30, 1.20, "0.25× 谷价活动已于 2026-10-27 18:00（UTC+8）结束，按常设 0.5× 计"),
    ("deepseek-v4.1-flash-eco", 0.27, 0.006, 0.30, 1.20, "Eco 独立档 0.27×，三段价与 V4.1 Flash 相同"),
    ("minimax-m3.1-flash", 1.0, 0.015, 0.15, 0.60, "1× 基准"),
    ("mimo-v2.6-pro", 4.0, 0.0036, 0.435, 0.87, "4× 倍率，2026-11-18 由 1× 上调"),
    ("mimo-v2.6-flash", 4.0, 0.0028, 0.14, 0.28, "4× 倍率，2026-11-18 由 1× 上调"),
    ("deepseek-v4-pro", 1.0, 0.044, 1.32, 3.96, "1× 基准；DeepSeek 标准（峰时）价"),
    ("deepseek-v4-flash", 1.0, 0.014, 0.44, 1.32, "1× 基准；DeepSeek 标准（峰时）价"),
    ("glm-5.3-flash", 1.0, 0.015, 0.075, 0.25, "1× 基准；按 OpenDesign 目录价（$0.075/$0.25，为厂商价一半）"),
    ("kimi-k2.7-code", 1.0, 0.19, 0.95, 4.00, "1× 基准"),
    ("hy4-preview", 1.0, 0.042, 0.834, 2.501, "1× 基准"),
    ("deepseek-v4-flash-vision-exp", 1.0, 0.014, 0.44, 1.32, "1× 基准；V4 Flash 的实验视觉行"),
)
OPEN_DESIGN_SOURCE = (
    "https://open-design.ai/pricing/ 官方 $10/月、月度基础 $60 Coding Plan credits（7 天窗 $15、5 小时窗 $5），"
    "卡片 $220/$55/$18 为 0.27× 档的等效上限；https://open-design.ai/model-credits/ 官方 11 款模型 credit "
    "multiplier 与窗口规则；https://open-design.ai/cloud/workspace/models 云端目录（50 款，2026-11-23）；"
    "opendesign-go-round1-2026-11-23.json"
)


def open_design_rows() -> list[tuple]:
    rows = []
    pid, name, price, cur, credits = OPEN_DESIGN_PLAN
    for model, mult, cached, inp, out, extra in OPEN_DESIGN_MODELS:
        raw_usd = credits / mult
        usage_usd = min(OPEN_DESIGN_CAP_USD, raw_usd)
        blend = blended(cached, inp, out)
        yi = round(usage_usd / blend / 100, 3)
        cap_note = (f"（60÷{mult:g}={raw_usd:.2f}，触卡片上限 $220，按 220 计）"
                    if raw_usd > OPEN_DESIGN_CAP_USD else "")
        rows.append((
            pid, name, price, cur, model, yi, "medium", OPEN_DESIGN_SOURCE,
            f"新增{yi:g}亿：月基础池 ${credits:g} Coding Plan credits ÷ {mult:g}× 倍率 = "
            f"${raw_usd:g} 等效目录用量{cap_note} ÷ 统一标准负载混合价 ${blend:.6f}/MTok。"
            f"Go 是单一共享池（7 天窗 $15、5 小时窗 $5）；卡片上的 $220/$55/$18 是 0.27× 档的等效上限"
            f"（60÷0.27≈222→220、15÷0.27≈55、5÷0.27≈18），不能再除以倍率。{extra}。"
            f"证据：opendesign-go-round1-2026-11-23.json（2026-11-24 按维护者裁定校正池口径）"
        ))
    return rows


# MiniMax M Plan 国内/国际站 × DeepSeek V4.1 Flash / MiniMax M4 / MiniMax M3.1 Flash（2026-12-29 更新）：
# 四档 Go ¥49/年付¥490（1×）、Explore ¥119/¥1190（3×）、Build ¥469/¥4690（12×）、Scale ¥1299/¥12990（33×），
# 按 API 标价从共享周额度扣减；2026-12-27 四次 100pp 满周打空实测（minimax-m-plan-build-cn-global-round1-2026-12-27.json）
# 将 Build 锚由旧 2.3% 样本半价规则（¥234.5/周）升级为满周实测：
#   - MM01 Build CN Annual × DeepSeek V4.1 Flash（两整周 200pp，¥243.0 与 ¥251.4/周 → 均值 ¥247.2/周，0.527× 月费）；
#     工作日 09:00–12:00 / 14:00–18:00 北京时间 2× 忙时加价，无夜间 0.5× 折扣。
#   - MM02 Build Global ($132/月) × DeepSeek V4.1 Flash（100pp 满周，$69.138/周纯 DS、含 10 次 M4 为 $70.358/周，0.524×–0.533× 月费）；
#     同样严格执行北京时间工作日 2× 忙时加价。
#   - MM01 Build CN Annual × MiniMax M4（100pp 满周 2,996 次调用，日间 1× 基准 ¥251.84/周，0.537× 月费）；
#     第一方 M4 走日间 1×（09:00–23:00 CST）/ 夜间 0.5×（23:00–09:00 CST），无工作日 2× 忙时加价。
#   - MiniMax M3.1 Flash（正式名）：官方 CN 标价 ¥0.10/¥1.00/¥4.00（标准混合价 ¥0.142/MTok），按 MM01 日间 1× 共享周池派生（low）；
#     既有 6 条 minimax-m3.1-flash-preview 历史 raw 行保留不动。
MINIMAX_M_PLAN_DEEPSEEK_EVIDENCE = "deepseek-v41-flash-minimax-m-plan-step-plan-2026-12-24.json"
MINIMAX_M_PLAN_FULLBURN_EVIDENCE = "minimax-m-plan-build-cn-global-round1-2026-12-27.json"
MINIMAX_M_PLAN_DS_BUILD_WEEKLY_CNY = (243.0 + 251.4) / 2
MINIMAX_M_PLAN_DS_BUILD_MONTHLY_CNY = MINIMAX_M_PLAN_DS_BUILD_WEEKLY_CNY * MONTH_WEEKS
MINIMAX_M_PLAN_DS_GLOBAL_BUILD_WEEKLY_USD = 69.138
MINIMAX_M_PLAN_M4_BUILD_WEEKLY_CNY = 251.84
MINIMAX_M_PLAN_M4_BUILD_MONTHLY_CNY = MINIMAX_M_PLAN_M4_BUILD_WEEKLY_CNY * MONTH_WEEKS
MINIMAX_M_PLAN_SOURCE = (
    "https://platform.minimax.cn/docs/m-plan/faq；"
    "https://platform.minimax.cn/docs/m-plan/intro；"
    "https://platform.minimax.cn/docs/m-plan/off-peak-offer；"
    "https://platform.minimax.cn/docs/guides/pricing-paygo；"
    "https://www.minimax.cn/public/api/openplatform/charge/combo/products?biz_line=2&cycle_type=1&resource_package_type=7；"
    "https://www.minimax.cn/public/api/openplatform/charge/combo/products?biz_line=2&cycle_type=3&resource_package_type=7；"
    f"{MINIMAX_M_PLAN_DEEPSEEK_EVIDENCE}；"
    f"{MINIMAX_M_PLAN_FULLBURN_EVIDENCE}"
)
MINIMAX_M_PLAN_GLOBAL_SOURCE = (
    "https://platform.minimax.io/docs/m-plan/faq；"
    f"{MINIMAX_M_PLAN_FULLBURN_EVIDENCE}"
)
MINIMAX_M_PLAN_DEEPSEEK_TIERS = (
    ("go", "Go", 49, 490, 1),
    ("explore", "Explore", 119, 1190, 3),
    ("build", "Build", 469, 4690, 12),
    ("scale", "Scale", 1299, 12990, 33),
)


def minimax_m_plan_rows() -> list[tuple]:
    blend_ds_cny = blended(0.02, 1.0, 4.0)
    blend_ds_usd = blended(0.003, 0.15, 0.60)
    blend_m4_cny = blended(0.30, 5.0, 20.0)
    blend_m31_cny = blended(0.10, 1.0, 4.0)
    rows = []

    # 1. MiniMax M Plan CN × DeepSeek V4.1 Flash（16 行：4 档 × 月/年付 × 闲/忙时，由 MM01 200pp 满周实测锚更新）
    for tier, tier_name, monthly_cny, annual_cny, multiplier in MINIMAX_M_PLAN_DEEPSEEK_TIERS:
        monthly_worth = MINIMAX_M_PLAN_DS_BUILD_MONTHLY_CNY * multiplier / 12
        worth_s = f"{monthly_worth:.4f}".rstrip("0").rstrip(".")
        cost_ratio = monthly_worth / monthly_cny
        for annual in (False, True):
            price = annual_cny / 12 if annual else monthly_cny
            base_pid = f"minimax_m_plan_{tier}_cn" + ("_annual" if annual else "")
            base_label = f"MiniMax M Plan {tier_name} (CN{' Annual' if annual else ''})"
            for band, band_label, burn_mult in (("offpeak", "闲时", 1), ("peak", "忙时", 2)):
                yi = round(monthly_worth / (blend_ds_cny * burn_mult) / 100, 3)
                period_desc = (
                    "闲时 1×（工作日 09:00–12:00、14:00–18:00 北京时间之外，节假日除外；实测确认无夜间 0.5× 折扣）"
                    if burn_mult == 1 else
                    "忙时 2×（工作日 09:00–12:00、14:00–18:00 北京时间，节假日除外）"
                )
                billing_desc = (
                    f"年付¥{annual_cny}，月比较费=年费/12；需整年预付，不是按月售价；"
                    "假设同档年付与月付周池相同，不是一次发放全年 token。"
                    if annual else
                    f"月付常规价¥{monthly_cny}，沿用同档年付满周实测周池。"
                )
                if tier == "build" and annual:
                    conf = "high"
                elif tier == "build":
                    conf = "medium"
                else:
                    conf = "low"
                note = (
                    f"更新至{yi:g}亿（2026-12-29，MM01 200pp 满周实测升级旧半价锚）：M Plan {tier_name} 月付¥{monthly_cny} / 年付¥{annual_cny}，"
                    f"官方相对用量 Go 1×/Explore 3×/Build 12×/Scale 33×；MM01 Build 年付两整周 100% 纯 DeepSeek-Flash 打空"
                    f"（33,114 次调用：周1 ¥243.0、周2 ¥251.4，均值 ¥247.2/周＝月费 0.527×，较旧 ¥234.5 半价锚 +5.4%），"
                    f"折本档月 API-worth ¥988.8 × {multiplier}/12 = ¥{worth_s}（约为月费 {cost_ratio:.2f}×）；"
                    f"÷ DeepSeek 标准负载混合价 ¥{blend_ds_cny:.4f}/M（cached/input/output=¥0.02/¥1/¥4），{period_desc} → "
                    f"¥{blend_ds_cny * burn_mult:.4f}/M；月 ¥{worth_s} ÷ ¥{blend_ds_cny * burn_mult:.4f}/M = {yi:g}亿/月。{billing_desc}"
                    f"证据：{MINIMAX_M_PLAN_FULLBURN_EVIDENCE}；{MINIMAX_M_PLAN_DEEPSEEK_EVIDENCE}"
                )
                rows.append((f"{base_pid}_{band}", f"{base_label} {band_label}", price, "CNY",
                             "deepseek-v4.1-flash", yi, conf, MINIMAX_M_PLAN_SOURCE, note))

    # 2. MiniMax M Plan Build (Global) × DeepSeek V4.1 Flash（2 行：闲/忙时，MM02 100pp 满周实测）
    global_monthly_usd = MINIMAX_M_PLAN_DS_GLOBAL_BUILD_WEEKLY_USD * MONTH_WEEKS
    for band, band_label, burn_mult in (("offpeak", "闲时", 1), ("peak", "忙时", 2)):
        yi = round(global_monthly_usd / (blend_ds_usd * burn_mult) / 100, 3)
        period_desc = (
            "闲时 1×（北京时间工作日 09:00–12:00、14:00–18:00 之外）"
            if burn_mult == 1 else
            "忙时 2×（北京时间工作日 09:00–12:00、14:00–18:00，4 段 100pp 实测证实国际站同样执行北京时间 2× 忙时，wCV=2.56%）"
        )
        note = (
            f"新增{yi:g}亿（2026-12-29，MM02 100pp 满周实测，标准档，high）：国际站 M Plan Build $132/月，"
            f"2026-12-23~12-26 完整 100pp 打空（25,980 次 DeepSeek-Flash 占 99.96%，另有 10 次 M4 约 $1.22），"
            f"纯 DS 周池 ${MINIMAX_M_PLAN_DS_GLOBAL_BUILD_WEEKLY_USD:.3f}/周（月 ${global_monthly_usd:.2f}＝月费 0.524×/周；"
            f"含 10 次 M4 为 $70.358/周 → 闲时 291.34 亿留作对照），"
            f"÷ 国际站 DeepSeek 标准负载混合价 ${blend_ds_usd:.5f}/M（$0.003/$0.15/$0.60），{period_desc} → "
            f"${blend_ds_usd * burn_mult:.5f}/M＝{yi:g}亿/月。证据：{MINIMAX_M_PLAN_FULLBURN_EVIDENCE}"
        )
        rows.append((f"minimax_m_plan_build_global_{band}", f"MiniMax M Plan Build (Global) {band_label}", 132, "USD",
                     "deepseek-v4.1-flash", yi, "high", MINIMAX_M_PLAN_GLOBAL_SOURCE, note))

    # 3. MiniMax M Plan CN × MiniMax M4（16 行：4 档 × 月/年付 × 日间 1× / 夜间 0.5×，MM01 100pp 满周实测）
    for tier, tier_name, monthly_cny, annual_cny, multiplier in MINIMAX_M_PLAN_DEEPSEEK_TIERS:
        monthly_worth = MINIMAX_M_PLAN_M4_BUILD_MONTHLY_CNY * multiplier / 12
        worth_s = f"{monthly_worth:.4f}".rstrip("0").rstrip(".")
        cost_ratio = monthly_worth / monthly_cny
        for annual in (False, True):
            price = annual_cny / 12 if annual else monthly_cny
            base_pid = f"minimax_m_plan_{tier}_cn" + ("_annual" if annual else "")
            base_label = f"MiniMax M Plan {tier_name} (CN{' Annual' if annual else ''})"
            for band, band_label, burn_mult in (("day", "日间", 1.0), ("night", "夜间", 0.5)):
                yi = round(monthly_worth / (blend_m4_cny * burn_mult) / 100, 3)
                period_desc = (
                    "日间 1×（09:00–23:00 CST；实测确认无工作日 2× 忙时加价）"
                    if burn_mult == 1.0 else
                    "夜间 0.5×（23:00–09:00 CST；19 个 5pp 分箱实测套 0.5× 后 wCV 由 0.304 降至 0.0854，同池用量翻倍）"
                )
                billing_desc = (
                    f"年付¥{annual_cny}，月比较费=年费/12；需整年预付，不是按月售价；"
                    "假设同档年付与月付周池相同，不是一次发放全年 token。"
                    if annual else
                    f"月付常规价¥{monthly_cny}，沿用同档年付满周实测周池。"
                )
                if tier == "build" and annual:
                    conf = "high"
                elif tier == "build":
                    conf = "medium"
                else:
                    conf = "low"
                note = (
                    f"新增{yi:g}亿（2026-12-29，MM01 100pp 纯 M4 满周实测，标准档）：M Plan {tier_name} 月付¥{monthly_cny} / 年付¥{annual_cny}，"
                    f"官方相对用量 Go 1×/Explore 3×/Build 12×/Scale 33×；MM01 Build 年付 2026-12-17~12-18 完整 100pp 纯 MiniMax-M4 打空"
                    f"（2,996 次调用，含首读前 34 次 ¥2.50，日间基准 ¥251.84/周＝月费 0.537×；不含首读前 ¥249.34/周），"
                    f"折本档日间月 API-worth ¥1,007.36 × {multiplier}/12 = ¥{worth_s}（约为月费 {cost_ratio:.2f}×）；"
                    f"÷ 国内 M4 标准负载混合价 ¥{blend_m4_cny:.3f}/M（cached/input/output=¥0.30/¥5.00/¥20.00），{period_desc} → "
                    f"¥{blend_m4_cny * burn_mult:.3f}/M＝{yi:g}亿/月。{billing_desc}"
                    f"证据：{MINIMAX_M_PLAN_FULLBURN_EVIDENCE}"
                )
                rows.append((f"{base_pid}_{band}", f"{base_label} {band_label}", price, "CNY",
                             "minimax-m4", yi, conf, MINIMAX_M_PLAN_SOURCE, note))

    # 4. MiniMax M Plan CN × MiniMax M3.1 Flash 正式名（8 行：4 档 × 月/年付，按同共享周池日间 1× 基准派生；保留旧 preview 6 行不动）
    for tier, tier_name, monthly_cny, annual_cny, multiplier in MINIMAX_M_PLAN_DEEPSEEK_TIERS:
        monthly_worth = MINIMAX_M_PLAN_M4_BUILD_MONTHLY_CNY * multiplier / 12
        worth_s = f"{monthly_worth:.4f}".rstrip("0").rstrip(".")
        cost_ratio = monthly_worth / monthly_cny
        for annual in (False, True):
            price = annual_cny / 12 if annual else monthly_cny
            base_pid = f"minimax_m_plan_{tier}_cn" + ("_annual" if annual else "")
            base_label = f"MiniMax M Plan {tier_name} (CN{' Annual' if annual else ''})"
            yi = round(monthly_worth / blend_m31_cny / 100, 3)
            billing_desc = (
                f"年付¥{annual_cny}，月比较费=年费/12；需整年预付，不是按月售价；"
                "假设同档年付与月付周池相同，不是一次发放全年 token。"
                if annual else
                f"月付常规价¥{monthly_cny}。"
            )
            note = (
                f"新增{yi:g}亿（2026-12-29，同共享周池按正式标价派生，标准档，low）：M Plan {tier_name} 月付¥{monthly_cny} / 年付¥{annual_cny}，"
                f"沿用 MM01 Build 年付 100pp 实测日间 1× 共享周池（¥251.84/周，月 ¥1,007.36 × {multiplier}/12 = ¥{worth_s}，"
                f"约为月费 {cost_ratio:.2f}×），÷ 国内官方 M3.1 Flash 标价标准负载混合价 ¥{blend_m31_cny:.3f}/M"
                f"（cached/input/output=¥0.10/¥1.00/¥4.00）＝{yi:g}亿/月；保守按日间 1× 计（未单独实测 M3.1 Flash 是否享夜间 0.5×）；"
                f"保留 2026-10-01 的 6 条 minimax-m3.1-flash-preview 历史 raw 行作对照不改动。{billing_desc}"
                f"证据：{MINIMAX_M_PLAN_FULLBURN_EVIDENCE}；{MINIMAX_M_PLAN_DEEPSEEK_EVIDENCE}"
            )
            rows.append((base_pid, base_label, price, "CNY",
                         "minimax-m3.1-flash", yi, "low", MINIMAX_M_PLAN_SOURCE, note))

    if len(rows) != 42 or len({(r[0], r[4]) for r in rows}) != 42:
        raise ValueError("Expected exactly 42 unique MiniMax M Plan rows.")
    return rows


# ---- 订阅：(plan_id, plan_name, price, currency, served_model, monthly_yi, confidence, source, decision_note)
SUBS = [
    # OpenAI —— Sol 为 Terra/5.5 基准；Luna 改用 Plus 维护者面板实测，Pro 档按官方 10x/20x 推算（$100 档 2026-10-30 起由 5x 提为 10x）
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-5.6-sol", 6.16, "medium", "awesome-coding-plan 2026-07-30 实测", "未折算：样本无 token 分项（2026-07-30 实测只给 total），保留 raw"),
    ("chatgpt_pro_10x", "ChatGPT Pro 10x", 100, "USD", "gpt-5.6-sol", 61.6, "medium", "Plus × 官方 10x；chatgpt-pro-10x-round1-2026-10-30.json", "30.8→61.6亿：官方 $100 档倍率 5x→10x（2026-10-30 复核），Plus Sol 6.16×10；$200 档 20x 与 Pro 20x 各行不变；旧链 flat.json 写 38.9 与官方 5x 不符改 30.8，现随档位翻倍"),
    ("chatgpt_pro_20x", "ChatGPT Pro 20x", 200, "USD", "gpt-5.6-sol", CHATGPT_PRO20X_SOL_MONTHLY_YI, "high", "五源实测加权：Observatory 143.6×3 + 《财经》109×3 + 网关 139.5×2 + 健康周 131.2×2 + imon139 120×1；chatgpt-quotas-round5 / caijing-2026-08 / chatgpt-pro20x-gateway-measurement-2026-09-06", f"裁定 123.2（Plus×20 派生）→{CHATGPT_PRO20X_SOL_MONTHLY_YI:g} 亿加权值：权重沿用 Astra round14 惯例，派生值不入权仅对照；网关段间 108~154 亿、含两段 Astra 降权不剔除；健康周 7.87 亿=24%→131 亿；《财经》受控打满 109 亿为最低端；imon139 同帖口述「~30 亿/周」；文章 200 亿作废；未折算：五源加权、多数来源无 token 分项，保留 raw"),
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-5.6-luna", chatgpt_luna_monthly_yi(), "high", "维护者Plus面板：112,666,769 total tokens = 周额度约6%；chatgpt-luna-adoption-round6-2026-09-08.json；workload-conversion-round1-2026-09-30.json", f"75.11→{chatgpt_luna_monthly_yi():g}亿（2026-09-30 裁定带分项实测统一折算）：段 worth ${worth_usd(CHATGPT_PLUS_LUNA_SEGMENT, GPT56_LUNA_LIST):.4f}（cache 109.36M×$0.02＋入2.94M×$0.2＋出0.37M×$1.2）÷6%×4周＝${worth_usd(CHATGPT_PLUS_LUNA_SEGMENT, GPT56_LUNA_LIST)/0.06*4:.2f} ÷标准档混合价${blended(*GPT56_LUNA_LIST):.4f}/MTok；raw 口径 {chatgpt_luna_raw_monthly_yi():g} 留作对照。以下为原采用决策——旧120.12亿（Sol基准×统一credits价比19.5）→75.11亿：112,666,769÷6%×4周（原 raw 口径）；6%若为整数四舍五入，折算口径范围约65.2~77.0亿/月（raw 口径 69.33~81.94）；实测token构成为cache read 97.06%、普通输入2.61%、输出0.33%"),
    ("chatgpt_pro_10x", "ChatGPT Pro 10x", 100, "USD", "gpt-5.6-luna", chatgpt_luna_monthly_yi(10), "medium", "Plus Luna实测×官方10x；chatgpt-luna-adoption-round6-2026-09-08.json；chatgpt-pro-10x-round1-2026-10-30.json", "352.91→705.81亿：官方 $100 档倍率 5x→10x（2026-10-30），Plus Luna实测×10（2026-09-30 折算口径 70.58 随动）；非Pro 10x账号独立实测；更早旧链 600.6→375.56→352.91 为 5x 时期值"),
    ("chatgpt_pro_20x", "ChatGPT Pro 20x", 200, "USD", "gpt-5.6-luna", chatgpt_luna_monthly_yi(20), "medium", "Plus Luna实测×官方20x；GitHub #8社区美元等效旁证；chatgpt-luna-adoption-round6-2026-09-08.json", "旧2402.4亿→1502.22亿→1411.63亿：Plus Luna实测×官方20x（2026-09-30 折算口径 75.11→70.58 随动）；按截图实际token组成折公开API价，约$1073/周，与社区‘Luna x20不到$1200、Sol x20约$2000’同量级。美元等效仅作池比旁证，不直接换token"),
    # Astra —— 维护者Plus账号2026-09-11晚周窗26pt打满直测；Pro20x按round13同框簇挂点（8亿簇5条独立来源），$100档按Sol档间比例派生（2026-10-30 起为 10x）
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-6-astra", chatgpt_astra_monthly_yi(), "high", "维护者Plus面板：10,336,745 tokens(input+cache_read) = 周窗剩余26pt；chatgpt-astra-adoption-round7-2026-09-11.json", "新增1.59亿：10,336,745÷26%×4周；本次抽取未含output（Luna同法占0.33%，影响<1%）；26pt为取整读数差，范围约1.53~1.65亿；Plus定价页写明Astra为limited档（可加credits），直测的是实际消耗速率不受影响；round8发现Observatory现测Astra≈4.1×Sol，round7旧权重2×互证口径存疑，本值不依赖权重模型；round13新增Plus同框32~75M/周散布于1.28~3.0亿/月，与1.59亿同量级不改值；Pro20x已按round13挂点；未折算：抽取只含 input＋cache_read，缺 output 分项"),
    # GPT-6 Sol（9/22 新发）—— 维护者Plus账号2026-09-24本机Codex当日增量直测；只挂Plus，Pro 5x/20x不派生（裁定）
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-6-sol", chatgpt_sol6_monthly_yi(), "high", "维护者本机Codex实测：当日增量gpt-6-sol total 15,716,975 tokens（input 693,878/output 46,713含reasoning 14,925/cache_read 14,976,384，hit 95.57%）= 周额度约6%；chatgpt-gpt6sol-plus-round1-2026-09-24.json；workload-conversion-round1-2026-09-30.json", f"10.48→{chatgpt_sol6_monthly_yi():g}亿（2026-09-30 裁定带分项实测统一折算）：段 worth ${worth_usd(CHATGPT_PLUS_SOL6_SEGMENT, GPT6_SOL_LIST):.4f}（cache 14.98M×$0.2＋入0.69M×$2＋出0.05M×$10）÷6%×4周＝${worth_usd(CHATGPT_PLUS_SOL6_SEGMENT, GPT6_SOL_LIST)/0.06*4:.2f} ÷标准档混合价${blended(*GPT6_SOL_LIST):.3f}/MTok；raw 口径 {chatgpt_sol6_raw_monthly_yi():g} 留作对照。以下为原采用决策——新增{chatgpt_sol6_raw_monthly_yi():g}亿：15,716,975÷6%×4周（原 raw 口径）；6%为口述取整，5.5~6.5%折算口径对应10.15~12.00亿（raw 口径9.67~11.43）；$2/$10与AA页标价一致，cached 0.1×推定未见官方页；昨日77.8M无周%检查点不参与；Pro 5x/20x不派生（裁定只挂Plus）；榜分见scores-gpt6sol-round1-2026-09-24.json"),
    # GPT-6 Luna（9/22 新发）—— 维护者Plus账号本机Codex新一周周窗直测；round2（97%→91%，effort=max）取代 round1；只挂Plus，Pro 5x/20x不派生（沿Sol裁定）
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-6-luna", chatgpt_luna6_monthly_yi(), "high", "维护者本机Codex实测（effort=max）：新一周窗09-27 22:09 97%→09-28 20:44 91%增量全为gpt-6-luna total 137,648,446 tokens（input 3,129,683/output 757,355含reasoning 471,268/cache_read 133,761,408，hit 97.71%）；chatgpt-gpt6luna-plus-round2-2026-09-28.json", f"91.77→{chatgpt_luna6_monthly_yi():g}亿（2026-09-30 裁定带分项实测统一折算）：段 worth ${worth_usd(CHATGPT_PLUS_LUNA6_SEGMENT, GPT6_LUNA_LIST):.4f}（cache 133.76M×$0.01＋入3.13M×$0.1＋出0.76M×$0.5）÷6%×4周＝${worth_usd(CHATGPT_PLUS_LUNA6_SEGMENT, GPT6_LUNA_LIST)/0.06*4:.2f} ÷标准档混合价${blended(*GPT6_LUNA_LIST):.4f}/MTok；raw 口径 {chatgpt_luna6_raw_monthly_yi():g} 留作对照。以下为原采用决策——44.05→{chatgpt_luna6_raw_monthly_yi():g}亿：137,648,446÷6%×4周（原 raw 口径）；面板整数%读数Δpp5~7折算口径对应78.88~110.44亿（raw 口径78.66~110.12）；本周22.94M tok/pp≈round1合并样本11.01M的2.08×（standard段10.20M的2.25×），两侧取整区间不重叠，判为周池放大或effort计权变化（本周max、round1未记effort，两因果链不可区分）而非噪声；裁定新一周分开记，round1 44.05亿留作对照不合并不平均；段内gpt-5.6-luna累计205,934,189、6sol/astra均未动，6pp全归6-luna；Pro 5x/20x不派生（沿Sol裁定）；榜分沿用scores-gpt6luna-round1-2026-09-26.json"),
    # GPT-6.1 Sol —— 维护者Plus账号本机Codex周窗直测（剩余81%→50%，31pp，round1~round3三段拼合）；只挂Plus，Pro 5x/20x不派生（沿Sol裁定）；暂无榜分
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-6.1-sol", chatgpt_sol61_monthly_yi(), "high", "维护者本机 Codex，2026-11-09 周窗两条标准负载读数等权中点（旧 31pp / 8.70 亿不入权；整周 67% used 外推 2.151 亿、$38.47 已丢弃、不作输入）：日志 6 点 65%→71% 标准负载 4.08 亿、$73.17；7 点下降标准负载 3.50 亿、$62.71；local-samples-round1-2026-11-09.json", f"8.70→{chatgpt_sol61_monthly_yi():g}亿（2026-11-10）：两条标准负载周读数等权中点。旧 31pp / 8.70 亿不入权。整周按 67% used 外推的 2.151 亿、$38.47 已丢弃，不是输入。日志 6 点 65%→71%：4.08 亿、$73.17；7 点下降：3.50 亿、$62.71。中点周池 {chatgpt_sol61_weekly_standard_load_yi():g} 亿、${chatgpt_sol61_weekly_api_usd():.2f} ×{MONTH_WEEKS:g}周＝{chatgpt_sol61_monthly_yi():g} 亿/月。不采：旧 31pp 与 $25.77/67pp 合并的 8.09 亿，以及把 2.151 亿算进中点的 12.48 亿。Pro 5x/20x 不派生。证据：local-samples-round1-2026-11-09.json。以下为原决策——7.75→8.7亿（2026-09-30 裁定带分项实测统一折算，并入第三段60%→50%后整体重算）：段 worth ${worth_usd(CHATGPT_PLUS_SOL61_SEGMENT, GPT61_SOL_LIST):.4f}（cache 52.54M×$0.10＋入2.74M×$2＋出0.25M×$10）÷31%×4周＝${worth_usd(CHATGPT_PLUS_SOL61_SEGMENT, GPT61_SOL_LIST)/0.31*4:.2f} ÷标准档混合价${blended(*GPT61_SOL_LIST):.3f}/MTok；GPT-6.1 Sol 官方价 $0.10/$2/$10（learn.chatgpt.com credits 2.5/50/250 ÷25，cached=输入5%，取代先按 6-Sol $0.2 假设的 8.96亿；若仍按 6-Sol 价为 8.14亿留作对照）；raw 口径 {chatgpt_sol61_raw_monthly_yi():g} 留作对照。；疑点（2026-10-01 裁定先记录、按整段 81%→50% 采用）：第三段 60%→50% 每 1% $0.330，比前两段 $0.476/$0.473 低约 30%，10pp 整数读数取整（约 ±10%）不足以解释，原因未明。缓存读价经2026-10-01 确认：GPT-6.1 Sol $0.10、GPT-6 Sol $0.20。原采用决策——新增{chatgpt_sol61_raw_monthly_yi():g}亿：整段55,532,850÷31%×4周（=81%→65%段30,109,568÷16pp + 65%→60%段10,562,908÷5pp + 60%→50%段14,860,374÷10pp，三段边界拼合且分量逐项吻合）；面板整数%读数Δpp30~32折算口径对应8.43~8.99亿；截图标题82%/32pp起始读数经更正为81%；按6.1官方credits档反推周池1,071cr（$42.85），linux.do观察Plus约3,426cr/周与Pro20x同池Sol-worth÷20更接近5.6等价费率下的$119.6/周——订阅内计费率或池口径差异记入不确定性；分段密度（6.1价）：seg1 $0.476/pp、seg2 $0.473/pp、seg3 $0.330/pp；Pro 5x/20x不派生（沿Sol裁定）；暂无榜分，有分后补supplement"),
    # Pro20x Astra —— round12 因三源分歧2.7×暂不挂点；round13 维护者转交的同框批次（g5a/g8）+ sdmat 使 8 亿簇达 5 条独立来源，裁决收敛
    ("chatgpt_pro_20x", "ChatGPT Pro 20x", 200, "USD", "gpt-6-astra", CHATGPT_PRO20X_ASTRA_MONTHLY_YI, "medium", "8条实测源加权：Observatory 8.53、round10截图13.8、round13同框7.52、round14维护者面板10.0、msg7086 8.07、round14图4(2/3周)8.18、图2自述9.25、图3后台10.3亿/周；chatgpt-astra-round12/13/14", f"新增{CHATGPT_PRO20X_ASTRA_MONTHLY_YI:g}亿：周池{CHATGPT_PRO20X_ASTRA_WEEK_YI:g}亿×{MONTH_WEEKS:g}周——实测源按验证等级加权（面板同框/维护者面板/连续序列×3、自述份额×2、社区口述×1），round10的10%与档位经确认由不采改为入权；round14新口径：周池≈$1200~1500 list-worth（Astra），同池Sol $2200~2500，内部计权对Astra惩罚~1.9×；维护者自测≈32亿/月与lichengzhe网关21~23亿按裁定不入权，纯口述与仅下限源不进均值；隐含权重≈{CHATGPT_PRO20X_SOL_MONTHLY_YI/4/CHATGPT_PRO20X_ASTRA_WEEK_YI:.2f}×Sol；同源真实测量仍散布6.8~15.6亿/周，账号间池子可能本就不同，此值为加权中心而非普适常数；未折算：八源加权、多数来源无 token 分项"),
    # GPT-6.3 Astra（2026-12-11 发布，官方 Plus/Pro/Business 额度为 6.2 Astra 的 3×）——
    #   2026-12-27 维护者本机 Plus 零起点打满 5h 窗实测（5h 100%→0%、周 100%→84%）；Pro 10x / 20x 按严格官方 10× / 20× 派生（medium）
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-6.3-astra", chatgpt_astra63_monthly_yi(), "high",
     "维护者本机 Codex Desktop（xhigh，标准速度）零起点打满 5h 窗实测：272 次调用 total 34,405,158 tokens（input 386,388 / cache_read 33,937,928 命中 98.87% / output 80,842 含 reasoning 10,677，含 1 次 compaction 250,206 tok）= 5h 100pp / 周 16pp；chatgpt-gpt63astra-plus-maintainer-2026-12-27.json；https://openai.com/index/introducing-gpt-6-3-astra/；https://developers.openai.com/api/docs/models/gpt-6.3-astra.md",
     f"新增{chatgpt_astra63_monthly_yi():g}亿（2026-12-27 维护者整窗实测，标准档，high）：段 worth ${worth_usd(CHATGPT_PLUS_ASTRA63_SEGMENT, GPT63_ASTRA_LIST):.4f}（cache 33.94M×$0.40＋入0.39M×$8＋出0.08M×$40，最大单次输入 244,737 未触发 >272K 长上下文）÷16%＝周 ${worth_usd(CHATGPT_PLUS_ASTRA63_SEGMENT, GPT63_ASTRA_LIST)/CHATGPT_PLUS_ASTRA63_USED_FRACTION:.2f} ×{MONTH_WEEKS:g}周＝月 ${worth_usd(CHATGPT_PLUS_ASTRA63_SEGMENT, GPT63_ASTRA_LIST)/CHATGPT_PLUS_ASTRA63_USED_FRACTION*MONTH_WEEKS:.2f} ÷标准档混合价 ${blended(*GPT63_ASTRA_LIST):.3f}/MTok＝{chatgpt_astra63_monthly_yi():g}亿/月；周读数 16pp 四舍五入区间 15.5~16.5pp 对应 6.12~6.52亿（整点 15~17pp 对应 5.94~6.73亿），raw 口径 {chatgpt_astra63_raw_monthly_yi():g}亿留作对照。15 次周跳变点回归印证周池 ≈6.375×5h池；剔除开场前 80 秒 8 轮临时 gpt-6.1-terra 的纯 Astra 段（1%→16% 15pp）斜率周 $128.96（6.55亿/月）高度一致；Guardian 审核（49 次 2.18M）回归不显著。官方宣布 6.3 Astra 为 6.2 Astra 额度 3×，本值 ÷3 还原 6.2 Astra 约 $41.46/周（2.10亿/月），与 2026-11-09 实测 Plus 6.1 Sol $67.94/周 ÷ Astra 1.6× 计权精准交叉印证。"),
    ("chatgpt_pro_10x", "ChatGPT Pro 10x", 100, "USD", "gpt-6.3-astra", chatgpt_astra63_monthly_yi(10), "medium",
     "Plus GPT-6.3 Astra 实测 × 严格官方 10×；chatgpt-gpt63astra-plus-maintainer-2026-12-27.json；chatgpt-pro-10x-round1-2026-10-30.json",
     f"新增{chatgpt_astra63_monthly_yi(10):g}亿（2026-12-27，标准档，medium）：由维护者 Plus 整窗实测未舍入月池（$497.50 ÷ $0.788/MTok = 6.3134亿/月）按 OpenAI 订阅严格 10× 倍率派生；非 Pro 10x 账号独立实测，故标 medium。"),
    ("chatgpt_pro_20x", "ChatGPT Pro 20x", 200, "USD", "gpt-6.3-astra", chatgpt_astra63_monthly_yi(20), "medium",
     "Plus GPT-6.3 Astra 实测 × 严格官方 20×；chatgpt-gpt63astra-plus-maintainer-2026-12-27.json",
     f"新增{chatgpt_astra63_monthly_yi(20):g}亿（2026-12-27，标准档，medium）：由维护者 Plus 整窗实测未舍入月池（$497.50 ÷ $0.788/MTok = 6.3134亿/月）按 OpenAI 订阅严格 20× 倍率派生；非 Pro 20x 账号独立实测，故标 medium。"),
    # GPT-6.2 Astra —— 由 2026-12-27 Plus GPT-6.3 Astra 整窗实测 ÷ 官方宣布的 3× 额度倍率反向派生（Plus medium；Pro 10x / 20x 两级派生 low）
    ("chatgpt_plus", "ChatGPT Plus", 20, "USD", "gpt-6.2-astra", chatgpt_astra62_monthly_yi(), "medium",
     "Plus GPT-6.3 Astra 实测 ÷ 官方 3×；chatgpt-gpt63astra-plus-maintainer-2026-12-27.json；https://openai.com/index/introducing-gpt-6-3-astra/；https://developers.openai.com/api/docs/models/gpt-6.2-astra.md",
     f"新增{chatgpt_astra62_monthly_yi():.2f}亿（2026-12-30，标准档，medium）：OpenAI 官方宣布 ChatGPT Plus/Pro/Business 标速下 GPT-6.3 Astra 包含额度为 GPT-6.2 Astra 的 3×，且短上下文 API 标价持平（$0.40/$8/$40，标准档混合价 $0.788/MTok）；由 2026-12-27 维护者 Plus GPT-6.3 Astra 整窗实测未舍入月池（$497.50 ÷ $0.788/MTok = 6.3134亿/月）÷3 反向派生得 {chatgpt_astra62_monthly_yi():.2f}亿/月（周约 $41.46）。与 2026-11-09 实测 Plus 6.1 Sol $67.94/周 ÷ Astra 1.64× 计权交叉印证；非 6.2 Astra 独立实测，按官方倍率 × high 锚点标 medium。"),
    ("chatgpt_pro_10x", "ChatGPT Pro 10x", 100, "USD", "gpt-6.2-astra", chatgpt_astra62_monthly_yi(10), "low",
     "Plus GPT-6.3 Astra 实测 ÷ 官方 3× × 严格官方 10×；chatgpt-gpt63astra-plus-maintainer-2026-12-27.json；chatgpt-pro-10x-round1-2026-10-30.json",
     f"新增{chatgpt_astra62_monthly_yi(10):.2f}亿（2026-12-30，标准档，low）：由维护者 Plus GPT-6.3 Astra 整窗实测未舍入月池（$497.50 ÷ $0.788/MTok = 6.3134亿/月）÷ 官方 3×（6.3 相对 6.2）× OpenAI 订阅严格 10× 派生；经两级官方倍率派生且非 Pro 10x 账号独立实测，故标 low。"),
    ("chatgpt_pro_20x", "ChatGPT Pro 20x", 200, "USD", "gpt-6.2-astra", chatgpt_astra62_monthly_yi(20), "low",
     "Plus GPT-6.3 Astra 实测 ÷ 官方 3× × 严格官方 20×；chatgpt-gpt63astra-plus-maintainer-2026-12-27.json",
     f"新增{chatgpt_astra62_monthly_yi(20):.2f}亿（2026-12-30，标准档，low）：由维护者 Plus GPT-6.3 Astra 整窗实测未舍入月池（$497.50 ÷ $0.788/MTok = 6.3134亿/月）÷ 官方 3×（6.3 相对 6.2）× OpenAI 订阅严格 20× 派生；经两级官方倍率派生且非 Pro 20x 账号独立实测，故标 low。"),
    # Devin Max ($200/月) —— 2026-11-24 维护者确认周池统一按 $200/周（月 $800）重算；锚点为 2026-11-21 Gemini 4 Carbon（#251）。
    #   其余 6 款主力模型按 $800/月 ÷ 各模型所属负载档混合价派生（low），历史 2026-09 Astra/Opus 5.5 样本留注归档。
    ("devin_max", "Devin Max", 200, "USD", "gpt-6-astra", devin_max_pool_monthly_yi(blended(*GPT6_ASTRA_LIST)), "low",
     "由 Devin Max 共享周池 $200/周（月 $800，2026-11-21/24 维护者确认，锚点 gemini-4-carbon #251）按 GPT-6 Astra 标价 $1/$10/$50 折标准档；历史 2026-09-14 样本见 devin-usage-round4-2026-09-14.json；local-samples-round3-2026-11-21.json；https://docs.devin.ai/desktop/models；https://devin.ai/pricing",
     f"{devin_max_astra_monthly_yi():g}→{devin_max_pool_monthly_yi(blended(*GPT6_ASTRA_LIST)):g}亿（2026-11-24 裁定按 Devin Max 现行周池 $200/周重算，标准档，low）：周 $200×{MONTH_WEEKS:g}周＝月 $800 ÷ GPT-6 Astra 标准负载混合价 ${blended(*GPT6_ASTRA_LIST):.2f}/MTok（cache $1 / input $10 / output $50；docs.devin.ai/desktop/models TEAMS_TIER_PRO 核对）＝{devin_max_pool_monthly_yi(blended(*GPT6_ASTRA_LIST)):g}亿；假设共享池按 1× API 标价扣减，非本轮独立实测 → low。历史 2026-09-14 实测池（87pt 推周 $409.83 / 月 $1,639.31 折 {devin_max_astra_monthly_yi():g}亿，raw {devin_max_astra_raw_monthly_yi():g}亿，devin-usage-round4-2026-09-14.json）已过时留作对照。同套餐各模型共享周池不可相加；swe-2 桌面/CLI 不占额度；不改 devin_pro。证据：local-samples-round3-2026-11-21.json；issue #251。"),
    ("devin_max", "Devin Max", 200, "USD", "claude-opus-5.5", devin_max_pool_monthly_yi(blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-opus-5.5"], OPUS55_LIST[2])), "low",
     "由 Devin Max 共享周池 $200/周（月 $800，2026-11-21/24 维护者确认，锚点 gemini-4-carbon #251）按 Claude Opus 5.5 标价 cached $0.20 / 5m 写 $5 / out $20 折 Anthropic 档；历史 2026-09-23 样本见 devin-opus55-round1-2026-09-23.json；local-samples-round3-2026-11-21.json；https://docs.devin.ai/desktop/models；https://devin.ai/pricing",
     f"{devin_max_opus55_monthly_yi():g}→{devin_max_pool_monthly_yi(blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2])):g}亿（2026-11-24 裁定按 Devin Max 现行周池 $200/周重算，Anthropic 档，low）：周 $200×{MONTH_WEEKS:g}周＝月 $800 ÷ Opus 5.5 Anthropic 档混合价 ${blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]):.3f}/MTok（cache $0.20 / 5m 写 $5 / out $20；docs.devin.ai/desktop/models TEAMS_TIER_PRO 核对）＝{devin_max_pool_monthly_yi(blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2])):g}亿；假设共享池按 1× API 标价扣减，非本轮独立实测 → low。历史 2026-09-23 实测池（48pt 推周 $700.77 / 月 $2,803.06 折 {devin_max_opus55_monthly_yi():g}亿，raw {devin_max_opus55_raw_monthly_yi():g}亿，devin-opus55-round1-2026-09-23.json）已过时留作对照。同套餐各模型共享周池不可相加；swe-2 桌面/CLI 不占额度；不改 devin_pro。证据：local-samples-round3-2026-11-21.json；issue #251。"),
    # Gemini 4 Carbon —— 维护者指定周 API 等价 $200（issue #251），作 Devin Max $200/周共享池锚点。
    ("devin_max", "Devin Max", 200, "USD", "gemini-4-carbon", devin_max_carbon_monthly_yi(), "medium",
     "维护者本机 Devin Max（不是 Devin Pro）：2026-11-20 8:11 PM PT 周表 0%；2026-11-21 5:16 AM PT 7%、5:29 AM PT 9%、5:40 AM PT 仍 9%（其后 +$0.24）。采用周 API 等价 $200。Carbon High 在 7% 为 225 次 raw 52,911,702，在 9% 为 263 次 raw 65,021,830。TokenView prices.json：入 $2 / 出 $10 / 缓存读 $0.10 / 缓存写 $0。issue #251；local-samples-round3-2026-11-21.json；gemini-token-mix-round2-2026-11-27.json；https://devin.ai/pricing",
     f"24.24→{devin_max_carbon_monthly_yi():g}亿（2026-11-27/12-05 上调至 Gemini 94% 负载档，medium；原 90% 档 24.24亿与低缓存 85% 档 18.82亿留作对照）：首个 Devin Max × Gemini 4 Carbon 采用点，并作 Devin Max $200/周共享池锚点。维护者把周 API 等价定为 $200，不把 7% 与 9% 两次读数加权，也不取中点。Gemini 94% 负载档混合价 ${blended_gemini(*GEMINI_CARBON_LIST):.3f}/MTok（{GEMINI_MIX['cache']:.2f}×$0.10＋{GEMINI_MIX['input']:.3f}×$2＋{GEMINI_MIX['output']:.3f}×$10；TokenView prices.json，缓存写 $0，同 Google 11/30 前导入价）。周 {devin_max_carbon_weekly_tokens():,} token（{devin_max_carbon_weekly_tokens()/YI:.2f}亿）＝200÷0.254。×{MONTH_WEEKS:g}周＝{devin_max_carbon_monthly_tokens():,} token，未舍入 {devin_max_carbon_monthly_tokens()/YI:.3f}亿，round(..., 2) 存 {devin_max_carbon_monthly_yi():g}亿。订阅 USD/MTok 用月费 $200 除以 round 后的月 token，字段与其他行相同。不改 devin_pro。不替换 google_ai_pro_us × gemini-4-argon（{google_ai_pro_argon_monthly_yi():g}亿）与 gemini-4-neon（{google_ai_pro_neon_monthly_yi():g}亿）。不采：5:16 AM PT 的 7% 拉伸 API $14.08、周 $201.21（Carbon High 225 次，raw 52,911,702）；5:29 AM PT 的 9% 拉伸 API $17.20、周 $191.07（Carbon High 263 次，raw 65,021,830）；多出的 2 个百分点隐含 $155.55。基线 0% 在 2026-11-20 8:11 PM PT。5:40 AM PT 表仍是 9%，其间又多 $0.24。n=1、整数读数、周值由维护者指定 → medium。证据：local-samples-round3-2026-11-21.json；gemini-token-mix-round2-2026-11-27.json；issue #251。"),
    ("devin_max", "Devin Max", 200, "USD", "claude-sonnet-5.5", devin_max_pool_monthly_yi(blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-sonnet-5.5"], SONNET55_LIST[2])), "low",
     "由 Devin Max 共享周池 $200/周（月 $800，2026-11-21/24 维护者确认，锚点 gemini-4-carbon #251）按 Claude Sonnet 5.5 标价 cached $0.10 / 5m 写 $2.5 / out $10 折 Anthropic 档；local-samples-round3-2026-11-21.json；https://docs.devin.ai/desktop/models；https://devin.ai/pricing",
     f"新增{devin_max_pool_monthly_yi(blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5'], SONNET55_LIST[2])):g}亿（2026-11-24，Anthropic 档，low）：由 Devin Max 共享周池 $200/周 × {MONTH_WEEKS:g}周＝月 $800 ÷ Sonnet 5.5 Anthropic 档混合价 ${blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5'], SONNET55_LIST[2]):.4f}/MTok（cache $0.10 / 5m 写 $2.5 / out $10；docs.devin.ai/desktop/models TEAMS_TIER_PRO 核对）派生，round(..., 2) 存 {devin_max_pool_monthly_yi(blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5'], SONNET55_LIST[2])):g}亿。假设共享池按 1× API 标价扣减、非本模型独立实测 → low；同套餐各模型共享周池不可相加；不改 devin_pro。证据：local-samples-round3-2026-11-21.json；issue #251。"),
    ("devin_max", "Devin Max", 200, "USD", "claude-fable-5.2", devin_max_pool_monthly_yi(blended_anthropic(FABLE52_LIST[0], ANTHROPIC_CACHE_WRITE_5M["claude-fable-5.2"], FABLE52_LIST[2])), "low",
     "由 Devin Max 共享周池 $200/周（月 $800，2026-11-21/24 维护者确认，锚点 gemini-4-carbon #251）按 Claude Fable 5.2 标价 cached $0.20 / 5m 写 $10 / out $40 折 Anthropic 档；local-samples-round3-2026-11-21.json；https://docs.devin.ai/desktop/models；https://devin.ai/pricing",
     f"新增{devin_max_pool_monthly_yi(blended_anthropic(FABLE52_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-fable-5.2'], FABLE52_LIST[2])):g}亿（2026-11-24，Anthropic 档，low）：由 Devin Max 共享周池 $200/周 × {MONTH_WEEKS:g}周＝月 $800 ÷ Fable 5.2 Anthropic 档混合价 ${blended_anthropic(FABLE52_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-fable-5.2'], FABLE52_LIST[2]):.3f}/MTok（cache $0.20 / 5m 写 $10 / out $40；docs.devin.ai/desktop/models TEAMS_TIER_PRO 核对）派生，round(..., 2) 存 {devin_max_pool_monthly_yi(blended_anthropic(FABLE52_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-fable-5.2'], FABLE52_LIST[2])):g}亿。假设共享池按 1× API 标价扣减、非本模型独立实测 → low；同套餐各模型共享周池不可相加；不改 devin_pro。证据：local-samples-round3-2026-11-21.json；issue #251。"),
    ("devin_max", "Devin Max", 200, "USD", "gemini-4-neon", devin_max_pool_monthly_yi(blended_gemini(*GEMINI_NEON_LIST)), "low",
     "由 Devin Max 共享周池 $200/周（月 $800，2026-11-21/24 维护者确认，锚点 gemini-4-carbon #251）按 Gemini 4 Neon 标价 cached $0.15 / in $3 / out $15 折 Gemini 94% 负载档；local-samples-round3-2026-11-21.json；gemini-token-mix-round2-2026-11-27.json；https://docs.devin.ai/desktop/models；https://devin.ai/pricing",
     f"16.16→{devin_max_pool_monthly_yi(blended_gemini(*GEMINI_NEON_LIST)):g}亿（2026-11-27/12-05 上调至 Gemini 94% 负载档，low；原 90% 档 16.16亿与低缓存 85% 档 12.55亿留作对照）：由 Devin Max 共享周池 $200/周 × {MONTH_WEEKS:g}周＝月 $800 ÷ Gemini 4 Neon Gemini 94% 档混合价 ${blended_gemini(*GEMINI_NEON_LIST):.3f}/MTok（{GEMINI_MIX['cache']:.2f}×$0.15＋{GEMINI_MIX['input']:.3f}×$3＋{GEMINI_MIX['output']:.3f}×$15；docs.devin.ai/desktop/models TEAMS_TIER_PRO 与 Gemini Developer API 核对）派生，round(..., 2) 存 {devin_max_pool_monthly_yi(blended_gemini(*GEMINI_NEON_LIST)):g}亿。假设共享池按 1× API 标价扣减、非本模型独立实测 → low；同套餐各模型共享周池不可相加；不改 google_ai_pro_us 与 devin_pro。证据：local-samples-round3-2026-11-21.json；gemini-token-mix-round2-2026-11-27.json；issue #251。"),
    ("devin_max", "Devin Max", 200, "USD", "gpt-6.1-sol", devin_max_pool_monthly_yi(blended(*GPT61_SOL_LIST)), "low",
     "由 Devin Max 共享周池 $200/周（月 $800，2026-11-21/24 维护者确认，锚点 gemini-4-carbon #251）按 GPT-6.1 Sol 标价 cached $0.10 / in $2 / out $10 折标准档；local-samples-round3-2026-11-21.json；https://docs.devin.ai/desktop/models；https://devin.ai/pricing",
     f"新增{devin_max_pool_monthly_yi(blended(*GPT61_SOL_LIST)):g}亿（2026-11-24，标准档，low）：由 Devin Max 共享周池 $200/周 × {MONTH_WEEKS:g}周＝月 $800 ÷ GPT-6.1 Sol 标准档混合价 ${blended(*GPT61_SOL_LIST):.3f}/MTok（cache $0.10 / in $2 / out $10；docs.devin.ai/desktop/models TEAMS_TIER_PRO 核对）派生，round(..., 2) 存 {devin_max_pool_monthly_yi(blended(*GPT61_SOL_LIST)):g}亿。假设共享池按 1× API 标价扣减、非本模型独立实测 → low；同套餐各模型共享周池不可相加；不改 chatgpt_plus 与 devin_pro。证据：local-samples-round3-2026-11-21.json；issue #251。"),
    # Devin Pro ($20) × Sonnet 5.5 —— 维护者 Devin CLI 两个 /usage 检查点直测；首个 Pro 档 token+% 同框样本
    ("devin_pro", "Devin Pro", 20, "USD", "claude-sonnet-5.5", devin_pro_sonnet55_monthly_yi(), "medium",
     "维护者 Devin CLI /usage + /session-stats 双检查点（2026-10-31）：会话开始 Daily 0%/Weekly 47%，结束 Daily 13%/Weekly 53%；同一会话 in 321,872/out 41,557/cache_read 8,035,217 = 8,398,646 tok（8.4M，100% claude-sonnet-5.5 High）；devin-sonnet55-round1-2026-10-31.json；https://docs.devin.ai/admin/billing/self-serve Pro $20/月",
     f"新增{devin_pro_sonnet55_monthly_yi():g}亿（2026-10-31，Anthropic 档；首个 Devin Pro 档 token+% 同框样本）：段 worth ${devin_pro_sonnet55_segment_worth_usd():.4f}（cache读8.035M×$0.1＋非缓存输入0.322M×$2.5＋输出0.042M×$10；CLI 不单列 cache_create，按 Anthropic 档把非缓存输入按 5 分钟写价计）÷6%×{MONTH_WEEKS:g}周＝月${devin_pro_sonnet55_segment_worth_usd()/0.06*4:.2f} list-worth ÷ Anthropic 档混合价${blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5'], SONNET55_LIST[2]):.4f}/MTok；周窗 47%→53%（6pp）反推周池约139.98M、月约{devin_pro_sonnet55_raw_monthly_yi():g}亿 raw（原始total口径留作对照）；6pp为整数读数，±0.5pp对应约5.94~7.03亿；Daily 13pp反推日池64.6M、×7=452M/周>周池，日上限更宽松→饱和使用时周池为绑定约束，故按周窗入账、Daily仅作一致性旁证；非缓存输入若按普通输入价$2.0计得{devin_pro_sonnet55_monthly_yi(SONNET55_LIST[1]):g}亿不采；n=1单会话 → medium"),
    # Devin Pro ($20) × Haiku 5.5 —— 同账号同日第二个 /usage 双检查点，紧接 Sonnet 5.5 段、同一周窗
    ("devin_pro", "Devin Pro", 20, "USD", "claude-haiku-5.5", devin_pro_haiku55_monthly_yi(), "low",
     "维护者 Devin CLI /usage + /session-stats 双检查点（2026-10-31，紧接 Sonnet 5.5 段）：开始 Daily 13%/Weekly 53%，结束 Daily 17%/Weekly 55%；同一会话 in 1,076,726/out 531,852/cache_read 22,846,818 = 24,455,396 tok（Tokens by model：Haiku 5.5 Max 24M 98%、Compactor (Luna) 57k、Unknown 544k 2%）；devin-haiku55-round1-2026-10-31.json；https://docs.devin.ai/admin/billing/self-serve Pro $20/月",
     f"新增{devin_pro_haiku55_monthly_yi():g}亿（2026-10-31，Anthropic 档；Haiku 5.5 首个 token+% 同框样本）：段 worth ${devin_pro_haiku55_segment_worth_usd():.4f}（cache读22.847M×$0.01＋非缓存输入1.077M×$0.125＋输出0.532M×$0.5；≤100K 档价，>100K 统一 5×、对 worth 与混合价同比相消）÷2%×{MONTH_WEEKS:g}周＝月${devin_pro_haiku55_segment_worth_usd()/0.02*4:.2f} list-worth ÷ Anthropic 档混合价${blended_anthropic(*HAIKU55_LE100K):.6f}/MTok；周窗 53%→55%（2pp）反推周池约{devin_pro_haiku55_raw_monthly_yi()/MONTH_WEEKS:g}亿 raw、月约{devin_pro_haiku55_raw_monthly_yi():g}亿 raw（原始total口径留作对照）；2pp为整数读数，±0.5pp对应约{devin_pro_haiku55_monthly_yi()*2/2.5:.2f}~{devin_pro_haiku55_monthly_yi()*2/1.5:.2f}亿；Daily 13%→17%（4pp）反推日 worth 约$15.72、×7=周$110 远大于周池→日上限更宽松、周池绑定（与 Sonnet 段同结构）；同周窗池 worth 互证：本段约 $31.45/周 vs Sonnet 段 $33.73/周（差6.8%），按 Sonnet 锚比例派生约{devin_pro_sonnet55_monthly_yi()*blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5'], SONNET55_LIST[2])/blended_anthropic(*HAIKU55_LE100K):.2f}亿，与实测同量级；段内另有 Compactor (Luna) 57k 与 Unknown 544k（2%），若其计费且价高则 Haiku 实占 pp 更少、周池更大，本值偏保守；n=1单会话、2pp 分辨率粗 → low"),
    # Devin Pro ($20) × Muse Wonder —— 同账号同日第三个 /usage 双检查点，紧接 Haiku 5.5 段、同一周窗
    ("devin_pro", "Devin Pro", 20, "USD", "muse-wonder", devin_pro_muse_raw_monthly_yi(), "medium",
     "维护者 Devin CLI /usage + /session-stats 双检查点（2026-10-31，紧接 Haiku 5.5 段）：开始 Daily 17%/Weekly 55%，结束 Daily 47%/Weekly 70%；同一会话 in 141,745/out 44,428/cache_read 7,501,572 = 7,687,745 tok（Tokens by model：Muse Wonder High 7.7M 100%、Unknown 0）；devin-muse-wonder-round1-2026-10-31.json；https://docs.devin.ai/admin/billing/self-serve Pro $20/月",
     f"新增{devin_pro_muse_raw_monthly_yi():g}亿（2026-10-31，未折算/raw total；Muse Wonder 尚无已采用 API 标价）：7,687,745÷15%×{MONTH_WEEKS:g}周＝{devin_pro_muse_raw_monthly_yi():g}亿 raw、真实单价 $20/{devin_pro_muse_raw_monthly_yi()*100:.0f}M＝${20/(devin_pro_muse_raw_monthly_yi()*1e8)*1e6:.5f}/MTok；周窗 55%→70%（15pp）为三段中最大信号，±0.5pp对应约{devin_pro_muse_raw_monthly_yi()*15/15.5:.2f}~{devin_pro_muse_raw_monthly_yi()*15/14.5:.2f}亿；Daily 17%→47%（30pp）反推日池×7=周池×3.5，与前两段（3.23/3.50）同结构→周池绑定；本段实测负载 cache 97.6%/input 1.8%/output 0.58% 与标准档 97%/2.5%/0.5% 极接近，未折算与折算口径差 <2%；池 worth 互证：按前两段池约$32.6/周反推 Muse 混合价≈$0.64/MTok（仅旁证，不采用）；n=1单会话但15pp信号强 → medium"),
    # Devin Pro ($20) × Fable 5.1 —— 同账号同日第四个 /usage 双检查点，紧接 Muse Wonder 段、同一周窗
    ("devin_pro", "Devin Pro", 20, "USD", "claude-fable-5.1", devin_pro_fable51_monthly_yi(), "medium",
     "维护者 Devin CLI /usage + /session-stats 双检查点（2026-10-31，紧接 Muse Wonder 段）：开始 Daily 47%/Weekly 70%，结束 Daily 72%/Weekly 83%；同一会话 in 154,966/out 16,322/cache_read 4,295,480 = 4,466,768 tok（Tokens by model：Fable 5.1 High 4.5M 98%、Unknown 103k 2%）；devin-fable51-round1-2026-10-31.json；https://docs.devin.ai/admin/billing/self-serve Pro $20/月；https://platform.claude.com/docs/en/about-claude/pricing",
     f"新增{devin_pro_fable51_monthly_yi():g}亿（2026-10-31，Anthropic 档；Fable 5.1 首个 token+% 同框样本）：段 worth ${devin_pro_fable51_segment_worth_usd():.4f}（cache读4.295M×$0.25＋非缓存输入0.155M×$12.5＋输出0.016M×$50；非缓存输入按 Anthropic 档 5 分钟写价计）÷13%×{MONTH_WEEKS:g}周＝月${devin_pro_fable51_segment_worth_usd()/0.13*4:.2f} list-worth ÷ Anthropic 档混合价${blended_anthropic(FABLE51_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-fable-5.1'], FABLE51_LIST[2]):.3f}/MTok；周窗 70%→83%（13pp）反推周池 worth ${devin_pro_fable51_segment_worth_usd()/0.13:.2f}；raw total 口径 {devin_pro_fable51_raw_monthly_yi():g}亿留作对照；13pp ±0.5 对应约{devin_pro_fable51_monthly_yi()*13/13.5:.2f}~{devin_pro_fable51_monthly_yi()*13/12.5:.2f}亿；Daily 47%→72%（25pp）反推日池×7=周池×3.64，与前几段（3.23/3.50/3.50）同结构→周池绑定；池 worth 互证：本段 $29.44/周 略低于 Sonnet $33.73，若段内 Unknown 103k（2%）计费则 Fable 实占 pp 更少、本值偏保守；按 Sonnet 池反推约{devin_pro_sonnet55_monthly_yi()*blended_anthropic(0.1,2.5,10.0)/blended_anthropic(FABLE51_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-fable-5.1'], FABLE51_LIST[2]):.2f}亿，同量级；n=1单会话 → medium"),
    # Devin Pro ($20) × Opus 5.5 —— 2026-11-01 新周窗零起点干净样本（Daily/Weekly 均 0% 起）
    ("devin_pro", "Devin Pro", 20, "USD", "claude-opus-5.5", devin_pro_opus55_monthly_yi(), "high",
     "维护者 Devin CLI /usage + /session-stats 双检查点（2026-11-01，新周窗）：开始 Daily 0%/Weekly 0%（限流已重置），结束 Daily 56%/Weekly 28%；同一会话 in 849,951/out 82,888/cache_read 13,374,805 = 14,307,644 tok（Tokens by model：Opus 5.5 High 15M 100%）；devin-pro-opus55-round1-2026-11-01.json；https://docs.devin.ai/admin/billing/self-serve Pro $20/月；https://platform.claude.com/docs/en/about-claude/pricing",
     f"新增{devin_pro_opus55_monthly_yi():g}亿（2026-11-01，Anthropic 档；Devin Pro × Opus 5.5 首个零起点样本）：段 worth ${devin_pro_opus55_segment_worth_usd():.4f}（cache读13.375M×$0.2＋非缓存输入0.850M×$5＋输出0.083M×$20；非缓存输入按 Anthropic 档 5 分钟写价计）÷28%×{MONTH_WEEKS:g}周＝月${devin_pro_opus55_segment_worth_usd()/0.28*4:.2f} list-worth ÷ Anthropic 档混合价${blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]):.3f}/MTok；周窗 0%→28%（28pp）为项目最大单段信号之一，±0.5pp对应约{devin_pro_opus55_monthly_yi()*28/28.5:.2f}~{devin_pro_opus55_monthly_yi()*28/27.5:.2f}亿；raw total 口径 {devin_pro_opus55_raw_monthly_yi():g}亿留作对照；Daily 0%→56%（56pp）反推日池×7=周池×3.5，与 2026-10-31 四段（3.23/3.50/3.50/3.64）同结构→周池绑定；池 worth 互证：本段 ${devin_pro_opus55_segment_worth_usd()/0.28:.2f}/周，落在其余四段 $29.44~33.73 区间中部；零起点、100% 单模型、28pp → high"),
    # Devin Pro ($20) × Gemini 4 Neon —— 2026-11-26 两段连续 /usage 检查点（周 42%→48%→81%、日 0%→12%→76%），按 Gemini 94% 档折算
    ("devin_pro", "Devin Pro", 20, "USD", "gemini-4-neon", devin_pro_neon_monthly_yi(), "medium",
     "维护者 Devin CLI /usage + /session-stats 两段连续双检查点（2026-11-26，同一周窗）：①Daily 0%→12%、Weekly 42%→48%（6pp），in 233,424/out 13,529/cache_read 1,913,565 = 2,160,518 tok；②紧接 Daily 12%→76%、Weekly 48%→81%（33pp），in 792,467/out 126,708/cache_read 13,566,967 = 14,486,142 tok（Neon XHigh 99%、Compactor (Luna) 95k 1%）；devin-pro-neon-round1-2026-11-26.json、devin-pro-neon-round2-2026-11-26.json；gemini-token-mix-round2-2026-11-27.json；https://docs.devin.ai/admin/billing/self-serve Pro $20/月；https://ai.google.dev/gemini-api/docs/pricing",
     f"1.55→{devin_pro_neon_monthly_yi():g}亿（2026-11-27/12-05 上调至 Gemini 94% 负载档，medium；原 90% 档 1.55亿与低缓存 85% 档 1.21亿留作对照）：两段同周窗样本按百分点合并，list-worth 合计 ${devin_pro_neon_segment_worth_usd():.6f}（①读1.914M×$0.15＋入0.233M×$3＋出0.014M×$15＝$1.190242/6pp；②读13.567M×$0.15＋入0.792M×$3＋出0.127M×$15＝$6.313066/33pp）÷39pp×{MONTH_WEEKS:g}周＝月${devin_pro_neon_segment_worth_usd()/DEVIN_PRO_NEON_WEEKLY_FRACTION*MONTH_WEEKS:.2f} ÷ Gemini 94% 档混合价${blended_gemini(*GEMINI_NEON_LIST):.3f}/MTok；每 pp 两段 $0.19837 与 $0.19131（差3.6%），合并池 worth ${devin_pro_neon_segment_worth_usd()/DEVIN_PRO_NEON_WEEKLY_FRACTION:.2f}/周、两段可复现；周窗 42%→48%→81%（39pp），未舍入原值 ±1pp 对应约{_devin_pro_neon_monthly_yi_raw()*39/40:.2f}~{_devin_pro_neon_monthly_yi_raw()*39/38:.2f}亿；Daily 0%→12%→76%（76pp）反推日池×7=周池×3.59，与既有四段（3.23/3.50/3.50/3.64）同结构→周池绑定；两段合并缓存读取 93.0%（88.6% 与 93.7%），归入 Gemini 94% 负载档；第二段 Compactor (Luna) 95k（0.66%）按 Neon 价计入，对结果影响<0.7%；池 worth 仍低于同账号 Anthropic 四段 $29.44~33.73/周（约0.6~0.65×），指向 Devin 对 Gemini 折扣扣减或另有模型权重，按标价折算是保守下限，待官方费率确认；raw total 口径 {devin_pro_neon_raw_monthly_yi():g}亿留作对照；两段连续、约 99.4% Neon（含 95k Luna 压缩）、非零起点 39pp 且存在池 worth 差异 → medium"),
    # Factory Droid —— 维护者Max账号 /limits 周窗 1%→9% 两段增量直测；月＝2×周（30 天窗绑定）；Pro 另挂社区口述点（low），Plus 不派生
    ("droid_max", "Droid Max", 200, "USD", "claude-opus-5.5", droid_max_opus55_monthly_yi(), "medium", "维护者Factory Droid本机实测：周额度（7-day rolling）已用1%→5%段（xhigh）+35,598,616 tok、5%@08:13→9%@12:40段（high，新会话47f9711d）+36,567,946 tok，合计+72,166,562 tok全为claude-opus-5-5（auto 0增量；glm-5.3-flash +50,317 属Droid Core免费池不计）；合计分拆 in 793,017/out 375,172/cache_create 3,640,056/cache_read 67,311,924/thinking 46,393；droid-opus55-max-round1-2026-09-29.json；https://factory.ai/pricing Max $200/月", f"首个Factory Droid点，按devin_max×opus-5.5同口径折算：1→9合计负载 cache读93.27%/cache写5.04%/输入1.10%/输出0.52%/thinking0.06%（hit 93.82%）偏离标准档；按Opus 5.5标价 cached$0.2/写5m $5/in$4/out$20（thinking 46,393不计费，裁定；与factoryCredits 16,935,482≈worth÷$4×1.6对账一致）折段 worth ${droid_max_opus55_segment_worth_usd():.2f} ÷8%×{DROID_MONTH_WEEKS:g}（Factory 30天窗＝2×7天窗，2026-10-03裁定；原按×4周为50.52亿）＝月${droid_max_opus55_segment_worth_usd()/0.08*DROID_MONTH_WEEKS:.2f} list-worth ÷ Anthropic档混合价${blended_anthropic(0.2,5.0,20.0):.3f}/MTok＝{droid_max_opus55_monthly_yi():g}亿；1%/9%为取整读数，Δpp∈[7,9]对应约22.46~28.87亿；cache写按1h $8敏感性26.96亿不采；原始total口径72,166,562÷8%×{DROID_MONTH_WEEKS:g}＝{droid_max_opus55_raw_monthly_yi():g}亿（周池902,082,025 raw）留作对照；factoryCredits 16,935,482≈2.12亿credits/周；两段4pp各8.90M/9.14M tok每pp（差2.7%），effort仅影响速率；Factory另有5h与30天滚动窗，月额度以30天窗（＝2×周池）为绑定约束；Pro $20/Plus $100官方仅写约1/10、1/5 Max用量，不派生"),
    ("droid_pro", "Droid Pro", 20, "USD", "claude-opus-5.5", droid_pro_opus55_monthly_yi(), "low", "X @SnowyWar36965 社区口述（2026-09-28，维护者转交截图）：Droid Pro $20 跑 Claude Opus 5.5 小动画用掉 5h 窗约70%，帖主按等价 API 消耗折算 5h≈$15.4、周≈$45、月≈$160（Max 10x≈$154/$450/$1,600，约合 1.76/5.1/18 亿 token）；droid-pro-opus55-community-round1-2026-09-29.json；https://factory.ai/pricing Pro $20/月", f"帖主周 list-worth ${DROID_PRO_OPUS55_COMMUNITY_WORTH_USD['week']:g}×{DROID_MONTH_WEEKS:g}（Factory 30天窗＝2×7天窗，2026-10-03裁定）＝${DROID_PRO_OPUS55_COMMUNITY_WORTH_USD['week']*DROID_MONTH_WEEKS:g} ÷ Anthropic档混合价${blended_anthropic(0.2,5.0,20.0):.3f}/MTok＝{droid_pro_opus55_monthly_yi():g}亿（同 droid_max×opus-5.5 口径；帖主自带 token 列 18亿/$1,600≈$0.89/MTok 为其自身负载，不采）；帖主月值 ${DROID_PRO_OPUS55_COMMUNITY_WORTH_USD['month']:g}（{DROID_PRO_OPUS55_COMMUNITY_WORTH_USD['month']/blended_anthropic(0.2,5.0,20.0)/100:.2f}亿，原采用值）约为其周值3.56×，与30天窗＝2×周不符，不采；弱点：口述估算、无面板截图与 token 分拆、n=1、5h/周/月换算过程未公开 → low；对照：本机实测 Droid Max 月 worth ${droid_max_opus55_segment_worth_usd()/0.08*DROID_MONTH_WEEKS:,.2f} ÷ 官方约10× ＝ Pro 约${droid_max_opus55_segment_worth_usd()/0.08*DROID_MONTH_WEEKS/10:.2f}（{droid_max_opus55_segment_worth_usd()/0.08*DROID_MONTH_WEEKS/10/blended_anthropic(0.2,5.0,20.0)/100:.2f}亿），帖主值约为其 {DROID_PRO_OPUS55_COMMUNITY_WORTH_USD['week']*DROID_MONTH_WEEKS/(droid_max_opus55_segment_worth_usd()/0.08*DROID_MONTH_WEEKS/10):.2f}×"),
    # Google —— Antigravity 合池按 API worth 计权（官方机制）；round7 维护者本地实测补上首个周帽同框；
    #   2026-11-24 裁定在用 Gemini 订阅迁入独立 90% 负载档（geminiTokenMix），2026-11-27/12-05 进一步上调至 94% 档；待下架的 3.6 Flash 留低缓存 85% 档。
    ("google_ai_pro_us", "Google AI Pro", 19.99, "USD", "gemini-3.8-flash", google_ai_pro_monthly_yi(), "high", "issue #54（NTRYourWaifu）：agy /quota 每 5 分钟轮询周额度 %，三个周窗、只计 3.8 Flash ≥95% 区段，853.43M raw = +165.77pp；community-issues-round1-2026-09-29.json；维护者本地实测：B整段55.343M raw(cache45.69M/in9.26M/out0.40M)=周条+9.88%；gemini-weekly-round7-2026-09-21.json；workload-conversion-round1-2026-09-30.json；gemini-token-mix-round2-2026-11-27.json", f"31.34→{google_ai_pro_monthly_yi():g}亿（2026-11-27/12-05 上调至 Gemini 94% 负载档，混合价 ${blended_gemini(*GEMINI_FLASH_LIST):.4f}/MTok；原 90% 档 31.34亿与低缓存 85% 档 25.81亿留作对照）：两样本 worth 按百分点合并（本机B段 cache 45.69M/入9.26M/出0.40M＝${worth_usd(GOOGLE_PRO_B_SEGMENT, GEMINI_FLASH_LIST):.4f}＋#54 cache 695.70M/入146.25M/出11.48M＝${worth_usd(GOOGLE_PRO_ISSUE54_SEGMENT, GEMINI_FLASH_LIST):.3f}）÷175.65pp＝$1.23415/pp → 周$123.42×4周 ÷ Gemini 94% 负载档混合价${blended_gemini(*GEMINI_FLASH_LIST):.4f}/MTok；标准档口径 44.78亿不采；raw 口径 {google_ai_pro_raw_monthly_yi():g} 留作对照。以下为 2026-09-29 原采用决策（raw 口径）——22.41→20.70亿，2026-09-29 裁定：issue #54（agy /quota 每 5 分钟周额度 %，三个周窗，只计 3.8 Flash 占 95% 以上区段）853.43M raw = 周 +165.77 个百分点（单看 20.59），与维护者本机样本 55.343M = +9.88% 按百分点合并：(55.343+853.43)÷(9.88+165.77)＝5.1738M/pp ×100×4周＝20.70亿 raw。两样本 cache 命中均约 82.6%。worth 每 1% 约 $1.19~1.25，与 effort 无关。证据：community-issues-round1-2026-09-29.json；gemini-token-mix-round2-2026-11-27.json；原样本见 gemini-weekly-round 证据。"),
    ("google_ai_pro_us", "Google AI Pro", 19.99, "USD", "gemini-3.6-flash", google_ai_pro_36_monthly_yi(), "medium", "issue #55（NTRYourWaifu）：agy CLI 每 5 分钟轮询周额度 %，只计 3.6 Flash ≥95% 区段，95.60M raw = 周 +21.70pp；community-issues-round1-2026-09-29.json；workload-conversion-round1-2026-09-30.json", f"17.62→{google_ai_pro_36_monthly_yi():g}亿（2026-09-30 裁定带分项实测统一折算，低缓存档）：#55 段 worth ${worth_usd(GOOGLE_PRO_ISSUE55_SEGMENT, GEMINI_FLASH_LIST):.3f}（cache 78.32M×$0.075＋入14.95M×$0.75＋出2.33M×$3.75）÷21.70pp＝$1.19005/pp → 周$119.0×4周 ÷ 低缓存档$0.19125/MTok；raw 口径 17.62 留作对照。以下为 2026-09-29 原采用决策（raw 口径）——新增17.62亿，2026-09-29 裁定：issue #55（agy CLI，方法同 #54，只计 3.6 Flash 占 95% 以上区段）95.60M raw = 周 +21.70 个百分点 ×100×4周，cache 命中 84.0%。每 1% 标价美元约 $1.19，与 3.8 Flash 相同，支持 Google AI Pro 各模型共用按价额度池。样本仅 21.7 个百分点、单一投稿人 → medium。不派生 Ultra。证据：community-issues-round1-2026-09-29.json。"),
    # Gemini 4 Argon —— Pro 独立 weekly-only 周池的首个采用点；官方确认不与 3.8 Flash 合池（2026-10-15 论坛回复）
    ("google_ai_pro_us", "Google AI Pro", 19.99, "USD", "gemini-4-argon", google_ai_pro_argon_monthly_yi(), "low", "X @leo114119 推文截图（维护者提供）：第三方网关面板 Gemini 4 Argon·7天 已用 15.1%，网关统计 23 次调用（输入 109K／输出 75.1K 含推理 28K／缓存读 955K，命中率 90%）；gemini-argon-round1-2026-10-16.json；gemini-token-mix-round2-2026-11-27.json", f"0.85→{google_ai_pro_argon_monthly_yi():g}亿（2026-11-27/12-05 上调至 Gemini 94% 负载档，混合价 ${blended_gemini(*GEMINI_ARGON_LIST):.3f}/MTok；原 90% 档 0.85亿与低缓存 85% 档 0.66亿留作对照）：首个 Gemini 4 Argon 采用点。段 worth ${worth_usd(GOOGLE_PRO_ARGON_SEGMENT, GEMINI_ARGON_LIST):.4f}（cache 0.955M×$0.10＋入 0.109M×$2＋出 0.0751M×$10；引入价至 2026-11-30，其后 $0.2/$4/$20 须复核，输出含 thinking 与面板「推理计入输出」一致）÷15.1pp＝$0.0705/pp，周 worth $7.05×{MONTH_WEEKS:g}周 ÷ Gemini 94% 负载档混合价 ${blended_gemini(*GEMINI_ARGON_LIST):.3f}/MTok。官方论坛 2026-10-15 确认 Argon 为 Pro 独立 weekly-only 周池（无 5 小时条），不与 Gemini 3.8 Flash 合池；面板其余各池均 0%，23 次调用用量归 Argon 为推断。帖主反推周限约 $10 为取整上界——若推理 28K 在输出外另计则周 $8.90（1.40亿）。raw 口径 0.30亿、标准档口径 1.43亿留作对照不采；同套餐 Gemini 合池周 worth $123.42 的 1/17，与「少的可怜」一致。样本 15.1pp、单一推文、第三方网关面板 → low，待第二样本复核。证据：gemini-argon-round1-2026-10-16.json；gemini-token-mix-round2-2026-11-27.json。"),
    ("google_ai_pro_us", "Google AI Pro", 19.99, "USD", "gemini-4-neon", google_ai_pro_neon_monthly_yi(), "medium",
     "两段独立账号 Antigravity 实测按百分点合池（共 109pp、1,158 次调用、raw 250,266,508）：(1) 维护者本机 #248（2026-11-20 7:51 AM–6:40 PM PT，周剩 100%→63% = 37pp，277 次纯 Neon，入 6,657,933 / 出 287,026 / 缓存读 49,013,359 / 写 0，raw 55,958,318，命中 88.04%，worth $31.63）；(2) 社区样本 #279（some-du6e，2026-12-01 21:31Z–12-03 01:00Z，agy /quota 周剩 72%→0% = 72pp，881 次 Neon 占 raw 99.98%，入 7,985,105 / 出 826,119 / 缓存读 185,496,966 / 写 0，raw 194,308,190，命中 95.87%，worth $64.17）；issue #248；issue #279；local-samples-round2-2026-11-20.json；google-ai-pro-neon-community-issue279-2026-12-02.json；gemini-token-mix-round2-2026-11-27.json",
     f"8.98→{google_ai_pro_neon_monthly_yi():g}亿（2026-12-07 合并社区样本 #279 72pp 与维护者 #248 37pp 至 109pp，Gemini 94% 负载档，medium；原 #248 单段 94% 档 8.98亿、90% 档 6.91亿与低缓存 85% 档 5.36亿留作历史）：两段独立账号按百分点合池，总 worth ${google_ai_pro_neon_worth_usd():.6f}（#248 37pp ${google_ai_pro_neon_r2_worth_usd():.6f} → 周 ${google_ai_pro_neon_r2_worth_usd()/GOOGLE_PRO_NEON_R2_WEEKLY_PP*100:.2f}；#279 72pp ${google_ai_pro_neon_issue279_worth_usd():.6f} → 周 ${google_ai_pro_neon_issue279_worth_usd()/GOOGLE_PRO_NEON_ISSUE279_WEEKLY_PP*100:.2f}，差 4.2%）÷{GOOGLE_PRO_NEON_WEEKLY_PP:g}pp＝${google_ai_pro_neon_weekly_worth_usd():.5f}/周（与 2026-12-05 前同口径 Ultra 20x #258 实测 $1,751.72/周吻合至 19.93×、Ultra 5x 208pp $536.15/周为 6.10×；12-05 后 Ultra 5x/20x 切至新池 ${google_ai_ultra_5x_neon_weekly_worth_usd():.2f} / ${google_ai_ultra_20x_neon_weekly_worth_usd():,.2f}/周，Pro 尚无 12-05 后新样本，先维持原值待复核）。Gemini 94% 负载档混合价 ${blended_gemini(*GEMINI_NEON_LIST):.3f}/MTok（{GEMINI_MIX['cache']:.2f}×$0.15＋{GEMINI_MIX['input']:.3f}×$3＋{GEMINI_MIX['output']:.3f}×$15；High 与 XHigh 同价，缓存写 0）。周 {google_ai_pro_neon_weekly_tokens():,} token（{google_ai_pro_neon_weekly_tokens()/YI:.3f}亿）×{MONTH_WEEKS:g}周＝{round(google_ai_pro_neon_weekly_worth_usd()*MONTH_WEEKS/blended_gemini(*GEMINI_NEON_LIST)*1e6):,} token，未舍入 {google_ai_pro_neon_weekly_worth_usd()*MONTH_WEEKS/blended_gemini(*GEMINI_NEON_LIST)*1e6/YI:.3f}亿，round(..., 2) 存 {google_ai_pro_neon_monthly_yi():g}亿。单段对照：仅 #248 为 8.98亿、仅 #279 为 9.36亿；#279 起点两次读数 72%/71%（按 71pp 合池 108pp 为 {google_ai_pro_neon_worth_usd()/108*100*MONTH_WEEKS/blended_gemini(*GEMINI_NEON_LIST)*1e6/YI:.2f}亿），合池 ±1pp 对应 {google_ai_pro_neon_worth_usd()/110*100*MONTH_WEEKS/blended_gemini(*GEMINI_NEON_LIST)*1e6/YI:.2f}~{google_ai_pro_neon_worth_usd()/108*100*MONTH_WEEKS/blended_gemini(*GEMINI_NEON_LIST)*1e6/YI:.2f}亿。不替换 google_ai_pro_us × gemini-4-argon（{google_ai_pro_argon_monthly_yi():g}亿）。Ultra 5x × Neon（round8 352.39pp）与 Ultra 20x × Neon（round8 200pp）均另由独立实测采用。raw 周 {google_ai_pro_neon_raw_week_tokens():,}（月 {google_ai_pro_neon_raw_week_tokens()*MONTH_WEEKS/YI:.2f}亿）留作对照不采。50% 周帽不套。#279 终点跑至 0%（在途请求可能略抬高 token）、无中间轮询曲线且无截图入库 → 维持 medium。证据：local-samples-round2-2026-11-20.json；google-ai-pro-neon-community-issue279-2026-12-02.json；gemini-token-mix-round2-2026-11-27.json；local-samples-round8-2026-12-20.json；issue #248；issue #279。"),
    ("google_ai_pro_us", "Google AI Pro", 19.99, "USD", "gemini-4-helium", google_ai_pro_helium_monthly_yi(), "low",
     "由同套餐 google_ai_pro_us × gemini-4-neon 周基准（109pp 合池 $87.89/周）按同池 1:2 官方标价与独立 Gemini Helium 90% 负载档派生；同池机制与缓存档依据维护者本机脱敏核验（Sample C 5h 干净窗 W2a $138.27 vs 纯 Neon W1a $137.65，全周 52.39% 推 $580.13/周，全量 Antigravity 1,794 次 Helium 缓存占比 90.29%）；local-samples-round7-2026-12-19.json；local-samples-round2-2026-11-20.json；google-ai-pro-neon-community-issue279-2026-12-02.json",
     f"新增 {google_ai_pro_helium_monthly_yi():.2f}亿（2026-12-19 派生，独立 Gemini Helium 90% 负载档，low）：沿用 google_ai_pro_us × gemini-4-neon 已采用 109pp 周池 ${google_ai_pro_neon_weekly_worth_usd():.5f}/周 × {MONTH_WEEKS:g}周 ÷ Gemini Helium 90% 负载档混合价 ${blended_gemini_helium(*GEMINI_HELIUM_LIST):.4f}/MTok（{GEMINI_HELIUM_MIX['cache']:.2f}×$0.075＋{GEMINI_HELIUM_MIX['input']:.3f}×$1.5＋{GEMINI_HELIUM_MIX['output']:.3f}×$7.5；扁平 1M 上下文无 >200k 2× 倍率，恰好为 Neon 官方价 1:2）。周 {google_ai_pro_helium_weekly_tokens():,} token（{google_ai_pro_helium_weekly_tokens()/YI:.3f}亿）×{MONTH_WEEKS:g}周＝{google_ai_pro_helium_monthly_tokens():,} token，未舍入 {google_ai_pro_helium_monthly_tokens()/YI:.3f}亿，round(..., 2) 存 {google_ai_pro_helium_monthly_yi():.2f}亿。与 Neon 94% 档（{google_ai_pro_neon_monthly_yi():.2f}亿，${blended_gemini(*GEMINI_NEON_LIST):.3f}/MTok）实际倍率 {blended_gemini(*GEMINI_NEON_LIST)/blended_gemini_helium(*GEMINI_HELIUM_LIST):.2f}×（而非标价 2.00×）。同套餐各模型共用 Gemini 周池不可相加；非 Pro 档 Helium 独立实测 → low。证据：local-samples-round7-2026-12-19.json。"),
    ("google_ai_ultra_5x_us", "Google AI Ultra 5x", 99.99, "USD", "gemini-3.8-flash", round(google_ai_pro_monthly_yi() * 5, 2), "low", "官方：Ultra $100 = 5× Pro token worth（antigravity.google/blog 2026-05-19）；gemini-token-mix-round2-2026-11-27.json", f"156.7→{google_ai_pro_monthly_yi()*5:g}亿（2026-11-27/12-05 随 Pro 3.8 Flash 上调至 Gemini 94% 负载档 31.34→{google_ai_pro_monthly_yi():g}亿联动）：Pro采用值×官方worth倍率5；LLMDevs Ultra~5.0B/周同量级旁证；非独立实测"),
    ("google_ai_ultra_5x_us", "Google AI Ultra 5x", 99.99, "USD", "gemini-4-neon", google_ai_ultra_5x_neon_monthly_yi(), "high",
     "维护者本机 2026-12-05 换池后四段独立完成周窗按百分点合池（共 352.39pp、23,376 次调用、raw 5,078,414,811，跨两个独立 Google AI Ultra 5x $99.99/月账号，纯本地订阅经维护者确认，与 Pro #248 及 Ultra 20x 分开）：(1) Account B W1（12-05 19:44–12-07 11:22 PT，HTTP 429 周打空 100pp，7,494 次，raw 1,627,820,493，命中 95.65%，worth $570.50）；(2) Account A W1（12-08 08:20–12-12 15:50 PT，HTTP 429 周打空 100pp，7,148 次，raw 1,673,722,687，命中 95.99%，worth $557.31）；(3) Account B W2（round7 Sample C，12-12 19:44–12-19 09:38 PT，API 精确 52.392972pp，3,747 次含 467 次 Helium，raw 737,383,023，命中 93.91%，worth $303.95 → 周 $580.13）；(4) Account A W2（12-14 03:52–12-19 19:25 PT，HTTP 429 周打空 100pp 且 12-20 00:30 PT 面板剩 0%，4,987 次含 173 次 Helium 与 19 次 Hydrogen，raw 1,039,488,608，命中 90.60%，worth $567.47）；local-samples-round8-2026-12-20.json；local-samples-round7-2026-12-19.json；gemini-token-mix-round2-2026-11-27.json",
     f"56.29→{google_ai_ultra_5x_neon_monthly_yi():.2f}亿（2026-12-20 切换至 2026-12-05 换池后四段 352.39pp 合池，Gemini 94% 负载档，high；12-05 前旧池 208pp 56.29亿与早期 #263 90% 档 43.06亿留作历史）：12-05 01:06–13:51 PT 间三个本地账号周重置点同步重锚，Ultra 5x 由旧池 $536.15 升至 $567.33/周（+5.8%）、Ultra 20x 升至 $2,285.53/周（+30.5%），两档比值回归精确 4.03×，故新池不与 12-05 前样本混池。四段完成周窗按百分点合池，总 worth ${google_ai_ultra_5x_neon_worth_usd():,.6f}（B W1 100pp $570.50；A W1 100pp $557.31；B W2 52.392972pp $303.95 → 周 $580.13；A W2 100pp $567.47；Neon 占 98.37%、Helium 1.61%、Hydrogen 0.03%，段间 CV 1.6%）÷{GOOGLE_ULTRA5X_NEON_WEEKLY_PP:.6f}pp＝${google_ai_ultra_5x_neon_weekly_worth_usd():.5f}/周（1/4.03 倍 Ultra 20x，6.45× 12-05 前 Pro Neon 周 $87.89）。Gemini 94% 负载档混合价 ${blended_gemini(*GEMINI_NEON_LIST):.3f}/MTok（{GEMINI_MIX['cache']:.2f}×$0.15＋{GEMINI_MIX['input']:.3f}×$3＋{GEMINI_MIX['output']:.3f}×$15）。周 {google_ai_ultra_5x_neon_weekly_tokens():,} token（{google_ai_ultra_5x_neon_weekly_tokens()/YI:.3f}亿）×{MONTH_WEEKS:g}周＝{google_ai_ultra_5x_neon_monthly_tokens():,} token，未舍入 {google_ai_ultra_5x_neon_monthly_tokens()/YI:.3f}亿，round(..., 2) 存 {google_ai_ultra_5x_neon_monthly_yi():.2f}亿。按美元计池实证：Account A W1 命中 95.99% 跑出 16.74亿 raw、W2 命中 90.60% 仅 10.39亿 raw（raw 差 38%），而周 API 等价仅差 1.8%（$557.31 vs $567.47）。精确浮点 API 旁证（12-20 00:04:45–00:29:45 PT，25 分钟零报错 274 次调用 $18.78）：5h +12.669504pp / Weekly +3.167379pp（精确 4.000000×）推 $148.25/5h / $592.98/周，同窗 5h 满段 16.090858pp 推 $148.47/5h / $593.90/周，W3 进行中 11.590803pp 推 $596.05/周（不入主值）。敏感性对照不采：并入 W3 进行中（363.98pp）59.66亿、剔除报错调用（200 次 / $27.76）58.73亿、计入 A W2 429 尾单（21 次 / $3.81）59.68亿、raw 周 {google_ai_ultra_5x_neon_raw_week_tokens():,}（月 {google_ai_ultra_5x_neon_raw_week_tokens()*MONTH_WEEKS/YI:.2f}亿）。跨两账号四段 352.39pp（含三次 100pp 完整打空）、段间收敛 CV 1.6% 且经精确浮点 API 增量复核 → high。证据：local-samples-round8-2026-12-20.json；local-samples-round7-2026-12-19.json；gemini-token-mix-round2-2026-11-27.json。"),
    ("google_ai_ultra_5x_us", "Google AI Ultra 5x", 99.99, "USD", "gemini-4-helium", google_ai_ultra_5x_helium_monthly_yi(), "medium",
     "由同套餐 google_ai_ultra_5x_us × gemini-4-neon 换池后周基准（352.39pp 合池 $567.33/周，high）按同池 1:2 官方标价与独立 Gemini Helium 90% 负载档派生，并经维护者本机双轮脱敏核验：(1) round7 Sample C W2a 90% Helium 5h 干净窗 12.31% 推 $138.27/5h vs 纯 Neon W1a $137.65/5h；(2) round8 12-20 同步 25 分钟精确浮点增量（69.6% Helium 价值，274 次零报错，5h +12.669504pp / Weekly +3.167379pp = 精确 4.000000×）推 $148.25/5h / $592.98/周，完整 5h（62.3% Helium）推 $148.47/5h / $593.90/周；(3) 分会话长度缓存审计（2,908 次 Helium / 481.7M raw 总缓存 90.50%，≥80 次长会话 91.35% vs Neon 95.82%）；local-samples-round8-2026-12-20.json；local-samples-round7-2026-12-19.json",
     f"86.65→{google_ai_ultra_5x_helium_monthly_yi():.2f}亿（2026-12-20 随 Ultra 5x × Neon 12-05 换池后 352.39pp 基准联动，独立 Gemini Helium 90% 负载档，medium；原 12-05 前 208pp 86.65亿留作历史）：沿用 google_ai_ultra_5x_us × gemini-4-neon 已采用 352.39pp 周池 ${google_ai_ultra_5x_neon_weekly_worth_usd():.5f}/周 × {MONTH_WEEKS:g}周 ÷ Gemini Helium 90% 负载档混合价 ${blended_gemini_helium(*GEMINI_HELIUM_LIST):.4f}/MTok（{GEMINI_HELIUM_MIX['cache']:.2f}×$0.075＋{GEMINI_HELIUM_MIX['input']:.3f}×$1.5＋{GEMINI_HELIUM_MIX['output']:.3f}×$7.5）。周 {google_ai_ultra_5x_helium_weekly_tokens():,} token（{google_ai_ultra_5x_helium_weekly_tokens()/YI:.3f}亿）×{MONTH_WEEKS:g}周＝{google_ai_ultra_5x_helium_monthly_tokens():,} token，未舍入 {google_ai_ultra_5x_helium_monthly_tokens()/YI:.3f}亿，round(..., 2) 存 {google_ai_ultra_5x_helium_monthly_yi():.2f}亿（与 Neon 94% 档 {google_ai_ultra_5x_neon_monthly_yi():.2f}亿 实际倍率 {blended_gemini(*GEMINI_NEON_LIST)/blended_gemini_helium(*GEMINI_HELIUM_LIST):.2f}×）。同池反事实双重检验：round7 W2a 90% Helium 扁平 1× 得 $138.27/5h（vs Neon 1:1 $262.80、>200k 2× $209.11）；round8 25 分钟 69.6% Helium 零报错增量扁平 1× 得 $592.98/周（vs Neon 1:1 $1,005.63、>200k 2× $904.22），均证伪 1:1 与 >200k 倍率。分会话长度审计确认 Helium 90% 档非短会话伪影（全部 90.50%、≥10M raw 会话 90.89%、≥80 次长会话 91.35% vs Neon 95.82%）。单看 Sample C 全周（$580.13/周）为 93.76亿/月，并入 W3 进行中为 91.84亿/月（留作对照不单采）。因尚缺纯 Helium 大样本整周打空复核，维持 medium。同套餐各模型共用 Gemini 周池不可相加。证据：local-samples-round8-2026-12-20.json；local-samples-round7-2026-12-19.json。"),
    ("google_ai_ultra_20x_us", "Google AI Ultra 20x", 199.99, "USD", "gemini-3.8-flash", round(google_ai_pro_monthly_yi() * 20, 2), "low", "官方：Ultra $200 = 20× Pro token worth（antigravity.google/blog 2026-05-19）；gemini-token-mix-round2-2026-11-27.json", f"626.8→{google_ai_pro_monthly_yi()*20:g}亿（2026-11-27/12-05 随 Pro 3.8 Flash 上调至 Gemini 94% 负载档 31.34→{google_ai_pro_monthly_yi():g}亿联动）：Pro采用值×官方worth倍率20；非独立实测"),
    ("google_ai_ultra_20x_us", "Google AI Ultra 20x", 199.99, "USD", "gemini-4-neon", google_ai_ultra_20x_neon_monthly_yi(), "high",
     "维护者本机 2026-12-05 换池后连续两整周 100% 打空实测按百分点合池（共 200pp、54,207 次调用、raw 12,733,442,256，单一 Google AI Ultra 20x $199.99/月账号，覆盖全部本地 Antigravity 数据根并按 response ID 全局去重，纯本地订阅经维护者确认）：(1) Account E W1（12-05 13:52–12-10 19:21 PT，HTTP 429 周打空 100pp，24,774 次，raw 6,157,979,176，命中 94.98%，worth $2,244.71，Neon 占 99.92%）；(2) Account E W2（12-12 13:52–12-19 07:27 PT，HTTP 429 周打空 100pp 且维护者确认烧空，29,433 次，raw 6,575,463,080，命中 95.45%，worth $2,326.36，Neon 占 97.50%、Helium 2.33%、Hydrogen 0.17%）；另附 12-20 00:04:51–00:29:51 PT 同步 25 分钟精确浮点增量（5h +3.830540pp / Weekly +0.957638pp = 精确 4.0000×，推 $586.78/5h / $2,347.10/周）及 00:30 PT 面板截图（周剩 92% / 5h 剩 95%）；local-samples-round8-2026-12-20.json；gemini-token-mix-round2-2026-11-27.json",
     f"183.91→{google_ai_ultra_20x_neon_monthly_yi():.2f}亿（2026-12-20 切换至 2026-12-05 换池后连续两整周 100% 打空 200pp 实测，Gemini 94% 负载档，medium→high；12-05 前 #258 39pp 旧池 94% 档 183.91亿与 90% 档 141.55亿留作历史）：12-05 换池后 Ultra 20x 由 #258 旧池 $1,751.72 显著跃升 +30.5% 至 $2,285.53/周，与同期 Ultra 5x $567.33/周之比由旧池 3.27× 精准回归官方 4.03×，故不与 12-05 前 #258 及 round6 样本混池。两整周 100% 打空合池，总 worth ${google_ai_ultra_20x_neon_worth_usd():,.6f}（W1 100pp $2,244.707304；W2 100pp $2,326.357730，两周差 3.6%；Neon 占 98.69%、Helium 1.18%、Hydrogen 0.12%、Carbon 与 3.5 Flash-Lite 合计 <0.01%）÷{GOOGLE_ULTRA20X_NEON_WEEKLY_PP:g}pp＝${google_ai_ultra_20x_neon_weekly_worth_usd():,.5f}/周（{google_ai_ultra_20x_neon_weekly_worth_usd()/google_ai_ultra_5x_neon_weekly_worth_usd():.2f}× 同期 Ultra 5x 周 ${google_ai_ultra_5x_neon_weekly_worth_usd():.2f}，{google_ai_ultra_20x_neon_weekly_worth_usd()/google_ai_pro_neon_weekly_worth_usd():.2f}× 12-05 前 Pro Neon 周 ${google_ai_pro_neon_weekly_worth_usd():.2f}）。Gemini 94% 负载档混合价 ${blended_gemini(*GEMINI_NEON_LIST):.3f}/MTok（{GEMINI_MIX['cache']:.2f}×$0.15＋{GEMINI_MIX['input']:.3f}×$3＋{GEMINI_MIX['output']:.3f}×$15）。周 {google_ai_ultra_20x_neon_weekly_tokens():,} token（{google_ai_ultra_20x_neon_weekly_tokens()/YI:.3f}亿）×{MONTH_WEEKS:g}周＝{google_ai_ultra_20x_neon_monthly_tokens():,} token，未舍入 {google_ai_ultra_20x_neon_monthly_tokens()/YI:.3f}亿，round(..., 2) 存 {google_ai_ultra_20x_neon_monthly_yi():.2f}亿。精确浮点 API 同步旁证（12-20 00:04:51–00:29:51 PT，25 分钟零报错 227 次调用 $22.48 含 27.4% Helium）：5h +3.830540pp / Weekly +0.957638pp（精确 3.999987×）推 $586.78/5h / $2,347.10/周（同期 Ultra 5x $592.98/周的 3.96×），完整 5h 4.934388pp 推 $589.74/5h / $2,358.95/周。敏感性对照不采：并入 W3 进行中 8.140147pp（208.14pp，前段因 voice_chat 及 33 次未入 gen_metadata 的流式请求少记约 $23）238.99亿、剔除报错调用（696 次 / $57.67）236.92亿、计入 W2 429 尾单（97 次 / $13.51）240.66亿、raw 周 {google_ai_ultra_20x_neon_raw_week_tokens():,}（月 {google_ai_ultra_20x_neon_raw_week_tokens()*MONTH_WEEKS/YI:.2f}亿）。连续两整周 100% HTTP 429 打空（200pp、54,207 次调用、127.3亿 raw，两周差 3.6%），辅以精确浮点 API 增量及与 Ultra 5x 精确 4.0× 闭合 → high。证据：local-samples-round8-2026-12-20.json；gemini-token-mix-round2-2026-11-27.json。"),
    ("google_ai_ultra_20x_us", "Google AI Ultra 20x", 199.99, "USD", "gemini-4-helium", google_ai_ultra_20x_helium_monthly_yi(), "medium",
     "由同套餐 google_ai_ultra_20x_us × gemini-4-neon 换池后周基准（200pp 合池 $2,285.53/周，high）按同池 1:2 官方标价与独立 Gemini Helium 90% 负载档派生，并经本档实测直接核验（round8 12-20 同步 25 分钟精确浮点增量：27.4% Helium 价值，227 次零报错，5h +3.830540pp / Weekly +0.957638pp = 精确 3.999987×，推 $586.78/5h / $2,347.10/周；完整 5h 24.4% Helium 推 $589.74/5h / $2,358.95/周；W2 含 1,192 次 Helium $54.09；全量分会话长度审计 2,908 次 Helium 缓存 90.50%）；local-samples-round8-2026-12-20.json；local-samples-round7-2026-12-19.json",
     f"283.11→{google_ai_ultra_20x_helium_monthly_yi():.2f}亿（2026-12-20 随 Ultra 20x × Neon 12-05 换池后 200pp 基准联动并补齐本档 Helium 同池实测核验，独立 Gemini Helium 90% 负载档，low→medium；原 12-05 前 39pp 283.11亿留作历史）：沿用 google_ai_ultra_20x_us × gemini-4-neon 已采用 200pp 周池 ${google_ai_ultra_20x_neon_weekly_worth_usd():,.5f}/周 × {MONTH_WEEKS:g}周 ÷ Gemini Helium 90% 负载档混合价 ${blended_gemini_helium(*GEMINI_HELIUM_LIST):.4f}/MTok（{GEMINI_HELIUM_MIX['cache']:.2f}×$0.075＋{GEMINI_HELIUM_MIX['input']:.3f}×$1.5＋{GEMINI_HELIUM_MIX['output']:.3f}×$7.5；扁平 1M 上下文无 >200k 2× 倍率，恰好为 Neon 官方价 1:2）。周 {google_ai_ultra_20x_helium_weekly_tokens():,} token（{google_ai_ultra_20x_helium_weekly_tokens()/YI:.3f}亿）×{MONTH_WEEKS:g}周＝{google_ai_ultra_20x_helium_monthly_tokens():,} token，未舍入 {google_ai_ultra_20x_helium_monthly_tokens()/YI:.3f}亿，round(..., 2) 存 {google_ai_ultra_20x_helium_monthly_yi():.2f}亿（与 Neon 94% 档 {google_ai_ultra_20x_neon_monthly_yi():.2f}亿 实际倍率 {blended_gemini(*GEMINI_NEON_LIST)/blended_gemini_helium(*GEMINI_HELIUM_LIST):.2f}×）。本档直接同池反事实检验（12-20 25 分钟 27.4% Helium 零报错精确增量）：扁平 1× Helium 价得 $586.78/5h / $2,347.10/周（完整 5h 24.4% Helium $2,358.95/周），与两整周池 $2,285.53/周一致；若按 Neon 1:1 计达 $2,990.35/周、按 >200k 2× 计达 $2,855.99/周，均显著偏离。敏感性对照不采：并入 W3 进行中 367.89亿、剔除报错调用 364.72亿。现已有 Ultra 20x 本档直接 Helium 同池增量实测与两整周 high 基准，但尚缺纯 Helium 整周打空复核，故升至 medium（与 Ultra 5x × Helium 对齐）。同套餐各模型共用 Gemini 周池不可相加。证据：local-samples-round8-2026-12-20.json；local-samples-round7-2026-12-19.json。"),
    # Anthropic —— Pro采用shownotover面板截图反推Opus5周池；Max采用9/14永久口径估算157亿，非当期boost或纯Opus5硬上限
    #   5x/20x是5h窗口倍率；已确认20x周池仅为5x的2倍，旧2.25周池比例不再采用；Pro无独立Opus周池（官方文档），7% all-models周读数即绑定约束
    ("claude_pro", "Claude Pro", 20, "USD", "claude-opus-5", claude_pro_opus5_monthly_yi(), "high", "issue #53（NTRYourWaifu）：两个 Pro 账号 9/14~9/22 轮询 /api/oauth/usage seven_day %、按 message.id 去重，Opus 5 共 1,022.02M raw = 周 +148pp；community-issues-round1-2026-09-29.json；旧源 X @shownotover Pro /usage 面板 32.87M = 周池7%（claude-adoption-round8-2026-09-20.json）不再入权；workload-conversion-round1-2026-09-30.json", f"27.62→{claude_pro_opus5_monthly_yi():g}亿（2026-09-30 裁定带分项实测统一折算，Anthropic 档）：段 worth ${CLAUDE_PRO_OPUS5_ISSUE53_WORTH_USD:g}（读1,004.96M×$0.5＋1h写12.99M×$10＋入0.01M×$5＋出4.06M×$25）＝每1% $4.96 → 周$495.9×4周 ÷ Anthropic 档混合价${blended_anthropic(0.5, ANTHROPIC_CACHE_WRITE_5M['claude-opus-5'], 25.0):.5f}/MTok；raw 口径 {claude_pro_opus5_raw_monthly_yi():g} 留作对照。以下为 issue #53 采用决策——{claude_pro_opus5_panel_monthly_yi():g}→{claude_pro_opus5_raw_monthly_yi():g}亿，2026-09-30 裁定改用 issue #53：两个 Pro 账号、全部在 9/14 永久 +25% 之后，1,022.02M raw（读1,004.96M/1h写12.99M/入0.01M/出4.06M）＝周 +148 个百分点 → 6.906M/pp ×100 ×{MONTH_WEEKS:g}周；两个整周分别 24.60/28.96 亿；按标价每 1% worth $4.96。旧面板样本每 1% $3.67（7% 整数读数，区间 17.53~20.23 亿），高出 35%/47% 与 +25% 调整幅度相近，疑为 9/14 前测得，故不与之合并（合并为 27.22 亿不采）；Anthropic 档 worth 口径 25.89 亿（2026-09-30 起改判为采用，见首行）。张力：与 Max 20x 采用值 157 的比从 8.35× 变为 5.68×，与 Opus 5.5 的 301.7/30.54≈9.9× 不一致，指向 Max 20x 侧口径或 5.5/5 池权重（#52/#53 推约 0.843），待裁定。以下为旧 18.78 决策原文——Opus4.8历史15.88亿→Opus5面板反推{claude_pro_opus5_panel_monthly_yi():g}亿：32,868,513 total（opus5 32.85M + haiku 23k）÷7%×{MONTH_WEEKS:g}周；周池4.70亿、5h池56.7M，周池为绑定约束；周%取整区间约17.5~20.2亿；单会话n=1初定medium；round5候选Opus5约1.9亿（假定周消息数）被面板直测推翻作废；标价闭合校验$25.68吻合；2026-09-21裁定Opus4.8旧测不入权——round8曾按基准期读法×1.25=19.85亿作互证，但round6记录该值含+50%活动期boost，忠实映射为÷1.5×1.25=13.23亿且与面板矛盾，故仅面板单源；round9同作者第二条40M=周13%记为张力：新周读法12.3亿/续周读法26.7亿/下限读法不约束，基线不可考不入权；2026-09-21裁定升high：面板级形式+价格闭合校验+下调后口径+与Max20x周池比8.35×自洽；#3新周读法12.3亿与Max池比将失衡（$20得$100档的相对池份额异常），反证18.78侧。注：曾引'8.28窗/周与Max同构'为旁证，round9检查点反推Max档5h池~7.1亿（非4.74亿满窗读法）后该互证撤回——Max周满窗数~5.5非8.3"),
    ("claude_max_20x", "Claude Max 20x (9/14+)", 200, "USD", "claude-opus-5", CLAUDE_MAX_20X_YI, "medium", "Zenn skipbit实测+维护者永久口径；claude-adoption-round6-2026-09-06.json", f"旧80亿→{CLAUDE_MAX_20X_YI:g}亿，9/14起永久口径：47.2亿/周×{MONTH_WEEKS:g}周÷1.5×1.25后取整；参考区间110~200亿。混合模型及非完全同窗样本，非纯Opus5实测硬上限；不取活动期189或裸基准126；round9 alldonesites纯Opus5满窗中位4.74亿（簇4.15~4.74亿三源）为窗容量读数——5h池口径存分歧：chudi检查点反推~7.1亿、官方20×Pro暗示11.34亿，Max周满窗数~5.5而非早记8.3，窗结构不作采用依据；round9时间线校正后Reddit审计转正：「本周」单号21亿cache读=周52%系9/17重置后下调后读数→周池≈40亿→161亿/月与采用值差3%，为纯Opus负载最优周池corroboration；「上周」237亿raw=230%系活动期大池口径不再矛盾；低端张力仅余其5窗假设95亿；未折算：Zenn 混合模型样本无 token 分项，保留 raw"),
    ("claude_max_5x", "Claude Max 5x (9/14+)", 100, "USD", "claude-opus-5", CLAUDE_MAX_20X_YI / CLAUDE_WEEKLY_20X_TO_5X, "medium", "已确认20x周池仅为5x的2倍；claude-adoption-round6-2026-09-06.json", "旧35.6亿→78.5亿，9/14起永久口径157÷2；low→medium按裁定周池关系推算，非独立实测；不采用36亿消息数候选或70亿/旧2.25倍率；5h窗口4倍关系不套周池"),
    # Fable 5.1 —— round3 首个同框样本（同日 token 日志 × /usage 周%），覆盖 round7"无实测不推"；
    #   档位按裁定挂 20x，但月额度绝对值与档位无关（19%直接定池）；若实为5x则隐含权重1.31×而非2.61×
    ("claude_max_20x", "Claude Max 20x (9/14+)", 200, "USD", "claude-fable-5.1", claude_fable51_max_monthly_yi(), "medium", "维护者提供样本：Max账号同日 /usage 周额度0%→19% 对应 2443 轮 285.6M raw tokens（cache读283M+输出2.6M）；claude-fable51-round3-2026-09-20.json；round9 时间线校正", f"30.06→{claude_fable51_max_monthly_yi():g}亿：样本实测于9/4~5促销期，19%分母是活动期池47.2亿/周非永久池39.25亿——旧算法把混合当量池错挂永久口径且未拆Opus份额；重分解：消耗0.19×47.2=8.97亿当量，Opus份额1.13亿raw权重1，Fable份额1.725亿raw→隐含权重≈{CLAUDE_FABLE51_W:.2f}×Opus（落进Fable5实测4.25~6.5区间自洽）；月额度=157×50%÷{CLAUDE_FABLE51_W:.2f}；美元计权法独立验证得17.0亿；次日3017轮→24%互验（同期口径一致）；单账号n=1定medium；未折算：样本只有 cache 读＋输出，缺写入/输入分项，且经活动期池分解"),
    # Opus 5.5 —— round1 社区窗池样本（维护者提供推文）：首个 Opus5.5 token×用量条证据；
    #   档位按裁定挂 20x（推文未标档，隐含加权窗池量级仅 20x 自洽）；月额=采用月池÷隐含权重
    ("claude_max_20x", "Claude Max 20x (9/14+)", 200, "USD", "claude-opus-5.5", CLAUDE_OPUS55_MAX20X_MONTHLY_YI, "medium", "X @MiaAI_lab 推文（维护者提供截图）：xHigh 1h2m 烧 10.305亿 raw = ~75% of 5h limit；claude-opus55-round1-2026-09-23.json；round10 条目#15 Max 20x ≈5.5 满窗/周（claude-adoption-round10-2026-09-25.json）；Claude Pro × Opus 5.5 采用样本（issue #52 + Reddit 段）×10；claude-opus55-max20x-round2-2026-09-30.json", f"{CLAUDE_OPUS55_MAX20X_RAW_MONTHLY_YI:g}→{CLAUDE_OPUS55_MAX20X_MONTHLY_YI:g}亿（2026-09-30 裁定，Anthropic 档）：两路各折成 Max 20x 周额度百分点后按百分点合并——① MiaAI 窗 worth ${claude_max20x_opus55_sources()['mia'][0]:.2f}（写按 5m，与推文 $482.63 闭合）= 75% 窗 ÷ {CLAUDE_MAX20X_WINDOWS_PER_WEEK:g} 窗/周 = 周 {claude_max20x_opus55_sources()['mia'][1]:.3f}pp，单独 {claude_max20x_opus55_yi(*claude_max20x_opus55_sources()['mia']):g}亿；② Pro × Opus 5.5 合并 worth ${claude_max20x_opus55_sources()['pro10'][0]:.2f} / 196.333 Pro pp ÷ Max 20x 周额度 = Pro×{CLAUDE_MAX20X_TO_PRO_WEEKLY:g} → 周 {claude_max20x_opus55_sources()['pro10'][1]:.3f}pp，单独 {claude_max20x_opus55_yi(*claude_max20x_opus55_sources()['pro10']):g}亿；两路差 8%。不采：Pro 5h/周 13.333%（7.5 窗）直接套 Max 20x 得 449.7 亿（Max 20x 窗 20×、周 10×，窗/周比与 Pro 不同）；官方倍率推 3.75 窗/周得 224.9 亿（MiaAI 窗仅为 Pro 窗 15.5× 而非 20×，与两倍率同时精确不自洽）；等权平均 317.58 亿；#65 混合样本暂不处理。以下为旧 301.7 决策原文——新增301.7亿：5h池 10.305亿÷~75%={CLAUDE_OPUS55_POOL5H_YI:.2f}亿 raw（9/22发布已上调 Pro/Max/Team 5h 上限，窗池系发布期口径）；隐含权重 {CLAUDE_OPUS55_5H_WEIGHTED_YI:.2f}/{CLAUDE_OPUS55_POOL5H_YI:.2f}={CLAUDE_OPUS55_W:.4f}×Opus5 → 月池157÷{CLAUDE_OPUS55_W:.4f}；标价混合比0.5143独立互证（备选305.28亿差1.2%）；样本按新价$471.1≈推文$482.63闭合(+2.4%)；n=1推文无面板、~75%取整读数（月额区间约283~322亿）、effort仅影响速率；若官方权重偏离价格比（Fable 6.5×前车之鉴）需重推；周池面板直测/reset后受控打满可升high"),
    ("claude_max_5x", "Claude Max 5x (9/14+)", 100, "USD", "claude-opus-5.5", claude_max5x_opus55_monthly_yi(), "medium", "社区截图（维护者提供，2026-10-03）：Claude Code /usage 单会话 claude-opus-5-5 in 23.0k/out 3.0m/cache读 1.3b/cache写 5.6m（CC 标 $366.96）＝周额度（all models）19%，Fable 周 0%；claude-max5x-opus55-round1-2026-10-03.json", f"157.69→{claude_max5x_opus55_monthly_yi():g}亿（2026-10-03 直测替换借 20x÷2 派生，low→medium，Anthropic 档）：段 worth ${claude_max5x_opus55_segment_worth_usd():.2f}（读1.3B×$0.2＋1h写5.6M×$8＋入0.023M×$4＋出3.0M×$20，按实际写档计）÷19%×{MONTH_WEEKS:g}周＝月${claude_max5x_opus55_segment_worth_usd()/0.19*4:.2f} ÷ Anthropic 档混合价${blended_anthropic(0.2,5.0,20.0):.3f}/MTok；社区截图来源未确认，19% 是否全归本会话未知——若周内另有用量则 Opus 实占 pp 更少、周池更大，本值偏保守；19% 为整数读数，18.5~19.5% 对应 {claude_max5x_opus55_monthly_yi(0.195):g}~{claude_max5x_opus55_monthly_yi(0.185):g}亿；1.3b 仅两位有效数字（±0.05b 约 ±3.7%）；截图为 1h TTL、CC 标 $366.96 即按 1h 写闭合；cache 写按 5m $5 折 {claude_max5x_opus55_monthly_yi(write_price=ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5']):g}亿留作对照；原始 total 口径 {claude_max5x_opus55_raw_monthly_yi():g}亿留作对照；haiku-4-5（$0.06）不计；张力：按 20x 周池＝5x×2 推 20x 约 {claude_max5x_opus55_monthly_yi()*2:g}亿，比 20x 采用值 {CLAUDE_OPUS55_MAX20X_MONTHLY_YI:g}亿 高 {claude_max5x_opus55_monthly_yi()*2/CLAUDE_OPUS55_MAX20X_MONTHLY_YI-1:.0%}，20x 暂不改，5x/20x 不再同价并点"),
    # Opus 5.5 × Pro —— round10 Reddit 满窗样本（2026-09-25 裁定 worth 口径，替换借权重派生值36.09亿）
    ("claude_pro", "Claude Pro", 20, "USD", "claude-opus-5.5", claude_pro_opus55_monthly_yi(), "high", "issue #52（NTRYourWaifu）：两个 Pro 账号轮询 /api/oauth/usage seven_day %、按 message.id 去重，Opus 5.5 ≥95% 区段 1,396.81M raw = 周 +183pp；community-issues-round1-2026-09-29.json；另与 Reddit r/ClaudeCode 帖满窗段（grok_report 条目#1：151,193,723 raw = 周 13.333%）及维护者 2026-11-07 满 5h 窗（508 次，周份额 12.5%）按百分点合并；claude-adoption-round10-2026-09-25.json；local-samples-round1-2026-11-09.json", f"30.54→{claude_pro_opus55_monthly_yi():g}亿（2026-11-10，Anthropic 档）：维护者满 5h 窗 worth ${claude_pro_opus55_maintainer_worth_usd():.3f}（读 133.1M×$0.2＋写 924.8K×$5＋出 359K×$20；写入是 1h，仍按 5 分钟 $5）/12.5pp，与 #52 ${CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD:.2f}/183pp、Reddit 段 ${claude_pro_opus55_segment_worth_usd():.2f}/13.333pp 合并＝${(claude_pro_opus55_segment_worth_usd()+CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD+claude_pro_opus55_maintainer_worth_usd())/(CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION*100+CLAUDE_PRO_OPUS55_ISSUE52_WEEKLY_PP+CLAUDE_PRO_OPUS55_MAINTAINER_WEEKLY_PP):.5f}/pp → 月 ${(claude_pro_opus55_segment_worth_usd()+CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD+claude_pro_opus55_maintainer_worth_usd())/(CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION*100+CLAUDE_PRO_OPUS55_ISSUE52_WEEKLY_PP+CLAUDE_PRO_OPUS55_MAINTAINER_WEEKLY_PP)*100*MONTH_WEEKS:.2f} ÷$0.419/MTok。本窗单独 {claude_pro_opus55_maintainer_worth_usd()/CLAUDE_PRO_OPUS55_MAINTAINER_WEEKLY_PP*100*MONTH_WEEKS/blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2])/100:.2f}亿 不替换旧样本。写改按 1h $8 的合并 {((claude_pro_opus55_segment_worth_usd()+CLAUDE_PRO_OPUS55_ISSUE52_WORTH_USD+claude_pro_opus55_maintainer_worth_usd(8.0))/(CLAUDE_PRO_OPUS55_5H_WEEKLY_FRACTION*100+CLAUDE_PRO_OPUS55_ISSUE52_WEEKLY_PP+CLAUDE_PRO_OPUS55_MAINTAINER_WEEKLY_PP)*100*MONTH_WEEKS/blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2])/100):.2f}亿 不采。面板整数 13% 的三源合并 30.39 亿不采。Max 20x 的 Pro 腿仍是 #52+Reddit，不并入本窗。证据：local-samples-round1-2026-11-09.json。以下为原 30.54 决策——28.99→30.54亿，2026-09-29 裁定：issue #52（两个 Pro 账号，每 5 分钟轮询 seven_day %，按 message.id 去重，只计 Opus 5.5 占 95% 以上区段）1,396.81M raw = 周 +183 个百分点，标价 worth $587.52（读 $0.2 / 1h 写 $8 / 5m 写 $5 / 入 $4 / 出 $20）；与原 Reddit 5h 段（worth $40.48 / 周 13.333%）按百分点合并：($40.48+$587.52)÷(13.333+183)＝$3.19865/pp → 月 $1,279.46 ÷ Anthropic 档 $0.419/MTok＝30.54亿。单看 #52 为 30.65、Reddit 段 28.98；raw total 口径 30.53，写全按 5m 价 27.39 不采。high/xhigh 每 1% 标价美元均约 $3.2，effort 只影响速率。互证（仅记录不入权，2026-09-30 裁定关闭 PR #77）：X @kanzakichiya ccusage 两周 478.15M raw＝周 22%+47%（口述），缓存写全为 1h，按实际写价 worth $208.25 → $3.018/pp → 28.81 亿，与 #52 $3.210/pp、Reddit 段 $3.036/pp 差 <7%；三源按百分点合并为 30.09 亿、写按 5m 为 24.52 亿，均不采（claude-adoption-round11-2026-09-30.json）。证据：community-issues-round1-2026-09-29.json。"),
    # Sonnet 5.5 × Pro —— 维护者本机 Claude Desktop（100% Claude Code）2026-12-06~12-08 实测（替换按 Opus 5.5 × 2.0 派生值 61.08 亿）
    ("claude_pro", "Claude Pro", 20, "USD", "claude-sonnet-5.5", claude_pro_sonnet55_monthly_yi(), "medium", "维护者本机 Claude Desktop（100% Claude Code，按 message.id 去重）：2026-12-06 19:09–12-08 00:26 PT 周进度 9%→31%（+22pp），930 次调用（929 次 Sonnet 5.5 + 1 次 Opus 5.5，raw 206.67M，读 202.29M/1h写 3.34M/入 1.9K/出 1.04M，命中 98.37%）；plan-usage-history.json + 2026-12-08 01:36 PT 截图；claude-pro-sonnet55-maintainer-2026-12-08.json", f"61.08→{claude_pro_sonnet55_monthly_yi():g}亿（2026-12-08 实测替换 Opus 5.5 × 2.0 派生，low→medium，Anthropic 档）：段 worth ${claude_pro_sonnet55_segment_worth_usd():.2f}（含 1 次 Opus 5.5 $0.22，写入全为 1h 按实际 $4/MTok 计）÷22pp×100＝周 ${claude_pro_sonnet55_segment_worth_usd()/0.22:.2f} ×{MONTH_WEEKS:g}周＝月 ${claude_pro_sonnet55_segment_worth_usd()/0.22*MONTH_WEEKS:.2f} ÷ Anthropic 档混合价 ${blended_anthropic(SONNET55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5'], SONNET55_LIST[2]):.4f}/MTok。22pp 整数读数误差 ±1pp 对应 {claude_pro_sonnet55_monthly_yi(23.0):g}~{claude_pro_sonnet55_monthly_yi(21.0):g}亿/月；纯 Sonnet 5.5 口径（剔除 1 次 Opus）{claude_pro_sonnet55_monthly_yi(include_opus=False):g}亿、写按 5m $2.5 敏感性 {claude_pro_sonnet55_monthly_yi(write_price=ANTHROPIC_CACHE_WRITE_5M['claude-sonnet-5.5']):g}亿、raw 口径 {claude_pro_sonnet55_raw_monthly_yi():g}亿 均留对照不采。同账号 5h 窗（12-07 23:50–12-08 00:26，55 次纯 Sonnet 5.5，10pp → $24.76/5h）独立交叉印证约 Opus 5.5 美元池的 0.60×–0.67×；同周前半段 Opus 5.5 对照（+9pp → 周 $299.68）与 adopted 一致。Max 5x/20x Sonnet 5.5 暂维持派生不变。证据：claude-pro-sonnet55-maintainer-2026-12-08.json。"),
    # Claude Team Premium 席 × Opus 5.5 —— X @leo114119 推文面板直测（relay 7d 满打周池）
    ("claude_team", "Claude Team Premium", 125, "USD", "claude-opus-5.5", claude_team_opus55_monthly_yi(), "low", "X @leo114119 推文（维护者提供截图）：Claude Team「6.25x」席第三方 relay 使用统计，7d 窗 Opus 5.5 共 4,091,470,718 raw（12,836 次请求；命中读 40.29亿/创建写 4923.9万/新增输入 2.6万/输出 1341.6万，hit 98.8%），帖主称整周用满；面板总成本 $1,320.3794；https://claude.com/pricing（Premium 席 $125/月付、$100/月年付）；claude-team-opus55-round1-2026-10-06.json", f"新增{claude_team_opus55_monthly_yi():g}亿（2026-10-06，Anthropic 档；2026-10-08 裁定 medium→low）：面板分项按 Opus 5.5 标价逐项闭合（写按 5m $5：读×$0.2＋写×$5＋入×$4＋出×$20＝${claude_team_opus55_segment_worth_usd():.2f}≈面板 $1,320.3794）→ 采面板 worth 为周 list-worth，×{MONTH_WEEKS:g}周＝月${CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD * MONTH_WEEKS:,.2f} ÷ Anthropic 档混合价${blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]):.3f}/MTok；raw 口径 {claude_team_opus55_raw_monthly_yi():g}亿（周 {CLAUDE_TEAM_OPUS55_WEEK_TOKENS / YI:.2f}亿 raw）留作对照；写全按 1h $8 敏感性 {claude_team_opus55_monthly_yi_1h():g}亿 不采（面板按 5m 闭合）。档位：claude.com/pricing（2026-10-08 核对）Premium 席 $125/月付、$100/月年付，官方写 5× Standard 席用量，Standard 席仅写「多于 Pro」、无具体倍数（倍数按 5 小时会话计）；「6.25× Pro」为社区按 Standard≈1.25× Pro 推的说法，非官方口径；挂月付价 $125。自洽（按周 list-worth，采用值×${blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]):.3f}÷{MONTH_WEEKS:g}）：本周 ${CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD:,.2f} = Pro × Opus 5.5 周 ${claude_pro_opus55_monthly_yi() * 100 * blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]) / MONTH_WEEKS:,.2f} 的 {CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD / (claude_pro_opus55_monthly_yi() * 100 * blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]) / MONTH_WEEKS):.2f}×、Max 5x 直测周 ${claude_max5x_opus55_monthly_yi() * 100 * blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]) / MONTH_WEEKS:,.2f} 的 {CLAUDE_TEAM_OPUS55_WEEK_WORTH_USD / (claude_max5x_opus55_monthly_yi() * 100 * blended_anthropic(OPUS55_LIST[0], ANTHROPIC_CACHE_WRITE_5M['claude-opus-5.5'], OPUS55_LIST[2]) / MONTH_WEEKS):.0%}；若 Premium 真为 6.25× Pro 月额应约 {claude_pro_opus55_monthly_yi() * 6.25:.2f}亿，本值仅其 {claude_team_opus55_monthly_yi() / (claude_pro_opus55_monthly_yi() * 6.25):.0%}；初稿「帖主称≈Max 5x、差 4~8%」系 Team raw 比 Max 5x 折算值，单位不同，作废。弱点 → low：n=1 推文、「用满」为帖主口述且面板无额度百分比；第三方 relay 面板非官方 /usage、车头共享席位，7d 滚动窗未对齐官方周重置；官方席位池与 Pro/Max 是否同权重未证；与 6.25× Pro 说法差 34%。Team Standard 席（$20年付/$25月付）无额度样本不画"),
    # xAI —— 面板周额度（维护者面板：Super $25 / Plus $100 / Heavy $250）是 Grok 自己的额度美元，不等于公开标价美元
    #   （linux.do 按标价记出 Super $90~110 / Heavy $900，比例相同、整体 3.6×）。所以不用标价换算，而用 Super 档实测 token 标定：
    #   V2EX+#56 合并标定 1.196 亿/周 ÷ $25 = 面板 $1 ≈ 478 万 token，再套到 Plus / Heavy。
    ("supergrok", "SuperGrok", 30, "USD", "grok-4.6", supergrok_monthly_yi(25, 2), "high", f"V2EX受控打满127,272,629 token=整周100%，与 issue #56（Grok Build _x.ai/billing 轮询）两平常周223.1M=+193pp 按百分点合并→周池{SUPERGROK_WEEKLY_TOKENS:,}；community-issues-round1-2026-09-29.json；workload-conversion-round1-2026-09-30.json", f"4.78→{supergrok_monthly_yi(25, 2):g}亿（2026-09-30 裁定带分项实测统一折算）：V2EX 段无分项按已是标准档计 worth（127,272,629×$0.565＝$71.909）＋#56 段 worth ${worth_usd(SUPERGROK46_ISSUE56_SEGMENT, GROK_LIST):.2f}（cache 206.4M×$0.5＋入15.3M×$2＋出1.29M×$6）÷293pp＝$0.7284/pp → 周$72.85×4周 ÷ 标准档混合价$0.565/MTok＝周池 {SUPERGROK_WEEKLY_TOKENS:,}；raw 口径 4.78 留作对照；疑似双倍活动周（236M、274M）与低命中周未计入。以下为 2026-09-29 原采用决策（raw 口径）——5.09→4.78亿，2026-09-29 裁定：issue #56（Grok Build _x.ai/billing 每 5 分钟周额度 %，对照 unified.jsonl）两个完整平常周 223.1M raw = +193 个百分点（+94%/120.9M、+99%/102.2M，单看 4.62），与 V2EX 受控打满 127,272,629 token（整周 100%）按百分点合并：(127.272629+223.1)÷(100+193)＝1.1958M/pp ×100×4周＝4.78亿。证据：community-issues-round1-2026-09-29.json。"),
    ("supergrok_plus", "SuperGrok Plus", 100, "USD", "grok-4.6", supergrok_monthly_yi(100, 1), "medium", f"面板周额度$100×Super精确标定×{MONTH_WEEKS:g}周", f"采用{supergrok_monthly_yi(100, 1):g}亿：{SUPERGROK_WEEKLY_TOKENS:,}×{MONTH_WEEKS:g}周×100/25，按一位小数取值；linux.do用户口述每用一刀涨1%与周$100吻合"),
    ("supergrok_heavy", "SuperGrok Heavy", 300, "USD", "grok-4.6", supergrok_monthly_yi(250, 1), "medium", f"面板周额度$250×Super精确标定×{MONTH_WEEKS:g}周", f"采用{supergrok_monthly_yi(250, 1):g}亿：{SUPERGROK_WEEKLY_TOKENS:,}×{MONTH_WEEKS:g}周×250/25，按一位小数取值；标价换算18亿作废（面板美元≠标价美元）；Zhang 208亿未采"),
    ("supergrok_lite", "SuperGrok Lite", 10, "USD", "grok-4.6", 1.5, "low", "aa_grok_build_2026_07", "面板周额度未知，三轮联网均无；未折算：AA 占位值，无实测样本"),
    # Grok 4.7 —— round2 维护者本机实测（2026-09-22，Grok Build CLI xhigh）：「这次」窗 56.6M tok = 周额度 +45.5%；
    #   分数由 scores-grok47-round1 补充档从 AA round4 未映射载荷提升（int 46.45 / coding 56.27）
    ("supergrok", "SuperGrok", 30, "USD", "grok-4.7", supergrok_monthly_yi(25, 2, SUPERGROK47_WEEKLY_TOKENS), "medium", "维护者本机实测 round2：Grok Build xhigh「这次」窗 56,629,383 tok = 周额度 +45.5475%；supergrok-grok47-round2-2026-09-22.json；workload-conversion-round1-2026-09-30.json", f"4.97→{supergrok_monthly_yi(25, 2, SUPERGROK47_WEEKLY_TOKENS):g}亿（2026-09-30 裁定带分项实测统一折算）：「这次」窗 worth ${worth_usd(SUPERGROK47_ROUND2_SEGMENT, GROK_LIST):.4f}（cache 51.73M×$0.5＋入4.62M×$2＋出0.28M×$6）÷45.5475%＝周$80.75 ÷ 标准档混合价$0.565/MTok＝周池 {SUPERGROK47_WEEKLY_TOKENS:,}；raw 口径 4.97 留作对照。以下为原采用决策——6.72→{supergrok_monthly_yi(25, 2, SUPERGROK47_WEEKLY_TOKENS):g}亿：周池 168,035,200→{SUPERGROK47_WEEKLY_TOKENS:,}——round2 大窗实测取代 round1 份额推断；三窗反推 176.1M/124.3M/132.1M，裁定「这次」（45.5% 最大消耗窗）最可信；「之前」窗已对上 round1 三会话，删除版实得 628,541 tok/0.36%；对 4.6 折算周池 {SUPERGROK_WEEKLY_TOKENS/1e8:.3f}亿为 {SUPERGROK47_WEEKLY_TOKENS/SUPERGROK_WEEKLY_TOKENS:.2f}× 同量级；两窗反推不重合，池口径或面值有未解变量，n=1 账号维持 medium"),
    ("supergrok_plus", "SuperGrok Plus", 100, "USD", "grok-4.7", supergrok_monthly_yi(100, 1, SUPERGROK47_WEEKLY_TOKENS), "medium", f"面板周额度$100×Super 4.7实测标定×{MONTH_WEEKS:g}周", f"26.9→{supergrok_monthly_yi(100, 1, SUPERGROK47_WEEKLY_TOKENS):g}亿：{SUPERGROK47_WEEKLY_TOKENS:,}×{MONTH_WEEKS:g}周×100/25，非独立实测"),
    ("supergrok_heavy", "SuperGrok Heavy", 300, "USD", "grok-4.7", supergrok_monthly_yi(250, 1, SUPERGROK47_WEEKLY_TOKENS), "medium", f"面板周额度$250×Super 4.7实测标定×{MONTH_WEEKS:g}周", f"67.2→{supergrok_monthly_yi(250, 1, SUPERGROK47_WEEKLY_TOKENS):g}亿：{SUPERGROK47_WEEKLY_TOKENS:,}×{MONTH_WEEKS:g}周×250/25，非独立实测；Lite 面板美元未知不派生"),
    # Cursor —— 两张个人Ultra截图均在2026-08-25永久扩池后；社区图可能因首周半价用量集中而使tokens/Usage%反推偏高。
    #   Fast取维护者当前平滑账号最大样本863.8M/28.1%=30.74亿；Standard取维护者67.78亿与社区86.95亿主行中间值77.37亿。
    #   Pro保留独立面板采用值；Pro+按$800/$3000池比，从round8标准77.37亿反推。
    ("cursor_ultra", "Cursor Ultra", 200, "USD", "grok-4.6", CURSOR_ULTRA_STANDARD_YI, "medium", "两张调整后个人Ultra标准主行中间值；cursor-adoption-round8-2026-09-06.json", "旧80亿→77.37亿：(维护者当前平滑账号61.0M/0.9%=67.78亿 + 社区8/26图1478.2M/17%=86.95亿)/2。社区图可能有大量首周半价用量，按费用百分比反推略高；中间值不是单行直接实测，token类型分布与面板取整差异保留；未折算：面板只给 token 合计与费用 %"),
    ("cursor_ultra_fast", "Cursor Ultra (Fast)", 200, "USD", "grok-4.6", CURSOR_ULTRA_FAST_YI, "high", "维护者当前平滑账号截图863.8M/28.1%直接反推；cursor-adoption-round8-2026-09-06.json", "旧40亿→30.74亿；取最大样本xhigh-fast行直接反推，百分比取整区间30.69~30.80亿；同图较小high-fast行24.43亿不采。Standard/Fast不强制raw token严格2×，因为面板按费用扣减且token类型构成不同；官方三段费率2×事实不变；与SuperGrok渠道分开；未折算：面板只给 token 合计与费用 %"),
    ("cursor_pro", "Cursor Pro", 20, "USD", "grok-4.6", 4.7, "medium", "Cursor 论坛面板：303.9M = 65% → 4.68 亿；另有维护者口述 4~5 亿打满", "保留独立面板采用4.7亿，不随Ultra中间值联动；池按compute cost计非raw token；未折算：面板只给 token 合计与费用 %"),
    ("cursor_pro_plus", "Cursor Pro+", 60, "USD", "grok-4.6", CURSOR_ULTRA_STANDARD_YI * 800 / 3000, "medium", "round3面板Pro+池约$800；按Ultra池$3000等比；cursor-adoption-round8-2026-09-06.json", "旧21.33亿→20.63亿：77.37×800/3000；继承跨档池规模假设，非独立实测；未采社区图反推$4500~4800作为官方池；促销与账号差异保留"),
    # Other Models 池（第三方模型按 API 价扣减，与 Cursor Models 池是两个独立月池）——首个实测点
    ("cursor_ultra", "Cursor Ultra (Other Models)", 200, "USD", "claude-opus-5.5", cursor_ultra_opus55_monthly_yi(), "medium", "X @xuanwo 推文（2026-10-05，维护者转交截图）：Cursor Ultra 账期内 Other Models 用量全程 claude-opus-5-5-high；usage-events CSV 导出 9月14日–10月5日共 176 条 Opus 记录（集中北京时间10月2日22:35–5日14:14）；cursor-opus55-community-round1-2026-10-05.json", f"新增{cursor_ultra_opus55_monthly_yi():g}亿（Other Models 池首个实测）：段 worth ${cursor_ultra_opus55_segment_worth_usd():.2f}（读748.78M×$0.2＋写24.36M×$5(5m)＋入9.4K×$4＋出5.19M×$20，hit 96.85%）＝账期 Other Models 全部用量 ÷ Anthropic档混合价${blended_anthropic(0.2,5.0,20.0):.3f}/MTok；raw 口径 7.78亿留作对照；cache写按1h $8 敏感性 worth $448.54（10.71亿）不采；worth 与社区口径 Ultra Other Models 池$400同量级（93.9%；CellCog曾示$500），视为月池基本用尽——CSV 无账期边界/%字段故按整份导出统计，若未用尽本值偏保守；与 Cursor Models 池（grok-4.6 77.37亿）为两个独立月池不联动；单一社区源、面板%未截图 → medium；effort 均 high 仅影响速率"),
    # Kimi —— 月池是周池的5倍（不是项目通用4周）；199档本机ccusage反推，其余按官网1x/4x/20x/60x
    #   同名档国内外并点：price_usd 统一按国际版标价（KIMI_INTL），¥价为国内实付；Andante ¥49 无海外同名档
    ("kimi_allegretto_cn", "Kimi 会员 199", 199, "CNY", "kimi-k3", kimi_199_monthly_yi(), "medium", f"维护者实测：Allegretto(赠送) k3.1-pro 单日 {KIMI_199_USED_TOKENS} ÷ 控制台月总{KIMI_199_MONTHLY_FRACTION:.2%} 直推月池；kimi-allegretto-quota-round2-2026-10-27.json", "19.46亿（2026-10-27换基）：k3.1-pro 单日37.36M ÷ 月总1.92% 直推；同窗7天9.61%得周池3.89亿、月/周=5.005吻合月池=周池×5；替换旧基14.51亿（2026-07 k3-256k混合ccusage 243.74M/84%反推）——模型等效不同（k3.1-pro vs k3-256k混合），非纯池变化；未折算：面板只存合计"),
    ("kimi_moderato_cn", "Kimi 会员 99", 99, "CNY", "kimi-k3", round(kimi_199_monthly_yi() * 4 / 20, 2), "medium", "199档×官方4/20；kimi-allegretto-quota-round2-2026-10-27.json", "旧2.90亿→3.89亿：随199档换基（k3.1-pro实测）；继承模型等效，不是K3 1M纯模型实测"),
    ("kimi_andante_cn", "Kimi 会员 49", 49, "CNY", "kimi-k3", round(kimi_199_monthly_yi() / 20, 2), "medium", "199档×官方1/20", ""),
    ("kimi_allegro_cn", "Kimi 会员 699", 699, "CNY", "kimi-k3", kimi_699_monthly_yi(), "medium", "issue #182（X @achaosxyz，2026-11-02）：旧版 699 Allegro × k3.1-pro 控制台双图——周额度 99% + Usage over time 分项 787.1M（Input 784.9M 含 Cache 761.6M/97%、Output 2.2M、5552 requests）；kimi-allegro-weekly-panel-x-2026-11-02.json", "58.38→37.95亿（2026-11-08，#182 直测换基）：段 list-worth $220.92（读 761.6M×$0.2 ＋ 普通输入 23.3M×$2 ＋ 出 2.2M×$10）÷99% ×5 周 ÷ 标准负载混合价 $0.294/MTok；raw 口径 787.1M÷99%×5＝39.75亿 留作对照（未折算时即旧口径）。与 199 档×官方 60/20 的 58.38 亿差 35%——直测取代档间倍率，199 档自身 19.46 亿（raw）不动，两者比值由 3.0× 变为 1.95×，官方 60/20 倍率与实测不符记为准；弱点：作者称另有对话消耗未计入统计，99% 可能包含未计入用量，周池为下限；单账号 n=1，置信度维持 medium"),
    # Kimi Allegretto (旧版 ¥199 v1) 社区受控正交探针 + LP 拟合（PR #270，2026-11-03~11-28，8 日受控探测）：
    #   标准负载下 k3.1-pro 12.74 亿 / highspeed 6.37 亿 / k2.8 15.65 亿；误差 ≤1% 复现维护者 10-27 面板与两份本地 Highspeed 样本，
    #   且 Allegro 37.95 亿 ÷ Allegretto 12.74 亿 = 2.98×，与官方 60/20 = 3× 一致。
    ("kimi_allegretto_cn", "Kimi 会员 199", 199, "CNY", "kimi-k3.1-pro", kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro"), "high", "社区付费 Allegretto(v1) 8 日受控三正交探针 + /coding/v1/usages 4 位小数 LP 拟合（2026-11-03~11-28）；Linux Do https://linux.do/t/topic/3071240；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增12.74亿（2026-12-02，标准档，high）：受控探针拟合每百万 token 消耗 5h 窗系数（输入 0.281 / 缓存读 0.001407 / 输出 2.247，套餐内缓存读为输入 1/200），标准负载混合系数 0.019625/MTok，×25 窗/月（5 个 5h 窗/周 × 5 周/月）＝12.74 亿（可行区间 12.68–12.75 亿）。在维护者 10-27 面板样本 mix（98.2% 缓存）下预测 19.66 亿，与实测 raw 19.46 亿仅差 1.0%，同时使 Allegro/Allegretto 比值回归 37.95÷12.74=2.98×≈官方 3×；≤256K 上下文实测"),
    ("kimi_allegretto_cn", "Kimi 会员 199", 199, "CNY", "kimi-k3.1-pro-highspeed", kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro-highspeed"), "medium", "社区付费 Allegretto(v1) 受控探针（2026-11-14）+ 本仓库两份本地 Highspeed 样本交叉验算；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增6.37亿（2026-12-02，标准档，medium）：受控探针系数（输入 0.562 / 缓存读 0.002814 / 输出 4.494）精确为 k3.1-pro 的 2×，标准负载 ×25 窗/月＝6.37 亿（区间 6.36–6.40 亿）。交叉验算本仓库两份本地实测（10-24 预测 81.47%/16.29% vs 实测 81.64%/16.33%；11-02 预测 29.79% vs 面板 30%）误差 ≤0.3pp；单日探针 → medium"),
    ("kimi_allegretto_cn", "Kimi 会员 199", 199, "CNY", "kimi-k2.8", kimi_allegretto_probe_monthly_yi("kimi-k2.8"), "high", "社区付费 Allegretto(v1) 8 日受控探针（kimi-for-coding 现服 K2.8 Preview：7 日半价期精确 0.5× + 11-28 原价实测）；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增15.65亿（2026-12-02，标准档，high）：kimi-for-coding（K2.8 Preview）原价 5h 窗系数（输入 0.20 / 缓存读 0.001 / 输出 2.0），标准负载混合系数 0.01597/MTok，×25 窗/月＝15.65 亿（区间 15.45–15.68 亿）。8 个日期（含 7 次半价活动 0.5× 与 1 次活动后原价）完全一致；保留原 kimi-k2.7-code 历史行作对照；当前暂缺主流榜单分数"),
    # Kimi K3.1 Pro 其余 v1 档位（2026-12-29 补齐）—— 沿用 Allegretto 12.74 亿（high）按官方 4/20、60/20 倍率派生；
    #   Allegro 38.22 亿经 PR #338（magpie-single-model-weekly-round5-2026-12-22.json）K01 5 段纯 k3.1-pro 实测交叉验证（2.98×–3.00× Allegretto）；
    #   Andante ¥49 按官方限制仍不挂 K3+。
    ("kimi_moderato_cn", "Kimi 会员 99", 99, "CNY", "kimi-k3.1-pro", round(kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") * 4 / 20, 2), "medium", "199档 k3.1-pro 探针锚 12.74 亿 × 官方 4/20；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增2.55亿（2026-12-29，标准档，medium）：199 档实测锚 12.74 亿 × 官方 Code credits 倍率 4/20，非独立实测；Andante ¥49 按官方限制继续不挂 K3+"),
    ("kimi_allegro_cn", "Kimi 会员 699", 699, "CNY", "kimi-k3.1-pro", round(kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") * 60 / 20, 2), "medium", "199档 k3.1-pro 探针锚 12.74 亿 × 官方 60/20；经 K01 Allegro 5 段纯模型实测交叉验证（2.98×–3.00×）；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json；magpie-single-model-weekly-round5-2026-12-22.json", "新增38.22亿（2026-12-29，标准档，medium）：199 档实测锚 12.74 亿 × 官方 60/20；交叉验算 PR #338 K01 Allegro 5 段纯 k3.1-pro 实测（C1–C5 对照 Allegretto LP 系数比值 2.9771–2.9981×）吻合 3.00×，亦与 #182 kimi-k3 直测 37.95 亿（差 0.7%）一致"),
    # Kimi K3.2 Flash（v1）—— Allegretto 与 Allegro 均有独立实测（PR #341 / PR #352）；注意 Allegro 实测为 Allegretto 的 2.40×（非 3.00×）
    ("kimi_allegretto_cn", "Kimi 会员 199", 199, "CNY", "kimi-k3.2-flash", kimi_allegretto_k32_flash_monthly_yi(), "high", "付费 Allegretto(v1) 2 日 26 次受控探针 + /coding/v1/usages 4 位小数拟合（2026-12-22~12-23）；kimi-allegretto-k32-flash-round1-2026-12-23.json", "新增48.52亿（2026-12-29，标准档，high）：2026-12-22 窗口调整后 5h 窗占月池 8%（月池＝12.5 窗、7 天限额取消），26 次受控探针得 5h 窗系数（缓存读 0.0008 / 输入 0.04 / 输出 0.16，严格匹配官方标价 $0.006/$0.30/$1.20），标准负载下 48.52 亿/月（等效 $93.75/月＝¥625/月）；≤256K 上下文实测"),
    ("kimi_moderato_cn", "Kimi 会员 99", 99, "CNY", "kimi-k3.2-flash", round(kimi_allegretto_k32_flash_monthly_yi() * 4 / 20, 2), "medium", "199档 k3.2-flash 探针锚 48.52 亿 × 官方 4/20；kimi-allegretto-k32-flash-round1-2026-12-23.json", "新增9.70亿（2026-12-29，标准档，medium）：199 档实测锚 48.52 亿 × 官方 4/20 派生，非独立实测"),
    ("kimi_allegro_cn", "Kimi 会员 699", 699, "CNY", "kimi-k3.2-flash", kimi_allegro_k32_flash_monthly_yi(), "high", "维护者付费 Allegro(v1) K01 账号 7 段干净月池遥测（105.41pp、34,808 次调用，2026-12-23~12-26）；kimi-allegro-k32-flash-round1-2026-12-27.json", "新增116.46亿（2026-12-29，标准档，high）：7 段干净月池合计 105.41pp 得 $224.70/月（116.31 亿，wCV=0.88%），reset 后连续 84.22pp 得 $225.01/月（¥1,500.06/月，116.46 亿，wCV=0.55%），采整基准 $225/月（¥1,500/月）÷ 标准混合价 $0.01932/MTok＝116.46 亿/月；精确为 Allegretto 48.52 亿的 2.40×（并非 k3.1-pro 的 3.00×）"),
    # K2.7 Standard —— ¥199纯模型面板直接按月百分比反推；其余档按官方Code credits 1x/4x/20x/60x
    ("kimi_allegretto_cn", "Kimi 会员 199", 199, "CNY", "kimi-k2.7-code", kimi_k27_199_monthly_yi(), "medium", f"V2EX纯K2.7面板 {KIMI_K27_199_USED_TOKENS}/{KIMI_K27_199_MONTHLY_USED_FRACTION:.2%}=15.68亿；kimi-k27-round7-2026-09-08.json；kimi-k27-adoption-round8-2026-09-08.json", "新增K2.7 Standard独立点：采用直接月%反推15.68亿，不与较弱的699档混合样本取中点；可信范围约15.6~16.7亿。单一纯模型账号证据high，但跨账号/时期采用降为medium；未折算：只有 cache 读＋合计，缺 input/output 分项"),
    ("kimi_moderato_cn", "Kimi 会员 99", 99, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() * 4 / 20, 2), "medium", "199档×官方4/20；kimi-k27-adoption-round8-2026-09-08.json", "新增3.14亿：继承199档15.68亿与官方Code credits倍率；非独立实测"),
    ("kimi_andante_cn", "Kimi 会员 49", 49, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() / 20, 2), "medium", "199档×官方1/20；K2.7 Standard所有会员可用；kimi-k27-adoption-round8-2026-09-08.json", "新增0.78亿：继承199档15.68亿与官方Code credits倍率；非独立实测。该档仅排除K3，不排除K2.7 Standard"),
    ("kimi_allegro_cn", "Kimi 会员 699", 699, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() * 60 / 20, 2), "medium", "199档×官方60/20；kimi-k27-adoption-round8-2026-09-08.json", "新增47.04亿：继承199档15.68亿与官方Code credits倍率；独立699档K2.7占主导混合大样本缩回199档约16.74亿，仅作范围旁证"),
    # Kimi 新套餐（v2）—— 官方 2026-10-19 页：Go ¥49 / Plus ¥99 / Pro ¥199 / Max ¥699 / Ultra ¥1399，国际版 $19/$39/$99/$199；
    #   与旧套餐同价一一对应（Andante→Go、Moderato→Plus、Allegretto→Pro、Allegro→Max、Vivace→Ultra），
    #   取消周限额、只留滚动5h+月度共享池。2026-10-26 维护者裁定：新套餐额度 = 同价旧档 ×1/2。
    #   Go 档无 Kimi Code（官方「Go 不包含 Kimi Code」），不入点；Ultra 无 v1 对照，按官方 28/14=2× Max 派生。
    #   证据：kimi-v2-plans-round1-2026-10-26.json
    ("kimi_plus_cn", "Kimi Plus 99", 99, "CNY", "kimi-k3", round(kimi_199_monthly_yi() * 4 / 20 / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json", "新增1.95亿（v2）：Plus ¥99 接 Moderato ¥99 价位＝v1 3.89亿×1/2；取消周限额仅留5h+月池；非独立实测"),
    ("kimi_pro_cn", "Kimi Pro 199", 199, "CNY", "kimi-k3", round(kimi_199_monthly_yi() / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json", "新增9.73亿（v2）：Pro ¥199 接 Allegretto ¥199 价位＝v1 19.46亿×1/2；取消周限额仅留5h+月池；非独立实测"),
    ("kimi_max_cn", "Kimi Max 699", 699, "CNY", "kimi-k3", round(kimi_699_monthly_yi() / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；issue #182 直测换基", f"29.19→{round(kimi_699_monthly_yi() / 2, 2):g}亿（v2）：Max ¥699 接 Allegro ¥699 价位＝v1 {kimi_699_monthly_yi():g}亿×1/2，随 #182 直测换基；取消周限额仅留5h+月池；非独立实测"),
    ("kimi_ultra_cn", "Kimi Ultra 1399", 1399, "CNY", "kimi-k3", round(kimi_699_monthly_yi(), 2), "medium", "官方新套餐页「Ultra为Max的2倍」+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；issue #182 直测换基", f"58.38→{kimi_699_monthly_yi():g}亿（v2）：Ultra ¥1399 无 v1 同价对照，按官方 Agent 额度 28/14=2× Max 派生，随 #182 直测换基后与 v1 Allegro 同值；非独立实测"),
    ("kimi_plus_cn", "Kimi Plus 99", 99, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() * 4 / 20 / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json", "新增1.57亿（v2）：Plus ¥99 接 Moderato ¥99 价位＝v1 3.14亿×1/2；非独立实测"),
    ("kimi_pro_cn", "Kimi Pro 199", 199, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json", "新增7.84亿（v2）：Pro ¥199 接 Allegretto ¥199 价位＝v1 15.68亿×1/2；非独立实测"),
    ("kimi_max_cn", "Kimi Max 699", 699, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() * 60 / 20 / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json", "新增23.52亿（v2）：Max ¥699 接 Allegro ¥699 价位＝v1 47.04亿×1/2；非独立实测"),
    ("kimi_ultra_cn", "Kimi Ultra 1399", 1399, "CNY", "kimi-k2.7-code", round(kimi_k27_199_monthly_yi() * 60 / 20 / 2 * 2, 2), "medium", "官方新套餐页「Ultra为Max的2倍」+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json", "新增47.04亿（v2）：Ultra ¥1399 无 v1 同价对照，按官方 Agent 额度 28/14=2× Max 派生；数值恰同 v1 Allegro；非独立实测"),
    # Kimi 新套餐（v2）× kimi-k3.1-pro / kimi-k3.2-flash（2026-12-29 补齐）—— 沿用维护者裁定 v2 = 同价 v1 × 1/2、Ultra = 2× Max
    ("kimi_plus_cn", "Kimi Plus 99", 99, "CNY", "kimi-k3.1-pro", round(kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") * 4 / 20 / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增1.27亿（2026-12-29，v2，标准档）：Plus ¥99 接 Moderato ¥99 价位＝v1 2.55亿×1/2；非独立实测"),
    ("kimi_pro_cn", "Kimi Pro 199", 199, "CNY", "kimi-k3.1-pro", round(kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增6.37亿（2026-12-29，v2，标准档）：Pro ¥199 接 Allegretto ¥199 价位＝v1 12.74亿×1/2；非独立实测"),
    ("kimi_max_cn", "Kimi Max 699", 699, "CNY", "kimi-k3.1-pro", round(kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") * 60 / 20 / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增19.11亿（2026-12-29，v2，标准档）：Max ¥699 接 Allegro ¥699 价位＝v1 38.22亿×1/2；非独立实测"),
    ("kimi_ultra_cn", "Kimi Ultra 1399", 1399, "CNY", "kimi-k3.1-pro", round(kimi_allegretto_probe_monthly_yi("kimi-k3.1-pro") * 60 / 20, 2), "medium", "官方新套餐页「Ultra为Max的2倍」+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json", "新增38.22亿（2026-12-29，v2，标准档）：Ultra ¥1399 按官方 28/14=2× Max 派生，数值恰同 v1 Allegro；非独立实测"),
    ("kimi_plus_cn", "Kimi Plus 99", 99, "CNY", "kimi-k3.2-flash", round(kimi_allegretto_k32_flash_monthly_yi() * 4 / 20 / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegretto-k32-flash-round1-2026-12-23.json", "新增4.85亿（2026-12-29，v2，标准档）：Plus ¥99 接 Moderato ¥99 价位＝v1 9.70亿×1/2；非独立实测"),
    ("kimi_pro_cn", "Kimi Pro 199", 199, "CNY", "kimi-k3.2-flash", round(kimi_allegretto_k32_flash_monthly_yi() / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegretto-k32-flash-round1-2026-12-23.json", "新增24.26亿（2026-12-29，v2，标准档）：Pro ¥199 接 Allegretto ¥199 价位＝v1 48.52亿×1/2；非独立实测"),
    ("kimi_max_cn", "Kimi Max 699", 699, "CNY", "kimi-k3.2-flash", round(kimi_allegro_k32_flash_monthly_yi() / 2, 2), "medium", "官方新套餐页+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegro-k32-flash-round1-2026-12-27.json", "新增58.23亿（2026-12-29，v2，标准档）：Max ¥699 接 Allegro ¥699 价位＝v1 实测 116.46亿×1/2；非独立实测"),
    ("kimi_ultra_cn", "Kimi Ultra 1399", 1399, "CNY", "kimi-k3.2-flash", round(kimi_allegro_k32_flash_monthly_yi(), 2), "medium", "官方新套餐页「Ultra为Max的2倍」+维护者裁定v2=v1×1/2；kimi-v2-plans-round1-2026-10-26.json；kimi-allegro-k32-flash-round1-2026-12-27.json", "新增116.46亿（2026-12-29，v2，标准档）：Ultra ¥1399 按官方 28/14=2× Max 派生，数值恰同 v1 Allegro 实测；非独立实测"),
    # Kimi 海外 —— 不单画：官方 Code credits 倍率 1×/5×/15×/30× 与国内 1/4/20/60× 体系不同，且无绝对 token 证据；
    #   同名档按 KIMI_INTL 并入国内点、按国际版美元标价展示，仅海外档（Vivace $199）仍不画
    # 智谱 —— 官方周积分与三段积分系数按项目统一标准负载换算；忙时与闲时分开按月展示。
    *glm_rows(),
    # MiniMax —— 官方绝对月 token：国内 M3 发布文 + 2026-08 迁移说明；海外 M3 发布文（当时 $20/$50/$120，现价 $22/$55/$132）
    ("minimax_token_plus_cn", "MiniMax Token Plan Plus", 49, "CNY", "minimax-m3", 6.0, "high", "minimaxi.com/blog/minimax-m3 官方", "未折算：官方绝对 token 表，不套负载"),
    ("minimax_token_max_cn", "MiniMax Token Plan Max", 119, "CNY", "minimax-m3", 18.0, "high", "minimaxi.com/blog/minimax-m3 官方", "未折算：官方绝对 token 表，不套负载"),
    ("minimax_token_ultra_cn", "MiniMax Token Plan Ultra", 469, "CNY", "minimax-m3", 71.0, "high", "platform.minimaxi.com 迁移说明 2026-08-19", "发布时 55 亿，迁移后 71 亿；未折算：官方绝对 token 表，不套负载"),
    ("minimax_token_plus_global", "MiniMax Token Plan Plus (Global)", 22, "USD", "minimax-m3", 17.0, "high", "minimax.io/blog/minimax-m3 官方", "发布时 $20，现价 $22，额度未见调整；未折算：官方绝对 token 表，不套负载"),
    ("minimax_token_max_global", "MiniMax Token Plan Max (Global)", 55, "USD", "minimax-m3", 51.0, "high", "minimax.io/blog/minimax-m3 官方", "发布时 $50；未折算：官方绝对 token 表，不套负载"),
    ("minimax_token_ultra_global", "MiniMax Token Plan Ultra (Global)", 132, "USD", "minimax-m3", 98.0, "high", "minimax.io/blog/minimax-m3 官方", "发布时 $120；未折算：官方绝对 token 表，不套负载"),
    # 阿里 —— 《财经》2026-08 用 OpenCode 跑满周额度实测：阿里云套餐旗舰模型 ¥101/亿 → ¥200 ÷ 101 ≈ 1.98 亿/月。SubPlan 的 30 亿无实测依据，作废
    ("aliyun_coding_pro_cn", "阿里云百炼 Coding Plan Pro", 200, "CNY", "qwen3.7-plus", 1.98, "medium", "《财经》2026-08 实测 ¥101/亿", "档位未写明，按 ¥200 Pro 折算；旧值 30 亿作废；未折算：《财经》¥101/亿 无分项"),
    ("aliyun_coding_pro_global", "Alibaba Cloud Coding Plan Pro", 50, "USD", "qwen3.7-plus", 1.98, "low", "同 CN 档额度", "未折算：CN 档同源（《财经》¥101/亿），无分项"),
    # OpenCode Go —— 官网全量模型；美元额度 × 项目统一标准负载，旧请求估算仅作旁证。
    *opencode_go_rows(),
    # Command Code GOAT —— 官网每模型 allowance + 三段价；effective=min($70, allowance)；不含 Muse Code（仅5h请求窗）。
    *command_code_goat_rows(),
    # Ollama Cloud Pro/Max —— 官方 credits × 官方价表；DeepSeek 用 off-peak。
    *ollama_rows("ollama_pro", "Ollama Pro", 20, OLLAMA_PRO_CREDITS_USD),
    *ollama_rows("ollama_max", "Ollama Max", 100, OLLAMA_MAX_CREDITS_USD),
    # 阶跃 Step Plan 国内站 —— 官方 Credit 月池 × 人民币三段价；国际站月费不同、不另画。
    *stepfun_rows(),
    # 小米 MiMo Token Plan —— Credits 月池 × 分模型 burn 率；日/夜两情景点。
    *mimo_rows(),
    # 千问/阿里云百炼 Token Plan 个人版国内站 —— 官方月度 Credits（1 Credit=¥0.01，#247 遥测逐位闭环）× 人民币实时三段价。
    *aliyun_token_rows(),
    # OpenDesign Go —— 官方 $10/月共享 $60 credits（卡片 $220 为 0.27× 等效上限）× 官方 11 款 credit multiplier × 目录三段价。
    *open_design_rows(),
    # MiniMax M Plan 国内站 × DeepSeek V4.1 Flash —— 4 档 × 月/年付 × 闲时/忙时 = 16 行。
    *minimax_m_plan_rows(),
]

# ---- 不计额度（unmetered）订阅点：月费 ÷ 无界可用量 → $0/MTok。无 token 分母，图上用专用刻度位，不进对数换算。
#   元组：(id, name, price, cur, model, conf, src, note)。见 conventions.promotions。
SWE2_PROMO = CONVENTIONS["promotions"]["devin_swe2"]
UNMETERED = [
    ("devin_pro", "Devin Pro", 20, "USD", "swe-2", "medium",
     "2026-11-12 官方博客 https://devin.ai/blog/devin-teams-plan 宣布 Devin Desktop 与 CLI 的 SWE-2 在 Pro/Max/Teams 转为永久免费；https://devin.ai/pricing 标 Free use of SWE-2 无截止日；https://docs.devin.ai/desktop/models 仍残留 through November 30, 2026 字样；official-devin-swe2-free-policy-conflict-2026-11-19.json；devin-swe2-round1-2026-09-12.json",
     "维持≈$0/MTok（记0，2026-11-21 去掉已过期的 2026-10-31 促销截止标签）：2026-11-12 官方博客与定价页宣布 SWE-2 在 Devin Desktop 与 CLI 对 Pro/Max/Teams 转为常设免费（无并发上限→分母无界）；取最便宜可得档 Pro $20，Max 同 Y 更贵不重复画；边界与官方表面冲突留注：①仅限 Desktop/CLI，不含 Devin Cloud 会话（Teams 另有最多 2 并发 Cloud Free mode）；②docs.devin.ai/desktop/models 今日仍残留免费至 2026-11-30（之后 $3/$15/cached $0.30）字样，留待 12-01 复核；③社区单帖猜测先扣剩余周额度未获官方证实（mirrercrouse-devin-swe2-weekly9-x-2026-11-16.json），维持 medium"),
]

# ---- 同一套餐内推更多模型：(基准 plan_id, 基准模型, 新模型, token 倍率, 置信度, 依据, 是否进精选图)
#   倍率 = 基准模型混合标价 / 新模型混合标价（订阅按 compute cost / credits 计量时成立）；Anthropic Fable 用 Reddit 实测订阅内权重
RATIO_COMPOSER = blended(0.5, 2, 6) / blended(0.2, 0.5, 2.5)   # Grok 4.6 → Composer 2.5 Standard ≈ 2.57110
RATIO_COMPOSER_FAST = blended(0.5, 2, 6) / blended(0.5, 3, 15)
RATIO_SONNET = round(blended(0.5, 5, 25) / blended(0.2, 2, 10), 2)       # Opus → Sonnet 5 = 2.5
# Opus 5.5 → Sonnet 5.5 / Haiku 5.5：5.5 家族统一锚 Pro×Opus5.5 实测池（$1,279.46/月 list-worth，图取整 $1,280）
# Pro × Sonnet 5.5 / Haiku 5.5 仍按 2026-09-29 的 Opus 锚 30.54 亿做价格比派生。
# 2026-11-10 把维护者 5h 窗并进 Opus 5.5 后，这两行不跟着改。
CLAUDE_PRO_OPUS55_PRICE_RATIO_ANCHOR_YI = 30.54
RATIO_SONNET55 = blended_anthropic(0.2, 5.0, 20.0) / blended_anthropic(0.1, 2.5, 10.0)   # Sonnet 5.5 降价后 = 2.0
# Haiku 5.5 分段价（platform.claude.com pricing，2026-10-08 核对）：≤100K / >100K（5×）两档 (cached, 写5m, 出)。
#   2026-10-08 裁定按 token 计 90% 落 ≤100K 档、10% 落 >100K 档混合（社区说法「约 90% 请求 <100K」，
#   请求数占比折到 token 会低估 >100K 档份额，暂作近似）；纯 ≤100K、50/50 两口径留对照
HAIKU55_LE100K_SHARE = 0.9
HAIKU55_BLEND = (HAIKU55_LE100K_SHARE * blended_anthropic(*HAIKU55_LE100K)
                 + (1 - HAIKU55_LE100K_SHARE) * blended_anthropic(*HAIKU55_GT100K))  # 0.021455
RATIO_HAIKU55 = blended_anthropic(0.2, 5.0, 20.0) / HAIKU55_BLEND  # Haiku 5.5 90/10 混合 ≈ 19.53
RATIO_HAIKU55_LE100K = blended_anthropic(0.2, 5.0, 20.0) / blended_anthropic(*HAIKU55_LE100K)  # ≈ 27.34（不采）
RATIO_HAIKU55_5050 = blended_anthropic(0.2, 5.0, 20.0) / ((blended_anthropic(*HAIKU55_LE100K) + blended_anthropic(*HAIKU55_GT100K)) / 2)  # ≈ 9.11（不采）
# Factory Droid 官方模型倍率（docs.factory.ai/docs/models，2026-09-29）：Standard Usage 按 list-worth × 倍率计，
#   Opus 5.5 = 1.6×；同池其他模型 = Opus 5.5 采用值 × 1.6 / 倍率。† 为促销倍率，见 DROID_PROMO_MULTIPLIERS。
DROID_OPUS55_MULTIPLIER = 1.6
DROID_MULTIPLIERS = {
    "claude-fable-5.1": 4, "claude-fable-5": 4, "claude-opus-5": 2, "claude-opus-4.8": 2, "claude-sonnet-5.5": 0.8,
    "gpt-6-astra": 4, "gpt-6-sol": 0.8, "gpt-6-luna": 0.04,
    "gpt-5.6-sol": 1.6, "gpt-5.6-terra": 0.8, "gpt-5.6-luna": 0.08,
    "gemini-3.8-flash": 0.3, "gemini-3.7-flash": 0.3, "grok-4.7": 0.8, "grok-4.6": 0.8,
    "inkling": 0.4, "mistral-medium-3.5": 0.6, "glm-5.3-flash": 0.06, "glm-5.3": 0.56, "glm-5.2": 0.56,
    "glm-5.2-fast": 0.84, "kimi-k3": 1.2, "qwen3.8-max": 0.8, "nemotron-3-ultra": 0.24,
    "deepseek-v4.1-flash": 0.12, "minimax-m3": 0.12,
}
DROID_PROMO_MULTIPLIERS = {"gpt-5.6-sol": ("2026-11-22", 2), "gemini-3.8-flash": ("2027-01-01", 0.6),
                           "gemini-3.7-flash": ("2027-01-01", 0.6)}
DROID_CORE_MODELS = {"inkling", "mistral-medium-3.5", "glm-5.3-flash", "glm-5.3", "glm-5.2", "glm-5.2-fast", "kimi-k3",
                     "qwen3.8-max", "nemotron-3-ultra", "deepseek-v4.1-flash", "minimax-m3"}


def droid_derived_note(model: str) -> str:
    m = DROID_MULTIPLIERS[model]
    note = (f"Factory官方倍率 Opus 5.5 {DROID_OPUS55_MULTIPLIER:g}× / {model} {m:g}×：同一 Standard Usage 池按倍率折算，"
            f"非该模型实测；沿用 Opus 5.5 行 Anthropic 档负载，未按各模型自身价差重算；docs.factory.ai/docs/models；"
            "droid-model-multipliers-2026-09-29.json")
    promo = DROID_PROMO_MULTIPLIERS.get(model)
    if promo:
        note += f"；{m:g}×为促销倍率，{promo[0]}后恢复{promo[1]:g}×（届时约{DROID_OPUS55_MULTIPLIER / promo[1]:g}×Opus），到期须复核"
    if model in DROID_CORE_MODELS:
        note += "；Droid Core 模型先扣 Standard Usage，用尽后另有免费开源池（独立限额未实测），本值只计 Standard Usage 部分"
    return note


DERIVED = [
    # OpenAI：Terra/5.5仍按三段credits与项目统一标准负载从Sol换算；Luna已有独立实测，不再从Sol派生
    *[(pid, "gpt-5.6-sol", model, blended(10, 100, 500) / blended(*rates), "medium",
       f"https://learn.chatgpt.com/docs/pricing 三段credits（cache/input/output）Sol=10/100/500，对比{rates}；旧倍率{old_ratio}、旧月额度{sol_yi * old_ratio:g}亿作废；保留Sol基准，按项目统一标准负载重算；见audit-round4-2026-09-05.json",
       pid != "chatgpt_pro_10x" and model != "gpt-5.6-terra")
      for pid, sol_yi in (("chatgpt_plus", 6.16), ("chatgpt_pro_10x", 61.6), ("chatgpt_pro_20x", CHATGPT_PRO20X_SOL_MONTHLY_YI))
      for model, rates, old_ratio in (("gpt-5.6-terra", (5, 50, 300), 2),
                                      ("gpt-5.5", (12.5, 125, 750), 0.8))],
    # Anthropic：Sonnet 5 标价 = Opus 的 0.4 → ×2.5；Opus 4.8 与 Opus 5 同价 → ×1；Fable 订阅内权重统一 6.5×（Reddit x5 档 4.25 系 typed meter 软读数、与确认 2× 周池比矛盾，不采），且最多占周额度 50%
    ("claude_pro", "claude-opus-5", "claude-sonnet-5", RATIO_SONNET, "medium", "69.05→64.725亿：基准随 Opus5 折算 27.62→25.89 ×标价比2.5，非Sonnet实测（更早链 39.7→46.95→69.05 为 raw 口径）；community-issues-round1-2026-09-29.json；workload-conversion-round1-2026-09-30.json", True),
    ("claude_pro", "claude-opus-5", "claude-opus-4.8", 1.0, "low", "与Opus5同价同池，27.62→25.89亿随 Opus5 折算基准派生（更早18.78为round8面板、27.62为#53 raw）；历史实测15.88亿留作round5前证据不覆盖；community-issues-round1-2026-09-29.json、claude-adoption-round8-2026-09-20.json；workload-conversion-round1-2026-09-30.json", False),
    ("claude_max_20x", "claude-opus-5", "claude-sonnet-5", RATIO_SONNET, "medium", "旧200亿→392.5亿，low→medium；157×Opus/Sonnet标价比2.5，9/14永久口径派生，非Sonnet实测；claude-adoption-round6-2026-09-06.json", True),
    ("claude_max_20x", "claude-opus-5", "claude-opus-4.8", 1.0, "low", "旧80亿→157亿；与Opus5同价，9/14永久基准派生；claude-adoption-round6-2026-09-06.json", False),
    ("claude_max_20x", "claude-opus-5", "claude-fable-5", 0.5 / 6.5, "low", "旧6.152亿→12.077亿；157×0.5/6.5，不再预舍入倍率；订阅内6.5×权重且限周额度50%，9/14永久口径派生；claude-adoption-round6-2026-09-06.json", True),
    ("claude_max_5x", "claude-opus-5", "claude-sonnet-5", RATIO_SONNET, "low", "旧89亿→196.25亿；78.5×标价比2.5，9/14永久口径派生；claude-adoption-round6-2026-09-06.json", False),
    ("claude_max_5x", "claude-opus-5", "claude-fable-5", 0.5 / 4.25, "low", "维持9.235亿：x5档唯一实测权重4.25×（Reddit 1vx0k69，原帖自标typed meter偏软）；注意与确认2×池比矛盾——若20x=12.077亿成立则5x按池比应约6.04亿，但那需要无实测的统一权重假设，裁定按实测数据来；claude-adoption-round7-2026-09-14.json", False),
    # Fable 5.1：20x 已按 round3 同框样本挂 30.06亿（SUBS 直测行）；5x 借其隐含权重 2.61 派生，
    #   注意 Fable5 权重两档本就不同（6.5/4.25），跨档同权重只是假设 → low
    ("claude_max_5x", "claude-opus-5", "claude-fable-5.1", CLAUDE_FABLE_WEEKLY_CAP / CLAUDE_FABLE51_W, "low", f"15.03→{78.5*CLAUDE_FABLE_WEEKLY_CAP/CLAUDE_FABLE51_W:g}亿：78.5×0.5/{CLAUDE_FABLE51_W:.2f}——借20x同框样本隐含权重派生（round9 时间线校正后权重2.61→4.54），非独立实测；单权重跨档沿用仍属假设（Fable5 两档不同为前车之鉴）；claude-fable51-round3/round9", False),
    # Opus 5.5：20x 按 MiaAI 窗×5.5 窗/周与 Pro×10 加权 315.38亿（Pro 腿仍是 #52+Reddit，不含 2026-11-07 窗）；
    # Pro 本身在 SUBS 行按 #52+Reddit+维护者 12.5pp 合并。
    #   5x 按裁定的 20x=5x×2 周池关系由 20x 采用值 ÷2 派生（同 Opus 5 行 157÷2）——2026-09-27 裁定两档精确同价并为一点 → low（标价混合比法 152.64亿 差1.2% 留作备选口径）
    # Sonnet 5.5 / Haiku 5.5（2026-10-08 Haiku 发布日入）：X @1kartikkabadi1 推算图，全部按同套餐 Opus 5.5 锚
    #   × 标价混合价比派生，非实测（池权重=价格比假设，Haiku ~19.5× 外推敏感 → 全档 low）；
    #   Haiku 按 90/10 分段混合（2026-10-08 裁定），纯 ≤100K 与 50/50 留注；5x 锚同套餐 Opus 5.5 直测行（2026-10-08 裁定，不再借 20x÷2）
    ("claude_pro", "claude-opus-5.5", "claude-haiku-5.5", RATIO_HAIKU55, "low", f"新增{CLAUDE_PRO_OPUS55_PRICE_RATIO_ANCHOR_YI*RATIO_HAIKU55:.2f}亿：Pro Opus5.5 实测锚 {CLAUDE_PRO_OPUS55_PRICE_RATIO_ANCHOR_YI:g}亿 × 混合价比 {RATIO_HAIKU55:.4f}（Opus5.5 $0.419 vs Haiku5.5 90/10 分段混合 ${HAIKU55_BLEND:.6f}：≤100K 档 $0.015325 占 90%、>100K 档 $0.076625 占 10%，2026-10-08 裁定按 token 近似 90% 落 ≤100K；社区说法为约 90% 请求 <100K，按请求数折 token 会低估 >100K 份额）；不采：纯 ≤100K 档 {CLAUDE_PRO_OPUS55_PRICE_RATIO_ANCHOR_YI*RATIO_HAIKU55_LE100K:.2f}亿、50/50 {CLAUDE_PRO_OPUS55_PRICE_RATIO_ANCHOR_YI*RATIO_HAIKU55_5050:.2f}亿；X @1kartikkabadi1 推算图；claude-haiku55-round1-2026-10-08.json", True),
    # Opus 5.6 / Sonnet 5.6 × Pro（2026-12-29）：同号单日 5h 窗对照实证 5.6 与 5.5 标价及扣减权重均 1:1 一致，
    #   由已详尽实测的 Pro 5.5 锚点 1:1 派生（low）；该第三方账号绝对池异常偏低（~$15/5h、~$187/周）且当日被封，仅留作异常观察不采信。
    ("claude_pro", "claude-opus-5.5", "claude-opus-5.6", 1.0, "low", f"新增{claude_pro_opus55_monthly_yi():g}亿（2026-12-29，Anthropic 档，low）：与 Opus 5.5 官方三段价与缓存写完全一致（$0.2/$4/$20，5m 写 $5 / 1h 写 $8），同号单日 5h 窗对照（Claude Code 2.1.358，2026-12-29）证实 Opus 5.6（$14.0–15.4/5h）与 Opus 5.5（$13.2–15.6/5h）同池 1:1 扣减，故按 Pro Opus 5.5 基准 {claude_pro_opus55_monthly_yi():g}亿 1:1 派生。同账号 7d 12%→22% 绝对周池偏低（~$187/周、~$15/5h）且当日被封，存在第三方号风控限流嫌疑，绝对池值仅留观察不采信；Max 5x/20x 暂不跨档派生。证据：claude-pro-56-weight-parity-and-anomaly-2026-12-29.json；goat-sonnet56-savant15-ergo-cache-write-round1-2026-12-22.json。", True),
    ("claude_pro", "claude-sonnet-5.5", "claude-sonnet-5.6", 1.0, "low", f"新增{claude_pro_sonnet55_monthly_yi():g}亿（2026-12-29，Anthropic 档，low）：与 Sonnet 5.5 官方三段价与缓存写完全一致（$0.1/$2/$10，5m 写 $2.5 / 1h 写 $4），同号单日 5h 窗对照（Claude Code 2.1.358，2026-12-29）证实 Sonnet 5.6（$10.0/5h）与 Sonnet 5.5（$9.9–10.1/5h）同池 1:1 扣减，且 Sonnet 对 Opus 维持 ~1.5×/USD 权重（与 2026-12-08 A-B-A 实测闭合），故按 Pro Sonnet 5.5 基准 {claude_pro_sonnet55_monthly_yi():g}亿 1:1 派生。同账号绝对池偏低且当日被封，绝对值仅作观察不采信；Max 5x/20x 暂不跨档派生。证据：claude-pro-56-weight-parity-and-anomaly-2026-12-29.json；goat-sonnet56-savant15-ergo-cache-write-round1-2026-12-22.json。", True),
    ("claude_max_20x", "claude-opus-5.5", "claude-sonnet-5.5", RATIO_SONNET55, "low", f"新增{CLAUDE_OPUS55_MAX20X_MONTHLY_YI*RATIO_SONNET55:.2f}亿：20x Opus5.5 采用值 {CLAUDE_OPUS55_MAX20X_MONTHLY_YI:g}亿 × 混合价比 {RATIO_SONNET55:g}，同 Pro 口径派生非实测；claude-haiku55-round1-2026-10-08.json", True),
    ("claude_max_20x", "claude-opus-5.5", "claude-haiku-5.5", RATIO_HAIKU55, "low", f"新增{CLAUDE_OPUS55_MAX20X_MONTHLY_YI*RATIO_HAIKU55:.2f}亿：20x Opus5.5 采用值 {CLAUDE_OPUS55_MAX20X_MONTHLY_YI:g}亿 × 混合价比 {RATIO_HAIKU55:.4f}（Haiku5.5 90/10 分段混合），同 Pro 口径派生非实测；外推幅度大，若池权重偏离价格比须重推；不采：纯 ≤100K {CLAUDE_OPUS55_MAX20X_MONTHLY_YI*RATIO_HAIKU55_LE100K:.2f}亿、50/50 {CLAUDE_OPUS55_MAX20X_MONTHLY_YI*RATIO_HAIKU55_5050:.2f}亿；claude-haiku55-round1-2026-10-08.json", True),
    ("claude_max_5x", "claude-opus-5.5", "claude-sonnet-5.5", RATIO_SONNET55, "low", f"新增{claude_max5x_opus55_monthly_yi()*RATIO_SONNET55:.2f}亿：5x Opus5.5 直测锚 {claude_max5x_opus55_monthly_yi():g}亿 × 混合价比 {RATIO_SONNET55:g}，同 Pro 口径派生非实测；2026-10-08 裁定锚同套餐直测行，不用 20x÷2（得 {CLAUDE_OPUS55_MAX20X_MONTHLY_YI*RATIO_SONNET55/CLAUDE_WEEKLY_20X_TO_5X:.2f}亿，不采）；claude-haiku55-round1-2026-10-08.json", False),
    ("claude_max_5x", "claude-opus-5.5", "claude-haiku-5.5", RATIO_HAIKU55, "low", f"新增{claude_max5x_opus55_monthly_yi()*RATIO_HAIKU55:.2f}亿：5x Opus5.5 直测锚 {claude_max5x_opus55_monthly_yi():g}亿 × 混合价比 {RATIO_HAIKU55:.4f}（Haiku5.5 90/10 分段混合），同 Pro 口径派生非实测；2026-10-08 裁定锚同套餐直测行，不用 20x÷2；不采：纯 ≤100K {claude_max5x_opus55_monthly_yi()*RATIO_HAIKU55_LE100K:.2f}亿、50/50 {claude_max5x_opus55_monthly_yi()*RATIO_HAIKU55_5050:.2f}亿；claude-haiku55-round1-2026-10-08.json", False),
    # Astra Pro $100 档：沿用 Sol 档间比例由 20x 采用值派生（2026-10-30 起档位 5x→10x，比例 4×→2×）；prolite 同框 2.31亿/周≈9.2亿/月量级接近（多代理高负载偏大，不直接采）
    ("chatgpt_pro_10x", "gpt-5.6-sol", "gpt-6-astra", CHATGPT_PRO20X_ASTRA_MONTHLY_YI / CHATGPT_PRO20X_SOL_MONTHLY_YI, "low", f"9.10→{61.6*CHATGPT_PRO20X_ASTRA_MONTHLY_YI/CHATGPT_PRO20X_SOL_MONTHLY_YI:g}亿：{CHATGPT_PRO20X_ASTRA_MONTHLY_YI:g}×61.6/{CHATGPT_PRO20X_SOL_MONTHLY_YI:g}（沿用Sol 20x→10x档间比例，2026-10-30 起 $100 档 5x→10x、比例4×→2×，基准随Sol 20x加权值联动{CHATGPT_PRO20X_SOL_MONTHLY_YI/61.6:.2f}×）；round12 codex#45085 prolite同框2.31亿/周≈9.2亿/月量级接近但为多代理Astra High放大样本，不直接采；chatgpt-astra-sameframe-round13-2026-09-20.json；chatgpt-pro-10x-round1-2026-10-30.json", False),
    # Pro 档 Fable 5/5.1 套餐内不可用（走 usage credits，官方 high），不挂点
    # Cursor：池按 compute cost 计（官方），Composer 2.5 标价 $0.5/$0.2/$2.5；Grok 4.5 与 4.6 同价
    ("cursor_ultra", "grok-4.6", "composer-2.5", RATIO_COMPOSER, "medium", f"旧80亿基准→77.37亿×统一标准负载倍率{RATIO_COMPOSER:.6f}；随round8标准中间值联动，非Composer实测；见cursor-adoption-round8-2026-09-06.json", True),
    ("cursor_ultra", "grok-4.6", "grok-4.5", 1.0, "medium", "旧80亿→77.37亿，继承round8标准基准；Cursor官方models-and-pricing两模型同价，非Grok4.5独立实测；不采用xAI公开API缓存价差；见cursor-adoption-round8-2026-09-06.json", False),
    ("cursor_pro", "grok-4.6", "composer-2.5", RATIO_COMPOSER, "medium", "Standard：官方Cursor三段价混合比；旧12.079亿用舍入倍率2.57，现保留完整精度", True),
    ("cursor_pro_plus", "grok-4.6", "composer-2.5", RATIO_COMPOSER, "low", f"旧21.33亿基准→20.63亿×统一标准负载倍率{RATIO_COMPOSER:.6f}；随round8的Ultra77.37×800/3000联动，保留跨档假设；见cursor-adoption-round8-2026-09-06.json", False),
    # xAI：订阅面板额度与公开API标价不同；4.5暂按同订阅4.6额度，非API同价断言
    ("supergrok_heavy", "grok-4.6", "grok-4.5", 1.0, "medium", "维持同订阅额度假设51.6亿（4.6折算基准随动），尚无4.5独立面板实测；xAI API缓存价差不能直接映射订阅周池；与Cursor渠道分开", False),
    ("supergrok", "grok-4.6", "grok-4.5", 1.0, "medium", "维持同订阅额度假设5.16亿（4.6折算基准随动），尚无4.5独立面板实测；xAI API缓存价差不能直接映射订阅周池；与Cursor渠道分开", False),
    # Factory Droid：按官方模型倍率由 Opus 5.5 实测折算（2026-09-29 裁定，全部 medium）
    *[("droid_max", "claude-opus-5.5", model, DROID_OPUS55_MULTIPLIER / m, "medium", droid_derived_note(model), False)
      for model, m in DROID_MULTIPLIERS.items()],
    # MiniMax：M2.7 与 M3 同价，同一额度
    ("minimax_token_plus_cn", "minimax-m3", "minimax-m2.7", 1.0, "medium", "与 M3 同价；未折算：官方绝对 token 表，不套负载", False),
    ("minimax_token_plus_global", "minimax-m3", "minimax-m2.7", 1.0, "medium", "与 M3 同价；未折算：官方绝对 token 表，不套负载", False),
]

# ---- 按量 API 基线：(id, name, model, cached, input, output) USD/MTok；用项目统一标准负载折成混合价
METERED_NOTES = {
    "deepseek_v41_flash_offpeak": "旧0.00811（¥0.02/¥1/¥4÷6.7787）→0.00825；改用官方美元标价 cached/input/output=$0.003/$0.15/$0.60，套项目统一标准负载。不再用人民币÷项目汇率。api-docs.deepseek.com 2026-09-10；确认；list-prices-deepseek-v41-round2-2026-09-10.json。旧V4点按裁定不改。",
    "deepseek_v41_flash_peak": "旧0.01623（¥0.04/¥2/¥8÷6.7787）→0.01650；改用官方美元标价 cached/input/output=$0.006/$0.30/$1.20，套项目统一标准负载。高峰=闲时2倍。api-docs.deepseek.com 2026-09-10；确认；list-prices-deepseek-v41-round2-2026-09-10.json。旧V4点按裁定不改。",
}
METERED_NOTES["anthropic_haiku55_api"] = (
    f"Anthropic 档混合价 ${HAIKU55_BLEND:.6f}/MTok＝≤100K 档 ${blended_anthropic(*HAIKU55_LE100K):g}（cached 0.01/写5m 0.125/out 0.5）×90%"
    f"＋>100K 档 ${blended_anthropic(*HAIKU55_GT100K):g}（cached 0.05/写5m 0.625/out 2.5）×10%；每档 × Anthropic 统一负载 "
    f"{ANTHROPIC_MIX['cache']:.1%}/{ANTHROPIC_MIX['cacheWrite']:.2%}/{ANTHROPIC_MIX['output']:.2%}（普通输入份额按5分钟缓存写入价计）；"
    "90/10 为 2026-10-08 裁定的 token 近似（社区说法约 90% 请求 <100K）；纯 ≤100K 口径 $0.015325、50/50 口径 $0.045975 不采")
# 分段价模型按裁定的档位混合价覆盖单档混合价
METERED_MIX_OVERRIDE = {"anthropic_haiku55_api": HAIKU55_BLEND}
METERED = [
    ("deepseek_v41_flash_offpeak", "DeepSeek V4.1 Flash API 闲时", "deepseek-v4.1-flash", 0.003, 0.15, 0.60, "https://api-docs.deepseek.com/quick_start/pricing/；list-prices-deepseek-v41-round2-2026-09-10.json"),
    ("deepseek_v41_flash_peak", "DeepSeek V4.1 Flash API 忙时", "deepseek-v4.1-flash", 0.006, 0.30, 1.20, "https://api-docs.deepseek.com/quick_start/pricing/；list-prices-deepseek-v41-round2-2026-09-10.json"),
    ("deepseek_v4_flash_offpeak", "DeepSeek V4 Flash API 闲时", "deepseek-v4-flash", 0.007, 0.22, 0.66, "api-docs.deepseek.com"),
    ("deepseek_v4_flash_peak", "DeepSeek V4 Flash API 忙时", "deepseek-v4-flash", 0.014, 0.44, 1.32, "api-docs.deepseek.com"),
    ("deepseek_v4_pro_offpeak", "DeepSeek V4 Pro API 闲时", "deepseek-v4-pro", 0.022, 0.66, 1.98, "api-docs.deepseek.com"),
    ("deepseek_v4_pro_peak", "DeepSeek V4 Pro API 忙时", "deepseek-v4-pro", 0.044, 1.32, 3.96, "api-docs.deepseek.com"),
    ("openai_sol_api", "GPT-5.6 Sol API", "gpt-5.6-sol", 0.4, 4.0, 20.0, "developers.openai.com"),
    ("xai_grok46_api", "Grok 4.6 API (<200k)", "grok-4.6", 0.5, 2.0, 6.0, "docs.x.ai"),
    ("xai_grok47_api", "Grok 4.7 API (<200k)", "grok-4.7", 0.5, 2.0, 6.0, "docs.x.ai；2026-09-21发布与4.6同价；>200K档$1/$4/$12保留在research"),
    ("mimo_v26_pro_api", "MiMo V2.6 Pro API", "mimo-v2.6-pro", 0.0036, 0.435, 0.87, "OpenRouter/GOAT/OpenCode三渠道一致价；小米官方计价页未列V2.6档；mimo-v26-grok47-catalogs-round1-2026-09-22.json"),
    ("mimo_v26_flash_api", "MiMo V2.6 Flash API", "mimo-v2.6-flash", 0.0028, 0.14, 0.28, "同上；mimo-v26-grok47-catalogs-round1-2026-09-22.json"),
    ("mimo_v26_pro_ultraspeed_api", "MiMo V2.6 Pro UltraSpeed API", "mimo-v2.6-pro-ultraspeed", 0.036, 4.35, 8.70, "速度档按Pro价10×（GOAT文档官方明示）；同上"),
    # 2026-09-06 补齐 Claude 与 GPT-5.6 其余档的官方按量价，让 Claude / ChatGPT 订阅点在同榜有 API 基线可比
    ("anthropic_opus5_api", "Claude Opus 5 API", "claude-opus-5", 0.5, 5.0, 25.0, "platform.claude.com/docs/en/about-claude/pricing"),
    ("anthropic_sonnet5_api", "Claude Sonnet 5 API", "claude-sonnet-5", 0.2, 2.0, 10.0, "platform.claude.com/docs/en/about-claude/pricing"),
    ("anthropic_fable5_api", "Claude Fable 5 API", "claude-fable-5", 1.0, 10.0, 50.0, "platform.claude.com/docs/en/about-claude/pricing"),
    ("anthropic_fable51_api", "Claude Fable 5.1 API", "claude-fable-5.1", 0.25, 10.0, 50.0, "platform.claude.com/docs/en/about-claude/pricing；cache read $0.25=base input×0.025（其他模型0.1×），in/out 与 Fable 5 同价；claude-fable51-round1-2026-09-13.json"),
    ("anthropic_fable52_api", "Claude Fable 5.2 API", "claude-fable-5.2", 0.2, 8.0, 40.0, "https://platform.claude.com/docs/en/about-claude/pricing；base input $8/out $40（较 Fable 5.1 降 20%），cache read $0.20=base input×0.025，写 $10/5m $16/1h；list-prices-nov2026-round1-2026-11-21.json"),
    ("anthropic_opus55_api", "Claude Opus 5.5 API", "claude-opus-5.5", 0.2, 4.0, 20.0, "platform.claude.com/docs/en/about-claude/pricing；cache read $0.20=base input×0.05（其他模型0.1×）、写 $5/5m $8/1h、Fast $8/$40；claude-opus55-round1-2026-09-23.json"),
    ("anthropic_sonnet55_api", "Claude Sonnet 5.5 API", "claude-sonnet-5.5", 0.1, 2.0, 10.0, "platform.claude.com/docs/en/about-claude/pricing；2026-09-28 发布价 cache read $0.20（同 Sonnet 5），Haiku 5.5 发布日降至 $0.10=base input×0.05（同 Opus 5.5 口径）；in/out 与写 $2.5/5m 不变；claude-haiku55-round1-2026-10-08.json"),
    ("anthropic_opus56_api", "Claude Opus 5.6 API", "claude-opus-5.6", 0.2, 4.0, 20.0, "platform.claude.com/docs/en/about-claude/pricing；2026-12-22 发布，维持 Opus 5.5 标价（cached $0.20/in $4/out $20、写 $5/5m $8/1h）；goat-sonnet56-savant15-ergo-cache-write-round1-2026-12-22.json；claude-pro-56-weight-parity-and-anomaly-2026-12-29.json"),
    ("anthropic_sonnet56_api", "Claude Sonnet 5.6 API", "claude-sonnet-5.6", 0.1, 2.0, 10.0, "platform.claude.com/docs/en/about-claude/pricing；2026-12-22 发布，维持 Sonnet 5.5 标价（cached $0.10/in $2/out $10、写 $2.5/5m $4/1h）；goat-sonnet56-savant15-ergo-cache-write-round1-2026-12-22.json；claude-pro-56-weight-parity-and-anomaly-2026-12-29.json"),
    ("anthropic_haiku55_api", "Claude Haiku 5.5 API", "claude-haiku-5.5", 0.01, 0.1, 0.5, "platform.claude.com/docs/en/about-claude/pricing；2026-10-08 发布，迄今最便宜最快迷你模型，官方称平均比 Haiku 4.5 便宜 ~75%；≤100K 档 cached $0.01/in $0.10/out $0.50、写 $0.125/5m；>100K 档 5×（cached $0.05/in $0.50/out $2.50、写 $0.625/5m）；按 90/10 分段混合；claude-haiku55-round1-2026-10-08.json"),
    ("openai_astra62_api", "GPT-6.2 Astra API", "gpt-6.2-astra", 0.4, 8.0, 40.0, "https://developers.openai.com/api/docs/models/gpt-6.2-astra.md；https://openai.com/index/introducing-gpt-6-2-astra-sol/；2026-11-17 发布，较 GPT-6 Astra 降价 20%，30m 缓存写 $10 不进标准负载；official-gpt-62-astra-sol-api-2026-11-19.json"),
    ("openai_astra63_api", "GPT-6.3 Astra API", "gpt-6.3-astra", 0.4, 8.0, 40.0, "https://developers.openai.com/api/docs/models/gpt-6.3-astra.md；https://openai.com/index/introducing-gpt-6-3-astra/；2026-12-11 发布，维持 GPT-6.2 Astra 短上下文（≤272K）标准标价 $0.40/$8/$40，30m 缓存写 $10 不进标准负载；list-prices-gpt63-astra-2026-12-27.json"),
    ("openai_sol62_api", "GPT-6.2 Sol API", "gpt-6.2-sol", 0.1, 2.0, 10.0, "https://openai.com/index/introducing-gpt-6-2-astra-sol/；2026-11-17 发布，维持 GPT-6.1 Sol API 三段价；official-gpt-62-astra-sol-api-2026-11-19.json"),
    ("openai_terra_api", "GPT-5.6 Terra API", "gpt-5.6-terra", 0.2, 2.0, 12.0, "developers.openai.com"),
    ("openai_luna_api", "GPT-5.6 Luna API", "gpt-5.6-luna", 0.02, 0.2, 1.2, "developers.openai.com"),
    ("google_ai_carbon_api", "Gemini 4 Carbon API", "gemini-4-carbon", 0.2, 4.0, 20.0, "https://ai.google.dev/gemini-api/docs/pricing；2026-11-30 导入价（$0.10/$2/$10）到期，2026-12-01 起恢复常设 $0.20/$4/$20；list-prices-dec2026-round1-2026-12-02.json"),
    ("google_ai_neon_api", "Gemini 4 Neon API", "gemini-4-neon", 0.15, 3.0, 15.0, "https://ai.google.dev/gemini-api/docs/pricing；2026-11-18 发布常设标价 $0.15/$3/$15；list-prices-nov2026-round1-2026-11-21.json"),
    ("google_ai_argon_api", "Gemini 4 Argon API", "gemini-4-argon", 0.2, 4.0, 20.0, "https://ai.google.dev/gemini-api/docs/pricing；2026-12-01 08:00 UTC 导入价（$0.10/$2/$10）到期，恢复常设 $0.20/$4/$20；list-prices-dec2026-round1-2026-12-02.json"),
    ("google_ai_hydrogen_api", "Gemini 4 Hydrogen API", "gemini-4-hydrogen", 0.075, 1.5, 7.5, "https://ai.google.dev/gemini-api/docs/pricing；付费档常设标价 $0.075/$1.50/$7.50（免费档限流且用于改进产品，不作按量价）；list-prices-nov2026-round1-2026-11-21.json"),
    ("kimi_k31_pro_api", "Kimi K3.1 Pro API", "kimi-k3.1-pro", 0.2, 2.0, 10.0, "https://opencode.ai/docs/console/go；opencode-go-kimi-k31-pro-round1-2026-10-24.json；opencode-go-kimi-k31-pro-limit-round2-2026-11-25.json；与 KIMI_K31_PRO_LIST 一致，cache write $2/MTok 不进标准负载"),
    ("kimi_k32_flash_api", "Kimi K3.2 Flash API", "kimi-k3.2-flash", 0.006, 0.30, 1.20, "https://opencode.ai/inference/go/v1/models；opencode-go-kimi-k32-flash-round1-2026-12-23.json；2026-12-22 发布，cache write $0.30/MTok 不进标准负载"),
    ("minimax_m31_flash_api", "MiniMax M3.1 Flash API", "minimax-m3.1-flash", 0.015, 0.15, 0.60, "https://opencode.ai/docs/console/go；opencode-go-minimax-m31-flash-round1-2026-10-23.json"),
    ("minimax_m4_api", "MiniMax M4 API", "minimax-m4", 0.05, 0.80, 3.10, "https://opencode.ai/docs/console/go；opencode-go-glm54-m4-round1-2026-12-04.json；goat-inkling-m4-savant-round1-2026-12-04.json"),
]
METERED_PROMO_UNTIL = {}

# 精选图只画主流套餐 + 前沿相关点，避免 60 个点挤在一起；全量图画全部
MAIN_PLANS = {"chatgpt_plus", "chatgpt_pro_20x", "claude_pro", "claude_max_20x", "claude_team", "cursor_ultra", "cursor_ultra_fast", "cursor_pro",
              "google_ai_pro_us",
              "supergrok_heavy", "supergrok", "kimi_allegretto_cn", "kimi_pro_cn", "glm_coding_pro_cn_new_peak", "glm_coding_pro_cn_new_mid", "glm_coding_pro_cn_new_offpeak", "glm_coding_pro_cn_old_peak", "glm_coding_pro_cn_old_mid", "glm_coding_pro_cn_old_offpeak",
              "minimax_token_plus_cn", "minimax_token_plus_global", "aliyun_coding_pro_cn", "aliyun_token_lite_cn", "aliyun_token_pro_cn", "devin_max", "devin_pro", "droid_max",
              "mimo_token_lite_day", "mimo_token_standard_day", "mimo_token_pro_day", "mimo_token_max_day",
              "mimo_token_lite_night", "mimo_token_standard_night", "mimo_token_pro_night", "mimo_token_max_night"}
MAIN_EXTRA = {
    ("opencode_go", "deepseek-v4.1-flash"),
    ("opencode_go", "glm-5.3-flash"),
    ("command_code_goat", "deepseek-v4.1-flash"),
    ("google_ai_ultra_5x_us", "gemini-4-neon"),
    ("google_ai_ultra_5x_us", "gemini-4-helium"),
    ("google_ai_ultra_20x_us", "gemini-4-neon"),
    ("google_ai_ultra_20x_us", "gemini-4-helium"),
}


def is_main(pid: str, model: str) -> bool:
    return (pid in MAIN_PLANS and model != "gpt-5.6-terra") or (pid, model) in MAIN_EXTRA


EXCLUDED_SUBSCRIPTIONS = {
    ("kimi_andante_cn", "kimi-k3"): "旧0.58亿为199档按4周×1/20推算；即使按Kimi周池×5修正为0.73亿，也因2026-09-05确认‘就是不能调用’而继续排除；官方https://www.kimi.com/code/docs/kimi-code/models限定Moderato及以上可调用K3；同档可用的K2.7 Standard已作为独立点纳入",
    ("command_code_goat", "jev"): "Jev 为 Command Code 决策模型（官网：Decision model · headless (cmd -p) and Provider API only, not in /model），32K 上下文，非编码 agent 可选模型；仅输入计费 $0.042、输出与缓存读免费，按标准负载会得 190.476 亿/月并扭曲额度总览，2026-10-01 裁定不收录"
}

# ---- 数据日期（网页详情面板显示）：该额度数据是哪一天的。格式 YYYY-MM-DD / YYYY-MM，区间用 "~"。
# sample=实测/社区样本的采样日期（多源加权取全部入权样本的起止）；
# official=官方页面/公告：有发布日的博文或公告取发布日，否则取项目核对该页的日期；
# derived=由锚点按倍率/档间比例派生，沿用锚点日期，data_date_from 记锚点。
DATA_DATES = {
    ("opencode_go", "deepseek-v4.1-flash"): ("2026-10-30", "official"),
    ("opencode_go", "kimi-k3.1-pro"): ("2026-12-02", "official"),
    ("opencode_go", "minimax-m3.1-flash"): ("2026-10-30", "official"),
    ("opencode_go", "hy4"): ("2026-11-05", "official"),
    ("opencode_go", "hy4-flash"): ("2026-12-01", "official"),
    ("opencode_go", "qwen4-max"): ("2026-11-17", "official"),
    ("opencode_go", "glm-5.3"): ("2026-11-18", "official"),
    ("opencode_go", "longcat-2.5"): ("2026-11-23", "official"),
    ("opencode_go", "step-5"): ("2026-12-01", "official"),
    ("opencode_go", "gemini-4-argon-contributor"): ("2026-12-03", "official"),
    ("opencode_go", "glm-5.4"): ("2026-12-04", "official"),
    ("opencode_go", "minimax-m4"): ("2026-12-04", "official"),
    ("command_code_goat", "deepseek-v4.1-flash"): ("2026-10-31", "official"),
    ("command_code_goat", "glm-5.3-flash"): ("2026-10-31", "official"),
    ("command_code_goat", "ling-3.1-flash-1019"): ("2026-11-04", "official"),
    ("command_code_goat", "deepseek-v4.1-flash-ultrafast"): ("2026-11-07", "official"),
    ("command_code_goat", "muse-ember"): ("2026-11-10", "official"),
    ("command_code_goat", "glm-5.3"): ("2026-11-13", "official"),
    ("command_code_goat", "qwen4-max"): ("2026-11-17", "official"),
    ("command_code_goat", "hy4-flash"): ("2026-11-17", "official"),
    ("command_code_goat", "hy4"): ("2026-11-18", "official"),
    ("command_code_goat", "step-5"): ("2026-12-01", "official"),
    ("command_code_goat", "glm-5.4"): ("2026-12-03", "official"),
    ("command_code_goat", "minimax-m4"): ("2026-12-04", "official"),
    ("command_code_goat", "inkling-2-small"): ("2026-12-04", "official"),
    ("command_code_goat", "ergo-1.0"): ("2026-12-05", "official"),
    ("stepfun_plus_cn_offpeak", "step-5"): ("2026-12-01~2026-12-02", "sample"),
    ("stepfun_plus_cn_peak", "step-5"): ("2026-12-01~2026-12-02", "sample"),
    ("aliyun_token_lite_cn", "deepseek-v4.1-flash"): ("2026-11-19", "sample"),
    # OpenDesign Go：官方定价页与 model-credits 页于 2026-11-23 核对；目录列价为 console 2026-11-18 抓取、2026-11-23 云端目录全量复核。
    **{("opendesign_go", m): ("2026-11-23", "official")
       for m in ("deepseek-v4.1-flash", "deepseek-v4.1-flash-eco", "minimax-m3.1-flash", "mimo-v2.6-pro",
                 "mimo-v2.6-flash", "deepseek-v4-pro", "deepseek-v4-flash", "glm-5.3-flash",
                 "kimi-k2.7-code", "hy4-preview", "deepseek-v4-flash-vision-exp")},
    ("minimax_m_plan_go_cn", "minimax-m3.1-flash-preview"): ("2026-10-01", "sample"),
    ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"): ("2026-12-23~2026-12-26", "sample"),
    ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"): ("2026-12-23~2026-12-26", "sample"),
    ("minimax_m_plan_build_global_offpeak", "deepseek-v4.1-flash"): ("2026-12-23~2026-12-26", "sample"),
    ("minimax_m_plan_build_global_peak", "deepseek-v4.1-flash"): ("2026-12-23~2026-12-26", "sample"),
    ("minimax_m_plan_build_cn_annual_day", "minimax-m4"): ("2026-12-17~2026-12-18", "sample"),
    ("minimax_m_plan_build_cn_annual_night", "minimax-m4"): ("2026-12-17~2026-12-18", "sample"),
    ("chatgpt_plus", "gpt-5.6-sol"): ("2026-07-30", "sample"),
    ("chatgpt_pro_20x", "gpt-5.6-sol"): ("2026-06-10~2026-09-06", "sample"),
    ("chatgpt_plus", "gpt-5.6-luna"): ("2026-09-08", "sample"),
    ("chatgpt_plus", "gpt-6-astra"): ("2026-09-11", "sample"),
    ("chatgpt_plus", "gpt-6-sol"): ("2026-09-24", "sample"),
    ("chatgpt_plus", "gpt-6-luna"): ("2026-09-27~2026-09-28", "sample"),
    ("chatgpt_plus", "gpt-6.1-sol"): ("2026-11-09", "sample"),
    ("chatgpt_plus", "gpt-6.3-astra"): ("2026-12-27", "sample"),
    ("chatgpt_plus", "gpt-6.2-astra"): ("2026-12-27", "derived",
                                        "ChatGPT Plus · gpt-6.3-astra；官方宣布 6.3 Astra 额度为 6.2 Astra 的 3×（2026-12-11）"),
    ("chatgpt_pro_10x", "gpt-6.2-astra"): ("2026-12-27", "derived",
                                           "ChatGPT Plus · gpt-6.3-astra；官方 6.3/6.2 3× 与 Pro 10x 严格 10×"),
    ("chatgpt_pro_20x", "gpt-6.2-astra"): ("2026-12-27", "derived",
                                           "ChatGPT Plus · gpt-6.3-astra；官方 6.3/6.2 3× 与 Pro 20x 严格 20×"),
    ("chatgpt_pro_20x", "gpt-6-astra"): ("2026-09-07~2026-09-21", "sample"),
    ("devin_max", "gemini-4-carbon"): ("2026-11-20~2026-11-21", "sample"),
    ("devin_pro", "claude-sonnet-5.5"): ("2026-10-31", "sample"),
    ("devin_pro", "claude-haiku-5.5"): ("2026-10-31", "sample"),
    ("devin_pro", "muse-wonder"): ("2026-10-31", "sample"),
    ("devin_pro", "claude-fable-5.1"): ("2026-10-31", "sample"),
    ("devin_pro", "claude-opus-5.5"): ("2026-11-01", "sample"),
    ("devin_pro", "gemini-4-neon"): ("2026-11-26", "sample"),
    ("droid_max", "claude-opus-5.5"): ("2026-09-29", "sample"),
    ("droid_pro", "claude-opus-5.5"): ("2026-09-28", "sample"),
    ("google_ai_pro_us", "gemini-3.8-flash"): ("2026-09-12~2026-09-27", "sample"),
    ("google_ai_pro_us", "gemini-3.6-flash"): ("2026-09-13~2026-09-27", "sample"),
    ("google_ai_pro_us", "gemini-4-argon"): ("2026-10-16", "sample"),
    ("google_ai_pro_us", "gemini-4-neon"): ("2026-11-20~2026-12-03", "sample"),
    ("google_ai_pro_us", "gemini-4-helium"): ("2026-11-20~2026-12-19", "derived",
                                               "Google AI Pro · gemini-4-neon；Helium 同池 1:2 与 90% 缓存核验 2026-12-19"),
    ("google_ai_ultra_5x_us", "gemini-4-neon"): ("2026-12-05~2026-12-19", "sample"),
    ("google_ai_ultra_5x_us", "gemini-4-helium"): ("2026-12-05~2026-12-20", "derived",
                                                    "Google AI Ultra 5x · gemini-4-neon；Helium 同池 1:2 与 90% 缓存核验 2026-12-19~2026-12-20"),
    ("google_ai_ultra_20x_us", "gemini-4-neon"): ("2026-12-05~2026-12-19", "sample"),
    ("google_ai_ultra_20x_us", "gemini-4-helium"): ("2026-12-05~2026-12-20", "derived",
                                                     "Google AI Ultra 20x · gemini-4-neon；Helium 同池 1:2 与 90% 缓存核验 2026-12-20"),
    ("claude_pro", "claude-opus-5"): ("2026-09-14~2026-09-22", "sample"),
    ("claude_max_20x", "claude-opus-5"): ("2026-08", "sample"),
    ("claude_max_20x", "claude-fable-5.1"): ("2026-09-04~2026-09-05", "sample"),
    ("claude_max_20x", "claude-opus-5.5"): ("2026-09-22~2026-09-27", "sample"),
    ("claude_max_5x", "claude-opus-5.5"): ("2026-09-29~2026-10-03", "sample"),
    ("claude_pro", "claude-opus-5.5"): ("2026-09-22~2026-11-07", "sample"),
    ("claude_pro", "claude-sonnet-5.5"): ("2026-12-06~2026-12-08", "sample"),
    ("claude_pro", "claude-opus-5.6"): ("2026-09-22~2026-12-29", "derived",
                                        "Claude Pro · claude-opus-5.5；5.6 与 5.5 同池 1:1 核验 2026-12-29"),
    ("claude_pro", "claude-sonnet-5.6"): ("2026-12-06~2026-12-29", "derived",
                                          "Claude Pro · claude-sonnet-5.5；5.6 与 5.5 同池 1:1 核验 2026-12-29"),
    ("claude_pro", "claude-haiku-5.5"): ("2026-09-22~2026-09-27", "derived", "Claude Pro · claude-opus-5.5"),
    ("claude_team", "claude-opus-5.5"): ("2026-09-30~2026-10-06", "sample"),
    ("supergrok", "grok-4.6"): ("2026-08-23~2026-09-20", "sample"),
    ("supergrok_lite", "grok-4.6"): ("2026-07", "sample"),
    ("supergrok", "grok-4.7"): ("2026-09-22", "sample"),
    ("cursor_ultra", "grok-4.6"): ("2026-08-26~2026-09-05", "sample"),
    ("cursor_ultra_fast", "grok-4.6"): ("2026-09-05", "sample"),
    ("cursor_pro", "grok-4.6"): ("2026-08-27", "sample"),
    ("cursor_ultra", "claude-opus-5.5"): ("2026-09-14~2026-10-05", "sample"),
    ("kimi_allegretto_cn", "kimi-k3"): ("2026-10-27", "sample"),
    ("kimi_allegro_cn", "kimi-k3"): ("2026-10-26~2026-11-02", "sample"),
    ("kimi_allegretto_cn", "kimi-k3.1-pro"): ("2026-11-03~2026-11-28", "sample"),
    ("kimi_allegretto_cn", "kimi-k3.1-pro-highspeed"): ("2026-11-14", "sample"),
    ("kimi_allegretto_cn", "kimi-k2.8"): ("2026-11-03~2026-11-28", "sample"),
    ("kimi_allegretto_cn", "kimi-k3.2-flash"): ("2026-12-22~2026-12-23", "sample"),
    ("kimi_allegro_cn", "kimi-k3.2-flash"): ("2026-12-23~2026-12-26", "sample"),
    ("kimi_allegretto_cn", "kimi-k2.7-code"): ("2026-08-20", "sample"),
    ("aliyun_coding_pro_cn", "qwen3.7-plus"): ("2026-07~2026-08", "sample"),
    ("minimax_token_plus_cn", "minimax-m3"): ("2026-06-01", "official"),
    ("minimax_token_max_cn", "minimax-m3"): ("2026-06-01", "official"),
    ("minimax_token_ultra_cn", "minimax-m3"): ("2026-08-19", "official"),
    ("minimax_token_plus_global", "minimax-m3"): ("2026-06-01", "official"),
    ("minimax_token_max_global", "minimax-m3"): ("2026-06-01", "official"),
    ("minimax_token_ultra_global", "minimax-m3"): ("2026-06-01", "official"),
    ("devin_pro", "swe-2"): ("2026-11-12", "official"),
    # 按量 API 标价
    ("deepseek_v41_flash_offpeak", "deepseek-v4.1-flash"): ("2026-09-10", "official"),
    ("deepseek_v41_flash_peak", "deepseek-v4.1-flash"): ("2026-09-10", "official"),
    ("deepseek_v4_flash_offpeak", "deepseek-v4-flash"): ("2026-09-05", "official"),
    ("deepseek_v4_flash_peak", "deepseek-v4-flash"): ("2026-09-05", "official"),
    ("deepseek_v4_pro_offpeak", "deepseek-v4-pro"): ("2026-09-05", "official"),
    ("deepseek_v4_pro_peak", "deepseek-v4-pro"): ("2026-09-05", "official"),
    ("openai_sol_api", "gpt-5.6-sol"): ("2026-09-05", "official"),
    ("openai_terra_api", "gpt-5.6-terra"): ("2026-09-05", "official"),
    ("openai_luna_api", "gpt-5.6-luna"): ("2026-09-05", "official"),
    ("openai_astra62_api", "gpt-6.2-astra"): ("2026-11-17", "official"),
    ("openai_astra63_api", "gpt-6.3-astra"): ("2026-12-11", "official"),
    ("openai_sol62_api", "gpt-6.2-sol"): ("2026-11-17", "official"),
    ("xai_grok46_api", "grok-4.6"): ("2026-09-05", "official"),
    ("xai_grok47_api", "grok-4.7"): ("2026-09-22", "official"),
    ("mimo_v26_pro_api", "mimo-v2.6-pro"): ("2026-09-22", "official"),
    ("mimo_v26_flash_api", "mimo-v2.6-flash"): ("2026-09-22", "official"),
    ("mimo_v26_pro_ultraspeed_api", "mimo-v2.6-pro-ultraspeed"): ("2026-09-22", "official"),
    ("anthropic_opus5_api", "claude-opus-5"): ("2026-09-05", "official"),
    ("anthropic_sonnet5_api", "claude-sonnet-5"): ("2026-09-05", "official"),
    ("anthropic_fable5_api", "claude-fable-5"): ("2026-09-05", "official"),
    ("anthropic_fable51_api", "claude-fable-5.1"): ("2026-09-13", "official"),
    ("anthropic_fable52_api", "claude-fable-5.2"): ("2026-11-10", "official"),
    ("anthropic_opus55_api", "claude-opus-5.5"): ("2026-09-23", "official"),
    ("anthropic_sonnet55_api", "claude-sonnet-5.5"): ("2026-10-08", "official"),
    ("anthropic_opus56_api", "claude-opus-5.6"): ("2026-12-22", "official"),
    ("anthropic_sonnet56_api", "claude-sonnet-5.6"): ("2026-12-22", "official"),
    ("anthropic_haiku55_api", "claude-haiku-5.5"): ("2026-10-08", "official"),
    ("google_ai_carbon_api", "gemini-4-carbon"): ("2026-12-01", "official"),
    ("google_ai_neon_api", "gemini-4-neon"): ("2026-11-18", "official"),
    ("google_ai_argon_api", "gemini-4-argon"): ("2026-12-01", "official"),
    ("google_ai_hydrogen_api", "gemini-4-hydrogen"): ("2026-11-18", "official"),
    ("kimi_k31_pro_api", "kimi-k3.1-pro"): ("2026-10-24", "official"),
    ("kimi_k32_flash_api", "kimi-k3.2-flash"): ("2026-12-22", "official"),
    ("minimax_m31_flash_api", "minimax-m3.1-flash"): ("2026-10-23", "official"),
    ("minimax_m4_api", "minimax-m4"): ("2026-12-03", "official"),
    # 派生行里锚点不止一个、不能简单沿用 DERIVED 基准行的，显式给日期与锚点
    ("chatgpt_pro_10x", "gpt-5.6-sol"): ("2026-07-30~2026-10-30", "derived",
                                        "ChatGPT Plus · gpt-5.6-sol；官方 $100 档倍率 5x→10x 复核 2026-10-30"),
    ("chatgpt_pro_10x", "gpt-5.6-luna"): ("2026-09-08~2026-10-30", "derived",
                                         "ChatGPT Plus · gpt-5.6-luna；官方 $100 档倍率 5x→10x 复核 2026-10-30"),
    ("chatgpt_pro_10x", "gpt-6-astra"): ("2026-07-30~2026-10-30", "derived",
                                        "ChatGPT Plus · gpt-5.6-sol；ChatGPT Pro 20x · gpt-6-astra、gpt-5.6-sol；官方 $100 档倍率 5x→10x 复核 2026-10-30"),
    ("claude_max_5x", "claude-fable-5.1"): ("2026-08~2026-09-05", "derived",
                                           "Claude Max 20x (9/14+) · claude-opus-5、claude-fable-5.1"),
}
# SUBS 里按官方倍率/档间比例派生的行：沿用锚点日期
DATA_DATE_INHERIT = {
    ("minimax_m_plan_go_cn_annual", "minimax-m3.1-flash-preview"): ("minimax_m_plan_go_cn", "minimax-m3.1-flash-preview"),
    ("minimax_m_plan_explore_cn", "minimax-m3.1-flash-preview"): ("minimax_m_plan_go_cn", "minimax-m3.1-flash-preview"),
    ("minimax_m_plan_explore_cn_annual", "minimax-m3.1-flash-preview"): ("minimax_m_plan_go_cn", "minimax-m3.1-flash-preview"),
    ("minimax_m_plan_build_cn", "minimax-m3.1-flash-preview"): ("minimax_m_plan_go_cn", "minimax-m3.1-flash-preview"),
    ("minimax_m_plan_build_cn_annual", "minimax-m3.1-flash-preview"): ("minimax_m_plan_go_cn", "minimax-m3.1-flash-preview"),
    ("minimax_m_plan_go_cn_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_go_cn_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_go_cn_annual_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_go_cn_annual_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_explore_cn_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_explore_cn_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_explore_cn_annual_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_explore_cn_annual_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_build_cn_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_build_cn_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_scale_cn_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_scale_cn_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_scale_cn_annual_offpeak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_offpeak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_scale_cn_annual_peak", "deepseek-v4.1-flash"): ("minimax_m_plan_build_cn_annual_peak", "deepseek-v4.1-flash"),
    ("minimax_m_plan_go_cn_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_go_cn_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_go_cn_annual_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_go_cn_annual_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_explore_cn_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_explore_cn_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_explore_cn_annual_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_explore_cn_annual_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_build_cn_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_build_cn_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_scale_cn_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_scale_cn_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_scale_cn_annual_day", "minimax-m4"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_scale_cn_annual_night", "minimax-m4"): ("minimax_m_plan_build_cn_annual_night", "minimax-m4"),
    ("minimax_m_plan_go_cn", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_go_cn_annual", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_explore_cn", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_explore_cn_annual", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_build_cn", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_build_cn_annual", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_scale_cn", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("minimax_m_plan_scale_cn_annual", "minimax-m3.1-flash"): ("minimax_m_plan_build_cn_annual_day", "minimax-m4"),
    ("chatgpt_pro_20x", "gpt-5.6-luna"): ("chatgpt_plus", "gpt-5.6-luna"),
    ("chatgpt_pro_10x", "gpt-6.3-astra"): ("chatgpt_plus", "gpt-6.3-astra"),
    ("chatgpt_pro_20x", "gpt-6.3-astra"): ("chatgpt_plus", "gpt-6.3-astra"),
    ("supergrok_plus", "grok-4.6"): ("supergrok", "grok-4.6"),
    ("supergrok_heavy", "grok-4.6"): ("supergrok", "grok-4.6"),
    ("supergrok_plus", "grok-4.7"): ("supergrok", "grok-4.7"),
    ("supergrok_heavy", "grok-4.7"): ("supergrok", "grok-4.7"),
    ("google_ai_ultra_5x_us", "gemini-3.8-flash"): ("google_ai_pro_us", "gemini-3.8-flash"),
    ("google_ai_ultra_20x_us", "gemini-3.8-flash"): ("google_ai_pro_us", "gemini-3.8-flash"),
    ("claude_max_5x", "claude-opus-5"): ("claude_max_20x", "claude-opus-5"),
    ("cursor_pro_plus", "grok-4.6"): ("cursor_ultra", "grok-4.6"),
    ("kimi_moderato_cn", "kimi-k3"): ("kimi_allegretto_cn", "kimi-k3"),
    ("kimi_moderato_cn", "kimi-k2.7-code"): ("kimi_allegretto_cn", "kimi-k2.7-code"),
    ("kimi_andante_cn", "kimi-k2.7-code"): ("kimi_allegretto_cn", "kimi-k2.7-code"),
    ("kimi_allegro_cn", "kimi-k2.7-code"): ("kimi_allegretto_cn", "kimi-k2.7-code"),
    ("kimi_plus_cn", "kimi-k3"): ("kimi_moderato_cn", "kimi-k3"),
    ("kimi_pro_cn", "kimi-k3"): ("kimi_allegretto_cn", "kimi-k3"),
    ("kimi_max_cn", "kimi-k3"): ("kimi_allegro_cn", "kimi-k3"),
    ("kimi_ultra_cn", "kimi-k3"): ("kimi_allegro_cn", "kimi-k3"),
    ("kimi_plus_cn", "kimi-k2.7-code"): ("kimi_moderato_cn", "kimi-k2.7-code"),
    ("kimi_pro_cn", "kimi-k2.7-code"): ("kimi_allegretto_cn", "kimi-k2.7-code"),
    ("kimi_max_cn", "kimi-k2.7-code"): ("kimi_allegro_cn", "kimi-k2.7-code"),
    ("kimi_ultra_cn", "kimi-k2.7-code"): ("kimi_allegro_cn", "kimi-k2.7-code"),
    ("kimi_moderato_cn", "kimi-k3.1-pro"): ("kimi_allegretto_cn", "kimi-k3.1-pro"),
    ("kimi_allegro_cn", "kimi-k3.1-pro"): ("kimi_allegretto_cn", "kimi-k3.1-pro"),
    ("kimi_plus_cn", "kimi-k3.1-pro"): ("kimi_moderato_cn", "kimi-k3.1-pro"),
    ("kimi_pro_cn", "kimi-k3.1-pro"): ("kimi_allegretto_cn", "kimi-k3.1-pro"),
    ("kimi_max_cn", "kimi-k3.1-pro"): ("kimi_allegro_cn", "kimi-k3.1-pro"),
    ("kimi_ultra_cn", "kimi-k3.1-pro"): ("kimi_allegro_cn", "kimi-k3.1-pro"),
    ("kimi_moderato_cn", "kimi-k3.2-flash"): ("kimi_allegretto_cn", "kimi-k3.2-flash"),
    ("kimi_plus_cn", "kimi-k3.2-flash"): ("kimi_moderato_cn", "kimi-k3.2-flash"),
    ("kimi_pro_cn", "kimi-k3.2-flash"): ("kimi_allegretto_cn", "kimi-k3.2-flash"),
    ("kimi_max_cn", "kimi-k3.2-flash"): ("kimi_allegro_cn", "kimi-k3.2-flash"),
    ("kimi_ultra_cn", "kimi-k3.2-flash"): ("kimi_allegro_cn", "kimi-k3.2-flash"),
    ("aliyun_coding_pro_global", "qwen3.7-plus"): ("aliyun_coding_pro_cn", "qwen3.7-plus"),
    ("devin_max", "gpt-6-astra"): ("devin_max", "gemini-4-carbon"),
    ("devin_max", "claude-opus-5.5"): ("devin_max", "gemini-4-carbon"),
    ("devin_max", "claude-sonnet-5.5"): ("devin_max", "gemini-4-carbon"),
    ("devin_max", "claude-fable-5.2"): ("devin_max", "gemini-4-carbon"),
    ("devin_max", "gemini-4-neon"): ("devin_max", "gemini-4-carbon"),
    ("devin_max", "gpt-6.1-sol"): ("devin_max", "gemini-4-carbon"),
}


def family_data_date(pid: str, model: str) -> str | None:
    """官方价表族（每模型行共用一次核对）：返回核对日期；不属于这些族返回 None。"""
    if pid.startswith("glm_coding_"):
        return "2026-09-03"
    if pid.startswith("mimo_token_"):
        return "2026-09-22"
    if pid.startswith("stepfun_"):
        if model == "deepseek-v4.1-flash":
            return "2026-12-23"
        if model == "step-5":
            return "2026-12-02"
        if pid in ("stepfun_max_cn", "stepfun_max_old_cn", "stepfun_mini_cn"):
            return "2026-11-20"
        return "2026-09-10"
    if pid in ("ollama_pro", "ollama_max"):
        return "2026-09-11" if model == "deepseek-v4.1-flash" else "2026-09-06"
    if pid == "opencode_go":
        return "2026-09-30"
    if pid == "command_code_goat":
        return "2026-09-30"
    if pid.startswith("aliyun_token_"):
        return "2026-11-16" if model == "qwen4-max" else "2026-11-09"
    return None


FIELDS = ["plan_id", "plan_name", "plan_name_en", "billing", "price", "currency", "price_usd", "served_model",
          "monthly_tokens", "monthly_yi", "real_usd_per_mtok", "unmetered", "promo_until", "confidence", "chart_tier", "source", "decision_note",
          "plan_gen", "workload", "data_date", "data_date_kind", "data_date_from"]


KIMI_V2_PLANS = {"kimi_plus_cn", "kimi_pro_cn", "kimi_max_cn", "kimi_ultra_cn"}


def plan_gen_of(pid: str) -> str:
    # 套餐代际标注（2026-09-22 裁定）：GLM Coding 老客档=v2、新客档=v3（与 plot_quotas plan_name 映射一致）；
    # Kimi 音乐名会员档=v1；2026-10-26 裁定新套餐 Go/Plus/Pro/Max/Ultra=v2（维护者口径）。其余套餐为当前代不标。
    if pid.startswith("glm_coding_"):
        return "v2" if "_old_" in pid else "v3"
    if pid.startswith("kimi_"):
        return "v2" if pid in KIMI_V2_PLANS else "v1"
    return ""


def workload_of(pid: str, billing: str, model: str = "") -> str:
    # 额度口径分类（详情面板用）：standard=美元/积分池÷standardTokenMix 混合价；
    # anthropic=÷anthropicTokenMix（Anthropic 按量 API、claude_pro 全部行，及经 2026-09-24/09-25/11-24 裁定
    # 按 Anthropic 档折算的 devin_max/devin_pro Claude 行、由其按倍率折算的 droid_ 行）；
    # gemini=÷geminiTokenMix（2026-11-24 裁定 90/9.5/0.5，2026-11-27/12-05 上调至 94/5.5/0.5：
    # 在用 Gemini 订阅行，含 google_* 除待下架 3.6 Flash 与独立 90% 档 Helium 外，以及 devin_max::gemini-4-carbon/neon 与 devin_pro::gemini-4-neon；按量 API 仍走 standard）；
    # geminiHelium=÷geminiHeliumTokenMix（2026-12-19 裁定 90/9.5/0.5：google_* × gemini-4-helium）；
    # lowCache=÷lowCacheTokenMix（Step 全系，以及即将下架未迁档的 google_ai_pro_us::gemini-3.6-flash）；
    # measured=缺 token 分项的 raw 直测样本、
    # 多源加权样本与官方绝对 token 表——2026-09-30 裁定带分项实测统一折算后，measured 仅余未折算行。
    if billing == "metered":
        return "anthropic" if model in ANTHROPIC_CACHE_WRITE_5M else "standard"
    if pid == "claude_pro" or pid.startswith("droid_") \
            or (pid in ("claude_max_20x", "claude_max_5x") and model in ("claude-opus-5.5", "claude-sonnet-5.5", "claude-haiku-5.5")) \
            or (pid, model) in (("claude_team", "claude-opus-5.5"), ("cursor_ultra", "claude-opus-5.5"),
                                ("devin_max", "claude-opus-5.5"), ("devin_max", "claude-sonnet-5.5"),
                                ("devin_max", "claude-fable-5.2"),
                                ("devin_pro", "claude-sonnet-5.5"), ("devin_pro", "claude-haiku-5.5"),
                                ("devin_pro", "claude-fable-5.1"), ("devin_pro", "claude-opus-5.5")):
        return "anthropic"
    if pid.startswith("stepfun_") and model in ("step-5", "deepseek-v4.1-flash"):
        return "standard"
    if pid.startswith("stepfun_") or (pid, model) == ("google_ai_pro_us", "gemini-3.6-flash"):
        return "lowCache"
    if pid.startswith("minimax_m_plan_") and model in ("deepseek-v4.1-flash", "minimax-m4", "minimax-m3.1-flash"):
        return "standard"
    if pid.startswith("google_") and model == "gemini-4-helium":
        return "geminiHelium"
    if pid.startswith("google_") or (pid, model) in (("devin_max", "gemini-4-carbon"), ("devin_max", "gemini-4-neon"), ("devin_pro", "gemini-4-neon")):
        return "gemini"
    if pid in ("supergrok", "supergrok_plus", "supergrok_heavy"):
        return "standard"
    if (pid, model) in (("devin_max", "gpt-6-astra"), ("devin_max", "gpt-6.1-sol")):
        return "standard"
    if (pid == "chatgpt_plus" and model in ("gpt-6-sol", "gpt-6-luna", "gpt-6.1-sol", "gpt-5.6-luna", "gpt-6.2-astra", "gpt-6.3-astra")) \
            or (pid in ("chatgpt_pro_10x", "chatgpt_pro_20x") and model in ("gpt-5.6-luna", "gpt-6.2-astra", "gpt-6.3-astra")):
        return "standard"
    if pid in ("kimi_allegro_cn", "kimi_max_cn", "kimi_ultra_cn") and model == "kimi-k3":
        return "standard"
    if pid.startswith("kimi_") and model in ("kimi-k3.1-pro", "kimi-k3.1-pro-highspeed", "kimi-k3.2-flash", "kimi-k2.8"):
        return "standard"
    if pid.startswith(("opencode_", "command_code_", "ollama_", "glm_coding_", "mimo_token_", "aliyun_token_", "opendesign_")):
        return "standard"
    return "measured"


def sub_row(pid, name, price, cur, model, yi, conf, src, note, tier=None) -> dict:
    if model == "composer-2.5" and not pid.endswith("_composer_fast"):
        name += " (Standard)"
    intl = KIMI_INTL.get(pid)
    if intl is not None:
        name_en, price_usd = intl
        note = (note + f"；同名档国内外并为一点：月费与单价统一按国际版 {name_en} ${price_usd:g} 标价"
                f"（旧按国内 ¥{price}÷{USD_PER_CNY:g}≈${price / USD_PER_CNY:.2f}），price/currency 仍记国内实付价；"
                "额度仍国内档口径，海外同名档绝对 token 未实测，并点仅作价位展示").lstrip("；")
    else:
        name_en = ""
        price_usd = price / USD_PER_CNY if cur == "CNY" else price
        if cur == "CNY":
            fx = CONVENTIONS["exchangeRate"]
            note = (note + f"；汇率1 USD={USD_PER_CNY} CNY（{fx['date']} {fx['kind']}），"
                    f"旧汇率{fx['previousRate']}；人民币月费除以汇率换美元；{fx['source']}").lstrip("；")
    monthly_yi = round(yi, 3)
    tokens = round(monthly_yi * YI)
    return dict(plan_id=pid, plan_name=name, plan_name_en=name_en, billing="subscription", price=price, currency=cur,
                price_usd=round(price_usd, 2), served_model=model, monthly_tokens=int(tokens),
                monthly_yi=monthly_yi, real_usd_per_mtok=sig(price_usd / tokens * 1e6), unmetered="", promo_until="",
                confidence=conf, chart_tier=tier or ("main" if is_main(pid, model) else "full"), source=src, decision_note=note,
                plan_gen=plan_gen_of(pid), workload=workload_of(pid, "subscription", model))


def sig(value: float, digits: int = 8) -> float:
    """真实单价存 8 位有效数字（原先固定 5 位小数，极低单价只剩 1~2 位有效数字，排序会并列或颠倒）。
    展示时各视图自行取短格式，详情显示完整值。"""
    return float(f"{value:.{digits}g}")


def unmetered_row(pid, name, price, cur, model, conf, src, note) -> dict:
    return dict(plan_id=pid, plan_name=name, plan_name_en="", billing="subscription", price=price, currency=cur,
                price_usd=round(price / USD_PER_CNY if cur == "CNY" else price, 2), served_model=model,
                monthly_tokens="", monthly_yi="", real_usd_per_mtok=0, unmetered="true", promo_until=SWE2_PROMO["endDate"] or "",
                confidence=conf, chart_tier="main" if is_main(pid, model) else "full", source=src, decision_note=note)


def main() -> None:
    from minimax_m31_rows import subscription_specs as minimax_m31_specs
    rows = [sub_row(*s) for s in SUBS if (s[0], s[4]) not in EXCLUDED_SUBSCRIPTIONS]
    rows.extend(sub_row(*s) for s in minimax_m31_specs(CONVENTIONS))
    base = {(r["plan_id"], r["served_model"]): r for r in rows}
    derived_base = {}  # (派生行 plan_id, served_model) -> (锚点 plan_id, served_model)，数据日期沿用锚点
    for pid, bmodel, model, ratio, conf, how, main_ in DERIVED:
        b = base[(pid, bmodel)]
        anchor_yi = b["monthly_yi"]
        if (pid, model) == ("claude_pro", "claude-haiku-5.5"):
            anchor_yi = CLAUDE_PRO_OPUS55_PRICE_RATIO_ANCHOR_YI
        rows.append(sub_row(pid, b["plan_name"], b["price"], b["currency"], model, anchor_yi * ratio, conf,
                            f"由同套餐 {bmodel} {anchor_yi} 亿 × {ratio}", how, "main" if main_ and is_main(pid, bmodel) else "full"))
        derived_base[(pid, model)] = (pid, bmodel)
    for pid in ("cursor_ultra", "cursor_pro", "cursor_pro_plus"):
        b = base[(pid, "grok-4.6")]
        rows.append(sub_row(
            pid + "_composer_fast", b["plan_name"] + " (Composer Fast)", b["price"], b["currency"],
            "composer-2.5", b["monthly_yi"] * RATIO_COMPOSER_FAST,
            "low" if pid == "cursor_pro_plus" else "medium",
            "https://cursor.com/docs/models/cursor-composer-2-5；audit-round4-2026-09-05.json",
            f"新增Fast（产品默认）估算：缓存/输入/输出=0.5/3/15；扣费为Standard的{RATIO_COMPOSER / RATIO_COMPOSER_FAST:.4f}×；"
            f"沿用同套餐Grok标准基准{b['monthly_yi']}亿×{RATIO_COMPOSER_FAST:.8f}，不是实测；Grok Fast采用维护者当前账号独立反推30.74亿，不套到Composer"
            + (f"；round8随标准基准联动，旧Composer Fast额度{dict(cursor_ultra=72.937, cursor_pro_plus=19.45)[pid]}亿，促销/跨档混杂未剥离；见cursor-adoption-round8-2026-09-06.json"
               if pid in ("cursor_ultra", "cursor_pro_plus") else ""),
            b["chart_tier"],
        ))
        derived_base[(pid + "_composer_fast", "composer-2.5")] = (pid, "grok-4.6")
    rows += [unmetered_row(*u) for u in UNMETERED]
    for pid, name, model, cached, inp, out, src in METERED:
        write5m = ANTHROPIC_CACHE_WRITE_5M.get(model)
        if write5m is not None:
            mix_price = METERED_MIX_OVERRIDE.get(pid, blended_anthropic(cached, write5m, out))
            default_note = (f"标价 cached {cached}/in {inp}/out {out}、缓存写(5m) ${write5m:g} × Anthropic 统一负载 "
                            f"{ANTHROPIC_MIX['cache']:.1%}/{ANTHROPIC_MIX['cacheWrite']:.2%}/{ANTHROPIC_MIX['output']:.2%}"
                            "（普通输入份额按5分钟缓存写入价计）")
        else:
            mix_price = blended(cached, inp, out)
            default_note = f"标价 cached {cached}/in {inp}/out {out} × 项目统一标准负载 {STANDARD_MIX['cache']:.1%}/{STANDARD_MIX['input']:.2%}/{STANDARD_MIX['output']:.2%}"
        rows.append(dict(plan_id=pid, plan_name=name, plan_name_en="", billing="metered", price="", currency="USD", price_usd="",
                         served_model=model, monthly_tokens="", monthly_yi="", real_usd_per_mtok=sig(mix_price),
                         unmetered="", promo_until=METERED_PROMO_UNTIL.get(pid, ""), confidence="high", chart_tier="main", source=src,
                         decision_note=METERED_NOTES.get(pid, default_note),
                         plan_gen=plan_gen_of(pid), workload=workload_of(pid, "metered", model)))

    # ---- 数据日期解析：DATA_DATES 直给 → family_data_date 官方族 → DATA_DATE_INHERIT → DERIVED/composer_fast 沿用锚点
    row_by_key = {(r["plan_id"], r["served_model"]): r for r in rows}
    for k in DATA_DATES:
        assert k in row_by_key, f"DATA_DATES 键无对应行: {k}"
    for k, b in DATA_DATE_INHERIT.items():
        assert k in row_by_key, f"DATA_DATE_INHERIT 键无对应行: {k}"
        assert b in row_by_key, f"DATA_DATE_INHERIT 锚点无对应行: {k} -> {b}"
    resolved = {}  # (plan_id, served_model) -> (data_date, kind, from)
    for r in rows:
        key = (r["plan_id"], r["served_model"])
        if key in DATA_DATES:
            entry = DATA_DATES[key]
            resolved[key] = (entry[0], entry[1], entry[2] if len(entry) > 2 else "")
        else:
            fam = family_data_date(*key)
            if fam is not None:
                resolved[key] = (fam, "official", "")

    def inherit_date(key: tuple, base_key: tuple) -> None:
        # 锚点本身也是派生行时，沿用其锚点记录而不是另起一层
        bdate, bkind, bfrom = resolved[base_key]
        resolved[key] = (bdate, "derived",
                         bfrom if bkind == "derived"
                         else f"{row_by_key[base_key]['plan_name']} · {row_by_key[base_key]['served_model']}")

    for key, bkey in DATA_DATE_INHERIT.items():
        if key not in resolved:
            inherit_date(key, bkey)
    for key, bkey in derived_base.items():
        if key not in resolved:
            inherit_date(key, bkey)
    date_re = re.compile(r"^\d{4}-\d{2}(-\d{2})?(~\d{4}-\d{2}(-\d{2})?)?$")
    for r in rows:
        key = (r["plan_id"], r["served_model"])
        if key not in resolved:
            raise ValueError(f"无数据日期: {key}")
        date, kind, frm = resolved[key]
        assert date_re.fullmatch(date), f"data_date 格式错误 {key}: {date!r}"
        assert kind in {"sample", "official", "derived"}, f"data_date_kind 非法 {key}: {kind!r}"
        assert bool(frm) == (kind == "derived"), f"data_date_from 仅 derived 可非空 {key}: {frm!r}"
        r["data_date"], r["data_date_kind"], r["data_date_from"] = date, kind, frm

    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {OUT}")
    for r in sorted((r for r in rows if r["billing"] == "subscription"), key=lambda r: r["real_usd_per_mtok"]):
        print(f"  {r['real_usd_per_mtok']:>8.4f}  {r['plan_name']:<32} {r['served_model']:<18} {r['confidence']}")


if __name__ == "__main__":
    main()
