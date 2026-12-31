#!/usr/bin/env python3
"""SFANDOM 정적 사이트 빌더 (외부 패키지 없음).

    python3 src/build.py

src/content/ 의 글(.md)·데이터(.json)·페이지 조각(.html)을 읽어 저장소 루트에
완성된 HTML·sitemap.xml·search-index.json 을 만듭니다. GitHub Pages는 결과물을 그대로 서비스합니다.
"""
from __future__ import annotations

import datetime as dt
import html
import math
import json
import pathlib
import re
import shutil
import sys
import time
from urllib.parse import quote
import urllib.request
import xml.etree.ElementTree as ET

SRC = pathlib.Path(__file__).resolve().parent
ROOT = SRC.parent
CONTENT = SRC / 'content'
SITE = json.loads((SRC / 'site.json').read_text(encoding='utf-8'))
BASE = SITE['url'].rstrip('/')
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
VER = TODAY.replace('-', '')


def av(rel: str) -> str:
    """자산 파일 내용으로 만든 짧은 버전표. 파일이 바뀔 때만 주소가 바뀌어 브라우저 캐시가 즉시 갱신된다."""
    import hashlib
    f = ROOT / rel.lstrip('/')
    return hashlib.md5(f.read_bytes()).hexdigest()[:8] if f.is_file() else VER

# 빌더가 만드는 최상위 경로 (다시 빌드할 때 지우고 새로 씀)
GENERATED_DIRS = ['news', 'special', 'mlb', 'kbo', 'nba', 'nhl', 'nfl', 'soccer', 'analysis', 'community', 'magazine',
                  'about', 'contact', 'sitemap', 'feed', 'weekly', 'privacy', 'terms', 'rules', 'legal', 'ads-cookies', 'search', 'games', 'links', 'en']

esc = lambda s: html.escape(str(s or ''), quote=True)

sys.dont_write_bytecode = True  # 빌드가 임시 파일(__pycache__)을 남기지 않게
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'tools'))
from fetch_logos import SOURCES as LOGO_SOURCES  # noqa: E402  (리그별 팀 ID · 공식 로고 주소)
import feeds  # noqa: E402  (RSS 피드 생성)
import weekly  # noqa: E402  (주간 인기 글 스냅샷)
from build_article_cards import card_name, is_match_card  # noqa: E402  (글별 공유 카드 파일명)
from editorial_paths import related as editorial_related, index as editorial_index
import intl_hubs  # noqa: E402  (영어 6종목 허브 · 한국어 NHL/NFL 허브)


# ───────────────────────── 콘텐츠 읽기 ─────────────────────────
class Article:
    def __init__(self, path: pathlib.Path):
        raw = path.read_text(encoding='utf-8')
        m = re.match(r'---\n(.*?)\n---\n(.*)', raw, re.S)
        if not m:
            raise SystemExit(f'front matter 없음: {path}')
        fm = {}
        for line in m.group(1).splitlines():
            if ':' not in line:
                continue
            k, v = line.split(':', 1)
            v = v.strip()
            try:
                fm[k.strip()] = json.loads(v)
            except json.JSONDecodeError:
                fm[k.strip()] = v
        self.__dict__.update(fm)
        self.file = path.name
        self.body = m.group(2).strip()
        self.kind = fm.get('kind', 'news')
        self.league = fm.get('league', 'MLB')
        self.sources = fm.get('sources', []) or []
        self.subtitle = fm.get('subtitle', '')
        self.image = fm.get('image', '')  # 일부 기사에 이미지가 없어도 빌드 유지
        # 전망·분석 기사처럼 에디션/사진 출처 머리말이 없는 글도 빌드가 멈추지 않게 기본값을 둔다
        self.credit = fm.get('credit', '')
        self.image_alt = fm.get('image_alt', '')
        self.edition = fm.get('edition', '')
        self.kicker = fm.get('kicker', '')
        self.meta = fm.get('meta', '')
        self.question = fm.get('question', '')  # 기사 끝 토론 질문 한 줄(없으면 경기 복기 글에 기본 질문)
        self.url = ''

    @property
    def headline(self) -> str:
        return f'{self.title} {self.subtitle}'.strip()

    @property
    def excerpt(self) -> str:
        """카드용 본문 미리보기. 첫 문단들을 이어 약 280자까지 보여줍니다."""
        out = ''
        for block in self.body.split('\n\n'):
            if block.startswith(':::') or block.startswith('#'):
                continue
            block = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', block).replace('**', '')
            out = (out + ' ' + re.sub(r'\s+', ' ', block).strip()).strip()
            if len(out) >= 280:
                break
        return out if len(out) <= 290 else out[:288].rstrip() + '…'

    @property
    def date_dot(self) -> str:
        return self.date.replace('-', '.')

    @property
    def section(self) -> str:
        return {'news': 'NEWS', 'analysis': 'ANALYSIS', 'magazine': 'MAGAZINE'}[self.kind]


def load_articles() -> list[Article]:
    arts = [Article(p) for p in sorted((CONTENT / 'articles').glob('*.md'))]
    used = set()
    for a in arts:
        y, mth, d = a.date.split('-')
        if a.kind == 'news':
            url = f'/news/{y}/{mth}/{a.slug}/'
            if url in used:
                url = f'/news/{y}/{mth}/{a.slug}-{d}/'
        elif a.kind == 'analysis':
            url = f'/analysis/{a.league.lower()}/{a.date}-{a.slug}/'
        else:
            url = f'/magazine/{a.slug}/'
            if url in used:
                url = f'/magazine/{a.slug}-{a.date}/'
        used.add(url)
        a.url = url
    # 같은 날짜 안에서는 파일 순서(뉴스 → 매거진 → 분석) 유지, 날짜는 최신순
    order = {'news': 0, 'magazine': 1, 'analysis': 2}
    arts.sort(key=lambda a: (a.date, getattr(a, 'priority', 0), a.league == 'NBA', -order[a.kind]), reverse=True)
    return arts


ARTICLES = load_articles()
ARTICLE_URLS = {a.url for a in ARTICLES}  # 기사 바로 밑 토론(댓글·답글)이 붙는 페이지
ARTICLE_BY_URL = {a.url: a for a in ARTICLES}
EDITIONS = json.loads((CONTENT / 'editions.json').read_text(encoding='utf-8'))
SPECIALS = json.loads((CONTENT / 'specials.json').read_text(encoding='utf-8'))
FEATURED = json.loads((CONTENT / 'featured.json').read_text(encoding='utf-8'))
SOCCER_LOGOS = json.loads((CONTENT / 'soccer_logos.json').read_text(encoding='utf-8'))
PS = json.loads((CONTENT / 'postseason-2026.json').read_text(encoding='utf-8'))
NBA = json.loads((CONTENT / 'nba-2026.json').read_text(encoding='utf-8'))
RECORDS = json.loads((CONTENT / 'analysis-records.json').read_text(encoding='utf-8'))
BY_KEY = {a.file[:-3]: a for a in ARTICLES}


def auto_editions() -> None:
    """손으로 쓴 에디션이 없는 날짜는, 그날 `edition` 값을 가진 글을 묶어 에디션을 자동으로 만든다(분석 먼저, 우선순위 순)."""
    days = sorted({getattr(a, 'edition', '') for a in ARTICLES if getattr(a, 'edition', '')})
    for d in days:
        if d in EDITIONS or d < max(EDITIONS, default=""):
            continue
        group = sorted([a for a in ARTICLES if getattr(a, 'edition', '') == d],
                       key=lambda a: (a.kind != 'analysis', -getattr(a, 'priority', 0), a.file))
        games = [a for a in group if a.kind == 'analysis' and getattr(a, 'away', '')]
        if not games:
            continue
        leagues = ' · '.join(dict.fromkeys(a.league for a in group))
        names = ', '.join('–'.join(team_pair(a)) for a in games[:5])
        m, dd = int(d[5:7]), int(d[8:10])
        EDITIONS[d] = {
            'title': f'{m}월 {dd}일, 오늘의 분석 {len(games)}경기',
            'subtitle': f'SFANDOM · {leagues}',
            'intro': f'{m}월 {dd}일 에디션. {names} 경기 분석과 어제 경기 결과를 한데 모았어요. 시간은 모두 한국시간(KST)이에요.',
            'items': [a.file[:-3] for a in group], 'auto': True}


auto_editions()
EDITORIAL_PATHS = json.loads((CONTENT / 'editorial-paths.json').read_text(encoding='utf-8'))


# ───────────────────────── 블로그 연동 (구글 · 네이버) ─────────────────────────
BLOG_CACHE = CONTENT / 'blog-feed.json'
BLOG_MAX_AGE_DAYS = {'naver': 7}   # 이 일수가 지난 네이버 글은 화면에서 뺀다


def _strip(t: str) -> str:
    t = re.sub(r'<[^>]+>', ' ', html.unescape(t or ''))
    return re.sub(r'\s+', ' ', t).strip()


def _clip(t: str, n: int = 320) -> str:
    return t if len(t) <= n else t[:n - 1].rstrip() + '…'


def blog_img(u: str) -> str:
    """블로그 썸네일 주소를 카드에 맞는 크기로. 서버마다 받아 주는 크기가 달라 주소별로 나눠 처리한다."""
    if 'googleusercontent.com' in u or 'blogspot.com' in u:                          # 블로거: 가로 800px JPEG(-rj)
        u = re.sub(r'/[sw]\d+(?:-[a-z]+\d*)*/', '/w800-rj/', u)
        return re.sub(r'=[sw]\d+(?:-[a-z]+\d*)*$', '=w800-rj', u)
    if 'blogthumb.pstatic.net' in u:                                                 # 네이버 글 썸네일: 이 서버는 w2(가로 604px)까지만 준다
        return re.sub(r'type=[\w-]+', 'type=w2', u)
    if 'pstatic.net/image.nmv/' in u:                                                # 네이버 영상 장면: 16:9 가로 800px
        return re.sub(r'type=[\w-]+', 'type=w800', u)
    return re.sub(r'type=w\d+(?:-[a-z]+\d*)*', 'type=w773', u)                       # 그 밖의 네이버 이미지


def _img_bytes(u: str) -> int:
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 SFANDOM-build'})
    return len(urllib.request.urlopen(req, timeout=8).read())


def video_frame(u: str) -> str:
    """네이버 영상 썸네일의 첫 장면(_01)이 검은 화면이면 뒤 장면으로 바꾼다.
    검은 화면 JPEG는 2KB 안팎, 실제 장면은 30KB 이상이라 파일 크기로 가린다. 확인하지 못하면 그대로 둔다."""
    m = re.search(r'(pstatic\.net/image\.nmv/.+_)01(\.jpg)', u)
    if not m:
        return u
    small = lambda x: re.sub(r'type=[\w-]+', 'type=f480x480', x)
    try:
        if _img_bytes(small(u)) >= 6000:
            return u
        for n in ('03', '05', '02'):
            cand = u.replace(m.group(0), f'{m.group(1)}{n}{m.group(2)}')
            if _img_bytes(small(cand)) >= 6000:
                return cand
    except Exception:
        pass
    return u


# 홈 MAGAZINE에 올릴 글: NBA·MLB 글만 (다른 종목 글은 매거진 페이지에서 모두 보입니다)
CORE_RE = (r'NBA|MLB|NLDS|ALDS|NLCS|ALCS|World Series|Postseason|월드시리즈|포스트시즌|와일드카드|디비전시리즈|메이저리그|농구|야구'
           r'|Dodgers|Yankees|Padres|Brewers|Braves|Phillies|Cubs|Mets|Astros|Red Sox|White Sox|Blue Jays|Mariners|Guardians|Tigers|Rays|Orioles'
           r'|Lakers|Celtics|Knicks|Warriors|Thunder|Spurs|76ers|Nuggets|Bucks|Heat|Mavericks|Timberwolves|Cavaliers|Pistons|Rockets'
           r'|다저스|양키스|파드리스|브루어스|브레이브스|필리스|컵스|화이트삭스|레이커스|셀틱스|닉스|워리어스|썬더|스퍼스')


def is_core(p: dict) -> bool:
    return bool(re.search(CORE_RE, f"{p.get('title', '')} {p.get('summary', '')}", re.I))


def fetch_blog(key: str, conf: dict) -> list[dict]:
    """RSS/Atom 피드를 읽어 최신 글 목록을 돌려준다. 실패하면 예외."""
    req = urllib.request.Request(conf['feed'], headers={'User-Agent': 'Mozilla/5.0 SFANDOM-build'})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=12).read())
    ns = {'a': 'http://www.w3.org/2005/Atom', 'media': 'http://search.yahoo.com/mrss/'}
    posts = []
    for it in root.iter('item'):                                   # RSS (네이버, 블로거 ?alt=rss)
        thumb = it.find('media:thumbnail', ns)
        desc = it.findtext('description') or ''
        img = re.search(r'<img[^>]+src="([^"]+)"', html.unescape(desc))
        posts.append({'title': _strip(it.findtext('title')), 'link': (it.findtext('link') or '').strip(),
                      'date': it.findtext('pubDate') or '', 'summary': _clip(_strip(desc)),
                      'image': thumb.get('url') if thumb is not None else (img.group(1) if img else '')})
    for it in root.findall('a:entry', ns):                          # Atom (블로거 기본)
        link = next((l.get('href') for l in it.findall('a:link', ns) if l.get('rel') == 'alternate'), '')
        thumb = it.find('media:thumbnail', ns)
        posts.append({'title': _strip(it.findtext('a:title', '', ns)), 'link': link, 'date': it.findtext('a:published', '', ns),
                      'summary': _clip(_strip(it.findtext('a:summary', '', ns) or it.findtext('a:content', '', ns))),
                      'image': thumb.get('url') if thumb is not None else ''})
    for p in posts:
        p['source'] = key
        p['link'] = re.sub(r'\?fromRss=.*$', '', p['link'])                      # 네이버 추적 파라미터 제거
        p['image'] = video_frame(blog_img(p.get('image') or ''))
        try:
            d = dt.datetime.strptime(p['date'][:25], '%a, %d %b %Y %H:%M:%S') if ',' in p['date'] else dt.datetime.fromisoformat(p['date'][:19])
            p['date'] = d.strftime('%Y-%m-%d')
        except ValueError:
            p['date'] = p['date'][:10]
    return posts[:12]


def load_blogs() -> dict:
    cache = json.loads(BLOG_CACHE.read_text(encoding='utf-8')) if BLOG_CACHE.exists() else {}
    for key, conf in SITE.get('blogs', {}).items():
        if not conf.get('feed'):
            continue
        try:
            cache[key] = fetch_blog(key, conf)
            print(f'blog {key}: {len(cache[key])} posts')
        except Exception as e:  # 네트워크가 막혀도 빌드는 계속, 지난번 캐시 사용
            print(f'blog {key}: 피드를 못 읽음 ({e.__class__.__name__}) — 캐시 사용')
    BLOG_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
    # 네이버 영상 카드는 일주일이 지나면 홈·매거진에서 내린다 (캐시 파일은 그대로 두고 화면에 쓰는 목록만 거른다)
    cutoff = (dt.datetime.now(dt.timezone(dt.timedelta(hours=9))) - dt.timedelta(days=BLOG_MAX_AGE_DAYS['naver'])).strftime('%Y-%m-%d')
    return {k: ([p for p in v if p.get('date', '') >= cutoff] if k in BLOG_MAX_AGE_DAYS else v) for k, v in cache.items()}


BLOGS = load_blogs()


def blog_posts(limit: int = 6, core: bool = False) -> list[dict]:
    allp = [p for v in BLOGS.values() for p in v if not core or is_core(p)]
    return sorted(allp, key=lambda p: p.get('date', ''), reverse=True)[:limit]



def preserved_component(name: str) -> str:
    """Read approved markup from the permanent source tree."""
    path = CONTENT / 'components' / (name + '.html')
    return path.read_text(encoding='utf-8') if path.is_file() else ''

def page_fragment(name: str) -> tuple[str, str]:
    raw = (CONTENT / 'pages' / f'{name}.html').read_text(encoding='utf-8')
    m = re.match(r'<!-- lede: (.*?) -->\n', raw)
    lede = m.group(1) if m else ''
    body = raw[m.end():] if m else raw
    body = re.sub(r'<b>\d\d</b>', '', body)
    return lede, body


# ───────────────────────── 본문 마크다운 ─────────────────────────
def inline(s: str) -> str:
    s = esc(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)', r'<a href="\2">\1</a>', s)
    return s


def render_split(b: str) -> str:
    """두 화면 분할 — 팀 머리줄(`팀 | 부제`)이 나오면 새 칸, `이름 | 역할 | 설명` 줄은 선수·감독 카드. 역할이 '감독'으로 시작하면 감독 카드."""
    lines = b.splitlines()
    label = lines[0][9:].strip() or 'SPLIT VIEW'
    cols, cur = [], None
    for ln in lines[1:]:
        if ln.strip() == ':::':
            break
        parts = [x.strip() for x in ln.split('|')]
        if parts[0] == '@photo' and len(parts) >= 2 and cur is not None:
            # 사진 줄 — 직전 카드가 있으면 그 카드에, 없으면 칸 머리에 붙인다. 파일이 없으면(보관 기간 만료) 조용히 건너뛴다.
            if (ROOT / parts[1].lstrip('/')).exists():
                ph = (parts[1], parts[2] if len(parts) > 2 else '')
                if cur['cards']:
                    cur['cards'][-1] = cur['cards'][-1][:3] + (ph,)
                else:
                    cur['photo'] = ph
            continue
        if len(parts) == 2 and parts[0]:
            cur = {'team': parts[0], 'sub': parts[1], 'cards': []}
            cols.append(cur)
        elif len(parts) >= 3 and cur is not None:
            cur['cards'].append((parts[0], parts[1], ' | '.join(parts[2:]), None))
    html = ''
    for c in cols[:2]:
        def img(ph, cls):
            return f'<img class="{cls}" src="{esc(ph[0])}" alt="{esc(ph[1])}" loading="lazy">' if ph else ''
        cards = ''.join(
            f'<article class="split-card{" mgr" if role.startswith("감독") else ""}{" has-photo" if ph else ""}">{img(ph, "split-face")}<div><h4>{esc(name)}<small>{esc(role)}</small></h4><p>{inline(text)}</p></div></article>'
            for name, role, text, ph in c['cards'])
        html += f'<div class="split-col"><div class="split-head"><b>{esc(c["team"])}</b><span>{esc(c["sub"])}</span></div>{img(c.get("photo"), "split-trio")}{cards}</div>'
    return f'<section class="split" aria-label="{esc(label)}">{html}</section>'


def render_photo(b: str) -> str:
    """본문 사진 블록(::: photo). 줄마다 `키: 값` — src, alt, caption, credit, source, license, license_url. 자료사진은 출처·라이선스 링크를 함께 적는다."""
    kv = {}
    for ln in b.splitlines()[1:]:
        if ln.strip() == ':::' or ':' not in ln:
            continue
        k, v = ln.split(':', 1)
        kv[k.strip()] = v.strip()
    src = kv.get('src', '')
    if not src or not (ROOT / src.lstrip('/')).is_file():
        return ''
    cap = esc(kv.get('caption', ''))
    if kv.get('credit'):
        cap += f' <span class="ph-credit">{esc(kv["credit"])}</span>'
    if kv.get('source'):
        cap += f' · <a href="{esc(kv["source"])}" target="_blank" rel="noopener noreferrer">원본 사진</a>'
    if kv.get('license') and kv.get('license_url'):
        cap += f' · <a href="{esc(kv["license_url"])}" target="_blank" rel="noopener noreferrer">{esc(kv["license"])}</a>'
    return (f'<figure class="figure inline-photo"><img src="{esc(src)}" alt="{esc(kv.get("alt", ""))}" loading="lazy" decoding="async">'
            f'<figcaption>{cap}</figcaption></figure>')


def home_score_first(text: str, g: dict) -> str:
    """'원정 n–m 홈' 꼴의 결과 문구를 '홈 m–n 원정'으로 바꿔 보여 준다."""
    a, h = re.escape(str(g.get('away', ''))), re.escape(str(g.get('home', '')))
    return re.sub(rf'\b{a} (\d+)([–-])(\d+) {h}\b', lambda m: f'{g["home"]} {m[3]}{m[2]}{m[1]} {g["away"]}', str(text))


def render_duel(b: str) -> str:
    """경기 구간 제목을 로고 대진으로. 블록 안 JSON: {"id", "time", "h": [로고키, 이름], "a": [로고키, 이름], "alt"} (홈 먼저)."""
    d = json.loads(' '.join(b.splitlines()[1:-1]))
    team = lambda k, n: f'<span class="duel-team">{soccer_badge(k, "lg")}<b>{esc(n)}</b></span>'
    return (f'<h2 class="duel" id="{esc(d["id"])}"><span class="duel-sr">{esc(d["alt"])}</span><span class="duel-row" aria-hidden="true">'
            f'{team(*d["h"])}<span class="duel-mid"><em>{esc(d["time"])}</em><i>VS</i></span>{team(*d["a"])}</span></h2>')


def render_poster_block(b: str, flip: bool = False) -> str:
    """포스터형 글(front matter `poster`)용 블록. 블록 안은 한 줄 JSON이다. compare=좌우 비교 막대, forms=최근 경기 두 줄, table=조 순위표, stakes=동기 카드, motive=동기부여 칸(앞은 데이터 표, 끝에 유리한 점 한 줄)."""
    lines = b.splitlines()
    kind = lines[0][4:].strip().split()[0]
    try:
        d = json.loads(' '.join(lines[1:-1]))
    except json.JSONDecodeError as exc:
        raise SystemExit(f'포스터 블록 JSON 오류({kind}): {exc}')
    if flip and kind in ('compare', 'forms', 'motive'):
        if kind == 'compare':
            d['rows'] = [[lb, rv, lv, rt, lt] for lb, lv, rv, lt, rt in d['rows']]
            d['gd'] = d.get('gd', [])[::-1]
        else:
            d['l'], d['r'] = d['r'], d['l']
            if kind == 'motive':
                d['rows'] = [[lb, rx, lx] for lb, lx, rx in d['rows']]
    if kind == 'compare':
        rows = []
        for label, lv, rv, lt, rt in d['rows']:
            lv, rv = float(lv), float(rv)
            m = max(lv, rv) or 1
            rows.append(f'<div class="pb-row"><b class="pb-val l">{esc(lt)}</b><div class="pb-mid"><span>{esc(label)}</span>'
                        f'<div class="pb-track"><div class="pb-half l"><i style="width:{round(lv / m * 100, 1)}%"></i></div>'
                        f'<div class="pb-half r"><i style="width:{round(rv / m * 100, 1)}%"></i></div></div></div><b class="pb-val r">{esc(rt)}</b></div>')
        gd = ''.join(f'<div class="pb-gd {c}"><span>{esc(t)}</span><b>{esc(v)}</b></div>' for c, (t, v) in zip('lr', d.get('gd', [])))
        return f'<div class="pb-panel"><div class="pb-bars">{"".join(rows)}</div>{f"<div class=pb-gds>{gd}</div>" if gd else ""}</div>'
    if kind == 'forms':
        def col(c, title, ms):
            items = ''.join(f'<div class="pb-m {k}"><em>{esc(r)}</em><span>{esc(o)}</span><b>{esc(sc)}</b></div>' for r, o, sc, k in ms)
            return f'<div class="pb-form {c}"><h3>{esc(title)}</h3>{items}</div>'
        html = f'<div class="pb-forms">{col("l", *d["l"])}{col("r", *d["r"])}</div>'
        if d.get('fold'):  # 경기가 많은 정리 글은 점수표를 접어 둔다
            return f'<details class="pb-fold"><summary>{esc(d["fold"])}</summary>{html}</details>'
        return html
    if kind == 'table':
        no_gd = all(r[6] is None for r in d['rows'])  # 득실을 모르면 득실 칸을 뺀다
        head = ''.join(f'<th>{esc(h)}</th>' for h in d.get('head', ['#', '팀', '경기', '승', '무', '패'] + ([] if no_gd else ['득실']) + ['승점', '상황']))
        body = []
        for i, (rk, team, pl, w, dr, l, gf, pts, chip, ck, hl) in enumerate(d['rows']):
            cls = ' '.join(x for x in (['hl'] if hl else []) + (['cut'] if i + 1 == d.get('cut', 0) else []))
            body.append(f'<tr{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}><td>{rk}</td><td class="t">{esc(team)}</td><td>{pl}</td><td>{w}</td><td>{dr}</td>'
                        f'<td>{l}</td>{"" if gf is None else f"<td>{esc(str(gf))}</td>"}<td class="pts">{pts}</td><td><span class="pb-chip {ck}">{esc(chip)}</span></td></tr>')
        note = f'<p class="pb-note">{esc(d["note"])}</p>' if d.get('note') else ''
        return f'<div class="pb-table{" slim" if d.get("slim") else ""}"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>{note}'
    if kind == 'motive':
        lt_, rt_ = d['l'], d['r']
        head = f'<div class="pb-mv-head"><span></span><b class="l">{esc(lt_)}</b><b class="r">{esc(rt_)}</b></div>'
        rows = ''.join(f'<div class="pb-mv-row"><span>{esc(lb)}</span><p class="l" data-t="{esc(lt_)}">{esc(lx)}</p><p class="r" data-t="{esc(rt_)}">{esc(rx)}</p></div>'
                       for lb, lx, rx in d['rows'])
        edge = f'<p class="pb-mv-edge"><small>유리한 점</small>{esc(d["edge"])}</p>' if d.get('edge') else ''
        return f'<div class="pb-motive">{head}{rows}{edge}</div>'
    cards = ''.join(f'<div class="pb-stake {c}"><small>{esc(who)}</small><strong>{esc(hd)}</strong><p>{esc(tx)}</p></div>' for c, who, hd, tx in d['cards'])
    return f'<div class="pb-stakes">{cards}</div>'


def sides(a: Article) -> tuple:
    """화면에 놓는 (왼쪽, 오른쪽) 순서. 모든 종목이 홈팀이 왼쪽이다. 매거진은 기존 배치를 둔다."""
    pair = ('away', 'home')
    return pair[::-1] if home_first(a) else pair


def home_first(a: Article) -> bool:
    return a.kind != 'magazine'


def team_pair(a: Article) -> tuple:
    return tuple(getattr(a, s, '') for s in sides(a))


READABLE_SINCE = '2026-12-26'  # 이날 글부터 KBL 포스터 로고와 휴대폰 순위표 글자색 보완(.pb-readable)을 쓴다. 이전 글은 담당자 확인 전이라 그대로 둔다


def poster_hero(a: Article) -> str:
    """포스터형 글 상단: 팀 색 반반 + 엠블럼 + 큰 숫자. front matter `poster` = {colors:[왼쪽바탕,오른쪽바탕,왼쪽글자,오른쪽글자], big:[원정,홈], labels:[원정,홈], kick}."""
    p = a.poster
    first, second = team_pair(a)
    bl, br, tl, tr = p['colors']
    bigl, bigr = p['big']
    ll, lr = p.get('labels', ['', ''])
    nl, nr = p.get('names', [a.away.upper(), a.home.upper()])
    if home_first(a):
        bl, br, tl, tr = br, bl, tr, tl
        bigl, bigr, ll, lr, nl, nr = bigr, bigl, lr, ll, nr, nl
    if a.league == 'SOCCER':
        mk_l, mk_r = soccer_badge(first, 'lg'), soccer_badge(second, 'lg')
    elif a.league == 'KBL' and a.date >= READABLE_SINCE:
        mk_l, mk_r = ta_mark(a, first), ta_mark(a, second)
    elif a.league == 'TENNIS':  # 선수 이름은 포스터 글자로 이미 크게 보인다
        mk_l = mk_r = ''
    elif a.league in TEAM_LOGOS:
        mk_l = square_logo(team_logo_rel(a.league, first), first) if team_logo_rel(a.league, first) else ''
        mk_r = square_logo(team_logo_rel(a.league, second), second) if team_logo_rel(a.league, second) else ''
    else:
        mk_l, mk_r = team_mark(a.league, first, 'lg'), team_mark(a.league, second, 'lg')
    return (f'<div class="poster-hero" style="--bl:{bl};--br:{br};--tl:{tl};--tr:{tr}">'
            f'<div class="poster-duel"><div class="poster-team l">{mk_l}<span class="pt-name">{esc(nl)}</span>'
            f'<span class="pt-big">{esc(bigl)}</span><small>{esc(ll)}</small></div><div class="poster-vs">VS</div>'
            f'<div class="poster-team r">{mk_r}<span class="pt-name">{esc(nr)}</span>'
            f'<span class="pt-big">{esc(bigr)}</span><small>{esc(lr)}</small></div></div>'
            f'<div class="poster-kick">{esc(p.get("kick", ""))}</div></div>')


def render_body(a: Article) -> str:
    out = []
    for block in re.split(r'\n{2,}', a.body):
        b = block.strip()
        if not b:
            continue
        if b.startswith('::: stats'):
            rows = [r.split('|', 1) for r in b.splitlines()[1:-1] if '|' in r]
            cells = ''.join(f'<div class="stat"><b>{esc(v.strip())}</b><span>{esc(l.strip())}</span></div>' for v, l in rows)
            out.append(f'<div class="stats">{cells}</div>')
        elif re.match(r'::: (compare|forms|table|stakes|motive)\b', b):
            out.append(render_poster_block(b, home_first(a)))
        elif b.startswith('::: duel'):
            out.append(render_duel(b))
        elif b.startswith('::: photo'):
            out.append(render_photo(b))
        elif b.startswith('::: split'):
            out.append(render_split(b))
        elif b.startswith('::: angle'):
            label = b.splitlines()[0][9:].strip() or 'SFANDOM ANGLE'
            text = ' '.join(b.splitlines()[1:-1])
            out.append(f'<aside class="angle" aria-label="{esc(label)}"><small>{esc(label)}</small><p>{inline(text)}</p></aside>')
        elif b.startswith('## '):
            out.append(f'<h2>{inline(b[3:])}</h2>')
        elif b.startswith('### '):
            out.append(f'<h3>{inline(b[4:])}</h3>')
        elif all(l.lstrip().startswith('- ') for l in b.splitlines()):
            items = ''.join(f'<li>{inline(l.lstrip()[2:].strip())}</li>' for l in b.splitlines())
            out.append(f'<ul>{items}</ul>')
        else:
            out.append(f'<p>{inline(" ".join(b.splitlines()))}</p>')
    return '\n'.join(out)


# ───────────────────────── 조각 ─────────────────────────
def thumb(a: Article, cls: str = '') -> str:
    if not a.image:
        if 'SPOTLIGHT' in a.kicker:
            word = a.kicker.split('·')[-1]
        else:
            m = re.match(r"\s*(?:\d{4}\.\d\d\.\d\d KST · [\d:]+ )?([A-Z][A-Z .'-]*?)(?=\s*(?:\d|·|@|$))", a.meta or '')
            word = m.group(1).split()[-1] if m and m.group(1).split() else a.section
        word = re.sub(r'[^A-Z0-9 ]', '', word.upper()).strip() or a.league
        word = {'BAY': 'RAYS', 'MILWAUKEE': 'BREWERS', 'NEWS': a.league, 'ANALYSIS': a.league}.get(word, word)
        return f'<div class="thumb art-thumb {cls}" aria-hidden="true"><span class="k">{esc(a.league)} · {a.date_dot}</span><span class="w">{esc(word)}</span></div>'
    fallback_attr = ' onerror="this.onerror=null;this.src=\'/assets/teams/mlb/lad.svg\'"' if a.slug == 'dodgers-clinch-nlcs' else ''
    portrait = 'portrait' if 'headshot' in a.image else ''
    if getattr(a, 'photo_fallback', ''):
        fallback_attr = f' onerror="this.onerror=null;this.src=\'{esc(a.photo_fallback)}\'"'
    return (f'<div class="thumb {portrait} {cls}"><img src="{esc(a.image)}" alt="{esc(a.image_alt)}" '
            f'loading="lazy" decoding="async"{fallback_attr}></div>')


def home_thumb(a: Article, pc_only: bool = False) -> str:
    """Homepage magazine cards use a display-sized WebP when one is stored beside the original cover."""
    if not a.image:
        return thumb(a)
    card = re.sub(r'\.(jpe?g|png)$', '-card.webp', a.image, flags=re.I)
    if card == a.image or not (ROOT / card.lstrip('/')).is_file():
        return thumb(a)
    media = ' media="(min-width:761px)"' if pc_only else ''  # 매거진 목록: 휴대폰은 카드가 커서 원본을 쓴다
    return (f'<div class="thumb"><picture><source type="image/webp"{media} srcset="{esc(card)}">'
            f'<img src="{esc(a.image)}" alt="{esc(a.image_alt)}" loading="lazy" decoding="async" '
            f'width="232" height="236"></picture></div>')




def home_news_thumb(a: Article, lead: bool = False) -> str:
    """Use existing local photographs only; never hotlink or substitute team logos."""
    hi = getattr(a, 'home_image', '')
    if lead and hi and (ROOT / hi.lstrip('/')).is_file():
        return (f'<div class="thumb photo"><img src="{esc(hi)}" alt="{esc(a.image_alt)}" '
                f'decoding="async"></div>')
    if not a.image or not a.image.startswith('/assets/photos/'):
        return ''
    if not (ROOT / a.image.lstrip('/')).is_file():
        return ''
    return (f'<div class="thumb"><img src="{esc(a.image)}" alt="{esc(a.image_alt)}" '
            f'loading="lazy" decoding="async"></div>')



def badge(abbr: str, color: str, size: str = '', league: str = 'mlb') -> str:
    """팀 로고를 작게 표시. 저장소에 받아 둔 파일(assets/teams/<리그>/<약자>.svg)이 있으면 그것을, 없으면 리그 공식 주소를 씁니다.
    로고를 못 불러오면 site.js가 팀 색 약자 칩으로 바꿉니다."""
    f = ROOT / 'assets' / 'teams' / league / f'{abbr.lower()}.svg'
    if f.exists():
        src = f'/assets/teams/{league}/{abbr.lower()}.svg?v=all-team-marks-20261115'
    else:
        ids, pattern = LOGO_SOURCES[league]
        src = pattern.format(id=ids[abbr]) if abbr in ids else ''
    if not src:
        return f'<span class="tchip {size}" style="--c:{color}" title="{esc(abbr)}">{esc(abbr)}</span>'
    st = f' style="{logo_style(f"{league}/{abbr.lower()}.svg", LOGO_FIT_NBA if league == "nba" else LOGO_FIT_PLAIN)}"' if f.exists() else ''
    label = logo_display_name(league, abbr) or abbr
    sport = sport_of(league)
    return (f'<span class="tlogo-wrap {size}" data-abbr="{esc(abbr)}" data-team="{esc(label)}" data-sport="{esc(sport)}" style="--c:{color}" title="{esc(label)}">'
            f'<img class="tlogo" src="{src}" alt="{esc(label)}"{st} width="40" height="40" loading="lazy" decoding="async" referrerpolicy="no-referrer"></span>')


def team_color(abbr: str, league: str) -> str:
    if league.lower() == 'nba':
        return NBA['colors'].get(abbr, '#444')
    for d in PS['division']:
        if d['home'] == abbr:
            return d['home_color']
        if d['away'] == abbr:
            return d['away_color']
    return '#444'


def team_badge(a: Article, i: int, size: str = 'lg') -> str:
    """분석 글 머리말의 teams(원정, 홈 약자)로 팀 로고를 만듭니다. 없으면 빈 문자열."""
    teams = getattr(a, 'teams', None) or []
    if len(teams) != 2:
        return ''
    lg = a.league.lower()
    return badge(teams[i], team_color(teams[i], lg), size, league=lg if lg in LOGO_SOURCES else 'mlb')


UEFA_LOGO_DIRS = ('conference-league/', 'champions-league/', 'europa-league/', 'euro/', '네이션스리그/', '친선경기/')


