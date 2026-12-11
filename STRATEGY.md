# BTC Ledger — Strategy

Bounty: **BTC Ledger: Trade 3 Assets, Keep the Most BTC**
https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4

Prize $50 total (1st $30, 2nd $14, 3rd $6). Entries close 2026-12-11 12:00 UTC.
Finals replay: 288 15-minute candles, 2026-12-11T12:15Z to 2026-12-14T12:00Z,
assets ETH, SOL, RAY priced in BTC. Start 1 BTC. Fee 0.3% per trade.
Score = final BTC × (1 − max drawdown).

## The scoring function drives everything

Score is a product, not a sum: a 20% gain with a 20% drawdown scores
0.96, worse than doing nothing (1.00 — except hold-only ranks below
every traded entry, so doing nothing is not actually an option).
Every design choice below is therefore about **buying drawdown
protection first, and return second**:

* A trade must clear the 0.3% fee twice over (in and, eventually,
  out) before it is worth taking. Small, frequent trades are the
  worst possible behaviour under this scorer: each round trip
  costs ~0.6% and adds drawdown risk.
* A single deep drawdown multiplies the whole final balance down.
  Cutting a losing position early is worth far more than squeezing
  the last few percent out of a winner.

## Decision logic (`bot.py`, Python 3 stdlib only, no network)

