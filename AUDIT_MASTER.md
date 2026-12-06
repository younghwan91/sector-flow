# 정적 코드 감사 — AUDIT_MASTER

기준 커밋 `d888ebe`(2026-12-06 main). 줄 번호는 이 커밋 기준이다 — 코드가 움직이면 어긋난다.
방법: 실행 없이 읽기만 했다(테스트·린터·인터프리터를 돌리지 않았다). 버그·보안(A), 성능·데드 코드(B) 두 갈래로 따로 읽고,
여기서 합치며 인용 줄을 다시 대조했다. `CLAUDE.md` 가 적은 의도적 설계(수량 단위, 종료코드 75, 표준 라이브러리만 쓰는 TUI,
독립 사본 `src/sectorflow/storage.py`, CLI 의 표준 출력)는 결함으로 세지 않았다.

**요약.** Critical 0 · High 3 · Medium 4 · Low 17 · Info 1. 코드는 성숙했고 방어가 두껍다(아래 "깨끗했던 곳").
가장 무거운 셋은 BYO 수집기의 잘린 종목 처리(데이터 공백이 영구로 남는다), 공개 레포의 키 파일 무시 규칙 누락,
늘 통과하는 검증 검사 하나(리포트 자기 검증 D 층 ④)다. H-3 은 파일별 심층 리뷰 작업에서 나와 여기서 다시 대조했다.

---

## 1. 치명적 버그·엣지 케이스

### H-1 [High] 잘린 종목을 완료로 표시해 빠진 구간을 다시 받지 않는다
`src/sectorflow/collect/run.py:382-393`(backfill), `src/sectorflow/collect/run.py:479-486`(daily)

```python
if first > fetch.iso(oldest):
    if info.get("more"):
        failed.append([code, broker.flow_label, f"잘림: ..."])
...
write.mark_done(con, code, asof, run_id)   # 잘렸어도 실행된다
con.commit()
```

- **시나리오.** 어댑터의 쪽당 행 수가 가정보다 적으면(한국투자 `PAGE_ROWS_GUESS=30`, 미검증) 쪽 상한에서 멈추고 `info["more"]` 가 참이다.
  받은 부분은 커밋되고 `collect_done` 에 오른다. `backfill --resume` 은 그 종목을 건너뛴다. `daily` 에서는 `max(date)` 가 끝날이라 그 종목이 더는
  stale 이 아니어서, `[since, first)` 구간이 **영구히** 빈다. 실패 목록에는 한 줄 남지만 지도는 그 섹터를 조용히 덜 센다.
- **수정.** 잘림을 종목 단위 실패로 올려 롤백·재시도되게 한다. 기존 `except Exception` 이 이미 롤백하고 실패를 적는다.

```diff
@@ cmd_backfill
                 if first > fetch.iso(oldest):
                     if info.get("more"):
-                        # 서버는 더 있다는데 쪽 상한에서 멈췄다 — 신규 상장과 구분해 실패로 센다.
-                        failed.append([code, broker.flow_label,
-                                       f"잘림: {info.get('pages')}쪽에서 멈춰 {first} 앞을 못 받았다"])
+                        # 서버는 더 있다는데 쪽 상한에서 멈췄다 — 저장·완료 표시 없이 실패로 올린다(--resume 이 다시 받는다).
+                        raise fetch.TruncatedResponse(f"잘림: {info.get('pages')}쪽에서 멈춰 {first} 앞을 못 받았다")
                     else:
@@ cmd_daily
                 n_sd, first, info = collect_flows(broker, con, code, since, end, days=_gap_days(since, end) + 1)
-                add("supply_demand", n_sd)
                 if first > since and info.get("more"):
-                    failed.append([code, broker.flow_label, f"잘림: {info.get('pages')}쪽에서 멈춰 {first} 앞을 못 받았다"])
+                    raise fetch.TruncatedResponse(f"잘림: {info.get('pages')}쪽에서 멈춰 {first} 앞을 못 받았다")
+                add("supply_demand", n_sd)
```

### H-3 [High] 리포트 자기 검증 D 층 ④ "창이 다르면 값도 다른가" 가 아무것도 비교하지 않는다
`scripts/verify_report.py:862-875`

