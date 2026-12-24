import csv,json,math
import numpy as np
from pathlib import Path
rows=list(csv.reader(open('inputs/input-1.csv')))[1:]
results={}
lines=[]
def fmt(x):return f'{x:.3f}'.replace('-0.000','0.000')
def pair(x,s):return fmt(x)+' ('+fmt(s)+')'
def fit(X,y,model):
    X=np.column_stack([np.ones(len(y)),*X])
    b=np.linalg.lstsq(X,y,rcond=None)[0]
    e=y-X@b
    df=len(y)-len(b)
    v=e@e/df
    V=v*np.linalg.inv(X.T@X)
    out=dict(b=b.tolist(),se=np.sqrt(V.diagonal()).tolist(),df=df,scale=v**.5,adj=1-v/y.var(ddof=1))
    if model in ['K','KH']:
        w=np.zeros(len(b)); w[1:]=1
        if growth:w[1]=0
        t=w@b/(w@V@w)**.5
        out['F']=t*t
        # two-sided Student probability via angle integration
        z=np.linspace(math.atan(abs(t)/math.sqrt(df)),math.pi/2,2001)
        out['p']=float(np.trapezoid(np.cos(z)**(df-1),z)*2*math.exp(math.lgamma((df+1)/2)-math.lgamma(df/2))/math.sqrt(math.pi))
    if model.endswith('*') or (growth and model=='raw'):
        def transform(c):
            q=-c[1] if growth else 1
            a=c[(2 if growth else 1):]
            return np.r_[(-math.log1p(-q)/25 if growth else []),a/(q+sum(a))]
        h=1e-6
        J=np.stack([(transform(b+d*h)-transform(b-d*h))/(2*h) for d in np.eye(len(b))],axis=1)
        out['derived']=transform(b).tolist();out['dse']=np.sqrt((J@V@J.T).diagonal()).tolist()
    return out
for group in range(1,4):
    r=np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    initial,final,agg,n,i,h=r.T
    u,y=np.log(initial),np.log(final)
    d,k,s=np.log(.05+n/100),np.log(i/100),np.log(h/100)
    for growth in [False,True]:
        dep=y-u if growth else y
        for name,cols in [('raw',[]),('K',[k,d]),('K*',[k-d]),('KH',[k,s,d]),('KH*',[k-d,s-d])]:
            if not growth and name=='raw':continue
            o=fit(([u] if growth else [])+cols,dep,name)
            results[f'{group}-{int(growth)}-{name}']=o
            print(group,int(growth),name,' '.join(pair(x,se) for x,se in zip(o['b'],o['se'])),fmt(o['adj']),fmt(o['scale']), ('F='+fmt(o['F'])+' p='+fmt(o['p']) if 'F' in o else ''),' '.join(pair(x,se) for x,se in zip(o.get('derived',[]),o.get('dse',[]))))
    bins=np.array_split(np.argsort(u),4)
    results[f'bins{group}']=[[u[b].mean(),(y-u)[b].mean()] for b in bins]
    print('bins',results[f'bins{group}'])
    if group==2:
        ret=(.05+n/100)/(3*i/100)-.03
        results['return']=[ret.mean(),ret.std(ddof=1)]
        print('returns',results['return'])
json.dump(results,open('results.json','w'),indent=2)
def tab(growth):
    lines=[r'\begin{center}\scriptsize\begin{tabular}{lllr rr}Group&Model&Coefficients (SE)&Adjusted $R^2$&Scale&$p$\\\hline']
    for group in range(1,4):
        for name in (['raw'] if growth else [])+['K','K*','KH','KH*']:
            o=results[f'{group}-{growth}-{name}']
            coef=', '.join(pair(x,s) for x,s in zip(o['b'],o['se']))
            lines.append(' & '.join([str(group),name,coef,fmt(o['adj']),fmt(o['scale']),fmt(o['p']) if 'p' in o else ''])+r'\\')
    return '\n'.join(lines+[r'\end{tabular}\end{center}'])
if __name__=='__main__':
    for outcome in [0,1]:
        print(tab(outcome))
