from common.metadata_utils import turn2jsonschema


def test_turn2jsonschema_accepts_empty_metadata_list():
    assert turn2jsonschema([]) == {}


def test_turn2jsonschema_converts_legacy_plain_mapping():
    schema = turn2jsonschema(
        {
            "source": "document source",
            "status": {"description": "publication state", "enum": ["draft", "final"]},
        }
    )

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert schema["properties"]["source"]["description"] == "document source"
    assert schema["properties"]["status"]["description"] == "publication state"
    assert schema["properties"]["status"]["enum"] == ["draft", "final"]


def test_turn2jsonschema_preserves_json_schema():
    input_schema = {
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "document source",
            }
        },
        "additionalProperties": False,
    }

    assert turn2jsonschema(input_schema) == input_schema
