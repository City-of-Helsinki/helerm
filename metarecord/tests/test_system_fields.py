import pytest
from django.core.management import call_command
from rest_framework.reverse import reverse

from metarecord.models import Attribute
from metarecord.models.predefined_attributes import SYSTEM_FIELD_IDENTIFIERS

ATTRIBUTE_LIST_URL = reverse("attribute-list")
ATTRIBUTE_SCHEMAS_URL = reverse("attribute-schemas")


@pytest.mark.django_db
@pytest.mark.parametrize("language", ("fi", "en"))
def test_system_fields_are_returned_with_finnish_names_and_no_values(
    api_client, language
):
    call_command("create_attributes")
    response = api_client.get(
        ATTRIBUTE_LIST_URL,
        {"identifier": ",".join(SYSTEM_FIELD_IDENTIFIERS)},
        HTTP_ACCEPT_LANGUAGE=language,
    )

    assert response.status_code == 200
    attributes = {
        attribute["identifier"]: attribute for attribute in response.data["results"]
    }
    assert {
        identifier: attributes[identifier]["name"]
        for identifier in SYSTEM_FIELD_IDENTIFIERS
    } == {
        "RegistrationSystem": "Rekisteröintijärjestelmä",
        "StorageSystem": "Säilytysjärjestelmä",
        "ArchivingSystem": "Arkistointijärjestelmä",
    }
    assert all(
        not attributes[identifier]["values"] for identifier in SYSTEM_FIELD_IDENTIFIERS
    )


@pytest.mark.django_db
def test_system_field_schemas_include_fields_on_allowed_levels(api_client):
    call_command("create_attributes")
    response = api_client.get(ATTRIBUTE_SCHEMAS_URL)

    assert response.status_code == 200
    for level in ("function", "phase", "action", "record"):
        properties = response.data[level]["properties"]
        assert "RegistrationSystem" in properties
        assert "StorageSystem" in properties

    assert "ArchivingSystem" in response.data["function"]["properties"]
    assert "ArchivingSystem" not in response.data["phase"]["properties"]
    assert "ArchivingSystem" not in response.data["action"]["properties"]
    assert "ArchivingSystem" in response.data["record"]["properties"]


@pytest.mark.django_db
def test_create_attributes_adds_missing_system_fields_and_preserves_existing():
    existing = Attribute.objects.create(
        identifier="RegistrationSystem",
        name="Existing registration system",
    )
    existing_id = existing.id

    call_command("create_attributes")

    existing.refresh_from_db()
    assert existing.id == existing_id
    assert existing.name == "Existing registration system"
    assert set(
        Attribute.objects.filter(identifier__in=SYSTEM_FIELD_IDENTIFIERS).values_list(
            "identifier", flat=True
        )
    ) == set(SYSTEM_FIELD_IDENTIFIERS)
