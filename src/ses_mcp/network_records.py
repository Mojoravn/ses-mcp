from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .input_model import inspect_model
from .network_diagrams import validate_network_diagram_interpretation, resolve_network_diagram_elevations


def _number(value: float | int) -> str:
    if isinstance(value, int) or float(value).is_integer():
        return str(int(value))
    return f"{float(value):.8g}"


def fixed_record(values: list[float | int | str], field_count: int = 8) -> str:
    if len(values) > field_count:
        raise ValueError(f"Record has more than {field_count} fields")
    fields = []
    for value in values:
        text = value if isinstance(value, str) else _number(value)
        if "\r" in text or "\n" in text or len(text) > 10:
            raise ValueError(f"Value does not fit a 10-character SES field: {text!r}")
        fields.append(text.ljust(10))
    return ("".join(fields).ljust(field_count * 10))[:field_count * 10]


def titled_record(values: list[float | int], title: str, numeric_fields: int = 2) -> str:
    if len(title.encode("windows-1252", errors="strict")) > 80 - numeric_fields * 10:
        raise ValueError("Title does not fit the SES record")
    return fixed_record(values, numeric_fields) + title[: 80 - numeric_fields * 10].ljust(80 - numeric_fields * 10)


@dataclass(frozen=True)
class LineSectionSpec:
    section_id: int
    from_node: int
    to_node: int
    segment_count: int = 1

    def render_form_2a(self) -> str:
        if min(self.section_id, self.from_node, self.to_node, self.segment_count) < 1:
            raise ValueError("Form 2A IDs and segment count must be positive")
        if max(self.section_id, self.from_node, self.to_node) > 999:
            raise ValueError("SES external section and node IDs must not exceed 999")
        return fixed_record([self.section_id, self.from_node, self.to_node, self.segment_count])


@dataclass(frozen=True)
class ShaftSectionSpec:
    section_id: int
    from_node: int
    to_node: int

    def render_form_2b(self) -> str:
        if min(self.section_id, self.from_node, self.to_node) < 1:
            raise ValueError("Form 2B IDs must be positive")
        if max(self.section_id, self.from_node, self.to_node) > 999:
            raise ValueError("SES external section and node IDs must not exceed 999")
        return fixed_record([self.section_id, self.from_node, self.to_node])


@dataclass(frozen=True)
class VentilationShaftSpec:
    shaft_id: int
    title: str
    length_ft: float
    area_sq_ft: float
    perimeter_ft: float
    grate_area_sq_ft: float
    stack_height_ft: float = 0.0
    shaft_type: int = 1
    subsegment_count: int = 1
    maximum_outflow_velocity_fpm: float = 0.0
    wall_temperature_deg_f: float = 68.0
    dry_bulb_deg_f: float = 68.0
    wet_bulb_deg_f: float = 60.0
    forward_positive_loss: float = 0.0
    forward_negative_loss: float = 0.0
    backward_positive_loss: float = 0.0
    backward_negative_loss: float = 0.0
    fan_type: int = 0
    fan_on_time_seconds: float = 0.0
    fan_off_time_seconds: float = 0.0
    fan_direction: int = 0

    def render_forms_5a_5b_5d(self, include_form_5c: bool = False) -> list[str]:
        if self.shaft_id < 1 or not 1 <= self.shaft_type <= 10:
            raise ValueError("Shaft ID must be positive and shaft type must be 1-10")
        if self.length_ft <= 0 or not 3 <= self.area_sq_ft <= 3000:
            raise ValueError("Shaft length must be positive and area must be 3-3000 sq ft")
        if not 5 <= self.perimeter_ft <= 500 or self.grate_area_sq_ft < 3:
            raise ValueError("Shaft perimeter/grate area is outside the SES supported range")
        if self.subsegment_count < 1 or not -1000 <= self.stack_height_ft <= 1000:
            raise ValueError("Shaft subsegment count or stack height is outside the SES supported range")
        if self.wet_bulb_deg_f > self.dry_bulb_deg_f:
            raise ValueError("Shaft wet-bulb temperature cannot exceed dry-bulb temperature")
        losses = (
            self.forward_positive_loss, self.forward_negative_loss,
            self.backward_positive_loss, self.backward_negative_loss,
        )
        if any(value < 0 or value > 1000 for value in losses):
            raise ValueError("Shaft loss coefficients must be between 0 and 1000")
        if self.fan_type < 0 or self.fan_on_time_seconds < 0 or self.fan_off_time_seconds < 0:
            raise ValueError("Fan type and schedule times must be non-negative")
        if self.fan_type and self.fan_off_time_seconds < self.fan_on_time_seconds:
            raise ValueError("Fan off time must not precede fan on time")
        if self.fan_direction not in {-1, 0, 1}:
            raise ValueError("Fan direction must be -1, 0, or 1")
        records = [
            titled_record([self.shaft_id, self.shaft_type], self.title),
            fixed_record([
                1, self.subsegment_count, self.grate_area_sq_ft,
                self.maximum_outflow_velocity_fpm, self.wall_temperature_deg_f,
                self.dry_bulb_deg_f, self.wet_bulb_deg_f, self.stack_height_ft,
            ]),
        ]
        if include_form_5c:
            records.append(fixed_record([
                self.fan_type, self.fan_on_time_seconds,
                self.fan_off_time_seconds, self.fan_direction,
            ]))
        records.append(fixed_record([
            self.length_ft, self.area_sq_ft, self.perimeter_ft, *losses,
        ]))
        return records


