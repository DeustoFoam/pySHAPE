"""Batch analysis of every particle file in a folder; no GUI or server is needed.

By default each particle gets its own CSV next to the input file, with the
same base name (``particle_01.stl`` -> ``particle_01.csv``). A file that
fails to load or analyse is reported and skipped; the rest of the batch runs.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Callable, Iterable, Optional

from .analysis import AXES_LABELS, CAVITY_MODES, OUTPUT_UNITS, UNIT_SCALES, AnalysisResult, analyze_file, check_decimate, check_smoothing, unit_label
from .export import make_export_path
from .form import check_classification
from .io import SUPPORTED_EXTENSIONS

SUMMARY_NAME = "pyshape_summary.csv"
SETTINGS_NAME = "pyshape_settings.txt"
#: What the batch commands write: the summary (one row per particle), one CSV per
#: particle, or both.
CSV_CHOICES = ("summary", "particles", "both")


def settings_text(title: str, sections: dict[str, dict[str, object]]) -> str:
    """Readable record of how results were made (``pyshape_settings.txt``): a title
    line with the pySHAPE version and the date, then ``Section`` / ``  key: value``."""
    from datetime import datetime

    from . import __version__

    def value(v):
        if isinstance(v, bool):
            return "yes" if v else "no"
        if isinstance(v, float):
            return f"{v:.6g}"
        return "-" if v is None or v == "" else str(v)

    lines = [f"pySHAPE {__version__}, {title}, {datetime.now().isoformat(timespec='seconds')}", ""]
    for name, entries in sections.items():
        lines.append(name)
        lines.extend(f"  {key}: {value(v)}" for key, v in entries.items())
        lines.append("")
    return "\n".join(lines)


def analysis_settings(*, units: str, output_units: str, axes: str, cavities: str,
                      convex_hull: bool, keys=None,
                      classification: str = "angelidakis",
                      smoothing: int = 0, decimate: int = 0) -> dict[str, object]:
    """The ``Analysis`` section of a settings file."""
    from .form import FORM_CLASSIFICATIONS

    return {"input units": units, "output units": output_units,
            "principal dimensions (S, I, L)": axes, "pores (cavities)": cavities,
            "convex hull analysed instead": convex_hull,
            "smoothing of the mesh": f"Taubin, {smoothing} passes" if smoothing else "none",
            "reduction of the mesh": (f"to {decimate} faces (quadric edge collapse; volume, "
                                      f"centroid and inertia kept)" if decimate else "none"),
            "form classes (Zingg diagram)": f"{classification}: "
                                            f"{FORM_CLASSIFICATIONS[classification]}",
            "results in the CSV files": "standard selection" if keys is None else ", ".join(keys)}


@dataclass
class BatchItem:
    """Outcome for one input file: a result and CSV path, or an error.

    Attributes
    ----------
    path : Path
        The input file.
    result : AnalysisResult or None
        Its analysis, or None if it failed.
    csv_path : Path or None
        The CSV file written for it, if any.
    error : str or None
        Why the file failed (None if it succeeded; see ``ok``).
    """

    path: Path
    result: Optional[AnalysisResult] = None
    csv_path: Optional[Path] = None
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class BatchResult:
    """All batch outcomes, in processing order, plus the summary CSV path if written.

    Attributes
    ----------
    folder : Path
        The folder that was analysed.
    items : list of BatchItem
        One per file, in processing order; ``succeeded`` and ``failed`` split them.
    summary_path : Path or None
        ``pyshape_summary.csv``, if written.
    """

    folder: Path
    items: list[BatchItem] = field(default_factory=list)
    summary_path: Optional[Path] = None

    @property
    def succeeded(self) -> list[BatchItem]:
        return [item for item in self.items if item.ok]

    @property
    def failed(self) -> list[BatchItem]:
        return [item for item in self.items if not item.ok]


def find_particle_files(folder: str | Path, *, recursive: bool = False) -> list[Path]:
    """Supported mesh files in ``folder`` (and subfolders if ``recursive``), sorted.

    Parameters
    ----------
    folder : str or Path
        The folder to search.
    recursive : bool, default False
        Also search subfolders.

    Returns
    -------
    list of Path
        The files with a supported extension, sorted.

    Raises
    ------
    NotADirectoryError
        If ``folder`` is not a folder.
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder not found: {folder}")
    candidates = folder.rglob("*") if recursive else folder.iterdir()
    return sorted(
        (p for p in candidates if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS),
        key=lambda p: (p.relative_to(folder).parts[:-1], p.name.lower()),
    )


