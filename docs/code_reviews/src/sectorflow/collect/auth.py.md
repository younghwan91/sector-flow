# src/sectorflow/collect/auth.py

역할 — BYO 수집기의 키 로드와 로그 마스킹을 한곳에 둔다. 키는 환경변수가 먼저, 없으면 `.env` 형식 파일에서 이름이 맞는 값만 읽고, 값은 어디에도 찍지 않는다. 키움 변수 이름은 quant-airflow 의 키 로더 규약(`KIWOOM_APP_KEY`·`KIWOOM_APP_SECRET`)을 그대로 쓰고, 다른 증권사 어댑터는 `load_pair` 에 자기 변수 이름을 넘긴다. DART 키(선택)는 `DART_API_KEY`. `mask` 는 예외 메시지·응답 본문을 원장(`collect_runs`)·stdout·stderr 로 보내기 전에 토큰·키 모양과 넘겨받은 비밀값을 가린다. 수집기의 거의 모든 모듈(`src/sectorflow/collect/run.py`·`src/sectorflow/collect/kiwoom.py`·`src/sectorflow/collect/dart.py`·`src/sectorflow/collect/brokers/http.py`·각 어댑터)이 이 파일을 쓴다. OS 키체인은 이후 단계(Windows) 몫으로 미뤄져 있다.

## 공개 인터페이스

- `KEY_ENV = "KIWOOM_APP_KEY"`, `SECRET_ENV = "KIWOOM_APP_SECRET"`, `DART_ENV = "DART_API_KEY"` — 변수 이름.
- `class MissingKeys(RuntimeError)` — 키나 시크릿이 없다. 메시지에 값은 싣지 않는다.
- `load_pair(env_path, key_env, secret_env) -> (key, secret)` — 환경변수 → `env_path` 순서. 둘 중 하나라도 없으면 `MissingKeys`.
- `load_keys(env_path=None) -> (app_key, app_secret)` — 키움용 `load_pair`.
- `load_dart_key(env_path=None) -> str` — `DART_API_KEY`. 없으면 `MissingKeys`.
- `mask(text, *secrets) -> str` — 넘긴 비밀값을 `***` 로 바꾸고, `Bearer …` 와 `token`·`appkey`·`appsecret`·`client_secret`·`secretkey`·`app_key`·`app_secret`·`authorization`·`crtfc_key` 뒤의 값을 가린다.
- 내부: `_from_env_file(env_path, names)`, 정규식 `_BEARER`·`_JSON_SECRET`.

## 데이터 흐름

```
load_pair(env_path, K, S)
  key, secret = os.environ[K], os.environ[S]   (없으면 "")
  둘 중 하나라도 비면 _from_env_file(env_path, (K, S))
      파일이 없거나 env_path 가 비면 {}
      줄마다: 공백 제거 -> '#' 시작·'=' 없음 건너뜀 -> 'export ' 제거
              name=value 로 나눔 -> 이름이 맞고 처음 나온 것만 -> 값 양끝 공백·따옴표 제거
  환경변수 값이 우선, 빈 칸만 파일 값으로 채움
  여전히 비면 MissingKeys

mask(text, *secrets)
  str(text) -> 각 비밀값 문자열 치환 -> Bearer 토큰 치환 -> 이름=값 / "이름": "값" 모양 치환
```

입력: 환경변수, `--env-file`(또는 `SECTORFLOW_ENV_FILE`)이 가리키는 파일(UTF-8). 출력: 키 문자열(메모리), 마스킹한 문자열. 디스크 쓰기·네트워크 없음.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `MissingKeys`(`main` 이 한 줄 안내로 바꾼다), `load_dart_key`, `mask`(종목 실패 메시지·예외 출력).
- `src/sectorflow/collect/brokers/kiwoom.py` — `load_keys`, `KEY_ENV`·`SECRET_ENV` 재수출.
- `src/sectorflow/collect/brokers/kis.py`·`ls.py`·`toss.py`·`db.py`·`nh.py` — `load_pair`.
- `src/sectorflow/collect/kiwoom.py`·`src/sectorflow/collect/dart.py`·`src/sectorflow/collect/brokers/http.py` — `mask`.
- 테스트: `tests/test_collect_kiwoom.py`(`mask`·`load_keys`), `tests/test_collect_dart.py`(`mask`·`load_dart_key`), `tests/test_collect_kis.py`(`mask`).

부르는 것: 표준 `os`·`re`·`pathlib`.

## 불변식·단위·경계

