# src/sectorflow/flowmap.py

역할 — 수급 지도 페이지(`map.html`)에 심을 데이터를 짓는 순수 계산 모듈이다. 입력은 `scripts/sector_flow.py` 가 만든 페이로드(배치·데모·BYO 수급만 페이로드 모두)이고, 출력은 JSON 으로 직렬화되는 dict/list 다. 표준 라이브러리만 쓰며 DB·파일·네트워크를 만지지 않는다(유일한 부수 효과는 없다). 관측 가능한 (주체, 섹터) 순매수만 간선으로 만들고, 섹터→섹터·주체→주체 구조는 데이터에도 만들지 않는다 — 근거는 `docs/superpowers/specs/2026-08-29-money-flow-ledger.md` §2 와 `docs/superpowers/specs/2026-11-21-flow-map-brand-design.md` §3.1 이다. 4주체 합의 잔차는 4주체에 안분하지 않고 별도 노드 `RESID` 로 둔다. 이 모듈의 결과를 HTML 에 심는 것은 `scripts/sector_map.py`, 같은 합계 규칙으로 게시용 글을 쓰는 것은 `src/sectorflow/caption.py` 다.

## 공개 인터페이스

상수

| 이름 | 값·뜻 |
|---|---|
| `ACTORS` | `("indiv", "forgn", "inst", "etc")` — 페이로드 `flows[시장][섹터]` 의 주체 키, 화면 노드 순서 |
| `RESID` | `"resid"` — 잔여 노드 키(= −Σ4주체) |
| `ACTOR_LABEL` | 주체 키 → 한글 이름(개인·외국인·기관·기타법인·잔여) |
| `Sums` | 타입 별칭 `dict[str, dict[str, float]]` — 섹터 → 주체 → 억원 |
| `TAIL_SHARE` | `0.01` — 꼬리 묶기 몫 문턱(목록 안 몫) |
| `MAX_SHOWN` / `MIN_SHOWN` | `12` / `8` — 보이는 섹터 수의 상한·바닥 |
| `EPS` | `1e-9` — 이보다 작은 절댓값은 간선이 아니다 |
| `NODE_ORDER` | `(*ACTORS, RESID)` |
| `DETAIL_FIRST` | `("invtrt", "penfnd_etc")` — 기관 세부 중 먼저 보일 키(투신·연기금) |
| `INST_OTHER` | `"inst_other"` — 기관 − Σ세부 |
| `DETAIL_PREFIX` | `"inst:"` — 세부 키를 주체처럼 쓸 때의 머리 |
| `STREAM_TOP` / `STREAM_N` / `STREAM_DIGITS` | `10` / `120` / `1` — 시간 흐름 보기의 섹터 수·날짜 수·소수 자릿수 |
| `ALL_MARKETS` | `"전체"` |
| `N_FACTS` | `3` — 머리글 사실 줄 수 |
| `MAP_WINDOWS` | `(1, 5, 20, 60, 120)` — 지도 창(거래일) |
| `MAP_JSON_MAX` | `600_000` — 지도 JSON 바이트 상한 |
| `TIMELAPSE_N` / `TIMELAPSE_STEP` | `60` / `10` — 타임랩스 기본 프레임 수·줄이는 폭 |

함수

