"""Une erreur imprévue doit rester lisible par le site (en-tête CORS présent),
sinon le navigateur n'affiche que « Failed to fetch »."""
import asyncio
import json
import os
import sys

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from error_middleware import UnhandledErrorMiddleware  # noqa: E402

ORIGIN = "https://www.nengoo.com"


def call(app, method, path):
    """Requête ASGI directe : (statut, en-têtes, corps JSON)."""
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
             "scheme": "https", "path": path, "raw_path": path.encode(), "query_string": b"",
             "root_path": "", "headers": [(b"origin", ORIGIN.encode()), (b"host", b"backend.nengoo.com")],
             "client": ("1.2.3.4", 1234), "server": ("backend.nengoo.com", 443)}
    try:
        asyncio.run(app(scope, receive, send))
    except Exception:
        pass  # ServerErrorMiddleware relance l'erreur après avoir répondu
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers = {k.decode(): v.decode() for k, v in start["headers"]}
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    is_json = headers.get("content-type", "").startswith("application/json")
    return start["status"], headers, json.loads(body) if is_json else body


def make_app():
    app = FastAPI()

    @app.post("/boom")
    async def boom():
        raise ValueError("Invalid salt")

    @app.get("/fine")
    async def fine():
        return {"ok": True}

    # Même ordre que server.py : ajouté avant CORS, donc sous lui
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN], allow_methods=["*"], allow_headers=["*"])
    return app


def test_without_it_the_error_has_no_cors_header():
    """Le problème corrigé : la 500 de Starlette n'a pas l'en-tête CORS."""
    app = FastAPI()

    @app.post("/boom")
    async def boom():
        raise ValueError("Invalid salt")

    app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN], allow_methods=["*"], allow_headers=["*"])
    status, headers, _ = call(app, "POST", "/boom")
    assert status == 500 and "access-control-allow-origin" not in headers


def test_unhandled_error_keeps_cors_header():
    status, headers, body = call(make_app(), "POST", "/boom")
    assert status == 500
    assert headers.get("access-control-allow-origin") == ORIGIN
    assert "Erreur interne du serveur" in body["detail"]


def test_normal_responses_are_untouched():
    status, headers, body = call(make_app(), "GET", "/fine")
    assert (status, body) == (200, {"ok": True})
    assert headers.get("access-control-allow-origin") == ORIGIN


def test_server_app_installs_it_under_cors():
    import server
    names = [m.cls.__name__ for m in server.app.user_middleware]
    # user_middleware : le plus extérieur en premier
    assert names.index("CORSMiddleware") < names.index("UnhandledErrorMiddleware")
