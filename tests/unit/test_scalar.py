"""Tests for the single-pass scalar transmission model."""

from __future__ import annotations

import math
import random

import numpy as np
import pytest

from photon.core.exceptions import OpticalValidationError
from photon.optics.scalar import (
    cumulative_transmissions,
    scalar_transmission,
)


def test_perfect_transmission() -> None:
    assert scalar_transmission([1.0, 1.0, 1.0]) == 1.0


def test_zero_transmission_propagates() -> None:
    assert scalar_transmission([0.8, 0.0, 0.9]) == 0.0
    assert cumulative_transmissions([0.8, 0.0, 0.9]) == (0.8, 0.0, 0.0)


def test_single_layer_transmission() -> None:
    assert scalar_transmission([0.42]) == 0.42


def test_multiple_layer_transmission() -> None:
    assert scalar_transmission([0.8, 0.9, 0.5]) == pytest.approx(0.36)


def test_empty_transmittance_sequence_is_identity() -> None:
    assert scalar_transmission([]) == 1.0
    assert cumulative_transmissions([]) == ()


def test_cumulative_product_after_each_layer() -> None:
    stages = cumulative_transmissions([0.8, 0.9, 0.5])
    assert stages == pytest.approx((0.8, 0.72, 0.36))


def test_scalar_transmission_accepts_an_iterator() -> None:
    assert scalar_transmission(iter([0.5, 0.5])) == pytest.approx(0.25)


@pytest.mark.parametrize("value", [0.5, 1, np.float64(0.25)])
def test_scalar_accepts_real_number_types(value: object) -> None:
    assert scalar_transmission([value]) == pytest.approx(float(value))  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [-0.1, 1.1, math.nan, math.inf, True, "0.5", None])
def test_scalar_rejects_invalid_coefficients(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        scalar_transmission([value])  # type: ignore[list-item]


def test_randomized_transmission_invariants() -> None:
    generator = random.Random(20261215)
    for _ in range(250):
        values = [generator.random() for _ in range(generator.randint(0, 15))]
        total = scalar_transmission(values)
        stages = cumulative_transmissions(values)
        assert 0.0 <= total <= 1.0
        assert all(0.0 <= stage <= 1.0 for stage in stages)
        assert total == pytest.approx(math.prod(values))
        assert total <= min(values, default=1.0)
        assert stages == tuple(cumulative_transmissions(values))


def test_scalar_product_is_order_invariant_for_commutative_scalar_inputs() -> None:
    values = [0.9, 0.4, 0.8, 0.25, 1.0]
    assert scalar_transmission(values) == pytest.approx(scalar_transmission(reversed(values)))
