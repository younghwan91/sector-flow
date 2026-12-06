# scripts/rebuild_history.py

역할 — 지난 기준일들을 **지금 코드·확정 데이터로 다시 만드는** 손 실행 도구다. DB 를 직접 읽지 않고, 날마다 `scripts/daily_report.sh` 를 `KR_QUANT_ASOF=<날>` 로 불러 지정한 루트(운영 `reports/` 가 아닌 따로 둔 곳을 권한다)에 리포트를 짓는다. 직전 대비(`change`)가 같은 루트의 직전 거래일 폴더를 읽기 때문에 **오래된 날부터 차례로** 짓는 것이 핵심 제약이며, `--jobs N` 은 구간을 덩어리로 나눠 따로 지은 뒤 덩어리 첫날만 다시 지어 잇는다. 재구성 폴더에 들어갈 코드 sha 를 **origin/main 에 든 깨끗한 커밋**으로 못박아(`code_rev`), 나중에 그 코드를 다시 볼 수 있게 한다. 날마다 결과를 상태(재구성·휴장·수집 미완·수집 공백·검증 실패·오류)로 분류해 표와 `summary.tsv` 로 낸다.

## 공개 인터페이스

CLI(`main`)

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--root` | 필수 | 리포트를 지을 루트 |
| `--from`·`--to` | — | 기준일 구간(양 끝 포함, 주말 제외) |
| `--dates` | 빈 목록 | 날짜를 직접 준다(정렬·중복 제거). `--from/--to` 보다 앞선다 |
| `--origin-root` | — | 원본 리포트가 지금 있는 루트. 그날 폴더가 있으면 `REBUILT.txt` 에 원본 위치를 적고, 검증 페이지가 이 루트의 원장을 읽는다 |
| `--origin-label` | `--origin-root` | `REBUILT.txt` 에 적을 원본 루트 이름(바꿔 낀 뒤 옮길 곳) |
| `--force` | 끔 | 이미 재구성한 날도 다시 짓는다 |
| `--allow-unmerged` | 끔 | origin/main 에 없거나 더러운 코드로도 돈다(리허설·시험). sha 뒤에 `-dirty`·`-unmerged` 가 붙는다 |
| `--report-script` | 이 체크아웃의 `scripts/daily_report.sh` | 날마다 부를 스크립트 |
| `--jobs` | 1 | 구간을 N 덩어리로 나눠 나란히 짓는다(빈 루트에서만) |

함수·상수

- `weekdays(start, end) -> list[str]` — 구간의 평일(ISO 문자열).
- `verify_summary(folder) -> (요약, 실패 목록)` — `VERIFY.txt` 의 "검사 N건 · 실패 M건" 과 마지막 "실패 목록:" 줄, 문서 주장 어긋남 건수.
- `code_rev(allow_unmerged=False) -> str` — `REBUILT.txt` 에 적을 전체 sha. 체크아웃 아님·더러움·origin/main 에 없음이면 `SystemExit`.
- `EX_HOLIDAY = 3` — `scripts/daily_report.sh` 가 재구성 기준일이 휴장일 때 내는 코드.
- 정규식 `_DAY`·`_COUNT`·`_CLAIMS`.

산출물

- `<root>/<날>/` — `scripts/daily_report.sh` 가 짓는 리포트 폴더(`REBUILT.txt` 포함).
- `<root>/.rebuild/<날>.log` — 날마다 출력. `<root>/.rebuild/summary.tsv` — 날·rc·상태·검증 요약·실패 항목·걸린 시간.
- `--jobs` 에서는 `<root>/.rebuild/chunk-<k>/`(덩어리 루트), `<root>/.rebuild/first-pass/<날>.<시각>`(다시 짓기 전 첫 판), `<root>/latest`.

종료코드 — 0 은 모든 날이 "재구성" 또는 "휴장" 이고 rc 가 0·3 뿐. 1 은 하나라도 아니다. 2 는 인자 오류(`argparse`)와 `--jobs` 를 빈 루트가 아닌 곳에 쓴 경우. `code_rev` 거부는 `SystemExit(문자열)` 이라 1.

## 데이터 흐름

```
인자 -> days (dates 정렬 또는 from..to 평일)
code_rev(allow_unmerged)  --거부--> 끝 (루트를 만들지 않는다)
root/.rebuild 만들기, 대상 날의 지난 로그 지우기
build(d, where, force):
   env = 현재 환경 + KR_QUANT_ASOF=d, KR_QUANT_REPORTS=where, KR_QUANT_CODE_REV=rev
         - KR_QUANT_FINAL, - KR_QUANT_REBUILD_ORIGIN, KR_QUANT_FORCE (force 일 때만)
         + KR_QUANT_REBUILD_ORIGIN=label/d (origin_root/d 가 있으면)
         + KR_QUANT_TRUST_ROOT=origin_root (주면)
   daily_report.sh 실행, 출력은 .rebuild/d.log 에 덧붙임
   이번 출력 읽기 -> "새 판이 검증에 걸려 ... 걸린 판: X/VERIFY_FAILED.txt" 면 folder = X
   상태 분류(앞에서부터):
      rc == 3                         -> 휴장
      rc != 0 + 걸린 판               -> 검증 실패(게시본 유지)
      rc != 0 + "수집 공백"           -> 수집 공백
      rc != 0 + "수집 미완" 또는 INCOMPLETE.txt -> 수집 미완
      REBUILT.txt 없음                -> 오류
      VERIFY_FAILED.txt 있음          -> 검증 실패
      그 밖                           -> 재구성
   verify_summary(folder) -> 표 한 줄 출력

