"""Explicitly simplified equal-luminance drive-power model.

This module does not model total device electrical power or claim that adding a
filter reduces energy use.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from photon.core.exceptions import ModelInputError
from photon.validation.checks import (
    require_finite,
    validate_fraction,
    validate_positive,
)

EQUAL_LUMINANCE_ASSUMPTIONS: tuple[str, ...] = (
    "Emitted luminance is proportional to optical drive power and to optical "
    "transmittance at fixed operating conditions: L = k * P * T.",
    "All other conditions are held constant; wavelength, temperature, driver "
    "efficiency, dimming behavior, and adaptation are not modelled.",
    "The comparison asks which optical drive power would be needed to maintain "
    "the baseline luminance with a different transmittance.",
    "The result concerns optical drive power, not total device electrical power.",
)


def linear_luminance(
    luminance_scale: float,
    optical_drive_power: float,
    transmittance: float,
) -> float:
    """Evaluate ``L = k * P * T`` in consistent, caller-supplied units.

    ``k`` must be positive, power must be non-negative, and transmittance must
    be an optical fraction in [0, 1]. The returned value uses the same assumed
    luminance unit as the scale factor.
    """
    scale = validate_positive(luminance_scale, "luminance_scale")
    power = require_finite(optical_drive_power, "optical_drive_power")
    if power < 0.0:
        raise ModelInputError("optical_drive_power must be non-negative.")
    fraction = validate_fraction(transmittance, "transmittance")
    result = scale * power * fraction
    if not math.isfinite(result):
        raise ModelInputError("The luminance product is outside the finite floating-point range.")
    return result


@dataclass(frozen=True)
class EqualLuminancePowerResult:
    """Power ratio for equal luminance under the simplified linear model."""

    baseline_transmittance: float
    modified_transmittance: float
    power_ratio: float
    relative_change: float
    assumptions: tuple[str, ...] = EQUAL_LUMINANCE_ASSUMPTIONS

    def to_dict(self) -> dict[str, object]:
        return {
            "baseline_transmittance": self.baseline_transmittance,
            "modified_transmittance": self.modified_transmittance,
            "power_ratio": self.power_ratio,
            "relative_change": self.relative_change,
            "assumptions": list(self.assumptions),
        }


def equal_luminance_power_ratio(
    baseline_transmittance: float,
    modified_transmittance: float,
) -> EqualLuminancePowerResult:
    """Return ``P_modified / P_baseline = T_baseline / T_modified``.

    This model defines the comparison only for positive transmittance in both
    configurations. A zero baseline transmittance would describe a zero-luminance
    reference, and a zero modified transmittance would give a zero denominator.
    Those zero-emission/degenerate cases are excluded rather than assigned a
    possibly misleading limiting ratio.
    """
    baseline = validate_fraction(baseline_transmittance, "baseline_transmittance")
    modified = validate_fraction(modified_transmittance, "modified_transmittance")
    if baseline == 0.0 or modified == 0.0:
        raise ModelInputError(
            "The equal-luminance power ratio requires positive transmittance in "
            "both configurations. Zero transmittance describes a degenerate "
            "zero-emission comparison and is excluded by this model."
        )
    ratio = baseline / modified
    if not math.isfinite(ratio) or ratio <= 0.0:
        raise ModelInputError("The equal-luminance power ratio is not finite and positive.")
    relative_change = ratio - 1.0
    return EqualLuminancePowerResult(
        baseline_transmittance=baseline,
        modified_transmittance=modified,
        power_ratio=ratio,
        relative_change=relative_change,
    )
