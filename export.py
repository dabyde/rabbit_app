"""Write docs/library.json from library.db, for the online version.

Run it after importing or editing songs, then commit and push in Fork.
(add_songs.py runs it for you.)
"""
import json
from pathlib import Path

import db
from app import all_songs

OUT = Path(__file__).parent / "docs" / "library.json"


def write_library():
    songs = all_songs(db.connect())
    OUT.write_text(json.dumps(songs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(songs)


if __name__ == "__main__":
    n = write_library()
    print(f"Wrote {n} songs to {OUT}")
    print("Now Commit and Push in Fork.")
