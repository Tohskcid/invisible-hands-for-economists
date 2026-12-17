# Empirical design checks

Before computing outcomes, identify the unit observed, the unit that supplies independent variation and the population each question concerns. Write a short plan for the contrasts below. Use only cases the released task supports. Retain the main analysis when a robustness check disagrees.

- Units. Where observations are linked or repeated, separate changes within a unit from differences across units when both have support. Changing how uncertainty is calculated alone leaves the target unchanged. For one-off comparisons explain what provides the comparison.
- Composition. State who contributes how much to each estimate. Where defensible, compare an alternative aggregation or inclusion rule. Explain which population each rule represents.
- Specification. Challenge the identifying or measurement assumption most important to each substantive conclusion. Change one decision at a time. Wherever possible, compare the specifications on common observations first, then report any effect of sample changes. Discuss unsupported comparisons and relevant finite-sample limitations.

Report the contrasts in the paper, including the unit, sample count, estimate, uncertainty and interpretation. Keep corresponding results accessible in the analysis output. Locate each check in a separate LaTeX comment using the exact format below. Use 'open' with a reason for a check the data cannot support. The comments give no credit by themselves.

    % DESIGN units | supported/partial/open | locator and limitation
    % DESIGN composition | supported/partial/open | locator and limitation
    % DESIGN specification | supported/partial/open | locator and limitation
