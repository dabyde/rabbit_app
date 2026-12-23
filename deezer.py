"""Import songs from Deezer playlists: sound only, no video, no API key needed.

Usage:
    python deezer.py <Deezer playlist link or id> [more ...] [--genre rock]

Each song gets Deezer's 30-second preview (Deezer chooses which part of the song),
plus artist, title, genre and year from Deezer. Find playlists on deezer.com,
for example by searching "Années 80" or "Rap FR", and copy the link from the
address bar (https://www.deezer.com/fr/playlist/1234567).
"""
import argparse
import re
import time

import requests

import db

API = "https://api.deezer.com"

# Deezer genre names -> the app's genre names. Anything else is kept, lowercased.
GENRES = {
    "rap/hip hop": "rap", "rap français": "rap", "pop": "pop", "rock": "rock",
    "dance": "electro", "electro": "electro", "r&b": "r&b", "soul & funk": "funk",
    "alternative": "rock", "metal": "metal", "reggae": "reggae", "jazz": "jazz",
    "chanson française": "french pop", "variété française": "french pop",
    "films/jeux vidéo": "movies", "latino": "latin", "country": "country",
    "k-pop": "k-pop", "kids": "kids",
}


def get(path, **params):
    for _ in range(3):
        r = requests.get(f"{API}/{path}", params=params, timeout=20)
        data = r.json()
        if isinstance(data, dict) and data.get("error", {}).get("code") == 4:  # rate limit
            time.sleep(5)
            continue
        return data
    return {}


def playlist_id(ref):
    m = re.search(r"playlist/(\d+)", ref)
    return m.group(1) if m else ref.strip()


def playlist_tracks(pid):
    tracks, index = [], 0
    while True:
        data = get(f"playlist/{pid}/tracks", index=index, limit=100)
        tracks += data.get("data", [])
        if not data.get("next"):
            return tracks
        index += 100


_album_cache = {}


def album_info(album_id):
    """-> (genre, year). Year is left empty for compilations ('Best of 80s' etc.)."""
    if album_id not in _album_cache:
        a = get(f"album/{album_id}")
        names = [g["name"] for g in a.get("genres", {}).get("data", [])]
        genre = GENRES.get(names[0].lower(), names[0].lower()) if names else None
        date = a.get("release_date") or ""
        year = int(date[:4]) if date[:4].isdigit() and a.get("record_type") != "compile" else None
        _album_cache[album_id] = (genre, year)
        time.sleep(0.12)  # Deezer allows 50 requests every 5 seconds
    return _album_cache[album_id]


def preview_url(deezer_id):
    """Fresh preview link (Deezer's links expire, so the app asks for one each time)."""
    return get(f"track/{deezer_id}").get("preview") or None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs", nargs="+", help="Deezer playlist links or ids")
    ap.add_argument("--genre", help="genre to set on every song (overrides Deezer's)")
    a = ap.parse_args(argv)

    con = db.connect()
    added = skipped = 0
    for ref in a.refs:
        for t in playlist_tracks(playlist_id(ref)):
            artist, title = t["artist"]["name"], t.get("title_short") or t["title"]
            if not t.get("readable", True) or not t.get("preview"):
                print(f"  --  {artist} - {title}: no preview available")
                skipped += 1
                continue
            if db.has_song(con, artist, title):
                skipped += 1
                continue
            genre, year = album_info(t["album"]["id"])
            db.add_snippet(con, video_id=f"deezer:{t['id']}", source_title=t["album"]["title"], start_s=0,
                           end_s=30, artist=artist, title=title, year=year,
                           genre=a.genre or genre, tags=None, method="deezer-preview",
                           source="deezer", deezer_id=t["id"])
            added += 1
            print(f"  OK  {artist} - {title}  [{a.genre or genre}, {year or '?'}]")
    print(f"\nDone. {added} songs added, {skipped} skipped (already in library or no preview).")
    print("Songs from compilations have no year yet: run  python enrich.py  to fill them in.")


if __name__ == "__main__":
    main()
