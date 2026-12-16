import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from live_market.futures.futures_config import SYMBOL_MAPPING
from live_market.futures.futures_store import load
from live_market.futures.futures_analytics import read_table,definitions,daily
from live_market.futures.futures_timeframes import aggregate
from live_market.futures.futures_calculator import calculate
from live_market.futures.rollover_engine import transitions
st.set_page_config(page_title='Trading Edge Futures V3',layout='wide')
st.title('Trading Edge | Futures Intelligence V3')
st.warning('Historical research only. Not live prices. Latest available revisions, not point-in-time backtest data.')
try:
    defs=definitions(read_table('contract_definitions')); stats=daily(read_table('statistics_events'))
except Exception as e:
    st.error(f'Import statistics first: python -m live_market.futures.statistics_store ({e})'); st.stop()
alias=st.selectbox('Instrument',list(SYMBOL_MAPPING)); raw=load(alias)
meta=defs[defs.symbol==alias]; selected=stats[stats.symbol==alias]
tabs=st.tabs(['Overview','Technical analysis','Open interest','Contract details','Rollover','Calculator','Data quality','Market heatmap','Futures scanner','AI market commentary','Trade opportunities'])
with tabs[0]:
    st.dataframe(stats.sort_values('report_date').groupby(['symbol','publisher_id','instrument_id']).tail(1)[['symbol','report_date','settlement','settlement_change_pct','open_interest','oi_change','positioning']],use_container_width=True)
with tabs[1]:
    if raw.empty: st.info('No candles')
    else:
        minutes=st.selectbox('Minutes',[1,5,15,30,60,240,1440]); count=st.selectbox('Visible bars',[50,100,200,500],index=1)
        d=aggregate(raw,minutes); v=d.tail(count); r=d.iloc[-1]
        st.caption(f'Latest bar start (first observed minute): {r.ts}. Latest bar may be partial.')
        st.metric('Historical close',f'{r.close:,.3f}'); st.metric('RSI',f'{r.rsi:.2f}')
        fig=go.Figure(go.Candlestick(x=v.ts,open=v.open,high=v.high,low=v.low,close=v.close))
        for k in ['ema20','ema50','ema200','session_vwap','support','resistance','bb_upper','bb_lower']: fig.add_scatter(x=v.ts,y=v[k],name=k,mode='lines')
        fig.update_layout(xaxis_rangeslider_visible=False); st.plotly_chart(fig,use_container_width=True)
        st.caption('VWAP approximation using minute typical prices; 17:00 Chicago session assumption; not exchange-calendar validated.')
        st.bar_chart(v.set_index('ts').volume); st.line_chart(v.set_index('ts')[['rsi']]); st.line_chart(v.set_index('ts')[['macd','macd_signal']]); st.dataframe(v.tail(20))
with tabs[2]:
    st.caption('Reporting dates, not receipt dates. Missing dates remain missing; positioning labels are heuristics.')
    st.dataframe(selected[['report_date','instrument_id','open_interest','oi_change','cleared_volume','settlement','stat_flags','positioning']])
    for iid,g in selected.groupby('instrument_id'):
        st.caption(f'Contract ID {iid}'); st.line_chart(g.set_index('report_date').open_interest)
with tabs[3]:
    st.dataframe(meta[['raw_symbol','instrument_id','expiration','currency','min_price_increment','unit_of_measure_qty','tick_value']])
with tabs[4]:
    st.caption('Observed transitions only; expiration is not a rollover recommendation.')
    st.dataframe(transitions(raw) if not raw.empty else raw); st.dataframe(meta[['raw_symbol','expiration']])
with tabs[5]:
    if not meta.empty:
        m=meta.iloc[-1]; st.caption(f'{m.raw_symbol} | USD | excludes fees and margin')
        entry=st.number_input('Entry',value=float(raw.close.iloc[-1]) if not raw.empty else 0.0,format='%.5f'); exit=st.number_input('Exit',value=entry,format='%.5f'); qty=st.number_input('Contracts',min_value=1,value=1); side=st.radio('Side',['Long','Short'])
        result=calculate(entry,exit,qty,side,m.min_price_increment,m.unit_of_measure_qty); st.json(result)
with tabs[6]:
    st.write({'candles':len(raw),'statistics_dates':len(selected),'missing_oi':int(selected.open_interest.isna().sum()),'missing_settlement':int(selected.settlement.isna().sum())}); st.dataframe(selected)

