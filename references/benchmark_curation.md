# Paper collection and benchmark curation

Use when asked to read economics papers and automatically prepare bounded research tasks without revealing their answers. The curator reads the answers; it must not later act as the reconstruction author. Use the existing [historical protocol](../experiments/new-topic-blind/PROTOCOL.md) for dates, contamination, sealing, and evaluation.

## Collect before reading

With a collected catalog, build a private list of licensed PDF locations and record what each provider actually supplies. The first command queries Crossref/OpenAlex metadata, the second checks NIH/NLM PubMed Central, and the third fetches the eligible PDFs. Repeating the commands reuses local receipts. PubMed Central author manuscripts, journal editions and supplemental files have separate version records.

```sh
python3 scripts/queue_open_papers.py --catalog /private/catalog.json --out /private/acquisition index
python3 scripts/collect_pmc_sources.py --catalog /private/catalog.json --acquisition /private/acquisition
python3 scripts/queue_open_papers.py --catalog /private/catalog.json --out /private/acquisition acquire
```

Start with the five general economics journals in `scripts/collect_papers.py`; do not restrict subject areas or citation counts. This is an initial source list, not a claim to cover all economics journals. Crossref journal-article records include corrections and other non-research items: verify article identity, publication status, and amendments before admitting a benchmark.

```bash
python3 scripts/collect_papers.py --out output/paper-corpus discover \
  --from-year 2024 --to-year 2024 --pages 1 --rows 100
```

Repeat the command to continue saved cursors. Each invocation has a page limit per journal/year. `catalog.json` holds DOI-deduplicated metadata, per-query progress and raw-response hash receipts; `raw/` holds source responses. A lock prevents simultaneous writers. An interrupted request leaves its last checkpoint intact. A remote cursor may expire: start a separate output directory for that query and reconcile by DOI; never silently mark it complete. Historical publication dates can change in the provider; this is a captured candidate inventory, not proof of exhaustive coverage.

Select a public full-text URL after checking the publisher or author source, then acquire it explicitly:

```bash
python3 scripts/collect_papers.py --out output/paper-corpus acquire \
  --doi DOI --url PUBLIC_HTTPS_PDF_URL
```

The downloader rejects HTML, limits response size, hashes PDFs and verifies its cache. It does not certify the PDF's identity, license, completeness or contents. Full-text links in Crossref are discovery candidates, not permission to crawl a publisher. Record inaccessible sources; do not bypass authentication or reuse HPC credentials on publishers. Only public URLs without credentials or access tokens belong in the catalog. Full text remains in ignored `output/` or an external private curator workspace, never in the author's checkout or Git.

The script uses Python's standard library and the existing metadata normalizer. It can run on Linux HPC or macOS without GPUs. Use SSH keys, an interactive SSH prompt, or an existing credential manager for remote execution; never embed credentials in scripts, command arguments, job files, logs or this repository. A university compute account does not establish access or bulk-download rights to journal content. Follow [Crossref's API guidance](https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/).

## Meta-analyses for selecting research directions

Search the journal catalog and relevant field journals for quantitative syntheses. Record the DOI, scope and inclusion criteria, empirical units and outcome definition, whether estimates from a single study are dependent, and a concrete question suggested by heterogeneity or missing evidence. Distinguish meta-regressions from narrative reviews and editorial discussions. Date each source against the earliest target version and check whether it cites or reveals the target. Keep later syntheses in the curator’s direction notes. They may motivate future tasks but never supply the target effect, a success threshold, or material for historical authors.

## Read and extract

1. Read the entire main text, relevant appendices, and data documentation using [PDF ingestion](pdf_ingestion.md). Log the exact version, hashes, pages read and missing supplements privately. Abstracts and old benchmark summaries cannot substitute for reading. Missing necessary material makes the task draft or blocked.
2. Extract the actual bounded question: place, time, population, institutional setting, policy exposure, outcomes and available data. For theory, extract primitives, information, feasible actions and the problem to solve. Do not invent geographic or data restrictions when none apply.
3. Separate necessary task boundaries from the author's solution. Keep effect signs, estimates, theorem conclusions, optimal mechanisms, proof strategies and selected estimating specifications private. Data coverage is public context; the final estimation sample or outcome-driven exclusions may reveal the solution. Do not turn a result into an assumption. Retain identifying context essential to the question and record the resulting recognizability risk instead of making the question vague.
4. For every public condition, privately record its source page/label and why it is needed. Distinguish source facts, curator choices and unresolved ambiguity. Do not assume that named data are accessible or that a current data vintage existed before the historical cutoff.

