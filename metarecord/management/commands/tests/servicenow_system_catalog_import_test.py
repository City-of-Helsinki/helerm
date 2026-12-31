import logging
from io import StringIO
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from auditlog.models import LogEntry
from django.core.management import call_command
from django.db import connections

from metarecord.importer.system_catalog import (
    SystemCatalogImportResult,
    SystemCatalogRecord,
    import_system_catalog_records,
    validate_system_catalog_records,
)
from metarecord.management.commands import sync_servicenow_systems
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


def _next_link_header(offset):
    return f'<https://servicenow.example{TABLE_API_PATH}?sysparm_offset={offset}>;rel="next"'


def _catalog_record(
    key="SYS-1000",
    name="Finance system",
    logical_name="Finance",
    alias="finance",
    state=SystemCatalogEntry.State.IN_USE,
):
    return SystemCatalogRecord(key, name, logical_name, alias, state)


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
        "sysparm_suppress_pagination_header": ["false"],
    }
    assert request.headers["Authorization"] == (
        "Basic dGVzdC11c2VyOnRlc3QtcGFzc3dvcmQ="
    )
    assert request.timeout == REQUEST_TIMEOUT


def _run_command_from_argv(monkeypatch):
    monkeypatch.setattr(connections, "close_all", lambda: None)
    command = sync_servicenow_systems.Command()
    command.run_from_argv(["manage.py", "sync_servicenow_systems"])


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


@pytest.mark.django_db
def test_import_system_catalog_records_creates_entry_with_source_values():
    result = import_system_catalog_records(
        [_catalog_record(state=SystemCatalogEntry.State.WITHDRAWN)]
    )

    entry = SystemCatalogEntry.objects.get(key="SYS-1000")
    assert entry.source == SystemCatalogEntry.Source.SERVICENOW
    assert entry.key == "SYS-1000"
    assert entry.name == "Finance system"
    assert entry.logical_name == "Finance"
    assert entry.alias == "finance"
    assert entry.state == SystemCatalogEntry.State.WITHDRAWN
    assert result == SystemCatalogImportResult(created=1, updated=0, missing=0)


@pytest.mark.django_db
def test_import_system_catalog_records_preserves_empty_optional_values():
    import_system_catalog_records([_catalog_record(logical_name="", alias="")])

    entry = SystemCatalogEntry.objects.get(key="SYS-1000")
    assert entry.logical_name == ""
    assert entry.alias == ""


@pytest.mark.django_db
def test_import_system_catalog_records_updates_existing_entry_without_changing_key():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Old name",
        logical_name="Old logical name",
        alias="old",
        state=SystemCatalogEntry.State.MISSING,
    )

    result = import_system_catalog_records(
        [_catalog_record(name="New name", logical_name="New logical name")]
    )

    entry.refresh_from_db()
    assert entry.key == "SYS-1000"
    assert entry.name == "New name"
    assert entry.logical_name == "New logical name"
    assert entry.alias == "finance"
    assert entry.state == SystemCatalogEntry.State.IN_USE
    assert result == SystemCatalogImportResult(created=0, updated=1, missing=0)


@pytest.mark.django_db
def test_import_system_catalog_records_marks_absent_entries_missing_without_deleting():
    absent_entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1001",
        name="Absent system",
    )

    result = import_system_catalog_records([_catalog_record()])

    absent_entry.refresh_from_db()
    assert absent_entry.state == SystemCatalogEntry.State.MISSING
    assert SystemCatalogEntry.objects.filter(pk=absent_entry.pk).exists()
    assert result == SystemCatalogImportResult(created=1, updated=0, missing=1)


@pytest.mark.django_db
def test_import_system_catalog_records_marks_development_entry_missing(
    requests_mock, settings
):
    development_entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1001",
        name="Development system",
    )
    _configure_settings(settings)
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        json={
            "result": [
                _row(key="SYS-1001", state="Kehityksessä"),
                _row(key="SYS-1002"),
            ]
        },
    )

    records = ServiceNowClient().fetch_system_catalog_records()
    result = import_system_catalog_records(records)

    development_entry.refresh_from_db()
    assert development_entry.state == SystemCatalogEntry.State.MISSING
    assert result == SystemCatalogImportResult(created=1, updated=0, missing=1)


