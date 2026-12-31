#!/usr/bin/env python3
"""프리뷰·분석 글 그래프 생성기 (시안 A, 다크 중계 그래픽).

글(.md)에 적힌 정보만으로 그래프 PNG를 만든다.
  - 팀 이름·슬러그: 글 머리말의 away(원정), home(홈), slug
  - 최근 10경기 표: 본문 `::: forms` 블록 (l = 원정, r = 홈, 경기는 [날짜, 상대, 점수(자기팀 먼저), w/d/l])
  - 파일 이름: 본문 `::: photo` 의 src (/assets/editorial/<slug>-form2.png 등)를 그대로 쓴다.
    -points 그림이 본문에 있으면 승점 누적 라인도 만든다(메인 경기).

사용:  python3 src/tools/preview_charts.py src/content/articles/2026-11-29-como-juventus.md [...]
       --out 폴더   (기본 assets/editorial)
같은 글의 그래프를 다시 만들 때는 캐시를 피하려고 글의 파일명 숫자(form2 → form3)를 올린다.
가이드: src/guides/preview-guideline.md
"""
import argparse
import json
import pathlib
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager as fm

for _f in fm.findSystemFonts():
    if "NotoSansCJK" in _f:
        fm.fontManager.addfont(_f)
plt.rcParams["font.family"] = "Noto Sans CJK KR"

BG, PANEL, GRID, TXT, TXT2 = "#0E0E13", "#17171E", "#2B2B35", "#F2F2F5", "#9A9AA8"
RC = {"w": "#3DCB8B", "d": "#6B7080", "l": "#F0545F"}
KK = {"w": "승", "d": "무", "l": "패"}
WHITE = "#E8E8EC"
# 어두운 배경에서 보이도록 밝게 맞춘 팀 색 (원래 팀색이 어두우면 그대로 쓰지 않는다)
TEAM_COLORS = {
    "에버턴": "#4C7DFF", "리버풀": "#E8384F", "풀럼": WHITE, "본머스": "#F04B4B",
    "선덜랜드": "#F0463C", "토트넘": WHITE, "데포르티보": "#4C8DFF", "바르셀로나": "#D4457A",
    "맨시티": "#6CABDD", "아스널": "#F0455A", "유벤투스": WHITE, "코모": "#4C8DFF", "포르투": "#4C8DFF", "스포르팅": WHITE,
    # 2026-12-08 챔피언스리그
    "비킹": "#E0556B", "페예노르트": WHITE, "비야레알": "#F2D24E", "사바흐": "#F06FB4", "AEK 아테네": "#F2C94E", "갈라타사라이": "#F0743C",
    "AS 로마": "#E8637A", "PSG": "#5AA2FF", "바이에른 뮌헨": "#F0455A", "슬라비아": WHITE, "맨유": "#F0463C", "라이프치히": WHITE,
    "나폴리": "#4FC3F7", "브뤼허": "#4C7DFF",
    "몬차": "#E8384F", "레버쿠젠": "#F0455A", "묀헨글라트바흐": WHITE, "애스턴 빌라": "#B07CFF", "크리스털 팰리스": "#4C8DFF",
    "리즈": "#F2C94E", "입스위치": "#5AA2FF", "헐 시티": "#F5A623", "셀타 비고": "#8AC3EE",
    # KBL·V리그 (2026-12-26)
    "DB": "#3FBF7F", "정관장": "#F0545F", "KT": "#F0545F", "KCC": "#5AA2FF",
    "현대캐피탈": "#5AA2FF", "한국전력": "#F0743C", "한국도로공사": "#3FBF7F", "IBK기업은행": "#5AA2FF",
    "소노": "#5AA2FF", "우리카드": "#F2C94E", "현대건설": "#F2C94E",
    "SK": "#F0545F", "모비스": "#3FBF7F", "삼성": "#5AA2FF", "가스공사": "#F2C94E", "KB스타즈": "#F2C14E", "신한은행": "#5AA2FF",
    "하나은행": "#3FBF9F", "삼성생명": "#5AA2FF", "BNK": "#F0545F",
    "우리은행": "#5AA2FF", "삼성화재": "#F0743C", "LG": "#F2C14E", "KB손해보험": "#F2C14E", "대한항공": "#5AA2FF", "GS칼텍스": "#3FBF9F", "흥국생명": "#F0608F",
    # NBA (글 머리말의 영문 팀 이름)
    "Philadelphia 76ers": "#3F9BEF", "Memphis Grizzlies": "#F2C14E", "New York Knicks": "#F58426",
    "Chicago Bulls": "#E8384F", "Phoenix Suns": "#B08CFF", "LA Clippers": "#5AA2FF",
    "Portland Trail Blazers": "#E8384F", "Minnesota Timberwolves": "#8BD13A",
    "Los Angeles Lakers": "#B08CFF", "Oklahoma City Thunder": "#4C9BFF", "Sacramento Kings": "#A98BFF", "Denver Nuggets": "#5AA2FF",
    "Washington Wizards": "#E8566B", "Indiana Pacers": "#F2C14E", "Charlotte Hornets": "#3FC4C9", "Detroit Pistons": "#F0545F",
    "Orlando Magic": "#4C9BFF", "Miami Heat": "#F0545F", "Cleveland Cavaliers": "#F2B04E", "Dallas Mavericks": "#4C9BFF",
    "Milwaukee Bucks": "#5CC96B", "Toronto Raptors": "#F0545F", "Utah Jazz": "#4FD1C5", "Houston Rockets": "#F0545F",
    "Brooklyn Nets": WHITE, "Golden State Warriors": "#F2C14E", "New Orleans Pelicans": "#F0545F",
    "Boston Celtics": "#3FBF7F", "Atlanta Hawks": "#F0455A", "San Antonio Spurs": "#C9D1D9",
}
NBA = False  # build_one 이 농구(NBA·KBL·WKBL) 글에서 켠다(무승부 없음, 평균 득점·실점, 승 누적)
MIXED = False  # 머리말 mixed: true면 켠다
VOLLEY = False  # 배구 글(KOVO_M·KOVO_W)이면 켠다(점수 = 세트, 승점 대신 승리 수)
DEFAULT_AWAY, DEFAULT_HOME = WHITE, "#4C8DFF"


