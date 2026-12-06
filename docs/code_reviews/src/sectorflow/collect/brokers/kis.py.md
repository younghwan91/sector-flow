# src/sectorflow/collect/brokers/kis.py

역할 — 한국투자증권 KIS Developers 어댑터다. TR `FHPTJ04160001`(종목별 투자자매매동향, 일별)으로 지도 전용 수급을 받는다. **미검증** — 응답 모양은 공개 포털 메타와 공식 예제의 필드 이름표로 손으로 쓴 최소 표본에만 시험했고(`tests/test_collect_kis.py`), 실제 키로 키움과 대조(`sector-flow-collect equiv`)하기 전까지 `verified=False` 다. KRX 단독(`FID_COND_MRKT_DIV_CODE=J`)이라 키움 sqlite 와 섞을 수 있다. 전 종목 목록 REST 가 없어(마스터 파일) 종목 목록은 저장된 `stocks` 를 쓴다 — 키움 `universe` 나 `sectors --csv … --add-missing` 으로 먼저 넣는다. 이 TR 은 모의투자를 지원하지 않아 실전 앱키가 필요하다. 조사는 `docs/byo/brokers.md` §2.2·§4.

## 공개 인터페이스

상수

| 이름 | 값·뜻 |
|---|---|
| `NAME` | `"kis"` |
| `PROD_URL` | `https://openapi.koreainvestment.com:9443` |
| `TOKEN_PATH` | `/oauth2/tokenP` |
| `FLOW_PATH` | `/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily` |
| `FLOW_TR` | `FHPTJ04160001` |
| `ALLOWED` | `{("POST", TOKEN_PATH), ("GET", FLOW_PATH)}` |
| `KEY_ENV`·`SECRET_ENV` | `KIS_APP_KEY`·`KIS_APP_SECRET` |
| `MARKET_DIV` | `"J"`(KRX 단독) |
| `LIMITS` | `((18, 1.0),)` — 블로그가 인용한 포털 공지(원문 미확인) |
| `DEFAULT_RATE` | 5.0 |
| `TOKEN_ERRORS` | `{"EGW00121", "EGW00123"}` — 무효·만료 토큰 |
| `RATE_ERRORS` | `{"EGW00201"}` — 초당 거래건수 초과 |
| `PAGE_ROWS_GUESS` | 30 — 한 응답 행 수 추정(작게 잡아 쪽 상한을 넉넉히) |
| `EXPIRY_MARGIN_S` | 300.0 |
| `FIELDS` | 10주체 → 응답 키(개인 `prsn_ntby_qty` … 기타법인 `etc_corp_ntby_vol`). 국가(`natn`)는 없다 |
| `CAPABILITY` | 10주체, `KRX`, `verified=False`, 약관 한 줄 |
| `LIVE_KEY_WARNING` | 실전 키 필요 안내 |

함수·클래스

- `flow_rows(code, rows, start, end) -> list[dict]` — `output2` 행 → 수급 행(구간 안, 같은 날 두 번이면 처음 것, 최신순). `flu_rt=None`.
- `class KisBroker(app_key, app_secret, http, *, wall=None)` — `name`·`capability`·`list_label="-"`·`flow_label=FLOW_TR`·`lists_stocks=False`; `calls`·`retries`·`reissues`·`total_calls`; `universe()` 는 늘 `NoListing`; `investor_daily(code, start, end, *, days=None, info=None)`.
- `make(s: Settings) -> KisBroker` — 키 로드, 속도(`min(s.rate, 18)` 또는 5), 실전 키 경고, `HttpSession`.
- 내부: `_expiry(data, wall)`(`access_token_token_expired` KST 문자열 또는 `expires_in`), `KisBroker._issue`·`_valid_token`·`_get`.

## 데이터 흐름

```
make -> notice(LIVE_KEY_WARNING) -> HttpSession(kis, ALLOWED, LIMITS, rate, secrets=(key, secret))
investor_daily(code, start, end, days)
  walk_back(fetch, start, end, days, rows_per_page=30)
    fetch(anchor, cont):
      params = {FID_COND_MRKT_DIV_CODE=J, FID_INPUT_ISCD=code, FID_INPUT_DATE_1=anchor, ...}
      _get(params, tr_cont = "N" if cont else "")
        _valid_token: 없거나 만료-300초 -> _issue (POST /oauth2/tokenP JSON, appkey/appsecret)
        send(GET FLOW_PATH, 헤더 authorization/appkey/appsecret/tr_id/tr_cont/custtype=P,
             rate_limited = 429 또는 msg_cd EGW00201)
        401/403 또는 msg_cd EGW00121/23 이고 세션 재발급 0회 -> 토큰 비우고 다시
        status != 200 또는 rt_cd != "0" -> BrokerError
      rows = output2 (dict 면 [dict]) ; 응답 헤더 tr_cont M/F 면 서버 연속조회
  flow_rows(code, rows, start, end)
```

열 대응: `stck_bsop_date`→date, `stck_clpr`→close(절댓값), `acml_vol`→acc_trde_qty, `FIELDS` 의 10주체(순매수 **수량** — 응답에 대금도 있으나 키움과 같게 수량), 국가는 NULL, `flu_rt` 는 단위가 키움과 달라 NULL. 빈 칸은 `opt_int` 로 `None`.

## 호출 관계

