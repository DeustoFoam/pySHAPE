"""Form classes on the Zingg diagram (#38): Angelidakis et al. (2022) and Zingg (1935)."""
from pathlib import Path

import pytest

from pyshape import analyze_file
from pyshape.form import FORM_CLASSES, form_class, form_parameters_angelidakis_et_al

SYNTHETIC = Path(__file__).resolve().parents[1] / "examples" / "assets" / "synthetic"


def dims(s_over_i, i_over_l, L=1.0):
    """S, I, L of a particle at (S/I, I/L) on the Zingg diagram."""
    I = i_over_l * L
    return s_over_i * I, I, L


@pytest.mark.parametrize("classification", ["angelidakis", "zingg"])
@pytest.mark.parametrize("ratios, expected", [
    ((1.0, 1.0), "compact"), ((0.8, 0.9), "compact"),
    ((0.2, 1.0), "flat"), ((0.3, 0.9), "flat"),
    ((0.4, 0.4), "bladed"), ((0.5, 0.5), "bladed"),
    ((1.0, 0.2), "elongated"), ((0.9, 0.3), "elongated"),
])
def test_one_class_per_region(classification, ratios, expected):
    assert form_class(*dims(*ratios), classification) == expected


def test_where_the_two_classifications_differ():
    # Angelidakis et al. (2022), Fig. 6c: Zingg calls both bladed.
    assert form_class(*dims(0.6, 0.2), "zingg") == "bladed"
    assert form_class(*dims(0.6, 0.2), "angelidakis") == "elongated"
    assert form_class(*dims(0.01, 0.2), "zingg") == "bladed"
    assert form_class(*dims(0.01, 0.2), "angelidakis") == "flat"
    flatness, elongation = form_parameters_angelidakis_et_al(*dims(0.01, 0.2))
    assert flatness == pytest.approx(0.950, abs=1e-3) and elongation == pytest.approx(0.046, abs=1e-3)


def test_the_boundaries_pass_near_the_zingg_corner():
    # At S/I = I/L = 2/3 both indices are 1/2 - 4/13 = 0.192 (0.2 in the paper's text).
    flatness, elongation = form_parameters_angelidakis_et_al(*dims(2 / 3, 2 / 3))
    assert flatness == pytest.approx(0.5 - 4 / 13) and elongation == pytest.approx(0.5 - 4 / 13)
    assert form_class(*dims(2 / 3, 2 / 3), "angelidakis") == "compact"
    assert form_class(*dims(0.7, 0.7), "angelidakis") == form_class(*dims(0.7, 0.7), "zingg") == "compact"
    assert FORM_CLASSES == ("flat", "compact", "bladed", "elongated")
    with pytest.raises(ValueError, match="classification"):
        form_class(1, 1, 1, "sneed")


@pytest.mark.parametrize("name, angelidakis, zingg", [
    ("sphere.stl", "compact", "compact"),
    ("cuboid_4_2_1.stl", "bladed", "bladed"),        # S/I = I/L = 1/2
    ("ellipsoid_3_2_1.stl", "flat", None),           # I/L = 2/3: on the Zingg boundary
])
def test_synthetic_particles(name, angelidakis, zingg):
    result = analyze_file(SYNTHETIC / name, axes="min_volume")
    assert result.form_class == angelidakis and result.form_classification == "angelidakis"
    if zingg is not None:
        assert analyze_file(SYNTHETIC / name, axes="min_volume", classification="zingg").form_class == zingg
    assert f"form_class,{angelidakis}," in result.to_csv()


def test_zingg_compact_square_lies_inside_the_angelidakis_compact_region():
    # The 0.2 boundaries meet on the diagonal at sqrt(3/7) < 2/3 and reach 2/3 only at I/L = 1.
    corner = (3 / 7) ** 0.5
    assert form_parameters_angelidakis_et_al(*dims(corner, corner))[0] == pytest.approx(0.2)
    assert form_parameters_angelidakis_et_al(*dims(2 / 3, 1.0))[0] == pytest.approx(0.2)
    grid = [(k + 0.5) / 200 for k in range(200)]
    only_zingg = only_angelidakis = 0
    for x in grid:
        for y in grid:
            a = form_class(*dims(y, x), "angelidakis") == "compact"
            z = form_class(*dims(y, x), "zingg") == "compact"
            only_zingg += z and not a
            only_angelidakis += a and not z
    assert only_zingg == 0 and 0 < only_angelidakis < 0.01 * len(grid) ** 2
