import argparse
import collections
import getpass
import hashlib
import json
import os
import pickle
import requests
import time
import uuid
import warnings

from datetime import datetime
from pathlib import Path
from email_validator import validate_email, EmailNotValidError
from pandas import DataFrame
from pytz import timezone

from . import endpoints, session
from .paper import PaperTrading
from .brokerage import Brokerage
from .webreads import WebReads
from .webchanges import WebChanges

class webull(Brokerage, WebReads, WebChanges):

    def __init__(self, region_code=None, *, did=None) :
        self._did = did or self._get_did()
        self._session_file = None
        self._user_domain = session.user_domain(None)
        self._headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:99.0) Gecko/20100101 Firefox/99.0',
            'Accept': '*/*',
            'Accept-Encoding': 'gzip, deflate',
            'Accept-Language': 'en-US,en;q=0.5',
            'Content-Type': 'application/json',
            'platform': 'web',
            'hl': 'en',
            'os': 'web',
            'osv': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:99.0) Gecko/20100101 Firefox/99.0',
            'app': 'global',
            'appid': 'webull-webapp',
            'ver': '3.39.18',
            'lzone': 'dc_core_r001',
            'ph': 'MacOS Firefox',
            'locale': 'eng',
            # 'reqid': req_id,
            'device-type': 'Web',
            'did': self._did
        }

        #endpoints
        self._urls = endpoints.urls()

        #sessions
        self._account_id = ''
        self._trade_token = ''
        self._access_token = ''
        self._refresh_token = ''
        self._token_expire = ''
        self._uuid = ''

        #miscellaenous
        self._region_code = region_code or 6
        self.zone_var = 'dc_core_r001'
        self.timeout = 15

    def _get_did(self, path=''):
        '''
        Makes a unique device id from a random uuid (uuid.uuid4).
        if the pickle file doesn't exist, this func will generate a random 32 character hex string
        uuid and save it in a pickle file for future use. if the file already exists it will
        load the pickle file to reuse the did. Having a unique did appears to be very important
        for the MQTT web socket protocol

        path: path to did.bin. For example _get_did('cache') will search for cache/did.bin instead.

        :return: hex string of a 32 digit uuid
        '''
        filename = 'did.bin'
        if path:
            filename = os.path.join(path, filename)
        if os.path.exists(filename):
            did = pickle.load(open(filename,'rb'))
        else:
            did = uuid.uuid4().hex
            pickle.dump(did, open(filename, 'wb'))
        return did

    def _set_did(self, did, path=''):
        '''
        If your starting to use this package after webull's new image verification for login, you'll
        need to login from a browser to get your did file in order to login through this api. You can
        find your did file by using this link:

        https://github.com/tedchou12/webull/wiki/Workaround-for-Login

        and then headers tab instead of response head, and finally look for the did value from the
        request headers.

        Then, you can run this program to save your did into did.bin so that it can be accessed in the
        future without the did explicitly being in your code.

        path: path to did.bin. For example _get_did('cache') will search for cache/did.bin instead.
        '''
        filename = 'did.bin'
        if path:
            filename = os.path.join(path, filename)
        pickle.dump(did, open(filename, 'wb'))
        return True

    def build_req_headers(self, include_trade_token=False, include_time=False, include_zone_var=True):
        '''
        Build default set of header params
        '''
        headers = self._headers.copy()
        req_id = str(uuid.uuid4().hex)
        headers['reqid'] = req_id
        headers['did'] = self._did
        headers['access_token'] = self._access_token
        if include_trade_token :
            headers['t_token'] = self._trade_token
        if include_time :
            headers['t_time'] = str(round(time.time() * 1000))
        if include_zone_var :
            headers['lzone'] = self.zone_var
        return headers


    def login(self, username='', password='', device_name='', mfa='', question_id='', question_answer='', save_token=False, token_path=None):
        '''
        Login with email or phone number

        phone numbers must be a str in the following form
        US '+1-XXXXXXX'
        CH '+86-XXXXXXXXXXX'
        '''

        if not username or not password:
            raise ValueError('username or password is empty')

        # with webull md5 hash salted
        password = ('wl_app-a&b@!423^' + password).encode('utf-8')
        md5_hash = hashlib.md5(password)

        account_type = self.get_account_type(username)

        if device_name == '' :
            device_name = 'default_string'

        data = {
            'account': username,
            'accountType': str(account_type),
            'deviceId': self._did,
            'deviceName': device_name,
            'grade': 1,
            'pwd': md5_hash.hexdigest(),
            'regionId': self._region_code
        }

        if mfa != '' :
            data['extInfo'] = {
                'codeAccountType': account_type,
                'verificationCode': mfa
            }
            headers = self.build_req_headers()
        else :
            headers = self._headers

        if question_id != '' and question_answer != '' :
            data['accessQuestions'] = json.dumps([dict(questionId=str(question_id), answer=str(question_answer))])

        response = requests.post(self._urls.login(), json=data, headers=headers,
                                 timeout=self.timeout, allow_redirects=False)
        result = response.json()
        if 'accessToken' in result :
            self._trade_token = ''
            self._access_token = result['accessToken']
            self._refresh_token = result['refreshToken']
            self._token_expire = result['tokenExpireTime']
            self._uuid = result['uuid']
            self._user_domain = session.user_domain(result.get('userDomain'))
            self._urls.set_user_domain(self._user_domain)
            self._account_id = self.get_account_id()
            if save_token:
                self._save_token(result, token_path)
        return result

    def get_mfa(self, username='', *, verification=None):
        """Submit an already completed verification challenge. No challenge automation."""
        if not isinstance(verification, dict) or not all(verification.get(k) for k in ('token', 'sign')):
            raise ValueError('Complete Webull verification before requesting a code')
        data = dict(verification, account=username.strip(), accountType=self.get_account_type(username),
                    codeType=5, deviceId=self._did)
        response = requests.post(self._urls.get_mfa(), json=data,
                                 headers=self.build_req_headers(include_time=True),
                                 timeout=self.timeout, allow_redirects=False)
        if response.status_code != 200:
            return False
        result = response.json() if response.content else {}
        return result.get('success', True) and str(result.get('code', '0')) in ('0', '200')

    def check_mfa(self, username='', mfa='') :
        account_type = self.get_account_type(username)

        data = {'account': str(username),
                'accountType': str(account_type),
                'code': str(mfa),
                'codeType': int(5)}

        response = requests.post(self._urls.check_mfa(), json=data, headers=self._headers,
                                 timeout=self.timeout, allow_redirects=False)
        data = response.json()

        return data

    def _security_request(self, url, username, **extra):
        data = dict(account=username.strip(), accountType=self.get_account_type(username),
                    event='PRODUCT_LOGIN', **extra)
        response = requests.post(url, json=data, headers=self.build_req_headers(),
                                 timeout=self.timeout, allow_redirects=False)
        return response.json()

    def get_security(self, username=''):
        return self._security_request(self._urls.get_security(), username)

    def next_security(self, username=''):
        return self._security_request(self._urls.next_security(), username)

    def check_security(self, username='', question_id='', question_answer=''):
        answers = [{'questionId': str(question_id), 'answer': str(question_answer)}]
        return self._security_request(self._urls.check_security(), username, answerList=answers)

    def login_prompt(self):
        '''
        End login session
        '''
        uname = input('Enter Webull Username:')
        pwd = getpass.getpass('Enter Webull Password:')
        self.trade_pin = getpass.getpass('Enter 6 digit Webull Trade PIN:')
        self.login(uname, pwd)
        return self.get_trade_token(self.trade_pin)

    def logout(self):
        '''
        End login session
        '''
        headers = self.build_req_headers()
        response = requests.get(self._urls.logout(), headers=headers, timeout=self.timeout)
        return response.status_code

    def api_login(self, access_token='', refresh_token='', token_expire='', uuid='', mfa=''):
        self._trade_token = ''
        self._access_token = access_token
        self._refresh_token = refresh_token
        self._token_expire = token_expire
        self._uuid = uuid
        self._account_id = self.get_account_id()

    @classmethod
    def from_session(cls, filename, region_code=None):
        """Load JSON locally without account discovery or network activity."""
        path = Path(filename).resolve()
        data = json.loads(path.read_text(encoding='utf8'))
        session.validate(data)
        client = cls(region_code=region_code, did=data['did'])
        client._session_file = path
        client._access_token = data['accessToken']
        client._refresh_token = data['refreshToken']
        client._token_expire = data['tokenExpireTime']
        client._uuid = data.get('uuid', '')
        client._user_domain = session.user_domain(data.get('userDomain'))
        client._urls.set_user_domain(client._user_domain)
        return client

    def refresh_if_needed(self):
        """Check the web client's 72-hour renewal window when called."""
        if session.expires_in(self._token_expire) <= 72 * 3600:
            return self.refresh_login()
        return None

    def refresh_login(self, save_token=False, token_path=None):
        """Renew a session without submitting a trade token or following redirects."""
        if not self._refresh_token:
            raise ValueError('Missing refresh token')
        try:
            response = requests.post(self._urls.refresh_login(self._refresh_token),
                                     headers=self.build_req_headers(), timeout=self.timeout,
                                     allow_redirects=False)
        except requests.RequestException:
            raise ValueError('Webull refresh request failed') from None
        if response.status_code != 200:
            raise ValueError(f'Webull refresh failed (HTTP {response.status_code})')
        try:
            result = response.json()
        except ValueError:
            raise ValueError('Invalid Webull refresh response') from None
        if not isinstance(result, dict) or result.get('success') is False:
            raise ValueError('Webull rejected the refresh')
        data = dict(result, did=self._did)
        session.validate(data)
        if session.expires_in(data['tokenExpireTime']) <= 0:
            raise ValueError('Expired refresh response')
        domain = session.user_domain(data.get('userDomain') or self._user_domain)
        self._access_token = data['accessToken']
        self._refresh_token = data['refreshToken']
        self._token_expire = data['tokenExpireTime']
        self._uuid = data.get('uuid') or self._uuid
        self._user_domain = domain
        self._urls.set_user_domain(domain)
        if self._session_file:
            self._save_token(result)
        if save_token and (not self._session_file or token_path is not None):
            self._save_token(result, token_path)
        return result

    def _save_token(self, token=None, path=None):
        file = self._session_file if path is None else None
        if file is None:
            file = Path(path or '.') / 'webull_credentials.json'
        data = {key: token[key] for key in ('accessToken', 'refreshToken', 'tokenExpireTime')}
        data.update(did=self._did, uuid=self._uuid, userDomain=self._user_domain)
        session.save(file, data)
        return True

    def get_detail(self):
        '''
        get some contact details of your account name, email/phone, region, avatar...etc
        '''
        headers = self.build_req_headers()

        response = requests.get(self._urls.user(), headers=headers, timeout=self.timeout)
        result = response.json()

        return result

    def get_account_id(self, id=0):
        '''
        get account id
        call account id before trade actions
        '''
        headers = self.build_req_headers()

        self._account_id = None
        self._trade_token = ''
        response = requests.get(self._urls.account_id(), headers=headers, timeout=self.timeout,
                                allow_redirects=False)
        result = response.json()
        if result['success'] and len(result['data']) > 0 :
            self.zone_var = str(result['data'][int(id)]['rzone'])
            self._account_id = str(result['data'][int(id)]['secAccountId'])
            return self._account_id
        else:
            return None

    def get_account(self):
        '''
        get important details of account, positions, portfolio stance...etc
        '''
        headers = self.build_req_headers()
        response = requests.get(self._urls.account(self._account_id), headers=headers, timeout=self.timeout)
        result = response.json()
        return result

    def get_positions(self):
        '''
        output standing positions of stocks
        '''
        data = self.get_account()
        return data['positions']

    def get_portfolio(self):
        '''
        output numbers of portfolio
        '''
        data = self.get_account()
        output = {}
        for item in data['accountMembers']:
            output[item['key']] = item['value']
        return output

    def get_current_orders(self) :
        '''
        Get open/standing orders
        '''
        data = self.get_account()
        return data['openOrders']

    def get_trade_token(self, password=None):
        """Verify once, prompting locally if omitted. Keep authorization in memory."""
        import getpass
        import warnings

        self._trade_token = ''
        if password is None:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('Webull trading PIN (hidden, Enter cancels): ')
            if password and (len(password) != 6 or not password.isascii() or not password.isdigit()):
                raise ValueError('Expected a six-digit trading PIN')
        if not password:
            return False
        digest = hashlib.md5(('wl_app-a&b@!423^' + password).encode('utf-8')).hexdigest()
        del password
        try:
            response = requests.post(self._urls.trade_token(), json={'pwd': digest},
                                     headers=self.build_req_headers(include_time=True),
                                     timeout=self.timeout, allow_redirects=False)
            if response.status_code != 200:
                return False
            result = response.json()
        except (requests.RequestException, ValueError):
            return False
        if not isinstance(result, dict) or result.get('success') is False:
            return False
        payload = result.get('data') or result
        token = payload.get('tradeToken') if isinstance(payload, dict) else None
        if not isinstance(token, str) or not token:
            return False
        self._trade_token = token
        return True

    '''
    Lookup ticker_id
    Ticker issue, will attempt to find an exact match, if none is found, match the first one
    '''
    def get_ticker(self, stock=''):
        headers = self.build_req_headers()
        ticker_id = 0
        if stock and isinstance(stock, str):
            response = requests.get(self._urls.stock_id(stock, self._region_code), headers=headers, timeout=self.timeout)
            result = response.json()
            if result.get('data') :
                for item in result['data'] : # implies multiple tickers, but only assigns last one?
                    if 'symbol' in item and item['symbol'] == stock :
                        ticker_id = item['tickerId']
                        break
                    elif 'disSymbol' in item and item['disSymbol'] == stock :
                        ticker_id = item['tickerId']
                        break
                if ticker_id == 0 :
                    ticker_id = result['data'][0]['tickerId']
            else:
                raise ValueError('TickerId could not be found for stock {}'.format(stock))
        else:
            raise ValueError('Stock symbol is required')
        return ticker_id

    '''
    Get stock public info
    get price quote
    tId: ticker ID str
    '''
    def get_ticker_info(self, stock=None, tId=None) :
        headers = self.build_req_headers()
        if not stock and not tId:
            raise ValueError('Must provide a stock symbol or a stock id')

        if stock :
            try:
                tId = str(self.get_ticker(stock))
            except ValueError as _e:
                raise ValueError("Could not find ticker for stock {}".format(stock))
        response = requests.get(self._urls.stock_detail(tId), headers=headers, timeout=self.timeout)
        result = response.json()
        return result

    '''
    Get all tickers from a region
    region id: https://github.com/tedchou12/webull/wiki/What-is-the-region_id%3F
    '''
    def get_all_tickers(self, region_code=None):
        """Return unique ticker objects from the regional screener, following its opaque cursor."""
        result = {}
        cursor = 200
        seen = set()
        while cursor:
            if cursor in seen:
                raise ValueError('Repeated Webull screener cursor')
            seen.add(cursor)
            page = self.run_screener(region=region_code, fetch=cursor)
            for item in page['items']:
                ticker = item['ticker']
                result[ticker['tickerId']] = ticker
            cursor = page.get('nextFetch')
        if len(result) < page.get('total', 0):
            warnings.warn('Webull returned a partial ticker list before the reported total',
                          RuntimeWarning, stacklevel=2)
        return list(result.values())

    def get_quote(self, stock=None, tId=None):
        '''
        get price quote
        tId: ticker ID str
        '''
        headers = self.build_req_headers()
        if not stock and not tId:
            raise ValueError('Must provide a stock symbol or a stock id')

        if stock:
            try:
                tId = str(self.get_ticker(stock))
            except ValueError as _e:
                raise ValueError("Could not find ticker for stock {}".format(stock))
        response = requests.get(self._urls.quotes(tId), headers=headers, timeout=self.timeout)
        result = response.json()
        return result

    def place_order(self, stock=None, tId=None, price=0, action='BUY', orderType='LMT', enforce='GTC', quant=0, outsideRegularTradingHour=True, stpPrice=None, trial_value=0, trial_type='DOLLAR'):
        '''
        Place an order

        price: float (LMT / STP LMT Only)
        action: BUY / SELL / SHORT
        ordertype : LMT / MKT / STP / STP LMT / STP TRAIL
        timeinforce:  GTC / DAY / IOC
        outsideRegularTradingHour: True / False
        stpPrice: float (STP / STP LMT Only)
        trial_value: float (STP TRIAL Only)
        trial_type: DOLLAR / PERCENTAGE (STP TRIAL Only)
        '''
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')

        data = {
            'action': action,
            'comboType': 'NORMAL',
            'orderType': orderType,
            'outsideRegularTradingHour': outsideRegularTradingHour,
            'quantity': int(quant),
            'serialId': str(uuid.uuid4()),
            'tickerId': tId,
            'timeInForce': enforce
        }

        # Market orders do not support extended hours trading.
        if orderType == 'MKT' :
            data['outsideRegularTradingHour'] = False
        elif orderType == 'LMT':
            data['lmtPrice'] = float(price)
        elif orderType == 'STP' :
            data['auxPrice'] = float(stpPrice)
        elif orderType == 'STP LMT' :
            data['lmtPrice'] = float(price)
            data['auxPrice'] = float(stpPrice)
        elif orderType == 'STP TRAIL' :
            data['trailingStopStep'] = float(trial_value)
            data['trailingType'] = str(trial_type)

        return self._broker_order('stock', 'place', data)

    def modify_order(self, order=None, order_id=0, stock=None, tId=None, price=0, action=None, orderType=None, enforce=None, quant=0, outsideRegularTradingHour=None):
        '''
        Modify an order
        order_id: order_id
        action: BUY / SELL
        ordertype : LMT / MKT / STP / STP LMT / STP TRAIL
        timeinforce:  GTC / DAY / IOC
        outsideRegularTradingHour: True / False
        '''
        if not order and not order_id:
            raise ValueError('Must provide an order or order_id')


        modifiedAction = action or order['action']
        modifiedLmtPrice = float(price or order['lmtPrice'])
        modifiedOrderType = orderType or order['orderType']
        modifiedOutsideRegularTradingHour = outsideRegularTradingHour if type(outsideRegularTradingHour) == bool else order['outsideRegularTradingHour']
        modifiedEnforce = enforce or order['timeInForce']
        modifiedQuant = int(quant or order['quantity'])
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else :
            tId = order['ticker']['tickerId']
        order_id = order_id or order['orderId']

        data = {
            'action': modifiedAction,
            'lmtPrice': modifiedLmtPrice,
            'orderType': modifiedOrderType,
            'quantity': modifiedQuant,
            'comboType': 'NORMAL',
            'outsideRegularTradingHour': modifiedOutsideRegularTradingHour,
            'serialId': str(uuid.uuid4()),
            'orderId': order_id,
            'tickerId': tId,
            'timeInForce': modifiedEnforce
        }
        #Market orders do not support extended hours trading.
        if data['orderType'] == 'MKT':
            data['outsideRegularTradingHour'] = False

        return self._broker_order('stock', 'modify', data)

    def place_order_otoco(self, stock='', price='', stop_loss_price='', limit_profit_price='', time_in_force='DAY', quant=0) :
        '''
        OTOCO: One-triggers-a-one-cancels-the-others, aka Bracket Ordering
        Submit a buy order, its fill will trigger sell order placement. If one sell fills, it will cancel the other
         sell
        '''
        data1 = {
            'newOrders': [
                {'orderType': 'LMT', 'timeInForce': time_in_force, 'quantity': int(quant),
                 'outsideRegularTradingHour': False, 'action': 'BUY', 'tickerId': self.get_ticker(stock),
                 'lmtPrice': float(price), 'comboType': 'MASTER'},
                {'orderType': 'STP', 'timeInForce': time_in_force, 'quantity': int(quant),
                 'outsideRegularTradingHour': False, 'action': 'SELL', 'tickerId': self.get_ticker(stock),
                 'auxPrice': float(stop_loss_price), 'comboType': 'STOP_LOSS'},
                {'orderType': 'LMT', 'timeInForce': time_in_force, 'quantity': int(quant),
                 'outsideRegularTradingHour': False, 'action': 'SELL', 'tickerId': self.get_ticker(stock),
                 'lmtPrice': float(limit_profit_price), 'comboType': 'STOP_PROFIT'}
            ]
        }

        return self.place_combo('stock', data1['newOrders'])

    def modify_order_otoco(self, order_id1='', order_id2='', order_id3='', stock='', price='', stop_loss_price='', limit_profit_price='', time_in_force='DAY', quant=0) :
        '''
        OTOCO: One-triggers-a-one-cancels-the-others, aka Bracket Ordering
        Submit a buy order, its fill will trigger sell order placement. If one sell fills, it will cancel the other
         sell
        '''

        data = {'modifyOrders': [
            {'orderType': 'LMT', 'timeInForce': time_in_force, 'quantity': int(quant), 'orderId': str(order_id1),
             'outsideRegularTradingHour': False, 'action': 'BUY', 'tickerId': self.get_ticker(stock),
             'lmtPrice': float(price), 'comboType': 'MASTER', 'serialId': str(uuid.uuid4())},
            {'orderType': 'STP', 'timeInForce': time_in_force, 'quantity': int(quant), 'orderId': str(order_id2),
             'outsideRegularTradingHour': False, 'action': 'SELL', 'tickerId': self.get_ticker(stock),
             'auxPrice': float(stop_loss_price), 'comboType': 'STOP_LOSS', 'serialId': str(uuid.uuid4())},
            {'orderType': 'LMT', 'timeInForce': time_in_force, 'quantity': int(quant), 'orderId': str(order_id3),
             'outsideRegularTradingHour': False, 'action': 'SELL', 'tickerId': self.get_ticker(stock),
             'lmtPrice': float(limit_profit_price), 'comboType': 'STOP_PROFIT', 'serialId': str(uuid.uuid4())}],
            'serialId': str(uuid.uuid4())
        }

        return self.modify_combo('stock', data['modifyOrders'])

    def cancel_order_otoco(self, combo_id=''):
        return self.cancel_order(combo_id, asset='combo_stock')

    def place_order_crypto(self, stock=None, tId=None, price=0, action='BUY', orderType='LMT', enforce='DAY', entrust_type='QTY', quant=0, outsideRegularTradingHour=False) :
        '''
        Place Crypto order
        price: Limit order entry price
        quant: dollar amount to buy/sell when entrust_type is CASH else the decimal or fractional amount of shares to buy
        action: BUY / SELL
        entrust_type: CASH / QTY
        ordertype : LMT / MKT
        timeinforce:  DAY
        outsideRegularTradingHour: True / False
        '''
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')

        headers = self.build_req_headers(include_trade_token=True, include_time=True)
        data = {
            'action': action,
            'assetType': 'crypto',
            'comboType': 'NORMAL',
            'entrustType': entrust_type,
            'lmtPrice': str(price),
            'orderType': orderType,
            'outsideRegularTradingHour': outsideRegularTradingHour,
            'quantity': str(quant),
            'serialId': str(uuid.uuid4()),
            'tickerId': tId,
            'timeInForce': enforce
        }

        if not self._trade_token or not self._account_id:
            raise ValueError('Select an account and authorize trading first')
        response = requests.post(self._urls.place_orders(self._account_id), json=data, headers=headers,
                                 timeout=self.timeout, allow_redirects=False)
        return response.json()

    '''
    Actions related to options
    '''
    def get_option_quote(self, stock=None, tId=None, optionId=None):
        '''
        get option quote
        '''
        if not stock and not tId:
            raise ValueError('Must provide a stock symbol or a stock id')

        if stock:
            try:
                tId = str(self.get_ticker(stock))
            except ValueError as _e:
                raise ValueError("Could not find ticker for stock {}".format(stock))
        headers = self.build_req_headers()
        if isinstance(optionId, (tuple, list)):
            optionId = ','.join(map(str, optionId))
        params = {'tickerId': tId, 'derivativeIds': optionId}
        return requests.get(self._urls.option_quotes(), params=params, headers=headers, timeout=self.timeout).json()

    def get_options_expiration_dates(self, stock=None, count=-1):
        '''
        returns a list of options expiration dates
        '''
        headers = self.build_req_headers()
        data = {'count': count,
                'direction': 'all',
                'tickerId': self.get_ticker(stock)}

        res = requests.post(self._urls.options_exp_dat_new(), json=data, headers=headers, timeout=self.timeout).json()
        r_data = []
        for entry in res['expireDateList'] :
            r_data.append(entry['from'])

        return r_data

    def get_options(self, stock=None, count=-1, includeWeekly=1, direction='all', expireDate=None, queryAll=0):
        '''
        get options and returns a dict of options contracts
        params:
            stock: symbol
            count: -1
            includeWeekly: 0 or 1 (deprecated)
            direction: all, call, put
            expireDate: contract expire date
            queryAll: 0 (deprecated)
        '''
        headers = self.build_req_headers()
        # get next closet expiredate if none is provided
        if not expireDate:
            dates = self.get_options_expiration_dates(stock)
            # ensure we don't provide an option that has < 1 day to expire
            for d in dates:
                if d['days'] > 0:
                    expireDate = d['date']
                    break

        data = {'count': count,
                'direction': direction,
                'tickerId': self.get_ticker(stock)}

        res = requests.post(self._urls.options_exp_dat_new(), json=data, headers=headers, timeout=self.timeout).json()
        t_data = []
        for entry in res['expireDateList'] :
            if str(entry['from']['date']) == expireDate :
                t_data = entry['data']

        r_data = {}
        for entry in t_data :
            if entry['strikePrice'] not in r_data :
                r_data[entry['strikePrice']] = {}
            r_data[entry['strikePrice']][entry['direction']] = entry

        r_data = dict(sorted(r_data.items()))

        rr_data = []
        for s_price in r_data :
            rr_entry = {'strikePrice': s_price}
            if 'call' in r_data[s_price] :
                rr_entry['call'] = r_data[s_price]['call']
            if 'put' in r_data[s_price] :
                rr_entry['put'] = r_data[s_price]['put']
            rr_data.append(rr_entry)

        return rr_data

    def get_options_by_strike_and_expire_date(self, stock=None, expireDate=None, strike=None, direction='all'):
        '''
        get a list of options contracts by expire date and strike price
        strike: string
        '''

        opts = self.get_options(stock=stock, expireDate=expireDate, direction=direction)
        return [c for c in opts if c['strikePrice'] == strike]

    def place_order_option(self, optionId=None, lmtPrice=None, stpPrice=None, action=None, orderType='LMT', enforce='DAY', quant=0):
        '''
        create buy / sell order
        stock: string
        lmtPrice: float
        stpPrice: float
        action: string BUY / SELL
        optionId: string
        orderType: MKT / LMT / STP / STP LMT
        enforce: GTC / DAY
        quant: int
        '''
        data = {
            'orderType': orderType,
            'serialId': str(uuid.uuid4()),
            'timeInForce': enforce,
            'orders': [{'quantity': int(quant), 'action': action, 'tickerId': int(optionId), 'tickerType': 'OPTION'}],
        }

        if orderType == 'LMT' and lmtPrice :
            data['lmtPrice'] = float(lmtPrice)
        elif orderType == 'STP' and stpPrice :
            data['auxPrice'] = float(stpPrice)
        elif orderType == 'STP LMT' and lmtPrice and stpPrice :
            data['lmtPrice'] = float(lmtPrice)
            data['auxPrice'] = float(stpPrice)

        return self._broker_order('option', 'place', data)

    def modify_order_option(self, order=None, lmtPrice=None, stpPrice=None, enforce=None, quant=0):
        '''
        order: dict from get_current_orders
        stpPrice: float
        lmtPrice: float
        enforce: GTC / DAY
        quant: int
        '''
        data = {
            'comboId': order['comboId'],
            'orderType': order['orderType'],
            'timeInForce': enforce or order['timeInForce'],
            'serialId': str(uuid.uuid4()),
            'orders': [{'quantity': quant or order['totalQuantity'],
                        'action': order['action'],
                        'tickerId': order['ticker']['tickerId'],
                        'tickerType': 'OPTION',
                        'orderId': order['orderId']}]
        }

        if order['orderType'] == 'LMT' and (lmtPrice or order.get('lmtPrice')):
            data['lmtPrice'] = lmtPrice or order['lmtPrice']
        elif order['orderType'] == 'STP' and (stpPrice or order.get('auxPrice')):
            data['auxPrice'] = stpPrice or order['auxPrice']
        elif order['orderType'] == 'STP LMT' and (stpPrice or order.get('auxPrice')) and (lmtPrice or order.get('lmtPrice')):
            data['auxPrice'] = stpPrice or order['auxPrice']
            data['lmtPrice'] = lmtPrice or order['lmtPrice']

        data['orderId'] = order['orderId']
        return self._broker_order('option', 'modify', data)

    def cancel_all_orders(self):
        '''
        Cancels all open (aka 'working') orders
        '''
        open_orders = self.get_current_orders()
        for order in open_orders:
            self.cancel_order(order['orderId'])

    def get_tradable(self, stock='') :
        '''
        get if stock is tradable
        '''
        headers = self.build_req_headers()
        response = requests.get(self._urls.is_tradable(self.get_ticker(stock)), headers=headers, timeout=self.timeout)

        return response.json()

    def alerts_list(self) :
        '''
        Get alerts
        '''
        headers = self.build_req_headers()

        response = requests.get(self._urls.list_alerts(), headers=headers, timeout=self.timeout)
        result = response.json()
        if 'data' in result:
            return result.get('data', [])
        else:
            return None

    def alerts_remove(self, alert=None, priceAlert=True, smartAlert=True):
        '''
        remove alert
        alert is retrieved from alert_list
        '''
        headers = self.build_req_headers()

        if alert.get('tickerWarning') and priceAlert:
            alert['tickerWarning']['remove'] = True
            alert['warningInput'] = alert['tickerWarning']

        if alert.get('eventWarning') and smartAlert:
            alert['eventWarning']['remove'] = True
            for rule in alert['eventWarning']['rules']:
                rule['active'] = 'off'
            alert['eventWarningInput'] = alert['eventWarning']

        response = requests.post(self._urls.remove_alert(), json=alert, headers=headers, timeout=self.timeout)
        if response.status_code != 200:
            raise Exception('alerts_remove failed', response.status_code, response.reason)
        return True

    def alerts_add(self, stock=None, frequency=1, interval=1, priceRules=[], smartRules=[]):
        '''
        add price/percent/volume alert
        frequency: 1 is once a day, 2 is once a minute
        interval: 1 is once, 0 is repeating
        priceRules: list of dicts with below attributes per alert
            field: price , percent , volume
            type: price (above/below), percent (above/below), volume (vol in thousands)
            value: price, percent, volume amount
            remark: comment
        rules example:
        priceRules = [{'field': 'price', 'type': 'above', 'value': '900.00', 'remark': 'above'}, {'field': 'price', 'type': 'below',
             'value': '900.00', 'remark': 'below'}]
        smartRules = [{'type':'earnPre','active':'on'},{'type':'fastUp','active':'on'},{'type':'fastDown','active':'on'},
            {'type':'week52Up','active':'on'},{'type':'week52Down','active':'on'},{'type':'day5Down','active':'on'}]
        '''
        headers = self.build_req_headers()

        rule_keys = ['value', 'field', 'remark', 'type', 'active']
        for line, rule in enumerate(priceRules, start=1):
            for key in rule:
                if key not in rule_keys:
                    raise Exception('malformed price alert priceRules found.')
            rule['alertRuleKey'] = line
            rule['active'] = 'on'

        alert_keys = ['earnPre', 'fastUp', 'fastDown', 'week52Up', 'week52Down', 'day5Up', 'day10Up', 'day20Up', 'day5Down', 'day10Down', 'day20Down']
        for rule in smartRules:
            if rule['type'] not in alert_keys:
                raise Exception('malformed smart alert smartRules found.')

        try:
            stock_data = self.get_tradable(stock)['data'][0]
            data = {
                'regionId': stock_data['regionId'],
                'tickerType': stock_data['type'],
                'tickerId': stock_data['tickerId'],
                'tickerSymbol': stock,
                'disSymbol': stock,
                'tinyName': stock_data['name'],
                'tickerName': stock_data['name'],
                'exchangeCode': stock_data['exchangeCode'],
                'showCode': stock_data['disExchangeCode'],
                'disExchangeCode': stock_data['disExchangeCode'],
                'eventWarningInput': {
                    'tickerId': stock_data['tickerId'],
                    'rules': smartRules,
                    'remove': False,
                    'del': False
                },
                'warningInput': {
                    'warningFrequency': frequency,
                    'warningInterval': interval,
                    'rules': priceRules,
                    'tickerId': stock_data['tickerId']
                }
            }
        except Exception as e:
            print(f'failed to build alerts_add payload data. error: {e}')

        response = requests.post(self._urls.add_alert(), json=data, headers=headers, timeout=self.timeout)
        if response.status_code != 200:
            raise Exception('alerts_add failed', response.status_code, response.reason)
        return True

    def active_gainer_loser(self, direction='gainer', rank_type='afterMarket', count=50) :
        '''
        gets gainer / loser / active stocks sorted by change
        direction: gainer / loser / active
        rank_type: preMarket / afterMarket / 5min / 1d / 5d / 1m / 3m / 52w (gainer/loser)
                   volume / turnoverRatio / range (active)
        '''
        headers = self.build_req_headers()

        url = self._urls.active_gainers_losers(direction, self._region_code, rank_type, count)
        if direction == 'active':
            params = dict(source=1, regionId=self._region_code, rankType=rank_type, pageIndex=1, pageSize=count)
            response = requests.post(url, json=params, headers=headers, timeout=self.timeout)
        else:
            response = requests.get(url, headers=headers, timeout=self.timeout)
        result = response.json()

        return result

    def run_screener(self, region=None, price_lte=None, price_gte=None, pct_chg_gte=None, pct_chg_lte=None, sort=None,
                     sort_dir=None, vol_lte=None, vol_gte=None, *, fetch=200):
        '''
        Notice the fact that endpoints are reversed on lte and gte, but this function makes it work correctly
        Also screeners are not sent by name, just the parameters are sent
        example: run_screener( price_lte=.10, price_gte=5, pct_chg_lte=.035, pct_chg_gte=.51)
        just a start, add more as you need it
        '''

        jdict = collections.defaultdict(dict)
        jdict['fetch'] = fetch
        jdict['rules'] = collections.defaultdict(str)
        jdict['sort'] = collections.defaultdict(str)
        jdict['attach'] = {'hkexPrivilege': 'true'}  #unknown meaning, was in network trace

        jdict['rules']['wlas.screener.rule.region'] = f'securities.region.name.{region or self._region_code}'
        if not price_lte is None and not price_gte is None:
            # lte and gte are backwards
            jdict['rules']['wlas.screener.rule.price'] = 'gte=' + str(price_lte) + '&lte=' + str(price_gte)

        if not vol_lte is None and not vol_gte is None:
            # lte and gte are backwards
            jdict['rules']['wlas.screener.rule.volume'] = 'gte=' + str(vol_lte) + '&lte=' + str(vol_gte)

        if not pct_chg_lte is None and not pct_chg_gte is None:
            # lte and gte are backwards
            jdict['rules']['wlas.screener.rule.changeRatio'] = 'gte=' + str(pct_chg_lte) + '&lte=' + str(pct_chg_gte)

        if sort is None:
            jdict['sort']['rule'] = 'wlas.screener.rule.price'
        if sort_dir is None:
            jdict['sort']['desc'] = 'true'

        response = requests.post(self._urls.screener(), json=jdict, headers=self.build_req_headers(),
                                 timeout=self.timeout, allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        return result

    def get_analysis(self, stock=None):
        '''
        get analysis info and returns a dict of analysis ratings
        '''
        headers = self.build_req_headers()
        return requests.get(self._urls.analysis(self.get_ticker(stock)), headers=headers, timeout=self.timeout).json()

    def get_capital_flow(self, stock=None, tId=None, show_hist=True):
        '''
        get capital flow
        :param stock:
        :param tId:
        :param show_hist:
        :return: list of capital flow
        '''
        headers = self.build_req_headers()
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')
        return requests.get(self._urls.analysis_capital_flow(tId, show_hist), headers=headers, timeout=self.timeout).json()

    def get_etf_holding(self, stock=None, tId=None, has_num=0, count=50):
        '''
        get ETF holdings by stock
        :param stock:
        :param tId:
        :param has_num: zero-based offset, rounded down to the containing page
        :param count:
        :return: list of ETF holdings
        '''
        headers = self.build_req_headers()
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')
        if count <= 0 or has_num < 0:
            raise ValueError('ETF page size must be positive and offset nonnegative')
        return requests.get(self._urls.analysis_etf_holding(tId, has_num, count), headers=headers, timeout=self.timeout).json()

    def get_institutional_holding(self, stock=None, tId=None):
        '''
        get institutional holdings
        :param stock:
        :param tId:
        :return: list of institutional holdings
        '''
        headers = self.build_req_headers()
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')
        return requests.get(self._urls.analysis_institutional_holding(tId), headers=headers, timeout=self.timeout).json()

    def get_short_interest(self, stock=None, tId=None):
        '''
        get short interest
        :param stock:
        :param tId:
        :return: list of short interest
        '''
        headers = self.build_req_headers()
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')
        return requests.get(self._urls.analysis_shortinterest(tId), headers=headers, timeout=self.timeout).json()

    def get_financials(self, stock=None):
        '''
        get financials info and returns a dict of financial info
        '''
        headers = self.build_req_headers()
        data = {'tickerIds': [self.get_ticker(stock)], 'type': 102, 'fiscalPeriods': '1,2,3,4'}
        return requests.post(self._urls.fundamentals(), json=data, headers=headers, timeout=self.timeout).json()

    def get_statement(self, ticker_id, statement, period_type=101, fiscal_period=0, limit=11):
        if statement not in ('balancesheet', 'cashflow', 'incomestatement'):
            raise ValueError('Unknown financial statement')
        return self._market_get('information/financial/' + statement, tickerId=ticker_id,
                                type=period_type, fiscalPeriod=fiscal_period, limit=limit)

    def _market_get(self, route, **params):
        # Only library-defined paths are passed here.
        response = requests.get(self._urls.base_fintech_gw_url + '/' + route,
                                params=params, headers=self.build_req_headers(),
                                timeout=self.timeout, allow_redirects=False)
        response.raise_for_status()
        return response.json()

    def get_inside_quote(self, ticker_id):
        return self._market_get('stock/tickerRealTime/insidequote', tickerId=ticker_id)

    def get_option_quotes_batch(self, derivative_ids):
        if not isinstance(derivative_ids, (tuple, list)) or not derivative_ids:
            raise ValueError('Provide a nonempty list of derivative IDs')
        return self._market_get('quote/option/quotes/queryBatch',
                                derivativeIds=','.join(map(str, derivative_ids)))

    def get_exchange_times(self, exchange_id, current_date):
        return self._market_get('market/calendar/times', exchangeId=exchange_id,
                                currentDate=current_date)

    def get_exchange_time_difference(self, exchange_id):
        return self._market_get('market/calendar/exTradeTimeDiff', exchangeId=exchange_id)

    def get_futures_brief(self, ticker_id):
        return self._market_get('quote/futures/brief', tickerId=ticker_id)

    def get_ticker_alerts(self, ticker_id):
        return self._market_get('quote/warning/getByTickerId', tickerId=ticker_id,
                                volumeAndDealsFlg=1)

    def get_overnight_rankings(self, page=1, size=20):
        return self._market_get('wlas/ranking/overnight', regionId=6, brokerId=8,
                                order='overnightVolume', direction=-1,
                                pageIndex=page, pageSize=size)

    def get_screener_config(self, options=False):
        route = 'wlas/option/screener/conf' if options else 'wlas/screener/conf'
        return self._market_get(route, version=0)

    def get_option_overview(self, ticker_id, date):
        return self._market_get('wlas/option/statistics/overview', tickerId=ticker_id,
                                date=date, supportBroker=8)

    def get_news_feed(self, trending=False, current_id=0, size=10):
        kind = 'webTrendingNews' if trending else 'flashNews'
        response = requests.get(self._urls.base_community_url + '/information/news/' + kind,
                                params={'pageSize': size, 'currentNewsId': current_id},
                                headers=self.build_req_headers(), timeout=self.timeout,
                                allow_redirects=False)
        response.raise_for_status()
        return response.json()

    def get_news(self, stock=None, tId=None, Id=0, items=20):
        '''
        get news and returns a list of articles
        params:
            Id: 0 is latest news article
            items: number of articles to return
        '''
        headers = self.build_req_headers()
        if not tId is None:
            pass
        elif not stock is None:
            tId = self.get_ticker(stock)
        else:
            raise ValueError('Must provide a stock symbol or a stock id')
        return requests.get(self._urls.news(tId, Id, items), headers=headers, timeout=self.timeout).json()

    def _chart(self, url, **params):
        response = requests.get(url, params=params, headers=self.build_req_headers(),
                                timeout=self.timeout, allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        columns = ['open', 'high', 'low', 'close', 'volume', 'vwap']
        if not result:
            frame = DataFrame(columns=columns)
            frame.index.name = 'timestamp'
            return frame
        instrument = result[0]
        zone = timezone(instrument['timeZone'])
        rows = []
        for record in instrument['data']:
            fields = record.split(',')
            timestamp = datetime.fromtimestamp(int(fields[0]), zone)
            values = [float(fields[i]) if fields[i] != 'null' else 0.0 for i in (1, 3, 4, 2, 6, 7)]
            rows.append([timestamp] + values)
        return DataFrame(rows, columns=['timestamp'] + columns).set_index('timestamp').sort_index()

    def get_bars(self, stock=None, tId=None, interval='m1', count=1, extendTrading=0,
                 timeStamp=None, overnight=False):
        """Stock history. timeStamp is in epoch seconds and the index uses exchange time."""
        ticker = tId or self.get_ticker(stock)
        return self._chart(self._urls.bars(ticker, interval, count, timeStamp), direction=-1,
                           restorationType=1, extendTrading=1 if extendTrading else None,
                           overnight=1 if overnight else None)

    def get_bars_crypto(self, stock=None, tId=None, interval='m1', count=1, extendTrading=0, timeStamp=None):
        ticker = tId or self.get_ticker(stock)
        return self._chart(self._urls.bars_crypto(ticker), type=interval, count=count, direction=-1,
                           extendTrading=1 if extendTrading else None, timestamp=timeStamp)

    def get_futures_bars(self, tId, interval='m1', count=1, timeStamp=None):
        """Use a dated futures contract ticker ID."""
        return self._chart(self._urls.base_fintech_gw_url + '/futures/charts/query',
                           tickerIds=tId, type=interval, count=count, direction=-1, timestamp=timeStamp)

    def get_options_bars(self, derivativeId=None, interval='1m', count=1, direction=-1, timeStamp=None):
        if derivativeId is None:
            raise ValueError('Must provide a derivative ID')
        return self._chart(self._urls.options_bars(derivativeId), type=interval, count=count,
                           direction=direction, timestamp=timeStamp)

    def get_chart_data(self, stock=None, tId=None, ma=5, timestamp=None):
        bars = self.get_bars(stock=stock, tId=tId, interval='d1', count=1200, timeStamp=timestamp)
        return bars['close'].rolling(ma).mean().dropna()

    def get_calendar(self, stock=None, tId=None, *, current_date=None):
        """Regular hours for an exchange-local date, including early closes."""
        quote = self.get_quote(stock=stock, tId=tId)
        day = current_date or datetime.now(timezone(quote.get('timeZone') or 'America/New_York')).date().isoformat()
        calendar = self.get_exchange_times(quote['exchangeId'], day)
        zone = timezone(calendar['exchangeTimeZone'])
        if current_date is None:
            day = datetime.now(zone).date().isoformat()
        sessions = [period for period in calendar['exchangeTimes']
                    if period['exchangeLocal'] == day and period['status'] == 'T']
        if not sessions:
            return {'market open': None, 'market close': None, 'trading day': False}

        def local(value):
            return zone.localize(datetime.fromisoformat(day + 'T' + value))

        return {'market open': min(local(period['start']) for period in sessions),
                'market close': max(local(period['end']) for period in sessions),
                'trading day': True}

    def get_dividends(self):
        ''' Return account's incoming dividend info '''
        headers = self.build_req_headers()
        response = requests.get(self._urls.dividends(self._account_id), headers=headers, timeout=self.timeout)
        return response.json()

    def get_five_min_ranking(self, extendTrading=0):
        """Return gainers for the five-minute or extended-hours ranking."""
        rank = '5min'
        if extendTrading:
            rank = 'preMarket' if datetime.now(timezone('America/New_York')).hour < 12 else 'afterMarket'
        return self.active_gainer_loser('gainer', rank)['data']

    def get_watchlists(self, as_list_symbols=False) :
        """
        get user watchlists
        """
        headers = self.build_req_headers()
        params = {'version': 0}
        response = requests.get(self._urls.portfolio_lists(), params=params, headers=headers, timeout=self.timeout)

        if not as_list_symbols :
            return response.json()['portfolioList']
        else:
            list_ticker = response.json()['portfolioList'][0].get('tickerList')
            return list(map(lambda x: x.get('symbol'), list_ticker))

    def get_account_type(self, username='') :
        try:
            validate_email(username, check_deliverability=False)
            account_type = 2 # email
        except EmailNotValidError as _e:
            account_type = 1 # phone

        return account_type

    def is_logged_in(self):
        '''
        Check if login session is active
        '''
        try:
            self.get_account_id()
        except KeyError:
            return False
        else:
            return True

    def get_press_releases(self, stock=None, tId=None, typeIds=None, num=50, *, page=1):
        query = dict(tickerId=tId or self.get_ticker(stock), options=2, pageIndex=page, pageSize=num)
        if typeIds is not None:
            query['typeIds'] = typeIds
        response = requests.post(self._urls.press_releases(), json={'secu_announcement_paging': query},
                                 headers=self.build_req_headers(), timeout=self.timeout, allow_redirects=False)
        response.raise_for_status()
        return response.json()['secu_announcement_paging']

    def get_calendar_events(self, event, start_date=None, page=1, num=50):
        '''
        gets calendar events
        event: 'earnings' / 'dividend' / 'splits'
        start_date: in `YYYY-MM-DD` format, today if None
        '''
        if start_date is None:
            start_date = datetime.today().strftime('%Y-%m-%d')
        headers = self.build_req_headers()
        response = requests.get(self._urls.calendar_events(event, self._region_code, start_date, page, num), headers=headers, timeout=self.timeout)
        result = response.json()

        return result

    def search_topics(self, keyword):
        response = requests.get(self._urls.base_community_url + '/social/feed/search/topic',
                                params={'keyword': keyword}, headers=self.build_req_headers(),
                                timeout=self.timeout, allow_redirects=False)
        response.raise_for_status()
        return response.json()

    def get_social_posts(self, topic, num=100, last_id=None):
        headers = self.build_req_headers()

        response = requests.get(self._urls.social_posts(topic, num, last_id), headers=headers, timeout=self.timeout)
        result = response.json()
        return result


    def get_social_home(self, topic, num=100):
        headers = self.build_req_headers()

        response = requests.get(self._urls.social_home(topic, num), headers=headers, timeout=self.timeout)
        result = response.json()
        return result

class paper_webull(PaperTrading, webull):
    """Paper-only order methods with shared market-data and session support."""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Interface with Webull. Paper trading is not the default.')
    parser.add_argument('-p', '--use-paper', help='Use paper account instead.', action='store_true')
    args = parser.parse_args()

    if args.use_paper:
        wb = paper_webull()
    else:
        wb = webull()
