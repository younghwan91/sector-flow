# scripts/freshness_check.sh

역할 — 신선도 점검(`scripts/freshness_check.py`)을 크론 환경에서 부르는 얇은 셸 래퍼다. `scripts/daily_report.sh` 와 같은 공용 머리말(`scripts/_env.sh`)로 uv 를 찾고 `.env` 를 불러온 뒤 `uv run --quiet --extra pg python scripts/freshness_check.py "$@"` 로 `exec` 한다. 하는 일이 하나 더 있다 — `.env` 를 불러오기 **전의** 크론 환경 값 몇 개를 `SF_CRON_<KEY>` 사본으로 넘기고 `SF_CRON_ENV=1` 표지를 단다. 알림 스크립트(quant-airflow `alert.sh`)는 `.env` 를 불러온 환경에서 돌지 않으므로, 파이썬이 alert.sh 와 **같은 값**을 읽게 하려는 장치다. 종료코드는 파이썬 그대로(0 정상 · 75 경고 · 1 오류)다.

## 공개 인터페이스

- 인자: 그대로 파이썬에 넘긴다(`--root`·`--db`·`--today`).
- 내보내는 환경 변수: `SF_CRON_ENV=1`, 그리고 크론 환경에 **정의돼 있으면**(빈 값 포함) `SF_CRON_ALERT_WEBHOOK_URL`·`SF_CRON_HEARTBEAT_URL`·`SF_CRON_SECTOR_FLOW_ALERT`.
- `scripts/_env.sh` 가 정하는 것: `UV`(기본 `command -v uv` 또는 `~/.local/bin/uv`, `KR_QUANT_UV` 로 바꿈), `UVR=("$UV" run --quiet --extra pg)`, `ENV_FILE`(`$REPO/.env` → `$REPO/../quant-airflow/.env` → `~/git/quant-airflow/.env`)과 그 안의 변수.

## 데이터 흐름

```
set -euo pipefail
REPO = 이 파일의 부모의 부모, cd REPO
SF_CRON_ENV=1 내보내기
ALERT_WEBHOOK_URL, HEARTBEAT_URL, SECTOR_FLOW_ALERT 각각
  크론 환경에 정의돼 있으면(${!k+x}) SF_CRON_<k> 로 사본
. scripts/_env.sh
  uv 없음 -> 127 로 끝
  .env 찾기 -> set -a 로 불러오기
  .env 도 KR_QUANT_DB 도 없음 -> 1 로 끝
exec uv run --quiet --extra pg python scripts/freshness_check.py "$@"
```

입력: 크론 환경, `.env` 파일(값을 보지 않고 불러오기만 한다). 출력: 파이썬의 stdout·종료코드(`exec` 라 이 셸의 코드가 곧 파이썬의 코드다).

## 호출 관계

- 호출하는 쪽: `deploy/crontab.simnode` 의 `30 20 * * 1-5` 줄 — `scripts/cron_run.sh sector-flow-fresh -- timeout -k 1m 10m scripts/freshness_check.sh >> reports/cron.log 2>&1`.
- 이 파일이 부르는 것: `scripts/_env.sh`(source), `scripts/freshness_check.py`(exec).
- 사본을 읽는 쪽: `freshness_check.cron_env` — `SF_CRON_ENV` 표지가 있으면 지금 환경이 아니라 `SF_CRON_<KEY>` 만 본다. 정의 안 됐으면 alert.sh 옆 `.env` 의 `^KEY=` 줄(`env_file_value`)로 간다.
- 시험: `tests/test_freshness_check.py` 가 가짜 uv·sqlite·임시 HOME 으로 이 경로를 한 번 태운다(머리말 근거).

## 불변식·단위·경계

