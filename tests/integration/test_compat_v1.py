"""Compatibility with aempsconn 1.1.1 (User Story 4).

The usage block of the 1.1.1 README is embedded verbatim and run against
recorded CIMA responses: each example must send the same request and print the
same data as before, and only the old import paths may emit a
``DeprecationWarning``. The 1.1.1 import paths, constructor arguments and
filter-based iterator semantics are checked as well.
"""

from __future__ import annotations

import importlib
import sys
import warnings
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
import responses
from responses import matchers

import aempsconn
import aempsconn.models
import aempsconn.query
import aempsconn.resources
from aempsconn import AempsConn, HTTPStatusError
from aempsconn._compat import MIGRATION_GUIDE_URL
from aempsconn.models import ItemModel, MedicamentoModel, NotaModel
from aempsconn.query import MaterialFilter, MedicamentoFilter, NotaFilter

README_V1_USAGE = """\
from aempsconn.aemps import AempsConn
from aempsconn.filter import (
    MaterialFilter,
    MedicamentoFilter,
    MedicamentosFilter,
    NotaFilter,
    PresentacionesFilter,
    RegistroCambiosFilter,
    VmppFilter,
)

aemps = AempsConn()

for med in aemps.medicamento.get(
    filter=MedicamentoFilter().nregistro.equals(value="62121")
):
    print(med.nombre)

for med in aemps.medicamentos.get(
    filter=MedicamentosFilter().nombre.startswith(value="meto")
):
    print(med.nombre)

for med in aemps.medicamentos.get(
    filter=MedicamentosFilter().nombre.startswith(value="")
):
    print(med.nombre)

for med in aemps.presentaciones.get(
    filter=PresentacionesFilter().vmp.equals("270671000140106")
):
    print(med.nombre)

for desc_cli in aemps.vmpp.get(filter=VmppFilter().nombre.contains("metotrexato")):
    print(desc_cli.vmpDesc)

for change in aemps.registro_cambios.get(
    filter=RegistroCambiosFilter().fecha.equals(value="20/12/2023")
):
    print(change)

for note in aemps.notas.get(filter=NotaFilter().nregistro.equals("69223")):
    print(note)

for material in aemps.materiales.get(
    filter=MaterialFilter().nregistro.equals("78632")
):
    print(material)
"""

_IMPORTS, _CLIENT, *_LOOPS = README_V1_USAGE.split("\n\n")

_FILTER_NAMES = (
    "MaterialFilter",
    "MedicamentoFilter",
    "MedicamentosFilter",
    "NotaFilter",
    "PresentacionesFilter",
    "RegistroCambiosFilter",
    "VmppFilter",
)


@dataclass(frozen=True)
class Example:
    """One README loop: the request it must send and the response it receives."""

    loop: int
    attribute: str
    endpoint: str
    query: dict[str, str]
    fixture: str
    paged: bool
    printed_field: str | None = None
    marker: str | None = None


# There is no recording for every identifier used in the README, so some
# examples are answered with a recording of another medicine. The tests pin the
# request sent and the parsing of a real CIMA payload, not the data itself.
EXAMPLES = {
    "medicamento": Example(
        loop=0,
        attribute="medicamento",
        endpoint="medicamento",
        query={"nregistro": "62121"},
        fixture="medicamento_nregistro_51347.json",
        paged=False,
        printed_field="nombre",
    ),
    "medicamentos-startswith": Example(
        loop=1,
        attribute="medicamentos",
        endpoint="medicamentos",
        query={"nombre": "meto*"},
        fixture="medicamentos.json",
        paged=True,
        printed_field="nombre",
    ),
    "medicamentos-startswith-empty": Example(
        loop=2,
        attribute="medicamentos",
        endpoint="medicamentos",
        query={"nombre": "*"},
        fixture="medicamentos.json",
        paged=True,
        printed_field="nombre",
    ),
    "presentaciones": Example(
        loop=3,
        attribute="presentaciones",
        endpoint="presentaciones",
        query={"vmp": "270671000140106"},
        fixture="presentaciones.json",
        paged=True,
        printed_field="nombre",
    ),
    "vmpp": Example(
        loop=4,
        attribute="vmpp",
        endpoint="vmpp",
        query={"nombre": "*metotrexato*"},
        fixture="vmpp.json",
        paged=True,
        printed_field="vmpDesc",
    ),
    "registro-cambios": Example(
        loop=5,
        attribute="registro_cambios",
        endpoint="registroCambios",
        query={"fecha": "20/12/2023"},
        fixture="registro_cambios.json",
        paged=True,
        marker="BE114572",
    ),
    "notas": Example(
        loop=6,
        attribute="notas",
        endpoint="notas",
        query={"nregistro": "69223"},
        fixture="notas_69223.json",
        paged=False,
        marker="15/2014",
    ),
    "materiales": Example(
        loop=7,
        attribute="materiales",
        endpoint="materiales",
        query={"nregistro": "78632"},
        fixture="materiales_videos_78632.json",
        paged=False,
        marker="METOJECT PEN",
    ),
}


