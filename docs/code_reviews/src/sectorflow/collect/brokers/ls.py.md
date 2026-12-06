# src/sectorflow/collect/brokers/ls.py

역할 — LS증권 OPEN API 어댑터다. TR `t1702`(외인기관종목별동향)로 지도 전용 수급을, `t8436` 으로 전 종목 목록을 받는다. **미검증**(`verified=False`) — 포털 API 메타의 요청·응답 예시와 2차 미러의 필드 목록으로 손으로 쓴 표본에만 시험했다(`tests/test_collect_ls.py`). 이 어댑터만의 특징은 약관 관문이다: LS 이용약관 제9조①이 "3개월간 주문체결 20회 이하" 를 이용 중지·해지 사유로 들어, 수집만 하는 사용자가 문구상 여기에 걸린다. 그래서 `make` 가 시작할 때 조항을 그대로 찍고, `--i-understand-ls-terms` 없이는 요청 전에 멈춘다. KRX 단독(`exchgubun=K`), 11주체 전부 대응. 조사는 `docs/byo/brokers.md` §2.3·§4.

## 공개 인터페이스

상수

| 이름 | 값·뜻 |
|---|---|
| `NAME` | `"ls"` |
| `PROD_URL` | `https://openapi.ls-sec.co.kr:8080` |
| `TOKEN_PATH` | `/oauth2/token`(폼) |
| `FLOW_PATH`·`FLOW_TR` | `/stock/frgr-itt`·`t1702` |
| `LIST_PATH`·`LIST_TR` | `/stock/etc`·`t8436` |
| `ALLOWED` | 위 세 경로의 POST |
| `KEY_ENV`·`SECRET_ENV` | `LS_APP_KEY`·`LS_APP_SECRET` |
| `EXCHANGE` | `"K"`(KRX 단독) |
| `LIMITS`·`DEFAULT_RATE` | `((1, 1.0),)`·1.0 — t1702 개인 초당 1건이 전체 속도 |
| `PAGE_ROWS_GUESS` | 20 |
| `MARKETS` | `{"1": "거래소", "2": "코스닥"}` |
| `FIELDS` | 11주체 → `tjj00NN` 키(사모 0000·금융투자 0001·보험 0002·투신 0003·은행 0004·연기금 0006·기타법인 0007·개인 0008·국가 0011·외국인 0016·기관 0018) |
| `TERMS_CLAUSE`·`TERMS_WARNING`·`TERMS_FLAG` | 약관 원문·경고 문구·`--i-understand-ls-terms` |
| `CAPABILITY` | 11주체, `KRX`, `verified=False`, 약관 한 줄 |

함수·클래스

- `class TermsNotAccepted(SystemExit)` — 약관 경고를 받아들이지 않았다. 요청 없음.
- `flow_rows(code, rows, start, end) -> list[dict]` — `t1702OutBlock1` → 수급 행.
- `list_rows(rows) -> list[dict]` — `t8436OutBlock` → 보통주만(6자리 숫자, 끝자리 0, `etfgubun == "0"`), 섹터 없음.
- `class LsBroker(app_key, app_secret, http, *, wall=None)` — `list_label=LIST_TR`, `flow_label=FLOW_TR`, `lists_stocks=True`; `universe()`, `investor_daily(...)`.
- `make(s: Settings) -> LsBroker` — 경고 출력 → 약관 동의 확인 → 키 로드 → `HttpSession`(속도는 1건/초를 넘지 않게).
- 내부: `LsBroker._issue`, `_post(path, tr, body, cont)`.

## 데이터 흐름

```
make: notice(TERMS_WARNING) -> "ls" 가 accepted_terms 에 없으면 TermsNotAccepted -> load_pair -> HttpSession
universe: gubun 1, 2 마다 _post(LIST_PATH, t8436, {t8436InBlock: {gubun}}) -> list_rows -> 0개면 EmptyResponse
investor_daily: walk_back(fetch, start, end, days, rows_per_page=20)
   fetch(anchor, cont): body t1702InBlock = {shcode, fromdt=start, todt=anchor, volvalgb=1(수량), msmdgb=0(순매수),
                                            gubun=0(일간), exchgubun=K}
                        _post(FLOW_PATH, t1702, body, cont)
                        응답 머리 tr_cont=Y 면 (Y, tr_cont_key) 로 연속조회, 아니면 기준일 옮기기
   flow_rows(code, rows, start, end)
_post: 토큰 없거나 만료-300초 -> _issue(폼: grant_type, appkey, appsecretkey, scope=oob)
       머리 authorization, tr_cd, tr_cont, tr_cont_key ; rate_limited = 429
       401 이고 세션 재발급 0회 -> 토큰 비우고 다시
       status != 200 또는 rsp_cd != "00000" -> BrokerError
```

