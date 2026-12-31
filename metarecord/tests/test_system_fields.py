import pytest
from django.core.management import call_command
from rest_framework.reverse import reverse

from metarecord.models import Action, Attribute, Classification, Function, Phase, Record
from metarecord.models.predefined_attributes import SYSTEM_FIELD_IDENTIFIERS

ATTRIBUTE_LIST_URL = reverse("attribute-list")
ATTRIBUTE_SCHEMAS_URL = reverse("attribute-schemas")
FUNCTION_LIST_URL = reverse("function-list")

SYSTEM_FIELD_LEVELS = {
    SYSTEM_FIELD_IDENTIFIERS[0]: ("function", "phase", "action", "record"),
    SYSTEM_FIELD_IDENTIFIERS[1]: ("function", "phase", "action", "record"),
    SYSTEM_FIELD_IDENTIFIERS[2]: ("function", "record"),
}
SYSTEM_FIELD_LEVEL_CASES = [
    (identifier, level)
    for identifier, levels in SYSTEM_FIELD_LEVELS.items()
    for level in levels
]
SYSTEM_SELECTIONS = (
    {"key": "SYS-1", "name": "System one", "logical_name": "Logical one"},
    {"key": "SYS-2", "name": "System two", "logical_name": "Logical two"},
)
SYSTEM_SELECTIONS_WITHOUT_LOGICAL_NAMES = tuple(
    {**system, "logical_name": ""} for system in SYSTEM_SELECTIONS
)
SYSTEM_FIELD_VALUES = (
    pytest.param(
        [{"key": "SYS-1", "name": "System one", "logical_name": "Logical one"}],
        id="one-system",
    ),
    pytest.param(
        [
            {"key": "SYS-1", "name": "System one", "logical_name": "Logical one"},
            {"key": "SYS-2", "name": "System two", "logical_name": "Logical two"},
        ],
        id="several-systems",
    ),
    pytest.param(
        [{"key": "SYS-1", "name": "System one", "logical_name": ""}],
        id="empty-logical-name",
    ),
)


@pytest.fixture
def system_field_review_context(monkeypatch):
    call_command("create_attributes")
    for model in (Function, Phase, Action, Record):
        monkeypatch.setitem(model._attribute_validations, "required", ())
        monkeypatch.setitem(model._attribute_validations, "conditionally_required", {})
        monkeypatch.setitem(
            model._attribute_validations, "conditionally_disallowed", {}
        )
        monkeypatch.setitem(model._attribute_validations, "all_or_none", ())


def _function_detail_url(function):
    return reverse("function-detail", kwargs={"uuid": function.uuid})


def _set_only_system_attribute(
    function, phase, action, record, level, identifier, value
):
    elements = {
        "function": function,
        "phase": phase,
        "action": action,
        "record": record,
    }
    for element_level, element in elements.items():
        element.attributes = {identifier: value} if element_level == level else {}
        element.save(update_fields=("attributes",))


def _system_field_attributes(level, system_selections=SYSTEM_SELECTIONS):
    return {
        identifier: [dict(system) for system in system_selections]
        for identifier, levels in SYSTEM_FIELD_LEVELS.items()
        if level in levels
    }


def _draft_function_payload(classification, identifier, name, level):
    selected_system = {"key": "SYS-1", "name": name, "logical_name": ""}

    def attributes_for(element_level):
        if level == element_level:
            return {identifier: [dict(selected_system)]}
        return {}

    phase_data = {"attributes": attributes_for("phase"), "actions": []}
    if level in ("action", "record"):
        action_data = {"attributes": attributes_for("action"), "records": []}
        if level == "record":
            action_data["records"] = [{"attributes": attributes_for("record")}]
        phase_data["actions"] = [action_data]

    return {
        "classification": {
            "id": classification.uuid.hex,
            "version": classification.version,
        },
        "attributes": attributes_for("function"),
        "phases": [] if level == "function" else [phase_data],
    }


def _get_system_field_for_level(function, identifier, level):
    element = function
    if level != "function":
        element = element.phases.first()
    if level in ("action", "record"):
        element = element.actions.first()
    if level == "record":
        element = element.records.first()
    return element.attributes[identifier]


