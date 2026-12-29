from dataclasses import dataclass


@dataclass(frozen=True)
class SystemCatalogRecord:
    key: str
    name: str
    logical_name: str
    alias: str
    state: str
