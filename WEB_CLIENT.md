# Local web client fork

This is an experimental Python client derived from [tedchou12/webull at d3a8ee5](https://github.com/tedchou12/webull/tree/d3a8ee5).
The comparison used scripts published by [app.webull.com](https://app.webull.com/)
on December 31, 2026. The scripts establish client behavior. They do not
establish what the server currently accepts or which accounts have access.

## Local setup

Use Python 3.12 in an isolated environment. The local package is version
`0.6.1+local.web`. The development requirements install the package in
editable mode with pytest and requests-mock. The package requires Python
3.8 or later and Paho 1.x for the existing callbacks.

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

## Sessions and streaming

`webull.from_session(path)` reads a private UTF-8 JSON file without network
access or a sidecar device file. Required fields are `did`, `accessToken`,
`refreshToken` and `tokenExpireTime` (ISO 8601 with timezone). Optional
fields are `uuid` and `userDomain`. The latter must be a Webull user shard
label of the form `u1suser`. A missing label selects the public app default.
The browser cookie domain has not been verified as a source for this field.
Account selection is separate. The loader does not discover a trading account.

```python
from webull import StreamConn, webull

client = webull.from_session("webull_credentials.json")
stream = StreamConn()
try:
    stream.connect_quotes(client)
    stream.subscribe(client.get_ticker("SPY"))
    stream.run_blocking_loop()
finally:
    stream.disconnect()
```

Set `stream.price_func` to a callback accepting topic and payload before
connecting to consume messages. The quote connection checks renewal first.
For HTTP-only use, call `client.refresh_if_needed()` before a batch.
It returns None outside the 72-hour window. There is no background timer.
An active stream must reconnect to use a new session. Never run two token
writers against one session. A successful refresh can invalidate old tokens.
Do not log request URLs, headers, return values or raw MQTT frames.

The fork writes only the six session fields above, atomically with owner-only
permissions on POSIX. Old upstream token files were pickles despite their JSON
extension. Keep those separate. Do not load untrusted pickle files. The
legacy constructor still uses the upstream device file when no DID is given.
If a disk write fails after rotation, the exception propagates and the
new session stays in memory. Do not discard it before restoring storage.

## Endpoint review

All 61 upstream URL builders are grouped below. A matching path does not
validate response schemas, order semantics, entitlements or server acceptance.

| Group | Builders | Decision |
|---|---|---|
| Session | `refresh_login`, `user` | Updated user service routes. Renewal uses a query parameter and POST without an explicit JSON body. Redirects are disabled. |
| Market | `stock_id`, `quotes`, `bars`, `bars_crypto`, `option_quotes`, `options_bars` | Updated search, quotes, options and charts. Timestamps remain epoch seconds. Stock bars accept overnight=True. |
| Research | `analysis`, `analysis_shortinterest`, `analysis_institutional_holding`, `analysis_etf_holding`, `analysis_capital_flow`, `fundamentals` | Moved to quote gateway. ETF offsets map to the containing page. Financial summaries use POST. |
| News and personalization | `news`, `screener`, `portfolio_lists`, `list_alerts`, `add_alert`, `remove_alert` | Updated routes. Alert payload compatibility is unverified. |
| Account reads | `is_tradable`, `dividends` | Updated permission and dividend queries. Dividends now use GET. |
| Matching paths | `login`, `check_mfa`, `logout`, `options_exp_dat_new`, `history`, `stock_detail`, `calendar_events` | Retained matching paths or path families. |
| Identity flows | `get_mfa`, `get_security`, `next_security`, `check_security`, `trade_token` | The question calls use the v1 POST routes. MFA requires a completed verification challenge. Interactive PIN verification succeeded. General login remains unverified. |
| Brokerage | `account`, `account_id`, `account_activities`, `orders`, `cancel_order`, `modify_otoco_orders`, `cancel_otoco_orders`, `check_otoco_orders`, `place_otoco_orders`, `place_option_orders`, `place_orders`, `modify_order`, `replace_option_orders` | Retained working account discovery and home. V1 resources and write routes are in [brokerage.py](webull/brokerage.py). See live coverage below. |
| Paper reads | `paper_orders`, `paper_account`, `paper_account_id` | Replaced by v1 methods in [paper.py](webull/paper.py). Verified with live reads. |
| Paper writes | `paper_cancel_order`, `paper_modify_order`, `paper_place_order` | Replaced by instrument-specific paper order methods. Mock verification only. |
| Ranking and community | `active_gainers_losers`, `social_posts`, `social_home` | Updated rise, fall, topActive, topic posts and topic home. Rankings and community search, detail and posts returned HTTP 200. |
| Other reads | `rankings`, `options`, `options_exp_date`, `press_releases`, `get_all_tickers` | Migrated to ranking, strategy, announcement pack and regional screener calls. The screener may cap coverage. |

New read methods return decoded JSON. Response shapes may differ from legacy calls.

- Quotes and markets include `get_inside_quote`, `get_futures_brief`, `get_overnight_rankings`, `get_exchange_times` and `get_exchange_time_difference`.
- Options and research include `get_option_quotes_batch`, `get_option_overview`, `get_statement` and `get_screener_config`.
- News and alerts include `get_news_feed` and `get_ticker_alerts`.

## December 31 route audit

[WEB_ROUTES.tsv](WEB_ROUTES.tsv) lists the path strings found in 40 entry
scripts and two additional runtime chunks. Of 552 strings, 409 matched a
mocked request, 134 need review and nine are prefixes. The scan covers
literal `api/` paths and paper paths. Dynamic URLs, protocol messages,
server entitlements, response semantics and browser-only interactions
require separate verification. A path match alone cannot verify parity.
Unmapped areas include Hong Kong and employee stock plan trading,
onboarding, identity challenges, subscriptions, signing, uploads and
some advanced order actions.

[READ_RESULTS.tsv](READ_RESULTS.tsv) records the 236 new read resources.
Each result describes the latest sample for that resource. `ok` means a
nonempty decoded response, `empty` means a successful falsey response,
`offline` means only mocked and `fallback` means the daily orders endpoint
returned 404 and date-filtered order history succeeded. No resource in
this table submits an order. The verb column distinguishes JSON POST
queries from GET queries. Missing record identifiers, account types and
unconfirmed request parameters limit live testing. Some reads, including
statement links, can return sensitive data. Do not log raw results.

The catalog column in WEB_ROUTES.tsv gives the Python method and the
resource key. Pass Webull request fields by their browser names. These
examples use a client loaded from a session file.

```python
profile = client.get_market_data('company', tickerId=client.get_ticker('AAPL'))
options = client.get_market_data('option_screen', filter={}, page={'fetchSize': 10})
earnings = client.get_market_data('earnings_rank')
headlines = client.get_community_data('regional_news', regionId=6)
sentiment = client.get_service_data('fear_greed')
```

A caller-supplied field replaces the corresponding default, including
nested fields such as `page`. [webreads.py](webull/webreads.py) lists
the defaults. Market, community and service queries never attach the
trading token. The paper client rejects global brokerage services.
US account reads use the selected account and any separate trading
authorization. Examples include `get_brokerage_data('risk')`,
`get_brokerage_data('today_orders')` and
`get_brokerage_pnl('ticker_realized', ticker_id=...)`.
Only a 404 for today's orders triggers a history fallback. Results use
the history response shape and pagination in that case.

The 39 non-trading operations in [webchanges.py](webull/webchanges.py)
can change account settings or publish content. They are separate
from reads and tested only with mocks. Use the relevant `change_*` method
with its action name and the full browser payload. Do not assume a failed
network request left the account unchanged. The indicator delete method
uses GET and is a write.

## Brokerage and market data

Use `webull.from_session(path)` for brokerage access. Call `get_account_id()`
before requesting an account summary. Selection clears previous trading
authorization. All v1 brokerage reads send a millisecond timestamp and use in-memory trading authorization
when available. A 403 never triggers automatic login or retries.

Run `.venv/bin/python check_brokerage.py /path/to/session.json` in a local
terminal. This selects the first brokerage account, calls `get_trade_token()`
once, then reads asset summary, open orders and P&L summary in the same process. Enter the PIN
only at the hidden prompt. Blank input cancels. The verification POST uses
the session user domain and `/api/user/v1/security/login` without redirects.
The script prints statuses only and never writes the PIN or trading token
to the session file.

Use `paper_webull` for simulation. Paper accounts reject
brokerage requests.

### Earlier live read coverage (before the December 31 expansion)

These checks reflect a single local session. No account identifiers, order
payloads or financial values are included. HTTP 200 does not guarantee data.

| Read group | Observed result |
|---|---|
| Account discovery and home | Successful, including positions, portfolio and open orders through the older account summary |
| V1 brokerage | Asset summary, open orders and P&L summary succeeded after interactive PIN verification. Without trading authorization all three returned HTTP 403 trade.token.expire. The other 31 original routes returned successful responses after fixes. Ticker options returned an empty result. Generic and futures detail used existing option history, so stock and futures payloads remain unverified. |
| Market history | Verified populated stock, crypto, option and dated futures bars using the history routes. The latest-update routes previously returned empty series. |
| Other market reads | Quotes, option chains and expirations, financial statements, analyst research, capital flow, ETF and institutional holdings, short interest, rankings, news, press releases, earnings, splits, dividends and exchange calendars returned HTTP 200. |
| Screener | The server ended pagination before the reported total. `get_all_tickers` warns and returns the available unique records. |
| User and community | Profile, watchlists, alerts, ticker warnings, permissions and public topic search, detail and posts returned HTTP 200. |
| Streaming | The Python MQTT quotes connection delivered timestamped messages on three symbols. No order stream or token renewal was used. |

Historical methods use seconds for the timeStamp argument and return
chronologically sorted DataFrames in exchange time. The default options
direction is now -1 (past). `get_calendar` uses exchange sessions, independent
of chart data. `get_five_min_ranking` reads five-minute gainers by default.
With extended trading it selects premarket or after-hours gainers. The
former combined ranking response is no longer available.

### Brokerage resources

[READS and PNL](webull/brokerage.py) list the accepted names for
`get_brokerage_data(resource, **filters)` and
`get_brokerage_pnl(report, start_date=..., end_date=...)`.
For example, the period report accepts `periodType='Day'`.
Ticker-specific reports take `ticker_id`. Ticker order history requires explicit
dates on the wire. It defaults to today in New York and 365 days earlier,
with a limit of 20. Pass `start_date` and `end_date` to select another window.
Ticker options defaults to page 1 with 20 results. The return report uses
the summary benchmark unless overridden with `indexTickerId`. Use `get_futures_account()`
for the futures summary and `get_history_orders(futures=True)` for futures
history. These methods raise `BrokerageError` on rejection and never
switch accounts or obtain a trading PIN automatically.

**Write operations can affect real money.** Only mocked requests were
used for stock, option, futures, bracket and combination order methods.
The [trade bundle](https://wbstatic.webullfintech.com/v1/webquotes-g/trade.a2b6b5ea6c2cc8f15861.js)
shows order routes with names containing check that can also submit an
order. A stock cancellation can be a GET. Neither makes a safe read test.
The brokerage client requires separate trading authorization. No automatic
agreement acceptance or challenge solving is implemented. The crypto order
method retains its upstream route. Combination payloads require the
appropriate instrument-specific leg fields. Server acceptance is unverified.

The separate interactive brokerage check explicitly requests PIN verification.
Other live read checks exclude login, MFA delivery and refresh. `get_mfa` expects completed
verification data from an authorized sign-in flow. It cannot complete the
browser challenge for you.

## Paper trading

The December 31, 2026 [paper bundle](https://wbstatic.webullfintech.com/v1/webquotes-g/paper.7417c1aa48b0d015d68e.js)
was shared by the homepage and [watch page](https://app.webull.com/watch).
All 29 paper paths appear in the mocked tests. Live read checks covered
19 of 21 read paths. No writes were attempted against the service.

### Read-only example

```python
from webull import paper_webull

paper = paper_webull.from_session("webull_credentials.json")
if paper.get_account_id("CASH") is not None:
    capital = paper.get_portfolio()
    buying_power = capital["buyingPower"]
    orders = paper.get_history_orders(status="All", count=20)
    daily = paper.get_daily_pnl()
    by_ticker = paper.get_ticker_pnl()
if paper.get_account_id("MARGIN_FUTURES") is not None:
    futures_positions = paper.get_positions()
    intraday = paper.get_portfolio().get("intradayBuyingPower")
```

Discovery sends `isInit=false`. The default selection is CASH. Use
`get_paper_accounts()` for discovery without changing the selection.
Supply `account_id=` when more than one account matches. Selecting an
unavailable type clears the selection. Use separate instances for concurrent
work on different accounts. Every scoped request includes both identifiers.

The v1 account response has `capital`, `positions` and `openOrders`.
Use `get_portfolio()` for the capital dictionary. The previous flat
`netLiquidation` and `accountMembers` keys are replaced by fields including
`capital.netLiquidationValue` and `capital.totalCashValue`. History now
defaults to all statuses. Order responses include `items` for leg details,
`quantity` and `statusName`. Use the last item's `createTime0` as the
`cursor` keyword when available. Callers using the removed low-level URL
builders should use the methods below. HTTP failures raise `PaperError`.

| Scope | Methods | Verification |
|---|---|---|
| Accounts | `get_paper_accounts`, `get_account_id`, `get_account`, `get_portfolio`, `get_positions`, `get_current_orders` | Cash and futures discovery and summaries returned HTTP 200 |
| History | `get_history_orders` | Both accounts, plus cash status filtering |
| Instruments | `get_stock_position`, `get_option_position`, `get_futures_position` | All returned HTTP 200. Futures uses the browser's zero-quantity BUY query to retrieve margin and position information. |
| Lookup | `search_paper_tickers`, `get_paper_ticker_info`, `get_paper_ticker_permission` | Verified live. Search and ticker information use POST for reads. |
| P&L | `get_today_pnl`, `get_pnl_summary`, `get_daily_pnl`, `get_period_pnl`, `get_pnl_trades`, `get_dividends`, `get_ticker_pnl`, `get_ticker_pnl_trend` | All ten account and ticker routes returned HTTP 200 |
| Record-specific reads | `get_position_orders`, `get_futures_order_detail` | Mocked only. No eligible position or futures order was found in the live paper accounts. |
| Stocks | `place_order`, `modify_order` | Mocked only |
| Single-leg options | `place_order_option`, `modify_order_option` | Mocked only |
| Futures | `place_order_futures`, `modify_order_futures` | Mocked only |
| Shared writes | `cancel_order`, `reset_paper_account` | Mocked only. Reset is destructive even though the browser uses GET. It requires the selected account ID as explicit confirmation. |

For account or ticker trade history and dividends, pass both `start_date`
and `end_date` as YYYY-MM-DD or omit both for all dates. Set `ticker_id=`
on `get_pnl_trades` or `get_dividends` for the ticker variant. P&L responses
retain the server's currency, field names and numeric strings.

Order operations return decoded paper responses, which can differ from the
old boolean return values. Supported order types are MKT, LMT, STP and STP LMT. Stocks and futures also accept STP TRAIL with a positive trailing value and DOLLAR or PERCENTAGE trailing_type.
Server acceptance of write payloads is unverified. The paper client blocks
inherited brokerage-only crypto and OTOCO methods, real trading PIN requests
and real account activity calls. The real brokerage client is separate.

## Fetch the public web client

Webull publishes compiled JavaScript bundles at [app.webull.com](https://app.webull.com/).
The original source tree and build files are not included. Bundle names change
with each release. Discover them from the current signed-out page each time.

Run this block in a terminal with Python 3 and curl. It downloads the public
entry pages and their linked scripts to a fresh temporary directory outside Git.
It uses no cookies or credentials and does not execute the downloaded scripts.

```sh
python3 - <<'PY'
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import re
import subprocess
import tempfile

app = 'https://app.webull.com/'
out = Path(tempfile.mkdtemp(prefix='webull-client-'))
print('Snapshot directory', out, flush=True)

def fetch(url):
    return subprocess.check_output(['curl', '-q', '-fsS', '--max-time', '60', url])

class Scripts(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('src'):
            urls.add(urljoin(app, dict(attrs)['src']))

urls = set()
for page in ('', 'watch', 'trade', 'paper'):
    html = fetch(urljoin(app, page))
    (out / ((page or 'index') + '.html')).write_bytes(html)
    Scripts().feed(html.decode('utf-8'))
modules = {'common', 'public', 'ticker', 'market', 'watchlist', 'quote',
           'options', 'trade', 'paper', 'webull-libs', 'webull-core', 'community'}
with (out / 'manifest.txt').open('w') as manifest:
    for url in sorted(urls):
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc != 'wbstatic.webullfintech.com':
            continue
        if not re.fullmatch(r'/v1/webquotes-g/[\w-]+\.[a-f0-9]+\.js', parsed.path):
            continue
        filename = Path(parsed.path).name
        (out / filename).write_bytes(fetch(url))
        print(url, file=manifest)
        modules.discard(filename.split('.')[0])
if modules:
    raise SystemExit('Missing modules, inspect index.html: ' + ', '.join(sorted(modules)))
PY
```

If a module is missing, inspect the script tags in the saved HTML or use
the Network panel's JS filter after reloading the signed-out app. Confirm
any changes to the CDN, directory or filename pattern before updating the
filter. The entry page may omit modules loaded only when opening a feature.

For this snapshot, the app runtime additionally referenced chunks 33
(indicator.worker) and 645. Inspect the runtime for the current chunk names
and hashes and include those files from the same CDN directory. Keep
snapshots outside the repository. From the fork root run
`.venv/bin/python audit_web_client.py /path/to/snapshot > /tmp/webull-routes.tsv`.
The audit inventories string literals and runs the offline tests to record
the exact paths matched by mocks. Diff the result against [WEB_ROUTES.tsv](WEB_ROUTES.tsv).
It does not execute downloaded JavaScript or use a live login.

### Review a release

1. Change into the printed directory. Search for a method or URL fragment
   with limited context because minified files often occupy one line.

   ```sh
   rg -o '.{0,80}(refreshTokenIfNeed|NewUserDomain|quote/charts/kdata).{0,140}' -g '*.js'
   ```

2. Compare the new and previous `manifest.txt` files with `diff -u`. Use
   the browser's pretty-print view to read changed call sites. Check the
   shared request wrapper, host selection, HTTP method, query versus body,
   timestamp units and response handling before changing a Python method.
3. Back in the fork, add a mocked regression test, update the relevant
   client methods and endpoint audit, then run `.venv/bin/python -m pytest -q`.
   Record the observed bundle names and review date in this guide. Keep
   downloaded scripts out of Git. Static inspection alone cannot verify a
   live response. Do not save signed-in requests or session data.

## Evidence and limits

The [session code](https://wbstatic.webullfintech.com/v1/webquotes-g/common.e0fc238383831f20cd8c.js)
and [shared client](https://wbstatic.webullfintech.com/v1/webquotes-g/public.51cb5bdb5fcb12c5defe.js)
supply the renewal flow and domain defaults. The other sources include the
ticker, market, trade and watchlist scripts listed by the app.
Static inspection cannot prove that the new endpoint resolves the prior HTTP
403. The automated suite uses mocks. Live reads were checked separately.
