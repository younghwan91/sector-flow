# scripts/sector_map.py

역할 — 수급 지도 페이지 생성기다. `payload.json` 을 읽어 `sectorflow.flowmap.build_map_data` 로 지도 데이터를 짓고, 템플릿 `scripts/templates/sector_map.html` 의 자리표시(`__DATA__`·`__BASIS__`·`__SOURCE__`·`__DEMO_NOTICE__`)에 심어 `map.html` 을 쓴다(수치표·뷰어와 같은 "`const D = ...;` 한 줄" 방식). 계산은 하지 않고 직렬화·치환·쓰기만 한다. 일일 배치(`scripts/daily_report.sh`)의 부속 산출물, BYO 명령(`sector-flow-byo map`)의 둘째 단계, 합성 데모(`sectorflow.demo._stamp`)·공개 랜딩(`site/build.py`)·날짜 카드(`scripts/day_cards.py`)의 지도 생성에 쓰인다. wheel 에는 `sectorflow/_scripts/sector_map.py` 로 실린다(pyproject `force-include`).

## 공개 인터페이스

| 이름 | 시그니처·값 | 뜻 |
|---|---|---|
| `SOURCE` | 문자열 | 배치(실데이터) 지도·카드의 출처 줄 |
| `BYO_SOURCE` | `"…({broker} API로 각자 수집)…"` | BYO 어댑터 지도의 출처 줄(어댑터 이름이 들어간다) |
| `DEMO_SOURCE` | 문자열 | 합성 데모의 출처 줄("실데이터 아님") |
| `TEMPLATE` | 경로 | 이 파일 옆 `templates/sector_map.html` |
| `render(data: dict, template: str) -> str` | | 지도 데이터·표지를 템플릿에 심는다. JSON 의 `</` 는 `<\/` 로 바꾼다 |
| `main(argv=None) -> int` | | CLI |

CLI

```
python scripts/sector_map.py --payload <payload.json> --html <map.html>
```

| 옵션 | 필수 | 뜻 |
|---|---|---|
| `--payload` | 예 | `sector_flow.py` 가 만든 `payload.json` |
| `--html` | 예 | 쓸 `map.html` |

## 데이터 흐름

1. 머리에서 `sys.path` 에 저장소 `src` 를 넣는다(체크아웃에서 직접 실행할 때). `sectorflow.basis`(`DATA_BASIS_SHORT`, `DEMO_NOTICE`)와 `sectorflow.flowmap.build_map_data` 를 임포트한다.
2. `main` — `--payload` 를 UTF-8 JSON 으로 읽는다(키는 `flowmap` 이 쓰는 `dates`·`sectors`·`markets`·`flows`·`detail`·`detail_labels`·`capability`·`venue`·`demo`·`sector_source`).
3. `build_map_data(P)` — 시장 × 창 보기, 타임랩스, 시간 흐름, 표지(`basis`·`broker`·`demo` 등)를 담은 dict.
4. `render(data, template)`:
   - `json.dumps(data, ensure_ascii=False, separators=(",", ":"))` 후 `</` → `<\/`(스크립트 블록이 닫히지 않게).
   - `__DATA__` → JSON, `__BASIS__` → `data["basis"]`(없으면 `DATA_BASIS_SHORT`), `__SOURCE__` → 데모면 `DEMO_SOURCE`, `broker` 가 있으면 `BYO_SOURCE.format(broker=…)`, 아니면 `SOURCE`, `__DEMO_NOTICE__` → `DEMO_NOTICE`. 체인된 `str.replace` 로 이 순서대로 치환한다.
5. `--html` 에 UTF-8 로 쓰고, 표준 출력에 `wrote <경로>  (asof <기준일>, <N> KB)` 한 줄.

```
payload.json --json.load--> P --build_map_data--> data (dict)
                                                    |
templates/sector_map.html --read--> template        |
                                     \              v
                                      render: __DATA__/__BASIS__/__SOURCE__/__DEMO_NOTICE__ 치환
                                                    v
                                              map.html (UTF-8)  + stdout 한 줄
```

## 호출 관계

호출하는 쪽:

- `scripts/daily_report.sh` — `UV_OFFLINE=1 _bounded 2m … python scripts/sector_map.py --payload $BUILD/payload.json --html $BUILD/map.html`(실패는 `SIDE_FAIL` 로 75 경고, 리포트는 게시). 이어서 `verify_report.py --layers M` 이 지도를 독립 대조한다.
- `src/sectorflow/byo.py` — `_step("sector_map.py", …)`.
- `src/sectorflow/demo.py` — `_stamp` 가 `_run("sector_map.py", …)`, `_fingerprint` 가 파일과 템플릿을 해시.
- `site/build.py` — `_sector_map()` 이 `importlib` 로 불러 `render`·`build_map_data`·`TEMPLATE` 을 쓴다(랜딩 `map.html` 과 날짜 쪽 `d/<날짜>/map.html`).
- `scripts/day_cards.py` — `_load("sector_map")` 로 `render`·`build_map_data`·`TEMPLATE`.
- 검사: `tests/test_map_card.py`(모듈을 `spec_from_file_location` 으로 불러 `render`·`SOURCE`·`DEMO_SOURCE`·`TEMPLATE`), `tests/test_byo_map.py`(BYO 경로 끝까지), `tests/test_demo.py`(`test_demo_has_map`), `tests/test_site.py`(랜딩의 명령이 이 스크립트 옵션과 맞는지 `drift` 로 본다). 
- `scripts/day_cards.py` 의 `WATCHED` 와 `docs/SCREENSHOTS.md` 원장이 이 파일을 감시 경로로 갖는다(바뀌면 날짜 카드 재촬영).

부르는 쪽: `sectorflow.flowmap.build_map_data`, `sectorflow.basis`.

## 불변식·단위·경계

- 이 파일은 숫자를 바꾸지 않는다 — 지도 데이터는 `build_map_data(P)` 그대로다(`tests/test_byo_map.py` 가 HTML 에서 꺼낸 `D` 가 `build_map_data` 결과와 같음을 본다).
- 출처 줄 선택 순서 — 데모가 먼저, 그다음 BYO(`broker` 있음), 마지막 배치. 데모 지도에는 실데이터 출처가 나가지 않는다(`test_card_has_basis_line`).
- 스크립트 탈출 — JSON 안의 `</` 를 모두 `<\/` 로 바꾸어 `</script>` 가 데이터 안에서 블록을 닫지 못하게 한다.
- 인코딩 — 읽기·쓰기 모두 UTF-8, `ensure_ascii=False`.
- 빈 페이로드 — `build_map_data` 가 빈 창·None 기준일을 돌려주고, 출력 줄은 `asof None` 이 된다(예외 없음).

## 오류 처리와 종료 코드

- 파일 없음·JSON 오류·`build_map_data` 의 `KeyError` 는 잡지 않고 트레이스백으로 끝난다(종료 1).
- argparse 오류는 2, 성공은 0(`raise SystemExit(main())`).
- 쓰기는 대상 파일을 직접 연다(임시 파일·rename 없음).
- 배치에서는 `_bounded` 의 2분 상한(`KR_QUANT_MAP_TIMEOUT`)이 바깥에서 건다. 이 스크립트 자신에는 시간 상한이 없다.

## 심층 리뷰

1. **[Low] `render` — 데이터를 먼저 넣고 자리표시를 나중에 바꾸어, 데이터 안의 자리표시 글자도 바뀐다.** `template.replace("__DATA__", blob)` 뒤의 `.replace("__BASIS__", …)`·`.replace("__SOURCE__", …)`·`.replace("__DEMO_NOTICE__", …)` 는 이미 들어간 JSON 문자열까지 훑는다. 섹터 이름·기관 세부 라벨·BYO `broker_labels` 등 페이로드 문자열에 `__SOURCE__` 같은 글자가 들어 있으면 그 값이 출처 문장으로 바뀐다. 지금 대체 문자열에는 큰따옴표가 없어 JSON 은 깨지지 않지만 데이터는 조용히 바뀐다. 벤더 업종명·어댑터 상수에서 나올 일은 드물다. 제안: 표지 자리표시를 먼저 바꾸고 `__DATA__` 를 마지막에 바꾸거나, 한 번에 도는 `re.sub` 치환 표로 바꾼다.

