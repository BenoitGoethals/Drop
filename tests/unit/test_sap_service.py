"""Unit tests for SapService — pure Python, no DB, no Flask."""
import pytest
from services.sap_service import SapService


@pytest.fixture
def sap():
    return SapService()


# ── dtg_year ──────────────────────────────────────────────────────────────────

class TestDtgYear:
    def test_standard_dtg(self, sap):
        assert sap.dtg_year('291400ZAPR26') == 2026

    def test_year_25(self, sap):
        assert sap.dtg_year('011200ZJAN25') == 2025

    def test_year_00(self, sap):
        assert sap.dtg_year('010000ZJAN00') == 2000

    def test_none_returns_none(self, sap):
        assert sap.dtg_year(None) is None

    def test_empty_string_returns_none(self, sap):
        assert sap.dtg_year('') is None

    def test_single_char_returns_none(self, sap):
        assert sap.dtg_year('X') is None

    def test_non_numeric_suffix_returns_none(self, sap):
        assert sap.dtg_year('291400ZAPRXX') is None


# ── is_night_jump ─────────────────────────────────────────────────────────────

class TestIsNightJump:
    @pytest.mark.parametrize('jtype', ['NACHT_TRAINING', 'NACHT_GEVECHT'])
    def test_night_types_return_true(self, sap, jtype):
        assert sap.is_night_jump(jtype) is True

    @pytest.mark.parametrize('jtype', ['DAG_TRAINING', 'DAG_GEVECHT', 'HALO', 'HAHO'])
    def test_day_types_return_false(self, sap, jtype):
        assert sap.is_night_jump(jtype) is False

    def test_none_returns_false(self, sap):
        assert sap.is_night_jump(None) is False

    def test_empty_string_returns_false(self, sap):
        assert sap.is_night_jump('') is False


# ── compute ───────────────────────────────────────────────────────────────────

class TestCompute:
    def _make_jumps(self, total, equip, night):
        """Build a minimal jump list with the given totals."""
        jumps = []
        for i in range(total):
            with_eq = 1 if i < equip else 0
            jtype = 'NACHT_TRAINING' if i < night else 'DAG_TRAINING'
            jumps.append({'with_equipment': with_eq, 'jump_type': jtype})
        return jumps

    def test_empty_list_not_qualified(self, sap):
        result = sap.compute([])
        assert result['qualified'] is False
        assert result['total'] == 0
        assert result['with_equip'] == 0
        assert result['night'] == 0

    def test_exactly_minimum_is_qualified(self, sap):
        # 4 total, 2 equip, 1 night
        jumps = self._make_jumps(4, 2, 1)
        result = sap.compute(jumps)
        assert result['qualified'] is True
        assert result['total'] == 4
        assert result['with_equip'] == 2
        assert result['night'] == 1

    def test_more_than_minimum_is_qualified(self, sap):
        jumps = self._make_jumps(8, 5, 3)
        assert sap.compute(jumps)['qualified'] is True

    def test_three_total_not_qualified(self, sap):
        jumps = self._make_jumps(3, 2, 1)
        assert sap.compute(jumps)['qualified'] is False

    def test_missing_equipment_jumps_not_qualified(self, sap):
        jumps = self._make_jumps(4, 1, 1)  # only 1 equip, need 2
        assert sap.compute(jumps)['qualified'] is False

    def test_missing_night_jump_not_qualified(self, sap):
        jumps = self._make_jumps(4, 2, 0)  # no night
        assert sap.compute(jumps)['qualified'] is False

    def test_counts_are_accurate(self, sap):
        jumps = [
            {'with_equipment': 1, 'jump_type': 'NACHT_TRAINING'},
            {'with_equipment': 1, 'jump_type': 'DAG_TRAINING'},
            {'with_equipment': 0, 'jump_type': 'NACHT_GEVECHT'},
            {'with_equipment': 0, 'jump_type': 'DAG_GEVECHT'},
            {'with_equipment': 0, 'jump_type': 'HALO'},
        ]
        r = sap.compute(jumps)
        assert r['total'] == 5
        assert r['with_equip'] == 2
        assert r['night'] == 2

    def test_custom_thresholds(self):
        strict = SapService(total_min=6, equip_min=3, night_min=2)
        # Meets default criteria but not strict ones
        jumps = [
            {'with_equipment': 1, 'jump_type': 'NACHT_TRAINING'},
            {'with_equipment': 1, 'jump_type': 'DAG_TRAINING'},
            {'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
        ]
        assert SapService().compute(jumps)['qualified'] is True
        assert strict.compute(jumps)['qualified'] is False

    def test_with_equipment_falsy_not_counted(self, sap):
        jumps = [
            {'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'with_equipment': 0, 'jump_type': 'NACHT_TRAINING'},
            {'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
        ]
        r = sap.compute(jumps)
        assert r['with_equip'] == 0
        assert r['qualified'] is False

    def test_jump_with_missing_keys_handled(self, sap):
        # jump dicts without 'with_equipment' or 'jump_type'
        jumps = [{}, {}, {}, {}]
        r = sap.compute(jumps)
        assert r['total'] == 4
        assert r['with_equip'] == 0
        assert r['night'] == 0
        assert r['qualified'] is False


# ── group_by_year ─────────────────────────────────────────────────────────────

class TestGroupByYear:
    def test_groups_correctly(self, sap):
        jumps = [
            {'dtg': '291400ZAPR26', 'with_equipment': 1, 'jump_type': 'DAG_TRAINING'},
            {'dtg': '011200ZJAN26', 'with_equipment': 0, 'jump_type': 'NACHT_TRAINING'},
            {'dtg': '150800ZJUN25', 'with_equipment': 1, 'jump_type': 'DAG_GEVECHT'},
        ]
        by_year = sap.group_by_year(jumps)
        assert set(by_year.keys()) == {2026, 2025}
        assert len(by_year[2026]) == 2
        assert len(by_year[2025]) == 1

    def test_invalid_dtg_excluded(self, sap):
        jumps = [
            {'dtg': None, 'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'dtg': 'BAD', 'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'dtg': '291400ZAPR26', 'with_equipment': 1, 'jump_type': 'DAG_TRAINING'},
        ]
        by_year = sap.group_by_year(jumps)
        assert list(by_year.keys()) == [2026]
        assert len(by_year[2026]) == 1

    def test_empty_input(self, sap):
        assert sap.group_by_year([]) == {}


# ── year_stats ────────────────────────────────────────────────────────────────

class TestYearStats:
    def test_returns_per_year_results(self, sap):
        jumps = [
            {'dtg': '011200ZJAN26', 'with_equipment': 1, 'jump_type': 'NACHT_TRAINING'},
            {'dtg': '011200ZJAN26', 'with_equipment': 1, 'jump_type': 'DAG_TRAINING'},
            {'dtg': '011200ZJAN26', 'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'dtg': '011200ZJAN26', 'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
            {'dtg': '150800ZJUN25', 'with_equipment': 0, 'jump_type': 'DAG_TRAINING'},
        ]
        stats = sap.year_stats(jumps)
        assert stats[2026]['qualified'] is True
        assert stats[2025]['qualified'] is False
        assert stats[2025]['total'] == 1
