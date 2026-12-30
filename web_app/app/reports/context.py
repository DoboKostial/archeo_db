from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from app.i18n.translator import Translator


_translator = Translator()

@dataclass(frozen=True)
class ReportContext:
    lang: str
    locale: str
    selected_db: str
    user_email: Optional[str]
    t: Callable[[str], str]  # simple translator function bound to lang

    def term(self, domain: str, value):
        return _translator.term(domain, value, lang=self.lang)
