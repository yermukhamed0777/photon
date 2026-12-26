"""Deterministic ranking of explicitly supplied one-film thickness offsets.

The helper consumes the computed rows of :func:`photon.sensitivity.thickness_sensitivity`
and never calls the solver again. Every requested wavelength/angle/channel row is
weighted equally, including repeated samples; this is a sampled grid with no
spectral weighting, no assumed illumination distribution, and no continuous
optimum. Results are model scores only: not manufacturing yield, measured
benefit, or electrical savings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal, cast

from photon.core.exceptions import OpticalValidationError
from photon.io.indexed_sweep import IndexedSweepInput
from photon.optics.indexed_sweep import (
    MAX_UNCERTAINTY_CASES,
    UNCERTAINTY_ASSUMPTIONS,
    UNCERTAINTY_PROPAGATION_METHOD,
    IndexedThinFilmSweepResult,
    IndexedThinFilmSweepRow,
    IndexedThinFilmUncertaintyResult,
    IndexedThinFilmUncertaintyRow,
    _preflight_resolved_indices,
    _preflight_uncertainty_indices,
    _validated_indexed_layers,
    sweep_indexed_thinfilm,
    sweep_indexed_thinfilm_uncertainty,
)
from photon.optics.sweep import (
    MAX_ROWS,
    _bounded_ordered_values,
    _validated_angles,
    _validated_wavelengths,
)
from photon.sensitivity import (
    MAX_SENSITIVITY_OFFSETS,
    SensitivityRow,
    thickness_sensitivity,
)
from photon.validation.checks import require_finite

RANKING_OBJECTIVES = ("mean-r", "max-r")
SCREENING_CRITERIA = ("mean-r", "peak-r")
TIE_ABSOLUTE_TOLERANCE = 1e-12
MAX_ROBUST_UNCERTAINTY_CASES = MAX_UNCERTAINTY_CASES * 4
SAMPLING_MODEL = (
    "sampled grid: every requested wavelength/angle/channel row has equal weight, "
    "including repeated samples; no spectral weighting or illumination distribution is assumed"
)
SCENARIO_MODEL = (
    "supplied candidate/deviation scenarios only; no error distribution, "
    "manufacturing yield, continuous optimum, measured performance, or electrical savings"
)

RankingObjective = Literal["mean-r", "max-r"]
ScreeningCriterion = Literal["mean-r", "peak-r"]

__all__ = [
    "RANKING_OBJECTIVES",
    "SAMPLING_MODEL",
    "SCREENING_CRITERIA",
    "TIE_ABSOLUTE_TOLERANCE",
    "NominalScore",
    "RankingObjective",
    "SCENARIO_MODEL",
    "ScenarioCandidateScore",
    "ScenarioRanking",
    "ScenarioScore",
    "ScreeningCriterion",
    "ThicknessCandidateScore",
    "ThicknessGridCandidateScore",
    "ThicknessGridCandidateScreening",
    "ThicknessGridRanking",
    "ThicknessGridSamplingCandidateComparison",
    "ThicknessGridSamplingComparison",
    "ThicknessGridScreening",
    "ThicknessRanking",
    "MAX_ROBUST_UNCERTAINTY_CASES",
    "RobustThicknessCandidateScreening",
    "RobustThicknessGridScreening",
    "robust_screen_thickness_grid",
    "rank_thickness_grid",
    "compare_grid_sampling",
    "rank_scenario_candidates",
    "rank_thickness_candidates",
    "screen_thickness_grid",
]


@dataclass(frozen=True)
class _WorstCaseSample:
    """First sample that attains a candidate's maximum reflectance."""

    sample_index: int
    wavelength_nm: float
    angle_deg: float
    polarization: str

    def to_dict(self) -> dict[str, object]:
        return {
            "sample_index": self.sample_index,
            "wavelength_nm": self.wavelength_nm,
            "angle_deg": self.angle_deg,
            "polarization": self.polarization,
        }


def _score_rows(rows: list[SensitivityRow]) -> tuple[float, float, _WorstCaseSample]:
    values: list[float] = []
    maximum = -math.inf
    worst: _WorstCaseSample | None = None
    for sample_index, row in enumerate(rows):
        value = row.perturbed_reflectance
        if not math.isfinite(value):
            raise OpticalValidationError("the ranking study produced a nonfinite score.")
        values.append(value)
        if value > maximum:
            maximum = value
            worst = _WorstCaseSample(
                sample_index=sample_index,
                wavelength_nm=row.wavelength_nm,
                angle_deg=row.angle_deg,
                polarization=row.polarization,
            )
    if worst is None:
        raise OpticalValidationError("the ranking study produced no comparison rows.")
    mean = math.fsum(values) / len(values)
    if not (math.isfinite(mean) and math.isfinite(maximum)):
        raise OpticalValidationError("the ranking study produced a nonfinite score.")
    return mean, maximum, worst


@dataclass(frozen=True)
class NominalScore:
    """Equal-weight nominal scores over the requested sampled grid."""

    sample_count: int
    mean_reflectance: float
    max_reflectance: float
    worst_case: _WorstCaseSample

    def to_dict(self) -> dict[str, object]:
        return {
            "sample_count": self.sample_count,
            "mean_reflectance": self.mean_reflectance,
            "max_reflectance": self.max_reflectance,
            "worst_case": self.worst_case.to_dict(),
        }


@dataclass(frozen=True)
class ThicknessGridCandidateScore:
    """One jointly modified two-film candidate and its reflectance scores."""

    ordinal: int
    axis_a_ordinal: int
    axis_b_ordinal: int
    offset_a_nm: float
    offset_b_nm: float
    thickness_a_nm: float
    thickness_b_nm: float
    sample_count: int
    mean_reflectance: float
    max_reflectance: float
    delta_mean_reflectance: float
    delta_max_reflectance: float
    worst_case: _WorstCaseSample

    def score(self, objective: RankingObjective) -> float:
        return self.mean_reflectance if objective == "mean-r" else self.max_reflectance

    def to_dict(self) -> dict[str, object]:
        return {
            "ordinal": self.ordinal,
            "axis_a_ordinal": self.axis_a_ordinal,
            "axis_b_ordinal": self.axis_b_ordinal,
            "offset_a_nm": self.offset_a_nm,
            "offset_b_nm": self.offset_b_nm,
            "thickness_a_nm": self.thickness_a_nm,
            "thickness_b_nm": self.thickness_b_nm,
            "sample_count": self.sample_count,
            "mean_reflectance": self.mean_reflectance,
            "max_reflectance": self.max_reflectance,
            "delta_mean_reflectance": self.delta_mean_reflectance,
            "delta_max_reflectance": self.delta_max_reflectance,
            "worst_case": self.worst_case.to_dict(),
        }


@dataclass(frozen=True)
class ThicknessGridRanking:
    """Ordered two-film grid scores and the selected tied-minimum candidate."""

    layer_a: int
    layer_b: int
    nominal_thickness_a_nm: float
    nominal_thickness_b_nm: float
    offset_a_nm: tuple[float, ...]
    offset_b_nm: tuple[float, ...]
    objective: RankingObjective
    tie_tolerance: float
    nominal: NominalScore
    candidates: tuple[ThicknessGridCandidateScore, ...]
    minimum_score: float
    tied_ordinals: tuple[int, ...]
    selected_ordinal: int

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)

    @property
    def selected(self) -> ThicknessGridCandidateScore:
        return self.candidates[self.selected_ordinal]

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_a": self.layer_a,
            "layer_b": self.layer_b,
            "nominal_thickness_a_nm": self.nominal_thickness_a_nm,
            "nominal_thickness_b_nm": self.nominal_thickness_b_nm,
            "offset_a_nm": list(self.offset_a_nm),
            "offset_b_nm": list(self.offset_b_nm),
            "objective": self.objective,
            "tie_tolerance": self.tie_tolerance,
            "sampling_model": SAMPLING_MODEL,
            "nominal": self.nominal.to_dict(),
            "candidate_count": self.candidate_count,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "minimum_score": self.minimum_score,
            "tied_ordinals": list(self.tied_ordinals),
            "selected_ordinal": self.selected_ordinal,
            "selected_offset_a_nm": self.selected.offset_a_nm,
            "selected_offset_b_nm": self.selected.offset_b_nm,
            "selected_thickness_a_nm": self.selected.thickness_a_nm,
            "selected_thickness_b_nm": self.selected.thickness_b_nm,
        }


