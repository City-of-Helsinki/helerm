import pytest
from django.contrib import messages
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.messages import get_messages
from django.db import IntegrityError
from django.urls import reverse

from metarecord.admin.system_catalog import (
    MAX_KEY_GENERATION_ATTEMPTS,
    SystemCatalogEntryAdmin,
)
from metarecord.models import SystemCatalogEntry


def _give_catalog_permissions(user, *codenames):
    content_type = ContentType.objects.get_for_model(SystemCatalogEntry)
    group = Group.objects.create(name="system catalog administrators")
    group.permissions.set(
        Permission.objects.filter(content_type=content_type, codename__in=codenames)
    )
    user.groups.add(group)
    user.is_staff = True
    user.save()


@pytest.mark.django_db
def test_staff_with_catalog_permissions_can_view_list_and_add(client, user):
    _give_catalog_permissions(
        user, "add_systemcatalogentry", "change_systemcatalogentry"
    )
    client.force_login(user)

    list_response = client.get(
        reverse("admin:metarecord_systemcatalogentry_changelist")
    )
    add_response = client.get(reverse("admin:metarecord_systemcatalogentry_add"))

    assert list_response.status_code == 200
    assert add_response.status_code == 200
    assert list_response.context["cl"].list_display == (
        "key",
        "name",
        "logical_name",
        "source",
        "state",
    )
    assert list_response.context["cl"].model_admin.list_filter == ("source", "state")
    assert list_response.context["cl"].model_admin.search_fields == (
        "key",
        "name",
        "logical_name",
        "alias",
    )
    assert list_response.context["action_form"] is None


@pytest.mark.django_db
def test_staff_without_change_permission_cannot_access_catalog(client, user):
    _give_catalog_permissions(user, "add_systemcatalogentry")
    client.force_login(user)

    response = client.get(reverse("admin:metarecord_systemcatalogentry_changelist"))

    assert response.status_code == 403


@pytest.mark.django_db
def test_superuser_can_view_catalog(client, super_user):
    super_user.is_staff = True
    super_user.save()
    client.force_login(super_user)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Paper system",
        logical_name="Paper",
    )

    list_response = client.get(
        reverse("admin:metarecord_systemcatalogentry_changelist")
    )
    add_response = client.get(reverse("admin:metarecord_systemcatalogentry_add"))
    change_url = reverse("admin:metarecord_systemcatalogentry_change", args=(entry.pk,))
    delete_url = reverse("admin:metarecord_systemcatalogentry_delete", args=(entry.pk,))
    change_response = client.get(change_url)
    delete_response = client.get(delete_url)

    assert list_response.status_code == 200
    assert add_response.status_code == 200
    assert list_response.context["action_form"] is None
    assert change_response.status_code == 200
    assert delete_url not in change_response.content.decode()
    assert delete_response.status_code == 403


@pytest.mark.django_db
def test_servicenow_entry_is_read_only_and_cannot_be_deleted(client, user):
    _give_catalog_permissions(
        user, "add_systemcatalogentry", "change_systemcatalogentry"
    )
    client.force_login(user)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Finance system",
        logical_name="Finance",
    )
    change_url = reverse("admin:metarecord_systemcatalogentry_change", args=(entry.pk,))

    response = client.get(change_url)

    assert response.status_code == 200
    assert "name" in response.context["adminform"].readonly_fields
    assert (
        reverse("admin:metarecord_systemcatalogentry_delete", args=(entry.pk,))
        not in response.content.decode()
    )
    post_response = client.post(
        change_url,
        {"name": "Changed name", "logical_name": "Changed logical name"},
    )
    entry.refresh_from_db()

    assert post_response.status_code == 403
    assert entry.name == "Finance system"
    assert entry.logical_name == "Finance"


def _login_catalog_admin(client, user):
    _give_catalog_permissions(
        user, "add_systemcatalogentry", "change_systemcatalogentry"
    )
    client.force_login(user)


