"""Material property records and the in-memory registry."""

from photon.materials.optical_material import (
    WAVELENGTH_UNITS,
    OpticalMaterial,
    wavelength_from_nm,
    wavelength_to_nm,
)
from photon.materials.refractive_index import RefractiveIndexTable, RefractiveIndexValue
from photon.materials.registry import MaterialRegistry
from photon.materials.schema import MaterialProperty, MaterialRecord

__all__ = [
    "WAVELENGTH_UNITS",
    "OpticalMaterial",
    "MaterialProperty",
    "MaterialRecord",
    "MaterialRegistry",
    "RefractiveIndexTable",
    "RefractiveIndexValue",
    "wavelength_from_nm",
    "wavelength_to_nm",
]
