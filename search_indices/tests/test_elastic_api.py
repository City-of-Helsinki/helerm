from copy import deepcopy

import pytest
from django.core.management import call_command
from django.utils import translation
from rest_framework.reverse import reverse

from metarecord.models import Action, Function, Phase, Record
from metarecord.models.predefined_attributes import (
    HIDDEN_ATTRIBUTE_IDENTIFIERS,
    SYSTEM_FIELD_IDENTIFIERS,
)
from search_indices.documents import RecordDocument
from search_indices.serializers.utils import is_hidden_attribute_key

ACTION_LIST_URL = reverse("action_search-list")
ALL_LIST_URL = reverse("all_search-list")
CLASSIFICATION_LIST_URL = reverse("classification_search-list")
FUNCTION_LIST_URL = reverse("function_search-list")
PHASE_LIST_URL = reverse("phase_search-list")
RECORD_LIST_URL = reverse("record_search-list")
ATTRIBUTE_SCHEMAS_URL = reverse("attribute-schemas")
ATTRIBUTE_LEVEL_LIST_URLS = (
    FUNCTION_LIST_URL,
    PHASE_LIST_URL,
    ACTION_LIST_URL,
    RECORD_LIST_URL,
)

ATTRIBUTE_VALIDATION_MODELS = (Function, Phase, Action, Record)


@pytest.fixture
def isolated_attribute_validations(monkeypatch):
    for model in ATTRIBUTE_VALIDATION_MODELS:
        monkeypatch.setattr(
            model, "_attribute_validations", deepcopy(model._attribute_validations)
        )


@pytest.fixture
def system_field_review_context(isolated_attribute_validations):
    call_command("create_attributes")
    for model in ATTRIBUTE_VALIDATION_MODELS:
        model._attribute_validations.update(
            {
                "required": (),
                "conditionally_required": {},
                "conditionally_disallowed": {},
                "all_or_none": (),
            }
        )


@pytest.mark.django_db
class TestClassificationSearch:
    def test_classification_search_exact(self, user_api_client, classification):
        url = ALL_LIST_URL + "?search=testisana"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert classification.uuid.hex in uuids

    def test_classification_search_fuzzy1(self, user_api_client, classification):
        url = ALL_LIST_URL + "?search=testi"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert classification.uuid.hex in uuids

    def test_classification_search_fuzzy2(self, user_api_client, classification):
        url = ALL_LIST_URL + "?search=testisanojat"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert classification.uuid.hex in uuids

    def test_classification_search_query_string(
        self, user_api_client, classification_2
    ):
        url = (
            ALL_LIST_URL + '?search_simple_query_string="testisana ja toinen testisana"'
        )
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert classification_2.uuid.hex in uuids


@pytest.mark.django_db
class TestListFilters:
    def test_classification_filter_title_exact(self, user_api_client, classification):
        url = CLASSIFICATION_LIST_URL + "?title=testisana"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert classification.uuid.hex in uuids

    def test_action_filter_attribute_exact(self, user_api_client, action):
        url = ACTION_LIST_URL + "?action_AdditionalInformation=testisana"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert action.uuid.hex in uuids

    def test_function_filter_attribute_exact(self, user_api_client, function):
        url = FUNCTION_LIST_URL + "?function_AdditionalInformation=testisana"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert function.uuid.hex in uuids

    def test_phase_filter_attribute_exact(self, user_api_client, phase):
        url = PHASE_LIST_URL + "?phase_AdditionalInformation=testisana"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert phase.uuid.hex in uuids

    def test_record_filter_attribute_exact(self, user_api_client, record, record_2):
        assert Record.objects.count() == 2

        url = RECORD_LIST_URL + "?record_AdditionalInformation=testisana"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert len(results) == 1
        assert record.uuid.hex in uuids
        assert record_2.uuid.hex not in uuids


@pytest.mark.django_db
def test_unauthenticated_search_does_not_change_attribute_validation_rules_or_schemas(
    api_client, function, isolated_attribute_validations
):
    call_command("create_attributes")
    rules_before = {
        model: deepcopy(model._attribute_validations)
        for model in ATTRIBUTE_VALIDATION_MODELS
    }
    schemas_response = api_client.get(ATTRIBUTE_SCHEMAS_URL)
    assert schemas_response.status_code == 200
    schemas_before = schemas_response.data

    for url in ATTRIBUTE_LEVEL_LIST_URLS:
        response = api_client.get(url)
        assert response.status_code == 200, url

    assert {
        model: model._attribute_validations for model in ATTRIBUTE_VALIDATION_MODELS
    } == rules_before

    schemas_response = api_client.get(ATTRIBUTE_SCHEMAS_URL)
    assert schemas_response.status_code == 200
    assert schemas_response.data == schemas_before


