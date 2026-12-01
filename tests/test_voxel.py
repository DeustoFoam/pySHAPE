"""Labelled and greyscale 3D images (#1): loading, meshing, segmentation, analysis."""
import json
import math
import os

import numpy as np
import pytest

pytest.importorskip("skimage")
pytest.importorskip("scipy")

from pyshape import (  # noqa: E402
    GreyClass, VolumeSource, analyze_labels, load_geometry, load_labels, mesh_label,
    segment_volume,
)
from pyshape.batch import summary_csv_text  # noqa: E402
from pyshape.voxel import MIN_VOXELS_ACROSS, main  # noqa: E402


def ball(shape, centre, radius):
    z, y, x = np.indices(shape)
    return (x - centre[0]) ** 2 + (y - centre[1]) ** 2 + (z - centre[2]) ** 2 <= radius ** 2


@pytest.fixture
def labels():
    """A sphere (label 1), a 30 x 20 x 10 box (label 4) and a small grain on the border (7)."""
    image = np.zeros((70, 70, 70), dtype=np.uint16)
    image[ball(image.shape, (25, 25, 25), 18)] = 1
    image[50:60, 40:60, 35:65] = 4  # z, y, x
    image[0:4, 64:68, 64:68] = 7
    return image


# --- meshing -------------------------------------------------------------------

def test_mesh_of_a_box_is_closed_outward_and_scaled():
    mask = np.zeros((10, 20, 30), dtype=bool)
    mask[2:8, 5:15, 10:20] = True  # 6 x 10 x 10 voxels (z, y, x)
    nodes, faces = mesh_label(mask, (0.1, 0.2, 0.5), origin=(100, 0, 0))
    lo, hi = nodes.min(axis=0), nodes.max(axis=0)
    np.testing.assert_allclose(hi - lo, [10 * 0.1, 10 * 0.2, 6 * 0.5])  # x, y, z extents
    assert lo[2] == pytest.approx((100 + 2 - 0.5) * 0.5)
    tri = nodes[faces] - nodes.mean(axis=0)
    signed = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    assert signed > 0
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    assert np.all(counts == 2)  # closed and manifold


def test_mask_touching_the_crop_is_still_closed():
    nodes, faces = mesh_label(np.ones((3, 4, 5), dtype=bool), 1.0)
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    assert np.all(np.unique(edges, axis=0, return_counts=True)[1] == 2)


# --- analysis of labels --------------------------------------------------------

def test_analyze_labels(labels):
    grains = {g.label: g for g in analyze_labels(labels, 0.01, units="mm", output_units="mm")}
    assert sorted(grains) == [1, 4, 7]
    sphere = grains[1].result.values
    assert sphere["volume"] == pytest.approx(4 / 3 * np.pi * 0.18 ** 3, rel=0.02)
    # The voxel surface is too large; the sphericity is low by several per cent.
    assert sphere["surface_area"] > 1.03 * 4 * np.pi * 0.18 ** 2
    assert 0.85 < sphere["sphericity_wadell"] < 0.97
    box = grains[4].result.values
    assert (box["axis_S"], box["axis_I"], box["axis_L"]) == pytest.approx((0.1, 0.2, 0.3))
    assert not grains[4].touches_border and grains[7].touches_border
    assert grains[7].voxels_across < MIN_VOXELS_ACROSS
    assert any("image border" in w for w in grains[7].result.warnings)
    assert any("voxels across" in w for w in grains[7].result.warnings)
    details = grains[4].result.source_details
    assert details["label"] == 4 and details["n_voxels"] == 6000 and details["n_parts"] == 1
    rows = grains[4].result.to_csv().splitlines()
    assert rows[1] == "label,4," and "touches_border,no," in rows


def test_anisotropic_voxels(labels):
    box = analyze_labels(labels, (0.01, 0.02, 0.03), label_ids=[4])[0].result.values
    # x: 30 voxels of 0.01, y: 20 of 0.02, z: 10 of 0.03
    assert sorted([box["axis_S"], box["axis_I"], box["axis_L"]]) == pytest.approx([0.3, 0.3, 0.4])