## Two outputs, one handoff

Use a neutral task ID and the existing `public-task.json` convention. Include `question`, `mode`, a `conditions` object (place, period, population, institutions, data or primitives), `available_inputs`, `required_outputs`, `source_restrictions`, and `neutrality_obligation`. Record actual input availability. Add the research budget only when assigned; curation is not authorization to start research. Avoid target title, authors, DOI, answer-bearing filenames or target URLs in the author packet.

Keep `sealed/curation.json` separately: target identity and source receipts; reading coverage; field-to-page mappings; omitted answers; data gaps; evaluation obligations and tolerances; contamination; and review findings. An output folder called `sealed` is only procedural separation, not access control. Store it outside the author's mounted workspace for technical isolation. Hash and timestamp the final public packet and sealed records before dispatch; never overwrite an earlier frozen task.

Before release, independently review both sufficiency and leakage: could another researcher formulate the task from the public packet, and does any sentence supply an answer or a privileged solution step? Use a fresh reviewer when available; that reviewer also must not become the author. Record the review's actual identity and findings. A word filter or JSON validator cannot establish semantic answer-freedom. Do not release a draft as reviewed.

For full-paper reconstruction, keep all required research blocks in the rubric. Missing data can block a block, but does not authorize silently narrowing the target. Report reconstruction fidelity and independent scientific validity separately. Published acceptance is a reference-quality signal, not a certificate that every result is correct.

## Invocation

“Read these papers completely and curate benchmark tasks using benchmark_curation.md. Preserve the concrete research question and resource constraints. Write the public task and private source mappings separately, check sufficiency and answer leakage, and stop before starting an author agent.”

The collector automates acquisition and provenance. Full reading, extraction and semantic review are agent work under this protocol; downloading a PDF does not perform them.

## Batch reading and release

Use a private directory outside every author workspace. The batch reader uses installed Codex with its existing account and Poppler’s `pdfinfo`, `pdftotext`, and `pdftoppm`. Each entry in `candidates.json` represents an identified original whose version and appendix inventory a curator has checked. The catalog and download receipts alone do not establish these facts. Use relative paths inside the private directory and choose a neutral ID such as `q001`.

```json
{
  "cases": [{
    "id": "q001",
    "mode": "theory",
    "target": {"title": "Verified title", "authors": ["Full author name"], "doi": "10.…"},
    "sources": [{
      "id": "article", "role": "main", "file": "originals/q001.pdf",
      "sha256": "<64 hex digits from the verified PDF>", "url": "https://example.org/article.pdf",
      "version": "<edition and pagination>",
      "identity_check": "<how the title, byline, edition, body and end were verified>"
    }],
    "appendix_status": "none",
    "appendix_check": "<where appendices and supplements were checked and what was found>"
  }]
}
```

Use `embedded`, `external`, or `both` for articles with appendices. Add each separately verified PDF with role `appendix` or `documentation`. Record any unresolved material in the inventory. The reader accepts theory, empirical, structural and mixed tasks.

An authenticated journal text can be read even when its data or an appendix are missing. List the specific gaps in the candidate's `pending_materials`; use `appendix_status: "unresolved"` when the appendix inventory itself is open. The same reader examines each available page and stores a private question, necessary conditions, page locators and blocked analyses under `reader-work/<id>/pending-materials.json`. An independent wording review records possible answer leaks or unsupported conditions. The preliminary question stays in the private collection. When the missing files are verified, a complete manifest can reuse the page readings and proceed to the independent release review.

```bash
python3 scripts/read_benchmarks.py /private/collection/candidates.json
```

