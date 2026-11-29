# Risk Management and Trading Psychology

## The first rule
Survival comes first. A trader who loses 50% needs a 100% gain to recover. Professional risk management limits each loss so that no single trade, day or week can cause serious damage. Most account blowups come from oversized positions, no stop-loss, excessive leverage and revenge trading, not from bad analysis.

## Drawdown recovery table
Loss needed to recover: 10% loss needs 11.1% gain; 20% needs 25%; 25% needs 33.3%; 30% needs 42.9%; 40% needs 66.7%; 50% needs 100%; 60% needs 150%; 75% needs 300%; 90% needs 900%. Formula: required gain = loss / (1 - loss).

## Risk per trade
Risk a fixed small percentage of the account on each trade, commonly 0.5% to 2%. At 1% risk, ten consecutive losses cost about 9.6% of the account; at 10% risk the same streak costs about 65%. Losing streaks of 5 to 10 trades happen even to profitable strategies: with a 50% win rate, a run of 7 losses in a row is expected roughly once in every few hundred trades.

## Position sizing formula
Position size (units) = (Account equity x Risk %) / (Entry price - Stop price), using the absolute distance.
Example: account 1,00,000 INR, risk 1% = 1,000 INR. Entry 100, stop 95, distance 5. Size = 1,000 / 5 = 200 units, a position worth 20,000 INR. Leverage only affects how much margin this position needs; the risk stays 1,000 INR.
For futures quoted in contract value the same logic applies to the notional value. Always include expected slippage and fees in the stop distance for tight stops.

## Reward to risk and win rate
Reward to risk (R:R) = (Target - Entry) / (Entry - Stop). One R is the amount risked. Break-even win rate = 1 / (1 + R:R): at 1:1 you need over 50% winners, at 1:2 over 33.3%, at 1:3 over 25%, before costs. A high win rate with tiny winners and large losers is fragile; a low win rate with large winners is psychologically hard but robust.

## Expectancy
Expectancy per trade = (Win rate x Average win) - (Loss rate x Average loss). Expressed in R: E = W x avgWinR - (1 - W) x 1. Example: 40% wins averaging 2.5R gives 0.4 x 2.5 - 0.6 x 1 = 0.4R per trade. Positive expectancy over a large sample (100+ trades) is the only real proof of an edge.

## Kelly criterion
Optimal fraction of capital to risk: f = W - (1 - W) / R, where R is average win divided by average loss. Full Kelly is extremely volatile and assumes your statistics are exact; professionals use a quarter or half Kelly at most, and many simply use fixed 1%.

## Stop-loss placement
Place stops where the trade idea is proven wrong, not at an arbitrary percentage: beyond the swing low for a long, beyond the swing high for a short, beyond the level that should hold, plus a buffer of about 0.5 to 1 ATR to survive normal noise and liquidity sweeps. Never move a stop further away to avoid a loss. Moving a stop to break-even too early often gets you stopped out before the real move. Mental stops fail under stress; use hard stops on the exchange.

## Taking profit
Targets go at the next significant opposing level, a measured-move target or an R multiple. Scaling out (for example half at 2R, the rest trailed) balances locking profit with catching large moves. Trailing methods: below each new higher low, below a moving average such as EMA20, or a multiple of ATR (a chandelier stop).

## Leverage discipline
Use leverage to reduce margin locked in a position, not to increase risk. Keep liquidation far beyond your stop: the stop should always trigger long before liquidation. Beginners should use spot or low leverage (2x to 5x). Isolated margin limits damage to one position. Funding fees on perpetuals add up over long holds.

## Portfolio-level risk
- Cap total open risk, for example 5% of the account across all positions.
- Correlated positions count as one: BTC, ETH and most altcoins move together, so being long five altcoins is one large crypto long.
- Daily loss limit: stop trading for the day after losing, for example, 3R.
- Weekly or monthly drawdown limit: cut size in half after a 10% drawdown, stop and review after 20%.
- Never risk money needed for living expenses. Never borrow to trade.

## Trading plan template
1. Markets and timeframes traded.
2. Setup definitions with exact entry, stop and target rules.
3. Risk per trade and maximum open risk.
4. Daily and weekly loss limits.
5. Trading hours and conditions in which you do not trade (major news, illness, emotional stress).
6. Journal and review routine.
A plan written in advance removes decisions from the moment when emotions are strongest.

## Trading journal
Record for every trade: date, market, timeframe, setup, entry, stop, target, size, risk in R, result in R, screenshot before and after, emotions, and whether the plan was followed. Review weekly: win rate and expectancy per setup, mistakes that repeat, best and worst times and markets. What gets measured improves.

## Psychology and cognitive biases
- Loss aversion: losses hurt about twice as much as equal gains please, so traders hold losers and cut winners early.
- Revenge trading: forcing trades to win back a loss, usually with larger size. The cure is a hard daily loss limit.
- FOMO (fear of missing out): chasing extended moves with no setup, typically buying tops.
- Overconfidence after a winning streak: raising size and loosening rules.
- Confirmation bias: seeking only information that supports your position.
- Anchoring: fixating on an entry price or a past high.
- Sunk cost fallacy: refusing to exit because of what was already lost.
- Recency bias: assuming the latest moves will continue forever.
- Gambler's fallacy: believing a win is "due" after losses.
- Analysis paralysis: too many indicators, no decisions.
Discipline means following the plan whatever the last trade did. A good trade can lose money and a bad trade can win; judge process, not single outcomes.

## Rules professionals repeat
- Plan the trade, trade the plan.
- Cut losses short, let winners run.
- The trend is your friend until it ends.
- Never add to a losing position (averaging down) unless it was planned in advance with total risk already defined.
- If you do not know why you are in a trade, get out.
- No trade is a valid position.
- Protect capital first; opportunities return, lost capital may not.

## Risk of ruin
The probability of losing a set fraction of the account given win rate, payoff and risk per trade. It rises steeply with risk per trade. With a modest positive edge, risking 1% per trade keeps risk of ruin near zero, while risking 10% per trade can make ruin likely even with an edge, because variance alone produces deep drawdowns.

## Warning signs of gambling rather than trading
No written plan, no stop-losses, position size chosen by feeling, high leverage on small accounts, trading to escape boredom or stress, hiding losses, chasing tips from social media or Telegram groups. Help for gambling problems is available; in India, organizations and counsellors can help, and stepping away from trading is a valid choice.
