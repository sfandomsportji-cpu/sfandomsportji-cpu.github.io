"""Daily league hub pages for search traffic. Numbers come from stored files only."""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTENT = ROOT / "src" / "content"
KST = dt.timezone(dt.timedelta(hours=9))
HUB_FILE = CONTENT / "league-hubs.json"
RESULTS_FILE = CONTENT / "results.json"

SOCCER_KO = {
    "CAGLIARI": "칼리아리",
    "RAYO": "라요 바예카노",
    "RAYO VALLECANO": "라요 바예카노",
    "FIORENTINA": "피오렌티나",
    "VALENCIA": "발렌시아",
    "GENOA": "제노아",
    "LAZIO": "라치오",
    "TORINO": "토리노",
    "VENEZIA": "베네치아",
    "LEVANTE": "레반테",
}
SOCCER_ALIAS = {
    "TOTTENHAM HOTSPUR": "TOTTENHAM",
    "SPURS": "TOTTENHAM",
    "MAN CITY": "MANCHESTER CITY",
    "MAN UTD": "MANCHESTER UNITED",
    "NOTTM FOREST": "NOTTINGHAM FOREST",
    "C PALACE": "CRYSTAL PALACE",
    "NEWCASTLE": "NEWCASTLE UNITED",
    "LEEDS": "LEEDS UNITED",
    "BRIGHTON & HOVE ALBION": "BRIGHTON",
    "AFC BOURNEMOUTH": "BOURNEMOUTH",
    "COVENTRY CITY": "COVENTRY",
    "IPSWICH TOWN": "IPSWICH TOWN",
    "WOLVERHAMPTON WANDERERS": "WOLVES",
    "WOLVERHAMPTON": "WOLVES",
}

HUBS = [
    {
        "path": "/nba/",
        "key": "NBA",
        "label": "NBA",
        "title": "오늘 NBA 경기 일정·순위·결과 (한국시간)",
        "h1": '오늘 <span class="accent">NBA</span> 경기 일정 · 순위',
        "lede": "오늘과 다가오는 NBA 경기 일정, 최근 결과, 동부·서부 순위를 한국시간으로 모았어요. 확인된 기록만 보여 드려요.",
        "desc": "오늘 NBA 경기 일정과 결과, 동부·서부 순위를 한국시간으로 정리했어요. 경기 프리뷰와 매거진도 이어서 볼 수 있어요.",
        "analysis": "/analysis/nba/",
        "sport": "Basketball",
    },
    {
        "path": "/kbl/",
        "key": "KBL",
        "label": "KBL",
        "title": "오늘 KBL 경기 일정·결과와 분석",
        "h1": '오늘 <span class="accent">KBL</span> 경기 일정',
        "lede": "사이트에 올라온 KBL 경기 프리뷰와 확인된 결과를 한국시간으로 모았어요. 공식 전체 순위표는 아직 자동으로 확인하지 못했어요.",
        "desc": "오늘 KBL 경기 일정과 확인된 결과, 경기 프리뷰를 한국시간으로 정리했어요. 순위는 확인된 자료가 있을 때만 보여 드려요.",
        "analysis": "/analysis/kbl/",
        "sport": "Basketball",
    },
    {
        "path": "/wkbl/",
        "key": "WKBL",
        "label": "WKBL",
        "title": "오늘 WKBL 경기 일정·결과와 분석",
        "h1": '오늘 <span class="accent">WKBL</span> 경기 일정',
        "lede": "사이트에 올라온 WKBL 경기 프리뷰와 확인된 결과를 한국시간으로 모았어요. 공식 전체 순위표는 아직 자동으로 확인하지 못했어요.",
        "desc": "오늘 WKBL 경기 일정과 확인된 결과, 경기 프리뷰를 한국시간으로 정리했어요.",
        "analysis": "/analysis/wkbl/",
        "sport": "Basketball",
    },
    {
        "path": "/epl/",
        "key": "EPL",
        "label": "EPL",
        "title": "프리미어리그 순위·오늘 경기 일정 (한국시간)",
        "h1": '<span class="accent">프리미어리그</span> 순위 · 오늘 경기',
        "lede": "프리미어리그 순위와 오늘·다가오는 경기 일정을 한국시간으로 모았어요. 확인된 점수만 결과에 넣어요.",
        "desc": "프리미어리그 순위와 오늘 경기 일정, 최근 결과를 한국시간으로 정리했어요. 경기 프리뷰도 이어서 볼 수 있어요.",
        "analysis": "/analysis/soccer/",
        "sport": "Soccer",
    },
    {
        "path": "/soccer/",
        "key": "SOCCER",
        "label": "해외축구",
        "title": "오늘 축구 경기 일정·해외축구 결과 (한국시간)",
        "h1": '오늘 <span class="accent">축구</span> 경기 일정',
        "lede": "프리미어리그·라리가·분데스리가·세리에A·리그1·챔피언스리그 일정을 한국시간으로 모았어요. 확인된 점수만 보여 드려요.",
        "desc": "오늘 축구 경기 일정과 해외축구 최근 결과를 한국시간으로 정리했어요. 프리미어리그 순위도 함께 볼 수 있어요.",
        "analysis": "/analysis/soccer/",
        "sport": "Soccer",
    },
    {
        "path": "/kovo-m/",
        "key": "KOVO_M",
        "label": "V리그 남자",
        "title": "오늘 V리그 남자 경기 일정·결과와 분석",
        "h1": '오늘 <span class="accent">V리그 남자</span> 경기 일정',
        "lede": "사이트에 올라온 V리그 남자 경기 프리뷰와 확인된 결과를 한국시간으로 모았어요. 공식 전체 순위표는 아직 자동으로 확인하지 못했어요.",
        "desc": "오늘 V리그 남자 경기 일정과 확인된 결과, 경기 프리뷰를 한국시간으로 정리했어요.",
        "analysis": "/analysis/kovo_m/",
        "sport": "Volleyball",
    },
    {
        "path": "/kovo-w/",
        "key": "KOVO_W",
        "label": "V리그 여자",
        "title": "오늘 V리그 여자 경기 일정·결과와 분석",
        "h1": '오늘 <span class="accent">V리그 여자</span> 경기 일정',
        "lede": "사이트에 올라온 V리그 여자 경기 프리뷰와 확인된 결과를 한국시간으로 모았어요. 공식 전체 순위표는 아직 자동으로 확인하지 못했어요.",
        "desc": "오늘 V리그 여자 경기 일정과 확인된 결과, 경기 프리뷰를 한국시간으로 정리했어요.",
        "analysis": "/analysis/kovo_w/",
        "sport": "Volleyball",
    },
]

