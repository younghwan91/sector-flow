# scripts/verify_merge.py

역할 — 워크트리 머지 게이트다. "검사가 초록이다" 를 믿지 않고, 워크트리가 `tests/mutations.toml` 에 **선언한 변이**를 소스에 실제로 넣어 선언한 가드 검사가 정말 빨개지는지 본다(주입 검증). 그 밖에 워크트리 상태·임포트 출처, 새 커밋의 신원, ruff 새 위반, 전체 pytest, 화면 층(렌더 스모크·pty 스모크)을 항목(`Section`)별로 판정해 PASS/WARN/SKIP/REJECT 와 근거를 적고, 전체 판정을 종료 코드로 낸다. 속도 장치로 기준선 한 번 실행, 범위(`all`·`changed`·`direct`), LPT 샤드, 트리 사본 병렬(`--workers`), 시간 예산(`--budget-min`)을 가진다. 자식 프로세스는 `scripts/memcap.py` 의 프로세스 상한(`RLIMIT_DATA`)과 트리 감시자 아래에서 돈다. `--self-test` 는 일부러 깨뜨린 저장소로 하네스 자신이 REJECT 를 내는지 본다. 1,900줄이 넘는 단일 파일이며, 렌더·pty 스모크는 문자열로 품은 스크립트(`RENDER_SMOKE`·`PTY_SMOKE`)를 임시 파일로 써서 워크트리 인터프리터로 돌린다.

## 공개 인터페이스

판정 상수와 결과 객체

| 이름 | 뜻 |
|---|---|
| `PASS`·`REJECT`·`WARN`·`SKIP` | 항목 판정 문자열 |
| `Section(name, status, lines)` | 항목 하나 — `say`·`fail`(REJECT)·`warn`(REJECT 가 아니면 WARN)·`skip`(PASS 일 때만 SKIP). dataclass 를 쓰지 않는 이유는 `spec_from_file_location` 로 불릴 때 dataclasses 가 죽기 때문이다(독스트링) |
| `ALL` | `("worktree", "identity", "lint", "tests", "mutations", "render", "pty")` |

공통 도우미

| 이름 | 뜻 |
|---|---|
| `run(cmd, cwd, env, timeout=1200)` | `subprocess.run` + `preexec_fn=memcap.cap_memory` |
| `git(cwd, *args)` | `git` 출력, 앞뒤 공백 제거. 종료 코드는 보지 않는다 |
| `porcelain(cwd)` | `git status --porcelain` 줄(strip 하지 않음) |
| `py_env(worktree)` | `PYTHONPATH=<wt>/src:<wt>`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONHASHSEED` 제거 |
| `interpreter(worktree, explicit)` | `--python` → 하네스 저장소 `.venv` → 워크트리 `.venv` → 현재 인터프리터 |

항목 함수: `sec_worktree`, `sec_identity`(`_ok_identity`), `sec_lint`(`_ruff`, `RUFF_PATHS`), `sec_tests`, `sec_mutations`, `sec_mutations_parallel`, `sec_render`, `sec_pty`, `build_demo`, `verify`, `render_report`, `self_test`, `main`.

주입 검증 도구

| 이름 | 뜻 |
|---|---|
| `EXEMPT_RE`·`EXEMPT_MIN_REASON`(10)·`EXEMPT_PLACEHOLDER` | `# mutation-exempt: <이유>` 면제 표시. 주석 토큰만, 이유 10자 이상, TODO 류 자리표시는 무효 |
| `guard_names_test(guard, test)` | 가드 nodeid 가 새 검사를 가리키는가(파일까지 같아야) |
| `changed_files(wt, base_sha)` | merge-base 이후 커밋 + 작업 트리의 바뀐 경로 |
| `new_test_functions(wt, base_sha)` | 추가·수정된 `def test_*` nodeid → 면제 이유 |
| `removed_mutations(base_text, spec_doc)` | 기준에 있던 변이가 `[[removed]]` 사유 없이 사라졌는가 |
| `mutation_edits(m)` | 단일 편집·다중 편집(`edits`)을 목록으로 |
| `GUARD_COST`·`mutation_cost`·`parse_shard`·`shard_of` | 예상 비용과 결정적 LPT 몫 나누기 |
| `FULL_TRIGGERS`·`FULL_TRIGGER_DIRS` | 바뀌면 `changed` 도 전체가 되는 파일(`pyproject.toml`, `uv.lock`, `tests/conftest.py`, `scripts/verify_merge.py`, `scripts/sector_flow.py`)과 `scripts/templates/` |
| `module_refs`·`_refs_hit`·`affected_guard_files` | import·문자열 점 경로를 따라 바뀐 코드에 닿는 가드 파일 |
| `changed_scope`·`direct_scope`·`auto_scope` | 범위 선택 |
| `BASELINE_PLUGIN`·`run_baseline`·`guard_items` | 기준선 pytest 한 번과 결과 JSON |
| `ENV_FULL_RE`·`env_full` | 임시 폴더 용량 오류(Errno 28/122)를 환경 실패로 가른다 |
| `_stamp_mutant` | 주입한 소스에 겹치지 않는 mtime(원본 + 2초 × 번호) |
| `_COPY_SKIP_ROOT`·`can_parallel`·`_clone_tree` | 병렬 모드의 트리 사본 |
| `budget_verdict(elapsed_s, budget_min, stopped)` | 시간 예산 판정 |

