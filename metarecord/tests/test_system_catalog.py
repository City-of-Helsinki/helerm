import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from rest_framework.reverse import reverse

from metarecord.models import SystemCatalogEntry
from metarecord.utils import create_new_function_version

SYSTEM_CATALOG_LIST_URL = reverse("system-catalog-list")


@pytest.mark.django_db
def test_manual_catalog_entries_receive_unique_generated_keys():
    first = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        name="First system",
        logical_name="first",
    )
    second = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        name="Second system",
        logical_name="second",
    )

    assert first.key == "TOJ-0001"
    assert second.key == "TOJ-0002"


@pytest.mark.django_db
def test_manual_catalog_key_skips_service_now_identifier_collision():
    SystemCatalogEntry.objects.create(
        key="TOJ-0001",
        source=SystemCatalogEntry.Source.SERVICENOW,
        name="ServiceNow system",
        logical_name="servicenow",
    )

    manual_entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        name="Manual system",
        logical_name="manual",
    )

    assert manual_entry.key == "TOJ-0002"


@pytest.mark.django_db
def test_catalog_keys_are_globally_unique():
    SystemCatalogEntry.objects.create(
        key="shared-key",
        source=SystemCatalogEntry.Source.SERVICENOW,
        name="First system",
        logical_name="first",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        SystemCatalogEntry.objects.create(
            key="shared-key",
            source=SystemCatalogEntry.Source.SERVICENOW,
            name="Second system",
            logical_name="second",
        )


@pytest.mark.django_db
def test_catalog_key_is_immutable_but_name_can_change():
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        name="First name",
        logical_name="first",
    )
    original_key = entry.key

    entry.name = "Updated name"
    entry.save()
    assert entry.key == original_key

    entry.key = "TOJ-9999"
    with pytest.raises(ValidationError):
        entry.save()

    entry.refresh_from_db()
    assert entry.key == original_key


@pytest.mark.parametrize(
    ("source", "state", "expected_selectable"),
    (
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.ACTIVE,
            True,
        ),
        (
            SystemCatalogEntry.Source.MANUAL,
            SystemCatalogEntry.State.ACTIVE,
            True,
        ),
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.PASSIVATED,
            True,
        ),
        (
            SystemCatalogEntry.Source.SERVICENOW,
            SystemCatalogEntry.State.DEPARTED,
            False,
        ),
        (
            SystemCatalogEntry.Source.MANUAL,
            SystemCatalogEntry.State.DEACTIVATED,
            False,
        ),
    ),
)
@pytest.mark.django_db
def test_system_selectability_depends_on_source_and_state(
    source, state, expected_selectable
):
    entry = SystemCatalogEntry.objects.create(
        source=source,
        state=state,
        key="SN-1" if source == SystemCatalogEntry.Source.SERVICENOW else "",
        name="System",
        logical_name="system",
    )

    assert entry.selectable is expected_selectable


@pytest.mark.django_db
def test_departed_and_deactivated_entries_remain_in_the_catalog():
    departed = SystemCatalogEntry.objects.create(
        key="SN-departed",
        source=SystemCatalogEntry.Source.SERVICENOW,
        state=SystemCatalogEntry.State.DEPARTED,
        name="Departed system",
        logical_name="departed",
    )
    deactivated = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        state=SystemCatalogEntry.State.DEACTIVATED,
        name="Deactivated system",
        logical_name="deactivated",
    )

    assert set(
        SystemCatalogEntry.objects.filter(pk__in=(departed.pk, deactivated.pk))
    ) == {departed, deactivated}


@pytest.mark.django_db
def test_system_catalog_requires_authentication(api_client):
    response = api_client.get(SYSTEM_CATALOG_LIST_URL)

    assert response.status_code == 401


