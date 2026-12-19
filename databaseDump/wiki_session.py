"""带登录会话的维基接口请求，给只读查询用（image_check、image_audit）。

灰机拒绝只带 X-authkey、没有登录会话的接口请求（返回 huiji-gate-denied）。做法与编辑仓库
`skills/gtnh-wiki-editing/scripts/wiki.py` 一致：先正常发请求，被拒绝才自动登录（优先机器人账号，没有则用个人账号），
再重发一次；全部线程共用同一份 Cookie。调用方先加载 .env（BASE_URL、AUTHKEY、BOT_*、EDITOR_*）。
"""

import http.cookiejar
import json
import os
import threading
import urllib.parse
import urllib.request

GATE_DENIED = "huiji-gate-denied"

_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_login_lock = threading.Lock()
_logged_in = False


def _send(params: dict, timeout: int) -> dict:
    base = os.environ.get("BASE_URL", "https://gtnh.huijiwiki.com/api.php").replace("http://", "https://", 1)
    request = urllib.request.Request(
        base, data=urllib.parse.urlencode(dict(params, format="json")).encode(),
        headers={"X-authkey": os.environ.get("AUTHKEY", ""), "User-Agent": "WikiBot/1.0",
                 "Content-Type": "application/x-www-form-urlencoded"})
    with _opener.open(request, timeout=timeout) as response:
        return json.loads(response.read())


def _login(timeout: int) -> None:
    for prefix in ("BOT", "EDITOR"):
        username = os.environ.get(prefix + "_USERNAME", "")
        password = os.environ.get(prefix + "_PASSWORD", "")
        if username and password:
            break
    else:
        raise RuntimeError("接口拒绝匿名请求，而 .env 里没有 BOT_USERNAME/BOT_PASSWORD 或 EDITOR_USERNAME/EDITOR_PASSWORD")
    token = _send({"action": "query", "meta": "tokens", "type": "login"}, timeout)["query"]["tokens"]["logintoken"]
    result = _send({"action": "login", "lgname": username, "lgpassword": password, "lgtoken": token}, timeout)["login"]
    if result["result"] != "Success":
        raise RuntimeError(f"登录失败: {result.get('reason', result['result'])}")


def post(params: dict, timeout: int = 120) -> dict:
    """POST 一次接口请求并返回 JSON（format=json 自动加上）。被匿名拒绝时登录一次再重发。"""
    global _logged_in
    result = _send(params, timeout)
    if result.get("error", {}).get("code") == GATE_DENIED:
        with _login_lock:
            if not _logged_in:
                _login(timeout)
                _logged_in = True
        result = _send(params, timeout)
    return result
