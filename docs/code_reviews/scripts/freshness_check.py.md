# scripts/freshness_check.py

역할 — 평일 20:30 에 "결과" 만 보는 운영 점검이다. 일일 배치(`scripts/daily_report.sh`)는 제가 돈 날만 알리므로, 크론 줄이 빠졌거나 배포가 깨져 스크립트가 안 떴거나 수집이 통째로 안 돌아 기준일이 어제에 머문 날에는 아무 알림도 없다. 이 점검이 그 공백을 잡는다: 오늘 수급이 왔는데 `latest` 가 오늘이 아님(1), 달력상 거래일인데 수급이 없음(1), 오늘 게시본이 검증에 걸린 채임·게시 뒤 수집이 더 들어옴·전 거래일 미확정·외부 참값 대조 연속 건너뜀·SLO 위반·원장 공백·프로브 공백·배포 지연·달력 소진·알림 웹훅 없음/죽음(75). 데이터 점검이 깨끗하고 알림 통로가 살아 있는 날에만 외부 감시용 하트비트를 보낸다. 판정 결과를 운영 사건 원장에 한 줄 남긴다. 크론 환경에서는 `scripts/freshness_check.sh` 를 거쳐 돈다.

## 공개 인터페이스

CLI(`main(argv=None) -> int`):

| 옵션 | 뜻 |
|---|---|
| `--root PATH` | 리포트 폴더(기본 `$KR_QUANT_REPORTS` 또는 `<REPO>/reports`) |
| `--db DSN` | DB(기본 `$KR_QUANT_DB`, 없으면 `storage.db_default()`) |
| `--today YYYY-MM-DD` | 오늘(KST). 주면 "지금" 을 그날 20:30 KST 로 둔다 — 시험용 |

상수: `KST`, `REPO`, `WARN = 75`, `PROBE_TIMEOUT = 5`(초), `CHECK_KST = 20:30`, `REPORT_CRON_KST = 18:10`, `PROBE_STALE_MIN = 60`, `FETCH_STALE_H = 80`, `SYNC_KST = 07:50`, `_UA`, `CRON_ENV_MARK = "SF_CRON_ENV"`, `CRON_ENV_PREFIX = "SF_CRON_"`, `FILL_MARK = "수집 행 수"`(`completeness_gate.FILL_MARK` 와 같은 글), `SKIP_MARK`·`SKIP_STREAK_MARK`·`PUB_SKIP_MARK`·`PUB_SKIP_STREAK_MARK`(`scripts/verify_report.py` 와 같은 글).

함수(모두 `(종료코드, 줄 목록)` 을 돌려주는 점검과 보조):

- `worse(a, b)` — 0 < 75 < 그 밖.
- `latest_date(root)`, `judge(root, today, rows_today, *, market_open=None)` — 신선도 본 판정(DB 없이 순수).
- `fill_recorded(root, day)`, `check_late_fill(root, today, fill_now)`, `fill_now_line(db, day)` — 게시 뒤 수집 증가.
- `check_prev_final(root, prev)` — 전 거래일 `FINAL.txt`.
- `check_slo(root, prev)`, `check_ledger_today(root, today, now)`, `check_probes(root, now)` — 원장 기반 SLO·공백.
- `_git(repo, *args)`, `check_deploy(repo, now)` — 운영 체크아웃이 origin/main 에 뒤처졌나(네트워크 안 씀).
- `check_calendar(today)` — 달력 소진·잠정 해.
- `check_external_truth(root, prev)`, `check_published_truth(root, prev)` — `VERIFY.txt` 의 연속 SKIP 경고.
- 알림 통로: `alert_sh_path(environ)`, `cron_env(key, environ)`, `env_file_value(path, key)`, `alert_value(key, environ, alert_sh)`, `_why(e)`, `probe(url, timeout)`, `check_webhook(webhook, *, probe_fn)`, `heartbeat(url, ok, *, probe_fn, why)`.
- `db_facts(db, day) -> (오늘 수급 행 수, 오늘 전 마지막 수급일, 오늘 장중 틱 유무)`.

## 데이터 흐름

입력:

