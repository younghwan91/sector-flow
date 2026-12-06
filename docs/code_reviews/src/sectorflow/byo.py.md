# src/sectorflow/byo.py

역할 — 콘솔 명령 `sector-flow-byo` 의 진입점이다. 사용자가 자기 증권사 키로 `sector-flow-collect`(BYO 수집기)를 돌려 채운 sqlite 에서 **수급 지도까지 한 명령**으로 간다: 수급만 페이로드(`scripts/sector_flow.py --flows-only` → `payload.json`) → 지도(`scripts/sector_map.py` → `map.html`) → (카드 생성기와 Playwright 가 있으면) 공유 카드 PNG(`scripts/map_card.py`). TimescaleDB·네트워크 없이 끝나며, 지도 전용 수집에는 수익률·시총이 없어 수치표·터미널 화면은 짓지 않는다. 운영 일일 배치와는 별개 경로이고, 안내 문서는 `docs/byo/quickstart.md` 다. 스크립트들은 `sectorflow.report_cli.script_path` 로 찾으므로 레포 체크아웃(`scripts/`)과 설치본(`sectorflow/_scripts/`) 모두에서 돈다.

## 공개 인터페이스

| 이름 | 시그니처·값 | 뜻 |
|---|---|---|
| `DEFAULT_DAYS` | `260` | 페이로드 기본 거래일 수(`sector_flow.py` 기본과 같다) |
| `CARD_SCRIPT` | `"map_card.py"` | 공유 카드 생성기 파일 이름 |
| `card(out: Path) -> str` | | 카드 생성기와 Playwright 가 다 있으면 `map_card.py --dir out` 을 돌리고, 결과 한 줄 설명을 돌려준다(예외를 올리지 않는다) |
| `cmd_map(a) -> int` | | `map` 하위 명령 본체 |
| `main(argv=None) -> int` | | argparse 진입점(`sector-flow-byo = "sectorflow.byo:main"`) |

비공개: `_script(name)`(못 찾으면 None), `_has_playwright()`(`importlib.util.find_spec("playwright")`), `_step(name, *args)`(스크립트를 `sys.executable` 로 돌려 종료 코드 반환), `_guard_out(out)`.

CLI

```
sector-flow-byo map --db <sqlite> --out <폴더> [--days N] [--asof YYYY-MM-DD] [--no-card]
```

| 옵션 | 필수 | 뜻 |
|---|---|---|
| `map` | 예(하위 명령, `required=True`) | sqlite → payload.json(수급만) → map.html (→ 카드) |
| `--db` | 예 | `sector-flow-collect` 가 채운 sqlite |
| `--out` | 예 | 쓸 폴더(없으면 만든다) |
| `--days` | 아니오(정수, 기본 260) | 싣는 거래일 수 — 저장된 날이 적으면 있는 만큼 |
| `--asof` | 아니오 | 이 기준일까지로(기본: 저장된 마지막 날) |
| `--no-card` | 아니오 | 공유 카드를 만들지 않는다 |

## 데이터 흐름

입력 — `--db` 의 sqlite(BYO 수집기가 쓴 표들: 지도 전용 수집이면 수급·종목 마스터 위주), 명령줄 인자. 환경 변수는 읽지 않는다(자식은 부모 환경을 물려받는다).

순서(`cmd_map`):

1. `out = Path(--out).expanduser().resolve()`, `db = Path(--db).expanduser()`. `db` 가 파일이 아니면 `SystemExit`(수집 명령 안내).
2. `_guard_out(out)` — `out/payload.json` 이 있으면 JSON 을 읽어 `flows_only` 가 참일 때만 계속한다. 아니면(배치·데모 리포트 폴더) `SystemExit`. 읽기 실패·형식 오류도 "수급만이 아님" 으로 보아 멈춘다.
3. `out.mkdir(parents=True, exist_ok=True)`.
4. `_step("sector_flow.py", "--db", db, "--days", N, [--asof D], "--flows-only", "--json", out/payload.json)` — 0 이 아니면 표준 오류에 "페이로드를 못 지었다(rc)" 를 찍고 그 rc 로 끝난다.
5. `_step("sector_map.py", "--payload", out/payload.json, "--html", out/map.html)` — 0 이 아니면 "지도를 못 지었다(rc)" 와 그 rc.
6. `--no-card` 가 아니면 `card(out)` — 생성기 없음/Playwright 없음이면 건너뛰는 문구, 있으면 `map_card.py --dir out` 을 돌려 rc 0 이면 `카드: out/map.png`, 아니면 "생성기가 rc 로 끝났다 — 지도는 그대로다". 결과 문구를 표준 출력에.
7. `✅ 브라우저로 연다: file://…/map.html` 을 표준 출력에, 0 반환.

