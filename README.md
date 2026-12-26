# Invisible Hands for Economists

An auditable economics-research skill that turns a research question into an evidence-backed empirical, theoretical, or structural manuscript. It uses tool-acquired literature and data, a provenance graph, design-specific validity checks, competing-mechanism tests, reproducible result bindings, and adversarial review. A failed hard gate returns the research process to the relevant stage instead of allowing unsupported prose.

## Blind reconstruction workflow

For published-paper tasks, the [batch runner](scripts/run_reconstruction_batch.py) now uses two independent editorial rounds by default. The [editorial loop](scripts/revise_reconstruction.py) stores each report, revision and replay check. Use `--rounds 0` with a separate output directory to run a one-draft control.

```mermaid
flowchart TD
  S["Original article and supplements"] --> R["Full reading and independent leakage review"]
  R -->|hold| H["Repair and review a new version"]
  H --> R
  R -->|pass| F["Freeze public question, constraints and permitted data"]
  F --> D["Author writes initial draft"]
  F -. optional second draft .-> I["Independent author starts from the same packet"]
  I --> IV["Compile and replay the independent submission"]
  IV -. compare once .-> B1
  D -. optional .-> E["Blind reader inventories evidence in both drafts"]
  IV -. optional .-> E
  E --> B1
  D --> B1["Blind referee 1 identifies two paths and tests"]
  B1 --> A1["Author pursues both paths and compares evidence"]
  A1 --> V1["Compile and replay revision 1"]
  V1 -->|pass| B2["New blind referee challenges the revised paper"]
  V1 -. optional after replay .-> C["Independent analyst tests claims on the public data"]
  C -->|clean rerun| B2
  B2 --> A2["Author tests objections and revises again"]
  A2 --> V2["Compile and replay revision 2"]
  V2 -->|pass| Q["Lock final paper and independent quality score"]
  Q --> G["Separate evaluator scores historical coverage"]
  R --> P[("Sealed reference and rubric")]
  P --> G
```

Run a paired study through the team entry point. A new private output directory keeps the starting draft and both revisions together.

```bash
python3 scripts/run_research_team.py reconstruct output/study/candidates.json output/study/revisions --compare-drafts
```

Add `--second-draft` to this command to test independent drafting. The ordinary and experimental branches start with the same primary draft. Only the first experimental referee sees the additional anonymized paper, code and results. The revision author sees that referee’s report. Both branches complete two rounds before grading. See the [comparison instructions](references/reconstruction_second_draft.md) and [execution guide](references/benchmark_curation.md).

With `--second-draft --inventory-first`, a separate blind reader also inspects both initial submissions. Only the first experimental referee receives the reader’s inventory. For long empirical simulations, `--compute-seconds 10800` splits each revision in both branches into code preparation, a clean calculation and a tool-free manuscript edit. Set `ECON_REPLAY_SECONDS` separately for the independent rerun. These options are experimental. Use a fresh output directory for each design.

Add `--replication-check` to a data-backed batch to have an independent analyst recompute two to four claims from the first revision in each branch. Only the second referee receives the findings after a clean rerun. With paired drafting, both branches get this check so that the comparison still measures the extra draft under a common review procedure.

## Independent research teams

Use [the three-arm comparison](experiments/reconstruction-pilot/2026-12-24-teams/README.md) on one independently reviewed, frozen empirical release. The control follows the original serial research roles under a closed evidence policy. The current workflow uses the default two revisions. The new workflow gives each team a distinct research brief. A fresh author recomputes the integrated paper from the selected evidence.

