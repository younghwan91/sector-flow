# src/sectorflow/collect/__init__.py

역할 — BYO(자기 키) 수집기 패키지 `sectorflow.collect` 의 머리 파일이다. 코드는 없고 docstring 하나로 패키지의 목적(사용자 본인의 증권사 키로 리포트가 읽는 sqlite 를 채운다), 설계 문서(`docs/byo/phase1-equivalence.md`·`docs/byo/phase2-equivalence.md`), 키움을 읽기 전용 시세·수급 TR 6개로만 부른다는 원칙과 그 정적 검사(`tests/test_collect_kiwoom.py`), 그리고 하위 모듈의 지도를 적는다. 패키지는 운영 일일 배치와 별개이며(`CLAUDE.md`), 콘솔 스크립트 `sector-flow-collect` 의 진입점은 `src/sectorflow/collect/run.py` 다.

## 공개 인터페이스

해당 없음 — 이 파일은 아무 이름도 정의하거나 재수출하지 않는다. `import sectorflow.collect` 는 하위 모듈을 불러오지 않으므로 pandas(`equiv`)나 네트워크 모듈이 따라오지 않는다.

docstring 이 나열하는 하위 모듈: `.auth`(키 로드·마스킹), `.kiwoom`(키움 클라이언트), `.fetch`(TR 응답 → 행), `.write`(sqlite 업서트·원장), `.shares`(주식수 시드), `.dart`(DART 분기 주식수), `.run`(CLI), `.equiv`(동등성 시험).

## 데이터 흐름

해당 없음 — 실행 코드가 없다. 패키지 import 는 부작용이 없다.

## 호출 관계

- 부르는 곳: 하위 모듈을 import 하는 모든 곳이 이 파일을 먼저 실행한다(`sectorflow.collect.run:main` 콘솔 스크립트, `scripts/sector_flow.py` 의 `sectorflow.collect.brokers` 늦은 import, 테스트 `tests/test_collect_*.py`).
- 부르는 것: 없음.
- `tests/test_first_reader.py` 가 README·`CLAUDE.md` 에 `src/sectorflow/collect/` 경로가 적혀 있는지 본다(이 파일 자체를 읽지는 않는다).

## 불변식·단위·경계

- 패키지 import 는 가볍게 유지된다 — 이 파일이 하위 모듈을 import 하지 않기 때문이다. `run.py` 도 `equiv` 를 함수 안에서 늦게 import 해 같은 성질을 지킨다.
- docstring 의 원칙 "목록 밖 `api-id` 는 요청 전에 막힌다" 는 `kiwoom.TR_PATHS`·`ForbiddenTR` 가 실제로 지킨다.

## 오류 처리와 종료 코드

해당 없음.

## 심층 리뷰

1. [Low] 모듈 지도가 낡았다. docstring 은 하위 모듈 여덟 개만 적고, 그 뒤에 더해진 `.busy`(운영 창)와 `.brokers`(증권사 어댑터 패키지 — 한국투자·LS·토스·DB·NH)를 빠뜨린다. `.run` 의 설명도 "`smoke`·`backfill`·`reseed`·`dart-shares` CLI" 로, 지금의 `universe`·`daily`·`sectors`·`equiv` 가 없다. 첫 줄도 "키움 REST 키로" 라 다른 증권사를 받는 지금 구조와 어긋난다. 처음 읽는 사람이 패키지 구조를 이 파일로 파악하면 어댑터 층을 놓친다. 제안: 지도에 `.busy`·`.brokers`(하위 `base`·`http`·어댑터 여섯)를 더하고, 서브커맨드 목록은 `run.py` docstring 을 가리키게 한다(목록을 두 곳에 두면 다시 낡는다).

2. [Info] "키움은 읽기 전용 시세·수급 TR 6개만 부른다" 는 지금도 맞다. 다른 증권사의 허용 경로 원칙(`brokers/http.py` 의 `path_allowed`)은 이 docstring 에 없다 — 같은 수준의 안전 원칙이므로 한 줄 더하면 좋다.

정확성·보안·성능: 해당 없음(코드 없음).

## 테스트 커버리지

직접 시험하는 테스트는 없다(시험할 코드가 없다). docstring 의 사실 주장 중 TR 허용 목록은 `tests/test_collect_kiwoom.py` 가 정적으로 확인한다. 모듈 지도의 완결성은 어떤 테스트도 보지 않는다.

## 개선 제안

1. 모듈 지도에 `.busy`·`.brokers` 를 더하고 첫 줄을 "자기 증권사 키" 로 고친다(1번).
2. 다른 증권사의 허용 경로 원칙을 한 줄 더한다(2번).
