"""Resources of the CIMA REST API, one per operation group."""

from aempsconn.resources.buscar_ficha_tecnica import BuscarEnFichaTecnica
from aempsconn.resources.doc_segmentado import DocSegmentado
from aempsconn.resources.documentos import DocumentosHtml
from aempsconn.resources.maestras import Maestras
from aempsconn.resources.material import Material
from aempsconn.resources.medicamento import Medicamento
from aempsconn.resources.medicamentos import Medicamentos
from aempsconn.resources.notas import Notas
from aempsconn.resources.presentacion import Presentacion
from aempsconn.resources.presentaciones import Presentaciones
from aempsconn.resources.psuministro import ProblemasSuministro
from aempsconn.resources.registro_cambios import RegistroCambios
from aempsconn.resources.vmpp import Vmpp

__all__ = [
    "BuscarEnFichaTecnica",
    "DocSegmentado",
    "DocumentosHtml",
    "Maestras",
    "Material",
    "Medicamento",
    "Medicamentos",
    "Notas",
    "Presentacion",
    "Presentaciones",
    "ProblemasSuministro",
    "RegistroCambios",
    "Vmpp",
]
