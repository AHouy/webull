"""US brokerage v1 resources. No automatic trading authorization or retries."""
import uuid
from datetime import datetime, timedelta

import pytz
import requests


class BrokerageError(RuntimeError):
    """Transport or service failure with account details omitted."""


# Each read has a fixed path and HTTP verb. Some state-changing routes also use GET.
READS = {
    'account': 'account/accountAssetSummary/v3',
    'agreement_by_code': 'agreement/listByCodeWithParams',
    'statement_url': 'bill/getStatementUrlByType',
    'bond_conversion': 'order/bonds/cashConvert',
    'bond_estimate': 'order/bonds/bondsOrderEstimate',
    'flatten_info': 'order/queryFlattenVO',
    'cancellable_futures': 'order/futuresCanCancelList',
    'combo_buying_power': 'asset/calcBpForComboPlace',
    'option_eligibility': 'order/optionCanTrade',
    'bond_quotes': 'order/bonds/bondsAskBidList',
    'commission': 'order/getOrderCommissionFee',
    'risk': 'risk/detail',
    'membership': 'account/hasMembership',
    'tax_permission': 'account/checkTaxBillPermission',
    'statements': 'bill/listHisStatement',
    'prepared_tax_documents': 'bill/listPreparedTaxDocuments',
    'tax_documents': 'bill/listTaxDocuments',
    'contributions': 'funding/transfer/last2YearContributionInfo',
    'agreements': 'agreement/all',
    'agreement_status': 'agreement/info',
    'agreement_detail': 'agreement/detail',
    'features': 'config/enabledFeatures',
    'configuration': 'config/getConfigs',
    'credit': 'asset/creditBp',
    'buying_power': 'asset/bpAndPosition',
    'futures_buying_power': 'asset/future/bpAndPosition',
    'margin_requirements': 'asset/marginRequireDetail',
    'futures_margin': 'asset/future/ticker/securityMarginInfo',
    'interest': 'divIntrest/interests',
    'bond_interest': 'cashrecord/activities/bond/interests',
    'pending_ipos': 'ipo/order/pendings',
    'option_exercises': 'option/listExerciseResult',
    'option_buying_power': 'option/getBuyingPower',
    'option_account': 'order/getOptionAccountOrderInfo',
    'day_trades': 'order/dayRemainTradeTimesV3',
    'today_orders': 'order/listTodayOrdersByPage',
    'filled_orders': 'order/filledOrders',
    'futures_orders': 'order/futuresSummary',
    'combo_detail': 'order/comboDetail',
    'combo_option_detail': 'order/comboOptionDetail',
    'combo_futures_detail': 'order/comboFuturesDetail',
    'position_leg': 'position/slegDetail',
    'fund_orders': 'wm/funds/order/list',
    'fund_history': 'wm/funds/order/historyList',
    'fund_detail': 'wm/funds/order/detail',
    'fund_rules': 'wm/funds/order/getTradingRules',
    'mutual_fund_rules': 'wm/mutualFunds/order/getMfTradingRules',
    'broker': 'account/baseBrokerAccountInfo',
    'futures': 'asset/future/account/summary',
    'open_orders': 'order/openOrders',
    'history': 'order/list',
    'futures_history': 'order/futuresList',
    'activities': 'cashrecord/activities/v2',
    'dividends': 'divIntrest/dividends',
    'order_detail': 'order/detail',
    'option_detail': 'order/optionDetail',
    'futures_detail': 'order/futuresDetail',
}
POST_READS = {'history', 'futures_history', 'activities', 'today_orders', 'option_exercises'}
# The browser scopes these via the query only.
QUERY_SCOPED_POSTS = {
    'configuration', 'features', 'agreement_detail', 'bond_quotes', 'commission',
    'agreement_by_code', 'bond_estimate', 'combo_buying_power',
}
READ_DEFAULTS = {
    'statements': {'type': 'month'},
    'statement_url': {'type': 'MONTH'},
    'fund_orders': {'type': 'open', 'bizType': 'MMF_MF', 'pageSize': 20},
    'fund_history': {'pageSize': 20},
    'filled_orders': {'pageSize': 20},
    'option_exercises': {'startIndex': 0, 'pageSize': 20},
    'today_orders': {'pageSize': 1000},
}
PNL = {
    'summary': 'account/summary/v2',
    'today': 'account/todaySummary/v2',
    'components': 'account/components/v2',
    'period': 'account/period',
    'trades': 'account/trades',
    'dividends': 'account/dividend',
    'trend': 'account/trend',
    'equity': 'account/listNetLiquidationTrend',
    'return': 'account/yieldRate/v2',
    'composition': 'account/constitute',
    'fees': 'account/otherfee',
    'interest': 'account/interest',
    'interest_income': 'account/interestincome',
    'activity_income': 'account/activityIncome',
    'realized': 'account/ticker/realized',
    'futures': 'futures/account/summary',
    'tickers': 'ticker/all',
    'ticker_summary': 'ticker/summary/v2',
    'ticker_trend': 'ticker/trend',
    'ticker_detail': 'ticker/detail/v2',
    'ticker_dividends': 'ticker/dividend',
    'legacy_summary': 'account/getProfitlossAccountSummary',
    'ticker_legacy_detail': 'ticker/tickerDetail',
    'ticker_legacy_orders': 'ticker/orderList',
    'ticker_bonds': 'ticker/bonds',
    'ticker_bond_interest': 'ticker/bondsInterest',
    'ticker_realized': 'ticker/realized/components',
    'ticker_options': 'ticker/options',
    'ticker_orders': 'ticker/orderList/v2',
}
ORDER_PATHS = {
    'stock': ('checkPlace', 'checkModify', 'stockOrderCancel'),
    'option': ('optionCheckPlace', 'optionCheckModify', 'optionCancel'),
    'futures': ('futuresCheckPlace', 'futuresCheckModify', 'futuresOrderCancel'),
    'combo_stock': ('comboOrderCheckPlace', 'comboOrderCheckModify', 'comboOrderCancel'),
    'combo_option': ('comboOptionCheckPlace', 'comboOptionCheckModify', 'comboOptionCancel'),
    'combo_futures': ('comboFuturesCheckPlace', 'comboFuturesCheckModify', 'comboFuturesCancel'),
}