NAV_LINKS = [
    ("NBA", "/nba/"),
    ("KBL", "/kbl/"),
    ("WKBL", "/wkbl/"),
    ("EPL", "/epl/"),
    ("해외축구", "/soccer/"),
    ("V리그 남자", "/kovo-m/"),
    ("V리그 여자", "/kovo-w/"),
    ("MLB", "/mlb/"),
]


def load_json(path: pathlib.Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def hub_data() -> dict:
    return load_json(HUB_FILE)


def results_data() -> dict:
    return load_json(RESULTS_FILE)


def now_kst() -> dt.datetime:
    return dt.datetime.now(KST)


def parse_clock(value: str) -> dt.datetime | None:
    try:
        when = dt.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=KST)
    return when.astimezone(KST)


def article_start(b, article) -> dt.datetime | None:
    m = re.match(r"(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})", getattr(article, "kst", "") or "")
    if not m:
        return None
    year = b.kst_year(article.date, m[1])
    try:
        return dt.datetime(year, int(m[1]), int(m[2]), int(m[3]), int(m[4]), tzinfo=KST)
    except ValueError:
        return None


def soccer_index(b) -> tuple[dict, dict]:
    logos = b.SOCCER_LOGOS
    by_file: dict[str, list[str]] = {}
    for key, rel in logos.items():
        by_file.setdefault(rel, []).append(key)
    return logos, by_file


def soccer_logo_key(b, *names: str) -> str:
    logos, _ = soccer_index(b)
    for raw in names:
        key = str(raw or "").strip()
        if not key:
            continue
        up = key.upper()
        alias = SOCCER_ALIAS.get(up, up)
        for cand in (key, up, alias, alias.replace(" FC", ""), alias.replace(" AFC", "")):
            if cand in logos:
                return cand
            if cand.upper() in logos:
                return cand.upper()
    return ""


