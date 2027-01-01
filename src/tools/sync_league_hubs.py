#!/usr/bin/env python3
"""Refresh league-hub schedule and standings from ESPN's public scoreboard.

Scores and table numbers are stored only when the provider returns them.
A failed request keeps the last verified file.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import pathlib
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "content" / "league-hubs.json"
KST = dt.timezone(dt.timedelta(hours=9))
API_HOSTS = ("site.web.api.espn.com", "site.api.espn.com")
SCOREBOARD = "https://{}/apis/site/v2/sports/{}/scoreboard?dates={}"
STANDINGS = "https://{}/apis/v2/sports/{}/standings"
USER_AGENT = "SFANDOM-site-scoreboard/1.0 (https://sfandom.com/)"
STATUS = {"pre": "scheduled", "in": "live", "post": "final"}
NBA_CODE = {"NY": "NYK", "GS": "GSW", "NO": "NOP", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
SOCCER = {
    "EPL": "soccer/eng.1",
    "LALIGA": "soccer/esp.1",
    "BUNDESLIGA": "soccer/ger.1",
    "SERIEA": "soccer/ita.1",
    "LIGUE1": "soccer/fra.1",
    "UCL": "soccer/uefa.champions",
}


def read_previous() -> dict:
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def fetch_json(url: str) -> dict | None:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            body = response.read(2_500_001)
            if len(body) > 2_500_000:
                raise ValueError("response too large")
        value = json.loads(body)
        return value if isinstance(value, dict) else None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError, json.JSONDecodeError):
        return None


def fetch_hosts(path_fmt: str, *parts: str) -> dict | None:
    for host in API_HOSTS:
        value = fetch_json(path_fmt.format(host, *parts))
        if value is not None:
            return value
    return None


def parse_event(league: str, event: dict, score_max: int) -> dict | None:
    try:
        event_id = str(event["id"])
        if not event_id.isdigit():
            return None
        start = dt.datetime.fromisoformat(str(event["date"]).replace("Z", "+00:00"))
        if start.tzinfo is None:
            return None
        start_kst = start.astimezone(KST)
        competition = event["competitions"][0]
        competitors = {c["homeAway"]: c for c in competition["competitors"]}
        away, home = competitors["away"], competitors["home"]
        state = event.get("status", {}).get("type", {})
        name = str(state.get("name", "")).upper()
        if "POSTPONED" in name:
            status = "postponed"
        elif "CANCELED" in name or "CANCELLED" in name:
            status = "cancelled"
        else:
            status = STATUS.get(state.get("state"), "unconfirmed")
        if status == "unconfirmed":
            return None
        away_score = home_score = None
        if status in ("live", "final"):
            av, hv = away.get("score"), home.get("score")
            if av is None or hv is None:
                return None
            away_score, home_score = int(av), int(hv)
            if not (0 <= away_score <= score_max and 0 <= home_score <= score_max):
                return None
        links = event.get("links") or []
        url = next(
            (
                str(x.get("href", ""))
                for x in links
                if str(x.get("href", "")).startswith("https://www.espn.com/")
            ),
            "",
        )
        away_abbr = str(away["team"].get("abbreviation") or "")[:8].upper()
        home_abbr = str(home["team"].get("abbreviation") or "")[:8].upper()
        if league == "NBA":
            away_abbr = NBA_CODE.get(away_abbr, away_abbr)
            home_abbr = NBA_CODE.get(home_abbr, home_abbr)
        return {
            "id": f"{league}-{event_id}",
            "league": league,
            "start_kst": start_kst.isoformat(timespec="minutes"),
            "away": away_abbr,
            "home": home_abbr,
            "away_name": str(away["team"].get("displayName") or away_abbr)[:90],
            "home_name": str(home["team"].get("displayName") or home_abbr)[:90],
            "away_short": str(away["team"].get("shortDisplayName") or "")[:60],
            "home_short": str(home["team"].get("shortDisplayName") or "")[:60],
            "status": status,
            "away_score": away_score,
            "home_score": home_score,
            "source_url": url,
        }
    except (KeyError, TypeError, ValueError, IndexError, OverflowError):
        return None


def stat_map(entry: dict) -> dict:
    out = {}
    for row in entry.get("stats") or []:
        name = str(row.get("name") or "")
        if name:
            out[name] = row.get("displayValue")
            if row.get("value") is not None:
                out[name + "_value"] = row.get("value")
    return out


def parse_nba_standings(payload: dict) -> dict | None:
    children = payload.get("children") or []
    groups = {}
    for child in children:
        label = str(child.get("name") or "")
        key = "east" if "East" in label else "west" if "West" in label else ""
        if not key:
            continue
        rows = []
        for entry in (child.get("standings") or {}).get("entries") or []:
            team = entry.get("team") or {}
            stats = stat_map(entry)
            abbr = NBA_CODE.get(str(team.get("abbreviation") or "").upper(), str(team.get("abbreviation") or "").upper())
            try:
                seed = int(float(stats.get("playoffSeed_value") or stats.get("playoffSeed") or 0))
                wins = int(float(stats.get("wins_value") if stats.get("wins_value") is not None else stats.get("wins")))
                losses = int(float(stats.get("losses_value") if stats.get("losses_value") is not None else stats.get("losses")))
            except (TypeError, ValueError):
                continue
            if not abbr or wins < 0 or losses < 0:
                continue
            rows.append({
                "rank": seed or len(rows) + 1,
                "abbr": abbr,
                "name": str(team.get("displayName") or abbr)[:90],
                "wins": wins,
                "losses": losses,
                "pct": str(stats.get("winPercent") or ""),
                "gb": str(stats.get("gamesBehind") or ""),
            })
        rows.sort(key=lambda r: (r["rank"], r["name"]))
        if rows:
            groups[key] = rows
    return groups or None


def parse_soccer_standings(payload: dict) -> list | None:
    children = payload.get("children") or []
    if not children:
        return None
    entries = ((children[0].get("standings") or {}).get("entries") or [])
    rows = []
    for entry in entries:
        team = entry.get("team") or {}
        stats = stat_map(entry)
        try:
            rank = int(float(stats.get("rank_value") if stats.get("rank_value") is not None else stats.get("rank")))
            played = int(float(stats.get("gamesPlayed_value") if stats.get("gamesPlayed_value") is not None else stats.get("gamesPlayed")))
            wins = int(float(stats.get("wins_value") if stats.get("wins_value") is not None else stats.get("wins")))
            draws = int(float(stats.get("ties_value") if stats.get("ties_value") is not None else (stats.get("ties") or 0)))
            losses = int(float(stats.get("losses_value") if stats.get("losses_value") is not None else stats.get("losses")))
            points = int(float(stats.get("points_value") if stats.get("points_value") is not None else stats.get("points")))
        except (TypeError, ValueError):
            continue
        gf = stats.get("pointsFor")
        ga = stats.get("pointsAgainst")
        rows.append({
            "rank": rank,
            "abbr": str(team.get("abbreviation") or "")[:8].upper(),
            "name": str(team.get("displayName") or "")[:90],
            "short": str(team.get("shortDisplayName") or "")[:60],
            "played": played,
            "wins": wins,
            "draws": draws,
            "losses": losses,
            "points": points,
            "gf": str(gf) if gf is not None else "",
            "ga": str(ga) if ga is not None else "",
        })
    rows.sort(key=lambda r: (r["rank"], r["name"]))
    return rows or None


def collect_games(league: str, endpoint: str, days: list[dt.date], score_max: int) -> tuple[list, list]:
    jobs = [(day,) for day in days]
    payloads = []
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        answers = list(pool.map(lambda j: (j[0], fetch_hosts(SCOREBOARD, endpoint, j[0].strftime("%Y%m%d"))), jobs))
    ids = {}
    for day, payload in answers:
        if payload is None or not isinstance(payload.get("events"), list):
            failed.append(day.isoformat())
            continue
        payloads.append(day)
        for event in payload.get("events") or []:
            parsed = parse_event(league, event, score_max)
            if parsed:
                ids[parsed["id"]] = parsed
    games = sorted(ids.values(), key=lambda g: (g["start_kst"], g["id"]))
    return games, failed


def refresh() -> None:
    now = dt.datetime.now(KST)
    prior = read_previous()
    days = [now.date() + dt.timedelta(days=d) for d in (-2, -1, 0, 1, 2, 3)]
    updated = {
        "provider": "ESPN scoreboard and standings (secondary)",
        "updated_at": now.isoformat(timespec="minutes"),
        "nba": dict(prior.get("nba") or {}),
        "soccer": dict(prior.get("soccer") or {}),
    }

    nba_games, nba_failed = collect_games("NBA", "basketball/nba", days, 300)
    nba_table = parse_nba_standings(fetch_hosts(STANDINGS, "basketball/nba") or {})
    nba_block = dict(updated["nba"])
    if nba_games or not nba_failed:
        nba_block["games"] = nba_games
        nba_block["failed_dates"] = nba_failed
        nba_block["checked_at"] = now.isoformat(timespec="minutes")
        nba_block["coverage"] = "partial" if nba_failed else "complete"
    if nba_table:
        nba_block["standings"] = nba_table
        nba_block["standings_checked_at"] = now.isoformat(timespec="minutes")
    if nba_block:
        updated["nba"] = nba_block
        print(f"[NBA] games {len(nba_block.get('games') or [])}; standings {bool(nba_block.get('standings'))}")

    soccer = dict(updated["soccer"])
    for league, endpoint in SOCCER.items():
        games, failed = collect_games(league, endpoint, days, 30)
        table = parse_soccer_standings(fetch_hosts(STANDINGS, endpoint) or {}) if league != "UCL" else None
        block = dict(soccer.get(league) or {})
        if games or not failed:
            block["games"] = games
            block["failed_dates"] = failed
            block["checked_at"] = now.isoformat(timespec="minutes")
            block["coverage"] = "partial" if failed else "complete"
        if table:
            block["standings"] = table
            block["standings_checked_at"] = now.isoformat(timespec="minutes")
        if block:
            soccer[league] = block
            print(f"[{league}] games {len(block.get('games') or [])}; standings {len(block.get('standings') or [])}")
    updated["soccer"] = soccer

    if not updated.get("nba") and not updated.get("soccer"):
        print("No fresh hub data. Keeping previous file.")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    draft = OUT.with_suffix(".json.tmp")
    draft.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    draft.replace(OUT)


if __name__ == "__main__":
    refresh()