@dataclass(frozen=True)
class ThicknessGridCandidateScreening:
    """One grid candidate with exact ceiling checks and signed headroom."""

    candidate: ThicknessGridCandidateScore
    mean_headroom: float
    peak_headroom: float
    failed_criteria: tuple[ScreeningCriterion, ...]
    qualifies: bool

    @property
    def ordinal(self) -> int:
        return self.candidate.ordinal

    @property
    def axis_a_ordinal(self) -> int:
        return self.candidate.axis_a_ordinal

    @property
    def axis_b_ordinal(self) -> int:
        return self.candidate.axis_b_ordinal

    @property
    def offset_a_nm(self) -> float:
        return self.candidate.offset_a_nm

    @property
    def offset_b_nm(self) -> float:
        return self.candidate.offset_b_nm

    @property
    def thickness_a_nm(self) -> float:
        return self.candidate.thickness_a_nm

    @property
    def thickness_b_nm(self) -> float:
        return self.candidate.thickness_b_nm

    @property
    def sample_count(self) -> int:
        return self.candidate.sample_count

    @property
    def mean_reflectance(self) -> float:
        return self.candidate.mean_reflectance

    @property
    def max_reflectance(self) -> float:
        return self.candidate.max_reflectance

    @property
    def delta_mean_reflectance(self) -> float:
        return self.candidate.delta_mean_reflectance

    @property
    def delta_max_reflectance(self) -> float:
        return self.candidate.delta_max_reflectance

    @property
    def worst_case(self) -> _WorstCaseSample:
        return self.candidate.worst_case

    def to_dict(self) -> dict[str, object]:
        payload = self.candidate.to_dict()
        payload.update(
            {
                "mean_headroom": self.mean_headroom,
                "peak_headroom": self.peak_headroom,
                "failed_criteria": list(self.failed_criteria),
                "qualifies": self.qualifies,
            }
        )
        return payload


@dataclass(frozen=True)
class ThicknessGridScreening:
    """Screening result retaining all candidates and qualifying-only selection."""

    layer_a: int
    layer_b: int
    nominal_thickness_a_nm: float
    nominal_thickness_b_nm: float
    offset_a_nm: tuple[float, ...]
    offset_b_nm: tuple[float, ...]
    objective: RankingObjective
    mean_r_limit: float
    peak_r_limit: float
    tie_tolerance: float
    nominal: NominalScore
    candidates: tuple[ThicknessGridCandidateScreening, ...]
    qualifying_ordinals: tuple[int, ...]
    minimum_qualifying_score: float | None
    tied_ordinals: tuple[int, ...]
    selected_ordinal: int | None

    @property
    def total(self) -> int:
        return len(self.candidates)

    @property
    def qualifying_count(self) -> int:
        return len(self.qualifying_ordinals)

    @property
    def selected(self) -> ThicknessGridCandidateScreening | None:
        if self.selected_ordinal is None:
            return None
        return self.candidates[self.selected_ordinal]

    def to_dict(self) -> dict[str, object]:
        selected = self.selected
        return {
            "layer_a": self.layer_a,
            "layer_b": self.layer_b,
            "nominal_thickness_a_nm": self.nominal_thickness_a_nm,
            "nominal_thickness_b_nm": self.nominal_thickness_b_nm,
            "offset_a_nm": list(self.offset_a_nm),
            "offset_b_nm": list(self.offset_b_nm),
            "objective": self.objective,
            "mean_r_limit": self.mean_r_limit,
            "peak_r_limit": self.peak_r_limit,
            "tie_tolerance": self.tie_tolerance,
            "sampling_model": SAMPLING_MODEL,
            "nominal": self.nominal.to_dict(),
            "total": self.total,
            "candidate_count": self.total,
            "qualifying_count": self.qualifying_count,
            "qualifying_ordinals": list(self.qualifying_ordinals),
            "minimum_qualifying_score": self.minimum_qualifying_score,
            "tied_ordinals": list(self.tied_ordinals),
            "selected_ordinal": self.selected_ordinal,
            "selected_offset_a_nm": None if selected is None else selected.offset_a_nm,
            "selected_offset_b_nm": None if selected is None else selected.offset_b_nm,
            "selected_thickness_a_nm": (None if selected is None else selected.thickness_a_nm),
            "selected_thickness_b_nm": (None if selected is None else selected.thickness_b_nm),
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


@dataclass(frozen=True)
class ThicknessCandidateScore:
    """One explicitly supplied offset and its equal-weight reflectance scores."""

    ordinal: int
    offset_nm: float
    thickness_nm: float
    sample_count: int
    mean_reflectance: float
    max_reflectance: float
    delta_mean_reflectance: float
    delta_max_reflectance: float
    worst_case: _WorstCaseSample

    def score(self, objective: RankingObjective) -> float:
        return self.mean_reflectance if objective == "mean-r" else self.max_reflectance

    def to_dict(self) -> dict[str, object]:
        return {
            "ordinal": self.ordinal,
            "offset_nm": self.offset_nm,
            "thickness_nm": self.thickness_nm,
            "sample_count": self.sample_count,
            "mean_reflectance": self.mean_reflectance,
            "max_reflectance": self.max_reflectance,
            "delta_mean_reflectance": self.delta_mean_reflectance,
            "delta_max_reflectance": self.delta_max_reflectance,
            "worst_case": self.worst_case.to_dict(),
        }


@dataclass(frozen=True)
class ThicknessRanking:
    """Ordered candidate scores and the selected tie-broken winner."""

    layer_index: int
    nominal_thickness_nm: float
    objective: RankingObjective
    tie_tolerance: float
    nominal: NominalScore
    candidates: tuple[ThicknessCandidateScore, ...]
    minimum_score: float
    tied_ordinals: tuple[int, ...]
    selected_ordinal: int

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)

    @property
    def selected(self) -> ThicknessCandidateScore:
        return self.candidates[self.selected_ordinal]

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_index": self.layer_index,
            "nominal_thickness_nm": self.nominal_thickness_nm,
            "objective": self.objective,
            "tie_tolerance": self.tie_tolerance,
            "sampling_model": SAMPLING_MODEL,
            "nominal": self.nominal.to_dict(),
            "candidate_count": self.candidate_count,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "minimum_score": self.minimum_score,
            "tied_ordinals": list(self.tied_ordinals),
            "selected_ordinal": self.selected_ordinal,
            "selected_offset_nm": self.selected.offset_nm,
            "selected_thickness_nm": self.selected.thickness_nm,
        }


@dataclass(frozen=True)
class ScenarioScore:
    """One candidate/deviation scenario's equal-weight mean reflectance."""

    candidate_ordinal: int
    deviation_ordinal: int
    offset_nm: float
    deviation_nm: float
    realized_thickness_nm: float
    sample_count: int
    mean_reflectance: float

    def to_dict(self) -> dict[str, object]:
        return {
            "candidate_ordinal": self.candidate_ordinal,
            "deviation_ordinal": self.deviation_ordinal,
            "offset_nm": self.offset_nm,
            "deviation_nm": self.deviation_nm,
            "realized_thickness_nm": self.realized_thickness_nm,
            "sample_count": self.sample_count,
            "mean_reflectance": self.mean_reflectance,
        }


