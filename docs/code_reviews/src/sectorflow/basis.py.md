# src/sectorflow/basis.py

화면·웹·다이제스트가 **같은 글자**를 내도록 표지 문구와 값 표시 규칙을 한 곳에 모은 모듈이다. 세 무리로 나뉜다. (1) 자료 범위 표지 — 수급·일봉이 키움 TR 을 접미사 없는 코드로 불러 KRX 체결만 담는다는 사실(근거 `docs/formulas.md` §1.0)과 BYO 통합 수급용 표지, 합성 데모 표지. (2) 값 표시 규칙 — 웹 JS `RHU` 와 같은 IEEE 연산의 반올림(`rhu`), 1년 %ile 의 보이는 정수와 극단 판정(`pct_int`·`pct_side`, 문턱 `PCT_HI`·`PCT_LO`), 수익률 라벨과 값의 지위 라벨. (3) BYO 증권사·섹터 출처 표지. TUI 두 앱, `scripts/digest.py`, `src/sectorflow/summary.py`, `src/sectorflow/flowmap.py`, 웹 페이지 생성기가 이 모듈을 import 한다. 표준 라이브러리(`math`)만 쓴다.

## 공개 인터페이스

문구 상수

| 이름 | 뜻 |
|---|---|
| `DATA_BASIS` | 자료 범위 한 줄(KRX 단독, NXT 제외). TUI 도움말·웹 notes. |
| `DATA_BASIS_SHORT` | 첫 화면·웹 '오늘' 패널 머리의 짧은 꼴. |
| `DATA_BASIS_INTEGRATED`, `DATA_BASIS_INTEGRATED_SHORT` | KRX+NXT 통합 수급(토스증권 어댑터)으로 지은 BYO 지도의 표지. |
| `BASIS_SLOT`, `BASIS_SHORT_SLOT` | 웹 템플릿 자리표시 `__BASIS__`·`__BASIS_SHORT__`. |
| `BASIS_HELP` | TUI 도움말 끝 '자료 범위' 절 `(이름, 설명)` 목록(`sw-flow`·`sw-ledger` 공통). |
| `DEMO_MARK`, `DEMO_NOTICE` | 합성 데모 표지(제목 줄 짧은 꼴·웹 띠 긴 꼴). |
| `RET_LABEL`, `RET_LABEL_SHORT` | 마감 값 수익률 라벨(전일 20:00 → 당일 20:00 통합 종가). |
| `RET_LABEL_PROV`, `RET_LABEL_PROV_SHORT` | 잠정 값 라벨(당일 수집 시각까지). |
| `NOT_TESTED_NOTE` | 1일 값·1년 %ile·연속 일수는 앞날 검정을 하지 않았다는 면책. |
| `FLOWS_ONLY_NOTICE` | 수급만 페이로드에서 수치표·TUI 가 끝내며 적는 말. |
| `BROKER_LABEL` | 어댑터 이름 → 화면 이름. |
| `CSV_SECTOR_SOURCE` | 사용자 섹터 표 출처 머리 `"csv:"`(`sectorflow.collect.write.CSV_SOURCE` 와 같은 값의 사본). |
| `PCT_HI`, `PCT_LO` | 1년 %ile 극단 문턱 95·5(포함). |

함수

| 시그니처 | 뜻 |
|---|---|
| `rhu(v: float, nd: int = 0) -> float` | 반올림 — 0.5 는 0 에서 먼 쪽. `floor(|v|·10ⁿ + 0.5 + 1e-9) / 10ⁿ` 에 부호. |
| `pct_int(p: float) -> int` | 1년 %ile 의 보이는 정수 = `int(rhu(p))`. |
| `pct_side(p) -> "hi" / "lo" / None` | 보이는 정수 ≥ `PCT_HI` 면 `hi`, ≤ `PCT_LO` 면 `lo`. `None` 은 `None`. |
| `ret_label(d: dict, short=False) -> str` | `final` 또는 `finalize_unverified` 면 마감 라벨, 아니면 잠정 라벨. |
| `status_label(d: dict) -> str` | 마감·확정 / 마감·확정기록없음 / 마감·잠정 / 장중·미확정, `rebuilt` 면 `·재구성`. |
| `truth_gap_label(kt) -> str` | 시장값 대조 칩 글자 — `source == "krx"` 면 KRX 공표치, 아니면 네이버 시장값. |
| `sector_source_label(counts) -> str or None` | BYO `sector_source`(출처 → 종목 수)를 지도 머리 한 줄로. 출처가 둘 이상이면 종목 수와 '(분류 체계 섞임)'. |

