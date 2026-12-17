"""Private disk-backed JSONL snapshots for the native runner.

The open SQLite temporary database owns both the captured bytes and the
unique input-ID index. Replacing a source pathname cannot change a later
worker's inputs. Readers receive independent dictionaries, never live rows.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
import hashlib
import json
from pathlib import Path
import sqlite3
import weakref

from .canonical import JSONValue, dump_bytes, parse_canonical_line
from .errors import ValidationError
from .records import require_sha256


Record = dict[str, JSONValue]


class IndexedRecords(Sequence[Record]):
    def __init__(self, lines: Iterable[bytes], *, source: str):
        # An empty filename creates a private temporary file with automatic
        # cleanup. Keep the page cache bounded even on very large runs.
        db = self._db = sqlite3.connect("")
        weakref.finalize(self, db.close)
        db.execute("PRAGMA cache_size = -2048")
        db.execute("CREATE TABLE rows (id TEXT UNIQUE NOT NULL, data BLOB NOT NULL)")
        digest = hashlib.sha256()
        self.byte_length = self._count = 0
        for number, line in enumerate(lines, 1):
            location = f"{source}:{number}"
            record = parse_canonical_line(line, location=location)
            key = require_sha256(record.get("input_id"), f"{location}.input_id")
            try:
                db.execute("INSERT INTO rows VALUES (?, ?)", (key, line))
            except sqlite3.IntegrityError as exc:
                raise ValidationError(f"{location}: duplicate input_id {key}") from exc
            digest.update(line)
            self.byte_length += len(line)
            self._count += 1
        db.commit()
        db.execute("PRAGMA query_only = ON")
        self.sha256 = digest.hexdigest()

    @classmethod
    def read(cls, path: Path) -> IndexedRecords:
        try:
            with path.open("rb") as stream:
                return cls(stream, source=str(path))
        except OSError as exc:
            raise ValidationError(f"cannot read {path}: {exc}") from exc

    @classmethod
    def capture(cls, records: Iterable[Record]) -> IndexedRecords:
        return cls((dump_bytes(row, newline=True) for row in records), source="snapshot")

    def __len__(self) -> int:
        return self._count

    def __iter__(self) -> Iterator[Record]:
        for (raw,) in self._db.execute("SELECT data FROM rows ORDER BY rowid"):
            yield json.loads(raw)  # Already authenticated canonical JSON.

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(len(self))))
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        return json.loads(self._db.execute(
            "SELECT data FROM rows WHERE rowid = ?", (index + 1,)
        ).fetchone()[0])

    @property
    def by_id(self) -> Mapping[str, Record]:
        return _ByID(self)


class _ByID(Mapping[str, Record]):
    def __init__(self, rows: IndexedRecords):
        self.rows = rows

    def __len__(self):
        return len(self.rows)

    def __iter__(self):
        for (key,) in self.rows._db.execute("SELECT id FROM rows ORDER BY rowid"):
            yield key

    def __getitem__(self, key):
        row = self.rows._db.execute("SELECT data FROM rows WHERE id = ?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return json.loads(row[0])
