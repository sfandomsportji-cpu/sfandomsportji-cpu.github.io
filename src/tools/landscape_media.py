#!/usr/bin/env python3
"""가로로 돌린 폰(터치·가로·높이 520px 이하)을 폭 680px 폰 화면처럼 보이게 하는 미디어쿼리 변환기.

- 폰용(최대 폭) 쿼리: 가로 폰에도 적용되도록 `, LP` 를 덧붙인다.
- PC·태블릿용(최소 폭 > 680) 쿼리: 가로 폰에서는 꺼지도록 `and (min-height:521px)` 등 세 갈래로 나눈다.
- 이미 변환된 쿼리는 건드리지 않는다(여러 번 실행해도 안전). 새 CSS를 추가한 뒤 한 번 더 돌리면 된다.
"""
import re, sys, pathlib

W = 680
W_BY_FILE = {"mint-feature.htm": 600}  # 안세영 특집은 하단 메뉴가 620px 이하에서 나와 더 좁게 잡는다
LP = "screen and (pointer:coarse) and (orientation:landscape) and (max-height:520px)"
ROOT = pathlib.Path(__file__).resolve().parents[2]
TARGETS = sorted((ROOT / "assets/css").glob("*.css")) + [ROOT / "src/mint.css", ROOT / "src/mint-feature.htm"]
MEDIA = re.compile(r"@media([^{;]*)\{")
COND = re.compile(r"\(\s*(min|max)-width\s*:\s*(\d+)px\s*\)")


def convert(prelude: str, W: int = W) -> str | None:
    p = prelude.strip()
    if "pointer" in p or "min-height" in p or "," in p or p.startswith("not "):
        return None
    conds = COND.findall(p)
    if not conds:
        return None
    rest = COND.sub("", p)
    rest = re.sub(r"\b(and|screen)\b|\s", "", rest)
    if rest:  # 다른 조건(prefers-… 등)이 섞인 쿼리는 건드리지 않는다
        return None
    mins = [int(n) for k, n in conds if k == "min"]
    maxs = [int(n) for k, n in conds if k == "max"]
    virtual = all(m <= W for m in mins) and all(m >= W for m in maxs)
    if virtual:
        return f"{p},{LP}"
    if mins and max(mins) > W:  # PC·태블릿용: 가로 폰에서는 끄기
        return ",".join(f"{p} and {extra}" for extra in ("(min-height:521px)", "(pointer:fine)", "(orientation:portrait)"))
    return None


def main() -> None:
    changed = 0
    for f in TARGETS:
        s = f.read_text(encoding="utf-8")
        n = 0

        def sub(m):
            nonlocal n
            new = convert(m.group(1), W_BY_FILE.get(f.name, W))
            if new is None:
                return m.group(0)
            n += 1
            return f"@media {new}{{"

        out = MEDIA.sub(sub, s)
        if n:
            f.write_text(out, encoding="utf-8", newline="")
            print(f"{f.relative_to(ROOT)}: {n}개 변환")
            changed += n
    print("합계", changed)


if __name__ == "__main__":
    main()
