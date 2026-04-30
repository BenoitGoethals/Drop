import sqlite3
from typing import Optional
from .base import BaseRepository


class PersonnelRepository(BaseRepository):
    """All DB operations for the personnel table (and joined SAP stats)."""

    def list_with_sap_stats(self, year: int, q: str = '') -> list[sqlite3.Row]:
        """List all personnel with current-year jump counters for SAP display."""
        sql = """
            SELECT p.*,
                (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
                 WHERE j.personnel_id=p.id AND f.status='executed'
                ) AS total_jumps,
                (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
                 WHERE j.personnel_id=p.id AND f.status='executed'
                   AND (2000+CAST(SUBSTR(f.dtg,11,2) AS INTEGER))=?
                ) AS jumps_cy,
                (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
                 WHERE j.personnel_id=p.id AND f.status='executed'
                   AND j.with_equipment=1
                   AND (2000+CAST(SUBSTR(f.dtg,11,2) AS INTEGER))=?
                ) AS equip_cy,
                (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
                 WHERE j.personnel_id=p.id AND f.status='executed'
                   AND f.jump_type LIKE 'NACHT%'
                   AND (2000+CAST(SUBSTR(f.dtg,11,2) AS INTEGER))=?
                ) AS night_cy
            FROM personnel p
        """
        args: list = [year, year, year]
        if q:
            sql += """
                WHERE p.service_number LIKE ?
                   OR p.last_name     LIKE ?
                   OR p.first_name    LIKE ?
            """
            args += [f'%{q}%', f'%{q}%', f'%{q}%']
        sql += ' ORDER BY p.last_name, p.first_name'
        return self._conn.execute(sql, args).fetchall()

    def get(self, pid: int) -> Optional[sqlite3.Row]:
        return self._conn.execute(
            'SELECT * FROM personnel WHERE id=?', (pid,)
        ).fetchone()

    def create(
        self,
        service_number: str,
        last_name: str,
        first_name: Optional[str] = None,
        rank: Optional[str] = None,
        unit: Optional[str] = None,
        body_weight: Optional[float] = None,
        equip_weight: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> int:
        cur = self._conn.execute("""
            INSERT INTO personnel
              (service_number,last_name,first_name,rank,unit,
               body_weight,equip_weight,notes)
            VALUES (?,?,?,?,?,?,?,?)
        """, (service_number, last_name, first_name, rank, unit,
               body_weight, equip_weight, notes))
        self._conn.commit()
        return cur.lastrowid

    def update(
        self,
        pid: int,
        service_number: str,
        last_name: str,
        first_name: Optional[str] = None,
        rank: Optional[str] = None,
        unit: Optional[str] = None,
        body_weight: Optional[float] = None,
        equip_weight: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> None:
        self._conn.execute("""
            UPDATE personnel
            SET service_number=?,last_name=?,first_name=?,rank=?,unit=?,
                body_weight=?,equip_weight=?,notes=?
            WHERE id=?
        """, (service_number, last_name, first_name, rank, unit,
               body_weight, equip_weight, notes, pid))
        self._conn.commit()

    def delete(self, pid: int) -> None:
        self._conn.execute('DELETE FROM personnel WHERE id=?', (pid,))
        self._conn.commit()

    def search(self, q: str, limit: int = 10) -> list[sqlite3.Row]:
        return self._conn.execute("""
            SELECT id, service_number, rank, last_name, first_name,
                   unit, body_weight, equip_weight
            FROM personnel
            WHERE service_number LIKE ? OR last_name LIKE ? OR first_name LIKE ?
            ORDER BY last_name
            LIMIT ?
        """, (f'{q}%', f'%{q}%', f'%{q}%', limit)).fetchall()

    def get_executed_jumps(self, pid: int) -> list[sqlite3.Row]:
        """All executed jumps for a person, newest first."""
        return self._conn.execute("""
            SELECT j.*,
                   f.mission_name,
                   f.dtg,
                   f.jump_type  AS flight_jump_type,
                   f.aircraft,
                   f.dz_name,
                   f.id         AS flight_id
            FROM jumpers j
            JOIN flights f ON f.id = j.flight_id
            WHERE j.personnel_id = ? AND f.status = 'executed'
            ORDER BY f.dtg DESC
        """, (pid,)).fetchall()
