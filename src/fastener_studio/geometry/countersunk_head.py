"""Independent parametric countersunk screw generator."""

from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Any, Mapping
import cadquery as cq
from ..domain.classification import ComponentCategory, DriveType, HeadGeometry, LengthReference, ThreadCoverage
from ..domain.metric_thread import metric_thread_dimensions
from ..domain.resolved import ResolvedFastener
from .errors import CadKernelFailure, InconsistentGeometryDimension, InvalidGeometry, MissingGeometryDimension, UnsupportedComponentGeometry, UnsupportedThreadRepresentation
from .external_body import UNION_OVERLAP_MM, build_external_body, revolve_points
from .options import GeometryOptions, ThreadRepresentation
from .units import micrometres_to_millimetres, millidegrees_to_degrees
from .visual_thread import plan_visual_grooves

COORDINATE_SYSTEM = {"axis":"Z","origin":"centre_of_upper_mounting_plane","upper_mounting_plane":"Z=0","tip":"Z=-nominal_length","direction":"-Z","units":"mm"}
HEX_VERTEX_START_DEG = 30.0

@dataclass(frozen=True, slots=True)
class CountersunkHeadGeometry:
    solid: Any
    metadata: Mapping[str, Any]

def _len(resolved,key,required=True):
    dim=resolved.dimensions.get(key)
    if dim is None or dim.value_um is None:
        if required: raise MissingGeometryDimension(f"Resolved countersunk screw does not provide {key!r}.",field=key,dataset_id=resolved.standard.dataset_id)
        return None
    if dim.kind!="length": raise InconsistentGeometryDimension(f"{key!r} is not a length.",field=key,dataset_id=resolved.standard.dataset_id)
    return micrometres_to_millimetres(dim.value_um)

def _angle(resolved,key):
    dim=resolved.dimensions.get(key)
    if dim is None or dim.value_mdeg is None: raise MissingGeometryDimension(f"Resolved countersunk screw does not provide {key!r}.",field=key,dataset_id=resolved.standard.dataset_id)
    return millidegrees_to_degrees(dim.value_mdeg)

def _hex_points(s):
    r=s/math.sqrt(3.0)
    return [(r*math.cos(math.radians(HEX_VERTEX_START_DEG+60*i)),r*math.sin(math.radians(HEX_VERTEX_START_DEG+60*i))) for i in range(6)]