```mermaid
flowchart TD
    P[Approved public question and data] --> O[Original roles under blind conditions]
    P --> C[Current two-round blind review]
    P --> R[Planner assigns four independent routes]
    R --> T[Four separate manuscripts and analyses]
    T --> X[Replay each submission and cross-review anonymously]
    X --> E[Editor checks disagreements and selects evidence]
    E -->|one additional route if needed| B[New brief and independent submission]
    B --> X
    E --> I[Integrate and independently replay]
    E -->|learn-from| S[Specialist reviews all routes and the editor decision]
    S --> I
    I --> V[Two fresh committee votes]
    V -->|one revision if requested| I
    V -->|record final verdict| L[Lock every final submission]
    V -->|optional evolution| D[Audit the verified team archive on public evidence]
    D --> F[Reflect on complementary approaches and draft a variant]
    F --> M[Replay and check for lost evidence]
    M -->|eligible| W[Two blind votes in opposite orders]
    W -->|unanimous improvement| K[Promote challenger]
    W -->|otherwise| U[Retain incumbent]
    M -->|regression| U
    U --> N[Archive the decision]
    K --> N
    N -->|one more generation| F
    N -->|after two| L
    O --> L
    C --> L
    L --> Q[Lock all independent quality scores]
    Q --> G[Separate reference grading]
    G -->|paired| J[Two joint manuscript reviews in opposite orders]
    G -->|claims| Z[Match supported claims to sealed reference items]
    Z -->|other studies only| A
    G -->|numeric aggregates from other studies| A[Independent architecture reviewer]
    A -->|learn-from on a new study| S
    A -->|focus for a new study| F
    A -->|adapt-from| H[Additional arm with post-integration review]
```

```bash
python3 scripts/run_research_team.py compare output/study/frozen/q001 output/trials
python3 scripts/run_research_team.py compare output/study/frozen/q002 output/trials --adapt-from output/trials/q001
python3 scripts/run_research_team.py compare output/study/frozen/q002 output/trials --stage check-flags
```

After every score is locked, `check-flags` sends each critical allegation and the anonymous submission to a fresh reviewer. The reviewer checks whether the submission supports or contradicts the allegation, or leaves it unresolved. The private `flag-checks` receipts stay separate from the frozen scores. Verify disputed numbers against the underlying files before interpreting error counts.

Repeat the same command to resume. Use separate private directories for different protocols. The optional fourth arm tests a fixed specialist chosen by a tool-free adviser using only numeric development summaries. Its explanation never enters a research brief. The original three submissions remain fixed. Each case stores verdicts, verification records, quality and reference locks, and a results file. A revision cap can leave unresolved objections.

The [conditions study](experiments/reconstruction-pilot/2026-12-25-conditions/README.md) keeps three arms. Use `--learn-from` for a specialist **before** synthesis. Supply completed studies with distinct source documents. Use `paired` only after all three individual grades are locked. These additional judges see the anonymous manuscripts, reference and rubric. They do not see the code, scores or author conversations.

```bash
python3 scripts/extend_reconstruction.py output/study output/private/extension.json
python3 scripts/run_research_team.py compare output/study/frozen/q003 output/new-trials --learn-from output/trials/q001
python3 scripts/run_research_team.py compare output/study/frozen/q003 output/new-trials --stage paired
```

## Evolutionary comparison

The [four-arm experiment](experiments/reconstruction-pilot/2026-12-27-evolution/README.md) keeps the three controls fixed. Its fourth workflow shares the team archive. Blind analysts audit variable definitions, transformations, models and supported claims. Two generations use those audits to suggest and test changes. The incumbent survives any loss of measured coverage, precision or design scores and any split vote. Only the separate post-lock evaluation uses reference claims.

Run the stages explicitly in a new private directory. The default three-arm command grades immediately, closing that study to further writing. Use independently approved releases and completed development studies from different articles.

```bash
set -e
study=output/study/frozen/q003
runs=output/evolution
for stage in original current; do
    python3 scripts/run_research_team.py compare "$study" "$runs" --stage "$stage"
done
for stage in teams evolution; do
    python3 scripts/run_research_team.py compare "$study" "$runs" --stage "$stage" --learn-from output/trials/q001
done
for stage in grade claims paired check-flags; do
    python3 scripts/run_research_team.py compare "$study" "$runs" --stage "$stage"
done
```

