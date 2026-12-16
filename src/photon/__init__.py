"""Photon: a computational optics and display engineering simulation library."""

from photon._version import __version__
from photon.core.layer import LayerKind, OpticalLayer
from photon.core.provenance import Provenance, ValueBasis
from photon.core.stack import (
    LayerTransmissionStage,
    OpticalStack,
    StackComparison,
    TransmissionResult,
)
from photon.core.units import Thickness
from photon.displays.presets import (
    lcd_reference_stack,
    lcd_reference_stack_with_external_filter,
)
from photon.energy.luminance import (
    EqualLuminancePowerResult,
    equal_luminance_power_ratio,
    linear_luminance,
)
from photon.materials.refractive_index import RefractiveIndexTable, RefractiveIndexValue
from photon.materials.registry import MaterialRegistry
from photon.materials.schema import MaterialProperty, MaterialRecord
from photon.optics.spectral import OutOfRangeBehavior, SpectralTransmission

__all__ = [
    "EqualLuminancePowerResult",
    "LayerKind",
    "LayerTransmissionStage",
    "MaterialProperty",
    "MaterialRecord",
    "MaterialRegistry",
    "OpticalLayer",
    "OpticalStack",
    "OutOfRangeBehavior",
    "Provenance",
    "RefractiveIndexTable",
    "RefractiveIndexValue",
    "SpectralTransmission",
    "StackComparison",
    "Thickness",
    "TransmissionResult",
    "ValueBasis",
    "__version__",
    "equal_luminance_power_ratio",
    "lcd_reference_stack",
    "lcd_reference_stack_with_external_filter",
    "linear_luminance",
]
