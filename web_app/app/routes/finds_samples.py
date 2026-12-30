# app/routes/finds_samples.py

from __future__ import annotations
import os
from psycopg2.extras import Json
from flask import (
    Blueprint,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from config import Config
from app.logger import logger
from app.database import get_terrain_connection
from app.utils.decorators import require_selected_db

from app.utils import storage
from app.utils.validators import validate_extension, validate_mime, sha256_file
from app.utils.images import make_thumbnail, extract_exif, detect_mime

from app.utils.media_map import MEDIA_TABLES, LINK_TABLES_FINDS, LINK_TABLES_SAMPLES
from app.utils.labels import make_a6_label_pdf_bytes

from app.queries import (
    # dropdowns
    list_find_types_sql,
    insert_find_type_sql,
    list_sample_types_sql,
    insert_sample_type_sql,
    list_polygons_names_sql,
    # exists
    find_exists_sql,
    sample_exists_sql,
    # finds CRUD
    insert_find_sql,
    update_find_sql,
    delete_find_sql,
    list_finds_sql,
    count_finds_sql,
    get_find_sql,
    # samples CRUD
    insert_sample_sql,
    update_sample_sql,
    delete_sample_sql,
    list_samples_sql,
    count_samples_sql,
    get_sample_sql,
    # media inserts + linking
    insert_photo_sql,
    insert_sketch_sql,
    link_find_photo_sql,
    link_find_sketch_sql,
    link_sample_photo_sql,
    link_sample_sketch_sql,
)
from app.i18n.web import get_ui_language, term, ui_t

finds_samples_bp = Blueprint("finds_samples", __name__)

MEDIA_DIRS = Config.MEDIA_DIRS
ALLOWED_EXT = Config.ALLOWED_EXTENSIONS
ALLOWED_MIME = Config.ALLOWED_MIME

SUPPORTED_FINDS_MEDIA = set(LINK_TABLES_FINDS.keys())
SUPPORTED_SAMPLES_MEDIA = set(LINK_TABLES_SAMPLES.keys())


# -------------------------
# Helpers
# -------------------------

def _humanize_code(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    return s.replace("_", " ").capitalize()


def _require_int(form_value: str, field_label: str) -> int:
    try:
        return int(str(form_value).strip())
    except Exception as e:
        raise ValueError(ui_t('finds_samples.invalid_arg1', arg1=field_label)) from e


def _optional_int(form_value: str):
    v = (str(form_value).strip() if form_value is not None else "")
    return int(v) if v else None


def _optional_positive_int(form_value: str, field_label: str):
    value = _optional_int(form_value)
    if value is not None and value <= 0:
        raise ValueError(ui_t('finds_samples.arg1_must_be_0_when_provided', arg1=field_label))
    return value


def _pagination_args(default_limit: int = 10, max_limit: int = 100):
    try:
        limit = int(request.args.get("limit") or default_limit)
        offset = int(request.args.get("offset") or 0)
    except ValueError:
        limit = default_limit
        offset = 0

    limit = max(1, min(limit, max_limit))
    offset = max(0, offset)
    return limit, offset


# -------------------------
# Page
# -------------------------

@finds_samples_bp.get("/finds-samples")
@require_selected_db
def finds_samples():
    selected_db = session["selected_db"]
    open_edit_find_id = request.args.get("edit_find", type=int)
    open_edit_sample_id = request.args.get("edit_sample", type=int)
    conn = get_terrain_connection(selected_db)

    try:
        with conn.cursor() as cur:
            cur.execute(list_find_types_sql())
            find_types = [r[0] for r in cur.fetchall()]

            cur.execute(list_sample_types_sql())
            sample_types = [r[0] for r in cur.fetchall()]

            cur.execute(list_polygons_names_sql())
            polygons = [r[0] for r in cur.fetchall()]

            cur.execute(list_finds_sql(), (30, 0))
            last_finds = cur.fetchall()

            cur.execute(list_samples_sql(), (30, 0))
            last_samples = cur.fetchall()

    finally:
        try:
            conn.close()
        except Exception:
            pass

    return render_template(
        "finds_samples.html",
        selected_db=selected_db,
        find_types=find_types,
        sample_types=sample_types,
        polygons=polygons,
        last_finds=last_finds,
        last_samples=last_samples,
        allowed_ext=", ".join(sorted(ALLOWED_EXT)),
        open_edit_find_id=open_edit_find_id,
        open_edit_sample_id=open_edit_sample_id,
    )


# -------------------------
# Glossary (add-only)
# -------------------------

@finds_samples_bp.post("/finds-samples/find-type/add")
@require_selected_db
def add_find_type():
    selected_db = session["selected_db"]
    type_code = (request.form.get("type_code") or "").strip().lower()

    if not type_code:
        flash(ui_t('finds_samples.type_code_is_required'), "warning")
        return redirect(url_for("finds_samples.finds_samples"))

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(insert_find_type_sql(), (type_code,))
        conn.commit()
        logger.info(f"[{selected_db}] add find type: {type_code}")
        flash(ui_t('finds_samples.find_type_arg1_saved', arg1=type_code), "success")
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] add find type failed: {e}")
        flash(ui_t('finds_samples.add_find_type_failed_arg1', arg1=e), "danger")
    finally:
        conn.close()

    return redirect(url_for("finds_samples.finds_samples"))


@finds_samples_bp.post("/finds-samples/sample-type/add")
@require_selected_db
def add_sample_type():
    selected_db = session["selected_db"]
    type_code = (request.form.get("type_code") or "").strip().lower()

    if not type_code:
        flash(ui_t('finds_samples.type_code_is_required'), "warning")
        return redirect(url_for("finds_samples.finds_samples"))

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(insert_sample_type_sql(), (type_code,))
        conn.commit()
        logger.info(f"[{selected_db}] add sample type: {type_code}")
        flash(ui_t('finds_samples.sample_type_arg1_saved', arg1=type_code), "success")
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] add sample type failed: {e}")
        flash(ui_t('finds_samples.add_sample_type_failed_arg1', arg1=e), "danger")
    finally:
        conn.close()

    return redirect(url_for("finds_samples.finds_samples"))


