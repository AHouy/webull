import pytest
from webull import webull

USER = 'https://u1suser.webullfintech.com/api/user/v1/'


@pytest.mark.parametrize('method,path', [('get_security','getSecurityQuestion/v2'),
                                        ('next_security','nextSecurityQuestion/v2'),
                                        ('check_security','checkAnswer')])
def test_login_questions_post_to_session_domain(requests_mock, method, path):
    c = webull(did='fixture')
    requests_mock.post(USER + 'risk/' + path, json={})
    getattr(c, method)('example@example.com')
    assert requests_mock.last_request.json()['event'] == 'PRODUCT_LOGIN'
    assert not requests_mock.last_request.qs, 'Do not put the account in the query string'


def test_mfa_requires_completed_challenge(requests_mock):
    c = webull(did='fixture')
    with pytest.raises(ValueError, match='verification'):
        c.get_mfa('example@example.com')
    assert not requests_mock.called
    requests_mock.post(USER + 'verificationCode/send/withCredentials', json={})
    assert c.get_mfa('example@example.com', verification={'token': 'fixture', 'sign': 'fixture'})
    assert requests_mock.last_request.json()['deviceId'] == 'fixture'


def test_empty_account_list_clears_stale_selection(requests_mock):
    client = webull(did='fixture')
    client._account_id = 'previous'
    requests_mock.get(client._urls.account_id(), json={'success': True, 'data': []})
    assert client.get_account_id() is None
    assert not client._account_id, 'Clear stale account IDs after an empty discovery response'


def test_truncated_screener_warns(requests_mock):
    c = webull(did='fixture')
    requests_mock.post(c._urls.screener(), json={'total': 99, 'items': [], 'nextFetch': 0})
    with pytest.warns(RuntimeWarning, match='partial'):
        assert c.get_all_tickers() == []
