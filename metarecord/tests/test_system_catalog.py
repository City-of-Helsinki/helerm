import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from metarecord.models import SystemCatalogEntry


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("source", "key"),
    (
        (SystemCatalogEntry.Source.SERVICENOW, "SYS-1000"),
        (SystemCatalogEntry.Source.MANUAL, "TOJ-0001"),
    ),
)
def test_system_catalog_entry_stores_all_fields_and_defaults_to_in_use(source, key):
    entry = SystemCatalogEntry.objects.create(
        source=source,
        key=key,
        name="Finance system",
        logical_name="Finance",
    )
    entry.refresh_from_db()

    assert entry.id is not None
    assert entry.source == source
    assert entry.key == key
    assert entry.name == "Finance system"
    assert entry.logical_name == "Finance"
    assert entry.alias == ""
    assert entry.state == SystemCatalogEntry.State.IN_USE
    assert entry.created_at is not None
    assert entry.modified_at is not None


@pytest.mark.django_db
def test_system_catalog_entry_stores_servicenow_alias():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1004",
        name="Finance system",
        alias="finance",
    )
    entry.refresh_from_db()

    assert entry.alias == "finance"


@pytest.mark.django_db
def test_system_catalog_entry_allows_empty_logical_name_and_alias():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1001",
        name="Finance system",
        logical_name="",
        alias="",
    )
    entry.refresh_from_db()

    assert entry.logical_name == ""
    assert entry.alias == ""


@pytest.mark.django_db
@pytest.mark.parametrize(("name_length", "valid"), ((256, True), (257, False)))
def test_system_catalog_entry_name_maximum_length(name_length, valid):
    entry = SystemCatalogEntry(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-NAME-LENGTH",
        name="x" * name_length,
    )

    if valid:
        entry.full_clean()
    else:
        with pytest.raises(ValidationError) as error:
            entry.full_clean()
        assert "name" in error.value.message_dict


@pytest.mark.django_db
def test_system_catalog_entry_key_is_unique_across_sources():
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1002",
        name="Finance system",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.MANUAL,
            key="SYS-1002",
            name="Another finance system",
        )


@pytest.mark.django_db
def test_system_catalog_entry_key_is_unchanged_when_other_fields_change():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1003",
        name="Finance system",
        logical_name="Finance",
    )

    entry.name = "Updated finance system"
    entry.logical_name = "Updated finance"
    entry.state = SystemCatalogEntry.State.WITHDRAWN
    entry.save()
    entry.refresh_from_db()

    assert entry.key == "SYS-1003"


@pytest.mark.django_db
def test_system_catalog_entry_cannot_be_deleted():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-2000",
        name="Finance system",
    )

    with pytest.raises(ValueError, match="System catalog entries cannot be deleted."):
        entry.delete()

    assert SystemCatalogEntry.objects.filter(pk=entry.pk).exists()


@pytest.mark.django_db
def test_system_catalog_entries_queryset_cannot_be_deleted():
    entries = [
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.SERVICENOW,
            key=key,
            name="Finance system",
        )
        for key in ("SYS-2001", "SYS-2002")
    ]

    with pytest.raises(ValueError, match="System catalog entries cannot be deleted."):
        SystemCatalogEntry.objects.filter(
            pk__in=[entry.pk for entry in entries]
        ).delete()

    assert (
        SystemCatalogEntry.objects.filter(
            pk__in=[entry.pk for entry in entries]
        ).count()
        == 2
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("source", "state", "key"),
    (
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.WITHDRAWN,
            "SYS-2003",
        ),
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.MISSING,
            "SYS-2004",
        ),
        (
            SystemCatalogEntry.Source.MANUAL,
            SystemCatalogEntry.State.RETIRED,
            "TOJ-0003",
        ),
    ),
)
def test_system_catalog_entry_key_cannot_be_reused_after_state_change(
    source, state, key
):
    SystemCatalogEntry.objects.create(
        source=source,
        key=key,
        name="Old system",
        state=state,
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        SystemCatalogEntry.objects.create(
            source=source,
            key=key,
            name="Replacement system",
        )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("source", "state", "selectable"),
    (
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.IN_USE,
            True,
        ),
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.WITHDRAWN,
            False,
        ),
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.MISSING,
            False,
        ),
        (
            SystemCatalogEntry.Source.MANUAL,
            SystemCatalogEntry.State.RETIRED,
            False,
        ),
    ),
)
def test_system_catalog_entry_selectability_for_new_description_matches_queryset(
    source, state, selectable
):
    entry = SystemCatalogEntry.objects.create(
        source=source,
        key=f"test-{state.value}",
        name="Finance system",
        state=state,
    )

    assert entry.is_selectable_for_new_description() is selectable
    assert (
        SystemCatalogEntry.objects.selectable_for_new_description()
        .filter(pk=entry.pk)
        .exists()
        is selectable
    )


@pytest.mark.django_db
def test_minimal_service_now_entry_is_selectable():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-3003",
        name="Finance system",
    )

    assert entry.is_selectable_for_new_description()