def build_countersunk_fastener(resolved: ResolvedFastener, options: GeometryOptions|None=None) -> CountersunkHeadGeometry:
    options=options or GeometryOptions()
    if resolved.category is not ComponentCategory.HEADED_FASTENER: raise UnsupportedComponentGeometry("Only headed fasteners are supported.",field="category",dataset_id=resolved.standard.dataset_id)
    if resolved.variant.head not in {HeadGeometry.COUNTERSUNK.value}: raise UnsupportedComponentGeometry("Only flat countersunk heads are supported.",field="variant.head",dataset_id=resolved.standard.dataset_id)
    drive=resolved.variant.drive
    if drive not in {DriveType.SLOTTED.value,DriveType.PHILLIPS.value,DriveType.POZIDRIV.value,DriveType.INTERNAL_HEX.value,DriveType.HEXALOBULAR.value}:
        raise UnsupportedComponentGeometry("Only slotted, generic cross and internal-hex drives are supported.",field="variant.drive",dataset_id=resolved.standard.dataset_id)
    if options.thread_representation not in {ThreadRepresentation.SIMPLIFIED,ThreadRepresentation.VISUAL}:
        raise UnsupportedThreadRepresentation("Only simplified and visual external threads are supported.",field="thread_representation",dataset_id=resolved.standard.dataset_id)
    if resolved.length is None or resolved.length.reference != LengthReference.INCLUDING_HEAD.value:
        raise InconsistentGeometryDimension("Countersunk screws require an including-head length.",field="length.reference",dataset_id=resolved.standard.dataset_id)
    assert resolved.thread is not None
    d=micrometres_to_millimetres(resolved.thread.diameter_um); p=micrometres_to_millimetres(resolved.thread.pitch_um); L=micrometres_to_millimetres(resolved.length.nominal_um)
    Dk=_len(resolved,"head_diameter"); k=_len(resolved,"head_height"); dj=_len(resolved,"head_junction_diameter"); alpha=_angle(resolved,"countersink_angle_deg")
    if min(d,p,L,Dk,k,dj)<=0 or L<=k or Dk<=dj or not (0<alpha<180):
        raise InconsistentGeometryDimension("Countersunk head dimensions are invalid.",field="head_diameter",dataset_id=resolved.standard.dataset_id)
    h_cone=(Dk-dj)/(2*math.tan(math.radians(alpha)/2)); h_rim=k-h_cone
    if h_cone<=0 or h_rim< -1e-9: raise InconsistentGeometryDimension("Countersink angle and head dimensions produce an invalid rim height.",field="head_height",dataset_id=resolved.standard.dataset_id)
    if h_rim < 0:
        h_rim=0.0
    body_len=L-k
    if body_len<=0: raise InconsistentGeometryDimension("Overall length must exceed head height.",field="length",dataset_id=resolved.standard.dataset_id)
    shank=_len(resolved,"shank_diameter",False); trans=_len(resolved,"transition_radius",False); end_len=_len(resolved,"end_chamfer_length",False); angle_dim=resolved.dimensions.get("end_chamfer_angle_deg"); end_angle=millidegrees_to_degrees(angle_dim.value_mdeg) if angle_dim is not None and angle_dim.value_mdeg is not None else None
    if trans is not None:
        raise UnsupportedComponentGeometry("An under-head transition radius is not supported for countersunk heads; use a sharp cone/cylinder junction.",field="transition_radius",dataset_id=resolved.standard.dataset_id)
    if end_angle is None:
        # angle is an angle dimension, not length
        dim=resolved.dimensions.get("end_chamfer_angle_deg"); end_angle=millidegrees_to_degrees(dim.value_mdeg) if dim is not None and dim.value_mdeg is not None else None
    threading=resolved.thread.threaded_length_um
    threaded_len=body_len if resolved.thread.coverage==ThreadCoverage.FULL.value or threading is None else min(body_len,micrometres_to_millimetres(threading))
    partial=resolved.thread.coverage==ThreadCoverage.PARTIAL.value
    visual_plan=None
    if options.thread_representation is ThreadRepresentation.VISUAL:
        visual_start=-body_len+(end_len or 0.0); visual_end=-body_len+threaded_len
        visual_plan=plan_visual_grooves(d,p,visual_start,visual_end)
    try:
        body=build_external_body(diameter_mm=d,length_mm=body_len,threaded_length_mm=threaded_len,shank_diameter_mm=shank,partial=partial,transition_radius_mm=trans,bearing_face_diameter_mm=None,bearing_face_height_mm=None,end_chamfer_length_mm=end_len,end_chamfer_angle_deg=end_angle,radial_envelope_mm=Dk/2,visual_plan=visual_plan)
        head_pts=[(0.0,0.0),(Dk/2,0.0)]
        if h_rim>1e-9: head_pts.append((Dk/2,-h_rim))
        head_pts += [(dj/2,-k),(0.0,-k)]
        head=revolve_points(head_pts)
        shape=head.val().fuse(body.translate((0,0,-k)).val())
        shape=_cut_drive(shape,resolved,drive,k,Dk,dj)
    except (InconsistentGeometryDimension, InvalidGeometry):
        raise
    except Exception as exc:
        raise CadKernelFailure("The CAD kernel failed while constructing the countersunk screw.",dataset_id=resolved.standard.dataset_id,details={"reason":exc.__class__.__name__,"message":str(exc)}) from exc
    solids = shape.Solids()
    if len(solids) == 1:
        shape = solids[0]
    if not shape.isValid() or len(shape.Solids())!=1 or shape.Volume()<=0:
        raise InvalidGeometry("The countersunk generator did not produce one valid solid.",dataset_id=resolved.standard.dataset_id,details={"solid_count":len(shape.Solids()),"valid":shape.isValid()})
    box=shape.BoundingBox()
    box_checks = (("zmin",box.zmin,-L),("zmax",box.zmax,0.0),("ylen",box.ylen,Dk))
    if drive != DriveType.SLOTTED.value:
        box_checks = box_checks + (("xlen",box.xlen,Dk),)
    else:
        box_checks = box_checks + (("xlen_max",box.xlen,Dk),)
    for name,actual,expected in box_checks:
        if name == "xlen_max":
            if actual > expected + 1e-5:
                raise InvalidGeometry("Countersunk slot exceeds the head diameter.",dataset_id=resolved.standard.dataset_id,details={"actual":actual,"expected_max":expected})
        elif abs(actual-expected)>1e-5:
            raise InvalidGeometry(f"Countersunk bounding box check {name!r} failed.",dataset_id=resolved.standard.dataset_id,details={"actual":actual,"expected":expected})
    drive_meta = {}
    if drive == DriveType.SLOTTED.value:
        drive_meta = {"drive_slot_width_mm": _len(resolved,"drive_recess_width"), "drive_slot_length_mm": _len(resolved,"drive_slot_length",False), "drive_recess_depth_mm": _len(resolved,"drive_recess_depth")}
    elif drive in {DriveType.PHILLIPS.value, DriveType.POZIDRIV.value}:
        drive_meta = {"drive_cross_span_mm": _len(resolved,"drive_recess_diameter"), "drive_arm_width_mm": _len(resolved,"drive_arm_width"), "drive_recess_depth_mm": _len(resolved,"drive_recess_depth")}
    else:
        drive_meta = {"drive_recess_across_flats_mm": _len(resolved,"drive_recess_across_flats"), "drive_recess_depth_mm": _len(resolved,"drive_recess_depth"), "socket_entrance_chamfer_diameter_mm": _len(resolved,"socket_entrance_chamfer_diameter",False), "socket_entrance_chamfer_depth_mm": _len(resolved,"socket_entrance_chamfer_depth",False)}
    metric=metric_thread_dimensions(d,p)
    metadata={"generator":"countersunk","units":"mm","coordinate_system":dict(COORDINATE_SYSTEM),"head_form":"countersunk","drive_form":drive, **drive_meta,
      "overall_length_mm":L,"length_convention":"including_head","body_length_mm":body_len,"transition_policy":"sharp_cone_to_body_junction","head_diameter_mm":Dk,"head_height_mm":k,"countersink_angle_deg":alpha,
      "countersink_angle_from_axis_deg":90-alpha/2,"cone_height_mm":h_cone,"rim_height_mm":h_rim,"junction_diameter_mm":dj,
      "thread_representation":options.thread_representation.value,"requested_thread_representation":options.thread_representation.value,"actual_thread_representation":options.thread_representation.value,
      "nominal_major_diameter_mm":d,"pitch_mm":p,"fundamental_height_mm":metric.fundamental_height_mm,"basic_pitch_diameter_mm":metric.basic_pitch_diameter_mm,
      "internal_minor_diameter_mm":metric.internal_minor_diameter_mm,"external_basic_minor_diameter_mm":metric.external_basic_minor_diameter_mm,"external_design_minor_diameter_mm":metric.external_design_minor_diameter_mm,
      "threaded_length_mm":threaded_len,"thread_coverage":resolved.thread.coverage,"non_helical":True,"functional_thread":False,
      "production_supported":resolved.production_supported,"dataset_id":resolved.standard.dataset_id,"standard_designation":resolved.standard.designation,"standard_edition":resolved.standard.edition,"dataset_revision":resolved.standard.dataset_revision,
      "notes":["Synthetic countersunk screw; no ISO/DIN conformity.","Generic cross recess is not a certified Phillips/Pozidriv geometry."]}
    if visual_plan is not None:
        metadata.update({"visual_groove_count":visual_plan.groove_count,"visual_groove_pitch_mm":p,"visual_crest_diameter_mm":d,"visual_root_diameter_mm":visual_plan.parameters.root_diameter_mm,"visual_groove_depth_mm":visual_plan.parameters.depth_mm,"visual_crest_width_mm":visual_plan.parameters.crest_width_mm,"visual_root_width_mm":visual_plan.parameters.root_width_mm,"visual_flank_axial_mm":visual_plan.parameters.flank_axial_mm,"visual_included_flank_angle_deg":60.0,"visual_region_start_mm":visual_plan.region_start_mm,"visual_region_end_mm":visual_plan.region_end_mm,"visual_tail_length_mm":visual_plan.tail_length_mm,"visual_tail_adjusted":visual_plan.tail_adjusted,"visual_max_grooves":400,"visual_profile_policy":"basic_external_flat_root_60deg"})
    return CountersunkHeadGeometry(solid=shape,metadata=metadata)

