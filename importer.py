"""Import blind test videos from YouTube into the snippet library.

Usage:
    python importer.py <video or playlist URL/id> [more ...] [--genre rap] [--year 1995] [--dry-run]

It reads each video's description through the YouTube Data API and looks for
timestamp lines such as:
    0:15 Daft Punk - One More Time
    12. Queen – Bohemian Rhapsody (3:42)
Each line becomes one snippet: start = that timestamp, end = the next one.

Needs the env variable YOUTUBE_API_KEY (see README.md).
"""
import argparse
import os
import re
import sys
from urllib.parse import parse_qs, urlparse

import requests

import db

API = "https://www.googleapis.com/youtube/v3"

TS_RE = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\d:])")
SEP_RE = re.compile(r"\s+[-–—|]\s+|\s+by\s+", re.I)

# Words in a video title that hint at the genre of the whole video.
GENRE_HINTS = {
    "rap": "rap", "hip hop": "rap", "hip-hop": "rap",
    "rock": "rock", "metal": "metal", "pop": "pop", "k-pop": "k-pop", "kpop": "k-pop",
    "r&b": "r&b", "rnb": "r&b", "disco": "disco", "funk": "funk",
    "electro": "electro", "edm": "electro", "techno": "electro", "house": "electro",
    "jazz": "jazz", "reggae": "reggae", "country": "country", "latino": "latin",
    "disney": "disney", "anime": "anime", "manga": "anime",
    "film": "movies", "movie": "movies", "cinéma": "movies", "cinema": "movies",
    "série": "tv", "series": "tv", "génériques": "tv", "generique": "tv",
    "jeux vidéo": "video games", "video game": "video games",
    "variété": "french pop", "chanson française": "french pop",
}
DECADE_RE = re.compile(
    r"ann[ée]es\s*(?:19|20)?([0-9])0\b|\b(?:19|20)?([0-9])0\s*'?s\b", re.I)


def api_get(path, **params):
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        sys.exit("Set YOUTUBE_API_KEY first (see README.md).")
    r = requests.get(f"{API}/{path}", params={**params, "key": key}, timeout=20)
    if r.status_code != 200:
        sys.exit(f"YouTube API error {r.status_code}: {r.text[:300]}")
    return r.json()


def parse_ref(ref):
    """Return ('video', id) or ('playlist', id) from a URL or bare id."""
    u = urlparse(ref)
    q = parse_qs(u.query)
    if "list" in q and "v" not in q:
        return "playlist", q["list"][0]
    if "v" in q:
        return "video", q["v"][0]
    if u.netloc.endswith("youtu.be"):
        return "video", u.path.strip("/")
    if "/shorts/" in u.path or "/live/" in u.path:
        return "video", u.path.rstrip("/").split("/")[-1]
    if ref.startswith(("PL", "UU", "OL")) and len(ref) > 15:
        return "playlist", ref
    return "video", ref


def playlist_video_ids(playlist_id):
    ids, token = [], None
    while True:
        data = api_get("playlistItems", part="contentDetails", playlistId=playlist_id,
                       maxResults=50, **({"pageToken": token} if token else {}))
        ids += [it["contentDetails"]["videoId"] for it in data.get("items", [])]
        token = data.get("nextPageToken")
        if not token:
            return ids


def fetch_videos(ids):
    out = []
    for i in range(0, len(ids), 50):
        data = api_get("videos", part="snippet,contentDetails", id=",".join(ids[i:i + 50]))
        out += data.get("items", [])
    return out


def iso_duration(s):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return None
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def split_label(label):
    """'Artist - Title' -> (artist, title). Falls back to (None, label)."""
    parts = SEP_RE.split(label, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return None, label.strip() or None


def parse_description(text):
    """Find timestamped song lines. Returns [(seconds, artist, title)] in order."""
    rows = []
    for line in (text or "").splitlines():
        m = TS_RE.search(line)
        if not m:
            continue
        h, mi, se = m.groups()
        secs = int(h or 0) * 3600 + int(mi) * 60 + int(se)
        label = (line[:m.start()] + " " + line[m.end():])
        label = re.sub(r"[\(\[]\s*[\)\]]", " ", label)              # "( )" left by the timestamp
        label = re.sub(r"^[\s\d.)#\-–—:|•*]+", "", label)       # list numbering / bullets
        label = re.sub(r"[\s()\[\]\-–—:|]+$", "", label).strip()
        if not label or re.fullmatch(r"(intro|start|début|fin|end|outro|answers?|réponses?)",
                                     label, re.I):
            continue
        artist, title = split_label(label)
        rows.append((secs, artist, title))
    rows.sort(key=lambda r: r[0])
    # Drop duplicates where the same second appears twice
    dedup = []
    for r in rows:
        if not dedup or r[0] != dedup[-1][0]:
            dedup.append(r)
    return dedup


def guess_genre(video_title):
    t = video_title.lower()
    for word, genre in GENRE_HINTS.items():
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", t):
            return genre
    return None


def guess_decade(video_title):
    m = DECADE_RE.search(video_title)
    if not m:
        return None
    d = int(m.group(1) or m.group(2))
    return f"{d}0s"


def snippets_for_video(v, genre=None, year=None):
    title = v["snippet"]["title"]
    duration = iso_duration(v.get("contentDetails", {}).get("duration"))
    rows = parse_description(v["snippet"].get("description", ""))
    g = genre or guess_genre(title)
    decade = guess_decade(title)
    out = []
    for i, (start, artist, song) in enumerate(rows):
        if i + 1 < len(rows):
            end = rows[i + 1][0]
        else:
            end = min(start + 45, duration) if duration else start + 45
        if end - start < 5:
            continue
        out.append(dict(video_id=v["id"], source_title=title, start_s=start, end_s=end,
                        artist=artist, title=song, year=year, genre=g,
                        tags=decade, method="blindtest-video"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs", nargs="+", help="video/playlist URLs or ids")
    ap.add_argument("--genre", help="force this genre on every imported snippet")
    ap.add_argument("--year", type=int, help="force this year on every imported snippet")
    ap.add_argument("--dry-run", action="store_true", help="print, don't save")
    a = ap.parse_args(argv)

    ids = []
    for ref in a.refs:
        kind, rid = parse_ref(ref)
        ids += playlist_video_ids(rid) if kind == "playlist" else [rid]

    con = None if a.dry_run else db.connect()
    total_new = 0
    for v in fetch_videos(ids):
        snips = snippets_for_video(v, a.genre, a.year)
        new = 0
        for s in snips:
            if a.dry_run:
                print(f"  {s['start_s']:>5}s-{s['end_s']:>5}s  {s['artist']} - {s['title']}"
                      f"  [{s['genre']}, {s['tags']}]")
            elif db.add_snippet(con, **s):
                new += 1
        total_new += new
        note = "" if snips else "  (no timestamps found in the description, skipped)"
        print(f"{v['snippet']['title']}: {len(snips)} snippets, {new} new{note}")
    if not a.dry_run:
        print(f"Done. {total_new} new snippets added.")


if __name__ == "__main__":
    main()
