"""Base class of the CIMA response models."""

from pydantic import BaseModel, ConfigDict

__all__ = ["CimaModel"]


class CimaModel(BaseModel):
    """Base class of every CIMA response model.

    Attributes keep the CIMA (Spanish) wire names. Fields that CIMA adds and the
    model does not declare are kept and readable through ``model_extra``. Fields
    with a Python alias can be populated by either name.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)
