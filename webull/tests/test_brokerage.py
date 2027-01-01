"""All network access in these tests is intercepted by requests_mock."""
import pytest
from webull import webull, paper_webull, BrokerageError
from webull.brokerage import READS, PNL

BASE = 'https://ustrade.webullfinance.com/api/trading/v1/webull/'


@pytest.fixture
def client(requests_mock):
    instance = webull(did='fixture')
    instance._account_id = 'account'
    instance._trade_token = 'mock'
    return instance


@pytest.mark.parametrize('resource', READS)
def test_broker_read_headers(client, requests_mock, resource):
    method = 'POST' if resource in (
        'activities', 'history', 'futures_history', 'today_orders', 'option_exercises',
        'configuration', 'features', 'agreement_detail', 'commission', 'bond_quotes',
        'agreement_by_code', 'bond_estimate', 'combo_buying_power') else 'GET'
    requests_mock.register_uri(method, BASE + READS[resource], json=[])
    assert client.get_brokerage_data(resource) == []
    assert requests_mock.last_request.headers.get('t_token') == 'mock', 'Forward existing trading authorization on brokerage reads'
    assert requests_mock.last_request.headers.get("t_time", "").isdigit(), "Send t_time on brokerage reads"
    assert requests_mock.last_request.qs['secaccountid'] == ['account']


@pytest.mark.parametrize('report', PNL)
def test_reports(client, requests_mock, report):
    requests_mock.get(BASE + 'profitloss/' + PNL[report], json={'items': []})
    kw = {'ticker_id': 12} if report.startswith('ticker_') else {}
    assert client.get_brokerage_pnl(report, **kw) == {'items': []}
    assert requests_mock.last_request.headers.get('t_token') == 'mock', 'Forward existing trading authorization on brokerage reads'
    assert requests_mock.last_request.headers.get("t_time", "").isdigit(), "Send t_time on brokerage reads"


def test_history_query(client, requests_mock):
    requests_mock.post(BASE + 'order/futuresList', json=[])
    client.get_history_orders(futures=True, count=3, cursor=9)
    assert requests_mock.last_request.json() == dict(
        secAccountId='account', dateType='ORDER', pageSize=3, status='All', lastCreateTime0=9)


def test_no_redirect_or_sensitive_error_text(client, requests_mock):
    requests_mock.get(BASE + 'order/openOrders', status_code=403, text='sensitive')
    with pytest.raises(BrokerageError, match='403') as exc:
        client.get_brokerage_data('open_orders')
    assert 'sensitive' not in str(exc.value) and 'secAccountId' not in str(exc.value)
    with pytest.raises(ValueError):
        client.get_brokerage_data('order/checkPlace')
    assert requests_mock.call_count == 1


def test_no_paper_fallthrough(requests_mock):
    paper = paper_webull(did='fixture')
    paper._account_id = 'fixture'
    for method in [paper.get_brokerage_pnl, paper.place_combo, paper.modify_combo, paper.get_brokerage_data]:
        with pytest.raises(NotImplementedError):
            method()
    assert not requests_mock.called


def test_trade_authorization_required(client, requests_mock):
    client._trade_token = ''
    with pytest.raises(ValueError, match='authorization'):
        client.place_order_futures(5, 'BUY', 1, price=3)
    assert not requests_mock.called


@pytest.mark.parametrize('kind,place,modify,cancel', [
    ('stock', 'checkPlace', 'checkModify', 'stockOrderCancel'),
    ('option', 'optionCheckPlace', 'optionCheckModify', 'optionCancel'),
    ('futures', 'futuresCheckPlace', 'futuresCheckModify', 'futuresOrderCancel'),
    ('combo_stock', 'comboOrderCheckPlace', 'comboOrderCheckModify', 'comboOrderCancel'),
    ('combo_option', 'comboOptionCheckPlace', 'comboOptionCheckModify', 'comboOptionCancel'),
    ('combo_futures', 'comboFuturesCheckPlace', 'comboFuturesCheckModify', 'comboFuturesCancel'),
])
def test_mock_order_transport(client, requests_mock, kind, place, modify, cancel):
    for path in (place, modify, cancel):
        verb = 'GET' if path == 'stockOrderCancel' else 'POST'
        requests_mock.register_uri(verb, BASE + 'order/' + path, json={'mock': True})
    if kind.startswith('combo_'):
        client.place_combo(kind[6:], [{'tickerId': 1}, {'tickerId': 2}])
        client.modify_combo(kind[6:], [{'orderId': 'one'}, {'orderId': 'two'}])
    elif kind == 'futures':
        client.place_order_futures(1, 'BUY', 1, price=2)
        client.modify_order_futures('one', lmtPrice=3)
    elif kind == 'option':
        client.place_order_option(1, action='BUY', quant=1, lmtPrice=2)
        client.modify_order_option(dict(comboId=1, orderId='one', ticker={'tickerId': 1},
                                        action='BUY', orderType='LMT', totalQuantity=1, timeInForce='DAY'),
                                   lmtPrice=3)
    else:
        client.place_order(tId=1, quant=1, price=2)
        client.modify_order(dict(orderId='one', ticker={'tickerId': 1}, quantity=1, action='BUY',
                                 orderType='LMT', timeInForce='DAY', outsideRegularTradingHour=False), price=3)
    client.cancel_order('one', asset=kind)
    assert requests_mock.call_count == 3
    for req in requests_mock.request_history:
        assert req.headers['t_token'] == 'mock'
        assert req.qs['secaccountid'] == ['account']


