# scripts/ops_ledger.py

역할 — 운영 사건 원장(`reports/events.jsonl`)의 **형식 정본**이자 파이썬 쪽 쓰기·읽기·통계 모듈이다. 폴더 바꿔 끼우기가 운영 흔적(INCOMPLETE·VERIFY_FAILED·mtime)을 지우고 `cron.log` 는 5MB 에서 돌아, "며칠이나 제때 게시됐나·관문이 몇 번 막았나·게시 뒤 숫자가 바뀐 날이 언제인가" 를 나중에 셀 수 없었다. 원장은 그 사건들을 한 줄 JSON 으로 **덧붙이기만** 한다. 셸 쪽 작성자(`scripts/daily_report.sh`·`scripts/cron_run.sh`·`scripts/serve.sh`)는 `scripts/_ledger.sh` 로, `scripts/freshness_check.py` 는 이 모듈의 `append_event` 로 쓴다. 읽는 쪽은 `scripts/trust_page.py`(SLO 카드·정정 목록·첫 게시)와 `scripts/freshness_check.py`(SLO·원장 공백·프로브 공백)다. CLI 로는 30/90일 통계, 정정 목록, 한 번만 하는 과거 백필을 낸다. SLO 정의의 설명 정본은 `docs/slo.md` 다.

## 공개 인터페이스

CLI(`main(argv=None) -> int`):

| 옵션 | 뜻 |
|---|---|
| `--root PATH` | 원장이 있는 리포트 폴더(기본 `$KR_QUANT_REPORTS` 또는 `<REPO>/reports`) |
| `--days N` | 통계 창(기본 30) |
| `--json` | 통계를 JSON 으로 |
| `--errata` | 첫 게시 뒤 숫자가 바뀐 게시만 나열 |
| `--backfill` | 한 번만: `cron.log`·폴더 표시·`.archive` 에서 과거 사건을 복원해 덧붙인다(`source=backfill`) |
| `--cron-log PATH` | 백필이 읽을 cron.log(여러 번, 기본 `<root>/cron.log.1` 과 `<root>/cron.log`) |
| `--force` | 백필 사건이 이미 있어도 추가 |
| `--now ISO` | 통계 기준 시각(시험용) |

사건 형식(머리말이 정본): 공통 `ts`(UTC ISO8601, 사건이 끝난 시각)·`event`.

- `report` — `asof`·`mode`(`normal`/`final`/`rebuild`)·`rc`·`outcome`(`published`·`final`·`rebuilt`·`incomplete`·`skipped`·`locked`·`holiday`·`rejected`·`error`)·`gate`·`verify`·`verify_checks`·`verify_fails`·`final`·`diff`·`payload_sha`·`commit`·`started`.
- `job` — `job`·`rc`·`duration_s`. `probe` — `status`(HTTP 또는 null)·`ok`. `freshness` — `today`·`rc`. `archive` — `asof`(백필).
- 백필 사건은 `source: "backfill"` 과 `origin`(`cron.log`·`marker`·`archive`), 필요하면 `ts_source`·`gate_note`.

상수: `KST`, `REPO`, `MAX_BYTES = 50 MiB`, `DATE_RE`, `PROV_SLO_KST = 18:30`, `FINAL_TARGET_KST = 08:40`, `FINAL_SLO_KST = 10:40`, `PUBLISHED = ("published", "final", "rebuilt")`, `GATE_SINCE = 2026-11-02 19:07:48 KST`, `GATE_NOTE = "관문 도입 전"`, `PROBE_EVERY_S = 300`, `PROBE_GAP_S = 450`, `BACKFILL_MERGE_S = 300`.

함수:

- 쓰기·읽기: `ledger_files(root)`, `append_path(root)`, `append_event(root, obj) -> bool`, `_normalize(e)`, `iter_events(root, broken=None)`.
- 시각·SLO: `parse_ts`, `utc_now_iso`, `prov_deadline`, `final_target`, `final_deadline`, `first_ts`, `is_publication`, `is_prov_publication`, `is_final_confirmation`, `ledger_start`, `is_measured`, `counts_as_first_publication`, `first_publication`, `first_verified_publication`, `null_asof_errors`, `why_unpublished`.
- 통계: `final_diff_unknown(reports)`, `errata_rows(events)`, `probe_stats(probes, since, now)`, `stats(events, days, now=None, broken=None)`, `render(s)`.
- 백필: `backfill_from_cron_log(path)`, `_marker_ts(...)`, `backfill_from_markers(root)`, `backfill(root, cron_logs, *, force=False)`.