For a retrospective run, skip the first three stages and add `--reuse-controls output/trials/q003` to the evolution stage. This verifies the previous release, model, submissions and execution histories before reusing the controls. Charge the team workflow once plus the extra evolution sessions when reporting standalone cost. A retained manuscript can receive different scores from fresh judges. Check its submission receipt before attributing any difference to the workflow.

When the development archive contains unchanged team submissions, the adviser also receives aggregate counts of unchanged papers, votes and ties. It may choose `revision` to pass the current study’s earlier blind vote reasons to its next reflection. The adviser never sees those reasons. The two-vote rule and the evidence checks still apply.

## Original research flow

```mermaid
flowchart TD
    subgraph Scope["1. Research Question and Contribution"]
        Q["One-sentence research question"] --> BL["Baseline literature search"]
        Q --> FL["Frontier search<br/>new and low-citation work"]
        BL --> CP1{"Researcher checkpoint<br/>scope and contribution"}
        FL --> CP1
        CP1 --> RC["Research contract<br/>outlet, estimand, budget, stop rule"]
    end

    subgraph Design["2. Method and Evidence Obligations"]
        RC --> MODE{"Research mode"}
        MODE -->|Empirical| E["Identification design<br/>data and inference"]
        MODE -->|Theory| T["Definitions, assumptions<br/>proof obligations"]
        MODE -->|Structural| S["Moments, solver<br/>identification and holdout"]
        E --> CP2{"Researcher checkpoint<br/>design and data lock"}
        T --> CP2
        S --> CP2
    end

    subgraph Iteration["3. Bounded Research Iteration"]
        CP2 --> ACQ["Tool-acquired evidence<br/>sources, licenses, hashes"]
        ACQ --> RUN["Reproducible analysis<br/>tables, figures, proofs"]
        RUN --> MC["Mechanism challenge<br/>alternatives and falsification"]
        MC --> LEDGER[("Append-only research ledger<br/>provenance and result bindings")]
        LEDGER --> G{"Deterministic audit gates"}
        G -->|fail| FAIL["Classify failure stage"]
        FAIL --> DREAM["Dream-RSI policy<br/>recommend next bounded action"]
        DREAM --> ACQ
        FAIL -->|material scope change| CP2
    end

    subgraph Delivery["4. Delivery and Adversarial Review"]
        G -->|pass| COV["Manuscript coverage<br/>claim-evidence graph"]
        COV --> AR["Adversarial review<br/>identification, mechanism, data"]
        AR --> RA["Replication and layout audit<br/>master script and rendered PDF"]
        RA -->|fail| FAIL
        RA -->|pass| M["Verified manuscript<br/>and replication package"]
    end
```

Core guarantees:

- New and low-citation work remains eligible through separate frontier-search lanes.
- Model memory is not accepted as literature or data evidence.
- Quantitative claims require hash-bound data provenance and generated results.
- Research outputs must be separated into purpose-named folders for manuscripts, references, PDFs, figures, tables, code, data, models, and audit artifacts.
- Identification and economic mechanisms are audited separately.
- Formal claims distinguish paper proofs, proof sketches, and Lean-verified theorems.
- Manuscript delivery requires complete section coverage, central-claim review, and rendered LaTeX inspection.

## Dream-RSI iteration

The optional Dream-RSI loop learns which action kinds most effectively resolve each failed research stage. It uses append-only discovery histories and deterministic package-gate progress as feedback. Coefficients, p-values, effect direction, and agreement with researcher intuition never enter the policy reward.

