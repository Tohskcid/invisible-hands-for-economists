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
                bins=np.array_split(np.argsort(a),5)
                if model=='U': a=z.copy(); c=target.copy()
                xmin,xmax=math.floor(a.min()),math.ceil(a.max())
                ymin,ymax=math.floor(c.min()),math.ceil(c.max())
                def position(u,v):
                    return (20+83*(u-xmin)/(xmax-xmin),14+48*(v-ymin)/(ymax-ymin))
                panel=r'\begin{picture}(119,72)\put(20,14){\framebox(83,48){}}'
                for u in range(xmin,xmax+1):
                    panel+=r'\put(%.1f,6){\makebox(0,0){\tiny %d}}'%(position(u,0)[0],u)
                for v in range(ymin,ymax+1):
                    panel+=r'\put(13,%.1f){\makebox(0,0){\tiny %d}}'%(position(0,v)[1],v)
                for u,v in zip(a,c):
                    panel+=r'\put(%.1f,%.1f){\circle{1.6}}'%position(u,v)
                for idx in bins:
                    panel+=r'\put(%.1f,%.1f){\circle*{3}}'%position(a[idx].mean(),c[idx].mean())
                plots.append(panel+r'\end{picture}')
def table(lines):
    return r'\begin{center}\resizebox{\linewidth}{!}{\begin{tabular}{ll l r r r l l}Group&Model&Coefficients (SE)&Adj.$R^2$&RSE&$F$&Shares (SE)&Speed (SE)\\\hline'+'\n'+'\n'.join(lines)+r'\end{tabular}}\end{center}'
