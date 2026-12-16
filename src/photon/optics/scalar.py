"""Single-pass scalar transmission model."""

from __future__ import annotations

from collections.abc import Iterable

from photon.validation.checks import validate_fraction

SCALAR_MODEL_ID = "single_pass_scalar"

SCALAR_MODEL_ASSUMPTIONS: tuple[str, ...] = (
    "Transmission through the stack is the product of scalar layer transmittances "
    "in the stated order.",
    "Each layer is passive and non-emitting; no optical gain, light recycling, or "
    "spatial redistribution is modelled.",
    "Coherent interference, multiple reflections, polarization transformations, "
    "and spatial scattering are not modelled.",
    "Scalar coefficients are treated as wavelength- and angle-independent inputs "
    "for this calculation.",
    "Optional spectral data stored on a layer is not used by the scalar product.",
)


def cumulative_transmissions(
    transmittances: Iterable[float],
) -> tuple[float, ...]:
    """Return the running product after each successive layer.

    No intermediate product is rounded. An empty input has no stages and returns
    an empty tuple; its total transmission is the identity value, one.
    """
    running = 1.0
    result: list[float] = []
    for index, value in enumerate(transmittances):
        fraction = validate_fraction(value, f"transmittances[{index}]")
        running *= fraction
        result.append(running)
    return tuple(result)


def scalar_transmission(transmittances: Iterable[float]) -> float:
    """Return the product of scalar transmittances, or one for an empty stack."""
    stages = cumulative_transmissions(transmittances)
    return stages[-1] if stages else 1.0
