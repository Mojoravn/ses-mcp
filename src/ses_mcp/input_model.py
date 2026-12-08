from __future__ import annotations

import re
from pathlib import Path

from .config import Settings

_NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][-+]?\d+)?")


def _numbers(line: str) -> list[float]:
    values = _NUMBER.findall(line[:80])
    try:
        return [float(value.replace("D", "E").replace("d", "e")) for value in values]
    except ValueError:
        return []


def _fixed_numbers(line: str, count: int, width: int = 10) -> list[float]:
    """Decode SES fixed-width fields, where an empty numeric field means zero."""
    padded = line[: count * width].ljust(count * width)
    result = []
    for index in range(count):
        field = padded[index * width : (index + 1) * width].strip()
        if not field:
            result.append(0.0)
            continue
        try:
            result.append(float(field.replace("D", "E").replace("d", "e")))
        except ValueError:
            # Some hand-authored files use whitespace rather than exact columns.
            return _numbers(line)
    return result


def _int(value: float) -> int:
    return int(round(value))


def _source(line: int, form: str) -> dict:
    return {"line": line, "form": form}


def _title_after_fields(line: str, field_count: int) -> str:
    """Return the title following fixed-width, ten-character numeric fields."""
    return line[field_count * 10 : 80].strip()


def _record(lines: list[str], cursor: int, minimum: int, form: str) -> list[float]:
    values = _numbers(lines[cursor]) if cursor < len(lines) else []
    if len(values) < minimum:
        raise ValueError(f"Incomplete Form {form} record at line {cursor + 1}")
    return values


def _fixed_record(lines: list[str], cursor: int, count: int, form: str) -> list[float]:
    if cursor >= len(lines):
        raise ValueError(f"Incomplete Form {form} record at line {cursor + 1}")
    values = _fixed_numbers(lines[cursor], count)
    if len(values) < count:
        raise ValueError(f"Incomplete Form {form} record at line {cursor + 1}")
    return values


