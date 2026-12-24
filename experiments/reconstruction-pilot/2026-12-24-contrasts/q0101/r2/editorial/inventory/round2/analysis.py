"""Run from the directory containing inputs. Requires NumPy."""
import csv,json,math
from pathlib import Path
import numpy as np
rows=list(csv.reader(open('inputs/input-1.csv')))[1:]
out={}
tables=[]
plots=[]
def cell(x,s):
    return f'{x:.3f}({s:.3f})'
for j,label in enumerate(['Broad','Intermediate','OECD'],1):
    data=np.array([[float(v) for v in row[4:]] for row in rows if row[j]=='1'])
    initial,final,agg,n,s,e=data.T
    z,y=np.log(initial),np.log(final)
    x,h,d=np.log(s/100),np.log(e/100),np.log(.05+n/100)
    one=np.ones(len(z))
    if j==2:
        r=(.05+n/100)/(3*s/100)-.03
        out['return']=[r.mean(),r.std(ddof=1)]
    for growth in [False,True]:
        target=y-z if growth else y
        for model in (['U','K','Kr','H','Hr'] if growth else ['K','Kr','H','Hr']):
            restricted=model.endswith('r')
            cols=[one]+([z] if growth else [])
            if model!='U':
                cols+=[x-d if restricted else x]
                if model.startswith('H'): cols+=[h-d if restricted else h]
                if not restricted: cols+=[d]
            X=np.column_stack(cols)
            b=np.linalg.lstsq(X,target,rcond=None)[0]
            resid=target-X@b
            rss=resid@resid
            df=len(y)-len(b)
            mse=rss/df
            cov=mse*np.linalg.inv(X.T@X)
            se=np.sqrt(cov.diagonal())
            adj=1-mse/target.var(ddof=1)
            extra=[]
            F=None
            if restricted:
                F=(rss-full)/ (full/(df-1))
                q=-b[1] if growth else 1
                start=2 if growth else 1
                denom=q+sum(b[start:])
                for i in range(start,len(b)):
                    grad=np.zeros(len(b))
                    grad[start:]=-b[i]/denom**2
                    grad[i]+=1/denom
                    if growth: grad[1]=b[i]/denom**2
                    extra.append(cell(b[i]/denom,np.sqrt(grad@cov@grad)))
            else: full=rss
            speed=None
            if growth:
                speed=cell(-4*np.log1p(b[1]),4*se[1]/(1+b[1]))
            key=f'{label}/{int(growth)}/{model}'
            out[key]=dict(N=len(y),b=b.tolist(),cov=cov.tolist(),adj=adj,rmse=np.sqrt(mse),F=F,shares=extra,speed_percent=speed)
            tables.append(' & '.join([label if model==('U' if growth else 'K') else '',model,', '.join(map(cell,b,se)),f'{adj:.3f}',f'{np.sqrt(mse):.3f}',f'{F:.2f}' if restricted else '',', '.join(extra),speed or ''])+r'\\')
            if growth and model in ['U','H']:
                controls=np.column_stack([one]+([] if model=='U' else [x,h,d]))
                def partial(v):return v-controls@np.linalg.lstsq(controls,v,rcond=None)[0]
                a,c=partial(z),partial(target)
                plots.append(r'\begin{picture}(112,64)\put(0,0){\framebox(110,60){}}'+''.join(r'\put(%.1f,%.1f){\circle*{1.5}}'%(3+104*(u-a.min())/np.ptp(a),3+54*(v-c.min())/np.ptp(c)) for u,v in zip(a,c))+r'\end{picture}')
