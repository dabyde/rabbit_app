"""Blind test web app server.

Run:  uvicorn app:app --host 0.0.0.0 --port 8000
Then open http://<your-computer-ip>:8000 on your iPhone in Safari.
"""
import random
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
import deezer

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="J'aime mon Lapin")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def decade_of(row) -> Optional[str]:
    """'80s', '00s'... from the year, else from a decade tag set by the importer."""
    if row["year"]:
        return f"{(row['year'] // 10 % 10)}0s"
    for t in (row["tags"] or "").split(","):
        t = t.strip()
        if len(t) == 3 and t.endswith("0s") and t[0].isdigit():
            return t
    return None


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/facets")
def facets():
    con = db.connect()
    rows = con.execute("SELECT * FROM snippets").fetchall()
    genres, decades = {}, {}
    for r in rows:
        if r["genre"]:
            genres[r["genre"]] = genres.get(r["genre"], 0) + 1
        d = decade_of(r)
        if d:
            decades[d] = decades.get(d, 0) + 1
    # Sort decades chronologically (60s..90s, then 00s..20s)
    order = lambda d: int(d[0]) + (10 if int(d[0]) >= 5 else 20)
    return {
        "total": len(rows),
        "total_seconds": sum(r["end_s"] - r["start_s"] for r in rows),
        "genres": sorted(genres.items(), key=lambda kv: -kv[1]),
        "decades": sorted(decades.items(), key=lambda kv: order(kv[0])),
    }


class SessionRequest(BaseModel):
    minutes: float = 10
    genres: list[str] = []      # empty = any
    decades: list[str] = []     # empty = any, e.g. ["80s", "90s"]
    clip_seconds: Optional[int] = None  # cut each song to this length (None = full snippet)


@app.post("/api/session")
def build_session(req: SessionRequest):
    con = db.connect()
    rows = con.execute("SELECT * FROM snippets").fetchall()
    pool = [r for r in rows
            if (not req.genres or r["genre"] in req.genres)
            and (not req.decades or decade_of(r) in req.decades)]
    random.shuffle(pool)

    target = req.minutes * 60
    queue, total, seen = [], 0, set()
    for r in pool:
        key = ((r["artist"] or "").lower(), (r["title"] or "").lower())
        if r["title"] and key in seen:      # same song from two different videos
            continue
        seen.add(key)
        length = r["end_s"] - r["start_s"]
        if req.clip_seconds:
            length = min(length, req.clip_seconds)
        queue.append({**dict(r), "end_s": r["start_s"] + length,
                      "decade": decade_of(r)})
        total += length
        if total >= target:
            break
    return {"queue": queue, "seconds": total, "matching": len(pool),
            "short": total < target}

@app.get("/api/preview/{deezer_id}")
def preview(deezer_id: int):
    """A fresh link to the Deezer 30 s preview (sound only)."""
    url = deezer.preview_url(deezer_id)
    if not url:
        raise HTTPException(404, "No preview for this song")
    return {"url": url}


@app.get("/api/snippets")
def list_snippets(q: str = "", limit: int = 200):
    con = db.connect()
    like = f"%{q}%"
    rows = con.execute(
        """SELECT * FROM snippets
           WHERE artist LIKE ? OR title LIKE ? OR genre LIKE ? OR source_title LIKE ?
           ORDER BY id DESC LIMIT ?""", (like, like, like, like, limit)).fetchall()
    return [dict(r) for r in rows]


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
