# src/sectorflow/collect/shares.py

역할 — 키움 키 하나로 과거 시총 가중치를 만들기 위한 상장주식수 **시드** 를 계산한다(설계 §3 대안 B). 키움 ka10001 은 현재 상장주식수만 준다. 이력이 없으면 `storage.market_cap_asof_bulk` 가 과거 날짜에 NaN 을 내고 섹터 수익률 가중치가 비어 그 날 수익률이 0 으로 떨어진다(`scripts/sector_flow.py`). 그래서 현재 주식수(또는 가장 이른 실측 행)에 구간 안의 분할·병합·감자(`storage.SHARE_EVENTS`)를 **거꾸로** 적용해 구간 첫날 행 하나를 만든다. DART 분기 값(`src/sectorflow/collect/dart.py`)이 있으면 시드는 그것이 덮지 못한 앞 구간에만 남는다. 호출자는 `src/sectorflow/collect/run.py`(`_collect_prices`·`cmd_reseed`·`cmd_dart_shares`)다.

## 공개 인터페이스

- `seed_rows(code, current, snapshot_date, seed_date, events) -> list[(code, date, shares)]` — `[(code, seed_date, 시드), (code, snapshot_date, current)]`. 시드일이 스냅숏일 이상이면 현재 행 하나만.
- `reseed(con, codes=None) -> int` — 저장된 실측 행·`corporate_actions`·첫 수급일로 시드 행을 다시 만든다(멱등, 호출 없음). 쓴 시드 행 수를 돌려준다. `codes` 가 없으면 `shares_provenance` 에 비시드 행이 있는 종목 전부.
- 내부: `_share_event(tp, rt) -> bool`(주식수 이벤트인가), `_c_at(events, day) -> float`(누적 로그 계수). `dart.align_to_listing` 이 이 둘을 import 한다.

## 데이터 흐름

식(모듈 docstring 과 같다)

```
C(x)  = sum over events with date <= x and _share_event : -ln(1 + upd_rt/100)
seed  = current x exp( C(seed_date) - C(snapshot_date) )
asof  : shares(t) = shares(s) x exp( C(t) - C(s) )      (market_cap_asof_bulk, 이벤트 s < e <= t)
왕복  : shares(snapshot_date) = seed x exp( C(snap) - C(seed) ) = current
```

`reseed` 의 순서

```
codes = 인자 또는 SELECT DISTINCT code FROM shares_provenance WHERE source <> 'seed'
종목마다:
  옛 seed 행: shares_provenance(source='seed') 의 날짜들 -> 두 표에서 DELETE
  anchor = shares_outstanding_history JOIN shares_provenance, source <> 'seed', 가장 이른 날짜 1행
  first  = min(supply_demand.date)
  둘 중 하나라도 없으면 건너뜀
  events = corporate_actions(date, upd_stkpc_tp, upd_rt)
  seed_rows(code, anchor.shares, anchor.date, first, events) 에서 마지막(anchor) 행을 뺀 앞부분
  write.upsert_shares(seed, "seed")
commit
```

입력 표: `shares_outstanding_history`(주), `shares_provenance`, `supply_demand`(첫 날짜만), `corporate_actions`(`upd_stkpc_tp` 비트 코드 문자열, `upd_rt` %). 출력 표: `shares_outstanding_history`·`shares_provenance` 의 `seed` 행.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `_collect_prices`(종목 하나마다 `reseed(con, [code])`), `cmd_reseed`(전부), `cmd_dart_shares`(finally 에서 DART 반영 뒤).
- `src/sectorflow/collect/dart.py` — `align_to_listing` 이 `_c_at`·`_share_event` 를 빌린다.
- 테스트: `tests/test_collect_shares.py`(직접), `tests/test_collect_backfill.py`·`tests/test_collect_dart.py`(간접).

부르는 것: `sectorflow.storage.SHARE_EVENTS`(8 분할 · 16 병합 · 64 감자 비트), `write.upsert_shares`(함수 안에서 늦게 import — 순환 import 를 피한다), 표준 `math`.

## 불변식·단위·경계

