#!/usr/bin/env python3
"""Minimal FortiManager JSON-RPC client shared by the FMG/API scripts.

Tested with requests 2.32.4 and urllib3 2.5.0.

FortiManager exposes everything through a single endpoint,
``https://<host>/jsonrpc``. Each call is a JSON document carrying an ``id``, a
method (``get``/``set``/``exec``), the login session id and one or more
parameter blocks. This module wraps that boilerplate (plus timeouts, error
checks and session handling) so the scripts only deal with URLs and payloads.
"""

import getpass
import json
import os

import requests
import urllib3
from requests.exceptions import RequestException

DEFAULT_TIMEOUT = 30
PASSWORD_ENV_VAR = "FMG_PASSWORD"


class FmgError(RuntimeError):
    """Raised when FortiManager cannot be reached or answers with an error."""


def password_from_env_or_prompt(explicit=None):
    """Return the admin password without forcing it onto the command line.

    Command line arguments end up in the process list and in the shell
    history, so a password passed that way should be treated as a last resort.
    """
    if explicit:
        return explicit
    from_env = os.environ.get(PASSWORD_ENV_VAR)
    if from_env:
        return from_env
    return getpass.getpass("FortiManager password: ")


def _first_result(body):
    """Return the first element of a FortiManager ``result`` array."""
    return (body.get("result") or [{}])[0]


class FmgClient:
    """Thin JSON-RPC client for a single FortiManager.

    Certificate verification is off by default because FortiManager ships a
    self-signed certificate; pass ``verify_tls=True`` (or ``--verify-tls`` on
    the scripts) when the appliance uses a trusted one.
    """

    def __init__(self, host, timeout=DEFAULT_TIMEOUT, verify_tls=False):
        self.host = host
        self.timeout = timeout
        self.verify_tls = verify_tls
        self.session = ""
        self.url = f"https://{host}/jsonrpc"
        self._http = requests.Session()
        if not verify_tls:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    # -- transport ------------------------------------------------------
    def _post(self, method, params, url):
        """Send one JSON-RPC request and return the decoded response body."""
        payload = {"id": 1, "method": method, "params": params, "session": self.session}
        try:
            response = self._http.post(
                self.url,
                data=json.dumps(payload),
                verify=self.verify_tls,
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()
        except RequestException as exc:
            raise FmgError(f"{url}: {exc}") from exc
        except ValueError as exc:
            raise FmgError(f"{url}: response was not JSON") from exc

    def _rpc(self, method, params, url):
        """Send a request and fail loudly unless FortiManager reports success."""
        result = _first_result(self._post(method, params, url))
        status = result.get("status") or {}
        code = status.get("code", 0)
        if code != 0:
            message = status.get("message") or "unknown error"
            raise FmgError(f"{url}: {message} (code {code})")
        return result

    # -- JSON-RPC methods -----------------------------------------------
    def exec_(self, url, data=None):
        """``exec`` call; ``data`` defaults to the empty object FMG expects."""
        return self._rpc("exec", [{"data": data if data is not None else {}, "url": url}], url)

    def set_(self, url, data=None):
        """``set`` call."""
        return self._rpc("set", [{"data": data if data is not None else {}, "url": url}], url)

    def get_(self, url):
        """``get`` call."""
        return self._rpc("get", [{"data": {}, "url": url}], url)

    def exec_token(self, url, token):
        """``exec`` call that addresses an asynchronous task by token."""
        return self._rpc("exec", [{"token": token, "url": url}], url)

    # -- session handling -----------------------------------------------
    def login(self, user, password):
        """Open an admin session and keep its id for the following calls."""
        params = [{"data": [{"user": user, "passwd": password}], "url": "/sys/login/user"}]
        body = self._post("exec", params, "/sys/login/user")
        status = _first_result(body).get("status") or {}
        if status.get("code", 0) != 0:
            raise FmgError(f"login failed: {status.get('message') or 'unknown error'}")
        session = body.get("session") or ""
        if not session:
            raise FmgError("login succeeded but FortiManager returned no session id")
        self.session = session
        return session

    def logout(self):
        """Close the admin session, ignoring failures on an already dead one."""
        if not self.session:
            return
        try:
            self.exec_("/sys/logout")
        except FmgError:
            pass
        finally:
            self.session = ""

    # -- context manager -------------------------------------------------
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.logout()
        self._http.close()
        return False