To prioritize bulk downloads, run `python3 scripts/triage_acquired_papers.py --collection /private/collection/open-acquisition --catalog /private/catalog.json --out /private/collection/content-queue.json`. This local check verifies receipt hashes and captures opening, middle and closing page evidence, edition markers and appendix/data mentions. Scanned pages, repository covers, missing bylines and ambiguous editions are flagged for a curator. No triage category establishes that a paper was read, published in the captured version, or ready for authors.

For each case the reader sends every physical page as a rendered image, together with its complete text layer, to reading sessions in groups of six. It checks for a readable, page-specific note on every page and uses those notes to draft the task, private question-to-page mappings and scoring rubric. Independent review sessions compare the entire packet and rubric with the original pages and every author input. Any page-group hold carries into the aggregate decision. The runner archives the held draft, attempts one source-grounded correction, then obtains fresh page-by-page reviews. A second hold blocks release. Sessions use distinct empty directories without file or search tools. The same model can share prior knowledge across contexts. The substantive judgments and any recognition remain review evidence.

The commands preserve existing case directories and frozen versions. `reader-work/<id>/` caches exact-prompt and rendered-image commitments, responses and turn receipts. Resume an interrupted model call by repeating the reader command. A reviewed draft lives in `cases/<id>/`. Inspect the recorded findings before revising a held draft. Changed frozen cases need a new ID.

### Author inputs and research scope

For empirical and mixed cases, add an `inputs` object to the private candidate. Each key is a neutral author filename such as `inputs/input-001.csv`. Each value supplies a private relative `file`, its `sha256`, and a specific `provenance` statement covering the data, vintage, availability and intended use. The gate streams UTF-8 CSV, TSV, TXT and DAT files for identifier checks. The automatic reviewer receives small text files in full. Declared numeric tables use the whole-file checks described below. Each request uses the actual context limit of the installed model. Preserve page receipts if a large review must be split. An independent reviewer can inspect them with appropriate data tools and sign the same full-file hash and file-specific findings. For other file formats, prepare and validate a neutral, reviewable representation, preserving the source and the conversion receipt privately. Keep unsupported or infeasible inputs recorded as gaps.

Use the appropriate `track` in private records.

| Track | Release evidence |
| --- | --- |
| `packet-only` | Default for a packet with no external inputs. The task must contain the primitives needed for its requested derivations. Any historical priority claim requires separate date evidence. |
| `strict-historical` | Default when data files are supplied. Provide the existing historical protocol’s `timeline` object with both sourced target dates. Every delivered input needs exactly one comparator with `title` equal to its neutral filename and `author_material: true`. Its documented first public date must precede the earliest target date, and it must be independent of the target. |
| `calibration` | Name this track explicitly when using retrospective inputs or only partly feasible data. State data availability in the public `data_access_status`. For each private gap, `calibration.missing_blocks` maps the exact gap string to a retained rubric ID. Record the feasible work in `calibration.feasible_scope`. This keeps unavailable blocks in the full-paper denominator. |

### Independent sign-off and author export

A separate `batch.json` lists the case directories, for example `{"cases":["cases/q001","cases/q002"]}`. It can include manually curated cases. Each contains `public-task.json`, `curation.json`, `review.json`, and the explicitly named author inputs. The public task uses `id`, `mode`, `question`, a flat `conditions` object, `available_inputs`, `required_outputs`, `source_restrictions`, and `neutrality_obligation`. The optional `data_access_status` explains delivered coverage. Free-form extra public fields require a review of the release format.

```bash
python3 scripts/curate_benchmarks.py inspect /private/collection/batch.json
python3 scripts/curate_benchmarks.py freeze /private/collection/batch.json
python3 scripts/curate_benchmarks.py export /private/collection/batch.json --author-root /separate/new-handoff
```

