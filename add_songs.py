"""Add songs from Deezer and choose their genre yourself.

Double-click add_songs.bat (or run: python add_songs.py).
It asks for:
  1. one or more Deezer links: a playlist, an album or a single song
  2. the genre: pick an existing one, or type a new name to create it
     (for example "christmas music": it then appears next to "rock" in the app)
Then it imports the songs and updates docs/library.json, ready to Commit and Push.
"""
import re
import sys

import requests

import db
import deezer
from export import write_library
import uploads_log


def resolve(link):
    """-> ('playlist'|'album'|'track', id) or None."""
    link = link.strip().strip('"')
    if link.startswith("http") and not re.search(r"/(playlist|album|track)/\d+", link):
        try:  # short share links (link.deezer.com/...)
            link = requests.get(link, timeout=20, allow_redirects=True).url
        except requests.RequestException:
            return None
    m = re.search(r"/(playlist|album|track)/(\d+)", link)
    return (m.group(1), m.group(2)) if m else None


def tracks_for(kind, did):
    if kind == "playlist":
        return deezer.playlist_tracks(did)
    if kind == "album":
        a = deezer.get(f"album/{did}")
        if "error" in a:
            print(f"  Deezer said: {a['error'].get('message')}")
            return []
        album = {"id": a["id"], "title": a.get("title", "")}
        return [{**t, "album": album} for t in a.get("tracks", {}).get("data", [])]
    t = deezer.get(f"track/{did}")
    if "error" in t:
        print(f"  Deezer said: {t['error'].get('message')}")
        return []
    return [t]


def ask_genre(con):
    genres = [r[0] for r in con.execute(
        "SELECT genre, COUNT(*) n FROM snippets WHERE genre IS NOT NULL "
        "GROUP BY genre ORDER BY n DESC")]
    print("\nWhich genre should these songs go in?")
    for i, g in enumerate(genres, 1):
        print(f"  {i:>2}. {g}")
    while True:
        ans = input("Type a number, or a NEW genre name to create it: ").strip()
        if ans.isdigit() and 1 <= int(ans) <= len(genres):
            return genres[int(ans) - 1]
        if ans and not ans.isdigit():
            return ans.lower()
        print("  Please type one of the numbers above, or a name.")


def main():
    con = db.connect()
    print("Paste Deezer links (playlist, album or song), one per line.")
    print("Press Enter on an empty line when you're done.")
    links = []
    while True:
        line = input("> ").strip()
        if not line:
            break
        links.append(line)
    if not links:
        print("No links, nothing to do.")
        return

    tracks = []
    for link in links:
        r = resolve(link)
        if not r:
            print(f"  Not a Deezer playlist, album or song link: {link}")
            continue
        found = tracks_for(*r)
        print(f"  {r[0]} {r[1]}: {len(found)} songs")
        tracks += found
    if not tracks:
        print("No songs found.")
        return

    genre = ask_genre(con)

    existing = [t for t in tracks if db.has_song(con, t["artist"]["name"], t.get("title_short") or t["title"])]
    move = False
    if existing:
        ans = input(f"\n{len(existing)} of these songs are already in the library. "
                    f"Move them to '{genre}' too? (y/n): ").strip().lower()
        move = ans.startswith(("y", "o"))

    upload = uploads_log.start(con, genre)  # remembered, so manage_genres can fix or cancel it
    added = moved = skipped = 0
    for t in tracks:
        artist, title = t["artist"]["name"], t.get("title_short") or t["title"]
        if db.has_song(con, artist, title):
            if move:
                for r in con.execute("SELECT id, genre FROM snippets WHERE lower(artist) = lower(?) "
                                     "AND lower(title) = lower(?) AND genre IS NOT ?",
                                     (artist, title, genre)).fetchall():
                    uploads_log.record(con, upload, r["id"], r["genre"] or "")
                con.execute("UPDATE snippets SET genre = ? WHERE lower(artist) = lower(?) "
                            "AND lower(title) = lower(?)", (genre, artist, title))
                moved += 1
            continue
        if not t.get("readable", True) or not t.get("preview"):
            print(f"  --  {artist} - {title}: no preview on Deezer, skipped")
            skipped += 1
            continue
        _, year = deezer.album_info(t["album"]["id"])
        db.add_snippet(con, video_id=f"deezer:{t['id']}", source_title=t["album"]["title"],
                       start_s=0, end_s=30, artist=artist, title=title, year=year, genre=genre,
                       tags=None, method="deezer-preview", source="deezer", deezer_id=t["id"])
        row = con.execute("SELECT id FROM snippets WHERE video_id = ?", (f"deezer:{t['id']}",)).fetchone()
        if row:
            uploads_log.record(con, upload, row["id"])
        added += 1
        print(f"  OK  {artist} - {title}")
    con.commit()

    n = write_library()
    print(f"\nDone: {added} added, {moved} moved to '{genre}', {skipped} skipped.")
    print(f"docs/library.json updated ({n} songs). Now Commit and Push in Fork.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
