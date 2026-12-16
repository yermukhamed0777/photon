"""Compare the illustrative LCD stack with and without a passive filter."""

from __future__ import annotations

from photon import (
    equal_luminance_power_ratio,
    lcd_reference_stack,
    lcd_reference_stack_with_external_filter,
)


def main() -> None:
    baseline_stack = lcd_reference_stack()
    filtered_stack = lcd_reference_stack_with_external_filter(0.80)

    baseline = baseline_stack.calculate_transmission()
    filtered = filtered_stack.calculate_transmission()
    comparison = baseline_stack.compare(filtered_stack)
    power = equal_luminance_power_ratio(
        baseline.total_transmittance,
        filtered.total_transmittance,
    )

    print(f"Baseline transmission: {baseline.total_transmittance!r}")
    print(f"Filtered transmission: {filtered.total_transmittance!r}")
    print(f"Absolute change: {comparison.absolute_difference!r}")
    print(f"Relative change in transmission: {comparison.relative_change!r}")
    print(f"Added layer ids: {comparison.added_layer_ids}")
    print()
    print("Simplified equal-luminance optical-drive-power model:")
    print(f"  P_modified / P_baseline = {power.power_ratio!r}")
    print(f"  Relative drive-power change = {power.relative_change!r}")
    print("  This is optical drive power, not total device electrical power.")
    print("  Other conditions must remain fixed; real displays may deviate.")


if __name__ == "__main__":
    main()