def soccer_ko(b, logo_key: str, fallback: str) -> str:
    if not logo_key:
        return fallback
    logos, by_file = soccer_index(b)
    rel = logos.get(logo_key)
    if not rel:
        return fallback
    korean = [k for k in by_file.get(rel, []) if re.search(r"[가-힣]", k)]
    if korean:
        return max(korean, key=len)
    return SOCCER_KO.get(logo_key, fallback)


def soccer_mark(b, logo_key: str, label: str) -> str:
    if logo_key and b.soccer_badge(logo_key):
        return b.soccer_badge(logo_key)
    return f"<b>{b.esc(label)}</b>"


def nba_mark(b, abbr: str, name: str) -> str:
    code = b.nba_abbr(abbr) or b.nba_abbr(name)
    if code:
        return b.badge(code, b.team_color(code, "nba"), "", league="nba")
    return f"<b>{b.esc(name or abbr)}</b>"


def nba_ko(b, abbr: str, name: str) -> str:
    code = b.nba_abbr(abbr) or b.nba_abbr(name)
    return b.NBA_KO.get(code, name or abbr)


def analysis_articles(b, league: str) -> list:
    rows = [a for a in b.ARTICLES if a.kind == "analysis" and a.league == league]
    return sorted(rows, key=lambda a: (a.date, getattr(a, "priority", 0)), reverse=True)


def magazine_articles(b, league: str) -> list:
    rows = [a for a in b.ARTICLES if a.kind == "magazine" and a.league == league]
    return sorted(rows, key=lambda a: a.date, reverse=True)


def soccer_analysis(b, competition: str | None = None) -> list:
    rows = analysis_articles(b, "SOCCER")
    if not competition:
        return rows
    needle = competition.upper()
    return [a for a in rows if needle in str(getattr(a, "kicker", "")).upper()]


def find_nba_article(b, game: dict):
    when = parse_clock(game.get("start_kst", ""))
    home = b.nba_abbr(game.get("home", "")) or b.nba_abbr(game.get("home_name", ""))
    away = b.nba_abbr(game.get("away", "")) or b.nba_abbr(game.get("away_name", ""))
    if not (when and home and away):
        return None
    for article in analysis_articles(b, "NBA"):
        start = article_start(b, article)
        if not start or abs((start.date() - when.date()).days) > 1:
            continue
        ah = b.nba_abbr(getattr(article, "home", ""))
        aa = b.nba_abbr(getattr(article, "away", ""))
        if ah == home and aa == away:
            return article
    return None


def find_soccer_article(b, game: dict):
    when = parse_clock(game.get("start_kst", ""))
    home_key = soccer_logo_key(b, game.get("home_name", ""), game.get("home_short", ""), game.get("home", ""))
    away_key = soccer_logo_key(b, game.get("away_name", ""), game.get("away_short", ""), game.get("away", ""))
    home_ko = soccer_ko(b, home_key, game.get("home_name", ""))
    away_ko = soccer_ko(b, away_key, game.get("away_name", ""))
    if not when:
        return None
    names_home = {home_ko, game.get("home_name", ""), home_key}
    names_away = {away_ko, game.get("away_name", ""), away_key}
    home_file = b.SOCCER_LOGOS.get(home_key, "")
    away_file = b.SOCCER_LOGOS.get(away_key, "")
    for article in analysis_articles(b, "SOCCER"):
        start = article_start(b, article)
        if start and abs((start.date() - when.date()).days) > 1:
            continue
        if not start and article.date != when.date().isoformat():
            continue
        ah, aa = getattr(article, "home", ""), getattr(article, "away", "")
        if ah in names_home and aa in names_away:
            return article
        ah_key, aa_key = soccer_logo_key(b, ah), soccer_logo_key(b, aa)
        if home_file and away_file and b.SOCCER_LOGOS.get(ah_key) == home_file and b.SOCCER_LOGOS.get(aa_key) == away_file:
            return article
    return None


def game_status_label(status: str, when: dt.datetime | None) -> str:
    if status == "final":
        return "종료"
    if status == "live":
        return "진행 중"
    if status == "postponed":
        return "연기"
    if status == "cancelled":
        return "취소"
    if when and when < now_kst() - dt.timedelta(minutes=20):
        return "결과 확인 중"
    return "예정"


