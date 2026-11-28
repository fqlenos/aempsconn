"""Unit tests for the messages of ResponseValidationError (no network)."""

from __future__ import annotations

import traceback
from collections.abc import Callable

import pytest
from pydantic import BaseModel, ValidationError

from aempsconn.exceptions import ResponseValidationError
from aempsconn.resources.base import Resource, parse_list, parse_object

PAYLOAD_VALUE = "value-that-must-not-appear"


class Item(BaseModel):
    nregistro: str
    nombre: str
    dosis: int


class Envelope(BaseModel):
    resultados: list[Item]


def failure(parse: Callable[[object], object], data: object) -> ResponseValidationError:
    checked = Resource._parser(parse, "GET", "medicamentos")
    with pytest.raises(ResponseValidationError) as info:
        checked(data)
    return info.value


def test_the_message_names_the_location_and_the_type_of_the_problem() -> None:
    error = failure(lambda data: parse_object(Envelope, data), {"resultados": [{"nombre": PAYLOAD_VALUE, "dosis": 1}]})
    assert str(error) == (
        "GET medicamentos: the response does not match the expected structure: resultados.0.nregistro: missing"
    )
    assert isinstance(error.__cause__, ValidationError)


def test_at_most_three_problems_are_named() -> None:
    data = [{"nregistro": 1, "nombre": [PAYLOAD_VALUE], "dosis": PAYLOAD_VALUE}, {"dosis": f"{PAYLOAD_VALUE}-2"}]
    error = failure(lambda payload: parse_list(Item, payload), data)
    # parse_list validates one object at a time: the first invalid one is reported.
    assert str(error) == (
        "GET medicamentos: the response does not match the expected structure: "
        "nregistro: string_type, nombre: string_type, dosis: int_parsing"
    )


def test_further_problems_are_counted() -> None:
    data = {"resultados": [{"nregistro": PAYLOAD_VALUE, "dosis": PAYLOAD_VALUE}, {"nombre": PAYLOAD_VALUE}, {}]}
    error = failure(lambda payload: parse_object(Envelope, payload), data)
    assert str(error) == (
        "GET medicamentos: the response does not match the expected structure: "
        "resultados.0.nombre: missing, resultados.0.dosis: int_parsing, resultados.1.nregistro: missing and 4 more"
    )


def test_no_input_value_appears_in_the_message() -> None:
    data = {"resultados": [{"nregistro": [PAYLOAD_VALUE], "nombre": {"x": PAYLOAD_VALUE}, "dosis": PAYLOAD_VALUE}]}
    error = failure(lambda payload: parse_object(Envelope, payload), data)
    assert PAYLOAD_VALUE not in str(error)
    assert PAYLOAD_VALUE not in error.message
    assert PAYLOAD_VALUE not in repr(error.args)


def test_a_problem_of_the_whole_payload_is_named_as_the_root() -> None:
    error = failure(lambda payload: Item.model_validate(payload), PAYLOAD_VALUE)
    assert str(error) == "GET medicamentos: the response does not match the expected structure: (root): model_type"


def test_other_errors_are_named_by_their_class() -> None:
    error = failure(lambda payload: parse_object(Item, payload), [PAYLOAD_VALUE])
    assert str(error) == "GET medicamentos: the response does not match the expected structure (TypeError)"
    assert PAYLOAD_VALUE not in str(error)


def test_the_cause_is_kept_while_the_message_shows_no_value() -> None:
    data = {"resultados": [{"nregistro": PAYLOAD_VALUE, "nombre": PAYLOAD_VALUE, "dosis": PAYLOAD_VALUE}]}
    error = failure(lambda payload: parse_object(Envelope, payload), data)
    # The pydantic error stays available for debugging; it may show parts of the response.
    assert isinstance(error.__cause__, ValidationError)
    assert error.__cause__.errors()[0]["input"] == PAYLOAD_VALUE
    # The error itself, as printed by a traceback, never does.
    assert PAYLOAD_VALUE not in str(error)
    assert PAYLOAD_VALUE not in "".join(traceback.format_exception_only(error))
