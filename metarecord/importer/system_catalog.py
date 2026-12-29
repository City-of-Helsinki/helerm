import re
from dataclasses import dataclass

from metarecord.models.predefined_attributes import (
    KEYWORD_MAX_LENGTH,
    SYSTEM_CATALOG_KEY_MAX_LENGTH,
)

SYSTEM_KEY_PATTERN = r"SYS-\d+"


@dataclass(frozen=True)
class SystemCatalogRecord:
    key: str
    name: str
    logical_name: str
    alias: str
    state: str


def validate_system_catalog_records(records: list[SystemCatalogRecord]) -> None:
    if not records:
        raise ValueError("ServiceNow system register is empty.")

    seen_keys: dict[str, int] = {}
    for row_number, record in enumerate(records, start=1):
        location = f"row {row_number}"
        if record.key:
            location += f" (key {record.key!r})"

        if not re.fullmatch(SYSTEM_KEY_PATTERN, record.key):
            raise ValueError(
                f"{location}: key must start with 'SYS-' and contain only digits "
                "after it."
            )

        if len(record.key) > SYSTEM_CATALOG_KEY_MAX_LENGTH:
            raise ValueError(
                f"{location}: key exceeds {SYSTEM_CATALOG_KEY_MAX_LENGTH} characters."
            )

        if record.key in seen_keys:
            raise ValueError(
                f"Rows {seen_keys[record.key]} and {row_number} have duplicate "
                f"key {record.key!r}."
            )
        seen_keys[record.key] = row_number

        if not record.name.strip():
            raise ValueError(f"{location}: name must not be empty.")

        for field_name, value in (
            ("name", record.name),
            ("logical_name", record.logical_name),
            ("alias", record.alias),
        ):
            if len(value) > KEYWORD_MAX_LENGTH:
                raise ValueError(
                    f"{location}: {field_name} exceeds {KEYWORD_MAX_LENGTH} characters."
                )
