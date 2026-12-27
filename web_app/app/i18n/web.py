"""Request-local language selection and helpers for templates and routes."""

from flask import current_app, request

from app.i18n.translator import Translator
from app.logger import logger


LANGUAGE_COOKIE = "archeodb_language"
translator = Translator(logger=logger)
CLIENT_MESSAGE_KEYS = (
    "auth.login_failed", "auth.network_error", "auth.send_reset",
    "common.choose", "common.yes", "common.no",
    "su.color_value", "su.color_choose", "su.attributes_error",
    "su.no_matches", "su.no_records",
)


def get_ui_language():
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
