"""Local scalar-stack timing benchmark; not a scientific validation."""

from __future__ import annotations

import json
import statistics
import time

from photon import OpticalLayer, OpticalStack

LAYER_COUNT = 1000
REPEAT = 200


def main() -> None:
    layers = [
        OpticalLayer(id=f"layer-{index:04d}", name=f"Layer {index}", transmittance=0.999)
        for index in range(LAYER_COUNT)
    ]
    stack = OpticalStack(layers, name="Timing fixture")
    timings_ms = []
    for _ in range(REPEAT):
        started = time.perf_counter()
        result = stack.calculate_transmission()
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        timings_ms.append(elapsed_ms)
    print(
        json.dumps(
            {
                "layer_count": LAYER_COUNT,
                "repeat": REPEAT,
                "median_ms": statistics.median(timings_ms),
                "minimum_ms": min(timings_ms),
                "maximum_ms": max(timings_ms),
                "last_total_transmittance": result.total_transmittance,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