@pytest.mark.django_db
def test_add_manual_entry_sets_catalog_fields_and_hides_key(client, user):
    _login_catalog_admin(client, user)
    add_url = reverse("admin:metarecord_systemcatalogentry_add")
    add_page = client.get(add_url)

    assert tuple(add_page.context["adminform"].form.fields) == (
        "name",
        "logical_name",
    )

    response = client.post(
        add_url,
        {
            "name": "Paperi",
            "logical_name": "Paperi",
            "key": "SYS-9999",
            "source": SystemCatalogEntry.Source.SERVICENOW,
            "alias": "untrusted alias",
            "state": SystemCatalogEntry.State.RETIRED,
        },
    )
    entry = SystemCatalogEntry.objects.get(name="Paperi")

    assert response.status_code == 302
    assert entry.source == SystemCatalogEntry.Source.MANUAL
    assert entry.key == "TOJ-0001"
    assert entry.logical_name == "Paperi"
    assert entry.alias == ""
    assert entry.state == SystemCatalogEntry.State.IN_USE


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("name", "service_now_entries", "manual_entries", "expected_matches"),
    (
        (
            "Aico",
            (("SYS-1000", "Aico", SystemCatalogEntry.State.RETIRED),),
            (),
            ("SYS-1000 (Aico)",),
        ),
        (
            "aico",
            (("SYS-1001", "Aico", SystemCatalogEntry.State.IN_USE),),
            (),
            ("SYS-1001 (Aico)",),
        ),
        (
            "Other system",
            (("SYS-1002", "Aico", SystemCatalogEntry.State.IN_USE),),
            (),
            (),
        ),
        (
            "Aico",
            (),
            (("TOJ-0001", "Aico"),),
            (),
        ),
        (
            "aico",
            (
                ("SYS-1003", "Aico", SystemCatalogEntry.State.RETIRED),
                ("SYS-1004", "AICO", SystemCatalogEntry.State.IN_USE),
            ),
            (),
            ("SYS-1003 (Aico)", "SYS-1004 (AICO)"),
        ),
    ),
)
def test_add_manual_entry_warns_for_case_insensitive_servicenow_name_matches(
    client, user, name, service_now_entries, manual_entries, expected_matches
):
    _login_catalog_admin(client, user)
    for key, entry_name, state in service_now_entries:
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.SERVICENOW,
            key=key,
            name=entry_name,
            state=state,
        )
    for key, entry_name in manual_entries:
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.MANUAL,
            key=key,
            name=entry_name,
        )

    response = client.post(
        reverse("admin:metarecord_systemcatalogentry_add"),
        {"name": name, "logical_name": name},
    )
    warnings = [
        message.message
        for message in get_messages(response.wsgi_request)
        if message.level == messages.WARNING
    ]

    assert response.status_code == 302
    assert SystemCatalogEntry.objects.filter(
        source=SystemCatalogEntry.Source.MANUAL,
        name=name,
    ).exists()
    if expected_matches:
        assert len(warnings) == 1
        assert all(match in warnings[0] for match in expected_matches)
    else:
        assert warnings == []


@pytest.mark.django_db
def test_changing_manual_entry_name_does_not_warn_for_servicenow_match(client, user):
    _login_catalog_admin(client, user)
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="SYS-1000",
        name="Aico",
    )
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Original name",
        logical_name="Original name",
    )

    response = client.post(
        reverse("admin:metarecord_systemcatalogentry_change", args=(entry.pk,)),
        {
            "name": "Aico",
            "logical_name": "Aico",
            "state": SystemCatalogEntry.State.IN_USE,
        },
    )
    warnings = [
        message.message
        for message in get_messages(response.wsgi_request)
        if message.level == messages.WARNING
    ]

    assert response.status_code == 302
    assert warnings == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("name", "logical_name", "missing_field"),
    (
        ("", "Finance", "name"),
        ("Finance", "", "logical_name"),
    ),
)
def test_add_manual_entry_requires_name_and_logical_name(
    client, user, name, logical_name, missing_field
):
    _login_catalog_admin(client, user)

    response = client.post(
        reverse("admin:metarecord_systemcatalogentry_add"),
        {"name": name, "logical_name": logical_name},
    )

    assert response.status_code == 200
    assert missing_field in response.context["adminform"].form.errors


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("manual_entries", "servicenow_keys", "expected_key"),
    (
        (
            (
                ("TOJ-0001", SystemCatalogEntry.State.IN_USE),
                ("TOJ-0002", SystemCatalogEntry.State.IN_USE),
            ),
            (),
            "TOJ-0003",
        ),
        (
            (("TOJ-0009", SystemCatalogEntry.State.RETIRED),),
            (),
            "TOJ-0010",
        ),
        ((), ("TOJ-0099",), "TOJ-0001"),
    ),
)
def test_next_manual_key_uses_highest_manual_key(
    client, user, manual_entries, servicenow_keys, expected_key
):
    _login_catalog_admin(client, user)
    for key, state in manual_entries:
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.MANUAL,
            key=key,
            name=f"Manual {key}",
            logical_name=f"Manual {key}",
            state=state,
        )
    for key in servicenow_keys:
        SystemCatalogEntry.objects.create(
            source=SystemCatalogEntry.Source.SERVICENOW,
            key=key,
            name=f"ServiceNow {key}",
        )

    response = client.post(
        reverse("admin:metarecord_systemcatalogentry_add"),
        {"name": "New manual entry", "logical_name": "New manual entry"},
    )
    entry = SystemCatalogEntry.objects.get(name="New manual entry")

    assert response.status_code == 302
    assert entry.key == expected_key