template="\\documentclass[10pt]{article}\n% Recognition: I recognize the augmented growth-model exercise. No recalled estimates or historical claims are used as evidence.\n\\usepackage[margin=.75in]{geometry}\n\\usepackage{amsmath,graphicx,longtable}\n\\title{Capital accumulation, income differences and catch-up, 1960--1985}\n\\author{}\\date{}\n\\begin{document}\n\\maketitle\n\\begin{abstract}\nAdding secondary enrollment raises adjusted explanatory power for final log income from .59 to .78 in the broad cross section and reduces the inferred physical share from .60 to .31. Conditioning on the determinants of long-run income reverses the broad sample's initial-income gradient. The transition estimates favor slower adjustment than a one-third-share physical-only economy predicts. These are conditional associations. Neither realized returns nor education investment costs are observed.\n\\end{abstract}\n\\section{Production and accumulation}\nWrite $k=K/(AL),h=H/(AL),y=Y/(AL)$, $D=n+g+\\delta>0$, $m=\\alpha+\\beta$, and $s,t$ for the active investment fractions. Dividing the stock laws by effective labor gives\n\\[\n y=k^\\alpha h^\\beta,\\qquad \\dot k=sy-Dk,\\qquad \\dot h=ty-Dh .\n\\]\nDrop the last equation and every human-capital term when $\\beta=0$. For $m<1$, stationarity requires and suffices for\n\\[\n k^*=sy^*/D,\\quad h^*=ty^*/D,\\quad\n \\log y^*=a\\log(s/D)+b\\log(t/D),\\qquad\n (a,b)=(\\alpha,\\beta)/(1-m).\n\\]\nThis gives a unique positive allocation for each pair of feasible rates. To see global attraction, normalize each stock by its stationary value. Each normalized stock $u$ obeys $\\dot u=D(P-u)$ where $P$ is their weighted product with exponents $\\alpha,\\beta$. Their minimum and maximum are bounded below and above respectively by scalar solutions starting at those extrema of $\\dot v=D(v^m-v)$, by comparison. Both bounds tend to one since $v^{1-m}=1+(v_0^{1-m}-1)e^{-(1-m)Dt}$. Positive paths thus exist globally. Balanced output per worker grows at $g$, aggregate output at $g+n$.\n\nMarginal payments exhaust output in shares $\\alpha,\\beta,1-m$. Holding $h$ fixed, the production elasticity in $k$ is $\\alpha$ and the stationary elasticity in $s$ is $\\alpha/(1-\\alpha)$ from $k=sy/D$. Holding $t$ fixed allows $h$ to rise with income and raises the latter elasticity to $a$. Schooling can therefore amplify the investment association even with independent investment rates. Positive partial correlation of schooling with investment adds omitted-variable bias: the short-regression coefficient equals the full coefficient plus the schooling slope times the auxiliary schooling-on-investment coefficient conditional on dilution. The same identity applies to dilution.\n\n\\section{Measurement and identification}\nThe enrollment proxy $E$ multiplies secondary enrollment among ages 12--17 by the ratio of ages 15--19 to ages 15--64 before averaging over time. The mismatched cohorts, costs per student, foregone wages, quality, primary education and workplace training prevent a literal resource-share interpretation. If $\\log t=c+\\eta\\log E$, the schooling slope is $b\\eta$ while dilution retains slope $-(a+b)$. Proportionality ($\\eta=1$) yields the zero-sum restriction below. More generally $b$ can be recovered from dilution and investment if both are well measured, and $\\eta$ from schooling if $b\\ne0$. A common multiplicative education conversion affects the intercept alone.\n\nIf all education investment is omitted, recorded output is $Y_R=(1-t)Y$, recorded physical investment share $s_R=s/(1-t)$. Substitution adds $(1+a)\\log(1-t)$ to the level equation using $s_R$. Thus measured income responds to $\\log t$ at fixed $s_R$ by $b-(1+a)t/(1-t)$, potentially even negatively. At fixed true $s$ the deduction is only $t/(1-t)$. Constant country fractions cancel the output correction in endpoint growth but shift starting income. With physical share one third, attributing 30--50 percent of average labor earnings to raw labor makes the human share roughly $(2/3)(.50\\text{--}.70)=.33\\text{--}.47$, conditional on manufacturing representing economy-wide compensation.\n\nThe appendix retains the historical flags. The broad group excludes oil-dominated economies and Lesotho with its foreign earnings. The intermediate group removes low-quality income observations and small initial populations (under one million). The historical OECD comparison also has a population cutoff. These selections change both dispersion and composition. All specifications within each flag use identical complete observations (98,75,22). Blank observations outside a flag are never filled. We use real GDP per person aged 15--64 as output per worker, abstracting from participation and hours. Define $z=\\log(Y/L)_{1960}$, $x=\\log s$, $e=\\log E$, $d=\\log D$. Percent inputs are divided by 100 before adding .05 to population growth or taking logs. Growth is final minus initial log income over 25 years. Aggregate GDP growth includes labor-force expansion and cannot substitute for this dependent variable.\n\n\\section{Final income}\nWrite $\\log A(0)=c_0+u_i$. The level intercept includes $25g$, common efficiency and the education conversion. A structural interpretation requires stationary positions or log gaps orthogonal to the regressors, common technology exponents and mean-independent efficiency and proxy errors. Endogenous investment, fertility or enrollment can violate these conditions. Period averages proxy permanent rates. Each country receives equal weight.\n\n@LEVEL@\n\nIn both tables K uses physical investment, H adds enrollment, and r imposes that the investment, education and dilution slopes sum to zero. Coefficients appear in order intercept, initial income (growth only), $x$, $e$ if included, and $d$. Restricted rows replace investment variables by their differences from $d$ and omit standalone $d$. U uses only intercept and initial income. Parentheses give conventional OLS standard errors conditional on independent homoskedastic country errors. RSE is the degrees-of-freedom corrected residual standard deviation in logs. The one-restriction $F$ compares the increase in residual sum of squares to unrestricted residual variance. All values lie below even the large-sample five-percent cutoff of 3.84. Nonrejection alone says little about quantitative shares. Restricted shares divide each investment slope by one plus their sum. Errors for transformations use the full coefficient covariance and a first-order delta method.\n\nThe broad physical-only model implies an investment elasticity near 1.5 versus .5 at the one-third benchmark. Adding education roughly halves the unrestricted investment slope in both larger groups. In the intermediate group the dilution slope moves from $-2.02$ to $-1.50$ and residual spread falls from .61 to .45. The education slopes are positive in all groups. In the OECD the physical coefficient is imprecise, and even the restricted augmented fit explains only .28 on an adjusted basis. The larger-sample augmented physical shares approach one third and the human shares approach, but lie below, the earnings benchmark.\n\n\\section{Adjustment and the returns boundary}\nFor small log deviations $v_k,v_h$ from stationarity set $w=\\alpha v_k+\\beta v_h$. Linearization gives $\\dot v_j=D(w-v_j)$, hence $\\dot w=-\\lambda w$, $\\lambda=(1-m)D$; mix differences decay at $D$. With horizon $T$ and $q=1-e^{-\\lambda T}$,\n\\[\n \\Delta\\log(Y/L)\\simeq gT+q[\\log A(0)+a(x-d)+b(\\log t-d)-z].\n\\]\nThis is local. On the stationary stock ray the scalar solution above gives an exact finite transition; away from that ray an initial output gap alone does not fix subsequent growth because $\\dot y/y=\\alpha sy/k+\\beta ty/h-mD$. At $D=.06$ and $\\alpha=1/3$, adding $\\beta=1/3$ cuts speed from .04 to .02, raises half-life $\\log(2)/\\lambda$ from 17.3 to 34.7 years and reduces 25-year closure from .632 to .393.\n\nAt $m=1$ put $Y=BK^\\alpha H^{1-\\alpha}$ and $R=H/K$. Then $\\dot R=BR^{1-\\alpha}(t-sR)$, so every positive mix approaches $t/s$ monotonically. There is no restoring force for scale: proportional scaling of both starting stocks scales the entire path. Balanced aggregate growth is $G=Bs^\\alpha t^{1-\\alpha}-\\delta$, worker growth $G-n$. Effective stocks are stationary only if $G=n+g$, in which case the whole balanced ray is stationary. Otherwise effective scale grows or shrinks asymptotically. An initial imbalance changes transitional growth and the eventual level relative to a balanced path; convergence of the mix does not imply income catch-up. Both saving rates change permanent growth; at a fixed total the growth-maximizing physical fraction is $\\alpha$ by log differentiation. In the single-stock boundary $Y=BK$, aggregate growth is exactly $Bs-\\delta$ from every initial level.\n\n\\section{Endpoint catch-up}\n@GROWTH@\n\nHere restricted shares divide each investment slope by $q$ plus the sum of investment slopes, where $q$ is minus the initial-income coefficient. Speed is $-100\\log(1-q)/25$ percent per year. A negative raw speed describes divergence. Country-specific $D$ makes $q$ country-specific even with identical shares: the regression replaces nonlinear interactions by a common slope, so its speed is descriptive. The model also predicts $\\lambda/D=1-m$; passing the zero-sum test does not test that additional equality. Initial income embeds persistent efficiency, so conditional independence of $u_i$ from $z$ given inputs is especially demanding. Initial-income measurement error appears with opposite sign in growth and can exaggerate catch-up.\n\n\\begin{center}\n@PLOT@\n\\end{center}\nEach dot is a country. Columns show broad, intermediate and OECD groups. Top panels plot growth vertically against initial log income horizontally; bottom panels residualize both on the augmented unrestricted controls. Each axis runs from its sample minimum to maximum. The raw slope changes from positive through near zero to negative across groups. Conditional slopes are negative throughout. Thus poor countries do not in general grow faster than rich countries with different long-run determinants. The intermediate restricted augmented speed of 1.86 percent implies a 37-year half-life, near the two-stock benchmark. The physical-only transition needs physical shares .73--.80 in the two larger groups, higher even than its implausibly high level estimates. Augmented transition shares also put more weight on physical capital than do the level estimates. Finite gaps, productivity, measurement and selection leave these separate projections short of a joint structural fit.\n\n\\section{Returns and evidentiary limits}\nStationarity implies a net marginal physical return $r=\\alpha D/s-\\delta$, irrespective of $\\beta$. Gross human return is $\\beta D/t$; fixed allocations need not equalize returns. Using the 75 intermediate economies with $\\alpha=1/3$, $g=.02$, $\\delta=.03$, the mean net return is 12.26 percent and the sample standard deviation 8.47 percentage points. These are predicted domestic product increments net of depreciation. No yields enter the calculation.\n\nAway from stationarity, equal marginal products imply $H/K=\\beta/\\alpha$. Substituting into production gives gross physical return proportional to $[(Y/L)/A]^{-(1-m)/m}$, also valid with physical capital alone by dropping $H$. At common efficiency a tenfold income advantage implies the poorer country's gross return is 100 times as high for $m=1/3$, versus $\\sqrt{10}$ times for $m=2/3$ and equal at the boundary. Net ratios require subtracting depreciation separately. Different efficiency can generate income differences at equal returns.\n\nFinancial comparisons require comparable real yields after risk, tax and default adjustments. Capital inflows relative to domestic saving would test whether funds chase high marginal products; the investment column includes government investment and reveals neither financing source nor net flows. Productive returns require profits, capital stocks and comparable prices, with capital income shares checking the marginal-product calibration. An expropriation comparison requires incidence and the present value of compensation relative to asset value, since high productive returns can coexist with low expected investor receipts. Schooling returns require earnings paths with and without additional education and direct and foregone costs; selection, wage institutions and external effects separate a private wage gain from a social marginal product. None of these historical comparisons can be settled from endpoints and enrollment. The observable return comparison is the dispersion implied by investment and dilution under stationarity.\n\nOmitting human capital from a productivity residual loads its cross-country variation into measured efficiency; correlated investment can also absorb part of that variation. Adding a proxy improves accounting without establishing why investment or schooling differs. Institutions, productivity, demographic choices and allocation of resources remain outside the accumulation laws. Rounded cross-sectional averages cannot identify annual transition paths, persistent shocks, or a common causal parameter vector for levels, adjustment and returns.\n\n\\appendix\\section{Country observations}\nFlags B,I,O denote the historical broad, intermediate and OECD samples. Endpoints are comparable dollars per working-age person. Remaining columns are annual aggregate GDP growth, annual working-age population growth, physical investment and enrollment, in percent. Empty cells denote missing values.\n\\small\n\\begin{longtable}{lrrr rrrrrr}\nCountry&B&I&O&1960&1985&GDP&Pop.&Inv.&School\\\\\\hline\\endhead\n@APP@\n\\end{longtable}\n% CHECK C01 | supported | Sections 3--5 compare levels, adjustment and predicted returns; realized returns unavailable.\n% CHECK C02 | supported | Section 1 technology and marginal payments.\n% CHECK C03 | supported | Section 1 stock laws and global comparison proof.\n% CHECK C04 | supported | Sections 2, 4 and 5 specify dilution and depreciation.\n% CHECK C05 | supported | Sections 3--4 give distinct orthogonality conditions.\n% CHECK C06 | supported | Sections 1 and 4 characterize stationary and balanced paths.\n% CHECK C07 | supported | Sections 2--4 compare earnings, elasticities and half-lives.\n% CHECK C08 | supported | Section 2 derives proxy and GDP corrections.\n% CHECK C09 | supported | Section 2 and Appendix A define samples and units.\n% CHECK C10 | supported | Section 6 separates stationary calibration and equal-return comparison.\n% CHECK C11 | supported | Sections 1--2 derive allocations and measurement consequences.\n% CHECK C12 | supported | Section 3 level regressions and share transformations.\n% CHECK C13 | supported | Section 4 local dynamics, exact ray solution and boundary.\n% CHECK C14 | supported | Section 5 endpoint regressions and partial plots.\n% CHECK C15 | partial | Section 6 derives returns; realized financial, asset and earnings comparisons lack inputs.\n% CHECK C16 | supported | Sections 2, 5--6 and Appendix A discuss selection, identification and scope.\n\\end{document}\n"
# Profile linear coefficients conditional on the speed multiplier.
def profile(X,D,z,y,stage):
    def evaluate(logc):
        c=np.exp(logc)
        q=-np.expm1(-25*c*D)
        target=y-z-.5+q*z
        W=q[:,None]*X
        if stage==2:
            W=np.vstack((W,X))
            target=np.r_[target,y-.5]
        if stage:
            target=target-W[:,-1]*(1/c-1)
            W=W[:,:-1].copy()
            if X.shape[1]>2:
                last=np.r_[q*X[:,-1],X[:,-1]] if stage==2 else q*X[:,-1]
                W[:,1:]-=last[:,None]
        coef=np.linalg.lstsq(W,target,rcond=None)[0]
        errors=target-W@coef
        if stage:
            coef=np.r_[coef,1/c-1-sum(coef[1:])]
        return errors@errors,c,coef,errors
    grid=np.linspace(-5,1.5,24)
    pos=min(range(len(grid)),key=lambda i:evaluate(grid[i])[0])
    lo,hi=grid[max(0,pos-1)],grid[min(len(grid)-1,pos+1)]
    for _ in range(32):
        left,right=(2*lo+hi)/3,(lo+2*hi)/3
        if evaluate(left)[0]<evaluate(right)[0]: hi=right
        else: lo=left
    return evaluate((lo+hi)/2)

