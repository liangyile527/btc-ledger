# BTC Ledger — Build Log

Human-readable record of how this entry was built. This log is kept
alongside the code for Leo to review; it is **not** the official
transcript bundle the bounty requires at submission time — that
bundle must be made with the make.fun kit CLI
(`node cli/makefun.mjs bundle`) from the agent session that built
the entry, and is still to be produced before submitting.

- Bounty: BTC Ledger: Trade 3 Assets, Keep the Most BTC
  https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4
- Prize $50 (1st $30, 2nd $14, 3rd $6), entries close 2026-12-11 12:00 UTC
- Account: liangyile527@gmail.com, no prior make.fun submissions
- Built: 2026-12-09 ~01:06–01:30 CST, locally only
- NOT submitted, NO wallet connected, NO payment or stake made

## 1. Rules gathered (2026-12-09 01:06 CST)

- Bounty page: $50 reward, ends Fri Dec 11 2026 12:00 UTC, escrow
  $50 USDC on Solana, funded 2026-12-04. Bot starts with 1.0 BTC
  paper money, trades crypto against BTC on 15-min candles, 0.3% fee.
- Requirements API (`GET /api/competitions/<slug>/requirements`):
  harness `btc-ledger/v1`; deliverables are a public GitHub repo URL,
  a full 40-char commit SHA, and a transcript bundle (required);
  README must carry the three live make.fun badges; entry fee none;
  deadlines entries_close 2026-12-11T12:00:00Z, final window
  2026-12-11T12:00Z–2026-12-14T12:00Z, result due 2027-01-05.
- Finals protocol (from the task brief, verified against the bounty
  page): 288 15-min candles 2026-12-11T12:15Z–2026-12-14T12:00Z,
  assets ETH/SOL/RAY priced in BTC, start 1 BTC = 1e12 pBTC,
  fee 0.3%/trade, one JSON candle in per stdin line, exactly one
  decision out per line (`hold` / `buy pct` / `sell pct`, pct int
  20–100 of total position), trades execute at next candle open
  minus fee, last order does not execute, holdings force-sold at
  latest close minus fee, score = final BTC × (1 − max drawdown),
  ≥1 filled trade required, run twice with identical decisions,
  exit within 5 s of input ending.

## 2. Starter kit — fetched 2026-12-11, after the first build

The bounty page text readable on 2026-12-09 did not expose a kit
download link, and the requirements text did not list one either,
so the first build used no kit files and was built clean from the
protocol in the brief. On 2026-12-11 the kit was fetched from
`https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/kit`
(the download pattern is `<origin>/c/<slug>/kit`) into
`~/workspace/goals/make-fun/kit-btc-ledger/`, and the entry was
graded and fixed against it — see §7. The bot was built clean
from the protocol above, with a local backtester
(`backtest.py`) mimicking the scorer.

## 3. Implementation

Files written, all in `~/workspace/goals/make-fun/btc-ledger/`:

- `bot.py` — the entry. Python 3 stdlib only, no network, no
  randomness, no wall clock. Defensive candle parser (dict-of-assets,
  flat, single-asset `symbol` shapes). Holds at most one asset;
  buy = strongest-momentum asset, sell = asset held. Internal
  fill simulation (pending order executes at next open −0.3%)
  drives equity / peak / drawdown tracking.
- `main.py` — the grader entrypoint (added 2026-12-09 after checking
  the requirements API, which requires `main.ts or main.py` at the
  repo root: the entry had only `bot.py` and would have failed
  submission). Thin wrapper: adds its own directory to `sys.path`
  and runs `bot.main()`. Verified byte-identical output to
  `bot.py` on the 288-line test scenarios, including when run
  from a different working directory.
- `backtest.py` — synthetic-data generator (6 seeded scenarios),
  independent scorer (fee, next-open execution, force-sell,
  score = final × (1 − max DD)), bot run twice per scenario with
  a byte-identical determinism check, protocol validation
  (1 decision/line, pct int 20–100).
- `STRATEGY.md` — full strategy, risk controls, tuning history,
  caveats.
- `README.md` — repo README with the three make.fun badges
  (owner/repo placeholders `{owner}`/`{repo}` and referral code
  still to be filled when the GitHub repo is created).
- `LICENSE` — MIT, with SPDX identifier line.
- `test_data/*.jsonl` — generated synthetic candles (seeded).
- `backtest_results.json` — machine-readable results of the final run.
- `results.md` — the results table in readable form.
- This file.

## 4. Tuning iterations (all on the same 6 synthetic scenarios)

- v1: entry score 0.008, cooldown 3, fade-halve exits.
  trend_up 1.250, crash 1.164, sideways 0.782, downtrend 0.896,
  rotation 1.334, volatile_bull 0.700. Churn: 86–118 trades in
  sideways/volatile markets — fee bleed.
- v2: entry 0.015, cooldown 8, DD 2%/4%, re-entry block 12,
  fade-halve removed, trend-separation filter added.
  trend_up 1.274, crash 1.209, sideways 0.921, downtrend 0.949,
  rotation 1.264, volatile_bull 0.972. Average 1.098.
- v3 (tried, reverted): entry 0.020, m12 > 0.010, separation 0.005.
  Sideways improved to 0.945 but crash collapsed to 0.907 —
  delayed re-entry after the crash. Reverted.
- v4 (tried, reverted): cooldown 12. Crash collapsed to 0.527,
  max DD 28.8%. Reverted to cooldown 8.
- Final = v2. See `results.md` for the final table.

## 5. Edge-case tests (2026-12-09, all passed)

- Empty stdin: exit 0, no output.
- Malformed line + flat-shape + single-asset `symbol` candles:
  one `hold` decision per non-empty line, exit 0.
