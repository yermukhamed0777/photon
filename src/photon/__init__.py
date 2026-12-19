"""Photon: a computational optics and display engineering simulation library."""

from photon._version import __version__
from photon.core.layer import LayerKind, OpticalLayer
from photon.core.provenance import Provenance, ValueBasis
from photon.core.stack import (
    LayerTransmissionStage,
    OpticalStack,
    StackComparison,
    TransmissionResult,
)
from photon.core.units import Thickness
from photon.displays.presets import (
    lcd_reference_stack,
    lcd_reference_stack_with_external_filter,
)
from photon.energy.luminance import (
    EqualLuminancePowerResult,
    equal_luminance_power_ratio,
    linear_luminance,
)
from photon.materials.refractive_index import RefractiveIndexTable, RefractiveIndexValue
from photon.materials.registry import MaterialRegistry
from photon.materials.schema import MaterialProperty, MaterialRecord
from photon.optics.spectral import OutOfRangeBehavior, SpectralTransmission
from photon.ranking import (
    NominalScore,
    RankingObjective,
    ScenarioCandidateScore,
    ScenarioRanking,
    ScenarioScore,
    ThicknessCandidateScore,
    ThicknessGridCandidateScore,
    ThicknessGridCandidateScreening,
    ThicknessGridRanking,
    ThicknessGridSamplingCandidateComparison,
    ThicknessGridSamplingComparison,
    ThicknessGridScreening,
    ThicknessRanking,
    compare_grid_sampling,
    rank_scenario_candidates,
    rank_thickness_candidates,
    rank_thickness_grid,
    screen_thickness_grid,
)
from photon.sensitivity import (
    SensitivityRow,
    SensitivityStudy,
    thickness_sensitivity,
)

__all__ = [
    "EqualLuminancePowerResult",
    "LayerKind",
    "LayerTransmissionStage",
    "MaterialProperty",
    "MaterialRecord",
    "MaterialRegistry",
    "NominalScore",
    "OpticalLayer",
    "OpticalStack",
    "OutOfRangeBehavior",
    "Provenance",
    "RankingObjective",
    "RefractiveIndexTable",
    "RefractiveIndexValue",
    "SensitivityRow",
    "SensitivityStudy",
    "ScenarioCandidateScore",
    "ScenarioRanking",
    "ScenarioScore",
    "SpectralTransmission",
    "StackComparison",
    "Thickness",
    "ThicknessCandidateScore",
    "ThicknessGridCandidateScore",
    "ThicknessGridCandidateScreening",
    "ThicknessGridRanking",
    "ThicknessGridSamplingCandidateComparison",
    "ThicknessGridSamplingComparison",
    "ThicknessGridScreening",
    "ThicknessRanking",
    "TransmissionResult",
    "ValueBasis",
    "__version__",
    "equal_luminance_power_ratio",
    "lcd_reference_stack",
    "lcd_reference_stack_with_external_filter",
    "linear_luminance",
    "rank_scenario_candidates",
    "rank_thickness_grid",
    "rank_thickness_candidates",
    "screen_thickness_grid",
    "compare_grid_sampling",
    "thickness_sensitivity",
]
