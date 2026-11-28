"""The examples of the READMEs and the migration guide run against recorded CIMA responses.

Every fenced ``python`` block of ``README.md``, ``README.es.md`` and
``MIGRATION.md`` is executed on its own, in a fresh namespace and a temporary
working directory. HTTP is answered by a small CIMA stand-in built on
``responses`` and the files in ``tests/fixtures/cima``, so no request reaches
the network. Blocks fenced as ``python before`` hold 1.1.1 code in the migration
guide and are not run.

Both READMEs must also stay structurally equivalent: the same headings (level
and count), the same code blocks and the same Python code once comments are
removed.
"""

from __future__ import annotations

import io
import json
import logging
import re
import tokenize
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest
import requests
import responses
from requests import PreparedRequest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "cima"
README_EN = "README.md"
README_ES = "README.es.md"
MIGRATION = "MIGRATION.md"
DOCUMENTS = (README_EN, README_ES, MIGRATION)

RUNNABLE = "python"
NOT_RUN = "python before"

_FENCE = re.compile(r"^```(?P<info>.*)$")
_HEADING = re.compile(r"^(?P<level>#{1,6})\s+\S")
_CIMA_URL = re.compile(r"https://cima\.aemps\.es/cima/.*")

JSON_TYPE = "application/json;charset=UTF-8"
TEXT_TYPE = "text/plain;charset=UTF-8"
HTML_TYPE = "text/html;charset=UTF-8"

Reply = tuple[int, dict[str, str], bytes]


@dataclass(frozen=True)
class CodeBlock:
    """A fenced code block of a Markdown document."""

    document: str
    line: int
    info: str
    code: str


@dataclass(frozen=True)
class Markdown:
    """The headings (levels) and fenced code blocks of a Markdown document."""

    headings: list[int]
    blocks: list[CodeBlock]


def parse_markdown(document: str) -> Markdown:
    """Return the heading levels and the code blocks of ``document``, outside code."""
    headings: list[int] = []
    blocks: list[CodeBlock] = []
    lines = (ROOT / document).read_text(encoding="utf-8").splitlines()
    info: str | None = None
    start = 0
    body: list[str] = []
    for number, line in enumerate(lines, start=1):
        fence = _FENCE.match(line)
        if info is None:
            if fence:
                info, start, body = fence["info"].strip(), number, []
            elif heading := _HEADING.match(line):
                headings.append(len(heading["level"]))
        elif fence and not fence["info"].strip():
            blocks.append(CodeBlock(document, start, info, "\n".join(body) + "\n"))
            info = None
        else:
            body.append(line)
    assert info is None, f"{document}: the code block opened on line {start} is not closed"
    return Markdown(headings, blocks)


def runnable_blocks() -> list[CodeBlock]:
    """Return every block that must run: all ``python`` blocks of the three documents."""
    return [block for document in DOCUMENTS for block in parse_markdown(document).blocks if block.info == RUNNABLE]


def code_tokens(code: str) -> list[tuple[int, str]]:
    """Return the tokens of ``code`` without comments and blank-line tokens."""
    ignored = {tokenize.COMMENT, tokenize.NL}
    return [
        (token.type, token.string)
        for token in tokenize.generate_tokens(io.StringIO(code).readline)
        if token.type not in ignored
    ]


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_bytes())


