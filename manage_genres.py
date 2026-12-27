"""Manage genres: move all the songs of a genre into another one, delete a genre,
or fix an upload (send it to another genre, or cancel it).

Double-click manage_genres.bat (or run: python manage_genres.py).
When you're done, it updates docs/library.json. Then Commit and Push in Fork.
"""
import sys

import db
from export import write_library
import uploads_log


def genres(con):
    return con.execute("SELECT COALESCE(genre, '(no genre)'), COUNT(*) FROM snippets "
                       "GROUP BY genre ORDER BY COUNT(*) DESC").fetchall()


def pick(con, prompt, allow_new=False):
    gs = genres(con)
    for i, (g, n) in enumerate(gs, 1):
        print(f"  {i:>2}. {g}  ({n} songs)")
    extra = ", or type a NEW name" if allow_new else ""
    while True:
        ans = input(f"{prompt} (number{extra}, Enter = cancel): ").strip()
        if not ans:
            return None
        if ans.isdigit() and 1 <= int(ans) <= len(gs):
            g = gs[int(ans) - 1][0]
            return None if g == "(no genre)" and not allow_new else g
        if allow_new and not ans.isdigit():
            return ans.lower()
        print("  Please type one of the numbers above.")


def where(g):
    return ("genre IS NULL", ()) if g == "(no genre)" else ("genre = ?", (g,))


def pick_upload(con):
    """-> (upload_id or None, [(snippet_id, old_genre, artist, title)]) or None if cancelled."""
    ups = uploads_log.recent(con)
    print("\nWhich upload?")
    for i, (uid, at, g, n) in enumerate(ups, 1):
        print(f"  {i:>2}. {at}  ->  '{g}'  ({n} songs)")
    print("   0. An upload made before this option existed")
    while True:
        ans = input("Your choice (number, Enter = cancel): ").strip()
        if not ans:
            return None
        if ans.isdigit() and 1 <= int(ans) <= len(ups):
            uid = ups[int(ans) - 1][0]
            return uid, uploads_log.songs_of(con, uid)
        if ans == "0":
            return None, pick_old_upload(con)
        print("  Please type one of the numbers above.")


def pick_old_upload(con):
    """Older uploads weren't recorded: show the newest songs of a genre and
    let David point at the first song of the wrong upload."""
    print("\nWhich genre did the wrong upload go into?")
    g = pick(con, "Genre")
    if not g:
        return []
    w, args = where(g)
    rows = con.execute(f"SELECT id, artist, title FROM snippets WHERE {w} "
                       "ORDER BY id DESC LIMIT 80", args).fetchall()[::-1]
    print(f"\nThe last {len(rows)} songs added to '{g}' (newest at the bottom):")
    for i, r in enumerate(rows, 1):
        print(f"  {i:>2}. {r['artist']} - {r['title']}")
    while True:
        ans = input("Number of the FIRST song of the wrong upload (Enter = cancel): ").strip()
        if not ans:
            return []
        if ans.isdigit() and 1 <= int(ans) <= len(rows):
            # old uploads: we don't know previous genres, so treat them all as added
            return [(r["id"], None, r["artist"], r["title"]) for r in rows[int(ans) - 1:]]
        print("  Please type one of the numbers above.")


def fix_upload(con):
    """Returns True if something changed."""
    picked = pick_upload(con)
    if not picked or not picked[1]:
        return False
    uid, songs = picked
    print(f"\nThis upload has {len(songs)} songs, from '{songs[0][2]} - {songs[0][3]}' "
          f"to '{songs[-1][2]} - {songs[-1][3]}'.")
    print("  1. Send these songs to another genre")
    print("  2. Cancel the upload (remove the songs it added, put back the ones it moved)")
    choice = input("Your choice (Enter = cancel): ").strip()
    ids = [s[0] for s in songs]
    marks = ",".join("?" * len(ids))

    if choice == "1":
        print("\nSend them to which genre?")
        dst = pick(con, "Destination genre", allow_new=True)
        if not dst or dst == "(no genre)":
            return False
        con.execute(f"UPDATE snippets SET genre = ? WHERE id IN ({marks})", (dst, *ids))
        if uid:
            con.execute("UPDATE uploads SET genre = ? WHERE id = ?", (dst, uid))
        con.commit()
        print(f"  Sent {len(ids)} songs to '{dst}'.")
        return True

    if choice == "2":
        added = [s for s in songs if s[1] is None]
        moved = [s for s in songs if s[1] is not None]
        if input(f"  Remove {len(added)} songs and put {len(moved)} back in their old genre? "
                 "Type yes to confirm: ").strip().lower() != "yes":
            print("  Cancelled.")
            return False
        for sid, old, _, _ in moved:
            con.execute("UPDATE snippets SET genre = ? WHERE id = ?", (old or None, sid))
        con.executemany("DELETE FROM snippets WHERE id = ?", [(s[0],) for s in added])
        if uid:
            con.execute("DELETE FROM upload_songs WHERE upload_id = ?", (uid,))
            con.execute("DELETE FROM uploads WHERE id = ?", (uid,))
        con.commit()
        print(f"  Upload cancelled: {len(added)} songs removed, {len(moved)} put back.")
        return True
    return False


def main():
    con = db.connect()
    changed = False
    while True:
        print("\n=== Genres ===")
        for g, n in genres(con):
            print(f"  {g}  ({n} songs)")
        print("\nWhat do you want to do?")
        print("  1. Move all songs of a genre into another genre (the first genre disappears)")
        print("  2. Delete a genre AND its songs")
        print("  3. See the songs of a genre")
        print("  4. Fix an upload: send it to another genre, or cancel it")
        print("  5. Finish (save for the app)")
        choice = input("Your choice: ").strip()

        if choice == "1":
            print("\nWhich genre do you want to empty?")
            src = pick(con, "Genre to empty")
            if not src:
                continue
            print(f"\nMove the songs of '{src}' into which genre?")
            dst = pick(con, "Destination genre", allow_new=True)
            if not dst or dst == src:
                continue
            w, args = where(src)
            n = con.execute(f"UPDATE snippets SET genre = ? WHERE {w}", (dst, *args)).rowcount
            con.commit()
            changed = True
            print(f"  Moved {n} songs from '{src}' to '{dst}'. '{src}' no longer exists.")

        elif choice == "2":
            print("\nWhich genre do you want to DELETE, with all its songs?")
            g = pick(con, "Genre to delete")
            if not g:
                continue
            w, args = where(g)
            n = con.execute(f"SELECT COUNT(*) FROM snippets WHERE {w}", args).fetchone()[0]
            if input(f"  Really delete '{g}' and its {n} songs? Type yes to confirm: ").strip().lower() != "yes":
                print("  Cancelled.")
                continue
            con.execute(f"DELETE FROM snippets WHERE {w}", args)
            con.commit()
            changed = True
            print(f"  Deleted '{g}' and its {n} songs.")

        elif choice == "3":
            g = pick(con, "Genre to show")
            if not g:
                continue
            w, args = where(g)
            for a, t in con.execute(f"SELECT artist, title FROM snippets WHERE {w} "
                                    "ORDER BY artist, title", args):
                print(f"    {a} - {t}")

        elif choice == "4":
            changed = fix_upload(con) or changed

        elif choice == "5" or choice == "":
            break

    if changed:
        n = write_library()
        print(f"\nSaved. docs/library.json updated ({n} songs). Now Commit and Push in Fork.")
    else:
        print("\nNothing changed.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled. Changes already confirmed are kept in library.db; "
                 "run python export.py to update the app.")
