"""Fill in missing year (and genre) for snippets using MusicBrainz (free, no key).

Usage:
    python enrich.py            # only snippets with no year
    python enrich.py --limit 50

MusicBrainz allows about 1 request per second, so this is slow on purpose.
Results are best guesses: check them in the app's Library tab.
"""
import argparse
import time

import requests

import db

MB = "https://musicbrainz.org/ws/2/recording/"
# MusicBrainz asks for an identifying User-Agent. Put your own contact here if you like.
HEADERS = {"User-Agent": "PersonalBlindTestLibrary/0.1 (personal project)"}

# MusicBrainz tags we map to the app's genre names.
TAG_TO_GENRE = {
    "hip hop": "rap", "rap": "rap", "french hip hop": "rap",
    "rock": "rock", "hard rock": "rock", "alternative rock": "rock", "punk": "rock",
    "metal": "metal", "heavy metal": "metal",
    "pop": "pop", "synth-pop": "pop", "dance-pop": "pop", "chanson": "french pop",
    "variété française": "french pop", "k-pop": "k-pop",
    "rnb": "r&b", "r&b": "r&b", "contemporary r&b": "r&b", "soul": "r&b",
    "disco": "disco", "funk": "funk", "electronic": "electro", "house": "electro",
    "techno": "electro", "dance": "electro", "jazz": "jazz", "reggae": "reggae",
    "country": "country", "soundtrack": "movies", "latin": "latin",
}


def lookup(artist, title):
    q = f'recording:"{title}"' + (f' AND artist:"{artist}"' if artist else "")
    r = requests.get(MB, params={"query": q, "fmt": "json", "limit": 5},
                     headers=HEADERS, timeout=20)
    if r.status_code != 200:
        return None, None
    recs = [x for x in r.json().get("recordings", []) if x.get("score", 0) >= 85]
    years = [int(x["first-release-date"][:4]) for x in recs
             if x.get("first-release-date", "")[:4].isdigit()]
    year = min(years) if years else None
    genre = None
    for rec in recs:
        for tag in sorted(rec.get("tags", []), key=lambda t: -t.get("count", 0)):
            if tag["name"].lower() in TAG_TO_GENRE:
                genre = TAG_TO_GENRE[tag["name"].lower()]
                break
        if genre:
            break
    return year, genre


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1000)
    a = ap.parse_args()
    con = db.connect()
    rows = con.execute("SELECT * FROM snippets WHERE year IS NULL AND title IS NOT NULL "
                       "LIMIT ?", (a.limit,)).fetchall()
    for row in rows:
        year, genre = lookup(row["artist"], row["title"])
        con.execute("UPDATE snippets SET year = COALESCE(year, ?), genre = COALESCE(genre, ?) "
                    "WHERE id = ?", (year, genre, row["id"]))
        con.commit()
        print(f"{row['artist']} - {row['title']}: year={year} genre={genre}")
        time.sleep(1.1)


if __name__ == "__main__":
    main()