## 데이터 흐름

쓰기:

```
append_event(root, obj)
  json.dumps(한 줄, ensure_ascii=False)
  append_path(root): 마지막 연속 파일, 50MiB 이상이면 다음 번호
     (events.jsonl -> events.jsonl.2 -> .3 ...; .1 은 건너뜀)
  os.open(O_WRONLY|O_APPEND|O_CREAT, 0644) -> write 한 번 -> close
  실패: stderr 한 줄, False
```

읽기·통계:

```
iter_events(root, broken)
  ledger_files 순서로 각 파일 전체 읽기
  줄마다 json.loads -> dict 면 _normalize 후 yield, 아니면 broken 에 "파일:줄"
stats(events, days, now)
  창: [now - days, now] (사건 시각), 기준일 창: KST 날짜 [from, to]
  기준일 = (거래일 달력) ∪ (게시가 있는 날)
  날마다 first_publication -> 제때/늦음/미게시/기록 없음/원장 도입 전/기한 전
           first_ts(is_final_confirmation) -> 목표 내/SLO 내/초과/미확정/재구성으로만 확정
  관문 차단일, 검증 실패일, 비교 불가 확정, 정정(errata_rows 를 시각으로 자름),
  probe_stats, 잡 비정상 종료, 신선도 점검 수, 백필 사건 수, 못 읽은 줄
render(s) -> 사람용 요약
```

백필:

```
backfill(root, logs, force)
  이미 backfill 사건이 있고 force 아니면 1
  backfill_from_cron_log(각 log)   : "생성 시작" 이 열고 "완료 —"/"바꿔 끼웠다"/"게시했지만 검증에 걸렸다" 가 닫음,
                                     "수집 미완 — 게시하지 않는다" 는 incomplete
  backfill_from_markers(root)      : REBUILT/FINAL/INCOMPLETE/VERIFY_FAILED 표시 파일, .archive 폴더
  ts 순 정렬 -> append_event 하나씩
```

입력: 원장 파일들, `cron.log`(KST 벽시계 `[YYYY-MM-DD HH:MM:SS] 메시지`), 기준일 폴더의 표시 파일 첫 줄 또는 mtime, `.archive/` 이름, `scripts/krx_calendar.py` 의 `trading_days`. 출력: 원장 줄, stdout(통계·정정·백필 요약), 종료코드.

## 호출 관계

- 읽는 쪽(import): `scripts/trust_page.py`(`importlib` 로 같은 폴더 파일을 읽는다), `scripts/freshness_check.py`(`sys.path` 에 `scripts/` 를 넣고 import).
- 쓰는 쪽: `scripts/freshness_check.py` 의 `append_event`(`freshness` 사건), 셸 작성자는 `scripts/_ledger.sh` 를 쓴다(같은 회전 규칙의 셸판).
- CLI: 사람이 `uv run python scripts/ops_ledger.py [--days 90 --json | --errata | --backfill]`. `scripts/trust_page.py` 의 정정 출처 문구가 `ops_ledger.py --errata` 를 가리킨다.
- 시험: `tests/test_ops_ledger.py`(원장 자체·회전·통계·백필·SLO 점검, `scripts/daily_report.sh` 의 트랩까지), `tests/test_trust_page.py`(원장 기반 SLO 카드·정정·첫 게시).
- 이 파일이 부르는 것: `scripts/krx_calendar.py`(`trading_days`).

## 불변식·단위·경계

