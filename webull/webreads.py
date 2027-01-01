"""Fixed read routes. Parameter names follow the browser's request fields."""
import requests


class ReadError(RuntimeError):
    """Service errors without request URLs or response bodies."""


MARKET = {
    'holders': 'information/brief/holdersDetail',
    'ticker_dividends': 'information/stock/getTickerDividendes',
    'bond_events': 'information/bonds/batch-remind',
    'stock_search': 'search/stock',
    'ranking_list': 'wlas/ranking/wtb-list',
    'ratings': 'analytics/rating/indicators',
    'data_level': 'purchase/exchange/datalevel',
    'purchase_reminders': 'purchase/queryUserReminder',
    'subscriptions': 'purchase/queryUserSubscrible',
    'portfolio_events': 'position/portfolio-events',
    'drawings': 'draw/quote/charts/queryDraw',
    'leveraged_screen': 'wlas/screener/ng/query/derivative/webullLeverage',
    'regions': 'market/region/all',
    'region': 'market/region/id',
    'currencies': 'market/currency/all',
    'exchange_rates': 'market/foreign/all',
    'regional_flow': 'stock/capitalflow/region',
    'deals': 'stock/capitalflow/deals',
    'volume': 'stock/capitalflow/stat',
    'company': 'market/brief/queryCompanyBrief',
    'executives': 'information/company/queryKeyExecutivesList',
    'insiders': 'information/company/queryInsiderList',
    'ipo': 'information/ipo/queryIpo',
    'eps': 'information/securities/eps',
    'forecast': 'information/financial/forecast',
    'reminders': 'information/remind/list',
    'price': 'quotes/ticker/getPrice',
    'cost_distribution': 'quotes/chip/query',
    'broker_list': 'quote/broker/list',
    'option_deals': 'statistic/option/queryDeals',
    'option_volume': 'statistic/option/queryVolumeAnalysis',
    'call_put_ratio': 'statistic/option/queryCallPutRatio',
    'iv_dates': 'wlas/option/statistics/volatility-iv-date',
    'option_rank': 'wlas/option/rank/list',
    'option_depth_available': 'quote/option/query/hasDepth',
    'option_depth': 'quote/option/query/depth',
    'futures_quote': 'futures/realtime/query',
    'futures_depth': 'futures/realtime/depth',
    'futures_deals': 'quote/futures/deals',
    'futures_contracts': 'bgw/market/futures-main-contracts',
    'futures_rank': 'wlas/ranking/futures',
    'futures_latest': 'futures/charts/latest',
    'futures_micro': 'futures/charts/multi-mirco',
    'stock_latest': 'quote/charts/kdata/latest',
    'crypto_latest': 'crypto/charts/kdata/latest',
    'seconds': 'quote/charts/seconds',
    'seconds_mini': 'quote/charts/seconds-mini',
    'minutes': 'quote/charts/queryMinutesMin',
    'forex': 'bgw/market/load-forex',
    'market_index': 'bgw/market/index',
    'market_tabs': 'bgw/market/pcIndex',
    'stock_home': 'bgw/market/stock-home',
    'batch_quotes': 'bgw/quotes/portfolio/batchStockAndOptions',
    'realtime': 'bgw/quote/realtime',
    'micro_trend': 'bgw/quote/microTrend',
    'ipos': 'bgw/ipo/listIpo',
    'regional_ipos': 'bgw/market/ipolist',
    'ipo_pricing': 'wlas/ipo/pricingList',
    'calendar_counts': 'market/calendar/count',
    'calendar_report': 'market/calendar/daily-report',
    'economic_calendar': 'market/calendar/economic',
    'earnings_calendar': 'market/calendar/earnings',
    'dividend_calendar': 'market/calendar/dividend',
    'split_calendar': 'market/calendar/split',
    'industries': 'wlas/industry/IndustryList',
    'industry': 'wlas/industry/queryDetail',
    'range_rules': 'wlas/config/range',
    'etf_finder': 'wlas/etfinder/finder',
    'etf_categories': 'wlas/etfinder/pcFinder',
    'screen_count': 'wlas/screener/ng/count',
    'screen_distribution': 'wlas/screener/ng/intervalDistrQuery',
    'saved_screens': 'wlas/screener/ng/strategy/list',
    'derivative_config': 'wlas/screener/ng/conf/derivative',
    'option_screen': 'wlas/option/screener/query',
    'option_screen_count': 'wlas/option/screener/count',
    'option_distribution': 'wlas/option/screener/distribution',
    'saved_option_screens': 'wlas/option/screener/list',
    'bond_config': 'wlas/bonds-screener/conf',
    'bond_screen': 'wlas/bonds-screener/query',
    'bond_screen_count': 'wlas/bonds-screener/v1/match-count',
    'bond_histogram': 'wlas/bonds-screener/v1/histogram',
    'saved_bond_screens': 'wlas/bonds-screener/strategy/list',
    'bond_indexes': 'wlas/bonds/indexes',
    'bonds': 'wlas/bonds/list',
    'corporate_bonds': 'wlas/bonds/corp-rank-list',
    'bond_quote': 'bonds/realtime/query',
    'bond_trend': 'bonds/charts/trend',
    'bond_yields': 'bonds/multiple/yield',
    'fund_history': 'fund/history',
    'fund_trend': 'fund/history/trend',
    'fund_profile': 'fund/brief/archives',
    'fund_managers': 'fund/brief/manager',
    'fund_files': 'fund/brief/fileList',
    'fund_performance': 'fund/performanceList',
    'fund_dividends': 'fund/mutf-dividend',
    'fund_assets': 'fund/assetsMore',
    'etf_assets': 'information/fund/assetsMore',
    'etf_bonus': 'information/fund/bonus',
    'etf_profile': 'information/fund/queryBriefMore',
    'etf_performance': 'information/fund/performanceList',
    'warrant_issuers': 'warrant/wlas/issuers',
    'warrant_list': 'warrant/wlas/list',
    'warrant_flow': 'warrant/wlas/capitalflow/ticker',
    'warrant_volume': 'warrant/wlas/capitalflow/stat',
    'warrant_deals': 'warrant/quotes/deals',
    'warrant_quote': 'warrant/quotes/getWarrantRealTime',
    'warrant_chart': 'warrant/charts/query',
    'highs_lows': 'wlas/ranking/52weeks',
    'changes': 'wlas/ranking/v9/changes',
    'common_rank': 'wlas/ranking/common',
    'dividend_rank': 'wlas/ranking/dividend',
    'earnings_rank': 'wlas/ranking/earnings',
    'technical_rank': 'wlas/ranking/rsi-macd',
    'followers_rank': 'wlas/ranking/watchlist-followers',
    'analyst_rank': 'wlas/ranking/tc-rank',
    'analyst_summaries': 'wlas/ranking/tc-summaries',
    'watchlist_changes': 'wlas/portfolio/changes',
    'watchlist_overnight': 'wlas/portfolio/overnight-trade',
}

