import json
import os
from datetime import timedelta
from hmac import digest
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

import requests
from authlib.integrations.base_client import OAuthError
from authlib.integrations.flask_client import OAuth
from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory, session

SCOPES = {
    "WETH": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    "WBTC": "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599",
}
DIST = Path(__file__).resolve().parent / "dist"


def create_app() -> Flask:
    public_origin = os.environ["PUBLIC_ORIGIN"].rstrip("/")
    origin = urlsplit(public_origin)
    local_http = origin.scheme == "http" and origin.hostname in {"localhost", "127.0.0.1"}
    if (
        not origin.hostname or origin.path or origin.query or origin.fragment or origin.username
        or (origin.scheme != "https" and not local_http)
    ):
        raise ValueError("Set PUBLIC_ORIGIN to an HTTPS origin or a local HTTP origin.")
    workspace = os.environ["DATABRICKS_HOST"].rstrip("/")
    workspace_id = os.environ["DATABRICKS_WORKSPACE_ID"]
    dashboard_id = os.environ["DATABRICKS_DASHBOARD_ID"]
    principal = (os.environ["DATABRICKS_CLIENT_ID"], os.environ["DATABRICKS_CLIENT_SECRET"])
    configured_scopes = cast(object, json.loads(os.environ["VIEWER_SCOPES"]))
    if not isinstance(configured_scopes, dict) or any(
        not viewer.isascii() or not viewer.isdecimal() or not isinstance(scope, str) or scope not in SCOPES
        for viewer, scope in cast(dict[str, object], configured_scopes).items()
    ):
        raise ValueError("VIEWER_SCOPES must map numeric GitHub user IDs to WETH or WBTC.")
    viewer_scopes = cast(dict[str | None, str], configured_scopes)

    secret_key = os.environ["FLASK_SECRET_KEY"]
    if not secret_key:
        raise ValueError("Set FLASK_SECRET_KEY to a random secret.")
    app = Flask(__name__, static_folder=DIST / "assets", static_url_path="/assets")
    cast(dict[str, object], app.config).update(
        SECRET_KEY=secret_key,
        SESSION_COOKIE_NAME="uniswap_embedding_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=origin.scheme == "https",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    )
    github = OAuth(app).register(
        "github",
        client_id=os.environ["GITHUB_CLIENT_ID"],
        client_secret=os.environ["GITHUB_CLIENT_SECRET"],
        authorize_url="https://github.com/login/oauth/authorize",
        access_token_url="https://github.com/login/oauth/access_token",
        api_base_url="https://api.github.com/",
        client_kwargs={"code_challenge_method": "S256"},
    )

    @app.get("/")
    def index():
        return send_from_directory(DIST, "index.html")

    @app.get("/auth/login")
    def login():
        session.clear()
        return github.authorize_redirect(f"{public_origin}/auth/callback")

    @app.get("/auth/callback")
    def callback():
        try:
            token = github.authorize_access_token(timeout=15)
            profile = github.get("user", token=token, timeout=15)
            _ = profile.raise_for_status()
            viewer = str(cast(dict[str, int], profile.json())["id"])
        except (OAuthError, requests.RequestException, ValueError, KeyError):
            session.clear()
            return redirect("/?login_error=1")
        session.clear()
        session.permanent = True
        session["viewer"] = viewer
        return redirect("/")

    @app.after_request
    def headers(response: Response) -> Response:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith(("/api/", "/auth/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/session")
    def get_session():
        viewer = cast("str | None", session.get("viewer"))
        return jsonify(signedIn=viewer is not None, tokenScope=viewer_scopes.get(viewer))

    @app.post("/auth/logout")
    def logout():
        if request.headers.get("Origin") != public_origin:
            abort(403)
        session.clear()
        return redirect("/", code=303)

    @app.post("/api/embed-token")
    def embed_token():
        if request.headers.get("Origin") != public_origin:
            return jsonify(error="Request origin is not allowed."), 403
        viewer = cast("str | None", session.get("viewer"))
        if viewer is None:
            return jsonify(error="Sign in to open the dashboard."), 401
        scope = viewer_scopes.get(viewer)
        if scope is None:
            return jsonify(error="Your GitHub account does not have access to this demo."), 403

        viewer_id = digest(cast(str, app.secret_key).encode(), f"github:{viewer}".encode(), "sha256").hex()
        try:
            token = scoped_dashboard_token(workspace, workspace_id, dashboard_id, principal, viewer_id, SCOPES[scope])
        except (requests.RequestException, ValueError, KeyError) as error:
            status = getattr(getattr(error, "response", None), "status_code", None)
            app.logger.warning("Databricks token request failed (%s, status %s)", type(error).__name__, status)
            return jsonify(error="Databricks could not open the dashboard. Try again shortly."), 502
        return jsonify(instanceUrl=workspace, workspaceId=workspace_id, dashboardId=dashboard_id, token=token)

    return app


def scoped_dashboard_token(
    workspace: str,
    workspace_id: str,
    dashboard_id: str,
    principal: tuple[str, str],
    viewer_id: str,
    scope: str,
) -> str:
    oidc_url = f"{workspace}/oidc/v1/token"

    def issue_token(data: dict[str, str]) -> str:
        response = requests.post(
            oidc_url, params={"o": workspace_id}, auth=principal,
            data={**data, "grant_type": "client_credentials"}, timeout=15, allow_redirects=False,
        )
        response.raise_for_status()
        return cast(dict[str, str], response.json())["access_token"]

    service_token = issue_token({"scope": "dashboards"})
    info = requests.get(
        f"{workspace}/api/2.0/lakeview/dashboards/{dashboard_id}/published/tokeninfo",
        params={"o": workspace_id, "external_viewer_id": viewer_id, "external_value": scope},
        headers={"Authorization": f"Bearer {service_token}"}, timeout=15, allow_redirects=False,
    )
    info.raise_for_status()
    params = cast(dict[str, str | list[object]], info.json())
    authorization = params.pop("authorization_details")
    if not isinstance(authorization, list) or not authorization:
        raise ValueError("Databricks did not grant dashboard-scoped authorization.")
    return issue_token({**cast(dict[str, str], params), "authorization_details": json.dumps(authorization)})
