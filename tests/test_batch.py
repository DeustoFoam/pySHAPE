import csv
import io
import shutil

import pytest

from pyshape import analyze_file, analyze_folder, find_particle_files
from pyshape.batch import SUMMARY_NAME, main


@pytest.fixture
def folder(tmp_path, stl_path):
    shutil.copy(stl_path, tmp_path / "b_particle.stl")
    shutil.copy(stl_path, tmp_path / "a_particle.STL")
    (tmp_path / "broken.stl").write_text("not STL")
    (tmp_path / "notes.txt").write_text("ignored")
    (tmp_path / "sub").mkdir()
    shutil.copy(stl_path, tmp_path / "sub" / "c_particle.stl")
    return tmp_path


def rows(path):
    return list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))


def test_finds_supported_files_sorted(folder):
    assert [p.name for p in find_particle_files(folder)] == [
        "a_particle.STL", "b_particle.stl", "broken.stl",
    ]
    assert [p.name for p in find_particle_files(folder, recursive=True)][-1] == "c_particle.stl"
    with pytest.raises(NotADirectoryError):
        find_particle_files(folder / "missing")


def test_writes_one_csv_per_particle_with_same_name(folder, stl_path):
    progress = []
    batch = analyze_folder(folder, units="mm", progress=lambda d, t, i: progress.append((d, t)))
    assert progress == [(1, 3), (2, 3), (3, 3)]
    assert [item.path.name for item in batch.succeeded] == ["a_particle.STL", "b_particle.stl"]
    assert [item.path.name for item in batch.failed] == ["broken.stl"]
    assert batch.failed[0].error and batch.failed[0].csv_path is None
    expected = analyze_file(stl_path, units="mm")
    for item in batch.succeeded:
        assert item.csv_path == folder / f"{item.path.stem}.csv"
        assert item.result.values == expected.values
        assert rows(item.csv_path)[2:] == rows_from_text(expected.to_csv())[2:]
        assert rows(item.csv_path)[1] == ["source_file", item.path.name, ""]
    assert not (folder / "sub" / "c_particle.csv").exists()
    assert batch.summary_path is None and not (folder / SUMMARY_NAME).exists()


def rows_from_text(text):
    return list(csv.reader(io.StringIO(text)))


def test_overwrite_suffix_and_recursive(folder):
    (folder / "b_particle_SHAPE.csv").write_text("keep me")
    batch = analyze_folder(folder, suffix="_SHAPE", avoid_overwrite=True, recursive=True)
    names = {item.path.name: item.csv_path.name for item in batch.succeeded}
    assert names == {
        "a_particle.STL": "a_particle_SHAPE.csv",
        "b_particle.stl": "b_particle_SHAPE_1.csv",
        "c_particle.stl": "c_particle_SHAPE.csv",
    }
    assert (folder / "b_particle_SHAPE.csv").read_text() == "keep me"
    analyze_folder(folder, suffix="_SHAPE")
    assert (folder / "b_particle_SHAPE.csv").read_text() != "keep me"


def test_same_stem_never_overwrites_within_a_run(tmp_path, stl_path):
    shutil.copy(stl_path, tmp_path / "p.stl")
    (tmp_path / "sub").mkdir()
    shutil.copy(stl_path, tmp_path / "sub" / "p.stl")
    trimesh = pytest.importorskip("trimesh")
    trimesh.load(stl_path).export(tmp_path / "p.obj")  # same stem, same folder
    batch = analyze_folder(tmp_path, recursive=True)
    paths = [item.csv_path for item in batch.succeeded]
    assert len(set(paths)) == len(paths) == 3


def test_summary_and_keys(folder):
    batch = analyze_folder(folder, units="mm", output_units="mm", keys=["volume", "n_faces"],
                           summary=True, recursive=True)
    table = rows(batch.summary_path)
    assert table[0] == ["source_file", "volume [mm^3]", "n_faces", "form_class [angelidakis]",
                        "reader", "warnings"]
    assert [row[0] for row in table[1:]] == ["a_particle.STL", "b_particle.stl", "sub/c_particle.stl"]
    assert float(table[1][1]) == pytest.approx(batch.succeeded[0].result.values["volume"])
    assert all(row[4:] == ["builtin-stl", ""] for row in table[1:])
    assert [row[0] for row in rows(batch.succeeded[0].csv_path)[1:]] == [
        "source_file", "reader", "input_units", "output_units", "axes_method", "cavities",
        "pyshape_version", "form_classification", "form_class", "volume", "n_faces"]


def test_unknown_key_fails_each_file(folder):
    batch = analyze_folder(folder, keys=["invalid"])
    assert not batch.succeeded
    assert all("Unknown metric" in item.error for item in batch.items if item.path.name != "broken.stl")


