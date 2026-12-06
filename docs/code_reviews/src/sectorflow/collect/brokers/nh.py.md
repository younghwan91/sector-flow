# src/sectorflow/collect/brokers/nh.py

역할 — NH투자증권 PLUG 어댑터다. `currentInvestor`(주식현재가 투자자)로 지도 전용 수급을 받는다. **미검증**(`verified=False`)이고 **주체가 셋뿐**(개인 `person`·외국인 `frgn_ntby_qty`·기관계 `gigwan`, 순매수 수량)이며 나머지는 NULL 이다. 이 TR 은 **기준일을 줄 수 없다** — 최신일부터 `array_cnt` 행이 오고, 더 과거는 응답 머리의 `cts`·`cts_flag` 를 다음 요청 머리에 실어 잇는다. 전 종목 목록 REST 가 없어(마스터 파일) 저장된 `stocks` 를 쓴다. NH 문서는 "재발급은 보안 알림 유발" 이라 토큰 캐시를 권하지만, 이 도구는 토큰을 디스크에 두지 않으므로 실행마다 한 번 받고 시작할 때 그 사실을 알린다. 응답 모양은 공개 OpenAPI 문서와 `llms.txt` 로 손으로 쓴 표본에만 시험했다(`tests/test_collect_db_nh.py`). 조사는 `docs/byo/brokers.md` §2.6·§4.

## 공개 인터페이스

상수

| 이름 | 값·뜻 |
|---|---|
| `NAME` | `"nh"` |
| `PROD_URL` | `https://api.nhplug.com:8443` |
| `TOKEN_PATH` | `/oauth2/token`(폼) |
| `FLOW_PATH`·`FLOW_TR` | `/krstock/quote/v1/currentInvestor`·`currentInvestor` |
| `ALLOWED` | 토큰·수급 POST |
| `KEY_ENV`·`SECRET_ENV` | `NH_APP_KEY`·`NH_APP_SECRET` |
| `MARKET` | `"KRX"` |
| `LIMITS`·`DEFAULT_RATE` | `((5, 1.0),)`·4.0 — "초과 시 재시도 대신 간격을 늘리라" |
| `ARRAY_CNT` | 100 |
| `FIELDS` | 3주체 → 응답 키 |
| `CAPABILITY` | 3주체, `KRX`, `verified=False`, 약관 미확인 한 줄 |
| `TOKEN_NOTICE` | 실행마다 토큰 한 번 안내 |

함수·클래스

- `flow_rows(code, rows, start, end) -> list[dict]` — `Output_0` 행(`bsop_date1`·`stck_prpr`·`acml_vol`·3주체) → 수급 행.
- `class NhBroker(app_key, app_secret, http, *, wall=None)` — `list_label="-"`, `flow_label=FLOW_TR`, `lists_stocks=False`; `universe()` 는 늘 `NoListing`; `investor_daily(...)`; 내부 `_issue`·`_post(body, cts)`.
- `make(s: Settings) -> NhBroker` — 키 로드 → `TOKEN_NOTICE` → `HttpSession`(속도 5건/초 이하).

## 데이터 흐름

```
investor_daily(code, start, end, days)
  body = {Input_0: {market_cd: KRX, iem_cd: code, array_cnt: "100"}}
  max_pages = (days 또는 250) // 100 + 3        (기준일을 못 줘 end 뒤 행도 받으므로 한 쪽 더)
  쪽마다 _post(body, cts)
     Output_0 없음: 앞 쪽이 있으면 멈춤, 없으면 BrokerError(rsp_cd, rsp_msg)
     rows += Output_0 (dict 면 [dict])
     nxt = (머리 cts, cts_flag) if cts_flag == Y
     멈춤: 빈 쪽 | 가장 이른 날 <= start | nxt 없음 | cts 가 직전과 같음
     마지막 쪽이면 more = True
  flow_rows(code, rows, start, end)     -- end 뒤 행은 여기서 거른다
_post: 토큰 없거나 만료-300초 -> _issue(폼) ; 머리 authorization (+ cts, cts_flag)
       rate_limited = 429 ; 401 이고 세션 재발급 0회 -> 다시 ; status != 200 -> BrokerError
```

열: `bsop_date1`→date, `stck_prpr`→close(절댓값), `acml_vol`→acc_trde_qty, 3주체 순매수 수량, `flu_rt` NULL.

