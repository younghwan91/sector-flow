# scripts/krx_truth.py

역할 — 리포트의 시장 합계 순매수 금액(순매매 **수량 × 종가** 근사, `supply_demand` 에 있는 종목만의 합)을 외부 공표치에 대어 시장 × 주체 상대 오차를 재는 **내부 대조 전용** 모듈이다. 기본 소스는 네이버 시장값(개인·외국인·기관 셋, 억)이고 KRX 원표와 같은지 확인하지 못했다. KRX 표(`source=krx`)는 받는 코드만 남아 있다(익명 조회가 로그인 장벽으로 거부됨). 결과는 페이로드 `today.krx_truth` 에 **오차 % 와 부호 반대 표지만** 싣고, 공표 수치 원본은 리포트 폴더의 사이드카 `krx_truth.json` 에만 둔다(웹 허용 목록 밖). **기본 꺼짐**이다 — 약관 확인과 소유자 승인 전에는 크론이 부르지 않는다(`KR_QUANT_KRX_TRUTH=1` 을 크론 줄에 넣지 않는다). 어떤 실패도 예외가 아니라 `{"status": "skip"}` 블록으로 남아 리포트를 깨지 않고, 검증기가 연속 SKIP 을 세어 3회째부터 경고한다.

## 공개 인터페이스

CLI(`main(argv=None) -> int`):

| 옵션 | 뜻 |
|---|---|
| `--payload PATH`(필수) | 리포트 `payload.json` — `today.krx_truth` 를 채운다 |
| `--fetch` | 캐시가 없으면 공표치를 받는다(이 실행에 한해 `KR_QUANT_KRX_TRUTH=1`) |
| `--out DIR` | 결과(`payload.json`·`krx_truth.json`)를 이 폴더에 쓴다. 게시된 리포트를 볼 때 쓴다 |

상수: `EOK = 1e8`(원 → 억), `KRX_URL`, `KRX_BLD`, `NAVER_URL`, `USER_AGENT`(연락처 없는 고정 문자열), `REFERER`, `REQUEST_PAUSE_S = 2.0`, `MAX_BYTES = 2_000_000`, `NAVER_TIMEOUT_S = 10.0`, `NAVER_RETRY_PAUSE_S = 1.0`, `NAVER_PAUSE_S = 0.5`, `MKT_IDS`, `NAVER_INDEX`, `NAVER_KEYS`, `SOURCE_LABEL`, `ACTOR_ROWS`, `ACTOR_KO`, `INST_SUB`, `GAP_MIN_TV_SHARE = 0.002`(분모 게이트), `KRX_GAP_WARN = 5.0`(%), `SOURCES`.

예외: `KrxFetchError(RuntimeError)` — 공표치를 못 받았다(호출 쪽에서 SKIP).

함수:

- 받기: `fetch_market(mkt_id, date, *, timeout=30.0)`(KRX POST), `_parse_body(body)`, `fetch_naver(index, date, *, timeout, opener, retry_pause)`(네이버 GET, 망 오류만 1회 재시도), `_parse_naver(body, date)`, `_won`, `_signed`, `_actor_won(rows, actor)`.
- `fetch_official(date, markets, *, source="naver", fetch=None, pause=None) -> dict` — 두 시장의 공표 순매수[억]와 원시 행[원].
- `compare(today, official) -> dict` — 페이로드 시장 합계와 공표치의 오차 블록(공표 수치는 싣지 않음).
- `attach(payload, build_dir, root, *, env, fetch, pause, now) -> dict | None` — 켜져 있으면 `payload["today"]["krx_truth"]` 를 채운다. 모든 예외를 SKIP 블록으로 바꾼다.
- `_stale(cached, date, now)`, `_attach(...)`, `_skip(reason)`, `_say(block)`, `_now_kst()`, `_root_of(payload_path)`.

## 데이터 흐름

입력:

- 페이로드: `today.date`, `today.market[시장].net[주체].v`(억), `today.market[시장].tv`(그날 거래대금, 억), 최상위 `markets`.
- 캐시: `<root>/<기준일>/krx_truth.json`(`date`·`fetched_at`·`source`·`markets[시장][주체]`(억)·`rows[시장][행]`(원)).
- 환경: `KR_QUANT_KRX_TRUTH`(정확히 `"1"` 일 때만 받기), `KR_QUANT_KRX_TRUTH_SOURCE`(`naver`/`krx`).
- HTTP: 네이버 `GET m.stock.naver.com/api/index/{KOSPI,KOSDAQ}/trend?bizdate=YYYYMMDD` → `personalValue`·`foreignValue`·`institutionalValue`(억, 부호·쉼표 문자열)·`bizdate`. KRX `POST data.krx.co.kr/…/getJsonData.cmd`(`bld=MDCSTAT02201`) → `output[].INVST_TP_NM`·`NETBID_TRDVAL`(원).

처리:

```
_attach
  date = today.date, cache = root/date/krx_truth.json
  켜짐 = (KR_QUANT_KRX_TRUTH == "1") 또는 캐시 파일 있음 -> 아니면 None(흔적 없음)
  캐시 읽기 -> date 가 같고 markets 가 있으면 official
  refresh = 캐시 있음 and 켜짐 and _stale(캐시를 기준일 당일 이전에 받았고 지금은 기준일 뒤)
  (official 없음 or refresh) and 켜짐
     fetch_official(date, markets, source)
        시장마다 fetch(code, date) -> 행[원] -> _actor_won -> 억(소수 2)
        시장 사이 pause
     실패 -> reason(다시 받기 실패면 캐시 유지)
  official 있음 -> compare(today, official) -> build_dir/krx_truth.json 쓰기
  없음 -> skip 블록
  today.krx_truth = 블록, _say(빌드 로그)

compare
  시장마다 gate = GAP_MIN_TV_SHARE x tv
  주체마다 err += |v - o|, den += |o|
     gap_pct = |v-o|/|o| x 100  (|o| >= gate 일 때만)
     flip = 부호 반대 and max(|o|,|v|) >= gate
  total_pct = err/den x 100 (den >= gate 일 때만), hot = total_pct > 5.0
```

출력: 페이로드 `today.krx_truth`(`status`·`source`·`label`·`date`·`fetched_at`·`min_tv_share`·`warn`·`markets[시장]{주체: {gap_pct, flip} | null, total_pct, hot}`), 사이드카 `krx_truth.json`, stdout/stderr 대조 줄. CLI 는 `payload.json` 을 임시 파일 + `os.replace` 로 갱신한다.

## 호출 관계

- 페이로드 빌드 쪽에서 `attach` 를 부른다는 것은 이 모듈의 계약(`build_dir`·`root`·`today.krx_truth`)과 `_root_of` 독스트링(`sector_flow.reports_root` 와 같은 규칙)이 말한다. 이 리뷰는 셸·검색 도구 없이 읽기만 해 `scripts/sector_flow.py` 안의 정확한 호출 줄은 확인하지 못했다(파일 머리의 import 목록에는 없어 지연 import 로 보인다).
- `scripts/verify_report.py` — `_vt_krx_truth` 가 producer 를 부르지 않고 사이드카의 원시 공표 행에서 오차를 다시 센다(`tests/test_krx_truth.py` 머리말). 연속 SKIP 을 세어 `VERIFY.txt` 에 `[WARN] 네이버 대조 연속 SKIP` 을 남기고, `scripts/freshness_check.py` 의 `check_published_truth` 가 그 줄을 75 로 올린다.
- `scripts/digest.py` — `today.krx_truth` 의 `hot` 시장을 경고 줄로 옮긴다(`basis.truth_gap_label`).
- 운영 문구: `_say` 의 줄은 `docs/runbook.md` 와 짝이다(`tests/test_runbook.py`).
- 시험: `tests/test_krx_truth.py`(네트워크 없이 기록 모양의 합성 응답으로).
- 이 파일이 부르는 것: 표준 라이브러리(`urllib`·`json`)뿐이다.

## 불변식·단위·경계

- 단위: 페이로드 금액·거래대금은 억, 공표 행은 원, 오차는 %. `EOK` 는 `sector_flow.EOK` 와 같은 정의의 독립 사본이다.
- 분모 게이트: 주체 칸 오차는 `|공표| ≥ 0.2% × 그날 거래대금` 일 때만 낸다. 0 근처 순매수의 상대 오차는 숫자가 아니라 잡음이다. 그런 날의 큰 차이는 시장 합계(`total_pct` = Σ|오차| ÷ Σ|공표|)가 잡는다. `tv` 가 없으면 어떤 % 도 내지 않는다.
- 네이버 소스는 기타법인이 없어 `etc` 칸은 `null` 이고 `total_pct` 는 세 주체로 잰다. KRX 소스는 넷이다. 외국인은 KRX 에서 `외국인`·`기타외국인` 합이다.
- 공표 수치·절대 차이는 페이로드에 싣지 않는다. 다만 화면 금액과 오차 % 로 주체 칸마다 후보 둘까지 되짚을 수 있다 — 그래서 비공개 리포트 밖으로 내지 않는다.
- 기본 꺼짐: `KR_QUANT_KRX_TRUTH` 가 정확히 `"1"` 이 아니면 받지 않는다(`0` 이 켜면 안 된다). 캐시가 있으면 받지 않고도 블록을 만든다.
- 빈도: 기준일당 시장별 최대 2회(저녁 게시·다음날 확정). 망 오류는 시장마다 1회 재시도. 4xx 는 다시 묻지 않는다.
- 날짜: `fetched_at`·지금은 KST ISO 문자열로 비교한다(머신 시간대 무관). 네이버가 다른 `bizdate` 를 주면 거절한다. 값이 전부 0 이면 공표 전·휴장으로 거절한다.
- 응답 크기 상한 2MB.

