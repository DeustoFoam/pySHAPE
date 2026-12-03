"""Particle analysis as a Python library; UI dependencies are optional."""

__version__ = "0.3.1"

from .analysis import (
	AnalysisResult, Metric, analyze_file, analyze_mesh, compute_metrics, convex_hull_mesh,
)
from .batch import BatchItem, BatchResult, analyze_folder, find_particle_files
from .bounding import (
	AXES_METHODS, OrientedBox, Sphere, aabb_box, min_bounding_sphere, min_sum_edges_box,
	min_surface_area_box, min_volume_box, oriented_box, pca_box,
)
from .ellipsoid import (
    ELLIPSOID_METHODS, Ellipsoid, fitted_ellipsoid, geometric_ellipsoid, inertia_ellipsoid,
)
from .geometry import closed_surface_inertia_tensor, surface_area, volume_centroid_inertia_tensor
from .form import (
	convexity,
	sphericity_wadell,
	sphericity_krumbein,
	surface_orientation_tensor,
	form_functions_1,
	form_functions_2,
	form_parameters_kong_and_fonseca,
	form_parameters_potticary_et_al,
	form_parameters_angelidakis_et_al,
	form_parameters_zingg,
)
from .io import LoadedGeometry, load_geometry, load_stl, write_stl
from .simplify import Simplification, simplify_mesh
from .smoothing import taubin_smooth
from .readers import MeshFileError, point_cloud_surface, tetra_boundary
from .preprocess import CAVITY_MODES, PreparedSolid, prepare_mesh, prepare_solid
from .repair import MeshDiagnosis, RepairReport, diagnose_mesh, repair_mesh
from .roughness import sa, sq, sdq, sku, ssk, roughness_functions
from .segment import GreyClass, Segmentation, SegmentationCancelled, segment_source, segment_volume
from .voxel import (
	GrainResult, LabelImage, VolumeSource, analyze_labels, load_labels, load_scan, mesh_grey, mesh_label,
)

__all__ = [
	"AnalysisResult",
	"Metric",
	"LoadedGeometry",
	"analyze_file",
	"analyze_folder",
	"find_particle_files",
	"BatchItem",
	"BatchResult",
	"analyze_mesh",
	"compute_metrics",
	"convex_hull_mesh",
	"prepare_mesh",
	"prepare_solid",
	"PreparedSolid",
	"CAVITY_MODES",
	"load_geometry",
	"AXES_METHODS",
	"OrientedBox",
	"min_volume_box",
	"min_surface_area_box",
	"min_sum_edges_box",
	"aabb_box",
	"Sphere",
	"min_bounding_sphere",
	"oriented_box",
	"pca_box",
	"ELLIPSOID_METHODS",
	"Ellipsoid",
	"inertia_ellipsoid",
	"fitted_ellipsoid",
	"geometric_ellipsoid",
	"surface_area",
	"volume_centroid_inertia_tensor",
	"closed_surface_inertia_tensor",
	"convexity",
	"sphericity_wadell",
	"sphericity_krumbein",
	"surface_orientation_tensor",
	"form_functions_1",
	"form_functions_2",
	"form_parameters_kong_and_fonseca",
	"form_parameters_potticary_et_al",
	"form_parameters_angelidakis_et_al",
	"form_parameters_zingg",
	"load_stl",
	"MeshFileError",
	"point_cloud_surface",
	"tetra_boundary",
	"simplify_mesh",
	"Simplification",
	"taubin_smooth",
	"write_stl",
	"diagnose_mesh",
	"repair_mesh",
	"MeshDiagnosis",
	"RepairReport",
	"sa",
	"sq",
	"sdq",
	"sku",
	"ssk",
	"roughness_functions",
	"load_labels",
	"analyze_labels",
	"mesh_grey",
	"mesh_label",
	"LabelImage",
	"GrainResult",
	"VolumeSource",
	"GreyClass",
	"Segmentation",
	"segment_volume",
	"segment_source",
	"SegmentationCancelled",
	"load_scan",
]

# Internal helpers that used to be exported. They still work as pyshape.<name>,
# with a DeprecationWarning; import them from their own module instead.
_DEMOTED = {
	"minimal_box": "bounding",
	"match_properties": "simplify",
	"mesh_moments": "simplify",
}


def __getattr__(name):
	module = _DEMOTED.get(name)
	if module is None:
		raise AttributeError(f"module 'pyshape' has no attribute {name!r}")
	import importlib
	import warnings
	warnings.warn(
		f"pyshape.{name} is internal and is no longer exported from pyshape; "
		f"import it from pyshape.{module} instead.",
		DeprecationWarning, stacklevel=2,
	)
	return getattr(importlib.import_module(f"{__name__}.{module}"), name)