def test_skipping_and_options(labels, tmp_path):
    seen = []
    grains = analyze_labels(labels, 1.0, min_voxels=100, exclude_border=True,
                            stl_dir=tmp_path, progress=lambda d, t, g: seen.append((d, t)))
    by = {g.label: g for g in grains}
    assert by[7].skipped and by[7].result is None
    assert seen[-1] == (3, 3)
    stl = by[4].stl_path
    assert stl.name == "grain_0004.stl"
    geometry = load_geometry(stl)
    assert len(geometry.faces) == by[4].result.values["n_faces"]
    with pytest.raises(ValueError, match="not in the image"):
        analyze_labels(labels, 1.0, label_ids=[5])
    with pytest.raises(ValueError, match="voxel_size"):
        analyze_labels(labels)


def test_export_meshes_writes_the_meshes_the_analysis_uses(labels, tmp_path):
    from pyshape.voxel import export_meshes

    analyze_labels(labels, (1.0, 1.0, 2.0), min_voxels=100, stl_dir=tmp_path / "analysed")
    seen = []
    records = export_meshes(labels, (1.0, 1.0, 2.0), tmp_path / "exported", min_voxels=100,
                            label_classes={4: "sand"}, progress=lambda d, t: seen.append(d))
    assert seen == [1, 2, 3]
    by = {r["label"]: r for r in records}
    assert by[7]["skipped"] and by[7]["stl"] is None
    assert by[4]["class"] == "sand" and by[4]["stl"] == "grain_0004.stl"
    for name in (r["stl"] for r in records if r["stl"]):
        assert ((tmp_path / "exported" / name).read_bytes()
                == (tmp_path / "analysed" / name).read_bytes())
    with pytest.raises(ValueError, match="voxel_size"):
        export_meshes(labels, None, tmp_path)


def test_label_in_two_parts_gets_a_warning():
    image = np.zeros((20, 20, 30), dtype=np.uint8)
    image[5:10, 5:10, 2:8] = 3
    image[5:10, 5:10, 20:26] = 3
    grain = analyze_labels(image, 1.0)[0]
    assert grain.n_parts == 2
    assert any("separate parts" in w for w in grain.result.warnings)


def test_summary_has_the_grain_details(labels):
    results = [g.result for g in analyze_labels(labels, 1.0)]
    header, first = summary_csv_text(results).splitlines()[:2]
    assert header.startswith("source_file,label,voxel_size,meshing,n_voxels,voxels_across,")
    assert first.split(",")[1] == "1"


# --- loading -------------------------------------------------------------------

def test_load_npy_tiff_and_slices(labels, tmp_path):
    tifffile = pytest.importorskip("tifffile")
    np.save(tmp_path / "labels.npy", labels)
    tifffile.imwrite(tmp_path / "stack.tif", labels, resolution=(1 / 0.0062, 1 / 0.0062),
                     resolutionunit="CENTIMETER")
    folder = tmp_path / "slices"
    folder.mkdir()
    for z in range(labels.shape[0]):  # names that sort wrongly as text
        tifffile.imwrite(folder / f"slice_{z}.tif", labels[z])
    for path in (tmp_path / "labels.npy", tmp_path / "stack.tif", folder):
        image = load_labels(path, voxel_size=2.0)
        np.testing.assert_array_equal(image.labels, labels)
        assert image.voxel_size == (2.0, 2.0, 2.0)
    assert load_labels(folder).source_format == "tiff-slices"
    assert load_labels(folder).n_files == 70
    assert any("0.062 mm" in n for n in load_labels(tmp_path / "stack.tif").notes)
    crop = load_labels(folder, crop=(slice(50, 60), None, slice(30, 70))).labels
    np.testing.assert_array_equal(crop, labels[50:60, :, 30:70])
    source = VolumeSource(folder)
    assert source.shape == (70, 70, 70)
    np.testing.assert_array_equal(source.section("y", 50, 2), labels[::2, 50, ::2])
    np.testing.assert_array_equal(source.section("x", 45), labels[:, :, 45])


