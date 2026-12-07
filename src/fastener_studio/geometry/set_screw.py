"""Independent parametric set screw generator (flat, cone, dog, cup points)."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Any, Mapping
import cadquery as cq
from ..domain.classification import ComponentCategory, DriveType, PointGeometry, ThreadCoverage, ThreadDirection
from ..domain.metric_thread import metric_thread_dimensions
from ..domain.resolved import ResolvedFastener
from .errors import CadKernelFailure, InconsistentGeometryDimension, InvalidGeometry, MissingGeometryDimension, UnsupportedComponentGeometry, UnsupportedThreadRepresentation
from .external_body import UNION_OVERLAP_MM, revolve_points
from .options import GeometryOptions, ThreadRepresentation
from .units import micrometres_to_millimetres, millidegrees_to_degrees
from .visual_thread import append_visual_profile_points, plan_visual_grooves

COORDINATE_SYSTEM={"axis":"Z","origin":"centre_of_drive_entrance_plane","entrance_plane":"Z=0","tip":"Z=-nominal_length","direction":"-Z","units":"mm"}
HEX_VERTEX_START_DEG=30.0

@dataclass(frozen=True, slots=True)
class SetScrewGeometry:
    solid: Any
    metadata: Mapping[str,Any]

def _len(r,key,required=False):
    d=r.dimensions.get(key)
    if d is None or d.value_um is None:
        if required: raise MissingGeometryDimension(f"Resolved set screw does not provide {key!r}.",field=key,dataset_id=r.standard.dataset_id)
        return None
    if d.kind!="length": raise InconsistentGeometryDimension(f"{key!r} is not a length.",field=key,dataset_id=r.standard.dataset_id)
    return micrometres_to_millimetres(d.value_um)

def _angle(r,key):
    d=r.dimensions.get(key)
    if d is None or d.value_mdeg is None: raise MissingGeometryDimension(f"Resolved set screw does not provide {key!r}.",field=key,dataset_id=r.standard.dataset_id)
    return millidegrees_to_degrees(d.value_mdeg)

def _hex(s):
    rad=s/math.sqrt(3.0)
    return [(rad*math.cos(math.radians(HEX_VERTEX_START_DEG+60*i)),rad*math.sin(math.radians(HEX_VERTEX_START_DEG+60*i))) for i in range(6)]

def build_set_screw(r:ResolvedFastener,options:GeometryOptions|None=None)->SetScrewGeometry:
    options=options or GeometryOptions()
    if r.category is not ComponentCategory.SET_SCREW: raise UnsupportedComponentGeometry("This generator supports set screws only.",field="category",dataset_id=r.standard.dataset_id)
    if r.variant.point not in {PointGeometry.FLAT.value,PointGeometry.CONE.value,PointGeometry.DOG.value,PointGeometry.CUP.value}: raise UnsupportedComponentGeometry("Unsupported set screw point.",field="variant.point",dataset_id=r.standard.dataset_id)
    if r.variant.drive not in {DriveType.INTERNAL_HEX.value, DriveType.SLOTTED.value}: raise UnsupportedComponentGeometry("Only internal-hex and slotted set screws are supported.",field="variant.drive",dataset_id=r.standard.dataset_id)
    if r.thread is None or r.thread.direction!=ThreadDirection.RIGHT.value: raise UnsupportedComponentGeometry("A right-hand thread is required.",field="thread.direction",dataset_id=r.standard.dataset_id)
    if options.thread_representation not in {ThreadRepresentation.SIMPLIFIED,ThreadRepresentation.VISUAL}: raise UnsupportedThreadRepresentation("Only simplified and visual external threads are supported.",field="thread_representation",dataset_id=r.standard.dataset_id)
    assert r.thread is not None and r.length is not None
    d=micrometres_to_millimetres(r.thread.diameter_um); p=micrometres_to_millimetres(r.thread.pitch_um); L=micrometres_to_millimetres(r.length.nominal_um)
    R=d/2.0
    if r.variant.drive == DriveType.INTERNAL_HEX.value:
        socket=_len(r,"drive_recess_across_flats",True); depth=_len(r,"drive_recess_depth",True)
    else:
        socket=_len(r,"drive_recess_width",True); depth=_len(r,"drive_recess_depth",True)
    if min(d,p,L,socket,depth)<=0 or depth>=L: raise InconsistentGeometryDimension("Invalid set screw, drive or length dimensions.",field="drive_recess_depth",dataset_id=r.standard.dataset_id)
    metric=metric_thread_dimensions(d,p)
    # Socket envelope and web checks use the conservative thread root in visual mode.
    min_body_r=metric.external_basic_minor_diameter_mm/2 if options.thread_representation is ThreadRepresentation.VISUAL else R
    if r.variant.drive == DriveType.INTERNAL_HEX.value and socket/math.sqrt(3.0) >= min_body_r:
        raise InconsistentGeometryDimension("Socket would break through the threaded envelope.",field="drive_recess_across_flats",dataset_id=r.standard.dataset_id)
    point_radius=_len(r,"point_diameter",False); point_length=_len(r,"point_length",False)
    point_radius=point_radius/2.0 if point_radius is not None else None
    point=r.variant.point
    if point==PointGeometry.CONE.value:
        angle=_angle(r,"point_angle_deg"); base_r=min(R,_len(r,"point_base_diameter",False)/2.0 if _len(r,"point_base_diameter",False) else R); tip_r=point_radius or 0.0
        h=(base_r-tip_r)/math.tan(math.radians(angle)/2.0)
        if h<=0 or h>=L: raise InconsistentGeometryDimension("Invalid cone point geometry.",field="point_angle_deg",dataset_id=r.standard.dataset_id)
        if depth >= L-h: raise InconsistentGeometryDimension("Drive recess would intersect the cone point.",field="drive_recess_depth",dataset_id=r.standard.dataset_id)
        point_start=-L+h; profile_point=[(base_r,point_start),(tip_r,-L)]; point_extent=h
        cone_base_diameter=2.0*base_r; cone_tip_diameter=2.0*tip_r; cone_angle=angle; cone_height=h
    elif point==PointGeometry.DOG.value:
        if point_radius is None or point_length is None or point_length<=0 or point_length>=L: raise InconsistentGeometryDimension("Invalid dog point geometry.",field="point_length",dataset_id=r.standard.dataset_id)
        point_start=-L+point_length; profile_point=[(R,point_start),(point_radius,point_start),(point_radius,-L)]; point_extent=point_length
    elif point==PointGeometry.CUP.value:
        od=point_radius or R; opening=_len(r,"cup_opening_diameter",False); cup_depth=_len(r,"cup_depth",False); cup_angle=_angle(r,"cup_angle_deg")
        base_d=_len(r,"point_base_diameter",False); ext_len=_len(r,"point_length",False); ext_angle=_angle(r,"point_angle_deg") if "point_angle_deg" in r.dimensions else None
        if opening is None or cup_depth is None or opening/2.0>=od or cup_depth<=0 or cup_depth>=L or ext_angle is None: raise InconsistentGeometryDimension("Invalid cup point geometry.",field="cup_opening_diameter",dataset_id=r.standard.dataset_id)
        base_r=base_d/2.0 if base_d is not None else R
        h_ext=(base_r-od)/math.tan(math.radians(ext_angle)/2.0)
        if h_ext<=0 or h_ext>=L: raise InconsistentGeometryDimension("Invalid cup external termination.",field="point_length",dataset_id=r.standard.dataset_id)
        if ext_len is not None and abs(ext_len-h_ext)>0.01: raise InconsistentGeometryDimension("Cup external point length is inconsistent with base/outer diameter and angle.",field="point_length",dataset_id=r.standard.dataset_id)
        derived_depth=opening/(2.0*math.tan(math.radians(cup_angle)/2.0))
        if abs(cup_depth-derived_depth)>0.01: raise InconsistentGeometryDimension("Cup depth is inconsistent with opening and included angle.",field="cup_depth",dataset_id=r.standard.dataset_id)
        if (od-opening/2.0)<=0: raise InconsistentGeometryDimension("Cup-point annular contact width must be positive.",field="cup_opening_diameter",dataset_id=r.standard.dataset_id)
        if depth+cup_depth>=L: raise InconsistentGeometryDimension("Socket and cup leave no axial web.",field="cup_depth",dataset_id=r.standard.dataset_id)
        point_start=-L+h_ext; profile_point=[(base_r,point_start),(od,-L)]; point_extent=h_ext
    else:
        rp=point_radius or R
        if rp>R: raise InconsistentGeometryDimension("Flat point diameter exceeds body diameter.",field="point_diameter",dataset_id=r.standard.dataset_id)
        point_extent=max(0.1, R-rp); point_start=-L+point_extent; profile_point=[(R,point_start),(rp,-L)]; point_extent=point_extent
    if r.variant.drive == DriveType.SLOTTED.value and depth >= -point_start:
        raise InconsistentGeometryDimension("Slot depth would intersect the point.",field="drive_recess_depth",dataset_id=r.standard.dataset_id)
    # Build continuous external profile from top to tip.
    chamfer=_len(r,"drive_end_chamfer_length",False); chamfer_angle=_angle(r,"drive_end_chamfer_angle_deg") if "drive_end_chamfer_angle_deg" in r.dimensions else None
    if chamfer_angle is None:
        dim=r.dimensions.get("drive_end_chamfer_angle_deg"); chamfer_angle=millidegrees_to_degrees(dim.value_mdeg) if dim is not None and dim.value_mdeg is not None else 45.0
    if chamfer is not None and chamfer>0:
        if chamfer>=depth: raise InconsistentGeometryDimension("Drive-end chamfer overlaps the socket.",field="drive_end_chamfer_length",dataset_id=r.standard.dataset_id)
        top_r=R-chamfer*math.tan(math.radians(chamfer_angle))
        if top_r<=0: raise InconsistentGeometryDimension("Drive-end chamfer removes the body.",field="drive_end_chamfer_length",dataset_id=r.standard.dataset_id)
        points=[(0.0,0.0),(top_r,0.0),(R,-chamfer)]
    else:
        chamfer=0.0; points=[(0.0,0.0),(R,0.0)]
    visual_plan=None
    if options.thread_representation is ThreadRepresentation.VISUAL:
        visual_start=point_start; visual_end=-chamfer
        if visual_end-visual_start<=0: raise InconsistentGeometryDimension("Visual thread region is empty.",field="threaded_length",dataset_id=r.standard.dataset_id)
        visual_plan=plan_visual_grooves(d,p,visual_start,visual_end)
        points.append((R,visual_end))
        groove_points=append_visual_profile_points([],visual_plan,R)
        points.extend(reversed(groove_points))
    else:
        points.append((R,point_start))
    points.extend(profile_point)
    points.append((0.0,-L))
    deduped=[]
    for pt in points:
        if not deduped or abs(pt[0]-deduped[-1][0])>1e-9 or abs(pt[1]-deduped[-1][1])>1e-9:
            deduped.append(pt)
    points=deduped
    if points[-2][1] < -L-1e-9: raise InconsistentGeometryDimension("Point profile exceeds overall length.",field="length",dataset_id=r.standard.dataset_id)
    try:
        blank=revolve_points(points).val()
        if r.variant.drive == DriveType.SLOTTED.value:
            slot_len=d+2.0
            shape=blank.cut(cq.Workplane("XY").box(slot_len,socket,depth).translate((0,0,-depth/2)).val())
        else:
            socket_cut=cq.Workplane("XY").polyline(_hex(socket)).close().extrude(depth).translate((0,0,-depth)).val()
            shape=blank.cut(socket_cut)
            open_d=_len(r,"socket_entrance_chamfer_diameter",False); open_z=_len(r,"socket_entrance_chamfer_depth",False)
            if open_d is not None and open_z is not None:
                if open_d<=2*socket/math.sqrt(3) or open_z<=0 or open_z>=depth: raise InconsistentGeometryDimension("Invalid socket entrance.",field="socket_entrance_chamfer_diameter",dataset_id=r.standard.dataset_id)
                shape=shape.cut(cq.Solid.makeCone(socket/2-1e-3,open_d/2,open_z,cq.Vector(0,0,-open_z),cq.Vector(0,0,1)))
        if point==PointGeometry.CUP.value:
            tip_r=max(0.05, opening/2-cup_depth*math.tan(math.radians(cup_angle)/2))
            shape=shape.cut(cq.Solid.makeCone(opening/2,tip_r,cup_depth,cq.Vector(0,0,-L),cq.Vector(0,0,1)))
    except (InconsistentGeometryDimension,InvalidGeometry): raise
    except Exception as exc: raise CadKernelFailure("The CAD kernel failed while constructing the set screw.",dataset_id=r.standard.dataset_id,details={"reason":exc.__class__.__name__,"message":str(exc)}) from exc
    solids=shape.Solids()
    if len(solids)!=1: raise InvalidGeometry("Set screw construction did not produce exactly one solid.",dataset_id=r.standard.dataset_id,details={"solid_count":len(solids)})
    shape=solids[0]
    if not shape.isValid() or shape.Volume()<=0: raise InvalidGeometry("Set screw is not a valid positive-volume solid.",dataset_id=r.standard.dataset_id)
    box=shape.BoundingBox()
    if abs(box.zmax)>1e-5 or abs(box.zmin+L)>1e-4 or box.xlen>d+1e-4:
        raise InvalidGeometry("Set screw envelope/length check failed.",dataset_id=r.standard.dataset_id,details={"bbox":[box.xlen,box.ylen,box.zmin,box.zmax]})
    metadata={"generator":"set_screw","units":"mm","coordinate_system":dict(COORDINATE_SYSTEM),"point":point,"point_form":point,"overall_length_mm":L,"length_convention":"including_point","nominal_major_diameter_mm":d,"pitch_mm":p,"fundamental_height_mm":metric.fundamental_height_mm,"basic_pitch_diameter_mm":metric.basic_pitch_diameter_mm,"internal_minor_diameter_mm":metric.internal_minor_diameter_mm,"external_basic_minor_diameter_mm":metric.external_basic_minor_diameter_mm,"external_design_minor_diameter_mm":metric.external_design_minor_diameter_mm,"point_axial_extent_mm":point_extent,"point_base_z_mm":point_start,"drive_form":r.variant.drive,"socket_across_flats_mm":socket if r.variant.drive==DriveType.INTERNAL_HEX.value else None,"socket_depth_mm":depth if r.variant.drive==DriveType.INTERNAL_HEX.value else None,"socket_corner_diameter_mm":2*socket/math.sqrt(3) if r.variant.drive==DriveType.INTERNAL_HEX.value else None,"slot_width_mm":socket if r.variant.drive==DriveType.SLOTTED.value else None,"slot_depth_mm":depth if r.variant.drive==DriveType.SLOTTED.value else None,"slot_cutter_overshoot_mm":1.0 if r.variant.drive==DriveType.SLOTTED.value else None,"drive_end_chamfer_length_mm":chamfer,"thread_representation":options.thread_representation.value,"requested_thread_representation":options.thread_representation.value,"actual_thread_representation":options.thread_representation.value,"thread_coverage":r.thread.coverage,"thread_region_start_mm":(-chamfer),"thread_region_end_mm":point_start,"non_helical":True,"functional_thread":False,"production_supported":r.production_supported,"dataset_id":r.standard.dataset_id,"standard_designation":r.standard.designation,"standard_edition":r.standard.edition,"dataset_revision":r.standard.dataset_revision,"notes":["Synthetic set screw; no ISO/DIN conformity or locking claim.","Internal visual thread is non-helical and non-functional."]}
    if point==PointGeometry.CONE.value:
        metadata.update({"point_form_detail":"truncated_cone","point_base_diameter_mm":cone_base_diameter,"point_tip_diameter_mm":cone_tip_diameter,"point_included_angle_deg":cone_angle,"point_cone_height_mm":cone_height,"point_tip_ratio":(cone_tip_diameter/cone_base_diameter if cone_base_diameter else None),"point_to_drive_web_mm":(L-cone_height-depth),"overall_length_includes_point":True})
    if point==PointGeometry.CUP.value:
        metadata.update({"point_outer_diameter_mm":2*od,"cup_opening_diameter_mm":opening,"cup_depth_mm":cup_depth,"cup_angle_deg":cup_angle,"annular_contact_width_mm":(od-opening/2.0),"annular_contact_area_mm2":math.pi*(od*od-(opening/2.0)**2)})
    if visual_plan is not None:
        metadata.update({"visual_groove_count":visual_plan.groove_count,"visual_groove_pitch_mm":p,"visual_crest_diameter_mm":d,"visual_root_diameter_mm":visual_plan.parameters.root_diameter_mm,"visual_groove_depth_mm":visual_plan.parameters.depth_mm,"visual_crest_width_mm":visual_plan.parameters.crest_width_mm,"visual_root_width_mm":visual_plan.parameters.root_width_mm,"visual_flank_axial_mm":visual_plan.parameters.flank_axial_mm,"visual_region_start_mm":visual_plan.region_start_mm,"visual_region_end_mm":visual_plan.region_end_mm,"visual_tail_length_mm":visual_plan.tail_length_mm,"visual_tail_adjusted":visual_plan.tail_adjusted,"visual_profile_policy":"basic_external_flat_root_60deg"})
    return SetScrewGeometry(solid=shape,metadata=metadata)
