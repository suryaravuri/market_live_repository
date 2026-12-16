from pathlib import Path
import pandas as pd
import streamlit as st
st.set_page_config(page_title='Trading Edge Backtesting',layout='wide')
st.title('Trading Edge | Historical Backtesting')
st.warning('Research simulation only. Independent accounts; no margin model. Not live signals.')
p=Path('data/live/futures/backtest')
if not (p/'performance.csv').exists(): st.info('Run backtest_engine first'); st.stop()
d=pd.read_csv(p/'performance.csv'); t=pd.read_csv(p/'trades.csv'); st.dataframe(d,use_container_width=True)
a=st.selectbox('Instrument',d.alias.unique()); s=st.selectbox('Strategy',d.strategy.unique()); q=t[(t.alias==a)&(t.strategy==s)].sort_values('exit_time'); st.dataframe(q,use_container_width=True)
if len(q): st.line_chart(q.assign(cumulative_net_pnl=q.net_pnl.cumsum()).set_index('exit_time').cumulative_net_pnl)
st.download_button('Export trades', (p/'trades.csv').read_bytes(),'trades.csv')