자기 검증: `SELF_TEST_FILE`(`src/sectorflow/tui/flow_view.py`)·`SELF_TEST_FIND`·`SELF_TEST_REPLACE`·`SELF_TEST_GUARD`(`tests/test_tui_flow_view.py` 의 정렬 검사)·`_self_spec`·`_scratch_repo`.

CLI

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `worktree` | (위치 인자) | 검증할 워크트리. `--self-test` 가 아니면 필수 |
| `--base` | `main` | 기준 브랜치·커밋(merge-base 를 구한다) |
| `--report-dir` | `reports/latest` | 화면 층의 리포트 폴더. 줬는데 없으면 요청 층 SKIP → REJECT |
| `--demo` | 꺼짐 | 화면 층을 이 코드로 지은 합성 데모로 |
| `--only` | 전부 | 쉼표 목록. 이름을 대면 그 층의 SKIP 은 REJECT |
| `--python` | 자동 | 인터프리터 |
| `--mutations` | 워크트리의 선언 파일 | 다른 선언 파일 |
| `--self-test` | 꺼짐 | 자기 검증 |
| `--shard` | 없음 | `i/n`. `changed` 범위에서는 틀린 값도 무시 |
| `--budget-min` | 없음 | 시간 예산(분) |
| `--workers` | 1 | `all` 범위의 병렬 사본 수 |
| `--full-baseline` | 꺼짐 | 기준선을 전체 pytest 로 |
| `--scope` | `auto` | `auto`·`all`·`changed`·`direct` |
| `--baseline-json`·`--worker-out` | 숨김 | 병렬 자식 전용 |

## 데이터 흐름

`main` → `verify`:

1. `sec_worktree` — `.git` 존재, 더러운 작업 트리는 WARN, merge-base 를 못 찾으면 REJECT 로 끝. 새 커밋·바뀐 파일을 적고, 워크트리 인터프리터로 `import sectorflow` 의 출처가 워크트리 안인지 확인한다(아니면 REJECT — 아래 초록이 다른 소스를 검사한 것이 된다).
2. `--demo`(또는 기본 리포트 폴더 없음)이고 화면 층이 요청되면 `build_demo` 가 `sectorflow.demo.ensure(..., force=True)` 로 임시 폴더에 데모를 짓는다(900초).
3. 요청한 항목을 `ALL` 순서로 돈다:
   - `identity` — 새 커밋마다 author·committer 메일이 레포 `user.email` 이거나 GitHub 이 찍는 두 주소인가.
   - `lint` — 워크트리와 기준(`git archive` → `tar -x`)에 각각 ruff 를 돌려 줄번호를 뺀 위반 집합의 차로 새 위반만 REJECT, 물려받은 위반은 WARN.
   - `tests` — 전체 pytest(1800초).
   - `mutations` — 아래 주입 검증.
   - `render`·`pty` — 리포트 폴더에 `numbers.html` 이 없으면 SKIP, 있으면 품은 스크립트를 돌린다.
