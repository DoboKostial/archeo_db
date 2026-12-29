# app/routes/polygons.py
# logic for archeological polygons

from io import BytesIO
import os
from datetime import date
from psycopg2.extras import Json
import json
import zipfile
import shapefile  # pyshp

from flask import Blueprint, request, render_template, redirect, url_for, flash, session, send_file, jsonify

from config import Config
from app.logger import logger
from app.database import get_terrain_connection
from app.utils.decorators import require_selected_db
from app.utils.geom_utils import process_polygon_upload
from app.utils import storage
from app.utils.validators import validate_extension, validate_mime, sha256_file
from app.utils.images import detect_mime, make_thumbnail, extract_exif

# SQLs from app/queries.py
from app.queries import (
    spatial_polygon_import_sql, spatial_build_sql, spatial_delete_points_sql,
    insert_polygon_manual_sql, delete_bindings_top_sql, delete_bindings_bottom_sql,
    insert_binding_top_sql, insert_binding_bottom_sql,
    srtext_by_srid_sql, get_polygons_list, list_authors_sql, find_geopts_srid_sql, upsert_geopt_sql, 
    polygon_geoms_geojson_sql, find_polygons_srid_sql, polygons_geojson_top_bottom_sql, srtext_by_srid_sql, get_polygon_parent_sql, reparent_children_sql, delete_polygon_sql,
    polygon_exists_sql, insert_photo_sql, insert_sketch_sql, insert_photogram_sql, link_polygon_photo_sql, link_polygon_sketch_sql, link_polygon_photogram_sql,
    polygons_geojson_top_bottom_sql, polygons_hierarchy_sql
)


polygons_bp = Blueprint('polygons', __name__)

# Local mapping for polygon↔media link tables (so we don't touch media_map.py)
from app.utils.media_map import MEDIA_TABLES, LINK_TABLES_POLYGON
from app.i18n.web import ui_t

MEDIA_DIRS = Config.MEDIA_DIRS  # {"photos": "photos", ...}
ALLOWED_EXT = Config.ALLOWED_EXTENSIONS
ALLOWED_MIME = Config.ALLOWED_MIME

ALLOWED_ALLOCATIONS = {
    "physical_separation",
    "research_phase",
    "horizontal_stratigraphy",
    "other",
}


