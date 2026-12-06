# src/sectorflow/collect/kiwoom.py

역할 — BYO 수집기의 키움 REST **읽기 전용** 클라이언트다. 표준 라이브러리(`urllib`)만 쓰고, quant-airflow 가 쓰는 `kiwoom-client` 라이브러리는 import 하지 않는다(그 라이브러리에 주문 API 가 있고, 연속조회 키를 헤더에서 못 읽던 판이 있었다). 허용 TR 목록, 토큰 하나 관리, TR별·합계 속도 제한, 429·`return_code 5` 백오프, 헤더 연속조회, 호출 상한, 요청 직전 운영 창 검사(`guard`)를 한 클래스(`KiwoomRest`)에 모은다. 이 파일의 예외 클래스 `CallBudgetExceeded`·`BusyWindow` 는 DART 클라이언트와 다른 증권사 어댑터도 같이 쓰는 공용 예외다. 위로는 `src/sectorflow/collect/fetch.py`(TR 호출·파싱)와 `src/sectorflow/collect/brokers/kiwoom.py`(어댑터)가 이 세션을 쓰고, `src/sectorflow/collect/run.py` 가 예외를 보고 종료코드를 정한다.

## 공개 인터페이스

상수

| 이름 | 값 | 뜻 |
|---|---|---|
| `PROD_URL` | `https://api.kiwoom.com` | 실전 호스트 |
| `TR_PATHS` | dict 6개 | 허용 TR → 경로. ka10099·ka10059·ka10001 → `/api/dostk/stkinfo`, ka10081·ka20006 → `/api/dostk/chart`, ka20003 → `/api/dostk/sect`. 주문·계좌 경로 없음 |
| `TOKEN_PATH` | `/oauth2/token` | 토큰 발급 경로 |
| `TOKEN_ERROR_CODES` | `{3}` | HTTP 200 본문으로 오는 무효·만료 토큰 |
| `RATE_ERROR_CODES` | `{5}` | "허용된 요청 개수를 초과" — 429 와 같이 다룬다 |
| `EXPIRY_MARGIN_S` | 300.0 | 만료 이만큼 전에 새로 발급[초] |
| `MAX_REISSUES` | 2 | 한 실행의 토큰 재발급 상한(만료 전 정기 갱신은 세지 않는다) |
| `KST` | UTC+9 | `expires_dt` 해석 시간대 |
| `KIWOOM_LIMITS` | `((5, 1.0), (100, 60.0), (1000, 3600.0))` | 앱키 하나의 모든 요청 합 상한(횟수, 창[초]) |
| `NOTICE_WAIT_S` | 30.0 | 이보다 오래 기다리면 `notice` 로 알린다 |
| `Transport` | 타입 | `transport(url, headers, body, timeout) -> (status, response_headers, json_body)` |

예외

- `KiwoomError(api_id, code, message)` — `RuntimeError`. `api_id`·`code` 속성.
- `ForbiddenTR(KiwoomError)` — 허용 목록(`TR_PATHS`) 밖이거나 `only` 밖의 TR. 요청을 보내지 않았다.
- `TokenConflict(KiwoomError)` — 새 토큰으로도 무효. 같은 앱키로 다른 프로그램이 로그인했다.
- `CallBudgetExceeded(RuntimeError)` — 호출 상한. 요청을 보내지 않았다.
- `BusyWindow(RuntimeError)` — 운영 창. 요청을 보내지 않았다.

함수·클래스

- `urllib_transport(url, headers, body, timeout) -> (status, headers, body)` — POST JSON. 4xx/5xx 도 예외 대신 튜플로 돌려준다. 응답 헤더 이름은 소문자로 바꾼다. JSON 이 아니면 `{"_raw": 앞 200바이트}`.
- `class KiwoomRest(app_key, app_secret, *, base_url=PROD_URL, rate=0.9, max_retries=5, backoff=1.1, max_calls=None, timeout=30.0, max_reissues=MAX_REISSUES, guard=None, limits=KIWOOM_LIMITS, only=None, notice=None, transport=None, clock=time.monotonic, sleep=time.sleep, wall=time.time)`
  - 속성: `base_url`, `min_interval`, `max_retries`, `backoff`, `max_calls`, `timeout`, `max_reissues`, `reissues`, `limits`, `only`, `calls`(Counter, 키는 api-id 또는 토큰 경로), `retries`(Counter).
  - `total_calls` — 호출 합(토큰 발급 포함).
  - `issue_token()` — 토큰을 새로 받는다. 실패면 `KiwoomError`.
  - `request(api_id, body, *, cont_yn="N", next_key="") -> (본문, 응답 헤더)` — 한 쪽.
  - `request_pages(api_id, body, data_key, *, max_pages=1, stop=None, info=None) -> list[dict]` — 헤더 연속조회로 `max_pages` 까지 이어 붙인다. `info` 에 `{"pages", "more", "stopped"}`.
  - `__repr__` — 키·토큰을 싣지 않는다.
