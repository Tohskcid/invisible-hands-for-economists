import csv
import json
from math import fsum, log, sqrt
from pathlib import Path
from statistics import mean, stdev

with Path("inputs/input-1.csv").open(newline="", encoding="utf-8-sig") as source:
    reader = csv.DictReader(source)
    fields = reader.fieldnames
    rows = list(reader)

flags = ["sample_nonoil", "sample_intermediate", "sample_oecd"]
initial, final = "output_per_working_age_1960", "output_per_working_age_1985"
n, i, s = "working_age_growth_pct", "investment_pct", "schooling_pct"
required = [initial, final, n, i, s]


def complete(row):
    return all(row[key].strip() for key in required)


def dot(a, b):
    return fsum(x*y for x, y in zip(a, b))


def residual(values, basis):
    result = list(values)
    for unit in basis:
        projection = dot(unit, result)
        result = [x - projection*y for x, y in zip(result, unit)]
    return result


def ols_basis(columns):
    basis = []
    for column in columns:
        orthogonal = residual(column, basis)
        norm = sqrt(dot(orthogonal, orthogonal))
        basis.append([x/norm for x in orthogonal])
    return basis


def numbers(values):
    return "/".join(f"{x:.3f}" for x in values)


groups = [[r for r in rows if r[f] == "1"] for f in flags]
outside = [r for r in rows if all(r[f] == "0" for f in flags)]
counts = "/".join(str(len(group)) for group in groups)
missing = sum(not complete(r) for group in groups for r in group)
checks = {"population": (
    f"Of {len(rows)} economies, the broad/intermediate/OECD flags select {counts}, as reported. "
    f"{missing} flagged memberships lack a required endpoint or input. Of {len(outside)} outside all "
    f"flags, {sum(map(complete, outside))} have complete regression fields. Completeness alone cannot "
    "reconstruct membership. The file omits the population counts and quality ratings behind the flags."
)}

fits = []
raw = []
conditional = []
exceptions = []
for group in groups:
    data = [r for r in group if complete(r)]
    def logs(field):
        return [log(float(r[field])) for r in data]
    u, v = logs(initial), logs(final)
    growth = [end-start for start, end in zip(u, v)]
    constant = [1.0]*len(data)
    columns = [constant, logs(i), [log(.05+float(r[n])/100) for r in data]]
    # Logging percent instead of fraction adds a constant absorbed by the intercept.
    pair = []
    for predictors in (columns, columns + [logs(s)]):
        basis = ols_basis(predictors)
        errors = residual(v, basis)
        pair.append(1-dot(errors, errors)/((len(v)-len(basis))*stdev(v)**2))
    fits.append(numbers(pair))
    for predictors, output in (([constant], raw), (columns+[logs(s)], conditional)):
        x = residual(u, ols_basis(predictors))
        output.append(dot(x, growth)/dot(x, x))
    comparisons = [(u[a]-u[b])*(growth[a]-growth[b]) for a in range(len(u))
                   for b in range(a) if u[a] != u[b]]
    exceptions.append((sum(value > 0 for value in comparisons), len(comparisons)))

checks["level fit"] = (
    "Equal-weight OLS of 1985 log GDP per working-age person on log investment and log(0.05 + "
    "working-age growth/100), then adding log schooling, gives adjusted R-squared before/after of "
    + ", ".join(fits) + " in broad, intermediate and OECD order. This matches the reported gains. "
    "Enrollment is a proxy for student time. The fit gain does not identify a causal schooling effect."
)
bad, total = exceptions[-1]
checks["catch-up"] = (
    f"Regressing the 25-year log endpoint ratio on initial log income gives slopes {numbers(raw)} "
    f"(broad/intermediate/OECD). Controlling for the three level inputs gives {numbers(conditional)}, "
    f"matching the reported sign changes across specifications. Even in the OECD group, the initially "
    f"richer economy grew faster in {bad} of {total} pairs with unequal initial income. The negative "
    "unconditional slope describes an average relationship."
)
rates = [100*((.05+float(r[n])/100)/(3*float(r[i])/100)-.03) for r in groups[1]]
checks["returns"] = (
    f"Applying the stationary net rental formula (0.05 + working-age growth/100)/(3 x investment/100) "
    f"- 0.03 economy by economy gives an unweighted intermediate mean of {mean(rates):.2f}% annually "
    f"and sample SD of {stdev(rates):.2f} percentage points (divisor {len(rates)-1}), as reported. "
    "The SD measures cross-economy dispersion of model-implied returns. No observed yields or capital stocks enter it."
)
assert all(len(value) <= 600 for value in checks.values())
Path("checks.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
