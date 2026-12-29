# app/routes/reports.py
from __future__ import annotations
from datetime import datetime
from io import BytesIO
import io
from typing import Any, Dict
from flask import Blueprint, render_template, session, send_file, abort, g, flash, redirect, url_for

from app.logger import logger
from app.i18n.translator import Translator
from app.i18n.web import get_ui_language, ui_t
from app.reports.registry import REPORT_SPECS
from app.reports.service import build_report_context, generate_report_pdf
from app.reports.exporters import get_exporter
from app.utils.decorators import require_selected_db 

reports_bp = Blueprint("reports", __name__)

translator = Translator(logger=logger)


def _ensure_report_format(report_id: str, fmt: str) -> None:
    spec = REPORT_SPECS.get(report_id)
    if spec is None:
        raise KeyError(f"Unknown report_id '{report_id}'")
    if fmt not in spec.formats:
        raise KeyError(f"Report '{report_id}' does not support format '{fmt}'")


@reports_bp.get("/reports")
@require_selected_db
def reports():
    selected_db = session.get("selected_db") or ""
    user_email = getattr(g, "user_email", "") or ""

    lang_norm = get_ui_language()

    try:
        logger.info(f"[{selected_db}] /reports opened by {user_email or '—'} lang={lang_norm}")

        # Build localized report list
        ctx = build_report_context(
            translator=translator,
            selected_db=selected_db,
            user_email=user_email,
            lang=lang_norm,
        )

        reports = []
        for rid, spec in REPORT_SPECS.items():
            reports.append({
                "id": rid,
                "icon": spec.icon,
                "title": ctx.t(spec.title_key),
                "description": ctx.t(spec.description_key),
                "formats": spec.formats, #pass through as a set/frozenset :)
                "order": getattr(spec, "order", 1000),
            })
        reports.sort(key=lambda x: (x.get("order", 1000), x["id"]))

        return render_template(
            "reports.html",
            selected_db=selected_db,
            reports=reports,
            t=ctx.t,
        )

    except Exception as e:
        logger.error(f"[{selected_db}] Error while loading /reports: {e}")
        flash(ui_t('reports.error_while_loading_reports'), "danger")
        # Keep the app responsive; return an empty page with flashed message
        return render_template(
            "reports.html",
            selected_db=selected_db,
            reports=[],
            t=ui_t,
        )


@reports_bp.post("/reports/<report_id>/pdf")
@require_selected_db
def generate_report(report_id: str):
    selected_db = session.get("selected_db") or ""
    user_email = getattr(g, "user_email", "") or ""

    lang = get_ui_language()

    try:
        _ensure_report_format(report_id, "pdf")
        ctx = build_report_context(
            translator=translator,
            selected_db=selected_db,
            user_email=user_email,
            lang=lang,
        )

        payload: Dict[str, Any] = {}

        logger.info(f"[{selected_db}] Generating report '{report_id}' lang={ctx.lang} user={user_email or '—'}")

        pdf_bytes, filename = generate_report_pdf(report_id, ctx, payload)

        logger.info(f"[{selected_db}] Report '{report_id}' generated OK: {filename} user={user_email or '—'}")

        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    except KeyError as e:
        logger.error(f"[{selected_db}] Report '{report_id}' not found: {e}")
        flash(ui_t('reports.unknown_report_type'), "danger")
        return abort(404)

    except Exception as e:
        logger.error(f"[{selected_db}] Error while generating report '{report_id}': {e}")
        flash(ui_t('reports.error_while_generating_report_pdf'), "danger")
        return redirect(url_for("reports.reports"))


@reports_bp.post("/reports/export/excel/<export_id>")
@require_selected_db
def export_excel(export_id: str):
    selected_db = session["selected_db"]
    user_email = getattr(g, "user_email", "") or ""
    lang = get_ui_language()

    try:
        _ensure_report_format(export_id, "xlsx")
        ctx = build_report_context(
            translator=translator,
            selected_db=selected_db,
            user_email=user_email,
            lang=lang,
        )

        exporter = get_exporter(export_id)
        data = exporter.to_xlsx(ctx)

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = f"{selected_db}_{export_id}_{ctx.lang}_{ts}.xlsx"

        return send_file(
            BytesIO(data),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=fname,
        )

    except KeyError as e:
        logger.error(f"[{selected_db}] Unknown export id '{export_id}': {e}")
        flash(ui_t('reports.unknown_export_type'), "warning")
        return redirect(url_for("reports.reports"))

    except Exception:
        logger.exception(f"[{selected_db}] Excel export error ({export_id})")
        flash(ui_t('reports.error_while_generating_excel_export'), "danger")
        return redirect(url_for("reports.reports"))


@reports_bp.post("/reports/export/sql/<export_id>")
@require_selected_db
def export_sql(export_id: str):
    selected_db = session["selected_db"]
    user_email = getattr(g, "user_email", "") or ""
    lang = get_ui_language()

    try:
        _ensure_report_format(export_id, "sql")
        ctx = build_report_context(
            translator=translator,
            selected_db=selected_db,
            user_email=user_email,
            lang=lang,
        )

        exporter = get_exporter(export_id)
        sql_text = exporter.to_sql(ctx)

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = f"{selected_db}_{export_id}_{ctx.lang}_{ts}.sql"

        return send_file(
            BytesIO(sql_text.encode("utf-8")),
            mimetype="text/sql; charset=utf-8",
            as_attachment=True,
            download_name=fname,
        )

    except KeyError as e:
        logger.error(f"[{selected_db}] Unknown export id '{export_id}': {e}")
        flash(ui_t('reports.unknown_export_type'), "warning")
        return redirect(url_for("reports.reports"))

    except Exception:
        logger.exception(f"[{selected_db}] SQL export error ({export_id})")
        flash(ui_t('reports.error_while_generating_sql_export'), "danger")
        return redirect(url_for("reports.reports"))