# Research snapshots are generated explicitly, never sent to the broadcast pipeline.
import json
from pathlib import Path
from live_market.futures.futures_summary import build,write,save_history
from live_market.futures.futures_commentary import commentary
folder=Path('data/live/futures/intelligence')
if st.button('Refresh historical intelligence'):
    try:
        snapshot=build('data/live/futures/futures.db',pd.Timestamp.now(tz='UTC'))
        save_history(folder/'signal_history.db',snapshot['strategy_setups'])
        write(folder/'futures_summary_latest.json',snapshot)
        write(folder/'futures_commentary_latest.json',dict(mode=snapshot['mode'],broadcast_eligible=False,generated_at=snapshot['generated_at'],**commentary(snapshot)))
    except Exception as exc: st.error(str(exc))
try:
    snapshot=json.loads((folder/'futures_summary_latest.json').read_text(encoding='utf-8'))
    if 'grouped_movements' not in snapshot: raise ValueError('Refresh intelligence to upgrade snapshot')
except (OSError,ValueError) as exc:
    for tab in tabs[7:]:
        with tab: st.info(f'Generate Phase 10.7 summary first: {exc}')
    st.stop()
with tabs[7]:
    import html
    import math
    st.caption(f"Historical settlement changes | {snapshot['ranking_report_date']} | Generated {snapshot['generated_at']}")
    def change_for(r):
        v=r.get('change')
        return float(v) if r.get('report_date')==snapshot['ranking_report_date'] and v is not None and math.isfinite(float(v)) else None
    values=[change_for(r) for items in snapshot['heatmap'].values() for r in items]
    cols=st.columns(4)
    for col,label,value in zip(cols,['Contracts','Advancing','Declining','Flat / unavailable'],[len(values),sum(v is not None and v>0 for v in values),sum(v is not None and v<0 for v in values),sum(v is None or v==0 for v in values)]):
        col.metric(label,value)
    names=dict(ES='S&P 500',MES='Micro S&P 500',NQ='Nasdaq-100',MNQ='Micro Nasdaq',YM='Dow Jones',MYM='Micro Dow',RTY='Russell 2000',M2K='Micro Russell',GC='Gold',MGC='Micro Gold',SI='Silver',SIL='Micro Silver',CL='Crude Oil',MCL='Micro Crude',NG='Natural Gas',MNG='Micro Gas')
    lookup={r['symbol']:r for r in snapshot['instruments']}
    order=['Equity Indices','Metals','Energy']
    for group,items in sorted(snapshot['heatmap'].items(),key=lambda pair: order.index(pair[0]) if pair[0] in order else 99):
        st.subheader(group)
        tiles=[]
        for r in items:
            symbol=r['symbol']; v=change_for(r)
            strength=min(abs(v)/3,1) if v is not None else 0
            color=('#374151' if v is None or v==0 else f'rgb({int(65+120*strength)}, {int(40-10*strength)}, {int(45-15*strength)})' if v<0 else f'rgb({int(20-8*strength)}, {int(85+65*strength)}, {int(50+20*strength)})')
            change=f'{v:+.2f}%' if v is not None else 'N/A'
            close=lookup.get(symbol,{}).get('close')
            price=f'{close:,.3f}' if isinstance(close,(int,float)) and math.isfinite(close) else 'N/A'
            tiles.append(f'<div style="background:{color};color:white;border-radius:7px;padding:12px;text-align:center;min-width:0"><div style="font-weight:700;font-size:17px">{html.escape(symbol)}</div><div style="font-size:12px">{html.escape(names.get(symbol,symbol))}</div><div style="font-size:25px;font-weight:700">{change}</div><div style="font-size:12px">Close {price}</div></div>')
        st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">'+''.join(tiles)+'</div>',unsafe_allow_html=True)
    st.caption('Red: decline | Green: gain | Gray: flat or unavailable. Color intensity increases with absolute settlement change, capped at 3%. Close is the latest historical candle, not the settlement price.')
with tabs[8]:
    st.caption('Historical bars; latest aggregate may be partial. Insufficient warm-up is unavailable.')
    rows=[]
    for r in snapshot['instruments']:
        row={k:r.get(k) for k in ['symbol','contract','candle_timestamp','close','rsi','relative_volume','positioning']}
        row.update({f'{m}m trend':v['trend'] for m,v in r['timeframes'].items()})
        rows.append(row)
    sector=st.selectbox('Sector filter',['All']+sorted({r['group'] for r in snapshot['instruments']}))
    search=st.text_input('Search symbol or contract').upper()
    kind=st.radio('Contract size',['All','Standard','Micro'],horizontal=True)
    from live_market.futures.futures_commentary import PAIRS
    allowed={r['symbol'] for r in snapshot['instruments'] if (sector=='All' or r['group']==sector) and (kind=='All' or (r['symbol'] in PAIRS)==(kind=='Micro')) and (not search or search in (r['symbol']+' '+str(r['contract'])).upper())}
    df=pd.DataFrame([r for r in rows if r['symbol'] in allowed])
    if not df.empty:
        def color(v): return {'Bullish':'background-color:#14532d;color:white','Bearish':'background-color:#7f1d1d;color:white','Sideways':'background-color:#713f12;color:white'}.get(v,'')
        trendcols=[c for c in df if c.endswith('trend')]
        st.dataframe(df.style.format({'close':'{:,.3f}','rsi':'{:.2f}','relative_volume':'{:.2f}'},na_rep='N/A').map(color,subset=trendcols),use_container_width=True)
    else: st.info('No matching contracts')
    st.subheader('Market alerts'); st.dataframe(pd.DataFrame(snapshot['alerts']),use_container_width=True)
    st.subheader('Grouped settlement rankings'); st.dataframe(pd.DataFrame([dict(family=g['family'],members=', '.join(g['members']),change=g['representative']['settlement_change_pct']) for g in snapshot['grouped_movements']]))
