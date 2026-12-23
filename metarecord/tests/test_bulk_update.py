import uuid
from datetime import date

import pytest
from django.core.exceptions import ObjectDoesNotExist
from rest_framework.reverse import reverse

from metarecord.models import Action, Function, Phase, Record
from metarecord.models.bulk_update import BulkUpdate
from metarecord.models.predefined_attributes import (
    HIDDEN_ATTRIBUTE_IDENTIFIERS,
    SYSTEM_FIELD_IDENTIFIERS,
)
from metarecord.tests.utils import get_bulk_update_function_key


@pytest.mark.django_db
def test_simple_bulk_update_approve(super_user, bulk_update, function, second_function):
    function_1_key = get_bulk_update_function_key(function)
    function_2_key = get_bulk_update_function_key(second_function)
    bulk_update.changes = {
        function_1_key: {
            "attributes": {"TypeSpecifier": "bulk updated test thing"},
        },
        function_2_key: {
            "attributes": {"TypeSpecifier": "bulk updated test thing"},
        },
    }
    bulk_update.save(update_fields=["changes"])

    bulk_update.approve(super_user)
    updated_functions = Function.objects.filter(bulk_update=bulk_update)
    bulk_update.refresh_from_db()

    assert bulk_update.is_approved
    assert bulk_update.approved_by == super_user
    assert bulk_update._approved_by == "Kurt Sloane"
    assert Function.objects.count() == 4  # Old versions should still exist
    assert updated_functions.count() == 2

    for updated_function in updated_functions:
        assert updated_function.attributes == {
            "TypeSpecifier": "bulk updated test thing"
        }


@pytest.mark.django_db
def test_bulk_update_valid_dates(super_user, bulk_update, function):
    function.valid_from = date(2018, 1, 1)
    function.valid_to = date(2019, 1, 1)
    function.save(update_fields=["valid_from", "valid_to"])

    function_1_key = get_bulk_update_function_key(function)
    bulk_update.changes = {
        function_1_key: {
            "valid_from": "2019-04-01",
            "valid_to": "2019-05-01",
        },
    }
    bulk_update.save(update_fields=["changes"])

    bulk_update.approve(super_user)
    updated_function = Function.objects.filter(bulk_update=bulk_update).first()

    assert bulk_update.is_approved
    assert updated_function.valid_from == date(2019, 4, 1)
    assert updated_function.valid_to == date(2019, 5, 1)


@pytest.mark.django_db
def test_nested_bulk_update_approve(
    super_user, bulk_update, function, phase, action, record
):
    function_key = get_bulk_update_function_key(function)
    attributes = {"TypeSpecifier": "bulk updated test thing"}
    bulk_update.changes = {
        function_key: {
            "attributes": attributes,
            "phases": {
                phase.uuid.hex: {
                    "attributes": attributes,
                    "actions": {
                        action.uuid.hex: {
                            "attributes": attributes,
                            "records": {
                                record.uuid.hex: {
                                    "attributes": attributes,
                                },
                            },
                        },
                    },
                },
            },
        },
    }
    bulk_update.save(update_fields=["changes"])

    bulk_update.approve(super_user)
    updated_function = Function.objects.get(bulk_update=bulk_update)
    updated_phase = updated_function.phases.first()
    updated_action = updated_phase.actions.first()
    updated_record = updated_action.records.first()

    assert bulk_update.is_approved
    assert bulk_update.approved_by == super_user
    assert updated_function.attributes == attributes
    assert updated_phase.attributes == attributes
    assert updated_action.attributes == attributes
    assert updated_record.attributes == attributes