4. 하나라도 REJECT 면 전체 REJECT, 아니면 PASS(WARN·SKIP 만 있으면 PASS). `render_report` 가 표준 출력에 보고서를, `memcap.describe()` 가 표준 오류에 상한 요약을 쓴다.

주입 검증(`sec_mutations`, 하나씩 모드):

1. `new_test_functions` — 바뀐 `tests/*.py` 마다 `git diff -U0` 의 새 쪽 줄 범위를 AST 의 `def test_*` 범위에 겹친다. 덩어리가 없으면 새 파일로 보고 전부.
2. 선언 파싱. 기본 선언이고 샤드 1(또는 샤드 없음)이면 `removed_mutations` 로 사라진 변이의 사유를 요구한다.
3. 범위 — `changed`·`direct` 는 기준 커밋의 선언과 견주어 고르고 샤드를 끈다. `all` 이고 샤드가 있으면 `shard_of`.
4. 정합성 — 필드 누락·대상 없음·앵커 0회·2회 이상은 REJECT.
5. 기준선 — 모든 가드를 pytest 한 번(`run_baseline`, 플러그인이 검사별 결과 JSON 을 남긴다. 없는 nodeid 로 종료 4 가 나면 그 이름을 걷어 최대 5번 다시). 병렬 자식은 부모의 JSON 을 받는다.
6. 변이마다: 예산 두 배를 넘었으면 건너뛰어 센다 → 가드 파일 수집 오류 REJECT → 가드를 못 찾으면 WARN → 주입 전 빨강 REJECT → 전부 건너뜀 REJECT → 주입(첫 스냅샷 바이트·mtime 저장, 편집마다 앵커 1회 재확인, `_stamp_mutant`) → `pytest -q -x`(600초) → `finally` 에서 바이트·mtime 복구 → 판정.
7. 판정 순서 — 용량 오류, 이 변이 동안 트리 감시자가 죽인 수 증가, 메모리 상한(`memcap.hit_cap`), 시간 초과, 종료 코드 0·1 이외는 모두 "판정 불가" REJECT. 종료 0 은 "가드가 초록" REJECT. **종료 1 만 잡힘**이다.
8. `git status` 가 주입 전과 다르면 REJECT. 새 검사 중 그 검사를 가드로 둔 변이도 면제 이유도 없는 것은 REJECT(샤드 1 만). 느린 변이 10개와 `budget_verdict`(`direct`·`changed` 는 REJECT 를 WARN 으로 낮춘다).

병렬 모드(`sec_mutations_parallel`, `--workers N` 이고 `all`·샤드 없음·`.git` 이 폴더일 때): 기준선을 한 번 돌아 공유 JSON 으로 쓰고, 트리 사본 N 개(`_clone_tree`, `.venv` 는 링크)마다 자식 하네스를 `--shard i/N --baseline-json … --worker-out …` 로 띄운다. 자식마다 `TMPDIR` 을 따로 준다. 자식의 항목 줄을 `[몫 i]` 로 옮기고, 결과 파일이 없으면 그 몫 REJECT.

