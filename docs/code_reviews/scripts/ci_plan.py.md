# scripts/ci_plan.py

역할 — GitHub Actions CI(`.github/workflows/ci.yml`)의 첫 잡 `plan` 이 부르는 작은 판정기다. 이번 실행이 "문서만 바뀐 실행(`docs`)" 인지 "코드 실행(`code`)" 인지와 test 잡의 파이썬 판 matrix 를 정해 `$GITHUB_OUTPUT` 형식(`kind=…`, `python=[…]`)으로 찍는다. 워크플로 `paths` 필터 대신 잡 단위 건너뛰기를 쓰는 이유는 배포 관문(`pull-all --ci-gate`)이 머리 커밋의 체크만 보기 때문이다 — 워크플로째 건너뛰면 빨간 코드 커밋 위에 문서 커밋 하나로 관문을 지나간다. 그래서 push(main)는 직전 커밋이 아니라 **마지막으로 초록이었던 main 커밋**(`--verified`)과 견준다. 또 코드 머지 한 번(PR 실행 + main 실행)의 잡별 청구 분 표 `MERGE_JOBS` 와 상한 `MERGE_MINUTES_MAX` 의 정본이며, `--minutes` 로 그 표를 찍는다. `uv sync` 전에 러너의 시스템 `python3` 로 돌기 때문에 표준 라이브러리만 쓴다.

## 공개 인터페이스

상수

| 이름 | 값 | 뜻 |
|---|---|---|
| `PY_PR` | `["3.13"]` | PR 코드 실행의 test 잡 판(위 끝) |
| `PY_DOCS` | `["3.13"]` | 문서 실행의 test 잡 판 |
| `PY_GATE` | `"3.11"` | main gate 잡의 판(`requires-python` 하한) |
| `PY_ALL` | 위 셋의 정렬 합집합 | 검사가 matrix 축과 대조 |
| `MERGE_MINUTES_MAX` | `80` | 코드 머지 한 번의 분 상한 |
| `MERGE_JOBS` | `{"pull_request": {plan, check-identity, test, mutations-pr}, "push": {plan, check-identity, gate, pages}}` | 잡별 분 |

함수

| 시그니처 | 뜻 |
|---|---|
| `merge_minutes() -> int` | `MERGE_JOBS` 전체 합 |
| `is_doc(path: str) -> bool` | 코드가 실행하지 않는 파일 — `docs/` 아래, `LICENSE`, 뿌리의 `*.md` |
| `changed_since(event, base_ref, verified) -> set[str] \| None` | 견줄 기준 이후 바뀐 파일, 기준을 믿을 수 없으면 None |
| `plan(event, changed) -> dict[str, str]` | `{"kind": "docs"\|"code", "python": JSON 목록}` |
| `main(argv=None) -> int` | CLI |

비공개: `_git(*args)`(실패하면 None), `_changed(base)`(`git diff --no-renames --name-only base HEAD`).

CLI

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--event` | 없음(`--minutes` 가 아니면 필수) | `github.event_name` |
| `--minutes` | 꺼짐 | 분 표를 찍고 끝낸다 |
| `--base` | `origin/main` | PR 기준 브랜치 |
| `--verified` | `""` | 마지막으로 초록이었던 main 커밋(없으면 전체) |

## 데이터 흐름

입력 — 명령줄 인자, 현재 작업 폴더의 git 저장소(HEAD, 기준 ref). 워크플로는 `fetch-depth: 0` 으로 체크아웃하고, push 이벤트면 `gh run list --workflow ci.yml --branch main --event push --status success --limit 1` 의 `headSha` 를 `--verified` 로 넘긴다(조회 실패는 `|| true` 로 빈 값).

순서(`main`):

1. `--minutes` 면 이벤트별 합과 머지당 합·상한을 찍고 0.
2. `--event` 없으면 argparse 오류(2).
3. `changed_since(event, base, verified)`:
   - `pull_request` → `git merge-base <base> HEAD` → `_changed(merge-base)`. merge-base 실패면 None.
   - `push` 이고 `verified` 가 있으면 → `_changed(verified)`(트리를 견주므로 조상 여부는 보지 않는다; 없는 커밋이면 `git diff` 실패로 None).
   - 그 밖(빈 `verified`, 다른 이벤트) → None.
   - `_changed` 는 `--no-renames` 로 옮긴 파일의 옛 이름과 새 이름을 둘 다 센다(코드를 `docs/` 로 옮겨도 문서로 보이지 않게).
4. `plan(event, changed)` — `changed` 가 비어 있지 않고 전부 `is_doc` 이면 `docs`(판 `PY_DOCS`), 아니면 `code`(판 `PY_PR`). None·빈 집합은 `code`("모르면 전체").
5. 표준 오류에 요약 한 줄, 표준 출력에 `kind=…`, `python=[…]` 두 줄(워크플로가 `>> "$GITHUB_OUTPUT"` 로 받는다). 0.

출력 — 표준 출력 두 줄. 워크플로가 `needs.plan.outputs.kind`·`python` 으로 잡 조건과 matrix 를 정한다: test 는 PR 이거나 `kind == docs`, gate 는 push 이고 `kind != docs`, mutations-pr 는 PR 이고 `kind != docs`.

```
event, base, verified
   |
   +-- pull_request: merge-base(base, HEAD) --+
   +-- push + verified: verified -------------+--> git diff --no-renames --name-only <기준> HEAD
   +-- 그 밖: None                            |
   v                                          v
 changed (None | set) --plan--> kind = docs  (비어 있지 않고 전부 is_doc)
                                     = code  (그 밖, None 포함)
                                python = PY_DOCS | PY_PR
   v
 stdout: kind=..., python=[...]   -> $GITHUB_OUTPUT
