# 로드맵

남은 개선점과 구조를 넓힐 방향을 한곳에 모읍니다. 근거는 정적 감사 `AUDIT_MASTER.md`, 구조 문서 `ARCHITECTURE.md`,
파일별 심층 리뷰(#120), 사용 확대 계획 `docs/superpowers/plans/2026-12-06-adoption.md` 입니다.
날짜는 약속하지 않고 순서만 적습니다. 이슈가 있는 항목은 이슈에서 진행 상황을 봅니다.

**우선순위.** P1 은 데이터 공백·비밀 노출·운영 중단으로 이어질 수 있어 먼저 고칩니다. P2 는 조용히 틀린 결과나 헷갈리는 동작을
남기는 것, P3 은 속도·정리·드문 경계입니다.

## 지금 상태

일일 배치, 터미널 화면(`sw-flow`·`sw-ledger`), BYO 수집기, 합성 데모와 공개 랜딩이 모두 돌아갑니다. 2026-12-06 정적 감사는
Critical 0 · High 3 · Medium 4 · Low 17 · Info 1 을 찾았고, High 셋(H-1 잘린 종목을 완료로 표시, H-2 `*.env` 무시 규칙 누락,
H-3 늘 통과하는 검증 D 층 ④)은 #119 에서 다룹니다. 이어서 파일별 심층 리뷰(#120)가 High 4 · Medium 40 을 더 적었습니다(High 하나는 H-3 과 같습니다).
타입 힌트·독스트링은 #122 에서 넣었고, 그때 L-13(`_PAYLOAD_ACTOR`)을 지웠습니다. L-14 는 지우면 동작이 같지 않아 남겼습니다.
지금 진행 중인 것은 mypy 타입 검사·pre-commit 설정·`site/`·`hatch_build.py` 린트(L-16, #123), 그리고 설정 값의 타입화와 페이로드
TypedDict 스키마입니다. 주간 자기 검증 실패(#114·#116)는 #121 로 닫혔습니다.

## 남은 개선점

ID 가 `M-`·`L-`·`I-` 로 시작하면 `AUDIT_MASTER.md` 의 항목이고, `#120` 은 심층 리뷰에서 새로 나온 항목입니다.

### BYO 수집기

| 우선 | ID | 내용 | 이슈 |
|---|---|---|---|
| P1 | #120 High | 한국투자·NH 어댑터의 토큰 발급 실패가 종목 실패로 넘어가 종목마다 토큰을 다시 받습니다 | [#124](https://github.com/younghwan91/sector-flow/issues/124) |
| P1 | M-1 | 키움·증권사 전송이 네트워크 오류·5xx 를 재시도하지 않습니다(DART 는 합니다) | [#126](https://github.com/younghwan91/sector-flow/issues/126) |
| P2 | L-1 | `TokenConflict`·`BrokerError` 가 CLI 에서 생 트레이스백으로 끝납니다 | |
| P2 | L-2 | 키움 전송이 객체가 아닌 JSON(배열·`null`)을 그대로 넘깁니다 | |
| P2 | L-3 | 실패율 관문이 실패 종목이 아니라 실패 항목을 셉니다 | |
| P2 | #120 | LS·DB 어댑터는 응답이 최신순이라고 가정합니다. 오래된 순이면 최근 날짜가 조용히 빠지므로 `walk_back` 이 끝날 쪽을 덮었는지 확인해야 합니다 | |
| P2 | #120 | 전체 수집 `backfill` 의 끝날이 오늘이라, 장중에 돌리면 잠정 값이 확정치처럼 저장됩니다(지도 전용은 앞 거래일에서 끝납니다) | |
| P3 | L-11 | 증권사 경로 허용 목록이 `{symbol}` 자리에 `..` 를 받습니다 | [#133](https://github.com/younghwan91/sector-flow/issues/133) |
| P3 | #120 | `window_start` 독스트링이 말하는 방향(창이 넓어진다)이 실제(거래일이 모자란다)와 반대입니다 | |

### 운영 배치·알림·웹 서버

| 우선 | ID | 내용 | 이슈 |
|---|---|---|---|
| P1 | #120 | 실패 알림으로 나가는 꼬리 30줄에 DB 접속 문자열 가리기가 없습니다(첫 DB 조회만 가립니다) | [#125](https://github.com/younghwan91/sector-flow/issues/125) |
| P1 | 운영 | 2027 년 KRX 휴장 달력이 잠정입니다. 12월 KRX 공지와 대조해 `scripts/krx_calendar.py` 의 `PROVISIONAL` 에서 뺍니다(소유자) | |
| P2 | #120 | `scripts/_env.sh` 가 `.env` 로 부르는 쪽 환경을 조용히 덮습니다(시험 DB 를 줘도 운영 DB 를 읽습니다) | [#127](https://github.com/younghwan91/sector-flow/issues/127) |
| P2 | #120 | `scripts/digest.py --out` 이 게시된 폴더를 가리켜도 막지 않습니다 | [#128](https://github.com/younghwan91/sector-flow/issues/128) |
| P2 | #120 | `scripts/serve.sh` 가 끌 서버를 명령줄 이름으로만 확인해, 손으로 띄운 서버가 pid 파일을 덮으면 엉뚱한 서버를 끕니다 | [#129](https://github.com/younghwan91/sector-flow/issues/129) |
| P2 | #120 | 끊긴 바꿔 끼우기가 남긴 `.replaced.N`(그날의 유일한 사본)도 하루가 지나야 되돌립니다 | |
| P3 | #120 | 배치의 부분 검증(`--layers M`·`--layers X`)이 전 층 검증이 쓴 `CLAIMS.txt` 를 지웁니다(내용은 `VERIFY.txt` 에 남습니다) | [#131](https://github.com/younghwan91/sector-flow/issues/131) |
| P3 | L-4 | 웹 서버가 폴더를 바꿔 끼우는 순간의 요청에 연결을 끊고, `/healthz` 가 503 을 낼 수 있습니다 | |
| P3 | L-8 | 웹 서버 gzip 캐시에 상한이 없습니다 | |
| P3 | L-17 | KRX 달력이 `datetime` 을 받으면 휴장을 못 찾습니다(지금 호출자는 영향 없음) | [#132](https://github.com/younghwan91/sector-flow/issues/132) |

### 검증 하네스

| 우선 | ID | 내용 |
|---|---|---|
| P2 | #120 | `scripts/verify_merge.py` 의 린트 단계가 ruff 종료코드를 보지 않아, ruff 가 없으면 통과로 끝납니다 |
| P2 | #120 | 변이를 하나씩 주입하는 모드가 워크트리 소스를 제자리에서 바꾸고, SIGTERM 으로 죽으면 되돌리지 못합니다 |
| P2 | #120 | 검증 A 층 항등식의 최대오차가 부호 있는 최대값이라 음의 어긋남 한 행을 놓칩니다 |
| P3 | L-15 | `sector_actor_win` 은 검사 대조용 독립 구현이라 검사 쪽으로 옮깁니다 |

### 공개 표면·배포

| 우선 | ID | 내용 | 이슈 |
|---|---|---|---|
| P2 | #120 | 설치본 템플릿의 원격 요청 탐지(`AUTO_FETCH`)에 사각이 있습니다(`@import "…"`·`//host`·따옴표 없는 속성 등) | [#130](https://github.com/younghwan91/sector-flow/issues/130) |
| P2 | L-10 | 릴리스 워크플로가 쓰기 권한을 워크플로 전체에 주고 액션을 태그로 고정합니다 | |

### 배치 속도와 생성기

속도 항목은 리포트(`payload.json`)가 바이트 동일한지 확인한 뒤에만 넣습니다(`CLAUDE.md` 의 `perf` 규칙).

| 우선 | ID | 내용 |
|---|---|---|
| P2 | #120 | `scripts/sector_flow.py` 에 `--json` 과 `--html` 을 같이 주면 JSON 을 쓰지 않고 조용히 끝납니다. L-9 를 고칠 때 함께 다룹니다 |
| P3 | M-2 | `build_payload` 의 섹터 수익률 고리가 그룹을 하나씩 돕니다 |
| P3 | M-3 | `market_cap_asof_bulk` 가 대체 가격 표를 늘 통째로 읽습니다(독립 사본이라 swing-it 반영은 소유자가 정합니다) |
| P3 | L-5 | `flow_blocks`·`name_block` 의 `iterrows`·`.loc` |
| P3 | L-6 | `names_count`·`drivers` 가 구간·시장·섹터마다 전 종목을 다시 훑습니다 |
| P3 | L-9 | `viewer.html` 하나를 쓰려고 프로세스를 하나 더 띄웁니다 |

### 화면

`src/sectorflow/tui/` 는 스크린샷 감시 경로라 고치면 그림을 다시 찍습니다(`docs/SCREENSHOTS.md`).

| 우선 | ID | 내용 |
|---|---|---|
| P2 | #120 | `sw-flow`·`sw-ledger` 가 맨 위에서 `import curses` 를 해 Windows 에서 첫 줄에 죽습니다(아래 패키징 참조) |
| P3 | M-4 | `State.names()` 가 캐시 없이 전 종목을 훑습니다 |
| P3 | L-7 | 종목 화면이 매 프레임 전 종목 줄을 그린 뒤 한 화면만 씁니다 |
| P3 | L-12 | 옛 별칭 `FOOTER`·`FOOTER_DRILL` 은 참조가 없습니다 |

### 정리

| 우선 | ID | 내용 |
|---|---|---|
| P3 | L-14 | `read_sector_csv` 는 검사만 씁니다. 운영 경로가 이 함수를 쓰게 할지 정합니다(#122 에서 동작이 같지 않아 남겼습니다) |
| 둡니다 | I-1 | `NAVER_SUPPLY_COLS` 는 참조가 없지만 swing-it 사본과 맞추려고 둡니다 |

## 구조를 넓히는 방향

`ARCHITECTURE.md` 의 지금 구조를 바꾸지 않고 덧대는 순서입니다.

1. **타입 검사를 단계적으로 조입니다.** mypy 를 느슨한 설정으로 들인 뒤(진행 중) 모듈 단위로 strict 로 올리고, 예외 목록은 줄기만
   하게 검사로 묶습니다. 외부 입력을 받는 `src/sectorflow/collect/` 와 화면이 같이 읽는 `src/sectorflow/summary.py` 부터 올립니다.
2. **페이로드 스키마에 판 번호를 붙입니다.** TypedDict 스키마(진행 중) 위에 `payload.json` 의 스키마 판을 싣고, 화면·웹·검증기는
   모르는 판을 만나면 분명한 문구로 멈춥니다. 지난 기준일 폴더와 받은 폴더를 어느 판까지 읽는지, 결측 칸(`null`)을 어디서
   허용하는지를 스키마가 정합니다(#120 에서 원장 화면만 `null` 을 받지 못하는 것이 보였습니다).
3. **설정을 한 모듈에서 읽습니다.** 설정 타입화(진행 중)로 `ARCHITECTURE.md` §4.4 의 환경변수를 한곳에서 읽고 검증합니다.
   셸 쪽 `.env` 우선순위 문제([#127](https://github.com/younghwan91/sector-flow/issues/127))도 이 규칙에 맞춥니다.
4. **수집기의 HTTP 계층을 하나로 묶습니다.** 키움 클라이언트와 증권사 공용 세션(`src/sectorflow/collect/brokers/http.py`)이
   재시도·가리기·호출 상한을 따로 갖고 있습니다. 공용 도우미 하나와 인증 실패 전용 예외를 두면 P1 두 이슈가 같이 닫힙니다.
5. **BYO 증권사를 하나씩 검증합니다.** 한국투자·LS·토스·DB·NH 어댑터는 미검증입니다. 실제 키로 받은 값을
   `sector-flow-collect equiv` 로 키움과 대조하고, 응답 순서와 쪽당 행 수를 확인한 뒤 `verified` 를 올립니다. 실키 호출은 운영
   수집과 같은 키 예산이라 소유자 확인 뒤에 합니다. 조사·현황은 `docs/byo/brokers.md` 에 있습니다.
6. **설치를 한 줄로 만듭니다.** PyPI 게시는 소유자의 게시자 등록을 기다립니다(계획 1.1). 그 뒤 `uvx sector-flow --demo` 를
   README 의 첫 길로 바꿉니다. Windows 는 조건부 `windows-curses` 의존성(소유자 결정)과 `windows-latest` CI 잡, quickstart 의
   PowerShell 판으로 엽니다. 키가 있는 사람에게는 `sector-flow-byo start`·`sector-flow-collect doctor` 를 계획합니다(계획 P2).
7. **로그는 오래 도는 데몬에만 붙입니다.** CLI 의 표준 출력은 크론 로그와 검사가 읽는 계약이라 그대로 두고, 웹 서버의
   시각 찍힌 줄만 `logging` 으로 옮깁니다(`AUDIT_MASTER.md` §3).