def _contains_attribute_error(errors, identifier):
    if isinstance(errors, dict):
        if identifier in errors.get("attributes", {}):
            return True
        return any(
            _contains_attribute_error(value, identifier) for value in errors.values()
        )
    if isinstance(errors, (list, tuple)):
        return any(_contains_attribute_error(value, identifier) for value in errors)
    return False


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
    expected_system_schema = {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "minLength": 1},
                "name": {"type": "string", "minLength": 1, "maxLength": 256},
                "logical_name": {"type": "string"},
            },
            "required": ["key", "name", "logical_name"],
            "additionalProperties": False,
        },
    }
    expected_information_system_schema = {
        "anyOf": [
            {"type": "string"},
            {"type": "array", "items": {"type": "string"}},
        ]
    }

    for level in ("function", "phase", "action", "record"):
        properties = response.data[level]["properties"]
        assert properties["RegistrationSystem"] == expected_system_schema
        assert properties["StorageSystem"] == expected_system_schema
        assert properties["InformationSystem"] == expected_information_system_schema
        assert properties["AdditionalInformation"] == {"type": "string"}

    assert (
        response.data["function"]["properties"]["ArchivingSystem"]
        == expected_system_schema
    )
    assert "ArchivingSystem" not in response.data["phase"]["properties"]
    assert "ArchivingSystem" not in response.data["action"]["properties"]
    assert (
        response.data["record"]["properties"]["ArchivingSystem"]
        == expected_system_schema
    )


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


@pytest.mark.django_db
@pytest.mark.parametrize(("identifier", "level"), SYSTEM_FIELD_LEVEL_CASES)
@pytest.mark.parametrize("value", SYSTEM_FIELD_VALUES)
def test_system_fields_accept_selected_systems_on_allowed_levels(
    system_field_review_context,
    super_user_api_client,
    function,
    phase,
    action,
    record,
    identifier,
    level,
    value,
):
    _set_only_system_attribute(
        function, phase, action, record, level, identifier, value
    )

    response = super_user_api_client.patch(
        _function_detail_url(function),
        data={"state": Function.SENT_FOR_REVIEW},
        format="json",
    )

    assert response.status_code == 200, response.data


