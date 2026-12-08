# SES 4.1 MCP User Guide

## Source-grounded FORTRAN workflow

When an operator has configured an authorized source root:

1. Call `get_source_index_status` and check `configured`, `current`, and warnings.
2. Call `build_source_index` when missing or stale. It reads but never modifies source.
3. Use `search_fortran_source` for a bounded exact, symbol, routine, comment,
   declaration, or reference search (for example, a heat-transfer phrase).
4. Use `inspect_fortran_routine` on an exact match, then
   `trace_fortran_symbol`, `find_fortran_callers`, and `find_fortran_callees`.
5. Use `get_algorithm_evidence` to combine lexical source hits and configured
   text-document passages. Codex—not the tool—interprets the returned evidence.

Citations contain a managed file identity, physical line range, routine where known,
and SHA-256. `root-1/path/file.f` means a file beneath the first configured root; the
absolute root is deliberately represented by a path hash in status responses. An
excerpt fails if the current file hash no longer matches the index.

The parser preserves physical ranges for continued statements but performs static,
heuristic analysis. A lexical read/write result is not a complete runtime data-flow
trace. Duplicate definitions and unresolved calls are reported rather than silently
resolved. Source evidence explains implementation text; manuals document intended
physics; actual runs show solver behaviour; engineering validity still requires
qualified judgement.

## 1. What this MCP does

The SES 4.1 MCP lets an AI client such as Codex inspect, validate, run, and analyse
Subway Environmental Simulation (SES) Version 4.1 models through structured tools.
It wraps the existing `SES41.exe`; it does not replace or reimplement the SES solver.

The MCP protects source models by creating immutable scenario copies and isolated run
directories. Results retain their SES units and, where available, identify the source
artifact and line number.

> SES outputs are engineering estimates. A successful calculation or an MCP screening
> result is not proof of physical validity, code compliance, or standards compliance.

## 2. Recommended workflow

1. Call `get_installation_info` before the first simulation.
2. Use `inspect_model` to understand the model and supported records.
3. Run `validate_input` for static checks.
4. Run the baseline with `run_simulation` and monitor it with `get_run_status`.
5. Read summary or detailed results.
6. Create a separate scenario or parameter study if changes are required.
7. Compare the scenario with the baseline using compatible entities, units, and time
   definitions.

Static validation and a successful solver run answer different questions. A model can
pass the MCP's static checks and still be rejected by SES during execution.

## 3. Installation and model tools

### `get_installation_info`

Checks the configured SES installation, executable, `Printer.ctl`, run directory,
permitted model roots, and optional third-party tools. It reports readiness and detected
issues without starting a simulation.

Use this first in a new session.

### `inspect_model`

Parses supported SES Forms 1–14 without changing or executing the input file. The
response describes model settings and entities such as line sections, shafts, fan
curves, nodes, routes, train types, heat sources, controls, and initially operating
trains. Parsed entities include input-line provenance.

### `validate_input`

Performs bounded static checks for record structure, counts, IDs, references, ranges,
zone membership, and program controls. The response distinguishes errors and warnings
and explicitly states that SES execution and engineering validity were not assessed.

## 4. Scenario tools

### `draft_metro_model_spec`

Creates a conceptual twin-bore metro specification from a sparse written brief and
optional notes interpreted from a sketch. Core inputs are route length, station spacing,
headway, and maximum speed. If any are absent, the tool returns focused questions rather
than guessing the scale of the system.

When reasonable defaults are enabled, secondary values such as tunnel diameter,
station length, dwell time, acceleration, braking, train length, mass, and gradient are
filled with explicitly labelled illustrative assumptions. The response calculates
station chainages, interstation lengths, cross-sectional quantities, service frequency,
and unit conversions.

This is a drafting tool. It does not yet write or execute an SES input file, and every
default requires project review. Codex can inspect an attached plan/profile sketch and
pass a textual interpretation to the MCP; the MCP itself does not infer dimensions from
image pixels.

### Network-diagram interpretation

`list_network_diagram_examples` inventories supported PDF, legacy Visio, modern Visio,
PNG, and JPEG files beneath configured `network_diagram_roots`. It reports hashes,
formats, size, bounded PDF page-count hints, and PDF/image exports that share the same
stem as a Visio source. The default root is `NetworkDiagramExamples` relative to the
configuration file or server working directory.

`inspect_network_diagram` accepts only a file within those roots. For a legacy `.vsd`
file it selects a same-stem PDF or image when present and returns a structured visual
interpretation checklist. Codex must inspect every relevant page and transcribe nodes,
sections, endpoints, lengths, gradients, portals, stations, shafts, and boundary notes.
Illegible or ambiguous annotations remain review issues; they are never guessed.

