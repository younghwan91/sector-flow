# 파일별 심층 리뷰

핵심 소스 파일마다 리뷰 문서를 하나씩 둔다. 경로는 `docs/code_reviews/<원본 경로>.md` 다(예: `scripts/sector_flow.py` → `docs/code_reviews/scripts/sector_flow.py.md`).
문서마다 같은 아홉 절을 쓴다: 개요, 공개 인터페이스, 데이터 흐름, 호출 관계, 불변식·단위·경계, 오류 처리와 종료 코드, 심층 리뷰, 테스트 커버리지, 개선 제안.

- 기준: 2026-12-06 의 `main`(d888ebe). 코드는 줄 번호가 아니라 기호(함수·클래스 이름)로 가리킨다 — 줄이 움직여도 문서가 낡지 않게.
- 방법: 정적 읽기만 했다. 테스트·린터·인터프리터를 돌리지 않았다. 호출 관계·테스트 목록은 직접 연 파일 범위에서 적었고 전문 검색 결과가 아닌 곳은 그렇다고 적었다.
- 등급: `[Critical]`·`[High]`·`[Medium]`·`[Low]`·`[Info]`. 전체 합계 High 4 · Medium 40 · Low 208 · Info 188, Critical 0.

## High

| 문서 | 지적 | 상태 |
|---|---|---|
| `docs/code_reviews/scripts/verify_report.py.md` | 검증 D 층 ④ 가 아무 쌍도 비교하지 않는다 | `AUDIT_MASTER.md` H-3 과 같다 — #119 에서 고친다 |
| `docs/code_reviews/src/sectorflow/collect/run.py.md` | 종목 루프가 인증 실패(`BrokerError`)를 종목 실패로 넘겨 다음 종목이 토큰을 다시 받는다 | 새 지적 — 후속 |
| `docs/code_reviews/src/sectorflow/collect/brokers/kis.py.md` | 위와 같은 결합 — 키 오타 하나로 종목 수만큼 토큰을 요청한다(한국투자는 1분 1회 제한) | 새 지적 — 후속 |
| `docs/code_reviews/src/sectorflow/collect/brokers/nh.py.md` | 위와 같은 결합 — NH 는 새 토큰마다 보안 알림을 보낼 수 있다 | 새 지적 — 후속 |

## 문서 목록

