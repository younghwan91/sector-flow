# src/sectorflow/collect/dart.py

역할 — (선택) 사용자 본인의 무료 OpenDART 키로 정기보고서의 "주식의 총수 현황"(`stockTotqySttus`)을 분기마다 받아 `shares_outstanding_history` 에 넣는다(설계 §3 대안 A). 시드(`src/sectorflow/collect/shares.py`, 대안 B)는 분할·병합·감자만 거꾸로 적용하므로 유상증자·CB 전환·소각을 못 본다. Phase 1 은 그 때문에 섹터 수익률이 60일 창에서 눈에 띄게 어긋났다(`docs/byo/phase1-equivalence.md`, 결과는 `docs/byo/phase2-equivalence.md`). 이 모듈은 HTTP 클라이언트(`DartClient`), 응답 파서(`parse_corp_codes`·`parse_shares`), 분기 계획(`periods`), 조회 원장(`dart_fetch`)과 그 반영(`apply_history`), 단위 오류 거르기(`drop_unit_errors`), 효력발생일·변경상장일 차이 보정(`align_to_listing`)을 담는다. 규약은 quant-airflow 의 DART 주식수 수집기·krx-fundamentals-client 와 같게 맞춘다. 호출자는 `src/sectorflow/collect/run.py` 의 `cmd_dart_shares` 다.

## 공개 인터페이스

상수

| 이름 | 값 | 뜻 |
|---|---|---|
| `BASE_URL` | `https://opendart.fss.or.kr/api` | 유일한 목적지 |
| `PATHS` | `{"corpCode.xml", "stockTotqySttus.json"}` | 허용 경로 전부 |
| `QUARTER_REPORT` | `{3: "11013", 6: "11012", 9: "11014", 12: "11011"}` | 분기말 월 → 보고서 코드 |
| `OK`·`NO_DATA`·`QUOTA` | `"000"`·`"013"`·`"020"` | DART status |
| `NO_COMMON` | `"no_common"` | 000 인데 보통주 값이 없음(또는 라벨을 가릴 수 없음) |
| `AUTH_ERRORS` | `{"010","011","012","901"}` | 키 자체가 안 되는 응답 — 즉시 멈춤 |
| `SETTLE_DAYS` | 100 | 기준일에서 이만큼 지나 받은 "공시 없음"만 확정 |
| `MAX_PLAUSIBLE_SHARES` | 10,000,000,000 | 넘으면 단위 오류 |
| `UNIT_ERROR_RATIO` | 500 | 중앙값의 이 배수 이상이고 1000 의 배수면 단위 오류 |
| `SAME_SHARES_LOG` | 0.02 | 두 주식수가 "같다" 고 볼 로그 차(약 2%) |
| `LABEL_EXCLUDE` | `("합계","비고","우선","종류","기타","의결권없")` | 보통주 후보가 아닌 라벨 |
| `LABEL_COMMON` | `("보통주","의결권있는주식")` | 보통주 라벨 |
| `Transport` | 타입 | `transport(url, timeout) -> (HTTP status, 본문 바이트)` |

예외·클래스·함수