@dataclass(frozen=True)
class ScenarioCandidateScore:
    """One candidate with its zero-deviation and worst-scenario scores."""

    ordinal: int
    offset_nm: float
    thickness_nm: float
    scenario_count: int
    zero_deviation_ordinal: int
    zero_deviation_score: float
    worst_mean_reflectance: float
    first_worst_deviation_ordinal: int
    first_worst_deviation_nm: float
    worst_realized_thickness_nm: float
    scenarios: tuple[ScenarioScore, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "ordinal": self.ordinal,
            "offset_nm": self.offset_nm,
            "thickness_nm": self.thickness_nm,
            "scenario_count": self.scenario_count,
            "zero_deviation_ordinal": self.zero_deviation_ordinal,
            "zero_deviation_score": self.zero_deviation_score,
            "worst_mean_reflectance": self.worst_mean_reflectance,
            "first_worst_deviation_ordinal": self.first_worst_deviation_ordinal,
            "first_worst_deviation_nm": self.first_worst_deviation_nm,
            "worst_realized_thickness_nm": self.worst_realized_thickness_nm,
            "scenarios": [scenario.to_dict() for scenario in self.scenarios],
        }


@dataclass(frozen=True)
class ScenarioRanking:
    """Ordered candidate scenario scores with nominal and worst-case winners."""

    layer_index: int
    nominal_thickness_nm: float
    candidate_nm: tuple[float, ...]
    deviation_nm: tuple[float, ...]
    tie_tolerance: float
    baseline_sample_count: int
    baseline_mean_reflectance: float
    baseline_max_reflectance: float
    candidates: tuple[ScenarioCandidateScore, ...]
    nominal_minimum_score: float
    nominal_tied_ordinals: tuple[int, ...]
    nominal_selected_ordinal: int
    worst_case_minimum_score: float
    worst_case_tied_ordinals: tuple[int, ...]
    worst_case_selected_ordinal: int

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)

    @property
    def scenario_count(self) -> int:
        return sum(candidate.scenario_count for candidate in self.candidates)

    @property
    def nominal_winner(self) -> ScenarioCandidateScore:
        return self.candidates[self.nominal_selected_ordinal]

    @property
    def worst_case_winner(self) -> ScenarioCandidateScore:
        return self.candidates[self.worst_case_selected_ordinal]

    def to_dict(self) -> dict[str, object]:
        nominal_winner = self.nominal_winner
        worst_case_winner = self.worst_case_winner
        return {
            "layer_index": self.layer_index,
            "nominal_thickness_nm": self.nominal_thickness_nm,
            "candidate_nm": list(self.candidate_nm),
            "deviation_nm": list(self.deviation_nm),
            "tie_tolerance": self.tie_tolerance,
            "sampling_model": SAMPLING_MODEL,
            "scenario_model": SCENARIO_MODEL,
            "baseline": {
                "sample_count": self.baseline_sample_count,
                "mean_reflectance": self.baseline_mean_reflectance,
                "max_reflectance": self.baseline_max_reflectance,
            },
            "candidate_count": self.candidate_count,
            "scenario_count": self.scenario_count,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "nominal_minimum_score": self.nominal_minimum_score,
            "nominal_tied_ordinals": list(self.nominal_tied_ordinals),
            "nominal_selected_ordinal": self.nominal_selected_ordinal,
            "worst_case_minimum_score": self.worst_case_minimum_score,
            "worst_case_tied_ordinals": list(self.worst_case_tied_ordinals),
            "worst_case_selected_ordinal": self.worst_case_selected_ordinal,
            "nominal_winner": {
                "selected_ordinal": nominal_winner.ordinal,
                "selected_offset_nm": nominal_winner.offset_nm,
                "selected_thickness_nm": nominal_winner.thickness_nm,
                "score": nominal_winner.zero_deviation_score,
                "tied_ordinals": list(self.nominal_tied_ordinals),
            },
            "worst_case_winner": {
                "selected_ordinal": worst_case_winner.ordinal,
                "selected_offset_nm": worst_case_winner.offset_nm,
                "selected_thickness_nm": worst_case_winner.thickness_nm,
                "score": worst_case_winner.worst_mean_reflectance,
                "first_worst_deviation_ordinal": (worst_case_winner.first_worst_deviation_ordinal),
                "first_worst_deviation_nm": worst_case_winner.first_worst_deviation_nm,
                "worst_realized_thickness_nm": (worst_case_winner.worst_realized_thickness_nm),
                "tied_ordinals": list(self.worst_case_tied_ordinals),
            },
        }


def _validate_objective(objective: object) -> RankingObjective:
    if not isinstance(objective, str) or objective not in RANKING_OBJECTIVES:
        raise OpticalValidationError("objective must be exactly 'mean-r' or 'max-r'.")
    return cast(RankingObjective, objective)


def rank_thickness_candidates(
    request: IndexedSweepInput,
    *,
    layer_index: int,
    offset_nm: object,
    objective: RankingObjective,
) -> ThicknessRanking:
    """Score and rank only the offsets the caller explicitly supplied.

    The study reuses the bounded sensitivity preflight and its computed rows, so
    repeated offsets keep their own input ordinal and no extra solver run occurs.
    The winner is the global minimum of the requested objective; every candidate
    within :data:`TIE_ABSOLUTE_TOLERANCE` of that minimum is reported as tied and
    the earliest supplied ordinal is selected.
    """
    validated_objective = _validate_objective(objective)
    study = thickness_sensitivity(
        request,
        layer_index=layer_index,
        offset_nm=offset_nm,
    )

    grouped: dict[int, list[SensitivityRow]] = {
        ordinal: [] for ordinal in range(len(study.offset_nm))
    }
    for row in study.rows:
        grouped[row.offset_index].append(row)

    if not grouped[0]:
        raise OpticalValidationError("the ranking study produced no nominal rows.")
    nominal_values = [row.nominal_reflectance for row in grouped[0]]
    for rows in grouped.values():
        if len(rows) != len(nominal_values):
            raise OpticalValidationError(
                "the ranking study reported inconsistent candidate sample counts."
            )
        for position, row in enumerate(rows):
            if row.nominal_reflectance != nominal_values[position]:
                raise OpticalValidationError(
                    "the ranking study reported inconsistent nominal reflectance."
                )

    nominal_mean = math.fsum(nominal_values) / len(nominal_values)
    nominal_max = max(nominal_values)
    nominal_worst_index = nominal_values.index(nominal_max)
    nominal_row = grouped[0][nominal_worst_index]
    nominal = NominalScore(
        sample_count=len(nominal_values),
        mean_reflectance=nominal_mean,
        max_reflectance=nominal_max,
        worst_case=_WorstCaseSample(
            sample_index=nominal_worst_index,
            wavelength_nm=nominal_row.wavelength_nm,
            angle_deg=nominal_row.angle_deg,
            polarization=nominal_row.polarization,
        ),
    )

    candidates: list[ThicknessCandidateScore] = []
    for ordinal, offset in enumerate(study.offset_nm):
        rows = grouped[ordinal]
        if not rows:
            raise OpticalValidationError(
                "the ranking study produced a candidate without comparison rows."
            )
        thicknesses = {row.perturbed_thickness_nm for row in rows}
        if len(thicknesses) != 1:
            raise OpticalValidationError(
                "the ranking study reported inconsistent perturbed thicknesses."
            )
        mean, maximum, worst = _score_rows(rows)
        candidates.append(
            ThicknessCandidateScore(
                ordinal=ordinal,
                offset_nm=offset,
                thickness_nm=thicknesses.pop(),
                sample_count=len(rows),
                mean_reflectance=mean,
                max_reflectance=maximum,
                delta_mean_reflectance=mean - nominal_mean,
                delta_max_reflectance=maximum - nominal_max,
                worst_case=worst,
            )
        )

    scores = [candidate.score(validated_objective) for candidate in candidates]
    minimum_score = min(scores)
    tied_ordinals = tuple(
        candidate.ordinal
        for candidate, score in zip(candidates, scores, strict=True)
        if abs(score - minimum_score) <= TIE_ABSOLUTE_TOLERANCE
    )
    return ThicknessRanking(
        layer_index=study.layer_index,
        nominal_thickness_nm=study.nominal_thickness_nm,
        objective=validated_objective,
        tie_tolerance=TIE_ABSOLUTE_TOLERANCE,
        nominal=nominal,
        candidates=tuple(candidates),
        minimum_score=minimum_score,
        tied_ordinals=tied_ordinals,
        selected_ordinal=min(tied_ordinals),
    )


