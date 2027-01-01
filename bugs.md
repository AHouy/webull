# Local fork findings

Base revision d3a8ee5, Python 3.12 on macOS. Checks use mocks unless explicitly marked live.

- **Refresh compatibility, suspected.** The upstream URL and JSON body differ from the published web client. The local implementation follows the observed POST call. The server outcome is unverified. See `test_load_and_refresh` and `test_failed_refresh_preserves_session`.
- **Trade token response, fixed locally.** The upstream `test_get_trade_token` failed on a nested success payload. The parser now accepts flat and nested success responses. Both response shapes are covered.
- **Header reuse, fixed locally.** Building a request after a trading request could forward trade-only headers because the defaults were mutated. Each request now uses a copy. See `test_trade_headers_do_not_leak_to_quotes`.
- **Charts, fixed locally.** `get_chart_data` passed an unsupported keyword to `get_bars`. The calendar also supplied two sets of interval and count parameters. See `test_chart_keyword_and_calendar_parameters` and `test_calendar_query`.
- **Subscription cleanup, fixed locally.** The old unsubscribe string differed from the subscribed topic. Both paths now share the topic builder. See `test_quote_connection_uses_one_client_and_matching_topics`.
- **Search encoding, fixed locally.** An ampersand in the input split the search term into query parameters. See `test_search_encoding_and_inside_quote`.

- **Paper history query, fixed locally in `webull/endpoints.py::paper_orders`.**
  On December 31, 2026 the local fork based on d3a8ee5 returned HTTP 400
  with `startTime=1970-0-1` even without the extra leading ampersand.
  The valid date `1970-01-01` returned HTTP 200 with and without that
  ampersand. Verified through `get_history_orders(status='All', count=20)`
  and the regression test `test_paper_history_uses_valid_start_date`.

## Paper v1 migration

- **Paper methods inherited real brokerage calls.** On the original fork,
  option orders, crypto, OTOCO and several account methods resolved to the
  brokerage implementation. The paper mixin now supplies paper methods or
  raises before sending a request. Covered by `test_no_real_account_fallback`
  and the mock-only order tests. No live writes were performed.
- **Futures position request returned HTTP 400.** The initial v1 lookup
  omitted action and quantity. The browser's BUY and zero query returned
  HTTP 200 live. Fixed in `get_futures_position`. Regression check
  `test_futures_position_probe`.
- **Portfolio and selection compatibility.** V1 returns capital instead of
  accountMembers. The old login check also reselected cash while checking
  a futures session. Fixed in the paper overrides. Verified by
  `test_get_portfolio_uses_capital` and
  `test_login_probe_preserves_selected_futures_account`.
- **Stale market and topic routes.** Browser paths differed from the
  inherited ranking and topic calls. Updated rise, fall, active and
  community mappings. Covered by `test_rankings` and
  `test_paper_uses_public_community_routes`. Only ranking reads were
  verified live.

## Brokerage and market data migration

- **Chart history and calendar, fixed.** Latest-update endpoints returned
  empty frames and the calendar indexed a missing first bar. Historical
  stock, crypto, option and futures queries returned populated data live.
  Calendar now reads exchange times. See test_history.py.
- **Retired securities routes, fixed with coverage limits.** The portal,
  stock activity and announcement URLs returned HTTP 417. Rankings,
  announcement packs and regional screener calls returned HTTP 200.
  The screener stopped at 500 records despite a larger total. The client
  warns on partial results. See test_history.py and test_session_requests.py.
- **Stale account selection, fixed.** An empty account lookup left the
  previous ID selected. Clear selection and trading authorization before
  discovery. See test_empty_account_list_clears_stale_selection.
- **Brokerage v1 authorization, verified live.** Asset summary, open orders
  and P&L summary omitted t_time and ignored existing trading authorization.
  With t_time alone, discovery succeeded but all three GETs returned HTTP
  403 JSON code trade.token.expire. Brokerage._broker_request now timestamps
  reads and uses existing trading authorization for those three routes.
  Verified by test_broker_read_headers, test_reports and
  test_missing_trade_authorization_is_reported_without_retry. All three GETs succeeded
  after local PIN verification.
- **Old security-question requests, updated offline.** The old GET placed
  account fields in the URL. The published client uses POST bodies on
  the session host. Mock coverage is in test_session_requests.py.

- **Trading PIN route, verified live.** The fork posted to the global trade
  login route. The web client uses the selected user domain and
  /api/user/v1/security/login. Calling get_trade_token() without a PIN
  previously submitted an empty password. It now prompts without echo,
  cancels on blank input and refuses redirects. Regression checks are
  test_pin_prompt_uses_session_domain_once and test_pin_cancel.

- **V1 read authorization, fixed.** On 73a271b only three reads included
  an existing trading session. All 31 remaining routes now include it.
  Verified by test_broker_read_headers, test_reports and live reads.
- **P&L HTTP 400, fixed.** With an authorized session, return, ticker_options
  and ticker_orders failed with the default parameters. Adding the summary
  benchmark, option pagination, and explicit dates plus a limit for orders
  resolved the live errors. Ticker options was empty. Regression coverage
  in test_report_parameters and test_ticker_order_window.

## December 31 client expansion (base 2e937c7)

- **Same-day orders, fallback verified.** The app's listTodayOrdersByPage
  returned 404 for the tested account. Date-filtered history returned a
  successful response. Only this route's 404 triggers fallback. See
  test_today_orders_fallback_only_on_missing_route.
- **P&L benchmark, fixed.** Legacy summary returned 400 with dates alone.
  Adding indexTickerId worked live. See test_legacy_summary_benchmark.
- **Web reads, fixed.** Incomplete screen filters, ranking identifiers,
  overnight broker ID, calendar type and bond period caused 4xx or 5xx
  responses. Corrected requests succeeded. See test_screening_and_ranking_defaults
  and test_overnight_and_bond_parameters. Empty 200 on the latest notice now
  returns None, covered by test_no_notice_and_unexpected_empty_response.
- **Mapping errors, fixed offline.** The initial expansion exposed global
  trading services via the paper class, misclassified a follow action as a
  read, used GET for learning history and wrapped cloud arrays as objects.
  No live follow or cloud change was attempted. See test_paper_blocks_real_account_services,
  test_follow_is_not_a_read_and_history_uses_post and test_cloud_settings_wire_format.
- **Unresolved service responses.** User and membership requests listed in
  READ_RESULTS.tsv returned 403 despite an unexpired local access token.
  The bond histogram and match count returned 500 with the screener's
  security subtype and range field. Request incompatibility is suspected,
  not confirmed. The option exercise buying-power query returned 417 for
  insufficient contracts. No exercise or order was submitted.