def test_load_rejects_bad_input(tmp_path):
    tifffile = pytest.importorskip("tifffile")
    rng = np.random.default_rng(0)
    np.save(tmp_path / "grey.npy", rng.integers(1000, 30000, (20, 40, 40), dtype=np.uint16))
    with pytest.raises(ValueError, match="greyscale scan"):
        load_labels(tmp_path / "grey.npy")
    np.save(tmp_path / "float.npy", np.full((4, 4, 4), 1.5))
    with pytest.raises(ValueError, match="integers"):
        load_labels(tmp_path / "float.npy")
    np.save(tmp_path / "negative.npy", np.full((4, 4, 4), -1))
    with pytest.raises(ValueError, match="negative"):
        load_labels(tmp_path / "negative.npy")
    folder = tmp_path / "mixed"
    folder.mkdir()
    tifffile.imwrite(folder / "a_1.tif", np.zeros((5, 5), np.uint8))
    tifffile.imwrite(folder / "a_2.tif", np.zeros((5, 6), np.uint8))
    with pytest.raises(ValueError, match="differ from the first slice"):
        load_labels(folder)
    with pytest.raises(ValueError, match="expected"):
        load_labels(tmp_path / "labels.raw")
    float_labels = np.zeros((4, 4, 4), np.float32)
    float_labels[1:3, 1:3, 1:3] = 2
    np.save(tmp_path / "float_labels.npy", float_labels)
    assert load_labels(tmp_path / "float_labels.npy").labels.dtype.kind == "u"


# --- segmentation of a greyscale scan ------------------------------------------

def scan(noise=15.0, seed=0):
    """Two touching light spheres, a heavy sphere, a dense 'oxide' sphere and a wall."""
    shape = (80, 90, 110)
    grey = np.full(shape, 100.0)
    grey[ball(shape, (25, 30, 40), 15)] = 300
    grey[ball(shape, (52, 30, 40), 14)] = 300      # overlaps the first one
    grey[ball(shape, (55, 65, 40), 13)] = 600      # heavy, apart
    grey[ball(shape, (20, 70, 40), 9)] = 900       # oxide, apart
    grey[ball(shape, (52, 30, 40), 2)] = 2000      # bright inclusion inside a light sphere
    grey[:, :, 100:] = 170                          # container wall, darker than grains
    return grey + np.random.default_rng(seed).normal(0, noise, shape)


CLASSES = [GreyClass("light", 200, 450), GreyClass("heavy", 451, 800),
           GreyClass("oxide", 801, float("inf"), "ignore"), GreyClass("wall", 140, 199, "ignore")]


def test_watershed_separates_touching_grains_and_classes_follow_the_median():
    seg = segment_volume(scan(), CLASSES, smooth_sigma=1.0, min_region=27, split="watershed",
                         h=2, min_voxels=50)
    assert sorted(seg.label_classes.values()) == ["heavy", "light", "light"]
    assert seg.counts["dropped_ignored"] == 1  # the oxide grain
    merged = segment_volume(scan(), CLASSES, smooth_sigma=1.0, min_region=27, split="none",
                            min_voxels=50)
    assert sorted(merged.label_classes.values()) == ["heavy", "light"]  # touching spheres joined
    grains = analyze_labels(seg, 0.01, units="mm", output_units="mm")
    volumes = sorted(g.result.values["volume"] for g in grains)
    # Separated by the watershed, each light sphere keeps about its own volume.
    exact = sorted([4 / 3 * np.pi * 0.13 ** 3, 4 / 3 * np.pi * 0.14 ** 3, 4 / 3 * np.pi * 0.15 ** 3])
    assert volumes == pytest.approx(exact, rel=0.03)
    classes = {g.result.source_details["class"] for g in grains}
    assert classes == {"light", "heavy"}


def test_noise_rule_and_ignored_voxels():
    noisy = scan(noise=40.0, seed=1)
    raw = segment_volume(noisy, CLASSES, split="none")
    smoothed = segment_volume(noisy, CLASSES, smooth_sigma=1.0, split="none")
    seg = segment_volume(noisy, CLASSES, smooth_sigma=1.0, min_region=27, split="none")
    # Noise makes thousands of specks; smoothing and the connectivity rule remove them.
    assert raw.n_grains > 1000 and smoothed.n_grains > seg.n_grains
    assert sorted(seg.label_classes.values()) == ["heavy", "light"]  # touching spheres joined
    assert seg.ignored is not None and seg.ignored[:, :, 105].mean() > 0.9  # the wall
    grains = {g.result.source_details["class"]: g for g in analyze_labels(seg, 1.0) if g.ok}
    assert "light" in grains