The bot reads one JSON candle per line from stdin and writes exactly
one decision per line to stdout (`hold` / `buy pct` / `sell pct`,
pct an integer 20–100). The protocol is one line **per asset per
step** — 864 lines for the 288-step window, in ETH, SOL, RAY order —
each line one asset's candle with prices as pBTC integer strings,
and each decision applies to **that line's asset only**. It is fully
deterministic: no randomness, no wall clock, no environment input.
Run twice, the outputs are byte-identical (verified by `backtest.py`
and by the kit's `grade-local`, which regrades byte for byte).

### 1. Warm-up — first 24 steps: hold

The slow average needs 24 closes to mean anything. Trading before
that is guessing, and guessing costs 0.3% a time. Warm-up, cooldown,
re-entry block and the late-buy cutoff are all counted in **steps**,
not lines: three lines make one step.

### 2. Signal — trend + momentum, per asset

For each of ETH, SOL, RAY, on closes:

* Fast average = 6-candle SMA, slow average = 24-candle SMA.
* Momentum 6 = close / close 6 ago − 1; momentum 12 likewise.
* Combined score = 0.6 × momentum-12 + 0.4 × momentum-6,
  +0.002 if fast > slow, −0.004 otherwise.

The line's asset is the candidate: while flat, each asset is judged
only on its own lines. An entry requires all of:

* Combined score ≥ 0.015 (1.5% — comfortably above the round-trip
  fee, and above the ~1.4% noise level of a 12-step momentum
  print at typical crypto volatility),
* Momentum-6 > 0 and momentum-12 > 0.005,
* Fast average at least 0.3% above slow average (the trend must be
  visibly separated, not a noisy crossover).

A decision on one asset's line cannot sell another asset, so there
is no switching: the bot exits the held asset on the held asset's
own lines, and only then enters a new leader on that asset's lines.

### 3. Position sizing — staged entry, one asset at a time

* First entry: **buy 60%** of total equity in the best asset.
* Second stage: **buy 40%** more only if the trend is still strong
  (score ≥ 0.012) and the position is under 75% invested.
* The bot holds at most one asset at a time. While it holds one
  asset, other assets' lines are answered hold: a line can only
  trade its own asset, so rotation happens by exiting on the
  held asset's lines first, then entering the new leader on its
  own lines (usually the next step).

Staging matters for drawdown: if the first 60% immediately falls,
the remaining 40% of cash was never exposed to it.

### 4. Risk controls — the core of the strategy

The bot receives no fill confirmations, so it simulates its own
fills exactly as the rules describe: an order decided on an asset's
line settles at that asset's next line's open, minus 0.3%, and only
when that line is exactly one step later — otherwise the asset had
no candle at the next step and the order was rejected. Equity, peak
and drawdown are tracked on the latest closes from that internal
simulation.

* **Drawdown 2% → sell 50%.** Halve exposure at the first sign
  the peak is slipping away.
* **Drawdown 4% → sell 100%.** A 4% drawdown already costs 4% of
  score on top of whatever the balance lost; no single position
  is worth defending past that.
* **Trend reversal → sell 100%.** Fast average back below slow
  average *and* momentum-6 below −0.2%, or momentum-6 below −0.8%
  on its own. A reversal exit is not subject to the cooldown.
* **Cooldown 8 steps** between non-risk trades. After any trade,
  the bot waits 2 hours of steps before trading again (except
  for a risk exit). This is the single most effective fee control.
* **Re-entry block 12 steps** after exiting an asset, unless
  its score is now above 0.025. Exiting and immediately re-buying
  the same asset is the classic whipsaw loss.
* **No new buys in the last 12 steps** (the replay is 288
  steps). An order on the last step never executes, and a late
  entry has no time to earn its fee back.
* **Fallback trade:** if still flat at step 150, take a 20%
  position in the best asset if it is at least flat-to-up and
  above its slow average. Hold-only ranks below every traded
  entry, so the bot must have at least one filled trade — but
  it takes the smallest allowed size (20%) for that insurance.

Deliberately *not* included: a "momentum faded, halve" rule.
In testing, halving on a small negative 6-candle momentum and
then re-buying was the main source of churn in choppy markets,
so it was removed. Only a confirmed reversal or a drawdown
threshold exits a position.

## Why this limits drawdown

1. **Cash is the hedge.** The bot is never forced to be invested:
   staged entry, 50% cuts at 2% drawdown, and full exits at 4%
   mean peak-to-trough equity moves are cut off early, while
   the cash portion cannot draw down at all.
2. **One asset, one direction.** No leverage, no shorting, no
   simultaneous bets that can all fall together.
3. **Fees are budgeted, not ignored.** Every entry hurdle
   (1.5% score) is set against the 0.6% round-trip cost, and
   the cooldown caps the number of round trips the bot can
   possibly pay for.
4. **Exits are faster than entries.** An entry needs four
   conditions to align; an exit needs one bad print. That
   asymmetry is intentional: under a score that multiplies by
   (1 − drawdown), a late exit is far more expensive than a
   missed entry.

## Local backtest results (synthetic data — see caveat)

`backtest.py` generates six seeded synthetic 288-step windows in
the real wire format (one line per asset per step, pBTC string
prices) and scores the bot with an independent engine implementing
the rules (fee, next-same-asset-open execution, force-sell at the
end, score = final × (1 − max DD) on the per-step equity curve).
Determinism: run twice, outputs identical, on all six scenarios.

| Scenario | Final BTC | Max DD | Score (BTC) | Filled trades |
|---|---:|---:|---:|---:|
| trend_up | 1.330 | 2.28% | 1.300 | 10 |
| crash (up, −crash, recovery) | 0.973 | 3.84% | 0.936 | 40 |
| sideways | 0.947 | 6.80% | 0.883 | 29 |
| downtrend | 0.981 | 3.24% | 0.949 | 6 |
| rotation (ETH leads, then SOL) | 1.468 | 1.81% | 1.442 | 8 |
| volatile_bull | 0.957 | 7.12% | 0.889 | 49 |

Average score 1.066 BTC. The bot wins clearly in trending and
rotating markets, limits the damage in a crash to 3.84%
drawdown, and loses 5–12% in flat/down/choppy markets — the
expected cost of being long-only and being required to trade at
least once. Choppy markets are the weak spot: sideways and
volatile_bull trade 29–49 times and the 0.3% fee plus whipsaws
eat the score. (The 2026-12-09 table that averaged 1.098 BTC
was run on the wrong wire format — one combined line per step —
and is superseded by this one.)

## Official kit validation (2026-12-11, practice window)

The official kit was downloaded from
`https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/kit`
and the entry graded with `node cli/makefun.mjs grade-local
--driver process` on the practice window (2026-12-01T00:15Z to
2026-12-04T00:00Z, 288 steps, 864 lines, real recorded candles):

| Entry | Score (BTC) | Final BTC | Max DD | Trades |
|---|---:|---:|---:|---:|
| This bot (fixed) | 0.9867 | 1.0129 | 2.58% | 20 |
| House momentum baseline | 0.6209 | 0.7880 | 21.20% | 440 |
| Hold-only (reference) | 1.0000 | 1.0000 | 0% | 0 |

The pre-fix bot scored 1.0000 with **0 trades** on the same
window — it answered hold to all 864 lines, because the real
protocol sends prices as pBTC integer strings and one line per
asset, which its parser rejected. The fix (this version) trades,
passes the bar (≥1 filled trade), and is deterministic (the
grader's regrade reproduced byte for byte). Two parameter
variants were tried on the practice window the same day and both
scored worse, so the Dec 9 parameters were kept: stricter entries
+ 12-step cooldown → 0.9687; looser drawdown exits (3%/6%) →
0.9784. Practice scores do not predict the finals score
(2026-12-11 to 2026-12-14, not yet recorded) — they only prove
the entry runs correctly on the real harness.

## Caveats — what this entry does not know

* **The official kit validation is done** (see above): the candle
  schema is one line per asset per step with pBTC string prices,
  and each decision applies to that line's asset — there is no
  asset field in the decision. The pre-fix version of this bot
  misunderstood that and would have held on every line; the
  current version is built for the real protocol and graded on
  the kit's practice window.
* **The finals candles are not public yet.** All backtest numbers
  above are on synthetic, seeded data, and the practice grade is
  on Dec 1–4 data. They test that the bot behaves sanely (no
  crashes, no churn, drawdown control works) — they do not
  predict the finals score.
* **One decision was rejected in the practice grade** (1 of 864):
  the replay refused one order the bot's internal simulation
  expected to fill. With 20 filled trades it does not affect
  eligibility, but it means the internal fill simulation and
  the real replay disagree somewhere at the margin.
* **No real trading.** Nothing here trades for real money, connects
  to a wallet, or touches an exchange. The bot is a paper-trading
  program run in a sandbox by the bounty scorer.

## Run it

```sh
python3 main.py < candles.jsonl > decisions.jsonl   # the grader's entrypoint
python3 backtest.py   # regenerate synthetic data, run the bot twice per scenario, print the table
```
