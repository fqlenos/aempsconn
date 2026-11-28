# aempsconn

[English](https://github.com/fqlenos/aempsconn/blob/main/README.md) · [Guía de migración desde 1.1.1 (en inglés)](https://github.com/fqlenos/aempsconn/blob/main/MIGRATION.md)

aempsconn es un SDK de Python con tipos para la API REST de CIMA de la Agencia Española de Medicamentos y
Productos Sanitarios ([AEMPS](https://cima.aemps.es/cima/publico/home.html)). Envía las peticiones HTTP, valida
los parámetros, recorre la paginación y devuelve modelos de pydantic, de modo que trabajas con objetos de Python en
lugar de JSON en bruto.

El SDK sigue el
[documento oficial de la API REST de CIMA v1.23](https://cima.aemps.es/cima/resources/docs/CIMA_REST_API.pdf). Los
nombres de parámetros y campos son los nombres en español que usa CIMA, de modo que el documento oficial y el SDK
se leen igual. El proyecto no está vinculado a la AEMPS.

Contenido: [requisitos](#requisitos) · [instalación](#instalación) · [inicio rápido](#inicio-rápido) ·
[uso básico de cada recurso](#uso-básico-de-cada-recurso) · [obtener todos los datos](#obtener-todos-los-datos) ·
[referencia](#referencia) · [configuración](#configuración) · [excepciones](#excepciones) ·
[cobertura de la API](#cobertura-de-la-api) ·
[datos de CIMA y normativa de etiquetado](#datos-de-cima-y-normativa-de-etiquetado) ·
[seguridad](#seguridad) · [migrar desde 1.1.1](#migrar-desde-111) · [desarrollo](#desarrollo) ·
[contribuir](#contribuir) · [licencia](#licencia) · [aviso legal](#aviso-legal)

## Requisitos

- Python 3.11 o posterior. La CI prueba Python 3.11, 3.12, 3.13, 3.14 y 3.15. Python 3.10 y anteriores no están
  soportados.
- Acceso de red a `https://cima.aemps.es`.
- Dependencias de ejecución: pydantic 2, requests 2 y urllib3 2 (y `tzdata` en Windows, para la zona horaria
  Europe/Madrid).

## Instalación

```bash
pip install aempsconn
```

## Inicio rápido

```python
from aempsconn import AempsConn

with AempsConn() as client:
    for med in client.medicamentos.get(nombre="metformina", comerc=True):
        print(med.nregistro, med.nombre)
```

`AempsConn()` no necesita configuración: usa la URL base oficial, verifica TLS, aplica límites de tiempo y
reintenta las lecturas fallidas un número acotado de veces. Un cliente mantiene un único pool de conexiones y se
puede compartir entre hilos. Ciérralo cuando termines, o úsalo en un bloque `with` como arriba.

## Uso básico de cada recurso

Cada receta es autónoma y se puede pegar en una sesión de Python. Cada recurso es un atributo del cliente, y cada
argumento es un argumento con nombre que se llama como el parámetro de CIMA. El SDK es una biblioteca: no tiene
interfaz de línea de comandos.

### Buscar medicamentos por nombre

```python
from aempsconn import AempsConn

client = AempsConn()
for med in client.medicamentos.get(nombre="metformina"):
    print(med.nregistro, med.nombre, med.labtitular)

# CIMA acepta "*" como comodín en los parámetros de texto (observado, no documentado).
for med in client.medicamentos.get(nombre="metfor*", comerc=True, receta=True):
    print(med.nombre)
client.close()
```

### Buscar por código nacional o número de registro

```python
from aempsconn import AempsConn

client = AempsConn()
for med in client.medicamentos.get(cn="712729"):
    print(med.nregistro, med.nombre)

for med in client.medicamentos.get(nregistro="51347"):
    print(med.nregistro, med.nombre)
client.close()
```

### Buscar por principio activo, código ATC u otros criterios

```python
from aempsconn import AempsConn
from aempsconn.enums import Sust

client = AempsConn()
for med in client.medicamentos.get(practiv1="metformina", practiv2="sitagliptina"):
    print(med.nombre)

for med in client.medicamentos.get(atc="A10BA02", comerc=True):
    print(med.nombre)

for med in client.medicamentos.get(sust=Sust.BIOLOGICOS, biosimilar=True):
    print(med.nombre)
client.close()
```

Están disponibles todos los parámetros de búsqueda del documento oficial; consulta [recursos y
parámetros](#recursos-y-parámetros).

### Obtener un medicamento

```python
from aempsconn import AempsConn

client = AempsConn()
med = client.medicamento.get(nregistro="51347")  # o client.medicamento.get(cn="712729")
if med is not None:
    print(med.nombre, med.pactivos)
    for presentation in med.presentaciones or []:
        print(presentation.cn, presentation.nombre, presentation.comerc)
    for ingredient in med.principiosActivos or []:
        print(ingredient.nombre, ingredient.cantidad, ingredient.unidad)

print(client.medicamento.get(nregistro="00000"))  # None: CIMA no tiene ese medicamento
client.close()
```

### Presentaciones

```python
from aempsconn import AempsConn

client = AempsConn()
for presentation in client.presentaciones.get(nregistro="51347"):
    print(presentation.cn, presentation.nombre)

detail = client.presentacion.get(cn="712729")  # None si el código no existe
if detail is not None:
    print(detail.nombre, detail.labtitular, detail.psum)
client.close()
```

### Buscar en el texto de la ficha técnica

Cada criterio indica una sección de la ficha técnica, un texto y si la sección debe contenerlo. Se deben cumplir
todos los criterios.

```python
from aempsconn import AempsConn, CriterioFichaTecnica
from aempsconn.enums import Contiene

client = AempsConn()
criterios = [
    CriterioFichaTecnica("4.1", "acidez", Contiene.SI),
    CriterioFichaTecnica("4.1", "estómago", Contiene.NO),
]
for med in client.buscar_en_ficha_tecnica.get(criterios):
    print(med.nregistro, med.nombre)
client.close()
```

### Problemas de suministro

```python
from aempsconn import AempsConn

client = AempsConn()
for problem in client.psuministro.get():  # todos los problemas de suministro actuales
    print(problem.cn, problem.nombre, problem.fini, problem.activo)

for problem in client.psuministro.get(cn="718816"):  # los problemas de una presentación
    print(problem.observ)
client.close()
```

### Descripciones clínicas (VMP y VMPP)

```python
from aempsconn import AempsConn

client = AempsConn()
for description in client.vmpp.get(practiv1="metformina"):
    print(description.vmp, description.vmpDesc, description.vmppDesc)

# modoArbol=True devuelve cada VMP con sus VMPP (estructura observada, no documentada).
for vmp in client.vmpp.get(practiv1="metformina", modoArbol=True):
    print(vmp.vmp, [pack.vmpp for pack in vmp.vmpps or []])
client.close()
```

### Notas de seguridad

```python
from aempsconn import AempsConn

client = AempsConn()
for note in client.notas.get(nregistro="69223"):  # una lista; vacía si no hay ninguna
    print(note.fecha, note.referencia, note.asunto, note.url)
client.close()
```

### Materiales informativos

```python
from aempsconn import AempsConn

client = AempsConn()
material = client.materiales.get(nregistro="78632")  # None si el medicamento no tiene
if material is not None:
    for document in material.listaDocsPaciente or []:
        print(document.nombre, document.url)
    for video in material.videos or []:
        print(video.url)
client.close()
```

### Tablas maestras

`maestra` es obligatorio. Cada catálogo es un miembro de `Maestra`.

```python
from aempsconn import AempsConn
from aempsconn.enums import Maestra

client = AempsConn()
for item in client.maestras.get(maestra=Maestra.PRINCIPIOS_ACTIVOS, nombre="metformina"):
    print(item.item_id, item.codigo, item.nombre)

for lab in client.maestras.get(maestra=Maestra.LABORATORIOS, nombre="cinfa"):
    print(lab.nombre)

# enuso=False también devuelve principios activos que no usa ningún medicamento.
for item in client.maestras.get(maestra=Maestra.PRINCIPIOS_ACTIVOS, nombre="metformina", enuso=False):
    print(item.nombre)
client.close()
```

### Documentos segmentados

La ficha técnica (`FICHA_TECNICA`) y el prospecto (`PROSPECTO`) se pueden leer sección a sección, como secciones
con tipos, HTML o texto plano.

```python
from aempsconn import AempsConn
from aempsconn.enums import FormatoContenido, TipoDocSegmentado

client = AempsConn()
for section in client.doc_segmentado.secciones(TipoDocSegmentado.FICHA_TECNICA, nregistro="51347"):
    print(section.seccion, section.titulo)

sections = client.doc_segmentado.contenido(TipoDocSegmentado.FICHA_TECNICA, nregistro="51347", seccion="4.1")
print(sections[0].contenido)  # fragmento HTML dentro de un SeccionModel

text = client.doc_segmentado.contenido(
    TipoDocSegmentado.FICHA_TECNICA, nregistro="51347", seccion="4.1", formato=FormatoContenido.TEXT
)
html = client.doc_segmentado.contenido(
    TipoDocSegmentado.PROSPECTO, nregistro="51347", seccion="1", formato=FormatoContenido.HTML
)
print(text[:80], len(html))
client.close()
```

### Fichas técnicas y prospectos en HTML

```python
from aempsconn import AempsConn

client = AempsConn()
sheet = client.documentos.ficha_tecnica("51347")  # el documento completo
indications = client.documentos.ficha_tecnica("51347", seccion="4.1")
leaflet = client.documentos.prospecto("51347", seccion="1")
print(len(sheet), len(indications), len(leaflet))
client.close()
```

Los documentos PDF y las imágenes que enlaza CIMA (`docs[].url`, `docs[].url_html`, `fotos[].url`, los campos `url`
de los materiales) se exponen como URL; el SDK no los descarga.

### Registro de cambios

```python
from datetime import date

from aempsconn import AempsConn

client = AempsConn()
for change in client.registro_cambios.get(fecha=date(2026, 11, 20)):
    print(change.nregistro, change.fecha, change.tipoCambio, change.cambio)

# También vale una cadena dd/mm/aaaa, y nregistro se puede repetir.
for change in client.registro_cambios.get(fecha="20/11/2026", nregistro=["51347", "BE114572"]):
    print(change.nregistro, change.tipoCambio)
client.close()
```

### Paginación

Las operaciones de lista devuelven un `PagedResult`: un iterador perezoso en el orden de CIMA. No se pide nada
hasta que lo lees, la página 1 indica al SDK cuántas páginas hay y nunca se pide una página más allá del final.
CIMA sirve 200 resultados por página.

```python
from itertools import islice

from aempsconn import AempsConn

client = AempsConn()
result = client.medicamentos.get(nombre="metformina")
print(result.total)  # solo pide la página 1
first = result.first_page()  # la misma página 1, ya descargada
print(first.number, first.size, first.total, len(first.items))
for med in result:  # continúa con las páginas 2, 3, ... según hagan falta
    print(med.nombre)

for page in client.medicamentos.get(nombre="metformina").pages():  # página a página
    print(page.number, len(page.items))

first_ten = list(islice(client.medicamentos.get(nombre="metformina"), 10))  # una petición
page_two = list(client.medicamentos.get(nombre="metformina", pagina=2))  # exactamente la página 2
client.close()

# Precarga: hasta 4 páginas en curso por resultado; el orden no cambia.
with AempsConn(max_workers=4) as prefetching:
    names = [med.nombre for med in prefetching.medicamentos.get(nombre="metformina")]
    result = prefetching.medicamentos.get(nombre="metformina")
    print(result)  # PagedResult(operation='GET medicamentos', pages='all', state='new'); no envía nada
    first_name = next(result).nombre  # página 1; las siguientes empiezan a descargarse
    result.close()  # abandona el resultado antes de tiempo: se cancelan las peticiones pendientes
```

Un resultado se lee elemento a elemento o página a página, no de las dos formas, y no está pensado para
compartirse entre hilos. Su repr muestra la operación, las páginas pedidas, el estado y, una vez cargada la
página 1, el total, sin enviar ninguna petición. `close()` abandona un resultado antes de tiempo, por ejemplo tras
los primeros elementos con `max_workers > 1`: se cancelan las peticiones de páginas precargadas y la iteración
termina.

Si falla una página posterior a la primera, o cualquier página es incoherente, la iteración lanza
`PaginationError`: nunca recibes una lista parcial sin un error. Un fallo en la página 1, de la petición o de sus
resultados, lanza en cambio el error original, por ejemplo `HTTPStatusError` o `ResponseValidationError`. Un
resultado que ha fallado sigue lanzando el mismo error desde `next()` y `pages()`; para reintentar, vuelve a
llamar a `get(...)`, que empieza de nuevo por la página 1.

### Gestión de errores

Los parámetros no válidos se rechazan antes de enviar ninguna petición. Todos los errores que lanza el SDK derivan
de `AempsConnError`.

```python
from aempsconn import (
    AempsConn,
    AempsConnError,
    CimaTimeoutError,
    HTTPStatusError,
    PaginationError,
    QueryValidationError,
)

client = AempsConn()
try:
    client.registro_cambios.get(fecha="2026-11-20")
except QueryValidationError as err:
    print(err.parameter, "->", err.accepted)  # fecha -> a date, a datetime or a dd/mm/yyyy string

try:
    medicines = list(client.medicamentos.get(nombre="metformina"))
except PaginationError as err:  # falló una página posterior: no hay lista parcial
    print("page", err.page, "failed:", err.__cause__)
except HTTPStatusError as err:  # CIMA respondió con un estado de error tras los reintentos
    print(err.status_code, err.endpoint, err.body_excerpt)
except CimaTimeoutError as err:
    print("timed out:", err)
except AempsConnError as err:  # cualquier otro error del SDK
    print("CIMA request failed:", err)
client.close()
```

Una consulta que no encuentra nada no es un error: `medicamento.get`, `presentacion.get` y `materiales.get`
devuelven `None`, `notas.get` devuelve una lista vacía y las operaciones de lista no producen elementos.

### Objetos filtro (estilo 1.1.1)

Los objetos filtro encadenables de 1.1.1 siguen funcionando y envían las mismas peticiones que los argumentos con
nombre. No se pueden combinar con argumentos con nombre en la misma llamada.

```python
from aempsconn import AempsConn
from aempsconn.query import MedicamentosFilter, VmppFilter

client = AempsConn()
query = MedicamentosFilter().nombre.startswith("metfor").comercializado.equals(True)
for med in client.medicamentos.get(query):
    print(med.nombre)

tree = VmppFilter().pactivo1.equals("metformina").modo_arbol.equals(True)  # usa el filtro devuelto
for vmp in client.vmpp.get(tree):
    print(vmp.vmp)
client.close()
```

## Obtener todos los datos

Ni CIMA ni el SDK ofrecen una descarga masiva: una copia de los datos se construye con las operaciones normales.
Los ejemplos de esta sección descargan el catálogo completo, así que lee [coste en peticiones y uso
responsable](#coste-en-peticiones-y-uso-responsable) antes de ejecutarlos.

### La lista completa de medicamentos

`client.medicamentos.get()` sin parámetros recorre todos los medicamentos de CIMA, autorizados o no. En el momento
de escribir esto (noviembre de 2026) eran 25.560 medicamentos: 20.572 autorizados y 4.988 no autorizados, y 16.141
de ellos comercializados. A 200 por página son unas 128 peticiones. Los elementos de la lista traen los campos
principales (estado, laboratorio, indicadores, documentos, fotos); el detalle de cada medicamento añade los
principios activos, excipientes, códigos ATC y presentaciones.

```python
from aempsconn import AempsConn

with AempsConn() as client:
    medicines = client.medicamentos.get()
    print(medicines.total)  # comprueba primero el tamaño: solo se pide la página 1
    with open("medicamentos.jsonl", "w", encoding="utf-8") as out:
        for med in medicines:
            out.write(med.model_dump_json(by_alias=True) + "\n")
```

`model_dump_json(by_alias=True)` escribe los nombres de campo de CIMA, incluido cualquier campo que devuelva CIMA y
que los modelos no declaren. Usa `client.medicamentos.get(autorizados=True)` o `comerc=True` para descargar un
subconjunto.

### El detalle completo de cada medicamento

El detalle es una petición por medicamento (`client.medicamento.get(nregistro=...)`), es decir, unas 25.560
peticiones más. El cliente es seguro entre hilos, así que un pool pequeño de hilos puede compartirlo. Este ejemplo
usa 4 hilos, trabaja por lotes para que un error lo detenga pronto y continúa desde los números de registro ya
guardados.

```python
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aempsconn import AempsConn

output = Path("medicamentos_detalle.jsonl")
done: set[str] = set()
if output.exists():
    with output.open(encoding="utf-8") as lines:
        done = {json.loads(line)["nregistro"] for line in lines}

with AempsConn() as client:
    pending = [med.nregistro for med in client.medicamentos.get() if med.nregistro not in done]

    def fetch_detail(nregistro: str) -> str | None:
        med = client.medicamento.get(nregistro=nregistro)
        return None if med is None else med.model_dump_json(by_alias=True)

    with ThreadPoolExecutor(max_workers=4) as pool, output.open("a", encoding="utf-8") as out:
        for start in range(0, len(pending), 100):
            for line in pool.map(fetch_detail, pending[start : start + 100]):
                if line is not None:
                    out.write(line + "\n")
            out.flush()
```

Si la ejecución se detiene (un error, un portátil cerrado), vuelve a lanzarla: se salta los medicamentos que ya
están en el fichero.

### Guardar en SQLite

La biblioteca estándar basta para mantener una copia local consultable. Este ejemplo guarda cada medicamento de la
lista como una fila, con el JSON completo en una columna, y actualiza las filas que ya existen.

```python
import sqlite3

from aempsconn import AempsConn

db = sqlite3.connect("cima.sqlite3")
try:
    with db, AempsConn() as client:  # una transacción: se confirma al final y se deshace si hay un error
        db.execute(
            "CREATE TABLE IF NOT EXISTS medicamentos ("
            "nregistro TEXT PRIMARY KEY, nombre TEXT NOT NULL, comerc INTEGER, data TEXT NOT NULL)"
        )
        db.executemany(
            "INSERT INTO medicamentos (nregistro, nombre, comerc, data) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (nregistro) DO UPDATE SET "
            "nombre = excluded.nombre, comerc = excluded.comerc, data = excluded.data",
            (
                (med.nregistro, med.nombre, med.comerc, med.model_dump_json(by_alias=True))
                for med in client.medicamentos.get()
            ),
        )
    print(db.execute("SELECT COUNT(*) FROM medicamentos").fetchone()[0])
finally:
    db.close()
```

### Sincronización incremental

Tras la primera descarga, `client.registro_cambios.get(fecha=last_sync)` lista los medicamentos nuevos, dados de
baja o modificados desde una fecha. `tipoCambio` indica cuál (`TipoCambio.NUEVO`, `BAJA` o `MODIFICADO`) y
`cambio` lista las áreas modificadas (`CambioRegistro`: estado, comercialización, prospecto, ficha técnica,
problemas de suministro, notas de seguridad, materiales y otros). Vuelve a pedir el detalle de cada medicamento
modificado y guarda la fecha en que empezó la sincronización; repetir un día no causa problemas.

```python
from datetime import date
from pathlib import Path

from aempsconn import AempsConn

state = Path("last_sync.txt")
last_sync = date.fromisoformat(state.read_text()) if state.exists() else date(2026, 11, 1)
started = date.today()

with AempsConn() as client:
    changed: set[str] = set()
    for change in client.registro_cambios.get(fecha=last_sync):
        print(change.nregistro, change.tipoCambio, change.cambio)
        changed.add(change.nregistro)
    for nregistro in sorted(changed):
        med = client.medicamento.get(nregistro=nregistro)
        if med is None:
            print("no longer in CIMA:", nregistro)  # bórralo de tu copia
        else:
            print("store:", med.nregistro, med.nombre)  # insértalo o actualízalo en tu copia

state.write_text(started.isoformat())
```

### Coste en peticiones y uso responsable

| Tarea | Peticiones (noviembre de 2026) |
|---|---|
| Lista completa, `client.medicamentos.get()` | unas 128 (25.560 medicamentos, 200 por página) |
| Detalle completo, `client.medicamento.get(nregistro=...)` | unas 25.560 (una por medicamento) |
| Sincronización incremental | una por cada 200 cambios, más un detalle por medicamento modificado |
| Notas de seguridad, materiales, documentos segmentados, documentos HTML | una por medicamento y operación |
| Problemas de suministro | una por cada 200 problemas para la lista completa, o una por presentación |

Las notas de seguridad, los materiales informativos, los problemas de suministro y los documentos segmentados no
forman parte del detalle del medicamento: cada uno es una llamada aparte. Los indicadores de la lista dicen qué
medicamentos los tienen, así que puedes saltarte el resto:

```python
from aempsconn import AempsConn

with AempsConn() as client:
    medicines = list(client.medicamentos.get())
    with_notes = [med.nregistro for med in medicines if med.notas]
    with_materials = [med.nregistro for med in medicines if med.materialesInf]
    with_supply_problems = [med.nregistro for med in medicines if med.psum]
    print(len(with_notes), len(with_materials), len(with_supply_problems))
```

CIMA no publica límites de uso. Es un servicio público, así que úsalo con moderación:

- mantén baja la concurrencia (los ejemplos usan 4 hilos; el SDK precarga como mucho 4 páginas por resultado);
- haz las descargas completas fuera de las horas punta, y prefiere la sincronización incremental a descargarlo
  todo de nuevo;
- haz que los trabajos largos se puedan reanudar, como en el ejemplo del detalle, para que un fallo no repita el
  trabajo hecho;
- mantén los reintentos por defecto: esperan con variación aleatoria y respetan `Retry-After`.

## Referencia

### Recursos y parámetros

| Atributo del cliente | Operación de CIMA | Llamada | Devuelve |
|---|---|---|---|
| `medicamentos` | `GET medicamentos` | `get(nombre, laboratorio, practiv1, practiv2, idpractiv1, idpractiv2, cn, atc, nregistro, npactiv, triangulo, huerfano, biosimilar, sust, vmp, comerc, autorizados, receta, estupefaciente, psicotropo, estuopsico, pagina)` | `PagedResult[MedicamentosModel]` |
| `medicamento` | `GET medicamento` | `get(nregistro=...)` o `get(cn=...)`, exactamente uno | `MedicamentoModel \| None` |
| `buscar_en_ficha_tecnica` | `POST buscarEnFichaTecnica` | `get(criterios, pagina=None)` | `PagedResult[MedicamentosModel]` |
| `presentaciones` | `GET presentaciones` | `get(cn, nregistro, vmp, vmpp, idpractiv1, comerc, estupefaciente, psicotropo, estuopsico, pagina)` | `PagedResult[PresentacionesModel]` |
| `presentacion` | `GET presentacion/{cn}` | `get(cn=...)` | `PresentacionDetalleModel \| None` |
| `psuministro` | `GET psuministro`, `GET psuministro/{cn}` | `get(cn=None, pagina=None)` | `PagedResult[ProblemaSuministroModel]` |
| `vmpp` | `GET vmpp` | `get(practiv1, idpractiv1, dosis, forma, atc, nombre, modoArbol, pagina)` | `PagedResult[DescripcionClinicaModel]`; `PagedResult[VmpArbolModel]` con `modoArbol=True` |
| `notas` | `GET notas/{nregistro}` | `get(nregistro=...)` | `list[NotaModel]` |
| `materiales` | `GET materiales/{nregistro}` | `get(nregistro=...)` | `MaterialModel \| None` |
| `maestras` | `GET maestras` | `get(maestra, nombre, id, codigo, estupefaciente, psicotropo, estuopsico, enuso, pagina)` | `PagedResult[ItemModel]` |
| `registro_cambios` | `GET registroCambios` | `get(fecha, nregistro, pagina)` | `PagedResult[RegistroCambiosModel]` |
| `doc_segmentado` | `GET docSegmentado/secciones/{tipoDoc}`, `GET docSegmentado/contenido/{tipoDoc}` | `secciones(tipo_doc, nregistro=...)`, `contenido(tipo_doc, nregistro=..., seccion=None, formato=FormatoContenido.JSON)` | `list[SeccionModel]`; `str` con `HTML` o `TEXT` |
| `documentos` | `GET dochtml/ft/...`, `GET dochtml/p/...` | `ficha_tecnica(nregistro, seccion=None)`, `prospecto(nregistro, seccion=None)` | `str` (HTML) |

Cómo se validan y envían los argumentos:

- Todos los argumentos son opcionales salvo que se indique, solo con nombre y llamados como en CIMA. Los valores
  no válidos lanzan `QueryValidationError`, que indica el parámetro y los valores aceptados, antes de enviar nada.
  Esto importa porque CIMA ignora los valores que no entiende y devuelve entonces resultados sin filtrar.
- `maestra` (en `maestras`) y `fecha` (en `registro_cambios`) son obligatorios.
- Los indicadores (`triangulo`, `huerfano`, `biosimilar`, `comerc`, `autorizados`, `receta`) aceptan `True` o
  `False`, que se envían como `1` o `0`.
- `estupefaciente`, `psicotropo`, `estuopsico` y `modoArbol` solo están documentados con el valor `1`: `True`
  envía `1` y `False` no envía nada. `enuso` solo está documentado con `0`: `False` envía `enuso=0` y `True` no
  envía nada.
- El texto se envía tal cual. Los identificadores (`idpractiv1`, `idpractiv2`, `vmp`, `vmpp`, `id`) son números de
  18 dígitos como máximo, como `int` o `str`. `npactiv` y `pagina` son enteros mayores o iguales que 1, también de 18
  dígitos como máximo.
- `sust` acepta un miembro de `Sust` o su código (1 a 5); `maestra`, un miembro de `Maestra` o su código.
- `fecha` acepta un `date`, un `datetime` o una cadena `dd/mm/aaaa`, y se envía como `dd/mm/aaaa`. `nregistro` en
  `registro_cambios` acepta un valor o una lista, y cada valor se envía como su propio parámetro `nregistro`.
- En `maestras`, el argumento `id` se envía con la grafía documentada `Id`.
- Los valores que van en la ruta de la URL (`cn`, `nregistro`, `seccion`) no pueden contener espacios, `/`, `\`,
  `?` ni `#`.
- `pagina` devuelve exactamente esa página en lugar de todas.
- Criterios de la ficha técnica: `seccion` es `N[.N[.N]]` con un primer nivel de 1 a 10, `texto` no puede estar en
  blanco y `contiene` es `Contiene.SI` (o `True`) o `Contiene.NO` (o `False`). Se envían como cuerpo JSON, y la
  búsqueda se reintenta como una lectura.

### Enumeraciones

`aempsconn.enums` contiene los conjuntos cerrados de valores del documento oficial. Sus valores son los códigos de
CIMA.

| Enumeración | Miembros |
|---|---|
| `Sust` | `BIOLOGICOS` 1, `ESTRECHO_MARGEN_PA` 2, `ESPECIAL_CONTROL` 3, `RESPIRATORIO_INHALATORIO` 4, `ESTRECHO_MARGEN_TERAPEUTICO` 5 |
| `Maestra` | `PRINCIPIOS_ACTIVOS` 1, `FORMAS_FARMACEUTICAS` 3, `VIAS_ADMINISTRACION` 4, `LABORATORIOS` 6, `CODIGOS_ATC` 7, `PRINCIPIOS_ACTIVOS_SNOMED` 11, `FORMAS_FARMACEUTICAS_SIMPLIFICADAS_SNOMED` 13, `VIAS_ADMINISTRACION_SIMPLIFICADAS_SNOMED` 14, `MEDICAMENTOS` 15, `MEDICAMENTOS_COMERCIALIZADOS_SNOMED` 16 |
| `TipoDocSegmentado` | `FICHA_TECNICA` 1, `PROSPECTO` 2 |
| `FormatoContenido` | `JSON`, `HTML`, `TEXT` (se envía como la cabecera `Accept`) |
| `Contiene` | `SI` 1, `NO` 2 |
| `TipoDocumento` | `FICHA_TECNICA` 1, `PROSPECTO` 2, `INFORME_PUBLICO_EVALUACION` 3, `PLAN_GESTION_RIESGOS` 4 |
| `TipoNota` | `SEGURIDAD` 1 |
| `TipoCambio` | `NUEVO` 1, `BAJA` 2, `MODIFICADO` 3 |
| `CambioRegistro` | `ESTADO`, `COMERC`, `PROSP`, `FT`, `PSUM`, `NOTAS_SEGURIDAD`, `MATINF`, `OTROS` |
| `TipoFoto` | `MATERIALAS`, `FORMAFARMAC` |

En las respuestas, un código que no está en la enumeración se queda como `int` o `str`, así que un valor nuevo de
CIMA nunca rompe el análisis.

### Modelos

`aempsconn.models` contiene los modelos de respuesta de pydantic: `MedicamentosModel` (elementos de lista),
`MedicamentoModel` (detalle), `MedicamentoBase` (los campos comunes a ambos, su clase base común),
`PresentacionesModel`, `PresentacionDetalleModel`, `PresentacionModel`,
`ProblemaSuministroModel`, `DescripcionClinicaModel`, `VmpArbolModel`, `VmppArbolItemModel`, `NotaModel`,
`MaterialModel`, `DocumentoMaterialModel`, `VideoModel`, `DocumentoModel`, `FotoModel`, `ATCModel`,
`PActivoModel`, `ExcipienteModel`, `ItemModel`, `RegistroCambiosModel`, `SeccionModel` y `EstadoModel`, todos
basados en `CimaModel`.

- Los atributos conservan los nombres de CIMA (`viasAdministracion`, `materialesInf`, ...). Algunos se renombran
  porque el nombre de CIMA no es claro en Python: `ItemModel.item_id` (`id`), `PActivoModel.pactivo_id` y
  `ExcipienteModel.excipiente_id` (`id`), y `DocumentoModel.url_html` (`urlHtml`).
- Solo son obligatorios los campos de identidad (por ejemplo `nregistro` y `nombre` de un medicamento). Los demás
  campos son opcionales, porque en la práctica CIMA omite campos documentados.
- Las fechas son valores `datetime` con zona horaria Europe/Madrid, convertidos desde los milisegundos de época de
  CIMA (incluidas fechas anteriores a 1970). Un valor que no se puede convertir lanza `ResponseValidationError`
  (a partir de la página 2 de una lista, un `PaginationError` causado por él).
- Los campos que CIMA devuelve y los modelos no declaran se conservan y se leen con `model_extra`.
- Donde el documento oficial y la API real no coinciden, se aceptan las dos grafías: `NotaModel.referencia`
  (también `ref`), `RegistroCambiosModel.cambio` (también `cambios`, legible como la propiedad `cambios`) y
  `MaterialModel.video` y `videos`. Los campos que CIMA devuelve sin documentarlos están marcados como
  "observed" (observados) en los docstrings.

```python
from aempsconn import AempsConn

with AempsConn() as client:
    med = client.medicamento.get(nregistro="51347")
    if med is not None:
        print(med.estado.aut if med.estado else None)  # datetime con zona horaria, Europe/Madrid
        for document in med.docs or []:
            print(document.tipo, document.url, document.secc)
        print(med.model_extra)  # campos no declarados, si CIMA envió alguno
        print(med.model_dump(mode="json", by_alias=True)["nregistro"])
```

## Configuración

### Valores por defecto

| Ajuste | Por defecto | Argumento de `AempsConn` |
|---|---|---|
| URL base REST | `https://cima.aemps.es/cima/rest`, o la variable de entorno `AEMPSCONN_CIMA_BASE_URL` | `url` |
| URL de los documentos HTML | `https://cima.aemps.es/cima/dochtml`, derivada de la URL base | `documents_url` |
| Límite de conexión | 5 s | `timeout` |
| Límite de lectura (entre dos bytes recibidos) | 30 s | `timeout` |
| Tiempo total por intento (incluidas las cabeceras, la descarga del cuerpo y las redirecciones) | 60 s | `timeout` |
| Reintentos | 3 (4 intentos), solo para lecturas | `retries` |
| Espera entre intentos | aleatoria entre 0 y 0,5 s × 2ⁿ (variación completa), como mucho 10 s | `retries` |
| Fallos que se reintentan | errores de conexión, límites de tiempo y HTTP 429, 500, 502, 503, 504 | `retries` |
| `Retry-After` | se respeta (segundos o fecha HTTP); más de 10 s falla en el acto | `retries` |
| Peor caso por llamada | 4 × 60 s + 3 × 10 s = 270 s | |
| Límite de tamaño de respuesta | 16 MiB | `max_response_bytes` |
| Redirecciones | como mucho 3, al mismo host, nunca de https a http | |
| Precarga de páginas | 1 (secuencial), como mucho 4 | `max_workers` |
| Verificación TLS | activada | `verify` |
| Variables de entorno de proxy y CA | se respetan | `trust_env` |
| `User-Agent` | `aempsconn/<versión> (+https://github.com/fqlenos/aempsconn)` | |

El peor caso es por llamada de una sola petición (una consulta o una página); recorrer una lista suma uno de esos
límites por página. El límite total se aplica sobre la propia conexión desde que se abre su socket, así que un
servidor o un proxy que envía datos muy despacio no puede alargar un intento: la respuesta de un proxy a `CONNECT`,
las negociaciones TLS, las cabeceras y el cuerpo cuentan para él. Solo la resolución de nombres (DNS) queda en manos
del sistema operativo y de sus propios límites de tiempo. Esto vale para las conexiones directas y para los proxies
http y https, con TLS incluido. A través de un proxy SOCKS solo se aplican los límites de conexión y de lectura, así
que allí un servidor o un proxy lento sí puede alargar un intento.

```bash
export AEMPSCONN_CIMA_BASE_URL="https://cima.aemps.es/cima/rest"
```

La variable de entorno se lee al crear el cliente. Una URL base propia debe ser http o https, sin credenciales,
cadena de consulta ni fragmento. Si no termina en `/cima/rest`, pasa también `documents_url` si usas
`client.documentos`.

### Límites de tiempo y reintentos

```python
from aempsconn import AempsConn, RetryPolicy, Timeout

client = AempsConn(
    timeout=Timeout(connect=5, read=30, total=60),
    retries=RetryPolicy(max_retries=3, backoff_factor=0.5, max_backoff=10, statuses=frozenset({429, 503})),
    headers={"X-Client": "my-application"},
    max_response_bytes=32 * 1024 * 1024,
)
print(client)  # los ajustes, sin secretos
client.close()

strict = AempsConn(timeout=10, retries=0)  # 10 s de lectura, 5 s de conexión, 20 s en total; sin reintentos
strict.close()
```

- `timeout` acepta un `Timeout`, un número de segundos `t` (conexión `min(t, 5)`, lectura `t`, total `2t`) o una
  tupla `(conexión, lectura)`.
- `retries` acepta un número de reintentos (0 los desactiva) o una `RetryPolicy`. Solo se reintentan las lecturas:
  todos los `GET` y la búsqueda en la ficha técnica, que CIMA sirve con `POST` pero que solo lee datos.
- `headers` añade cabeceras a las peticiones; `Accept`, `Content-Type` y `Host` las fija el SDK y no se pueden
  cambiar.
- Los argumentos de 1.1.1 `url`, `retry`, `status_force_list` y `proxies` siguen funcionando (consulta
  [MIGRATION.md](https://github.com/fqlenos/aempsconn/blob/main/MIGRATION.md)). `retries` no se puede combinar con `retry=False` ni con `status_force_list`.
- Los ajustes no válidos o contradictorios lanzan `ConfigurationError` al crear el cliente.

### Proxies, TLS y el entorno

```python
from aempsconn import AempsConn

client = AempsConn(proxies={"https": "http://user:secret@proxy.example:3128"})
print(client)  # el proxy aparece como http://***@proxy.example:3128
client.close()

isolated = AempsConn(trust_env=False)  # ignora las variables de entorno de proxy y de certificados
isolated.close()
```

- `proxies` asocia un esquema a la URL de un proxy, como en requests. Las contraseñas de los proxies nunca aparecen
  en reprs, registros ni mensajes de error.
- `verify` es `True` por defecto. También acepta la ruta de un fichero de certificados de CA (por ejemplo, una CA
  corporativa). `False` desactiva la verificación de certificados: es inseguro y solo está pensado para pruebas.
- Con `trust_env=True` (por defecto), requests lee el entorno estándar: `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`,
  `NO_PROXY`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE` y credenciales de `~/.netrc`. Usa `trust_env=False` para que
  el cliente dependa solo de sus argumentos.
- Una URL de proxy que no se puede analizar, por ejemplo una del entorno con un puerto no válido, lanza
  `TransportError` al enviar una petición. El mensaje pide revisar la URL del proxy (el argumento `proxies` o las
  variables `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`; `trust_env=False` ignora el entorno).

### Concurrencia

Varios hilos pueden compartir un cliente: su configuración no puede cambiar tras crearlo, el pool de conexiones
es compartido y no se guardan cookies ni otro estado por petición. Un `PagedResult` pertenece a un solo hilo. La
precarga (`max_workers` de 2 a 4) pide en paralelo las páginas siguientes de un resultado y aun así las entrega en
orden. Los hilos concurrentes y la precarga se suman, así que mantén bajo el total (consulta el [uso
responsable](#coste-en-peticiones-y-uso-responsable)).

```python
from concurrent.futures import ThreadPoolExecutor

from aempsconn import AempsConn

with AempsConn() as client, ThreadPoolExecutor(max_workers=4) as pool:
    nregistros = ["51347", "68167", "83867", "83865"]
    for med in pool.map(lambda nregistro: client.medicamento.get(nregistro=nregistro), nregistros):
        print(med.nombre if med else None)
```

Tras `close()`, o tras el bloque `with`, cualquier llamada lanza `ClientClosedError`.

### Registro (logging)

El SDK registra con el logger `aempsconn` y no añade manejadores. `DEBUG` registra cada petición (método, endpoint,
parámetros de consulta, intento, estado y tiempo); `WARNING` registra cada reintento con su motivo y su espera. Las
cabeceras y las URL de los proxies nunca se registran.

```python
import logging

logging.getLogger("aempsconn").setLevel(logging.DEBUG)
```

## Excepciones

Todos los errores del SDK derivan de `AempsConnError` y se pueden importar desde `aempsconn`. El error original
queda encadenado (`__cause__`); cuando su texto puede contener la contraseña de un proxy, como con una URL de proxy
no válida, se encadena en su lugar una copia que indica su tipo y conserva su mensaje sin credenciales. Los mensajes indican la operación (por ejemplo `GET medicamentos`), nunca contienen
credenciales e incluyen como mucho 200 caracteres saneados del cuerpo de una respuesta.

```text
AempsConnError
├── ConfigurationError (ValueError)     ajustes del cliente no válidos o contradictorios
├── QueryValidationError (ValueError)   parámetros no válidos, antes de enviar; .parameter, .accepted
├── ClientClosedError                   se usó el cliente después de close()
├── TransportError                      fallo de red; .method, .endpoint
│   ├── CimaTimeoutError                se superó el límite de conexión, de lectura o total
│   └── CimaConnectionError             fallo de DNS, conexión, TLS o proxy
├── ResponseError                       respuesta inutilizable; .method, .endpoint, .status_code
│   ├── HTTPStatusError                 estado distinto de 2xx tras los reintentos; .body_excerpt
│   ├── UnexpectedContentTypeError      tipo de contenido inesperado; .expected, .received
│   ├── ResponseTooLargeError           cuerpo por encima del límite de tamaño; .limit
│   ├── ResponseDecodeError             JSON o texto mal formado
│   ├── ResponseValidationError         contenido que no encaja en el modelo
│   └── RedirectError                   redirección rechazada (otro host, puerto o esquema, de https a http,
│                                       credenciales, URL no válida, demasiadas)
└── PaginationError                     falló una página posterior o una página es incoherente; .method, .endpoint, .page
```

Cuando no se puede obtener la primera página de una lista, o sus resultados no encajan en el modelo, todavía no se
ha devuelto nada, así que se lanza el error original (por ejemplo `HTTPStatusError` o `ResponseValidationError`).
Un fallo en una página posterior lanza `PaginationError`, con el error original como causa. Su mensaje indica la
operación, la página y la causa, por ejemplo
`GET medicamentos: page 2 could not be retrieved: CIMA returned HTTP 503 after 4 attempts (page: 2)`, y una página
con un número de resultados incorrecto indica además `.expected` y `.received`. Un resultado que ha fallado sigue
lanzando el mismo error; vuelve a llamar a `get(...)` para reintentar.

El mensaje de `ResponseValidationError` indica dónde y por qué el contenido no encaja en el modelo (por ejemplo
`resultados.0.nregistro: missing`), nunca un valor de la respuesta. El error de pydantic encadenado como su causa
(`__cause__`) puede incluir fragmentos de la respuesta, así que una traza registrada también puede contenerlos.

## Cobertura de la API

Las 18 operaciones documentadas de la API REST de CIMA v1.23 están implementadas, con todos sus parámetros
documentados. Dos variantes adicionales no son implementables, por los motivos que se indican abajo, y la descarga
de los ficheros enlazados en las respuestas queda fuera del alcance.

| Operación | Llamada del SDK | Estado |
|---|---|---|
| `GET medicamentos` | `client.medicamentos.get(...)` | Implementada |
| `GET medicamento` | `client.medicamento.get(nregistro=... \| cn=...)` | Implementada |
| `POST buscarEnFichaTecnica` | `client.buscar_en_ficha_tecnica.get(criterios)` | Implementada |
| `GET presentaciones` | `client.presentaciones.get(...)` | Implementada |
| `GET presentacion/{cn}` | `client.presentacion.get(cn=...)` | Implementada |
| `GET psuministro` | `client.psuministro.get()` | Implementada |
| `GET psuministro/{cn}` | `client.psuministro.get(cn=...)` | Implementada |
| `psuministro` con otros filtros | — | No implementable: el documento no describe ningún parámetro para ello aparte de `pagina` |
| `GET vmpp` | `client.vmpp.get(...)`, vista en árbol con `modoArbol=True` | Implementada (estructura del árbol observada, no documentada) |
| `GET notas/{nregistro}` y `GET notas?nregistro=` | `client.notas.get(nregistro=...)`; el `NotaFilter` de 1.1.1 usa la forma con consulta | Implementada |
| `GET materiales/{nregistro}` y `GET materiales?nregistro=` | `client.materiales.get(nregistro=...)`; el `MaterialFilter` de 1.1.1 usa la forma con consulta | Implementada |
| `GET docSegmentado/secciones/{tipoDoc}` | `client.doc_segmentado.secciones(...)` | Implementada |
| `GET docSegmentado/contenido/{tipoDoc}` | `client.doc_segmentado.contenido(...)`, como JSON, HTML o texto | Implementada |
| `GET dochtml/ft/{nregistro}/FichaTecnica.html`, también por sección | `client.documentos.ficha_tecnica(nregistro, seccion=None)` | Implementada |
| `GET dochtml/p/{nregistro}/Prospecto.html`, también por sección | `client.documentos.prospecto(nregistro, seccion=None)` | Implementada |
| `GET maestras` | `client.maestras.get(maestra=...)` | Implementada |
| `GET registroCambios` | `client.registro_cambios.get(fecha=...)` | Implementada |
| `POST registroCambios` | — | No implementable: el documento no describe el cuerpo de la petición, y una petición de formulario devuelve una respuesta vacía (HTTP 204) |
| Descarga de los PDF e imágenes enlazados en las respuestas | — | No aplicable: no es una operación de la API; las URL se exponen como campos de los modelos |

El comportamiento que CIMA muestra pero no documenta se trata y se marca como tal: el sobre de la paginación
(`totalFilas`, `pagina`, `tamanioPagina`, `resultados`), el comodín `*` en los parámetros de texto, la estructura en
árbol de `vmpp` con `modoArbol` y campos como `labcomercializador`, `generico` o `tipoProblemaSuministro`.

## Datos de CIMA y normativa de etiquetado

CIMA devuelve datos del registro: números de registro, códigos nacionales (`cn`), nombres, laboratorios, estado y
fechas de autorización, condiciones de prescripción (`cpresc`), indicadores como `triangulo` (seguimiento
adicional), `conduc` (afecta a la conducción) o `huerfano`, principios activos, excipientes, códigos ATC,
presentaciones, problemas de suministro, notas de seguridad, materiales informativos, la ficha técnica y el
prospecto, y enlaces a documentos y a fotos del envase.

Mucho de lo que aparece en el envase de un medicamento lo define la normativa de etiquetado y CIMA no lo devuelve:
el texto en Braille, el cupón precinto, el dígito de control que se imprime con el código nacional, y los
pictogramas, símbolos y leyendas que exige la normativa. El SDK no calcula ni deduce ninguno de ellos. Los hechos en
los que se basan algunos están disponibles como datos (por ejemplo `conduc` o `cpresc`), pero cómo deben aparecer en
el envase es una cuestión normativa ajena a la API. La infografía de la AEMPS
["Infografía del envase del medicamento"](https://www.aemps.gob.es/industria/etiquetado/docs/Infografia-envase-medicamento.pdf) resume esos
elementos; la referencia de la API es el
[documento oficial de la API REST de CIMA](https://cima.aemps.es/cima/resources/docs/CIMA_REST_API.pdf).

## Seguridad

- Los certificados TLS se verifican por defecto y la URL base por defecto es HTTPS. `verify=False` es una opción
  explícita e insegura.
- Cada petición tiene límites de tiempo de conexión, de lectura y total, y los reintentos están acotados (consulta
  los [valores por defecto](#valores-por-defecto)).
- Las URL base se validan: solo http o https, sin credenciales, cadena de consulta ni fragmento. Las redirecciones
  solo se siguen al mismo host, nunca de https a http y como mucho 3 veces; se rechaza un `Location` que no sea una
  URL válida.
- Los cuerpos de respuesta están limitados a 16 MiB por defecto, el tipo de contenido debe coincidir con el formato
  pedido y un JSON mal formado lanza un error del SDK.
- Los valores que van en la ruta de la URL se validan y se codifican, y los valores de consulta se validan antes de
  enviarlos.
- Las contraseñas de los proxies y los valores de las cabeceras nunca aparecen en reprs, registros ni mensajes de
  error; los mensajes de error incluyen como mucho 200 caracteres saneados del cuerpo de una respuesta.
- Las cookies se rechazan: la API no las necesita, y guardarlas sería estado compartido entre hilos.
- Solo se usa el logger `aempsconn`, sin manejadores, y las cabeceras y las URL de los proxies nunca se registran.
- `trust_env=True` permite que las variables de entorno y `~/.netrc` configuren proxies, certificados de CA y
  credenciales; usa `trust_env=False` en entornos que no controlas.
- Comunica las posibles vulnerabilidades en privado al mantenedor en lugar de abrir una incidencia pública.

## Migrar desde 1.1.1

La versión 2.0.0 mantiene en funcionamiento las importaciones, los argumentos del constructor y los objetos filtro
de 1.1.1, con un `DeprecationWarning` para las rutas de importación antiguas (`aempsconn.aemps`, `aempsconn.filter`,
`aempsconn.objects`, `aempsconn.modules`). No se eliminarán antes de la 3.0. `aempsconn.utils` era interno y se ha
eliminado. Las fechas, los resultados "no encontrado", la paginación, la validación, los errores y algunos campos
de los modelos se comportan de otra forma; la [guía de migración](https://github.com/fqlenos/aempsconn/blob/main/MIGRATION.md) (en inglés) recoge cada cambio con
ejemplos de antes y después.

```python
from aempsconn import AempsConn  # antes: from aempsconn.aemps import AempsConn
from aempsconn.query import MedicamentosFilter  # antes: from aempsconn.filter import MedicamentosFilter

with AempsConn() as client:
    for med in client.medicamentos.get(filter=MedicamentosFilter().nombre.startswith(value="meto")):
        print(med.nombre)
```

## Desarrollo

El proyecto usa Poetry y un Makefile. `make check` es la validación completa y el único comando que ejecuta la CI;
`make build` la ejecuta antes de construir.

```bash
git clone https://github.com/fqlenos/aempsconn.git
cd aempsconn
make install
make check
make build
```

| Objetivo | Qué hace |
|---|---|
| `make install` | instala el paquete con los grupos de dependencias `dev` y `security` |
| `make format` | formatea el código y aplica las correcciones seguras del linter |
| `make config` | valida `pyproject.toml` y `poetry.lock` |
| `make lint` | comprobación de formato y reglas de Ruff |
| `make typecheck` | mypy en modo estricto sobre el paquete y las pruebas |
| `make security` | Bandit sobre el código, y pip-audit sobre las dependencias instaladas (necesita red) |
| `make test` | pruebas unitarias y de integración con cobertura (al menos el 90 %) |
| `make package-check` | construye en un directorio temporal y comprueba las distribuciones con twine y check-wheel-contents |
| `make check` | todo lo anterior, en ese orden |
| `make build` | `make check` y después las distribuciones en `dist/` |
| `make e2e` | pruebas de extremo a extremo de los flujos completos |
| `make live` | pruebas de humo contra la API real de CIMA (red) |

Instala los hooks de Git con `poetry run pre-commit install`.

### Niveles de pruebas

- `tests/unit`: pruebas unitarias puras, sin HTTP.
- `tests/integration`: la API pública contra HTTP simulado (`responses`) con datos recortados de respuestas reales
  de CIMA en `tests/fixtures/cima`. Comprueban las peticiones exactas enviadas y los resultados analizados, y
  ejecutan todos los ejemplos de los README y de la guía de migración.
- `tests/e2e` (marcador `e2e`): flujos públicos completos, pensados para ejecutarse contra el wheel instalado.
- `tests/live` (marcadores `live` y `enable_socket`): un número pequeño de peticiones reales a CIMA (como mucho 20).
  Son opcionales y nunca forman parte de `make check`.

El acceso a la red está bloqueado durante las pruebas (pytest-socket) salvo en `tests/live`, y los marcadores `e2e`
y `live` quedan deseleccionados por defecto.

Las versiones las construye el flujo de publicación al crear una etiqueta `v*.*.*`: un trabajo ejecuta
`make build`, y otro trabajo de publicación sube los artefactos con el secreto `PYPI`, que ningún otro trabajo puede
leer. Para los mantenedores se recomienda la publicación de confianza de PyPI (trusted publishing, OpenID Connect)
en lugar del token: una vez configurado en PyPI un publicador de confianza para este repositorio y este flujo, el
trabajo de publicación solo necesita `permissions: id-token: write` y el token se puede retirar.

## Contribuir

Las pull requests son bienvenidas. Para cambios grandes, abre antes una incidencia para comentarlos. Antes de
enviar una pull request:

- ejecuta `make check`;
- añade o actualiza pruebas: unitarias para la lógica, de integración con respuestas grabadas de CIMA para los
  endpoints;
- conserva los nombres de parámetros y campos de CIMA, y sigue el documento oficial;
- actualiza a la vez `README.md` y `README.es.md`, y `MIGRATION.md` para los cambios de comportamiento.

## Licencia

MIT. Consulta [LICENSE](https://github.com/fqlenos/aempsconn/blob/main/LICENSE).

## Aviso legal

Esta biblioteca no es oficial y no está vinculada a la AEMPS ni respaldada por ella. Los datos proceden del servicio
público CIMA; comprueba las fuentes oficiales antes de usarlos para decisiones clínicas o regulatorias. Los nombres
en español se mantienen a propósito, para que el SDK coincida con la API oficial y su documentación.
