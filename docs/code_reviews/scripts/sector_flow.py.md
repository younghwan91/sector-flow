# scripts/sector_flow.py

역할 — 일일 리포트의 **페이로드 생산자**다. kr_quant DB(또는 BYO sqlite)를 읽기 전용으로 열어 종목 × 날짜의 순매매 **수량**에 그날 종가를 곱해 금액(억원)으로 환산하고, `stocks` 의 (시장, 섹터)로 묶어 일별 배열·종목 창 집계·"오늘" 블록·직전 리포트 대비·잠정→확정 차이·수정 폭 통계를 한 JSON(`payload.json`)으로 낸다. 같은 스크립트가 그 JSON 을 `scripts/templates/sector_flow.html` 에 심어 뷰어(`viewer.html`)도 만든다. `scripts/daily_report.sh` 가 한 번 짓고(`--json`), 한 번 HTML 로 옮기며(`--from-json --html`), 수치표(`scripts/sector_numbers.py`)·검증기(`scripts/verify_report.py`)·수급 지도·다이제스트·TUI 가 모두 이 페이로드를 소비한다. 순매매대금은 종가 환산 근사라 원 단위 정확도를 주장하지 않는다는 점이 모듈 전체의 전제다.

## 공개 인터페이스

### CLI (`main`)

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--db` | 환경 `KR_QUANT_DB`, 없으면 `storage.db_default()` | 접속 문자열 또는 sqlite 경로 |
| `--days` | `DEFAULT_DAYS`(260) | 읽을 거래일 수(기준일 포함) |
| `--json PATH` | 없음 | 페이로드를 쓸 자리 |
| `--html PATH` | 없음 | 뷰어 HTML 을 쓸 자리 |
| `--from-json PATH` | 없음 | 이미 만든 페이로드를 읽어 HTML 만 낸다(DB 안 읽음) |
| `--final` | 끔 | 확정 리포트로 표시하고 `final_diff` 를 계산한다 |
| `--asof YYYY-MM-DD` | 없음 | 이 기준일 이하로 모든 읽기를 묶는다 |
| `--rebuilt` | 끔 | 재구성 리포트로 표시(`rebuilt: true`), 확정이어도 잠정 대비를 내지 않는다 |
| `--finalize-unverified` | 끔 | 재구성인데 daily_finalize 창 밖이라 확정 기록이 없다(`finalize_unverified: true`) |
| `--reports-root DIR` | `--json`/`--html` 경로에서 유도 | 직전 리포트·바꿔 끼울 리포트·지난 확정 리포트를 찾을 루트 |
| `--flows-only` | 끔 | 수익률·시총 없이 수급만 페이로드(`--json` 하고만 쓸 수 있다) |

출력 모드는 다섯이다: `--flows-only`(JSON), `--from-json`(HTML 만), 일반 + `--html`(HTML 만 쓰고 끝), 일반 + `--json`(JSON 만), 둘 다 없음(표준 출력에 마크다운 표 15줄).

### 상수

- 단위·창: `EOK`(1e8, 원→억), `DEFAULT_DAYS`, `NAME_WINDOWS`(1·5·20·60·120), `FINALIZED_KST_HOUR`(17).
- 주체: `ACTORS`(DB 칸 → 페이로드 키 `indiv`·`forgn`·`inst`·`etc`), `INST_DETAIL`(기관 세부 6종, 국가 제외), `_PAYLOAD_ACTOR`.
- 오늘 블록: `TODAY_LOOKBACK`(260), `TODAY_MIN_LIVE`(0.25), `TODAY_ACTORS`, `MARKET_ACTORS`, `MARKET_RET_WINDOWS`(1·20), `STRIP_ACTORS`, `RECENT_DAYS`(20), `RECENT_ACTORS`.
- 직전 대비·확정 차이: `CHANGE_WINDOW`·`CHANGE_ACTORS`·`CHANGE_TOP`, `FINAL_DIFF_WINDOWS`(1·5)·`FINAL_DIFF_ACTORS`·`FINAL_DIFF_TOL`(0.05억), `REFINAL_WHY`, `FD_CHECK_VALUES`·`FD_CHECKS_RECOUNT`·`FD_CHECKS_RETRY`(검증기 검사 이름과 글자 그대로 맞춘 문자열), `EXTREME_ACTORS`.
- 연속·하루 변화·집중: `STREAK_ACTORS`·`STREAK_MARKET_ACTORS`·`STREAK_EPS_SHARE`(0.01)·`STREAK_MIN_MEMBERS`(10), `DAY_ACTORS`·`DAY_FLIP_MIN_SHARE`(0.02), `CONCENTRATION_MIN_SHARE`(0.20)·`CONCENTRATION_TOP`(2)·`CONCENTRATION_ACTORS`.
- 종목 층 수정: `STOCK_DIFF_ACTORS`·`STOCK_DIFF_CUT`(80%)·`STOCK_DIFF_TOL`(0.5억)·`STOCK_DIFF_CAP`(200)·`STOCK_TOP_MIN`(6).
- 수정 폭: `REV_DAYS`(20)·`REV_GATE_SHARE`(0.02)·`REV_TOP_ACTORS`·`REV_TOP_N`(3)·`REV_TOP_MIN_SECTORS`(6)·`REV_SEED_DIR`(`.revision_seed`)·`REV_SEED_LABEL`.
- 시장 맥락: `KRX_INDEX`(거래소 001·코스닥 101), `APPROX_GAP_WARN`(5%), `SECTOR_GAP_MIN_SHARE`, `BLOCK_OFF_MIN`·`BLOCK_SHARE_MIN`·`BLOCK_MIN_COVER`, `KRX_TRUTH_SCRIPT`.
- 수급만 페이로드 키: `FLOWS_ONLY_KEYS`.
- 모듈 전역 상태: `INDEX_RET`(업종지수 수익률, `main` 이 채운다), `OVERRIDE_APPLIED`(이번 실행에서 실제로 덮은 섹터, `load` 가 채운다).

### 함수(묶음별)

적재·변환

- `load(con, days, asof=None, *, returns=True) -> (df, dates)` — 수급·종목 마스터를 읽어 금액·거래대금·수익률 칸을 붙인 종목 × 날짜 표.
- `_sd_sources(con)`, `_has_sector_source(con)`, `byo_venue(con)`, `byo_capability(con, sector_source)`, `apply_capability(payload, cap)` — BYO sqlite 의 출처·거래소 기준·능력(주는 주체) 처리.
- `sector_source_counts(df)` — 섹터 출처별 종목 수.
- `apply_sector_override(codes, sectors)` — 마스터가 비운 섹터만 `SECTOR_OVERRIDE` 로 덮고 나머지 빈 값은 `(미분류)`.
- `adjusted_returns(con, keys, dates)` — `daily_bars_adjusted` 종가 비 일별 수익률[%].
- `attach_daily_cap(con, df)` — 종목별 그날 시총과 전일 시총(`cap_lag`, 억).
- `index_returns(con, dates, sectors, markets, members)` — KRX 업종지수 일별 수익률(`iret`).
- `sector_cap(con, df, last_date)`, `sector_cap_monthly(con, df, dates)` — 기간말·월말 섹터 시총(억).

페이로드

- `flow_blocks(df, dates)` — `flows`·`detail`·`n_by_sector`·`sectors`·`markets`.
- `name_block(df, dates, caps)` — 전 종목 프리셋 창 합계(`names`).
- `build_flows_payload(df, dates, venue, con)` — 수급만 페이로드.
- `build_payload(df, dates, caps, cap_monthly)` — 전체 페이로드(오늘 블록 포함).

오늘 블록(사실만, 점수 없음)

- `_mkeys`, `_present`, `_series`, `_members` — 시장 키·섹터 존재·시장 합친 일별 배열.
- `day_pct(ser)`, `_fact(ser)`, `day_rarity(ser)` — 마지막 날 값의 1년 백분위(midrank)·같은 방향 순위·더 큰 날까지의 거리.
- `_market_daily(df, dates, markets)`, `today_block(P, mkt)`.
- `streak_fact(ser, gross)`, `streak_block(P)` — 연속 순매매.
- `extreme_run(ser, hi)`, `day_change_block(P)` — 극단 지속 일수·부호 바뀐 섹터.
- `concentration_block(P)` — 거래대금 상위 두 종목을 뺀 순매수.

직전 대비

- `_ranks`, `reports_root(path)`, `_read_report(root, date)`, `override_block`, `override_fp`, `_override_mismatch`, `change_block(P, root)`.

잠정→확정

- `final_diff_block(P, root)`, `final_diff_compute(P, old)`, `_diff_cells`, `_head_cells`, `_extremes`, `extremes_change`.
- 확정 위에 다시 지을 때: `_inherit_final_diff`, `_failed_record_why`, `_record_mismatch`, `_rebase_final_diff`, `_near`.
- 종목 층: `_win1`, `_stock_drivers`, `_stock_top3`, `_stock_membership`, `stock_diff`, `_stock_cells`, `_stock_layer_moved`, `_stock_record_mismatch`.
- `final_diff_text(P, top=15)` — `FINAL.txt` 뒤에 붙일 사람이 읽는 요약.

수정 폭 통계

- `_final_cells`, `_usable_base`, `_seed_cells`, `revision_rows`, `_top_cell`, `revision_top3`, `revision_stats(P, root)`.

시장 맥락

- `krx_index_block`, `approx_gap`, `_sector_gap_max`, `_minute_volume`, `block_suspects`, `market_context(con, df, P)`.

기타

- `_attach_krx_truth(payload, build_dir, root, path=None)` — 선택 기능(네이버 시장값 대조) 모듈을 importlib 로 읽어 붙인다.
- `script_json(payload)` — `<script>` 안에 넣을 JSON(`</` 를 `<\/` 로).

## 데이터 흐름

### 읽는 것

| 원천 | 칸 | 단위·주의 |
|---|---|---|
| 환경 | `KR_QUANT_DB`(기본 `--db`), `KR_QUANT_KRX_TRUTH`(선택 기능 안내) | — |
| `supply_demand` | `code`·`date`·`close`·`flu_rt`·`acc_trde_qty`·`individual`·`foreign_`·`institution`·`etc_corp`·기관 세부 6칸 | 주체 칸은 순매매 **수량**(주). `close` 는 원 종가로 부호가 붙어 올 수 있어 절댓값을 쓴다. `flu_rt` 는 읽지만 수익률에 쓰지 않는다. 소스는 kr_quant 에서 `kiwoom` 만 |
| `stocks` | `code`·`name`·`sector`·`market`(BYO 는 `sector_source`) | 지금의 마스터 — 이력이 없다 |
| `daily_bars_adjusted` | `code`·`date`·`close` | 조정 종가. 비율만 쓴다 |
| `storage.market_cap_asof_bulk` | 원 종가 × 그 시점 상장주식수 × 이벤트 배율 | 원 → `EOK` 로 나눠 억 |
| `storage.rights_pending` | `corporate_actions`·`shares_outstanding_history` | 표지만 단다 |
| `sector_index` | `code`·`name`·`date`·`close` | 업종지수·종합지수(정규장 값) |
| `daily_bars` | `code`·`volume`·`trade_value`·`source` | `trade_value` 는 **백만원** — VWAP 는 `trade_value × 1e6 / volume` |
| `minute_bars`(있으면) | `code`·`ts`·`volume` | 표가 없으면 그 블록은 `skip` |
| 파일 | `<root>/<직전 거래일>/payload.json`, `<root>/<기준일>/payload.json`(바꿔 끼울 판), `VERIFY_FAILED.txt`·`FINAL.txt`·`final_diff.json`·`INCOMPLETE.txt`, `<root>/.revision_seed/<날>.json`, `scripts/krx_truth.py`, `scripts/templates/sector_flow.html` | 기준일보다 뒤의 폴더는 읽지 않는다 |

### 처리 순서(일반 경로)

```
connect(--db)
  |
  v
