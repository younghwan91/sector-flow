# src/sectorflow/collect/write.py

역할 — BYO 수집기의 sqlite 기록 층이다. 리포트 코드가 읽는 표는 `storage.SCHEMA`(`src/sectorflow/storage.py`) 그대로 두고, 리포트가 읽지 않는 BYO 원장 표(`collect_runs`·`collect_done`·`dart_fetch`·`shares_provenance`)와 BYO 전용 열(`stocks.sector_source`, `daily_bars_adjusted` 의 open·high·low)만 더한다. 그래서 `storage.connect` 가 경로를 받으면 BYO sqlite 를 kr_quant 와 같은 코드 경로로 읽을 수 있다. 업서트 함수들, 섹터 한 벌 규칙(`resolve_sector`), 실행 원장 기록(`start_run`·`finish_run`·`mark_done`·`done_codes`), 전진 마이그레이션(`PRAGMA user_version`)이 여기 있다. 호출자는 `src/sectorflow/collect/run.py`·`src/sectorflow/collect/shares.py`·`src/sectorflow/collect/dart.py`·`src/sectorflow/collect/equiv.py` 다.

## 공개 인터페이스

상수

- `SCHEMA_VERSION = 4` — BYO 스키마 판. `open_db` 가 `PRAGMA user_version` 을 이 값까지 올린다.
- `CSV_SOURCE = "csv:"` — 사용자 섹터 표 출처의 머리. 이 출처의 섹터는 증권사 목록이 덮지 않는다.
- `BYO_DDL` — 원장 네 표의 `CREATE TABLE IF NOT EXISTS`.

함수

- `open_db(path) -> sqlite3.Connection` — Postgres DSN(`postgres://`·`postgresql://`)이면 `ValueError`. `storage.connect` 로 열고 `BYO_DDL` 실행, 빠진 열 추가(판 1→2 `collect_runs.notes`, 판 3→4 `stocks.sector_source` + 기존 섹터 행을 `kiwoom` 으로 채움, `daily_bars_adjusted` 의 open·high·low), `user_version` 갱신, commit.
- `resolve_sector(old, sector, source) -> (sector, source)` — 저장된 `(섹터, 출처)` 와 들어온 값으로 쓸 값을 정한다(규칙은 아래).
- `stored_sectors(con, codes) -> {code: (sector, sector_source)}` — 500개씩 나눠 묻는다.
- `with_stored_sectors(con, rows) -> list[dict]` — 목록 행의 섹터·출처를 `resolve_sector` 로 고친 사본.
- `upsert_stocks(con, rows) -> int` — `stocks` 업서트(이름·시장·종류는 늘 새 값, 섹터·출처는 `resolve_sector`).
- `import_sectors(con, table, label) -> {"updated": n, "unknown": [코드…]}` — 사용자 섹터 표를 `stocks` 에 있는 종목에만 적용, 출처 `csv:<label>`.
- `upsert_supply_demand(con, rows)`, `upsert_bars(con, rows)`, `upsert_adjusted(con, rows)`, `upsert_raw(con, rows)`, `upsert_index(con, rows)` — 각 표 업서트, 행 수를 돌려준다.
- `replace_events(con, code, rows, lo, hi) -> int` — `corporate_actions` 의 그 종목 `[lo, hi]` 행을 지우고 다시 쓴다(PK 가 없는 표라 멱등을 이렇게 만든다).
- `upsert_shares(con, rows, source) -> int` — `shares_outstanding_history` 와 `shares_provenance` 를 함께 쓴다.
- `start_run(con, kind, asof=None) -> run_id`, `finish_run(con, run_id, *, calls, rows, failed, ok, asof=None, notes=None)`, `mark_done(con, code, asof, run_id)`, `done_codes(con, asof) -> set[str]`.
- 내부: `_upsert`, `_now`(UTC ISO 초 단위), 열 튜플 `_SD_COLS`·`_BAR_COLS`·`_IDX_COLS`.

원장 표

| 표 | 키 | 열 |
|---|---|---|
| `collect_runs` | `run_id` 자동 증가 | `started_at`, `finished_at`, `kind`, `asof`, `calls`(JSON), `rows`(JSON), `failed`(JSON `[[code, tr, 이유]]`), `ok`, `notes`(JSON) |
| `collect_done` | `(code, asof)` | `run_id`, `done_at` |
| `dart_fetch` | `(code, bsns_year, reprt_code)` | `period_end`, `status`, `shares`, `stlm_dt`, `rcept_no`, `fetched_at` |
| `shares_provenance` | `(code, date)` | `source`(`kiwoom`·`seed`·`dart`·`dart_moved`) |

## 데이터 흐름

