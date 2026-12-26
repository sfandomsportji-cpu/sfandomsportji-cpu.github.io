"""English sport hubs and Korean NHL/NFL hubs.

Team lists come from stored logo files and league index JSON. No invented scores.
"""
from __future__ import annotations

import html
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTENT = ROOT / 'src' / 'content'

esc = lambda s: html.escape(str(s or ''), quote=True)

HREFLANG_PAIRS = {
    '/': ('/', '/en/'),
    '/en/': ('/', '/en/'),
    '/nba/': ('/nba/', '/en/nba/'),
    '/en/nba/': ('/nba/', '/en/nba/'),
    '/mlb/': ('/mlb/', '/en/mlb/'),
    '/en/mlb/': ('/mlb/', '/en/mlb/'),
    '/nhl/': ('/nhl/', '/en/nhl/'),
    '/en/nhl/': ('/nhl/', '/en/nhl/'),
    '/nfl/': ('/nfl/', '/en/nfl/'),
    '/en/nfl/': ('/nfl/', '/en/nfl/'),
    '/analysis/': ('/analysis/', '/en/analysis/'),
    '/en/analysis/': ('/analysis/', '/en/analysis/'),
}

KBL_EN = {
    'seoul-samsung.png': 'Seoul Samsung Thunders',
    'goyang-sono.png': 'Goyang Sono Skygunners',
    'busan-kcc.png': 'Busan KCC Egis',
    'ulsan-hyundai-mobis.png': 'Ulsan Hyundai Mobis Phoebus',
    'changwon-lg.png': 'Changwon LG Sakers',
    'seoul-sk.png': 'Seoul SK Knights',
    'wonju-db.png': 'Wonju DB Promy',
    'suwon-kt.png': 'Suwon KT Sonicboom',
    'anyang-jung-kwan-jang.png': 'Anyang JungKwanJang Red Boosters',
    'daegu-kogas.png': 'Daegu KOGAS Pegasus',
}
WKBL_EN = {
    'yongin-samsung-life.png': 'Yongin Samsung Life Blueminx',
    'incheon-shinhan-bank.png': 'Incheon Shinhan Bank S-Birds',
    'asan-woori-bank.png': 'Asan Woori Bank Woori WON',
    'bucheon-hana-bank.png': 'Bucheon Hana Bank',
    'busan-bnk-sum.png': 'Busan BNK Sum',
    'cheongju-kb-stars.png': 'Cheongju KB Stars',
}
KOVO_M_EN = {
    'korean-air.png': 'Korean Air Jumbos',
    'hyundai-capital.png': 'Hyundai Capital Skywalkers',
    'woori-card.png': 'Woori Card Woori WON',
    'kb-insurance.png': 'KB Insurance Stars',
    'kepco.png': 'KEPCO Vixtorm',
    'ok-savings-bank.png': 'OK Savings Bank',
    'samsung-fire.png': 'Samsung Fire Bluefangs',
}
KOVO_W_EN = {
    'hyundai-construction.png': 'Hyundai E&C Hillstate',
    'heungkuk-life.png': 'Heungkuk Life Pink Spiders',
    'gs-caltex.png': 'GS Caltex Seoul KIXX',
    'ibk.png': 'IBK Altos',
    'korea-expressway.png': 'Korea Expressway Hi-Pass',
    'jung-kwan-jang.png': 'JungKwanJang Red Sparks',
    'soop-soopers.png': 'SOOP Superstars',
}
KBO_EN = {
    'kia': ('KIA Tigers', 'KIA 타이거즈'),
    'samsung': ('Samsung Lions', '삼성 라이온즈'),
    'lg': ('LG Twins', 'LG 트윈스'),
    'doosan': ('Doosan Bears', '두산 베어스'),
    'kt': ('KT Wiz', 'KT 위즈'),
    'ssg': ('SSG Landers', 'SSG 랜더스'),
    'lotte': ('Lotte Giants', '롯데 자이언츠'),
    'hanwha': ('Hanwha Eagles', '한화 이글스'),
    'nc': ('NC Dinos', 'NC 다이노스'),
    'kiwoom': ('Kiwoom Heroes', '키움 히어로즈'),
}
NPB_EN = {
    'chiba-lotte-marines.png': 'Chiba Lotte Marines',
    'chunichi-dragons.png': 'Chunichi Dragons',
    'fukuoka-softbank-hawks.png': 'Fukuoka SoftBank Hawks',
    'hanshin-tigers.png': 'Hanshin Tigers',
    'hiroshima-toyo-carp.png': 'Hiroshima Toyo Carp',
    'hokkaido-nippon-ham-fighters.png': 'Hokkaido Nippon-Ham Fighters',
    'orix-buffaloes.png': 'Orix Buffaloes',
    'saitama-seibu-lions.png': 'Saitama Seibu Lions',
    'tohoku-rakuten-golden-eagles.png': 'Tohoku Rakuten Golden Eagles',
    'tokyo-yakult-swallows.png': 'Tokyo Yakult Swallows',
    'yokohama-dena-baystars.png': 'Yokohama DeNA BayStars',
    'yomiuri-giants.png': 'Yomiuri Giants',
}
SOCCER_LEAGUES = (
    ('premier-league', 'Premier League', 'England'),
    ('la-liga', 'La Liga', 'Spain'),
    ('bundesliga', 'Bundesliga', 'Germany'),
    ('serie-a', 'Serie A', 'Italy'),
    ('ligue-1', 'Ligue 1', 'France'),
)