내부: `_sector_source_name(src)`. CLI 는 없다.

## 데이터 흐름

이 모듈은 입력을 읽지 않는다. 부르는 쪽이 넘긴 값만 변환한다.

- `ret_label`·`status_label` 이 보는 페이로드 키: `final`(다음날 아침 확정치로 다시 만든 리포트), `finalize_unverified`(daily_finalize 창 밖이라 확정 기록 없이 재구성), `finalized`(수집 창이 지났는가 — 시계만 본다), `rebuilt`(지난 기준일 재구성).
- `truth_gap_label` 이 보는 키: `today.krx_truth.source`(`naver`·`krx`, `scripts/krx_truth.py` 가 싣는다).
- `sector_source_label` 이 보는 값: BYO 수급만 페이로드의 `sector_source`(출처 문자열 → 종목 수 int).

```
값 v (억원 또는 %ile)
  -> rhu(v, nd)    : m = 10^nd, q = floor(|v|*m + 0.5 + 1e-9) / m, 부호 복원
  -> pct_int(p)    : int(rhu(p))
  -> pct_side(p)   : pct_int >= 95 -> hi, <= 5 -> lo, 그 밖 None
페이로드 d
  -> ret_label     : (final or finalize_unverified) ? 마감 라벨 : 잠정 라벨
  -> status_label  : final > finalize_unverified > finalized > 장중 순으로 하나 + 재구성 꼬리
counts
  -> sector_source_label : 종목 수 내림차순·이름순 정렬, 하나면 출처 이름만,
                           둘 이상이면 "이름 N종목 · …" + "(분류 체계 섞임)"
```

출력은 문자열·수뿐이다. 파일·표준 출력·종료 코드 없음.

## 호출 관계

부르는 쪽(직접 연 파일로 확인)

- `src/sectorflow/tui/flow_view.py` — `BASIS_HELP`, `DATA_BASIS_SHORT`, `DEMO_MARK`, `NOT_TESTED_NOTE`, `PCT_HI`, `PCT_LO`, `RET_LABEL*`, `pct_int`, `ret_label`, `rhu`, `status_label`, `truth_gap_label`.
- `src/sectorflow/tui/ledger_view.py` — `BASIS_HELP`, `FLOWS_ONLY_NOTICE`.
- `src/sectorflow/summary.py` — `PCT_HI`, `PCT_LO`, `pct_int`, `pct_side`, `rhu`.
- `src/sectorflow/flowmap.py` — `DATA_BASIS_INTEGRATED_SHORT`, `DATA_BASIS_SHORT`, `sector_source_label`.
- `src/sectorflow/caption.py` — `DEMO_MARK`.
- `scripts/digest.py` — `DATA_BASIS_SHORT`, `NOT_TESTED_NOTE`, `ret_label`, `rhu`, `status_label`, `truth_gap_label`, `PCT_HI`, `PCT_LO`, `pct_int`.
- 모듈 주석에 따르면 `scripts/sector_flow.py`·`scripts/sector_numbers.py` 가 `BASIS_SLOT`·`BASIS_SHORT_SLOT` 을 갈아 끼우고, 웹 JS 가 `RHU`·`PCT_HI`·`PCT_LO`·`extSide` 사본을 들며, 검증기 W·T·X 층이 그 사본과 이 모듈의 결과를 맞춘다.
- 테스트: `tests/test_data_basis.py`(`BASIS_SLOT`·`DATA_BASIS` 가 TUI 도움말 둘과 웹 템플릿 둘에 같은 글로 실리는가), `tests/test_caption.py`(`DEMO_MARK`).

