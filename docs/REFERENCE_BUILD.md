# Building DPAM's ECOD reference files

**Status:** 2026-12-16. The port reproduces develop285 on a 40-H-group sample
with the original DaliLite build in pairwise mode
(`../dpam_c2_data/refbuild_repro/qcong_pw/`): outlier sets, norms, and 99.84% of
`.info` rows. See "Reproducing develop285".

DPAM v1 shipped its ECOD reference bundle (develop285) without the code that
built it. The definitions below were first reverse-engineered from the inherited
files (October 2026). The original scripts were since recovered from hgd
(`develop_dpam` steps 14–19; see `V295_REFERENCE_REGENERATION_PLAN.md` §0), and
`dpam/refbuild/internal.py` is now a port of them. Two things the files alone
could not show: the step 17 bad-domain filter, and that develop285 was built with
an older DaliLite than ours. It
supersedes the "Generation" notes in `ECOD_UPDATE_REQUIREMENTS.md`; the plan
for a v295 build is `V295_REFERENCE_REGENERATION_PLAN.md`.

"Reproduced" below means our generator's output was compared with the
develop285 file. "Inferred" means the definition fits the data but has not
been reproduced.

## Inputs

- `ecod.latest.domains`: uid (col 1), ecod_id (2), f_id (4), pdb (5),
  seqid_range (8).
- The template list. develop285 uses "ECOD70": PDB70 (2022-03-13) chains
  mapped to 126,416 ECOD v285 domains, made non-redundant with mmseqs2 at 70%
  identity / 80% coverage, giving 63,065 templates. 10,465 are MANUAL_REP and
  52,600 AUTO_NONREP, so it is not the manual-rep list.
- `ECOD_pdbs/{uid}.pdb`: template structures, **residues numbered by seqid**
  (SEQRES index), with gaps where residues are unobserved.
- DaliLite.v5, **the build used for develop285**: the copy on hgd at
  `qcong/for/domain_parser/CATH_reference/DaliLite.v5`, rebuilt from its sources
  (`../dpam_c2_data/hgd_recovered/DaliLite.v5_qcong_build/bin`). Our usual
  `~/src/Dali_v5/DaliLite.v5` is a later upstream release and gives different Z;
  see "DaliLite build".

## Files

| File | Definition | Generator | Reproduced |
|---|---|---|---|
| `ECOD_length` | uid, ecod_id, residues spanned by seqid_range | `simple.write_ecod_length` | 63,065 / 63,065 |
| `ECOD_pdbmap` | uid, pdb, seqid_range | `simple.write_ecod_pdbmap` | 63,065 / 63,065 |
| `tgroup_length` | **median** ECOD_length per T-group | `simple.write_tgroup_length` | 3,914 / 3,914 |
| `ECOD_maps/{uid}.map` | DALI index → position in seqid range | `simple.write_ecod_map` | 1,999 / 2,000 sampled |
| `ecod_internal/{sh}/{uid}.info` | H-group all-vs-all DALI rows, bad members excluded | `internal.build_hgroup` | 40 H-groups: 99.84% of 2.05M rows; 1,927 / 3,215 whole files |
| `posi_weights/{sh}/{uid}.weight` | per-residue fraction of rows aligned | `internal.build_hgroup` | 40 H-groups: 1,934 / 3,215 whole files |
| `ECOD_norms` | DaliLite self-comparison Z | `internal.self_z`, `write_norms` | 40 H-groups: 3,382 / 3,382 |

`{sh}` is `uid[-2:]`. `ECOD_tgroup_sizes` is not a v1 file (a 2026-07 v2
addition, unused since the step 19 revert) and is not rebuilt here.

### ECOD_length

`uid<TAB>ecod_id<TAB>length`, where length = Σ (end − start + 1) over the
segments of seqid_range. It is **not** the residue count of the PDB file:
unobserved residues count. Single-residue segments (`C:24`) occur.

Consumers: step 5 (HH coverage), 9, 18 (uid ↔ id), and the 19/23 fallback when
a template has no `.weight`.

### ECOD_pdbmap

`uid<TAB>pdb<TAB>seqid_range`. It is the seqid range, not `pdb_range` (they
differ for 35,632 templates). Step 5 maps an HHsearch hit residue, numbered by
SEQRES index of the pdb70 chain, to its 1-based position in this range, so HH
template positions are in 1..ECOD_length.

### tgroup_length