def espn_game_row(b, game: dict, article=None, soccer: bool = False) -> str:
    when = parse_clock(game.get("start_kst", ""))
    if not when:
        return ""
    status = str(game.get("status") or "")
    if soccer:
        home_key = soccer_logo_key(b, game.get("home_name", ""), game.get("home_short", ""), game.get("home", ""))
        away_key = soccer_logo_key(b, game.get("away_name", ""), game.get("away_short", ""), game.get("away", ""))
        home = soccer_ko(b, home_key, game.get("home_name") or game.get("home") or "")
        away = soccer_ko(b, away_key, game.get("away_name") or game.get("away") or "")
        home_mark = soccer_mark(b, home_key, home)
        away_mark = soccer_mark(b, away_key, away)
    else:
        home = nba_ko(b, game.get("home", ""), game.get("home_name", ""))
        away = nba_ko(b, game.get("away", ""), game.get("away_name", ""))
        home_mark = nba_mark(b, game.get("home", ""), game.get("home_name", ""))
        away_mark = nba_mark(b, game.get("away", ""), game.get("away_name", ""))
    score = ""
    if status in ("live", "final") and isinstance(game.get("home_score"), int) and isinstance(game.get("away_score"), int):
        score = f'<strong class="lg-score">{game["home_score"]}<span>:</span>{game["away_score"]}</strong>'
    else:
        score = '<strong class="lg-score lg-score-vs">VS</strong>'
    href = article.url if article else ""
    tag = "a" if href else "div"
    link = f' href="{b.esc(href)}"' if href else ""
    more = '<span class="lg-more">분석 보기</span>' if href else ""
    return (
        f'<{tag} class="lg-game" data-score-state="{b.esc(status)}"{link}>'
        f'<span class="lg-when"><time datetime="{b.esc(game["start_kst"])}">{when.strftime("%m.%d %H:%M")}</time>'
        f'<small>{b.esc(game_status_label(status, when))} · KST</small></span>'
        f'<span class="lg-side">{home_mark}<b>{b.esc(home)}</b></span>'
        f"{score}"
        f'<span class="lg-side lg-away">{away_mark}<b>{b.esc(away)}</b></span>'
        f"{more}</{tag}>"
    )


def article_game_row(b, article, results: dict) -> str:
    start = article_start(b, article)
    home, away = getattr(article, "home", ""), getattr(article, "away", "")
    left, right = b.team_pair(article)
    rec = results.get(article.file[:-3]) or results.get(pathlib.Path(article.file).stem) or {}
    score = '<strong class="lg-score lg-score-vs">VS</strong>'
    label = "예정"
    if rec.get("status") == "final" and isinstance(rec.get("home"), int) and isinstance(rec.get("away"), int):
        score = f'<strong class="lg-score">{rec["home"]}<span>:</span>{rec["away"]}</strong>'
        label = "종료"
    elif start and start < now_kst() - dt.timedelta(minutes=20) and rec.get("status") != "final":
        label = "점수 미확인"
    when = start.strftime("%m.%d %H:%M") if start else (getattr(article, "kst", "") or article.date_dot)
    stamp = start.isoformat(timespec="minutes") if start else article.date
    return (
        f'<a class="lg-game" href="{b.esc(article.url)}">'
        f'<span class="lg-when"><time datetime="{b.esc(stamp)}">{b.esc(when)}</time>'
        f'<small>{b.esc(label)} · KST</small></span>'
        f'<span class="lg-side">{b.ta_mark(article, left)}<b>{b.esc(left)}</b></span>'
        f"{score}"
        f'<span class="lg-side lg-away">{b.ta_mark(article, right)}<b>{b.esc(right)}</b></span>'
        f'<span class="lg-more">분석 보기</span></a>'
    )


def split_games(games: list) -> tuple[list, list]:
    now = now_kst()
    upcoming, done = [], []
    for game in games:
        when = parse_clock(game.get("start_kst", ""))
        if not when:
            continue
        if game.get("status") == "final":
            done.append(game)
        elif game.get("status") in ("scheduled", "live", "postponed") and when >= now - dt.timedelta(hours=4):
            upcoming.append(game)
        elif game.get("status") != "cancelled":
            done.append(game)
    upcoming.sort(key=lambda g: g.get("start_kst", ""))
    done.sort(key=lambda g: g.get("start_kst", ""), reverse=True)
    return upcoming, done


