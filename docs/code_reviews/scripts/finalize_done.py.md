# scripts/finalize_done.py

역할 — 어떤 기준일의 **확정치가 DB 에 들어왔는지**를 같은 머신의 Airflow 작업 기록으로 판정한다. 일일 리포트는 그날 저녁 잠정치로 지어지고, 확정치는 다음날 새벽 quant-airflow 의 `daily_finalize` DAG 가 `sector_index`·`supply_demand`·`daily_bars`·`daily_bars_adjusted` 에 덮는다. DB 에는 "확정했다" 는 표시가 없으므로, 이 스크립트가 세 태스크(`TASKS`)의 마지막 시도 기록이 성공으로 끝났고, 기준일 다음날 이후에 끝났고, 그 시도의 수집 창이 기준일을 덮고, 종목 실패율이 문턱 안인지를 본다. 확인이 되면 0, 아니면 1 과 이유 한 줄. `scripts/daily_report.sh` 의 확정 모드(08:20·10:20)와 재구성 모드가 이 결과로 `--final`·`FINAL.txt` 를 붙일지 정한다. 잠정이라고 적힌 리포트가 틀린 확정보다 낫다는 것이 판정 방향의 원칙이다.

## 공개 인터페이스

### CLI (`main(argv=None) -> int`)

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--asof YYYY-MM-DD` | (필수) | 확인할 기준일 |
| `--logs DIR` | 환경 `KR_QUANT_AIRFLOW_LOGS`, 없으면 `DEFAULT_LOGS`(사용자 홈 아래 quant-airflow 의 logs) | Airflow 로그 루트 |

표준 출력에 `[확정치] <이유>` 한 줄, 종료코드 0(확정 확인) 또는 1(확인 안 됨).

### 상수

- `KST` — UTC+9.
- `TASKS = ("finalize_sector", "finalize_both", "rebuild_adjusted")` — 리포트가 읽는 표를 덮는 태스크.
- `OK_LINE = "Task exited with return code 0"` — 성공 표지.
- `FAIL_TASKS = ("finalize_sector", "finalize_both")` — 완료 줄의 `fail=` 을 읽는 태스크.
- `FAIL_RATE_MAX = 0.01` — 종목 실패율 문턱.
- `_DONE_LINE` — `완료: done=N( skip=N)? fail=N` 정규식.
- `WINDOW_DAYS = 3` — 수집기 창(달력 일, `date.today() − 3일` 이상 포함).
- `COLLECTOR_TZ = UTC` — 수집기의 `date.today()` 가 도는 시간대(Airflow 컨테이너).
- `_STAMP` — 시도 기록 첫 줄의 Airflow 타임스탬프(`[YYYY-MM-DDTHH:MM:SS(.fff)+0000]`) 정규식.
- `DEFAULT_LOGS` — 기본 로그 루트.

### 함수

- `_last_attempt(run_dir, task) -> str | None` — `task_id=<태스크>/attempt=N.log` 중 N 이 가장 큰 파일.
- `run_day(path) -> date` — 그 시도가 돈 날(수집기 시간대). 첫 줄 타임스탬프, 없으면 파일 mtime(UTC).
- `fail_problem(text) -> str | None` — 마지막 완료 줄의 실패율이 문턱을 넘거나 완료 줄이 없으면 이유.
- `finalize_done(logs_root, asof) -> (bool, str)` — 판정 본체.

## 데이터 흐름

### 읽는 것

- 파일 시스템: `<logs>/dag_id=daily_finalize/run_id=*/task_id=<태스크>/attempt=*.log` — 각 파일의 mtime(끝난 때), 첫 줄(돈 날), 본문(성공 줄·완료 줄).
- 환경: `KR_QUANT_AIRFLOW_LOGS`.
- DB·네트워크는 읽지 않는다.

### 처리 순서(`finalize_done`)

```
runs = glob(dag_id=daily_finalize/run_id=*)
  없음 -> (False, "기록이 없다")
day = asof, after = (asof + 1일) 00:00 KST
for run in runs:
    logs = 태스크마다 _last_attempt
    seen 에 시도 기록이 나온 태스크를 모은다
    하나라도 없으면 건너뜀
    ended = min(세 파일 mtime, KST)       # 가장 먼저 끝난 태스크
    ended < after -> 건너뜀               # 기준일 안에 끝난 실행은 그날의 확정이 아니다
    어느 태스크든 day < run_day(p) - 3일 -> late += 1, 건너뜀   # 창 밖
    best = ended 가 가장 늦은 실행
seen 비었음      -> (False, "경로 형식이 바뀌었을 수 있다")
TASKS 중 seen 에 없는 것 -> (False, "태스크 이름이 바뀐 것")
best 없음 & late -> (False, "창이 기준일을 덮지 않는다")
best 없음       -> (False, "아직 안 돌았거나 도는 중")
best 의 세 기록마다:
    OK_LINE 없음 -> (False, "성공으로 끝나지 않았다")
    FAIL_TASKS 면 fail_problem -> (False, "실패가 문턱을 넘었거나 완료 줄이 없다")