- 내부: `_secrets`, `_spend`, `_throttle`, `_valid_token`, 모듈 함수 `_parse_expiry(data, wall)`.

## 데이터 흐름

입력: 앱키·시크릿(생성자 인자 — `brokers.kiwoom.rest` 가 `auth.load_keys` 로 읽어 넘긴다), TR 본문(dict), 연속조회 헤더 값. 네트워크 목적지는 `base_url` + `TR_PATHS` 의 경로와 `/oauth2/token` 뿐이다.

```
request(api_id, body)
  TR_PATHS 에 없음 -> ForbiddenTR (요청 없음)
  only 밖        -> ForbiddenTR (요청 없음)
  loop:
    headers(api-id, cont-yn, next-key, authorization = Bearer _valid_token())
        _valid_token: 토큰 없음 또는 만료-300초 지남 -> issue_token
                      issue_token: _throttle(토큰 경로) -> _spend(토큰 경로) -> POST /oauth2/token
    _throttle(api_id)  : TR별 최소 간격과 합계 창(5/1초, 100/60초, 1000/3600초) 중 가장 긴 대기를 한 번 잔다
    _spend(api_id)     : guard() -> 상한 검사 -> calls[api_id] += 1 -> 전송 시각 기록
    transport -> (status, rh, data) ; rc = data.return_code
    429 또는 rc 5, 시도 < max_retries -> retries+1, sleep(backoff x 시도), 다시
    401 또는 rc 3 -> (이 요청에서 처음이고 reissues < max_reissues) issue_token 후 다시
                     아니면 TokenConflict
    status != 200 -> KiwoomError(마스킹한 본문 앞 200자)
    rc 가 0/None/"0" 아님 -> KiwoomError(마스킹한 return_msg)
    return (data, rh)

request_pages: cont="N" 으로 시작, 쪽마다 rows += data[data_key]
  stop(쪽 행) 참 -> stopped, 끝
  응답 헤더 cont-yn != "Y" 또는 next-key 없음 -> 끝
  마지막 허용 쪽인데 더 있다 -> more = True, 끝
  info = {pages, more, stopped}
```

출력: 응답 본문 dict 와 소문자 헤더 dict. 부수효과로 `calls`·`retries`·`reissues` 카운터가 늘고, 이 값이 `collect_runs.calls` 원장에 실린다. 디스크·stdout 쓰기는 없다(`notice` 콜백이 stderr 로 긴 대기를 알릴 뿐).

## 호출 관계

부르는 곳

- `src/sectorflow/collect/brokers/kiwoom.py` — `rest()` 가 `KiwoomRest` 를 만들고 `KiwoomBroker` 가 감싼다.
- `src/sectorflow/collect/fetch.py` — `stock_list`·`investor_flow`·`daily_chart`·`industry_daily` 가 `request_pages`, `listed_shares`·`industry_list` 가 `request` 를 부른다.
- `src/sectorflow/collect/run.py` — `cmd_smoke` 가 `request` 를 직접 부르고, 예외 `BusyWindow`·`CallBudgetExceeded`·`TokenConflict` 로 흐름과 종료코드를 정한다.
- `src/sectorflow/collect/busy.py` — `BusyWindow` 를 던진다.
- `src/sectorflow/collect/dart.py`, `src/sectorflow/collect/brokers/http.py` — `CallBudgetExceeded` 를 같이 쓴다.
- 테스트: `tests/test_collect_kiwoom.py`, `tests/test_collect_transport.py`, `tests/test_collect_backfill.py`, `tests/test_collect_busy.py`, `tests/test_collect_daily.py`, `tests/test_collect_sectors.py`, `tests/test_collect_universe.py`, `tests/test_collect_brokers.py`.

