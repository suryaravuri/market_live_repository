import pandas as pd

def metrics(trades,capital):
    p=pd.Series([t['net_pnl'] for t in trades],dtype=float); eq=pd.concat([pd.Series([capital]),capital+p.cumsum()],ignore_index=True); wins=p[p>0].sum(); losses=-p[p<0].sum()
    return dict(trades=len(p),wins=int((p>0).sum()),losses=int((p<0).sum()),win_rate=float((p>0).mean()*100) if len(p) else None,net_pnl=float(p.sum()),profit_factor=float(wins/losses) if losses else None,max_drawdown=float((eq.cummax()-eq).max()),ending_equity=float(eq.iloc[-1]))
