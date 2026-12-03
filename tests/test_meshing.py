"""Smoothing and meshing options for voxel meshes (issue #44)."""
import numpy as np
import pytest

from pyshape import analyze_folder, analyze_mesh, taubin_smooth
from pyshape.analysis import check_smoothing

pytest.importorskip("skimage")
from test_voxel import CLASSES, scan  # noqa: E402

from pyshape import analyze_labels, mesh_grey, mesh_label, segment_volume  # noqa: E402
from pyshape.voxel import main as voxel_main, meshing_description  # noqa: E402


def _ball(radius, supersample=1, offset=(0.3, 0.1, 0.4)):
    """Fraction of each voxel inside a sphere (centres only when supersample=1)."""
    n = int(2 * radius) + 6
    s = supersample
    z, y, x = (np.indices((n * s,) * 3) + 0.5) / s
    centre = n / 2 + np.asarray(offset)
    inside = ((z - centre[0]) ** 2 + (y - centre[1]) ** 2 + (x - centre[2]) ** 2 <= radius ** 2)
    return inside.reshape(n, s, n, s, n, s).mean(axis=(1, 3, 5))


def _errors(mesh, radius, **options):
    values = analyze_mesh(*mesh, **options).values
    return (values["volume"] / (4 / 3 * np.pi * radius ** 3) - 1,
            values["surface_area"] / (4 * np.pi * radius ** 2) - 1)


def test_taubin_removes_the_terracing_and_keeps_the_volume():
    mesh = mesh_label(_ball(12) > 0.5, 1.0)
    volume, area = _errors(mesh, 12)
    assert area > 0.06  # terraced
    volume, area = _errors(mesh, 12, smoothing=20)
    assert abs(area) < 0.015 and abs(volume) < 0.01


def test_taubin_smooth_details():
    nodes = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1.0]])
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    same = taubin_smooth(nodes, faces, 0)
    assert np.array_equal(same, nodes) and same is not nodes
    moved = taubin_smooth(nodes, faces, 3)
    assert not np.allclose(moved, nodes)
    # Open surface: the vertices of the boundary stay where they are.
    open_faces = faces[:2]
    kept = taubin_smooth(nodes, open_faces, 5)
    boundary = [0, 1, 2, 3]  # every vertex of two triangles is on the boundary here
    assert np.allclose(kept[boundary], nodes[boundary])
    with pytest.raises(ValueError):
        taubin_smooth(nodes, faces, -1)
    with pytest.raises(ValueError):
        taubin_smooth(nodes, faces, 2, lam=0.6, mu=-0.5)


@pytest.mark.parametrize("bad", [-1, 1.5, True, "3", 1001])
def test_smoothing_must_be_a_count(bad):
    with pytest.raises(ValueError, match="Taubin passes"):
        check_smoothing(bad)


def test_smoothing_is_recorded(tmp_path):
    mesh = mesh_label(_ball(6) > 0.5, 1.0)
    result = analyze_mesh(*mesh, smoothing=4)
    assert result.smoothing == 4 and result.to_dict()["smoothing"] == 4
    assert 'smoothing,"Taubin, 4 passes",' in result.to_csv().splitlines()
    assert analyze_mesh(*mesh).smoothing == 0
    assert "smoothing" not in analyze_mesh(*mesh).to_csv()
    from pyshape import write_stl

    write_stl(tmp_path / "ball.stl", *mesh)
    batch = analyze_folder(tmp_path, smoothing=4, write_csv=False, summary=True)
    assert batch.items[0].result.smoothing == 4
    assert "smoothing of the mesh: Taubin, 4 passes" in (tmp_path / "pyshape_settings.txt").read_text()


def test_blur_and_grey_meshing_of_a_sphere():
    radius = 10
    mask_volume, mask_area = _errors(mesh_label(_ball(radius) > 0.5, 1.0), radius)
    blur_volume, blur_area = _errors(mesh_label(_ball(radius) > 0.5, 1.0, blur=0.7), radius)
    grey_volume, grey_area = _errors(mesh_grey(_ball(radius, 4), 0.5, 1.0), radius)
    assert mask_area > 0.06
    assert abs(blur_area) < 0.03 and blur_volume < 0  # less terraced, a little smaller
    assert abs(grey_area) < 0.01 and abs(grey_volume) < 0.01
    with pytest.raises(ValueError, match="blur"):
        mesh_label(_ball(4) > 0.5, 1.0, blur=-1)
    with pytest.raises(ValueError, match="shape"):
        mesh_grey(_ball(4), 0.5, 1.0, allowed=np.ones((2, 2, 2), bool))


def test_grey_meshing_follows_labels_at_contacts():
    labels = np.zeros((12, 12, 22), np.uint32)
    labels[2:10, 2:10, 2:11] = 1
    labels[2:10, 2:10, 11:20] = 2
    grey = (labels > 0).astype(float)  # one bright block: only the labels separate the grains
    grains = analyze_labels(labels, 1.0, meshing="grey", scan=grey, grey_settings={"threshold": 0.5})
    masks = analyze_labels(labels, 1.0)
    for g, m in zip(grains, masks):
        assert g.result.values["volume"] == pytest.approx(m.result.values["volume"], rel=1e-6)
        assert g.result.source_details["meshing"] == meshing_description("grey")


