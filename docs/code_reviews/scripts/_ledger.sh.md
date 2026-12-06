# scripts/_ledger.sh

역할 — 운영 사건 원장(`reports/events.jsonl`)에 셸에서 한 줄을 덧붙이는 공용 함수 모음이다. 혼자 실행하지 않고 `scripts/daily_report.sh`·`scripts/cron_run.sh`·`scripts/serve.sh` 가 `source` 한다. 형식·회전 규칙·읽기·통계의 정본은 `scripts/ops_ledger.py` 머리말이고 이 파일은 그 셸판이다. 규칙 셋을 지킨다: 한 사건 = 한 줄을 `>>`(O_APPEND)에 `printf` 한 번으로 쓴다, 절대 자르지 않고 상한을 넘으면 `events.jsonl.2`·`.3` … 으로 이어 쓴다, 기록 실패는 리포트·점검을 멈추지 않는다(stderr 한 줄, 늘 0).

## 공개 인터페이스

| 이름 | 뜻 |
|---|---|
| `SF_LEDGER_MAX_BYTES` | 연속 파일 상한(기본 50 MiB). 환경 변수로 바꿀 수 있다 |
| `sf_ledger_file <root>` | 지금 덧붙일 파일 경로를 stdout 으로 — 가장 높은 연속 파일, 그것이 상한 이상이면 다음 번호 |
| `sf_event_append <root> <json 한 줄>` | 한 줄 덧붙이기. 실패하면 stderr 한 줄, 늘 0 |
| `sf_q <값>` | 값이 있으면 `"값"`, 비었으면 `null` — 이스케이프 없음 |

## 데이터 흐름

```
sf_event_append root line
  f = sf_ledger_file root  (실패하면 root/events.jsonl)
      cur = events.jsonl, next = events.jsonl.2
      next 가 있는 동안 cur=next, next=번호+1
      cur 가 있고 크기(stat -c %s) >= 상한 -> cur = next
  printf '%s\n' line >> f   (stderr 숨김)
  실패 -> stderr: [시각] [원장] 기록하지 못했다(f) ... docs/runbook.md
  return 0
```

입력: 원장 폴더의 파일 존재·크기. 출력: 원장 파일 한 줄, 실패 시 stderr 한 줄.

## 호출 관계

- `scripts/daily_report.sh` — EXIT 트랩 `_dr_event` 가 `report` 사건을 쓴다. 값은 `sf_q` 로 감싼 기준일·게이트·검증·`payload_sha`·`commit`, 숫자 필드는 그대로. 헬퍼가 없는 부분 사본에서는 빈 함수로 대체한다(`declare -F sf_event_append || …`).
- `scripts/cron_run.sh` — 잡이 끝날 때 `job` 사건(`job`·`rc`·`duration_s`). 이름의 따옴표·역슬래시는 떼고 싣는다. 원장 루트는 `$REPO/reports` 고정.
- `scripts/serve.sh` — 5분 프로브마다 `probe` 사건(`status` 숫자 또는 `null`, `ok`).
- 읽는 쪽: `scripts/ops_ledger.py`(`iter_events`), 그 위의 `scripts/trust_page.py`·`scripts/freshness_check.py`.
- 시험: `tests/test_ops_ledger.py`(머리말: 섞이지 않는 동시 기록·자르지 않는 회전·실패해도 리포트를 안 죽임). `scripts/daily_report.sh` 의 트랩 주석도 이 시험을 가리킨다.

## 불변식·단위·경계

- 값에 따옴표·역슬래시가 없다는 전제(머리말). 이 레포가 만든 날짜·숫자·열거형·sha 만 싣는다. 자유 문장은 파이썬 `ops_ledger.append_event`(`json.dumps`)로 쓴다.
- 짧은 줄(약 4KB 미만)은 `printf` 한 번이 `write` 하나로 나가 동시 기록이 섞이지 않는다는 전제. 실제 줄은 수백 바이트다.
- 회전 규칙은 파이썬 `ops_ledger.append_path` 와 같다: 마지막 연속 파일이 상한 이상이면 다음 번호. `.1` 은 쓰지 않는다(cron.log 의 회전 사본 `.1` 과 헷갈리지 않게).
- 번호 사이가 빠지면 그 뒤 파일은 보지 않는다(파이썬 읽기도 같다).
- 시각은 호출자가 `date -u +%FT%TZ`(UTC)로 넣는다.

