# scripts/digest.py

역할 — 리포트 폴더의 `payload.json` 하나로 "오늘의 수급 다이제스트" 세 가지(글 `digest.md`, 구조화 사실 `digest.json`, 1080×1350 카드 `digest.png` 와 그 원본 `digest_card.html`)를 만드는 생성기다. 네트워크를 쓰지 않고 폴더에 파일만 쓴다(밖으로 보내는 길이 없다). 값은 페이로드의 `today`·`change`·`final_diff` 를 옮길 뿐이고, 섹터 순위·극단 목록·가장 큰 주체는 화면과 같은 `src/sectorflow/summary.py` 를, 값의 지위·수익률 라벨·반올림·극단 문턱은 `src/sectorflow/basis.py` 를 쓴다 — 여기서 다시 정하지 않는다. 금칙어(`src/sectorflow/wording.py` 의 `banned_hits`)가 본문이나 카드 글에 하나라도 있으면 세 파일 모두 만들지 않는다. 일일 배치가 짓는 폴더 안에서 부르고, 만든 글은 검증기 X 층(`scripts/verify_report.py --layers X`)이 페이로드·화면과 다시 맞춘다.

## 공개 인터페이스

CLI(`main(argv=None) -> int`):

| 옵션 | 뜻 |
|---|---|
| `--dir PATH`(필수) | 리포트 폴더(`payload.json` 이 있는 곳) |
| `--out PATH` | 산출물을 쓸 폴더(기본 `--dir`). 게시된 폴더를 볼 때 밖으로 쓰는 용도 |
| `--png {auto,require,skip}` | 기본 `auto`(Playwright 없으면 건너뜀), `require`(못 찍으면 실패), `skip` |
| `--allow-unverified` | `VERIFY_FAILED.txt` 가 있는 폴더에서도 만든다(기본 거부) |

예외 클래스: `DigestError(RuntimeError)` — 만들지 않는 이유, `CardOverflow(DigestError)` — 카드 넘침, 줄인 판으로 다시 찍는다.

상수:

- `MARKET = "전체"`, `NET_ACTORS`(4주체), `MARKET_DETAIL`(금투·투신·연기금), `DETAIL_SHARE_MIN = 0.10`(금투÷기관 분모 게이트), `SECTOR_ACTORS`(기관·투신+연기금), `KO`, `TOP_N = 3`, `EXCLUDED_SECTORS = ("(미분류)",)`.
- 길이·판: `MAX_CHARS = 1900`, `EXTREME_CAPS = (4, 2, 1, 0)`, `TRIM_LADDER`, `CARD_W, CARD_H = 1080, 1350`, `CARD_SUMMARY_N = 3`, `CARD_LADDER`(6판).
- 꼬리: `DISCLAIMER`, `SOURCE`, `FOOTER` — 금칙어 검사에서 빠지는 유일한 글.
- 렌더: `RENDER_TIMEOUT_MS = 30_000`, `FONTS_READY_JS`, `CONTENT_EXTENT_JS`, `OUTPUTS`, `HERE`, `TEMPLATE`(`scripts/templates/digest_card.html`).

함수:

- `collect(P) -> dict` — 페이로드에서 사실을 뽑는다(계산 없이 정렬·문턱 비교만).
- 글 조각: `pct_int`, `amt`, `pct_tag`, `ret_str`, `fmt_big`, `streak_text`, `streak_line`, `revision_line`, `detail_line`, `conc_lines`, `flip_head`, `day_label`, `change_phrase`, `gap_note`, `status_note`.
- `body_text(F, extreme_cap, streak, rank_n) -> str` — 꼬리를 뺀 본문.
- `compose(F) -> (본문, 전문)` — `TRIM_LADDER` 순으로 줄여 `MAX_CHARS` 안에 넣는다. 못 넣으면 `DigestError`.
- `check_compliance(body, where)` — 금칙어가 있으면 `DigestError`.
- `card_html(F, extreme_cap, streak, rank_n, with_change) -> str` — 템플릿 `__KEY__` 를 다 채운다. 남으면 `DigestError`.
- `rung_label(rung)`, `card_visible_text(page)`, `_cached_chromium()`, `check_extent(sw, sh)`, `render_png(html_path, png_path)`.
- `build(P) -> (F, text, pages)` — 글·카드 6판을 다 만들고 금칙어·면책 문구를 다 검사한 뒤 돌려준다(파일은 안 쓴다).

## 데이터 흐름

입력:

- `<dir>/payload.json` 의 키: `today.date`·`today.market[시장].net[주체].{v,pct}`(억, 1년 일별 %ile)·`today.market[시장].ret`·`today.market[시장].approx_gap.pct`·`today.day_change`(`prev_date`·`flips`·`flip_min_share`)·`today.concentration.markets`·`today.krx_index`·`today.krx_truth`·`today.block_suspects`·`today.streaks`·`today.lookback`·`today.approx_gap_warn`, 최상위 `dates`·`markets`·`change`·`change_reason`·`final`·`final_diff`·`final_diff_reason`·`finalize_unverified`·`rebuilt`·`revision_stats`. 섹터 표는 `summary.sector_rank`·`extreme_lists`·`summary_items` 가 `today.sectors` 에서 읽는다.
- `<dir>/VERIFY_FAILED.txt` 존재 여부.
- 템플릿 `scripts/templates/digest_card.html`.
- 환경 변수: `PLAYWRIGHT_BROWSERS_PATH`(캐시된 Chromium 찾기).
- 금액 단위는 억원이고, 순매수는 **수량 × 종가** 근사다(`SOURCE` 문구가 밝힌다).

처리:

```
main
  --out 없고 --dir 이 날짜 이름 폴더면 2 (게시본 보호)
  VERIFY_FAILED.txt 있고 --allow-unverified 없으면 DigestError
  payload.json 읽기
  build(P)
    collect(P)            -> 사실 F (sectors, net, detail, concentration, returns,
                             approx_gap, blocks, change, streak, revision, final_diff, summary)
    compose(F)            -> TRIM_LADDER 로 줄여 1900자 안
    check_compliance(본문)
    꼬리 검사(FOOTER 로 끝나는가)
    card_html x CARD_LADDER(6판) -> 판마다 금칙어·면책 문구 검사
  실패(DigestError·OSError·ValueError) -> 옛 산출물 지우고 1
  out 만들기, 옛 산출물 지우기
  digest.md, digest_card.html(1판) 쓰기
  png != skip 이면 판마다:
    digest_card.html 덮어쓰기 -> render_png
      Chromium 띄우기(실패하면 캐시된 것) -> file: 외 요청 차단 -> 글꼴 대기(최대 5초)
      CONTENT_EXTENT_JS 로 요소 상자 끝 측정 -> 넘치면 CardOverflow -> 다음 판
      screenshot(clip 1080x1350)
  digest.json 쓰기(F + png 이름)
  stdout 요약 한 줄, 0
```

`collect` 의 분모 게이트: `금투÷기관` 은 `|기관| ≥ 0.10 × (4주체 |값| 합)` 일 때만 낸다. 0 근처 기관값으로 나눈 몫은 결측(`None`)이다.

출력: `digest.md`(글, 1900자 이하, 고정 꼬리 포함), `digest.json`(사실 + `text_chars`·`disclaimer`·`source`·`png`), `digest_card.html`(마지막으로 찍은 판), `digest.png`(찍었으면). stderr 에 줄인 판·실패 사유, stdout 에 요약.

## 호출 관계

호출하는 쪽:

- `scripts/daily_report.sh` — `KR_QUANT_DIGEST` 가 `0` 이 아니면 `UV_OFFLINE=1 _bounded "${KR_QUANT_DIGEST_TIMEOUT:-5m}" … --with 'playwright==1.48.0' python scripts/digest.py --dir "$BUILD"`. 실패·시간 초과는 `SIDE_FAIL` 에 `digest` 를 적고 75 로 끝낸다(리포트는 게시). 이어 `verify_report.py --layers X` 로 글을 대조하고, 걸리면 네 산출물을 지운다. `digest.md` 만 있고 `digest.png` 가 없으면 `digest.png` 실패를 따로 적는다.
- `scripts/verify_report.py` X 층 — 만든 글을 페이로드·화면 목록과 맞춘다.
- `scripts/serve_reports.py` — `digest.md`·`digest.png` 만 내보낸다(`digest.json`·`digest_card.html` 은 404).
- `tests/test_digest.py` — `importlib` 로 읽어 합성 페이로드로 돌린다(Playwright 가 있을 때만 PNG).

이 파일이 부르는 것: `sectorflow.basis`(`DATA_BASIS_SHORT`·`NOT_TESTED_NOTE`·`ret_label`·`rhu`·`status_label`·`truth_gap_label`·`PCT_HI`·`PCT_LO`·`pct_int`), `sectorflow.summary`(`NOT_SAID_SHORT`·`dominant`·`extreme_lists`·`sector_rank`·`summary_items`), `sectorflow.wording`(`BANNED`·`banned_hits`), `playwright.sync_api`(지연 import). `flow_view` 는 일부러 import 하지 않는다(머리말).

## 불변식·단위·경계