- DB(읽기 전용): `supply_demand`(`count(*) WHERE date = 오늘`, `max(date) WHERE date < 오늘`), 수급이 0 행인 날만 `ticks`(`ts` 는 시간대 없는 KST 벽시계, `[오늘 00:00, 내일 00:00)` 범위 `EXISTS`, PG 면 `SET LOCAL statement_timeout = '15s'`). `completeness_gate.fill_line(con, day)`(그날 `GATE.txt` 가 있을 때만).
- 파일: `<root>/latest`, `<root>/<오늘>/{INCOMPLETE,VERIFY_FAILED,GATE}.txt`, `<root>/<전 거래일>/{FINAL,VERIFY_FAILED,REBUILT,numbers.html,INCOMPLETE,VERIFY}.txt`, `<root>/.rejected/<전 거래일>.*`, 원장 `<root>/events.jsonl*`, `<REPO>/.git` 의 `FETCH_HEAD` mtime 과 `HEAD..origin/main` 커밋 시각.
- 환경: `KR_QUANT_REPORTS`, `KR_QUANT_DB`, `SF_CRON_ENV` 와 `SF_CRON_<KEY>`(크론 원래 값 사본), `ALERT_WEBHOOK_URL`·`HEARTBEAT_URL`·`SECTOR_FLOW_ALERT`·`SECTOR_FLOW_HEARTBEAT_ONLY`(크론 환경 또는 alert.sh 옆 `.env` 의 `^KEY=` 줄).
- HTTP: 웹훅 주소 GET 1회(5초), 하트비트 주소 GET 1회(5초). 메시지는 보내지 않는다.

처리:

```
main
  today, now 정하기 (--today 면 그날 20:30 KST)
  주말 -> "볼 것 없다" (데이터 점검 건너뜀)
  평일
    db_facts -> 실패면 rc=1 (DSN 의 user:pw@ 가림)
    judge(root, today, n, market_open)
    prev = 달력의 전 거래일 (없으면 DB 의 전 수급일)
    GATE.txt 가 있으면 fill_now_line (실패는 한 줄만)
    check_late_fill, check_prev_final, check_external_truth, check_published_truth,
    check_slo, check_ledger_today, check_probes, check_calendar  -> worse 로 합침
  data_rc = rc
  alert.sh 가 실행 가능하면 alert_value(ALERT_WEBHOOK_URL) -> check_webhook
    아니면 75
  하트비트 조건: data_rc == 0 이고 알림 통로가 있음
     (웹훅 있음+살아 있음, 또는 SECTOR_FLOW_HEARTBEAT_ONLY=1 로 밝힌 빈 웹훅)
  원장에 freshness 사건(today, rc) -> 못 쓰면 rc·data_rc 를 75 로 올리고 하트비트 막음
  heartbeat(...)
  root 가 운영 reports 면 check_deploy -> rc 만 올림(하트비트 무관)
  줄들을 stdout 으로, rc 반환
```

출력: stdout 판정 줄(크론이 `reports/cron.log` 로), 원장 `freshness` 사건, 웹훅·하트비트 GET, 종료코드.

## 호출 관계

- 호출하는 쪽: `scripts/freshness_check.sh`(크론 `30 20 * * 1-5`, `scripts/cron_run.sh sector-flow-fresh -- timeout -k 1m 10m …`). 종료코드가 0 이 아니면 `scripts/cron_run.sh` 가 꼬리 30줄을 alert.sh 로 보낸다(75 는 warn, 그 밖은 error).
- 시험: `tests/test_freshness_check.py`(판정 함수 직접 호출 + 가짜 uv·sqlite 로 `.sh` 경로 한 번), `tests/test_ops_ledger.py`(같은 파일을 `freshness_check_slo` 로 읽어 SLO 점검을 본다).
- 이 파일이 부르는 것: `scripts/krx_calendar.py`(`holiday_name`·`covers`·`is_trading_day`·`prev_trading_day`·`HOLIDAYS`·`PROVISIONAL`), `scripts/ops_ledger.py`(`iter_events`·`ledger_start`·`null_asof_errors`·`first_publication`·`first_ts`·`is_final_confirmation`·`is_measured`·`why_unpublished`·`prov_deadline`·`final_deadline`·`PROV_SLO_KST`·`FINAL_SLO_KST`·`parse_ts`·`probe_stats`·`append_event`·`utc_now_iso`), `src/sectorflow/storage.py`(`connect`·`_is_pg`·`db_default`, 지연 import), `scripts/completeness_gate.py`(`fill_line`, 지연 import — pandas 를 끌어온다), `git`(subprocess, 20초 상한), `urllib`.

## 불변식·단위·경계

