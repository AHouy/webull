import pytest

from webull import webull

BASE = 'https://quotes-gw.webullfintech.com/api/'


@pytest.mark.parametrize('method,path,key', [
    ('get_bars', 'quote/charts/query-mini', 'tickerid'),
    ('get_bars_crypto', 'crypto/charts/query', 'tickerids'),
    ('get_futures_bars', 'futures/charts/query', 'tickerids'),
    ('get_options_bars', 'quote/option/chart/kdata', 'derivativeid'),
])
def test_use_history_not_latest(method, path, key, requests_mock):
    c = webull(did='fixture')
    requests_mock.get(BASE + path, json=[dict(timeZone='UTC', data=[
        '1700000060,1,2,3,1,0,2,2', '1700000000,1,1,1,1,0,5,1'])])
    args = {'derivativeId': 42} if key == 'derivativeid' else {'tId': 42}
    frame = getattr(c, method)(**args, count=2)
    assert frame.index.is_monotonic_increasing
    assert frame.close.tolist() == [1, 2]
    assert requests_mock.last_request.qs[key] == ['42']
    assert requests_mock.last_request.qs['direction'] == ['-1'], 'Use PAST for historical queries'


def test_empty_chart_cannot_crash_calendar(requests_mock):
    c = webull(did='fixture')
    requests_mock.get(BASE + 'stock/tickerRealTime/getQuote', json={'exchangeId': 7})
    requests_mock.get(BASE + 'market/calendar/times',
                      json={'exchangeTimeZone': 'America/New_York', 'exchangeTimes': []})
    assert c.get_calendar(tId=42)['trading day'] is False


def test_retired_securities_reads_use_supported_routes(requests_mock):
    client = webull(did='test')
    requests_mock.post(BASE + 'information/securities/pack',
                       json={'secu_announcement_paging': {'announcements': [{}]}})
    assert client.get_press_releases(tId=7)['announcements'] == [{}]
    assert requests_mock.last_request.json()['secu_announcement_paging']['tickerId'] == 7
    requests_mock.get(BASE + 'wlas/ranking/v9/rise', json={'data': [{'ticker': {}}]})
    assert len(client.get_five_min_ranking()) == 1
    assert requests_mock.last_request.qs['ranktype'] == ['5min']


def test_screener_paging_uses_server_cursor(requests_mock):
    client = webull(did='test')
    requests_mock.post(BASE + 'wlas/screener/ng/query', [
        {'json': {'items': [{'ticker': {'tickerId': 1}}], 'nextFetch': 42}},
        {'json': {'items': [{'ticker': {'tickerId': 2}}], 'nextFetch': 0}},
    ])
    assert client.get_all_tickers(6) == [{'tickerId': 1}, {'tickerId': 2}]
    assert requests_mock.last_request.json()['fetch'] == 42
