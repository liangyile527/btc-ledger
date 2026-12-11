# BTC Ledger — Local Backtest Results

Generated 2026-12-11 by `python3 backtest.py` (rewritten for the real
wire format — see BUILD_LOG.md §7).
Synthetic, seeded 288-step windows in the real wire format (one line
per asset per step, pBTC string prices). The finals candles
(2026-12-11 to 2026-12-14) are not public yet, so these numbers
test sane behaviour, not the finals score. Scorer implements the
rules: 0.3% fee, orders execute at the asset's next open,
force-sell at the end, score = final BTC × (1 − max drawdown) on
the per-step equity curve.

| Scenario | Final BTC | Max DD | Score (BTC) | Score (pBTC) | Filled trades | Buys | Sells | Deterministic |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| trend_up | 1.330184 | 2.28% | 1.299903 | 1299903013285 | 10 | 6 | 4 | yes |
| crash | 0.973360 | 3.84% | 0.935940 | 935940147433 | 40 | 17 | 23 | yes |
| sideways | 0.947410 | 6.80% | 0.882956 | 882955621291 | 29 | 13 | 16 | yes |
| downtrend | 0.980720 | 3.24% | 0.948933 | 948932733272 | 6 | 3 | 3 | yes |
| rotation | 1.468240 | 1.81% | 1.441595 | 1441594758531 | 8 | 6 | 3 | yes |
| volatile_bull | 0.957077 | 7.12% | 0.888890 | 888889534415 | 49 | 23 | 26 | yes |

Average score: 1.066 BTC. Hold-only baseline (for reference):
final 1.000000 BTC, max DD 0%, score 1.000000 BTC — but hold-only
ranks below every traded entry, so it is not a viable entry.

Official kit grade on the practice window (real Dec 1–4 candles,
2026-12-11): this bot 0.986720 BTC (final 1.012904, max DD 2.58%,
20 trades, bar met); house momentum baseline 0.620892 BTC
(440 trades, fee-bled). Practice scores do not predict the finals.

Full machine-readable results: `backtest_results.json`.
Candles: `test_data/*.jsonl` (synthetic, seeded).
