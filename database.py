import aiosqlite
import time


class Database:
    def __init__(self, path: str):
        self.path = path

    async def init(self):
        async with aiosqlite.connect(self.path) as db:
            await db.executescript("""
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    balance INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    last_seen INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS ports (
                    port TEXT PRIMARY KEY,
                    expires_at INTEGER,
                    created_at INTEGER NOT NULL,
                    warned_at INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS user_ports (
                    user_id INTEGER NOT NULL,
                    port TEXT NOT NULL,
                    attached_at INTEGER NOT NULL,
                    PRIMARY KEY (user_id, port),
                    FOREIGN KEY(user_id) REFERENCES users(id),
                    FOREIGN KEY(port) REFERENCES ports(port) ON DELETE CASCADE
                );
            """)

            # مایگریشن امن برای دیتابیس قبلی
            async with db.execute("PRAGMA table_info(users)") as cur:
                cols = [r[1] for r in await cur.fetchall()]
            if "last_seen" not in cols:
                await db.execute("ALTER TABLE users ADD COLUMN last_seen INTEGER NOT NULL DEFAULT 0")

            async with db.execute("PRAGMA table_info(ports)") as cur:
                cols = [r[1] for r in await cur.fetchall()]
            if "warned_at" not in cols:
                await db.execute("ALTER TABLE ports ADD COLUMN warned_at INTEGER NOT NULL DEFAULT 0")

            await db.commit()

    # ----- users -----
    async def ensure_user(self, db, user_id):
        await db.execute(
            "INSERT OR IGNORE INTO users(id, balance, created_at, last_seen) VALUES (?, 0, ?, ?)",
            (user_id, int(time.time()), int(time.time())),
        )

    async def register_or_touch_user(self, user_id):
        now = int(time.time())
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO users(id, balance, created_at, last_seen) VALUES (?, 0, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen",
                (user_id, now, now),
            )
            await db.commit()

    async def get_user(self, user_id):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT id, balance, created_at, last_seen FROM users WHERE id=?", (user_id,)
            ) as cur:
                return await cur.fetchone()

    async def get_balance(self, user_id):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT balance FROM users WHERE id=?", (user_id,)) as cur:
                row = await cur.fetchone()
                return row[0] if row else None

    async def add_balance(self, user_id, amount):
        async with aiosqlite.connect(self.path) as db:
            await self.ensure_user(db, user_id)
            await db.execute("UPDATE users SET balance = balance + ? WHERE id=?", (amount, user_id))
            await db.commit()

    async def add_balance_all(self, amount):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE users SET balance = balance + ?", (amount,))
            await db.commit()

    # ----- ports -----
    async def _ensure_port(self, db, port):
        await db.execute(
            "INSERT OR IGNORE INTO ports(port, expires_at, created_at, warned_at) VALUES (?, NULL, ?, 0)",
            (port, int(time.time())),
        )

    async def get_port_info(self, port):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT port, expires_at, created_at, warned_at FROM ports WHERE port=?", (port,)
            ) as cur:
                row = await cur.fetchone()
                if not row:
                    return None
            async with db.execute("SELECT COUNT(*) FROM user_ports WHERE port=?", (port,)) as cur2:
                users = (await cur2.fetchone())[0]
            return {
                "port": row[0],
                "expires_at": row[1],
                "created_at": row[2],
                "warned_at": row[3],
                "users": users,
            }

    async def add_days(self, port, days):
        async with aiosqlite.connect(self.path) as db:
            await self._ensure_port(db, port)
            async with db.execute("SELECT expires_at FROM ports WHERE port=?", (port,)) as cur:
                row = await cur.fetchone()
            now = int(time.time())
            base = row[0] if row and row[0] and row[0] > now else now
            new_exp = base + days * 86400
            await db.execute(
                "UPDATE ports SET expires_at=?, warned_at=0 WHERE port=?", (new_exp, port)
            )
            await db.commit()
            return new_exp

    async def add_days_all_active(self, days):
        now = int(time.time())
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT port, expires_at FROM ports WHERE expires_at IS NOT NULL AND expires_at > ?",
                (now,),
            ) as cur:
                rows = await cur.fetchall()
            for port, exp in rows:
                await db.execute(
                    "UPDATE ports SET expires_at=?, warned_at=0 WHERE port=?",
                    (exp + days * 86400, port),
                )
            await db.commit()
            return len(rows)

    async def transfer_owner(self, port, user_id):
        async with aiosqlite.connect(self.path) as db:
            await self._ensure_port(db, port)
            await self.ensure_user(db, user_id)
            await db.execute("DELETE FROM user_ports WHERE port=?", (port,))
            await db.execute(
                "INSERT INTO user_ports(user_id, port, attached_at) VALUES (?, ?, ?)",
                (user_id, port, int(time.time())),
            )
            await db.commit()

    async def attach_port(self, user_id, port):
        async with aiosqlite.connect(self.path) as db:
            await self._ensure_port(db, port)
            await self.ensure_user(db, user_id)
            await db.execute(
                "INSERT OR IGNORE INTO user_ports(user_id, port, attached_at) VALUES (?, ?, ?)",
                (user_id, port, int(time.time())),
            )
            await db.commit()

    async def detach_port(self, user_id, port):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("DELETE FROM user_ports WHERE user_id=? AND port=?", (user_id, port))
            await db.commit()

    async def user_ports(self, user_id):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT p.port, p.expires_at FROM user_ports up JOIN ports p ON p.port=up.port "
                "WHERE up.user_id=? ORDER BY p.port",
                (user_id,),
            ) as cur:
                return await cur.fetchall()

    # ----- expiry warnings -----
    async def get_expiring_ports(self, window_seconds=3 * 86400):
        now = int(time.time())
        limit = now + window_seconds
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT port, expires_at FROM ports "
                "WHERE expires_at IS NOT NULL AND expires_at > ? AND expires_at <= ? "
                "AND warned_at = 0",
                (now, limit),
            ) as cur:
                return await cur.fetchall()

    async def get_port_users(self, port):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT user_id FROM user_ports WHERE port=?", (port,)
            ) as cur:
                return [r[0] for r in await cur.fetchall()]

    async def mark_port_warned(self, port, ts=None):
        ts = ts or int(time.time())
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE ports SET warned_at=? WHERE port=?", (ts, port))
            await db.commit()

    # ----- stats & web -----
    async def get_stats(self):
        now = int(time.time())
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT COUNT(*) FROM users") as cur:
                users = (await cur.fetchone())[0]
            async with db.execute("SELECT COUNT(*) FROM ports") as cur:
                ports = (await cur.fetchone())[0]
            async with db.execute("SELECT COUNT(*) FROM user_ports") as cur:
                links = (await cur.fetchone())[0]
            async with db.execute(
                "SELECT COUNT(*) FROM ports WHERE expires_at IS NOT NULL AND expires_at > ?", (now,)
            ) as cur:
                active_ports = (await cur.fetchone())[0]
            async with db.execute("SELECT COALESCE(SUM(balance), 0) FROM users") as cur:
                total_balance = (await cur.fetchone())[0]
        return {
            "users": users,
            "ports": ports,
            "active_ports": active_ports,
            "links": links,
            "total_balance": total_balance,
        }

    async def get_all_users(self):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT id, balance, created_at, last_seen FROM users ORDER BY created_at DESC"
            ) as cur:
                return await cur.fetchall()

    async def get_all_ports(self):
        now = int(time.time())
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT p.port, p.expires_at, p.created_at, p.warned_at, "
                "(SELECT COUNT(*) FROM user_ports up WHERE up.port = p.port) "
                "FROM ports p ORDER BY p.port"
            ) as cur:
                rows = await cur.fetchall()
        result = []
        for port, exp, created, warned, ucount in rows:
            result.append({
                "port": port,
                "expires_at": exp,
                "created_at": created,
                "warned_at": warned,
                "users": ucount,
                "active": bool(exp and exp > now),
            })
        return result

    async def get_all_links(self):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT user_id, port, attached_at FROM user_ports ORDER BY attached_at DESC"
            ) as cur:
                return await cur.fetchall()