부르는 것: `auth.mask`, 표준 라이브러리 `urllib.request`·`json`·`time`·`collections`.

## 불변식·단위·경계

- 허용 목록은 닫힌 집합이다: `request` 는 `TR_PATHS` 에 없는 `api_id` 로 경로를 만들 수 없다. `only` 는 그 안에서 더 좁힐 뿐 넓히지 못한다.
- 호출 회계: 토큰 발급과 재시도도 한 호출로 센다. `_spend` 는 운영 창 검사를 상한 검사보다 먼저 한다 — 창 안이면 상한과 무관하게 `BusyWindow`.
- 속도: `rate` 는 TR(api-id)마다 따로인 지속 속도[req/s]다(`min_interval = 1/rate`). 합계 창은 모든 TR·토큰 발급을 합쳐 센다. `_sent` 덱의 길이는 가장 큰 창의 횟수(1000)다.
- 시간: 속도 계산은 `clock`(단조 시계), 토큰 만료는 `wall`(유닉스 시각)이다. `expires_dt` 는 호스트 시간대와 무관하게 KST 로 읽는다.
- 운영 창 검사는 긴 대기 **뒤** 에 한다(`_throttle` 다음 `_spend`) — 한 시간 창을 기다리는 사이 운영 창에 들어서도 요청을 보내지 않는다.
- 연속조회 키는 응답 **헤더** `cont-yn`·`next-key` 로만 읽는다.
- 빈 값: 응답 본문의 `data_key` 가 없거나 `None` 이면 빈 목록으로 본다. 0행 판정은 위층(`fetch`)이 한다.

## 오류 처리와 종료 코드

- 이 파일은 종료코드를 정하지 않는다. 예외만 던진다.
- 재시도: 429 와 `return_code 5` 만, 선형 백오프(`backoff × 시도`, 기본 1.1·2.2·…초) `max_retries`(5)번. 다 쓰면 마지막 응답으로 `KiwoomError`.
- 토큰: 401 이나 `return_code 3` 이면 요청당 한 번, 실행당 `max_reissues`(2)번까지 재발급. 넘으면 `TokenConflict`.
- 시간 제한: 요청마다 `timeout`(30초). 네트워크 예외(`URLError`·`TimeoutError`·연결 끊김)는 잡지 않고 그대로 위로 간다.
- 예외 메시지는 `mask(…, 앱키, 시크릿, 토큰)` 를 거친다.

## 심층 리뷰

1. [Medium] `request`·`urllib_transport` — 통신 오류와 5xx 를 재시도하지 않는다. `urllib_transport` 는 `HTTPError` 만 튜플로 바꾸고 `URLError`·소켓 타임아웃·연결 재설정은 그대로 던진다. `request` 는 5xx 를 곧바로 `KiwoomError` 로 만든다. 같은 패키지의 `DartClient.get` 은 이 둘을 재시도한다. 시나리오: 전 시장 증분은 몇 시간 걸린다(문서상 약 2.5~5시간). 그 사이 몇 초짜리 네트워크 끊김이나 게이트웨이 5xx 가 나면 그때 돌던 종목이 하나씩 실패로 쌓이고, 끊김이 길면 실패 비율 20% 를 넘겨 실행 전체가 `ok=False` 가 된다(`--resume` 으로 복구는 된다). 제안: `OSError`·`URLError`·502/503/504 를 짧은 지수 백오프로 2~3번 재시도하고, 재시도도 `_spend` 로 센다.

2. [Low] `request` — 헤더를 만들 때 `_valid_token()` 을 먼저 부르고 그 뒤에 `_throttle(api_id)` 가 잔다. 합계 창(시간 1,000건)이 차면 대기가 최대 한 시간이다. 시나리오: 토큰 만료 5분 전 경계 바로 앞에서 받은 토큰을 쥔 채 한 시간을 기다리면 만료된 토큰으로 요청이 나가 `return_code 3` 을 받고, 충돌 감지용인 재발급 예산(`MAX_REISSUES=2`) 하나를 자연 만료에 쓴다. 이런 일이 한 실행에 두 번이면 세 번째는 `TokenConflict` 로 실행이 멈춘다. 제안: `_throttle` 를 먼저 하고 그 뒤에 토큰을 확인해 헤더를 만든다.