The reconstruction scripts check the signed-in ChatGPT plan before each model turn. By default they pause when either usage window reaches 45% used. This leaves a target reserve of 50% plus five percentage points for in-flight work and reporting lag. Set `ECON_USE_FULL_PLAN=1` for a run authorized to use the remaining plan allowance. Both modes pause if ordinary usage is unavailable, a window is exhausted, or the CLI cannot verify usage. Concurrent activity can still change the balance. No reset or credit purchase is requested. Rerunning the same manifest reuses completed receipts.

For manual curation, give every source a `reading` array of `{"pages":[first,last],"note":"page-specific reading evidence"}` entries. Use one-based physical PDF pages, including covers and references, and mark embedded appendix entries `"appendix":true`. The union must cover the page count in the actual PDF. In `field_sources`, map `question` and every `conditions.<field>` to `source`, a two-element `pages` span and a concrete `reason` for making that condition public. Include `curator`, `target`, `sources`, `appendix_status`, `appendix_check`, `withheld`, `rubric`, `contamination`, `gaps` and `input_checks` in the private curation. Key `input_checks` by exact author filename. Prefer point-bearing rubric rows with `id`, `criterion`, `max_score`, `scoring`, `source` and `pages` for reproducible fidelity evaluation.

In a calibration packet, a condition such as a unit definition may cite an unpaginated text dictionary delivered with the inputs. Use its exact public filename as `source`, with `pages` set to `[1, 1]` for the whole file and an explicit necessity reason. This requires a nonempty UTF-8 `.txt` file within the full-text review limit, with no page breaks. The reviewer must check the definition against the supplied file. Questions and rubric citations still require original PDF sources.

The `inspect` command reports actual SHA-256 digests. After inspecting these exact originals, private record, public task and inputs, the independent reviewer records their actual identity in `reviewer`, a `decision` of `pass` or `hold`, and the digest map in `checked_sha256`. Write concrete `sufficiency` and `leakage` findings and an `input_findings` entry for `public-task.json` and every author input. Check which proofs or estimates can actually be completed from the released information. The gate checks that the bytes still match that review. It cannot establish reviewer independence or judge semantic leakage by itself.

Freeze stores a timestamped receipt, originals, private records and public bytes under `frozen/<id>/`. Repeating freeze accepts identical bytes and rejects changes. Retain the reported receipt hash outside curator write authority to establish an independent commitment. Export verifies the freeze and copies only the public task and its declared inputs to `<author-root>/<id>/`. The author root must be dedicated and outside the checkout and private collection. Give each author access only to their own case through a separate execution environment. A directory on the same unrestricted account provides procedural separation. Batch commands report each case separately and exit nonzero if any case is blocked; eligible siblings can still complete.

## Write, compare, and revise

When the user also asks for a manuscript and comparison, use the verified candidate manifest as the entry point. Keep all working directories private. This runs the reader, independent review, immutable freeze and export, an initial author, two rounds of independent blind review and revision, then separate quality and historical evaluations for each eligible case.

```bash
python3 scripts/run_reconstruction_batch.py output/study/candidates.json output/study/results
```

The model stages use the existing ChatGPT account. They check its login status and remove API-key environment variables for the subprocess. A blocked run preserves its private checkpoints. On a batch restart, a successful baseline or independent build can be reused after checking its receipt hash, inputs, submission files and PDF. The standalone verifier always reruns the build. Rejected completed data-author events stay private and cannot serve as a submission. The data-author parser checks matching starts and completions for the CLI’s `exec` wrappers, rejects unknown tools and checks nested command events separately. Receipts count the wrappers in `tool_calls` and identify them separately in `exec_wrappers`. The CLI may report a completion-only `wait` while a recorded background command is open. Receipts count these events in `wait_events`. A wait requires a distinct event ID, an existing execution wrapper and eventual closure of the running commands. On POSIX systems a replay timeout terminates the dedicated process group, including workers that inherit it. The default author sees the task and released files. A paper with no data files gets a single tool-free session in an empty directory. A data-backed paper uses a workspace-write session to run analysis against copies of its inputs. Mount only the exported case on a separate worker for technical read isolation when using research tools. Review the private execution trace and independently replay numerical results before making a replication claim. Finished submissions include their exact inputs and outputs by hash. Repeat the command after remedying a source or resource failure. Existing signed submissions and scores are checked before reuse.

