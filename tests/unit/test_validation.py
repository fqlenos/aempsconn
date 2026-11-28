"""Unit tests for the parameter validators and encoders."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from aempsconn import QueryValidationError
from aempsconn._validation import (
    build_params,
    enum_param,
    fecha_ddmmyyyy,
    flag01,
    flag_only_one,
    flag_only_zero,
    ident,
    path_segment,
    positive_int,
    repeatable,
    require,
    section_path,
    text,
)
from aempsconn.enums import CambioRegistro, Maestra, Sust

# --- text ----------------------------------------------------------------------


@pytest.mark.parametrize("value", ["metformina", "metfor*", "*formina*", "ácido acetilsalicílico"])
def test_text_is_sent_verbatim(value: str) -> None:
    assert text()("nombre", value) == (value,)


@pytest.mark.parametrize("value", ["", "   ", 5, None, b"x", True])
def test_text_rejects_empty_and_non_strings(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        text()("nombre", value)
    assert info.value.parameter == "nombre"
    assert info.value.accepted == "non-empty text"


@pytest.mark.parametrize("value", ["71 2729", "712729\n", "\t1"])
def test_identifier_text_rejects_whitespace(value: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        text(no_whitespace=True)("cn", value)
    assert info.value.parameter == "cn"
    assert info.value.accepted is not None
    assert "without whitespace" in info.value.accepted


def test_error_message_truncates_long_values() -> None:
    with pytest.raises(QueryValidationError) as info:
        text(no_whitespace=True)("cn", "x " * 200)
    assert len(info.value.message) < 100
    assert info.value.message.endswith("…")


# --- identifiers and integers ----------------------------------------------------


@pytest.mark.parametrize(("value", "wire"), [(0, "0"), (7, "7"), ("270671000140106", "270671000140106")])
def test_ident_accepts_digits(value: object, wire: str) -> None:
    assert ident()("vmp", value) == (wire,)


@pytest.mark.parametrize("value", [-1, "12a", "", " 1", "١٢", True, 1.0, None])
def test_ident_rejects_other_values(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        ident()("vmp", value)
    assert info.value.parameter == "vmp"


@pytest.mark.parametrize(("value", "wire"), [(1, "1"), (25, "25"), ("2", "2"), ("007", "7")])
def test_positive_int_accepts_integers_from_one(value: object, wire: str) -> None:
    assert positive_int()("pagina", value) == (wire,)


@pytest.mark.parametrize("value", [0, -3, "0", "x", False, True, 2.0, None])
def test_positive_int_rejects_other_values(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        positive_int()("pagina", value)
    assert info.value.accepted == "an integer >= 1 of at most 18 digits"


# --- flags ---------------------------------------------------------------------


@pytest.mark.parametrize(("value", "wire"), [(True, ("1",)), (False, ("0",)), (1, ("1",)), (0, ("0",))])
def test_flag01(value: object, wire: tuple[str, ...]) -> None:
    assert flag01()("comerc", value) == wire


@pytest.mark.parametrize("value", [2, "1", "true", None, 1.0])
def test_flags_reject_non_booleans(value: object) -> None:
    for encoder in (flag01(), flag_only_one(), flag_only_zero()):
        with pytest.raises(QueryValidationError):
            encoder("comerc", value)


def test_flag_only_one_sends_nothing_for_false() -> None:
    assert flag_only_one()("estupefaciente", True) == ("1",)
    assert flag_only_one()("estupefaciente", False) == ()


def test_flag_only_zero_sends_nothing_for_true() -> None:
    assert flag_only_zero()("enuso", False) == ("0",)
    assert flag_only_zero()("enuso", True) == ()


# --- enumerations ----------------------------------------------------------------


def test_enum_param_accepts_members_and_raw_values() -> None:
    assert enum_param(Sust)("sust", Sust.BIOLOGICOS) == ("1",)
    assert enum_param(Sust)("sust", 5) == ("5",)
    assert enum_param(Maestra)("maestra", Maestra.LABORATORIOS) == ("6",)
    assert enum_param(CambioRegistro)("cambio", "ft") == ("ft",)


@pytest.mark.parametrize("value", [0, 6, "1", True, None, 1.5])
def test_enum_param_rejects_unknown_values(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        enum_param(Sust)("sust", value)
    assert info.value.parameter == "sust"
    assert info.value.accepted is not None
    assert "1 (BIOLOGICOS)" in info.value.accepted
    assert "5 (ESTRECHO_MARGEN_TERAPEUTICO)" in info.value.accepted


def test_enum_param_rejects_values_of_another_enumeration() -> None:
    with pytest.raises(QueryValidationError):
        enum_param(Maestra)("maestra", 2)


# --- dates ----------------------------------------------------------------------


def test_fecha_formats_dates_and_datetimes() -> None:
    encoder = fecha_ddmmyyyy()
    assert encoder("fecha", date(2023, 12, 20)) == ("20/12/2023",)
    assert encoder("fecha", datetime(2023, 12, 20, 23, 59)) == ("20/12/2023",)
    # 23:30 UTC on 20 December is already 21 December in Madrid.
    assert encoder("fecha", datetime(2023, 12, 20, 23, 30, tzinfo=UTC)) == ("21/12/2023",)


@pytest.mark.parametrize("value", ["20/12/2023", "29/02/2024", "01/01/1970"])
def test_fecha_accepts_real_ddmmyyyy_strings(value: str) -> None:
    assert fecha_ddmmyyyy()("fecha", value) == (value,)


@pytest.mark.parametrize(
    "value",
    ["2026-11-20", "31/02/2026", "29/02/2023", "1/1/2024", "20/12/23", " 20/12/2023", "", 20122023, None],
)
def test_fecha_rejects_other_formats_and_impossible_days(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        fecha_ddmmyyyy()("fecha", value)
    assert info.value.parameter == "fecha"
    assert info.value.accepted == "a date, a datetime or a dd/mm/yyyy string"


# Arabic-Indic and fullwidth digits are digits for str.isdigit() and for "\\d", and
# int() converts them, but CIMA only understands ASCII digits.
NON_ASCII_DATES = [
    "2\u0660/12/2026",
    "\u0662\u0660/\u0661\u0662/\u0662\u0660\u0662\u0666",
    "20/12/\uff12\uff10\uff12\uff16",
]
NON_ASCII_SECTIONS = ["\u0664.\u0661", "4.\u0661", "\u0664", "\uff14.1"]


@pytest.mark.parametrize("value", NON_ASCII_DATES)
def test_fecha_rejects_non_ascii_digits(value: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        fecha_ddmmyyyy()("fecha", value)
    assert info.value.parameter == "fecha"


@pytest.mark.parametrize("value", NON_ASCII_SECTIONS)
def test_section_path_rejects_non_ascii_digits(value: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        section_path("seccion", value)
    assert info.value.parameter == "seccion"


@pytest.mark.parametrize("value", ["\u0665\u0661\u0663\u0664\u0667", "\uff15\uff11\uff13\uff14\uff17"])
def test_numeric_encoders_reject_non_ascii_digits(value: str) -> None:
    for encoder in (ident(), positive_int()):
        with pytest.raises(QueryValidationError):
            encoder("idpractiv1", value)


def test_require_names_the_missing_parameter() -> None:
    require("nregistro", "51347")
    with pytest.raises(QueryValidationError) as info:
        require("nregistro", None)
    assert str(info.value).startswith("nregistro is required (parameter: nregistro; accepted: ")
    with pytest.raises(QueryValidationError) as custom:
        require("cn", None, "a national code")
    assert str(custom.value) == "cn is required (parameter: cn; accepted: a national code)"


# --- repeatable parameters ----------------------------------------------------------


def test_repeatable_accepts_one_value_or_a_sequence() -> None:
    encoder = repeatable(text(no_whitespace=True))
    assert encoder("nregistro", "51347") == ("51347",)
    assert encoder("nregistro", ["51347", "62121", "69223"]) == ("51347", "62121", "69223")
    assert encoder("nregistro", ("1",)) == ("1",)


@pytest.mark.parametrize("value", [[], (), b"51347", 51347, {"51347"}, ["ok", ""], ["ok", "a b"]])
def test_repeatable_rejects_empty_sequences_and_bad_items(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        repeatable(text(no_whitespace=True))("nregistro", value)
    assert info.value.parameter == "nregistro"


# --- path segments ---------------------------------------------------------------


@pytest.mark.parametrize(("value", "wire"), [("51347", "51347"), ("BE114572", "BE114572"), ("a%b", "a%25b")])
def test_path_segment_percent_encodes(value: str, wire: str) -> None:
    assert path_segment("nregistro", value) == wire


@pytest.mark.parametrize("value", ["../x", "a/b", "a?b", "a#b", "a b", " 1", "a\\b", "", ".", "..", 51347, None])
def test_path_segment_rejects_injection_attempts(value: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        path_segment("cn", value)
    assert info.value.parameter == "cn"


@pytest.mark.parametrize("value", ["1", "4.1", "4.1.2", "10"])
def test_section_path_accepts_section_numbers(value: str) -> None:
    assert section_path("seccion", value) == value


@pytest.mark.parametrize("value", ["", "4.", ".1", "4.1.2.3", "4/1", "a", "4 1", 4])
def test_section_path_rejects_other_values(value: object) -> None:
    with pytest.raises(QueryValidationError):
        section_path("seccion", value)


# --- build_params -----------------------------------------------------------------


def test_build_params_follows_the_spec_order_and_omits_none() -> None:
    spec = {"fecha": fecha_ddmmyyyy(), "nregistro": repeatable(text()), "pagina": positive_int()}
    values = {"pagina": 2, "nregistro": ["a", "b"], "fecha": "01/02/2024"}
    assert build_params(spec, values) == [
        ("fecha", "01/02/2024"),
        ("nregistro", "a"),
        ("nregistro", "b"),
        ("pagina", "2"),
    ]
    assert build_params(spec, {"fecha": None, "nregistro": None, "pagina": None}) == []


def test_build_params_omits_flags_that_send_nothing() -> None:
    spec = {"comerc": flag01(), "estupefaciente": flag_only_one()}
    assert build_params(spec, {"comerc": False, "estupefaciente": False}) == [("comerc", "0")]


def test_build_params_rejects_unknown_names() -> None:
    with pytest.raises(TypeError, match="unknown parameters: nope"):
        build_params({"nombre": text()}, {"nope": "x"})


def test_build_params_reports_the_failing_parameter() -> None:
    with pytest.raises(QueryValidationError) as info:
        build_params({"nombre": text(), "pagina": positive_int()}, {"nombre": "x", "pagina": 0})
    assert info.value.parameter == "pagina"
    assert "parameter: pagina" in str(info.value)


# --- very long numbers --------------------------------------------------------------
# int() and str() refuse more than 4300 digits; such values must still raise
# QueryValidationError, with a message that can be printed.

LONG_DIGITS = [19, 4301, 5000]


@pytest.mark.parametrize("digits", LONG_DIGITS)
def test_numeric_encoders_reject_long_digit_strings(digits: int) -> None:
    for encoder in (ident(), positive_int()):
        for value in ("9" * digits, "1" + "0" * (digits - 1)):
            with pytest.raises(QueryValidationError) as info:
                encoder("pagina", value)
            assert info.value.parameter == "pagina"
            assert info.value.accepted is not None
            assert "18 digits" in info.value.accepted
            assert len(str(info.value)) < 300


@pytest.mark.parametrize("digits", LONG_DIGITS)
def test_numeric_encoders_reject_long_integers(digits: int) -> None:
    for encoder in (ident(), positive_int()):
        with pytest.raises(QueryValidationError) as info:
            encoder("pagina", 10 ** (digits - 1))
        assert str(info.value).startswith(
            "invalid value for pagina: an integer of more than 18 digits (parameter: pagina; accepted: "
        )


def test_numeric_encoders_accept_eighteen_digits() -> None:
    assert positive_int()("pagina", "9" * 18) == ("9" * 18,)
    assert positive_int()("pagina", 10**18 - 1) == (str(10**18 - 1),)
    assert ident()("vmp", "9" * 18) == ("9" * 18,)
    assert ident()("vmp", 10**18 - 1) == (str(10**18 - 1),)
    # Leading zeros are not significant for an integer.
    assert positive_int()("pagina", "0" * 5000 + "2") == ("2",)
    with pytest.raises(QueryValidationError):
        ident()("vmp", "0" * 19)