@pytest.mark.parametrize("kwargs", [{"units": "km"}, {"axes": "feret"}, {"output_units": "km"},
                                    {"workers": 0}, {"workers": 1.5}, {"workers": True},
                                    {"decimate": 3}, {"decimate": -1}])
def test_invalid_settings_raise_before_any_file(folder, kwargs):
    with pytest.raises(ValueError):
        analyze_folder(folder, **kwargs)
    assert not list(folder.glob("*.csv"))


def test_command_line(folder, capsys):
    assert main([str(folder), "--units", "mm", "--summary"]) == 1  # broken.stl fails
    out = capsys.readouterr().out
    assert "[1/3] a_particle.STL -> a_particle.csv" in out
    assert "broken.stl FAILED" in out
    assert "Done: 2 analysed, 1 failed." in out
    assert (folder / SUMMARY_NAME).exists()
    (folder / "broken.stl").unlink()
    assert main([str(folder)]) == 0


@pytest.mark.parametrize("option, particles, summary", [
    ([], False, True), (["--csv", "particles"], True, False), (["--csv", "both"], True, True),
    (["--summary"], True, True),
])
def test_command_line_output_choice_and_settings_file(folder, option, particles, summary):
    from pyshape.batch import SETTINGS_NAME

    main([str(folder), "--axes", "min_volume", "--recursive", *option])  # one file is broken
    per_particle = [p for p in folder.rglob("*.csv") if p.name != SUMMARY_NAME]
    assert bool(per_particle) == particles
    assert (folder / SUMMARY_NAME).exists() == summary
    settings = (folder / SETTINGS_NAME).read_text(encoding="utf-8")
    assert settings.startswith("pySHAPE ") and "principal dimensions (S, I, L): min_volume" in settings
    assert f"summary: {'yes' if summary else 'no'}" in settings


def test_command_line_classification(folder):
    main([str(folder), "--classification", "zingg"])  # one file of the folder is broken
    header = next(csv.reader(open(folder / SUMMARY_NAME, encoding="utf-8")))
    assert "form_class [zingg]" in header
    assert "form classes (Zingg diagram): zingg" in (folder / "pyshape_settings.txt").read_text(encoding="utf-8")


def test_unknown_classification_is_refused_before_any_file(folder):
    with pytest.raises(ValueError, match="classification 'sneed'"):
        analyze_folder(folder, classification="sneed", summary=True)
    assert not (folder / SUMMARY_NAME).exists() and not (folder / "pyshape_settings.txt").exists()


def test_several_processes_give_the_same_results_and_files(folder, tmp_path_factory):
    """workers > 1: same results, order, errors and CSV files as one process."""
    from pyshape.batch import SETTINGS_NAME

    other = tmp_path_factory.mktemp("parallel")
    shutil.copytree(folder, other, dirs_exist_ok=True)
    one = analyze_folder(folder, recursive=True, summary=True, suffix="_r")
    seen = []
    many = analyze_folder(other, recursive=True, summary=True, suffix="_r", workers=3,
                          progress=lambda done, total, item: seen.append((done, total)))
    assert seen == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert [i.path.relative_to(other) for i in many.items] ==         [i.path.relative_to(folder) for i in one.items]
    for a, b in zip(one.items, many.items):
        assert a.error == b.error
        if a.ok:
            assert a.result.values == b.result.values
            assert a.csv_path.read_text(encoding="utf-8") == b.csv_path.read_text(encoding="utf-8")
    assert "broken.stl" in str(many.failed[0].path)
    assert (folder / SUMMARY_NAME).read_text(encoding="utf-8") ==         (other / SUMMARY_NAME).read_text(encoding="utf-8")
    assert "processes: 3" in (other / SETTINGS_NAME).read_text(encoding="utf-8")


def test_command_line_workers(folder, capsys):
    assert main([str(folder), "--workers", "2"]) == 1  # broken.stl fails
    out = capsys.readouterr().out
    assert "[1/3] a_particle.STL" in out and "Done: 2 analysed, 1 failed." in out


def test_decimate_reduces_dense_meshes_and_is_recorded(tmp_path):
    from pyshape.batch import SETTINGS_NAME
    from pyshape.io import write_stl

    from test_simplify import _bumpy

    nodes, faces = _bumpy(4)  # 5120 faces
    write_stl(tmp_path / "dense.stl", nodes, faces)
    assert main([str(tmp_path), "--decimate", "600", "--csv", "both", "--workers", "1"]) == 0
    result = analyze_folder(tmp_path, decimate=600, write_csv=False).items[0].result
    assert result.decimated_from == 5120 and result.values["n_faces"] <= 600
    assert result.decimation_kept == ["volume", "centroid", "inertia"]
    settings = (tmp_path / SETTINGS_NAME).read_text(encoding="utf-8")
    assert "reduction of the mesh: to 600 faces" in settings
    assert "decimation" in (tmp_path / "dense.csv").read_text(encoding="utf-8")