@pytest.mark.django_db
def test_authenticated_user_can_send_system_fields_for_review_after_anonymous_search(
    api_client,
    super_user_api_client,
    function,
    system_field_review_context,
):
    for url in ATTRIBUTE_LEVEL_LIST_URLS:
        response = api_client.get(url)
        assert response.status_code == 200, url

    system = {
        "key": "SYS-1",
        "name": "System one",
        "logical_name": "Logical one",
    }
    function.attributes = {
        "InformationSystem": "Legacy system",
        **{identifier: [dict(system)] for identifier in SYSTEM_FIELD_IDENTIFIERS},
    }
    function.save()

    response = super_user_api_client.patch(
        reverse("function-detail", kwargs={"uuid": function.uuid}),
        data={"state": Function.SENT_FOR_REVIEW},
        format="json",
    )

    assert response.status_code == 200, response.data


@pytest.mark.django_db
class TestFunctionAllSearchInformationSystem:
    def test_not_match_for_unauthenticated(
        self, api_client, function_with_information_system, phase
    ):
        phase.attributes = {"AdditionalInformation": "xyz"}
        phase.save()

        response = api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)

        assert function_with_information_system.uuid.hex not in uuids
        assert phase.uuid.hex in uuids

    def test_information_system_not_visible_for_unauthenticated(
        self, api_client, function_with_information_system, phase
    ):
        phase.attributes = {"AdditionalInformation": "testing"}
        phase.save()
        function_with_information_system.attributes = {
            "InformationSystem": "xyz",
            "AdditionalInformation": "testing",
        }
        function_with_information_system.save()

        response = api_client.get(ALL_LIST_URL + "?search=testing")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert function_with_information_system.uuid.hex in uuids
        assert phase.uuid.hex in uuids
        assert {"function_InformationSystem": "xyz"} not in attributes

    def test_information_system_is_visible_for_authenticated(
        self, user_api_client, function_with_information_system, phase
    ):
        response = user_api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert function_with_information_system.uuid.hex in uuids
        assert phase.uuid.hex not in uuids
        assert {"function_InformationSystem": "xyz"} in attributes


@pytest.mark.django_db
class TestActionAllSearchInformationSystem:
    def test_not_match_for_unauthenticated(
        self, api_client, action_with_information_system, function_2
    ):
        function_2.attributes = {"AdditionalInformation": "xyz"}
        function_2.save()

        response = api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)

        assert action_with_information_system.uuid.hex not in uuids
        assert function_2.uuid.hex in uuids

    def test_information_system_not_visible_for_unauthenticated(
        self, api_client, action_with_information_system, function_2
    ):
        function_2.attributes = {"AdditionalInformation": "testing"}
        function_2.save()
        action_with_information_system.attributes = {
            "InformationSystem": "xyz",
            "AdditionalInformation": "testing",
        }
        action_with_information_system.save()

        response = api_client.get(ALL_LIST_URL + "?search=testing")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert action_with_information_system.uuid.hex in uuids
        assert function_2.uuid.hex in uuids
        assert {"action_InformationSystem": "xyz"} not in attributes

    def test_information_system_is_visible_for_authenticated(
        self, user_api_client, action_with_information_system, function_2
    ):
        response = user_api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)
        assert action_with_information_system.uuid.hex in uuids
        assert function_2.uuid.hex not in uuids
        assert {"action_InformationSystem": "xyz"} in attributes


@pytest.mark.django_db
class TestRecordAllSearchInformationSystem:
    def test_not_match_for_unauthenticated(
        self, api_client, record_with_information_system, function_2
    ):
        function_2.attributes = {"AdditionalInformation": "xyz"}
        function_2.save()

        response = api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)

        assert record_with_information_system.uuid.hex not in uuids
        assert function_2.uuid.hex in uuids

    def test_information_system_not_visible_for_unauthenticated(
        self, api_client, record_with_information_system, function_2
    ):
        function_2.attributes = {"AdditionalInformation": "testing"}
        function_2.save()
        record_with_information_system.attributes = {
            "InformationSystem": "xyz",
            "AdditionalInformation": "testing",
        }
        record_with_information_system.save()

        response = api_client.get(ALL_LIST_URL + "?search=testing")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert record_with_information_system.uuid.hex in uuids
        assert function_2.uuid.hex in uuids
        assert {"action_InformationSystem": "xyz"} not in attributes

    def test_information_system_is_visible_for_authenticated(
        self, user_api_client, record_with_information_system, function_2
    ):
        response = user_api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)
        assert record_with_information_system.uuid.hex in uuids
        assert function_2.uuid.hex not in uuids
        assert {"record_InformationSystem": "xyz"} in attributes


