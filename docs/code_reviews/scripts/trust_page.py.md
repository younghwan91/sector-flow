# scripts/trust_page.py

역할 — 리포트 루트(`reports/`)에 남은 기록 파일(`VERIFY.txt`·`VERIFY_FAILED.txt`·`CLAIMS.txt`·`FINAL.txt`·`REBUILT.txt`·`INCOMPLETE.txt`·`cron.log`·`.archive/`)과 운영 사건 원장(`events.jsonl`)을 읽어 검증·품질 페이지 `trust.html` 하나를 짓는 생성기다. DB 를 읽지 않고 표준 라이브러리와 금칙어 표(`src/sectorflow/wording.py`)만 쓴다. 일일 배치(`scripts/daily_report.sh`)가 **짓는 폴더**(`<기준일>.building.<pid>`) 안에서 부르고, 그 폴더가 리포트와 함께 바꿔 끼워지므로 게시된 폴더의 파일 하나를 고쳐 쓰는 길은 없다. 페이지는 네 절(일일 파이프라인 품질·방법·검증 결과·알려진 한계)이며, 검증 결과 절은 연구 문서에서 옮긴 상수 표(`VALIDATION`·`CHECKS`)를 불리한 판정까지 빠짐없이 싣는다. 웹(`scripts/serve_reports.py`)은 기준일 폴더의 허용 목록 파일로 이 페이지와 문서 사본(`validation/*.md`)을 내보낸다.

## 공개 인터페이스

CLI(`main(argv=None) -> int`):

| 옵션 | 뜻 |
|---|---|
| `--root PATH` | 리포트 루트(기본 `<REPO>/reports`). 읽기만 한다 |
| `--build PATH` | 배치가 짓는 폴더. 그 안에 `trust.html`·`validation/` 을 쓴다. `--asof` 필수. `--out` 과 배타 |
| `--out PATH` | 밖에 쓸 파일(시험·미리 보기). 옆에 `validation/` 도 쓴다. 게시된 기준일 폴더 안이면 거절. `--build` 와 배타 |
| `--asof YYYY-MM-DD` | `--build` 폴더의 기준일 |

`--build`·`--out` 중 하나는 필수다(argparse 상호 배타 그룹, required).

모듈 상수:

- `REPO`, `TEMPLATE`(`scripts/templates/trust.html`), `KST`, `DATE_RE`, `DOCS_DIR = "validation"`(웹 `serve_reports.DOCS_DIR` 와 같아야 한다).
- 정규식: `SUMMARY_RE`(검사·실패·문서 주장 요약 줄), `FAIL_LIST_RE`, `MARK_RE`, `LAYER_RE`, `GATE_HEAD_RE`, `GATE_LINE_RE`, `GATE_EMPTY_RE`, `GATE_PASS_RE`, `FINAL_MKT_RE`, `FINAL_SEC_RE`, `FINAL_NONE_RE`, `FINAL_DIFF_LINE`.
- 정정 크기: `NET_ACTORS`(4주체), `FLIP_MIN_EOK = 100.0`[억], `SIZE_ROWS = 3`, `SAME_TV_SHARE = 0.001`, `SAME_FLOOR_EOK = 20.0`[억], `EXPLAINED_SHARE = 0.9`, `INCOMPLETE_SHARE = 0.5`, `INCOMPLETE_MIN_EOK = 1000.0`[억].
- 검증 결과 표: `PREREG`·`PREREG_Q3D`·`PREREG_USE`·`RESULTS`·`RESULTS_USE`(문서 경로), `Q3D`·`Q123`·`USE`·`FORMULAS`(연구 링크 튜플), `VALIDATION`·`CHECKS`(행 = 질문 하나, `id` 가 페이지의 `data-qid`).
- 그리기: `STATE_TAG`, `GLYPH`, `STATUS_KO`, `FIRST_KO`, `VERDICT_CLS`, `E = html.escape`.
- `ops` — 같은 폴더의 `scripts/ops_ledger.py` 를 `importlib` 로 읽은 모듈(`_load_ops_ledger`). 원장 읽기·SLO 통계·정정 목록의 정본을 그대로 쓴다.