def lang_switch_html(path: str, lang: str) -> str:
    pair = HREFLANG_PAIRS.get(path)
    if not pair:
        return ''
    ko, en = pair
    if lang == 'en':
        return f'<p class="hub-lang"><a href="{ko}" hreflang="ko" lang="ko">한국어</a></p>'
    return f'<p class="hub-lang"><a href="{en}" hreflang="en" lang="en">English</a></p>'


def team_card(mark: str, name: str) -> str:
    if not mark:
        return ''
    return f'<div class="hub-team">{mark}<span>{esc(name)}</span></div>'


def team_grid(cards: list[str]) -> str:
    body = ''.join(c for c in cards if c)
    return f'<div class="hub-teams">{body}</div>' if body else ''


def file_logo(rel: str, name: str, sport: str, style: str = '') -> str:
    src = f'/assets/teams/{rel}'
    st = f' style="{style}"' if style else ''
    return (f'<span class="tlogo-wrap lg" data-team="{esc(name)}" data-sport="{esc(sport)}" title="{esc(name)}">'
            f'<img class="tlogo" src="{src}" alt="{esc(name)}"{st} width="56" height="56" loading="lazy" decoding="async"></span>')


def soccer_index() -> dict:
    path = ROOT / 'assets' / 'teams' / 'soccer' / '2026-27' / 'index.json'
    try:
        return json.loads(path.read_text(encoding='utf-8')).get('leagues') or {}
    except (OSError, ValueError):
        return {}


def pro_teams(folder: str) -> list[dict]:
    try:
        return json.loads((ROOT / 'assets' / 'teams' / folder / 'index.json').read_text(encoding='utf-8')).get('teams') or []
    except (OSError, ValueError):
        return []


def sport_cards(build) -> str:
    items = (
        ('Soccer', '/en/soccer/', 'Premier League, Champions League, La Liga, Bundesliga, Serie A, Ligue 1'),
        ('Basketball', '/en/basketball/', 'NBA, KBL, WKBL'),
        ('Baseball', '/en/baseball/', 'MLB, NPB, KBO'),
        ('Volleyball', '/en/volleyball/', 'V-League and global volleyball'),
        ('Ice Hockey', '/en/nhl/', 'NHL'),
        ('American Football', '/en/nfl/', 'NFL'),
    )
    return '<div class="hub-sports">' + ''.join(
        f'<a class="hub-sport" href="{url}"><b>{esc(title)}</b><span>{esc(note)}</span></a>'
        for title, url, note in items) + '</div>'


def soccer_league_sections(build) -> str:
    leagues = soccer_index()
    blocks = []
    for slug, title, country in SOCCER_LEAGUES:
        cards = []
        for row in (leagues.get(slug) or {}).get('files') or []:
            club = row.get('club') or ''
            rel = row.get('relative_path') or ''
            if not club or not rel:
                continue
            src = build.soccer_logo_url(rel)
            style = build.soccer_logo_style(rel, build.LOGO_FIT_PLAIN)
            mark = (f'<span class="tlogo-wrap lg sc" data-team="{esc(club)}" data-sport="soccer" title="{esc(club)}">'
                    f'<img class="tlogo" src="{src}" alt="{esc(club)}" style="{style}" width="56" height="56" '
                    f'loading="lazy" decoding="async"></span>')
            cards.append(team_card(mark, club))
        if cards:
            blocks.append(
                f'<section class="sec" id="{esc(slug)}"><div class="sec-head"><h2 class="sec-title">{esc(title)} '
                f'<span class="kr">{esc(country)}</span></h2></div>{team_grid(cards)}</section>')
    return ''.join(blocks)


