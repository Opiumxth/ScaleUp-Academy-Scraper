#!/usr/bin/env python3
import argparse
import csv
import re
import shutil
import unicodedata
from pathlib import Path


def to_ascii(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return normalized.encode("ascii", "ignore").decode("ascii")


def clean_filename(text: str) -> str:
    text = to_ascii(text)
    text = re.sub(r'[<>:"/|?*\n\r\t]', " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.rstrip(".")
    return text


def clean_lesson_title(title: str) -> str:
    t = title.strip()
    t = re.sub(r"\s+·\s*Scaleup Academy\s*$", "", t)
    t = re.sub(r"\s+-\s+[^-]*Scaleup Academy\s*$", "", t)
    return t.strip()


def derive_module_title(module_title: str, lesson_title: str) -> str:
    mt = module_title.strip()
    if mt and re.match(r"^\d+\.", mt):
        return mt
    m = re.search(r"\s+-\s+(.+?)(?:\s+·\s*Scaleup Academy)?\s*$", lesson_title)
    if m:
        return m.group(1).strip()
    return mt


def module_number_and_name(module_title: str) -> tuple[int, str]:
    m = re.match(r"^(\d+)\.\s*(.*)$", module_title.strip())
    if not m:
        return 0, module_title.strip()
    return int(m.group(1)), m.group(2).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Organize outputs into module folders.")
    parser.add_argument("--csv", default="lessons_clean.csv", help="Path to lessons_clean.csv")
    parser.add_argument("--outputs", default="outputs", help="Root outputs directory")
    parser.add_argument("--dest", default="output_tree", help="Destination root directory")
    parser.add_argument("--dry-run", action="store_true", help="Show actions without moving files")
    parser.add_argument("--copy", action="store_true", help="Copy instead of move")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing destination files")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    outputs_root = Path(args.outputs)
    dest_root = Path(args.dest)

    if not csv_path.exists():
        print(f"Missing CSV: {csv_path}")
        return 2

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    counters: dict[str, int] = {}
    missing = []

    for row in rows:
        md = (row.get("md") or "").strip()
        url = (row.get("url") or "").strip()
        module_title = derive_module_title(row.get("module_title", ""), row.get("lesson_title", ""))
        lesson_title = clean_lesson_title(row.get("lesson_title", ""))

        mod_num, mod_name = module_number_and_name(module_title)
        mod_label = f"{mod_num:02d}" if mod_num else "00"
        mod_folder = f"{mod_label} - {mod_name}".strip(" -")
        mod_folder = clean_filename(mod_folder)

        key = f"{mod_label}:{mod_name}"
        counters[key] = counters.get(key, 0) + 1
        lesson_idx = counters[key]

        lesson_label = f"{mod_num:02d}.{lesson_idx:02d}" if mod_num else f"00.{lesson_idx:02d}"
        lesson_name = clean_filename(lesson_title)
        filename = f"{lesson_label} - {lesson_name}.mp4"

        src = outputs_root / md / "output.mp4"
        dest_dir = dest_root / mod_folder
        dest = dest_dir / filename

        if not src.exists():
            missing.append((md, url))
            continue

        if dest.exists() and not args.overwrite:
            continue

        if args.dry_run:
            print(f"{src} -> {dest}")
            continue

        dest_dir.mkdir(parents=True, exist_ok=True)
        if args.copy:
            shutil.copy2(src, dest)
        else:
            shutil.move(src, dest)

    if missing:
        print("Missing source MP4 for:")
        for md, url in missing:
            print(f"- {md} {url}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
