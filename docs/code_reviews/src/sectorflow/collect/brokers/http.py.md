# src/sectorflow/collect/brokers/http.py

역할 — 키움 밖 증권사 어댑터(한국투자·LS·토스·DB·NH)가 같이 쓰는 HTTP 세션이다. 표준 라이브러리(`urllib`)만 쓰며, 키움 클라이언트(`src/sectorflow/collect/kiwoom.py`)와 같은 원칙 — 허용 경로, 속도, 호출 상한, 운영 창, 속도 제한 재시도 — 을 증권사마다 다시 쓰지 않으려고 한곳에 모았다. 토큰 발급·갱신과 응답 해석은 증권사마다 달라 각 어댑터가 하고, 이 세션은 "보내도 되는 요청인가 / 지금 보내도 되는가 / 몇 번 보냈는가" 를 맡는다. 키·토큰은 `auth.mask` 로 가린 뒤에만 메시지에 싣는다.

## 공개 인터페이스

- `HttpTransport` — `transport(method, url, headers, body, timeout) -> (status, response_headers, json_body)`.
- `class BrokerError(RuntimeError)(broker, what, code, message)` — 속성 `broker`·`what`·`code`. 어댑터의 토큰·조회 실패가 모두 이 클래스다.
- `class ForbiddenPath(BrokerError)` — 허용 목록 밖의 경로. 요청을 보내지 않았다.
- `is_form(headers) -> bool` — `content-type` 이 `application/x-www-form-urlencoded` 인가(LS·토스·DB·NH 토큰 발급).
- `urllib_transport(method, url, headers, body, timeout)` — GET 은 `body` 를 쿼리로, POST 는 폼 또는 JSON. 4xx/5xx 도 튜플로. 응답 헤더 이름은 소문자. JSON 이 아니면 `{"_raw": 앞 200바이트}`, JSON 이 dict 가 아니면 `{"_list": …}`.
- `path_allowed(allowed, method, path) -> bool` — 정확히 같거나, 자리표시(`{symbol}` 등)를 영숫자·`.`·`-` 한 마디로 채운 꼴.
- `class HttpSession(broker, base_url, *, allowed, limits, rate=None, max_calls=None, guard=None, notice=None, transport=None, max_retries=5, backoff=1.1, timeout=30.0, secrets=(), clock=time.monotonic, sleep=time.sleep)`
  - 속성: `broker`, `base_url`, `allowed`, `limits`, `min_interval`, `max_calls`, `max_retries`, `backoff`, `timeout`, `calls`(Counter), `retries`(Counter), `reissues`(어댑터가 올린다).
  - `total_calls`, `hide(secret)`(새 토큰을 가릴 값에 더함), `masked(text) -> str`(가린 뒤 300자).
  - `send(method, path, headers, body, *, what, rate_limited=None) -> (status, headers, body)`.
  - 내부: `_throttle`, `_spend`.
- 내부: `_SLOT` 정규식.

## 데이터 흐름

```
어댑터 -> send(method, path, headers, body, what, rate_limited)
  path_allowed 아님 -> ForbiddenPath (요청 없음)
  loop:
    _throttle : 직전 전송과의 최소 간격(1/rate)과 합계 창(limits) 중 가장 긴 대기를 한 번
                30초 이상이면 notice
    _spend    : guard() -> 상한 검사(CallBudgetExceeded) -> calls[what] += 1 -> 전송 시각 기록
    transport(method, base_url + path, headers, body, timeout)
    rate_limited(status, body) 참이고 시도 < max_retries -> retries+1, sleep(backoff x 시도), 다시
    return (status, rh, data)          -- 상태 해석은 어댑터 몫
```

