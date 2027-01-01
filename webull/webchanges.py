"""Non-trading changes, separate from the read catalogs. Never retry a mutation."""
import json
import time
import uuid

import requests


WATCHLIST = {
    'create': 'personal/portfolio/create',
    'update': 'personal/portfolio/update',
    'delete': 'personal/portfolio/delete',
    'add': 'personal/portfolio/addTicker',
    'add_batch': 'personal/portfolio/v2/addPortfolioBatchTicker',
    'remove': 'personal/portfolio/deleteTicker',
    'move': 'personal/portfolio/moveTicker',
    'reorder': 'personal/portfolio/batchSetPortfolioOrder',
    'reorder_ticker': 'personal/portfolio/updateTickerSort',
}

SCREENERS = {
    'create_stock': 'wlas/screener/ng/strategy/add',
    'update_stock': 'wlas/screener/ng/strategy/update',
    'delete_stock': 'wlas/screener/ng/strategy/delete',
    'save_option': 'wlas/option/screener/save',
    'delete_option': 'wlas/option/screener/delete',
    'save_bond': 'wlas/bonds-screener/strategy/save',
    'delete_bond': 'wlas/bonds-screener/strategy/delete',
}

COMMUNITY_CHANGES = {
    'follow': 'social/feed/related',
    'create_post': 'social/feed/post/create',
    'share_post': 'social/feed/post/relay',
    'comment': 'social/feed/comment/create',
    'reply': 'social/feed/reply/create',
    'reaction': 'social/feed/thumb',
    'create_topic': 'social/feed/topic/create',
    'group_membership': 'social/feed/group/user/joinGroup',
    'save_poll': 'social/feed/vote/addOrUpdate',
    'vote': 'social/feed/vote/do',
    'save_target': 'social/feed/target/save',
    'delete_target': 'social/feed/target/delete',
}

CUSTOMIZATION = {
    'save_indicator': 'app/indicator/addUpdateIndicator',
    'favorite_indicator': 'app/indicator/favoriteOrCancelIndicator',
    'delete_indicator': 'app/indicator/deleteIndicator',
    'save_strategy': 'app/strategy/addUpdateStrategy',
    'delete_strategies': 'app/strategy/batchDeleteStrategy',
    'save_cloud': 'app/cloud/save',
    'save_memo': 'user/v1/memos/saveOrUpdate',
    'save_settings': 'user/v1/settings/saveOrUpdate',
    'remove_drawing': 'draw/quote/charts/removeDraw',
    'save_drawing': 'draw/quote/charts/saveDraw',
    'purchase_reminder': 'purchase/saveUserReminder',
}


class WebChanges:
    def change_watchlist(self, action, payload):
        return self._change(WATCHLIST, action, payload)

    def change_screener(self, action, payload):
        return self._change(SCREENERS, action, payload)

    def change_community(self, action, payload):
        return self._change(COMMUNITY_CHANGES, action, payload)

    def change_customization(self, action, payload):
        return self._change(CUSTOMIZATION, action, payload)

    def _change(self, catalog, action, payload):
        if not any(catalog is c for c in (WATCHLIST, SCREENERS, COMMUNITY_CHANGES, CUSTOMIZATION)):
            raise ValueError('Unknown change catalog')
        if action not in catalog or not self._access_token or not payload:
            raise ValueError('Expected a known action, authenticated session and nonempty payload')
        path = catalog[action]
        now = time.time_ns() // 1000000
        if action == 'reorder':
            if not isinstance(payload, list):
                raise ValueError('Supply a list of watchlists')
            data = [dict(portfolioId=item['portfolioId'], sortOrder=item['sortOrder'],
                         operationTime=now) for item in payload]
        else:
            data = dict(payload)
        if catalog is WATCHLIST and action in ('create', 'update', 'move', 'add'):
            data['operationTime'] = now
            if action != 'update':
                field = {'create': 'portfolioId', 'move': 'targetId', 'add': 'id'}[action]
                data.setdefault(field, uuid.uuid4().hex)
        if action == 'save_cloud':
            data = [{'key': key, 'value': json.dumps(value, separators=(',', ':'))}
                    for key, value in data.items()]
        if action == 'follow':
            data['type'] = 'user'
        if action == 'save_target':
            data['shortTitle'] = 'default'
        if action == 'save_bond':
            data['configVersion'] = 'v1'
        if action == 'save_settings':
            data['operateTime'] = now
        base = self._urls.base_fintech_gw_url
        if catalog is COMMUNITY_CHANGES:
            base = self._urls.base_community_url
        elif path.startswith('user/'):
            base = self._urls.base_userfintech_url
        elif path.startswith('app/'):
            base = 'https://naapp.webullfintech.com/api'
        method = 'GET' if action == 'delete_indicator' else 'POST'
        fields = {'params': data} if method == 'GET' else {'json': data}
        if action == 'save_drawing':
            fields['params'] = {'tickerId': data['tickerId']}
        try:
            response = requests.request(method, base + '/' + path, **fields,
                                        headers=self.build_req_headers(include_time=True),
                                        timeout=self.timeout, allow_redirects=False)
            if not 200 <= response.status_code < 300:
                raise RuntimeError(f'{action} returned HTTP {response.status_code}')
            result = response.json() if response.content else None
        except (ValueError, requests.RequestException):
            raise RuntimeError(f'Unknown outcome for {action}. Verify before retrying.') from None
        if isinstance(result, dict) and result.get('success') is False:
            raise RuntimeError(f'{action} was rejected')
        return result
