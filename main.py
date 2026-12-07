#!/usr/bin/env python3
"""
BTC Ledger keeper bot - make.fun bounty "BTC Ledger: Trade 3 Assets,
Keep the Most BTC" (harness btc-ledger/v1).

Paper trading only. The bot starts with 1.0 BTC of paper money and answers
each candle line it is handed with one decision: buy, sell or hold, with a
position size in pct. Every trade pays a 0.3% fee in the harness.

Scoring (per the bounty brief) rewards the BTC the bot finishes with and
how shallow its worst drawdown stays, so this bot is built capital-first:

  * Doing nothing scores the full 1.0 BTC with zero drawdown, so a trade
    has to earn its fees (0.3% each side) and its drawdown risk.
  * It only buys confirmed uptrends (EMA12 above EMA48 on 15-minute
    candles) with real momentum behind them, and skips chaotic symbols.
  * Position size is the small end of the allowed range (25 pct of total
    holdings per position, at most 3 positions open at once), so even a
    bad altcoin move can only dent the BTC stack, never sink it.
  * Every position carries a hard 3% stop-loss and a trailing stop, and a
    portfolio drawdown guard stops new entries while the stack is hurting.

Standard library only. No network, no wall clock, no randomness: the same
candle stream always produces the same action log (the harness grades two
runs for determinism).

Line protocol (agent-fun/btc-ledger/v1): the harness hands the bot one
JSON candle line per candle on stdin and reads exactly one decision line
back before sending the next. There is no greeting and nothing after the
last line. Input parsing is deliberately defensive (JSON objects with
common key spellings, CSV rows, or "SYMBOL price" text all parse), but
every answer is exactly one of the three protocol shapes - any extra key
makes the harness count the answer as a rejected non-decision:
    {"action":"buy","pct":25}
    {"action":"sell","pct":100}
    {"action":"hold"}
"""

import json
import math
import sys
from collections import deque

# ---------------------------------------------------------------- strategy

FEE = 0.003               # 0.3% per trade, charged by the harness
BUY_PCT = 25              # pct of total holdings per new position
MAX_POSITIONS = 3         # "Trade 3 Assets": never hold more than 3
WARMUP = 60               # candles per symbol before any entry
EMA_FAST = 12             # 3 hours of 15-minute candles
EMA_SLOW = 48             # 12 hours
MOM_LOOKBACK = 16         # 4 hours
MOM_MIN = 0.02            # need +2% over 4h (fees alone eat 0.6%; a
                          # weaker move did not survive the fee + noise
                          # in local simulation, a stronger one did)
VOL_LOOKBACK = 32
VOL_MAX = 0.011           # skip symbols moving more than ~1.1% per candle
STOP_LOSS = 0.03          # hard exit 3% under entry
TRAIL = 0.025             # trailing exit 2.5% under the position's peak
MAX_HOLD = 192            # 48 hours, then close whatever is left
COOLDOWN = 32             # candles sat out per symbol after a stop-loss
DD_GUARD_STOP = 0.04      # stop opening positions at 4% portfolio drawdown
DD_GUARD_RESUME = 0.02    # resume below 2%


class SymbolState:
    __slots__ = ("closes", "ema_fast", "ema_slow", "position",
                 "cooldown_until", "seen")

    def __init__(self):
        self.closes = deque(maxlen=256)
        self.ema_fast = None
        self.ema_slow = None
        self.position = None      # {"entry": float, "peak": float, "age": int}
        self.cooldown_until = -1
        self.seen = 0


