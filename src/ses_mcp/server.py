from __future__ import annotations

import sys

import anyio
import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP
from mcp.shared.message import SessionMessage

from .config import load_settings
from .installation import installation_info
from .input_model import inspect_model as inspect_input_model
from .runner import list_run_artifacts as artifact_listing
from .runner import get_run_status as managed_run_status
from .runner import cancel_run as cancel_managed_run
from .runner import run_simulation as execute_simulation
from .results import compare_runs as compare_managed_runs
from .results import read_run_results
from .results import read_time_history as read_detailed_time_history
from .results import analyze_time_history as analyze_detailed_time_history
from .results import rank_time_history_extrema as rank_detailed_time_history_extrema
from .results import compare_partition_extrema as compare_detailed_partition_extrema
from .results import compare_time_histories as compare_detailed_time_histories
from .validation import validate_input as validate_model_input
from .scenarios import create_scenario as create_controlled_scenario
from .studies import get_parameter_study_status as parameter_study_status
from .studies import run_parameter_study as start_parameter_study
from .studies import run_fire_parameter_study as start_fire_parameter_study
from .studies import summarize_parameter_study as summarize_managed_parameter_study
from .reports import export_screening_report as export_managed_screening_report
from .reports import list_screening_reports as list_managed_screening_reports
from .reports import read_screening_report as read_managed_screening_report
from .model_generation import draft_metro_model_spec as create_metro_model_draft
from .model_generation import assess_metro_generation_template as assess_metro_template
from .fixed_width import verify_template_round_trip as verify_fixed_width_template
from .network_records import preview_twin_bore_network_records as preview_metro_network
from .network_records import preview_train_type_record_block as preview_train_records
from .network_records import preview_network_from_diagram_with_reviewed_fans as preview_diagram_network
from .network_records import preview_fan_type_record_block as preview_fan_records
from .network_records import preview_train_routes_from_diagram_profile as preview_diagram_routes
from .generated_models import generate_experimental_metro_input as generate_metro_input
from .generated_models import generate_experimental_diagram_input as generate_diagram_input
from .generated_models import generate_experimental_input_from_conversion_plan as generate_from_diagram_plan
from .network_diagrams import (
    inspect_network_diagram as inspect_diagram,
    list_network_diagram_examples as list_diagram_examples,
    validate_network_diagram_interpretation as validate_diagram_interpretation,
    assess_network_diagram_ancillaries as assess_diagram_ancillaries,
    build_network_diagram_conversion_plan as build_diagram_conversion_plan,
    list_network_diagram_conversion_plans as list_diagram_conversion_plans,
    read_network_diagram_conversion_plan as read_diagram_conversion_plan,
    resolve_network_diagram_elevations as resolve_diagram_elevations,
    build_diagram_model_crosscheck_manifest as build_diagram_crosscheck,
)
from . import source_knowledge
from .diagram_extraction import extract_network_diagram_pdf_evidence as extract_diagram_pdf_evidence
from .diagram_extraction import list_network_diagram_catalogs as list_diagram_catalogs
from .diagram_extraction import read_network_diagram_catalog as read_diagram_catalog
from .topology_drafting import (
    draft_paired_route_topology_from_catalog as draft_paired_topology,
    draft_shared_route_topology_from_catalog as draft_shared_topology,
    extend_topology_draft_with_catalog_sections as extend_topology_with_catalog,
    orient_topology_draft_routes as orient_topology_routes,
    approve_topology_draft_to_conversion_plan as approve_topology_draft,
)

server = FastMCP(
    "ses-4.1",
    instructions=(
        "Use get_installation_info before the first simulation. SES results are engineering estimates; "
        "a successful run is not proof of physical validity or standards compliance."
    ),
)


@server.tool()
def get_installation_info() -> dict:
    """Check the configured SES 4.1 executable, auxiliary files, runtime evidence, and writable run location."""
    return installation_info(load_settings())


@server.tool()
def inspect_model(model_path: str) -> dict:
    """Inspect supported SES input forms without changing or executing the model; reports explicit parser coverage."""
    return inspect_input_model(load_settings(), model_path)


