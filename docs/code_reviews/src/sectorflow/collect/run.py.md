# src/sectorflow/collect/run.py

역할 — BYO(자기 키) 수집기의 CLI 진입점이다. 콘솔 스크립트 `sector-flow-collect`(pyproject 의 `sectorflow.collect.run:main`)가 이 파일의 `main` 을 부른다. 사용자 본인의 증권사 키로 리포트가 읽는 sqlite(`storage.SCHEMA` 와 같은 표)를 채우며, 서브커맨드 `smoke`·`universe`·`backfill`·`daily`·`sectors`·`equiv`·`reseed`·`dart-shares` 를 둔다. 실제 네트워크 호출은 키움 클라이언트(`src/sectorflow/collect/kiwoom.py`)와 증권사 어댑터(`src/sectorflow/collect/brokers/__init__.py`)가, 파싱은 `src/sectorflow/collect/fetch.py` 가, sqlite 기록은 `src/sectorflow/collect/write.py` 가 맡고, 이 파일은 그것들을 순서대로 엮고 실행 원장(`collect_runs`·`collect_done`)과 종료코드를 정한다. 운영 일일 배치(quant-airflow → kr_quant → `scripts/daily_report.sh`)와는 별개이고, 크론이나 워크플로가 이 CLI 를 부르지 않는다(`deploy/crontab.simnode` 에 없다). 사용 순서는 `docs/byo/quickstart.md`, 증권사 조사는 `docs/byo/brokers.md` 에 있다.

## 공개 인터페이스

상수

| 이름 | 값 | 뜻 |
|---|---|---|
| `KST` | UTC+9 | 날짜·시각 판정의 기준 시간대 |
| `BUSY_ENV` | `"SECTORFLOW_BUSY_FILE"` | `--busy-file` 기본값을 읽는 환경변수 이름 |
| `EXIT_BUSY` | `75` | 운영 창에 걸려 멈췄다 — 다시 돌리면 이어 받는다(`daily_report.sh` 의 "수집 미완" 과 같은 값) |
| `MAX_FAIL_RATE` | `0.20` | 종목 실패 비율이 이를 넘으면 실행 실패(`ok=False`) |
| `map_only_trs` | `("ka10099", "ka10059")` | 지도 전용 수집이 부를 수 있는 키움 TR(종목 목록·수급) |
| `BACKFILL_DAYS` | `300` | 전체 수집 `--days` 기본값(거래일) |
| `MAP_ONLY_DAYS` | `120` | 지도 전용 `--days` 기본값(거래일) |
| `DAY_DONE_HOUR_KST` | `20` | 그날 수급·통합 종가가 다 찬 시각(애프터마켓 종료) |
| `SECTOR_CSV_HEADERS` | dict | 섹터 표 CSV 머리 → 열 이름(영문 `code,sector,name,market` 또는 KRX 내려받기 한글 머리) |
| `CSV_MARKETS` | dict | CSV 시장 구분 → `stocks.market`(`거래소`·`코스닥`). 코넥스 등은 매핑 없음 |

함수(공개)

- `krx_calendar()` — `scripts/krx_calendar.py`(설치본은 wheel 안 `_scripts` 사본, `sectorflow.report_cli.script_path`)를 모듈로 읽어 돌려준다. `functools.lru_cache(maxsize=1)` 로 한 번만 읽는다.
- `target_day(now: datetime) -> str` — 증분의 끝날(YYYY-MM-DD). `now` 이하 마지막 거래일이되, 오늘이 거래일이라도 20시(KST) 전이면 앞 거래일이다. 오늘의 해가 달력에 없으면 `SystemExit`.
- `window_start(end: str, days: int) -> str` — `end` 에서 끝나는 `days` 거래일 창의 첫날. 달력 밖 해의 평일은 거래일로 센다.
- `stored_listing(con, name: str) -> list[dict]` — 전 종목 목록 API 가 없는 증권사용 목록(저장된 `stocks`). 비었으면 갈 길을 적은 `SystemExit`.
- `listing(broker, con) -> list[dict]` — 증권사 목록(없으면 `stored_listing`)에 저장된 섹터 한 벌을 덮어 돌려준다(`write.with_stored_sectors`).
- `guard_venue(con, broker) -> None` — sqlite 의 수급 `source` 중 거래소 기준(`venue_of`)이 이 증권사와 다른 것이 있으면 연결을 닫고 `SystemExit`.
- `collect_flows(broker, con, code, start, end, *, days) -> (행 수, 첫 날짜, 쪽 정보)` — 종목 하나의 수급을 받아 `supply_demand` 에 업서트한다. 0행이면 `fetch.EmptyResponse`.
- `read_stock_csv(path) -> list[dict]` — 섹터 표 CSV → `[{"code","sector","name","market"}]`. 숫자 코드는 앞 0 을 채운다. 코드·섹터가 빈 줄은 뺀다. 머리에 code·sector 가 없으면 `SystemExit`.
- `read_sector_csv(path) -> dict[str, str]` — `{6자리 코드: 섹터}`.
- `csv_listing(rows) -> list[dict]` — CSV 행 중 `stocks` 에 새로 넣을 수 있는 보통주(이름·시장 있음, 6자리 숫자 코드, 끝자리 0).
- `cmd_universe(args) -> int`, `cmd_smoke(args) -> int`, `cmd_backfill(args) -> int`, `cmd_daily(args) -> int`, `cmd_sectors(args) -> int`, `cmd_equiv(args) -> int`, `cmd_reseed(args) -> int`, `cmd_dart_shares(args) -> int` — 서브커맨드 본체.
- `main(argv: list[str] | None = None) -> int` — argparse 진입점.