`validate_network_diagram_interpretation` checks the transcribed node/section graph for
missing or duplicate identifiers, unknown endpoints, self-links, non-positive lengths,
non-numeric or unusually large gradients, disconnected components, and orphan nodes.
This is a transcription and topology gate only. It does not prove SES record validity,
physical correctness, ventilation adequacy, or standards compliance.

`assess_network_diagram_ancillaries` screens evidence completeness before shafts,
station entrances, ventilation ducts, fans or dampers are converted into SES records.
For active equipment it requires explicit connectivity, curve provenance, operating
direction and schedule/state evidence; these values are never silently defaulted.
Passive perimeter, roughness, grate area, stack height and loss assumptions may be
reported as `ready_with_review`, but remain visible review fields. The response lists
each missing blocking field so an MCP client can ask a focused follow-up question.

### Managed diagram-to-SES conversion plans

`create_network_diagram_conversion_plan` is the high-level entry point. Given a
permitted diagram and any reviewed nodes, sections, routes and ancillaries, it writes a
hashed plan beneath `runs/model_drafts/diagram-conversions`. It distinguishes visual
interpretation, topology, route and active-equipment blockers. Ordered routes must be
continuous and every route section must have length and gradient evidence before the
route core is declared ready. It returns focused questions instead of silently filling
active-device data.

`list_network_diagram_conversion_plans` provides bounded discovery of saved plans.
`read_network_diagram_conversion_plan` retrieves readiness, evidence and questions;
topology inputs are optional and bounded by `entity_limit`.

`generate_experimental_input_from_conversion_plan` takes a ready plan ID and reviewed
train template and generates the complete experimental Forms 1–13 input. One route is
mirrored when only one is supplied; two routes retain independent paths. The generated
manifest records the conversion plan ID/path and source diagram hash. Static validation
remains mandatory and SES execution remains a separate step.

### Assisted topology drafting

`list_network_diagram_catalogs` and `read_network_diagram_catalog` provide bounded
access to managed extracted evidence. `draft_paired_route_topology_from_catalog` takes
one or two ordered section-ID lists, optional explicit cross-connections and reviewed
section gradients. It proposes synthetic nodes, attaches catalog geometry/provenance,
validates the graph, checks SES geometry and node/section limits, and writes both a JSON
draft and an SVG network sketch. Missing/conflicting IDs, grades, impossible geometry
or disconnected paired components remain blockers with focused questions.

`approve_topology_draft_to_conversion_plan` is the acceptance gate. It refuses drafts
with unresolved gradients or SES geometry blockers and otherwise creates the managed
conversion plan used by plan-to-input generation. Corrections are made by drafting a
new proposal, preserving prior evidence. Independent paired tracks and explicit
cross-connections are supported.

`draft_shared_route_topology_from_catalog` handles two ordered routes that deliberately
reuse section IDs. Shared IDs must occur in the same order on both routes. The tool
proposes merge and split nodes, groups contiguous shared IDs, classifies each group as
a station volume or shared track/crossover using a configurable area threshold, and
highlights the proposal in the SVG sketch. The classification is evidence for visual
review, not an operating interpretation. Missing/conflicting catalog IDs, reversed
shared order, missing gradients, invalid geometry and graph errors block approval.
`reviewed_section_overrides` can resolve a confirmed drawing-label error without
altering the raw extracted catalog. Every override requires the section ID, corrected
area/length (and optional perimeter), source page, displayed label and a review note;
the draft records it as `reviewed_source_correction`.

`extend_topology_draft_with_catalog_sections` creates a new immutable topology draft
from a reviewed parent. The caller supplies new node IDs/kinds and explicit endpoint
connections for catalog-backed sections. The tool refuses missing/conflicting catalog
geometry, duplicate IDs, unknown endpoints and missing gradients, then validates the
whole graph and writes a focused ancillary SVG. It is intended for passive branches
whose connectivity has been visually reviewed; it does not infer fan or damper states.
For drawing-wide generic labels, a connection may instead carry complete
`reviewed_geometry` with page, displayed label and review note. Raw catalog evidence
remains unchanged.

Acceptance used managed PL3 catalog `20261118T132222Z-5224fc62` and a reviewed ordered
22-section route. Draft `20261118T134500Z-6ceeeb6e` produced an SVG review sketch with
no graph, gradient or geometry blockers. Approval created plan
`20261118T134500Z-6b0fb189`, which generated input draft
`20261118T134500Z-e1216209`. Direct SES verification reported zero errors and reached
`END OF SIMULATION`.

Shared-route acceptance used a catalog-backed PL3 subset beginning at section 560.
Draft `20261118T153538Z-d0df8270` proposed three shared blocks (560–570, 166 and
580–590) around the two independent track paths, producing 50 nodes and 51 sections.
Approval created plan `20261118T153606Z-9f3ca627`; generated input
`20261118T153606Z-8eac517e` passed static validation and managed SES run
`20261118T155154Z-272e3005` completed with zero input-verification errors.

