"""Demonstrate validated spectral interpolation without extrapolation."""

from __future__ import annotations

from photon import SpectralTransmission
from photon.core.exceptions import SpectralRangeError


def main() -> None:
    # Synthetic, wavelength-selective filter curve for a software demonstration.
    # It is not measured data and no biological weighting or medical claim is
    # associated with these values.
    filter_spectrum = SpectralTransmission(
        wavelengths_nm=[400, 450, 500, 550, 650, 750],
        transmittance=[0.05, 0.10, 0.35, 0.85, 0.92, 0.90],
    )
    print("Synthetic filter samples (nm, T):")
    for wavelength, transmittance in zip(
        filter_spectrum.wavelengths_nm,
        filter_spectrum.transmittance,
        strict=True,
    ):
        print(f"  {wavelength:.0f} nm: {transmittance:.2f}")

    print("Interpolated synthetic values:")
    for wavelength in (425, 475, 600):
        print(f"  {wavelength} nm: {filter_spectrum.value_at(wavelength):.6f}")

    try:
        filter_spectrum.value_at(800)
    except SpectralRangeError as exc:
        print(f"Out-of-range request raised as designed: {exc}")

    nan_value = filter_spectrum.value_at(800, out_of_range="nan")
    print(f"Explicit missing-value policy at 800 nm: {nan_value}")
    print("No biological weighting, diagnosis, or medical benefit is claimed.")


if __name__ == "__main__":
    main()
