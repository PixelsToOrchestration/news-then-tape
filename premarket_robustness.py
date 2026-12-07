import sys; sys.path.insert(0,'.')
import numpy as np, pandas as pd, premarket_research as pr
f=pr.load(); dn=f[f.gap<=-0.01].copy()
dn["ret"]=[pr.sim_row(r,"D") for r in dn.itertuples()]
for nm,sub in [("D bear",dn[dn.bull==False]),("D bull",dn[dn.bull==True])]:
    s=sub.dropna(subset=["ret"])
    d=s.groupby("date").ret.mean()
    print(nm,"trades",len(s),"days",len(d),"day-mean %.2f%%"%(d.mean()*100),"day-t %.1f"%(d.mean()/d.std()*np.sqrt(len(d))),"day win %.0f%%"%(100*(d>0).mean()))
    m=s.groupby(s.date.dt.to_period("M")).ret.agg(["count","mean"]); print(m.to_string())
    # first-signal-only per day (like a capped sleeve: 1-2 trades/day)
    one=s.sort_values(["date","gap"]).groupby("date").head(2)
    print(" capped 2/day:",len(one),"avg %.2f%%"%(one.ret.mean()*100),"t %.1f"%(one.ret.mean()/one.ret.std()*np.sqrt(len(one))))
    ex=s[~((s.date>="2025-04-01")&(s.date<"2025-05-01"))]
    print(" excl Apr-2025:",len(ex),"avg %.2f%%"%(ex.ret.mean()*100))
