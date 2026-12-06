# src/sectorflow/caption.py

하루 수급 지도의 게시용 글 **초안**을 짓는 모듈이자 CLI(`sector-flow-caption`)다. `payload.json` 의 마지막 날을 읽어 X·텔레그램에 붙일 짧은 한국어 글을 표준 출력에 쓴다. 보내지 않고 네트워크를 쓰지 않는다. 실데이터 글은 KRX·키움 자료의 재배포 권리 회신 전에는 밖에 게시하지 않는다는 경고를 표준 오류에 낸다. 숫자는 지도와 같은 길로 센다 — 창 합계는 `sectorflow.flowmap.window_sums`, 가장 큰 주체는 `sectorflow.summary.dominant`, 금액 꼴은 `summary.fmt_big`. 두 주체를 잇지 않는다("개인이 판 것을 외국인이 받았다" 는 주변합으로 정해지지 않는다). 그래서 '가장 크게 순매도한 주체가 가장 많이 넘긴 섹터' 와 '가장 크게 순매수한 주체가 가장 많이 받은 섹터' 를 따로 적고, 지도 낱말 검사(`wording.map_hits`)에 걸리면 글을 내지 않는다. 공개 랜딩의 날짜 영구 링크(`site/build.py`)와 날짜 카드(`scripts/day_cards.py`)가 `upto`·`PERMALINK_DAYS` 를 쓴다.

## 공개 인터페이스

CLI — `sector-flow-caption`(`pyproject.toml`), `python -m sectorflow.caption`

| 옵션 | 뜻 |
|---|---|
| `--payload PATH` | 리포트 폴더의 `payload.json`. `--demo` 와 상호 배타, 둘 중 하나 필수. |
| `--demo` | 합성 데모(`sectorflow.demo.ensure()` 가 지은 폴더)로. 처음 한 번 수십 초. |
| `--date YYYY-MM-DD` | 그날까지 자른 지도로(기본: 마지막 날). 주면 글이 "오늘" 로 시작하지 않는다. |
| `--long` | 텔레그램용 — 시장 4주체 줄과 지도 머리글의 큰 칸을 더한다. X 무게 경고를 끈다. |
| `--url URL` | 글 끝에 붙일 링크(기본 없음). 모듈은 주소를 적지 않는다(설치본 목적지 검사). |

상수·클래스·함수

| 이름 | 뜻 |
|---|---|
| `PERMALINK_DAYS` | 공개 랜딩이 날짜 영구 링크를 짓는 날 수(합성 데모의 마지막 5일). |
| `MAP_KEYS` | 지도가 쓰는 페이로드 키 — `upto` 가 이것만 남긴다. |
| `TAIL` | 맺음 문장(주체별 순매매 합계이고 쌍별 거래가 아님 · 동시기 관측, 예측·투자 조언 아님). |
| `X_LIMIT` | X 무게 상한 280. |
| `CaptionError(ValueError)` | 글을 만들지 않았다는 예외, 메시지가 이유. |
| `upto(P: dict, day: str) -> dict` | `day` 로 끝나게 날짜축을 자르고 `MAP_KEYS` 만 남긴 페이로드. `day` 가 없으면 `CaptionError`. |
| `day_facts(P: dict, market=flowmap.ALL_MARKETS) -> dict` | 마지막 날 한 시장의 사실 — `date`·`market`·`demo`·`net`(주체별 시장 합), `gave`·`took`(주체·라벨·합계·맨 위 섹터·그 값 또는 None). |
| `x_weight(text: str) -> int` | X 글자 무게 근사(링크 23, 코드포인트 ≥ U+1100 은 2, 나머지 1). |
| `caption(P, *, url=None, long=False, today=True) -> str` | 게시용 글. 둘 다 없으면·피할 말이 들면 `CaptionError`. |
| `main(argv=None) -> int` | CLI. 0 성공, 1 `CaptionError`. |

내부: `_slice(o, n, k)`(길이 `n` 인 목록을 앞 `k` 개로, dict 는 재귀), `_big(v)`(`fmt_big` 의 `-` 를 `−` 로).