@pytest.mark.django_db
def test_add_retries_when_generated_manual_key_is_already_used(
    client, user, monkeypatch
):
    _login_catalog_admin(client, user)
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Existing manual entry",
    )
    generated_keys = iter(("TOJ-0001", "TOJ-0002"))
    monkeypatch.setattr(
        SystemCatalogEntryAdmin,
        "_next_manual_key",
        lambda self: next(generated_keys),
    )

    response = client.post(
        reverse("admin:metarecord_systemcatalogentry_add"),
        {"name": "Retried manual entry", "logical_name": "Retried manual entry"},
    )

    assert response.status_code == 302
    assert SystemCatalogEntry.objects.get(name="Retried manual entry").key == "TOJ-0002"


@pytest.mark.django_db
def test_add_stops_after_max_key_generation_attempts(client, user, monkeypatch):
    _login_catalog_admin(client, user)
    SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.SERVICENOW,
        key="TOJ-0001",
        name="ServiceNow entry with a conflicting key",
    )
    attempts = 0

    def generate_same_key(self):
        nonlocal attempts
        attempts += 1
        return "TOJ-0001"

    monkeypatch.setattr(SystemCatalogEntryAdmin, "_next_manual_key", generate_same_key)

    with pytest.raises(IntegrityError):
        client.post(
            reverse("admin:metarecord_systemcatalogentry_add"),
            {"name": "Manual entry", "logical_name": "Manual entry"},
        )

    assert attempts == MAX_KEY_GENERATION_ATTEMPTS
    assert not SystemCatalogEntry.objects.filter(name="Manual entry").exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("name", "logical_name"),
    (
        ("Renamed system", "Original logical name"),
        ("Original name", "Renamed logical name"),
    ),
)
def test_change_manual_entry_preserves_key_and_ignores_read_only_fields(
    client, user, name, logical_name
):
    _login_catalog_admin(client, user)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0042",
        name="Original name",
        logical_name="Original logical name",
        alias="Existing alias",
    )
    change_url = reverse("admin:metarecord_systemcatalogentry_change", args=(entry.pk,))

    response = client.post(
        change_url,
        {
            "name": name,
            "logical_name": logical_name,
            "state": SystemCatalogEntry.State.IN_USE,
            "key": "SYS-9999",
            "source": SystemCatalogEntry.Source.SERVICENOW,
            "alias": "Changed alias",
            "created_at": "2000-01-01",
            "modified_at": "2000-01-01",
        },
    )
    entry.refresh_from_db()

    assert response.status_code == 302
    assert entry.key == "TOJ-0042"
    assert entry.source == SystemCatalogEntry.Source.MANUAL
    assert entry.alias == "Existing alias"
    assert entry.name == name
    assert entry.logical_name == logical_name


@pytest.mark.django_db
def test_change_manual_entry_requires_logical_name(client, user):
    _login_catalog_admin(client, user)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0001",
        name="Paper system",
        logical_name="Paper",
    )

    response = client.post(
        reverse("admin:metarecord_systemcatalogentry_change", args=(entry.pk,)),
        {
            "name": "Paper system",
            "logical_name": "",
            "state": SystemCatalogEntry.State.IN_USE,
        },
    )

    assert response.status_code == 200
    assert "logical_name" in response.context["adminform"].form.errors


@pytest.mark.django_db
def test_change_manual_entry_can_be_retired_without_changing_other_fields(client, user):
    _login_catalog_admin(client, user)
    entry = SystemCatalogEntry.objects.create(
        source=SystemCatalogEntry.Source.MANUAL,
        key="TOJ-0042",
        name="Paper system",
        logical_name="Paper",
        alias="Paper alias",
    )
    change_url = reverse("admin:metarecord_systemcatalogentry_change", args=(entry.pk,))
    change_page = client.get(change_url)

    assert set(change_page.context["adminform"].readonly_fields) >= {
        "key",
        "source",
        "alias",
        "created_at",
        "modified_at",
    }
    assert change_page.context["adminform"].form.fields["logical_name"].required
    assert set(change_page.context["adminform"].form.fields["state"].choices) == {
        (
            SystemCatalogEntry.State.IN_USE,
            SystemCatalogEntry.State.IN_USE.label,
        ),
        (
            SystemCatalogEntry.State.RETIRED,
            SystemCatalogEntry.State.RETIRED.label,
        ),
    }

    response = client.post(
        change_url,
        {
            "name": entry.name,
            "logical_name": entry.logical_name,
            "state": SystemCatalogEntry.State.RETIRED,
            "key": "SYS-9999",
            "source": SystemCatalogEntry.Source.SERVICENOW,
            "alias": "Changed alias",
            "created_at": "2000-01-01",
            "modified_at": "2000-01-01",
        },
    )
    entry.refresh_from_db()

    assert response.status_code == 302
    assert entry.key == "TOJ-0042"
    assert entry.source == SystemCatalogEntry.Source.MANUAL
    assert entry.name == "Paper system"
    assert entry.logical_name == "Paper"
    assert entry.alias == "Paper alias"
    assert entry.state == SystemCatalogEntry.State.RETIRED