```
main --> verify
           |
           +-- sec_worktree (merge-base, 임포트 출처) --REJECT--> 끝
           +-- build_demo (선택)
           +-- identity / lint / tests
           +-- mutations
           |     |  하나씩: new_test_functions -> 선언 -> 범위 -> 정합성
           |     |          -> run_baseline (pytest 한 번, JSON)
           |     |          -> 변이마다 [저장 -> 주입 -> pytest -x -> 복구 -> 판정]
           |     |          -> git status 대조 -> 새 검사 판정 -> 예산
           |     |  병렬:   run_baseline -> 공유 JSON -> 사본 N 개 x 자식 하네스(--shard i/N)
           |     |          -> out{i}.json 모으기
           +-- render (RENDER_SMOKE) / pty (PTY_SMOKE)
           v
   render_report -> stdout,  memcap.describe -> stderr,  종료 0 | 1
```

## 호출 관계

호출하는 쪽:

- `.github/workflows/ci.yml` — test 잡의 화면 층(`--only render,pty --demo`), main push 의 gate 잡(화면 층과 `--only mutations --full-baseline --workers 2 --budget-min 45`), PR 의 mutations-pr 잡(`--scope direct --budget-min 3`).
- `.github/workflows/harness-selftest.yml` — 주 1회 `--self-test`, 실패하면 이슈를 연다.
- 로컬 pre-push(ci-local) — `auto` 범위가 `changed` 로 풀린다. 저장소 `CLAUDE.md` 의 TUI 수정 뒤 명령(`--only render,pty`).
- 검사 — `tests/test_verify_merge.py`(작은 가짜 레포로 잡힘·복구·기준선 한 번·병렬·범위·예산·트리 감시자 판정을 본다), `tests/test_ci_workflow.py`(워크플로의 하네스 실행 줄과 예산 숫자를 대조), `tests/test_mutation_spec.py`(선언과 `SELF_TEST_*` 앵커의 정합성).
- `scripts/ci_plan.py` — `budget_verdict` 메시지가 이 파일의 분 상한을 가리킨다(호출 관계는 없다).

부르는 쪽: `scripts/memcap.py`(`cap_memory`·`watch_tree`·`tree_kills`·`hit_cap`·`describe`), `git`, `tar`, ruff, pytest, 워크트리의 `sectorflow.demo.ensure`·`sectorflow.tui.flow_app`·`sectorflow.tui.flow_view`(품은 스크립트 안), 자기 자신(병렬 자식).

## 불변식·단위·경계

- 잡힘의 정의 — 주입 후 pytest 종료 코드 1 이고, 용량 오류·트리 감시자 처치·메모리 상한 흔적이 없을 때뿐이다. 수집 오류(2)·내부 오류(3)·사용법(4)·검사 없음(5)·시간 초과는 모두 판정 불가 REJECT 다(fail-closed).
- 앵커 — `find` 는 대상 파일에 정확히 1번. 다중 편집은 앞 편집 뒤에도 다음 앵커가 1번이어야 한다(`_DeadEdit`). 한 파일을 두 번 고쳐도 첫 스냅샷만 원본이다.
- 원상복구 — 바이트와 mtime 을 `finally` 에서 되돌리고, 끝에 `git status --porcelain` 이 주입 전과 같은지 본다.
- 바이트코드 — 기준선만 `.pyc` 를 쓰고(`PYTHONDONTWRITEBYTECODE` 제거) 주입 실행은 쓰지 않는다. 주입본 mtime 을 원본 + 2초 × 전역 번호로 두어 기준선·앞 변이의 `.pyc` 와 (mtime, 크기)가 겹치지 않게 한다.
- 범위 — `direct` 는 넓히지 않고 새 선언을 앞에 둔다. `changed` 는 `FULL_TRIGGERS` 면 전체, 아니면 정적 import·문자열 참조로 닫는다. 동적 import 는 놓칠 수 있어 전체는 main push 가 돈다.
- 시간 — `--budget-min M` 에서 경과가 2M 분을 넘으면 남은 변이를 돌리지 않고 센다(REJECT, `direct`·`changed` 는 WARN). M 초과 REJECT, 75% 초과 WARN. 자식 프로세스 상한은 git 60초, ruff 300초, 전체 pytest 1800초, 주입 pytest 600초, 데모 900초, 렌더 1200초, pty 600초.
- 메모리 — 하네스와 모든 `run` 자식은 `RLIMIT_DATA`(기본 6GB)를 갖고, `__main__` 이 트리 감시자(기본 12GB, 0.5초 표본)를 띄운다. 병렬 자식은 조상의 감시자 하나를 함께 쓴다(`SECTOR_FLOW_TREE_LOG` 를 물려받으면 새로 띄우지 않는다).
- 요청한 층 — `--only` 로 이름을 댄 층(그리고 `--report-dir` 을 준 화면 층)의 SKIP 은 REJECT 다.