- `DartError(status, message)` — 실행을 멈춰야 하는 상태(일한도·키 오류·HTTP 4xx·통신 실패). 메시지에 키가 없다.
- `urllib_transport(url, timeout)` — GET, `User-Agent: sector-flow-collect`. `HTTPError` 는 `(code, 본문)`.
- `class DartClient(key, *, rate=1.0, max_calls=1000, retries=2, backoff=2.0, timeout=30.0, transport=None, clock, sleep)` — `calls`·`total_calls`, `get(path, params) -> bytes`, `get_json(path, params) -> dict`. 키는 객체 안에만 두고 `__repr__` 은 호출 수만.
- `check(data, key="") -> dict` — status 가 `QUOTA` 나 `AUTH_ERRORS` 면 `DartError`, 아니면 그대로.
- `parse_corp_codes(body) -> {종목코드: corp_code}` — `corpCode.xml` ZIP. ZIP 이 아니면 JSON 으로 읽어 `check` 뒤 `DartError`.
- `corp_codes(client)` — 위를 받아 파싱.
- `parse_shares(data) -> (보통주 발행주식총수, 기준일, 접수번호) | None` — 라벨 규칙으로 보통주 행 하나만 고른다. 후보가 둘 이상이거나 모르는 라벨이 있으면 `None`.
- `quarter_end(d) -> date`, `periods(start, end) -> [(사업연도, 보고서 코드, 분기말)]`, `settled(period_end, fetched_at) -> bool`.
- `drop_unit_errors(points, reference=()) -> (남길 점, 버린 점)`.
- `align_to_listing(points, kiwoom, events, unresolved=None) -> [(날짜, 주식수, "dart"|"dart_moved")]`.
- `fetch_history(con, client, codes, plan, *, corp_map=None, now=_now, progress=None) -> {"asked", "status", "no_corp", "skipped"}`.
- `apply_history(con, codes=None) -> {"rows", "dropped", "moved", "unresolved"}`.
- 내부: `_iso`, `_int`, `_month_end`, `_shift_quarter`, `_now`.

## 데이터 흐름

```
cmd_dart_shares (run.py)
  plan = periods(since, until)              since 기본 = 첫 수급일, until 기본 = 오늘(KST)
  fetch_history(con, client, codes, plan)
    done = dart_fetch 중 000, 또는 013/no_common 이면서 settled(기한+100일 지나 받음)
    todo = codes x plan - done              (없으면 corpCode 도 받지 않고 끝)
    cmap = corp_codes(client)               GET corpCode.xml (ZIP -> XML list)
    칸마다: corp 없으면 no_corp
            get_json(stockTotqySttus.json, corp_code, bsns_year, reprt_code) -> check
            parse_shares -> (000 인데 None 이면 status = no_common)
            INSERT OR REPLACE dart_fetch ; commit (칸마다)
  finally: apply_history(con, codes)
    종목마다: 옛 dart/dart_moved 행 삭제
              best[stlm_dt] = 접수번호가 가장 늦은 000 값
              others = kiwoom 출처 주식수 행
              listed_from = (첫 수급일 > 전체 첫 수급일) ? 첫 수급일 : ""   (구간 안 상장)
              points = best 중 날짜 >= listed_from
              drop_unit_errors(points, others 값) -> keep, drop
              align_to_listing(keep, others, corporate_actions) -> (날짜, 값, dart|dart_moved), unresolved
              write.upsert_shares(행, 출처)
    commit
  reseed(con, codes)
```

`DartClient.get` 의 순서: 경로 허용 확인 → `crtfc_key` 를 쿼리에 넣은 URL → 시도마다(첫 시도 뒤 `backoff × 시도` 대기) `_spend`(상한 → 최소 간격 대기 → 회계) → 전송 → 통신 예외·5xx 면 다음 시도, 다른 비200 이면 `DartError("HTTP n")`, 200 이면 본문. 시도를 다 쓰면 `DartError("net")`.

`align_to_listing` 의 판정: 점 p 와 그 다음 실측 q(DART 또는 키움) 사이에 주식수 이벤트가 있을 때, `raw = |ln(p/q)|`, `recount = |ln(p/q) + C(q) − C(p)|`. `raw ≤ 0.02 < recount` 이면 p 는 이미 이벤트를 반영한 값이므로 그 구간 마지막 이벤트일로 옮긴다(`dart_moved`). 둘 다 0.02 를 넘으면 손대지 않고 `unresolved` 에 적는다. 뒤 점부터 본다. 키움 날짜와 겹치거나 날짜가 겹치는 점은 뺀다.

출력 표: `dart_fetch`(원장), `shares_outstanding_history`·`shares_provenance`(`dart`·`dart_moved`). stdout 은 없다(진행은 `progress` 콜백으로 stderr).

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `cmd_dart_shares` 가 `DartClient`·`periods`·`fetch_history`·`apply_history`·`DartError` 를 쓴다.
- 테스트: `tests/test_collect_dart.py`(거의 모든 함수), `tests/test_collect_transport.py`(실제 `urllib_transport` 의 User-Agent).