def parse_model_text(text: str, source_name: str = "model.inp") -> dict:
    lines = text.splitlines()
    first_numeric = None
    for index, line in enumerate(lines):
        # Form 1B is a numeric-only fixed-width record. Titles may contain
        # dates or other groups of three numbers and must not be mistaken for it.
        if re.fullmatch(r"[\s0-9+\-.EeDd]+", line[:80]) and len(_numbers(line)) >= 3:
            first_numeric = index
            break
    if first_numeric is None or first_numeric + 5 >= len(lines):
        raise ValueError("Input does not contain the required SES Form 1 records")

    form_1b = _fixed_numbers(lines[first_numeric], 8)
    form_1c = _fixed_numbers(lines[first_numeric + 1], 8)
    form_1d = _fixed_numbers(lines[first_numeric + 2], 8)
    form_1e = _fixed_numbers(lines[first_numeric + 3], 8)
    form_1f = _fixed_numbers(lines[first_numeric + 4], 8)
    form_1g = _fixed_numbers(lines[first_numeric + 5], 8)
    if min(map(len, (form_1b, form_1c, form_1d, form_1e, form_1f, form_1g))) < 3:
        raise ValueError("One or more required SES Form 1 records are incomplete")

    counts = {
        "line_segments": _int(form_1d[0]),
        "sections_total": _int(form_1d[1]),
        "ventilation_shafts": _int(form_1d[2]),
        "nodes": _int(form_1d[3]),
        "branched_junctions": _int(form_1d[4]),
        "unsteady_heat_sources": _int(form_1d[6]),
        "fan_types": _int(form_1d[7]),
        "train_routes": _int(form_1e[0]),
        "train_types": _int(form_1e[1]),
        "environmental_control_zones": _int(form_1e[2]),
        "initial_trains": _int(form_1e[4]),
        "impulse_fan_types": _int(form_1e[5]),
    }
    counts["line_sections"] = counts["sections_total"] - counts["ventilation_shafts"]
    cursor = first_numeric + 6
    line_sections = []
    for _ in range(counts["line_sections"]):
        values = _numbers(lines[cursor]) if cursor < len(lines) else []
        if len(values) < 4:
            raise ValueError(f"Incomplete Form 2A record at line {cursor + 1}")
        line_sections.append({
            "section_id": _int(values[0]),
            "from_node": _int(values[1]),
            "to_node": _int(values[2]),
            "segment_count": _int(values[3]),
            "source": _source(cursor + 1, "2A"),
        })
        cursor += 1
    shafts = []
    for _ in range(counts["ventilation_shafts"]):
        values = _numbers(lines[cursor]) if cursor < len(lines) else []
        if len(values) < 3:
            raise ValueError(f"Incomplete Form 2B record at line {cursor + 1}")
        shafts.append({
            "section_id": _int(values[0]),
            "from_node": _int(values[1]),
            "to_node": _int(values[2]),
            "source": _source(cursor + 1, "2B"),
        })
        cursor += 1

    line_segments = []
    unsteady_heat_sources = []
    shaft_details = []
    nodes = []
    fan_types = []
    impulse_fan_types = []
    train_routes = []
    train_types = []
    initial_trains = []
    environmental_control_zones = []
    print_control_groups = []
    program_control = None
    restart_initialization = None
    parsed_extended = False

    # Forms 3 onward are optional here so that a deliberately partial model can
    # still be inspected. Once Form 3 starts, malformed positional records are
    # reported instead of allowing the cursor to drift silently.
    if counts["line_segments"] == 0 or (
        cursor < len(lines) and len(_numbers(lines[cursor])) >= 2
    ):
        parsed_extended = True
        heat_sink_enabled = _int(form_1c[3]) > 0
        for _ in range(counts["line_segments"]):
            header_line = cursor
            header = _record(lines, cursor, 2, "3A")
            cursor += 1
            geometry = _record(lines, cursor, 2, "3A")
            cursor += 1
            perimeters = _record(lines, cursor, 1, "3B")
            cursor += 1
            roughness = _record(lines, cursor, 1, "3B")
            cursor += 1
            operating = _record(lines, cursor, 7, "3C")
            cursor += 1

            steady_sources = []
            for _source_index in range(_int(operating[6])):
                values = _record(lines, cursor, 3, "3D")
                steady_sources.append({
                    "values": values,
                    "source": _source(cursor + 1, "3D"),
                })
                cursor += 1

            subsegment_count = _int(operating[5])
            initial_conditions = []
            last_subsegment = 0
            while last_subsegment < subsegment_count:
                values = _record(lines, cursor, 5, "3E")
                last_subsegment = _int(values[1])
                initial_conditions.append({
                    "from_subsegment": _int(values[0]),
                    "to_subsegment": last_subsegment,
                    "wall_temperature_deg_f": values[2],
                    "dry_bulb_deg_f": values[3],
                    "wet_bulb_deg_f": values[4],
                    "source": _source(cursor + 1, "3E"),
                })
                cursor += 1

            heat_sink = None
            if heat_sink_enabled:
                values = _record(lines, cursor, 7, "3F")
                heat_sink = {"values": values, "source": _source(cursor + 1, "3F")}
                cursor += 1

            line_segments.append({
                "segment_id": _int(header[0]),
                "segment_type": _int(header[1]),
                "title": _title_after_fields(lines[header_line], 2),
                "length_ft": geometry[0],
                "area_sq_ft": geometry[1],
                "stack_height_ft": geometry[2] if len(geometry) > 2 else 0.0,
                "fire_segment": bool(_int(geometry[3])) if len(geometry) > 3 else False,
                "perimeters_ft": perimeters,
                "roughness_ft": roughness,
                "forward_loss_coefficient": operating[0],
                "reverse_loss_coefficient": operating[1],
                "forward_buoyancy_coefficient": operating[2],
                "reverse_buoyancy_coefficient": operating[3],
                "piston_drag_coefficient": operating[4],
                "subsegment_count": subsegment_count,
                "steady_heat_sources": steady_sources,
                "initial_conditions": initial_conditions,
                "heat_sink": heat_sink,
                "source": _source(header_line + 1, "3A-3F"),
            })

        for _ in range(counts["unsteady_heat_sources"]):
            header_line = cursor
            header_values = _numbers(lines[cursor][40:80]) if cursor < len(lines) else []
            if len(header_values) < 2:
                raise ValueError(f"Incomplete Form 4A record at line {cursor + 1}")
            cursor += 1
            values = _fixed_record(lines, cursor, 6, "4B")
            cursor += 1
            unsteady_heat_sources.append({
                "title": lines[header_line][:36].strip(),
                "header_values": header_values,
                "sensible_heat_btu_per_hr": values[0],
                "latent_heat_btu_per_hr": values[1],
                "on_time_seconds": values[2],
                "off_time_seconds": values[3],
                "flame_temperature_deg_f": values[4],
                "fire_area_sq_ft": values[5],
                "source": _source(header_line + 1, "4A-4B"),
                "data_source": _source(header_line + 2, "4B"),
            })

        fan_types_present = counts["fan_types"] > 0
        for _ in range(counts["ventilation_shafts"]):
            header_line = cursor
            header = _record(lines, cursor, 2, "5A")
            cursor += 1
            geometry = _record(lines, cursor, 8, "5B")
            cursor += 1
            fan = None
            if fan_types_present:
                values = _record(lines, cursor, 1, "5C")
                fan = {
                    "fan_type": _int(values[0]),
                    "on_time_seconds": values[1] if len(values) > 1 else None,
                    "off_time_seconds": values[2] if len(values) > 2 else None,
                    "direction": _int(values[3]) if len(values) > 3 else None,
                    "source": _source(cursor + 1, "5C"),
                }
                cursor += 1
            shaft_segments = []
            for _segment_index in range(_int(geometry[0])):
                values = _record(lines, cursor, 7, "5D")
                shaft_segments.append({"values": values, "source": _source(cursor + 1, "5D")})
                cursor += 1
            shaft_details.append({
                "shaft_id": _int(header[0]),
                "shaft_type": _int(header[1]),
                "title": _title_after_fields(lines[header_line], 2),
                "segment_count": _int(geometry[0]),
                "subsegment_count": _int(geometry[1]),
                "grate_area_sq_ft": geometry[2],
                "maximum_velocity_fps": geometry[3],
                "wall_temperature_deg_f": geometry[4],
                "dry_bulb_deg_f": geometry[5],
                "wet_bulb_deg_f": geometry[6],
                "stack_height_ft": geometry[7],
                "fan": fan,
                "segments": shaft_segments,
                "source": _source(header_line + 1, "5A-5D"),
            })

        for _ in range(counts["nodes"]):
            header_line = cursor
            values = _record(lines, cursor, 3, "6A")
            cursor += 1
            aerodynamic_type = _int(values[1])
            thermodynamic_type = _int(values[2])
            junction_data = None
            if 1 <= aerodynamic_type <= 5:
                junction_values = _record(lines, cursor, 1, "6A junction")
                junction_data = {
                    "values": junction_values,
                    "source": _source(cursor + 1, "6A junction"),
                }
                cursor += 1
            thermodynamic_data = None
            if thermodynamic_type == 2:
                thermo_values = _record(lines, cursor, 7, "6A thermodynamic type 2")
                thermodynamic_data = {
                    "values": thermo_values,
                    "source": _source(cursor + 1, "6A thermodynamic type 2"),
                }
                cursor += 1
            elif thermodynamic_type == 3:
                thermo_values = _record(lines, cursor, 1, "6B")
                thermo_values = (thermo_values + [0.0] * 6)[:6]
                thermodynamic_data = {
                    "dry_bulb_deg_f": thermo_values[0],
                    "wet_bulb_deg_f": thermo_values[1],
                    "morning_dry_bulb_deg_f": thermo_values[2],
                    "morning_wet_bulb_deg_f": thermo_values[3],
                    "evening_dry_bulb_deg_f": thermo_values[4],
                    "evening_wet_bulb_deg_f": thermo_values[5],
                    "source": _source(cursor + 1, "6B"),
                }
                cursor += 1
            nodes.append({
                "node_id": _int(values[0]),
                "aerodynamic_type": aerodynamic_type,
                "thermodynamic_type": thermodynamic_type,
                "junction_data": junction_data,
                "thermodynamic_data": thermodynamic_data,
                "source": _source(header_line + 1, "6A"),
            })

        # Form 7: ordinary fan curves followed by optional impulse fans.
        for fan_index in range(counts["fan_types"]):
            header_line = cursor
            if cursor >= len(lines):
                raise ValueError(f"Incomplete Form 7A record at line {cursor + 1}")
            title = lines[cursor][:36].strip()
            header_values = _numbers(lines[cursor][40:80])
            if len(header_values) < 4:
                raise ValueError(f"Incomplete Form 7A record at line {cursor + 1}")
            cursor += 1
            curve_values = []
            curve_lines = []
            for _curve_line in range(2):
                values = _fixed_record(lines, cursor, 8, "7B")
                curve_values.extend(values)
                curve_lines.append(cursor + 1)
                cursor += 1
            curve_values = (curve_values + [0.0] * 16)[:16]
            fan_types.append({
                "fan_type": fan_index + 1,
                "title": title,
                "reference_air_density_lb_per_cu_ft": header_values[0],
                "run_up_time_seconds": header_values[1],
                "lower_flow_limit_cfm": header_values[2],
                "upper_flow_limit_cfm": header_values[3],
                "curve_points": [
                    {"total_pressure_in_wg": curve_values[index], "flow_rate_cfm": curve_values[index + 1]}
                    for index in range(0, 16, 2)
                ],
                "curve_source_lines": curve_lines,
                "source": _source(header_line + 1, "7A-7B"),
            })

        for impulse_index in range(counts["impulse_fan_types"]):
            values = _record(lines, cursor, 5, "7C")
            impulse_fan_types.append({
                "impulse_fan_type": impulse_index + 1,
                "thrust_lbf": values[0],
                "efficiency": values[1],
                "jet_velocity_fpm": values[2],
                "on_time_seconds": values[3],
                "off_time_seconds": values[4],
                "source": _source(cursor + 1, "7C"),
            })
            cursor += 1

        # Form 8: train routes. Record presence follows TPOPT exactly as in TRINS.
        train_performance_option = _int(form_1c[0])
        for route_index in range(counts["train_routes"]):
            title_line = cursor
            if cursor >= len(lines):
                raise ValueError(f"Incomplete Form 8A record at line {cursor + 1}")
            title = lines[cursor][:68].strip()
            cursor += 1
            schedule = _record(lines, cursor, 5, "8A")
            schedule_line = cursor + 1
            cursor += 1
            group_count = _int(schedule[1])
            track_section_count = _int(schedule[2]) if train_performance_option in (1, 2) else 0
            groups = [{
                "group": 1,
                "train_count": 1,
                "train_type": _int(schedule[4]),
                "dispatch_delay_seconds": schedule[3],
                "source": _source(schedule_line, "8A"),
            }]
            for group_number in range(2, group_count + 1):
                values = _record(lines, cursor, 3, "8B")
                groups.append({
                    "group": group_number,
                    "train_count": _int(values[0]),
                    "train_type": _int(values[1]),
                    "headway_seconds": values[2],
                    "source": _source(cursor + 1, "8B"),
                })
                cursor += 1
            track_sections = []
            if train_performance_option in (1, 2):
                for section_number in range(1, track_section_count + 1):
                    values = _fixed_record(lines, cursor, 7, "8C")
                    track_sections.append({
                        "track_section": section_number,
                        "end_location_ft": values[0],
                        "radius_ft": values[1],
                        "grade_percent": values[2],
                        "end_elevation_ft": values[3],
                        "maximum_speed_mph": values[4],
                        "energy_sector": _int(values[5]),
                        "coasting_allowed": bool(_int(values[6])),
                        "source": _source(cursor + 1, "8C"),
                    })
                    cursor += 1
            scheduled_stops = []
            explicit_profile = []
            origin_passengers = None
            if train_performance_option == 1:
                values = _record(lines, cursor, 2, "8D")
                stop_count = _int(values[0])
                origin_passengers = _int(values[1])
                cursor += 1
                for _stop in range(stop_count):
                    values = _record(lines, cursor, 3, "8D")
                    scheduled_stops.append({
                        "location_ft": values[0],
                        "dwell_time_seconds": values[1],
                        "passenger_change": _int(values[2]),
                        "source": _source(cursor + 1, "8D"),
                    })
                    cursor += 1
            else:
                values = _record(lines, cursor, 1, "8E")
                profile_count = _int(values[0])
                cursor += 1
                for _profile_point in range(profile_count):
                    values = _record(lines, cursor, 2, "8E")
                    explicit_profile.append({
                        "time_seconds": values[0],
                        "speed_mph": values[1],
                        "acceleration_grid_heat_btu_per_sec": values[2] if len(values) > 2 else 0.0,
                        "deceleration_grid_heat_btu_per_sec": values[3] if len(values) > 3 else 0.0,
                        "source": _source(cursor + 1, "8E"),
                    })
                    cursor += 1
            sequence_header = _record(lines, cursor, 2, "8F")
            sequence_count = _int(sequence_header[0])
            route_entry_distance = sequence_header[1]
            cursor += 1
            section_sequence = []
            for _sequence in range(sequence_count):
                values = _record(lines, cursor, 1, "8F")
                section_sequence.append(_int(values[0]))
                cursor += 1
            train_routes.append({
                "route": route_index + 1,
                "title": title,
                "scheduling_origin_ft": schedule[0],
                "group_count": group_count,
                "track_section_count": track_section_count,
                "minimum_coasting_speed_mph": schedule[5] if len(schedule) > 5 else None,
                "coasting_option": _int(schedule[6]) if len(schedule) > 6 else None,
                "groups": groups,
                "track_sections": track_sections,
                "origin_passengers": origin_passengers,
                "scheduled_stops": scheduled_stops,
                "explicit_speed_time_profile": explicit_profile,
                "route_entry_distance_ft": route_entry_distance,
                "section_sequence": section_sequence,
                "source": _source(title_line + 1, "8A-8F"),
            })

        # Form 9: physical, heat, propulsion, control and optional flywheel data.
        for type_index in range(counts["train_types"]):
            header_line = cursor
            if cursor >= len(lines):
                raise ValueError(f"Incomplete Form 9A record at line {cursor + 1}")
            title = lines[cursor][:36].strip()
            header_values = _numbers(lines[cursor][40:80])
            if len(header_values) < 4:
                raise ValueError(f"Incomplete Form 9A record at line {cursor + 1}")
            cursor += 1
            form_9b = _fixed_record(lines, cursor, 4, "9B"); cursor += 1
            form_9c = _fixed_record(lines, cursor, 6, "9C"); cursor += 1
            form_9d_1 = _fixed_record(lines, cursor, 8, "9D"); cursor += 1
            form_9d_2 = _fixed_record(lines, cursor, 6, "9D"); cursor += 1
            form_9e = _fixed_record(lines, cursor, 6, "9E"); cursor += 1
            propulsion = None
            control = None
            resistance = None
            acceleration = None
            flywheel = None
            if train_performance_option in (1, 2):
                motor_line = cursor
                if cursor >= len(lines):
                    raise ValueError(f"Incomplete Form 9F record at line {cursor + 1}")
                motor_title = lines[cursor][:36].strip()
                motor_header = _numbers(lines[cursor][40:80])
                cursor += 1
                motor_values = _record(lines, cursor, 5, "9F"); cursor += 1
                speed_values = _record(lines, cursor, 4, "9G"); cursor += 1
                effort_values = _record(lines, cursor, 4, "9G"); cursor += 1
                current_values = _record(lines, cursor, 4, "9G"); cursor += 1
                controller_values = _record(lines, cursor, 1, "9G"); cursor += 1
                controller_option = _int(controller_values[0])
                propulsion = {
                    "motor_title": motor_title,
                    "motor_header_values": motor_header,
                    "motor_values": motor_values,
                    "speed_points_mph": speed_values,
                    "tractive_effort_points_lbf": effort_values,
                    "motor_current_points_amps": current_values,
                    "controller_option": controller_option,
                    "source": _source(motor_line + 1, "9F-9G"),
                }
                flywheel_option = 1
                if controller_option == 2:
                    line_current = _record(lines, cursor, 1, "9H"); cursor += 1
                    control_values = _record(lines, cursor, 5, "9H"); cursor += 1
                    flywheel_option = _int(control_values[4])
                    control = {
                        "line_current_points_amps": line_current,
                        "low_speed_chopper_efficiency_percent": control_values[0],
                        "transition_speed_mph": control_values[1],
                        "high_speed_chopper_efficiency_percent": control_values[2],
                        "regenerative_braking_effectiveness_percent": control_values[3],
                        "flywheel_option": flywheel_option,
                    }
                resistance_values = _record(lines, cursor, 5, "9I"); cursor += 1
                resistance = {"values": resistance_values, "source": _source(cursor, "9I")}
                if train_performance_option == 1:
                    acceleration_values = _record(lines, cursor, 5, "9J"); cursor += 1
                    acceleration = {"values": acceleration_values, "source": _source(cursor, "9J")}
                    if controller_option == 2 and flywheel_option == 2:
                        flywheel_values = _record(lines, cursor, 5, "9K"); cursor += 1
                        loss_values = _fixed_record(lines, cursor, 7, "9L"); cursor += 1
                        flywheel = {
                            "values": flywheel_values,
                            "loss_values": loss_values,
                            "source": _source(cursor - 1, "9K-9L"),
                        }
            train_types.append({
                "train_type": type_index + 1,
                "title": title,
                "car_count": _int(header_values[0]),
                "powered_car_count": _int(header_values[1]),
                "length_ft": header_values[2],
                "frontal_area_sq_ft": header_values[3],
                "aerodynamic_values": form_9b,
                "heat_values": form_9c,
                "resistor_grid_values": form_9d_1 + form_9d_2,
                "vehicle_values": form_9e,
                "propulsion": propulsion,
                "control": control,
                "resistance": resistance,
                "acceleration_deceleration": acceleration,
                "flywheel": flywheel,
                "source": _source(header_line + 1, "9A-9L"),
            })

        for train_index in range(counts["initial_trains"]):
            values = _fixed_record(lines, cursor, 8, "10")
            initial_trains.append({
                "train": train_index + 1,
                "location_ft": values[0],
                "speed_mph": values[1],
                "route": _int(values[2]),
                "train_type": _int(values[3]),
                "acceleration_grid_temperature_deg_f": values[4],
                "deceleration_grid_temperature_deg_f": values[5],
                "values": values,
                "source": _source(cursor + 1, "10"),
            })
            cursor += 1

        # Form 11: environmental control zones. With a single zone SES assigns
        # the complete system implicitly; multiple zones carry segment IDs in
        # groups of eight records.
        zone_count = counts["environmental_control_zones"]
        for zone_index in range(zone_count):
            values = _fixed_record(lines, cursor, 6, "11")
            zone_line = cursor
            cursor += 1
            zone_type = _int(values[0])
            declared_segment_count = _int(values[1])
            segment_ids = []
            segment_sources = []
            if zone_count > 1:
                record_count = (declared_segment_count + 7) // 8
                for _zone_record in range(record_count):
                    ids = _fixed_record(lines, cursor, 8, "11")
                    segment_ids.extend(_int(value) for value in ids if _int(value) != 0)
                    segment_sources.append(cursor + 1)
                    cursor += 1
                segment_ids = segment_ids[:declared_segment_count]
            environmental_control_zones.append({
                "zone": zone_index + 1,
                "zone_type": zone_type,
                "declared_segment_count": declared_segment_count,
                "morning_dry_bulb_deg_f": values[2] if zone_type == 1 else None,
                "morning_wet_bulb_deg_f": values[3] if zone_type == 1 else None,
                "evening_dry_bulb_deg_f": values[4] if zone_type == 1 else None,
                "evening_wet_bulb_deg_f": values[5] if zone_type == 1 else None,
                "segment_ids": segment_ids,
                "segment_source_lines": segment_sources,
                "source": _source(zone_line + 1, "11"),
            })

        # Form 12: print and summary controls.
        print_header = _fixed_record(lines, cursor, 2, "12")
        print_header_line = cursor
        cursor += 1
        print_group_count = _int(print_header[1])
        for group_index in range(print_group_count):
            values = _fixed_record(lines, cursor, 6, "12")
            print_control_groups.append({
                "group": group_index + 1,
                "print_count": _int(values[0]),
                "interval_seconds": values[1],
                "abbreviated_print_count": _int(values[2]),
                "summary_option": _int(values[3]),
                "aerodynamic_rate": _int(values[4]),
                "thermodynamic_rate": _int(values[5]),
                "source": _source(cursor + 1, "12"),
            })
            cursor += 1

        # Form 13: integration and maximum simulation-time controls.
        values = _fixed_record(lines, cursor, 4, "13")
        program_control = {
            "integration_time_step_seconds": values[0] / 100.0,
            "maximum_simulation_time_seconds": values[1],
            "train_time_step_multiplier": _int(values[2]),
            "wall_temperature_initialization_steps": _int(values[3]),
            "source": _source(cursor + 1, "13"),
        }
        cursor += 1

        # Form 14 is present only when restart-read was selected in Form 1E.
        if _int(form_1e[7]) != 0:
            if cursor >= len(lines):
                raise ValueError(f"Incomplete Form 14 record at line {cursor + 1}")
            restart_line = cursor
            restart_reference = lines[cursor].strip()
            cursor += 1
            attached_payload = lines[cursor:]
            restart_initialization = {
                "reference": restart_reference,
                "attached_payload_line_count": len(attached_payload),
                "source": _source(restart_line + 1, "14"),
            }
            cursor = len(lines)

    design_hour = form_1b[0]
    hour = int(design_hour)
    minute = int(round((design_hour - hour) * 100))
    return {
        "source": source_name,
        "format": "SES 4.1 positional input",
        "units": "IP",
        "titles": [{"text": value, "line": index + 1} for index, value in enumerate(lines[:first_numeric])],
        "design_conditions": {
            "hour": hour,
            "minute": minute,
            "month": _int(form_1b[1]),
            "year": _int(form_1b[2]),
            "ambient_dry_bulb_deg_f": form_1f[0],
            "ambient_wet_bulb_deg_f": form_1f[1],
            "ambient_pressure_in_hg": form_1f[2],
            "source": _source(first_numeric + 1, "1B/1F"),
        },
        "options": {
            "train_performance": _int(form_1c[0]),
            "temperature_humidity": _int(form_1c[1]),
            "humidity_display": _int(form_1c[2]),
            "environmental_control_load": _int(form_1c[3]),
            "heat_sink_output": _int(form_1c[4]),
            "supplementary_output": _int(form_1c[5]),
            "allowable_simulation_errors": _int(form_1c[6]),
            "allowable_input_errors": _int(form_1c[7]),
            "restart_write": _int(form_1e[6]),
            "restart_read": _int(form_1e[7]),
            "fire_simulation": _int(form_1g[6]),
            "combustion_product_emissivity": form_1g[7],
            "source": _source(first_numeric + 2, "1C/1E"),
        },
        "counts": {**counts, "source": _source(first_numeric + 3, "1D/1E")},
        "network": {
            "line_sections": line_sections,
            "ventilation_shafts": shafts,
            "line_segments": line_segments,
            "ventilation_shaft_details": shaft_details,
            "nodes": nodes,
        },
        "unsteady_heat_sources": unsteady_heat_sources,
        "fan_types": fan_types,
        "impulse_fan_types": impulse_fan_types,
        "train_routes": train_routes,
        "train_types": train_types,
        "initial_trains": initial_trains,
        "environmental_control_zones": environmental_control_zones,
        "print_control": {
            "temperature_tabulation_increment_deg_f": print_header[0] if parsed_extended else None,
            "summary_window_seconds": print_header[0] if parsed_extended else None,
            "group_count": len(print_control_groups),
            "groups": print_control_groups,
            "source": _source(print_header_line + 1, "12") if parsed_extended else None,
        },
        "program_control": program_control,
        "restart_initialization": restart_initialization,
        "coverage": {
            "parsed_forms": ["1A", "1B", "1C", "1D", "1E", "1F", "1G", "2A", "2B"]
            + (["3A", "3B", "3C", "3D", "3E", "3F", "4A", "4B", "5A", "5B", "5C", "5D", "6A", "6B", "7A", "7B", "7C", "8A", "8B", "8C", "8D", "8E", "8F", "9A", "9B", "9C", "9D", "9E", "9F", "9G", "9H", "9I", "9J", "9K", "9L", "10", "11", "12", "13"] + (["14"] if _int(form_1e[7]) != 0 else []) if parsed_extended else []),
            "unparsed_forms": ([] if parsed_extended
                               else ["3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14"]),
            "next_unparsed_line": None if parsed_extended else cursor + 1,
            "complete": parsed_extended,
        },
    }


def inspect_model(settings: Settings, model_path: str) -> dict:
    path = Path(model_path).expanduser().resolve(strict=True)
    roots = tuple(root.resolve() for root in settings.allowed_model_roots)
    if not path.is_file() or not any(path == root or root in path.parents for root in roots):
        raise ValueError("Model must be a file within a configured model root")
    return parse_model_text(path.read_text(encoding="windows-1252", errors="strict"), str(path))

