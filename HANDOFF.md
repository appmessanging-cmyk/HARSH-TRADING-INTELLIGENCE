# HTI — Harsh Trading Intelligence: Session Handoff

> Upload this file at the start of a new Claude session. It contains everything needed to continue work.

## 1. What This Project Is

A **paper-trading intelligence system** for Indian markets (NSE/BSE). It analyzes market data daily, generates trade signals across multiple strategy families, tracks paper trades, and shows results on a mobile-friendly web app hosted on Cloudflare Workers.

**Nothing is approved for live money.** All trades are paper-only.

**Current version: SYS-4.57** (14-Dec-2026)

## 2. Repository Layout

```
harsh-trading-intelligence/
├── CLAUDE.md              # Session rules (READ FIRST every session)
├── system/                # Production pipeline code
│   ├── pipeline.py        # Main entry: `python system/pipeline.py`
│   ├── run.py             # `python system/run.py --live` for live-loop
│   ├── config.json        # All strategy params, risk rules (SYS-4.57)
│   ├── psych_guard.py     # Psychology Guard: Fear-Greed + warnings (H-67)
│   ├── m1_market.py       # Module 1: market data fetch
│   ├── m2_options.py      # Module 2: options analysis
│   ├── m3_futures.py      # Module 3: futures (DO NOT TOUCH per user)
│   ├── m4_risk.py         # Module 4: risk assessment
│   ├── m5_selector.py     # Module 5: strategy selector
│   ├── m6_ranking.py      # Module 6: signal ranking
│   ├── m7_horizons.py     # Module 7: time horizons
│   ├── m8_crash_watch.py  # Module 8: crash/volatility watch
│   ├── m9_pattern_scanner.py  # Module 9: chart patterns
│   ├── m10_rulebook.py    # Module 10: trading rules
│   ├── m11_fx.py          # Module 11: FX analysis
│   ├── m12_predict.py     # Module 12: prediction model
│   ├── m13_s80b80.py      # Module 13: SELL-80/BUY-80 strategy
│   ├── m14_swing.py       # Module 14: swing trading
│   ├── m15_market_meter.py # Module 15: market meter
│   ├── paper.py           # Paper trading engine
│   ├── paper_analysis.py  # Paper trade analysis
│   ├── alerts.py          # Smart alerts (H-61)
│   ├── strategy_health.py # Strategy health monitor (H-60)
│   ├── risk_assessment.py # 13-gate risk assessment (H-58/H-59)
│   ├── shadow_exec.py     # Shadow execution tracker
│   ├── ledger.py          # Forward ledger (append-only, hash-chained)
│   ├── ledger_fork_guard.py # Ledger integrity guard
│   ├── card_html.py       # Decision card HTML generator
│   ├── audit_system.py    # System self-audit
│   ├── common.py          # Shared utilities
│   ├── data_quality.py    # Data quality checks
│   └── tests/             # pytest test suite
├── phone_app/
│   └── worker.js          # Cloudflare Worker — the entire web app (1092 lines)
├── research/
│   ├── archive/           # Research documents (read-only reference)
│   │   ├── MASTER_RESEARCH_ARCHIVE.md
│   │   ├── IMPLEMENTATION_DECISIONS.md
│   │   ├── DATA_GAPS_AND_LIMITATIONS.md
│   │   ├── FAILURE_GUARDRAILS.md
│   │   ├── EVIDENCE_CATEGORIES.md
│   │   ├── VALIDATION_GOVERNANCE.md
│   │   ├── SYSTEM_ARCHITECTURE.md
│   │   ├── MODEL_VERSION_HISTORY.md
│   │   └── ... (other reference docs)
│   ├── results/           # Experiment result JSONs (results_h01..h67)
│   ├── registry/          # Hypothesis registry JSONs
│   └── code/
│       ├── guard.py       # Failure guard — check() required for every method
│       └── build_archive.py # Archive builder
├── data/
│   ├── sealed/            # CONSUMED holdout data — never use for tuning
│   └── ... (market data files)
├── ledger/                # Forward-only ledger (NEVER edit these files)
├── cloud_run.sh           # Deploys pipeline output to Cloudflare KV
└── .claude/
    ├── agents/hti-auditor.md  # Auditor subagent definition
    └── hooks/audit_gate.sh    # Stop hook: runs tests + audit
```

## 3. Strategy Families

| Family | Star Rating | Type | Key Metric |
|--------|------------|------|------------|
| SELL-80 | 4★ | Options (CE sell at 80-delta) | 71% win rate, 1.8 profit factor |
| +0.80 CALL (I7) | 3★ | Options (CE buy) | Directional, needs trend |
| +0.80 SELL-PUT (I8) | 3★ | Options (PE sell) | Bullish bias |
| STOCK 1:2 | 3★ | Cash equity | 1:2 risk-reward |
| SWING | 2★ | Multi-day options/equity | No hard stop (H-50 finding) |
| LOST | 1★ | Options (filtered from losses) | Hold-to-expiry only |

Star ratings from H-42 research (results_h42_stars.json).

## 4. Key Research Findings (67 Hypotheses, H-01 to H-67)

**Category A/B (actionable, built into system):**
- **SELL-80**: Best single strategy. 71% win, profit factor 1.8.
- **+0.80 variants**: Viable with trend alignment.
- **STOCK 1:2**: Works with strict 1:2 RR.
- **VIX contrarian** (H-64): Extreme VIX readings → mean-revert within 5 days (statistically significant).
- **False breakout rate** (H-65): 35.2% false breakouts in NIFTY, significant.