```python
keys = sorted(D["blocks"])            # "120|…", "20|…", "5|…", "60|…" — 창 하나에 시장 셋
for i in range(len(keys) - 1):
    a, b = D["blocks"][keys[i]], D["blocks"][keys[i + 1]]
    if keys[i].split("|")[1] != keys[i + 1].split("|")[1]:
        continue                      # 이웃한 두 키는 늘 시장이 달라 여기서 빠진다
```

- **시나리오.** 블록 키는 `창|시장`(`scripts/sector_numbers.py:473`)이고 창마다 시장이 셋이다. 사전순으로 놓으면 이웃한 두 키는 언제나 시장이 다르므로
  비교가 한 번도 일어나지 않고 검사는 늘 OK 다. 창 인자가 계산에 닿지 않는 버그(이 검사가 막으려던 부류, 민감도 격자 사례)가 생겨도 배치는 통과한다.
  이 레포의 원칙("늘 PASS 하는 하네스는 장식이다")에 비추면 지켜야 할 검사가 죽어 있는 상태다.
- **수정.** 시장별로 묶고 창을 숫자 순으로 놓아 이웃한 창끼리 비교한다. 자료 길이가 큰 창보다 짧으면 두 창이 같은 날들을 세어 같아도 버그가 아니므로 건너뛴다.

```diff
-    keys = sorted(D["blocks"])
-    same = []
-    for i in range(len(keys) - 1):
-        a, b = D["blocks"][keys[i]], D["blocks"][keys[i + 1]]
-        if keys[i].split("|")[1] != keys[i + 1].split("|")[1]:
-            continue
-        va = [r.get("inst") for r in a["rows"]]
-        vb = [r.get("inst") for r in b["rows"]]
-        if va == vb:
-            same.append(f"{keys[i]} == {keys[i+1]}")
+    same = window_blocks_identical(D["blocks"], len(P.get("dates") or []))
```

```python
def window_blocks_identical(blocks: dict, n_dates: int) -> list[str]:
    by_mkt: dict = {}
    for k in blocks:
        w, _, m = k.partition("|")
        if w.isdigit():
            by_mkt.setdefault(m, []).append((int(w), k))
    same = []
    for ks in by_mkt.values():
        ks.sort()
        for (_wa, ka), (wb, kb) in zip(ks, ks[1:]):
            if wb >= n_dates:
                continue
            va = [r.get("inst") for r in blocks[ka].get("rows") or []]
            vb = [r.get("inst") for r in blocks[kb].get("rows") or []]
            if any(v for v in va) and va == vb:
                same.append(f"{ka} == {kb}")
    return same
```

### M-1 [Medium] 키움·증권사 HTTP 전송에 네트워크 오류 재시도가 없다
`src/sectorflow/collect/kiwoom.py:92-96`, `src/sectorflow/collect/kiwoom.py:225`, `src/sectorflow/collect/brokers/http.py:62-66`, `src/sectorflow/collect/brokers/http.py:167`

`urlopen` 은 `HTTPError` 만 잡는다. `URLError`·타임아웃·연결 재설정은 바로 올라가고, 재시도 고리는 429·return_code 5 만 다룬다(DART 는 네트워크 오류도 재시도한다).
몇 시간 걸리는 전 시장 수집에서 1초 끊김이 종목 하나를 잃고, 2분 끊김은 실패율 상한(`MAX_FAIL_RATE`)을 넘겨 실행 전체를 `ok=False` 로 만든다.
토큰 발급 중이면 트레이스백으로 죽는다.

```diff
@@ KiwoomRest.request
-            status, rh, data = self._transport(self.base_url + path, headers, body, self.timeout)
+            try:
+                status, rh, data = self._transport(self.base_url + path, headers, body, self.timeout)
+            except (OSError, http.client.HTTPException) as e:   # URLError·timeout·reset
+                if attempt >= self.max_retries:
+                    raise KiwoomError(api_id, "net", type(e).__name__) from None
+                attempt += 1
+                self.retries[api_id] += 1
+                self._sleep(self.backoff * attempt)
+                continue
```

`HttpSession.send` 에도 같은 포장을 두고 `BrokerError(self.broker, what, "net", type(e).__name__)` 로 올린다. 예외 이름만 실어 URL·키가 새지 않는다.

### L-1 [Low] `TokenConflict`·`BrokerError` 가 CLI 에서 생 트레이스백으로 끝난다
`src/sectorflow/collect/run.py:395-397`, `src/sectorflow/collect/run.py:727-737` — `main` 은 `MissingKeys`·`CallBudgetExceeded` 만 잡는다.