Subsequent drawing review confirmed that the second label reading `Seg 128/228`,
`A=249.33ft2`, `L=773ft` is mislabeled and represents sections 136/236. That correction
is preserved explicitly in full-route draft `20261118T155840Z-0d0d6b20`, rather than
changing the raw PDF catalog. It produced a 97-node/99-section graph with two complete
61-section routes, plan `20261118T155846Z-3931ef38`, and 1,077-record input
`20261118T155846Z-c7dffcc5`. Managed SES run `20261118T160000Z-de6917c4` completed
with zero input-verification errors and no fatal marker.

The first immutable passive extension is draft `20261118T160455Z-1f569cb6`. It attaches
catalog sections 585/587 to a reviewed entrance junction and section 595 to an external
shaft boundary, yielding 99 nodes, 102 sections and one ventilation shaft. Plan
`20261118T160502Z-b3f132f9` generated input `20261118T160502Z-d2678c9b`; managed SES
run `20261118T160518Z-dace81d8` completed with zero verification errors and no fatal
marker. Cross-passages and powered ducts remain excluded because their synthetic SES
IDs, damper states, fan curves, flow directions and schedules require review.

Drawing review subsequently established that dashed cross-passages are normally open
and their adjacent hexagonal numbers are SES shaft IDs. The dashed lines align with
existing circular nodes and exact printed chainages; no drawing-scale interpolation or
track-section splitting is used. Draft `20261118T161737Z-f30caf16` adds 20 open shafts
824/825, 827–838 and 850–864 using the page-specific generic CP dimensions. Its
99-node/122-section model contains 21 shafts and passed SES run
`20261118T161755Z-54391108` with zero verification errors.

Century City entrance shafts 563/567 and external shaft 575 are fully catalog-backed.
Draft `20261118T161836Z-e6a1c7a5` adds them at drawing node 572, producing 101 nodes,
125 sections and 24 shafts. Generated input `20261118T161842Z-50ac2c75` passed managed
SES run `20261118T161853Z-17dae1c9` with zero verification errors. Westwood/UCLA
section 550 and shafts 541/545 remain excluded because their geometry is not labelled.

Reviewed geometry subsequently supplied area 517.5 ft² and length 106.75 ft for
Westwood/UCLA section 550 and shaft 541; catalog section 553 already has the same
dimensions. Draft `20261118T163603Z-c9b8b84c` adds shafts 533, 537, 541, 554 and 556
plus entrance sections 550/553. Its 107-node/132-section model contains 29 shafts.
Generated input `20261118T163610Z-8cddb18c` passed managed SES run
`20261118T163619Z-cf098b99` with zero verification errors. Shaft 545 remains omitted
pending its reviewed dimensions.

Shaft 545 was subsequently confirmed at area 517.5 ft² and length 106.75 ft. Final
passive draft `20261118T163910Z-b36865b9` therefore contains the complete reviewed
Westwood/UCLA connection, 107 nodes, 133 sections and 30 shafts. Generated input
`20261118T163916Z-54a48d4c` passed managed SES run
`20261118T163928Z-2441c955` with zero verification errors and no fatal marker.

`orient_topology_draft_routes` creates an immutable reviewed travel-direction revision.
For PL3, right-hand running establishes BL toward decreasing chainage and BR toward
increasing chainage. Because the drawing gradients follow the increasing-chainage
arrow, route-core gradients are sign-corrected relative to the original left-to-right
transcription. Draft `20261118T164305Z-c796e523` preserves this decision and reverses
the BR route. Generated input `20261118T164401Z-f4ad90f0` schedules stops at the centres
of Westwood/UCLA, Century City and Wilshire/Rodeo using provisional 100 km/h speed,
90-second headway and 30-second dwell. Managed SES run `20261118T164423Z-0f33fab0`
completed with zero verification errors and no fatal marker.

This acceptance also corrected the elevation/route-profile resolver to honour the
supplied reference node. Reverse traversal now emits signed section IDs and reversed
grades; a dedicated regression test covers the behavior.

`preview_network_from_diagram_interpretation` connects a reviewed transcription to the
typed fixed-width writers. For a connected graph containing portals and ordinary
junctions and passive single-section shafts, it produces bounded Forms 1D, 2A-2B,
3A-3E, 5A-5B/5D, and 6A-6B record previews,
a complete-record SHA-256 hash, and a list of geometry defaults requiring review.
Section length is mandatory; area, perimeter, and roughness may be supplied per section
or are filled from explicit illustrative defaults.

