"""gettext catalogs for the UI (en, de), ADR 0001.

i18n extract   collect messages from src/ into locales/messages.pot
i18n update    merge the .pot into every language's .po (creates missing ones)
i18n compile   .po -> .mo (committed, so uvx installs need no build step)
i18n check     CI: .pot up to date, nothing untranslated or fuzzy in `de`, .mo compiled
"""

import io
import sys
import tempfile
from pathlib import Path

from babel.messages.frontend import CommandLineInterface
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "src" / "bbq_me" / "locales"
POT = LOCALES / "messages.pot"
LANGUAGES = ("en", "de")
TRANSLATED = ("de",)  # `en` uses the msgids themselves


def pybabel(*args: str) -> None:
    CommandLineInterface().run(["pybabel", "-q", *args])


def extract(target: Path = POT) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    pybabel(
        "extract",
        "--no-location",
        "--omit-header",
        "--sort-output",
        "-F",
        str(ROOT / "babel.cfg"),
        "-o",
        str(target),
        str(ROOT / "src"),
    )


def po_path(language: str) -> Path:
    return LOCALES / language / "LC_MESSAGES" / "messages.po"


def update() -> None:
    for language in LANGUAGES:
        if po_path(language).exists():
            pybabel("update", "--no-fuzzy-matching", "-i", str(POT), "-d", str(LOCALES), "-l", language)
        else:
            pybabel("init", "-i", str(POT), "-d", str(LOCALES), "-l", language)


def compiled(language: str) -> bytes:
    with po_path(language).open("rb") as file:
        catalog = read_po(file, locale=language)
    buffer = io.BytesIO()
    write_mo(buffer, catalog)
    return buffer.getvalue()


def compile_all() -> None:
    for language in LANGUAGES:
        po_path(language).with_suffix(".mo").write_bytes(compiled(language))


def msgids(path: Path) -> set[str]:
    with path.open("rb") as file:
        return {str(message.id) for message in read_po(file) if message.id}


def check() -> list[str]:
    errors = []
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "messages.pot"
        extract(fresh)
        if not POT.exists() or msgids(fresh) != msgids(POT):
            errors.append("messages.pot is out of date: run `i18n extract && i18n update`")
    expected = msgids(POT) if POT.exists() else set()
    for language in LANGUAGES:
        po = po_path(language)
        if not po.exists():
            errors.append(f"{language}: no catalog; run `i18n update`")
            continue
        with po.open("rb") as file:
            catalog = read_po(file, locale=language)
        ids = {str(m.id) for m in catalog if m.id}
        if ids != expected:
            errors.append(f"{language}: catalog does not match messages.pot; run `i18n update`")
        if language in TRANSLATED:
            missing = sorted(str(m.id) for m in catalog if m.id and (not m.string or m.fuzzy))
            errors += [f"{language}: untranslated or fuzzy: {msgid!r}" for msgid in missing]
        mo = po.with_suffix(".mo")
        if not mo.exists() or mo.read_bytes() != compiled(language):
            errors.append(f"{language}: messages.mo is stale; run `i18n compile`")
    return errors


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "extract":
        extract()
    elif command == "update":
        update()
    elif command == "compile":
        compile_all()
    elif command == "check":
        errors = check()
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1 if errors else 0
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