def _validate_scenario_values(values: object, name: str) -> tuple[float, ...]:
    raw_values = _bounded_ordered_values(
        values,
        MAX_SENSITIVITY_OFFSETS,
        name,
    )
    if not raw_values:
        raise OpticalValidationError(f"{name} must contain at least one value.")
    result: list[float] = []
    for index, raw_value in enumerate(raw_values):
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise OpticalValidationError(f"{name}[{index}] must be a finite real number.")
        result.append(require_finite(raw_value, f"{name}[{index}]"))
    return tuple(result)


def _validate_scenario_layer_index(
    request: IndexedSweepInput,
    layer_index: object,
) -> int:
    if isinstance(layer_index, bool) or not isinstance(layer_index, int):
        raise OpticalValidationError("layer_index must be a zero-based integer.")
    if not 0 <= layer_index < len(request.layers):
        raise OpticalValidationError(
            f"layer_index must be between 0 and {len(request.layers) - 1}."
        )
    return layer_index


def _select_global_minimum(scores: list[float]) -> tuple[float, tuple[int, ...], int]:
    minimum = min(scores)
    tied = tuple(
        ordinal
        for ordinal, score in enumerate(scores)
        if abs(score - minimum) <= TIE_ABSOLUTE_TOLERANCE
    )
    return minimum, tied, min(tied)


def rank_scenario_candidates(
    request: IndexedSweepInput,
    *,
    layer_index: int,
    candidate_nm: object,
    deviation_nm: object,
) -> ScenarioRanking:
    """Rank candidates by their worst equal-weight mean over supplied deviations."""
    if not isinstance(request, IndexedSweepInput):
        raise OpticalValidationError("request must be an IndexedSweepInput instance.")
    validated_layer_index = _validate_scenario_layer_index(request, layer_index)
    candidates = _validate_scenario_values(candidate_nm, "candidate_nm")
    deviations = _validate_scenario_values(deviation_nm, "deviation_nm")
    if not any(deviation == 0.0 for deviation in deviations):
        raise OpticalValidationError("deviation_nm must contain an explicit zero deviation.")

    scenario_count = len(candidates) * len(deviations)
    if scenario_count > MAX_SENSITIVITY_OFFSETS:
        raise OpticalValidationError(
            f"candidate/deviation pairs must contain at most "
            f"{MAX_SENSITIVITY_OFFSETS} values, counting duplicates."
        )
    evaluated_rows = request.row_count * (1 + scenario_count)
    if evaluated_rows > MAX_ROWS:
        raise OpticalValidationError(
            f"the scenario study would evaluate {evaluated_rows} rows; the limit is {MAX_ROWS}."
        )

    input_thickness = request.layers[validated_layer_index].thickness_nm
    flattened_offsets: list[float] = []
    for candidate in candidates:
        for deviation in deviations:
            offset = candidate + deviation
            if not math.isfinite(offset):
                raise OpticalValidationError(
                    "a candidate/deviation pair produces a nonfinite offset."
                )
            realized_thickness = input_thickness + offset
            if not math.isfinite(realized_thickness):
                raise OpticalValidationError(
                    "a candidate/deviation pair produces a nonfinite realized thickness."
                )
            if realized_thickness < 0.0:
                raise OpticalValidationError(
                    "a candidate/deviation pair produces a negative realized thickness."
                )
            flattened_offsets.append(offset)

    ranking = rank_thickness_candidates(
        request,
        layer_index=validated_layer_index,
        offset_nm=tuple(flattened_offsets),
        objective="mean-r",
    )
    if len(ranking.candidates) != scenario_count:
        raise OpticalValidationError(
            "the scenario ranking returned an inconsistent scenario count."
        )

    candidate_scores: list[ScenarioCandidateScore] = []
    for candidate_ordinal, candidate in enumerate(candidates):
        scenarios: list[ScenarioScore] = []
        for deviation_ordinal, deviation in enumerate(deviations):
            flat_index = candidate_ordinal * len(deviations) + deviation_ordinal
            ranking_candidate = ranking.candidates[flat_index]
            scenarios.append(
                ScenarioScore(
                    candidate_ordinal=candidate_ordinal,
                    deviation_ordinal=deviation_ordinal,
                    offset_nm=candidate,
                    deviation_nm=deviation,
                    realized_thickness_nm=ranking_candidate.thickness_nm,
                    sample_count=ranking_candidate.sample_count,
                    mean_reflectance=ranking_candidate.mean_reflectance,
                )
            )
        zero_deviation_ordinal = next(
            index for index, deviation in enumerate(deviations) if deviation == 0.0
        )
        first_worst_ordinal = 0
        worst_mean = scenarios[0].mean_reflectance
        for scenario in scenarios[1:]:
            if scenario.mean_reflectance > worst_mean:
                worst_mean = scenario.mean_reflectance
                first_worst_ordinal = scenario.deviation_ordinal
        zero_scenario = scenarios[zero_deviation_ordinal]
        worst_scenario = scenarios[first_worst_ordinal]
        candidate_scores.append(
            ScenarioCandidateScore(
                ordinal=candidate_ordinal,
                offset_nm=candidate,
                thickness_nm=zero_scenario.realized_thickness_nm,
                scenario_count=len(scenarios),
                zero_deviation_ordinal=zero_deviation_ordinal,
                zero_deviation_score=zero_scenario.mean_reflectance,
                worst_mean_reflectance=worst_mean,
                first_worst_deviation_ordinal=first_worst_ordinal,
                first_worst_deviation_nm=worst_scenario.deviation_nm,
                worst_realized_thickness_nm=worst_scenario.realized_thickness_nm,
                scenarios=tuple(scenarios),
            )
        )

    nominal_scores = [candidate.zero_deviation_score for candidate in candidate_scores]
    nominal_minimum, nominal_tied, nominal_selected = _select_global_minimum(nominal_scores)
    worst_scores = [candidate.worst_mean_reflectance for candidate in candidate_scores]
    worst_minimum, worst_tied, worst_selected = _select_global_minimum(worst_scores)
    return ScenarioRanking(
        layer_index=ranking.layer_index,
        nominal_thickness_nm=input_thickness,
        candidate_nm=candidates,
        deviation_nm=deviations,
        tie_tolerance=TIE_ABSOLUTE_TOLERANCE,
        baseline_sample_count=ranking.nominal.sample_count,
        baseline_mean_reflectance=ranking.nominal.mean_reflectance,
        baseline_max_reflectance=ranking.nominal.max_reflectance,
        candidates=tuple(candidate_scores),
        nominal_minimum_score=nominal_minimum,
        nominal_tied_ordinals=nominal_tied,
        nominal_selected_ordinal=nominal_selected,
        worst_case_minimum_score=worst_minimum,
        worst_case_tied_ordinals=worst_tied,
        worst_case_selected_ordinal=worst_selected,
    )