@server.tool()
def validate_input(model_path: str) -> dict:
    """Run static SES record, range, count, and cross-reference checks without executing the solver."""
    return validate_model_input(load_settings(), model_path)


@server.tool()
def create_scenario(
    baseline_model_path: str,
    integration_time_step_seconds: float | None = None,
    maximum_simulation_time_seconds: float | None = None,
    shaft_id: int | None = None,
    fan_type: int | None = None,
    fan_on_time_seconds: float | None = None,
    fan_off_time_seconds: float | None = None,
    fan_direction: int | None = None,
    heat_source_index: int | None = None,
    fire_sensible_heat_btu_per_hr: float | None = None,
    fire_on_time_seconds: float | None = None,
    fire_off_time_seconds: float | None = None,
    fire_flame_temperature_deg_f: float | None = None,
    fire_area_sq_ft: float | None = None,
) -> dict:
    """Create a separate validated model with supported Form 4B fire, Form 5C fan, and Form 13 changes."""
    return create_controlled_scenario(
        load_settings(),
        baseline_model_path,
        integration_time_step_seconds,
        maximum_simulation_time_seconds,
        shaft_id,
        fan_type,
        fan_on_time_seconds,
        fan_off_time_seconds,
        fan_direction,
        heat_source_index,
        fire_sensible_heat_btu_per_hr,
        fire_on_time_seconds,
        fire_off_time_seconds,
        fire_flame_temperature_deg_f,
        fire_area_sq_ft,
    )


@server.tool()
def run_parameter_study(
    baseline_model_path: str,
    integration_time_steps_seconds: list[float],
    maximum_simulation_time_seconds: float | None = None,
) -> dict:
    """Create and run 2-10 integration-timestep scenarios sequentially in isolated run directories."""
    return start_parameter_study(
        load_settings(),
        baseline_model_path,
        integration_time_steps_seconds,
        maximum_simulation_time_seconds,
    )


@server.tool()
def get_parameter_study_status(study_id: str) -> dict:
    """Return persisted case, scenario, and run status for a managed parameter study."""
    return parameter_study_status(load_settings(), study_id)


@server.tool()
def run_fire_parameter_study(
    baseline_model_path: str,
    heat_source_index: int,
    heat_release_rates_btu_per_hr: list[float],
) -> dict:
    """Create and run 2-10 fire heat-release-rate scenarios sequentially."""
    return start_fire_parameter_study(
        load_settings(), baseline_model_path, heat_source_index, heat_release_rates_btu_per_hr
    )


@server.tool()
def summarize_parameter_study(
    study_id: str,
    quantity: str,
    section_id: int,
    partition: str,
    time_from: float | None = None,
    time_to: float | None = None,
    threshold: float | None = None,
    threshold_direction: str = "above",
) -> dict:
    """Summarize per-case extrema, threshold timing, failures, and peak trend for a completed study."""
    return summarize_managed_parameter_study(
        load_settings(), study_id, quantity, section_id, partition,
        time_from, time_to, threshold, threshold_direction,
    )


@server.tool()
def run_simulation(model_path: str, timeout_seconds: float | None = None) -> dict:
    """Run an allowed SES input model from an immutable copy in a unique run directory."""
    return execute_simulation(load_settings(), model_path, timeout_seconds)


@server.tool()
def get_run_status(run_id: str, log_tail_chars: int = 4000) -> dict:
    """Read persisted lifecycle state, solver markers, elapsed time, and bounded logs for a managed run."""
    return managed_run_status(load_settings(), run_id, log_tail_chars)


@server.tool()
def cancel_run(run_id: str) -> dict:
    """Request cancellation of only the active SES process belonging to a managed run."""
    return cancel_managed_run(load_settings(), run_id)


@server.tool()
def list_run_artifacts(run_id: str) -> dict:
    """List the files produced by a managed SES run."""
    return artifact_listing(load_settings(), run_id)


