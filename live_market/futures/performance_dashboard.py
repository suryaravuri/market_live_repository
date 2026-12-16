from pathlib import Path
import pandas as pd
import streamlit as st
st.set_page_config(page_title='Trading Edge Performance Intelligence',layout='wide')
st.title('Trading Edge | Performance Intelligence')
st.warning('Historical research only. Independent simulations; no portfolio margin model or out-of-sample qualification.')
p=Path('data/live/futures/backtest/analytics')
if not (p/'performance_extended.csv').exists(): st.info('Run performance_audit first'); st.stop()
d=pd.read_csv(p/'performance_extended.csv'); a=pd.read_csv(p/'audit.csv'); sides=pd.read_csv(p/'directional.csv'); daily=pd.read_csv(p/'daily.csv')
c=st.columns(3); c[0].metric('Combinations',len(d)); c[1].metric('Trades',int(d.trades.sum())); c[2].metric('Sum of independent P&L',f'${d.net_pnl.sum():,.2f}')
tabs=st.tabs(['Performance','Long / short','Daily P&L (UTC)','Execution audit'])
with tabs[0]: st.dataframe(d.sort_values('mean_r',ascending=False)); st.bar_chart(d.assign(combination=d.alias+' / '+d.strategy).set_index('combination').mean_r)
with tabs[1]: st.dataframe(sides)
with tabs[2]:
    alias=st.selectbox('Instrument',d.alias.unique()); strategy=st.selectbox('Strategy',d.strategy.unique()); q=daily[(daily.alias==alias)&(daily.strategy==strategy)]; st.dataframe(q); st.bar_chart(q.set_index('utc_exit_date').net_pnl)
with tabs[3]: st.dataframe(a); st.caption('Unfilled confirmations are a count difference, not individually logged cancellation events. Export checks do not prove absence of look-ahead bias.')
