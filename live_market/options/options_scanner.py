def scan(df, max_spread=5, min_oi=0, max_age=180):
    return df.loc[(df.bid>0)&(df.ask>=df.bid)&(df.spread_pct<=max_spread)&(df.open_interest>=min_oi)&df.quote_age.between(0,max_age)].sort_values(['spread_pct','open_interest'],ascending=[True,False])
