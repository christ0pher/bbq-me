"""Translations (en, de) from gettext catalogs in `bbq_me/locales` (ADR 0001).

Catalogs are maintained with `i18n extract|update|compile|check` (tools/i18n.py);
the compiled `.mo` files are committed so a uvx install needs no build step.
"""

from functools import cache
from pathlib import Path

from babel.support import NullTranslations, Translations

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
LANGUAGES = ("en", "de")
DEFAULT_LANGUAGE = "en"


@cache
def translations(language: str) -> NullTranslations:
    if language not in LANGUAGES:
        language = DEFAULT_LANGUAGE
    return Translations.load(LOCALES_DIR, [language], domain="messages")


def negotiate(accept_language: str | None, cookie: str | None, default: str = DEFAULT_LANGUAGE) -> str:
    """The `lang` cookie, else the best Accept-Language match, else `default`."""
    if cookie in LANGUAGES:
        return cookie
    candidates: list[tuple[float, str]] = []
    for part in (accept_language or "").split(","):
        tag, _, params = part.strip().partition(";")
        quality = 1.0
        if params.strip().startswith("q="):
            try:
                quality = float(params.strip()[2:])
            except ValueError:
                quality = 0.0
        candidates.append((quality, tag.split("-")[0].lower()))
    for _, language in sorted(candidates, key=lambda item: -item[0]):
        if language in LANGUAGES:
            return language
    return default if default in LANGUAGES else DEFAULT_LANGUAGE


def gettext(language: str, message: str) -> str:
    return translations(language).gettext(message)
