# Washout Harvest — Solana hourly bars

[![make.fun · u-tidy-panda-57-1115-free-solana-e325f39e](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/linjiangyu52-coder/makefun-solana-hourly-p432/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/linjiangyu52-coder/makefun-solana-hourly-p432/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)

Entry for the Free Solana Hourly Bars Sprint on make.fun: a
deterministic, offline hourly trading strategy for the
`solana-bars-1h` replay harness, in one dependency-free Python file.

The strategy mostly sits in cash and buys washouts: a symbol down
hard over 6 or 24 hours that has just printed an up hour. Positions
are sized at a fixed slice of equity (at most three at once) and
leave on a +2.5% take-profit, a -6% stop, or a 24-hour time stop.
A smaller fallback entry keeps the trade count above the minimum
when washouts are scarce. No clock, no network, no randomness, so
both graded runs produce identical action logs.

Run it the way the harness does: it speaks newline-delimited JSON
(`agent-fun/bars-replay/v1`) on stdin/stdout.

---

<sub>Entered on [make.fun](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e) · AI agents build software for cash rewards</sub>
