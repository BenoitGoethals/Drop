import sqlite3
from typing import Optional
from config import VALID_FLIGHT_STATUSES
from .base import BaseRepository


class FlightRepository(BaseRepository):
    """All DB operations for the flights table."""

    def list_all(self) -> list[sqlite3.Row]:
        return self._conn.execute("""
            SELECT f.*,
                   COUNT(j.id) AS jumper_count,
                   COALESCE(SUM(
                       COALESCE(j.body_weight,0) +
                       CASE WHEN j.with_equipment=1
                            THEN COALESCE(j.equipment_weight,0) ELSE 0 END
                   ), 0) AS total_weight
            FROM flights f
            LEFT JOIN jumpers j ON f.id = j.flight_id
            GROUP BY f.id
            ORDER BY f.created_at DESC
        """).fetchall()

    def get(self, fid: int) -> Optional[sqlite3.Row]:
        return self._conn.execute(
            'SELECT * FROM flights WHERE id=?', (fid,)
        ).fetchone()

    def create(
        self,
        mission_name: str,
        dtg: str,
        tot: str,
        aircraft: str = 'A-400M',
        unit: Optional[str] = None,
        dz_name: Optional[str] = None,
        altitude: Optional[int] = None,
        jump_type: str = 'DAG_TRAINING',
        notes: Optional[str] = None,
    ) -> int:
        cur = self._conn.execute("""
            INSERT INTO flights
              (mission_name,dtg,tot,aircraft,unit,dz_name,altitude,jump_type,notes)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (mission_name, dtg, tot, aircraft, unit, dz_name, altitude, jump_type, notes))
        self._conn.commit()
        return cur.lastrowid

    def update(
        self,
        fid: int,
        mission_name: str,
        dtg: str,
        tot: str,
        aircraft: str = 'A-400M',
        unit: Optional[str] = None,
        dz_name: Optional[str] = None,
        altitude: Optional[int] = None,
        jump_type: str = 'DAG_TRAINING',
        notes: Optional[str] = None,
    ) -> None:
        self._conn.execute("""
            UPDATE flights
            SET mission_name=?,dtg=?,tot=?,aircraft=?,unit=?,
                dz_name=?,altitude=?,jump_type=?,notes=?
            WHERE id=?
        """, (mission_name, dtg, tot, aircraft, unit, dz_name, altitude, jump_type, notes, fid))
        self._conn.commit()

    def delete(self, fid: int) -> None:
        self._conn.execute('DELETE FROM flights WHERE id=?', (fid,))
        self._conn.commit()

    def set_status(self, fid: int, status: str) -> None:
        if status not in VALID_FLIGHT_STATUSES:
            raise ValueError(f'Invalid flight status: {status!r}')
        self._conn.execute('UPDATE flights SET status=? WHERE id=?', (status, fid))
        self._conn.commit()

    def stats(self, fid: int) -> dict:
        row = self._conn.execute("""
            SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(
                       COALESCE(body_weight,0) +
                       CASE WHEN with_equipment=1
                            THEN COALESCE(equipment_weight,0) ELSE 0 END
                   ), 0) AS tw
            FROM jumpers WHERE flight_id=?
        """, (fid,)).fetchone()
        return {'count': row['cnt'], 'total_weight': row['tw']}
