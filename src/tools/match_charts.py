#!/usr/bin/env python3
"""프리뷰·분석 글 그래프 생성기 v2 (2026-12-09 승인 시안: '비교' + '흐름').

글(.md)의 `::: forms` 최근 10경기 점수와 머리말(slug, headline_logos, away, home)만으로 PNG 2장을 만든다.
  - <slug>-compare3.png : 로고 + 득점·실점·승리·3골 이상·무실점 좌우 비교 (홈팀이 왼쪽)
  - <slug>-flow3.png    : 팀별 10경기 득점(위)·실점(아래) 막대 + 승무패 배지 (홈팀이 위)
사용:  python3 src/tools/match_charts.py src/content/articles/<글>.md [...]   (--out 폴더, 기본 assets/editorial)
다시 만들 때는 캐시를 피하려고 글의 파일명 숫자(compare3 → compare4)를 올린다. Playwright(chromium)가 필요하다.
"""
import argparse
import base64
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WHITE = "#E8E8EC"
COLORS = {  # 어두운 배경에서 잘 보이게 맞춘 팀 색 (같은 경기 두 팀이 겹치지 않게)
    "베티스": "#35B36B", "코모": "#4C8DFF", "슬로반": "#55B7F0", "샤흐타르": "#F28C28", "아스널": "#F0455A", "맨유": "#F0463C", "입스위치": "#5AA2FF", "레알 마드리드": WHITE,
    "도르트문트": "#F2D24E", "인테르": "#4A7BE0", "LASK": WHITE, "페네르바체": "#F2C94E", "리버풀": "#E8384F", "포르투": "#4C8DFF",
    "PSV": "#F0455A", "AT마드리드": "#5B8DEF", "랑스": "#F25C54", "보되/글림트": "#F2D24E", "슈투트가르트": WHITE, "릴": "#F0455A",
    "바르셀로나": "#D4457A", "맨시티": "#4A9BD9", "첼시": "#4C7DFF", "코번트리": "#7CC8F2", "토트넘": WHITE, "브라이턴": "#4C8DFF", "에버턴": "#5B7BFF",
    "풀럼": WHITE, "애스턴 빌라": "#B07CFF", "리즈": "#F2C94E",
}
LOGOS = json.loads((ROOT / "src/content/soccer_logos.json").read_text(encoding="utf-8"))
UEFA_DIRS = ("conference-league/", "champions-league/", "europa-league/", "euro/", "네이션스리그/", "친선경기/")

CSS = '''*{margin:0;padding:0;box-sizing:border-box}body{background:#0E0E13;color:#F2F2F5;font-family:"Noto Sans CJK KR",sans-serif;width:800px;font-variant-numeric:tabular-nums}
.c{padding:34px 32px;background:#0E0E13}.k{font-size:20px;color:#9A9AA8;letter-spacing:.08em}.h{font-size:32px;font-weight:800;margin:2px 0 22px}
.vs{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}.tm{display:flex;align-items:center;gap:14px;font-size:28px;font-weight:800}.tm.r{flex-direction:row-reverse}.tm img{width:72px;height:72px;object-fit:contain}
.rec{text-align:center;font-size:20px;color:#9A9AA8}
.row{border-top:1px solid #2B2B35;padding:16px 0 18px}.lab{text-align:center;font-size:22px;color:#B9B9C6;margin-bottom:8px}
.bars{display:grid;grid-template-columns:100px 1fr 4px 1fr 100px;align-items:center}
.v{font-size:40px;font-weight:800;color:#6E6E7C}.v.on{color:#fff}.v.r{text-align:right}
.tr{height:20px;background:#1B1B23;display:flex}.tr.lf{justify-content:flex-end;border-radius:4px 0 0 4px}.tr.rr{border-radius:0 4px 4px 0}.tr i{display:block;height:100%}.tr.lf i{border-radius:4px 0 0 4px}.tr.rr i{border-radius:0 4px 4px 0}.mid{height:30px;background:#4A4A57}
.pan{background:#17171E;border-radius:16px;padding:18px 18px 16px;margin-bottom:16px}
.ph{display:flex;align-items:center;gap:12px;font-size:26px;font-weight:800;margin-bottom:6px}.ph img{width:46px;height:46px;object-fit:contain}.ph span{margin-left:auto;font-size:21px;color:#B9B9C6;font-weight:500}
.cols{display:grid;grid-template-columns:repeat(10,1fr);gap:8px}
.col{text-align:center}.up{height:156px;display:flex;flex-direction:column;justify-content:flex-end;align-items:center}.dn{height:112px;display:flex;flex-direction:column;align-items:center;border-top:2px solid #4A4A57}
.up i,.dn i{display:block;width:34px}.up i{border-radius:4px 4px 0 0}.dn i{border-radius:0 0 4px 4px;background:#6B7080}
.up b{font-size:22px;margin-bottom:3px}.dn b{font-size:22px;color:#9A9AA8;margin-top:2px}
.chip{display:inline-block;width:40px;height:40px;line-height:38px;border-radius:50%;font-size:20px;font-weight:800;color:#0E0E13;margin-top:8px}.w{background:#3DCB8B}.d{background:#9AA0B0}.l{background:#F0545F}
.last .chip{box-shadow:0 0 0 3px #0E0E13,0 0 0 5px #fff}
.leg{display:flex;justify-content:space-between;font-size:19px;color:#9A9AA8}'''