```bash
# Learn/update a stage-conditioned policy from prior trajectories
python3 scripts/dream_replay_simulator.py \
  --tree research/discovery_tree.jsonl \
  --policy-out research/dream-policy.json

# Run a bounded online loop through an explicit action adapter
python3 scripts/dream_replay_simulator.py --online \
  --tree research/discovery_tree.jsonl \
  --policy research/dream-policy.json \
  --actions research/dream-actions.json \
  --adapter scripts/research_action_adapter.py \
  --root . --config research/package.json \
  --max-steps 10 --max-cost 50
```

See [Dream-RSI research iteration](references/dream_rsi.md) for the action and adapter contracts. Online execution stops on package completion, budget exhaustion, a block, or a researcher checkpoint.

## Skill, MCP, and one-shot execution

The [Agent Skill](SKILL.md) directs research from the initial question through sources, analysis, manuscript, review, and release. The [execution guide](references/workflow_execution.md) defines the frozen contract and repeated `next_tasks` loop. `run_research_workflow.py` audits supplied artifacts; `run_research_team.py` launches separate Codex CLI research agents with a bounded budget and hard literature, evidence, and review gates. An original-publication goal cannot proceed to design on a signed replication/duplicate decision; the runner records a bounded contribution branch and retries the literature/prior-art stage.

```bash
python3 scripts/run_research_team.py --root /absolute/path/to/research-project \
  --contract research/contract-input.json --max-rounds 2 --json
```

New autonomous manuscripts use package `protocol_version: "2"`, including a retained full-text prior-art review and a hash-bound exploration ledger. A passing file check does not certify scholarly originality or journal acceptance.

For clients that support MCP, install the optional `mcp` dependency (Python 3.11+) and launch a local stdio server bound to one project:

```bash
uv run --no-project --with 'mcp>=2,<3' python scripts/econ_mcp_server.py --root /absolute/path/to/research-project
```

The server exposes `project_status`, `audit_package`, `run_workflow`, and `run_iteration`, plus the `econ://workflow` resource and `research_question` prompt. `run_iteration` executes only declared `research/dream-actions.json` commands. A stopped action retains an in-flight receipt and is not blindly rerun. Configure the MCP host with the absolute path to `scripts/econ_mcp_server.py` and a project-specific `--root`.

Full manuscript profiles require a PI-accepted [multi-agent handoff report](references/team_workflow.md), an independent substantive review, and a limitations section. Empirical, descriptive, structural, and replication research rejects proxy datasets whenever data is declared. Simulation is reserved for theory validation or isolated engineering tests. A failed workflow returns `rework_plan` with the earliest stage to revisit and the downstream stages to regenerate. The CLI runner actually dispatches agents and stores receipts; static package checks cannot establish the truth of self-reported research judgments.

## Install

### Codex

```bash
codex plugin marketplace add Tohskcid/invisible-hands-for-economists --ref main
codex plugin add invisible-hands-for-economists@invisible-hands
```

### Claude Code

```bash
claude plugin marketplace add Tohskcid/invisible-hands-for-economists
claude plugin install invisible-hands-for-economists@invisible-hands
```

### Google Antigravity

```bash
agy plugin install https://github.com/Tohskcid/invisible-hands-for-economists
```

Direct skill installations remain supported:

```bash
git clone https://github.com/Tohskcid/invisible-hands-for-economists.git \
  "$HOME/.agents/skills/econ-research-lab"

git clone https://github.com/Tohskcid/invisible-hands-for-economists.git \
  "$HOME/.claude/skills/econ-research-lab"

git clone https://github.com/Tohskcid/invisible-hands-for-economists.git \
  "$HOME/.gemini/config/skills/econ-research-lab"
```

## Core tools

