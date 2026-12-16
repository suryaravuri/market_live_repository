US_STOCKS = {
    "Technology": ["AAPL", "MSFT", "ORCL", "PLTR"],
    "Semiconductors": ["NVDA", "AMD", "AVGO", "MU", "MRVL"],
    "Communication": ["GOOGL", "META", "NFLX"],
    "Consumer Discretionary": ["AMZN", "TSLA"],
    "Financials": ["JPM", "BAC", "GS"],
    "Energy": ["XOM", "CVX"],
    "Healthcare": ["LLY", "UNH"],
    "Consumer Staples": ["WMT"],
}
US_ETFS = {"SPY": "S&P 500 ETF", "QQQ": "Nasdaq-100 ETF", "DIA": "Dow Jones ETF", "IWM": "Russell 2000 ETF", "XLK": "Technology ETF", "XLF": "Financial ETF", "XLE": "Energy ETF", "SMH": "Semiconductor ETF"}
US_STOCK_SYMBOLS = [s for group in US_STOCKS.values() for s in group]
US_SYMBOLS = US_STOCK_SYMBOLS + list(US_ETFS)
SYMBOL_SECTORS = {s: sector for sector, group in US_STOCKS.items() for s in group}
SYMBOL_SECTORS.update({s: "ETF" for s in US_ETFS})
assert len(US_SYMBOLS) == len(set(US_SYMBOLS)) == 30
if __name__ == "__main__":
    print("Stocks:", len(US_STOCK_SYMBOLS))
    print("ETFs:", len(US_ETFS))
    print("Total:", len(US_SYMBOLS))
    print("Symbols:", US_SYMBOLS)