def logo_uri(key):
    rel = LOGOS[key.upper().strip()]
    k = rel if rel.startswith(UEFA_DIRS) else f"soccer/2026-27/{rel}"
    p = ROOT / "assets/teams" / k
    if k.endswith(".png") and (ROOT / "assets/teams" / (k[:-4] + ".svg")).is_file():
        p = ROOT / "assets/teams" / (k[:-4] + ".svg")
    mime = "image/svg+xml" if p.suffix == ".svg" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def read_article(path):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    head = re.match(r"---\n(.*?)\n---\n", text, re.S).group(1)
    meta = {}
    for line in head.splitlines():
        key, _, val = line.partition(":")
        meta[key.strip()] = json.loads(val.strip())
    forms = json.loads(re.search(r"::: forms\n(.*?)\n:::", text, re.S).group(1))
    return meta, forms


def team(name, ms, key):
    g = [tuple(int(x) for x in m[2].split("–")) for m in ms]
    return dict(n=name, c=COLORS[name], lg=logo_uri(key), ms=ms, g=g, gf=sum(a for a, _ in g), ga=sum(b for _, b in g),
                w=sum(m[3] == "w" for m in ms), d=sum(m[3] == "d" for m in ms), l=sum(m[3] == "l" for m in ms),
                cs=sum(b == 0 for _, b in g), big=sum(a >= 3 for a, _ in g))


def compare(H, A):
    vs = (f'<div class="vs"><div class="tm"><img src="{H["lg"]}">{H["n"]}</div><div class="rec">최근 10경기</div>'
          f'<div class="tm r"><img src="{A["lg"]}">{A["n"]}</div></div>')
    rows = [("경기당 득점", H["gf"] / 10, A["gf"] / 10, 0, "{:.1f}"), ("경기당 실점 · 적을수록 좋아요", H["ga"] / 10, A["ga"] / 10, 1, "{:.1f}"),
            ("승리", H["w"], A["w"], 0, "{}"), ("3골 이상 넣은 경기", H["big"], A["big"], 0, "{}"), ("무실점 경기", H["cs"], A["cs"], 0, "{}")]
    top_avg = max(H["gf"], H["ga"], A["gf"], A["ga"]) / 10
    o = ""
    for lab, a, b, low, fm in rows:
        top = 10 if fm == "{}" else top_avg
        on = lambda x, y: " on" if ((x < y) if low else (x > y)) or x == y else ""
        o += (f'<div class="row"><div class="lab">{lab}</div><div class="bars"><div class="v{on(a, b)}">{fm.format(a)}</div>'
              f'<div class="tr lf"><i style="width:{a / top * 100}%;background:{H["c"]}"></i></div><div class="mid"></div>'
              f'<div class="tr rr"><i style="width:{b / top * 100}%;background:{A["c"]}"></i></div><div class="v r{on(b, a)}">{fm.format(b)}</div></div></div>')
    return f'<div class="c"><div class="k">MATCH COMPARE</div><div class="h">숫자로 맞대 보면</div>{vs}{o}</div>'


def flow(H, A):
    top = min(6, max(max(max(x) for x in T["g"]) for T in (H, A)))
    clipped = any(a > top or b > top for T in (H, A) for a, b in T["g"])
    o = ""
    for T in (H, A):
        cols = ""
        for i, (m, (a, b)) in enumerate(zip(T["ms"], T["g"])):
            cols += (f'<div class="col{" last" if i == 9 else ""}"><div class="up"><b>{a}</b><i style="height:{min(a, top) / top * 122}px;background:{T["c"]}"></i></div>'
                     f'<div class="dn"><i style="height:{min(b, top) / top * 122 if b else 0}px"></i><b>{b}</b></div>'
                     f'<span class="chip {m[3]}">{dict(w="승", d="무", l="패")[m[3]]}</span></div>')
        o += (f'<div class="pan"><div class="ph"><img src="{T["lg"]}">{T["n"]}<span>{T["w"]}승 {T["d"]}무 {T["l"]}패 · {T["gf"]}득점 {T["ga"]}실점</span></div>'
              f'<div class="cols">{cols}</div></div>')
    note = f"막대는 {top}골에서 잘라 그렸고 숫자는 실제 골이에요" if clipped else "왼쪽이 오래된 경기, 흰 테두리가 최근"
    return (f'<div class="c"><div class="k">LAST 10 MATCHES</div><div class="h">한 경기씩 본 득점과 실점</div>{o}'
            f'<div class="leg"><div>위 = 넣은 골 · 아래 = 내준 골</div><div>{note}</div></div></div>')


def build(paths, out):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 800, "height": 100}, device_scale_factor=2)
        for path in paths:
            meta, forms = read_article(path)
            (hk, hn), (ak, an) = meta["headline_logos"]  # 홈이 먼저
            H = team(meta["home"], forms["r"][1], hk)
            A = team(meta["away"], forms["l"][1], ak)
            for kind, fn in (("compare3", compare), ("flow3", flow)):
                pg.set_content(f'<meta charset="utf-8"><style>{CSS}</style>{fn(H, A)}')
                pg.wait_for_timeout(150)
                f = out / f'{meta["slug"]}-{kind}.png'
                pg.screenshot(path=str(f), full_page=True)
                print("  ->", f)
        b.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("articles", nargs="+")
    ap.add_argument("--out", default="assets/editorial")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    build(a.articles, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
