"""Find where the first chorus starts, from time-synced lyrics (no audio needed).

Synced lyrics come from LRCLIB (https://lrclib.net), a free, keyless lyrics database.
The idea: the chorus is the block of lines that repeats. We find the earliest
repeating block, preferring one that contains the song title, and take the
timestamp of its first line.
"""
import re
import unicodedata

import requests

LRCLIB = "https://lrclib.net/api"
HEADERS = {"User-Agent": "PersonalBlindTestLibrary/0.1 (personal project)"}
LRC_LINE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)")


def norm(text):
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\(.*?\)", "", t)                 # backing vocals "(oh oh)"
    t = t.replace("'", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def parse_lrc(lrc):
    """-> [(seconds, normalized_text)] with empty lines removed."""
    out = []
    for line in (lrc or "").splitlines():
        m = LRC_LINE.match(line.strip())
        if m:
            text = norm(m.group(3))
            if text:
                out.append((int(m.group(1)) * 60 + float(m.group(2)), text))
    return out


def _similar(a, b):
    """Lines match if equal, or if they share most of their words (ad-lib tolerant)."""
    if a == b:
        return True
    wa, wb = set(a.split()), set(b.split())
    return len(wa & wb) / max(len(wa | wb), 1) >= 0.75


def find_chorus(lines, song_title=""):
    """Return (seconds, method) for the first chorus, or (None, None).

    method is 'title' (repeating block that contains the song title: most reliable),
    'repeat3' (block heard 3+ times) or 'repeat2' (block heard twice).
    """
    texts = [t for _, t in lines]
    n = len(texts)
    title_words = set(norm(re.sub(r"\(.*?\)|\[.*?\]| - .*", "", song_title)).split()) - {
        "the", "a", "le", "la", "les", "de", "of"}
    best = {}  # method -> earliest start index

    for i in range(n):
        for L in (4, 3, 2):
            if i + L > n:
                continue
            block = texts[i:i + L]
            repeats = 1
            j = i + L
            while j + L <= n:
                if all(_similar(block[k], texts[j + k]) for k in range(L)):
                    repeats += 1
                    j += L
                else:
                    j += 1
            if repeats < 2:
                continue
            words = set(" ".join(block).split())
            if title_words and title_words <= words:
                best.setdefault("title", i)
            if repeats >= 3:
                best.setdefault("repeat3", i)
            best.setdefault("repeat2", i)
            break  # longest block found for this start; no need to try shorter
    for method in ("title", "repeat3", "repeat2"):
        if method in best:
            return lines[best[method]][0], method
    return None, None


def get_synced_lyrics(artist, title, duration=None):
    """Fetch synced lyrics. Returns (lrc_text, lrclib_duration) or (None, None)."""
    params = {"artist_name": artist, "track_name": title}
    if duration:
        params["duration"] = int(duration)   # LRCLIB matches within ±2 s
    try:
        r = requests.get(f"{LRCLIB}/get", params=params, headers=HEADERS, timeout=20)
        if r.status_code == 200 and r.json().get("syncedLyrics"):
            d = r.json()
            return d["syncedLyrics"], d.get("duration")
        # Fallback: search, then keep the closest duration
        r = requests.get(f"{LRCLIB}/search", params={"artist_name": artist, "track_name": title},
                         headers=HEADERS, timeout=20)
        if r.status_code != 200:
            return None, None
        hits = [h for h in r.json() if h.get("syncedLyrics")]
        if duration:
            hits.sort(key=lambda h: abs((h.get("duration") or 0) - duration))
        if hits:
            return hits[0]["syncedLyrics"], hits[0].get("duration")
    except requests.RequestException:
        pass
    return None, None