@pytest.mark.django_db
class TestPhaseAllSearchInformationSystem:
    def test_not_match_for_unauthenticated(
        self, api_client, phase_with_information_system, function_2
    ):
        function_2.attributes = {"AdditionalInformation": "xyz"}
        function_2.save()

        response = api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)

        assert phase_with_information_system.uuid.hex not in uuids
        assert function_2.uuid.hex in uuids

    def test_information_system_not_visible_for_unauthenticated(
        self, api_client, phase_with_information_system, function_2
    ):
        function_2.attributes = {"AdditionalInformation": "testing"}
        function_2.save()
        phase_with_information_system.attributes = {
            "InformationSystem": "xyz",
            "AdditionalInformation": "testing",
        }
        phase_with_information_system.save()

        response = api_client.get(ALL_LIST_URL + "?search=testing")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert phase_with_information_system.uuid.hex in uuids
        assert function_2.uuid.hex in uuids
        assert {"action_InformationSystem": "xyz"} not in attributes

    def test_information_system_is_visible_for_authenticated(
        self, user_api_client, phase_with_information_system, function_2
    ):
        response = user_api_client.get(ALL_LIST_URL + "?search=xyz")
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)
        assert phase_with_information_system.uuid.hex in uuids
        assert function_2.uuid.hex not in uuids
        assert {"phase_InformationSystem": "xyz"} in attributes


@pytest.mark.django_db
class TestInformationSystemAttributeListUrls:
    def test_action_information_system_attribute_for_authenticated(
        self, user_api_client, action_with_information_system
    ):
        response = user_api_client.get(ACTION_LIST_URL)
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert response.status_code == 200
        assert action_with_information_system.uuid.hex in uuids
        assert {"action_InformationSystem": "xyz"} in attributes

    def test_action_does_not_show_information_system_attribute_for_unauthenticated(
        self, api_client, action_with_information_system
    ):
        response = api_client.get(ACTION_LIST_URL)

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert response.status_code == 200
        assert action_with_information_system.uuid.hex in uuids
        assert {"action_InformationSystem": "xyz"} not in attributes

    def test_record_filter_information_system_attribute_exact_filters_for_authenticated(
        self, user_api_client, record_with_information_system, record_2
    ):
        assert Record.objects.count() == 2

        url = RECORD_LIST_URL + "?record_InformationSystem=xyz"
        response = user_api_client.get(url)
        assert response.status_code == 200

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert record_with_information_system.uuid.hex in uuids
        assert record_2.uuid.hex not in uuids

    def test_record_does_shows_information_system_attribute_for_authenticated(
        self, user_api_client, record_with_information_system, record_2
    ):
        response = user_api_client.get(RECORD_LIST_URL)
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert response.status_code == 200
        assert record_with_information_system.uuid.hex in uuids
        assert {"record_InformationSystem": "xyz"} in attributes
        assert record_2.uuid.hex in uuids

    def test_record_does_not_show_information_system_attribute_for_unauthenticated(
        self, api_client, record_with_information_system, record_2
    ):
        response = api_client.get(RECORD_LIST_URL)

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        attributes = list(result["attributes"] for result in results)

        assert response.status_code == 200
        assert record_with_information_system.uuid.hex in uuids
        assert {"record_InformationSystem": "xyz"} not in attributes
        assert record_2.uuid.hex in uuids

    def test_record_filter_information_system_attribute_exact_does_not_filter_for_unauthenticated(
        self, api_client, record_with_information_system, record_2
    ):
        assert Record.objects.count() == 2

        url = RECORD_LIST_URL + "?record_InformationSystem=xyz"
        response = api_client.get(url)

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert response.status_code == 200
        assert record_with_information_system.uuid.hex in uuids
        assert record_2.uuid.hex in uuids

    def test_phase_filter_information_system_attribute_exact_for_authenticated(
        self, user_api_client, phase_with_information_system, phase_2
    ):
        assert Phase.objects.count() == 2
        url = PHASE_LIST_URL + "?phase_InformationSystem=xyz"
        response = user_api_client.get(url)

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert response.status_code == 200
        assert phase_with_information_system.uuid.hex in uuids
        assert phase_2.uuid.hex not in uuids

    def test_phase_filter_information_system_attribute_exact_does_not_filter_for_unauthenticated(
        self, api_client, phase_with_information_system, phase_2
    ):
        assert Phase.objects.count() == 2

        url = PHASE_LIST_URL + "?phase_InformationSystem=xyz"
        response = api_client.get(url)

        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        uuids = list(result["id"] for result in results)
        assert response.status_code == 200
        assert phase_with_information_system.uuid.hex in uuids
        assert phase_2.uuid.hex in uuids


