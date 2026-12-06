# src/sectorflow/report_cli.py

리포트 생성기 네 개를 콘솔 진입점으로 노출하는 얇은 다리다. 생성기 본체(`scripts/sector_flow.py`·`scripts/sector_numbers.py`·`scripts/completeness_gate.py`·`scripts/verify_report.py`)는 저장소 `scripts/` 에 있고 wheel 은 `src/sectorflow` 만 담는다. 파일을 옮기면 크론·테스트·다른 작업의 경로가 모두 바뀌므로 옮기지 않고, 대신 wheel 빌드가 그 파일들을 `sectorflow/_scripts/` 로 복사하며(`pyproject.toml` 의 `force-include`), 이 모듈이 설치본이면 그 사본을, 저장소 체크아웃이면 `scripts/` 원본을 `runpy` 로 `__main__` 처럼 돌린다. 템플릿은 스크립트가 `__file__` 기준 옆 `templates/` 에서 찾으므로 그대로 따라온다. 표준 라이브러리(`runpy`·`sys`·`pathlib`)만 쓴다.

## 공개 인터페이스

| 함수 | 콘솔 진입점(`pyproject.toml`) | 돌리는 파일 |
|---|---|---|
| `payload() -> None` | `sector-flow-payload` | `sector_flow.py`(payload.json · viewer.html) |
| `numbers() -> None` | `sector-flow-numbers` | `sector_numbers.py`(numbers.html) |
| `gate() -> None` | `sector-flow-gate` | `completeness_gate.py` |
| `verify() -> None` | `sector-flow-verify` | `verify_report.py` |
| `script_path(name: str) -> Path` | — | `_HERE/_scripts/<name>` → `_HERE.parents[1]/scripts/<name>` 순서로 첫 번째 있는 파일. 없으면 `SystemExit(메시지)`. |

내부: `_HERE`(이 파일의 폴더, `resolve()` 됨), `_run(name)`(`script_path` → `sys.argv[0]` 교체 → `runpy.run_path(path, run_name="__main__")`).

각 진입점의 옵션은 돌리는 스크립트의 `argparse` 가 정한다 — 이 모듈은 `sys.argv[1:]` 를 건드리지 않고 그대로 넘긴다(예: `tests/test_packaging.py` 가 `payload()` 에 `--help` 를 넘겨 `--from-json` 이 보이는지 본다).

## 데이터 흐름

```
콘솔 진입점 (예: sector-flow-payload --db x --json out/payload.json)
  -> report_cli.payload()
  -> _run("sector_flow.py")
       script_path:
         1) <패키지폴더>/_scripts/sector_flow.py   (wheel 설치본)
         2) <패키지폴더>/../../scripts/sector_flow.py (저장소 체크아웃: src/sectorflow -> 저장소 루트)
         둘 다 없으면 SystemExit("... 를 찾지 못했다 ...")
       sys.argv[0] = 찾은 경로 (스크립트의 사용법·__file__ 계산이 맞게)
       runpy.run_path(경로, run_name="__main__")
  -> 스크립트가 자기 인자로 읽고 쓰기(DB·payload.json·HTML)를 한다
  -> 스크립트의 sys.exit(n) 은 SystemExit 으로 그대로 올라와 프로세스 종료 코드가 된다
```

- 읽는 것: 파일 시스템의 스크립트 존재 여부. 환경 변수는 읽지 않는다(스크립트가 읽는다).
- 쓰는 것: `sys.argv[0]`. 파일·표준 출력 없음.

## 호출 관계

부르는 쪽

- `pyproject.toml` `[project.scripts]` — `sector-flow-payload`·`sector-flow-numbers`·`sector-flow-gate`·`sector-flow-verify`.
- `tests/test_packaging.py` — AST 로 각 함수가 `_run` 에 넘기는 파일 이름을 읽어 force-include 목록에 있는지 확인(`_runs`), 체크아웃에서 `payload()` 가 저장소 스크립트를 도는지(`test_entry_point_runs_the_repo_script_in_a_checkout`), 진짜 wheel 을 풀어 `script_path('sector_flow.py')` 가 설치본 안을 가리키고 네 진입점이 합성 DB 에서 끝까지 도는지(`test_built_wheel_makes_a_report_from_its_own_copy`).
- 배치(`scripts/daily_report.sh`)는 저장소에서 스크립트를 직접 부른다고 저장소 `CLAUDE.md` 가 적는다. 이 모듈은 설치본 사용자 경로다.

부르는 것: `runpy.run_path`, 그리고 간접으로 위 네 스크립트.

## 불변식·단위·경계

