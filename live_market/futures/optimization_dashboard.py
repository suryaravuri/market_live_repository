import pandas as pd
import streamlit as st
from pathlib import Path
st.set_page_config(page_title='Strategy Optimization',layout='wide'); st.title('Trading Edge | Strategy Optimization')
st.warning('Exploratory in-sample research only. No live qualification or portfolio simulation.')
p=Path('data/live/futures/backtest/optimization/comparison.csv')
if not p.exists(): st.info('Run strategy_optimizer first.'); st.stop()
d=pd.read_csv(p); alias=st.selectbox('Instrument',sorted(d.alias.unique())); strategy=st.selectbox('Strategy',sorted(d.strategy.unique())); mode=st.selectbox('Regime',sorted(d['mode'].unique())); f=d[(d.alias==alias)&(d.strategy==strategy)&(d['mode']==mode)].copy(); control=f[f.configuration=='control'];
if not control.empty: f['pnl_change_vs_control']=f.net_pnl-control.iloc[0].net_pnl
st.dataframe(f.sort_values('mean_r',ascending=False),hide_index=True); st.bar_chart(f.set_index('configuration').net_pnl); st.caption('One-factor sensitivity, not a jointly optimized parameter set. Small samples and multiple testing can create misleading winners.')
