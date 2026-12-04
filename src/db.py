import sqlite3


class Database:
    def __init__(self, path: str = "data.db"):
        self.conn = sqlite3.connect(path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS allocations (
                user_id INTEGER PRIMARY KEY,
                role_id INTEGER NOT NULL
            )
            """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS vc_time (
                user_id INTEGER PRIMARY KEY,
                seconds INTEGER NOT NULL DEFAULT 0
            )
            """)
        self.conn.commit()

    def get_allocations(self) -> dict[int, int]:
        rows = self.conn.execute("SELECT user_id, role_id FROM allocations")
        return dict(rows.fetchall())

    def add_allocation(self, user_id: int, role_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO allocations (user_id, role_id) VALUES (?, ?)",
                (user_id, role_id),
            )

    def add_vc_times(self, deltas: dict[int, int]) -> None:
        """Add seconds to many users in a single transaction."""
        if not deltas:
            return
        with self.conn:
            self.conn.executemany(
                """
                INSERT INTO vc_time (user_id, seconds) VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET seconds = seconds + excluded.seconds
                """,
                list(deltas.items()),
            )

    def get_vc_time(self, user_id: int) -> int:
        row = self.conn.execute(
            "SELECT seconds FROM vc_time WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row[0] if row else 0

    def get_user_faction(self, user_id: int) -> int | None:
        row = self.conn.execute(
            "SELECT role_id FROM allocations WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row[0] if row else None

    def get_faction_totals(self) -> list[tuple[int, int, int]]:
        """Returns [(role_id, total_seconds, member_count)] sorted by time desc.

        Faction is resolved at query time from `allocations`, so factions with
        zero VC time still show up.
        """
        rows = self.conn.execute("""
            SELECT a.role_id,
                   COALESCE(SUM(v.seconds), 0) AS total,
                   COUNT(*) AS members
            FROM allocations a
            LEFT JOIN vc_time v ON v.user_id = a.user_id
            GROUP BY a.role_id
            ORDER BY total DESC
            """)
        return rows.fetchall()

    def get_top_users(self, limit: int = 10) -> list[tuple[int, int]]:
        rows = self.conn.execute(
            "SELECT user_id, seconds FROM vc_time ORDER BY seconds DESC LIMIT ?",
            (limit,),
        )
        return rows.fetchall()

    def close(self) -> None:
        self.conn.close()
