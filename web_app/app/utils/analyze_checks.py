from __future__ import annotations

from collections import OrderedDict
from typing import Any

from flask import url_for

from app.database import get_terrain_connection
from app.logger import logger
from app.i18n.web import ui_t
from app.queries import (
    rule_geopts_outside_srid_envelope_sql,
    rule_objects_without_su_sql,
    rule_orphan_drawings_sql,
    rule_orphan_photograms_sql,
    rule_orphan_photos_sql,
    rule_orphan_sketches_sql,
    rule_polygons_bottom_outside_top_sql,
    rule_polygons_missing_edges_sql,
    rule_polygons_missing_geopts_sql,
    rule_polygons_overlap_same_row_sql,
    rule_polygons_without_su_sql,
    rule_sections_without_any_documentation_sql,
    rule_sections_without_su_sql,
    rule_su_unknown_excav_extent_sql,
    rule_negatives_without_fills_sql,
    rule_deposits_missing_attributes_sql,
    rule_negatives_missing_attributes_sql,
    rule_structures_missing_attributes_sql,
    rule_su_without_any_documentation_sql,
    rule_su_without_plan_or_vertical_sql,
    rule_su_without_polygon_sql,
    rule_su_without_relation_sql,
)


def _link(kind: str, value: Any) -> str | None:
    if value is None or value == "":
        return None

    if kind == "polygon":
        return url_for("polygons.polygons", edit_polygon=value)
    if kind == "su":
        return url_for("su.add_su", edit_su=value)
    if kind == "object":
        return url_for("archeo_objects.objects", edit_object=value)
    if kind == "section":
        return url_for("sections.sections", edit_section=value)
    if kind == "photo":
        return url_for("photos.photos", edit_photo=value)
    if kind == "photogram":
        return url_for("photograms.photograms", edit_photogram=value)
    if kind == "sketch":
        return url_for("sketches.sketches", edit_sketch=value)
    if kind == "drawing":
        return url_for("drawings.drawings", edit_drawing=value)
    if kind == "geopt":
        return url_for("geodesy.geodesy", edit_geopt=value)

    return None


def _format_value(value: Any) -> str:
    if isinstance(value, bool):
        return ui_t("common.yes") if value else ui_t("common.no")
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    if value is None or value == "":
        return "—"
    return str(value)


def _sql_for_exists(sql: str) -> str:
    return sql.strip().rstrip(";")


Rule = dict[str, Any]