- 휴장 판정은 달력(`scripts/krx_calendar.py`)이 한다. 장중 틱 유무는 본문에 사실로만 적고 판정에 쓰지 않는다(틱 없음은 휴장의 증거가 아니다). 달력이 다루지 않는 해는 75, 달력이 휴장이라는데 수급이 들어왔으면 75.
- 전 거래일은 달력이 정한다 — DB 의 마지막 수급일로 물으면 수집이 통째로 빠진 날이 사라진다.
- 확정은 `FINAL.txt` 로만 센다. `REBUILT.txt` 만으로는 확정이 아니다.
- 연속 SKIP 경고는 `VERIFY.txt` 의 `[WARN]` 과 표지 문구가 한 줄에 함께 있을 때만 75 다. 한 번 SKIP 은 한 줄 사실.
- SLO 기한: 잠정 첫 게시 기준일 당일 18:30 KST, 확정 다음날 10:40 KST(목표 08:40). 원장이 그 기한 뒤에 시작된 날은 재지 않는다.
- 프로브 공백 경고는 마지막 프로브가 지금보다 60분 넘게 오래됐을 때. 프로브가 하나도 없으면 경고하지 않는다(웹을 안 쓰는 설치).
- 배포 지연: 마지막 07:50 KST 전에 main 에 올라온(첫 부모 사슬) 커밋이 HEAD 에 없으면 75. `FETCH_HEAD` 가 80시간 넘게 묵으면 75.
- `ticks.ts` 는 시간대 없는 KST 벽시계라 문자열 범위로 비교한다(timestamptz 비교는 세션 시간대만큼 밀린다).
- 비밀: 웹훅·하트비트 주소는 어디에도 찍지 않는다. 실패 이유는 예외 종류와 errno 만(`_why`). DB 오류 문구는 `://…@` 를 가린다.
- 시각은 KST aware datetime 으로 다룬다. `--today` 를 주면 지금은 그날 20:30 KST 로 고정된다.

## 오류 처리와 종료 코드

| 코드 | 뜻 |
|---|---|
| 0 | 정상(주말·달력 휴장 포함) |
| 75 | 경고 — 검증 실패 게시, 게시 뒤 수집 증가, 전 거래일 미확정·미게시, 외부 참값·네이버 대조 연속 SKIP, SLO 초과, 원장 공백, 프로브 공백, 달력 소진·잠정, 배포 지연, 알림 웹훅 없음/죽음, alert.sh 없음, 원장 쓰기 실패 |
| 1 | 오류 — 오늘 수급이 왔는데 `latest` 가 오늘이 아님, 달력상 거래일인데 수급 없음, DB 실패 |

여러 개가 겹치면 `worse` 로 더 심한 쪽. DB 접속·조회 예외는 모두 1 로 받고, `fill_now_line` 실패는 그 점검만 빠진다. 틱 조회 실패(표 없음·시간 초과)는 `market_open = None`. 웹훅·하트비트 GET 실패는 예외가 아니라 상태로 받는다. 하트비트 실패는 종료코드를 바꾸지 않는다(외부 감시의 몫). 바깥 상한은 크론의 `timeout 10m`.

## 심층 리뷰

1. **[Low] `alert_value("SECTOR_FLOW_HEARTBEAT_ONLY", …)` — 크론 환경 값이 `.sh` 경유 시 무시된다.** `scripts/freshness_check.sh` 는 `.env` 를 불러오기 전의 크론 환경을 `SF_CRON_` 접두 사본으로 넘기는데, 그 목록이 `ALERT_WEBHOOK_URL HEARTBEAT_URL SECTOR_FLOW_ALERT` 셋뿐이다. `SF_CRON_ENV=1` 표지가 있으면 `cron_env` 는 사본만 보므로 `SECTOR_FLOW_HEARTBEAT_ONLY` 는 크론 줄에 적어도 늘 `None` 이 되고, alert.sh 옆 `.env` 의 줄만 남는다. 머리말은 "웹훅과 같은 곳에서 읽는다" 고 적는다. 크론 줄에 `SECTOR_FLOW_HEARTBEAT_ONLY=1` 을 넣고 웹훅을 비운 설정은 하트비트가 끝내 나가지 않아 외부 감시가 매일 경보를 낸다(조용한 실패가 아니라 시끄러운 쪽이다). 제안: `.sh` 의 목록에 `SECTOR_FLOW_HEARTBEAT_ONLY` 를 넣고, 크론 환경에서 이 값이 읽히는지 `.sh` 경로 시험에 더한다.

