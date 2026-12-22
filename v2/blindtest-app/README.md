# Blind Test app

A personal blind test app for your iPhone. It runs as a small Python server on your
computer, and you add its page to your iPhone's Home Screen so it opens like an app.
No App Store, no Mac.

The library never stores audio. Each song is a pointer into a YouTube video
(video id + start/end seconds) plus artist, title, year and genre, and the app plays
it through YouTube's own embedded player. That keeps it within YouTube's rules.

## Keeping it blind

YouTube's rules don't let an app cover or hide its player, so during a round the
video is visible and usually shows the song title. Play it like a quizmaster: keep
the screen facing you (or the phone face down) and send the sound to a Bluetooth or
AirPlay speaker. Snippets imported from blind test videos don't have this problem,
since those videos hide the answer themselves.

## 1. Install (Windows, once)

1. Install Python 3.11+ from python.org (tick "Add Python to PATH").
2. Open a terminal in this folder and run:

   ```
   pip install -r requirements.txt
   ```

## 2. Get a YouTube API key (free, once)

1. Go to https://console.cloud.google.com/ and create a project.
2. "APIs & Services" > "Library" > enable **YouTube Data API v3**.
3. "APIs & Services" > "Credentials" > "Create credentials" > "API key". Copy it.
4. In the terminal (all commands in this README are typed in a terminal opened in this
   folder, not in a Python file). In **cmd**: `set YOUTUBE_API_KEY=paste-your-key-here`.
   In **PowerShell**:

   ```
   $env:YOUTUBE_API_KEY = "paste-your-key-here"
   ```

   (Set it permanently with `setx YOUTUBE_API_KEY "paste-your-key-here"` and reopen the terminal.)

The free quota is 10,000 units a day. Importing costs about 2 units per 50 songs,
so thousands of songs a day is fine.

## 3. Fill the library

### Main way: song playlists (fully automatic, snippet = 10 s before the first chorus)

```
python songs.py "https://www.youtube.com/playlist?list=..." --genre rock --dry-run
python songs.py "https://www.youtube.com/playlist?list=..." --genre rock
```

Use `--dry-run` first to see what it finds. Change `--lead 10` for a longer or shorter run-up.

How it works: it reads each video's artist, title and length, downloads the song's
time-synced lyrics from LRCLIB (free lyrics database), finds the first block of lyrics
that repeats (the chorus), and saves the 10 seconds before it.

Tips:
- **Best playlists are YouTube Music ones with "Artist - Topic" uploads.** Their audio
  is the exact album track, so the lyric times line up to the second, and they include
  the release year.
- Music videos with a long intro are skipped automatically when their length doesn't
  match the album track.
- Instrumental songs and songs with no synced lyrics are skipped. The summary at
  the end says how many and why.

### Second way: existing blind test videos

```
python importer.py "https://www.youtube.com/watch?v=..." --dry-run
```

Works only when the video's description lists timestamps (e.g. `0:15 Artist - Title`).
The snippet is whatever the video creator picked, not necessarily the pre-chorus.

### Fill in missing years / genres

```
python enrich.py
```

Looks up songs with no year on MusicBrainz (about 1 song per second).

You can fix any song by hand in the app's **Library** tab.

## 4. Run it and put it on your iPhone

```
uvicorn app:app --host 0.0.0.0 --port 8000
```

1. Find your computer's local IP (`ipconfig` > "IPv4 Address", e.g. 192.168.1.20).
2. On the iPhone (same Wi-Fi), open **Safari** at `http://192.168.1.20:8000`.
3. Share button > **Add to Home Screen**.

If the iPhone can't connect, allow Python through the Windows firewall when asked
(Private networks).

## Files

| File | What it does |
|---|---|
| `app.py` | Web server: builds sessions from your filters, library editing |
| `static/index.html` | The app screen on the iPhone |
| `songs.py` | Imports song playlists, finds the pre-chorus snippet |
| `chorus.py` | Chorus detection from synced lyrics |
| `importer.py` | Imports timestamped blind test videos |
| `enrich.py` | Fills in year/genre from MusicBrainz |
| `db.py` | The library (`library.db`, SQLite) |