부르는 것: `auth.mask`, `kiwoom.CallBudgetExceeded`, `shares._c_at`·`_share_event`(함수 안 import), `write.upsert_shares`(함수 안 import), 표준 `urllib`·`zipfile`·`xml.etree`·`json`.

## 불변식·단위·경계

- 값은 `se` 가 보통주인 행의 `istc_totqy`(발행주식총수, 주)다. `합계`(우선주 섞임)와 `distb_stock_co`(유통주식수 — 자기주식 제외)는 쓰지 않는다.
- 날짜는 응답의 `stlm_dt`(그 수치의 기준일)다. 공시 접수일이 아니다 — 키움 행과 같은 "그날의 주식수" 뜻이어야 as-of 조회가 섞이지 않는다. 접수일은 `rcept_no` 로 원장에 남는다.
- 기준일이 없는 값, 0 이하 값은 쓰지 않는다. 라벨을 가릴 수 없으면 추측하지 않고 버린다.
- 같은 기준일 값이 여럿이면 접수번호가 가장 늦은 것(정정 공시 우선).
- 키움 스냅숏이 같은 날짜에 있으면 키움 값을 둔다(상장주식수 실측이 먼저).
- 구간 안에서 상장한 종목의 상장 전 값(공모 신주가 빠진 주식수)은 쓰지 않는다. 판정은 "그 종목의 첫 수급일 > sqlite 전체의 첫 수급일" 이다.
- 단위 오류는 고치지 않고 버린다(나눠서 고치지 않는다).
- 원장 확정: 000 은 바로 확정. 013·`no_common` 은 기준일 + 100일 뒤에 받은 것만 확정. 그 전의 "없음" 은 다음 실행이 다시 묻는다.
- 시간: `fetched_at` 은 UTC ISO, `settled` 는 그 날짜 부분과 분기말을 비교한다. `until` 기본값은 KST 오늘.
- 키는 URL 쿼리로 간다. 그래서 URL 을 로그·예외에 싣지 않는다(통신 예외는 클래스 이름만 남긴다).

## 오류 처리와 종료 코드

- `DartError`: 일한도(020)·키 오류(010·011·012·901)·HTTP 4xx·통신 재시도 소진. `cmd_dart_shares` 가 잡아 notes 에 마스킹해 적고 `ok=False`(종료 1). 받은 칸은 이미 커밋돼 있어 다시 돌리면 남은 칸만 묻는다.
- `CallBudgetExceeded`: 호출 상한(재시도 포함). 같은 처리.
- 재시도: 통신 오류(`OSError`·`URLError`)·HTTP 5xx 를 `retries`(2)번, 대기 `backoff × 시도`(2·4초).
- JSON 이 아닌 응답은 `{"status": "parse"}` 로 원장에 남기고 계속한다(다음 실행이 다시 묻는다).
- `ValueError`: 허용 목록 밖 경로.
- 종료코드는 이 파일이 정하지 않는다.

## 심층 리뷰

1. [Low] `drop_unit_errors` — 중앙값을 `pool[len(pool) // 2]`(짝수 개면 위쪽 중앙값)로 잡는다. 기준(키움 스냅숏)이 없고 DART 점이 둘뿐인데 하나가 ×1,000 오류면, 위쪽 중앙값이 오류 값 자체가 되어 어느 점도 버려지지 않는다. 시나리오: ka10001 이 실패해 키움 스냅숏이 없는 종목(`run._collect_prices` 가 실패로 적고 넘어간다)에 분기 두 개를 물었고 한 분기 공시가 천 주 단위로 잘못 적혔다 → 그 분기 시총 가중치가 1,000배가 된다. `MAX_PLAUSIBLE_SHARES` 는 100억 주를 넘을 때만 잡는다. 제안: 점이 둘 이하이고 기준이 없으면 두 값의 비가 `UNIT_ERROR_RATIO` 이상일 때 둘 다 버리거나 아래쪽 중앙값을 쓴다.