@pytest.mark.django_db
def test_system_catalog_returns_all_states_and_derived_selectability(
    user_api_client,
):
    SystemCatalogEntry.objects.create(
        key="SN-ACTIVE",
        source=SystemCatalogEntry.Source.SERVICENOW,
        state=SystemCatalogEntry.State.ACTIVE,
        name="Active ServiceNow system",
        logical_name="active-sn",
        keywords=["active"],
    )
    SystemCatalogEntry.objects.create(
        key="SN-PASSIVATED",
        source=SystemCatalogEntry.Source.SERVICENOW,
        state=SystemCatalogEntry.State.PASSIVATED,
        name="Passivated ServiceNow system",
        logical_name="passivated-sn",
    )
    SystemCatalogEntry.objects.create(
        key="SN-DEPARTED",
        source=SystemCatalogEntry.Source.SERVICENOW,
        state=SystemCatalogEntry.State.DEPARTED,
        name="Departed ServiceNow system",
        logical_name="departed-sn",
    )
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        state=SystemCatalogEntry.State.ACTIVE,
        name="Active manual system",
        logical_name="active-manual",
    )
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        state=SystemCatalogEntry.State.DEACTIVATED,
        name="Deactivated manual system",
        logical_name="deactivated-manual",
    )

    response = user_api_client.get(SYSTEM_CATALOG_LIST_URL)

    assert response.status_code == 200
    assert response.data["count"] == 5
    assert set(response.data["results"][0]) == {
        "key",
        "source",
        "name",
        "logical_name",
        "keywords",
        "state",
        "selectable",
    }
    results = {entry["key"]: entry for entry in response.data["results"]}
    assert results["SN-ACTIVE"]["selectable"] is True
    assert results["SN-PASSIVATED"]["selectable"] is True
    assert results["SN-DEPARTED"]["selectable"] is False
    assert results["TOJ-0001"]["selectable"] is True
    assert results["TOJ-0002"]["selectable"] is False
    assert results["SN-DEPARTED"]["state"] == SystemCatalogEntry.State.DEPARTED
    assert results["TOJ-0002"]["state"] == SystemCatalogEntry.State.DEACTIVATED


@pytest.mark.django_db
def test_system_catalog_uses_page_number_pagination(user_api_client):
    for index in range(3):
        SystemCatalogEntry.objects.create(
            key=f"SN-{index}",
            source=SystemCatalogEntry.Source.SERVICENOW,
            name=f"System {index}",
            logical_name=f"system-{index}",
        )

    first_page = user_api_client.get(SYSTEM_CATALOG_LIST_URL, {"page_size": 2})
    second_page = user_api_client.get(
        SYSTEM_CATALOG_LIST_URL, {"page_size": 2, "page": 2}
    )

    assert first_page.status_code == 200
    assert first_page.data["count"] == 3
    assert len(first_page.data["results"]) == 2
    assert first_page.data["next"]
    assert first_page.data["previous"] is None
    assert second_page.status_code == 200
    assert len(second_page.data["results"]) == 1
    assert second_page.data["next"] is None
    assert second_page.data["previous"]


@pytest.mark.parametrize("method", ("post", "put", "patch", "delete"))
@pytest.mark.django_db
def test_system_catalog_rejects_writes(user_api_client, method):
    response = getattr(user_api_client, method)(
        SYSTEM_CATALOG_LIST_URL,
        data={"key": "new-key", "name": "New system"},
        format="json",
    )

    assert response.status_code == 405


@pytest.mark.django_db
def test_catalog_updates_preserve_snapshots_in_new_function_versions(
    function, record, user
):
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        name="Original system",
        logical_name="original",
    )
    snapshot = [
        {
            "system_id": entry.key,
            "name": entry.name,
            "logical_name": entry.logical_name,
        }
    ]
    record.attributes = {"InformationSystem": snapshot}
    record.save()

    entry.name = "Renamed system"
    entry.logical_name = "renamed"
    entry.state = SystemCatalogEntry.State.DEACTIVATED
    entry.save()

    record.refresh_from_db()
    assert record.attributes["InformationSystem"] == snapshot

    new_function = create_new_function_version(function, user)
    new_record = new_function.phases.first().actions.first().records.first()

    assert new_record.attributes["InformationSystem"] == snapshot