def test_distance_map_matches_scipy():
    from scipy import ndimage

    from pyshape.segment import distance_map

    mask = ndimage.gaussian_filter(np.random.default_rng(1).random((30, 40, 50)), 3) > 0.5
    for sampling in (None, (2.0, 1.0, 1.0), (1.0, 1.5, 1.0)):
        expected = ndimage.distance_transform_edt(mask, sampling=sampling).astype(np.float32)
        np.testing.assert_array_equal(distance_map(mask, sampling, chunk=7), expected)


def _same_grains(a, b, min_iou=1.0):
    """Every grain of ``a`` matches one grain of ``b`` (most overlapping) with that IoU."""
    assert len(np.unique(a)) == len(np.unique(b))
    for label in np.unique(a[a > 0]):
        mine = a == label
        theirs = b == np.bincount(b[mine]).argmax()
        assert (mine & theirs).sum() / (mine | theirs).sum() >= min_iou


@pytest.mark.parametrize("core", [(40, 45, 55), (30, 30, 30), (80, 90, 40)])
def test_blocks_give_the_grains_of_one_pass(core):
    kwargs = dict(smooth_sigma=1.0, min_region=27, split="watershed", h=2, min_voxels=50)
    one = segment_volume(scan(), CLASSES, **kwargs)
    blocks = segment_volume(scan(), CLASSES, block_shape=core, **kwargs)
    assert blocks.settings["blocks"]["count"] > 1 and "blocks" not in one.settings
    _same_grains(one.labels, blocks.labels)
    assert sorted(one.label_classes.values()) == sorted(blocks.label_classes.values())
    np.testing.assert_array_equal(one.ignored, blocks.ignored)
    assert blocks.settings["background"] == one.settings["background"]
    assert blocks.counts["duplicates_at_block_seams"] == blocks.counts["cut_by_blocks"] == 0
    assert {k: v for k, v in blocks.counts.items() if k in one.counts} == one.counts


def test_blocks_on_disk_progress_and_cancel(tmp_path):
    from pyshape.segment import SegmentationCancelled, segment_source

    class Slices:  # reads like a VolumeSource and counts what it reads
        def __init__(self, volume):
            self.volume, self.shape, self.read_voxels = volume, volume.shape, 0

        def read(self, crop):
            part = self.volume[crop]
            self.read_voxels += part.size
            return part

    source = Slices(scan())
    files = {}

    def allocate(name, shape, dtype):
        files[name] = np.lib.format.open_memmap(tmp_path / f"{name}.npy", mode="w+",
                                                dtype=dtype, shape=shape)
        return files[name]

    stages = []
    seg = segment_source(source, CLASSES, crop=(slice(5, 75), None, slice(0, 105)),
                         smooth_sigma=1.0, min_region=27, split="watershed", h=2, min_voxels=50,
                         block_shape=(35, 45, 105), allocate=allocate,
                         progress=lambda stage, done, total: stages.append((stage, done, total)))
    assert isinstance(seg.labels, np.memmap) and seg.labels.shape == (70, 90, 105)
    assert sorted(seg.label_classes.values()) == ["heavy", "light", "light"]
    assert ("segmenting", 4, 4) in stages and any(s[0] == "background level" for s in stages)
    assert source.read_voxels > np.prod(seg.labels.shape)  # margins and the background pass
    with pytest.raises(SegmentationCancelled):
        segment_source(source, CLASSES, smooth_sigma=1.0, split="watershed", h=2,
                       block_shape=(40, 45, 55), cancel=lambda: True)


BLOCK_KWARGS = dict(smooth_sigma=1.0, min_region=27, split="watershed", h=2, min_voxels=50)


@pytest.mark.parametrize("core", [(40, 45, 55), (30, 30, 30)])
def test_blocks_in_processes_give_the_labels_of_one_process(core):
    one = segment_volume(scan(), CLASSES, block_shape=core, **BLOCK_KWARGS)
    several = segment_volume(scan(), CLASSES, block_shape=core, workers=3, **BLOCK_KWARGS)
    assert one.settings["blocks"]["processes"] == 1
    assert several.settings["blocks"]["processes"] == 3 and "note" not in several.settings["blocks"]
    np.testing.assert_array_equal(one.labels, several.labels)
    np.testing.assert_array_equal(one.ignored, several.ignored)
    assert one.label_classes == several.label_classes and one.counts == several.counts
    assert one.settings["background"] == several.settings["background"]


