"""End-to-end decode tests driven by the example test-vector files.

Each ``examples/*.vectors.json`` file pairs a Thing Description with known
payloads and their expected decoded values. These tests convert the TD, decode
every payload through the MultiTech reference interpreter, and assert the result
matches -- exercising the whole binding pipeline.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

import jsonschema
import pytest
import yaml

from lorawan_wot import vocab
from lorawan_wot.converter import td_to_payload_schema
from lorawan_wot.decode import decode_uplink

from .conftest import EXAMPLES_DIR, REPO_ROOT, load_json, vector_files

#: How far off its declared step a reading may sit, as a fraction of that step.
#: Absorbs IEEE-754 noise only; a real off-grid value misses by a sizeable
#: fraction of a step.
_GRID_TOLERANCE = Decimal("1e-6")


def _multiple_of_in_decimal(validator, multiple, instance, schema):
    """``multipleOf``, checked against the decimal grid rather than in binary.

    The examples state each reading's wire resolution -- ``0.1`` for a field sent
    as deci-degrees, ``0.01`` for centi-degrees. Binary floating point cannot hold
    those steps exactly, and neither end of the comparison is clean: the stock
    check leaves a rounding crumb on ``19.7 % 0.1``, and the decoder itself
    returns ``2885 * 0.001`` as ``2.8850000000000002``. Both are the same reading
    the datasheet describes, so the quotient is compared to the nearest whole
    number within a millionth of one step. That is orders of magnitude tighter
    than any real quantisation error, so a genuinely off-grid value -- ``19.75``
    against a ``0.1`` step, half a step out -- still fails.
    """
    if isinstance(instance, bool) or not isinstance(instance, (int, float)):
        return
    try:
        quotient = Decimal(str(instance)) / Decimal(str(multiple))
    except (InvalidOperation, ZeroDivisionError):
        return
    if abs(quotient - quotient.to_integral_value(ROUND_HALF_EVEN)) > _GRID_TOLERANCE:
        yield jsonschema.ValidationError(f"{instance} is not a multiple of {multiple}")


#: Draft 2020-12 with the decimal-aware ``multipleOf`` above.
DataSchemaValidator = jsonschema.validators.extend(
    jsonschema.Draft202012Validator, {"multipleOf": _multiple_of_in_decimal}
)


def _iter_cases():
    """Yield ``(id, td, payload, fport, expected)`` for every test vector."""
    for vectors_path in vector_files():
        spec = load_json(vectors_path)
        # ``td`` names a file beside the vectors, so a fixture directory is
        # self-contained and can be moved without rewriting its vector files.
        td = load_json(vectors_path.parent / spec["td"])
        for vector in spec["vectors"]:
            case_id = f"{vectors_path.stem}-{vector['name']}"
            yield pytest.param(
                td, vector["payload"], vector.get("fport"), vector["expected"], id=case_id
            )


@pytest.mark.parametrize(("td", "payload", "fport", "expected"), list(_iter_cases()))
def test_decode_matches_expected(td, payload, fport, expected):
    data = decode_uplink(td, payload, fport=fport)
    _assert_expected_values(data, expected)


def _assert_expected_values(data, expected):
    for key, want in expected.items():
        assert key in data, f"missing field {key!r} in {data}"
        if isinstance(want, bool):
            # Identity, and checked first: Python has True == 1, so a decoder
            # that returned the raw bit instead of mapping it through
            # lorav:valueMap would still satisfy '== True'.
            assert data[key] is want, f"{key}: {data[key]!r} is not {want!r}"
        elif isinstance(want, float):
            assert data[key] == pytest.approx(want), f"{key}: {data[key]} != {want}"
        else:
            assert data[key] == want, f"{key}: {data[key]} != {want}"


def test_derived_polynomial_uses_descending_coefficients():
    td = {
        vocab.PAYLOAD_LAYOUT: "fixed",
        vocab.EVENTS: {
            "raw_count": {
                vocab.DATA: {"type": "integer"},
                vocab.FORMS: [{vocab.BYTE_OFFSET: 0, vocab.WIRE_TYPE: "u16"}],
            },
            "calibrated": {
                vocab.DATA: {"type": "number"},
                vocab.FORMS: [
                    {
                        vocab.BYTE_OFFSET: 2,
                        vocab.WIRE_TYPE: "number",
                        vocab.DERIVED: {"ref": "$raw_count", "polynomial": [1, 2, 3]},
                    }
                ],
            },
        },
    }
    assert decode_uplink(td, "0064")["calibrated"] == 10203


@pytest.mark.parametrize(
    "device",
    ["elsys-ers-display-co2-lite", "mclimate-pir-mini", "milesight-em300-th"],
)
def test_generated_ts013_codec_matches_vectors(device, tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required to execute generated codecs")
    vectors = load_json(EXAMPLES_DIR / f"{device}.vectors.json")
    td = load_json(EXAMPLES_DIR / vectors["td"])
    schema_path = tmp_path / "schema.yaml"
    codec_path = tmp_path / "codec.js"
    schema_path.write_text(yaml.safe_dump(td_to_payload_schema(td)), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(
                REPO_ROOT
                / "external"
                / "device-payload-schema"
                / "tools"
                / "generate_ts013_codec.py"
            ),
            str(schema_path),
            "-o",
            str(codec_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    inputs = [
        {"bytes": list(bytes.fromhex(vector["payload"])), "fPort": vector.get("fport")}
        for vector in vectors["vectors"]
    ]
    source = codec_path.read_text(encoding="utf-8")
    source += f"\nconsole.log(JSON.stringify({json.dumps(inputs)}.map(decodeUplink)));"
    result = subprocess.run([node, "-"], input=source, check=True, capture_output=True, text=True)
    for vector, decoded in zip(vectors["vectors"], json.loads(result.stdout), strict=True):
        assert decoded["errors"] == [], vector["name"]
        assert decoded["warnings"] == [], vector["name"]
        data = decoded["data"]
        assert {name for name in data if not name.startswith("_")} == vector["expected"].keys()
        _assert_expected_values(data, vector["expected"])


def test_decoded_values_satisfy_td_types():
    """Decoded numbers must be consistent with each event's declared data type."""
    spec = load_json(EXAMPLES_DIR / "dragino-lht65n.vectors.json")
    td = load_json(EXAMPLES_DIR / spec["td"])
    first = spec["vectors"][0]
    data = decode_uplink(td, first["payload"], fport=first.get("fport"))
    for name, value in data.items():
        if name.startswith("_"):
            # Decoder metadata (``_quality``, ``_warnings``) rather than an event.
            continue
        declared = td[vocab.EVENTS][name][vocab.DATA]["type"]
        if declared == "integer":
            assert isinstance(value, int)
        elif declared == "number":
            assert isinstance(value, (int, float))


