"""
Reference-file generators (dpam.refbuild).

The real check is reproducing develop285 (docs/REFERENCE_BUILD.md); these pin
the definitions that check established.
"""

from dpam.refbuild.internal import (
    Hit, bad_domains, build_hgroup, parse_dali_txt, rows_by_owner, self_z, write_template,
)
from dpam.refbuild.simple import (
    EcodDomain, domain_length, ecod_map, seqid_segments,
)

DALI_TXT = """\
# Job: test
# Query: 0000A
# No:  Chain   Z    rmsd lali nres  %id PDB  Description
   1:  0000-A 24.3  0.0  119   119  100
   2:  0003-A 14.9  1.3   97    98   37
   3:  0001-A  1.8  4.0   30    90    5

# Structural equivalences
   1: 0000-A 0000-A     1 - 119 <=>    1 - 119   (GLU    2  - ALA  120  <=> GLU    2  - ALA  120 )
   2: 0000-A 0003-A    13 -  80 <=>    1 -  68   (ASN   14  - GLU   81  <=> SER    1  - ARG   68 )
   2: 0000-A 0003-A    87 -  91 <=>   69 -  73   (CYS   88  - LEU   92  <=> GLU   69  - ILE   73 )
   3: 0000-A 0001-A     1 -  30 <=>    1 -  30   (CYS   88  - LEU   92  <=> GLU   69  - ILE   73 )
"""


def test_parse_dali_txt():
    codes = {'0000A': 'u0', '0001A': 'u1', '0003A': 'u3'}
    hits = parse_dali_txt(DALI_TXT, 'u0', codes)
    assert [(h.hit, h.z) for h in hits] == [('u0', 24.3), ('u3', 14.9)]   # Z < 2 dropped
    assert hits[1].query_resids == set(range(13, 81)) | set(range(87, 92))
    assert hits[1].hit_resids == set(range(1, 74))


def test_internal_files(tmp_path):
    # Template 'a' (4 residues): self hit and one hit to 'b' in each direction.
    hits = [
        Hit('a', 'a', 10.0, {1, 2, 3, 4}, {1, 2, 3, 4}),
        Hit('a', 'b', 5.0, {1, 2}, {3, 4}),
        Hit('b', 'a', 4.0, {3, 4}, {2, 3}),
    ]
    rows = rows_by_owner(hits)
    # a: two self rows plus one row per direction of the a/b pair
    assert sorted((r.partner, r.z) for r in rows['a']) == \
        [('a', 10.0), ('a', 10.0), ('b', 4.0), ('b', 5.0)]
    assert self_z(hits) == {'a': 10.0}

    write_template('a', rows['a'], 'MKLV', tmp_path)
    weight = (tmp_path / 'posi_weights' / 'a' / 'a.weight').read_text().split('\n')
    # residue 1: self x2 + a->b = 3 of 4 rows; residue 2: also in b->a = 4 of 4
    assert weight[:4] == ['1\t3\t4\t0.75', '2\t4\t4\t1.0', '3\t3\t4\t0.75', '4\t2\t4\t0.5']
    info = [l.split('\t') for l in
            (tmp_path / 'ecod_internal' / 'a' / 'a.info').read_text().splitlines()]
    by_z = {float(r[1]): r for r in info}
    assert by_z[10.0][2:] == ['3.0', 'MKLV']           # self qscore = total weight
    assert by_z[5.0][2:] == ['1.75', 'MKlv']
    assert by_z[4.0][2:] == ['1.75', 'mKLv']


def test_seqid_ranges():
    assert seqid_segments('C:24,C:49-355') == [('C', 24, 24), ('C', 49, 355)]
    assert domain_length('A:1-10,A:20-29') == 20


def test_ecod_map_skips_incomplete_backbone(tmp_path):
    lines = []
    for resnum, atoms in [(5, 'N CA C O'), (6, 'N CA C O'), (7, 'N CA C'), (12, 'N CA C O')]:
        for a in atoms.split():
            lines.append(f'ATOM      1  {a:<3} ALA A{resnum:>4}       0.000   0.000   0.000  1.00  0.00')
    pdb = tmp_path / 'x.pdb'
    pdb.write_text('\n'.join(lines) + '\n')
    dom = EcodDomain('x', 'e1abcA1', '1.1.1.1', '1abc', 'A:5-7,A:10-12')
    # seqid positions: 5,6,7 -> 1,2,3; 10,11,12 -> 4,5,6. Residue 7 is not imported.
    assert ecod_map(dom, pdb) == [(1, 1), (2, 2), (3, 6)]


def test_bad_domains_original_step17():
    # Mean Z over every hit a member takes part in (self hit counted twice);
    # bad = mean < 0.67 x median of the members' means.
    hits = [
        Hit('a', 'a', 20.0, set(), set()), Hit('b', 'b', 20.0, set(), set()),
        Hit('c', 'c', 20.0, set(), set()), Hit('d', 'd', 4.0, set(), set()),
        Hit('a', 'b', 10.0, set(), set()), Hit('d', 'a', 2.0, set(), set()),
    ]
    # means: a (20+20+10+2)/4 = 13, b 50/3 = 16.7, c 20, d (4+4+2)/3 = 3.3
    # median (13 + 16.7) / 2 = 14.8; 0.67 x 14.8 = 9.95 -> only d is bad
    assert bad_domains(hits) == {'d'}
    assert bad_domains([]) == set()


def test_bad_members_give_no_rows():
    hits = [Hit('a', 'a', 9.0, {1}, {1}), Hit('a', 'd', 3.0, {1}, {1}), Hit('d', 'd', 3.0, {1}, {1})]
    rows = rows_by_owner(hits, exclude={'d'})
    assert set(rows) == {'a'}
    assert [r.partner for r in rows['a']] == ['a', 'a']


def test_weight_lists_aligned_positions_only(tmp_path):
    write_template('a', [rows_by_owner([Hit('a', 'a', 5.0, {1, 3}, {1, 3})])['a'][0]], 'MKL', tmp_path)
    assert (tmp_path / 'posi_weights' / 'a' / 'a.weight').read_text() == '1\t1\t1\t1.0\n3\t1\t1\t1.0\n'


def test_build_hgroup_keeps_norms_of_bad_members(tmp_path):
    pdb = tmp_path / 'pdb'
    pdb.mkdir()
    for uid in ('a', 'b', 'd'):
        (pdb / f'{uid}.pdb').write_text(''.join(
            f'ATOM      1  {at:<3} ALA A{i:>4}       0.000   0.000   0.000  1.00  0.00\n'
            for i in (1, 2) for at in ('N', 'CA', 'C', 'O')))
    hits = [Hit('a', 'a', 20.0, {1, 2}, {1, 2}), Hit('b', 'b', 20.0, {1, 2}, {1, 2}),
            Hit('d', 'd', 2.0, {1, 2}, {1, 2}), Hit('a', 'b', 8.0, {1}, {2})]
    norms, bad = build_hgroup(hits, pdb, tmp_path / 'out')
    assert bad == {'d'} and norms == {'a': 20.0, 'b': 20.0, 'd': 2.0}
    assert not (tmp_path / 'out' / 'ecod_internal' / 'd').exists()
    assert (tmp_path / 'out' / 'ecod_internal' / 'a' / 'a.info').exists()
