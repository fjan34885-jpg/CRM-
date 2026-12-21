import unicodedata
from typing import Any


FORMULA_PREFIXES = {"=", "+", "-", "@"}


def neutralize_spreadsheet_formula(value: Any) -> Any:
    if not isinstance(value, str):
        return value

    index = 0
    while index < len(value):
        character = value[index]
        category = unicodedata.category(character)
        if character.isspace() or category in {"Cc", "Cf"}:
            index += 1
            continue
        break

    if index < len(value) and value[index] in FORMULA_PREFIXES:
        return f"'{value}"
    return value