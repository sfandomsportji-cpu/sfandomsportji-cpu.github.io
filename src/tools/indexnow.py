#!/usr/bin/env python3
"""IndexNow에 홈과 사이트맵의 최근 주소를 알린다.

배포를 막지 않도록 실패해도 종료 코드 0을 돌려준다.
    python3 src/tools/indexnow.py
    INDEXNOW_DRY_RUN=1 python3 src/tools/indexnow.py
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[2]
CFG = json.loads((ROOT / 'src/content/indexnow.json').read_text(encoding='utf-8'))
HOST = str(CFG.get('host') or 'sfandom.com')
KEY = str(CFG.get('key') or '').strip()
KEY_LOCATION = f'https://{HOST}/{KEY}.txt'
ENDPOINT = 'https://api.indexnow.org/indexnow'
HOME = f'https://{HOST}/'
NS = {'sm': 'http://www.sitemaps.org/schemas/sitemap/0.9'}


def recent_urls(limit: int = 20) -> list[str]:
    sitemap = ROOT / 'sitemap.xml'
    rows: list[tuple[str, str]] = []
    if sitemap.exists():
        root = ET.parse(sitemap).getroot()
        for node in root.findall('sm:url', NS) or root.findall('url'):
            loc = (node.findtext('sm:loc', default='', namespaces=NS) or node.findtext('loc') or '').strip()
            lastmod = (node.findtext('sm:lastmod', default='', namespaces=NS) or node.findtext('lastmod') or '').strip()
            if loc:
                rows.append((lastmod, loc))
    rows.sort(key=lambda item: (item[0], item[1]), reverse=True)
    urls = [HOME]
    for _, loc in rows:
        if loc not in urls:
            urls.append(loc)
        if len(urls) >= 1 + limit:
            break
    return urls


def key_is_live() -> bool:
    req = urllib.request.Request(KEY_LOCATION, headers={'User-Agent': 'SFANDOM-IndexNow/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            body = res.read().decode('utf-8', 'ignore').strip()
            return res.status == 200 and body == KEY
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False


def submit(urls: list[str]) -> None:
    payload = json.dumps({
        'host': HOST,
        'key': KEY,
        'keyLocation': KEY_LOCATION,
        'urlList': urls,
    }, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        ENDPOINT, data=payload, method='POST',
        headers={'Content-Type': 'application/json; charset=utf-8', 'User-Agent': 'SFANDOM-IndexNow/1.0'},
    )
    with urllib.request.urlopen(req, timeout=20) as res:
        print(f'IndexNow {res.status}: {len(urls)} urls')


def main() -> int:
    try:
        if not KEY:
            print('IndexNow key missing; skip')
            return 0
        urls = recent_urls()
        print('IndexNow urls:', *urls, sep='\n  ')
        if os.environ.get('INDEXNOW_DRY_RUN') == '1':
            print('IndexNow dry run; skip submit')
            return 0
        for attempt in range(6):
            if key_is_live():
                break
            print(f'IndexNow key file not live yet (attempt {attempt + 1}/6)')
            time.sleep(20)
        else:
            print('IndexNow key file not reachable; skip submit')
            return 0
        submit(urls)
    except Exception as exc:  # noqa: BLE001 — 배포를 막지 않기 위해 모든 실패를 삼킨다
        print(f'IndexNow skip: {exc}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