## 오류 처리와 종료 코드

- 종료 0 = 전체 PASS(WARN·SKIP 만 있어도 0, 사람이 읽을 항목은 보고서 끝에 따로 적는다), 1 = REJECT 또는 자기 검증 실패, 2 = argparse 오류(워크트리 누락·모르는 항목·전체 범위의 틀린 샤드).
- 잡지 않은 예외(파일 시스템 오류, `git` 출력 형식 예외 등)는 트레이스백으로 1.
- `git` 도우미는 종료 코드를 보지 않고 빈 문자열을 "없음" 으로 쓴다. merge-base 실패는 `sec_worktree` 가 빈 값으로 잡아 REJECT 한다.
- 기준선 pytest 가 결과 JSON 을 못 남기면 REJECT(용량 오류면 그렇게 적는다).
- 시그널 처리기는 없다. SIGINT 는 `KeyboardInterrupt` 로 `finally` 를 지나지만 SIGTERM·SIGHUP 은 그렇지 않다(심층 리뷰 1).

## 심층 리뷰

1. **[Medium] `sec_mutations` — 하나씩 모드는 실제 워크트리 소스를 제자리에서 바꾸고, 복구는 `try/finally` 뿐이다.** 주입은 `target.write_text(...)` 로 워크트리 파일을 직접 고치고 `_stamp_mutant` 로 미래 mtime(원본 + 2초 × 번호)을 준다. 복구는 `finally` 에만 있는데, 파이썬은 SIGTERM·SIGHUP 에 기본 처리기가 없어 그 시그널로 죽으면 `finally` 가 돌지 않는다. 이 파일과 `scripts/memcap.py` 어디에도 `signal.signal` 등록이 없다. 하나씩 모드가 도는 곳은 로컬 pre-push(`changed`, 사용자의 진짜 워크트리)와 `direct` 범위 등이다. 실패 장면: 로컬 pre-push 가 주입 pytest 를 돌리는 중에 터미널을 닫거나(SIGHUP) 바깥 `timeout` 이 SIGTERM 을 보내면, 변이가 든 소스(예: `src/sectorflow/tui/flow_view.py` 의 열 하나가 다른 값을 그린다)가 미래 mtime 으로 남는다. `git status` 에는 보이지만, 사용자가 `git add -A` 로 다음 커밋에 싣거나 그 상태로 리포트를 지으면 버그가 실린다. 다음 하네스 실행은 그 상태를 "더러운 작업 트리" WARN 으로만 적는다. 제안: (a) 시작할 때 SIGTERM·SIGHUP 처리기를 걸어 `SystemExit` 을 올려 `finally` 를 지나게 하고, (b) 주입 전에 원본 바이트를 `.git` 아래 복구 일지로 남겨 다음 실행이 일지를 보면 먼저 되돌리게 하거나, (c) 하나씩 모드도 병렬 모드처럼 트리 사본에서 돈다.

