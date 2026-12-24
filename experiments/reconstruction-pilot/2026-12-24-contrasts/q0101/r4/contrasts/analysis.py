"""Run from the release directory with Python and NumPy."""
import csv, json, math
import numpy as np
rows=list(csv.DictReader(open("inputs/input-1.csv")))
fields=list(rows[0])
results={}
for group in fields[1:4]:
    sample=[r for r in rows if r[group]=="1"]
    y0,y1,agg,n,s,e=np.array([[float(r[k]) for k in fields[4:]] for r in sample]).T
    d=.05+n/100
    a,b,c=np.log(s/100),np.log(d),np.log(e/100)
    z=np.log(y0)
    results[group]={}
    for name,cols in [('L1',[a,b]),('R1',[a-b]),('L2',[a,b,c]),('R2',[a-b,c-b]),('G0',[z]),('G1',[z,a,b]),('T1',[z,a-b]),('G2',[z,a,b,c]),('T2',[z,a-b,c-b])]:
        growth=name[0] in 'GT'
        y=np.log(y1)-growth*z
        X=np.column_stack([np.ones(len(z)),*cols])
        coef=np.linalg.lstsq(X,y,rcond=None)[0]
        u=y-X@coef
        df=len(z)-len(coef)
        var=u@u/df
        V=np.linalg.inv(X.T@X)*var
        se=np.sqrt(V.diagonal())
        res=dict(n=len(z),coef=coef.tolist(),se=se.tolist(),adj=1-var/y.var(ddof=1),scale=var**.5,df=df)
        if name[0] in 'LG' and name!='G0':
            w=np.ones(len(coef));w[:1+int(growth)]=0
            res['F']=float((w@coef)**2/(w@V@w))
        if growth and -1<coef[1]<0:
            res['speed']=[-math.log1p(coef[1])/25,se[1]/(25*(1+coef[1]))]
        if name[0] in 'RT':
            start=1+int(growth)
            D=sum(coef[start:])+(-coef[1] if growth else 1)
            pars=[]
            for j in range(start,len(coef)):
                grad=np.zeros(len(coef));grad[start:]=-coef[j]/D**2
                if growth:grad[1]=coef[j]/D**2
                grad[j]+=1/D
                pars.append([coef[j]/D,(grad@V@grad)**.5])
            res['shares']=pars
        results[group][name]=res
        print(group[7:10],name,' '.join(f'{x:.2f}({v:.2f})' for x,v in zip(coef,se)),f"{res['adj']:.2f} {res['scale']:.2f}",round(res.get('F',0),2),np.round(res.get('shares',[]),2).flatten(),np.round(res.get('speed',[]),4))
    if group==fields[2]:
        ret=d/(3*s/100)-.03
        results['return']=[ret.mean(),ret.std(ddof=1)]
        print('return',len(ret),results['return'])
json.dump(results,open('results.json','w'),indent=2)
for group in fields[1:4]:
    r=[x for x in rows if x[group]=='1']
    z=np.log([float(x[fields[4]]) for x in r])
    dy=np.log([float(x[fields[5]]) for x in r])-z
    bins=np.array_split(np.argsort(z),4)
    results[group]['plot']=[[len(b),z[b].mean(),dy[b].mean()] for b in bins]
    print(group,len(r),np.round(results[group]['plot'],2))
json.dump(results,open('results.json','w'),indent=2)
def regression_table():
    lines=[r'\begin{center}\scriptsize\begin{longtable}{lrrrrrrrrr}\toprule',r'Model & Constant & $z$ & $x$ & $v$ & $e$ & adj.$R^2$ & scale & $F$\\\midrule\endhead']
    for group in fields[1:4]:
        fits=results[group]
        lines.append(r'\multicolumn{9}{l}{'+group[7:]+', $N='+str(fits['L1']['n'])+r'$}\\')
        for model in ('L1','R1','L2','R2','G0','G1','T1','G2','T2'):
            f=fits[model]
            used=[True,model[0] in 'GT',model!='G0',model[0] in 'LG' and model!='G0',model[-1]=='2']
            it=iter(zip(f['coef'],f['se']))
            cells=['%.2f(%.2f)'%next(it) if flag else '' for flag in used]
            lines.append(' & '.join([model,*cells,'%.2f'%f['adj'],'%.2f'%f['scale'],('%.2f'%f['F'] if 'F' in f else '')])+r'\\')
    return '\n'.join(lines+[r'\bottomrule\end{longtable}\end{center}'])
if __name__=='__main__':
    print(regression_table())
for group in fields[1:4]:
    r=[x for x in rows if x[group]=='1']
    initial,final,_,n,s,e=np.array([[float(i[k]) for k in fields[4:]] for i in r]).T
    z=np.log(initial)
    D=.05+n/100
    for beta in [0,1/3]:
        d=1-1/3-beta
        q=-np.expm1(-25*d*D)
        cols=[q,-q*z,q*np.log(s/(100*D))]
        target=[1,1/(3*d)]
        if beta:
            cols.append(q*np.log(e/(100*D)))
            target.append(beta/d)
        X=np.column_stack(cols)
        y=np.log(final)-z-.5
        b=np.linalg.lstsq(X,y,rcond=None)[0]
        u=y-X@b
        df=len(y)-len(b)
        V=np.linalg.inv(X.T@X)*(u@u/df)
        diff=b[1:]-target
        F=diff@np.linalg.solve(V[1:,1:],diff)/len(target)
        results[group]['benchmark'+str(len(target))]=dict(F=F,df=[len(target),df],b=b.tolist(),se=np.sqrt(V.diagonal()).tolist())
        print(group,len(target),F,df)
json.dump(results,open('results.json','w'),indent=2)