# -------------------------
# CRUD: Finds
# -------------------------

@finds_samples_bp.post("/finds-samples/find/add")
@require_selected_db
def add_find():
    selected_db = session["selected_db"]

    try:
        id_find = _require_int(request.form.get("id_find"), ui_t("common.find_id"))
        ref_find_type = (request.form.get("ref_find_type") or "").strip().lower()
        ref_sj = _require_int(request.form.get("ref_sj"), "SJ")
        count = _optional_positive_int(request.form.get("count"), ui_t("field.find.count"))
        box = _optional_positive_int(request.form.get("box"), ui_t("field.find.box"))

        ref_geopt = None
        ref_polygon = (request.form.get("ref_polygon") or "").strip() or None
        description = (request.form.get("description") or "").strip() or ""

        if not ref_find_type:
            raise ValueError(ui_t('finds_samples.find_type_is_required'))

    except Exception as e:
        flash(str(e), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(find_exists_sql(), (id_find,))
            if cur.fetchone():
                flash(ui_t('finds_samples.find_id_arg1_already_exists', arg1=id_find), "warning")
                return redirect(url_for("finds_samples.finds_samples"))

            cur.execute(
                insert_find_sql(),
                (id_find, ref_find_type, description, count, ref_sj, ref_geopt, ref_polygon, box),
            )

        conn.commit()
        logger.info(f"[{selected_db}] find added id_find={id_find}")
        flash(ui_t('finds_samples.find_saved'), "success")

    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] add find failed: {e}")
        flash(ui_t('finds_samples.add_find_failed_arg1', arg1=e), "danger")
    finally:
        conn.close()

    return redirect(url_for("finds_samples.finds_samples"))


