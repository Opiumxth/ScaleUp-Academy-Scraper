#!/usr/bin/env python3
import argparse
import csv
from pathlib import Path
from typing import List
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright


def read_urls(path: Path) -> List[str]:
    urls = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        urls.append(line)
    return urls


def load_cookies_txt(path: Path):
    cookies = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, include_sub, cpath, secure, expires, name, value = parts[:7]
        cookie = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": cpath or "/",
            "secure": secure.upper() == "TRUE",
        }
        if expires.isdigit():
            cookie["expires"] = int(expires)
        cookies.append(cookie)
    return cookies


def md_from_url(url: str) -> str:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "md" in qs and qs["md"]:
        return qs["md"][0]
    return ""


def extract_metadata(page) -> dict:
    return page.evaluate(
        """
        () => {
          const getText = (sel) => {
            const el = document.querySelector(sel);
            return el ? el.textContent.trim() : "";
          };
          const h1 = getText("h1");
          const h2 = getText("h2");
          const title = document.title || "";
          const bcNodes = Array.from(document.querySelectorAll("nav a, nav span, ol li, ul li"));
          const breadcrumbs = bcNodes
            .map(n => n.textContent.trim())
            .filter(t => t && t.length > 1);
          return { title, h1, h2, breadcrumbs };
        }
        """
    )


def pick_module_and_lesson(meta: dict) -> tuple:
    breadcrumbs = meta.get("breadcrumbs") or []
    module_title = ""
    if len(breadcrumbs) >= 2:
        module_title = breadcrumbs[-2]
    lesson_title = meta.get("h1") or meta.get("h2") or ""
    if not lesson_title:
        lesson_title = meta.get("title")
    return module_title, lesson_title


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract module/lesson titles from lesson URLs.")
    parser.add_argument("--urls", default="urls.txt", help="Path to urls.txt")
    parser.add_argument("--cookies", default="cookies.txt", help="Path to cookies.txt")
    parser.add_argument("--out", default="lessons.csv", help="CSV output path")
    parser.add_argument("--headless", action="store_true", help="Run headless browser")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of URLs")
    args = parser.parse_args()

    urls_path = Path(args.urls)
    cookies_path = Path(args.cookies)
    if not urls_path.exists():
        print(f"Missing urls file: {urls_path}")
        return 2
    if not cookies_path.exists():
        print(f"Missing cookies file: {cookies_path}")
        return 2

    urls = read_urls(urls_path)
    if args.limit and args.limit > 0:
        urls = urls[: args.limit]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless)
        context = browser.new_context()
        context.add_cookies(load_cookies_txt(cookies_path))

        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "md",
                "url",
                "module_title",
                "lesson_title",
                "page_title",
                "h1",
                "h2",
                "breadcrumbs",
            ])

            for idx, url in enumerate(urls, 1):
                page = context.new_page()
                page.goto(url, wait_until="load")
                meta = extract_metadata(page)
                module_title, lesson_title = pick_module_and_lesson(meta)
                writer.writerow([
                    md_from_url(url),
                    url,
                    module_title,
                    lesson_title,
                    meta.get("title", ""),
                    meta.get("h1", ""),
                    meta.get("h2", ""),
                    " | ".join(meta.get("breadcrumbs") or []),
                ])
                page.close()
                print(f"[{idx}/{len(urls)}] {lesson_title}")

        browser.close()

    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