| 시그니처 | 뜻 |
|---|---|
| `present_actors(P) -> tuple[str, ...]` | 페이로드가 가진 주체. `P["capability"]["actors"]` 가 있으면 그 교집합, 없으면 `ACTORS` |
| `has_resid(P) -> bool` | 4주체가 다 있을 때만 잔여 노드를 그린다 |
| `window_sums(P, markets, i0, i1) -> Sums` | `markets` 를 더한 섹터별 주체 순매수, 날짜 색인 `i0..i1` 양끝 포함, None 은 0 |
| `exchange_graph(sums) -> dict` | 보기 1 "넘긴 쪽 → 섹터 → 넘겨받은 쪽" 그래프(`sectors`·`tail`·`left`·`right`·`gross`) |
| `actor_graph(sums, actor) -> dict` | 보기 2 — 한 주체의 `gave`·`took`·`net`·`tail_gave`·`tail_took`. 모르는 주체면 `KeyError` |
| `detail_keys(P) -> list[str]` | 기관 세부 키의 화면 순서 |
| `inst_detail_sums(P, markets, i0, i1)` | 섹터 → 세부 키 → 억원, 끝에 `INST_OTHER` |
| `with_detail(sums, detail) -> Sums` | 합계에 `inst:<키>` 를 붙인 새 합계(보기 2 전용) |
| `frames(P, markets, *, span=1, n=60) -> dict` | 타임랩스 — 마지막 `n` 거래일의 보기 1 그래프, 노드 순서는 한 번만 정한다 |
| `stream_series(P, markets, actor, n=STREAM_N) -> dict` | 시간 흐름 — 한 주체의 섹터별 하루 순매수 띠 |
| `market_list(P, market) -> list[str]` | 화면 시장 이름 → 더할 페이로드 시장들 |
| `map_headline(P, market, win) -> dict` | 지도 머리글 `lead` 한 줄과 `facts` 간선 큰 순 줄들 |
| `actor_keys(P) -> list[str]` | 보기 2 에서 누를 수 있는 주체(4주체·잔여·기관 세부·기관 나머지) |
| `stream_data(P, markets, n=STREAM_N) -> dict` | 시간 흐름 보기 묶음(날짜 한 번, 시장 × 주체 띠) |
| `capability_marks(P) -> dict` | 증권사 표지(`actors`·`missing`·`broker`·`verified`·`cap_note`) |
| `build_map_data(P) -> dict` | `map.html` 에 심을 전체 묶음 — 모듈의 진입점 |

비공개 도우미: `_span`, `_split`, `_add`, `_ordered`, `_n_shown`, `_rows`, `_assemble`, `_cut`, `_big`, `_size`. CLI 는 없다.

## 데이터 흐름

입력 — 페이로드 dict 의 키 `dates`(ISO 날짜 목록), `sectors`(섹터 순서), `markets`(예: 거래소·코스닥), `flows[시장][섹터][주체]`(날짜축 배열, 억원, 순매수 수량 × 종가 근사, None 은 결측), 선택 키 `detail[시장][섹터][세부키]`, `detail_labels`, `capability`(`actors`·`broker_labels`·`verified`), `venue`(`KRX+NXT` 이면 통합 표지), `demo`, `sector_source`. 수익률·`today` 등 다른 키는 읽지 않는다(그래서 BYO 수급만 페이로드도 같은 길을 탄다).

처리 순서(`build_map_data`):

1. `N = len(dates)`, 창 `windows = [w for w in MAP_WINDOWS if w <= N]`, 시장 `markets = [ALL_MARKETS, *P["markets"]]`, 보기 2 키 `actor_keys(P)`.
2. 시장 × 창마다 `window_sums(P, market_list(P, m), N - w, N - 1)` 로 섹터 × 주체 합을 만든다. 여기서 `present_actors`·`has_resid` 로 그릴 주체와 잔여 여부를 정하고, 잔여는 `0.0 - Σ주체`(−0.0 방지)다.
3. 기관 세부 키가 있으면 `inst_detail_sums` → `with_detail` 로 `inst:<키>` 를 덧붙인 합(`full`)을 만든다.
4. 보기 1 `exchange_graph(sums)` — `_rows` 가 섹터마다 `_split` 으로 순매도(give, 절댓값)·순매수(take)를 나누고 노드 높이 `max(Σgive, Σtake)` 를 매긴다. 안정 정렬 뒤 `_n_shown` 이 보일 개수를 정하고 `_assemble` 이 주체 노드 높이(`left`·`right`)와 꼬리(`기타` 묶음)를 짓는다.
5. 보기 2 `actor_graph(full, a)` — 키마다 순매도·순매수 섹터 목록, `_cut` 으로 같은 꼬리 규칙(분모는 그 주체의 gross).
6. 머리글 `map_headline(P, m, w)` — 창 합계의 주체별 시장 합을 `summary.dominant` 로 부호별 가장 큰 주체를 고르고, `facts` 는 (섹터, 주체) 간선 큰 순 `N_FACTS` 줄. 금액 꼴은 `_big`(= `summary.fmt_big` + U+2212 부호).
7. 머리 표지 — `basis.DATA_BASIS_SHORT` 또는 `DATA_BASIS_INTEGRATED_SHORT`, `basis.sector_source_label`, `capability_marks`, 라벨표(`ACTOR_LABEL` + `inst:<키>` 라벨 + `기관 나머지`).
8. 시간 흐름 `stream_data(P, markets)` — 시장 × 주체마다 `stream_series`.
9. 타임랩스 `frames(P, market_list(P, m), span=1, n)` 를 시장마다. `_size(out)` 이 `MAP_JSON_MAX` 를 넘으면 `n` 을 `TIMELAPSE_STEP` 씩 줄여 다시 짓는다. `n` 이 0 이 되면 크기와 상관없이 돌려준다.

