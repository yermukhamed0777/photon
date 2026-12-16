"""Illustrative display stack presets.

The coefficients in these presets are synthetic demonstration values. They are
not universal industry values and have not been experimentally validated.
"""

from __future__ import annotations

from photon.core.layer import LayerKind, OpticalLayer
from photon.core.provenance import Provenance, ValueBasis
from photon.core.stack import OpticalStack

LCD_REFERENCE_LAYER_SPECS: tuple[tuple[str, str, LayerKind, float], ...] = (
    ("lcd-led-coupling", "LED coupling", LayerKind.LED_COUPLING, 0.80),
    ("lcd-light-guide", "Light guide plate", LayerKind.LIGHT_GUIDE, 0.90),
    ("lcd-diffuser", "Diffuser", LayerKind.DIFFUSER, 0.95),
    (
        "lcd-brightness-enhancement",
        "Brightness enhancement film",
        LayerKind.BRIGHTNESS_ENHANCEMENT,
        0.90,
    ),
    ("lcd-rear-polarizer", "Rear polarizer", LayerKind.POLARIZER, 0.42),
    ("lcd-liquid-crystal", "Liquid crystal cell", LayerKind.LIQUID_CRYSTAL, 0.90),
    ("lcd-color-filter", "Color filter", LayerKind.COLOR_FILTER, 0.33),
    ("lcd-front-polarizer", "Front polarizer", LayerKind.POLARIZER, 0.95),
    (
        "lcd-cover-glass",
        "Cover glass and AR layer",
        LayerKind.COVER_GLASS,
        0.98,
    ),
)

_SYNTHETIC_NOTE = (
    "Illustrative scalar coefficient for a synthetic benchmark; not a measured industry value."
)


def lcd_reference_stack() -> OpticalStack:
    """Return the illustrative nine-layer LCD scalar benchmark stack."""
    layers = [
        OpticalLayer(
            id=layer_id,
            name=name,
            kind=kind,
            transmittance=transmittance,
            provenance=Provenance(
                basis=ValueBasis.SYNTHETIC,
                source_ids=("photon-preset-lcd-reference-v1",),
                conditions={"purpose": "illustrative scalar benchmark"},
                notes=_SYNTHETIC_NOTE,
            ),
            assumptions=("Synthetic scalar demonstration value.",),
        )
        for layer_id, name, kind, transmittance in LCD_REFERENCE_LAYER_SPECS
    ]
    return OpticalStack(
        layers,
        name="Illustrative LCD reference stack",
        description=("Single-pass scalar benchmark built from supplied illustrative coefficients."),
        assumptions=(
            "All coefficients are synthetic demonstration assumptions.",
            "The model omits coherent interference, multiple reflections, "
            "polarization transformations, light recycling, and spatial scattering.",
        ),
    )


def lcd_reference_stack_with_external_filter(
    transmittance: float = 0.80,
) -> OpticalStack:
    """Return the reference stack with one appended passive external filter.

    The scalar product is order-independent, but the filter is appended after
    the cover glass to represent a filter in front of the display.
    """
    stack = lcd_reference_stack()
    stack.add_layer(
        OpticalLayer(
            id="external-filter",
            name="External optical filter",
            kind=LayerKind.EXTERNAL_FILTER,
            transmittance=transmittance,
            provenance=Provenance(
                basis=ValueBasis.SYNTHETIC,
                source_ids=("photon-preset-external-filter-v1",),
                conditions={"purpose": "illustrative external-filter comparison"},
                notes=(
                    f"Illustrative specified transmittance {transmittance:g}; "
                    "not a measured filter and not a complete physical model of "
                    "an external filter."
                ),
            ),
            assumptions=("Synthetic passive attenuating filter assumption.",),
        )
    )
    stack.name = "Illustrative LCD stack with external filter"
    stack.description = "The reference stack with one additional passive scalar filter appended."
    return stack
