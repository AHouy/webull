"""All calls here are intercepted, including the state-changing GET."""
import pytest
from requests_mock import ANY

from webull import webull, ReadError
from webull.webreads import MARKET, COMMUNITY, SERVICES, POST
from webull.webchanges import WATCHLIST, SCREENERS, COMMUNITY_CHANGES, CUSTOMIZATION

READS = [('get_market_data', MARKET), ('get_community_data', COMMUNITY),
         ('get_service_data', SERVICES)]
WRITES = [('change_watchlist', WATCHLIST), ('change_screener', SCREENERS),
          ('change_community', COMMUNITY_CHANGES), ('change_customization', CUSTOMIZATION)]


@pytest.fixture
def client(requests_mock):
    instance = webull(did='fixture')
    instance._access_token = 'test'
    instance._trade_token = 'mock'
    return instance


@pytest.mark.parametrize('method,key,path', [(m, k, p) for m, d in READS for k, p in d.items()])
def test_web_read(client, requests_mock, method, key, path):
    requests_mock.register_uri('POST' if key in POST else 'GET', ANY, json=[])
    fields = {'entries': [{'key': 'chart', 'version': 1}]} if key == 'cloud_settings' else {'pageIndex': 7}
    assert getattr(client, method)(key, **fields) == []
    req = requests_mock.last_request
    assert req.path_url.split('?')[0] == '/api/' + path
    assert 't_token' not in req.headers
    if key == 'cloud_settings':
        assert req.json() == fields['entries']
    elif key in POST:
        assert req.json()['pageIndex'] == 7
    else:
        assert req.qs['pageindex'] == ['7']
    assert requests_mock.call_count == 1


@pytest.mark.parametrize('method,key,path', [(m, k, p) for m, d in WRITES for k, p in d.items()])
def test_changes_mock_only(client, requests_mock, method, key, path):
    requests_mock.register_uri('GET' if key == 'delete_indicator' else 'POST',
                               ANY, status_code=204)
    payload = {'portfolioId': 'example', 'sortOrder': 2, 'tickerId': 42}
    getattr(client, method)(key, [payload] if key == 'reorder' else payload)
    req = requests_mock.last_request
    assert req.path_url.split('?')[0] == '/api/' + path
    assert 't_token' not in req.headers and requests_mock.call_count == 1
    assert 'operationTime' not in payload


def test_read_write_separation(client, requests_mock):
    assert not {p for _, d in READS for p in d.values()} & {p for _, d in WRITES for p in d.values()}
    for method, catalog in READS:
        for key in ('delete_indicator', 'order/cancelByTicker', 'https://example.org/', '../'):
            with pytest.raises(ValueError):
                getattr(client, method)(key)
    assert not requests_mock.called


def test_read_redirect(client, requests_mock):
    requests_mock.get('https://quotes-gw.webullfintech.com/api/market/region/all',
                      status_code=307, headers={'Location': 'https://example.org/'})
    with pytest.raises(ReadError, match='307'):
        client.get_market_data('regions')
    assert requests_mock.call_count == 1


def test_screening_and_ranking_defaults(client, requests_mock):
    requests_mock.post(ANY, json={})
    requests_mock.get(ANY, json={})
    client.get_market_data('bond_screen')
    assert requests_mock.last_request.json()['page']['sort'][0]['direction'] == 1
    client.get_market_data('option_screen')
    assert requests_mock.last_request.json()['page']['fetchSize'] == 20
    client.get_market_data('screen_count')
    assert 'attach' in requests_mock.last_request.json()
    for name, rank in [('common_rank', 'hkStocks'), ('futures_rank', 'nano'),
                       ('earnings_rank', 'beyond'), ('highs_lows', 'newHigh')]:
        client.get_market_data(name)
        assert requests_mock.last_request.qs.get('ranktype') == [rank.lower()], 'Set browser rankType'


def test_paper_blocks_real_account_services(requests_mock):
    from webull import paper_webull
    paper = paper_webull(did='fixture')
    for resource in ('trade_search', 'futures_search', 'position_tickers', 'trade_tabs'):
        with pytest.raises(NotImplementedError):
            paper.get_service_data(resource)
    assert not requests_mock.called, 'Paper account reads must not use live brokerage routes'


