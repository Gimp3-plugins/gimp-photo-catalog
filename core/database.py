import sqlite3
from pathlib import Path


def init_db(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT UNIQUE NOT NULL,
            filename TEXT NOT NULL,
            date_taken TEXT,
            week INTEGER,
            year INTEGER,
            lat REAL,
            lon REAL,
            thumbnail_blob BLOB,
            rotation INTEGER DEFAULT 0
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_year_week ON photos(year, week)")
    columns = {r[1] for r in conn.execute("PRAGMA table_info(photos)")}
    additions = {
        "rotation": "INTEGER DEFAULT 0",
        "size": "INTEGER",
        "mtime_ns": "INTEGER",
        "sha256": "TEXT",
        "camera": "TEXT DEFAULT ''",
        "format": "TEXT DEFAULT ''",
        "rating": "INTEGER DEFAULT 0",
        "favorite": "INTEGER DEFAULT 0",
        "tags": "TEXT DEFAULT ''",
    }
    if (
        set(additions) - columns
        and str(db_path) != ":memory:"
        and conn.execute("SELECT count(*) FROM photos").fetchone()[0]
    ):
        backup_path = Path(str(db_path) + ".before-v2.bak")
        if not backup_path.exists():
            snapshot = sqlite3.connect(backup_path)
            try:
                conn.backup(snapshot)
            finally:
                snapshot.close()
    for name, definition in additions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE photos ADD COLUMN {name} {definition}")
    if conn.execute("PRAGMA user_version").fetchone()[0] < 2:
        conn.execute("UPDATE photos SET mtime_ns=NULL")
        conn.execute("PRAGMA user_version=2")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_hash ON photos(sha256)")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.commit()
    return conn


def upsert_photo(conn, photo_dict, commit=True):
    conn.execute(
        """
        INSERT INTO photos (path, filename, date_taken, week, year, lat, lon, thumbnail_blob)
        VALUES (:path, :filename, :date_taken, :week, :year, :lat, :lon, :thumbnail_blob)
        ON CONFLICT(path) DO UPDATE SET
            filename=excluded.filename,
            date_taken=excluded.date_taken,
            week=excluded.week,
            year=excluded.year,
            lat=excluded.lat,
            lon=excluded.lon,
            thumbnail_blob=excluded.thumbnail_blob
    """,
        photo_dict,
    )
    columns = {r[1] for r in conn.execute("PRAGMA table_info(photos)")}
    extra = [
        k for k in ("size", "mtime_ns", "sha256", "camera", "format") if k in columns and k in photo_dict
    ]
    if extra:
        conn.execute(
            "UPDATE photos SET " + ", ".join(k + "=?" for k in extra) + " WHERE path=?",
            [photo_dict[k] for k in extra] + [photo_dict["path"]],
        )
    if commit:
        conn.commit()


def get_photos_by_week(conn, year, week):
    cursor = conn.execute(
        "SELECT * FROM photos WHERE year=? AND week=? ORDER BY date_taken, filename", (year, week)
    )
    return [dict(row) for row in cursor.fetchall()]


def get_all_weeks(conn):
    cursor = conn.execute(
        "SELECT DISTINCT year, week FROM photos WHERE year IS NOT NULL AND week IS NOT NULL ORDER BY year, week"
    )
    return [(row["year"], row["week"]) for row in cursor.fetchall()]


def get_photo_by_path(conn, path):
    cursor = conn.execute("SELECT * FROM photos WHERE path=?", (str(path),))
    row = cursor.fetchone()
    return dict(row) if row else None


def delete_photo(conn, path):
    conn.execute("DELETE FROM photos WHERE path=?", (str(path),))
    conn.commit()


def delete_photos_by_week(conn, year, week):
    conn.execute("DELETE FROM photos WHERE year=? AND week=?", (year, week))
    conn.commit()


def delete_photos_by_year(conn, year):
    conn.execute("DELETE FROM photos WHERE year=?", (year,))
    conn.commit()


def get_photos_by_year(conn, year):
    cursor = conn.execute("SELECT * FROM photos WHERE year=? ORDER BY date_taken, filename", (year,))
    return [dict(row) for row in cursor.fetchall()]


def update_rotation(conn, path, rotation):
    conn.execute("UPDATE photos SET rotation=? WHERE path=?", (int(rotation) % 360, str(path)))
    conn.commit()


def find_duplicate_filenames(conn, filenames):
    """Zwraca listę (filename, existing_path) dla plików już w katalogu."""
    duplicates = []
    for name in filenames:
        row = conn.execute("SELECT path FROM photos WHERE filename=?", (name,)).fetchone()
        if row:
            duplicates.append((name, row["path"]))
    return duplicates


def search_photos(
    conn, text="", date_from="", date_to="", extension="", camera="", gps=False, favorite=False, min_rating=0
):
    clauses, args = [], []
    if text:
        clauses.append("(filename LIKE ? OR tags LIKE ?)")
        args += ["%" + text + "%"] * 2
    for field, op, value in [
        ("date_taken", ">=", date_from),
        ("date_taken", "<=", date_to + " 23:59:59" if date_to else ""),
        ("format", "=", extension),
        ("camera", "LIKE", "%" + camera + "%" if camera else ""),
    ]:
        if value:
            clauses.append(field + " " + op + " ?")
            args.append(value)
    if gps:
        clauses.append("lat IS NOT NULL AND lon IS NOT NULL")
    if favorite:
        clauses.append("favorite=1")
    if min_rating:
        clauses.append("rating>=?")
        args.append(min_rating)
    sql = (
        "SELECT * FROM photos"
        + (" WHERE " + " AND ".join(clauses) if clauses else "")
        + " ORDER BY date_taken, filename"
    )
    return [dict(r) for r in conn.execute(sql, args)]


def set_labels(conn, path, rating, favorite, tags):
    if not 0 <= rating <= 5:
        raise ValueError("Ocena 0–5")
    conn.execute(
        "UPDATE photos SET rating=?,favorite=?,tags=? WHERE path=?", (rating, int(favorite), tags, str(path))
    )
    conn.commit()