@pytest.mark.django_db
def test_system_field_accepts_name_at_maximum_length(
    system_field_review_context,
    super_user_api_client,
    function,
    phase,
    action,
    record,
):
    identifier = SYSTEM_FIELD_IDENTIFIERS[0]
    value = [{"key": "SYS-1", "name": "x" * 256, "logical_name": ""}]
    _set_only_system_attribute(
        function, phase, action, record, "function", identifier, value
    )

    response = super_user_api_client.patch(
        _function_detail_url(function),
        data={"state": Function.SENT_FOR_REVIEW},
        format="json",
    )

    assert response.status_code == 200, response.data


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("value", "expected_error"),
    [
        pytest.param("plain text", "Value must be a non-empty list.", id="plain-text"),
        pytest.param(
            {"key": "SYS-1", "name": "System one", "logical_name": ""},
            "Value must be a non-empty list.",
            id="single-object",
        ),
        pytest.param(
            [{"key": "SYS-1", "name": "System one"}],
            'Each object must contain exactly "key", "name" and "logical_name".',
            id="missing-property",
        ),
        pytest.param(
            [
                {
                    "key": "SYS-1",
                    "name": "System one",
                    "logical_name": "",
                    "extra": "not allowed",
                }
            ],
            'Each object must contain exactly "key", "name" and "logical_name".',
            id="extra-property",
        ),
        pytest.param(
            [{"key": 1, "name": "System one", "logical_name": ""}],
            "Each system property must be text.",
            id="non-text-property",
        ),
        pytest.param(
            [{"key": "", "name": "System one", "logical_name": ""}],
            "System key must not be empty.",
            id="empty-key",
        ),
        pytest.param(
            [{"key": "SYS-1", "name": "", "logical_name": ""}],
            "System name must not be empty.",
            id="empty-name",
        ),
        pytest.param(
            [{"key": "SYS-1", "name": "x" * 257, "logical_name": ""}],
            "System name must not exceed 256 characters.",
            id="name-too-long",
        ),
        pytest.param(
            [{"key": "SYS-1", "name": "System one", "logical_name": "x" * 257}],
            "System logical_name must not exceed 256 characters.",
            id="logical-name-too-long",
        ),
        pytest.param(
            [{"key": "x" * 257, "name": "System one", "logical_name": ""}],
            "System key must not exceed 256 characters.",
            id="key-too-long",
        ),
    ],
)
def test_invalid_system_field_values_are_rejected_when_sent_for_review(
    system_field_review_context,
    super_user_api_client,
    function,
    phase,
    action,
    record,
    value,
    expected_error,
):
    identifier = SYSTEM_FIELD_IDENTIFIERS[0]
    _set_only_system_attribute(
        function, phase, action, record, "function", identifier, value
    )

    response = super_user_api_client.patch(
        _function_detail_url(function),
        data={"state": Function.SENT_FOR_REVIEW},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["attributes"][identifier] == [expected_error]


@pytest.mark.django_db
@pytest.mark.parametrize("level", ("phase", "action"))
def test_archiving_system_is_rejected_on_disallowed_levels(
    system_field_review_context,
    super_user_api_client,
    function,
    phase,
    action,
    record,
    level,
):
    identifier = SYSTEM_FIELD_IDENTIFIERS[2]
    value = [{"key": "SYS-1", "name": "System one", "logical_name": ""}]
    _set_only_system_attribute(
        function, phase, action, record, level, identifier, value
    )

    response = super_user_api_client.patch(
        _function_detail_url(function),
        data={"state": Function.SENT_FOR_REVIEW},
        format="json",
    )

    assert response.status_code == 400
    assert _contains_attribute_error(response.data, identifier)


@pytest.mark.django_db
def test_draft_can_be_saved_with_plain_text_in_system_field(
    system_field_review_context,
    super_user_api_client,
    classification_2,
):
    response = super_user_api_client.post(
        FUNCTION_LIST_URL,
        data={
            "classification": {
                "id": classification_2.uuid.hex,
                "version": classification_2.version,
            },
            "attributes": {SYSTEM_FIELD_IDENTIFIERS[0]: "legacy draft text"},
            "phases": [],
        },
        format="json",
    )

    assert response.status_code == 201, response.data
    assert (
        response.data["attributes"][SYSTEM_FIELD_IDENTIFIERS[0]] == "legacy draft text"
    )


@pytest.mark.django_db
@pytest.mark.parametrize("operation", ("create", "update"))
@pytest.mark.parametrize("level", ("function", "phase", "action", "record"))
@pytest.mark.parametrize(("name_length", "valid"), ((256, True), (257, False)))
def test_draft_create_and_update_enforce_system_name_length(
    system_field_review_context,
    super_user_api_client,
    classification_2,
    function,
    operation,
    level,
    name_length,
    valid,
):
    identifier = SYSTEM_FIELD_IDENTIFIERS[0]
    name = "x" * name_length
    classification = (
        classification_2 if operation == "create" else function.classification
    )
    payload = _draft_function_payload(classification, identifier, name, level)
    original_function_count = Function.objects.filter(uuid=function.uuid).count()

    if operation == "create":
        response = super_user_api_client.post(
            FUNCTION_LIST_URL, data=payload, format="json"
        )
        expected_status = 201 if valid else 400
    else:
        response = super_user_api_client.put(
            _function_detail_url(function), data=payload, format="json"
        )
        expected_status = 200 if valid else 400

    assert response.status_code == expected_status, response.data

    if valid:
        saved_function = (
            Function.objects.get(classification=classification_2)
            if operation == "create"
            else Function.objects.latest_version().get(uuid=function.uuid)
        )
        assert (
            _get_system_field_for_level(saved_function, identifier, level)[0]["name"]
            == name
        )
    else:
        assert "256" in str(response.data)
        if operation == "create":
            assert not Function.objects.filter(classification=classification_2).exists()
        else:
            assert (
                Function.objects.filter(uuid=function.uuid).count()
                == original_function_count
            )


@pytest.mark.django_db
@pytest.mark.parametrize("level", ("function", "phase", "action", "record"))
@pytest.mark.parametrize("identifier", SYSTEM_FIELD_IDENTIFIERS)
def test_empty_system_field_lists_are_removed_on_save(
    function, phase, action, record, level, identifier
):
    element = {
        "function": function,
        "phase": phase,
        "action": action,
        "record": record,
    }[level]
    element.attributes = {identifier: []}
    element.save(update_fields=("attributes",))
    element.refresh_from_db()

    assert identifier not in element.attributes


@pytest.mark.django_db
def test_system_field_selections_are_saved_and_returned_in_order(
    system_field_review_context, super_user_api_client, classification_2
):
    attributes = {
        identifier: [dict(system) for system in SYSTEM_SELECTIONS]
        for identifier in SYSTEM_FIELD_IDENTIFIERS
    }
    response = super_user_api_client.post(
        FUNCTION_LIST_URL,
        data={
            "classification": {
                "id": classification_2.uuid.hex,
                "version": classification_2.version,
            },
            "attributes": attributes,
            "phases": [],
        },
        format="json",
    )

    assert response.status_code == 201, response.data
    function = Function.objects.get(classification=classification_2)
    read_response = super_user_api_client.get(_function_detail_url(function))

    assert read_response.status_code == 200
    read_attributes = read_response.data["attributes"]
    expected_selections = [dict(system) for system in SYSTEM_SELECTIONS]
    for identifier in SYSTEM_FIELD_IDENTIFIERS:
        assert read_attributes[identifier] == expected_selections
    assert {
        read_attributes[identifier][0]["key"] for identifier in SYSTEM_FIELD_IDENTIFIERS
    } == {"SYS-1"}


@pytest.mark.django_db
def test_system_field_selections_survive_new_classification_version_copy(
    system_field_review_context,
    super_user_api_client,
    classification,
    function,
    phase,
    action,
    record,
):
    elements = {
        "function": function,
        "phase": phase,
        "action": action,
        "record": record,
    }
    expected_attributes = {}
    for level, element in elements.items():
        system_attributes = _system_field_attributes(level)
        element.attributes.update(system_attributes)
        element.save(update_fields=("attributes",))
        expected_attributes[level] = {
            identifier: element.attributes[identifier]
            for identifier in system_attributes
        }

    classification_v2 = Classification.objects.create(
        uuid=classification.uuid,
        title="test classification v2",
        code=classification.code,
        function_allowed=classification.function_allowed,
    )
    response = super_user_api_client.post(
        FUNCTION_LIST_URL,
        data={
            "classification": {
                "id": classification_v2.uuid.hex,
                "version": classification_v2.version,
            }
        },
        format="json",
    )

    assert response.status_code == 201, response.data
    copied_function = Function.objects.get(classification=classification_v2)
    copied_phase = copied_function.phases.get(index=phase.index)
    copied_action = copied_phase.actions.get(index=action.index)
    copied_record = copied_action.records.get(index=record.index)
    copied_elements = {
        "function": copied_function,
        "phase": copied_phase,
        "action": copied_action,
        "record": copied_record,
    }

    for level, element in copied_elements.items():
        assert {
            identifier: element.attributes[identifier]
            for identifier in expected_attributes[level]
        } == expected_attributes[level]

    read_response = super_user_api_client.get(_function_detail_url(copied_function))
    assert read_response.status_code == 200
    read_function = read_response.data
    assert {
        identifier: read_function["attributes"][identifier]
        for identifier in expected_attributes["function"]
    } == expected_attributes["function"]
    assert len(read_function["phases"]) == 1
    phase_data = read_function["phases"][0]
    assert {
        identifier: phase_data["attributes"][identifier]
        for identifier in expected_attributes["phase"]
    } == expected_attributes["phase"]

    assert len(phase_data["actions"]) == 1
    action_data = phase_data["actions"][0]
    assert {
        identifier: action_data["attributes"][identifier]
        for identifier in expected_attributes["action"]
    } == expected_attributes["action"]

    assert len(action_data["records"]) == 1
    record_data = action_data["records"][0]
    assert {
        identifier: record_data["attributes"][identifier]
        for identifier in expected_attributes["record"]
    } == expected_attributes["record"]


@pytest.mark.django_db
@pytest.mark.parametrize(("identifier", "level"), SYSTEM_FIELD_LEVEL_CASES)
def test_system_filter_matches_selected_name_on_every_allowed_level(
    user_api_client,
    function,
    phase,
    action,
    record,
    identifier,
    level,
):
    function.state = Function.APPROVED
    function.save(update_fields=("state",))
    _set_only_system_attribute(
        function,
        phase,
        action,
        record,
        level,
        identifier,
        [dict(SYSTEM_SELECTIONS[0])],
    )

    response = user_api_client.get(FUNCTION_LIST_URL, {"system": "System one"})

    assert response.status_code == 200
    assert [item["id"] for item in response.data["results"]] == [function.uuid.hex]


@pytest.mark.django_db
def test_system_filter_returns_a_function_only_once_when_system_is_repeated(
    user_api_client, function, phase, action, record
):
    function.state = Function.APPROVED
    function.attributes = _system_field_attributes("function")
    function.save(update_fields=("state", "attributes"))
    phase.attributes = _system_field_attributes("phase")
    phase.save(update_fields=("attributes",))
    action.attributes = _system_field_attributes("action")
    action.save(update_fields=("attributes",))
    record.attributes = _system_field_attributes("record")
    record.save(update_fields=("attributes",))

    response = user_api_client.get(FUNCTION_LIST_URL, {"system": "System one"})

    assert response.status_code == 200
    assert [item["id"] for item in response.data["results"]] == [function.uuid.hex]


@pytest.mark.django_db
@pytest.mark.parametrize(("identifier", "level"), SYSTEM_FIELD_LEVEL_CASES)
@pytest.mark.parametrize("property_name", ("logical_name", "key"))
def test_system_filter_matches_selected_system_details_on_every_allowed_level(
    user_api_client, function, phase, action, record, identifier, level, property_name
):
    function.state = Function.APPROVED
    _set_only_system_attribute(
        function,
        phase,
        action,
        record,
        level,
        identifier,
        [dict(SYSTEM_SELECTIONS[0])],
    )
    function.save(update_fields=("state",))

    response = user_api_client.get(
        FUNCTION_LIST_URL,
        {"system": SYSTEM_SELECTIONS[0][property_name]},
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.data["results"]] == [function.uuid.hex]


@pytest.mark.django_db
@pytest.mark.parametrize("value", ("logical_name", "name", "key", "Logical"))
def test_system_filter_does_not_match_system_property_names_or_partial_values(
    user_api_client, function, value
):
    function.state = Function.APPROVED
    function.attributes = {SYSTEM_FIELD_IDENTIFIERS[0]: [dict(SYSTEM_SELECTIONS[0])]}
    function.save(update_fields=("state", "attributes"))

    response = user_api_client.get(FUNCTION_LIST_URL, {"system": value})

    assert response.status_code == 200
    assert response.data["results"] == []


@pytest.mark.django_db
@pytest.mark.parametrize("level", ("function", "phase", "action", "record"))
@pytest.mark.parametrize(
    "legacy_value",
    (
        pytest.param("Legacy system", id="text"),
        pytest.param(["Legacy system", "Another legacy system"], id="list"),
    ),
)
def test_system_filter_matches_legacy_information_system_on_every_level(
    user_api_client, function, phase, action, record, level, legacy_value
):
    function.state = Function.APPROVED
    function.save(update_fields=("state",))
    _set_only_system_attribute(
        function, phase, action, record, level, "InformationSystem", legacy_value
    )

    response = user_api_client.get(FUNCTION_LIST_URL, {"system": "Legacy system"})

    assert response.status_code == 200
    assert [item["id"] for item in response.data["results"]] == [function.uuid.hex]


@pytest.mark.django_db
def test_system_filter_uses_the_latest_function_version(
    user_api_client, classification
):
    older_function = Function.objects.create(
        classification=classification,
        state=Function.APPROVED,
        attributes={SYSTEM_FIELD_IDENTIFIERS[0]: [dict(SYSTEM_SELECTIONS[0])]},
    )
    latest_function = Function.objects.create(
        classification=classification,
        attributes={},
    )
    assert latest_function.version > older_function.version

    response = user_api_client.get(FUNCTION_LIST_URL, {"system": "System one"})

    assert response.status_code == 200
    assert response.data["results"] == []


@pytest.mark.django_db
def test_system_filter_ignores_malformed_draft_values_without_error(
    user_api_client, function
):
    function.attributes = {SYSTEM_FIELD_IDENTIFIERS[0]: "plain text"}
    function.save(update_fields=("attributes",))

    response = user_api_client.get(FUNCTION_LIST_URL, {"system": "System one"})

    assert response.status_code == 200
    assert response.data["results"] == []


@pytest.mark.django_db
def test_system_filter_has_no_effect_for_unauthenticated_users(
    api_client, function, second_function
):
    function.state = Function.APPROVED
    function.attributes = {SYSTEM_FIELD_IDENTIFIERS[0]: [dict(SYSTEM_SELECTIONS[0])]}
    function.save(update_fields=("state", "attributes"))
    second_function.state = Function.APPROVED
    second_function.save(update_fields=("state",))

    response = api_client.get(FUNCTION_LIST_URL, {"system": "System one"})

    assert response.status_code == 200
    assert {item["id"] for item in response.data["results"]} == {
        function.uuid.hex,
        second_function.uuid.hex,
    }


@pytest.mark.django_db
def test_system_filter_has_no_effect_for_unauthenticated_jhs_export(
    api_client, function, second_function
):
    function.state = Function.APPROVED
    function.attributes = {SYSTEM_FIELD_IDENTIFIERS[0]: [dict(SYSTEM_SELECTIONS[0])]}
    function.save(update_fields=("state", "attributes"))
    second_function.state = Function.APPROVED
    second_function.save(update_fields=("state",))

    response = api_client.get("/export/", {"system": "Logical one"})

    assert response.status_code == 200
    assert b"00 00" in response.content
    assert b"00 01" in response.content


def _assert_system_field_visibility(
    attributes, level, authenticated, system_selections=SYSTEM_SELECTIONS
):
    expected = _system_field_attributes(level, system_selections)
    if authenticated:
        visible = expected
    else:
        visible = {
            identifier: [
                {"logical_name": system["logical_name"]}
                for system in systems
                if system["logical_name"]
            ]
            for identifier, systems in expected.items()
            if any(system["logical_name"] for system in systems)
        }

    assert {identifier: attributes[identifier] for identifier in visible} == visible
    assert not (expected.keys() - visible.keys()) & attributes.keys()


def _assert_no_private_system_details(data):
    response_text = str(data)
    for system in SYSTEM_SELECTIONS:
        assert system["name"] not in response_text
        assert system["key"] not in response_text
    assert "InformationSystem" not in response_text
    assert "private legacy system text" not in response_text


def _assert_nested_system_field_visibility(
    data, authenticated, system_selections=SYSTEM_SELECTIONS
):
    _assert_system_field_visibility(
        data["attributes"], "function", authenticated, system_selections
    )
    assert len(data["phases"]) == 1
    phase_data = data["phases"][0]
    _assert_system_field_visibility(
        phase_data["attributes"], "phase", authenticated, system_selections
    )
    assert len(phase_data["actions"]) == 1
    action_data = phase_data["actions"][0]
    _assert_system_field_visibility(
        action_data["attributes"], "action", authenticated, system_selections
    )
    assert len(action_data["records"]) == 1
    record_data = action_data["records"][0]
    _assert_system_field_visibility(
        record_data["attributes"], "record", authenticated, system_selections
    )
    if not authenticated:
        _assert_no_private_system_details(data)


@pytest.mark.django_db
@pytest.mark.parametrize("authenticated", (False, True))
@pytest.mark.parametrize(
    "system_selections",
    (SYSTEM_SELECTIONS, SYSTEM_SELECTIONS_WITHOUT_LOGICAL_NAMES),
    ids=("with-logical-names", "without-logical-names"),
)
def test_system_fields_are_reduced_for_unauthenticated_api_responses(
    api_client,
    user_api_client,
    function,
    phase,
    action,
    record,
    classification,
    template,
    authenticated,
    system_selections,
):
    client = user_api_client if authenticated else api_client
    assert not user_api_client.user.has_perm(Function.CAN_EDIT)

    function.state = Function.APPROVED
    function.attributes = _system_field_attributes("function", system_selections)
    function.attributes["InformationSystem"] = "private legacy system text"
    function.save(update_fields=("state", "attributes"))
    phase.attributes = _system_field_attributes("phase", system_selections)
    phase.attributes["InformationSystem"] = "private legacy system text"
    phase.save(update_fields=("attributes",))
    action.attributes = _system_field_attributes("action", system_selections)
    action.attributes["InformationSystem"] = "private legacy system text"
    action.save(update_fields=("attributes",))
    record.attributes = _system_field_attributes("record", system_selections)
    record.attributes["InformationSystem"] = "private legacy system text"
    record.save(update_fields=("attributes",))
    template.attributes = _system_field_attributes("function", system_selections)
    template.attributes["InformationSystem"] = "private legacy system text"
    template.save(update_fields=("attributes",))

    function_list = client.get(FUNCTION_LIST_URL)
    assert function_list.status_code == 200
    function_list_data = next(
        item
        for item in function_list.data["results"]
        if item["id"] == function.uuid.hex
    )
    _assert_system_field_visibility(
        function_list_data["attributes"],
        "function",
        authenticated,
        system_selections,
    )
    if not authenticated:
        _assert_no_private_system_details(function_list_data)

    function_detail = client.get(_function_detail_url(function))
    assert function_detail.status_code == 200
    _assert_nested_system_field_visibility(
        function_detail.data, authenticated, system_selections
    )

    record_detail = client.get(reverse("record-detail", kwargs={"uuid": record.uuid}))
    assert record_detail.status_code == 200
    _assert_system_field_visibility(
        record_detail.data["attributes"], "record", authenticated, system_selections
    )
    if not authenticated:
        _assert_no_private_system_details(record_detail.data)

    classification_detail_url = reverse(
        "classification-detail", kwargs={"uuid": classification.uuid}
    )
    classification_detail = client.get(classification_detail_url)
    assert classification_detail.status_code == 200
    _assert_system_field_visibility(
        classification_detail.data["function_attributes"],
        "function",
        authenticated,
        system_selections,
    )
    if not authenticated:
        _assert_no_private_system_details(classification_detail.data)

    related_classification = client.get(
        classification_detail_url, {"include_related": "true"}
    )
    assert related_classification.status_code == 200
    _assert_system_field_visibility(
        related_classification.data["function_attributes"],
        "function",
        authenticated,
        system_selections,
    )
    if not authenticated:
        _assert_no_private_system_details(related_classification.data)
    assert len(related_classification.data["phases"]) == 1
    _assert_nested_system_field_visibility(
        {
            "attributes": related_classification.data["function_attributes"],
            "phases": related_classification.data["phases"],
        },
        authenticated,
        system_selections,
    )

    template_list = client.get(reverse("template-list"))
    assert template_list.status_code == 200
    template_list_data = next(
        item
        for item in template_list.data["results"]
        if item["id"] == template.uuid.hex
    )
    _assert_system_field_visibility(
        template_list_data["attributes"], "function", authenticated, system_selections
    )
    if not authenticated:
        _assert_no_private_system_details(template_list_data)

    template_detail = client.get(
        reverse("template-detail", kwargs={"uuid": template.uuid})
    )
    assert template_detail.status_code == 200
    _assert_system_field_visibility(
        template_detail.data["attributes"], "function", authenticated, system_selections
    )
    if not authenticated:
        _assert_no_private_system_details(template_detail.data)
