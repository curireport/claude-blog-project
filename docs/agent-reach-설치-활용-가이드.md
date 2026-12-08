# Agent Reach 설치·활용 가이드

> 정리일: 2026-12-08 · Windows PC 설치 및 테스트 완료

Agent Reach는 Claude Code 같은 AI가 인터넷(웹, 유튜브, 네이버 블로그 등)을 읽을 수 있게 해 주는 오픈소스 보조 도구입니다.
- 원본: GitHub `Panniantong/Agent-Reach` (이 문서 정리 시점 버전 1.6.1)
- 공식 Anthropic 제품이 아니라 개인이 만든 오픈소스입니다.

---

## ⚠️ 꼭 지킬 것

1. **`pip install agent-reach`로 설치하지 말 것.** PyPI에 같은 이름의 다른 사람(jgalea) 프로그램이 있습니다. 반드시 아래 GitHub 주소로 설치합니다.
2. 인터넷 다른 설명서에 나오는 `agent-reach install --env=auto`는 **예전 명령**입니다. 지금은 `agent-reach setup`을 씁니다.
3. 로그인이 필요한 채널(Reddit, 트위터, 인스타그램 등)은 **부계정**으로 연결합니다.

---

## 설치 방법 (Windows)

1. **파이썬 설치:** https://www.python.org/downloads/ 에서 설치합니다. 첫 화면에서 **"Add python.exe to PATH"를 꼭 체크**합니다.
2. **PowerShell을 열고** 아래 명령을 순서대로 실행합니다.

```
py --version
py -m pip install --user pipx
py -m pipx ensurepath
```

3. **PowerShell을 껐다가 다시 엽니다.**
4. 이어서 실행합니다.

```
pipx install https://github.com/Panniantong/agent-reach/archive/main.zip
agent-reach setup
agent-reach check --text
```

### Mac
- python.org에서 설치한 뒤 **Install Certificates.command를 실행**합니다.
- 명령은 `py` 대신 `python3`을 씁니다.
- `externally-managed-environment` 오류가 나면 `brew install pipx`를 실행한 다음 `pipx ensurepath`를 실행합니다.

---

## 테스트 결과 (내 PC)

| 기능 | 결과 | 비고 |
|---|---|---|
| 유튜브 검색·영상 정보·자막 | ✅ | |
| 웹 검색 | ✅ | |
| 웹페이지 읽기 | ✅ | 읽는 방법 두 가지 중 하나가 막혀도 다른 하나로 읽힘 |
| 네이버 블로그 읽기 | ✅ | **모바일 주소에서만 됨** (아래 참고) |
| GitHub, V2EX | ✅ | 당장 쓸 일 없음 |
| 빌리빌리 | 일부 ❌ | 중국 사이트라 무시해도 됨 |

### 네이버 블로그 읽는 법 (중요)
- ❌ `https://blog.naver.com/curireport/글번호` → 본문이 비어 있다고 나옴 (CRAWL_EMPTY_CONTENT)
- ✅ `https://m.blog.naver.com/curireport/글번호` → 제목, 본문, 해시태그, 공감 수까지 정상으로 읽힘
- 즉 **`blog`를 `m.blog`로 바꾸면 됩니다.**
- 오류 메시지에 `retry later`가 나오면 1분쯤 기다렸다가 다시 실행합니다.

---

## 자주 쓰는 명령

```
agent-reach read https://m.blog.naver.com/아이디/글번호
agent-reach youtube search "대림 비데 노즐 교체" --limit 5
agent-reach check --text      # 동작 점검
agent-reach skill             # Claude Code 연결 상태 확인
agent-reach update            # 업데이트
agent-reach uninstall         # 지우기 (이어서 pipx uninstall agent-reach)
```

---

## Claude Code에서 활용하는 부탁 예시

처음에는 부탁할 때 **"agent-reach를 써서"**라고 직접 말해 주는 게 확실합니다.

**🌱 미래온 성장연구소**
- "agent-reach로 내 블로그 m.blog.naver.com/curireport 최근 글 5개를 읽고, 공감이 많은 글의 공통점과 다음 글 주제 3개를 제안해 줘"
- "'수능 이의신청' 관련 유튜브 영상을 검색해서 학부모들이 궁금해하는 포인트를 정리해 줘"

**🛒 큐리포트**
- "[제품명] 유튜브 리뷰 영상 5개를 찾아서 자막을 읽고, 자주 언급되는 장단점을 정리한 다음 쇼츠 스크립트 초안을 써 줘"

**🔧 바로바스**
- "'대림 비데 노즐 교체' 유튜브 영상을 검색해서 조회수 높은 영상의 구성(도입-과정-마무리)을 분석해 주고, 우리 부속품 영상 기획안을 만들어 줘"

> 다른 사람의 블로그나 영상은 분석과 참고용으로만 쓰고, 문장을 그대로 옮기지 않습니다. 저작권 문제와 네이버 저품질 위험이 있습니다.

---

## 자주 나는 오류

| 증상 | 해결 |
|---|---|
| `py` 또는 `python3`를 찾을 수 없음 | 파이썬을 다시 설치합니다. Windows는 PATH 체크를 꼭 합니다 |
| `agent-reach`를 찾을 수 없음 | 터미널이나 PowerShell을 껐다가 다시 엽니다 |
| 네이버 블로그 본문이 비어 있음 | `m.blog.naver.com` 주소로 바꿉니다 |
| `retry later` | 1분쯤 기다렸다가 다시 실행합니다 |