3. [Low] `request` — `RATE_ERROR_CODES`·`TOKEN_ERROR_CODES` 는 정수 집합인데 성공 판정은 문자열 `"0"` 도 받는다. 응답의 `return_code` 가 문자열(`"5"`·`"3"`)로 오는 판이 있다면 백오프·재발급을 건너뛰고 곧바로 `KiwoomError` 가 된다. 지금 키움 응답은 정수로 관측됐다는 주석이 있으므로 위험은 낮다. 제안: 숫자 문자열이면 `int` 로 바꿔 한 가지 형태로 비교한다.

4. [Low] `_throttle` — 알림 문구가 `(초 5·분 100·시간 1,000)` 으로 박혀 있어 `limits` 를 바꿔 넣은 세션(테스트·다른 키 등급)에서도 같은 숫자를 찍는다. 제안: `self.limits` 로 문구를 만든다.

5. [Low] `request_pages` — `max_pages=0` 이면 요청을 하나도 하지 않았는데 `info["pages"]` 가 1 이다(`page = 0` 초기값 + 1). 지금 호출자는 모두 1 이상을 넘기므로 실제 피해는 없다. 제안: `max_pages < 1` 이면 `ValueError`.

6. [Info] 생성자 — `rate` 가 0 이거나 음수면 `min_interval` 이 0 이하가 되어 TR별 간격이 사라진다(합계 창은 남는다). CLI `--rate` 가 그대로 들어오므로 값 검사를 두는 편이 낫다.

7. [Info] 429 재시도는 `Retry-After` 헤더를 보지 않는다. 키움이 그 헤더를 주는지 확인되지 않았으므로 지금의 선형 백오프로 충분할 수 있다.

8. [Info] `_parse_expiry` 가 `None` 을 돌려주면(만료 필드가 없으면) 선제 갱신이 없고 자연 만료를 `return_code 3` → 재발급으로 처리한다. 2번과 같은 이유로 그 재발급이 충돌 감지 예산을 쓴다. 정기 갱신과 충돌 재발급을 다른 카운터로 세면 둘이 섞이지 않는다.

보안 면에서는 깨끗하다: 경로는 고정 https 호스트와 닫힌 목록이고, 키·시크릿·토큰은 `__repr__`·예외 메시지에 실리지 않으며(`mask` 에 값으로 넘긴다), 주문 TR 은 목록에 없고 `ForbiddenTR` 가 요청 전에 막는다. 속도 제한의 미끄럼 창 계산(`_sent[-n] + span - now`)은 n번째 최근 전송이 창을 벗어나는 시각까지 기다리는 정확한 형태다. 동시성: 스레드 안전하지 않지만 수집기는 단일 스레드로만 쓴다.

## 테스트 커버리지

- `tests/test_collect_kiwoom.py` — `request_pages` 의 연속조회와 쪽 상한(`more`), TR별 속도 제한, 호출 상한, `TokenConflict`, `ForbiddenTR`(목록 밖·`only` 밖), `_parse_expiry`, 허용 목록의 정적 검사(주문 경로 없음), `auth.mask`·`load_keys`.
- `tests/test_collect_transport.py` — 실제 `urllib_transport` 로 로컬 서버를 상대한 연속조회·쪽 상한.
- `tests/test_collect_busy.py` — `guard` 가 요청 전에 `BusyWindow` 를 던지는 경로.
- 간접: `tests/test_collect_backfill.py`·`tests/test_collect_daily.py`·`tests/test_collect_universe.py` 가 가짜 전송으로 이 클래스를 거친다.

빈 곳: `KIWOOM_LIMITS` 의 분·시간 창 대기와 `NOTICE_WAIT_S` 알림을 직접 시험하는 테스트가 없다(TR별 간격만 시험한다). 네트워크 예외·5xx 경로(1번), 대기 중 토큰 만료(2번), 문자열 `return_code`(3번)도 시험되지 않는다.

## 개선 제안

1. 통신 오류·5xx 재시도를 넣는다(1번).
2. `_throttle` 를 토큰 확인보다 먼저 하고, 정기 갱신과 충돌 재발급을 따로 센다(2·8번).
3. `return_code` 를 한 형태로 정규화한다(3번).
4. 합계 창 대기·알림 테스트를 더한다(가짜 `clock`·`sleep` 으로 101번째 요청이 60초를 기다리는지).
5. 알림 문구를 `limits` 에서 만들고, `rate`·`max_pages` 값 검사를 둔다(4·5·6번).
