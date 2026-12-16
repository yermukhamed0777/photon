"""Optical layer representation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4

from photon.core.exceptions import LayerValidationError
from photon.core.provenance import Provenance
from photon.core.units import Thickness
from photon.optics.spectral import SpectralTransmission
from photon.validation.checks import (
    require_non_empty_string,
    validate_conservation,
    validate_fraction,
    validate_string_sequence,
)


def _new_layer_id() -> str:
    return f"layer-{uuid4().hex}"


class LayerKind(str, Enum):
    """Provisional classification of an optical layer."""

    UNSPECIFIED = "unspecified"
    LED_COUPLING = "led_coupling"
    LIGHT_GUIDE = "light_guide"
    DIFFUSER = "diffuser"
    BRIGHTNESS_ENHANCEMENT = "brightness_enhancement"
    POLARIZER = "polarizer"
    LIQUID_CRYSTAL = "liquid_crystal"
    COLOR_FILTER = "color_filter"
    COVER_GLASS = "cover_glass"
    ANTI_REFLECTION = "anti_reflection"
    EXTERNAL_FILTER = "external_filter"
    SUBSTRATE = "substrate"
    OTHER = "other"


@dataclass(frozen=True)
class OpticalLayer:
    """One passive optical layer with validated scalar coefficients.

    ``transmittance`` is the scalar coefficient used by the Phase 0 stack
    calculation. ``spectral_transmittance`` is optional stored data; it is not
    automatically reduced to a scalar and is not used by the scalar product.
    When reflectance and absorptance are omitted they remain ``None``; they are
    never inferred.
    """

    name: str
    transmittance: float
    id: str = field(default_factory=_new_layer_id)
    kind: LayerKind = LayerKind.UNSPECIFIED
    reflectance: float | None = None
    absorptance: float | None = None
    thickness: Thickness | None = None
    spectral_transmittance: SpectralTransmission | None = None
    material_ref: str | None = None
    provenance: Provenance = field(default_factory=Provenance)
    assumptions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        name = require_non_empty_string(self.name, "name")
        layer_id = require_non_empty_string(self.id, "id")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "id", layer_id)
        object.__setattr__(
            self,
            "transmittance",
            validate_fraction(self.transmittance, "transmittance"),
        )

        if not isinstance(self.kind, LayerKind):
            try:
                kind = LayerKind(self.kind)
            except (TypeError, ValueError) as exc:
                allowed = ", ".join(item.value for item in LayerKind)
                raise LayerValidationError(
                    f"kind must be one of: {allowed}; got {self.kind!r}."
                ) from exc
            object.__setattr__(self, "kind", kind)

        if self.reflectance is not None:
            object.__setattr__(
                self,
                "reflectance",
                validate_fraction(self.reflectance, "reflectance"),
            )
        if self.absorptance is not None:
            object.__setattr__(
                self,
                "absorptance",
                validate_fraction(self.absorptance, "absorptance"),
            )
        validate_conservation(self.transmittance, self.reflectance, self.absorptance)

        if self.thickness is not None and not isinstance(self.thickness, Thickness):
            raise LayerValidationError("thickness must be a Thickness instance or None.")
        if self.spectral_transmittance is not None and not isinstance(
            self.spectral_transmittance, SpectralTransmission
        ):
            raise LayerValidationError(
                "spectral_transmittance must be a SpectralTransmission instance or None."
            )
        if self.material_ref is not None:
            object.__setattr__(
                self,
                "material_ref",
                require_non_empty_string(self.material_ref, "material_ref"),
            )
        if not isinstance(self.provenance, Provenance):
            raise LayerValidationError("provenance must be a Provenance instance.")
        object.__setattr__(
            self,
            "assumptions",
            validate_string_sequence(self.assumptions, "assumptions"),
        )

    @property
    def thickness_nm(self) -> float | None:
        """Return thickness in nanometres, or ``None`` when it was not supplied."""
        if self.thickness is None:
            return None
        return self.thickness.to_nm()