# Profile the adjustment multiplier, imposing the share identity when requested.
def transition(D, U, z, growth, linked):
    def fit(c):
        q=-np.expm1(-25*D*c)
        target=(growth-.5)/q+z
        if linked:
            total=1/c-1
            target=target-total*U[:,-1]
            V=U[:,:-1]-U[:,[-1]]
        else:
            V=U
        X=q[:,None]*np.column_stack((np.ones(len(z)),V))
        p=np.linalg.lstsq(X,q*target,rcond=None)[0]
        residual=q*target-X@p
        slopes=np.r_[p[1:],total-p[1:].sum()] if linked else p[1:]
        return residual@residual,slopes,residual,p[0]
    lo,hi=.0001,1 if linked else 3
    for _ in range(42):
        l=(2*lo+hi)/3
        r=(lo+2*hi)/3
        if fit(l)[0]<fit(r)[0]: hi=r
        else: lo=l
    c=(lo+hi)/2
    rss,v,res,i=fit(c)
    q=-np.expm1(-25*D*c)
    dc=25*D*(1-q)*(i+U@v-z)
    if linked:
        J=np.column_stack((q,q[:,None]*(U[:,:-1]-U[:,[-1]]),dc-q*U[:,-1]/c**2))
    else:
        J=np.column_stack((q,q[:,None]*U,dc))
    inv=np.linalg.pinv(J)
    lev=np.sum(J*inv.T,axis=1)
    influence=inv*(res/(1-lev))
    grad=np.r_[0,np.ones(len(v))/(1+sum(v))**2,1]
    return dict(c=c,shares=(v/(1+sum(v))).tolist(),departure=c-1/(1+sum(v)),se=None if linked else np.linalg.norm(grad@influence),rse=np.sqrt(rss/(len(z)-J.shape[1])),corr=[np.corrcoef(res,u)[0,1] for u in (D,z)],influential=int(np.argmax(np.sum((J@influence)**2,axis=0))))
def exact_fit(D, U, z, growth, fixed):
    # The intercept here is log(A0) multiplied by (1-alpha)/alpha.
    def predict(par):
        a=1/3 if fixed else par[1]
        ratio=(1-a)/a
        decay=-25*(1-a)*D
        term=np.log(-np.expm1(decay))+par[0]+U-ratio*z
        return .5+np.logaddexp(decay,term)/ratio
    def solve(start):
        par=np.array(start,dtype=float)
        for _ in range(200):
            pred=predict(par)
            err=growth-pred
            J=np.column_stack([(predict(par+step)-predict(par-step))/2e-6
                               for step in np.eye(len(par))*1e-6])
            delta=np.linalg.lstsq(J,err,rcond=None)[0]
            scale=1.
            while scale>1e-10:
                trial=par+scale*delta
                if (fixed or .00001<trial[1]<.99999) and np.linalg.norm(growth-predict(trial))<np.linalg.norm(err):
                    break
                scale/=2
            if scale<=1e-10 or np.linalg.norm(scale*delta)<1e-9:
                break
            par=trial
        return err@err,par,J,err
    starts=[1/3] if fixed else [.3,.6,.8,.9]
    rss,par,J,err=min((solve([np.mean((1-a)/a*z-U)]+([] if fixed else [a])) for a in starts),key=lambda v:v[0])
    inv=np.linalg.pinv(J)
    se=np.linalg.norm(inv*(err/(1-np.sum(J*inv.T,axis=1))),axis=1)
    low=z<=np.median(z)
    return dict(alpha=1/3 if fixed else par[1],scaled_intercept=par[0],se=None if fixed else se[1],
                rmse=np.sqrt(rss/len(z)),bias=[err[low].mean(),err[~low].mean()])