def split_articles(b, articles: list) -> tuple[list, list]:
    now = now_kst()
    upcoming, recent = [], []
    results = results_data()
    for article in articles:
        if not getattr(article, "home", "") or not getattr(article, "away", ""):
            continue
        start = article_start(b, article)
        rec = results.get(pathlib.Path(article.file).stem) or {}
        if rec.get("status") == "final" or (start and start < now - dt.timedelta(hours=3)):
            recent.append(article)
        else:
            upcoming.append(article)
    upcoming.sort(key=lambda a: article_start(b, a) or dt.datetime.max.replace(tzinfo=KST))
    recent.sort(key=lambda a: article_start(b, a) or dt.datetime.min.replace(tzinfo=KST), reverse=True)
    return upcoming, recent


def section(title: str, kr: str, body: str, anchor: str) -> str:
    if not body:
        body = '<p class="muted">오늘 확인된 예정 경기가 없어요. 최근 프리뷰는 아래 결과와 분석에서 볼 수 있어요.</p>'
    return (
        f'<section class="sec lg-sec" id="{anchor}">'
        f'<div class="sec-head"><h2 class="sec-title">{title} <span class="kr">{kr}</span></h2></div>'
        f"{body}</section>"
    )


def game_list(rows: list[str]) -> str:
    cards = "".join(r for r in rows if r)
    return f'<div class="lg-games">{cards}</div>' if cards else ""


def nba_standings_html(b, standings: dict) -> str:
    if not standings:
        return '<p class="muted">NBA 순위는 아직 확인하지 못했어요. 다음 자료 갱신을 기다려 주세요.</p>'
    blocks = []
    for key, label in (("east", "동부"), ("west", "서부")):
        rows = standings.get(key) or []
        if not rows:
            continue
        body = "".join(
            "<tr>"
            f'<td>{int(row["rank"])}</td>'
            f'<td class="t">{nba_mark(b, row.get("abbr", ""), row.get("name", ""))} {b.esc(nba_ko(b, row.get("abbr", ""), row.get("name", "")))}</td>'
            f'<td>{int(row["wins"])}</td><td>{int(row["losses"])}</td>'
            f'<td>{b.esc(row.get("pct") or "")}</td><td>{b.esc(row.get("gb") or "")}</td>'
            "</tr>"
            for row in rows
        )
        blocks.append(
            f'<div class="lg-table-block"><h3>{label} 콘퍼런스</h3>'
            f'<div class="pb-table lg-table"><table><thead><tr>'
            f"<th>순위</th><th class=\"t\">팀</th><th>승</th><th>패</th><th>승률</th><th>승차</th>"
            f"</tr></thead><tbody>{body}</tbody></table></div></div>"
        )
    checked = ""
    return f'<div class="lg-standings">{"".join(blocks)}</div>{checked}'


def soccer_standings_html(b, rows: list, caption: str) -> str:
    if not rows:
        return f'<p class="muted">{b.esc(caption)} 순위는 아직 확인하지 못했어요.</p>'
    body = []
    for row in rows:
        key = soccer_logo_key(b, row.get("name", ""), row.get("short", ""), row.get("abbr", ""))
        label = soccer_ko(b, key, row.get("name") or row.get("short") or "")
        body.append(
            "<tr>"
            f'<td>{int(row["rank"])}</td>'
            f'<td class="t">{soccer_mark(b, key, label)} {b.esc(label)}</td>'
            f'<td>{int(row["played"])}</td><td>{int(row["wins"])}</td><td>{int(row["draws"])}</td>'
            f'<td>{int(row["losses"])}</td><td>{b.esc(row.get("gf") or "")}</td><td>{b.esc(row.get("ga") or "")}</td>'
            f'<td class="pts">{int(row["points"])}</td>'
            "</tr>"
        )
    return (
        f'<div class="pb-table lg-table lg-table-soccer"><table><thead><tr>'
        f'<th>순위</th><th class="t">팀</th><th>경기</th><th>승</th><th>무</th><th>패</th><th>득</th><th>실</th><th>승점</th>'
        f'</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
    )