내부 함수: `_settings`(CLI 인자 → `brokers.Settings`), `_client`(키움 세션, 운영 창 경고 출력), `_broker`(`--broker` 어댑터 생성), `_now_kst`, `_gap_days`(구간 거래일 수), `_require_map_only`, `_collect_prices`(일봉·기업행동·주식수), `_collect_indexes`(업종지수), `_today`, `_read_text`(UTF-8 BOM → CP949 폴백), `_broker_arg`(`--broker`·`--i-understand-ls-terms` 를 붙인다).

CLI 옵션 전체

전역(서브커맨드 앞):

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--env-file` | 환경변수 `SECTORFLOW_ENV_FILE` | 키가 든 .env(환경변수가 먼저) |
| `--rate` | 없음(어댑터 기본) | 요청 속도[req/s] |
| `--max-calls` | 3000 | 이 실행의 총 호출 상한 |
| `--busy-file` | 환경변수 `SECTORFLOW_BUSY_FILE` | 같은 앱키를 쓰는 다른 프로그램의 운영 창 TOML |

서브커맨드:

- `smoke --code CODE` — TR 6개를 한 번씩 불러 응답 모양만 찍는다(`--code` 기본값은 실제 종목코드 하나).
- `universe --db PATH [--broker NAME] [--i-understand-ls-terms]` — 코스피·코스닥 전 종목 → `stocks`.
- `backfill --db PATH [--broker] [--i-understand-ls-terms] [--days N] [--map-only] [--sectors "A,B"] [--codes "c1,c2"] [--limit N] [--no-raw] [--resume]`.
- `daily --db PATH [--broker] [--i-understand-ls-terms] [--map-only] [--no-raw]`.
- `sectors --db PATH --csv FILE [--label NAME] [--add-missing]` — 증권사 호출 없음.
- `equiv --broker NAME(키움 제외, 필수) --db PATH --against PATH [--sectors "A,B"]` — 호출 없음.
- `reseed --db PATH` — 호출 없음.
- `dart-shares --db PATH [--codes] [--since] [--until] [--dart-rate 1.0] [--dart-max-calls 1000]`.

`--broker` 선택지는 `BROKERS` 의 키 순서(`kiwoom`·`kis`·`ls`·`toss`·`db`·`nh`), 기본 `kiwoom` 이다.

## 데이터 흐름

입력

- 환경변수·파일: `KIWOOM_APP_KEY`·`KIWOOM_APP_SECRET`(또는 어댑터별 `KIS_APP_KEY`·`LS_APP_KEY`·`TOSS_CLIENT_ID`·`DB_APP_KEY`·`NH_APP_KEY` 와 짝 시크릿), `DART_API_KEY`, `SECTORFLOW_ENV_FILE`, `SECTORFLOW_BUSY_FILE`. 값은 `auth` 가 읽고 이 파일은 찍지 않는다.
- 운영 창 TOML(`busy.load`), KRX 휴장 달력(`scripts/krx_calendar.py`).
- 증권사 HTTP: 키움 TR 6개(ka10099·ka10059·ka10081·ka10001·ka20003·ka20006), 다른 어댑터는 각자 허용 경로, DART 는 `opendart.fss.or.kr` 의 두 경로.
- sqlite: 이미 있는 `stocks`·`supply_demand`·`daily_bars`·`collect_done` 등(증분 판단).
- 섹터 표 CSV(UTF-8 BOM 또는 CP949).

처리 — `backfill`

```
main -> cmd_backfill
  _require_map_only (키움 밖은 --map-only 필수)
  _broker(only=map_only_trs | None) -> KiwoomBroker(_client) | BROKERS[name](Settings)
  write.open_db -> guard_venue -> write.start_run("backfill" | "backfill-map")
  [1] 기간
      map-only : asof = target_day(now) ; oldest = window_start(asof, days)
      full     : fetch.industry_list ; cal_rows = fetch.industry_daily("001", anchor=오늘)
                 oldest = cal[-days] ; asof = cal[-1]
  [2] listing(broker, con) -> --sectors/--codes 조각 -> --limit -> upsert_stocks -> commit
  [3] full 만 : _collect_indexes(001, 101, 고른 섹터와 같은 이름의 업종) -> commit
  [4] 종목마다 (done 은 --resume 일 때 건너뜀)
        collect_flows -> broker.investor_daily -> sd_tuple -> upsert_supply_demand
        첫 날짜 > oldest 이면  info.more ? failed(잘림) : notes(이력 시작)
        full 만 : _collect_prices (ka10081 수정/무수정, 기업행동, ka10001, reseed)
        mark_done(code, asof) -> commit
        실패: rollback ; CallBudgetExceeded/TokenConflict/BusyWindow 는 다시 던짐, 나머지는 failed 에 적고 계속
  [5] ok = (ka20006 을 뺀 실패 수) <= 0.20 x 종목 수
  finally: finish_run(calls, rows, failed, ok, asof, notes) -> close -> stdout JSON
  종료: 운영 창 75 / ok 0 / 아니면 1