class Brokerage:
    def _broker_request(self, route, params=None, body=None, *, write=False):
        if not self._account_id:
            raise ValueError('Select a brokerage account first')
        if write and not self._trade_token:
            raise ValueError('Brokerage writes require separate trade authorization')
        if not write and route not in READS.values() and route not in {
                'profitloss/' + path for path in PNL.values()}:
            raise ValueError('Not a recognized brokerage read')
        include_token = bool(self._trade_token)
        query = dict(params or {}, secAccountId=self._account_id)
        url = self._urls.base_ustrade_url + '/trading/v1/webull/' + route
        try:
            response = requests.request(
                'GET' if body is None else 'POST', url, params=query, json=body,
                headers=self.build_req_headers(include_trade_token=include_token, include_time=True),
                timeout=self.timeout, allow_redirects=False)
        except requests.RequestException:
            raise BrokerageError(f'Brokerage request failed for {route}') from None
        if response.status_code == 404 and not write and route == READS['today_orders'] and body:
            # Some US accounts only expose the date-filtered order history.
            history = dict(body, endTimeStr=body['startTimeStr'])
            history.setdefault('lastCreateTime0', 0)
            history.setdefault('status', 'All')
            history.setdefault('dateType', 'ORDER')
            return self._broker_request(READS['history'], body=history)
        if response.status_code == 403:
            try:
                error = response.json()
            except ValueError:
                error = None
            if isinstance(error, dict) and error.get('code') == 'trade.token.expire':
                raise BrokerageError(f'Brokerage {route} returned HTTP 403 (trade.token.expire). '
                                     'Trading authorization is missing or expired.')
        if not 200 <= response.status_code < 300:
            raise BrokerageError(f'Brokerage {route} returned HTTP {response.status_code}')
        if response.status_code == 204:
            return None
        try:
            result = response.json()
        except ValueError:
            raise BrokerageError(f'Invalid response for {route}') from None
        if isinstance(result, dict) and (result.get('success') is False or
                ('code' in result and ('msg' in result or 'message' in result)
                 and str(result['code']) not in ('0', '200'))):
            raise BrokerageError(f'Brokerage request rejected for {route}')
        return result

    def get_brokerage_data(self, resource, **filters):
        """Read a named resource. Arbitrary paths are not accepted."""
        if resource not in READS:
            raise ValueError('Unknown brokerage read')
        filters = {**READ_DEFAULTS.get(resource, {}), **filters}
        if resource == 'today_orders':
            today = datetime.now(pytz.timezone('America/New_York')).date()
            filters.setdefault('startTimeStr', today.isoformat())
            date_type = {'Filled': 'FILLED', 'Cancelled': 'UPDATED'}.get(filters.get('status'))
            if date_type:
                filters.setdefault('dateType', date_type)
        if resource in QUERY_SCOPED_POSTS:
            return self._broker_request(READS[resource], body=filters)
        if resource in POST_READS:
            return self._broker_request(READS[resource], body=dict(filters, secAccountId=self._account_id))
        return self._broker_request(READS[resource], filters)

    def get_brokerage_pnl(self, report='summary', *, start_date=None, end_date=None,
                          ticker_id=None, **filters):
        if report not in PNL:
            raise ValueError('Unknown P&L report')
        if report.startswith('ticker_') and not ticker_id:
            raise ValueError('Select a ticker for this report')
        if ticker_id is not None:
            filters['belongTickerId' if report == 'ticker_bonds' else 'tickerId'] = ticker_id
        if (start_date is None) != (end_date is None):
            raise ValueError('Provide both dates or neither')
        if report in ('ticker_orders', 'ticker_legacy_orders') and start_date is None:
            today = datetime.now(pytz.timezone('America/New_York')).date()
            start_date = (today - timedelta(days=365)).isoformat()
            end_date = today.isoformat()
        if start_date is not None:
            filters.update(startDate=start_date, endDate=end_date)
        elif report not in ('today', 'tickers'):
            filters.setdefault('dateRangeType', 'all')
        if report == 'today':
            filters['first'] = 'false'
        if report == 'period':
            filters.setdefault('periodType', 'Day')
        if report in ('ticker_options', 'ticker_bonds', 'ticker_legacy_detail'):
            filters.setdefault('pageIndex', 1)
            filters.setdefault('pageSize', 20)
        if report in ('ticker_orders', 'ticker_legacy_orders'):
            filters.setdefault('limit', 20)
        if report in ('summary', 'return', 'legacy_summary'):
            filters.setdefault('indexTickerId', 913353822)
        return self._broker_request('profitloss/' + PNL[report], filters)

    def get_futures_account(self):
        return self.get_brokerage_data('futures')

    def get_history_orders(self, status='All', count=20, *, futures=False, start=None,
                           end=None, cursor=0, action=None, ticker_id=None):
        filters = dict(status=status, pageSize=count, dateType='ORDER', lastCreateTime0=cursor,
                       startTimeStr=start, endTimeStr=end, action=action, tickerId=ticker_id)
        return self.get_brokerage_data('futures_history' if futures else 'history',
                                       **{k: v for k, v in filters.items() if v is not None})

    def get_activities(self, index=1, size=50):
        return self.get_brokerage_data('activities', pageIndex=index, pageSize=size,
                                       conditions=[{'key': k, 'values': ['all']} for k in ('date', 'category')])

    def _broker_order(self, asset, operation, fields):
        if asset not in ORDER_PATHS or operation not in ('place', 'modify', 'cancel'):
            raise ValueError('Unsupported brokerage order operation')
        route = 'order/' + ORDER_PATHS[asset][('place', 'modify', 'cancel').index(operation)]
        data = dict(fields)
        if 'secAccountId' in data or 'paperId' in data or 'accountId' in data:
            raise ValueError('An order cannot override the selected account')
        data.setdefault('serialId', str(uuid.uuid4()))
        if operation == 'cancel':
            if not data.get('orderId'):
                raise ValueError('An order ID is required')
            if asset == 'stock':
                return self._broker_request(route, data, write=True)
            if asset == 'combo_stock':
                combo = {'comboId': data['orderId']}
                return self._broker_request(route, combo, combo, write=True)
            if asset.startswith('combo_'):
                return self._broker_request(route, body={'cancelOrders': [data['orderId']],
                                                        'serialId': data['serialId']}, write=True)
            return self._broker_request(route, data, {}, write=True)
        if asset.startswith('combo_'):
            key = 'newOrders' if operation == 'place' else 'modifyOrders'
            if not isinstance(data.get(key), (list, tuple)) or len(data[key]) < 2:
                raise ValueError('Provide at least two component orders')
            if any({'secAccountId', 'accountId', 'paperId'} & item.keys() for item in data[key]):
                raise ValueError('Component orders cannot override the selected account')
            data[key] = [dict(item, serialId=str(uuid.uuid4())) for item in data[key]]
        elif operation == 'modify' and not data.get('orderId'):
            raise ValueError('An order ID is required for replacement')
        if asset in ('stock', 'futures'):
            data['assetType'] = asset
        data['checkOrPlace'] = 'PLACE'
        return self._broker_request(route, body=data, write=True)

    def place_order_futures(self, ticker_id, action, quantity, *, order_type='LMT',
                            price=None, tif='DAY', **fields):
        if not ticker_id or action not in ('BUY', 'SELL') or type(quantity) is not int or quantity <= 0:
            raise ValueError('A contract, side and positive whole quantity are required')
        if 'LMT' in order_type and price is None:
            raise ValueError('Limit orders require a price')
        if price is not None:
            fields['lmtPrice'] = price
        return self._broker_order('futures', 'place', dict(fields, tickerId=ticker_id,
                                  action=action, quantity=quantity, orderType=order_type, timeInForce=tif))

    def modify_order_futures(self, order_id, **changes):
        if not changes:
            raise ValueError('Supply replacement fields')
        return self._broker_order('futures', 'modify', dict(changes, orderId=order_id))

    def place_combo(self, asset, orders, **fields):
        return self._broker_order('combo_' + asset, 'place', dict(fields, newOrders=orders))

    def modify_combo(self, asset, orders, **fields):
        return self._broker_order('combo_' + asset, 'modify', dict(fields, modifyOrders=orders))

    def cancel_order(self, order_id='', *, asset='stock'):
        return self._broker_order(asset, 'cancel', {'orderId': order_id})