def nba_cards(build) -> list[str]:
    cards = []
    for abbr, name in build.NBA_TEAM_NAMES.items():
        cards.append(team_card(build.badge(abbr, build.team_color(abbr, 'nba'), 'lg', league='nba'), name))
    return cards


def mlb_cards(build) -> list[str]:
    cards = []
    for abbr, name in build.MLB_TEAM_NAMES.items():
        cards.append(team_card(build.badge(abbr, build.team_color(abbr, 'mlb'), 'lg', league='mlb'), name))
    return cards


def named_file_cards(folder: str, names: dict, sport: str, build) -> list[str]:
    cards = []
    base = ROOT / 'assets' / 'teams' / folder
    for fname, name in names.items():
        if (base / fname).is_file():
            rel = f'{folder}/{fname}'
            cards.append(team_card(file_logo(rel, name, sport, build.logo_style(rel, build.LOGO_FIT_PLAIN)), name))
    return cards


def kbo_cards(build, lang: str) -> list[str]:
    cards = []
    for key, (en, ko) in KBO_EN.items():
        fname = build.KBO_LOGO.get(key.upper(), key)
        clean = ROOT / 'assets' / 'teams' / 'kbo' / 'clean' / f'{fname}.png'
        raw = ROOT / 'assets' / 'teams' / 'kbo' / f'{fname}.png'
        path = clean if clean.is_file() else raw
        if not path.is_file():
            continue
        rel = str(path.relative_to(ROOT / 'assets' / 'teams'))
        name = en if lang == 'en' else ko
        cards.append(team_card(file_logo(rel, name, 'baseball'), name))
    return cards


def pro_cards(build, league: str, lang: str) -> list[str]:
    folder = build.PRO_LOGO_DIRS[league]
    cards = []
    ko_names = {}
    if lang == 'ko':
        try:
            ko_names = json.loads((CONTENT / 'team-names-ko.json').read_text(encoding='utf-8')).get(league) or {}
        except (OSError, ValueError):
            ko_names = {}
    for team in pro_teams(folder):
        name = team.get('name') or ''
        abbr = team.get('abbr') or ''
        label = ko_names.get(abbr, name) if lang == 'ko' else name
        mark = build.pro_badge(league, name, 'lg')
        cards.append(team_card(mark, label or name))
    return cards


def hub_ld(name: str, path: str, description: str, sport: str, teams: list[str], lang: str) -> list[dict]:
    org = {'@type': 'SportsOrganization', 'name': name, 'sport': sport, 'url': 'https://sfandom.com' + path}
    items = [{'@type': 'ListItem', 'position': i, 'name': t} for i, t in enumerate(teams, 1)]
    collection = {
        '@context': 'https://schema.org', '@type': 'CollectionPage', 'name': name,
        'url': 'https://sfandom.com' + path, 'inLanguage': 'en' if lang == 'en' else 'ko-KR',
        'isPartOf': {'@id': 'https://sfandom.com/#website'}, 'description': description,
        'about': org,
        'mainEntity': {'@type': 'ItemList', 'name': name, 'numberOfItems': len(items), 'itemListElement': items},
    }
    crumbs = [('HOME', '/en/' if lang == 'en' else '/')]
    crumbs.append((name, path))
    breadcrumb = {
        '@context': 'https://schema.org', '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': label, **({'item': 'https://sfandom.com' + url} if url else {})}
            for i, (label, url) in enumerate(crumbs, 1)
        ],
    }
    return [collection, breadcrumb]


