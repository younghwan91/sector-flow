# src/sectorflow/collect/brokers/toss.py

역할 — 토스증권 Open API 어댑터다. 투자자별 매매동향(`/api/v1/stocks/{symbol}/investor-trading`)으로 지도 전용 수급을, `/api/v1/stocks/all` 로 전 종목 목록을 받는다. **미검증**(`verified=False`)이고, 다른 어댑터와 결정적으로 다른 점은 **거래소 기준** 이다: 토스의 투자자별 거래량은 KRX·NXT 통합이고 거래소를 고를 수 없어 `venue="KRX+NXT"` 로 등록된다. 그래서 KRX 단독 행이 든 sqlite 에 섞지 않고(`run.guard_venue`·`scripts/sector_flow.py` 가 거부), 지도 표지는 통합 기준을 적으며, `equiv` 대조는 "판정 불가" 다. 외국인은 등록외국인만이고 국가 칸이 없다. 매매동향에 종가가 없어 일봉(`/api/v1/candles`, 원 종가)을 따로 받아 날짜로 붙인다. 토스 섹터는 자체 분류이고 한 종목이 여러 섹터에 들어 "한 종목 한 섹터" 합계와 맞지 않으므로 쓰지 않는다. 조사는 `docs/byo/brokers.md` §2.4·§4.

## 공개 인터페이스

상수

| 이름 | 값·뜻 |
|---|---|
| `NAME` | `"toss"` |
| `PROD_URL` | `https://openapi.tossinvest.com` |
| `TOKEN_PATH`·`FLOW_PATH`·`CANDLE_PATH`·`LIST_PATH` | `/oauth2/token`·`/api/v1/stocks/{symbol}/investor-trading`·`/api/v1/candles`·`/api/v1/stocks/all` |
| `ALLOWED` | 토큰 POST + 세 GET |
| `KEY_ENV`·`SECRET_ENV` | `TOSS_CLIENT_ID`·`TOSS_CLIENT_SECRET` |
| `LIMITS`·`DEFAULT_RATE` | `((10, 1.0),)`·5.0 |
| `FLOW_COUNT`·`CANDLE_COUNT` | 100·200 |
| `PAGE_ROWS_FLOOR` | 20 — 쪽 상한 계산용 보수 추정 |
| `MARKETS` | `{"KOSPI": "거래소", "KOSDAQ": "코스닥"}` |
| `FIELDS` | 10주체 → 기록 경로(개인·외국인·기관, 기관 `breakdown` 의 6세부, 기타법인). 국가 없음 |
| `CAPABILITY` | 10주체, `KRX+NXT`, `verified=False`, 약관 한 줄(통합 기준·등록외국인만 명시) |

함수·클래스

- `net(rec, path) -> int | None` — 기록에서 경로의 `netBuyVolume`. 중간이 null 이면 `None`.
- `flow_rows(code, records, candles, start, end) -> list[dict]` — 기록 + 날짜별 `(원 종가, 거래량)` → 수급 행.
- `class TossBroker(client_id, client_secret, http, *, wall=None)` — `list_label="stocks/all"`, `flow_label="investor-trading"`, `lists_stocks=True`; `universe()`, `investor_daily(...)`, 내부 `_issue`·`_get`·`_candles`.
- `make(s: Settings) -> TossBroker`.

## 데이터 흐름

```
universe: 시장마다 _get(LIST_PATH, market, status=ACTIVE, securityType=STOCK, commonShare=true)
          securityType == STOCK 이고 isCommonShare is True 인 것 -> fetch.is_common_stock -> 섹터 빈 값
          0개면 EmptyResponse
investor_daily(code, start, end, days):
   until = end ; max_pages = ceil((days 또는 400) / 20) + 2
   쪽마다 _get(FLOW_PATH[symbol=code], count=100, until) -> result.records(최신순), result.nextUntil
          멈춤: 기록 없음 | nextUntil 없음 | 가장 이른 날 <= start
          마지막 쪽이면 more = True
          until = nextUntil 앞 10자
   dates = 구간 안 기록 날짜
   candles = _candles(code, dates[0], dates[-1])
        before = end T23:59:59+09:00 부터 _get(CANDLE_PATH, interval=1d, count=200, adjusted=false, before)
        최대 50쪽, nextBefore 로 과거로 ; {날짜: (closePrice, volume)}
   flow_rows(code, records, candles, start, end)
_get: 토큰 없거나 만료-300초 -> _issue(폼 client_id, client_secret)
      authorization 머리 ; rate_limited = 429 ; 401 이고 세션 재발급 0회 -> 다시
      status != 200 또는 result 없음 -> BrokerError(error.code, error.message)
```

열 대응: `date`→date, 일봉 `closePrice`→close(원 종가, 없으면 NULL), 일봉 `volume`→acc_trde_qty, 10주체 `netBuyVolume`(주), `flu_rt` NULL, `source="toss"`. 당일 잠정 기록의 개인·기관 세부·기타법인은 null 로 오며 그대로 NULL 이다.

