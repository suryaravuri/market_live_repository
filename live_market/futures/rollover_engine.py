def transitions(d):
    d=d.sort_values('ts').copy()
    if d.empty: return d
    change=d[['publisher_id','instrument_id']].ne(d[['publisher_id','instrument_id']].shift()).any(axis=1)
    change.iloc[0]=False
    return d.loc[change,['ts','publisher_id','instrument_id']]
