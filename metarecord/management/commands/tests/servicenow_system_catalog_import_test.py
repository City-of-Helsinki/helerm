from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from metarecord.importer.system_catalog import (
    SystemCatalogRecord,
    validate_system_catalog_records,
)
from metarecord.management.commands.sync_servicenow_systems import (
    PAGE_SIZE,
    REGISTER_QUERY,
    REQUEST_TIMEOUT,
    TABLE_API_FIELDS,
    TABLE_API_PATH,
    ServiceNowClient,
)
from metarecord.models import SystemCatalogEntry


def _row(key="SYS-1000", name="Finance system", state="Tuotannossa", **values):
    return {
        "x_dho_app_portf_unique_id": key,
        "name": name,
        "x_dho_app_portf_logical_name": "Finance",
        "x_dho_app_portf_alias": "finance",
        "x_dho_app_portf_state": state,
        **values,
    }


def _configure_settings(settings):
    settings.SERVICENOW_URL = "https://servicenow.example"
    settings.SERVICENOW_USERNAME = "test-user"
    settings.SERVICENOW_PASSWORD = "test-password"


def test_servicenow_source_sends_configured_read_request(requests_mock, settings):
    _configure_settings(settings)
    endpoint = f"https://servicenow.example{TABLE_API_PATH}"
    requests_mock.get(endpoint, json={"result": [_row()]})
    records = ServiceNowClient().fetch_system_catalog_records()

    assert len(records) == 1
    assert isinstance(records[0], SystemCatalogRecord)
    request = requests_mock.last_request
    assert request.method == "GET"
    assert request.url.startswith(endpoint)
    assert parse_qs(urlsplit(request.url).query) == {
        "sysparm_query": [REGISTER_QUERY],
        "sysparm_fields": [TABLE_API_FIELDS],
        "sysparm_display_value": ["false"],
        "sysparm_exclude_reference_link": ["true"],
        "sysparm_limit": [str(PAGE_SIZE)],
        "sysparm_offset": ["0"],
    }
    assert request.headers["Authorization"] == (
        "Basic dGVzdC11c2VyOnRlc3QtcGFzc3dvcmQ="
    )
    assert request.timeout == REQUEST_TIMEOUT


def test_validate_system_catalog_records_rejects_empty_register():
    with pytest.raises(ValueError, match="ServiceNow system register is empty"):
        validate_system_catalog_records([])


def test_validate_system_catalog_records_checks_key_length():
    valid_key = "SYS-" + "1" * 60
    valid_record = SystemCatalogRecord(valid_key, "Finance", "", "", "in_use")
    assert validate_system_catalog_records([valid_record]) is None

    overlong_key = "SYS-" + "1" * 61
    overlong_record = SystemCatalogRecord(overlong_key, "Finance", "", "", "in_use")
    with pytest.raises(ValueError, match="key exceeds 64 characters"):
        validate_system_catalog_records([overlong_record])


@pytest.mark.parametrize("name", (" ", "\t\n"))
def test_validate_system_catalog_records_rejects_whitespace_only_name(name):
    record = SystemCatalogRecord("SYS-1", name, "", "", "in_use")

    with pytest.raises(
        ValueError, match=r"row 1 \(key 'SYS-1'\): name must not be empty"
    ):
        validate_system_catalog_records([record])


@pytest.mark.parametrize(
    ("record", "error"),
    (
        (
            SystemCatalogRecord("SYS-invalid", "Finance", "", "", "in_use"),
            r"row 1 \(key 'SYS-invalid'\).*SYS-.*digits",
        ),
        (
            SystemCatalogRecord("SYS-1", "", "", "", "in_use"),
            r"row 1 \(key 'SYS-1'\): name must not be empty",
        ),
        (
            SystemCatalogRecord("SYS-1", "x" * 257, "", "", "in_use"),
            r"row 1 \(key 'SYS-1'\): name exceeds 256",
        ),
        (
            SystemCatalogRecord("SYS-1", "Finance", "x" * 257, "", "in_use"),
            r"row 1 \(key 'SYS-1'\): logical_name exceeds 256",
        ),
        (
            SystemCatalogRecord("SYS-1", "Finance", "", "x" * 257, "in_use"),
            r"row 1 \(key 'SYS-1'\): alias exceeds 256",
        ),
    ),
)
def test_validate_system_catalog_records_rejects_invalid_row(record, error):
    with pytest.raises(ValueError, match=error):
        validate_system_catalog_records([record])