def test_meshing_options_on_a_segmented_scan():
    volume = scan()
    seg = segment_volume(volume, CLASSES, smooth_sigma=1.0, min_region=27, split="watershed",
                         h=2, min_voxels=50)
    mask = sorted(g.result.values["sphericity_wadell"] for g in analyze_labels(seg, 1.0))
    grey = analyze_labels(seg, 1.0, meshing="grey", scan=volume)
    blur = analyze_labels(seg, 1.0, meshing="blur", blur_sigma=0.7)
    smooth = analyze_labels(seg, 1.0, smoothing=20)
    assert max(mask) < 0.94
    for grains in (grey, blur, smooth):
        assert min(g.result.values["sphericity_wadell"] for g in grains) > 0.98
    radii = sorted((3 * g.result.values["volume"] / (4 * np.pi)) ** (1 / 3) for g in grey)
    assert radii == pytest.approx([13, 14, 15], abs=0.2)
    assert smooth[0].result.smoothing == 20
    # The scan may be given as a function of a box of the labels.
    read = analyze_labels(seg, 1.0, meshing="grey", scan=lambda box: volume[box])
    assert [g.result.values["volume"] for g in read] == [g.result.values["volume"] for g in grey]


def test_meshing_errors():
    labels = np.zeros((6, 6, 6), np.uint32)
    labels[1:5, 1:5, 1:5] = 1
    with pytest.raises(ValueError, match="needs the greyscale scan"):
        analyze_labels(labels, 1.0, meshing="grey", grey_settings={"threshold": 1})
    with pytest.raises(ValueError, match="grey level"):
        analyze_labels(labels, 1.0, meshing="grey", scan=labels.astype(float))
    with pytest.raises(ValueError, match="shape of the labels"):
        analyze_labels(labels, 1.0, meshing="grey", scan=np.zeros((2, 2, 2)),
                       grey_settings={"threshold": 1})
    with pytest.raises(ValueError, match="Unknown meshing"):
        analyze_labels(labels, 1.0, meshing="smooth")
    with pytest.raises(ValueError, match="blur_sigma"):
        analyze_labels(labels, 1.0, meshing="blur", blur_sigma=0)


def test_command_line_meshing(tmp_path):
    volume = scan().astype(np.uint16)
    path = tmp_path / "scan.npy"
    np.save(path, volume)
    with pytest.raises(SystemExit):
        voxel_main([str(path), "--voxel-size", "1", "--meshing", "grey"])  # needs --class
    out = tmp_path / "out"
    code = voxel_main([str(path), "--voxel-size", "1", "--class", "light:200:450",
                       "--class", "heavy:451:800", "--ignore", "oxide:801:max",
                       "--ignore", "wall:140:199", "--h", "2", "--min-voxels", "50",
                       "--meshing", "grey", "--smoothing", "5", "--workers", "1",
                       "--out", str(out)])
    assert code == 0
    settings = (out / "pyshape_settings.txt").read_text(encoding="utf-8")
    assert "meshing: marching cubes (Lewiner) of the grey values" in settings
    assert "smoothing of the mesh: Taubin, 5 passes" in settings
    summary = (out / "pyshape_summary.csv").read_text(encoding="utf-8")
    assert summary.count("\n") == 4  # header and three grains


def test_grey_values_exactly_at_the_level_leave_no_holes():
    # Integer grey values equal to an integer level: without care, marching cubes drops
    # the zero-area triangles there and leaves holes in the surface.
    grey = np.zeros((10, 10, 10))
    grey[3:7, 3:7, 3:7] = 200
    grey[2, 4, 4] = grey[5, 2, 5] = 100
    result = analyze_mesh(*mesh_grey(grey, 100, 1.0))
    assert result.values["volume"] is not None and not result.warnings


def test_size_thresholds_come_from_the_validation_study():
    import json
    from pathlib import Path

    from pyshape.voxel import MIN_VOXELS_ACROSS_BY_MESHING

    path = Path(__file__).resolve().parents[1] / "validation" / "results" / "voxel_min_across.json"
    study = json.loads(path.read_text(encoding="utf-8"))
    for meshing, size in MIN_VOXELS_ACROSS_BY_MESHING.items():
        assert study[meshing]["min_voxels_across"] == size, meshing


def test_export_meshes_with_the_meshing_of_the_analysis(tmp_path):
    from pyshape.voxel import export_meshes

    volume = scan()
    seg = segment_volume(volume, CLASSES, smooth_sigma=1.0, min_region=27, split="watershed",
                         h=2, min_voxels=50)
    for meshing, options in (("mask", {}), ("blur", {"blur_sigma": 0.7}),
                             ("grey", {"scan": volume})):
        analyze_labels(seg, 1.0, meshing=meshing, stl_dir=tmp_path / f"analysed_{meshing}",
                       smoothing=5, **options)
        records = export_meshes(seg, 1.0, tmp_path / f"exported_{meshing}", meshing=meshing,
                                **options)
        names = [r["stl"] for r in records if r["stl"]]
        assert len(names) == 3
        for name in names:  # the analysis writes its STL files unsmoothed, as meshed
            assert ((tmp_path / f"exported_{meshing}" / name).read_bytes()
                    == (tmp_path / f"analysed_{meshing}" / name).read_bytes())
    assert ((tmp_path / "exported_grey" / names[0]).read_bytes()
            != (tmp_path / "exported_mask" / names[0]).read_bytes())
    with pytest.raises(ValueError, match="greyscale scan"):
        export_meshes(seg, 1.0, tmp_path / "x", meshing="grey")
    with pytest.raises(ValueError, match="Unknown meshing"):
        export_meshes(seg, 1.0, tmp_path / "x", meshing="smooth")
