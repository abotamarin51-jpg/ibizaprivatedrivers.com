#!/usr/bin/env python3
"""Prepare, but NEVER apply, the date-only follow-up to the exact IPD PR66.

Python 3.10+ and a local Git repository containing both pinned revisions.
No network calls, commits, pushes, deployments, live edits or IndexNow.
Output is a REVIEW PATCH against the candidate, not an installable website.
"""
from __future__ import annotations
import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = 'accb7ce9415d4a1c85b2f62892262bf302689cc5'
HEAD = 'ca6b34c49c7ac20027b3bff54942036a95f89488'
ORIGIN = 'https://ibizaprivatedrivers.com'
PAGES = {
    'ar/private-chauffeur-ibiza/index.html': '/ar/private-chauffeur-ibiza/',
    'chauffeur-service/index.html': '/chauffeur-service/',
    'conductor-privado-ibiza.md': '/conductor-privado-ibiza/',
    'de/privatchauffeur-ibiza/index.html': '/de/privatchauffeur-ibiza/',
    'fr/chauffeur-prive-ibiza/index.html': '/fr/chauffeur-prive-ibiza/',
    'mercedes-v-class-ibiza/index.html': '/mercedes-v-class-ibiza/',
    'multi-day-chauffeur-ibiza/index.html': '/multi-day-chauffeur-ibiza/',
    'villa-transfers/index.html': '/villa-transfers/',
    'yacht-transfers/index.html': '/yacht-transfers/',
}
SITEMAPS = {'sitemap.xml': (99, 9), 'sitemap-priority.xml': (33, 8)}
NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
DATE_RE = re.compile(r'("dateModified"\s*:\s*")([^"\r\n]+)(")')
LD_RE = re.compile(r'<script\b[^>]*type=[\'"]application/ld\+json[\'"][^>]*>([\s\S]*?)</script>', re.I)
ROW_RE = re.compile(r'<url>[\s\S]*?</url>')

class ValidationError(ValueError):
    """Stop preparation instead of broadening the authorised scope."""

def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)

def valid_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f'Invalid ISO date: {value!r}') from exc
    require(parsed.isoformat() == value, 'Expected exactly YYYY-MM-DD')
    return parsed

def validate_release_date(value: str, today: date | None = None) -> str:
    proposed = valid_date(value)
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date()
    require(proposed >= date(2026, 12, 12), 'Release cannot predate the PR66 candidate')
    require(proposed <= today, 'Do not assign a future publication date')
    return value

def date_nodes(value):
    if isinstance(value, dict):
        if 'dateModified' in value:
            yield value
        for child in value.values():
            yield from date_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from date_nodes(child)

def page_update(source: str, route: str, released: str) -> tuple[str, str]:
    valid_date(released)
    matches = list(DATE_RE.finditer(source))
    require(len(matches) == 1, f'{route}: expected exactly one dateModified')
    match = matches[0]
    old = match.group(2)
    require(valid_date(old) < valid_date(released), f'{route}: date would not advance')
    scripts = list(LD_RE.finditer(source))
    require(bool(scripts), f'{route}: no JSON-LD script')
    require(sum(s.start(1) <= match.start() < s.end(1) for s in scripts) == 1,
            f'{route}: date must be inside JSON-LD')
    try:
        nodes = [n for s in scripts for n in date_nodes(json.loads(s.group(1)))]
    except json.JSONDecodeError as exc:
        raise ValidationError(f'{route}: invalid JSON-LD') from exc
    require(len(nodes) == 1, f'{route}: unexpected structured dates')
    node = nodes[0]
    kind = node.get('@type', [])
    require(kind == 'WebPage' or isinstance(kind, list) and 'WebPage' in kind,
            f'{route}: date belongs to unexpected entity')
    url = node.get('url') or str(node.get('@id', '')).split('#', 1)[0]
    require(url == ORIGIN + route, f'{route}: WebPage URL mismatch')
    revised = source[:match.start(2)] + released + source[match.end(2):]
    require(DATE_RE.sub(r'\1DATE\3', revised) == DATE_RE.sub(r'\1DATE\3', source),
            f'{route}: non-date content changed')
    for script in LD_RE.finditer(revised):
        json.loads(script.group(1))
    return revised, old

def sitemap_rows(source: str, count: int) -> list[tuple[str, str]]:
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        raise ValidationError('Invalid sitemap XML') from exc
    require(root.tag == NS + 'urlset', 'Unexpected sitemap namespace or root')
    records = []
    for item in root:
        require(item.tag == NS + 'url', 'Unexpected sitemap entry')
        locs, dates = item.findall(NS + 'loc'), item.findall(NS + 'lastmod')
        require(len(locs) == len(dates) == 1, 'Expected one loc and lastmod per row')
        u, d = locs[0].text or '', dates[0].text or ''
        require(u.startswith(ORIGIN + '/') and '?' not in u and '#' not in u,
                'Unexpected sitemap domain, query or fragment')
        valid_date(d)
        records.append((u, d))
    require(len(records) == count, f'Expected {count} sitemap URLs')
    require(len({u for u, _ in records}) == count, 'Duplicate sitemap URLs')
    return records

