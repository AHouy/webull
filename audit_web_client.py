"""Inventory published JS route literals against mocked client requests. No live calls."""
import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from webull.brokerage import READS, PNL
from webull.webreads import COMMUNITY, MARKET, SERVICES
from webull.webchanges import WATCHLIST, CUSTOMIZATION, SCREENERS, COMMUNITY_CHANGES


def inventory(folder):
    routes = defaultdict(set)
    for script in sorted(folder.glob('*.js')):
        source = script.read_text(encoding='utf8')
        for path in re.findall(r"""["'`]/?(?:api/|(?=paper/))([a-zA-Z0-9_./-]+)""", source):
            routes[path].add(script.name.split('.')[0])
    if not routes:
        raise ValueError('No public Webull routes found in the supplied JS folder')
    return routes


def mock_paths():
    import pytest
    import contextlib
    from unittest.mock import patch

    seen = set()

    class Capture:
        def pytest_sessionstart(self, session):
            from requests_mock.adapter import Adapter
            original = Adapter.send

            def capture(adapter, request, **kwargs):
                response = original(adapter, request, **kwargs)
                path = urlsplit(request.url).path
                if '/api/' in path:
                    seen.add(path.split('/api/', 1)[1])
                return response

            self.capture = patch.object(Adapter, 'send', capture)
            self.capture.start()

        def pytest_sessionfinish(self, session):
            self.capture.stop()

    with contextlib.redirect_stdout(sys.stderr):
        if pytest.main(['-q', '-p', 'no:cacheprovider', 'webull/tests'], plugins=[Capture()]):
            raise SystemExit('Fix failing tests before generating the inventory')
    return seen


def catalog():
    names = {}
    for method, resources in (
        ('get_market_data', MARKET), ('get_community_data', COMMUNITY),
        ('get_service_data', SERVICES), ('get_brokerage_data', READS),
        ('get_brokerage_pnl', PNL), ('change_watchlist', WATCHLIST),
        ('change_customization', CUSTOMIZATION), ('change_screener', SCREENERS),
        ('change_community', COMMUNITY_CHANGES),
    ):
        prefix = 'trading/v1/webull/' if method.startswith('get_brokerage') else ''
        if method == 'get_brokerage_pnl':
            prefix += 'profitloss/'
        for key, route in resources.items():
            names[prefix + route] = method + ':' + key
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    args = parser.parse_args()
    routes = inventory(args.snapshot)
    names = catalog()
    seen = mock_paths()
    out = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    out.writerow(['path', 'bundles', 'catalog entry', 'offline check'])
    for path, bundles in sorted(routes.items()):
        state = 'prefix' if path.endswith('/') else 'mocked' if path in seen else 'review'
        out.writerow([path, ','.join(sorted(bundles)), names.get(path, ''), state])
    for path in sorted(names.keys() - routes.keys()):
        print('Missing from snapshot:', path, file=sys.stderr)


if __name__ == '__main__':
    main()