- 금액은 억 정수로 반올림해 적는다(`rhu`). 1조 이상 누적은 `fmt_big` 이 조 단위 소수 1자리로 바꾼다.
- 백분위는 "보이는 정수"(`basis.pct_int`)로 적고, 극단 문턱은 `PCT_HI`·`PCT_LO` 한 곳이다 — 화면과 같은 판정을 쓴다.
- `(미분류)` 는 섹터가 아니라 목록에서 빼고 `excluded` 에 남긴다.
- 섹터가 6개 미만인 날 같은 섹터가 상위·하위에 함께 서지 않게 하위는 상위에 없는 것만 고른다.
- 가장 큰 주체는 `summary.dominant` 가 4주체(`ACT4`)에서 고르므로 `KO[dom]` 조회가 안전하다.
- 잠정/마감 구분: `closed = final or finalize_unverified`. 잠정이면 "잠정치다" 줄과 최근 수정 폭(`revision_stats`)을 싣는다.
- 길이: 본문+꼬리 1900자 이하. 넘치면 극단 목록 개수 → 연속 줄 → 상·하위 개수 순으로 줄이고, 그래도 넘치면 만들지 않는다.
- 카드: 마지막 판은 자료 크기에 달린 칸이 없어 어느 날이든 들어가도록 설계돼 있다. 넘침은 `scrollHeight` 가 아니라 요소 상자 끝으로 잰다.
- 날짜 요일은 `date.fromisoformat` 로 구하고, 못 읽으면 원문을 그대로 적는다.
- 지표 문구: 본문·카드 어디에도 섹터 지표를 앞날 수익률의 단서로 적지 않는다. 면책 꼬리가 "검정했고 증거가 없다" 를 밝힌다.

## 오류 처리와 종료 코드

| 상황 | 결과 |
|---|---|
| 정상(PNG 포함 또는 auto 건너뜀) | 0 |
| `--out` 없이 날짜 이름 폴더 | 2 |
| `DigestError`·`OSError`·`ValueError`(옛 형식·금칙어·길이·템플릿·JSON 깨짐·검증 실패 폴더) | 산출물 지우고 1 |
| `--png require` 인데 Playwright 없음 | 산출물 지우고 1 |
| `--png require` 인데 찍기 실패(넘침 포함) | 산출물 지우고 1 |
| `--png auto` 인데 찍기 실패 | PNG 만 지우고 0(`digest.json` 의 `png` 는 `None`) |
| 그 밖의 예외(예: `KeyError`·`TypeError` — 페이로드 모양 어긋남) | 트레이스백, 1, 산출물 안 지움 |

Chromium 실행 실패는 캐시된 Chromium 으로 한 번 더 띄우고, 그것도 없으면 `DigestError` 다. 브라우저 단계마다 30초 상한, 글꼴 대기 5초 상한이 있고, 바깥 상한은 배치의 `_bounded`(기본 5분)다.

## 심층 리뷰

1. **[Medium] `main` — `--out` 이 게시된 폴더를 가리켜도 막지 않는다.** 게시본 보호 검사는 `--out` 이 없을 때 `--dir` 의 이름만 본다. `digest.py --dir reports/latest --out reports/latest`(또는 `--out reports/<기준일>`)는 그대로 통과해 게시본의 `digest.md`·`digest.png` 를 덮어쓴다. 그 판은 `VERIFY_DIGEST.txt`(X 층)가 대조한 글이 아니게 되고, 머리말이 금지한 "게시된 폴더의 파일 하나를 고쳐 쓰는 길" 이 열린다. 실패 경로에서는 더 나쁘다 — `clear()` 가 `out` 의 네 산출물을 지우므로 게시본의 다이제스트가 사라진다. `scripts/trust_page.py` 는 `in_published_folder` 로 같은 경우를 막는다. 제안: `out.resolve()` 가 날짜 이름 폴더이거나 그 아래면 2 로 끝내고, 시험에 `--out reports/latest` 경우를 넣는다.

2. **[Low] `main` — 예상 밖 예외는 옛 산출물을 지우지 않는다.** `build` 를 감싼 `except` 는 `DigestError`·`OSError`·`ValueError` 만 받는다. `collect` 는 페이로드 안을 대괄호로 집는 곳이 있다(`r["sector"]`·`t["name"]`·`f["sector"]`·`row["total_pct"]`). 형식이 바뀐 페이로드에서 `KeyError`·`TypeError` 가 나면 트레이스백으로 끝나고 `clear()` 가 돌지 않는다. 배치의 짓는 폴더는 새것이라 영향이 없지만, `--out` 으로 같은 폴더에 거듭 쓰는 손 실행에서는 어제 글이 남아 오늘 것처럼 읽힌다(머리말의 "옛 산출물도 지운다" 와 어긋남). 제안: 만들기 단계는 `Exception` 을 받아 지우고 1 로 끝낸다.

