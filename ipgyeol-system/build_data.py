"""docs/ipgyeol(입결자료집 웹)의 data.js·index.html에서 입결 배치표용 data.csv를 만든다.

사용: python3 ipgyeol-system/build_data.py
- 수시 학생부교과·학생부종합, 정시 수능위주를 가져온다 (논술·실기·면접 등은 뺀다).
- 대학 소재지는 index.html의 UREG(대학→시도)와 CAMP(캠퍼스→시도) 표를 그대로 쓴다.
- 지역인재 여부는 index.html의 QUAL 규칙(지역인재 정규식)을 그대로 쓰고,
  대상 지역은 대학 소재지가 속한 권역으로 채운다 (대학별 세부 자격은 요강 확인 필요).
"""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "ipgyeol"
OUT = Path(__file__).resolve().parent / "data.csv"

js = (SRC / "data.js").read_text(encoding="utf-8")
page = (SRC / "index.html").read_text(encoding="utf-8")

data = json.loads(re.search(r"window\.IPGYEOL_DATA=(\[.*?\]);window\.IPGYEOL_HW=", js, re.S).group(1))


def literal(start_pat, open_ch, close_ch):
    i = page.index(start_pat) + len(start_pat) - 1
    depth = 0
    for j in range(i, len(page)):
        if page[j] == open_ch:
            depth += 1
        elif page[j] == close_ch:
            depth -= 1
            if depth == 0:
                return json.loads(page[i : j + 1])
    raise ValueError(start_pat)


ureg_by_region = literal("Object.entries({", "{", "}")
UREG = {u: k for k, us in ureg_by_region.items() for u in us}
CAMP = literal("const CAMP=[", "[", "]")
REGIONAL = re.compile(re.search(r'\["지역인재", "([^"]+)"\]', page).group(1))
# 특별 자격 전형(농어촌·기회균형·특성화고 등): index.html의 QUAL 표에서 지역인재·학교장추천을 뺀 나머지
QUAL = [(t, re.compile(rx)) for t, rx in re.findall(r'\["([^"]+)", "([^"]+)"\]', page[page.index("const QUAL=") :].split(".map(")[0])
        if t != "지역인재" and not t.startswith("학교장")]

GROUPS = [["대전", "세종", "충남", "충북"], ["광주", "전남", "전북"], ["대구", "경북"], ["부산", "울산", "경남"], ["강원"], ["제주"]]


def region_of(univ, dept):
    for p, k in CAMP:
        if p in (dept or ""):
            return k
    return UREG.get(univ, "")


def target_of(region):
    for g in GROUPS:
        if region in g:
            return "·".join(g)
    return region


COLS = ["대학", "소재지", "전형구분", "전형명", "모집단위", "계열", "모집인원", "경쟁률", "충원율", "컷50", "컷70",
        "수능최저", "지역인재", "군", "국비율", "수비율", "탐비율", "영어감점", "자격"]

out, skipped = [], {"전형 제외": 0, "컷 없음": 0}
for r in data:
    kind, track = r.get("kind") or "", r["track"]
    if track == "정시" and kind in ("수능위주", "수능"):
        gubun, c50, c70 = "정시", r.get("p50"), r.get("p70")
    elif kind == "학생부교과":
        gubun, c50, c70 = "교과", r.get("g50"), r.get("g70")
    elif kind == "학생부종합":
        gubun, c50, c70 = "종합", r.get("g50"), r.get("g70")
    else:
        skipped["전형 제외"] += 1
        continue
    if c50 is None and c70 is None:
        skipped["컷 없음"] += 1
        continue
    name = r.get("name") or ""
    if track == "정시" and gubun != "정시":
        name = "정시 " + name
    reg = region_of(r["univ"], r.get("dept"))
    regional = target_of(reg) if REGIONAL.search(name) else ""
    out.append({
        "대학": r["univ"], "소재지": reg, "전형구분": gubun, "전형명": name, "모집단위": r.get("dept", ""),
        "계열": r.get("field") or "", "모집인원": r.get("quota", ""), "경쟁률": r.get("comp", ""), "충원율": "",
        "컷50": "" if c50 is None else c50, "컷70": "" if c70 is None else c70,
        "수능최저": r.get("csatMin", ""), "지역인재": regional,
        "군": (r.get("group") or "").replace("군", ""),
        "국비율": r.get("wK", ""), "수비율": r.get("wM", ""), "탐비율": r.get("wT", ""), "영어감점": "",
        "자격": next((t for t, rx in QUAL if rx.search(name)), ""),
    })

with OUT.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=COLS)
    w.writeheader()
    w.writerows(out)

from collections import Counter
print(f"{len(out)}행 저장 → {OUT}", file=sys.stderr)
print("구분별", dict(Counter(o["전형구분"] + ("·지역인재" if o["지역인재"] else "") for o in out)), file=sys.stderr)
print("자격 전형", dict(Counter(o["자격"] for o in out if o["자격"])), file=sys.stderr)
print("제외", skipped, "| 소재지 없음", sum(1 for o in out if not o["소재지"]), file=sys.stderr)