def test_grains_cut_by_the_margin_are_repaired_in_their_own_box():
    # A 6-voxel margin is far thinner than the spheres (radius 9 to 15): every grain near a
    # block face reaches its edge and is segmented again in a box of its own.
    one = segment_volume(scan(), CLASSES, **BLOCK_KWARGS)
    thin = segment_volume(scan(), CLASSES, block_shape=(40, 45, 55), margin=6, **BLOCK_KWARGS)
    blocks = thin.settings["blocks"]
    assert blocks["margin"] == 6 and blocks["grains_repaired"] > 0
    assert blocks["widest_repair_margin"] >= 6
    # A grain on a face can be claimed by both blocks: each repairs it, the second copy is
    # recognised and skipped (counted as a duplicate); none is left cut.
    assert thin.counts["cut_by_blocks"] == 0
    assert sorted(thin.label_classes.values()) == sorted(one.label_classes.values())
    _same_grains(one.labels, thin.labels, min_iou=0.98)
    several = segment_volume(scan(), CLASSES, block_shape=(40, 45, 55), margin=6, workers=3,
                             **BLOCK_KWARGS)
    np.testing.assert_array_equal(thin.labels, several.labels)


def test_processes_that_cannot_start(monkeypatch):
    import concurrent.futures

    def refuse(*args, **kwargs):
        raise OSError("no processes here")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", refuse)
    seg = segment_volume(scan(), CLASSES, block_shape=(40, 45, 55), workers=3, **BLOCK_KWARGS)
    assert seg.settings["blocks"]["processes"] == 1
    assert "could not start" in seg.settings["blocks"]["note"]
    assert sorted(seg.label_classes.values()) == ["heavy", "light", "light"]


def _dies_in_a_worker(context, *args):
    """Stands for a worker killed for lack of memory: it exits in a worker process, and
    segments the block in the main process (whatever the start method of the workers:
    fork, forkserver or spawn, where a worker imports this module afresh)."""
    import multiprocessing

    from pyshape import segment

    if multiprocessing.parent_process() is not None:
        os._exit(1)
    return segment._real_owned_grains(context, *args)


def test_blocks_finish_here_when_a_worker_dies(monkeypatch):
    from pyshape import segment

    one = segment_volume(scan(), CLASSES, block_shape=(40, 45, 55), **BLOCK_KWARGS)
    monkeypatch.setattr(segment, "_real_owned_grains", segment._owned_grains, raising=False)
    monkeypatch.setattr(segment, "_owned_grains", _dies_in_a_worker)
    seg = segment_volume(scan(), CLASSES, block_shape=(40, 45, 55), workers=3, **BLOCK_KWARGS)
    assert "stopped" in seg.settings["blocks"]["note"]
    np.testing.assert_array_equal(one.labels, seg.labels)


def test_stop_ends_the_worker_processes():
    import multiprocessing
    import time

    from pyshape.segment import SegmentationCancelled, _ArraySource, segment_source

    asked = iter(range(10_000))
    started = time.monotonic()
    with pytest.raises(SegmentationCancelled):
        segment_source(_ArraySource(scan()), CLASSES, block_shape=(30, 30, 30), workers=3,
                       cancel=lambda: next(asked) > 6, **BLOCK_KWARGS)
    while multiprocessing.active_children() and time.monotonic() - started < 20:
        time.sleep(0.1)
    assert not multiprocessing.active_children()


