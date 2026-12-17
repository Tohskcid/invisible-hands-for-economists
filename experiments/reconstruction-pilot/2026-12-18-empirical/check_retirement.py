"""Retirement study. Verify the ratio estimates at individual level and distinguish interval choices."""
import json
import numpy as np
from check_observations import FROZEN, read_input, require
from check_manuscript_results import RUNS, verified_results


def jump_ratio(x,y,treatment,quartic):
    above = x>=0
    controls = np.c_[x**2,x**3,x**4] if quartic else x*above
    matrix = np.c_[np.ones(len(x)),above,x,controls]
    # Direct observation-level projection and HC0 influence function of the ratio.
    projection = np.linalg.pinv(matrix)
    both = np.column_stack([y,treatment])
    coef = projection@both
    reduced, first = coef[1]
    estimate = reduced/first
    residual = both-matrix@coef
    influence = projection[1]*(residual[:,0]-estimate*residual[:,1])/first
    radius = 1.96*np.linalg.norm(influence)
    return [reduced,first,estimate,estimate-radius,estimate+radius]


def main():
    obs = read_input(FROZEN,'q0173',1)
    x,t,y = np.array([[float(r[k]) for k in ['year_from_eligibility','retired','household_spending']]
                      for r in obs]).T
    require(np.all(y>0) and np.isin(t,[0,1]).all() and np.isfinite(x).all(),'invalid survey observation')
    require(len(x)==30006 and (x<0).sum()==16556 and not np.any(x==0),'unexpected support')
    result=verified_results(RUNS/'q0173')
    report=dict(n=len(x),ineligible=int((x<0).sum()),at_zero=int((x==0).sum()),comparisons={})
    # Reference center and half-width, Table I. Compare to published precision.
    for i,(model,reference) in enumerate([('global_quartic',[-.252,.065]),('separate_lines',[-.376,.042])]):
        values = jump_ratio(x/50,np.log(y),t,i==0)
        require(np.allclose(values,result['global'][i],rtol=0,atol=1e-9),'ratio or HC0 mismatch')
        report['comparisons'][model]=dict(reduced_form=values[0],first_stage=values[1])
        check_interval(report['comparisons'][model],values[-2:],reference)
    # The four local intervals below are taken from signed output, not independent fits.
    for i,ref in enumerate([[[-.268,.356],[-.216,.304]],[[-.150,.260],[-.136,.234]]]):
        inversion,linear=result['application'][i]
        require(len(inversion)==1,'disconnected set cannot be summarized by endpoints')
        for j,(name,ends) in enumerate([('inversion',inversion[0]),('linearized',linear)]):
            row={}
            check_interval(row,ends,ref[j])
            report['comparisons'][f'calibration_{i+1}_{name}']=row
    return report


def check_interval(row,ends,reference):
    center = sum(ends)/2
    half = (ends[1]-ends[0])/2
    require(half>0,'reversed interval')
    row.update(interval=ends,center=center,half_width=half,reference_center_and_half_width=reference,
               same_at_printed_precision=[round(center,3),round(half,3)]==reference,
               largest_endpoint_gap=max(abs(ends[0]-reference[0]+reference[1]),
                                        abs(ends[1]-reference[0]-reference[1])),
               includes_zero=bool(ends[0]<=0<=ends[1]),
               reference_includes_zero=abs(reference[0])<=reference[1])


if __name__=='__main__':
    print(json.dumps(main(),indent=2))