- **절대 자르지 않는다.** 상한을 넘으면 다음 번호 파일로 이어 쓰고, 읽기는 번호 순으로 잇는다. 번호가 빠지면(예: `.2` 없이 `.3`) 그 뒤는 읽지 않는다 — 셸판도 같은 규칙이다.
- 한 줄 = 한 사건 = `write` 한 번(O_APPEND). 동시 기록이 섞이지 않는다. 회전 직전 줄은 파일 경계와 시각이 어긋날 수 있어 통계는 `ts` 로 다시 줄 세운다.
- 시각은 aware datetime 으로만 비교한다. `ts` 에 시간대가 없으면 UTC 로 본다. SLO 기한은 KST 벽시계로 만든다.
- 준시성의 분모는 거래일 달력이다. 원장에 나온 날로 세면 크론이 안 돈 날이 분모에서 빠진다. 달력 밖인데 게시가 있는 날도 센다.
- 첫 게시는 모드를 묻지 않는다(관문에 막힌 날의 첫 게시가 다음날 08:25 확정 모드일 수 있다). 다만 원장 도입 전 날의 재구성과 표시 파일 복원은 첫 게시로 믿지 않는다.
- 확정 확인은 확정 모드의 실행뿐이다. 재구성은 `final=true` 여도 확정 시각으로 세지 않는다(`rebuilt_only` 로 따로 센다).
- 관문 도입(`GATE_SINCE`) 전의 백필 게시는 관문 결과가 없다(`gate: null` + `gate_note`). 예전 코드가 `gate: "pass"` 로 넣은 줄은 고쳐 쓰지 않고 읽을 때 푼다.
- 프로브 공백: 연이은 프로브 사이 450초 초과를 공백으로, 빈 칸 수는 `round(간격/300) - 1`. 첫 표본 앞은 공백이 아니라 "재지 않은 구간" 이다. 마지막 표본 → 지금도 간격에 넣는다.
- 정정: 같은 기준일의 두 번째 게시부터, `payload_sha` 가 같으면 싣지 않고 어느 쪽이든 해시가 없으면 "모른다" 로 싣는다. 첫 확정의 `diff > 0` 은 "확정 정정". `diff` 가 null 이면 "비교 불가" 로 따로 센다.

## 오류 처리와 종료 코드

| 상황 | 결과 |
|---|---|
| 통계·정정·백필 정상 | 0 |
| 백필 사건이 이미 있음(`--force` 없음) | 1 |
| `append_event` 실패 | stderr 한 줄, `False`(예외 없음) |
| 원장 파일 읽기 실패·못 읽는 줄 | 건너뛰고 `broken` 에 기록, 통계에 개수 표시 |
| `--now` 를 못 읽음 | 지금 시각으로 조용히 대체(심층 리뷰 4) |
| 표시 파일 시각을 못 읽음 | mtime, 그것도 안 되면 지금 시각(`ts_source` 에 출처) |

## 심층 리뷰

1. **[Low] `backfill_from_markers` — `.archive` 의 `<기준일>-provisional` 꼴을 모른다.** `.archive` 항목은 정규식 `^(\d{4}-\d{2}-\d{2})\.(\d{14})$` 에 맞으면 보관 사건, 아니면 **하위의 날짜 폴더**만 본다. `<기준일>-provisional` 폴더는 둘 다 아니라(하위에 날짜 폴더가 없다) 사건이 생기지 않는다. 같은 `.archive` 를 읽는 `scripts/trust_page.py` 의 `archive_dirs` 는 세 꼴(`<기준일>-provisional`·`<기준일>.<시각>`·`<묶음>/<기준일>`)을 모두 센다. 그 꼴로 보관된 옛 게시본은 백필 원장의 정정 목록(`errata_rows`)에서 빠지고, 페이지는 원장을 정본으로 쓰므로 정정 수가 적게 나온다. 제안: 보관 폴더 판별을 한 함수로 두고 두 모듈이 함께 쓴다.

2. **[Low] 상한 설정이 셸과 어긋날 수 있다.** 셸판은 `SF_LEDGER_MAX_BYTES` 환경 변수로 상한을 바꿀 수 있지만 이 모듈의 `MAX_BYTES` 는 고정이다. 상한을 바꾼 환경(시험·작은 디스크)에서는 셸이 새 번호 파일을 시작하는 시점과 파이썬이 시작하는 시점이 다르다. 둘 다 "마지막 파일" 에 쓰므로 읽기 결과는 같지만, 한 파일이 상한을 크게 넘을 수 있다. 제안: 같은 환경 변수를 여기서도 읽는다.

3. **[Low] 원장 전체를 메모리에 올린다.** `iter_events` 는 파일마다 `read_text` 로 통째로 읽고, `stats`·`errata_rows` 는 전 사건 목록을 받는다. 50MB 연속 파일이 쌓이면 읽는 쪽(배치의 `trust_page`, 20:30 점검 — 후자는 세 번 읽는다)이 그만큼 느려진다. 제안: 줄 단위로 읽고, 통계 창 밖 사건을 일찍 거른다(정정은 전 기간이 필요하므로 게시·보관 사건만 남긴다).

