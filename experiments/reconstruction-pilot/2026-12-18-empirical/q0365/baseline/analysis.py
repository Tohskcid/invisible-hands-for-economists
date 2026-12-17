"""Run python3 analysis.py in the packet directory. Requires numpy and pandas."""
from pathlib import Path
import json
from itertools import combinations
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parent
df = pd.read_csv(root / 'inputs/input-001.csv')
assign = pd.read_csv(root / 'inputs/input-002.csv')
results = {}
outcomes = ['add4', 'deduct4', 'add4', 'add2', 'share', 'add4', 'add4']

def stat(v):
    v = pd.Series(v).dropna()
    return [len(v), float(v.mean()), float(v.std()/np.sqrt(len(v)))]

def person(x):
    return x.groupby('subject').y.mean()

def profile(x):
    a = x.pivot_table(index='subject',columns='n',values='y')
    m = a.loc[:,1:5].mean(axis=1)
    return {'grid':a.mean().tolist(),'interior':stat(m),
            'low':stat(m-a[0]),'high':stat(m-a[6]),
            'each_low':[stat(a[j]-a[0]) for j in range(1,6)],
            'each_high':[stat(a[j]-a[6]) for j in range(1,6)]}

def model(x, cols, logit=False):
    x=x.dropna(subset=cols+['y']).copy()
    cols=[c for c in cols if x[c].nunique()>1]
    X=np.column_stack([np.ones(len(x)),x[cols]])
    y=x.y.to_numpy()
    if logit:
        b=np.zeros(X.shape[1])
        for _ in range(80):
            f=1/(1+np.exp(-np.clip(X@b,-35,35)))
            h=X.T@((f*(1-f))[:,None]*X)
            step=np.linalg.solve(h,X.T@(y-f))
            b+=step
            if max(abs(step))<1e-9: break
        assert max(abs(step))<1e-9
    else:
        b=np.linalg.lstsq(X,y,rcond=None)[0]
        f=X@b
        h=X.T@X
    scores=pd.DataFrame((y-f)[:,None]*X).groupby(x.subject.to_numpy()).sum().to_numpy()
    G,K=scores.shape
    inv=np.linalg.inv(h)
    se=np.sqrt(np.diag(inv@scores.T@scores@inv)*G/(G-1)*(len(x)-1)/(len(x)-K))
    contrasts={}
    for first,second in [('I','H'),('high','low')]:
        if first in cols and second in cols:
            c=np.zeros(K)
            c[cols.index(first)+1]=1
            c[cols.index(second)+1]=-1
            contrasts[first+'-'+second]=[float(c@b),float(np.linalg.norm(scores@inv@c)*np.sqrt(G/(G-1)*(len(x)-1)/(len(x)-K)))]
    return {'contrasts':contrasts,'rows':len(x),'people':G,'coef_se':dict(zip(['constant']+cols,np.stack([b,se],axis=1).tolist()))}

