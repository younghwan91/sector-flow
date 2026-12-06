# src/sectorflow/collect/busy.py

역할 — 같은 앱키를 쓰는 다른 프로그램(매매 봇·운영 수집기)이 도는 시간대, 곧 "운영 창" 을 읽고, 그 창 안에서는 증권사에 요청을 보내지 않게 하는 검사 함수(`guard`)를 만든다. 키움은 앱키 하나에 토큰 하나라 같은 키로 따로 로그인하면 앞 토큰이 무효가 된다(`8005`). 창은 코드에 박지 않고 **호스트별 TOML 파일** 로 받는다(BYO 사용자의 기본값은 빈 목록, 이 저장소 운영 호스트의 창은 `deploy/kiwoom_busy.simnode.toml`). 검사는 시작할 때 한 번이 아니라 요청(토큰 발급 포함) **직전마다** 한다 — `KiwoomRest` 와 `HttpSession` 의 `_spend` 가 `guard` 를 부른다. 창에 들어서면 `BusyWindow` 로 멈추고, `src/sectorflow/collect/run.py` 가 종료코드 75 로 끝낸다. 끝난 종목은 커밋돼 있어 `--resume`(또는 `daily` 재실행)이 이어 받는다.

## 공개 인터페이스

- `KST` — UTC+9.
- `DAYS = ("mon", …, "sun")` — 요일 이름(앞 세 글자만 본다).
- `SHARED_KEY_WARNING` — 창 설정이 없을 때 stderr 로 찍는 경고.
- `@dataclass(frozen=True) class Window(days: frozenset[int], start: int, end: int, why: str = "")` — 요일 집합(월=0), 시작 분(포함)·끝 분(미포함), 사유. `contains(now) -> bool`.
- `load(path) -> list[Window]` — TOML → 창 목록. `path` 가 비면 빈 목록. 요일이 비거나 `start >= end` 면 `ValueError`.
- `active(windows, now) -> Window | None` — 지금 걸린 첫 창.
- `make_guard(windows, now=lambda: datetime.now(KST)) -> Callable[[], None]` — 부를 때마다 지금이 창 안이면 `BusyWindow`(사유·시각·`--resume` 안내).
- 내부: `_minutes("HH:MM") -> int`(0~1440).

파일 모양

```
[[window]]
days = ["tue", "wed", "thu", "fri", "sat"]
start = "06:25"      KST, 포함
end = "07:45"        KST, 미포함
why = "운영 확정 배치"
```

## 데이터 흐름

```
CLI --busy-file 또는 환경변수 SECTORFLOW_BUSY_FILE
  -> run._client / run._broker : busy.load(path)
       tomllib 로 읽기 -> [[window]] 마다 days(앞 세 글자 -> 요일 번호), start/end(분) 검사 -> Window
     창이 없으면 run._client 가 SHARED_KEY_WARNING 을 stderr 로
  -> run._settings : guard = busy.make_guard(windows)
  -> KiwoomRest(guard=...) / HttpSession(guard=...)
       요청 직전 _spend -> guard() -> 지금(KST)이 창 안이면 BusyWindow
  -> run.cmd_* : BusyWindow 를 잡아 rollback, 원장 notes, 종료 75
```

입력은 TOML 파일과 현재 시각뿐이고, 출력은 예외(`BusyWindow`) 하나다. 네트워크·디스크 쓰기 없음.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `_client`(`load`·`SHARED_KEY_WARNING`), `_broker`(`load`), `_settings`(`make_guard`).
- `deploy/kiwoom_busy.simnode.toml` — 이 모듈이 읽는 설정 파일의 운영 예.
- 테스트: `tests/test_collect_busy.py`(`load`·`make_guard`·`active`·`run._client`), `tests/test_collect_backfill.py`(`BusyWindow` → `EXIT_BUSY`).

부르는 것: `kiwoom.BusyWindow`, 표준 `tomllib`(Python 3.11+)·`dataclasses`·`datetime`.

## 불변식·단위·경계

