# src/sectorflow/collect/brokers/kiwoom.py

역할 — 키움 어댑터다. 기존 키움 클라이언트(`src/sectorflow/collect/kiwoom.py`)와 파서(`src/sectorflow/collect/fetch.py`)를 그대로 감싸 `Broker` 모양(`brokers.base`)으로 내놓으며, 옮기기 전과 요청이 바이트째 같다(`tests/test_collect_brokers.py` 가 확인한다). 기준 어댑터다 — 11주체 전부, KRX 단독(접미사 없는 코드), Phase 1 에서 kr_quant 와 수급 차가 0 이었다(`docs/byo/phase1-equivalence.md`), 그래서 `verified=True`. 전체 수집(일봉·주식수·업종지수)은 다른 증권사에 없는 길이라 `src/sectorflow/collect/run.py` 가 `KiwoomBroker.api`(`KiwoomRest`)로 직접 부른다.

## 공개 인터페이스

- `SD_PAGE_DAYS = 100` — ka10059 한 쪽의 거래일 수(실측 약 100).
- `DEFAULT_RATE = 0.9` — TR 하나의 기본 속도[req/s].
- `CAPABILITY` — `actors` = `INVESTOR_COLUMNS` 전부, `venue="KRX"`, `verified=True`, 약관 한 줄(본인 이용만·제3자 제공 금지·과부하는 이용 중지 사유).
- `KEY_ENV`·`SECRET_ENV` — `auth` 에서 재수출(`KIWOOM_APP_KEY`·`KIWOOM_APP_SECRET`).
- `sd_pages(days) -> int` — `ceil(days / 100) + 1`(쪽 경계가 휴장일로 밀려도 모자라지 않게 한 쪽 더).
- `class KiwoomBroker(api: KiwoomRest)` — `name="kiwoom"`, `capability`, `list_label="ka10099"`, `flow_label="ka10059"`, `lists_stocks=True`, `api`; 속성 `calls`·`retries`·`reissues`·`total_calls` 는 `api` 의 것을 그대로 보인다.
  - `universe() -> list[dict]` — ka10099 두 시장 → 보통주만, 업종은 키움 업종명, `sector_source="kiwoom"`.
  - `investor_daily(code, start, end, *, days=None, info=None) -> list[dict]` — ka10059, `end` 부터 과거로 `start` 에 닿으면 멈춤.
- `rest(s: Settings, only=None) -> KiwoomRest` — 설정 → 키움 세션(키 로드, 속도, 상한, 운영 창, TR 제한, 알림, 전송).
- `make(s: Settings) -> KiwoomBroker` — `BROKERS["kiwoom"]`.
- 내부: `_calendar_days(start, end)`.

## 데이터 흐름

```
run._client -> rest(Settings, only)
   load_keys(env_file) -> KiwoomRest(key, secret, rate = s.rate 또는 0.9, max_calls, guard, only, notice,
                                      transport = s.transport 를 4인자 POST 로 감싼 것)
run._broker -> KiwoomBroker(rest(...))

universe       : fetch.stock_list(api, "kospi"), (api, "kosdaq") -> is_common_stock 만 -> sector_source="kiwoom"
investor_daily : oldest = start(YYYYMMDD), anchor = end(YYYYMMDD)
                 pages = sd_pages(days 또는 달력일 수)
                 fetch.investor_flow(api, code, anchor, max_pages=pages, oldest, info)
                 fetch.sd_records(code, rows, oldest) -> dict(zip(SD_FIELDS, 튜플))
```

출력 행: `SD_FIELDS` 키의 dict. 주체 열은 순매매 수량(주, `amt_qty_tp=2`), 빈 값은 0(키움 규칙 — `fetch.to_int`), `close` 는 원(절댓값), `flu_rt` 는 키움 표기 그대로, `source="kiwoom"`. `info` 에는 `request_pages` 가 `pages`·`more`·`stopped` 를 채운다.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `_client` 가 `rest(…, only=…)`, `_broker` 가 `KiwoomBroker(...)`; 전체 수집은 `broker.api` 로 `fetch` 함수들을 부른다.
- `src/sectorflow/collect/brokers/__init__.py` — `make`·`CAPABILITY` 를 등록하고, `venue_of` 의 기본값을 `CAPABILITY.venue` 로 둔다.
- 테스트: `tests/test_collect_brokers.py`(요청 바이트 동일성), `tests/test_collect_map_only.py`·`tests/test_collect_daily.py`·`tests/test_collect_backfill.py`(간접).

