# src/sectorflow/collect/brokers/base.py

역할 — 증권사 어댑터의 공통 모양을 정한다: 무엇을 주는가(`Capability`), 무엇으로 만드는가(`Settings`), 무엇을 해야 하는가(`Broker` 프로토콜), 수급 행 한 줄의 모양(`SD_FIELDS`·`sd_row`·`sd_tuple`), 그리고 "한 응답의 행 수를 모르는 증권사" 를 위한 과거 방향 페이지 걷기(`walk_back`). 어댑터는 두 가지만 한다 — 전 종목 목록(`stocks` 행)과 종목 하나의 일별 투자자 순매매(`supply_demand` 행). 증권사가 주지 않는 주체는 `None`(모름)이고 0 이 아니다(`CLAUDE.md` 데이터 함정: 0 은 "0 또는 미보고", NULL 은 모름). 필드 대응 조사는 `docs/byo/brokers.md` §4. 각 어댑터 모듈(`kiwoom`·`kis`·`ls`·`toss`·`db`·`nh`)과 `src/sectorflow/collect/run.py` 가 이 파일을 쓴다.

## 공개 인터페이스

상수·타입

- `VENUE_KRX = "KRX"`, `VENUE_KRX_NXT = "KRX+NXT"`, `VENUES` — 거래소 기준.
- `SD_FIELDS` — `("code","date","close","flu_rt","acc_trde_qty", *INVESTOR_COLUMNS, "source")`. `write.upsert_supply_demand` 의 튜플 순서와 같다.
- `Transport` — `transport(method, url, headers, body, timeout) -> (status, headers, json)`. GET 이면 `body` 가 쿼리.
- `PageFetch` — `fetch(anchor YYYYMMDD, cont) -> (행들, 그 행들의 날짜 YYYYMMDD, 다음 연속조회 상태 또는 None)`.

클래스

- `NoListing(RuntimeError)` — 전 종목 목록 API 가 없다.
- `@dataclass(frozen=True) Capability(actors: frozenset[str], venue: str, verified: bool, terms_note: str)` — 생성 때 모르는 주체·모르는 거래소 기준·비거나 여러 줄인 약관 문구를 `ValueError` 로 막는다. `missing` 속성은 주지 않는 주체(`INVESTOR_COLUMNS` 순서).
- `@dataclass(frozen=True) Settings(env_file=None, rate=None, max_calls=None, guard=None, notice=None, accepted_terms=frozenset(), transport=None)` — CLI 인자에서 온다(`run._settings`).
- `@runtime_checkable class Broker(Protocol)` — 속성 `name`·`capability`·`list_label`·`flow_label`·`lists_stocks`·`calls`·`retries`·`reissues`, `total_calls`, 메서드 `universe() -> list[dict]`, `investor_daily(code, start, end, *, days=None, info=None) -> list[dict]`.

함수

- `sd_row(code, date, *, close, flu_rt, acc_trde_qty, actors, source) -> dict` — `actors` 에 없는 주체 칸은 `None`. 모르는 주체 키는 `ValueError`.
- `sd_tuple(row) -> tuple` — `SD_FIELDS` 순서의 튜플.
- `opt_int(s) -> int | None` — 숫자(문자열 포함, 쉼표·`+` 제거) → int. 빈 값·못 읽는 값·bool 은 `None`(0 으로 채우지 않는다 — 키움 `fetch.to_int` 와 반대).
- `iso8(d) -> str` — `YYYYMMDD` → `YYYY-MM-DD`(검사 없음).
- `day_before(d) -> str` — `YYYYMMDD` 의 앞 달력일.
- `walk_back(fetch, start, end, *, days, rows_per_page, info=None) -> list[dict]` — 일별 행을 `end` 부터 과거로 `start` 까지 잇는다.

## 데이터 흐름

`walk_back`