- 설치본 사본(`_scripts`)이 저장소 원본보다 **먼저**다. 설치본 안에서 저장소 경로가 우연히 맞아도 사본이 이긴다.
- 체크아웃 판정은 `_HERE.parents[1]` 이 저장소 루트라는 레이아웃 전제(`src/sectorflow/`)에 기댄다.
- `runpy.run_path` 는 일반 파일 경로를 받으면 그 폴더를 `sys.path` 에 넣지 않는다. 그래서 스크립트가 옆 파일(예: `krx_calendar.py`·`krx_truth.py`)을 쓰려면 `__file__` 기준 경로로 직접 읽어야 한다. `tests/test_packaging.py::test_shipped_code_import_closure_stays_inside_the_wheel` 이 그 꼴(`os.path.join(here, "x.py")`)을 검사해 이 전제를 지킨다.
- 종료 코드 계약(예: 완전성 관문의 75 = 나중에 다시)은 스크립트의 `sys.exit` 가 그대로 전달하므로 보존된다.

## 오류 처리와 종료 코드

- 스크립트를 못 찾으면 `SystemExit(메시지)` → 종료 1, 메시지는 표준 오류.
- 스크립트 안의 예외·`SystemExit` 는 잡지 않고 그대로 올린다. 정상 종료면 진입점이 `None` 을 돌려 종료 0.
- 재시도·타임아웃 없음.

## 심층 리뷰

1. [Low] `script_path` — 설치본에서 `_scripts` 가 없을 때(손상된 설치, 다른 빌드 백엔드로 만든 wheel) 두 번째 후보 `_HERE.parents[1] / "scripts"` 는 `site-packages` 의 부모(예: `lib/python3.x/scripts` 또는 가상환경 레이아웃에 따라 다른 폴더)를 가리킨다. 그 자리에 우연히 같은 이름의 파일이 있으면 엉뚱한 스크립트를 `__main__` 으로 실행한다. 지금 레이아웃에서 그런 파일이 있을 가능성은 낮지만, 실패를 '못 찾음' 으로 닫지 않고 '다른 것을 실행' 으로 여는 꼴이다. 제안: 두 번째 후보는 `_HERE.parents[1] / "pyproject.toml"` 이 있고 그 안의 `name = "sector-flow"` 가 맞을 때만 쓴다(저장소 체크아웃 확인).

2. [Low] `script_path`(우선순위) — 체크아웃 안에 어쩌다 패키지 폴더 안 `_scripts/` 가 생기면(예: wheel 을 소스 트리에 풀어 본 경우) 낡은 사본이 저장소 원본을 이긴다. 개발자가 스크립트를 고쳐도 진입점은 옛 코드를 돈다. `.gitignore` 에 이 폴더가 있는지는 확인하지 않았다. 제안: 체크아웃 판정(1번의 `pyproject.toml` 확인)이 참이면 저장소 원본을 먼저 쓰거나, `_scripts` 와 원본이 둘 다 있으면 경고를 표준 오류에 낸다.

3. [Info] `_run` — `sys.argv[0]` 을 전역으로 바꾼다. 진입점 프로세스 하나에서 한 번만 불리므로 문제가 없지만, 테스트처럼 같은 프로세스에서 여러 진입점을 부르면 앞의 값이 남는다(테스트는 서브프로세스로 돌려 피한다).

4. [Info] `runpy` 실행 — 스크립트가 `if __name__ == "__main__":` 아래에서 모듈 수준 전역을 기대하는 꼴은 `run_path` 의 새 네임스페이스에서 그대로 동작한다. 다만 스크립트 안의 `pickle`·`multiprocessing` 처럼 `__main__` 모듈 이름으로 객체를 찾는 기능은 `run_path` 의 임시 모듈에서 어긋날 수 있다. 지금 네 스크립트에 그런 사용이 있는지는 이번 검토 범위 밖이다.

5. [Info] 설계 — 파일을 옮기지 않고 빌드 때 복사하는 결정은 크론·테스트 경로 안정성을 지키는 합리적 절충이며, `tests/test_packaging.py` 가 선언(진입점 ↔ force-include ↔ 원본 존재 ↔ import 폐포)과 실물(wheel 빌드 후 실행)을 둘 다 검사해 이 다리가 끊기면 바로 드러난다.

보안: 실행 대상은 패키지 안 또는 저장소 안의 고정 이름 파일뿐이다(1번 예외). 동시성: 해당 없음.

## 테스트 커버리지

- `tests/test_packaging.py` — `test_every_console_script_resolves`, `test_report_entry_points_ship_their_script_and_templates`, `test_entry_point_runs_the_repo_script_in_a_checkout`, `test_built_wheel_makes_a_report_from_its_own_copy`(설치본 사본 경로 단언 포함).

빈틈

- 두 후보가 모두 없을 때의 `SystemExit` 메시지(1번), 둘 다 있을 때의 우선순위(2번)를 보는 단위 테스트가 없다. `_HERE` 를 임시 폴더로 바꿔 끼우는 테스트로 쉽게 덮인다.

## 개선 제안

1. 체크아웃 판정을 `pyproject.toml` 확인으로 좁혀 엉뚱한 `scripts/` 실행을 막는다(리뷰 1).
2. 사본과 원본이 둘 다 있을 때의 우선순위를 정하고 경고한다(리뷰 2).
3. `script_path` 의 세 경우(사본만, 원본만, 둘 다 없음)를 단위 테스트로 고정한다.