@server.tool()
def read_results(
    run_id: str,
    quantity: str | None = None,
    partition: str | None = None,
    limit: int = 100,
) -> dict:
    """Read verified SES summary results for airflow, velocity, or dry-bulb temperature from a managed run."""
    return read_run_results(load_settings(), run_id, quantity, partition, limit)


@server.tool()
def read_time_history(
    run_id: str,
    quantity: str | None = None,
    section_id: int | None = None,
    partition: str | None = None,
    time_from: float | None = None,
    time_to: float | None = None,
    limit: int = 1000,
) -> dict:
    """Read bounded detailed SES timestep results with entity, partition, unit, time, and provenance."""
    return read_detailed_time_history(
        load_settings(), run_id, quantity, section_id, partition, time_from, time_to, limit
    )


@server.tool()
def analyze_time_history(
    run_id: str,
    quantity: str,
    section_id: int,
    partition: str,
    time_from: float | None = None,
    time_to: float | None = None,
    threshold: float | None = None,
    threshold_direction: str = "above",
) -> dict:
    """Return detailed-history extrema and first sampled threshold attainment for one SES partition."""
    return analyze_detailed_time_history(
        load_settings(), run_id, quantity, section_id, partition,
        time_from, time_to, threshold, threshold_direction,
    )


@server.tool()
def rank_time_history_extrema(
    run_id: str,
    quantity: str,
    direction: str = "maximum",
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
    limit: int = 10,
) -> dict:
    """Rank SES partitions by sampled maximum or minimum for a detailed quantity."""
    return rank_detailed_time_history_extrema(
        load_settings(), run_id, quantity, direction,
        time_from, time_to, section_id, limit,
    )


@server.tool()
def compare_partition_extrema(
    baseline_run_id: str,
    candidate_run_id: str,
    quantity: str,
    direction: str = "maximum",
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
    limit: int = 10,
) -> dict:
    """Rank compatible SES partitions by change in sampled maximum or minimum."""
    return compare_detailed_partition_extrema(
        load_settings(), baseline_run_id, candidate_run_id, quantity, direction,
        time_from, time_to, section_id, limit,
    )


@server.tool()
def export_screening_report(
    run_id: str,
    quantity: str,
    candidate_run_id: str | None = None,
    direction: str = "maximum",
    time_from: float | None = None,
    time_to: float | None = None,
    section_id: int | None = None,
    limit: int = 25,
) -> dict:
    """Export a managed network ranking or spatial comparison report as JSON and CSV."""
    return export_managed_screening_report(
        load_settings(), run_id, quantity, candidate_run_id, direction,
        time_from, time_to, section_id, limit,
    )


@server.tool()
def list_screening_reports(limit: int = 50) -> dict:
    """List the newest managed JSON/CSV screening report exports."""
    return list_managed_screening_reports(load_settings(), limit)


@server.tool()
def read_screening_report(report_id: str, row_limit: int = 100) -> dict:
    """Read one managed screening report with bounded ranked rows and file hashes."""
    return read_managed_screening_report(load_settings(), report_id, row_limit)


@server.tool()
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
    """Draft a reviewable twin-bore metro specification from sparse user data and explicit defaults."""
    return create_metro_model_draft(
        project_name, route_length_km, station_spacing_km, headway_seconds,
        maximum_speed_kmh, use_reasonable_defaults, sketch_description,
        tunnel_internal_diameter_m, station_length_m, dwell_time_seconds,
        acceleration_m_per_s2, service_deceleration_m_per_s2,
        train_length_m, train_mass_tonnes, gradient_percent,
    )


@server.tool()
def assess_metro_generation_template(
    template_model_path: str,
    target_station_count: int = 9,
    target_directional_routes: int = 2,
) -> dict:
    """Assess an allowed SES model as a structural template for guided metro generation."""
    return assess_metro_template(
        load_settings(), template_model_path, target_station_count, target_directional_routes
    )


@server.tool()
def verify_template_round_trip(model_path: str) -> dict:
    """Prove that an allowed SES template survives an unchanged byte-identical writer round trip."""
    return verify_fixed_width_template(load_settings(), model_path)