Multiway nodes are conservatively encoded as SES aerodynamic type 7, zero total
pressure change, and are explicitly flagged for junction-model review. The converter
represents a degree-one node labelled `shaft` and its connected section using Form 2B
and passive Forms 5A, 5B and 5D. Shaft length is mandatory; area, perimeter, grate free
area, and stack height can be transcribed explicitly or remain reviewable defaults.
No Form 5C is emitted when no fan types exist. Nodes labelled as fans or dampers remain
blocked because fan curves/schedules and damper behaviour require dedicated reviewed
inputs. Diagram gradients are
retained as interpretation evidence but are not yet converted to SES stack height,
because the diagram direction and elevation sign convention must be established first.
The returned records remain a partial preview and are not executable.

`preview_fan_type_record_block` extracts one complete Form 7A-7B block from an allowed
SES template, preserving its three source records byte-for-byte and reporting its hash,
source lines, density, run-up time, operating limits, and eight pressure/flow points.
This is evidence and reuse support, not fan selection or suitability assessment.

When a shaft section supplies `fan_type`, `fan_on_time_seconds`,
`fan_off_time_seconds`, and `fan_direction`, the diagram preview additionally requires
`fan_template_model_path`. SES fan types are sequential, so a reference to type 3 copies
reviewed Form 7 blocks 1, 2, and 3 from that template, records each hash, updates Form
1D, and emits Form 5C for every shaft. Direction is limited to -1, 0, or 1 and must be
reviewed against the Form 2B node orientation. The MCP does not infer fan performance
from a drawing label or duty point.

### Diagram gradients and elevations

`resolve_network_diagram_elevations` converts section lengths and gradients into signed
rises and absolute node elevations. The caller must provide a reference node and its
elevation. The default explicit convention is `from_node_to_node_rise`: a positive
gradient means elevation increases from the section's `from_node` toward its `to_node`.
Use `from_node_to_node_fall` only when the drawing defines positive gradient in the
opposite sense.

The solver propagates elevations across the connected graph and checks alternate paths
against a configurable tolerance. A contradictory closed loop is an error. Missing
gradients and nodes unreachable from the reference are reported as unresolved rather
than assigned zero. Grades outside ±10% are flagged because SES train-route input checks
that range.

An optional ordered `route_section_ids` list produces cumulative chainage, signed grade,
and end elevation for each track section. Reverse traversal is detected from graph
connectivity and reverses the section sign. The diagram record preview uses the same
solution to populate Form 3A line-segment stack height and Form 5B shaft stack height.
It refuses to map diagram gradients until `reference_node_id` is supplied. Route-profile
values are review data for subsequent Form 8 generation; they do not modify a route
silently.

`preview_train_routes_from_diagram_profile` accepts an explicit ordered forward section
list and reviewed station-node IDs. It generates two complete Form 8A-8F route blocks.
The reverse route reverses section order and signs, negates each grade, rebuilds
cumulative track locations in its own scheduling range, and mirrors scheduled stop
locations. Noncontiguous routes, unknown station nodes, unresolved elevations, and
grades outside ±10% are rejected.

Form 8C elevation fields are deliberately written as zero so SES follows the supplied
reviewed grade. This avoids the SES behaviour where a nonzero end elevation overrides
the entered grade and makes the first record establish the route elevation datum.
Absolute elevations remain visible in `elevation_profile` for checking. Radius,
coasting, and energy-sector data are not inferred. Train type, maximum speed, headway,
dwell time, route order, and stop-node selection remain explicit review inputs.

For twin-track drawings, supply `reverse_section_ids`, `reverse_reference_node_id` and
`reverse_station_node_ids`. The second route is then solved independently rather than
being manufactured by reversing the first route's physical sections. Each direction
may have a different length, section count, gradient profile and set of IDs. The
complete diagram generator accepts the same optional independent reverse-path inputs.

### Complete diagram-derived input

`generate_experimental_diagram_input` assembles the reviewed components into one
managed SES input beneath `runs/model_drafts/<draft-id>`. It writes nothing unless the
complete byte stream reparses and passes static validation. Its manifest records the
network, route, fan and train hashes, elevation profile, source templates, inputs,
parsed counts, diagnostics, and form-by-form provenance.

Form handling is explicit:

- Form 1: generated options, counts, weather and design conditions.
- Form 2: diagram-derived line and shaft connectivity.
- Form 3: diagram-derived line geometry, stack height and initial conditions.
- Form 4: zero heat sources unless a later reviewed fire workflow adds them.
- Form 5: diagram-derived passive or powered shaft data and schedules.
- Form 6: diagram-derived portals and generic zero-pressure-change junctions.
- Form 7: byte-preserved sequential fan blocks from the reviewed template.
- Form 8: generated forward and reverse track sections, stops and sequences.
- Form 9: byte-preserved reviewed train definition.
- Form 10: one bounded initial train per route.
- Form 11: zero environmental-control zones.
- Form 12: bounded print controls.
- Form 13: integration and simulation-duration controls.
- Form 14: absent because restart-read is explicitly disabled.