출력 — dict 하나: `asof`, `demo`, `basis`, `sector_source`, `actors`·`missing`·`broker`·`verified`·`cap_note`, `markets`, `windows`(정수), `labels`, `views[시장][str(창)] = {exchange, actors, headline}`, `timelapse[시장] = {dates, order, frames}`, `stream = {dates, views}`. 파일·표준 출력에는 쓰지 않는다.

```
payload.json (dict)
   |
   +-- present_actors / has_resid ---------------------------+
   |                                                         |
   v                                                         v
window_sums(시장들, i0, i1) --> exchange_graph --> views[m][w].exchange
   |                       \--> map_headline  --> views[m][w].headline
   +-- inst_detail_sums --> with_detail --> actor_graph --> views[m][w].actors
   |
   +-- stream_series (시장 x 주체) ---------------------------> stream
   +-- frames (span=1, n=60, 크기 넘으면 n-10 반복) ------------> timelapse
   +-- capability_marks / basis / labels --------------------> 머리 표지
   v
build_map_data() 결과 dict --> scripts/sector_map.py 가 const D = ... 로 심는다
```

## 호출 관계

호출하는 쪽(확인한 것):

- `scripts/sector_map.py` — `build_map_data` 를 불러 템플릿에 심는다. 이 스크립트를 통해 `scripts/daily_report.sh`(배치), `src/sectorflow/byo.py`(`sector-flow-byo map`), `src/sectorflow/demo.py`(`_stamp`), `site/build.py`(랜딩·날짜 쪽), `scripts/day_cards.py`(날짜 카드)가 간접 호출한다.
- `src/sectorflow/caption.py` — `window_sums`, `market_list`, `present_actors`, `ACTOR_LABEL`, `EPS`, `ALL_MARKETS`, `map_headline` 을 직접 쓴다(게시용 글 초안과 지도 머리글을 같은 규칙으로 센다).
- `src/sectorflow/demo.py` 의 `_fingerprint` 가 이 파일의 바이트를 해시한다(데모 재생성 판단).
- `scripts/verify_report.py` 의 M 층은 이 모듈 없이 일별 배열에서 지도 데이터를 다시 센다(`scripts/daily_report.sh` 주석 기준) — 독립 대조자이지 호출자가 아니다.
- 검사: `tests/test_flowmap.py`(직접), `tests/test_byo_map.py`(`build_map_data` 와 결과 대조, `MAP_WINDOWS`), `tests/test_map_card.py`·`tests/test_site.py`·`tests/test_day_cards.py`(`sector_map` 을 거쳐 간접).

부르는 쪽: `sectorflow.summary`(`dominant`, `fmt_big`), `sectorflow.basis`(`DATA_BASIS_SHORT`, `DATA_BASIS_INTEGRATED_SHORT`, `sector_source_label`), `sectorflow.josa.josa`, 표준 `json`.

## 불변식·단위·경계

