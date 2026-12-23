"""Local server, for YOU on your PC: try the app and edit songs in the Library tab.

Run start.bat (or: python -m uvicorn app:app --port 8000 --reload), then open
http://localhost:8000. The online version on GitHub Pages doesn't need this:
it reads docs/library.json, which export.py writes.
"""
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db

SITE = Path(__file__).parent / "docs"
app = FastAPI(title="Blind Test (local)")


def all_songs(con):
    cols = ("id, video_id, source_title, start_s, end_s, artist, title, year, genre, "
            "tags, source, deezer_id")
    return [dict(r) for r in con.execute(f"SELECT {cols} FROM snippets ORDER BY id")]


@app.get("/library.json")
def library():
    """The live library, straight from library.db (so edits show up at once)."""
    return all_songs(db.connect())


@app.get("/api/ping")
def ping():
    """Lets the page know it can show the edit buttons."""
    return {"ok": True}


class SnippetPatch(BaseModel):
    artist: Optional[str] = None
    title: Optional[str] = None
    year: Optional[int] = None
    genre: Optional[str] = None
    tags: Optional[str] = None
    start_s: Optional[int] = None
    end_s: Optional[int] = None


@app.patch("/api/snippets/{sid}")
def update_snippet(sid: int, patch: SnippetPatch):
    con = db.connect()
    fields = patch.model_dump(exclude_unset=True)
    if not fields:
        return {"ok": True}
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    cur = con.execute(f"UPDATE snippets SET {sets} WHERE id = :id", {**fields, "id": sid})
    con.commit()
    if cur.rowcount == 0:
        raise HTTPException(404)
    return {"ok": True}


@app.delete("/api/snippets/{sid}")
def delete_snippet(sid: int):
    con = db.connect()
    con.execute("DELETE FROM snippets WHERE id = ?", (sid,))
    con.commit()
    return {"ok": True}


# The app page itself (docs/index.html, icons...). Must come last.
app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