def _response_body(
    example: Example,
    cima_fixture: Callable[[str], Any],
    make_page: Callable[..., dict[str, Any]],
) -> Any:
    recorded = cima_fixture(example.fixture)
    if not example.paged:
        return recorded
    # The recorded totals describe the whole live result set; a consistent
    # single page keeps each example to exactly one request.
    items = recorded["resultados"]
    return make_page(items, total=len(items), page=1)


def _register(mocked: responses.RequestsMock, base_url: str, example: Example, body: Any) -> None:
    # Paged operations send pagina on every page, page 1 included.
    query = {**example.query, "pagina": "1"} if example.paged else example.query
    mocked.get(
        f"{base_url}/{example.endpoint}",
        match=[matchers.query_param_matcher(query)],
        json=body,
    )


def _expected_items(body: Any) -> list[Any]:
    if isinstance(body, dict) and "resultados" in body:
        return list(body["resultados"])
    return body if isinstance(body, list) else [body]


README_FILENAME = "<aempsconn 1.1.1 README>"


def _run(code: str, namespace: dict[str, Any]) -> None:
    # The README code is executed verbatim, exactly as a user would run it.
    exec(compile(code, README_FILENAME, "exec"), namespace)  # noqa: S102


def test_readme_block_contains_every_documented_example() -> None:
    assert _IMPORTS.startswith("from aempsconn.aemps import AempsConn\n")
    assert _CLIENT == "aemps = AempsConn()"
    assert len(_LOOPS) == len(EXAMPLES)
    for example in EXAMPLES.values():
        loop = _LOOPS[example.loop]
        assert loop.startswith("for ")
        assert f"aemps.{example.attribute}.get(" in loop


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_readme_example_loop(
    name: str,
    mocked: responses.RequestsMock,
    base_url: str,
    cima_fixture: Callable[[str], Any],
    make_page: Callable[..., dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    example = EXAMPLES[name]
    body = _response_body(example, cima_fixture, make_page)
    _register(mocked, base_url, example, body)
    # The loops run with the filter classes of the current package, so they
    # must not emit any warning (warnings are errors in the test suite).
    namespace: dict[str, Any] = {filter_name: getattr(aempsconn.query, filter_name) for filter_name in _FILTER_NAMES}
    namespace["aemps"] = AempsConn()

    _run(_LOOPS[example.loop], namespace)

    assert len(mocked.calls) == 1
    lines = capsys.readouterr().out.splitlines()
    items = _expected_items(body)
    if example.printed_field is not None:
        assert lines == [item[example.printed_field] for item in items]
    else:
        # Model reprs are not part of the contract; each printed result must
        # still describe the recorded item.
        marker = example.marker
        assert marker is not None
        expected_lines = 1 if example.endpoint == "notas" else len(items)
        assert len(lines) == expected_lines
        assert all(marker in line for line in lines)


@pytest.fixture
def fresh_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forget the deprecated modules so that importing them warns again."""
    for name in list(sys.modules):
        if name == "aempsconn.aemps" or name.startswith(LEGACY_PACKAGES):
            monkeypatch.delitem(sys.modules, name)


def test_readme_usage_block_runs_verbatim(
    fresh_imports: None,
    mocked: responses.RequestsMock,
    base_url: str,
    cima_fixture: Callable[[str], Any],
    make_page: Callable[..., dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    bodies = {}
    for name, example in EXAMPLES.items():
        bodies[name] = _response_body(example, cima_fixture, make_page)
        _register(mocked, base_url, example, bodies[name])

    with pytest.warns(DeprecationWarning, match="is deprecated; use") as caught:
        _run(README_V1_USAGE, {})

    # Only the two old import paths warn, and they name their replacements.
    assert sorted(str(warning.message) for warning in caught) == [
        f"`aempsconn.aemps` is deprecated; use `aempsconn`. See {MIGRATION_GUIDE_URL}",
        f"`aempsconn.filter` is deprecated; use `aempsconn.query`. See {MIGRATION_GUIDE_URL}",
    ]
    assert {warning.filename for warning in caught} == {README_FILENAME}
    assert len(mocked.calls) == len(EXAMPLES)
    output = capsys.readouterr().out
    for name, example in EXAMPLES.items():
        for item in _expected_items(bodies[name]):
            if example.printed_field is not None:
                assert item[example.printed_field] in output
        if example.marker is not None:
            assert example.marker in output


# --- deprecated import paths ----------------------------------------------------------

LEGACY_PACKAGES = ("aempsconn.filter", "aempsconn.objects", "aempsconn.modules")

# Every 1.1.1 module, the module that replaces it and the names it exported.
LEGACY_MODULES: dict[str, tuple[str, tuple[str, ...]]] = {
    "aempsconn.aemps": ("aempsconn", ("AempsConn",)),
    "aempsconn.filter": (
        "aempsconn.query",
        (
            "MaestrasFilter",
            "MaterialFilter",
            "MedicamentoFilter",
            "MedicamentosFilter",
            "NotaFilter",
            "PresentacionesFilter",
            "RegistroCambiosFilter",
            "VmppFilter",
        ),
    ),
    "aempsconn.filter.maestras": ("aempsconn.query.maestras", ("MaestrasFilter", "Maestra", "Id", "EnUso")),
    "aempsconn.filter.material": ("aempsconn.query.material", ("MaterialFilter", "NumRegistro")),
    "aempsconn.filter.medicamento": ("aempsconn.query.medicamento", ("MedicamentoFilter", "CodNacional")),
    "aempsconn.filter.medicamentos": ("aempsconn.query.medicamentos", ("MedicamentosFilter", "Nombre", "Sust")),
    "aempsconn.filter.nota": ("aempsconn.query.nota", ("NotaFilter", "NumRegistro")),
    "aempsconn.filter.presentaciones": ("aempsconn.query.presentaciones", ("PresentacionesFilter", "Vmpp")),
    "aempsconn.filter.registro_cambios": ("aempsconn.query.registro_cambios", ("RegistroCambiosFilter", "Fecha")),
    "aempsconn.filter.vmpp": ("aempsconn.query.vmpp", ("VmppFilter", "ModoArbol")),
    "aempsconn.objects": ("aempsconn.models", ()),
    "aempsconn.objects.atc": ("aempsconn.models.atc", ("ATCModel",)),
    "aempsconn.objects.descripcion_clinica": ("aempsconn.models.descripcion_clinica", ("DescripcionClinicaModel",)),
    "aempsconn.objects.documento": ("aempsconn.models.documento", ("DocumentoModel",)),
    "aempsconn.objects.documento_material": ("aempsconn.models.documento_material", ("DocumentoMaterialModel",)),
    "aempsconn.objects.estado": ("aempsconn.models.estado", ("EstadoModel",)),
    "aempsconn.objects.excipiente": ("aempsconn.models.excipiente", ("ExcipienteModel",)),
    "aempsconn.objects.foto": ("aempsconn.models.foto", ("FotoModel",)),
    "aempsconn.objects.item": ("aempsconn.models.item", ("ItemModel",)),
    "aempsconn.objects.material": ("aempsconn.models.material", ("MaterialModel",)),
    "aempsconn.objects.medicamento": (
        "aempsconn.models.medicamento",
        ("MedicamentoBase", "MedicamentoModel", "MedicamentosModel"),
    ),
    "aempsconn.objects.nota": ("aempsconn.models.nota", ("NotaModel",)),
    "aempsconn.objects.presentacion": ("aempsconn.models.presentacion", ("PresentacionModel", "PresentacionesModel")),
    "aempsconn.objects.principio_activo": ("aempsconn.models.principio_activo", ("PActivoModel",)),
    "aempsconn.objects.problema_suministro": ("aempsconn.models.problema_suministro", ("ProblemaSuministroModel",)),
    "aempsconn.objects.registro_cambios": ("aempsconn.models.registro_cambios", ("RegistroCambiosModel",)),
    "aempsconn.objects.seccion": ("aempsconn.models.seccion", ("SeccionModel",)),
    "aempsconn.objects.videos": ("aempsconn.models.videos", ("VideoModel",)),
    "aempsconn.modules": (
        "aempsconn.resources",
        ("Material", "Medicamento", "Medicamentos", "Notas", "Presentaciones", "RegistroCambios", "Vmpp"),
    ),
    "aempsconn.modules.material": ("aempsconn.resources.material", ("Material",)),
    "aempsconn.modules.medicamento": ("aempsconn.resources.medicamento", ("Medicamento",)),
    "aempsconn.modules.medicamentos": ("aempsconn.resources.medicamentos", ("Medicamentos",)),
    "aempsconn.modules.notas": ("aempsconn.resources.notas", ("Notas",)),
    "aempsconn.modules.presentaciones": ("aempsconn.resources.presentaciones", ("Presentaciones",)),
    "aempsconn.modules.registro_cambios": ("aempsconn.resources.registro_cambios", ("RegistroCambios",)),
    "aempsconn.modules.vmpp": ("aempsconn.resources.vmpp", ("Vmpp",)),
}


# The client attribute that replaces each 1.1.1 resource module.
CLIENT_ATTRIBUTES = {
    "material": "materiales",
    "medicamento": "medicamento",
    "medicamentos": "medicamentos",
    "notas": "notas",
    "presentaciones": "presentaciones",
    "registro_cambios": "registro_cambios",
    "vmpp": "vmpp",
}


def _advice(legacy: str) -> str:
    """Return what the warning of ``legacy`` recommends: documented public API only."""
    package, _, submodule = legacy.removeprefix("aempsconn.").partition(".")
    if package == "aemps":
        return "`aempsconn`"
    if package == "filter":
        return "`aempsconn.query`"
    if package == "objects":
        return "`aempsconn.models`"
    if not submodule:
        return "the attributes of `aempsconn.AempsConn`, such as `client.medicamentos`"
    return f"`client.{CLIENT_ATTRIBUTES[submodule]}`, an attribute of `aempsconn.AempsConn`"


@pytest.mark.parametrize("legacy", list(LEGACY_MODULES))
def test_legacy_module_warns_and_reexports_the_current_objects(fresh_imports: None, legacy: str) -> None:
    replacement, names = LEGACY_MODULES[legacy]
    with pytest.warns(DeprecationWarning, match="is deprecated; use") as caught:
        module = importlib.import_module(legacy)
    messages = {str(warning.message) for warning in caught}
    assert f"`{legacy}` is deprecated; use {_advice(legacy)}. See {MIGRATION_GUIDE_URL}" in messages
    for message in messages:
        # Warnings never point to internal modules.
        assert "aempsconn.resources" not in message
        assert "aempsconn.config" not in message
        assert "aempsconn.query." not in message
        assert "aempsconn.models." not in message
    current = importlib.import_module(replacement)
    for name in names:
        assert getattr(module, name) is getattr(current, name)
        assert name in module.__all__


def test_the_17_legacy_object_modules_exist() -> None:
    objects = [name for name in LEGACY_MODULES if name.startswith("aempsconn.objects.")]
    assert len(objects) == 17


def test_legacy_import_warning_points_at_the_importing_code(fresh_imports: None) -> None:
    code = compile("import aempsconn.aemps", "<user code>", "exec")
    with pytest.warns(DeprecationWarning, match="aempsconn.aemps") as caught:
        exec(code, {})  # noqa: S102 - runs an import statement as user code would
    assert [warning.filename for warning in caught] == ["<user code>"]


def test_legacy_modules_warn_once_per_import(fresh_imports: None) -> None:
    with pytest.warns(DeprecationWarning, match="aempsconn.aemps"):
        importlib.import_module("aempsconn.aemps")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        importlib.import_module("aempsconn.aemps")


def test_utils_package_is_removed() -> None:
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("aempsconn.utils")


# --- 1.1.1 constructor arguments ---------------------------------------------------------


def test_v1_constructor_arguments_are_accepted() -> None:
    proxies = {"https": "http://proxy.internal:3128"}
    with AempsConn(
        url="https://cima.aemps.es/cima/rest", retry=False, status_force_list=[503], proxies=proxies
    ) as client:
        assert client.closed is False
        assert "proxy.internal" in repr(client)
    with AempsConn("https://cima.aemps.es/cima/rest", True, [503], None) as positional:
        assert positional.closed is False


def test_v1_retry_false_disables_retries(mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]) -> None:
    mocked.get(f"{base_url}/medicamento", status=503)
    with AempsConn(retry=False) as client, pytest.raises(HTTPStatusError):
        list(client.medicamento.get(MedicamentoFilter().nregistro.equals("1")))
    assert len(mocked.calls) == 1
    assert no_sleep == []


def test_v1_status_force_list_selects_the_retried_statuses(
    mocked: responses.RequestsMock, base_url: str, no_sleep: list[float], cima_fixture: Callable[[str], Any]
) -> None:
    mocked.get(f"{base_url}/medicamento", status=503)
    mocked.get(f"{base_url}/medicamento", json=cima_fixture("medicamento_nregistro_51347.json"))
    mocked.get(f"{base_url}/notas", status=500, json={"error": "x"})
    with AempsConn(status_force_list=[503]) as client:
        (medicine,) = client.medicamento.get(MedicamentoFilter().nregistro.equals("51347"))
        assert medicine.nregistro == "51347"
        with pytest.raises(HTTPStatusError) as info:
            list(client.notas.get(NotaFilter().nregistro.equals("1")))
    assert info.value.status_code == 500
    assert len(no_sleep) == 1
    assert len(mocked.calls) == 3


# --- 1.1.1 filter-based iterator semantics -----------------------------------------------


def test_v1_medicamento_filter_is_a_lazy_iterator(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Callable[[str], Any]
) -> None:
    mocked.get(
        f"{base_url}/medicamento",
        match=[matchers.query_string_matcher("nregistro=51347")],
        json=cima_fixture("medicamento_nregistro_51347.json"),
    )
    found = client.medicamento.get(filter=MedicamentoFilter().nregistro.equals("51347"))
    assert isinstance(found, Iterator)
    assert len(mocked.calls) == 0
    assert [item.nregistro for item in found] == ["51347"]
    assert len(mocked.calls) == 1


def test_v1_medicamento_filter_without_result_yields_nothing(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(f"{base_url}/medicamento", status=204)
    assert list(client.medicamento.get(filter=MedicamentoFilter().nregistro.equals("0"))) == []


def test_v1_notas_filter_yields_one_list(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Callable[[str], Any]
) -> None:
    mocked.get(f"{base_url}/notas", json=cima_fixture("notas_69223.json"))
    yielded = list(client.notas.get(filter=NotaFilter().nregistro.equals("69223")))
    assert len(yielded) == 1
    assert all(isinstance(note, NotaModel) for note in yielded[0])


def test_v1_materiales_filter_yields_the_materials(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Callable[[str], Any]
) -> None:
    mocked.get(f"{base_url}/materiales", json=cima_fixture("materiales_videos_78632.json"))
    (material,) = client.materiales.get(filter=MaterialFilter().nregistro.equals("78632"))
    assert material.videos is not None


def test_v1_model_attribute_names_still_work(cima_fixture: Callable[[str], Any]) -> None:
    medicine = MedicamentoModel.model_validate(cima_fixture("medicamento_nregistro_51347.json"))
    assert medicine.principiosActivos is not None
    assert medicine.principiosActivos[0].pactivo_id is not None
    assert medicine.excipientes is not None
    assert medicine.excipientes[0].excipiente_id is not None
    assert medicine.docs is not None
    assert medicine.docs[0].url_html is not None
    assert medicine.viasAdministracion is not None
    assert isinstance(medicine.viasAdministracion[0], ItemModel)
    assert medicine.viasAdministracion[0].item_id is not None
    assert medicine.materialesInf is False