@pytest.mark.django_db
def test_import_system_catalog_records_leaves_manual_entries_unchanged():
    manual_entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Manual system",
        logical_name="Manual logical name",
        alias="manual",
        state=SystemCatalogEntry.State.RETIRED,
    )
    original_values = (
        manual_entry.pk,
        manual_entry.source,
        manual_entry.key,
        manual_entry.name,
        manual_entry.logical_name,
        manual_entry.alias,
        manual_entry.state,
        manual_entry.created_at,
        manual_entry.modified_at,
    )

    import_system_catalog_records([_catalog_record()])

    manual_entry.refresh_from_db()
    assert (
        manual_entry.pk,
        manual_entry.source,
        manual_entry.key,
        manual_entry.name,
        manual_entry.logical_name,
        manual_entry.alias,
        manual_entry.state,
        manual_entry.created_at,
        manual_entry.modified_at,
    ) == original_values


@pytest.mark.django_db
def test_import_system_catalog_records_restores_state_for_returned_missing_entry():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Finance system",
        state=SystemCatalogEntry.State.MISSING,
    )

    result = import_system_catalog_records(
        [_catalog_record(state=SystemCatalogEntry.State.WITHDRAWN)]
    )

    entry.refresh_from_db()
    assert entry.state == SystemCatalogEntry.State.WITHDRAWN
    assert result == SystemCatalogImportResult(created=0, updated=1, missing=0)


@pytest.mark.django_db
def test_import_system_catalog_records_does_not_save_unchanged_entry(monkeypatch):
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Finance system",
        logical_name="Finance",
        alias="finance",
        state=SystemCatalogEntry.State.IN_USE,
    )
    audit_entries = LogEntry.objects.filter(
        content_type__app_label="metarecord",
        content_type__model="systemcatalogentry",
        object_pk=str(entry.pk),
    )
    original_save = SystemCatalogEntry.save
    saved_keys = []

    def track_save(self, *args, **kwargs):
        saved_keys.append(self.key)
        return original_save(self, *args, **kwargs)

    monkeypatch.setattr(SystemCatalogEntry, "save", track_save)
    audit_entry_count = audit_entries.count()
    assert audit_entry_count == 1

    result = import_system_catalog_records([_catalog_record()])

    assert saved_keys == []
    assert audit_entries.count() == audit_entry_count
    assert result == SystemCatalogImportResult(created=0, updated=0, missing=0)


@pytest.mark.django_db
def test_import_system_catalog_records_rolls_back_all_changes_on_write_failure(
    monkeypatch,
):
    first_entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Old first name",
    )
    second_entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1001",
        name="Old second name",
    )
    initial_values = [
        (
            entry.pk,
            entry.source,
            entry.key,
            entry.name,
            entry.logical_name,
            entry.alias,
            entry.state,
            entry.created_at,
            entry.modified_at,
        )
        for entry in (first_entry, second_entry)
    ]
    original_save = SystemCatalogEntry.save
    written_keys = []

    def fail_on_second_entry(self, *args, **kwargs):
        if self.key == "SYS-1001":
            raise RuntimeError("simulated write failure")
        written_keys.append(self.key)
        return original_save(self, *args, **kwargs)

    monkeypatch.setattr(SystemCatalogEntry, "save", fail_on_second_entry)

    with pytest.raises(RuntimeError, match="simulated write failure"):
        import_system_catalog_records(
            [
                _catalog_record(key="SYS-1000", name="New first name"),
                _catalog_record(key="SYS-1001", name="New second name"),
            ]
        )

    first_entry.refresh_from_db()
    second_entry.refresh_from_db()
    assert written_keys == ["SYS-1000"]
    assert [
        (
            entry.pk,
            entry.source,
            entry.key,
            entry.name,
            entry.logical_name,
            entry.alias,
            entry.state,
            entry.created_at,
            entry.modified_at,
        )
        for entry in (first_entry, second_entry)
    ] == initial_values


def test_servicenow_source_fetches_next_page_when_first_page_is_short(
    requests_mock, settings, monkeypatch
):
    _configure_settings(settings)
    monkeypatch.setattr(sync_servicenow_systems, "PAGE_SIZE", 2)
    endpoint = f"https://servicenow.example{TABLE_API_PATH}"
    first_page = [_row(key="SYS-0")]
    second_page = [_row(key="SYS-2")]
    requests_mock.get(
        endpoint,
        response_list=[
            {
                "json": {"result": first_page},
                "headers": {
                    "Link": (
                        f'<{endpoint}?sysparm_offset=2&sysparm_limit=2>;rel="next"'
                    )
                },
            },
            {"json": {"result": second_page}},
        ],
    )

    records = ServiceNowClient().fetch_system_catalog_records()

    assert len(records) == 2
    assert [
        request.qs["sysparm_offset"][0] for request in requests_mock.request_history
    ] == ["0", "2"]
    assert [record.key for record in records] == ["SYS-0", "SYS-2"]