**Category C/D (rejected or informative):**
- Most ML/prediction models failed Bonferroni correction
- FX 99%, bearish mirror strategies rejected
- Cross-asset correlations too weak for trading
- Most sentiment/psychology behavioral tests failed (H-66: only 2 of 8 passed)

**Total findings in archive: 218**

## 5. Recent Versions (SYS-4.50 to SYS-4.57)

| Version | What It Added |
|---------|--------------|
| SYS-4.50 | H-61 smart alerts (11 categories) |
| SYS-4.51 | H-62 scheduled pipeline + push notifications |
| SYS-4.52 | H-63 autonomous strategy discovery (0 novel edges) |
| SYS-4.53 | H-64 market psychology / sentiment proxy |
| SYS-4.54 | H-65 stop hunting / retail traps (1 Bonferroni pass) |
| SYS-4.55 | H-66 deep market psychology (2 of 8 passed) |
| SYS-4.56 | H-67 Psychology Guard: Fear-Greed gauge + 7 warning types |
| SYS-4.57 | Individual strategy-level risk rules (display-only) |

## 6. How to Run

```bash
# Daily pipeline (generates signals, updates paper trades, uploads to KV)
python system/pipeline.py

# Live loop mode
python system/run.py --live

# Tests
python -m pytest -q system/tests

# After any code change, run the auditor subagent (hti-auditor)
# and fix every FAIL before finishing.
```

## 7. Deployment

- **Platform**: Cloudflare Workers (phone_app/worker.js)
- **Data store**: Cloudflare KV (uploaded via cloud_run.sh)
- **KV keys**: market, options, signals, paper, alerts, strategy_health, risk_assessment, psych_guard, etc.
- **Deploy worker.js**: Via Cloudflare dashboard (no wrangler CLI in container)
- **Decision cards artifact**: https://claude.ai/artifact/YQkGPV1JjRnhMay622NsD6

## 8. Psychology Guard (SYS-4.56/4.57)

Display-only system in `system/psych_guard.py`:
- **Fear-Greed composite** (0-100): VIX 35%, momentum 25%, 52-week proximity 25%, realised vol 15%
- **7 warning types**: premium multiple, absolute loss breach, swing drawdown, hold-to-expiry reminders
- **Per-family risk rules** in config.json `strategy_risk_rules`:
  - Options families: max 2.5% capital per trade (₹62,500 at ₹25L)
  - Stocks: max 1% capital per trade (₹25,000)
  - SELL-80/LOST: hold-to-expiry, premium 2x/3x warnings
  - STOCK 1:2: per-trade stop, breach alerts
  - SWING: no hard stop, -15%/-30% drawdown warnings
- **ZERO impact on paper trading** — display-only warnings

## 9. Standing Rules (MUST follow)

1. Read `CLAUDE.md` first every session
2. Read `MASTER_RESEARCH_ARCHIVE.md`, `IMPLEMENTATION_DECISIONS.md`, `DATA_GAPS_AND_LIMITATIONS.md`
3. Read `FAILURE_GUARDRAILS.md`; call `guard.py check()` for every method
4. Check `FAILED_EXPERIMENTS_REGISTER.csv` before proposing experiments
5. Never use sealed data (`data/sealed/`) for tuning — it's CONSUMED
6. Use forward-only ledger; call `guard.assert_forward_only()`; never edit ledger files
7. Never remove strategies/content — only move/relabel/demote/add
8. Never call a history-passed strategy "failed"
9. Realistic Indian cost model + flat ₹200/trade check
10. Run hti-auditor after every change, fix all FAILs
11. After experiments: write to `research/results/`, update archive via `build_archive.py`, bump `MODEL_VERSION_HISTORY.md`
12. Short Hinglish answers; work automatically
13. Nothing approved for live money
14. Never ask for or paste tokens/keys/passwords — secrets stay in Cloudflare
15. English-only, light-theme app
16. Don't touch other pages' UI ("baki pages ke ui me changes mt krna")
17. Futures: do nothing ("NHI FURE ME KUCH MT KRO")
18. Bonferroni correction on all test batteries

## 10. Pending Work

1. **Worker deploy**: `phone_app/worker.js` has Psychology Guard UI + risk table but needs manual deploy to Cloudflare dashboard
2. **2027 NSE holidays**: Add before 1 Jan 2027
3. **Anti-averaging rule**: User's biggest loss pattern is averaging down on losing options (November 2026 put story). Proposed but not confirmed: anti-averaging warning, trend-check, theta decay alerts
4. **Data freshness**: Paper state may be stale if pipeline hasn't run on a market day. Auto-clears after pipeline runs.
5. **User's real trading psychology**: Disposition effect (holds losers, cuts winners). November story: bought NIFTY puts against FII buying rally, averaged down 3x, lost to time decay. System should warn against this.

## 11. Cost Model

Indian brokerage: STT + exchange charges + GST + SEBI fee + stamp duty. Plus flat ₹200/trade conservative check. All calculations use this realistic cost model.

## 12. Git Info

- Branch: main
- Recent commits: SYS-4.52 through SYS-4.57 all pushed
- Commit messages end with `Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>`
