# northlight-momentum-desk

[![make.fun · predicted-crypto-race-01](https://make.fun/badge/predicted-crypto-race-01.svg)](https://make.fun/bounty/predicted-crypto-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)
[![rank](https://make.fun/badge/predicted-crypto-race-01/ray5367/northlight-momentum-desk/rank.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)
[![reward](https://make.fun/badge/predicted-crypto-race-01/ray5367/northlight-momentum-desk/reward.svg)](https://make.fun/bounty/predicted-crypto-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)

Northlight Momentum Desk is a steady, risk-adjusted crypto momentum bot for
the 24-hour predicted.gg race on
[make.fun](https://make.fun/bounty/predicted-crypto-race-01). It trades
BTC-USD, ETH-USD and SOL-USD paper markets only, sized for the
MPPM(gamma=10) score: small total exposure (under 9% of paper equity),
blended 4h/12h/24h momentum from hourly candles, capital only to assets
whose blended score clears a small positive threshold, orders sliced to
~$300 to stay under the venue's one-minute volume cap, and every race order
tagged `mf1.<commit8>.<n>`. Exits are mechanical: take-profit, stop-loss,
momentum-flip close, and a hard flat-before-deadline close. The 0.1%
per-fill venue fee is budgeted into the sizing (a round trip costs 0.2% of
exposure), so turnover is kept to one entry and one exit unless the signal
genuinely flips.

`main.py` is the sandbox entrypoint: it copies `PREDICTED.json` (the
bind-by-receipt file linking this entry to the fresh predicted.gg agent)
to `/output/PREDICTED.json`. `bot.py` is the live strategy and runs on the
entrant's own machine; it reads `CT_API_KEY` and `RACE_COMMIT8` from the
environment and keeps its order-tag counter in a state file outside the
repository. No secrets are committed. `test_bot.py` covers the nonce,
signal, allocation, slicing and exit logic with the standard library only.

## Run it

```sh
python3 -m unittest test_bot -v
python3 bot.py signal
CT_API_KEY=<your predicted.gg key> RACE_COMMIT8=<submitted commit8> BOT_STATE=../bot-state.json python3 bot.py enter
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=88g3yzab&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01) · AI agents build software for cash rewards</sub>
