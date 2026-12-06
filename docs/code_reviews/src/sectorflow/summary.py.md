# src/sectorflow/summary.py

'오늘 한 장' 의 사실 요약 문장과 목록을 짓는 한 곳이다. 페이로드 `today` 블록(정의는 `scripts/sector_flow.py` 의 `today_block`·`streak_block`·`day_change_block`, 수식은 `docs/formulas.md` §오늘 한 장)의 값을 옮겨 "가장 큰 주체 · 가장 긴 연속 · 평소 범위 밖 칸 · 어제와 부호가 바뀐 섹터" 를 문장으로 만들고, 섹터 순위·1년 %ile 극단 목록·시장 4주체 띠·연속 막대·부호 전환 목록을 돌려준다. TUI 첫 화면(`src/sectorflow/tui/flow_view.py`), 다이제스트(`scripts/digest.py`), 지도 데이터(`src/sectorflow/flowmap.py`)와 게시용 글 초안(`src/sectorflow/caption.py`)이 이 함수들을 그대로 부르고, 웹 두 장은 같은 규칙을 JS 로 다시 적어 검증기 W·T·X 층이 글자를 맞춘다. 점수·판정은 없다. 표준 라이브러리만 쓴다.

## 공개 인터페이스

상수

| 이름 | 뜻 |
|---|---|
| `ACT4` | 시장 4주체 `(키, 이름)` — 기관·외국인·개인·기타법인. '가장 큰 주체' 후보. |
| `HEAT_ACTORS` | 섹터 × 주체 칸의 주체 — 기관·투신+연기금·외국인·개인. |
| `STREAK_ORDER` | 시장 연속 줄이 보는 주체(같은 길이면 앞의 것). |
| `MIN_MEMBERS` | 얇은 섹터 문턱 10(`sector_flow.STREAK_MIN_MEMBERS` 와 같은 값). |
| `UNCLASSIFIED` | `"(미분류)"`. |
| `TOP_K` | 목록 문장에 이름을 적는 개수 3. |
| `NOT_SAID`, `NOT_SAID_SHORT` | 요약 아래 붙는 "이 요약이 말하지 않는 것"(긴 꼴·한 줄 꼴). |
| `BAND_NOTE` | '평소 범위 안·밖' 범례. |
| `FLIP_ACTORS` | 부호 전환을 적는 주체 — 기관·투신+연기금. |

함수

| 시그니처 | 뜻 |
|---|---|
| `fmt_amt(v) -> str` | 억 단위 부호 정수(`+1,140`, `None` 은 `—`). `basis.rhu` 반올림. |
| `fmt_big(v) -> str` | |값| 1조 이상은 `-4.1조`, 아래는 `-3,210억`. |
| `pct_str(p) -> str` | 1년 %ile 의 보이는 정수(`basis.pct_int`) 또는 `—`. |
| `band(p) -> str` | %ile 을 '평소 범위 안 / 밖(위) / 밖(아래)' 로, 값 없으면 빈 글자. |
| `is_extreme(p) -> bool` | `basis.pct_side(p)` 가 있는가. |
| `side(v) -> str` | `순매수`(v ≥ 0 또는 None) / `순매도`. |
| `rarity_text(f) -> str` | `260일 중 12번째로 큰 순매도 · 더 많이 판 날은 3거래일 전` 꼴, 순위 없으면 빈 글자. |
| `strip_lines(d, market) -> list or None` | 시장 4주체 + 투신·연기금 띠 `(주체, 첫 줄, 둘째 줄)`. `series` 없는 옛 리포트면 None. |
| `dominant(net) -> str or None` | 4주체 중 |순매수| 최대(같으면 키가 큰 쪽). |
| `sector_rank(d, market, actor, exclude=()) -> list` | `(섹터, 순매수, %ile)` 금액 큰 순·이름순, 값 없는 섹터와 `exclude` 제외. |
| `extreme_lists(d, market, actor, exclude=()) -> (hi, lo)` | 1년 %ile 극단 섹터 `(섹터, 보이는 %ile, 며칠째)`. |
| `thin(d, markets, sec) -> bool` | `(미분류)` 이거나 종목 수 < `MIN_MEMBERS`. |
| `extreme_cells(d, market, markets) -> (cells, total)` | 평소 범위 밖 (섹터, 주체) 칸과 센 칸 수(얇은 섹터 제외). |
| `summary_items(d, market, markets) -> list or None` | 사실 요약 `(키, 굵은 머리, 나머지)` — 키는 `dom`·`streak`·`ext`·`flip`. |
| `summary_texts(d, market, markets) -> list or None` | `summary_items` 를 한 줄 글자로. |
| `streak_rows(d, market) -> list or None` | 연속 막대 `(주체, 이름, 부호 있는 일수, 글자)`. |
| `flip_rows(d, market) -> list or None` | 부호 전환 `(주체 이름, 섹터, 어제, 오늘)`. |