```diff
     except CallBudgetExceeded as e:
         ...
         return 1
+    except (TokenConflict, BrokerError) as e:
+        print(f"⏹ {mask(str(e))} — 끝낸 종목은 커밋돼 있다. 원인을 고친 뒤 같은 명령(backfill 은 --resume)", file=sys.stderr)
+        return 1
```

### L-2 [Low] 키움 전송이 객체가 아닌 JSON 을 그대로 넘긴다
`src/sectorflow/collect/kiwoom.py:97-101` — 점검 페이지가 200 과 함께 배열이나 `null` 을 주면 `issue_token` 의 `data.get` 이 `AttributeError` 로 죽는다.
증권사 쪽(`src/sectorflow/collect/brokers/http.py:71`)은 이미 포장한다.

```diff
-    return status, {k.lower(): v for k, v in hdrs.items()}, parsed
+    return status, {k.lower(): v for k, v in hdrs.items()}, parsed if isinstance(parsed, dict) else {"_list": parsed}
```

### L-3 [Low] 실패율 관문이 실패 종목이 아니라 실패 항목을 센다
`src/sectorflow/collect/run.py:403`, `src/sectorflow/collect/run.py:496` — 한 종목이 잘림 항목과 주식수 없음 항목을 둘 다 남기면 분자가 두 번 센다.

```diff
-        ok = len([f for f in failed if f[1] != "ka20006"]) <= MAX_FAIL_RATE * len(stocks)
+        ok = len({f[0] for f in failed if f[1] != "ka20006"}) <= MAX_FAIL_RATE * len(stocks)
```

### L-17 [Low] KRX 달력이 `datetime` 을 받으면 휴장을 못 찾는다
`scripts/krx_calendar.py:67-68` — `datetime` 은 `date` 의 하위형이라 `_d` 가 그대로 넘기고, `isoformat()` 에 시각이 붙어 표를 못 찾는다.
`is_trading_day(datetime(2026, 10, 9, 15))` 가 한글날을 거래일로 낸다. 지금 호출자는 `.date()`·문자열만 넘겨 잠복 상태다.
`tests/test_edge_krx_calendar.py` 가 `xfail(strict=True)` 로 기록한다 — 고치면 XPASS 로 빨개져 표시를 지우게 한다.

```diff
-from datetime import date, timedelta
+from datetime import date, datetime, timedelta
 def _d(day: "str | date") -> date:
+    if isinstance(day, datetime):
+        return day.date()
     return day if isinstance(day, date) else date.fromisoformat(day)
```

### L-4 [Low] 웹 서버가 폴더 교체 순간에 실패할 수 있다
`scripts/serve_reports.py:108-109`, `scripts/serve_reports.py:357-386` — `daily_report.sh` 의 `mv` 두 번 사이에 요청이 오면 `stat` 뒤 `open` 이
`FileNotFoundError` 로 연결을 끊고, `/healthz` 가 `isfile` 과 `getsize` 사이에 걸리면 503 → `serve.sh` 가 멀쩡한 서버를 재시작하고 알린다.

```diff
-        with open(full, "rb") as f:
-            body = f.read()
+        try:
+            with open(full, "rb") as f:
+                body = f.read()
+        except FileNotFoundError:
+            return self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8", b"swapping, retry\n",
+                              (("Retry-After", "1"),))
```

---

## 2. 성능·자원 병목

### M-2 [Medium] `build_payload` 의 섹터 수익률 고리가 그룹 약 1.2만 개를 하나씩 돈다
`scripts/sector_flow.py:523-530` — 그룹마다 `dropna` 와 합 두 번(그룹당 수백 µs, 실행당 3~5초 추정). 묶음 합으로 바꾸면 수십 ms.
**바이트:** 합하는 순서가 달라 마지막 비트가 갈릴 수 있다 — `CLAUDE.md` 규칙대로 페이로드 sha256 동일을 확인한 뒤에만 넣는다.

