"""Exception hierarchy for Photon.

Validation errors inherit from both ``PhotonError`` and ``ValueError`` so that
library users can catch a Photon-specific error or the conventional Python
validation base class without depending on either one exclusively.
"""

from __future__ import annotations


class PhotonError(Exception):
    """Base class for errors raised by Photon."""


class OpticalValidationError(PhotonError, ValueError):
    """An optical input is not physically or structurally valid."""


class LayerValidationError(OpticalValidationError):
    """A layer record is invalid."""


class StackValidationError(OpticalValidationError):
    """A stack operation or stack record is invalid."""


class SpectralValidationError(OpticalValidationError):
    """A spectral dataset is malformed or outside the permitted domain."""


class SpectralRangeError(PhotonError, ValueError):
    """A spectral request cannot be answered within the available data."""


class MaterialValidationError(OpticalValidationError):
    """A material property or registry record is invalid."""


class ModelInputError(PhotonError, ValueError):
    """A model input is outside the domain where the model is defined."""


class SerializationError(PhotonError, ValueError):
    """A JSON document cannot be serialized or parsed as a Photon object."""
