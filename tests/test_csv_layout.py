"""The layout of the CSV files: which rows and columns, in which order, with which units.

Scripts and spreadsheets read these files by position or by name, so a change
here must be deliberate: update the expected layout below and say so in
CHANGELOG.md. The values themselves are tested elsewhere.
"""
import csv
import io
import shutil
from pathlib import Path

from pyshape import analyze_file, analyze_folder

ASSET = Path(__file__).resolve().parents[1] / "examples" / "assets" / "Tetrahedron_ascii.stl"

FILE_ROWS = [
    ("parameter", "unit"),
    ("source_file", ""),
    ("reader", ""),
    ("input_units", ""),
    ("output_units", ""),
    ("axes_method", ""),
    ("cavities", ""),
    ("pyshape_version", ""),
    ("form_classification", ""),
    ("form_class", ""),
    ("surface_area", "m^2"),
    ("volume", "m^3"),
    ("sphericity_wadell", ""),
    ("convexity", ""),
    ("orientation_C", ""),
    ("orientation_F", ""),
    ("orientation_E", ""),
    ("axis_S", "m"),
    ("axis_I", "m"),
    ("axis_L", "m"),
    ("sphericity_krumbein", ""),
    ("potticary_flatness", ""),
    ("potticary_elongation", ""),
    ("kongfonseca_flatness", ""),
    ("kongfonseca_elongation", ""),
    ("angelidakis_flatness", ""),
    ("angelidakis_elongation", ""),
    ("zingg_SI", ""),
    ("zingg_IL", ""),
]

SUMMARY_HEADER = (
    "source_file,surface_area [input_units^2],volume [input_units^3],sphericity_wadell,"
    "convexity,orientation_C,orientation_F,orientation_E,axis_S [input_units],"
    "axis_I [input_units],axis_L [input_units],sphericity_krumbein,potticary_flatness,"
    "potticary_elongation,kongfonseca_flatness,kongfonseca_elongation,angelidakis_flatness,"
    "angelidakis_elongation,zingg_SI,zingg_IL,form_class [angelidakis],reader,warnings"
)


def test_file_csv_rows_and_units():
    rows = list(csv.reader(io.StringIO(analyze_file(ASSET, units="mm").to_csv())))
    # reader_version depends on the installed reader, so it is not part of the layout.
    assert [(r[0], r[2]) for r in rows if r[0] != "reader_version"] == FILE_ROWS


def test_batch_summary_header(tmp_path):
    shutil.copy(ASSET, tmp_path)
    batch = analyze_folder(tmp_path, summary=True)
    assert batch.summary_path.read_text(encoding="utf-8").splitlines()[0] == SUMMARY_HEADER
