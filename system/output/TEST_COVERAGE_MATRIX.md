# Test coverage matrix

Software tests and display checks do **not** prove a strategy makes money. Only the forward ledger can, once it has enough completed trades.

## Automatic audit checks (system/audit_system.py)

| # | Area | Check | Result | Type | Data | Proves | Does NOT prove |
|---|---|---|---|---|---|---|---|
| A1 | Data | Pipeline output written today (UTC) | PASS | data quality | real data | data is current | data is correct in every row |
| A2 | Data | NIFTY daily data up to last session | PASS | data quality | real data | data is current | data is correct in every row |
| A3 | Data | BANKNIFTY daily data up to last session | PASS | data quality | real data | data is current | data is correct in every row |
| A4 | Data | India VIX up to last session | PASS | data quality | real data | data is current | data is correct in every row |
| A5 | Data | 30 scanner stocks up to last session | PASS | data quality | real data | data is current | data is correct in every row |
| A6 | Data | Forex pairs refreshed | PASS | data quality | real data | data is current | data is correct in every row |
| A7 | Strategies | Rule I1 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A8 | Strategies | Rule I2 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A9 | Strategies | Rule I3 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A10 | Strategies | Rule I4 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A11 | Strategies | Rule I5 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A12 | Strategies | Rule I6 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A13 | Strategies | Rule I7 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A14 | Strategies | Rule I8 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A15 | Strategies | Rule I9 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A16 | Strategies | Rule I10 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A17 | Strategies | Rule I11 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A18 | Strategies | Rule I12 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A19 | Strategies | Rule I13 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A20 | Strategies | Rule M1 present with trigger/today/probability | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A21 | Strategies | SELL-80 #1 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A22 | Strategies | SELL-80 #2 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A23 | Strategies | SELL-80 #3 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A24 | Strategies | SELL-80 #4 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A25 | Strategies | SELL-80 #5 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A26 | Strategies | SELL-80 #6 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A27 | Strategies | SELL-80 #7 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A28 | Strategies | SELL-80 #8 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A29 | Strategies | SELL-80 #9 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A30 | Strategies | SELL-80 #10 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A31 | Strategies | SELL-80 #11 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A32 | Strategies | BUY-80 #1 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A33 | Strategies | BUY-80 #2 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A34 | Strategies | BUY-80 #3 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A35 | Strategies | BUY-80 #4 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A36 | Strategies | BUY-80 #5 evaluated | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A37 | Strategies | SELL-80 count = 11, BUY-80 count = 5 | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A38 | Strategies | 95% predictions: indices (24) + 30 stocks (60) | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A39 | Strategies | Forex scanner ran | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A40 | Strategies | Stock pattern scanner ran | PASS | software | real data | each strategy ran and produced a status | the strategy makes money |
| A41 | Numbers | +0.80 Strategy card = research (47% / +8.0%) | PASS | backtest reproduction | real data | card numbers equal the research trade files | the research itself is right or the edge is real |
| A42 | Numbers | +0.80 Sell-Put card = research | PASS | backtest reproduction | real data | card numbers equal the research trade files | the research itself is right or the edge is real |
| A43 | Numbers | +0.80 BankNifty Sell-Put card = research | PASS | backtest reproduction | real data | card numbers equal the research trade files | the research itself is right or the edge is real |
| A44 | Numbers | SELL-80 #1 recomputed from trades (225 / 93.3% / +₹800 / -₹44) | PASS | backtest reproduction | real data | card numbers equal the research trade files | the research itself is right or the edge is real |
| A45 | Numbers | BUY-80 #1 recomputed (85.9% / 88.0%, 5:1) | PASS | backtest reproduction | real data | card numbers equal the research trade files | the research itself is right or the edge is real |
| A46 | Numbers | Lost Strategy NIFTY card = research | PASS | backtest reproduction | real data | card numbers equal the research trade files | the research itself is right or the edge is real |
| A47 | Live API | Upstox NIFTY option chain | PASS | integration | live broker data | live option chain reachable | orders can be placed |
| A48 | Live API | +0.80 card shows a live contract with target/stop | PASS | integration | live broker data | live option chain reachable | orders can be placed |
| A49 | Live API | Upstox token location | WARN | integration | live broker data | live option chain reachable | orders can be placed |
| A50 | Dashboard | desk: all 8 tabs open exactly one section | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A51 | Dashboard | desk: no script errors | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A52 | Dashboard | desk: no horizontal scroll | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A53 | Dashboard | nojs: all 8 tabs open exactly one section | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A54 | Dashboard | nojs: no script errors | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A55 | Dashboard | nojs: no horizontal scroll | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A56 | Dashboard | phone: all 8 tabs open exactly one section | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A57 | Dashboard | phone: no script errors | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A58 | Dashboard | phone: no horizontal scroll | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A59 | Dashboard | dark: all 8 tabs open exactly one section | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A60 | Dashboard | dark: no script errors | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A61 | Dashboard | dark: no horizontal scroll | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A62 | Dashboard | Branded title Harsh_Trading_Intelligence | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A63 | Dashboard | Today page shows 'RARE EVENTS' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A64 | Dashboard | Today page shows 'RANGE, NOT DIRECTION' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A65 | Dashboard | Today page shows 'FUTURES' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A66 | Dashboard | Today page shows '+0.80 Strategy' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A67 | Dashboard | Today page shows 'SELL-80' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A68 | Dashboard | Today page shows 'BUY-80' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A69 | Dashboard | Today page shows 'Lost Strategy' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A70 | Dashboard | Today page shows '95% predictions' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A71 | Dashboard | Today page shows 'Forex' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A72 | Dashboard | Today page shows 'Tested and rejected' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A73 | Dashboard | Today page shows 'Today at a glance' | PASS | UI | generated page | pages open, no script errors, no sideways scroll | the content is correct |
| A74 | Truth | Truth registry covers every deployed family | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A75 | Truth | Nothing labelled APPROVED without a forward record | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A76 | Truth | SELL-80 #4 marked REJECTED (no better than random weeks) | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A77 | Truth | SELL-80 #1 card shows the Rs 1 worse-fill win rate | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A78 | Truth | SELL-80 #2 card shows the Rs 1 worse-fill win rate | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A79 | Truth | SELL-80 #3 card shows the Rs 1 worse-fill win rate | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A80 | Truth | SELL-80 #4 card shows the Rs 1 worse-fill win rate | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A81 | Truth | Every card shows 'Never tested' list | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A82 | Truth | Every phone-app signal carries an evidence label | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A83 | Truth | Futures stop is computed from the futures price (not spot) | PASS | disclosure | research results | limits are shown on cards | the strategy is safe |
| A84 | Security | Phone app PIN lockout after wrong tries | PASS | software | code inspection | guards exist in code | they cannot be bypassed in production |
| A85 | Security | Phone app never stores Kotak MPIN | PASS | software | code inspection | guards exist in code | they cannot be bypassed in production |
| A86 | Security | Relay requires HMAC signature + 120 s window | PASS | software | code inspection | guards exist in code | they cannot be bypassed in production |
| A87 | Security | Phone app script parses (node --check) | PASS | software | code inspection | guards exist in code | they cannot be bypassed in production |
| A88 | Round 4 | SELL-80 #1-#3 reconstructed from raw NSE file (all entries traded closes) | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A89 | Round 4 | Multiple-testing correction reported (cells searched) | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A90 | Round 4 | Worst open loss shown on SELL-80 #1 card | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A91 | Round 4 | Naked short-option rules failing the Rs 25,000 risk budget are REJECTED | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A92 | Round 4 | BUY-80 real-price check used the full 2016-2026 option file | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A93 | Round 4 | Every strategy on the phone has target/stop/risk-reward/max-loss shown up front | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A94 | Round 4 | Phone: Buy/Sell button only when the strategy FIRES (client) | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A95 | Round 4 | Phone: server blocks orders for non-firing / mismatched strategies | PASS | execution / risk / statistics | real NSE data | reconstruction, risk-budget, multiple-testing and order gating are in place | future profitability |
| A96 | Governance | Strategy ledger complete (every manifest id has a line) | PASS | ledger | ledger files | hash chain intact, manifests complete, anchor written | inputs were true or that the forward record shows profit (too young) |
| A97 | Governance | Ledger anchor written (head hashes) | PASS | ledger | ledger files | hash chain intact, manifests complete, anchor written | inputs were true or that the forward record shows profit (too young) |
| A98 | Governance | Forward ledger hash chain intact | PASS | ledger | ledger files | hash chain intact, manifests complete, anchor written | inputs were true or that the forward record shows profit (too young) |
| A99 | Tests | Automated test suite | PASS | software | mixed | unit tests pass | trading edge |

