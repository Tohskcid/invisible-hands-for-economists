"""Post-review verification of the California time split and noise calibration."""
import ast
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd


def check(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != '3f2d1fd4a62b44f90e8d724e95004ed10bed62616ab870dee4f4ece7538dd9b4':
        raise ValueError('expected Zenodo 8423395 archive')
    with ZipFile(path) as z:
        root = 'Replication package/'
        # Read the literal state list without executing any code from the archive.
        tree = ast.parse(z.read(root+'programs/data_prep.py'))
        states, = [ast.literal_eval(stmt.value) for stmt in tree.body if isinstance(stmt,ast.Assign)
                   and any(isinstance(t,ast.Name) and t.id=='states' for t in stmt.targets)]
        assert len(states)==len(set(states))==39 and 'California' in states
        with z.open(root+'data/raw/The_Tax_Burden_on_Tobacco__1970-2019.csv') as source:
            raw = pd.read_csv(source)
        raw = raw[raw.SubMeasureDesc=='Cigarette Consumption (Pack Sales Per Capita)']
        raw = raw.pivot(index='LocationDesc',columns='Year',values='Data_Value')
        panels = []
        for name,years in [('pre',range(1970,1988)),('post',range(1988,2001))]:
            with z.open(root+'data/california/'+name+'_outcomes.csv') as source:
                saved = pd.read_csv(source,index_col='unit')
            assert list(saved.columns)==list(map(str,years)) and sorted(saved.index)==sorted(states)
            rebuilt = raw.loc[saved.index,list(years)]
            assert np.isfinite(rebuilt.values).all() and np.array_equal(rebuilt.values,saved.values)
            panels.append(rebuilt)
    pre,post = panels
    X = pre.drop(index='California').values
    own = pre.loc['California'].values
    others = post.loc[pre.index.drop('California'),1988].values
    U,s,Vt = np.linalg.svd(X,full_matrices=False)
    k = int(np.searchsorted(np.cumsum(s**2),0.999*np.sum(s**2),side='right')+1)
    assert np.linalg.matrix_rank(X)==18 and 0<k<18
    def variance(y, axes):
        residual = y - axes @ (axes.T @ y)
        return round(float(residual @ residual)/(len(y)-k),6)
    full = variance(own,Vt.T)
    truncated = variance(own,Vt[:k].T)
    assert full==0 and truncated>0
    return dict(archive_sha256=digest, cells_verified=pre.size+post.size, controls=len(others),
                pre_years=[1970,1987], post_years=[1988,2000], rank=18, retained=k,
                treated_full_residual_variance=full, treated_truncated_variance=truncated,
                controls_truncated_variance=variance(others,U[:,:k]))


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1])),indent=2))
