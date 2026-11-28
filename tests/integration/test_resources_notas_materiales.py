"""Exact requests of ``notas`` (O9a/O9b) and ``materiales`` (O10a/O10b)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, QueryValidationError, ResponseValidationError
from aempsconn.enums import TipoNota
from aempsconn.models import MaterialModel, NotaModel
from aempsconn.query import MaterialFilter, NotaFilter

Loader = Callable[[str], Any]
Urls = Callable[[], list[str]]


# --- O9a / O9b notas ----------------------------------------------------------------


def test_o9a_keywords_use_the_path_form(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, cima_fixture: Loader
) -> None:
    body = cima_fixture("notas_69223.json")
    mocked.get(
        f"{base_url}/notas/69223",
        match=[matchers.query_string_matcher(""), matchers.header_matcher({"Accept": "application/json"})],
        json=body,
    )
    notes = client.notas.get(nregistro="69223")
    assert isinstance(notes, list)
    assert all(isinstance(note, NotaModel) for note in notes)
    assert [note.num for note in notes] == [note["num"] for note in body]
    assert notes[0].tipo is TipoNota.SEGURIDAD
    assert notes[0].referencia == body[0]["referencia"]
    assert sent_urls() == [f"{base_url}/notas/69223"]


@pytest.mark.parametrize(("status", "body"), [(204, ""), (200, "[]")])
def test_o9a_no_notes_is_an_empty_list(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, status: int, body: str
) -> None:
    mocked.get(f"{base_url}/notas/62121", status=status, body=body, content_type="application/json")
    assert client.notas.get(nregistro="62121") == []


def test_o9b_legacy_filter_uses_the_query_form(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, cima_fixture: Loader
) -> None:
    body = cima_fixture("notas_69223.json")
    mocked.get(f"{base_url}/notas", match=[matchers.query_string_matcher("nregistro=69223")], json=body)
    mocked.get(f"{base_url}/notas/69223", json=body)
    # 1.1.1 semantics: the iterator yields the list of notes once.
    (legacy,) = list(client.notas.get(filter=NotaFilter().nregistro.equals("69223")))
    assert legacy == client.notas.get(nregistro="69223")
    assert sent_urls() == [f"{base_url}/notas?nregistro=69223", f"{base_url}/notas/69223"]


def test_o9b_legacy_filter_without_notes_yields_nothing(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(f"{base_url}/notas", json=[])
    assert list(client.notas.get(NotaFilter().nregistro.equals("62121"))) == []


def test_o9_notes_payload_must_be_a_list(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(f"{base_url}/notas/1", json={"tipo": 1})
    with pytest.raises(ResponseValidationError) as info:
        client.notas.get(nregistro="1")
    assert info.value.endpoint == "notas/1"


@pytest.mark.parametrize("nregistro", ["../x", "a/b", "a?b", "a#b", "a b", ""])
def test_o9_path_injection_is_rejected(client: AempsConn, mocked: responses.RequestsMock, nregistro: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.notas.get(nregistro=nregistro)
    assert info.value.parameter == "nregistro"
    assert len(mocked.calls) == 0


def test_o9_missing_nregistro_is_rejected(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError):
        client.notas.get()  # type: ignore[call-overload]  # the missing argument is under test
    assert len(mocked.calls) == 0


# --- O10a / O10b materiales ----------------------------------------------------------


@pytest.mark.parametrize("fixture", ["materiales_videos_78632.json", "materiales_docs_80745.json"])
def test_o10a_keywords_use_the_path_form(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    fixture: str,
) -> None:
    nregistro = fixture.rsplit("_", 1)[1].removesuffix(".json")
    body = cima_fixture(fixture)
    mocked.get(f"{base_url}/materiales/{nregistro}", match=[matchers.query_string_matcher("")], json=body)
    material = client.materiales.get(nregistro=nregistro)
    assert isinstance(material, MaterialModel)
    if "videos" in body:
        assert material.videos is not None
        assert str(material.videos[0].video) == body["videos"][0]["video"]
    else:
        assert material.listaDocsPaciente is not None
        assert material.listaDocsPaciente[0].nombre == body["listaDocsPaciente"][0]["nombre"]
    assert sent_urls() == [f"{base_url}/materiales/{nregistro}"]


def test_o10a_empty_list_is_none(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    # D11 regression: 1.1.1 crashed on the empty list.
    mocked.get(f"{base_url}/materiales/62121", json=cima_fixture("materiales_empty_62121.json"))
    assert client.materiales.get(nregistro="62121") is None


def test_o10b_legacy_filter_uses_the_query_form(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, cima_fixture: Loader
) -> None:
    body = cima_fixture("materiales_videos_78632.json")
    mocked.get(f"{base_url}/materiales", match=[matchers.query_string_matcher("nregistro=78632")], json=body)
    (material,) = list(client.materiales.get(filter=MaterialFilter().nregistro.equals("78632")))
    assert material.videos is not None
    assert sent_urls() == [f"{base_url}/materiales?nregistro=78632"]


def test_o10b_legacy_filter_with_empty_list_yields_nothing(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    mocked.get(f"{base_url}/materiales", json=cima_fixture("materiales_empty_62121.json"))
    assert list(client.materiales.get(MaterialFilter().nregistro.equals("62121"))) == []


def test_o10_filter_and_keywords_cannot_be_mixed(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.materiales.get(  # type: ignore[call-overload]  # the mixed call is under test
            MaterialFilter().nregistro.equals("1"), nregistro="1"
        )
    assert info.value.parameter == "filter"
    assert len(mocked.calls) == 0