@pytest.mark.parametrize("location", ("function", "phase", "action", "record"))
@pytest.mark.django_db
def test_invalid_bulk_update_approve(
    super_user, bulk_update, function, phase, action, record, location
):
    function_key = get_bulk_update_function_key(function)
    attributes = {"TypeSpecifier": "bulk updated test thing"}
    records = {
        record.uuid.hex: {
            "attributes": attributes,
        },
    }
    actions = {
        action.uuid.hex: {
            "attributes": attributes,
            "records": records,
        },
    }
    phases = {
        phase.uuid.hex: {
            "attributes": attributes,
            "actions": actions,
        },
    }
    changes = {
        function_key: {
            "attributes": attributes,
            "phases": phases,
        },
    }

    invalid_uuid = uuid.uuid4().hex

    if location == "function":
        changes["{}__1".format(invalid_uuid)] = {"attributes": attributes}
    elif location == "phase":
        phases[invalid_uuid] = {"attributes": attributes}
    elif location == "action":
        actions[invalid_uuid] = {"attributes": attributes}
    elif location == "record":
        records[invalid_uuid] = {"attributes": attributes}

    bulk_update.changes = changes
    bulk_update.save(update_fields=["changes"])

    function_count = Function.objects.count()
    phase_count = Phase.objects.count()
    action_count = Action.objects.count()
    record_count = Record.objects.count()

    exception_type = AttributeError if location == "function" else ObjectDoesNotExist

    with pytest.raises(exception_type):
        bulk_update.approve(super_user)

    bulk_update.refresh_from_db()

    # Check that nothing has been written to the database
    assert not bulk_update.is_approved
    assert not bulk_update.approved_by
    assert bulk_update.state == Function.DRAFT
    assert not Function.objects.filter(
        uuid=function.uuid, version__gt=function.version
    ).exists()
    assert Function.objects.count() == function_count
    assert Phase.objects.count() == phase_count
    assert Action.objects.count() == action_count
    assert Record.objects.count() == record_count


@pytest.mark.django_db
def test_bulk_update_persistent_user_name_fields(user, super_user):
    bulk_update = BulkUpdate.objects.create(
        description="Lorem ipsum dolor sit amet",
        state=Function.DRAFT,
        changes={},
        created_by=user,
        modified_by=user,
    )
    bulk_update.approve(super_user)
    user.delete()
    super_user.delete()
    bulk_update.refresh_from_db()
    bulk_update.save()  # Save should not affect _approved_by, _created_by, and _modified_by contents

    assert not bulk_update.approved_by
    assert bulk_update._approved_by == "Kurt Sloane"
    assert not bulk_update.created_by
    assert bulk_update._created_by == "John Rambo"
    assert not bulk_update.modified_by
    assert bulk_update._modified_by == "John Rambo"


def _get_nested_attributes(changes):
    for change in changes.values():
        yield change["attributes"]
        for child_name in ("phases", "actions", "records"):
            children = change.get(child_name, {})
            yield from _get_nested_attributes(children)


def _changes_for_attribute(function, phase, action, record, level, identifier, value):
    function_key = get_bulk_update_function_key(function)
    changes = {function_key: {}}

    if level == "function":
        target = changes[function_key]
    elif level == "phase":
        target = (
            changes[function_key]
            .setdefault("phases", {})
            .setdefault(phase.uuid.hex, {})
        )
    elif level == "action":
        target = (
            changes[function_key]
            .setdefault("phases", {})
            .setdefault(phase.uuid.hex, {})
            .setdefault("actions", {})
            .setdefault(action.uuid.hex, {})
        )
    else:
        target = (
            changes[function_key]
            .setdefault("phases", {})
            .setdefault(phase.uuid.hex, {})
            .setdefault("actions", {})
            .setdefault(action.uuid.hex, {})
            .setdefault("records", {})
            .setdefault(record.uuid.hex, {})
        )

    target["attributes"] = {identifier: value}
    return changes


@pytest.mark.parametrize("identifier", SYSTEM_FIELD_IDENTIFIERS)
@pytest.mark.parametrize("level", ("function", "phase", "action", "record"))
@pytest.mark.parametrize(
    "value",
    (
        pytest.param(
            [{"key": "SYS-1", "name": "System one", "logical_name": ""}],
            id="selected-system",
        ),
        pytest.param([], id="empty-value"),
    ),
)
@pytest.mark.django_db
def test_bulk_update_approval_rejects_system_fields(
    super_user_api_client,
    bulk_update,
    function,
    phase,
    action,
    record,
    identifier,
    level,
    value,
):
    bulk_update.changes = _changes_for_attribute(
        function, phase, action, record, level, identifier, value
    )
    bulk_update.save(update_fields=["changes"])
    function_count = Function.objects.count()
    phase_count = Phase.objects.count()
    action_count = Action.objects.count()
    record_count = Record.objects.count()

    response = super_user_api_client.post(
        reverse("bulkupdate-approve", kwargs={"pk": bulk_update.pk}),
        {},
        format="json",
    )

    assert response.status_code == 400
    assert identifier in str(response.data["errors"])

    bulk_update.refresh_from_db()
    assert not bulk_update.is_approved
    assert bulk_update.approved_by is None
    assert bulk_update.state == Function.DRAFT
    assert Function.objects.count() == function_count
    assert Phase.objects.count() == phase_count
    assert Action.objects.count() == action_count
    assert Record.objects.count() == record_count
    assert not Function.objects.filter(
        uuid=function.uuid, version__gt=function.version
    ).exists()