def soccer_logo_url(rel: str) -> str:
    """soccer_logos.json 값 → 사이트 경로. 'conference-league/·champions-league/·europa-league/·euro/…'는 assets/teams/ 아래 해당 폴더, 그 밖은 soccer/2026-27/."""
    key = rel if rel.startswith(UEFA_LOGO_DIRS) else f'soccer/2026-27/{rel}'
    if key.endswith('.png'):
        vector = key[:-4] + '.svg'
        if (ROOT / 'assets' / 'teams' / vector).is_file():
            key = vector
        elif (ROOT / 'assets' / 'teams' / (key[:-4] + '-hd.png')).is_file():
            key = key[:-4] + '-hd.png'
    return f'/assets/teams/{key}'


def soccer_badge(name: str, size: str = '') -> str:
    """축구 구단 로고(assets/teams/soccer/2026-27). soccer_logos.json에 없는 팀은 빈 문자열."""
    rel = SOCCER_LOGOS.get(name.upper().strip())
    if not rel:
        return ''
    label = canonical_team('SOCCER', name) or name
    return (f'<span class="tlogo-wrap {size}{" sc" if size == "lg" else ""}" data-abbr="{esc(name)}" data-team="{esc(label)}" data-sport="soccer" style="--c:#444" title="{esc(label)}">'
            f'<img class="tlogo" src="{soccer_logo_url(rel)}" alt="{esc(label)}" style="{soccer_logo_style(rel, LOGO_FIT_PLAIN)}" width="40" height="40" '
            f'loading="lazy" decoding="async"></span>')


PRO_LOGO_DIRS = {'NHL': 'nhl/2026-27', 'NFL': 'nfl/2026'}  # 저장소에 보관한 NHL·NFL 구단 로고 폴더 (assets/teams/ 아래)
PRO_LOGO_ALIAS = {'JAC': 'JAX', 'NJ': 'NJD', 'TB': 'TBL', 'LA': 'LAK', 'SJ': 'SJS', 'LAR': 'LA'}  # 자료 제공처 약자 → 로고 약자
NBA_TEAM_NAMES = {
    'ATL': 'Atlanta Hawks', 'BKN': 'Brooklyn Nets', 'BOS': 'Boston Celtics', 'CHA': 'Charlotte Hornets', 'CHI': 'Chicago Bulls',
    'CLE': 'Cleveland Cavaliers', 'DAL': 'Dallas Mavericks', 'DEN': 'Denver Nuggets', 'DET': 'Detroit Pistons', 'GSW': 'Golden State Warriors',
    'HOU': 'Houston Rockets', 'IND': 'Indiana Pacers', 'LAC': 'LA Clippers', 'LAL': 'Los Angeles Lakers', 'MEM': 'Memphis Grizzlies',
    'MIA': 'Miami Heat', 'MIL': 'Milwaukee Bucks', 'MIN': 'Minnesota Timberwolves', 'NOP': 'New Orleans Pelicans', 'NYK': 'New York Knicks',
    'OKC': 'Oklahoma City Thunder', 'ORL': 'Orlando Magic', 'PHI': 'Philadelphia 76ers', 'PHX': 'Phoenix Suns', 'POR': 'Portland Trail Blazers',
    'SAC': 'Sacramento Kings', 'SAS': 'San Antonio Spurs', 'TOR': 'Toronto Raptors', 'UTA': 'Utah Jazz', 'WAS': 'Washington Wizards'}
MLB_TEAM_NAMES = {
    'ARI': 'Arizona Diamondbacks', 'ATH': 'Athletics', 'ATL': 'Atlanta Braves', 'BAL': 'Baltimore Orioles', 'BOS': 'Boston Red Sox',
    'CHC': 'Chicago Cubs', 'CWS': 'Chicago White Sox', 'CIN': 'Cincinnati Reds', 'CLE': 'Cleveland Guardians', 'COL': 'Colorado Rockies',
    'DET': 'Detroit Tigers', 'HOU': 'Houston Astros', 'KC': 'Kansas City Royals', 'LAA': 'Los Angeles Angels', 'LAD': 'Los Angeles Dodgers',
    'MIA': 'Miami Marlins', 'MIL': 'Milwaukee Brewers', 'MIN': 'Minnesota Twins', 'NYM': 'New York Mets', 'NYY': 'New York Yankees',
    'PHI': 'Philadelphia Phillies', 'PIT': 'Pittsburgh Pirates', 'SD': 'San Diego Padres', 'SF': 'San Francisco Giants', 'SEA': 'Seattle Mariners',
    'STL': 'St. Louis Cardinals', 'TB': 'Tampa Bay Rays', 'TEX': 'Texas Rangers', 'TOR': 'Toronto Blue Jays', 'WSH': 'Washington Nationals'}
SPORT_BY_LEAGUE = {
    'nba': 'basketball', 'kbl': 'basketball', 'wkbl': 'basketball',
    'mlb': 'baseball', 'kbo': 'baseball', 'npb': 'baseball',
    'soccer': 'soccer',
    'kovo_m': 'volleyball', 'kovo_w': 'volleyball',
    'nhl': 'hockey',
    'nfl': 'american_football',
}
SCHEMA_SPORT = {
    'NBA': 'Basketball', 'KBL': 'Basketball', 'WKBL': 'Basketball',
    'MLB': 'Baseball', 'KBO': 'Baseball', 'NPB': 'Baseball',
    'SOCCER': 'Soccer',
    'KOVO_M': 'Volleyball', 'KOVO_W': 'Volleyball',
    'NHL': 'Ice hockey',
    'NFL': 'American football',
}
_PRO_INDEX: dict = {}
_TEAM_FILE_NAMES: dict = {}


def sport_of(league: str) -> str:
    return SPORT_BY_LEAGUE.get((league or '').strip().lower(), '')


def _file_display_name(stem: str) -> str:
    words = [w for w in re.split(r'[-_]+', stem) if w]
    return ' '.join(w.upper() if len(w) <= 3 and w.isalpha() else w.capitalize() for w in words)


def team_file_names() -> dict:
    """로고 파일 경로 → 대표 팀 이름. 약자 파일은 공식 전체 이름, 나머지는 가장 긴 등록 이름 또는 파일명."""
    if _TEAM_FILE_NAMES:
        return _TEAM_FILE_NAMES
    names = {}
    for abbr, full in NBA_TEAM_NAMES.items():
        names[f'nba/{abbr.lower()}.svg'] = full
    for abbr, full in MLB_TEAM_NAMES.items():
        names[f'mlb/{abbr.lower()}.svg'] = full
    for league, folder in PRO_LOGO_DIRS.items():
        try:
            teams = json.loads((ROOT / 'assets' / 'teams' / folder / 'index.json').read_text(encoding='utf-8')).get('teams') or []
        except (OSError, ValueError):
            teams = []
        for t in teams:
            if t.get('file') and t.get('name'):
                names[f'{folder}/{t["file"]}'] = t['name']
    def remember(rel: str, label: str):
        rel = rel.lstrip('/')
        if rel.startswith('soccer/2026-27/'):
            key = rel
        elif '/' not in rel:
            key = f'soccer/2026-27/{rel}'
        else:
            key = rel
        prev = names.get(key, '')
        if label and len(label) > len(prev):
            names[key] = label
    for label, rel in SOCCER_LOGOS.items():
        path = rel if str(rel).startswith(UEFA_LOGO_DIRS) else f'soccer/2026-27/{rel}'
        remember(path, label)
        if path.endswith('.png'):
            remember(path[:-4] + '.svg', label)
    raw_team_logos = json.loads((CONTENT / 'team_logos.json').read_text(encoding='utf-8'))
    for lg, mapping in raw_team_logos.items():
        if lg.startswith('_') or not isinstance(mapping, dict):
            continue
        for label, rel in mapping.items():
            remember(rel, label)
    for label, rel in KBL_LOGOS.items():
        remember(rel, _file_display_name(pathlib.Path(rel).stem) or label)
    for folder, sport_dir in (('kbo', ROOT / 'assets' / 'teams' / 'kbo'), ('npb', ROOT / 'assets' / 'teams' / 'npb')):
        if not sport_dir.is_dir():
            continue
        for f in sport_dir.iterdir():
            if f.suffix.lower() in {'.png', '.svg'}:
                remember(f'{folder}/{f.name}', _file_display_name(f.stem))
    _TEAM_FILE_NAMES.update(names)
    return _TEAM_FILE_NAMES


def logo_display_name(league: str, abbr: str) -> str:
    lg = (league or '').lower()
    key = (abbr or '').upper().strip()
    if lg == 'nba':
        return NBA_TEAM_NAMES.get(key, '')
    if lg == 'mlb':
        return MLB_TEAM_NAMES.get(key, '')
    if lg in ('nfl', 'nhl'):
        folder = PRO_LOGO_DIRS[lg.upper()]
        f = pro_logo_file(lg.upper(), abbr)
        return team_file_names().get(f'{folder}/{f}', '') if f else ''
    return ''


def canonical_team(league: str, name: str) -> str:
    """기사·로고에 나온 팀 이름을 저장소 로고와 정확히 맞춰 대표 이름으로 바꾼다. 짧은 부분 일치는 하지 않는다."""
    raw = (name or '').strip()
    if not raw:
        return ''
    lg = (league or '').strip()
    full = logo_display_name(lg, raw)
    if full:
        return full
    if lg.upper() == 'NBA':
        abbr = nba_abbr(raw)
        if abbr:
            return NBA_TEAM_NAMES.get(abbr, raw)
    if lg.upper() == 'SOCCER':
        rel = SOCCER_LOGOS.get(raw.upper())
        if rel:
            path = rel if str(rel).startswith(UEFA_LOGO_DIRS) else f'soccer/2026-27/{rel}'
            mapped = team_file_names().get(path) or team_file_names().get(path[:-4] + '.svg' if path.endswith('.png') else path) or raw
            return mapped.title() if mapped.isupper() and (len(mapped) > 4 or ' ' in mapped) else mapped
    if lg.upper() == 'KBL' and raw in KBL_LOGOS:
        return team_file_names().get(KBL_LOGOS[raw], raw)
    rel = team_logo_rel(lg, raw) if lg.upper() in TEAM_LOGOS else ''
    if rel:
        return team_file_names().get(rel, raw)
    return raw


def article_team_name(a: Article) -> str:
    home = canonical_team(a.league, getattr(a, 'home', ''))
    away = canonical_team(a.league, getattr(a, 'away', ''))
    if home and away:
        return f'{home} vs {away}'
    return home or away


def pro_logo_file(league: str, name: str) -> str:
    """NHL·NFL 구단 이름(영문 전체 이름 또는 약자) → 로고 파일명. 없으면 빈 문자열."""
    if league not in PRO_LOGO_DIRS:
        return ''
    if league not in _PRO_INDEX:
        try:
            teams = json.loads((ROOT / 'assets' / 'teams' / PRO_LOGO_DIRS[league] / 'index.json').read_text(encoding='utf-8'))['teams']
        except (OSError, ValueError, KeyError):
            teams = []
        m = {}
        for t in teams:
            m[t['abbr'].upper()] = t['file']
            m[t['name'].upper()] = t['file']
        _PRO_INDEX[league] = m
    key = (name or '').upper().strip()
    return _PRO_INDEX[league].get(key) or _PRO_INDEX[league].get(PRO_LOGO_ALIAS.get(key, ''), '')


def nba_abbr(name: str) -> str:
    """NBA 팀 이름(영문 전체 이름 또는 약자) → 약자. 저장소에 로고가 없으면 빈 문자열."""
    key = (name or '').upper().strip()
    for abbr, full in NBA_TEAM_NAMES.items():
        if key in (abbr, full.upper()):
            return abbr if (ROOT / 'assets' / 'teams' / 'nba' / f'{abbr.lower()}.svg').exists() else ''
    return ''


def pro_badge(league: str, name: str, size: str = '') -> str:
    """NHL·NFL 구단 로고 (soccer_badge와 같은 칸 규칙: 보이는 면적을 맞추고 긴 변은 칸 안에). 없으면 빈 문자열."""
    f = pro_logo_file(league, name)
    if not f:
        return ''
    key = f'{PRO_LOGO_DIRS[league]}/{f}'
    label = canonical_team(league, name) or name
    sport = sport_of(league)
    return (f'<span class="tlogo-wrap {size}{" sc" if size == "lg" else ""}" data-abbr="{esc(name)}" data-team="{esc(label)}" data-sport="{esc(sport)}" style="--c:#444" title="{esc(label)}">'
            f'<img class="tlogo" src="/assets/teams/{key}" alt="{esc(label)}" style="{logo_style(key, LOGO_FIT_PLAIN)}" width="40" height="40" '
            f'loading="lazy" decoding="async"></span>')


def team_mark(league: str, name: str, size: str = '') -> str:
    """분석 대진용 팀 로고 한 개 (NHL·NFL·NBA). 로고가 없으면 빈 문자열."""
    if league in PRO_LOGO_DIRS:
        return pro_badge(league, name, size)
    if league == 'NBA' and nba_abbr(name):
        ab = nba_abbr(name)
        return badge(ab, team_color(ab, 'nba'), size, league='nba')
    return ''


def split_teams(a: Article) -> tuple[str, str]:
    t = re.split(r'\s+(?:at|vs\.?|@)\s+', a.title.rstrip('.'), maxsplit=1, flags=re.I)
    return (t[0], t[1]) if len(t) > 1 else (a.title.rstrip('.'), '')


def article_h1(a: Article) -> str:
    """글 제목. 머리말에 headline_logos([[로고키, 이름], [로고키, 이름]], 홈 먼저)가 있으면 글자 대신 두 팀 로고를 보여 준다."""
    pair = getattr(a, 'headline_logos', None)
    if not pair:
        return f'<h1>{esc(a.title)}</h1>'
    team = lambda k, n: f'<span class="duel-team">{soccer_badge(k, "lg")}<b>{esc(n)}</b></span>'
    return (f'<h1 class="logo-head"><span class="duel-sr">{esc(a.title)}</span><span class="duel-row" aria-hidden="true">'
            f'{team(*pair[0])}<span class="duel-mid"><i>VS</i></span>{team(*pair[1])}</span></h1>')


def matchup_strip(a: Article) -> str:
    """분석 글 상단의 대진 표시 (팀 로고 + 팀 이름)."""
    if isinstance(getattr(a, 'poster', None), dict):
        return poster_hero(a)
    if a.league == 'SOCCER' and soccer_badge(getattr(a, 'away', '')) and soccer_badge(getattr(a, 'home', '')):
        (first, ft), (second, st) = [(getattr(a, s), s.upper()) for s in sides(a)]
        return (f'<div class="mc-stage in-article"><div class="mc-team">{soccer_badge(first, "lg")}<small>{ft}</small><span class="display">{esc(first.upper())}</span></div>'
                f'<span class="mc-vs">VS</span><div class="mc-team r">{soccer_badge(second, "lg")}<small>{st}</small><span class="display">{esc(second.upper())}</span></div></div>')
    if a.league in ('NHL', 'NFL', 'NBA') and not getattr(a, 'teams', None):  # 영문 팀 이름(away/home)으로 로고를 찾는다
        first, second = team_pair(a)
        la, lh = team_mark(a.league, first, 'lg'), team_mark(a.league, second, 'lg')
        ft, st = [x.upper() for x in sides(a)]
        if la and lh:
            return (f'<div class="mc-stage in-article"><div class="mc-team">{la}<small>{ft}</small><span class="display">{esc(first.upper())}</span></div>'
                    f'<span class="mc-vs">VS</span><div class="mc-team r">{lh}<small>{st}</small><span class="display">{esc(second.upper())}</span></div></div>')
    if not getattr(a, 'teams', None):
        return ''
    left, right = split_teams(a)
    names, order = (left, right), [('away', 'home').index(x) for x in sides(a)]
    cells = [(team_badge(a, i), ('AWAY', 'HOME')[i], names[i]) for i in order]
    return (f'<div class="mc-stage in-article"><div class="mc-team">{cells[0][0]}<small>{cells[0][1]}</small><span class="display">{esc(cells[0][2].upper())}</span></div>'
            f'<span class="mc-vs">VS</span><div class="mc-team r">{cells[1][0]}<small>{cells[1][1]}</small><span class="display">{esc(cells[1][2].upper())}</span></div></div>')




def an_vote(a: Article) -> str:
    """경기별 한 줄 투표. 끝난 경기는 결과만 보여 주고, 서버 응답이 없으면 JS가 칸을 숨긴다(hidden 기본)."""
    away, home = getattr(a, 'away', ''), getattr(a, 'home', '')
    res = game_result(a)
    ro = ' data-readonly="1"' if res and res['status'] == 'final' else ''
    gid = a.file[:-3][11:]  # 날짜를 뗀 글 이름 = 경기 투표 id
    q = '누가 이길까?' if not ro else '투표 결과'
    return (f'<div class="an-vote" data-vote="{esc(gid)}"{ro} hidden><b>{q}</b>'
            + ''.join(f'<button type="button" data-side="{s}"><span>{esc(getattr(a, s, ""))}</span><em></em></button>' for s in sides(a))
            + '<small></small></div>')


def an_recap_link(a: Article) -> str:
    res, rc = game_result(a), recap_for(a)
    if res and res['status'] == 'final' and rc:
        return f'<a class="an-read" href="{rc.url}">경기 결과 기사 →</a>'
    return ''


KBO_LOGO = {'KIA': 'KIA', 'LG': 'LG', 'KT': 'KT', 'NC': 'NC', 'SSG': 'SSG', 'DOOSAN': 'doosan', 'HANWHA': 'hanwha',
            'KIWOOM': 'kiwoom', 'LOTTE': 'lotte', 'SAMSUNG': 'samsung'}


def kbo_logo(name: str) -> str:
    """KBO 구단 이름(예: 'LG TWINS')의 첫 낱말로 assets/teams/kbo/ 로고 경로를 찾는다. 없으면 빈 문자열."""
    key = (name or '').split(' ')[0].upper()
    f = KBO_LOGO.get(key)
    return f'/assets/teams/kbo/{f}.png' if f and (ROOT / 'assets' / 'teams' / 'kbo' / f'{f}.png').is_file() else ''


def photo_small(a):
    """직접 받은 사진이 가로 1000px 미만이면 (넓은 칸에서 키우면 흐려지므로) 원본 크기로만 표시."""
    try:
        from PIL import Image
        w = Image.open(ROOT / a.image.lstrip('/')).size[0]
    except Exception:
        return ''
    return w if w < 1000 else ''


def photo_cls(a):
    """직접 받은 사진은 크기와 관계없이 16:9로 가로를 꽉 채워 펼친다."""
    if not a.image.startswith('/assets/photos/'):
        return ''
    try:  # 세로 사진은 16:9로 자르면 머리·몸이 잘리므로 전체가 보이게 따로 표시한다
        from PIL import Image
        w, h = Image.open(ROOT / a.image.lstrip('/')).size
        if h > w * 1.1:
            return ' photo portrait-photo'
    except Exception:
        pass
    return ' photo'


def an_logos(a: Article) -> str:
    """사진 밑에 두 팀 로고만 — KBO 두 팀 로고가 모두 있을 때."""
    if getattr(a, 'league', '') != 'KBO':
        return ''
    la, lh = kbo_logo(getattr(a, 'away', '')), kbo_logo(getattr(a, 'home', ''))
    if not (la and lh):
        return ''
    def preferred(p):
        clean = ROOT / 'assets' / 'teams' / 'kbo' / 'clean' / pathlib.Path(p).name
        return f'/assets/teams/kbo/clean/{clean.name}' if clean.is_file() else p
    la, lh = preferred(la), preferred(lh)
    def st(p):
        if '/kbo/clean/' in p:
            return ' style="width:auto;max-width:70%;object-fit:contain"'
        key = p.removeprefix('/assets/teams/')
        return f' style="{logo_style(key, LOGO_FIT_PLAIN).split(";width")[0]};height:{logo_size(key, LOGO_FIT_PLAIN)[1] * 100:.1f}%;width:auto"'
    marks = {'away': (la, a.away), 'home': (lh, a.home)}
    return ('<span class="an-logos">' + ''.join(f'<span><img src="{p}" alt="{esc(n)}"{st(p)} loading="lazy"></span>' for p, n in (marks[x] for x in sides(a))) + '</span>')


def an_banner(a: Article) -> str:
    """접힌 줄 위쪽에 보이는 자료사진 띠 — 직접 받은 사진(/assets/photos/)이 있을 때만."""
    if a.image.startswith('/assets/photos/') and (ROOT / a.image.lstrip('/')).is_file():
        return (f'<span class="an-media"><img class="an-banner{" sm" if photo_small(a) else ""}"{f' style="--pw:{photo_small(a)}px"' if photo_small(a) else ""} src="{esc(a.image)}" alt="{esc(a.image_alt)}" loading="lazy" decoding="async">'
                f'{an_logos(a)}</span>')
    return ''


def an_detail(a: Article) -> str:
    """펼쳤을 때 보이는 상세: 경기 숫자(stats 블록)와 SFANDOM VIEW(angle 블록), 전문 링크."""
    stats, view_title, view = [], 'SFANDOM VIEW', ''
    m = re.search(r'::: stats\n(.*?)\n:::', a.body, re.S)
    if m:
        for line in m.group(1).splitlines():
            if '|' in line:
                v, l = [x.strip() for x in line.split('|', 1)]
                stats.append((v, l))
    m = re.search(r'::: angle ([^\n]*)\n(.*?)\n:::', a.body, re.S)
    if m:
        view_title, view = m.group(1).strip() or view_title, re.sub(r'\s+', ' ', m.group(2)).strip()
    items = ''.join(f'<li><b>{esc(v)}</b><span>{esc(l)}</span></li>' for v, l in stats)
    ph = ''
    if a.image.startswith('/assets/photos/') and (ROOT / a.image.lstrip('/')).is_file():  # 직접 받은 자료사진만(3일 보관) — 홈에서도 펼치면 보이게
        ph = f'<span class="an-media"><span class="an-photo{" sm" if photo_small(a) else ""}" role="img" aria-label="{esc(a.image_alt)}" style="background-image:url({esc(a.image)})"></span>{an_logos(a)}</span>'
    return (f'<div class="an-open">{ph}<ul class="an-stats">{items}</ul>'
            f'<p class="an-view"><b>{esc(view_title)}</b>{esc(view)}</p>{an_vote(a)}'
            f'<div class="an-links"><a class="an-read" href="{a.url}">분석 전문 읽기 →</a>{an_recap_link(a)}</div></div>')


def game_result(a: Article):
    """분석 글에 연결된 경기의 진행 상태. 글의 game(스냅샷 id)로 ESPN·NPB 스냅샷에서, 없으면 results.json(수동)에서 찾는다.
    반환: {'status','away','home','verdict'} 또는 None. verdict는 pick이 있고 경기가 끝났을 때만 'hit'/'miss'."""
    res = None
    gid = getattr(a, 'game', '')
    if gid:
        for lg in game_snapshot().get('leagues', {}).values():
            for g in lg.get('games', []):
                if g.get('id') == gid:
                    res = {'status': g.get('status'), 'away': g.get('away_score'), 'home': g.get('home_score')}
    if res is None:
        try:
            m = json.loads((CONTENT / 'results.json').read_text(encoding='utf-8')).get(a.file[:-3])
        except (OSError, ValueError):
            m = None
        if isinstance(m, dict):
            res = {'status': m.get('status', 'final'), 'away': m.get('away'), 'home': m.get('home'), 'reason': m.get('reason', '')}
    if not res or res['status'] not in ('live', 'final'):
        return None
    if not all(isinstance(res[k], int) for k in ('away', 'home')):
        return None
    res['verdict'] = ''
    res.setdefault('reason', '')
    pick = getattr(a, 'pick', '')
    if pick == 'draw' and res['status'] == 'final':
        res['verdict'] = 'hit' if res['away'] == res['home'] else 'miss'
    elif pick in ('away', 'home') and res['status'] == 'final' and getattr(a, 'spread', ''):
        # spread: 홈 점수에서 빼는 점수(예: 3 = 홈 −3 적용). 적용 뒤 같아지면 빗나간 것으로 센다.
        margin = res['home'] - float(a.spread) - res['away']
        res['verdict'] = 'hit' if (margin < 0 if pick == 'away' else margin > 0) else 'miss'
    elif pick in ('away', 'home') and res['status'] == 'final':
        if res['away'] == res['home']:  # 승리 방향 분석인데 무승부로 끝난 경기는 빗나간 것으로 센다(승·패 집계에서 빠지지 않게)
            res['verdict'] = 'miss'
        else:
            res['verdict'] = 'hit' if (res['away'] > res['home']) == (pick == 'away') else 'miss'
    return res


def recap_for(a: Article):
    """같은 시리즈의 결과 기사(파일명 preview → recap, 날짜 무관) 중 가장 가까운 것."""
    stem = re.sub(r'^\d{4}-\d{2}-\d{2}-', '', a.file[:-3])
    if not stem.endswith('-preview'):
        return None
    want = stem[:-len('-preview')] + '-recap'
    hit = [b for b in ARTICLES if re.sub(r'^\d{4}-\d{2}-\d{2}-', '', b.file[:-3]) == want]
    return hit[0] if hit else None


def hit_rate():
    """pick을 남긴 분석 중 끝난 경기의 (맞힌 수, 전체)."""
    _from = (SITE.get('analysis_record_base') or {}).get('auto_from', '')
    done = [game_result(a) for a in ARTICLES if a.kind == 'analysis' and getattr(a, 'pick', '') and a.date >= _from]
    done = [r for r in done if r and r['verdict']]
    _rb = SITE.get('analysis_record_base') or {}
    return int(_rb.get('hit', 0)) + sum(r['verdict'] == 'hit' for r in done), int(_rb.get('total', 0)) + len(done)


def track_block() -> str:
    """복기 리포트의 종목별·월별 집계. 숫자는 src/content/track-record.json(src/tools/track_record.py가 results.csv에서 생성)만 쓴다.
    승/패는 '분석 성공/빗나감'과 같은 기준이고, 건수가 적을 땐 퍼센트보다 승·패를 먼저 보게 안내한다."""
    p = CONTENT / 'track-record.json'
    if not p.exists():
        return ''
    d = json.loads(p.read_text(encoding='utf-8'))

    def box(label, v):
        n = v['ok'] + v['miss']
        return (f'<div class="stat"><b>{v["ok"]}승 {v["miss"]}패</b>'
                f'<span>{esc(label)} · {n}경기 · {v["ok"] / n * 100:.1f}%</span></div>')

    boxes = ''.join(box(k, v) for k, v in d['by_sport'].items())
    boxes += ''.join(box(f'{int(k[5:])}월', v) for k, v in d['by_month'].items())
    since = d['since'][5:].replace('-', '.')
    return (f'<h2 class="sec-title" style="font-size:28px;margin:6px 0 4px">종목·월별로 모아 보면 <span class="kr">{since}부터</span></h2>'
            f'<p class="muted" style="font-size:14px;margin:0 0 12px">{since}부터는 분석 방향을 남긴 경기를 하나씩 세고 있어요. '
            f'그 전 기록은 종목 구분 없이 합계로만 남아 있어서 여기엔 넣지 않았어요. 경기 수가 적을 때는 퍼센트보다 승·패 숫자를 먼저 봐 주세요.</p>'
            f'<div class="stats" style="margin:0 0 26px">{boxes}</div>')


def an_team(name: str, league: str) -> str:
    """분석 줄의 팀 표기. 축구는 로고를 이름 앞에 붙이고, 이름과 로고가 줄바꿈에서 갈라지지 않게 묶는다."""
    if league == 'SOCCER' and soccer_badge(name):
        return f'<span style="white-space:nowrap">{soccer_badge(name)}{esc(name)}</span>'
    return esc(name)


def analysis_row(a: Article, opened: bool = False) -> str:
    away, home = getattr(a, 'away', ''), getattr(a, 'home', '')
    if not (away and home):
        raise SystemExit(f'분석 줄에 대진(away/home)이 없음: {a.file}')
    day, _, clock = (getattr(a, 'kst', '') or '').partition(' ')
    tag = a.kicker.split('·')[-1].strip() if a.kicker else a.league
    if tag.upper().startswith(a.league.upper() + ' '):
        tag = tag[len(a.league) + 1:]
    labels = ['핵심', '변수', '시선']
    rows = {k: v for k, v in (getattr(a, 'glance', None) or [])}
    cells = ''.join(f'<span class="an-cell" data-label="{k}">{esc(rows.get(k, "-"))}</span>' for k in labels)
    res = game_result(a)
    state = ''
    if res:
        mark = {'hit': ' ✔', 'miss': ' ✘'}.get(res['verdict'], '')
        label = '종료' if res['status'] == 'final' else 'LIVE'
        state = (f'<em class="an-state" data-s="{res["status"]}" data-v="{res["verdict"]}">{label} {res[sides(a)[0]]}–{res[sides(a)[1]]}{mark}</em>')
    return (f'<details class="an-item" data-final="{1 if res and res["status"] == "final" else 0}" data-teams="{esc(away)}|{esc(home)}"{" open" if opened else ""}><summary class="an-row">{an_banner(a)}'
            f'<span class="an-time"><b>{esc(clock or "-")}</b><small>{esc(day)} {esc(a.league)}</small>{state}</span>'
            f'<span class="an-match"><span class="an-names"><small>{esc(tag)}</small>'
            f'<span class="an-teams">{an_team(team_pair(a)[0], a.league)} <i>VS</i> {an_team(team_pair(a)[1], a.league)}</span></span></span>'
            f'{cells}<span class="an-go" aria-hidden="true">+</span></summary>{an_detail(a)}</details>')


# 오늘 축구 — 홈 가로 카드 줄 (편집부 일정표. 배당·확률 표기 없음, 킥오프는 한국시간)
SOCCER_TODAY = {
    'label': '11.01 (일) 새벽',
    'until': '2026-11-01T06:00:00+09:00',  # 이 시각(한국시간)이 지나면 홈에서 자동으로 내림. 새 일정은 label·matches·until 을 함께 갱신
    'matches': [
        ('00:00', '프리미어리그', 'premier-league/manchester-city.png', '맨시티', 'premier-league/brighton-hove-albion.png', '브라이튼'),
        ('02:00', '세리에 A', 'serie-a/udinese-calcio.png', '우디네세', 'serie-a/as-roma.png', '로마'),
        ('02:30', '분데스리가', 'bundesliga/bayern-munich.png', '바이에른', 'bundesliga/borussia-dortmund.png', '도르트문트'),
        ('02:30', '라리가', 'la-liga/real-betis-balompie.png', '베티스', 'la-liga/malaga-cf.png', '말라가'),
        ('02:30', '프리미어리그', 'premier-league/tottenham-hotspur.png', '토트넘', 'premier-league/crystal-palace.png', '팰리스'),
        ('04:45', '세리에 A', 'serie-a/ac-milan.png', '밀란', 'serie-a/inter-milan.png', '인테르'),
        ('05:00', '라리가', 'la-liga/fc-barcelona.png', '바르셀로나', 'la-liga/deportivo-alaves.png', '알라베스'),
    ],
}


# 팀 로고 파일마다 안쪽 투명 여백·가로세로 비율이 달라 그대로 쓰면 크기가 들쭉날쭉하다(야구·농구·축구 공통).
# src/measure_logos.py 가 파일에서 실제 그림 영역을 실측해 logo_boxes.json 에 저장해 두며(원본은 수정하지 않음),
# 화면에서는 이 값으로 모든 로고를 같은 기준으로 맞춘다. 키는 assets/teams/ 아래 상대 경로.
try:
    LOGO_BOXES = json.loads((CONTENT / 'logo_boxes.json').read_text(encoding='utf-8'))
except Exception:
    LOGO_BOXES = {}


def logo_box(key: str) -> tuple:
    """((위·오른쪽·아래·왼쪽 투명 여백 %), 그림 가로/세로 비율). 실측값이 없으면 여백 없음·정사각으로 본다."""
    v = LOGO_BOXES.get(key)
    return (tuple(v[:4]), v[4]) if v else ((0, 0, 0, 0), 1.0)


# (기준 크기, 한 변 최대, 대각선 최대) — 상자 한 변을 1로 본 비율. 가로·세로 비율이 달라도 눈에 보이는 크기가 비슷하도록
# 가로세로의 기하평균을 맞추고, 상자(원형 배지 등)를 넘지 않게 제한한다.
LOGO_FIT_BADGE = (0.66, 0.80, 0.92)  # 홈 '오늘 SOCCER' 원형 배지
LOGO_FIT_PLAIN = (0.80, 1.0, 0.0)  # 글 안 대진·분석 목록·홈 카드: 눈에 보이는 면적(가로×세로)을 같게 맞추되 긴 변은 칸의 96% 이내, 가운데 정렬
LOGO_FIT_NBA = (0.88, 1.0, 0.0)  # NBA 로고(홈 일정·NBA 허브·글 머리): PLAIN과 같은 면적 통일 방식. NBA 칸은 작아서 기본 크기만 조금 키웠다(2026-11-08)


try:  # 글자 위주의 가로로 긴 로고(레이커스 등)는 로고별 배율을 따로 보관 (src/content/logo_scale.json)
    LOGO_SCALE = {k: v for k, v in json.loads((CONTENT / 'logo_scale.json').read_text(encoding='utf-8')).items() if not k.startswith('_')}
except Exception:
    LOGO_SCALE = {}


def logo_size(key: str, fit: tuple) -> tuple:
    """상자 한 변을 1로 했을 때 보여 줄 (가로, 세로)."""
    _, asp = logo_box(key)
    g, cap, diag = fit
    w, h = g * math.sqrt(asp), g / math.sqrt(asp)
    # Apply the optical scale, then clamp to the approved square/circular slot.
    m = LOGO_SCALE.get(key, LOGO_SCALE.get(key[:-4] + '.png', 1.0) if key.endswith('.svg') else 1.0)
    w, h = w * m, h * m
    k = min(1.0, cap / w, cap / h)
    if diag:
        k = min(k, diag / math.hypot(w, h))
    return w * k, h * k


def logo_style(key: str, fit: tuple) -> str:
    inset, _ = logo_box(key)
    w, h = logo_size(key, fit)
    return f'object-view-box:inset({" ".join(f"{v:g}%" for v in inset)});width:{w * 100:.1f}%;height:{h * 100:.1f}%'


def soccer_logo_style(rel: str, fit: tuple) -> str:
    return logo_style(soccer_logo_url(rel).removeprefix('/assets/teams/'), fit)


HOME_HIDE_MLB = True  # 홈에서만 MLB 노출 숨김 (False면 복원). /mlb/ 등 다른 페이지는 그대로
SHOW_HOME_SOCCER = True  # 홈 '오늘 SOCCER' 노출 스위치 (False면 홈에서만 숨김, 데이터·함수·CSS는 보존)


def soccer_today_active() -> bool:
    """SOCCER_TODAY['until'](한국시간) 이전일 때만 홈에 노출. 값이 없으면 항상 노출."""
    until = SOCCER_TODAY.get('until')
    if not until:
        return True
    return dt.datetime.now(dt.timezone.utc) < dt.datetime.fromisoformat(until)


SOCCER_LINKS = {}
for _a in ARTICLES:
    _m = {'monza-cagliari-20261019': '몬자', 'parma-torino-20261019': '파르마', 'tottenham-coventry-20261019': '토트넘', 'getafe-rayo-20261019': '헤타페', 'mancity-brighton-20261031': '맨시티', 'udinese-roma-20261031': '우디네세', 'bayern-dortmund-20261031': '바이에른', 'betis-malaga-20261031': '베티스', 'tottenham-palace-20261031': '토트넘', 'milan-inter-20261031': '밀란', 'barcelona-alaves-20261031': '바르셀로나'}
    if getattr(_a, 'slug', '') in _m:
        SOCCER_LINKS[_m[_a.slug]] = _a.url