```diff
-    for (m, s, d), grp in df.groupby(["market", "sector", "date"], sort=False):
-        if m not in ret:
-            continue
-        g = grp.dropna(subset=["cap_lag", "ret"])
-        w = float(g["cap_lag"].sum())
-        ret[m][s][di[d]] = round(float((g["ret"] * g["cap_lag"]).sum() / w) if w else 0.0, 3)
-        rw[m][s][di[d]] = round(w, 1)
+    g = df.dropna(subset=["cap_lag", "ret"])
+    keys = [g["market"], g["sector"], g["date"]]
+    w_sum = g["cap_lag"].groupby(keys, sort=False).sum()
+    n_sum = (g["ret"] * g["cap_lag"]).groupby(keys, sort=False).sum().to_dict()
+    for (m, s, d), w in w_sum.items():
+        if m not in ret:
+            continue
+        w = float(w)
+        ret[m][s][di[d]] = round(float(n_sum[(m, s, d)] / w) if w else 0.0, 3)
+        rw[m][s][di[d]] = round(w, 1)
```

### M-3 [Medium] `market_cap_asof_bulk` 가 대체 가격 표를 늘 통째로 읽는다
`src/sectorflow/storage.py:410-412` — `raw_px` 는 수급 종가가 NaN·0 이하인 칸(줄 429)에만 쓰는데 약 68만 (종목, 날짜) 쌍을 매번 읽는다(실행당 2~5초 + 공용 DB 부하).
**바이트:** 같다. 독립 사본이므로 swing-it 쪽에도 같이 반영할지 소유자가 정한다.

```diff
-    raw_px = _prices("SELECT code, date, close FROM daily_bars_raw WHERE code IN ({c}) AND date IN ({d})")
 ...
-    px = np.where(np.isnan(px) | (px <= 0), raw_px.reindex(key).to_numpy(), px)
+    need = np.isnan(px) | (px <= 0)
+    if need.any():                       # 필요한 칸의 종목·날짜만 읽는다
+        raw_px = _prices_for(sorted(set(d.loc[need, "code"])), sorted(set(d.loc[need, "date_str"])))
+        px = np.where(need, raw_px.reindex(key).to_numpy(), px)
```

### M-4 [Medium] `State.names()` 가 캐시 없이 전 종목을 훑는다
`src/sectorflow/tui/flow_view.py:701-771` — 약 2,600종목을 부를 때마다 훑고, 종목 화면에서 키 하나에 4~6번 불린다(키당 20~30ms).
검증기 E 층(`scripts/verify_report.py:1027-1114`)이 같은 것을 약 1,900번 불러 배치당 5~10초.
**바이트:** 리포트와 무관(화면·검증기). 섹터별 색인이 payload 순서를 지키면 정렬 동률도 같다.

```diff
     def names(self) -> list[dict]:
         r = self.selected()
         if not r:
             return []
+        ck = (self.wi, self.mi, self.ai, self.si, self.rev, self.row, self.nsi, self.nrev)
+        if getattr(self, "_names_ck", None) == ck:
+            return self._names_v
 ...
-        for code, nm in (self.d.get("names") or {}).items():
-            if nm.get("sector") != sec or nm.get("market") not in mkts:
+        for code, nm in self._by_sector().get(sec, ()):
+            if nm.get("market") not in mkts:
```

### L-5 [Low] `flow_blocks`·`name_block` 의 `iterrows`·`.loc`
`scripts/sector_flow.py:393-409`, `scripts/sector_flow.py:439-448`, `scripts/sector_flow.py:474-478` — 약 4만 개 Series 를 줄마다 만든다(1.5~2초). `itertuples` 로 바꾸면 값·바이트가 같다.

```diff
-    for (m, s, d), row in g.iterrows():
+    for (m, s, d), *vals in g.itertuples(name=None):
```

### L-6 [Low] `names_count`·`drivers` 가 (구간, 시장, 섹터)마다 전 종목을 다시 훑는다
`scripts/sector_numbers.py:289-291`, `scripts/sector_numbers.py:317-319`, `scripts/sector_numbers.py:410` — 약 650번 × 2,600종목. 섹터 색인을 한 번 만들면 0.5~1초 준다. 바이트 같음.

### L-7 [Low] 종목 화면이 매 프레임 전 종목 줄을 그린 뒤 한 화면만 쓴다
`src/sectorflow/tui/flow_view.py:2695-2696` — 큰 섹터에서 키당 20~50ms. 기존 호출자(검증기·테스트)를 위해 반환은 그대로 두고 선택 인자 `rows: slice` 를 더한다.

