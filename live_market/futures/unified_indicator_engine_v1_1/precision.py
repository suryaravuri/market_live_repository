import math
from decimal import Decimal, localcontext

def stable(values):
    x=list(map(float,values)); anchor=x[0]; d=[v-anchor for v in x]; m=math.fsum(d)/len(d); s=math.sqrt(math.fsum((v-m)**2 for v in d)/len(d)); return anchor+m,anchor+(m+2*s),anchor+(m-2*s)

def decimal_reference(values):
    with localcontext() as ctx:
        ctx.prec=60
        x=list(map(lambda v:Decimal.from_float(float(v)),values)); m=sum(x)/len(x); s=(sum((v-m)**2 for v in x)/len(x)).sqrt(); return tuple(map(float,(m,m+2*s,m-2*s)))

def investigate():
    import pandas as pd
    results={}
    for base in (100.,40000.,100000000.):
        x=[base+math.sin(i*.17)*.01 for i in range(4000)]; p=pd.Series(x); m=p.rolling(20).mean(); s=p.rolling(20).std(ddof=0); errors=[0.,0.,0.]; counts=[0,0,0]
        for i in range(19,len(x)):
            w=x[i-19:i+1]; ref=decimal_reference(w); oldm=math.fsum(w)/20; olds=math.sqrt(math.fsum((v-oldm)**2 for v in w)/20)
            for j,a in enumerate(((m[i],m[i]+2*s[i],m[i]-2*s[i]),(oldm,oldm+2*olds,oldm-2*olds),stable(w))):
                e=max(abs(u-v) for u,v in zip(a,ref));errors[j]=float(max(errors[j],e));counts[j]+=int(e>1e-8)
        results[str(base)]={'methods':['pandas','v1_centered','v1_1_shifted'],'max_error':errors,'windows_over_1e_8':counts}
    return results
