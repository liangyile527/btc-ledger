#!/usr/bin/env python3
"""
Local test harness + backtester for the BTC Ledger bot.

This uses the REAL wire protocol (agent-fun/btc-ledger/v1, from the
official kit downloaded 2026-12-11): one JSON line per asset per
15-minute step, in the order ETH, SOL, RAY, prices as decimal
integer strings in pBTC. Each line's decision applies to that
line's asset only, fills at the asset's next candle open minus
0.3% fee, and pct is a percent of total holdings E. The scorer
here is an independent re-implementation of the rules in
competition.yaml:

  * start 1 BTC = 1,000,000,000,000 pBTC, fee 0.3% per trade
  * a buy/sell decided on an asset's line executes at the NEXT
    candle of that asset, minus the fee; an order whose asset has
    no candle at the next step, or decided on the last step, never
    executes
  * remaining holdings are force-sold at the latest close, minus
    the fee, at the end
  * score = final BTC * (1 - max drawdown), max drawdown measured
    on the per-step equity curve (total holdings at each step's
    closes) against its running peak
  * at least one filled trade is required

This is still NOT the official harness: the authoritative check is
the kit's own `grade-local` on the practice window (see
BUILD_LOG.md). The synthetic scenarios below are sanity / stress
tests only — a good score here does not predict the finals score.

Synthetic data: the finals window is 2026-12-11 to 2026-12-14
and is not public yet, so the test candles are synthetic,
seeded, and labelled as such. Scenarios: steady uptrend,
crash-then-recovery, sideways chop, steady downtrend, rotation
(leadership changes mid-window), volatile bull.

Usage:
    python3 backtest.py            # generate data, run bot, print table
    python3 backtest.py --keep     # also keep the generated .jsonl files
"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOT = HERE / "bot.py"
DATA_DIR = HERE / "test_data"
ASSETS = ("ETH", "SOL", "RAY")
START = {"ETH": 0.033, "SOL": 0.00145, "RAY": 0.000022}
FEE = 0.003
N = 288
STEP_MS = 15 * 60_000
PBTC = 1_000_000_000_000
T0 = 1796084100000  # arbitrary step-0 close time, ms since epoch


def gen_scenario(name, seed):
    """Generate 288 synthetic steps for one scenario.

    Each step: {"i": n, "open": {asset: price}, "close": {asset: price}}.
    Prices are BTC per asset unit. Returns are log-normal with a
    per-asset drift that changes by regime, plus a common market
    factor so the assets move together more than independently.
    """
    rng = random.Random(seed)
    prices = dict(START)
    candles = []
    for i in range(N):
        # Regime drifts (per 15-min candle, log return).
        if name == "trend_up":
            drift = {"ETH": 0.0012, "SOL": 0.0016, "RAY": 0.0010}
        elif name == "crash":
            if i < 120:
                drift = {"ETH": 0.0008, "SOL": 0.0010, "RAY": 0.0006}
            elif i < 170:
                drift = {"ETH": -0.006, "SOL": -0.009, "RAY": -0.012}
            else:
                drift = {"ETH": 0.0015, "SOL": 0.0020, "RAY": 0.0012}
        elif name == "sideways":
            drift = {"ETH": 0.0, "SOL": 0.0, "RAY": 0.0}
        elif name == "downtrend":
            drift = {"ETH": -0.0012, "SOL": -0.0016, "RAY": -0.0010}
        elif name == "rotation":
            if i < 144:
                drift = {"ETH": 0.0015, "SOL": -0.0005, "RAY": 0.0}
            else:
                drift = {"ETH": -0.0008, "SOL": 0.0020, "RAY": 0.0010}
        elif name == "volatile_bull":
            drift = {"ETH": 0.0010, "SOL": 0.0014, "RAY": 0.0008}
        else:
            drift = {a: 0.0 for a in ASSETS}
        vol = 0.008 if name == "volatile_bull" else 0.004
        if name == "crash" and 120 <= i < 170:
            vol = 0.010
        market = rng.gauss(0, vol * 0.6)
        opens = dict(prices)
        closes = {}
        for a in ASSETS:
            r = drift[a] + market + rng.gauss(0, vol * 0.7)
            closes[a] = prices[a] * math.exp(r)
            prices[a] = closes[a]
        candles.append({"i": i, "open": opens, "close": closes})
    return candles


def wire_lines(candles):
    """Emit the real wire format: one line per asset per step, in
    ETH, SOL, RAY order, prices as pBTC integer strings."""
    lines = []
    for step in candles:
        t = T0 + step["i"] * STEP_MS
        for a in ASSETS:
            o = int(step["open"][a] * PBTC)
            c = int(step["close"][a] * PBTC)
            lines.append({"asset": a, "t": t, "open": str(o),
                          "high": str(max(o, c)), "low": str(min(o, c)),
                          "close": str(c), "volume": "0"})
    return lines


def run_bot(candles):
    """Feed wire-format lines to bot.py twice; return (decisions, ok)."""
    lines = wire_lines(candles)
    text = "".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines)
    outs = []
    for _ in range(2):
        p = subprocess.run([sys.executable, str(BOT)], input=text,
                           capture_output=True, text=True, timeout=60)
        if p.returncode != 0:
            raise RuntimeError(f"bot exited {p.returncode}: {p.stderr[:2000]}")
        outs.append(p.stdout)
    out_lines = outs[0].strip().splitlines()
    if len(out_lines) != len(lines):
        raise RuntimeError(f"bot gave {len(out_lines)} decisions for {len(lines)} lines")
    decisions = [json.loads(x) for x in out_lines]
    for d in decisions:
        if d.get("action") not in ("hold", "buy", "sell"):
            raise RuntimeError(f"bad action: {d}")
        if d.get("action") in ("buy", "sell"):
            pct = d.get("pct")
            if not isinstance(pct, int) or not 20 <= pct <= 100:
                raise RuntimeError(f"bad pct: {d}")
    return decisions, outs[0] == outs[1]


def score_run(candles, decisions):
    """Score wire-format decisions with the rules' scorer.

    Decisions are per line and apply to that line's asset. A pending
    order fills at its asset's next step's open; a sell's quantity is
    fixed at decision time from E and the latest close.
    """
    cash = 1.0
    holdings = {a: 0.0 for a in ASSETS}
    held = None
    pending = {}  # asset -> (action, pct, qty or None)
    peak = 1.0
    max_dd = 0.0
    filled = 0

    def equity(prices):
        return cash + sum(holdings[a] * prices[a] for a in ASSETS)

    di = 0  # decision index over wire lines
    for i, candle in enumerate(candles):
        opens, closes = candle["open"], candle["close"]
        # Settle pending orders for assets with a line this step, at
        # this step's open (fills happen before the step's first line).
        for a in ASSETS:
            if a in pending:
                action, pct, qty = pending.pop(a)
                price = opens[a]
                if action == "buy":
                    eq = equity({**closes, a: price})
                    spend = min(cash, pct / 100.0 * eq)
                    if spend > 0:
                        holdings[a] += spend * (1 - FEE) / price
                        cash -= spend
                        held = a
                        filled += 1
                else:  # sell
                    if qty and qty > 0 and holdings[a] > 0:
                        q = min(qty, holdings[a])
                        holdings[a] -= q
                        cash += q * price * (1 - FEE)
                        filled += 1
                        if holdings[a] <= 1e-12:
                            holdings[a] = 0.0
                            held = None
        # Per-step equity curve for the drawdown.
        eq = equity(closes)
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak if peak > 0 else 0.0)
        # Record this step's decisions (one per asset line, in order).
        for a in ASSETS:
            d = decisions[di]
            di += 1
            if i < len(candles) - 1 and d["action"] in ("buy", "sell"):
                if d["action"] == "buy":
                    pending[a] = ("buy", d["pct"], None)
                else:
                    eq_now = equity(closes)
                    qty = (d["pct"] / 100.0 * eq_now) / closes[a] if closes[a] > 0 else 0.0
                    pending[a] = ("sell", d["pct"], min(qty, holdings[a]))
    # Force-sell remaining holdings at the latest close, minus fee.
    last_close = candles[-1]["close"]
    final = cash + sum(holdings[a] * last_close[a] * (1 - FEE) for a in ASSETS)
    score_pbtc = math.floor(final * PBTC * (1 - max_dd))
    return {
        "final_btc": round(final, 6),
        "max_drawdown": round(max_dd, 4),
        "score_pbtc": score_pbtc,
        "score_btc": round(score_pbtc / PBTC, 6),
        "filled_trades": filled,
        "buys": sum(1 for d in decisions if d["action"] == "buy"),
        "sells": sum(1 for d in decisions if d["action"] == "sell"),
    }


def hold_only(candles):
    """Baseline: never trade. Final = 1 BTC, DD = 0, score = 1 BTC,
    but hold-only ranks below every traded entry per the brief."""
    return {"final_btc": 1.0, "max_drawdown": 0.0, "score_btc": 1.0,
            "filled_trades": 0}


def main():
    scenarios = [
        ("trend_up", 11), ("crash", 22), ("sideways", 33),
        ("downtrend", 44), ("rotation", 55), ("volatile_bull", 66),
    ]
    DATA_DIR.mkdir(exist_ok=True)
    results = {}
    print(f"{'scenario':<14} {'final_BTC':>10} {'maxDD':>7} {'score_BTC':>10} "
          f"{'filled':>6} {'buy':>4} {'sell':>4}  deterministic")
    for name, seed in scenarios:
        candles = gen_scenario(name, seed)
        with open(DATA_DIR / f"{name}.jsonl", "w") as f:
            for c in candles:
                f.write(json.dumps(c) + "\n")
        decisions, deterministic = run_bot(candles)
        r = score_run(candles, decisions)
        r["deterministic"] = deterministic
        results[name] = r
        print(f"{name:<14} {r['final_btc']:>10.6f} {r['max_drawdown']:>7.2%} "
              f"{r['score_btc']:>10.6f} {r['filled_trades']:>6} "
              f"{r['buys']:>4} {r['sells']:>4}  {deterministic}")
        if not deterministic:
            print("  WARNING: bot is not deterministic on this scenario")
    with open(HERE / "backtest_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("\nHold-only baseline for reference: final 1.000000 BTC, "
          "maxDD 0.00%, score 1.000000 BTC — but hold-only ranks below "
          "every traded entry, so it is not a viable entry.")
    print("Full results written to backtest_results.json; "
          "candles in test_data/*.jsonl (synthetic, seeded).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