```
need = days 또는 (end - start 달력일 + 1)
max_pages = ceil(need / rows_per_page) + 2
anchor = end(YYYYMMDD), cont = None, oldest = None
쪽 1..max_pages:
  rows, dts, nxt = fetch(anchor, cont) ; got += rows
  dts = 8자리 숫자만, 정렬
  멈춤: dts 없음 | dts[0] <= start | (oldest 있고 dts[0] >= oldest  -- 더 오래된 날이 안 옴)
  oldest = dts[0]
  마지막 허용 쪽이면 more = True, 멈춤
  nxt 있으면 cont = nxt (서버 연속조회), 없으면 anchor = day_before(oldest) (기준일 옮기기)
info = {pages, more}
```

수급 행은 어댑터가 `sd_row` 로 만들고, `run.collect_flows` 가 `sd_tuple` 로 튜플로 바꿔 `write.upsert_supply_demand` 에 넘긴다. 주체 값의 단위는 순매매 수량(주)이다(어댑터마다 수량 필드를 고른다).

## 호출 관계

부르는 곳

- 어댑터: `src/sectorflow/collect/brokers/kiwoom.py`(`SD_FIELDS`·`VENUE_KRX`·`Capability`·`Settings`), `kis.py`·`ls.py`·`db.py`(`walk_back`·`sd_row`·`opt_int`·`iso8`), `toss.py`(`sd_row`·`opt_int`·`VENUE_KRX_NXT`), `nh.py`(`sd_row`·`opt_int`·`iso8`).
- `src/sectorflow/collect/brokers/__init__.py` — `Broker`·`Capability`·`NoListing`·`Settings` 재수출.
- `src/sectorflow/collect/run.py` — `sd_tuple`, `Settings`, `Broker`.
- 테스트: `tests/test_collect_brokers.py`(`Capability`·`SD_FIELDS`·`sd_row`·`sd_tuple`), 간접으로 `tests/test_collect_kis.py`·`tests/test_collect_ls.py`·`tests/test_collect_db_nh.py`(`walk_back` 의 두 길).

부르는 것: `sectorflow.storage.INVESTOR_COLUMNS`, 표준 `math`·`datetime`·`dataclasses`·`typing`.

## 불변식·단위·경계

- 결측은 `None` 이다. `opt_int` 는 빈 값·못 읽는 값을 0 으로 바꾸지 않는다. 이 규칙이 키움(`fetch.to_int`, 빈 값 0)과 다르다는 점을 docstring 이 명시한다.
- `Capability.actors` 는 `INVESTOR_COLUMNS` 의 부분집합이어야 한다. 밖의 칸은 늘 `None` 이다.
- `walk_back` 의 가정: 응답은 기준일(`anchor`)에서 과거로 최신순이고, 기준일을 옮기면 더 오래된 행이 온다. 날짜는 `YYYYMMDD` 문자열 비교.
- 쪽 상한은 `need / rows_per_page + 2` 이고, 거기서 멈추면 `more=True`(잘림). "더 오래된 날이 안 옴" 은 이력 끝(신규 상장)으로 본다.
- `iso8`·`day_before` 는 입력을 검사하지 않는다 — 호출자(어댑터의 `flow_rows`)가 8자리 숫자만 넘긴다.

## 오류 처리와 종료 코드

- `Capability.__post_init__`·`sd_row` — 잘못된 주체·거래소 기준·약관 문구에 `ValueError`.
- `walk_back` 은 `fetch` 의 예외를 그대로 전파한다.
- `opt_int` 는 예외를 내지 않는 것이 목적이지만, 부동소수 NaN·무한대가 들어오면 `int(s)` 가 `ValueError`·`OverflowError` 를 던진다(심층 리뷰 3번).
- 종료코드 해당 없음.

## 심층 리뷰