rng=np.random.default_rng(101)
augmented_draws={}
speedrows=[]
proxyrows=[]
for j,label in enumerate(['Broad','Intermediate','OECD'],1):
    initial,final,agg,n,s,e=np.array([[float(v) for v in row[4:]] for row in rows if row[j]=='1']).T
    D=.05+n/100
    z,y=np.log(initial),np.log(final)
    N=len(z)
    H=out[label+'/0/H']
    a,S,d=H['b'][1:]
    b=-a-d
    den=1-d
    V=np.array(H['cov'])[1:,1:]
    G=np.array([[1/den,0,a/den**2],[-1/den,0,(b-den)/den**2]])
    sharese=np.sqrt(np.diag(G@V@G.T))
    # Invert the usual two-sided t test for S-eta*b.
    crit={98:1.985523,75:1.993943,22:2.100922}[N]
    v=np.array([-1,0,-1])
    A=b*b-crit**2*(v@V@v)
    B=-2*S*b+2*crit**2*(V[1]@v)
    C=S*S-crit**2*V[1,1]
    roots=sorted(np.roots([A,B,C]).real)
    l,r=roots
    interval=(r'[$%.2f,%.2f$]'%(l,r) if A>0 else r'$(-\infty,%.2f]\cup[%.2f,\infty)$'%(l,r))
    proxyrows.append(f'{label} & {cell(a/den,sharese[0])} & {cell(b/den,sharese[1])} & {S/b:.2f} & {interval}'+r'\\')
    out[label+'/proxy']=dict(shares=[a/den,b/den],se=sharese.tolist(),eta=S/b,quadratic=[A,B,C])
    for model in ['K','H']:
        X=np.column_stack([np.ones(N),np.log(s/100/D)]+([np.log(e/100/D)] if model=='H' else []))
        def contrasts(X,D,z,y):
            fit=profile(X,D,z,y,0)
            level=np.linalg.lstsq(X,y-.5,rcond=None)[0]
            linked=profile(X,D,z,y,1)[2][1:]
            stationary=level[1:]
            return np.r_[fit[1]*(1+sum(fit[2][1:]))-1,linked/(1+sum(linked))-stationary/(1+sum(stationary))]
        fits=[profile(X,D,z,y,k) for k in range(3)]
        draw=[]
        indices=[]
        for _ in range(399):
            i=rng.integers(N,size=N)
            indices.append(i)
            draw.append(contrasts(X[i],D[i],z[i],y[i]))
        if model=="H": augmented_draws[label]=np.vstack([np.arange(N),indices])
        v=contrasts(X,D,z,y)
        # Percentile intervals retain pairing and avoid a normal approximation for ratios.
        ci=np.percentile(draw,[2.5,97.5],axis=0).T
        bounds='; '.join('[%.2f, %.2f]' % tuple(pair) for pair in ci)
        scales=[np.sqrt(np.mean(fit[3][:N]**2)) for fit in fits]
        lev=np.sqrt(np.mean(fits[2][3][N:]**2))
        row=[]
        for fit in fits:
            row.append('/'.join('%.2f'%v for v in np.percentile(100*fit[1]*D,[0,50,100])))
        speedrows.append(' & '.join([label,model,*row,', '.join('%.3f'%v for v in scales),f'{lev:.3f}',bounds])+r'\\')
        out[label+'/profile/'+model]=dict(c=[f[1] for f in fits],coefficients=[f[2].tolist() for f in fits],growth_rms=scales,level_rms=lev,contrasts=v.tolist(),intervals=ci.tolist(),speeds=row)