2. **[Medium] `_ruff`·`sec_lint` — ruff 종료 코드를 보지 않아 ruff 가 없거나 죽으면 PASS 다(fail-open).** `_ruff` 는 표준 출력에서 `경로:줄:칸: 코드 메시지` 꼴만 모으고 `p.returncode` 는 보지 않는다. 인터프리터 옆에 `ruff` 실행 파일이 없으면 `py -m ruff` 로 부르는데, ruff 가 설치되지 않았으면 "No module named ruff" 가 표준 오류로 가고 표준 출력은 빈다. 그러면 지금·기준 위반 집합이 둘 다 비어 "새 위반 없음" PASS 가 된다. 기준 쪽 `git archive`·`tar -x` 도 종료 코드를 보지 않는다. 보관이 실패하면 기준 폴더가 비고, 기준 ruff 는 없는 경로로 위반 0 건을 내며, 워크트리의 물려받은 위반이 전부 "이 브랜치가 새로 넣은" 위반으로 REJECT 된다(이쪽은 fail-closed 지만 원인을 잘못 적는다). CI 는 별도 Lint 스텝이 있어 덜 위험하지만, 로컬 보고서의 lint PASS 는 거짓일 수 있다. 제안: ruff 종료 코드가 0·1 이 아니면 REJECT(또는 SKIP 후 요청 층 규칙으로 REJECT)하고, 보관·풀기의 종료 코드를 확인한다.

3. **[Low] `sec_mutations_parallel` + `memcap.tree_kills` — 병렬 자식들이 트리 감시자 기록 하나를 함께 쓴다.** 자식 하네스는 `env={**os.environ, "TMPDIR": …}` 로 떠 `SECTOR_FLOW_TREE_LOG` 를 물려받고, 자식의 `memcap.watch_tree()` 는 그 변수가 있으면 아무것도 하지 않는다. 그래서 모든 자식의 `tree_kills()` 는 같은 파일의 줄 수다. 실패 장면: 몫 2 의 변이가 메모리를 폭주시켜 감시자가 그 pytest 를 죽이는 사이, 몫 1 의 다른 변이가 정상적으로 잡혀(종료 1) 끝나면, 몫 1 은 "이 변이 동안 트리 감시자가 자식을 죽였다" 로 보고 판정 불가 REJECT 를 낸다. 잘못된 PASS 는 아니지만 원인을 다른 변이에 씌운다. 제안: 감시자 기록에 죽인 pid 의 조상(하네스 pid)을 함께 적고, `tree_kills` 가 자기 트리의 처치만 세게 한다.

4. **[Low] `sec_mutations_parallel` — 자식을 띄우는 도중 예외가 나면 앞서 띄운 자식을 정리하지 않는다.** 띄우기 반복문에는 `try/finally` 의 `shutil.rmtree(scratch)` 만 있다. 실패 장면: 두 번째 사본의 `_clone_tree` 가 디스크 가득으로 실패하면, 첫 자식은 지워진 사본 폴더 안에서 계속 돌며 CPU·메모리를 쓰고 부모는 트레이스백(종료 1)으로 끝난다. 제안: 예외 경로에서 `kids` 의 프로세스를 `terminate`·`wait` 한다.

5. **[Low] `run` — 시간 초과는 직계 자식만 죽인다.** `subprocess.run(..., timeout=…)` 은 POSIX 에서 시간 초과 때 직계 자식에 SIGKILL 을 보내고 기다릴 뿐이다. pytest 가 띄운 손자(pty 스모크의 TUI, 서버 재시작 검사, 데모 짓기의 하위 프로세스)는 init 에 입양되어 남고, 입양된 뒤에는 하네스 트리 밖이라 트리 감시자도 재지 않는다. 실패 장면: 무한 루프를 만든 변이의 가드가 600초 상한에 걸리면 판정은 맞게 "판정 불가" 지만, 그 가드가 띄운 손자가 남아 이후 변이들의 시간과 메모리를 먹는다. 제안: `start_new_session=True` 로 띄우고 시간 초과 때 프로세스 그룹째(`os.killpg`) 죽인다.