- 부르는 곳: `src/sectorflow/collect/brokers/__init__.py`(`BROKERS["kis"]`·`CAPABILITIES["kis"]`), `src/sectorflow/collect/run.py`(`_broker` → `make`, 종목 루프 → `investor_daily`, `listing` → `lists_stocks` 가 거짓이라 `stored_listing`).
- 부르는 것: `auth.load_pair`, `base.walk_back`·`sd_row`·`opt_int`·`iso8`·`NoListing`·`Capability`·`Settings`, `http.HttpSession`·`BrokerError`.
- 테스트: `tests/test_collect_kis.py`.

## 불변식·단위·경계

- KRX 단독 — 키움과 같은 기준이라 `guard_venue` 를 통과하고 `equiv` 로 대조할 수 있다.
- 결측은 NULL: 국가 칸은 늘 NULL, 빈 응답 칸도 NULL. 기타·기타단체 필드는 뜻이 확인되지 않아 국가로 넣지 않는다.
- 재발급은 세션당 1회(토큰 발급이 분당 1회로 알려져 있다). 만료 5분 전 선제 갱신은 재발급으로 세지 않는다.
- 속도: 기본 5건/초, 사용자가 올려도 18건/초를 넘지 않는다.
- 날짜: 응답 `YYYYMMDD` → `YYYY-MM-DD`. 만료 시각 문자열은 KST.

## 오류 처리와 종료 코드

- `NoListing` — `universe()`. `run.cmd_universe` 는 `lists_stocks` 를 먼저 보고 안내 `SystemExit` 를 낸다.
- `BrokerError` — 토큰 발급 실패(`what="token"`), 조회 실패(HTTP·`rt_cd`), 재발급 뒤에도 토큰 오류.
- `ForbiddenPath`·`CallBudgetExceeded`·`BusyWindow` — `HttpSession` 에서.
- `MissingKeys` — `make` 에서 키가 없을 때.
- 종료코드는 `run.py` 가 정한다.

## 심층 리뷰

1. [High] `_issue`·`_get` 과 `run.py` 종목 루프의 결합 — 토큰 발급이 실패하면 `BrokerError` 를 던지고 `_token` 은 `None` 으로 남는다. 이 어댑터는 `lists_stocks=False` 라 백필·증분의 첫 네트워크 호출이 종목 루프 안이다. `run.py` 는 `BrokerError` 를 종목 실패로 적고 다음 종목으로 가며, 다음 종목은 다시 토큰 발급을 시도한다. 시나리오: 키 오타·만료 키·모의투자 키로 전 시장 `backfill --broker kis --map-only` 를 돌리면 초당 5건으로 종목 수만큼(최대 `--max-calls` 3000) `/oauth2/tokenP` 를 두드린다. 모듈 docstring 이 적듯 토큰 발급은 분당 1회로 알려져 있어 계정 쪽 제재 위험이 있고, 결과는 전부 실패다. 재발급 1회를 쓴 뒤의 토큰 오류도 같은 모양으로 종목마다 반복된다. 제안: 토큰 실패와 재발급 뒤 토큰 오류를 인증 실패 전용 예외로 던지고(`http.py` 리뷰 2번), `run.py` 가 그 예외를 `TokenConflict` 처럼 다시 던져 실행을 멈춘다. 첫 종목 전에 토큰을 한 번 받아 보는 사전 점검도 값싸다.

2. [Low] `_get` — 토큰 오류에 토큰을 비우고 곧바로 다시 발급한다. 만료 직후·직전 발급이 1분 안이었다면 발급 제한에 걸려 재발급이 실패한다. 선제 갱신(만료 5분 전)이 있어 자연 만료로 이 길에 들어설 일은 드물다.

3. [Low] `investor_daily` 의 연속조회 — 서버가 `tr_cont` M·F 를 주면 같은 기준일에 요청 머리 `tr_cont: N` 만 바꿔 다시 부른다. KIS 의 다른 조회 TR 은 연속조회에 본문의 연속 키(CTX_AREA 계열)를 함께 요구하는 경우가 있는데, 이 TR 이 그런지 확인되지 않았다(미검증). 같은 쪽이 되돌아오면 `walk_back` 이 "진척 없음" 으로 멈추고 이력 시작 메모만 남는다(`base.py` 리뷰 2번). 실제 키 대조 때 확인할 항목으로 docstring 에 적어 두면 좋다.

4. [Info] 요청마다 머리에 `appkey`·`appsecret` 을 싣는 것은 KIS 프로토콜 요구다. 메시지에는 `HttpSession` 의 `secrets` 로 가려진다. 다만 중간 프록시 로그 같은 곳에 남을 수 있다는 점은 사용자 안내(`docs/byo/brokers.md`)에 적을 만하다.

5. [Info] `flow_rows` 는 같은 날짜가 두 쪽에 걸쳐 오면 처음(최신 쪽) 값을 쓴다 — 연속조회 겹침에 대한 안전한 선택이다.

## 테스트 커버리지

- `tests/test_collect_kis.py` — 능력 값(미검증·KRX·국가 결측), `ForbiddenPath`(주문 경로), 속도 제한 재시도(`EGW00201`), 토큰 재발급(`EGW00121`), 호출 상한, `HttpSession` 간격, `sectors --add-missing` 으로 목록을 넣은 뒤의 수집, 마스킹.

빈 곳: 토큰 발급이 계속 실패할 때의 실행 전체 동작(1번), 연속조회에 본문 키가 필요한 경우(3번).

## 개선 제안

1. 인증 실패를 실행 중단으로 올리고, 루프 전에 토큰을 한 번 받아 본다(1번).
2. 실제 키 대조 때 연속조회 방식과 기타·기타단체 필드의 뜻을 확인해 docstring 과 `FIELDS` 를 고친다(3번).