exactrows=[]
deletions=[]
laborrows=[]
rng=np.random.default_rng(101)
Arows=[]
Brows=[]
for j,label in enumerate(['Broad','Intermediate','OECD'],1):
    selected=[row for row in rows if row[j]=='1']
    initial,final,_,n,s,e=np.array([[float(v) for v in row[4:]] for row in selected]).T
    D=.05+n/100
    z=np.log(initial)
    growth=np.log(final)-z
    for model in ('K','H'):
        U=np.log((s[:,None] if model=='K' else np.column_stack((s,e)))/100/D[:,None])
        restricted=transition(D,U,z,growth,True)
        free=transition(D,U,z,growth,False)
        def differences(idx):
            lev=np.linalg.lstsq(np.column_stack((np.ones(len(idx)),U[idx])),np.log(final[idx]),rcond=None)[0][1:]
            return np.array(transition(D[idx],U[idx],z[idx],growth[idx],True)['shares'])-lev/(1+sum(lev))
        draws=np.array([differences(rng.integers(len(z),size=len(z))) for _ in range(399)])
        bounds=np.percentile(draws,[2.5,97.5],axis=0).T
        out[label+'/joint/'+model]=dict(linked=restricted,free=free,paired95=bounds.tolist(),country=selected[free['influential']][0])
        fmt=lambda arr: ', '.join(f'{v:.2f}' for v in arr)
        Arows.append(' & '.join([label,model,fmt(restricted['shares']),fmt(free['shares']),fmt([restricted['c'],free['c']]),cell(free['departure'],free['se']),fmt([restricted['rse'],free['rse']]),'; '.join('['+fmt(pair)+']' for pair in bounds)])+r'\\')
        idx=np.arange(len(z))
        omitted=[]
        for i in idx:
            keep=idx[idx!=i]
            alt=transition(D[keep],U[keep],z[keep],growth[keep],False)
            omitted.append([alt['c'],alt['departure'],*differences(keep)])
        ranges=np.array([np.min(omitted,axis=0),np.max(omitted,axis=0)]).T
        out[label+'/joint/'+model]['deletion_ranges']=ranges.tolist()
        deletions.append(' & '.join([label,model]+['[%.3f, %.3f]'%tuple(v) for v in ranges]+(['---'] if model=='K' else []))+r'\\')
        if model=='K':
            for fixed in (True,False):
                result=exact_fit(D,U[:,0],z,growth,fixed)
                out[label+'/exact/'+str(fixed)]=result
                exactrows.append(' & '.join([label,'1/3 (fixed)' if fixed else cell(result['alpha'],result['se']),f"{result['rmse']:.3f}",fmt(result['bias'])])+r'\\')
        if label=='OECD' and model=='H':
            more=[]
            denom=[]
            for _ in range(2400):
                draw=rng.integers(len(z),size=len(z))
                more.append(differences(draw)[0])
                slopes=np.linalg.lstsq(np.column_stack((np.ones(len(z)),U[draw])),np.log(final[draw]),rcond=None)[0][1:]
                denom.append(1+sum(slopes))
            batches=np.percentile(np.reshape(more,(3,800)),[2.5,97.5],axis=1).T
            pooled=np.percentile(more,[2.5,97.5])
            near=int(np.sum(np.abs(denom)<.25))
            out['OECD/stability']=dict(batch95=batches.tolist(),additional95=pooled.tolist(),absden_below_quarter=near,draws=len(more))
    fit=out[label+'/0/H']
    p=np.array(fit['b'])
    V=np.array(fit['cov'])
    B=np.array([0,-1,0,-1])
    E=np.array([0,0,1,0])
    b=B@p
    den=1-p[3]
    coeff=[b*b-1.96**2*(B@V@B),-2*b*p[2]+2*1.96**2*(E@V@B),p[2]**2-1.96**2*V[2,2]]
    roots=sorted(np.roots(coeff))
    assert np.isreal(roots).all()
    aset=(r'outside' if coeff[0]<0 else r'inside')+' ['+fmt(roots)+']'
    def share(w):
        grad=w/den+(w@p)*np.eye(4)[3]/den**2
        return cell(w@p/den,np.sqrt(grad@V@grad))
    Brows.append(' & '.join([label,share(np.eye(4)[1]),share(B),cell(b,np.sqrt(B@V@B)),f'{p[2]/b:.2f}',aset])+r'\\')
    out[label+'/conversion']=dict(polynomial=coeff,roots=roots,b=b,eta=p[2]/b)

    ratio=b/(1+b)
    ratio_se=np.sqrt(B@V@B)/(1+b)**2
    test=((E-B)@p)**2/((E-B)@V@(E-B))
    assert np.isclose(test,out[label+'/0/Hr']['F'])
    out[label+'/conversion'].update(labor_fraction=ratio,se_labor=ratio_se,F_proportional=test)
    laborrows.append(cell(ratio,ratio_se))
Path('results.json').write_text(json.dumps(out,indent=2))
def table(lines):
    return r'\begin{center}\resizebox{\linewidth}{!}{\begin{tabular}{ll l r r r l l}Group&Model&Coefficients (SE)&Adj.$R^2$&RSE&$F$&Shares (SE)&Speed (SE)\\\hline'+'\n'+'\n'.join(lines)+r'\end{tabular}}\end{center}'