This creates an executable experimental model, not a design model. Zero-count Forms 4
and 11 mean those systems are omitted, not validated as unnecessary. Generic junctions,
geometry defaults, fan/train suitability, initial trains and controls require project
review. Run SES verification and retain the PRN evidence before interpreting results.

### Diagram/model revision cross-check

`build_diagram_model_crosscheck_manifest` links a permitted diagram to an allowed SES
model without assuming they are the same revision. It hashes both sources, exports all
parsed nodes, sections, geometry, shafts, routes, fan types and source lines, validates
the resulting graph, and stores a managed JSON manifest. Optional visual observations
compare a page/ID and observed length or area against the model with explicit tolerance.
Missing IDs and dimensional mismatches remain visible blockers.

For vector PDFs, `scripts/extract_network_diagram_catalog.py` is an optional offline
helper. It records every `Seg` label with page, ID, area and length, groups repeated IDs,
and reports inconsistent variants. It deliberately does not infer connectivity,
direction, gradients, fans, dampers or cross-passage state.

`extract_network_diagram_pdf_evidence` provides the same supported extraction directly
through MCP using the declared PyMuPDF runtime dependency. It accepts only configured
PDF roots, hashes the source, writes a managed full catalog beneath
`runs/model_drafts/diagram-catalogs`, and returns bounded counts, conflicts and page
annotation totals. Image-only files are explicitly classified for visual/OCR review;
zero observations never mean that the network is empty.

Image-only diagrams can still enter the managed workflow through explicit visual
transcription. The APM acceptance example conservatively transcribed only the clearly
legible route from handwritten node 500 through 505 and 510: three sections of 105,
82 and 80 ft. Area/perimeter were absent and therefore remain generated review defaults;
zero grade is an explicit assumption. Western approaches, fans, PSD branches and the
pseudo continuation were excluded. Managed plan `20261118T132357Z-cc95e964` generated
draft `20261118T132357Z-56135821`, which passed SES verification with zero errors and
reached `END OF SIMULATION`.

The extractor accepts both PL3-style `A/L` labels and `A/P/L` labels used by the
Baltimore example, retaining perimeter when present. A zero-observation result is
classified as either no vector text (visual/OCR review required) or readable vector
text with no supported section-label pattern; it must never be interpreted as an empty
network. `scripts/audit_network_diagram_pdfs.py` applies this test to every PDF in a
folder and writes individual hashed catalogs plus a bounded `index.json` summary.

The supplied five-PDF audit extracted 769 observations and 761 per-document unique
section IDs from three PDFs, with seven conflicts. APM requires visual/OCR review and
LT2 requires a different label parser or manual transcription. Baltimore produced 430
observations for 427 unique IDs and exposed conflicts for IDs 516 and 734.

Page-level topology assistance additionally records chainages with direction suffixes,
grade annotations, station/portal and cross-passage feature counts, and fan-capacity
notes. These remain page evidence and are never automatically assigned to sections.
The first Baltimore review fragment uses page 1 only: 23 catalog-backed sections, 20
nodes, two 4,319 ft track paths and five dimensioned cross-passages. Its four grade-zone
boundaries reconcile exactly to the printed section lengths, but the adopted signs and
cross-passage operating states remain review items.

SES rejected the complete drawn fragment because each 46 sq ft / 27 ft perimeter
cross-passage is below the Form 3 minimums of 75 sq ft and 30 ft. Static validation now
checks the SES 75–10,000 sq ft area and 30–1,000 ft total-perimeter ranges before a run.
The preserved review topology was not altered. A separate solver subset omits those
five passages and adds explicitly conceptual section 799 from one atmospheric portal
to a junction feeding both tracks. Draft `20261118T130121Z-21f3117a` passed SES input
verification with zero errors and reached `END OF SIMULATION`. This proves only that
the bounded record representation executes; section 799 is not drawing geometry.

The Page 2 extension replaces that temporary boundary abstraction with the real
catalog-backed Mondawmin route core. Sections 118/218 merge both tracks into shared
station sections 500/502/503/504/506/507/510/512; sections 120/220 split them before
122/222. The drawing's 806 sq ft area and 89 ft perimeter for all eight station sections
violate the geometric area/perimeter relationship and produced SES Type 70 errors.
Static validation and generation now detect this condition. The review graph retains
both drawing values; only the solver subset omits the incompatible perimeter and uses a
visible generated-review default. Corrected draft `20261118T130547Z-c5541dbc` passed
SES verification with zero errors and reached `END OF SIMULATION`.

Page 3 continues with paired sections 124–132 and 224–232. Its route-core solver subset
contains 42 sections and 43 nodes, with two equal 8,285 ft paths. Cross-passages
814–817 and the Ruskin 912/913 fan system remain outside the solver subset. The printed
126/226 length does not exactly reconcile with its adjacent chainages and is retained as
a review discrepancy. Draft `20261118T130911Z-7d8840a5` passed zero-error SES input
verification and reached `END OF SIMULATION`.

