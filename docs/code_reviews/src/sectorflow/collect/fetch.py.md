# src/sectorflow/collect/fetch.py

역할 — 키움 TR 을 부르고 응답 행을 `storage.SCHEMA` 의 행 튜플로 바꾸는 얇은 층이다. 동등성 시험(Phase 1, `docs/byo/phase1-equivalence.md`)이 BYO sqlite 를 kr_quant 와 숫자로 대조하므로, 부호·단위·빈 값 처리를 quant-airflow 수집기와 한 글자씩 맞춘다: 빈 숫자는 0, 가격은 절댓값(부호는 등락 방향), `trade_value` 는 키움 단위 그대로(백만원), 상장주식수 `flo_stk` 는 천 주 단위. 아래로는 `src/sectorflow/collect/kiwoom.py` 의 `KiwoomRest` 를, 위로는 `src/sectorflow/collect/run.py`(전체 수집의 일봉·주식수·업종지수)와 `src/sectorflow/collect/brokers/kiwoom.py`(종목 목록·수급)가 이 파일을 쓴다. 다른 증권사 어댑터는 예외 클래스와 `is_common_stock` 만 빌린다.

## 공개 인터페이스

상수

| 이름 | 값 | 뜻 |
|---|---|---|
| `MARKETS` | `{"kospi": "0", "kosdaq": "10"}` | ka10099 시장 구분 |
| `STOCK_LIST_MAX_PAGES` | 20 | ka10099 한 시장의 쪽 상한(실측은 1쪽) |
| `SD_KEY` | `"stk_invsr_orgn"` | ka10059 행 목록 키 |
| `CHART_KEY` | `"stk_dt_pole_chart_qry"` | ka10081 행 목록 키 |
| `INDEX_CHART_KEY` | `"inds_dt_pole_qry"` | ka20006 행 목록 키 |
| `INDEX_LIST_KEY` | `"all_inds_idex"` | ka20003 행 목록 키 |
| `INDEX_SCOPES` | `("001", "101")` | ka20003 범위 — 둘이 업종 코드 전부를 덮는다 |
| `SHARES_UNIT` | 1000 | `flo_stk` 의 단위(천 주) |

예외

- `EmptyResponse(RuntimeError)` — 행이 0개. 성공으로 넘기지 않는다.
- `TruncatedResponse(RuntimeError)` — 서버는 다음 쪽이 있다는데 쪽 상한에서 멈췄다.

함수

- `to_int(s) -> int` — `'+322500'`·`'-1979879'`·`''` → int. 못 읽으면 0.
- `to_float(s) -> float` — 같은 규칙, 못 읽으면 0.0.
- `iso(dt) -> str` — `YYYYMMDD` → `YYYY-MM-DD`. 모양이 아니면 `ValueError`.
- `is_common_stock(row) -> bool` — 시장이 `거래소`·`코스닥` 이고 코드 끝자리가 0.
- `stock_list(api, market, *, max_pages=20) -> list[dict]` — ka10099 한 시장 전 종목(`code`·`name`·`market`·`sector`(업종명 `upName`)·`kind`). 잘리면 `TruncatedResponse`, 0개면 `EmptyResponse`.
- `investor_flow(api, code, anchor, *, max_pages=3, oldest="", info=None) -> list[dict]` — ka10059, `anchor` 부터 과거로. `amt_qty_tp=2`(수량), `trde_tp=0`(순매수), `unit_tp=1`. 가장 오래된 행이 `oldest` 이하이면 멈춘다.
- `sd_records(code, rows, *, oldest="") -> list[tuple]` — `(code, date, close, flu_rt, acc_trde_qty, 11주체…, "kiwoom")`.
- `daily_chart(api, code, anchor, *, adjusted) -> list[dict]` — ka10081 한 쪽(약 600봉). `adjusted` 면 `upd_stkpc_tp=1`.
- `bar_records(code, rows, *, oldest="") -> list[tuple]` — `(code, date, open, high, low, close, volume, trade_value[백만원], "kiwoom")`.
- `event_records(code, rows) -> list[tuple]` — 수정주가 이벤트 행 → `(code, date, upd_stkpc_tp, upd_rt|None)`.
- `listed_shares(api, code) -> int | None` — ka10001 `flo_stk × 1000`. 0 이하면 `None`.
- `industry_list(api) -> list[dict]` — ka20003 두 범위의 업종 `{"code", "name"}`. 0개면 `EmptyResponse`.
- `industry_daily(api, code, anchor) -> list[dict]` — ka20006 한 쪽.
- `index_records(code, name, rows, *, oldest="") -> list[tuple]` — `(code, name, date, open, high, low, close, volume, trade_value)`.
- `shape(obj, depth=0)` — 응답의 모양만(키·행 수·첫 행의 키). 값은 싣지 않는다.