| Tool | Purpose |
|---|---|
| `search_literature.py` / `check_topic_survey.py` | Acquire current literature evidence and gate contribution claims |
| `check_data_provenance.py` | Verify source, license, schema, acquisition, and hashes |
| `check_design_audit.py` / `check_mechanism_audit.py` | Challenge identification and claimed channels |
| `validate_research_manifest.py` / `audit_claims.py` | Validate the provenance and argument graph |
| `check_result_bindings.py` | Bind manuscript numbers to generated results |
| `check_manuscript_coverage.py` / `check_logic_review.py` | Gate section completeness and central claims |
| `check_lean_proof.py` | Verify locked Lean statements, proof terms, and axioms |
| `check_latex.py` | Compile, inspect logs, render, and bind visual review |
| `check_project_layout.py` | Block delivery when research artifacts are mixed or outside purpose-named folders |
| `check_research_package.py` | Run all applicable delivery gates and return failed iteration stages |
| `run_replication.py` / `run_research_workflow.py` | Replay generated results in a temporary copy and audit frozen-contract delivery checks |
| `run_research_team.py` | Dispatch bounded Codex CLI research roles and route failures back to the earliest required stage |
| `econ_mcp_server.py` | Expose those checks and bounded iteration through a local MCP server |
| `check_research_team.py` / `check_substantive_review.py` | Check multi-agent handoffs, independent review, and stated limitations |
| `dream_replay_simulator.py` | Learn a safe research-action policy and run bounded online iterations |

## Verify

```bash
python3 -m unittest discover -s tests -q
python3 scripts/validate_library.py --json
uvx --from skills-ref agentskills validate skills/econ-research-lab
uv run --no-project --with 'mcp>=2,<3' python -m unittest tests.test_mcp_server
```

## Benchmark paper collection

Collect DOI-deduplicated metadata from five general economics journals without topic or citation-count filters:

```bash
python3 scripts/collect_papers.py --out output/paper-corpus discover \
  --from-year 2024 --to-year 2024 --pages 1 --rows 100
```

Repeat to resume. Public PDFs can be acquired separately with `acquire --doi DOI --url URL`. See [paper collection and benchmark curation](references/benchmark_curation.md) for source checks, full-text reading, bounded answer-free tasks, and private answer records. The collector does not itself read papers or certify that tasks are free of answer leakage. Keep the collection outside author workspaces; no HPC credentials belong in this repository.

The [November 2026 reconstruction pilot](experiments/reconstruction-pilot/2026-11-22/README.md) reports two published-paper tasks, the agent submissions, independent scores, and [additional research questions from quantitative syntheses](experiments/reconstruction-pilot/2026-11-22/research-directions.md).

The [next reconstruction round](experiments/reconstruction-pilot/2026-11-22-round2/README.md) tests a revised author workflow on new papers and provides the repeatable full-text-to-manuscript pipeline.

The [six-paper blind retest](experiments/reconstruction-pilot/2026-12-17-retest/README.md) compares revised manuscripts with the best prior scores for each task. It reports changes by rubric item, empirical replay checks and delivery within the original time limit.

The [two-round study](experiments/reconstruction-pilot/2026-12-17-revisions/README.md) follows six earlier drafts and two first-time tasks through both blind rounds. It links the reports, manuscripts, item scores and a sensitivity check for different judgments of retained arguments.

The [empirical experiments](experiments/reconstruction-pilot/2026-12-18-empirical/README.md) test a second independent draft, distinguish reproducible data comparisons from manuscript scores, and trace disputed judgments to numbered passages.

The [paired experiments](experiments/reconstruction-pilot/2026-12-24-contrasts/README.md) compare author instructions and test when a separate evidence reader helps. The [new empirical intake](experiments/reconstruction-pilot/2026-12-24-empirical/README.md) tracks the new papers and explains which packets are withheld before writing.

## Research roadmap

See the [harness optimization research plan](docs/research/harness-optimization-plan.md) (Traditional Chinese) for the proposed implementation work packages, controlled evaluation, milestones, and acceptance criteria grounded in the reconstruction pilot.

The [workflow implementation status](docs/research/workflow-implementation-status.md) records engineering tests, the real-data pilot, failed research gates, and remaining work toward one-shot paper completion.

MIT Licensed.