def soccer_today() -> str:
    def logo(rel, name):
        return (f'<span class="sc-team"><span class="sc-logo"><img src="{soccer_logo_url(rel)}" alt="{esc(name)}" '
                f'style="{soccer_logo_style(rel, LOGO_FIT_BADGE)}" width="64" height="64" loading="lazy" decoding="async"></span><b>{esc(name)}</b></span>')
    cards = ''.join(
        f'<a class="sc-card" role="listitem" href="{SOCCER_LINKS.get(h, "/analysis/")}" aria-label="{esc(h)} 대 {esc(a)} {t} 킥오프, 분석 보기">'
        f'<span class="sc-tag">{esc(lg)} · {t} KST</span>'
        f'<span class="sc-vs">{logo(hl, h)}<i>VS</i>{logo(al, a)}</span>'
        f'</a>'
        for t, lg, hl, h, al, a in SOCCER_TODAY['matches'])
    return (f'<section class="wrap sec" id="today-soccer" aria-labelledby="tsTitle">'
            f'<div class="sec-head"><h2 class="sec-title" id="tsTitle">오늘 <span class="outline">SOCCER</span> '
            f'<span class="kr">{SOCCER_TODAY["label"]} {len(SOCCER_TODAY["matches"])}경기</span></h2>'
            f'</div>'
            f'<div class="sc-rail" role="list" tabindex="0" aria-label="오늘 축구 경기, 좌우로 넘겨 보기">{cards}</div>'
            f'<p class="sc-hint">옆으로 밀어서 전체 경기 보기 · 킥오프는 한국시간 · 확정 라인업 발표 후 분석에 반영</p></section>')


# KBO 로고 파일은 흰 배경이 그림에 구워져 있고 여백이 제각각이다. 파일은 건드리지 않고, 실제 그림 영역만 측정해 둔 값(src/content/kbo_art_boxes.json)으로 맞춘다.
try:
    KBO_ART = {k: (tuple(v[:4]), v[4]) for k, v in json.loads((CONTENT / 'kbo_art_boxes.json').read_text(encoding='utf-8')).items()}
except Exception:
    KBO_ART = {}


KBL_LOGOS = {'삼성': 'basketball/2026-27/kbl/seoul-samsung.png', '소노': 'basketball/2026-27/kbl/goyang-sono.png', 'KCC': 'basketball/2026-27/kbl/busan-kcc.png', '모비스': 'basketball/2026-27/kbl/ulsan-hyundai-mobis.png', 'LG': 'basketball/2026-27/kbl/changwon-lg.png', 'SK': 'basketball/2026-27/kbl/seoul-sk.png', 'DB': 'basketball/2026-27/kbl/wonju-db.png', 'KT': 'basketball/2026-27/kbl/suwon-kt.png', '정관장': 'basketball/2026-27/kbl/anyang-jung-kwan-jang.png', '가스공사': 'basketball/2026-27/kbl/daegu-kogas.png'}  # 홈 분석 카드용 KBL 로고(저장소 보관본, 짧은 팀명 기준)


try:  # 여자농구(WKBL)·남녀배구(KOVO_M/KOVO_W)·NPB 팀 이름 → 로고 (src/content/team_logos.json)
    TEAM_LOGOS = {lg: {re.sub(r'\s+', '', k).upper(): v for k, v in m.items()} for lg, m in json.loads((CONTENT / 'team_logos.json').read_text(encoding='utf-8')).items() if not lg.startswith('_')}
except Exception:
    TEAM_LOGOS = {}


def team_logo_rel(lg: str, name: str) -> str:
    """리그(WKBL·KOVO_M·KOVO_W·NPB)와 팀 이름으로 assets/teams/ 아래 로고 경로를 찾는다(공백·대소문자 무시). 없으면 빈 문자열."""
    m = TEAM_LOGOS.get((lg or '').upper(), {})
    key = re.sub(r'\s+', '', name or '').upper()
    return m.get(key, '')


def square_logo(rel: str, name: str) -> str:
    """정사각 칸 안에 가로세로 비율과 상관없이 같은 면적으로 보이게 맞춘 로고(KBL·KBO와 같은 방식)."""
    st = logo_style(rel, (0.98, 1.0, 0.0))
    label = name
    sport = sport_of('kbl' if 'kbl' in rel else 'wkbl' if 'wkbl' in rel else 'kovo_m' if '/men/' in rel else 'kovo_w' if '/women/' in rel else 'npb' if rel.startswith('npb/') else '')
    return (f'<span class="tlogo-wrap lg kbo" data-team="{esc(label)}" data-sport="{esc(sport)}"><img class="tlogo" src="/assets/teams/{rel}" alt="{esc(label)}" '
            f'style="{st}" width="72" height="72" loading="lazy" decoding="async"></span>')


def ta_mark(a: Article, name: str) -> str:
    """홈 분석 카드용 팀 로고. 로고 파일이 없으면 이름 앞 3글자 칩."""
    lg = getattr(a, 'league', '')
    if lg == 'SOCCER' and soccer_badge(name):
        return soccer_badge(name, 'lg')
    if lg in ('NHL', 'NFL') and pro_badge(lg, name):
        return pro_badge(lg, name, 'lg')
    if lg == 'NBA' and nba_abbr(name):
        return badge(nba_abbr(name), team_color(nba_abbr(name), 'nba'), 'lg', league='nba')
    if lg in ('NBA', 'MLB') and (ROOT / 'assets' / 'teams' / lg.lower() / f'{name.lower()}.svg').exists():
        return badge(name, team_color(name, lg.lower()), 'lg', league=lg.lower())
    if lg == 'KBL' and name in KBL_LOGOS:
        return square_logo(KBL_LOGOS[name], name)
    if lg == 'KBO' and kbo_logo(name):
        p = kbo_logo(name)
        # Prefer transparent, locally prepared KIA/Samsung crests.
        clean = ROOT / 'assets' / 'teams' / 'kbo' / 'clean' / pathlib.Path(p).name
        if clean.is_file():
            return (f'<span class="tlogo-wrap lg kbo"><img class="tlogo" src="/assets/teams/kbo/clean/{clean.name}" '
                    f'alt="{esc(name)}" style="width:100%;height:100%;object-fit:contain;object-position:center" '
                    f'width="72" height="72" loading="lazy" decoding="async"></span>')
        kkey = p.removeprefix('/assets/teams/')
        inset, asp = KBO_ART.get(kkey) or logo_box(kkey)
        g = 0.98  # 가로세로 비율이 달라도 보이는 면적을 같게 맞추되, 긴 변은 칸 안에 가득(100%) 채운다
        w, h = g * math.sqrt(asp), g / math.sqrt(asp)
        k = min(1.0, 1.0 / max(w, h))
        st = f'object-view-box:inset({" ".join(f"{v:g}%" for v in inset)});width:{w * k * 100:.1f}%;height:{h * k * 100:.1f}%'
        return (f'<span class="tlogo-wrap lg kbo"><img class="tlogo" src="{p}" alt="{esc(name)}" '
                f'style="{st}" width="40" height="40" loading="lazy" decoding="async"></span>')
    if lg == 'TENNIS':  # 선수는 로고가 없고 카드에 이름이 따로 보이므로 첫 글자만 둔다
        return f'<span class="tchip lg" style="--c:#444" title="{esc(name)}">{esc(name[:1])}</span>'
    if lg.upper() in TEAM_LOGOS and team_logo_rel(lg, name):
        return square_logo(team_logo_rel(lg, name), name)
    return f'<span class="tchip lg" style="--c:#444" title="{esc(name)}">{esc(name[:3].upper())}</span>'


def ta_when(a: Article) -> str:
    day, _, clock = (getattr(a, 'kst', '') or '').partition(' ')
    # 결과 기사는 front matter ended: true 로 카드 시간 표기만 '종료'로 바꾼다(홈 선정 순서는 kst 값 그대로 유지)
    return f'{day} 종료' if clock == 'final' or getattr(a, 'ended', False) else f'{day} {clock}'.strip()


def ta_side(a: Article, side: str) -> str:
    """홈 큰 분석 카드의 한쪽 팀: 로고 + 팀 이름. 분석 방향은 겉에 드러내지 않고 글 안에서만 보여 준다."""
    name = getattr(a, side, '')
    return (f'<span class="ta-side">{ta_mark(a, name)}'
            f'<b>{esc(name)}</b><em class="ph" aria-hidden="true">&nbsp;</em></span>')


def ta_board(picks: list) -> str:
    """홈 분석 구역: 큰 카드 1개 + 옆에 클릭해서 들어가는 항목 4개."""
    def key(a):
        return dict(getattr(a, 'glance', None) or []).get('핵심', '')
    feat, rest = picks[0], picks[1:5]
    photo = (f'<img class="ta-feat-img" src="{esc(feat.image)}" alt="{esc(feat.image_alt)}" loading="lazy" decoding="async">'
             if feat.image.startswith('/assets/photos/') and (ROOT / feat.image.lstrip('/')).is_file() else '')
    big = (f'<a class="ta-feat" href="{feat.url}">{photo}'
           f'<span class="ta-stage">{ta_side(feat, sides(feat)[0])}<i>VS</i>{ta_side(feat, sides(feat)[1])}</span>'
           f'<span class="ta-meta"><em>{esc(feat.league)}</em><time>{esc(ta_when(feat))}</time></span>'
           f'<b class="ta-title">{esc(feat.title)}</b>'
           + (f'<span class="ta-key"><small>핵심</small>{esc(key(feat))}</span>' if key(feat) else '')
           + '<span class="ta-go">분석 읽기 →</span></a>')
    items = ''.join(
        f'<a class="ta-item" href="{a.url}"><span class="ta-pair">{ta_mark(a, team_pair(a)[0])}{ta_mark(a, team_pair(a)[1])}</span>'
        f'<span class="ta-tx"><span class="ta-meta"><em>{esc(a.league)}</em><time>{esc(ta_when(a))}</time></span>'
        f'<b>{esc(a.title)}</b>'
        + (f'<small>{esc(key(a))}</small>' if key(a) else '')
        + '</span><span class="ta-arrow" aria-hidden="true">→</span></a>'
        for a in rest)
    return f'<div class="ta-wrap">{big}<div class="ta-list">{items}</div></div>'


NBA_KO = dict(zip(
    'ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS'.split(),
    '애틀랜타 보스턴 브루클린 샬럿 시카고 클리블랜드 댈러스 덴버 디트로이트 골든스테이트 휴스턴 인디애나 클리퍼스 레이커스 멤피스 마이애미 밀워키 미네소타 뉴올리언스 뉴욕 오클라호마시티 올랜도 필라델피아 피닉스 포틀랜드 새크라멘토 샌안토니오 토론토 유타 워싱턴'.split()))
TA_PICKS: list = []


def mobile_home() -> str:
    """휴대폰 홈(760px 이하)의 분석 → 토론. 매거진은 기존 칸을 CSS로 카드처럼 보여 준다. 모두 옆으로 넘겨 보는 짧은 구성."""
    def ko(a, name):
        return NBA_KO.get(nba_abbr(name) or '', name) if a.league == 'NBA' else name
    cards = ''
    for a in TA_PICKS[:3]:
        left, right = team_pair(a)
        gl = dict(getattr(a, 'glance', None) or [])  # 글 머리말의 핵심·변수 한 줄(이미 올라간 글의 확인된 내용만 그대로 보여 준다)
        key = ''.join(f'<span><b>{k}</b>{esc(gl[k])}</span>' for k in ('핵심', '변수') if gl.get(k))
        key = f'<span class="m-key">{key}</span>' if key else ''
        cards += (f'<a class="m-an" href="{a.url}"><span class="m-meta"><em>{esc(a.league)}</em><time>{esc(ta_when(a))}</time></span>'
                  f'<span class="m-vs"><span>{ta_mark(a, left)}<b>{esc(ko(a, left))}</b></span><i>VS</i>'
                  f'<span>{ta_mark(a, right)}<b>{esc(ko(a, right))}</b></span></span><strong>{esc(a.title)}</strong>{key}</a>')
    talk = ''
    if TA_PICKS:
        a = TA_PICKS[0]
        left, right = team_pair(a)
        q = '인상 깊었던 장면은?' if (getattr(a, 'kst', '') or '').endswith('final') else '눈여겨볼 선수는?'
        talk = (f'<a class="m-talk" href="/community/#write"><span><small>토론 · {esc(ko(a, left))} vs {esc(ko(a, right))}</small>'
                f'<b>{q}</b></span><em>한마디</em></a>')
    hit, total = hit_rate()
    rate = f'<u data-rate>{hit}/{total} · {hit / total * 100:.1f}%</u>' if total else ''
    return (f'<div class="m-home"><div class="m-head"><h2>오늘의 분석{rate}</h2><a href="/analysis/">전체 →</a></div>'
            f'<div class="m-row">{cards}</div>{talk}</div>')


def today_analysis() -> str:
    """Keep the approved morning edition and surface newer analysis on home."""
    ed_latest = max(EDITIONS, default='')
    pool = sorted([a for a in ARTICLES if a.kind == 'analysis' and getattr(a, 'away', '') and getattr(a, 'home', '')],
                  key=lambda a: (a.date, getattr(a, 'priority', 0)), reverse=True)
    pool = [a for a in pool if not getattr(a, 'hide_home', False)]  # front matter hide_home: true → 홈 분석 줄에서만 내림(글·목록은 유지)
    if not pool:
        raise SystemExit('홈 분석 줄에 쓸 분석 글(away/home 포함)이 없음')
    def start_kst(a):
        m = re.match(r'(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})', getattr(a, 'kst', '') or '')
        if not m:
            return None
        year = kst_year(a.date, m[1])
        return dt.datetime(year, int(m[1]), int(m[2]), int(m[3]), int(m[4]), tzinfo=dt.timezone(dt.timedelta(hours=9)))
    now_kst = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    live_specials = []  # 오늘(또는 이후) 날짜로 묶인 특집 — 홈에 경기 전부를 보여 준다
    for f in SPECIALS.get('features', []):
        sday, spicks = special_picks(f)
        if spicks and sday >= now_kst.date().isoformat():
            # 같은 날 종료된 특집 경기 프리뷰를 홈에서 계속 재노출하지 않는다.
            spicks = [a for a in spicks if (start_kst(a) and start_kst(a) >= now_kst - dt.timedelta(hours=1))
                      or (start_kst(a) is None and sday > now_kst.date().isoformat())]
            if spicks:
                live_specials.append((f, sday, spicks))
    in_special = {a.file for _, _, ps in live_specials for a in ps}
    if any(a.file not in in_special for a in pool):  # 특집 경기는 아래 특집 블록에 있으므로 위 3칸에서는 겹치지 않게 뺀다
        pool = [a for a in pool if a.file not in in_special]
    upcoming = sorted([a for a in pool if start_kst(a) and start_kst(a) >= now_kst - dt.timedelta(hours=1)], key=lambda a: (not getattr(a, 'pick', ''), start_kst(a)))
    # 픽이 있는 글을 먼저 보여 준다
    # 예정 경기를 먼저, 모자라면 가장 최근 분석으로 채워 항상 4편(큰 카드 1 + 옆 3)을 보여 준다.
    rest = [a for a in pool if a not in upcoming]
    is_final = lambda a: (getattr(a, 'kst', '') or '').endswith('final')
    prev_, fin_ = [a for a in rest if not is_final(a)], [a for a in rest if is_final(a)]
    # 프리뷰 3편 + 가장 최근 종료 복기 1편(맨 아래) 순서 — 큰 카드는 가장 새 프리뷰
    picks = (upcoming[:5] + prev_[:4] + fin_[:1] + prev_[4:] + fin_[1:])[:5]
    display_date = start_kst(upcoming[0]).date().isoformat() if upcoming else now_kst.date().isoformat()
    all_href = '/analysis/'
    all_label = '최신 분석 전체 →'
    header_sub = f'{display_date.replace("-", ".")} 경기 분석' if upcoming else '최근 경기 분석'

    hit, total = hit_rate()
    rate = f'<span data-rate title="경기 전에 남긴 분석 방향과 실제 결과를 맞춘 기록이에요 · 무승부로 끝나도 승리 방향 분석은 빗나감으로 세요 · 집계 기준은 복기 리포트에서 볼 수 있어요">예측 {hit}/{total} · {hit / total * 100:.1f}%</span>' if total else ''
    # 직접 받은 자료사진이 있는 글(오늘의 메인 특집)을 맨 위로 — 모든 줄은 접어 두고 사진 띠만 보이게
    picks = sorted(picks, key=lambda a: not (a.image.startswith('/assets/photos/') and (ROOT / a.image.lstrip('/')).is_file()))
    head = ('<div class="an-head" aria-hidden="true"><span>KST</span><span>MATCHUP</span>'
            '<span>핵심</span><span>변수</span><span>시선</span><span></span></div>')
    board = ta_board(picks)
    TA_PICKS[:] = picks
    special_blocks = ''.join(
        f'<div class="sec-head" style="margin-top:40px"><h2 class="sec-title">{esc(f["title_a"])} <span class="outline">{esc(f["title_b"])}</span> '
        f'<span class="kr">{esc(f["kr"])} {len(ps)}경기</span></h2><a class="more" href="/special/{f["id"]}/">특집 전체 →</a></div>'
        f'<div class="an-board">{head}{"".join(analysis_row(a, False) for a in ps)}</div>'
        for f, _, ps in live_specials)
    # 모닝 에디션 카드는 오늘(한국시간) 에디션일 때만 홈에 둔다 — 지난 에디션은 홈에서 내림(에디션 페이지·목록은 유지)
    show_edition = bool(ed_latest) and ed_latest >= now_kst.date().isoformat()
    edition_card = (f'<a class="review-link" href="/news/morning/{ed_latest}/">'
                    f'<span class="display" style="font-size:24px">MORNING EDITION</span>'
                    f'<span class="muted" style="font-size:14px">{ed_latest.replace("-", ".")} 에디션 · 전체 읽기 →</span></a>') if show_edition else ''
    foot_style = '' if show_edition else ' style="grid-template-columns:1fr"'
    return (f'<section class="wrap sec" id="today-analysis" aria-labelledby="taTitle">'
            f'<div class="sec-head"><h2 class="sec-title" id="taTitle">'
            f'SFANDOM <span class="outline">ANALYSIS</span> '
            f'<span class="kr" data-kst-head="{" ".join(start_kst(a).isoformat() for a in upcoming)}">{esc(header_sub)}</span>{rate}</h2>'
            f'<a class="more" href="{all_href}">{all_label}</a></div>'
            f'<div class="an-my" data-my hidden><b>MY TEAM</b><span data-my-chips></span></div>'
            f'{board}'
            f'{special_blocks}'
            f'<p class="sc-hint">궁금한 점은 쪽지나 댓글로 편하게 남겨 주세요 · 킥오프는 한국시간 · 라인업이 확정되면 다시 반영할게요</p>'
            f'<div class="ta-foot"{foot_style}><a class="review-link" href="/analysis/review/">'
            f'<span class="display" style="font-size:24px">REVIEW <span class="accent">/</span> 복기 리포트</span>'
            f'<span class="muted" style="font-size:14px">결과와 우리 분석을 솔직하게 맞춰 봤어요</span></a>'
            f'{edition_card}</div></section>')

def talk_icon(size: int = 15) -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg>')


def list_item(a: Article, h: str = 'h2', home: bool = False) -> str:
    # 사진이 없는 글은 사진칸(자리표시 타일)을 아예 두지 않고, 대진이 있으면 글자로 'A VS B'만 적는다.
    if a.image:
        media, cls, vs = home_thumb(a, pc_only=not home), 'li', ''
    else:
        media, cls = '', 'li no-thumb'
        away, home = team_pair(a)
        vs = f'<span class="li-vs">{esc(away)} <i>VS</i> {esc(home)}</span>' if away and home else ''
        if a.league == 'SOCCER' and all(SOCCER_LOGOS.get(n.upper().strip(), '').startswith(('euro/', '네이션스리그/')) for n in (away, home)):
            vs = f'<span class="li-vs">{soccer_badge(away)} {esc(away)} <i>VS</i> {soccer_badge(home)} {esc(home)}</span>' 
    return (f'<a class="{cls}" href="{a.url}">{media}<div><span class="tag red">{esc(a.section)} · {esc({"KOVO_M": "남자배구", "KOVO_W": "여자배구"}.get(a.league, a.league))}</span>{vs}'
            + (f'<{h} class="li-brief">{esc(a.brief)}</{h}>' if getattr(a, 'brief', '') else f'<{h}>{esc(a.headline)}</{h}><p>{esc(a.excerpt)}</p>') +
            f'<span class="foot"><time datetime="{a.date}">{a.date_dot}</time><span class="talk">{talk_icon()}토론</span></span></div></a>')


def mag_card(a: Article) -> str:
    return (f'<a class="mag lift" href="{a.url}">{thumb(a)}<div class="body"><span class="tag red">{esc(a.kicker or a.section)}</span>'
            f'<h3>{esc(a.headline)}</h3><p>{esc(a.excerpt)}</p><span class="tag">{a.date_dot}</span></div></a>')


def crumbs(items: list[tuple[str, str]], home: str = 'HOME', home_href: str = '/') -> str:
    parts = [f'<a href="{home_href}">{esc(home)}</a>']
    for label, url in items:
        parts.append('<span aria-hidden="true">/</span>')
        parts.append(f'<a href="{url}">{esc(label)}</a>' if url else f'<span>{esc(label)}</span>')
    return f'<nav class="crumbs" aria-label="현재 위치">{"".join(parts)}</nav>'


def breadcrumb_ld(items: list[tuple[str, str]]) -> dict:
    lst = [{'@type': 'ListItem', 'position': 1, 'name': 'HOME', 'item': BASE + '/'}]
    for i, (label, url) in enumerate(items, start=2):
        e = {'@type': 'ListItem', 'position': i, 'name': label}
        if url:
            e['item'] = BASE + url
        lst.append(e)
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': lst}


def collection_ld(name: str, path: str, description: str = '', about: dict | None = None) -> dict:
    """목록 페이지용 CollectionPage. 확인된 이름·주소·설명만 넣는다."""
    data = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': name,
            'url': BASE + path, 'inLanguage': 'ko-KR', 'isPartOf': {'@id': f'{BASE}/#website'}}
    if description:
        data['description'] = description
    if about:
        data['about'] = about
    return data


def seo_title(a) -> str:
    """검색 결과용 <title>. 보이는 제목(H1)은 그대로 두고, 분석 글은 헤드라인만 쓴다.
    layout()이 ' | SFANDOM'을 붙이므로 맞대결을 다시 넣지 않는다."""
    if a.kind != 'analysis':
        return a.headline
    return a.title.rstrip(',. ')


VENUE_DATA = json.loads((SRC / 'venues.json').read_text(encoding='utf-8'))


def venue_catalog_name(name: str) -> str:
    """ESPN 표기처럼 대소문자만 다른 경기장 이름도 확인된 주소록 키로 맞춘다."""
    if not isinstance(name, str) or not name:
        return ''
    venues = VENUE_DATA['venues']
    if name in venues:
        return name
    aliases = VENUE_DATA.get('aliases') or {}
    mapped = aliases.get(name) or aliases.get(name.casefold())
    if mapped in venues:
        return mapped
    folded = {k.casefold(): k for k in venues}
    return folded.get(name.casefold(), '')


def event_place(start, home, away, venue_name=''):
    """KST 경기별 장소를 우선한다. 중립 경기 때문에 홈팀만으로 추정하지 않는다."""
    key = f'{start.date()} {home} vs {away}'
    name = venue_catalog_name(VENUE_DATA['fixtures'].get(key) or venue_name)
    address = VENUE_DATA['venues'].get(name) if name else None
    if not address or not all(address.get(k) for k in ('streetAddress', 'addressLocality', 'addressCountry')):
        print(f'경기장 확인 필요: {key}', file=sys.stderr)
        return None
    return {'@type': 'Place', 'name': name, 'address': {'@type': 'PostalAddress', **address}}


def venue_line(event):
    if not event:
        return ''
    place = event['location']
    address = place['address']
    detail = ' · '.join(address[k] for k in ('addressLocality', 'streetAddress'))
    return f'<p class="sub">경기장 · {esc(place["name"])} · {esc(detail)}</p>\n    '


def kst_year(date: str, month) -> int:
    """글 날짜와 경기 달로 경기 연도를 정한다. 12월 말에 올린 1월 경기는 다음 해로 본다."""
    return int(date[:4]) + (1 if int(date[5:7]) >= 11 and int(month) <= 2 else 0)


def game_event_ld(a) -> dict:
    """분석 글이 다루는 경기(SportsEvent). 경기장이 확인된 경우에만 표시한다."""
    home, away = getattr(a, 'home', ''), getattr(a, 'away', '')
    start = art_start(a)
    if not (home and away and start):
        return {}
    place = event_place(start, home, away, getattr(a, 'venue_name', ''))
    if not place:
        return {}
    home_name, away_name = canonical_team(a.league, home) or home, canonical_team(a.league, away) or away
    return {'@type': 'SportsEvent', 'location': place, 'name': f'{home_name} vs {away_name}',
            'sport': SCHEMA_SPORT.get(a.league, a.league),
            'startDate': start.isoformat(),
            'homeTeam': {'@type': 'SportsTeam', 'name': home_name},
            'awayTeam': {'@type': 'SportsTeam', 'name': away_name}}


NAV = [('NEWS', '/news/'), ('NBA', '/nba/'), ('MLB', '/mlb/'), ('ANALYSIS', '/analysis/'),
       ('MAGAZINE', '/magazine/'), ('FAN BOARD', '/community/')]
NAV_TITLE = {'/analysis/': '스포츠 분석', '/magazine/': '스포츠 매거진', '/community/': '스포츠 커뮤니티'}
ANALYSIS_TABS = [('전체', '/analysis/'), ('NBA', '/analysis/nba/'), ('축구', '/analysis/soccer/'),
                 ('KBL', '/analysis/kbl/'), ('WKBL', '/analysis/wkbl/'), ('V리그 남자', '/analysis/kovo_m/'),
                 ('V리그 여자', '/analysis/kovo_w/'), ('MLB', '/analysis/mlb/'), ('NHL', '/analysis/nhl/'),
                 ('NFL', '/analysis/nfl/'), ('복기 리포트', '/analysis/review/')]
LEAGUE_HUBS = [
    {'key': 'NBA', 'slug': 'nba', 'label': 'NBA',
     'title': 'NBA 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'NBA <span class="accent">ANALYSIS</span>',
     'lede': '새 시즌 주요 경기를 경기 전 구도 중심으로 정리한 NBA 프리뷰.',
     'desc': 'NBA 2026-27 정규시즌 경기 프리뷰와 분석을 한국시간 기준으로 모았어요. 두 팀 성적, 상대 전적, 최근 경기력, 동기부여를 경기마다 정리해요.'},
    {'key': 'SOCCER', 'slug': 'soccer', 'label': '축구',
     'title': '축구 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': '축구 <span class="accent">ANALYSIS</span>',
     'lede': '유럽 5대 리그와 챔피언스리그 등 축구 경기를 한국시간 기준으로 정리한 프리뷰.',
     'desc': '축구 경기 분석과 프리뷰. 최근 경기력, 상대 전적, 일정 데이터를 바탕으로 경기 전 흐름을 정리합니다.'},
    {'key': 'KBL', 'slug': 'kbl', 'label': 'KBL',
     'title': 'KBL 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'KBL <span class="accent">ANALYSIS</span>',
     'lede': 'KBL 주요 경기를 최근 흐름과 맞대결 중심으로 정리한 프리뷰.',
     'desc': 'KBL 경기 분석과 프리뷰. 최근 경기력과 상대 전적, 한국시간 일정을 바탕으로 경기 전 흐름을 정리합니다.'},
    {'key': 'WKBL', 'slug': 'wkbl', 'label': 'WKBL',
     'title': 'WKBL 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'WKBL <span class="accent">ANALYSIS</span>',
     'lede': 'WKBL 주요 경기를 최근 흐름과 맞대결 중심으로 정리한 프리뷰.',
     'desc': 'WKBL 경기 분석과 프리뷰. 최근 경기력과 상대 전적, 한국시간 일정을 바탕으로 경기 전 흐름을 정리합니다.'},
    {'key': 'KOVO_M', 'slug': 'kovo_m', 'label': 'V리그 남자',
     'title': '남자배구 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'V리그 남자 <span class="accent">ANALYSIS</span>',
     'lede': 'V리그 남자부 주요 경기를 최근 흐름 중심으로 정리한 프리뷰.',
     'desc': 'V리그 남자부 경기 분석과 프리뷰. 최근 경기력과 상대 전적, 한국시간 일정을 바탕으로 정리합니다.'},
    {'key': 'KOVO_W', 'slug': 'kovo_w', 'label': 'V리그 여자',
     'title': '여자배구 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'V리그 여자 <span class="accent">ANALYSIS</span>',
     'lede': 'V리그 여자부 주요 경기를 최근 흐름 중심으로 정리한 프리뷰.',
     'desc': 'V리그 여자부 경기 분석과 프리뷰. 최근 경기력과 상대 전적, 한국시간 일정을 바탕으로 정리합니다.'},
    {'key': 'MLB', 'slug': 'mlb', 'label': 'MLB',
     'title': 'MLB 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'MLB <span class="accent">ANALYSIS</span>',
     'lede': '선발 매치업과 순위 경쟁을 중심으로 본 MLB 경기 프리뷰.',
     'desc': 'MLB 경기 프리뷰와 분석을 한국시간 기준으로 모았어요. 선발 매치업, 최근 흐름, 순위 경쟁을 경기마다 정리해요.'},
    {'key': 'NHL', 'slug': 'nhl', 'label': 'NHL',
     'title': 'NHL 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'NHL <span class="accent">ANALYSIS</span>',
     'lede': 'NHL 아이스하키 경기를 한국시간 기준으로 정리한 프리뷰.',
     'desc': 'NHL 아이스하키 경기 분석과 프리뷰. 확인한 기록과 한국시간 일정을 바탕으로 정리해요.'},
    {'key': 'NFL', 'slug': 'nfl', 'label': 'NFL',
     'title': 'NFL 경기 분석·프리뷰 | 스포츠 분석 - SFANDOM',
     'h1': 'NFL <span class="accent">ANALYSIS</span>',
     'lede': 'NFL 미식축구 경기를 한국시간 기준으로 정리한 프리뷰.',
     'desc': 'NFL 미식축구 경기 분석과 프리뷰. 확인한 기록과 한국시간 일정을 바탕으로 정리해요.'},
]
HOME_TITLE = 'SFANDOM 스팬덤 | 스포츠 분석·스포츠 커뮤니티·스포츠 매거진'
HOME_DESC = 'SFANDOM(스팬덤)은 NBA·KBL·축구·MLB 스포츠 분석을 제공하는 스포츠 커뮤니티이자 스포츠 매거진입니다. 경기 프리뷰, 데이터 인사이트, 팬 토론을 한곳에서 만나보세요.'
ANALYSIS_TITLE = '스포츠 분석 | NBA·KBL·축구·MLB 경기 분석 - SFANDOM'
ANALYSIS_DESC = 'NBA, KBL, WKBL, 축구, MLB 스포츠 분석. 최근 경기력, 라인업, 상대 전적, 일정 데이터를 바탕으로 경기 전 프리뷰와 경기 후 리뷰를 정리합니다.'
MAGAZINE_TITLE = '스포츠 매거진 | 숫자로 읽는 스포츠 이야기 - SFANDOM'
MAGAZINE_DESC = 'SFANDOM 스포츠 매거진. KBL·WKBL·축구·NBA 경기를 데이터와 이야기로 깊게 읽는 주간 스포츠 매거진입니다.'
COMMUNITY_TITLE = '스포츠 커뮤니티 | SFANDOM 팬 게시판'
COMMUNITY_DESC = '가입 없이 참여하는 스포츠 커뮤니티. NBA·KBL·축구·야구 팬들이 경기 분석과 이야기를 나누는 SFANDOM 팬 게시판입니다.'
EN_TITLE = 'SFANDOM | Sports Analysis, Sports Community & Sports Magazine'
EN_DESC = 'SFANDOM is a sports analysis, sports community and sports magazine covering soccer, basketball, baseball, volleyball, ice hockey and American football.'
CUR = ' aria-current="page"'
EXT = ' target="_blank" rel="noopener"'
HOT = ' class="hot"'


NAV_EN = [('SOCCER', '/en/soccer/'), ('NBA', '/en/nba/'), ('MLB', '/en/mlb/'),
          ('NHL', '/en/nhl/'), ('NFL', '/en/nfl/'), ('ANALYSIS', '/en/analysis/')]


def header(active: str, lang: str = 'ko') -> str:
    items = NAV_EN if lang == 'en' else NAV
    nav = ''.join(
        f'<a href="{u}"{CUR if active == u else ""}{HOT if lang != "en" and l == "NBA" and active != u else ""}'
        f'{f" title=\"{esc(NAV_TITLE[u])}\"" if lang != "en" and u in NAV_TITLE else ""}>{l}</a>'
        for l, u in items)
    skip = 'Skip to content' if lang == 'en' else '본문 바로가기'
    home_href = '/en/' if lang == 'en' else '/'
    home_label = 'SFANDOM home' if lang == 'en' else 'SFANDOM 홈'
    search_label = 'Search' if lang == 'en' else '검색'
    search_ph = 'Find a team, player or match' if lang == 'en' else '팀, 선수, 경기로 찾기'
    nav_label = 'Main menu' if lang == 'en' else '주 메뉴'
    return f'''<a class="skip" href="#main">{skip}</a>
<header class="site-header">
  <div class="wrap header-in">
    <a class="logo" href="{home_href}" aria-label="{home_label}"><img src="/assets/brand/sfandom-logo.svg" alt="SFANDOM" width="183" height="46"></a>
    <span class="motto">{esc(SITE['motto'])}</span>
    <span class="mini-social"><a href="https://www.instagram.com/sportsfandom/" target="_blank" rel="noopener" aria-label="인스타그램 @sportsfandom"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none"/></svg></a><a href="https://www.threads.com/@sportsfandom" target="_blank" rel="noopener" aria-label="스레드 @sportsfandom"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M16 8v5a3 3 0 0 0 6 0v-1a10 10 0 1 0-4 8"/></svg></a></span>
    <nav class="nav" aria-label="{nav_label}">{nav}</nav>
    <span class="spacer"></span>
    <button type="button" class="icon-btn" id="searchBtn" aria-label="{search_label}" aria-controls="searchBar" aria-expanded="false"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg></button>
    <a class="all-btn" href="/sitemap/"{CUR if active == "/sitemap/" else ""}>SITEMAP</a>
  </div>
  <div class="search-bar" id="searchBar" data-panel hidden><div class="wrap"><form action="/search/" role="search"><label class="sr-only" for="q">{search_label}</label><input id="q" name="q" type="search" placeholder="{search_ph}" autocomplete="off"><button class="pill" type="submit">{search_label}</button></form></div></div>
</header>'''