함수(읽기 — 순수):

- `parse_verify(text) -> dict` — `VERIFY.txt` → `checks`·`fails`·`claims`·`complete`·`fail_names`. 요약 줄이 없으면(검사기 중단) 표시를 세고 `complete=False`.
- `parse_gate(text) -> dict[str, list[dict]]` — 관문 출력 → 기준일 → 시장별 `{market, ok, text, min}`. 같은 기준일이 여러 번이면 마지막 블록.
- `parse_final(text) -> dict` — `FINAL.txt` → `kind` `diff`/`none`/`unknown` 과 칸 수.
- `rebuilt_fields(path) -> dict` — `REBUILT.txt` 의 `commit:`·`finalize:`.
- `report_dirs(root)`, `latest_dir(root)`, `archive_dirs(root)` — 폴더 훑기. `archive_dirs` 는 세 꼴(`<기준일>-provisional`·`<기준일>.<시각>`·`<묶음>/<기준일>`)을 센다.
- `scan_day(root, d, gates, path=None) -> dict`, `scan(root, build=None) -> list[dict]` — 기준일별 상태 행.
- `first_publications(events)`, `attach_first(days, events, arc)` — 첫 게시의 자기 검증 결과(원장 → 보관 원본 → 지금 판 순).
- `market_totals(payload, asof)`, `errata_cause(before, after, next_view)`, `errata_size(before, after)`, `errata_sizes(days, arc, root, build)` — 정정의 전후 시장 합계와 원인 코드(`incomplete`/`same`/`unknown`/`provisional`/`later`/`mixed`).
- `folder_errata(days)` — 원장에 게시 사건이 없을 때 폴더 표시로 센 정정(하한).
- `ledger_report_events(events)`, `verify_layers(folder)`.
- `git_info(commit, repo=REPO)`, `prereg_gaps(info)` — 커밋 시각과 사전등록→결과 간격[분].

함수(그리기):

- `gate_cell`, `verify_cell`, `final_cell`, `first_cell`, `state_cell`, `strip_html`, `first_strip_html`, `tiles_html`, `fail_reasons_html`, `days_table_html`, `validation_rows`, `docs_html`, `layers_html`, `slo_html`, `errata_html`, `final_market_moves`.
- `export_docs(dest, repo=REPO) -> dict` — `docs/formulas.md`·`docs/slo.md`·docs/validation 폴더의 모든 .md 의 지금 판과, 연구 링크가 가리키는 커밋 시점 판(`git show <commit>:<path>`)을 `<dest>/validation/` 에 쓴다.
- `render(root, now=None, repo=REPO, window=None, build=None, docs=None) -> str` — 페이지 문자열. 템플릿 `{{slot}}` 이 남으면 `ValueError`.
- `banned_hits(page)` — `sectorflow.wording.page_hits` 의 얇은 별칭.
- `in_published_folder(root, out) -> bool` — `out` 이 `<root>/<기준일>/` 아래인가(심볼릭 링크 `latest` 도 푼다).

## 데이터 흐름

입력:

- 파일: `<root>/<기준일>/` 의 `numbers.html`·`payload.json`·`VERIFY.txt`·`VERIFY_FAILED.txt`·`CLAIMS.txt`·`FINAL.txt`·`REBUILT.txt`·`INCOMPLETE.txt`, `<root>/cron.log`(관문 블록), `<root>/latest`(링크), `<root>/.archive/**`(옛 게시본의 `payload.json`·`VERIFY*.txt`), `<root>/events.jsonl*`(원장, `ops.iter_events`), `scripts/templates/trust.html`, 레포 문서(`docs/formulas.md`·`docs/slo.md`·docs/validation 폴더의 .md).
- `payload.json` 키: `dates`, `flows[시장][섹터][주체|tv]`(일별 배열, 단위 억). 주체 키는 `inst`·`forgn`·`indiv`·`etc`. 금액은 순매매 **수량 × 종가** 근사이며 이 파일은 그 값을 더하기만 한다.
- 외부 프로세스: `git log -1 --format=%ct <commit>`(커밋마다), `git show <commit>:<path>`(연구 문서 사본). 각 10초 상한.
- 환경 변수: 직접 읽는 것은 없다. 배치가 `KR_QUANT_TRUST_ROOT`·`KR_QUANT_TRUST_TIMEOUT` 으로 `--root` 와 상한을 정한다.

