"""docs/ipgyeol(입결자료집 웹)의 data.js·index.html에서 입결 배치표용 data.csv를 만든다.

사용: python3 ipgyeol-system/build_data.py
- 수시 학생부교과·학생부종합, 정시 수능위주를 가져온다 (논술·실기·면접 등은 뺀다).
- 컷 종류(50%컷·평균·최저 등)와 이상값 표시는 basis.js가 입결자료집 웹의 코드를 그대로 실행해 정한다.
- 정시 대학별 환산식(IPGYEOL_HW)과 70%컷 학생 과목별 성적(pf)은 hw.json·data.csv에 함께 넣는다.
- 대학 소재지는 index.html의 UREG(대학→시도)와 CAMP(캠퍼스→시도) 표를 그대로 쓴다.
- 지역인재 여부는 index.html의 QUAL 규칙(지역인재 정규식)을 그대로 쓰고,
  대상 지역은 대학 소재지가 속한 권역으로 채운다 (대학별 세부 자격은 요강 확인 필요).
"""
import csv, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "ipgyeol"
HERE = Path(__file__).resolve().parent
OUT = HERE / "data.csv"
HW_OUT = HERE / "hw.json"

js = (SRC / "data.js").read_text(encoding="utf-8")
page = (SRC / "index.html").read_text(encoding="utf-8")

data = json.loads(re.search(r"window\.IPGYEOL_DATA=(\[.*?\]);window\.IPGYEOL_HW=", js, re.S).group(1))
hw = json.loads(re.search(r"window\.IPGYEOL_HW=(\[.*?\]);window\.IPGYEOL_HWLOW=", js, re.S).group(1))
hwlow = json.loads(re.search(r"window\.IPGYEOL_HWLOW=(\[.*?\]);?\s*$", js, re.S).group(1))

# 입결자료집 웹의 컷 종류 판별·이상값 표시를 그대로 실행 (basis.js)
KEYS = ["univ", "dept", "track", "kind", "name", "field", "note", "g50", "g70", "p50", "p70"]
basis = json.loads(subprocess.run(["node", str(HERE / "basis.js")], input=json.dumps([{k: r.get(k) for k in KEYS} for r in data]),
                                  capture_output=True, text=True, check=True).stdout)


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
        "수능최저", "지역인재", "군", "국비율", "수비율", "탐비율", "영어감점", "자격",
        "기준50", "기준70", "확인필요", "환산식", "pf50", "pf70", "반영과목", "연도별"]

out, skipped = [], {"전형 제외": 0, "컷 없음": 0}
pf = lambda p: "/".join("" if x is None else str(x) for x in (p or [])[:5])
for r, (b50, b70, flag) in zip(data, basis):
    kind, track = r.get("kind") or "", r["track"]
    if track == "정시" and kind in ("수능위주", "수능"):
        gubun, c50, c70 = "정시", r.get("p50"), r.get("p70")
    elif track == "정시":  # 정시 학생부 전형(계약학과 등)은 입결자료집 웹에서도 판정하지 않음
        skipped["전형 제외"] += 1
        continue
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
    reg = region_of(r["univ"], r.get("dept"))
    # 1.0.15부터 학과명에 "(지역인재)"가 붙은 모집단위도 지역인재로 본다
    regional = target_of(reg) if REGIONAL.search(name) or "(지역인재)" in (r.get("dept") or "") else ""
    out.append({
        "대학": r["univ"], "소재지": reg, "전형구분": gubun, "전형명": name, "모집단위": r.get("dept", ""),
        "계열": r.get("field") or "", "모집인원": r.get("quota", ""), "경쟁률": r.get("comp", ""), "충원율": "",
        "컷50": "" if c50 is None else c50, "컷70": "" if c70 is None else c70,
        "수능최저": r.get("csatMin", ""), "지역인재": regional,
        "군": (r.get("group") or "").replace("군", ""),
        "국비율": r.get("wK", ""), "수비율": r.get("wM", ""), "탐비율": r.get("wT", ""), "영어감점": "",
        "자격": next((t for t, rx in QUAL if rx.search(name)), ""),
        "기준50": b50, "기준70": b70, "확인필요": flag,
        "환산식": r.get("hw", "") if gubun == "정시" else "",
        "pf50": pf((r.get("pf") or {}).get("50")), "pf70": pf((r.get("pf") or {}).get("70")), "반영과목": r.get("subj", ""),
        # 정시 3개년(어디가): "연도:50%컷:70%컷:경쟁률:인원;…" (빈 값은 비움)
        "연도별": ";".join(":".join([y] + ["" if v.get(k) is None else str(v.get(k)) for k in ("p50", "p70", "c", "q")]) for y, v in sorted((r.get("y3") or {}).items())),
    })

with OUT.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=COLS)
    w.writeheader()
    w.writerows(out)

HW_OUT.write_text(json.dumps({"hw": hw, "low": hwlow}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

from collections import Counter
print(f"{len(out)}행 저장 → {OUT}", file=sys.stderr)
print("구분별", dict(Counter(o["전형구분"] + ("·지역인재" if o["지역인재"] else "") for o in out)), file=sys.stderr)
print("자격 전형", dict(Counter(o["자격"] for o in out if o["자격"])), file=sys.stderr)
print("컷 종류", dict(Counter((o["기준50"], o["기준70"]) for o in out).most_common(8)), file=sys.stderr)
print("확인 필요", sum(1 for o in out if o["확인필요"]), "| 환산식 있음", sum(1 for o in out if o["환산식"] != ""), file=sys.stderr)
print("제외", skipped, "| 소재지 없음", sum(1 for o in out if not o["소재지"]), file=sys.stderr)
