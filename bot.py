#!/usr/bin/env python3
"""
BTC Ledger bot — make.fun bounty
"BTC Ledger: Trade 3 Assets, Keep the Most BTC"
https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4

Protocol (agent-fun/btc-ledger/v1, from the official kit
downloaded 2026-12-11: competition.yaml, protocol.schema.json and
baselines/momentum-python/main.py — verified against the kit's
own grader with `grade-local` on the practice window):
  * stdin: one JSON candle per line, ONE LINE PER ASSET per
    15-minute step, in the order ETH, SOL, RAY. Each line is
        {"asset":"ETH","t":<close, ms since epoch>,
         "open":"<pBTC>","high":"<pBTC>","low":"<pBTC>",
         "close":"<pBTC>","volume":"0"}
    Prices are decimal integer STRINGS in pBTC (10^-12 BTC) per
    whole unit. An asset with no recorded candle at a step gets
    no line at that step. BTC itself gets no line.
  * stdout: exactly one JSON decision per input line, FOR THAT
    LINE'S ASSET, written and flushed before the next line:
        {"action":"hold"} | {"action":"buy","pct":N} |
        {"action":"sell","pct":N}, N an integer in [20, 100].
    pct is a percent of TOTAL HOLDINGS E (BTC balance + every
    position valued at its latest close), not of the position.
    Any other answer counts as a hold.
  * A buy/sell decided on an asset's line fills at the OPEN of
    that asset's NEXT candle, minus a 0.3% fee. An order whose
    asset has no candle at the next step, or decided on the last
    step, never fills. All orders of a step fill before the next
    step's first line, in decision order.
  * Remaining holdings are force-sold at the latest close, minus
    0.3%, at the end. Score = final BTC * (1 - max drawdown),
    drawdown measured on the per-step equity curve.
  * At least one filled trade is required; hold-only ranks below
    every traded entry and takes no prize.
  * The entry is run twice and the decisions must be identical
    both times. No randomness, no wall clock, no network.

Strategy in one paragraph (full version in STRATEGY.md)
--------------------------------------------------------
Trend/momentum with strict drawdown control, one asset at a
time. Each asset is judged only on its own lines. Warm up 24
steps so the slow average is meaningful. Enter only when the
asset's fast average is above its slow average, its 6- and
12-step momentum are positive and its combined momentum score
clears a fee-aware threshold; enter in two stages (60% then 40%
of total holdings). Exit fast on trend reversal or on drawdown:
sell 50% at 2% drawdown from the internal equity peak, 100% at
4%. Never trade more often than every 8 steps except for a risk
exit, so the 0.3% fee cannot bleed the score away. No new buys
in the last 12 steps (an order on the last step never executes,
and a late entry has no time to earn its fee back).

Internal accounting
-------------------
The bot never receives fill confirmations, so it simulates its
own fills as the rules describe: an order decided on an asset's
line settles at that asset's next line's open, minus 0.3%, and
only when that line is exactly one step later — otherwise the
order was rejected (the asset had no candle at the next step)
and is dropped. Equity, peak and drawdown are tracked on the
latest closes. That internal equity is what drives the risk
exits. All counts (warmup, cooldown, re-entry block, late-buy
cutoff) are in STEPS, not lines: three lines make one step.
"""
import sys
import json
import math

ASSETS = ("ETH", "SOL", "RAY")
STEP_MS = 15 * 60_000            # 900000 ms per step
PBTC = 1e12                      # pBTC per BTC
START_BTC = 1.0
FEE = 0.003
EXPECTED_TOTAL = 288             # steps in the replay window
FAST = 6                         # fast average window (steps)
SLOW = 24                        # slow average window (steps)
MOM_FAST = 6                     # fast momentum lookback (steps)
MOM_SLOW = 12                    # slow momentum lookback (steps)
ENTRY_SCORE = 0.015              # combined momentum needed to enter
ADD_SCORE = 0.012                # momentum needed to add the 2nd stage
COOLDOWN = 8                     # min steps between non-risk trades
REENTRY_BLOCK = 12               # min steps before re-buying an exited asset
DD_HALF = 0.02                   # drawdown -> sell 50%
DD_FULL = 0.04                   # drawdown -> sell 100%
WARMUP = SLOW
LATE_NO_BUY = EXPECTED_TOTAL - 12   # no new buys after this step
FALLBACK_CANDLE = 150            # if still flat by then, take a small trade