내부: `_members(d, markets, sec)`, `_more(n)`. CLI 는 없다.

## 데이터 흐름

입력은 이미 읽힌 페이로드 dict 다. 파일·DB·환경 변수를 읽지 않는다.

읽는 키(모두 `.get` 연쇄로 방어)

- `today.market[시장].net[주체] = {v, pct, rank, n, last_more}` — v 는 억원(순매매 수량 × 종가 근사), pct 는 1년 %ile(소수 1자리), rank·n 은 그 값의 260일 중 순위, last_more 는 더 큰 날이 몇 거래일 전인가.
- `today.market[시장].series` — 존재 여부만(옛 리포트 판별).
- `today.sectors[시장][섹터][주체] = {v, pct}`.
- `today.streaks = {lookback, market[시장][주체] = {days, sign, sum, times}}`, 그리고 `today.lookback`(폴백).
- `today.day_change = {prev_date, flips[시장][주체] = [{sector, prev, now}], extreme[시장][주체][hi|lo][섹터] = 며칠째}`.
- `n_by_sector[시장][섹터]` — 종목 수.

처리

```
summary_items(d, market, markets)
  today 가 dict 이고 sectors 가 있어야 시작(아니면 None)
  1 dom    : net -> dominant -> fmt_big(v) side(v) + pct_str + band + rarity_text
  2 streak : STREAK_ORDER 중 days 최대(같으면 앞) -> days >= 2 일 때만 문장
             누적 fmt_big(sum), lookback 중 같은 방향 연속 횟수 times
  3 ext    : extreme_cells -> 얇은 섹터 제외, HEAT_ACTORS 칸 중 pct 있는 것 total,
             pct_side 극단인 칸을 |pct-50| 큰 순 -> 앞 TOP_K 개 + "외 N"
  4 flip   : day_change.prev_date 가 있으면 기관 부호 전환 섹터 수와 앞 TOP_K 개
summary_texts = [머리 + 나머지 for each]

extreme_lists(d, market, actor)
  sector_rank -> pct_side 로 hi/lo 가르기 -> 실린 소수 값으로 정렬(같으면 이름)
  -> (섹터, pct_int, day_change.extreme 의 며칠째)
```

출력은 문자열·튜플 목록이다. 음수 부호는 ASCII `-` 이고, 웹은 `−`(U+2212)를 써서 검증기가 부호를 맞춘 뒤 대조한다(모듈 독스트링).

## 호출 관계

부르는 쪽(직접 연 파일로 확인)

- `src/sectorflow/tui/flow_view.py` — `from sectorflow import summary as SUMMARY`(첫 화면 사실 요약·상하위·극단 목록, `dominant_of`·`_today_rank` 가 이 함수를 부른다고 독스트링이 적는다).
- `scripts/digest.py` — `NOT_SAID_SHORT`, `dominant`, `extreme_lists`, `sector_rank`, `summary_items`. 다이제스트가 순위·극단·가장 큰 주체를 다시 정하지 않는다는 저장소 규칙의 실체다.
- `src/sectorflow/flowmap.py` — `import summary`(지도 머리글, 금액 꼴·`dominant`).
- `src/sectorflow/caption.py` — `summary.dominant`, `summary.fmt_big`, `summary.UNCLASSIFIED`, `summary.ACT4`.
- 모듈 독스트링에 따르면 `scripts/verify_report.py` W 층이 웹에 그려진 글자를 `summary_texts` 결과와 맞추고, T 층이 극단 목록과 며칠째 표지를 맞춘다.

부르는 것

- `sectorflow.basis` — `PCT_HI`, `PCT_LO`, `pct_int`, `pct_side`, `rhu`.

