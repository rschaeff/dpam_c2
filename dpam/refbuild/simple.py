"""
Reference files derived directly from the ECOD domains file and template PDBs.

All of them are keyed by the template list (ECOD70 in develop285): the uids
whose domain PDBs are in ECOD_pdbs/.
"""

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

BACKBONE = ('N', 'CA', 'C', 'O')
_SEGMENT = re.compile(r'^(.+):(-?\d+)(?:-(-?\d+))?$')


@dataclass(frozen=True)
class EcodDomain:
    uid: str
    ecod_id: str
    f_id: str
    pdb: str
    seqid_range: str

    @property
    def h_group(self) -> str:
        return '.'.join(self.f_id.split('.')[:2])

    @property
    def t_group(self) -> str:
        return '.'.join(self.f_id.split('.')[:3])


def read_ecod_domains(path: Path, uids: Optional[set] = None) -> Dict[str, EcodDomain]:
    """Read ecod.*.domains.txt (columns uid, ecod_id, ..., f_id, pdb, chain, pdb_range, seqid_range)."""
    domains = {}
    with open(path) as f:
        for line in f:
            if line.startswith('#'):
                continue
            w = line.rstrip('\n').split('\t')
            if uids is not None and w[0] not in uids:
                continue
            domains[w[0]] = EcodDomain(w[0], w[1], w[3], w[4], w[7])
    return domains


def seqid_segments(seqid_range: str) -> List[Tuple[str, int, int]]:
    """'A:1-50,A:60-100' -> [('A', 1, 50), ('A', 60, 100)]; 'C:24' is one residue."""
    segs = []
    for seg in seqid_range.split(','):
        m = _SEGMENT.match(seg)
        if not m:
            raise ValueError(f'bad seqid range segment {seg!r} in {seqid_range!r}')
        start = int(m.group(2))
        segs.append((m.group(1), start, int(m.group(3) or start)))
    return segs


def domain_length(seqid_range: str) -> int:
    """Residues spanned by seqid_range (observed or not), as in ECOD_length."""
    return sum(e - s + 1 for _, s, e in seqid_segments(seqid_range))


def write_ecod_length(domains: Iterable[EcodDomain], out: Path) -> None:
    with open(out, 'w') as f:
        for d in domains:
            f.write(f'{d.uid}\t{d.ecod_id}\t{domain_length(d.seqid_range)}\n')


def write_ecod_pdbmap(domains: Iterable[EcodDomain], out: Path) -> None:
    with open(out, 'w') as f:
        for d in domains:
            f.write(f'{d.uid}\t{d.pdb}\t{d.seqid_range}\n')


def write_tgroup_length(domains: Iterable[EcodDomain], out: Path) -> None:
    """Median template length per T-group (develop285 uses the median, not the mean)."""
    lengths = defaultdict(list)
    for d in domains:
        lengths[d.t_group].append(domain_length(d.seqid_range))
    with open(out, 'w') as f:
        for tgroup, ls in lengths.items():
            f.write(f'{tgroup}\t{float(statistics.median(ls))}\n')


def pdb_residues(pdb_file: Path) -> List[int]:
    """
    Residue numbers that DaliLite imports, in file order: residues with a
    complete N/CA/C/O backbone. Their 1-based index is DALI's numbering.
    """
    atoms: Dict[Tuple[str, str], set] = {}
    order: List[Tuple[str, str]] = []
    with open(pdb_file) as f:
        for line in f:
            if not line.startswith('ATOM'):
                continue
            key = (line[21], line[22:27])   # chain, resSeq + iCode
            if key not in atoms:
                atoms[key] = set()
                order.append(key)
            atoms[key].add(line[12:16].strip())
    return [int(k[1][:4]) for k in order if all(a in atoms[k] for a in BACKBONE)]


def ecod_map(domain: EcodDomain, pdb_file: Path) -> List[Tuple[int, int]]:
    """
    ECOD_maps rows: (DALI index, position within the seqid range).

    Template PDBs are numbered by seqid; the second column is the residue's
    1-based position in the domain's seqid-range residue list, the numbering
    of step 5 HHsearch template positions.
    """
    seqpos = {}
    pos = 0
    for _, start, end in seqid_segments(domain.seqid_range):
        for resnum in range(start, end + 1):
            pos += 1
            seqpos[resnum] = pos
    return [(i, seqpos[r]) for i, r in enumerate(pdb_residues(pdb_file), 1) if r in seqpos]


def write_ecod_map(domain: EcodDomain, pdb_file: Path, out: Path) -> None:
    with open(out, 'w') as f:
        for idx, pos in ecod_map(domain, pdb_file):
            f.write(f'{idx}\t{pos}\n')