The consolidated workflow was accepted using managed Baltimore plan
`20261118T131848Z-f357f611`. A single plan-to-input call produced draft
`20261118T131848Z-b49e0b55`; its manifest links back to the plan and diagram hash.
Direct SES verification reported zero errors and reached `END OF SIMULATION`.

The tested PL3/R02 comparison demonstrated why this gate is required: all eight shared
IDs in a 15-item four-sheet spot-check had different dimensions and seven drawing IDs
were absent from R02. PL3 vector extraction found 161 observations for 159 unique IDs,
with conflicting duplicate geometry for IDs 128 and 228 on sheet 2. R02 must not be
used as PL3's companion input without a separately established revision mapping.

The first conservative PL3 increment transcribes sheet 1's visually traceable BL path
and BR paths as one connected 28-section/28-node graph. BL contains 18 track sections
over 2,634 ft; BR contains 17 over 2,434 ft. Shared crossover/station sections are reused
rather than duplicated, producing four generic junctions. Synthetic transcription nodes
remain within SES's 1-999 external-ID range and are not asserted drawing node numbers.
The chainage-derived sheet gradients produce independent Form 8 profiles. A corrected
partial model passed SES input verification with zero errors and reached `END OF
SIMULATION`; crossover connectivity, symbols and all omitted branches still require
review before extending the model.

The next safe increment extends BL through section 127 and BR through section 227 on
sheet 2, stopping immediately before the conflicting 128/228 labels. It contains 36
sections/nodes and independent 22/21-section routes. Both endpoints resolve to the same
elevation. This boundary model also passed SES input verification with zero errors and
reached `END OF SIMULATION`. SES source confirms duplicate segment IDs are rejected, so
the two drawing variants are neither combined, silently selected nor assigned invented
replacement IDs.

A separate post-gap fragment now tests the visually traceable station-side network from
sections 530-548 through sheet 3, without claiming to bridge the unresolved 128/228
gap. It contains 61 sections and 60 nodes, with two independent 10,752 ft paths through
the shared station sections 560-570 and crossover section 166. Sections 136/236 use the
773 ft chainage difference and the visually indicated 249.33 sq ft track area; this
inference remains tagged for review. Draft `20261118T122809Z-53e787ab` passed complete
MCP parsing and static validation, SES input verification with zero errors, and reached
`END OF SIMULATION`. The crossover interpretation, gradient signs, station ancillary
systems, and the missing connection across 128/228 remain engineering review items.

That fragment has now been extended across sheet 4 to both drawn terminal tracks. The
larger graph contains 99 sections and 97 nodes; its independent BL and BR paths are each
17,113 ft and pass through three shared station volumes. All added route dimensions are
catalog-backed from page 4. The Wilshire/Rodeo entrance, ventilation/fan branches and
dampers are deliberately excluded pending a separate ancillary-system interpretation.
Draft `20261118T123457Z-cc6088a8` passed static validation and real SES input
verification with zero errors, then reached `END OF SIMULATION`. This is structural
solver acceptance only; the shared-station joins, crossover states, gradient signs and
the upstream 128/228 discontinuity still require project review.

The first Sheet 4 ancillary increment adds catalog-backed sections 585 and 587 from the
station volume to the shared concourse node, plus section 595 as a passive station
entrance shaft. It increases the graph to 102 sections and 99 nodes. Draft
`20261118T123840Z-d4931e9c` passed static validation, SES input verification with zero
errors, and reached `END OF SIMULATION`. The passive-shaft representation and external
boundary conditions require engineering review. Fan/damper branches associated with
870/875/924/926/928 and sections 960/962/964 remain excluded because the drawing does
not provide enough catalog geometry and operating data to generate them safely.
The managed `pl3-sheet4-ancillary-review.json` package applies the generic ancillary
screen to six assemblies: the entrance and concourse are ready with review, while the
under-platform ducts and three fan assemblies remain blocked. It records source hashes
and does not treat nearby numeric symbol labels as section dimensions.

Typed Form 2 and Form 6 writers reject external node or section IDs above 999. This
solver limit is checked before file generation; it was added after the first PL3
experimental launch exposed the omission.

Recommended workflow:

1. List the examples and select the PDF export where one exists.
2. Inspect all pages and create a structured transcription with explicit uncertainties.
3. Validate the transcription and resolve errors before generation.
4. Preview typed records from supported portions of the reviewed graph; resolve every
   reported topology or geometry blocker.
5. Run normal SES parsing, static validation, solver verification, and engineering
   review on any generated input.

### `assess_metro_generation_template`

Checks whether an allowed SES model is a useful structural reference for a target metro
concept. It verifies complete parser coverage, directional route count, train data,
network/node data, and a scheduled-stop pattern. The result separates Forms that must
be regenerated from those that may be adapted only after review.