@finds_samples_bp.get("/finds-samples/find/list")
@require_selected_db
def list_finds():
    selected_db = session["selected_db"]
    limit, offset = _pagination_args()

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(count_finds_sql())
            total = (cur.fetchone() or [0])[0]

            cur.execute(list_finds_sql(), (limit, offset))
            rows = cur.fetchall()

        data = []
        for r in rows:
            data.append(
                dict(
                    id_find=r[0],
                    ref_find_type=r[1],
                    ref_sj=r[2],
                    count=r[3],
                    box=r[4],
                    ref_polygon=r[5],
                    ref_geopt=r[6],
                    description=r[7],
                )
            )
        return jsonify({"ok": True, "rows": data, "total": total, "limit": limit, "offset": offset})

    except Exception as e:
        logger.exception(f"[{selected_db}] list finds failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@finds_samples_bp.post("/finds-samples/find/delete/<int:id_find>")
@require_selected_db
def delete_find(id_find: int):
    selected_db = session["selected_db"]
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(delete_find_sql(), (id_find,))
        conn.commit()
        logger.info(f"[{selected_db}] find deleted id_find={id_find}")
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] delete find failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@finds_samples_bp.post("/finds-samples/find/update/<int:id_find>")
@require_selected_db
def update_find(id_find: int):
    selected_db = session["selected_db"]
    payload = request.get_json(silent=True) or {}

    try:
        ref_find_type = (payload.get("ref_find_type") or "").strip().lower()
        ref_sj = int(payload.get("ref_sj"))
        count = _optional_positive_int(payload.get("count"), ui_t("field.find.count"))
        box = _optional_positive_int(payload.get("box"), ui_t("field.find.box"))

        ref_geopt = None  # Geometry and its source measurements are edited separately.

        ref_polygon = (payload.get("ref_polygon") or "").strip() or None
        description = (payload.get("description") or "").strip() or ""

        if not ref_find_type:
            raise ValueError(ui_t('finds_samples.find_type_is_required'))

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(
                update_find_sql(),
                (ref_find_type, description, count, ref_sj, ref_geopt, ref_polygon, box, id_find),
            )
        conn.commit()
        logger.info(f"[{selected_db}] find updated id_find={id_find}")
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] update find failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


# -------------------------
# CRUD: Samples
# -------------------------

@finds_samples_bp.post("/finds-samples/sample/add")
@require_selected_db
def add_sample():
    selected_db = session["selected_db"]

    try:
        id_sample = _require_int(request.form.get("id_sample"), ui_t("common.sample_id"))
        ref_sample_type = (request.form.get("ref_sample_type") or "").strip().lower()
        ref_sj = _require_int(request.form.get("ref_sj"), "SJ")

        ref_geopt = None
        ref_polygon = (request.form.get("ref_polygon") or "").strip() or None
        description = (request.form.get("description") or "").strip() or ""

        if not ref_sample_type:
            raise ValueError(ui_t('finds_samples.sample_type_is_required'))

    except Exception as e:
        flash(str(e), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(sample_exists_sql(), (id_sample,))
            if cur.fetchone():
                flash(ui_t('finds_samples.sample_id_arg1_already_exists', arg1=id_sample), "warning")
                return redirect(url_for("finds_samples.finds_samples"))

            cur.execute(
                insert_sample_sql(),
                (id_sample, ref_sample_type, description, ref_sj, ref_geopt, ref_polygon),
            )

        conn.commit()
        logger.info(f"[{selected_db}] sample added id_sample={id_sample}")
        flash(ui_t('finds_samples.sample_saved'), "success")

    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] add sample failed: {e}")
        flash(ui_t('finds_samples.add_sample_failed_arg1', arg1=e), "danger")
    finally:
        conn.close()

    return redirect(url_for("finds_samples.finds_samples"))


@finds_samples_bp.get("/finds-samples/sample/list")
@require_selected_db
def list_samples():
    selected_db = session["selected_db"]
    limit, offset = _pagination_args()

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(count_samples_sql())
            total = (cur.fetchone() or [0])[0]

            cur.execute(list_samples_sql(), (limit, offset))
            rows = cur.fetchall()

        data = []
        for r in rows:
            data.append(
                dict(
                    id_sample=r[0],
                    ref_sample_type=r[1],
                    ref_sj=r[2],
                    ref_polygon=r[3],
                    ref_geopt=r[4],
                    description=r[5],
                )
            )
        return jsonify({"ok": True, "rows": data, "total": total, "limit": limit, "offset": offset})

    except Exception as e:
        logger.exception(f"[{selected_db}] list samples failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@finds_samples_bp.post("/finds-samples/sample/delete/<int:id_sample>")
@require_selected_db
def delete_sample(id_sample: int):
    selected_db = session["selected_db"]
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(delete_sample_sql(), (id_sample,))
        conn.commit()
        logger.info(f"[{selected_db}] sample deleted id_sample={id_sample}")
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] delete sample failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@finds_samples_bp.post("/finds-samples/sample/update/<int:id_sample>")
@require_selected_db
def update_sample(id_sample: int):
    selected_db = session["selected_db"]
    payload = request.get_json(silent=True) or {}

    try:
        ref_sample_type = (payload.get("ref_sample_type") or "").strip().lower()
        ref_sj = int(payload.get("ref_sj"))

        ref_geopt = None  # Geometry and its source measurements are edited separately.

        ref_polygon = (payload.get("ref_polygon") or "").strip() or None
        description = (payload.get("description") or "").strip() or ""

        if not ref_sample_type:
            raise ValueError(ui_t('finds_samples.sample_type_is_required'))

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(
                update_sample_sql(),
                (ref_sample_type, description, ref_sj, ref_geopt, ref_polygon, id_sample),
            )
        conn.commit()
        logger.info(f"[{selected_db}] sample updated id_sample={id_sample}")
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] update sample failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