### L-8 [Low] 웹 서버 gzip 캐시가 줄지 않는다
`scripts/serve_reports.py:72`, `scripts/serve_reports.py:259-269` — 경로마다 쌓여 1년치를 둘러보면 수백 MB. 상한 32개 LRU 로 자른다.

```diff
-_GZ: dict = {}
+_GZ: "OrderedDict[str, tuple]" = OrderedDict()
+_GZ_MAX = 32
 ...
     with _GZ_LOCK:
         _GZ[path] = (key, body)
+        _GZ.move_to_end(path)
+        while len(_GZ) > _GZ_MAX:
+            _GZ.popitem(last=False)
```

### L-9 [Low] `viewer.html` 하나를 쓰려고 프로세스를 하나 더 띄운다
`scripts/daily_report.sh:364-365`, `scripts/sector_flow.py:2161-2177` — 두 번째 호출이 pandas 를 다시 읽고 3.5MB 페이로드를 다시 파싱한다(1~2초). 한 호출에서 `--json` 과 `--html` 을 같이 쓰게 하면 된다(바이트 동일 확인 뒤).

---

## 3. 운영 안정성·보안

### H-2 [High] 공개 레포에서 증권사 키 파일(`*.env`)이 git 무시 대상이 아니다
`.gitignore:1-2` — `.env` 한 줄뿐이다. 그런데 `docs/byo/quickstart.md` 는 `kiwoom.env`·`kis.env`·`ls.env`·`toss.env` 를 만들라고 한다.
레포 루트에서 이 안내를 따른 기여자가 `git add .` 하면 앱키·시크릿이 **공개** 저장소에 오른다. 공개 레포의 이력은 지워도 API 로 남는다.

```diff
 # 비밀키
 .env
+*.env
```

`.env.example` 은 `*.env` 에 걸리지 않아 그대로 추적된다. 재발 방지 검사로 "추적되는 `*.env` 가 `.env.example` 말고 없다"를 `tests/` 에 둔다.

### L-10 [Low] 릴리스 워크플로가 쓰기 토큰을 워크플로 전체에 주고, 액션을 태그로 고정한다
`.github/workflows/release.yml:14-15`, `.github/workflows/release.yml:22-25` — 잡 단위 `contents: write`, `persist-credentials: false`, 액션 전체 SHA 고정으로 좁힌다.

### L-11 [Low] 증권사 경로 허용 목록이 `{symbol}` 자리에 `..` 를 받는다
`src/sectorflow/collect/brokers/http.py:86` — `[A-Za-z0-9.-]+` 가 `..` 를 통과시켜 "한 조각" 보장이 깨진다.

```diff
-        rx = "^" + "[A-Za-z0-9.-]+".join(re.escape(p) for p in parts) + "$"
+        rx = "^" + "[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*".join(re.escape(p) for p in parts) + "$"
```

### 시크릿·타임아웃·로거 점검 결과
- **하드코딩된 시크릿 없음.** 키·토큰은 메시지 전에 가린다(`auth.mask`, `HttpSession.masked`). DSN 암호는 `scripts/daily_report.sh`·`scripts/freshness_check.py` 에서 가린다. 웹훅 URL 은 찍지 않는다.
- **타임아웃은 다 있다.** urllib 30초(수집)·10초(네이버)·5초(웹훅), Postgres 접속 10초·문장 10분(관문 120초). 재시도는 DART·`scripts/krx_truth.py` 에 있고 키움·증권사 전송에만 없다(M-1).
- **`print` 와 로거.** 레포에 `logging` 사용처가 없다. `print` 는 거의 전부 CLI 의 표준 출력·표준 오류 계약이다 — 크론 로그가 그것을 받고,
  검사 약 160곳이 `capsys` 로 그 글자를 본다. 로거로 바꾸면 기본 수준(WARNING)에서 INFO 가 사라지고 pytest 로그 포획으로 `capsys` 가 비어 검사가 깨진다.
  로거 후보는 오래 사는 데몬의 시각 찍힌 줄뿐이다: `scripts/serve_reports.py:286`, `scripts/serve_reports.py:488`.

---

## 4. 데드 코드·의존성