## 데이터 흐름

```
main(argv)
  --demo    -> demo.ensure()/payload.json
  --payload -> 그 경로
  P = json.loads(파일)                          (UTF-8)
  --date 면 P = upto(P, date)
       dates 에서 date 의 위치 k, MAP_KEYS 만 남김,
       flows·detail 안의 길이 n(=len(dates)) 목록을 [:k] 로
  text = caption(P, url, long, today = not --date)
       f = day_facts(P)
            sums = flowmap.window_sums(P, 시장 목록, N-1, N-1)     하루치 섹터 x 주체 (억원, None 은 0)
            net  = 주체별 시장 합 ((미분류) 포함 — 지도 머리글과 같다)
            sums 에서 (미분류) 제외 (섹터를 고를 때만)
            pick gave = net < -EPS 인 주체, took = net > EPS 인 주체
            gave/took 각각: summary.dominant(pick) -> 주체 a
                            top = 그 주체 값이 그 방향으로 가장 큰 섹터(같으면 이름 큰 쪽)
                            그 값이 EPS 를 넘을 때만 sector, 아니면 None
       머리: [합성 데모] MM/DD 섹터 수급 지도
       본문: "오늘 " + "<주체>는 <섹터>를 가장 많이 넘겼고(<값>), <주체>는 <섹터>를 가장 많이 받았습니다(<값>)."
             섹터가 없으면 "<주체>가 가장 크게 순매도/순매수했습니다(<합계>)"
       --long: 시장 전체 순매매(ACT4 만) + flowmap.map_headline(P, 전체, 1) 의 facts 줄
       TAIL, url
       wording.map_hits(text) 에 걸리면 CaptionError
  실데이터면 stderr 경고, X 무게 > 280 이고 --long 이 아니면 stderr 경고
  stdout 에 text, 종료 0
```

- 읽는 페이로드 키: `dates`, `sectors`, `markets`, `flows[시장][섹터][주체]`(억원, 순매매 수량 × 종가 근사), `capability`(BYO 주체 범위), `demo`, 그리고 `--long` 의 `map_headline` 이 쓰는 키들.
- 쓰는 것: 표준 출력(글), 표준 오류(경고·오류). 파일·네트워크 없음.

## 호출 관계

부르는 쪽(직접 연 파일로 확인)

- 콘솔 진입점 `sector-flow-caption`(`pyproject.toml`).
- `scripts/day_cards.py` — `from sectorflow import caption`, 데모의 마지막 `PERMALINK_DAYS` 거래일마다 `caption.upto` 로 자른 페이로드로 카드를 찍는다.
- 모듈 독스트링에 따르면 `site/build.py`(공개 랜딩 빌드)가 `PERMALINK_DAYS`·`upto` 로 날짜 영구 링크를 짓는다.
- `tests/test_caption.py`.

부르는 것

- `sectorflow.flowmap` — `ALL_MARKETS`, `window_sums`, `market_list`, `present_actors`, `EPS`, `ACTOR_LABEL`, `map_headline`.
- `sectorflow.summary` — `dominant`, `fmt_big`, `UNCLASSIFIED`, `ACT4`.
- `sectorflow.basis.DEMO_MARK`, `sectorflow.josa.josa`, `sectorflow.wording.map_hits`.
- `sectorflow.demo.ensure`(`--demo` 일 때만 늦게 import).

## 불변식·단위·경계