- 단위 — 모든 값은 페이로드와 같은 억원(순매수 수량 × 종가 근사)이다. 이 모듈은 단위를 바꾸지 않고, 머리글 글자만 `summary.fmt_big` 의 억/조 꼴로 바꾼다.
- 결측 — `window_sums`·`_span`·`stream_series` 는 None 을 0 으로 센다(합계 자리라 0 과 미보고를 구별하지 않는다). 그 시장에 없는 섹터도 0 이다. 반면 **주체가 통째로 없는 경우**(BYO 증권사 능력)는 0 으로 그리지 않고 노드·간선·머리글·시간 흐름에서 뺀다 — "0 은 0 또는 미보고, 없음은 모름" 원칙을 지킨다.
- 잔여 — `has_resid` 일 때만 `RESID = 0.0 − Σ4주체`. 잔여가 있으면 섹터마다 Σ(4주체 + 잔여) = 0 이므로 Σgive = Σtake 가 성립한다(`exchange_graph` 의 보존식, `tests/test_flowmap.py` 의 `test_conservation_per_sector`).
- 간선 문턱 — 절댓값이 `EPS` 이하인 값은 간선이 아니다(부동소수 찌꺼기 방지).
- 꼬리 규칙(분모 게이트) — `_n_shown`: 큰 순 상위 `MAX_SHOWN` 개 중 몫(값 ÷ gross)이 `TAIL_SHARE` 이상인 개수, 단 바닥 `MIN_SHOWN`, 그리고 전체 개수 이하. gross 가 0 이면 몫을 세지 않는다. 문턱은 목록 안 몫이라는 저장소 규칙을 따른다. `actor_graph` 의 몫 분모는 그 주체의 gross(Σ|순매수|)다.
- 정렬 — 노드 높이·금액 큰 순, 같으면 입력(페이로드) 순서(안정 정렬). `stream_series` 는 (−gross, 섹터 색인), `map_headline.facts` 는 (−|값|, 섹터 순서, 주체 순서).
- 창 색인 — `window_sums(P, ms, i0, i1)` 는 슬라이스 `vals[i0:i1+1]` 이다. `build_map_data` 는 `w <= N` 인 창만 쓰고, `frames` 는 `n <= N - span + 1` 로 잘라 `i0 >= 0` 을 지킨다. 함수 자체는 음수 `i0` 를 막지 않는다(심층 리뷰 2).
- 타임랩스 노드 순서 — 구간 전체(첫 프레임 창 시작 ~ 마지막 날) 합의 `exchange_graph` 로 한 번 정하고, 프레임의 `sectors` 는 늘 그 순서 전부다(간선이 없으면 빈 give·take). 꼬리는 순서 밖 섹터 중 그날 간선이 있는 것.
- 반올림 — `stream_series` 만 소수 `STREAM_DIGITS` 자리로 반올림한다(표시용). 화면이 5일 합·누적을 이 값으로 더하므로 n일 합에는 최대 0.05 × n 의 반올림 누적이 생긴다(설계상 허용, 문서화돼 있다).
- 창 키 — `views[m]` 의 창 키는 JSON 과 같게 문자열(`"5"`), `windows` 목록은 정수다.
- 날짜·시간대 — 날짜는 페이로드 문자열을 그대로 옮긴다. 시간대 처리 없음.
- 빈 페이로드 — `N = 0` 이면 `windows` 가 비고 `asof` 는 None, 타임랩스·시간 흐름은 빈 목록이다. 예외는 없다.

## 오류 처리와 종료 코드

- `actor_graph` — `NODE_ORDER` 밖이고 `inst:` 세부로도 합에 없으면 `KeyError(actor)`.
- `stream_series` — `ACTORS` 밖(잔여 포함)이면 `KeyError(actor)`.
- `window_sums` — `P["sectors"]`·`P["flows"]` 가 없으면 `KeyError`(페이로드 형식 오류는 그대로 올린다).
- `inst_detail_sums` — `inst` 가 `present_actors` 에 없으면 `inst[s]["inst"]` 에서 `KeyError`. `build_map_data` 는 `actor_keys` 가 그 경우 세부 키를 만들지 않으므로 이 길을 타지 않는다.
- 크기 상한 — 넘으면 타임랩스를 줄이고, 0 프레임까지 줄여도 넘으면 경고 없이 그대로 돌려준다.
- 재시도·시간 상한·종료 코드 — 해당 없음(라이브러리). 호출하는 `scripts/sector_map.py` 가 예외를 그대로 올리고, 배치는 `_bounded` 2분 상한 안에서 그 실패를 부속 실패(`SIDE_FAIL`)로 다룬다.

## 심층 리뷰

1. **[Medium] `exchange_graph` / `_assemble` — 문서화된 보존식이 잔여 없는 페이로드에서 깨진다.** 머리말은 "`gross` = Σ노드 높이 = Σleft = Σright" 라고 적는다. 이것은 섹터마다 Σgive = Σtake 일 때만 참이고, 그 등식은 잔여 노드가 있어야(4주체가 다 있어야) 성립한다. BYO 증권사 능력으로 기타법인이 빠진 페이로드(`has_resid` 거짓)에서는 한 섹터가 개인 −100, 외국인 +30, 기관 +40 이면 give 100, take 70, 노드 높이는 `max` 로 100 이다. 그러면 Σleft 100, Σright 70, gross 100 으로 세 값이 갈린다. 템플릿이 양쪽 기둥을 같은 gross 로 비례 배치한다면 오른쪽 기둥이 짧게 그려지고, 노드 높이와 간선 폭의 합이 맞지 않는 그림이 나온다. `tests/test_flowmap.py` 에는 `capability` 가 든 페이로드를 쓰는 검사가 없다. 제안: (a) 머리말에 "잔여가 있을 때만" 조건을 적고, (b) `gross_left`·`gross_right` 를 따로 돌려주거나 템플릿이 `max` 로 배치하게 하고, (c) 기타법인 없는 capability 페이로드로 보존식·배치 검사를 더한다.