@dataclass(frozen=True)
class LineSegmentSpec:
    segment_id: int
    title: str
    length_ft: float
    area_sq_ft: float
    perimeters_ft: tuple[float, ...]
    roughness_ft: tuple[float, ...]
    subsegment_count: int
    wall_temperature_deg_f: float = 68.0
    dry_bulb_deg_f: float = 68.0
    wet_bulb_deg_f: float = 60.0
    segment_type: int = 1
    stack_height_ft: float = 0.0
    fire_segment: bool = False
    forward_loss_coefficient: float = 0.0
    reverse_loss_coefficient: float = 0.0
    forward_buoyancy_coefficient: float = 0.0
    reverse_buoyancy_coefficient: float = 0.0
    piston_drag_coefficient: float = 0.0

    def validate(self) -> None:
        if self.segment_id < 1 or self.segment_type < 1:
            raise ValueError("Segment ID and type must be positive")
        if self.length_ft <= 0 or self.area_sq_ft <= 0:
            raise ValueError("Segment length and area must be positive")
        if not 1 <= len(self.perimeters_ft) <= 8 or len(self.roughness_ft) != len(self.perimeters_ft):
            raise ValueError("Perimeter and roughness arrays must have the same length from 1 to 8")
        if any(value <= 0 for value in self.perimeters_ft):
            raise ValueError("Perimeters must be positive")
        if any(value < 0 for value in self.roughness_ft):
            raise ValueError("Roughness values must be non-negative")
        if self.subsegment_count < 1:
            raise ValueError("Subsegment count must be positive")

    def render_forms_3a_to_3e(self) -> list[str]:
        self.validate()
        return [
            titled_record([self.segment_id, self.segment_type], self.title),
            fixed_record([self.length_ft, self.area_sq_ft, self.stack_height_ft, int(self.fire_segment)]),
            fixed_record(list(self.perimeters_ft)),
            fixed_record(list(self.roughness_ft)),
            fixed_record([
                self.forward_loss_coefficient, self.reverse_loss_coefficient,
                self.forward_buoyancy_coefficient, self.reverse_buoyancy_coefficient,
                self.piston_drag_coefficient, self.subsegment_count, 0,
            ]),
            fixed_record([
                1, self.subsegment_count, self.wall_temperature_deg_f,
                self.dry_bulb_deg_f, self.wet_bulb_deg_f,
            ]),
        ]


@dataclass(frozen=True)
class NodeSpec:
    node_id: int
    aerodynamic_type: int
    thermodynamic_type: int
    dry_bulb_deg_f: float | None = None
    wet_bulb_deg_f: float | None = None
    morning_dry_bulb_deg_f: float | None = None
    morning_wet_bulb_deg_f: float | None = None
    evening_dry_bulb_deg_f: float | None = None
    evening_wet_bulb_deg_f: float | None = None

    def render_forms_6a_6b(self) -> list[str]:
        if self.node_id < 1:
            raise ValueError("Node ID must be positive")
        if self.node_id > 999:
            raise ValueError("SES external node ID must not exceed 999")
        if self.aerodynamic_type not in {0, 6, 7}:
            raise ValueError("This builder currently supports portal type 0 and generic types 6 or 7")
        if self.thermodynamic_type not in {1, 3}:
            raise ValueError("This builder currently supports thermodynamic type 1 or 3")
        records = [fixed_record([self.node_id, self.aerodynamic_type, self.thermodynamic_type])]
        if self.thermodynamic_type == 3:
            temperatures = (
                self.dry_bulb_deg_f, self.wet_bulb_deg_f,
                self.morning_dry_bulb_deg_f, self.morning_wet_bulb_deg_f,
                self.evening_dry_bulb_deg_f, self.evening_wet_bulb_deg_f,
            )
            if any(value is None for value in temperatures):
                raise ValueError("Thermodynamic type 3 requires all six temperature fields")
            records.append(fixed_record(list(temperatures)))
        return records


@dataclass(frozen=True)
class TrackSectionSpec:
    end_location_ft: float
    grade_percent: float
    maximum_speed_mph: float
    radius_ft: float = 0.0
    end_elevation_ft: float = 0.0
    energy_sector: int = 0
    coasting_allowed: bool = False

    def render_form_8c(self) -> str:
        if self.end_location_ft <= 0 or not -10 <= self.grade_percent <= 10:
            raise ValueError("Track end location must be positive and grade within -10% to +10%")
        if self.maximum_speed_mph <= 0 or self.radius_ft < 0 or self.energy_sector < 0:
            raise ValueError("Track speed/radius/energy sector is invalid")
        return fixed_record([
            self.end_location_ft, self.radius_ft, self.grade_percent,
            self.end_elevation_ft, self.maximum_speed_mph,
            self.energy_sector, int(self.coasting_allowed),
        ])


@dataclass(frozen=True)
class TrainRouteSpec:
    title: str
    scheduling_origin_ft: float
    track_end_location_ft: float
    maximum_speed_mph: float
    headway_seconds: float
    stop_locations_ft: tuple[float, ...]
    dwell_time_seconds: float
    section_sequence: tuple[int, ...]
    route_entry_distance_ft: float
    train_type: int = 1
    service_train_count: int = 40
    initial_dispatch_delay_seconds: float = 3600.0
    track_sections: tuple[TrackSectionSpec, ...] | None = None

    def render_forms_8a_to_8f(self) -> list[str]:
        if not self.title or len(self.title.encode("windows-1252", errors="strict")) > 68:
            raise ValueError("Route title must contain 1-68 Windows-1252 bytes")
        if self.track_end_location_ft <= self.scheduling_origin_ft:
            raise ValueError("Track end location must exceed scheduling origin")
        if self.maximum_speed_mph <= 0 or self.headway_seconds <= 0 or self.dwell_time_seconds < 0:
            raise ValueError("Route speed/headway must be positive and dwell non-negative")
        if self.train_type < 1 or self.service_train_count < 1 or not self.section_sequence:
            raise ValueError("Route train type/count and section sequence must be present")
        if any(location <= self.scheduling_origin_ft or location >= self.track_end_location_ft for location in self.stop_locations_ft):
            raise ValueError("Scheduled stops must lie strictly inside the route")
        track_sections = self.track_sections or (TrackSectionSpec(
            self.track_end_location_ft, 0.0, self.maximum_speed_mph,
        ),)
        previous_end = 0.0
        for item in track_sections:
            if item.end_location_ft <= previous_end:
                raise ValueError("Track-section end locations must increase")
            previous_end = item.end_location_ft
        if not math.isclose(track_sections[-1].end_location_ft, self.track_end_location_ft, rel_tol=0, abs_tol=0.01):
            raise ValueError("Final track-section location must match track_end_location_ft")
        records = [self.title.ljust(80)]
        records.append(fixed_record([
            self.scheduling_origin_ft, 2, len(track_sections), self.initial_dispatch_delay_seconds,
            self.train_type, 0, 0,
        ]))
        records.append(fixed_record([self.service_train_count, self.train_type, self.headway_seconds]))
        records.extend(item.render_form_8c() for item in track_sections)
        records.append(fixed_record([len(self.stop_locations_ft), 0]))
        records.extend(fixed_record([location, self.dwell_time_seconds, 0]) for location in self.stop_locations_ft)
        records.append(fixed_record([len(self.section_sequence), self.route_entry_distance_ft]))
        records.extend(fixed_record([section_id]) for section_id in self.section_sequence)
        return records