The supplied `R02.inp` qualifies as a structural reference for a twin-bore concept, but
not as a scalable project template. Its network IDs, geometry, routes, schedules,
initial trains, and controls must be regenerated. Its fire, ventilation, fan, train,
environmental-control, and print records require project-specific review.

### `verify_template_round_trip`

Loads an allowed Windows-1252 SES input into the fixed-width writer without requesting
any edits, renders it again, and compares the complete byte stream and SHA-256 hash. It
does not create an output file. A successful result proves preservation of comments,
spacing, unsupported values, and original line endings for the unchanged template.

The underlying writer rejects values that do not fit their declared field width rather
than silently truncating them. Every future edit records its source line, SES Form,
field index, width, previous field text, and resulting field text.

### `preview_twin_bore_network_records`

Builds a bounded preview of typed Form 1D counts, Form 2A connectivity, Forms 3A–3E
segments, Forms 6A–6B nodes, and Forms 8A–8F directional routes. It calculates node and
section IDs, IP-unit tunnel geometry, subsegment counts, portal conditions, stops,
headway, speed, and signed route sequences, then returns the complete record-set hash
and a caller-bounded record preview.

The preview is deliberately not executable. Stations are still chainage markers rather
than modeled station volumes, and train definitions, ventilation, print and program
controls are not yet assembled into a complete input. All defaults remain marked for
review.

### `preview_train_type_record_block`

Extracts one complete Form 9 train block from an allowed parsed SES template, retaining
the original record text and returning its source-line range, SHA-256 hash and parsed
rolling-stock summary. This avoids inventing propulsion curves merely to make a draft
parse. Reuse always requires review of traction, braking, resistance, heat release,
aerodynamics and passenger assumptions.

### `generate_experimental_metro_input`

Assembles a complete managed SES input beneath `runs/model_drafts/<draft-id>`. It combines
explicit design/options records, generated tunnel sections, one conceptual connecting
cross-passage, portal/internal nodes, two directional routes, a byte-preserved reviewed
Form 9 train block, initial trains, print controls and program controls.

The tool reparses the complete file and runs all MCP static checks before writing it.
Generated station trackway volumes alternate with interstation tunnels while preserving
the requested center-to-center route length. Terminal stations use half-length segments
inside the modeled boundary. Geometry defaults remain illustrative, only one conceptual
cross-passage is present, and ventilation/emergency systems are not modeled. Run SES
verification separately and retain the resulting run ID.

### `create_scenario`

Creates a new, reviewable model under `runs/scenarios/<scenario-id>`. The baseline is
not overwritten. Supported changes currently include:

- Form 4B fire sensible heat-release rate, start/stop time, flame temperature, and area
- Form 5C shaft fan type, schedule, and direction
- Form 13 integration timestep and maximum simulation time

The response contains the scenario ID, new model path, hashes, validation result, and a
structured change summary.

## 5. Running SES

### `run_simulation`

Copies an allowed model into a unique run directory and starts `SES41.exe`. It returns a
run ID promptly; use that ID for status and result tools. Original models and the SES
installation remain untouched.

### `get_run_status`

Reports the persisted run state, elapsed time, process and solver evidence, return code,
completion or fatal markers, and bounded log tails. Terminal states include `succeeded`,
`failed`, `timed_out`, and `cancelled`.

Success requires verified SES completion evidence, not merely the existence of an
output file.

### `cancel_run`

Requests cancellation of the active process registered to one managed run ID. It does
not terminate unrelated SES processes. Partial artifacts are retained and marked as
partial.

### `list_run_artifacts`

Lists files belonging to a managed run, including their names and sizes. Typical SES
artifacts include formatted `.PRN` output and optional `.RST` restart output.

## 6. Reading and analysing results

### `read_results`

Reads supported `SUMMARY OF SIMULATION` results:

- Air-flow rate
- Air velocity
- Dry-bulb temperature

Values include original units, entity and partition information, summary window,
extrema and occurrence times, averages, and output provenance.

### `read_time_history`

Reads bounded sampled histories from supported instantaneous SES tables. Quantities
include:

- Dry-bulb temperature and humidity ratio
- Sensible and latent heat load
- Effective air volume
- Backward- and forward-end airflow
- Reynolds number
- Selected section-table quantities such as relative humidity and air velocity

Boundary airflow is retained in ft³/s. Positive flow leaves the subsegment through the
named boundary; negative flow enters it. No silent unit conversion or interpolation is
performed.

### `analyze_time_history`

Calculates the sampled minimum and maximum for one section/partition and can report the
first sampled time at or beyond a threshold. Threshold timing is based on printed
samples; it is not an interpolated crossing time.

### `rank_time_history_extrema`

