"""
ECOD "internal comparisons": all-vs-all DaliLite within each H-group, and the
three files derived from them.

Port of the original generators, develop_dpam steps 14-19 (recovered from hgd, see
docs/V295_REFERENCE_REGENERATION_PLAN.md section 0):

  14  every ordered pair of members within each H-group, self included
  15  DaliLite on each pair                         -> sweep_hgroup (pairwise=True)
  16  ECOD_norms = self-pair Z                       -> self_z
  17  "bad" members: mean Z over all their hits < 0.67 x the H-group median
                                                     -> bad_domains
  18  posi_weights from hits between non-bad members -> rows_by_owner(exclude=bad),
  19  .info for non-bad members, same hits             write_template

Bad members get a norm but no .info or .weight, and never appear as a partner;
these are the ~4,400 develop285 templates without .info.

develop285 file definitions:

  ecod_internal/{uid[-2:]}/{uid}.info
      One row per DALI hit (Z >= 2) between the template and a member of its
      H-group, in each direction: the template's run as query and each
      partner's run that hit it. The self hit is included, also twice.
      Columns: partner uid, Z, raw qscore, the template's alignment row
      (uppercase = aligned residue, lowercase = unaligned).
  posi_weights/{uid[-2:]}/{uid}.weight
      Per DALI residue index: count of .info rows aligning it, number of rows,
      weight = round(count / rows, 2).
  ECOD_norms
      The template's self-comparison Z.

The raw qscore of a row is the sum of the template's rounded weights over the
residues that row aligns, so weights are computed before qscores.

Our .info alignment rows omit DaliLite's '-' gap columns; no consumer reads
them (step 8 uses Z and qscore; weights use the case of the letters).
"""

import re
import shutil
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Set, Tuple

from dpam.refbuild.simple import BACKBONE
from dpam.utils.amino_acids import three_to_one
from dpam.utils.ranges import range_to_residues, residues_to_range

Z_CUTOFF = 2.0
_SUMMARY = re.compile(r'^\s*\d+:\s+(\w{4})-(\w)\s+(-?[\d.]+)\s')
_EQUIV = re.compile(r'^\s*\d+:\s+\S+\s+(\w{4})-(\w)\s+(\d+)\s*-\s*(\d+)\s+<=>\s+(\d+)\s*-\s*(\d+)')


@dataclass
class Hit:
    """One DaliLite hit; residues are DALI indices (1..N) of each structure."""
    query: str
    hit: str
    z: float
    query_resids: Set[int]
    hit_resids: Set[int]


def parse_dali_txt(text: str, query: str, code_to_uid: Dict[str, str]) -> List[Hit]:
    """Hits from a DaliLite --outfmt summary,equivalences text file."""
    hits: Dict[str, Hit] = {}
    section = None
    for line in text.splitlines():
        if line.startswith('# No:'):
            section = 'summary'
            continue
        if line.startswith('# Structural equivalences'):
            section = 'equiv'
            continue
        if line.startswith('#'):
            section = None
            continue
        if section == 'summary':
            m = _SUMMARY.match(line)
            if m:
                code = m.group(1) + m.group(2)
                hits[code] = Hit(query, code_to_uid[code], float(m.group(3)), set(), set())
        elif section == 'equiv':
            m = _EQUIV.match(line)
            if m:
                h = hits[m.group(1) + m.group(2)]
                q0, q1, t0, t1 = (int(x) for x in m.group(3, 4, 5, 6))
                h.query_resids.update(range(q0, q1 + 1))
                h.hit_resids.update(range(t0, t1 + 1))
    return [h for h in hits.values() if h.z >= Z_CUTOFF]


def dali_sequence(pdb_file: Path) -> str:
    """One-letter sequence of the residues DaliLite imports (complete backbone)."""
    atoms: Dict[Tuple[str, str], set] = {}
    names: Dict[Tuple[str, str], str] = {}
    for line in open(pdb_file):
        if line.startswith('ATOM'):
            key = (line[21], line[22:27])
            atoms.setdefault(key, set()).add(line[12:16].strip())
            names.setdefault(key, line[17:20])
    return ''.join(three_to_one(names[k]) for k in atoms if all(a in atoms[k] for a in BACKBONE))


