# src/sectorflow/collect/brokers/__init__.py

역할 — 증권사 어댑터 패키지의 등록부다. 어댑터 이름(`kiwoom`·`kis`·`ls`·`toss`·`db`·`nh`)을 생성기(`BROKERS`)와 능력(`CAPABILITIES`)에 잇고, 수급 행의 `source` 로 거래소 기준을 찾는 `venue_of` 를 둔다. 어댑터는 모두 "지도 전용 수집" — 전 종목 목록과 종목별 일별 투자자 순매매 — 만 한다. 키움이 기준 어댑터(11주체·KRX 단독·검증됨)이고, 나머지는 공개 문서의 응답 모양으로 손으로 쓴 표본에만 시험돼 `Capability.verified=False`(지도 머리에 "미검증 어댑터")다. 조사 근거는 `docs/byo/brokers.md`, 계획은 `docs/superpowers/plans/2026-11-21-flow-map-brand.md` Phase 6b 다. CLI(`src/sectorflow/collect/run.py` 의 `--broker` 선택지)와 리포트(`scripts/sector_flow.py` 의 거래소 기준 혼합 거부, 지도 능력 표지)가 이 등록부를 읽는다.

## 공개 인터페이스

- `BROKERS: dict[str, Callable[[Settings], Broker]]` — 이름 → `make` 함수. 순서가 CLI `--broker` 선택지 순서(키움이 처음).
- `DEFAULT = "kiwoom"`.
- `CAPABILITIES: dict[str, Capability]` — 이름 → 능력(주체·거래소 기준·검증 여부·약관 한 줄).
- `capability(name) -> Capability` — 어댑터를 만들지 않고(키·네트워크 없이) 능력을 돌려준다.
- `venue_of(source) -> str` — 수급 행 `source` 의 거래소 기준. 등록부 밖은 키움과 같은 `KRX` 로 본다.
- 재수출: `Broker`, `Capability`, `NoListing`, `Settings`(`base` 에서).
- `__all__` 이 위 이름을 모두 적는다.

## 데이터 흐름

```
import 시: base, db, kis, kiwoom, ls, nh, toss 모듈을 모두 불러온다 (각 모듈의 CAPABILITY 생성 시 Capability.__post_init__ 검증)
BROKERS[name](Settings) -> 어댑터 인스턴스        (run._broker)
CAPABILITIES[name]      -> Capability              (equiv.broker_equiv, sector_flow 의 지도 능력)
venue_of(source)        -> CAPABILITIES[source].venue 또는 "KRX"   (run.guard_venue, sector_flow)
```

입력은 이름 문자열, 출력은 생성기·능력 객체·문자열이다. 네트워크·디스크 없음.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `BROKERS`·`DEFAULT`(argparse 선택지·`_broker`), `Settings`, `venue_of`(`guard_venue`), `Broker`(타입).
- `src/sectorflow/collect/equiv.py` — `CAPABILITIES`(`broker_equiv`).
- `scripts/sector_flow.py` — 함수 안에서 `venue_of`(거래소 기준이 섞인 sqlite 거부)와 `CAPABILITIES`(지도 능력 표지)를 늦게 import 한다.
- `src/sectorflow/basis.py` — 토스 어댑터와 `BROKERS` 를 주석으로 가리킬 뿐 import 하지 않는다.
- 테스트: `tests/test_collect_brokers.py`, `tests/test_collect_kis.py`, `tests/test_collect_toss.py`, `tests/test_packaging.py`·`tests/test_github_templates.py`(`BROKERS` 이름이 패키지·이슈 양식과 맞는지), `tests/test_docs_cli_options.py`.

부르는 것: 하위 모듈 `base`·`db`·`kis`·`kiwoom`·`ls`·`nh`·`toss`.

## 불변식·단위·경계

- 두 등록부(`BROKERS`·`CAPABILITIES`)의 키 집합이 같아야 한다. 코드가 이를 강제하지 않는다(심층 리뷰 1번).
- `venue_of` 의 기본값은 `KRX` 다 — `supply_demand.source` 의 스키마 기본값이 `kiwoom` 이고, 옛 행(출처 없는 판)도 키움에서 왔기 때문이다.
- 어댑터 이름은 수급 행의 `source` 값과 같다(어댑터가 행에 자기 이름을 적는다). 그래서 이름을 바꾸면 기존 sqlite 의 행이 등록부 밖이 된다.

## 오류 처리와 종료 코드

- `capability(name)` 은 모르는 이름에 `KeyError`. `venue_of` 는 예외 없이 기본값.
- 하위 모듈 import 때 `Capability.__post_init__` 가 잘못된 능력(모르는 주체·거래소 기준·빈 약관 문구)을 `ValueError` 로 막는다 — 패키지 import 자체가 실패하므로 잘못된 등록이 조용히 지나가지 않는다.
- 종료코드 해당 없음.

## 심층 리뷰

1. [Low] `BROKERS`·`CAPABILITIES` — 같은 여섯 이름을 두 사전에 따로 적는다. 새 어댑터를 `BROKERS` 에만 더하고 `CAPABILITIES` 를 빠뜨리면, CLI 로는 수집이 되는데 `venue_of` 가 그 출처를 `KRX` 로 본다. 시나리오: KRX+NXT 통합 어댑터를 새로 붙이면서 능력 등록을 잊으면 `guard_venue` 가 KRX 단독 sqlite 에 그 행이 섞이는 것을 막지 못한다. 제안: 모듈 목록 하나(`(kiwoom, kis, …)`)에서 `NAME`·`make`·`CAPABILITY` 로 두 사전을 만들거나, 두 키 집합이 같다는 테스트를 둔다.

2. [Info] `venue_of` — 등록부 밖의 출처를 조용히 `KRX` 로 본다. 옛 행 호환을 위한 의도이지만, 오타 출처(손으로 넣은 행)도 같이 통과한다. 키움이 아닌 모르는 출처는 경고하는 편이 안전하다.

3. [Info] `capability` 함수는 `CAPABILITIES[name]` 의 얇은 감싸개다. src 와 scripts 폴더에서 이 함수를 부르는 곳이 없다(호출자는 모두 사전을 직접 쓴다). 남길 이유가 없다면 지우거나, 반대로 사전 직접 접근을 이 함수로 모은다.

4. [Info] 등록부와 `venue_of` 사이에 빈 줄이 하나뿐이다(최상위 정의 사이 두 줄 관례). ruff 설정이 이를 잡지 않아 남아 있다.

정확성·보안: 실행 코드는 사전 조회뿐이라 깨끗하다. 패키지 import 가 어댑터 여섯을 모두 불러오지만 각 모듈은 상수와 클래스 정의뿐이라 비용이 작고 네트워크를 쓰지 않는다.

## 테스트 커버리지

- `tests/test_collect_brokers.py` — `BROKERS`·`CAPABILITIES`·`DEFAULT`, 능력 검증(`Capability` 의 잘못된 값 거부), 키움 어댑터의 요청이 옮기기 전과 바이트째 같음, `_require_map_only`.
- `tests/test_collect_toss.py` — `venue_of` 와 KRX+NXT 혼합 거부.
- `tests/test_packaging.py`·`tests/test_github_templates.py` — 등록 이름이 패키지·이슈 양식의 선택지와 맞음.

빈 곳: 두 등록부의 키 집합이 같다는 검사(1번)가 확인되지 않았다.

## 개선 제안

1. 등록부를 한 목록에서 만들거나 키 집합 일치 테스트를 둔다(1번).
2. 모르는 출처를 `venue_of` 에서 경고한다(2번).
3. 쓰이지 않는 `capability` 의 처리를 정한다(3번).