@pytest.mark.django_db
def test_bulk_update_approval_preserves_system_fields(
    super_user_api_client, bulk_update, function, phase, action, record
):
    selected_system = {
        "key": "SYS-1",
        "name": "System one",
        "logical_name": "Logical one",
    }

    def attributes_for(identifiers):
        return {identifier: [dict(selected_system)] for identifier in identifiers}

    function_attributes = attributes_for(SYSTEM_FIELD_IDENTIFIERS)
    phase_attributes = attributes_for(
        identifier
        for identifier in SYSTEM_FIELD_IDENTIFIERS
        if identifier != "ArchivingSystem"
    )
    action_attributes = attributes_for(
        identifier
        for identifier in SYSTEM_FIELD_IDENTIFIERS
        if identifier != "ArchivingSystem"
    )
    record_attributes = attributes_for(SYSTEM_FIELD_IDENTIFIERS)

    for element, attributes in (
        (function, function_attributes),
        (phase, phase_attributes),
        (action, action_attributes),
        (record, record_attributes),
    ):
        element.attributes = attributes
        element.save(update_fields=["attributes"])

    bulk_update.changes = {
        get_bulk_update_function_key(function): {
            "attributes": {"TypeSpecifier": "updated by bulk update"}
        }
    }
    bulk_update.save(update_fields=["changes"])

    response = super_user_api_client.post(
        reverse("bulkupdate-approve", kwargs={"pk": bulk_update.pk}),
        {},
        format="json",
    )

    assert response.status_code == 200
    bulk_update.refresh_from_db()
    assert bulk_update.is_approved

    updated_function = Function.objects.get(bulk_update=bulk_update)
    updated_phase = updated_function.phases.get(uuid=phase.uuid)
    updated_action = updated_phase.actions.get(uuid=action.uuid)
    updated_record = updated_action.records.get(uuid=record.uuid)

    assert updated_function.attributes == {
        **function_attributes,
        "TypeSpecifier": "updated by bulk update",
    }
    assert updated_phase.attributes == phase_attributes
    assert updated_action.attributes == action_attributes
    assert updated_record.attributes == record_attributes


@pytest.mark.parametrize("method", ("post", "put", "patch"))
@pytest.mark.parametrize("identifier", SYSTEM_FIELD_IDENTIFIERS)
@pytest.mark.parametrize("level", ("function", "phase", "action", "record"))
@pytest.mark.parametrize(
    "value",
    (
        pytest.param(
            [{"key": "SYS-1", "name": "System one", "logical_name": ""}],
            id="selected-system",
        ),
        pytest.param([], id="empty-value"),
    ),
)
@pytest.mark.django_db
def test_bulk_update_api_rejects_system_fields(
    super_user_api_client,
    bulk_update,
    function,
    phase,
    action,
    record,
    method,
    identifier,
    level,
    value,
):
    changes = _changes_for_attribute(
        function, phase, action, record, level, identifier, value
    )
    count_before = BulkUpdate.objects.count()

    if method == "post":
        url = reverse("bulkupdate-list")
        data = {
            "description": "System field changes are not allowed",
            "state": Function.DRAFT,
            "changes": changes,
        }
        response = super_user_api_client.post(url, data, format="json")
    else:
        original_changes = {
            get_bulk_update_function_key(function): {
                "attributes": {"TypeSpecifier": "unchanged"}
            }
        }
        bulk_update.changes = original_changes
        bulk_update.save(update_fields=["changes"])
        original_modified_at = bulk_update.modified_at
        original_modified_by_id = bulk_update.modified_by_id
        url = reverse("bulkupdate-detail", kwargs={"pk": bulk_update.pk})
        data = {"changes": changes}
        if method == "put":
            data.update(
                description=bulk_update.description,
                state=bulk_update.state,
            )
        response = getattr(super_user_api_client, method)(url, data, format="json")

    assert response.status_code == 400
    assert identifier in str(response.data)
    assert BulkUpdate.objects.count() == count_before

    if method != "post":
        bulk_update.refresh_from_db()
        assert bulk_update.changes == original_changes
        assert bulk_update.modified_at == original_modified_at
        assert bulk_update.modified_by_id == original_modified_by_id