@server.tool()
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
    """Preview typed network, node, and Form 8 route records for twin-bore interstation tunnels."""
    return preview_metro_network(
        route_length_km, station_spacing_km, tunnel_internal_diameter_m,
        maximum_subsegment_length_m, headway_seconds, maximum_speed_kmh,
        dwell_time_seconds, station_length_m, station_area_sq_ft, preview_record_limit,
    )


@server.tool()
def preview_train_type_record_block(
    template_model_path: str,
    train_type: int = 1,
) -> dict:
    """Preview a complete byte-preserved Form 9 train block from an allowed SES template."""
    return preview_train_records(load_settings(), template_model_path, train_type)


@server.tool()
def generate_experimental_metro_input(
    train_template_model_path: str,
    project_name: str,
    route_length_km: float,
    station_spacing_km: float,
    headway_seconds: float,
    maximum_speed_kmh: float,
    tunnel_internal_diameter_m: float = 5.8,
    station_length_m: float = 150.0,
    station_dwell_time_seconds: float = 30.0,
    maximum_simulation_time_seconds: float = 1800.0,
) -> dict:
    """Generate a managed, statically validated experimental twin-bore SES input draft."""
    return generate_metro_input(
        load_settings(), train_template_model_path, project_name,
        route_length_km, station_spacing_km, headway_seconds, maximum_speed_kmh,
        tunnel_internal_diameter_m, station_length_m, station_dwell_time_seconds,
        maximum_simulation_time_seconds,
    )


@server.tool()
def generate_experimental_diagram_input(
    train_template_model_path: str,
    project_name: str,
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
    default_tunnel_internal_diameter_m: float = 5.8,
    fan_template_model_path: str | None = None,
    maximum_simulation_time_seconds: float = 1800.0,
    reverse_section_ids: list[int] | None = None,
    reverse_reference_node_id: int | None = None,
    reverse_station_node_ids: list[int] | None = None,
) -> dict:
    """Generate a managed complete experimental SES input from a reviewed network diagram interpretation."""
    return generate_diagram_input(
        load_settings(), train_template_model_path, project_name, nodes, sections,
        forward_section_ids, reference_node_id, station_node_ids,
        reference_elevation_m, positive_gradient_direction, maximum_speed_kmh,
        headway_seconds, dwell_time_seconds, default_tunnel_internal_diameter_m,
        fan_template_model_path, maximum_simulation_time_seconds,
        reverse_section_ids, reverse_reference_node_id, reverse_station_node_ids,
    )


@server.tool()
def generate_experimental_input_from_conversion_plan(
    plan_id: str,
    train_template_model_path: str,
    station_node_ids: list[int] | None = None,
    reverse_station_node_ids: list[int] | None = None,
    maximum_speed_kmh: float = 100.0,
    headway_seconds: float = 90.0,
    dwell_time_seconds: float = 30.0,
    fan_template_model_path: str | None = None,
    maximum_simulation_time_seconds: float = 1800.0,
) -> dict:
    """Generate a managed experimental SES input directly from a ready conversion plan."""
    return generate_from_diagram_plan(
        load_settings(), plan_id, train_template_model_path,
        station_node_ids, reverse_station_node_ids, maximum_speed_kmh,
        headway_seconds, dwell_time_seconds, fan_template_model_path,
        maximum_simulation_time_seconds,
    )


@server.tool()
def list_network_diagram_examples(limit: int = 100) -> dict:
    """List configured PDF, Visio, and image network-diagram examples and matching exports."""
    return list_diagram_examples(load_settings(), limit)


@server.tool()
def inspect_network_diagram(diagram_path: str) -> dict:
    """Inspect a permitted diagram file and select the best related source for visual interpretation."""
    return inspect_diagram(load_settings(), diagram_path)


@server.tool()
def extract_network_diagram_pdf_evidence(diagram_path: str) -> dict:
    """Extract a managed vector-PDF section catalog and page annotation summary without inferring topology."""
    return extract_diagram_pdf_evidence(load_settings(), diagram_path)


