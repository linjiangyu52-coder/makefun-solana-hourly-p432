#!/usr/bin/env python3
"""Washout Harvest: a deterministic hourly Solana bars strategy.

Replaying the dev window taught two lessons. First, hourly momentum
rotation whipsaws: the ranking flips faster than a 12-24h signal can
follow, so the bot kept selling strength and buying it back higher.
Second, the profitable hours were the bounces after sharp washouts.
So this strategy mostly sits in cash and only buys a symbol that has
fallen hard over the last 6 or 24 hours *and* has just printed an
up hour -- the fall says the price is washed out, the up hour says
somebody is already buying it. Each position is sized at a fixed
slice of equity, capped at three at once, and leaves on a modest
take-profit, a wider stop, or a 24-hour time stop, whichever comes
first; in a falling tape that keeps most of the account in cash,
which is what beats the buy-and-hold baseline, and in a rising tape
the pullbacks still offer entries.

One guardrail shapes the rest: an entry needs at least eight trades.
If the washouts are not coming fast enough to clear that bar, a
smaller "patience" position buys the most washed-out symbol anyway
once it stops falling, on the same exit rules. No clock, no network,
no randomness -- only the bars the harness sends -- so the two
graded runs produce byte-identical action logs.
"""

import json
import sys

# --- tunables -------------------------------------------------------------
DIP_SIZE = 0.18              # equity slice per washout entry
PATIENCE_SIZE = 0.10         # smaller slice for the fallback entry
MAX_POSITIONS = 3
DIP_6H = -0.024              # washed out: down 2.4% in 6 hours, or ...
DIP_24H = -0.048             # ... down 4.8% in 24 hours
TAKE_PROFIT = 0.025          # leave with +2.5% ...
STOP_LOSS = -0.06            # ... or cut at -6% ...
TIME_STOP = 24               # ... or after a day, whichever is first
SLIPPAGE_BPS = 150           # generous bound; pool impact here is ~1bp
MIN_HISTORY = 7              # bars needed before the first entry


class Bot:
    def __init__(self, hello):
        self.hello = hello
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.meta = {s["symbol"]: s for s in hello["symbols"]}
        self.quote_scale = hello["capital"]["quote_scale"]
        self.min_notional = int(hello["fees"]["min_notional_quote_units"])
        self.closes = {s: [] for s in self.symbols}
        self.cash = int(hello["capital"]["quote_units"])
        self.equity = self.cash
        self.positions = {}          # symbol -> (qty, cost_quote_units)
        self.entry_bar = {}          # symbol -> seq when we decided to buy
        self.entries = 0             # buys decided so far (trade-count pace)
        self.counter = 0

    # -- bookkeeping -------------------------------------------------------
    def apply(self, batch):
        for bar in batch["bars"]:
            self.closes[bar["symbol"]].append(int(bar["c"]))
        account = batch["account"]
        self.cash = int(account["cash_quote_units"])
        self.equity = int(account["equity_quote_units"])
        self.positions = {
            p["symbol"]: (int(p["qty"]), int(p["cost_quote_units"]))
            for p in account["positions"]
        }

    def value(self, symbol):
        qty, _cost = self.positions.get(symbol, (0, 0))
        hist = self.closes[symbol]
        if qty == 0 or not hist:
            return 0
        meta = self.meta[symbol]
        return (qty * hist[-1] * 10 ** self.quote_scale
                // 10 ** (meta["qty_scale"] + meta["price_scale"]))

    def ret(self, symbol, hours):
        hist = self.closes[symbol]
        if len(hist) < 2:
            return 0.0
        back = hist[-1 - hours] if len(hist) > hours else hist[0]
        return hist[-1] / back - 1.0 if back else 0.0

    # -- orders ------------------------------------------------------------
    def next_id(self):
        self.counter += 1
        return "o%d" % self.counter

    def buy(self, symbol, notional):
        return {"side": "buy", "client_id": self.next_id(), "symbol": symbol,
                "notional_quote_units": str(int(notional)),
                "max_slippage_bps": SLIPPAGE_BPS}

    def sell_all(self, symbol, qty):
        return {"side": "sell", "client_id": self.next_id(), "symbol": symbol,
                "qty": str(int(qty)), "max_slippage_bps": SLIPPAGE_BPS}

    def exits(self, seq):
        orders, leaving = [], set()
        for symbol, (qty, cost) in sorted(self.positions.items()):
            if qty <= 0 or cost <= 0:
                continue
            pnl = self.value(symbol) / cost - 1.0
            held = seq - self.entry_bar.get(symbol, seq)
            if pnl >= TAKE_PROFIT or pnl <= STOP_LOSS or held >= TIME_STOP:
                orders.append(self.sell_all(symbol, qty))
                leaving.add(symbol)
                self.entry_bar.pop(symbol, None)
        return orders, leaving

    def washouts(self, held):
        """Symbols down hard and just turning up, deepest fall first."""
        found = []
        for symbol in self.symbols:
            if symbol in held or len(self.closes[symbol]) < MIN_HISTORY:
                continue
            washed = (self.ret(symbol, 6) <= DIP_6H
                      or self.ret(symbol, 24) <= DIP_24H)
            if washed and self.ret(symbol, 1) > 0:
                found.append((self.ret(symbol, 6), symbol))
        return [symbol for _fall, symbol in sorted(found)]

    def patience_pick(self, held):
        """Most washed-out symbol that has stopped falling, or None."""
        candidates = [s for s in self.symbols
                      if s not in held
                      and len(self.closes[s]) >= MIN_HISTORY
                      and self.ret(s, 24) < 0
                      and self.ret(s, 1) > 0]
        if not candidates:
            return None
        return min(candidates, key=lambda s: self.ret(s, 24))

    def entries_for(self, seq, held):
        orders = []
        cash_left = int(self.cash * 0.98)
        room = MAX_POSITIONS - len(held)
        for symbol in self.washouts(held):
            if room <= 0:
                break
            spend = min(int(self.equity * DIP_SIZE), cash_left)
            if spend > self.min_notional:
                orders.append(self.buy(symbol, spend))
                cash_left -= spend
                held.add(symbol)
                room -= 1
                self.entry_bar[symbol] = seq
                self.entries += 1
        # Trade-count pace: eight trades over a 72-hour window means a
        # buy roughly every 14 hours (each buy later pairs with a sell,
        # with margin for a position still open at the flatten).
        # Behind pace with room to spare, take the patience entry.
        if room > 0 and self.entries * 14 <= seq and seq >= 14:
            symbol = self.patience_pick(held)
            if symbol is not None:
                spend = min(int(self.equity * PATIENCE_SIZE), cash_left)
                if spend > self.min_notional:
                    orders.append(self.buy(symbol, spend))
                    self.entry_bar[symbol] = seq
                    self.entries += 1
        return orders

    def on_batch(self, batch):
        self.apply(batch)
        seq = batch["seq"]
        if self.hello.get("warmup_bars", 0) and seq < self.hello["warmup_bars"]:
            return []
        orders, leaving = self.exits(seq)
        held = set(self.positions) - leaving
        orders.extend(self.entries_for(seq, held))
        return orders[: self.hello["caps"]["max_orders_per_bar"]]


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch" and bot is not None:
            reply = {"type": "reply", "seq": msg["seq"],
                     "orders": bot.on_batch(msg)}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