@pytest.mark.parametrize(
    ("result", "error"),
    (
        ({}, "ServiceNow result at offset 0 must be a list"),
        ("not-a-list", "ServiceNow result at offset 0 must be a list"),
        ([None], "ServiceNow result row 1 at offset 0 must be an object"),
    ),
)
def test_servicenow_source_rejects_malformed_result_pages(
    requests_mock, settings, result, error
):
    _configure_settings(settings)
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        json={"result": result},
    )

    with pytest.raises(ValueError, match=error):
        ServiceNowClient().fetch_system_catalog_records()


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
            {
                "json": {"result": first_page},
                "headers": {"Link": _next_link_header(PAGE_SIZE)},
            },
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


@pytest.mark.django_db
def test_sync_servicenow_systems_command_imports_records_and_prints_success_summary(
    requests_mock, settings
):
    _configure_settings(settings)
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        json={"result": [_row()]},
    )

    output = StringIO()
    call_command("sync_servicenow_systems", stdout=output, no_color=True)

    entry = SystemCatalogEntry.objects.get(key="SYS-1000")
    assert entry.source == SystemCatalogEntry.Source.SERVICENOW
    assert entry.name == "Finance system"
    assert output.getvalue().strip() == (
        "ServiceNow system catalog sync completed: created=1, updated=0, missing=0"
    )


@pytest.mark.django_db
def test_sync_servicenow_systems_command_does_not_change_catalog_on_later_page_error(
    requests_mock, settings, monkeypatch, caplog
):
    _configure_settings(settings)
    monkeypatch.setattr(sync_servicenow_systems, "PAGE_SIZE", 1)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Original name",
    )
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        response_list=[
            {
                "json": {"result": [_row(name="Updated name")]},
                "headers": {"Link": _next_link_header(1)},
            },
            {"exc": requests.Timeout("later page failed")},
        ],
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as error:
            _run_command_from_argv(monkeypatch)

    assert error.value.code != 0
    entry.refresh_from_db()
    assert entry.name == "Original name"
    assert entry.state == SystemCatalogEntry.State.IN_USE
    assert SystemCatalogEntry.objects.count() == 1
    assert any(record.exc_info for record in caplog.records)
    assert "later page failed" in caplog.text
    assert "ServiceNow system catalog sync failed" in caplog.text


@pytest.mark.django_db
def test_sync_servicenow_systems_command_rejects_malformed_later_page_before_writes(
    requests_mock, settings, monkeypatch, caplog
):
    _configure_settings(settings)
    monkeypatch.setattr(sync_servicenow_systems, "PAGE_SIZE", 1)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Original name",
    )
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        response_list=[
            {
                "json": {"result": [_row(name="Updated name")]},
                "headers": {"Link": _next_link_header(1)},
            },
            {"json": {"result": {}}},
        ],
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as error:
            _run_command_from_argv(monkeypatch)

    assert error.value.code != 0
    entry.refresh_from_db()
    assert entry.name == "Original name"
    assert entry.state == SystemCatalogEntry.State.IN_USE
    assert SystemCatalogEntry.objects.count() == 1
    assert any(record.exc_info for record in caplog.records)
    assert "ServiceNow result at offset 1 must be a list" in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("rows", "error"),
    (
        ([], "system register is empty"),
        ([_row(key="invalid")], "key must start with 'SYS-'"),
    ),
)
def test_sync_servicenow_systems_command_does_not_change_catalog_on_invalid_register(
    requests_mock, settings, monkeypatch, caplog, rows, error
):
    _configure_settings(settings)
    requests_mock.get(
        f"https://servicenow.example{TABLE_API_PATH}",
        json={"result": rows},
    )
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Original name",
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as exit_error:
            _run_command_from_argv(monkeypatch)

    assert exit_error.value.code != 0
    entry.refresh_from_db()
    assert entry.name == "Original name"
    assert entry.state == SystemCatalogEntry.State.IN_USE
    assert SystemCatalogEntry.objects.count() == 1
    assert any(record.exc_info for record in caplog.records)
    assert error in caplog.text
    assert "ServiceNow system catalog sync failed" in caplog.text


@pytest.mark.django_db
def test_sync_servicenow_systems_command_fails_clearly_without_url(
    settings, monkeypatch, caplog
):
    settings.SERVICENOW_URL = ""
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Original name",
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as error:
            _run_command_from_argv(monkeypatch)

    assert error.value.code != 0
    entry.refresh_from_db()
    assert entry.name == "Original name"
    assert entry.state == SystemCatalogEntry.State.IN_USE
    assert any(record.exc_info for record in caplog.records)
    assert "SERVICENOW_URL is not configured" in caplog.text
