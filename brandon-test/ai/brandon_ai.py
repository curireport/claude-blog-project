"""카톡 관계 리포트 - AI 버전 (개인 테스트용)

카카오톡 대화 내보내기(.txt)를 읽고 Claude가 대화를 기간별로 읽은 뒤
'대화를 다 읽은 친구가 쓴 편지' 형식의 관계 리포트를 만든다.

사용 예:
    python brandon_ai.py 대화.txt --dry-run          # API 호출 없이 통계, 조각 수, 예상 비용만 확인
    python brandon_ai.py 대화.txt --me 지우          # 실제 리포트 만들기 (받는 사람: 지우)

주의: --dry-run이 아니면 대화 내용이 Anthropic API로 전송된다.
"""
import argparse
import html
import json
import re
import sys
import webbrowser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

MAIN_MODEL = "claude-opus-5-5"
CHUNK_CHARS = 60_000          # 한 번에 AI에게 읽힐 대화 분량(글자 수)
PRICES = {                    # 100만 토큰당 달러 (입력, 출력)
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}

# ---------------------------------------------------------------- 파싱
RE_PC_DATE = re.compile(r"^-{3,}\s*(\d{4})년 (\d{1,2})월 (\d{1,2})일")
RE_PC = re.compile(r"^\[([^\]]+)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$")
RE_MO = re.compile(r"^(\d{4})(?:년|\.)\s*(\d{1,2})(?:월|\.)\s*(\d{1,2})(?:일|\.)?\s*(오전|오후)\s*(\d{1,2}):(\d{2}),\s*(.+?) : (.*)$")


def h24(ap, h):
    h = int(h)
    if ap == "오후" and h < 12:
        h += 12
    if ap == "오전" and h == 12:
        h = 0
    return h


def parse(text):
    out, cur, day = [], None, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if m := RE_PC_DATE.match(line):
            day, cur = (int(m[1]), int(m[2]), int(m[3])), None
            continue
        if day and (m := RE_PC.match(line)):
            cur = {"who": m[1].strip(), "t": datetime(*day, h24(m[2], m[3]), int(m[4])), "x": m[5]}
            out.append(cur)
            continue
        if m := RE_MO.match(line):
            cur = {"who": m[7].strip(), "t": datetime(int(m[1]), int(m[2]), int(m[3]), h24(m[4], m[5]), int(m[6])), "x": m[8]}
            out.append(cur)
            continue
        if re.match(r"^\d{4}(년|\.)", line):
            cur = None
            continue
        if cur:
            cur["x"] += "\n" + line
    out.sort(key=lambda m: m["t"])
    return out


# ---------------------------------------------------------------- 숫자 통계 (규칙 기반)
ENDEAR = ["자기", "여보", "애기", "공주", "공쥬", "왕자", "곰돌이", "강아지", "귀요미", "오구오구", "뽀뽀"]
TYPOS = [(r"구지", "구지", "굳이"), (r"어의\s?없", "어의없", "어이없"), (r"몇일", "몇일", "며칠"), (r"왠만", "왠만", "웬만"),
         (r"금새", "금새", "금세"), (r"되요", "되요", "돼요"), (r"희안", "희안", "희한"), (r"오랫만", "오랫만", "오랜만"),
         (r"(그|이|저|말|생각|마음)데로", "~데로", "~대로"), (r"일부로", "일부로", "일부러")]
EMO = re.compile(r"ㅋㅋ|ㅎㅎ|ㅠㅠ|ㅜㅜ|하하|!|이모티콘")
GAP = timedelta(hours=6)


def basic(ms):
    P = {}
    prev = None
    for m in ms:
        p = P.setdefault(m["who"], {"name": m["who"], "messages": 0, "chars": 0, "starts": 0, "rep": [], "questions": 0, "emotions": 0, "night": 0})
        p["messages"] += 1
        p["chars"] += len(m["x"])
        p["questions"] += "?" in m["x"]
        p["emotions"] += bool(EMO.search(m["x"]))
        p["night"] += m["t"].hour < 5 or m["t"].hour >= 23
        if not prev or m["t"] - prev["t"] >= GAP:
            p["starts"] += 1
        elif prev["who"] != m["who"]:
            p["rep"].append((m["t"] - prev["t"]).total_seconds() / 60)
        prev = m
    people = sorted(P.values(), key=lambda p: -p["messages"])
    for p in people:
        p["medianReplyMin"] = round(median(p["rep"])) if p["rep"] else None
        del p["rep"]
    return people


