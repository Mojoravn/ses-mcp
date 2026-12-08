"""Minimal end-to-end stdio smoke test for the installed SES MCP server."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from queue import Empty, Queue
from pathlib import Path


def send(process: subprocess.Popen[str], message: dict) -> None:
    assert process.stdin is not None
    process.stdin.write(json.dumps(message) + "\n")
    process.stdin.flush()


def receive(process: subprocess.Popen[str]) -> dict:
    assert process.stdout is not None
    lines: Queue[str] = Queue(maxsize=1)
    threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True).start()
    try:
        line = lines.get(timeout=60)
    except Empty as exc:
        process.terminate()
        _, stderr = process.communicate(timeout=5)
        raise RuntimeError(f"Timed out waiting for MCP response. stderr: {stderr}") from exc
    if not line:
        raise RuntimeError("MCP server closed stdout unexpectedly")
    return json.loads(line)


def main() -> None:
    project = Path(__file__).parents[1].resolve()
    process = subprocess.Popen(
        [sys.executable, "-u", "-m", "ses_mcp.server", "stdio"],
        cwd=project,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        creationflags=0,
    )
    try:
        send(process, {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "ses-mcp-smoke", "version": "1"},
            },
        })
        initialized = receive(process)
        if "error" in initialized:
            raise RuntimeError(initialized["error"])
        send(process, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        send(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = receive(process)
        names = {tool["name"] for tool in tools["result"]["tools"]}
        send(process, {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_installation_info", "arguments": {}},
        })
        result = receive(process)
        if result.get("result", {}).get("isError"):
            raise RuntimeError(result)
        required = {"get_installation_info", "inspect_model", "validate_input", "create_scenario", "draft_metro_model_spec", "assess_metro_generation_template", "verify_template_round_trip", "preview_twin_bore_network_records", "preview_train_type_record_block", "generate_experimental_metro_input", "run_parameter_study", "run_fire_parameter_study", "get_parameter_study_status", "summarize_parameter_study", "run_simulation", "get_run_status", "cancel_run", "list_run_artifacts", "read_results", "read_time_history", "analyze_time_history", "rank_time_history_extrema", "compare_partition_extrema", "export_screening_report", "list_screening_reports", "read_screening_report", "compare_time_histories", "compare_runs"}
        if not required.issubset(names):
            raise RuntimeError(f"Missing tools: {sorted(required - names)}")
        send(process, {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "inspect_model",
                "arguments": {"model_path": str(project / "SES Version 4.1" / "Samples" / "normal.inp")},
            },
        })
        inspected = receive(process)
        if inspected.get("result", {}).get("isError"):
            raise RuntimeError(inspected)
        result_payload = inspected["result"]
        if "structuredContent" in result_payload:
            model = result_payload["structuredContent"].get("result", result_payload["structuredContent"])
        else:
            model = json.loads(result_payload["content"][0]["text"])
        if not model["coverage"]["complete"] or model["coverage"]["next_unparsed_line"] is not None:
            raise RuntimeError("inspect_model did not completely parse normal.inp")
        send(process, {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "validate_input",
                "arguments": {"model_path": str(project / "SES Version 4.1" / "Samples" / "normal.inp")},
            },
        })
        validated = receive(process)
        if validated.get("result", {}).get("isError"):
            raise RuntimeError(validated)
        validation_payload = validated["result"]
        if "structuredContent" in validation_payload:
            validation = validation_payload["structuredContent"].get("result", validation_payload["structuredContent"])
        else:
            validation = json.loads(validation_payload["content"][0]["text"])
        if not validation["valid"]:
            raise RuntimeError("validate_input rejected the supplied normal model")
        send(process, {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "run_simulation",
                "arguments": {
                    "model_path": str(project / "SES Version 4.1" / "Samples" / "normal.inp"),
                    "timeout_seconds": 60,
                },
            },
        })
        run_response = receive(process)
        if run_response.get("result", {}).get("isError"):
            raise RuntimeError(run_response)
        run_payload = run_response["result"]
        if "structuredContent" in run_payload:
            run = run_payload["structuredContent"].get("result", run_payload["structuredContent"])
        else:
            run = json.loads(run_payload["content"][0]["text"])
        status = None
        for poll_index in range(60):
            send(process, {
                "jsonrpc": "2.0",
                "id": 7 + poll_index,
                "method": "tools/call",
                "params": {"name": "get_run_status", "arguments": {"run_id": run["run_id"], "log_tail_chars": 1000}},
            })
            status_response = receive(process)
            if status_response.get("result", {}).get("isError"):
                raise RuntimeError(status_response)
            status_payload = status_response["result"]
            if "structuredContent" in status_payload:
                status = status_payload["structuredContent"].get("result", status_payload["structuredContent"])
            else:
                status = json.loads(status_payload["content"][0]["text"])
            if status["terminal"]:
                break
            time.sleep(0.5)
        if status["state"] != "succeeded" or not status["terminal"]:
            raise RuntimeError(f"Unexpected managed run status: {status}")
        send(process, {
            "jsonrpc": "2.0",
            "id": 100,
            "method": "tools/call",
            "params": {
                "name": "compare_runs",
                "arguments": {
                    "baseline_run_id": run["run_id"],
                    "candidate_run_id": run["run_id"],
                    "quantity": "air_flow_rate",
                    "limit": 10,
                },
            },
        })
        compare_response = receive(process)
        if compare_response.get("result", {}).get("isError"):
            raise RuntimeError(compare_response)
        compare_payload = compare_response["result"]
        if "structuredContent" in compare_payload:
            comparison = compare_payload["structuredContent"].get("result", compare_payload["structuredContent"])
        else:
            comparison = json.loads(compare_payload["content"][0]["text"])
        if comparison["compatible_matches"] < 1:
            raise RuntimeError("compare_runs found no compatible airflow records")
        send(process, {
            "jsonrpc": "2.0",
            "id": 101,
            "method": "tools/call",
            "params": {
                "name": "create_scenario",
                "arguments": {
                    "baseline_model_path": str(project / "SES Version 4.1" / "Samples" / "normal.inp"),
                    "shaft_id": 114,
                    "fan_on_time_seconds": 0,
                    "fan_off_time_seconds": 800,
                    "fan_direction": 1,
                },
            },
        })
        scenario_response = receive(process)
        if scenario_response.get("result", {}).get("isError"):
            raise RuntimeError(scenario_response)
        scenario_payload = scenario_response["result"]
        if "structuredContent" in scenario_payload:
            scenario = scenario_payload["structuredContent"].get("result", scenario_payload["structuredContent"])
        else:
            scenario = json.loads(scenario_payload["content"][0]["text"])
        if not scenario["baseline_preserved"] or not scenario["validation"]["valid"]:
            raise RuntimeError("create_scenario did not preserve and validate the generated model")
        send(process, {
            "jsonrpc": "2.0", "id": 110, "method": "tools/call",
            "params": {"name": "run_simulation", "arguments": {"model_path": scenario["scenario_model"], "timeout_seconds": 60}},
        })
        candidate_response = receive(process)
        if candidate_response.get("result", {}).get("isError"):
            raise RuntimeError(candidate_response)
        candidate_payload = candidate_response["result"]
        candidate = (candidate_payload["structuredContent"].get("result", candidate_payload["structuredContent"])
                     if "structuredContent" in candidate_payload else json.loads(candidate_payload["content"][0]["text"]))
        candidate_status = None
        for poll_index in range(60):
            send(process, {
                "jsonrpc": "2.0", "id": 111 + poll_index, "method": "tools/call",
                "params": {"name": "get_run_status", "arguments": {"run_id": candidate["run_id"], "log_tail_chars": 0}},
            })
            response = receive(process)
            payload = response["result"]
            candidate_status = (payload["structuredContent"].get("result", payload["structuredContent"])
                                if "structuredContent" in payload else json.loads(payload["content"][0]["text"]))
            if candidate_status["terminal"]:
                break
            time.sleep(0.5)
        if candidate_status["state"] != "succeeded":
            raise RuntimeError(f"Edited scenario run failed: {candidate_status}")
        send(process, {
            "jsonrpc": "2.0", "id": 180, "method": "tools/call",
            "params": {"name": "compare_runs", "arguments": {
                "baseline_run_id": run["run_id"], "candidate_run_id": candidate["run_id"],
                "quantity": "air_flow_rate", "limit": 10,
            }},
        })
        edited_compare_response = receive(process)
        if edited_compare_response.get("result", {}).get("isError"):
            raise RuntimeError(edited_compare_response)
        edited_payload = edited_compare_response["result"]
        edited_comparison = (edited_payload["structuredContent"].get("result", edited_payload["structuredContent"])
                             if "structuredContent" in edited_payload else json.loads(edited_payload["content"][0]["text"]))
        if edited_comparison["compatible_matches"] < 1:
            raise RuntimeError("Edited scenario had no compatible baseline results")
        send(process, {
            "jsonrpc": "2.0", "id": 200, "method": "tools/call",
            "params": {"name": "run_parameter_study", "arguments": {
                "baseline_model_path": str(project / "SES Version 4.1" / "Samples" / "normal.inp"),
                "integration_time_steps_seconds": [0.1, 0.2],
                "maximum_simulation_time_seconds": 60,
            }},
        })
        study_response = receive(process)
        if study_response.get("result", {}).get("isError"):
            raise RuntimeError(study_response)
        study_payload = study_response["result"]
        study = (study_payload["structuredContent"].get("result", study_payload["structuredContent"])
                 if "structuredContent" in study_payload else json.loads(study_payload["content"][0]["text"]))
        study_status = None
        for poll_index in range(120):
            send(process, {
                "jsonrpc": "2.0", "id": 201 + poll_index, "method": "tools/call",
                "params": {"name": "get_parameter_study_status", "arguments": {"study_id": study["study_id"]}},
            })
            response = receive(process)
            payload = response["result"]
            study_status = (payload["structuredContent"].get("result", payload["structuredContent"])
                            if "structuredContent" in payload else json.loads(payload["content"][0]["text"]))
            if study_status["terminal"]:
                break
            time.sleep(0.5)
        if study_status["state"] != "completed":
            raise RuntimeError(f"Parameter study did not complete successfully: {study_status}")
        print(json.dumps({
            "protocol_version": initialized["result"]["protocolVersion"],
            "tools": sorted(names),
            "tool_call_ok": True,
            "inspect_model_complete": model["coverage"]["complete"],
            "validate_input_valid": validation["valid"],
            "run_id": run["run_id"],
            "run_status": status["state"],
            "comparison_matches": comparison["compatible_matches"],
            "scenario_id": scenario["scenario_id"],
            "scenario_run_id": candidate["run_id"],
            "scenario_comparison_matches": edited_comparison["compatible_matches"],
            "study_id": study["study_id"],
            "study_cases": study_status["completed_cases"],
        }))
    finally:
        if process.stdin:
            process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    main()
