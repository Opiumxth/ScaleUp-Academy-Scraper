#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright


def main() -> int:
    parser = argparse.ArgumentParser(description="Open a browser to login and save cookies.")
    parser.add_argument("--url", required=True, help="Login or target URL to open")
    parser.add_argument("--out", default="cookies.txt", help="Path to write cookies.txt")
    parser.add_argument("--headless", action="store_true", help="Run headless")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless)
        context = browser.new_context()
        page = context.new_page()
        page.goto(args.url, wait_until="load")
        print("Login in the opened browser, then press Enter here to save cookies...")
        input()

        cookies = context.cookies()
        # Save as Netscape cookies.txt for reuse.
        lines = ["# Netscape HTTP Cookie File"]
        for c in cookies:
            domain = c.get("domain", "")
            path = c.get("path", "/")
            secure = "TRUE" if c.get("secure") else "FALSE"
            expires = str(int(c.get("expires", 0) or 0))
            name = c.get("name", "")
            value = c.get("value", "")
            include_sub = "TRUE" if domain.startswith(".") else "FALSE"
            lines.append("\t".join([domain, include_sub, path, secure, expires, name, value]))

        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Saved cookies to {out_path}")
        browser.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
