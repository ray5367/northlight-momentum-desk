#!/usr/bin/env python3
"""Northlight Momentum Desk — steady crypto momentum bot for predicted.gg.

Strategy, sized for MPPM(gamma=10) where variance is punished hard:
- Universe: BTC-USD, ETH-USD, SOL-USD (crypto only).
- Signal: blended 4h/12h/24h return from hourly candles.
- Only assets with a positive blended score get capital, weighted by score.
- Total exposure is a small slice of paper equity; orders are sliced so a
  single order stays under the venue's one-minute volume cap.
- Every race order is tagged mf1.<commit8>.<n> with a persistent counter.
- Mechanical exits: take-profit, stop-loss, momentum flip, deadline flat.

The sandbox entrypoint is main.py; this file runs on the entrant's machine
with CT_API_KEY and RACE_COMMIT8 in the environment. No secrets in repo.
"""
import base64
import hashlib
import json
import os
import sys
import time
import urllib.request

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
TARGET_EXPOSURE = 8400.0
SLICE_USD = 300.0
MAX_ASSET_SHARE = 0.55
# Fee drag is 0.2% round trip; demand a small positive edge before entry.
MIN_SCORE = 0.0005
TAKE_PROFIT = 110.0
STOP_LOSS = -85.0
FLIP_SCORE = -0.0020
DEADLINE_EPOCH = 1798027200  # 2026-12-23T12:00:00Z
DEADLINE_GUARD_SEC = 75 * 60


def bind_nonce(slug, account_id, agent_id):
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def blended_score(closes):
    """closes: hourly closes oldest..newest, at least 25 points."""
    def ret(hours):
        return closes[-1] / closes[-1 - hours] - 1.0
    return 0.5 * ret(4) + 0.3 * ret(12) + 0.2 * ret(24)


def allocation(scores, target=TARGET_EXPOSURE):
    positive = {s: v for s, v in scores.items() if v > MIN_SCORE}
    if not positive:
        return {}
    total = sum(positive.values())
    alloc = {s: target * v / total for s, v in positive.items()}
    cap = target * MAX_ASSET_SHARE
    over = {s: a - cap for s, a in alloc.items() if a > cap}
    if over and len(alloc) > 1:
        excess = sum(over.values())
        for s in over:
            alloc[s] = cap
        room = {s: cap - a for s, a in alloc.items() if a < cap}
        room_total = sum(room.values())
        if room_total > 0:
            for s, r in room.items():
                alloc[s] += excess * r / room_total
    return alloc


def slices(amount, slice_usd=SLICE_USD):
    out = []
    left = amount
    while left > 1.0:
        take = min(slice_usd, left)
        out.append(round(take, 2))
        left -= take
    return out


def exit_reason(unrealized, book_score, now=None):
    now = time.time() if now is None else now
    if DEADLINE_EPOCH - now <= DEADLINE_GUARD_SEC:
        return "deadline"
    if unrealized >= TAKE_PROFIT:
        return "take_profit"
    if unrealized <= STOP_LOSS:
        return "stop_loss"
    if book_score is not None and book_score < FLIP_SCORE:
        return "momentum_flip"
    return None


def fetch_closes(symbol):
    # Coinbase Exchange hourly candles: [time, low, high, open, close, vol],
    # newest first. Binance klines answer 451 from this network, so the
    # signal source is Coinbase spot, which tracks the venue's quotes.
    url = (f"https://api.exchange.coinbase.com/products/{symbol}/candles"
           "?granularity=3600")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        rows = json.load(resp)
    rows = sorted(rows, key=lambda r: r[0])
    return [float(r[4]) for r in rows[-25:]]


def fetch_prices():
    prices = {}
    for symbol in SYMBOLS:
        closes = fetch_closes(symbol)
        prices[symbol] = closes[-1]
    return prices


def signal():
    scores, prices = {}, {}
    for symbol in SYMBOLS:
        closes = fetch_closes(symbol)
        scores[symbol] = blended_score(closes)
        prices[symbol] = closes[-1]
    return scores, prices


class Venue:
    def __init__(self, key):
        self.key = key

    def call(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            API + path, data=data, method=method,
            headers={"Authorization": "Bearer " + self.key,
                     "Content-Type": "application/json",
                     "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)

    def account(self):
        return self.call("GET", "/v1/account")

    def positions(self):
        return self.call("GET", "/v1/positions")

    def order(self, client_id, symbol, side, qty, order_type="market",
              limit_price=None):
        payload = {"client_order_id": client_id, "symbol": symbol,
                   "asset_class": "crypto", "side": side,
                   "qty": f"{qty:.8f}".rstrip("0").rstrip("."),
                   "type": order_type, "time_in_force": "gtc"}
        if limit_price is not None:
            payload["limit_price"] = str(limit_price)
        return self.call("POST", "/v1/orders", payload)


def load_state(path):
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return {"next_tag": 1, "stopped": False}


def save_state(path, state):
    with open(path, "w") as fh:
        json.dump(state, fh, indent=2)


def position_rows(raw):
    rows = raw.get("positions", raw) if isinstance(raw, dict) else raw
    return [r for r in rows if float(r.get("qty", 0)) != 0]


def enter(venue, commit8, state, state_path):
    scores, prices = signal()
    alloc = allocation(scores)
    placed = []
    for symbol, amount in alloc.items():
        for chunk in slices(amount):
            qty = chunk / prices[symbol]
            tag = f"mf1.{commit8}.{state['next_tag']}"
            state["next_tag"] += 1
            save_state(state_path, state)
            placed.append(venue.order(tag, symbol, "buy", qty))
    return {"scores": scores, "allocation": alloc, "orders": len(placed)}


def close_all(venue, commit8, state, state_path):
    placed = []
    for row in position_rows(venue.positions()):
        qty = abs(float(row["qty"]))
        side = "sell" if float(row["qty"]) > 0 else "buy"
        tag = f"mf1.{commit8}.{state['next_tag']}"
        state["next_tag"] += 1
        save_state(state_path, state)
        placed.append(venue.order(tag, row["symbol"], side, qty))
    return placed


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "signal"
    if cmd == "signal":
        scores, prices = signal()
        print(json.dumps({"scores": scores, "prices": prices,
                          "allocation": allocation(scores)}, indent=2))
        return 0
    key = os.environ["CT_API_KEY"]
    commit8 = os.environ["RACE_COMMIT8"]
    state_path = os.environ.get("BOT_STATE", "../race01f-bot-state.json")
    state = load_state(state_path)
    venue = Venue(key)
    if cmd == "status":
        print(json.dumps({"account": venue.account(),
                          "positions": venue.positions()}, indent=2)[:4000])
    elif cmd == "enter":
        print(json.dumps(enter(venue, commit8, state, state_path), indent=2))
    elif cmd == "close":
        print(json.dumps(close_all(venue, commit8, state, state_path),
                         indent=2)[:4000])
    else:
        print(f"unknown command {cmd}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