Screens a whole network—or an optional section and time window—and ranks partitions by
their sampled maximum or minimum. This is useful when the critical location is not
known in advance. Each result includes partition, value, occurrence time, sample count,
unit, and raw-output provenance.

If a quantity occurs in more than one instantaneous table, network screening prefers
the thermodynamic table to prevent duplicate partition/time samples.

## 7. Comparing runs

### `compare_runs`

Compares exactly compatible summary results. Entities, partitions, units, and summary
windows must match. It reports absolute changes and only reports percentage changes
where they are meaningful.

### `compare_time_histories`

Compares one location at exactly matching sampled times. It reports the largest
absolute change and can compare sampled threshold-attainment times. It does not
interpolate mismatched time grids.

### `compare_partition_extrema`

Matches partitions between baseline and candidate runs, calculates each run's sampled
per-partition maximum or minimum, and ranks the largest absolute changes. Missing
locations are reported separately.

The extrema in the two runs may occur at different times. Use `compare_time_histories`
when point-by-point temporal alignment is required.

## 8. Exporting screening reports

### `export_screening_report`

Creates a persistent network-extrema ranking when given one run ID, or a spatial
extrema comparison when also given a candidate run ID. Reports are written beneath
`runs/reports/<report-id>`; callers cannot choose an arbitrary output directory.

Each export contains:

- `screening-report.json`, preserving the complete structured analysis and disclaimer
- `screening-report.csv`, containing the bounded ranked rows for spreadsheet use
- SHA-256 hashes, file sizes, the report ID, and creation time in the tool response

The CSV uses UTF-8 with a byte-order mark for compatibility with Microsoft Excel. Keep
the JSON file as the authoritative structured report because it retains method notes,
filters, unmatched-location information, and engineering limitations.

### `list_screening_reports`

Lists the newest managed reports with their report type, creation time, run IDs,
quantity, availability state, and row count. Responses are bounded and indicate when
additional reports exist.

### `read_screening_report`

Retrieves a report by its managed report ID. The ranked rows are bounded by `row_limit`,
and the response reports the complete row count and whether the returned data was
truncated. Current JSON and CSV file paths, sizes, and SHA-256 hashes are included.

Only IDs in the generated `YYYYMMDDTHHMMSSZ-xxxxxxxx` format are accepted. Arbitrary
paths and path traversal are rejected.

## 9. Parameter studies

### `run_parameter_study`

Creates and runs 2–10 integration-timestep cases sequentially. Each case receives its
own scenario and run ID.

### `run_fire_parameter_study`

Creates and runs 2–10 fire sensible heat-release-rate cases sequentially for a selected
Form 4B heat source.

### `get_parameter_study_status`

Returns the persisted study state and the state, scenario ID, run ID, and error details
for every case.

### `summarize_parameter_study`

For a completed study, reports per-case extrema, sampled threshold timing, failures,
provenance, and the observed peak trend at one selected section/partition. The trend is
descriptive of the executed cases and is not an engineering-validity assessment.

## 10. Example: R02 fire screening

A typical request sequence is:

1. Inspect and statically validate `SES Version 4.1/Samples/R02.inp`.
2. Run the unchanged model and retain its run ID as the baseline.
3. Create a fire scenario with a supported Form 4B heat-release-rate change.
4. Run the generated scenario model.
5. Use `rank_time_history_extrema` to locate the hottest partitions.
6. Use `compare_partition_extrema` to find where peak temperatures changed most.
7. Use `compare_time_histories` at a critical partition for an exact sampled-time
   comparison and optional threshold timing.
8. Use `export_screening_report` to preserve the ranked comparison as JSON and CSV.

Verified project acceptance work found partition `313-313-5` to be the hottest location
in the tested 40 million BTU/hr R02 case, at 1368.150 °F at 100 seconds. This is a test
result for that model and scenario, not a general design conclusion.

## 11. Storage and traceability

- Managed runs are stored under `runs/<run-id>`.
- Generated scenarios are stored under `runs/scenarios/<scenario-id>`.
- Parameter-study manifests are stored under `runs/studies/<study-id>`.
- Screening reports are stored under `runs/reports/<report-id>`.
- Run manifests record input and executable identity, timestamps, configuration,
  solver diagnostics, return code, and artifact inventory.

Keep run IDs, scenario IDs, and study IDs when recording or reviewing an analysis. They
are the links between MCP summaries and the underlying SES artifacts.

## 12. Current limitations

- Only explicitly supported input edits and output tables are exposed.
- The MCP does not perform regulatory or standards-compliance checks.
- Threshold crossings are sampled unless a future tool explicitly documents an
  interpolation method.
- SES is executed sequentially until broader concurrency and licensing behaviour are
  verified.
- Optional Next-In/Next-Out files are inventoried, but third-party execution is disabled.
- The legacy QuickWin executable must be launched normally; hidden-window launch modes
  are not supported.

