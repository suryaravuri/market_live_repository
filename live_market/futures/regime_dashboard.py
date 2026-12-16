from pathlib import Path
import pandas as pd
import streamlit as st
st.set_page_config(page_title='Trading Edge | Market Regimes',layout='wide')
st.title('Trading Edge | Market Regime Intelligence')
st.warning('Historical research only. In-sample comparisons; not live signals or portfolio returns.')
root=Path('data/live/futures/backtest/regimes')
if not (root/'comparison.csv').exists(): st.error('Run regime_backtest first.'); st.stop()
p=pd.read_csv(root/'comparison.csv'); r=pd.read_csv(root/'regimes.csv'); t=pd.read_csv(root/'trades.csv')
a,b,c=st.tabs(['Market regimes','Strategy comparison','Trade details'])
with a:
    m=st.selectbox('Minutes',[5,15,60],index=1); st.dataframe(r[r.minutes==m],hide_index=True,use_container_width=True)
with b:
    st.caption('Dollar sums are independent simulations, not shared capital. Blocked counts are evaluated signals, not unique opportunities.')
    st.dataframe(p.groupby('mode')[['trades','net_pnl','blocked_signals']].sum(),use_container_width=True)
    st.bar_chart(p.groupby('mode').net_pnl.sum()); st.dataframe(p,hide_index=True,use_container_width=True)
with c:
    alias=st.selectbox('Instrument',sorted(p.alias.unique())); strategy=st.selectbox('Strategy',sorted(p.strategy.unique())); mode=st.selectbox('Filter',sorted(p['mode'].unique())); d=t[(t.alias==alias)&(t.strategy==strategy)&(t['mode']==mode)].sort_values('exit_time'); st.dataframe(d,hide_index=True,use_container_width=True)
    if not d.empty: st.line_chart(d.set_index('exit_time').net_pnl.cumsum())
