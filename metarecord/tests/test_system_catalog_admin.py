import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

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
