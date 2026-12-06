# src/sectorflow/collect/brokers/db.py

역할 — DB증권 OPEN API 어댑터다. `DAYSTOCKTJJ`(일별종목별투자자조회)로 지도 전용 수급을, `JCODES` 로 종목 목록을 받는다. **미검증**(`verified=False`)이고 **주체가 셋뿐** 이다: 개인·외국인(등록외국인)·기관계의 매수·매도 수량에서 순매수 = 매수 − 매도를 만든다. 기관 세부·기타법인·국가는 NULL 이며, 기타법인을 잔여(−(개인+외국인+기관))로 메우지 않는다 — 잔여에는 미등록외국인·국가·기타법인이 섞여 네 주체 합 ≈ 0 가정이 깨진다(`docs/byo/brokers.md` §4). KRX 단독(`InputCondMrktDivCode=J`). 응답 모양은 포털 메타와 공식 샘플 저장소의 필드 이름표로 손으로 쓴 표본에만 시험했다(`tests/test_collect_db_nh.py`).

## 공개 인터페이스

상수

| 이름 | 값·뜻 |
|---|---|
| `NAME` | `"db"` |
| `PROD_URL` | `https://openapi.dbsec.co.kr:8443` |
| `TOKEN_PATH` | `/oauth2/token`(폼) |
| `FLOW_PATH`·`FLOW_TR` | `/api/v1/quote/kr-stock/inquiry/daily-investor`·`DAYSTOCKTJJ` |
| `LIST_PATH`·`LIST_TR` | `/api/v1/quote/kr-stock/inquiry/stock-ticker`·`JCODES` |
| `ALLOWED` | 세 경로의 POST |
| `KEY_ENV`·`SECRET_ENV` | `DB_APP_KEY`·`DB_APP_SECRET` |
| `MARKET_DIV` | `"J"` |
| `LIMITS`·`DEFAULT_RATE` | `((2, 1.0),)`·2.0 |
| `PAGE_ROWS_GUESS` | 20 |
| `MARKETS` | `{"4": "거래소", "1": "코스닥"}` |
| `FIELDS` | 개인(`PrsnShnuVol`,`PrsnSelnVol`)·외국인(`FrgnRegShnuVol`,`FrgnRegSelnVol`)·기관(`OrgnShnuVol`,`OrgnSelnVol`) |
| `CAPABILITY` | 3주체, `KRX`, `verified=False`, 약관 미확인 한 줄 |

함수·클래스

- `flow_rows(code, rows, start, end) -> list[dict]` — `Out` 행 → 수급 행. 매수·매도 중 하나라도 비면 그 주체는 NULL.
- `class DbBroker(app_key, app_secret, http, *, wall=None)` — `list_label=LIST_TR`, `flow_label=FLOW_TR`, `lists_stocks=True`; `universe()`, `investor_daily(...)`; 내부 `_issue`·`_post(path, tr, body, cont)`·정적 `_more(rh)`.
- `make(s: Settings) -> DbBroker` — 속도는 2건/초를 넘지 않게.
- 내부: `_net(r, keys)`.

## 데이터 흐름

```
universe: 최대 20쪽 _post(LIST_PATH, JCODES, {In: {InputCondMrktDivCode: J}}, cont)
          머리 cont_yn=Y 면 cont_key 로 다음 쪽 ; 20쪽을 다 쓰면 TruncatedResponse
          Iscd 6자리 숫자, MrktClsCode 4/1, is_common_stock -> 섹터 빈 값 ; 0개면 EmptyResponse
investor_daily: walk_back(page, start, end, days, rows_per_page=20)
   page(anchor, cont): body In = {J, InputIscd1=code, InputDate1=start, InputDate2=anchor}
                       _post(FLOW_PATH, DAYSTOCKTJJ, body, cont) ; Out(dict 면 [dict]) ; _more(rh)
   flow_rows: Date -> date, Prpr -> close(절댓값), AcmlVol -> acc_trde_qty, 3주체 = 매수 - 매도
_post: 토큰 없거나 만료-300초 -> _issue ; 머리 authorization, cont_yn, cont_key ; rate_limited = 429
       401 이고 세션 재발급 0회 -> 다시 ; status != 200 -> BrokerError
```

주체 값은 수량(주)이다. `flu_rt` 는 NULL.

## 호출 관계

