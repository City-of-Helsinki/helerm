import pytest
from rest_framework.reverse import reverse

from metarecord.models import SystemCatalogEntry

LIST_URL = reverse("system-catalog-list")


@pytest.mark.django_db
def test_system_catalog_list_returns_servicenow_and_manual_entries(user_api_client):
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Finance system",
        logical_name="Finance",
        alias="finance",
    )
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Records system",
    )

    response = user_api_client.get(LIST_URL)

    assert response.status_code == 200
    assert isinstance(response.data, list)
    assert [set(entry) for entry in response.data] == [
        {
            "key",
            "source",
            "name",
            "logical_name",
            "alias",
            "state",
            "selectable_for_new_description",
        },
        {
            "key",
            "source",
            "name",
            "logical_name",
            "alias",
            "state",
            "selectable_for_new_description",
        },
    ]
    assert response.data == [
        {
            "key": "SYS-1000",
            "source": "servicenow",
            "name": "Finance system",
            "logical_name": "Finance",
            "alias": "finance",
            "state": "in_use",
            "selectable_for_new_description": True,
        },
        {
            "key": "TOJ-0001",
            "source": "manual",
            "name": "Records system",
            "logical_name": "",
            "alias": "",
            "state": "in_use",
            "selectable_for_new_description": True,
        },
    ]


@pytest.mark.django_db
def test_system_catalog_list_includes_all_states_and_selectability(user_api_client):
    states = (
        (SystemCatalogEntry.State.IN_USE, True),
        (SystemCatalogEntry.State.WITHDRAWN, False),
        (SystemCatalogEntry.State.MISSING, False),
        (SystemCatalogEntry.State.RETIRED, False),
    )
    for index, (state, _) in enumerate(states):
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.SERVICENOW,
            key=f"SYS-{index:04}",
            name=f"System {index}",
            state=state,
        )

    response = user_api_client.get(LIST_URL)

    assert response.status_code == 200
    assert {
        entry["state"]: entry["selectable_for_new_description"]
        for entry in response.data
    } == {state: selectable for state, selectable in states}
    assert len(response.data) == len(states)


@pytest.mark.django_db
def test_system_catalog_list_is_unpaginated_and_ordered_by_name_then_key(
    user_api_client,
):
    for index in reversed(range(24)):
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.MANUAL,
            key=f"TOJ-{index:04}",
            name=f"System {index // 3:02}",
        )

    response = user_api_client.get(LIST_URL)

    assert response.status_code == 200
    assert len(response.data) == 24
    assert [(entry["name"], entry["key"]) for entry in response.data] == sorted(
        (entry["name"], entry["key"]) for entry in response.data
    )


@pytest.mark.django_db
def test_system_catalog_list_returns_empty_array_when_catalog_is_empty(
    user_api_client,
):
    response = user_api_client.get(LIST_URL)

    assert response.status_code == 200
    assert response.data == []


@pytest.mark.django_db
def test_system_catalog_list_requires_authentication(api_client):
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Records system",
    )

    response = api_client.get(LIST_URL)

    assert response.status_code == 401
    assert "TOJ-0001" not in str(response.data)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "data"),
    (
        ("post", {"key": "TOJ-0002", "name": "Another system"}),
        ("put", {"key": "TOJ-0001", "name": "Changed system"}),
        ("patch", {"name": "Changed system"}),
        ("delete", None),
    ),
)
def test_system_catalog_list_rejects_writes_without_changing_catalog(
    user_api_client, method, data
):
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Records system",
    )
    original = (entry.key, entry.name, entry.state)

    response = getattr(user_api_client, method)(
        LIST_URL, data, **({"format": "json"} if data is not None else {})
    )

    entry.refresh_from_db()
    assert response.status_code == 405
    assert SystemCatalogEntry.objects.count() == 1
    assert (entry.key, entry.name, entry.state) == original
