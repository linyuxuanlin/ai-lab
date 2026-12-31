"""Read-only analytics requests. One retry budget per collector invocation."""
import errno
import json
import os
import re
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from http.client import IncompleteRead, RemoteDisconnected
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from public_data import strict_json


class NoRedirect(HTTPRedirectHandler):
    # Never forward the bearer header or silently issue another request.
    def redirect_request(self, *args):
        return None


class ReadFailure(RuntimeError):
    """Only locally chosen categories and numeric HTTP statuses reach stderr."""


def read_token(use_wrangler, *, env=None, home=None, now=None):
    """Select an existing unexpired Wrangler OAuth session; never copy it.

    Wrangler may use ~/.wrangler or the macOS Preferences path. Select the
    latest valid expiry, with the current home path preferred on a tie.
    Do not fall back to another credential after a provider rejection.
    """
    env = os.environ if env is None else env
    explicit = env.get('CLOUDFLARE_API_TOKEN')
    if explicit:
        return explicit
    if not use_wrangler:
        raise ReadFailure('authentication-unavailable')
    home = Path.home() if home is None else Path(home)
    now = datetime.now(timezone.utc) if now is None else now
    paths = (home / '.wrangler/config/default.toml',
             home / 'Library/Preferences/.wrangler/config/default.toml')
    candidates = []
    for path in paths:
        try:
            config = path.read_text(encoding='utf-8')
            token = re.findall(r'^oauth_token\s*=\s*"([^"\r\n]+)"\s*$', config, re.M)
            expiry = re.findall(r'^expiration_time\s*=\s*"([^"\r\n]+)"\s*$', config, re.M)
            if len(token) != 1 or len(expiry) != 1:
                continue
            expiration = datetime.fromisoformat(expiry[0].replace('Z', '+00:00'))
            if expiration.tzinfo is None or expiration <= now or any(c.isspace() for c in token[0]):
                continue
            candidates.append((expiration, token[0]))
        except (OSError, UnicodeError, ValueError, OverflowError):
            continue
    if not candidates:
        raise ReadFailure('authentication-unavailable')
    # max is stable on equal keys; tokens are never compared, logged or written.
    return max(candidates, key=lambda item: item[0])[1]


def diagnose(metric, error):
    category = str(error) if isinstance(error, ReadFailure) else 'invalid-data'
    print(f'Cloudflare {metric}: {category}; unavailable', file=sys.stderr)


def classify(error):
    if isinstance(error, HTTPError):
        code = error.code
        if type(code) is int and 100 <= code <= 599:
            return f'HTTP {code}', code >= 500
        return 'http-error', False
    if isinstance(error, URLError):
        error = error.reason
    if isinstance(error, TimeoutError):
        return 'timeout', True
    if isinstance(error, socket.gaierror):
        return 'dns', error.errno == socket.EAI_AGAIN
    if isinstance(error, (ConnectionError, IncompleteRead, RemoteDisconnected)):
        return 'transport', True
    if isinstance(error, OSError):
        return 'transport', error.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN)
    if isinstance(error, (ValueError, RecursionError)):
        return 'invalid-data', False
    return 'request-error', False


class AnalyticsReader:
    def __init__(self, metric, token):
        self.metric = metric
        self.retry_left = True
        self.headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
        proxy = os.environ.get('AI_LAB_HTTP_PROXY')
        handlers = [NoRedirect()]
        if proxy:
            handlers.append(ProxyHandler({'https': proxy}))
        self.opener = build_opener(*handlers)

    def read(self, endpoint, body=None):
        data = json.dumps(body).encode() if body is not None else None
        url = 'https://api.cloudflare.com/client/v4/' + endpoint
        while True:
            try:
                with self.opener.open(Request(url, data=data, headers=self.headers), timeout=25) as response:
                    result = strict_json(response.read())
                break
            except Exception as error:
                category, transient = classify(error)
                if isinstance(error, HTTPError):
                    error.close()
                if not transient or not self.retry_left:
                    raise ReadFailure(category) from None
                self.retry_left = False
                print(f'Cloudflare {self.metric}: {category}; retry 1/1', file=sys.stderr)
                time.sleep(1)
        if not isinstance(result, dict):
            raise ReadFailure('invalid-data')
        # REST and GraphQL may report errors in an HTTP 200 response.
        if result.get('errors') not in (None, []) or result.get('success', True) is not True:
            raise ReadFailure('provider-error')
        return result
