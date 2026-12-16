"""Historical-only, causal signal research. No broker integration."""
import math
import pandas as pd
from .futures_timeframes import aggregate
from .futures_signals import signals, number

VERSION='10.7.4-breakout-v1'

def completed(raw, minutes, cutoff):
    d=raw.copy(); d['ts']=pd.to_datetime(d.ts,utc=True)
    d=d[d.ts+pd.Timedelta(minutes=1)<=cutoff]
    if d.empty: return d
    b=aggregate(d,minutes)
    # Conservative: first observed minute + duration must have elapsed.
    return b[b.ts+pd.Timedelta(minutes=minutes)<=cutoff]

def evaluate(raw, cutoff, tick=None, multiplier=None, strategy="breakout", prepared=None, min_score=65, volume_threshold=1.5, atr_multiplier=1.5, reward=2.0):
    result=dict(signal='WAIT',score=0,coverage=0,reason='Insufficient completed bars',entry=None,stop=None,target=None,risk_per_contract=None,signal_time=None,version=VERSION,actionable=False,checks={},trigger=None,target1=None,target3=None,strategy=strategy)
    if prepared is None and (raw.empty or raw.ts.duplicated().any()): return result
    frames=prepared if prepared is not None else {m:completed(raw,m,cutoff) for m in (1,5,15,60)}
    if any(d.empty for d in frames.values()): return result
    r=frames[1].iloc[-1]; result['signal_time']=(r.ts+pd.Timedelta(minutes=1)).isoformat()
    if any((d.iloc[-1].instrument_id,d.iloc[-1].publisher_id)!=(r.instrument_id,r.publisher_id) for d in frames.values()): return result
    if any(cutoff-(d.iloc[-1].ts+pd.Timedelta(minutes=m))>pd.Timedelta(minutes=m) for m,d in frames.items()):
        result['reason']='Timeframe gap'; return result
    trends={m:signals(d.iloc[-1])[0] for m,d in frames.items()}
    vals={k:number(r.get(k)) for k in ('close','ema9','ema20','rsi','macd','macd_signal','session_vwap','support','resistance','relative_volume','atr')}
    if None in vals.values() or 'Unavailable' in trends.values(): return result
    v=vals; c=v['close']; sign=lambda a,b: int(a>b)-int(a<b)
    score=sum(w*({'Bullish':1,'Bearish':-1,'Sideways':0}[trends[m]]) for m,w in [(60,20),(15,20),(5,15),(1,5)])
    score+=10*sign(c,v['session_vwap'])+5*sign(v['ema9'],v['ema20'])+5*sign(v['macd'],v['macd_signal'])
    score+=10*(1 if 55<=v['rsi']<=70 else -1 if 30<=v['rsi']<=45 else 0)
    breakout=1 if c>v['resistance'] else -1 if c<v['support'] else 0
    score+=5*breakout+5*breakout*(v['relative_volume']>=volume_threshold)
    result.update(score=score,coverage=100,reason='Confirmation rules not met',trends=trends)
    direction=1 if score>=min_score else -1 if score<=-min_score else 0
    desired='Bullish' if direction==1 else 'Bearish'
    if not direction: return result
    checks={'score':True, **{f'trend_{m}m':trends[m]==desired for m in (5,15,60)}, 'breakout':breakout==direction, 'volume':v['relative_volume']>=volume_threshold}
    trigger=v['resistance'] if direction==1 else v['support']
    if strategy != 'breakout':
        period={'pullback20':20,'pullback50':50}[strategy]
        b=frames[1]; prev=b.iloc[-2] if len(b)>1 else None
        ema=number(r.get(f'ema{period}')); old=number(prev.get(f'ema{period}')) if prev is not None else None
        same=prev is not None and prev.instrument_id==r.instrument_id and prev.publisher_id==r.publisher_id and r.ts-prev.ts==pd.Timedelta(minutes=1)
        touch=bool(same and old is not None and prev.low<=old<=prev.high)
        trigger=number(prev.high if direction==1 else prev.low) if same else None
        reclaim=bool(ema is not None and direction*(c-ema)>0 and direction*(c-r.open)>0)
        continuation=bool(trigger is not None and direction*(c-trigger)>0)
        checks.pop('breakout'); checks.update(ema_touch=touch,ema_reclaim=reclaim,continuation=continuation)
    result.update(checks=checks,trigger=trigger,strategy=strategy)
    if not all(checks.values()):
        result.update(signal='BUY WATCH' if direction==1 else 'SELL WATCH',reason='Pending: '+', '.join(k for k,ok in checks.items() if not ok))
        return result
    result.update(signal=('STRONG ' if abs(score)>=80 else '')+('BUY' if direction==1 else 'SELL'),reason='Aligned trends, '+strategy+' and volume confirmation')
    if tick and multiplier and tick>0 and multiplier>0 and v['atr']>0:
        entry=round(c/tick)*tick; distance=math.ceil(atr_multiplier*v['atr']/tick)*tick
        result.update(entry=round(entry,8),stop=round(entry-direction*distance,8),target=round(entry+direction*reward*distance,8),risk_per_contract=round(distance*multiplier,2),target1=round(entry+direction*distance,8),target3=round(entry+direction*3*distance,8))
    return result


def evaluate_all(raw, cutoff, tick=None, multiplier=None):
    results=[]
    for strategy in ('breakout','pullback20','pullback50'):
        r=evaluate(raw,cutoff,tick,multiplier,strategy)
        r['version']='10.7.4-'+strategy+'-v1'
        r['valid_until']=(pd.Timestamp(r['signal_time'])+pd.Timedelta(minutes=5)).isoformat() if r['signal_time'] else None
        r['invalidation']=r['stop'] if r['entry'] is not None else None
        results.append(r)
    return results