@server.tool()
def list_network_diagram_catalogs(limit: int = 50) -> dict:
    """List managed PDF evidence catalogs available for topology drafting."""
    return list_diagram_catalogs(load_settings(), limit)


@server.tool()
def read_network_diagram_catalog(
    catalog_id: str, section_limit: int = 100, annotation_page_limit: int = 20
) -> dict:
    """Read bounded section and annotation evidence from one managed diagram catalog."""
    return read_diagram_catalog(load_settings(), catalog_id, section_limit, annotation_page_limit)


@server.tool()
def draft_paired_route_topology_from_catalog(
    catalog_id: str,
    project_name: str,
    route_a_section_ids: list[int],
    route_b_section_ids: list[int] | None = None,
    cross_connections: list[dict] | None = None,
    gradients_by_section: dict[str, float] | None = None,
) -> dict:
    """Draft reviewable paired-route nodes, connections and an SVG sketch from catalog geometry."""
    return draft_paired_topology(
        load_settings(), catalog_id, project_name, route_a_section_ids,
        route_b_section_ids, cross_connections, gradients_by_section,
    )


@server.tool()
def approve_topology_draft_to_conversion_plan(
    draft_id: str, ancillaries: list[dict] | None = None
) -> dict:
    """Accept a gradient-complete topology draft into the managed diagram conversion workflow."""
    return approve_topology_draft(load_settings(), draft_id, ancillaries)


@server.tool()
def draft_shared_route_topology_from_catalog(
    catalog_id: str,
    project_name: str,
    route_a_section_ids: list[int],
    route_b_section_ids: list[int],
    gradients_by_section: dict[str, float] | None = None,
    station_area_threshold_sq_ft: float = 500.0,
    reviewed_section_overrides: list[dict] | None = None,
) -> dict:
    """Propose shared-route topology, preserving explicit reviewed corrections to mislabeled source geometry."""
    return draft_shared_topology(
        load_settings(), catalog_id, project_name, route_a_section_ids,
        route_b_section_ids, gradients_by_section, station_area_threshold_sq_ft,
        reviewed_section_overrides,
    )


@server.tool()
def extend_topology_draft_with_catalog_sections(
    draft_id: str, new_nodes: list[dict], section_connections: list[dict]
) -> dict:
    """Attach visually reviewed catalog-backed passive branches to an immutable topology draft."""
    return extend_topology_with_catalog(load_settings(), draft_id, new_nodes, section_connections)


@server.tool()
def orient_topology_draft_routes(
    draft_id: str, route_directions: list[str], negate_route_gradients: bool = False,
    review_note: str = "",
) -> dict:
    """Apply reviewed travel and source-gradient directions to a new immutable topology draft."""
    return orient_topology_routes(
        load_settings(), draft_id, route_directions, negate_route_gradients, review_note,
    )


@server.tool()
def validate_network_diagram_interpretation(nodes: list[dict], sections: list[dict]) -> dict:
    """Validate transcribed diagram node/section identifiers, endpoints, values, and graph connectivity."""
    return validate_diagram_interpretation(nodes, sections)


@server.tool()
def assess_network_diagram_ancillaries(ancillaries: list[dict]) -> dict:
    """Identify missing topology, geometry, curves, states, and schedules for diagram ancillary equipment."""
    return assess_diagram_ancillaries(ancillaries)


@server.tool()
def create_network_diagram_conversion_plan(
    diagram_path: str,
    project_name: str,
    nodes: list[dict] | None = None,
    sections: list[dict] | None = None,
    routes: list[dict] | None = None,
    ancillaries: list[dict] | None = None,
) -> dict:
    """Create a managed diagram-to-SES readiness plan with focused questions and next tools."""
    return build_diagram_conversion_plan(
        load_settings(), diagram_path, project_name, nodes, sections, routes, ancillaries
    )


@server.tool()
def list_network_diagram_conversion_plans(limit: int = 50) -> dict:
    """List managed diagram-to-SES conversion plans and their readiness state."""
    return list_diagram_conversion_plans(load_settings(), limit)