```

처리 — `daily`

```
cmd_daily
  end = target_day(now)
  last_by_code = supply_demand 의 종목별 max(date)   (없으면 SystemExit)
  done = collect_done[end] ; stale = {code: last < end, done 아님}
  stale 비면 "이미 최신" 출력, 0 (증권사 호출 없음)
  _broker -> guard_venue -> start_run("daily" | "daily-map", end)
  listed = listing(...) ; 목록에 없는 stale 종목은 notes + mark_done
  new = 목록에 있고 수급이 없고 섹터가 보유 섹터인 종목
  targets = stale ∩ listed + new -> upsert_stocks
  full 만 : _collect_indexes(oldest = 전체 최신일)
  종목마다: since = 자기 마지막 저장일 (신규는 전체 최신일)
            collect_flows(since, end, days = _gap_days + 1)
            full 만 : _collect_prices(oldest = daily_bars 의 그 종목 최소일)
            mark_done -> commit
  ok, finally, 종료코드는 backfill 과 같다
```

처리 — 나머지

- `universe`: `_broker` → `lists_stocks` 가 거짓이면 즉시 `SystemExit` → `write.with_stored_sectors(broker.universe())` → `upsert_stocks` → commit. 시장별 개수와 업종 수를 찍고 업종 없는 종목은 notes 에 적는다.
- `smoke`: `_client` 로 TR 6개를 한 번씩 → `fetch.shape` 로 키·행 수만 + `dt_range`·`upd_stkpc_tp_values` → stdout JSON. 한 TR 이 실패하면 그 칸에 마스킹한 오류를 적고 계속한다.
- `sectors`: `read_stock_csv` → (`--add-missing` 이면 `csv_listing` 중 없는 코드를 `upsert_stocks`) → `write.import_sectors(..., label)` → commit → JSON. 바꾼 종목이 0 이면 1.
- `equiv`: 두 sqlite 존재 확인 → `equiv.broker_equiv` → `BROKER_EQUIV_KEYS` 만 JSON 으로. 실데이터 숫자는 싣지 않는다.
- `reseed`: `shares.reseed(con)` → 행 수 출력.
- `dart-shares`: `auth.load_dart_key` → `dart.DartClient` → `start_run("dart-shares")` → 종목(`--codes` 또는 `stocks` 전부)·분기(`dart.periods(since, until)`) → `dart.fetch_history` → finally 에서 `dart.apply_history` → `reseed` → `finish_run` → JSON.

출력

- sqlite 표: `stocks`(+`sector_source`), `supply_demand`(주체 열은 순매매 **수량**, 주), `daily_bars`(`trade_value` 백만원), `daily_bars_adjusted`(종가와 open·high·low), `daily_bars_raw`, `corporate_actions`, `shares_outstanding_history`(주), `shares_provenance`, `sector_index`, `collect_runs`, `collect_done`, `dart_fetch`.
- stdout: 실행 요약 JSON(`ok`·`interrupted`·`calls`·`retries`·`rows`·`failed` 앞 20개·`n_failed`·`notes` 앞 20개). 진행 줄(`[i/n] 호출 … · 실패 …`)도 stdout 이다.
- stderr: 운영 창 경고, 중단 사유, 약관 경고, DART 진행.
- 종료코드: 아래 절.

## 호출 관계

이 파일을 부르는 곳

- 콘솔 스크립트 `sector-flow-collect`(pyproject `[project.scripts]`). 사용자가 손으로 친다. `deploy/crontab.simnode` 와 `.github/workflows/` 에는 이 명령이 없다.
- 문서: `docs/byo/quickstart.md`, `docs/byo/brokers.md`, `docs/byo/phase1-equivalence.md`, `docs/byo/phase2-equivalence.md`, `docs/byo/phase3-map.md`, 이슈 양식 `.github/ISSUE_TEMPLATE/broker-verify.yml`(`equiv`).
- `scripts/sector_flow.py` 는 이 파일을 import 하지 않고 같은 규칙(거래소 기준이 섞인 sqlite 거부)을 `collect.brokers.venue_of` 로 다시 한다.
- `src/sectorflow/byo.py` 는 문서·오류 문구에서 `sector-flow-collect` 를 안내만 한다.
- 테스트: `tests/test_collect_backfill.py`, `tests/test_collect_map_only.py`, `tests/test_collect_daily.py`, `tests/test_collect_universe.py`, `tests/test_collect_sectors.py`, `tests/test_collect_busy.py`, `tests/test_collect_cli_errors.py`, `tests/test_collect_broker_equiv.py`, `tests/test_collect_dart.py`, `tests/test_collect_kis.py`, `tests/test_collect_ls.py`, `tests/test_collect_toss.py`, `tests/test_collect_db_nh.py`, `tests/test_collect_brokers.py`, `tests/test_docs_cli_options.py`(문서의 명령과 argparse 대조), `tests/test_site.py`.

이 파일이 부르는 것

- `collect.write`: `open_db`, `start_run`, `finish_run`, `upsert_*`, `with_stored_sectors`, `import_sectors`, `mark_done`, `done_codes`, `replace_events`, `CSV_SOURCE`.
- `collect.fetch`: `industry_list`, `industry_daily`, `daily_chart`, `bar_records`, `event_records`, `index_records`, `listed_shares`, `iso`, `shape`, `is_common_stock`, 예외 `EmptyResponse`·`TruncatedResponse`.
- `collect.brokers`: `BROKERS`, `DEFAULT`, `Settings`, `venue_of`, `brokers.kiwoom.rest`·`KiwoomBroker`, `brokers.base.sd_tuple`.
- `collect.kiwoom`: 예외 `BusyWindow`·`CallBudgetExceeded`·`TokenConflict`, `KiwoomRest`.
- `collect.busy`: `load`, `make_guard`, `SHARED_KEY_WARNING`.
- `collect.auth`: `MissingKeys`, `load_dart_key`, `mask`.
- `collect.shares.reseed`, `collect.dart`(`DartClient`·`periods`·`fetch_history`·`apply_history`·`DartError`), `collect.equiv`(`broker_equiv`·`BROKER_EQUIV_KEYS`, 함수 안에서 늦게 import — pandas 를 `equiv` 에서만 끌어온다).
- `sectorflow.report_cli.script_path`, `scripts/krx_calendar.py`(`is_trading_day`·`prev_trading_day`·`trading_days`).

## 불변식·단위·경계

- 날짜 모양: 내부 비교는 `YYYY-MM-DD` 문자열(사전순 = 시간순), 키움 요청은 `YYYYMMDD`. `fetch.iso` 가 둘 사이를 바꾼다. 둘을 섞어 비교하는 곳은 없다(`first > fetch.iso(oldest)` 처럼 늘 맞춘 뒤 비교).
- 시간대: 끝날·`_today`·`dart-shares --until` 기본값은 모두 KST. `target_day` 는 `now.astimezone(KST)` 로 바꾼 뒤 판정한다.
- 끝날 규칙(`target_day`): 거래일이고 20시 이후면 오늘, 아니면 `prev_trading_day`. 달력이 해를 모르면 멈춘다(조용히 넘기지 않는다). 그래서 달력이 다음 해를 담기 전에는 1월 첫 실행부터 `daily` 가 멈춘다 — `CLAUDE.md` 가 말하는 매년 12월 대조와 짝이다.
- 창 하한(`window_start`): 달력 밖 해의 평일을 거래일로 센다. 이 근사의 방향은 심층 리뷰 4번을 본다.
- 섹터 한 벌: 목록을 어디서 받든 `write.with_stored_sectors` 를 거쳐 저장된 섹터·출처 규칙(`write.resolve_sector`)을 따른다. `--sectors` 조각도 그 섹터로 고른다.
- 거래소 기준: 한 sqlite 에 KRX 단독과 KRX+NXT 통합 수급을 섞지 않는다(`guard_venue`). 같은 기준의 다른 증권사는 섞일 수 있다(설계 — 지도는 모든 어댑터가 주는 주체만 그린다).
- 수급 단위: `supply_demand` 주체 열은 순매매 수량(주)이다. 이 파일은 단위를 바꾸지 않는다. 0 과 NULL 의 구분은 어댑터가 지킨다(키움은 빈 값을 0, 다른 어댑터는 NULL).
- 실패 비율의 분모: `backfill` 은 고른 종목 수, `daily` 는 `max(len(targets), 1)`. 업종지수 실패(`ka20006`)는 분자에서 뺀다.
- 원자성 단위: 종목 하나(수급·일봉·기업행동·주식수·`collect_done`)가 한 트랜잭션이다. 종목 목록·업종지수는 따로 커밋한다.
- `--resume`: `collect_done(code, asof)` 로 건너뛴다. `asof` 가 바뀌면(다음 날) 건너뛰지 않는다.
- 0 행은 성공이 아니다(`collect_flows`, `_collect_prices` 의 `EmptyResponse`).
- 잘림과 신규 상장의 구분: 첫 날짜가 하한보다 늦을 때 어댑터가 `info["more"]` 를 참으로 주면 실패, 아니면 메모다.

## 오류 처리와 종료 코드

| 상황 | 처리 | 종료 |
|---|---|---|
| 정상(`ok`) | 원장 기록·JSON | 0 |
| 실패 비율 초과, `universe` 목록 빈/잘림, `sectors` 갱신 0, `smoke` 의 TR 오류 | 원장 `ok=0`·JSON | 1 |
| `BusyWindow`(운영 창) | rollback, notes 에 사유, 원장 기록 | 75 |
| `CallBudgetExceeded` | 종목 트랜잭션 rollback 뒤 다시 던짐 → finally 원장 → `main` 이 안내 줄을 찍고 | 1 |
| `MissingKeys` | `main` 이 `SystemExit` 한 줄로 바꾼다 | 1(문자열 `SystemExit`) |
| `guard_venue`·`_require_map_only`·`stored_listing` 빈 목록·달력 밖·`001` 일봉 부족·고른 종목 0·CSV 머리 불량·LS 약관 미동의 | `SystemExit(메시지)` | 1 |
| `equiv` | 일치 0 · 불일치 1 · 판정 불가 2 | 0/1/2 |
| 종목 하나의 그 밖 예외(`KiwoomError`·`BrokerError`·`EmptyResponse`·네트워크 오류·sqlite 오류) | rollback, `failed` 에 `[code, "-", mask(메시지)[:200]]`, 다음 종목 | 실행 끝의 비율로 판정 |
| 루프 밖에서 난 `TokenConflict`·`KiwoomError`·`BrokerError`·`ForbiddenTR` | finally 가 원장을 적은 뒤 그대로 전파 → 트레이스백 | 1 |

재시도·시간 제한은 이 파일에 없다 — 키움 클라이언트(429·return_code 5 백오프, 30초 타임아웃)와 `HttpSession`(어댑터가 준 속도 제한 판정만 재시도), `DartClient`(통신 오류·5xx 재시도)가 한다. 부분 실패는 종목 단위로 격리되고, 끝난 종목은 커밋돼 있어 같은 명령(`backfill --resume`, `daily` 는 자동)으로 이어 받는다.

## 심층 리뷰

1. [High] `cmd_backfill`·`cmd_daily` 의 종목 루프 — 인증 실패가 치명 오류로 취급되지 않는다. 종목마다 `except Exception` 으로 격리하고 다시 던지는 것은 `CallBudgetExceeded`·`TokenConflict`·`BusyWindow` 뿐이다. 키움 밖 어댑터의 토큰 발급 실패는 `BrokerError`(what=`token`)이고, 그 어댑터들은 발급이 실패하면 `_token` 을 `None` 으로 남긴다. 전 종목 목록 API 가 없는 한국투자·NH(`lists_stocks=False`)는 `stored_listing` 이 네트워크를 쓰지 않으므로 종목 루프가 첫 호출이다. 시나리오: 키 오타·허용 IP 미등록·만료 키로 `backfill --broker kis --map-only` 를 전 시장에 돌린다 → 종목마다 토큰 발급을 한 번씩 시도하고 실패를 적은 뒤 다음 종목으로 간다 → `--max-calls`(기본 3000)에 닿거나 종목이 끝날 때까지 토큰 엔드포인트를 두드린다. 한국투자 모듈 docstring 은 토큰 발급을 분당 1회로 적고 있어 계정 쪽 제한에 걸릴 위험이 있고, 결과는 100% 실패라 얻는 것이 없다. 재발급 상한을 다 쓴 뒤 토큰이 무효가 되는 경우(키움의 `TokenConflict` 에 해당)도 키움 밖 어댑터는 `BrokerError` 를 던지므로 같은 모양으로 계속 돈다. 제안: `brokers/http.py` 에 치명 오류 기반 클래스(예: 인증 실패)를 두고 어댑터의 토큰 실패·재발급 뒤 401/403 을 그것으로 던져 루프의 재전파 목록에 더한다. 덧붙여 같은 종류의 실패가 연속 K 번(예: 5) 나면 멈추는 회로 차단기를 루프에 둔다.

2. [Medium] `cmd_backfill`(전체 수집) — 끝날이 `_today()` 다. 지도 전용은 `target_day` 로 20시 전이면 앞 거래일에서 끝내지만, 전체 수집은 `anchor = _today()` 로 ka20006·ka10081·ka10059 를 부르고 `asof = cal[-1]` 로 둔다. 시나리오: 평일 15시에 `backfill`(전체)를 돌리면 오늘의 장중 일봉·잠정 수급이 `daily_bars`·`supply_demand` 에 확정치처럼 들어가고 `collect_done` 도 오늘로 찍힌다. 다음 `daily` 가 마지막 저장일을 다시 받아 덮으므로 결국 고쳐지지만, 그 사이에 만든 리포트는 장중 값을 쓴다. 두 길의 끝날 규칙이 다른 것은 `--map-only` 여부만으로 데이터 뜻이 달라지는 것이다. 제안: 전체 수집도 `asof = target_day(_now_kst())`, `anchor = asof` 로 맞추고, 001 일봉의 `cal` 을 `asof` 이하로 자른다.

3. [Medium] `cmd_daily`(전체 수집)의 `_collect_prices(oldest=lo)` — "저장된 구간 전체를 한 응답으로 다시 쓴다" 는 주석의 전제는 ka10081 한 쪽(`fetch.daily_chart`, `max_pages=1`, 약 600봉)이 저장 구간을 다 덮는 것이다. 300거래일 백필 뒤 `daily` 를 1년 남짓 돌리면 저장 구간이 한 쪽을 넘는다. 그 뒤 새 기업행동(분할·병합)이 오면 응답이 덮은 최근 구간만 새 수정 기준으로 바뀌고, 그 앞의 `daily_bars_adjusted` 는 옛 기준으로 남아 경계에 이음매가 생긴다. 경고나 실패 기록이 없다(`bar_records` 는 `oldest` 이상만 거를 뿐 응답이 `oldest` 에 닿았는지 보지 않는다). 제안: `_collect_prices` 에서 응답의 가장 이른 날짜가 `oldest` 보다 늦으면 `failed` 나 `notes` 에 적고, 필요하면 ka10081 을 `request_pages` 의 연속조회로 여러 쪽 받는다.

4. [Medium] `window_start` — docstring 은 "달력 밖 해의 평일은 거래일로 친다 — 창이 그만큼 앞으로 넓어질 뿐 모자라지 않는다" 고 하지만 방향이 반대다. 달력 밖의 평일 휴장을 거래일로 세면 같은 구간 안의 "거래일" 수가 부풀어 `cal[-days]` 가 더 최근 날짜가 되고, 실제 거래일은 요청보다 그 휴장일 수만큼 **모자란다**. 작은 예: 끝날이 새해 첫 거래일 주이고 앞 해의 연말 휴장일(평일)이 달력 밖이면, `days=3` 의 첫날이 그 휴장일로 잡혀 실제 거래일은 둘이다. 시나리오: 달력이 2026·2027 만 담은 지금 `backfill --map-only --days 300` 은 창이 2025년으로 넘어가고 2025년 평일 휴장 수만큼 짧은 이력을 받는다. 아무 메모도 남지 않는다. `_gap_days` 의 같은 근사는 쪽 수를 넉넉히 하는 쪽이라 맞다. 제안: 달력 밖 구간에는 여유(예: 평일 수의 5%)를 더해 하한을 앞으로 당기거나, 받은 뒤 실제 행 수로 확인하고, docstring 을 고친다.

5. [Low] `cmd_backfill`·`cmd_daily` 의 `finally` — `finish_run` 이 `UPDATE … ; commit` 을 하므로, 종목 트랜잭션 도중 `except` 가 잡지 않는 예외(`KeyboardInterrupt`, 루프 밖으로 새는 예외)가 나면 그 종목의 반쯤 쓴 행까지 함께 커밋된다. 시나리오: 전체 수집 중 Ctrl-C 가 `upsert_supply_demand` 뒤·`_collect_prices` 전에 오면 수급만 커밋되고 `collect_done` 은 없다. 다음 `daily` 는 `supply_demand` 의 최댓값만 보고 그 종목을 최신으로 여겨 그날 일봉을 영영 받지 않을 수 있다. 제안: `finally` 첫 줄에서 `con.rollback()` 을 부른 뒤 원장을 적는다.

6. [Low] `main` — `MissingKeys`·`CallBudgetExceeded` 만 사람이 읽을 한 줄로 바꾼다. 루프 밖(종목 목록·업종 목록 단계)에서 나는 `TokenConflict`·`KiwoomError`·`BrokerError`·`ForbiddenTR` 은 트레이스백으로 끝난다. 특히 `TokenConflict` 는 "같은 키를 쓰는 다른 프로그램이 끝난 뒤 다시" 의 경우라 75(다시 돌리면 된다)와 뜻이 가깝다. 제안: 이 예외들을 `main` 에서 마스킹한 한 줄과 종료코드(토큰 충돌 75, 나머지 1)로 바꾼다.

7. [Low] 전역 `--rate` 도움말 — "증권사 공지 상한은 넘지 않는다" 고 하지만 키움 경로(`brokers.kiwoom.rest`)는 `s.rate` 를 그대로 넘긴다. 한국투자·토스·NH 는 공지 상한으로, LS·DB 는 기본 속도로 자르는 것과 다르다. 합계 창(초 5건)은 남지만 TR 하나의 지속 상한(약 1건/초)은 `--rate 3` 같은 값에 뚫려 429·return_code 5 재시도로 호출을 낭비한다. 제안: 키움도 `min(rate, 1.0)` 처럼 자르거나 도움말을 고친다.

8. [Low] `_read_text` — `open(path, "rb").read()` 로 파일을 닫지 않는다(CPython 참조 계수에 기댄 정리). `Path(path).read_bytes()` 로 바꾼다.

9. [Low] `read_stock_csv`·`csv_listing` — 숫자가 아닌 코드는 그대로 두지만 `csv_listing` 은 6자리 숫자만 받으므로 영숫자 신규 코드는 `--add-missing` 으로 들어가지 않는다. 머리에 `code` 와 `종목코드` 가 둘 다 있으면 뒤의 것이 조용히 이긴다. 시나리오상 큰 피해는 없으나 `unknown` 집계에 섞여 원인을 찾기 어렵다. 제안: 버린 행 수와 이유를 JSON 에 싣는다.

10. [Info] `cmd_daily` 의 신규 상장 — `since = newest`(전체에서 가장 최근 저장일)라 신규 상장 종목은 그 날 이후만 받는다. 의도된 동작(docstring "그 섹터의 신규 상장")이지만 이력이 짧다는 사실이 notes 에 남지 않는다(`first > since` 와 `more` 가 둘 다 참일 때만 실패로 적는다).

11. [Info] `guard_venue` — 거래소 기준만 보고 주체 범위는 보지 않는다. 설계상 같은 기준의 어댑터는 섞일 수 있다(`docs/byo/brokers.md`). 다만 키움으로 채운 sqlite 에 `daily --broker kis` 를 돌리면 각 종목의 마지막 저장일 행이 `INSERT OR REPLACE` 로 한국투자 행(국가 칸 NULL, `source='kis'`)으로 바뀌고, 그 뒤 지도는 sqlite 전체를 공통 주체로 줄여 그린다. 사용자가 이를 모를 수 있다. 제안: 섞이기 시작하는 첫 실행에 stderr 로 알린다.

12. [Info] 동시 실행 — 같은 `--db` 에 대한 잠금 파일이 없다. 손 실행과 사용자 크론이 겹치면 둘 다 증권사를 부르고(키움은 같은 키로 토큰을 서로 무효화 → `TokenConflict`), sqlite 기본 잠금 대기(5초)를 넘으면 종목 실패가 `database is locked` 로 쌓인다. 제안: `--db` 옆에 `flock` 잠금을 두고 겹치면 75 로 끝낸다(리포트 배치의 `reports/.report.lock` 과 같은 방식).

13. [Info] `cmd_smoke` — docstring 은 "모양만" 이라 하지만 `dt_range`(날짜)와 `upd_stkpc_tp` 값 목록을 싣는다. 시세·토큰은 없으므로 공개해도 되는 정보지만 문구와 어긋난다.

정확성 면에서 깨끗한 곳: `collect_flows` 의 0행 처리, `_collect_prices` 의 이벤트 중복 제거(날짜 키)와 범위 한정 삭제(`write.replace_events`), `cmd_dart_shares` 의 "멈춘 실행도 받은 만큼 반영" 흐름, `cmd_equiv` 의 출력 키 제한(실데이터 숫자 없음)은 코드와 주석이 일치한다. 보안 면에서 예외 메시지는 모두 `mask` 를 거친 뒤 원장·stdout 으로 나간다.

## 테스트 커버리지

- `tests/test_collect_backfill.py` — `main(["backfill", ...])`, `reseed`, `BusyWindow`→`EXIT_BUSY`, 잘림은 실패·신규 상장은 메모(`test_truncated_history_fails_but_new_listing_is_only_a_note`).
- `tests/test_collect_map_only.py` — 지도 전용 백필의 TR 제한(`map_only_trs`)·기본 일수·백필 뒤 `daily`.
- `tests/test_collect_daily.py` — `target_day`, `krx_calendar` 를 바꿔 끼운 `daily` 흐름.
- `tests/test_collect_universe.py` — 여러 쪽 목록과 `TruncatedResponse`.
- `tests/test_collect_sectors.py` — `sectors`·`universe` 와 섹터 출처 규칙, CP949 CSV.
- `tests/test_collect_busy.py` — `_client` 의 운영 창 연결.
- `tests/test_collect_cli_errors.py` — 호출 상한 안내와 `--resume`.
- `tests/test_collect_broker_equiv.py` — `equiv` 의 일치·불일치·판정 불가·거래소 기준 다름·출처 불일치.
- `tests/test_collect_toss.py` — KRX+NXT 수급이 KRX 단독 sqlite 에 섞이지 않음(`guard_venue` 간접).
- `tests/test_collect_kis.py` — `sectors --add-missing`(KRX CSV, `read_stock_csv`·`csv_listing` 간접).
- `tests/test_collect_brokers.py` — `_require_map_only`, 키움 어댑터 요청이 옮기기 전과 같음.
- `tests/test_collect_dart.py` — `dart-shares` 끝까지.
- `tests/test_docs_cli_options.py` — 문서에 적힌 명령·옵션이 argparse 와 맞는지.

빈 곳: `cmd_smoke` 를 부르는 테스트가 없다. `window_start` 를 달력 경계(달력 밖 해)로 직접 시험하는 테스트가 없다(4번). 인증 실패가 종목마다 되풀이되는 경로(1번), 20시 전 전체 백필(2번), 저장 구간이 ka10081 한 쪽을 넘는 `daily`(3번), `KeyboardInterrupt` 뒤 원장 커밋(5번)도 시험되지 않는다.

## 개선 제안

1. 인증 실패를 치명 오류로 올린다 — 어댑터 공통 예외 클래스와 루프의 재전파, 연속 실패 회로 차단기(1번).
2. 전체 수집의 끝날을 `target_day` 로 맞춘다(2번).
3. `_collect_prices` 가 응답이 `oldest` 에 닿았는지 확인하고, 못 닿으면 기록하거나 연속조회로 더 받는다(3번).
4. `window_start` 의 달력 밖 근사를 안전한 쪽(하한을 앞으로)으로 바꾸고 docstring 을 고친다. 달력 경계 테스트를 더한다(4번).
5. `finally` 에서 원장 커밋 전에 `rollback` 한다(5번).
6. `main` 에서 남은 예외를 한 줄 메시지와 종료코드로 바꾼다(6번), 키움 `--rate` 를 자른다(7번).
7. `--db` 단위 잠금 파일을 둔다(12번), 주체 범위가 줄어드는 첫 혼합에 알린다(11번).
8. `cmd_smoke` 테스트를 더한다.