def _cross_cutter(span, arm, bottom_span, bottom_arm, depth, *, secondary=False, secondary_span=0.0, secondary_width=0.0, secondary_depth=0.0):
    def wire(xspan, yspan, z):
        pts=[(-xspan/2,-yspan/2),(xspan/2,-yspan/2),(xspan/2,yspan/2),(-xspan/2,yspan/2)]
        return cq.Wire.makePolygon([cq.Vector(x,y,z) for x,y in pts], close=True)
    top=wire(span,arm,0.0); bot=wire(bottom_span,bottom_arm,-depth)
    a=cq.Solid.makeLoft([top,bot])
    top2=wire(arm,span,0.0); bot2=wire(bottom_arm,bottom_span,-depth)
    b=cq.Solid.makeLoft([top2,bot2])
    cutter=a.fuse(b)
    if secondary and secondary_depth>0 and secondary_span>0 and secondary_width>0:
        s=cq.Workplane("XY").rect(secondary_span,secondary_width).extrude(secondary_depth).translate((0,0,-secondary_depth)).rotate((0,0,0),(0,0,1),45).val()
        t=cq.Workplane("XY").rect(secondary_width,secondary_span).extrude(secondary_depth).translate((0,0,-secondary_depth)).rotate((0,0,0),(0,0,1),45).val()
        cutter=cutter.fuse(s.fuse(t))
    return cutter

