# scripts/serve.sh

역할 — 리포트 웹 서버(`scripts/serve_reports.py`)를 "안 떠 있으면 띄우고, 떠 있는데 대답이 없으면 끄고 다시 띄우는" 감시 셸이다. 크론이 5분마다 `scripts/cron_run.sh` 로 감싸 부른다(`deploy/crontab.simnode`). 서버의 생존은 `reports/.serve.lock` 에 대한 `flock` 으로 판단하고, 잠금이 잡혀 있으면 `/healthz` 를 5초 안에 물어 200 이면 그대로 둔다. 대답이 없거나 200 이 아니면 서버가 적어 둔 `reports/.serve.pid` 를 확인한 뒤 TERM → 5초 → KILL 로 끄고 새로 띄운다. 매 프로브를 운영 사건 원장(`reports/events.jsonl`)에 한 줄 남겨 SLO 의 "5분 프로브 200" 을 셀 수 있게 한다. 주소는 Tailscale IPv4 에만 묶는다.

## 공개 인터페이스

인자 없음. 환경 변수:

| 변수 | 뜻 |
|---|---|
| `SECTOR_FLOW_PORT` | 포트(기본 8765) |
| `SECTOR_FLOW_HOST` | 묶을 주소(기본 `tailscale ip -4` 의 첫 줄) |
| `SECTOR_FLOW_ALERT` | 알림 스크립트(기본 `$REPO/../quant-airflow/scripts/alert.sh`) |

상수·파일: `LOCK=$REPO/reports/.serve.lock`, `MISSES=$REPO/reports/.serve.misses`(기동 실패 연속 횟수, `serve_reports.soft_fail` 이 씀), `RESTARTS=$REPO/reports/.serve.restarts`(재시작 연속 횟수), `RESTART_ALERT_EVERY=12`(`serve_reports.SOFT_FAIL_ALERT_EVERY` 와 같은 1시간), `$REPO/reports/.serve.pid`(서버가 씀).

## 데이터 흐름

```
REPO, PORT, HOST 정하기 -> mkdir reports
HOST 가 비었다
  flock 있고 잠금이 잡혀 있다 -> "서버는 떠 있다" 출력, 0
  아니면 -> exec serve_reports.py --soft-fail "Tailscale 주소가 없다"   (0, 12회마다 1)
잠금이 잡혀 있다(서버가 떠 있다)
  curl 없음 -> 0
  curl -m 5 http://HOST:PORT/healthz -> 본문 + 상태 코드
  _ledger.sh 가 있으면 probe 사건 한 줄(status 는 숫자 또는 null, ok 는 200 여부)
  200 -> .serve.restarts·.serve.misses 지우고 0
  아니면 이유 만들기(HTTP 코드+본문 앞 300자 / 무응답 첫 줄)
  .serve.pid 읽기 -> /proc/PID/cmdline 에 serve_reports.py 가 없으면
      exec serve_reports.py --soft-fail "누구인지 몰라 못 끈다"
  .serve.restarts += 1
  연속 1회째 또는 12의 배수 -> alert.sh warn (이유·확인 명령 포함)
  kill PID, 0.5초 x 10 기다림, 살아 있으면 kill -9
exec flock -w 10 -E 0 LOCK python3 serve_reports.py --root reports --host HOST --port PORT
```

입력: `tailscale ip -4`, `/healthz` 응답, `.serve.pid`, `/proc/<pid>/cmdline`, `.serve.restarts`.
출력: stdout 줄(크론이 `reports/serve.log` 로 보냄), 원장 `probe` 사건, `.serve.restarts`, 알림(alert.sh), 서버 프로세스. 종료코드는 아래 표.

## 호출 관계

- 호출하는 쪽: `deploy/crontab.simnode` 의 `*/5` 줄 — `SECTOR_FLOW_KILL_STREAK=…/.serve.restarts scripts/cron_run.sh sector-flow-web -- scripts/serve.sh >> reports/serve.log 2>&1`. `scripts/cron_run.sh` 는 서버가 KILL 로 끝나 137 이 나면 `.serve.restarts` 의 연속 횟수로 알림을 같은 박자(첫 회·12회마다)로 솎는다.
- 이 파일이 부르는 것: `scripts/serve_reports.py`(서버·`--soft-fail`), `scripts/_ledger.sh`(`sf_event_append`), `tailscale`, `flock`, `curl`, `alert.sh`.
- 원장의 `probe` 사건은 `scripts/ops_ledger.py` 의 `probe_stats`·`stats` 와 `scripts/freshness_check.py` 의 `check_probes`(60분 공백 경고), `scripts/trust_page.py` 의 SLO 카드가 읽는다.
- 시험: `tests/test_serve_reports.py` 의 `serve.sh` 절(임시 레포 사본에서 진짜 셸로 돈다).