load: recent_dates(days, asof) -> read_supply_demand(sources=_sd_sources)
      -> merge stocks -> |close| -> apply_sector_override / (미분류)
      -> 4주체·세부 6칸 = 수량 x |close| / 1e8 (억)
      -> tv = acc_trde_qty x close / 1e8
      -> ret = adjusted_returns (조정 종가 비, %)
  |
  v
attach_daily_cap: market_cap_asof_bulk(code,date) / 1e8 -> cap, cap_lag(종목별 직전 행)
  |
  +--> sector_cap(기간말)  +--> index_returns(업종지수, 종목 없는 칸은 None)
  +--> sector_cap_monthly(월말)
  |
  v
build_payload: flow_blocks -> name_block -> 섹터 ret(전일 시총 가중) / retw
               -> today_block(_market_daily) -> streak_block -> day_change_block
               -> concentration_block
  |
  v
rights_pending -> names[code].cap_pending
override_block -> sector_override
market_context: krx_index_block, approx_gap, block_suspects (today 안에)
con.close()
  |
  v
root = --reports-root 또는 reports_root(--json/--html)
change_block(직전 거래일 폴더)
--final: final_diff_block(같은 기준일 폴더) 또는 재구성이면 None
         -> final_diff.txt, final_diff.json (산출물 옆)
