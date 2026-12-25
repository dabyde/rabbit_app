"""Manage genres: move all the songs of a genre into another one, or delete a genre.

Double-click manage_genres.bat (or run: python manage_genres.py).
When you're done, it updates docs/library.json. Then Commit and Push in Fork.
"""
import sys

import db
from export import write_library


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
        print("  4. Finish (save for the app)")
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

        elif choice == "4" or choice == "":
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