```

## 호출 관계

- 호출하는 쪽: `.github/workflows/ci.yml` 의 `plan` 잡(`python3 scripts/ci_plan.py --event … --base "origin/<base_ref or main>" --verified "$verified" >> "$GITHUB_OUTPUT"`). 저장소 `CLAUDE.md` 가 `scripts/ci_plan.py --minutes` 로 머지당 분 상한을 보라고 적는다. `scripts/verify_merge.py` 의 `budget_verdict` 메시지가 이 파일을 가리킨다(호출은 아니다).
- 검사: `tests/test_ci_plan.py`(진짜 git 저장소로 판정), `tests/test_ci_workflow.py`(`MERGE_JOBS`·`MERGE_MINUTES_MAX`·`merge_minutes` 를 워크플로의 잡 목록·`timeout-minutes`·`--budget-min`·머리말 숫자와 대조).
- 부르는 쪽: `git`(서브프로세스)뿐이다.

## 불변식·단위·경계

- 귀납 — push 는 마지막 초록 main 커밋과 **트리**를 견준다. 초록 실행의 코드 트리는 전체 검증을 받았거나 받은 트리와 같으므로, 그 사이가 문서뿐인 머리는 전체 변이를 다시 돌 필요가 없다. 빨간 커밋이 끼어 있으면 그 커밋은 초록이 아니라 기준이 되지 못하고, 차이에 코드가 섞여 `code` 가 된다(`test_docs_commit_on_top_of_a_red_code_commit_still_runs_everything`).
- 모르면 전체 — 기준 없음·`gh` 실패(빈 값)·없는 커밋·같은 커밋 재실행(빈 차이)·다른 이벤트·갈라진 초록 모두 `code`(`test_unknown_base_runs_everything`).
- 문서의 정의 — `docs/` 아래 전부(그림·CSV 포함), `LICENSE`, 뿌리의 `.md`. `tests/` 안의 `.md`(픽스처일 수 있다)·`research/` 의 `.md` 는 코드다(`test_only_root_markdown_and_docs_count_as_documents`).
- 분 단위 — `MERGE_JOBS` 의 값은 잡마다 GitHub 이 올림해 세는 분이다. 상한은 청구가 아니라 피드백 속도 기준(공개 레포라 표준 러너 분은 무료라고 주석이 적는다).
- 판 — PR 은 위 끝(3.13), main gate 는 아래 끝(3.11) — 한 머지가 양 끝을 한 번씩 돈다(`test_python_lists_match_the_workflow_matrix_axis`).

## 오류 처리와 종료 코드

- `_git` 은 종료 코드가 0 이 아니면 None 을 돌려주고, 호출자는 None 을 "모름" 으로 보아 `code` 로 간다(fail-closed).
- `main` — 성공 0, `--event` 누락은 argparse 오류 2. 예외가 나면 트레이스백으로 1 — plan 잡이 빨개지고 그 빨강이 배포 관문을 막는다(워크플로 머리말). 스텝은 성공했는데 출력이 비는 경우에는 잡 조건을 `!= 'docs'` 로 써 두어 gate·mutations-pr 쪽(전체)으로 간다.
- 시간 상한·재시도 없음(`subprocess.run` 에 `timeout` 없음). 잡 상한 5분이 바깥에서 건다.

## 심층 리뷰

1. **[Low] `plan` — `event` 인자를 쓰지 않는다.** 시그니처는 `plan(event, changed)` 지만 본문은 `changed` 만 본다. 이벤트별 판단은 `changed_since` 가 이미 했고, PR·push 의 판 차이도 없다(`PY_DOCS` 와 `PY_PR` 가 같은 값). 읽는 이는 이벤트에 따라 다른 결과가 나온다고 오해할 수 있다. 제안: 인자를 지우거나, 쓰지 않는 이유를 독스트링에 적는다.

2. **[Low] `is_doc` — 코드·검사가 읽는 `docs/` 파일도 문서로 센다.** `docs/formulas.md`(`tests/test_docs_refs.py` 가 코드 인용을 대조), `docs/SCREENSHOTS.md`(`tests/test_screenshots_fresh.py` 의 원장), docs/images 와 docs/brand 의 그림(`site/build.py` 가 랜딩에 싣는다)은 동작에 닿는다. `docs` 실행도 test 잡의 pytest 는 돌고 Pages 는 별도 워크플로라 대부분 덮이지만, 변이 주입(gate·mutations-pr)은 건너뛴다. 가드가 문서를 읽는 변이(예: 문서 대조 검사를 가드로 둔 변이)가 문서 변경만으로 눈멀게 되어도 그 커밋에서는 드러나지 않고, 다음 코드 커밋의 전체 실행에서야 드러난다. 영향은 늦게 알게 되는 것뿐이고 배포 관문을 뚫지는 않는다(다음 코드 커밋 전까지 코드 트리가 같다). 제안: 이 한계를 머리말에 적거나, 검사가 읽는 문서 경로를 코드로 분류하는 목록을 둔다.

3. **[Low] `_git` — 시간 상한이 없다.** `git diff`·`merge-base` 가 멈출 일은 드물지만, 걸리면 plan 잡 상한(5분)까지 기다린다. 제안: `timeout=60` 과 그때 None.

4. **[Info] `changed_since` — 조상 여부를 보지 않는 것은 의도다.** 갈라진 초록(강제 푸시 뒤의 옛 초록)과 견주면 트리 차이에 코드가 섞여 `code` 가 된다. 갈라진 초록과 트리가 우연히 같으면 `docs` 가 될 수 있는데, 그 경우에도 같은 코드 트리가 초록이었으므로 귀납이 성립한다. 검사(`test_unknown_base_runs_everything`)는 트리가 다른 갈라진 초록이 `code` 가 되는 쪽을 본다.

5. **[Info] 출력 형식** — `python=["3.13"]` 처럼 JSON 을 한 줄로 내므로 `$GITHUB_OUTPUT` 의 한 줄 형식에 맞는다. 값에 줄바꿈이 들어갈 길은 없다.

6. **[Info] 정확성** — `--no-renames` 로 옮긴 파일의 양쪽 이름을 다 세는 처리는 "코드를 `docs/` 로 옮긴 커밋" 을 문서로 오판하지 않게 하는 핵심이고 검사(`test_moving_code_into_docs_is_not_a_docs_change`)가 있다. 빈 차이를 `code` 로 보는 것도 재실행 안전을 지킨다. 보안 표면은 없다(외부 입력은 이벤트 이름·ref·sha 이고 셸을 거치지 않는 인자 목록으로 넘긴다).

## 테스트 커버리지

- `tests/test_ci_plan.py` — 문서 판정 표(`test_only_root_markdown_and_docs_count_as_documents`), 빨간 코드 위 문서 커밋(`test_docs_commit_on_top_of_a_red_code_commit_still_runs_everything`), 검증된 트리 위 문서(`test_docs_commit_on_top_of_a_verified_tree_skips`), 모르면 전체(`test_unknown_base_runs_everything`), 코드 옮기기(`test_moving_code_into_docs_is_not_a_docs_change`), PR merge-base(`test_pull_request_compares_to_merge_base_and_picks_python`), CLI 출력(`test_cli_prints_github_output_lines`), 판 목록(`test_python_lists_match_the_workflow_matrix_axis`).
- `tests/test_ci_workflow.py` — 분 표가 상한 이하이고 머리말 숫자와 같음(`test_code_merge_stays_under_the_minutes_ceiling`), 모든 잡이 표에 있음(`test_every_job_is_on_the_minutes_table`), gate 예산 산수(`test_full_gate_is_one_job_and_its_budget_adds_up`) 등.
- 빈 곳: `--minutes` 출력 자체와 `_git` 실패(git 없음) 경로는 직접 검사가 없다. 문서로 분류되지만 검사가 읽는 파일(심층 리뷰 2)을 다루는 규칙도 검사가 없다.

## 개선 제안

1. `plan` 의 쓰지 않는 `event` 인자를 정리한다(심층 리뷰 1).
2. 검사·빌드가 읽는 `docs/` 파일의 분류 한계를 문서화하거나 예외 목록을 둔다(심층 리뷰 2).
3. `_git` 에 시간 상한을 둔다(심층 리뷰 3).
