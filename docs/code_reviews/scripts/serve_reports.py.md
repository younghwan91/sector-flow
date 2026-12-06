# scripts/serve_reports.py

역할 — 일일 리포트 폴더를 읽기 전용 웹으로 여는 작은 HTTP 서버다. 표준 라이브러리만 쓴다(`ThreadingHTTPServer`). 기준일 폴더(`reports/<기준일>/`)의 허용 목록 파일(`numbers.html`·`viewer.html`·`map.html`·`map.png`·`map_wide.png`·`trust.html`·`digest.md`·`digest.png`·`VERIFY.txt`·`VERIFY_FAILED.txt`·`INCOMPLETE.txt`·`FINAL.txt`·`REBUILT.txt`)과 문서 사본(`validation/*.md`)만 내보내고, `payload.json`·`cron.log`·짓는 중인 `*.building.*` 폴더·원장은 보이지 않는다. `/` 는 기준일 목록(확정/잠정·검증 결과·수집 미완·재구성 표시), `/latest/…` 는 `latest` 링크가 가리키는 기준일로 302, `/healthz` 는 "보여 줄 수 있나" 를 본다. 크론(`scripts/serve.sh`, 5분마다)이 Tailscale 주소에만 묶어 띄우고, 이 파일이 바뀌면(배포) 스스로 끝나 다음 크론이 새 코드로 다시 띄운다.

## 공개 인터페이스

CLI(`main(argv=None) -> int`):

| 옵션 | 뜻 |
|---|---|
| `--root PATH` | 기준일 폴더들의 부모(기본 `<REPO>/reports`) 또는 리포트 한 벌(`sector-flow-demo --out` 결과) |
| `--host ADDR` | 묶을 주소(기본 `127.0.0.1`) |
| `--port N` | 포트(기본 8765) |
| `--soft-fail 이유` | 띄우지 않고 기동 실패만 센다(`scripts/serve.sh` 가 쓴다) |

상수: `REPO`, `DATE_RE`, `FILES`(파일 → Content-Type 허용 목록), `DOCS_DIR = "validation"`, `DOC_RE = ^\w[\w.\-]*\.md$`, `DOC_TYPE`, `PAGES`, `EXTRAS`, `STALE_DAYS = 4`, `SWAP_RETRY = (0.1, 0.3, 0.6)`(초), `SOFT_FAIL_ALERT_EVERY = 12`, `INDEX_TITLE`, `INDEX_LEGEND`, 내부 `_GZ`·`_GZ_LOCK`(압축 캐시).

함수:

- `_file_type(rest) -> str | None` — 기준일 폴더 안 경로 조각의 Content-Type, 허용 목록 밖이면 `None`(404).
- `report_dates(root) -> list[str]` — 날짜 이름 폴더, 늦은 순.
- `latest_problem(root) -> str | None` — `latest` 가 두 화면이 있는 폴더를 가리키나. 리포트가 하나도 없는 새 루트는 문제가 아니다.
- `latest_date(root) -> str | None` — `latest` 의 기준일, 없거나 이상하면 `numbers.html` 이 있는 가장 늦은 폴더.
- `rebuilt_field(path, key)`, `day_tags(root, d) -> list[str]`, `_demo_notice(root, day)`, `index_html(root, today=None) -> str`.
- `_gzip(path, st) -> bytes` — (경로, mtime_ns, 크기) 키의 압축 캐시.
- `soft_fail(root, msg) -> int` — `<root>/.serve.misses` 의 연속 횟수를 1 올리고, 12의 배수일 때만 1.
- `class Handler(BaseHTTPRequestHandler)` — `root`, `timeout = 30`, `do_GET`·`do_HEAD`·`_healthz`·`_not_modified_since`, 접속 기록 끔(`log_message`), 오류만 stderr(`log_error`).
- `_exit_when_redeployed(server, interval=60.0)` — 이 파일의 mtime 이 바뀌거나 사라지면 `server.shutdown()`.
- `single_report_root(path) -> str` — 리포트 한 벌을 받으면 임시 폴더에 `<기준일>`·`latest` 링크를 만들어 그 폴더를 루트로 쓴다.

HTTP 경로:

| 경로 | 응답 |
|---|---|
| `/`, `/index.html` | 목록 HTML(`no-cache`) |
| `/healthz` | 200 `ok` 또는 503 `unhealthy — 이유` |
| `/latest`, `/latest/<허용 파일>` | 302 → `/<기준일>/…`(`no-store`) |
| `/<기준일>` | 302 → `numbers.html`, 리포트가 없고 `INCOMPLETE.txt` 가 있으면 그쪽 |
| `/<기준일>/<허용 파일>`, `/<기준일>/validation/<이름>.md` | 200(텍스트는 gzip 가능, ETag·Last-Modified, `no-cache`) 또는 304 |
| 그 밖 | 404 |

## 데이터 흐름

입력: `--root` 아래 `<기준일>/` 폴더들과 그 안의 허용 파일, `latest` 링크, `DEMO.txt`(합성 데모 표시), `REBUILT.txt` 의 `finalize:` 줄, 한 벌 모드에서는 `payload.json` 의 `dates[-1]`. HTTP 요청 헤더 `Accept-Encoding`·`If-None-Match`·`If-Modified-Since`.

처리:

```
main
  --soft-fail 이면 soft_fail(root) 반환
  single_report_root(root)      -> 필요하면 임시 루트
  ThreadingHTTPServer 묶기      -> EADDRINUSE/EADDRNOTAVAIL 이면 soft_fail
  root/.serve.misses 지우기, root/.serve.pid 쓰기
  SIGTERM -> 다른 스레드에서 shutdown (0 으로 끝남)
  _exit_when_redeployed 스레드
  serve_forever

do_GET(path)
  ?·# 떼기
  /healthz -> listdir, index_html, latest_problem
  / -> index_html
  /latest/... -> latest_date -> 302
  /<날짜> -> 302
  /<날짜>/<rest> -> _file_type(rest) -> 없으면 404
      os.stat 재시도(SWAP_RETRY, 폴더째 없을 때만)
      ETag = mtime_ns-size(-gz)
      304 판정 -> gzip(텍스트이고 gzip 허용) 또는 원본 바이트 -> 200
```

출력: HTTP 응답, `<root>/.serve.pid`·`.serve.misses`(쓰기·지우기), stdout 기동 줄, stderr 오류·재배포 줄. 접속 기록은 남기지 않는다.

## 호출 관계

호출하는 쪽:

- `scripts/serve.sh` — `--soft-fail` 로 기동 실패를 세고, 정상일 때 `exec flock -w 10 -E 0 "$LOCK" python3 … --root "$REPO/reports" --host "$HOST" --port "$PORT"`. 크론 `deploy/crontab.simnode` 의 5분 줄이 `scripts/cron_run.sh` 로 감싸 부른다(`SECTOR_FLOW_KILL_STREAK`).
- `scripts/trust_page.py` — `DOCS_DIR` 을 같은 값으로 들고, 시험이 이 서버를 띄워 문서 링크가 열리는지 본다.
- README Quick start 와 `sector-flow-demo` 안내 — `serve_reports.py --root <데모 폴더>`(시험이 문구를 대조한다).
- 시험: `tests/test_serve_reports.py`(서버·`serve.sh`), `tests/test_trust_page.py`(상태 표기 대조·문서 링크).

이 파일이 부르는 것: 표준 라이브러리뿐이다(`http.server`·`gzip`·`email.utils` 등). 다른 레포 모듈을 import 하지 않는다.

## 불변식·단위·경계

- 경로는 `/` 로 나눈 조각만 본다. 첫 조각은 `DATE_RE`, 나머지는 `_file_type` 의 허용 목록이어야 한다. URL 디코딩을 하지 않으므로 `%2e%2e` 는 글자 그대로라 어떤 파일과도 맞지 않는다. `..` 은 허용 목록에 없어 404 다.
- `DOC_RE` 는 글자로 시작하는 한 조각의 `.md` 만 받는다(하위 폴더 불가).
- 바꿔 끼우기 틈: 폴더가 통째로 없을 때만 0.1·0.3·0.6초를 기다린다. 폴더가 있는데 파일이 없으면 바로 404 다.
- ETag 는 압축본과 원본이 다르다(`-gz` 접미). `Vary: Accept-Encoding`.
- `If-Modified-Since` 는 `If-None-Match` 가 없을 때만 쓰고 초 단위로 비교한다.
- 목록의 "N일 지난 리포트" 문턱은 `STALE_DAYS = 4`(화면·페이지와 같은 값). 합성 데모면 띄우지 않는다.
- 상태 표기 규칙(확정·확정 미확인·확정 기록 없음·잠정·재구성)은 `scripts/trust_page.py` 의 `scan_day` 와 같은 말을 해야 한다.
- 날짜·시각: 목록의 오늘은 `date.today()`(머신 로컬). 운영 머신이 KST 라는 전제다.