@pytest.mark.parametrize(("td", "payload", "fport", "expected"), list(_iter_cases()))
def test_decoded_value_validates_against_its_data_schema(td, payload, fport, expected):
    """Every decoded value must validate against its own event's ``data`` schema.

    A Thing Description promises that an event's ``data`` describes what the
    consumer will receive, so the decoder's output is the one instance that schema
    must accept. Nothing checked that until 0.3.0, and the gap was not theoretical:
    categorical readings were emitted as ``{"type": "string", "oneOf": [{"const":
    0, "title": "dry"}]}``, which no instance can satisfy -- it rejects the decoded
    ``"dry"`` for not matching ``const: 0`` and the raw ``0`` for not being a
    string. All 21 such schemas in the examples were unsatisfiable, and every
    decode test still passed, because they only ever compared decoded values to
    the vectors and never to the TD.
    """
    decoded = decode_uplink(td, payload, fport=fport)
    for name in expected:
        schema = td[vocab.EVENTS][name][vocab.DATA]
        DataSchemaValidator(schema).validate(decoded[name])


def _value_map_td(pairs):
    """A one-event TD whose single byte is mapped through ``pairs``."""
    return {
        vocab.PAYLOAD_LAYOUT: "fixed",
        vocab.EVENTS: {
            "state": {
                vocab.DATA: {"type": "string", "enum": [label for _, label in pairs]},
                vocab.FORMS: [
                    {
                        vocab.BYTE_OFFSET: 0,
                        vocab.WIRE_TYPE: "u8",
                        vocab.VALUE_MAP: [
                            {vocab.VM_WIRE_VALUE: wire, vocab.VM_VALUE: label}
                            for wire, label in pairs
                        ],
                    }
                ],
            }
        },
    }


def test_value_map_decodes_a_wire_value_to_its_label():
    """The mapping has to survive the round trip into the reference interpreter."""
    td = _value_map_td([(0, "normal"), (1, "leak")])
    assert decode_uplink(td, "00")["state"] == "normal"
    assert decode_uplink(td, "01")["state"] == "leak"


def test_value_map_that_does_not_start_at_zero_resolves_every_entry():
    """A table whose wire values skip 0 now labels all of them.

    This was pinned as a known gap. The interpreter applied ``lookup``
    positionally -- ``if 0 <= value < len(lookup)`` -- reading the table as a list
    indexed by the wire value, so a table keyed 1..3 had length 3 and wire value 3
    fell outside the guard and came back as the bare integer. Three RadioBridge
    rbs30x events in the catalog are keyed that way.

    Bumping the schema submodule closed it: the table is looked up as a mapping.
    The test is kept, pointed the other way, so the fix cannot regress unnoticed.
    """
    td = _value_map_td([(1, "single"), (2, "double"), (3, "triple")])

    assert decode_uplink(td, "01")["state"] == "single"
    assert decode_uplink(td, "03")["state"] == "triple"

    # The labels are what the data schema allows, so a decoded value validates.
    jsonschema.validate(instance="triple", schema=td[vocab.EVENTS]["state"][vocab.DATA])
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=3, schema=td[vocab.EVENTS]["state"][vocab.DATA])