def _results(name: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = _fixture(name)["resultados"]
    return items


def _json(payload: object) -> Reply:
    return 200, {"Content-Type": JSON_TYPE}, json.dumps(payload).encode()


def _no_content() -> Reply:
    return 204, {}, b""


@dataclass
class FakeCima:
    """A stand-in for CIMA that answers from the recorded responses.

    Lists are served with consistent pagination envelopes (200 items per page,
    ``totalFilas`` equal to the number of recorded items). Lookups of
    identifiers that appear in the recordings succeed; any other identifier
    gets the empty answer CIMA gives (HTTP 204 or ``[]``). Requests that CIMA
    would not understand are recorded in :attr:`unexpected` and answered with
    HTTP 404.
    """

    requests: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.medicamentos = _results("medicamentos.json")
        self.ficha_tecnica = _results("buscar_en_ficha_tecnica.json")
        self.presentaciones = _results("presentaciones.json")
        self.psuministro = _results("psuministro.json")
        self.cambios = _results("registro_cambios.json")
        self.known = {
            item["nregistro"] for item in (*self.medicamentos, *self.ficha_tecnica, *self.presentaciones, *self.cambios)
        } | {"51347", "69223", "78632", "80745"}

    def __call__(self, request: PreparedRequest) -> Reply:
        """Answer one request (the ``responses`` callback)."""
        url = request.url or ""
        self.requests.append(f"{request.method} {url}")
        parts = urlsplit(url)
        query = parse_qsl(parts.query)
        params = dict(query)
        path = parts.path.removeprefix("/cima/")
        accept = str(request.headers.get("Accept", ""))
        if path.startswith("rest/"):
            reply = self._rest(request.method or "", path.removeprefix("rest/"), params, query, accept, request.body)
        elif path.startswith("dochtml/"):
            reply = self._documents(path.removeprefix("dochtml/"))
        else:
            reply = None
        if reply is None:
            self.unexpected.append(f"{request.method} {url}")
            return 404, {"Content-Type": HTML_TYPE}, b"<html><body>Not Found</body></html>"
        return reply

    @staticmethod
    def _page(items: list[dict[str, Any]], params: dict[str, str]) -> Reply | None:
        if "pagina" not in params:
            return None
        number = int(params["pagina"])
        size = 200
        chunk = items[(number - 1) * size : number * size]
        return _json({"totalFilas": len(items), "pagina": number, "tamanioPagina": size, "resultados": chunk})

    def _detail(self, params: dict[str, str]) -> Reply | None:
        if params.get("cn") == "712729":
            return _json(_fixture("medicamento_cn_712729.json"))
        nregistro = params.get("nregistro")
        if "cn" in params:
            return _no_content()
        if nregistro is None:
            return None
        if nregistro not in self.known:
            return _no_content()
        detail = _fixture("medicamento_nregistro_51347.json")
        detail["nregistro"] = nregistro
        return _json(detail)

    def _rest(
        self,
        method: str,
        path: str,
        params: dict[str, str],
        query: list[tuple[str, str]],
        accept: str,
        body: bytes | str | None,
    ) -> Reply | None:
        segments = path.split("/")
        operation, rest = segments[0], segments[1:]
        if method == "POST":
            if operation != "buscarEnFichaTecnica" or not body or not json.loads(body):
                return None
            return self._page(self.ficha_tecnica, params)
        if operation == "medicamentos" and not rest:
            return self._page(self.medicamentos, params)
        if operation == "medicamento" and not rest:
            return self._detail(params)
        if operation == "presentaciones" and not rest:
            return self._page(self.presentaciones, params)
        if operation == "presentacion" and len(rest) == 1:
            known = {item["cn"] for item in self.presentaciones}
            if rest[0] not in known:
                return _no_content()
            detail = _fixture("presentacion_712729.json")
            detail["cn"] = rest[0]
            return _json(detail)
        if operation == "psuministro" and len(rest) <= 1:
            items = [item for item in self.psuministro if not rest or item["cn"] == rest[0]]
            return self._page(items, params)
        if operation == "vmpp" and not rest:
            recorded = "vmpp_modo_arbol.json" if params.get("modoArbol") == "1" else "vmpp.json"
            return self._page(_results(recorded), params)
        if operation in {"notas", "materiales"}:
            return self._per_medicine(operation, rest, params)
        if operation == "maestras" and not rest and "maestra" in params:
            recorded = "maestras_6_cinfa.json" if params["maestra"] == "6" else "maestras_1_metformina.json"
            return self._page(_results(recorded), params)
        if operation == "registroCambios" and not rest and "fecha" in params:
            wanted = {value for key, value in query if key == "nregistro"}
            items = [item for item in self.cambios if not wanted or item["nregistro"] in wanted]
            return self._page(items, params)
        if operation == "docSegmentado" and len(rest) == 2 and rest[1] in {"1", "2"} and "nregistro" in params:
            return self._segmented(rest[0], accept)
        return None

    @staticmethod
    def _per_medicine(operation: str, rest: list[str], params: dict[str, str]) -> Reply | None:
        if len(rest) == 1:
            nregistro = rest[0]
        elif not rest and "nregistro" in params:
            nregistro = params["nregistro"]
        else:
            return None
        recorded = {
            ("notas", "69223"): "notas_69223.json",
            ("materiales", "78632"): "materiales_videos_78632.json",
            ("materiales", "80745"): "materiales_docs_80745.json",
        }.get((operation, nregistro))
        return _json(_fixture(recorded) if recorded else [])

    @staticmethod
    def _segmented(operation: str, accept: str) -> Reply | None:
        if operation == "secciones":
            return _json(_fixture("doc_secciones_1_51347.json"))
        if operation != "contenido":
            return None
        if accept == "text/plain":
            return 200, {"Content-Type": TEXT_TYPE}, (FIXTURES / "doc_contenido_1_51347_4.1.txt").read_bytes()
        if accept == "text/html":
            return 200, {"Content-Type": HTML_TYPE}, (FIXTURES / "doc_contenido_2_51347_1.html").read_bytes()
        return _json(_fixture("doc_contenido_1_51347_4.1.json"))

    @staticmethod
    def _documents(path: str) -> Reply | None:
        segments = path.split("/")
        recorded = {
            ("ft", "FichaTecnica.html"): "dochtml_ft_51347_4.1.html",
            ("p", "Prospecto.html"): "doc_contenido_2_51347_1.html",
        }.get((segments[0], segments[-1]))
        if recorded is None or len(segments) not in {3, 4}:
            return None
        return 200, {"Content-Type": HTML_TYPE}, (FIXTURES / recorded).read_bytes()


@pytest.fixture
def fake_cima() -> Iterator[FakeCima]:
    """Serve every CIMA URL from the recorded responses while the test runs."""
    cima = FakeCima()
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        for method in (responses.GET, responses.POST):
            mock.add_callback(method, _CIMA_URL, callback=cima)
        yield cima


@pytest.fixture
def _restore_logging() -> Iterator[None]:
    """Undo logger level changes that an example makes."""
    logger = logging.getLogger("aempsconn")
    level = logger.level
    yield
    logger.setLevel(level)


@pytest.mark.usefixtures("_restore_logging")
@pytest.mark.parametrize("block", runnable_blocks(), ids=lambda block: f"{block.document}:{block.line}")
def test_example_runs(block: CodeBlock, fake_cima: FakeCima, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    code = compile(block.code, f"{block.document}:{block.line}", "exec")
    exec(code, {"__name__": "__readme_example__"})  # noqa: S102  # runs the repository's own documentation examples
    assert fake_cima.unexpected == []


def test_every_document_has_runnable_examples() -> None:
    counts = dict.fromkeys(DOCUMENTS, 0)
    for block in runnable_blocks():
        counts[block.document] += 1
    assert all(count > 0 for count in counts.values()), counts


@pytest.mark.parametrize("document", DOCUMENTS)
def test_code_blocks_are_python_or_shell(document: str) -> None:
    infos = {block.info for block in parse_markdown(document).blocks}
    assert infos <= {RUNNABLE, NOT_RUN, "bash", "text"}, infos


def test_readmes_have_the_same_headings() -> None:
    english = parse_markdown(README_EN).headings
    spanish = parse_markdown(README_ES).headings
    assert english == spanish
    assert english.count(1) == 1


def test_readmes_have_the_same_code_blocks() -> None:
    english = parse_markdown(README_EN).blocks
    spanish = parse_markdown(README_ES).blocks
    assert [block.info for block in english] == [block.info for block in spanish]
    for en, es in zip(english, spanish, strict=True):
        if en.info == RUNNABLE:
            assert code_tokens(en.code) == code_tokens(es.code), f"{en.line} vs {es.line}"


# The READMEs are also the PyPI description, where relative links do not resolve,
# so they link to the other documents with absolute repository URLs.
REPOSITORY_FILES = "https://github.com/fqlenos/aempsconn/blob/main/"


@pytest.mark.parametrize(
    ("document", "links"),
    [
        (README_EN, (REPOSITORY_FILES + README_ES, REPOSITORY_FILES + MIGRATION)),
        (README_ES, (REPOSITORY_FILES + README_EN, REPOSITORY_FILES + MIGRATION)),
        (MIGRATION, (README_EN,)),
    ],
)
def test_documents_link_to_each_other_at_the_top(document: str, links: tuple[str, ...]) -> None:
    top = "\n".join((ROOT / document).read_text(encoding="utf-8").splitlines()[:8])
    for link in links:
        assert f"]({link})" in top, link


# Inline links and images, reference definitions and HTML attributes. Only
# absolute web URLs and anchors within the same document are accepted.
_LINK_TARGETS = (
    re.compile(r"\]\(\s*<?(?P<target>[^)\s>]*)"),
    re.compile(r"^\s*\[[^\]]+\]:\s*<?(?P<target>\S*?)>?(?:\s|$)", re.MULTILINE),
    re.compile(r"\b(?:href|src)\s*=\s*[\"']?(?P<target>[^\"'\s>]*)", re.IGNORECASE),
)
_ABSOLUTE_TARGET = re.compile(r"^(?:https://|http://|mailto:|#)")


def relative_links(text: str) -> list[str]:
    """Return the link targets of ``text`` that are neither web URLs nor anchors."""
    return [
        match["target"]
        for pattern in _LINK_TARGETS
        for match in pattern.finditer(text)
        if not _ABSOLUTE_TARGET.match(match["target"])
    ]


@pytest.mark.parametrize("document", [README_EN, README_ES])
def test_readmes_never_link_to_repository_files_relatively(document: str) -> None:
    text = (ROOT / document).read_text(encoding="utf-8")
    assert relative_links(text) == []
    assert f"]({REPOSITORY_FILES}{MIGRATION})" in text
    assert f"]({REPOSITORY_FILES}LICENSE)" in text


@pytest.mark.parametrize(
    "link",
    [
        "[LICENSE](LICENSE)",
        "[guide](./MIGRATION.md#changes)",
        "[README](README.es.md)",
        "![logo](docs/logo.png)",
        "[code]( src/aempsconn/client.py )",
        "[licence]: LICENSE",
        '<a href="CONTRIBUTING.md">',
        "<img src='docs/logo.png'>",
        "[empty]()",
    ],
)
def test_the_relative_link_check_finds_every_kind_of_link(link: str) -> None:
    assert relative_links(f"Before\n{link}\nafter.\n") != []


@pytest.mark.parametrize(
    "link",
    [
        f"[LICENSE]({REPOSITORY_FILES}LICENSE)",
        "[defaults](#defaults)",
        "[CIMA](https://cima.aemps.es/cima/rest)",
        "[mail](mailto:maintainer@example.com)",
        f"[licence]: {REPOSITORY_FILES}LICENSE",
        '<a href="https://github.com/fqlenos/aempsconn">',
    ],
)
def test_the_relative_link_check_accepts_web_urls_and_anchors(link: str) -> None:
    assert relative_links(f"Before\n{link}\nafter.\n") == []


def test_deprecation_warnings_link_to_the_published_guide() -> None:
    from aempsconn._compat import MIGRATION_GUIDE_URL

    assert MIGRATION_GUIDE_URL == REPOSITORY_FILES + MIGRATION


def test_the_source_distribution_ships_the_linked_documents() -> None:
    # Checked in the project metadata; the built archive is checked by the packaging gate.
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    included = pyproject["tool"]["poetry"]["include"]
    assert {"path": MIGRATION, "format": "sdist"} in included
    assert {"path": README_ES, "format": "sdist"} in included
    assert (ROOT / MIGRATION).is_file()
    assert (ROOT / README_ES).is_file()


@pytest.mark.parametrize("document", [README_EN, README_ES])
def test_readmes_link_to_both_aemps_documents(document: str) -> None:
    text = (ROOT / document).read_text(encoding="utf-8")
    assert "(https://cima.aemps.es/cima/resources/docs/CIMA_REST_API.pdf)" in text
    assert "(https://www.aemps.gob.es/industria/etiquetado/docs/Infografia-envase-medicamento.pdf)" in text


def test_markdown_parser_reads_headings_outside_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample = "# Title\n\n```python\n# not a heading\nx = 1\n```\n\n## Section\n\n```python before\ny = 2\n```\n"
    (tmp_path / "SAMPLE.md").write_text(sample, encoding="utf-8")
    monkeypatch.setattr(f"{__name__}.ROOT", tmp_path)
    parsed = parse_markdown("SAMPLE.md")
    assert parsed.headings == [1, 2]
    assert [(block.info, block.code, block.line) for block in parsed.blocks] == [
        ("python", "# not a heading\nx = 1\n", 3),
        ("python before", "y = 2\n", 10),
    ]


def test_unknown_requests_are_reported(fake_cima: FakeCima) -> None:
    url = "https://cima.aemps.es/cima/rest/desconocido"
    response = requests.get(url, timeout=5)
    assert response.status_code == 404
    assert fake_cima.unexpected == [f"GET {url}"]


def test_lookups_of_unknown_identifiers_have_no_result(fake_cima: FakeCima) -> None:
    from aempsconn import AempsConn

    with AempsConn() as client:
        assert client.medicamento.get(nregistro="00000") is None
        assert client.presentacion.get(cn="000000") is None
        assert client.notas.get(nregistro="00000") == []
        assert client.materiales.get(nregistro="00000") is None
    assert fake_cima.unexpected == []