def article_cards(b, articles: list, limit: int = 8) -> str:
    rows = articles[:limit]
    if not rows:
        return ""
    return '<div class="card-grid">' + "".join(b.mag_card(a) for a in rows) + "</div>"


def source_note(checked: str, extra: str = "") -> str:
    stamp = ""
    when = parse_clock(checked) if checked else None
    if when:
        stamp = when.strftime("%m.%d %H:%M KST")
    bits = ["일정·점수·순위는 ESPN 공개 기록을 보조 자료로 확인해요."]
    if stamp:
        bits.append(f"마지막 확인 {stamp}.")
    if extra:
        bits.append(extra)
    bits.append("실시간 중계가 아니고, 확인되지 않은 숫자는 비워 둬요.")
    return f'<p class="lg-note">{" ".join(bits)}</p>'


def item_list_ld(b, name: str, path: str, desc: str, urls: list[str]) -> dict:
    items = []
    for i, url in enumerate(urls[:20], 1):
        items.append({"@type": "ListItem", "position": i, "url": b.BASE + url})
    page = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": name,
        "url": b.BASE + path,
        "inLanguage": "ko-KR",
        "description": desc,
        "isPartOf": {"@id": f"{b.BASE}/#website"},
    }
    if items:
        page["mainEntity"] = {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": items}
    return page


def hub_tabs(path: str) -> str:
    items = [("오늘 일정", "#today"), ("최근 결과", "#results"), ("순위", "#standings"), ("분석", "#analysis"), ("매거진", "#magazine")]
    return (
        '<nav class="tabs" aria-label="분류">'
        + "".join(f'<a href="{href}">{label}</a>' for label, href in items)
        + "</nav>"
    )


def league_switch(current: str) -> str:
    links = "".join(
        f'<a href="{url}"{" aria-current=\"page\"" if url == current else ""}>{label}</a>'
        for label, url in NAV_LINKS
    )
    return f'<nav class="lg-switch" aria-label="리그 허브">{links}</nav>'


def render_espn_hub(b, hub: dict, games: list, standings_html: str, articles: list, magazines: list, checked: str, extra_note: str) -> str:
    upcoming, done = split_games(games)
    finder = find_soccer_article if hub["key"] in ("EPL", "SOCCER") else find_nba_article
    soccer = hub["key"] in ("EPL", "SOCCER")
    today = now_kst().date()
    today_games = [g for g in upcoming if (parse_clock(g["start_kst"]) or now_kst()).date() == today]
    later = [g for g in upcoming if g not in today_games]
    shown = today_games or upcoming[:12]
    today_rows = [espn_game_row(b, g, finder(b, g), soccer=soccer) for g in shown]
    later_rows = [espn_game_row(b, g, finder(b, g), soccer=soccer) for g in later[:12]]
    done_rows = [espn_game_row(b, g, finder(b, g), soccer=soccer) for g in done[:12]]
    today_body = game_list(today_rows)
    if later_rows and today_games:
        today_body += '<h3 class="lg-sub">다가오는 경기</h3>' + game_list(later_rows)
    analysis = article_cards(b, articles, 8)
    magazine = article_cards(b, magazines, 6)
    body = (
        b.page_head(hub["h1"], hub["lede"], [(hub["label"], "")], hub_tabs(hub["path"]))
        + (f'<div class="wrap">{b.intl_hubs.lang_switch_html("/nba/", "ko")}</div>' if hub["path"] == "/nba/" else "")
        + f'<div class="wrap">{league_switch(hub["path"])}'
        + source_note(checked, extra_note)
        + section("TODAY", "오늘 · 다가오는 일정", today_body, "today")
        + section("RESULTS", "최근 결과", game_list(done_rows), "results")
        + section("STANDINGS", "순위", standings_html, "standings")
        + section("ANALYSIS", "최신 분석", analysis, "analysis")
        + section("MAGAZINE", "관련 매거진", magazine, "magazine")
        + f'<p class="lg-moreline"><a href="{hub["analysis"]}">이 리그 분석 전체 보기 →</a></p>'
        + "</div>"
    )
    return body


def render_article_hub(b, hub: dict, articles: list, magazines: list) -> str:
    upcoming, recent = split_articles(b, articles)
    results = results_data()
    today = now_kst().date()
    today_arts = [a for a in upcoming if (article_start(b, a) or now_kst()).date() == today]
    later = [a for a in upcoming if a not in today_arts]
    today_rows = [article_game_row(b, a, results) for a in (today_arts or upcoming[:8])]
    later_rows = [article_game_row(b, a, results) for a in later[:8]]
    recent_rows = [article_game_row(b, a, results) for a in recent[:10]]
    today_body = game_list(today_rows)
    if later_rows and today_arts:
        today_body += '<h3 class="lg-sub">다가오는 경기</h3>' + game_list(later_rows)
    note = (
        '<p class="lg-note">이 리그는 공식 일정·순위를 자동으로 가져오는 확인된 공개 창구가 아직 없어요. '
        "그래서 사이트에 올라온 경기 프리뷰와, 결과 기록에 남은 확인 점수만 보여 드려요. "
        "전체 순위표는 확인되는 자료가 생기면 그때 채울게요.</p>"
    )
    standings = (
        '<p class="muted">공식 순위표를 자동으로 확인할 수 있는 자료가 아직 없어요. '
        "경기 프리뷰 안의 순위 숫자는 각 분석 글에서 볼 수 있어요.</p>"
        f'<p class="lg-moreline"><a href="{hub["analysis"]}">분석 글에서 확인된 순위 보기 →</a></p>'
    )
    body = (
        b.page_head(hub["h1"], hub["lede"], [(hub["label"], "")], hub_tabs(hub["path"]))
        + f'<div class="wrap">{league_switch(hub["path"])}'
        + note
        + section("TODAY", "오늘 · 다가오는 일정", today_body, "today")
        + section("RESULTS", "최근 결과", game_list(recent_rows), "results")
        + section("STANDINGS", "순위", standings, "standings")
        + section("ANALYSIS", "최신 분석", article_cards(b, articles, 8), "analysis")
        + section("MAGAZINE", "관련 매거진", article_cards(b, magazines, 6), "magazine")
        + f'<p class="lg-moreline"><a href="{hub["analysis"]}">이 리그 분석 전체 보기 →</a></p>'
        + "</div>"
    )
    return body


def write_hub(b, hub: dict, body: str, urls: list[str]) -> None:
    ld = [
        item_list_ld(b, hub["title"], hub["path"], hub["desc"], urls),
        b.breadcrumb_ld([(hub["label"], hub["path"])]),
    ]
    b.write(
        hub["path"],
        b.layout(hub["title"], body, path=hub["path"], description=hub["desc"], active=hub["path"], ld=ld),
        search={
            "u": hub["path"],
            "t": hub["title"],
            "s": hub["lede"][:80],
            "k": hub["label"],
            "d": b.TODAY.replace("-", "."),
            "x": hub["desc"],
        },
    )


def soccer_games(data: dict, leagues: list[str]) -> list:
    rows = []
    soccer = data.get("soccer") or {}
    for league in leagues:
        for game in (soccer.get(league) or {}).get("games") or []:
            rows.append(dict(game, hub_league=league))
    rows.sort(key=lambda g: (g.get("start_kst", ""), g.get("id", "")))
    return rows


def latest_checked(data: dict, leagues: list[str] | None = None) -> str:
    stamps = []
    if leagues is None:
        stamps.append((data.get("nba") or {}).get("checked_at") or "")
        stamps.append((data.get("nba") or {}).get("standings_checked_at") or "")
    else:
        soccer = data.get("soccer") or {}
        for league in leagues:
            stamps.append((soccer.get(league) or {}).get("checked_at") or "")
            stamps.append((soccer.get(league) or {}).get("standings_checked_at") or "")
    stamps = [s for s in stamps if s]
    return max(stamps) if stamps else data.get("updated_at") or ""


def build(b) -> None:
    data = hub_data()
    nba = data.get("nba") or {}
    nba_hub = HUBS[0]
    nba_articles = analysis_articles(b, "NBA")
    nba_mags = magazine_articles(b, "NBA")
    nba_body = render_espn_hub(
        b,
        nba_hub,
        nba.get("games") or [],
        nba_standings_html(b, nba.get("standings") or {}),
        nba_articles,
        nba_mags,
        latest_checked(data),
        "NBA 순위는 동부·서부 콘퍼런스 기준이에요.",
    )
    # Keep the existing NBA magazine/news anchors reachable from older links.
    nba_body += nba_legacy_sections(b)
    write_hub(b, nba_hub, nba_body, [a.url for a in nba_articles[:12]])

    epl = ((data.get("soccer") or {}).get("EPL") or {})
    epl_hub = next(h for h in HUBS if h["path"] == "/epl/")
    epl_articles = soccer_analysis(b, "PREMIER LEAGUE")
    write_hub(
        b,
        epl_hub,
        render_espn_hub(
            b,
            epl_hub,
            epl.get("games") or [],
            soccer_standings_html(b, epl.get("standings") or [], "프리미어리그"),
            epl_articles or soccer_analysis(b),
            magazine_articles(b, "SOCCER"),
            latest_checked(data, ["EPL"]),
            "프리미어리그 순위는 승점, 득실 순으로 제공처가 매긴 자리를 그대로 보여 드려요.",
        ),
        [a.url for a in (epl_articles or soccer_analysis(b))[:12]],
    )

    soccer_hub = next(h for h in HUBS if h["path"] == "/soccer/")
    soccer_articles = soccer_analysis(b)
    soccer_standings = (
        '<p class="lg-moreline"><a href="/epl/#standings">프리미어리그 순위 전체 보기 →</a></p>'
        + soccer_standings_html(b, epl.get("standings") or [], "프리미어리그")
    )
    write_hub(
        b,
        soccer_hub,
        render_espn_hub(
            b,
            soccer_hub,
            soccer_games(data, ["EPL", "LALIGA", "BUNDESLIGA", "SERIEA", "LIGUE1", "UCL"]),
            soccer_standings,
            soccer_articles,
            magazine_articles(b, "SOCCER"),
            latest_checked(data, ["EPL", "LALIGA", "BUNDESLIGA", "SERIEA", "LIGUE1", "UCL"]),
            "해외 5대 리그와 챔피언스리그 일정을 한곳에 모았어요.",
        ),
        [a.url for a in soccer_articles[:12]],
    )

    for hub in HUBS:
        if hub["key"] in ("NBA", "EPL", "SOCCER"):
            continue
        articles = analysis_articles(b, hub["key"])
        write_hub(
            b,
            hub,
            render_article_hub(b, hub, articles, magazine_articles(b, hub["key"])),
            [a.url for a in articles[:12]],
        )


def nba_legacy_sections(b) -> str:
    """Keep older /nba/ anchors for news, Christmas slate and featured players."""
    nba_arts = [a for a in b.ARTICLES if a.league == "NBA"]
    news = [a for a in nba_arts if a.kind == "news"]
    news_html = ""
    if news:
        news_html = (
            '<section id="news" class="sec"><div class="sec-head"><h2 class="sec-title">NEWS <span class="kr">NBA 뉴스</span></h2></div>'
            '<div class="card-grid">' + "".join(b.mag_card(a) for a in news[:8]) + "</div></section>"
        )
    christmas = ""
    if getattr(b, "NBA", None) and b.NBA.get("christmas"):
        christmas = (
            '<section class="sec" id="christmas"><div class="sec-head"><h2 class="sec-title">CHRISTMAS <span class="outline">DAY</span></h2>'
            '<span class="muted">현지 12.25 · 한국시간 12.26</span></div>'
            f'<div class="nba-stage solo"><div class="nba-rail five">{b.nba_cards(b.NBA["christmas"])}</div></div></section>'
        )
    featured = b.featured_section() if hasattr(b, "featured_section") else ""
    return (
        '<div class="wrap lg-legacy">'
        + news_html
        + christmas
        + featured
        + '<section class="discuss"><div><h2>NBA 얘기는 팬 보드에서</h2><p>오늘 경기, 우승 후보, 기대되는 팀까지 편하게 얘기해 봐요.</p></div>'
        + f'<a class="fb-icon" href="/community/" aria-label="팬 보드 들어가기">{b.talk_icon(30)}<span>팬 보드</span></a></section>'
        + "</div>"
    )


def header_nav_html(active: str = "") -> str:
    links = "".join(
        f'<a href="{url}"{" aria-current=\"page\"" if url == active else ""}>{label}</a>'
        for label, url in NAV_LINKS
    )
    return f'<nav class="league-nav wrap" aria-label="리그 허브">{links}</nav>'