def _detail_text(value) -> str:
    return "" if value is None else "yes" if value is True else "no" if value is False else str(value)


def summary_csv_text(
    results: Iterable[AnalysisResult],
    keys: Optional[Iterable[str]] = None,
    names: Optional[Iterable[str]] = None,
) -> str:
    """One row per particle and one column per metric, with units in the header.

    Columns are ``keys`` or, by default, every default-selected metric of the
    first result, followed by ``reader`` and ``warnings`` (joined by ``" | "``).
    Unavailable values are left empty. ``names`` replaces the ``source_file``
    column (default: each result's ``source_name``). The keys of the results'
    ``source_details`` (e.g. ``label`` and ``class`` of the grains of a
    labelled image), if any, become columns after ``source_file``.
    """
    results = list(results)
    names = [r.source_name or "" for r in results] if names is None else list(names)
    if len(names) != len(results):
        raise ValueError("names must match results")
    if not results:
        raise ValueError("No results to summarise")
    first = results[0]
    if keys is None:
        keys = [m.key for m in first.metrics if m.default_selected]
    keys = list(keys)
    known = {m.key for m in first.metrics}
    for key in keys:
        if key not in known:
            raise ValueError(f"Unknown metric: {key}")
    details: list[str] = []
    for result in results:
        details += [k for k in result.source_details if k not in details]
    header = ["source_file", *details]
    for key in keys:
        unit = unit_label(key, first.input_units, ascii=True, output_units=first.output_units)
        header.append(f"{key} [{unit}]" if unit else key)
    header += [f"form_class [{first.form_classification}]", "reader", "warnings"]
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(header)
    for name, result in zip(names, results):
        values = result.values
        writer.writerow(
            [name]
            + [_detail_text(result.source_details.get(k)) for k in details]
            + ["" if values.get(key) is None else values[key] for key in keys]
            + [result.form_class or "", result.reader or "", " | ".join(result.warnings)]
        )
    return stream.getvalue()


def _default_workers() -> int:
    from .voxel import default_workers  # NumPy only; scikit-image is imported when used

    return default_workers()


class _FileFailed(Exception):
    """The analysis of one file failed; the message is the recorded error."""


def _analyse_one(path: Path, options: dict) -> tuple[Optional[AnalysisResult], Optional[str]]:
    """Result of one file, or its error as text (run in a worker process when there are several)."""
    try:
        return analyze_file(path, **options), None
    except Exception as exc:  # one bad file must not stop the batch
        return None, f"{type(exc).__name__}: {exc}"


def _analysed(files: list[Path], options: dict, workers: int):
    """``(path, (result, error))`` for each file, in the order of ``files``."""
    workers = min(workers, len(files))
    if workers <= 1:
        for path in files:
            yield path, _analyse_one(path, options)
        return
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool

    executor = ProcessPoolExecutor(max_workers=workers)
    broken = False
    try:
        futures = [executor.submit(_analyse_one, path, options) for path in files]
        for path, future in zip(files, futures):
            if not broken:
                try:
                    yield path, future.result()
                    continue
                except BrokenProcessPool:  # the processes could not start or died
                    broken = True
                    import warnings

                    warnings.warn("the worker processes stopped; the remaining files are "
                                  "analysed one after another in this process (on Windows "
                                  "and macOS, call analyze_folder under "
                                  "if __name__ == '__main__':)", RuntimeWarning, stacklevel=3)
            yield path, _analyse_one(path, options)
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