`tgroup<TAB>float`: the median ECOD_length over the T-group's templates
(T-group = first three fields of f_id). Step 23 uses `domain length /
tgroup_length` for the full/part call.

### ECOD_maps

`idx<TAB>seqpos`, one line per residue DaliLite imports from the template PDB.

- `idx` is DALI's numbering: residues with a complete N/CA/C/O backbone,
  numbered 1..N in file order. This is the numbering of DALI template residues
  in `_iterativdDali_hits` and of `posi_weights`.
- `seqpos` is the residue's 1-based position in the seqid-range residue list,
  the numbering of step 5 HH template positions.

The map converts between the two in steps 15 (DALI → seqpos) and 18 (HH →
idx). The one sampled mismatch, 000112519, is CA-only except for 3 residues
with a full backbone. DaliLite rejects the whole chain and the develop285 map
is empty; ours lists the 3 residues. A full build should write an empty map for
any template that `import.pl` cannot import, which the internal sweep finds
anyway.

### Internal comparisons: ecod_internal, posi_weights, ECOD_norms

**Scope.** Every template is compared with DaliLite against every template in
its own **ECOD H-group**, itself included ("internal comparisons" in Schaeffer
et al., PNAS 2023). Hits with Z < 2 (DaliLite's reporting threshold) are
dropped. The original ran each ordered pair with pairwise `dali.pl
--pdbfile1/--pdbfile2` (step 15). `sweep_hgroup(pairwise=True)` does the same
(one `--cd1/--cd2` run per ordered pair on imported `.dat` files) and is the mode
to use. Database mode (`pairwise=False`, one search per member against the
H-group) is about 2.3× cheaper and gives the same self Z and outlier sets, but
it can align a pair differently in each direction, so its `.info` files match
develop285 less often (1,345 vs 1,927 of 3,215 on the 40-H-group sample).

**Bad members (original step 17).** A member's score is the mean Z of every hit
it takes part in, as query or as hit (its self hit counts twice). Members scoring
below 0.67 × the H-group's median score are "bad": they keep their norm, but they
get no `.info` or `.weight`, and every hit involving them is dropped before the
weights and `.info` of the others are computed (steps 18–19). This is the
"excluded templates" set below: in H-group 196.1 the filter flags exactly the one
member develop285 lacks.

**Rows.** Each ordered hit (A as query, B found with Z ≥ 2) produces one row in
`A.info` (A's aligned residues) and one in `B.info` (B's aligned residues). A
pair that hits in both directions therefore appears twice in each file, and
the self hit appears twice. 99.8% of partners in develop285 appear exactly
twice.

**.info.** `partner<TAB>Z<TAB>qscore_raw<TAB>alignment`. The alignment is the
owner's residues in idx order: uppercase = aligned in this row, lowercase =
not. develop285 also has `-` gap columns from the DaliLite alignment; we omit
them, since nothing reads them (step 8 uses Z and qscore; the weights use only
letter case).

**.weight.** `idx<TAB>count<TAB>n_rows<TAB>weight`, where n_rows = rows in
the `.info`, count = rows aligning idx, and weight = round(count / n_rows, 2).

**qscore_raw** of a row = round(Σ weight over its aligned residues, 2), using
the rounded weights. So the weights are computed first, from all rows, and the
qscores from them. The self row's qscore equals the total weight.

**ECOD_norms.** `uid<TAB>Z`, the template's self-comparison Z. The file is
written in H-group blocks.

Consumers:

- Step 8: `qscore = qscore_raw / Σ weight` (DOMASS `Dqscore`); `ztile` and
  `qtile` = fraction of `.info` rows with higher Z / higher qscore_raw, all
  rows counted (DOMASS `Dztile`, `Dqtile`). A hit to a template without `.info`
  gets −1 for all three.
- Step 10 judge: +1 each for ztile < 0.75, qtile < 0.75, and
  `znorm = round(Z / norm, 2) > 0.225` (0.0 if the template has no norm).
- Steps 19 and 23: weighted template coverage from `posi_weights`.

The step 8 data can also come from the database
(`ecod_commons.dpam_domain_scores`, `dpam_position_weights`), which holds the
same 58,692 templates as the files.

## Running DaliLite

`internal.sweep_hgroup(uids, pdb_dir, work, dali_bin, raw_out)` does one
H-group:

1. Copies each PDB into `work/` and imports it with `import.pl`, under a
   4-character base-36 id, into `work/DAT/`. A member that does not import
   gives exactly one `.dat` or none; failures are returned, not raised.
2. With `pairwise=True`, runs `dali.pl --cd1 A --cd2 B --outfmt
   summary,equivalences` for each ordered pair (self included); a pair with no
   DaliLite output is recorded as an error, since DaliLite writes a `.txt` even
   when nothing aligns. With `pairwise=False`, writes `db.list` and runs each
   member as `--cd1` against it (database mode). Each query runs in its own
   `run_{code}/`.
3. Appends `query, hit, Z, query residues, hit residues` to `raw_out`.

Two DaliLite traps, both silent:

- **Paths must be short.** The Fortran truncates long paths and then finds no
  structures, without an error. `sweep_hgroup` copies the PDBs locally and
  passes relative `../DAT` and `../db.list`.
- **Import ids are 4 characters** plus a chain letter.

The raw files are then aggregated: `read_raw` → `rows_by_owner` →
`write_template` per template (needs `dali_sequence(pdb)` for the letters), and
`self_z` → `write_norms`. Aggregation needs every raw file of an H-group but no
other H-group.

## DaliLite build

develop285 was built with an older DaliLite.v5 than the one in
`~/src/Dali_v5`. Ten of the 34 Fortran sources differ (`comparemodules.f`,
`parsi-*.f`, `wolf_original.f`, `soap4.f`, `util.f`, `puu*.f`), with upstream
changes from 2023–2025. Self-comparison Z is unaffected (norms match), but
pairwise alignments differ: the newer build finds better alignments and higher
Z, often by 1–3 units (e.g. 3.5 → 6.5), and so reports ~12% more partners above
Z 2. Built from the hgd sources, the old build reproduces develop285's Z
exactly on the pairs checked (8 of 8, including 4 it scores below 2).

With the newer build, the 40-H-group October sweep reproduced 3,210 / 3,215
norms but only 254 / 3,215 `.info` files: 128,166 extra partners and Z equal on
56% of shared rows. That sweep is kept in `../dpam_c2_data/refbuild_repro/*.raw`
for comparison.

**Consequence for DPAM itself (measured 2026-12):** step 7 also runs the newer
DaliLite. Its query Z are then ranked (`ztile`) against `.info` Z from the old
build, and they feed DOMASS, which was trained on old-build features. Rerunning
step 7 with each build (`../dpam_c2_data/step7_build_drift/`, 115 proteins from
clean 10K batches) gives iteration-1 Z higher on the newer build for 45% of
shared hits (mean +0.43, p99 +4.0); about 6% of shared hits cross Z 3 or 5, and
the newer build hits 8.6% more templates. On 4 proteins with full v1 outputs,
the old build matches v1's `_good_hits` Z on 1,172 / 1,172 hits, the newer build
on 1,019. The build used for v295 references and for step 7 should be the same.

The old build prints a text alignment, not "Structural equivalences", for
`--outfmt alignments`; v2's step 7 parser reads only equivalences, so on the old
build it silently finds no hits. Step 7 must request `equivalences` explicitly
(`hgd_recovered/DaliLite.v5_qcong_eqv/bin/dali.pl` is a wrapper that does this).

## Reproducing develop285

**Original DaliLite, full H-group membership:** the 40 H-groups below, every
member (bad ones included, so step 17 is tested), 13.0M ordered pairs. Two runs:
pairwise mode (`refbuild_repro/qcong_pw/`, ≤ 15K-pair chunks, 138 SLURM tasks)
and database mode (`refbuild_repro/qcong/`, ≤ 40K-pair chunks, 75 tasks), each
`sweep.sh` → `run_chunk.py` → `{hg}.{chunk}.raw`. `compare.py` rebuilds each complete H-group
with `build_hgroup` and checks the bad set, norms, `.info` rows (partner, Z,
aligned residues; qscore within 0.01) and `.weight` text.

| Set | Members | Bad set matches | Norms | `.info` | `.weight` |
|---|---|---|---|---|---|
| 196.1 | 26 | yes (1) | 26 / 26 | 25 / 25 | 25 / 25 |
| 40 H-groups, pairwise | 3,382 | 40 / 40 (167 bad) | 3,382 / 3,382 | 1,927 / 3,215 | 1,934 / 3,215 |
| 40 H-groups, database mode | 3,382 | 40 / 40 | 3,382 / 3,382 | 1,345 / 3,215 | 1,353 / 3,215 |

Whole-file counts understate the match in large H-groups, where one differing row
makes the file differ. Row by row (pairwise run): 99.84% of the 2,049,798
develop285 rows are reproduced exactly and 99.94% have the same partner and Z;
where the qscore differs, the median relative difference is 0.01% (p90 0.03%,
max 10%). The remaining differences are most likely our rebuild of the old
DaliLite with gfortran 11 (the original binaries need `libgfortran.so.3`, which
we don't have); this can't be tested directly. The 167 bad members have no
`.info` in either set. 22 pairs failed, all involving 4 domains that `import.pl`
cannot import (002443696, 002150448, 002101310, 001390261); develop285 has no
norm or `.info` for them either.

**October run (newer DaliLite, superseded):**

`../dpam_c2_data/refbuild_repro/`:

- `hgroups.txt`: 40 H-groups (seed 7), stratified by size (2–10, 11–60,
  61–300, 301–1000 members).
- `sweep.sh` (SLURM array, 1 CPU each) → `run_hgroup.py` → `{hg}.raw`. The
  sweep is restricted to `info_uids.txt`, the 58,692 templates that have an
  `.info` (see "Excluded templates").
- `compare.py <dir> <hgroups…>` rebuilds the files into `<dir>/out` and
  compares them with develop285: rows (partner and aligned set), partner/Z
  pairs, `.weight` text, qscores (±0.01), and norms.

Results:

| Set | Templates | `.info` rows identical | `.weight` identical | Norms identical |
|---|---|---|---|---|
| H-group 108.3 (pilot) | 8 | 6 | 6 | 8 |
| 40 H-groups | 3,215 | 254 | 254 | 3,210 |

The pilot's small differences hid the build difference; the 40-H-group run shows
it (see "DaliLite build").

## Cost of a full sweep

The work is one DaliLite database search per template against its H-group:
41.8M ordered pairs over 3,684 H-groups for develop285. The largest H-groups
dominate: 11.1 (3,036 members, 9.2M pairs), 2003.1 (2,947), 2002.1 (2,045).

- Measured on the 40-H-group sample (13.0M ordered pairs, 1 CPU per task):
  pairwise mode 866 CPU-hours, about 0.24 s per pair; database mode 383
  CPU-hours, about 0.11 s per pair. The longest tasks were 12 h (15K pairs) and
  18 h (40K pairs).
- Estimated for develop285 scale (41.8M ordered pairs): about 2,800 CPU-hours
  pairwise, about 1,200 in database mode. The sample is weighted toward large
  H-groups, so treat these as rough.

Each query is independent, so a large H-group can be split across array tasks
by query, sharing one imported `DAT/` per task.

## Open questions

1. **Excluded templates: resolved.** The 4,373 ECOD70 templates without
   `.info` or `.weight` are original step 17's bad members (above). Hits to
   them get −1 qscore/ztile/qtile in step 8. The port reproduces the filter.
2. **Missing norms.** 412 templates have no norm; mostly tiny (median length
   30) and including all 173 without a `.dssp`. Inferred: DaliLite failed to
   import or self-compare them.
3. **DaliLite build: identified, decision pending.** See "DaliLite build".
   Reproducing develop285 needs the old build, and v1's step 7 scores are
   reproduced only by the old build. Recommendation: the old build for both the
   v295 references and step 7.

## Not covered: DOMASS

The checkpoint `domass_epo29` is TF1, 13 inputs → 64 ReLU → 2 softmax, Adam
lr 1e-5, L2 2e-4 on the kernels, batch 100; the label is "hit is in the same
T-group as the true domain". This differs from the PNAS description (64 → 16
→ 2, min-max scaling), so trust the checkpoint and code. The training data and
harness were since recovered and reproduced: `scripts/domass/` and
`V295_REFERENCE_REGENERATION_PLAN.md` §5 WS5.

End to end on the 10K SwissProt validation set (9,938 proteins with a v1
reference, step 7 complete in every batch), two retrained checkpoints against
production `domass_epo29`:

| Checkpoint | v1 domains missed | T-group agreement | `good_domain` agreement | Empty proteins |
|---|---|---|---|---|
| production | 6.87% | 93.02% | 97.53% | 129 |
| retrained, fold 2 | 8.86% | 94.45% | 97.74% | 234 |
| retrained, fold 4 | 9.26% | 94.80% | 98.00% | 219 |

The retrained models agree better with v1 on the T-group but keep fewer
domains. Whether to adopt one for v295 is open.
