"""Scalar and spectral optics."""

from photon.optics.absorbing import thinfilm_absorbing
from photon.optics.indexed_sweep import (
    IndexedThinFilmLayer,
    IndexedThinFilmSweepResult,
    IndexedThinFilmSweepRow,
    ResolvedFilmIndex,
    ResolvedWavelengthIndex,
    sweep_indexed_thinfilm,
)
from photon.optics.oblique import thinfilm_oblique
from photon.optics.scalar import (
    SCALAR_MODEL_ASSUMPTIONS,
    SCALAR_MODEL_ID,
    cumulative_transmissions,
    scalar_transmission,
)
from photon.optics.spectral import OutOfRangeBehavior, SpectralTransmission
from photon.optics.sweep import (
    MAX_LAYERS,
    MAX_ROWS,
    ThinFilmSweepResult,
    ThinFilmSweepRow,
    sweep_thinfilm,
)
from photon.optics.thinfilm import MAX_OPTICAL_PHASE_RAD, thinfilm_interference

__all__ = [
    "OutOfRangeBehavior",
    "IndexedThinFilmLayer",
    "IndexedThinFilmSweepResult",
    "IndexedThinFilmSweepRow",
    "MAX_LAYERS",
    "MAX_OPTICAL_PHASE_RAD",
    "MAX_ROWS",
    "SCALAR_MODEL_ASSUMPTIONS",
    "SCALAR_MODEL_ID",
    "SpectralTransmission",
    "ResolvedFilmIndex",
    "ResolvedWavelengthIndex",
    "ThinFilmSweepResult",
    "ThinFilmSweepRow",
    "cumulative_transmissions",
    "scalar_transmission",
    "sweep_thinfilm",
    "sweep_indexed_thinfilm",
    "thinfilm_absorbing",
    "thinfilm_interference",
    "thinfilm_oblique",
]