## 데이터 흐름

```
stock_list    : request_pages(ka10099, mrkt_tp) -> list -> {code, name, market(marketName), sector(upName), kind}
investor_flow : request_pages(ka10059, dt=anchor, amt_qty_tp=2 ...) 쪽마다 _stop 검사
                 -> sd_records : dt 없음/oldest 미만 제외, cur_prc 절댓값, flu_rt 실수, 11주체 to_int
daily_chart   : request_pages(ka10081, base_dt=anchor, upd_stkpc_tp=1|0, max_pages=1)
                 -> bar_records   : 가격 절댓값, trde_qty, trde_prica(백만원)
                 -> event_records : upd_stkpc_tp 가 있는 행만, upd_rt 실수 또는 None
listed_shares : request(ka10001) -> flo_stk x 1000 (0 이하 None)
industry_list : request(ka20003, inds_cd=001 / 101) -> {stk_cd: stk_nm}
industry_daily: request_pages(ka20006, base_dt=anchor, max_pages=1) -> index_records
```

응답 필드 → 열 대응

- 수급(ka10059): `dt`→date, `cur_prc`→close(절댓값, 원), `flu_rt`→flu_rt(등락률 ×100 표기 그대로 — `CLAUDE.md` 데이터 함정), `acc_trde_qty`→acc_trde_qty(주), `INVESTOR_COLUMNS` 의 값(키움 응답 키)→열 이름(키). 주체 값은 순매매 **수량**(주)이다.
- 일봉(ka10081): `open_pric`·`high_pric`·`low_pric`·`cur_prc`(절댓값), `trde_qty`(주), `trde_prica`(백만원).
- 업종지수(ka20006): 같은 키 이름, 지수 값은 키움 표기 그대로(정수).
- 기업행동: `upd_stkpc_tp`(문자열 비트 코드), `upd_rt`(%).

