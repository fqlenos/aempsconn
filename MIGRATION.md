# Migrating from aempsconn 1.1.1 to 2.0.0

[README](README.md) · [README en español](README.es.md)

Version 2.0.0 is a major release. Code written for 1.1.1 keeps working: the old import paths, the constructor
arguments and the chainable filter objects are still available, and the old import paths emit a
`DeprecationWarning` that points to their replacement. Some behaviour has changed, mostly to fix bugs; each change
is listed below with a "before" (1.1.1) and an "after" (2.0.0) example.

## Deprecation timeline

| 1.1.1 import path | 2.0.0 replacement | Status |
|---|---|---|
| `aempsconn.aemps` (`AempsConn`) | `aempsconn` | deprecated, works with a `DeprecationWarning` |
| `aempsconn.filter` and its submodules | `aempsconn.query` | deprecated, works with a `DeprecationWarning` |
| `aempsconn.objects` and its submodules | `aempsconn.models` | deprecated, works with a `DeprecationWarning` |
| `aempsconn.modules` and its submodules | the attributes of `AempsConn` (`client.medicamentos`, `client.notas`, ...) | deprecated, works with a `DeprecationWarning` |
| `aempsconn.utils` and its submodules | see [`aempsconn.utils` was removed](#aempsconnutils-was-removed) | removed |

The deprecated paths stay for the whole 2.x series and will be removed no earlier than 3.0. To find the places to
update, run your tests with warnings shown as errors, for example `python -W error::DeprecationWarning`.

## Python 3.11 or later

1.1.1 declared support for Python 3.10 but used features of Python 3.11, so it failed on 3.10 (issue #28). 2.0.0
declares `requires-python = ">=3.11"`, so pip will not install it on older versions, and it is tested on Python
3.11 to 3.15.

## Imports

```python before
from aempsconn.aemps import AempsConn
from aempsconn.filter import MedicamentosFilter
from aempsconn.objects.medicamento import MedicamentoModel
```

```python
from aempsconn import AempsConn
from aempsconn.models import MedicamentoModel
from aempsconn.query import MedicamentosFilter
```

## `aempsconn.utils` was removed

`aempsconn.utils` held internal plumbing (the request handler, a response decorator, the base module and the
constants) and has no replacement module. The pieces that are still useful moved:

| 1.1.1 | 2.0.0 |
|---|---|
| `aempsconn.utils.filter` (`Filter`, `Filterable`, `Text`, `Bool`, `Integer`, ...) | the filter objects of `aempsconn.query` (`MedicamentosFilter`, ...) or keyword arguments |
| `aempsconn.utils.constants.CIMA_URL` | the default base URL, `https://cima.aemps.es/cima/rest`; pass another one as `AempsConn(url=...)` |
| `aempsconn.utils.constants.TOTAL_RETRIES`, `BACKOFF_FACTOR`, `BACKOFF_MAX`, `STATUS_FORCE_LIST` | `aempsconn.RetryPolicy` (passed as `retries=`) |
| `aempsconn.utils.request_handler.ReqHandler`, `aempsconn.utils.hof`, `aempsconn.utils.module` | no public replacement; use `AempsConn` |

```python before
from aempsconn.utils.constants import CIMA_URL
from aempsconn.utils.filter import Filterable
```

```python
from aempsconn import AempsConn
from aempsconn.query import MedicamentosFilter

CIMA_URL = "https://cima.aemps.es/cima/rest"  # the default base URL of AempsConn
with AempsConn(url=CIMA_URL) as client:
    print(client.medicamentos.get(MedicamentosFilter().nombre.equals("metformina")))
```

## Keyword arguments

Every resource now accepts validated keyword arguments named as the CIMA parameters. Filter objects still work and
send identical requests, but they cannot be combined with keyword arguments in the same call
(`QueryValidationError`).

```python before
from aempsconn.aemps import AempsConn
from aempsconn.filter import MedicamentosFilter

aemps = AempsConn()
for med in aemps.medicamentos.get(filter=MedicamentosFilter().nombre.startswith(value="meto")):
    print(med.nombre)
```

```python
from aempsconn import AempsConn

with AempsConn() as client:
    for med in client.medicamentos.get(nombre="meto*"):
        print(med.nombre)
```

The filter methods `contains` and `startswith` still add the CIMA `*` wildcard; keyword arguments send the value
verbatim, so write the wildcard yourself.

## Client lifecycle, timeouts and retries

In 1.1.1 every attribute access (`aemps.medicamentos`) created a new HTTP session that was never closed, requests
had no timeout, and retries used urllib3 with backoff factor 0.1, up to 180 s between attempts and the statuses
500, 501, 502, 503, 504, 520 and 525. In 2.0.0:

- the client owns one connection pool, created once, and should be closed (`close()` or a `with` block); using it
  afterwards raises `ClientClosedError`;
- every request has a connect timeout of 5 s, a read timeout of 30 s and a total limit of 60 s per attempt;
- reads are retried 3 times with full-jitter backoff (0.5 s × 2ⁿ, at most 10 s) on connection errors, timeouts and
  the statuses 429, 500, 502, 503 and 504, and `Retry-After` is honoured;
- the 1.1.1 arguments keep their meaning: `url` is the base URL, `retry=False` disables retries,
  `status_force_list` replaces the retried statuses and `proxies` sets the proxies. The new `retries=` argument
  cannot be combined with `retry=False` or `status_force_list`.

```python before
from aempsconn.aemps import AempsConn

aemps = AempsConn(retry=True, status_force_list=[500, 503])
```

```python
from aempsconn import AempsConn, RetryPolicy, Timeout

with AempsConn(timeout=Timeout(connect=5, read=30, total=60), retries=RetryPolicy(statuses=frozenset({500, 503}))):
    pass

legacy = AempsConn(retry=True, status_force_list=[500, 503])  # still accepted
legacy.close()
```

## Dates

In 1.1.1 the status dates (`estado.aut`, `estado.susp`, `estado.rev`) were converted with the local time zone of
the machine into naive `datetime` values, and a value that could not be converted (for example a date before 1970
on Windows) silently became `None`; the other date fields were left to pydantic's default parsing. In 2.0.0 every
date field is a timezone-aware `datetime` in Europe/Madrid, the same on every machine and including dates before
1970, and a value that cannot be converted raises `ResponseValidationError` instead of disappearing.

```python before
for med in aemps.medicamento.get(filter=MedicamentoFilter().nregistro.equals("51347")):
    print(med.estado.aut)  # naive, in the machine's local time
```

```python
from aempsconn import AempsConn

with AempsConn() as client:
    med = client.medicamento.get(nregistro="51347")
    if med is not None and med.estado is not None:
        print(med.estado.aut, med.estado.aut.tzinfo if med.estado.aut else None)  # aware, Europe/Madrid
    for note in client.notas.get(nregistro="69223"):
        print(note.fecha)  # aware, Europe/Madrid
```

## "Not found" results

CIMA answers a lookup that finds nothing with an empty response (HTTP 204) or an empty list. 1.1.1 crashed on
them. In 2.0.0 the keyword forms return `None` (`medicamento`, `presentacion`, `materiales`) or an empty list
(`notas`), and the filter forms keep the 1.1.1 iterator semantics but yield nothing.

```python before
for med in aemps.medicamento.get(filter=MedicamentoFilter().nregistro.equals("00000")):
    print(med.nombre)  # 1.1.1 failed while parsing the empty response
```

```python
from aempsconn import AempsConn
from aempsconn.query import MedicamentoFilter

with AempsConn() as client:
    print(client.medicamento.get(nregistro="00000"))  # None
    print(list(client.medicamento.get(MedicamentoFilter().nregistro.equals("00000"))))  # []
```

## Pagination

1.1.1 sent the first request without `pagina`, computed one page too many, requested the remaining pages in
parallel, yielded them in completion order (so the order changed between runs) and could stop early without an
error. In 2.0.0:

- list operations return a `PagedResult`, still an iterator, so `for` loops keep working;
- every page request sends `pagina`, page 1 included (`pagina=1`);
- exactly `ceil(totalFilas / tamanioPagina)` pages are requested, lazily and in order, and taking the first item
  requests only page 1;
- prefetching is optional (`AempsConn(max_workers=2..4)`) and keeps the order;
- if the first page fails, or its results do not fit the model, the original error is raised (for example
  `HTTPStatusError`, `CimaTimeoutError` or `ResponseValidationError`); if a later page fails, or any page is
  inconsistent, `PaginationError` is raised naming the operation and the page, with the original error as its
  cause. A partial list is never returned silently;
- a result that failed keeps raising the same error when it is iterated again; call `get(...)` again to retry.

```python
from aempsconn import AempsConn, PaginationError

with AempsConn() as client:
    result = client.medicamentos.get(nombre="metformina")
    print(result.total, result.first_page().number)
    try:
        names = [med.nombre for med in result]
    except PaginationError as err:
        print("page", err.page, "failed:", err.__cause__)
```

## Validation errors

CIMA ignores parameter values it does not understand and then returns unfiltered results, which 1.1.1 passed
through. 2.0.0 validates every value before sending it, for keyword arguments and filter objects alike, and raises
`QueryValidationError` (a `ValueError`) naming the parameter and the accepted values. Filter objects raise it when
the operator is called.

```python
from aempsconn import AempsConn, QueryValidationError
from aempsconn.query import MedicamentosFilter

with AempsConn() as client:
    try:
        client.registro_cambios.get(fecha="2026-11-20")  # must be dd/mm/yyyy, a date or a datetime
    except QueryValidationError as err:
        print(err.parameter, err.accepted)
    try:
        MedicamentosFilter().sust.equals(9)  # sust accepts 1 to 5
    except QueryValidationError as err:
        print(err.parameter, err.accepted)
```

`maestra` (in `maestras`) and `fecha` (in `registroCambios`) are now required, because CIMA returns an empty
response without them. A missing identifier (`nregistro` or `cn`) raises `QueryValidationError` with the message
`nregistro is required` (or `cn is required`).

A filter object of the wrong class is now rejected. In 1.1.1, `aemps.notas.get(filter=MedicamentosFilter()...)`
was accepted and silently sent parameters that the endpoint does not document; 2.0.0 raises
`QueryValidationError` naming the expected class before sending anything.

```python
from aempsconn import AempsConn, QueryValidationError
from aempsconn.query import MedicamentosFilter

with AempsConn() as client:
    try:
        client.notas.get(MedicamentosFilter().num_registro.equals("51347"))  # type checkers flag it too
    except QueryValidationError as err:
        print(err)  # the filter must be a NotaFilter, not a MedicamentosFilter (...)
```

## Errors

1.1.1 let the exceptions of requests and pydantic propagate unchanged. 2.0.0 raises its own hierarchy, rooted at
`AempsConnError`: `ConfigurationError`, `QueryValidationError`, `ClientClosedError`, `TransportError`
(`CimaTimeoutError`, `CimaConnectionError`), `ResponseError` (`HTTPStatusError`, `UnexpectedContentTypeError`,
`ResponseTooLargeError`, `ResponseDecodeError`, `ResponseValidationError`, `RedirectError`) and `PaginationError`.
The original exception is chained as `__cause__`. Code that caught `requests.exceptions.RequestException` should
catch `AempsConnError` instead.

```python before
import requests

try:
    medicines = list(aemps.medicamentos.get(filter=MedicamentosFilter().nombre.equals("x")))
except requests.exceptions.RequestException as err:
    print(err)
```

```python
from aempsconn import AempsConn, AempsConnError

with AempsConn() as client:
    try:
        medicines = list(client.medicamentos.get(nombre="metformina"))
    except AempsConnError as err:
        print(err)
```

## Model changes

- `PresentacionesModel` is now a pydantic model; in 1.1.1 it was a plain class and parsing presentations failed.
- Only identity fields are required; every other field is optional, because CIMA omits documented fields. 1.1.1
  rejected records with missing fields (for example, `ItemModel.item_id` and `nombre` were required).
- `NotaModel`: `referencia` also accepts the documented spelling `ref`, every field is optional, and a `tipo`
  other than 1 is kept as an `int` instead of failing.
- `MaterialModel`: `videos` (as returned by CIMA) and `video` (as documented) are both accepted, and an empty
  answer (`[]`) means "no materials" instead of failing.
- `RegistroCambiosModel`: `cambio` also accepts the documented spelling `cambios` and is readable through a
  `cambios` property; `tipoCambio` and the changed areas are enums, and unknown values stay plain `int` or `str`.
- Response codes are enums from `aempsconn.enums` (`TipoDocumento`, `TipoNota`, `TipoCambio`, `TipoFoto`,
  `CambioRegistro`); an unknown code stays a plain value.
- Fields that the models do not declare are kept and readable through `model_extra`.
- New models: `PresentacionDetalleModel`, `VmpArbolModel`, `VmppArbolItemModel` and the base `CimaModel`.

```python
from aempsconn import AempsConn

with AempsConn() as client:
    material = client.materiales.get(nregistro="78632")
    print(material.videos if material else None)
    for change in client.registro_cambios.get(fecha="20/11/2026"):
        print(change.cambio == change.cambios, change.tipoCambio)
```

## `maestras` filter sends `Id`

The `id` operator of `MaestrasFilter` now sends the documented spelling `Id` instead of `id`. CIMA accepts both, so
the results do not change. The keyword argument is `id` and is also sent as `Id`.

```python
from aempsconn import AempsConn
from aempsconn.enums import Maestra
from aempsconn.query import MaestrasFilter

with AempsConn() as client:
    query = MaestrasFilter().maestra.equals(Maestra.PRINCIPIOS_ACTIVOS).id.equals(1359)  # sends maestra=1&Id=1359
    print([item.nombre for item in client.maestras.get(query)])
    print([item.nombre for item in client.maestras.get(maestra=Maestra.PRINCIPIOS_ACTIVOS, id=1359)])
```

## `vmpp` tree view

With `modoArbol=1`, CIMA returns each VMP with its VMPPs, a shape that 1.1.1 parsed as clinical descriptions. In
2.0.0 the tree view returns `VmpArbolModel` items. `VmppFilter().modo_arbol.equals(True)` returns a new filter
object, a `VmppArbolFilter`, and that returned object must be passed to `get`: a plain `VmppFilter` that was
modified in place to hold `modoArbol=1` is rejected with `QueryValidationError`.

```python before
query = VmppFilter()
query.nombre.contains("metotrexato")
query.modo_arbol.equals(True)
for desc_cli in aemps.vmpp.get(filter=query):  # now rejected: use the filter that equals(True) returns
    print(desc_cli.vmpDesc)
```

```python
from aempsconn import AempsConn
from aempsconn.query import VmppFilter

with AempsConn() as client:
    tree = VmppFilter().nombre.contains("metotrexato").modo_arbol.equals(True)
    for vmp in client.vmpp.get(tree):
        print(vmp.vmp, [pack.vmpp for pack in vmp.vmpps or []])
    for vmp in client.vmpp.get(nombre="*metotrexato*", modoArbol=True):  # keyword form
        print(vmp.vmp)
```

## New operations

2.0.0 adds the operations that 1.1.1 did not cover: `client.buscar_en_ficha_tecnica`, `client.presentacion`,
`client.psuministro`, `client.maestras`, `client.doc_segmentado` and `client.documentos`. See the
[README](README.md#basic-usage-of-every-resource) for examples.
