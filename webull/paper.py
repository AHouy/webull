"""Webull paper trading. Keep paper identifiers and routes separate from brokerage APIs."""
import uuid
from decimal import Decimal, InvalidOperation

import requests


class PaperError(RuntimeError):
    """Sanitized failure without session data or account URLs."""


def _positive(value, *, whole=False):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('Expected a positive number') from None
    if not number.is_finite() or number <= 0 or (whole and number != int(number)):
        raise ValueError('Expected a positive whole quantity' if whole else 'Expected a positive price')
    return int(number) if whole else str(number)


def _dates(start, end):
    if (start is None) != (end is None):
        raise ValueError('Supply both start_date and end_date')
    if start is None:
        return {'dateRangeType': 'all'}
    return {'startDate': start, 'endDate': end}


class PaperTrading:
    def __init__(self, region_code=None, *, did=None):
        super().__init__(region_code=region_code, did=did)
        self._clear_selection()

    def _clear_selection(self):
        self._account_id = self._paper_id = self._paper_type = None

    def _request_paper(self, path, *, method='GET', body=False, **fields):
        if path != 'v1/account/myaccounts':
            if not self._paper_id or not self._account_id:
                raise ValueError('Select a paper account with get_account_id() first')
            fields.update(paperId=self._paper_id, accountId=self._account_id)
        try:
            response = requests.request(
                method, self._urls.base_paper_url + '/' + path,
                headers=self.build_req_headers(), timeout=self.timeout, allow_redirects=False,
                **{'json' if body else 'params': fields})
        except requests.RequestException:
            raise PaperError(f'Paper request failed for {path}') from None
        if not 200 <= response.status_code < 300:
            raise PaperError(f'Paper {path} returned HTTP {response.status_code}')
        if response.status_code == 204 or (method == 'POST' and not response.content):
            return None
        try:
            data = response.json()
        except ValueError:
            raise PaperError(f'Invalid JSON from paper {path}') from None
        if isinstance(data, dict) and (data.get('success') is False or
                                      ('code' in data and ('msg' in data or 'message' in data)
                                       and str(data['code']) not in ('0', '200'))):
            raise PaperError(f'Paper {path} rejected the request')
        return data

    def get_paper_accounts(self):
        accounts = self._request_paper('v1/account/myaccounts', isInit='false', version='v1',
                                       supportAccountTypes='CASH,MARGIN_FUTURES')
        if not isinstance(accounts, list):
            raise PaperError('Invalid paper account list')
        return accounts

    def is_logged_in(self):
        try:
            self.get_paper_accounts()
        except PaperError:
            return False
        return True

    def get_account_id(self, account_type='CASH', *, account_id=None):
        self._clear_selection()
        if account_type not in ('CASH', 'MARGIN_FUTURES'):
            raise ValueError('Choose CASH or MARGIN_FUTURES')
        matches = [row for row in self.get_paper_accounts()
                   if row.get('supportAccountType') == account_type
                   and (account_id is None or str(row.get('id')) == str(account_id))]
        if not matches:
            return None
        if len(matches) != 1:
            raise ValueError('Multiple paper accounts match. Supply account_id.')
        row = matches[0]
        if not row.get('paperId') or not row.get('id'):
            raise PaperError('Missing paper account identifiers')
        self._account_id, self._paper_id, self._paper_type = row['id'], row['paperId'], account_type
        return self._account_id

    def get_account(self):
        return self._request_paper('v1/account/summary')

    def get_portfolio(self):
        return self.get_account()['capital']

    def get_positions(self):
        return self.get_account()['positions']

    def get_current_orders(self):
        return self.get_account()['openOrders']

    def get_history_orders(self, status='All', count=20, *, start_time='1970-01-01',
                           end_time=None, action=None, date_type='ORDER', cursor=None):
        return self._request_paper('v1/order/list', status=status, pageSize=count, dateType=date_type,
                                   startTime=start_time, endTime=end_time, action=action,
                                   lastCreateTime0=cursor)

    def get_position_orders(self, position_id, ticker_id, filled_time=0):
        return self._request_paper('v1/position/nextOrders', positionId=position_id,
                                   tickerId=ticker_id, filledTime0=filled_time, pageSize=1)

    def _require_type(self, kind):
        expected = 'MARGIN_FUTURES' if kind == 'futures' else 'CASH'
        if self._paper_type != expected:
            raise ValueError(f'Select the {expected} paper account first')

    def get_stock_position(self, ticker_id):
        self._require_type('stock')
        return self._request_paper('v1/order/getAccountDetailAndPosition', tickerId=ticker_id)

    def get_option_position(self, ticker_id):
        self._require_type('option')
        return self._request_paper('v1/order/getOptionAccountDetailAndPosition', tickerId=ticker_id)

    def get_futures_position(self, ticker_id, action='BUY', quantity=0, side=None):
        # The client uses a zero-quantity margin query to read the position.
        self._require_type('futures')
        return self._request_paper('v1/order/getFuturesAccountDetailAndPosition', tickerId=ticker_id,
                                   action=action, quantity=quantity, side=side)

    def get_futures_order_detail(self, order_id):
        self._require_type('futures')
        return self._request_paper('v1/order/futuresDetail', orderId=order_id)

    def get_paper_ticker_permission(self, ticker_id):
        return self._request_paper('tickerPool/exist', tickerId=ticker_id)

    def get_paper_ticker_info(self, ticker_id):
        return self._request_paper('getTickerInfo', method='POST', body=True, tickerIds=[ticker_id])

    def search_paper_tickers(self, keyword, page_size=20, offset=0):
        kind = 'FUTURES' if self._paper_type == 'MARGIN_FUTURES' else 'STOCK'
        return self._request_paper('search/ticker', method='POST', body=True, key=keyword,
                                   clientOrder=1, hasNumber=offset, pageSize=page_size, tickerTypes=[kind])

    def get_today_pnl(self):
        return self._request_paper('v1/profitLoss/account/todaySummary')

    def get_pnl_summary(self, start_date=None, end_date=None):
        return self._request_paper('v1/profitLoss/account/summary', **_dates(start_date, end_date))

    def get_period_pnl(self, period='Day'):
        return self._request_paper('v1/profitLoss/account/periodStatistics',
                                   dateRangeType='all', periodType=period)

    def get_daily_pnl(self, start_date=None, end_date=None, *, ticker_id=None):
        return self._request_paper('v1/profitLoss/account/dayStatistics', tickerId=ticker_id,
                                   **_dates(start_date, end_date))

    def get_pnl_trades(self, start_date=None, end_date=None, *, ticker_id=None):
        scope = 'account' if ticker_id is None else 'ticker'
        return self._request_paper(f'v1/profitLoss/{scope}/trades', tickerId=ticker_id,
                                   **_dates(start_date, end_date))

    def get_dividends(self, start_date=None, end_date=None, *, ticker_id=None):
        scope = 'account' if ticker_id is None else 'ticker'
        return self._request_paper(f'v1/profitLoss/{scope}/dividends', tickerId=ticker_id,
                                   **_dates(start_date, end_date))

    def get_ticker_pnl(self, start_date=None, end_date=None):
        return self._request_paper('v1/profitLoss/ticker/list', **_dates(start_date, end_date))

    def get_ticker_pnl_trend(self, ticker_id, start_date=None, end_date=None):
        return self._request_paper('v1/profitLoss/ticker/trend', tickerId=ticker_id,
                                   **_dates(start_date, end_date))

    def reset_paper_account(self, amount, *, confirm_account_id):
        """Destructive. Webull exposes reset as a GET despite changing account state."""
        if not confirm_account_id or str(confirm_account_id) != str(self._account_id):
            raise ValueError('Explicitly confirm the selected paper account ID')
        return self._request_paper('v1/account/reset', amount=_positive(amount))

    def get_service_data(self, resource, **params):
        from .webreads import SERVICES
        if SERVICES.get(resource, '').startswith('trading/'):
            return self._unsupported()
        return super().get_service_data(resource, **params)

    def _unsupported(self, *args, **kwargs):
        raise NotImplementedError('No equivalent paper route. Real brokerage calls are disabled.')

    place_order_crypto = place_order_otoco = modify_order_otoco = cancel_order_otoco = _unsupported
    get_activities = get_trade_token = _unsupported
    _broker_request = _broker_order = _unsupported
    get_brokerage_data = get_brokerage_pnl = _unsupported
    place_combo = modify_combo = _unsupported

    def get_futures_account(self):
        self._require_type('futures')
        return self.get_account()

    def _send_order(self, kind, *, ticker, quantity, action, order_type, tif,
                    price=None, stop=None, outside=False, side=None, order_id=None, trailing=None, trailing_type=None):
        self._require_type(kind)
        if not ticker or action not in ('BUY', 'SELL') or tif not in ('DAY', 'GTC'):
            raise ValueError('Supply a ticker, BUY or SELL and DAY or GTC')
        if order_type == 'STP TRAIL' and kind != 'option':
            if trailing_type not in ('DOLLAR', 'PERCENTAGE'):
                raise ValueError('Choose a DOLLAR or PERCENTAGE trailing stop')
        elif order_type not in ('MKT', 'LMT', 'STP', 'STP LMT'):
            raise ValueError('Unsupported paper order type')
        if order_id is not None and not order_id:
            raise ValueError('Invalid replacement ID')
        data = dict(tickerId=ticker, action=action, quantity=_positive(quantity, whole=True),
                    orderType=order_type, timeInForce=tif, serialId=str(uuid.uuid4()))
        if order_id is not None:
            data['orderId'] = order_id
        if 'LMT' in order_type:
            data['lmtPrice'] = _positive(price)
        if order_type == 'STP TRAIL':
            data.update(trailingRate=_positive(trailing), trailingType=trailing_type)
        elif 'STP' in order_type:
            data['stopPrice'] = _positive(stop)
        if kind != 'option':
            data['comboType'] = 'NORMAL'
        if kind == 'futures':
            route = 'futuresReplace' if order_id is not None else 'futuresPlace'
            if side is not None:
                data['side'] = side
        else:
            data['checkOrPlace'] = 'PLACE'
            if kind == 'option':
                route = 'optionReplace' if order_id is not None else 'optionPlace'
                data.update(optionStrategy='Single', tickerType='OPTION')
                leg = {k: data[k] for k in ('tickerId', 'quantity', 'action', 'tickerType', 'orderId')
                       if k in data}
                data['orders'] = [leg]
            else:
                route = 'rePlace' if order_id is not None else 'place'
                data['outsideRegularTradingHour'] = bool(outside and order_type == 'LMT')
        return self._request_paper('v1/order/' + route, method='POST', body=True, **data)

    def place_order(self, stock=None, tId=None, price=0, action='BUY', orderType='LMT',
                    enforce='GTC', quant=0, outsideRegularTradingHour=True, *, stpPrice=None,
                    trailing=None, trailing_type=None):
        self._require_type('stock')
        return self._send_order('stock', ticker=tId or self.get_ticker(stock), quantity=quant,
                                action=action, order_type=orderType, tif=enforce, price=price,
                                stop=stpPrice, outside=outsideRegularTradingHour,
                                trailing=trailing, trailing_type=trailing_type)

    def place_order_option(self, optionId=None, lmtPrice=None, stpPrice=None, action=None,
                           orderType='LMT', enforce='DAY', quant=0):
        return self._send_order('option', ticker=optionId, quantity=quant, action=action,
                                order_type=orderType, tif=enforce, price=lmtPrice, stop=stpPrice)

    def place_order_futures(self, ticker_id, action, quantity, *, order_type='LMT', price=None,
                            stop=None, tif='DAY', side=None, trailing=None, trailing_type=None):
        return self._send_order('futures', ticker=ticker_id, quantity=quantity, action=action,
                                order_type=order_type, tif=tif, price=price, stop=stop, side=side,
                                trailing=trailing, trailing_type=trailing_type)

    def _replace(self, kind, order, price, stop, quantity, tif, action=None, order_type=None, outside=None,
                 trailing=None, trailing_type=None):
        if not order or not order.get('orderId'):
            raise ValueError('An existing paper order with orderId is required')
        items = order.get('items') or order.get('orders') or [{}]
        if order.get('assetType') and order['assetType'].lower() not in (kind, kind.rstrip('s')):
            raise ValueError('Use the replacement method for this asset type')
        if order.get('canModify') is False:
            raise ValueError('Paper order is not modifiable')
        if len(items) != 1:
            raise ValueError('Only single instrument orders are supported')
        item = items[0]
        ticker = item.get('tickerId') or order.get('tickerId') or (
            item.get('ticker') or order.get('ticker') or {}).get('tickerId')
        return self._send_order(
            kind, order_id=order['orderId'], ticker=ticker,
            quantity=quantity or order.get('quantity') or order.get('totalQuantity'),
            action=action or order.get('action'), order_type=order_type or order.get('orderType'),
            tif=tif or order.get('timeInForce'), side=order.get('side'),
            trailing=order.get('trailingRate') if trailing is None else trailing,
            trailing_type=trailing_type or order.get('trailingType'),
            price=order.get('lmtPrice') if price is None else price,
            stop=order.get('stopPrice') if stop is None else stop,
            outside=order.get('outsideRegularTradingHour', False) if outside is None else outside)

    def modify_order(self, order, price=None, action=None, orderType=None, enforce=None, quant=0,
                     outsideRegularTradingHour=None, *, stpPrice=None, trailing=None, trailing_type=None):
        return self._replace('stock', order, price, stpPrice, quant, enforce, action, orderType,
                             outsideRegularTradingHour, trailing, trailing_type)

    def modify_order_option(self, order=None, lmtPrice=None, stpPrice=None, enforce=None, quant=0):
        return self._replace('option', order, lmtPrice, stpPrice, quant, enforce)

    def modify_order_futures(self, order, *, price=None, stop=None, quantity=None, tif=None,
                             trailing=None, trailing_type=None):
        return self._replace('futures', order, price, stop, quantity, tif,
                             trailing=trailing, trailing_type=trailing_type)

    def cancel_order(self, order_id):
        if not order_id:
            raise ValueError('Missing paper order ID')
        return self._request_paper('v1/order/cancel', method='POST', orderId=order_id)