## 오류 처리와 종료 코드

| 상황 | 결과 |
|---|---|
| 정상 종료·SIGTERM·Ctrl-C | 0 |
| 이 파일이 바뀌거나 사라짐 | `shutdown` → 0(다음 크론이 다시 띄움) |
| 포트 점유·주소 없음 | `soft_fail` — 0, 연속 12의 배수일 때만 1 |
| `--soft-fail` | 위와 같은 규칙 |
| 그 밖의 바인드 오류 | 예외 그대로(1) |
| 한 벌 루트인데 기준일을 못 읽음 | `SystemExit`(1) 과 안내 |
| `/healthz` 안의 어떤 예외 | 503, 본문에 예외 종류와 문구 |
| 요청 처리 중 예외(아래 리뷰 3·4) | `BaseHTTPRequestHandler` 가 연결을 끊고 stderr 에 트레이스백 |

## 심층 리뷰

1. **[Medium] `main` — 어느 인스턴스든 `.serve.pid` 를 쓰고 `.serve.misses` 를 지운다.** 서버는 뜨자마자 `<root>/.serve.pid` 에 자기 pid 를 쓴다. 이 파일은 `scripts/serve.sh` 가 "떠 있는데 대답 없는 서버" 를 끌 대상을 고르는 유일한 근거다. 운영 체크아웃에서 손으로 기본값(`--root` 생략 = 운영 `reports`, 기본 `127.0.0.1:8765`)으로 두 번째 서버를 띄우면 Tailscale 주소의 크론 서버와 주소가 달라 바인드에 성공하고 pid 파일을 덮는다. 그 뒤 크론 서버가 멈추면 `serve.sh` 는 명령줄에 `serve_reports.py` 가 있는 손 서버를 끄고, 멈춘 서버는 잠금을 쥔 채 남아 `exec flock -w 10 -E 0` 이 0 으로 끝난다 — 그 주기에는 재기동도 실패 알림도 없다. 다음 주기부터는 pid 가 죽은 번호라 `--soft-fail` 로 세어 1시간 뒤에야 알린다. 같은 인스턴스가 `.serve.misses` 도 지워 실패 연속 횟수가 리셋된다. 제안: pid 파일 쓰기를 명시적 옵션(`--pidfile`, `serve.sh` 만 넘김)으로 바꾸거나, pid 파일에 host:port 를 함께 적고 `serve.sh` 가 대조한다.

2. **[Low] `_gzip` — 상한 없는 압축 캐시.** `_GZ` 는 경로를 키로 압축 본문을 들고 있고 지우는 길이 없다. 같은 파일을 다시 만들면 덮어쓰지만, 기준일이 쌓일수록 한 번이라도 요청된 모든 텍스트 파일의 압축본이 남는다. 수치표는 수 MB(압축 후 약 10분의 1)이고 서버는 이 파일이 바뀔 때만 다시 뜨므로, 오래 도는 동안 수십~수백 MB 까지 자랄 수 있다. 제안: `OrderedDict` 로 개수·바이트 상한을 둔 LRU.

3. **[Low] `do_GET` — `stat` 과 `open` 사이의 바꿔 끼우기.** 재시도는 `os.stat` 에만 걸린다. `stat` 이 성공한 뒤 배치가 `mv "$DEST" "$OLD"; mv "$BUILD" "$DEST"` 를 하면 `open(full)`(또는 `_gzip` 안의 `open`)이 `FileNotFoundError` 를 내고, 처리기가 이를 받지 않아 연결이 끊기고 stderr 에 트레이스백이 찍힌다. 틈이 짧아 드물지만 3MB 파일 읽기가 겹치면 생긴다. 제안: 열기까지 재시도 루프 안에 넣고, 끝내 못 열면 404(또는 503)로 답한다.

