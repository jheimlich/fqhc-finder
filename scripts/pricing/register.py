"""
Verify, store and register documents the discovery agent proposes.

The agent only returns URLs. Everything that touches the network or the disk happens here, under rules the
agent cannot change: a document must come from the center's HRSA-listed site (or a site it redirects to, or
HRSA), or from a file host that an allowed page actually links to. Error pages and tiny files are refused;
WebP images and legacy Word files are converted to formats the transcriber can read.
"""
import hashlib
import html
import json
import re
import subprocess
import tempfile
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # tests point this at a temporary tree
MIN_BYTES = 200
# HRSA sometimes lists a social media page as a center's website; those hosts are never the center's own domain.
# Website builders serve a site's uploads from their own file hosts (Wix: /_files/ → filesusr.com).
BUILDER_FILE_HOSTS = {"filesusr.com", "wixstatic.com", "squarespace-cdn.com", "squarespace.com"}
SOCIAL = {"facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "youtube.com", "tiktok.com"}
_ERROR_TITLE = re.compile(rb"<title[^>]*>[^<]*(403|access denied|not found|forbidden|404|error|just a moment|attention required|captcha)[^<]*</title>", re.I)


def host(url: str) -> str:
    try:
        h = urllib.parse.urlparse(url or "").hostname or ""
    except ValueError:
        return ""
    return h.lower().removeprefix("www.")


def _http(url) -> bool:
    if not isinstance(url, str):
        return False
    try:
        p = urllib.parse.urlparse(url)
        has_userinfo = p.username is not None or p.password is not None
    except ValueError:
        return False
    return p.scheme in ("http", "https") and bool(host(url)) and not has_userinfo


def landed_ok(url: str, final: str, hosts) -> bool:
    """After redirects, a download must still be on an allowed host, HRSA, or the host the URL named."""
    return _http(final) and (_on(host(final), hosts) or _on(host(final), {"hrsa.gov"})
                             or host(final) == host(url) or _on(host(final), BUILDER_FILE_HOSTS))


def _on(h: str, hosts) -> bool:
    return any(h == a or h.endswith("." + a) for a in hosts)


def allowed_hosts(cand: dict, fetch) -> tuple[set, str | None]:
    """Hosts of the HRSA-listed websites, plus where they redirect (the second value: the verified new site)."""
    hosts, new_site = set(), None
    for site in cand.get("websites", []):
        if not _http(site) or _on(host(site), SOCIAL):
            continue
        hosts.add(host(site))
        try:
            final, _, _ = fetch(site)
        except Exception:  # blocked or down: the listed host stays allowed, nothing is added
            continue
        if _http(final) and not _on(host(final), SOCIAL) and host(final) not in hosts and not _on(host(final), hosts):
            hosts.add(host(final))
            p = urllib.parse.urlparse(final)
            new_site = new_site or f"{p.scheme}://{p.netloc}"
    return hosts, new_site


def _norm(u: str) -> str:
    return urllib.parse.unquote(html.unescape(u)).split("#")[0].strip()


def doc_allowed(url, found_on, hosts, fetch) -> bool:
    if not _http(url):
        return False
    h = host(url)
    if _on(h, hosts) or _on(h, {"hrsa.gov"}):
        return True
    if not (_http(found_on) and _on(host(found_on), hosts)):
        return False
    try:
        final, _, page = fetch(found_on)
    except Exception:
        return False
    if not (_http(final) and _on(host(final), hosts)):
        return False
    text = urllib.parse.unquote(html.unescape(page.decode("utf-8", "replace"))).lower()  # whole page, '#' and all
    # The exact file, or any file on a host the center's own page loads from (CDN image sizes, short links).
    return _norm(url).lower() in text or f"//{host(url)}/" in text or f"//www.{host(url)}/" in text


def _kind(data: bytes) -> str | None:
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        return "doc"
    if data.startswith(b"PK\x03\x04") and b"word/" in data[:65536]:
        return "docx"
    head = data[:1024].lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html", b"<head", b"<body")) or b"<html" in head:
        return "html"
    return None


def _convert(data: bytes, src_ext: str, dst_ext: str, cmd) -> bytes | None:
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / f"in.{src_ext}", Path(d) / f"out.{dst_ext}"
        src.write_bytes(data)
        try:
            subprocess.run(cmd(src, dst), capture_output=True, timeout=60, check=True)
            return dst.read_bytes()
        except (OSError, subprocess.SubprocessError):
            return None


def store(oid: str, url: str, data: bytes, ctype: str):
    """Write a verified document under .cache/pricing/docs/<oid>/; None if it is not a usable document."""
    if not data or len(data) < MIN_BYTES:
        return None
    kind = _kind(data)
    if kind is None:
        return None
    if kind == "html" and _ERROR_TITLE.search(data[:4096]):
        return None
    if kind == "webp":
        data = _convert(data, "webp", "png", lambda s, d: ["sips", "-s", "format", "png", str(s), "--out", str(d)])
        kind = "png"
    elif kind in ("doc", "docx"):
        data = _convert(data, kind, "html", lambda s, d: ["textutil", "-convert", "html", str(s), "-output", str(d)])
        kind = "html"
    if not data:
        return None
    out = ROOT / ".cache" / "pricing" / "docs" / oid / f"{hashlib.sha1(url.encode()).hexdigest()[:10]}.{kind}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out


def merge_into_candidates(oid: str, docs: list, new_site: str | None = None) -> None:
    path = ROOT / ".cache" / "pricing" / "candidates" / f"{oid}.json"
    cand = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"oid": oid, "candidates": [], "docs": []}
    urls = {d["url"] for d in docs}
    cand["docs"] = [d for d in cand.get("docs", []) if d.get("url") not in urls] + list(docs)
    if new_site and new_site not in cand.get("websites", []):  # verified by redirect: the rule checks count it as own site
        cand["websites"] = list(cand.get("websites", [])) + [new_site]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cand, indent=2), encoding="utf-8")