## 오류 처리와 종료 코드

`sf_event_append` 는 무슨 일이 있어도 0 을 돌려준다. 기록 실패(디스크·권한·폴더 없음)는 stderr 한 줄이고, 그 공백은 읽는 쪽이 잡는다 — `freshness_check.check_slo`·`check_ledger_today` 가 75(원장 공백)로 알린다. `sf_ledger_file` 의 `stat` 실패는 크기 0 으로 본다(회전하지 않음).

## 심층 리뷰

1. **[Low] `sf_q` — 이스케이프가 없어 호출자의 전제가 깨지면 줄이 JSON 이 아니게 된다.** `scripts/daily_report.sh` 는 `commit` 에 `${KR_QUANT_CODE_REV:-$(git rev-parse HEAD)}` 를 싣는다. 환경 변수로 들어온 값에 `"`·`\`·제어 문자가 섞이면 그 줄은 JSON 으로 읽히지 않아 `iter_events` 가 `broken` 으로 세고, 그 실행(게시·확정)이 통계에서 통째로 빠진다 — 미게시로 잘못 셀 수 있다. 제안: `sf_q` 가 `"`·`\` 와 제어 문자를 떼거나(`cron_run.sh` 가 이름에 하듯), 허용 문자(영숫자·`-`·`:`·`.`)가 아니면 `null` 을 싣고 stderr 에 적는다.

2. **[Low] 상한 환경 변수가 파이썬과 공유되지 않는다.** `SF_LEDGER_MAX_BYTES` 는 셸만 읽는다(`scripts/ops_ledger.py` 의 `MAX_BYTES` 는 고정). 상한을 바꾼 환경에서는 두 작성자가 새 파일을 여는 시점이 다르다. 읽기 결과는 같고 파일 하나가 커질 뿐이다. 제안: 파이썬도 같은 변수를 읽는다.

3. **[Info] `stat -c %s` 는 GNU 전용이다.** BSD/macOS 에서는 실패해 0 으로 보고 회전하지 않는다. 운영은 리눅스라 수용할 만하다.

4. **[Info] 원장 루트가 작성자마다 다를 수 있다.** `scripts/daily_report.sh` 는 `$OUT_ROOT`(`KR_QUANT_REPORTS` 로 바꿀 수 있다)에, `scripts/cron_run.sh`·`scripts/serve.sh` 는 `$REPO/reports` 에 쓴다. `KR_QUANT_REPORTS` 를 다른 곳으로 둔 설치에서는 `report` 사건과 `job`·`probe` 사건이 다른 원장으로 갈린다. 이 파일의 결함은 아니지만 이 헬퍼의 계약(루트를 인자로 받는다)을 쓰는 쪽이 맞춰야 한다.

5. **[Info] fsync 없음.** 정전 직후 마지막 줄이 사라질 수 있다. 원장은 운영 통계용이라 수용할 만하다.

동시성: 한 줄 쓰기는 O_APPEND 한 번이라 섞이지 않는다. 회전 경계에서 두 작성자가 같은 다음 번호를 고르는 것도 무해하다 — 깨끗하다.

## 테스트 커버리지

`tests/test_ops_ledger.py` 의 머리말이 "섞이지 않는 동시 기록, 자르지 않는 회전, 실패해도 리포트를 안 죽임" 을 본다고 밝힌다. 이 리뷰는 시험 본문을 끝까지 읽지 않았으므로 셸 함수별 대조는 하지 못했다. 확인하지 못한 경우: 따옴표가 섞인 `commit` 값(심층 리뷰 1), `SF_LEDGER_MAX_BYTES` 와 파이썬 상한의 어긋남(심층 리뷰 2).

## 개선 제안

1. `sf_q` 에 최소한의 문자 거르기를 넣고, 걸러진 값이 있으면 stderr 에 적는다.
2. 상한 환경 변수를 파이썬과 공유한다.
3. 원장 루트를 작성자들이 같은 규칙(`KR_QUANT_REPORTS` 우선)으로 고르게 한다.
