import pytest

from metarecord.models.predefined_attributes import get_public_system_field_value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            [
                {"key": "SYS-1", "name": "System one", "logical_name": "Logical one"},
                {"key": "SYS-2", "name": "System two", "logical_name": "Logical two"},
            ],
            [{"logical_name": "Logical one"}, {"logical_name": "Logical two"}],
            id="preserves-order-and-only-public-properties",
        ),
        pytest.param(
            [
                {"key": "SYS-1", "name": "System one", "logical_name": "Logical one"},
                {"key": "SYS-2", "name": "System two", "logical_name": ""},
            ],
            [{"logical_name": "Logical one"}],
            id="skips-empty-logical-name",
        ),
        pytest.param(
            [{"key": "SYS-1", "name": "System one", "logical_name": ""}],
            None,
            id="no-logical-name",
        ),
        pytest.param([], None, id="empty-list"),
        pytest.param(
            [
                {
                    "key": "SYS-1",
                    "name": "System one",
                    "logical_name": "Logical one",
                    "extra": "private",
                }
            ],
            [{"logical_name": "Logical one"}],
            id="ignores-extra-properties",
        ),
        pytest.param(
            [
                "not-an-object",
                {"key": "SYS-1", "name": "System one", "logical_name": "Logical one"},
                None,
            ],
            [{"logical_name": "Logical one"}],
            id="skips-non-object-items",
        ),
    ],
)
def test_get_public_system_field_value(value, expected):
    assert get_public_system_field_value(value) == expected