def stats(ms):
    people = basic(ms)
    names = [p["name"] for p in people[:2]]
    extra = {n: {"endearments": Counter(), "typos": Counter(), "sayLove": 0, "laughChars": 0} for n in names}
    for m in ms:
        e = extra.get(m["who"])
        if not e:
            continue
        for w in ENDEAR:
            if c := m["x"].count(w):
                e["endearments"][w] += c
        for pat, wrong, right in TYPOS:
            if re.search(pat, m["x"]):
                e["typos"][f"{right}→{wrong}"] += 1
        e["sayLove"] += "사랑해" in m["x"]
        e["laughChars"] += m["x"].count("ㅋ")
    for p in people[:2]:
        e = extra[p["name"]]
        p["endearments"] = dict(e["endearments"].most_common(4))
        p["typos"] = dict(e["typos"].most_common(4))
        p["sayLove"], p["laughChars"] = e["sayLove"], e["laughChars"]

    by_day = Counter(m["t"].date() for m in ms)
    busiest = by_day.most_common(1)[0]
    first, last = ms[0]["t"], ms[-1]["t"]
    span_days = (last - first).days + 1
    cut = last - timedelta(days=30) if span_days >= 60 else first + timedelta(days=span_days * 2 / 3)
    before = [m for m in ms if m["t"] < cut]
    after = [m for m in ms if m["t"] >= cut]
    recent = None
    if len(before) > 20 and after:
        b, a = {p["name"]: p for p in basic(before)}, {p["name"]: p for p in basic(after)}
        recent = {
            "windowDays": (last - cut).days,
            "messagesPerDayBefore": round(len(before) / max(1, (cut - first).days), 1),
            "messagesPerDayRecent": round(len(after) / max(1, (last - cut).days), 1),
            "people": [{
                "name": n,
                "startsBefore": b.get(n, {}).get("starts", 0), "startsRecent": a.get(n, {}).get("starts", 0),
                "medianReplyBefore": b.get(n, {}).get("medianReplyMin"), "medianReplyRecent": a.get(n, {}).get("medianReplyMin"),
                "emotionRateBefore": round(b[n]["emotions"] / b[n]["messages"], 2) if n in b else None,
                "emotionRateRecent": round(a[n]["emotions"] / a[n]["messages"], 2) if n in a else None,
            } for n in names],
        }
    return {
        "period": {"from": first.strftime("%Y-%m-%d"), "to": last.strftime("%Y-%m-%d"), "days": span_days},
        "totalMessages": len(ms),
        "people": people[:2],
        "otherParticipants": [p["name"] for p in people[2:]],
        "busiestDay": {"date": busiest[0].isoformat(), "messages": busiest[1]},
        "recent": recent,
    }


# ---------------------------------------------------------------- 대화를 기간별 조각으로 나누기
def chunks(ms, size=CHUNK_CHARS):
    by_month = defaultdict(list)
    for m in ms:
        by_month[m["t"].strftime("%Y-%m")].append(f'{m["t"]:%m/%d %H:%M} {m["who"]}: {m["x"]}')
    out, buf, label = [], [], []
    for month, lines in by_month.items():
        for line in lines:
            if buf and sum(map(len, buf)) + len(line) > size:
                out.append({"label": f"{label[0]}~{label[-1]}", "text": "\n".join(buf)})
                buf, label = [], []
            buf.append(line)
            if not label or label[-1] != month:
                label.append(month)
    if buf:
        out.append({"label": f"{label[0]}~{label[-1]}", "text": "\n".join(buf)})
    return out