jobs == 1: 날마다 build(d, root) 차례로
jobs > 1:
   대상 날 폴더가 root 에 이미 있으면 -> 인자 오류
   days 를 jobs 덩어리로 나눔 -> 덩어리 k 는 .rebuild/chunk-k 루트에 차례로 (스레드 하나씩)
   덩어리 루트의 날 폴더를 root 로 옮김
   덩어리마다 첫 거래일 d:
      root 에 d 보다 이른 payload 가 없으면 건너뜀
      root/d 를 .rebuild/first-pass/d.시각 으로 비켜 두고 build(d, root, force=False)
   root/latest = numbers.html 이 있는 가장 늦은 날 (옆 링크 후 교체)
bad = 상태가 재구성·휴장이 아니거나 rc 가 0·3 이 아닌 날 수
summary.tsv 쓰기, 마크다운 표 출력 -> bad 면 1
```

## 호출 관계

부르는 쪽

- 사람(운영자) — 저장소 지침의 "지난 기준일 재구성" 절차. origin/main 의 깨끗한 체크아웃에서만 돈다.
- `tests/test_rebuild_history.py` — 가짜 리포트 스크립트와 진짜 `scripts/daily_report.sh` 둘 다로 시험한다.

부르는 것

- `scripts/daily_report.sh`(또는 `--report-script`) — 날마다 하위 프로세스로. 그 스크립트가 `scripts/_env.sh` 로 DB 접속정보를 불러 관문·빌드·검증을 돈다.
- `git rev-parse`·`git status --porcelain --untracked-files=no`·`git merge-base --is-ancestor HEAD origin/main`.
- 표준 라이브러리만(`argparse`, `subprocess`, `ThreadPoolExecutor`, `pathlib`, `re`).

## 불변식·단위·경계

- **오래된 날부터** — 직전 대비가 직전 거래일 폴더를 읽는다. `--dates` 도 정렬해서 돈다.
- **이어서 돌기** — 이미 재구성한 날은 `scripts/daily_report.sh` 가 건너뛴다(rc 0, 상태 "재구성"). 끊겨도 같은 명령을 다시 돌리면 된다.
- **코드 출처 고정** — `REBUILT.txt` 의 sha 는 origin/main 에 든 깨끗한 커밋의 **전체** sha 다(과거에 어느 브랜치에도 없는 사본으로 지은 재구성을 다시 볼 수 없었던 사고 때문). 거부되면 루트도 만들지 않는다.
- **확정 모드를 물려받지 않는다** — 부르는 셸의 `KR_QUANT_FINAL`·`KR_QUANT_REBUILD_ORIGIN` 을 지운다. 확정 여부는 `scripts/daily_report.sh` 가 `scripts/finalize_done.py --asof` 로 날마다 정한다.
- **한 루트에 한 실행** — `scripts/daily_report.sh` 의 루트 잠금 때문에 `--jobs` 는 덩어리마다 다른 루트를 쓴다.
- **주말은 부르지 않고**, 평일 휴장은 하위 스크립트가 DB 로 가려 3 을 낸다.
- 상태 분류는 하위 스크립트 출력의 한국어 문구("수집 공백"·"수집 미완"·"새 판이 검증에 걸려 게시하지 않았다")에 의존하므로, 그 문구가 두 파일 사이의 계약이다.

## 오류 처리와 종료 코드

- 하루의 실패는 표에 남기고 다음 날로 간다 — 중간에 멈추지 않는다. 마지막에 문제 건수로 1 을 낸다.
- `code_rev` 거부는 고칠 방법(깨끗한 origin/main 체크아웃, 리허설은 `--allow-unmerged`)을 적은 `SystemExit` 다.
- 하위 프로세스에 시간 상한이 없다(아래 심층 리뷰 4).
- `--jobs` 에서 덩어리 스레드의 예외(로그 파일 쓰기 실패 등)는 `ex.map` 결과를 모을 때 다시 올라와 전체가 끝난다.

## 심층 리뷰

1. **[Medium] `--jobs` — 덩어리 루트에는 직전 폴더 하나보다 더 거슬러 읽는 기록이 없어, 첫날만 다시 지어서는 순차 결과와 같아지지 않는다.** 머리말은 덩어리 첫날만 다시 지으면 `change` 가 이어진다고 본다. 그러나 페이로드에는 같은 루트의 지난 확정 리포트 여러 개(최근 `REV_DAYS` 거래일)와 루트의 `.revision_seed/` 를 읽는 수정 폭 통계(`sector_flow.revision_stats`)도 있다. 덩어리 루트(`.rebuild/chunk-k`)는 비어서 시작하므로, 덩어리 k 의 j 번째 날은 j−1 개의 지난 폴더만 보고 수정 폭을 센다. 시드 폴더는 어느 덩어리 루트에도 없다. 첫날만 다시 지으므로 둘째 날부터 약 `REV_DAYS` 일 동안의 수정 폭 표본이 순차로 지은 것보다 작다(0번 덩어리도 루트에 원래 있던 이른 리포트·시드를 못 본다). 실패 장면: 4 덩어리로 60일을 재구성하면 각 덩어리 앞부분 십여 일의 "수정 폭" 칸이 표본 부족으로 결측이거나 다른 값이 된다. 검증은 그 페이로드 안에서 일관성만 보므로 통과하고, 순차 재구성과의 차이는 드러나지 않는다. 제안: (가) 덩어리 루트를 만들 때 root 의 `.revision_seed/` 와 덩어리 시작일 이전의 리포트 폴더를 링크해 두거나, (나) 다 모은 뒤 덩어리마다 앞쪽 `REV_DAYS` 거래일을 모두 다시 짓거나, (다) 최소한 머리말과 `--help` 에 "`--jobs` 결과는 수정 폭 통계가 순차와 다를 수 있다" 고 적는다. 시험으로 순차와 `--jobs` 결과의 페이로드 키별 동일성을 비교하면 이 종류의 차이를 잡는다.

2. **[Low] `--jobs` 거부 전에 날짜별 로그를 지운다.** 대상 날의 `.rebuild/<날>.log` 를 지우는 반복문이 빈 루트 검사(`busy`)보다 앞에 있다. 실패 장면: 이미 재구성한 루트에 실수로 `--jobs 4` 를 붙여 다시 돌리면, 인자 오류로 아무것도 짓지 않고 끝나면서 그날들의 지난 출력 로그만 사라진다. 그 로그가 지난 실패의 유일한 원문일 수 있다. 제안: `busy` 검사를 로그 지우기 앞으로 옮긴다(`code_rev` 처럼 "거부되면 아무것도 바꾸지 않는다" 원칙을 맞춘다).

3. **[Low] 걸린 판 경로 추출이 공백에 약하다.** `kept` 정규식은 `걸린 판: (\S+)/VERIFY_FAILED\.txt` 다. 루트 경로에 공백이 있으면 매치되지 않아 그날이 "검증 실패(게시본 유지)" 대신 "재구성" 으로 잘못 분류되고(게시본은 통과본이라 `VERIFY_FAILED.txt` 가 없다), rc 가 1 이라 문제 건수로는 잡히지만 상태 칸이 틀린 말을 한다. 제안: `(.+?)/VERIFY_FAILED\.txt` 로 바꾸거나, 하위 스크립트가 걸린 판 경로를 별도 표시 파일(예: 루트의 마지막 걸린 판 경로)로 남겨 출력 문구 파싱을 없앤다.

4. **[Low] 하루 단위 시간 상한이 없다.** 크론은 `timeout 40m` 으로 감싸지만 이 도구는 `subprocess.run` 에 상한을 주지 않는다. DB 문장 상한(10분)과 부속 단계 상한이 있어 대부분 끝나지만, 상한이 걸리지 않은 경로(예: 네트워크 파일 시스템 대기, 상한 밖의 하위 도구)에서 멈추면 수십 일짜리 재구성이 그 자리에서 멈춘다. 제안: `--day-timeout`(기본 40분, 크론과 같게)을 두고 `subprocess.run(timeout=…)` 에서 시간 초과면 그날을 "시간 초과" 상태로 적고 다음 날로 간다. `scripts/daily_report.sh` 는 TERM 을 받으면 짓던 폴더를 지우고 원장에 남기므로 끊어도 안전하다.

5. **[Low] `code_rev` — 추적하지 않는 파일은 "깨끗함" 판정에서 빠진다.** `--untracked-files=no` 라 커밋하지 않은 새 모듈(예: 손으로 넣어 둔 섹터 덮어쓰기 파일이나 `scripts/` 의 새 도우미)이 실제 빌드에 쓰여도 sha 는 깨끗한 origin/main 으로 적힌다. 그 결과 "`REBUILT.txt` 의 코드로 다시 볼 수 있다" 는 약속이 깨진다. 실패 장면은 드물다(운영 체크아웃에 추적 안 하는 파이썬 파일이 있어야 한다). 제안: 추적 안 하는 파일 중 `.gitignore` 에 없는 것(`git status --porcelain` 의 `??`)이 `scripts/`·`src/` 아래에 있으면 거부하거나 `-untracked` 를 붙인다.

6. **[Info] 머리말의 "달력이 없어" 는 지금 사실과 다르다.** 평일 휴장을 "달력이 없어 DB 의 수급일로 가른다" 고 적지만, 지금은 `scripts/krx_calendar.py` 가 있다. 하위 스크립트가 DB 로 가르는 것 자체는 맞으므로(2026 이전 날짜는 달력 밖이기도 하다) 문장만 "DB 의 수급일로 가른다(달력은 2026 부터라 재구성 구간을 다 덮지 못한다)" 처럼 고치면 된다.

7. **[Info] 상태와 rc 를 함께 읽어야 한다.** 재구성에서 확정치를 확인하지 못하면 하위 스크립트는 잠정으로 짓고 75 로 끝난다. `REBUILT.txt` 가 있어 상태는 "재구성" 이지만 rc 가 75 라 문제 건수에 들어간다. 표만 보는 사람은 "재구성인데 왜 문제인가" 를 헷갈릴 수 있다. 제안: rc 75 + 재구성이면 상태를 "재구성(확정 미확인)" 으로 적는다.

8. **[Info] `--jobs` 의 자원** — 덩어리마다 하위 리포트 하나가 동시에 돌므로 메모리·DB 연결이 덩어리 수에 비례한다. 저장소에는 폭주한 작업이 시스템 메모리를 다 써 운영 DB 를 죽인 기록이 있다. 제안: `--help` 에 덩어리당 대략적인 메모리를 적거나 상한(예: 4)을 둔다.

9. **[Info] `latest` 는 절대 경로 링크다** — `--jobs` 경로에서 `root / last` 를 가리키는 절대 링크를 만든다. 루트를 통째로 옮기거나 다른 기계로 복사하면 끊긴다. 상대 링크(`last` 이름만)로 만들면 이 문제가 없다.

10. **[Info] 깨끗한 면**
    - DB 를 직접 읽지 않고 운영과 **같은** 스크립트를 부르므로, 재구성 결과가 운영 경로의 관문·검증·표시 파일 규칙을 그대로 따른다.
    - `code_rev` 가 거부되면 루트를 만들지 않는다.
    - 첫 판을 지우지 않고 `first-pass/` 로 비켜 두며, 같은 초에 다시 돌려도 덮지 않는다.
    - 확정 모드·원본 위치 같은 부르는 셸의 환경을 명시적으로 지워 날마다 같은 조건으로 짓는다.
    - 날짜별 로그를 덧붙이되 이번 출력만 잘라 읽어 분류한다.

## 테스트 커버리지

`tests/test_rebuild_history.py` 가 덮는 것

- `weekdays` 의 주말 제외, `verify_summary` 의 요약·실패 목록·주장 건수 읽기.
- `code_rev` — 전체 sha, 체크아웃 아님·더러움·origin/main 에 없음 거부, `--allow-unmerged` 의 꼬리표.
- 날짜 구간이 없으면 인자 오류.
- 상태 분류(재구성·휴장·수집 미완·수집 공백·오류·검증 실패)와 `--force` 전달.
- `--jobs` — 빈 루트가 아니면 거부, 다시 돌리면 첫 판을 `first-pass/` 에 남김.
- 진짜 `scripts/daily_report.sh` 로 차례대로 재구성(직전 대비가 이어짐), 새 판이 검증에 걸린 날을 "검증 실패(게시본 유지)" 로 분류.

`tests/test_rebuild_asof.py` 가 재구성 기준일 묶기(`--asof` 아래로만 읽기) 쪽을 본다.

빈 곳

- 순차와 `--jobs` 의 페이로드 동일성(심층 리뷰 1)을 비교하는 시험이 없다.
- `--jobs` 거부 시 로그가 남는지(2), 공백 든 경로(3), 하루 시간 상한(4), 추적 안 하는 파일(5)을 보는 시험이 없다.

## 개선 제안

1. `--jobs` 덩어리 루트에 시드와 이전 리포트를 이어 주거나, 덩어리 앞쪽 `REV_DAYS` 일을 다시 짓는다. 순차와의 동일성 시험을 붙인다.
2. `--jobs` 거부 검사를 로그 지우기 앞으로 옮긴다.
3. 하루 시간 상한과 "시간 초과" 상태를 둔다.
4. 걸린 판 경로를 출력 문구 대신 표시 파일로 넘기거나 정규식을 공백에 강하게 고친다.
5. `code_rev` 가 `scripts/`·`src/` 아래의 추적 안 하는 파일도 보게 한다.
6. 머리말의 달력 문장과 rc 75 재구성의 상태 이름을 고친다.