입력: 어댑터가 만든 요청(경로·헤더·본문), 생성 때 받은 `secrets`(앱키·시크릿), 어댑터가 `hide` 로 더하는 토큰. 출력: 응답 튜플과 카운터(`collect_runs.calls` 원장에 실린다). 디스크 쓰기 없음.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/brokers/kis.py`·`ls.py`·`toss.py`·`db.py`·`nh.py` — 각자 `HttpSession` 을 만들고 `BrokerError` 를 던진다.
- `src/sectorflow/collect/run.py` — 직접 부르지 않는다. 종목 루프의 `except Exception` 이 `BrokerError` 를 종목 실패로 받는다.
- 테스트: `tests/test_collect_kis.py`(`ForbiddenPath`·속도 제한 재시도·간격·상한), `tests/test_collect_ls.py`(`is_form`), `tests/test_collect_toss.py`(자리표시 경로·`ForbiddenPath`), `tests/test_collect_db_nh.py`(`HttpSession`·`BrokerError`), `tests/test_collect_transport.py`(실제 전송).

부르는 것: `auth.mask`, `kiwoom.CallBudgetExceeded`, 표준 `urllib`·`json`·`re`·`time`·`collections`.

## 불변식·단위·경계

- 허용 목록은 `(메서드, 경로)` 쌍의 닫힌 집합이다. 주문·계좌 경로는 어느 어댑터 목록에도 없다. 자리표시는 한 마디(슬래시 없음)만 채운다.
- 속도: `rate` 는 세션 전체(경로 구분 없음)의 최소 간격이다. 키움처럼 TR별로 따로 두지 않는다 — 보수적인 쪽이다. `limits` 는 증권사가 공지한 (횟수, 창[초])다.
- 호출 회계: 토큰 발급·재시도도 한 호출로 센다. 운영 창 검사가 상한 검사보다 먼저다.
- 응답은 늘 dict 로 돌아온다(목록·비JSON 도 감싼다).
- 비밀값 가리기: 생성 때 넘긴 값 + `hide` 로 더한 토큰 + `mask` 의 모양 패턴.

## 오류 처리와 종료 코드

- `ForbiddenPath` — 목록 밖 경로(요청 전).
- `CallBudgetExceeded` — 상한(요청 전). `run.py` 가 다시 던져 실행을 멈춘다.
- `BusyWindow` — `guard` 가 던진다(요청 전). `run.py` 가 75 로 끝낸다.
- 재시도: 어댑터가 준 `rate_limited` 가 참일 때만, 선형 백오프 `max_retries`(5)번. 다 쓰면 마지막 응답을 그대로 돌려준다(어댑터가 오류로 바꾼다).
- 네트워크 예외(`URLError`·타임아웃·연결 재설정)는 잡지 않고 전파한다. 5xx 도 재시도하지 않는다.
- 종료코드는 정하지 않는다.

## 심층 리뷰

1. [Medium] `send`·`urllib_transport` — 통신 오류와 5xx 를 재시도하지 않는다(키움 클라이언트와 같은 빈틈, `kiwoom.py` 리뷰 1번). 미검증 어댑터의 몇 시간짜리 전 시장 수집에서 짧은 끊김이 종목 실패로 쌓여 실패 비율 20% 를 넘기기 쉽다. 제안: `OSError`·`URLError`·502/503/504 를 짧은 지수 백오프로 재시도하고 `_spend` 로 센다. 키움 클라이언트와 같은 도우미를 공유하면 두 곳이 같이 고쳐진다.

2. [Medium] 인증 실패의 분류 — 모든 실패가 같은 `BrokerError` 다. 토큰 발급 실패(`what="token"`)와 재발급 뒤에도 401/403 인 경우가 종목 하나의 조회 실패와 구별되지 않아, `run.py` 의 종목 루프가 이를 종목마다 되풀이한다(`run.py` 리뷰 1번 — 목록 API 가 없는 한국투자·NH 는 첫 네트워크 호출이 종목 루프라 키 오타 하나로 종목 수만큼 토큰 요청이 나간다). 제안: 이 파일에 `BrokerAuthError(BrokerError)` 를 두고 어댑터가 토큰 실패에 그것을 던지게 한 뒤, `run.py` 가 `TokenConflict` 처럼 다시 던진다.

3. [Low] `path_allowed` — 자리표시의 문자 집합 `[A-Za-z0-9.-]+` 가 `..` 을 받아들인다. 토스의 `/api/v1/stocks/{symbol}/investor-trading` 에 `..` 이 들어가면 `/api/v1/stocks/../investor-trading` 이 허용 경로로 통과한다. `urllib` 은 경로를 정규화하지 않지만 서버나 중간 프록시가 정규화하면 다른 경로가 된다. 채우는 값은 로컬 sqlite 의 종목코드라(목록 API·CSV 로 들어온다) 실제 위험은 작다. 제안: 자리표시를 `[A-Za-z0-9][A-Za-z0-9.-]*` 로 바꾸고 `..` 을 막는다.

4. [Low] 모듈 docstring 이 허용 경로의 정적 검사를 tests/test_collect_broker_http.py 가 한다고 적지만 그 파일은 없다. 해당 검사는 `tests/test_collect_kis.py`·`tests/test_collect_toss.py` 등 어댑터별 테스트에 흩어져 있다. 제안: docstring 의 파일 이름을 고치거나, 모든 어댑터의 `ALLOWED` 를 한 번에 훑는 정적 검사 파일을 그 이름으로 만든다(새 어댑터가 와도 같은 검사를 받는다).

5. [Info] 어댑터 다섯이 토큰 수명 관리(발급·만료 5분 전 갱신·401 한 번 재발급·`reissues` 증가·`hide`)를 거의 같은 코드로 다시 쓴다(`kis._valid_token`·`_get`, `ls._post`, `toss._get`, `db._post`, `nh._post`). `reissues` 카운터는 이 세션에 있는데 올리는 것은 어댑터라 경계가 흐리다. 제안: 이 파일에 토큰 도우미(발급 콜백과 만료 파서를 받는 작은 클래스)를 두고 재발급 상한·치명 오류(2번)를 한곳에서 다룬다.

6. [Info] `_throttle` 의 알림 문턱 30.0 이 숫자로 박혀 있다. `kiwoom.NOTICE_WAIT_S` 와 같은 값이므로 그 상수를 쓰면 둘이 어긋나지 않는다.

보안: 허용 경로·고정 https 호스트·`mask` 를 거친 메시지·`__repr__` 에 비밀 없음 — 원칙대로다. 속도 제한의 미끄럼 창 계산은 키움 클라이언트와 같은 형태로 맞다.

## 테스트 커버리지

- `tests/test_collect_kis.py` — `ForbiddenPath`, 속도 제한 재시도, 토큰 재발급, 상한, 요청 간격.
- `tests/test_collect_toss.py` — 자리표시 경로 허용·거부.
- `tests/test_collect_ls.py` — `is_form`(폼 토큰 발급).
- `tests/test_collect_db_nh.py` — 세션과 `BrokerError`.
- `tests/test_collect_transport.py` — 실제 `urllib_transport`.

빈 곳: 모든 어댑터 `ALLOWED` 의 공통 정적 검사(4번), 통신 오류·5xx(1번), `..` 자리표시(3번), 합계 창 대기 알림.

## 개선 제안

1. 인증 실패 전용 예외를 두고 `run.py` 가 다시 던지게 한다(2번).
2. 통신 오류·5xx 재시도를 키움 클라이언트와 함께 넣는다(1번).
3. 자리표시 문자 집합을 좁힌다(3번), docstring 의 테스트 파일 이름을 고친다(4번).
4. 토큰 수명 관리를 이 파일의 도우미로 모은다(5번).