- 우선순위: 환경변수 > 파일. 키와 시크릿을 서로 다른 출처에서 채울 수 있다(키는 환경변수, 시크릿은 파일).
- 파일의 같은 이름은 처음 나온 것만 쓴다.
- 값은 읽기만 하고 찍지 않는다. `MissingKeys` 메시지에는 변수 **이름** 만 있다.
- `mask` 는 정규식 기반의 최선 노력이다. 빠짐없이 가리려면 비밀값 자체를 `secrets` 로 넘겨야 한다 — 클라이언트들은 그렇게 한다(`KiwoomRest._secrets`, `HttpSession` 의 `secrets`·`hide`).

## 오류 처리와 종료 코드

- `MissingKeys` 만 던진다. `run.main` 이 이를 잡아 `--env-file` 안내가 붙은 `SystemExit` 로 바꾼다(종료 1).
- 파일을 못 읽는 경우(권한 없음·UTF-8 아님)는 `OSError`·`UnicodeDecodeError` 가 그대로 전파된다.

## 심층 리뷰

1. [Low] `_from_env_file` — `encoding="utf-8"` 로 읽어 BOM 을 지우지 않는다. 메모장 같은 Windows 편집기가 BOM 을 붙여 저장한 `.env` 에서 첫 줄의 이름이 `﻿KIWOOM_APP_KEY` 가 되어 맞지 않는다. 시나리오: 키를 첫 줄에 둔 사용자가 `--env-file kiwoom.env` 를 줬는데 "환경변수나 .env 에 없다" 는 `MissingKeys` 를 받는다. 이 도구는 Windows 사용자를 다음 단계 대상으로 두고 있다. 제안: `encoding="utf-8-sig"` 로 읽는다(`run._read_text` 가 CSV 에 이미 그렇게 한다).

2. [Low] `_from_env_file` — 따옴표 없는 값 뒤의 주석(`KIWOOM_APP_KEY=abc  # 실전`)을 지우지 않아 값이 `abc  # 실전` 이 된다. 따옴표 제거도 양끝을 따로 벗겨 `"abc'` 같은 짝 안 맞는 값도 받아 준다. 결과는 토큰 발급 실패(키 값 오류)로 나타나 원인을 찾기 어렵다. 제안: 따옴표로 싸이지 않은 값은 공백 뒤 `#` 부터 자르고, 따옴표는 짝이 맞을 때만 벗긴다.

3. [Low] `_from_env_file` — `env_path` 를 줬는데 파일이 없으면 조용히 빈 결과를 돌려주고, 사용자는 "환경변수나 .env 에 없다" 는 같은 메시지를 받는다. 경로 오타와 키 누락을 가를 수 없다. 제안: 경로를 명시했는데 없으면 `MissingKeys` 메시지에 "파일이 없다" 를 더한다(경로 이름은 비밀이 아니다).

4. [Info] `mask` 의 이름 목록에 `client_id` 가 없다. 토스 어댑터는 `client_id` 를 비밀 짝의 한쪽으로 쓰지만 `HttpSession` 이 값 자체를 `secrets` 로 넘겨 가리므로 지금 경로에서는 새지 않는다. 다른 호출자가 값을 넘기지 않으면 정규식만으로는 못 가린다.

5. [Info] `mask` 의 값 패턴 `[^"',\s}&]+` 는 쉼표·따옴표·공백·`}`·`&` 에서 끊긴다. 이 문자가 든 비밀값이라면 뒤쪽이 남는다. 키움·OAuth 토큰 문자 집합에는 이 문자가 없어 실제 위험은 작다.

보안 면에서 핵심 성질 — 값을 찍지 않는다, 예외 메시지에 값이 없다 — 은 지켜진다. `MissingKeys` 가 변수 이름만 싣는 것도 공개 레포 원칙과 맞는다.

## 테스트 커버리지

- `tests/test_collect_kiwoom.py` — `mask`(Bearer·JSON 모양·넘긴 값), `load_keys`(환경변수·파일 순서).
- `tests/test_collect_dart.py` — `load_dart_key`, DART 키가 URL·예외에 남지 않음.
- `tests/test_collect_kis.py` — 어댑터 메시지 마스킹.
- 간접: `load_pair` 는 각 어댑터의 `make` 를 거쳐 시험된다.

빈 곳: BOM 파일(1번), 줄 끝 주석·짝 안 맞는 따옴표(2번), 없는 파일 경로(3번).

## 개선 제안

1. `utf-8-sig` 로 읽는다(1번).
2. 줄 끝 주석과 따옴표 짝을 처리한다(2번).
3. 명시한 파일이 없을 때 메시지를 구분한다(3번).
