"""Pure SAP-qualification business logic — no Flask, no DB dependencies."""
from collections import defaultdict
from config import SAP_TOTAL_MIN, SAP_EQUIP_MIN, SAP_NIGHT_MIN


class SapService:
    """
    Computes SAP (Special Airborne Parachutist) qualification.

    Criteria per calendar year:
      - ≥ total_min jumps executed
      - ≥ equip_min jumps with equipment
      - ≥ night_min night jumps
    If met in year N → qualified SAP for year N+1.
    """

    def __init__(
        self,
        total_min: int = SAP_TOTAL_MIN,
        equip_min: int = SAP_EQUIP_MIN,
        night_min: int = SAP_NIGHT_MIN,
    ) -> None:
        self.total_min = total_min
        self.equip_min = equip_min
        self.night_min = night_min

    # ── DTG / jump-type helpers ───────────────────────────────────────────────

    @staticmethod
    def dtg_year(dtg: str | None) -> int | None:
        """Extract 4-digit year from DDHHMMZMONYY military DTG (e.g. '291400ZAPR26' → 2026)."""
        try:
            return 2000 + int(str(dtg)[-2:])
        except (ValueError, TypeError, IndexError):
            return None

    @staticmethod
    def is_night_jump(jump_type: str | None) -> bool:
        return bool(jump_type and 'NACHT' in jump_type)

    # ── Core computation ──────────────────────────────────────────────────────

    def compute(self, jumps: list[dict]) -> dict:
        """
        Given a list of jump dicts (keys: 'with_equipment', 'jump_type'),
        return a qualification summary dict.
        """
        total = len(jumps)
        with_equip = sum(1 for j in jumps if j.get('with_equipment'))
        night = sum(1 for j in jumps if self.is_night_jump(j.get('jump_type')))
        qualified = (
            total >= self.total_min
            and with_equip >= self.equip_min
            and night >= self.night_min
        )
        return dict(
            total=total,
            with_equip=with_equip,
            night=night,
            qualified=qualified,
        )

    def group_by_year(self, jumps: list[dict]) -> dict[int, list[dict]]:
        """Partition jumps into {year: [jump, …]} using DTG year extraction."""
        by_year: dict[int, list] = defaultdict(list)
        for j in jumps:
            yr = self.dtg_year(j.get('dtg'))
            if yr is not None:
                by_year[yr].append(j)
        return dict(by_year)

    def year_stats(self, jumps: list[dict]) -> dict[int, dict]:
        """Return {year: sap_result} for every year found in jumps."""
        by_year = self.group_by_year(jumps)
        return {yr: self.compute(yr_jumps) for yr, yr_jumps in by_year.items()}