def test_suggested_workers_balance_memory_margins_and_cores():
    from pyshape.segment import estimate_seconds, plan_blocks, suggest_workers

    # The dry sand scan: 26 GB, a margin of 88 voxels, 406 ns per voxel on one core.
    sand = suggest_workers((1095, 1316, 1316), memory=26 * 1024 ** 3, margin=88,
                           seconds_per_voxel=4.06e-7, max_workers=23)
    assert [o["workers"] for o in sand["options"]] == list(range(1, 24))
    assert sand["seconds_one"] == pytest.approx(16.3 * 60, rel=0.02)
    # The margins of smaller blocks eat most of the gain: 3 to 7 processes take about 9 min,
    # more take longer; the smallest count within 10 % of the fastest is chosen.
    assert 2 <= sand["workers"] <= 7 and sand["seconds"] < sand["seconds_one"] / 1.6
    fastest = min(o["seconds"] for o in sand["options"])
    assert sand["seconds"] <= 1.1 * fastest
    assert all(o["seconds"] > 1.1 * fastest for o in sand["options"] if o["workers"] < sand["workers"])
    assert sand["options"][-1]["seconds"] > 1.5 * fastest  # 23 processes: mostly margins
    extra = [o["extra_work"] for o in sand["options"]]
    assert extra == sorted(extra)  # more processes: smaller blocks, more margins
    # A region that fits many times over stays in one process.
    assert suggest_workers((100, 100, 100), memory=26 * 1024 ** 3, max_workers=23)["workers"] == 1
    # The measured case: 27 blocks of 171³ voxels, 3.4 times faster on 8 processes.
    plan = plan_blocks((512, 512, 512), block_shape=(171, 171, 171), margin=88)
    assert estimate_seconds(plan, 1, 1.0) / estimate_seconds(plan, 8, 1.0) == pytest.approx(3.4, abs=0.1)


def test_automatic_workers(monkeypatch):
    from pyshape import segment

    small = segment_volume(scan(), CLASSES, workers="auto", **BLOCK_KWARGS)
    assert small.settings["parallel"]["processes"] == 1
    assert small.settings["parallel"]["chosen"] == "auto"
    # Pretend the scan is slow and the machine has 3 spare cores: the plan is worked out.
    monkeypatch.setattr(segment, "AUTO_MIN_SECONDS", 0.0)
    monkeypatch.setattr("pyshape.voxel.default_workers", lambda: 3)
    plans = []
    seg = segment.segment_source(segment._ArraySource(scan()), CLASSES, workers="auto",
                                 memory=20e6, on_plan=plans.append, **BLOCK_KWARGS)
    assert len(plans) == 1 and "process" in plans[0]["text"] and plans[0]["blocks"] > 1
    assert plans[0]["seconds_per_voxel"] > 0  # timed on the sample block
    assert seg.settings["parallel"]["processes"] == plans[0]["processes"] <= 3
    assert sorted(seg.label_classes.values()) == ["heavy", "light", "light"]


def test_workers_option():
    import argparse

    from pyshape.voxel import _workers_arg

    assert _workers_arg("auto") == "auto" and _workers_arg("3") == 3
    for bad in ("0", "-2", "many"):
        with pytest.raises(argparse.ArgumentTypeError):
            _workers_arg(bad)


def test_small_specks_and_holes_at_the_limit():
    """Specks and holes of exactly ``min_region`` voxels are kept, with every scikit-image.

    From scikit-image 0.26 on, even the deprecated ``min_size``/``area_threshold`` remove
    parts of exactly that size (as ``max_size`` does), so the boundary is checked here
    directly; before the change in pySHAPE, 0.26 silently dropped them."""
    import warnings

    from pyshape.segment import _without_small_parts

    mask = np.zeros((12, 12, 30), dtype=bool)
    mask[1:3, 1:3, 1:3] = True          # 8 voxels: removed with min_region 9
    mask[1:4, 1:4, 6] = True            # 9 voxels: kept
    mask[5:11, 1:7, 10:20] = True       # a block with two holes
    mask[6:8, 2:4, 12:14] = False       # 8 voxels: filled
    mask[6:9, 3:6, 16] = False          # 9 voxels: kept
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # no deprecation warning from scikit-image
        cleaned = _without_small_parts(mask, 9)
    assert not cleaned[1:3, 1:3, 1:3].any() and cleaned[1:4, 1:4, 6].all()
    assert cleaned[6:8, 2:4, 12:14].all() and not cleaned[6:9, 3:6, 16].any()


def test_block_plan():
    from pyshape.segment import BYTES_PER_VOXEL, plan_blocks

    small = plan_blocks((100, 200, 200), memory=8 * 1024 ** 3)
    assert small["blocks"] == 1 and small["margin"] == 0
    scan_shape = (1095, 1316, 1316)
    plans = [plan_blocks(scan_shape, memory=gb * 1024 ** 3, margin=70) for gb in (4, 8, 16)]
    assert [p["blocks"] for p in plans] == sorted((p["blocks"] for p in plans), reverse=True)
    for gb, plan in zip((4, 8, 16), plans):
        assert math.prod(plan["largest"]) * BYTES_PER_VOXEL["watershed"] <= gb * 1024 ** 3
        assert math.prod(scan_shape) < plan["processed"] < 3 * math.prod(scan_shape)
    with pytest.raises(ValueError, match="memory budget"):
        plan_blocks(scan_shape, memory=10 * 1024 ** 2, margin=70)
