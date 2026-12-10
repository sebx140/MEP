import re, urllib.error
import common as c
from sources import SOURCES, detect


def run(source, url):
    progress = lambda m: print(m, end="\r", flush=True)
    try:
        lines = source.get_lines(url, progress)
    except c.AuthError as e:
        print(f"\n{e}")
        tok = input(f"Paste a new {source.TOKEN_LABEL} (Enter to cancel): ").strip()
        if not tok:
            raise ValueError("Cancelled.")
        source.set_token(tok)
        lines = source.get_lines(url, progress)
    print(" " * 60, end="\r")
    return lines


def main():
    exit_n = str(len(SOURCES) + 1)
    try:
        c.ensure_config()
    except ValueError as e:
        print(f"Error: {e}")
        return
    while True:
        print("\n=== STREAMING METADATA ===")
        for i, s in enumerate(SOURCES, 1):
            print(f"{i}) {s.NAME}")
        print(f"{exit_n}) Quit")
        choice = input("> ").strip().lower()
        if choice in (exit_n, "q", "quit"):
            break
        if not choice.isdigit() or not 1 <= int(choice) <= len(SOURCES):
            continue
        chosen = SOURCES[int(choice) - 1]
        url = input("Paste the album link: ").strip()
        if not url:
            continue
        source = detect(url) or chosen
        if source is not chosen:
            print(f"(That link is from {source.NAME}, using that.)")
        try:
            lines = run(source, url)
        except urllib.error.HTTPError as e:
            print(f"HTTP error {e.code}: {e.read().decode(errors='replace')[:300]}")
            continue
        except (ValueError, c.AuthError, urllib.error.URLError) as e:
            print(f"Error: {e}")
            continue
        print()
        print("\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
