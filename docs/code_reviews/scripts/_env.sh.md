# scripts/_env.sh

역할 — `scripts/daily_report.sh` 와 `scripts/freshness_check.sh` 가 `source` 하는 **공용 머리말**이다. 혼자 돌리지 않는다. 부르는 쪽이 `REPO` 를 정해 둔 상태에서 세 가지를 정한다: uv 실행 파일(`UV`), 파이썬 단계를 부를 명령 배열(`UVR` = `uv run --quiet --extra pg`), 그리고 DB 접속정보가 든 `.env` 를 찾아 그 안의 변수를 내보낸다(`ENV_FILE`). 접속정보 사본을 이 레포에 두지 않는다는 저장소 원칙에 따라, 레포 안 `.env` 가 없으면 quant-airflow 의 정본 `.env` 를 불러 쓴다. 실패하면 이유를 찍고 **부른 스크립트째** 끝낸다(`source` 안의 `exit`).

## 공개 인터페이스

입력(부르는 쪽이 정해 둔다)

- `REPO` — 저장소 루트.
- `KR_QUANT_UV`(선택) — uv 경로를 못박는다.
- `KR_QUANT_DB`(선택) — `.env` 를 하나도 못 찾았을 때만 의미가 있다(아래 불변식 참조).

출력(셸 변수, 부르는 쪽에서 쓴다)

| 이름 | 값 |
|---|---|
| `UV` | `KR_QUANT_UV`, 없으면 PATH 의 `uv`, 없으면 `$HOME/.local/bin/uv` |
| `UVR` | 배열 `("$UV" run --quiet --extra pg)` |
| `ENV_FILE` | 고른 `.env` 경로(없을 수도 있다) |
| `.env` 의 모든 변수 | `set -a` 로 내보낸다(`KR_QUANT_DB`, 알림 웹훅 주소 등) |

종료코드(부른 스크립트를 끝낸다)

| 코드 | 뜻 |
|---|---|
| 127 | uv 를 찾지 못했다 — 설치하거나 `KR_QUANT_UV` 로 지정하라는 안내 |
| 1 | `.env` 후보가 모두 없고 `KR_QUANT_DB` 도 비었다 — `.env.example` 복사와 데모 화면 안내 |

## 데이터 흐름

```
UV = KR_QUANT_UV  또는  command -v uv  또는  $HOME/.local/bin/uv
command -v UV 실패 -> stderr 안내, exit 127
UVR = (UV run --quiet --extra pg)
ENV_FILE 후보 (처음 있는 것):
   1. REPO/.env
   2. REPO/../quant-airflow/.env          (옆자리 정본)
   3. HOME/git/quant-airflow/.env         (작업 공간에는 옆자리가 없다)
ENV_FILE 있음 -> set -a ; . ENV_FILE ; set +a      (셸 코드로 읽는다, 기존 환경을 덮는다)
없음 + KR_QUANT_DB 비었음 -> stderr 안내 두 줄, exit 1
없음 + KR_QUANT_DB 있음 -> 그대로 진행
```

## 호출 관계

부르는 쪽

- `scripts/daily_report.sh` — 맨 앞에서 `source`, 이후 모든 파이썬 단계를 `"${UVR[@]}"` 로 부른다.
- `scripts/freshness_check.sh` — 같은 방식. 크론 줄이 넘긴 값을 `.env` 가 덮지 않게 따로 옮겨 두는 우회가 그쪽에 있다(심층 리뷰 1 참조).
- 시험: `tests/test_daily_report_flow.py`(임시 레포에 복사해 접속정보 없음·uv 없음 안내를 본다), `tests/test_freshness_check.py`.

부르는 것

- `command -v`, `date`, `.`(source). 외부 프로그램은 없다.

## 불변식·단위·경계