with tabs[9]:
    scripts=commentary(snapshot)
    st.caption('Historical research only — not broadcast eligible')
    language=st.radio('Language',['English','Telugu'],horizontal=True)
    st.text_area('Narration',scripts[language.lower()],height=350)
    st.download_button('Save narration',scripts[language.lower()],file_name=f'futures_{language.lower()}.txt')
with tabs[10]:
    st.warning('Historical research setups only. No live signals or order execution. Scores are heuristic, not probabilities.')
    mode=st.selectbox('Strategy',['Breakout','EMA20 pullback','EMA50 pullback','Both pullbacks','All strategies'])
    keys={'Breakout':['breakout'],'EMA20 pullback':['pullback20'],'EMA50 pullback':['pullback50'],'Both pullbacks':['pullback20','pullback50'],'All strategies':['breakout','pullback20','pullback50']}[mode]
    setups=[r for r in snapshot.get('strategy_setups',[]) if r['strategy'] in keys]
    st.caption('Counts are strategy setups, not unique contracts. Historical validity window is a research assumption, not live monitoring.')
    if not setups: st.info('Refresh historical intelligence to generate setups.')
    else:
        labels=['BUY','BUY WATCH','WAIT','SELL WATCH','SELL']
        cols=st.columns(5)
        for col,label in zip(cols,labels):
            col.metric(label,sum(r['signal'] in (label,'STRONG '+label) for r in setups))
        df=pd.DataFrame(setups)
        def signal_color(v):
            return 'color:#4ade80' if 'BUY' in str(v) else 'color:#f87171' if 'SELL' in str(v) else ''
        fields=['symbol','strategy','contract','signal','score','coverage','signal_time','trigger','entry','stop','target1','target','target3','risk_per_contract','reason']
        st.dataframe(df.reindex(columns=fields).style.map(signal_color,subset=['signal']),use_container_width=True)
        selected=st.selectbox('Signal diagnostics',range(len(setups)),format_func=lambda i: setups[i]['symbol']+' / '+setups[i]['strategy'])
        row=setups[selected]
        st.write(row['reason'])
        for name,ok in row.get('checks',{}).items():
            st.write(('PASS: ' if ok else 'PENDING: ')+name)
        st.caption('Trigger is a historical support/resistance reference, not an order. Watch states have no entry or targets. Target = 2R; target1 = 1R; target3 = 3R. Excludes costs and slippage.')

        st.write({'historical_valid_until':row.get('valid_until'),'invalidation_reference':row.get('invalidation')})
        if row.get('signal_time'):
            a=next((r['alias'] for r in snapshot['instruments'] if r['symbol']==row['symbol']),None)
            if a:
                bars=load(a); bars['ts']=pd.to_datetime(bars.ts,utc=True)
                end=pd.Timestamp(row['signal_time']); bars=bars[bars.ts+pd.Timedelta(minutes=1)<=end].tail(100)
                if not bars.empty:
                    last=bars.iloc[-1]; bars=bars[(bars.instrument_id==last.instrument_id)&(bars.publisher_id==last.publisher_id)]
                    chart=go.Figure(go.Candlestick(x=bars.ts,open=bars.open,high=bars.high,low=bars.low,close=bars.close))
                    for k in ('trigger','entry','stop','target1','target','target3'):
                        if row.get(k) is not None: chart.add_hline(y=row[k],annotation_text=k)
                    if row.get('entry') is not None and row['signal'] in ('BUY','SELL','STRONG BUY','STRONG SELL'):
                        chart.add_scatter(x=[last.ts],y=[row['entry']],mode='markers+text',text=[row['signal']],textposition='top center',marker=dict(size=14,color='green' if 'BUY' in row['signal'] else 'red',symbol='triangle-up' if 'BUY' in row['signal'] else 'triangle-down'))
                    chart.update_layout(xaxis_rangeslider_visible=False,title='Historical setup reference (not executed fill)')
                    st.plotly_chart(chart,use_container_width=True)
