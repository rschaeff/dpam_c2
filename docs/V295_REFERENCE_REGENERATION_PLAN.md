# DPAM reference regeneration for ECOD v295: inventory, findings, plan, author questions

**Written:** 2026-12-04
**Supersedes in part:** `docs/V295_REFERENCE_BUILD_PLAN.md` (2026-07-21), whose DALI cost table
assumed a full all-vs-all sweep, and `docs/ECOD_UPDATE_REQUIREMENTS.md`, which calls `ECOD_norms`
vestigial. Both are corrected below (§3). Those documents remain the reference for file *formats*.
**Target:** ECOD **v295**. v296 is still in development and is out of scope.

> **Update, same day: the original development code is on hgd.** See §0. It answers most of
> the questions §6 was going to ask the authors. §3's reverse-engineering is confirmed and
> corrected by it, and the plan in §5 now *ports* existing scripts instead of reinventing them.

---

## 0. Recovered from hgd (2026-12-04)

Source: `hgd:/data/data1/conglab/qcong/for/domain_parser/` (Q. Cong's tree, mostly 2022–2023).
**Copied** (scripts, logs, params; 363 files, 2 MB) to
`../dpam_c2_data/hgd_recovered/qcong_domain_parser/`, and the DOMASS training matrices
(4 × ~100 MB) to `../dpam_c2_data/hgd_recovered/domass_training_data/`.

| hgd directory | What it is |
|---|---|
| `develop_dpam/` | **The full reference build and parameter fitting**, steps 1–40 (below) |
| `domain_assignment/` | **DOMASS development**: labels, features, 4-fold CV, 6 architectures × raw/norm |
| `dpam_automatic/`, `for_dustin/` | Production v1 runner. Hold the production `domass_epo29.*` (md5-identical to ours). The earliest copy is `for_dustin/`, **2022-11-15**; `dpam_automatic/` (2023-04-20) and `jzhan6/for_Kirill/` (2023-05-03) are later copies |
| `CATH_reference/` | The same reference recipe applied to CATH |
| `prepare_matrix/` | Train/test benchmark assembly (ECOD and CATH) for the DPAM-AI work |

### 0.1 Reference build: `develop_dpam/` (develop285)

| Step | Script | Produces |
|---|---|---|
| 5 | `step5_get_ecod_reps.py` | ECOD domains whose `PDB_chain` is in the **PDB70 list**: 126,416 |
| 6–7 | `step6_get_PDB_seqs.py`, `step7_get_good_ecod.py` | single-chain domains whose chain ≥95% matches the PDB70 sequence and whose domain sequence matches the ECOD FASTA at either end: **126,203** |
| 8 | `step8_get_ECOD_seqs.py`, then MMseqs2 cluster (`step8_seq_cluster_*`) | **63,065** reps = `step9_list` = `ECOD_list`. **Identical id set to our `ECOD_length`** (0 differences) |
| 9 | `step9_get_ECOD_pdbs.py` | template PDBs from mmCIF (`label_seq_id` numbering) |
| 14 | `step14_get_ECOD_pairs.py` | **every ordered pair within each H-group, self included** |
| 15 | `step15_run_dali_ECOD.py` | plain pairwise `dali.pl --pdbfile1 --pdbfile2` (DaliLite v5), Z from the first `No` line. Was run on UW Hyak (`/gscratch`) |
| 16 | `step16_parse_dali_results.py` | `ECOD_norms` = **self-pair Z**; hits grouped per H-group |
| 17 | `step17_get_bad_domains.py` | per H-group: domain mean Z < **0.67 × H-group median** → "bad", excluded below |
| 18 | `step18_get_position_weight.py` | `posi_weights`: a position counts when **both** residues are uppercase. Total = hits for that domain |
| 19 | `step19_get_domain_scores.py` | `.info`: hits among non-bad domains, raw qscore = Σ weight over aligned positions |
| 20–29 | map benchmark proteins to ECOD, DSSP, disorder, ECOD hits/domains, ratios | benchmark ground truth |
| 30–37 | `analyze`/`summarize` for PDB distance, PAE, HHS, DALI | **the step 13 probability tables** |
| 38–40 | `step38_parse_domains.py` grid over 65 (α_p, α_r) pairs, `step39`, `step40_get_beast_params.py` | **merge parameters**. Best: 0.62/1.10 (88.47%), with 0.60–0.62/1.09–1.10 within 0.05%. This explains paper vs code |

Still to pin down: the exact MMseqs2 command for step 8 (outputs survive, but the command line
wasn't saved). It can be inferred from `step8_seq_cluster_cluster.tsv` (identity/coverage of
members to reps). Also not yet checked: whether `ECOD_length` comes from step 8 sequences, via
`get_ecod_length.py`/`get_domain_length.py`.

### 0.2 DOMASS: `domain_assignment/`

- **Benchmark proteins:** AFDB models with a PDB chain at ≥95% identity (`develop_dpam/step2_get_perfect.py`),
  so ECOD gives the ground truth.
- **Remote-homology setting:** templates with BLAST e ≤ 1e-5 to the query (`step22_get_close_seqs.py`,
  `close_hits/`) are excluded ("noclose"), so DOMASS learns from non-trivial matches.
- **Labels** (`step1_get_correct.py`): a DPAM domain is matched to an ECOD domain at **≥60%
  reciprocal overlap**, provided the ECOD domain has a single T-group. A (domain, template) pair
  is True when the template's T-group equals that T-group.
- **Features** (`step6_prepare_training.py`): exactly the 13 v2 features, with the v1 defaults
  (no HH hit → 0, 0, `HHrank` 10; no consensus → `Cdiff` 200, `Ccov` 0). Hits are linked to a
  domain at ≥50% overlap of either.
- **Dataset** (`step7_split_dataset.py`): **6,242,581 examples, 65.6% positive**, shuffled into 4 folds.
  `raw` and min-max `norm` variants (`step7_params`).
- **Trainers** `step8{a..f}_train_domass.py`: hidden layers 32 / **64** / 128 / 64-16 / 32-64 / 64-64.
  Adam 1e-5, L2 2e-4 (weights only), batch 100, Keras categorical CE on the softmax output.
  `step8b` (13→64→2) is the production shape. It ran 60 epochs, but TF keeps only the last 5
  checkpoints, so its epoch-29 files no longer exist.
- **Inference uses raw features** (v1 and v2 `step16`), so production was trained on `raw`.

**Where the production checkpoint came from (resolved 2026-12-04).** `domass_epo29` dates from
**2022-11-15**. That is after the benchmark's steps 1–5 (18–22 Oct 2022) and *before* the
January 2023 rerun, which regenerated `step6/` and the `step7_*` matrices and overwrote the
November versions. (Steps 1–5 per-protein outputs still carry their October 2022 dates.) The
January rerun changed the **missing-evidence conventions** away from what v1/v2 step 15 emit,
and production inference uses the v1 convention:

| Case | Jan 2023 `step6` | v1 step 15 = production model's convention |
|---|---|---|
| no DALI hit | `Dztile`=`Dqtile`=2, `Drank`=20 | 10, 10, `Drank` = max over hits (≥100, unscaled) |
| no HH hit | `Hrank`=10 | max over hits (≥100) |
| no consensus | `Cdiff`=200 (and capped at 100) | −1 (uncapped) |
| `Ccov` | \|H∩D\| / \|H∪D\| | \|H∩D\| / domain length |

Scored on recovered fold 1, the production model gives **CE 1.24 / AUROC 0.857 as-is**. After
mapping the first three rows back to v1 conventions it gives **CE 0.273 / acc 0.889 /
AUROC 0.950**, in line with the logged CV held-out CE (0.24–0.27). Rows with both an HH and a
DALI hit (51%, no defaults involved) already fit at CE 0.218. The remaining gap is plausibly
`Ccov`, which can't be recomputed from the matrix.

**Conclusion:** the production model was trained on this benchmark (same proteins, labels and
hits) with v1-convention features, by a `step8b`-shaped trainer for 30 epochs. Its training set
can be **regenerated exactly**: rerun `step6_prepare_training.py`, patched to v1 step 15
conventions, over the surviving October 2022 inputs (`step1/`, `step5/`, `hhsearch_hits`,
`dssp_results`). These inputs (3.8 GB, all 18,700 proteins complete) are copied to
`../dpam_c2_data/hgd_recovered/domass_oct2022_inputs/`. The one post-Nov-2022 rewrite
(`X8EYZ8.result`, Oct 2023) is byte-identical to its 2022 backup. Only the random 4-fold shuffle can't be recovered, which doesn't matter.
`for_dustin_new/domass_epo59` (2023-01-11, 13→64→64→2, matching `step8f`) is the January
successor trained on the new conventions. It was never adopted in v1 production, and v2 must
not use it without switching step 15's defaults.

---

---

## 1. Software dependencies

### 1.1 External programs

| Tool | Version in use | Used by | Notes for v295 |
|---|---|---|---|
| HH-suite (`hhblits`, `hhmake`, `hhsearch`) | 3.3.0, `/sw/apps/hh-suite` | step 2 | Same tool builds the v295 HMM DB |
| `addss.pl` / `dpam.tools.addss_modern` | in repo | step 2, v295 HMM build | v295 HMMs used `addss_modern` |
| PSIPRED (via `HHPaths.pm`) | conda `dpam` env | addss | optional (`--skip-addss`) |
| Foldseek | 10.941cd33 | step 3 | v295 F40 DB built with the same version |
| DaliLite v5 (`dali.pl`, `import.pl`, `serialcompare`) | v5 | step 7 | Fortran backend (default) |
| `dali_cl` (Rust DALI, Python module `dali`) | `~/dev/dali_cl` | step 7 (`DPAM_DALI_BACKEND=rust`) | could drive the reference sweep |
| DSSP: `dsspcmbi` (DaliLite) / `mkdssp` 4.4.11 | | steps 1, 11; template `.dssp` | |
| `pdb2fasta` | | step 1 (v1 parity) | |

### 1.2 Python libraries

| Library | Where | Purpose |
|---|---|---|
| `numpy` ≥1.20 | `setup.py` | everywhere |
| `gemmi` ≥0.6 (0.7.1 installed) | `setup.py` | CIF/PDB I/O |
| `tensorflow` 2.15 (TF1 compat graph) | **not in `setup.py`**, `environment.yml` only | step 16 DOMASS |
| `psycopg2` | **not declared** | DB-backed step 8 reference loading |
| `dali` (dali_cl) | **not declared** | Rust DALI backend |
| stdlib: `multiprocessing`, `subprocess`, `json`, `pathlib`, … | | |

**Housekeeping:** `tensorflow`, `psycopg2` and `dali` should become `extras_require`
(`ml`, `db`, `rust-dali`) so the import surface matches the declared one.

### 1.3 Sequence database

UniRef30_2023_02 (step 2 `hhblits`). It does not depend on ECOD and needs no update for v295.

---

## 2. Reference data: what it is, who consumes it, and whether we can regenerate it

Legend: **M** = mechanical, we can generate it today. **R** = reverse-engineered: we know the
recipe from the inherited files (§3), still to be confirmed by reproduction. **U** = unknown:
we cannot derive it from what we have, so we ask the authors (§6).

| Reference | Consumers | Status | What is missing |
|---|---|---|---|
| `ecod.latest.domains` | 8, 15, 23 | **M** | v295 `ecod.v295.domains.txt` exists (format differs: header row, 21 cols, `True/False` rep flag). Needs a format adapter |
| Reference ("ECOD70") domain set: which 63,065 domains | everything below | **Recovered** (§0.1) | Only the MMseqs2 parameters need inferring |
| `ECOD_pdbs/` template PDB + `.dssp` | 7, 8 | **M** | v295 domain PDBs are on disk: `/data/ecod/af2_pdb_domain_data/{uid/100:05d}/{uid:09d}/` |
| `ECOD_maps/` | 15, 18 | **M** | |
| `ECOD_length` | 8, 23 | **R/U** | 28% of rows ≠ residues in the template PDB. Source of the length is unknown (SEQRES? range?) |
| `ECOD_pdbmap` | 5, 6 | **M** | |
| `tgroup_length` | 23 | **M** (mean of `ECOD_length` per T-group, presumed) | confirm "mean over reference set" vs "mean over all ECOD" |
| `ECOD_foldseek_DB` | 3 | **M** | v295 F40 DB exists (456,385 entries) but names lack `.pdb`; step 4/5 lookups must tolerate this |
| HH database (`pdb70`) | 2, 5 | **M, design choice** | see §3.4: it is the **standard PDB70**, not an ECOD build |
| `ECOD_norms` | **10** (`znorm`) | **Recovered** | self-pair Z (`step16`) |
| `ecod_internal/*.info` | 8 (ztile/qtile) | **Recovered** | `step14`–`step19`, including the bad-domain filter |
| `posi_weights/*.weight` | 8 (qscore), 23 | **Recovered** | `step18` |
| `domass_epo29.*` | 16 | **Recovered** (§0.2) | Trained Nov 2022 on the `domain_assignment` benchmark with v1-convention features; matrices regenerable from surviving inputs |
| Hard-coded tuned constants | 10, 13, 17, 23 | **Partly recovered** | Step 13 tables and merge parameters: `develop_dpam` steps 30–40. Steps 10, 17, 23 thresholds: provenance still open |

Public code was checked and contains no generators (the generators are on hgd, §0): `CongLabCode/DPAM` (v1.0 + docker) and
`Jsauce5p/DPAM` (DPAM-AI). `download_all_data.sh` fetches prebuilt tarballs only.

---

## 3. Findings from the inherited develop285 bundle (2026-12-04)

> Written before the hgd recovery. §0.1 confirms §3.1–3.2. It also answers §3.1's open question
> (the sweep was exhaustive within each H-group: ordered pairs, self included, pairwise DALI),
> and §3.5's (the selection rule). One correction: `.info` and the weights also apply a
> bad-domain filter. §3.3's pair counts are unordered; the original ran ordered pairs, about 2×.
> §3.6's lower bound is superseded: 6.24M examples, ~4.7M per training run.

These were measured against `~/data/dpam_reference/ecod_data`, the first 400 domains of
shard `03` unless stated otherwise.

### 3.1 `.info` and `posi_weights` are fully determined by one hit list

- **Hits are within-H-group only.** 0 cross-H and 0 cross-X rows among 285,721 hit rows
  (300 domains): 77% same-T, 23% same-H/different-T. This is **not** an all-vs-all sweep.
- **Z ≥ 2.0 cutoff** (the minimum observed is 2.0; DaliLite's default).
- **Symmetric:** for 1,985/1,985 sampled (A→B) rows, B's file has A with the same Z.
- **Self-hit present, twice** in every file (400/400). This suggests each pair was recorded from
  both sides, and the self pair once per side.
- **Column 4 is the reference domain's own sequence**, with uppercase marking aligned positions and
  `-` marking insertions in the partner.
- `posi_weights` column 2 (`aligned_count`) = number of `.info` rows where that position is
  uppercase: **400/400 exact**. Column 3 (`total_hits`) = number of `.info` rows, self ×2
  included: **400/400**. Weight = `round(count/total, 2)`.
- `.info` column 3 ("raw qscore") = Σ `posi_weight` over the uppercase positions. Exact for
  every row checked on `000000003` (spot check, not yet the full shard).
- `posi_weights` has one row per residue **in the template PDB** (147/150); it does **not**
  follow `ECOD_length` (which differs for 28%).

Consequence: given one DALI hit list per H-group (pair, Z, aligned residues), `.info`,
`posi_weights` and `ECOD_norms` follow mechanically. What we still don't know is **how that hit
list was produced**: exhaustive pairs within the H-group, or a DALI database search with its own
prefilter? Which DALI version and options? Was the alignment taken from the first DALI hit only,
or did it use iterative masking like step 7? The oracle test (§5, WS3) settles these empirically.

### 3.2 `ECOD_norms` = self-alignment Z

`norm == self Z == max Z in .info`: 400/400. It is **used** in step 10:
`znorm = z / norm`, judged at `> 0.225` (`dpam/steps/step10_filter_domains.py:275`). The
"vestigial" note in `ECOD_UPDATE_REQUIREMENTS.md` is wrong. 412 reference domains have no norm
(`znorm` → 0 for them).

### 3.3 The DALI sweep is roughly 100× cheaper than the July plan assumed

Within-H pair counts, N(N−1)/2 summed per H-group:

| Reference set | N | within-H pairs | core-h @ 50 ms/pair* |
|---|---:|---:|---:|
| develop285 (inherited) | 63,065 | 2.09e7 | ~290 |
| v295, one rep per F-group (incl. `.0`) | 34,963 | 6.6e6 | ~90 |
| v295 F40, non-`.0` | 311,929 | 6.5e8 | ~9,100 |
| v295 F40, all | 457,564 | 1.43e9 | ~19,900 |
| v295 F70, all | 886,538 | 4.51e9 | ~62,600 |

\*50 ms/pair is the unmeasured figure carried over from the earlier docs; WS3 measures it. Largest
single H-groups: F40 26,945 domains, F70 37,117 domains, which dominate the cost.

**Cost no longer forces the choice of reference set.** What the set has to match is how DPAM
uses it. Step 7 cost per query grows with the number of candidates, and the rank and percentile
features (`HHrank`, `Drank`, `ztile`, `qtile`) shift with how densely each H-group is sampled
(§4).

### 3.4 The HH database is the standard PDB70, keyed by PDB chain

`pdb70_hhm.ffindex` has 90,378 entries named like `11AS_B`. Step 5 maps hits to ECOD domains
through `ECOD_pdbmap` (`{PDB}_{chain}` → ecod_num, single-chain only). So the v1 design never
built an ECOD HMM library.

The v295 `ecod_v295_Fgroup` HMM DB is a **different object**:
- keyed by uid, one profile per specific F-group (34,546 index entries vs the 32,084 to 32,106
  quoted in the scope docs: reconcile);
- **excludes all `.0` F-groups**, which hold 32% of F40 reps, and 141 T-groups have only `.0`
  F-groups;
- one profile per family, so a residue collects far fewer hits than with PDB70. That would
  compress `HHrank` (H-group diversity per residue) and shift `HHprob`/`HHcov`.

Options: (a) a refreshed PDB70-style chain DB, mapped through a v295 `ECOD_pdbmap`
(feature-compatible, smallest code change); (b) the F-group DB, which needs a uid-keyed
step 2/5 path and puts the DOMASS features out of distribution; (c) per-reference-domain
profiles keyed by uid (compatible density, most compute). **Recommend (a)**, or (c) if no current
PDB70 can be obtained, and keep (b) for ECOD web search.

### 3.5 The develop285 reference set

- 63,065 domains: 10,465 `MANUAL_REP` + 52,600 `AUTO_NONREP`
- covers 14,657 of 15,782 F-groups, with up to 309 domains per F-group
- 3,684 H-groups

This is not "all manual reps" and not "one per F-group". It looks like a sequence-identity
clustering (an F70 of its day), but the rule is unknown, as is why 1,125 F-groups are absent.

### 3.6 DOMASS: what the checkpoint reveals

`domass_epo29.meta` contains the **full training graph**:
- input placeholder `(100, 13)`, so batch size 100; labels one-hot depth 2
- `dense` 13→64 (ReLU) → `dense_1` 64→2, Glorot-uniform init, zero bias
- loss: softmax cross-entropy + **L2 with coefficient 2e-4** (`mul/y` × `L2Loss`)
- optimizer: **Adam, lr 1e-5**, β1 0.9, β2 0.999, ε 1e-8
- `beta1_power` and `beta2_power` have **both underflowed to 0** in float32, so there were more than
  about 103,000 optimizer steps. If "epo29" means about 30 epochs, that is ≳340K training examples
  per epoch (lower bound).

So we can rebuild the architecture and optimizer exactly. What we lack is **the training set**:
which proteins, which ECOD version, how positives and negatives were defined, class balance, and
how candidates were sampled per domain. That cannot be recovered from the weights.

---

## 4. Why "just rebuild the files" isn't enough: feature drift

DOMASS sees 13 features. Six are ECOD-independent. The rest depend on the reference set:

| Feature | Depends on | Effect of a denser v295 set |
|---|---|---|
| `Dztile`, `Dqtile` | per-domain `.info` distribution | self-normalising **if** the hit list is built the same way |
| `Dqscore` | `posi_weights` | weights computed over more homologs: smoother, similar scale |
| `Drank`, `HHrank` | number of distinct families/H-groups hitting a residue | **sensitive** to sampling density and to the HH DB design (§3.4) |
| `znorm` (step 10 judge, not DOMASS) | `ECOD_norms` | stable |

The plan therefore checks feature distributions **before** DOMASS predictions are trusted.

---

## 5. Plan

### WS0: decisions (blocking, no compute)
1. Reference set: develop285-like density (≈ v295 F70 restricted to PDB plus selected AFDB?),
   F40, or one per F-group. Recommendation: **choose the set whose per-H-group density is
   closest to develop285** for the first build, so features stay in distribution. Then treat
   densification as a separate, measured change. Answer to Q1 (§6) may settle this outright.
2. HH database design (§3.4).
3. Whether AFDB/EPP-derived domains may be templates.

### WS1: mechanical generators (`dpam/reference_build/`, new module, with unit tests)
`ECOD_length`, `ECOD_pdbmap`, `tgroup_length`, `ECOD_maps/`, template PDB + DSSP, Foldseek DB,
v295 `domains` adapter. Gate: each generator run on the develop285 inputs reproduces the inherited
file (exact, or with documented deviations such as `ECOD_length`).

### WS2: DALI reference sweep and aggregators (port `develop_dpam` steps 14–19)
- `sweep`: port `step14`/`step15`, i.e. ordered within-H pairs including self, pairwise `dali.pl`,
  on a SLURM array with local scratch. Unordered pairs plus mirroring would halve the cost, but
  only if the oracle test shows DALI is symmetric.
- `aggregate`: port `step16`–`step19` unchanged in semantics (norms, bad-domain filter at
  0.67 × median, both-uppercase weights, `.info`). Also load `ecod_commons.dpam_domain_scores` /
  `dpam_position_weights`.
- Gate: aggregator run on the **inherited** `.info` alignments reproduces `posi_weights` and the
  `.info` qscores for all 63K domains (pure-Python, no DALI: cheap, do first).

### WS3: oracle reproduction on develop285 (de-risking; before any v295 compute)
Pick 3 to 5 H-groups (small, medium, and one large). Run the WS2 sweep on the develop285
templates and compare to the inherited `.info`:
- recall/precision of hit pairs (answers "exhaustive or prefiltered")
- Z agreement (answers DALI version/options; Fortran vs Rust)
- aligned-position agreement (answers single-hit vs iterative alignment)
- measured seconds/pair (replaces the 50 ms guess in §3.3)

With the recipe recovered, this is now a **regression test of the port** (DaliLite build and version, Fortran vs Rust), not a semantics search.

### WS4: HH evidence for v295
Implement the option chosen in WS0.2. Measure `HHprob/HHcov/HHrank` distributions on the 10K
validation set, old vs new.

### WS5: DOMASS
1. **Calibration-first:** run steps 1–15 on the validation set with v295 references. Compare the
   13-feature distributions to the develop285 run (KS per feature) and DOMASS score
   calibration against labels.
2. **Labelled set:** port `develop_dpam` step 2 and `domain_assignment` steps 0–7, i.e. AFDB
   models with ≥95%-identity PDB chains, close homologs excluded, labels at 60% reciprocal
   overlap with a single T-group. Rebuild against v295 (AFDB v6 models; see the CLAUDE.md note on
   the current AFDB version).
3. **Training harness:** port `step8b_train_domass.py` to TF2/Keras with the same loss, L2 and
   optimizer. Gate A: regenerate the Nov-2022 training matrices (v1-convention `step6`, see
   §0.2) from the October inputs on hgd. Gate B: retrain for 30 epochs and match
   `domass_epo29`'s held-out CE (~0.27) and its predictions on the 10K validation set to within
   noise.

   **Status (2026-12-04): harness in `scripts/domass/`; Gate A passed, Gate B passed on held-out CE.**
   - Gate A: `prepare_features.py` on the October inputs (copied from hgd) gives the original
     6,242,581 rows from 18,700 proteins. Label and every column whose convention did not change
     match the January 2023 data exactly (multiset comparison). The production model scores
     CE 0.271, AUROC 0.952, ECE 0.027 on every fold of the regenerated data (1.24 before the
     v1 conventions were restored).
   - Gate B: 4-fold retrain (SLURM 695451; `train.py`, step8b recipe, 30 epochs, ~2 h per fold on
     4 CPUs), each fold held out in turn, epoch-29 checkpoint scored with `evaluate.py`:

     | Held-out fold | Production CE / AUROC / ECE | Retrained CE / AUROC / ECE | r vs production | Same decision at P ≥ 0.6 |
     |---|---|---|---|---|
     | 1 | 0.271 / 0.952 / 0.027 | 0.256 / 0.955 / 0.007 | 0.987 | 96.3% |
     | 2 | 0.270 / 0.952 / 0.027 | 0.272 / 0.951 / 0.015 | 0.969 | 94.3% |
     | 3 | 0.271 / 0.952 / 0.027 | 0.263 / 0.953 / 0.011 | 0.982 | 95.7% |
     | 4 | 0.271 / 0.952 / 0.027 | 0.255 / 0.956 / 0.010 | 0.987 | 96.6% |

     Production's numbers are partly in-sample (it was trained on a different shuffle of the same
     rows), so the retrains match it on genuinely held-out data and are better calibrated. Train
     and test loss stay within 0.001, in line with the original step8b logs (0.24–0.27 at
     epoch 29). The fold-to-fold spread (mean |ΔP| 0.04–0.06 vs production) is seed and split
     variation.
   - Not yet done: the second half of Gate B, comparing predictions on the 10K validation set by
     running steps 16–24 with a retrained checkpoint. Checkpoints are in
     `../dpam_c2_data/domass_retrain/models/fold*/` and load in step 16 unchanged.
4. Decision gate: keep / recalibrate (Platt on logits) / retrain, by AUROC and calibration error.

### WS6: validation
10K SwissProt set, compared to **`validation_10k_rev2026`** (not January; see memory note).
Metrics: T-group agreement, good_domain rate, the 34-protein empty-output set, feature KS,
`ztile/qtile` non-degeneracy.

### Order and dependencies
```
WS0 ─┬─ WS1 ───────────────┐
     ├─ WS2 aggregator gate ─ WS3 oracle ─ WS2 v295 sweep ─┐
     └─ WS4 ───────────────────────────────────────────────┴─ WS5 ─ WS6
Author questions (§6): short confirmations only
```

---

## 6. Questions for the original DPAM authors (J. Zhang, Q. Cong)

Most of the original questions are answered by the hgd tree (§0). What remains:

1. **The production DOMASS model** (`domass_epo29`, 2022-11-15). Confirm our reconstruction
   (§0.2): trained on the `domain_assignment` benchmark with v1-convention step 6 features,
   `step8b` shape, 30 epochs, and on which folds (all 4, or 3 + held-out). Also, was
   `for_dustin_new/domass_epo59` (January convention) meant to replace it?
2. **MMseqs2 parameters** for `develop_dpam/step8` (the 126,203 → 63,065 clustering). We can
   infer them, but confirmation is cheap.
3. **Provenance of the remaining thresholds**: step 10 judge cut-offs (rank 1.5, qscore 0.5,
   ztile/qtile 0.75, znorm 0.225, HH tiers), step 17 (0.6), step 23 (0.85 / 0.66 / 0.33). Were
   they fitted (which script?) or set by hand?
4. **Merge parameters:** the step 40 grid's best was 0.62/1.10, but the code uses 0.64/1.1 and the
   paper 0.54/1.07. Which is intended?
5. **Permission:** may we treat `develop_dpam/` and `domain_assignment/` as the authoritative
   recipe and port it into DPAM v2 (with attribution)?

(An earlier list of 11 questions was replaced on 2026-12-04 after the hgd recovery.)
