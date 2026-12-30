"""Read-only analytics requests. One retry budget per collector invocation."""
import errno
import json
import os
import socket
import sys
import time
from http.client import IncompleteRead, RemoteDisconnected
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    # Never forward the bearer header or silently issue another request.
    def redirect_request(self, *args):
        return None


class ReadFailure(RuntimeError):
    """Only locally chosen categories and numeric HTTP statuses reach stderr."""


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
                    result = json.load(response)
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