3. **[Low] `main` — 산출물 쓰기가 원자적이지 않고 순서가 부분 상태를 남긴다.** `digest.md` → `digest_card.html` → PNG(판마다 브라우저) → `digest.json` 순으로 쓴다. PNG 단계가 배치의 바깥 상한(5분)에 끊기면 `digest.md` 는 있고 `digest.json` 은 없다. 배치는 `digest.md` 가 있으면 X 층을 돌리고 통과하면 그 글을 게시한다. 글 자체는 검사를 마친 것이라 내용 위험은 작지만, 산출물 묶음이 짝이 안 맞는다. 제안: 임시 이름으로 다 쓴 뒤 마지막에 `os.replace` 로 바꾸거나, `digest.json` 을 PNG 전에 쓰고 PNG 결과만 나중에 고친다.

4. **[Low] `render_png` — 판마다 브라우저를 새로 띄운다.** `CARD_LADDER` 6판을 차례로 시도하며 판마다 `sync_playwright()` 와 `launch` 를 새로 한다. 넘침이 이어지는 날은 최대 6번 띄우고, 단계마다 30초 상한이 있어 최악의 경우 바깥 5분 상한에 걸린다. 제안: 브라우저·페이지를 한 번 띄우고 판마다 `set_content`(또는 파일 다시 열기)로 바꿔 잰다.

5. **[Info] `_cached_chromium` — 정렬 키가 이름 꼴에 기댄다.** 키가 `re.search(r"chromium-(\d+)", p).group(1)` 이라 glob 이 받은 이름이 `chromium-` 뒤에 바로 숫자가 오지 않으면 `None.group` 으로 `AttributeError` 가 나고, 그것이 원래의 launch 실패를 가린다(바깥 `except Exception` 이 "카드를 못 찍었다" 로 받는다). 제안: 숫자가 없으면 0 으로 정렬한다.

6. **[Info] `amt`·`ret_str` — 부호를 반올림 전 값으로 정한다.** `-0.4` 억은 `-0`, `-0.004%` 는 `-0.00%` 로 적힌다. `summary.fmt_amt` 도 같은 동작이라 화면과 글이 일치하고 X 층 대조도 통과한다. 바꾸려면 두 곳을 함께 바꿔야 한다.

7. **[Info] 같은 숫자의 두 표기.** `detail_line` 만 `rhu(...) + 0.0` 으로 `-0` 을 피하고 다른 곳은 그대로다. 일관성 문제일 뿐 값은 맞다.

보안·네트워크: `render_png` 는 `file:` 외 요청을 모두 끊고(`page.route`), 브라우저를 받지 않는다 — 깨끗하다. 카드에 들어가는 모든 데이터 문자열은 `_e`(HTML 이스케이프)를 거친다 — 깨끗하다. 금칙어 검사는 본문과 카드의 보이는 글(고정 꼬리 제외) 모두에 대해, 6판 전부를 찍기 전에 한다 — 깨끗하다.

## 테스트 커버리지

`tests/test_digest.py` 가 `importlib` 로 이 파일을 읽어 합성 페이로드(`today`·`change`·`final_diff` 모양)로 돌린다. 머리말에 따르면 글·사실·카드가 페이로드를 그대로 옮기는지, 금칙어가 섞이면 만들지 않는지를 보고, PNG 는 Playwright 가 있을 때만 찍어 본다. 이 리뷰는 시험 파일의 머리 부분만 읽었으므로 항목별 대조는 하지 못했다.

이 리뷰에서 확인하지 못한 경우(시험 추가 후보):

- `--out` 이 게시된 폴더(`reports/latest`·`reports/<기준일>`)를 가리킬 때(심층 리뷰 1).
- 페이로드 모양 어긋남(`KeyError`)에서 옛 산출물이 지워지는지(심층 리뷰 2).
- 바깥 상한에 끊겼을 때의 부분 산출(심층 리뷰 3).

## 개선 제안

1. `--out` 에도 게시본 보호 검사를 건다 — `trust_page.in_published_folder` 와 같은 규칙(심층 리뷰 1). 변이도 `tests/mutations.toml` 에 넣는다.
2. 만들기 단계의 모든 예외에서 `clear()` 를 돌린다.
3. 산출물을 임시 이름으로 쓰고 끝에 한꺼번에 바꾼다.
4. 카드 판 시도에서 브라우저를 한 번만 띄운다.
5. `_cached_chromium` 정렬 키를 이름 꼴에 견고하게 한다.