def write_hub(build, *, path: str, title: str, description: str, h1: str, lede: str, body: str,
              lang: str, sport: str, teams: list[str], search_k: str):
    trail = [(title.split('·')[0].strip(), '')]
    home = '/en/' if lang == 'en' else '/'
    crumbs = build.crumbs(trail, home='HOME', home_href=home)
    if lang == 'en':
        crumbs = crumbs.replace('aria-label="현재 위치"', 'aria-label="Breadcrumb"')
    switch = lang_switch_html(path, lang)
    page = (f'<div class="wrap page-head">{crumbs}<h1>{h1}</h1>'
            f'{f"<p class=lede>{esc(lede)}</p>" if lede else ""}{switch}</div>'
            f'<div class="wrap sec" style="padding-top:28px">{body}</div>')
    build.write(path, build.layout(title, page, path=path, description=description, lang=lang,
                                   ld=hub_ld(title, path, description, sport, teams, lang),
                                   active=path),
                search={'u': path, 't': title, 's': lede, 'k': search_k, 'd': build.TODAY.replace('-', '.'),
                        'x': description})


def build_korean_pro_hubs(build):
    nhl_teams = [t.get('name') for t in pro_teams('nhl/2026-27') if t.get('name')]
    nfl_teams = [t.get('name') for t in pro_teams('nfl/2026') if t.get('name')]
    write_hub(
        build, path='/nhl/', title='NHL · 아이스하키',
        description='NHL 아이스하키 구단 로고와 허브 안내. 경기 일정과 결과는 게임센터에서 한국시간으로 볼 수 있어요.',
        h1='NHL<span class="accent">.</span> <span class="kr">아이스하키</span>',
        lede='NHL 32개 구단을 한곳에서 볼 수 있어요. 확인된 일정과 점수는 게임센터에 모아 두었어요.',
        body=(
            '<div class="prose"><p>SFANDOM NHL 허브는 아이스하키 이야기를 시작하기 좋은 자리예요. '
            '아래 로고는 저장소에 보관한 2026-27 시즌 구단 마크예요. 경기 일정과 최종 점수는 '
            '<a href="/games/">게임센터</a>에서 한국시간으로 확인할 수 있어요. 분석 글이 올라오면 '
            '<a href="/analysis/nhl/">NHL 분석</a>에서 이어서 읽으면 돼요.</p></div>'
            '<p class="hub-links"><a href="/games/">경기 일정 · 결과 →</a> <a href="/analysis/nhl/">NHL 분석 →</a> '
            '<a href="/en/nhl/">English NHL hub →</a></p>'
            f'<section class="sec"><div class="sec-head"><h2 class="sec-title">TEAMS <span class="kr">32개 구단</span></h2></div>'
            f'{team_grid(pro_cards(build, "NHL", "ko"))}</section>'
        ),
        lang='ko', sport='Ice hockey', teams=nhl_teams, search_k='NHL')
    write_hub(
        build, path='/nfl/', title='NFL · 미식축구',
        description='NFL 미식축구 구단 로고와 허브 안내. 경기 일정과 결과는 게임센터에서 한국시간으로 볼 수 있어요.',
        h1='NFL<span class="accent">.</span> <span class="kr">미식축구</span>',
        lede='NFL 32개 구단을 한곳에서 볼 수 있어요. 확인된 일정과 점수는 게임센터에 모아 두었어요.',
        body=(
            '<div class="prose"><p>SFANDOM NFL 허브는 미식축구 이야기를 시작하기 좋은 자리예요. '
            '아래 로고는 저장소에 보관한 2026 시즌 구단 마크예요. 경기 일정과 최종 점수는 '
            '<a href="/games/">게임센터</a>에서 한국시간으로 확인할 수 있어요. 분석 글이 올라오면 '
            '<a href="/analysis/nfl/">NFL 분석</a>에서 이어서 읽으면 돼요.</p></div>'
            '<p class="hub-links"><a href="/games/">경기 일정 · 결과 →</a> <a href="/analysis/nfl/">NFL 분석 →</a> '
            '<a href="/en/nfl/">English NFL hub →</a></p>'
            f'<section class="sec"><div class="sec-head"><h2 class="sec-title">TEAMS <span class="kr">32개 구단</span></h2></div>'
            f'{team_grid(pro_cards(build, "NFL", "ko"))}</section>'
        ),
        lang='ko', sport='American football', teams=nfl_teams, search_k='NFL')


def en_nav_tabs(current: str) -> str:
    items = (
        ('All sports', '/en/'), ('Soccer', '/en/soccer/'), ('Basketball', '/en/basketball/'),
        ('NBA', '/en/nba/'), ('Baseball', '/en/baseball/'), ('MLB', '/en/mlb/'),
        ('Volleyball', '/en/volleyball/'), ('NHL', '/en/nhl/'), ('NFL', '/en/nfl/'),
        ('Analysis', '/en/analysis/'),
    )
    return '<nav class="tabs" aria-label="Sports">' + ''.join(
        f'<a href="{u}"{" aria-current=\"page\"" if u == current else ""}>{esc(l)}</a>' for l, u in items) + '</nav>'