- 시각은 KST, 분 단위. `start` 포함·`end` 미포함. `end` 는 `24:00`(1440)까지 받는다.
- 창은 하루 안에서만 표현된다 — `start >= end` 는 거부하므로 자정을 넘는 창은 두 개로 나눠 적어야 한다.
- `Window.contains` 는 시간대가 없는(naive) 시각을 KST 로 본다. 기본 `now` 는 KST 를 단 시각이다.
- 검사 시점은 요청 직전이다. 긴 속도 제한 대기 **뒤** 에 검사하도록 호출자가 순서를 맞춘다(`KiwoomRest._throttle` → `_spend`).
- 기본값은 "창 없음 + 경고" 다. 창이 없다고 멈추지 않는다.

## 오류 처리와 종료 코드

- `BusyWindow` — 창 안. 요청을 보내지 않았다. `run.py` 가 종료 75 로 바꾼다.
- `ValueError` — 시각 모양 불량(`_minutes`), 빈 요일·`start >= end`(`load`), 모르는 요일 이름(`DAYS.index` 의 기본 메시지).
- `KeyError` — 창에 `days`·`start`·`end` 가 없을 때.
- `tomllib.TOMLDecodeError`·`OSError` — 파일 문법 오류·없는 파일. 모두 그대로 전파되어 트레이스백으로 끝난다.

## 심층 리뷰

1. [Low] `load` — 설정 오류의 메시지가 고르지 않다. 모르는 요일은 `tuple.index(x): x not in tuple` 같은 파이썬 기본 메시지, 빠진 키는 맨 `KeyError: 'start'`, TOML 문법 오류는 트레이스백이다. 시나리오: 사용자가 `days = ["Tues"]` 처럼 적으면(앞 세 글자 `tue` 로 통과) 괜찮지만 `["화"]` 로 적으면 원인을 짐작하기 어려운 오류로 멈춘다. 제안: 창마다 검사해 "몇 번째 창의 무엇이 틀렸다" 는 한 줄 `SystemExit` 로 바꾼다.

2. [Low] `Window`·`load` — 자정을 넘는 창(예: 23:30~00:30)을 한 항목으로 적을 수 없고, 적으면 `잘못된 창` 으로 거부된다. 거부는 안전한 쪽이지만 모듈 docstring 의 파일 모양 설명에 이 제약이 없다. 제안: docstring 에 "자정을 넘는 창은 둘로 나눈다" 를 적거나 `start > end` 를 두 구간으로 풀어 받는다.

3. [Info] 창은 상대 프로그램의 **예정** 시간표다. 상대가 늦게 끝나면(창 밖에서도 돌면) 토큰이 서로 밀려 `TokenConflict` 가 난다. 창에 여유를 두라는 안내는 `deploy/kiwoom_busy.simnode.toml` 의 실측 주석에 맡겨져 있다.

4. [Info] 요청 하나가 창 직전에 나가 창 안에서 끝나는 경우는 막지 않는다. 요청 하나는 수 초라 영향이 작다.

정확성: 요일·분 비교는 `weekday()` 와 분 정수로 단순하고 맞다. 기본 `now` 가 KST 를 달아 호스트 시간대와 무관하다. 보안 해당 없음. 설계 면에서 창을 코드에서 떼어 호스트 파일로 둔 것, 요청마다 검사하는 것은 문서화된 의도대로다.

## 테스트 커버리지

- `tests/test_collect_busy.py` — TOML 읽기, 창 판정(포함·미포함 경계), `make_guard` 가 `BusyWindow` 를 던짐, `run._client` 가 창 없을 때 경고를 찍음.
- `tests/test_collect_backfill.py` — 백필 도중 창에 들어서면 그 요청을 보내지 않고 75 로 끝나고 `--resume` 이 이어 받음.

빈 곳: 잘못된 설정의 오류 메시지(1번), 자정 경계(2번).

## 개선 제안

1. 설정 검사를 한 줄 메시지로 모은다(1번).
2. 자정을 넘는 창을 문서화하거나 지원한다(2번).
