import json
from pathlib import Path
import sys
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh
sys.path.insert(0,str(Path(__file__).resolve().parent))
from options_scanner import scan
from strategy_engine import payoff
ROOT=Path(__file__).resolve().parents[2]/'data/live/options'
st.set_page_config(page_title='Trading Edge Options',page_icon='📈',layout='wide')
st.markdown('''<style>.stApp{background:#080f1c;color:#f1f5f9}[data-testid="stMetric"]{background:#111c2e;border:1px solid #263449;border-radius:12px;padding:16px}[data-testid="stSidebar"]{background:#111c2e}</style>''',unsafe_allow_html=True)
st_autorefresh(interval=10000,key='options_refresh')
st.title('TRADING EDGE | OPTIONS')
st.caption('US options research terminal • No order execution')
files=sorted(ROOT.glob('*_latest.json'))
if not files:
    st.warning('Waiting for options snapshots'); st.stop()
path=st.sidebar.selectbox('Underlying',files,format_func=lambda p:p.name.replace('_latest.json',''))
try:
    p=json.loads(path.read_text(encoding='utf-8')); df=pd.DataFrame(p['contracts']); spot=float(p['spot'])
except (OSError,ValueError,KeyError,TypeError) as e:
    st.error(f'Snapshot unavailable: {e}'); st.stop()
if df.empty:
    st.warning('No contracts'); st.stop()
now=pd.Timestamp.now(tz='UTC')
def age(v):
    t=pd.to_datetime(v,utc=True,errors='coerce'); return (now-t).total_seconds() if pd.notna(t) else float('nan')
def fmt(v):
    return 'N/A' if v is None or pd.isna(v) else f'{v:,.2f}'
for c in ['bid','ask','mid','spread_pct','open_interest','iv','delta','gamma','theta','vega','last','multiplier','volume','intrinsic','extrinsic','strike']:
    df[c]=pd.to_numeric(df.get(c,pd.Series(index=df.index,dtype=float)),errors='coerce')
df['quote_age']=df.quote_timestamp.map(age)
df['iv_pct']=df.iv*100
st.warning(f"Research only | Options feed: {p.get('feed')} | Stock feed: {p.get('stock_feed')} | Indicative quotes are not executable prices. OI is reported separately from quotes.")
st.caption(f"Snapshot: {p.get('generated_at')} | Underlying trade: {p.get('spot_timestamp')} | Session: {p.get('market_session','unknown')}")
if not 0<=age(p.get('spot_timestamp'))<=180: st.warning('Underlying trade is stale or timestamp unavailable.')
expiry=st.sidebar.selectbox('Expiration',sorted(df.expiration.unique()))
e=df[df.expiration==expiry].copy(); m=p.get('expiry_metrics',{}).get(expiry,{})
a,b,c,d=st.columns(4); a.metric('Underlying reference',f'${spot:,.2f}'); b.metric('Collected contracts',len(df)); c.metric('Strict PCR',fmt(m.get('pcr'))); d.metric('Strict max pain',fmt(m.get('max_pain')))
a,b,c,d=st.columns(4); a.metric('Full discovered OI %',fmt(m.get('oi_coverage_pct'))); b.metric('Call OI %',fmt(m.get('call_coverage_pct'))); c.metric('Put OI %',fmt(m.get('put_coverage_pct'))); d.metric('Partial PCR',fmt(m.get('partial_pcr')))
st.caption(f"Partial max pain: {fmt(m.get('partial_max_pain'))} | OI dates: {m.get('oi_dates')} | {m.get('scope','Unknown scope')}")
if not m.get('oi_complete'): st.info('Incomplete OI: missing values are not zero. Partial metrics are estimates when available.')
band=st.sidebar.slider('Strike distance from reference (%)',1,20,5)
f=e[e.strike.between(spot*(1-band/100),spot*(1+band/100))].copy()
if f.empty: st.warning('No contracts in selected strike range'); st.stop()
tabs=st.tabs(['Option chain','OI & IV','Greeks','Quote scanner','Payoff simulator','Data quality'])
with tabs[0]:
    cols=['strike','bid','ask','mid','last','iv_pct','delta','open_interest','spread_pct','quote_age']
    left,right=st.columns(2)
    for panel,kind in [(left,'call'),(right,'put')]:
        with panel:
            st.subheader(kind.title()+'s'); st.dataframe(f[f.type==kind][cols].sort_values('strike'),hide_index=True,use_container_width=True)