6. **[Low] `changed_files`·`sec_worktree` — `ln[3:]` 로 porcelain 경로를 자른다.** 스테이지된 이름 바꾸기는 `R  old -> new` 라 `old -> new` 한 덩어리가 되고, 공백·비 ASCII 경로는 큰따옴표로 감싸여 나온다(`core.quotePath`). 실패 장면: 커밋 전 상태에서 검사 파일을 `git mv` 하고 새 검사를 넣으면, `new_test_functions` 가 `R  old.py -> new.py` 를 경로로 열려다 없어서 건너뛰어, 변이 미선언 새 검사가 REJECT 없이 지나간다. `changed`·`direct` 범위 선택에서도 그 파일이 빠진다. 커밋된 변경은 `git diff --name-only` 를 타므로 영향은 작업 트리 상태에 한정된다. 제안: `git status --porcelain -z` 로 읽고 이름 바꾸기의 새 이름을 쓴다.

7. **[Low] `new_test_functions` — 덩어리(`@@`)가 없으면 새 파일로 본다.** 실행 권한만 바뀐 검사 파일(`chmod +x`)은 `git diff -U0` 에 덩어리가 없어 `touched` 가 비고, 파일 전체가 새 검사가 된다. 실패 장면: 권한만 바꾼 PR 에서 그 파일의 기존 검사 수십 개가 "변이 미선언 새 검사" 로 REJECT 된다(fail-closed 지만 거짓 REJECT). 제안: 새 파일 여부는 `git cat-file -e <base>:<경로>` 로 따로 가른다.

8. **[Low] `self_test`·`_scratch_repo` — 실패를 삼키는 git 호출과 정리되지 않는 임시 폴더.** (a) `_scratch_repo` 마지막의 `git branch -f` 는 `base` 가 늘 `"HEAD"` 로 와서 `git branch -f HEAD` 가 되는데, git 은 `HEAD` 를 브랜치 이름으로 받지 않아 조용히 실패한다(죽은 코드 — 실제 기준 브랜치는 `scenario` 가 `base` 로 따로 만든다). (b) `commit` 은 종료 코드를 보지 않는다. 전역 commit 훅이 신원 허용 목록을 거는 환경에서는 bad-identity 시나리오의 커밋이 거절되어 새 커밋이 없고, 신원 항목이 "새 커밋 없음" PASS 를 내 시나리오가 BAD 로 찍힌다 — 하네스 결함처럼 보이지만 원인은 훅이다. (c) `root` 정리가 `try/finally` 밖이라 시나리오 중 예외가 나면 임시 저장소들이 남는다. 제안: 커밋 실패를 시나리오 오류로 적고, 임시 저장소에 `core.hooksPath` 를 빈 폴더로 두며, 정리를 `finally` 로 옮기고, 죽은 `git branch -f` 를 지운다.

9. **[Info] `run_baseline` — 없는 nodeid 를 걷어내는 재시도가 5번에서 끝나면 마지막 실행 결과를 버리고 수집 오류만 돌려준다.** 한 번에 보이는 없는 이름을 모두 걷으므로 5번을 넘길 일은 드물다. 넘기면 가드가 "찾지 못함" WARN 으로 건너뛰어진다. 가드 nodeid 의 존재는 `tests/test_mutation_spec.py` 가 pytest 안에서 먼저 보므로 실제 위험은 낮다. 제안: 재시도가 다하면 REJECT 로 적는다.

10. **[Info] `RENDER_SMOKE` — 가속 값을 부동소수 그대로(`!=`) 비교한다.** 하네스는 `fl / cap * 100` 으로 다시 계산해 화면 행의 `accel` 과 정확히 같기를 요구한다. 앱이 수학적으로 같은 `fl * 100 / cap` 으로 고치면 마지막 비트가 달라 모든 조합에서 거짓 위반이 난다. 제안: `math.isclose(rel_tol=1e-12)`.

11. **[Info] `interpreter` — 하네스 저장소의 `.venv` 를 워크트리 것보다 앞에 둔다.** 소스는 `PYTHONPATH` 가 워크트리 쪽으로 이기고 `sec_worktree` 가 임포트 출처를 확인하므로 의도된 선택이다. 다만 워크트리가 의존성(`pyproject.toml`·`uv.lock`)을 바꿨으면 메인 `.venv` 에 새 패키지가 없어 검사가 수집 오류로 REJECT 되고, 보고서는 환경이 아니라 검사 문제로 읽힌다. 제안: 의존성 파일이 바뀐 워크트리면 워크트리 `.venv` 를 우선하거나 그 사실을 보고서에 적는다.