# ---------------------------------------------------------------- Claude 호출
NOTE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["mood", "events", "habits_and_jokes", "nicknames", "conflicts", "care_moments", "quotes"],
    "properties": {
        "mood": {"type": "string"},
        "events": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["date", "what", "weight"],
                   "properties": {"date": {"type": "string"}, "what": {"type": "string"}, "weight": {"type": "string", "enum": ["큰일", "보통", "작은일"]}}}},
        "habits_and_jokes": {"type": "array", "items": {"type": "string"}},
        "nicknames": {"type": "array", "items": {"type": "string"}},
        "conflicts": {"type": "array", "items": {"type": "string"}},
        "care_moments": {"type": "array", "items": {"type": "string"}},
        "quotes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["date", "who", "text", "why"],
                   "properties": {"date": {"type": "string"}, "who": {"type": "string"}, "text": {"type": "string"}, "why": {"type": "string"}}}},
    },
}

NOTE_SYSTEM = """너는 두 사람의 카카오톡 대화 한 구간을 읽고, 나중에 관계 리포트를 쓰기 위한 메모를 만드는 분석가야.
- 대화에 실제로 나온 것만 적어. 추측은 '~로 보임'처럼 표시하고, 없는 사건은 만들지 마.
- events: 이사, 이직, 여행, 다툼, 가족 일, 건강, 기념일처럼 관계에 의미 있는 일. 날짜는 대화에 찍힌 날짜(YYYY-MM-DD)로. 최대 8개.
- habits_and_jokes: 반복되는 말버릇, 둘만의 농담, 맞춤법 실수와 그 반응, 생활 습관. 최대 6개.
- nicknames: 서로 부르는 애칭과 누가 쓰는지.
- conflicts: 서운함, 다툼, 긴장. 누가 어떻게 풀었는지까지.
- care_moments: 서로 챙기고 위로한 장면.
- quotes: 리포트에 인용하면 좋을 짧은 대화(한 줄 40자 이내) 최대 4개. text는 원문 그대로, why는 왜 인상적인지.
- mood: 이 구간의 전반적 분위기와 변화 2~3문장.
모든 항목은 한국어로 짧게 써."""

LETTER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["intro", "chapters"],
    "properties": {
        "intro": {"type": "string"},
        "chapters": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                     "required": ["emoji", "title", "body", "is_warning"],
                     "properties": {"emoji": {"type": "string"}, "title": {"type": "string"},
                                    "body": {"type": "string"}, "is_warning": {"type": "boolean"}}}},
    },
}

LETTER_SYSTEM = """너는 두 사람의 카카오톡 대화를 처음부터 끝까지 다 읽은 다정하고 눈치 빠른 친구야.
받는 사람에게 반말로, 편지처럼 관계 리포트를 써. 리포트는 '도입부'와 '챕터'로 나뉘어.
도입부는 누구나 먼저 읽는 부분이고, 챕터는 목차만 먼저 보인 뒤 나중에 열리는 부분이야.

intro (도입부, 마크다운, 1,200~1,800자):
- "{받는 사람}아/야, 솔직히 고백할게."처럼 시작. 몇 년/몇 개월 동안 몇 개의 메시지를 읽었는지 말해.
- 로맨틱한 고백이 아니라 의외의 생활 디테일 하나로 마음을 열어.
- 둘만의 웃긴 장면 하나를 메모의 quotes에서 골라 인용 블록(>)으로 그대로 인용해.
- 함께 넘은 큰일들을 한 문장으로 훑기만 하고 자세히 풀지는 마.
- 마지막 문단은 최근 대화에서 보인 신호를 암시만 하고 끝내. 무엇인지는 말하지 말고 "지금부터 하나씩 다 얘기해 줄게"처럼 다음을 읽고 싶게 만들어.

chapters (4개, 순서대로):
1. 둘만의 말버릇, 애칭, 역할 (웃음 위주)
2. 함께 넘어온 큰일들과 그때 서로를 붙잡아 준 방식 (시간 순)
3. 가장 힘들었던 시기와 그때의 마음 (메모에 없으면 '가장 빛났던 순간'으로)
4. 요즘 깜빡이는 경고등과 이번 주에 해볼 구체적 행동 3가지 (is_warning: true). 경고등이 없으면 솔직하게 없다고 쓰고 관계를 지키는 습관을 제안.
각 챕터:
- title: 목차에 먼저 보이는 제목. 대화 속 실제 장소, 날짜, 사물을 넣어 구체적이고 궁금하게 (예: "OO 옥상에서 OO까지, 위기가 증명한 너희의 바닥"). 25~35자.
- emoji: 제목에 어울리는 이모지 하나.
- body: 마크다운, 800~1,500자. 근거가 되는 숫자나 인용(>)을 넣어.
- 마지막에 한 줄 서명 "— 너희 대화를 다 읽은 친구가"는 4번 챕터 끝에만.

규칙:
- 주어진 통계와 메모에 있는 사실만 써. 사건, 숫자, 인용을 지어내지 마. 숫자는 그대로 써.
- 받는 사람은 '너', 상대는 이름으로 불러.
- 건강, 가족, 소송, 이별 같은 무거운 일은 담담하고 조심스럽게. 진단하거나 단정하지 마.
- 숫자로 관계를 판정하지 말고, 대화를 돌아보는 계기가 되게 써."""