-> (True, "<run> <끝난 시각> 확정 완료(...)")
```

### 쓰는 것

- 표준 출력 한 줄. 파일을 쓰지 않는다.

## 호출 관계

부르는 쪽

- `scripts/daily_report.sh`
  - 확정 모드(`KR_QUANT_FINAL=1`)에서 기준일 폴더에 `FINAL.txt` 가 없을 때: 0 이면 확정치로 다시 짓고(`--final`), 1 이면 잠정 리포트가 있으면 그대로 두고 75, 없으면 잠정으로라도 짓고 75.
  - 재구성(`KR_QUANT_ASOF`)에서: 0 이면 확정 의미(`FINAL.txt`), 1 이면 창(`WINDOW_DAYS`)이 지난 날은 `finalize: unverified`, 아니면 잠정(`finalize: pending`)으로 짓고 75. 이때 셸이 파이썬 한 줄로 이 모듈의 `WINDOW_DAYS` 를 읽는다.
- `tests/test_finalize_done.py` — importlib 로 읽어 `finalize_done`·`run_day` 와 상수를 시험한다.
- `tests/test_daily_report_flow.py`·`tests/test_rebuild_history.py` — 가짜 Airflow 기록을 만들어 진짜 이 스크립트를 배치 경로로 태운다. `tests/test_daily_report_flow.py` 는 로그 배치가 바뀐 경우를 하위 프로세스로 직접 부른다.

부르는 것

- 표준 라이브러리(`glob`·`os`·`re`·`datetime`)만.

## 불변식·단위·경계

- **"끝난 때" 는 세 태스크 중 가장 먼저 끝난 것**이다 — 한 태스크라도 기준일 안에 끝났으면 그 실행은 그날의 확정 시도가 아니다.
- **창은 태스크마다** 그 시도가 실제로 돈 날(수집기 시간대 UTC)에서 센다. run_id 의 logical date 는 한 틱 앞이라 쓰지 않는다. 창은 포함 경계다(`day >= run_day − 3일`).
- **마지막 시도만** 본다(재시도가 있으면 가장 큰 attempt 번호).
- **가장 늦게 끝난 덮는 실행 하나만** 판정한다 — 그 실행이 실패했으면 앞선 덮는 실행이 성공했어도 확정이 아니다(보수적).
- 실패율 = `fail / (done + fail)`(skip 은 분모에서 뺀다). `done + fail == 0` 이면 확정이 아니다.
- 시각 처리: 파일 mtime 은 KST 로 바꿔 `after` 와 견주고, 첫 줄 타임스탬프는 오프셋을 읽어 UTC 날짜로 바꾼다. 머신 로컬 시간대에 기대지 않는다(시험이 `time.mktime`·`localtime` 사용을 금한다).

## 오류 처리와 종료 코드

- 0 = 확정 확인, 1 = 확인 안 됨(이유를 찍는다).
- `run_day` 는 첫 줄을 못 읽으면(`OSError`) mtime 으로 넘어간다. 그러나 판정 마지막의 본문 읽기(`open(path)`)와 `os.path.getmtime` 은 예외를 잡지 않는다 — 권한 오류·경합으로 파일이 사라지면 역추적과 함께 1 로 끝난다(아래 심층 리뷰 3).
- 경로 규칙이 바뀐 경우(`seen` 비었음)·태스크 이름이 바뀐 경우를 "아직 안 돌았다" 와 다른 문구로 낸다 — 매일 같은 말로 묻히지 않게.
- 재시도·타임아웃 없음(파일만 읽는다).

## 심층 리뷰

1. **[Medium] `TASKS`·`WINDOW_DAYS`·`_DONE_LINE`·`OK_LINE` — 다른 저장소의 설정을 손으로 복사한 값이고, 한쪽 표류는 "틀린 확정" 방향으로 조용할 수 있다.** 태스크 이름이 바뀌면 `missing` 으로, 완료 줄 형식이 바뀌면 `fail_problem` 으로, 성공 줄이 바뀌면 "성공으로 끝나지 않았다" 로 시끄럽게 실패한다 — 이쪽은 잘 막혀 있다. 그러나 `WINDOW_DAYS` 는 quant-airflow DAG 의 `--days 3`·`--daily-days 3`·`--sd-days 3` 를 옮긴 상수라 저쪽이 창을 줄이면(예: 2일) 이 스크립트는 수집기가 더는 덮지 않는 날도 "창 안" 으로 보고 **확정이라고 판정**한다. 그날 리포트는 `FINAL.txt` 를 달고 확정 모드가 다시는 그 날을 보지 않는다. 또 새 태스크가 리포트가 읽는 표를 덮게 되면(DAG 에 태스크 추가) 이 목록은 그걸 모른다. 제안: 시도 기록에 수집기가 찍는 인자(창 일수)를 읽어 쓰거나, quant-airflow 체크아웃이 옆에 있을 때 DAG 파일의 인자·태스크 목록을 읽어 이 상수와 대조하는 점검을 신선도 점검이나 CI 에 둔다.

2. **[Low] `finalize_done` — 판정이 파일 mtime 에 기댄다.** "끝난 때" 는 로그 파일의 mtime 이다. 로그를 복사·복원·압축 재작성하면 mtime 이 바뀐다. 창 검사는 첫 줄 타임스탬프로 하므로 오래된 실행이 새 실행처럼 보여도 창 밖이면 걸러지지만, 기준일 당일(창 안)에 끝난 실행의 mtime 이 다음날로 바뀌면 그 실행이 확정 시도로 인정될 수 있다. 실패 장면: 그날 저녁 손으로 돌린 `daily_finalize` 의 로그를 다음날 아침 정리 스크립트가 다시 쓰면 잠정 시점의 실행을 확정으로 받는다. 제안: "끝난 때" 도 기록 본문의 마지막 Airflow 타임스탬프에서 읽고, mtime 은 없을 때만 쓴다(`run_day` 와 같은 방식).

3. **[Low] `main` — 내부 오류와 "확인 안 됨" 이 같은 종료코드(1)다.** 본문 읽기에서 `PermissionError` 같은 예외가 나면 파이썬이 1 로 끝나고, `daily_report.sh` 는 이를 "확정치를 확인하지 못했다" 로 받아 잠정 리포트를 두고 75(경고)로 끝난다. 알림 꼬리에 역추적이 실리므로 사람이 보면 알 수 있지만, 경고 등급이라 묻힐 수 있다. 제안: 예상 못 한 예외는 2 로 끝내고, 셸이 2 를 오류(1)로 올리게 한다.

4. **[Info] 보수적 선택** — 가장 늦게 끝난 덮는 실행만 판정하므로, 성공한 확정 뒤에 손으로 돌린 재실행이 실패하면 그날은 확정이 아니게 된다. 실패한 재실행이 이미 덮은 값을 일부 바꿨을 수 있으니 맞는 방향이다. 이유 문구가 그 실행 이름을 적으므로 진단도 된다.

5. **[Info] 성능** — 실행마다 태스크 셋의 `glob` 을 부르고 첫 줄만 읽으므로, 로그 보존 기간(수백 실행) 안에서는 밀리초 단위다. 판정 대상 실행의 세 파일만 통째로 읽는다.

6. **[Info] 깨끗한 면** — 파일만 읽고 아무것도 쓰지 않는다. 시간대를 오프셋째 다루고 로컬 시간대에 기대지 않는다. 경로 규칙 변경·태스크 이름 변경·완료 줄 형식 변경을 각각 다른 문구로 드러낸다.

## 테스트 커버리지

`tests/test_finalize_done.py` 가 판정의 모서리를 덮는다.

- `test_saturday_run_finalizes_friday` — 토요일 KST 실행(UTC 금요일)이 금요일을 덮는다.
- `test_tuesday_run_finalizes_monday_though_its_run_id_says_saturday` — run_id 의 logical date 가 아니라 실제 돈 날로 창을 센다.
- `test_a_later_run_whose_window_misses_the_day_is_not_its_finalize` — 열흘 뒤 실행은 그날의 확정이 아니다.
- `test_the_covering_run_is_judged_not_the_newest` — 덮는 실행이 실패했으면 뒤의 창 밖 성공으로 대신하지 않는다.
- `test_window_edge_is_inclusive` — 창 첫날 포함, 그 앞날 제외.
- `test_a_run_counts_only_once_every_task_ended_after_the_day` — 한 태스크라도 기준일 안에 끝났으면 인정하지 않는다.
- `test_the_worst_failure_count_seen_in_24_runs_is_still_final`·`test_exit_code_zero_with_too_many_failures_is_not_final`(두 태스크) — 실패율 문턱 양쪽.
- `test_a_log_without_the_completion_line_is_named_not_passed` — 완료 줄 없음.
- `test_run_day_falls_back_to_file_time_without_a_stamp` — 타임스탬프가 없으면 mtime 의 UTC 날짜.
- `test_no_test_reads_the_machine_timezone` — 시험 전체에서 로컬 시간대 함수 사용을 금한다.

배치 경로는 `tests/test_daily_report_flow.py`(확정 모드 성공·미확인 75·태스크 누락·로그 배치 변경 문구·기준일 전에 끝난 실행 불인정·재구성의 verified/pending/unverified)와 `tests/test_rebuild_history.py` 가 본다.

빈 곳

- 본문 읽기 예외(심층 리뷰 3)와 mtime 이 바뀐 로그(2)를 보는 시험이 없다.
- 여러 attempt 가 있을 때 가장 큰 번호를 고르는지(`_last_attempt`)를 직접 보는 시험은 이 리뷰에서 찾지 못했다.

## 개선 제안

1. 수집 창·태스크 목록을 quant-airflow 쪽 정의와 대조하는 점검을 둔다(옆 체크아웃이 있을 때).
2. "끝난 때" 를 기록 본문의 마지막 타임스탬프로 잡는다.
3. 예상 못 한 예외를 2 로 구분해 배치가 오류로 올리게 한다.
4. `_last_attempt` 의 다중 시도 선택을 시험으로 못박는다.
