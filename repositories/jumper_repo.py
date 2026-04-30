import sqlite3
from typing import Optional
from config import STICKS, AIRCRAFT_CONFIG
from .base import BaseRepository


class JumperRepository(BaseRepository):
    """All DB operations for the jumpers table."""

    def positions(self, flight_id: int) -> dict:
        """Return {stick: {position: jumper_dict}} for the floor-plan view."""
        rows = self._conn.execute(
            'SELECT * FROM jumpers WHERE flight_id=?', (flight_id,)
        ).fetchall()
        pos: dict = {s: {} for s in STICKS}
        for r in rows:
            pos[r['stick']][r['position']] = dict(r)
        return pos

    def list_by_stick(self, flight_id: int, stick: str) -> list[sqlite3.Row]:
        return self._conn.execute(
            'SELECT * FROM jumpers WHERE flight_id=? AND stick=? ORDER BY position DESC',
            (flight_id, stick),
        ).fetchall()

    def get(self, flight_id: int, stick: str, pos: int) -> Optional[sqlite3.Row]:
        return self._conn.execute(
            'SELECT * FROM jumpers WHERE flight_id=? AND stick=? AND position=?',
            (flight_id, stick, pos),
        ).fetchone()

    def upsert(
        self,
        flight_id: int,
        stick: str,
        position: int,
        last_name: str,
        first_name: Optional[str] = None,
        rank: Optional[str] = None,
        service_number: Optional[str] = None,
        body_weight: Optional[float] = None,
        equipment_weight: Optional[float] = None,
        with_equipment: bool = True,
        is_jumpmaster: bool = False,
        personnel_id: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> sqlite3.Row:
        vals = (
            last_name, first_name, rank, service_number,
            body_weight, equipment_weight,
            int(with_equipment), int(is_jumpmaster),
            personnel_id, notes,
        )
        existing = self.get(flight_id, stick, position)
        if existing:
            self._conn.execute("""
                UPDATE jumpers
                SET last_name=?,first_name=?,rank=?,service_number=?,
                    body_weight=?,equipment_weight=?,with_equipment=?,
                    is_jumpmaster=?,personnel_id=?,notes=?
                WHERE id=?
            """, (*vals, existing['id']))
        else:
            self._conn.execute("""
                INSERT INTO jumpers
                  (flight_id,stick,position,last_name,first_name,rank,
                   service_number,body_weight,equipment_weight,
                   with_equipment,is_jumpmaster,personnel_id,notes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (flight_id, stick, position, *vals))
        self._conn.commit()
        return self.get(flight_id, stick, position)

    def delete(self, flight_id: int, stick: str, position: int) -> None:
        self._conn.execute(
            'DELETE FROM jumpers WHERE flight_id=? AND stick=? AND position=?',
            (flight_id, stick, position),
        )
        self._conn.commit()

    def validate_position(self, aircraft: str, position: int) -> bool:
        """True if position is within the aircraft's capacity."""
        max_pos = AIRCRAFT_CONFIG.get(aircraft, AIRCRAFT_CONFIG['A-400M'])['max_pos']
        return 1 <= position <= max_pos
