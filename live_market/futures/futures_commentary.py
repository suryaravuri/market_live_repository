PAIRS=dict(zip('MES MNQ MYM M2K MGC SIL MCL MNG'.split(),'ES NQ YM RTY GC SI CL NG'.split()))
TE=dict(zip('ES NQ YM RTY GC SI CL NG'.split(),['ఎస్ అండ్ పీ 500','నాస్‌డాక్ 100','డౌ జోన్స్','రస్సెల్ 2000','బంగారం','వెండి','క్రూడాయిల్','నేచురల్ గ్యాస్']))

def grouped_rankings(ranked):
    groups={}
    for r in ranked:
        key=PAIRS.get(r['symbol'],r['symbol'])
        groups.setdefault(key,[]).append(r)
    result=[]
    for key,rows in groups.items():
        representative=next((r for r in rows if r['symbol']==key),rows[0])
        result.append(dict(family=key,representative=representative,members=[r['symbol'] for r in rows]))
    return sorted(result,key=lambda g:abs(g['representative']['settlement_change_pct']),reverse=True)

def commentary(summary):
    date=(summary['ranking_report_date'] or '')[:10]
    en=[f'Welcome to Trading Edge. Historical US futures research for {date or "an unavailable reporting date"}. These are not live prices.']
    te=[f'ట్రేడింగ్ ఎడ్జ్‌కు స్వాగతం. {date or "తేదీ అందుబాటులో లేదు"} నాటి అమెరికా ఫ్యూచర్స్ చారిత్రక విశ్లేషణ. ఇవి ప్రత్యక్ష ధరలు కావు.']
    selected=summary['grouped_movements'][:5]
    positive=next((g for g in summary['grouped_movements'] if g['representative']['settlement_change_pct']>0),None)
    if positive and positive not in selected: selected=selected+[positive]
    for g in selected:
        r=g['representative']; change=r['settlement_change_pct']; name=r['name']; tn=TE[g['family']]
        if r['symbol'] in PAIRS: tn='మైక్రో '+tn
        direction='rose' if change>0 else 'fell' if change<0 else 'was unchanged'
        td='పెరిగింది' if change>0 else 'తగ్గింది' if change<0 else 'మారలేదు'
        a=f'{name} futures settlement {direction} by {abs(change):.2f} percent.'
        b=f'{tn} ఫ్యూచర్స్ సెటిల్మెంట్ ధర {abs(change):.2f} శాతం {td}.'
        oi=r['oi_change']
        if oi is not None:
            a+=f' Open interest changed by {oi:+,.0f} contracts for {r["contract"]}.'
            b+=f' {r["contract"]} కాంట్రాక్ట్ ఓపెన్ ఇంటరెస్ట్ మార్పు {oi:+,.0f} కాంట్రాక్టులు.'
        else:
            a+=' Daily open interest change is unavailable.'; b+=' రోజువారీ ఓపెన్ ఇంటరెస్ట్ మార్పు అందుబాటులో లేదు.'
        t=r['trend']; translated={'Bullish':'బుల్లిష్','Bearish':'బేరిష్','Sideways':'సైడ్‌వేస్','Unavailable':'అందుబాటులో లేదు'}[t]
        a+=f' The latest historical one-minute technical trend was {t.lower()}.'
        b+=f' చివరి చారిత్రక ఒక నిమిషం టెక్నికల్ ట్రెండ్ {translated}.'
        en.append(a); te.append(b)
    for r in summary.get('trade_setups',[]):
        if r['signal']!='WAIT' and r['symbol'] not in PAIRS:
            en.append(f"{r['symbol']}: historical {r['signal']} research setup, score {r['score']}. Not a live entry.")
            te.append(f"{r['symbol']}: చారిత్రక {r['signal']} పరిశోధన సంకేతం, స్కోరు {r['score']}. ఇది ప్రత్యక్ష ట్రేడ్ సంకేతం కాదు.")
    for r in summary.get('strategy_setups',[]):
        if r['strategy']!='breakout' and r['signal']!='WAIT' and r['symbol'] not in PAIRS:
            en.append(f"{r['symbol']}: historical {r['strategy']} {r['signal']}; not a live entry.")
            te.append(f"{r['symbol']}: చారిత్రక {r['strategy']} {r['signal']}; ఇది ప్రత్యక్ష ట్రేడ్ సంకేతం కాదు.")
    en.append('Historical research only. Not a trading recommendation.'); te.append('ఇది చారిత్రక పరిశోధన మాత్రమే. ట్రేడింగ్ సిఫార్సు కాదు.')
    return dict(english='\n\n'.join(en),telugu='\n\n'.join(te))
