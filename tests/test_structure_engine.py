import pandas as pd
from scanner.production.structure_engine import build_structure

def test_structure_engine_creates_separate_multi_symbol_files(tmp_path,monkeypatch):
    import scanner.production.structure_engine as engine
    monkeypatch.setattr(engine,"SWINGS_DIR",tmp_path/"swings")
    monkeypatch.setattr(engine,"ZONES_DIR",tmp_path/"zones")
    dates=pd.date_range("2025-01-01",periods=30,tz="UTC")
    close=[100,101,102,103,104,105,104,103,102,101,100,99,98,99,100,101,102,103,104,103,102,101,100,99,98,99,100,101,102,103]
    df=pd.DataFrame({"timestamp":dates,"open":close,"high":[x+1 for x in close],
      "low":[x-1 for x in close],"close":close,"volume":[1000]*30})
    zones=build_structure(df,"TEST","1d",window=2)
    assert (tmp_path/"swings"/"TEST_1d_swings.csv").exists()
    assert (tmp_path/"zones"/"TEST_1d_zones.csv").exists()
    assert all(z["EVIDENCE_STATUS"]=="STRUCTURAL_ONLY_NOT_PHASE2E_VALIDATED" for z in zones)
