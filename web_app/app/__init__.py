# web_app/app/__init__.py
import jwt
from flask import Flask, request, redirect, url_for, jsonify, g, make_response
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from app.database import get_auth_connection
from app.logger import logger
from app.extensions import csrf
from app.i18n.web import javascript_catalogs, language_context, term, ui_t
from app.queries import get_user_access_state
from app.reports.service import init_report_generators
from app.utils.tokens import (
    decode_session_token,
    refresh_session_token,
    session_absolute_timeout_reached,
    session_cookie_max_age,
)

def create_app():
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(Config)
    app.secret_key = Config.SECRET_KEY
    # Gunicorn binds to loopback and receives one X-Forwarded-For hop from Nginx.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

    # init CSRF protection
    csrf.init_app(app)
    app.config.setdefault("DEFAULT_LANGUAGE", "en")
    app.jinja_env.globals.update(ui_t=ui_t, term=term, javascript_catalogs=javascript_catalogs)
    app.context_processor(language_context)
    # generator for reports
    init_report_generators()

    from app.routes import (
        main_bp, auth_bp, admin_bp, su_bp, archeo_objects_bp, polygons_bp,
        sections_bp, geodesy_bp, finds_samples_bp, photos_bp, photograms_bp,
        sketches_bp, drawings_bp, analyze_bp, reports_bp, spatial_bp
    )
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(su_bp)
    app.register_blueprint(archeo_objects_bp)
    app.register_blueprint(polygons_bp)
    app.register_blueprint(sections_bp)
    app.register_blueprint(geodesy_bp)
    app.register_blueprint(finds_samples_bp)
    app.register_blueprint(photos_bp)
    app.register_blueprint(photograms_bp)
    app.register_blueprint(sketches_bp)
    app.register_blueprint(drawings_bp)
    app.register_blueprint(analyze_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(spatial_bp)


    PUBLIC_ENDPOINTS = {"auth.login", "auth.forgot_password", "auth.set_language"}
    READ_ONLY_POST_ENDPOINTS = {
        "main.select_db",
        "auth.profile",
        "auth.change_gis_password",
        "analyze.analyze_run",
        "su.harrismatrix",
        "su.generate_harrismatrix",
        "archeo_objects.generate_objects_pdf",
        "reports.generate_report",
        "reports.export_excel",
        "reports.export_sql",
    }
    BULK_DOWNLOAD_ENDPOINTS = {
        "photos.bulk_photos",
        "photograms.bulk_photograms",
        "sketches.bulk_sketches",
        "drawings.bulk_drawings",
    }
    TERRAIN_WRITERS = {"archeolog", "documentator"}

    def _wants_json_response() -> bool:
        if request.is_json:
            return True
        if request.accept_mimetypes.best == "application/json":
            return True
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return True
        return False

    def _unauthorized(clear_token: bool = True):
        if _wants_json_response():
            response = make_response(jsonify({"error": ui_t('auth.unauthorized')}), 401)
        else:
            nxt = request.full_path if request.query_string else request.path
            response = make_response(redirect(url_for("auth.login", next=nxt)))
        if clear_token:
            response.delete_cookie("token")
        return response

    def _forbidden():
        if _wants_json_response():
            return jsonify({"error": ui_t('auth.forbidden')}), 403
        return redirect(url_for("main.index"))

    @app.before_request
    def enforce_auth_and_role():
        if request.endpoint is None:
            return

        if request.endpoint.startswith("static"):
            return

        if request.endpoint in PUBLIC_ENDPOINTS:
            return

        token = request.cookies.get("token")
        if not token:
            logger.warning(f"Unauthorized (no token): {request.method} {request.path}")
            return _unauthorized()

        try:
            payload = decode_session_token(token)
        except jwt.ExpiredSignatureError:
            logger.info(f"Expired token: {request.method} {request.path}")
            return _unauthorized()
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {e} ({request.method} {request.path})")
            return _unauthorized()

        if session_absolute_timeout_reached(payload):
            logger.info(f"Absolute session timeout reached: {request.method} {request.path}")
            return _unauthorized()

        email = payload.get("email", "") or ""
        conn = None
        try:
            conn = get_auth_connection()
            user_state = get_user_access_state(conn, email)
        except Exception as e:
            logger.error(f"Current user validation failed for {email}: {e}")
            return _unauthorized()
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        if not user_state or user_state[2] is not True:
            logger.warning(f"Disabled or missing user rejected: {email}")
            return _unauthorized()

        g.user_email = email
        g.user_name = user_state[0] or ""
        g.user_role = user_state[1] or ""
        g.user_last_login = payload.get("last_login", "") or ""  # NEW

        # admin policy
        if request.endpoint.startswith("admin.") and g.user_role != "archeolog":
            logger.warning(f"Forbidden admin access for {g.user_email} role={g.user_role} -> {request.path}")
            return _forbidden()

        if (request.method not in {"GET", "HEAD", "OPTIONS"}
                and request.endpoint not in READ_ONLY_POST_ENDPOINTS
                and not (request.endpoint in BULK_DOWNLOAD_ENDPOINTS
                         and request.method == "POST"
                         and request.form.get("action") == "download")
                and g.user_role not in TERRAIN_WRITERS):
            logger.warning(f"Forbidden write for {g.user_email} role={g.user_role} -> {request.path}")
            if _wants_json_response():
                return jsonify({"error": ui_t('auth.forbidden')}), 403
            return ui_t('auth.forbidden'), 403

        if request.endpoint != "auth.logout":
            refreshed_token, refreshed_payload = refresh_session_token(payload)
            g._refreshed_session_token = refreshed_token
            g._refreshed_session_payload = refreshed_payload

    @app.after_request
    def refresh_session_cookie(response):
        token = getattr(g, "_refreshed_session_token", None)
        payload = getattr(g, "_refreshed_session_payload", None)
        if token and payload and request.endpoint != "auth.logout":
            response.set_cookie(
                "token",
                token,
                httponly=True,
                secure=bool(app.config.get("SESSION_COOKIE_SECURE", True)),
                samesite="Lax",
                max_age=session_cookie_max_age(payload),
            )
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def upload_too_large(_error):
        if _wants_json_response():
            return jsonify({"error": ui_t('auth.uploaded_data_is_too_large')}), 413
        return ui_t('auth.uploaded_data_is_too_large'), 413

    @app.context_processor
    def inject_user_info():
        # IMPORTANT: navbar/header available everywhere without DB hit
        return dict(
            user_name=getattr(g, "user_name", "") or "",
            user_email=getattr(g, "user_email", "") or "",
            user_role=getattr(g, "user_role", "") or "",
            last_login=getattr(g, "user_last_login", "") or "",
        )

    return app