2. **[Low] 원장을 세 번 읽는다.** `check_slo`·`check_ledger_today`·`check_probes` 가 각각 `ops_ledger.iter_events(root)` 로 원장 전체를 다시 읽고 파싱한다. 원장은 자르지 않고 50MB 마다 다음 파일로 이어지므로 시간이 갈수록 점검 시간과 메모리가 세 배로 는다(크론 상한 10분). 제안: `main` 에서 한 번 읽어(`broken` 목록 포함) 세 함수에 넘긴다.

3. **[Low] 원장의 `freshness` 사건 `rc` 가 최종 종료코드와 다를 수 있다.** 사건은 배포 점검(`check_deploy`) 전에 쓴다. 배포 지연만 있는 날은 원장에 0, 실제 종료는 75 다. `ops_ledger.stats` 의 신선도 경고 수가 실제 경고보다 적게 나온다. 제안: 배포 점검을 원장 쓰기 앞으로 옮기거나, 사건에 `data_rc` 와 최종 `rc` 를 따로 적는다.

4. **[Info] `judge` 는 시각을 보지 않는다.** 크론 20:30 전용 판정이다. 18:10 전에 손으로 돌리면 오늘 수급이 이미 있고 `latest` 가 어제라 1(오류)이 나온다. `check_ledger_today` 는 `now < 18:10` 이면 건너뛰는데 이 판정은 그렇지 않아 두 점검의 시각 의미가 다르다. 제안: `--today` 없이 이른 시각에 돌면 한 줄 안내를 붙이거나, 18:30(잠정 SLO) 전이면 1 대신 사실 줄만 적는다.

5. **[Info] DB 오류 가림이 URL 꼴뿐이다.** `re.sub(r"://[^@ ]*@", "://***@", …)` 은 `postgres://user:pw@host` 꼴만 가린다. libpq 키=값 꼴(`host=… password=…`) DSN 을 쓰는 설치에서 드라이버가 접속 문자열을 되읊으면 그대로 나간다. `scripts/daily_report.sh` 도 같은 sed 를 쓴다. 제안: `password=\S+` 도 가린다.

6. **[Info] 주말에는 데이터 점검을 모두 건너뛴다.** 금요일 기준일의 토요일 확정은 월요일 점검(prev = 금요일)이 본다. 설계상 맞다.

정확성 점검: `worse` 는 0·75 밖의 모든 값을 오류로 친다. `check_prev_final` 의 `.rejected` 목록은 `<기준일>.<YYYYmmddHHMMSS>.<pid>` 꼴이라 사전순 정렬이 시간순과 같다. `check_deploy` 는 `--first-parent` 로 곁가지 커밋 시각의 거짓 경보를 피한다 — 깨끗하다.

비밀 취급: 주소를 찍지 않고(`_why` 는 `str(e)` 를 쓰지 않는다), `Request` 생성부터 `try` 안이라 주소 꼴 오류의 트레이스백도 막는다 — 깨끗하다.

## 테스트 커버리지

- `tests/test_freshness_check.py` — 머리말에 따르면 판정은 함수로 직접, 크론 경로(`freshness_check.sh` → `_env.sh` → uv)는 가짜 uv 와 sqlite 로 한 번 태운다. 가짜 웹훅·하트비트를 127.0.0.1 에 띄운다. 진짜 `.env` 에 기대지 않는다.
- `tests/test_ops_ledger.py` — 이 파일을 다시 읽어 `check_slo` 등 원장 기반 점검을 본다.

이 리뷰는 두 시험 파일의 머리 부분만 읽었으므로 함수별 대조는 하지 못했다. 확인하지 못한 경우(시험 추가 후보):

- 크론 환경의 `SECTOR_FLOW_HEARTBEAT_ONLY=1` 이 `.sh` 경유로 읽히는지(심층 리뷰 1 — 지금 코드라면 실패한다).
- 원장 `freshness` 사건의 `rc` 와 최종 종료코드의 일치(심층 리뷰 3).

## 개선 제안

1. `scripts/freshness_check.sh` 의 사본 목록에 `SECTOR_FLOW_HEARTBEAT_ONLY` 를 넣고 시험한다.
2. 원장을 한 번만 읽어 세 점검에 넘긴다.
3. 원장 사건에 최종 종료코드를 적는다.
4. DB 오류 가림에 키=값 꼴을 더한다(배치 셸과 함께).
5. 이른 시각 수동 실행의 판정 의미를 문서·출력에 밝힌다.