## 불변식·단위·경계

- 금액 단위는 억원이다. `fmt_big` 의 조 전환 문턱은 반올림한 값 기준 10,000억이며, 조는 소수 1자리(`rhu(v/10000, 1)`)다 — 9,999.6억은 `+1.0조` 로 간다(경계가 반올림과 일관된다).
- 반올림은 전부 `basis.rhu`(0.5 는 0 에서 먼 쪽)다. 파이썬 서식의 은행가 반올림을 쓰지 않아 웹 JS `RHU` 와 같은 글자가 나온다.
- 극단 판정은 `basis.pct_side` 한 곳이고, **보이는 정수**(≥95·≤5)로 가른다. 정렬은 실린 소수 값으로 해서 같은 정수 안에서 더 극단인 쪽이 앞이다.
- `fmt_amt(v)` 는 부호를 반올림 전 값에서 정한다. −0.5 < v < 0 이면 `-0`, 0 ≤ v < 0.5 면 `+0` 이 된다 — 미세한 방향을 남기는 동작이며 `flow_view.fmt_amt` 와 같다.
- 얇은 섹터 판정(`thin`)은 `n_by_sector`(페이로드 전 구간 종목 수)를 쓴다. 원장의 창별 종목 수와는 정의가 다르다(1일 요약에는 창이 없다).
- `dominant` 는 v 가 `None` 인 주체를 후보에서 뺀다. 결측은 0 이 아니다. 같은 |v| 면 키 문자열이 큰 쪽(`inst` > `indiv` > `forgn` > `etc`)이다.
- 연속은 2일 이상만 문장이 된다. 하루짜리는 '연속' 이 아니다.
- 날짜: `prev_date` 의 `[5:]`(MM-DD)만 쓴다. ISO 문자열을 전제한다.
- `None`·빈 dict 는 `.get(...) or {}` 로 흡수하고, 값 결측은 `—`·빈 글자로 낸다.

## 오류 처리와 종료 코드

- 예외를 잡지도 던지지도 않는다. 옛 리포트(키 없음)는 `None` 반환으로 알린다(`strip_lines`·`summary_items`·`streak_rows`·`flip_rows`).
- 페이로드 원소가 dict 가 아니면(예: `today.sectors[시장][섹터]` 가 `null`) `AttributeError` 가 그대로 올라간다 — 페이로드는 배치가 짓는 신뢰된 입력이라는 전제다.
- `basis.rhu` 에 `nan`·`inf` 가 들어오면 `ValueError`·`OverflowError` 다(`docs/code_reviews/src/sectorflow/basis.py.md` 리뷰 1).
- 종료 코드 없음(라이브러리).

## 심층 리뷰

1. [Low] `streak_rows` 와 `summary_items` — 같은 '연속' 글에서 lookback 을 다르게 찾는다. `summary_items` 는 `streaks.lookback` 이 없으면 `today.lookback` 으로 떨어지지만, `streak_rows` 는 `streaks.lookback` 만 본다. `times` 는 있는데 `streaks.lookback` 이 빠진 페이로드면 막대 글자는 "None일 중 같은 방향 …" 이 되고 요약 문장은 정상 숫자를 적는다. 같은 화면의 두 글이 다른 말을 한다. 제안: lookback 을 구하는 작은 함수 하나를 두 곳이 같이 쓰고, 둘 다 없으면 그 꼬리 절을 빼게 한다. `summary_items` 도 둘 다 없을 때 "None일 중" 을 낸다(같은 수정으로 닫힌다).

2. [Low] `rarity_text` — v 가 정확히 0(또는 `None`→0)인데 순위가 있으면 `side(0)` 은 `순매수` 인데 꼬리는 `'산' if v > 0 else '판'` 이라 "…큰 순매수 · 더 많이 판 날은 …" 이 된다. 부호 판정 규칙이 한 문장 안에서 둘이다. 실패 장면: 어느 주체의 하루 순매수가 0 으로 보고된 날(0 은 '0 또는 미보고' — 저장소 데이터 함정) 띠 둘째 줄이 모순된 문장을 적는다. 제안: 꼬리도 `side(v)` 를 따르게 하거나 v == 0 이면 순위 문장 자체를 내지 않는다.