2. **[Low] `window_sums` / `map_headline` — 창이 날짜 수보다 길면 음수 색인이 조용히 다른 구간을 만든다.** `map_headline(P, m, win)` 은 `N - win` 을 그대로 `i0` 로 넘기고 `_span` 은 `vals[i0:i1+1]` 로 자른다. `win > N` 이면 `i0` 가 음수라 파이썬 슬라이스가 끝에서부터 센 구간이 되어, 예컨대 N=3, win=5 면 `vals[-2:3]` 로 마지막 이틀만 더하는데 머리글은 "최근 5거래일" 이라 적는다. `build_map_data` 는 창을 `w <= N` 으로 거르고 `caption.caption` 은 창 1 만 써서 지금 길에서는 일어나지 않는다. 공개 함수의 함정이라 다음 호출자가 밟을 수 있다. 제안: `window_sums` 첫머리에서 `i0 = max(0, i0)` 로 자르거나, `i0 < 0` 이면 `ValueError` 를 올린다.

3. **[Low] `capability_marks` — `verified` 가 빠진 capability 를 검증된 것으로 표시한다.** `bool(cap.get("verified", True))` 이므로 capability dict 는 있는데 `verified` 키가 없으면 참이 되어 "미검증 어댑터" 배지가 사라진다. 배치(capability 없음)에서 참인 것은 맞지만, capability 가 있는 BYO 페이로드에서 키 누락은 모름으로 다루는 편이 저장소 원칙(모름은 0·참으로 채우지 않는다)에 맞다. 제안: `cap` 이 있으면 기본값을 False 로, 없으면 True 로 가른다.

4. **[Low] `map_headline` · `exchange_graph` — `(미분류)` 를 일반 섹터로 다룬다.** `src/sectorflow/caption.py` 의 `day_facts` 는 섹터를 고를 때 `summary.UNCLASSIFIED` 를 "섹터가 아니다" 라며 빼지만, 이 모듈의 `facts`·보기 1·보기 2 는 그 이름을 다른 섹터와 똑같이 줄 세운다. 같은 날 지도 머리글은 "(미분류) — 개인 …" 을 맨 위 사실로 적고 게시용 글은 다른 섹터를 적는 일이 생길 수 있다. 시장 합에는 넣어야 맞으므로(캡션도 넣는다), 갈라야 할 곳은 "섹터를 고르는 자리" 뿐이다. 제안: `facts` 후보에서 `UNCLASSIFIED` 를 빼거나, 지도에서도 따로 표지하고 그 정책을 한 곳(`summary`)에 둔다.

5. **[Low] `present_actors` — `actors` 키가 없는 capability 는 주체 0개가 된다.** `cap.get("actors") or ()` 라서 capability 가 있는데 `actors` 가 없거나 비면 그릴 주체가 하나도 없다. `capability_marks` 가 4주체 전부를 `missing` 으로 적어 안내 문구는 나오므로 조용한 실패는 아니지만, 형식 오류(키 누락)와 "정말 아무 주체도 안 준다" 를 구별하지 못한다. 제안: 키 누락은 형식 오류로 올리거나 `ACTORS` 로 돌아간다.

6. **[Low] `build_map_data` — 같은 창 합을 여러 번 계산하고 크기 조정에서 전체를 다시 직렬화한다.** 시장 × 창마다 `window_sums` 를 `sums` 로 한 번, `inst_detail_sums` 안에서 또 한 번, `map_headline` 안에서 또 한 번 부른다(세 번). 크기 조정 루프는 반복마다 모든 시장의 `frames` 를 다시 짓고 `_size(out)` 로 전체 묶음(보기 1·2·시간 흐름 포함)을 직렬화한다 — 최대 7회. 260일·수십 섹터에서는 배치 상한(2분) 안이지만, 날짜·섹터가 늘면 선형 이상으로 는다. 제안: 창 합을 한 번 계산해 넘기고, 크기는 타임랩스 부분만 재서 고정부 크기에 더한다.