- **pg extra 를 늘 명시한다** — `uv run` 은 기본 의존성만 맞추므로, 누가 `uv sync --extra dev` 를 돌려 psycopg2 가 빠져도 실행 시점에 되살아난다(실제로 한 번 배치가 조용히 죽었던 일 때문이다).
- **크론 PATH 대응** — 크론의 PATH 에는 `~/.local/bin` 이 없어 uv 기본 설치 자리를 직접 본다.
- **접속정보 사본 없음** — 레포 `.env` 는 선택이고, 없으면 정본을 읽는다. 작업 공간(워크트리)에서도 정본으로 내려간다.
- **`.env` 가 이긴다** — 파일이 있으면 그 안의 값이 부르는 쪽 환경을 덮는다. `KR_QUANT_DB` 를 환경으로 주는 길은 `.env` 후보가 하나도 없을 때만 통한다.
- 이 파일은 `exit` 로 부른 스크립트를 끝낸다 — `source` 전용이라는 전제다.

## 오류 처리와 종료 코드

- uv 없음은 127(셸 관례의 "명령 없음"), 접속정보 없음은 1 이다. 둘 다 stderr 에 시각과 고칠 방법을 적는다. `scripts/cron_run.sh` 가 이 출력 꼬리를 알림으로 보낸다.
- `.env` 의 문법 오류는 셸 오류로 나타난다. 부르는 쪽이 `set -e` 이면 그 자리에서 끝나지만 이유 문구는 셸 원문뿐이다.
- `.env` 는 있는데 `KR_QUANT_DB` 가 비어 있는 경우는 여기서 잡지 않는다 — 다음 파이썬 단계가 접속 오류로 실패한다.

## 심층 리뷰

1. **[Medium] `.env` 가 부르는 쪽 환경을 조용히 덮는다.** `set -a; . "$ENV_FILE"` 는 파일 안의 모든 대입을 그대로 실행하므로, 부르기 전에 정해 둔 같은 이름의 변수를 덮는다. 실패 장면: 시험용 DB 로 돌려 보려고 `KR_QUANT_DB=<시험 DB> scripts/daily_report.sh` 를 실행하면, 레포나 정본 `.env` 가 있는 한 운영 DB 를 읽는다. 아무 경고도 없어서 사람은 시험 DB 결과라고 믿는다. `.env` 에 다른 `KR_QUANT_*` 가 들어 있으면 크론 줄의 `KR_QUANT_FINAL=1` 같은 값도 같은 방식으로 덮일 수 있다. `scripts/freshness_check.sh` 는 이미 이 문제를 알고 크론 값을 다른 이름으로 옮겨 두었다가 되돌리는 우회를 두었다 — 같은 결함을 부르는 쪽마다 따로 막고 있는 셈이다. 제안: 여기서 한 번에 고친다. `source` 전에 부르는 쪽이 이미 정한 이름을 기억해 두고 `source` 뒤 되돌리거나(`env` 로 스냅숏), `.env` 를 키=값 한 줄씩 읽어 **비어 있는 변수만** 채운다. 그 뒤 `scripts/freshness_check.sh` 의 우회를 걷어 낸다. 시험 한 줄(`KR_QUANT_DB` 를 환경으로 주면 그 값이 이긴다)과 변이를 붙인다.

2. **[Low] `.env` 를 셸 코드로 실행한다.** 값에 `$`·공백·백틱·`;` 가 있으면 확장·분리·실행된다. 정본 `.env` 는 다른 저장소(quant-airflow) 소유라 docker compose 같은 다른 도구의 문법(따옴표 없이 공백 허용, `$` 를 글자로 읽는 경우)으로 쓰일 수 있다. 실패 장면: 정본 쪽에서 비밀번호를 `$` 가 든 값으로 바꾸면 이 배치에서만 `$` 뒤가 빈 문자열로 확장되어 인증이 실패하고, 원인은 "비밀번호가 틀렸다" 로만 보인다. 또 정본 파일에 누가 명령 치환을 넣으면 이 배치가 그것을 실행한다(파일 쓰기 권한이 같은 사용자라 권한 상승은 아니다). 제안: 1 의 수정과 함께 `KEY=VALUE` 를 글자 그대로 읽는 작은 파서(따옴표만 벗기기)로 바꾼다.

