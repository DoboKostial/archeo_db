"""Shared translation catalogs for the web interface, terminology and reports."""

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
import json


@dataclass(frozen=True)
class LanguageSpec:
    code: str
    label: str
    locale: str
    flag: str
    direction: str


@lru_cache(maxsize=1)
def _manifest():
    with resources.files("app.i18n").joinpath("manifest.json").open("rb") as source:
        manifest = json.load(source)
    languages = {
        code: LanguageSpec(
            code=code,
            label=spec["label"],
            locale=spec["locale"],
            flag=spec["flag"],
            direction=spec.get("direction", "ltr"),
        )
        for code, spec in manifest["languages"].items()
    }
    return manifest["default_lang"], languages


@lru_cache(maxsize=None)
def _load_catalog(namespace, lang):
    path = resources.files("app.i18n").joinpath(namespace, f"{lang}.json")
    if not path.is_file():
        return {}
    with path.open("rb") as source:
        catalog = json.load(source)
    return {
        key: value for key, value in catalog.items()
        if isinstance(key, str) and isinstance(value, str) and value
    }


class Translator:
    def __init__(self, logger=None):
        self._logger = logger

    def get_default_lang(self):
        return _manifest()[0]

    def get_language_specs(self):
        return dict(_manifest()[1])

    def normalize_lang(self, lang):
        if not isinstance(lang, str):
            return self.get_default_lang()
        code = lang.strip().lower().replace("_", "-").split("-")[0]
        # Accept the previous language identifier for Ukrainian.
        if code == "ua":
            code = "uk"
        if code in _manifest()[1]:
            return code
        return self.get_default_lang()

    def catalog(self, lang=None, *, namespace="interface"):
        """Return a merged copy, with English as the fallback language."""
        code = self.normalize_lang(lang)
        default = self.get_default_lang()
        return {**_load_catalog(namespace, default), **_load_catalog(namespace, code)}

    def t(self, key, lang=None, **kwargs):
        if not isinstance(key, str) or not key:
            return ""
        code = self.normalize_lang(lang)
        text = _load_catalog("interface", code).get(key)
        if text is None:
            text = _load_catalog("interface", self.get_default_lang()).get(key)
        if text is None:
            if self._logger:
                self._logger.warning("[i18n] Missing interface key '%s' (%s)", key, code)
            text = key
        try:
            return text.format(**kwargs) if kwargs else text
        except (KeyError, ValueError, IndexError):
            if self._logger:
                self._logger.warning("[i18n] Invalid placeholders in '%s' (%s)", key, code)
            return text

    def term(self, domain, value, lang=None):
        """Translate a known stored value, preserving unknown project vocabulary."""
        if value is None:
            return ""
        value = str(value)
        key = f"{domain}.{value}"
        code = self.normalize_lang(lang)
        return (
            _load_catalog("terminology", code).get(key)
            or _load_catalog("terminology", self.get_default_lang()).get(key)
            or value
        )
