"""Unit tests for configurable DOMASS probability cutoffs (dpam/utils/domass_cutoffs.py)."""

import pytest

from dpam.steps.step17_get_confident import run_step17
from dpam.utils.domass_cutoffs import DomassCutoffs, load_domass_cutoffs

HEADER = "Domain\tRange\tTgroup\tECOD_ref\tDPAM_prob\n"


def write_predictions(work, prefix, rows):
    (work / f"{prefix}.step16_predictions").write_text(
        HEADER + ''.join(f"{d}\t{r}\t{t}\t{e}\t{p}\n" for d, r, t, e, p in rows))


def confident(work, prefix):
    out = work / f"{prefix}.step17_confident_predictions"
    if not out.exists():
        return []
    return [line.split('\t') for line in out.read_text().splitlines() if not line.startswith('#')]


class TestLoad:
    def test_defaults_are_v1(self, tmp_path):
        assert load_domass_cutoffs(tmp_path) == DomassCutoffs(0.6, 0.05, 0.85)
        assert load_domass_cutoffs(None) == DomassCutoffs()

    def test_file_sets_values(self, tmp_path):
        (tmp_path / 'domass_cutoffs').write_text(
            "# calibrated for fold4\nmin_prob 0.44   # step 17\n\nfull_prob\t0.71\n")
        c = load_domass_cutoffs(tmp_path)
        assert (c.min_prob, c.tgroup_window, c.full_prob) == (0.44, 0.05, 0.71)

    def test_overrides_beat_file_and_none_is_ignored(self, tmp_path):
        (tmp_path / 'domass_cutoffs').write_text("min_prob 0.44\n")
        c = load_domass_cutoffs(tmp_path, min_prob=0.5, full_prob=None)
        assert (c.min_prob, c.full_prob) == (0.5, 0.85)

    @pytest.mark.parametrize('text', ['min_prb 0.5\n', 'min_prob\n', 'min_prob x\n', 'min_prob 1.5\n'])
    def test_bad_file_is_an_error(self, tmp_path, text):
        (tmp_path / 'domass_cutoffs').write_text(text)
        with pytest.raises(ValueError):
            load_domass_cutoffs(tmp_path)

    def test_unknown_override_is_an_error(self):
        with pytest.raises(TypeError):
            load_domass_cutoffs(None, min_probability=0.5)


class TestStep17:
    ROWS = [
        ('dom1', '10-50', '1.1.1', 'e001', 0.95),
        ('dom1', '10-50', '1.1.2', 'e002', 0.92),   # within 0.05 of best, other T-group
        ('dom2', '60-100', '2.2.2', 'e003', 0.45),  # below 0.6, above 0.4
    ]

    def test_default_cutoff_drops_low_domain(self, tmp_path):
        write_predictions(tmp_path, 'P', self.ROWS)
        assert run_step17('P', tmp_path)
        rows = confident(tmp_path, 'P')
        assert {r[0] for r in rows} == {'dom1'}
        assert {r[5] for r in rows} == {'ok'}  # two T-groups, same H-group

    def test_file_cutoff_keeps_low_domain(self, tmp_path):
        data = tmp_path / 'data'
        data.mkdir()
        (data / 'domass_cutoffs').write_text("min_prob 0.4\n")
        write_predictions(tmp_path, 'P', self.ROWS)
        assert run_step17('P', tmp_path, data_dir=data)
        assert {r[0] for r in confident(tmp_path, 'P')} == {'dom1', 'dom2'}

    def test_window_override_changes_quality(self, tmp_path):
        write_predictions(tmp_path, 'P', self.ROWS)
        assert run_step17('P', tmp_path, tgroup_window=0.01)
        rows = {(r[0], r[2]): r[5] for r in confident(tmp_path, 'P')}
        assert rows[('dom1', '1.1.1')] == 'good'