def _score_indexed_rows(
    rows: tuple[IndexedThinFilmSweepRow, ...],
) -> tuple[float, float, _WorstCaseSample]:
    values: list[float] = []
    maximum = -math.inf
    worst: _WorstCaseSample | None = None
    for sample_index, row in enumerate(rows):
        value = row.reflectance
        if not math.isfinite(value):
            raise OpticalValidationError("the grid study produced a nonfinite score.")
        values.append(value)
        if value > maximum:
            maximum = value
            worst = _WorstCaseSample(
                sample_index=sample_index,
                wavelength_nm=row.wavelength_nm,
                angle_deg=row.angle_deg,
                polarization=row.polarization,
            )
    if worst is None:
        raise OpticalValidationError("the grid study produced no sweep rows.")
    mean = math.fsum(values) / len(values)
    if not (math.isfinite(mean) and math.isfinite(maximum)):
        raise OpticalValidationError("the grid study produced a nonfinite score.")
    return mean, maximum, worst


def _run_indexed_sweep(request: IndexedSweepInput) -> IndexedThinFilmSweepResult:
    return sweep_indexed_thinfilm(
        request.wavelength_nm,
        request.angle_deg,
        request.to_sweep_layers(),
        polarization=request.polarization,
        n_incident=request.n_incident,
        n_substrate=request.n_substrate,
    )


def rank_thickness_grid(
    request: IndexedSweepInput,
    *,
    layer_a: object,
    layer_b: object,
    offset_a_nm: object,
    offset_b_nm: object,
    objective: object,
) -> ThicknessGridRanking:
    """Score a first-axis-major Cartesian grid with both films changed jointly."""
    if not isinstance(request, IndexedSweepInput):
        raise OpticalValidationError("request must be an IndexedSweepInput instance.")
    validated_objective = _validate_objective(objective)
    validated_layer_a = _validate_scenario_layer_index(request, layer_a)
    validated_layer_b = _validate_scenario_layer_index(request, layer_b)
    if validated_layer_a == validated_layer_b:
        raise OpticalValidationError("layer_a and layer_b must be distinct.")
    offsets_a = _validate_scenario_values(offset_a_nm, "offset_a_nm")
    offsets_b = _validate_scenario_values(offset_b_nm, "offset_b_nm")

    pair_count = len(offsets_a) * len(offsets_b)
    if pair_count > MAX_SENSITIVITY_OFFSETS:
        raise OpticalValidationError(
            f"the grid must contain at most {MAX_SENSITIVITY_OFFSETS} pairs, counting duplicates."
        )
    evaluated_rows = (pair_count + 1) * request.row_count
    if evaluated_rows > MAX_ROWS:
        raise OpticalValidationError(
            f"the grid study would evaluate {evaluated_rows} rows; the limit is {MAX_ROWS}."
        )

    original_a = request.layers[validated_layer_a]
    original_b = request.layers[validated_layer_b]
    thickness_a_values: list[float] = []
    for offset in offsets_a:
        thickness = original_a.thickness_nm + offset
        if not math.isfinite(thickness):
            raise OpticalValidationError(
                "a first-axis offset produces a nonfinite realized thickness."
            )
        if thickness < 0.0:
            raise OpticalValidationError(
                "a first-axis offset produces a negative realized thickness."
            )
        thickness_a_values.append(thickness)
    thickness_b_values: list[float] = []
    for offset in offsets_b:
        thickness = original_b.thickness_nm + offset
        if not math.isfinite(thickness):
            raise OpticalValidationError(
                "a second-axis offset produces a nonfinite realized thickness."
            )
        if thickness < 0.0:
            raise OpticalValidationError(
                "a second-axis offset produces a negative realized thickness."
            )
        thickness_b_values.append(thickness)

    nominal_result = _run_indexed_sweep(request)
    nominal_mean, nominal_max, nominal_worst = _score_indexed_rows(nominal_result.rows)
    nominal = NominalScore(
        sample_count=len(nominal_result.rows),
        mean_reflectance=nominal_mean,
        max_reflectance=nominal_max,
        worst_case=nominal_worst,
    )

    candidates: list[ThicknessGridCandidateScore] = []
    for axis_a_ordinal, offset_a in enumerate(offsets_a):
        thickness_a = thickness_a_values[axis_a_ordinal]
        for axis_b_ordinal, offset_b in enumerate(offsets_b):
            thickness_b = thickness_b_values[axis_b_ordinal]
            if offset_a == 0.0 and offset_b == 0.0:
                sweep_result = nominal_result
            else:
                modified_layers = list(request.layers)
                modified_layers[validated_layer_a] = replace(
                    modified_layers[validated_layer_a],
                    thickness_nm=thickness_a,
                )
                modified_layers[validated_layer_b] = replace(
                    modified_layers[validated_layer_b],
                    thickness_nm=thickness_b,
                )
                sweep_result = _run_indexed_sweep(replace(request, layers=tuple(modified_layers)))
            mean, maximum, worst = _score_indexed_rows(sweep_result.rows)
            candidates.append(
                ThicknessGridCandidateScore(
                    ordinal=len(candidates),
                    axis_a_ordinal=axis_a_ordinal,
                    axis_b_ordinal=axis_b_ordinal,
                    offset_a_nm=offset_a,
                    offset_b_nm=offset_b,
                    thickness_a_nm=thickness_a,
                    thickness_b_nm=thickness_b,
                    sample_count=len(sweep_result.rows),
                    mean_reflectance=mean,
                    max_reflectance=maximum,
                    delta_mean_reflectance=mean - nominal_mean,
                    delta_max_reflectance=maximum - nominal_max,
                    worst_case=worst,
                )
            )

    scores = [candidate.score(validated_objective) for candidate in candidates]
    minimum_score, tied_ordinals, selected_ordinal = _select_global_minimum(scores)
    return ThicknessGridRanking(
        layer_a=validated_layer_a,
        layer_b=validated_layer_b,
        nominal_thickness_a_nm=original_a.thickness_nm,
        nominal_thickness_b_nm=original_b.thickness_nm,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=validated_objective,
        tie_tolerance=TIE_ABSOLUTE_TOLERANCE,
        nominal=nominal,
        candidates=tuple(candidates),
        minimum_score=minimum_score,
        tied_ordinals=tied_ordinals,
        selected_ordinal=selected_ordinal,
    )