@server.tool()
def read_network_diagram_conversion_plan(
    plan_id: str, include_inputs: bool = False, entity_limit: int = 100
) -> dict:
    """Read one managed conversion plan with optional bounded topology inputs."""
    return read_diagram_conversion_plan(load_settings(), plan_id, include_inputs, entity_limit)


@server.tool()
def resolve_network_diagram_elevations(
    nodes: list[dict],
    sections: list[dict],
    reference_node_id: int,
    reference_elevation_m: float = 0.0,
    positive_gradient_direction: str = "from_node_to_node_rise",
    consistency_tolerance_m: float = 0.05,
    route_section_ids: list[int] | None = None,
) -> dict:
    """Resolve signed diagram gradients into node elevations, stack heights, and an optional route profile."""
    return resolve_diagram_elevations(
        nodes, sections, reference_node_id, reference_elevation_m,
        positive_gradient_direction, consistency_tolerance_m, route_section_ids,
    )


@server.tool()
def build_diagram_model_crosscheck_manifest(
    diagram_path: str,
    model_path: str,
    project_name: str = "Diagram/model cross-check",
    visual_observations: list[dict] | None = None,
) -> dict:
    """Build a managed, hashed node/section cross-check manifest from a diagram and allowed SES companion model."""
    return build_diagram_crosscheck(
        load_settings(), diagram_path, model_path, project_name, visual_observations
    )


