# Trading Strategies and Backtesting

## Choosing a strategy
A strategy is a repeatable rule set: market, timeframe, entry trigger, stop, target, size and the market regime where it works. No strategy works in every regime. Trend strategies lose in ranges; mean-reversion strategies lose in trends. Choose one or two, master them, and filter for their regime.

## Trend following
Idea: ride persistent moves. Filter: price above a rising 50 or 200 EMA (longs) or below a falling one (shorts), or Donchian channel breakouts. Entry: breakout of a recent high or a pullback in the trend. Stop: below the last swing low or 2-3 ATR. Exit: trailing stop. Typical profile: win rate 30-45%, large average winners. Fails in choppy, sideways markets with repeated small losses.

## Pullback (buy the dip in an uptrend)
Idea: enter a trend at a better price. Setup: established uptrend (higher highs and lows, EMAs stacked), price retraces to EMA20 or EMA50, a prior resistance-turned-support, an order block or the 0.5-0.618 Fibonacci zone. Trigger: a bullish rejection candle or a lower-timeframe structure break back up. Stop: below the pullback low. Target: the prior high and beyond. Fails when the pullback is actually the start of a reversal; the stop handles this.

## Breakout trading
Idea: enter as price leaves consolidation. Setup: tight range, triangle or flag, ideally with a volatility squeeze. Trigger: a candle close beyond the level with expanding volume, or the retest of the broken level. Stop: back inside the range, below the retest low. Target: measured move (range height). Fails often in crypto through fakeouts; requiring a close, volume and a retest reduces false entries at the cost of missed moves.

## Range trading
Idea: buy support, sell resistance while a range holds. Setup: at least two touches of each boundary, flat moving averages, ADX below about 20. Entry: rejection at the boundary. Stop: just outside the range. Target: the opposite boundary or the range midpoint. Fails when the range breaks; never fade a breakout with strong volume.

## Mean reversion
Idea: stretched prices snap back to the average. Signals: price far outside Bollinger Bands, RSI below 20-30 in a range, large deviation from VWAP. Exit at the mean (middle band, VWAP). Works best in ranging, liquid markets on short timeframes. Very dangerous in trends: an oversold market can keep falling.

## Momentum
Idea: assets that have risen most recently tend to keep rising in the short to medium term. Rank assets by return over a lookback (for example 1-3 months) and hold the strongest. Protect with trend filters; momentum crashes happen at sharp regime reversals.

## Scalping
Many trades for small targets on 1m to 5m charts, often around VWAP, order flow and liquidity levels. Requires very low fees, tight spreads, fast execution and strict discipline. Most retail scalpers lose to fees and slippage.

## Swing trading
Holds for days to weeks on 4h and daily charts using structure, key levels and pullbacks. Fewer, higher-quality trades; compatible with a day job. A common framework: weekly trend, daily setup, 4h trigger.

## Grid trading
Places buy orders at intervals below price and sell orders above inside a chosen range, profiting from oscillation. Works in sideways markets; in a strong trend it accumulates a large losing position (downtrend) or sells everything early (uptrend). Always define the range limits and a stop for a range break.

## DCA (dollar-cost averaging)
Investing a fixed amount at regular intervals regardless of price, reducing timing risk. Suited for long-term accumulation of assets you believe in, not for trading. Different from averaging down on a losing trade, which increases risk.

## Arbitrage
- Spatial: buy on one exchange, sell on another where the price is higher. Margins are thin; withdrawal times, fees and limits often erase them. Indian exchanges sometimes trade at a premium or discount to global prices because of INR on-ramp costs and taxes.
- Funding-rate arbitrage (cash and carry): buy spot and short an equal perpetual position to collect positive funding with little directional risk. Risks: funding turning negative, exchange risk, liquidation of the short leg on a spike if margin is too thin.
- Basis trade: buy spot and short dated futures trading at a premium, earning the basis at expiry.
- Triangular arbitrage: exploits mispricing across three pairs; mostly captured by bots.

## News and event trading
Scheduled events: CPI inflation, FOMC rate decisions, US jobs report, RBI policy in India, earnings, token unlocks, ETF decisions, exchange listings. Volatility and spreads spike; stops slip. Many traders reduce size or stay flat before major events and trade the reaction after the first candles settle. "Buy the rumor, sell the news" describes rallies into an event followed by selling once it happens.

## Opening range breakout (stocks and indices)
Mark the high and low of the first 15 or 30 minutes after the open; buy a break above or sell a break below with a stop at the other side or the midpoint. Common on NIFTY and BANKNIFTY. Filter by trend and gap context.

## Moving average crossover systems
Example: go long when EMA20 crosses above EMA50, exit on the reverse cross. Simple and robust in trending markets, whipsaws in ranges. Adding a filter (price above EMA200, ADX above 20-25) reduces false signals.

## Building and testing a strategy
1. Write rules precise enough that two people would take the same trades.
2. Backtest on historical data across bull, bear and sideways periods; include fees, spread, slippage and funding.
3. Forward test (paper trade) for at least 30-50 trades.
4. Go live with small size; scale only after live results match the test.
5. Review monthly; markets change.

## Backtesting pitfalls
- Overfitting (curve fitting): too many parameters tuned to past data; the strategy fails live. Keep rules simple and test on out-of-sample data the optimization never saw. Walk-forward testing re-optimizes on rolling windows and tests on the next unseen window.
- Lookahead bias: using information not available at the time (for example the candle's close to enter during that candle).
- Survivorship bias: testing only assets that still exist; dead coins and delisted stocks are excluded, inflating results.
- Ignoring costs: a strategy that earns 0.1% per trade is erased by 0.1% fees.
- Small samples: 20 trades prove nothing; aim for 100+.
- Data-snooping: testing hundreds of ideas guarantees some look good by chance.
Key metrics: net profit, max drawdown, profit factor (gross profit / gross loss, above 1.5 is good), Sharpe ratio, win rate, average R, expectancy, number of trades and longest losing streak.

## Algorithmic trading and bots
Bots execute rules without emotion and can run 24/7. They still need a real edge, risk limits, monitoring and protection against bugs, API failures and exchange outages. Never give an API key withdrawal permission; restrict it by IP where possible. On TradingView, strategies can be written in Pine Script and backtested with the Strategy Tester; alerts can trigger external bots through webhooks.

## When not to trade
No clear setup, conflicting timeframes, major news imminent, very low liquidity (weekends, holidays for stocks), after hitting the daily loss limit, when tired, angry, euphoric or distracted, and when you cannot define the stop before entry.