proxy=r"""
\subsection*{How much education investment does enrollment represent?}
Let $S$ and $d_y$ denote the unrestricted schooling and dilution slopes. Then $b=-d_y-a$, $(\alpha,\beta)=(a,b)/(1-d_y)$ and $\eta=S/b$. The table uses delta-method share errors and inverts the two-sided 5 percent $t$ test of $S+\eta(d_y+a)=0$ using all slope covariances.
\begin{center}\begin{tabular}{lcccc}
Group & $\alpha$ (SE)& $\beta$ (SE)& $\eta$ & 95 percent set\\\hline
"""+'\n'.join(proxyrows)+r"""
\end{tabular}\end{center}
"""
dynamics=r"""
\subsection*{Joint implications of levels and adjustment}
We fit the local 25-year equation above with $q_i=1-\exp(-25cD_i)$ multiplying the entire gap including its intercept. We subtract $25g=.50$ from growth. First we estimate $c$ and gap coefficients freely, then impose $c(1+a+b)=1$. Finally we stack growth and final income with equal weight per squared log residual and common slopes and efficiency intercept (final income includes $.50$). These are least-squares projections. The joint criterion gives equal weight to two equations that share an endpoint. It is not an independent-equations likelihood.
\begin{center}\resizebox{\linewidth}{!}{\begin{tabular}{llccccll}
Group & Model & Free speed & Linked speed & Joint speed & Growth RMS, successive fits & Joint level RMS & 95 percent intervals for contrasts\\\hline
"""+'\n'.join(speedrows)+r"""
\end{tabular}}\end{center}
Speeds give minimum/median/maximum annual percentages within each sample. RMS divides by country count in each equation. The final column tests the speed restriction and then equality of the speed-linked growth and restricted level capital shares (growth minus level, physical then education). Each marginal interval uses 399 fixed-seed bootstrap resamples of whole countries within the flag, refitting both equations on each draw. This preserves endpoint dependence and assumes independent countries. The slope checks address sharing slopes separately from sharing the intercept. They are marginal tests with limited precision in the smallest sample.
"""
template=template.replace(r'\usepackage[margin', '% PATH A: Endpoint catch-up, Joint implications table; results.json profile entries.\n% PATH B: Final income, enrollment elasticity table; results.json proxy entries.\n% CHECKS: profile() and contrasts() fit nested equations and paired country draws; proxy quadratic inverts slope tests.\n'+r'\usepackage[margin',1)
proxy+=r"""
All three point estimates have positive capital shares summing to less than one. All three elasticity sets include proportionality. Allowing a free conversion raises the broad human share from .274 to .382 but more than triples its standard error. Thus its closer agreement with the wage benchmark comes at a cost in precision. In the other two samples the denominator $b$ can approach zero under the slope test. Requiring a positive enrollment response discards the negative branch but leaves no finite upper bound. The income data do not measure education spending.
"""
dynamics+=r"""
In both larger groups the physical-only speed inferred freely is too slow for the fitted growth elasticities. Enrollment reduces the growth RMS cost of imposing the speed link, from .055 to .012 in the broad group and from .038 to .005 in the intermediate group. Only the broad augmented speed contrast excludes zero. In the OECD group the augmented speed link costs less than .001 in RMS, yet fitting levels jointly raises growth RMS from .133 to .171. The distinction matters because persistent efficiency enters both endpoints and large off-ray gaps can invalidate the local transition even with correct production shares.
"""
template=template.replace('Each dot is a country.', 'Each dot averages a fifth of the sample, sorted by the horizontal variable.').replace('its sample minimum to maximum','the minimum to maximum of its plotted means')
template=template.replace(r'\section{Adjustment',proxy+r'\section{Adjustment').replace(r'\section{Returns',dynamics+r'\section{Returns')
template=template[:template.index(r'\appendix')]+r"""\appendix\section{Country data}
The released input-1.csv preserves all observations, historical membership flags, percent units and missing cells. The manuscript reports sample aggregates.
\end{document}
"""
template=template.replace('The appendix retains','The supplied country file retains')
paper=(template.replace('@LEVEL@',table([v for i,v in enumerate(tables) if i%9<4])).replace('@GROWTH@',table([v for i,v in enumerate(tables) if i%9>=4])).replace('@PLOT@','\n'.join(plots[::2])+r'\\'+'\n'.join(plots[1::2])))