def preview_train_routes_from_diagram_profile(
    nodes: list[dict],
    sections: list[dict],
    forward_section_ids: list[int],
    reference_node_id: int,
    station_node_ids: list[int] | None = None,
    reference_elevation_m: float = 0.0,
    positive_gradient_direction: str = "from_node_to_node_rise",
    maximum_speed_kmh: float = 100.0,
    headway_seconds: float = 90.0,
    dwell_time_seconds: float = 30.0,
    train_type: int = 1,
    preview_record_limit: int = 200,
    reverse_section_ids: list[int] | None = None,
    reverse_reference_node_id: int | None = None,
    reverse_station_node_ids: list[int] | None = None,
) -> dict:
    if not forward_section_ids:
        raise ValueError("forward_section_ids is required")
    if maximum_speed_kmh <= 0 or headway_seconds <= 0 or dwell_time_seconds < 0:
        raise ValueError("speed/headway must be positive and dwell non-negative")
    if not 1 <= preview_record_limit <= 1000:
        raise ValueError("preview_record_limit must be between 1 and 1000")
    profile = resolve_network_diagram_elevations(
        nodes, sections, reference_node_id, reference_elevation_m,
        positive_gradient_direction, route_section_ids=forward_section_ids,
    )
    if not profile["valid"]:
        return {"state": "generation_blocked", "ready_for_route_preview": False, "elevation_profile": profile}
    if any(item["end_elevation_m"] is None for item in profile["route_profile"]):
        return {
            "state": "generation_blocked", "ready_for_route_preview": False,
            "elevation_profile": profile,
            "blocking_issues": [{"severity": "error", "message": "ordered route contains unresolved node elevations"}],
        }
    excessive = [item for item in profile["route_profile"] if abs(item["grade_percent"]) > 10]
    if excessive:
        return {
            "state": "generation_blocked", "ready_for_route_preview": False,
            "elevation_profile": profile,
            "blocking_issues": [{"severity": "error", "message": "route grade exceeds the SES Form 8 ±10% range", "sections": [item["section_id"] for item in excessive]}],
        }
    route_profile = profile["route_profile"]
    total_length_m = route_profile[-1]["end_chainage_m"]
    total_length_ft = total_length_m * 3.280839895
    speed_mph = maximum_speed_kmh * 0.6213711922
    node_chainage = {str(reference_node_id): 0.0}
    for item in route_profile:
        node_chainage[str(item["end_node"])] = item["end_chainage_m"]
    requested_stops = station_node_ids or []
    unknown_stops = [node_id for node_id in requested_stops if str(node_id) not in node_chainage]
    if unknown_stops:
        raise ValueError(f"station nodes are not on the ordered route: {unknown_stops}")
    forward_stops_m = sorted({
        node_chainage[str(node_id)] for node_id in requested_stops
        if 0 < node_chainage[str(node_id)] < total_length_m
    })
    forward_tracks = tuple(TrackSectionSpec(
        end_location_ft=item["end_chainage_m"] * 3.280839895,
        grade_percent=item["grade_percent"],
        maximum_speed_mph=speed_mph,
    ) for item in route_profile)
    forward_sequence = tuple(int(item["section_id"]) for item in route_profile)
    reverse_profile = None
    if reverse_section_ids:
        if reverse_reference_node_id is None:
            raise ValueError("reverse_reference_node_id is required with reverse_section_ids")
        reverse_profile = resolve_network_diagram_elevations(
            nodes, sections, reverse_reference_node_id, reference_elevation_m,
            positive_gradient_direction, route_section_ids=reverse_section_ids,
        )
        if not reverse_profile["valid"] or any(
            item["end_elevation_m"] is None for item in reverse_profile["route_profile"]
        ):
            return {
                "state": "generation_blocked", "ready_for_route_preview": False,
                "elevation_profile": profile, "reverse_elevation_profile": reverse_profile,
                "blocking_issues": [{"severity": "error", "message": "independent reverse route has unresolved or inconsistent elevations"}],
            }
        reverse_excessive = [
            item for item in reverse_profile["route_profile"]
            if abs(item["grade_percent"]) > 10
        ]
        if reverse_excessive:
            return {
                "state": "generation_blocked", "ready_for_route_preview": False,
                "elevation_profile": profile, "reverse_elevation_profile": reverse_profile,
                "blocking_issues": [{
                    "severity": "error", "message": "reverse route grade exceeds the SES Form 8 ±10% range",
                    "sections": [item["section_id"] for item in reverse_excessive],
                }],
            }
        reverse_items = reverse_profile["route_profile"]
        reverse_total_m = reverse_items[-1]["end_chainage_m"]
        reverse_node_chainage = {str(reverse_reference_node_id): 0.0}
        for item in reverse_items:
            reverse_node_chainage[str(item["end_node"])] = item["end_chainage_m"]
        reverse_requested_stops = reverse_station_node_ids or []
        unknown_reverse_stops = [
            node_id for node_id in reverse_requested_stops
            if str(node_id) not in reverse_node_chainage
        ]
        if unknown_reverse_stops:
            raise ValueError(f"reverse station nodes are not on the ordered route: {unknown_reverse_stops}")
        reverse_stops_m = sorted({
            reverse_node_chainage[str(node_id)] for node_id in reverse_requested_stops
            if 0 < reverse_node_chainage[str(node_id)] < reverse_total_m
        })
        reverse_tracks_list = [TrackSectionSpec(
            end_location_ft=(total_length_m + item["end_chainage_m"]) * 3.280839895,
            grade_percent=item["grade_percent"],
            maximum_speed_mph=speed_mph,
        ) for item in reverse_items]
        reverse_sequence = tuple(int(item["section_id"]) for item in reverse_items)
        reverse_track_end_ft = (total_length_m + reverse_total_m) * 3.280839895
        reverse_stop_locations_ft = tuple(
            (total_length_m + value) * 3.280839895 for value in reverse_stops_m
        )
    else:
        reverse_tracks_list = []
        reverse_chainage_m = total_length_m
        previous_chainage_m = total_length_m
        for item in reversed(route_profile):
            start_chainage_m = (
                route_profile[route_profile.index(item) - 1]["end_chainage_m"]
                if route_profile.index(item) > 0 else 0.0
            )
            length_m = item["end_chainage_m"] - start_chainage_m
            reverse_chainage_m += length_m
            reverse_tracks_list.append(TrackSectionSpec(
                end_location_ft=reverse_chainage_m * 3.280839895,
                grade_percent=-item["grade_percent"],
                maximum_speed_mph=speed_mph,
            ))
            previous_chainage_m = start_chainage_m
        reverse_sequence = tuple(-value for value in reversed(forward_sequence))
        reverse_track_end_ft = total_length_ft * 2
        reverse_stop_locations_ft = tuple(
            (total_length_m + total_length_m - value) * 3.280839895
            for value in reversed(forward_stops_m)
        )
    routes = [
        TrainRouteSpec(
            "DIAGRAM FORWARD ROUTE", 0.0, total_length_ft, speed_mph,
            headway_seconds, tuple(value * 3.280839895 for value in forward_stops_m),
            dwell_time_seconds, forward_sequence, 0.0, train_type=train_type,
            track_sections=forward_tracks,
        ),
        TrainRouteSpec(
            "DIAGRAM REVERSE ROUTE", total_length_ft, reverse_track_end_ft, speed_mph,
            headway_seconds, reverse_stop_locations_ft,
            dwell_time_seconds, reverse_sequence, total_length_ft,
            train_type=train_type, track_sections=tuple(reverse_tracks_list),
        ),
    ]
    records = []
    for route in routes:
        records.extend(route.render_forms_8a_to_8f())
    raw = ("\r\n".join(records) + "\r\n").encode("windows-1252")
    return {
        "state": "route_preview", "ready_for_route_preview": True,
        "elevation_profile": profile,
        "reverse_elevation_profile": reverse_profile,
        "route_count": 2,
        "track_section_counts": [len(route_profile), len(reverse_tracks_list)],
        "track_section_count_per_route": len(route_profile) if len(route_profile) == len(reverse_tracks_list) else None,
        "scheduled_stop_counts": [len(forward_stops_m), len(reverse_stop_locations_ft)],
        "scheduled_stop_count_per_route": len(forward_stops_m) if len(forward_stops_m) == len(reverse_stop_locations_ft) else None,
        "forward_section_sequence": list(forward_sequence),
        "reverse_section_sequence": list(reverse_sequence),
        "record_count": len(records),
        "records_returned": min(len(records), preview_record_limit),
        "records_truncated": len(records) > preview_record_limit,
        "record_preview": [{"record": index + 1, "text": value} for index, value in enumerate(records[:preview_record_limit])],
        "complete_record_sha256": hashlib.sha256(raw).hexdigest(),
        "warnings": [
            "Form 8 elevation fields are zero so SES uses the reviewed grade; absolute elevations remain in elevation_profile.",
            "Curvature radius, energy sectors, and coasting are not inferred from the diagram.",
            "Train type, speed, headway, dwell, and station-node selections require project review.",
        ],
        "ready_for_ses_execution": False,
    }