부르는 것: `fetch.MARKETS`·`stock_list`·`is_common_stock`·`investor_flow`·`sd_records`, `auth.load_keys`, `kiwoom.KiwoomRest`, `base.SD_FIELDS`·`VENUE_KRX`·`Capability`·`Settings`.

## 불변식·단위·경계

- 요청 본문은 옮기기 전과 같다 — 동등성 결과(수급 차 0)를 지키는 조건이다.
- 쪽 수는 거래일 수에서 한 쪽 더. `days` 가 없으면 달력일 수로 잡아 넉넉하다(거래일보다 크다).
- `oldest` 를 `investor_flow` 의 멈춤과 `sd_records` 의 거르기에 같이 쓰므로 `start` 미만의 행은 저장되지 않는다. `end` 보다 늦은 행은 기준일이 `end` 라 오지 않는다.
- 0 과 NULL: 키움 어댑터만 빈 값을 0 으로 둔다(다른 어댑터는 `None`). `Capability.actors` 가 11주체 전부라 어느 칸도 늘 NULL 이지는 않다.

## 오류 처리와 종료 코드

- `KiwoomRest` 의 예외(`KiwoomError`·`TokenConflict`·`ForbiddenTR`·`CallBudgetExceeded`·`BusyWindow`)와 `fetch` 의 `EmptyResponse`·`TruncatedResponse` 를 그대로 전파한다.
- `rest` 에서 키가 없으면 `MissingKeys`(`run.main` 이 한 줄 안내로).
- 종료코드는 정하지 않는다.

## 심층 리뷰

1. [Low] `rest` — `--rate` 를 자르지 않고 넘긴다. 다른 어댑터는 공지 상한(`LIMITS`)이나 기본 속도로 자르고(`kis.make`·`ls.make` 등), CLI 도움말도 "증권사 공지 상한은 넘지 않는다" 고 한다. 키움의 TR 하나 지속 상한은 약 1건/초다(`kiwoom.py` docstring). 시나리오: `--rate 4` 를 주면 같은 TR 을 초당 4건 보내다가 합계 창(초 5건)에 걸리기 전에 TR 상한에 걸려 `return_code 5` 재시도를 되풀이하고, 재시도도 호출로 세어 `--max-calls` 를 낭비한다. 제안: `min(s.rate, 1.0)` 처럼 자르거나 도움말을 키움 예외로 고친다.

2. [Info] `universe` — `sector_source` 를 섹터가 빈 행에도 `kiwoom` 으로 붙인다. 뒤의 `write.resolve_sector` 가 섹터가 비면 출처를 `None` 으로 바꾸므로 저장 결과는 맞다. 읽는 사람에게는 어댑터 쪽에서 비울 때 출처도 비우는 편이 덜 헷갈린다.

3. [Info] `KiwoomBroker` 의 `calls`·`retries`·`reissues` 는 `api` 의 카운터를 그대로 보여 준다. 전체 수집이 `broker.api` 로 직접 부른 호출도 같은 카운터에 쌓이므로 원장의 호출 수가 하나로 모인다 — 의도대로다.

정확성: `sd_pages` 의 한 쪽 여유와 `oldest` 기반 멈춤이 맞물려 잘림을 줄이고, 잘리면 `request_pages` 의 `more` 가 `run.py` 로 전달돼 실패로 센다. 보안: 키는 `load_keys` 에서 받아 `KiwoomRest` 안에만 둔다. 테스트용 전송 감싸개는 `Settings.transport` 가 있을 때만 쓰인다.

## 테스트 커버리지

- `tests/test_collect_brokers.py` — 키움 어댑터를 거친 요청이 옮기기 전과 바이트째 같은지, 능력 값.
- `tests/test_collect_map_only.py`·`tests/test_collect_daily.py`·`tests/test_collect_backfill.py`·`tests/test_collect_universe.py` — `universe`·`investor_daily` 를 가짜 전송으로 거친다.

빈 곳: `--rate` 가 TR 상한을 넘는 경우(1번), `days=None` 의 달력일 쪽 계산을 직접 시험하는지 확인되지 않았다.

## 개선 제안

1. 키움 `--rate` 를 TR 상한으로 자른다(1번).
2. 섹터가 빈 행은 어댑터에서 출처도 비운다(2번).
