"""Read-only analysis of Phase 10.7.5 exports; no signal changes."""
from pathlib import Path
import pandas as pd
import numpy as np

ROOT=Path('data/live/futures/backtest')

def summarize(q):
    q=q.sort_values('exit_time',kind='stable'); p=q.net_pnl.astype(float)
    risk=q.risk*q.multiplier
    r=p/risk.where(risk>0)
    equity=np.r_[0,p.cumsum().to_numpy()]; dd=np.maximum.accumulate(equity)-equity
    streak=worst=0
    for x in p:
        streak=streak+1 if x<0 else 0; worst=max(worst,streak)
    loss=-p[p<0].sum()
    return dict(trades=len(q),net_pnl=p.sum(),expectancy=p.mean(),mean_r=r.mean(),valid_r=int(r.notna().sum()),profit_factor=p[p>0].sum()/loss if loss>0 else np.nan,max_drawdown=dd.max(),max_losing_streak=worst,segment_exits=int(q.reason.eq('SEGMENT_END').sum()),segment_pnl=p[q.reason.eq('SEGMENT_END')].sum(),fees=(q.gross_pnl-p).sum())

def run(root=ROOT):
    root=Path(root); t=pd.read_csv(root/'trades.csv'); p=pd.read_csv(root/'performance.csv')
    for col in ('entry_time','exit_time','signal_time'): t[col]=pd.to_datetime(t[col],utc=True,errors='raise')
    if not np.isfinite(t[['net_pnl','gross_pnl','risk','multiplier']]).all().all(): raise ValueError('Nonfinite trade values')
    if (t.risk<=0).any() or (t.multiplier<=0).any(): raise ValueError('Invalid risk or multiplier')
    rows=[]; sides=[]; daily=[]; audit=[]
    for a,s in p[['alias','strategy']].drop_duplicates().itertuples(index=False,name=None):
        q=t[(t.alias==a)&(t.strategy==s)]; key=dict(alias=a,strategy=s); m=summarize(q)
        rows.append(dict(**key,**m,qualification='INSUFFICIENT_TRADES' if len(q)<100 else 'REQUIRES_OUT_OF_SAMPLE_VALIDATION'))
        for side,d in [('LONG',1),('SHORT',-1)]: sides.append(dict(**key,side=side,**summarize(q[q.direction==d])))
        for day,g in q.groupby(q.exit_time.dt.strftime('%Y-%m-%d')): daily.append(dict(**key,utc_exit_date=day,**summarize(g)))
        old=p[(p.alias==a)&(p.strategy==s)].iloc[0]
        audit.append(dict(**key,count_matches=len(q)==old.trades,pnl_matches=bool(np.isclose(m['net_pnl'],old.net_pnl,atol=.01,rtol=0)),drawdown_matches=bool(np.isclose(m['max_drawdown'],old.max_drawdown,atol=.01,rtol=0)),entry_before_signal=int((q.entry_time<q.signal_time).sum()),exit_not_after_entry=int((q.exit_time<=q.entry_time).sum()),invalid_direction=int((~q.direction.isin([1,-1])).sum()),unfilled_confirmations=old.get('confirmed_signals',np.nan)-len(q)))
    out=root/'analytics'; out.mkdir(exist_ok=True)
    for name,data in [('performance_extended',rows),('directional',sides),('daily',daily),('audit',audit)]: pd.DataFrame(data).to_csv(out/f'{name}.csv',index=False)
    print(f'Analyzed {len(rows)} combinations, {len(t)} trades; outputs: {out}')
    return out

if __name__=='__main__': run()