def build_form_1d_counts(
    line_segments: int,
    sections_total: int,
    ventilation_shafts: int,
    nodes: int,
    branched_junctions: int = 0,
    unsteady_heat_sources: int = 0,
    fan_types: int = 0,
) -> str:
    values = [line_segments, sections_total, ventilation_shafts, nodes,
              branched_junctions, 0, unsteady_heat_sources, fan_types]
    if any(value < 0 for value in values) or sections_total < ventilation_shafts:
        raise ValueError("Form 1D counts must be non-negative and internally consistent")
    return fixed_record(values)


def preview_network_from_diagram_interpretation(
    nodes: list[dict],
    sections: list[dict],
    default_tunnel_internal_diameter_m: float = 5.8,
    maximum_subsegment_length_m: float = 75.0,
    preview_record_limit: int = 100,
    positive_gradient_direction: str = "from_node_to_node_rise",
    reference_node_id: int | None = None,
    reference_elevation_m: float = 0.0,
    _reviewed_fan_type_count: int = 0,
    _reviewed_fan_records: list[str] | None = None,
) -> dict:
    """Convert a reviewed, simple diagram graph into bounded typed SES record previews."""
    validation = validate_network_diagram_interpretation(nodes, sections)
    if not 1 <= preview_record_limit <= 1000:
        raise ValueError("preview_record_limit must be between 1 and 1000")
    if default_tunnel_internal_diameter_m <= 0 or maximum_subsegment_length_m <= 0:
        raise ValueError("default diameter and maximum subsegment length must be positive")
    if not validation["valid"]:
        return {
            "state": "invalid_interpretation",
            "ready_for_record_preview": False,
            "interpretation_validation": validation,
            "blocking_issues": [item for item in validation["diagnostics"] if item["severity"] == "error"],
        }
    gradient_sections = [section for section in sections if section.get("gradient_percent") is not None]
    elevation_profile = None
    if gradient_sections:
        if reference_node_id is None:
            return {
                "state": "generation_blocked", "ready_for_record_preview": False,
                "interpretation_validation": validation,
                "blocking_issues": [{
                    "severity": "error", "location": "network",
                    "message": "reference_node_id is required when diagram gradients are mapped to SES stack heights",
                }],
            }
        elevation_profile = resolve_network_diagram_elevations(
            nodes, sections, reference_node_id, reference_elevation_m,
            positive_gradient_direction,
        )
        if not elevation_profile["valid"]:
            return {
                "state": "generation_blocked", "ready_for_record_preview": False,
                "interpretation_validation": validation,
                "blocking_issues": [item for item in elevation_profile["diagnostics"] if item["severity"] == "error"],
                "elevation_profile": elevation_profile,
            }
    stack_height_by_section = {
        str(item["section_id"]): item["stack_height_m"]
        for item in (elevation_profile or {}).get("sections", [])
    }

    node_by_id: dict[int, dict] = {}
    id_errors: list[dict] = []
    for index, node in enumerate(nodes):
        value = node.get("id")
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 999:
            id_errors.append({"severity": "error", "location": f"nodes[{index}]", "message": "SES node id must be an integer from 1 to 999"})
        else:
            node_by_id[value] = node
    section_by_id: dict[int, dict] = {}
    for index, section in enumerate(sections):
        value = section.get("id")
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 999:
            id_errors.append({"severity": "error", "location": f"sections[{index}]", "message": "SES section id must be an integer from 1 to 999"})
        else:
            section_by_id[value] = section
        if section.get("length_m") is None:
            id_errors.append({"severity": "error", "location": f"sections[{index}]", "message": "length_m is required for SES record generation"})
    if id_errors:
        return {
            "state": "generation_blocked",
            "ready_for_record_preview": False,
            "interpretation_validation": validation,
            "blocking_issues": id_errors,
        }

    requested_fan_types = sorted({
        int(section.get("fan_type", 0)) for section in sections
        if section.get("fan_type") not in {None, 0}
    })
    if any(value < 1 for value in requested_fan_types):
        raise ValueError("fan_type must be a positive integer when supplied")
    if requested_fan_types and max(requested_fan_types) > _reviewed_fan_type_count:
        return {
            "state": "generation_blocked",
            "ready_for_record_preview": False,
            "interpretation_validation": validation,
            "blocking_issues": [{
                "severity": "error", "location": "network",
                "message": "diagram fan references require fan_template_model_path with sequential reviewed Form 7 blocks through the highest requested fan type",
            }],
        }

    degrees = {node_id: 0 for node_id in node_by_id}
    for section in sections:
        degrees[int(section["from_node"])] += 1
        degrees[int(section["to_node"])] += 1
    branch_nodes = sorted(node_id for node_id, degree in degrees.items() if degree > 2)
    unsupported_kinds = sorted(
        node_id for node_id, node in node_by_id.items()
        if str(node.get("kind", "other")).lower() in {"fan", "damper"}
    )
    blockers = []
    if unsupported_kinds:
        blockers.append({
            "severity": "error", "location": "network",
            "message": f"fan/damper nodes require dedicated SES records; nodes: {', '.join(map(str, unsupported_kinds))}",
        })
    invalid_shaft_nodes = sorted(
        node_id for node_id, node in node_by_id.items()
        if str(node.get("kind", "other")).lower() == "shaft" and degrees[node_id] != 1
    )
    if invalid_shaft_nodes:
        blockers.append({
            "severity": "error", "location": "network",
            "message": f"passive shaft boundary nodes must have exactly one connected section; nodes: {', '.join(map(str, invalid_shaft_nodes))}",
        })
    if blockers:
        return {
            "state": "generation_blocked",
            "ready_for_record_preview": False,
            "interpretation_validation": validation,
            "blocking_issues": blockers,
            "supported_scope": "Portal, generic junction, and passive single-section shaft topology; fans/dampers excluded",
        }

    default_area_m2 = math.pi * default_tunnel_internal_diameter_m**2 / 4
    default_perimeter_m = math.pi * default_tunnel_internal_diameter_m
    typed_sections: list[LineSectionSpec] = []
    typed_segments: list[LineSegmentSpec] = []
    typed_shaft_sections: list[ShaftSectionSpec] = []
    typed_shafts: list[VentilationShaftSpec] = []
    assumptions: list[dict] = []
    for section in sorted(sections, key=lambda item: int(item["id"])):
        section_id = int(section["id"])
        length_m = float(section["length_m"])
        area_m2 = float(section.get("area_m2") or default_area_m2)
        minimum_perimeter_m = math.sqrt(4 * math.pi * area_m2) * 1.01
        perimeter_m = float(
            section["perimeter_m"] if section.get("perimeter_m") is not None
            else max(default_perimeter_m, minimum_perimeter_m)
        )
        if perimeter_m**2 < 4 * math.pi * area_m2:
            raise ValueError(
                f"Section {section_id} perimeter_m is geometrically inconsistent with area_m2"
            )
        roughness_m = float(section.get("roughness_m") if section.get("roughness_m") is not None else 0.003048)
        if min(area_m2, perimeter_m) <= 0 or roughness_m < 0:
            raise ValueError(f"Section {section_id} geometry must be positive and roughness non-negative")
        title = str(section.get("title") or f"DIAGRAM SECTION {section_id}")
        from_kind = str(node_by_id[int(section["from_node"])].get("kind", "")).lower()
        to_kind = str(node_by_id[int(section["to_node"])].get("kind", "")).lower()
        is_shaft = section.get("kind") == "shaft" or "shaft" in {from_kind, to_kind}
        if is_shaft:
            stack_height_m = float(
                section["stack_height_m"] if section.get("stack_height_m") is not None
                else stack_height_by_section.get(str(section_id), 0.0)
            )
            grate_area_m2 = float(section.get("grate_area_m2") or area_m2)
            typed_shaft_sections.append(ShaftSectionSpec(
                section_id, int(section["from_node"]), int(section["to_node"])
            ))
            typed_shafts.append(VentilationShaftSpec(
                shaft_id=section_id,
                title=title,
                length_ft=length_m * 3.280839895,
                area_sq_ft=area_m2 * 10.7639104167,
                perimeter_ft=perimeter_m * 3.280839895,
                grate_area_sq_ft=grate_area_m2 * 10.7639104167,
                stack_height_ft=stack_height_m * 3.280839895,
                subsegment_count=max(1, math.ceil(length_m / maximum_subsegment_length_m)),
                fan_type=int(section.get("fan_type") or 0),
                fan_on_time_seconds=float(section.get("fan_on_time_seconds") or 0.0),
                fan_off_time_seconds=float(section.get("fan_off_time_seconds") or 0.0),
                fan_direction=int(section.get("fan_direction") or 0),
            ))
            for field, supplied, value in (
                ("grate_area_m2", section.get("grate_area_m2") is not None, grate_area_m2),
                ("stack_height_m", section.get("stack_height_m") is not None, stack_height_m),
            ):
                if not supplied:
                    assumptions.append({"section_id": section_id, "field": field, "value": value, "requires_review": True})
        else:
            typed_sections.append(LineSectionSpec(
                section_id, int(section["from_node"]), int(section["to_node"])
            ))
            typed_segments.append(LineSegmentSpec(
                segment_id=section_id,
                title=title,
                length_ft=length_m * 3.280839895,
                area_sq_ft=area_m2 * 10.7639104167,
                perimeters_ft=(perimeter_m * 3.280839895,),
                roughness_ft=(roughness_m * 3.280839895,),
                subsegment_count=max(1, math.ceil(length_m / maximum_subsegment_length_m)),
                stack_height_ft=stack_height_by_section.get(str(section_id), 0.0) * 3.280839895,
            ))
        for field, supplied, value in (
            ("area_m2", section.get("area_m2") is not None, area_m2),
            ("perimeter_m", section.get("perimeter_m") is not None, perimeter_m),
            ("roughness_m", section.get("roughness_m") is not None, roughness_m),
        ):
            if not supplied:
                assumptions.append({"section_id": section_id, "field": field, "value": value, "requires_review": True})

    typed_nodes = []
    for node_id in sorted(node_by_id):
        node = node_by_id[node_id]
        is_portal = str(node.get("kind", "")).lower() in {"portal", "shaft"} or degrees[node_id] == 1
        typed_nodes.append(NodeSpec(
            node_id=node_id,
            aerodynamic_type=0 if is_portal else 7,
            thermodynamic_type=3 if is_portal else 1,
            dry_bulb_deg_f=68.0 if is_portal else None,
            wet_bulb_deg_f=60.0 if is_portal else None,
            morning_dry_bulb_deg_f=68.0 if is_portal else None,
            morning_wet_bulb_deg_f=60.0 if is_portal else None,
            evening_dry_bulb_deg_f=68.0 if is_portal else None,
            evening_wet_bulb_deg_f=60.0 if is_portal else None,
        ))
    records = [build_form_1d_counts(
        len(typed_segments), len(typed_sections) + len(typed_shaft_sections),
        len(typed_shaft_sections), len(typed_nodes), len(branch_nodes),
        fan_types=_reviewed_fan_type_count,
    )]
    records.extend(item.render_form_2a() for item in typed_sections)
    records.extend(item.render_form_2b() for item in typed_shaft_sections)
    for item in typed_segments:
        records.extend(item.render_forms_3a_to_3e())
    for item in typed_shafts:
        records.extend(item.render_forms_5a_5b_5d(include_form_5c=_reviewed_fan_type_count > 0))
    for item in typed_nodes:
        records.extend(item.render_forms_6a_6b())
    records.extend(_reviewed_fan_records or [])
    raw = ("\r\n".join(records) + "\r\n").encode("windows-1252")
    return {
        "state": "record_preview",
        "ready_for_record_preview": True,
        "interpretation_validation": validation,
        "counts": {"line_sections": len(typed_sections), "line_segments": len(typed_segments), "ventilation_shafts": len(typed_shafts), "nodes": len(typed_nodes), "records": len(records)},
        "records_returned": min(len(records), preview_record_limit),
        "records_truncated": len(records) > preview_record_limit,
        "record_preview": [{"record": index + 1, "text": value} for index, value in enumerate(records[:preview_record_limit])],
        "complete_record_sha256": hashlib.sha256(raw).hexdigest(),
        "elevation_profile": elevation_profile,
        "assumptions": assumptions,
        "warnings": [
            "This is a partial Forms 1D, 2A-2B, 3A-3E, 5A-5B/5D, and 6A-6B preview, not a complete SES input.",
            *( [f"Branched nodes use aerodynamic type 7 (zero total pressure change) pending junction-model review: {branch_nodes}"] if branch_nodes else [] ),
            *( [f"Passive Form 5 shafts contain no active fan and require geometry/stack-height review: {[item.shaft_id for item in typed_shafts if not item.fan_type]}"] if any(not item.fan_type for item in typed_shafts) else [] ),
            *( [f"Fan types 1-{_reviewed_fan_type_count} are byte-preserved from the reviewed template; diagram references: {requested_fan_types}"] if _reviewed_fan_type_count else [] ),
            "Station labels are not converted into station-volume geometry unless section geometry is supplied.",
            "Portal temperatures and wall/air initial conditions use illustrative defaults requiring review.",
            *( [f"Gradient annotations were mapped to signed stack height using convention {positive_gradient_direction}; verify section orientation and reference elevation."] if gradient_sections else [] ),
        ],
        "ready_for_ses_execution": False,
        "engineering_validity_assessed": False,
    }