def _validate_reflectance_limit(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OpticalValidationError(
            f"{name} must be a finite real number in the inclusive range [0, 1]."
        )
    if isinstance(value, int):
        if not 0 <= value <= 1:
            raise OpticalValidationError(f"{name} must be in the inclusive range [0, 1].")
        return float(value)
    if not math.isfinite(value):
        raise OpticalValidationError(
            f"{name} must be a finite real number in the inclusive range [0, 1]."
        )
    if not 0.0 <= value <= 1.0:
        raise OpticalValidationError(f"{name} must be in the inclusive range [0, 1].")
    return value


def screen_thickness_grid(
    request: IndexedSweepInput,
    *,
    layer_a: object,
    layer_b: object,
    offset_a_nm: object,
    offset_b_nm: object,
    objective: object,
    mean_r_limit: object,
    peak_r_limit: object,
) -> ThicknessGridScreening:
    """Screen one joint grid against exact mean and peak reflectance ceilings."""
    validated_mean_limit = _validate_reflectance_limit(mean_r_limit, "mean_r_limit")
    validated_peak_limit = _validate_reflectance_limit(peak_r_limit, "peak_r_limit")
    ranking = rank_thickness_grid(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offset_a_nm,
        offset_b_nm=offset_b_nm,
        objective=objective,
    )

    screenings: list[ThicknessGridCandidateScreening] = []
    for candidate in ranking.candidates:
        failed: list[ScreeningCriterion] = []
        if candidate.mean_reflectance > validated_mean_limit:
            failed.append("mean-r")
        if candidate.max_reflectance > validated_peak_limit:
            failed.append("peak-r")
        failed_criteria = tuple(failed)
        screenings.append(
            ThicknessGridCandidateScreening(
                candidate=candidate,
                mean_headroom=validated_mean_limit - candidate.mean_reflectance,
                peak_headroom=validated_peak_limit - candidate.max_reflectance,
                failed_criteria=failed_criteria,
                qualifies=not failed_criteria,
            )
        )

    qualifying = [screening for screening in screenings if screening.qualifies]
    qualifying_ordinals = tuple(screening.ordinal for screening in qualifying)
    if qualifying:
        scores = [screening.candidate.score(ranking.objective) for screening in qualifying]
        minimum_score, tied_indices, selected_index = _select_global_minimum(scores)
        tied_ordinals = tuple(qualifying[index].ordinal for index in tied_indices)
        selected_ordinal: int | None = qualifying[selected_index].ordinal
    else:
        minimum_score = None
        tied_ordinals = ()
        selected_ordinal = None

    return ThicknessGridScreening(
        layer_a=ranking.layer_a,
        layer_b=ranking.layer_b,
        nominal_thickness_a_nm=ranking.nominal_thickness_a_nm,
        nominal_thickness_b_nm=ranking.nominal_thickness_b_nm,
        offset_a_nm=ranking.offset_a_nm,
        offset_b_nm=ranking.offset_b_nm,
        objective=ranking.objective,
        mean_r_limit=validated_mean_limit,
        peak_r_limit=validated_peak_limit,
        tie_tolerance=TIE_ABSOLUTE_TOLERANCE,
        nominal=ranking.nominal,
        candidates=tuple(screenings),
        qualifying_ordinals=qualifying_ordinals,
        minimum_qualifying_score=minimum_score,
        tied_ordinals=tied_ordinals,
        selected_ordinal=selected_ordinal,
    )


@dataclass(frozen=True)
class ThicknessGridSamplingCandidateComparison:
    """One ordinal's original/refined reflectance and eligibility comparison."""

    ordinal: int
    axis_a_ordinal: int
    axis_b_ordinal: int
    offset_a_nm: float
    offset_b_nm: float
    thickness_a_nm: float
    thickness_b_nm: float
    original_sample_count: int
    refined_sample_count: int
    original_mean_reflectance: float
    refined_mean_reflectance: float
    delta_mean_reflectance: float
    original_max_reflectance: float
    refined_max_reflectance: float
    delta_max_reflectance: float
    original_failed_criteria: tuple[ScreeningCriterion, ...]
    refined_failed_criteria: tuple[ScreeningCriterion, ...]
    original_qualifies: bool
    refined_qualifies: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "ordinal": self.ordinal,
            "axis_a_ordinal": self.axis_a_ordinal,
            "axis_b_ordinal": self.axis_b_ordinal,
            "offset_a_nm": self.offset_a_nm,
            "offset_b_nm": self.offset_b_nm,
            "thickness_a_nm": self.thickness_a_nm,
            "thickness_b_nm": self.thickness_b_nm,
            "original_sample_count": self.original_sample_count,
            "refined_sample_count": self.refined_sample_count,
            "original_mean_reflectance": self.original_mean_reflectance,
            "refined_mean_reflectance": self.refined_mean_reflectance,
            "delta_mean_reflectance": self.delta_mean_reflectance,
            "original_max_reflectance": self.original_max_reflectance,
            "refined_max_reflectance": self.refined_max_reflectance,
            "delta_max_reflectance": self.delta_max_reflectance,
            "original_failed_criteria": list(self.original_failed_criteria),
            "refined_failed_criteria": list(self.refined_failed_criteria),
            "original_qualifies": self.original_qualifies,
            "refined_qualifies": self.refined_qualifies,
        }


@dataclass(frozen=True)
class ThicknessGridSamplingComparison:
    """Two standalone screens plus ordinal-aligned sampling deltas."""

    original: ThicknessGridScreening
    refined: ThicknessGridScreening
    candidates: tuple[ThicknessGridSamplingCandidateComparison, ...]
    newly_qualifying_ordinals: tuple[int, ...]
    newly_disqualified_ordinals: tuple[int, ...]

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)

    @property
    def total(self) -> int:
        return len(self.candidates)

    @property
    def original_sample_count(self) -> int:
        return self.original.nominal.sample_count

    @property
    def refined_sample_count(self) -> int:
        return self.refined.nominal.sample_count

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_a": self.original.layer_a,
            "layer_b": self.original.layer_b,
            "objective": self.original.objective,
            "mean_r_limit": self.original.mean_r_limit,
            "peak_r_limit": self.original.peak_r_limit,
            "tie_tolerance": self.original.tie_tolerance,
            "sampling_model": SAMPLING_MODEL,
            "candidate_count": self.candidate_count,
            "total": self.total,
            "original_sample_count": self.original_sample_count,
            "refined_sample_count": self.refined_sample_count,
            "original_qualifying_ordinals": list(self.original.qualifying_ordinals),
            "refined_qualifying_ordinals": list(self.refined.qualifying_ordinals),
            "original_tied_ordinals": list(self.original.tied_ordinals),
            "refined_tied_ordinals": list(self.refined.tied_ordinals),
            "original_selected_ordinal": self.original.selected_ordinal,
            "refined_selected_ordinal": self.refined.selected_ordinal,
            "newly_qualifying_ordinals": list(self.newly_qualifying_ordinals),
            "newly_disqualified_ordinals": list(self.newly_disqualified_ordinals),
            "original": self.original.to_dict(),
            "refined": self.refined.to_dict(),
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


def _require_strictly_increasing_axis(
    axis: tuple[float, ...],
    name: str,
) -> None:
    if any(left >= right for left, right in zip(axis, axis[1:], strict=False)):
        raise OpticalValidationError(
            f"{name} must be finite, strictly increasing, and duplicate-free."
        )


def _validate_nested_axis(
    original: tuple[float, ...],
    refined: tuple[float, ...],
    name: str,
) -> int:
    if refined[0] != original[0] or refined[-1] != original[-1]:
        raise OpticalValidationError(f"{name} must retain both original endpoints.")
    refined_values = set(refined)
    if any(value not in refined_values for value in original):
        raise OpticalValidationError(f"{name} must retain every original sample.")
    return len(refined) - len(original)