revision_stats(지난 확정 폴더·시드)
_attach_krx_truth(선택)
rebuilt / finalize_unverified 표시
  |
  v
--html: 템플릿의 __DATA__ 에 script_json, BASIS_SLOT 에 DATA_BASIS -> viewer.html (끝)
--json: payload.json
없음 : 표준 출력 마크다운 표
```

### 핵심 변환

1. **금액 환산** — `load` 가 `df[주체] = 수량 × |close| / EOK`. 거래대금 `tv` 도 `acc_trde_qty × close / EOK` 로 같은 근사다. 참값(VWAP)과의 차이는 `approx_gap` 이 내부 자료끼리 따로 잰다.
2. **섹터 수익률** — `build_payload` 가 (시장, 섹터, 날짜)마다 `ret` 과 `cap_lag` 가 둘 다 있는 종목만 남겨 `Σ(ret × cap_lag) / Σcap_lag`. 가중치가 0 이면 그날 `ret` 은 0.0, `retw` 는 0 이다.
3. **종목 창 집계** — `name_block` 이 `NAME_WINDOWS` 마다 마지막 `win` 거래일의 합(4주체·거래대금·투신·연기금)과 기하 누적 수익률(결측일은 0%)을 낸다. 값은 소수 1자리(수익률 2자리)로 반올림한다.
4. **오늘 블록** — `_series` 가 시장을 합친 (섹터, 주체) 일별 배열을 소수 2자리로 맞춘 뒤 `day_pct`(midrank, 자기 자신 포함, 값이 있는 날이 `TODAY_MIN_LIVE` 미만이면 `None`)를 낸다. 시장 합계는 `_market_daily` 가 종목에서 바로 모은다.
5. **잠정→확정** — `final_diff_compute` 가 (시장, 섹터, 주체, 1·5일 창) 칸마다 `round(새 − 옛, 2)` 를 `FINAL_DIFF_TOL` 과 견준다. 확정 위에 다시 지으면 `_inherit_final_diff` 가 첫 확정의 기록을 검증 흔적과 자기 정합성으로 확인한 뒤 잇거나(`inherited_from`) 1일 칸만 다시 센다(`rebased`).
6. **수정 폭** — `revision_stats` 가 기준일 앞의 확정 폴더(최근부터 `REV_DAYS` 개)의 `cells_1d` 에서 분모 게이트(`REV_GATE_SHARE`)를 넘는 칸의 |확정 − 잠정| ÷ |확정| 중앙값·부호 뒤집힘·상위 3 유지율을 모은다.

### 쓰는 것

- `payload.json` — 최상위 키: `dates`·`sectors`·`n_by_sector`·`markets`·`flows`·`detail`·`ret`·`retw`·`iret`·`cap`·`cap_by_month`·`names`·`n_names`·`finalized`·`detail_labels`·`today`(`date`·`lookback`·`min_live`·`actors`·`sectors`·`market`·`recent`·`streaks`·`day_change`·`concentration`·`krx_index`·`approx_gap_warn`·`block_suspects`, 선택 `krx_truth`)·`sector_override`·`change`·`change_reason`·`revision_stats`, 확정이면 `final`·`final_diff`·`final_diff_reason`, 재구성이면 `rebuilt`(·`finalize_unverified`). 수급만이면 `FLOWS_ONLY_KEYS` 만.
- `viewer.html` — 템플릿 치환.
- `final_diff.txt`(확정일 때 늘), `final_diff.json`(비교가 있을 때) — `--json`/`--html` 경로의 폴더에.
- 표준 출력 — `wrote …` 한 줄, `업종지수 커버리지: N / M` 한 줄. 표준 오류 — 선택 기능 경고.
- 종료코드 — 정상 0, `SystemExit("…")` 로 멈추면 1, argparse 오류 2, 잡히지 않은 예외 1.

## 호출 관계

부르는 쪽

- `scripts/daily_report.sh` — `--days "$DAYS" --json "$BUILD/payload.json" --asof … [--final] [--rebuilt] [--finalize-unverified]` 한 번, 이어서 `--from-json … --html "$BUILD/viewer.html"` 한 번.
- `scripts/sector_numbers.py` 의 `load_payload` — `--payload` 가 없을 때 하위 프로세스로 `--db … --days … --json <임시>` 를 부른다.
- `scripts/seed_revisions.py` — 모듈 머리말에 따르면 `final_diff_compute` 를 같은 정의로 부른다.
- 시험(모두 importlib 로 읽거나 하위 프로세스로 부른다): `tests/test_sector_flow_cap.py`(`sector_cap`·`sector_cap_monthly`·`EOK` 대 옛 경로), `tests/test_payload_today.py`(`build_payload` 와 오늘 블록, 검증기 T 층 대조), `tests/test_streaks_revisions.py`(연속·수정 폭·시드), `tests/test_flows_only.py`(`--flows-only`), `tests/test_pipeline_e2e.py`(합성 sqlite → 일일 배치와 같은 명령), `tests/test_rebuild_asof.py`(`--asof` 가 기준일 뒤 행을 하나도 안 읽는가), `tests/test_daily_report_flow.py`(가짜 sector_flow 로 배선만).

부르는 것

- `sectorflow.storage` — `connect`·`db_default`·`recent_dates`·`read_supply_demand`·`market_cap_asof_bulk`·`rights_pending`·`_is_pg`.
- `sectorflow.basis` — `BASIS_SLOT`·`DATA_BASIS`·`BROKER_LABEL`·`PCT_HI`·`PCT_LO`·`pct_side`.
- `sectorflow.sector_override` — `SECTOR_OVERRIDE`·`SOURCE`·`UNCLASSIFIED`·`fingerprint`.
- `sectorflow.collect.brokers` — `venue_of`·`CAPABILITIES`(BYO sqlite 일 때만, 지연 import).
- `scripts/krx_truth.py` 의 `attach`(파일이 있을 때만).
- pandas, json, importlib.

## 불변식·단위·경계

- **금액 단위는 억원**이다(`EOK`). 시총도 억으로 맞춘다. `daily_bars.trade_value` 만 백만원이라 `approx_gap` 에서 1e6 을 곱해 원으로 되돌린다.
- **주체 칸은 수량**이다. 금액은 종가 환산 근사이고, 순매매 합 ≈ 0 이 되도록 `etc_corp` 를 늘 함께 싣는다.
- **수익률은 조정 종가 비**다(`flu_rt` 를 쓰지 않는다). 2026-09-14 이후 종가는 애프터마켓까지 포함한 통합값이라 정규장 기준 지수와 같은 날 갈릴 수 있다 — `krx_index_block` 은 정규장 지수를 따로 싣는다.
- **기준일 묶기** — `--asof` 를 주면 `recent_dates` 끝이 기준일이어야 하고(아니면 멈춘다), 수급·조정 종가·업종지수·시총(주식수·이벤트)·종합지수·분봉이 모두 기준일 이하 구간으로 묶인다. 묶이지 않는 것은 `stocks` 마스터뿐이다.
- **분모 게이트** — `day_pct` 는 값이 있는 날의 몫(`TODAY_MIN_LIVE`), `streak_fact` 는 그날 Σ|값| 의 몫(`STREAK_EPS_SHARE`), `day_change_block` 은 양일 각각 Σ|값| 의 몫(`DAY_FLIP_MIN_SHARE`), `concentration_block` 은 시장 거래대금의 몫, `stock_diff`·`revision_rows` 는 (시장, 섹터, 주체) 또는 (시장, 주체) Σ|확정| 의 몫, `_sector_gap_max` 는 시장 VWAP 금액의 몫, `block_suspects` 는 시장 Σ|순매수| 의 몫이다. 문턱은 모두 목록 안 몫이다.
- **얇은 섹터** — `STREAK_MIN_MEMBERS`(10) 미만과 `(미분류)` 는 연속·부호 바뀜·집중에서 뺀다.
- **결측과 0** — 종목 수익률이 없으면 `NaN` 으로 두고 섹터 가중에서도 뺀다. 그러나 종목 창 누적 수익률과 시장 20일 누적은 결측일을 0% 로 본다(설계 주석에 적힌 선택). 수량 칸의 NULL 은 pandas 합계에서 0 으로 사라진다(아래 심층 리뷰 9).
- **반올림** — 일별 배열 2자리, 종목 창 1자리, 오늘 백분위 1자리. 극단 판정은 실린 값(소수 1자리)을 `pct_side` 의 보이는 정수 규칙으로 잰다.
- **시간대** — `_finalized` 는 KST 벽시계(17시)만 본다. `final_diff_block` 의 `base_built` 는 바꿔 끼울 `payload.json` 의 mtime 을 KST 로 적는다. 분봉 구간은 `asof` 자정부터 다음날 자정까지의 문자열 비교다.
- **시장 지수 매핑** — `index_returns` 는 같은 이름의 코드가 둘이면 작은 코드가 거래소, 큰 코드가 코스닥이다. 그 시장에 종목이 없는 칸에는 지수를 붙이지 않는다(`members` 게이트).
- **직전 리포트** — `reports_root` 는 폴더 이름이 날짜 꼴(`.building.N` 포함)일 때만 루트를 인정한다. 덮어쓰기 지문(`override_fp`)이 다르면 견주지 않는다.

## 오류 처리와 종료 코드

- 데이터 없음 → `load` 가 `SystemExit`(안내 문구, 종료코드 1). `--asof` 가 거래일이 아님 → `SystemExit`(1). BYO 수급의 거래소 기준이 섞임 → `byo_venue` 가 `SystemExit`(1).
- `--flows-only` 와 다른 출력 옵션을 섞으면 `ap.error`(2).
- 직전·같은 기준일 리포트를 못 읽으면 예외가 아니라 `(None, 이유)` 로 돌려 `change_reason`·`final_diff_reason` 에 싣는다. JSON 파싱 실패·파일 없음·기준일 불일치·덮어쓰기 지문 불일치가 모두 이 길이다.
- 선택 기능(`_attach_krx_truth`)은 모듈 **로드** 실패만 잡아 `today.krx_truth = {"status": "skip", …}` 로 바꾼다. `attach` 안의 실패는 그 모듈이 잡는다는 계약에 기댄다.
- DB 오류·pandas 오류는 잡지 않는다 — 하위 프로세스가 1 로 끝나고 `daily_report.sh` 가 `set -e` 로 그 코드를 그대로 낸다. 짓는 폴더는 EXIT 트랩이 지운다.
- 재시도·타임아웃은 이 스크립트에 없다. 접속 10초·문장 10분 상한은 `storage.connect` 가 건다.
- 부분 실패 — `main` 은 쓰기 전에 모든 계산을 끝낸다. 다만 `--final` 이면 `final_diff.txt`·`final_diff.json` 을 `payload.json` 보다 먼저 쓴다(같은 폴더). 일일 배치는 옆 폴더에 짓고 마지막에 바꿔 끼우므로 반쯤 쓴 폴더가 게시되지는 않는다.

## 심층 리뷰

1. **[Medium] `main` — `--json` 과 `--html` 을 함께 주면 JSON 을 쓰지 않는다.** 일반 경로에서 `if a.html:` 가지가 HTML 을 쓴 뒤 `return` 하므로 그 아래의 `--json` 쓰기에 닿지 않는다. 오류도 경고도 없다. 실패 장면: 손으로 `--json out.json --html out.html` 을 주고 out.json 을 기다리면 파일이 없거나 지난 판이 남는다. 그 상태로 `scripts/sector_numbers.py --payload out.json` 을 부르면 지난 페이로드로 수치표를 짓거나(파일이 있으면) 하위 프로세스로 페이로드를 새로 짓는다(파일이 없으면 — `sector_numbers.py` 심층 리뷰 1). 일일 배치는 두 번에 나눠 부르므로 운영 경로는 영향이 없다. 제안: JSON 을 먼저 쓰고 HTML 을 이어 쓰거나, 둘을 함께 주면 `ap.error` 로 거절한다.

2. **[Medium] 모듈 전역 `INDEX_RET`·`OVERRIDE_APPLIED` — 함수 결과가 호출 순서에 따라 달라진다.** `build_payload` 는 인자가 아니라 전역 `INDEX_RET` 을 `iret` 에 싣고, `main` 만 그 전역을 채운다. `load` 는 `OVERRIDE_APPLIED` 를 비우고 다시 채우며, `override_block(OVERRIDE_APPLIED)` 는 `main` 에서 읽힌다. 실패 장면: 시험이나 `scripts/seed_revisions.py` 같은 다른 호출자가 한 프로세스에서 페이로드 둘을 지으면 두 번째 `iret` 이 첫 번째의 업종지수(또는 빈 dict)이고, `load` 를 두 번 부른 뒤 첫 판의 `sector_override` 를 만들면 두 번째 실행의 덮어쓰기가 실린다. 지금 `main` 은 한 번만 돌아 운영에서는 드러나지 않지만, 재사용 함수가 숨은 상태를 갖는 꼴이다. 제안: `index_returns` 결과와 덮어쓴 목록을 반환값·인자로 넘긴다(`load` 가 `(df, dates, applied)` 를 돌려주는 식).

3. **[Low] `attach_daily_cap` — 창의 첫날(`dates[0]`)은 모든 종목의 `cap_lag` 가 비어 섹터 수익률이 0.0 이다.** `cap_lag` 는 `df` 안에서 종목별로 한 행 밀어 만든다. `df` 는 `dates[0]` 부터 시작하므로 첫날의 전일 시총은 언제나 `NaN` 이고, `build_payload` 는 가중치 합이 0 이면 그날 `ret` 을 0.0(`retw` 0)으로 적는다. 시장 수익률(`_market_daily`)은 같은 날 `None` 이다. 실패 장면: 뷰어에서 페이로드 첫날을 포함하는 임의 구간을 고르면 그날 등락이 0% 로 누적에 들어간다. 수치표 창은 최대 120일이라 첫날에 닿지 않는다. 제안: `adjusted_returns` 처럼 `recent_dates(con, 2, asof=dates[0])` 의 전 거래일 시총을 함께 읽어 첫날 `cap_lag` 를 채우거나, 가중치 0 인 날을 `None` 으로 적고 소비자가 그날을 건너뛰게 한다(지금은 섹터 0.0·시장 `None` 으로 두 규칙이 갈린다).

4. **[Low] `_diff_cells` — 창보다 짧은 배열이면 `TypeError` 로 죽는다.** `win_sum` 은 배열 길이가 창보다 짧으면 `None` 을 돌려주는데, 바로 다음 줄이 `tn[j] += vn` 으로 `None` 을 더한다. 실패 장면: `--days 3 --final` 처럼 5거래일보다 짧게 확정 리포트를 지으면 `final_diff_compute` 에서 예외가 난다. 운영은 260일이라 닿지 않는다. 제안: `vn is None` 이면 그 칸을 건너뛰거나 `FINAL_DIFF_WINDOWS` 중 `len(dates)` 이하인 창만 쓴다.

5. **[Low] `main` — `--from-json` 에 `--html` 이 없으면 `open(None)` 으로 죽는다.** `--flows-only` 는 옵션 조합을 검사하지만 `--from-json` 은 하지 않는다. 실패 장면: `--from-json payload.json` 만 주면 `TypeError` 역추적이 나온다. 제안: `if a.from_json and not a.html: ap.error(...)`.

6. **[Low] `_attach_krx_truth` — `attach` 호출 자체는 보호하지 않는다.** 모듈 로드 실패만 `try` 로 감싸고 `mod.attach(payload, build_dir, root)` 는 그대로 부른다. 머리말은 "어떤 실패도 리포트를 깨지 않는다" 고 하지만 그 약속은 `krx_truth.attach` 가 모든 예외를 잡는다는 다른 파일의 계약에 달려 있다. 실패 장면: 같은 기준일 캐시(`krx_truth.json`)가 있는 폴더에서 `attach` 가 놓친 예외 하나가 생기면 페이로드를 다 지은 뒤 배치 전체가 죽는다. 제안: `attach` 호출도 같은 `try` 로 감싸 `skip` 블록을 남긴다.

7. **[Low] `index_returns` — 업종지수 결측일을 앞 값으로 메운다.** `reindex(dates).ffill()` 뒤 `pct_change` 라서 지수 행이 빠진 날은 0% 가 되고 다음 날에 이틀치가 몰린다. 같은 파일의 `krx_index_block` 은 정반대로 "앞 값으로 메우지 않는다" 를 이유와 함께 적었다. `iret` 은 화면이 읽지 않고 검증기 D 층·BYO 대조용이라 영향은 좁다. 또 이름이 같은 코드가 정확히 하나면 언제나 거래소에, 셋 이상이면 앞의 둘만 쓴다 — 코스닥 전용 업종 이름이 하나의 코드로 오면 거래소에 매핑된 뒤 `members` 게이트로 지워져 코스닥 칸이 비게 된다. 제안: 결측일은 `None` 으로 두고, 시장 매핑은 지수 코드 범위(거래소·코스닥 코드 대역)로 가른다.

8. **[Low] `script_json` — `</` 만 막는다.** HTML 파서는 `<script>` 데이터 안의 `<!--` 와 `<script` 조합에서도 상태를 바꾼다. 종목·섹터 이름은 벤더 고유명사라 그런 글자가 올 가능성은 낮지만, 이름에 `<!--` 가 섞이면 뷰어 스크립트가 끊길 수 있다. 제안: `<` 전체를 `<` 로 바꾸면 JSON 의미가 같고 모든 경우가 닫힌다. 같은 맥락에서 `main` 은 `__DATA__` 를 먼저 치환한 뒤 문서 전체에 `BASIS_SLOT` 치환을 걸어, 데이터 안에 그 슬롯 글자가 있으면 데이터가 바뀐다(가능성은 낮다 — 순서를 바꾸면 사라진다).

9. **[Low] `load` — 수량 칸의 NULL 이 섹터 합계에서 0 으로 사라진다.** `df[short] = 수량 × close / EOK` 는 NULL 을 `NaN` 으로 두지만 `flow_blocks` 의 `groupby(...).sum()` 은 `NaN` 을 건너뛰므로 그 종목의 기여가 0 과 구별되지 않는다. 저장소 규칙(0 은 "0 또는 미보고", NULL 은 모름)과 어긋나는 쪽이다. 완전성 관문이 기준일 수급 종목수를 97% 이상으로 묶어 대부분은 막히지만, 남은 몫과 지난 날의 빈 칸은 0 으로 실린다. 실패 장면: 한 섹터 구성종목의 그날 `institution` 이 모두 NULL 이면 그 칸은 0.0 순매수로 보이고 백분위·연속 계산에도 0 으로 들어간다. 제안: (시장, 섹터, 날짜)별 결측 종목 수를 함께 싣거나, 칸 전체가 결측이면 `None` 을 싣는다(소비자 변경이 따른다).

10. **[Info] `final_diff_block` 이 `KST` 를 쓰는데 정의는 그 함수 아래(모듈 중간)에 있다.** 실행 시점에는 이미 정의돼 있어 동작에 문제가 없지만, `_finalized` 는 같은 시간대를 따로 만든다. 한 곳(모듈 머리)으로 모으면 읽기 쉽다.

11. **[Info] `_finalized` — 같은 기준일·같은 데이터라도 짓는 시각에 따라 바이트가 달라진다.** 오늘 기준일을 17시 전에 지으면 `finalized: false`, 뒤에 지으면 `true` 다. 머리말이 "시계만 본다" 고 밝힌 의도된 동작이지만, `perf` 변경의 바이트 동일 비교를 할 때는 이 칸을 빼고 보거나 같은 시간대에 짓는 것을 전제로 해야 한다.

12. **[Info] 성능** — `name_block` 은 종목마다 `meta.loc[code]` 를 부르고, `concentration_block` 은 고른 섹터마다 전 종목(`names`)을 훑으며, `extreme_run` 은 최악에 배열 길이의 제곱(날마다 `day_pct` 를 다시 잰다)이다. 지금 규모(수천 종목·수십 섹터·260일)에서는 수 초 안쪽이고 극단 연속이 길지 않아 대개 일찍 끊긴다. 종목 수가 크게 늘면 `meta.to_dict("index")`·섹터별 종목 색인을 먼저 만들어 두면 된다.

13. **[Info] 원자성** — 모든 쓰기가 제자리 `open(..., "w")` 다. 일일 배치는 옆 폴더에 짓고 마지막에 바꿔 끼우므로 문제가 없지만, 손으로 게시 폴더에 직접 `--json` 을 쓰면 웹이 반쯤 쓴 파일을 읽을 수 있다. 임시 파일에 쓰고 `os.replace` 하는 도우미 하나면 모든 쓰기가 닫힌다.

14. **[Info] 모듈 머리말 낱말** — 머리말이 `src/sectorflow/wording.py` 의 금칙어 표(`BANNED`·`MAP_AVOID`)에 든 낱말을 쓴다. 이 글은 화면·도움말로 나가지 않아(argparse 가 `description` 을 쓰지 않는다) 금칙어 검사 대상이 아니다. 다만 같은 문장이 화면 문구로 옮겨질 때 검사에 걸리므로, 관측 사실만 말하는 표현((주체, 섹터) 순매수)으로 맞춰 두면 낫다.

15. **[Info] 보안·쓰기** — DB 는 읽기만 한다(SQL 은 모두 바인딩 파라미터, 테이블·칸 이름은 모듈 상수). 표준 출력에 접속 문자열을 찍지 않는다. 파일 쓰기는 인자로 받은 경로와 그 폴더의 `final_diff.*` 뿐이다. 이 면에서 깨끗하다.

## 테스트 커버리지

- `tests/test_sector_flow_cap.py` — `sector_cap`·`sector_cap_monthly` 의 빠른 길이 옛 구현(날짜마다 DB 조회)과 바이트 동일한지, 합성 DB 의 엣지(주식수 없음·0주·미래 주식수만·거래정지·상폐·빈 달)로 본다.
- `tests/test_payload_today.py` — 합성 종목 표로 `build_payload` 를 직접 돌려 오늘 블록(1일 값·백분위·시장 합계·시장 수익률·직전 대비·잠정→확정 차이)을 검증기 T 층이 따로 다시 세는지, 값을 비틀면 빨개지는지 본다.
- `tests/test_streaks_revisions.py` — `streak_block`, 수정 폭의 상위 3 유지율·아카이브 시드, 검증기가 확정 리포트의 잠정값을 옆 폴더의 잠정 리포트에서 다시 세는지.
- `tests/test_flows_only.py` — `--flows-only` 가 빈 일봉·주식수·업종지수 sqlite 로도 서고 `flows`·`detail`·`n_by_sector` 가 전체 페이로드와 같은지, 수익률·시총 칸이 0 이 아니라 없거나 `None` 인지.
- `tests/test_pipeline_e2e.py` — 합성 sqlite 위에서 일일 배치와 같은 명령으로 짓고 `verify_report --db-check` 가 실패 0 인지. `tests/mutations.toml` 의 producer 변이(수량 × 종가 → 수량, 시총 가중 → 등가중, 이벤트 배율 누락 등)가 이름 붙은 검사를 빨갛게 만든다.
- `tests/test_rebuild_asof.py` — `--asof` 로 지은 페이로드가 기준일 뒤 행이 모든 표에 더 든 DB 에서도 바이트까지 같은지.
- 이 리뷰는 전문 검색 도구 없이 파일을 읽어 확인했다 — 위 목록 밖에서 이 모듈을 부르는 시험이 더 있을 수 있다.

빈 곳

- `--json` 과 `--html` 을 함께 준 경우(심층 리뷰 1), `--from-json` 단독(5), `--days` 가 5 미만인 `--final`(4)을 보는 시험이 없다.
- 첫날 `cap_lag` 결측으로 첫날 섹터 수익률이 0.0 이 되는 동작(3)을 못박은 시험이 없다 — 바꿀 때 회귀를 잡을 근거가 없다.
- `_attach_krx_truth` 의 `attach` 예외 경로(6), `index_returns` 의 결측일·단일 코드 매핑(7), `script_json` 의 `<!--` 경우(8)가 비어 있다.

## 개선 제안

1. `main` 의 출력 순서를 고쳐 `--json` 과 `--html` 을 함께 받으면 둘 다 쓰고, `--from-json` 에 `--html` 이 없으면 거절한다. 시험 둘을 붙인다.
2. 전역 `INDEX_RET`·`OVERRIDE_APPLIED` 를 반환값·인자로 바꾼다 — 재사용 호출자(시드·시험)의 숨은 상태를 없앤다.
3. `_attach_krx_truth` 의 `attach` 호출을 `try` 로 감싸 머리말의 약속을 이 파일 안에서 지킨다.
4. 첫날 `cap_lag` 를 전 거래일 시총으로 채우거나, 가중치 0 인 날의 표기를 섹터·시장에서 하나(`None`)로 맞춘다.
5. `_diff_cells` 에 짧은 배열 가드를 넣는다.
6. 수량 NULL 이 0 으로 합쳐지는 것을 칸별 결측 수로 드러낼지 결정하고, 결정을 `docs/formulas.md` 에 적는다.
7. `index_returns` 의 `ffill` 을 없애고 시장 매핑을 코드 대역으로 바꾼다(검증기 D 층과 함께).
8. `script_json` 을 `<` 전체 이스케이프로 바꾸고, 템플릿 치환 순서를 슬롯 먼저·데이터 나중으로 바꾼다.
9. 쓰기를 임시 파일 + `os.replace` 로 모은다.
