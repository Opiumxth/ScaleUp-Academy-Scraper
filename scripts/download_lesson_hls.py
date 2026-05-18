#!/usr/bin/env python3
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urljoin, urlparse

from playwright.sync_api import sync_playwright

M3U8_RE = re.compile(r"https?://[^'\"\s]+\.m3u8[^'\"\s]*")


def load_cookies_txt(path: Path) -> List[Dict]:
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


def extract_m3u8_from_html(html: str) -> List[str]:
    return list(dict.fromkeys(M3U8_RE.findall(html)))


def collect_m3u8_urls(page, wait_ms: int) -> Tuple[List[str], Dict[str, Dict[str, str]]]:
    found = []
    headers_by_url: Dict[str, Dict[str, str]] = {}

    def on_response(resp):
        url = resp.url
        if ".m3u8" in url:
            found.append(url)
            try:
                headers_by_url[url] = resp.request.headers
            except Exception:
                headers_by_url[url] = {}

    page.on("response", on_response)
    page.wait_for_timeout(wait_ms)

    urls = list(dict.fromkeys(found))
    try:
        urls += extract_m3u8_from_html(page.content())
    except Exception:
        pass

    for frame in page.frames:
        try:
            urls += extract_m3u8_from_html(frame.content())
        except Exception:
            continue

    return list(dict.fromkeys(urls)), headers_by_url


def parse_attr(line: str) -> Dict[str, str]:
    _, attrs = line.split(":", 1)
    out = {}
    for part in attrs.split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        out[k.strip()] = v.strip().strip('"')
    return out


def resolve_uri(base_url: str, uri: str) -> str:
    base = urlparse(base_url)
    joined = urljoin(base_url, uri)
    parsed = urlparse(joined)
    if not parsed.query and base.query:
        return parsed._replace(query=base.query).geturl()
    return joined


def parse_master(text: str, base_url: str) -> Tuple[str, Optional[str], Optional[str]]:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    video_variants = []
    audio_uri = None

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXT-X-MEDIA"):
            attrs = parse_attr(line)
            if attrs.get("TYPE") == "AUDIO" and "URI" in attrs:
                audio_uri = resolve_uri(base_url, attrs["URI"])
        if line.startswith("#EXT-X-STREAM-INF"):
            attrs = parse_attr(line)
            bw = int(attrs.get("BANDWIDTH", "0"))
            j = i + 1
            while j < len(lines) and lines[j].startswith("#"):
                j += 1
            if j < len(lines):
                uri = resolve_uri(base_url, lines[j])
                video_variants.append((bw, uri))
            i = j
        i += 1

    if video_variants:
        video_variants.sort(key=lambda x: x[0])
        video_uri = video_variants[-1][1]
    else:
        video_uri = None

    return ("master", video_uri, audio_uri)


def parse_media(text: str, base_url: str) -> Tuple[str, List[str], Optional[str]]:
    if "#EXTM3U" not in text:
        snippet = text[:200].replace("\n", " ")
        raise RuntimeError(f"Expected m3u8 playlist, got: {snippet}")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    segments = []
    init_seg = None
    for line in lines:
        if line.startswith("#EXT-X-KEY"):
            raise RuntimeError("Encrypted HLS detected; decrypt not implemented.")
        if line.startswith("#EXT-X-MAP"):
            attrs = parse_attr(line)
            if "URI" in attrs:
                init_seg = resolve_uri(base_url, attrs["URI"])
            continue
        if line.startswith("#"):
            continue
        segments.append(resolve_uri(base_url, line))

    return ("media", segments, init_seg)


def parse_m3u8(text: str, url: str):
    if "#EXT-X-STREAM-INF" in text or "#EXT-X-MEDIA" in text:
        return parse_master(text, url)
    return parse_media(text, url)


