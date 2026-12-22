"""SQLite storage for the snippet library.

A snippet is NOT an audio file. It is a pointer into a YouTube video:
video_id + start/end seconds, plus the metadata used to build sessions.
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "library.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS snippets (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id     TEXT    NOT NULL,
    source_title TEXT,              -- title of the blind test video it came from
    start_s      INTEGER NOT NULL,  -- where the song starts in the video
    end_s        INTEGER NOT NULL,  -- where it ends (usually the next song's start)
    artist       TEXT,
    title        TEXT,
    year         INTEGER,
    genre        TEXT,
    tags         TEXT,              -- free text, comma separated (e.g. "french, movie")
    method       TEXT,              -- how the snippet time was found (see README)
    source       TEXT DEFAULT 'youtube',  -- 'youtube' or 'deezer'
    deezer_id    INTEGER,           -- Deezer track id (sound-only previews)
    UNIQUE(video_id, start_s)
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    # Add columns that older library files don't have yet
    cols = {r[1] for r in con.execute("PRAGMA table_info(snippets)")}
    if "source" not in cols:
        con.execute("ALTER TABLE snippets ADD COLUMN source TEXT DEFAULT 'youtube'")
    if "deezer_id" not in cols:
        con.execute("ALTER TABLE snippets ADD COLUMN deezer_id INTEGER")
    return con


def has_song(con, artist, title) -> bool:
    return con.execute("SELECT 1 FROM snippets WHERE lower(artist) = lower(?) "
                       "AND lower(title) = lower(?)", (artist, title)).fetchone() is not None


def add_snippet(con, **s) -> bool:
    """Insert a snippet. Returns False if it was already in the library."""
    cur = con.execute(
        """INSERT OR IGNORE INTO snippets
           (video_id, source_title, start_s, end_s, artist, title, year, genre, tags, method,
            source, deezer_id)
           VALUES (:video_id, :source_title, :start_s, :end_s, :artist, :title,
                   :year, :genre, :tags, :method, :source, :deezer_id)""",
        {k: s.get(k) for k in
         ("video_id", "source_title", "start_s", "end_s", "artist", "title",
          "year", "genre", "tags", "method", "deezer_id")} | {"source": s.get("source", "youtube")},
    )
    con.commit()
    return cur.rowcount == 1