처리 순서(`main` → `render`):

```
main
  인자 검사 -> build=(asof, 짓는 폴더) 또는 out
  in_published_folder(root, out) 이면 2
  (--out 이고 기준일 폴더가 없으면 1)
  export_docs(dest)            -> dest/validation/*.md 를 먼저 쓴다
  render(root, build, docs)
    scan(root, build)           -> 기준일별 상태·검증·관문·확정 행
      parse_gate(cron.log), archive_dirs, report_dirs, scan_day
    archive_dirs(root)
    ops.iter_events(root)       -> 원장 사건
    attach_first(...)           -> 첫 게시 결과(원장 > 보관 원본 > 지금 판)
    ops.stats(events, 30)       -> SLO 카드(원장이 있을 때)
    ops.errata_rows 또는 folder_errata
    git_info(커밋들), prereg_gaps
    errata_sizes(...)           -> payload 로 전후 시장 합계·원인
    템플릿 자리 채우기 -> 남은 자리 있으면 ValueError
  banned_hits(page) 가 있으면 2 (페이지는 안 쓴다)
  out.tmp.<pid> 에 쓰고 os.replace -> out
  stdout 에 wrote <out>, 0
```

`scan_day` 의 상태 판정 순서: `numbers.html` 없음 → `수집 미완`(INCOMPLETE 있음)/`빈 폴더`; `FINAL.txt` 있음 → 재구성이 아니거나 `finalize: verified` 면 `확정`, 아니면 `확정 미확인`; 재구성이고 `finalize: unverified` 면 `확정 기록 없음`; 나머지 `잠정`. 이 규칙은 `serve_reports.day_tags` 와 같은 말을 하도록 맞춰져 있다.

정정 원인(`errata_cause`)의 판정 순서: (1) 나중 거래대금이 `INCOMPLETE_MIN_EOK` 이상인데 전 값이 그 `INCOMPLETE_SHARE` 미만인 시장이 있으면 `incomplete`; (2) 칸마다 차이가 `max(SAME_FLOOR_EOK, SAME_TV_SHARE × 거래대금)` 이하면 `same`; (3) 다음 원본 판이 없으면 `unknown`; (4) 변화 총량의 90% 이상을 다음 원본 판이 이미 갖고 있으면 `provisional`, 다음 판이 옛 값 그대로면 `later`, 아니면 `mixed`.

출력: `trust.html`(원자 교체), `<dest>/validation/*.md`(사본, 직접 쓰기), stdout 한 줄, stderr 오류 문구, 종료코드.

## 호출 관계

호출하는 쪽:

- `scripts/daily_report.sh` — 부속 산출물 단계에서 `_bounded "${KR_QUANT_TRUST_TIMEOUT:-5m}" … trust_page.py --root "${KR_QUANT_TRUST_ROOT:-$OUT_ROOT}" --build "$BUILD" --asof "$ASOF"`. 표시 파일(VERIFY·FINAL·REBUILT)을 다 쓴 뒤에 부른다. 실패하면 `SIDE_FAIL` 에 `trust.html` 을 적고 맨 끝 종료코드를 75 로 올린다(리포트는 게시).
- `scripts/rebuild_history.py` — 옆 루트에 재구성할 때 `KR_QUANT_TRUST_ROOT` 로 운영 루트를 가리키게 한다(`scripts/daily_report.sh` 주석 근거).
- 손 미리 보기 — CLAUDE.md 의 `uv run python scripts/trust_page.py --root reports --out <밖의 경로>`.
- `tests/test_trust_page.py` — `importlib` 로 읽어 `main`·`render`·파서·정정 함수를 직접 부르고, `scripts/serve_reports.py` 로 띄워 링크가 열리는지 본다.
- 화면 템플릿(scripts/templates 폴더의 수치표·흐름 페이지)이 `../latest/trust.html` 로 잇는다(같은 시험이 대조).