def _json_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def _documented_by_to_dict(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except Exception:
            value = {}
    if not isinstance(value, dict):
        value = {}
    return {
        "photos": [str(v) for v in (value.get("photos") or [])],
        "photograms": [str(v) for v in (value.get("photograms") or [])],
        "sketches": [str(v) for v in (value.get("sketches") or [])],
    }


# ---------- LIST + FORM PAGE ----------
@polygons_bp.route('/polygons', methods=['GET'])
@require_selected_db
def polygons():
    selected_db = session.get('selected_db')
    open_edit_polygon_name = (
        (request.args.get('edit_polygon') or request.args.get('polygon_name') or '').strip()
    )

    # list polygons
    conn = get_terrain_connection(selected_db)
    polys = []
    authors = []
    try:
        with conn.cursor() as cur:
            cur.execute(get_polygons_list())
            polys = [
                {
                    "id": row[0],
                    "name": row[1],
                    "points": row[2],
                    "srid": row[3],
                    "parent": row[4],
                    "allocation_reason": row[5],
                    "has_top": row[6],
                    "has_bottom": row[7],
                    "notes": row[8] or "",
                    "top_ranges": _json_list(row[9]),
                    "bottom_ranges": _json_list(row[10]),
                    "documented_by": _documented_by_to_dict(row[11] if len(row) > 11 else {}),
                    "sj_ids": _json_list(row[12] if len(row) > 12 else None),
                }
                for row in cur.fetchall()
            ]
            cur.execute(list_authors_sql())
            authors = [r[0] for r in cur.fetchall()]
    except Exception as e:
        logger.error(f"[{selected_db}] list polygons error: {e}")
        flash(ui_t('polygons.error_while_loading_polygons_list'), 'danger')
    finally:
        conn.close()

    return render_template(
        'polygons.html',
        polygons=polys,
        selected_db=selected_db,
        authors=authors,
        open_edit_polygon_name=open_edit_polygon_name,
        today_iso=date.today().isoformat(),
    )


# ---------- MANUAL POLYGON CREATE (ID + name + ranges) ----------

def _prep_ranges(arr_from, arr_to):
    """Validate and normalize ranges; returns list[(int from, int to)]."""
    if len(arr_from) != len(arr_to):
        raise ValueError(ui_t('polygons.each_range_row_must_have_both_from_and_to'))
    out = []
    for f, t in zip(arr_from, arr_to):
        f = (f or "").strip()
        t = (t or "").strip()
        if not f and not t:
            continue
        if not f or not t:
            raise ValueError(ui_t('polygons.each_range_row_must_have_both_from_and_to'))
        f_i = int(f); t_i = int(t)
        if f_i > t_i:
            raise ValueError(ui_t('polygons.invalid_range_arg1_arg2', arg1=f_i, arg2=t_i))
        out.append((f_i, t_i))
    return out


# ---------- MANUAL POLYGON CREATE (name + allocation + TOP/BOTTOM ranges) ----------
@polygons_bp.route('/polygons/new-manual', methods=['POST'])
@require_selected_db
def new_polygon_manual():
    selected_db = session.get('selected_db')

    polygon_name = (request.form.get('polygon_name') or '').strip()
    parent_name  = (request.form.get('parent_name') or '').strip()
    allocation   = (request.form.get('allocation_reason') or '').strip()  # ENUM allocation_reason
    notes        = (request.form.get('notes') or '').strip()

    try:
        if not polygon_name:
            raise ValueError(ui_t('polygons.polygon_name_is_required'))
        if not allocation:
            raise ValueError(ui_t('polygons.allocation_reason_is_required'))

        if allocation not in ALLOWED_ALLOCATIONS:
            raise ValueError(ui_t('polygons.invalid_allocation_reason'))

        if parent_name and parent_name == polygon_name:
            raise ValueError(ui_t('polygons.parent_polygon_cannot_be_the_same_as_polygon_name'))

        top_ranges = _prep_ranges(
            request.form.getlist('top_range_from[]'), request.form.getlist('top_range_to[]')
        )
        bottom_ranges = _prep_ranges(
            request.form.getlist('bottom_range_from[]'), request.form.getlist('bottom_range_to[]')
        )
        replace_geometry = request.form.get('replace_geometry') == 'yes'

        conn = get_terrain_connection(selected_db)
        conn.autocommit = False
        try:
            with conn.cursor() as cur:
                # 1) Insert/Upsert polygon metadata
                cur.execute(insert_polygon_manual_sql(), (polygon_name, parent_name, allocation, notes))

                # Replace and rebuild only the sides supplied in this form.
                for side, ranges, delete_sql, insert_sql in (
                    ('top', top_ranges, delete_bindings_top_sql(), insert_binding_top_sql()),
                    ('bottom', bottom_ranges, delete_bindings_bottom_sql(), insert_binding_bottom_sql()),
                ):
                    if not ranges:
                        continue
                    cur.execute(delete_sql, (polygon_name,))
                    for start, end in ranges:
                        cur.execute(insert_sql, (polygon_name, start, end))
                    cur.execute(spatial_polygon_import_sql(side), (polygon_name, side, polygon_name))
                    geometry_id = cur.fetchone()[0]
                    cur.execute(spatial_delete_points_sql(), (geometry_id,))
                    cur.execute(spatial_build_sql(), (geometry_id, replace_geometry))

            conn.commit()
            result = ui_t("common.saved_rebuilt_state") if top_ranges or bottom_ranges else ui_t("common.saved_state")
            flash(ui_t('polygons.polygon_arg1_arg2', arg1=polygon_name, arg2=result), 'success')
            logger.info(f'[{selected_db}] polygon "{polygon_name}" {result}.')
        except Exception as e:
            conn.rollback()
            logger.error(f'[{selected_db}] manual polygon create error: {e}')
            flash(ui_t('polygons.error_while_saving_polygon_arg1', arg1=e), 'danger')
        finally:
            try:
                conn.close()
            except Exception:
                pass

    except ValueError as ve:
        flash(str(ve), 'warning')
    except Exception as e:
        flash(ui_t('polygons.unexpected_error_arg1', arg1=e), 'danger')

    return redirect(url_for('polygons.polygons'))


@polygons_bp.route('/polygons/edit', methods=['POST'])
@require_selected_db
def edit_polygon():
    selected_db = session.get('selected_db')

    polygon_name = (request.form.get('polygon_name') or '').strip()
    parent_name = (request.form.get('parent_name') or '').strip()
    allocation = (request.form.get('allocation_reason') or '').strip()
    notes = (request.form.get('notes') or '').strip()

    try:
        if not polygon_name:
            raise ValueError(ui_t('polygons.polygon_name_is_required'))
        if allocation not in ALLOWED_ALLOCATIONS:
            raise ValueError(ui_t('polygons.invalid_allocation_reason'))
        if parent_name and parent_name == polygon_name:
            raise ValueError(ui_t('polygons.parent_polygon_cannot_be_the_same_as_polygon_name'))

        conn = get_terrain_connection(selected_db)
        conn.autocommit = False
        try:
            with conn.cursor() as cur:
                cur.execute(polygon_exists_sql(), (polygon_name,))
                if not cur.fetchone():
                    raise ValueError(ui_t('polygons.polygon_arg1_not_found', arg1=polygon_name))

                cur.execute(insert_polygon_manual_sql(), (polygon_name, parent_name, allocation, notes))


            conn.commit()
            flash(ui_t('polygons.polygon_arg1_updated', arg1=polygon_name), 'success')
            logger.info(f'[{selected_db}] polygon "{polygon_name}" metadata saved.')
            return redirect(url_for('polygons.polygons'))
        except Exception as e:
            conn.rollback()
            logger.error(f'[{selected_db}] polygon edit error: {e}')
            flash(ui_t('polygons.error_while_editing_polygon_arg1', arg1=e), 'danger')
        finally:
            try:
                conn.close()
            except Exception:
                pass

    except ValueError as ve:
        flash(str(ve), 'warning')
    except Exception as e:
        flash(ui_t('polygons.unexpected_error_arg1', arg1=e), 'danger')

    return redirect(url_for('polygons.polygons', edit_polygon=polygon_name))



# ---------- TXT/CSV UPLOAD (geopts + bindings + rebuild) ----------
@polygons_bp.route('/upload-polygons', methods=['POST'])
@require_selected_db
def upload_polygons():
    selected_db = session.get('selected_db')

    file = request.files.get('file')
    epsg = request.form.get('epsg')
    side = (request.form.get('side') or '').strip().lower()  # 'top' | 'bottom'

    parent_name = (request.form.get('parent_name') or '').strip()
    allocation  = (request.form.get('allocation_reason') or '').strip()
    notes       = (request.form.get('notes') or '').strip()

    if not file or not epsg or side not in {"top", "bottom"}:
        flash(ui_t('polygons.you_must_select_a_file_epsg_and_side_top_bottom'), 'danger')
        return redirect(url_for('polygons.polygons'))

    if allocation not in ALLOWED_ALLOCATIONS:
        flash(ui_t('polygons.invalid_allocation_reason'), 'warning')
        return redirect(url_for('polygons.polygons'))

    epsg_code = int(epsg)

    conn = get_terrain_connection(selected_db)
    conn.autocommit = False

    try:
        # Parse file -> per polygon: points + consecutive ranges based on id_pts
        # { polygon_name: {"points": [(id_pts,x,y,h,code),...], "ranges":[(from,to),...] } }
        parsed = process_polygon_upload(file)

        if not parsed:
            flash(ui_t('polygons.no_valid_rows_found_in_file'), 'warning')
            return redirect(url_for('polygons.polygons'))

        with conn.cursor() as cur:
            # Determine project SRID from tab_geopts.pts_geom typmod (after set_project_srid)
            cur.execute(find_geopts_srid_sql())
            target_srid = (cur.fetchone() or [None])[0]
            if not target_srid or int(target_srid) <= 0:
                # fallback: if typmod SRID is still unknown, we will just "assign" source coords
                target_srid = epsg_code

            # Choose binding SQL by side
            if side == "top":
                delete_bindings_sql = delete_bindings_top_sql()
                insert_binding_sql = insert_binding_top_sql()
            else:
                delete_bindings_sql = delete_bindings_bottom_sql()
                insert_binding_sql = insert_binding_bottom_sql()

            polygons_done = 0
            points_done = 0
            ranges_done = 0

            for polygon_name, data in parsed.items():
                points = data["points"]
                ranges = data["ranges"]

                if not polygon_name:
                    continue

                # Upsert polygon metadata (allocation is required by DDL)
                cur.execute(insert_polygon_manual_sql(), (polygon_name, parent_name, allocation, notes))

                # Upsert points into tab_geopts (transform XY from source EPSG to target SRID)
                for (id_pts, x, y, h, code) in points:
                    cur.execute(
                        upsert_geopt_sql(),
                        (x, y, h, epsg_code, int(target_srid), id_pts, h, code, code, code, None)
                    )
                    points_done += 1


                # Replace bindings for given side (idempotent)
                cur.execute(delete_bindings_sql, (polygon_name,))
                for f_i, t_i in ranges:
                    cur.execute(insert_binding_sql, (polygon_name, f_i, t_i))
                    ranges_done += 1

                # Rebuild only the imported side, with explicit consent for existing edits.
                cur.execute(spatial_polygon_import_sql(side), (polygon_name, side, polygon_name))
                geometry_id = cur.fetchone()[0]
                cur.execute(spatial_delete_points_sql(), (geometry_id,))
                cur.execute(spatial_build_sql(), (geometry_id, request.form.get('replace_geometry') == 'yes'))
                polygons_done += 1

        conn.commit()
        logger.info(
            f"[{selected_db}] upload-polygons: polygons={polygons_done}, points={points_done}, "
            f"ranges={ranges_done}, source_epsg={epsg_code}, side={side}, target_srid={target_srid}"
        )
        flash(ui_t('polygons.uploaded_arg1_polygon_s_inserted_updated_arg2_point_s', arg1=polygons_done, arg2=points_done), 'success')

    except Exception as e:
        conn.rollback()
        logger.error(f"[{selected_db}] polygon upload error: {e}")
        flash(ui_t('polygons.error_while_uploading_polygons_arg1', arg1=str(e)), 'danger')
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return redirect(url_for('polygons.polygons'))



# making GeoJSON for export to Leaflet (showing geometry in modal window)
#    mode:
#      - all:        returns {top:[{name,geojson}], bottom:[...]}
#      - one:        returns {name, top:geojson|null, bottom:geojson|null}
#      - hierarchy:  returns {nodes:[{name,parent}]}
#
#    Backward-friendly:
#      If mode is missing and name is provided -> behaves like mode=one.
#      If mode is missing and nothing provided -> behaves like mode=all.

@polygons_bp.route('/polygons/geojson', methods=['GET'])
@require_selected_db
def polygons_geojson():
    selected_db = session.get('selected_db')

    mode = (request.args.get('mode') or '').strip().lower()
    name = (request.args.get('name') or request.args.get('polygon_name') or '').strip()

    # Backward-friendly defaults
    if not mode:
        mode = 'one' if name else 'all'

    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            if mode == 'hierarchy':
                cur.execute(polygons_hierarchy_sql())
                nodes = [{"name": r[0], "parent": r[1]} for r in cur.fetchall()]
                return jsonify({"nodes": nodes})

            if mode == 'one':
                if not name:
                    return jsonify({"error": ui_t('polygons.missing_name')}), 400

                cur.execute("""
                    SELECT
                      polygon_name,
                      CASE WHEN geom_top IS NOT NULL THEN ST_AsGeoJSON(geom_top) ELSE NULL END AS top_gj,
                      CASE WHEN geom_bottom IS NOT NULL THEN ST_AsGeoJSON(geom_bottom) ELSE NULL END AS bottom_gj
                    FROM tab_polygons
                    WHERE polygon_name = %s
                """, (name,))
                row = cur.fetchone()
                if not row:
                    return jsonify({"error": ui_t('polygons.polygon_not_found_arg1', arg1=name)}), 404

                top = json.loads(row[1]) if row[1] else None
                bottom = json.loads(row[2]) if row[2] else None
                return jsonify({"name": row[0], "top": top, "bottom": bottom})

            # mode == 'all'
            cur.execute(polygons_geojson_top_bottom_sql())
            top_list = []
            bottom_list = []
            for polygon_name, top_gj, bottom_gj in cur.fetchall():
                if top_gj:
                    top_list.append({"name": polygon_name, "geojson": json.loads(top_gj)})
                if bottom_gj:
                    bottom_list.append({"name": polygon_name, "geojson": json.loads(bottom_gj)})

            return jsonify({"top": top_list, "bottom": bottom_list})

    except Exception as e:
        logger.error(f"[{selected_db}] /polygons/geojson error: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        try:
            conn.close()
        except Exception:
            pass


@polygons_bp.route('/polygons/delete', methods=['POST'])
@require_selected_db
def delete_polygon():
    selected_db = session.get('selected_db')
    polygon_name = (request.form.get('polygon_name') or '').strip()

    if not polygon_name:
        flash(ui_t('polygons.missing_polygon_name'), "warning")
        return redirect(url_for('polygons.polygons'))

    conn = get_terrain_connection(selected_db)
    conn.autocommit = False

    try:
        with conn.cursor() as cur:
            # 1) read parent of the polygon we are deleting
            cur.execute(get_polygon_parent_sql(), (polygon_name,))
            row = cur.fetchone()
            if not row:
                flash(ui_t('polygons.polygon_arg1_not_found', arg1=polygon_name), "warning")
                conn.rollback()
                return redirect(url_for('polygons.polygons'))

            parent_of_deleted = row[0]  # may be NULL

            # 2) re-parent direct children to the deleted polygon's parent (or NULL)
            cur.execute(reparent_children_sql(), (parent_of_deleted, polygon_name))

            # 3) delete polygon (bindings will cascade)
            cur.execute(delete_polygon_sql(), (polygon_name,))

        conn.commit()
        flash(ui_t('polygons.polygon_arg1_deleted_children_were_re_linked_to_its_parent', arg1=polygon_name), "success")
        logger.info(
            f'[{selected_db}] polygon "{polygon_name}" deleted; children reparented to {parent_of_deleted!r}'
        )

    except Exception as e:
        conn.rollback()
        logger.error(f'[{selected_db}] polygon delete error: {e}')
        flash(ui_t('polygons.error_while_deleting_polygon_arg1', arg1=e), "danger")
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return redirect(url_for('polygons.polygons'))




# ---------- REBUILD ALL POLYGONS GEOMETRY ----------
@polygons_bp.route('/polygons/rebuild-all', methods=['POST'])
@require_selected_db
def rebuild_all_polygons():
    flash(ui_t('polygons.use_rebuild_geometry_all_in_the_listing_and_confirm_replacing'), 'warning')
    return redirect(url_for('polygons.polygons'))


# ---------- SHP EXPORT ----------
@polygons_bp.route('/download-polygons')
@require_selected_db
def download_polygons():
    selected_db = session.get('selected_db')
    conn = get_terrain_connection(selected_db)

    try:
        with conn.cursor() as cur:
            cur.execute(find_polygons_srid_sql())
            srid_row = cur.fetchone()
            srid = srid_row[0] if srid_row else None

            prj_wkt = ''
            if srid:
                cur.execute(srtext_by_srid_sql(), (srid,))
                prj_wkt = (cur.fetchone() or [''])[0] or ''

            cur.execute(polygons_geojson_top_bottom_sql())
            results = cur.fetchall()  # (name, top_gj, bottom_gj)

        # Build SHP in-memory
        shp_io = BytesIO()
        shx_io = BytesIO()
        dbf_io = BytesIO()

        
        with shapefile.Writer(shp=shp_io, shx=shx_io, dbf=dbf_io, shapeType=shapefile.POLYGON) as shp:
            shp.field('name', 'C', size=254)
            shp.field('side', 'C', size=10)  # 'top' | 'bottom'

            for name, top_gj, bottom_gj in results:
                # helper to write one geojson polygon/multipolygon
                def _write_geojson(gj_str, side):
                    if not gj_str:
                        return
                    gj = json.loads(gj_str)
                    gtype = gj.get('type')

                    if gtype == 'Polygon':
                        polys = [gj['coordinates']]
                    elif gtype == 'MultiPolygon':
                        polys = gj['coordinates']
                    else:
                        return

                    for rings in polys:
                        parts = []
                        for ring in rings:
                            pts = [(float(x), float(y)) for x, y in ring]
                            parts.append(pts)
                        shp.poly(parts)
                        shp.record(name, side)

                _write_geojson(top_gj, 'top')
                _write_geojson(bottom_gj, 'bottom')

        # Zip outputs (+ .prj)
        zip_io = BytesIO()
        with zipfile.ZipFile(zip_io, 'w') as zipf:
            base = f"{selected_db}_polygons"
            zipf.writestr(f"{base}.shp", shp_io.getvalue())
            zipf.writestr(f"{base}.shx", shx_io.getvalue())
            zipf.writestr(f"{base}.dbf", dbf_io.getvalue())
            if prj_wkt:
                zipf.writestr(f"{base}.prj", prj_wkt)

        zip_io.seek(0)
        return send_file(
            zip_io,
            mimetype='application/zip',
            download_name=f"{selected_db}_polygons.zip",
            as_attachment=True
        )

    except Exception as e:
        logger.error(f"[{selected_db}] SHP export error: {e}")
        flash(ui_t('polygons.error_while_generating_shp_arg1', arg1=str(e)), 'danger')
        return redirect(url_for('polygons.polygons'))
    finally:
        try:
            conn.close()
        except Exception:
            pass

# ---------- GRAPHIC MEDIA FOR POLYGONS ----------

@polygons_bp.post("/polygons/upload/<media_type>")
@require_selected_db
def upload_polygon_media(media_type):
    selected_db = session["selected_db"]

    # 1) validate media_type
    if media_type not in MEDIA_TABLES:
        flash(ui_t('media.invalid_type'), "danger")
        return redirect(url_for("polygons.polygons"))
    if media_type not in LINK_TABLES_POLYGON:
        flash(ui_t('polygons.this_media_type_is_not_supported_for_polygons'), "danger")
        return redirect(url_for("polygons.polygons"))

    # 2) polygon_name (TEXT PK)
    polygon_name = (request.form.get("polygon_name") or "").strip()
    if not polygon_name:
        flash(ui_t('polygons.you_must_select_a_polygon_first'), "warning")
        return redirect(url_for("polygons.polygons"))

    # 3) files input (name="files" multiple)
    files = request.files.getlist("files")
    if not files:
        flash(ui_t('media.no_files'), "warning")
        return redirect(url_for("polygons.polygons"))

    # 4) verify polygon exists
    conn = get_terrain_connection(selected_db)
    try:
        with conn.cursor() as cur:
            cur.execute(polygon_exists_sql(), (polygon_name,))
            if not cur.fetchone():
                flash(ui_t('polygons.polygon_arg1_not_found', arg1=polygon_name), "danger")
                return redirect(url_for("polygons.polygons"))
    finally:
        try:
            conn.close()
        except Exception:
            pass

    # 5) metadata from form (compatible with existing INSERT SQLs)
    notes = (request.form.get("notes") or "").strip() or None

    # read once (same for all uploaded files in this submit)
    if media_type == "photos":
        photo_typ = (request.form.get("photo_typ") or "").strip()
        datum = (request.form.get("datum") or "").strip() or None  # YYYY-MM-DD
        author = (request.form.get("author") or "").strip() or None
    elif media_type == "sketches":
        sketch_typ = (request.form.get("sketch_typ") or "").strip()
        author = (request.form.get("author") or "").strip() or None
        datum = (request.form.get("datum") or "").strip() or None
    else:  # photograms
        photogram_typ = (request.form.get("photogram_typ") or "").strip()
        author = (request.form.get("author") or "").strip() or None
        datum = (request.form.get("datum") or "").strip()
        if not datum:
            flash(ui_t('polygons.photogram_date_is_required'), "warning")
            return redirect(url_for("polygons.polygons"))
        ref_sketch = (request.form.get("ref_sketch") or "").strip() or None
        ref_photo_from = (request.form.get("ref_photo_from") or "").strip() or None
        ref_photo_to = (request.form.get("ref_photo_to") or "").strip() or None


    ok, failed = 0, []

    for f in files:
        tmp_path = None
        final_path = None
        thumb_path = None

        try:
            # A) temp store
            tmp_path, tmp_size = storage.save_to_uploads(Config.UPLOAD_FOLDER, f)

            # B) pk + ext validation
            pk_name = storage.make_pk(selected_db, f.filename)
            storage.validate_pk(pk_name)
            ext = pk_name.rsplit(".", 1)[-1].lower()
            validate_extension(ext, Config.ALLOWED_EXTENSIONS)

            # C) final paths + collision
            media_dir = Config.MEDIA_DIRS[media_type]
            final_path, thumb_path = storage.final_paths(Config.DATA_DIR, selected_db, media_dir, pk_name)
            if os.path.exists(final_path):
                raise ValueError(ui_t('finds_samples.file_already_exists_arg1', arg1=pk_name))

            # D) move into place then MIME validate
            storage.move_into_place(tmp_path, final_path)
            tmp_path = None

            mime = detect_mime(final_path)
            validate_mime(mime, Config.ALLOWED_MIME)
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
                        )
                    )
                    cur2.execute(link_polygon_photo_sql(), (polygon_name, pk_name))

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
                        )
                    )
                    cur2.execute(link_polygon_sketch_sql(), (polygon_name, pk_name))

                else:  # photograms
                    cur2.execute(
                        insert_photogram_sql(),
                        (
                            pk_name,
                            photogram_typ or "",
                            datum,
                            ref_sketch,          # ref_sketch
                            notes,               # notes
                            mime,                # mime_type
                            os.path.getsize(final_path),
                            checksum,
                            ref_photo_from,      # ref_photo_from
                            ref_photo_to,        # ref_photo_to
                            author,
                        )
                    )
                    cur2.execute(link_polygon_photogram_sql(), (polygon_name, pk_name))

                conn2.commit()
                ok += 1

            except Exception:
                conn2.rollback()
                # cleanup FS garbage if DB fails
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
            logger.warning(f"[{selected_db}] polygon media upload failed ({media_type}) {f.filename}: {e}")

        finally:
            if tmp_path:
                try:
                    storage.cleanup_upload(tmp_path)
                except Exception:
                    pass

    if failed:
        flash(
            f"Uploaded {ok} file(s), {len(failed)} failed: " + "; ".join(failed),
            "warning" if ok else "danger"
        )
    else:
        flash(ui_t('finds_samples.uploaded_arg1_file_s', arg1=ok), "success")

    logger.info(f"[{selected_db}] polygon-media upload: polygon={polygon_name} type={media_type} ok={ok} failed={len(failed)}")
    return redirect(url_for("polygons.polygons"))
