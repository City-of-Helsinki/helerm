import logging
from collections.abc import Mapping

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from metarecord.importer.system_catalog import (
    SystemCatalogRecord,
    import_system_catalog_records,
)
from metarecord.models import SystemCatalogEntry

logger = logging.getLogger(__name__)

TABLE_API_PATH = "/api/now/table/cmdb_ci_business_app"
REGISTER_QUERY = (
    "x_dho_kasko_appl_divisionISEMPTY^"
    "x_dho_app_portf_deptISNOTEMPTY^"
    "x_dho_app_portf_unique_idISNOTEMPTY^ORDERBYsys_id"
)
TABLE_API_FIELDS = (
    "x_dho_app_portf_unique_id,"
    "name,"
    "x_dho_app_portf_logical_name,"
    "x_dho_app_portf_alias,"
    "x_dho_app_portf_state"
)
PAGE_SIZE = 1000
REQUEST_TIMEOUT = 30


def _records_from_rows(
    rows: list[Mapping[str, str | None]],
) -> list[SystemCatalogRecord]:
    records = []
    for row in rows:
        raw_state = row.get("x_dho_app_portf_state") or ""
        if raw_state == "Kehityksessä":
            continue

        state = (
            SystemCatalogEntry.State.WITHDRAWN
            if raw_state == "Poistettu"
            else SystemCatalogEntry.State.IN_USE
        )
        records.append(
            SystemCatalogRecord(
                key=row.get("x_dho_app_portf_unique_id") or "",
                name=row.get("name") or "",
                logical_name=row.get("x_dho_app_portf_logical_name") or "",
                alias=row.get("x_dho_app_portf_alias") or "",
                state=state,
            )
        )
    return records


class ServiceNowClient:
    def fetch_system_catalog_records(self) -> list[SystemCatalogRecord]:
        endpoint = f"{settings.SERVICENOW_URL.rstrip('/')}{TABLE_API_PATH}"
        rows = []
        offset = 0

        while True:
            response = requests.get(
                endpoint,
                params={
                    "sysparm_query": REGISTER_QUERY,
                    "sysparm_fields": TABLE_API_FIELDS,
                    "sysparm_display_value": "false",
                    "sysparm_exclude_reference_link": "true",
                    "sysparm_limit": PAGE_SIZE,
                    "sysparm_offset": offset,
                    "sysparm_suppress_pagination_header": "false",
                },
                auth=(settings.SERVICENOW_USERNAME, settings.SERVICENOW_PASSWORD),
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
            page = payload.get("result")
            if not isinstance(page, list):
                raise ValueError(
                    f"ServiceNow result at offset {offset} must be a list."
                )
            for row_number, row in enumerate(page, start=1):
                if not isinstance(row, Mapping):
                    raise ValueError(
                        f"ServiceNow result row {row_number} at offset {offset} "
                        "must be an object."
                    )

            rows.extend(page)

            if "next" not in response.links:
                break
            offset += PAGE_SIZE

        return _records_from_rows(rows)


class Command(BaseCommand):
    help = "Sync the system catalog from ServiceNow"

    def handle(self, *args, **options):
        try:
            if not settings.SERVICENOW_URL:
                raise ValueError("SERVICENOW_URL is not configured.")

            records = ServiceNowClient().fetch_system_catalog_records()
            result = import_system_catalog_records(records)
        except Exception as error:
            logger.exception("ServiceNow system catalog sync failed")
            raise CommandError(
                f"ServiceNow system catalog sync failed: {error}"
            ) from error

        self.stdout.write(
            self.style.SUCCESS(
                "ServiceNow system catalog sync completed: "
                f"created={result.created}, "
                f"updated={result.updated}, "
                f"missing={result.missing}"
            )
        )