이 파일이 부르는 것:

- `scripts/ops_ledger.py` — `iter_events`, `is_publication`, `parse_ts`, `stats`, `errata_rows`, `PROV_SLO_KST`·`FINAL_TARGET_KST`·`FINAL_SLO_KST`.
- `src/sectorflow/wording.py` — `page_hits`.
- `git`(subprocess), 템플릿 `scripts/templates/trust.html`.

## 불변식·단위·경계

- 금액 단위는 억원이다. `market_totals` 는 그날 섹터 값을 시장별로 더할 뿐이고 `None` 칸은 건너뛴다(그 칸은 0 이 아니라 모름이다).
- 4주체 합 ≈ 0 이라 정정 비교는 넷을 다 쓴다(`NET_ACTORS`). 기타법인을 빼지 않는다.
- 분모 게이트: 수집 미완 판정은 나중 거래대금이 `INCOMPLETE_MIN_EOK`(1,000억) 미만이면 비율을 내지 않는다. `same` 판정의 허용 차는 바닥 20억과 거래대금 0.1% 중 큰 쪽이다. 부호 뒤집힘은 둘 중 큰 쪽이 100억 이상일 때만 표시한다.
- 시각: 파일 mtime 과 git 커밋 시각은 KST 로 표시한다(`datetime.fromtimestamp(..., KST)`). 원장 비교는 `ops.parse_ts` 의 aware datetime 으로 한다. `render` 의 `now` 는 aware 여야 한다(`astimezone` 을 부른다).
- `build=(asof, 폴더)` 면 그 기준일은 짓는 폴더를 읽는다 — 곧 바꿔 낄 판이 그날의 지금 판이라는 전제다. 짓는 폴더 이름(`*.building.*`)은 `DATE_RE` 에 안 맞아 목록에서 빠진다.
- `window` 는 띠·표·타일만 자른다. 정정 목록과 첫 게시 실패 수는 전 기간(`all_days`)이다.
- 첫 게시 판정은 재구성(`mode == "rebuild"`)을 첫 게시로 치지 않고, 같은 기준일의 게시 사건 중 시각이 가장 이른 것을 고른다(파일 순서 무관).
- 템플릿 자리가 하나라도 남으면 쓰지 않는다(`ValueError`).
- 페이지에 수익률·성과 숫자를 싣지 않는다. 섹터 지표를 앞날 수익률의 단서로 소개하지 않으며, 검증 결과 표는 그 지표들의 판정이 "증거 없음"·"판정 불가" 임을 그대로 싣는다.

## 오류 처리와 종료 코드

| 상황 | 결과 |
|---|---|
| 정상 | 0, `wrote <out>` |
| `--out` 인데 루트에 기준일 폴더가 없다 | 1 |
| `--build` 에 `--asof` 가 없거나 꼴이 틀림 | 2 |
| `out` 이 게시된 기준일 폴더 안(링크 `latest` 경유 포함) | 2 |
| 페이지에 금칙어가 들어감 | 2, 페이지 안 씀 |
| `--build`·`--out` 둘 다 없음 | argparse 2 |
| 템플릿 자리 남음 | `ValueError` 트레이스백(1) |
| git 없음·해시 없음 | `git_info` 가 `None`, 페이지는 해시만 싣고 간격은 "알 수 없음" |
| 파일 읽기 실패 | `_read` 가 `None`, 해당 칸은 "기록 없음" |
| `payload.json` 파싱 실패 | `_load_payload` 가 `None`, 정정 크기 칸이 "모른다" |