## Unit tests (python -m pytest -q system/tests)

| # | Test | What it asserts | Data |
|---|---|---|---|
| T1 | test_guard_blocks_failed_methods | guard blocks failed methods | code / fixed inputs |
| T2 | test_iv_roundtrip | iv roundtrip | code / fixed inputs |
| T3 | test_payoff_maxloss_breakeven | payoff maxloss breakeven | code / fixed inputs |
| T4 | test_no_trade_is_default_and_cards_withhold_without_live | no trade is default and cards withhold without live | pipeline output (real data, no network) |
| T5 | test_direction_cannot_override_option_decision | direction cannot override option decision | code / fixed inputs |
| T6 | test_every_output_carries_evidence | every output carries evidence | pipeline output (real data, no network) |
| T7 | test_withdrawn_labels_not_shown | withdrawn labels not shown | pipeline output (real data, no network) |
| T8 | test_strike_table_has_oi_greeks | strike table has oi greeks | pipeline output (real data, no network) |
| T9 | test_ranking_has_all_lists_and_components | ranking has all lists and components | pipeline output (real data, no network) |
| T10 | test_ledger_tamper_evident_and_resolver | ledger tamper evident and resolver | synthetic/tmp |
| T11 | test_consumed_data_cannot_be_reused | consumed data cannot be reused | code / fixed inputs |
| T12 | test_dashboard_never_labels_experimental_as_validated | dashboard never labels experimental as validated | pipeline output (real data, no network) |
| T13 | test_horizons_never_forecast_direction | horizons never forecast direction | pipeline output (real data, no network) |
| T14 | test_data_quality_gates | data quality gates | pipeline output (real data, no network) |
| T15 | test_ledger_records_are_marked_provisional_when_needed | ledger records are marked provisional when needed | code / fixed inputs |
| T16 | test_user_scenario_big_move_expensive_iv_gives_no_trade | Big move likely + direction uncertain + IV expensive + model EV negative + short strangle unacceptable -> NO TRADE, with each module's view in the trace. | pipeline output (real data, no network) |
| T17 | test_truth_registry_complete_and_honest | truth registry complete and honest | pipeline output (real data, no network) |
| T18 | test_export_signals_carry_instrument_key_and_evidence | export signals carry instrument key and evidence | pipeline output (real data, no network) |
| T19 | test_futures_stop_shown_from_futures_price | futures stop shown from futures price | pipeline output (real data, no network) |
| T20 | test_strategy_ledger_records_all_dedups_and_detects_missing | SYS-4.1: every strategy (incl. waiting) recorded once per date+status, manifest per run, missing lines detectable. | synthetic/tmp |
| T21 | test_round4_risk_verdicts_and_open_loss | round4 risk verdicts and open loss | pipeline output (real data, no network) |
| T22 | test_phone_orders_gated_to_firing_strategies | phone orders gated to firing strategies | code / fixed inputs |

Reproduce: `bash cloud_run.sh` (pipeline + audit) then `python -m pytest -q system/tests` and `python system/coverage_matrix.py`.