For an experiment, use `scripts/write_from_packet.py FROZEN_CASE EXPORTED_CASE OUTPUT --condition coverage` to add the [coverage instructions](reconstruction_coverage.md). Use `--rounds 0 --condition standard` to reproduce the original control in a fresh result directory. In the paired November trial, these instructions alone yielded lower or equal historical coverage on both new tasks. Use a fresh held-out paper to test any proposed author change.

### Checking whether the task can be solved

For a new calibration packet with supplied data, a separate reader first checks each public requirement against the public dictionary, inputs and numeric profiles. The reader receives no original pages, private variable descriptions, reference scores or historical coding decisions. A hold goes back to the curator under the same one-revision limit. A pass still requires the full independent original-page review. A column profile alone cannot establish that records link across tables. Keep unavailable extensions in the private scoring denominator and disclose the limits of the public data.

Set `"verify_support": true` on a new data-backed calibration candidate to test whether the observations required by its proposed question occur together. A [separate analyst](reconstruction_support.md) gets only the proposed public task and listed files. The analyst checks coverage on the actual rows, including time intervals or joins where relevant. A clean worker must reproduce the diagnostic exactly. The findings go to the independent feasibility reader and the original-page reviewers. The diagnostic stays with the sealed evidence and confers no permission to skip review. Each revision gets a fresh check. A supported sample demonstrates feasibility under the stated choices and does not establish identification.

### Two blind editorial rounds

The batch default is `--rounds 2 --condition audit`. A signed initial draft is preserved under `author/`. The [editorial protocol](reconstruction_revision.md) asks for two distinct approaches and a concrete comparison. A new referee then stress-tests the revised work. Each referee receives only the public task, the current paper without full-line comments, and its analysis and results if available. A fresh author receives that report and the current work. The second referee cannot see the first report. No referee can use tools. No quality or historical evaluation enters this loop.

Each `round1/` and `round2/` stores a referee report, request, original response, author receipt, manuscript and verification results. Treat them as private until reviewed for release. The paper must compile and data-backed results must replay before the next handoff. Interrupted revisions allow one bounded retry. A completed response with a malformed format, changed inputs or a failed build stops for inspection. Repeating the command checks stored evidence before reusing completed stages. Each batch status names the final submission. The reference judge runs only after final submission.

An empirical program has a separate CPU replay deadline. The default is 1,200 seconds. Set `ECON_REPLAY_SECONDS` to a positive integer to change this limit without extending model calls. The verification record includes elapsed time, the deadline, timeout status and the regenerated results digest. A partial simulation output fails the same replay check as any other changed artifact. Keep the original receipt, inspect the failure and rerun the identical signed submission when only the local deadline was too short.

For reconstruction `results.json`, `replay_match` distinguishes byte identity from exact JSON content and failure. Object order, equivalent string escapes and whitespace can change the byte digest. The JSON comparison checks every nested field, literal numeric token, array position and type. Duplicate keys and nonfinite numbers fail. The original results stay signed and the regenerated file retains its own digest. Other artifacts and the generic replication runner retain the default byte comparison.

Use `python3 scripts/run_research_team.py reconstruct MANIFEST RESULTS --compare-drafts` to run the same pipeline from the team entry point. The paired option also grades the initial submission after the second revision is fixed. It locks both quality reviews before historical grading and records item changes and the percentage-point difference in `status.json`. It requires two additional evaluation sessions for a fresh case. A benchmark never uses the original-research literature or writing agents.

#### Comparing two independent drafts

Use a fresh results directory for a new experiment.

```bash
python3 scripts/run_research_team.py reconstruct MANIFEST RESULTS --compare-drafts --second-draft
```

Both authors start in separate temporary directories with the identical frozen packet. The second author uses the coverage guide, or the audit guide if the primary author already uses coverage. Both manuscripts must compile and both empirical programs must replay cleanly. The first experimental referee compares anonymized submissions, identifies a consequential disagreement or shared assumption, and asks for distinguishing checks. The author receives only the critique alongside their own research. The second referee sees only the latest revision and its supporting work. The source manuscript, rubric, scores, full-line comments, previous reports and private execution traces are excluded from the review evidence.

