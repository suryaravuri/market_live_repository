"""Multi-symbol swing/zone structure output kept separate from frozen Phase 2 validation."""
from pathlib import Path
import pandas as pd
from config.settings import PROJECT_ROOT
SWINGS_DIR=PROJECT_ROOT/"data"/"production_structure"/"swings"
ZONES_DIR=PROJECT_ROOT/"data"/"production_structure"/"zones"
def detect_swings(df,window=5):
    d=df.copy().reset_index(drop=True)
    d["SWING_HIGH"]=False; d["SWING_LOW"]=False
    for i in range(window,len(d)-window):
        if d.loc[i,"high"]>d.loc[i-window:i-1,"high"].max() and d.loc[i,"high"]>d.loc[i+1:i+window,"high"].max():
            d.loc[i,"SWING_HIGH"]=True
        if d.loc[i,"low"]<d.loc[i-window:i-1,"low"].min() and d.loc[i,"low"]<d.loc[i+1:i+window,"low"].min():
            d.loc[i,"SWING_LOW"]=True
    return d
def _cluster(points,kind,symbol,timeframe,tolerance=0.003):
    if not points: return []
    points=sorted(points,key=lambda x:x["price"])
    clusters=[]; cluster=[]; anchor=None
    for point in points:
        price=point["price"]
        if anchor is None or abs(price-anchor)/abs(anchor)<=tolerance:
            cluster.append(point)
            if anchor is None: anchor=price
        else:
            clusters.append(cluster); cluster=[point]; anchor=price
    if cluster: clusters.append(cluster)
    output=[]
    for i,c in enumerate(clusters,1):
        vals=[x["price"] for x in c]; mid=sum(vals)/len(vals); pad=mid*tolerance/2
        touches=len(vals); strength="Strong" if touches>=5 else "Moderate" if touches>=3 else "Weak"
        output.append({"SYMBOL":symbol,"TIMEFRAME":timeframe,"ZONE_ID":f"{symbol}_{timeframe}_{kind}_{i:03d}",
            "ZONE_TYPE":kind,"ZONE_LOWER":min(vals)-pad,"ZONE_UPPER":max(vals)+pad,"ZONE_MID":mid,
            "TOUCH_COUNT":touches,"STRENGTH":strength,"EVIDENCE_STATUS":"STRUCTURAL_ONLY_NOT_PHASE2E_VALIDATED"})
    return output
def build_structure(df,symbol,timeframe,window=5):
    d=detect_swings(df,window)
    ts="timestamp" if "timestamp" in d.columns else None
    highs=[{"price":float(r.high)} for r in d[d.SWING_HIGH].itertuples()]
    lows=[{"price":float(r.low)} for r in d[d.SWING_LOW].itertuples()]
    zones=_cluster(highs,"RESISTANCE",symbol,timeframe)+_cluster(lows,"SUPPORT",symbol,timeframe)
    SWINGS_DIR.mkdir(parents=True,exist_ok=True); ZONES_DIR.mkdir(parents=True,exist_ok=True)
    d.to_csv(SWINGS_DIR/f"{symbol}_{timeframe}_swings.csv",index=False)
    pd.DataFrame(zones,columns=["SYMBOL","TIMEFRAME","ZONE_ID","ZONE_TYPE","ZONE_LOWER","ZONE_UPPER","ZONE_MID","TOUCH_COUNT","STRENGTH","EVIDENCE_STATUS"]).to_csv(
        ZONES_DIR/f"{symbol}_{timeframe}_zones.csv",index=False)
    return zones