| # | 등급 | 위치 | 내용 | 권고 |
|---|---|---|---|---|
| L-12 | Low | `src/sectorflow/tui/flow_view.py:3533-3535` | 옛 별칭 `FOOTER`·`FOOTER_DRILL` — 참조 0 | 지운다(스크린샷 감시 경로라 재촬영과 같이) |
| L-13 | Low | `scripts/sector_flow.py:150-151` | `_PAYLOAD_ACTOR` — 정의 뒤 한 번도 안 읽힘 | 지운다(`docs/formulas.md` 인용 줄 이동 확인) |
| L-14 | Low | `src/sectorflow/collect/run.py:549-551` | `read_sector_csv` — 검사만 쓰고 운영은 같은 식을 직접 쓴다 | 운영이 이 함수를 쓰게 하거나 지운다 |
| L-15 | Low | `src/sectorflow/tui/flow_view.py:120-136` | `sector_actor_win` — 검사 대조용 독립 구현 | 검사 쪽으로 옮긴다(지우지 않는다) |
| L-16 | Low | `.github/workflows/ci.yml:105` | 린트가 `site/build.py`·`hatch_build.py` 를 안 본다 | 린트 경로에 더한다 |
| I-1 | Info | `src/sectorflow/storage.py:185-187` | `NAVER_SUPPLY_COLS` — 참조 0 | 둔다(swing-it 사본 일치) |

**의존성.** 선언된 것은 전부 쓰인다(`pandas`, `psycopg2-binary` 지연 import, `pytest`, `pytest-cov`, `ruff`, `hatchling`).
`numpy` 는 직접 import 하지만 pandas 를 따라 온다. `playwright`·`imageio-ffmpeg` 는 `uv --with` 로만 쓴다. 불필요한 패키지 없음.

---

## 5. 패치 로드맵

| 순서 | 등급 | 항목 | 파일 | 검증 |
|---|---|---|---|---|
| 1 | High | H-1 잘림 종목 완료 표시 | `src/sectorflow/collect/run.py` | 잘림 응답을 흉내 낸 검사 + 변이 |
| 2 | High | H-2 `*.env` 무시 | `.gitignore` | 무시 규칙 검사 + 변이 |
| 2 | High | H-3 D 층 ④ 비교 복구 | `scripts/verify_report.py` | 같은 창 값을 흉내 낸 검사 + 변이 |
| 3 | Medium | M-1 네트워크 재시도 | `src/sectorflow/collect/kiwoom.py`, `src/sectorflow/collect/brokers/http.py` | 전송이 `OSError` 를 던지는 검사 |
| 4 | Medium | M-2·M-3 배치 속도 | `scripts/sector_flow.py`, `src/sectorflow/storage.py` | 리포트 sha256 동일 |
| 5 | Medium | M-4 `names()` 캐시 | `src/sectorflow/tui/flow_view.py` | `verify_merge.py --only render,pty` + 스크린샷 재촬영 |
| 6 | Low | L-1~L-17 | 위 표 | 항목별 |

**PR 묶음.** High 셋은 `fix/audit-critical-high` 에서 고친다. Medium 이하는 별도 PR 로 나눈다 — 성능 항목은 바이트 동일 확인(로컬 실행)이 있어야 하고,
TUI 항목은 스크린샷 감시 경로라 재촬영이 같이 가야 한다.

---

## 깨끗했던 곳

- **경로 탐색:** `scripts/serve_reports.py` 는 날짜 정규식 + 파일 허용 목록, 원시 경로를 디코드하지 않는다.
- **SQL:** f-string SQL 은 모듈 상수·자리표시자 목록뿐이고 값은 바인딩한다.
- **셸:** `shell=True` 는 개발 도구 `scripts/rehearse_merge.py` 에만, 운영자가 준 명령에만 쓴다. 셸 변수는 따옴표로 묶였다.
- **역직렬화:** `yaml.load`·`pickle`·`eval` 없음. TOML 은 `tomllib`.
- **Actions:** `run:` 에 `github.event.*` 자유 문자열을 넣지 않는다. 기본 권한 `contents: read`, `pull_request_target` 없음.
- **배치 동시성:** `scripts/daily_report.sh` 는 `flock` + 옆에 짓고 바꿔 끼우기, `latest` 는 rename, 교체는 신호를 무시하는 서브셸에서 한다.
- **날짜:** `scripts/finalize_done.py` 의 창·UTC, 수집기의 KST, `scripts/krx_calendar.py` 경계가 맞다.
- **수집기 쓰기:** `executemany`, 기본 키 조회, 종목 단위 롤백.
