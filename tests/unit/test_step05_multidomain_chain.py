"""
Unit tests for step 5's handling of multi-domain PDB chains.

DPAM runs HHsearch against full PDB chains rather than domain-level profiles,
so one hit can cover several ECOD domains. v1 keyed its pdbmap by residue and
kept every domain of a chain; v2 keyed by chain and kept only the last, which
made 26% of develop285's ECOD domains unreachable through step 5. These tests
pin the fixed behaviour.
"""

import pytest

from dpam.core.models import HHSearchAlignment
from dpam.io.reference_data import load_ecod_pdbmap
from dpam.steps.step05_map_ecod import map_pdb_to_ecod


def _alignment(query_seq, template_seq, query_start=1, template_start=1):
    return HHSearchAlignment(
        hit_id='1ABC_A',
        probability=99.9,
        evalue='1e-30',
        score='250.0',
        aligned_cols='100',
        identities='55%',
        similarity='0.950',
        sum_probs='95.0',
        query_seq=query_seq,
        template_seq=template_seq,
        query_start=query_start,
        template_start=template_start,
        query_end=query_start + len(query_seq.replace('-', '')) - 1,
        template_end=template_start + len(template_seq.replace('-', '')) - 1,
    )


@pytest.fixture
def two_domain_chain():
    """A chain whose residues 1-50 are one ECOD domain and 51-100 another."""
    return {
        '1ABC_A': [
            ('000000001', 'A', list(range(1, 51))),
            ('000000002', 'A', list(range(51, 101))),
        ]
    }


@pytest.fixture
def lengths():
    return {
        '000000001': ('e1abcA1', 50),
        '000000002': ('e1abcA2', 50),
    }


class TestMultiDomainChain:
    def test_both_domains_are_mapped(self, two_domain_chain, lengths):
        """A gapless 100-residue alignment must yield BOTH domains, not one."""
        seq = 'A' * 100
        mappings = map_pdb_to_ecod(
            hit_id='1ABC_A',
            alignment=_alignment(seq, seq),
            ecod_pdbmap=two_domain_chain,
            ecod_lengths=lengths,
        )

        assert len(mappings) == 2
        assert {m.ecod_num for m in mappings} == {'000000001', '000000002'}

    def test_each_domain_gets_only_its_own_residues(self, two_domain_chain, lengths):
        """Query ranges must split at the domain boundary, not duplicate."""
        seq = 'A' * 100
        mappings = map_pdb_to_ecod(
            hit_id='1ABC_A',
            alignment=_alignment(seq, seq),
            ecod_pdbmap=two_domain_chain,
            ecod_lengths=lengths,
        )
        by_num = {m.ecod_num: m for m in mappings}

        assert by_num['000000001'].query_range == '1-50'
        assert by_num['000000002'].query_range == '51-100'
        # Each covers its whole 50-residue domain
        assert by_num['000000001'].coverage == 1.0
        assert by_num['000000002'].coverage == 1.0

    def test_partial_alignment_hits_only_the_covered_domain(
        self, two_domain_chain, lengths
    ):
        """An alignment confined to the first domain maps only that domain."""
        seq = 'A' * 50
        mappings = map_pdb_to_ecod(
            hit_id='1ABC_A',
            alignment=_alignment(seq, seq),
            ecod_pdbmap=two_domain_chain,
            ecod_lengths=lengths,
        )

        assert len(mappings) == 1
        assert mappings[0].ecod_num == '000000001'

    def test_min_aligned_drops_one_domain_without_the_other(
        self, two_domain_chain, lengths
    ):
        """A domain under min_aligned is dropped; its neighbour survives."""
        # 55 aligned residues: 50 in domain 1, only 5 in domain 2
        seq = 'A' * 55
        mappings = map_pdb_to_ecod(
            hit_id='1ABC_A',
            alignment=_alignment(seq, seq),
            ecod_pdbmap=two_domain_chain,
            ecod_lengths=lengths,
            min_aligned=10,
        )

        assert len(mappings) == 1
        assert mappings[0].ecod_num == '000000001'

    def test_unknown_length_skips_only_that_domain(self, two_domain_chain):
        """A domain missing from ECOD_length must not lose its neighbour."""
        seq = 'A' * 100
        mappings = map_pdb_to_ecod(
            hit_id='1ABC_A',
            alignment=_alignment(seq, seq),
            ecod_pdbmap=two_domain_chain,
            ecod_lengths={'000000002': ('e1abcA2', 50)},  # domain 1 absent
        )

        assert len(mappings) == 1
        assert mappings[0].ecod_num == '000000002'

    def test_unmapped_chain_returns_empty(self, two_domain_chain, lengths):
        seq = 'A' * 100
        assert map_pdb_to_ecod(
            hit_id='9XYZ_B',
            alignment=_alignment(seq, seq),
            ecod_pdbmap=two_domain_chain,
            ecod_lengths=lengths,
        ) == []


class TestLoadEcodPdbmap:
    def test_chain_with_several_domains_keeps_all(self, tmp_path):
        """The loader must accumulate domains per chain, not overwrite."""
        (tmp_path / 'ECOD_pdbmap').write_text(
            '000000001\t1abc\tA:1-50\n'
            '000000002\t1abc\tA:51-100\n'
            '000000003\t1abc\tB:1-80\n'
            '000000004\t2xyz\tA:1-60\n'
        )

        pdb_map = load_ecod_pdbmap(tmp_path)

        assert len(pdb_map['1ABC_A']) == 2
        assert [m[0] for m in pdb_map['1ABC_A']] == ['000000001', '000000002']
        assert len(pdb_map['1ABC_B']) == 1
        assert len(pdb_map['2XYZ_A']) == 1

    def test_multi_chain_domains_are_skipped(self, tmp_path):
        """A domain spanning two chains is not representable; it is dropped."""
        (tmp_path / 'ECOD_pdbmap').write_text(
            '000000001\t1abc\tA:1-50,B:1-50\n'
            '000000002\t1abc\tA:51-100\n'
        )

        pdb_map = load_ecod_pdbmap(tmp_path)

        assert list(pdb_map) == ['1ABC_A']
        assert [m[0] for m in pdb_map['1ABC_A']] == ['000000002']

    def test_segmented_single_chain_domain_keeps_all_residues(self, tmp_path):
        (tmp_path / 'ECOD_pdbmap').write_text('000000001\t1abc\tA:1-10,A:21-30\n')

        pdb_map = load_ecod_pdbmap(tmp_path)

        residues = pdb_map['1ABC_A'][0][2]
        assert residues == list(range(1, 11)) + list(range(21, 31))