출력은 모두 메모리의 dict·튜플이다. 기록은 `write` 가 한다.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/brokers/kiwoom.py` — `MARKETS`·`stock_list`·`is_common_stock`·`investor_flow`·`sd_records`.
- `src/sectorflow/collect/run.py` — `industry_list`·`industry_daily`·`index_records`·`daily_chart`·`bar_records`·`event_records`·`listed_shares`·`iso`·`shape`·`is_common_stock`·`EmptyResponse`·`TruncatedResponse`·키 상수(`cmd_smoke`).
- `src/sectorflow/collect/brokers/ls.py`·`toss.py`·`db.py` — `EmptyResponse`·`TruncatedResponse`·`is_common_stock`.
- 테스트: `tests/test_collect_fetch.py`, `tests/test_collect_universe.py`, 간접으로 백필·증분 테스트들.

부르는 것: `KiwoomRest.request`·`request_pages`(타입만 import), `sectorflow.storage.INVESTOR_COLUMNS`.

## 불변식·단위·경계

- 날짜: 키움은 `YYYYMMDD` 문자열, 이 파일의 출력은 `YYYY-MM-DD`. `oldest` 비교는 `YYYYMMDD` 문자열끼리 한다(호출자가 맞춰 넘긴다).
- 빈 숫자 = 0(quant-airflow 와 같은 규칙). 그래서 키움 수급의 0 은 "0 또는 미보고" 다. 다른 증권사 어댑터는 반대로 `None` 을 쓴다(`brokers.base.opt_int`).
- 가격은 절댓값. 부호는 키움이 등락 방향을 붙여 보내는 표기다.
- 상장주식수는 천 주 단위로 반올림돼 온다(`× SHARES_UNIT`). 0 은 적재하지 않는다 — 0 을 넣으면 시총이 0 으로 고정된다.
- ka10081·ka20006 은 한 쪽만 받는다 — "한 응답 안은 같은 수정 기준" 이라는 성질을 쓰기 위해서다. 대가로 구간 길이가 한 쪽(약 600봉)으로 묶인다.
- `stock_list` 는 거르지 않는다(ETF·우선주 포함). 보통주 걸러내기는 호출자(`KiwoomBroker.universe`)가 `is_common_stock` 으로 한다.

## 오류 처리와 종료 코드

- `EmptyResponse`: `stock_list` 0개, `industry_list` 0개. 호출자(`run.py`)는 다른 곳에서도 같은 클래스로 0행을 알린다.
- `TruncatedResponse`: `stock_list` 가 쪽 상한에서 잘림. 일부만 담긴 목록은 섹터 합계를 조용히 줄이므로 실패로 다룬다.
- `ValueError`: `iso` 에 날짜 모양이 아닌 값. `sd_records`·`bar_records`·`index_records`·`event_records` 에서 그대로 전파되어 그 종목이 실패로 기록된다.
- `KeyError`: `industry_list` 의 행에 `stk_cd`·`stk_nm` 이 없을 때.
- 네트워크·토큰 예외는 `KiwoomRest` 의 것을 그대로 전파한다. 종료코드는 정하지 않는다.

## 심층 리뷰

1. [Low] `investor_flow` 의 `_stop` — `min(str(r.get("dt", "")) for r in page)` 는 `dt` 가 없는 행을 빈 문자열로 넣는다. 빈 문자열은 어떤 `oldest` 보다도 작으므로, 한 쪽에 날짜 없는 행(합계 줄 같은 것)이 하나라도 섞이면 첫 쪽에서 멈춘다. 시나리오: 그런 행이 오면 `info["stopped"]=True`, `more=False` 가 되어 `run.py` 는 잘림이 아니라 "이력 시작" 메모로 적는다 — 이력이 조용히 짧아진다. 지금 응답에 그런 행이 관측되지 않았으므로 위험은 낮다. 제안: `_stop` 에서 빈 `dt` 를 건너뛴다(`sd_records` 가 이미 그렇게 한다).

2. [Low] `daily_chart` 의 한 쪽 제한 — 응답이 요청 하한(`oldest`)에 닿았는지 알리지 않는다. `bar_records` 는 `oldest` 미만을 버릴 뿐이라, 하한이 한 쪽보다 오래되면 앞부분이 빈 채로 성공한다. 백필은 001 일봉으로 `--days` 를 미리 확인하지만(`run.cmd_backfill`), 증분(`run.cmd_daily`)의 전체 재작성은 확인하지 않는다(`run.py` 리뷰 3번). 제안: `daily_chart` 가 가장 이른 `dt` 를 돌려주거나, 호출자가 비교할 수 있게 `info` 를 받는다.

3. [Low] `industry_list` — `r["stk_cd"]`·`r["stk_nm"]` 를 인덱싱해 필드가 빠진 행 하나가 `KeyError` 로 실행 전체(업종 목록 단계)를 멈춘다. 다른 함수들은 `.get` 으로 너그럽게 읽는 것과 결이 다르다. 제안: `.get` 으로 읽고 빈 코드는 건너뛴다.

4. [Info] `to_int`·`to_float` 의 0 폴백 — quant-airflow 와 같게 하려는 의도된 선택이고 문서화돼 있다. 대가는 "못 읽음" 과 "0" 을 가를 수 없다는 것이다. 예: `cur_prc` 가 비어 오면 `supply_demand.close` 가 0 이 되고 그날 금액 복원(수량 × 종가)이 0 이 된다. `write.upsert_adjusted`·`upsert_raw` 는 종가 0 행을 거르지만 수급 표는 거르지 않는다.

5. [Info] `is_common_stock` — 시장명과 끝자리만 본다. ka10099 의 `kind` 열은 저장하지만 거르기에는 쓰지 않는다. quant-airflow 규칙과 같게 하려는 것이므로 바꾸면 동등성이 깨진다. 끝자리 0 인 비보통주가 섞일 가능성은 그쪽과 같은 크기로 남는다.

6. [Info] `listed_shares` — 천 주 단위 반올림이 그대로 들어간다(최대 ±500주). DART 쪽 `SAME_SHARES_LOG` 가 이 반올림을 감안한다.

정확성: 부호·단위·빈 값 처리는 모듈 docstring 의 규칙과 일치한다. `iso` 가 엄격해 날짜가 틀린 응답을 조용히 넘기지 않는 점은 좋다. 보안: `shape` 는 값 없이 키·길이만 내보내므로 `smoke` 출력에 시세·토큰이 실리지 않는다. 성능: 리스트 컴프리헨션 한 번씩이라 문제없다.

## 테스트 커버리지

- `tests/test_collect_fetch.py` — `listed_shares`, `is_common_stock`, `sd_records`, `iso`, `shape`, `index_records`, `event_records`, `bar_records`.
- `tests/test_collect_universe.py` — `stock_list` 의 여러 쪽과 `TruncatedResponse`.
- 간접: `tests/test_collect_backfill.py`·`tests/test_collect_daily.py`·`tests/test_collect_map_only.py` 가 `investor_flow`·`daily_chart`·`industry_daily` 를 가짜 전송으로 거친다.

빈 곳: `_stop` 의 빈 `dt` 경로(1번), `industry_list` 의 필드 누락(3번), `to_float` 의 단독 시험.

## 개선 제안

1. `_stop` 에서 빈 날짜를 건너뛴다(1번).
2. `daily_chart` 결과가 하한에 닿았는지 호출자가 알 수 있게 한다(2번).
3. `industry_list` 를 `.get` 으로 읽는다(3번).
