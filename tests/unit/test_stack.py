"""Tests for ordered optical stacks and comparisons."""

from __future__ import annotations

import pytest

from photon import OpticalLayer, OpticalStack
from photon.core.exceptions import OpticalValidationError, StackValidationError
from photon.optics.scalar import SCALAR_MODEL_ASSUMPTIONS


def make_layer(layer_id: str, transmittance: float = 0.5) -> OpticalLayer:
    return OpticalLayer(
        id=layer_id,
        name=f"Layer {layer_id}",
        transmittance=transmittance,
    )


def test_empty_stack_is_transparent_identity() -> None:
    stack = OpticalStack()
    result = stack.calculate_transmission()
    assert len(stack) == 0
    assert stack.layers == ()
    assert result.total_transmittance == 1.0
    assert result.stages == ()
    assert result.layer_count == 0
    assert result.model == "single_pass_scalar"
    assert result.assumptions == SCALAR_MODEL_ASSUMPTIONS


def test_stack_calculates_total_and_cumulative_transmission_in_order() -> None:
    stack = OpticalStack([make_layer("a", 0.8), make_layer("b", 0.5), make_layer("c", 0.25)])
    result = stack.calculate_transmission()
    assert result.total_transmittance == pytest.approx(0.1)
    assert [stage.layer_id for stage in result.stages] == ["a", "b", "c"]
    assert [stage.cumulative_transmittance for stage in result.stages] == pytest.approx(
        [0.8, 0.4, 0.1]
    )
    assert result.layer_count == 3


def test_stack_metadata_and_iteration() -> None:
    layer = make_layer("a")
    stack = OpticalStack(
        [layer],
        name="Named stack",
        description="A description.",
        assumptions=("For demonstration.",),
    )
    assert stack.name == "Named stack"
    assert stack.description == "A description."
    assert stack.assumptions == ("For demonstration.",)
    assert list(stack) == [layer]
    assert stack.get_layer("a") is layer


def test_layers_property_is_a_snapshot() -> None:
    stack = OpticalStack([make_layer("a")])
    snapshot = stack.layers
    stack.add_layer(make_layer("b"))
    assert len(snapshot) == 1
    assert len(stack) == 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("description", "   "),
        ("layers", ["not-a-layer"]),
        ("assumptions", ["ok", ""]),
    ],
)
def test_stack_rejects_invalid_construction(field: str, value: object) -> None:
    kwargs = {field: value}
    with pytest.raises(OpticalValidationError):
        OpticalStack(**kwargs)  # type: ignore[arg-type]


def test_stack_rejects_duplicate_ids_on_construction_and_addition() -> None:
    with pytest.raises(StackValidationError, match="already present"):
        OpticalStack([make_layer("dup"), make_layer("dup")])
    stack = OpticalStack([make_layer("dup")])
    with pytest.raises(StackValidationError, match="already present"):
        stack.add_layer(make_layer("dup"))


def test_stack_rejects_non_layer_addition_and_replacement() -> None:
    stack = OpticalStack()
    with pytest.raises(StackValidationError):
        stack.add_layer("not-a-layer")  # type: ignore[arg-type]
    with pytest.raises(StackValidationError):
        stack.replace_layer("missing", "not-a-layer")  # type: ignore[arg-type]


def test_remove_layer_preserves_remaining_order() -> None:
    stack = OpticalStack([make_layer("a"), make_layer("b"), make_layer("c")])
    removed = stack.remove_layer("b")
    assert removed.id == "b"
    assert [layer.id for layer in stack] == ["a", "c"]
    assert len(stack) == 2


@pytest.mark.parametrize("layer_id", ["missing", "", 7, None])
def test_remove_and_get_reject_missing_or_invalid_ids(layer_id: object) -> None:
    stack = OpticalStack([make_layer("a")])
    with pytest.raises(StackValidationError):
        stack.remove_layer(layer_id)  # type: ignore[arg-type]
    with pytest.raises(StackValidationError):
        stack.get_layer(layer_id)  # type: ignore[arg-type]