출력 — `out/payload.json`(수급만, `flows_only: true`), `out/map.html`, 선택 `out/map.png`·`out/map_wide.png`. 표준 출력에 카드 결과·지도 주소, 표준 오류에 실패 문구.

```
--db sqlite --+
              v
   [_guard_out: 기존 payload.json 이 flows_only 인가]
              v
   sector_flow.py --flows-only --json out/payload.json   (rc!=0 -> 그 rc)
              v
   sector_map.py --payload ... --html out/map.html       (rc!=0 -> 그 rc)
              v
   card(): map_card.py --dir out  -> map.png, map_wide.png  (실패해도 0)
              v
   stdout: 카드 결과 한 줄, 브라우저 주소
```

## 호출 관계

호출하는 쪽:

- 콘솔 명령 `sector-flow-byo`(pyproject `[project.scripts]`), 모듈 실행(`python -m sectorflow.byo`, `if __name__ == "__main__"`).
- 안내 문서 `docs/byo/quickstart.md`, 저장소 `CLAUDE.md` 의 BYO 줄.
- 검사 `tests/test_byo_map.py`(`main`, `card`, `_script`·`_has_playwright` 를 monkeypatch).

부르는 쪽: `sectorflow.report_cli.script_path`, 자식 프로세스로 `scripts/sector_flow.py`·`scripts/sector_map.py`·`scripts/map_card.py`(설치본이면 `sectorflow/_scripts/` 사본). 설치본에는 `pyproject.toml` 의 `force-include` 로 `sector_flow.py`·`sector_map.py` 가 실린다. `map_card.py` 는 그 목록에 없으므로 설치본에서는 카드 단계가 "생성기가 없다" 로 건너뛰어진다.

## 불변식·단위·경계

- 덮어쓰기 경계 — 수급만이 아닌 `payload.json` 이 있는 폴더는 덮지 않는다(`test_byo_map_does_not_overwrite_a_report_folder`). 판정은 페이로드의 `flows_only` 참 여부 하나다.
- 지도 = 같은 페이로드의 `flowmap.build_map_data` — 이 모듈은 계산하지 않고 생성기를 차례로 부를 뿐이다. 단위·결측 규칙은 생성기 쪽(억원, 수량 × 종가 근사)을 따른다.
- 카드는 곁가지 — 카드의 어떤 실패도 종료 코드를 바꾸지 않는다(`test_card_runs_only_with_generator_and_playwright`).
- 날짜 — `--asof` 문자열을 검증하지 않고 `sector_flow.py` 에 넘긴다(형식 검사는 그쪽 몫). 시간대 처리 없음.
- 경로 — `--out` 은 `resolve()` 하고 `--db` 는 하지 않는다. 자식에 넘길 때는 둘 다 문자열이다.

## 오류 처리와 종료 코드

| 경우 | 결과 |
|---|---|
| `--db` 파일 없음 | `SystemExit("… 가 없다 — 먼저 sector-flow-collect universe·backfill --map-only 로 채운다")` → 종료 1 |
| `--out` 에 수급만이 아닌 페이로드 | `SystemExit(…덮지 않는다…)` → 종료 1 |
| 스크립트를 못 찾음 | `_step` 이 안내를 찍고 1 |
| 페이로드 생성 실패 | 그 자식의 rc(0 이 아님) |
| 지도 생성 실패 | 그 자식의 rc |
| 카드 실패·건너뜀 | 0(문구만 다르다) |
| argparse 오류 | 2 |
| 성공 | 0 |

자식 프로세스에 시간 상한은 없다. 재시도도 없다. 부분 실패 시 이미 쓴 파일(예: 새 `payload.json`)은 지우지 않는다(심층 리뷰 1).

## 심층 리뷰

1. **[Medium] `cmd_map` — 새 판과 옛 판의 파일이 한 폴더에 섞일 수 있다.** 생성기들은 `out` 안에 바로 쓴다. 같은 `--out` 으로 두 번째 실행을 하면서 `--asof` 를 바꾸었는데 `sector_map.py` 가 실패하면, 폴더에는 새 `payload.json` 과 **옛** `map.html` 이 남고 명령은 0 이 아닌 rc 로 끝난다. 사용자가 북마크한 `map.html` 을 열면 지난 기준일의 지도를 본다. 더 흔한 경우로, 지난 실행에서 카드를 찍었고 이번에는 `--no-card` 거나 Playwright 가 없으면 옛 `map.png`·`map_wide.png` 가 새 `map.html` 옆에 그대로 남는다(`card` 를 안 부르므로 `map_card.py` 의 "옛 카드 지우기" 도 안 돈다). 공유 카드가 지도와 다른 날을 보여 준다. 제안: 배치처럼 형제 임시 폴더에 지은 뒤 바꿔 끼우거나, 최소한 시작할 때 `map.html`·`map.png`·`map_wide.png` 를 지우고 카드를 건너뛸 때도 옛 카드를 지운다.