```
open_db(path)
  DSN 이면 ValueError
  storage.connect(path)            -> storage.SCHEMA 표 생성(init_db)
  executescript(BYO_DDL)
  PRAGMA table_info 로 빠진 열 ALTER  (notes, sector_source(+UPDATE 'kiwoom'), adjusted open/high/low)
  user_version < 4 이면 4 로 ; commit

upsert_stocks(rows)
  with_stored_sectors : stored_sectors(코드들) -> resolve_sector(옛 값, 새 섹터, 새 출처)
  INSERT OR REPLACE stocks(code, name, market, sector, kind, sector_source)

upsert_supply_demand / bars / index : INSERT OR REPLACE (열 튜플 그대로)
upsert_adjusted : 종가 0 인 행 제외, open/high/low/close 를 float 로
upsert_raw      : 종가 0 인 행 제외, (code, date, close)
replace_events  : DELETE code, lo <= date <= hi ; (code, date) 로 중복 제거 ; INSERT
upsert_shares   : shares_outstanding_history + shares_provenance(source)

start_run  : INSERT collect_runs(started_at, kind, asof) ; commit
finish_run : UPDATE … finished_at, calls, rows, failed, ok, asof(COALESCE), notes ; commit
mark_done  : INSERT OR REPLACE collect_done
```

`resolve_sector` 규칙(`docs/byo/brokers.md` §1.3)

1. 저장된 출처가 `csv:` 로 시작하면 저장값을 지킨다 — 사용자가 고른 분류다.
2. 들어온 섹터가 있으면 그것(과 그 출처).
3. 들어온 섹터가 없고 **다른 출처** 가 준 섹터가 저장돼 있으면 그대로 둔다 — 섹터를 안 주는 증권사로 목록을 받아도 지워지지 않는다.
4. 같은 출처가 이제 섹터를 비웠으면 비운다.

커밋 경계: `open_db`·`start_run`·`finish_run` 은 스스로 커밋한다. 업서트·`mark_done`·`replace_events`·`import_sectors` 는 커밋하지 않는다 — 호출자(`run.py`)가 종목 단위로 커밋·롤백한다.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — 거의 모든 함수(`open_db`·`start_run`·`finish_run`·`upsert_*`·`with_stored_sectors`·`import_sectors`·`mark_done`·`done_codes`·`replace_events`·`CSV_SOURCE`).
- `src/sectorflow/collect/shares.py` — `reseed` 가 `upsert_shares(…, "seed")`.
- `src/sectorflow/collect/dart.py` — `apply_history` 가 `upsert_shares(…, "dart" | "dart_moved")`.
- `src/sectorflow/collect/equiv.py` — `slice_kr_quant` 가 `open_db` 로 조각 sqlite 를 만든다.
- 리포트 쪽은 이 파일을 import 하지 않는다. `src/sectorflow/basis.py`·`scripts/sector_flow.py` 는 `stocks.sector_source` 와 `CSV_SOURCE` 규약을 주석으로 가리키고 열을 직접 읽는다.
- 테스트: `tests/test_collect_sectors.py`, `tests/test_collect_backfill.py`, `tests/test_collect_shares.py`, `tests/test_collect_dart.py`, `tests/test_map_capability.py`, `tests/test_collect_broker_equiv.py`, `tests/test_collect_daily.py`, `tests/test_collect_kis.py`, `tests/test_collect_ls.py`, `tests/test_collect_toss.py`, `tests/test_collect_db_nh.py`, `tests/test_collect_equiv.py`.

부르는 것: `sectorflow.storage.connect`·`INVESTOR_COLUMNS`, 표준 `sqlite3`·`json`.

## 불변식·단위·경계

- 표 모양은 `storage.SCHEMA` 와 같다. 이 파일이 더하는 열은 리포트가 없어도 돌아가는 것뿐이다(`sector_source` 는 읽는 쪽이 있으면 쓰고 없으면 NULL).
- `supply_demand` 의 주체 열은 순매매 수량(주), `daily_bars.trade_value` 는 백만원, `shares_outstanding_history` 는 주. 이 파일은 단위를 바꾸지 않는다.
- `daily_bars_adjusted` 는 "한 응답 안은 이음매가 없다" 는 전제로 한 응답의 값만 쓴다(설계 §2.3). 종가 0 행은 쓰지 않는다.
- `corporate_actions` 는 PK 가 없다. 멱등은 `replace_events` 의 범위 삭제로 만든다 — 응답이 덮은 `[lo, hi]` 밖의 옛 이벤트는 남긴다. 짧은 증분 응답이 과거 분할·병합을 지우면 시드·시총 배율이 조용히 틀리기 때문이다.
- `shares_provenance` 는 `shares_outstanding_history` 와 같은 `(code, date)` 키로 짝을 이룬다. 출처가 없는 주식수 행은 `shares.reseed`·`dart.apply_history` 의 기준 후보에서 빠진다.
- `collect_runs.failed`·`notes` 는 JSON 배열이며 메시지는 호출자가 마스킹해 넘긴다.
- 시각: `started_at`·`finished_at`·`done_at` 은 UTC ISO(초 단위). `asof` 는 데이터 기준일(KST 날짜).

## 오류 처리와 종료 코드

- `open_db` — DSN 이면 `ValueError`("kr_quant 는 읽기 전용"). sqlite 오류는 그대로 전파.
- 업서트 — 빈 목록이면 0 을 돌려주고 SQL 을 보내지 않는다. 제약 위반은 `INSERT OR REPLACE` 라 나지 않는다.
- 이 파일은 종료코드를 정하지 않는다. 트랜잭션은 호출자가 롤백한다.