def analyze_folder(
    folder: str | Path,
    *,
    units: str = "as-is",
    axes: str = "pca",
    output_units: str = "m",
    keys: Optional[Iterable[str]] = None,
    suffix: str = "",
    write_csv: bool = True,
    avoid_overwrite: bool = False,
    recursive: bool = False,
    summary: bool = False,
    progress: Optional[Callable[[int, int, BatchItem], None]] = None,
    strict_stl: bool = False,
    cavities: str = "fill",
    convex_hull: bool = False,
    classification: str = "angelidakis",
    smoothing: int = 0,
    workers: int = 1,
    decimate: int = 0,
) -> BatchResult:
    """Analyse every supported particle file in ``folder``.

    Per-file errors are recorded in the returned items, not raised; warnings
    (e.g. an STL file read by the trimesh fallback) are in each item's
    ``result.warnings``. Inputs that share a stem (``a.stl`` and ``a.obj``)
    never overwrite each other's CSV.

    Parameters
    ----------
    folder : str or Path
        The folder with the particle files (see :func:`find_particle_files`).
    units, axes, output_units, strict_stl, cavities, convex_hull, classification, smoothing, decimate
        As in :func:`pyshape.analyze_file`; they apply to every file.
    keys : iterable of str, optional
        Results to write in the CSV files, as in :meth:`AnalysisResult.to_csv`
        (default: the standard selection).
    suffix : str, default ""
        Added to the stem of each CSV file: ``<stem><suffix>.csv``.
    write_csv : bool, default True
        Write each result next to its input as ``<stem><suffix>.csv``.
    avoid_overwrite : bool, default False
        Keep existing CSV files and append ``_1``, ``_2``, ... instead.
    recursive : bool, default False
        Also analyse the files in subfolders.
    summary : bool, default False
        Also write ``pyshape_summary.csv`` (one row per particle) in ``folder``.
    progress : callable, optional
        ``progress(done, total, item)`` is called after each file.
    workers : int, default 1
        If > 1, analyse that many files at the same time, in separate processes
        (see :func:`pyshape.voxel.default_workers` for all the cores but one);
        the results, their order and the files written are the same as with one
        process. On Windows and macOS, a script that uses it must call it under
        ``if __name__ == "__main__":``, because the processes import the script.

    Returns
    -------
    BatchResult
        One :class:`BatchItem` per file, in processing order, and the path of the
        summary CSV if written.

    Raises
    ------
    NotADirectoryError
        If ``folder`` is not a folder.
    ValueError
        For an invalid setting (checked before any file is read).
    """
    if units not in UNIT_SCALES:
        raise ValueError(f"Unknown units '{units}'. Choose one of: {', '.join(UNIT_SCALES)}")
    if axes not in AXES_LABELS:
        raise ValueError(f"Unknown axes method '{axes}'. Choose one of: {', '.join(AXES_LABELS)}")
    if cavities not in CAVITY_MODES:
        raise ValueError(f"Unknown cavities mode '{cavities}'. Choose one of: {', '.join(CAVITY_MODES)}")
    if output_units != "same" and output_units not in OUTPUT_UNITS:
        raise ValueError(
            f"Unknown output units '{output_units}'. Choose same or {', '.join(OUTPUT_UNITS)}"
        )
    check_classification(classification)
    smoothing = check_smoothing(smoothing)
    decimate = check_decimate(decimate)
    keys = None if keys is None else list(keys)
    folder = Path(folder)
    files = find_particle_files(folder, recursive=recursive)
    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
        raise ValueError("workers must be a positive integer")
    batch = BatchResult(folder)
    written: set[Path] = set()
    options = dict(units=units, axes=axes, output_units=output_units, strict_stl=strict_stl,
                   cavities=cavities, convex_hull=convex_hull, classification=classification,
                   smoothing=smoothing, decimate=decimate)
    for index, (path, (result, error)) in enumerate(_analysed(files, options, workers), 1):
        item = BatchItem(path)
        try:
            if error is not None:
                raise _FileFailed(error)
            item.result = result
            if write_csv:
                text = item.result.to_csv(keys)
                target = make_export_path(path, suffix, avoid_overwrite)
                n = 1
                while target in written or (avoid_overwrite and target.exists()):
                    target = path.parent / f"{path.stem}{suffix}_{n}.csv"
                    n += 1
                with target.open("w", encoding="utf-8", newline="") as stream:
                    stream.write(text)
                written.add(target)
                item.csv_path = target
        except _FileFailed as exc:
            item.error = str(exc)
        except Exception as exc:  # one bad file must not stop the batch
            item.error = f"{type(exc).__name__}: {exc}"
        batch.items.append(item)
        if progress is not None:
            progress(index, len(files), item)
    if (write_csv or summary) and batch.items:
        (folder / SETTINGS_NAME).write_text(settings_text("batch analysis", {
            "Files": {"folder": folder, "subfolders": recursive, "files": len(batch.items),
                      "analysed": len(batch.succeeded), "failed": len(batch.failed),
                      "one CSV per particle": write_csv, "summary": bool(summary),
                      "processes": min(workers, max(1, len(files)))},
            "Analysis": analysis_settings(units=units, output_units=output_units, axes=axes,
                                          cavities=cavities, convex_hull=convex_hull, keys=keys,
                                          classification=classification, smoothing=smoothing,
                                          decimate=decimate),
        }), encoding="utf-8")
    if summary and batch.succeeded:
        batch.summary_path = folder / SUMMARY_NAME
        text = summary_csv_text(
            [item.result for item in batch.succeeded], keys,
            [item.path.relative_to(folder).as_posix() for item in batch.succeeded],
        )
        with batch.summary_path.open("w", encoding="utf-8", newline="") as stream:
            stream.write(text)
    return batch