def scan8(noise=3.0, smooth=0.0, seed=0):
    """scan() as an 8-bit image: background 40, grains 80 and 140, oxide 200, wall 54."""
    from scipy import ndimage

    grey = 0.2 * scan(noise=0) + 20
    grey = grey + np.random.default_rng(seed).normal(0, noise, grey.shape)
    if smooth:
        grey = ndimage.gaussian_filter(grey, smooth)
    return np.clip(np.round(grey), 0, 255).astype(np.uint8)


CLASSES_8BIT = [GreyClass("light", 60, 110), GreyClass("heavy", 111, 180),
                GreyClass("oxide", 181, float("inf"), "ignore"),
                GreyClass("wall", 48, 59, "ignore")]


@pytest.mark.parametrize("volume", [
    scan8(), scan8(noise=0.5), scan8(noise=3, smooth=1), scan8(noise=1, smooth=1),
    scan().astype(np.uint16), (10 * scan() - 5000).astype(np.int16),
], ids=["uint8", "uint8-low-noise", "uint8-smoothed", "uint8-smoothed-low-noise", "uint16",
        "int16-signed"])
def test_scans_are_not_taken_for_labels(volume, tmp_path):
    # 8-bit scans have few grey values: smooth or little noisy, their neighbouring voxels
    # are often equal, but each grey value is scattered over many specks.
    from pyshape.voxel import _check_not_greyscale

    with pytest.raises(ValueError, match="greyscale scan"):
        _check_not_greyscale(volume, "scan")
    with pytest.raises(ValueError, match="greyscale scan"):  # as /open probes it
        _check_not_greyscale(np.repeat(volume[40:41], 2, axis=0), "probe")
    np.save(tmp_path / "scan.npy", volume)
    with pytest.raises(ValueError, match="greyscale scan|negative"):
        load_labels(tmp_path / "scan.npy")


def test_label_images_of_any_type_are_accepted(labels):
    from pyshape.voxel import _check_not_greyscale

    rng = np.random.default_rng(3)
    packed = np.zeros((40, 120, 120), np.uint16)  # many grains per slice
    for label in range(1, 200):
        centre = rng.uniform([0, 0, 0], [120, 120, 40])
        packed[ball(packed.shape, centre, rng.uniform(4, 10)) & (packed == 0)] = label
    for image in (labels, labels.astype(np.uint8), packed, packed.astype(np.uint32),
                  (packed % 250 + 1) * (packed > 0).astype(np.uint8),
                  (packed > 0).astype(np.uint8) * 255):  # a binary mask stays one label
        _check_not_greyscale(image, "labels")


def test_segmentation_of_an_8bit_scan():
    for smooth in (1.0, 0.0):  # with smoothing (float) and on the 8-bit values themselves
        seg = segment_volume(scan8(), CLASSES_8BIT, smooth_sigma=smooth, min_region=27,
                             split="watershed", h=2, min_voxels=50)
        assert sorted(seg.label_classes.values()) == ["heavy", "light", "light"]
        assert seg.counts["dropped_ignored"] == 1 and seg.ignored[:, :, 105].mean() > 0.8


def test_class_validation():
    with pytest.raises(ValueError, match="overlap"):
        segment_volume(np.zeros((5, 5, 5)), [GreyClass("a", 0, 10), GreyClass("b", 5, 20)])
    with pytest.raises(ValueError, match="particle class"):
        segment_volume(np.zeros((5, 5, 5)), [GreyClass("a", 0, 10, "ignore")])
    with pytest.raises(ValueError, match="unique"):
        segment_volume(np.zeros((5, 5, 5)), [GreyClass("a", 0, 1), GreyClass("a", 2, 3)])
    with pytest.raises(ValueError, match="role"):
        GreyClass("a", 0, 1, "maybe")


# --- command line --------------------------------------------------------------