- "정의됨" 과 "빈 값" 을 가른다: `${!k+x}` 는 빈 문자열로 정의된 변수도 참이다. alert.sh 가 크론 환경의 빈 값을 그대로 쓰는 동작과 맞추기 위해서다.
- 사본은 `_env.sh` 가 `.env` 를 불러오기 전에 만든다. 이 순서가 바뀌면 `.env` 의 값이 크론 값인 척하게 된다.
- `cd "$REPO"` 뒤 상대 경로 `scripts/freshness_check.py` 를 쓴다.
- `.env` 의 내용은 출력하지 않는다(불러오기만).

## 오류 처리와 종료 코드

| 상황 | 코드 |
|---|---|
| 파이썬 결과 | 0 / 75 / 1(그대로) |
| uv 를 못 찾음 | 127(`_env.sh`) |
| `.env` 도 `KR_QUANT_DB` 도 없음 | 1(`_env.sh`) |
| `set -e` 로 중단된 그 밖의 실패 | 그 명령의 코드 |
| 크론 `timeout 10m` 초과 | 124(`scripts/cron_run.sh` 가 시간 초과로 알림) |

## 심층 리뷰

1. **[Low] 크론 환경 사본 목록에 `SECTOR_FLOW_HEARTBEAT_ONLY` 가 없다.** 파이썬은 `alert_value("SECTOR_FLOW_HEARTBEAT_ONLY", os.environ, alert_sh)` 로 이 값을 읽고, `SF_CRON_ENV` 표지가 있으면 `SF_CRON_SECTOR_FLOW_HEARTBEAT_ONLY` 만 본다. 이 셸이 그 사본을 만들지 않으므로 크론 줄에 적은 `SECTOR_FLOW_HEARTBEAT_ONLY=1` 은 언제나 무시되고 quant-airflow `.env` 의 줄만 효력이 있다. 웹훅 없이 하트비트만 쓰려는 설정이 크론 줄로는 켜지지 않아, 하트비트가 안 나가고 외부 감시가 매일 경보를 낸다. 제안: 루프 목록에 `SECTOR_FLOW_HEARTBEAT_ONLY` 를 더하고, 앞으로 파이썬이 `alert_value` 로 새 키를 읽을 때 이 목록도 함께 바뀌도록 시험으로 묶는다(파이썬 쪽 키 목록을 상수로 두고 셸과 대조).

2. **[Info] 파이썬과 셸의 키 목록이 두 벌이다.** 위 결함의 뿌리다. 파이썬에 `CRON_ENV_KEYS` 같은 상수를 두고 시험이 이 파일의 `for k in …` 줄과 같은지 보게 하면 다시 갈라지지 않는다.

3. **[Info] `uv run` 은 오프라인 표지 없이 돈다.** 배치의 부속 단계는 `UV_OFFLINE=1` 을 주지만 여기는 주지 않는다. 의존성이 바뀐 배포 직후 첫 실행은 동기화가 필요할 수 있고, 그때 네트워크가 없으면 파이썬이 뜨기 전에 끝난다(크론 래퍼가 오류로 알리므로 조용하지는 않다). 지금 구성에서 실제로 문제가 된 기록은 확인하지 못했다.

셸 안전성: `set -euo pipefail`, 변수 따옴표, 간접 확장은 고정 목록에만 쓴다 — 깨끗하다.

## 테스트 커버리지

`tests/test_freshness_check.py` 의 머리말이 "크론 경로(`freshness_check.sh` → `_env.sh` → uv)는 가짜 uv 와 sqlite 로 한 번 태운다" 고 밝힌다. 이 리뷰가 읽은 범위에서는 `SF_CRON_` 사본의 키별 동작(특히 `SECTOR_FLOW_HEARTBEAT_ONLY`)을 겨냥한 검사를 확인하지 못했다.

## 개선 제안

1. 사본 목록에 `SECTOR_FLOW_HEARTBEAT_ONLY` 를 더한다.
2. 키 목록을 파이썬 상수 하나로 두고 시험이 셸 목록과 대조하게 한다(`tests/mutations.toml` 에 변이도).
3. 필요하면 `UV_OFFLINE=1` 을 주고, 동기화가 필요한 날은 배포 단계에서 미리 맞춘다.