def main(argv: Optional[list[str]] = None) -> int:
    """Command line: ``pyshape-batch FOLDER [options]``; exit code 1 if any file failed."""
    parser = argparse.ArgumentParser(
        description="Analyse every particle file in a folder: a summary CSV (one row per "
                    "particle), one CSV per particle, or both, and pyshape_settings.txt."
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--units", default="as-is", choices=list(UNIT_SCALES),
                        help="units of the coordinates in the files (default: as-is)")
    parser.add_argument("--output-units", default="m", choices=["same", *OUTPUT_UNITS],
                        help="length unit of the results (default: m; ignored for as-is)")
    parser.add_argument("--axes", default="pca", choices=list(AXES_LABELS),
                        help="principal dimensions S, I, L (default: pca)")
    parser.add_argument("--keys", help="comma-separated metric keys (default: standard selection)")
    parser.add_argument("--suffix", default="", help="appended to each CSV name (default: none)")
    parser.add_argument("--no-overwrite", action="store_true",
                        help="keep existing CSVs and number the new ones")
    parser.add_argument("--recursive", action="store_true", help="include subfolders")
    parser.add_argument("--csv", choices=CSV_CHOICES, default=None,
                        help=f"what to write: summary ({SUMMARY_NAME}, one row per particle; "
                             "default), particles (one CSV next to each file) or both")
    parser.add_argument("--summary", action="store_true",
                        help="the same as --csv both (kept from earlier versions)")
    parser.add_argument("--cavities", default="fill", choices=list(CAVITY_MODES),
                        help="nested closed shells: fill (all solid; default) or keep "
                             "(even-odd rule: a shell inside another is a cavity)")
    parser.add_argument("--convex-hull", action="store_true",
                        help="analyse the convex hull of each particle instead of the "
                             "particle (needs scipy)")
    parser.add_argument("--classification", default="angelidakis",
                        choices=["angelidakis", "zingg"], help="form classes of the Zingg diagram in the CSV files: angelidakis (Angelidakis et al. 2022; default) or zingg (Zingg 1935, 2/3 limits)")
    parser.add_argument("--smoothing", type=int, default=0, metavar="N",
                        help="Taubin smoothing passes applied to each mesh before the analysis, "
                             "e.g. 20 for meshes built from voxel faces (default: 0, none); "
                             "the files are not changed")
    parser.add_argument("--decimate", type=int, default=0, metavar="N",
                        help="reduce each mesh with more than N faces to about N faces before "
                             "the analysis, keeping volume, centroid and inertia (default: 0, "
                             "none); faster for dense smooth meshes, but the surface area then "
                             "depends on N; the files are not changed")
    parser.add_argument("--workers", type=int, default=None, metavar="N",
                        help="files analysed at the same time, in separate processes "
                             "(default: all the cores but one; 1: one after another)")
    parser.add_argument("--strict-stl", action="store_true",
                        help="read STL files only with the built-in parser: a file it "
                             "rejects fails instead of being retried with trimesh")
    args = parser.parse_args(argv)

    def report(done: int, total: int, item: BatchItem) -> None:
        name = item.path.relative_to(args.folder) if item.path.is_relative_to(args.folder) else item.path
        outcome = (f"-> {item.csv_path.name}" if item.ok and item.csv_path else "analysed"
                   if item.ok else f"FAILED: {item.error}")
        print(f"[{done}/{total}] {name} {outcome}", flush=True)
        for text in item.result.warnings if item.result is not None else ():
            print(f"    warning: {text}", flush=True)

    choice = args.csv or ("both" if args.summary else "summary")
    try:
        batch = analyze_folder(
            args.folder, units=args.units, axes=args.axes, output_units=args.output_units,
            keys=None if args.keys is None else args.keys.split(","), suffix=args.suffix,
            avoid_overwrite=args.no_overwrite, recursive=args.recursive,
            write_csv=choice != "summary", summary=choice != "particles", progress=report,
            strict_stl=args.strict_stl,
            cavities=args.cavities, convex_hull=args.convex_hull,
            classification=args.classification, smoothing=args.smoothing,
            decimate=args.decimate, workers=args.workers or _default_workers(),
        )
    except (ValueError, NotADirectoryError) as exc:
        parser.error(str(exc))
    if not batch.items:
        print(f"No supported files ({', '.join(SUPPORTED_EXTENSIONS)}) in {args.folder}")
    else:
        print(f"Done: {len(batch.succeeded)} analysed, {len(batch.failed)} failed.")
    if batch.summary_path is not None:
        print(f"Summary: {batch.summary_path}")
    return 1 if batch.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