def _code(i: int) -> str:
    """DaliLite structure ids are 4 characters; enumerate them in base 36."""
    digits = '0123456789abcdefghijklmnopqrstuvwxyz'
    s = ''
    for _ in range(4):
        i, r = divmod(i, 36)
        s = digits[r] + s
    return s


def sweep_hgroup(uids: List[str], pdb_dir: Path, work: Path, dali_bin: Path,
                 raw_out: Path, queries: Optional[List[str]] = None,
                 targets: Optional[List[str]] = None,
                 pairwise: bool = False) -> Dict[str, str]:
    """
    Run each member as a DaliLite query against all members (self included)
    and append its hits to raw_out.

    pairwise=False searches each query against the members as a database.
    pairwise=True runs one DaliLite comparison per ordered pair (--cd1/--cd2),
    as original step 15 did with --pdbfile1/--pdbfile2. Z is the same either
    way, but database mode can give a pair a different alignment in each
    direction; pairwise mode is symmetric and reproduces develop285.

    queries / targets (subsets of uids, default all) restrict the sweep to
    those query x target pairs, e.g. to add members to an existing sweep.

    raw_out rows: query uid, hit uid, Z, query residues, hit residues.
    Returns {uid: error} for members DaliLite could not import or search.
    """
    query_set = set(uids if queries is None else queries)
    target_set = set(uids if targets is None else targets)
    work.mkdir(parents=True, exist_ok=True)
    dat = work / 'DAT'
    dat.mkdir(exist_ok=True)
    errors: Dict[str, str] = {}
    code_to_uid: Dict[str, str] = {}
    for i, uid in enumerate(uids):
        pdbid = _code(i)
        local = work / f'{pdbid}.pdb'
        shutil.copy(pdb_dir / f'{uid}.pdb', local)
        subprocess.run([str(dali_bin / 'import.pl'), '--pdbfile', local.name, '--pdbid', pdbid,
                        '--dat', 'DAT', '--clean'], cwd=work, capture_output=True)
        made = sorted(dat.glob(f'{pdbid}?.dat'))
        if len(made) != 1:
            errors[uid] = f'import produced {len(made)} chains'
            continue
        code_to_uid[made[0].stem] = uid
        local.unlink()

    db_list = work / 'db.list'
    db_list.write_text(''.join(c + '\n' for c, u in code_to_uid.items() if u in target_set))
    with open(raw_out, 'a') as out:
        for code, uid in code_to_uid.items():
            if uid not in query_set:
                continue
            run = work / f'run_{code}'
            run.mkdir(exist_ok=True)
            # Relative paths: DaliLite's Fortran truncates long ones and then
            # finds nothing, without an error.
            common = ['--dat1', '../DAT', '--dat2', '../DAT',
                      '--outfmt', 'summary,equivalences', '--clean']
            if pairwise:
                calls = [['--cd1', code, '--cd2', c2] for c2, u2 in code_to_uid.items()
                         if u2 in target_set]
            else:
                calls = [['--cd1', code, '--db', '../db.list']]
            text = []
            for call in calls:
                txt = run / f'{code}.txt'
                if txt.exists():
                    txt.unlink()
                subprocess.run([str(dali_bin / 'dali.pl')] + call + common,
                               cwd=run, capture_output=True)
                if txt.exists():
                    text.append(txt.read_text())
                elif pairwise:
                    # Every target was imported, and DaliLite writes a .txt even
                    # when nothing aligns: a missing one means the run failed.
                    errors[f'{uid}:{code_to_uid[call[3]]}'] = 'no DaliLite output'
            if not text and not pairwise:
                errors[uid] = 'no DaliLite output'
                continue
            for t in text:
                for h in parse_dali_txt(t, uid, code_to_uid):
                    out.write(f'{h.query}\t{h.hit}\t{h.z}\t'
                              f'{residues_to_range(sorted(h.query_resids))}\t'
                              f'{residues_to_range(sorted(h.hit_resids))}\n')
            shutil.rmtree(run)
    return errors