def compare_grid_sampling(
    request: IndexedSweepInput,
    *,
    layer_a: object,
    layer_b: object,
    offset_a_nm: object,
    offset_b_nm: object,
    objective: object,
    mean_r_limit: object,
    peak_r_limit: object,
    refined_wavelength_nm: object,
    refined_angle_deg: object,
) -> ThicknessGridSamplingComparison:
    """Compare one screen on the original and nested refined sampling grids."""
    if not isinstance(request, IndexedSweepInput):
        raise OpticalValidationError("request must be an IndexedSweepInput instance.")
    validated_mean_limit = _validate_reflectance_limit(mean_r_limit, "mean_r_limit")
    validated_peak_limit = _validate_reflectance_limit(peak_r_limit, "peak_r_limit")
    validated_objective = _validate_objective(objective)
    validated_layer_a = _validate_scenario_layer_index(request, layer_a)
    validated_layer_b = _validate_scenario_layer_index(request, layer_b)
    if validated_layer_a == validated_layer_b:
        raise OpticalValidationError("layer_a and layer_b must be distinct.")
    offsets_a = _validate_scenario_values(offset_a_nm, "offset_a_nm")
    offsets_b = _validate_scenario_values(offset_b_nm, "offset_b_nm")
    pair_count = len(offsets_a) * len(offsets_b)
    if pair_count > MAX_SENSITIVITY_OFFSETS:
        raise OpticalValidationError(
            f"the comparison must contain at most {MAX_SENSITIVITY_OFFSETS} pairs, "
            "counting duplicates."
        )

    _require_strictly_increasing_axis(request.wavelength_nm, "request.wavelength_nm")
    _require_strictly_increasing_axis(request.angle_deg, "request.angle_deg")
    refined_wavelengths = _validated_wavelengths(refined_wavelength_nm, MAX_ROWS)
    refined_angles = _validated_angles(refined_angle_deg, MAX_ROWS)
    _require_strictly_increasing_axis(
        refined_wavelengths,
        "refined_wavelength_nm",
    )
    _require_strictly_increasing_axis(refined_angles, "refined_angle_deg")
    added_wavelengths = _validate_nested_axis(
        request.wavelength_nm,
        refined_wavelengths,
        "refined_wavelength_nm",
    )
    added_angles = _validate_nested_axis(
        request.angle_deg,
        refined_angles,
        "refined_angle_deg",
    )
    if added_wavelengths + added_angles < 1:
        raise OpticalValidationError(
            "the refined axes must add at least one sample across the two axes."
        )

    channels = 2 if request.polarization == "both" else 1
    refined_rows = len(refined_wavelengths) * len(refined_angles) * channels
    combined_rows = (pair_count + 1) * (request.row_count + refined_rows)
    if combined_rows > MAX_ROWS:
        raise OpticalValidationError(
            f"the sampling comparison would evaluate {combined_rows} rows; the limit is {MAX_ROWS}."
        )

    sweep_layers = _validated_indexed_layers(request.to_sweep_layers())
    _preflight_resolved_indices(request.wavelength_nm, sweep_layers)
    _preflight_resolved_indices(refined_wavelengths, sweep_layers)
    refined_request = replace(
        request,
        wavelength_nm=refined_wavelengths,
        angle_deg=refined_angles,
    )

    original = screen_thickness_grid(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=validated_objective,
        mean_r_limit=validated_mean_limit,
        peak_r_limit=validated_peak_limit,
    )
    refined = screen_thickness_grid(
        refined_request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=validated_objective,
        mean_r_limit=validated_mean_limit,
        peak_r_limit=validated_peak_limit,
    )
    if len(original.candidates) != len(refined.candidates):
        raise OpticalValidationError(
            "the sampling comparison produced inconsistent candidate counts."
        )

    comparisons: list[ThicknessGridSamplingCandidateComparison] = []
    for left, right in zip(original.candidates, refined.candidates, strict=True):
        if (
            left.ordinal != right.ordinal
            or left.offset_a_nm != right.offset_a_nm
            or left.offset_b_nm != right.offset_b_nm
            or left.thickness_a_nm != right.thickness_a_nm
            or left.thickness_b_nm != right.thickness_b_nm
        ):
            raise OpticalValidationError(
                "the sampling comparison produced inconsistent candidate ordinals."
            )
        comparisons.append(
            ThicknessGridSamplingCandidateComparison(
                ordinal=left.ordinal,
                axis_a_ordinal=left.axis_a_ordinal,
                axis_b_ordinal=left.axis_b_ordinal,
                offset_a_nm=left.offset_a_nm,
                offset_b_nm=left.offset_b_nm,
                thickness_a_nm=left.thickness_a_nm,
                thickness_b_nm=left.thickness_b_nm,
                original_sample_count=left.sample_count,
                refined_sample_count=right.sample_count,
                original_mean_reflectance=left.mean_reflectance,
                refined_mean_reflectance=right.mean_reflectance,
                delta_mean_reflectance=(right.mean_reflectance - left.mean_reflectance),
                original_max_reflectance=left.max_reflectance,
                refined_max_reflectance=right.max_reflectance,
                delta_max_reflectance=right.max_reflectance - left.max_reflectance,
                original_failed_criteria=left.failed_criteria,
                refined_failed_criteria=right.failed_criteria,
                original_qualifies=left.qualifies,
                refined_qualifies=right.qualifies,
            )
        )

    original_qualifying = set(original.qualifying_ordinals)
    refined_qualifying = set(refined.qualifying_ordinals)
    return ThicknessGridSamplingComparison(
        original=original,
        refined=refined,
        candidates=tuple(comparisons),
        newly_qualifying_ordinals=tuple(sorted(refined_qualifying - original_qualifying)),
        newly_disqualified_ordinals=tuple(sorted(original_qualifying - refined_qualifying)),
    )


def _score_uncertainty_rows(
    rows: tuple[IndexedThinFilmUncertaintyRow, ...],
) -> tuple[float, float, float, float, _WorstCaseSample]:
    """Return nominal mean/peak, upper-bound mean/peak, and worst-upper sample."""
    nominal_values: list[float] = []
    upper_values: list[float] = []
    maximum_upper = -math.inf
    worst: _WorstCaseSample | None = None
    for sample_index, row in enumerate(rows):
        nominal = row.reflectance
        upper = row.reflectance_upper
        if not (math.isfinite(nominal) and math.isfinite(upper)):
            raise OpticalValidationError("the robust grid study produced a nonfinite score.")
        nominal_values.append(nominal)
        upper_values.append(upper)
        if upper > maximum_upper:
            maximum_upper = upper
            worst = _WorstCaseSample(
                sample_index=sample_index,
                wavelength_nm=row.wavelength_nm,
                angle_deg=row.angle_deg,
                polarization=row.polarization,
            )
    if worst is None:
        raise OpticalValidationError("the robust grid study produced no sweep rows.")
    nominal_mean = math.fsum(nominal_values) / len(nominal_values)
    upper_mean = math.fsum(upper_values) / len(upper_values)
    nominal_max = max(nominal_values)
    if not all(
        math.isfinite(value) for value in (nominal_mean, upper_mean, nominal_max, maximum_upper)
    ):
        raise OpticalValidationError("the robust grid study produced a nonfinite score.")
    return nominal_mean, nominal_max, upper_mean, maximum_upper, worst


def _run_indexed_sweep_uncertainty(
    request: IndexedSweepInput,
) -> IndexedThinFilmUncertaintyResult:
    return sweep_indexed_thinfilm_uncertainty(
        request.wavelength_nm,
        request.angle_deg,
        request.to_sweep_layers(),
        polarization=request.polarization,
        n_incident=request.n_incident,
        n_substrate=request.n_substrate,
    )


@dataclass(frozen=True)
class RobustThicknessCandidateScreening:
    """One candidate screened against reflectance ceilings on upper-bound R."""

    ordinal: int
    axis_a_ordinal: int
    axis_b_ordinal: int
    offset_a_nm: float
    offset_b_nm: float
    thickness_a_nm: float
    thickness_b_nm: float
    sample_count: int
    mean_reflectance: float
    max_reflectance: float
    mean_upper_reflectance: float
    peak_upper_reflectance: float
    mean_headroom: float
    peak_headroom: float
    failed_criteria: tuple[ScreeningCriterion, ...]
    qualifies: bool
    worst_upper_case: _WorstCaseSample

    def to_dict(self) -> dict[str, object]:
        return {
            "ordinal": self.ordinal,
            "axis_a_ordinal": self.axis_a_ordinal,
            "axis_b_ordinal": self.axis_b_ordinal,
            "offset_a_nm": self.offset_a_nm,
            "offset_b_nm": self.offset_b_nm,
            "thickness_a_nm": self.thickness_a_nm,
            "thickness_b_nm": self.thickness_b_nm,
            "sample_count": self.sample_count,
            "mean_reflectance": self.mean_reflectance,
            "max_reflectance": self.max_reflectance,
            "mean_upper_reflectance": self.mean_upper_reflectance,
            "peak_upper_reflectance": self.peak_upper_reflectance,
            "mean_headroom": self.mean_headroom,
            "peak_headroom": self.peak_headroom,
            "failed_criteria": list(self.failed_criteria),
            "qualifies": self.qualifies,
            "worst_upper_case": self.worst_upper_case.to_dict(),
        }