def test_command_line_labels_and_scan(labels, tmp_path):
    np.save(tmp_path / "labels.npy", labels)
    out = tmp_path / "out"
    assert main([str(tmp_path / "labels.npy"), "--voxel-size", "10", "--units", "um",
                 "--output-units", "um", "--summary", "--export-stl", "--out", str(out)]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert {"grain_0001.csv", "grain_0004.stl", "pyshape_summary.csv",
            "pyshape_voxel_report.json"} <= set(names)
    report = json.loads((out / "pyshape_voxel_report.json").read_text(encoding="utf-8"))
    assert [g["label"] for g in report["grains"]] == [1, 4, 7]
    assert report["voxel_size"] == [10.0, 10.0, 10.0]

    np.save(tmp_path / "scan.npy", scan().astype(np.float32))
    out = tmp_path / "scan_out"
    assert main([str(tmp_path / "scan.npy"), "--voxel-size", "1", "--class", "light:200:450",
                 "--class", "heavy:451:800", "--ignore", "oxide:801:max", "--h", "2",
                 "--min-voxels", "50", "--save-labels", "--summary", "--out", str(out)]) == 0
    summary = (out / "pyshape_summary.csv").read_text(encoding="utf-8").splitlines()
    assert summary[0].startswith("source_file,label,class,")
    assert len(summary) == 4
    assert np.load(out / "labels.npy").max() == 3


def test_command_line_8bit_scan(tmp_path, capsys):
    tifffile = pytest.importorskip("tifffile")
    volume = scan8(noise=1, smooth=1)
    folder = tmp_path / "slices"
    folder.mkdir()
    for z in range(volume.shape[0]):
        tifffile.imwrite(folder / f"slice_{z}.tif", volume[z])
    out = tmp_path / "out"
    assert main([str(folder), "--voxel-size", "6", "--units", "um", "--class", "light:60:110",
                 "--class", "heavy:111:180", "--ignore", "oxide:181:max", "--ignore",
                 "wall:48:59", "--smooth", "0", "--h", "2", "--min-voxels", "50", "--summary",
                 "--out", str(out)]) == 0
    summary = (out / "pyshape_summary.csv").read_text(encoding="utf-8").splitlines()
    assert sorted(row.split(",")[2] for row in summary[1:]) == ["heavy", "light", "light"]
    with pytest.raises(SystemExit):  # without classes it would be read as labels
        main([str(folder), "--voxel-size", "6", "--out", str(tmp_path / "labels_out")])
    assert "looks like a greyscale scan" in capsys.readouterr().err


seen = []


def test_parallel_analysis_gives_the_same_results():
    labels = np.zeros((20, 40, 60), dtype=np.uint16)  # 12 grains: enough for a pool of 2
    for i in range(12):
        z, y, x = 3 + (i % 2) * 9, 3 + (i // 2 % 3) * 12, 3 + (i // 6) * 25
        labels[z:z + 6 + i % 3, y:y + 8, x:x + 10 + i] = i + 1
    one = analyze_labels(labels, (1.0, 1.0, 2.0), axes="min_volume")
    many = analyze_labels(labels, (1.0, 1.0, 2.0), axes="min_volume", workers=2,
                          progress=lambda done, total, grain: seen.append(done))
    assert [g.label for g in one] == [g.label for g in many]
    for a, b in zip(one, many):
        assert (a.result is None) == (b.result is None) and a.skipped == b.skipped
        if a.result is not None:
            assert a.result.values == b.result.values and a.result.warnings == b.result.warnings
    assert seen == list(range(1, 13)) and all(g.ok for g in many)


def test_lean_watershed_matches_scikit_image():
    from scipy import ndimage
    from skimage import morphology, segmentation

    from pyshape.segment import _watershed, distance_map

    grey = ndimage.gaussian_filter(np.random.default_rng(3).random((40, 50, 60)), 2.5)
    foreground = grey > np.percentile(grey, 45)
    distance = distance_map(foreground, (1.5, 1.0, 1.0))
    step = (slice(1, None, 2), slice(0, None, 2), slice(1, None, 2))
    coarse, _ = ndimage.label(morphology.h_maxima(distance[step], 1.0), structure=np.ones((3, 3, 3)))
    markers = np.zeros(distance.shape, dtype=np.int32)
    markers[step] = coarse
    expected = segmentation.watershed(-distance, markers, mask=foreground)
    regions = _watershed(distance, foreground, coarse, step)
    assert regions is not None and coarse.max() > 5
    np.testing.assert_array_equal(regions, expected)