COMMUNITY = {
    'permissions': 'social/feed/userPermission',
    'regional_news': 'information/news/regionNews',
    'daily_news': 'information/news/dailyNews',
    'portfolio_news': 'information/news/portfolioNews/v9',
    'news_alerts': 'information/news/newsRemind',
    'news_detail': 'information/news/newsInfo',
    'news_preferences': 'information/news/userAiNewsSetting',
    'replies': 'social/feed/comment/replys',
    'post_comments': 'social/feed/post/comments',
    'news_comments': 'social/feed/newsPost/comments',
    'course_comments': 'social/feed/courseware/comments',
    'live_comments': 'social/feed/live/comments',
    'note_comments': 'social/feed/note/comments',
    'following': 'social/feed/square/follow',
    'ideas': 'social/feed/square/ideasPage',
    'popular_ideas': 'social/feed/hot/siteIdeas',
    'profile': 'social/feed/user/details',
    'publications': 'social/feed/user/getUserPublishList',
    'joined_groups': 'social/feed/group/user/joined/list',
    'search_groups': 'social/feed/group/search',
    'search_users': 'social/feed/search/users',
    'group': 'social/feed/group/home',
    'group_posts': 'social/feed/group/posts',
    'group_tickers': 'social/feed/group/hot/tickers',
    'post': 'social/feed/post/home',
    'ticker_posts': 'social/feed/ticker/posts',
    'community_config': 'social/feed/config/global/inquireConfig',
    'community_auth': 'social/user/auth/checkAuthInfo',
    'targets': 'social/feed/target/pullList',
    'target_details': 'social/feed/target/queryListDetail',
}

