"""Unit tests for the response models (CIMA wire names, optional fields, enums)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from aempsconn._dates import MADRID
from aempsconn.enums import CambioRegistro, TipoCambio, TipoDocumento, TipoFoto, TipoNota
from aempsconn.models import (
    CimaModel,
    DescripcionClinicaModel,
    DocumentoModel,
    EstadoModel,
    FotoModel,
    ItemModel,
    MaterialModel,
    MedicamentoBase,
    MedicamentoModel,
    MedicamentosModel,
    NotaModel,
    PresentacionDetalleModel,
    PresentacionesModel,
    ProblemaSuministroModel,
    RegistroCambiosModel,
    SeccionModel,
    VmpArbolModel,
    VmppArbolItemModel,
)

Loader = Callable[[str], Any]


def test_estado_parses_epoch_ms() -> None:
    m = EstadoModel.model_validate({"aut": 1_700_000_000_000, "susp": None, "rev": None})
    assert isinstance(m.aut, datetime)
    assert m.aut.tzinfo is MADRID


def test_estado_accepts_none_fields() -> None:
    m = EstadoModel.model_validate({"aut": None, "susp": None, "rev": None})
    assert m.aut is None


def test_estado_fields_are_all_optional() -> None:
    # D26: presentations may carry "estado": {"aut": null} or omit fields.
    m = EstadoModel.model_validate({})
    assert (m.aut, m.susp, m.rev) == (None, None, None)


def test_invalid_dates_raise_instead_of_becoming_none() -> None:
    # Regression: 1.1.1 turned unparseable dates into None silently.
    with pytest.raises(ValidationError):
        EstadoModel.model_validate({"aut": "not a date"})
    with pytest.raises(ValidationError):
        EstadoModel.model_validate({"aut": [1]})


def test_negative_epoch_dates_are_supported() -> None:
    m = EstadoModel.model_validate({"aut": -86_400_000})
    assert m.aut is not None
    assert m.aut.date() == date(1969, 12, 31)


def test_item_uses_id_alias() -> None:
    m = ItemModel.model_validate({"id": 1, "nombre": "x", "codigo": "C"})
    assert m.item_id == 1
    assert ItemModel.model_validate({"item_id": 2}).item_id == 2


def test_item_with_only_nombre(cima_fixture: Loader) -> None:
    # D22: items of maestra 6 (laboratories) carry only "nombre".
    raw = cima_fixture("maestras_6_cinfa.json")["resultados"][0]
    item = ItemModel.model_validate(raw)
    assert item.nombre == raw["nombre"]
    assert (item.item_id, item.codigo, item.idSpor) == (None, None, None)


def test_item_keeps_the_observed_spor_id(cima_fixture: Loader) -> None:
    raw = cima_fixture("maestras_1_metformina.json")["resultados"][0]
    item = ItemModel.model_validate(raw)
    assert item.idSpor == raw["idSpor"]
    assert item.codigo == raw["codigo"]


def test_medicamentos_model_minimal_payload() -> None:
    m = MedicamentosModel.model_validate({"nregistro": "12345", "nombre": "Test"})
    assert m.nregistro == "12345"
    assert m.nombre == "Test"
    assert m.docs is None
    assert m.fotos is None


def test_identity_fields_are_required() -> None:
    with pytest.raises(ValidationError):
        MedicamentosModel.model_validate({"nombre": "Test"})
    with pytest.raises(ValidationError):
        PresentacionesModel.model_validate({"cn": "712729"})
    with pytest.raises(ValidationError):
        ProblemaSuministroModel.model_validate({"nombre": "x"})
    with pytest.raises(ValidationError):
        SeccionModel.model_validate({"titulo": "x"})
    with pytest.raises(ValidationError):
        RegistroCambiosModel.model_validate({"fecha": 0})


def test_empty_lists_stay_empty() -> None:
    m = MedicamentosModel.model_validate({"nregistro": "1", "nombre": "x", "docs": []})
    assert m.docs == []


def test_every_model_is_a_cima_model() -> None:
    import aempsconn.models as models

    classes = [getattr(models, name) for name in models.__all__]
    assert all(issubclass(cls, CimaModel) for cls in classes)
    assert issubclass(PresentacionesModel, BaseModel)
    assert issubclass(MedicamentoModel, MedicamentosModel)
    assert issubclass(MedicamentosModel, MedicamentoBase)
    assert issubclass(PresentacionDetalleModel, PresentacionesModel)


# --- every recorded fixture parses -------------------------------------------------


def test_medicamento_detail_fixtures_parse(cima_fixture: Loader) -> None:
    for name in ("medicamento_nregistro_51347.json", "medicamento_cn_712729.json"):
        raw = cima_fixture(name)
        m = MedicamentoModel.model_validate(raw)
        assert m.nregistro == "51347"
        assert m.estado is not None
        assert m.estado.aut == datetime(1973, 6, 1, tzinfo=MADRID)
        assert m.docs is not None
        assert m.docs[0].tipo is TipoDocumento.FICHA_TECNICA
        assert m.fotos is not None
        assert m.fotos[0].tipo is TipoFoto.MATERIALAS
        assert m.presentaciones is not None
        assert m.presentaciones[0].cn == raw["presentaciones"][0]["cn"]
        assert m.principiosActivos is not None
        assert m.principiosActivos[0].pactivo_id == raw["principiosActivos"][0]["id"]
        assert m.excipientes is not None
        assert m.excipientes[0].excipiente_id == raw["excipientes"][0]["id"]
        assert m.atcs is not None
        assert m.atcs[0].codigo == raw["atcs"][0]["codigo"]
        # D27: nested items carry only id and nombre.
        assert m.formaFarmaceutica is not None
        assert m.formaFarmaceutica.codigo is None
        assert m.vtm is not None
        assert m.labcomercializador == raw["labcomercializador"]
        assert m.generico is False
        assert m.model_extra == {}


@pytest.mark.parametrize("name", ["medicamentos.json", "buscar_en_ficha_tecnica.json"])
def test_medicamentos_list_fixtures_parse(cima_fixture: Loader, name: str) -> None:
    for raw in cima_fixture(name)["resultados"]:
        m = MedicamentosModel.model_validate(raw)
        assert m.nombre == raw["nombre"]
        assert m.model_extra == {}


def test_presentaciones_fixture_parses(cima_fixture: Loader) -> None:
    # Regression: PresentacionesModel was a plain class and could not parse.
    for raw in cima_fixture("presentaciones.json")["resultados"]:
        m = PresentacionesModel.model_validate(raw)
        assert (m.cn, m.nombre) == (raw["cn"], raw["nombre"])
        assert m.dcp is not None
        assert m.dcpf is not None
        assert m.excipientes is not None
        # D17: docs of presentations have no urlHtml or fecha.
        assert m.docs is not None
        assert m.docs[0].url_html is None
        assert m.docs[0].fecha is None
        assert m.model_extra == {}


def test_presentacion_detail_fixture_parses(cima_fixture: Loader) -> None:
    raw = cima_fixture("presentacion_712729.json")
    m = PresentacionDetalleModel.model_validate(raw)
    assert m.cn == "712729"
    assert m.atcs is not None
    assert len(m.atcs) == len(raw["atcs"])
    assert m.model_extra == {}


def test_envase_clinico_is_optional() -> None:
    m = PresentacionesModel.model_validate({"cn": "1", "nombre": "x", "envaseClinico": True})
    assert m.envaseClinico is True


def test_psuministro_fixture_parses(cima_fixture: Loader) -> None:
    for raw in cima_fixture("psuministro.json")["resultados"]:
        m = ProblemaSuministroModel.model_validate(raw)
        assert m.cn == raw["cn"]
        assert m.tipoProblemaSuministro == raw["tipoProblemaSuministro"]
        assert m.fini is not None
        assert m.fini.tzinfo is MADRID
        assert m.model_extra == {}


def test_vmpp_fixtures_parse(cima_fixture: Loader) -> None:
    for raw in cima_fixture("vmpp.json")["resultados"]:
        assert DescripcionClinicaModel.model_validate(raw).vmpDesc == raw["vmpDesc"]
    for raw in cima_fixture("vmpp_modo_arbol.json")["resultados"]:
        tree = VmpArbolModel.model_validate(raw)
        assert tree.idVmp == raw["idVmp"]
        assert tree.vmpps is not None
        assert all(isinstance(item, VmppArbolItemModel) for item in tree.vmpps)
        assert [item.idVmpp for item in tree.vmpps] == [item["idVmpp"] for item in raw["vmpps"]]


def test_secciones_fixtures_parse(cima_fixture: Loader) -> None:
    sections = [SeccionModel.model_validate(raw) for raw in cima_fixture("doc_secciones_1_51347.json")]
    assert sections[0].seccion == "1"
    assert sections[0].contenido is None
    content = SeccionModel.model_validate(cima_fixture("doc_contenido_1_51347_4.1.json")[0])
    assert content.seccion == "4.1"
    assert content.contenido is not None


def test_registro_cambios_fixture_parses(cima_fixture: Loader) -> None:
    for raw in cima_fixture("registro_cambios.json")["resultados"]:
        m = RegistroCambiosModel.model_validate(raw)
        assert m.tipoCambio is TipoCambio.MODIFICADO
        assert m.cambio == [CambioRegistro.MATINF]
        assert m.cambios == m.cambio
        assert m.nombre == raw["nombre"]
        assert m.labtitular == raw["labtitular"]


# --- aliases --------------------------------------------------------------------------


def test_nota_accepts_referencia_and_ref(cima_fixture: Loader) -> None:
    raw = cima_fixture("notas_69223.json")[0]
    observed = NotaModel.model_validate(raw)
    assert observed.referencia == raw["referencia"]
    assert observed.tipo is TipoNota.SEGURIDAD
    documented = NotaModel.model_validate({**{k: v for k, v in raw.items() if k != "referencia"}, "ref": "R-1"})
    assert documented.referencia == "R-1"
    assert documented.model_extra == {}


def test_nota_accepts_unknown_types() -> None:
    # Regression: 1.1.1 rejected every tipo other than 1.
    assert NotaModel.model_validate({"tipo": 2}).tipo == 2


def test_registro_cambios_accepts_cambio_and_cambios() -> None:
    observed = RegistroCambiosModel.model_validate({"nregistro": "1", "cambio": ["ft"]})
    documented = RegistroCambiosModel.model_validate({"nregistro": "1", "cambios": ["ft", "fotos"]})
    assert observed.cambios == [CambioRegistro.FT]
    assert documented.cambio == [CambioRegistro.FT, "fotos"]
    assert documented.model_extra == {}


def test_material_accepts_video_and_videos(cima_fixture: Loader) -> None:
    videos = MaterialModel.model_validate(cima_fixture("materiales_videos_78632.json"))
    assert videos.videos is not None
    assert videos.videos[0].titulo is not None
    assert videos.videos[0].fecha is not None
    documented = MaterialModel.model_validate({"titulo": "t", "video": "https://example.org/v.mp4"})
    assert documented.video == "https://example.org/v.mp4"
    assert documented.videos is None
    docs = MaterialModel.model_validate(cima_fixture("materiales_docs_80745.json"))
    assert docs.listaDocsPaciente is not None
    assert docs.listaDocsPaciente[0].fecha is not None
    assert docs.listaDocsProfesional is None


def test_documento_url_html_alias_both_ways() -> None:
    by_wire = DocumentoModel.model_validate({"urlHtml": "https://cima.aemps.es/x.html"})
    by_name = DocumentoModel.model_validate({"url_html": "https://cima.aemps.es/x.html"})
    assert str(by_wire.url_html) == str(by_name.url_html) == "https://cima.aemps.es/x.html"
    assert by_wire.model_dump(by_alias=True)["urlHtml"] is not None


# --- lenient enums and extras -----------------------------------------------------


def test_unknown_codes_stay_raw() -> None:
    assert DocumentoModel.model_validate({"tipo": 9}).tipo == 9
    assert type(DocumentoModel.model_validate({"tipo": 9}).tipo) is int
    assert DocumentoModel.model_validate({"tipo": 4}).tipo is TipoDocumento.PLAN_GESTION_RIESGOS
    assert FotoModel.model_validate({"tipo": "otra"}).tipo == "otra"
    assert RegistroCambiosModel.model_validate({"nregistro": "1", "tipoCambio": 7}).tipoCambio == 7


def test_unknown_fields_are_kept_as_extras() -> None:
    m = MedicamentosModel.model_validate({"nregistro": "1", "nombre": "x", "nuevoCampo": {"a": 1}})
    assert m.model_extra == {"nuevoCampo": {"a": 1}}
