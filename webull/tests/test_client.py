import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from webull import webull

def future(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    file = tmp_path / 'webull_credentials.json'
    file.write_text(json.dumps(dict(did='device', uuid='user', accessToken='first',
                                    refreshToken='old+/&=', tokenExpireTime=future(100),
                                    userDomain='u2suser')))
    return file


def test_load_and_refresh(session, requests_mock):
    client = webull.from_session(session)
    assert not session.with_name('did.bin').exists()
    assert client.refresh_if_needed() is None
    client._token_expire = future(71)
    requests_mock.post('https://u2suser.webullfintech.com/api/user/v1/login/refreshToken',
                       json=dict(accessToken='next', refreshToken='rotated',
                                 tokenExpireTime=future(120), userDomain='u1suser'))
    client.refresh_if_needed()
    req = requests_mock.last_request
    assert parse_qs(urlsplit(req.url).query) == {'refreshToken': ['old+/&=']}
    assert req.body is None and req.headers['did'] == 'device'
    assert req.headers['access_token'] == 'first'
    assert requests_mock.call_count == 1
    saved = json.loads(session.read_text())
    assert saved['refreshToken'] == 'rotated' and saved['uuid'] == 'user'
    assert saved['userDomain'] == 'u1suser' and saved['did'] == 'device'
    assert session.stat().st_mode & 0o777 == 0o600
    assert webull.from_session(session)._access_token == 'next'
    assert client.refresh_if_needed() is None


@pytest.mark.parametrize('status,body', [(403, ''), (302, ''), (200, 'invalid'), (200, '{}')])
def test_failed_refresh_preserves_session(session, requests_mock, status, body):
    client = webull.from_session(session)
    original = session.read_bytes()
    requests_mock.post("https://u2suser.webullfintech.com/api/user/v1/login/refreshToken", status_code=status, text=body,
                       headers={'Location': 'https://example.invalid/'})
    with pytest.raises(ValueError) as exc:
        client.refresh_login()
    assert 'old' not in str(exc.value)
    assert session.read_bytes() == original and client._access_token == 'first'
    assert requests_mock.call_count == 1


def test_untrusted_domain_is_rejected(session):
    data = json.loads(session.read_text())
    data['userDomain'] = 'other.invalid/'
    session.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        webull.from_session(session)


def test_trade_headers_do_not_leak_to_quotes(session):
    client = webull.from_session(session)
    client.build_req_headers(True, True)
    assert 't_token' not in client.build_req_headers()
    assert 't_time' not in client.build_req_headers()


def test_chart_keyword_and_calendar_parameters(session, requests_mock):
    client = webull.from_session(session)
    requests_mock.get('https://quotes-gw.webullfintech.com/api/quote/charts/query-mini',
                      json=[{'timeZone': 'UTC', 'data': ['1700000000,1,2,3,1,0,9,2']}])
    assert client.get_chart_data(tId=7, ma=1, timestamp=1700000000).iloc[0] == 2
    assert requests_mock.last_request.qs['timestamp'] == ['1700000000']
    client.get_bars(tId=7, overnight=True)
    assert requests_mock.last_request.qs['overnight'] == ['1']


def test_search_encoding_and_inside_quote(session, requests_mock):
    client = webull.from_session(session)
    base = 'https://quotes-gw.webullfintech.com/api/'
    requests_mock.get(base + 'search/pc/tickers', json={'data': [{'symbol': 'A&B', 'tickerId': 9}]})
    assert client.get_ticker('A&B') == 9
    assert parse_qs(urlsplit(requests_mock.last_request.url).query)['keyword'] == ['A&B']
    requests_mock.get(base + 'stock/tickerRealTime/insidequote', json={'asks': [], 'bids': []})
    assert client.get_inside_quote(9)['asks'] == []
    assert requests_mock.last_request.qs['tickerid'] == ['9']


@pytest.mark.parametrize('method,args,route', [
    ('get_futures_brief', (10,), 'quote/futures/brief'),
    ('get_option_quotes_batch', ([7, 8],), 'quote/option/quotes/queryBatch'),
    ('get_option_overview', (7, '2026-12-01'), 'wlas/option/statistics/overview'),
    ('get_screener_config', (True,), 'wlas/option/screener/conf'),
    ('get_screener_config', (), 'wlas/screener/conf'),
    ('get_overnight_rankings', (), 'wlas/ranking/overnight'),
    ('get_statement', (7, 'cashflow'), 'information/financial/cashflow'),
    ('get_ticker_alerts', (7,), 'quote/warning/getByTickerId'),
    ('get_exchange_times', (7, '2026-12-01'), 'market/calendar/times'),
    ('get_exchange_time_difference', (7,), 'market/calendar/exTradeTimeDiff'),
    ('get_analysis', ('ABC',), 'information/securities/analysis'),
    ('get_institutional_holding', ('ABC',), 'information/stock/getInstitutionalHolding'),
    ('get_short_interest', ('ABC',), 'information/brief/shortInterest'),
    ('get_etf_holding', ('ABC',), 'information/company/queryEtfList'),
    ('get_capital_flow', ('ABC',), 'stock/capitalflow/ticker'),
    ('get_quote', ('ABC',), 'stock/tickerRealTime/getQuote'),
    ('get_option_quote', ('ABC', None, [1, 2]), 'quote/option/quotes/detail'),
])
def test_market_routes(session, requests_mock, method, args, route):
    client = webull.from_session(session)
    client.get_ticker = lambda symbol: 7
    requests_mock.get('https://quotes-gw.webullfintech.com/api/' + route, json={'ok': True})
    assert getattr(client, method)(*args) == {'ok': True}
    assert requests_mock.last_request.qs


def test_news_and_financials(session, requests_mock):
    client = webull.from_session(session)
    client.get_ticker = lambda symbol: 7
    base = 'https://nacomm.webullfintech.com/api/information/news/'
    for path in ('tickerNewses/v9', 'flashNews', 'webTrendingNews'):
        requests_mock.get(base + path, json=[path])
    assert client.get_news(tId=7) == ['tickerNewses/v9']
    assert client.get_news_feed() == ['flashNews']
    assert client.get_news_feed(trending=True) == ['webTrendingNews']
    requests_mock.post('https://quotes-gw.webullfintech.com/api/information/financial/base-face', json={})
    client.get_financials('ABC')
    assert requests_mock.last_request.json()['tickerIds'] == [7]


def test_quote_connection_uses_one_client_and_matching_topics(session, monkeypatch):
    from unittest.mock import MagicMock
    from webull import StreamConn
    factory = MagicMock()
    monkeypatch.setattr('webull.streamconn.mqtt.Client', factory)
    conn = StreamConn()
    conn.connect_quotes(webull.from_session(session))
    factory.assert_called_once_with(client_id='device', transport='websockets')
    conn.subscribe(7)
    conn.unsubscribe(7)
    client = factory.return_value
    assert client.subscribe.call_args == client.unsubscribe.call_args
    conn.disconnect()
    client.disconnect.assert_called_once()
    client.loop_stop.assert_called_once()


def test_session_outside_refresh_window(session, requests_mock):
    client = webull.from_session(session)
    assert client.refresh_if_needed() is None
    assert not requests_mock.called
    assert client._urls.logout().startswith('https://u2suser.webullfintech.com/')


def test_no_stale_data_on_persistence_failure(session, requests_mock, monkeypatch):
    client = webull.from_session(session)
    original = session.read_bytes()
    requests_mock.post('https://u2suser.webullfintech.com/api/user/v1/login/refreshToken',
                       json=dict(accessToken='new', refreshToken='fresh', tokenExpireTime=future(120)))

    def fail(*args):
        raise OSError('read only')

    monkeypatch.setattr('webull.session.os.replace', fail)
    with pytest.raises(OSError):
        client.refresh_login()
    assert client._access_token == 'new'
    assert session.read_bytes() == original
    assert not list(session.parent.glob('.webull-session-*'))


def test_quote_connection_renews_before_connect(session, requests_mock, monkeypatch):
    from unittest.mock import MagicMock
    from webull import StreamConn
    client = webull.from_session(session)
    client._token_expire = future(1)
    requests_mock.post('https://u2suser.webullfintech.com/api/user/v1/login/refreshToken',
                       json=dict(accessToken='next', refreshToken='fresh', tokenExpireTime=future(150)))
    conn = StreamConn()
    monkeypatch.setattr(conn, 'connect', MagicMock())
    conn.connect_quotes(client)
    conn.connect.assert_called_once_with('device', 'next', include_orders=False)


def test_empty_charts_and_option_interval(session, requests_mock):
    client = webull.from_session(session)
    base = 'https://quotes-gw.webullfintech.com/api/'
    requests_mock.get(base + 'quote/option/chart/kdata', json=[])
    requests_mock.get(base + 'crypto/charts/query', json=[])
    assert client.get_options_bars(7).empty
    assert requests_mock.last_request.qs['derivativeid'] == ['7']
    assert client.get_bars_crypto(tId=7).empty


def test_user_details_and_dividends(session, requests_mock):
    client = webull.from_session(session)
    requests_mock.get('https://u2suser.webullfintech.com/api/user/v1/userInfo/queryUserInfo/v2', json={})
    assert client.get_detail() == {}
    client._account_id = 'test'
    requests_mock.get('https://ustrade.webullfinance.com/api/trading/v1/webull/divIntrest/dividends',
                      json=[])
    assert client.get_dividends() == []
    assert requests_mock.last_request.qs == {'secaccountid': ['test'], 'direct': ['in']}


def test_flat_trade_token_response_is_still_supported(session, requests_mock):
    client = webull.from_session(session)
    requests_mock.post(client._urls.trade_token(), json={'tradeToken': 'example'})
    assert client.get_trade_token('example')


def test_calendar_query(session, requests_mock):
    client = webull.from_session(session)
    base = 'https://quotes-gw.webullfintech.com/api/'
    requests_mock.get(base + 'stock/tickerRealTime/getQuote', json={'exchangeId': 7})
    requests_mock.get(base + 'market/calendar/times', json={
        'exchangeTimeZone': 'America/New_York',
        'exchangeTimes': [dict(exchangeLocal='2026-11-27', status='T', start='09:30:00', end='13:00:00')]
    })
    hours = client.get_calendar(tId=7, current_date='2026-11-27')
    assert hours['market close'].hour == 13
    assert requests_mock.last_request.qs['currentdate'] == ['2026-11-27']


def test_paper_history_uses_valid_start_date(session, requests_mock):
    from webull import paper_webull
    client = paper_webull.from_session(session)
    base = 'https://act.webullfintech.com/webull-paper-center/api/paper/v1/'
    requests_mock.get(base + 'account/myaccounts',
                      json=[dict(id=1, paperId=2, supportAccountType='CASH')])
    client.get_account_id()
    url = base + 'order/list'
    requests_mock.get(url, json=[{'status': 'Filled'}])
    assert client.get_history_orders(status='All', count=10) == [{'status': 'Filled'}]
    query = urlsplit(requests_mock.last_request.url).query
    assert parse_qs(query) == {
        'startTime': ['1970-01-01'], 'dateType': ['ORDER'], 'pageSize': ['10'], 'status': ['All'],
        'paperId': ['2'], 'accountId': ['1']
    }, 'Invalid paper history query. Use January 1 (1970-01-01), since month zero causes HTTP 400.'
    assert not query.startswith('&'), 'Remove the empty leading paper history query parameter'


def test_pin_prompt_uses_session_domain_once(session, requests_mock, monkeypatch):
    client = webull.from_session(session)
    before = session.read_bytes()
    monkeypatch.setattr('getpass.getpass', lambda prompt: '012345')
    url = 'https://u2suser.webullfintech.com/api/user/v1/security/login'
    requests_mock.post(url, json={'tradeToken': 'temporary', 'tradeTokenExpireIn': 300})
    assert client.get_trade_token()
    req = requests_mock.last_request
    assert req.url == url, 'Use the selected user domain for PIN verification'
    assert req.headers['t_time'].isdigit() and 't_token' not in req.headers
    assert list(req.json()) == ['pwd'] and len(req.json()['pwd']) == 32
    assert session.read_bytes() == before
    requests_mock.post(url, status_code=307, headers={'Location': 'https://example.org/'})
    assert not client.get_trade_token('012345')
    assert not client._trade_token and requests_mock.call_count == 2


def test_pin_cancel(session, requests_mock, monkeypatch):
    monkeypatch.setattr('getpass.getpass', lambda prompt: '')
    assert not webull.from_session(session).get_trade_token()
    assert not requests_mock.called