The ordinary branch uses `round1/` and `round2/`. The extra manuscript is under `independent/` and the experimental branch under `comparison/`. All three scored manuscripts are fixed before any quality review. All three quality grades are locked before opening historical evidence. The status reports both changes relative to the initial paper, plus the experimental minus ordinary final score. The extra manuscript is never selected by grade. It costs an additional author session, and the comparison branch adds two referee and two revision sessions plus two evaluations. With `--second-draft` alone, only the experimental branch runs and only its final paper is graded.

For a new batch, `--second-draft --inventory-first` adds a blind reader only to the first comparison review. The ordinary branch still receives one draft. With `--compute-seconds`, all revision branches use the same separate calculation budget. Use a manifest containing only data-backed cases for that option. Initial drafts retain their own author deadlines. Check progress with `--status` to see the last inventory, referee, code, production or manuscript checkpoint without displaying any private content.

To revise a separately committed draft from a standard frozen case, use a private empty output directory and pass the exact matching export.

```bash
python3 scripts/revise_reconstruction.py FROZEN_CASE EXPORTED_CASE SIGNED_DRAFT PRIVATE_OUTPUT
```

For a separate development experiment, compare the two verified final revisions with a fresh blind referee. Fix the ordinary branch as the starting draft before seeing any grades. The [cross-check guide](reconstruction_reconcile.md) asks the referee to retain supported evidence and identify an independent test of a gap. Only the referee receives both manuscripts. The author receives the ordinary revision, its supporting work, the public inputs and the new report. The command checks both two-round chains against a common initial receipt and keeps the new output separate.

```bash
python3 scripts/revise_reconstruction.py FROZEN_CASE EXPORTED_CASE \
  RUN/round2/author RUN/reconciled --reconcile-with RUN/comparison/round2/author
```

Evaluate the extra round separately against both frozen final drafts. If earlier scores informed this design, label the case as development. A gain may also reflect an extra round of work.

Add `--inventory-first` with a fresh output directory to test a separate [evidence reader](reconstruction_inventory.md) before the cross-check. The reader sees the anonymous manuscripts and public problem. The referee checks the inventory against the submissions and chooses independent tests. The author receives only the referee's report, their own work and public inputs. The saved referee record binds the exact inventory by hash.

The same comparison can start from two independent initial manuscripts. Use `--second-draft RUN/independent/author` in place of `--reconcile-with`, and supply the first author's original directory as the main draft. This runs two rounds. Only the first referee sees the alternative draft and any evidence inventory. To isolate the effect of the extra reader, run the same pair in separate output directories with and without `--inventory-first`. Lock both standalone grades before historical comparison.

### Independent calculations for the second referee

For an empirical study, add `--replication-check` to `scripts/run_research_team.py reconstruct` or `scripts/revise_reconstruction.py` in a fresh directory. The batch option requires two rounds and data in each packet. It applies separately to both branches of a paired run. The checkpoint `replication_recorded` indicates a stored receipt, with validation and review still required. An independent analyst receives the first revision, its program, bounded results and the same public inputs. The [analyst](reconstruction_replication_check.md) has 900 seconds to check two to four claims with a separate program. A clean worker gets 120 seconds to rerun that program on the public inputs and must reproduce its JSON exactly. Both steps finish before referee 2 sees the findings. The revision author receives the referee report alone along with the usual draft and inputs.

An interrupted, changed or irreproducible check blocks handoff. Keep the event log and unscreened material private. A successful replay establishes repeatability of the calculation. An evaluator must still decide whether the calculation measures the claimed object.

### Separating simulation from writing

For a data-backed revision with long simulations, use a fresh directory. Example invocation

```bash
ECON_REPLAY_SECONDS=3600 python3 scripts/revise_reconstruction.py \
  FROZEN_CASE EXPORTED_CASE SIGNED_DRAFT PRIVATE_OUTPUT --compute-seconds 3600
```