def footer(lang: str = 'ko') -> str:
    weekly_link = '<a href="/weekly/">주간 베스트</a>' if WEEKLY_DIR.exists() and any(WEEKLY_DIR.glob('*.json')) else ''
    socials = ''.join(f'<a href="{s["url"]}" target="_blank" rel="noopener">{s["label"]}</a>' for s in SITE['socials'])
    if lang == 'en':
        return f'''<footer class="site-footer">
  <div class="wrap">
    <div class="m-foot"><a class="f-logo" href="/en/" aria-label="SFANDOM home"><img class="f-pc" src="/assets/brand/sfandom-logo.svg" alt="SFANDOM" width="128" height="32" loading="lazy"><span class="f-mob"><img src="/assets/brand/sfandom-icon-192.png" alt="" width="40" height="40" loading="lazy"><b>SFANDOM</b></span></a><a class="m-ask" href="/contact/">Contact</a><p>Read sport through data, and share it with fans.</p><a class="m-privacy" href="/privacy/">Privacy</a></div>
    <div class="footer-in">
      <div><a class="logo f-logo" href="/en/" aria-label="SFANDOM home"><img class="f-pc" src="/assets/brand/sfandom-logo.svg" alt="SFANDOM" width="223" height="56" loading="lazy"><span class="f-mob"><img src="/assets/brand/sfandom-icon-192.png" alt="" width="40" height="40" loading="lazy"><b>SFANDOM</b></span></a>
        <p>{esc(SITE['motto'])} — <a href="/contact/">Contact</a></p>
        <p>SFANDOM is a sports media site for information and fan discussion. It does not operate or broker games that involve money.</p></div>
      <div class="footer-right">
        <div class="socials">{socials}</div>
        <nav class="footer-links" aria-label="Footer"><a href="/en/analysis/">Sports Analysis</a><a href="/community/">Sports Community</a><a href="/magazine/">Sports Magazine</a><a href="/">한국어</a><a href="/about/">About</a><a href="/contact/">Contact</a><a href="/privacy/">Privacy</a><a href="/ads-cookies/">Ads and cookies</a><a href="/terms/">Terms</a><a href="/legal/">Legal notice</a></nav>
      </div>
    </div>
    <div class="copy"><span>© 2026 SFANDOM. ALL RIGHTS RESERVED.</span><span>Sources · official league and club records</span></div>
  </div>
</footer>'''
    return f'''<footer class="site-footer">
  <div class="wrap">
    <div class="m-foot"><a class="f-logo" href="/" aria-label="SFANDOM 홈"><img class="f-pc" src="/assets/brand/sfandom-logo.svg" alt="SFANDOM" width="128" height="32" loading="lazy"><span class="f-mob"><img src="/assets/brand/sfandom-icon-192.png" alt="" width="40" height="40" loading="lazy"><b>SFANDOM</b></span></a><a class="m-ask" href="/contact/">문의하기</a><p>스포츠를 데이터로 읽고, 팬과 함께 나눠요.</p><a class="m-privacy" href="/privacy/">개인정보처리방침</a></div>
    <div class="footer-in">
      <div><a class="logo f-logo" href="/" aria-label="SFANDOM 홈"><img class="f-pc" src="/assets/brand/sfandom-logo.svg" alt="SFANDOM" width="223" height="56" loading="lazy"><span class="f-mob"><img src="/assets/brand/sfandom-icon-192.png" alt="" width="40" height="40" loading="lazy"><b>SFANDOM</b></span></a>
        <p>{esc(SITE['motto'])} — <a href="/contact/">문의하기</a></p>
        <p>SFANDOM은 스포츠 정보와 팬 토론을 위한 미디어입니다. 금전이 걸린 게임을 운영·중개하지 않습니다.</p></div>
      <div class="footer-right">
        <div class="socials">{socials}</div>
        <nav class="footer-links" aria-label="하단 메뉴"><a href="/analysis/">스포츠 분석</a><a href="/community/">스포츠 커뮤니티</a><a href="/magazine/">스포츠 매거진</a><a href="/en/">English</a><a href="/about/">소개</a><a href="/contact/">문의</a><a href="/privacy/">개인정보처리방침</a><a href="/ads-cookies/">광고·쿠키 고지</a><a href="/terms/">이용약관</a>{weekly_link}<a href="/feed/" class="footer-subscribe"><span aria-hidden="true">🔔</span> 내 팀 구독</a><a href="/rules/">커뮤니티 규칙</a><a href="/legal/">법률고지</a></nav>
      </div>
    </div>
    <div class="copy"><span>© 2026 SFANDOM. ALL RIGHTS RESERVED.</span><span>기록 출처 · 각 리그·구단 공식 자료</span></div>
  </div>
</footer>'''


def meta_clip(text: str, limit: int = 150) -> str:
    """검색 결과·공유 미리보기용 설명문: 150자 안쪽으로, 가능하면 문장 끝에서 끊는다."""
    t = re.sub(r'\s+', ' ', text or '').strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    ends = [m.end() for m in re.finditer(r'(?:다|요|\.|!|\?)(?=\s|$)', cut) if m.end() >= 60]
    if ends:
        return cut[:ends[-1]].strip()
    return cut[:cut.rfind(' ')].rstrip(' ,·') + '…' if ' ' in cut[40:] else cut.rstrip() + '…'


def mint_sections(path: str) -> str:
    # The existing schedule, article selection and community links remain authoritative.
    banner = {
        '/news/': ('ODI WORLD CUP 2027', '당신이 응원하는<br>스타는 누구인가요?', 'cricket'),
        '/news/morning/': ('MORNING', '아침에 읽는 경기 소식', ''),
        '/nba/': ('REGULAR SEASON', '다음 경기,<br>어디 볼까?', ''),
        '/community/': ('QUICK TALK', '오늘 경기,<br>어땠어?', 'pink')
    }
    parts = []
    if path in banner:
        title, line, color = banner[path]
        action = ''
        if path == '/community/':
            action = '<a href="#write">한 줄 쓰기 ＋</a>'
        elif path == '/nba/':
            action = '<a href="/games/">경기 전체 →</a>'
        elif path == '/news/':
            action = '<a href="#cricket">크리켓 스타 보기 ↓</a>'
        parts.append(f'<div class="mint-banner {color}"><small>{title}</small><strong>{line}</strong>{action}</div>')
    if path == '/nba/':
        games = ''.join(nba_home_story(g) for g in nba_home_games())
        league = game_snapshot().get('leagues', {}).get('NBA', {})
        done = sorted([g for g in league.get('games', []) if g.get('status') == 'final'],
                      key=lambda g: g.get('start_kst', ''), reverse=True)[:6]
        checked = league.get('checked_at', '')
        cards = ''.join(game_card(g, checked_at=checked) for g in done)
        parts.append('<div class="mint-links"><a href="#mint-games">경기</a><a href="/analysis/nba/">분석</a><a href="#magazine">매거진</a></div>')
        parts.append(f'<div id="mint-games"><h2>경기 일정 · KST</h2><div class="mint-rail" data-kst-rail="5">{games}</div></div>')
        if cards:
            parts.append(f'<h2>최근 종료 경기</h2><div class="mint-results">{cards}</div>')
    if path == '/community/':
        parts.append('<div class="mint-links"><a href="#mint-talk">경기방</a><a href="#mint-quick">한 줄 평</a><a href="/weekly/">주간 베스트</a><a href="#mint-channels">채널</a></div>')
        parts.append('<div id="mint-talk">' + game_threads_wide() + '</div>')
    if path == '/analysis/':
        hit, total = hit_rate()
        if total:
            parts.append(f'<a class="mint-rate" href="/analysis/review/"><span>누적 분석 성공률<br>{hit} / {total}경기　·　복기 보기 ›</span><b>{hit / total * 100:.1f}%</b></a>')
        parts.append(mobile_home())
    if path == '/news/morning/':
        dest, label = ('/news/', '‹ 전체 뉴스')
        parts.append(f'<div class="mint-links"><a href="{dest}">{label}</a><button type="button" id="mint-saved">♡　보관함</button></div>')
    return '<div class="mint-only mint-intro" hidden>' + ''.join(parts) + '</div>' if parts else ''


def ga_measurement_id() -> str:
    return str((SITE.get('analytics') or {}).get('measurement_id') or '').strip()


def ga_page_meta(path: str, lang: str) -> dict:
    """페이지마다 GA4에 붙일 언어·섹션·리그. /en/ 만 page_lang=en 이고 나머지는 ko."""
    page_lang = 'en' if lang == 'en' or path == '/en/' or path.startswith('/en/') else 'ko'
    art = ARTICLE_BY_URL.get(path)
    league = ''
    if art:
        section = {'news': 'news', 'analysis': 'analysis', 'magazine': 'magazine'}.get(art.kind, 'other')
        content_type = 'article'
        league = str(art.league or '').strip().lower()
    elif path in ('/', '/en/'):
        section, content_type = 'home', 'home'
    elif path.startswith('/nba/') or path.startswith('/en/nba/') or path.startswith('/en/basketball/'):
        section, content_type, league = 'nba', 'hub', 'nba'
    elif path.startswith('/mlb/') or path.startswith('/en/mlb/') or path.startswith('/en/baseball/') or path.startswith('/special/'):
        section, content_type, league = 'mlb', 'hub', 'mlb'
    elif path.startswith('/nhl/') or path.startswith('/en/nhl/'):
        section, content_type, league = 'nhl', 'hub', 'nhl'
    elif path.startswith('/nfl/') or path.startswith('/en/nfl/'):
        section, content_type, league = 'nfl', 'hub', 'nfl'
    elif path.startswith('/en/soccer/'):
        section, content_type, league = 'soccer', 'hub', 'soccer'
    elif path.startswith('/en/volleyball/'):
        section, content_type, league = 'volleyball', 'hub', 'kovo_m'
    elif path.startswith('/news/'):
        section = 'news'
        content_type = 'list' if path in ('/news/', '/news/morning/') else 'article'
    elif path.startswith('/analysis/') or path == '/en/analysis/':
        section = 'analysis'
        m = re.match(r'^/analysis/([a-z0-9_]+)/', path)
        league = m.group(1) if m else ''
        content_type = 'list' if path in ('/analysis/', '/en/analysis/') or (m and path == f'/analysis/{m.group(1)}/') or path in ('/analysis/review/', '/analysis/reading-paths/') else 'page'
    elif path.startswith('/community/') or path.startswith('/weekly/'):
        section, content_type = 'community', 'list' if path in ('/community/', '/weekly/') else 'page'
    elif path.startswith('/games/'):
        section, content_type = 'games', 'list'
    elif path.startswith('/magazine/'):
        section, content_type = 'magazine', 'list' if path == '/magazine/' else 'article'
    elif path.startswith('/feed/'):
        section, content_type = 'feed', 'list'
    elif path.startswith('/search/'):
        section, content_type = 'search', 'page'
    elif path in ('/about/', '/contact/', '/privacy/', '/ads-cookies/', '/terms/', '/rules/', '/legal/', '/sitemap/', '/links/'):
        section, content_type = 'info', 'page'
    else:
        section, content_type = 'other', 'page'
    meta = {'page_lang': page_lang, 'content_section': section, 'content_type': content_type}
    if league:
        meta['league'] = league
    sport = sport_of(league)
    if sport:
        meta['sport'] = sport
    if art:
        team_name = article_team_name(art)
        if team_name:
            meta['team_name'] = team_name
    return meta


def ga_head(path: str, lang: str) -> str:
    mid = ga_measurement_id()
    if not re.fullmatch(r'G-[A-Z0-9]+', mid):
        return ''
    meta = ga_page_meta(path, lang)
    return (
        '<!-- Google tag (gtag.js) -->\n'
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={esc(mid)}"></script>\n'
        '<script>\n'
        'window.dataLayer=window.dataLayer||[];\n'
        'function gtag(){dataLayer.push(arguments);}\n'
        "gtag('js',new Date());\n"
        f"gtag('set',{json.dumps(meta, ensure_ascii=False)});\n"
        f"gtag('config',{json.dumps(mid)},{json.dumps(meta, ensure_ascii=False)});\n"
        '</script>\n'
    )


def layout(title: str, body: str, *, path: str, description: str = '', image: str = '', ld: list | None = None,
           noindex: bool = False, active: str = '', og_type: str = 'website', lang: str = 'ko',
           clip_meta: bool = True) -> str:
    full_title = title if 'SFANDOM' in title else f'{title} | SFANDOM'
    raw_desc = description or SITE['description']
    desc = meta_clip(raw_desc) if clip_meta else re.sub(r'\s+', ' ', raw_desc).strip()
    img = image or f'{BASE}/assets/share/sfandom-social-20261209c.png'
    if img.startswith('/'):
        img = f'{BASE}{img}'  # SNS crawlers need an absolute image URL.
    social_card = img.startswith(f'{BASE}/assets/share/')  # 대표 카드 · 글별 카드 모두 1200x630 PNG
    image_hints = (
        '<meta property="og:image:type" content="image/png">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        if social_card else ''
    )
    html_lang = 'en' if lang == 'en' else 'ko'
    ga_meta = ga_page_meta(path, html_lang)
    cfg = {'root': '/', 'supabase': SITE['supabase'], 'ga': ga_meta}
    ga_tag = ga_head(path, html_lang)
    ga_js = (f'<script src="/assets/js/analytics.js?v={av("/assets/js/analytics.js")}" defer></script>'
             if ga_measurement_id() else '')
    lds = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    robots = 'noindex,follow' if noindex else 'index,follow,max-image-preview:large'
    on_board = path == '/community/'
    on_article = path in ARTICLE_URLS
    thread_css = (f'<link rel="stylesheet" href="/assets/css/community-thread.css?v={VER}-v4">'
                  + (f'<link rel="stylesheet" href="/assets/css/community-admin.css?v={VER}-v1">' if on_board else '') if (on_board or on_article) else '')
    news_comments_css = (f'<link rel="stylesheet" href="/assets/css/news-comments.css?v={VER}-v3">' if on_article else '')
    thread_js = (f'<script src="/assets/js/community-thread.js?v={VER}-v6" defer></script>'
                 + (f'<script src="/assets/js/community-admin.js?v={VER}-v1" defer></script>' if on_board else '') if (on_board or on_article) else '')
    news_comments_js = (f'<script src="/assets/js/news-comments.js?v={VER}-v3" defer></script>' if on_article else '')
    vote_js = (f'<script src="/assets/js/game-vote.js?v={av("/assets/js/game-vote.js")}" defer></script><script src="/assets/js/my-team.js?v={av("/assets/js/my-team.js")}" defer></script>' if path == '/' else '')
    # 네이버 서치어드바이저 소유 확인. 홈(/)에만 넣고 다른 페이지는 그대로 둔다.
    naver_verify = ('<meta name="naver-site-verification" content="58c92f724b234d1f9d10f9176c42f91ecd53ee18" />\n'
                    if path == '/' else '')
    # Google Search Console 소유 확인. 홈(/)에만 넣고 다른 페이지는 그대로 둔다.
    google_verify = ('<meta name="google-site-verification" content="Iv2aeIsCOG_jo94agA6EJj4sx_E8UvK_UjfvsneGkYQ" />\n'
                     if path == '/' else '')
    og_locale = 'en_US' if lang == 'en' else 'ko_KR'
    hreflang = ''
    og_locale_alt = ''
    pair = intl_hubs.HREFLANG_PAIRS.get(path)
    if pair:
        ko_url, en_url = pair
        hreflang = (
            f'<link rel="alternate" hreflang="ko" href="{BASE}{ko_url}" />\n'
            f'<link rel="alternate" hreflang="en" href="{BASE}{en_url}" />\n'
            f'<link rel="alternate" hreflang="x-default" href="{BASE}{ko_url}" />\n'
        )
        og_locale_alt = f'<meta property="og:locale:alternate" content="{"ko_KR" if lang == "en" else "en_US"}">\n'
    return f'''<!doctype html>
<html lang="{html_lang}">
<head>
{ga_tag}<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
{naver_verify}{google_verify}<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">
<meta name="google-adsense-account" content="{SITE['ads']['client']}">
<meta name="theme-color" content="#0B0B0F">
<link rel="canonical" href="{BASE}{path}">
{hreflang}<link rel="alternate" type="application/rss+xml" title="SFANDOM 전체 소식" href="{BASE}/feed/all.xml">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="SFANDOM">
<meta property="og:locale" content="{og_locale}">
{og_locale_alt}<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{BASE}{path}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:image:secure_url" content="{esc(img)}">
{image_hints}<meta property="og:image:alt" content="{esc('SFANDOM 스포츠 팬 커뮤니티' if img.endswith('sfandom-social-20261209c.png') else full_title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{esc(img)}">
<meta name="twitter:title" content="{esc(full_title)}">
<meta name="twitter:description" content="{esc(desc)}">
<link rel="icon" type="image/svg+xml" href="/assets/brand/sfandom-mark.svg">
<link rel="icon" type="image/png" sizes="512x512" href="/assets/brand/sfandom-mark-512.png">
<link rel="apple-touch-icon" href="/assets/brand/sfandom-mark-180.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Single+Day&family=Noto+Sans+KR:wght@400;700&display=swap" onload="this.onload=null;this.rel='stylesheet'"><noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Single+Day&family=Noto+Sans+KR:wght@400;700&display=swap"></noscript>
{('<link rel="preload" as="image" href="/assets/main-background-m-poster.webp?v=20261227" type="image/webp" fetchpriority="high" media="(max-width:760px)">\n<link rel="preload" as="image" href="' + esc((SITE.get('hero') or {}).get('video', {}).get('poster', '')) + '" type="image/webp" fetchpriority="high" media="(min-width:761px)">' if path == '/' and (SITE.get('hero') or {}).get('video', {}).get('poster') else '')}
<link rel="stylesheet" href="/assets/css/site.css?v={av("/assets/css/site.css")}">
{('<link rel="stylesheet" href="/assets/css/brand-story.css?v=20261013-identity-polish-v2" media="screen and (min-width:761px) and (min-height:521px),screen and (min-width:761px) and (pointer:fine),screen and (min-width:761px) and (orientation:portrait)">' if path == '/' else '')}
{('<link rel="stylesheet" href="/assets/css/about-page.css?v=20261013-purpose-v1">' if path == '/about/' else '')}
{''}
{('<link rel="stylesheet" href="/assets/css/game-center.css?v=20261119-logo-xl2"' + (' media="screen and (min-width:761px) and (min-height:521px),screen and (min-width:761px) and (pointer:fine),screen and (min-width:761px) and (orientation:portrait)"' if path == '/' else '') + '>' if path in ('/', '/games/') else '')}
{(f'<link rel="stylesheet" href="/assets/css/analysis-cycle.css?v={av("/assets/css/analysis-cycle.css")}">' if path in ('/analysis/', '/analysis/review/') else '')}
{(f'<link rel="stylesheet" href="/assets/css/editorial-links.css?v={av("/assets/css/editorial-links.css")}">' if path.startswith(('/analysis/', '/news/', '/magazine/')) else '')}
{thread_css}{news_comments_css}
<link rel="stylesheet" href="/src/mint.css?v={av('/src/mint.css')}">

<script>window.SFANDOM={json.dumps(cfg, ensure_ascii=False)};</script>
{lds}
</head>
<body>
{header(active, lang)}
<main id="main" data-mint="{esc(path)}">
{mint_sections(path)}
{body}
</main>
{footer(html_lang)}
{ga_js}<script src="/assets/js/site.js?v={av("/assets/js/site.js")}" defer></script>
{thread_js}{news_comments_js}{vote_js}
<script defer src="/src/mint.js?v={av('/src/mint.js')}"></script>
</body>
</html>
'''


# ───────────────────────── 출력 ─────────────────────────
PAGES: list[dict] = []   # sitemap / search 용


# 본문이 얇은 기능 페이지(문의·주간 베스트)는 noindex + 사이트맵 제외(index=False). 내용이 충분해지면 두 곳을 되돌립니다.
def write(url: str, html_text: str, *, index: bool = True, lastmod: str = TODAY, search: dict | None = None):
    target = ROOT / url.lstrip('/') / 'index.html' if url.endswith('/') else ROOT / url.lstrip('/')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html_text, encoding='utf-8')
    if index:
        PAGES.append({'url': url, 'lastmod': lastmod})
    if search:
        SEARCH.append(search)


SEARCH: list[dict] = []


def org_ld() -> dict:
    return {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Organization', '@id': f'{BASE}/#organization', 'name': 'SFANDOM', 'alternateName': '스팬덤', 'url': BASE + '/',
         'logo': {'@type': 'ImageObject', 'url': f'{BASE}/assets/brand/sfandom-mark-512.png'},
         'sameAs': [s['url'] for s in SITE['socials']]},
        {'@type': 'WebSite', '@id': f'{BASE}/#website', 'url': BASE + '/', 'name': 'SFANDOM', 'inLanguage': 'ko-KR',
         'publisher': {'@id': f'{BASE}/#organization'},
         'potentialAction': {'@type': 'SearchAction', 'target': f'{BASE}/search/?q={{q}}', 'query-input': 'required name=q'}}]}


# ───────────────────────── 팬 보드 공통 조각 ─────────────────────────
CHANNELS = ['NBA', 'MLB', 'NEWS', '분석 토론', '직관 후기', '자유']   # 글 제목 앞 [채널] 머리말로 구분 (게시판 저장소는 그대로)


def channel_chips() -> str:
    chips = '<a href="/community/" data-ch="">전체</a>' + ''.join(f'<a href="/community/?ch={quote(c)}" data-ch="{esc(c)}">{esc(c)}</a>' for c in CHANNELS)
    return f'<nav class="chips" aria-label="채널" data-chips>{chips}</nav>'


def fan_topics(limit: int = 3) -> str:
    """FAN ZONE 아래쪽 콘텐츠: 오늘 경기(없으면 최근 분석) 기준 토론 주제 카드. 예측·결과 단정 없이 질문만 던진다."""
    kst = dt.timezone(dt.timedelta(hours=9))
    now = dt.datetime.now(kst)
    def start(a):
        m = re.match(r'(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})', getattr(a, 'kst', '') or '')
        return dt.datetime(kst_year(a.date, m[1]), int(m[1]), int(m[2]), int(m[3]), int(m[4]), tzinfo=kst) if m else None
    pool = [a for a in ARTICLES if a.kind == 'analysis' and getattr(a, 'away', '') and getattr(a, 'home', '')
            and not getattr(a, 'hide_home', False)]
    up = sorted([a for a in pool if start(a) and start(a) >= now - dt.timedelta(hours=1)], key=start)
    rec = sorted([a for a in pool if a not in up], key=lambda a: (a.date, getattr(a, 'priority', 0)), reverse=True)
    picks = (up + rec)[:limit]
    if not picks:
        return ''
    qs = ['이 경기, 가장 눈여겨볼 선수는 누구?', '승부를 가를 변수는 뭘까?', '내가 먼저 볼 포인트는?']
    qs_done = ['가장 인상 깊었던 장면은?', '이 경기의 MVP를 꼽는다면?', '다음 경기에서 달라져야 할 점은?']
    rows = ''.join(
        f'<li><a class="ft-main" href="{a.url}"><span class="ft-lg">{esc(a.league)}</span>'
        f'<span class="ft-vs">{esc(team_pair(a)[0])} <i>VS</i> {esc(team_pair(a)[1])}</span>'
        f'<span class="ft-q">{esc((qs_done if (getattr(a, 'kst', '') or '').endswith('final') else qs)[i % 3])}</span></a>'
        f'<a class="ft-go" href="/community/#write">의견 남기기 →</a></li>' for i, a in enumerate(picks))
    sub = '오늘 경기 얘기' if up else '최근 경기 얘기'
    return (f'<div class="box ft-box"><div class="ft-head"><span class="display" style="font-size:26px">TODAY&#39;S TALK</span>'
            f'<span class="muted" style="font-size:12px">{sub}, 한마디씩</span></div><ul class="ft-list">{rows}</ul></div>')


def fan_numbers_games(need: int) -> list:
    """TODAY'S NUMBERS 보충: 가장 최근 날짜에 끝난 NBA 경기에서 접전·큰 점수 차·최다 득점 합계를 뽑는다(자동 갱신 스냅샷 기준)."""
    try:
        games = game_snapshot().get('leagues', {}).get('NBA', {}).get('games', [])
        names = json.loads((CONTENT / 'team-names-ko.json').read_text(encoding='utf-8')).get('NBA', {})
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    done = [g for g in games if g.get('status') == 'final' and isinstance(g.get('away_score'), int) and isinstance(g.get('home_score'), int)]
    if not done:
        return []
    day = max(str(g.get('start_kst', ''))[:10] for g in done)
    done = [g for g in done if str(g.get('start_kst', ''))[:10] == day]
    nm = lambda ab: names.get(ab, ab)
    def line(g):
        return f'<em>{esc(g["home"])} <i>VS</i> {esc(g["away"])}</em>'
    def row(g, head, sub):
        small = f'NBA · {day[5:].replace("-", ".")}'
        return f'<li><a href="/nba/"><small>{esc(small)}</small><b>{esc(head)}</b><span>{esc(sub)}</span>{line(g)}</a></li>'
    margin = lambda g: abs(g['away_score'] - g['home_score'])
    total = lambda g: g['away_score'] + g['home_score']
    win = lambda g: nm(g['home'] if g['home_score'] > g['away_score'] else g['away'])
    ga = lambda w: w + ('이' if (ord(w[-1]) - 0xAC00) % 28 else '가') if '가' <= w[-1] <= '힣' else w + '가'
    picks, used = [], set()
    def take(g, head, sub):
        if g is not None and id(g) not in used:
            used.add(id(g)); picks.append(row(g, head, sub))
    close = min(done, key=lambda g: (margin(g), -total(g)))
    take(close, f'{margin(close)}점 차 접전', f'{ga(win(close))} 끝까지 버텼어요')
    big = max(done, key=lambda g: (margin(g), total(g)))
    take(big, f'{margin(big)}점 차 대승', f'{ga(win(big))} 크게 앞서갔어요')
    high = max(done, key=lambda g: (total(g), margin(g)))
    take(high, f'합계 {total(high)}점', '이날 두 팀 점수를 합치면 제일 많아요')
    low = min(done, key=lambda g: (total(g), margin(g)))
    take(low, f'합계 {total(low)}점', '이날 합계가 가장 낮았어요')
    return picks[:need]


def fan_numbers(limit: int = 8) -> str:
    """FAN ZONE 왼쪽 칸 콘텐츠: 최근 끝난 경기 복기글의 '::: stats' 숫자를 모아 보여 준다. 줄 수는 site.js가 옆 칸 높이에 맞춰 줄인다."""
    def finished(a):  # 끝난 경기의 복기·결과 기사만 (분석글은 final/ended, 뉴스는 recap 기사)
        if getattr(a, 'hide_home', False) or not re.search(r'::: stats\n', a.body):
            return False
        if a.kind == 'analysis':
            return (getattr(a, 'kst', '') or '').endswith('final') or bool(getattr(a, 'ended', False))
        return a.kind == 'news' and 'recap' in a.slug
    ranked = sorted([a for a in ARTICLES if finished(a)], key=lambda a: (a.date, getattr(a, 'priority', 0)), reverse=True)
    pool, per_league = [], {}
    for a in ranked:  # 최신순으로 고르되 한 리그가 칸을 독점하지 않게 리그당 2편까지
        if per_league.get(a.league, 0) < 2:
            pool.append(a)
            per_league[a.league] = per_league.get(a.league, 0) + 1
        if len(pool) == 6:
            break
    per = []
    for a in pool:
        m = re.search(r'::: stats\n(.*?)\n:::', a.body, re.S)
        rows = []
        for ln in (m.group(1).splitlines() if m else []):
            if '|' in ln:
                head, _, sub = ln.partition('|')
                if head.strip() and sub.strip():
                    rows.append((a, head.strip(), sub.strip()))
        per.append(rows)
    ordered = [r for i in (1, 2, 3, 0) for rows in per for r in rows[i:i + 1]]
    def match_line(a):  # 어느 경기 숫자인지 한 줄로 (away/home가 있는 기사만)
        away, home = str(getattr(a, 'away', '') or '').strip(), str(getattr(a, 'home', '') or '').strip()
        first, second = (home, away) if home_first(a) else (away, home)
        return f'<em>{esc(first)} <i>VS</i> {esc(second)}</em>' if away and home else ''
    li = [f'<li><a href="{a.url}"><small>{esc(a.league)} · {esc(a.date[5:].replace("-", "."))}</small><b>{esc(head)}</b><span>{esc(sub)}</span>{match_line(a)}</a></li>'
          for a, head, sub in ordered[:limit]]
    if len(li) < 4:  # 복기 글이 모자랄 때는 최근 끝난 NBA 경기 기록에서 숫자를 뽑아 칸을 채운다
        li += fan_numbers_games(4 - len(li))
    items = ''.join(li[:limit])
    if not items:
        return ''
    return (f'<div class="box fn-box" data-fit><span class="box-title">TODAY&#39;S NUMBERS</span><ul class="fn-list">{items}</ul>'
            f'<a class="more" href="/analysis/">분석 전체 보기 →</a></div>')


def game_threads(limit: int = 7, hide_mlb: bool = False) -> str:
    """경기 스레드: NBA 예정 경기와 MLB 챔피언십시리즈를 연결합니다."""
    rows = []
    for g in [x for x in nba_home_games() if not x.get('result')][:3]:
        tag = f'{g["away"]}@{g["home"]}'
        rows.append((f'NBA · {g["day"]}', badge(g["home"], NBA["colors"].get(g["home"], "#444"), league="nba") + '<i class="thread-vs">VS</i>' + badge(g["away"], NBA["colors"].get(g["away"], "#444"), league="nba"), tag, g['kst']))
    for d in ([] if hide_mlb else PS.get('lcs', [])):
        tag = f'{d["away"]}@{d["home"]}'
        rows.append((f'{d["league"]}CS', badge(d["home"], d["home_color"]) + '<i class="thread-vs">VS</i>' + badge(d["away"], d["away_color"]), tag, '챔피언십시리즈'))
    out = ''.join(f'<a class="gt" href="/community/?thread={quote(tag)}"><span><small>{esc(k)} · {esc(when)}</small><b class="vsline">{logos}</b></span><span class="gt-in"><span class="gt-dot"></span>입장</span></a>' for k, logos, tag, when in rows[:limit])
    return f'<div class="box"><span class="box-title">GAME THREADS · 경기 스레드</span>{out}</div>'


HOT_NBA = ('LAL', 'GSW', 'NYK', 'BOS', 'MIA', 'OKC', 'DAL', 'DEN', 'MIL', 'PHI')  # 관심이 몰리는 팀(편집 기준, 예측 아님)


def game_threads_wide() -> str:
    """홈 FAN ZONE 아래 넓은 경기 스레드: 맨 위 주요 경기 3개(빨간 표시) + 예정 경기 / 이전 경기 반반.
    주요 경기는 SFANDOM 분석글이 있는 경기를 먼저, 그다음 관심 팀이 걸린 경기 순으로 가린다."""
    snap = game_snapshot().get('leagues', {}).get('NBA', {})
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    abbr = {'NY': 'NYK', 'GS': 'GSW', 'NO': 'NOP', 'SA': 'SAS', 'UTAH': 'UTA', 'WSH': 'WAS'}
    games = []
    for x in snap.get('games', []):
        when = game_clock(x.get('start_kst', ''))
        if not when:
            continue
        games.append(dict(x, away=abbr.get(x['away'], x['away']), home=abbr.get(x['home'], x['home']), _t=when))
    ahead = sorted([g for g in games if g.get('status') in ('scheduled', 'live') and g['_t'] >= now - dt.timedelta(minutes=20)], key=lambda g: g['_t'])
    done = sorted([g for g in games if g.get('status') == 'final'], key=lambda g: g['_t'], reverse=True)
    if not ahead and not done:
        return game_threads(hide_mlb=HOME_HIDE_MLB)
    covered = {(a.away, a.home) for a in ARTICLES if a.kind == 'analysis' and a.league == 'NBA' and getattr(a, 'away', '')}
    soon = [g for g in ahead if g['_t'] <= ahead[0]['_t'] + dt.timedelta(hours=30)] if ahead else []
    def heat(g):
        return (3 if (g['away'], g['home']) in covered else 0) + (g['away'] in HOT_NBA) + (g['home'] in HOT_NBA)
    hot = sorted(sorted(soon, key=lambda g: g['_t']), key=heat, reverse=True)[:3]
    if len(hot) < 3:  # 화면 3칸이 비지 않게 그다음 예정 경기(관심 팀 먼저)로 채운다
        rest = [g for g in ahead if g not in hot]
        day = rest[0]['_t'] + dt.timedelta(hours=30) if rest else now
        hot += sorted([g for g in rest if g['_t'] <= day], key=heat, reverse=True)[:3 - len(hot)]
    hot = sorted(hot, key=lambda g: g['_t'])
    hot_ids = {id(g) for g in hot}
    logos = lambda g: (badge(g['home'], NBA['colors'].get(g['home'], '#444'), league='nba') + '<i class="thread-vs">VS</i>'
                       + badge(g['away'], NBA['colors'].get(g['away'], '#444'), league='nba'))
    stamp = lambda g: g['_t'].strftime('%m.%d') + f' ({"월화수목금토일"[g["_t"].weekday()]}) ' + g['_t'].strftime('%H:%M')
    href = lambda g: f'/community/?thread={quote(g["away"] + "@" + g["home"])}'
    hot_html = ''.join(
        f'<a class="gtw-card hot" href="{href(g)}" data-kst="{esc(g["start_kst"])}"><em class="gtw-tag">주요경기</em><small>NBA · {esc(stamp(g))}</small>'
        f'<b class="vsline">{logos(g)}</b><span class="gt-in"><span class="gt-dot"></span>입장</span></a>' for g in hot)
    def row(g, final, spare=False):
        live = '' if final else f' data-kst="{esc(g["start_kst"])}"' + (' hidden data-spare' if spare else '')
        right = (f'<span class="gtw-score">{g["home_score"]}<i>:</i>{g["away_score"]}</span>' if final
                 else '<span class="gt-in"><span class="gt-dot"></span>입장</span>')
        return (f'<a class="gtw-row" href="{href(g)}"{live}><small>{esc(stamp(g))}</small><b class="vsline">{logos(g)}</b>{right}</a>')
    up_all = [x for x in ahead if id(x) not in hot_ids]
    n = min(6, max(3, min(len(up_all), len(done))))  # 예정·이전을 같은 줄 수로 맞춰 반반
    up = ''.join(row(g, False, i >= n) for i, g in enumerate(up_all[:n + 6]))
    prev = ''.join(row(g, True) for g in done[:n])
    empty = lambda t: f'<p class="gtw-empty">{t}</p>'
    return (f'<div class="gtw-wrap"><div class="box gtw"><div class="gtw-head"><span class="box-title">GAME THREADS · 경기 스레드</span>'
            f'</div>'
            f'<h3 class="gtw-hothead"><em>HOT {len(hot)}</em> 오늘의 핫 경기</h3>'
            f'<div class="gtw-hot">{hot_html}</div>'
            f'<div class="gtw-cols"><div data-kst-rail="{n}"><h4>예정 경기</h4>{up or empty("예정된 경기가 아직 없어요.")}</div>'
            f'<div><h4>이전 경기</h4>{prev or empty("끝난 경기가 아직 없어요.")}</div></div></div></div>')


def quick_box(size: int = 4) -> str:
    return (f'<div class="box quick" data-quick data-size="{size}"><div class="quick-head"><span class="display" style="font-size:26px">QUICK TALK</span><span class="muted" style="font-size:12px">한 줄로 가볍게</span></div>'
            f'<form class="quick-form" data-quick-form novalidate><label class="sr-only" for="qt">지금 경기 한 줄 평 (최대 60자)</label>'
            f'<input class="quick-nick" name="nickname" type="text" maxlength="30" placeholder="닉네임" aria-label="닉네임" autocomplete="nickname">'
            f'<input id="qt" name="text" type="text" maxlength="60" placeholder="예: 1쿼터부터 분위기 좋네요" autocomplete="off">'
            f'<label class="hp" aria-hidden="true">website<input name="website" tabindex="-1" autocomplete="off"></label><button class="pill" type="submit">등록</button></form>'
            f'<p class="status" data-quick-status role="status"></p><div class="quick-list" data-quick-list><div class="empty">경기를 보며 떠오른 생각을 한 줄로 남겨 보세요.</div></div></div>')