# -------------------------
# Detail endpoints (QR URL target)
# -------------------------

@finds_samples_bp.get("/finds-samples/find/<int:id_find>")
@require_selected_db
def find_detail(id_find: int):
    selected_db = session["selected_db"]
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(get_find_sql(), (id_find,))
            r = cur.fetchone()
        if not r:
            return Response(ui_t('common.not_found'), status=404)

        if request.args.get("format") == "json":
            return jsonify(
                {
                    "ok": True,
                    "row": {
                        "id_find": id_find,
                        "ref_find_type": r[1],
                        "ref_sj": r[2],
                        "count": r[3],
                        "box": r[4],
                        "ref_polygon": r[5],
                        "ref_geopt": r[6],
                        "description": r[7],
                    },
                }
            )

        return render_template(
            "find_sample_detail.html",
            item_kind=term('entity', 'find'),
            item_id=id_find,
            type_code=r[1],
            type_label=term('find_type', r[1]) if get_ui_language() != 'en' else _humanize_code(r[1]),
            details=(
                (ui_t('common.sus'), r[2], True),
                (ui_t('field.find.count'), r[3], True),
                (ui_t('field.find.box'), r[4], True),
                (ui_t('field.find.polygon'), r[5], False),
                (ui_t('field.geopt.id_pts'), r[6], False),
                (ui_t('common.description'), r[7], False),
            ),
        )
    finally:
        conn.close()


@finds_samples_bp.get("/finds-samples/sample/<int:id_sample>")
@require_selected_db
def sample_detail(id_sample: int):
    selected_db = session["selected_db"]
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(get_sample_sql(), (id_sample,))
            r = cur.fetchone()
        if not r:
            return Response(ui_t('common.not_found'), status=404)

        if request.args.get("format") == "json":
            return jsonify(
                {
                    "ok": True,
                    "row": {
                        "id_sample": id_sample,
                        "ref_sample_type": r[1],
                        "ref_sj": r[2],
                        "ref_polygon": r[3],
                        "ref_geopt": r[4],
                        "description": r[5],
                    },
                }
            )

        return render_template(
            "find_sample_detail.html",
            item_kind=term('entity', 'sample'),
            item_id=id_sample,
            type_code=r[1],
            type_label=term('sample_type', r[1]) if get_ui_language() != 'en' else _humanize_code(r[1]),
            details=(
                (ui_t('common.sus'), r[2], True),
                (ui_t('field.find.polygon'), r[3], False),
                (ui_t('field.geopt.id_pts'), r[4], False),
                (ui_t('common.description'), r[5], False),
            ),
        )
    finally:
        conn.close()


# -------------------------
# Label printing (A6 PDF + QR URL)
# -------------------------

@finds_samples_bp.get("/finds-samples/find/label/<int:id_find>")
@require_selected_db
def print_find_label(id_find: int):
    selected_db = session["selected_db"]
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(get_find_sql(), (id_find,))
            r = cur.fetchone()
        if not r:
            return Response(ui_t('common.not_found'), status=404)
    finally:
        conn.close()

    url = request.url_root.rstrip("/") + url_for("finds_samples.find_detail", id_find=id_find)

    lines = [
        f"{ui_t('common.type')}: {term('find_type', r[1]) if get_ui_language() != 'en' else _humanize_code(r[1])} ({r[1]})",
        f"{ui_t('common.sus')}: {r[2]}",
        f"{ui_t('field.find.count')}: {r[3] if r[3] is not None else '—'}",
        f"{ui_t('field.find.box')}: {r[4] if r[4] is not None else '—'}",
        f"{ui_t('field.find.polygon')}: {r[5] or '—'}",
        f"{ui_t('field.geopt.id_pts')}: {r[6] or '—'}",
    ]
    pdf = make_a6_label_pdf_bytes(title=f"{term('entity', 'find').upper()} {r[0]}", lines=lines, url=url, language=get_ui_language())

    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'inline; filename="find_{id_find}_label_a6.pdf"'},
    )