@pytest.mark.django_db
@pytest.mark.parametrize(
    "list_url",
    [
        PHASE_LIST_URL,
        ACTION_LIST_URL,
        RECORD_LIST_URL,
        FUNCTION_LIST_URL,
        ALL_LIST_URL,
    ],
)
class TestInformationSystemInFacets:
    def test_list_for_authenticated(
        self,
        user_api_client,
        list_url,
    ):
        response = user_api_client.get(list_url)
        facets = response.data["facets"] if "facets" in response.data else response.data

        assert response.status_code == 200
        assert "informationsystem" in "".join([key.lower() for key in facets])

    def test_list_for_unauthenticated(
        self,
        api_client,
        list_url,
    ):
        response = api_client.get(list_url)
        facets = response.data["facets"] if "facets" in response.data else response.data

        assert response.status_code == 200
        assert "informationsystem" not in "".join([key.lower() for key in facets])


@pytest.mark.django_db
def test_unauthenticated_search_hides_fields_when_verbose_name_is_translated(
    api_client, record, record_2, isolated_attribute_validations, monkeypatch
):
    monkeypatch.setattr(Record._meta, "verbose_name", "asiakirja")
    system = {
        "key": "SYS-1",
        "name": "Secret system",
        "logical_name": "Secret logical name",
    }
    record.attributes = {
        "AdditionalInformation": "searchmarker",
        "InformationSystem": "secret legacy system",
        **{identifier: [dict(system)] for identifier in SYSTEM_FIELD_IDENTIFIERS},
    }
    record.save()
    record_2.attributes = {"AdditionalInformation": "searchmarker"}
    record_2.save()

    indexed_attributes = RecordDocument().prepare_attributes(record)
    assert all(
        f"record_{identifier}" in indexed_attributes
        for identifier in HIDDEN_ATTRIBUTE_IDENTIFIERS
    )
    assert all(
        is_hidden_attribute_key(f"asiakirja_{identifier}")
        for identifier in HIDDEN_ATTRIBUTE_IDENTIFIERS
    )
    RecordDocument().update(record)
    RecordDocument().update(record_2)
    RecordDocument._index.refresh()

    response = api_client.get(RECORD_LIST_URL, HTTP_ACCEPT_LANGUAGE="fi")

    assert response.status_code == 200
    results = response.data["results"] if "results" in response.data else response.data
    result_ids = {result["id"] for result in results}
    assert {record.uuid.hex, record_2.uuid.hex}.issubset(result_ids)

    record_result = next(
        result for result in results if result["id"] == record.uuid.hex
    )
    assert not any(is_hidden_attribute_key(key) for key in record_result["attributes"])

    facets = response.data.get("facets", response.data)
    assert not any(is_hidden_attribute_key(key) for key in facets)

    filter_values = {
        "InformationSystem": "secret legacy system",
        **{identifier: str([system]) for identifier in SYSTEM_FIELD_IDENTIFIERS},
    }
    for identifier, value in filter_values.items():
        filtered_response = api_client.get(
            RECORD_LIST_URL,
            {f"record_{identifier}": value},
            HTTP_ACCEPT_LANGUAGE="fi",
        )

        assert filtered_response.status_code == 200
        filtered_results = (
            filtered_response.data["results"]
            if "results" in filtered_response.data
            else filtered_response.data
        )
        assert {result["id"] for result in filtered_results} == result_ids