for s,x in df.groupby('study'):
    x=x.copy()
    x['y']=x[outcomes[s-1]]
    assert not x.duplicated(['subject','round']).any() and x.y.isin([0,1]).all()
    assert x.groupby('subject').size().eq(42 if s==6 else (27 if s==7 else 21)).all()
    assert not x.duplicated(['subject','order_of_round']).any()
    a=x.drop_duplicates('subject')
    r=results[str(s)]={'rows':len(x),'people':len(a),'overall':stat(person(x)),
                       'median_session':float(a.durationinseconds.median())}
    form='belief_in_just_world'+('_old' if s in (4,5) else '')
    items=a[[form+str(j) for j in range(1,5)]]
    r['scale']=[int(a[form].count()),int((items.sum(axis=1,min_count=4)!=a[form]).sum()),stat(a[form])]
    if s==7:
        x=x.merge(assign,on=['batch','round'],validate='many_to_one',suffixes=('','_design'))
        for c in ['round_design_id','payoff_high','payoff_low','info_condition']:
            assert x[c].eq(x[c+'_design']).all()
        x['aligned']=x[[f'box{j}_h' for j in (1,2,3)]].eq(x.box_add_4,axis=0).any(axis=1)
        assert x.aligned.eq(1-x.conflict).all()
        valid=x.box_receive_in_round.notna()
        assert x[valid].y.eq(x[valid].box_receive_in_round.eq(x[valid].box_add_4)).all()
        r['info']={}
        for h,z in x.groupby('payoff_high'):
            out={}
            for label,mask in {'high':(z.info_condition==1)&z.aligned,'low':(z.info_condition==1)&~z.aligned,'hidden':z.info_condition==2,'choice':z.info_condition==3,'code1':z.get_info_in_round==1,'code2':z.get_info_in_round==2}.items():
                t=z[mask]
                out[label]=[len(t),int(t.y.sum()),int(t.box_receive_in_round.count())]
            t=z[z.info_condition<3].copy()
            t['high']=((t.info_condition==1)&t.aligned).astype(float)
            t['low']=((t.info_condition==1)&~t.aligned).astype(float)
            v=t.copy()
            v['batch2']=(v.batch==2).astype(float)
            v['batch3']=(v.batch==3).astype(float)
            out['batch_fit']=model(v,['high','low','batch2','batch3'])
            out['fit']=model(t,['high','low'])
            r['info'][str(h)]=out
        t=x[x.info_condition==3].copy()
        t['one']=(t.get_info_in_round==1).where(t.get_info_in_round.notna()).astype(float)
        freq=t.groupby('subject').one.agg(['sum','count','mean'])
        r['elective_conditional']={}
        for (h,code,align),v in t.dropna(subset=['one']).groupby(['payoff_high','get_info_in_round','aligned']):
            r['elective_conditional'][f'{h}-{int(code)}-{int(align)}']=[len(v),int(v.y.sum())]
        r['request']={'coverage':freq['count'].value_counts().to_dict(),'person':stat(freq['mean']),
                      'always_never':[int((freq['mean']==j).sum()) for j in (1,0)]}
        continue
    x['n']=(6*x.p_H).round().astype(int)
    x['I']=x.n.between(1,5).astype(int)
    x['H']=(x.n==6).astype(int)
    assert not x.duplicated(['subject','group_no','n']).any()
    r['pairs']={str(g):profile(z) for g,z in x.groupby('group_no')}
    r['pooled']=profile(x)
    r['pair_diffs']={}
    for i,j in combinations(sorted(x.group_no.unique()),2):
        t=x[x.I==1]
        r['pair_diffs'][f'{i:g}-{j:g}']=stat(person(t[t.group_no==i])-person(t[t.group_no==j]))
    time='decision_time_task_in_round' if s==5 else 'decision_time_task2_in_round'
    x=x.sort_values(['subject','order_of_round'])
    x['lag']=x.groupby('subject').y.shift()
    x['lagI']=x.groupby('subject').I.shift()
    x['logtime']=np.log1p(x[time])
    x['logsession']=np.log1p(x.durationinseconds)
    base=['I','H']
    pair=[]
    for g in sorted(x.group_no.unique())[1:]:
        c=f'pair{int(g)}'
        x[c]=(x.group_no==g).astype(float)
        pair.append(c)
    history=base+pair+['order_of_round','lag','lagI']
    controls=history+['logtime','logsession','ut','female','age',('fass_or_biz' if s in (4,5) else 'econ'),'no_religion',form]
    common=x.dropna(subset=controls)
    r['models']={k:model(z,c,b) for k,z,c,b in [
        ('raw',x,base,False),('history',x,history,False),('adjusted',common,controls,False),
        ('common_raw',common,base,False),('common_history',common,history,False),('logit',x,base+pair,True)]}
    if s==1:
        x['seenI']=x.groupby('subject').I.cumsum()-x.I
        x['firstI']=x.groupby('subject').I.transform('first')
        r['history_extra']=model(x,['I','H']+pair+['order_of_round','seenI','firstI'])
        x['logfirst']=np.log1p(x.decision_time_task1_in_round)
        r['timed']=model(x,controls+['logfirst'])
        r['individual']={}
        for label,z in [('pooled',x)]+[(str(int(g)),v) for g,v in x.groupby('group_no')]:
            t=z.pivot_table(index='subject',columns='n',values='y')
            v=t.loc[:,1:5].mean(axis=1)
            r['individual'][label]=[int((v<t[[0,6]].min(axis=1)-1e-9).sum()),int((v>t[[0,6]].max(axis=1)+1e-9).sum()),int(((t[0]==1)&(t[6]==1)&(v<1)).sum())]
        x['mean10']=(x.payoff_low+(x.n/6)*(x.payoff_high-x.payoff_low)-20)/10
        x['sd10']=(x.payoff_high-x.payoff_low)*np.sqrt((x.n/6)*(1-x.n/6))/10
        r['level_risk']=model(x,['mean10','I','sd10'])
        r['certain_level']=model(x[x.I==0],['mean10'])
        r['timing']=[float(x[c].median()) for c in ('decision_time_task1_in_round',time)]
        rates=x[x.I==1].pivot_table(index='subject',columns='group_no',values='y')
        r['ties']={}
        for i,j in combinations(rates.columns,2):
            diff=rates[i]-rates[j]
            r['ties'][f'{i:g}-{j:g}']=[int((diff<0).sum()),int((diff==0).sum()),int((diff>0).sum()),float(rates[i].corr(rates[j]))]
        r['allties']=int((rates.nunique(axis=1)==1).sum())
        r['weak_order']=int(((rates[1]<=rates[2])&(rates[2]<=rates[3])).sum())
        b=a.filter(regex=r'^belief_in_prob[1-5]$').set_axis(a.subject)
        groups=np.select([(b==4).all(axis=1),(b<=4).all(axis=1),(b>=4).all(axis=1)],['equal','below','above'],default='mixed')
        r['belief']={}
        for name,ids in [('perfect',a.loc[a.ut==8,'subject'])]+[(g,b.index[groups==g]) for g in sorted(set(groups))]:
            t=x[x.subject.isin(ids)]
            r['belief'][name]=[profile(t),float(t.ut.mean())]
        gap=x.pivot_table(index='subject',columns=['group_no','n'],values='y')
        for endpoint in [0,6]:
            delta=pd.DataFrame({g:gap[g].loc[:,1:5].mean(axis=1)-gap[g][endpoint] for g in [1,2,3]}).round(9)
            r['signs_at_'+str(endpoint)]={'negative_all':int((delta<0).all(axis=1).sum()),'nonpositive_all':int((delta<=0).all(axis=1).sum()),'zero_all':int((delta==0).all(axis=1).sum())}
        r['wide_belief']={g:profile(x[(x.group_no==1)&x.subject.isin(b.index[groups==g])]) for g in sorted(set(groups))}
        r['belief_counts']={str(c):b[c].value_counts().to_dict() for c in b}
        r['betweens']={}
        p=x.pivot_table(index='subject',columns='n',values='y')
        for label,v in [('low',p.loc[:,1:5].mean(axis=1)-p[0]),('high',p.loc[:,1:5].mean(axis=1)-p[6])]:
            z=a.set_index('subject').copy()
            z['subject']=z.index
            z['y']=v
            r['betweens'][label]=model(z,['ut','female','age','econ','no_religion',form])
(root/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')
