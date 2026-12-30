"""Request-local language selection and helpers for templates and routes."""

from flask import current_app, has_request_context, request

from app.i18n.translator import Translator
from app.logger import logger


LANGUAGE_COOKIE = "archeodb_language"
translator = Translator(logger=logger)
CLIENT_MESSAGE_KEYS = (
    "auth.login_failed", "auth.network_error", "auth.send_reset",
    "common.choose", "common.loading", "common.no",
    "common.no_upper", "common.remove_named", "common.unavailable",
    "common.unknown", "common.yes", "geometry.bulk_confirm",
    "geometry.bulk_result", "geometry.download_world", "geometry.edit_title",
    "geometry.file_to_rep", "geometry.file_to_su", "geometry.multiple_boundaries",
    "geometry.map_count", "geometry.map_failed", "geometry.camera_location",
    "geometry.new_from_points", "geometry.new_rep", "geometry.numeric_points",
    "geometry.pending", "geometry.pending_count", "geometry.preserve",
    "geometry.proxy_short", "geometry.rebuild_confirm", "geometry.remove_confirm",
    "geometry.replace_confirm", "geometry.request_failed", "geometry.save_first",
    "geometry.saved_ranges", "geometry.select_file", "geometry.software_unspecified",
    "geometry.source", "geometry.stored", "geometry.su_files",
    "geometry.unlink", "geometry.world_file", "glossary.access_failed",
    "glossary.define_named", "glossary.enter_value", "glossary.invalid_response",
    "glossary.load_failed", "glossary.timeout", "list.clear_sort",
    "list.showing", "list.showing_empty", "list.sort_asc",
    "list.sort_desc", "list.total", "record_nav.discard",
    "record_nav.navigate", "record_nav.next_many", "record_nav.next_one",
    "record_nav.open_failed", "record_nav.previous_many", "record_nav.previous_one",
    "record_nav.retry", "record_nav.unavailable", "su.attributes_error",
    "su.color_choose", "su.color_value", "su.editor_load_failed",
    "su.link_more", "su.link_no_matches", "su.link_search_error",
    "su.link_search_failed", "su.load_failed", "su.no_matches",
    "su.no_records", "su.select_existing_first",
    "admin.are_you_sure_to_delete_db_arg1_this_is_not", "admin.found_arg1_result_s", "admin.no_results",
    "analyze.chart", "analyze.chart_js_is_not_loaded_chart_is_undefined", "analyze.failed_to_load_statistics_arg1",
    "analyze.no_data", "analyze.no_statistics_available_no_charts_returned", "archeo_objects.enter_an_object_type_name",
    "archeo_objects.error", "archeo_objects.error_2", "archeo_objects_edit.delete_failed",
    "archeo_objects_edit.failed_to_load_object", "archeo_objects_edit.update_failed", "auth.an_emergency_login_link_was_sent_to_your_email",
    "auth.an_error_occurred_while_sending_the_email", "auth.error_while_changing_gis_password", "auth.error_while_changing_password",
    "auth.error_while_communicating_with_the_server", "auth.request_failed", "auth.sending",
    "common.delete", "common.edit", "common.search",
    "common.su", "common.su_number", "field.find.id",
    "field.sample.id", "field.section.id", "finds.find_detail_failed",
    "finds.finds_list_failed", "finds.no_finds_stored_yet", "finds.no_samples_stored_yet",
    "finds.print_label", "finds.request_failed_arg1", "finds.sample_detail_failed",
    "finds.samples_list_failed", "geodesy.0_points", "geodesy_map.alt",
    "geodesy_map.code", "geodesy_map.delete_failed", "geodesy_map.delete_point_id_arg1",
    "geodesy_map.list_failed", "geodesy_map.page_arg1_of_arg2", "geodesy_map.photo",
    "geodesy_map.request_failed_arg1", "geodesy_map.update_failed", "geometry.define",
    "graphs.database_name", "graphs.size_in_mb", "graphs.total_project_size",
    "graphs.total_project_size_mb", "harrismatrix.su_arg1", "media.delete_selected_drawings_this_cannot_be_undone",
    "media.delete_selected_photograms_this_cannot_be_undone", "media.delete_selected_photos_this_cannot_be_undone", "media.delete_selected_sketches_this_cannot_be_undone",
    "media.failed_to_load_drawing", "media.failed_to_load_photo", "media.failed_to_load_photogram",
    "media.failed_to_load_sketch", "media.notes", "media.remove",
    "media.section_arg1", "object.define_sus_of_object", "polygons.bottom",
    "polygons.bottom_edges", "polygons.failed_to_fetch_polygons_geojson", "polygons.failed_to_load_data",
    "polygons.failed_to_load_hierarchy", "polygons.loaded_top_arg1_bottom_arg2", "polygons.no_geometries_to_display",
    "polygons.no_polygons", "polygons.please_select_a_polygon_first", "polygons.polygon",
    "polygons.polygon_not_found_reload_the_page", "polygons.rebuild_the_supplied_polygon_sides_from_measured_points_existing_gis", "polygons.roots_arg1_nodes_arg2",
    "polygons.top", "polygons.top_edges", "section_su_picker.no_sus_available",
    "section_su_picker.remove_su_arg1", "section_su_picker.selected_arg1", "section_su_picker.showing_arg1_of_arg2_matches",
    "sections.failed_to_fetch_sections_geojson", "sections.failed_to_load_sections", "sections.no_sections_to_display",
    "sections.please_select_a_section_first", "sections.polygons_bottom", "sections.polygons_top",
    "sections.rebuild_the_section_line_from_measured_points_existing_gis_edits", "sections.section_not_found_reload_the_page", "sections.sections_arg1",
    "sections.sections_arg1_polygons_failed_to_load", "sections.sections_arg1_polygons_top_arg2_bottom_arg3",
)


def get_ui_language():
    if not has_request_context():
        return translator.get_default_lang()
    preference = request.cookies.get(LANGUAGE_COOKIE)
    return translator.normalize_lang(preference or current_app.config.get("DEFAULT_LANGUAGE"))


def ui_t(key, **kwargs):
    return translator.t(key, lang=get_ui_language(), **kwargs)


def term(domain, value):
    return translator.term(domain, value, lang=get_ui_language())


def language_context():
    lang = get_ui_language()
    languages = translator.get_language_specs()
    return {
        "ui_language": lang,
        "ui_language_spec": languages[lang],
        "ui_direction": languages[lang].direction,
        "ui_languages": languages.values(),
    }


def javascript_catalogs():
    lang = get_ui_language()
    return {
        "interface": {key: translator.t(key, lang=lang) for key in CLIENT_MESSAGE_KEYS},
        "terminology": translator.catalog(lang, namespace="terminology"),
    }
