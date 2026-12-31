import pytest
from webull import paper_webull, webull

BASE = 'https://act.webullfintech.com/webull-paper-center/api/paper/'
ACCOUNTS = [
    dict(id=12, paperId=21, supportAccountType='MARGIN_FUTURES'),
    dict(id=13, paperId=22, supportAccountType='CASH'),
]


@pytest.fixture
def paper(requests_mock):
    client = paper_webull(did='fixture')
    requests_mock.get(BASE + 'v1/account/myaccounts', json=ACCOUNTS)
    return client


def test_no_real_account_fallback():
    for name in ('place_order_option', 'modify_order_option', 'place_order_crypto',
                 'place_order_otoco', 'modify_order_otoco', 'cancel_order_otoco',
                 'get_dividends', 'get_activities', 'get_trade_token'):
        assert getattr(paper_webull, name) is not getattr(webull, name), (
            f'{name} inherits a real brokerage route. Override it with a paper method or reject it.')


def test_select_account(paper, requests_mock):
    assert paper.get_account_id() == 13
    assert requests_mock.last_request.qs['isinit'] == ['false']
    requests_mock.get(BASE + 'v1/account/summary', json={'positions': [], 'openOrders': []})
    assert paper.get_positions() == []
    assert requests_mock.last_request.qs == {'paperid': ['22'], 'accountid': ['13']}
    assert paper.get_account_id('MARGIN_FUTURES') == 12
    assert paper.get_current_orders() == []
    assert requests_mock.last_request.qs == {'paperid': ['21'], 'accountid': ['12']}
    with pytest.raises(ValueError):
        paper.get_account_id('UNKNOWN')
    with pytest.raises(ValueError):
        paper.get_account()


def test_futures_position_probe(paper, requests_mock):
    paper.get_account_id('MARGIN_FUTURES')
    requests_mock.get(BASE + 'v1/order/getFuturesAccountDetailAndPosition', json={'posQty': 0})
    assert paper.get_futures_position(5)['posQty'] == 0
    assert requests_mock.last_request.qs == {
        'paperid': ['21'], 'accountid': ['12'], 'tickerid': ['5'], 'action': ['buy'], 'quantity': ['0']
    }, 'Missing action or quantity causes HTTP 400. Use the web client BUY/0 position query.'


def test_get_portfolio_uses_capital(paper, requests_mock):
    paper.get_account_id()
    requests_mock.get(BASE + 'v1/account/summary', json={'capital': {'buyingPower': '10'}})
    assert paper.get_portfolio()['buyingPower'] == '10', 'Read v1 capital instead of legacy accountMembers'


@pytest.mark.parametrize('name,args,kwargs,route', [
    ('get_stock_position', (7,), {}, 'order/getAccountDetailAndPosition'),
    ('get_option_position', (7,), {}, 'order/getOptionAccountDetailAndPosition'),
    ('get_position_orders', (1, 7), {}, 'position/nextOrders'),
    ('get_today_pnl', (), {}, 'profitLoss/account/todaySummary'),
    ('get_pnl_summary', (), {}, 'profitLoss/account/summary'),
    ('get_period_pnl', (), {}, 'profitLoss/account/periodStatistics'),
    ('get_daily_pnl', (), {}, 'profitLoss/account/dayStatistics'),
    ('get_pnl_trades', (), {}, 'profitLoss/account/trades'),
    ('get_dividends', (), {}, 'profitLoss/account/dividends'),
    ('get_ticker_pnl', (), {}, 'profitLoss/ticker/list'),
    ('get_ticker_pnl_trend', (7,), {}, 'profitLoss/ticker/trend'),
    ('get_pnl_trades', (), {'ticker_id': 7}, 'profitLoss/ticker/trades'),
    ('get_dividends', (), {'ticker_id': 7}, 'profitLoss/ticker/dividends'),
    ('get_futures_order_detail', (9,), {}, 'order/futuresDetail'),
])
def test_read_routes(paper, requests_mock, name, args, kwargs, route):
    paper.get_account_id('MARGIN_FUTURES' if 'futures' in name else 'CASH')
    requests_mock.get(BASE + 'v1/' + route, json=[])
    assert getattr(paper, name)(*args, **kwargs) == []
    req = requests_mock.last_request
    assert 'paperid' in req.qs and 'accountid' in req.qs
    if '/ticker/' in route and not route.endswith('/list'):
        assert req.qs['tickerid'] == ['7']


@pytest.mark.parametrize('kind,account,route,modify', [
    ('stock', 'CASH', 'place', 'rePlace'),
    ('option', 'CASH', 'optionPlace', 'optionReplace'),
    ('futures', 'MARGIN_FUTURES', 'futuresPlace', 'futuresReplace'),
])
def test_order_routes_only_with_mocks(paper, requests_mock, kind, account, route, modify):
    account_id = paper.get_account_id(account)
    for path in (route, modify, 'cancel'):
        requests_mock.post(BASE + 'v1/order/' + path, json={'success': True})
    if kind == 'stock':
        paper.place_order(tId=7, price=2, quant=1)
    elif kind == 'option':
        paper.place_order_option(7, lmtPrice=2, action='BUY', quant=1)
    else:
        paper.place_order_futures(7, 'BUY', 1, price=2)
    order = requests_mock.last_request.json()
    assert order['accountId'] == account_id and order['tickerId'] == 7
    assert order['quantity'] == 1 and order['serialId']
    if kind == 'option':
        assert order['optionStrategy'] == 'Single'
        assert order['orders'][0]['tickerId'] == 7
    else:
        assert order['comboType'] == 'NORMAL'
    order['orderId'] = 'example'
    if kind == 'stock':
        paper.modify_order(order, price=3)
    elif kind == 'option':
        paper.modify_order_option(order, lmtPrice=3)
    else:
        paper.modify_order_futures(order, price=3)
    changed = requests_mock.last_request.json()
    assert changed['orderId'] == 'example' and changed['lmtPrice'] == '3'
    assert changed['serialId'] != order['serialId']
    paper.cancel_order('example')
    assert requests_mock.last_request.qs['orderid'] == ['example']
    assert requests_mock.call_count == 4