- 부르는 곳: `src/sectorflow/collect/brokers/__init__.py`, `src/sectorflow/collect/run.py`.
- 부르는 것: `fetch.EmptyResponse`·`TruncatedResponse`·`is_common_stock`, `auth.load_pair`, `base.walk_back`·`sd_row`·`opt_int`·`iso8`, `http.HttpSession`·`BrokerError`.
- 테스트: `tests/test_collect_db_nh.py`.

## 불변식·단위·경계

- 3주체만, 나머지 8칸은 늘 NULL — 0 이 아니다. 잔여로 메우지 않는다.
- 외국인은 등록외국인 매수·매도라 키움 외국인(등록+미등록)과 범위가 다를 수 있다.
- KRX 단독 — 키움 sqlite 와 섞일 수 있다. 섞이면 지도는 공통 주체(셋)로 줄여 그린다.
- 순매수는 매수·매도가 둘 다 있을 때만 계산한다.
- 요청 본문의 두 날짜(`InputDate1`·`InputDate2`)는 시작·끝으로 읽었고 순서는 미확인이다.

## 오류 처리와 종료 코드

- `BrokerError` — 토큰·HTTP 실패.
- `fetch.TruncatedResponse`·`EmptyResponse` — 목록.
- 종료코드는 `run.py` 가 정한다.

## 심층 리뷰

1. [Medium] `_post` — HTTP 상태만 보고 본문의 결과 코드(`rsp_cd`)는 보지 않는다(LS 어댑터는 본다). DB증권이 업무 오류(잘못된 종목·파라미터, 본문으로 오는 토큰 만료)를 HTTP 200 과 오류 코드로 준다면, 빈 `Out` 이 정상 응답처럼 지나가 `walk_back` 이 "빈 쪽" 으로 멈추고 `run.collect_flows` 가 `EmptyResponse("db 수급 0행")` 를 낸다. 원래 오류 메시지는 사라지고, 본문으로 오는 토큰 만료는 재발급으로 이어지지 않는다. 시나리오: 토큰이 본문 코드로 만료를 알리는 판이면 그 시점부터 모든 종목이 "0행" 실패가 된다. 제안: `rsp_cd`(또는 해당 필드)가 성공 코드가 아니면 `BrokerError` 를 내고, 토큰 오류 코드면 재발급 길로 보낸다.

2. [Medium] `investor_daily` — 본문에 `InputDate1=start` 를 같이 싣고 `walk_back` 의 최신순 가정에 기댄다. 날짜 순서가 미확인이라고 모듈이 스스로 적는다. 오래된 순 응답이면 최근 날짜가 조용히 빠진다(`base.py` 리뷰 1번). 제안: `end` 쪽 덮음 확인을 `walk_back` 에 넣고, 실제 키 대조 때 순서를 확인한다.

3. [Low] `universe` — `JCODES` 를 시장 구분 없이 한 번에 받고 `MrktClsCode` 로 거른다. 20쪽 안에 끝나지 않으면 잘림으로 실패한다 — 안전한 쪽이다. 쪽당 행 수가 작으면 20쪽이 모자랄 수 있으므로 실제 키 확인 때 상한을 조정할 항목이다.

4. [Low] 토큰 수명 코드가 다른 어댑터와 같다 — `http.py` 리뷰 5번의 공통 도우미 대상. 재발급 뒤 401 이 일반 `BrokerError` 라는 점도 같다(`http.py` 리뷰 2번).

5. [Info] 주체 셋만 주는 어댑터가 키움 sqlite 와 섞이면 지도 전체가 공통 주체로 줄어든다. 설계상 허용이지만 사용자가 의도치 않게 섞을 수 있어, `run.py` 에서 섞이는 첫 실행에 알리는 것이 좋다(`run.py` 리뷰 11번).

정확성: 잔여로 메우지 않는 결정과 매수·매도 중 하나라도 비면 NULL 로 두는 처리는 `CLAUDE.md` 의 결측 원칙과 맞는다.

## 테스트 커버리지

- `tests/test_collect_db_nh.py` — `flow_rows`(순매수 계산·NULL), 두 방향 쪽 잇기(연속조회·기준일 옮기기), 능력 값.

빈 곳: HTTP 200 오류 본문(1번), 오래된 순 응답(2번), 목록 20쪽 잘림(3번).

## 개선 제안

1. 본문 결과 코드를 확인한다(1번).
2. 응답 순서 가정을 검증한다(2번).
3. 토큰·인증 실패 처리를 공통 도우미로 모은다(4번).