## 호출 관계

- 부르는 곳: `src/sectorflow/collect/brokers/__init__.py`(등록, `venue_of` 가 `KRX+NXT` 를 돌려주는 유일한 출처), `src/sectorflow/collect/run.py`(`_broker`·`guard_venue`), `src/sectorflow/basis.py`(통합 기준 표지를 주석으로 가리킴), `scripts/sector_flow.py`(거래소 기준 혼합 거부).
- 부르는 것: `fetch.EmptyResponse`·`is_common_stock`, `auth.load_pair`, `base.sd_row`·`opt_int`·`VENUE_KRX_NXT`·`Capability`·`Settings`, `http.HttpSession`·`BrokerError`.
- 테스트: `tests/test_collect_toss.py`.

## 불변식·단위·경계

- 거래소 기준 KRX+NXT — KRX 단독 sqlite 와 섞이지 않는다. 같은 날 숫자가 키움과 다를 수밖에 없다.
- 외국인 = 등록외국인만. 키움 외국인과 기준이 달라 같은 이름의 칸이지만 뜻이 좁다(능력 약관 문구에 적혀 지도에 나온다).
- 종가는 일봉에서 온다(원 종가, `adjusted=false`). 일봉의 거래소 기준은 미확인이다.
- 결측: null 은 NULL. 일봉이 없는 날은 종가 NULL — 그날 금액 복원이 불가하다.
- 섹터는 쓰지 않는다(다중 소속).
- 날짜: 기록 `date`·일봉 `timestamp` 의 앞 10자(`YYYY-MM-DD`).

## 오류 처리와 종료 코드

- `BrokerError` — 토큰·조회 실패, `result` 없는 응답(허용 IP 미등록이면 403).
- `fetch.EmptyResponse` — 목록 0개.
- `HttpSession` 의 예외는 그대로.
- 종료코드는 `run.py` 가 정한다.

## 심층 리뷰

1. [Low] `investor_daily`·`_candles` — 매매동향을 다 받은 뒤 일봉에서 실패하면(`BrokerError`) 그 종목 전체가 실패가 된다. 일봉은 금액 복원용 보조 자료이고 종가 NULL 도 허용되는 설계이므로, 일봉 실패 때 종가 NULL 로 저장하고 notes 에 남기는 편이 데이터를 덜 잃는다. 반대로 지금처럼 실패로 두면 종가 없는 수급이 조용히 쌓이지 않는다는 장점이 있다 — 선택을 docstring 에 적어 두면 좋다.

2. [Low] `_candles` — 50쪽 상한에서 멈춰도 잘림을 알리지 않는다. 한 쪽 200봉이라 1만 일을 넘는 구간에서만 걸리므로 실질 위험은 없다. 상한에 닿으면 `notice` 하나를 남기면 충분하다.

3. [Low] `universe` — `isCommonShare is True` 로 엄격히 비교한다. 응답이 문자열 `"true"` 로 오면 모든 종목이 걸러져 `EmptyResponse` 가 난다. 실패가 크게 드러나는 쪽이라 안전하지만, 미검증 어댑터의 첫 실행 실패 원인이 되기 쉽다. 실제 키 대조 때 확인할 항목이다.

4. [Low] `FLOW_PATH.replace("{symbol}", code)` — 종목코드를 경로에 그대로 넣는다. `HttpSession` 의 `path_allowed` 가 한 마디를 확인하지만 `..` 을 받아들인다(`http.py` 리뷰 3번). 코드는 저장된 `stocks` 에서 오므로 위험은 작다. URL 인코딩(`urllib.parse.quote`)을 거치면 더 안전하다.

5. [Info] `investor_daily` — `nextUntil` 이 지금 `until` 과 같으면(진척 없음) 쪽 상한까지 같은 요청을 되풀이한 뒤 `more=True` 로 잘림을 알린다. 호출을 낭비하지만 결과는 크게 드러난다. 진척 없음을 바로 감지해 멈추고 실패로 알리는 편이 호출을 아낀다.

6. [Info] 등록외국인만·통합 기준·국가 결측이라는 세 가지 차이가 능력(`CAPABILITY`)과 거래소 기준 관문으로 모두 드러나 있다. 데이터 뜻이 다른 어댑터를 같은 표에 넣으면서도 섞이지 않게 한 설계가 일관된다.

## 테스트 커버리지

- `tests/test_collect_toss.py` — 통합 기준 행이 KRX 단독 sqlite 에 들어가지 않음(`guard_venue`), `nextUntil` 로 잇기, 일봉 붙이기, 미검증 능력, `ForbiddenPath`.

빈 곳: 일봉 실패(1번), 문자열 불리언(3번), 진척 없는 `nextUntil`(5번).

## 개선 제안

1. 일봉 실패 때의 처리(실패 또는 종가 NULL)를 정하고 문서화한다(1번).
2. 진척 없는 연속조회를 바로 멈춘다(5번).
3. 경로에 넣는 코드를 인코딩한다(4번).