def sitemap_update(source: str, released: str, count: int, expected: int) -> tuple[str, list[str]]:
    old = sitemap_rows(source, count)
    targets = {ORIGIN + route for route in PAGES.values()}
    found = {u for u, _ in old} & targets
    require(len(found) == expected, 'Unexpected number of target sitemap entries')
    if count == 33:
        require(ORIGIN + '/conductor-privado-ibiza/' not in found,
                'Spanish page must not be added to the 33-URL priority set')
    for u, d in old:
        if u in targets:
            require(valid_date(d) < valid_date(released), f'{u}: date would not advance')
    touched = []
    def change(row: re.Match) -> str:
        text = row.group(0)
        url_match = re.search(r'<loc>([^<]+)</loc>', text)
        require(url_match is not None, 'Unrecognised loc syntax')
        u = url_match.group(1)
        if u not in targets:
            return text
        revised, n = re.subn(r'(<lastmod>)[^<]+(</lastmod>)',
                            lambda m: m.group(1) + released + m.group(2), text)
        require(n == 1, 'Unrecognised lastmod syntax')
        touched.append(u)
        return revised
    revised = ROW_RE.sub(change, source)
    new = sitemap_rows(revised, count)
    require(len(touched) == expected and set(touched) == found, 'Incomplete date updates')
    require(new == [(u, released if u in targets else d) for u, d in old],
            'Sitemap order, URL set or unrelated date changed')
    mask = lambda x: re.sub(r'<lastmod>[^<]+</lastmod>', '<lastmod>DATE</lastmod>', x)
    require(mask(source) == mask(revised), 'Non-date XML bytes changed')
    return revised, touched

def git(repo: Path, *args: str) -> bytes:
    try:
        return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.PIPE)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValidationError('Cannot read the required immutable local Git revisions') from exc

def plan(repo: Path, released: str) -> tuple[str, dict]:
    released = validate_release_date(released)
    require(git(repo, 'rev-parse', 'HEAD').decode().strip() == HEAD, 'Checkout is not exact PR66')
    require(not git(repo, 'status', '--porcelain', '--untracked-files=normal').strip(),
            'Use a clean checkout, with preparation tools outside the repository')
    changed = set(filter(None, git(repo, 'diff', '--name-only', BASE, HEAD).decode().splitlines()))
    require(changed == set(PAGES), 'PR66 scope differs from the nine reviewed files')
    files = git(repo, 'ls-tree', '-r', '-z', HEAD).split(b'\0')
    entries = [e for e in files if e]
    require(len(entries) == 140, 'Unexpected source tree size')
    require(all(e.split(b' ', 1)[0] == b'100644' for e in entries), 'Unexpected source file modes')
    patch = []
    evidence = []
    maps = {}
    def read(path: str) -> str:
        return git(repo, 'show', HEAD + ':' + path).decode('utf-8')
    for path in [*PAGES, *SITEMAPS]:
        old = read(path)
        if path in PAGES:
            revised, prior = page_update(old, PAGES[path], released)
            item = {'path': path, 'old_dateModified': prior, 'new_dateModified': released}
        else:
            count, targets = SITEMAPS[path]
            revised, rows = sitemap_update(old, released, count, targets)
            maps[path] = {u for u, _ in sitemap_rows(old, count)}
            item = {'path': path, 'url_count': count, 'updated_entries': len(rows), 'urls': rows}
        require(old != revised, 'Expected a date change in every planned file')
        item.update(before_sha256=hashlib.sha256(old.encode()).hexdigest(),
                    after_sha256=hashlib.sha256(revised.encode()).hexdigest())
        evidence.append(item)
        patch.extend(difflib.unified_diff(old.splitlines(keepends=True), revised.splitlines(keepends=True),
                                         fromfile='a/' + path, tofile='b/' + path, n=3))
    require(maps['sitemap-priority.xml'] <= maps['sitemap.xml'], 'Priority sitemap is not a subset')
    return ''.join(patch), {'status': 'REVIEW_ONLY_NOT_APPLIED', 'base': BASE, 'candidate': HEAD,
                            'release_date_supplied_by_operator': released, 'files': evidence,
                            'network_requests': 0, 'source_edits': 0,
                            'build_and_browser_validation_of_dated_candidate': 'NOT_RUN_BY_THIS_TOOL'}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--release-date', required=True, help='Actual authorised publication date, YYYY-MM-DD')
    parser.add_argument('--output', required=True, type=Path, help='New directory OUTSIDE repository')
    a = parser.parse_args()
    repo, output = a.repo.resolve(), a.output.resolve()
    try:
        require(not output.exists() and not output.is_relative_to(repo) and not repo.is_relative_to(output),
                'Output must be new and outside the source checkout')
        diff, manifest = plan(repo, a.release_date)
        output.mkdir(parents=True, exist_ok=False)
        (output / 'REVIEW_ONLY_PR66_dates.patch').write_text(diff, encoding='utf-8')
        (output / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
        print('Prepared review patch only: 9 page dates + 9 general and 8 priority sitemap dates. NOT APPLIED.')
        return 0
    except (ValidationError, UnicodeError, OSError) as exc:
        print('STOP: ' + str(exc), file=sys.stderr)
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