열 대응: `date`→date, `close`→close(절댓값), `volume`→acc_trde_qty, `FIELDS` 11주체(수량), `flu_rt` NULL. 종금(`tjj0005`, 키움 기타금융)은 11칸에 없다.

## 호출 관계

- 부르는 곳: `src/sectorflow/collect/brokers/__init__.py`, `src/sectorflow/collect/run.py`(`_settings` 가 `--i-understand-ls-terms` 를 `accepted_terms={"ls"}` 로, `_broker` → `make`).
- 부르는 것: `fetch.EmptyResponse`, `auth.load_pair`, `base.walk_back`·`sd_row`·`opt_int`·`iso8`, `http.HttpSession`·`BrokerError`.
- 테스트: `tests/test_collect_ls.py`.

## 불변식·단위·경계

- 약관 동의 없이는 키 로드도 요청도 하지 않는다(경고 출력은 한다).
- KRX 단독, 11주체 — 키움과 같은 범위라 섞어도 지도 주체가 줄지 않는다.
- 섹터는 주지 않는다 — 저장된 섹터를 `write.resolve_sector` 가 지킨다.
- 속도: 초당 1건을 넘지 않는다(`min(s.rate, 1.0)`).
- 성공 판정: HTTP 200 이고 `rsp_cd` 가 `"00000"`(없으면 성공으로 본다).

## 오류 처리와 종료 코드

- `TermsNotAccepted` — `SystemExit` 의 하위 클래스라 `run.main` 에서 메시지와 함께 종료 1.
- `BrokerError`·`fetch.EmptyResponse`·`HttpSession` 의 예외 — 위로 전파.
- 종료코드는 `run.py` 가 정한다.

## 심층 리뷰

1. [Medium] `investor_daily` — 요청 본문에 `fromdt`(=`start`)와 `todt`(=기준일)를 같이 싣고, 결과가 최신순이라는 `walk_back` 의 가정에 기댄다. `t1702` 가 범위 안에서 **오래된 순** 으로 최대 N행을 준다면 첫 쪽의 가장 이른 날이 `start` 라 걷기가 바로 멈추고 최근 날짜가 빠진다. 잘림 표지(`more`)도 서지 않는다(`base.py` 리뷰 1번). 미검증 어댑터라 실제 순서가 확인되지 않았다. 제안: `walk_back` 이 `end` 쪽 덮음을 확인하게 하고, 실제 키 대조 때 응답 순서를 확인해 docstring 에 적는다.

2. [Medium] `_post` — 토큰 재발급이 세션당 1회이고 그 뒤의 401 은 일반 `BrokerError` 다. 전 시장 수집 도중 토큰이 무효가 되면(같은 키 다른 로그인 등) 남은 종목이 모두 하나씩 실패로 쌓인다. 이 어댑터는 목록 API 가 있어 처음의 키 오류는 `universe`(종목 루프 밖)에서 실행을 멈추므로 `kis`·`nh` 보다는 덜하다. 제안: 재발급 뒤 401 은 인증 실패 전용 예외로(`http.py` 리뷰 2번).

3. [Low] `_post` — 성공 판정이 `rsp_cd` 가 없으면 `"00000"` 으로 간주한다. 오류 본문이 다른 키(예: `rsp_msg` 만)로 오면 성공으로 넘어가 빈 행이 되고, 결국 `EmptyResponse("수급 0행")` 으로 원인 메시지가 사라진다. 제안: `rsp_cd` 가 없고 있어야 할 블록(`t1702OutBlock1`)도 없으면 본문을 가려 `BrokerError` 로 낸다.

4. [Low] 토큰 수명 코드(`_issue`·`_post` 의 만료 검사)가 다른 어댑터와 거의 같다 — `http.py` 리뷰 5번의 공통 도우미로 모을 대상이다.

5. [Info] 약관 관문 설계는 깔끔하다: 경고를 먼저 보여 준 뒤 플래그가 없으면 멈추고, 그 전에는 키도 읽지 않는다. 플래그 이름이 상수(`TERMS_FLAG`)로 메시지와 CLI 에 같이 쓰인다.

## 테스트 커버리지

- `tests/test_collect_ls.py` — 약관 관문(플래그 없으면 요청 0건), 기준일 옮기기로 `todt` 를 `fromdt` 까지 걷기, 연속조회 머리 길, 종목 목록(`list_rows` 의 ETF·우선주 제외), 폼 토큰 발급(`is_form`).

빈 곳: 오래된 순 응답(1번), 재발급 뒤 401(2번), `rsp_cd` 없는 오류 본문(3번).

## 개선 제안

1. 응답 순서 가정을 검증하는 장치를 둔다(1번).
2. 인증 실패를 실행 중단으로(2번), 오류 본문 판정을 보강한다(3번).
