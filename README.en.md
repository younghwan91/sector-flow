<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-dark.svg">
  <img alt="sector-flow" src="docs/brand/logo.svg" width="64" height="64">
</picture>

# sector-flow

**Who sold and who bought which sector today — net buying by investor type, as one map.**

KOSPI and KOSDAQ sector flows in a terminal and a browser. Same-period observations, not forecasts.

[![Release](https://img.shields.io/github/v/release/younghwan91/sector-flow)](https://github.com/younghwan91/sector-flow/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[Live demo](https://younghwan91.github.io/sector-flow/) · [Maps by date](https://younghwan91.github.io/sector-flow/d/) · [Guide (Korean)](docs/guide.md) · [Glossary](docs/glossary.en.md) · [Bring your own key](docs/byo/quickstart.md) · [한국어](README.md)

</div>

> **See it in one line, no keys** — in a browser, the [live demo](https://younghwan91.github.io/sector-flow/); in a terminal, `uvx --from git+https://github.com/younghwan91/sector-flow sw-flow --demo` (synthetic demo, no clone, no broker key).

<p align="center">
  <img src="docs/images/map-demo.gif" alt="Flow map time-lapse (synthetic demo) — net sellers on the left, sectors in the middle, net buyers on the right" width="760">
</p>

<p align="center"><sub>Flow map time-lapse, <b>synthetic demo</b> — every number and name in these pictures is random.<br>
Each band is one (investor type, sector) cell; its width is the amount. Sectors are never linked to sectors, nor investors to investors (<a href="docs/formulas.md#8-수급-지도--sectorflowflowmap">definition</a>).</sub></p>

## Quick start

```bash
uv sync
uv run sw-flow --demo      # terminal — no database, no data needed
uv run sector-flow-demo --out ~/sf-demo && uv run python scripts/serve_reports.py --root ~/sf-demo   # flow map and tables in a browser — http://127.0.0.1:8765/
```

You need no key and no data. The first run takes a few dozen seconds to build the synthetic demo; after that it opens at once. Every demo screen carries a `[합성 데모]` label.

## What you see

- **Flow map** `map.html` — investor types that sold → sectors → investor types that bought. Click a type to see only its flows; the "time" view stacks them by date.
- **Terminal** `sw-flow` — today's flows on the first screen, then 27 sectors × 5 windows × 3 markets × 4 investor types; `Enter` drills into stocks.
- **Ledger** `sw-ledger` — who handed over how much, and what stayed unclassified, in won.
- **Web tables** `numbers.html` · `viewer.html` — "Today at a glance" at the top with sector tables, plus the flow viewer.

<p align="center">
  <img src="docs/images/kqflow-today.png" alt="sw-flow first screen — today's flows (synthetic demo)" width="49%">
  <img src="docs/images/web-today.png" alt="Web table 'Today at a glance' (synthetic demo)" width="49%">
</p>

Screens and docs are in Korean. Columns and keys are in [Guide §5](docs/guide.md#5-화면-읽는-법), reading order in [Reading guide](docs/reading-guide.md), and English terms in [Glossary](docs/glossary.en.md).

Financial statements are handled by [fin-checkup](https://github.com/younghwan91/fin-checkup) — an MCP server that reads 17 financial ratios with their formulas, no DART API key needed.

## Why sector-flow?

- **Observations only.** It does not score, rank, or pick. It shows who net bought how much of which sector, and stops there.
- **How unusual is today?** Each day's net buying is placed in that sector's one-year (260 trading days) distribution, with streak lengths.
- **From sector to stock.** The first screen lists each investor type's top stocks; `Enter` opens the rest.
- **One basket.** Net buying, market cap, and returns come from the same set of stocks, so numerators and denominators line up.
- **It checks itself.** Thirteen verification layers recount every report, and mutation tests check that the checks still bite.

## Use your own data

- **Your broker key (BYO)** — fetch the stock list with a Kiwoom key → map-only collection → `sector-flow-byo map --db data/byo.db --out data/map`. Unverified `--broker` adapters for KIS, LS, Toss, DB, and NH are also included. [Quickstart](docs/byo/quickstart.md) · [Broker comparison](docs/byo/brokers.md)
- **Supply-demand DB batch** — build report folders from PostgreSQL/TimescaleDB and self-verify right after saving (`scripts/daily_report.sh`). [Guide §3–§4](docs/guide.md#4-설치와-실행) · [Env vars](ARCHITECTURE.md#44-환경변수)

The BYO collector code lives in `src/sectorflow/collect/` (`sector-flow-collect`).

> **Do not share report folders with third parties.** This repository ships code only, and real per-stock flows cannot be redistributed under KRX and broker terms. Keep real folders on your own machines and use the synthetic demo when showing others ([Guide §4.3](docs/guide.md#43-리포트-폴더를-그대로-주고받는다)). All public pictures in this repository are synthetic demos.

## Not forecasts

- **Same-period observations.** Sector flow indicators were preregistered and tested against future returns and showed no evidence ([Guide §8](docs/guide.md#8-주의--이-숫자들은-예측이-아니다)).
- **Amounts are approximations.** The DB provides net trading volume only, converted via `volume × close`. Market totals exclude preferred shares and REITs.
- **KRX trades only.** Nextrade (NXT) and intraday live feeds are not included. Provisional reports run at 18:10 KST on weekdays and finalize the next morning.

Not investment advice — [Disclaimer](DISCLAIMER.md).

## Works well with

| Repo | What | How it relates |
|---|---|---|
| [kiwoom-client](https://github.com/younghwan91/kiwoom-client) | Python client for the Kiwoom REST API (182 endpoints) | sector-flow's flow data comes from that API. The BYO collector carries its own adapter for the six calls it needs, and kiwoom-client is there when you want to call anything else. |
| [fin-checkup](https://github.com/younghwan91/fin-checkup) | Listed-company financial statement check (17 DART metrics) | Inspect the companies behind a sector that stood out on the map. Opens with no key at the [site](https://younghwan91.github.io/fin-checkup/). |

## Docs

| Doc | What's inside |
|---|---|
| [Guide](docs/guide.md) | Architecture, daily batch, setup, reading screens, definitions, caveats, self-checks, development (Korean) |
| [Formulas](docs/formulas.md) | Canonical formulas for every column and label, code locations, evidence levels (Korean) |
| [Validation](docs/validation/) | Indicator checks and usefulness tests — preregistrations and results (Korean) |
| [Runbook](docs/runbook.md) | Alert-by-alert causes and actions (Korean) |
| [BYO](docs/byo/) | Broker-key collector guide, broker comparison, equivalence benchmarks (Korean) |
| [Changelog](CHANGELOG.md) | Release notes (Korean) |
| [Architecture](ARCHITECTURE.md) | Data flow, module dependencies, external APIs, DB, files, env vars, directory tree (Korean) |
| [Roadmap](ROADMAP.md) | Remaining work, priorities, extension directions (Korean) |

## Contributing

- **Issues** — bugs, questions, and ideas in [Issues](https://github.com/younghwan91/sector-flow/issues); reproduce with `--demo`, not real data.
- **Contributing** — see [CONTRIBUTING.md](CONTRIBUTING.md) (Korean) and [Code of conduct](CODE_OF_CONDUCT.md). Dev commands are in [Guide §10](docs/guide.md#10-개발); security and rights-holder inquiries go through [SECURITY.md](SECURITY.md) (Korean).

## License

MIT · Created by [Younghwan Chae](https://github.com/younghwan91)