def preview_fan_type_record_block(
    settings: Settings, template_model_path: str, fan_type: int = 1
) -> dict:
    """Extract one complete Form 7A-7B fan type block without altering its records."""
    if fan_type < 1:
        raise ValueError("fan_type must be positive")
    model = inspect_model(settings, template_model_path)
    matches = [item for item in model["fan_types"] if item["fan_type"] == fan_type]
    if not matches:
        raise ValueError(f"Unknown fan type {fan_type}")
    selected = matches[0]
    start = selected["source"]["line"]
    end = max(selected["curve_source_lines"])
    path = Path(model["source"])
    lines = path.read_bytes().decode("windows-1252", errors="strict").splitlines()
    records = lines[start - 1:end]
    encoded = ("\r\n".join(records) + "\r\n").encode("windows-1252")
    return {
        "template_model": str(path),
        "fan_type": fan_type,
        "title": selected["title"],
        "source_lines": {"from": start, "to": end},
        "record_count": len(records),
        "records": records,
        "record_block_sha256": hashlib.sha256(encoded).hexdigest(),
        "parsed_summary": {
            "reference_air_density_lb_per_cu_ft": selected["reference_air_density_lb_per_cu_ft"],
            "run_up_time_seconds": selected["run_up_time_seconds"],
            "lower_flow_limit_cfm": selected["lower_flow_limit_cfm"],
            "upper_flow_limit_cfm": selected["upper_flow_limit_cfm"],
            "curve_points": selected["curve_points"],
        },
        "reuse_policy": "byte_preserved_template_block",
        "requires_engineering_review": True,
    }