def download_segments(request_ctx, urls: List[str], out_path: Path, init_url: Optional[str], headers: Dict[str, str]):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        if init_url:
            resp = request_ctx.get(init_url, headers=headers)
            if not resp.ok:
                raise RuntimeError(f"Init segment failed: {init_url} status={resp.status}")
            f.write(resp.body())
        for idx, seg_url in enumerate(urls, 1):
            resp = request_ctx.get(seg_url, headers=headers)
            if not resp.ok:
                raise RuntimeError(f"Segment failed: {seg_url} status={resp.status}")
            f.write(resp.body())
            if idx % 25 == 0:
                print(f"Downloaded {idx}/{len(urls)} segments")


def merge_headers(base: Dict[str, str], captured: Dict[str, str]) -> Dict[str, str]:
    merged = dict(base)
    lower = {k.lower(): v for k, v in captured.items()}
    if "referer" in lower:
        merged["Referer"] = lower["referer"]
    if "origin" in lower:
        merged["Origin"] = lower["origin"]
    if "cookie" in lower:
        merged["Cookie"] = lower["cookie"]
    if "user-agent" in lower:
        merged["User-Agent"] = lower["user-agent"]
    return merged


def pick_working_m3u8(
    request_ctx,
    candidates: List[str],
    headers: Dict[str, str],
    headers_by_url: Dict[str, Dict[str, str]],
) -> Tuple[str, str, Dict[str, str]]:
    last_error = None
    for url in candidates:
        merged = merge_headers(headers, headers_by_url.get(url, {}))
        resp = request_ctx.get(url, headers=merged)
        if not resp.ok:
            last_error = f"status={resp.status}"
            continue
        text = resp.text()
        if "#EXTM3U" in text:
            return url, text, merged
        last_error = text[:200].replace("\n", " ")
    raise RuntimeError(f"No working .m3u8 found from candidates ({last_error})")


def run_ffmpeg(video_path: Path, audio_path: Optional[Path], out_path: Path) -> None:
    if audio_path and audio_path.exists():
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-i",
            str(audio_path),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            str(out_path),
        ]
    else:
        cmd = ["ffmpeg", "-y", "-i", str(video_path), "-c", "copy", str(out_path)]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr}")


def read_urls_file(path: Path) -> List[str]:
    urls = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        urls.append(line)
    return urls


def safe_slug_from_url(url: str, fallback: str) -> str:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "md" in qs and qs["md"]:
        return qs["md"][0]
    tail = parsed.path.rstrip("/").split("/")[-1]
    if tail:
        return tail
    return fallback


