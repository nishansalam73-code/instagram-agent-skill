#!/usr/bin/env python3
"""igapi.py - the official Instagram publishing API, and nothing else.

Every call here is a documented Meta endpoint:

  https://www.instagram.com/oauth/authorize          business login
  https://api.instagram.com/oauth/access_token       code -> short-lived token
  https://graph.instagram.com/access_token           short -> 60-day token
  https://graph.instagram.com/refresh_access_token   another 60 days
  https://graph.instagram.com/{v}/{ig-id}/media      create a Reels container
  https://graph.instagram.com/{v}/{container-id}     container status_code
  https://graph.instagram.com/{v}/{ig-id}/media_publish
  https://graph.instagram.com/{v}/{ig-id}/content_publishing_limit

No scraping, no private endpoints, no undocumented request shape, no token in a
URL that ends up in a log.

The transport is a plain callable so tests can drive the client without a
network:

    http(method, url, data=None, headers=None, timeout=...) -> (status, dict)
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API_VERSION = os.environ.get("IG_API_VERSION", "v27.0")
GRAPH_HOST = "https://graph.instagram.com"
OAUTH_HOST = "https://www.instagram.com"
TOKEN_HOST = "https://api.instagram.com"
SCOPES = ("instagram_business_basic", "instagram_business_content_publish")

# Codes Meta documents as temporary. 9007/2207027 is "media not ready", which
# is not a failure at all: it means publish was called before FINISHED.
TRANSIENT_CODES = {1, 2, 4, 17, 32, 341, 613, 9007}
TRANSIENT_SUBCODES = {
    2207001,  # Instagram server error
    2207003,  # took too long to download the media
    2207008,  # container does not exist yet / expired: retry, then rebuild
    2207020,  # media expired: rebuild the container
    2207027,  # media not ready for publishing
    2207032,  # create media failed
    2207053,  # unknown upload error
}
AUTH_CODES = {102, 190, 463, 467}
LIMIT_SUBCODE = 2207042  # 100 posts in a rolling 24 hours


def redact(text):
    """Strip anything secret out of a string before it is printed or logged."""
    text = str(text)
    for key in ("access_token", "client_secret", "code", "ig_access_token"):
        parsed = urllib.parse.urlparse(text)
        if parsed.query:
            query = urllib.parse.parse_qs(parsed.query)
            if key in query:
                query[key] = ["REDACTED"]
                text = parsed._replace(query=urllib.parse.urlencode(query, doseq=True)).geturl()
    text = re.sub(r"(access_token=)[^&\s]+", r"\1REDACTED", text)
    text = re.sub(r"(client_secret=)[^&\s]+", r"\1REDACTED", text)
    text = re.sub(r"\bIGAA[A-Za-z0-9._-]{10,}", "REDACTED", text)
    return text


class ApiError(Exception):
    def __init__(self, message, code=None, subcode=None, http_status=None):
        super().__init__(redact(message))
        self.code = code
        self.subcode = subcode
        self.http_status = http_status
        self.transient = bool(code in TRANSIENT_CODES or subcode in TRANSIENT_SUBCODES)
        self.auth = bool(code in AUTH_CODES)
        self.limit = subcode == LIMIT_SUBCODE

    def __str__(self):
        bits = [redact(self.args[0] or "Instagram API error")]
        if self.code is not None:
            bits.append(f"code {self.code}")
        if self.subcode is not None:
            bits.append(f"subcode {self.subcode}")
        return " (" + ", ".join(str(b) for b in bits[1:]) + ")" if len(bits) > 1 else bits[0]

    @classmethod
    def from_payload(cls, status, payload):
        error = (payload or {}).get("error") or {}
        if not isinstance(error, dict):
            error = {"message": str(error)}
        return cls(error.get("message") or f"HTTP {status}",
                   code=error.get("code"), subcode=error.get("error_subcode"),
                   http_status=status)


class NetworkError(Exception):
    """The request did not come back. Treated as transient, but never retried
    at the publish step without checking the container first."""


def default_http(method, url, data=None, headers=None, timeout=60):
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers = {**(headers or {}), "Content-Type": "application/x-www-form-urlencoded"}
    request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            return response.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw or b"{}")
        except ValueError:
            return exc.code, {"error": {"message": raw.decode("utf-8", "replace")[:400]}}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetworkError(redact(getattr(exc, "reason", exc)))


# ---------------------------------------------------------------- oauth


def authorize_url(app_id, redirect_uri, state, scopes=SCOPES):
    query = urllib.parse.urlencode({
        "client_id": app_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": ",".join(scopes),
        "state": state,
    })
    return f"{OAUTH_HOST}/oauth/authorize?{query}"


def exchange_code(app_id, app_secret, redirect_uri, code, http=default_http):
    """Authorization code -> short-lived Instagram user token (about an hour)."""
    status, payload = http("POST", f"{TOKEN_HOST}/oauth/access_token", data={
        "client_id": app_id,
        "client_secret": app_secret,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
        "code": code,
    })
    if status >= 400 or "error" in payload or not payload.get("access_token"):
        detail = payload.get("error_message") or payload.get("error") or payload
        raise ApiError(f"code exchange failed: {detail}", http_status=status)
    return payload


def exchange_long_lived(app_secret, short_token, http=default_http):
    """Short-lived token -> 60 days."""
    query = urllib.parse.urlencode({
        "grant_type": "ig_exchange_token",
        "client_secret": app_secret,
        "access_token": short_token,
    })
    status, payload = http("GET", f"{GRAPH_HOST}/access_token?{query}")
    if status >= 400 or not payload.get("access_token"):
        raise ApiError(f"long-lived token exchange failed: {payload}", http_status=status)
    return payload


def refresh_long_lived(token, http=default_http):
    """A token at least 24 hours old, not expired, -> another 60 days."""
    query = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
    status, payload = http("GET", f"{GRAPH_HOST}/refresh_access_token?{query}")
    if status >= 400 or not payload.get("access_token"):
        raise ApiError(f"token refresh failed: {payload}", http_status=status)
    return payload


# ---------------------------------------------------------------- publishing


class Client:
    def __init__(self, access_token, ig_user_id=None, version=API_VERSION,
                 http=default_http, host=GRAPH_HOST, sleep=time.sleep):
        self.token = access_token
        self.ig_user_id = ig_user_id
        self.version = version
        self.http = http
        self.host = host
        self.sleep = sleep
        self.calls = []

    def _call(self, method, path, params=None, data=None):
        url = f"{self.host}/{self.version}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"Authorization": f"Bearer {self.token}"}
        self.calls.append((method, path))
        status, payload = self.http(method, url, data=data, headers=headers, timeout=120)
        if status >= 400 or "error" in payload:
            raise ApiError.from_payload(status, payload)
        return payload

    def me(self):
        """user_id, username and account_type. A personal account is refused by
        the publishing API, so this is the first thing worth checking."""
        return self._call("GET", "me", {"fields": "user_id,username,account_type"})

    def publishing_limit(self):
        return self._call("GET", f"{self.ig_user_id}/content_publishing_limit",
                          {"fields": "config,quota_usage"})

    def create_reel(self, video_url, caption, share_to_feed=True):
        data = {"media_type": "REELS", "video_url": video_url, "caption": caption}
        if share_to_feed:
            data["share_to_feed"] = "true"
        return self._call("POST", f"{self.ig_user_id}/media", data=data)["id"]

    def container_status(self, container_id):
        return self._call("GET", container_id, {"fields": "status_code,status"}).get("status_code")

    def wait_ready(self, container_id, tries=5, pause=60):
        """Meta's own advice: once a minute, no more than five minutes. An
        IN_PROGRESS return here means the video was slow to process, not that
        the video is bad."""
        last = None
        for attempt in range(tries):
            last = self.container_status(container_id)
            if last in ("FINISHED", "ERROR", "EXPIRED", "PUBLISHED"):
                return last
            if attempt < tries - 1:
                self.sleep(pause)
        return last or "IN_PROGRESS"

    def publish(self, container_id):
        return self._call("POST", f"{self.ig_user_id}/media_publish",
                          data={"creation_id": container_id})["id"]