@pytest.mark.parametrize("method", ("post", "put", "patch"))
@pytest.mark.django_db
def test_bulk_update_api_accepts_legacy_information_system(
    super_user_api_client, bulk_update, function, phase, action, record, method
):
    changes = _changes_for_attribute(
        function, phase, action, record, "function", "InformationSystem", "Legacy"
    )

    if method == "post":
        response = super_user_api_client.post(
            reverse("bulkupdate-list"),
            {
                "description": "Legacy field remains allowed",
                "state": Function.DRAFT,
                "changes": changes,
            },
            format="json",
        )
        assert response.status_code == 201
        assert BulkUpdate.objects.get(pk=response.data["id"]).changes == changes
    else:
        url = reverse("bulkupdate-detail", kwargs={"pk": bulk_update.pk})
        data = {"changes": changes}
        if method == "put":
            data.update(
                description=bulk_update.description,
                state=bulk_update.state,
            )
        response = getattr(super_user_api_client, method)(url, data, format="json")

        assert response.status_code == 200
        bulk_update.refresh_from_db()
        assert bulk_update.changes == changes


@pytest.mark.django_db
def test_bulk_update_hides_system_fields_from_anonymous_users(
    api_client, user_api_client, function, phase, action, record
):
    def attributes(level):
        result = {
            "TypeSpecifier": f"visible {level}",
            "InformationSystem": f"secret legacy {level}",
        }
        result.update(
            {
                identifier: [
                    {
                        "key": f"secret-key-{level}",
                        "name": f"secret-name-{level}",
                        "logical_name": f"secret-logical-name-{level}",
                    }
                ]
                for identifier in SYSTEM_FIELD_IDENTIFIERS
            }
        )
        return result

    changes = {
        get_bulk_update_function_key(function): {
            "attributes": attributes("function"),
            "phases": {
                phase.uuid.hex: {
                    "attributes": attributes("phase"),
                    "actions": {
                        action.uuid.hex: {
                            "attributes": attributes("action"),
                            "records": {
                                record.uuid.hex: {
                                    "attributes": attributes("record"),
                                }
                            },
                        }
                    },
                }
            },
        }
    }
    bulk_update = BulkUpdate.objects.create(
        description="System field visibility",
        state=Function.DRAFT,
        changes=changes,
    )
    list_url = reverse("bulkupdate-list")
    detail_url = reverse("bulkupdate-detail", kwargs={"pk": bulk_update.pk})

    anonymous_list_response = api_client.get(list_url)
    anonymous_detail_response = api_client.get(detail_url)
    user_list_response = user_api_client.get(list_url)
    user_detail_response = user_api_client.get(detail_url)

    assert anonymous_list_response.status_code == 200
    assert anonymous_detail_response.status_code == 200
    assert user_list_response.status_code == 200
    assert user_detail_response.status_code == 200

    anonymous_list_item = next(
        item
        for item in anonymous_list_response.data["results"]
        if item["id"] == bulk_update.pk.hex
    )
    for response_data in (anonymous_list_item, anonymous_detail_response.data):
        response_changes = response_data["changes"]
        for element_attributes in _get_nested_attributes(response_changes):
            assert all(
                identifier not in element_attributes
                for identifier in HIDDEN_ATTRIBUTE_IDENTIFIERS
            )
            assert element_attributes["TypeSpecifier"].startswith("visible ")
        assert "secret-" not in str(response_changes)
        assert "secret legacy" not in str(response_changes)

    user_list_item = next(
        item
        for item in user_list_response.data["results"]
        if item["id"] == bulk_update.pk.hex
    )
    assert user_list_item["changes"] == changes
    assert user_detail_response.data["changes"] == changes