- 이벤트 판정은 `storage.market_cap_asof_bulk` 와 같다: 비트가 `SHARE_EVENTS` 에 걸리고, `upd_rt` 가 NULL·0 이 아니고 −100 보다 크다(`log1p` 정의역).
- 날짜 경계: `_c_at` 은 `date <= day` 를 센다. as-of 조회는 기준 행 날짜 **뒤**(s < e ≤ t)의 이벤트만 다시 센다. 그래서 시드일과 같은 날의 이벤트는 시드 값에 이미 반영된 것으로 둔다 — 두 쪽 정의가 맞물린다.
- 기준(anchor)은 시드가 아닌 행 중 **가장 이른 것** 이다(키움 스냅숏 또는 DART). 시드일에서 가까울수록 그 사이 못 보는 유상증자·소각이 적다.
- 기준이 첫 수급일 이하이면 시드를 쓰지 않는다 — 실측이 덮는 구간을 시드가 가로채지 않는다.
- 시드는 반올림한 정수(주)다.
- 날짜는 `YYYY-MM-DD` 문자열 비교다.
- 못 잡는 것(문서화됨): 유상증자·CB 전환·자사주 소각처럼 수정주가 이벤트가 아닌 주식수 변화. 그 차이가 시총 가중치 오차가 된다.

## 오류 처리와 종료 코드

- `_share_event` 는 비트 코드를 정수로 못 읽으면 거짓을 돌려준다(예외 없음).
- `reseed` 는 SQL 오류를 그대로 전파한다. 기준이나 첫 수급일이 없으면 조용히 건너뛴다.
- 종료코드는 정하지 않는다(`cmd_reseed` 는 늘 0).

## 심층 리뷰

1. [Low] `reseed` — 끝에서 `con.commit()` 을 스스로 한다. `run._collect_prices` 는 종목 하나를 한 트랜잭션으로 묶고 성공 뒤에 `mark_done` 과 함께 커밋하는데, `reseed` 가 그 중간에 커밋해 버린다. 지금은 `reseed` 가 `_collect_prices` 의 마지막 단계라 남는 피해가 없지만, 그 뒤에 단계를 하나 더하면(예: 다른 TR 호출) 그 단계가 실패했을 때 앞 단계의 행이 `collect_done` 없이 이미 커밋된 상태가 된다. 제안: `reseed(con, codes, commit=True)` 처럼 커밋을 인자로 빼고, `_collect_prices` 에서는 커밋하지 않게 한다.

2. [Low] `reseed` — 기준 행을 `shares_provenance` 와 조인해 찾으므로 출처 기록이 없는 주식수 행(예: `equiv slice` 로 kr_quant 에서 옮긴 행, 판 이전의 손 입력)은 기준이 되지 못한다. 그런 sqlite 에서 `reseed` 는 아무 것도 하지 않고 0 을 돌려준다. BYO 수집기만 쓰는 경우는 늘 출처가 있으므로 실사용 피해는 작다. 제안: 출처가 없는 행은 `kiwoom` 과 같은 실측으로 보거나, 건너뛴 종목 수를 돌려준다.

3. [Info] `seed_rows` — 기준 이후·시드일 이전의 주식수 변화 중 수정주가 이벤트가 아닌 것(유상증자 등)은 시드 값에 그대로 섞여 들어간다. 문서화된 한계이며, `docs/byo/phase1-equivalence.md` 가 그 크기를 적고 대안으로 DART(`dart.py`)를 둔다.

4. [Info] `reseed` 는 종목마다 SELECT 를 네 번 한다. 수천 종목에서도 sqlite 로컬 조회라 실행 시간은 작다.

정확성: 왕복 항등(시드 → as-of → 스냅숏일 = 현재 주식수)이 `market_cap_asof_bulk` 의 이벤트 구간(s < e ≤ t)과 `_c_at` 의 `<=` 로 정확히 맞물린다. 멱등성: 옛 시드 행을 지운 뒤 다시 쓰므로 여러 번 돌려도 같다. `shares_provenance` 의 PK 가 `(code, date)` 라 같은 날짜에 실측 행이 들어오면 출처가 실측으로 바뀌고, 다음 `reseed` 는 그 행을 지우지 않는다.

## 테스트 커버리지

- `tests/test_collect_shares.py` — `seed_rows` 의 왕복 항등, `_share_event` 판정, `upsert_shares` 와의 짝.
- `tests/test_collect_backfill.py` — `reseed` 서브커맨드와 백필 중 시드.
- `tests/test_collect_dart.py` — DART 행이 있을 때 시드가 앞 구간에만 남는지.

빈 곳: `_collect_prices` 안에서의 중간 커밋(1번), 출처 없는 주식수 행(2번)은 시험되지 않는다.

## 개선 제안

1. `reseed` 의 커밋을 호출자에게 맡긴다(1번).
2. 기준을 못 찾아 건너뛴 종목 수를 돌려준다(2번).