부르는 것: 표준 라이브러리 `math` 뿐이다. 수집기 모듈을 import 하지 않으려고 `CSV_SECTOR_SOURCE` 를 사본으로 둔다.

## 불변식·단위·경계

- `rhu` 는 웹 JS `RHU` 와 **같은 식**이어야 한다. 이것이 TUI 와 웹의 같은 칸이 같은 숫자를 내는 근거다. `1e-9` 는 `1.005 × 100 = 100.4999…` 같은 이진 잔차를 올림 쪽으로 되돌리는 보정이다.
- 극단 판정은 **보이는 정수**로 한다. 입력은 페이로드에 실린 소수 1자리 값이어야 하고, 날값을 넘기려면 먼저 `round(p, 1)` 을 해야 한다(독스트링). 경계 94.5 는 `rhu` 로 95 가 되어 `hi` 다.
- 지위 라벨의 우선순위는 `final` > `finalize_unverified` > `finalized` > 장중이고, `finalized` 는 값의 확정이 아니라 수집 창이 지났다는 뜻이다(독스트링). 수익률 라벨은 확정 또는 확정 기록 없는 재구성일 때만 '~20:00 마감' 을 쓴다.
- 데이터 범위 표지의 사실(KRX 단독, 2026-09-14 이후 종가·거래량에 애프터마켓 포함)은 저장소 `CLAUDE.md` 데이터 함정 절과 같다.
- `sector_source_label` 은 빈 dict·`None` 이면 `None`(배치 페이로드에는 출처 기록이 없다).

## 오류 처리와 종료 코드

- 예외를 잡지 않는다. `rhu(nan)` 은 `math.floor` 에서 `ValueError`, `rhu(inf)` 는 `OverflowError` 다(리뷰 1). `pct_side(None)` 은 `None` 을 돌려주지만 `pct_side(nan)` 은 예외다.
- `sector_source_label` 은 종목 수가 정수가 아니면 `:,` 서식에서 `ValueError` 가 날 수 있다(float 는 통과).
- 종료 코드 없음.

## 심층 리뷰

1. [Low] `rhu`·`pct_int`·`pct_side` — `nan`·`inf` 를 받으면 예외다. 페이로드는 결측을 `None` 으로 싣는 규칙이라 정상 경로에서는 닿지 않지만, 파이썬 `json` 은 기본으로 `NaN`·`Infinity` 를 읽고 쓴다. 생산자 쪽 한 곳이 `float("nan")` 을 실으면 TUI 첫 화면·다이제스트·요약이 한꺼번에 트레이스백으로 죽는다(한 곳에 모은 규칙이라 실패도 한 번에 퍼진다). 제안: `rhu` 가 유한하지 않은 값을 그대로 돌려주게 하고(`if not math.isfinite(v): return v`), `pct_side` 는 유한하지 않으면 `None` 을 돌려준다. 생산자 쪽에서는 `json.dumps(..., allow_nan=False)` 로 막는 것이 근본 처방이다.

2. [Low] `rhu` — 보정값 `1e-9` 가 절대값이라 |v|·10ⁿ 이 커지면 효과가 없다. 배정밀도에서 1e7 근처 수의 간격은 이미 1e-9 보다 크므로, 억 단위로 수천만(조 단위 누적을 억으로 적는 값)·소수 자릿수 2 를 겹치면 `x.xx5` 경계의 이진 잔차를 되돌리지 못한다. 반대로 아주 작은 값에서는 0.4999999995 같은 값을 올림한다(실제 값에서는 닿기 어렵다). 웹 JS 가 같은 식이라 TUI 와 웹이 갈라지지는 않는다 — 두 쪽이 같이 '틀린' 쪽으로 간다. 제안: 지금처럼 두 언어 동일성을 우선하는 결정은 유지하되, 독스트링에 유효 범위(대략 |v|·10ⁿ < 1e6)를 적어 둔다.

