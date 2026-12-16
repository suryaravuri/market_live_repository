def heatmap(rows):
    # Individual contracts, not a weighted market index.
    return {g:[dict(symbol=r['symbol'],change=r['settlement_change_pct'],report_date=r['report_date']) for r in rows if r['group']==g] for g in sorted({r['group'] for r in rows})}
