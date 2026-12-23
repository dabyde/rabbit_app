"""Build the library from ordinary song playlists, fully automatically.

Usage:
    python songs.py <playlist URL> [more ...] [--genre rock] [--lead 10] [--dry-run]

For each song video in the playlists:
  1. read artist, title, length (and release year for "Artist - Topic" videos)
     from the YouTube Data API: about 2 quota units per 50 songs;
  2. get time-synced lyrics from LRCLIB, matched to the video's exact length;
  3. find the first chorus in the lyrics (see chorus.py);
  4. save a snippet from (chorus - lead) to chorus, default the 10 s before it.

Best source: YouTube Music "Topic" uploads (channel "Artist - Topic"). Their audio is
exactly the album track, so lyric timings line up to the second. Official music
videos often have a longer intro; those are only kept when the lengths match.
"""
import argparse
import re
import time

import chorus
import db
from importer import api_get, iso_duration, parse_ref, playlist_video_ids

JUNK = re.compile(
    r"\s*[\(\[][^)\]]*(official|video|audio|lyric|clip|hd|hq|4k|remaster|visualizer|live|"
    r"version|explicit|vid[ée]o|officiel)[^)\]]*[\)\]]", re.I)


def fetch_videos(ids):
    out = []
    for i in range(0, len(ids), 50):
        data = api_get("videos", part="snippet,contentDetails,status", id=",".join(ids[i:i + 50]))
        out += data.get("items", [])
    return out


def artist_title(v):
    """Work out (artist, title) from a video. Returns (None, None) if unsure."""
    sn = v["snippet"]
    channel, title = sn.get("channelTitle", ""), sn["title"]
    if channel.endswith(" - Topic"):
        return channel[:-len(" - Topic")], JUNK.sub("", title).strip()
    clean = JUNK.sub("", title)
    clean = re.sub(r"\s+(ft\.?|feat\.?)\s.*$", "", clean, flags=re.I).strip()
    parts = re.split(r"\s+[-–—]\s+", clean, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip(' "')
    # "Title" uploaded on the artist's own channel (e.g. "Queen Official" / "QueenVEVO")
    artist = re.sub(r"(VEVO|\s*Official|\s*-\s*Topic)$", "", channel, flags=re.I).strip()
    return (artist or None), (clean or None)


def release_year(v):
    m = re.search(r"Released on:\s*(\d{4})", v["snippet"].get("description", ""))
    return int(m.group(1)) if m else None


def process(v, lead, genre):
    """-> (snippet dict or None, reason string)."""
    if not v.get("status", {}).get("embeddable", True):
        return None, "video can't be embedded"
    artist, title = artist_title(v)
    if not artist or not title:
        return None, "couldn't read artist/title"
    duration = iso_duration(v["contentDetails"].get("duration"))
    lrc, lrc_dur = chorus.get_synced_lyrics(artist, title, duration)
    if not lrc:
        return None, "no synced lyrics (instrumental or unknown)"
    if duration and lrc_dur and abs(duration - lrc_dur) > 3:
        return None, f"video is {duration - lrc_dur:+.0f}s off the album track (intro/outro)"
    t, method = chorus.find_chorus(chorus.parse_lrc(lrc), title)
    if t is None:
        return None, "no repeating chorus found in lyrics"
    t = int(round(t))
    start = max(0, t - lead)
    return dict(video_id=v["id"], source_title=v["snippet"]["title"], start_s=start, end_s=t,
                artist=artist, title=title, year=release_year(v), genre=genre, tags=None,
                method=f"lyrics-{method}"), method


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs", nargs="+", help="playlist (or video) URLs or ids")
    ap.add_argument("--genre", help="genre to set on every song from these playlists")
    ap.add_argument("--lead", type=int, default=10, help="seconds before the chorus (default 10)")
    ap.add_argument("--dry-run", action="store_true", help="print results, don't save")
    a = ap.parse_args(argv)

    ids = []
    for ref in a.refs:
        kind, rid = parse_ref(ref)
        ids += playlist_video_ids(rid) if kind == "playlist" else [rid]
    print(f"{len(ids)} videos to check")

    con = db.connect()
    stats = {}
    for v in fetch_videos(ids):
        artist, title = artist_title(v)
        if artist and title and db.has_song(con, artist, title):
            stats["already in library"] = stats.get("already in library", 0) + 1
            continue
        snip, why = process(v, a.lead, a.genre)
        stats[why] = stats.get(why, 0) + 1
        if snip:
            print(f"  OK  {snip['start_s']:>4}s  {artist} - {title}  ({why})")
            if not a.dry_run:
                db.add_snippet(con, **snip)
        else:
            print(f"  --  {v['snippet']['title']}: {why}")
        time.sleep(0.2)  # be gentle with LRCLIB

    print("\nSummary:")
    for k, n in sorted(stats.items(), key=lambda kv: -kv[1]):
        print(f"  {n:>5}  {k}")


if __name__ == "__main__":
    main()