def test_errors_are_sanitized(paper, requests_mock):
    from webull.paper import PaperError
    paper.get_account_id()
    requests_mock.get(BASE + 'v1/account/summary', status_code=302,
                      headers={'Location': 'https://example.invalid/'})
    with pytest.raises(PaperError, match='302'):
        paper.get_account()
    requests_mock.get(BASE + 'v1/account/summary', json={'success': False, 'msg': 'sensitive'})
    with pytest.raises(PaperError) as exc:
        paper.get_account()
    assert 'sensitive' not in str(exc.value)


def test_bad_input_never_submits(paper, requests_mock):
    paper.get_account_id()
    with pytest.raises(ValueError):
        paper.place_order_option(7, action='BUY', quant=1.1, lmtPrice=1)
    with pytest.raises(ValueError):
        paper.place_order_futures(7, 'BUY', 1, price=2)
    with pytest.raises(ValueError):
        paper.modify_order_option({})
    with pytest.raises(ValueError, match='not modifiable'):
        paper.modify_order({'orderId': 'existing', 'canModify': False})
    with pytest.raises(NotImplementedError):
        paper.place_order_crypto()
    assert requests_mock.call_count == 1


def test_reset_requires_explicit_confirmation_and_mock(paper, requests_mock):
    paper.get_account_id()
    with pytest.raises(ValueError):
        paper.reset_paper_account(50, confirm_account_id='wrong')
    assert requests_mock.call_count == 1
    requests_mock.get(BASE + 'v1/account/reset', json={'success': True})
    paper.reset_paper_account(50, confirm_account_id=13)
    assert requests_mock.last_request.qs['amount'] == ['50']


def test_lookup_post_bodies(paper, requests_mock):
    paper.get_account_id('MARGIN_FUTURES')
    requests_mock.post(BASE + 'search/ticker', json={})
    requests_mock.post(BASE + 'getTickerInfo', json=[])
    requests_mock.get(BASE + 'tickerPool/exist', json={'data': True})
    paper.search_paper_tickers('ES')
    assert requests_mock.last_request.json()['tickerTypes'] == ['FUTURES']
    paper.get_paper_ticker_info(17)
    assert requests_mock.last_request.json()['tickerIds'] == [17]
    assert paper.get_paper_ticker_permission(17)['data']


def test_history_shape_for_option_replace(paper, requests_mock):
    paper.get_account_id()
    order = dict(orderId='outer', items=[{'tickerId': 4, 'orderId': 'inner'}], assetType='OPTION',
                 orderType='LMT', timeInForce='DAY', quantity='1', action='SELL')
    with pytest.raises(ValueError):
        paper.modify_order(order, price=1)
    requests_mock.post(BASE + 'v1/order/optionReplace', json={})
    paper.modify_order_option(order, lmtPrice=1)
    payload = requests_mock.last_request.json()
    assert payload['action'] == 'SELL' and payload['tickerId'] == 4


def test_login_probe_preserves_selected_futures_account(paper, requests_mock):
    paper.get_account_id('MARGIN_FUTURES')
    assert paper.is_logged_in()
    requests_mock.get(BASE + 'v1/account/summary', json={})
    paper.get_account()
    assert requests_mock.last_request.qs['accountid'] == ['12'], (
        'Checking login switched to cash. Use account discovery without changing the selected account.')


def test_paper_uses_public_community_routes(paper, requests_mock):
    base = 'https://nacomm.webullfintech.com/api/social/feed/topic/'
    requests_mock.get(base + 'home', json={})
    requests_mock.get(base + 'posts', json=[])
    assert paper.get_social_home('sample') == {}
    assert requests_mock.last_request.qs == {'uuid': ['sample']}
    assert paper.get_social_posts('sample', 5) == []
    assert requests_mock.last_request.qs['size'] == ['5']


@pytest.mark.parametrize('direction,route,method', [
    ('gainer', 'v9/rise', 'GET'), ('loser', 'v9/fall', 'GET'), ('active', 'topActive', 'POST'),
])
def test_rankings(paper, requests_mock, direction, route, method):
    requests_mock.register_uri(method, 'https://quotes-gw.webullfintech.com/api/wlas/ranking/' + route,
                               json={'data': []})
    assert paper.active_gainer_loser(direction, 'volume', 5) == {'data': []}
    request = requests_mock.last_request
    assert (request.json()['pageSize'] if method == 'POST' else int(request.qs['pagesize'][0])) == 5
