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
    IndexedThinFilmSweepResult,
    IndexedThinFilmSweepRow,
    sweep_indexed_thinfilm,
)
from photon.optics.sweep import MAX_ROWS, _bounded_ordered_values
from photon.sensitivity import (
    MAX_SENSITIVITY_OFFSETS,
    SensitivityRow,
    thickness_sensitivity,
)
from photon.validation.checks import require_finite

RANKING_OBJECTIVES = ("mean-r", "max-r")
TIE_ABSOLUTE_TOLERANCE = 1e-12
SAMPLING_MODEL = (
    "sampled grid: every requested wavelength/angle/channel row has equal weight, "
    "including repeated samples; no spectral weighting or illumination distribution is assumed"
)
SCENARIO_MODEL = (
    "supplied candidate/deviation scenarios only; no error distribution, "
    "manufacturing yield, continuous optimum, measured performance, or electrical savings"
)

RankingObjective = Literal["mean-r", "max-r"]

__all__ = [
    "RANKING_OBJECTIVES",
    "SAMPLING_MODEL",
    "TIE_ABSOLUTE_TOLERANCE",
    "NominalScore",
    "RankingObjective",
    "SCENARIO_MODEL",
    "ScenarioCandidateScore",
    "ScenarioRanking",
    "ScenarioScore",
    "ThicknessCandidateScore",
    "ThicknessGridCandidateScore",
    "ThicknessGridRanking",
    "ThicknessRanking",
    "rank_thickness_grid",
    "rank_scenario_candidates",
    "rank_thickness_candidates",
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