2. **[Low] `render` — 표지 문자열을 HTML 이스케이프 없이 심는다.** `__BASIS__`(`data["basis"]`), `__SOURCE__` 의 `{broker}` 는 원문 그대로 HTML 에 들어간다. 값은 `sectorflow.basis` 상수와 어댑터 라벨이라 지금은 믿을 수 있는 입력이지만, BYO 페이로드의 `capability.broker_labels` 는 사용자 sqlite 에서 온 페이로드를 거친다. `<`·`&` 가 든 라벨이면 마크업이 깨진다. 제안: 텍스트 자리의 값은 `html.escape` 로 넣는다(JSON 자리는 지금처럼).

3. **[Low] `main` — 출력 쓰기가 원자적이지 않다.** `open(a.html, "w")` 로 대상을 바로 자르고 쓴다. 배치는 짓는 폴더(`$BUILD`) 안에 쓰므로 영향이 없지만, BYO(`sector-flow-byo map`)는 사용자 폴더의 `map.html` 을 직접 덮는다. 쓰는 도중 실패(디스크 가득·시그널)하면 잘린 `map.html` 이 남는다. 제안: 같은 폴더의 임시 파일에 쓰고 `os.replace`.

4. **[Info] `main` — 크기 표시가 바이트가 아니라 글자 수다.** `len(html) // 1024` 는 파이썬 문자열 길이라 한글이 많은 페이지는 실제 바이트(UTF-8, 한글 3바이트)보다 작게 찍힌다. 표시용 한 줄이라 영향은 적다. 제안: `len(html.encode("utf-8"))`.

5. **[Info] `render` — `</` 치환 외의 스크립트 문맥 위험** — `<!--` 와 `<script` 가 함께 든 문자열은 HTML 파서의 이중 이스케이프 상태를 만들 수 있다. 페이로드에 그런 글자가 들어올 길은 사실상 없고, 필요하면 JSON 안의 `<` 를 유니코드 이스케이프(백슬래시 u003c)로 바꾸는 편이 일반적인 해법이다.

6. **[Info] 구조** — `sys.path.insert` 로 체크아웃의 `src` 를 앞에 둔다. 설치본에서는 `sectorflow/_scripts/` 아래에서 돌고 `parent.parent/src` 가 없어도 설치된 `sectorflow` 를 쓰므로 문제없다. 템플릿은 이 파일 기준 상대 경로라 설치본에는 빌드 훅이 같은 자리에 오프라인 사본을 싣는다(pyproject 주석). 정확성 면에서 이 파일은 짧고 깨끗하다.

## 테스트 커버리지

- `tests/test_map_card.py` — `render(build_map_data(...))` 로 지은 HTML 의 카드 꼬리에 자료 범위·단위·근사·출처 줄, 데모/실데이터 출처 분기, 금칙어·지도 피할 말(`map_hits`)을 본다(`test_card_has_basis_line`).
- `tests/test_byo_map.py` — BYO 경로에서 HTML 안의 `D` 가 `build_map_data(P)` 와 같고 창 목록이 `MAP_WINDOWS` 를 따른다.
- `tests/test_demo.py` — 데모 폴더의 `map.html` 에 제목 표지와 `"demo":true`, 고지가 있다.
- `tests/test_site.py` — 랜딩 `map.html` 의 데이터 줄·데모 표지·추적 없음, 날짜 쪽 지도의 `asof` 가 그날.
- 빈 곳: 자리표시 치환 순서(심층 리뷰 1)와 표지 값 이스케이프(심층 리뷰 2), `main` 의 실패 경로(없는 파일·잘못된 JSON)를 직접 보는 검사는 없다.

## 개선 제안

1. 치환 순서를 바꾸어 데이터를 마지막에 넣는다(심층 리뷰 1).
2. 텍스트 자리 표지 값을 이스케이프한다(심층 리뷰 2).
3. 임시 파일 + `os.replace` 로 원자적으로 쓴다(심층 리뷰 3).
