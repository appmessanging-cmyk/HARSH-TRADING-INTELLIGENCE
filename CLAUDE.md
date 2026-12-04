# strategy-lab — instructions for every session

1. **Read first, before any work:** (also `research/archive/EVIDENCE_CATEGORIES.md` — only Category A/B may be built on)
   - `research/archive/MASTER_RESEARCH_ARCHIVE.md`
   - `research/archive/IMPLEMENTATION_DECISIONS.md`
   - `research/archive/DATA_GAPS_AND_LIMITATIONS.md`
2. Read `research/archive/FAILURE_GUARDRAILS.md`; the system must call `research/code/guard.py` check() for every method. Check `research/archive/FAILED_EXPERIMENTS_REGISTER.csv` before proposing an experiment. Do not repeat a failed test without a material change, and state that change.
3. Do not discard, overwrite or re-tune on validated findings. Never use the sealed instruments (`data/sealed/`) for tuning.
4. After any new experiment:
   - write the outputs to `research/results/`;
   - add the finding in `research/code/build_archive.py` and rerun it;
   - bump `research/archive/MODEL_VERSION_HISTORY.md`.
5. Costs: the realistic Indian cost model plus a flat ₹200/trade check.
6. User preference: short answers in Hinglish; work automatically.
7. Nothing is approved for live money; see the live-trading status in IMPLEMENTATION_DECISIONS.md.
8. One-command run: `python system/pipeline.py` (Windows: RUN_TRADING_INTELLIGENCE.bat). The analysis system lives in `system/` (see `research/archive/SYSTEM_ARCHITECTURE.md`). Run `python system/run.py --live` and `python -m pytest -q system/tests` after any change. The published decision cards are at https://claude.ai/artifact/YQkGPV1JjRnhMay622NsD6 (republish `system/output/latest_cards.html`).
9. Part 8 governance: the Jul-2024..Nov-2026 holdout and data/sealed are CONSUMED. Use only the forward ledger (`ledger/`, append-only, hash-chained) for any selection or promotion; call `guard.assert_forward_only()`. Never edit ledger files. Read `research/archive/VALIDATION_GOVERNANCE.md`.
10. Auto-audit: after every change run the `hti-auditor` subagent (.claude/agents/hti-auditor.md) and fix every FAIL it reports before finishing. A Stop hook (.claude/hooks/audit_gate.sh) also runs the tests + system audit and blocks finishing on a non-data FAIL. Standing user rules: never remove strategies or content (only move/relabel/demote/add); never call a history-passed strategy 'failed'; work automatically without asking for instructions.