def parse_candle(obj):
    """Parse one wire-format line to (asset, t, open_btc, close_btc).

    Returns None when the line is not a candle for a traded asset.
    Prices arrive as decimal integer strings in pBTC; plain numbers
    (already BTC) are accepted too, for robustness.
    """
    if not isinstance(obj, dict):
        return None
    asset = obj.get("asset")
    if not isinstance(asset, str) or asset.upper() not in ASSETS:
        return None
    asset = asset.upper()
    t = obj.get("t")
    if type(t) is not int:
        return None

    def price(v):
        if isinstance(v, str) and v.isascii() and v.isdigit():
            return int(v) / PBTC
        if isinstance(v, (int, float)) and v > 0:
            return float(v)
        return None

    open_btc = price(obj.get("open"))
    close_btc = price(obj.get("close"))
    if open_btc is None or close_btc is None:
        return None
    return asset, t, open_btc, close_btc


def sma(values, n):
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def momentum(values, n):
    """Return over the last n steps, or None if not enough data."""
    if len(values) <= n:
        return None
    prev = values[-n - 1]
    if prev <= 0:
        return None
    return values[-1] / prev - 1.0


class Bot:
    def __init__(self):
        self.cash = START_BTC            # BTC
        self.holdings = {a: 0.0 for a in ASSETS}   # asset units
        self.held_asset = None           # at most one asset at a time
        self.closes = {a: [] for a in ASSETS}
        self.last_close = {}
        self.pending = {}                # asset -> {"action","pct","t","qty"}
        self.peak = START_BTC
        self.max_dd = 0.0
        self.step_t = None               # close-time ms of the current step
        self.step_index = -1             # step index, 0-based
        self.trades_filled = 0
        self.last_trade_step = -100
        self.last_exit_step = -100
        self.last_exit_asset = None
        self.entry_price = None

    def equity(self, prices):
        total = self.cash
        for a in ASSETS:
            if self.holdings[a] and a in prices:
                total += self.holdings[a] * prices[a]
        return total

    def settle_pending(self, asset, t, open_btc):
        """Settle the pending order for this asset at its next line's open.

        Fills only when this line is exactly one step after the
        deciding line; otherwise the asset had no candle at the next
        step and the order was rejected.
        """
        p = self.pending.pop(asset, None)
        if p is None:
            return
        if t != p["t"] + STEP_MS:
            return  # rejected: no candle at the next step
        prices = dict(self.last_close)
        prices[asset] = open_btc
        eq = self.equity(prices)
        if p["action"] == "buy":
            spend = min(self.cash, p["pct"] / 100.0 * eq)
            if spend <= 0:
                return
            units = spend * (1.0 - FEE) / open_btc
            if units <= 0:
                return
            self.cash -= spend
            self.holdings[asset] += units
            self.held_asset = asset
            self.trades_filled += 1
            if self.entry_price is None:
                self.entry_price = open_btc
        elif p["action"] == "sell":
            qty = p.get("qty", 0.0)
            if qty <= 0 or self.holdings[asset] <= 0:
                return
            qty = min(qty, self.holdings[asset])
            self.holdings[asset] -= qty
            self.cash += qty * open_btc * (1.0 - FEE)
            self.trades_filled += 1
            if self.holdings[asset] <= 1e-12:
                self.holdings[asset] = 0.0
                if self.held_asset == asset:
                    self.held_asset = None
                    self.entry_price = None

    def asset_score(self, a):
        """Combined momentum score for one asset, or None if warming up."""
        hist = self.closes[a]
        if len(hist) < SLOW + 1:
            return None
        fast = sma(hist, FAST)
        slow = sma(hist, SLOW)
        m6 = momentum(hist, MOM_FAST)
        m12 = momentum(hist, MOM_SLOW)
        if fast is None or slow is None or m6 is None or m12 is None:
            return None
        score = 0.6 * m12 + 0.4 * m6
        if fast > slow:
            score += 0.002
        else:
            score -= 0.004
        return score, fast, slow, m6, m12

    def decide(self, asset):
        """Return (action, pct) for this line's asset."""
        idx = self.step_index
        closes = dict(self.last_close)
        # --- risk state on latest closes ---
        eq = self.equity(closes)
        if eq > self.peak:
            self.peak = eq
        dd = (self.peak - eq) / self.peak if self.peak > 0 else 0.0
        if dd > self.max_dd:
            self.max_dd = dd
        invested = self.held_asset is not None and self.holdings.get(self.held_asset, 0.0) > 0
        invested_frac = 0.0
        if invested and eq > 0 and self.held_asset in closes:
            invested_frac = self.holdings[self.held_asset] * closes[self.held_asset] / eq

        # --- risk exits first (no cooldown applies), only on the
        # held asset's own lines: a decision is for this line's asset.
        if invested and asset == self.held_asset:
            if dd >= DD_FULL:
                return ("sell", 100)
            if dd >= DD_HALF:
                return ("sell", 50)
            info = self.asset_score(self.held_asset)
            if info is not None:
                _score, fast, slow, m6, _m12 = info
                # Trend has reversed under us: get out, in full.
                if fast < slow and m6 < -0.002:
                    return ("sell", 100)
                if m6 < -0.008:
                    return ("sell", 100)
                # No fade-halve: in choppy markets a small negative
                # 6-step momentum is noise, and halving on it then
                # re-buying is exactly how the 0.3% fee bleeds the
                # score away. Only a confirmed reversal (above) exits.
            # Already invested in this asset: add the second stage if
            # the trend is still strong and we are only partly invested.
            if invested_frac < 0.75:
                info = self.asset_score(asset)
                if info is not None and info[0] >= ADD_SCORE and idx < LATE_NO_BUY:
                    if idx - self.last_trade_step >= COOLDOWN:
                        return ("buy", 40)
            return ("hold", None)

        # Holding another asset: this line cannot sell it, and the
        # bot holds at most one asset, so it cannot buy this one either.
        if invested:
            return ("hold", None)

        # --- flat: judge only this line's asset ---
        if idx - self.last_trade_step < COOLDOWN:
            return ("hold", None)
        if idx < WARMUP:
            return ("hold", None)
        if idx >= LATE_NO_BUY:
            return ("hold", None)
        info = self.asset_score(asset)
        if info is None:
            return ("hold", None)
        score, fast, slow, m6, m12 = info
        # Trend must be visibly separated, not just a noisy
        # momentum print: fast average clearly above slow.
        if m6 <= 0 or m12 <= 0.005 or (fast - slow) / slow < 0.003:
            return ("hold", None)
        # Do not re-buy an asset we just exited unless the
        # signal is now very strong.
        if (asset == self.last_exit_asset
                and idx - self.last_exit_step < REENTRY_BLOCK
                and score < 0.025):
            return ("hold", None)
        if score >= ENTRY_SCORE:
            return ("buy", 60)
        # Fallback so we are never a hold-only entry: by step 150,
        # take a small position in the best asset if it is at least
        # flat-to-up and above its slow average.
        if idx >= FALLBACK_CANDLE and score > 0.0 and fast > slow:
            return ("buy", 20)
        return ("hold", None)

    def step(self, obj):
        parsed = parse_candle(obj)
        if parsed is None:
            return {"action": "hold"}
        asset, t, open_btc, close_btc = parsed
        # Advance the step index when a new step's first line arrives.
        if self.step_t is None or t > self.step_t:
            self.step_t = t
            self.step_index += 1
        self.closes[asset].append(close_btc)
        self.last_close[asset] = close_btc
        # Settle this asset's pending order at this line's open.
        self.settle_pending(asset, t, open_btc)
        action, pct = self.decide(asset)
        if action in ("buy", "sell"):
            pending = {"action": action, "pct": pct, "t": t}
            if action == "sell":
                # Sell qty is fixed at decision time: pct% of total
                # holdings valued at the latest close, capped at the
                # position held — per the rules.
                eq = self.equity(dict(self.last_close))
                qty = (pct / 100.0 * eq) / close_btc if close_btc > 0 else 0.0
                pending["qty"] = min(qty, self.holdings.get(asset, 0.0))
                self.last_exit_step = self.step_index
                self.last_exit_asset = asset
            self.pending[asset] = pending
            self.last_trade_step = self.step_index
            return {"action": action, "pct": int(pct)}
        return {"action": "hold"}


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            # Answer even a blank line with a hold, so the decision
            # count always matches the input line count.
            out.write('{"action":"hold"}\n')
            out.flush()
            continue
        try:
            obj = json.loads(line)
        except Exception:
            out.write('{"action":"hold"}\n')
            out.flush()
            continue
        decision = bot.step(obj)
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
