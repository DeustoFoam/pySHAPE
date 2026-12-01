"""CSV paths and files (pyshape.export)."""
from pyshape.export import make_export_path, write_csv


def test_make_export_path_default_overwrites(tmp_path):
    src = tmp_path / "sample.stl"
    src.write_text("solid x\nendsolid x\n")
    out = make_export_path(src, "_SHAPE", avoid_overwrite=False)
    assert out == tmp_path / "sample_SHAPE.csv"
    out.write_text("existing")
    out2 = make_export_path(src, "_SHAPE", avoid_overwrite=False)
    assert out2 == out  # still overwrites, no numbering


def test_make_export_path_progressive_numbering(tmp_path):
    src = tmp_path / "sample.stl"
    src.write_text("solid x\nendsolid x\n")
    first = make_export_path(src, "_SHAPE", avoid_overwrite=True)
    assert first == tmp_path / "sample_SHAPE.csv"
    first.write_text("existing")
    second = make_export_path(src, "_SHAPE", avoid_overwrite=True)
    assert second == tmp_path / "sample_SHAPE_1.csv"
    second.write_text("existing")
    third = make_export_path(src, "_SHAPE", avoid_overwrite=True)
    assert third == tmp_path / "sample_SHAPE_2.csv"


def test_write_csv(tmp_path):
    out = tmp_path / "out.csv"
    write_csv(out, [("surface_area", 1.5), ("volume", 2.5)], source_name="sample.stl")
    text = out.read_text()
    lines = text.strip().splitlines()
    assert lines[0] == "parameter,value,unit"
    assert lines[1] == "source_file,sample.stl,"
    assert lines[2] == "surface_area,1.5,"
    assert lines[3] == "volume,2.5,"


def test_write_csv_with_units(tmp_path):
    out = tmp_path / "out.csv"
    write_csv(out, [("surface_area", 1.5, "m^2"), ("sphericity_wadell", 0.9, "")])
    lines = out.read_text().strip().splitlines()
    assert lines == ["parameter,value,unit", "surface_area,1.5,m^2", "sphericity_wadell,0.9,"]