After each blind report the [code author](reconstruction_simulation.md) is asked to use short tests only. The runner commits the revised program, starts one full calculation from clean inputs under its own deadline, and locks the results. A new writer without tools sees the paper, task, report, source and bounded numerical evidence. The writer can edit only the paper. The ordinary independent replay still runs before the next round. Both compute and replay limits measure wall time.

A restart verifies the analysis request, code, private event digest and production result before reusing a successful computation. Keep smoke-test files, event streams, full results, and execution errors private. A missing or failed production receipt is never manuscript evidence.

If the full calculation timed out, record the failure and register a longer deadline before resuming the same directory with a larger `--compute-seconds`. The runner allows one extension for a confirmed timeout. It keeps both the original request and failure, binds the new deadline to their code and failure receipts, and starts the same program from clean inputs. Set `ECON_REPLAY_SECONDS` separately. Report this continuation separately from completion under the original limit.

### Testing changes without giving authors the reference

Use `--condition audit` on the batch or author command to test the [research and verification protocol](reconstruction_audit.md). Give each condition a different output directory. The author gets an ordered list of field positions generated solely from the public question, conditions, scope and output instructions. No reference-derived checklist, reviewer findings, earlier submissions or scores enter this list. The same protocol applies across fields. Inspect any new protocol against the public tasks for answer cues before testing. Keep the original frozen packet and grading rules fixed for comparisons.

The author reports the location and status of each obligation in LaTeX comments. The receipt records missing and duplicate markers. This is self-reporting and earns no points. The judges read the paper without full-line comments and lock independent quality before assessing historical coverage. New audit receipts flag the presence of a recognition disclosure so judges can confirm submission without seeing identifying details. Keep prior reviews locked. Evaluate data-backed papers by clean replay and compare individual estimates with the source when possible. Separate author mistakes from a lack of inputs, ambiguity in historical implementation, and correct alternative results.

For a separate data-backed run, `--condition contrasts` appends [empirical design checks](reconstruction_contrasts.md) to the audit guide. The author considers the source of variation, composition and changes in specification. The receipt records locations and missing checks in `design_audit`. As with the scope audit, the comments are hidden from graders and confer no points. Compare estimates on the actual observations. Do not use the original paper to decide which specification the author should submit. Treat any evaluation on a case that motivated these instructions as development work.

### Large empirical results

Each referee or judge receives up to 200,000 UTF-8 bytes of results per manuscript. Larger JSON files are compacted first. If still too large, the program tests collection limits of 512, 128, 64, 32, 16, 8 and 4 in that order. For each longer list or object it shows the first, middle and last entries, labels their original indices or keys and gives the full count. The preview identifies the complete file by SHA-256. Judges must leave checks that require omitted entries unresolved. A file that still exceeds the limit blocks review. Verify which summaries survived before interpreting a score. Full analysis code and manuscripts accompany the results. Authors and clean replays retain the complete signed files.

### Checking a running batch

Use `python3 scripts/run_reconstruction_batch.py MANIFEST RESULTS --status` with the same private manifest and results directory. This reads existing scheduling locks and checkpoints without starting a model. A live worker takes precedence over a blocked status left by an earlier attempt. The display counts timeouts separately, shows which review files exist and omits scores and error text. It is a progress snapshot. Use the verification and comparison scripts for evidence checks.

### Recovering from timeouts

The reader runs one page group at a time per paper. Reconstruction processes sharing the user's temporary directory have two local model slots. Setting `ECON_TEXT_REVIEW_LANE=1` enables one extra shared slot restricted to tool-free text evidence processing, referees and judges. Set `ECON_IMAGE_REVIEW_LANE=1` to let tool-free page readers and image reviewers use that same slot. Enabling both keeps the maximum at three concurrent calls. All calls use the same account and reserve checks. Workers publish a locked ticket on entry to the queue. The earliest live ticket has priority for general slots. The extra slot takes the earliest eligible review even when a data author is waiting. A worker removes its ticket when admitted. After a crash, a later worker can remove an unlocked ticket. Waiting for a slot and checking the account happen before the model timer starts. A large image group that exceeds 600 seconds is marked for splitting into groups of at most three pages, with separate receipts for each. The marker is bound to the request and images. On restart the reader reuses completed subgroups and keeps every hold. Smaller reader requests have deadlines of 600 and 900 seconds. Judge requests have deadlines of 720 and 1,080 seconds. The second attempt is available only after an interrupted turn and a fresh account check. A malformed answer, a hold and an unfavorable score do not trigger a new judgment.