## 심층 리뷰

1. [Low] `import_sectors`·`resolve_sector` — 한 번 `csv:` 출처가 붙은 섹터는 되돌릴 길이 CLI 에 없다. 규칙 1 이 증권사 목록을 막고, `import_sectors` 는 새 표에 없는 종목의 옛 `csv:` 값을 지우지 않는다. 시나리오: 사용자가 표 A 로 섹터를 넣은 뒤 표 B(일부 종목만)로 바꾸면, B 에 없는 종목은 `csv:A` 출처의 옛 섹터를 영영 지닌다. 지도는 출처가 섞였다며 "(분류 체계 섞임)" 을 붙이지만 원인을 찾기 어렵다. 제안: `sectors --replace`(이전 `csv:` 출처를 모두 비운 뒤 적용)나 `--clear` 를 둔다.

2. [Low] `upsert_adjusted` — 종가 0 만 거르고 open·high·low 는 `float()` 로 그대로 넣는다. 키움 응답에서 그 칸이 비면 `fetch.to_int` 가 0 을 주므로 고가·저가 0.0 이 저장될 수 있다. 모듈 주석대로 `verify_report` 의 B 검사가 high·low 를 읽으므로 거짓 경보의 원인이 될 수 있다. 제안: 0 은 NULL 로 넣는다.

3. [Low] `_upsert` 의 `INSERT OR REPLACE` — `supply_demand` 의 `(code, date)` 행을 다른 증권사의 행으로 통째로 바꾼다(`source` 포함). 같은 거래소 기준끼리 섞는 것은 설계상 허용이지만, 주체가 적은 어댑터(DB·NH 는 셋)의 행이 키움의 11주체 행을 덮으면 그 날의 기관 세부·기타법인이 NULL 로 바뀐다. 이 파일만 보면 의도인지 사고인지 알 수 없다. 제안: 출처가 바뀌는 덮어쓰기 개수를 돌려주거나, 호출자가 원장 notes 에 남길 수 있게 한다.

4. [Info] `open_db` — `busy_timeout`·WAL 설정이 없다(`storage.connect` 의 sqlite 기본값: 5초 대기, 롤백 저널). 수집과 리포트(`sector-flow-byo map`)가 같은 파일을 동시에 열면 리포트 읽기가 수집 커밋 사이에 잠금 대기를 겪을 수 있다. 수집기는 종목마다 커밋하므로 대기는 짧다.

5. [Info] `open_db` — `user_version` 이 `SCHEMA_VERSION` 보다 큰 파일(더 새 판 도구가 만든 것)을 열어도 경고하지 않는다. 전진 마이그레이션만 한다는 설계와 맞지만, 옛 판 도구가 새 판 파일에 쓰는 것을 막지 못한다.

6. [Info] `replace_events` 와 `run._collect_prices` 가 같은 `(code, date)` 중복 제거를 두 번 한다. 해는 없고, 이 함수 쪽 하나로 충분하다.

7. [Info] `mark_done` — `INSERT … VALUES (?,?,?,?)` 로 열 순서에 기댄다. 표에 열이 더해지면 깨진다. 열 이름을 적는 편이 안전하다.

SQL 주입 면에서 깨끗하다: 표·열 이름은 모두 모듈 상수이고 값은 자리표시자로 넘긴다(`ALTER TABLE … {col}` 의 `col` 도 상수 튜플이다). 마이그레이션은 멱등이다(`PRAGMA table_info` 로 열이 없을 때만 더한다). `stored_sectors` 는 sqlite 변수 상한을 피하려고 500개씩 나눈다.

## 테스트 커버리지

- `tests/test_collect_sectors.py` — `resolve_sector` 규칙, `import_sectors`(`sectors` 명령), 출처 혼합.
- `tests/test_collect_backfill.py` — `replace_events` 가 범위 밖 옛 이벤트를 지우지 않음.
- `tests/test_collect_shares.py` — `upsert_shares` 와 시드.
- `tests/test_map_capability.py` — 여러 증권사 출처가 섞인 sqlite 를 이 파일로 만들어 지도 능력을 본다.
- 간접: 백필·증분·DART·대조 테스트가 모두 `open_db` 와 원장 함수를 거친다.

빈 곳: 판 1~3 의 옛 파일을 열어 마이그레이션하는 경로를 직접 시험하는지 확인되지 않았다. `upsert_adjusted` 의 0 고가·저가(2번), 출처가 바뀌는 덮어쓰기(3번)도 시험이 없다.

## 개선 제안

1. 사용자 섹터 표를 통째로 바꾸거나 지우는 길을 둔다(1번).
2. `upsert_adjusted` 의 0 을 NULL 로 넣는다(2번).
3. 출처가 바뀌는 수급 덮어쓰기를 집계해 원장에 남긴다(3번).
4. 옛 판 sqlite 를 픽스처로 둔 마이그레이션 테스트를 더한다.
5. `mark_done` 에 열 이름을 적는다(7번).
