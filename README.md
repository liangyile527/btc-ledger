# btc-ledger

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/liangyile527/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/liangyile527/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A deterministic trading bot for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty, $50 in USDC. It starts with 1 BTC of paper money, trades ETH, SOL and RAY against BTC on 15-minute candles, and is scored on the BTC it keeps multiplied by (1 − max drawdown).

## Run it

```sh
python3 main.py < candles.jsonl > decisions.jsonl
```

`main.py` is the entrypoint the grader runs; it calls the bot in
`bot.py`, which reads one JSON candle per line from stdin and writes exactly one decision per line to stdout: `{"action":"hold"}` or `{"action":"buy","pct":N}` / `{"action":"sell","pct":N}`. Python 3 standard library only, no network, no randomness — run it twice and the decisions are byte-identical.

```sh
python3 backtest.py   # synthetic-data backtest + determinism check
```

## Strategy

Trend/momentum with strict drawdown control: staged entries (60% then 40%) only on a confirmed trend, sell 50% at 2% drawdown and 100% at 4% or on trend reversal, an 8-candle cooldown between trades so the 0.3% fee cannot bleed the score away. Full reasoning, parameters and backtest results: [STRATEGY.md](STRATEGY.md).

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