부분 실패: `export_docs` 가 `render`·금칙어 검사보다 먼저 `validation/` 을 쓰므로, 뒤 단계가 실패해도 사본은 남는다(심층 리뷰 1). 페이지 자체는 임시 파일 + `os.replace` 라 반쯤 쓴 `trust.html` 은 생기지 않는다. 배치 쪽 상한은 `_bounded` 가 건다(기본 5분).

## 심층 리뷰

1. **[Low] `main`·`export_docs` — 실패한 실행이 문서 사본만 남긴다.** `export_docs(dest)` 가 `render` 와 `banned_hits` 검사 전에 `<dest>/validation/*.md` 를 쓴다. 금칙어로 2 를 내거나 템플릿 자리가 남아 `ValueError` 가 나도 사본은 지워지지 않는다. `--build` 모드면 짓는 폴더에 `trust.html` 없이 `validation/` 만 남은 채 게시되고, 웹은 `validation/*.md` 를 허용 목록으로 내보낸다. 사본은 공개 레포의 문서라 누출은 아니지만, 화면의 "검증·품질" 단추가 없는데 문서 사본만 열리는 어긋난 판이 된다. 제안: 사본을 `<dest>/validation.tmp.<pid>` 에 짓고 페이지를 쓴 뒤 함께 옮기거나, 실패 경로에서 지운다.

2. **[Low] `parse_gate` — 빈 머리 블록이 앞의 유효 블록을 지운다.** 머리줄을 만나면 `cur = out[날짜] = []` 로 그 기준일 항목을 새 빈 목록으로 바꾼다. `cron.log` 에서 같은 기준일 머리줄이 다시 나오고 판정 줄 없이 끝나면(관문이 머리줄만 찍고 죽음·로그가 그 자리에서 잘림) 마지막 필터 `if rows` 가 그 항목을 통째로 빼, 앞서 기록된 정상 판정까지 사라진다. 그 기준일의 관문 칸은 "기록 없음" 이 된다. 제안: 블록을 지역 목록에 모으고 판정 줄이 하나 이상일 때만 `out[날짜]` 에 넣는다.

3. **[Low] `errata_sizes` — 큰 payload 를 반복해서 파싱한다.** 원본 판은 `views` 에 끝 10일 합계만 남겨 재사용하지만, 지금 판(`_load_payload(now_dir)`)과 마지막 날 대체 비교(`for later in arc[d][1:]`)는 매번 전체 JSON 을 읽는다. payload 는 수 MB 라 `.archive` 가 쌓일수록 시간이 선형으로 는다. 배치 상한(5분)을 넘기면 `trust.html` 이 빠지고 75 로 끝난다. 제안: 경로별 `market_totals` 결과를 사전에 저장해 재사용하고, `later` 경로도 같은 캐시를 쓴다.

4. **[Info] 머리말·`export_docs` 독스트링 — 근거 문장이 낡았다.** "저장소가 비공개라 GitHub 링크는 익명에게 404 다" 라고 적혀 있으나 CLAUDE.md 에 따르면 레포는 2026-11-21 에 공개로 바뀌었다. 커밋 시점 사본을 웹에 두는 방식 자체는 여전히 의미가 있다(링크가 그 커밋의 글을 가리킨다는 약속, 비공개 웹 안에서 열림). 제안: 근거를 "커밋 시점의 글을 고정해 보인다" 로 고친다.

5. **[Info] `validation_rows` — `why` 칸은 이스케이프하지 않는다.** `<code>`·`&lt;` 를 담은 상수라 의도된 것이고 지금은 안전하다. 이 칸에 데이터 유래 문자열을 넣는 순간 주입 경로가 된다. 제안: 상수 옆에 "HTML 조각" 이라 주석으로 못박거나 행마다 `why_html` 키로 이름을 바꾼다.

6. **[Info] 상태 규칙이 두 벌이다.** `scan_day` 의 확정/확정 미확인/확정 기록 없음/잠정 판정과 `serve_reports.day_tags` 가 같은 규칙을 따로 들고 있다. 시험이 한 사례(옛 재구성)를 대조하지만 새 상태가 생기면 한쪽만 고치기 쉽다. `serve_reports.py` 가 표준 라이브러리만 쓰는 독립 파일이라는 제약이 있으므로 작은 공용 모듈(표준 라이브러리만)로 빼는 것이 대안이다.

