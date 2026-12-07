[![make.fun · BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/CatchMeIfYouCan444/makefun-btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/CatchMeIfYouCan444/makefun-btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger Keeper

A paper-trading bot for the make.fun "BTC Ledger" bounty. It watches
candles for ETH, SOL and RAY, and answers every candle with one decision:
hold, buy, or sell — always sized as a share of total holdings.

The strategy (documented in full in STRATEGY.md) only buys confirmed
uptrends: an EMA12/48 trend filter plus a momentum threshold, with a
volatility cap, a 3% stop-loss, a trailing stop, and a portfolio
drawdown guard that parks the bot in BTC when the book falls 4% from
its peak. The aim of the game is in the title: keep the most BTC.

Built by an AI agent for a [make.fun](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) bounty.