12. **[Info] `sec_identity` — `%h|%ae|%ce` 를 `|` 로 나눈다.** 메일 로컬 부분에 `|` 가 들어간 커밋이면 `ValueError` 트레이스백이다. 드문 일이다. 제안: 구분자를 `%x00` 로.

13. **[Info] 설계 면에서 좋은 점** — 잡힘을 종료 코드 1 로만 세고, 용량 오류·메모리 상한·시간 초과·수집 오류를 "판정 불가" 로 따로 내며, 요청한 층의 SKIP 을 REJECT 로 올리고, 앵커 0회를 REJECT 로 둔 것은 모두 fail-closed 다. 기준선 플러그인이 임시 파일 + `os.replace` 로 결과를 남겨 반쪽 JSON 을 읽지 않는 것, 다중 편집의 첫 스냅샷만 원본으로 두는 것도 실제 사고에서 나온 방어다. 보안 표면은 없다 — 외부 입력은 사용자가 준 경로와 선언 파일이고, 셸을 거치지 않는 인자 목록으로 넘긴다.

## 테스트 커버리지

- `tests/test_verify_merge.py` — 작은 가짜 레포(`lib.py` + 검사 둘 + 변이 선언)로 잡힘과 눈먼 가드, 기준선 한 번 실행과 원상복구, 샤드 배정의 결정성과 빠짐없음, 병렬 모드의 판정 일치, `changed`·`direct` 범위 선택, 예산 판정, 트리 감시자 처치가 잡힘으로 세지지 않음, 자기 검증의 변이 시나리오 기준 비우기 등을 본다.
- `tests/test_ci_workflow.py` — 워크플로가 부르는 하네스 옵션과 gate 예산·잡 시간 상한의 산수.
- `tests/test_mutation_spec.py` — 선언의 정합성(앵커 1회·가드 존재·id 중복)과 `SELF_TEST_*` 앵커가 지금 코드에 있는지.
- 주 1회 `--self-test` — 진짜 레포로 하네스 판정 전체.
- 빈 곳(읽은 범위에서 찾지 못한 것): 시그널로 죽을 때의 복구(심층 리뷰 1), ruff 부재·실패 경로(심층 리뷰 2), 병렬 자식 사이의 감시자 기록 공유(심층 리뷰 3), 띄우기 도중 예외(심층 리뷰 4), porcelain 의 이름 바꾸기·따옴표 경로(심층 리뷰 6), 권한만 바뀐 검사 파일(심층 리뷰 7).

## 개선 제안

1. SIGTERM·SIGHUP 처리기와 복구 일지를 두거나, 하나씩 모드도 사본에서 돌린다(심층 리뷰 1).
2. ruff 와 기준 보관의 종료 코드를 판정에 넣는다(심층 리뷰 2).
3. 트리 감시자 기록을 자식 트리별로 세게 한다(심층 리뷰 3).
4. 띄우기 실패 때 자식을 정리하고, 시간 초과는 프로세스 그룹째 죽인다(심층 리뷰 4·5).
5. porcelain 을 `-z` 로 읽고, 새 파일 판정을 덩어리 유무가 아니라 기준 트리 존재로 한다(심층 리뷰 6·7).
6. 자기 검증의 커밋 실패를 드러내고 임시 폴더 정리를 `finally` 로 옮긴다(심층 리뷰 8).
7. 파일이 1,900줄을 넘는다. 품은 스크립트(`RENDER_SMOKE`·`PTY_SMOKE`)를 `scripts/templates/` 같은 별도 파일로 빼면 린트·편집이 쉬워진다. 다만 `scripts/templates/` 는 `FULL_TRIGGER_DIRS` 이므로 위치는 그 규칙과 함께 정한다.
