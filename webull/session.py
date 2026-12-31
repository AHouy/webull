"""Session file support for the web client. No browser or cookie access."""
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def user_domain(value):
    if value is None or value == '':
        return 'u1suser'
    if not isinstance(value, str) or not re.fullmatch(r'u[0-9]{1,3}suser', value):
        raise ValueError('Unsupported Webull user domain')
    return value


def expires_in(value):
    if not isinstance(value, str):
        raise ValueError('Expected an ISO 8601 token expiry with timezone')
    try:
        expiry = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('Invalid token expiry') from None
    if expiry.tzinfo is None:
        raise ValueError('Token expiry must include a timezone')
    return (expiry - datetime.now(timezone.utc)).total_seconds()


def validate(data):
    fields = ('did', 'accessToken', 'refreshToken')
    if not isinstance(data, dict) or not all(
            isinstance(data.get(k), str) and data[k].strip() for k in fields):
        raise ValueError('Session requires did, accessToken and refreshToken')
    user_domain(data.get('userDomain'))
    expires_in(data.get('tokenExpireTime'))


def save(file, data):
    file = Path(file)
    fd, tmp = tempfile.mkstemp(dir=file.parent, prefix='.webull-session-')
    try:
        with os.fdopen(fd, 'w', encoding='utf8') as out:
            json.dump(data, out, indent=2)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, file)
    finally:
        Path(tmp).unlink(missing_ok=True)