## 오류 처리와 종료 코드

| 상황 | 결과 |
|---|---|
| 받기 실패(HTTP·망·로그인 장벽·형식·공표 전·다른 날) | `KrxFetchError` → `_attach` 가 reason 으로 받아 SKIP 블록(캐시가 있으면 캐시 유지) |
| 그 밖의 예외(이 모듈의 버그 포함) | `attach` 가 받아 `내부 오류` SKIP 블록, stderr 한 줄 |
| 사이드카 쓰기 실패 | stderr 한 줄, 블록은 그대로 |
| CLI 정상 | 0(꺼져 있으면 안내 후 0) |
| CLI 에서 게시된 폴더를 `--out` 없이 | 2 |
| CLI 에서 payload 읽기·쓰기 실패 | 예외(1) |

## 심층 리뷰

1. **[Low] `_root_of` — 링크 경로를 풀지 않아 게시본 캐시를 못 찾는다.** `main` 은 게시본 보호 검사에 `realpath` 를 쓰지만 `_root_of(os.path.abspath(a.payload))` 는 `abspath` 를 쓴다. `--payload reports/latest/payload.json --out <임시>` 로 부르면 폴더 이름이 `latest` 라 루트가 `None` 이 되고, 게시본 옆의 `krx_truth.json` 캐시를 보지 않는다. `--fetch` 없이는 "켜져 있지 않다" 로 끝나고, `--fetch` 를 주면 캐시가 있는데도 네이버를 다시 부른다(빈도 상한을 넘는 호출). 제안: `_root_of(os.path.realpath(a.payload))`.

2. **[Low] `main` — 임시 파일 이름이 고정이다.** `path + ".tmp"` 라 같은 `--out` 에 두 실행이 겹치면 서로의 임시 파일을 덮는다. 손 실행 전용이라 위험은 낮다. 제안: pid 접미를 붙인다.

3. **[Info] 캐시가 "켜짐" 을 대신한다.** 캐시가 있으면 `KR_QUANT_KRX_TRUTH` 없이도 블록을 만들고 사이드카를 `build_dir` 로 복사하므로, 한 번 받은 기준일은 다시 만들 때마다 계속 대조가 실린다. 설계(머리말의 켜짐 정의)대로다. 승인을 거둘 때는 그 기준일 폴더들의 `krx_truth.json` 도 지워야 완전히 꺼진다 — 운영 문서에 그 절차가 있어야 한다.

4. **[Info] 소스별 `total_pct` 의 분모가 다르다.** 네이버는 3주체, KRX 는 4주체 합이다. 블록의 `label` 이 소스를 밝히므로 같은 소스 안의 비교에는 문제가 없지만, 소스를 바꾼 전후의 오차 % 를 이어 보면 안 된다.

5. **[Info] `_stale` 와 옛 사이드카.** `fetched_at` 이 없는 옛 사이드카는 빈 문자열이 늘 기준일 이하라 켜진 동안 한 번 다시 받는다. 받은 뒤의 사이드카에는 `fetched_at` 이 있으므로 한 번으로 끝난다.

6. **[Info] 오류 문구에 원문 조각이 들어간다.** KRX HTTP 오류는 본문 앞 40자, 망 오류는 예외 문자열을 reason 에 싣는다. 공개 주소와 서버 응답이라 비밀은 없고, 블록은 비공개 페이로드에만 간다.

네트워크 예절: 고정 UA(연락처 없음), 시장 사이 간격, 응답 크기 상한, 망 오류 1회 재시도만 — 깨끗하다. 실패 격리: `attach` 가 모든 예외를 받아 리포트를 깨지 않는다 — 깨끗하다. 기본 꺼짐 계약(`== "1"`)도 코드와 일치한다.

## 테스트 커버리지

`tests/test_krx_truth.py` 가 네트워크 없이 기록 모양의 합성 응답으로 이 모듈과 `scripts/verify_report.py` 의 `_vt_krx_truth` 를 함께 본다. 머리말에 따르면 검증기가 producer 를 부르지 않고 원시 공표 행에서 오차를 다시 세는지, 블록을 틀리게 바꾸면 빨개지는지, 모든 실패 경로가 SKIP 인지 본다. 이 리뷰는 시험 파일의 머리 부분만 읽었다.

확인하지 못한 경우: `--payload` 가 `latest` 경로일 때의 캐시 찾기(심층 리뷰 1).

## 개선 제안

1. `_root_of` 에 `realpath` 를 넘긴다.
2. CLI 임시 파일에 pid 접미를 붙인다.
3. 승인을 거둘 때의 정리 절차(기준일 폴더의 사이드카 삭제)를 운영 문서에 적는다.
4. 빌드 쪽 호출 위치를 이 파일 머리말에 명시해 호출 관계를 문서로 남긴다.