2. [Low] `parse_corp_codes` — 빈 ZIP 이면 `zf.namelist()[0]` 이 `IndexError` 다. `DartError` 가 아니므로 `cmd_dart_shares` 의 `except` 를 지나 트레이스백으로 끝난다(finally 의 반영은 돈다). XML 이 깨졌을 때의 `ET.ParseError` 도 같다. 제안: 둘 다 `DartError("parse", …)` 로 바꾼다.

3. [Low] `apply_history` 의 `listed_from` — "그 종목의 첫 수급일이 sqlite 전체의 첫 수급일보다 늦다" 를 구간 안 상장으로 본다. 섹터 조각으로 나중에 더 백필한 종목(상장은 오래됐는데 수집을 늦게 시작한 것)도 같은 조건에 걸려, 첫 수급일 앞의 DART 값이 버려진다. 시나리오: A 섹터를 1월부터, B 섹터를 6월부터 받으면 B 종목의 1~5월 DART 값이 공모 전 값으로 오인된다. 결과는 그 구간을 시드가 덮는 것뿐이라(정확도만 낮아진다) 낮음이다. 제안: 상장일을 `stocks` 나 `corporate_actions` 의 신규 상장 표지로 판정하거나, 첫 수급일 이전 값은 첫 수급일 이전 분기말 하나만 버린다.

4. [Low] `DartClient.get` — 통신 예외는 `OSError`·`URLError` 만 잡는다. `http.client.IncompleteRead`·`RemoteDisconnected` 중 앞의 것은 `OSError` 가 아니어서 재시도 없이 그대로 전파된다. 메시지에 URL 은 실리지 않으므로 키 노출은 없다. 제안: `http.client.HTTPException` 도 재시도 대상으로 넣는다.

5. [Info] `fetch_history` 는 칸마다 커밋한다 — 멈춘 실행도 받은 만큼 남는다. 일한도 020 이면 즉시 멈추고 다음 날 남은 칸부터 이어 받는다. 설계가 깔끔하다.

6. [Info] HTTP 429 같은 4xx 는 재시도 없이 `DartError` 로 실행을 멈춘다. DART 는 한도를 status 020 으로 주므로 현실적인 문제는 아니다.

7. [Info] `align_to_listing` 은 점마다 뒤 점·키움 점을 다시 정렬해 O(n²) 이다. 종목당 분기 수가 수십 개라 비용이 작다.

정확성 확인: `quarter_end` 는 1·2월에 앞 해 12월을, 분기말 전 날짜에 앞 분기를 돌려준다(`_month_end(y, 12)` = 12월 31일). `periods` 는 시작을 덮는 분기말부터 끝 이하 마지막 분기말까지 빠짐없이 3개월씩 나아간다. `parse_shares` 는 "추측하지 않는다" 는 docstring 대로 모르는 라벨이 하나라도 있으면 버린다. 보안: 경로는 닫힌 집합, 키는 쿼리에만 실리고 `mask(…, key)` 로 응답 본문 조각도 가린다. `__repr__` 에 키가 없다.

## 테스트 커버리지

- `tests/test_collect_dart.py` — `apply_history`, `align_to_listing`(옮김·미해결), `parse_shares`(라벨 변형), `fetch_history`(원장·건너뛰기·`no_corp`), `settled`, `periods`(`quarter_end` 간접), `parse_corp_codes`, `drop_unit_errors`, `DartClient` 속도·상한, 경로 허용 목록, `auth.mask`·`load_dart_key`, `main(["dart-shares"])` 끝까지.
- `tests/test_collect_transport.py` — 실제 전송의 User-Agent.

빈 곳: 기준 없는 두 점 단위 오류(1번), 빈 ZIP·깨진 XML(2번), 나중에 수집을 시작한 오래된 종목의 `listed_from`(3번), `http.client` 예외(4번).

## 개선 제안

1. 점이 적을 때의 단위 오류 판정을 보강한다(1번).
2. corpCode 파싱 실패를 `DartError` 로 바꾼다(2번).
3. 상장 전 판정을 수집 시작일이 아닌 상장 정보로 한다(3번).
4. `http.client.HTTPException` 을 재시도 대상에 넣는다(4번).