def message_box() -> str:
    """홈의 'SFANDOM과 대화하기' 쪽지 칸. 문의 페이지와 같은 쪽지함(드라이브 시트)으로 들어갑니다."""
    ep = (SITE.get('contact') or {}).get('endpoint', '')
    if not ep:
        return ''
    return (f'<section class="wrap sec" id="message" aria-labelledby="msgTitle"><form class="composer msg-box" data-message data-endpoint="{esc(ep)}" novalidate>'
            f'<div class="msg-head"><h2 class="display" id="msgTitle">MESSAGE</h2><span class="kr">SFANDOM과 대화하기</span></div>'
            f'<p class="muted" style="margin:0">제보도, 제안도, 문의도 좋아요. SFANDOM에 바로 전달돼요.</p>'
            f'<div class="msg-row"><div><label class="sr-only" for="msgNick">닉네임</label><input id="msgNick" name="name" type="text" maxlength="40" placeholder="닉네임 (선택)"></div>'
            f'<div><label class="sr-only" for="msgMail">답장 받을 이메일</label><input id="msgMail" name="reply" type="email" maxlength="120" placeholder="답장 받을 이메일 (선택)" autocomplete="email"></div></div>'
            f'<label class="sr-only" for="msgBody">쪽지 내용</label><textarea id="msgBody" name="body" maxlength="1000" required placeholder="하고 싶은 이야기를 적어주세요 (최대 1,000자)"></textarea>'
            f'<label class="hp" aria-hidden="true">website<input name="website" tabindex="-1" autocomplete="off"></label>'
            f'<div class="composer-foot"><span class="status" data-message-status role="status" aria-live="polite">보내 주신 내용은 SFANDOM만 볼 수 있어요. 이메일은 답장이 필요할 때만 적어 주세요. <a href="/privacy/" class="accent">개인정보처리방침</a></span>'
            f'<button class="pill" type="submit">쪽지 보내기</button></div></form></section>')


# ───────────────────────── 홈 ─────────────────────────
def build_home():
    _mags = [a for a in ARTICLES if a.kind == 'magazine'][:3]
    home_magazine = ('<section class="wrap sec m-mag" aria-labelledby="magTitle">\n  <div class="sec-head"><h2 class="sec-title" id="magTitle">MAGAZINE<span class="accent">.</span></h2>'
                     '<a class="more" href="/magazine/">매거진 전체 →</a></div>\n  ' + home_item_list(_mags) + '\n</section>') if _mags else ''
    news = [a for a in ARTICLES if a.kind == 'news' and not (HOME_HIDE_MLB and a.league == 'MLB') and 'preseason' not in a.slug]  # 홈에서 프리시즌 기사 제외(글·목록은 유지)
    analysis = [a for a in ARTICLES if a.kind == 'analysis']
    hero = SITE['hero']
    g = BLOGS.get('google') or []
    hero_title = '<br>'.join(esc(x) for x in hero['title'].split('\n'))
    hero_text, hero_link = hero['text'], hero.get('link', '')
    hero_badge_en = hero.get("badge_en", "HOT ISSUE")
    hero_badge_kr = hero.get("badge_kr", "")
    hero_cta = "오늘 특집 읽기"
    # 이전 경기 날짜를 고정 노출하지 않도록 시즌 진행 상태를 빌드 시점에 반영한다.
    if hero.get("auto") and dt.datetime.now(dt.timezone(dt.timedelta(hours=9))) >= dt.datetime.fromisoformat(NBA["opening_kst"]):
        hero_badge_en = "NBA · 2026-27 REGULAR SEASON"
        hero_badge_kr = "오늘의 농구 소식 · 한국시간"
        hero_title = "오늘 농구, 뭐 볼까요?<br>결과도 일정도 여기 있어요"
        hero_text = "끝난 경기 점수부터 곧 시작할 경기까지, 한국시간으로 쏙 모아 뒀어요. 점수는 마지막으로 확인한 시각 기준이라 조금 늦을 수도 있어요, 너그럽게 봐주세요!"
        hero_link = "/games/"
        hero_cta = "오늘 경기 보러 가기"
    if hero.get('use_latest_google_post') and g:
        hero_title, hero_text, hero_link = esc(g[0]['title']), g[0]['summary'], g[0]['link']
    cv = SITE.get('community_video') or {}
    if cv.get('instagram_reel'):
        r = cv['instagram_reel']
        fb = (f'<video class="reel-fallback" muted loop playsinline preload="none" hidden data-src="{esc(cv["fallback_video"])}"'
              f'{(" poster=" + chr(34) + esc(cv["fallback_poster"]) + chr(34)) if cv.get("fallback_poster") else ""}></video>') if cv.get('fallback_video') else ''
        nba_media = (f'<div class="reel-fill" data-reel style="aspect-ratio:{esc(cv.get("reel_ratio", "9/16"))}"><iframe src="https://www.instagram.com/reel/{esc(r)}/embed/" title="SFANDOM 인스타그램 릴스" '
                     f'loading="lazy" scrolling="no" allowtransparency="true" allow="autoplay; encrypted-media; picture-in-picture; fullscreen"></iframe>{fb}</div>')
    else:
        nba_media = ''
    nba_band = (f'<div class="nba-band{" fill" if "reel-fill" in nba_media else ""}">{nba_media}'
                f'<div class="nba-copy"><span class="tag red">{esc(cv.get("eyebrow", ""))}</span><h3 class="display">{esc(cv.get("title", ""))}<br><span class="outline">{esc(cv.get("title2", ""))}</span></h3>'
                f'<p>{esc(cv.get("text", ""))}</p><div style="display:flex;gap:10px;flex-wrap:wrap"><a class="pill" href="/community/#write">팬 보드에서 얘기하기</a><a class="pill ghost" href="https://www.instagram.com/sportsfandom/" target="_blank" rel="noopener">인스타 팔로우 @sportsfandom</a></div></div></div>') if nba_media else ''
    v = hero.get('video') or {}
    reel_tag = ''
    art = f'<div class="hero-art" aria-hidden="true"><span>{esc(hero.get("art", ""))}</span></div>'
    if hero.get('image'):
        media = f'<img src="{esc(hero["image"])}" alt="{esc(hero["alt"])}" fetchpriority="high">'
    elif v:
        poster = f' poster="{esc(v["poster"])}"' if v.get('poster') else ''
        media = '<div class="hero-art" aria-hidden="true"></div>' + (f'<video class="hero-video" muted autoplay loop playsinline preload="metadata"{poster} aria-label="{esc(v.get("label", ""))}"'
                       f' data-src="{esc(v.get("src", ""))}"></video>'
                       '<script>(function(){var v=document.currentScript.previousElementSibling;'
                       'if(!v||v.getAttribute("src")||matchMedia("screen and (pointer:coarse) and (orientation:landscape) and (max-height:520px)").matches||matchMedia("(prefers-reduced-motion:reduce)").matches||(navigator.connection&&navigator.connection.saveData))return;'
                       'var m=matchMedia("(max-width:760px),screen and (pointer:coarse) and (orientation:landscape) and (max-height:520px)").matches;if(m)v.poster="/assets/main-background-m-poster.webp?v=20261227";'
                       'var go=function(){if(v.getAttribute("src"))return;v.preload="metadata";'
                       'v.src=m?"/assets/main-background-m.mp4?v=20261227":v.dataset.src;'
                       'v.play().catch(function(){});};'
                       'var p=v.getAttribute("poster");if(!p){requestAnimationFrame(go);return;}'
                       'var i=new Image();i.onload=i.onerror=function(){requestAnimationFrame(function(){requestAnimationFrame(go);});};i.src=p;})();</script>')
    else:
        media = art
    credit = f'<span class="hero-credit">{esc(hero["credit"])}</span>' if hero.get('credit') else ''
    home_preseason = nba_home_preseason()
    home_games = nba_home_games()
    season_started = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))) >= dt.datetime.fromisoformat(NBA["opening_kst"])
    home_heading = 'PRESEASON' if home_preseason else ('NBA SEASON' if season_started else 'TIP-OFF')
    home_status = (f'{sum(bool(g.get("result")) for g in home_games[:5])} FINAL · NEXT' if home_preseason
                   else ('LIVE SCHEDULE' if season_started else nba_dday()))
    home_cta = '프리시즌 일정' if home_preseason else ('정규시즌 일정·결과' if season_started else '개막 주간 일정')
    home_aria = 'NBA 프리시즌' if home_preseason else ('NBA 정규시즌' if season_started else 'NBA 개막 주간')
    tip = ''.join(nba_home_story(g) for g in (home_games if any(g.get('spare') for g in home_games) else home_games[:5]))
    # 지난 경기 프리뷰는 홈 뉴스에서 내리고, 기사·분석 목록에는 보존한다.
    # 신규 뉴스가 발행되면 날짜순으로 우선 노출한다.
    home_pins = []
    pin_articles = [next((a for a in ARTICLES if a.slug == slug), None) for slug in home_pins]
    pin_articles = [a for a in pin_articles if a is not None]
    stale_home_slugs = {'hanshin-dena-cs-final-game2-recap', 'lg-doosan-wildcard-game1-recap'}
    home_other = [a for a in news if a.slug not in stale_home_slugs and a.slug not in home_pins]
    newer_news = [a for a in home_other if a.date > '2026-10-23']
    home_feed = newer_news + pin_articles + [a for a in home_other if a not in newer_news]
    # 홈 뉴스는 오늘(한국시간) 날짜 글만 — 지난 뉴스는 홈에서 내리고(글·전체 목록은 유지), 오늘 글이 없으면 최신순으로 되돌린다.
    today_kst = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    # 오늘 글만 남기면 오른쪽 목록이 비어 보이므로(2026-10-23 사용자 지적), 리드 1 + 목록 4 = 5건이 되도록 최신순으로 채운다.
    _today_feed = [a for a in home_feed if a.date >= today_kst]
    _fill = [a for a in home_feed if a not in _today_feed]
    home_feed = ((_today_feed + _fill)[:5]) or home_feed
    lead = home_feed[0] if home_feed else None  # 뉴스 글이 하나도 없으면 홈 NEWS 구역을 통째로 뺀다
    rest = home_feed[1:5]
    lead_summary = (lead.subtitle or lead.excerpt) if lead else ''
    lead_label = 'LEAD'

    nl = ''.join(f'<a class="nl" href="{a.url}">{home_news_thumb(a)}<span class="t"><span class="tag">{esc(a.league)} · {a.date_dot}</span><strong>{esc(a.headline)}</strong></span><span class="talk">{talk_icon()}토론</span></a>' for a in rest)
    # 오늘 뉴스가 모자라 오른쪽 목록이 비면(2026-12-18 사용자 지적) 오늘 이후 경기 분석 글로 채운다. 뉴스가 4건 이상 있으면 쓰이지 않는다.
    if lead and len(rest) < 4:
        _used = {a.file for a in rest} | {lead.file}
        _ana = sorted([a for a in ARTICLES if a.kind == 'analysis' and getattr(a, 'away', '') and getattr(a, 'home', '')
                       and a.date >= today_kst and not getattr(a, 'hide_home', False) and a.file not in _used],
                      key=lambda a: (a.date, getattr(a, 'priority', 0)), reverse=True)[:4 - len(rest)]
        nl += ''.join(f'<a class="nl" href="{a.url}"><span class="nl-logos">{ta_mark(a, team_pair(a)[0])}<i>VS</i>{ta_mark(a, team_pair(a)[1])}</span><span class="t"><span class="tag">ANALYSIS · {esc(a.league)} · {esc(getattr(a, "kst", "") or a.date_dot)}{" KST" if getattr(a, "kst", "") else ""}</span><strong>{esc(a.title)}</strong></span><span class="talk">{talk_icon()}토론</span></a>' for a in _ana)
    lcs_cards = ''.join(lcs_card(d) for d in PS.get('lcs', []))
    lcs_html = f'''<section class="wrap sec" id="lcs" aria-labelledby="dsTitle">
  <div class="sec-head"><h2 class="sec-title" id="dsTitle">MLB <span class="outline">POSTSEASON</span> <span class="kr">챔피언십시리즈</span></h2><a class="more" href="/special/postseason-2026/">대진표 · 전체 일정 →</a></div>
  <div class="grid-4" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr))">{lcs_cards}</div>
</section>'''
    if HOME_HIDE_MLB:
        lcs_html = ''
    news_section = (f'''<section class="wrap sec" aria-labelledby="newsTitle">
  <div class="sec-head"><h2 class="sec-title" id="newsTitle">NEWS<span class="accent">.</span> <span class="kr">오늘의 이야기, 함께 읽고 토론</span></h2><a class="more" href="/news/">뉴스 전체 →</a></div>
  <div class="news-grid">
    <a class="news-lead lift" href="{lead.url}">{home_news_thumb(lead, lead=True)}<div class="body"><span class="tag red">{esc(lead_label)} · {esc(lead.league)} · {lead.date_dot}</span><h3>{esc(lead.title)}</h3><p>{esc(lead_summary)}</p><span class="talk">{talk_icon()}읽고 함께 이야기하기 →</span></div></a>
    <div class="news-list">{nl}</div>
  </div>
</section>''') if lead else ''
    ta_html = today_analysis()
    # 홈 '오늘 SOCCER' 줄: 카드가 클릭되지 않아 일단 홈에서만 내림(삭제 아님). 다시 올리려면 True로.
    sc_html = soccer_today() if (SHOW_HOME_SOCCER and soccer_today_active()) else ''
    body = f'''
<section class="hero" aria-labelledby="heroTitle">
  <div class="hero-media">{media}</div>
  <div class="hero-shade" aria-hidden="true"></div>
  <article class="hero-copy">
    <span class="hero-badge">{esc(hero_badge_en)}<b>{esc(hero_badge_kr)}</b></span>
    <p class="hero-play" aria-label="놀러와 함께 놀아보자"><span>놀러와</span><span>함께</span><span>놀아보자</span></p>
    <h1 id="heroTitle">{hero_title}</h1>
    <p>{esc(hero_text)}</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap"><a class="pill white" href="{esc(hero_link or '/nba/')}" style="height:54px;padding:0 28px">{hero_cta if hero_link else home_cta}</a><a class="pill ghost" href="/community/#write" style="height:54px;padding:0 28px">팬 보드에서 수다 떨기</a></div>
  </article>
  {credit}{reel_tag}
  <aside class="top-stories" aria-label="{home_aria}"><h2>{home_heading} <span class="nba-dday">{home_status}</span></h2><div class="tip-rail" data-kst-rail="5">{tip}</div><a class="more top-stories-more" href="/nba/">NBA 허브 →</a></aside>
</section>

<section class="wrap seo-home" aria-label="SFANDOM 소개">
  <p class="seo-home-line">SFANDOM 스포츠 분석 · 스포츠 커뮤니티 · 스포츠 매거진</p>
  <nav class="seo-home-links" aria-label="주요 메뉴"><a href="/analysis/">스포츠 분석</a><a href="/community/">스포츠 커뮤니티</a><a href="/magazine/">스포츠 매거진</a><a href="/en/">English</a></nav>
</section>

{sc_html}

{ta_html}

{game_preview()}

{lcs_html}

{news_section}

{home_magazine}
{mobile_home()}

<section class="wrap sec" aria-labelledby="fanTitle">
  <div class="sec-head"><h2 class="sec-title" id="fanTitle">FAN ZONE<span class="accent">.</span> <span class="kr">먼저 놀고</span></h2><a class="pill" href="/community/#write">+ 글쓰기</a></div>
  {nba_band}
  {channel_chips()}
  <div class="fan-grid">
    <aside class="fan-side">
      {quick_box(4)}
      <div class="box"><span class="box-title">HOUSE RULES</span><ul class="rules"><li>욕설 · 비하 금지</li><li>도배 · 광고 링크 금지</li><li>불법 도박 사이트 홍보 금지</li><li>개인정보 올리지 않기</li></ul><a class="more" href="/rules/">커뮤니티 규칙 →</a></div>
      {fan_numbers()}
    </aside>
    <div class="fan-main" data-board data-size="5" data-board-tabs>
      <div class="sec-head" style="margin:0"><div class="board-tabs" role="tablist" aria-label="팬 보드 글 정렬"><button type="button" role="tab" data-board-tab="live" aria-selected="true">실시간</button><button type="button" role="tab" data-board-tab="today" aria-selected="false">투데이</button><button type="button" role="tab" data-board-tab="comments" aria-selected="false">댓글순</button></div><a class="more accent" href="/community/">전체 글 보기 →</a></div>
      <div data-board-list><div class="empty">팬들이 나누는 경기·선수 이야기를 여기서 만나 보세요. <a href="/community/">팬 보드에서 최신 글 보기 →</a></div></div>
      <a class="fan-write" href="/community/#write"><span class="fan-write-ph">오늘 경기, 무슨 얘기 하고 싶어요?</span><span class="pill">글쓰기</span></a>
      {fan_topics()}
    </div>
    <aside class="fan-side">
      {game_threads_wide()}
    </aside>
  </div>
</section>

<section class="wrap feed-home-wrap" aria-label="내 팀 소식 구독">
  <a class="feed-home-banner" href="/feed/">
    <span class="feed-home-icon" aria-hidden="true">🔔</span>
    <span class="feed-home-copy"><strong>MY TEAM <span>내 팀 소식 받기</span></strong><small>다저스부터 워리어스까지, 내가 좋아하는 팀의 새 글만 모아봐요.</small></span>
    <span class="feed-home-arrow" aria-hidden="true">→</span>
  </a>
</section>

{preserved_component('home-brand-story')}

{message_box()}
'''
    write('/', layout(HOME_TITLE, body, path='/', description=HOME_DESC, clip_meta=False,
                      ld=[org_ld()], active='/'))


# ───────────────────────── 글 상세 ─────────────────────────
def related(a: Article, n: int = 5) -> list[Article]:
    same = [x for x in ARTICLES if x is not a and a.edition and x.edition == a.edition]
    others = [x for x in ARTICLES if x is not a and x not in same]
    return (same + others)[:n]


# ── SFANDOM MAGAZINE: approved independent editorial layout ──
def prepare_kairo_magazine_media():
    # Keep immutable provided source bytes; generate JPEG files only when absent.
    import base64
    from io import BytesIO
    for manifest in sorted((CONTENT / 'kairo-vol001').glob('*-media.json')):
        for relative, encoded in json.loads(manifest.read_text(encoding='utf-8')).items():
            target = ROOT / relative
            if target.exists():
                continue
            from PIL import Image
            target.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(BytesIO(base64.b64decode(encoded))) as im:
                im.convert('RGB').save(target, format='JPEG', quality=90, optimize=True)


def magazine_article_ld(a: Article) -> dict:
    ld = {'@context': 'https://schema.org', '@type': 'Article',
          'headline': a.headline[:110], 'description': a.excerpt, 'datePublished': f'{a.date}T08:00:00+09:00',
          'dateModified': f'{a.date}T08:00:00+09:00', 'inLanguage': 'ko-KR', 'mainEntityOfPage': BASE + a.url,
          'author': {'@type': 'Organization', 'name': 'SFANDOM', 'url': BASE + '/about/'},
          'publisher': {'@id': f'{BASE}/#organization', '@type': 'Organization', 'name': 'SFANDOM',
                        'logo': {'@type': 'ImageObject', 'url': f'{BASE}/assets/brand/sfandom-mark-512.png'}}}
    if a.image:
        ld['image'] = [a.image if a.image.startswith('http') else f'{BASE}{a.image}']
    return ld


def build_kairo_magazine(a: Article):
    body = (CONTENT / 'kairo-vol001' / (a.kairo_story + '.html')).read_text(encoding='utf-8')
    page = layout(a.headline, body, path=a.url, description=a.excerpt, image=a.image,
                  og_type='article', active='/magazine/',
                  ld=[magazine_article_ld(a), breadcrumb_ld([('MAGAZINE', '/magazine/'), (a.title.rstrip(',.'), '')])])
    page = page.replace('</head>', '<link rel="stylesheet" href="/assets/css/kairo-magazine.css?v='
                        + av('/assets/css/kairo-magazine.css') + '"></head>', 1)
    write(a.url, page, lastmod=a.date,
          search={'u': a.url, 't': a.headline, 's': a.subtitle, 'k': a.section,
                  'd': a.date_dot, 'x': a.excerpt})


def build_mag2(a: Article):
    body = (CONTENT / 'magazine-vol002' / (a.mag2_story + '.html')).read_text(encoding='utf-8')
    page = layout(a.headline, body, path=a.url, description=a.excerpt, image=a.image,
                  og_type='article', active='/magazine/',
                  ld=[magazine_article_ld(a), breadcrumb_ld([('MAGAZINE', '/magazine/'), (a.title.rstrip(',.'), '')])])
    page = page.replace('</head>', '<link rel="stylesheet" href="/assets/css/magazine-vol002.css?v='
                        + av('/assets/css/magazine-vol002.css') + '"></head>', 1)
    write(a.url, page, lastmod=a.date,
          search={'u': a.url, 't': a.headline, 's': a.subtitle, 'k': a.section,
                  'd': a.date_dot, 'x': a.excerpt})


def build_article(a: Article):
    if a.kind == 'magazine' and getattr(a, 'mag2_story', ''):
        build_mag2(a)
        return
    if a.kind == 'magazine' and getattr(a, 'kairo_story', ''):
        build_kairo_magazine(a)
        return
    section_url = {'news': '/news/', 'analysis': '/analysis/', 'magazine': '/magazine/'}[a.kind]
    trail = [(a.section, section_url)]
    if a.kind == 'analysis' and any(h['key'] == a.league for h in LEAGUE_HUBS):  # 허브가 없는 종목(테니스)은 링크를 만들지 않는다
        trail.append((a.league, f'/analysis/{a.league.lower()}/'))
    trail.append((a.title.rstrip(',.'), ''))
    fig = ''
    if a.image:
        logo = 'logo' if a.image.endswith('.svg') or 'logo' in a.image else ''
        photo_source = getattr(a, 'photo_source', '')
        photo_license = getattr(a, 'photo_license', '')
        photo_license_url = getattr(a, 'photo_license_url', '')
        cap_txt = esc(a.credit) if a.credit.startswith('PHOTO') else esc(a.image_alt)
        if photo_source:
            cap_txt += f' · <a href="{esc(photo_source)}" target="_blank" rel="noopener noreferrer">원본 사진</a>'
        if photo_license and photo_license_url:
            cap_txt += f' · <a href="{esc(photo_license_url)}" target="_blank" rel="noopener noreferrer">{esc(photo_license)}</a>'
        cap = f'<figcaption>{cap_txt}</figcaption>'
        feature = ' dodgers-feature' if a.slug == 'dodgers-clinch-nlcs' else ''
        fallback_attr = ' onerror="this.onerror=null;this.src=\'/assets/teams/mlb/lad.svg\'"' if feature else ''
        if getattr(a, 'photo_fallback', ''):
            fallback_attr = f' onerror="this.onerror=null;this.src=\'{esc(a.photo_fallback)}\'"'
        fallback = '<div class="feature-fallback">DODGERS · NLCS</div>' if feature else ''
        fig = f'<figure class="figure {logo}{feature}{photo_cls(a)}"><img src="{esc(a.image)}" alt="{esc(a.image_alt)}" fetchpriority="high"{fallback_attr}>{fallback}{an_logos(a) if a.image.startswith('/assets/photos/') else ''}{cap}</figure>'
    verdict_html = (f'<aside class="an-verdict art-verdict" aria-label="SFANDOM 분석"><details class="verdict-reveal"><summary><b>SFANDOM 분석</b><span class="vr-hint">눌러서 보기 +</span></summary>'
                    f'<strong>{esc(a.verdict)}</strong><em>{esc(getattr(a, "verdict_sub", ""))}</em>'
                    '<p>더 자세한 내용이 궁금하시면 <a href="/contact/">쪽지</a>나 아래 댓글로 편하게 문의해 주세요.</p></details></aside>'
                    ) if a.kind in ('analysis', 'magazine') and getattr(a, 'verdict', '') else ''
    srcs = ''.join(f'<span>{esc(s["label"])}</span>' for s in a.sources if s.get('label'))
    src_html = f'<div class="sources"><strong>출처</strong>{srcs}</div>' if srcs else ''
    credit = f'<p class="credit">{esc(a.credit)}</p>' if a.credit and not a.credit.startswith('PHOTO') else ''
    rel = ''.join(f'<a href="{x.url}"><small>{esc(x.section)} · {x.date_dot}</small>{esc(x.headline)}</a>' for x in related(a))
    ed = f'<a class="more" href="/news/morning/{a.edition}/">{a.edition.replace("-", ".")} 모닝 에디션 전체 →</a>' if a.edition in EDITIONS else ''
    topic = quote(f'[토론] {a.title.rstrip(",.")}')
    anchor_title = f'[분석 토론] {a.title.rstrip(",.")[:100]}'
    is_recap = any(w in (a.kicker or '').upper() for w in ('RECAP', 'RESULT'))
    question = a.question or ('이 경기에서 가장 기억에 남는 장면은?' if is_recap else '')
    question_html = f'<p class="nc-question">{esc(question)} <small>한 줄이면 충분해요.</small></p>' if question else ''
    _abbr = {v: k for k, v in NBA_TEAM_NAMES.items()}
    _ta, _th = _abbr.get(getattr(a, 'away', '')), _abbr.get(getattr(a, 'home', ''))
    thread_cta = (f'<p class="nc-thread"><a class="pill" href="/community/?thread={quote(_ta + "@" + _th)}">{talk_icon()}{_th} vs {_ta} 경기 스레드에서 같이 이야기해요</a></p>'
                  if a.kind == 'analysis' and getattr(a, 'league', '') == 'NBA' and _ta and _th else '')
    discussion_html = f'''<section class="news-comment-box" data-news-comments data-article-path="{esc(a.url)}" data-article-kind="{'news' if a.kind == 'news' else 'article'}" data-article-title="{esc(anchor_title)}" data-question="{esc(question)}" aria-label="토론">
          <h2>이 글 이야기하기</h2>
          {question_html}{thread_cta}
          <p class="nc-intro">이 글에 남긴 댓글과 답글은 바로 아래에서 볼 수 있고, FAN BOARD에도 함께 올라가요.</p>
          <div data-discussion-mount><p class="news-comment-empty">댓글을 불러오는 중…</p></div>
          <noscript><a class="pill" href="/community/?topic={topic}#write">{talk_icon()}팬 보드에 글쓰기</a></noscript>
          <div class="nc-actions"><a class="more" href="/community/" data-news-comment-link hidden>전체 이야기에서 보기 →</a></div>
          <p class="nc-status" data-news-comment-status role="status"></p>
        </section>'''
    event = game_event_ld(a) if a.kind == 'analysis' else {}
    body = f'''
<div class="wrap">
  <header class="article-head">
    {crumbs(trail)}
    <div class="kick"><span class="chip">{esc(a.section)} · {esc(a.league)}</span><span class="tag">{esc(a.kicker)}</span></div>
    {article_h1(a)}
    {f'<p class="sub">{esc(a.subtitle)}</p>' if a.subtitle and not getattr(a, 'headline_logos', None) else ''}
    {venue_line(event)}<div class="byline"><span>글 <b>SFANDOM</b></span><time datetime="{a.date}">{a.date_dot} KST</time>{f'<span>{esc(a.meta)}</span>' if a.meta else ''}</div>
  </header>
  <div class="article-grid{' pb-readable' if a.kind == 'analysis' and str(a.date) >= READABLE_SINCE else ''}">
    <article>
      {matchup_strip(a) if not getattr(a, 'headline_logos', None) and (a.kind == 'analysis' or ((a.kind in ('news', 'magazine') and a.league == 'SOCCER' or a.kind == 'news' and a.league == 'NBA') and getattr(a, 'away', '') and getattr(a, 'home', '') and not a.image)) else ''}
      {fig}
      <div class="prose">{render_body(a)}</div>
      {verdict_html}
      {src_html}{credit}
      {editorial_related(a, EDITORIAL_PATHS, BY_KEY, esc)}
      {discussion_html}
      <div style="margin-top:24px">{ed}</div>
    </article>
    <aside class="article-aside" style="display:flex;flex-direction:column;gap:24px">
      <div class="aside-box"><h2>함께 읽기</h2>{rel}</div>
      <div class="aside-box"><h2>인스타그램</h2><a href="https://www.instagram.com/sportsfandom/" target="_blank" rel="noopener">경기 전후 핵심 한 줄과 릴스는 @sportsfandom에서 →</a></div>
    </aside>
  </div>
</div>'''
    ld = {'@context': 'https://schema.org', '@type': 'NewsArticle' if a.kind != 'magazine' else 'Article',
          'headline': a.headline[:110], 'description': a.excerpt, 'datePublished': f'{a.date}T08:00:00+09:00',
          'dateModified': f'{a.date}T08:00:00+09:00', 'inLanguage': 'ko-KR', 'mainEntityOfPage': BASE + a.url,
          'author': {'@type': 'Organization', 'name': 'SFANDOM', 'url': BASE + '/about/'},
          'publisher': {'@id': f'{BASE}/#organization', '@type': 'Organization', 'name': 'SFANDOM',
                        'logo': {'@type': 'ImageObject', 'url': f'{BASE}/assets/brand/sfandom-mark-512.png'}}}
    share = '' if is_match_card(a.__dict__) or a.image.lower().endswith('.svg') else a.image  # 대진 분석은 스코어보드 카드, 로고(SVG) 글은 글별 공유 카드가 공유 이미지 (SNS는 SVG 미리보기를 못 씀)
    if not share:  # 사진이 없는 글은 build_article_cards.py 가 만든 글별 공유 카드 사용 (없으면 대표 카드)
        card = f'/assets/share/cards/{card_name(pathlib.Path(a.file).stem, a.__dict__)}'
        share = card if (ROOT / card.lstrip('/')).exists() else ''
    if share:
        ld['image'] = [share if share.startswith('http') else f'{BASE}{share}']
    if event:
        ld['about'] = event
    team_bits = [canonical_team(a.league, getattr(a, 'home', '')), canonical_team(a.league, getattr(a, 'away', ''))]
    team_bits = [x for x in team_bits if x]
    sport_label = SCHEMA_SPORT.get(a.league, '')
    keys = [x for x in (a.league, sport_label, *team_bits) if x]
    if keys:
        ld['keywords'] = ', '.join(dict.fromkeys(keys))
    write(a.url, layout(seo_title(a), body, path=a.url, description=a.excerpt, image=share, og_type='article',
                        ld=[ld, breadcrumb_ld(trail)], active=section_url), lastmod=a.date,
          search={'u': a.url, 't': a.headline, 's': a.subtitle, 'k': a.section, 'd': a.date_dot, 'x': a.excerpt})


# ───────────────────────── 목록 ─────────────────────────
def item_list(items: list[Article], empty_note: bool = False) -> str:
    if not items and empty_note:
        return ('<div class="list"><p class="muted" style="font-size:15px;line-height:1.7">오늘의 뉴스는 아직 준비 중이에요. '
                '그동안은 <a href="/analysis/">분석</a>과 <a href="/magazine/">매거진</a>에서 새 글을 먼저 만나 보세요.</p></div>')
    return '<div class="list">' + ''.join(list_item(a) for a in items) + '</div>'


def home_item_list(items: list[Article]) -> str:
    return '<div class="list">' + ''.join(list_item(a, home=True) for a in items) + '</div>'


def featured_section() -> str:
    """NBA 허브의 특집 선수 구간 — 옆으로 넘기는 카드. 데이터는 src/content/featured.json (vol 순서대로)."""
    cards = ''.join(
        f'<a class="fp-card lift" href="/nba/featured/{esc(p["slug"])}/"><span class="fp-img"><img src="{esc(p["cover"])}" alt="{esc(p["alt"])}" loading="lazy" decoding="async"></span>'
        f'<span class="fp-body"><b class="fp-vol">VOL.{p["vol"]}</b><span class="fp-team">{esc(p["team"])}</span><span class="fp-name">{esc(p["name"])}</span>'
        f'<span class="fp-line">{esc(p["line"])}</span><span class="fp-more">READ →</span></span></a>'
        for p in FEATURED['players'])
    return (f'<section class="sec" id="featured"><div class="sec-head"><h2 class="sec-title">FEATURED <span class="outline">PLAYER</span></h2></div>'
            f'<div class="fp-rail">{cards}</div></section>')


def featured_pages():
    for p in FEATURED['players']:
        body = ''
        for blk in p['blocks']:
            if 'p' in blk:
                body += f'<p>{esc(blk["p"])}</p>'
            else:
                body += (f'<figure class="figure inline-photo"><img src="{esc(blk["img"])}" alt="{esc(blk["alt"])}" loading="lazy" decoding="async">'
                         f'<figcaption>{esc(blk["cap"])} <span class="ph-credit">PHOTO · SFANDOM 제공</span></figcaption></figure>')
        src = ' · '.join(f'<a href="{esc(s["url"])}" target="_blank" rel="noopener noreferrer">{esc(s["label"])}</a>' for s in p['sources'])
        url = f'/nba/featured/{p["slug"]}/'
        page = (page_head(f'{esc(p["name"])}<span class="accent">.</span> <span class="kr">VOL.{p["vol"]}</span>', p['line'],
                          [('NBA', '/nba/'), (f'FEATURED PLAYER VOL.{p["vol"]}', '')])
                + f'<div class="wrap sec" style="padding-top:36px;max-width:960px;margin-left:0"><div class="prose"><h2>{esc(p["headline"])}</h2>{body}'
                  f'<p class="fp-src">{esc(p["asof"])}. Sources: {src}</p></div></div>')
        write(url, layout(f'{p["name"]} — Featured Player VOL.{p["vol"]}', page, path=url, description=p['line'], image=p['cover']))


def page_head(title_html: str, lede: str, trail: list[tuple[str, str]], tabs: str = '') -> str:
    return f'<div class="wrap page-head">{crumbs(trail)}<h1>{title_html}</h1>{f"<p class=lede>{esc(lede)}</p>" if lede else ""}{tabs}</div>'


def tabs(items: list[tuple[str, str]], current: str) -> str:
    return '<nav class="tabs" aria-label="분류">' + ''.join(
        f'<a href="{u}"{CUR if u == current else ""}>{esc(l)}</a>' for l, u in items) + '</nav>'


def two_col(main: str, side_extra: str = '') -> str:
    return (f'<div class="wrap sec split-8-4" style="padding-top:32px"><div class="main">{main}</div>'
            f'<aside class="side"><div class="sticky-rail">{side_extra}</div></aside></div>')


def latest_box(exclude_kind: str | None = None) -> str:
    items = [a for a in ARTICLES if a.kind != exclude_kind][:6]
    return '<div class="aside-box" style="margin-top:24px"><h2>최신 글</h2>' + ''.join(
        f'<a href="{a.url}"><small>{a.section} · {a.date_dot}</small>{esc(a.headline)}</a>' for a in items) + '</div>'


