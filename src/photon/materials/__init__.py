"""Material property records and the in-memory registry."""

from photon.materials.refractive_index import RefractiveIndexTable, RefractiveIndexValue
from photon.materials.registry import MaterialRegistry
from photon.materials.schema import MaterialProperty, MaterialRecord

__all__ = [
    "MaterialProperty",
    "MaterialRecord",
    "MaterialRegistry",
    "RefractiveIndexTable",
    "RefractiveIndexValue",
]