def preview_network_from_diagram_with_reviewed_fans(
    settings: Settings,
    nodes: list[dict],
    sections: list[dict],
    default_tunnel_internal_diameter_m: float = 5.8,
    maximum_subsegment_length_m: float = 75.0,
    preview_record_limit: int = 100,
    fan_template_model_path: str | None = None,
    positive_gradient_direction: str = "from_node_to_node_rise",
    reference_node_id: int | None = None,
    reference_elevation_m: float = 0.0,
) -> dict:
    requested = sorted({
        int(section.get("fan_type", 0)) for section in sections
        if section.get("fan_type") not in {None, 0}
    })
    reviewed_records: list[str] = []
    reviewed_count = 0
    fan_provenance = []
    if requested:
        if not fan_template_model_path:
            return preview_network_from_diagram_interpretation(
                nodes, sections, default_tunnel_internal_diameter_m,
                maximum_subsegment_length_m, preview_record_limit,
                positive_gradient_direction, reference_node_id, reference_elevation_m,
            )
        reviewed_count = max(requested)
        for fan_type in range(1, reviewed_count + 1):
            block = preview_fan_type_record_block(settings, fan_template_model_path, fan_type)
            reviewed_records.extend(block["records"])
            fan_provenance.append({
                "fan_type": fan_type, "title": block["title"],
                "record_block_sha256": block["record_block_sha256"],
                "source_lines": block["source_lines"],
            })
    result = preview_network_from_diagram_interpretation(
        nodes, sections, default_tunnel_internal_diameter_m,
        maximum_subsegment_length_m, preview_record_limit,
        positive_gradient_direction, reference_node_id, reference_elevation_m,
        reviewed_count, reviewed_records,
    )
    if result.get("ready_for_record_preview"):
        result["fan_template_model"] = fan_template_model_path
        result["fan_provenance"] = fan_provenance
    return result