1. [Medium] `walk_back` — 페이지가 "최신 → 과거" 순이라고 가정하지만, 결과가 `end` 쪽을 실제로 덮었는지는 확인하지 않는다. LS(`t1702`, `fromdt`=시작·`todt`=기준일)와 DB(`InputDate1`·`InputDate2`, 모듈 docstring 이 "순서 미확인" 이라 적는다)는 시작일을 요청에 같이 싣는다. 서버가 `fromdt` 부터 **오래된 순** 으로 N행만 준다면, 첫 쪽의 가장 이른 날짜가 곧 `start` 이하라 걷기가 즉시 멈추고 최근 날짜들이 통째로 빠진다. `more` 는 거짓이고 `run.collect_flows` 의 첫 날짜도 `start` 와 같으므로 실패도 메모도 남지 않는다. 시나리오: 미검증 어댑터로 120거래일 백필을 하면 오래된 20~30일만 저장되고 지도는 그 기간만 그린다. 제안: 걷기가 끝난 뒤 받은 가장 늦은 날짜가 `end`(또는 `end` 이하 마지막 거래일)에 닿았는지 보고, 못 닿으면 `info["more"]=True`(또는 별도 `info["gap"]`)를 둔다. 오래된 순 응답을 흉내 내는 가짜 `fetch` 로 테스트한다.

2. [Low] `walk_back` — "더 오래된 날이 안 온다"(`dts[0] >= oldest`)를 이력 끝으로만 해석한다. 서버가 옮긴 기준일을 무시하고 같은 쪽을 되돌려 주는 경우도 같은 모양이다. 시나리오: 기준일 파라미터 이름이 틀려 늘 최신 쪽만 오면, 두 번째 쪽에서 멈추고 `run.py` 는 "이력 시작(상장 이후분)" 메모만 적는다 — 데이터가 짧아진 것을 신규 상장으로 오인한다. 제안: 진척 없음은 `info["stalled"]=True` 로 따로 알리고, 호출자가 그 종목이 오래된 상장인지(저장된 이력) 보고 실패로 셀 수 있게 한다.

3. [Low] `opt_int` — `float` 입력을 `int(s)` 로 자르므로 NaN·무한대에서 예외가 나고(파이썬 `json` 은 `NaN` 리터럴을 받아들인다), `"1.9"` 같은 문자열은 1 로 버림된다. 수량 필드라 소수가 올 일은 드물지만, 오면 조용히 깎인다. 제안: `math.isfinite` 로 걸러 `None` 을 주고, 정수가 아닌 값은 `None` 으로 둔다(모름).

4. [Info] `Broker` 프로토콜은 `runtime_checkable` 이지만 `isinstance` 검사는 속성 존재만 본다. 저장소 안에서 `isinstance(…, Broker)` 를 쓰는 곳이 테스트 말고는 없어 실질 효과는 문서 역할이다.

5. [Info] `Settings.accepted_terms` 는 frozenset 이고 `run._settings` 가 LS 만 넣는다. 다른 증권사가 약관 동의를 요구하게 되면 같은 자리를 쓰면 된다 — 확장점이 잘 잡혀 있다.

정확성 면에서 `sd_row` 와 `Capability` 의 검증은 잘못된 주체 이름이 스키마에 닿기 전에 막는다. `day_before` 는 달력일 기준이라 휴장일을 건너뛰지 않지만, 다음 요청이 그 날 이하의 행을 주므로 문제없다.

## 테스트 커버리지

- `tests/test_collect_brokers.py` — `Capability` 검증(모르는 주체·거래소 기준·빈 약관), `SD_FIELDS` 순서, `sd_row`·`sd_tuple` 의 왕복.
- `tests/test_collect_ls.py` — `walk_back` 의 기준일 옮기기 길(`todt` 를 `fromdt` 까지)과 연속조회 머리 길.
- `tests/test_collect_kis.py`·`tests/test_collect_db_nh.py` — 두 길의 쪽 잇기, 쪽 상한.

빈 곳: 오래된 순 응답(1번), 진척 없는 응답(2번), `opt_int` 의 NaN·소수(3번)를 시험하지 않는다.

## 개선 제안

1. `walk_back` 이 `end` 쪽 덮음과 진척 없음을 `info` 로 알리게 한다(1·2번).
2. `opt_int` 를 유한 정수만 받게 한다(3번).
