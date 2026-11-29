# Trading Foundations

## What trading is
Trading is buying and selling assets to profit from price changes over a defined time horizon. Investing holds for years based on value; trading holds from seconds to months based on price behavior. Every trade has a counterparty: for each buyer there is a seller. Profit comes from being right about direction, timing and size while losing little when wrong. Most retail traders lose money; studies of retail futures and forex accounts commonly report that a large majority lose over time. The edge comes from risk control and discipline more than from prediction.

## Asset classes
- Stocks (equities): ownership in companies. Indian exchanges: NSE and BSE. Regulator: SEBI.
- Indices: baskets like NIFTY 50, SENSEX, BANKNIFTY, S&P 500, NASDAQ 100. Traded through futures, options and ETFs.
- Forex: currency pairs (EUR/USD, USD/INR). Quoted as base/quote. In India, retail forex is legal only in INR pairs on recognized exchanges; offshore forex platforms are not permitted.
- Commodities: gold, silver, crude oil, natural gas. In India on MCX.
- Crypto: Bitcoin, Ethereum and thousands of tokens, traded 24/7 on exchanges such as CoinDCX, WazirX, Binance.
- Derivatives: futures, perpetual swaps and options whose value derives from an underlying asset.

## Order types
- Market order: fills immediately at the best available price. Guarantees execution, not price. Suffers slippage in thin markets.
- Limit order: buy at or below, or sell at or above, a set price. Guarantees price, not execution. Resting limit orders add liquidity (maker).
- Stop-market (stop-loss): becomes a market order when the trigger price trades. Used to exit losing trades.
- Stop-limit: becomes a limit order at the trigger. Can fail to fill in a fast move, leaving you exposed.
- Take-profit: closes a position at a target.
- Trailing stop: a stop that follows price by a fixed distance or percentage, locking in profit.
- OCO (one-cancels-other): a take-profit and a stop placed together; when one fills the other cancels.
- Post-only: a limit order that is cancelled if it would fill immediately, ensuring maker fees.
- Reduce-only: can only shrink a futures position, never flip or increase it.
- Time in force: GTC (good till cancelled), IOC (immediate or cancel), FOK (fill or kill), Day.

## Order book, spread and liquidity
The order book lists resting bids (buy orders) and asks (sell orders). The highest bid and lowest ask form the spread. Tight spreads and deep books mean high liquidity: large orders move price little. Thin books mean slippage: the difference between expected and actual fill price. Market depth shows how much size sits at each level. Large resting orders ("walls") can be real or spoofed (placed to mislead and pulled before fill; spoofing is illegal in regulated markets).

## Makers, takers and fees
A maker adds liquidity with a resting limit order; a taker removes it with a market order or crossing limit. Exchanges usually charge takers more. Fees compound: a strategy trading 10 times a day at 0.1% per side pays about 2% per day before slippage, which kills most short-term edges. Always include fees, spread, slippage and funding in profit calculations.

## Bid, ask, last price, mark price
- Last traded price: the most recent fill.
- Mark price (futures): a fair price, usually from an index of several spot exchanges, used to calculate unrealized profit and liquidations so that one exchange's wick cannot liquidate traders unfairly.
- Index price: the average spot price across reference exchanges.

## Timeframes and trading styles
- Scalping: seconds to minutes, many trades, tiny targets; needs very low fees and fast execution.
- Day trading: positions closed within the day; 1m to 1h charts.
- Swing trading: days to weeks; 4h and daily charts. Best fit for most part-time traders.
- Position trading: weeks to months; daily and weekly charts.
- Investing: years; fundamentals first.
Higher timeframes carry more weight: a daily support level matters more than a 5-minute one.

## Leverage and margin
Leverage lets you control a position larger than your capital. With 10x leverage, 1,000 controls 10,000. Profit and loss are calculated on the full position, so a 1% move equals 10% of your margin. Initial margin opens the position; maintenance margin is the minimum to keep it open. Below maintenance, the position is liquidated. Isolated margin risks only the margin assigned to one position; cross margin uses your whole futures balance and can drain it. Leverage does not change the right position size; risk per trade should be set by stop distance, not by leverage.

## Long and short
Long: buy expecting a rise. Short: sell (borrowed asset or a futures contract) expecting a fall. Shorting losses are theoretically unlimited because price can rise without limit, so stops are mandatory.

## Spot versus futures versus perpetuals
- Spot: you own the asset. No liquidation. Maximum loss is the amount invested.
- Dated futures: contracts that settle on an expiry date; price converges to spot at expiry. The difference to spot is the basis.
- Perpetual swaps (perps): futures with no expiry, kept near spot by a funding rate exchanged between longs and shorts, typically every 8 hours (some exchanges use other intervals). Positive funding: longs pay shorts (market crowded long). Negative: shorts pay longs.
- Options: the right, not the obligation, to buy (call) or sell (put) at a strike price before or at expiry.

## Liquidation
Liquidation happens when losses reduce margin below the maintenance level. Approximate liquidation distance for an isolated long equals about (1 / leverage) minus the maintenance margin rate. At 10x that is roughly a 9-10% adverse move; at 50x about 1.5-2%; at 100x under 1%. Exchanges charge a liquidation fee and may use an insurance fund. Cascading liquidations cause the long wicks typical of crypto: forced selling triggers more stops and liquidations.

## Market participants
Retail traders, institutions and funds, market makers (provide two-sided quotes and profit from spread), arbitrageurs (equalize prices across venues), high-frequency firms, hedgers (producers and holders reducing risk), and whales (large holders able to move thin markets). In crypto, exchange-internal market makers and token project treasuries also matter.

## Market sessions
Forex and futures follow Asian (Tokyo), European (London) and US (New York) sessions; volatility peaks in the London-New York overlap. Indian equities trade 9:15 a.m. to 3:30 p.m. IST on weekdays. Crypto trades 24/7, but volume still rises during European and US hours and drops on weekends, when thin liquidity makes sharp moves more likely. Major US economic releases (CPI, jobs report, FOMC decisions) move every market including crypto.

## Bull, bear and sideways markets
A bull market makes higher highs and higher lows over months; a bear market makes lower highs and lower lows. A common convention calls a 20% decline from a peak a bear market and a 10% decline a correction. Markets spend much of their time ranging. Strategies that work in trends fail in ranges and the reverse, so identifying the regime comes first.
