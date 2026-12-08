# Changelog

## Unreleased

- Added an optional offline, source-grounded FORTRAN knowledge layer with atomic
  hashed indexes, stale detection, fixed-form parsing, graph/symbol/COMMON navigation,
  bounded hash-verified excerpts, documentation evidence, and reviewed SES mappings.
- Added strict configured-root containment, symlink avoidance, bounded scanning, and
  explicit static-analysis/parser-coverage warnings.
- Added synthetic tests; no SES proprietary source or manual content is included.

## Unreleased

### Added

- Configured-root network-diagram discovery for PDF, Visio, and raster examples,
  including same-stem visual-export selection, hashes, and bounded metadata
- Static validation for model-assisted node/section transcriptions, including endpoint,
  value, duplicate-ID, connectivity, and orphan-node diagnostics
- Diagram-to-record conversion for portal and generic branched graphs, with typed
  fixed-width network records, hashes, reviewable defaults, source-backed type 7
  zero-pressure-change junctions, and explicit blockers for fan/damper topology
- Source-backed passive ventilation-shaft conversion using Form 2B and Forms 5A,
  5B and 5D, with parse-back verification and explicit geometry/stack-height defaults
- Byte-preserved Form 7 fan-block extraction and diagram-driven Form 5C scheduling,
  with sequential fan-type dependency enforcement, per-block hashes, provenance, and
  complete parse-back verification
- Datum-based diagram elevation solving with an explicit gradient sign convention,
  inconsistent-loop detection, unresolved-node reporting, optional ordered route
  profiles, and source-backed mapping to Form 3A/Form 5B stack heights
- Forward/reverse Form 8A-8F generation from reviewed diagram paths, including
  multi-section grades, mirrored scheduled stops, signed reverse sequences, SES-safe
  elevation-field handling, hashes, and complete parser round-trip tests
- Complete managed diagram-derived Forms 1-13 assembly with explicit zero-count Forms
  4/11, disabled-restart Form 14 policy, byte-preserved Forms 7/9, generated Forms
  2/3/5/6/8/10/12/13, form provenance, full parser/static-validation gates, and a real
  zero-verification-error SES run ending with `END OF SIMULATION`
- Managed diagram/model cross-check manifests with hashes, complete parsed topology,
  source provenance and structured visual ID/dimension comparisons, plus optional
  page-provenanced vector-PDF section catalog extraction and duplicate-conflict detection
- Independent directional Form 8 paths for twin-track diagrams, including separate
  section orders, reference nodes, stops, lengths and elevation profiles
- Conservative PL3 sheet-1 BL route skeleton with 18 catalog-backed sections,
  synthetic transcription nodes and explicit crossover/gradient/topology review gates
- PL3 sheet-1 twin-track merge with 28 shared/unique sections, independent 18/17-section
  BL/BR routes, chainage-derived gradients, SES 1-999 external-ID enforcement, and a
  real zero-input-error simulation ending with `END OF SIMULATION`
- PL3 sheet-2 pre-conflict extension through BL 127 and BR 227, producing a 36-section
  executable boundary model with independent 22/21-section routes, matching terminal
  elevations, zero SES input errors, and explicit 128/228 quarantine
- Separate PL3 sheets 2-3 post-gap fragment with 61 sections, 60 nodes, independent
  10,752 ft BL/BR paths, shared station/crossover topology, tagged chainage inference,
  and a real zero-input-error SES simulation ending with `END OF SIMULATION`
- Catalog-backed sheet-4 continuation of the post-gap PL3 fragment to terminal sections
  196/296, yielding a 99-section/97-node, 17,113 ft-per-path executable model with zero
  SES input-verification errors and an `END OF SIMULATION` result
- Conservative Wilshire/Rodeo ancillary increment using catalog-backed concourse
  sections 585/587 and passive entrance shaft 595; the 102-section/99-node draft passed
  real SES verification with zero input errors and completed its simulation
- Added `assess_network_diagram_ancillaries`, the 50th MCP tool, for explicit
  evidence-completeness screening of shafts, entrances, ventilation ducts, fans and
  dampers, plus a hashed PL3 Sheet 4 ancillary review package
- Generalized vector-PDF section extraction to optional perimeter-bearing `A/P/L`
  labels, added explicit image-only/unsupported-format statuses and regression tests,
  and added a repeatable five-PDF audit index for the supplied diagram examples
- Added page-provenanced chainage, grade, feature, station and fan-capacity annotations
  plus a conservative Baltimore page-1 twin-track topology draft
- Added static SES line-segment area (75–10,000 sq ft) and total-perimeter
  (30–1,000 ft) checks after real verification exposed the limits
- Added an explicit Baltimore solver subset that preserves the drawn review topology,
  omits undersized passages rather than changing them, and uses a clearly marked
  conceptual portal-plenum section; real SES verification completed with zero errors
- Extended the Baltimore route core through Mondawmin Station on page 2, added static
  area/perimeter geometric-consistency enforcement after SES Type 70 evidence, and
  completed a corrected zero-input-error simulation
- Extended the Baltimore route core through page 3 to two 8,285 ft paths while
  quarantining cross-passages and the Ruskin fan system; real SES verification passed
- Added managed diagram-to-SES conversion plans with persisted diagram identity,
  graph/route/ancillary readiness, focused questions, bounded list/read discovery and
  direct plan-to-input generation with manifest provenance
