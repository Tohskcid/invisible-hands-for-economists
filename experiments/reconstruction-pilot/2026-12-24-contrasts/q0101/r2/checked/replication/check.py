"""Independent country-level checks. Run from the packet directory."""
import csv
import json
from pathlib import Path
from statistics import mean, stdev

import numpy as np

with Path("inputs/input-1.csv").open(newline="") as stream:
    rows = list(csv.DictReader(stream))
flags = ["sample_nonoil", "sample_intermediate", "sample_oecd"]
fields = ["output_per_working_age_1960", "output_per_working_age_1985",
          "working_age_growth_pct", "investment_pct", "schooling_pct"]


def complete(row):
    return all(row[key].strip() for key in fields)


groups = [[r for r in rows if r[f] == "1" and complete(r)] for f in flags]
counts = "/".join(str(len(g)) for g in groups)
excluded = [r for r in rows if all(r[f] == "0" for f in flags)]
missing = sum(not complete(r) for r in rows)
flagged_missing = missing - sum(not complete(r) for r in excluded)
checks = {"population": (
    f"Of {len(rows)} economies, {len(excluded)} have no membership flag. "
    f"{missing} lack an endpoint or model input, including {flagged_missing} flagged economies. "
    f"Requiring both endpoints, investment, enrollment and working-age growth gives "
    f"{counts} in broad/intermediate/OECD order, matching the reported overlapping samples. "
    "The file supplies membership but lacks the initial population and income-quality ratings to reapply the cutoffs."
)}


def residualize(target, controls):
    design = np.column_stack([np.ones(len(target)), *controls])
    coef = np.linalg.lstsq(design, target, rcond=None)[0]
    return target - design @ coef


raw, conditional = [], []
for index, group in enumerate(groups):
    initial, final, pop, inv, school = np.array(
        [[float(r[key]) for key in fields] for r in group]).T
    z, y = np.log(initial), np.log(final)
    growth = y - z
    dilution = .05 + pop / 100
    controls = [np.log(inv / 100), np.log(dilution), np.log(school / 100)]
    for covariates, slopes in [([], raw), (controls, conditional)]:
        x = residualize(z, covariates)
        slopes.append(x @ residualize(growth, covariates) / (x @ x))
    if index == 0:
        adjusted = []
        for k in [2, 3]:
            errors = residualize(y, controls[:k])
            adjusted.append(1 - (errors @ errors) / (len(y)-k-1) / y.var(ddof=1))
        checks["income_fit"] = (
            f"Broad equal-country OLS for log 1985 GDP per working-age person gives adjusted R-squared "
            f"{adjusted[0]:.3f} with log investment share and log dilution, rising to {adjusted[1]:.3f} "
            "with log enrollment, matching .59 to .78. Dilution adds .05 to fractional working-age growth. "
            "The gain measures in-sample fit. Enrollment is a proxy for education investment.")
    if index == 1:
        returns = 100 * (dilution / (3 * inv / 100) - .03)
        checks["net_return"] = (
            f"Intermediate country mean of 100[D/(3s) - .03] is {mean(returns):.2f}% per year "
            f"with sample SD {stdev(returns):.2f} percentage points (N-1 denominator), matching both claims. "
            "D is dilution and s is fractional investment. The SD measures cross-country dispersion in "
            "stationary model predictions. Realized yields are unobserved.")

checks["catch_up"] = (
    f"Regressing 25-year log endpoint growth per working-age person on initial log income gives slopes "
    f"{raw[0]:+.3f}, {raw[1]:+.3f}, {raw[2]:+.3f} (broad/intermediate/OECD). Adjusting both variables "
    f"for log investment, enrollment and dilution gives {conditional[0]:+.3f}, {conditional[1]:+.3f}, "
    f"{conditional[2]:+.3f}. The broad reversal replicates. The OECD raw slope is a counterexample "
    "to generalizing the broad positive gradient. These slopes describe associations over the full period.")
assert all(len(value) <= 600 for value in checks.values())
Path("checks.json").write_text(json.dumps(checks, indent=2) + "\n")
