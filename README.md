# SES 4.1 MCP Server

Local, stdio-based MCP integration for Subway Environmental Simulation 4.1 on Windows.
Current release: **0.2.0**. See [`CHANGELOG.md`](CHANGELOG.md).

For a workflow-oriented description of every exposed tool, see
[`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).
For installation, Codex registration, upgrades, and troubleshooting, see
[`docs/OPERATOR_GUIDE.md`](docs/OPERATOR_GUIDE.md).

Milestones A-D are complete for the supported scope: verified isolated execution,
complete input inspection and static validation, controlled scenarios and studies,
summary and detailed result extraction, exact comparisons, and fire-study analysis.
Milestone E network-wide engineering screening and managed JSON/CSV report export are
complete for the supported scope.

Milestone F operational handover and report management is complete for the supported
local scope. Original SES models are never overwritten. Direct execution of the supplied
`normal.inp` has been verified on this host; see `docs/SES_INTERFACE.md`.

Available MCP tools:

- `get_installation_info`
- `inspect_model` for SES Forms 1–14 with source-line provenance, including line
  segments, heat sources, shafts, fan curves, nodes, routes, train types, propulsion
  and control data, and initially operating trains
- `validate_input` for bounded static count, ID, cross-reference, design-condition,
  zone-membership, and program-control checks
- `create_scenario` for reviewable, non-destructive Form 4B fire-source changes,
  Form 5C shaft-fan scheduling/direction, and Form 13 timestep/duration controls
- `draft_metro_model_spec` for turning sparse twin-bore metro briefs or interpreted
  sketch notes into a structured concept with explicit defaults and review questions;
  it does not yet write SES input records
- `list_network_diagram_examples`, `inspect_network_diagram`, and
  `validate_network_diagram_interpretation` for discovering permitted PDF/Visio
  references, selecting an available visual export, and checking a transcribed graph
  before it is used for generation
- `preview_network_from_diagram_interpretation` for converting a validated diagram
  transcription into typed Forms 1D, 2A-2B, 3A-3E, passive 5A-5B/5D, and 6A-6B;
  generic branches use the source-backed zero-pressure-change junction type, while
  fan curves and dampers remain explicit blockers
- `preview_fan_type_record_block` for extracting and hashing a complete byte-preserved
  Form 7A-7B performance curve from an allowed template; diagram fan references require
  sequential reviewed blocks through the highest selected type
- `resolve_network_diagram_elevations` for propagating an explicit gradient sign
  convention from a surveyed datum into node elevations, section stack heights, and an
  optional ordered chainage/elevation profile, with loop-consistency checks
- `preview_train_routes_from_diagram_profile` for generating paired forward/reverse
  Form 8 routes from an ordered diagram path, including track grades, mirrored stops,
  headway, speed, dwell, and correctly signed reverse section sequences; independent
  directional paths are supported for twin-track diagrams with separate IDs
- `generate_experimental_diagram_input` for assembling a managed complete Forms 1-13
  diagram-derived input with explicit zero-count forms, reviewed fan/train blocks,
  parser/static-validation gates, hashes, provenance, and a Form 14 restart policy
- `build_diagram_model_crosscheck_manifest` for hashing a diagram and allowed companion
  model, exporting their complete parsed graph with source provenance, and recording
  structured visual ID/dimension matches, omissions and revision conflicts
- `assess_metro_generation_template` for checking an allowed SES model as a structural
  generation reference and identifying which Forms must be regenerated or reviewed
- `verify_template_round_trip` for proving that the fixed-width writer reproduces an
  allowed SES template byte-for-byte when no edits are requested
- `preview_twin_bore_network_records` for a bounded, non-executable preview of typed
  Forms 1D, 2A, 3A-3E, 6A-6B, and 8A-8F records for a conceptual twin-bore alignment
- `preview_train_type_record_block` for extracting and hashing a complete byte-preserved
  Form 9 rolling-stock block from an allowed, parsed template
- `generate_experimental_metro_input` for assembling a managed complete SES input from
  generated geometry/routes and a reviewed template train block; output remains clearly
  marked experimental and must pass parser and static validation before it is written
- `run_parameter_study` and `get_parameter_study_status` for bounded 2-10 case
  integration-timestep studies, executed sequentially with persisted case/run IDs
- `run_fire_parameter_study` for sequential 2-10 case sensible heat-release-rate studies
- `summarize_parameter_study` for case extrema, threshold timing, failures, provenance,
  and observed peak trend at a selected section/partition
- `run_simulation`, which stages the model, starts SES in the background, persists
  its PID and returns a run ID promptly
- `get_run_status` for persisted lifecycle state, elapsed time, solver markers, and
  bounded stdout/stderr tails
- `cancel_run`, restricted to the active process registered to the requested run ID
- `list_run_artifacts`
- `read_results` for `air_flow_rate`, `air_velocity`, and `dry_bulb_temperature`
- `read_time_history` for bounded detailed subsegment temperature, humidity ratio,
  heat loads, effective volume, boundary airflow, and Reynolds histories with provenance
- `analyze_time_history` for extrema and first sampled threshold attainment at a
  selected section/partition
- `rank_time_history_extrema` for network-wide sampled hot/cold or high/low
  partition screening, with an optional section and time-window filter
- `compare_partition_extrema` for ranking spatial changes in compatible per-partition
  sampled extrema between baseline and candidate runs
- `export_screening_report` for persistent, hashed JSON and CSV exports of network
  rankings or spatial comparisons under the managed run directory
- `list_screening_reports` and `read_screening_report` for bounded rediscovery and
  retrieval of managed reports by validated report ID
- `compare_time_histories` for exact sampled-time baseline/scenario changes and
  threshold-attainment shifts without interpolation
- `compare_runs` for exact entity/unit/partition/window matches, with absolute changes
  and percentage changes only for meaningful nonzero-baseline quantities
- Source-grounding tools: `get_source_index_status`, `build_source_index`,
  `search_fortran_source`, `inspect_fortran_routine`, `find_fortran_callers`,
  `find_fortran_callees`, `trace_fortran_symbol`, `inspect_common_block`,
  `get_fortran_source_excerpt`, and `get_algorithm_evidence`
- Reviewable mapping tools: `map_ses_input_field` and `map_ses_output_quantity`

The installation diagnostics also inventory the optional local Next-In/Next-Out package. Third-party executable and macro execution remains disabled until an explicit adapter and isolated verification workflow are implemented.

The optional local utility `scripts/extract_network_diagram_catalog.py` uses PyMuPDF to
extract page-provenanced vector section labels from a PDF. It reports duplicate geometry
variants without resolving them and does not infer topology or diagram symbols.
`scripts/build_pl3_route_skeleton.py` demonstrates conservative catalog-to-route
transcription with synthetic node IDs and explicit crossover/gradient review gates.

## Setup

The SES 4.1 solver and sample models are supplied separately. To run simulations,
configure the server to use your own authorized Windows installation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest
```

Copy `config.example.json` to `local-config.json`, adjust the permitted model roots, and set `SES_MCP_CONFIG` to its absolute path. If unset, paths default relative to the server working directory.

To enable source grounding, add only directories containing an authorized local copy to
`fortran_source_roots`; optionally add text/Markdown manual extracts to
`ses_documentation_roots`. Keep proprietary source and manuals outside version control.
The server starts normally with empty roots, and source tools then report
`not_configured`. Generated indexes belong under the writable `source_index_root` and
contain hashes and extracted structure, so they must also be treated as proprietary.

Run the stdio server with:

```powershell
.\.venv\Scripts\python.exe -m ses_mcp.server stdio
```

Register it with Codex using absolute paths:

```powershell
codex mcp add ses41 `
  --env 'SES_MCP_CONFIG=C:\path\to\ses-mcp\local-config.json' `
  -- 'C:\path\to\ses-mcp\.venv\Scripts\python.exe' `
  -m ses_mcp.server stdio
codex mcp get ses41
codex mcp list
```

This command shape was verified against the installed Codex CLI. See the operator guide
for replacement, reload, smoke-test, and troubleshooting procedures.

## Result support

`read_results` parses SES `SUMMARY OF SIMULATION` tables. It returns the original units, system/subsegment partition, entity description and nodes, summary time window, maximum and minimum values with their occurrence times, positive/negative averages, and the source artifact line. `read_time_history`, `analyze_time_history`, and `compare_time_histories` provide detailed sampled histories, extrema, threshold timing, and exact-time comparisons for the supported instantaneous thermodynamic fields.


`inspect_model` covers the complete SES 4.1 input sequence, including environmental
control zones, print groups, integration controls, and optional restart initialization.
Both the supplied `normal.inp` and legacy-formatted `Samples/inferno.inp` are covered
by regression tests; blank fixed-width numeric fields are interpreted as SES zeros.

`validate_input` is static validation only. Its response explicitly reports that an
SES solver run and engineering-validity assessment have not been performed.

Generated scenarios are stored under `runs/scenarios/<scenario-id>` and are accepted
by the inspection, validation, and execution tools. The supplied baseline is never
overwritten; hashes and a structured change summary are returned.

Parameter studies vary integration timestep or fire sensible heat-release rate across
2-10 unique values and run cases sequentially. Completed studies can be summarized at
a selected detailed-output location, including failed cases, extrema, sampled threshold
attainment, provenance, and the observed peak trend. A statically valid scenario may
still fail dynamically in SES; the managed run state and raw artifacts remain
authoritative for solver acceptance.

Detailed time-history support targets the repeated SES instantaneous thermodynamic
table. Boundary airflows are retained in ft³/s: positive values leave the subsegment
through the named boundary and negative values enter it, as defined in `Record.txt`.
Network-wide extrema ranking prefers that thermodynamic table when a quantity also
appears in another instantaneous table, avoiding duplicate partition/time samples.

## Safety and limitations

- Model paths must be inside configured model roots.
- Each execution receives a unique run directory and input snapshot.
- Success requires both return code zero and the verified `END OF SIMULATION` marker, with no known fatal marker.
- SES engineering output is not, by itself, proof of physical validity or regulatory compliance.
- SES41 is a legacy QuickWin executable and must be launched normally. Hidden-window or `CREATE_NO_WINDOW` launch modes are not supported.
- Source discovery never follows symlinks, accepts no root argument, and indexes only
  configured roots and extensions. Excerpts require an indexed root-relative identity,
  a bounded line range, containment after resolution, and an unchanged SHA-256.
- The initial FORTRAN parser is deterministic but not compiler-grade. It supports
  common fixed-form units, comments, column-6 continuations, declarations, `CALL`,
  `COMMON`, `INCLUDE`, assignments, and lexical references. Function-reference and
  alias/data-flow coverage is limited and reported in every relevant result.
- Static source evidence, documented SES physics, observed solver behaviour, and
  engineering judgement are distinct. None alone proves the others.

