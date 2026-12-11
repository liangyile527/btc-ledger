#!/usr/bin/env python3
"""
BTC Ledger bot — make.fun bounty entrypoint.
"BTC Ledger: Trade 3 Assets, Keep the Most BTC"
https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4

The grader runs the repository's root entrypoint (python3.13: main.py),
so this file is the required entrypoint. The bot itself lives in
bot.py (same directory); this wrapper only makes it importable no
matter which working directory the grader starts from, then runs it.

Protocol: one JSON candle per stdin line, exactly one JSON decision
per line on stdout: {"action":"hold"} | {"action":"buy","pct":N} |
{"action":"sell","pct":N}. See bot.py / STRATEGY.md for the strategy.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot import main

if __name__ == "__main__":
    main()