@pytest.mark.django_db
class TestSystemFieldSearch:
    def test_system_fields_are_indexed_and_searchable_by_name(
        self, user_api_client, api_client, record, record_2
    ):
        system_fields = {
            "RegistrationSystem": [
                {
                    "key": "regkeyunique001",
                    "name": "regnameunique001",
                    "logical_name": "reglogicalunique001",
                },
                {
                    "key": "regkeyunique002",
                    "name": "regnameunique002 with several words",
                    "logical_name": "reglogicalunique002",
                },
            ],
            "StorageSystem": [
                {
                    "key": "storekeyunique001",
                    "name": "storenameunique001",
                    "logical_name": "storelogicalunique001",
                }
            ],
            "ArchivingSystem": [
                {
                    "key": "archivekeyunique001",
                    "name": "archivenameunique001",
                    "logical_name": "archivelogicalunique001",
                }
            ],
        }
        record.attributes = system_fields
        with translation.override("fi"):
            record.save()
            indexed_attributes = RecordDocument().prepare_attributes(record)
            RecordDocument().update(record)
        expected_names = {
            identifier: [system["name"] for system in systems]
            for identifier, systems in system_fields.items()
        }
        expected_logical_names = {
            identifier: [system["logical_name"] for system in systems]
            for identifier, systems in system_fields.items()
        }
        expected_keys = {
            identifier: [system["key"] for system in systems]
            for identifier, systems in system_fields.items()
        }
        assert all(
            indexed_attributes[f"record_{identifier}"] == names
            for identifier, names in expected_names.items()
        )
        assert all(
            indexed_attributes[f"record_{identifier}+logical_name"] == logical_names
            for identifier, logical_names in expected_logical_names.items()
        )
        assert all(
            indexed_attributes[f"record_{identifier}+key"] == keys
            for identifier, keys in expected_keys.items()
        )
        assert not any(key.startswith("asiakirja_") for key in indexed_attributes)

        RecordDocument().update(record_2)
        RecordDocument._index.refresh()

        for identifier, systems in system_fields.items():
            for system in systems:
                for detail in ("name", "logical_name", "key"):
                    response = user_api_client.get(
                        RECORD_LIST_URL, {"search": system[detail]}
                    )
                    assert response.status_code == 200
                    results = (
                        response.data["results"]
                        if "results" in response.data
                        else response.data
                    )
                    assert record.uuid.hex in {result["id"] for result in results}

                for detail in ("name", "logical_name", "key"):
                    filter_field = (
                        f"record_{identifier}"
                        if detail == "name"
                        else f"record_{identifier}.{detail}"
                    )
                    response = user_api_client.get(
                        RECORD_LIST_URL, {filter_field: system[detail]}
                    )
                    assert response.status_code == 200
                    results = (
                        response.data["results"]
                        if "results" in response.data
                        else response.data
                    )
                    assert record.uuid.hex in {result["id"] for result in results}
                    assert record_2.uuid.hex not in {result["id"] for result in results}

        response = user_api_client.get(
            RECORD_LIST_URL,
            {"record_RegistrationSystem": "regnameunique002 with several words"},
        )
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        assert record.uuid.hex in {result["id"] for result in results}

        for invalid_value in (
            "regkeyunique001",
            "reglogicalunique001",
            "name",
        ):
            response = user_api_client.get(
                RECORD_LIST_URL,
                {"record_RegistrationSystem": invalid_value},
            )
            assert response.status_code == 200
            results = (
                response.data["results"]
                if "results" in response.data
                else response.data
            )
            assert record.uuid.hex not in {result["id"] for result in results}

        response = user_api_client.get(RECORD_LIST_URL)
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        record_result = next(
            result for result in results if result["id"] == record.uuid.hex
        )
        for identifier, names in expected_names.items():
            attributes = record_result["attributes"]
            assert attributes[f"record_{identifier}"] == names
            assert f"record_{identifier}.logical_name" not in attributes
            assert f"record_{identifier}.key" not in attributes

        facets = response.data["facets"]
        for identifier, names in expected_names.items():
            buckets = facets[f"_attribute_record_{identifier}"]["buckets"]
            facet_values = {bucket["key"] for bucket in buckets}
            assert facet_values >= set(names)
            assert not facet_values.intersection(expected_logical_names[identifier])
            assert not facet_values.intersection(expected_keys[identifier])

        response = api_client.get(RECORD_LIST_URL)
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        anonymous_result = next(
            result for result in results if result["id"] == record.uuid.hex
        )
        assert not any(
            is_hidden_attribute_key(key) for key in anonymous_result["attributes"]
        )
        anonymous_facets = response.data.get("facets", response.data)
        assert all(
            f"_attribute_record_{identifier}" not in anonymous_facets
            for identifier in SYSTEM_FIELD_IDENTIFIERS
        )
        private_values = [
            value
            for systems in system_fields.values()
            for system in systems
            for value in (system["name"], system["key"])
        ]
        assert not any(value in str(response.data) for value in private_values)
        unfiltered_ids = {result["id"] for result in results}
        for system in (
            system for systems in system_fields.values() for system in systems
        ):
            for detail in ("name", "logical_name", "key"):
                response = api_client.get(RECORD_LIST_URL, {"search": system[detail]})
                assert response.status_code == 200
                results = (
                    response.data["results"]
                    if "results" in response.data
                    else response.data
                )
                assert record.uuid.hex not in {result["id"] for result in results}

        for identifier, systems in system_fields.items():
            for system in systems:
                for filter_field, value in (
                    (f"record_{identifier}", system["name"]),
                    (f"record_{identifier}.logical_name", system["logical_name"]),
                    (f"record_{identifier}.key", system["key"]),
                ):
                    filtered_response = api_client.get(
                        RECORD_LIST_URL, {filter_field: value}
                    )
                    assert filtered_response.status_code == 200
                    filtered_results = (
                        filtered_response.data["results"]
                        if "results" in filtered_response.data
                        else filtered_response.data
                    )
                    assert {
                        result["id"] for result in filtered_results
                    } == unfiltered_ids

    def test_maximum_length_system_name_is_filterable_and_faceted(
        self, user_api_client, record
    ):
        name = "x" * 256
        record.attributes = {
            "RegistrationSystem": [
                {"key": "SYS-LONG", "name": name, "logical_name": ""}
            ]
        }
        record.save()
        RecordDocument().update(record)
        RecordDocument._index.refresh()

        response = user_api_client.get(
            RECORD_LIST_URL, {"record_RegistrationSystem": name}
        )
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        assert record.uuid.hex in {result["id"] for result in results}

        facets = response.data["facets"]
        buckets = facets["_attribute_record_RegistrationSystem"]["buckets"]
        assert name in {bucket["key"] for bucket in buckets}

        overlong_name = "x" * 257
        record.attributes = {
            "RegistrationSystem": [
                {"key": "SYS-TOO-LONG", "name": overlong_name, "logical_name": ""}
            ]
        }
        indexed_attributes = RecordDocument().prepare_attributes(record)
        assert "record_RegistrationSystem" not in indexed_attributes

        record.save()
        RecordDocument().update(record)
        RecordDocument._index.refresh()
        response = user_api_client.get(
            RECORD_LIST_URL,
            {"record_RegistrationSystem": overlong_name},
        )
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        assert record.uuid.hex not in {result["id"] for result in results}

        facets = response.data["facets"]
        buckets = facets["_attribute_record_RegistrationSystem"]["buckets"]
        assert overlong_name not in {bucket["key"] for bucket in buckets}

    def test_system_without_logical_name_is_indexed(self, user_api_client, record):
        record.attributes = {
            "RegistrationSystem": [
                {
                    "key": "uniquesyskey9001",
                    "name": "System Without Logical Name",
                    "logical_name": "",
                }
            ]
        }
        record.save()

        indexed_attributes = RecordDocument().prepare_attributes(record)
        assert indexed_attributes["record_RegistrationSystem"] == [
            "System Without Logical Name"
        ]
        assert indexed_attributes["record_RegistrationSystem+key"] == [
            "uniquesyskey9001"
        ]
        assert "record_RegistrationSystem+logical_name" not in indexed_attributes

        RecordDocument().update(record)
        RecordDocument._index.refresh()
        for filter_field, value in (
            ("search", "System Without Logical Name"),
            ("search", "uniquesyskey9001"),
            ("record_RegistrationSystem.key", "uniquesyskey9001"),
        ):
            response = user_api_client.get(RECORD_LIST_URL, {filter_field: value})
            assert response.status_code == 200
            results = (
                response.data["results"]
                if "results" in response.data
                else response.data
            )
            assert record.uuid.hex in {result["id"] for result in results}

    def test_draft_plain_text_system_field_is_indexed_without_error(
        self, user_api_client, record
    ):
        record.attributes = {"RegistrationSystem": "draft plain text system"}
        record.save()

        indexed_attributes = RecordDocument().prepare_attributes(record)
        assert "record_RegistrationSystem" not in indexed_attributes

        RecordDocument().update(record)
        RecordDocument._index.refresh()

        response = user_api_client.get(RECORD_LIST_URL)
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        assert record.uuid.hex in {result["id"] for result in results}

        response = user_api_client.get(RECORD_LIST_URL, {"search": "draft"})
        assert response.status_code == 200
        results = (
            response.data["results"] if "results" in response.data else response.data
        )
        assert record.uuid.hex not in {result["id"] for result in results}