template="\\documentclass[10pt]{article}\n% Recognition: I recognize the augmented growth-model exercise. No recalled estimates or historical claims are used as evidence.\n\\usepackage[margin=.75in]{geometry}\n\\usepackage{amsmath,graphicx,longtable}\n\\title{Capital accumulation, income differences and catch-up, 1960--1985}\n\\author{}\\date{}\n\\begin{document}\n\\maketitle\n\\begin{abstract}\nAdding secondary enrollment raises adjusted explanatory power for final log income from .59 to .78 in the broad cross section and reduces the inferred physical share from .60 to .31. Conditioning on the determinants of long-run income reverses the broad sample's initial-income gradient. The transition estimates favor slower adjustment than a one-third-share physical-only economy predicts. These are conditional associations. Neither realized returns nor education investment costs are observed.\n\\end{abstract}\n\\section{Production and accumulation}\nWrite $k=K/(AL),h=H/(AL),y=Y/(AL)$, $D=n+g+\\delta>0$, $m=\\alpha+\\beta$, and $s,t$ for the active investment fractions. Dividing the stock laws by effective labor gives\n\\[\n y=k^\\alpha h^\\beta,\\qquad \\dot k=sy-Dk,\\qquad \\dot h=ty-Dh .\n\\]\nDrop the last equation and every human-capital term when $\\beta=0$. For $m<1$, stationarity requires and suffices for\n\\[\n k^*=sy^*/D,\\quad h^*=ty^*/D,\\quad\n \\log y^*=a\\log(s/D)+b\\log(t/D),\\qquad\n (a,b)=(\\alpha,\\beta)/(1-m).\n\\]\nThis gives a unique positive allocation for each pair of feasible rates. To see global attraction, normalize each stock by its stationary value. Each normalized stock $u$ obeys $\\dot u=D(P-u)$ where $P$ is their weighted product with exponents $\\alpha,\\beta$. Their minimum and maximum are bounded below and above respectively by scalar solutions starting at those extrema of $\\dot v=D(v^m-v)$, by comparison. Both bounds tend to one since $v^{1-m}=1+(v_0^{1-m}-1)e^{-(1-m)Dt}$. Positive paths thus exist globally. Balanced output per worker grows at $g$, aggregate output at $g+n$.\n\nMarginal payments exhaust output in shares $\\alpha,\\beta,1-m$. Holding $h$ fixed, the production elasticity in $k$ is $\\alpha$ and the stationary elasticity in $s$ is $\\alpha/(1-\\alpha)$ from $k=sy/D$. Holding $t$ fixed allows $h$ to rise with income and raises the latter elasticity to $a$. Schooling can therefore amplify the investment association even with independent investment rates. Positive partial correlation of schooling with investment adds omitted-variable bias: the short-regression coefficient equals the full coefficient plus the schooling slope times the auxiliary schooling-on-investment coefficient conditional on dilution. The same identity applies to dilution.\n\n\\section{Measurement and identification}\nThe enrollment proxy $E$ multiplies secondary enrollment among ages 12--17 by the ratio of ages 15--19 to ages 15--64 before averaging over time. The mismatched cohorts, costs per student, foregone wages, quality, primary education and workplace training prevent a literal resource-share interpretation. If $\\log t=c+\\eta\\log E$, the schooling slope is $b\\eta$ while dilution retains slope $-(a+b)$. Proportionality ($\\eta=1$) yields the zero-sum restriction below. More generally $b$ can be recovered from dilution and investment if both are well measured, and $\\eta$ from schooling if $b\\ne0$. A common multiplicative education conversion affects the intercept alone.\n\nIf all education investment is omitted, recorded output is $Y_R=(1-t)Y$, recorded physical investment share $s_R=s/(1-t)$. Substitution adds $(1+a)\\log(1-t)$ to the level equation using $s_R$. Thus measured income responds to $\\log t$ at fixed $s_R$ by $b-(1+a)t/(1-t)$, potentially even negatively. At fixed true $s$ the deduction is only $t/(1-t)$. Constant country fractions cancel the output correction in endpoint growth but shift starting income. With physical share one third, attributing 30--50 percent of average labor earnings to raw labor makes the human share roughly $(2/3)(.50\\text{--}.70)=.33\\text{--}.47$, conditional on manufacturing representing economy-wide compensation.\n\nThe appendix retains the historical flags. The broad group excludes oil-dominated economies and Lesotho with its foreign earnings. The intermediate group removes low-quality income observations and small initial populations (under one million). The historical OECD comparison also has a population cutoff. These selections change both dispersion and composition. All specifications within each flag use identical complete observations (98,75,22). Blank observations outside a flag are never filled. We use real GDP per person aged 15--64 as output per worker, abstracting from participation and hours. Define $z=\\log(Y/L)_{1960}$, $x=\\log s$, $e=\\log E$, $d=\\log D$. Percent inputs are divided by 100 before adding .05 to population growth or taking logs. Growth is final minus initial log income over 25 years. Aggregate GDP growth includes labor-force expansion and cannot substitute for this dependent variable.\n\n\\section{Final income}\nWrite $\\log A(0)=c_0+u_i$. The level intercept includes $25g$, common efficiency and the education conversion. A structural interpretation requires stationary positions or log gaps orthogonal to the regressors, common technology exponents and mean-independent efficiency and proxy errors. Endogenous investment, fertility or enrollment can violate these conditions. Period averages proxy permanent rates. Each country receives equal weight.\n\n@LEVEL@\n\nIn both tables K uses physical investment, H adds enrollment, and r imposes that the investment, education and dilution slopes sum to zero. Coefficients appear in order intercept, initial income (growth only), $x$, $e$ if included, and $d$. Restricted rows replace investment variables by their differences from $d$ and omit standalone $d$. U uses only intercept and initial income. Parentheses give conventional OLS standard errors conditional on independent homoskedastic country errors. RSE is the degrees-of-freedom corrected residual standard deviation in logs. The one-restriction $F$ compares the increase in residual sum of squares to unrestricted residual variance. All values lie below even the large-sample five-percent cutoff of 3.84. Nonrejection alone says little about quantitative shares. Restricted shares divide each investment slope by one plus their sum. Errors for transformations use the full coefficient covariance and a first-order delta method.\n\nThe broad physical-only model implies an investment elasticity near 1.5 versus .5 at the one-third benchmark. Adding education roughly halves the unrestricted investment slope in both larger groups. In the intermediate group the dilution slope moves from $-2.02$ to $-1.50$ and residual spread falls from .61 to .45. The education slopes are positive in all groups. In the OECD the physical coefficient is imprecise, and even the restricted augmented fit explains only .28 on an adjusted basis. The larger-sample augmented physical shares approach one third and the human shares approach, but lie below, the earnings benchmark.\n\n\\section{Adjustment and the returns boundary}\nFor small log deviations $v_k,v_h$ from stationarity set $w=\\alpha v_k+\\beta v_h$. Linearization gives $\\dot v_j=D(w-v_j)$, hence $\\dot w=-\\lambda w$, $\\lambda=(1-m)D$; mix differences decay at $D$. With horizon $T$ and $q=1-e^{-\\lambda T}$,\n\\[\n \\Delta\\log(Y/L)\\simeq gT+q[\\log A(0)+a(x-d)+b(\\log t-d)-z].\n\\]\nThis is local. On the stationary stock ray the scalar solution above gives an exact finite transition; away from that ray an initial output gap alone does not fix subsequent growth because $\\dot y/y=\\alpha sy/k+\\beta ty/h-mD$. At $D=.06$ and $\\alpha=1/3$, adding $\\beta=1/3$ cuts speed from .04 to .02, raises half-life $\\log(2)/\\lambda$ from 17.3 to 34.7 years and reduces 25-year closure from .632 to .393.\n\nAt $m=1$ put $Y=BK^\\alpha H^{1-\\alpha}$ and $R=H/K$. Then $\\dot R=BR^{1-\\alpha}(t-sR)$, so every positive mix approaches $t/s$ monotonically. There is no restoring force for scale: proportional scaling of both starting stocks scales the entire path. Balanced aggregate growth is $G=Bs^\\alpha t^{1-\\alpha}-\\delta$, worker growth $G-n$. Effective stocks are stationary only if $G=n+g$, in which case the whole balanced ray is stationary. Otherwise effective scale grows or shrinks asymptotically. An initial imbalance changes transitional growth and the eventual level relative to a balanced path; convergence of the mix does not imply income catch-up. Both saving rates change permanent growth; at a fixed total the growth-maximizing physical fraction is $\\alpha$ by log differentiation. In the single-stock boundary $Y=BK$, aggregate growth is exactly $Bs-\\delta$ from every initial level.\n\n\\section{Endpoint catch-up}\n@GROWTH@\n\nHere restricted shares divide each investment slope by $q$ plus the sum of investment slopes, where $q$ is minus the initial-income coefficient. Speed is $-100\\log(1-q)/25$ percent per year. A negative raw speed describes divergence. Country-specific $D$ makes $q$ country-specific even with identical shares: the regression replaces nonlinear interactions by a common slope, so its speed is descriptive. The model also predicts $\\lambda/D=1-m$; passing the zero-sum test does not test that additional equality. Initial income embeds persistent efficiency, so conditional independence of $u_i$ from $z$ given inputs is especially demanding. Initial-income measurement error appears with opposite sign in growth and can exaggerate catch-up.\n\n\\begin{center}\n@PLOT@\n\\end{center}\nEach dot is a country. Columns show broad, intermediate and OECD groups. Top panels plot growth vertically against initial log income horizontally; bottom panels residualize both on the augmented unrestricted controls. Each axis runs from its sample minimum to maximum. The raw slope changes from positive through near zero to negative across groups. Conditional slopes are negative throughout. Thus poor countries do not in general grow faster than rich countries with different long-run determinants. The intermediate restricted augmented speed of 1.86 percent implies a 37-year half-life, near the two-stock benchmark. The physical-only transition needs physical shares .73--.80 in the two larger groups, higher even than its implausibly high level estimates. Augmented transition shares also put more weight on physical capital than do the level estimates. Finite gaps, productivity, measurement and selection leave these separate projections short of a joint structural fit.\n\n\\section{Returns and evidentiary limits}\nStationarity implies a net marginal physical return $r=\\alpha D/s-\\delta$, irrespective of $\\beta$. Gross human return is $\\beta D/t$; fixed allocations need not equalize returns. Using the 75 intermediate economies with $\\alpha=1/3$, $g=.02$, $\\delta=.03$, the mean net return is 12.26 percent and the sample standard deviation 8.47 percentage points. These are predicted domestic product increments net of depreciation. No yields enter the calculation.\n\nAway from stationarity, equal marginal products imply $H/K=\\beta/\\alpha$. Substituting into production gives gross physical return proportional to $[(Y/L)/A]^{-(1-m)/m}$, also valid with physical capital alone by dropping $H$. At common efficiency a tenfold income advantage implies the poorer country's gross return is 100 times as high for $m=1/3$, versus $\\sqrt{10}$ times for $m=2/3$ and equal at the boundary. Net ratios require subtracting depreciation separately. Different efficiency can generate income differences at equal returns.\n\nFinancial comparisons require comparable real yields after risk, tax and default adjustments. Capital inflows relative to domestic saving would test whether funds chase high marginal products; the investment column includes government investment and reveals neither financing source nor net flows. Productive returns require profits, capital stocks and comparable prices, with capital income shares checking the marginal-product calibration. An expropriation comparison requires incidence and the present value of compensation relative to asset value, since high productive returns can coexist with low expected investor receipts. Schooling returns require earnings paths with and without additional education and direct and foregone costs; selection, wage institutions and external effects separate a private wage gain from a social marginal product. None of these historical comparisons can be settled from endpoints and enrollment. The observable return comparison is the dispersion implied by investment and dilution under stationarity.\n\nOmitting human capital from a productivity residual loads its cross-country variation into measured efficiency; correlated investment can also absorb part of that variation. Adding a proxy improves accounting without establishing why investment or schooling differs. Institutions, productivity, demographic choices and allocation of resources remain outside the accumulation laws. Rounded cross-sectional averages cannot identify annual transition paths, persistent shocks, or a common causal parameter vector for levels, adjustment and returns.\n\n\\appendix\\section{Country observations}\nFlags B,I,O denote the historical broad, intermediate and OECD samples. Endpoints are comparable dollars per working-age person. Remaining columns are annual aggregate GDP growth, annual working-age population growth, physical investment and enrollment, in percent. Empty cells denote missing values.\n\\small\n\\begin{longtable}{lrrr rrrrrr}\nCountry&B&I&O&1960&1985&GDP&Pop.&Inv.&School\\\\\\hline\\endhead\n@APP@\n\\end{longtable}\n% CHECK C01 | supported | Sections 3--5 compare levels, adjustment and predicted returns; realized returns unavailable.\n% CHECK C02 | supported | Section 1 technology and marginal payments.\n% CHECK C03 | supported | Section 1 stock laws and global comparison proof.\n% CHECK C04 | supported | Sections 2, 4 and 5 specify dilution and depreciation.\n% CHECK C05 | supported | Sections 3--4 give distinct orthogonality conditions.\n% CHECK C06 | supported | Sections 1 and 4 characterize stationary and balanced paths.\n% CHECK C07 | supported | Sections 2--4 compare earnings, elasticities and half-lives.\n% CHECK C08 | supported | Section 2 derives proxy and GDP corrections.\n% CHECK C09 | supported | Section 2 and Appendix A define samples and units.\n% CHECK C10 | supported | Section 6 separates stationary calibration and equal-return comparison.\n% CHECK C11 | supported | Sections 1--2 derive allocations and measurement consequences.\n% CHECK C12 | supported | Section 3 level regressions and share transformations.\n% CHECK C13 | supported | Section 4 local dynamics, exact ray solution and boundary.\n% CHECK C14 | supported | Section 5 endpoint regressions and partial plots.\n% CHECK C15 | partial | Section 6 derives returns; realized financial, asset and earnings comparisons lack inputs.\n% CHECK C16 | supported | Sections 2, 5--6 and Appendix A discuss selection, identification and scope.\n\\end{document}\n"
notes=r"""% PATH A: Endpoint catch-up, subsection Country-specific adjustment, nonlinear fits and paired intervals.
% PATH B: Final income, subsection Enrollment conversion, inverted slope tests and share estimates.
% CHECKS: Country-specific adjustment, last paragraph, residual correlations and influence; results.json joint and conversion entries."""
template=template.replace(r'\usepackage',notes+'\n'+r'\usepackage',1)
conversion=r"""
\subsection{Enrollment conversion}
Let $p_x,p_e,p_d$ denote the unrestricted augmented level slopes. The investment and dilution equations identify $a=p_x$ and $b=-p_d-p_x$, so $(\alpha,\beta)=(a,b)/(1-p_d)$ even with unknown conversion elasticity. The schooling equation identifies $\eta=p_e/b$ only away from $b=0$. The table retains each candidate $v$ satisfying $(\hat p_e-v\hat b)^2\le1.96^2\widehat{\rm Var}(\hat p_e-v\hat b)$ using the full OLS covariance. This approximate 95 percent set allows either sign before imposing an increasing proxy link. Parentheses on shares and $b$ give delta-method standard errors.
\begin{center}\begin{tabular}{lrrrrl}
Group & $\alpha$ & $\beta$ & $b$ & $\eta$ & Accepted $\eta$ region\\\hline
"""+'\n'.join(Brows)+r"""
\end{tabular}\end{center}
Proportionality lies in every set. For an increasing link the intermediate and OECD sets extend from their positive endpoint to infinity because dilution and physical investment together cannot rule out a very small $b$. Allowing conversion to vary puts the broad and OECD point estimates of $\beta$ within the earnings benchmark and the intermediate estimate just below it. Each approximate two-standard-error range overlaps the benchmark. These comparisons depend on the level identification assumptions and the attribution of wage differences to human capital. Validation of conversion itself requires education resource costs.
"""
joint=r"""
\subsection{Country-specific adjustment}
Set $q_i=1-\exp(-25cD_i)$. We minimize squared endpoint growth errors in the local equation above with $25g=.50$, a common initial log efficiency intercept inside the gap and proportional enrollment conversion. For each $c$ the intercept and elasticities enter linearly. The linked fit imposes $a+b=1/c-1$; the free fit estimates the elasticities independently of $c$. Both use $b=0$ under K. Shares are elasticities divided by $1+a+b$. The departure is $c-1/(1+a+b)$ in the free fit, with a local Jacobian sandwich standard error inflating each residual by the inverse of one minus its leverage (HC3). Annual adjustment speed is $cD_i$.
\begin{center}\resizebox{\linewidth}{!}{\begin{tabular}{llcccccc}
Group & Model & Linked shares & Free shares & $c$ linked, free & Departure (SE) & RSE linked, free & Linked minus level share, 95\% intervals\\\hline
"""+'\n'.join(Arows)+r"""
\end{tabular}}\end{center}
Intervals use the percentile endpoints of 399 seeded resamples of countries within each flag, refitting both the linked transition and the restricted level equation to identical draws. Physical shares precede human shares. The physical share difference is positive in each group, but the OECD intervals are especially sensitive to resampling: the level-share transformation can leave the economic range in small samples. Human share intervals include zero difference throughout. In the broad group the free speed multiplier falls below its implied value for both technologies. In the intermediate group the augmented departure is less than two standard errors, while OECD precision is low for either technology. Freeing speed barely changes the OECD augmented residual scale after accounting for the extra parameter.

For K, correlations of linked residuals with initial log income are .25, .22 and .23 in table order; for H they are .12, .08 and .04. All fall below .02 in absolute value with free speed. Free-fit correlations with dilution range from .03 to .09 in the larger samples and from $-.24$ to $-.21$ in the OECD. Inference treats countries as independent. A persistent efficiency component related to starting income shifts the apparent closure rate, and unknown initial stock mixes preclude testing exact two-stock transitions. The discrepancies concern this conditional local projection.
"""
template=template.replace(r'\section{Adjustment',conversion+'\n'+r'\section{Adjustment').replace(r'\section{Returns',joint+'\n'+r'\section{Returns')
template=template[:template.index(r'\appendix')]+r"""\appendix\section{Country data}
The accompanying country appendix is the released \texttt{inputs/input-1.csv}. Its ten columns retain the historical country label, the three membership flags (broad, intermediate, OECD), the two income endpoints in comparable dollars per person aged 15--64, and four period averages in percent (aggregate GDP growth, working-age population growth, physical investment and enrollment). A zero flag denotes exclusion and an empty numeric field denotes a missing observation.
\end{document}
"""

