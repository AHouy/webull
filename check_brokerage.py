"""Interactive, single-session brokerage check. Output contains statuses only."""
import sys
from webull import webull, BrokerageError


def main(path):
    client = webull.from_session(path)
    if not client.get_account_id():
        print('Account discovery failed')
        return 1
    print('Account selected', flush=True)
    if not client.get_trade_token():
        print('Verification canceled or unsuccessful. No retry.')
        return 1
    print('Verified', flush=True)
    failed = False
    for name, read in [('Asset summary', lambda: client.get_brokerage_data('account')),
                       ('Open orders', lambda: client.get_brokerage_data('open_orders')),
                       ('P&L summary', client.get_brokerage_pnl)]:
        try:
            read()
            print(name, 'OK', flush=True)
        except BrokerageError as exc:
            print(name, str(exc), flush=True)
            failed = True
    return int(failed)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1]))
    except (Exception, KeyboardInterrupt) as exc:
        print('Stopped:', type(exc).__name__)
        sys.exit(1)
