"""Keeps a history of add_songs uploads, so an upload can be redirected or undone later."""
from datetime import datetime


def ensure_tables(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS uploads (
        id     INTEGER PRIMARY KEY AUTOINCREMENT,
        at     TEXT,     -- date and time of the upload
        genre  TEXT       -- genre chosen for it
    );
    CREATE TABLE IF NOT EXISTS upload_songs (
        upload_id  INTEGER,
        snippet_id INTEGER,
        old_genre  TEXT    -- NULL = the song was added by this upload,
                           -- otherwise its genre before the upload moved it
    );
    """)


def start(con, genre):
    ensure_tables(con)
    cur = con.execute("INSERT INTO uploads (at, genre) VALUES (?, ?)",
                      (datetime.now().strftime("%Y-%m-%d %H:%M"), genre))
    return cur.lastrowid


def record(con, upload_id, snippet_id, old_genre=None):
    con.execute("INSERT INTO upload_songs (upload_id, snippet_id, old_genre) VALUES (?, ?, ?)",
                (upload_id, snippet_id, old_genre))


def recent(con, n=10):
    """-> [(upload_id, at, genre, number_of_songs)] newest first."""
    ensure_tables(con)
    return con.execute("""
        SELECT u.id, u.at, u.genre, COUNT(s.snippet_id)
        FROM uploads u JOIN upload_songs s ON s.upload_id = u.id
        GROUP BY u.id ORDER BY u.id DESC LIMIT ?""", (n,)).fetchall()


def songs_of(con, upload_id):
    """-> [(snippet_id, old_genre, artist, title)] still in the library."""
    return con.execute("""
        SELECT s.snippet_id, s.old_genre, x.artist, x.title
        FROM upload_songs s JOIN snippets x ON x.id = s.snippet_id
        WHERE s.upload_id = ? ORDER BY s.snippet_id""", (upload_id,)).fetchall()
