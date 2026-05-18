#!/usr/bin/env python3
import argparse
import csv
import re
from pathlib import Path


def norm_text(value: str) -> str:
    if value is None:
        return ""
    text = value.replace("\r", " ").replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_module_from_title(title: str) -> str:
    if not title:
        return ""
    if " - " not in title:
        return ""
    tail = title.split(" - ")[-1]
    tail = tail.replace("· Scaleup Academy", "").strip()
    return tail


def extract_lesson_from_title(title: str) -> str:
    if not title:
        return ""
    if " - " not in title:
        return title
    head = title.split(" - ")[0].strip()
    return head


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean lessons.csv to 55-row compact format.")
    parser.add_argument("--in", dest="in_path", default="lessons.csv", help="Input CSV path")
    parser.add_argument("--out", dest="out_path", default="lessons_clean.csv", help="Output CSV path")
    args = parser.parse_args()

    in_path = Path(args.in_path)
    out_path = Path(args.out_path)
    if not in_path.exists():
        print(f"Missing input CSV: {in_path}")
        return 2

    with in_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["md", "url", "module_title", "lesson_title"])
        for row in rows:
            md = norm_text(row.get("md", ""))
            url = norm_text(row.get("url", ""))
            page_title = norm_text(row.get("page_title", ""))
            module_title = norm_text(row.get("module_title", ""))
            lesson_title = norm_text(row.get("lesson_title", ""))

            if not module_title:
                module_title = extract_module_from_title(page_title)
            if not lesson_title:
                lesson_title = extract_lesson_from_title(page_title)

            writer.writerow([md, url, module_title, lesson_title])

    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