with tabs[1]:
    st.caption('Selected strike range only; missing OI omitted, not zero. Dates may differ.')
    st.plotly_chart(px.bar(f.dropna(subset=['open_interest']),x='strike',y='open_interest',color='type',barmode='group',template='plotly_dark'),use_container_width=True)
    st.plotly_chart(px.scatter(f.dropna(subset=['iv_pct']),x='strike',y='iv_pct',color='type',template='plotly_dark',labels={'iv_pct':'IV (%)'}),use_container_width=True)
with tabs[2]:
    greek=st.selectbox('Greek',['delta','gamma','theta','vega']); st.plotly_chart(px.scatter(f.dropna(subset=[greek]),x='strike',y=greek,color='type',template='plotly_dark'),use_container_width=True)
with tabs[3]:
    spread=st.slider('Maximum spread (%)',0.1,30.0,5.0); oi=st.number_input('Minimum reported OI',0,1000000,0); max_age=st.number_input('Maximum quote age (seconds)',1,3600,180)
    found=scan(f,spread,oi,max_age); st.caption('Quote-quality screen only; OI may be stale. No trade recommendation.'); st.dataframe(found[['contract','type','strike','bid','ask','spread_pct','open_interest','open_interest_date','quote_age']],hide_index=True,use_container_width=True)
    if found.empty: st.info('No contracts meet the filters. Stale quotes are excluded.')
with tabs[4]:
    st.caption('Hypothetical long option at expiration; assumes standard deliverable, excludes fees and early exercise. Verify contract terms.')
    eligible=f[(f.ask>0)&(f.multiplier==100)&(f.bid>=0)&(f.ask>=f.bid)]
    if eligible.empty: st.info('No usable standard-size quote');
    else:
        name=st.selectbox('Contract',eligible.contract.tolist()); r=eligible[eligible.contract==name].iloc[0]
        premium=st.number_input('Hypothetical premium per share',min_value=0.0,value=float(r.ask),format='%.3f',key='premium_'+name); qty=st.number_input('Contracts',1,100,1)
        prices=sorted(set([0.,float(r.strike),spot*2]+[spot*2*i/200 for i in range(201)])); result=payoff(r.type,r.strike,premium,r.multiplier,qty,prices)
        a,b,c=st.columns(3); a.metric('Maximum loss',fmt(result['max_loss'])); b.metric('Maximum profit','Unlimited' if result['max_profit'] is None else fmt(result['max_profit'])); c.metric('Breakeven',fmt(result['breakeven']) if result['breakeven']>=0 else 'None at nonnegative price')
        fig=go.Figure(go.Scatter(x=prices,y=result['pnl'])); fig.add_hline(y=0); fig.update_layout(template='plotly_dark',xaxis_title='Underlying at expiration ($)',yaxis_title='Profit / loss ($)'); st.plotly_chart(fig,use_container_width=True)
with tabs[5]:
    st.dataframe(pd.DataFrame([dict(expiration=k,**v) for k,v in p.get('expiry_metrics',{}).items()]),hide_index=True,use_container_width=True)
    st.write({'selected_expiry_contracts':len(e),'recent_quotes_180s':int(e.quote_age.between(0,180).sum()),'missing_oi':int(e.open_interest.isna().sum()),'missing_iv':int(e.iv.isna().sum()),'volume_available':int(e.volume.notna().sum())})
    st.caption('Snapshot matching does not establish freshness. Broadcast eligibility is not established.')