def make_client():
    try:
        import anthropic
    except ImportError:
        sys.exit("anthropic 패키지가 없어요. 먼저 실행하세요:  pip install anthropic")
    return anthropic, anthropic.Anthropic()


def ask(client, model, system, user, effort, schema=None, max_tokens=16000):
    kwargs = dict(model=model, max_tokens=max_tokens, system=system,
                  messages=[{"role": "user", "content": user}],
                  output_config={"effort": effort, **({"format": {"type": "json_schema", "schema": schema}} if schema else {})})
    if model in FALLBACK_MODELS:  # 안전 필터에 걸리면 서버가 다른 모델로 자동 재시도
        stream = client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    else:
        stream = client.messages.stream(**kwargs)
    with stream as st:  # 긴 응답도 시간 초과 없이 받도록 스트리밍
        res = st.get_final_message()
    if res.stop_reason == "refusal":
        raise RuntimeError("Claude가 이 구간 처리를 거절했어요.")
    if res.stop_reason == "max_tokens":
        raise RuntimeError("답이 너무 길어 중간에 끊겼어요.")
    text = "".join(b.text for b in res.content if b.type == "text")
    return text, res.usage


def estimate(parts, model):
    chars = sum(len(p["text"]) for p in parts)
    tok_in = chars / 1.2 + len(parts) * 800      # 한국어는 대략 1.2글자당 1토큰으로 잡음
    tok_out = len(parts) * 2500
    pi, po = PRICES.get(model, PRICES[MAIN_MODEL])
    letter = (len(parts) * 2500 + 3000) / 1e6 * PRICES[MAIN_MODEL][0] + 8000 / 1e6 * PRICES[MAIN_MODEL][1]
    return round(tok_in), round(tok_in / 1e6 * pi + tok_out / 1e6 * po + letter, 2)