def build_lists():
    news = [a for a in ARTICLES if a.kind == 'news']
    news_tabs = tabs([('전체 뉴스', '/news/'), ('모닝 에디션', '/news/morning/')], '/news/')
    write('/news/', layout('NEWS · 스포츠 뉴스', page_head('NEWS<span class="accent">.</span> <span class="kr">오늘의 이야기, 함께 읽고 토론</span>',
          '공식 기록으로 확인한 경기 소식. 모든 뉴스는 팬 보드 토론으로 이어집니다.', [('NEWS', '')], news_tabs)
          + two_col(item_list(news, empty_note=True) + news_tomorrow_nba() + news_kobe() + news_nadal() + news_ohtani() + news_cricket()),
          path='/news/', description='NBA 새 시즌과 MLB 포스트시즌 소식을 공식 기록을 바탕으로 정리했어요.', active='/news/',
          ld=[breadcrumb_ld([('NEWS', '/news/')])]))

    # 모닝 에디션
    eds = sorted(EDITIONS.items(), reverse=True)
    rows = []
    for d, e in eds:
        items = [BY_KEY[k] for k in e['items'] if k in BY_KEY]
        if not items:
            continue
        rows.append(f'<a class="li" href="/news/morning/{d}/">{thumb(items[0])}<div><span class="tag red">MORNING EDITION · {d.replace("-", ".")}</span>'
                    f'<h2>{esc((e.get("title", "") + " " + e.get("subtitle", "")).strip())}</h2><p>{esc(e.get("intro", ""))}</p>'
                    f'<span class="foot">{len(items)}개 글</span></div></a>')
        ebody = (page_head(f'MORNING <span class="accent">EDITION</span> <span class="kr">{d.replace("-", ".")}</span>', e.get('intro', ''),
                           [('NEWS', '/news/'), ('MORNING EDITION', '/news/morning/'), (d.replace('-', '.'), '')])
                 + two_col(f'<h2 class="sec-title" style="font-size:44px;margin-bottom:8px">{esc(e.get("title", ""))} <span class="kr">{esc(e.get("subtitle", ""))}</span></h2>'
                           + item_list(items), latest_box()))
        write(f'/news/morning/{d}/', layout(f'모닝 에디션 {d.replace("-", ".")} · {e.get("title", "")}', ebody, path=f'/news/morning/{d}/',
              description=e.get('intro', ''), active='/news/', ld=[breadcrumb_ld([('NEWS', '/news/'), ('MORNING EDITION', '/news/morning/'), (d, '')])]), lastmod=d)
    write('/news/morning/', layout('MORNING EDITION · 모닝 에디션', page_head('MORNING <span class="accent">EDITION</span>',
          '어제 경기 중 오늘까지 이야기할 만한 것만 골라 매일 아침 정리해요.', [('NEWS', '/news/'), ('MORNING EDITION', '')],
          tabs([('전체 뉴스', '/news/'), ('모닝 에디션', '/news/morning/')], '/news/morning/'))
          + two_col('<div class="list">' + ''.join(rows) + '</div>'), path='/news/morning/',
          description='SFANDOM 모닝 에디션 전체 목록', active='/news/'))

    # 매거진: 사이트 자체 글(kind: magazine)만 보여 준다. 네이버·구글 블로그 연동은 쓰지 않는다(2026-11-06).
    mags = [a for a in ARTICLES if a.kind == 'magazine']
    mag_body = (two_col(item_list(mags), latest_box('magazine')) if mags else
                '<div class="wrap sec" style="padding-top:32px"><p class="muted" style="font-size:15px">첫 매거진을 준비하고 있어요. 그동안은 <a href="/analysis/">분석</a>과 <a href="/news/">뉴스</a>에서 매일 새 글을 만나 보세요.</p></div>')
    write('/magazine/', layout(MAGAZINE_TITLE, page_head(
          '스포츠 매거진 · MAGAZINE',
          'SFANDOM이 직접 쓴 긴 글과 기획을 모아 뒀어요.',
          [('MAGAZINE', '')])
          + mag_body,
          path='/magazine/', description=MAGAZINE_DESC, clip_meta=False,
          active='/magazine/',
          ld=[collection_ld(MAGAZINE_TITLE, '/magazine/', MAGAZINE_DESC),
              breadcrumb_ld([('MAGAZINE', '/magazine/')])]))


    # 연결된 원문을 한눈에 보는 독립 페이지 · 콘텐츠는 중복 재발행하지 않습니다.
    reading_body = (page_head('EDITORIAL <span class="accent">PATHS.</span>',
        '시점과 관점이 다른 글은 하나로 합치지 않고, 이어서 읽을 수 있게 연결해 뒀어요.',
        [('ANALYSIS', '/analysis/'), ('연결 읽기', '')])
        + editorial_index(EDITORIAL_PATHS, BY_KEY, esc))
    write('/analysis/reading-paths/', layout('경기 기사 연결 읽기', reading_body,
          path='/analysis/reading-paths/', description='경기 전 프리뷰와 경기 후 복기, 따로 쓴 심층 기사를 경기별로 이어서 읽을 수 있게 모았어요.',
          active='/analysis/'))

    # 분석
    an = [a for a in ARTICLES if a.kind == 'analysis']
    method = page_fragment('method')[1]
    an_tabs = tabs(ANALYSIS_TABS, '/analysis/')
    analysis_intro = (
        '<div class="wrap seo-intro"><p>SFANDOM 스포츠 분석은 '
        '<a href="/analysis/nba/">NBA</a>, <a href="/analysis/soccer/">축구</a>, '
        '<a href="/analysis/kbl/">KBL</a>, <a href="/analysis/wkbl/">WKBL</a>, '
        '<a href="/analysis/kovo_m/">V-리그 남자</a>, <a href="/analysis/kovo_w/">V-리그 여자</a>, '
        '<a href="/analysis/mlb/">MLB</a>, <a href="/analysis/nhl/">NHL</a>, <a href="/analysis/nfl/">NFL</a> 경기를 최근 경기력과 라인업, 상대 전적, 일정 데이터로 읽고 '
        '경기 전 프리뷰와 경기 후 리뷰를 정리해요. 보고 싶은 경기는 리그 허브에서 골라 이어서 읽으면 돼요.</p></div>'
    )
    write('/analysis/', layout(ANALYSIS_TITLE, page_head('스포츠 분석 · ANALYSIS', ANALYSIS_DESC, [('ANALYSIS', '')], an_tabs)
          + f'<div class="wrap">{intl_hubs.lang_switch_html("/analysis/", "ko")}</div>'
          + analysis_intro
          + preserved_component('analysis-cycle-guide') + two_col('<h2 class="sec-title" style="font-size:44px">LATEST <span class="kr">최근 경기 프리뷰</span></h2>' + item_list(an)
                    + f'<section id="method" class="sec"><h2 class="sec-title" style="font-size:56px">METHOD <span class="kr">분석은 이렇게 만듭니다</span></h2><div class="prose">{method}</div></section>',
                    '<div class="aside-box" style="margin-top:24px"><h2>REVIEW</h2><a href="/analysis/review/">경기 전 전망과 실제 결과 기록 보기 →</a></div>'
                    + (f'<div class="aside-box" style="margin-top:24px"><h2>SPECIAL</h2>{special_links()}</div>' if special_links() else '')),
          path='/analysis/', description=ANALYSIS_DESC, clip_meta=False, active='/analysis/',
          ld=[collection_ld(ANALYSIS_TITLE, '/analysis/', ANALYSIS_DESC), breadcrumb_ld([('ANALYSIS', '/analysis/')])]))
    for hub in LEAGUE_HUBS:
        hub_path = f'/analysis/{hub["slug"]}/'
        hub_items = [a for a in an if a.league == hub['key']]
        if hub['key'] not in ('NBA', 'MLB', 'NHL', 'NFL') and not hub_items:
            continue
        write(hub_path, layout(hub['title'], page_head(hub['h1'], hub['lede'], [('ANALYSIS', '/analysis/'), (hub['label'], '')],
              tabs(ANALYSIS_TABS, hub_path))
              + two_col(item_list(hub_items) if hub_items else '<p class="muted">아직 올라온 분석 글이 없어요. 확인된 경기가 정리되면 이 자리에 프리뷰를 올릴게요.</p>', latest_box('analysis')),
              path=hub_path, description=hub['desc'], active='/analysis/',
              ld=[collection_ld(hub['title'], hub_path, hub['desc'],
                                about={'@type': 'Thing', 'name': SCHEMA_SPORT[hub['key']]} if hub['key'] in SCHEMA_SPORT else None),
                  breadcrumb_ld([('ANALYSIS', '/analysis/'), (hub['label'], hub_path)])]))
    # 자동 복기: 경기 전에 pick을 남긴 분석 중 끝난 경기를 결과와 대조해 덧붙인다(손으로 쓴 기록은 그대로 유지).
    auto_recs = []
    _af = (SITE.get('analysis_record_base') or {}).get('auto_from', '')
    for a in sorted([x for x in ARTICLES if x.kind == 'analysis' and getattr(x, 'pick', '') and x.date >= _af], key=lambda x: (x.date, x.file)):
        r = game_result(a)
        if not r or not r['verdict']:
            continue
        side = '무승부' if a.pick == 'draw' else (a.away if a.pick == 'away' else a.home)
        auto_recs.append({'no': f'#A{len(auto_recs) + 1:02d}', 'date': a.date, 'league': a.league, 'match': ' vs '.join(team_pair(a)),
                          'venue': f'{getattr(a, "kst", "")} KST', 'outlook': ('무승부 전망' if a.pick == 'draw' else f'{a.home} −{a.spread} 적용, {side} 승 전망' if getattr(a, 'spread', '') else f'{side} 우세 전망'),
                          'result': f'{team_pair(a)[0]} {r[sides(a)[0]]}–{r[sides(a)[1]]} {team_pair(a)[1]}',
                          'detail': f'경기 전에 남긴 전망과 끝난 뒤 결과를 그대로 맞춰 봤어요. 분석: {a.headline}',
                          'matched': r['verdict'] == 'hit', 'reason': '' if r['verdict'] == 'hit' else r.get('reason', '')})
    all_recs = auto_recs[::-1] + RECORDS['records']
    updated = TODAY
    recs = ''.join(f'''<div class="record"><span class="no">{r["no"]}</span><div><span class="tag red">{r["league"]} · {r["date"].replace("-", ".")} · {esc(r["venue"])}</span><h3>{esc(r["match"])}</h3>
<p>경기 전 · {esc(r["outlook"])} → 결과 · {esc(r["result"])}. {esc(r["detail"])}</p>{(f'<p class="rec-why">{esc(r["reason"])}</p>' if r.get('reason') and not r['matched'] else '')}</div><span class="verdict {"ok" if r["matched"] else "no"}">{"MATCHED" if r["matched"] else "NOT MATCHED"}</span></div>''' for r in all_recs)
    # 상단 집계는 홈 '분석 성공'과 같은 누적 기준(SFANDOM 집계 + 자동 대조)으로 맞춘다. 아래 목록은 상세 공개분만 보여준다.
    _rb = SITE.get('analysis_record_base') or {}
    cum_total = int(_rb.get('total', 0)) + len(auto_recs)
    cum_ok = int(_rb.get('hit', 0)) + sum(r['matched'] for r in auto_recs)
    if not _rb:
        cum_total, cum_ok = len(all_recs), sum(r['matched'] for r in all_recs)
    write('/analysis/review/', layout('복기 리포트 · 경기 전 전망과 결과', page_head('REVIEW <span class="accent">/</span> <span class="kr">복기 리포트</span>', RECORDS['note'],
          [('ANALYSIS', '/analysis/'), ('REVIEW', '')], tabs(ANALYSIS_TABS, '/analysis/review/'))
          + preserved_component('review-cycle-guide') + editorial_index(EDITORIAL_PATHS, BY_KEY, esc, 'before-after') + two_col(f'<div class="stats rv5" style="margin:0 0 12px"><div class="stat"><b>{cum_total}</b><span>RECORDS</span></div><div class="stat"><b>{cum_ok}</b><span>MATCHED</span></div><div class="stat"><b>{cum_total - cum_ok}</b><span>NOT MATCHED</span></div><div class="stat"><b>{(cum_ok / cum_total * 100 if cum_total else 0):.1f}%</b><span>RATE</span></div><div class="stat"><b>{updated[5:].replace("-", ".")}</b><span>UPDATED</span></div></div>'
                    + track_block() + f'<div class="list">{recs}</div><p class="muted" style="font-size:14px;margin-top:20px">예상과 다르게 끝난 경기도 지우지 않아요. 어떤 생각이 빗나갔는지 다음 분석 때 다시 짚어 볼게요.</p>'),
          path='/analysis/review/', description=RECORDS['note'], active='/analysis/'))


# ───────────────────────── 허브 · 특집 ─────────────────────────
def build_hubs():
    mlb = [a for a in ARTICLES if a.league == 'MLB']
    # 글이 없는 구간(NEWS·ANALYSIS·MAGAZINE)은 제목만 남지 않게 아예 만들지 않는다.
    sec = lambda kind, title, kr, anchor: ((f'<section id="{anchor}" class="sec" style="padding-top:40px"><div class="sec-head"><h2 class="sec-title" style="font-size:52px">{title} <span class="kr">{kr}</span></h2></div>'
                                            + item_list([a for a in mlb if a.kind == kind][:8]) + '</section>') if any(a.kind == kind for a in mlb) else '')
    t = tabs([x for x in (('뉴스', '#news', 'news'), ('분석', '#analysis', 'analysis'), ('매거진', '#magazine', 'magazine')) if any(a.kind == x[2] for a in mlb)] and
             [(x[0], x[1]) for x in (('뉴스', '#news', 'news'), ('분석', '#analysis', 'analysis'), ('매거진', '#magazine', 'magazine')) if any(a.kind == x[2] for a in mlb)]
             + [('포스트시즌', '/special/postseason-2026/')] or [('포스트시즌', '/special/postseason-2026/')], '')
    ws = world_series()
    ws_html = ('<section id="worldseries" class="sec" style="padding-top:40px"><div class="sec-head"><h2 class="sec-title" style="font-size:42px">WORLD SERIES <span class="kr">최신 전적 · 다음 경기</span></h2></div><div class="grid-4" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))">'
               + lcs_card(ws) + '</div></section>') if ws else ''
    lcs_title = ('LEAGUE CHAMPIONSHIP <span class="kr">최종 결과</span>' if ws else 'LEAGUE CHAMPIONSHIP <span class="kr">최신 전적 · 다음 경기</span>')
    live_mlb = (ws_html + f'<section id="lcs" class="sec" style="padding-top:40px"><div class="sec-head"><h2 class="sec-title" style="font-size:42px">{lcs_title}</h2></div><div class="grid-4" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr))">'
                + ''.join(lcs_card(d) for d in PS.get('lcs', [])) + '</div></section>')
    main = live_mlb + sec('news', 'NEWS', 'MLB 뉴스', 'news') + sec('analysis', 'ANALYSIS', '경기 프리뷰', 'analysis') + sec('magazine', 'MAGAZINE', '기획 · 스포트라이트', 'magazine')
    write('/mlb/', layout('MLB · 메이저리그', page_head('MLB<span class="accent">.</span> <span class="kr">메이저리그</span>', '포스트시즌, 모닝 에디션, 선발 매치업까지 — MLB 이야기는 여기서 시작해요.', [('MLB', '')], t)
          + f'<div class="wrap">{intl_hubs.lang_switch_html("/mlb/", "ko")}</div>'
          + two_col(main, '<div class="aside-box" style="margin-top:24px"><h2>POSTSEASON</h2><a href="/special/postseason-2026/">2026 포스트시즌 대진표 · 일정 →</a><a href="/community/">경기 얘기는 팬 보드에서 →</a></div>'),
          path='/mlb/', description='MLB 뉴스와 경기 분석, 매거진을 한국시간 기준으로 모았어요. 메이저리그 이야기를 한곳에서 볼 수 있어요.', active='/mlb/'))
    # NBA 허브
    featured_pages()
    story = ''.join(f'<div class="nba-story"><b>{x["k"]}</b><h3>{esc(x["t"])}</h3><p>{esc(x["x"])}</p></div>' for x in NBA['storylines'])
    featured_block = featured_section()
    nba_arts = [a for a in ARTICLES if a.league == 'NBA']
    nsec = lambda kind, title, kr, anchor: (f'<section id="{anchor}" class="sec"><div class="sec-head"><h2 class="sec-title">{title} <span class="kr">{kr}</span></h2></div>'
                                            + '<div class="card-grid">' + ''.join(mag_card(a) for a in nba_arts if a.kind == kind) + '</div></section>') if any(a.kind == kind for a in nba_arts) else ''
    _arts = [(k, t, nsec(k, t, kr, k)) for k, t, kr in (('news', 'NEWS', 'NBA 뉴스'), ('analysis', 'ANALYSIS', '경기 프리뷰'), ('magazine', 'MAGAZINE', '기획 · 스포트라이트'))]
    _arts = [x for x in _arts if x[2]]
    art_tabs = ('<div class="art-tabs" data-art-tabs><div class="art-tab-bar" role="tablist">'
                + ''.join(f'<button type="button" role="tab" data-panel="{k}" aria-selected="{"true" if i == 0 else "false"}">{ {"news": "뉴스", "analysis": "분석", "magazine": "매거진"}[k] }</button>' for i, (k, t, h) in enumerate(_arts))
                + '</div>' + ''.join(h for k, t, h in _arts) + '</div>') if _arts else ''
    nba_tabs = tabs([('뉴스', '#news'), ('분석', '#analysis'), ('매거진', '#magazine'), ('크리스마스', '#christmas'), ('특집 선수', '#featured')], '')
    opening_started = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))) >= dt.datetime.fromisoformat(NBA["opening_kst"])
    nba_description = ('2026-27 정규시즌이 한창이에요. 최신 경기 일정과 결과, 개막 주간 기록, 시즌 분석을 한국시간으로 볼 수 있어요.'
                       if opening_started else '새 시즌 개막까지 ' + nba_dday() + '. 개막 주간 일정과 프리뷰를 한국시간으로 미리 볼 수 있어요.')
    nba_body = (page_head('NBA <span class="accent">2026-27</span>', nba_description, [('NBA', '')], nba_tabs)
                + f'<div class="wrap">{intl_hubs.lang_switch_html("/nba/", "ko")}</div>'
                + f'''<div class="wrap">
{art_tabs}
<section class="sec" id="christmas"><div class="sec-head"><h2 class="sec-title">CHRISTMAS <span class="outline">DAY</span></h2><span class="muted">현지 12.25 · 한국시간 12.26</span></div><div class="nba-stage solo"><div class="nba-rail five">{nba_cards(NBA["christmas"])}</div></div></section>
{featured_block}
<section class="discuss"><div><h2>NBA 얘기는 팬 보드에서</h2><p>오늘 경기, 우승 후보, 기대되는 팀까지 편하게 얘기해 봐요.</p></div><a class="fb-icon" href="/community/" aria-label="팬 보드 들어가기">{talk_icon(30)}<span>팬 보드</span></a></section>
</div>''')
    nba_seo_title = ('NBA 2026-27 정규시즌 일정·결과·경기 분석 (한국시간)' if opening_started else 'NBA 프리시즌 최종 결과·다음 경기 일정 (한국시간)')
    nba_seo_desc = ('NBA 2026-27 정규시즌 최신 경기 결과와 다음 일정, 경기 프리뷰와 분석을 한국시간으로 정리했어요.' if opening_started
                    else 'NBA 2026-27 프리시즌 결과와 다음 일정, 개막 주간 경기 정보를 한국시간으로 정리.')
    write('/nba/', layout(nba_seo_title, nba_body, path='/nba/', description=nba_seo_desc, active='/nba/',
          ld=[breadcrumb_ld([('NBA', '/nba/')])]),
          search=({'u': '/nba/', 't': 'NBA 정규시즌 일정·결과', 's': '정규시즌 경기 결과 · 다음 일정 · 경기 분석', 'k': 'NBA', 'd': TODAY.replace('-', '.'), 'x': 'NBA 2026-27 정규시즌 최신 결과와 일정'} if opening_started
                  else {'u': '/nba/', 't': 'NBA 프리시즌 최종 점수와 다음 일정', 's': '프리시즌 종료 경기 · 다음 일정 · 정규시즌 개막', 'k': 'NBA', 'd': TODAY.replace('-', '.'), 'x': 'NBA 프리시즌 최신 확인 점수와 향후 일정'}))
    # 포스트시즌 특집
    wc = ''.join(wc_result(w) for w in PS['wildcard'])
    dsf = ''.join(ds_card(d, link=False, full=True) for d in PS['division'])
    lcsf = ''.join(lcs_card(d, link=False, full=True) for d in PS.get('lcs', []))
    seeds = ''.join(
        f'<div class="seed-list"><h3>{lg["name"]}</h3>' + ''.join(
            f'<div class="seed-row"><b>{s["seed"]}</b>{badge(s["abbr"], s["color"])}<span class="abbr"></span><small>{s["record"]} · {esc(s["note"])}</small></div>' for s in lg['seeds']) + '</div>'
        for lg in PS['leagues'])
    rounds = ''.join(f'<div class="round"><span class="display">{r["name"]}</span><span>{esc(r["kr"])}</span><span class="tag red">{esc(r["dates"])}</span></div>' for r in PS['rounds'])
    srcs = ''.join(f'<span>{esc(s["label"])}</span>' for s in PS['source'])
    rel = [a for a in ARTICLES if a.league == 'MLB' and a.date >= '2026-09-24'][:6]
    body = (page_head('POSTSEASON <span class="accent">2026</span>', '정규시즌 2,430경기가 끝났어요. 챔피언십시리즈에는 4개 팀이 남았어요. NLCS·ALCS 최신 전적과 다음 경기, 지난 라운드 결과를 한국시간으로 볼 수 있어요.',
                      [('POSTSEASON', '')])
            + f'''<div class="wrap">
<section class="sec" id="lcs" style="padding-top:40px"><div class="sec-head"><h2 class="sec-title">LEAGUE <span class="outline">CHAMPIONSHIP</span></h2><span class="muted">7전 4선승 · 한국시간 · {PS["updated"].replace("-", ".")} 기준</span></div><div class="grid-4" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr))">{lcsf}</div></section>
<section class="sec" id="division"><div class="sec-head"><h2 class="sec-title">DIVISION <span class="outline">SERIES</span></h2><span class="muted">5전 3선승 · 시간은 한국시간 · {PS["updated"].replace("-", ".")} 기준</span></div><div class="grid-4">{dsf}</div></section>
<section class="sec" id="wildcard"><div class="sec-head"><h2 class="sec-title">WILD CARD <span class="kr">결과</span></h2><span class="muted">3전 2선승 · 종료</span></div><div class="grid-4">{wc}</div></section>
<section class="sec" id="bracket"><div class="bracket"><div class="bracket-head"><h2>SEEDS<span class="accent">.</span></h2><span class="muted">정규시즌 최종 성적 · {PS["updated"].replace("-", ".")} 확인</span></div><div class="seeds">{seeds}</div><div class="rounds">{rounds}</div>
<div class="sources" style="border:0;padding-bottom:0"><strong>출처</strong>{srcs}</div></div></section>
<section class="sec"><div class="sec-head"><h2 class="sec-title">ROAD TO <span class="accent">OCTOBER</span> <span class="kr">가을로 가는 길</span></h2><a class="more" href="/news/morning/">모닝 에디션 전체 →</a></div><div class="card-grid">{"".join(mag_card(a) for a in rel)}</div></section>
<section class="discuss"><div><h2>경기 얘기는 팬 보드에서</h2><p>예상도, 복기도, 한 줄 평도 편하게 남겨 주세요.</p></div><a class="fb-icon" href="/community/" aria-label="팬 보드 들어가기">{talk_icon(30)}<span>팬 보드</span></a></section>
</div>''')
    ld = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': '2026 MLB 포스트시즌 대진표·일정', 'url': BASE + '/special/postseason-2026/', 'inLanguage': 'ko-KR'}
    write('/special/postseason-2026/', layout('2026 MLB 포스트시즌 · 챔피언십시리즈 최신 일정 (한국시간)', body, path='/special/postseason-2026/',
          description='2026 MLB 포스트시즌 챔피언십시리즈 최신 전적과 다음 경기, 디비전시리즈 종료 결과를 한국시간으로 정리.',
          ld=[ld, breadcrumb_ld([('POSTSEASON', '/special/postseason-2026/')])], active='/special/postseason-2026/'),
          search={'u': '/special/postseason-2026/', 't': '2026 MLB 포스트시즌 대진표 · 일정', 's': 'NLCS·ALCS · 디비전시리즈 종료 결과', 'k': 'SPECIAL', 'd': PS['updated'].replace('-', '.'), 'x': '챔피언십시리즈 전적과 다음 경기, 디비전시리즈 결과'})


# ───────────────────────── 포스트시즌 · NBA 카드 ─────────────────────────
def ds_next(d: dict):
    return next((g for g in d['games'] if not g.get('result')), None)



def world_series():
    """월드시리즈: 두 챔피언십시리즈 우승팀의 시리즈 카드. 이미 끝난 경기는 postseason-2026.json의 ws.games(확인된 결과),
    앞으로의 경기는 ESPN 스냅샷에서 가져온다. 시리즈 전적은 결과 문구에서 센다."""
    champs = []
    for d in PS.get('lcs', []):
        if d['hw'] == 4 or d['aw'] == 4:
            w_home = d['hw'] == 4
            champs.append((d['league'], d['home'] if w_home else d['away'], d['home_kr'] if w_home else d['away_kr'],
                           d['home_color'] if w_home else d['away_color']))
    if len(champs) != 2:
        return None
    names = {c[1] for c in champs}
    wsd = PS.get('ws') or {}
    rows = [dict(r) for r in wsd.get('games', [])]
    wd = '월화수목금토일'
    fmt = lambda t: f"{t.month:02d}.{t.day:02d} ({wd[t.weekday()]}) {t:%H:%M}"
    seen = {r['kst'] for r in rows}
    snap = sorted([g for g in game_snapshot().get('leagues', {}).get('MLB', {}).get('games', [])
                   if {g.get('away'), g.get('home')} == names], key=lambda g: g['start_kst'])
    for g in snap:
        k = fmt(dt.datetime.fromisoformat(g['start_kst']))
        if k in seen:
            continue
        row = {'g': len(rows) + 1, 'kst': k}
        if g.get('status') == 'final' and isinstance(g.get('away_score'), int) and isinstance(g.get('home_score'), int):
            row['result'] = f"{g['home']} {g['home_score']}–{g['away_score']} {g['away']}"
        rows.append(row)
    if not rows:
        return None
    wins = {n: 0 for n in names}
    for r in rows:
        m = re.match(r'(\w+) (\d+)[–-](\d+) (\w+)', r.get('result', ''))
        if m:
            wins[m.group(1) if int(m.group(2)) > int(m.group(3)) else m.group(4)] += 1
    home = wsd.get('home') or (snap[0]['home'] if snap else champs[0][1])
    hc = next(c for c in champs if c[1] == home)
    ac = next(c for c in champs if c[1] != home)
    return {'league': 'WS', 'tag': 'WORLD SERIES · 7전 4선승', 'home': hc[1], 'away': ac[1], 'home_kr': hc[2], 'away_kr': ac[2],
            'home_color': hc[3], 'away_color': ac[3], 'hs': 0, 'as': 0, 'hw': wins[hc[1]], 'aw': wins[ac[1]],
            'home_sub': f"{hc[0]} 챔피언 · 홈 어드밴티지", 'away_sub': f"{ac[0]} 챔피언", 'games': rows}


def lcs_card(d: dict, link: bool = True, full: bool = False) -> str:
    """챔피언십시리즈 최신 전적·확정 결과·앞으로의 한국시간 일정."""
    done = [g for g in d['games'] if g.get('result')]
    future = [g for g in d['games'] if not g.get('result')]
    lead = 'lead-h' if d['hw'] > d['aw'] else ('lead-a' if d['aw'] > d['hw'] else '')
    last = ''.join('<span class="ds-res"><b>G' + str(g['g']) + '</b>' + esc(g['result']) + '</span>' for g in (done if full else done[-1:]))
    next_games = future if full else future[:1]
    rest = ''.join('<span class="ds-res up"><b>G' + str(g['g']) + '</b>' + esc(g['kst']) + ' KST</span>' for g in next_games)
    when = ('G' + str(future[0]['g']) + ' · ' + esc(future[0]['kst']) + ' KST') if future else '시리즈 종료'
    tag = 'a' if link else 'div'
    href = ' href="/special/postseason-2026/#lcs"' if link else ''
    return (f'<{tag} class="matchup ds {lead}{" lift" if link else ""}"{href}><span class="tag">{esc(d.get("tag") or (d["league"] + "CS · 7전 4선승"))}</span>'
            f'<div class="row">{badge(d["home"], d["home_color"], "lg")}<span class="ds-name">{esc(d["home_kr"])}<small>{esc(d.get("home_sub") or ("#" + str(d["hs"]) + " · 홈 어드밴티지"))}</small></span><span class="ds-w h">{d["hw"]}</span></div>'
            f'<div class="row">{badge(d["away"], d["away_color"], "lg")}<span class="ds-name">{esc(d["away_kr"])}<small>{esc(d.get("away_sub") or ("#" + str(d["as"])))}</small></span><span class="ds-w a">{d["aw"]}</span></div>'
            f'<div class="ds-log">{last}{rest}</div><span class="when">{when}</span></{tag}>')


def ds_card(d: dict, link: bool = True, full: bool = False) -> str:
    """디비전시리즈 카드. 시리즈 전적 + 지난 경기 결과 + 다음 경기(한국시간)."""
    done = [g for g in d['games'] if g.get('result')]
    nxt = ds_next(d)
    lead = 'lead-h' if d['hw'] > d['aw'] else ('lead-a' if d['aw'] > d['hw'] else '')
    last = ''.join('<span class="ds-res"><b>G' + str(g['g']) + '</b>' + esc(g['result']) + '</span>' for g in (done if full else done[-1:]))
    rest = ''
    if full:
        rest = ''.join('<span class="ds-res up"><b>G' + str(g['g']) + '</b>' + esc(g['kst']) + (' · 필요 시' if g.get('if') else '') + '</span>' for g in d['games'] if not g.get('result'))
    when = (str(nxt['g']) + '차전 · 한국시간 ' + esc(nxt['kst'])) if nxt else '시리즈 종료'
    tag, end = ('a', 'a') if link else ('div', 'div')
    href = ' href="/special/postseason-2026/#division"' if link else ''
    return (f'<{tag} class="matchup ds {lead}{" lift" if link else ""}"{href}><span class="tag">{d["league"]}DS · 5전 3선승</span>'
            f'<div class="row">{badge(d["home"], d["home_color"], "lg")}<span class="ds-name">{esc(d["home_kr"])}<small>#{d["hs"]} · 홈</small></span><span class="ds-w h">{d["hw"]}</span></div>'
            f'<div class="row">{badge(d["away"], d["away_color"], "lg")}<span class="ds-name">{esc(d["away_kr"])}<small>#{d["as"]}</small></span><span class="ds-w a">{d["aw"]}</span></div>'
            f'<div class="ds-log">{last}{rest}</div><span class="when">{when}</span></{end}>')


def wc_result(w: dict) -> str:
    games = ''.join('<span class="ds-res"><b>G' + str(i) + '</b>' + esc(g) + '</span>' for i, g in enumerate(w.get('games', []), 1))
    win_home = w.get('winner') == w['home_abbr']
    return (f'<div class="matchup ds done {"lead-h" if win_home else "lead-a"}"><span class="tag">{w["league"]} WILD CARD · 종료</span>'
            f'<div class="row">{badge(w["home_abbr"], w["home_color"], "lg")}<span class="ds-name">{esc(w["home"])}<small>#{w["hs"]} · 홈</small></span><span class="ds-w h">{w["series"].split("–")[0] if win_home else w["series"].split("–")[1]}</span></div>'
            f'<div class="row">{badge(w["away_abbr"], w["away_color"], "lg")}<span class="ds-name">{esc(w["away"])}<small>#{w["as"]}</small></span><span class="ds-w a">{w["series"].split("–")[1] if win_home else w["series"].split("–")[0]}</span></div>'
            f'<div class="ds-log">{games}</div><span class="when">{esc(w["winner"])} 디비전시리즈 진출</span></div>')


def nba_cards(games: list, preseason_anchors: bool = False) -> str:
    out = ''
    for g in games:
        tag = '<em class="nba-tag">' + esc(home_score_first(g['tag'], g)) + '</em>' if g.get('tag') else ''
        head = (g['day'] + ' · ' + g['tv']) if g.get('day') else 'CHRISTMAS DAY'
        id_attr = f' id="preseason-{g["away"].lower()}-{g["home"].lower()}"' if preseason_anchors else ''
        out += (f'<div class="nba-card"{id_attr}><small>{esc(head)}</small>'
                f'<b class="vsline">{badge(g["home"], NBA["colors"].get(g["home"], "#444"), league="nba")}<i class="match-separator">VS</i>{badge(g["away"], NBA["colors"].get(g["away"], "#444"), league="nba")}</b>'
                f'<time>{esc(g["kst"])}</time>{tag}</div>')
    return out


def news_kobe() -> str:
    """뉴스 맨 아래 코비 추모특집: 사진 4장을 옆으로 넘겨 보는 띠."""
    pics = [("kobe-allstar-dunk", "올스타 위크엔드에서 덩크하는 코비 브라이언트"),
            ("kobe-trophies", "우승 트로피를 들고 있는 코비 브라이언트"),
            ("kobe-point", "홈 팬들의 환호 속에 손가락을 들어 올린 코비 브라이언트"),
            ("kobe-dunk-gold", "레이커스 노란 유니폼으로 덩크하는 코비 브라이언트")]
    slides = "".join(
        f'<figure class="kb-slide"><img src="/assets/editorial/{n}.jpg?v=20261215" alt="{a}" '
        f'width="1280" height="{720 if n != "kobe-point" else 696}" loading="lazy" decoding="async"></figure>'
        for n, a in pics)
    return ('<section class="news-kobe"><h2 class="mint-title">KOBE BRYANT TRIBUTE</h2>'
            '<div class="kb-text"><p class="kb-ko">그냥 잘하는 선수보다, 꾸준함의 대명사였어요.<br>'
            '코트가 조금 조용해진 지금, 우리는 여전히 그를 그리워해요.</p>'
            '<p class="kb-en">Some players shine for a night. Kobe was the name for consistency. '
            'We miss the late nights, the fadeaway that hushed a whole arena, and the way he made hard work look like art. '
            'The court is a little quieter without him. But every time a kid takes one more shot after dark, '
            'the Mamba is there.</p></div>'
            f'<div class="mint-rail kb-rail">{slides}</div>'
            '</section>')


def news_nadal() -> str:
    """뉴스 맨 아래 나달 특집: 사진 3장을 옆으로 넘겨 보는 띠(세로 사진)."""
    pics = [("nadal-roar", "포효하는 라파엘 나달", 522, 559),
            ("nadal-fist", "주먹을 쥐고 경기에 집중하는 라파엘 나달", 615, 745),
            ("nadal-wave", "관중에게 손을 들어 인사하는 라파엘 나달", 570, 690)]
    slides = "".join(
        f'<figure class="kb-slide nd-slide"><img src="/assets/editorial/{n}.jpg?v=20261216" alt="{a}" '
        f'width="{w}" height="{h}" loading="lazy" decoding="async"></figure>' for n, a, w, h in pics)
    return ('<section class="news-kobe news-nadal"><h2 class="mint-title">THANK YOU, RAFA</h2>'
            '<div class="kb-text"><p class="kb-ko">열아홉에 찾아온 발 부상을 끝까지 안고 뛰었어요.<br>'
            '그렇게 그랜드슬램 22번, 우리는 고마운 마음을 전해요.</p>'
            '<p class="kb-en">At nineteen, a rare foot condition threatened everything. '
            'Rafa played on anyway, through years of pain, and climbed back to the top again and again. '
            'Twenty-two Grand Slam titles, one unbreakable spirit. Thank you, Rafa.</p></div>'
            f'<div class="mint-rail kb-rail">{slides}</div>'
            '</section>')


def news_ohtani() -> str:
    """뉴스 맨 아래 오타니 특집: 사진 4장을 옆으로 넘겨 보는 띠."""
    from PIL import Image as _Im
    pics = [("ohtani-pitch", "마운드에서 공을 던지는 오타니 쇼헤이", "45% 40%"),
            ("ohtani-homer", "홈런을 치고 손을 들어 올리는 오타니 쇼헤이", "72% 40%"),
            ("ohtani-wave", "두 팔을 들어 올려 인사하는 오타니 쇼헤이", "50% 15%"),
            ("ohtani-base", "베이스 위에서 두 팔을 벌리고 웃는 오타니 쇼헤이", "50% 30%")]
    slides = ""
    for n, a, pos in pics:
        w, h = _Im.open(ROOT / "assets" / "editorial" / f"{n}.jpg").size
        slides += (f'<figure class="kb-slide od-slide"><img src="/assets/editorial/{n}.jpg?v=20261216" alt="{a}" '
                   f'width="{w}" height="{h}" style="object-position:{pos}" loading="lazy" decoding="async"></figure>')
    return ('<section class="news-kobe news-ohtani"><h2 class="mint-title">TWO WAYS, ONE DREAM</h2>'
            '<div class="kb-text"><p class="kb-ko">던지고 치는 두 개의 꿈을 한 몸으로 이뤄냈어요.<br>'
            '불가능이라던 길을, 오늘도 웃으며 걸어가요.</p>'
            '<p class="kb-en">They said you had to choose. Shohei chose both. '
            'He steps onto the mound and into the batter\'s box with the same quiet smile, '
            'and somehow the impossible starts to look ordinary. Keep going, Shohei.</p></div>'
            f'<div class="mint-rail kb-rail">{slides}</div>'
            '</section>')


