# scripts/krx_calendar.py

역할 — KRX **평일 휴장일**의 정본 표다. "수급이 없다" 만으로는 휴장과 수집 실패를 가를 수 없어서, 신선도 점검(`scripts/freshness_check.py`)이 평일에 수급이 비었을 때 이 표로 휴장(0)과 수집 실패(1)를 가르고, 운영 원장(`scripts/ops_ledger.py`)의 SLO 분모(거래일 수)도 여기서 나온다. 표준 라이브러리만 쓰는 순수 데이터·함수 모듈이며 DB·네트워크를 타지 않는다. 2026 년은 KRX 안내와 같고 11-06 까지는 DB 실측(수급·일봉이 둘 다 빈 평일)으로 대조했다. 2027 년은 공휴일 규정과 월력요항에서 유도한 **잠정** 표이며 KRX 공지가 나오면 대조해 `PROVISIONAL` 에서 뺀다.

## 공개 인터페이스

### 상수

- `HOLIDAYS: dict[int, dict[str, str]]` — 해 → {`YYYY-MM-DD`: 이름}. 평일 휴장만 적는다(주말과 겹친 공휴일은 적지 않는다). 지금 2026·2027 두 해.
- `PROVISIONAL = frozenset({2027})` — KRX 공지와 아직 대조하지 못한 해.

### 함수

- `_d(day: str | date) -> date` — 문자열이면 `date.fromisoformat`, `date` 면 그대로.
- `covers(day) -> bool` — 그 해가 표에 있는가.
- `holiday_name(day) -> str | None` — 평일 휴장 이름. 거래일·주말·표 밖은 `None`.
- `is_trading_day(day) -> bool | None` — 주말이면 늘 `False`, 표 밖 평일은 `None`(모른다), 표 안이면 휴장 아님 여부.
- `prev_trading_day(day) -> str | None` — 그날 **앞의** 마지막 거래일. 표 밖으로 나가면 `None`(최대 31일 거슬러 간다).
- `trading_days(start, end) -> (거래일 목록, 표 밖이라 모르는 평일 목록)` — 양 끝 포함.

CLI 는 없다.

## 데이터 흐름

```
입력: 날짜(문자열 YYYY-MM-DD 또는 date)
  |
  v
_d -> date
  |
  +-- weekday >= 5 ------------------------------> False (주말)
  +-- year not in HOLIDAYS ----------------------> None  (모른다)
  +-- isoformat() in HOLIDAYS[year] -------------> False (휴장, 이름은 holiday_name)
  +-- 그 밖 -------------------------------------> True  (거래일)

prev_trading_day: 하루씩 거슬러 is_trading_day 가 True 면 그 날, None 이면 None, 31번 넘으면 None
trading_days:     start..end 하루씩, True -> days, None -> unknown
```

- 읽는 것: 모듈 안의 표뿐. 파일·환경·DB 없음.
- 쓰는 것: 없음(반환값만).

## 호출 관계

부르는 쪽

- `scripts/freshness_check.py` — `sys.path` 에 `scripts/` 를 넣고 `import krx_calendar`. 평일에 오늘 수급이 비었을 때 휴장인지, 표가 그 해를 다루는지(`covers`), 표가 휴장이라는데 수급이 들어왔는지를 본다(머리말 기준).
- `scripts/ops_ledger.py` — 머리말에 따르면 SLO 분모(거래일)를 여기서 얻는다.
- `tests/test_krx_calendar.py` — importlib 로 읽어 표와 함수를 시험한다. `tests/test_daily_report_flow.py` 는 임시 레포에 이 파일을 복사한다(신선도 점검 경로가 쓴다).
- `scripts/rebuild_history.py` 는 이 표를 쓰지 않고 주말만 건너뛴다(평일 휴장은 `daily_report.sh` 가 DB 로 가려 3 을 돌려준다).

부르는 것

- 표준 라이브러리 `datetime` 만.

## 불변식·단위·경계

- 표의 모든 항목은 그 해의 **평일**이고 오름차순이다(시험이 못박는다). 주말 항목을 넣으면 분모가 안 바뀌어 틀린 줄이 조용히 남기 때문이다.
- 표 밖의 해는 **모른다**(`None`)로 답한다 — 휴장이라고도 거래일이라고도 하지 않는다. 그래서 소비자는 경고(75)로 떨어진다.
- 주말은 표와 무관하게 언제나 거래일이 아니다.
- `prev_trading_day` 는 표의 첫날 근처에서 `None` 을 낼 수 있다(예: 2026 년 첫 거래일의 전 거래일은 2025 년이라 모른다).
- 날짜 키는 ISO 문자열이다. 시간대 개념은 없다 — 호출자가 KST 날짜를 넘긴다는 전제다.

## 오류 처리와 종료 코드

- 잘못된 날짜 문자열은 `date.fromisoformat` 의 `ValueError` 가 그대로 올라간다.
- 종료코드를 내지 않는다(라이브러리). 표가 틀렸을 때 조용하지 않게 하는 장치는 소비자 쪽에 있다: 표에 없는 임시 휴장은 수급 0 으로 오류(1), 표에 있는데 수급이 들어오면 경고(75), 표 밖의 해는 경고(75).

## 심층 리뷰