4. **[Low] `index_html` — 날짜 꼴이지만 없는 날짜.** `report_dates` 는 정규식만 보므로 `2026-13-40` 같은 폴더도 고른다. 그것이 가장 늦은 폴더로 뽑히면(`latest` 링크가 없을 때) `date.fromisoformat(latest)` 가 `ValueError` 를 내 목록이 끊기고 `/healthz` 가 503 이 되어 `serve.sh` 가 5분마다 재시작한다. 손으로 만든 폴더에서만 생긴다. 제안: `report_dates` 에서 `date.fromisoformat` 로 걸러 낸다.

5. **[Info] `/healthz` 의 대기.** `latest_problem` 과 `index_html` 안의 `latest_date` 가 각각 최대 1.0초(0.1+0.3+0.6)를 잔다. 최악 약 2초로 `serve.sh` 의 curl 5초 상한 안이다.

6. **[Info] 조건부 요청.** `If-None-Match` 는 정확히 같은 문자열만 비교한다(여러 ETag·`W/` 접두는 처리하지 않음). 브라우저 재검증에는 충분하다.

7. **[Info] 스레드 수.** `ThreadingHTTPServer` 는 요청마다 스레드를 만들고 상한이 없다. `timeout = 30` 이 빈 연결을 끊는다. Tailscale 안의 비공개 웹이라 수용할 만하다.

보안: 허용 목록과 조각 단위 경로 검사로 탐색 공격 경로가 없다(시험이 `..`·`%2e%2e`·짓는 폴더·`latest/..` 를 본다). 목록 HTML 에 들어가는 날짜는 정규식을 통과한 값이고 데모 문구는 `html.escape` 를 거친다. 응답에 `X-Content-Type-Options: nosniff`·`Referrer-Policy: no-referrer` 를 단다 — 깨끗하다.

## 테스트 커버리지

`tests/test_serve_reports.py` 가 서버를 실제로 띄워 HTTP 로 두드린다:

- 허용 목록 밖 경로(payload·cron.log·탐색·짓는 폴더·인코딩된 `..`)가 302/404 이고 본문에 로그가 새지 않음.
- `/healthz` 가 루트 소실·목록 예외·끊긴/빈 `latest`·링크 없음(리포트 유무에 따라)을 가름.
- 한 벌 루트, 부모 루트, 기준일 못 읽는 한 벌 거절.
- `/latest` 302, gzip·ETag·304, HEAD, 목록 표기(최신·검증 실패·수집 미완·확정/잠정·재구성·확정 미확인·확정 기록 없음), 오래된 리포트 경고, 합성 데모 표지, 폰 폭.
- 다이제스트·문서 사본 허용과 그 곁의 거절, 부속 산출물 단추가 있을 때만.
- 바꿔 끼우기 틈의 404 방지, 압축본·원본 ETag 차이, 포트 점유 soft-fail, SIGTERM 0 종료, 연결 상한.
- `serve.sh` 의 Tailscale 없음·멈춘 서버 재시작·503 사유 알림·알림 박자·건강한 서버 유지.

빈 곳:

- `_GZ` 의 크기 상한(없음)과 `_exit_when_redeployed`.
- `stat` 뒤 `open` 실패(심층 리뷰 3), 잘못된 날짜 폴더(심층 리뷰 4).
- 두 번째 인스턴스가 `.serve.pid` 를 덮는 경우(심층 리뷰 1).

## 개선 제안

1. `.serve.pid` 쓰기를 `serve.sh` 가 띄운 인스턴스로 한정하고, 대상 확인에 host:port 를 더한다.
2. 압축 캐시에 LRU 상한을 둔다.
3. 파일 열기까지 바꿔 끼우기 재시도로 감싸고 실패를 404/503 으로 답한다.
4. `report_dates` 가 실제 날짜만 고르게 한다.
5. 상태 표기 규칙을 `scripts/trust_page.py` 와 한 벌로 묶는 공용(표준 라이브러리) 함수를 검토한다.