def exact_fit(w,D,z,y,start):
    # On the stock ray the initial/stationary output ratio raised to 1/a
    # follows a weighted arithmetic mean with one.
    def residual(params):
        intercept, loga=params
        a=np.exp(loga)
        gap=intercept+a*w-z
        decay=-25*D/(1+a)
        advance=a*np.logaddexp(decay,np.log(-np.expm1(decay))+gap/a)
        return y-z-.5-advance
    params=np.array(start)
    for step in range(80):
        err=residual(params)
        jac=np.column_stack([(residual(params+v)-err)/1e-5 for v in np.eye(2)*1e-5])
        change=np.linalg.lstsq(jac,err,rcond=None)[0]
        for power in range(20):
            trial=params-change*2.**-power
            if abs(trial[1])<12 and np.linalg.norm(residual(trial))<=np.linalg.norm(err): break
        else: break
        params=trial
        if max(abs(change))*2.**-power<1e-7: break
    a=np.exp(params[1])
    return a/(1+a),residual(params)

def elasticity_profile(rate,w,h,d,D,z,y):
    # Each row is one whole-country draw. Use u=1/eta including its zero limit.
    u=rate
    v=h-u*d
    def center(x): return x-x.mean(axis=1,keepdims=True)
    W,V,Y=map(center,(w,v,y))
    ww=(W*W).sum(1); vv=(V*V).sum(1); wv=(V*W).sum(1)
    wy=(W*Y).sum(1); vy=(V*Y).sum(1)
    a=(wy*vv-vy*wv)/(ww*vv-wv**2)
    b=(vy*ww-wy*wv)/(ww*vv-wv**2)
    lev=a/(1+a+u*b)
    def loss(logc):
        c=np.exp(logc)[:,None]
        q=-np.expm1(-25*c*D)
        base=y-z-.5+q*(z-(1/c-1)*w)
        t=v-u*w
        weights=q*q
        t=t-(weights*t).sum(1,keepdims=True)/weights.sum(1,keepdims=True)
        b=(q*t*base).sum(1,keepdims=True)/(weights*t*t).sum(1,keepdims=True)
        residual=base-q*t*b
        residual-=q*(q*residual).sum(1,keepdims=True)/weights.sum(1,keepdims=True)
        return (residual**2).sum(1),(1-c-c*u*b).ravel()-lev
    grid=np.linspace(-5,1.5,24)
    idx=np.argmin([loss(np.full(len(w),k))[0] for k in grid],axis=0)
    lo=grid[np.maximum(0,idx-1)]; hi=grid[np.minimum(23,idx+1)]
    for _ in range(30):
        left=(2*lo+hi)/3; right=(lo+2*hi)/3
        keep=loss(left)[0]<loss(right)[0]
        lo=np.where(keep,lo,left); hi=np.where(keep,right,hi)
    return loss((lo+hi)/2)[1]