class Bot:
    def __init__(self):
        self.symbols = {}
        self.tick = 0
        self.equity_peak = 1.0
        self.guard_on = False
        # The bot's own paper ledger, mirrored from its decisions at each
        # candle's close (the harness fills at the prices it hands us).
        # It exists so the drawdown guard can watch estimated equity.
        self.cash = 1.0
        self.holdings = {}        # symbol -> asset units held
        self.last_price = {}      # symbol -> latest close seen

    def _equity(self):
        total = self.cash
        for symbol, qty in self.holdings.items():
            price = self.last_price.get(symbol)
            if price:
                total += qty * price
        return total

    def _settle_buy(self, symbol, close):
        spend = self._equity() * BUY_PCT / 100.0
        spend = min(spend, self.cash)
        if spend <= 0 or close <= 0:
            return False
        self.cash -= spend
        self.holdings[symbol] = (self.holdings.get(symbol, 0.0)
                                 + spend * (1.0 - FEE) / close)
        return True

    def _settle_sell(self, symbol, close):
        qty = self.holdings.get(symbol, 0.0)
        if qty > 0 and close > 0:
            self.cash += qty * close * (1.0 - FEE)
            self.holdings[symbol] = 0.0

    # -- indicator helpers -------------------------------------------------

    @staticmethod
    def _ema(prev, price, span):
        if prev is None:
            return price
        k = 2.0 / (span + 1.0)
        return price * k + prev * (1.0 - k)

    @staticmethod
    def _volatility(closes):
        if len(closes) < VOL_LOOKBACK + 1:
            return None
        window = list(closes)[-(VOL_LOOKBACK + 1):]
        rets = [math.log(window[i] / window[i - 1])
                for i in range(1, len(window)) if window[i - 1] > 0]
        if len(rets) < 8:
            return None
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / len(rets)
        return math.sqrt(var)

    # -- the decision itself ------------------------------------------------

    def on_candle(self, symbol, close):
        """Feed one candle close for a symbol; return (action, pct)."""
        if close is None or close <= 0:
            return "hold", 0
        st = self.symbols.get(symbol)
        if st is None:
            st = self.symbols[symbol] = SymbolState()
        st.seen += 1
        self.tick += 1
        self.last_price[symbol] = close
        st.closes.append(close)
        st.ema_fast = self._ema(st.ema_fast, close, EMA_FAST)
        st.ema_slow = self._ema(st.ema_slow, close, EMA_SLOW)

        pos = st.position
        if pos is not None:
            pos["age"] += 1
            if close > pos["peak"]:
                pos["peak"] = close
            if self._should_exit(st, close):
                st.position = None
                self._settle_sell(symbol, close)
                self.note_equity(self._equity())
                return "sell", 100
            self.note_equity(self._equity())
            return "hold", 0

        decision = ("hold", 0)
        if st.seen < WARMUP or st.seen <= st.cooldown_until:
            pass
        elif self.guard_on:
            pass
        elif sum(1 for s in self.symbols.values()
                 if s.position is not None) >= MAX_POSITIONS:
            pass
        elif self._should_enter(st, close):
            if self._settle_buy(symbol, close):
                st.position = {"entry": close, "peak": close, "age": 0}
                decision = ("buy", BUY_PCT)
        self.note_equity(self._equity())
        return decision

    def _should_enter(self, st, close):
        if st.ema_fast is None or st.ema_slow is None:
            return False
        if st.ema_fast <= st.ema_slow:
            return False                      # no confirmed uptrend
        if len(st.closes) <= MOM_LOOKBACK:
            return False
        past = st.closes[-MOM_LOOKBACK - 1]
        if past <= 0 or close / past - 1.0 < MOM_MIN:
            return False                      # move too small to beat fees
        vol = self._volatility(st.closes)
        if vol is None or vol > VOL_MAX:
            return False                      # too chaotic to risk the stack
        return True

    def _should_exit(self, st, close):
        pos = st.position
        if close <= pos["entry"] * (1.0 - STOP_LOSS):
            st.cooldown_until = st.seen + COOLDOWN
            return True                       # stop-loss: protect the stack
        if close <= pos["peak"] * (1.0 - TRAIL) and pos["peak"] > pos["entry"]:
            return True                       # trailing stop locks a gain
        if (st.ema_fast is not None and st.ema_slow is not None
                and st.ema_fast < st.ema_slow):
            return True                       # trend flipped down
        if pos["age"] >= MAX_HOLD:
            return True                       # never ride a position forever
        return False

    def note_equity(self, equity):
        """Drawdown guard: fed after every candle with the bot's own
        mark-to-market equity estimate from its mirrored paper ledger.
        While drawdown from the equity peak is deep, no new positions
        open; positions already open keep their own stops."""
        if equity > self.equity_peak:
            self.equity_peak = equity
        if self.equity_peak > 0:
            dd = 1.0 - equity / self.equity_peak
            if dd >= DD_GUARD_STOP:
                self.guard_on = True
            elif dd <= DD_GUARD_RESUME:
                self.guard_on = False


# -------------------------------------------------------------------- I/O

def _num(value):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out and out not in (float("inf"), float("-inf")) \
        else None


def parse_candle(line):
    """Best-effort candle extraction from one input line.

    Returns (symbol, close) or (None, None). Accepts a JSON object with
    common key spellings (possibly nested under "candle"), a CSV row
    "SYMBOL,ts,open,high,low,close[,volume]", or "SYMBOL price" text.
    """
    text = line.strip()
    if not text:
        return None, None
    if text.startswith("{"):
        try:
            obj = json.loads(text)
        except ValueError:
            return None, None
        if isinstance(obj, dict):
            inner = obj.get("candle") or obj.get("data") or obj
            if isinstance(inner, dict):
                symbol = (inner.get("symbol") or inner.get("asset")
                          or inner.get("pair") or inner.get("market")
                          or obj.get("symbol") or obj.get("asset"))
                close = None
                for key in ("close", "c", "price", "close_price", "last"):
                    close = _num(inner.get(key))
                    if close is not None:
                        break
                if close is None and isinstance(inner.get("ohlc"), list) \
                        and len(inner["ohlc"]) >= 5:
                    close = _num(inner["ohlc"][4])
                if symbol:
                    return str(symbol).upper(), close
        return None, None
    parts = text.replace(";", ",").split(",")
    if len(parts) >= 6:                       # CSV OHLCV
        return parts[0].strip().upper(), _num(parts[5])
    words = text.split()
    if len(words) >= 2:                       # "SYMBOL price"
        return words[0].upper(), _num(words[-1])
    return None, None


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        # The protocol is lockstep: every line in gets exactly one line
        # out, in one of the three exact shapes. Anything else (an extra
        # key, a greeting, a skipped blank line) is a rejected
        # non-decision or a desync, so unparseable lines answer hold.
        symbol, close = parse_candle(line)
        if symbol is None:
            out.write('{"action":"hold"}\n')
            out.flush()
            continue
        action, pct = bot.on_candle(symbol, close)
        if action == "buy" or action == "sell":
            out.write(json.dumps({"action": action, "pct": pct},
                                 separators=(",", ":")) + "\n")
        else:
            out.write('{"action":"hold"}\n')
        out.flush()


if __name__ == "__main__":
    main()
