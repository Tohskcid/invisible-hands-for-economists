"""Run python3 analysis.py in the packet directory (numpy and pandas)."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parent
data = pd.read_csv(root/'inputs/input-001.csv')
design = pd.read_csv(root/'inputs/input-002.csv')
R = {}
def summary(x):
    x = pd.Series(x).dropna()
    return dict(n=len(x), mean=x.mean(), se=x.std()/np.sqrt(len(x)))
def endpoint(g):
    a = g.pivot_table(index='subject', columns='k', values='y')
    a['I'] = a[list(range(1,6))].mean(axis=1)
    z = {str(c):summary(a[c]) for c in a}
    for c in [1,2,3,4,5,'I']:
        for e in [0,6]:
            z[f'{c}-{e}'] = summary(a[c]-a[e])
    z['all'] = summary(a[list(range(7))].mean(axis=1))
    return z
def regression(g, names, fe=False, logistic=False):
    g = g[['subject','y']+names].dropna()
    X = g[names].to_numpy(float)
    y = g.y.to_numpy()
    if fe:
        X -= g.groupby('subject')[names].transform('mean').to_numpy()
        y = y-g.groupby('subject').y.transform('mean').to_numpy()
    else:
        X=np.column_stack([np.ones(len(g)),X])
        names=['intercept']+names
    if logistic:
        b=np.zeros(X.shape[1])
        for _ in range(60):
            mu=1/(1+np.exp(-X@b))
            bread=np.linalg.pinv(X.T@((mu*(1-mu))[:,None]*X))
            step=bread@X.T@(y-mu)
            b+=step
            if abs(step).max()<1e-10: break
        err=y-1/(1+np.exp(-X@b))
    else:
        b=np.linalg.lstsq(X,y,rcond=None)[0]
        bread=np.linalg.pinv(X.T@X)
        err=y-X@b
    scores=pd.DataFrame(X*err[:,None]).groupby(g.subject.to_numpy()).sum().to_numpy()
    m=len(scores)
    se=np.sqrt(np.diag(bread@scores.T@scores@bread)*m/(m-1))
    return dict(rounds=len(g), people=m, coef=dict(zip(names,b)),se=dict(zip(names,se)))
assert not data.duplicated(['study','subject','round']).any()
for s,col in enumerate(['add4','deduct4','add4','add2','share','add4'],1):
    g=data[data.study==s].copy()
    g['y']=g[col]
    g['k']=np.rint(6*g.p_H).astype(int)
    assert g.y.isin([0,1]).all() and not g.duplicated(['subject','group_no','k']).any()
    out={'pool':endpoint(g)}
    for j,h in g.groupby('group_no'):
        out[str(j)]=endpoint(h)
    R[str(s)]=out
    if s==1: base=g.copy()
g=base.sort_values(['subject','order_of_round']).copy()
g['I']=g.k.between(1,5).astype(float)
g['H']=(g.k==6).astype(float)
g['g2']=(g.group_no==2).astype(float)
g['g3']=(g.group_no==3).astype(float)
g['lag']=g.groupby('subject').y.shift()
g['prevI']=g.groupby('subject').I.shift()
g['prevH']=g.groupby('subject').H.shift()
for i in [1,2]:
    g[f't{i}']=np.log1p(g[f'decision_time_task{i}_in_round'])
terms=['I','H','g2','g3']
history=['order_of_round','lag','prevI','prevH']
R['fits']={}
for name,frame,cols,fe,logit in [
    ('raw',g,terms,False,False),('logit',g,terms,False,True),
    ('common',g[g.lag.notna()],terms,True,False),
    ('history',g,terms+history,True,False),
    ('time',g,terms+history+['t1','t2'],True,False),
    ('personal',g,terms+['female','age','econ','ut','belief_in_just_world'],False,False)]:
    R['fits'][name]=regression(frame,cols,fe,logit)
people=g.groupby('subject').first()
R['time']={c:float(g[c].median()) for c in ['durationinseconds','decision_time_task1_in_round','decision_time_task2_in_round']}
R['perfect']=endpoint(g[g.ut==8])
R['stability']={}
a=g.pivot_table(index='subject',columns='group_no',values='y',aggfunc='sum')
for i,j in [(1,2),(1,3),(2,3)]:
    R['stability'][f'{i}/{j}']=[int(f((a[i]-a[j])).sum()) for f in [lambda x:x<0,lambda x:x==0,lambda x:x>0]]+[a[i].rank().corr(a[j].rank())]
# Correlation of person propensities and within-person departures across pairs.
a=g[g.I==1].pivot_table(index='subject',columns='group_no',values='y')
R['within_spread']=summary(a[1]-a[3])
w=g.groupby(['subject','I']).y.mean().unstack()
R['directions']=dict((str(k),int(v)) for k,v in np.sign(w[1]-w[0]).value_counts().items())
items=[f'belief_in_prob{i}' for i in range(1,6)]
b=people[items]
cls=np.select([(b==4).all(axis=1),(b>=4).all(axis=1),(b<=4).all(axis=1)],['equal','above','below'],default='mixed')
R['belief']={}
for name in np.unique(cls):
    ids=people.index[cls==name]
    R['belief'][name]=endpoint(g[g.subject.isin(ids)&(g.group_no==1)])
    R['belief'][name]['ut']=summary(people.loc[ids,'ut'])
R['belief_items']={}
for k in range(1,6):
    for tag,mask in [('lt',b.iloc[:,k-1]<4),('eq',b.iloc[:,k-1]==4),('gt',b.iloc[:,k-1]>4)]:
        t=g[(g.group_no==1)&g.subject.isin(b.index[mask])].pivot(index='subject',columns='k',values='y')
        R['belief_items'][f'{k}{tag}']=[summary(t[k]-t[e]) for e in [0,6]]
R['scales']={}
for s,frame in data.groupby('study'):
    frame=frame.groupby('subject').first()
    c='belief_in_just_world'+('_old' if s in (4,5) else '')
    ii=[c+str(i) for i in range(1,5)]
    R['scales'][str(s)]={'total':summary(frame[c]),'mismatch':int((frame[c]!=frame[ii].sum(axis=1,min_count=4)).sum()),'range':[frame[c].min(),frame[c].max()]}
# Alternate binary contrast: conditional on discordance, exact paired endpoint vs
# prespecified central p, for which each person supplies one observation per pair.
t=g[g.group_no==1].pivot(index='subject',columns='k',values='y')
R['discordance']={str(e):[int(((t[3]==v)&(t[e]==1-v)).sum()) for v in (0,1)] for e in [0,6]}
z=data[data.study==7].merge(design,on=['batch','round'],suffixes=('_obs',''),validate='many_to_one')
z['hi']=(z.box_add_4%2==z.box1_h%2)
assert (z.hi==(z.conflict==0)).all()
z['click']=(z.box_receive_in_round==z.box_add_4).astype(float).where(z.box_receive_in_round.notna())
assert (z.click.dropna()==z.loc[z.click.notna(),'add4']).all()
z['one']=(z.get_info_in_round==1).astype(float).where(z.get_info_in_round.notna())
def cell(h,c):
    v=h.dropna(subset=[c])
    m=v.groupby('subject')[c].mean()
    f=summary(m)
    f.update(rounds=len(v),raw=v[c].mean(),slots=len(v[['batch','round']].drop_duplicates()),batch=v.groupby('batch')[c].mean().mean())
    return f
def contrasts(h):
    a=h.pivot_table(index='subject',columns='state',values='click')
    return {x+'-'+y:summary(a[x]-a[y]) for x,y in [('high','low'),('high','hidden'),('low','hidden')]}
R['info']={}
for stake,h in z.groupby('payoff_high'):
    o={}
    h=h.copy()
    h['state']=np.select([h.info_condition==2,h.hi],['hidden','high'],default='low')
    fixed=h[h.info_condition!=3]
    for k,v in fixed.groupby('state'): o[k]=cell(v,'click')
    o['paired']=contrasts(fixed)
    for conf,v in fixed[fixed.info_condition==2].groupby('hi'): o['hidden'+str(conf)]=cell(v,'click')
    v=h[h.info_condition==3]
    o['request']=cell(v,'one')
    o['elective']=cell(v,'click')
    o['coded']=cell(v,'add4')
    for k,sub in v.dropna(subset=['one']).groupby(['one','hi']):o[str(k)]=cell(sub,'click')
    R['info'][str(int(stake))]=o
v=z[z.info_condition==3]
R['request']=cell(v,'one')
R['request_dist']={str(k):int(n) for k,n in v.groupby('subject').one.mean().value_counts().items()}
R['coverage']={str(int(k)):v.get_info_in_round.value_counts().to_dict() for k,v in v.groupby('payoff_high')}
# Complementary comparisons on the scale of paired probability differences.
R['replications']={}
for j in [1,2,3]:
    a=g[g.group_no==j].pivot(index='subject',columns='k',values='y')
    m=a[[1,2,3,4,5]].mean(axis=1)
    R['replications'][str(j)]={str(e):dict((str(k),int(v)) for k,v in np.sign(m-a[e]).value_counts().items()) for e in [0,6]}
dips=[]
for j,v in g.groupby('group_no'):
    a=v.pivot(index='subject',columns='k',values='y')
    m=a[[1,2,3,4,5]].mean(axis=1)
    dips.append(pd.DataFrame({'strict':(m<a[0])&(m<a[6]),'weak':(m<=a[0])&(m<=a[6])}))
R['dip_counts']={c:pd.concat([d[c] for d in dips],axis=1).sum(axis=1).value_counts().sort_index().to_dict() for c in dips[0]}
between=g.groupby('subject').agg(y=('y','mean'),subject=('subject','first'),t1=('t1','mean'),t2=('t2','mean')).reset_index(drop=True)
R['fits']['between_time']=regression(between,['t1','t2'])
R['fits']['pooled_history']=regression(g,terms+history)
R['firstround']=summary(g[g.order_of_round==1].y)
R['matched6']={}
v=data[data.study==6].copy()
v['y']=v.add4
v['k']=np.rint(6*v.p_H).astype(int)
for tag,sub in [('upper',v[v.group_no<=3]),('lower',v[v.group_no>3])]:
    R['matched6'][tag]=endpoint(sub)
R['central']={}
for j,v in g[g.k==3].groupby('group_no'):
    R['central'][str(int(j))]=summary(v.y)
R['history_split']={}
for tag,sub in [('early',g[g.order_of_round<=10]),('late',g[g.order_of_round>10])]:
    R['history_split'][tag]=regression(sub,terms)
for a,b in [('info_condition_obs','info_condition'),('payoff_high_obs','payoff_high'),('round_design_id_obs','round_design_id')]:
    assert (z[a]==z[b]).all()
R['batch_contrasts']={}
for stake,h in z[z.info_condition==1].groupby('payoff_high'):
    cells=h.groupby(['batch','hi']).click.mean().unstack()
    R['batch_contrasts'][str(int(stake))]=summary((cells[True]-cells[False]).dropna()) if (cells[True]-cells[False]).count()>1 else {'n':1,'mean':(cells[True]-cells[False]).mean(),'se':None}
R['visible_hidden_matched']={}
for stake,h in z[z.info_condition!=3].groupby('payoff_high'):
    o={}
    for hi,v in h.groupby('hi'):
        t=v.pivot_table(index='subject',columns='info_condition',values='click')
        o[str(hi)]=summary(t[1]-t[2])
    R['visible_hidden_matched'][str(int(stake))]=o
# Compare independent study samples at matched menu compositions.
R['between_study']={}
for label,other in [('open',R['3']['pool']),('early',R['4']['pool']),('partner',R['matched6']['upper'])]:
    R['between_study'][label]={k:{'difference':other[k]['mean']-R['1']['pool'][k]['mean'],
        'se':np.hypot(other[k]['se'],R['1']['pool'][k]['se'])} for k in ['I-0','I-6','I']}
# Prior exposure to both certain payoffs of this particular menu.
previous=g.groupby(['subject','group_no'])
for e in (0,6):
    g['seen'+str(e)]=previous.k.transform(lambda x:(x==e).cumsum().shift(fill_value=0))
g['both']=((g.seen0>0)&(g.seen6>0)).astype(float)
R['exposure']=regression(g[g.I==1],['g2','g3','order_of_round','both'],fe=True)
R['exposure']['exposed_rounds']=int(g.loc[g.I==1,'both'].sum())
h=z[(z.info_condition==1)&(z.payoff_high==15)]
a=h.groupby('subject').agg(high=('hi','mean'),rate=('click','mean'))
R['disjoint15']={str(e):summary(a.loc[a.high==e,'rate']) for e in (0,1)}
# Exact binomial test on discordances conditional on their total.
from math import comb
R['discordance_p']={k:min(1,2*sum(comb(sum(v),j) for j in range(min(v)+1))/2**sum(v)) for k,v in R['discordance'].items()}
def convert(x):
    if isinstance(x,np.integer): return int(x)
    if isinstance(x,np.floating): return float(x)
    raise TypeError(str(x))
(root/'results.json').write_text(json.dumps(R,default=convert,allow_nan=False,indent=1)+'\n')