## 불변식·단위·경계

- 서버가 떠 있다는 판단은 오직 잠금이다. 잠금은 `exec flock … python3 serve_reports.py` 의 `flock` 래퍼가 쥔다. 그래서 래퍼의 pid 가 아니라 서버가 스스로 적은 `.serve.pid` 로 끌 대상을 찾는다.
- curl 이 닿지 못하면 `%{http_code}` 는 `000` 이다. JSON 숫자가 아니므로 원장에는 `null` 로 적는다(그대로 쓰면 읽는 쪽이 줄째 버려 실패가 사라졌다).
- 알림 박자: 연속 1회째와 12의 배수(5분 × 12 = 1시간). 200 을 한 번 받으면 두 연속 횟수 모두 지운다.
- 프로브 줄은 잠금이 잡혀 있을 때만 남는다. 서버가 내려가 있던 주기는 줄 자체가 없고, 그 공백이 곧 재기동 주기다(`docs/slo.md` 의 응답률 정의).
- `flock -w 10 -E 0` — 방금 끈 서버의 래퍼가 잠금을 놓을 때까지 10초 기다리고, 그 사이 다른 실행이 띄웠으면(충돌) 0 으로 끝난다.
- 시각은 로그 표시용 `date '+%F %T'`(로컬)와 원장용 `date -u +%FT%TZ`(UTC)를 쓴다.

## 오류 처리와 종료 코드

| 상황 | 종료코드 |
|---|---|
| 서버가 떠 있고 200 | 0 |
| 주소를 못 읽었지만 잠금이 잡혀 있다 | 0 |
| 주소 없음·포트 점유·대상 모름 | `serve_reports.py --soft-fail` 의 값 — 0, 연속 12의 배수일 때 1 |
| curl 없음(잠금 잡힘) | 0 — 예전처럼 잠금만 본다 |
| 새로 띄운 서버가 끝남 | 서버의 종료코드(정상·SIGTERM 0, 재배포 0, 예외 1) |
| 잠금 대기 10초 초과·충돌 | 0(`-E 0`) |

`set -u` 만 켜고 `-e` 는 켜지 않는다 — `kill` 실패·`cat` 실패를 이어 가기 위해서다. 알림 스크립트는 늘 0 이라 재시작을 막지 않는다(`|| true`).

## 심층 리뷰

1. **[Medium] 끌 대상 확인이 약하다 — 명령줄에 `serve_reports.py` 가 있는지만 본다.** `.serve.pid` 는 어느 `serve_reports.py` 인스턴스든 뜰 때 자기 `--root` 에 쓴다(`scripts/serve_reports.py` 리뷰 1). 운영 체크아웃에서 기본 루트로 손 서버를 하나 더 띄우면(기본 주소 127.0.0.1 이라 Tailscale 주소의 크론 서버와 바인드가 겹치지 않는다) pid 파일이 그 손 서버로 바뀐다. 크론 서버가 멈춘 날 이 셸은 손 서버를 끄고, 멈춘 서버는 잠금을 쥔 채 남아 마지막 `exec flock -w 10 -E 0` 이 0 으로 끝난다 — 그 주기에는 재기동도 실패 알림도 없고(재시작 알림은 엉뚱한 pid 로 이미 나감), 다음 주기부터는 죽은 pid 라 `--soft-fail` 로 세어 1시간 뒤에야 알린다. 제안: `/proc/$PID/cmdline` 에서 `--root "$REPO/reports"` 와 `--port "$PORT"` 까지 대조하거나, 서버가 pid 파일에 host:port 를 함께 적고 여기서 맞춘다. 잠금 쥔 프로세스를 직접 찾는 방법(`/proc/locks` 의 inode 대조)도 있다.