@server.tool()
def preview_network_from_diagram_interpretation(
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
    """Convert a diagram graph into typed SES records, preserving any referenced template fan curves."""
    return preview_diagram_network(
        load_settings(), nodes, sections, default_tunnel_internal_diameter_m,
        maximum_subsegment_length_m, preview_record_limit, fan_template_model_path,
        positive_gradient_direction, reference_node_id, reference_elevation_m,
    )


@server.tool()
def preview_fan_type_record_block(template_model_path: str, fan_type: int = 1) -> dict:
    """Extract and hash a complete byte-preserved Form 7 fan curve block from an allowed template."""
    return preview_fan_records(load_settings(), template_model_path, fan_type)


@server.tool()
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
    """Generate forward/reverse Form 8 route previews from an ordered reviewed diagram profile."""
    return preview_diagram_routes(
        nodes, sections, forward_section_ids, reference_node_id, station_node_ids,
        reference_elevation_m, positive_gradient_direction, maximum_speed_kmh,
        headway_seconds, dwell_time_seconds, train_type, preview_record_limit,
        reverse_section_ids, reverse_reference_node_id, reverse_station_node_ids,
    )


@server.tool()
def compare_time_histories(
    baseline_run_id: str,
    candidate_run_id: str,
    quantity: str,
    section_id: int,
    partition: str,
    time_from: float | None = None,
    time_to: float | None = None,
    threshold: float | None = None,
    threshold_direction: str = "above",
) -> dict:
    """Compare exactly aligned detailed SES histories and optional threshold timing."""
    return compare_detailed_time_histories(
        load_settings(), baseline_run_id, candidate_run_id, quantity,
        section_id, partition, time_from, time_to, threshold, threshold_direction,
    )


@server.tool()
def compare_runs(
    baseline_run_id: str,
    candidate_run_id: str,
    quantity: str | None = None,
    partition: str | None = None,
    limit: int = 100,
) -> dict:
    """Compare exactly compatible SES summary results without interpolation or unit conversion."""
    return compare_managed_runs(load_settings(), baseline_run_id, candidate_run_id, quantity, partition, limit)


@server.tool()
def get_source_index_status() -> dict:
    """Report configuration, provenance, parser coverage, and staleness of the managed FORTRAN index."""
    return source_knowledge.get_source_index_status(load_settings())


@server.tool()
def build_source_index() -> dict:
    """Build an atomic read-only index from configured authorized source and documentation roots."""
    return source_knowledge.build_source_index(load_settings())


@server.tool()
def search_fortran_source(query: str, search_type: str = "exact", file_filter: str | None = None, routine_filter: str | None = None, limit: int = 50) -> dict:
    """Search the managed FORTRAN index with bounded deterministic lexical matching."""
    return source_knowledge.search_fortran_source(load_settings(), query, search_type, file_filter, routine_filter, limit)


@server.tool()
def inspect_fortran_routine(routine: str, excerpt_lines: int = 20) -> dict:
    """Inspect exact routine definitions, declarations, calls, references, comments, and provenance."""
    return source_knowledge.inspect_fortran_routine(load_settings(), routine, excerpt_lines)


@server.tool()
def find_fortran_callers(routine: str, limit: int = 50) -> dict:
    """Find direct static CALL sites targeting a routine."""
    return source_knowledge.find_fortran_callers(load_settings(), routine, limit)


@server.tool()
def find_fortran_callees(routine: str, limit: int = 50) -> dict:
    """Find direct static CALL targets from an exact routine name."""
    return source_knowledge.find_fortran_callees(load_settings(), routine, limit)


@server.tool()
def trace_fortran_symbol(symbol: str, routine: str | None = None, file_filter: str | None = None, limit: int = 100) -> dict:
    """Return bounded static declarations, writes, reads, and COMMON membership for a symbol."""
    return source_knowledge.trace_fortran_symbol(load_settings(), symbol, routine, file_filter, limit)


@server.tool()
def inspect_common_block(name: str, limit: int = 100) -> dict:
    """Inspect COMMON layouts and report inconsistent participating declarations."""
    return source_knowledge.inspect_common_block(load_settings(), name, limit)


@server.tool()
def get_fortran_source_excerpt(file_id: str, line_start: int, line_end: int, max_lines: int = 80) -> dict:
    """Read a bounded, hash-verified excerpt from an indexed source identity only."""
    return source_knowledge.get_fortran_source_excerpt(load_settings(), file_id, line_start, line_end, max_lines)


@server.tool()
def get_algorithm_evidence(question: str, limit: int = 30) -> dict:
    """Assemble deterministic source and documentation evidence without generating an explanation."""
    return source_knowledge.get_algorithm_evidence(load_settings(), question, limit)


@server.tool()
def map_ses_input_field(form: str, field: str) -> dict:
    """Return reviewed SES input-field mappings and evidence without guessing from names."""
    return source_knowledge.map_ses_input_field(load_settings(), form, field)


@server.tool()
def map_ses_output_quantity(quantity: str) -> dict:
    """Return reviewed SES output mappings, evidence, status, and unresolved gaps."""
    return source_knowledge.map_ses_output_quantity(load_settings(), quantity)


def main() -> None:
    transport = sys.argv[1] if len(sys.argv) > 1 else "stdio"
    if transport == "stdio":
        anyio.run(_run_stdio)
    else:
        server.run(transport=transport)


async def _run_stdio() -> None:
    """Run MCP over line-delimited stdio with explicit Windows pipe threads."""
    incoming_send, incoming_receive = anyio.create_memory_object_stream(0)
    outgoing_send, outgoing_receive = anyio.create_memory_object_stream(0)

    async def read_stdin() -> None:
        async with incoming_send:
            while True:
                line = await anyio.to_thread.run_sync(sys.stdin.buffer.readline)
                if not line:
                    break
                try:
                    message = mcp_types.JSONRPCMessage.model_validate_json(line)
                    await incoming_send.send(SessionMessage(message))
                except Exception as exc:
                    await incoming_send.send(exc)

    def write_line(payload: bytes) -> None:
        sys.stdout.buffer.write(payload)
        sys.stdout.buffer.flush()

    async def write_stdout() -> None:
        async with outgoing_receive:
            async for session_message in outgoing_receive:
                payload = session_message.message.model_dump_json(by_alias=True, exclude_none=True).encode("utf-8") + b"\n"
                await anyio.to_thread.run_sync(write_line, payload)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(read_stdin)
        tasks.start_soon(write_stdout)
        await server._mcp_server.run(
            incoming_receive,
            outgoing_send,
            server._mcp_server.create_initialization_options(),
        )
        tasks.cancel_scope.cancel()


if __name__ == "__main__":
    main()