def news_cricket() -> str:
    """뉴스 맨 아래 크리켓 월드컵 2027 특집: 각국 스타 사진을 옆으로 넘겨 보는 띠."""
    from PIL import Image as _Im
    pics = [("kohli", "비라트 코흘리", "인도", "타자", "35% 20%"),
            ("mitchell", "대릴 미첼", "뉴질랜드", "타자", "30% 30%"),
            ("rashid", "라시드 칸", "아프가니스탄", "스핀 투수", "50% 25%"),
            ("archer", "조프라 아처", "잉글랜드", "빠른 공 투수", "55% 30%"),
            ("maharaj", "케샤브 마하라지", "남아공", "왼손 스핀 투수", "50% 25%"),
            ("raza", "시칸데르 라자", "짐바브웨", "올라운더", "44% 25%"),
            ("asalanka", "샤리스 아사랑카", "스리랑카", "타자 · 주장", "25% 30%"),
            ("shaheen", "샤힌 아프리디", "파키스탄", "왼손 빠른 공 투수 · 주장", "50% 30%"),
            ("miraz", "메히디 하산 미라즈", "방글라데시", "올라운더", "50% 15%")]
    slides = ""
    for n, name, nation, role, pos in pics:
        w, h = _Im.open(ROOT / "assets" / "editorial" / f"cricket-{n}.jpg").size
        slides += (f'<figure class="kb-slide ck-slide"><img src="/assets/editorial/cricket-{n}.jpg?v=20261216" '
                   f'alt="{name}({nation})" width="{w}" height="{h}" style="object-position:{pos}" '
                   f'loading="lazy" decoding="async"><figcaption><b>{name}</b><span>{nation} · {role}</span></figcaption></figure>')
    return ('<section id="cricket" class="news-kobe news-cricket"><h2 class="mint-title">ODI WORLD CUP 2027</h2>'
            '<div class="kb-text"><p class="kb-ko">2003년 이후 아프리카에 열리는 크리켓 월드컵<br>'
            '당신이 응원하는 스타는 누구인가요?</p>'
            '<p class="kb-en">The Cricket World Cup returns to Africa for the first time since 2003. '
            'Fourteen teams, three host nations, one trophy. It opens on October 2 and ends with the final on November 21. '
            'Before the first ball is bowled, who will you be cheering for?</p></div>'
            f'<div class="mint-rail kb-rail">{slides}</div>'
            '</section>')


def news_tomorrow_nba() -> str:
    """뉴스 페이지: 한국시간 내일 NBA 경기를 옆으로 넘겨 보는 카드로 보여 줍니다(경기가 없으면 구간을 숨깁니다)."""
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    day = (now + dt.timedelta(days=1)).date()
    abbr = {"NY": "NYK", "GS": "GSW", "NO": "NOP", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
    games = sorted((x for x in game_snapshot().get("leagues", {}).get("NBA", {}).get("games", [])
                    if game_clock(x.get("start_kst", "")) and day - dt.timedelta(days=1) <= game_clock(x["start_kst"]).astimezone(now.tzinfo).date() <= day + dt.timedelta(days=1)
                    and x.get("status") in ("scheduled", "live")), key=lambda x: x["start_kst"])
    cards = []
    for x in games:
        when = game_clock(x["start_kst"]).astimezone(now.tzinfo)
        cards.append(nba_home_story({"away": abbr.get(x["away"], x["away"]), "home": abbr.get(x["home"], x["home"]),
                                     "day": "REGULAR SEASON", "kst": when.strftime("%m.%d") + f' ({"월화수목금토일"[when.weekday()]}) ' + when.strftime("%H:%M"),
                                     "result": "", "tag": "", "tv": "", "start": x["start_kst"], "spare": when.date() != day, "source_live_snapshot": True}))
    if not any(game_clock(x["start_kst"]).astimezone(now.tzinfo).date() == day for x in games):
        return ''
    return f'<section class="news-tomorrow" data-kst-day><h2 class="mint-title">TOMORROW\'S NBA GAMES</h2><div class="mint-rail">{"".join(cards)}</div></section>'


def nba_home_story(g: dict) -> str:
    tag = f'<em class="nba-tag">{esc(home_score_first(g["tag"], g))}</em>' if g.get('tag') else ''
    destination = ('/games/' if g.get("source_live_snapshot") else
                   (f'/nba/#preseason-{g["away"].lower()}-{g["home"].lower()}' if g in NBA.get('preseason_games', []) else '/games/'))
    label = esc(f'{g["home"]} - {g["away"]} ' + ('최종 결과 확인' if g.get('result') else '경기 일정 확인'))
    start = f' data-kst="{esc(g["start"])}"' if g.get('start') and not g.get('result') else ''  # 시작 시각이 지나면 site.js가 다음 경기로 바꾼다
    spare = ' hidden data-spare' if g.get('spare') else ''
    return (f'<a class="ts tip" href="{destination}" aria-label="{label}"{start}{spare}><span><span class="tag">{esc(g.get("day", "PRESEASON"))} · {esc(g["kst"])}</span>'
            f'<b class="vsline">{badge(g["home"], NBA["colors"].get(g["home"], "#444"), league="nba")}<i class="match-separator">VS</i>'
            f'{badge(g["away"], NBA["colors"].get(g["away"], "#444"), league="nba")}</b>{tag}</span></a>')


def nba_dday() -> str:
    days = (dt.datetime.fromisoformat(NBA['opening_kst']).date() - dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()).days
    return f'D-{days}' if days > 0 else ('D-DAY' if days == 0 else 'NOW')


def nba_home_preseason() -> bool:
    opening = dt.datetime.fromisoformat(NBA['opening_kst']).date()
    today = dt.date.fromisoformat(TODAY)
    return NBA.get('home_mode') == 'preseason' and bool(NBA.get('preseason_games')) and today < opening


def nba_home_games() -> list:
    """Keep the five home results closest to KST now instead of pinned old finals."""
    if not nba_home_preseason():
        now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
        if now < dt.datetime.fromisoformat(NBA["opening_kst"]):
            return NBA["games"]
        snapshot = game_snapshot().get("leagues", {}).get("NBA", {})
        valid = [x for x in snapshot.get("games", []) if game_clock(x.get("start_kst", ""))]
        upcoming = sorted((x for x in valid if x.get("status") in ("scheduled", "live")
                           and game_clock(x["start_kst"]) >= now - dt.timedelta(minutes=20)),
                          key=lambda x: x["start_kst"])
        recent = sorted((x for x in valid if x.get("status") == "final"),
                        key=lambda x: x["start_kst"], reverse=True)
        selected = (upcoming[:12] + recent[:max(0, 5 - len(upcoming[:5]))]) if upcoming else recent[:5]  # 앞 5개만 보이고 나머지는 예비(빌드가 늦어도 날짜가 멈추지 않게)
        selected.sort(key=lambda x: x["start_kst"])
        abbr = {"NY": "NYK", "GS": "GSW", "NO": "NOP", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
        cards = []
        for i, x in enumerate(selected):
            when = game_clock(x["start_kst"])
            finished = x["status"] == "final"
            score = (f'{x["home_score"]}–{x["away_score"]}' if finished else "")
            cards.append({"away": abbr.get(x["away"], x["away"]), "home": abbr.get(x["home"], x["home"]),
                          "day": "FINAL" if finished else ("LIVE" if x["status"] == "live" else "REGULAR SEASON"),
                          "kst": when.strftime("%m.%d") + f' ({"월화수목금토일"[when.weekday()]}) ' + when.strftime("%H:%M"),
                          "result": score, "tag": score if finished else "", "tv": "",
                          "start": x["start_kst"], "spare": i >= 5, "source_live_snapshot": True})
        return cards or NBA["games"]
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    def when(game):
        m = re.match(r'(\d{1,2})\.(\d{1,2}).*?(\d{2}):(\d{2})', game.get('kst', ''))
        if not m:
            return now + dt.timedelta(days=365)
        month, day, hour, minute = map(int, m.groups())
        try:
            return dt.datetime(2026, month, day, hour, minute, tzinfo=now.tzinfo)
        except ValueError:
            return now + dt.timedelta(days=365)
    ordered = sorted(NBA.get('preseason_games', []), key=when)
    recent = [g for g in ordered if now - dt.timedelta(hours=18) <= when(g) <= now + dt.timedelta(hours=60)]
    return recent or [g for g in ordered if when(g) >= now][:6] or ordered[-6:]


# ───────────────────────── 커뮤니티 · 정적 ─────────────────────────
def build_sitemap():
    arts = lambda kind: [a for a in ARTICLES if a.kind == kind]
    k = lambda name, url, thread=False: (name, url, thread)
    bl = SITE.get('blogs', {})
    blog_kids = [k(v['label'].title().replace('Blog', '블로그'), v['url']) for v in bl.values() if v.get('url')]
    blog_kids += [k(p['title'], p['link']) for p in blog_posts(8)]
    eds = [k(f'모닝 에디션 {d.replace("-", ".")}', f'/news/morning/{d}/') for d in sorted(EDITIONS, reverse=True)]
    cols = [
        ('NEWS', '/news/', '매일 올라오는 소식. 전부 토론 글이 된다',
         [k('뉴스 목록', '/news/'), k('모닝 에디션', '/news/morning/')] + eds),
        ('NBA', '/nba/', '새 시즌 허브. 개막 주간 · 주요 일정',
         [k('NBA 경기 일정', '/games/'), k('NBA 뉴스', '/nba/#news'), k('NBA 분석', '/analysis/nba/'), k('NBA 매거진', '/nba/#magazine'), k('크리스마스 경기', '/nba/#christmas'), k('주요 날짜', '/nba/#dates')]),
        ('MLB', '/mlb/', '포스트시즌 · 뉴스 · 분석 · 매거진',
         [k('포스트시즌 대진표', '/special/postseason-2026/'), k('디비전시리즈', '/special/postseason-2026/#division'), k('와일드카드 결과', '/special/postseason-2026/#wildcard'),
          *[k(lbl, '/mlb/#' + kd) for lbl, kd in (('MLB 뉴스', 'news'), ('MLB 분석', 'analysis'), ('MLB 매거진', 'magazine')) if any(a.league == 'MLB' and a.kind == kd for a in ARTICLES)]]),
        ('NHL', '/nhl/', '아이스하키 구단 · 일정 · 분석',
         [k('NHL 허브', '/nhl/'), k('NHL 분석', '/analysis/nhl/'), k('경기 일정', '/games/')]),
        ('NFL', '/nfl/', '미식축구 구단 · 일정 · 분석',
         [k('NFL 허브', '/nfl/'), k('NFL 분석', '/analysis/nfl/'), k('경기 일정', '/games/')]),
        ('ANALYSIS', '/analysis/', '경기 프리뷰 + 복기',
         [k('분석 전체', '/analysis/'), k('NBA 분석', '/analysis/nba/'), k('축구 분석', '/analysis/soccer/'), k('KBL 분석', '/analysis/kbl/'), k('WKBL 분석', '/analysis/wkbl/'), k('V리그 남자 분석', '/analysis/kovo_m/'), k('V리그 여자 분석', '/analysis/kovo_w/'), k('MLB 분석', '/analysis/mlb/'), k('NHL 분석', '/analysis/nhl/'), k('NFL 분석', '/analysis/nfl/'), k('분석 원칙', '/analysis/#method'), k('복기 리포트', '/analysis/review/', True)]
         + [k(f['kr'], f'/special/{f["id"]}/') for f in SPECIALS.get('features', []) if special_picks(f)[1]]),
        ('FAN BOARD', '/community/', '먼저 놀고. 가입 없이 쓰는 팬 게시판',
         [k('팬 보드', '/community/', True), k('글쓰기', '/community/#write', True), k('커뮤니티 규칙', '/rules/')]),
        ('BLOG', SITE['blogs']['google']['url'], '뉴스 · 볼거리는 구글 블로그에서', blog_kids),
        ('MAGAZINE · INFO', '/magazine/', '긴 글과 사이트 안내',
         [k('매거진', '/magazine/'), k('English', '/en/'), k('English soccer', '/en/soccer/'), k('English basketball', '/en/basketball/'),
          k('English NBA', '/en/nba/'), k('English baseball', '/en/baseball/'), k('English MLB', '/en/mlb/'),
          k('English volleyball', '/en/volleyball/'), k('English NHL', '/en/nhl/'), k('English NFL', '/en/nfl/'),
          k('English analysis', '/en/analysis/'), k('소개', '/about/'), k('문의', '/contact/'), k('개인정보처리방침', '/privacy/'),
          k('광고 · 쿠키 고지', '/ads-cookies/'), k('이용약관', '/terms/'), k('법률고지', '/legal/'), k('검색', '/search/')]),
    ]
    col_html = ''.join(
        f'<div class="sm-col"><a class="sm-head" href="{u}"{EXT if u.startswith("http") else ""}><span class="display">{l}</span><small>{esc(u.replace("https://", ""))}</small></a><p class="sm-role">{esc(role)}</p>'
        + ''.join(f'<a class="sm-kid{" thread" if t else ""}" href="{ku}"{EXT if ku.startswith("http") else ""}>{esc(kn)}<small>{esc(ku.replace("https://", ""))}</small></a>' for kn, ku, t in kids)
        + '</div>' for l, u, role, kids in cols)
    def group(title, kr, items):
        rows = ''.join(f'<a class="sm-row" href="{a.url}"><time datetime="{a.date}">{a.date_dot}</time><span>{esc(a.headline)}</span><small>{esc(a.league)}</small></a>' for a in items)
        return f'<section class="sm-group"><h2 class="sec-title" style="font-size:44px">{title} <span class="kr">{kr} · {len(items)}편</span></h2><div class="sm-rows">{rows}</div></section>'
    body = (page_head(f'SITEMAP<span class="accent">.</span> <span class="kr motto-en">{esc(SITE["motto"])}</span>',
                      f'SFANDOM의 모든 페이지를 한곳에 모아 뒀어요. 메뉴 {len(NAV)}개, 글 {len(ARTICLES)}편.', [('사이트맵', '')])
            + f'''<div class="wrap sec" style="padding-top:36px">
  <div class="sm-legend"><span><i class="sw red"></i>상단 메뉴</span><span><i class="sw blue"></i>토론이 붙는 페이지</span><span><i class="sw gray"></i>하위 페이지</span></div>
  <div class="sm-grid">{col_html}</div>
  {group('NEWS', '뉴스', arts('news'))}
  {group('ANALYSIS', '경기 프리뷰', arts('analysis'))}
  {group('MAGAZINE', '매거진', arts('magazine'))}
</div>''')
    write('/sitemap/', layout('사이트맵', body, path='/sitemap/', description='SFANDOM 전체 페이지 사이트맵', active='/sitemap/'))


def fan_creed() -> str:
    # 순서 고정: 한글 한 줄 먼저, 그 아래 영어 (check.py 46번이 확인)
    return ('<section class="fan-creed" aria-labelledby="fanCreedTitle">'
            '<h2 class="fan-creed__ko" id="fanCreedTitle">팬을 잇고, 가치를 돌려드려요.</h2>'
            '<div class="fan-creed__en" lang="en">'
            '<p class="fan-creed__motto">Connecting Fans. Returning Value.</p>'
            '<p>This board was built to connect sports fans &mdash; and to return the value we create to people and society.</p>'
            '<p>When community grows, responsibility grows.</p>'
            '<p>Share a play. Share a thought. <strong>Share it back.</strong></p>'
            '</div></section>')


def build_community():
    body = (page_head('스포츠 커뮤니티 · FAN BOARD', '가입 없이 닉네임만 있으면 쓸 수 있는 팬 게시판이에요. 경기 얘기, 직관 후기, 반론까지 다 환영해요.', [('FAN BOARD', '')])
            + f'''<div class="wrap" style="padding-top:28px">{fan_creed()}</div>
<div class="wrap" style="padding-top:28px">{channel_chips()}</div>
<div class="wrap sec board-grid" style="padding-top:24px">
  <div data-board data-size="10">
    <div data-admin-mode><button type="button" data-admin-open>관리자 로그인</button><button type="button" data-admin-logout hidden>로그아웃</button>
      <div data-admin-panel hidden><form data-admin-form><input name="email" type="email" placeholder="관리자 이메일" aria-label="관리자 이메일" required><button type="submit">이메일 인증</button></form><p data-admin-status role="status"></p></div>
    </div>
    <div class="thread-head" data-thread-head hidden><span class="box-title">GAME THREAD</span><strong data-thread-name></strong><a class="more" href="/community/">전체 글로 돌아가기 →</a></div>
    <div data-board-list><div class="empty">팬들이 나누는 경기·선수 이야기를 여기서 만나 보세요. <a href="/community/">팬 보드에서 최신 글 보기 →</a></div></div>
    <div class="pager" data-board-pager></div>
    <form class="composer" id="write" data-board-form style="margin-top:32px" novalidate>
      <span class="box-title">WRITE · 글쓰기</span>
      <div class="row3"><div><label for="chn">채널</label><select id="chn" name="channel">{"".join(f'<option value="{esc(c)}"{" selected" if c == "자유" else ""}>{esc(c)}</option>' for c in CHANNELS)}</select></div>
      <div><label for="nick">닉네임</label><input id="nick" name="nickname" maxlength="30" placeholder="닉네임" autocomplete="nickname"></div>
      <div><label for="ttl">제목</label><input id="ttl" name="title" maxlength="100" required placeholder="오늘 경기, 무슨 얘기 하고 싶어요?"></div></div>
      <div><label for="bdy">내용</label><textarea id="bdy" name="body" maxlength="2000" required></textarea></div>
      <label class="hp" aria-hidden="true">website<input name="website" tabindex="-1" autocomplete="off"></label>
      <div class="composer-foot"><p class="status" data-board-status role="status">쓰신 글은 바로 공개돼요. 올리기 전에 <a href="/rules/" class="accent">커뮤니티 규칙</a>도 한 번 봐 주세요.</p><button class="pill" type="submit">게시하기</button></div>
    </form>
  </div>
  <aside style="display:flex;flex-direction:column;gap:20px">
    {quick_box(6)}
    {game_threads()}
    <div class="box"><span class="box-title">HOUSE RULES</span><ul class="rules"><li>욕설 · 비하 · 혐오 표현 금지</li><li>도배 · 광고 링크 · 사칭 금지</li><li>불법 도박 사이트 홍보 · 가입코드 금지</li><li>개인정보 · 사생활 노출 금지</li><li>스포일러는 경기 스레드에서</li></ul><a class="more" href="/rules/">전체 규칙 →</a></div>
  </aside>
</div>''')
    write('/community/', layout(COMMUNITY_TITLE, body, path='/community/', description=COMMUNITY_DESC, clip_meta=False,
                                active='/community/',
                                ld=[collection_ld(COMMUNITY_TITLE, '/community/', COMMUNITY_DESC),
                                    breadcrumb_ld([('FAN BOARD', '/community/')])]))


def build_links():
    """인스타그램 프로필 링크용 한 화면 모음: 오늘 일정 · 최신 분석 · 팬 보드. 검색 색인에는 넣지 않는다."""
    def prio(a):
        try:
            return int(getattr(a, 'priority', 0) or 0)
        except (TypeError, ValueError):
            return 0
    latest = sorted([a for a in ARTICLES if a.kind == 'analysis'], key=lambda a: (a.date, prio(a)), reverse=True)[:6]
    ig = 'https://www.instagram.com/sportsfandom/'
    btn = lambda href, label, cls='pill': f'<a class="{cls}" href="{href}" style="height:54px;padding:0 28px;justify-content:center">{label}</a>'
    body = page_head('LINKS<span class="accent">.</span> <span class="kr">오늘 볼 것</span>',
                     'NBA·MLB·KBO 일정과 결과, 최신 경기 분석, 팬 보드를 한 곳에 모아 뒀어요.', [('LINKS', '')]) + \
        '<div class="wrap sec" style="padding-top:28px;max-width:720px;margin-left:0">' \
        '<div style="display:grid;gap:12px">' + btn('/games/', '오늘 경기 일정·결과') + btn('/analysis/', '최신 경기 분석 전체', 'pill ghost') + \
        btn('/community/#write', '팬 보드에서 얘기하기', 'pill ghost') + btn(ig, '인스타 @sportsfandom', 'pill ghost') + '</div>' \
        '<h2 class="sec-title" style="font-size:32px;margin:40px 0 12px">LATEST <span class="kr">최신 분석</span></h2>' + item_list(latest) + '</div>'
    write('/links/', layout('LINKS 오늘 볼 것', body, path='/links/', description='SFANDOM 오늘 경기 일정, 최신 분석, 팬 보드 바로가기', noindex=True), index=False)


def build_static():
    pages = [
        ('about', 'ABOUT', '소개', 'SFANDOM 소개'),
        ('privacy', 'PRIVACY', '개인정보처리방침', 'SFANDOM 개인정보처리방침'),
        ('terms', 'TERMS', '이용약관', 'SFANDOM 서비스 이용약관'),
        ('rules', 'RULES', '커뮤니티 규칙', '커뮤니티 규칙'),
        ('legal', 'LEGAL', '법률고지', 'SFANDOM 주요 법률 고지'),
    ]
    for key, en, kr, title in pages:
        lede, frag = page_fragment(key)
        if key == 'about':
            body = page_head(f'{en}<span class="accent">.</span> <span class="kr">{kr}</span>', lede, [(kr, '')]) + \
                f'<div class="wrap sf-about-wrap"><div class="sf-about">{frag}</div></div>'
        else:
            body = page_head(f'{en}<span class="accent">.</span> <span class="kr">{kr}</span>', lede, [(kr, '')]) + \
                f'<div class="wrap sec" style="padding-top:36px;max-width:960px;margin-left:0"><div class="prose">{frag}</div></div>'
        write(f'/{key}/', layout(title, body, path=f'/{key}/', description=lede[:150]))

    ep = (SITE.get('contact') or {}).get('endpoint', '')
    contact = f'''<div class="wrap sec" style="padding-top:36px;max-width:960px;margin-left:0">
<form class="composer contact-form" data-contact data-endpoint="{esc(ep)}" novalidate>
  <div class="row">
    <div><label for="cType">문의 종류</label>
      <select id="cType" name="type" required>
        <option value="기사·기록 정정">기사·기록 정정</option>
        <option value="게시물 신고·삭제 요청">게시물 신고·삭제 요청</option>
        <option value="제휴·광고 문의">제휴·광고 문의</option>
        <option value="기타">기타</option>
      </select></div>
    <div><label for="cTitle">제목</label><input id="cTitle" name="title" type="text" maxlength="100" required placeholder="한 줄로 적어 주세요"></div>
  </div>
  <div class="row">
    <div><label for="cName">이름 또는 닉네임 <span class="opt">선택</span></label><input id="cName" name="name" type="text" maxlength="40" autocomplete="name"></div>
    <div><label for="cReply">답변 받을 이메일 <span class="opt">답변이 필요할 때만</span></label><input id="cReply" name="reply" type="email" maxlength="120" autocomplete="email" placeholder="name@example.com"></div>
  </div>
  <div><label for="cBody">내용</label><textarea id="cBody" name="body" maxlength="850" required placeholder="글 주소나 게시물 번호, 출처를 같이 적어 주시면 더 빨리 확인할 수 있어요."></textarea></div>
  <input class="hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true">
  <label class="check"><input type="checkbox" name="agree" required> 문의 처리를 위해 위 내용을 수집·보관하는 데 동의합니다. <a href="/privacy/">개인정보처리방침</a></label>
  <div class="composer-foot"><span class="muted" data-contact-msg role="status" aria-live="polite">{"" if ep else "쪽지함을 준비하고 있어요. 곧 이 양식으로 보내실 수 있어요."}</span>
    <button class="pill" type="submit"{"" if ep else " disabled"}>쪽지 보내기</button></div>
</form>
<div class="prose" style="margin-top:36px">
<h2>이런 내용을 보내 주세요</h2>
<ul><li><strong>기사·기록 정정</strong> — 해당 글 주소와 틀린 부분, 확인할 수 있는 공식 출처</li>
<li><strong>게시물 신고·삭제 요청</strong> — 게시물 번호나 제목, 요청 사유(명예훼손·개인정보·저작권 등)</li>
<li><strong>제휴·광고 문의</strong> — 회사명, 담당자 연락처, 제안 내용</li></ul>
<h2>운영 원칙</h2>
<p>보내 주신 내용은 SFANDOM만 볼 수 있는 곳에 보관하며, 답변이 필요한 문의는 적어 주신 이메일로 회신합니다. 권리침해 신고가 들어온 게시물은 확인 전까지 임시로 비공개 처리할 수 있으며, 처리 기준은 <a href="/rules/">커뮤니티 규칙</a>과 <a href="/legal/">법률고지</a>를 따릅니다. SFANDOM은 금전이 걸린 게임, 불법 스포츠도박 사이트와 관련된 제휴 문의에는 응하지 않습니다.</p>
</div></div>'''
    write('/contact/', layout('문의', page_head('CONTACT<span class="accent">.</span> <span class="kr">문의</span>', 'SFANDOM에 전하고 싶은 이야기가 있다면 쪽지로 남겨 주세요.', [('문의', '')]) + contact,
          path='/contact/', description='SFANDOM 문의 양식 · 오류 제보 · 권리침해 신고', noindex=True), index=False)

    cookies = '''<div class="wrap sec" style="padding-top:36px;max-width:960px;margin-left:0"><div class="prose">
<h2>광고 게재</h2>
<p>SFANDOM은 현재 Google AdSense 심사 중이며 광고를 게재하지 않습니다. 광고 배치 및 송출 기능은 비활성화되어 있습니다. 승인 이후 광고를 운영할 경우 별도로 안내합니다.</p>
<h2>사이트 이용 통계(Google Analytics)</h2>
<p>SFANDOM은 Google Analytics 4로 방문 페이지, 유입 경로, 기기·브라우저, 대략적 지역, 사이트 안 주요 이용 기록을 통계로 확인합니다. 한국어 페이지와 영어 안내 페이지(/en/)에 같은 측정 ID가 들어가며, 페이지 언어(page_lang)도 함께 기록됩니다. 게시글 본문, 닉네임, 이메일은 보내지 않습니다.</p>
<p>이 과정에서 Google이 쿠키(_ga 등)를 설정할 수 있습니다. 이용자는 브라우저에서 쿠키를 차단하거나, <a href="https://tools.google.com/dlpage/gaoptout" target="_blank" rel="noopener">Google Analytics 차단 브라우저 부가기능</a>으로 수집을 거부할 수 있습니다. Google의 개인정보 처리 방식은 <a href="https://policies.google.com/privacy" target="_blank" rel="noopener">Google 개인정보처리방침</a>에서 확인할 수 있습니다.</p>
<h2>Google과 제3자 쿠키</h2>
<p>Google을 포함한 제3자 광고 파트너는 쿠키(Google의 DART 쿠키 등)를 사용하여 이용자가 SFANDOM 및 인터넷상의 다른 사이트를 방문한 기록을 바탕으로 맞춤형 광고를 게재할 수 있습니다.</p>
<ul><li><a href="https://adssettings.google.com" target="_blank" rel="noopener">Google 광고 설정</a>에서 맞춤형 광고를 끌 수 있습니다.</li>
<li><a href="https://www.aboutads.info" target="_blank" rel="noopener">www.aboutads.info</a>에서 제3자 공급업체의 맞춤형 광고 쿠키 사용을 거부할 수 있습니다.</li>
<li>Google이 광고 쿠키를 사용하는 방식은 <a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener">Google 광고 정책</a>에서 확인할 수 있습니다.</li></ul>
<h2>SFANDOM이 직접 저장하는 값</h2>
<p>SFANDOM은 연속 게시 방지를 위해 브라우저 저장공간(localStorage)에 최소한의 값만 저장합니다. 이 값은 광고 타기팅이나 이용자 프로파일링에 쓰지 않으며, 브라우저 설정에서 사이트 데이터를 삭제하면 초기화됩니다.</p>
<p>자세한 내용은 <a href="/privacy/">개인정보처리방침</a>을 참고해 주세요.</p>
</div></div>'''
    write('/ads-cookies/', layout('광고·쿠키 고지', page_head('ADS &amp; COOKIES<span class="accent">.</span> <span class="kr">광고·쿠키 고지</span>', 'SFANDOM에 게재되는 광고, Google Analytics, 쿠키 사용에 대한 안내입니다.', [('광고·쿠키 고지', '')]) + cookies,
          path='/ads-cookies/', description='SFANDOM 광고(Google AdSense), Google Analytics 및 쿠키 사용 안내'))

    search = (page_head('SEARCH<span class="accent">.</span> <span class="kr">검색</span>', '', [('검색', '')])
              + '<div class="wrap sec" style="padding-top:28px"><form action="/search/" role="search" style="display:flex;gap:10px;max-width:720px"><label class="sr-only" for="searchPageInput">검색어</label><input id="searchPageInput" name="q" type="search" style="flex:1;height:52px;border:1px solid var(--line-2);border-radius:999px;background:var(--panel);padding:0 22px"><button class="pill" type="submit" style="height:52px">검색</button></form>'
              '<p class="muted" data-search-count style="margin:18px 0 0"></p><div class="list" data-search-results></div></div>')
    write('/search/', layout('검색', search, path='/search/', noindex=True), index=False)

    notfound = ('<div class="wrap sec"><div class="soon-box"><span class="chip">404</span><h2>PAGE NOT FOUND</h2><p>주소가 바뀌었거나 없는 페이지입니다. 검색하거나 홈에서 다시 시작해 주세요.</p>'
                '<form action="/search/" style="display:flex;gap:10px;width:100%;max-width:520px"><label class="sr-only" for="nf">검색</label><input id="nf" name="q" type="search" style="flex:1;height:48px;border:1px solid var(--line-2);border-radius:999px;background:var(--bg);padding:0 18px"><button class="pill" type="submit">검색</button></form>'
                '<a class="pill ghost" href="/">홈으로</a></div></div>')
    (ROOT / '404.html').write_text(layout('페이지를 찾을 수 없습니다', notfound, path='/404.html', noindex=True), encoding='utf-8')


# ───────────────────────── 옛 주소 연결 ─────────────────────────
# ───────────────────────── sitemap · robots · search ─────────────────────────
def write_indexnow_key():
    """IndexNow 소유 확인 파일을 사이트 루트에 둔다. 내용은 키 한 줄뿐이다."""
    cfg = json.loads((CONTENT / 'indexnow.json').read_text(encoding='utf-8'))
    key = str(cfg.get('key', '')).strip()
    if not re.fullmatch(r'[0-9a-f]{32}', key):
        raise SystemExit('indexnow.json key must be 32 lowercase hex characters')
    (ROOT / f'{key}.txt').write_text(key, encoding='utf-8')


def build_meta_files():
    rows = []
    for p in sorted(PAGES, key=lambda p: p['url']):
        extra = ''
        pair = intl_hubs.HREFLANG_PAIRS.get(p['url'])
        if pair:
            ko_url, en_url = pair
            extra = (
                f'<xhtml:link rel="alternate" hreflang="ko" href="{BASE}{ko_url}"/>'
                f'<xhtml:link rel="alternate" hreflang="en" href="{BASE}{en_url}"/>'
                f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{ko_url}"/>'
            )
        rows.append(f'  <url><loc>{BASE}{p["url"]}</loc><lastmod>{p["lastmod"]}</lastmod>{extra}</url>\n')
    urls = ''.join(rows)
    (ROOT / 'sitemap.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        f'{urls}</urlset>\n', encoding='utf-8')
    (ROOT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nAllow: /src/mint.css\nAllow: /src/mint.js\nDisallow: /src/\nDisallow: /search/\nDisallow: /README.md\nDisallow: /CLAUDE.md\nDisallow: /AGENTS.md\nDisallow: /.github/\n\nSitemap: {BASE}/sitemap.xml\n', encoding='utf-8')
    (ROOT / 'search-index.json').write_text(json.dumps(sorted(SEARCH, key=lambda s: s['d'], reverse=True), ensure_ascii=False), encoding='utf-8')
    write_indexnow_key()


WEEKLY_DIR = CONTENT / 'weekly'


def prepare_weekly():
    """지난 주 스냅샷이 없으면 한 번 읽어 저장한다 (푸터 링크가 있는지 알려면 페이지 빌드보다 먼저 해야 함)."""
    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
    y, w, start, end = weekly.last_week(dt.date.fromisoformat(TODAY))
    f = WEEKLY_DIR / f'{y}-w{w:02d}.json'
    if not f.exists():
        snap = weekly.fetch_snapshot(SITE.get('supabase') or {}, y, w, start, end)
        if snap:
            f.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def build_weekly():
    """지난 주 팬 보드 인기 글(댓글 수 기준). 스냅샷이 하나도 없으면 페이지를 만들지 않는다."""
    snaps = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(WEEKLY_DIR.glob('*.json'), reverse=True)]
    if not snaps:
        return

    def issue_body(sn):
        rows = ''.join(
            f'<li style="padding:14px 0;border-bottom:1px solid var(--line,#2a2f3d)"><small>{i}위 · {esc(r["channel"])} · {esc(r["created"])}</small><br>'
            f'<a href="/community/?ch={quote(r["channel"])}"><b>{esc(r["title"])}</b></a><br>'
            f'<small>{esc(r["nickname"])} · 댓글 {r["comments"]}개</small></li>'
            for i, r in enumerate(sn['top'], 1))
        chans = ' · '.join(f'{esc(k)} {v}' for k, v in sn['channels'].items())
        return (f'<div class="wrap sec" style="padding-top:36px;max-width:960px;margin-left:0">'
                f'<p>{esc(sn["start"])} ~ {esc(sn["end"])} · 새 글 {sn["posts"]}편 · 댓글 {sn["comments"]}개<br><small>{chans}</small></p>'
                f'<ol style="list-style:none;padding:0;margin:16px 0">{rows}</ol>'
                f'<div style="display:flex;gap:10px;flex-wrap:wrap"><a class="pill" href="/community/">팬 보드에서 이어 얘기하기</a>'
                f'<a class="pill ghost" href="/weekly/">지난 주간 베스트</a></div></div>')

    for sn in snaps:
        label = f'{sn["start"][5:].replace("-", ".")} ~ {sn["end"][5:].replace("-", ".")}'
        body = page_head(f'WEEKLY<span class="accent">.</span> <span class="kr">{label} 팬 보드 베스트</span>',
                         '지난 한 주 팬 보드에서 이야기가 가장 많이 오간 글이에요. 순위는 댓글 수로만 정해요.',
                         [('주간 베스트', '/weekly/'), (label, '')]) + issue_body(sn)
        write(f'/weekly/{sn["id"]}/', layout(f'주간 팬 보드 베스트 {label}', body, path=f'/weekly/{sn["id"]}/',
                                          description=f'{label} 팬 보드 인기 글', noindex=True), index=False, lastmod=sn['end'])
    latest = snaps[0]
    # 새 글이 기준(MIN_POSTS)보다 적은 주는 호를 내지 않는다. 그때 옛 호가 '지난주'처럼 보이지 않게 오늘 기준 날짜를 함께 적는다.
    _, _, w_start, w_end = weekly.last_week(dt.date.fromisoformat(TODAY))
    fresh = latest['start'] == w_start.isoformat()
    gap = (f'지난주({w_start:%m.%d} ~ {w_end - dt.timedelta(days=1):%m.%d})에는 순위를 매길 만큼 글이 모이지 않았어요. '
           f'아래는 가장 최근에 나온 {latest["start"][5:].replace("-", ".")} ~ {latest["end"][5:].replace("-", ".")} 호예요.')
    archive = ''.join(f'<li><a href="/weekly/{sn["id"]}/">{esc(sn["start"])} ~ {esc(sn["end"])} · 글 {sn["posts"]}편</a></li>' for sn in snaps)
    body = page_head('WEEKLY<span class="accent">.</span> <span class="kr">주간 팬 보드 베스트</span>',
                     f'{"매주 월요일, 지난 한 주 팬 보드 인기 글을 모아요." if fresh else gap}', [('주간 베스트', '')]) + issue_body(latest) + \
        f'<div class="wrap prose" style="max-width:960px;margin-left:0"><h2>지난 호</h2><ul>{archive}</ul></div>'
    write('/weekly/', layout('주간 팬 보드 베스트', body, path='/weekly/', description='지난 한 주 SFANDOM 팬 보드 인기 글', noindex=True), index=False)


def build_feeds():
    """전체 · 리그별 · 팀별 RSS 와 구독 안내 페이지(/feed/)."""
    out = ROOT / 'feed'
    (out / 'team').mkdir(parents=True, exist_ok=True)

    def put(rel: str, title: str, desc: str, arts: list):
        (out / rel).write_text(feeds.render(BASE, f'/feed/{rel}', title, desc, arts), encoding='utf-8')

    put('all.xml', 'SFANDOM 전체 소식', 'SFANDOM의 뉴스 · 분석 · 매거진 최신 글', ARTICLES)
    league_links = [('all', '전체', '/feed/all.xml', len(ARTICLES))]
    for lg in ('mlb', 'nba', 'nfl', 'soccer'):
        arts = [a for a in ARTICLES if str(a.league).lower() == lg]
        if arts:
            put(f'{lg}.xml', f'SFANDOM {feeds.LEAGUE_NAME[lg]} 소식', f'SFANDOM {feeds.LEAGUE_NAME[lg]} 최신 글', arts)
            league_links.append((lg, feeds.LEAGUE_NAME[lg], f'/feed/{lg}.xml', len(arts)))
    feed_icons = {'all': '🌟', 'mlb': '⚾', 'nba': '🏀', 'nfl': '🏈', 'soccer': '⚽'}
    chips = ''.join(
        f'<a class="feed-league-link" href="{u}" title="{esc(n)} RSS 주소 열기">'
        f'<span class="feed-league-icon" aria-hidden="true">{feed_icons.get(key, "🔔")}</span>'
        f'<span class="feed-league-name">{esc(n)} 소식</span><small>{c}편</small></a>'
        for key, n, u, c in league_links)
    blocks = ''
    for lg, teams in feeds.TEAMS.items():
        cells = ''
        for abbr, _, _, name in teams:
            arts = [a for a in ARTICLES if abbr in feeds.team_matches(a, lg)]
            if not arts:
                continue
            put(f'team/{lg}-{abbr.lower()}.xml', f'SFANDOM {name} 소식', f'SFANDOM의 {name} 관련 글', arts)
            cells += (f'<a class="feed-team-card" href="/feed/team/{lg}-{abbr.lower()}.xml"'
                      f' title="{esc(name)} RSS 주소 열기">'
                      f'{badge(abbr, team_color(abbr, lg), league=lg)}'
                      f'<span class="feed-team-name">{esc(name)}</span>'
                      f'<small class="feed-team-count">{len(arts)}편</small>'
                      f'<span class="feed-team-arrow" aria-hidden="true">↗</span></a>')
        if cells:
            blocks += (f'<section class="feed-league-section" aria-label="{lg.upper()} 팀별 소식">'
                       f'<h2 class="feed-league-heading"><span aria-hidden="true">{feed_icons.get(lg, "⭐")}</span>'
                       f' {lg.upper()} <small>내 팀 고르기</small></h2>'
                       f'<div class="feed-team-grid">{cells}</div></section>')
    body = page_head('MY TEAM<span class="accent">.</span> <span class="kr">🔔 내 팀 구독</span>',
                     '응원하는 팀이 있다면 여기로! 팀별 새 글을 나만의 RSS 리더에 모아 보세요.', [('내 팀 구독', '')]) + (
        f'<div class="wrap sec feed-page-wrap">'
        f'<div class="feed-intro"><span class="feed-intro-icon" aria-hidden="true">💌</span>'
        f'<div><strong>어떤 팀이 좋아요?</strong><p>아래에서 종목이나 팀을 골라보세요. 숫자는 지금 읽을 수 있는 글 수예요.</p></div></div>'
        f'<h2 class="feed-subheading">🌈 리그별 소식 보기</h2>'
        f'<div class="feed-league-grid">{chips}</div>'
        f'{blocks}'
        f'<div class="feed-guide"><h2>💡 구독하는 방법</h2>'
        f'<p>원하는 팀을 누르면 RSS 주소가 열려요. 주소를 복사해서 Feedly나 Inoreader 같은 RSS 리더에 등록하면 새 글을 한곳에서 볼 수 있어요.</p>'
        f'<p class="feed-guide-note">※ RSS는 앱 알림이나 자동 회원 가입이 아니에요. 아직 글이 없는 팀은 첫 글이 발행되면 목록에 나타납니다.</p>'
        f'</div></div>')
    write('/feed/', layout('RSS 구독', body, path='/feed/', description='SFANDOM 전체·리그별·팀별 RSS 구독 안내'))



# ───────────────────────── 종목별 경기 센터 · 외부 확인 스냅샷 ─────────────────────────
def game_snapshot() -> dict:
    path = CONTENT / 'games-snapshot.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        data = data if isinstance(data.get('leagues'), dict) else {'leagues': {}}
    except (OSError, ValueError, TypeError):
        data = {'leagues': {}}
    try:  # NPB는 별도 수집기(sync_npb.py)가 채우는 파일에서 합친다
        extra = json.loads((CONTENT / 'npb-snapshot.json').read_text(encoding='utf-8')).get('leagues', {})
        if isinstance(extra, dict):
            data['leagues'].update({k: v for k, v in extra.items() if isinstance(v, dict)})
    except (OSError, ValueError, TypeError):
        pass
    return data


SCORE_LABELS = {
    'scheduled': '예정', 'live': '진행 중 · 확인 시각 기준',
    'final': '종료', 'postponed': '연기', 'cancelled': '취소',
}
SCORE_LEAGUES = (('MLB', '⚾'), ('NBA', '🏀'), ('NFL', '🏈'), ('NHL', '🏒'), ('NPB', '⚾'))


def game_clock(kst: str) -> dt.datetime | None:
    try:
        value = dt.datetime.fromisoformat(kst)
        return value if value.tzinfo else None
    except (TypeError, ValueError):
        return None


CREST_DIRS = {'nfl': ('nfl/2026', 'png'), 'nhl': ('nhl/2026-27', 'svg')}
CREST_ALIAS = {'nhl': {'LA': 'lak', 'NJ': 'njd', 'SJ': 'sjs', 'TB': 'tbl'}, 'nfl': {'WAS': 'wsh', 'JAC': 'jax', 'LAC': 'lac'}}


def crest_url(league: str, abbr: str) -> str:
    """NFL·NHL 로고 파일(assets/teams/nfl/2026, nhl/2026-27)의 사이트 경로. 파일이 없으면 빈 문자열."""
    d = CREST_DIRS.get(league)
    if not d:
        return ''
    key = CREST_ALIAS.get(league, {}).get(abbr.upper(), abbr.lower())
    rel = f'assets/teams/{d[0]}/{key}.{d[1]}'
    return f'/{rel}' if (ROOT / rel).is_file() else ''


def score_team(g: dict, side: str, state: str) -> str:
    """경기 행의 팀 표시. 저장소에 로고가 있는 리그(NBA·MLB·NFL·NHL)는 예정·진행·종료 모두 팀 로고로, 나머지는 약자 글자로 보여 준다."""
    abbr, name = str(g.get(side, '?')), g.get(f'{side}_name', '')
    league = str(g.get('league', '')).lower()
    if league == 'nba':
        # ESPN 약자(NY·GS·NO·SA·UTAH·WSH)를 저장소 로고 파일 이름과 맞춘다.
        abbr = {'NY': 'NYK', 'GS': 'GSW', 'NO': 'NOP', 'SA': 'SAS', 'UTAH': 'UTA', 'WSH': 'WAS'}.get(abbr.upper(), abbr)
    if state in ('scheduled', 'live', 'final') and league in ('nba', 'mlb') and league in LOGO_SOURCES and (ROOT / 'assets' / 'teams' / league / f'{abbr.lower()}.svg').exists():
        return f'<span class="sf-scores__logo" title="{esc(name)}">{badge(abbr, team_color(abbr, league), "", league=league)}</span>'
    crest = crest_url(league, abbr) if state in ('scheduled', 'live', 'final') else ''
    if crest:
        ckey = crest.removeprefix('/assets/teams/')  # 다른 리그 로고와 같은 면적 통일 방식으로 크기를 맞춘다(2026-11-08)
        cst = f' style="{logo_style(ckey, LOGO_FIT_PLAIN)}"' if ckey in LOGO_BOXES else ''
        label = canonical_team(league, name or abbr) or name or abbr
        sport = sport_of(league)
        return (f'<span class="sf-scores__logo" title="{esc(label)}"><span class="tlogo-wrap crest" data-team="{esc(label)}" data-sport="{esc(sport)}" title="{esc(label)}">'
                f'<img class="tlogo" src="{crest}" alt="{esc(label)}"{cst} width="64" height="64" loading="lazy" decoding="async"></span></span>')
    return f'<b title="{esc(name)}">{esc(abbr)}</b>'


def game_card(g: dict, stale: bool = False, checked_at: str = '') -> str:
    when = game_clock(g.get('start_kst', ''))
    if not when:
        return ''
    state = g.get('status')
    if state not in SCORE_LABELS:
        return ''
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    label = SCORE_LABELS[state]
    if state == 'scheduled' and when < now - dt.timedelta(minutes=20):
        label = '결과 확인 중'
    elif stale and state == 'live':
        label = '마지막 확인 당시 진행 중'
    elif stale and state == 'scheduled':
        label = '예정 · 갱신 지연'
    scores = ''
    if state in ('live', 'final'):
        try:
            av, hv = int(g['away_score']), int(g['home_score'])
            if 0 <= av <= 300 and 0 <= hv <= 300:
                scores = f'<strong class="sf-scores__numbers">{hv}<span>:</span>{av}</strong>'
        except (ValueError, TypeError, KeyError):
            pass
    url = str(g.get('source_url', ''))
    url = url if url.startswith('https://www.espn.com/') else ''
    row_tag, link = ('a', f' href="{esc(url)}" target="_blank" rel="noopener"') if url else ('div', '')
    badge_text = '자료 시각 기준'
    if state == 'final':
        badge_text = 'FINAL'
    elif state == 'live' and not stale:
        badge_text = 'LIVE · 지연 제공'
    return (f'<{row_tag} class="sf-scores__game" data-score-state="{esc(state)}" data-score-start="{esc(g["start_kst"])}" data-score-checked="{esc(checked_at)}"{link}>'
            f'<span class="sf-scores__time"><time datetime="{esc(g["start_kst"])}">{when.strftime("%m.%d %H:%M")}</time>'
            f'<small>{esc(label)}</small></span>'
            f'<span class="sf-scores__teams">{score_team(g, "home", state)}'
            f'<i aria-hidden="true">VS</i>{score_team(g, "away", state)}</span>'
            f'{scores}<span class="sf-scores__tag">{esc(badge_text)}</span>'
            f'</{row_tag}>')


def game_age(checked_at: str) -> tuple[str, bool]:
    checked = game_clock(checked_at)
    if not checked:
        return '확인 시각 없음', True
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    return (checked.astimezone(now.tzinfo).strftime('%m.%d %H:%M KST'),
            now - checked > dt.timedelta(hours=2))


def game_sections(brief: bool = False) -> str:
    snapshot = game_snapshot()
    output = []
    for league, icon in SCORE_LEAGUES:
        if brief and HOME_HIDE_MLB and league == 'MLB':
            continue
        details = snapshot.get('leagues', {}).get(league) or {}
        verified, stale = game_age(details.get('checked_at', ''))
        games = [g for g in details.get('games', []) if game_clock(g.get('start_kst', ''))]
        games.sort(key=lambda g: (g.get('start_kst', ''), g.get('id', '')))
        if brief:
            now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
            limit = 4 if league == 'MLB' else 2
            # 홈 미리보기: 앞으로 열릴(또는 진행 중인) 경기를 먼저, 모자라면 가장 최근 종료 경기로 채운다
            cutoff = now - dt.timedelta(minutes=20)
            ahead = [g for g in games if g.get('status') in ('scheduled', 'live') and game_clock(g['start_kst']) >= cutoff]
            behind = [g for g in games if g not in ahead]
            games = ahead[:limit] + behind[-(limit - len(ahead[:limit])):] if len(ahead) < limit else ahead[:limit]
            games.sort(key=lambda g: g['start_kst'])
        else:
            games = games[-50:]
        cards = ''.join(game_card(g, stale, details.get('checked_at', '')) for g in games)
        if details.get('no_games_today') and league == 'NPB' and details.get('checked_at', '')[:10] == TODAY:
            cards = '<p class="sf-scores__empty">오늘은 NPB 공식 일정에 경기가 없어요. 아래는 지난 경기 기록이에요.</p>' + cards
        if not cards:
            cards = '<p class="sf-scores__empty">이 시간대에 확인된 경기 정보가 아직 없어요. 다음 자료 갱신을 조금만 기다려 주세요.</p>'
        note = ' · 일부 날짜 확인 지연' if details.get('coverage') == 'partial' else ''
        if details.get('error'):
            note += ' · 외부 자료 확인 지연'
        output.append(f'<section class="sf-scores__league" data-league="{league}" aria-label="{league} 경기 결과와 일정">'
                      f'<div class="sf-scores__league-head"><h3>{icon} {league}</h3>'
                      f'<small>확인 {esc(verified)}{esc(note)}</small></div>'
                      f'<div class="sf-scores__rows">{cards}</div></section>')
    return ''.join(output)


def art_start(a: Article):
    """분석글 머리말 kst('10.27 18:30' / '10.20 final')를 한국시간 datetime으로. 시각이 없으면 None."""
    m = re.match(r'(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})', getattr(a, 'kst', '') or '')
    if not m:
        return None
    return dt.datetime(kst_year(a.date, m[1]), int(m[1]), int(m[2]), int(m[3]), int(m[4]), tzinfo=dt.timezone(dt.timedelta(hours=9)))


def art_game_card(a: Article) -> str:
    """홈 경기 패널에서 외부 기록이 없는 종목(KBO·축구)을 분석글로 잇는 카드."""
    day, _, clock = (getattr(a, 'kst', '') or '').partition(' ')
    final = clock == 'final'
    start = art_start(a)
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    when = day if final else f'{day} {clock}'.strip()
    label = '종료 · 복기' if final else ('지난 경기 · 분석' if start and start < now - dt.timedelta(hours=3) else '예정 · 분석')
    return (f'<a class="sf-scores__game" href="{a.url}">'
            f'<span class="sf-scores__time"><time>{esc(when)}</time><small>{esc(label)}</small></span>'
            f'<span class="sf-scores__teams"><span class="sf-scores__logo" title="{esc(team_pair(a)[0])}">{ta_mark(a, team_pair(a)[0])}</span>'
            f'<i aria-hidden="true">VS</i><span class="sf-scores__logo" title="{esc(team_pair(a)[1])}">{ta_mark(a, team_pair(a)[1])}</span></span>'
            f'<span class="sf-scores__tag">{"복기 보기" if a.kind == "news" else "분석 보기"}</span></a>')


def art_cards(league: str, limit: int) -> str:
    # 분석글 + 끝난 축구 경기 복기(뉴스, 머리말 kst가 '10.29 final' 꼴)를 함께 홈 경기 카드로 쓴다
    pool = [a for a in ARTICLES if (a.kind == 'analysis' or (a.kind == 'news' and (getattr(a, 'kst', '') or '').endswith('final')))
            and a.league == league and getattr(a, 'away', '') and getattr(a, 'home', '')
            and not getattr(a, 'hide_home', False)]
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    ahead = sorted([a for a in pool if art_start(a) and art_start(a) >= now - dt.timedelta(hours=1)], key=art_start)
    rest = sorted([a for a in pool if a not in ahead], key=lambda a: (a.date, getattr(a, 'priority', 0)), reverse=True)
    fresh = (now - dt.timedelta(days=3)).date().isoformat()  # 최근 3일 이내 경기만 먼저 보여 주고, 하나도 없을 때만 가장 최근 3경기로 채운다
    chosen = ahead + [a for a in rest if a.date >= fresh]
    if not chosen:
        chosen = rest[:3]
    return ''.join(art_game_card(a) for a in chosen[:limit])


def ucl_card() -> str:
    """홈 축구 구간 상단: 유럽 대회(챔피언스·유로파리그) 일정 카드. 경기·시각·점수는 src/content/uel_md5.json(유로파리그)에서 읽고,
    그 데이터가 없거나 숨김 기한이 지나면 ucl_md5.json(챔피언스리그)을 쓴다.
    점수는 경기가 끝난 뒤 해당 경기에 "s": [홈, 원정]을 넣으면 VS 자리에 표시되고, "href"를 넣으면 그 경기 분석글로 연결된다(반자동)."""
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    d = None
    for name in ('today_board.json', 'uel_md5.json', 'ucl_md5.json'):
        try:
            cand = json.loads((ROOT / 'src' / 'content' / name).read_text(encoding='utf-8'))
        except Exception:
            continue
        if today <= cand.get('hide_after', '9999-12-31'):
            d = cand
            break
    if not d:
        return ''
    board = d.get('variant') == 'board'
    uel = board or d.get('variant') == 'uel'
    full = d.get('title', '오늘의 주요경기') if board else 'UEFA ' + ('EUROPA LEAGUE' if uel else 'CHAMPIONS LEAGUE')

    def mark(name_key: str, ko: str) -> str:
        b = soccer_badge(name_key)
        return b if b else f'<span class="ucl-chip" title="{esc(ko)}">{esc(ko[:2])}</span>'

    bracket = d.get('variant') == 'bracket'

    def row(m: dict, when: str = '') -> str:
        (hk, hn), (ak, an) = m['h'], m['a']
        sc = m.get('s')
        mid = f'<b class="ucl-score">{sc[0]}<i>:</i>{sc[1]}</b>' if sc else '<i class="ucl-vs">VS</i>'
        inner = (f'<span class="ucl-nm l">{esc(hn)}</span><span class="ucl-lg">{mark(hk, hn)}</span>{mid}'
                 f'<span class="ucl-lg">{mark(ak, an)}</span><span class="ucl-nm r">{esc(an)}</span>')
        if m.get('lg'):
            inner += f'<em class="ucl-tag">{esc(m["lg"])}</em>'
        if bracket:  # 대진표: 로고 → 팀 이름 → 지난 경기 결과("점수 승무패 · 상대전")
            def side(key: str, ko: str, prev: str) -> str:
                res, _, opp = prev.partition(' · ')
                score, _, wdl = res.partition(' ')
                tone = {'승': 'w', '무': 'd', '패': 'l'}.get(wdl, 'd')
                return (f'<span class="br-team"><span class="ucl-lg">{mark(key, ko)}</span><span class="br-nm">{esc(ko)}</span>'
                        f'<span class="br-res"><em class="{tone}">{esc(wdl)}</em><b>{esc(score)}</b></span>'
                        f'<small>{esc(opp)}</small></span>')
            body = f'<time class="br-time">{esc(when)}</time>' + side(hk, hn, m['p'][0]) + mid + side(ak, an, m['p'][1])
            if m.get('href'):
                return f'<li><a href="{esc(m["href"])}" aria-label="{esc(hn)} 대 {esc(an)} 분석 보기">{body}</a></li>'
            return f'<li><div>{body}</div></li>'
        if m.get('href'):
            return f'<li class="has-an"><a href="{esc(m["href"])}" aria-label="{esc(hn)} 대 {esc(an)} 분석 보기">{inner}<em class="ucl-an">분석</em></a></li>'
        return f'<li>{inner}</li>'

    cols = ''
    for day in d['days']:
        if bracket:  # 시각 묶음 없이 한 판(3×3)으로, 순서는 "pos"
            games = sorted(((x.get('pos', 99), s['time'], x) for s in day['slots'] for x in s['matches']), key=lambda g: g[:2])
            cols += (f'<div class="ucl-day"><h4>{esc(day["label"])}<small>{esc(day["note"])}</small></h4>'
                     f'<ul class="br-grid">{"".join(row(x, t) for _, t, x in games)}</ul></div>')
            continue
        slots = ''.join(f'<div class="ucl-slot"><div class="ucl-slot-h"><b class="ucl-time">{esc(s["time"])}</b>'
                        f'<span class="ucl-cnt">KST · {len(s["matches"])}경기</span></div>'
                        f'<ul>{"".join(row(m) for m in s["matches"])}</ul></div>' for s in day['slots'])
        cols += f'<div class="ucl-day"><h4>{esc(day["label"])}<small>{esc(day["note"])}</small></h4><div class="ucl-slots">{slots}</div></div>'
    total = sum(len(s['matches']) for day in d['days'] for s in day['slots'])
    return (f'<div class="ucl-card{" uel" if uel else ""}{" board" if board else ""}{" br" if bracket else ""}" aria-label="{full} {esc(d["sub"])} 일정"><div class="ucl-top"><strong>{full}</strong>'
            f'<span class="ucl-date">{esc(d["sub"])} · {total}경기</span></div><div class="ucl-grid">{cols}</div>'
            f'<p class="ucl-note">{esc(d["note"])}</p></div>')


def game_scroll() -> tuple[str, list]:
    """홈 경기 패널: 야구·농구·축구를 한 스크롤 안에 종목별 구간으로 나눠 보여 준다."""
    snapshot = game_snapshot()
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))

    def snap_cards(league: str, limit: int, recent: int = 0) -> tuple[str, str]:
        """recent>0이면 가장 최근에 끝난 경기 recent개를 먼저 넣고, 나머지는 앞으로 열릴 경기로 채운다(농구: 끝난 결과도 홈에서 보이게)."""
        details = snapshot.get('leagues', {}).get(league) or {}
        verified, stale = game_age(details.get('checked_at', ''))
        games = sorted([g for g in details.get('games', []) if game_clock(g.get('start_kst', ''))],
                       key=lambda g: (g.get('start_kst', ''), g.get('id', '')))
        cutoff = now - dt.timedelta(minutes=20)
        ahead = [g for g in games if g.get('status') in ('scheduled', 'live') and game_clock(g['start_kst']) >= cutoff]
        behind = [g for g in games if g not in ahead]
        if recent:
            finals = [g for g in behind if g.get('status') == 'final'][-recent:]
            picked = finals + ahead[:limit - len(finals)]
        else:
            picked = ahead[:limit] + (behind[-(limit - len(ahead[:limit])):] if len(ahead) < limit else [])
        picked.sort(key=lambda g: g['start_kst'])
        return ''.join(game_card(g, stale, details.get('checked_at', '')) for g in picked), verified

    base_cards, base_ver = '', ''
    for lg in (('NPB',) if HOME_HIDE_MLB else ('MLB', 'NPB')):
        c, v = snap_cards(lg, 4)
        base_cards, base_ver = base_cards + c, base_ver or v
    hoops_cards, hoops_ver = snap_cards('NBA', 8, recent=4)
    groups = (
        ('야구', '⚾', base_cards, 'NPB'),
        ('농구', '🏀', hoops_cards, f'NBA · 확인 {hoops_ver}'),
        ('축구', '⚽', ucl_card() + art_cards('SOCCER', 6), 'UEFA 유럽 대회 · 해외·국내 축구 · SFANDOM 분석 경기'),
    )
    out = []
    filled = tuple(g for g in groups if g[2])
    if filled:  # 보여 줄 경기가 없는 종목(예: 비시즌 야구)은 구간과 탭을 함께 숨긴다
        groups = filled
    for name, icon, cards, note in groups:
        if not cards:
            cards = '<p class="sf-scores__empty">이 시간대에 확인된 경기 정보가 아직 없어요. 다음 자료 갱신을 조금만 기다려 주세요.</p>'
        out.append(f'<section class="sf-scores__league" data-league="{name}" aria-label="{name} 경기 결과와 일정">'
                   f'<div class="sf-scores__league-head"><h3>{icon} {name}</h3><small>{esc(note)}</small></div>'
                   f'<div class="sf-scores__rows">{cards}</div></section>')
    return ''.join(out), [g[0] for g in groups]


def game_preview() -> str:
    # 종목 탭: 자바스크립트가 켜지면 탭이 구간 이동 단추가 되고, 꺼져 있으면 세 종목이 그대로 이어서 보입니다.
    sections, order = game_scroll()
    tabs_html = ''.join(f'<button type="button" role="tab" data-score-tab="{lg}" aria-selected="{"true" if lg == order[0] else "false"}">{lg}</button>' for lg in order)
    return (f'<section class="wrap sf-scores sf-scores--preview" aria-labelledby="scorePreviewTitle" data-score-tabs>'
            f'<div class="sf-scores__heading"><div><span class="sf-scores__eyebrow">GAME CENTER · KST</span>'
            f'<h2 id="scorePreviewTitle">경기 일정 <span>·</span> 최종 결과</h2>'
            f'<p>{" · ".join(order)} · 외부 기록 제공처 확인 시각 기준</p></div>'
            f'<a class="pill" href="/games/">전체 경기 보기 →</a></div>'
            f'<div class="sf-scores__tabs" role="tablist" aria-label="종목" hidden>{tabs_html}</div>'
            f'<div class="sf-scores__scroll" tabindex="0" aria-label="종목별 경기 목록 스크롤">{sections}</div></section>')


def games_ld(snapshot: dict) -> list:
    """경기 일정 페이지의 구조화 데이터: 페이지(CollectionPage)와 화면에 보이는 경기 목록(SportsEvent).
    기록 제공처가 준 팀 이름·시작 시각만 쓰고, 점수는 넣지 않는다(화면의 확정 점수만 사실로 둔다)."""
    sport = {'MLB': 'Baseball', 'NBA': 'Basketball', 'NFL': 'American football', 'NHL': 'Ice hockey', 'NPB': 'Baseball'}
    items = []
    for league, _icon in SCORE_LEAGUES:
        games = [g for g in (snapshot.get('leagues', {}).get(league) or {}).get('games', []) if game_clock(g.get('start_kst', ''))]
        games.sort(key=lambda g: (g.get('start_kst', ''), g.get('id', '')))
        for g in games[-50:]:
            home, away = g.get('home_name') or g.get('home'), g.get('away_name') or g.get('away')
            if not (home and away):
                continue
            place = event_place(game_clock(g['start_kst']), home, away, g.get('venue_name'))
            if not place:
                continue
            items.append({'@type': 'SportsEvent', 'location': place, 'name': f'{home} vs {away}', 'sport': sport.get(league, league),
                          'startDate': game_clock(g['start_kst']).isoformat(),
                          'homeTeam': {'@type': 'SportsTeam', 'name': home}, 'awayTeam': {'@type': 'SportsTeam', 'name': away}})
    page = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': '어제 경기 결과·오늘 경기 일정 (한국시간)',
            'alternateName': "Yesterday's scores and today's games (KST)", 'url': f'{BASE}/games/', 'inLanguage': 'ko-KR',
            'isPartOf': {'@id': f'{BASE}/#website'}}
    if items:
        page['mainEntity'] = {'@type': 'ItemList', 'numberOfItems': len(items),
                              'itemListElement': [{'@type': 'ListItem', 'position': i, 'item': e} for i, e in enumerate(items, 1)]}
    return [page, breadcrumb_ld([('GAME CENTER', '/games/')])]