Authoring is separate from evidence processing. Its default deadline remains 480 seconds. To permit a single fresh attempt after a timeout, declare `--retry-author-timeout 1200` when starting the batch. Interrupted files remain private. The timeout receipts survive restarts. A signed submission or completed turn cannot trigger another attempt. If the time budget changes, report timely delivery separately. Reusing the experiment papers to design the intervention makes the results development measurements. Assess transfer on unseen papers.

Classify each substantive gap before changing the project. Record the original locator, submitted locator, exact missing claim, and one concrete reason:

- If an essential population, domain, or application was absent from the question, ask the neutral subquestion and independently review a **new** packet.
- If multiple designs, example values, mechanisms or expositions fit the released conditions, retain the historical target in the denominator and record the alternative. Adding the original choice to a prompt requires an independent justification as a necessary condition.
- If a file or appendix is unavailable, document what cannot be recovered. Add a genuine verified input in a new frozen version when it becomes available.
- If the public scope was clear and an author omitted it or made an invalid deduction, test a generic reasoning change separately. Preserve the original author submission, including failures.

Lock standalone quality before revealing original-specific obligations. Compare the resulting manuscript to the journal version and supplements, accepting equivalent correct arguments. Preserve the exact full denominator, critical errors, eligibility, tool exposure and recognition. Only report full substantive recovery for the assessed scope when every item passes, every essential artifact is independently verified, and no critical issue remains. A finite rubric cannot establish that every feature of a paper was uniquely determined by its question.

When a numerical discrepancy affects release or scoring, independently run the calculation on the exact delivered observations and retain the program, file digest, sample definition, published values and recomputed values. In a candidate, an optional private `numeric_audits` entry has `input` (the neutral filename), `file` (the private JSON result) and `sha256` (its digest). The result must contain the exact `input_sha256`. These checks reach the curator, independent release review and historical comparison. They are excluded from the author's packet and standalone quality review.

Automated extraction places target-specific scope only in the research question and source-mapped conditions. The pipeline supplies common deliverable instructions after drafting. This prevents a hidden result from reappearing as an instruction to prove a particular sign, bound or convergence claim. Review the exported bytes and the sealed full-paper rubric for omitted scope after this transformation. Previously frozen packets retain their original instructions.

For a numeric CSV, include a private `columns` dictionary to document the original field, observational role and reason for releasing each column. Tables larger than 200,000 bytes require this dictionary. Keep the neutral codebook among the actual author inputs. The reader checks every cell, row width, header and file hash in a declared numeric table. Reviewers see the dictionary, row count, missingness, ranges and small categorical domains, together with the original pages. They assess whether the observations and coding expose published answers. The complete, unchanged CSV goes to the author after release. Large free-text or mixed-format tables require separate review.

#### Auditing changed grades

After both historical grades are locked, run `python3 scripts/audit_reconstruction_changes.py FIRST LAST REPORT.json` with two submission folders and a new private output path. This optional check accepts the batch layout or a reviewed public export. It checks the release and signed manuscript and code hashes. The auditor sees line-numbered manuscripts without full-line comments, any submitted analysis code, and the two item explanations for each changed grade. The program orders the submissions by receipt hash and withholds the scores and chronological labels. No reference text, private tool traces or observation files are supplied. Never return this diagnostic to an author or referee.

An unchanged score vector requires no model call. Otherwise one no-tools session identifies stronger, equivalent or unresolved evidence. Inspect line ranges against the anonymized files before interpreting an apparent gain. The check validates locations, leaves the locked grades intact and cannot resolve estimates absent from the submitted evidence.