RULES: list[Rule] = [
    {
        "category": "Polygons",
        "code": "POLY_NO_SU",
        "title": "Polygons without linked SUs",
        "sql": rule_polygons_without_su_sql,
        "columns": [("polygon_name", "Polygon")],
        "links": [("polygon", "polygon_name", "Edit polygon")],
        "module": "polygons.polygons",
    },
    {
        "category": "Polygons",
        "code": "POLY_OVERLAP",
        "title": "Same-level polygons overlap",
        "sql": rule_polygons_overlap_same_row_sql,
        "columns": [("side", "Side"), ("polygon_a", "Polygon A"), ("polygon_b", "Polygon B")],
        "links": [("polygon", "polygon_a", "Edit polygon A"), ("polygon", "polygon_b", "Edit polygon B")],
        "module": "polygons.polygons",
    },
    {
        "category": "Polygons",
        "code": "POLY_MISSING_EDGES",
        "title": "Polygons missing TOP/BOTTOM edge geometry",
        "sql": rule_polygons_missing_edges_sql,
        "columns": [
            ("polygon_name", "Polygon"),
            ("has_top_binding", "TOP range"),
            ("has_top_geom", "TOP geom"),
            ("has_bottom_binding", "BOTTOM range"),
            ("has_bottom_geom", "BOTTOM geom"),
        ],
        "links": [("polygon", "polygon_name", "Edit polygon")],
        "module": "polygons.polygons",
    },
    {
        "category": "Polygons",
        "code": "POLY_BOTTOM_OUTSIDE_TOP",
        "title": "Polygon BOTTOM edge lies outside TOP edge",
        "sql": rule_polygons_bottom_outside_top_sql,
        "columns": [("polygon_name", "Polygon"), ("outside_area", "Outside area")],
        "links": [("polygon", "polygon_name", "Edit polygon")],
        "module": "polygons.polygons",
    },
    {
        "category": "Polygons",
        "code": "POLY_MISSING_GEOPTS",
        "title": "Polygon ranges reference missing geodetic points",
        "sql": rule_polygons_missing_geopts_sql,
        "columns": [("polygon_name", "Polygon"), ("side", "Side"), ("missing_geopt_ids", "Missing points")],
        "links": [("polygon", "polygon_name", "Edit polygon")],
        "module": "polygons.polygons",
    },
    {
        "category": "Stratigraphic Units",
        "code": "SU_NO_DOC",
        "title": "SUs without any graphic documentation",
        "sql": rule_su_without_any_documentation_sql,
        "columns": [("id_sj", "SU")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "NEG_NO_FILLS",
        "title": "Negative SUs without recorded fills - please check",
        "severity": "warning",
        "sql": rule_negatives_without_fills_sql,
        "columns": [("id_sj", "SU")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "DEPOSIT_MISSING_ATTRIBUTES",
        "title": "Deposits with missing attributes",
        "severity": "warning",
        "sql": rule_deposits_missing_attributes_sql,
        "columns": [("id_sj", "SU"), ("missing_attributes", "Missing attributes")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "NEGATIVE_MISSING_ATTRIBUTES",
        "title": "Negatives with missing attributes",
        "severity": "warning",
        "sql": rule_negatives_missing_attributes_sql,
        "columns": [("id_sj", "SU"), ("missing_attributes", "Missing attributes")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "STRUCTURE_MISSING_ATTRIBUTES",
        "title": "Structures with missing attributes",
        "severity": "warning",
        "sql": rule_structures_missing_attributes_sql,
        "columns": [("id_sj", "SU"), ("missing_attributes", "Missing attributes")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "SU_UNKNOWN_EXCAV_EXTENT",
        "title": "SUs with unknown excavation extent",
        "sql": rule_su_unknown_excav_extent_sql,
        "columns": [("id_sj", "SU")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "SU_NO_PLAN_OR_VERTICAL",
        "title": "SUs without plan or vertical documentation (NO/NO)",
        "sql": rule_su_without_plan_or_vertical_sql,
        "columns": [("id_sj", "SU"), ("docu_plan", "Plan"), ("docu_vertical", "Vertical")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "SU_NO_REL",
        "title": "SUs without any stratigraphic relation",
        "sql": rule_su_without_relation_sql,
        "columns": [("id_sj", "SU")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Stratigraphic Units",
        "code": "SU_NO_POLYGON",
        "title": "SUs without linked polygon",
        "sql": rule_su_without_polygon_sql,
        "columns": [("id_sj", "SU")],
        "links": [("su", "id_sj", "Edit SU")],
        "module": "su.add_su",
    },
    {
        "category": "Objects",
        "code": "OBJ_NO_SU",
        "title": "Objects without linked SUs",
        "sql": rule_objects_without_su_sql,
        "columns": [("id_object", "Object")],
        "links": [("object", "id_object", "Edit object")],
        "module": "archeo_objects.objects",
    },
    {
        "category": "Sections",
        "code": "SEC_NO_SU",
        "title": "Sections without linked SUs",
        "sql": rule_sections_without_su_sql,
        "columns": [("id_section", "Section")],
        "links": [("section", "id_section", "Edit section")],
        "module": "sections.sections",
    },
    {
        "category": "Sections",
        "code": "SEC_NO_DOC",
        "title": "Sections without any graphic documentation",
        "sql": rule_sections_without_any_documentation_sql,
        "columns": [("id_section", "Section")],
        "links": [("section", "id_section", "Edit section")],
        "module": "sections.sections",
    },
    {
        "category": "Graphic Documentation",
        "code": "ORPH_PHOTO",
        "title": "Orphan photos",
        "sql": rule_orphan_photos_sql,
        "columns": [("id_photo", "Photo")],
        "links": [("photo", "id_photo", "Edit photo")],
        "module": "photos.photos",
    },
    {
        "category": "Graphic Documentation",
        "code": "ORPH_PHOTOGRAM",
        "title": "Orphan photograms",
        "sql": rule_orphan_photograms_sql,
        "columns": [("id_photogram", "Photogram")],
        "links": [("photogram", "id_photogram", "Edit photogram")],
        "module": "photograms.photograms",
    },
    {
        "category": "Graphic Documentation",
        "code": "ORPH_SKETCH",
        "title": "Orphan sketches",
        "sql": rule_orphan_sketches_sql,
        "columns": [("id_sketch", "Sketch")],
        "links": [("sketch", "id_sketch", "Edit sketch")],
        "module": "sketches.sketches",
    },
    {
        "category": "Graphic Documentation",
        "code": "ORPH_DRAWING",
        "title": "Orphan drawings",
        "sql": rule_orphan_drawings_sql,
        "columns": [("id_drawing", "Drawing")],
        "links": [("drawing", "id_drawing", "Edit drawing")],
        "module": "drawings.drawings",
    },
    {
        "category": "Geodesy",
        "code": "GEOPT_OUTSIDE_ENVELOPE",
        "title": "Geodetic points outside SRID envelope",
        "sql": rule_geopts_outside_srid_envelope_sql,
        "columns": [
            ("id_pts", "Point"),
            ("x", "X"),
            ("y", "Y"),
            ("h", "H"),
            ("srid", "SRID"),
            ("reason", "Reason"),
        ],
        "links": [("geopt", "id_pts", "Edit point")],
        "module": "geodesy.geodesy",
    },
]
_RULE_LABELS = {
    'BOTTOM geom': 'analyze.bottom_geom',
    'BOTTOM range': 'analyze.bottom_range',
    'Deposits with missing attributes': 'analyze.deposits_with_missing_attributes',
    'Drawing': 'field.drawing.id',
    'Edit SU': 'su.edit',
    'Edit drawing': 'analyze.edit_drawing',
    'Edit object': 'object.edit_object',
    'Edit photo': 'media.edit_photo',
    'Edit photogram': 'media.edit_photogram',
    'Edit point': 'geodesy.edit_point',
    'Edit polygon': 'polygons.edit_polygon',
    'Edit polygon A': 'analyze.edit_polygon_a',
    'Edit polygon B': 'analyze.edit_polygon_b',
    'Edit section': 'sections.edit_section',
    'Edit sketch': 'media.edit_sketch',
    'Geodesy': 'analyze.geodesy',
    'Geodetic points outside SRID envelope': 'analyze.geodetic_points_outside_srid_envelope',
    'Graphic Documentation': 'analyze.graphic_documentation',
    'H': 'analyze.h',
    'Missing attributes': 'analyze.missing_attributes',
    'Missing points': 'analyze.missing_points',
    'Negative SUs without recorded fills - please check': 'analyze.negative_sus_without_recorded_fills_please_check',
    'Negatives with missing attributes': 'analyze.negatives_with_missing_attributes',
    'Object': 'field.object.id',
    'Objects': 'harrismatrix.objects',
    'Objects without linked SUs': 'analyze.objects_without_linked_sus',
    'Open module': 'analyze.open_module',
    'Orphan drawings': 'analyze.orphan_drawings',
    'Orphan photograms': 'analyze.orphan_photograms',
    'Orphan photos': 'analyze.orphan_photos',
    'Orphan sketches': 'analyze.orphan_sketches',
    'Outside area': 'analyze.outside_area',
    'Photo': 'field.photo.id',
    'Photogram': 'field.photogram.id',
    'Plan': 'analyze.plan',
    'Point': 'analyze.point',
    'Polygon': 'field.sample.polygon',
    'Polygon A': 'analyze.polygon_a',
    'Polygon B': 'analyze.polygon_b',
    'Polygon BOTTOM edge lies outside TOP edge': 'analyze.polygon_bottom_edge_lies_outside_top_edge',
    'Polygon ranges reference missing geodetic points': 'analyze.polygon_ranges_reference_missing_geodetic_points',
    'Polygons': 'common.polygons',
    'Polygons missing TOP/BOTTOM edge geometry': 'analyze.polygons_missing_top_bottom_edge_geometry',
    'Polygons without linked SUs': 'analyze.polygons_without_linked_sus',
    'Reason': 'analyze.reason',
    'SRID': 'field.section.srid',
    'SU': 'common.su',
    'SUs with unknown excavation extent': 'analyze.sus_with_unknown_excavation_extent',
    'SUs without any graphic documentation': 'analyze.sus_without_any_graphic_documentation',
    'SUs without any stratigraphic relation': 'analyze.sus_without_any_stratigraphic_relation',
    'SUs without linked polygon': 'analyze.sus_without_linked_polygon',
    'SUs without plan or vertical documentation (NO/NO)': 'analyze.sus_without_plan_or_vertical_documentation_no_no',
    'Same-level polygons overlap': 'analyze.same_level_polygons_overlap',
    'Section': 'field.section.id',
    'Sections': 'common.sections',
    'Sections without any graphic documentation': 'analyze.sections_without_any_graphic_documentation',
    'Sections without linked SUs': 'analyze.sections_without_linked_sus',
    'Side': 'analyze.side',
    'Sketch': 'field.sketch.id',
    'Stratigraphic Units': 'analyze.stratigraphic_units',
    'Structures with missing attributes': 'analyze.structures_with_missing_attributes',
    'TOP geom': 'analyze.top_geom',
    'TOP range': 'analyze.top_range',
    'Vertical': 'analyze.vertical',
    'X': 'field.geopt.x',
    'Y': 'field.geopt.y',
}


def _label(text: str) -> str:
    return ui_t(_RULE_LABELS[text])


def _build_issue(rule: Rule, row: tuple[Any, ...]) -> dict[str, Any]:
    columns = rule["columns"]
    row_map = {key: row[idx] if idx < len(row) else None for idx, (key, _label) in enumerate(columns)}
    fields = [
        {"key": key, "label": _label(label), "value": row_map.get(key), "display": _format_value(row_map.get(key))}
        for key, label in columns
    ]

    links = []
    for kind, column, label in rule.get("links", []):
        value = row_map.get(column)
        url = _link(kind, value)
        if url:
            links.append({"label": f"{_label(label)} {_format_value(value)}", "url": url, "kind": kind, "id": value})

    summary = ", ".join(field["display"] for field in fields if field["display"] != "—")
    return {"summary": summary, "fields": fields, "links": links}


def _module_link(rule: Rule) -> dict[str, str] | None:
    endpoint = rule.get("module")
    if not endpoint:
        return None
    return {"label": _label("Open module"), "url": url_for(endpoint)}


def run_analyze_checks(selected_db: str) -> dict[str, Any]:
    grouped: OrderedDict[str, dict[str, Any]] = OrderedDict()
    flat_results = []

    with get_terrain_connection(selected_db) as conn:
        with conn.cursor() as cur:
            for rule in RULES:
                result = {
                    "category": _label(rule["category"]),
                    "code": rule["code"],
                    "title": _label(rule["title"]),
                    "severity": rule.get("severity", "error"),
                    "count": 0,
                    "issues": [],
                    "module_link": None,
                    "error": None,
                }

                try:
                    cur.execute(rule["sql"]())
                    rows = cur.fetchall()
                    result["count"] = len(rows)
                    result["issues"] = [_build_issue(rule, row) for row in rows]
                    result["module_link"] = _module_link(rule)
                except Exception as e:
                    result["error"] = str(e)
                    logger.error(f"[{selected_db}] analyze rule failed {rule['code']}: {e}")

                flat_results.append(result)
                category = grouped.setdefault(
                    rule["category"],
                    {"name": _label(rule["category"]), "checks": [], "bad_checks": 0, "issue_count": 0},
                )
                category["checks"].append(result)
                if result["error"] or result["count"] > 0:
                    category["bad_checks"] += 1
                if not result["error"]:
                    category["issue_count"] += result["count"]

    return {
        "groups": list(grouped.values()),
        "flat_results": flat_results,
        "total_issues": sum(r["count"] for r in flat_results if not r["error"]),
        "bad_checks_count": sum(1 for r in flat_results if r["error"] or r["count"] > 0),
        "total_checks": len(flat_results),
    }


def count_bad_checks(selected_db: str) -> int:
    bad = 0
    with get_terrain_connection(selected_db) as conn:
        with conn.cursor() as cur:
            for rule in RULES:
                try:
                    cur.execute(f"SELECT EXISTS ({_sql_for_exists(rule['sql']())})")
                    if bool(cur.fetchone()[0]):
                        bad += 1
                except Exception as e:
                    bad += 1
                    logger.error(f"[{selected_db}] analyze bad-check count failed {rule['code']}: {e}")
    return bad