def test_replace_layer_preserves_position() -> None:
    stack = OpticalStack([make_layer("a"), make_layer("b", 0.4), make_layer("c")])
    replacement = make_layer("b", 0.8)
    stack.replace_layer("b", replacement)
    assert [layer.id for layer in stack] == ["a", "b", "c"]
    assert stack.get_layer("b").transmittance == 0.8


def test_replace_layer_can_change_identifier_when_unique() -> None:
    stack = OpticalStack([make_layer("a"), make_layer("b")])
    stack.replace_layer("b", make_layer("new-b"))
    assert [layer.id for layer in stack] == ["a", "new-b"]
    assert "b" not in [layer.id for layer in stack]


def test_replace_layer_rejects_collision_with_another_identifier() -> None:
    stack = OpticalStack([make_layer("a"), make_layer("b")])
    with pytest.raises(StackValidationError, match="already present"):
        stack.replace_layer("b", make_layer("a"))


def test_replace_layer_rejects_missing_target() -> None:
    stack = OpticalStack([make_layer("a")])
    with pytest.raises(StackValidationError, match="not found"):
        stack.replace_layer("missing", make_layer("b"))


def test_compare_reports_ratio_difference_and_layer_set_changes() -> None:
    baseline = OpticalStack([make_layer("a", 0.8), make_layer("b", 0.5), make_layer("c", 0.25)])
    modified = OpticalStack([make_layer("a", 0.4), make_layer("c", 0.25), make_layer("d", 0.5)])
    comparison = baseline.compare(modified)
    assert comparison.baseline_total_transmittance == pytest.approx(0.1)
    assert comparison.modified_total_transmittance == pytest.approx(0.05)
    assert comparison.absolute_difference == pytest.approx(-0.05)
    assert comparison.relative_change == pytest.approx(-0.5)
    assert comparison.transmission_ratio == pytest.approx(0.5)
    assert comparison.added_layer_ids == ("d",)
    assert comparison.removed_layer_ids == ("b",)
    assert comparison.changed_layer_ids == ("a",)
    assert comparison.model == "single_pass_scalar"


def test_compare_with_zero_baseline_leaves_relative_metrics_undefined() -> None:
    baseline = OpticalStack([make_layer("zero", 0.0)])
    modified = OpticalStack([make_layer("zero", 0.0), make_layer("extra", 0.5)])
    comparison = baseline.compare(modified)
    assert comparison.baseline_total_transmittance == 0.0
    assert comparison.modified_total_transmittance == 0.0
    assert comparison.relative_change is None
    assert comparison.transmission_ratio is None
    assert comparison.added_layer_ids == ("extra",)


def test_compare_with_itself_is_identity_with_no_changes() -> None:
    stack = OpticalStack([make_layer("a", 0.5), make_layer("b", 0.6)])
    comparison = stack.compare(stack)
    assert comparison.relative_change == pytest.approx(0.0)
    assert comparison.transmission_ratio == pytest.approx(1.0)
    assert comparison.added_layer_ids == ()
    assert comparison.removed_layer_ids == ()
    assert comparison.changed_layer_ids == ()


def test_compare_rejects_non_stack() -> None:
    with pytest.raises(StackValidationError):
        OpticalStack().compare("not-a-stack")  # type: ignore[arg-type]


def test_transmission_result_serializes_stages_and_assumptions() -> None:
    result = OpticalStack([make_layer("a", 0.5)]).calculate_transmission()
    payload = result.to_dict()
    assert payload["model"] == "single_pass_scalar"
    assert payload["layer_count"] == 1
    assert payload["stages"] == [
        {
            "layer_id": "a",
            "layer_name": "Layer a",
            "layer_transmittance": 0.5,
            "cumulative_transmittance": 0.5,
        }
    ]
    assert payload["assumptions"] == list(SCALAR_MODEL_ASSUMPTIONS)


def test_comparison_serializes_explicit_nulls_for_undefined_metrics() -> None:
    baseline = OpticalStack([make_layer("zero", 0.0)])
    payload = baseline.compare(OpticalStack([make_layer("zero", 0.0)])).to_dict()
    assert payload["relative_change"] is None
    assert payload["transmission_ratio"] is None