7. **[Info] `in_published_folder` — 루트 바로 아래는 거절하지 않는다.** `--out <root>/trust.html` 은 기준일 폴더가 아니라 통과한다. 웹은 그 경로를 내보내지 않으므로 해는 없다. 의도가 "게시 단위(기준일 폴더)만 보호" 라면 맞는 동작이다.

이스케이프 점검: 데이터 유래 문자열(검사 실패 이름, 관문 문구, `FINAL.txt` 줄, 정정 상세, 원인 글)은 `E` 를 거친다. `slo_html` 이 그대로 넣는 기준일 목록은 `ops.stats` 가 `DATE_RE` 로 거른 값과 `_hhmm_kst` 결과라 안전하다. 금칙어 검사는 페이지 전체를 `page_hits` 로 본다 — 깨끗하다.

동시성: 페이지는 원자 교체로 쓴다. 읽기 대상 폴더가 도중에 바꿔 끼워져도 `_read`·`os.path.exists` 가 실패를 `None` 으로 받아 칸만 비고 죽지 않는다 — 깨끗하다.

## 테스트 커버리지

`tests/test_trust_page.py` 가 이 파일을 `importlib` 로 읽어 넓게 본다(이 리뷰는 앞부분 약 660줄을 읽었다):

- 폴더별 상태·검증 요약·관문 수치·잠정→확정 변경 칸 수, 같은 기준일 관문이 두 번일 때 마지막 것, 검사기 중단(요약 줄 없음), `VERIFY_FAILED.txt` 만 있는 폴더, `CLAIMS.txt` 대체 건수.
- 타일 수, 실패 사유 목록, 검증 결과 표의 행·판정·K1 단서 전부, 한계 절 항목 전부, 사전등록 문구와 간격, 커밋 순서(git 으로 사전등록이 결과보다 앞섬).
- 금칙어가 데이터로 들어오면 쓰지 않고 2, 로그의 접속 문자열이 새지 않음, 템플릿 자리 없음.
- `--build` 모드가 짓는 폴더에만 씀, 게시된 폴더·`latest` 경유·하위 폴더 쓰기 거절, 문서 사본 링크가 웹에서 실제로 열림, 커밋 시점 사본이 지금 판과 다름.
- 원장 SLO 카드·프로브만 있는 원장·원장 없음, 원장 정정과 폴더 정정 대체, 첫 게시 실패를 재구성이 지우지 않음, 원장 순서와 무관한 첫 게시, 보관 원본 대체.
- `market_totals`·`errata_cause`(모든 원인 코드와 분모 게이트)·`errata_size`.

빈 곳(읽은 범위에서 직접 겨냥한 검사가 보이지 않은 것):

- `parse_gate` 의 "머리줄만 있는 뒤 블록이 앞 블록을 지우는" 경우(심층 리뷰 2).
- 실패 경로에서 `validation/` 사본이 남는지(심층 리뷰 1).
- 큰 `.archive` 에서의 실행 시간 상한.

## 개선 제안

1. 실패한 실행이 `validation/` 사본을 남기지 않게 한다 — 임시 폴더에 짓고 페이지와 함께 옮긴다(심층 리뷰 1).
2. `parse_gate` 가 빈 블록으로 앞 판정을 덮지 않게 하고, 그 경우를 시험에 넣는다(`tests/mutations.toml` 에 변이도).
3. `errata_sizes` 의 payload 파싱을 경로별로 캐시해 `.archive` 가 커져도 5분 상한 안에 들게 한다.
4. 머리말·`export_docs` 의 "비공개 레포" 근거 문장을 고친다.
5. 상태 판정 규칙을 표준 라이브러리 공용 함수로 빼 `serve_reports.day_tags` 와 한 벌로 만든다.