def read_raw(paths: Iterable[Path]) -> Iterator[Hit]:
    for path in paths:
        for line in open(path):
            q, t, z, qr, tr = line.rstrip('\n').split('\t')
            yield Hit(q, t, float(z), range_to_residues(qr), range_to_residues(tr))


@dataclass
class InternalRow:
    partner: str
    z: float
    aligned: Set[int]


BAD_FRACTION = 0.67


def bad_domains(hits: Iterable[Hit]) -> Set[str]:
    """
    Original step 17, for the hits of one H-group: a member's score is the mean
    Z of every hit it takes part in, as query or as hit (a self hit counts
    twice); it is bad when that is below 0.67 x the median score over the
    members that have hits.
    """
    scores: Dict[str, List[float]] = defaultdict(list)
    for h in hits:
        scores[h.query].append(h.z)
        scores[h.hit].append(h.z)
    if not scores:
        return set()
    means = {uid: sum(z) / len(z) for uid, z in scores.items()}
    ordered = sorted(means.values())
    n = len(ordered)
    median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
    return {uid for uid, m in means.items() if m < BAD_FRACTION * median}


def rows_by_owner(hits: Iterable[Hit],
                  exclude: Optional[Set[str]] = None) -> Dict[str, List[InternalRow]]:
    """
    Each hit gives a row to the query (query side) and to the hit (hit side).
    Hits involving a member of exclude (the bad domains) give no rows, as in
    the original steps 18 and 19.
    """
    exclude = exclude or set()
    rows: Dict[str, List[InternalRow]] = defaultdict(list)
    for h in hits:
        if h.query in exclude or h.hit in exclude:
            continue
        rows[h.query].append(InternalRow(h.hit, h.z, h.query_resids))
        rows[h.hit].append(InternalRow(h.query, h.z, h.hit_resids))
    return rows


def self_z(hits: Iterable[Hit]) -> Dict[str, float]:
    return {h.query: h.z for h in hits if h.query == h.hit}


def write_template(uid: str, rows: List[InternalRow], sequence: str,
                   out_dir: Path) -> None:
    """Write posi_weights and ecod_internal files for one template."""
    n = len(rows)
    counts = [0] * (len(sequence) + 1)
    for r in rows:
        for i in r.aligned:
            counts[i] += 1
    weights = [round(c / n, 2) for c in counts]

    shard = uid[-2:]
    wdir = out_dir / 'posi_weights' / shard
    idir = out_dir / 'ecod_internal' / shard
    wdir.mkdir(parents=True, exist_ok=True)
    idir.mkdir(parents=True, exist_ok=True)
    with open(wdir / f'{uid}.weight', 'w') as f:
        for i in range(1, len(sequence) + 1):
            if counts[i]:   # the original lists aligned positions only
                f.write(f'{i}\t{counts[i]}\t{n}\t{weights[i]}\n')
    with open(idir / f'{uid}.info', 'w') as f:
        for r in rows:
            q = round(sum(weights[i] for i in r.aligned), 2)
            aln = ''.join(c.upper() if i in r.aligned else c.lower()
                          for i, c in enumerate(sequence, 1))
            f.write(f'{r.partner}\t{r.z}\t{q}\t{aln}\n')


def write_norms(norms: Dict[str, float], out: Path, order: Optional[List[str]] = None) -> None:
    with open(out, 'w') as f:
        for uid in (order or norms):
            if uid in norms:
                f.write(f'{uid}\t{norms[uid]}\n')


def build_hgroup(hits: List[Hit], pdb_dir: Path, out_dir: Path) -> Tuple[Dict[str, float], Set[str]]:
    """
    Original steps 16-19 for one H-group, from all of its hits: write .weight
    and .info for every member that is not bad and has hits with other good
    members; return (norms, bad). Norms cover every member with a self hit,
    bad ones included, as in develop285.
    """
    norms = self_z(hits)
    bad = bad_domains(hits)
    for uid, rows in rows_by_owner(hits, exclude=bad).items():
        write_template(uid, rows, dali_sequence(pdb_dir / f'{uid}.pdb'), out_dir)
    return norms, bad