3. [Low] `rhu` — 음수가 0 으로 반올림되면 `-0.0` 을 돌려준다(`q` 가 0.0 이고 `v < 0` 이라 `-q`). `f"{-0.0:.0f}"` 는 `-0` 이다. 이 모듈을 쓰는 `fmt_amt` 들은 부호를 따로 붙이므로 영향이 없지만, `rhu` 결과를 바로 서식에 넣는 새 호출부는 `-0` 을 찍는다. 제안: `return q if v >= 0 or q == 0 else -q` 처럼 0 을 양수로 정규화하거나, 이 동작을 독스트링에 적는다(웹 JS 와 같게 맞춰야 한다).

4. [Low] `CSV_SECTOR_SOURCE` — 수집기의 `CSV_SOURCE` 와 같은 값을 손으로 복사한 사본이다. 한쪽만 바뀌면 `_sector_source_name` 이 사용자 표를 "출처 미기록" 이나 원 문자열로 적는다. import 를 피하려는 이유(이 모듈은 수집기에 기대지 않는다)는 타당하다. 제안: 두 상수가 같다는 한 줄 테스트를 둔다(테스트는 둘 다 import 해도 된다).

5. [Info] `BROKER_LABEL` — 키가 `sectorflow.collect.brokers.BROKERS` 와 맞아야 한다. 새 어댑터를 등록하고 여기를 잊으면 `_sector_source_name` 은 원 어댑터 이름(`foo`)을 그대로 적고 `업종` 꼬리도 붙이지 않는다. 4번과 같은 대조 테스트로 닫힌다.

6. [Info] `status_label` — `final` 과 `finalize_unverified` 가 둘 다 참이면 `final` 이 이긴다. 그런 조합이 생산자에서 나오지 않는다면 문제가 없고, 나온다면 '확정' 이 맞다. 우선순위가 의도대로다.

7. [Info] 구조 — 문구와 계산 규칙이 한 파일에 같이 있다. 문구는 자주, 반올림 규칙은 드물게 바뀌므로 변경 이력이 섞인다. 지금 크기(160줄)에서는 문제가 없다.

보안·동시성: 순수 상수·함수라 해당 없음.

## 테스트 커버리지

- `tests/test_data_basis.py` — `DATA_BASIS` 가 `sw-flow`·`sw-ledger` 도움말에 폭 80 에서 잘리지 않고 실리는지, 웹 템플릿 두 장이 `BASIS_SLOT` 을 갖고 글을 직접 적지 않는지.
- `rhu`·`pct_side`·`ret_label`·`status_label` 은 `scripts/digest.py`·`src/sectorflow/summary.py`·TUI 를 거쳐 `tests/test_digest.py` 등에서 간접으로 돈다. 이 모듈 이름을 딴 직접 단위 테스트 파일은 없었다.
- 웹 JS `RHU` 와의 동일성은 검증기(W·T·X 층)가 그날 리포트로 본다.

빈틈

- `rhu` 경계값(±0.5, 1.005×100, −26.415 등 독스트링이 든 사례)과 `pct_side` 경계(94.5·94.4·5.5·5.4)를 고정하는 직접 테스트가 없다. 이 둘은 여러 산출물이 공유하는 규칙이라 변이 하나가 많은 화면을 한꺼번에 바꾼다.
- 유한하지 않은 입력(리뷰 1).
- `CSV_SECTOR_SOURCE`·`BROKER_LABEL` 과 수집기 정본의 대조(리뷰 4·5).

## 개선 제안

1. `rhu`·`pct_side` 경계값 단위 테스트를 만들고 `tests/mutations.toml` 에 변이(예: `+ 0.5` → `+ 0.49`, `>=` → `>`)를 단다.
2. 유한하지 않은 값 처리 규칙을 정하고(그대로 통과 또는 `None`) 생산자에서 `allow_nan=False` 로 막는다(리뷰 1).
3. 사본 상수의 대조 테스트를 둔다(리뷰 4·5).
4. `rhu` 의 유효 범위와 `-0.0` 동작을 독스트링에 적는다(리뷰 2·3).
