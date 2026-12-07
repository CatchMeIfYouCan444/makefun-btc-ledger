# Strategy — BTC Ledger Keeper

The score is final BTC × (1 − worst drawdown), and a bot that never
trades keeps exactly 1.0 BTC with zero drawdown. So this bot is
capital-first: a trade has to earn its 0.3%-per-side fees and its
drawdown risk before it is taken, and position sizes stay at the small
end of the allowed range so no single altcoin move can sink the stack.

## What it trades

The universe the harness actually sends: ETH, SOL and RAY, each on
15-minute candles quoted in BTC. Per asset the bot keeps the last 256
closes, an EMA12 and an EMA48, and a realised-volatility estimate over
the last 32 candles.

## Entry — all of these must hold

- **Warmup:** at least 60 candles seen for that asset.
- **Confirmed uptrend:** EMA12 above EMA48.
- **Real momentum:** the close is at least +2% versus 16 candles (4 h)
  ago — weaker moves did not survive fees plus noise in simulation.
- **Calm tape:** per-candle log-return volatility over the last 32
  candles is at most ~1.1%; chaotic assets are skipped.
- **Room:** fewer than 3 positions open, the portfolio drawdown guard
  is off, and the asset is not in post-stop-loss cooldown.

A buy is 25% of total holdings (the protocol minimum is 20%).

## Exit — any of these closes the position (sell 100%)

- **Stop-loss:** close at or below entry × (1 − 3%); the asset then
  sits out a 32-candle cooldown.
- **Trailing stop:** after the position has traded above its entry, a
  close at or below peak × (1 − 2.5%) locks in the gain.
- **Trend flip:** EMA12 crosses below EMA48.
- **Age cap:** 192 candles (48 h) maximum hold.

## Portfolio guard

The bot mirrors its own fills in a small paper ledger (marked to each
candle's close) purely to watch estimated equity. If estimated equity
falls 4% under its peak, no new positions open until the drawdown
recovers to under 2%. Positions already open keep their own stops.

## Determinism

No network, no wall clock, no randomness: the same candle stream always
produces the same decision log, as the harness's two-run check
requires. Standard library only.