def build_english_hubs(build):
    soccer_teams = []
    for slug, _title, _country in SOCCER_LEAGUES:
        for row in (soccer_index().get(slug) or {}).get('files') or []:
            if row.get('club'):
                soccer_teams.append(row['club'])
    write_hub(
        build, path='/en/soccer/', title='Soccer hubs · Premier League to Ligue 1',
        description='English soccer hub for the Premier League, UEFA Champions League, La Liga, Bundesliga, Serie A and Ligue 1, with stored club crests.',
        h1='Soccer <span class="accent">HUB</span>',
        lede='Club crests and league notes for the competitions SFANDOM follows most closely.',
        body=(
            en_nav_tabs('/en/soccer/')
            + '<div class="prose"><p>Soccer is the sport that ties together readers in the United Kingdom, Spain, Germany, Italy, France, and far beyond. '
            'This hub gathers the Premier League, UEFA Champions League, La Liga, Bundesliga, Serie A, and Ligue 1. '
            'The crests below are the 2026-27 club marks stored in the SFANDOM repository. Daily match previews are still published in Korean on the '
            '<a href="/analysis/soccer/">soccer analysis index</a>. Kick-off times on those pages use Korea Standard Time.</p>'
            '<p>The Champions League sits beside the domestic leagues. SFANDOM writes those European nights with the same habit used elsewhere on the site: confirmed records first, then a short outlook. Open the Korean soccer analysis pages when you want the latest published preview.</p></div>'
            + soccer_league_sections(build)
        ),
        lang='en', sport='Soccer', teams=soccer_teams, search_k='SOCCER')

    nba_names = list(build.NBA_TEAM_NAMES.values())
    kbl_names = list(KBL_EN.values())
    wkbl_names = list(WKBL_EN.values())
    write_hub(
        build, path='/en/basketball/', title='Basketball hubs · NBA, KBL and WKBL',
        description='English basketball hub covering the NBA, Korean Basketball League and WKBL, with stored team logos.',
        h1='Basketball <span class="accent">HUB</span>',
        lede='NBA, KBL and WKBL in one English guide, with the team marks already stored on SFANDOM.',
        body=(
            en_nav_tabs('/en/basketball/')
            + '<div class="prose"><p>Basketball coverage on SFANDOM starts with the NBA and continues through the Korean Basketball League and the WKBL. '
            'Home teams are listed on the left in match write-ups. NBA notes use official English club names. '
            'Open the <a href="/en/nba/">NBA hub</a> for the 30 NBA clubs, or stay here for the Korean professional leagues as well.</p></div>'
            f'<section class="sec" id="nba"><div class="sec-head"><h2 class="sec-title">NBA <span class="kr">30 clubs</span></h2>'
            f'<a class="more" href="/en/nba/">NBA hub →</a></div>{team_grid(nba_cards(build))}</section>'
            f'<section class="sec" id="kbl"><div class="sec-head"><h2 class="sec-title">KBL <span class="kr">Korea</span></h2></div>'
            f'{team_grid(named_file_cards("basketball/2026-27/kbl", KBL_EN, "basketball", build))}</section>'
            f'<section class="sec" id="wkbl"><div class="sec-head"><h2 class="sec-title">WKBL <span class="kr">Korea</span></h2></div>'
            f'{team_grid(named_file_cards("basketball/2026-27/wkbl", WKBL_EN, "basketball", build))}</section>'
        ),
        lang='en', sport='Basketball', teams=nba_names + kbl_names + wkbl_names, search_k='BASKETBALL')

    write_hub(
        build, path='/en/nba/', title='NBA hub · 2026-27 clubs and English guide',
        description='English NBA hub with all 30 club logos, links to the Korean NBA pages, and a short guide to how SFANDOM covers the league.',
        h1='NBA <span class="accent">2026-27</span>',
        lede='Official English club names and stored logos for every NBA team.',
        body=(
            en_nav_tabs('/en/nba/')
            + '<div class="prose"><p>The NBA is the basketball league SFANDOM covers most often. This English hub lists all 30 clubs with the logos stored in the repository. '
            'The Korean <a href="/nba/">NBA hub</a> carries the live schedule, Christmas Day slate, news, and magazine stories. '
            'Match previews live on the <a href="/analysis/nba/">NBA analysis index</a>. When an NBA Cup game counts in the regular season, those previews treat it as a regular-season game.</p>'
            '<p>Toronto is the Canadian club. The other 29 clubs play in the United States. Tip-off times on SFANDOM are shown in Korea Standard Time, which is useful if you follow the league from Seoul, and still readable if you convert back to local time.</p></div>'
            f'<section class="sec"><div class="sec-head"><h2 class="sec-title">TEAMS <span class="kr">30 clubs</span></h2></div>'
            f'{team_grid(nba_cards(build))}</section>'
        ),
        lang='en', sport='Basketball', teams=nba_names, search_k='NBA')

    mlb_names = list(build.MLB_TEAM_NAMES.values())
    npb_names = list(NPB_EN.values())
    kbo_en = [en for en, _ko in KBO_EN.values()]
    write_hub(
        build, path='/en/baseball/', title='Baseball hubs · MLB, NPB and KBO',
        description='English baseball hub covering MLB, Nippon Professional Baseball and the KBO, with stored team logos.',
        h1='Baseball <span class="accent">HUB</span>',
        lede='MLB, NPB and KBO club marks, plus a short guide to where scores and previews live.',
        body=(
            en_nav_tabs('/en/baseball/')
            + '<div class="prose"><p>Baseball on SFANDOM covers Major League Baseball, Nippon Professional Baseball, and the KBO. '
            'The <a href="/en/mlb/">MLB hub</a> is the English front door for the 30 MLB clubs. NPB matters especially to readers in Japan, and the KBO is the Korean professional league. '
            'Confirmed scores and schedules stay on the <a href="/games/">game center</a>.</p></div>'
            f'<section class="sec" id="mlb"><div class="sec-head"><h2 class="sec-title">MLB <span class="kr">30 clubs</span></h2>'
            f'<a class="more" href="/en/mlb/">MLB hub →</a></div>{team_grid(mlb_cards(build))}</section>'
            f'<section class="sec" id="npb"><div class="sec-head"><h2 class="sec-title">NPB <span class="kr">Japan</span></h2></div>'
            f'{team_grid(named_file_cards("npb", NPB_EN, "baseball", build))}</section>'
            f'<section class="sec" id="kbo"><div class="sec-head"><h2 class="sec-title">KBO <span class="kr">Korea</span></h2></div>'
            f'{team_grid(kbo_cards(build, "en"))}</section>'
        ),
        lang='en', sport='Baseball', teams=mlb_names + npb_names + kbo_en, search_k='BASEBALL')

    write_hub(
        build, path='/en/mlb/', title='MLB hub · clubs, postseason and English guide',
        description='English MLB hub with all 30 club logos and links to the Korean MLB hub, postseason pages and analysis index.',
        h1='MLB <span class="accent">HUB</span>',
        lede='Official English club names and stored logos for every MLB team.',
        body=(
            en_nav_tabs('/en/mlb/')
            + '<div class="prose"><p>This English hub lists all 30 MLB clubs with the logos stored on SFANDOM. '
            'The Korean <a href="/mlb/">MLB hub</a> carries postseason series cards and any published news or magazine stories. '
            'The 2026 postseason bracket is on the <a href="/special/postseason-2026/">postseason page</a>. '
            'Toronto is the Canadian club; the other 29 clubs play in the United States.</p></div>'
            f'<section class="sec"><div class="sec-head"><h2 class="sec-title">TEAMS <span class="kr">30 clubs</span></h2></div>'
            f'{team_grid(mlb_cards(build))}</section>'
        ),
        lang='en', sport='Baseball', teams=mlb_names, search_k='MLB')

    volley_names = list(KOVO_M_EN.values()) + list(KOVO_W_EN.values())
    write_hub(
        build, path='/en/volleyball/', title='Volleyball hub · V-League and world volleyball',
        description='English volleyball hub for the Korean V-League men and women, with stored club logos and notes on global volleyball.',
        h1='Volleyball <span class="accent">HUB</span>',
        lede='V-League club marks stored on SFANDOM, plus a short note on volleyball beyond Korea.',
        body=(
            en_nav_tabs('/en/volleyball/')
            + '<div class="prose"><p>SFANDOM volleyball coverage currently centres on the Korean V-League. The men\'s and women\'s clubs below use the 2026-27 logos stored in the repository. '
            'Match previews, when published, sit on the Korean indexes for <a href="/analysis/kovo_m/">V-League men</a> and <a href="/analysis/kovo_w/">V-League women</a>.</p>'
            '<p>Volleyball is also a major indoor sport in Italy, Japan, the United States, and many other countries. This hub does not invent national-team results or world-ranking tables. When SFANDOM publishes a confirmed international volleyball note, it will be linked from the analysis pages.</p></div>'
            f'<section class="sec" id="men"><div class="sec-head"><h2 class="sec-title">V-LEAGUE MEN <span class="kr">Korea</span></h2></div>'
            f'{team_grid(named_file_cards("volleyball/2026-27/men", KOVO_M_EN, "volleyball", build))}</section>'
            f'<section class="sec" id="women"><div class="sec-head"><h2 class="sec-title">V-LEAGUE WOMEN <span class="kr">Korea</span></h2></div>'
            f'{team_grid(named_file_cards("volleyball/2026-27/women", KOVO_W_EN, "volleyball", build))}</section>'
        ),
        lang='en', sport='Volleyball', teams=volley_names, search_k='VOLLEYBALL')

    nhl_names = [t.get('name') for t in pro_teams('nhl/2026-27') if t.get('name')]
    write_hub(
        build, path='/en/nhl/', title='NHL hub · ice hockey clubs and English guide',
        description='English NHL hub with stored 2026-27 club logos for all 32 teams and links to scores in Korea time.',
        h1='NHL <span class="accent">HUB</span>',
        lede='Ice hockey club marks for every NHL team stored on SFANDOM.',
        body=(
            en_nav_tabs('/en/nhl/')
            + '<div class="prose"><p>The NHL is the ice hockey league followed across the United States and Canada, and by fans in Europe and Asia as well. '
            'This hub lists all 32 clubs with the 2026-27 logos stored in the repository. Confirmed scores and start times are on the '
            '<a href="/games/">game center</a> in Korea Standard Time. The Korean hub is <a href="/nhl/">NHL 아이스하키</a>.</p></div>'
            f'<section class="sec"><div class="sec-head"><h2 class="sec-title">TEAMS <span class="kr">32 clubs</span></h2></div>'
            f'{team_grid(pro_cards(build, "NHL", "en"))}</section>'
        ),
        lang='en', sport='Ice hockey', teams=nhl_names, search_k='NHL')

    nfl_names = [t.get('name') for t in pro_teams('nfl/2026') if t.get('name')]
    write_hub(
        build, path='/en/nfl/', title='NFL hub · American football clubs and English guide',
        description='English NFL hub with stored 2026 club logos for all 32 teams and links to scores in Korea time.',
        h1='NFL <span class="accent">HUB</span>',
        lede='American football club marks for every NFL team stored on SFANDOM.',
        body=(
            en_nav_tabs('/en/nfl/')
            + '<div class="prose"><p>The NFL is the American football league at the centre of the US sports calendar. '
            'This hub lists all 32 clubs with the 2026 logos stored in the repository. Confirmed scores and start times are on the '
            '<a href="/games/">game center</a> in Korea Standard Time. The Korean hub is <a href="/nfl/">NFL 미식축구</a>.</p></div>'
            f'<section class="sec"><div class="sec-head"><h2 class="sec-title">TEAMS <span class="kr">32 clubs</span></h2></div>'
            f'{team_grid(pro_cards(build, "NFL", "en"))}</section>'
        ),
        lang='en', sport='American football', teams=nfl_names, search_k='NFL')

    write_hub(
        build, path='/en/analysis/', title='Sports analysis guide in English',
        description='English guide to SFANDOM sports analysis: how previews are built, where Korean match notes live, and how to open each sport hub.',
        h1='Sports Analysis <span class="accent">GUIDE</span>',
        lede='How SFANDOM writes a preview, and where the published match notes live today.',
        body=(
            en_nav_tabs('/en/analysis/')
            + '<div class="prose"><p>Sports Analysis is the daily core of SFANDOM. A preview starts with confirmed records: recent form, scoring patterns, head-to-head notes when they exist, lineup questions, and the Korea-time schedule. The home team is placed on the left. After the numbers, a short outlook may follow. That outlook is a reading of the confirmed record, not a betting instruction.</p>'
            '<p>Published match notes are currently written in Korean. Open the <a href="/analysis/">Korean analysis index</a> for the latest previews, or go straight to '
            '<a href="/analysis/nba/">NBA</a>, <a href="/analysis/soccer/">soccer</a>, <a href="/analysis/kbl/">KBL</a>, <a href="/analysis/wkbl/">WKBL</a>, '
            '<a href="/analysis/kovo_m/">V-League men</a>, <a href="/analysis/kovo_w/">V-League women</a>, <a href="/analysis/mlb/">MLB</a>, '
            '<a href="/analysis/nhl/">NHL</a>, or <a href="/analysis/nfl/">NFL</a>. The <a href="/analysis/review/">prediction review</a> keeps both matched and unmatched earlier outlooks.</p>'
            '<p>English readers can start from the sport hubs: <a href="/en/soccer/">soccer</a>, <a href="/en/basketball/">basketball</a>, '
            '<a href="/en/baseball/">baseball</a>, <a href="/en/volleyball/">volleyball</a>, <a href="/en/nhl/">NHL</a>, and <a href="/en/nfl/">NFL</a>.</p></div>'
        ),
        lang='en', sport='Sports', teams=[], search_k='ANALYSIS')