- 금액은 억원이고 표시는 `summary.fmt_big`(조 전환, `basis.rhu` 반올림)에 음수 부호만 `−`(U+2212)로 바꾼 꼴이다.
- 시장 합(`net`)에는 `(미분류)` 를 넣고, 맨 위 섹터를 고를 때만 뺀다 — 지도 머리글과 같은 숫자를 내기 위해서다(`tests/test_caption.py` 가 고정).
- '가장 큰 주체' 는 4주체(`ACT4`) 중에서만 고른다. BYO 페이로드에서 없는 주체는 `present_actors` 로 빠진다.
- 부호 판정 문턱은 `flowmap.EPS`(1e-9). 합의 부동소수 찌꺼기를 순매수·순매도로 읽지 않는다.
- 날짜는 `YYYY-MM-DD` 문자열을 전제로 `[5:7]`·`[8:10]` 을 잘라 머리를 만든다.
- `upto` 는 `MAP_KEYS` 밖의 키(`today`·`change` 등 그날 배치가 계산한 값)를 버린다. 잘라서 다시 만들 수 없는 값이 다른 날 글에 섞이지 않게 하는 장치다.
- 두 주체를 잇는 문장을 만들지 않는다 — 넘긴 쪽과 받은 쪽을 따로 적는다.

## 오류 처리와 종료 코드

- `CaptionError`: `upto` 에 없는 날짜, 그날 순매수·순매도가 모두 없음, 피할 말 포함. `main` 이 잡아 `[caption] …` 을 표준 오류에 쓰고 1 을 돌려준다.
- `day_facts` 의 날짜 없음도 `CaptionError` 다.
- 그 밖의 예외는 잡지 않는다 — 파일 없음(`FileNotFoundError`), JSON 깨짐(`json.JSONDecodeError`), 필수 키 결측(`KeyError`), 아래 리뷰 2의 `ValueError` 는 트레이스백과 함께 종료 1 이 된다.
- 실데이터 경고와 X 무게 경고는 종료 코드에 영향을 주지 않는다.

## 심층 리뷰

1. [Low] `x_weight` — 글을 공백(`" "`)으로만 나눠 링크를 찾는다. `caption` 은 줄을 `"\n"` 으로 잇고 `url` 을 **마지막 줄**에 따로 둔다. 그래서 마지막 토큰은 `"…아님\nhttps://…"` 꼴이 되어 `startswith("http")` 가 거짓이고, 링크가 23 이 아니라 주소 길이만큼(한 글자 1) 세어진다. 실패 장면: 공개 랜딩 영구 링크처럼 40~60자 주소를 `--url` 로 주면 무게가 수십 부풀어 X 상한 경고가 거짓으로 뜬다(또는 실제로 넘는 글의 경고 여유를 잘못 판단한다). `tests/test_caption.py::test_x_weight_counts_hangul_double_and_links_flat` 는 공백으로 이은 입력만 시험해 이 경로를 놓친다. 제안: `text.split()`(모든 공백·줄바꿈으로 나눔)을 쓰고 줄바꿈 자체는 1로 따로 세거나, `re.split(r"(\s+)", text)` 로 구분자를 보존해 센다. 줄바꿈을 낀 링크 입력으로 테스트를 더한다.

2. [Low] `day_facts` — `(미분류)` 를 뺀 `sums` 가 비면 `max(sums, …)` 가 `ValueError` 를 낸다. 페이로드에 섹터가 `(미분류)` 하나뿐이거나 그 시장에 섹터 행이 없을 때다(BYO 사용자 표가 비었거나 지도 전용 수집이 일부만 된 경우). `CaptionError` 가 아니어서 `main` 이 잡지 못하고 트레이스백이 난다. 제안: `if not sums: out[side] = {…, "sector": None, "sector_v": 0.0}` 로 '섹터 없이 주체만' 문장 분기로 보낸다(이미 있는 분기다).

3. [Low] `x_weight` — 무게 규칙이 근사라는 점은 독스트링에 있다. 다만 실제 X 규칙은 U+2000 대의 일부 구두점(`—` 등)을 1로 세는데 이 함수는 코드포인트 ≥ U+1100 을 모두 2로 센다. 이 모듈이 쓰는 `−`(U+2212)는 X 에서도 2라 맞지만, `TAIL` 의 `·`(U+00B7)는 1, 다른 문장에 `—`·`→` 가 들어가면 과대 계산된다. 과대 쪽 오차라 '경고가 더 일찍 뜬다' 는 안전한 방향이다. 정밀도가 필요해지면 X 의 공개 가중치 범위표를 옮긴다.