arows=[]; brows=[]
rng=np.random.default_rng(102)
for j,label in enumerate(['Broad','Intermediate','OECD'],1):
    initial,final,_,n,s,e=np.array([[float(v) for v in row[4:]] for row in rows if row[j]=='1']).T
    D=.05+n/100; z=np.log(initial); y=np.log(final); w=np.log(s/100/D)
    N=len(z); X=np.column_stack([np.ones(N),w])
    draws=np.vstack([np.arange(N),rng.integers(N,size=(399,N))])
    changes=[]
    for k,i in enumerate(draws):
        _,c,coef,err=profile(X[i],D[i],z[i],y[i],1)
        exact,ee=exact_fit(w[i],D[i],z[i],y[i],[coef[0],np.log(max(.01,coef[1]))])
        slope=np.linalg.lstsq(X[i],y[i],rcond=None)[0][1]
        level=slope/(1+slope)
        changes.append([1-c-level,exact-level,exact-(1-c)])
        if k==0:
            groups=np.array_split(np.argsort(abs(X@coef-z)),3)
            rms=[[np.sqrt(np.mean(res[g]**2)) for res in [err,ee]] for g in groups]
    bounds=np.percentile(changes[1:],[2.5,97.5],axis=0).T
    out[label+'/exact']=dict(contrasts=changes[0],intervals=bounds.tolist(),rms=rms)
    fmt=lambda t:', '.join('%.3f'%i for i in t)
    arows.append(' & '.join([label,*['%.3f [%.3f, %.3f]'%(p,*ci) for p,ci in zip(changes[0],bounds)],*['%.3f/%.3f'%tuple(r) for r in rms]])+r'\\')
    roots=np.roots(out[label+'/proxy']['quadratic'])
    positive=sorted(t for t in roots if t>0)
    upper=1/max(positive) if len(positive)==2 else 0
    series=[]
    for u in np.unique(np.r_[np.linspace(upper,1/min(positive),33),1.]):
        values=elasticity_profile(u,*[v[augmented_draws[label]] for v in (w,np.log(e/100),np.log(D),D,z,y)])
        series.append([u,values[0],*np.percentile(values[1:],[2.5,97.5])])
    out[label+'/eta_profile']=series
    arr=np.array(series)
    brows.append(' & '.join([label,*['%.3f to %.3f'%(min(col),max(col)) for col in arr.T[1:]]])+r'\\')