def _cut_drive(shape,resolved,drive,k,Dk,dj):
    if drive==DriveType.SLOTTED.value:
        w=_len(resolved,"drive_recess_width"); dep=_len(resolved,"drive_recess_depth"); sl=_len(resolved,"drive_slot_length",False) or Dk
        if min(w,dep,sl)<=0 or dep>=k: raise InconsistentGeometryDimension("Invalid slotted recess dimensions.",field="drive_recess_depth",dataset_id=resolved.standard.dataset_id)
        if sl < Dk: raise InconsistentGeometryDimension("A conventional full-width slot must span at least the head diameter.",field="drive_slot_length",dataset_id=resolved.standard.dataset_id)
        # Numerical overshoot only at the two open ends; does not change declared span.
        cutter=cq.Workplane("XY").box(sl+0.4,w,dep).translate((0,0,-dep/2))
        return shape.cut(cutter.val())
    if drive in {DriveType.PHILLIPS.value,DriveType.POZIDRIV.value}:
        span=_len(resolved,"drive_recess_diameter"); dep=_len(resolved,"drive_recess_depth"); arm=_len(resolved,"drive_arm_width")
        bottom=_len(resolved,"drive_bottom_diameter",False) or span*0.7
        botarm=_len(resolved,"drive_arm_width",False) or arm*0.7
        if min(span,dep,arm,bottom,botarm)<=0 or dep>=k or bottom<=0: raise InconsistentGeometryDimension("Invalid cross recess dimensions.",field="drive_recess_depth",dataset_id=resolved.standard.dataset_id)
        sec=(drive==DriveType.POZIDRIV.value)
        sw=_len(resolved,"drive_secondary_width",False) if sec else None
        sd=_len(resolved,"drive_secondary_depth",False) if sec else None
        ss=_len(resolved,"drive_secondary_span",False) if sec else None
        cutter=_cross_cutter(span,arm,bottom,botarm*0.75,dep,secondary=sec,secondary_span=ss or 0.0,secondary_width=sw or 0.0,secondary_depth=sd or 0.0)
        return shape.cut(cutter)
    if drive==DriveType.INTERNAL_HEX.value:
        s=_len(resolved,"drive_recess_across_flats"); dep=_len(resolved,"drive_recess_depth")
        if min(s,dep)<=0 or dep>=k: raise InconsistentGeometryDimension("Invalid internal-hex recess dimensions.",field="drive_recess_depth",dataset_id=resolved.standard.dataset_id)
        prism=cq.Workplane("XY").polyline(_hex_points(s)).close().extrude(dep).translate((0,0,-dep)).val(); shape=shape.cut(prism)
        opening=_len(resolved,"socket_entrance_chamfer_diameter",False); depth=_len(resolved,"socket_entrance_chamfer_depth",False)
        if opening is not None and depth is not None:
            if opening<=2*s/math.sqrt(3) or depth<=0 or depth>=dep: raise InconsistentGeometryDimension("Invalid socket entrance dimensions.",field="socket_entrance_chamfer_diameter",dataset_id=resolved.standard.dataset_id)
            shape=shape.cut(cq.Solid.makeCone(s/2-1e-3,opening/2,depth,cq.Vector(0,0,-depth),cq.Vector(0,0,1)))
        return shape
    # hexalobular: six convex lobes with a periodic smooth profile.
    major=_len(resolved,"drive_lobe_major_diameter",False); minor=_len(resolved,"drive_lobe_minor_diameter",False); dep=_len(resolved,"drive_recess_depth")
    if major is None or minor is None or major<=minor or minor<=0 or dep<=0 or dep>=k:
        raise InconsistentGeometryDimension("Invalid hexalobular recess dimensions.",field="drive_lobe_major_diameter",dataset_id=resolved.standard.dataset_id)
    rmax=major/2; rmin=minor/2; pts=[]
    for i in range(72):
        th=2*math.pi*i/72.0; rr=rmin+(rmax-rmin)*(0.5+0.5*math.cos(6*th)); pts.append((rr*math.cos(th),rr*math.sin(th)))
    # 72-point periodic approximation to the six-lobe polar curve. This is a
    # smooth-enough research approximation, not a certified Torx profile.
    prof=cq.Workplane("XY").polyline(pts).close().extrude(dep).translate((0,0,-dep)).val()
    return shape.cut(prof)
