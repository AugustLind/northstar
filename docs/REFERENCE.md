# Northstar technical reference

For installation and project orientation, start with the [README](../README.md).
Commands in this reference run from the repository root.

A local Oslo stock research dashboard for a long-term investor using Nordnet Norway. You place every trade yourself. Python 3.10+; no Python dependencies or paid AI API.

For **automatic Oracle + GitHub Pages deployment on every push**, see [GITHUB-DEPLOY.md](deployment/GITHUB-DEPLOY.md).

For the Oracle Ubuntu server installer, private SSH access, and optional password-protected HTTPS hosting, see [DEPLOY.md](deployment/DEPLOY.md).

## Open the app

```bash
python3 app.py
```

Visit **http://127.0.0.1:8000/recommendations**. If another copy is running on port 8000, stop it with Ctrl+C first. Hard refresh the browser after updating the code.

The background worker starts with the app, refreshes quotes, builds recommendations and repeats every six hours by default. Results appear automatically; the browser polls every 15 seconds. The browser can be closed without stopping research. Interval and universe are editable in the Research workspace settings.

## Broad scan, top 20 and interactive charts

- The default scan covers **290 Oslo tickers** from the 27 November 2026 listing snapshot. [Snapshot source](https://stockanalysis.com/list/oslo-bors/). Settings accept up to 500 tickers. Older settings migrate to the broader default while retaining custom Oslo symbols and portfolio records.
- Every stock with sufficient fresh history gets five technical analyses: Trend, Momentum, Risk, Timing and Liquidity. The default view shows up to 20 eligible stocks by weighted overall score. If fewer qualify, it shows fewer; it never fills missing places with illiquid or unpriced stocks.
- Sort any view by an individual component, search names/tickers, switch to all stocks or holdings, and open **Explore** for the full breakdown and reasons. The top 20 contains only stocks passing the complete entry policy. Sorting by another component reorders that same selection. Other analysed stocks retain diagnostic component scores without entry ranks.

| Component | Weight | Calculation |
|---|---:|---|
| Trend | 30% | 25 points each for close above MA50, close above MA200, MA50 above MA200, positive 63-session return |
| Momentum | 25% | Clamp 0–100 of `50 + 25 × (0.6 × 3-month return + 0.4 × 6-month return) / max(volatility, 10)` |
| Risk | 20% | Clamp 0–100 of `100 − 0.8 × volatility + 0.5 × maximum drawdown` (drawdown is negative) |
| Timing | 15% | RSI(14) region score, plus/minus MACD versus its signal, minus a price-extension penalty |
| Liquidity | 10% | Clamp 0–100 of `50 + 25 × log10(turnover / turnover floor)`; missing turnover coverage scores zero |

All percentage inputs above are percentage points. Overall is the weighted sum, rounded to one decimal. Ties break by ticker. Components overlap; they are neither independent evidence nor a probability of profit.

Top-20 eligibility and buy eligibility use one policy in `decision_policy.py`: at least 200 fresh daily observations, a matching currency, all four trend conditions, annualised volatility below 50%, daily close less than 15% above MA50, at least 15 valid turnover observations out of 20, and average daily turnover at or above the configurable NOK 250,000 floor. Component scores order passing stocks; they do not bypass these gates. Market capitalisation does not determine the score.

Unowned passing stocks show **Consider buying**. Owned passing stocks show **Hold / monitor** and can qualify for additions. Held stock sell reviews use lower/upper review prices and the combination of negative three-month momentum plus close below MA200. Sell-review overrides exclude a stock from entry ranks and additions. Losing entry eligibility alone does not create a sell signal. Personal confirmation, cooldown, cash, fee and allocation constraints additionally gate quantity plans. Policy versions are saved with reports, plans and new paper cohorts; old reports cannot authorize technical quantities, and old signal-confirmation evidence resets on the first new-policy observation. Saved historical results without a policy version are labelled legacy until rerun.

The explorer downloads up to five years of history (preset buttons cover up to two years; custom dates and zoom can show the full series); line/candlestick views; 1/3/6/12/24-month presets; custom dates; wheel zoom; drag pan; keyboard +/− and arrows; MA50/MA200 and Bollinger overlays; volume/RSI/MACD lower panels; and comparison against another stock normalised to the visible period. Hover/tap shows the daily observations. Candles use OHLC scaled to the adjusted close basis. If OHLC is missing, the chart falls back to a line. Volume remains the provider's share count.

Charts are drawn locally with native SVG and no third-party chart scripts. Full histories load on demand; normal polling sends summaries only. Scan progress reports downloaded/failed counts. Repeated background scans reuse quotes fetched within 20 minutes when they already have the new history format. Throttled provider calls get one bounded retry.

This remains an **unvalidated technical ranking**. Annual company-financial snapshots are supplementary; they do not yet change ranks or establish complete business quality. NewsWeb headline metadata is presented separately; full-report interpretation and suitability are not assessed, and historical ranking experiments remain exploratory and survivor-biased.

## Experimental three-month return ranges

The Research table shows a compact median and 10th–90th percentile scenario range for current top-ranked stocks and tracked holdings. A held stock that does not currently pass the entry policy is labelled not applicable. The same range and its evidence appear in Explore. Estimates never change ranks, actions or quantities.

The estimate replays the current technical entry policy at each available month end using only bars through that date. It uses the stock's own completed outcomes after passing the historical entry screen, measured through the 63rd later Oslo market session. Only dividend/split-adjusted NOK close histories are used. At least 20 completed historical signal outcomes are required; otherwise the view says **Insufficient history**. Samples show the most recent outcomes, and the summary reports sample count, walk-forward interval coverage, and median error against a same-stock historical-return baseline.

Percentiles use linear interpolation: for completed outcomes of −10%, −5%, 0%, 5% and 10%, the p10 / median / p90 values are −8% / 0% / +8%. This example illustrates percentile arithmetic only; it does not meet the 20-outcome display minimum.

The walk-forward check uses only earlier completed observations at each historical estimate date. It reports whether the 10th–90th range covered about 80% of later outcomes and whether the median forecast's mean absolute error was lower than the same-stock baseline. With at least 20 held-out forecasts, coverage between 70% and 90%, and lower median forecast error, the brief labels the result **Initial support**; otherwise it remains **Experimental**. That label never changes rankings, actions or quantities. These are empirical historical scenarios, not a probability guarantee, target price or investment recommendation. The current configured universe can omit delisted stocks, provider adjusted prices may be revised, and monthly 63-session outcomes overlap. The price source is Yahoo Finance's unofficial history endpoint. Personal trading fees and tax are excluded.

## Company fundamentals

Explore a stock to see annual revenue/growth, operating and net margin, operating and free cash flow, debt, cash, equity, share-count changes and a price/annual-EPS proxy when compatible inputs exist. A separate low-concurrency worker checks the configured universe and holdings, prioritising an explicitly requested refresh. Successful records are cached for 24 hours; failed attempts back off for six hours. HTTP 401/403/429 defers remaining requests rather than repeatedly calling a blocked provider.

Data comes from Yahoo's unofficial annual financial timeseries endpoint, the same endpoint family used by yfinance. No new dependency, API key or paid service is required. Coverage varies across Oslo stocks. Each field retains its currency and fiscal period end; retrieval time is separate. Fiscal period end is **not** filing publication time, and the data is **not point-in-time** or suitable for historical validation without additional filing records.

Missing numbers remain unavailable, including when some other fields are known. Ratios require matching fiscal dates and known matching currencies. Annual growth requires a comparable adjacent year. Free cash flow is reported where available; otherwise derived from operating cash flow minus absolute capex only for matching dates/currencies. Price divided by positive annual diluted EPS is labelled an annual P/E proxy, never TTM P/E; it is omitted for stale quotes or currency mismatch. Debt-to-equity is omitted for non-positive equity and must be interpreted in sector context. Share-count increases are flagged for review, not declared dilution, because splits and acquisitions can change counts.

The panel exposes Available / Partial / Stale / Unavailable coverage and the provider link. Annual periods older than 550 days or records not successfully retrieved in seven days are marked stale. Refresh errors retain the original successful data and dates. Records are private entries in the existing SQLite metadata table and survive deployments. AI receives only a compact, dated financial summary where available and cannot invent missing metrics. No financial score is silently blended into technical rankings.

## Company announcements and earnings updates

The **Announcements** tab shows exchange-hosted issuer notices from Oslo Børs NewsWeb, with publication times in Europe/Oslo, original source links, correction relationships, and topic labels. It defaults to your NOK holdings plus the current top 20; switch to holdings only or the configured universe. Each stock’s explorer also shows its latest covered notices and extracted reporting dates.

A separate worker refreshes every 30 minutes. It fetches seven calendar days of NewsWeb metadata, splitting overflowing date windows until daily granularity. A single-day overflow is marked partial rather than silently treated as complete. Notice IDs deduplicate updates; retained metadata is bounded to 30 days and 3,000 notices. Coverage/status, latest successful retrieval and errors stay visible. Failed refreshes preserve the original data and dates. The API returns at most the newest 100 matching retained notices; this is not a complete announcement archive.

The daily summary counts notices published in the last 24 hours and highlights earnings/business updates and headline review flags. Labels are deterministic rules for guidance/risk, reporting calendars, earnings, capital/financing, corporate actions, contracts, ownership, distributions and governance. They do not establish sentiment, an earnings beat/miss or future price impact. Superseded notices are excluded from the daily digest. You can mark notices reviewed; this does not delete them.

Upcoming report/presentation dates are extracted only from explicit full dates on the same text line as a reporting/results label. Missing years, ambiguous multi-date sentences and invalid dates are ignored. At most eight relevant new calendar notices are checked per cycle. Bodies are processed in memory for calendar facts only; full text and attachments are not retained, downloaded or summarised. A newer full financial calendar replaces previously extracted calendar entries. All displayed dates link to the issuer notice and remain subject to subsequent corrections. No extracted event does not mean no event is scheduled.

This is the public NewsWeb website’s undocumented data service, not a licensed completeness guarantee. General publisher news is not ingested. The existing access key protects these API responses. Headlines, dates and limited classifications can be supplied to local AI as evidence, with explicit instructions that headlines are not full reports and cannot override computed ranks. AI input remains bounded to avoid overloading the one-CPU server.

## Free local AI

Ollama is an optional local model runtime. [Official Linux installation](https://docs.ollama.com/linux) and [API documentation](https://docs.ollama.com/api/generate).

After installing and starting Ollama:

```bash
bash scripts/setup-local-ai.sh
```

This downloads `qwen2.5:3b` (approximately 1.9 GB; [model details and licence](https://ollama.com/library/qwen2.5:3b)). Enable **Generate local AI briefings** in Research settings. Choose a different installed Ollama model there if preferred. Hardware and electricity are your costs; no paid API is used.

Northstar calls only `http://127.0.0.1:11434/api/generate`, with a three-minute timeout. It generates a briefing on each research cycle, and you can ask questions on the page. Only the measured report and your notebook notes are supplied; the model has no live web tool. It can use cached NewsWeb headline metadata, not full notice text. AI text is labelled separately from computed signals and cannot change actions. If Ollama is unavailable, the deterministic screen still runs and the page explains the missing AI connection.

AI input is limited to eight selected stocks (named stocks in your question first, then holdings, then ranked candidates), with short notes and rounded metrics. Coverage is included in the prompt; the model does not receive the entire scan’s full records or chart histories. Responses are capped at 300 generated tokens using a 4096-token context. While inference runs, the page disables additional questions. Connection failures, missing models, busy inference and timeouts have separate messages.

## Run continuously on Ubuntu

Stop any foreground copy, then install the user service:

```bash
bash scripts/install-service.sh
```

This writes a unit under your user systemd configuration and enables it. It does not require root. Existing units are not overwritten. To continue across logout and start at boot, enable user lingering if your system permits it:

```bash
loginctl enable-linger "$USER"
```

```bash
systemctl --user status northstar
journalctl --user -u northstar -f
systemctl --user restart northstar
systemctl --user disable --now northstar
```

The computer must be awake and connected to fetch data. This service does not install/start Ollama; its official Linux installation supports a separate Ollama service. Optional server-side email is described below. Mobile push and broker execution are not implemented.

## Portfolio and storage

Enter current shares, weighted average cost, trading currency, thesis and review prices. Zero shares makes a watchlist entry. Norwegian bare tickers such as `KOG` resolve to `KOG.OL`. Shares, average costs and corporate actions need manual maintenance.

- SQLite records, quotes, settings and latest report persist in `data/portfolio.db`, ignored by Git. Stop the app before copying the file for backups. JSON portfolio export is available; JSON import is not implemented.
- Yahoo's unofficial chart endpoint supplies prices and FX. Availability and data-use terms can change. Provider timestamps are visible; stale values retain their timestamps after a failed refresh.
- Quotes/FX older than four calendar days are excluded from NOK valuation. The dashboard labels incomplete totals. Holidays affect freshness.
- Percentage gains are local-currency price returns, excluding fees/dividends/tax/currency effects. NOK totals are current stock values, not cash balance or total portfolio return.
- Local mode binds to loopback. Remote hosting requires the separately configured access-key or reverse-proxy authentication described in the deployment guides; local mode alone does not establish remote authentication. Cross-origin browser writes are rejected.

## Verification

```bash
python3 -m unittest discover -s tests -v
node tests/test_charts.js
node tests/test_ui.js
python3 scripts/build-ui.py --check
for file in static/*.js; do node --check "$file"; done
for file in scripts/*.sh; do bash -n "$file"; done
```

Tests use temporary databases and mocked providers. They cover indicator actions, missing/stale data, currency checks, Oslo suffix handling, liquidity, settings, provider parsing, background analysis persistence and local AI requests. Run `python3 scripts/smoke-browser.py` with Chrome for the isolated authenticated desktop/mobile workflow. Live Yahoo/Ollama connectivity and service startup require checks on the host where those services are available. The deployment workflow separately verifies authenticated API contracts and published assets; see the [development guide](DEVELOPMENT.md#authenticated-release-checks).

### Historical experiments and forward tracking

Strategy lab uses the shared technical entry/exit signals on cached Oslo histories. Monthly decisions use only bars available through each decision date and execute at the next common session close. Holdings remain until the technical exit signal; vacant slots are filled by qualifying entries in score order, up to 20 positions. The experiment uses monthly equal-weight sizing, which can also trim retained holdings. Personal review prices, signal confirmation periods, cooldowns, portfolio allocation limits and personalized quantities are not simulated. Empty selections remain cash. Each buy order incurs the user-stated fixed 79 NOK fee, regardless of share count. Starting capital defaults to 100,000 NOK and is configurable because fixed costs depend on account size. Optional extra slippage defaults to zero and applies in both directions; selling commission is configurable (default zero, no assumed broker tariff). Strategy return includes these simulated costs. The primary comparison uses OSEBX gross-return index closes from the exact strategy start and end sessions; its return is `100 × (index_end / index_start − 1)`. Strategy return is measured over those same sessions, including costs already charged by the start session. Displayed excess is matched-period strategy net return minus index gross return in percentage points, not risk-adjusted alpha. Index costs are unavailable because this is not an investable fund. The comparison is withheld if any required index date is missing; no values are forward-filled. Results also retain the same-stock-basket series as a secondary comparator. Neither side assumes terminal liquidation.

This is a survivor-biased, complete-case experiment on today's universe, not validated market performance or a point-in-time fundamental/news backtest. Adjusted historical prices can change; adjusted close times raw volume approximates historical turnover. Incomplete histories and missing common sessions are excluded. Taxes, cash interest and market impact are omitted; sale commissions use the entered experiment setting. The experiment uses fractional stock allocations; actual purchase previews use whole shares. Both strategy and benchmark enter at the next common close; the benchmark pays 79 NOK for each constituent. Rebalancing reserves fees for potential buys, only charges actual positive-value buy orders and leaves unused fee reserves as cash. Histories now request five years with a 200-observation warm-up and up to 756 dated test sessions. Stocks without complete reference-calendar coverage are explicitly excluded; recent IPOs do not shorten the entire test.

Every newly completed scan automatically appends an immutable recommendation cohort to SQLite, including capture time, ranks, actions, scores and quote timestamps. No existing report is backdated. Paper tracking uses the first later daily close as hypothetical entry and only reports returns after another later observation, with the fee model and order budget frozen at capture time. New cohorts charge 79 NOK once per purchase, use whole shares and keep residual cash; selling fees are not modelled. Each order uses the saved purchase budget, or a 100,000 NOK cohort divided equally across the selected stocks when no purchase budget is set. Existing cohorts keep their original labelled percentage assumptions. Missing members prevent cohort totals. Independent cohorts overlap; they are not a funded, rebalanced account and never modify real holdings. The UI shows the latest 60 cohorts; earlier rows remain in the server database.

### Portfolio fit

Buy and sell costs are saved assumptions for trade guidance. The buy fee defaults to 79 NOK per order for existing and new profiles and can be edited; it is not a claim about every Nordnet tariff. The sell fee is blank/unknown until entered. Sale scenarios show estimated per-order fees and net proceeds only when that assumption is present; otherwise they show gross proceeds and state that the fee is unknown. For a buy of `n` whole shares at quote `P` with budget `B` and fee `F_buy`, shares are `max(0, floor((B - F_buy) / P))`, order cost is `n * P + F_buy`, fee drag is `100 * F_buy / (n * P)`, and fee-only break-even price is `P + F_buy / n` when `n > 0`. For a sale of `m` shares at `P` with entered fee `F_sell`, estimated net proceeds are `m * P - F_sell`; when `F_sell` is unknown, only gross proceeds `m * P` are shown. These estimates exclude tax, spread and execution differences.

The Portfolio fit page evaluates the current technical top 20 against manually tracked cash, a purchase budget, maximum stock and sector weights, a cash reserve and the saved buy-fee assumption. Allocation defaults are illustrative, not allocation advice. The editable fixed fee replaces the earlier illustrative percentage fee; it is not added on top and is not a claim about every Nordnet tariff. All settings and user-entered sector classifications are persisted privately in Oracle SQLite, included in notebook JSON exports, and preserved across deployments. An exact-symbol company-data worker attempts public sector lookup. Fresh sourced classifications apply automatically unless manually overridden; unavailable, expired or unknown sectors prevent sector clearance. The page supports cash-only starting portfolios. Legacy USD holdings require fresh USD/NOK for valuation but are excluded from correlation comparisons.

Purchase previews use whole shares, include the entered buy-fee assumption within the entered budget, and calculate weights using holdings plus cash after that fee. They also show the fee as a percentage of stock value and the price rise needed to recover the purchase fee alone. Sale scenarios show net proceeds only when a sell-fee assumption is entered; otherwise proceeds remain gross and the fee is identified as unknown. The displayed maximum purchase value is the pre-cost stock-value ceiling, not a suggested investment amount. Missing/stale prices block sizing. Existing exposure warnings, sector bars and each candidate's strongest measured correlation to another NOK holding are visible. Correlations require 60 matching daily return intervals (up to 126); unavailable or constant series remain unknown. They are historical context, not a diversification guarantee.

Market ranks, historical experiments and paper cohorts remain unchanged by these constraints. Portfolio-fit candidates are checked one at a time using the entered purchase budget; passing an individual preview does not guarantee an allocation in the ranked shared-budget plan. A candidate clears the page only if its current technical buy signal and its hypothetical purchase both pass. Previews do not place orders or change cash, shares or cost basis. Update these manually after Nordnet trades. Local AI receives bounded portfolio context and calculated allocation previews, with unknown-data limitations.

### Importing current Nordnet holdings

In Portfolio & watchlist, choose **Import Nordnet CSV**, select your current holdings export, and preview it. The parser supports the Norwegian `Navn`, `Valuta`, `Antall`, `GAV` table, including UTF-16 tab-separated files named `.csv`, UTF-8/Windows-1252 text and Norwegian decimal commas/spaces. It accepts up to 500 rows / 256 KiB. This importer supports NOK Oslo holdings, not transaction-history reconstruction. Unsupported or invalid rows remain visible and cannot be imported.

Exports without tickers are matched using saved user-confirmed names, unique cached company names, or unique names differing only in a legal suffix such as ASA. Ambiguous matches require choosing a ticker/share class. Every upload requires reviewing and applying selected rows. Confirmed mappings are remembered privately on Oracle. Ticker selections can be typed or chosen from cached company names. No Nordnet password, account connection or automatic broker synchronisation is involved.

Applying replaces selected quantities and GAV instead of adding shares; repeated uploads do not double-count. GAV is imported unchanged, without adding another 79 NOK purchase fee. Notes and review levels are preserved, bare tickers reuse existing holdings, and omitted holdings and tracked cash stay unchanged. Use a consolidated export for a stock held across accounts: importing a single account replaces that stock's tracked quantity. Duplicate tickers/ambiguous existing bare/.OL aliases are rejected atomically.

Uploads go only to the authenticated Oracle API; filenames are not sent and raw files are not stored or committed. A single parsed preview is held privately in SQLite, expires for application after 15 minutes and is replaced by the next upload. Holdings changes after preview invalidate it. Applying consumes the token, updates all selected rows in one database transaction and queues a market scan. The last import stores only its timestamp and count alongside saved holdings/name mappings.

### Clear buy and sell quantities

**Plan a sale** in Portfolio models a sale you are considering alongside the existing holding assessment. Use the latest dated quote for selling soon, or use a limit price you enter. A saved upper review price above the latest quote pre-fills the limit. To trim, choose a target portfolio weight. A holding above its stock limit defaults to that limit. Sizing uses the latest complete portfolio valuation before costs, rounds up to whole shares, and is capped at the shares in the selected entry. For example, a 30-share position at 100 NOK in a 10,000 NOK portfolio needs a sale of 10 shares to reach 20%.

For a cash goal, the plan rounds up to whole shares using the planned price and one saved selling fee. Cash goals and proceeds use the stock’s trading currency. A nonzero NOK fee is converted for USD holdings only with a current exchange rate. If the fee is unavailable, the estimate uses gross proceeds. If the cash goal exceeds the proceeds from the full holding, the plan shows the maximum available and reports the net shortfall when the fee is known. Exiting uses the full recorded quantity, including any fractional balance. All proceeds are estimates before tax, and the investor places any order separately.

Recommendations and Portfolio fit show the same **Share-count plan**; Portfolio & watchlist has a shortcut to it. Buy quantities share the single saved purchase budget. Orders are allocated by technical rank, use whole shares, include the saved buy fee once per buy, and respect the selected stock/sector/cash-reserve limits. Potential later order fees are reserved when sizing allocations. Cash from hypothetical sales is not available to this buy plan. Some budget may remain unused. Independent stock previews are labelled separately from the funded plan.

The maximum purchase fee / stock-value setting starts at an illustrative 2%; small orders that exceed it receive a zero quantity and an explanation. This setting is editable in Portfolio fit and also applies to standalone previews. Existing holdings can receive additions when their Hold / monitor card meets the same strict technical buy screen as a new position. A holding with a sale-review quantity cannot receive a conflicting buy. Missing classification, stale reports, insufficient cash or unknown prices prevent clearance; fractional/duplicate holdings require manual review.

Sale quantities are separate, gross review scenarios. A current sell/profit/price-level signal sizes an illustrative 25% review of held shares (editable 0–100%, rounded up, with 0 disabling that rule). Then position, sector and cash-reserve limits can require further reductions; the same shares are never counted twice and quantities never exceed the whole shares held. Sector and reserve trims use largest remaining holdings first. Allocation math can work without a current technical report when portfolio prices are usable; technical-signal sizing cannot. Sector trimming requires all holdings classified.

Sell review shows a fee-inclusive break-even only for a supported fresh NOK quote, a positive saved average cost basis, and entered buy and sell fee assumptions. With average cost `C`, held shares `n`, estimated buy fee `F_buy` and sell fee `F_sell`, the reference is `C + (F_buy + F_sell) / n`; fees are spread over the current holding for illustration. Imported GAV is retained unchanged, so the editable buy fee is only an estimate of acquisition costs, not a reconstruction of historical charges. If either fee or the basis is unknown, break-even is withheld. This price does not predict recovery and is not a reason by itself to hold. The practical limit reference is the current quote, with provider, timestamp and age; it is not a promised execution price, and a limit order can remain unfilled. Stale or unsupported quotes withhold both precise references. A separate target appears only when the investor has saved an upper review level; the plan does not invent a target. Quantity remains governed by the existing technical review, portfolio constraints and ledger reconciliation rules. No order is placed; the investor chooses whether and how to trade.

Each row shows shares owned, shares to consider buying/selling, shares remaining, reference quotes, order costs or gross proceeds, and the calculation reason. Sale quantities and proceeds exclude unknown selling fees and tax. They are rule-based scenarios, not optimal quantities, return forecasts or automatic orders. Buy and sale scenarios are separate: recalculate after trading and update holdings/cash. All calculations are read-only. Local AI receives calculated share quantities and is instructed not to invent sizes.

### Six reliability improvements

1. **Activity & cash ledger.** Import a separate Nordnet transaction-history file (up to 500 rows/256 KiB) through an explicit column mapper. Map signed NET cash including actual broker charges. Supported NOK events: buys, sales, dividends, deposits, withdrawals, fees and interest. Splits require an explicitly mapped ratio and zero net cash; see [account performance](#ledger-derived-account-performance). Unsupported transfers and other currencies stay visible and are not inferred. Initialize from verified current holdings and cash with an end-of-day cutoff; earlier/same-day events are stored as history only, later new events update shares, weighted-average book cost and cash atomically. This is not FIFO/tax accounting. Broker IDs deduplicate imports; without IDs, economic fields plus within-file occurrence are used, and overlapping identical transactions can be ambiguous. Duplicate IDs with conflicting values and oversales are rejected. Manual financial edits/holdings imports require reconciliation; notes remain preserved. A broker cash check compares a reported balance without overwriting cash. Known mismatches withhold quantity plans. Reinitializing a verified snapshot preserves history and cannot precede already imported event dates.

2. **Longer dated validation.** Historical runs execute in a single background job on Oracle, expose dated progress, retain the previous result on errors, and can be revisited after closing the browser. A restart interrupts rather than resumes an unfinished experiment. Five-year histories, fixed-rule forward decisions, chronological calendar-year return slices, and OSEBX.OL gross-return index comparison when every date is available. The independent OSEBX GR reference is [Euronext NO0007035327](https://live.euronext.com/en/product/indices/NO0007035327-XOSL). This is an index, not a traded fund; fund costs are not included. No benchmark forward-fill, future financial data or claim of proven returns. The optional robustness view selects among four fixed variants using training metrics only, with limitations described below. Today's universe, missing delisted stocks, revised prices, fractional historical allocations and complete-case selection remain limitations.

3. **Annual company assessment.** Dated positive/negative checks on revenue growth, income, cash flow, equity, margins and net cash, with missing/stale data never passing. Sector context limits industrial checks, especially for Financials. Peer valuation requires at least three other issuer groups with the same sector/fiscal period and usable matching-currency annual EPS/quotes. Annual P/E proxies are not TTM or proof of cheapness. These are supplementary and do not contaminate historical technical tests.

4. **Steadier suggestions.** Default requirements: two distinct observed market sessions, 24-hour persistence, seven-day cooldown after recorded trades, and a 20% material size-change threshold for a new alert. All are editable in Portfolio fit. Refreshing repeatedly within one market session does not add confirmation. Signal-based buys/sale-review sizes wait; allocation-limit trims remain separate mathematical scenarios. Changes are labelled New/Updated/Unchanged/Withdrawn; cumulative small changes are measured against the last material size. Ledger trade dates drive cooldowns; unrecorded trades cannot be inferred.

5. **Sourced identity/sector metadata.** A low-rate daily public exact-symbol Yahoo search attempts company names/sectors/industries; a public Stock Analysis company-profile fallback verifies the exact Oslo ticker/exchange and reads sector, industry and ISIN where available. Sources, dates and errors are retained. Each provider backs off when blocked or rate-limited; no login or access-control bypass is used. User sector overrides win; provider classifications expire after 30 days and unknown coverage is never guessed. Known WWI/WWIB and ODF/ODFB issuer mappings combine exposure for company limits across share classes. Other issuer relationships remain explicitly unverified. Public-provider failures leave the manual fallback available.

6. **Daily overview and alerts.** The default hosted landing page shows three priority reviews, source-linked issuer notices/earnings dates, share-count changes, data problems and reconciliation issues. Alerts are deduplicated, can be marked read and retain up to 200 entries / 30 days. Optional desktop notifications require a user gesture and browser permission, are limited to three new reviews per refresh, and require an open signed-in dashboard tab. They are disabled by default. Optional server-side email sends confirmed share-count plan changes, recent issuer and annual financial reviews, and significant historical or long-term holding risks through your configured SMTP provider, without an open browser. See the setup below. SMS/Telegram delivery is not implemented.

Private ledger, classifications, previews and alerts live in Oracle SQLite and survive deployment; no broker files, account credentials or filenames are published. All new APIs use the existing access-key/origin protection.

### Email alerts

Deploy the updated backend and dashboard, then run this **in your Oracle SSH terminal**, from the Northstar checkout:

```bash
python3 scripts/setup-email.py
```

The helper asks for your provider's SMTP hostname, port, TLS mode, username, sending address, recipient and password/app password. Password entry is hidden. It installs a root-readable `/etc/northstar-email.env`, adds a systemd drop-in and restarts Northstar. It preserves `/etc/northstar.env` and the portfolio database. Never paste SMTP passwords into chat, GitHub variables, source files or the dashboard. Provider credentials and outbound SMTP connectivity are required; Northstar does not create an email account or choose a provider for you. SMTP authentication must be supported by your account; OAuth-only SMTP is not implemented.

In **Daily overview → Email alerts**, select **Enable email alerts** if paused, then **Send test email**. Check the status, inbox and spam folder. Settings, pause and test controls require the existing Northstar access key. Pause persists across restarts; a message already in flight may still arrive. Review emails include source timestamps and supporting links. Long-term designations never suppress significant risk warnings; those emails explain that the designation does not itself recommend a sale. Missing or stale source data is withheld. Status reports acceptance by the SMTP server, which does not guarantee inbox delivery.

The email worker checks once per minute and wakes after completed scans. It uses confirmed, nonzero quantities from the current shared-budget plan, including configured confirmation/cooldown rules, cash, allocation, reconciliation and fee constraints. Set those portfolio inputs before expecting stock alerts. A scan is still scheduled at your configured research interval; email polling does not create new market data. Notifications include ticker, direction, shares, quote/report dates and the sizing reason. They exclude your access key, SMTP credentials, position-level portfolio inventory and AI commentary. The Sunday summary also shows current quoted account value, latest-session and seven-day investment performance, and cash when the ledger is reconciled. Session and seven-day performance exclude external cash flows and are withheld when the required ledger or price coverage is incomplete. Up to 50 updates are grouped into one email; tests are separate, take priority over stock updates, and can send even if research or plan generation fails. Identical change IDs and small sizing drift are deduplicated across scans and restarts. Important updates receive new IDs. Withdrawals are emailed only when the original suggestion was accepted by the mail server.

An SQLite outbox preserves failed deliveries and retries with backoff from one minute up to one hour. Each retry rechecks the live plan; outdated, stale, withdrawn, conflicting or newly blocked suggestions are cancelled. Pending withdrawal notices survive subsequent scans while the original suggestion remains absent. A pause cancels pending deliveries; resuming may email still-current suggestions that were never sent. Sent event IDs remain in the private database for deduplication, and changing the provider/sender/recipient starts a separate delivery history. A crash or ambiguous SMTP timeout after acceptance can cause a duplicate; SMTP does not provide exactly-once delivery. TLS certificate checks are mandatory; only STARTTLS and implicit TLS are supported. No new Python package is needed.

For manual configuration, the service loads these variables from `/etc/northstar-email.env`:

| Variable | Value |
|---|---|
| `NORTHSTAR_EMAIL_ENABLED` | `1` to allow delivery; absent/`0` disables it |
| `NORTHSTAR_SMTP_HOST` | Provider SMTP hostname, without a URL scheme |
| `NORTHSTAR_SMTP_PORT` | Usually `587` for STARTTLS or `465` for implicit TLS; follow your provider |
| `NORTHSTAR_SMTP_SECURITY` | `starttls` or `ssl` |
| `NORTHSTAR_SMTP_USERNAME` | SMTP account username |
| `NORTHSTAR_SMTP_PASSWORD` | Provider-issued SMTP password or app password |
| `NORTHSTAR_EMAIL_FROM` | One authorized sending address |
| `NORTHSTAR_EMAIL_TO` | One recipient address |

After manual edits, restart the service. `GET /api/email` exposes only configuration readiness, safe delivery errors, queue counts and timestamps; it never returns SMTP credentials or email addresses. `POST /api/email/settings` accepts `{ "enabled": true }` or `{ "enabled": false }`. `POST /api/email/test` queues a test, limited to once per minute. No public email-sending endpoint exists.


## Research workspace and expanded diagnostics

Signed-in visits open **Portfolio**. Choose **Candidates** from the same navigation
to see up to five qualifying buys in shared-budget trade-plan order. Each idea explains
which limits its sizing meets and links to its Research analysis. A valid empty list
has its own state, separate from stale research and missing sizing evidence.
**Keep or switch** compares the current portfolio with a single reviewed sale
and the highest-ranked purchase that can use its net proceeds. It shows both
orders, entered fee assumptions, cash and reserve weight, and the affected
company and sector weights. The candidate must need funding to meet
the buy rules, and both orders must leave the portfolio within the configured
limits. The comparison uses current quotes and excludes taxes. Missing fee
or sizing inputs can make the comparison unavailable.
**Overview** groups priority reviews with email, issuer notices and methodology.
Legacy hashes such as `#fit`, `#activity` and `#announcements` still open the
appropriate workspace and expand their section.

Portfolio opens on Today’s performance for recorded holdings and cash. The chart compares
the previous Oslo session close with the latest session quotes. Before quotes arrive
or on scheduled closures it shows the last completed session when priced, with a
coverage warning for missing open-session quotes. The chart shows the change between
those two valuations. Account P&L includes booked dividends and fees through net
broker cash and separates deposits and withdrawals. The return percentage assumes
end-of-day external cash flows. Holding movements use the same share count at both
prices and translate USD holdings with dated USD/NOK. Missing prices and splits
can withhold the comparison.

Overview leads with a NOK valuation of recorded cash and held assets using the latest
stored provider quotes, with the reporting date and quote timestamp shown. It is a quote
valuation, not a live broker balance. The latest stored quote remains visible when a
refresh has not produced a newer value, with its timestamp shown. Session movement uses
the latest stored session prices and is withheld when recorded transactions make the
comparison unreliable. Account return includes recorded deposits and withdrawals. When
verified opening history is unavailable, the overview estimates a start after the latest
long gap in shared stored prices and reconstructs opening holdings and cash from current records
and recorded transactions. Such a result is marked estimated; missing earlier or
unrecorded activity can affect it. Dates end at the last completed priced day.

Research retains the existing five-component ranking and entry/exit policy.
Additional diagnostics do **not** alter rankings, share quantities or email rules.
A new completed scan populates them in saved reports; older reports remain readable.

- Returns use 5, 21, 63, 126 and 252 daily intervals. Missing horizons stay unavailable.
- Volatility uses sample standard deviation of daily simple returns, annualised
  with 252 sessions. Rolling chart volatility uses 20 return observations.
- Risk diagnostics use at most 252 daily returns (253 closes). Drawdown measures
  peak-to-trough loss; recovery measures the gain needed to regain the window peak.
  Underwater duration counts observed sessions, with history truncated at the window.
- Historical daily 95% VaR uses the linearly interpolated empirical 5th percentile.
  Expected shortfall averages exactly the worst 5% probability mass, including a
  fractional boundary observation. Both are displayed as nonnegative losses and
  describe the sample; neither is a forecast or an upper bound on loss.
- ATR and ADX use Wilder's 14-interval smoothing and require valid high/low/close
  history. ADX measures directional strength, not whether the direction is positive.
  Relative volume divides the latest observation by the preceding 20-session mean;
  missing volume is not treated as zero.
- Trend fit is the R-squared of a 63-close log-price regression. Efficiency divides
  the absolute 20-interval net change by total absolute changes. Range position uses
  up to 252 closes, not intraday highs/lows or projected support/resistance.
- The chart supports price/log/percentage scales, EMA20, MA50/200, Bollinger bands,
  volume, RSI, MACD, drawdown and rolling-volatility panels. MACD lines require 26
  observations; its signal requires 34. Scroll/keyboard zoom, drag/keyboard pan,
  date fields and a full-history position slider share the same selected window.
- Selected-period statistics recalculate from displayed closes. Risk ratios assume
  zero risk-free return and exclude fees. At least 20 return observations are needed
  for VaR, expected shortfall and Sharpe display.
- Comparisons align on shared UTC dates and anchor at the subject's close on the
  first shared date. Missing dates remain gaps. Return differences use that shared
  period; correlation and beta require at least 20 shared-date return intervals.
  Gaps can make these intervals longer than one trading session.

Loaded-history drawdown in the chart panel can include a peak before the visible
window. Selected-period maximum drawdown starts at the first displayed close.
The price basis, provider timestamp and sample sizes remain visible. Adjusted
provider prices may reflect distributions and corporate actions; these statistics
are not a reconstructed account performance record.

Indicator references: [ATR and true range](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/atr),
[historical expected shortfall methodology](https://arxiv.org/abs/2005.12593).


## Portfolio risk and hypothetical scenarios

Portfolio now includes a historical covariance model, holding-by-holding risk
contributions, correlation matrix, concentration and equity/FX/sector shocks.

- All holdings require fresh matching-currency quotes and complete current NOK
  valuation. USD holdings require a fresh USD/NOK quote. Current NOK cash is included
  as a zero-return asset; USD-denominated cash is not inferred.
- Daily returns are keyed by **both** start and end UTC dates. Every held asset must
  share at least 60 identical intervals; at most 252 are retained. USD return conversion
  requires FX on both original stock endpoints and never bridges a missing FX day.
  No incomplete sub-portfolio is renormalised into a purported full-portfolio result.
- Current weights remain fixed in the historical proxy through hypothetical daily
  rebalancing. This is not account history. Volatility uses sample covariance and
  252-session annualisation. Variance contribution is `w_i * Cov(r_i, r_p)`;
  the variance share divides by portfolio variance. Shares sum to 100% when variance
  is positive; hedges may contribute negatively. Flat portfolios have no defined
  percentage attribution. Volatility contributions sum to portfolio volatility.
- Correlations use the same full-portfolio sample. Up to 24 largest holdings are
  displayed in the matrix; **all** holdings remain in the covariance model. Flat
  series have no correlation. Known issuer share classes are combined for company
  concentration; inverse-HHI effective company count excludes cash.
- Scenario shocks change current market values only. Stock and FX changes multiply:
  `NOK change = current value * ((1 + stock shock) * (1 + FX shock) - 1)`.
  FX applies only to USD-denominated holdings, not guessed company revenue exposure
  or corporate hedges. The largest classified sector scenario excludes unknown
  classifications. Scenario controls never update holdings, cash or trade records.
- Benchmark beta/correlation require 60 matching portfolio/OSEBX return intervals.
  Neither betas nor shocks are predicted future losses or diversification guarantees.
- The adjustable risk warning level defaults to 20%. It flags historical 95% daily VaR,
  worst-5% tail loss, proxy drawdown, portfolio shock losses, and long-term holding
  shock losses at or above that percentage. These are review prompts, not guaranteed
  loss limits; long-term designation never hides risk or removes a holding from review.
  Long-term status is stored per position. The one-time schema migration assigns existing
  rows `false`; later holdings imports update quantities and basis while preserving it.

The covariance relationship is described in the [CFA Institute portfolio risk
reading](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-risk-return-part-1).

## Financial trends, sector comparisons and stock summary

Explore shows up to four reported annual periods for revenue, operating margin,
operating/free cash flow, debt, cash and share counts. Charts retain actual fiscal
period spacing and break lines across missing annual intervals. Amount charts
require known matching currencies throughout; tables retain the reported values
when a comparable chart is unavailable. Derived margins/cash-minus-debt/FCF require
same-period, same-currency inputs. A reported FCF observation takes precedence over
OCF minus absolute capex. Growth requires consecutive annual periods 300–430 days
apart; revenue CAGR uses positive endpoints and actual elapsed years.

Sector peer tables cover revenue growth, operating/net margins, free cash flow
margin, debt/equity and the current-quote/annual-EPS P/E proxy when available.
Comparisons require at least three **other issuers**, matching sector and exact
fiscal end date, fresh statements, and compatible quote/EPS for P/E. One share class
per peer issuer is counted. The percentile measures magnitude relative to other
issuers, with half credit for ties; higher does not always mean better. Financial
companies omit industrial operating-margin, cash-flow and leverage comparisons.
Missing/stale observations are excluded. Source dates, missing coverage and the
non-point-in-time nature of these snapshots remain explicit.

Each stock has a deterministic summary of the saved technical signal, entry
conditions, invalidation/held-stock exit rules, annual financial risk flags and
current shared-budget quantities. It uses the report's saved turnover floor rather
than substituting a default. Stale reports/quotes suppress qualification. Existing
entry, confirmation, cooldown, allocation and email rules are unchanged. A change
in entry qualification is not itself an automatic sale instruction.

## Chronological holdout and execution sensitivity

Strategy lab's optional robustness run evaluates a fixed grid: 10 or 20 positions,
rebalanced every 1 or 3 calendar months. It splits the available experiment into
approximately 70% training and 30% later holdout, with at least 20 sessions per
segment. The selector receives **training metrics only**, maximising training
Sharpe at zero risk-free rate, then training return, with deterministic ties.
Holdings carry across the boundary and holdout wealth is normalised at the preceding
close. Dates and sample sizes are shown. No future bars or current provider turnover
enter a historical signal; simulations reuse only compact causal signal results.

Four-variant holdout results and selected-variant runs at an extra 25/50 bps
slippage (capped at 200 bps total per direction) are sensitivity diagnostics, not
independent validation samples. The baseline full-period chart remains the fixed
20-position monthly experiment. Performance adds CAGR (at least one year), volatility,
Sharpe/Sortino at zero risk-free rate, drawdown, underwater duration, average invested
weight and cumulative half-gross turnover. Per-order sale commission is configurable
from 0 to 10,000 NOK; actual negative-value moves are charged once per sell order.
Fee reserves leave residual cash. The strategy and buy-and-hold basket are not
terminally liquidated. Sale fees are an **experiment** setting; they do not alter
real share-plan estimates or retroactively change saved paper-cohort assumptions.

This is retrospective chronological validation, not a claim that the historical
holdout was never previously inspected. Repeatedly tuning against it contaminates
an unseen-test claim. Today's survivor universe, complete-case eligibility, revised
prices and absent point-in-time/delisted records remain material limitations.
The temporal isolation principle is also explained in the [time-series split
reference](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html);
Northstar implements it with the Python standard library, without a new dependency.

## Chart context, preferences and exports

The explorer can compare against OSEBX GR directly and show a lower-panel relative
price ratio rebased to 100 at the first shared date. It is a ratio of cumulative
performance factors, not an arithmetic return difference or a forecast.
Dividend and split markers come from the cached provider chart-events payload;
earnings/reporting markers use explicit dates from retained issuer notices, with
superseded/corrected calendars removed. Upcoming dates appear in source details.
Historical issuer event coverage is bounded by retained notices, not a complete
archive. No date is inferred from a fiscal year end. Marker dates must match an
observed UTC chart date; event source links and original dates remain visible.
Dividends are never added again to already-adjusted closes.

CSV export contains only the selected observations and full-history-warmed
indicators, with missing fields blank. SVG export is standalone and retains chart
styles. Appearance, overlay, panel, relative time-window and benchmark preferences
are saved in browser local storage; credentials, portfolio records and individual
stock selections are not included. API access keys remain in session storage.

## Private system health and email history

Overview shows research freshness and provider failures, usable quote coverage,
annual financial coverage, issuer feed state, worker-thread presence and email
readiness. Research schedules overdue by more than five minutes receive attention.
It exposes coverage/readiness, not proof of investment quality or guaranteed worker
progress. Full detail uses authenticated `GET /api/system-status`; public
`GET /api/health` remains only `{ "ok": true }`.

Recent delivery history includes kind/symbol, state, attempts, retry time and SMTP
acceptance time for the current destination. It omits credentials, addresses, payloads
and raw provider exceptions. A generic historical failure message accompanies the
safe current SMTP diagnosis. `GET /api/email/history`, `/api/portfolio-risk` and
`/api/stock-summary?symbol=...` also require the existing access key. A sent outbox
state means SMTP accepted the message; inbox delivery cannot be established from it.


## Ledger-derived account performance

Portfolio distinguishes **Account performance** from the existing current-weight
historical proxy. Account P&L uses opening holdings, imported dated events, actual
net broker cash and dated prices. If no verified opening exists, the overview estimates
an opening from the oldest shared stored price date and recorded transactions. The proxy
remains a hypothetical daily rebalanced portfolio and is never substituted.

- **Today’s performance** uses Europe/Oslo reporting dates. During a regular Oslo
  session it compares the latest same-session quotes with the previous scheduled
  close. On scheduled closures and before the first quote during the 15-minute
  opening publication window, it shows the dated last completed session. After the
  window, or once a held security or the Oslo benchmark quotes, missing session
  quotes or required closes leave a coverage gap. The chart
  shows the two measured endpoints. Its ending value excludes net deposits and
  withdrawals. The percentage applies the day-end cash-flow convention. Net
  dividends and fees are included in the ledger cash movement. Holding price changes
  are per share in NOK, use dated FX, and adjust for matched splits.
- **Last 7 days** covers seven Oslo calendar dates including today, with a
  starting valuation at the preceding close. Before the first session quote
  during the opening publication window, the chart ends on the latest valuation
  date. On scheduled closures the chart uses prior closing prices and includes
  ledger activity on its recorded date. Missing required prices on open sessions
  leave a coverage gap. The chart deducts cumulative net deposits and withdrawals
  from account value. The percentage links daily returns using the same day-end
  cash-flow convention as Today, and holding movements use the same per-share NOK
  basis.
- A verified opening plus recorded events provides the strongest result. The overview
  does not require manual reconciliation: it estimates an opening after the latest long
  gap in shared stored prices, using current holdings, cash and recorded events when a
  verified opening is absent or no longer matches.
  Unknown transfers, missing trades, unsupported currencies or unrecorded activity can
  make that estimate incomplete.
- New verified openings save quantities and weighted-average cost bases, plus an
  append-only opening checkpoint. Existing openings can reconstruct quantities by
  reversing accepted post-cutoff events from reconciled current holdings. They cannot
  reliably recover historical average costs across closed/reopened positions; realised
  book P&L stays unavailable rather than inventing a basis.
- Completed-session and full-history valuation can use a dated Oslo
  closing-auction quote while the daily bar is pending. The published daily bar
  takes precedence when available. Full history still ends at the last eligible
  completed day.
- Valuation uses a separate account-close field. Yahoo's split-adjusted-only close is
  restored to historical share units using sourced split ratios that have taken effect
  by the quote's own date. Dividend-adjusted research closes are never used to value
  ledger share quantities or add cash dividends a second time. This provider-derived
  basis still depends on correct corporate-action coverage and can be revised.
- A broker split needs a confirmed Oslo ticker, zero net cash and a separately mapped
  **split ratio** column, e.g. `2:1` or `0.5`. It changes shares and inverse cost/share,
  not cash, and does not start a trade cooldown. Ratios are not inferred from broker
  share deltas. Matching provider/ledger split ratios are required across held periods.
  Transfers and cash-in-lieu require separately supported, verified accounting records.
- The ledger is NOK-settled. USD opening holdings can be valued with dated USD/NOK
  observations. USD trades or multi-currency cash balances are not inferred. Unsupported
  activity requires reconciliation/a supported ledger, not an assumed exchange rate.
- Fees and withholding are already in recorded net cash; informational fee columns
  are not subtracted again. Dividends/interest are recognised on recorded cash dates,
  with no invented accrued receivable or reinvestment.
- Investment P&L is `ending value − opening value − net external contributions`.
  Deposits/withdrawals are external flows; trades, dividends, fees and interest are
  internal account activity. Realised trade P&L uses the verified NOK weighted-average
  book basis and net sale proceeds. Those cost-basis gains may predate the measurement
  window and are not added to the period investment P&L or treated as tax-lot gains.
- Daily-linked returns remove external flows assuming they occur at each day's end.
  Exports contain dates, not exact flow times, so this is a timing-dependent estimate,
  not certified true TWR. Zero prior capital or incompatible flow timing suppresses
  the linked return while leaving measurable NOK P&L available.
- Modified Dietz divides period P&L by starting capital plus date-weighted external
  flows. Weights use remaining calendar days under the same end-of-day convention.
  Nonpositive weighted capital or incompatible estimates suppress the percentage.
- The measurement ends at the last completed, priced UTC day. Later transactions
  remain in the ledger but are excluded from that window. Strict mode requires exact
  dated prices; explicitly enabling prior closes allows at most four calendar days
  and marks those valuations and the result as estimated. Missing values do not become
  zero or disappear through a silent intersection of calendars.

The limitations of cash-flow timing are described in the [GIPS calculation
handbook](https://www.gipsstandards.org/standards/gips-standards-for-firms/gips-standards-handbook-for-firms/).
Northstar is not claiming GIPS compliance or broker-certified returns. See Yahoo's
[adjustment explanation](https://help.yahoo.com/kb/SLN28256.html) and
[historical price column descriptions](https://finance.yahoo.com/quote/AAPL/history/)
for why adjusted research series must remain separate from account bookkeeping.

## Dated evidence and recorded-input replay

New collections preserve universe definitions, quote frames, annual financials,
company metadata and completed research-run inputs in the private SQLite archive.
Every snapshot has a wall-clock capture time, provider/source date when available,
content checksum and immutable ID. A source date or fiscal year earlier than capture
is **not** a claim that the application knew the data at that earlier time. Existing
cache is first archived when observed after this feature is installed.

Price-bar versions store only changed/new bars; quote frames retain their exact
included timestamps and version boundary. Later revisions cannot change an older
frame, even if a provider removes a bar. Payloads are compressed and content-addressed;
unchanged data can share storage. Archive evidence rejects UPDATE/DELETE, but this
is not an external tamper-proof or independently certified filing store. Storage is
append-only without automatic purging; current compressed size is visible.

Completed-run manifests identify the exact quote/financial/universe records, relevant
private context, report time and analysis-source fingerprint. Strategy lab can replay
those recorded inputs under the **current** analysis code at the original report clock
and compare saved ranks/actions/scores. A changed code fingerprint is explicit.
Replay is read-only and never updates holdings, cash, confirmation state, live alerts
or emails. It is not a reconstruction of unrecorded historical universes or delisted
companies. New evidence improves reproducibility from its capture date forward; the
old retrospective backtest's survivor/revision limitations are not erased.

Authenticated `GET /api/archive` lists capture coverage and run IDs. `before=<epoch>`
filters capture-dated lists; storage totals describe current storage.
`GET /api/archive/replay?id=<run-id>` compares a selected recorded run.
`GET /api/account-performance?allow_prior_close=0|1` reads ledger-based performance.
`GET /api/release` is also authenticated and returns only source fingerprint,
process start time and configured public origin. No access key or database content
is included in public HTML, assets or release strings.

## Forward cohort benchmark comparison

Saved paper cohorts now show OSEBX GR on the same entry and ending sessions only.
All stock outcomes must be measurable with identical entry/end dates, and the NOK
index must have both exact dates. Otherwise the benchmark comparison stays pending
or unavailable; no dates are filled or shifted. Cohort minus index is an arithmetic
percentage-point difference, not alpha. Stock returns include the cohort's saved cost
model; the gross-return index has no trading costs and is not an investable fund.
Provider revisions can still change measured outcomes; capture dates do not make
future provider data immutable. Existing cohort records and fee assumptions are retained.

## Experimental recommendation promotion

Strategy Lab forward cohorts preserve the baseline top 20 on each completed scan. They
also report the measurable, after-cost mean for the first 10 and first 20 ranked stocks,
with a same-date OSEBX GR comparison for each breadth when available; an incomplete stock
keeps that breadth's total pending. These are recommendation
baskets, not separately rebalanced trading accounts. Per-stock entry uses the first
later daily close, the saved NOK purchase budget and fixed purchase fee, with residual
cash; the same limitations and OSEBX GR date matching described above apply.

The historical robustness candidates vary position count (10 or 20) and monthly or
quarterly rebalancing. The active baseline is the shared technical entry/exit policy with
a 20-recommendation cap. The Strategy Lab shows the current active selection and lets the
investor explicitly promote one of the distinct 10- or
20-position recommendation caps after reviewing all historical variants and forward
breadth outcomes. Promotion applies that count as the maximum primary recommendation
rank and buy/portfolio-fit candidate count. It does not change the shared stock entry
signals; the historical rebalance interval does not alter live portfolio handling.
Promotion is not automatic and has no minimum observation period. The active selection
is saved separately from experiment results; the baseline can be restored at any time.
No candidate is offered until a robustness run provides the candidate list. Forward
outcomes remain descriptive evidence: the current survivor universe, revised prices,
and missing point-in-time/delisted coverage prevent unbiased performance claims.

## Investor guidance completion notes

New historical experiments retain the first execution's trading costs in the
matched OSEBX strategy return. A flat NOK 100,000 strategy paying one NOK 79
purchase fee returns −0.079% against a flat index, rather than zero. Existing
saved experiments remain unchanged; rerun them for the corrected comparison.

The additional investable comparator is **DNB OBX ETF**, provider symbol
`OBXD.OL`, ISIN NO0010257801. [DNB's official description](https://www.dnb.no/en/markets/shares/exchange-traded-products/etf/dnb-obx)
identifies the 25-stock OBX basket and a 0.2% management fee (checked 2026-11-20).
OBX differs from the broader OSEBX GR index. The existing free Yahoo endpoint
supplies NOK dividend/split-adjusted history; availability is checked per run.
Every execution-period strategy session must exist in that history, with no
date filling or shifting. Missing data withholds only the fund comparison.
Fund expenses are embedded in observed fund prices, not charged again. The
comparison invests fractional units after one NOK 79 entry fee and the entered
experiment slippage; neither strategy nor fund is terminally liquidated. It
omits taxes, market spread and premium/discount modelling. The published current
management fee is not treated as a historical fee schedule. Provider data can
be revised; these comparisons do not prove outperformance.

Weekly candidates follow the active shared recommendation cap and require the
same current report and quote checks as share planning. They include the recorded
entry reasons; stale candidate evidence is disclosed and withheld. Candidates
remain research prompts, subject to separate cash, fee, concentration and
confirmation constraints. Pending weekly emails rebuild their summary and late
label before retrying, while sent weekly slots remain deduplicated.
The displayed completed-close date comes from historical bars before the current
Oslo calendar day, conservatively excluding today's potentially unfinished bar.
Candidate quote references carry their own dates and are not labelled as completed
closes. A late catch-up retains the scheduled Sunday heading but dates its refreshed
market references separately.

Risk email episodes persist in SQLite. A loss estimate moving at least five
percentage points from its last alert, a changed warning level, or a recurrence
after a complete review found the warning resolved can generate another alert.
Smaller changes keep the same alert identity, including across restarts. Missing
risk evidence does not establish resolution. The first review after upgrading
retains existing sent alert identities and establishes the new comparison baseline.
Email and dashboard sale reviews state entered fees and net proceeds where known;
an unknown fee is labelled rather than assumed.

Independent accounting reference cases in `tests/test_account_reference.py` use
explicit opening/current holdings and hand-calculated expected values, without the
production event-application helper. They cover end-of-day deposits/withdrawals,
daily linking, Modified Dietz, reverse splits, dividend price drops and net fees.
These are software checks, not external certification of investment results.
