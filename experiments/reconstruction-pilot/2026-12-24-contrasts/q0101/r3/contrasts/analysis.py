import csv,json,math
from pathlib import Path
import numpy as np
rows=list(csv.reader(open('inputs/input-1.csv')))[1:]
results={}
tables=[]
plots=[]
def fmt(v): return f'{v:.3f}'.replace('-0.000','0.000')
for j,S in enumerate(('B','I','O'),1):
    a=np.array([[float(x) for x in r[4:]] for r in rows if r[j]=='1'])
    y,z=np.log(a[:,:2]).T
    D=.05+a[:,3]/100
    i,d,h=np.log(a[:,4]/100),np.log(D),np.log(a[:,5]/100)
    if S=='I':
        ret=D/(3*a[:,4]/100)-.03
        results['return']=[ret.mean(),ret.std(ddof=1)]
    for mode in ('L','G'):
        for kind in (('P','Pr','H','Hr') if mode=='L' else ('A','P','Pr','H','Hr')):
            growth=mode=='G'
            fields=[np.ones(len(y))]+([y] if growth else [])
            if kind!='A':
                fields+=([i-d] if 'r' in kind else [i,d])
                if 'H' in kind: fields += [h-d if 'r' in kind else h]
            X=np.array(fields).T
            Y=z-y if growth else z
            b=np.linalg.lstsq(X,Y,rcond=None)[0]
            e=Y-X@b
            df=len(e)-len(b)
            s=np.sqrt(e@e/df)
            V=np.linalg.inv(X.T@X)
            C=s*s*V
            se=np.sqrt(C.diagonal())
            lev=(X@V*X).sum(1)
            hc=V@(X.T*((e/(1-lev))**2))@X@V
            adj=1-s*s/Y.var(ddof=1)
            def derived(fun):
                val=fun(b)
                grad=np.array([(fun(b+u)-fun(b-u))/2e-6 for u in np.eye(len(b))*1e-6])
                return [val,np.sqrt(grad@C@grad)]
            extra={}
            if growth: extra['speed']=derived(lambda v:-np.log1p(v[1])/25)
            k=1+int(growth)
            if kind.endswith('r'):
                for l in range(k,len(b)):
                    extra['share'+str(l)]=derived(lambda v:v[l]/(sum(v[k:])+(-v[1] if growth else 1)))
            elif kind!='A':
                t=b[k:].sum()/np.sqrt(C[k:,k:].sum())
                extra['F']=t*t
            key=S+mode+kind
            results[key]=dict(n=len(y),b=b.tolist(),se=se.tolist(),hc3=np.sqrt(hc.diagonal()).tolist(),adjusted=adj,scale=s,extra=extra)
            tables.append(key+' & '+str(len(y))+' & '+ ' '.join(fmt(v)+'('+fmt(w)+')' for v,w in zip(b,se))+' & '+fmt(adj)+' & '+fmt(s)+' & '+' '.join(fmt(v[0])+'('+fmt(v[1])+')' if isinstance(v,list) else fmt(v) for v in extra.values())+r' \\')
            if growth and kind in ('A','Hr'):
                W=np.delete(X,1,axis=1)
                def resid(v):return v-W@np.linalg.lstsq(W,v,rcond=None)[0]
                xx,yy=resid(y),resid(Y)
                plots.append((key,xx,yy))
Path('results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
def panel(item):
    key,x,y=item
    sx,sy=40/max(abs(x)),24/max(abs(y))
    pts=''.join(r'\put(%.1f,%.1f){\circle*{1.5}}'%(45+sx*u,28+sy*v) for u,v in zip(x,y))
    return r'\begin{picture}(91,65)\put(4,28){\line(1,0){82}}\put(45,3){\line(0,1){50}}'+pts+r'\put(32,56){'+key+r'}\end{picture}'
def render():
    path=Path('manuscript.tex')
    s=path.read_text()
    for start,end,body in [('TABLE','ENDTABLE','\n'.join(tables)),('PLOTS','ENDPLOTS','\n'.join(panel(p) for p in plots[:3])+r'\par'+'\n'.join(panel(p) for p in plots[3:])),('DATA','ENDDATA','\n'.join(' & '.join([r[0].replace('&',r'\&'),''.join(r[1:4])]+r[4:])+r' \\' for r in rows))]:
        l=s.index('% '+start+'\n')+len(start)+3
        s=s[:l]+body+'\n'+s[s.index('% '+end,l):]
    path.write_text(s)
if Path('manuscript.tex').exists():render()