def test_overnight_and_bond_parameters(client, requests_mock):
    requests_mock.post(ANY, json=[])
    requests_mock.get(ANY, json=[])
    client.get_market_data('watchlist_overnight', tickerIds=[42])
    assert requests_mock.last_request.json() == {'tickerIds': [42], 'brokerId': 8}
    client.get_market_data('bond_trend', tickerIds=42)
    assert requests_mock.last_request.qs['period'] == ['y1']
    client.get_market_data('calendar_report', tickerIds=[42])
    assert requests_mock.last_request.json()['type'] == 1


def test_user_service_scope(client, requests_mock):
    client._urls.set_user_domain('u2suser')
    requests_mock.get('https://u2suser.webullfintech.com/api/user/v1/settings/get', json={})
    assert client.get_service_data('settings') == {}
    assert 't_token' not in requests_mock.last_request.headers


def test_web_change_is_never_retried(client, requests_mock):
    requests_mock.post(ANY, status_code=307, headers={'Location': 'https://example.org/'})
    with pytest.raises(RuntimeError, match='307'):
        client.change_watchlist('create', {'name': 'mock'})
    assert requests_mock.call_count == 1


@pytest.mark.parametrize('event', ['dividend', 'earnings', 'splits'])
def test_explore_calendar(client, requests_mock, event):
    requests_mock.get('https://quotes-gw.webullfintech.com/api/bgw/explore/calendar/' + event, json=[])
    assert client.get_calendar_events(event, start_date='2026-10-05') == []


@pytest.mark.parametrize('kind', ['balancesheet', 'incomestatement'])
def test_statements(client, requests_mock, kind):
    requests_mock.get('https://quotes-gw.webullfintech.com/api/information/financial/' + kind, json=[])
    assert client.get_statement(123, kind) == []


def test_watchlist_read(client, requests_mock):
    requests_mock.get('https://quotes-gw.webullfintech.com/api/personal/portfolio/v2/check',
                      json={'portfolioList': []})
    assert client.get_watchlists() == []


def test_strategy_expirations(client, requests_mock, monkeypatch):
    monkeypatch.setattr(client, 'get_ticker', lambda symbol: 42)
    requests_mock.post('https://quotes-gw.webullfintech.com/api/quote/option/strategy/list',
                       json={'expireDateList': [{'from': {'date': '2027-02-05'}}]})
    assert client.get_options_expiration_dates('TEST') == [{'date': '2027-02-05'}]


def test_alert_removal_mock_only(client, requests_mock):
    requests_mock.post('https://quotes-gw.webullfintech.com/api/quote/warning/manage/overlap', json={})
    assert client.alerts_remove({'tickerWarning': {'tickerId': 42}})
    assert requests_mock.last_request.json()['warningInput']['remove'] is True


def test_follow_is_not_a_read_and_history_uses_post(client, requests_mock):
    assert 'social/feed/related' not in COMMUNITY.values(), 'Move follow actions to change_community'
    requests_mock.post('https://u1sact.webullfinance.com/api/edu/v3/history/list', json=[])
    client.get_service_data('learning_history', tagParentCode='demo')
    assert requests_mock.last_request.json()['bizType'] == 2


def test_no_notice_and_unexpected_empty_response(client, requests_mock):
    requests_mock.get(ANY, content=b'')
    assert client.get_service_data('last_notice', type=1) is None, 'An empty 200 means no notice'
    with pytest.raises(ReadError):
        client.get_market_data('company', tickerId=42)


def test_cloud_settings_wire_format(client, requests_mock):
    requests_mock.post(ANY, json=[])
    entries = [{'key': 'chart', 'version': 1}]
    client.get_service_data('cloud_settings', entries=entries)
    assert requests_mock.last_request.json() == entries, 'Cloud reads require a top-level array'
    client.change_customization('save_cloud', {'chart': {'theme': 'dark'}})
    assert requests_mock.last_request.json() == [{'key': 'chart', 'value': '{"theme":"dark"}'}]