## 호출 관계

- 부르는 곳: `src/sectorflow/collect/brokers/__init__.py`, `src/sectorflow/collect/run.py`(`lists_stocks` 가 거짓이라 `stored_listing`).
- 부르는 것: `auth.load_pair`, `base.sd_row`·`opt_int`·`iso8`·`NoListing`, `http.HttpSession`·`BrokerError`.
- 테스트: `tests/test_collect_db_nh.py`.

## 불변식·단위·경계

- 3주체만, 나머지 NULL. 잔여로 메우지 않는다.
- 외국인 칸의 정확한 범위(같은 행의 다른 외국인 필드와의 차이)는 미확인이다.
- 기준일이 없으므로 증분(`daily`)에서도 늘 최신일부터 받는다 — 구간 밖 행은 `flow_rows` 가 거른다.
- 토큰은 실행마다 한 번, 디스크에 두지 않는다. 재발급은 401 일 때만(문서), 세션당 1회.
- 연속조회 키는 응답 **머리** 로 온다.

## 오류 처리와 종료 코드

- `NoListing` — `universe()`.
- `BrokerError` — 토큰 실패, HTTP 실패, 첫 쪽에 블록 없음.
- 종료코드는 `run.py` 가 정한다.

## 심층 리뷰

1. [High] 인증 실패의 반복 — 한국투자 어댑터와 같은 구조다(`kis.py` 리뷰 1번). 목록 API 가 없어 첫 네트워크 호출이 `run.py` 의 종목 루프 안이고, 토큰 발급 실패(`BrokerError`)는 종목 실패로 적힌 뒤 다음 종목이 다시 발급을 시도한다. 시나리오: 키 오타나 허용 조건 미충족으로 전 시장을 돌리면 종목 수만큼(최대 `--max-calls`) 토큰 요청이 나간다. NH 문서가 재발급마다 보안 알림을 보낼 수 있다고 하므로, 발급이 일부라도 성공하는 조건(예: 발급은 되지만 조회 권한이 없는 키)에서는 사용자에게 알림이 쏟아질 수 있다. 제안: 인증 실패를 실행 중단으로 올리고(`http.py` 리뷰 2번), 루프 전에 토큰을 한 번 받아 확인한다.

2. [Low] `investor_daily` — 두 번째 이후 쪽에서 `Output_0` 블록이 없으면(데이터 없음이든 실패든) 조용히 멈추고 `more=False` 다. 실패였다면 이력이 짧아진 것이 "이력 시작" 메모로만 남는다. 제안: 앞 쪽이 있어도 `rsp_cd` 가 실패 코드면 `info["more"]=True` 로 잘림을 알린다.

3. [Low] `investor_daily` — 가장 이른 날짜를 `bsop_date1` 문자열의 최솟값으로 잡아, 날짜 없는 행이 하나라도 있으면 빈 문자열이 최소가 되어 `start` 이하로 판정되고 걷기가 멈춘다(`fetch.py` 리뷰 1번과 같은 모양). 제안: 빈 날짜를 건너뛴다.

4. [Info] `max_pages` 를 `need // 100 + 3` 으로 잡는다. 기준일을 못 주므로 `end` 뒤(오늘 쪽) 행까지 받아야 해서 한 쪽 더 둔 것이다. 전 시장 증분에서는 종목마다 최소 한 쪽이 나가므로 호출 수가 키움 증분과 비슷하다.

5. [Info] 토큰을 디스크에 두지 않는 선택은 보안상 옳다. 대가(실행마다 알림 하나 가능)를 `TOKEN_NOTICE` 로 미리 알리는 것도 좋다.

## 테스트 커버리지

- `tests/test_collect_db_nh.py` — `flow_rows`, `cts` 머리로 잇기와 같은 `cts` 에서 멈춤, 토큰 안내 출력, 속도 상한.

빈 곳: 인증 실패 반복(1번), 두 번째 쪽 실패(2번), 날짜 없는 행(3번).

## 개선 제안

1. 인증 실패를 실행 중단으로, 루프 전 토큰 점검(1번).
2. 연속조회 중 실패를 잘림으로 알린다(2번).
3. 빈 날짜를 건너뛴다(3번).