@finds_samples_bp.get("/finds-samples/sample/label/<int:id_sample>")
@require_selected_db
def print_sample_label(id_sample: int):
    selected_db = session["selected_db"]
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(get_sample_sql(), (id_sample,))
            r = cur.fetchone()
        if not r:
            return Response(ui_t('common.not_found'), status=404)
    finally:
        conn.close()

    url = request.url_root.rstrip("/") + url_for("finds_samples.sample_detail", id_sample=id_sample)

    lines = [
        f"{ui_t('common.type')}: {term('sample_type', r[1]) if get_ui_language() != 'en' else _humanize_code(r[1])} ({r[1]})",
        f"{ui_t('common.sus')}: {r[2]}",
        f"{ui_t('field.find.polygon')}: {r[3] or '—'}",
        f"{ui_t('field.geopt.id_pts')}: {r[4] or '—'}",
    ]
    pdf = make_a6_label_pdf_bytes(title=f"{term('entity', 'sample').upper()} {r[0]}", lines=lines, url=url, language=get_ui_language())

    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'inline; filename="sample_{id_sample}_label_a6.pdf"'},
    )


# -------------------------
# Media uploads (copied style from polygons)
# -------------------------

@finds_samples_bp.post("/finds-samples/find/upload/<media_type>")
@require_selected_db
def upload_find_media(media_type: str):
    selected_db = session["selected_db"]

    if media_type not in MEDIA_TABLES:
        flash(ui_t('media.invalid_type'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))
    if media_type not in SUPPORTED_FINDS_MEDIA:
        flash(ui_t('finds_samples.this_media_type_is_not_supported_for_finds'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    id_find_raw = (request.form.get("id_find") or "").strip()
    if not id_find_raw:
        flash(ui_t('finds_samples.you_must_select_a_find_first'), "warning")
        return redirect(url_for("finds_samples.finds_samples"))

    try:
        id_find = int(id_find_raw)
    except Exception:
        flash(ui_t('finds_samples.invalid_find_id'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    files = request.files.getlist("files")
    if not files:
        flash(ui_t('media.no_files'), "warning")
        return redirect(url_for("finds_samples.finds_samples"))

    # verify find exists
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(find_exists_sql(), (id_find,))
            if not cur.fetchone():
                flash(ui_t('finds_samples.find_arg1_not_found', arg1=id_find), "danger")
                return redirect(url_for("finds_samples.finds_samples"))
    finally:
        conn.close()

    notes = (request.form.get("notes") or "").strip() or None

    if media_type == "photos":
        photo_typ = (request.form.get("photo_typ") or "").strip()
        datum = (request.form.get("datum") or "").strip() or None
        author = (request.form.get("author") or "").strip() or None
    elif media_type == "sketches":
        sketch_typ = (request.form.get("sketch_typ") or "").strip()
        author = (request.form.get("author") or "").strip() or None
        datum = (request.form.get("datum") or "").strip() or None
    else:
        flash(ui_t('finds_samples.unsupported_media_type_for_finds'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    ok, failed = 0, []

    for f in files:
        tmp_path = None
        final_path = None
        thumb_path = None

        try:
            # A) temp store
            tmp_path, _ = storage.save_to_uploads(Config.UPLOAD_FOLDER, f)

            # B) pk + ext validation
            pk_name = storage.make_pk(selected_db, f.filename)
            storage.validate_pk(pk_name)
            ext = pk_name.rsplit(".", 1)[-1].lower()
            validate_extension(ext, ALLOWED_EXT)

            # C) final paths + collision
            media_dir = MEDIA_DIRS[media_type]
            final_path, thumb_path = storage.final_paths(Config.DATA_DIR, selected_db, media_dir, pk_name)
            if os.path.exists(final_path):
                raise ValueError(ui_t('finds_samples.file_already_exists_arg1', arg1=pk_name))

            # D) move into place then MIME validate
            storage.move_into_place(tmp_path, final_path)
            tmp_path = None

            mime = detect_mime(final_path)
            validate_mime(mime, ALLOWED_MIME)
            checksum = sha256_file(final_path)

            # thumb best-effort
            try:
                make_thumbnail(final_path, thumb_path, Config.THUMB_MAX_SIDE)
            except Exception:
                pass

            # E) EXIF for photos only (JPEG/TIFF)
            shoot_dt = gps_lat = gps_lon = gps_alt = None
            exif_json = {}
            if media_type == "photos" and mime in ("image/jpeg", "image/tiff"):
                sdt, la, lo, al, exif = extract_exif(final_path)
                shoot_dt, gps_lat, gps_lon, gps_alt, exif_json = sdt, la, lo, al, exif

            # F) DB insert + link (commit per file)
            conn2 = get_terrain_connection(selected_db)
            cur2 = conn2.cursor()
            try:
                if media_type == "photos":
                    cur2.execute(
                        insert_photo_sql(),
                        (
                            pk_name,
                            photo_typ or "",
                            datum,
                            author,
                            notes,
                            mime,
                            os.path.getsize(final_path),
                            checksum,
                            shoot_dt, gps_lat, gps_lon, gps_alt,
                            Json(exif_json),
                        ),
                    )
                    cur2.execute(link_find_photo_sql(), (id_find, pk_name, id_find, pk_name))

                elif media_type == "sketches":
                    cur2.execute(
                        insert_sketch_sql(),
                        (
                            pk_name,
                            sketch_typ or "",
                            author,
                            datum,
                            notes,
                            mime,
                            os.path.getsize(final_path),
                            checksum,
                        ),
                    )
                    cur2.execute(link_find_sketch_sql(), (id_find, pk_name, id_find, pk_name))

                conn2.commit()
                ok += 1

            except Exception:
                conn2.rollback()
                try:
                    storage.delete_media_files(final_path, thumb_path)
                except Exception:
                    pass
                raise

            finally:
                try:
                    cur2.close()
                except Exception:
                    pass
                try:
                    conn2.close()
                except Exception:
                    pass

        except Exception as e:
            failed.append(f"{f.filename}: {e}")
            logger.warning(f"[{selected_db}] find media upload failed ({media_type}) {f.filename}: {e}")

        finally:
            if tmp_path:
                try:
                    storage.cleanup_upload(tmp_path)
                except Exception:
                    pass

    if failed:
        flash(
            f"Uploaded {ok} file(s), {len(failed)} failed: " + "; ".join(failed),
            "warning" if ok else "danger",
        )
    else:
        flash(ui_t('finds_samples.uploaded_arg1_file_s', arg1=ok), "success")

    logger.info(f"[{selected_db}] find-media upload: id_find={id_find} type={media_type} ok={ok} failed={len(failed)}")
    return redirect(url_for("finds_samples.finds_samples"))


@finds_samples_bp.post("/finds-samples/sample/upload/<media_type>")
@require_selected_db
def upload_sample_media(media_type: str):
    selected_db = session["selected_db"]

    if media_type not in MEDIA_TABLES:
        flash(ui_t('media.invalid_type'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))
    if media_type not in SUPPORTED_SAMPLES_MEDIA:
        flash(ui_t('finds_samples.this_media_type_is_not_supported_for_samples'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    id_sample_raw = (request.form.get("id_sample") or "").strip()
    if not id_sample_raw:
        flash(ui_t('finds_samples.you_must_select_a_sample_first'), "warning")
        return redirect(url_for("finds_samples.finds_samples"))

    try:
        id_sample = int(id_sample_raw)
    except Exception:
        flash(ui_t('finds_samples.invalid_sample_id'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    files = request.files.getlist("files")
    if not files:
        flash(ui_t('media.no_files'), "warning")
        return redirect(url_for("finds_samples.finds_samples"))

    # verify sample exists
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(sample_exists_sql(), (id_sample,))
            if not cur.fetchone():
                flash(ui_t('finds_samples.sample_arg1_not_found', arg1=id_sample), "danger")
                return redirect(url_for("finds_samples.finds_samples"))
    finally:
        conn.close()

    notes = (request.form.get("notes") or "").strip() or None

    if media_type == "photos":
        photo_typ = (request.form.get("photo_typ") or "").strip()
        datum = (request.form.get("datum") or "").strip() or None
        author = (request.form.get("author") or "").strip() or None
    elif media_type == "sketches":
        sketch_typ = (request.form.get("sketch_typ") or "").strip()
        author = (request.form.get("author") or "").strip() or None
        datum = (request.form.get("datum") or "").strip() or None
    else:
        flash(ui_t('finds_samples.unsupported_media_type_for_samples'), "danger")
        return redirect(url_for("finds_samples.finds_samples"))

    ok, failed = 0, []

    for f in files:
        tmp_path = None
        final_path = None
        thumb_path = None

        try:
            tmp_path, _ = storage.save_to_uploads(Config.UPLOAD_FOLDER, f)

            pk_name = storage.make_pk(selected_db, f.filename)
            storage.validate_pk(pk_name)
            ext = pk_name.rsplit(".", 1)[-1].lower()
            validate_extension(ext, ALLOWED_EXT)

            media_dir = MEDIA_DIRS[media_type]
            final_path, thumb_path = storage.final_paths(Config.DATA_DIR, selected_db, media_dir, pk_name)
            if os.path.exists(final_path):
                raise ValueError(ui_t('finds_samples.file_already_exists_arg1', arg1=pk_name))

            storage.move_into_place(tmp_path, final_path)
            tmp_path = None

            mime = detect_mime(final_path)
            validate_mime(mime, ALLOWED_MIME)
            checksum = sha256_file(final_path)

            try:
                make_thumbnail(final_path, thumb_path, Config.THUMB_MAX_SIDE)
            except Exception:
                pass

            shoot_dt = gps_lat = gps_lon = gps_alt = None
            exif_json = {}
            if media_type == "photos" and mime in ("image/jpeg", "image/tiff"):
                sdt, la, lo, al, exif = extract_exif(final_path)
                shoot_dt, gps_lat, gps_lon, gps_alt, exif_json = sdt, la, lo, al, exif

            conn2 = get_terrain_connection(selected_db)
            cur2 = conn2.cursor()
            try:
                if media_type == "photos":
                    cur2.execute(
                        insert_photo_sql(),
                        (
                            pk_name,
                            photo_typ or "",
                            datum,
                            author,
                            notes,
                            mime,
                            os.path.getsize(final_path),
                            checksum,
                            shoot_dt, gps_lat, gps_lon, gps_alt,
                            Json(exif_json),
                        ),
                    )
                    cur2.execute(link_sample_photo_sql(), (id_sample, pk_name, id_sample, pk_name))

                elif media_type == "sketches":
                    cur2.execute(
                        insert_sketch_sql(),
                        (
                            pk_name,
                            sketch_typ or "",
                            author,
                            datum,
                            notes,
                            mime,
                            os.path.getsize(final_path),
                            checksum,
                        ),
                    )
                    cur2.execute(link_sample_sketch_sql(), (id_sample, pk_name, id_sample, pk_name))

                conn2.commit()
                ok += 1

            except Exception:
                conn2.rollback()
                try:
                    storage.delete_media_files(final_path, thumb_path)
                except Exception:
                    pass
                raise

            finally:
                try:
                    cur2.close()
                except Exception:
                    pass
                try:
                    conn2.close()
                except Exception:
                    pass

        except Exception as e:
            failed.append(f"{f.filename}: {e}")
            logger.warning(f"[{selected_db}] sample media upload failed ({media_type}) {f.filename}: {e}")

        finally:
            if tmp_path:
                try:
                    storage.cleanup_upload(tmp_path)
                except Exception:
                    pass

    if failed:
        flash(
            f"Uploaded {ok} file(s), {len(failed)} failed: " + "; ".join(failed),
            "warning" if ok else "danger",
        )
    else:
        flash(ui_t('finds_samples.uploaded_arg1_file_s', arg1=ok), "success")

    logger.info(f"[{selected_db}] sample-media upload: id_sample={id_sample} type={media_type} ok={ok} failed={len(failed)}")
    return redirect(url_for("finds_samples.finds_samples"))
