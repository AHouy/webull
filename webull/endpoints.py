from urllib.parse import urlencode

from .session import user_domain


class urls :
    def __init__(self) :
        self.base_community_url = 'https://nacomm.webullfintech.com/api'
        self.base_info_url = 'https://infoapi.webull.com/api'
        self.base_options_url = 'https://quoteapi.webullbroker.com/api'
        self.base_options_gw_url = 'https://quotes-gw.webullbroker.com/api'
        self.base_paper_url = 'https://act.webullfintech.com/webull-paper-center/api/paper'
        self.base_quote_url = 'https://quoteapi.webullbroker.com/api'
        self.base_securities_url = 'https://securitiesapi.webullbroker.com/api'
        self.base_trade_url = 'https://tradeapi.webullbroker.com/api/trade'
        self.base_user_url = 'https://userapi.webull.com/api'
        self.base_userbroker_url = 'https://userapi.webullbroker.com/api'
        self.base_ustrade_url = 'https://ustrade.webullfinance.com/api'
        self.base_fintech_gw_url = 'https://quotes-gw.webullfintech.com/api'
        self.base_userfintech_url = 'https://u1suser.webullfintech.com/api'
        self.base_new_trade_url = 'https://trade.webullfintech.com/api'
        self.base_ustradebroker_url = 'https://ustrade.webullbroker.com/api'
        self.base_securitiesfintech_url = 'https://securitiesapi.webullfintech.com/api'

    def set_user_domain(self, domain):
        self.base_userfintech_url = f'https://{user_domain(domain)}.webullfintech.com/api'

    def account(self, account_id):
        return f'{self.base_trade_url}/v3/home/{account_id}'

    def account_id(self):
        return f'{self.base_trade_url}/account/getSecAccountList/v5'

    def active_gainers_losers(self, direction, region_code, rank_type, num):
        if direction == 'active':
            return f'{self.base_fintech_gw_url}/wlas/ranking/topActive'
        if direction not in ('gainer', 'loser'):
            raise ValueError('Expected gainer, loser or active')
        route = 'rise' if direction == 'gainer' else 'fall'
        params = dict(regionId=region_code, rankType=rank_type, pageIndex=1, pageSize=num)
        return f'{self.base_fintech_gw_url}/wlas/ranking/v9/{route}?{urlencode(params)}'

    def add_alert(self):
        return f'{self.base_fintech_gw_url}/quote/warning/manage/overlap'

    def analysis(self, stock):
        return f'{self.base_fintech_gw_url}/information/securities/analysis?tickerId={stock}'

    def analysis_shortinterest(self, stock):
        return f'{self.base_fintech_gw_url}/information/brief/shortInterest?tickerId={stock}'

    def analysis_institutional_holding(self, stock):
        return f'{self.base_fintech_gw_url}/information/stock/getInstitutionalHolding?tickerId={stock}'

    def analysis_etf_holding(self, stock, has_num, page_size):
        return f'{self.base_fintech_gw_url}/information/company/queryEtfList?tickerId={stock}&pageIndex={1 + has_num // page_size}&pageSize={page_size}'

    def analysis_capital_flow(self, stock, show_hist):
        return f'{self.base_fintech_gw_url}/stock/capitalflow/ticker?tickerId={stock}&showHis={str(show_hist).lower()}'

    def bars(self, stock, interval='d1', count=1200, timestamp=None):
        params = dict(tickerId=stock, type=interval, count=count)
        if timestamp is not None:
            params['timestamp'] = timestamp
        return f'{self.base_fintech_gw_url}/quote/charts/query-mini?{urlencode(params)}'

    def bars_crypto(self, stock):
        return f'{self.base_fintech_gw_url}/crypto/charts/query?tickerIds={stock}'

    def dividends(self, account_id):
        return f'{self.base_ustrade_url}/trading/v1/webull/divIntrest/dividends?secAccountId={account_id}&direct=in'

    def fundamentals(self, stock=None):
        return f'{self.base_fintech_gw_url}/information/financial/base-face'

    def is_tradable(self, stock):
        return f'{self.base_new_trade_url}/trading/v1/global/ticker/permission?tickerId={stock}'

    def list_alerts(self):
        return f'{self.base_fintech_gw_url}/quote/warning/list'

    def login(self):
        return f'{self.base_userfintech_url}/user/v1/login/account/v2'

    def get_mfa(self):
        return f'{self.base_userfintech_url}/user/v1/verificationCode/send/withCredentials'

    def check_mfa(self):
        return f'{self.base_userfintech_url}/user/v1/verificationCode/checkCode'

    def get_security(self):
        return f'{self.base_userfintech_url}/user/v1/risk/getSecurityQuestion/v2'

    def next_security(self):
        return f'{self.base_userfintech_url}/user/v1/risk/nextSecurityQuestion/v2'

    def check_security(self):
        return f'{self.base_userfintech_url}/user/v1/risk/checkAnswer'

    def logout(self):
        return f'{self.base_userfintech_url}/user/v1/logout'

    def news(self, stock, Id, items):
        return f'{self.base_community_url}/information/news/tickerNewses/v9?tickerId={stock}&currentNewsId={Id}&pageSize={items}'

    def option_quotes(self):
        return f'{self.base_fintech_gw_url}/quote/option/quotes/detail'

    def options_exp_dat_new(self):
        return f'{self.base_fintech_gw_url}/quote/option/strategy/list'

    def options_bars(self, derivativeId):
        return f'{self.base_fintech_gw_url}/quote/option/chart/kdata?derivativeId={derivativeId}'

    def place_orders(self, account_id):
        return f'{self.base_ustrade_url}/trade/order/{account_id}/placeStockOrder'

    def quotes(self, stock):
        return self.stock_detail(stock)

    def refresh_login(self, refresh_token):
        query = urlencode({'refreshToken': refresh_token})
        return f'{self.base_userfintech_url}/user/v1/login/refreshToken?{query}'

    def remove_alert(self):
        return f'{self.base_fintech_gw_url}/quote/warning/manage/overlap'

    def stock_detail(self, stock) :
        return f'{self.base_fintech_gw_url}/stock/tickerRealTime/getQuote?tickerId={stock}&includeSecu=1&includeQuote=1&more=1'

    def stock_id(self, stock, region_code):
        params = dict(keyword=stock, pageIndex=1, pageSize=20, regionId=region_code)
        return f'{self.base_fintech_gw_url}/search/pc/tickers?{urlencode(params)}'

    def trade_token(self):
        return f'{self.base_userfintech_url}/user/v1/security/login'

    def user(self):
        return f'{self.base_userfintech_url}/user/v1/userInfo/queryUserInfo/v2'

    def screener(self):
        return f'{self.base_fintech_gw_url}/wlas/screener/ng/query'

    def social_posts(self, topic, num=100, last_id=None):
        params = dict(uuid=topic, size=num)
        if last_id is not None:
            params['lastId'] = last_id
        return f'{self.base_community_url}/social/feed/topic/posts?{urlencode(params)}'

    def social_home(self, topic, num=100):
        return f'{self.base_community_url}/social/feed/topic/home?{urlencode(dict(uuid=topic))}'

    def portfolio_lists(self):
        return f'{self.base_fintech_gw_url}/personal/portfolio/v2/check'

    def press_releases(self):
        return f'{self.base_fintech_gw_url}/information/securities/pack'

    def calendar_events(self, event, region_code, start_date, page=1, num=50):
        return f'{self.base_fintech_gw_url}/bgw/explore/calendar/{event}?regionId={region_code}&pageIndex={page}&pageSize={num}&startDate={start_date}'