| 원본 | 리뷰 |
|---|---|
| `scripts/ci_plan.py` | `docs/code_reviews/scripts/ci_plan.py.md` |
| `scripts/completeness_gate.py` | `docs/code_reviews/scripts/completeness_gate.py.md` |
| `scripts/cron_run.sh` | `docs/code_reviews/scripts/cron_run.sh.md` |
| `scripts/daily_report.sh` | `docs/code_reviews/scripts/daily_report.sh.md` |
| `scripts/day_cards.py` | `docs/code_reviews/scripts/day_cards.py.md` |
| `scripts/digest.py` | `docs/code_reviews/scripts/digest.py.md` |
| `scripts/_env.sh` | `docs/code_reviews/scripts/_env.sh.md` |
| `scripts/finalize_done.py` | `docs/code_reviews/scripts/finalize_done.py.md` |
| `scripts/freshness_check.py` | `docs/code_reviews/scripts/freshness_check.py.md` |
| `scripts/freshness_check.sh` | `docs/code_reviews/scripts/freshness_check.sh.md` |
| `scripts/krx_calendar.py` | `docs/code_reviews/scripts/krx_calendar.py.md` |
| `scripts/krx_truth.py` | `docs/code_reviews/scripts/krx_truth.py.md` |
| `scripts/ledger_numbers.py` | `docs/code_reviews/scripts/ledger_numbers.py.md` |
| `scripts/_ledger.sh` | `docs/code_reviews/scripts/_ledger.sh.md` |
| `scripts/map_card.py` | `docs/code_reviews/scripts/map_card.py.md` |
| `scripts/ops_ledger.py` | `docs/code_reviews/scripts/ops_ledger.py.md` |
| `scripts/rebuild_history.py` | `docs/code_reviews/scripts/rebuild_history.py.md` |
| `scripts/sector_flow.py` | `docs/code_reviews/scripts/sector_flow.py.md` |
| `scripts/sector_map.py` | `docs/code_reviews/scripts/sector_map.py.md` |
| `scripts/sector_numbers.py` | `docs/code_reviews/scripts/sector_numbers.py.md` |
| `scripts/serve_reports.py` | `docs/code_reviews/scripts/serve_reports.py.md` |
| `scripts/serve.sh` | `docs/code_reviews/scripts/serve.sh.md` |
| `scripts/trust_page.py` | `docs/code_reviews/scripts/trust_page.py.md` |
| `scripts/verify_merge.py` | `docs/code_reviews/scripts/verify_merge.py.md` |
| `scripts/verify_report.py` | `docs/code_reviews/scripts/verify_report.py.md` |
| `site/build.py` | `docs/code_reviews/site/build.py.md` |
| `src/sectorflow/basis.py` | `docs/code_reviews/src/sectorflow/basis.py.md` |
| `src/sectorflow/byo.py` | `docs/code_reviews/src/sectorflow/byo.py.md` |
| `src/sectorflow/caption.py` | `docs/code_reviews/src/sectorflow/caption.py.md` |
| `src/sectorflow/collect/auth.py` | `docs/code_reviews/src/sectorflow/collect/auth.py.md` |
| `src/sectorflow/collect/brokers/base.py` | `docs/code_reviews/src/sectorflow/collect/brokers/base.py.md` |
| `src/sectorflow/collect/brokers/db.py` | `docs/code_reviews/src/sectorflow/collect/brokers/db.py.md` |
| `src/sectorflow/collect/brokers/http.py` | `docs/code_reviews/src/sectorflow/collect/brokers/http.py.md` |
| `src/sectorflow/collect/brokers/__init__.py` | `docs/code_reviews/src/sectorflow/collect/brokers/__init__.py.md` |
| `src/sectorflow/collect/brokers/kis.py` | `docs/code_reviews/src/sectorflow/collect/brokers/kis.py.md` |
| `src/sectorflow/collect/brokers/kiwoom.py` | `docs/code_reviews/src/sectorflow/collect/brokers/kiwoom.py.md` |
| `src/sectorflow/collect/brokers/ls.py` | `docs/code_reviews/src/sectorflow/collect/brokers/ls.py.md` |
| `src/sectorflow/collect/brokers/nh.py` | `docs/code_reviews/src/sectorflow/collect/brokers/nh.py.md` |
| `src/sectorflow/collect/brokers/toss.py` | `docs/code_reviews/src/sectorflow/collect/brokers/toss.py.md` |
| `src/sectorflow/collect/busy.py` | `docs/code_reviews/src/sectorflow/collect/busy.py.md` |
| `src/sectorflow/collect/dart.py` | `docs/code_reviews/src/sectorflow/collect/dart.py.md` |
| `src/sectorflow/collect/equiv.py` | `docs/code_reviews/src/sectorflow/collect/equiv.py.md` |
| `src/sectorflow/collect/fetch.py` | `docs/code_reviews/src/sectorflow/collect/fetch.py.md` |
| `src/sectorflow/collect/__init__.py` | `docs/code_reviews/src/sectorflow/collect/__init__.py.md` |
| `src/sectorflow/collect/kiwoom.py` | `docs/code_reviews/src/sectorflow/collect/kiwoom.py.md` |
| `src/sectorflow/collect/run.py` | `docs/code_reviews/src/sectorflow/collect/run.py.md` |
| `src/sectorflow/collect/shares.py` | `docs/code_reviews/src/sectorflow/collect/shares.py.md` |
| `src/sectorflow/collect/write.py` | `docs/code_reviews/src/sectorflow/collect/write.py.md` |
| `src/sectorflow/demo.py` | `docs/code_reviews/src/sectorflow/demo.py.md` |
| `src/sectorflow/flowmap.py` | `docs/code_reviews/src/sectorflow/flowmap.py.md` |
| `src/sectorflow/josa.py` | `docs/code_reviews/src/sectorflow/josa.py.md` |
| `src/sectorflow/offline_templates.py` | `docs/code_reviews/src/sectorflow/offline_templates.py.md` |
| `src/sectorflow/report_cli.py` | `docs/code_reviews/src/sectorflow/report_cli.py.md` |
| `src/sectorflow/sector_override.py` | `docs/code_reviews/src/sectorflow/sector_override.py.md` |
| `src/sectorflow/storage.py` | `docs/code_reviews/src/sectorflow/storage.py.md` |
| `src/sectorflow/summary.py` | `docs/code_reviews/src/sectorflow/summary.py.md` |
| `src/sectorflow/tui/flow_app.py` | `docs/code_reviews/src/sectorflow/tui/flow_app.py.md` |
| `src/sectorflow/tui/flow_view.py` | `docs/code_reviews/src/sectorflow/tui/flow_view.py.md` |
| `src/sectorflow/tui/ledger_app.py` | `docs/code_reviews/src/sectorflow/tui/ledger_app.py.md` |
| `src/sectorflow/tui/ledger_view.py` | `docs/code_reviews/src/sectorflow/tui/ledger_view.py.md` |
| `src/sectorflow/wording.py` | `docs/code_reviews/src/sectorflow/wording.py.md` |