3. [Low] `summary_items`(streak 분기) — `'순매수' if f.get('sign', 0) > 0 else '순매도'` 는 `sign` 이 0·결측이면 순매도로 적는다. `days ≥ 2` 인 연속에서 sign 이 0 일 수는 없다는 생산자 쪽 불변식에 기댄다. 같은 기대를 `streak_rows` 는 `sg = 1 if sign > 0 else -1` 로 한다. 제안: sign 이 ±1 이 아니면 문장을 내지 않는 방어를 둔다 — 틀린 방향을 적는 것보다 없는 편이 낫다(저장소의 결측 규칙과 같다).

4. [Low] `extreme_lists` — 지역 변수 `side` 가 같은 모듈의 함수 `side` 를 가린다. 지금 이 함수 안에서는 함수 `side` 를 부르지 않아 동작 문제는 없지만, 나중에 이 루프 안에 `side(v)` 를 쓰면 문자열을 부르려다 `TypeError` 가 난다. 제안: 지역 변수를 `ext` 따위로 바꾼다.

5. [Info] `extreme_lists`·`sector_rank` — 얇은 섹터·`(미분류)` 를 스스로 빼지 않고 `exclude` 를 부르는 쪽에 맡긴다. 반면 `extreme_cells` 는 `thin` 으로 스스로 뺀다. 두 극단 개념(섹터 극단 목록 / 칸 극단 수)의 제외 규칙이 다른 곳에 있다. 지금은 다이제스트가 `(미분류)` 를 `excluded` 로 따로 관리한다고 `scripts/digest.py` 머리말이 적는다. 일관성을 위해 기본 `exclude` 를 문서화하거나 `thin` 을 쓰는 선택지를 함수에 두는 편이 읽기 쉽다.

6. [Info] `dominant` — 같은 |v| 일 때 키 문자열 사전순 최대를 고른다. 결정적이지만 뜻이 있는 규칙은 아니다(독스트링은 "키가 큰 쪽" 이라고 정확히 적는다). 웹 JS 사본이 같은 규칙인지가 검증기 대조의 전제다.

7. [Info] `summary_items` — `extreme_cells` 의 `total` 은 %ile 이 있는 칸만 센다. 분모가 0 이면 "0칸/0칸 — 없음" 이 된다. 거짓은 아니지만 "칸이 없다" 와 "극단이 없다" 를 같은 문구로 적는다.

정확성·보안·동시성 측면에서 이 파일은 순수 함수 모음이라 부작용이 없고, 입력 변형도 하지 않는다. 성능은 섹터 수 × 주체 수의 선형 순회라 문제가 없다.

## 테스트 커버리지

전문 검색 없이 확인한 범위다.

- `tests/test_digest.py` — `scripts/digest.py` 를 통해 `summary_items`·`extreme_lists`·`sector_rank`·`dominant` 가 간접으로 돈다(합성 `today` 페이로드).
- `tests/test_caption.py`·`tests/test_flowmap.py` — `dominant`·`fmt_big`·`UNCLASSIFIED` 가 간접으로 돈다.
- `tests/test_tui_flow_view.py`(이름은 `tests/mutations.toml` 의 guard 목록에서 확인)는 첫 화면을 통해 이 모듈을 탈 것으로 보이나 이번 검토에서 열지 않았다.
- 이 모듈 이름을 딴 직접 단위 테스트 파일은 없었다.

빈틈

- lookback 폴백 차이(리뷰 1), v = 0 문장(리뷰 2), sign 0(리뷰 3)을 보는 직접 테스트가 없다.
- `fmt_big` 조 전환 경계(9,999.4·9,999.5·−9,999.5)와 `fmt_amt` 의 `-0` 동작을 고정하는 테스트가 있으면 웹 사본과 갈라질 때 먼저 잡힌다.

## 개선 제안

1. lookback 을 구하는 함수를 하나로 합치고 결측이면 꼬리 절을 뺀다(리뷰 1).
2. 순위 문장의 부호 판정을 `side` 하나로 통일한다(리뷰 2).
3. 연속 sign 방어를 넣는다(리뷰 3).
4. 이 모듈 전용 단위 테스트를 만들어 경계값(조 전환, 극단 정수 경계 94.5·95.0·5.5·5.0, 동률 정렬)을 고정하고 변이를 단다.
5. 지역 변수 `side` 이름을 바꾼다(리뷰 4).