2. **[Low] `flock` 존재 검사가 한 분기에만 있다.** 주소가 빈 분기는 `command -v flock` 을 확인하지만 본 분기 `if ! flock -n "$LOCK" true` 는 확인하지 않는다. `flock` 이 없으면 127 이 `!` 로 참이 되어 "떠 있다" 분기로 가 curl 로 묻고, 대답이 없으면 pid 파일 대상을 찾다 soft-fail 하거나, 마지막 `exec flock` 이 127 로 끝난다. util-linux 기본 도구라 실제 위험은 낮다. 제안: 머리에서 한 번 확인하고 없으면 이유를 적고 끝낸다.

3. **[Low] 재시작 알림의 pid 와 실제 끈 대상.** 알림은 `kill` 전에 보낸다. 끄기가 실패해도(권한·이미 죽음) 알림은 "끄고 다시 띄운다" 라고 말한다. 그 뒤 `exec flock -w 10` 이 잠금을 못 얻으면 0 으로 끝나 알림 내용과 결과가 다르다. 제안: 끈 결과를 확인한 뒤 알리거나, 끄기 실패를 본문에 적는다.

4. **[Info] 주석의 근거 문장.** "리포트는 비공개 레포의 산출물이고" 라고 적혀 있으나 레포는 2026-11-21 에 공개로 바뀌었다. 리포트 폴더(실데이터)는 KRX·키움 이용 범위상 여전히 공개하지 않으므로 결론(Tailscale 에만 묶기)은 맞다. 제안: "리포트는 공개하지 않는 실데이터다" 로 고친다.

5. **[Info] 프로브 줄의 편향.** 프로브는 잠금이 잡혀 있을 때만 기록되므로 응답률은 "떠 있는 동안의 응답률" 이다. 설계 의도이고 `docs/slo.md`·`scripts/ops_ledger.py`(공백 칸 수 `gap_cycles`)·`scripts/freshness_check.py`(60분 공백 경고)가 이를 보완한다.

6. **[Info] 같은 박자 상수의 세 사본.** `RESTART_ALERT_EVERY=12`(여기), `SOFT_FAIL_ALERT_EVERY = 12`(`scripts/serve_reports.py`), `KILL_ALERT_EVERY=12`(`scripts/cron_run.sh`). `tests/test_runbook.py` 가 대조한다(`scripts/cron_run.sh` 주석 근거).

셸 안전성: 변수는 모두 따옴표로 감쌌고, 원장 줄에 들어가는 값은 날짜·숫자·불리언뿐이다(`_PS` 는 세 자리 숫자 또는 `null`). `.serve.restarts` 값은 숫자가 아니면 0 으로 되돌린다 — 깨끗하다.

## 테스트 커버리지

`tests/test_serve_reports.py` 가 임시 레포에 `serve.sh`·`serve_reports.py` 를 복사해 진짜 셸로 돌린다:

- Tailscale 주소가 없을 때 0 으로 끝나고 12번째에 1(`test_serve_sh_does_nothing_without_a_tailscale_address`).
- 대답 없는 서버를 끄고 다시 띄우며 알림 본문에 pid·이유·확인 명령이 있음(`test_serve_sh_restarts_a_server_that_stops_answering`).
- 503 을 무응답과 갈라 알리고 건강해지면 연속 횟수를 지움.
- 재시작 알림이 첫 회와 12회째에만.
- 건강한 서버는 건드리지 않음.

빈 곳:

- `.serve.pid` 가 다른 `serve_reports.py` 를 가리킬 때(심층 리뷰 1).
- `flock` 이 없는 환경(심층 리뷰 2).
- 원장 `probe` 줄의 형식(`status` 가 `null` 로 적히는지)은 이 리뷰가 읽은 시험에서 직접 보이지 않았다. `tests/test_ops_ledger.py` 쪽에서 다룰 수 있으나 확인하지 못했다.

## 개선 제안

1. 끌 대상 확인에 루트·포트를 더한다(또는 잠금 쥔 프로세스를 직접 찾는다).
2. `flock`·`curl` 존재를 머리에서 한 번 확인한다.
3. 끄기 결과를 확인한 뒤 알림을 보낸다.
4. 공개 전환에 맞춰 주석의 근거 문장을 고친다.
