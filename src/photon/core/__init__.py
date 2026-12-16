"""Core optical data models."""

from photon.core.exceptions import (
    LayerValidationError,
    ModelInputError,
    OpticalValidationError,
    PhotonError,
    SerializationError,
    SpectralRangeError,
    SpectralValidationError,
    StackValidationError,
)
from photon.core.layer import LayerKind, OpticalLayer
from photon.core.provenance import Provenance, ValueBasis
from photon.core.stack import (
    LayerTransmissionStage,
    OpticalStack,
    StackComparison,
    TransmissionResult,
)
from photon.core.units import Thickness

__all__ = [
    "LayerKind",
    "LayerTransmissionStage",
    "LayerValidationError",
    "ModelInputError",
    "OpticalLayer",
    "OpticalStack",
    "OpticalValidationError",
    "PhotonError",
    "Provenance",
    "SerializationError",
    "SpectralRangeError",
    "SpectralValidationError",
    "StackComparison",
    "StackValidationError",
    "Thickness",
    "TransmissionResult",
    "ValueBasis",
]