7. **[Info] `build_map_data` — 크기 상한은 상한이 아니라 목표다.** 타임랩스를 0 프레임까지 줄여도 보기 1·2·시간 흐름만으로 `MAP_JSON_MAX` 를 넘으면 그대로 돌려준다(머리말에 "보기 1·2 는 줄이지 않는다" 고 적혀 있다). 넘었다는 사실을 호출자가 알 길이 없다. 제안: 결과에 `oversize` 표지를 두거나 `scripts/sector_map.py` 가 경고를 찍게 한다.

8. **[Info] `stream_series` — 기타 띠는 합한 뒤 반올림한다.** 개별 띠는 날마다 반올림된 값이고 기타 띠는 원값 합을 반올림한다. 화면에서 모든 띠를 더한 값과 원값 합은 띠 수 × 0.05 까지 어긋날 수 있다. 표시용이라 정한 설계이고 `test_stream_series_orders_by_gross_and_bundles_the_rest` 가 허용 오차 0.051 로 본다.

9. **[Info] 정확성·보안 기타** — 섹터→섹터·주체→주체 짝을 만들지 않는 설계는 코드가 지킨다(간선의 두 끝은 늘 주체 하나와 섹터 하나, 섹터 이름은 값으로만 나온다 — `test_no_sector_to_sector_keys`). 외부 입력을 실행하거나 파일을 쓰지 않아 보안 표면은 없다. 공유 상태·동시성 문제도 없다(전역 변경 없음). 죽은 코드는 보이지 않는다.

## 테스트 커버리지

- `tests/test_flowmap.py` — 손 페이로드로 손계산과 맞춘다: 창 합·시장 합(`test_window_sums_adds_markets_and_days`), 잔여 부호(`test_resid_is_negative_sum`, `test_resid_side_follows_sign`), None=0(`test_none_counts_as_zero`), 보존식(`test_conservation_per_sector`), 0 간선 제거(`test_zero_edges_dropped`), 꼬리 규칙(`test_tail_collapses_small`, `test_tail_keeps_minimum`), 짝 구조 부재(`test_no_sector_to_sector_keys`), 보기 2(`test_actor_graph_splits_by_sign`, `test_net_equals_took_minus_gave`, `test_unknown_actor_raises`, `test_actor_graph_accepts_detail_key`), 기관 세부(`test_detail_plus_other_equals_inst`, `test_detail_order_puts_invtrt_penfnd_first`), 타임랩스(`test_frames_order_fixed`, `test_frame_count_capped_by_dates`, `test_span5_is_rolling_sum`), 머리글(`test_headline_uses_summary`, `test_headline_facts_are_marginal_edges`, `test_headline_wording_clean`), 창 거르기(`test_windows_beyond_dates_skipped`), 크기 상한(`test_size_budget`), 수급만 페이로드(`test_flows_only_payload_ok`), 시간 흐름(`test_stream_series_*`, `test_stream_data_in_the_map_bundle`). 데모 페이로드 픽스처는 합성 데모 DB 를 `scripts/sector_flow.py` 로 한 번 돌려 만든다.
- `tests/test_byo_map.py` — BYO 지도의 데이터가 같은 페이로드의 `build_map_data` 와 같음을 본다.
- 빈 곳: `present_actors`·`has_resid`·`capability_marks` 의 capability 분기(기타법인 없는 증권사, `verified` 누락, `actors` 누락)와 그때의 보존식(심층 리뷰 1)·`venue == "KRX+NXT"` 표지 분기를 이 파일에서 직접 보는 검사가 없다. `map_headline` 의 `win > N`(심층 리뷰 2)과 `(미분류)` 처리(심층 리뷰 4)도 검사가 없다.

## 개선 제안

1. capability 페이로드(기타법인 없음)에서 보존식이 깨지는 것을 문서·데이터·검사에 반영한다(심층 리뷰 1).
2. `window_sums` 가 음수 시작 색인을 거부하거나 자르게 한다(심층 리뷰 2).
3. `capability_marks` 의 `verified` 기본값을 capability 유무로 가른다(심층 리뷰 3).
4. `(미분류)` 를 섹터로 고르는 자리의 정책을 캡션과 맞춘다(심층 리뷰 4).
5. 창 합 재계산과 크기 조정의 전체 재직렬화를 줄이고, 상한 초과를 호출자에게 알린다(심층 리뷰 6·7).
6. 위 분기들에 대한 검사를 `tests/test_flowmap.py` 에 더하고 `tests/mutations.toml` 에 짝 변이를 넣는다.