def build_games() -> None:
    snapshot = game_snapshot()
    updated, _stale = game_age(snapshot.get('updated_at', ''))
    shown = [lg for lg, _i in SCORE_LEAGUES if (snapshot.get('leagues', {}).get(lg) or {}).get('games')] or ['NBA']
    intro = page_head('GAME <span class="accent">CENTER.</span>',
        f'어제 끝난 경기의 최종 점수와 오늘 열리는 {"·".join(shown)} 경기 일정을 한국시간으로 볼 수 있어요. '
        '실시간 중계가 아니라, 외부 기록 제공처가 마지막으로 확인한 시각을 기준으로 해요. '
        "Yesterday's final scores and today's games, in Korea time (KST).",
        [('GAME CENTER', '')])
    body = (intro + f'<div class="wrap sf-scores sf-scores--page">'
            f'<div class="sf-scores__heading"><div><span class="sf-scores__eyebrow">SCORES & FIXTURES · KST</span>'
            f'<h2>종목별 경기 현황</h2><p>최종 수집 시각 {esc(updated)} · ESPN 경기 기록 보조 자료. '
            f'점수와 경기 상태는 출처 페이지에서 다시 확인할 수 있어요.</p></div></div>'
            f'<div class="sf-scores__grid">{game_sections()}</div>'
            f'<p class="sf-scores__foot">※ 예정 시간이 지났다고 끝난 경기로 치지 않아요. '
            f'기록 제공처가 확정한 점수만 FINAL로 보여 드리고, 자료가 늦어지면 마지막으로 확인한 시각을 같이 적어요. '
            f'NPB는 npb.jp 첫 화면 속보 기준이라 오늘 경기 위주로 갱신돼요. KBO는 공식 사이트가 자동 수집을 허용하지 않아 이 페이지에서는 빠져 있어요.</p></div>')
    write('/games/', layout(f'어제 경기 결과·오늘 경기 일정 (한국시간) · {" ".join(shown)} Scores', body, path='/games/',
         description=f'어제 끝난 {"·".join(shown)} 경기의 최종 점수와 오늘 열리는 경기 일정을 한국시간으로 정리했어요. '
                     "Yesterday's final scores and today's games in Korea time.", ld=games_ld(snapshot)),
         search={'u': '/games/', 't': '경기 일정·결과', 's': 'MLB NBA NFL NHL', 'k': 'GAME CENTER',
                 'd': TODAY.replace('-', '.'), 'x': '경기 스코어 및 일정 KST'})


def clean_generated():
    for d in GENERATED_DIRS:
        shutil.rmtree(ROOT / d, ignore_errors=True)


def special_picks(f: dict) -> tuple[str, list]:
    """특집(specials.json) 하나에 묶인 가장 최근 날짜의 경기 분석을 킥오프 순으로 돌려준다. 글 머리말의 special 값이 특집 id."""
    pool = [a for a in ARTICLES if getattr(a, 'special', '') == f['id'] and getattr(a, 'away', '') and getattr(a, 'home', '')]
    if not pool:
        return '', []
    day = max(a.date for a in pool)

    def when(a: Article):
        m = re.match(r'(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})', getattr(a, 'kst', '') or '')
        return tuple(int(x) for x in m.groups()) if m else (99, 99, 99, 99)
    return day, sorted([a for a in pool if a.date == day], key=when)[:f.get('count', 7)]


def special_links() -> str:
    out = ''
    for f in SPECIALS.get('features', []):
        if special_picks(f)[1]:
            out += f'<a href="/special/{f["id"]}/">{esc(f["kr"])} · {esc(f["short"])} →</a>'
    return out


def build_specials():
    """특집 페이지 /special/<id>/ — 같은 날 묶인 경기 분석을 한 화면 보드로. 특집이 늘면 specials.json에 항목만 추가한다."""
    for f in SPECIALS.get('features', []):
        day, picks = special_picks(f)
        if not picks:
            continue
        cards = ''.join(analysis_row(a, False) for a in picks)
        board = ('<div class="an-board"><div class="an-head" aria-hidden="true"><span>KST</span><span>MATCHUP</span>'
                 f'<span>핵심</span><span>변수</span><span>시선</span><span></span></div>{cards}</div>')
        url = f'/special/{f["id"]}/'
        body = (page_head(f'{esc(f["title_a"])} <span class="accent">{esc(f["title_b"])}</span> <span class="kr">{esc(f["kr"])}</span>', f['lede'],
                          [('SPECIAL', ''), (f['title_b'], '')])
                + f'<div class="wrap"><section class="sec" id="board" style="padding-top:40px"><div class="sec-head"><h2 class="sec-title">{day.replace("-", ".")} '
                  f'<span class="kr">{len(picks)}경기 · 한국시간</span></h2><a class="more" href="/analysis/">분석 전체 →</a></div>{board}</section>'
                  f'<section class="discuss"><div><h2>오늘 밤 경기 얘기는 팬 보드에서</h2><p>응원하는 팀, 기대되는 경기, 한 줄 평까지 편하게 남겨 주세요.</p></div>'
                  f'<a class="fb-icon" href="/community/" aria-label="팬 보드 들어가기">{talk_icon(30)}<span>팬 보드</span></a></section></div>')
        ld = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': f'{f["title_a"]} {f["title_b"]} · {f["kr"]}', 'url': BASE + url, 'inLanguage': 'ko-KR'}
        write(url, layout(f'{f["title_a"]} {f["title_b"]} · {f["kr"]} ({day.replace("-", ".")})', body, path=url, description=f['lede'],
              ld=[ld, breadcrumb_ld([('SPECIAL', ''), (f['title_b'], url)])], active='/analysis/'),
              lastmod=day, search={'u': url, 't': f'{f["title_a"]} {f["title_b"]} · {f["kr"]}', 's': f['short'], 'k': 'SPECIAL', 'd': day.replace('-', '.'),
                                   'x': ' '.join(f'{a.away} {a.home}' for a in picks)})


def build_en():
    """영어 안내 페이지와 6종목 허브. 빌드 파이프라인에서 만들어 다음 빌드에도 남긴다."""
    body = intl_hubs.english_landing_body(sys.modules[__name__])
    ld = [
        {'@context': 'https://schema.org', '@type': 'WebPage', 'name': EN_TITLE, 'url': BASE + '/en/',
         'inLanguage': 'en', 'description': EN_DESC, 'isPartOf': {'@id': f'{BASE}/#website'},
         'publisher': {'@id': f'{BASE}/#organization'},
         'keywords': 'Premier League, Champions League, NBA, MLB, NHL, NFL, V-League, KBL, NPB, KBO',
         'about': [{'@type': 'Thing', 'name': n} for n in (
             'Soccer', 'Basketball', 'Baseball', 'Volleyball', 'Ice hockey', 'American football')]},
        {'@context': 'https://schema.org', '@type': 'Organization', '@id': f'{BASE}/#organization',
         'name': 'SFANDOM', 'alternateName': '스팬덤', 'url': BASE + '/',
         'logo': {'@type': 'ImageObject', 'url': f'{BASE}/assets/brand/sfandom-mark-512.png'},
         'sameAs': [s['url'] for s in SITE['socials']]},
    ]
    write('/en/', layout(EN_TITLE, body, path='/en/', description=EN_DESC, clip_meta=False,
                         lang='en', ld=ld, active=''),
          search={'u': '/en/', 't': EN_TITLE, 's': 'English', 'k': 'INFO', 'd': TODAY.replace('-', '.'),
                  'x': EN_DESC})
    intl_hubs.build_english_hubs(sys.modules[__name__])


def main():
    clean_generated()
    prepare_weekly()
    prepare_kairo_magazine_media()
    build_home()
    for a in ARTICLES:
        build_article(a)
    build_lists()
    build_hubs()
    intl_hubs.build_korean_pro_hubs(sys.modules[__name__])
    build_specials()
    build_games()
    build_community()
    build_en()
    build_sitemap()
    build_static()
    build_links()
    build_feeds()
    build_weekly()
    build_meta_files()
    print(f'built {len(PAGES)} indexable pages, {len(ARTICLES)} articles')


if __name__ == '__main__':
    main()