@dataclass(frozen=True)
class RobustThicknessGridScreening:
    """Stable result of uncertainty-aware thickness-grid screening."""

    layer_a: int
    layer_b: int
    nominal_thickness_a_nm: float
    nominal_thickness_b_nm: float
    offset_a_nm: tuple[float, ...]
    offset_b_nm: tuple[float, ...]
    objective: RankingObjective
    mean_r_limit: float
    peak_r_limit: float
    tie_tolerance: float
    perturbation_case_count: int
    nominal: NominalScore
    candidates: tuple[RobustThicknessCandidateScreening, ...]
    qualifying_ordinals: tuple[int, ...]
    minimum_qualifying_score: float | None
    tied_ordinals: tuple[int, ...]
    selected_ordinal: int | None

    @property
    def propagation_method(self) -> str:
        return UNCERTAINTY_PROPAGATION_METHOD

    @property
    def assumptions(self) -> tuple[str, ...]:
        return UNCERTAINTY_ASSUMPTIONS

    def to_dict(self) -> dict[str, object]:
        return {
            "propagation_method": UNCERTAINTY_PROPAGATION_METHOD,
            "assumptions": list(UNCERTAINTY_ASSUMPTIONS),
            "sampling_model": SAMPLING_MODEL,
            "layer_a": self.layer_a,
            "layer_b": self.layer_b,
            "nominal_thickness_a_nm": self.nominal_thickness_a_nm,
            "nominal_thickness_b_nm": self.nominal_thickness_b_nm,
            "offset_a_nm": list(self.offset_a_nm),
            "offset_b_nm": list(self.offset_b_nm),
            "objective": self.objective,
            "mean_r_limit": self.mean_r_limit,
            "peak_r_limit": self.peak_r_limit,
            "tie_tolerance": self.tie_tolerance,
            "perturbation_case_count": self.perturbation_case_count,
            "nominal": self.nominal.to_dict(),
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "qualifying_ordinals": list(self.qualifying_ordinals),
            "minimum_qualifying_score": self.minimum_qualifying_score,
            "tied_ordinals": list(self.tied_ordinals),
            "selected_ordinal": self.selected_ordinal,
        }


def robust_screen_thickness_grid(
    request: IndexedSweepInput,
    *,
    layer_a: object,
    layer_b: object,
    offset_a_nm: object,
    offset_b_nm: object,
    objective: object,
    mean_r_limit: object,
    peak_r_limit: object,
) -> RobustThicknessGridScreening:
    """Screen one joint grid against ceilings on upper-bound reflectance.

    Uses the same deterministic one-at-a-time index-uncertainty propagation as
    :func:`photon.optics.indexed_sweep.sweep_indexed_thinfilm_uncertainty`. For
    every candidate, upper-bound mean and peak reflectance are the equal-weight
    mean and maximum of ``min(1, R + delta_R)`` over the sampled grid; ceilings
    are enforced with exact ``<=`` eligibility and qualifying-only ties.

    This is a deterministic sensitivity screen over the supplied index
    uncertainties and sampled grid, not a statistical confidence bound,
    manufacturing yield, continuous-band certification, or experimental
    validation. See ADR 0018.
    """
    validated_mean_limit = _validate_reflectance_limit(mean_r_limit, "mean_r_limit")
    validated_peak_limit = _validate_reflectance_limit(peak_r_limit, "peak_r_limit")
    ranking = rank_thickness_grid(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offset_a_nm,
        offset_b_nm=offset_b_nm,
        objective=objective,
    )

    # Preflight the perturbation work across all candidates before solving.
    resolved = _preflight_uncertainty_indices(
        request.wavelength_nm,
        _validated_indexed_layers(request.to_sweep_layers()),
    )
    channels = 2 if request.polarization == "both" else 1
    perturbations_per_sweep = (
        sum(
            2
            * sum(
                1
                for item in wavelength_index.layers
                if item.uncertainty is not None and item.uncertainty > 0.0
            )
            for wavelength_index in resolved
        )
        * len(request.angle_deg)
        * channels
    )
    candidate_count = len(ranking.candidates) + 1
    total_perturbation_cases = perturbations_per_sweep * candidate_count
    if total_perturbation_cases > MAX_ROBUST_UNCERTAINTY_CASES:
        raise OpticalValidationError(
            f"The robust screen would require {total_perturbation_cases} perturbation "
            f"solves; the limit is {MAX_ROBUST_UNCERTAINTY_CASES}."
        )

    screenings: list[RobustThicknessCandidateScreening] = []
    for candidate in ranking.candidates:
        thickness_a = candidate.thickness_a_nm
        thickness_b = candidate.thickness_b_nm
        if candidate.offset_a_nm == 0.0 and candidate.offset_b_nm == 0.0:
            uncertainty_result = _run_indexed_sweep_uncertainty(request)
        else:
            modified_layers = list(request.layers)
            modified_layers[ranking.layer_a] = replace(
                modified_layers[ranking.layer_a],
                thickness_nm=thickness_a,
            )
            modified_layers[ranking.layer_b] = replace(
                modified_layers[ranking.layer_b],
                thickness_nm=thickness_b,
            )
            uncertainty_result = _run_indexed_sweep_uncertainty(
                replace(request, layers=tuple(modified_layers))
            )
        nominal_mean, nominal_max, upper_mean, upper_peak, worst_upper = _score_uncertainty_rows(
            uncertainty_result.rows
        )
        failed: list[ScreeningCriterion] = []
        if upper_mean > validated_mean_limit:
            failed.append("mean-r")
        if upper_peak > validated_peak_limit:
            failed.append("peak-r")
        failed_criteria = tuple(failed)
        screenings.append(
            RobustThicknessCandidateScreening(
                ordinal=candidate.ordinal,
                axis_a_ordinal=candidate.axis_a_ordinal,
                axis_b_ordinal=candidate.axis_b_ordinal,
                offset_a_nm=candidate.offset_a_nm,
                offset_b_nm=candidate.offset_b_nm,
                thickness_a_nm=thickness_a,
                thickness_b_nm=thickness_b,
                sample_count=len(uncertainty_result.rows),
                mean_reflectance=nominal_mean,
                max_reflectance=nominal_max,
                mean_upper_reflectance=upper_mean,
                peak_upper_reflectance=upper_peak,
                mean_headroom=validated_mean_limit - upper_mean,
                peak_headroom=validated_peak_limit - upper_peak,
                failed_criteria=failed_criteria,
                qualifies=not failed_criteria,
                worst_upper_case=worst_upper,
            )
        )

    qualifying = [screening for screening in screenings if screening.qualifies]
    qualifying_ordinals = tuple(screening.ordinal for screening in qualifying)
    if qualifying:
        scores = [
            screening.mean_upper_reflectance
            if ranking.objective == "mean-r"
            else screening.peak_upper_reflectance
            for screening in qualifying
        ]
        minimum_score, tied_indices, selected_index = _select_global_minimum(scores)
        tied_ordinals = tuple(qualifying[index].ordinal for index in tied_indices)
        selected_ordinal: int | None = qualifying[selected_index].ordinal
    else:
        minimum_score = None
        tied_ordinals = ()
        selected_ordinal = None

    return RobustThicknessGridScreening(
        layer_a=ranking.layer_a,
        layer_b=ranking.layer_b,
        nominal_thickness_a_nm=ranking.nominal_thickness_a_nm,
        nominal_thickness_b_nm=ranking.nominal_thickness_b_nm,
        offset_a_nm=ranking.offset_a_nm,
        offset_b_nm=ranking.offset_b_nm,
        objective=ranking.objective,
        mean_r_limit=validated_mean_limit,
        peak_r_limit=validated_peak_limit,
        tie_tolerance=TIE_ABSOLUTE_TOLERANCE,
        perturbation_case_count=total_perturbation_cases,
        nominal=ranking.nominal,
        candidates=tuple(screenings),
        qualifying_ordinals=qualifying_ordinals,
        minimum_qualifying_score=minimum_score,
        tied_ordinals=tied_ordinals,
        selected_ordinal=selected_ordinal,
    )