def team_color(name, fallback):
    if name not in TEAM_COLORS:
        print(f"  ! '{name}' 색이 없어 기본색을 썼어요. TEAM_COLORS에 밝은 색을 추가하세요.")
    return TEAM_COLORS.get(name, fallback)


def goals_for_against(ms):
    if NBA:  # 경기당 평균(소수 첫째 자리)
        n = len(ms)
        return (round(sum(int(m[2].split("–")[0]) for m in ms) / n, 1),
                round(sum(int(m[2].split("–")[1]) for m in ms) / n, 1))
    gf = sum(int(m[2].split("–")[0]) for m in ms)
    ga = sum(int(m[2].split("–")[1]) for m in ms)
    return gf, ga


def cumulative(ms):
    pts = [0]
    for m in ms:
        pts.append(pts[-1] + ({"w": 1, "l": 0} if NBA else {"w": 3, "d": 1, "l": 0})[m[3]])
    return pts


def blank(ax):
    ax.set_facecolor(BG)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])


def draw_form(path, away, home, am, hm, ca, ch):
    fig = plt.figure(figsize=(8, 3.2), dpi=200, facecolor=BG)
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    blank(ax)
    ax.set_xlim(-2.6, 10.3)
    ax.set_ylim(-0.2, 2.3)
    for y, (name, ms, c) in zip([1.55, 0.45], [(away, am, ca), (home, hm, ch)]):
        label = name if len(name) <= 12 else "\n".join(name.rsplit(" ", 1))  # 긴 이름은 두 줄(동그라미와 겹침 방지)
        ax.text(-2.5, y, label, color=c, fontsize=15, fontweight="bold", va="center")
        for i, m in enumerate(ms):
            last = i == len(ms) - 1
            ax.scatter(i + 0.5, y, s=1250 if last else 1100, color=RC[m[3]], zorder=3, linewidths=0)
            if last:
                ax.scatter(i + 0.5, y, s=1800, facecolors="none", edgecolors=TXT, linewidths=1.6, zorder=2)
            ax.text(i + 0.5, y, KK[m[3]], color=BG, fontsize=12, fontweight="bold", ha="center", va="center", zorder=4)
    ax.text(0.5, 2.2, "오래된 경기", color=TXT2, fontsize=9, ha="center")
    ax.text(len(am) - 0.5, 2.2, "가장 최근", color=TXT2, fontsize=9, ha="center")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def draw_goals(path, away, home, am, hm, ca, ch):
    ag, hg = goals_for_against(am), goals_for_against(hm)
    ap, hp = cumulative(am)[-1], cumulative(hm)[-1]
    rows = [("평균 득점", ag[0], hg[0]), ("평균 실점", ag[1], hg[1]), ("승리 · 10경기", ap, hp)] if NBA else [("득점", ag[0], hg[0]), ("실점", ag[1], hg[1]), ("승점", ap, hp)]
    if VOLLEY:
        rows = [("얻은 세트", ag[0], hg[0]), ("내준 세트", ag[1], hg[1])] + rows[2:]
    if MIXED or VOLLEY:  # 리그·컵·유럽 대회가 섞인 10경기는 승점 대신 승리 수
        rows[2] = ("승리", sum(m[3] == "w" for m in am), sum(m[3] == "w" for m in hm))
    fig = plt.figure(figsize=(8, 3.8), dpi=200, facecolor=BG)
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    blank(ax)
    ax.set_xlim(-1.18, 1.18)
    ax.set_ylim(-0.2, 3.3)
    for k, (label, a, h) in enumerate(rows):
        y = 2.35 - k * 1.05
        if NBA:  # 득점·실점은 같은 눈금, 승리는 10경기 기준
            scale = 0.88 / (10 if k == 2 else max(ag[0], ag[1], hg[0], hg[1]))
        else:
            scale = 0.88 / max(a, h, 1)
        ax.plot([-0.9, 0.9], [y, y], color=PANEL, lw=15, solid_capstyle="round", zorder=1)
        ax.plot([0, -a * scale], [y, y], color=ca, lw=15, solid_capstyle="round", zorder=2)
        ax.plot([0, h * scale], [y, y], color=ch, lw=15, solid_capstyle="round", zorder=2)
        ax.text(0, y + 0.36, label, color=TXT2, fontsize=10, ha="center", va="center")
        ax.text(-1.0, y, str(a), color=TXT, fontsize=19, fontweight="bold", ha="right", va="center")
        ax.text(1.0, y, str(h), color=TXT, fontsize=19, fontweight="bold", ha="left", va="center")
    ax.text(-1.15, 3.2, away, color=ca, fontsize=11, fontweight="bold")
    ax.text(1.15, 3.2, home, color=ch, fontsize=11, fontweight="bold", ha="right")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def draw_points(path, away, home, am, hm, ca, ch):
    ap, hp = cumulative(am), cumulative(hm)
    x = np.arange(len(ap))
    fig = plt.figure(figsize=(8, 3.9), dpi=200, facecolor=BG)
    ax = fig.add_axes([0.07, 0.12, 0.74, 0.82])
    ax.set_facecolor(BG)
    ax.fill_between(x, ap, hp, color=ch, alpha=0.10, linewidth=0)
    ax.plot(x, ap, color=ca, lw=3, solid_capstyle="round")
    ax.plot(x, hp, color=ch, lw=3, solid_capstyle="round")
    end = len(ap) - 1
    for series, c in ((ap, ca), (hp, ch)):
        ax.scatter([end], [series[-1]], s=70, color=c, zorder=4, edgecolors=BG, linewidths=2)
    ax.text(end + 0.3, ap[-1], f"{away} {ap[-1]}", color=ca, fontsize=11, fontweight="bold", va="center")
    ax.text(end + 0.3, hp[-1], f"{home} {hp[-1]}", color=ch, fontsize=11, fontweight="bold", va="center")
    ax.set_xlim(0, end)
    ax.set_ylim(0, max(ap[-1], hp[-1]) + 3)
    ax.set_xticks([end // 2, end])
    ax.set_xticklabels([f"{end // 2}경기", f"{end}경기"], color=TXT2, fontsize=10)
    ax.set_yticks([10, 20])
    ax.tick_params(colors=TXT2, length=0)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def read_article(path):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    head = re.match(r"---\n(.*?)\n---\n", text, re.S).group(1)
    meta = {}
    for line in head.splitlines():
        key, _, val = line.partition(":")
        meta[key.strip()] = json.loads(val.strip())
    forms = json.loads(re.search(r"::: forms\n(.*?)\n:::", text, re.S).group(1))
    return meta, forms, text


def build_one(path, out):
    global NBA, MIXED, VOLLEY
    meta, forms, text = read_article(path)
    MIXED = bool(meta.get("mixed"))
    NBA = meta.get("league") in ("NBA", "KBL", "WKBL")  # 농구는 평균 득점·실점으로 그린다
    VOLLEY = meta.get("league") in ("KOVO_M", "KOVO_W")
    away, home = meta["away"], meta["home"]
    am, hm = forms["l"][1], forms["r"][1]
    ca, ch = team_color(away, DEFAULT_AWAY), team_color(home, DEFAULT_HOME)
    if NBA:  # 그림에는 짧은 한글 팀 이름을 쓴다(영문 풀네임은 길어서 겹침)
        away, home = forms["l"][0], forms["r"][0]
    first, second = (home, hm, ch), (away, am, ca)  # 모든 종목은 홈팀이 위·왼쪽
    slug = meta["slug"]
    names = re.findall(r"/assets/editorial/(" + re.escape(slug) + r"-(form|goals|points)\d*\.png)", text)
    painters = {"form": draw_form, "goals": draw_goals, "points": draw_points}
    for fname, kind in names:
        painters[kind](out / fname, first[0], second[0], first[1], second[1], first[2], second[2])
        print("  ->", out / fname)
    if not names:
        print(f"  ! {slug}: 본문에 /assets/editorial/{slug}-form2.png 같은 그림 줄이 없어요.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("articles", nargs="+")
    ap.add_argument("--out", default="assets/editorial")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for a in args.articles:
        print(a)
        build_one(a, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