- Accepted the consolidated workflow end-to-end: a ready Baltimore plan generated a
  complete statically valid draft that passed real SES verification with zero errors
- Added PyMuPDF as a runtime dependency and exposed managed vector-PDF section,
  chainage, grade, feature, station and fan-capacity extraction directly through MCP,
  with explicit image-only classification and bounded conflict reporting
- Accepted an image-only diagram through explicit visual transcription: the conservative
  APM 500/505/510 route was planned, generated and verified by real SES with zero input
  errors while all ambiguous and active-equipment branches remained excluded
- Added managed catalog discovery/read and assisted paired-route topology drafting with
  catalog provenance, explicit cross-connections, confidence labels, SVG review sketches,
  focused blockers and an approval gate into conversion plans
- Accepted assisted topology end-to-end on a PL3 22-section route: catalog to sketch to
  approved plan to generated input to real zero-error SES simulation
- Added shared-ID route topology drafting with conservative merge/split inference,
  contiguous shared-block classification, SVG highlighting, reversed-order blocking,
  and approval into the managed conversion workflow
- Accepted a real PL3 shared-route subset with three shared blocks, 50 nodes, 51
  sections and two routes; the generated input passed SES verification with zero errors
- Added provenance-preserving reviewed section corrections for confirmed drawing-label
  errors without modifying raw extracted catalogs
- Corrected the duplicated PL3 128/228 label to sections 136/236 and accepted the full
  99-section, 97-node, two-route model through zero-error SES verification
- Added immutable catalog-backed topology extension with explicit reviewed endpoints,
  graph validation, provenance and ancillary SVG generation
- Attached PL3 entrance sections 585/587 and passive shaft 595 to the corrected route
  core; the resulting 102-section model passed SES verification with zero errors
- Added reviewed visual geometry support for source-wide generic labels without
  changing raw extracted catalogs
- Added 20 explicitly open PL3 cross-passage shafts at their printed chainages; the
  122-section model passed SES verification with zero errors
- Added fully dimensioned Century City entrance shafts 563/567/575; the resulting
  125-section, 24-shaft model passed SES verification with zero errors
- Added reviewed Westwood/UCLA section 550 and shaft 541 geometry with catalog-backed
  entrance sections; the 132-section, 29-shaft model passed SES verification
- Added confirmed shaft 545 geometry to complete the reviewed passive Westwood/UCLA
  topology; the 133-section, 30-shaft model passed SES verification with zero errors
- Added immutable reviewed route orientation for right-hand running and source-gradient
  direction, including an SVG direction preview
- Fixed reverse route profiling to honour its supplied reference node and emit signed
  reverse sections/grades; added regression coverage
- Accepted the operational PL3 model with opposing BL/BR directions and three station
  stops per route through zero-error SES verification
- Milestone G `draft_metro_model_spec` for assumption-aware concept drafting from sparse
  twin-bore metro briefs and interpreted sketch notes
- Template assessment with explicit regenerate/adapt/preserve strategies; the supplied
  R02 model is accepted only as a structural reference
- Byte-preserving Windows-1252 fixed-width document writer, overflow rejection, edit
  provenance, and unchanged-template round-trip verification
- Typed Form 1D, 2A, and 3A-3E builders with parse-back testing and a bounded 12 km
  twin-bore interstation record preview
- Typed Form 6 portal/unbranched nodes and Form 8 directional routes with stops,
  headway, speed and signed section sequences
- Byte-preserved extraction and hashing of complete template Form 9 train blocks
- Complete managed experimental input assembly with parse/static-validation gates and
  real SES acceptance of the 12 km twin-bore concept
- Explicit station trackway volumes in both bores, using alternating station/tunnel
  route sections while retaining the 12 km center-to-center alignment

## 0.2.0 — 13 November 2026

First operationally verified SES 4.1 MCP release for the supported scope.

### Added

- Complete supported Forms 1–14 inspection with source-line provenance
- Bounded static validation for counts, IDs, references, ranges, zones, and controls
- Isolated asynchronous SES execution, status, cancellation, manifests, and artifacts
- Summary and detailed sampled result parsing in original SES units
- Fire, fan, and program-control scenario creation without overwriting baselines
- Integration-timestep and fire heat-release-rate parameter studies
- Exact sampled-time comparisons, threshold timing, and study summaries
- Network-wide extrema ranking and compatible spatial baseline/scenario comparison
- Managed JSON/CSV screening export, report listing, and bounded report retrieval
- User and operator guides with verified Codex registration instructions

### Verified

- Direct and managed execution of supplied SES samples
- R02 fire scenarios and a 20/30/40 million BTU/hr study
- Real detailed histories and 652-partition network screening
- Codex live discovery of 22 tools and live invocation of report lifecycle tools
- 47 automated tests on the development host

### Known limitations

- SES results and MCP screening do not establish physical validity or compliance.
- Only explicitly supported input edits and output tables are exposed.
- Threshold times are sampled unless a tool explicitly states otherwise.
- Third-party Next-In/Next-Out execution remains disabled.
- A clean wheel build still requires declared build dependencies from a package index or
  local cache; it was not repeated inside the restricted network sandbox.

## 0.1.0

Initial execution, installation diagnostics, and early result-parsing foundation.
