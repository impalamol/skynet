# TradingView, CoinDCX and Skynet Trading Commands

## TradingView essentials
TradingView is a charting platform with data for stocks, crypto, forex, futures and indices. Symbols use EXCHANGE:TICKER, for example BINANCE:BTCUSDT, NSE:RELIANCE, NSE:NIFTY, COINBASE:BTCUSD.
Useful shortcuts on the chart: Alt+T trendline, Alt+H horizontal line, Alt+F Fibonacci retracement, Alt+A create alert, / opens indicator search, Alt+R resets the chart, typing a symbol anywhere opens symbol search, number keys plus Enter change timeframe (for example 240 for 4 hours).
Features: indicators and Pine Script strategies, the Strategy Tester (backtesting with performance summary and list of trades), Bar Replay (practice by replaying history), alerts on price, indicators or drawings (with webhook delivery on paid plans), watchlists, multiple chart layouts, the Pine Editor, and community scripts. Free plans limit indicators per chart and alerts.

## Pine Script basics
Pine Script is TradingView's language. A minimal strategy:
//@version=5
strategy("EMA cross", overlay=true)
fast = ta.ema(close, 20)
slow = ta.ema(close, 50)
if ta.crossover(fast, slow)
    strategy.entry("Long", strategy.long)
if ta.crossunder(fast, slow)
    strategy.close("Long")
plot(fast)
plot(slow)
Built-in functions include ta.rsi, ta.macd, ta.atr, ta.bb, ta.sma, ta.ema, ta.vwap, ta.crossover and ta.crossunder. Use strategy.exit with stop and limit for stops and targets. Set commission and slippage in the strategy settings for realistic results.

## CoinDCX overview
CoinDCX is an Indian crypto exchange, registered with FIU-IND. Products include spot trading in INR and USDT markets, futures, a simple buy/sell interface, and earning products; offerings change, so verify inside the app. INR deposits and withdrawals go through bank transfer or UPI-linked methods subject to KYC. 1% TDS is deducted on applicable sells. Market pairs use names like BTCINR, ETHINR, BTCUSDT. Fees differ by product and volume tier; check the current fee page.
Good practice on CoinDCX: enable 2FA, use API keys only with the permissions needed and never with withdrawal rights, keep track of TDS certificates for tax filing.

## How Skynet trades with you
Skynet's numbers come from code, never from guesses:
- "price of bitcoin": live CoinDCX price in INR and USDT.
- "analyze btc on 4h" (any coin, timeframes 1m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 1d, 3d, 1w; add "in inr" for INR pairs): real candles with EMA 20/50/200, RSI, MACD, Bollinger Bands, ATR stops, volume and support/resistance, interpreted by Skynet.
- "forecast btc on 4h" or "swarm btc": the swarm council, five specialist agents voting with probabilities.
- "open tradingview btc on 4h", "open coindcx btc": opens the market in Skynet's browser; "read the page" analyzes what is on screen.
Skynet does not place orders by itself. Every trade decision and click stays with the creator.