2. **[Low] `card` — 날짜 이름 폴더에서 카드 생성기의 거절이 실패처럼 보인다.** `scripts/map_card.py` 의 `main` 은 `--out` 없이 받은 `--dir` 의 이름이 `YYYY-MM-DD` 이면 "게시된 폴더" 로 보고 종료 2 로 거절한다. BYO 사용자가 `--out data/2026-11-20` 처럼 날짜로 폴더 이름을 지으면 카드는 늘 "생성기가 2 로 끝났다 — 지도는 그대로다" 로 끝난다. 2 는 그 스크립트에서 "Playwright·Chromium 없음" 과도 겹치는 코드라 사용자는 원인을 알 수 없다. 제안: `card` 가 `--out out` 을 명시해서 넘기거나(그 거절은 배치의 게시 폴더 보호용이다), 카드 생성기의 거절 코드를 따로 둔다.

3. **[Low] `_step` — 자식 프로세스에 시간 상한이 없다.** `subprocess.run` 에 `timeout` 이 없어 `sector_flow.py` 가 큰 sqlite 에서 멈추면 명령도 끝나지 않는다. 사용자가 직접 치는 명령이라 Ctrl-C 로 끊을 수 있고 배치에는 쓰이지 않으므로 낮음이다. 제안: 넉넉한 상한(예: 단계당 30분)과 시간 초과 안내.

4. **[Low] `cmd_map` — `--days` 를 검증하지 않는다.** 0·음수를 그대로 생성기에 넘긴다. 생성기가 어떤 오류를 내는지는 그쪽 구현에 달려 있어 이 모듈이 주는 안내가 없다. 제안: `type=` 에 양의 정수 검사를 둔다.

5. **[Info] `_guard_out` — 판정이 보수적이다(좋은 쪽).** 읽을 수 없거나 JSON 이 아니거나 dict 가 아니면(`AttributeError`) "수급만이 아님" 으로 보아 멈춘다. 실 리포트 폴더를 덮을 길을 막는다. 다만 사용자가 지운 뒤 다시 하라는 안내가 메시지에 없다(다른 `--out` 만 권한다).

6. **[Info] 설치본의 카드 단계** — `map_card.py` 는 wheel `force-include` 목록에 없어 설치본에서는 늘 "이 설치본에 카드 생성기가 없다 — 건너뛴다" 가 된다. 모듈 머리말("아직 없는 설치본도 있다")과 맞는 동작이지만, 안내 문구가 다시 설치하라는 뜻으로 읽히지 않게 "체크아웃에서만 된다" 를 덧붙이면 덜 헷갈린다.

7. **[Info] 보안** — 자식은 `sys.executable` 와 인자 목록으로 띄워 셸을 거치지 않는다. 네트워크를 쓰지 않는다(카드 생성기도 파일 밖 요청을 막는다). 키·토큰을 다루지 않는다(수집은 별도 명령).

## 테스트 커버리지

- `tests/test_byo_map.py` — 합성 데모 DB 를 지도 전용 수집 모양으로 비운 sqlite(`tests/test_flows_only.py` 의 `map_only_db`)로: 끝까지(`test_byo_map_end_to_end` — 지도 데이터 = `build_map_data(P)`), `--days`·`--asof`(`test_byo_map_respects_days_and_asof`), 카드 분기(`test_card_runs_only_with_generator_and_playwright`, `test_card_skipped_when_the_install_has_no_generator`), 리포트 폴더 보호(`test_byo_map_does_not_overwrite_a_report_folder`), 페이로드 실패 시 멈춤(`test_byo_map_stops_when_the_payload_fails`), 콘솔 명령 등록(`test_byo_is_a_console_script`).
- 빈 곳: 지도 단계 실패 시 옛 `map.html` 이 남는 경우와 옛 카드 잔존(심층 리뷰 1), 날짜 이름 폴더에서의 카드 거절(심층 리뷰 2), `--days` 경계값이 검사되지 않는다.

## 개선 제안

1. 형제 임시 폴더에 짓고 바꿔 끼우거나, 최소한 시작 시 옛 산출물을 지운다(심층 리뷰 1).
2. `card` 가 `--out` 을 명시하거나 생성기의 거절 코드를 분리한다(심층 리뷰 2).
3. 자식 단계에 시간 상한을 두고 `--days` 를 검증한다(심층 리뷰 3·4).