3. **[Low] `.env` 는 있는데 `KR_QUANT_DB` 가 없는 경우를 잡지 않는다.** "접속정보가 없다" 안내는 `.env` 후보가 하나도 없을 때만 나온다. 레포 `.env` 를 `.env.example` 에서 복사만 하고 채우지 않았으면, 그 파일이 정본보다 먼저 골라지고(1번 후보) `KR_QUANT_DB` 가 빈 채로 진행되어 첫 DB 조회에서 덜 친절한 오류로 끝난다. 정본으로 내려가지도 않는다. 제안: `source` 뒤 `[ -n "${KR_QUANT_DB:-}" ]` 를 확인해 같은 안내로 1 을 낸다. 문구에 어느 `ENV_FILE` 을 읽었는지 적는다.

4. **[Low] 작업 공간이 운영 접속정보로 내려간다.** 3번 후보(`$HOME/git/quant-airflow/.env`)는 워크트리에서 배치를 돌릴 수 있게 하려는 의도지만, 결과적으로 리허설·시험용 작업 공간이 아무 표시 없이 운영 DB 에 붙는다. 이 저장소의 DB 사용은 읽기 전용이라 쓰기 사고는 없고, 남는 위험은 운영 DB 에 무거운 조회가 겹치는 것이다(저장소 지침의 "무거운 작업과 겹치지 않게" 와 같은 맥락). 제안: 어느 `ENV_FILE` 을 골랐는지 stderr 에 한 줄 적어(비밀값 없이 경로만) 사람이 알아채게 한다.

5. **[Info] `set +a` 의 부작용** — 부르는 쪽이 원래 `set -a` 상태였다면 이 파일이 그것을 끈다. 두 호출자 모두 `set -a` 를 쓰지 않아 지금은 문제없다.

6. **[Info] 깨끗한 면**
   - uv 탐색·pg extra 명시가 크론 환경의 실제 사고 두 가지(PATH, extra 누락)를 정확히 막는다.
   - 실패 문구가 고칠 방법(설치 주소·`KR_QUANT_UV`·`.env.example`·데모 화면)까지 알려 준다.
   - 접속정보를 이 레포에 복사하지 않는다는 원칙을 코드로 지킨다.
   - 비밀값을 출력하지 않는다(경로와 변수 이름만 찍는다).

## 테스트 커버리지

- `tests/test_daily_report_flow.py` — `test_no_connection_info_says_what_to_do`(후보가 모두 없고 `KR_QUANT_DB` 도 없으면 안내와 함께 실패), `test_missing_uv_says_what_to_do`(uv 를 못 찾으면 127 과 안내). 같은 파일의 다른 시험들이 가짜 uv 를 `KR_QUANT_UV` 로 넘겨 이 파일의 경로를 매번 지난다.
- `tests/test_freshness_check.py` — 신선도 점검 쪽에서 이 머리말을 지난다(크론 값 보존 우회 포함).

빈 곳

- 환경으로 준 `KR_QUANT_DB` 가 `.env` 에 덮이는지(심층 리뷰 1)를 직접 보는 시험이 없다 — 지금 동작을 못박는 시험도, 고친 동작을 못박는 시험도 없다.
- `$` 가 든 값(2), 빈 `KR_QUANT_DB`(3), 후보 순서(옆자리 → 홈)를 보는 시험이 없다.

## 개선 제안

1. `.env` 를 "비어 있는 변수만 채우기" 로 바꾸고, `scripts/freshness_check.sh` 의 우회를 걷어 낸다. 시험·변이를 붙인다.
2. `.env` 를 셸 실행이 아니라 글자 그대로 읽는 파서로 읽는다.
3. `source` 뒤 `KR_QUANT_DB` 가 비었는지 확인하고, 고른 `ENV_FILE` 경로를 한 줄 알린다.
