"""Password-protected WSGI entry point for a private, TLS-terminated course demo."""
import os
from secrets import compare_digest

from flask import Response, request

from server import create_app
from src.config import LLMConfig, RAW_CSV_PATH
from src.data.loader import build_data_backend


def create_demo():
    """Reject missing credentials, sample data and unconfigured server-side inference."""
    password = os.environ.get("DEMO_PASSWORD", "")
    model = LLMConfig()
    if not password or not model.is_configured:
        raise RuntimeError("Configure DEMO_PASSWORD and a server-side model before starting the demo.")
    if not RAW_CSV_PATH.exists():
        raise RuntimeError("Run the Superstore preparation step before deployment.")
    backend = build_data_backend()
    if backend.schema.dataset_name != "Superstore import" or len(backend.df) != 51290:
        backend.close()
        raise RuntimeError("The demo requires the full de-identified D1 dataset.")
    app = create_app(backend)

    @app.before_request
    def restrict_demo():
        if request.path == "/api/health" and request.method == "GET":
            return None
        auth = request.authorization
        if (not auth or auth.type != "basic" or auth.username != "assessor" or
                not compare_digest((auth.password or "").encode(), password.encode())):
            return Response("Sign in to the course demo.", 401,
                            {"WWW-Authenticate": 'Basic realm="Meridian"'})
        if request.method == "POST":
            if not request.is_json:
                return {"error": "Expected JSON."}, 415
            payload = request.get_json()
            if not isinstance(payload, dict):
                return {"error": "Expected a JSON object."}, 400
            if "llm" in payload:
                settings = payload["llm"]
                if not isinstance(settings, dict) or settings.get("api_key") or any(
                    settings.get(k, getattr(model, k)) != getattr(model, k)
                    for k in ("provider", "model", "base_url")
                ):
                    return {"error": "The course demo uses its server-configured model."}, 400
                payload.pop("llm")
        return None

    @app.after_request
    def prevent_caching(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
