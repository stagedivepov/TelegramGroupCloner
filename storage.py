import sqlite3
import secrets
from pathlib import Path

class Checkpoint:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS topics (src INTEGER, dst INTEGER, original INTEGER, target INTEGER,
          PRIMARY KEY(src,dst,original));
        CREATE TABLE IF NOT EXISTS messages (src INTEGER, dst INTEGER, original INTEGER,
          target INTEGER, random_id INTEGER NOT NULL, PRIMARY KEY(src,dst,original));
        """)
    def topic(self, src, dst, original):
        row = self.db.execute("SELECT target FROM topics WHERE src=? AND dst=? AND original=?",
                              (src,dst,original)).fetchone()
        return row[0] if row else None
    def set_topic(self, src, dst, original, target):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO topics VALUES (?,?,?,?)",(src,dst,original,target))
    def reserve(self, src, dst, original):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,NULL,?)",
                            (src,dst,original,secrets.randbits(63) or 1))
        return self.db.execute("SELECT target,random_id FROM messages WHERE src=? AND dst=? AND original=?",
                               (src,dst,original)).fetchone()
    def complete(self, src, dst, original, target):
        with self.db:
            self.db.execute("UPDATE messages SET target=? WHERE src=? AND dst=? AND original=?",
                            (target,src,dst,original))
    def mapped(self, src, dst, original):
        row = self.db.execute("SELECT target FROM messages WHERE src=? AND dst=? AND original=?",
                              (src,dst,original)).fetchone()
        return row[0] if row else None
    def has_pair(self, src, dst):
        return bool(self.db.execute("SELECT 1 FROM messages WHERE src=? AND dst=? LIMIT 1",(src,dst)).fetchone())
    def close(self):
        self.db.close()
