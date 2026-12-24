import csv,json
import numpy as np
from pathlib import Path
rows=list(csv.reader(open('inputs/input-1.csv')))
data=rows[1:]
out={}
tables=[]
plots=[]
def fmt(x): return ('%.2f'%x).replace('-0.00','0.00')
def fit(X,y):
    b=np.linalg.lstsq(X,y,rcond=None)[0]
    e=y-X@b
    df=len(y)-len(b)
    v=e@e/df
    cov=v*np.linalg.inv(X.T@X)
    return b,cov,np.sqrt(v),1-v/np.var(y,ddof=1)
for j,name in enumerate(['Broad','Intermediate','OECD'],1):
    d=np.array([[float(v) for v in r[4:]] for r in data if r[j]=='1'])
    y0,y1,agg,n,s,h=d.T
    x,z,w=np.log(s/100),np.log(h/100),np.log(.05+n/100)
    i=np.log(y0)
    G=np.log(y1)-i
    one=np.ones(len(i))
    if j==2:
        r=(.05+n/100)/(3*s/100)-.03
        out['return']=[r.mean(),r.std(ddof=1)]
    for growth in [False,True]:
        y=G if growth else np.log(y1)
        for label,cols in [('U',[]),('K',[x,w]),('KR',[x-w]),('H',[x,z,w]),('HR',[x-w,z-w])]:
            if not growth and label=='U':continue
            X=np.column_stack([one]+([i] if growth else [])+cols)
            b,V,rm,adj=fit(X,y)
            se=np.sqrt(V.diagonal())
            extra=[]
            if label in ['H','K']:
                a=np.zeros(len(b));a[-len(cols):]=1
                extra.append(('t',a@b/np.sqrt(a@V@a),None))
            if growth:
                l=-np.log1p(b[1])/25
                extra.append(('L',100*l,4*se[1]/(1+b[1])))
            if label.endswith('R'):
                def shares(p):
                    c=p[2:] if growth else p[1:]
                    return c/(sum(c)+(-p[1] if growth else 1))
                D=np.array([(shares(b+v)-shares(b-v))/2e-6 for v in np.eye(len(b))*1e-6]).T
                extra+=list(zip(['a','b'],shares(b),np.sqrt(np.diag(D@V@D.T))))
            key=name+(' growth ' if growth else ' level ')+label
            out[key]=dict(n=len(i),b=b.tolist(),se=se.tolist(),adj=adj,rmse=rm,extra=extra)
            def cell(v,e):return fmt(v)+(('('+fmt(e)+')') if e is not None else '')
            tab=' & '.join([name[0],label,', '.join(cell(v,e) for v,e in zip(b,se)),fmt(adj),fmt(rm),', '.join(k+'='+cell(v,e) for k,v,e in extra)])+r'\\'
            tables.append((growth,tab))
        if growth:
            for C in [one[:,None],np.column_stack([one,x,z,w])]:
                a=i-C@np.linalg.lstsq(C,i,rcond=None)[0]
                g=G-C@np.linalg.lstsq(C,G,rcond=None)[0]
                # coordinates in common scales per panel pair
                coords=[(a[t].mean(),g[t].mean()) for t in np.array_split(np.argsort(a),5)]
                out[name+' bins '+str(C.shape[1])]=coords
                plots.append(''.join(r'\put(%d,%d){\circle*{2}}'%(50+25*A,20+28*B) for A,B in coords))
json.dump(out,open('results.json','w'),indent=1)
paper=Path('manuscript.tex')
src=paper.read_text()
for growth,tag in [(False,'LEVEL'),(True,'GROWTH')]:
    src=src.replace('%'+tag+'%', '\n'.join(r for g,r in tables if g==growth))
src=src.replace('%DATA%', '\n'.join(r[0]+' | '+''.join(r[1:4])+' | '+' | '.join(r[4:]) for r in data))
src=src.replace('%PLOTS%', '\n'.join(r'\begin{picture}(100,40)\put(0,20){\line(1,0){100}}\put(50,0){\line(0,1){40}}'+p+r'\end{picture}'+(r'\par' if k%2 else '') for k,p in enumerate(plots)))
paper.write_text(src)
# Joint local transition with country-specific speed and a common efficiency intercept.
joint=[]
for j,name in enumerate(['Broad','Intermediate','OECD'],1):
    d=np.array([[float(v) for v in r[4:]] for r in data if r[j]=='1'])
    y0,y1,_,n,s,h=d.T
    dilution=.05+n/100
    for aug in [False,True]:
        inputs=np.column_stack([np.log(s/100/dilution),np.log(h/100/dilution)])[:,:1+aug]
        def predict(p):
            q=1-sum(p[1:])
            return .5-np.expm1(-25*q*dilution)*(p[0]+inputs@p[1:]/q-np.log(y0))
        p=np.array([7.,.33]+([.3] if aug else []))
        for iteration in range(150):
            J=np.column_stack([(predict(p+v)-predict(p-v))/2e-6 for v in np.eye(len(p))*1e-6])
            e=np.log(y1/y0)-predict(p)
            step=np.linalg.lstsq(J,e,rcond=None)[0]
            if max(abs(step))<1e-8:break
            fraction=1.
            while fraction>1e-9:
                trial=p+fraction*step
                if sum(trial[1:])<1 and min(trial[1:])>0 and np.linalg.norm(np.log(y1/y0)-predict(trial))<np.linalg.norm(e):break
                fraction/=2
            p+=fraction*step
        leverage=np.sum((J@np.linalg.inv(J.T@J))*J,axis=1)
        influence=np.linalg.pinv(J)*(e/(1-leverage))
        se=np.sqrt(np.sum(influence**2,axis=1))
        rm=np.sqrt(e@e/(len(e)-len(p)))
        out[name+' joint '+str(aug)]=dict(parameters=p.tolist(),hc3=se.tolist(),rmse=rm)
        joint.append(name[0]+' & '+('H' if aug else 'K')+' & '+', '.join(cell(v,err) for v,err in zip(p,se))+' & '+fmt(rm)+r'\\')
json.dump(out,open('results.json','w'),indent=1)
marker=r'\section{Investment returns and scope}'
if 'Country-specific adjustment' not in src:
    paper.write_text(src.replace(marker,r'''\paragraph{Country-specific adjustment.}
As a specification check, fit the finite-horizon approximation directly by nonlinear least squares, fixing $g=.02$ and replacing the pooled closure fraction by $1-\exp(-25q d_i)$. This imposes the speed-share link jointly with the dilution restriction. Entries are common initial log efficiency, physical share and (H only) human share, with leverage-adjusted heteroskedasticity-robust linearized standard errors (HC3). The last column is the residual scale. Small OECD samples make the local uncertainty approximation particularly tentative.
\begin{center}\small\begin{tabular}{llll}
Group&Model&Parameters (HC3 SE)&Scale\\
'''+ '\n'.join(joint)+r'''
\end{tabular}\end{center}
'''+marker))