def process_url(
    context,
    url: str,
    out_dir: Path,
    wait_ms: int,
    log_path: Optional[Path],
    cleanup: bool,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    video_path = out_dir / "video_final.ts"
    audio_path = out_dir / "audio_final.ts"
    out_mp4 = out_dir / "output.mp4"

    page = context.new_page()
    page.goto(url, wait_until="load")
    time.sleep(2)
    candidates, headers_by_url = collect_m3u8_urls(page, wait_ms)
    if not candidates:
        page.close()
        raise RuntimeError("No .m3u8 URLs captured; try increasing --wait-ms")

    headers = {
        "User-Agent": page.evaluate("() => navigator.userAgent"),
        "Referer": url,
    }
    request_ctx = context.request
    m3u8_url, m3u8_text, req_headers = pick_working_m3u8(
        request_ctx, candidates, headers, headers_by_url
    )
    kind, a, b = parse_m3u8(m3u8_text, m3u8_url)

    if log_path:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            "\n".join(
                [
                    f"url={url}",
                    f"m3u8={m3u8_url}",
                    f"kind={kind}",
                    f"audio_m3u8={b}",
                    f"video_m3u8={a}",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    if kind == "master":
        video_m3u8 = a
        audio_m3u8 = b
        if not video_m3u8:
            page.close()
            raise RuntimeError("Master playlist without video variant")
        vtext = request_ctx.get(video_m3u8, headers=req_headers).text()
        _, vsegments, vinit = parse_media(vtext, video_m3u8)
        download_segments(request_ctx, vsegments, video_path, vinit, req_headers)
        if audio_m3u8:
            atext = request_ctx.get(audio_m3u8, headers=req_headers).text()
            _, asegments, ainit = parse_media(atext, audio_m3u8)
            download_segments(request_ctx, asegments, audio_path, ainit, req_headers)
        else:
            audio_path = None
    else:
        _, segments, init_seg = parse_media(m3u8_text, m3u8_url)
        download_segments(request_ctx, segments, video_path, init_seg, req_headers)
        audio_path = None

    page.close()
    run_ffmpeg(video_path, audio_path, out_mp4)
    if cleanup:
        if video_path.exists():
            video_path.unlink()
        if audio_path and audio_path.exists():
            audio_path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description="Download HLS (video+audio) and mux to MP4.")
    parser.add_argument("--url", help="Lesson URL (single)")
    parser.add_argument("--urls", help="Path to urls.txt for batch mode")
    parser.add_argument("--cookies", default="cookies.txt", help="Path to cookies.txt")
    parser.add_argument("--out-dir", default="outputs", help="Output directory for single mode")
    parser.add_argument("--out-root", default="outputs", help="Root output directory for batch mode")
    parser.add_argument("--headless", action="store_true", help="Run headless browser")
    parser.add_argument("--wait-ms", type=int, default=8000, help="Wait time to capture m3u8")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of URLs in batch mode")
    parser.add_argument("--start", type=int, default=0, help="Start index in batch mode")
    parser.add_argument("--continue-on-error", action="store_true", help="Continue batch on errors")
    parser.add_argument("--delay-on-error", type=int, default=0, help="Seconds to wait after an error")
    parser.add_argument("--log-dir", default="logs", help="Directory for per-lesson logs")
    parser.add_argument("--cleanup", action="store_true", help="Delete .ts files after MP4 is created")
    parser.add_argument("--skip-existing", action="store_true", help="Skip if output.mp4 exists")
    args = parser.parse_args()

    cookies_path = Path(args.cookies)
    if not cookies_path.exists():
        print(f"Missing cookies file: {cookies_path}", file=sys.stderr)
        return 2

    if not args.url and not args.urls:
        print("Provide --url or --urls", file=sys.stderr)
        return 2

    if args.url and args.urls:
        print("Use only one: --url or --urls", file=sys.stderr)
        return 2

    urls: List[str]
    if args.urls:
        urls_path = Path(args.urls)
        if not urls_path.exists():
            print(f"Missing urls file: {urls_path}", file=sys.stderr)
            return 2
        urls = read_urls_file(urls_path)
        if args.start:
            urls = urls[args.start :]
        if args.limit and args.limit > 0:
            urls = urls[: args.limit]
    else:
        urls = [args.url]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless)
        context = browser.new_context()
        context.add_cookies(load_cookies_txt(cookies_path))
        log_root = Path(args.log_dir)
        for idx, url in enumerate(urls, 1):
            label = safe_slug_from_url(url, f"lesson_{idx:03d}")
            out_dir = Path(args.out_root) / label if args.urls else Path(args.out_dir)
            if args.skip_existing and (out_dir / "output.mp4").exists():
                print(f"[{idx}/{len(urls)}] Skipping {label} (output.mp4 exists)")
                continue
            print(f"[{idx}/{len(urls)}] Processing {label}")
            try:
                log_path = log_root / f"{label}.log"
                process_url(context, url, out_dir, args.wait_ms, log_path, args.cleanup)
                print(f"Saved {out_dir / 'output.mp4'}")
            except Exception as exc:
                print(f"Failed {label}: {exc}", file=sys.stderr)
                if args.delay_on_error:
                    time.sleep(args.delay_on_error)
                if not args.continue_on_error:
                    browser.close()
                    return 1

        browser.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