template=template.replace(notes, r"""% PATH A: Endpoint catch-up, Exact physical-capital transition, equation and error table.
% PATH B: Enrollment conversion, final paragraph, labor fractions and proportionality statistic.
% CHECKS: Country-specific adjustment, deletion ranges and bootstrap batches; Appendix A, embedded CSV.""")
template=template.replace(r'\title{',r'\usepackage{attachfile2}'+'\n'+r'\title{',1)
template=template.replace(r'\texttt{inputs/input-1.csv}',r'\textattachfile{inputs/input-1.csv}{\texttt{input-1.csv}} (embedded original CSV, accessible through the PDF attachments panel)')
start=template.index('Allowing conversion to vary')
end=template.index('These comparisons',start)
template=template[:start]+r"""With freely estimated physical shares the comparable wage statistic is $\beta/(1-\alpha)=b/(1+b)$. Its estimates in table order are """+', '.join(laborrows)+r""". The parenthesized delta errors use the full slope covariance through $\nabla b/(1+b)^2$. Against the implied human fraction of labor earnings, .50--.70, the broad estimate is inside and both others lie below, including the OECD despite its relatively high human share of output. All three approximate 95 percent ranges overlap the benchmark. At $v=1$ the squared standardized contrast is exactly the unrestricted slope-sum $F$ ("""+', '.join(f"{out[group+'/conversion']['F_proportional']:.2f}" for group in ('Broad','Intermediate','OECD'))+r""" in table order), since $p_e-b=p_x+p_e+p_d$. """+template[end:]
exact=r"""
\subsection{Exact physical-capital transition}
Let $r=(1-\alpha)/\alpha$, $u=x-d$, $C=\log A(0)$ common across countries and $v_i=\exp[-25(1-\alpha)D_i]$. Solving the linear equation for $k^{1-\alpha}$ and substituting initial income gives predicted endpoint growth
\[
 .50+r^{-1}\log\{v_i+(1-v_i)\exp[u_i+r(C-z_i)]\}.
\]
We fit $C$ by minimizing squared log growth errors, first fixing and then jointly estimating the share. Parentheses give independent-country HC3 standard errors from the prediction Jacobian. The final column gives mean observed minus predicted growth below or at, then above, each sample's median initial income.
\begin{center}\begin{tabular}{llrr}
Group & Physical share & RMSE & Lower, upper mean errors\\\hline
"""+'\n'.join(exactrows)+r"""
\end{tabular}\end{center}
"""
exact+=r"""At the benchmark the model overpredicts poorer economies' growth and underpredicts richer economies' growth in each group. Estimating the share narrows both errors and reduces RMSE throughout. At $D=.06$ the estimated shares imply local annual speeds of 1.60, 1.81 and 2.04 percent, compared with 4 percent at the benchmark. Large initial gaps alone therefore do not reconcile the benchmark with these endpoints under common efficiency. For two stocks, different initial mixes with the same initial output imply different marginal products and growth rates; the endpoints supply no initial mix measurement.
"""
checks=r"""
Deleting each economy in turn gives the following extrema for the free multiplier, its departure from the share restriction, and linked transition shares minus restricted level shares. Multiplying the multiplier by a given $D$ gives the annual speed at that dilution rate.
\begin{center}\resizebox{\linewidth}{!}{\begin{tabular}{llrrrr}
Group&Model&$c$&Departure&Physical difference&Human difference\\\hline
"""+'\n'.join(deletions)+r"""
\end{tabular}}\end{center}
For the OECD augmented physical difference, three additional independent batches of 800 paired draws have lower percentile endpoints """+', '.join(f'{v:.3f}' for v in batches[:,0])+r""". The pooled additional interval is $[%.3f,%.3f]$. The absolute level denominator $|1+a+b|$ falls below .25 in %d of 2400 draws. The physical difference stays positive under every single deletion, yet its additional paired interval includes zero. The original positive lower endpoint therefore gives insufficient evidence for a positive population difference. Only the OECD augmented free-speed departure changes sign across deletions. """%(pooled[0],pooled[1],near)
template=template.replace(r'\section{Returns',checks+'\n'+exact+'\n'+r'\section{Returns')
Path('manuscript.tex').write_text(template.replace('@LEVEL@',table([v for i,v in enumerate(tables) if i%9<4])).replace('@GROWTH@',table([v for i,v in enumerate(tables) if i%9>=4])).replace('@PLOT@','\n'.join(plots[::2])+r'\\'+'\n'.join(plots[1::2])))
