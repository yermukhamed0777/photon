"""Print the illustrative LCD baseline transmission."""

from __future__ import annotations

from photon import lcd_reference_stack


def main() -> None:
    result = lcd_reference_stack().calculate_transmission()
    print(f"Stack: {lcd_reference_stack().name}")
    print(f"Model: {result.model}")
    print(f"Layers: {result.layer_count}")
    print(f"Total scalar transmittance: {result.total_transmittance!r}")
    print(f"Approximately {result.total_transmittance * 100:.6f}%")
    print("The coefficients are illustrative synthetic assumptions.")


if __name__ == "__main__":
    main()