4. [Low] `_slice` — '길이가 `len(dates)` 인 목록은 날짜축이다' 라는 길이 휴리스틱으로 `flows`·`detail` 안을 자른다. 날짜축이 아닌 목록이 우연히 같은 길이면 함께 잘린다. 지금 `flows`·`detail` 의 잎은 모두 날짜축이라 닿지 않지만, `detail` 에 라벨 목록 같은 값이 들어오면 조용히 망가진다. 제안: 잘라야 할 경로(`flows[시장][섹터][주체]`, `detail[시장][섹터][세부]`)를 명시적으로 순회한다.

5. [Low] `main` — `--payload` 파일 읽기·파싱 실패가 트레이스백으로 끝난다. 다른 CLI(`ledger_view.load`)는 같은 실패를 한 줄 안내로 바꾸는데 여기는 그렇지 않다. 제안: `FileNotFoundError`·`json.JSONDecodeError`·`KeyError` 를 잡아 `[caption] …` 한 줄과 종료 1 로 맞춘다.

6. [Info] `day_facts` — 같은 값의 섹터가 둘이면 `max` 의 키 `(값, 이름)` 때문에 이름이 사전순으로 **큰** 쪽을 고른다. 결정적이라 재현성은 있지만, `summary.sector_rank`(같으면 이름 작은 쪽, 오름차순)와 반대 규칙이다. 동률은 드물고 지도 쪽 규칙(`flowmap` 의 안정 정렬 = 입력 순서)과도 다르다. 세 곳의 동률 규칙을 하나로 맞추면 '글과 지도가 다른 섹터를 맨 위로 적는' 경우가 없어진다.

7. [Info] `upto` — `n_by_sector`·`sector_source` 는 자르지 않고 그대로 남긴다. 둘 다 페이로드 전 구간의 값이라 지난 날 지도에서 얇은 섹터 판정·출처 표지가 '그날 기준' 이 아니라 '마지막 날까지의 전 구간 기준' 이 된다. 합성 데모로만 쓰는 공개 경로에서는 영향이 작다.

8. [Info] 원칙 — 두 주체를 잇지 않는 문장 구조, 피할 말 검사 뒤 실패로 닫는 설계, 모듈에 주소를 적지 않고 `--url` 로 받는 설계(설치본 목적지 검사), 실데이터 경고는 저장소의 공개 표면 규칙과 맞다.

보안: 입력은 로컬 JSON 과 CLI 인자다. `--url` 값은 검증 없이 글에 붙지만 표준 출력에만 쓰이므로 실행 경로가 없다. 동시성: 해당 없음. 성능: 하루치 합계 한 번이라 가볍다(`--demo` 의 첫 데모 짓기만 수십 초).

## 테스트 커버리지

- `tests/test_caption.py` — 넘긴 쪽·받은 쪽 문장과 `(미분류)` 처리, 숫자가 `flowmap.window_sums` 와 같은지, `--long` 시장 줄·머리글 사실, `upto` 의 날짜축 자르기·`today` 제거·없는 날짜 오류, 아무 움직임 없을 때 거절, 피할 말 거절, CLI 의 실데이터 경고·데모 표지·`--date`·`--url`, `x_weight` 의 한글 2·링크 23.

빈틈

- 줄바꿈 뒤 링크의 무게(리뷰 1).
- `(미분류)` 만 있는 페이로드(리뷰 2).
- 파일 없음·JSON 깨짐의 CLI 메시지(리뷰 5).
- 동률 섹터 선택 규칙(리뷰 6).

## 개선 제안

1. `x_weight` 를 모든 공백 문자로 나누게 고치고 줄바꿈 링크 테스트·변이를 단다(리뷰 1).
2. 섹터 후보가 없을 때를 '주체만' 문장으로 보낸다(리뷰 2).
3. CLI 입력 오류를 한 줄 안내로 바꾼다(리뷰 5).
4. `_slice` 를 명시 경로 순회로 바꾼다(리뷰 4).
5. 동률 규칙을 `summary`·`flowmap` 과 맞춘다(리뷰 6).