i=paper.index('% PATH A:')
j=paper.index(r'\usepackage',i)
paper=paper[:i]+'''% PATH A: Endpoint catch-up, Exact physical-capital transition; results.json /exact.
% PATH B: Endpoint catch-up, Common enrollment elasticity; results.json /eta_profile.
% CHECKS: Section 5 six scatter panels; appendix inventory and results.json country_data.
'''+paper[j:]
paper=paper.replace('The transition estimates favor slower adjustment than a one-third-share physical-only economy predicts.', 'The larger samples adjust more slowly than the physical-only benchmark. With proportional schooling investment, the intermediate sample admits the augmented speed restriction but its growth equation implies a higher physical share than its level equation.')
i=paper.index('Each dot averages'); j=paper.index('The raw slope',i)
paper=paper[:i]+'''Open circles show countries and solid circles show means within fifths of the horizontal variable. Columns run from broad to intermediate to OECD. Horizontal ticks measure initial log income and vertical ticks measure 25-year log income growth. Lower panels remove the linear projection of each variable on investment, schooling, dilution and a constant. '''+paper[j:]
addition=r'''
\subsection*{Exact physical-capital transition}
Write $G_i=C+a\log(s_i/D_i)-z_i$ for the fitted initial log gap and $p_i=\exp[-25D_i/(1+a)]$. The stock solution gives growth net of $.50$ as $a\log[p_i+(1-p_i)\exp(G_i/a)]$. We fit the intercept and positive $a$ by squared log-growth errors, retaining the common efficiency intercept assumption of the linked growth regression. The local equation replaces this expression by $(1-p_i)G_i$. Convexity makes the exact prediction larger at fixed parameters for either sign of a nonzero gap.
\begin{center}\resizebox{\linewidth}{!}{\begin{tabular}{lccc ccc}
&\multicolumn{3}{c}{Physical share contrasts [paired 95 percent interval]}&\multicolumn{3}{c}{Growth RMS, local/exact}\\
Group&Local minus level&Exact minus level&Exact minus local&Small&Middle&Large\\\hline
'''+ '\n'.join(arows)+r'''
\end{tabular}}\end{center}
The final columns split countries into thirds by absolute local fitted gap, keeping the groups fixed across fits. Intervals use 399 paired country resamples with all three equations refitted. The exact equation increases the estimated share discrepancy in every sample. Even in the broad group, where the largest gaps show a reduction in growth RMS, the paired share difference widens. In the intermediate group the large-gap RMS barely changes. An exact two-stock comparison would require the initial stock mix or a restriction placing countries on the stationary ray.
\subsection*{Common enrollment elasticity}
For each fixed $u=1/\eta$ we use $w=\log(s/D)$ and $v=\log E-u\log D$. With level slopes $a,f$, the human investment elasticity in the structural gap is $b=uf$ and the physical share is $a/(1+a+uf)$. The linked growth fit imposes $a+uf=1/c-1$. We use 33 equally spaced reciprocal elasticities across the positive level confidence set, adding proportionality and evaluating an unbounded upper tail at its $u=0$ limit. At each value we refit both equations in the same 399 country resamples. Entries span the grid and the percentile limits are pointwise, conditional on the chosen elasticity.
\begin{center}\begin{tabular}{lccc}
Group&Growth minus level $\alpha$&Lower 95\% limit&Upper 95\% limit\\\hline
'''+ '\n'.join(brows)+r'''
\end{tabular}\end{center}
'''
addition+=r"""
The growth equation assigns more weight to physical capital throughout each grid. The broad and intermediate pointwise intervals exclude zero across the grid. In the OECD sample the sign of the point estimate persists, but the interval can include zero. The income endpoints therefore give a more stable comparison of physical shares in the two larger groups, conditional on a common education conversion within each group. Direct spending and the initial mix remain unobserved.
"""
paper=paper.replace(r'\section{Returns',addition+r'\section{Returns')
out['country_data']=list(csv.reader(open('inputs/input-1.csv')))
assert out['country_data'][1:]==rows and all(len(r)==10 for r in rows)
counts=[sum(r[j]=='' for r in rows) for j in range(4,10)]
paper=paper.replace('The released input-1.csv preserves all observations, historical membership flags, percent units and missing cells. The manuscript reports sample aggregates.',rf'The accompanying results.json (country\_data) contains the header and all {len(rows)} economy rows in released order, retaining original strings, flags and empty cells. The broad, intermediate and OECD flags select 98, 75 and 22 economies. In column order, the two income endpoints are comparable dollars per person aged 15--64, followed by aggregate and working-age annual growth, investment and schooling in percent. Missing counts for these six columns are '+', '.join(map(str,counts))+'.')
Path('results.json').write_text(json.dumps(out,indent=2))
Path('manuscript.tex').write_text(paper)
