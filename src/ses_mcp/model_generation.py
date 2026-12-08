from __future__ import annotations

import math

from .config import Settings
from .input_model import inspect_model


def draft_metro_model_spec(
    project_name: str = "Untitled metro concept",
    route_length_km: float | None = None,
    station_spacing_km: float | None = None,
    headway_seconds: float | None = None,
    maximum_speed_kmh: float | None = None,
    use_reasonable_defaults: bool = True,
    sketch_description: str | None = None,
    tunnel_internal_diameter_m: float | None = None,
    station_length_m: float | None = None,
    dwell_time_seconds: float | None = None,
    acceleration_m_per_s2: float | None = None,
    service_deceleration_m_per_s2: float | None = None,
    train_length_m: float | None = None,
    train_mass_tonnes: float | None = None,
    gradient_percent: float | None = None,
) -> dict:
    """Create an assumption-aware conceptual metro specification; does not write SES input."""
    core = {
        "route_length_km": route_length_km,
        "station_spacing_km": station_spacing_km,
        "headway_seconds": headway_seconds,
        "maximum_speed_kmh": maximum_speed_kmh,
    }
    missing = [name for name, value in core.items() if value is None]
    questions = []
    labels = {
        "route_length_km": "What is the end-to-end route length?",
        "station_spacing_km": "What station spacing or station chainages should be used?",
        "headway_seconds": "What service headway should be modelled?",
        "maximum_speed_kmh": "What maximum train speed should be used?",
    }
    for name in missing:
        questions.append({"field": name, "priority": "required", "question": labels[name]})
    if missing:
        return {
            "project_name": project_name,
            "state": "needs_core_data",
            "missing_required_fields": missing,
            "questions": questions,
            "sketch_description": sketch_description,
            "ready_for_ses_generation": False,
            "engineering_validity_assessed": False,
        }

    assert route_length_km is not None
    assert station_spacing_km is not None
    assert headway_seconds is not None
    assert maximum_speed_kmh is not None
    if route_length_km <= 0 or station_spacing_km <= 0:
        raise ValueError("Route length and station spacing must be positive")
    if station_spacing_km > route_length_km:
        raise ValueError("Station spacing must not exceed route length")
    if headway_seconds <= 0 or maximum_speed_kmh <= 0:
        raise ValueError("Headway and maximum speed must be positive")

    defaults = {
        "tunnel_internal_diameter_m": 5.8,
        "station_length_m": 150.0,
        "dwell_time_seconds": 30.0,
        "acceleration_m_per_s2": 1.0,
        "service_deceleration_m_per_s2": 1.1,
        "train_length_m": 120.0,
        "train_mass_tonnes": 200.0,
        "gradient_percent": 0.0,
    }
    supplied = {
        "tunnel_internal_diameter_m": tunnel_internal_diameter_m,
        "station_length_m": station_length_m,
        "dwell_time_seconds": dwell_time_seconds,
        "acceleration_m_per_s2": acceleration_m_per_s2,
        "service_deceleration_m_per_s2": service_deceleration_m_per_s2,
        "train_length_m": train_length_m,
        "train_mass_tonnes": train_mass_tonnes,
        "gradient_percent": gradient_percent,
    }
    assumptions = []
    unresolved = []
    values = {}
    for field, default in defaults.items():
        if supplied[field] is not None:
            values[field] = supplied[field]
        elif use_reasonable_defaults:
            values[field] = default
            assumptions.append({
                "field": field, "value": default, "status": "illustrative_default",
                "requires_review": True,
            })
        else:
            unresolved.append(field)
            questions.append({
                "field": field, "priority": "required_for_generation",
                "question": f"Provide {field.replace('_', ' ')} or enable reasonable defaults.",
            })

    chainages = [0.0]
    position = station_spacing_km
    while position < route_length_km - 1e-9:
        chainages.append(round(position, 6))
        position += station_spacing_km
    if not math.isclose(chainages[-1], route_length_km):
        chainages.append(route_length_km)
    stations = [
        {"station_id": index + 1, "name": f"Station {index + 1}", "chainage_km": chainage}
        for index, chainage in enumerate(chainages)
    ]
    interstations = [
        {
            "segment_id": index + 1,
            "from_station_id": index + 1,
            "to_station_id": index + 2,
            "length_km": round(chainages[index + 1] - chainages[index], 6),
        }
        for index in range(len(chainages) - 1)
    ]

    diameter = values.get("tunnel_internal_diameter_m")
    cross_section = None
    if diameter is not None:
        cross_section = {
            "shape": "conceptual_circular_bore",
            "internal_diameter_m": diameter,
            "area_m2": round(math.pi * diameter**2 / 4, 3),
            "wetted_perimeter_m": round(math.pi * diameter, 3),
            "area_ft2": round(math.pi * diameter**2 / 4 * 10.7639104167, 3),
            "wetted_perimeter_ft": round(math.pi * diameter * 3.280839895, 3),
        }

    questions.extend([
        {"field": "ventilation_strategy", "priority": "required_for_generation", "question": "What normal and emergency ventilation arrangement should be represented?"},
        {"field": "station_geometry", "priority": "review", "question": "Are stations separate enlarged volumes, platform tunnels, or equivalent line sections?"},
        {"field": "train_performance", "priority": "review", "question": "Can manufacturer traction, braking, drag, and heat-release data replace the illustrative train defaults?"},
        {"field": "alignment", "priority": "review", "question": "Can a plan/profile sketch or station chainage and gradient table be supplied?"},
    ])

    return {
        "project_name": project_name,
        "state": "concept_draft",
        "source": {"text_specification": True, "sketch_description": sketch_description},
        "layout": {
            "configuration": "twin_bore_single_track",
            "route_length_km": route_length_km,
            "stations": stations,
            "station_count": len(stations),
            "interstations": interstations,
            "directional_routes": 2,
            "cross_section": cross_section,
            "gradient_percent": values.get("gradient_percent"),
        },
        "service": {
            "headway_seconds": headway_seconds,
            "trains_per_hour_per_direction": round(3600 / headway_seconds, 3),
            "maximum_speed_kmh": maximum_speed_kmh,
            "maximum_speed_m_per_s": round(maximum_speed_kmh / 3.6, 3),
            "dwell_time_seconds": values.get("dwell_time_seconds"),
        },
        "illustrative_train": {
            "length_m": values.get("train_length_m"),
            "mass_tonnes": values.get("train_mass_tonnes"),
            "acceleration_m_per_s2": values.get("acceleration_m_per_s2"),
            "service_deceleration_m_per_s2": values.get("service_deceleration_m_per_s2"),
        },
        "station_length_m": values.get("station_length_m"),
        "assumptions": assumptions,
        "unresolved_fields": unresolved,
        "questions": questions,
        "next_step": "Review assumptions and select a verified SES template before generating fixed-width SES records.",
        "ready_for_ses_generation": False,
        "engineering_validity_assessed": False,
        "warnings": [
            "Illustrative defaults are planning assumptions, not project design data.",
            "No SES input file has been generated or executed.",
        ],
    }