1. **[Medium] `HOLIDAYS`·`PROVISIONAL` — 잠정 해의 대조 시점이 지금이고, 그다음 해는 아직 비어 있다.** 머리말과 저장소 지침은 "매년 12월 KRX 공지로 다음 해를 대조한다(2027 은 잠정)" 고 적는다. 이 리뷰 시점이 2026년 12월이라 대조 기한이다. 잠정 표가 틀리면 소비자는 시끄럽게 실패한다 — 실제 휴장인데 표에 없으면 그날 수급 0 이 수집 실패(1)로 울리고, 표에 휴장으로 적었는데 장이 열리면 경고(75)다. 또 2028 년은 표에 없어 2028-01-03(첫 평일)부터 매일 "달력 밖" 경고가 나고 SLO 분모가 비게 된다. 데이터 결함이 아니라 운영 기한이지만, 코드 안에 기한을 알리는 장치가 없다. 제안: 오늘이 12월이고 다음 해가 `PROVISIONAL` 이거나 표에 없으면 신선도 점검이 한 줄 경고를 내게 하고(시험은 시각을 주입해 결정적으로), 대조를 마치면 `PROVISIONAL` 에서 빼는 커밋에 출처(공지 날짜)를 적는다.

2. **[Low] `_d` — `datetime` 을 넘기면 휴장을 거래일로 판정한다.** `datetime` 은 `date` 의 하위 클래스라 `_d` 가 그대로 돌려주고, `holiday_name` 의 `d.isoformat()` 이 `2026-10-09T00:00:00` 처럼 시각을 붙여 표의 키와 맞지 않는다. 그래서 휴장일이 `None`(휴장 아님)이 되고 `is_trading_day` 가 `True` 를 낸다. 주말 판정·`covers` 는 맞으므로 평일 휴장만 틀린다. 실패 장면: 신선도 점검이나 원장이 KST `datetime.now()` 를 날짜로 바꾸지 않고 넘기면, 휴장일 저녁에 "거래일인데 수급이 없다" 오류(1)가 난다. 지금 호출자가 `date` 를 넘기는지는 이 리뷰에서 전부 확인하지 못했다. 제안: `_d` 에서 `datetime` 이면 `.date()` 로 내리거나, 표 조회를 `d.strftime("%Y-%m-%d")` 로 한다. 시험 한 줄(`datetime` 입력)을 붙인다.

3. **[Low] `prev_trading_day` — 31일 상한이 "표 밖" 과 같은 `None` 을 낸다.** 31일 연속 휴장은 현실에 없으므로 동작상 문제는 없다. 다만 표가 잘못 편집돼 한 달이 통째로 휴장이 되면 원인이 "달력 밖" 처럼 보인다. 제안: 상한에 닿으면 `ValueError` 로 표 오류를 드러낸다.

4. **[Info] 임시 휴장** — 선거일·임시 공휴일처럼 연중에 정해지는 휴장은 손으로 넣어야 한다. 넣지 않으면 그날 수집 실패 오류(1)로 드러나므로 조용히 틀리지는 않는다. 런북(`docs/runbook.md`)에 "임시 휴장 공지 → 표에 한 줄" 절차가 있는지 함께 보는 것이 좋다.

5. **[Info] 깨끗한 면** — 순수 함수·불변 데이터라 동시성·보안·성능 문제가 없다. "모른다(`None`)" 를 별도 값으로 둔 설계가 표 밖의 해를 휴장으로 넘기는 사고를 막는다. 2026 년 표는 DB 실측과 일치함을 시험이 못박는다.

## 테스트 커버리지

`tests/test_krx_calendar.py` 가 이 모듈 전체를 덮는다.

- `test_2026_matches_the_days_the_database_has_no_rows` — 11-06 까지의 2026 항목이 DB 실측 빈 평일 목록과 같다.
- `test_days_ahead_of_the_measurement_stay_on_the_calendar` — 실측 뒤 날짜(2026 연말·2027 전체)를 박아 두어 지우면 빨개진다. `PROVISIONAL == {2027}` 도 본다.
- `test_every_entry_is_a_weekday_of_its_year_in_order` — 해마다 평일·오름차순·그 해 날짜.
- `test_trading_day_answers` — 거래일·휴장·토요일·표 밖 평일(`None`)·표 밖 토요일(`False`)·이름.
- `test_previous_trading_day_steps_over_weekends_and_holidays` — 주말·휴장 건너뛰기, 표 경계에서 `None`.
- `test_trading_days_split_known_from_unknown` — 해를 넘는 구간에서 거래일과 모르는 평일을 가른다.

빈 곳

- `datetime` 입력(심층 리뷰 2)과 31일 상한(3)을 보는 시험이 없다.
- 다음 해 표가 없을 때의 경고(1)는 이 모듈 밖의 일이라 시험이 없다.

## 개선 제안

1. 2027 년을 KRX 공지와 대조해 `PROVISIONAL` 에서 빼고, 12월에 다음 해가 잠정·누락이면 점검이 경고하게 한다.
2. `_d` 가 `datetime` 을 날짜로 내리게 고치고 시험을 붙인다.
3. `prev_trading_day` 의 상한 도달을 예외로 바꿔 표 편집 오류를 드러낸다.