def english_landing_body(build) -> str:
    return f'''<div class="wrap page-head"><nav class="crumbs" aria-label="Breadcrumb"><a href="/en/">HOME</a><span aria-hidden="true">/</span><span>English</span></nav>
<h1>Sports Analysis, Sports Community &amp; Sports Magazine</h1>
<p class="lede">SFANDOM covers six sports for readers in Korea, the United States, the United Kingdom, Canada, Australia, Germany, France, Spain, Italy, and Japan.</p>
{lang_switch_html("/en/", "en")}</div>
<div class="wrap sec" style="padding-top:28px">
{sport_cards(build)}
<div class="prose" style="padding-top:28px;max-width:860px">
<p>SFANDOM, also known in Korean as 스팬덤, is a sports site that brings three public rooms together: Sports Analysis, Sports Community, and Sports Magazine. The Korean homepage is the main front door. This English page is the global landing page: it names the six sports, opens the English hubs, and still points to the Korean pages when a match preview has not been translated.</p>
<p>Soccer coverage includes the Premier League, UEFA Champions League, La Liga, Bundesliga, Serie A, and Ligue 1. Open the <a href="/en/soccer/">soccer hub</a> for stored club crests. Basketball coverage includes the NBA, KBL, and WKBL; start with <a href="/en/basketball/">basketball</a> or the <a href="/en/nba/">NBA hub</a>. Baseball coverage includes MLB, NPB, and KBO; start with <a href="/en/baseball/">baseball</a> or the <a href="/en/mlb/">MLB hub</a>. Volleyball coverage includes the Korean V-League and a short note on the wider game, on the <a href="/en/volleyball/">volleyball hub</a>. Ice hockey is the NHL, on the <a href="/en/nhl/">NHL hub</a>. American football is the NFL, on the <a href="/en/nfl/">NFL hub</a>.</p>
<p>Sports Analysis is the core of the daily work. Each preview starts with confirmed records: recent form, scoring and conceding patterns, head-to-head notes when they exist, lineup questions, and the Korea-time schedule. NBA coverage uses official English team names. When an NBA Cup game counts in the regular season, the preview treats it as a regular-season game. The <a href="/en/analysis/">English analysis guide</a> explains the method. Published match notes remain on the Korean <a href="/analysis/">analysis index</a>.</p>
<p>After a game, readers can open the <a href="/analysis/review/">prediction review</a>. That page compares the pregame outlook with the final score and keeps both matched and unmatched games, so the public record stays complete. The review is a log of earlier notes, not a fresh forecast for the next tip-off.</p>
<p>Sports Community is the fan board. Anyone can join a thread with a nickname and no account. House rules ask people to skip insults, spam, and gambling promotion. Sports Magazine is the longer read. Magazine pieces stay published after daily analysis pages rotate, because they are meant to be reread.</p>
<p>If you want the Korean homepage, open <a href="/">SFANDOM home</a>. For conversation, open <a href="/community/">Sports Community</a>. For longer features, open <a href="/magazine/">Sports Magazine</a>.</p>
</div></div>'''