def test_validate_system_catalog_records_identifies_both_duplicate_rows():
    records = [
        SystemCatalogRecord("SYS-1", "Finance", "", "", "in_use"),
        SystemCatalogRecord("SYS-2", "HR", "", "", "in_use"),
        SystemCatalogRecord("SYS-1", "Finance duplicate", "", "", "in_use"),
    ]

    with pytest.raises(ValueError, match=r"Rows 1 and 3 have duplicate key 'SYS-1'"):
        validate_system_catalog_records(records)


def test_validate_system_catalog_records_accepts_valid_records():
    records = [
        SystemCatalogRecord("SYS-1", " Finance ", "x" * 256, "x" * 256, "in_use"),
        SystemCatalogRecord("SYS-2", "HR", "x" * 256, "x" * 256, "withdrawn"),
    ]

    assert validate_system_catalog_records(records) is None
    assert records[0].name == " Finance "


def test_servicenow_source_fetches_every_page(requests_mock, settings):
    _configure_settings(settings)
    first_page = [_row(key=f"SYS-{index}") for index in range(PAGE_SIZE)]
    second_page = [_row(key=f"SYS-{PAGE_SIZE}")]
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        response_list=[
            {"json": {"result": first_page}},
            {"json": {"result": second_page}},
        ],
    )

    records = ServiceNowClient().fetch_system_catalog_records()

    assert len(records) == PAGE_SIZE + 1
    assert [
        request.qs["sysparm_offset"][0] for request in requests_mock.request_history
    ] == [
        "0",
        str(PAGE_SIZE),
    ]
    assert records[-1].key == f"SYS-{PAGE_SIZE}"


def test_servicenow_source_maps_states_and_keeps_shared_application_ids(
    requests_mock, settings
):
    _configure_settings(settings)
    rows = [
        _row(key="SYS-1", state="Tuotannossa", x_dho_app_portf_application_id="42"),
        _row(
            key="SYS-2",
            state="Kehityksessä",
            x_dho_app_portf_application_id="42",
        ),
        _row(key="SYS-3", state="Poistettu"),
        _row(key="SYS-4", state="Poistumassa", x_dho_app_portf_application_id="42"),
        _row(key="SYS-5", state=""),
    ]
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        json={"result": rows},
    )

    records = ServiceNowClient().fetch_system_catalog_records()

    assert [record.key for record in records] == [
        "SYS-1",
        "SYS-3",
        "SYS-4",
        "SYS-5",
    ]
    assert [record.state for record in records] == [
        SystemCatalogEntry.State.IN_USE,
        SystemCatalogEntry.State.WITHDRAWN,
        SystemCatalogEntry.State.IN_USE,
        SystemCatalogEntry.State.IN_USE,
    ]
    assert records[0].name == "Finance system"
    assert records[0].logical_name == "Finance"
    assert records[0].alias == "finance"


@pytest.mark.parametrize(
    ("failure", "expected_error"),
    (
        ("connection", requests.ConnectionError),
        ("timeout", requests.Timeout),
        ("status", requests.HTTPError),
    ),
)
def test_servicenow_source_raises_when_a_later_page_fails(
    requests_mock, settings, failure, expected_error
):
    _configure_settings(settings)
    first_page = [_row(key=f"SYS-{index}") for index in range(PAGE_SIZE)]
    if failure == "connection":
        later_response = {"exc": requests.ConnectionError("connection failed")}
    elif failure == "timeout":
        later_response = {"exc": requests.Timeout("request timed out")}
    else:
        later_response = {"status_code": 500}
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        response_list=[
            {"json": {"result": first_page}},
            later_response,
        ],
    )

    with pytest.raises(expected_error):
        ServiceNowClient().fetch_system_catalog_records()

    assert [
        request.qs["sysparm_offset"][0] for request in requests_mock.request_history
    ] == [
        "0",
        str(PAGE_SIZE),
    ]