def preview_twin_bore_network_records(
    route_length_km: float,
    station_spacing_km: float,
    tunnel_internal_diameter_m: float = 5.8,
    maximum_subsegment_length_m: float = 75.0,
    headway_seconds: float = 90.0,
    maximum_speed_kmh: float = 100.0,
    dwell_time_seconds: float = 30.0,
    station_length_m: float = 150.0,
    station_area_sq_ft: float = 700.0,
    preview_record_limit: int = 40,
) -> dict:
    if route_length_km <= 0 or station_spacing_km <= 0 or station_spacing_km > route_length_km:
        raise ValueError("Route length and station spacing must be positive and consistent")
    if tunnel_internal_diameter_m <= 0 or maximum_subsegment_length_m <= 0:
        raise ValueError("Tunnel diameter and subsegment length must be positive")
    if headway_seconds <= 0 or maximum_speed_kmh <= 0 or dwell_time_seconds < 0:
        raise ValueError("Headway/speed must be positive and dwell non-negative")
    if station_length_m <= 0 or station_area_sq_ft <= 0 or station_length_m >= station_spacing_km * 1000:
        raise ValueError("Station length/area must be positive and station length must be less than spacing")
    if not 1 <= preview_record_limit <= 1000:
        raise ValueError("preview_record_limit must be between 1 and 1000")
    chainages = [0.0]
    position = station_spacing_km
    while position < route_length_km - 1e-9:
        chainages.append(round(position, 9))
        position += station_spacing_km
    if not math.isclose(chainages[-1], route_length_km):
        chainages.append(route_length_km)
    area_m2 = math.pi * tunnel_internal_diameter_m**2 / 4
    perimeter_m = math.pi * tunnel_internal_diameter_m
    area_ft2 = area_m2 * 10.7639104167
    perimeter_ft = perimeter_m * 3.280839895
    sections = []
    segments = []
    nodes = []
    bore_sections: list[list[LineSectionSpec]] = []
    for bore_index, (section_base, node_base, direction) in enumerate(
        ((100, 100, "direction_1"), (200, 200, "direction_2")), 1
    ):
        elements = []
        for station_index in range(len(chainages)):
            terminal = station_index in {0, len(chainages) - 1}
            elements.append(("station", station_index + 1, station_length_m / 2 if terminal else station_length_m))
            if station_index < len(chainages) - 1:
                tunnel_length_m = (chainages[station_index + 1] - chainages[station_index]) * 1000 - station_length_m
                elements.append(("tunnel", station_index + 1, tunnel_length_m))
        for node_index in range(len(elements) + 1):
            endpoint = node_index in {0, len(elements)}
            nodes.append(NodeSpec(
                node_id=node_base + node_index + 1,
                aerodynamic_type=0 if endpoint else 7,
                thermodynamic_type=3 if endpoint else 1,
                dry_bulb_deg_f=68.0 if endpoint else None,
                wet_bulb_deg_f=60.0 if endpoint else None,
                morning_dry_bulb_deg_f=68.0 if endpoint else None,
                morning_wet_bulb_deg_f=60.0 if endpoint else None,
                evening_dry_bulb_deg_f=68.0 if endpoint else None,
                evening_wet_bulb_deg_f=60.0 if endpoint else None,
            ))
        current_bore_sections = []
        for index, (element_type, element_number, length_m) in enumerate(elements):
            section_id = section_base + index + 1
            section = LineSectionSpec(section_id, node_base + index + 1, node_base + index + 2)
            sections.append(section)
            current_bore_sections.append(section)
            if element_type == "station":
                segments.append(LineSegmentSpec(
                    segment_id=section_id,
                    title=f"{direction.upper()} STATION {element_number}",
                    length_ft=length_m * 3.280839895,
                    area_sq_ft=station_area_sq_ft,
                    perimeters_ft=(78.6, 38.7),
                    roughness_ft=(0.0292, 0.0312),
                    subsegment_count=max(1, math.ceil(length_m / 25.0)),
                ))
            else:
                segments.append(LineSegmentSpec(
                    segment_id=section_id,
                    title=f"{direction.upper()} TUNNEL {element_number} TO {element_number + 1}",
                    length_ft=length_m * 3.280839895,
                    area_sq_ft=area_ft2,
                    perimeters_ft=(perimeter_ft,),
                    roughness_ft=(0.01,),
                    subsegment_count=math.ceil(length_m / maximum_subsegment_length_m),
                ))
        bore_sections.append(current_bore_sections)
    # SES expects one connected aerodynamic system. A single conceptual cross-passage
    # connects the otherwise separate bores; additional project passages remain future input.
    middle_station_element_index = 2 * (len(chainages) // 2)
    sections.append(LineSectionSpec(900, 100 + middle_station_element_index + 1, 200 + middle_station_element_index + 1))
    cross_passage_diameter_m = 3.0
    cross_passage_area_ft2 = math.pi * cross_passage_diameter_m**2 / 4 * 10.7639104167
    # Use a small margin above the theoretical circular minimum so fixed-field
    # rounding cannot make P² < 4πA in SES input verification.
    cross_passage_perimeter_ft = math.pi * cross_passage_diameter_m * 3.280839895 * 1.01
    segments.append(LineSegmentSpec(
        segment_id=900,
        title="CONCEPTUAL MID-ROUTE CROSS PASSAGE",
        length_ft=15.0 * 3.280839895,
        area_sq_ft=cross_passage_area_ft2,
        perimeters_ft=(cross_passage_perimeter_ft,),
        roughness_ft=(0.01,),
        subsegment_count=1,
    ))
    records = [build_form_1d_counts(len(segments), len(sections), 0, len(nodes))]
    records.extend(section.render_form_2a() for section in sections)
    for segment in segments:
        records.extend(segment.render_forms_3a_to_3e())
    for node in nodes:
        records.extend(node.render_forms_6a_6b())
    route_length_ft = route_length_km * 3280.839895
    intermediate_chainages_ft = tuple(value * 3280.839895 for value in chainages[1:-1])
    routes = [
        TrainRouteSpec(
            title="DIRECTION 1 ROUTE",
            scheduling_origin_ft=0.0,
            track_end_location_ft=route_length_ft,
            maximum_speed_mph=maximum_speed_kmh * 0.6213711922,
            headway_seconds=headway_seconds,
            stop_locations_ft=intermediate_chainages_ft,
            dwell_time_seconds=dwell_time_seconds,
            section_sequence=tuple(section.section_id for section in bore_sections[0]),
            route_entry_distance_ft=0.0,
        ),
        TrainRouteSpec(
            title="DIRECTION 2 ROUTE",
            scheduling_origin_ft=route_length_ft,
            track_end_location_ft=route_length_ft * 2,
            maximum_speed_mph=maximum_speed_kmh * 0.6213711922,
            headway_seconds=headway_seconds,
            stop_locations_ft=tuple(route_length_ft + value for value in intermediate_chainages_ft),
            dwell_time_seconds=dwell_time_seconds,
            section_sequence=tuple(-section.section_id for section in reversed(bore_sections[1])),
            route_entry_distance_ft=route_length_ft,
        ),
    ]
    for route in routes:
        records.extend(route.render_forms_8a_to_8f())
    encoded = ("\r\n".join(records) + "\r\n").encode("windows-1252")
    return {
        "scope": "Forms 1D, 2A, and 3A-3E interstation preview only",
        "station_chainages_km": chainages,
        "station_count": len(chainages),
        "bore_count": 2,
        "line_section_count": len(sections),
        "line_segment_count": len(segments),
        "node_count": len(nodes),
        "train_route_count": len(routes),
        "record_count": len(records),
        "records_returned": min(len(records), preview_record_limit),
        "records_truncated": len(records) > preview_record_limit,
        "record_preview": [
            {"record": index + 1, "text": record}
            for index, record in enumerate(records[:preview_record_limit])
        ],
        "complete_record_sha256": hashlib.sha256(encoded).hexdigest(),
        "assumptions": [
            {"field": "tunnel_internal_diameter_m", "value": tunnel_internal_diameter_m, "requires_review": True},
            {"field": "roughness_ft", "value": 0.01, "requires_review": True},
            {"field": "initial_wall_temperature_deg_f", "value": 68.0, "requires_review": True},
            {"field": "initial_dry_bulb_deg_f", "value": 68.0, "requires_review": True},
            {"field": "initial_wet_bulb_deg_f", "value": 60.0, "requires_review": True},
            {"field": "station_length_m", "value": station_length_m, "requires_review": True},
            {"field": "station_area_sq_ft", "value": station_area_sq_ft, "requires_review": True},
            {"field": "station_perimeters_ft", "value": [78.6, 38.7], "requires_review": True},
            {"field": "station_roughness_ft", "value": [0.0292, 0.0312], "requires_review": True},
            {"field": "cross_passage_count", "value": 1, "requires_review": True},
            {"field": "cross_passage_length_m", "value": 15.0, "requires_review": True},
            {"field": "cross_passage_internal_diameter_m", "value": 3.0, "requires_review": True},
            {"field": "cross_passage_perimeter_margin_percent", "value": 1.0, "requires_review": True},
        ],
        "warnings": [
            "Station trackway volumes use illustrative geometry derived from the supplied normal-operation sample.",
            "Forms 1B-1C, 1E-1G, 4-5, 7, 9-13, train definitions, ventilation, and controls are not included.",
            "This preview is not a complete SES input and cannot be executed.",
        ],
        "ready_for_ses_execution": False,
        "engineering_validity_assessed": False,
    }


def preview_train_type_record_block(
    settings: Settings,
    template_model_path: str,
    train_type: int = 1,
) -> dict:
    """Extract a complete verified Form 9 block for preservation in a generated draft."""
    model = inspect_model(settings, template_model_path)
    train_types = model["train_types"]
    matches = [item for item in train_types if item["train_type"] == train_type]
    if not matches:
        raise ValueError(f"Unknown train type {train_type}")
    selected = matches[0]
    start = selected["source"]["line"]
    following_lines = [
        item["source"]["line"] for item in train_types
        if item["source"]["line"] > start
    ]
    following_lines.extend(
        item["source"]["line"] for item in model["initial_trains"]
        if item["source"]["line"] > start
    )
    print_line = model["print_control"]["source"]["line"]
    if print_line > start:
        following_lines.append(print_line)
    if not following_lines:
        raise ValueError("Could not determine the end of the Form 9 block")
    end = min(following_lines) - 1
    path = Path(model["source"])
    lines = path.read_bytes().decode("windows-1252", errors="strict").splitlines()
    records = lines[start - 1:end]
    encoded = ("\r\n".join(records) + "\r\n").encode("windows-1252")
    return {
        "template_model": str(path),
        "train_type": train_type,
        "title": selected["title"],
        "source_lines": {"from": start, "to": end},
        "record_count": len(records),
        "records": records,
        "record_block_sha256": hashlib.sha256(encoded).hexdigest(),
        "parsed_summary": {
            "car_count": selected["car_count"],
            "powered_car_count": selected["powered_car_count"],
            "length_ft": selected["length_ft"],
            "frontal_area_sq_ft": selected["frontal_area_sq_ft"],
            "controller_option": selected["propulsion"]["controller_option"] if selected["propulsion"] else None,
            "acceleration_deceleration": selected["acceleration_deceleration"],
        },
        "reuse_policy": "byte_preserved_template_block",
        "requires_engineering_review": True,
        "warnings": [
            "The block is preserved from the selected template; it is not derived from the conceptual train defaults.",
            "Traction, braking, resistance, heat-release, aerodynamic, and passenger assumptions require project review.",
        ],
    }