SERVICES = {
    'app_version': 'app/version/last',
    'app_upgrade': 'app/version/upgrade',
    'app_experiments': 'app/abtest/config',
    'settings': 'user/v1/settings/get',
    'ticker_memos': 'user/v1/memos/queryAll',
    'area': 'user/v1/area',
    'pin_timeout': 'user/v1/security/pwd/getExpireTime',
    'nbbo': 'user/v1/userInfo/nbboPredicate',
    'benefits': 'membership/cache/benefits/queryConfigInfo',
    'subscription_detail': 'membership/user/queryUserSubDetail',
    'feedback_list': 'operation/cs/service-center/suggestion/list',
    'feedback_detail': 'operation/cs/service-center/suggestion/detail',
    'messages': 'operation/message/list',
    'unread_counts': 'operation/message/getUnReadNumByTypesForWeb',
    'last_notice': 'operation/notice-message/last',
    'cloud_settings': 'app/cloud/gets',
    'fear_greed': 'wealth/v1/wm-strategy/query_current_fear_greed_index',
    'sentiment_history': 'wealth/v1/wm-strategy/query_history_fear_greed_index',
    'cash_rate': 'wealth/v1/cm/get_rate',
    'course': 'edu/v1/l/course/getCourseInfo',
    'courseware': 'edu/v1/l/lesson/getCoursewareDetail',
    'course_tags': 'edu/v1/tag/parent/list',
    'course_content': 'edu/v1/tag/hybrid/list',
    'lessons': 'edu/v1/tag/lesson/list',
    'learning_history': 'edu/v3/history/list',
    'app_config': 'app/config',
    'indicator_search': 'app/indicator/searchIndicator',
    'indicator_info': 'app/indicator/indicatorInfo',
    'user_indicators': 'app/indicator/userIndicatorInfo',
    'strategies': 'app/strategy/getStrategy',
    'position_tickers': 'trading/v1/global/positionTickers',
    'ticker_permission': 'trading/v1/global/ticker/permission',
    'routing_zone': 'trading/v1/global/rzone',
    'trade_tabs': 'trading/v1/global/tradetab/display',
    'trade_search': 'trading/v1/global/ticker/search',
    'futures_search': 'trading/v1/global/ticker/futures/search',
}

SERVICE_HOSTS = {
    'membership': 'https://u1suser.webullfintech.com/api',
    'operation/cs': 'https://u1scs.webullfinance.com/api',
    'operation/message': 'https://u1smsg.webullfintech.com/api',
    'operation/notice-message': 'https://u1sact.webullfinance.com/api',
    'wealth': 'https://uswm.webullfinance.com/api',
    'edu': 'https://u1sact.webullfinance.com/api',
    'app': 'https://naapp.webullfintech.com/api',
    'trading': 'https://trade.webullfintech.com/api',
}

POST = {
    'bond_events', 'ranking_list', 'indicator_info', 'user_indicators', 'cloud_settings', 'leveraged_screen',
    'insiders', 'calendar_counts', 'calendar_report', 'industries', 'industry',
    'etf_finder', 'screen_count', 'screen_distribution', 'option_screen',
    'option_screen_count', 'bond_screen', 'bond_screen_count', 'bond_histogram',
    'warrant_list', 'analyst_summaries', 'watchlist_changes', 'watchlist_overnight',
    'daily_news', 'target_details', 'learning_history', 'indicator_search', 'trade_search',
    'futures_search',
}

