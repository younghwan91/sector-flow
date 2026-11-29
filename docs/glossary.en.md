# Glossary

[Korean original](glossary.md)

Terms used on the screens and in the documentation are collected here. The source of truth for formulas and code locations is [`formulas.md`](formulas.md).

## Investor types

| Term | Meaning |
|---|---|
| Institutions (기관) | The total for financial investment firms, insurers, investment trusts, banks, pension funds, private funds, and other institutions. One of the four investor types in this repository. |
| Investment trusts (투신) | Funds managed by asset management companies (`supply_demand.invtrt`). |
| Pension funds (연기금) | Pensions, funds, and related entities (`penfnd_etc`). The category's precise scope varies by brokerage. |
| Financial investment (금투) | Securities firms' proprietary trading (`fnnc_invt`). Hedging and arbitrage are included, so this category is viewed separately from investment trusts and pension funds. |
| Other corporations (기타법인) | Ordinary corporations other than financial institutions (`etc_corp`). They must be included for the sum across the four investor types to be close to zero. |
| Four investor types (4주체) | Individuals, foreigners, institutions, and other corporations. Their net trading quantities sum to approximately zero: one participant buys what another sells. |
| Net sellers (넘긴 쪽) | Investor types that net sold a sector in the flow map (negative sum over the window). This does not identify where money went. Sector-to-sector and investor-to-investor transfers are not observed ([formulas.md §8](formulas.md)). |
| Net buyers (넘겨받은 쪽) | Investor types that net bought a sector in the flow map (positive sum over the window). In each sector, the seller and buyer totals balance when the residual is included. |
| Residual (잔여) | −(sum of the four investor types). It estimates net buying by KRX categories not displayed, such as other foreigners, and includes the error from approximating amounts with closing prices. It appears as a separate node and column instead of being allocated across the four types. |

## Values and units

