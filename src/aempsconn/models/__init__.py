"""Response models of the CIMA REST API.

Attributes keep the CIMA (Spanish) wire names. Unknown fields are kept and
readable through ``model_extra``.
"""

from aempsconn.models.atc import ATCModel
from aempsconn.models.base import CimaModel
from aempsconn.models.descripcion_clinica import DescripcionClinicaModel
from aempsconn.models.documento import DocumentoModel
from aempsconn.models.documento_material import DocumentoMaterialModel
from aempsconn.models.estado import EstadoModel
from aempsconn.models.excipiente import ExcipienteModel
from aempsconn.models.foto import FotoModel
from aempsconn.models.item import ItemModel
from aempsconn.models.material import MaterialModel
from aempsconn.models.medicamento import MedicamentoBase, MedicamentoModel, MedicamentosModel
from aempsconn.models.nota import NotaModel
from aempsconn.models.presentacion import (
    PresentacionDetalleModel,
    PresentacionesModel,
    PresentacionModel,
)
from aempsconn.models.principio_activo import PActivoModel
from aempsconn.models.problema_suministro import ProblemaSuministroModel
from aempsconn.models.registro_cambios import RegistroCambiosModel
from aempsconn.models.seccion import SeccionModel
from aempsconn.models.videos import VideoModel
from aempsconn.models.vmp_arbol import VmpArbolModel, VmppArbolItemModel

__all__ = [
    "ATCModel",
    "CimaModel",
    "DescripcionClinicaModel",
    "DocumentoMaterialModel",
    "DocumentoModel",
    "EstadoModel",
    "ExcipienteModel",
    "FotoModel",
    "ItemModel",
    "MaterialModel",
    "MedicamentoBase",
    "MedicamentoModel",
    "MedicamentosModel",
    "NotaModel",
    "PActivoModel",
    "PresentacionDetalleModel",
    "PresentacionModel",
    "PresentacionesModel",
    "ProblemaSuministroModel",
    "RegistroCambiosModel",
    "SeccionModel",
    "VideoModel",
    "VmpArbolModel",
    "VmppArbolItemModel",
]