- 288 lines: exactly 288 decisions, 0.06 s total (limit is 5 s
  after input ends).
- Determinism: two runs byte-identical on all six scenarios.

## 6. Still missing for submission (do NOT submit until Leo confirms)

1. Public GitHub repo with this code, created after the bounty
   opened (2026-12-04 15:19:54 UTC); README owner/repo
   placeholders and referral code filled in.
2. ~~Run through the official kit harness~~ — DONE, see §7.
   Transcript bundle via the kit CLI from the session that built
   the entry (this log alone does not satisfy the bundle check).
3. A Solana wallet on Leo's make.fun account to sign the entry
   and receive any prize — none connected during this build.
4. Leo's confirmation, then submit before 2026-12-11 12:00 UTC.

## 7. Official kit validation — 2026-12-11 (this run)

Kit downloaded from `https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/kit`
into `~/workspace/goals/make-fun/kit-btc-ledger/` (bundle sha256
d3525b2986bd29bb40bce761c40487b949ef3bfe81ff849540a732c3754eeb7f).
Graded with `node cli/makefun.mjs grade-local --kit . --bot
<repo> --worktree --driver process` (no Docker on this VM; a
`python3.13` shim to the installed Python 3.12.3 was put on PATH
at `~/bin/python3.13` so the process driver could run).

### 7a. The pre-fix entry FAILED the official harness

`grade-local` on the practice window (2026-12-01T00:15Z to
2026-12-04T00:00Z, 288 steps, 864 lines, real recorded candles):
score 1,000,000,000,000 pBTC, final 1.0 BTC, worst drawdown 0,
**0 trades**, bar NOT met (no filled trade ranks below every
traded entry and takes no prize). The bot answered hold to all
864 lines. Root cause: the real protocol sends one line per
asset per step (`{"asset":"ETH","t":...,"open":"<pBTC>",
"close":"<pBTC>",...}` with prices as integer strings in pBTC),
and each decision applies to that line's asset only. The Dec 9
bot expected one combined line per step with float prices, so
its parser rejected every real line. The 1.098 BTC backtest
average from Dec 9 was computed on that wrong wire format and
is void.

### 7b. The fix (bot.py rewritten, backtest.py rewritten)

- Parse pBTC integer strings (`/1e12` to BTC) and the `asset`
  field; one decision per line for that line's asset.
- All counts in steps, not lines: step index advances when a
  new step's first line arrives (`t` changes); warmup 24 steps,
  cooldown 8 steps, re-entry block 12 steps, no buys after step
  276, fallback at step 150.
- Pending orders settle at the same asset's next line's open,
  only when that line is exactly one step later; otherwise the
  order was rejected (no candle at the next step) and is dropped.
- No switching: while holding one asset, other assets' lines are
  answered hold — a line can only trade its own asset.
- Sell quantities are fixed at decision time from E and the
  latest close, capped at the position held, per the rules.
- `main.py` unchanged (still the thin wrapper calling
  `bot.main()`).

### 7c. Post-fix official grade (practice window)

- score **986,720,491,212 pBTC** (0.9867 BTC), final
  1,012,903,813,951 pBTC (1.0129 BTC), worst drawdown 25,849
  millionths (2.58%), **20 trades** (ETH 3, SOL 2, RAY 15),
  1 of 864 decisions rejected, fees 23,852,771,572 pBTC.
- bar **met** (trades ok). L1 regrade reproduced byte for byte
  (deterministic). Eligible: ranked yes, prize no — prize no
  only because no transcripts were supplied to the local grade
  (the transcript gate runs at submission).
- House momentum baseline on the same window: score
  620,892,344,722 pBTC (final 0.7880, DD 21.20%, 440 trades,
  fees 0.232 BTC). Hold-only would be 1.0000 with 0 trades.
- Parameter variants tried on the practice window and rejected
  (both scored worse, current Dec 9 parameters kept): stricter
  entries + 12-step cooldown → 968,727,056,730 pBTC; looser
  drawdown exits (3%/6%) → 978,354,272,809 pBTC.
- New wire-format synthetic backtest (`backtest.py`): average
  1.066 BTC across the six scenarios (trend_up 1.300, crash
  0.936, sideways 0.883, downtrend 0.949, rotation 1.442,
  volatile_bull 0.889); deterministic on all six. See
  `results.md` and `backtest_results.json`.

### 7d. Transcript bundle — dry-run works, two steps left

`node cli/makefun.mjs bundle --repo <btc-ledger> --dry-run`
after `git init` in the entry dir (no commit yet): found **20
Muse app sessions**, including the Dec 9 build session
`eb43db47-8fc5-4dd2-b540-0139c2dbc2ba` and this fix session
`eb34330b-74ba-4985-9b85-aaf6d17aa9ce`. System prompt uploaded,
instruction files collected. Still to do at submission time:
- `--muse-usage <file>`: the dry-run reports **0 usage rows
  attached** — the bundle is rejected without them. Copy the
  rows out of muse.db with the SELECT in `bundle --help`
  (agent_message_token_usage joined to agents, by the agent_ids
  from the first line of each bundled session file), after the
  turns that wrote the code have ended (usage rows are written
  only when a turn ends).
- `--mcp none` (or the servers used, if any): the run record
  lists mcp_servers as missing.
- The run record's prompt was picked from the wrong session
  (a Chaoxing prompt, "把任务点完成"); pass the correct opening
  prompt with `--prompt-file` (Leo's Dec 9 make.fun instruction
  from session eb43db47).
- The entry dir is a git repo now (`git init`, nothing committed
  yet — the first commit must be the kit's drand anchor, made
  with `node <kit>/cli/makefun.mjs init --license MIT --keypair
  <Leo's wallet keypair>` once the GitHub repo and wallet exist).