def assess_metro_generation_template(
    settings: Settings,
    template_model_path: str,
    target_station_count: int = 9,
    target_directional_routes: int = 2,
) -> dict:
    """Assess a parsed SES model as a structural reference for guided metro generation."""
    if target_station_count < 2:
        raise ValueError("target_station_count must be at least 2")
    if target_directional_routes not in {1, 2}:
        raise ValueError("target_directional_routes must be 1 or 2")
    model = inspect_model(settings, template_model_path)
    routes = model["train_routes"]
    counts = model["counts"]
    stop_counts = [len(route.get("scheduled_stops", [])) for route in routes]
    route_lengths = []
    for route in routes:
        sections = route.get("track_sections", [])
        if sections:
            start = route.get("scheduling_origin_ft", 0.0)
            end = sections[-1].get("end_location_ft", start)
            route_lengths.append(abs(end - start))
    criteria = [
        {
            "criterion": "complete_parser_coverage",
            "passed": bool(model["coverage"]["complete"]),
            "evidence": model["coverage"],
        },
        {
            "criterion": "directional_route_count",
            "passed": len(routes) == target_directional_routes,
            "evidence": {"template": len(routes), "target": target_directional_routes},
        },
        {
            "criterion": "train_definition_available",
            "passed": counts["train_types"] >= 1,
            "evidence": {"train_types": counts["train_types"]},
        },
        {
            "criterion": "network_and_node_definition_available",
            "passed": counts["line_sections"] >= 1 and counts["nodes"] >= 2,
            "evidence": {"line_sections": counts["line_sections"], "nodes": counts["nodes"]},
        },
        {
            "criterion": "station_stop_pattern_available",
            "passed": bool(stop_counts) and max(stop_counts) >= 1,
            "evidence": {"scheduled_stops_per_route": stop_counts, "target_station_count": target_station_count},
        },
    ]
    blocking = [item["criterion"] for item in criteria if not item["passed"]]
    suitability = "structural_reference" if not blocking else "not_suitable"
    return {
        "template_model": model["source"],
        "suitability": suitability,
        "criteria": criteria,
        "blocking_criteria": blocking,
        "template_summary": {
            "titles": model["titles"],
            "counts": counts,
            "route_titles": [route.get("title") for route in routes],
            "scheduled_stops_per_route": stop_counts,
            "route_lengths_ft": route_lengths,
            "fan_types": counts["fan_types"],
            "ventilation_shafts": counts["ventilation_shafts"],
            "unsteady_heat_sources": counts["unsteady_heat_sources"],
        },
        "record_strategy": {
            "regenerate": [
                "Forms 1D-1G counts",
                "Forms 2A-3F network, geometry, nodes, and junctions",
                "Forms 8A-8F routes, schedules, stops, and section sequences",
                "Form 11 initial trains",
                "Form 13 program controls",
            ],
            "adapt_after_review": [
                "Forms 4A-4B steady and unsteady heat sources",
                "Forms 5A-6B shafts, fans, and fan curves",
                "Forms 9A-9L train, propulsion, resistance, and control data",
                "Form 10 environmental control zones",
                "Form 12 print controls",
            ],
            "preserve": [
                "Only comments or records proven independent of regenerated entity IDs",
            ],
        },
        "warnings": [
            "Suitability means structural reference only; geometry and entity IDs cannot be scaled by text substitution.",
            "Template ventilation and train data are not project defaults and require engineering review.",
            "No SES input file has been generated or executed.",
        ],
        "recommended_next_step": (
            "Build a dedicated record writer from the verified template grammar and prove an unchanged round trip before generating the target network."
            if suitability == "structural_reference" else
            "Select a different template with complete parsing, the target route count, train data, and scheduled stops."
        ),
        "ready_for_generation": False,
        "engineering_validity_assessed": False,
    }