4. **[Low] `main --now` — 못 읽는 값이 조용히 지금 시각이 된다.** `parse_ts` 가 `None` 을 돌려주면 `stats(now=None)` 이 지금 시각을 쓴다. 시험용 옵션의 오타가 다른 창의 통계를 그대로 내 원인을 찾기 어렵다. 제안: 못 읽으면 2 로 끝낸다.

5. **[Info] 백필 시각은 머신 로컬 시각이 KST 라는 전제다.** `_kst_iso` 는 `cron.log` 줄과 `.archive/<기준일>.<14자리>` 이름을 KST 로 읽는다. `scripts/daily_report.sh` 는 그 줄과 이름을 `date`(로컬 시간대)로 만든다(REBUILT.txt 첫 줄만 `TZ=Asia/Seoul` 을 명시). 크론 시각 자체가 로컬=KST 전제라 같은 가정이지만, 머신 시간대가 바뀌면 백필 시각이 9시간 밀린다. 제안: 셸 쪽에서 `TZ=Asia/Seoul` 을 명시한다.

6. **[Info] `null_asof_errors` 는 사건 시각의 KST 날짜로 묶는다.** 다음날 08:20 확정 모드가 DB 끊김으로 기준일을 못 읽으면 그 실패는 전 거래일이 아니라 실행 당일에 묶인다. `freshness_check.check_slo(prev)` 의 "원장에 실행 기록이 없다" 판정에서 그 실패가 전 거래일의 흔적으로 보이지 않는다. 판정 결과(75)는 같지만 문구의 이유가 달라진다.

7. **[Info] `final_diff_unknown` 은 호출자가 `asof` 를 걸러 준다는 전제다.** `e["asof"]` 를 대괄호로 집는다. `stats` 는 `DATE_RE` 로 거른 목록만 넘기므로 지금은 안전하다.

동시성: `append_event` 는 O_APPEND 한 번 쓰기라 셸 작성자와 섞이지 않는다. 회전 경계에서 두 작성자가 동시에 새 번호를 고르면 같은 번호를 고르므로 문제없다 — 깨끗하다.

정정 목록 논리: 같은 기준일 사건을 시각순으로 놓고 재구성·보관은 백필 복원끼리 300초 안이면 한 줄로 묶는다. 첫 확정은 한 번만 "확정 정정" 후보가 되고, 그 뒤 게시는 해시로 가른다 — 머리말의 규칙과 코드가 일치한다.

## 테스트 커버리지

`tests/test_ops_ledger.py` 가 이 파일을 `importlib` 로 읽는다. 머리말에 따르면 원장 자체(섞이지 않는 동시 기록, 자르지 않는 회전, 실패해도 리포트를 안 죽임)와 통계·SLO 판정·백필을 본다. 시각은 모두 시간대를 박은 ISO 문자열로 넣어 머신 시간대에 기대지 않는다. `tests/test_trust_page.py` 는 원장 기반 SLO 카드(제때·늦음·기록 없음·목표 내·미확정·관문 차단·검증 실패·프로브 응답률), 원장 정정, 첫 게시 순서를 본다.

이 리뷰는 `tests/test_ops_ledger.py` 의 머리 부분만 읽었다. 확인하지 못한 경우(시험 추가 후보):

- `.archive/<기준일>-provisional` 꼴의 백필(심층 리뷰 1).
- `SF_LEDGER_MAX_BYTES` 를 바꿨을 때 셸·파이썬 회전 시점(심층 리뷰 2).
- `--now` 오입력(심층 리뷰 4).

## 개선 제안

1. 보관 폴더 판별 함수를 `scripts/trust_page.py` 와 공유해 세 꼴을 모두 백필한다.
2. 상한을 `SF_LEDGER_MAX_BYTES` 로 셸과 맞춘다.
3. 읽기를 줄 단위·창 단위로 줄여 원장이 커져도 점검이 느려지지 않게 한다.
4. `--now` 오입력을 오류로 처리한다.
5. 셸 쪽 시각 표기에 `TZ=Asia/Seoul` 을 명시해 백필의 KST 가정을 코드로 못박는다.
