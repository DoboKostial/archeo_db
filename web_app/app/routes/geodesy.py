# app/routes/geodesy.py

from __future__ import annotations

import csv
import io

from flask import Blueprint, jsonify, render_template, request, flash, redirect, send_file, url_for, session

from app.logger import logger
from app.database import get_terrain_connection
from app.utils.decorators import require_selected_db, float_or_none
from app.utils.storage import read_upload_bytes

from app.queries import (
    find_geopts_srid_sql,
    upsert_geopt_sql,
    list_geopts_sql,
    export_geopts_sql,
    count_geopts_sql,
    geopts_overview_sql,
    delete_geopt_sql,
    update_geopt_sql,
    geojson_geopts_bbox_sql,
    geojson_polygons_bbox_sql,
    geojson_photos_bbox_sql,
    geopts_extent_4326_sql
)
from app.utils.pagination import search_page_args
from app.i18n.web import ui_t

geodesy_bp = Blueprint('geodesy', __name__)

GEOPT_CODES = ('SU', 'FX', 'EP', 'FO', 'NI', 'PF', 'FI', 'PR', 'SP')


# -------------------------
# Helpers (local for now)
# -------------------------

def _read_text_file(file_storage) -> str:
    """
    Read uploaded file as text. Tries UTF-8 first, then CP1250, then Latin-1.
    """
    raw = read_upload_bytes(file_storage)
    for enc in ("utf-8", "cp1250", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def _is_header_row(row: list[str]) -> bool:
    if not row:
        return False
    head = " ".join([c.lower().strip() for c in row])
    return ("id" in head and "x" in head and "y" in head) or ("id_pts" in head)


def _parse_points(text: str) -> list[dict]:
    """
    Accepts:
      - CSV (comma/semicolon)
      - whitespace separated
    Expected columns:
      id_pts, x, y, h, code(optional), notes(optional)

    Returns list of dicts: {id_pts, x, y, h, code, notes}
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    lines = [ln for ln in lines if not ln.startswith("#") and not ln.startswith("//")]

    if not lines:
        return []

    sample = "\n".join(lines[:10])
    delim = None
    if ";" in sample and sample.count(";") >= sample.count(","):
        delim = ";"
    elif "," in sample:
        delim = ","

    rows: list[list[str]] = []
    if delim:
        reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delim)
        for row in reader:
            row = [c.strip() for c in row]
            if row and not all(not c for c in row):
                rows.append(row)
    else:
        for ln in lines:
            rows.append(ln.split())

    if rows and _is_header_row(rows[0]):
        rows = rows[1:]

    pts: list[dict] = []
    for row in rows:
        if len(row) < 4:
            continue

        try:
            id_pts = int(str(row[0]).strip())
        except Exception:
            continue

        # allow comma decimal
        x = float_or_none(str(row[1]).strip().replace(",", "."))
        y = float_or_none(str(row[2]).strip().replace(",", "."))
        h = float_or_none(str(row[3]).strip().replace(",", "."))

        if x is None or y is None or h is None:
            continue

        code = row[4].strip() if len(row) >= 5 and row[4] is not None else None
        notes = row[5].strip() if len(row) >= 6 and row[5] is not None else None

        pts.append(
            dict(
                id_pts=id_pts,
                x=x,
                y=y,
                h=h,
                code=code,
                notes=notes,
            )
        )

    return pts


def _parse_bbox(bbox_str: str):
    """
    bbox is expected in EPSG:4326: 'minx,miny,maxx,maxy' (lon/lat)
    """
    if not bbox_str:
        return None
    parts = [p.strip() for p in bbox_str.split(",")]
    if len(parts) != 4:
        return None
    try:
        minx, miny, maxx, maxy = [float(p) for p in parts]
    except Exception:
        return None
    if minx >= maxx or miny >= maxy:
        return None
    return minx, miny, maxx, maxy


def _optional_int_arg(name: str) -> int | None:
    raw = (request.args.get(name) or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _limit_arg(default: int, maximum: int) -> int:
    raw = (request.args.get("limit") or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    if value < 1:
        return default
    return min(value, maximum)


def _geopt_filter_params() -> tuple:
    q = (request.args.get('q') or '').strip() or None
    q_like = f"%{q}%" if q else None
    id_from_v = _optional_int_arg('id_from')
    id_to_v = _optional_int_arg('id_to')
    return (
        q, q_like, q_like,
        id_from_v, id_from_v,
        id_to_v, id_to_v,
    )


def _get_target_srid(conn) -> int:
    with conn.cursor() as cur:
        cur.execute(find_geopts_srid_sql())
        row = cur.fetchone()
        srid = int(row[0]) if row and row[0] else 0
    return srid


# -------------------------
# Routes
# -------------------------

@geodesy_bp.route('/geodesy', methods=['GET'])
@require_selected_db
def geodesy():
    """
    Page with upload form + Leaflet preview map.
    """
    selected_db = session.get('selected_db')
    conn = get_terrain_connection(selected_db)
    try:
        target_srid = _get_target_srid(conn)
        with conn.cursor() as cur:
            cur.execute(geopts_overview_sql())
            overview_row = cur.fetchone() or (0, None)
    finally:
        conn.close()

    overview = {
        'point_count': int(overview_row[0] or 0),
        'last_point_id': overview_row[1] if len(overview_row) > 1 else None,
    }
    return render_template(
        'geodesy.html',
        selected_db=selected_db,
        target_srid=target_srid,
        codes=GEOPT_CODES,
        overview=overview,
    )


@geodesy_bp.route('/geodesy/upload', methods=['POST'])
@require_selected_db
def upload_geopts():
    """
    Upload CSV/TXT from total station, parse points and upsert them into tab_geopts.
    """
    selected_db = session.get('selected_db')
    file = request.files.get('file')
    source_epsg = (request.form.get('source_epsg') or '').strip()

    if not file:
        flash(ui_t('geodesy.the_file_is_required_csv_txt'), 'danger')
        return redirect(url_for('geodesy.geodesy'))

    conn = get_terrain_connection(selected_db)
    try:
        target_srid = _get_target_srid(conn)
        if target_srid <= 0:
            flash(ui_t('geodesy.project_srid_is_not_set_find_srid_pro_tab_geopts'), 'danger')
            return redirect(url_for('geodesy.geodesy'))

        try:
            src_epsg = int(source_epsg) if source_epsg else int(target_srid)
        except (TypeError, ValueError):
            flash(ui_t('geodesy.source_epsg_must_be_an_integer'), 'danger')
            return redirect(url_for('geodesy.geodesy'))

        text = _read_text_file(file)
        pts = _parse_points(text)

        if not pts:
            flash(ui_t('geodesy.no_valid_points_in_text_file'), 'warning')
            return redirect(url_for('geodesy.geodesy'))

        sql = upsert_geopt_sql()
        upserted = 0

        with conn.cursor() as cur:
            for p in pts:
                # upsert_geopt_sql expects code 3x (CASE uses it 3 times)
                notes = (p.get('notes') or '').strip()
                cur.execute(
                    sql,
                    (
                        p['x'], p['y'], p['h'], src_epsg, target_srid,
                        p['id_pts'], p['h'],
                        p.get('code'), p.get('code'), p.get('code'),
                        notes,
                    ),
                )
                upserted += 1

        conn.commit()
        logger.info(f"[{selected_db}] geodesy upload: upserted={upserted}, source_epsg={src_epsg}, target_srid={target_srid}")
        flash(ui_t('geodesy.import_finished_arg1_points_processed', arg1=upserted), 'success')
        return redirect(url_for('geodesy.geodesy'))

    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] geodesy upload failed: {e}")
        flash(ui_t('geodesy.import_failed_arg1', arg1=e), 'danger')
        return redirect(url_for('geodesy.geodesy'))
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/list', methods=['GET'])
@require_selected_db
def list_geopts():
    """
    JSON list of existing points (for modal table).
    Supports filters: q, id_from, id_to, page, limit
    """
    selected_db = session.get('selected_db')

    filter_params = _geopt_filter_params()
    page, limit, offset = search_page_args(
        request.args.get('page'),
        request.args.get('limit'),
        default_limit=25,
        max_limit=100,
    )
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(count_geopts_sql(), filter_params)
            total = int((cur.fetchone() or (0,))[0] or 0)
            total_pages = max(1, (total + limit - 1) // limit)
            page = min(page, total_pages)
            offset = (page - 1) * limit

            cur.execute(
                list_geopts_sql(),
                filter_params + (limit, offset),
            )
            rows = cur.fetchall()

        data = [
            dict(
                id_pts=r[0],
                x=float(r[1]),
                y=float(r[2]),
                h=float(r[3]),
                code=r[4],
                notes=r[5] if len(r) > 5 else None,
            )
            for r in rows
        ]
        return jsonify({
            "ok": True,
            "rows": data,
            "total": total,
            "page": page,
            "per_page": limit,
            "total_pages": total_pages,
        })

    except Exception as e:
        logger.exception(f"[{selected_db}] geodesy list failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/download', methods=['GET'])
@require_selected_db
def download_geopts():
    """Download all geodetic points matching the modal filters as tab-separated text."""
    selected_db = session.get('selected_db')
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(export_geopts_sql(), _geopt_filter_params())
            rows = cur.fetchall()

        output = io.StringIO()
        writer = csv.writer(output, delimiter='\t', lineterminator='\n')
        writer.writerow(('id_pts', 'x', 'y', 'h', 'code', 'notes'))
        writer.writerows(rows)

        payload = io.BytesIO(output.getvalue().encode('utf-8'))
        logger.info(f"[{selected_db}] geodesy export: points={len(rows)}")
        return send_file(
            payload,
            mimetype='text/plain',
            as_attachment=True,
            download_name=f'{selected_db}_geodesy_points.txt',
            max_age=0,
        )
    except Exception as e:
        logger.exception(f"[{selected_db}] geodesy export failed: {e}")
        flash(ui_t('geodesy.geodesy_export_failed_arg1', arg1=e), 'danger')
        return redirect(url_for('geodesy.geodesy'))
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/delete/<int:id_pts>', methods=['POST'])
@require_selected_db
def delete_geopt(id_pts: int):
    """
    Delete one point by id_pts.
    """
    selected_db = session.get('selected_db')
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(delete_geopt_sql(), (id_pts,))
            deleted = cur.rowcount
        if deleted == 0:
            conn.rollback()
            return jsonify({"ok": False, "error": ui_t('geodesy.point_not_found')}), 404
        conn.commit()
        logger.info(f"[{selected_db}] geodesy delete id_pts={id_pts}")
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] geodesy delete failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/update/<int:id_pts>', methods=['POST'])
@require_selected_db
def update_geopt(id_pts: int):
    """
    Update x,y,h,code,notes for point id_pts.
    Trigger maintains pts_geom.
    """
    selected_db = session.get('selected_db')
    payload = request.get_json(silent=True) or {}

    try:
        x = float(payload.get('x'))
        y = float(payload.get('y'))
        h = float(payload.get('h'))
    except Exception:
        return jsonify({"ok": False, "error": ui_t('geodesy.invalid_x_y_h')}), 400

    code = (payload.get('code') or '').strip()
    notes = (payload.get('notes') or '').strip()

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            # update_geopt_sql uses code 3x
            cur.execute(update_geopt_sql(), (x, y, h, code, code, code, notes, id_pts))
            updated = cur.rowcount
        if updated == 0:
            conn.rollback()
            return jsonify({"ok": False, "error": ui_t('geodesy.point_not_found')}), 404
        conn.commit()
        logger.info(f"[{selected_db}] geodesy update id_pts={id_pts}")
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        logger.exception(f"[{selected_db}] geodesy update failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/geojson', methods=['GET'])
@require_selected_db
def geopts_geojson():
    """
    GeoJSON FeatureCollection of points inside bbox (EPSG:4326).
    Query params:
      bbox=minx,miny,maxx,maxy
      code=SU|FX|...
      q=free text
      id_from, id_to
      limit
    """
    selected_db = session.get('selected_db')
    bbox = _parse_bbox(request.args.get('bbox', ''))
    if not bbox:
        return jsonify({"type": "FeatureCollection", "features": []})

    code = (request.args.get('code') or '').strip().upper() or None
    q = (request.args.get('q') or '').strip() or None
    id_from_v = _optional_int_arg('id_from')
    id_to_v = _optional_int_arg('id_to')
    limit = _limit_arg(default=5000, maximum=20000)
    q_like = f"%{q}%" if q else None

    conn = get_terrain_connection(selected_db)
    try:
        target_srid = _get_target_srid(conn)
        if target_srid <= 0:
            return jsonify({"type": "FeatureCollection", "features": []})

        with conn.cursor() as cur:
            cur.execute(
                geojson_geopts_bbox_sql(),
                (
                    bbox[0], bbox[1], bbox[2], bbox[3],
                    target_srid,
                    code, code,
                    q, q_like, q_like,
                    id_from_v, id_from_v,
                    id_to_v, id_to_v,
                    limit,
                ),
            )
            fc = cur.fetchone()[0]

        return jsonify(fc)

    except Exception as e:
        logger.exception(f"[{selected_db}] geodesy geojson failed: {e}")
        return jsonify({"type": "FeatureCollection", "features": [], "error": str(e)}), 500
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/polygons-geojson', methods=['GET'])
@require_selected_db
def polygons_geojson():
    """
    GeoJSON FeatureCollection of polygon geom_top within bbox (EPSG:4326).
    Query params:
      bbox=minx,miny,maxx,maxy
      limit
    """
    selected_db = session.get('selected_db')
    bbox = _parse_bbox(request.args.get('bbox', ''))
    if not bbox:
        return jsonify({"type": "FeatureCollection", "features": []})

    limit = _limit_arg(default=2000, maximum=10000)

    conn = get_terrain_connection(selected_db)
    try:
        target_srid = _get_target_srid(conn)
        if target_srid <= 0:
            return jsonify({"type": "FeatureCollection", "features": []})

        with conn.cursor() as cur:
            cur.execute(
                geojson_polygons_bbox_sql(),
                (bbox[0], bbox[1], bbox[2], bbox[3], target_srid, limit),
            )
            fc = cur.fetchone()[0]

        return jsonify(fc)

    except Exception as e:
        logger.exception(f"[{selected_db}] geodesy polygons geojson failed: {e}")
        return jsonify({"type": "FeatureCollection", "features": [], "error": str(e)}), 500
    finally:
        conn.close()


@geodesy_bp.route('/geodesy/photos-geojson', methods=['GET'])
@require_selected_db
def photos_geojson():
    """
    GeoJSON FeatureCollection of photo points (gps_lon/gps_lat) inside bbox (EPSG:4326).
    Query params:
      bbox=minx,miny,maxx,maxy
      limit
    """
    selected_db = session.get('selected_db')
    bbox = _parse_bbox(request.args.get('bbox', ''))
    if not bbox:
        return jsonify({"type": "FeatureCollection", "features": []})

    limit = _limit_arg(default=5000, maximum=20000)

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(
                geojson_photos_bbox_sql(),
                (bbox[0], bbox[1], bbox[2], bbox[3], limit),
            )
            fc = cur.fetchone()[0]

        return jsonify(fc)

    except Exception as e:
        logger.exception(f"[{selected_db}] geodesy photos geojson failed: {e}")
        return jsonify({"type": "FeatureCollection", "features": [], "error": str(e)}), 500
    finally:
        conn.close()

# route for adjusting geodesy map preview extent
@geodesy_bp.route('/geodesy/extent', methods=['GET'])
@require_selected_db
def geopts_extent():
    """
    Returns bbox of geodetic points in EPSG:4326:
      { ok: True, bbox: [minx, miny, maxx, maxy] }  or bbox: null if no points
    """
    selected_db = session.get('selected_db')
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(geopts_extent_4326_sql())
            row = cur.fetchone()

        if not row or any(v is None for v in row):
            return jsonify({"ok": True, "bbox": None})

        minx, miny, maxx, maxy = [float(v) for v in row]
        # sanity
        if minx >= maxx or miny >= maxy:
            return jsonify({"ok": True, "bbox": None})

        return jsonify({"ok": True, "bbox": [minx, miny, maxx, maxy]})

    except Exception as e:
        logger.exception(f"[{selected_db}] geodesy extent failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()
