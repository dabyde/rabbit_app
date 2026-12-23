"""Write docs/library.json from library.db, for the online version.

Run it after importing or editing songs, then commit and push in PyCharm.
GitHub Pages updates the online app about a minute later.
"""
import json
from pathlib import Path

import db
from app import all_songs

out = Path(__file__).parent / "docs" / "library.json"
songs = all_songs(db.connect())
out.write_text(json.dumps(songs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"Wrote {len(songs)} songs to {out}")
print("Now commit and push (PyCharm: Git > Commit, tick 'docs/library.json', Commit and Push).")