DEFAULTS = {
    'regional_flow': {'regionId': 6},
    'stock_search': {'regionId': 6, 'pageIndex': 0, 'pageSize': 30},
    'ticker_dividends': {'hasNum': 0, 'pageSize': 20},
    'holders': {'type': 2, 'hasNum': 0, 'pageSize': 20},
    'bond_events': {'regionId': 6},
    'bond_trend': {'period': 'y1', 'count': 20, 'direction': -1},
    'bond_yields': {'regionId': 6, 'trdType': 'treasury,igCorp,hyCorp'},
    'watchlist_overnight': {'brokerId': 8},
    'realtime': {'includeSecu': 1, 'delay': 0, 'more': 1},
    'regional_ipos': {'regionId': 2, 'type': 'upcoming', 'pageSize': 20},
    'calendar_report': {'regionId': 6, 'type': 1, 'size': 30},
    'option_distribution': {'regionId': 6},
    'drawings': {'versionId': 0},
    'screen_count': {'rules': {'wlas.screener.rule.region': 'securities.region.name.6'},
                     'attach': {'brokerId': 8, 'hkexPrivilege': False}},
    'option_screen': {'filter': {}, 'page': {'fetchSize': 20}},
    'option_screen_count': {'filter': {}},
    'bond_screen': {'filter': {}, 'supportBroker': 8, 'page': {
        'pageSize': 20, 'sort': [{'name': 'bonds.screener.rule.expDate', 'direction': 1}]}},
    'bond_screen_count': {'regionId': 6, 'supportBroker': 8},
    'highs_lows': {'regionId': 6, 'source': 1, 'rankType': 'newHigh', 'pageIndex': 1, 'pageSize': 20},
    'earnings_rank': {'regionId': 6, 'rankType': 'beyond', 'order': 'surpriseRatio',
                      'direction': -1, 'pageIndex': 1, 'pageSize': 20},
    'dividend_rank': {'regionId': 6, 'rankType': 'dividend', 'order': 'yield',
                      'direction': -1, 'pageIndex': 1, 'pageSize': 20},
    'option_rank': {'regionId': 6, 'rankType': 'volume', 'cryptoLocal': 'na_other'},
    'industries': {'regionId': 6, 'industryType': 'today', 'direction': -1,
                   'pageIndex': 1, 'pageSize': 20, 'topNum': 5},
    'indicator_search': {'pageIndex': 1, 'pageSize': 100, 'sortType': 0},
    'strategies': {'version': 0},
    'insiders': {'pageIndex': 1, 'pageSize': 20},
    'deals': {'count': 100},
    'option_volume': {'count': 200},
    'option_deals': {'count': 100},
    'call_put_ratio': {'supportBroker': 8, 'count': 200},
    'futures_contracts': {'brokerId': 8, 'regionId': 6},
    'futures_rank': {'brokerId': 8, 'regionId': 6, 'rankType': 'nano'},
    'common_rank': {'regionId': 2, 'rankType': 'hkStocks', 'pageIndex': 1, 'pageSize': 20},
    'market_index': {'regionId': 2, 'isSupportIpoCenter': 1, 'pageSize': 10},
    'market_tabs': {'regionId': 6, 'tabs': 'gainers.preMarket', 'pageSize': 10},
    'batch_quotes': {'delay': 0, 'includeSecu': 1, 'more': 1},
    'ipo_pricing': {'regionId': 2, 'pageIndex': 1, 'pageSize': 50},
    'range_rules': {'regionId': 6},
    'derivative_config': {'derivative': 'webullLeverage'},
    'saved_screens': {'pageSize': 9999},
    'saved_option_screens': {'pageSize': 9999},
    'bond_config': {'version': 0},
    'saved_bond_screens': {'pageSize': 9999, 'supportBroker': 8},
    'bond_indexes': {'regionId': 6},
    'bond_quote': {'more': 1},
    'fund_files': {'pageIndex': 1, 'pageSize': 20},
    'regional_news': {'regionId': 6, 'pageSize': 10, 'currentNewsId': 0},
    'portfolio_news': {'pageSize': 10, 'currentNewsId': 0},
    'ticker_posts': {'size': 20},
    'learning_history': {'bizType': 2, 'pageSize': 20},
    'course_tags': {'pageIndex': 1, 'pageSize': 20},
    'lessons': {'pageIndex': 1, 'pageSize': 20},
    'trade_tabs': {'supportOmniIra': 'true'},
}


class WebReads:
    def get_market_data(self, resource, **params):
        return self._web_read(MARKET, resource, params)

    def get_community_data(self, resource, **params):
        return self._web_read(COMMUNITY, resource, params)

    def get_service_data(self, resource, **params):
        return self._web_read(SERVICES, resource, params)

    def _web_read(self, catalog, resource, params):
        if resource not in catalog:
            raise ValueError('Unknown read resource')
        path = catalog[resource]
        if catalog is MARKET:
            base = self._urls.base_fintech_gw_url
        elif catalog is COMMUNITY:
            base = self._urls.base_community_url
        elif catalog is SERVICES:
            group = path.split('/')[0]
            if group == 'operation':
                group = '/'.join(path.split('/')[:2])
            base = self._urls.base_userfintech_url if group == 'user' else SERVICE_HOSTS[group]
        else:
            raise ValueError('Unknown read catalog')
        data = {**DEFAULTS.get(resource, {}), **params}
        if resource == 'cloud_settings':
            entries = data.get('entries')
            if set(data) != {'entries'} or not isinstance(entries, list) or not entries:
                raise ValueError('Provide a nonempty list of settings entries')
            data = entries
        post = resource in POST
        try:
            response = requests.request(
                'POST' if post else 'GET', base + '/' + path,
                headers=self.build_req_headers(include_time=True), timeout=self.timeout,
                allow_redirects=False, **({'json': data} if post else {'params': data}))
            if not 200 <= response.status_code < 300:
                raise ReadError(f'{resource} returned HTTP {response.status_code}')
            if response.status_code == 204 or (resource == 'last_notice' and not response.content):
                return None
            result = response.json()
        except (requests.RequestException, ValueError):
            raise ReadError(f'Invalid response or connection failure for {resource}') from None
        if isinstance(result, dict) and (result.get('success') is False or
                                        ('code' in result and ('msg' in result or 'message' in result)
                                         and str(result['code']) not in ('0', '200'))):
            raise ReadError(f'{resource} rejected the request')
        return result
