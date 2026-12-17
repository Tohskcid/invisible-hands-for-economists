"""Run python3 -I analysis.py in the packet directory. Requires numpy and pandas."""
from pathlib import Path
import json
from itertools import combinations, product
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

def matched_sharing(x):
    grid = x.pivot(index='subject', columns=['payoff_high', 'n'], values='y')
    assert grid.notna().all().all()
    cells = x[['payoff_high', 'payoff_low', 'n']].drop_duplicates()
    groups = {}
    for h, l, n in cells.itertuples(index=False, name=None):
        # In twelfths of a dollar, these are the exact four expected payoffs.
        total = int((6-n)*l + n*h)
        groups.setdefault((2*total, 0, total, total), []).append((int(h), int(n)))
    out = {}
    diffs = []
    for payoffs, group in sorted(groups.items()):
        for first, second in combinations(sorted(group, reverse=True), 2):
            d = grid[first] - grid[second]
            out[f'{first}-{second}'] = dict(mean_payoffs=[v/12 for v in payoffs],
                first_only=int((d==1).sum()), second_only=int((d==-1).sum()), difference=stat(d))
            diffs.append(d)
    stakes = [19, 15, 11]
    mid = x[x.n==3]
    choices = mid.pivot(index='subject', columns='payoff_high', values='y')[stakes]
    patterns = {}
    for bits in product((0, 1), repeat=3):
        patterns[''.join(map(str,bits))] = int(choices.eq(bits).all(axis=1).sum())
    positions = mid.pivot(index='subject', columns='payoff_high', values='order_of_round')[stakes]
    sequence = positions.apply(lambda row: '-'.join(str(int(h)) for h in row.sort_values().index), axis=1)
    diff = choices[19] - choices[11]
    invalid = (choices[19]<choices[15]) | (choices[15]<choices[11])
    order = {key:dict(wide_minus_narrow=stat(diff.loc[idx]), violations=int(invalid.loc[idx].sum()))
             for key,idx in sequence.groupby(sequence).groups.items()}
    wide_first = positions[19]<positions[11]
    by_order = {name:stat(diff[mask]) for name,mask in [('wide_first',wide_first),('narrow_first',~wide_first)]}
    return dict(grid_mean_numerators={str(h):[int((6-n)*l+n*h) for n in range(7)]
                for h,l in cells[['payoff_high','payoff_low']].drop_duplicates().itertuples(index=False,name=None)},
                patterns=patterns, sequence=order, extreme_order=by_order, matches=out, average=stat(pd.concat(diffs, axis=1).mean(axis=1)))


def disclosure(t, outcome='y'):
    # Cell means use all observed opportunities. Combine their participant
    # scores before computing uncertainty to retain within-person covariance.
    support = {}
    for batch, z in t.groupby('batch'):
        support[str(batch)] = [int(z.loc[(z.info_condition==regime) &
            (z.aligned==aligned), 'round'].nunique())
            for regime in (1,2) for aligned in (True,False)]
    def contrasts(z):
        means, scores, counts = [], [], []
        people = z.subject.unique()
        for regime in (1,2):
            for aligned in (True,False):
                cell = z[(z.info_condition==regime) & (z.aligned==aligned)]
                counts.append([int(cell[outcome].sum()), len(cell)])
                if cell.empty:
                    means.append(np.nan)
                    scores.append(pd.Series(0., index=people))
                    continue
                m = cell[outcome].mean()
                means.append(m)
                scores.append(((cell[outcome]-m)/len(cell)).groupby(cell.subject).sum().reindex(people,fill_value=0))
        out = dict(counts=counts)
        for name, weights in [('shown',[1,-1,0,0]), ('hidden',[0,0,1,-1]), ('interaction',[1,-1,-1,1]),
                              ('aligned_shown_minus_hidden',[1,0,-1,0]), ('conflict_shown_minus_hidden',[0,1,0,-1])]:
            terms = [(w,m,s) for w,m,s in zip(weights,means,scores) if w]
            estimate = sum(w*m for w,m,s in terms)
            score = sum(w*s for w,m,s in terms)
            out[name] = [estimate, float(np.sqrt(score.dot(score)*len(people)/(len(people)-1)))] if np.isfinite(estimate) else None
        return out
    return dict(layout_counts=support, pooled=contrasts(t),
                within={str(b):contrasts(z) for b,z in t.groupby('batch')},
                omit={str(b):contrasts(t[t.batch!=b]) for b in t.batch.unique()})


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
        ids = x[['subject','round']].copy()
        high_boxes = np.sort(assign[['box1_h','box2_h','box3_h']].to_numpy(), axis=1)
        assert (((high_boxes==[1,3,5]).all(axis=1)) | ((high_boxes==[2,4,6]).all(axis=1))).all()
        x=x.merge(assign,how='left',on=['batch','round'],validate='many_to_one',suffixes=('','_design'))
        assert ids.reset_index(drop=True).equals(x[['subject','round']].reset_index(drop=True))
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
            assert t.box_receive_in_round.notna().all()
            out['disclosure']=disclosure(t)
            assert t.box_receive_in_round.isin(range(1,7)).all()
            t['partner_high']=t[['box1_h','box2_h','box3_h']].eq(t.box_receive_in_round,axis=0).any(axis=1)
            out['partner_high']=disclosure(t,'partner_high')
            conflict=t[(~t.aligned) & (t.y==0)]
            out['high_given_unmarked_conflict']={}
            for regime,cell in conflict.groupby('info_condition'):
                out['high_given_unmarked_conflict'][str(regime)]=[int(cell.partner_high.sum()),len(cell)]

            t['high']=((t.info_condition==1)&t.aligned).astype(float)
            t['low']=((t.info_condition==1)&~t.aligned).astype(float)
            v=t.copy()
            v['batch2']=(v.batch==2).astype(float)
            v['batch3']=(v.batch==3).astype(float)
            v['shown']=(v.info_condition==1).astype(float)
            v['aligned']=v.aligned.astype(float)
            v['interaction']=v.shown*v.aligned
            marks=[]
            for mark in sorted(v.box_add_4.unique())[1:]:
                col=f'mark{int(mark)}'
                marks.append(col)
                v[col]=(v.box_add_4==mark).astype(float)
            cols=['shown','aligned','interaction','batch2','batch3']+marks
            assert np.linalg.matrix_rank(np.column_stack([np.ones(len(v)),v[cols]]))==1+len(cols)
            out['mark_batch_fit']=model(v,cols)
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
    if s in (1,6):
        common_pairs=x[x.payoff_high.isin([40,30,22])]
        assert common_pairs.groupby('subject').size().eq(21).all()
        r['common_pairs']=profile(common_pairs)

    if s==5:
        r['matched_sharing']=matched_sharing(x)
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
results['6']['minus_baseline']={}
for endpoint in ('low','high'):
    _, partner, se_partner = results['6']['common_pairs'][endpoint]
    _, own, se_own = results['1']['common_pairs'][endpoint]
    results['6']['minus_baseline'][endpoint]=[partner-own, float(np.hypot(se_partner,se_own))]
(root/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')