def test_trailing_stop_paper_only(requests_mock):
    paper = paper_webull(did='test')
    requests_mock.get('https://act.webullfintech.com/webull-paper-center/api/paper/v1/account/myaccounts',
                      json=[dict(id=1, paperId=2, supportAccountType='CASH')])
    paper.get_account_id()
    requests_mock.post('https://act.webullfintech.com/webull-paper-center/api/paper/v1/order/place', json={})
    paper.place_order(tId=7, quant=2, orderType='STP TRAIL', trailing=1, trailing_type='DOLLAR')
    body = requests_mock.last_request.json()
    assert body['trailingRate'] == '1' and 'stopPrice' not in body


def test_reject_writes_disguised_as_get(client, requests_mock):
    with pytest.raises(ValueError, match='recognized brokerage read'):
        client._broker_request('order/stockOrderCancel')
    with pytest.raises(ValueError, match='override'):
        client.place_combo('option', [{'accountId': 7}, {'tickerId': 2}])
    assert not requests_mock.called


def test_topic_discovery_and_paging(client, requests_mock):
    base = 'https://nacomm.webullfintech.com/api/social/feed/'
    requests_mock.get(base + 'search/topic', json=[{'uuid': 'topic'}])
    requests_mock.get(base + 'topic/posts', json=[])
    topic = client.search_topics('SPY')[0]['uuid']
    assert client.get_social_posts(topic, last_id=42) == []
    assert requests_mock.last_request.qs['lastid'] == ['42']


def test_missing_trade_authorization_is_reported_without_retry(client, requests_mock):
    client._trade_token = ''
    requests_mock.get(BASE + 'order/openOrders', status_code=403,
                      json={'code': 'trade.token.expire', 'message': 'sensitive'})
    with pytest.raises(BrokerageError, match=r'403.*trade\.token\.expire') as exc:
        client.get_brokerage_data('open_orders')
    assert 'sensitive' not in str(exc.value)
    assert 't_token' not in requests_mock.last_request.headers
    assert requests_mock.call_count == 1


@pytest.mark.parametrize('report, defaults', [
    ('return', {'indextickerid': ['913353822']}),
    ('ticker_options', {'pageindex': ['1'], 'pagesize': ['20']}),
    ('ticker_orders', {'limit': ['20']}),
])
def test_report_parameters(client, requests_mock, report, defaults):
    requests_mock.get(BASE + 'profitloss/' + PNL[report], json={})
    client.get_brokerage_pnl(report, start_date='2026-01-01', end_date='2026-12-01',
                             **({'ticker_id': 42} if report.startswith('ticker_') else {}))
    query = requests_mock.last_request.qs
    assert defaults.items() <= query.items(), 'Supply the benchmark or pagination for this report'
    assert 'daterangetype' not in query


def test_ticker_order_window(client, requests_mock):
    from datetime import date, timedelta

    requests_mock.get(BASE + 'profitloss/' + PNL['ticker_orders'], json={})
    client.get_brokerage_pnl('ticker_orders', ticker_id=42)
    query = requests_mock.last_request.qs
    assert 'daterangetype' not in query, 'Send explicit dates for ticker orders to avoid HTTP 400'
    assert date.fromisoformat(query['enddate'][0]) - date.fromisoformat(query['startdate'][0]) == timedelta(days=365)
    client.get_brokerage_pnl('ticker_orders', ticker_id=42, limit=8,
                             start_date='2025-01-01', end_date='2025-01-31')
    query = requests_mock.last_request.qs
    assert query['startdate'] == ['2025-01-01'] and query['enddate'] == ['2025-01-31']
    assert query['limit'] == ['8']


def test_today_orders_fallback_only_on_missing_route(client, requests_mock):
    requests_mock.post(BASE + 'order/listTodayOrdersByPage', status_code=404)
    requests_mock.post(BASE + 'order/list', json=[])
    assert client.get_brokerage_data('today_orders', startTimeStr='2026-12-31', status='Filled') == []
    query = requests_mock.last_request.json()
    assert query['startTimeStr'] == query['endTimeStr'] == '2026-12-31'
    assert query['dateType'] == 'FILLED' and query['status'] == 'Filled'
    requests_mock.post(BASE + 'order/listTodayOrdersByPage', status_code=403)
    with pytest.raises(BrokerageError, match='403'):
        client.get_brokerage_data('today_orders')
    assert requests_mock.call_count == 3, 'Never retry authorization errors'


def test_config_query_scope(client, requests_mock):
    requests_mock.post(BASE + 'config/getConfigs', json={})
    client.get_brokerage_data('configuration', keys=['profitloss.archive.date'])
    assert requests_mock.last_request.json() == {'keys': ['profitloss.archive.date']}
    assert requests_mock.last_request.qs['secaccountid'] == ['account']


def test_legacy_summary_benchmark(client, requests_mock):
    requests_mock.get(BASE + 'profitloss/' + PNL['legacy_summary'], json={})
    client.get_brokerage_pnl('legacy_summary')
    assert requests_mock.last_request.qs.get('indextickerid') == ['913353822'], 'Include benchmark ticker'