# ---------------------------------------------------------------- 결과 저장
def md_html(md):
    out, in_list = [], False
    for line in md.splitlines():
        s = html.escape(line)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        if line.startswith("- ") or re.match(r"^\d+\. ", line):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append("<li>" + re.sub(r"^(-|[0-9]+\.) ", "", s) + "</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if line.startswith("#"):
            out.append(f"<h3>{s.lstrip('#').strip()}</h3>")
        elif line.startswith(">"):
            out.append(f"<blockquote>{s[4:].strip()}</blockquote>")
        elif line.strip():
            out.append(f"<p>{s}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def to_markdown(letter):
    parts = [letter["intro"]]
    for c in letter["chapters"]:
        parts.append(f"## {c['emoji']} {c['title']}\n\n{c['body']}")
    return "\n\n".join(parts)


def to_html(letter, title):
    teaser = "".join(
        f'<li class="{"blur" if c["is_warning"] else ""}"><span>{html.escape(c["emoji"])}</span>{html.escape(c["title"])}</li>'
        for c in letter["chapters"])
    chapters = "".join(
        f'<section><h2><span>{html.escape(c["emoji"])}</span> {html.escape(c["title"])}</h2>{md_html(c["body"])}</section>'
        for c in letter["chapters"])
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<link href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&family=Gothic+A1:wght@400;700;800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#fff1ec;color:#17181d;font:18px/1.95 "Gowun Batang",serif}}
main{{max-width:720px;margin:40px auto;background:#fffdfb;padding:clamp(24px,5vw,56px);border-radius:6px;box-shadow:0 18px 40px -24px rgba(120,40,20,.35)}}
p{{margin:0 0 1.1em}}h2,h3,.tz,button{{font-family:"Gothic A1",sans-serif}}
h2{{font-weight:800;font-size:22px;line-height:1.35;margin:2.4em 0 .8em}}h3{{font-size:18px;margin:1.6em 0 .4em}}
blockquote{{margin:0 0 1.2em;padding:6px 0 6px 18px;border-left:3px solid #e8492f;font-family:"Gothic A1",sans-serif;font-size:16px;font-weight:700}}
.tz{{margin:2em 0 0}}.tz b{{display:block;font-size:19px;font-weight:800;margin-bottom:10px}}
.tz ul{{list-style:none;margin:0;padding:0;border:1.5px solid #e4e5ea;border-radius:16px;overflow:hidden}}
.tz li{{display:flex;gap:12px;align-items:center;padding:16px 20px;border-top:1px solid #eee;font-size:16px;line-height:1.5}}
.tz li:first-child{{border-top:0}}.tz li.blur{{filter:blur(5px);user-select:none}}.locked .tz li.blur{{filter:blur(5px)}}
button{{margin:18px 0 0;width:100%;min-height:52px;border:0;border-radius:12px;background:#17181d;color:#fff;font-size:17px;font-weight:800;cursor:pointer}}
.note{{font-family:"Gothic A1",sans-serif;font-size:13px;color:#777;text-align:center;margin-top:8px}}
#rest{{display:none}}body.open #rest{{display:block}}body.open #unlock,body.open .note{{display:none}}body.open .tz li.blur{{filter:none}}
@media(max-width:600px){{main{{margin:0;border-radius:0}}body{{font-size:17px}}}}</style></head>
<body><main>{md_html(letter["intro"])}
<div class="tz"><b>아직 말하지 않은 것:</b><ul>{teaser}</ul></div>
<button id="unlock" type="button">전체 리포트 열기</button><p class="note">테스트 버전이라 결제 없이 열려요.</p>
<div id="rest">{chapters}</div></main>
<script>document.getElementById('unlock').onclick=()=>document.body.classList.add('open')</script></body></html>"""


# ---------------------------------------------------------------- 실행
def main():
    ap = argparse.ArgumentParser(description="카톡 관계 리포트 - AI 버전")
    ap.add_argument("file", help="카카오톡에서 내보낸 .txt 파일")
    ap.add_argument("--me", help="편지를 받을 사람 이름 (기본: 메시지가 가장 많은 사람)")
    ap.add_argument("--chunk-model", default=MAIN_MODEL, help=f"구간별로 읽는 모델 (기본 {MAIN_MODEL}, 저렴하게: claude-haiku-5-5)")
    ap.add_argument("--dry-run", action="store_true", help="API를 호출하지 않고 통계와 예상 비용만 보기")
    ap.add_argument("--yes", action="store_true", help="전송 확인 질문 건너뛰기")
    ap.add_argument("--out", default="report_out", help="결과를 저장할 폴더")
    args = ap.parse_args()

    text = Path(args.file).read_text(encoding="utf-8-sig", errors="replace")
    ms = parse(text)
    if len({m["who"] for m in ms}) < 2:
        sys.exit("대화를 읽지 못했거나 참여자가 한 명뿐이에요. 카카오톡에서 내보낸 .txt 파일인지 확인해 주세요.")
    facts = stats(ms)
    names = [p["name"] for p in facts["people"]]
    me = args.me or names[0]
    if me not in names:
        sys.exit(f"--me 이름을 찾지 못했어요. 가능한 이름: {', '.join(names)}")
    parts = chunks(ms)
    tok, cost = estimate(parts, args.chunk_model)

    print(f"\n메시지 {len(ms):,}개 · {facts['period']['from']} ~ {facts['period']['to']} · 참여자 {', '.join(names)}")
    print(f"AI가 읽을 구간 {len(parts)}개 · 입력 약 {tok:,} 토큰 · 예상 비용 약 ${cost} (구간 모델: {args.chunk_model})")
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    (out / "facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if args.dry_run:
        print(f"\n[dry-run] API를 호출하지 않았어요. 통계는 {out / 'facts.json'}에 저장했어요.")
        return
    anthropic, client = make_client()
    try:  # 대화를 보내기 전에 로그인 상태만 확인 (모델 정보 조회, 요금 없음)
        client.models.retrieve(MAIN_MODEL)
    except TypeError:
        sys.exit("\nAPI 로그인 정보가 없어요. 이 창에서 아래처럼 키를 넣은 뒤 다시 실행해 주세요.\n"
                 '  PowerShell:  $env:ANTHROPIC_API_KEY="sk-ant-..."\n'
                 "  명령 프롬프트: set ANTHROPIC_API_KEY=sk-ant-...")
    except anthropic.AuthenticationError:
        sys.exit("\nAPI 키가 올바르지 않아요. Claude Console에서 키를 다시 확인해 주세요.")
    except anthropic.APIConnectionError:
        sys.exit("\nAnthropic 서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.")

    if not args.yes:
        ok = input("\n대화 내용이 Anthropic API로 전송돼요. 진행할까요? (y/N) ").strip().lower()
        if ok != "y":
            return print("취소했어요.")

    notes_path = out / "notes.json"
    notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else {}
    todo = [p for p in parts if p["label"] not in notes]
    print(f"\n1단계: 구간별로 읽는 중 ({len(parts) - len(todo)}개는 이전 결과 재사용)")
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {pool.submit(ask, client, args.chunk_model, NOTE_SYSTEM,
                                f"참여자: {', '.join(names)}\n구간: {p['label']}\n\n{p['text']}", "medium", NOTE_SCHEMA, 8000): p for p in todo}
            for i, job in enumerate(as_completed(jobs), 1):
                p = jobs[job]
                try:
                    txt, _ = job.result()
                    notes[p["label"]] = json.loads(txt)
                    notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
                    print(f"  [{i}/{len(todo)}] {p['label']} 완료")
                except (RuntimeError, json.JSONDecodeError) as e:
                    print(f"  [{i}/{len(todo)}] {p['label']} 건너뜀: {e}")
    except anthropic.AuthenticationError:
        sys.exit("API 인증에 실패했어요. ANTHROPIC_API_KEY 설정을 확인해 주세요.")

    print("\n2단계: 편지 쓰는 중")
    timeline = [{"구간": k, **v} for k, v in sorted(notes.items())]
    user = (f"받는 사람: {me}\n상대: {', '.join(n for n in names if n != me)}\n\n"
            f"[숫자 통계]\n{json.dumps(facts, ensure_ascii=False, default=str)}\n\n"
            f"[구간별 메모, 시간 순]\n{json.dumps(timeline, ensure_ascii=False)}")
    try:
        txt, usage = ask(client, MAIN_MODEL, LETTER_SYSTEM, user, "high", LETTER_SCHEMA, 32000)
        letter = json.loads(txt)
    except anthropic.AuthenticationError:
        sys.exit("API 인증에 실패했어요. ANTHROPIC_API_KEY 설정을 확인해 주세요.")
    (out / "report.json").write_text(json.dumps(letter, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "report.md").write_text(to_markdown(letter), encoding="utf-8")
    page = out / "report.html"
    page.write_text(to_html(letter, f"{me}에게 쓰는 편지"), encoding="utf-8")
    print(f"\n완료! {page.resolve()}")
    webbrowser.open(page.resolve().as_uri())


if __name__ == "__main__":
    main()