| Term | Meaning |
|---|---|
| Net buying amount (순매수 금액) | Net trading quantity × that day's closing price (approximation). The database supplies quantities, not monetary amounts. |
| VWAP | Volume-weighted average price = trading value ÷ trading volume. The `종가·VWAP 환산 차` (closing-price vs VWAP conversion difference) compares two internal calculations, not actual error. It does not explain the difference from Naver's market figures (48 days, maximum 3.12%; conclusion 4 of the [validation document](validation/2026-11-09-market-total-vs-published.md)). |
| Naver market figures (네이버 시장값) | Naver's net buying figures for individuals, foreigners, and institutions by market. Used to cross-check market totals; **equivalence to the original KRX tables has not been verified**. Terms of use remain unverified, so these figures are for internal cross-checking only and are **disabled by default**. Enabled reports display only the percentage difference. Above 5%, the `네이버 시장값과 차이 큼` (large difference from Naver market figures) badge appears. |
| Large volume outside minute bars (분봉 밖 거래 큼) | A stock for which at least 50% of the day's volume falls outside minute bars and the largest investor-type amount is at least 1% of the market's Σ\|investor-type amounts\|. An after-hours block trade is only a possible explanation. The label indicates that differences between the market total and Naver's market figures may reflect differing definitions; the cause is unverified, and the amount may independently be wrong (0/6 candidates before 09-14; [validation document](validation/2026-11-09-market-total-vs-published.md)). |
| Ex-rights marker (권리락 표지) | A marker beside `시총` (market cap) and `시총대비` (relative to market cap) for stocks whose ex-rights event (−10% or less, within 100 days) has passed but whose new shares are not yet included in the listed share count. Market cap is understated and the ratio to market cap is overstated. The values are not adjusted. |
| Trading-value concentration (거래대금 집중) | For a sector accounting for at least 20% of its market's trading value, the share of the two largest stocks and net buying excluding those two (in units of KRW 100 million). A descriptive concentration measure, not tested against future returns. |
| Financial investment ÷ institutions (금투÷기관) | Financial investment's share [%] of institutional net buying. Omitted if the absolute institutional amount is below 10% of Σ\|amounts\| across the four investor types (denominator gate). A negative value means financial investment and the institutional total have opposite signs. |
| New / day N (신규·N일째) | Marker in the one-year percentile extremes list (≥95 or ≤5). The number of consecutive days that the percentile, measured each day using values through that day, has remained at the same extreme. New means today is the first day. Not tested against future returns. |
| Percentage points (%p) | Used for differences between percentages and ratios relative to market cap. |
| One-year percentile (1년 %ile) | The position of the value within its distribution over the latest 260 trading days (0–100). A value of 100 is the largest net buying amount in one year. |
| Inside / outside the usual range (평소 범위 안·밖) | If the displayed integer one-year percentile is above 5 and below 95, it is inside; ≥95 is outside (above), and ≤5 is outside (below). These are percentile descriptions, not judgments. The gray band on the web's `오늘 한 장` (today at a glance) view marks the values at the 5th and 95th percentiles. Not tested against future returns. |
| Nth largest / days since a larger value (N번째·더 큰 날) | Today's rank among the latest 260 trading days in the **same direction** (net buying compared with net buying, net selling with net selling), and how many days ago a larger value last occurred. Restates the percentile in terms of days. Not tested against future returns. |
| Impulse (임펄스) | Cumulative net buying over the interval (KRW 100 million) = Σ(quantity × that day's closing price). Since this is a monetary amount, large sectors tend to have larger values. |
| Acceleration (가속) | Impulse ÷ sector market cap at the end of the interval × 100 [%p]. Adjusts for size and is the default sort order. The physics terminology is figurative. |
| Basket (바구니) | The set of stocks grouped directly into a sector (or market). Returns are weighted by the previous day's market cap; this is not a KRX index. |
| Gross (gross) | Sum of absolute net buying amounts over the interval, Σ\|net buying\|. Used as the denominator for `잔여몫` (residual share) and `최대일몫` (largest-day share) in `sw-ledger`. The ratios are omitted below KRW 100 million. |
| Consecutive net trading (연속 순매매) | Number of consecutive days through today with the same net buying sign. A day breaks the streak if the absolute amount is below 1% of the total magnitude in that day's list. |
| Participation rate (참여율) | Share [%] of a stock's trading value accounted for by this investor type's net buying. Read it together with the neighboring `거래대금` (trading value), not in isolation. |
| Relative return (상대수익) | Stock return over the interval − sector return over the interval [%p]. The baseline is the same value as the table's `수익률[%]` (return) column. |
| Stock selection (종목선정) | A stock score in exploration mode (`e`): the mean of four within-sector ranks for investment trusts + pension funds, recent concentration, negative relative return, and participation rate. Not tested against future returns; the investment-trust and pension-fund component has the opposite sign to the tested relationship. |
| Uniform share (균등) | Baseline for the `최대일몫` (largest-day share) in `sw-ledger`: the share if every day in the interval contributed equally (100 ÷ number of days). A `!` appears when the share exceeds the specified multiple of this baseline. |
| Unfolded view (전개) | A `sw-ledger` screen (`v`) displaying daily net buying for each sector over the interval as a sparkline (zero in the middle, net buying above, net selling below). |
| Scale (눈금) | The `눈금[억]` column in the unfolded view of `sw-ledger`: the monetary amount represented by the top and bottom cells of that row's sparkline, in KRW 100 million. Varies by row. |
| Combined / combined closing price (통합·통합 종가) | From 2026-09-14 onward, daily closing prices and volumes combine the KRX regular session and the aftermarket (until about 20:00). This does not include NXT. |
| Recent concentration (최근집중) | Five-day net buying ÷ net buying over the current window × 100. On the 20-day screen, about 25 indicates an even distribution, while about 100 indicates concentration in the latest five days. |

## Report status

| Term | Meaning |
|---|---|
| Provisional (잠정) | Report made from the same evening's collected values (18:10, retry at 19:10). Titled `마감·잠정` (close · provisional). The final day's return runs only through the collection time. |
| Final (확정) | Report rebuilt on the next trading morning (08:20, retry at 10:20) from values overwritten by the overnight `daily_finalize` job. Titled `마감·확정` (close · final); the folder contains `FINAL.txt`. |
| Rebuilt (재구성) | A report for a past reference date recreated with the current code and database. Not the version originally published on that date. The title contains `·재구성`, and the folder contains `REBUILT.txt`. Dates without a located finalization record are labeled `확정 기록 없음` (no finalization record). |
| Synthetic demo (합성 데모) | Randomly generated report from `--demo`. Unrelated to real markets or stocks; the title includes `[합성 데모]`. |
| Thin sector (얇은 섹터) `~` | A cell with fewer than ten stocks traded over the interval. Do not interpret it as a sector. |
| Exploration mode (탐색 모드) | Screen toggled with `e`. Displays G, selection, product, and composite measures not supported by the tests, with evidence markers. Disabled by default. |

## Evidence markers (증거 표지)

Square brackets next to column names indicate what the values establish about future returns. Abbreviations are used in narrow headers. Definitions are in the [guide §8](guide.md#8-주의--이-숫자들은-예측이-아니다).

| Abbreviation | Full label | Meaning |
|---|---|---|
| `[측]` | `[측정]` (measured) | A measured value. Makes no claim about the future and has not been tested against future returns. |
| `[무]` | `[앞날 증거 없음]` (no evidence about the future) | The rank relationship with future returns was tested, and no evidence was found. |
| `[불가]` | `[판정 불가: G]` (inconclusive: G) | Only two to seven sectors pass the gate on each day, leaving insufficient statistical power. |
| `[반전]` | `[≈섹터 20일 반전: x]` (approximately 20-day sector reversal: x) | x is effectively the reversal of the sector's 20-day return; there is also no evidence about future returns. |
| `[음]` | `[음의 순위 정보·쓸 수 없음]` (negative rank information; unusable) | A negative rank IC was confirmed, but no usable form was demonstrated. |

## Statistics

| Term | Meaning |
|---|---|
| ρ | Spearman rank correlation coefficient, from −1 to 1. |
| IC | Information coefficient. Measures how closely indicator ranks and future-return ranks move together in the same day's cross-section. This repository measures IC using ρ. |
| OLS | Ordinary least squares regression. k is the OLS slope (with an intercept) of return on acceleration, fitted across sectors in the block. |
| k · x · ẍ | k is the slope above; x (미실현, unrealized) is the difference between the fitted line and the observed return; ẍ (풀림가속, unwinding acceleration) is the second-order change in x. |
| G | Mean of the ranks among sectors that pass the gate (not thin, acceleration >0, unrealized >0, and unwinding acceleration >0). Inconclusive; available only in exploration mode. |
| Beta removal (β제거) | `d` on the `sw-ledger` simultaneity screen. Removes the common market movement from each sector series by regression, then measures the correlations again. |
| Circular-shift null (순환이동 널) | Comparison baseline that breaks the pairing by circularly shifting a series in time. If negative-correlation pairs arise by chance, their share is about 50%. |

## Test names (검정 이름)

Names of cells in the preregistered tests. Results are in [`validation/`](validation/).

| Term | Meaning | Result |
|---|---|---|
| Q1 · Q2 | Independently recalculate the payload from raw data and the tables from the payload. | Defects were found and fixed. |
| Q3a · Q3b | Sensitivity to provisional values and approximation error from closing-price conversion. | Provisional G often changes in the final report; KOSDAQ approximations are unstable at sector level. |
| Q3c | Stability of the k and x estimates. | Many days have \|t\|<2. For x and −Δv, ρ is 0.82–0.93. |
| Q3d | Rank IC of acceleration, x, impulse, and G against future five- and 20-day sector returns. | No evidence; G is inconclusive. |
| S1 · S2 · S3 | Future IC of sector investment trusts + pension funds (20 days), foreigners (20 days), and institutions (60 days, divided by market cap). | Failed the discovery stage; no evidence. |
| K1 | Within-sector rank IC of 20-day stock net buying by investment trusts + pension funds, divided by market cap. | **Confirmed negative sign** (t about −6); no usable form was demonstrated. |
| K2 | Twenty-day institutional net buying per stock ÷ market cap. | Passed discovery; confirmation remains unverified. |
| K3 | Twenty-day foreign net buying per stock ÷ market cap. | Failed discovery. |

## Data coverage (자료 범위)

| Term | Meaning |
|---|---|
| KRX only (KRX 단독) | Investor flows, daily bars, and indices cover Korea Exchange executions only. |
| NXT | Nextrade, an alternative trading venue. The figures in this repository do not include its executions. |
| Aftermarket (애프터마켓) | KRX trading from 16:00 to 20:00. Since 2026-09-14, daily high, low, close, and volume include this session, so the daily return runs from the previous day's 20:00 to the current day's 20:00. |
