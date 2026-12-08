# SES 4.1 interface findings

## Confirmed from source and manual

- `SES41.exe` receives the input filename as command-line argument 1 (`Winutil.for`, routine `GETARGU`, lines 62-101).
- With no extension it searches first for `.INP`, then `.SES`.
- Output uses the input basename: `.TMP` is the temporary output, `.PRN` is formatted output, and `.RST` is optional restart output (`Winutil.for`, lines 101-167).
- `Printer.ctl` is located relative to the executable (`Winutil.for`, lines 145-160).
- SES identifies itself as version 4.10 (`Dses.for`, line 48).
- A normal simulation prints `END OF SIMULATION` (`Dses.for`, format 9).
- The user manual describes the command-line input filename and output extensions on PDF pages 558-561.

## Observed locally

- Executable SHA-256: `99C35C383ACEB01A8D35EAA46C5A6DA38ACB22911EBF08D6317A60885FCDA32F`.
- `SES41.exe` contains an import string for `DFORMSG.DLL`, but the DLL is not required as a separately bundled file for the verified direct run. The earlier conclusion that it blocked SES was incorrect.
- Launching with PowerShell `Start-Process -WindowStyle Hidden` failed with a Windows relocation message. This was a launch-mode incompatibility with the legacy QuickWin executable.
- Direct invocation of `SES41.exe` with the copied `normal.inp` succeeded on 13 November 2026. It produced a 519,852-byte `normal.PRN` and a 2,715-byte `normal.RST`.
- The formatted output reports `END OF SES INPUT VERIFICATION. 0 ERRORS WERE FOUND.` and `END OF SIMULATION`.
- The normal successful simulation return code is `100`, not zero (`Dses.for`, lines 151-163 and 183-202). Return code `99` denotes successful input verification (`Input.for`, lines 2371-2375).
- `read_results` has been verified against that run for summary airflow (CFM), air velocity (FPM), and dry-bulb temperature (DEG F), retaining the SES summary window and raw artifact line provenance.
- A real stdio MCP handshake completed with protocol `2025-06-18`; tool discovery and `get_installation_info` invocation succeeded. The restricted test sandbox blocks/delays the Windows async event-loop initialization, so the end-to-end smoke test must run with normal local process permissions.
- `inspect_model` parses the complete SES Forms 1-14 sequence without executing the model. It reports model settings and entities with source-line provenance. `validate_input` adds explicitly static count, ID, cross-reference, range, zone-membership, and program-control checks; it does not claim solver acceptance or engineering validity. The supplied `normal.inp` returns 11 line sections, 4 ventilation shafts, 15 nodes, 2 train routes, 2 train types, and 5 environmental-control zones.
- Milestone C supports immutable Form 5C shaft-fan and Form 13 program-control scenarios, asynchronous isolated execution, exact summary-result comparison, and sequential 2-10 case integration-timestep studies. Acceptance runs proved a successful fan shutoff scenario and a successful two-case study. Separate rejected test scenarios also confirmed that static validity does not predict dynamic fan-flow-limit acceptance by SES.
- Milestone D detailed-output support parses the repeated `INSTANTANEOUS THERMODYNAMIC CHARACTERISTICS FOR EACH SUBSEGMENT` table for sensible/latent heat load, dry-bulb temperature, and humidity ratio. Results retain original units, time, section/partition, artifact, and raw line. R02 baseline and modified-fire runs were checked directly at partition `313-313-5` for 10-20 seconds.
- Source-backed detailed fields now also include effective air volume (ft3), backward/forward boundary airflow (ft3/s), and Reynolds number. Boundary airflow signs mean flow leaving through the named end is positive. Exact-time history comparison and threshold timing were verified across all 101 R02 samples without interpolation; the 15-second ignition case delayed 500 deg F attainment by 5 seconds.
- D3 fire-study acceptance completed three sequential R02 cases at 20, 30, and 40 million BTU/hr. All solver runs succeeded. At partition `313-313-5`, peak temperatures at 100 seconds were 743.507, 1087.559, and 1368.150 deg F; first sampled 500 deg F attainment was 15, 12, and 12 seconds. Windows manifest reads/replacements use bounded retry after a transient file-lock race was observed during the first attempt.
- The completed-study summary tool reproduced those three R02 cases directly from their managed artifacts, reported zero failed cases, retained run IDs and raw-line provenance, and classified the peak-temperature response as nondecreasing with heat-release rate. Threshold times are sampled values; the tool does not interpolate or claim engineering validity.
- Milestone E network screening ranks per-partition sampled extrema with optional time and section filters. A full-history scan of the 40 million BTU/hr R02 case ranked 652 partitions and identified `313-313-5` as hottest at 1368.150 deg F at 100 seconds; each partition had 101 thermodynamic samples. The ranking selects the thermodynamic table when the same quantity also appears in a different instantaneous table, preventing duplicate location/time samples.
- Spatial extrema comparison matched all 652 partitions between the R02 baseline and 40 million BTU/hr case, with no unmatched locations. The largest peak-temperature changes were +366.242 deg F at `313-313-5`, +193.087 deg F at `313-313-6`, and +117.159 deg F at `313-313-7`. This comparison subtracts each run's sampled per-partition extremum; the two extrema are not required to occur at the same time.
- Operator handover verified the installed Codex registration with `codex mcp get ses41`: enabled stdio transport, the absolute project virtual-environment Python executable, arguments `-m ses_mcp.server stdio`, and a configured `SES_MCP_CONFIG`. The installed CLI help confirms `codex mcp add NAME --env KEY=VALUE -- COMMAND...`; official OpenAI documentation confirms `codex mcp add` and `codex mcp list` as the registration and verification flow. A fresh isolated wheel build was not verified in the restricted sandbox because its attempt to fetch the declared Hatchling build backend was blocked by DNS/network policy; the existing editable environment and 47-test suite remain operational.
- Milestone G template assessment classified `Samples/R02.inp` as a structural reference for the 12 km twin-bore concept: complete parsed Forms 1-13, two routes, two train types, five scheduled stops per route, 113 line sections, 132 nodes, 27 shafts, and nine fan types. The target cannot be produced by scaling text: counts, network geometry, nodes, routes, stops, section sequences, initial trains, and controls must be regenerated; ventilation, fire, fan, train, environmental-control, and print records require review.
- Diagram-derived all-form acceptance on 18 November 2026 generated draft
  `20261118T115440Z-fd5d6d16` with two line sections, one powered shaft, four nodes,
  one generic branched junction, three preserved R02 fan types, two generated routes,
  one preserved train type and two initial trains. MCP parsing and static validation
  reported zero errors/warnings. Direct SES41 execution produced
  `experimental-diagram.PRN`, reported `END OF SES INPUT VERIFICATION. 0 ERRORS WERE
  FOUND`, proceeded with simulation, and ended with `END OF SIMULATION`. The managed
  subprocess attempt in this sandbox failed before input reading with Windows error 623;
  the approved direct launch succeeded, so this was launch-environment evidence rather
  than an SES record failure.
- PL3/R02 revision cross-check on 18 November 2026 rejected R02 as a companion model
  for `PL3_SESNetworkDiagram-v07.pdf`: a four-sheet 15-ID visual spot-check found seven
  drawing IDs absent and dimensional mismatches for all eight shared IDs. Independent
  PDF vector extraction recorded 161 section observations, 159 unique IDs, and two
  conflicting duplicate labels: sections 128 and 228 are each shown as both 327.18
  sq ft / 62 ft and 249.33 sq ft / 773 ft on sheet 2. These are drawing/revision review
  blockers, not values the MCP may resolve by guessing.
- PL3 sheet-1 conservative twin-track acceptance on 18 November 2026 generated a
  connected 28-section/28-node graph with four generic junctions, an 18-section BL
  route and a 17-section BR route. The first solver run exposed synthetic node IDs above
  SES's external-ID limit of 999; the typed writers and generation gate now reject that
  condition. Corrected draft `20261118T121740Z-96020e3e` passed MCP parsing/static
  validation, SES input verification with zero errors, and ended with `END OF
  SIMULATION`. This proves the partial sheet topology is executable, not that ambiguous
  crossover connectivity or engineering assumptions are correct.
- PL3 was then extended across the unambiguous sheet-2 approach through BL section 127
  and BR section 227. The resulting boundary model contains 36 sections/nodes, four
  junctions, a 22-section BL route and a 21-section BR route. Both routes terminate at
  the same computed elevation immediately before the quarantined 128/228 labels.
  Draft `20261118T122305Z-3ff46c47` passed static validation, SES input verification
  with zero errors, and reached `END OF SIMULATION`. Duplicate segment IDs are illegal
  in `Lsins.for`; therefore neither conflicting 128/228 variant was inserted or renamed.
- A deliberately separate PL3 post-gap fragment was extended across sheets 2-3 from
  shared station sections 530-548 to exits 168/268. It contains 61 sections, 60 nodes,
  five generic junctions and two independent 10,752 ft routes. Generated draft
  `20261118T122809Z-53e787ab` has 688 records and passed MCP static validation with zero
  errors/warnings. Direct SES41 execution produced a 503,271-byte PRN (SHA-256
  `C72F6150AA69A58E8BAE1C7B849D28C5EC4F69CBE45FCCD01FE1F0F4150D0D7C`), reported
  zero input-verification errors and reached `END OF SIMULATION`. This does not resolve
  the quarantined 128/228 gap or validate the inferred crossover and gradients.
- The post-gap fragment was subsequently extended through PL3 sheet 4 to terminal
  sections 196/296. The resulting 99-section/97-node graph has seven generic junctions
  and two independent 17,113 ft routes. Draft `20261118T123457Z-cc6088a8` contains
  1,081 records and passed static validation with zero errors/warnings. Direct SES41
  execution produced a 774,428-byte PRN (SHA-256
  `901DD769D078C151218227D25FF2AD0A11C6A751D147BCC82CDF2D04DDC74F8B`), zero input
  errors and `END OF SIMULATION`. Ancillary station ventilation branches remain omitted.
- A conservative Wilshire/Rodeo entrance increment added line sections 585/587 and
  passive Form 5 shaft 595, producing 102 total sections, 99 nodes and nine generic
  junctions. Draft `20261118T123840Z-d4931e9c` passed static validation and direct SES
  verification with zero errors, then reached `END OF SIMULATION`. Its 795,026-byte PRN
  has SHA-256 `08C9AC2C043AA522DAB4CF4D6408788C8D71AD759527921250BEA654AAFA035F`.
  Fan/damper branches remain quarantined pending reviewed geometry, curves and states.
- Ancillary evidence screening is now exposed as the 50th MCP tool. It classifies
  passive shafts, powered shafts, station entrances, ventilation ducts, fans and
  dampers as ready, ready-with-review or blocked, and returns the exact missing fields.
  The PL3 Sheet 4 review classified two passive assemblies ready-with-review and four
  active/topology-dependent assemblies blocked, with no malformed-input errors.
- Cross-example PDF extraction now supports both PL3 `A/L` and Baltimore `A/P/L`
  section labels and preserves perimeter evidence. The five supplied PDFs yielded 769
  observations, 761 per-document unique IDs and seven conflicts across three
  extractable documents. APM was correctly classified as lacking vector text, while
  LT2 has vector text but no supported section-label pattern; neither zero result is
  reported as an empty network.
- Page-level annotation extraction now retains chainages/direction suffixes, grades,
  feature counts, station text and fan capacities without assigning them to topology.
  The Baltimore page-1 draft contains 23 catalog-backed sections, 20 nodes, five
  cross-passages and two equal 4,319 ft routes; its elevation loops resolve consistently.
- Real SES verification exposed Form 3 minimums not previously checked: line-segment
  area must be 75–10,000 sq ft and total perimeter 30–1,000 ft. The five drawn Baltimore
  cross-passages (46 sq ft, 27 ft perimeter) produced five Type 20 and five Type 21
  errors. Both constraints are now enforced statically. A second attempt proved that a
  degree-two shared node cannot carry atmospheric boundary conditions (Type 166).
  Corrected experimental draft `20261118T130121Z-21f3117a` omits—not enlarges—the five
  passages and uses explicit conceptual plenum section 799 to feed both tracks. Its
  199,204-byte PRN (SHA-256
  `7909BDAF03D0BE0D96F4BAA5A4818D348B88A256B60C89271EAD3A4FF3324ED2`) reports zero
  input errors and `END OF SIMULATION`.
- Baltimore page 2 establishes the real twin-track merge/split through Mondawmin
  Station, removing the need for the temporary conceptual page-1 portal plenum. SES
  exposed Type 70 for all eight shared station sections because 806 sq ft with an 89 ft
  perimeter is geometrically impossible. The review graph preserves those drawing
  values; the solver subset applies the existing explicit reviewable perimeter default.
  Corrected draft `20261118T130547Z-c5541dbc` produced a 288,303-byte PRN (SHA-256
  `781956D61C51CF3B5AB7B35C0252E0A015E70C46A68A907F12BDA345FD5ECD9A`), zero input
  errors and `END OF SIMULATION`. Static validation/generation now catch this relation.
- The Baltimore page-3 route-core extension contains 42 solver sections, 43 nodes and
  two 8,285 ft paths. Cross-passages 814–817 and active fan sections 912/913 remain
  quarantined. Draft `20261118T130911Z-7d8840a5` produced a 370,187-byte PRN (SHA-256
  `89DE0FD43DDCE0F1BDAB1C47A4C2417ABB516F5E4497614A30FE73BE2E2BE954`), reported zero
  input errors and reached `END OF SIMULATION`.
- The reusable managed conversion workflow is exposed through create, list, read and
  generate-from-plan MCP tools. Plans persist diagram hashes, reviewed topology, route
  continuity, ancillary readiness, focused questions and next tools. Route readiness
  requires length and gradient evidence. Live discovery reports 54 tools and the
  automated suite reports 105 passed/1 skipped.
- End-to-end plan acceptance used Baltimore plan `20261118T131848Z-f357f611` to create
  draft `20261118T131848Z-b49e0b55` without resupplying topology. The generated manifest
  retains the plan ID/path and diagram SHA-256. Direct SES produced a 370,190-byte PRN
  (SHA-256 `1F248E8741BDD523301FF263BA8BF19135906E70C6FE8FDAE02DF98204A83C84`), zero input
  errors and `END OF SIMULATION`.
- Vector-PDF evidence extraction is now available inside the MCP using declared
  PyMuPDF support. Live discovery reports 55 tools. A managed PL3 extraction reproduced
  161 observations, 159 unique IDs and conflicts 128/228; a managed APM extraction
  correctly returned `no_vector_text_visual_or_ocr_review_required` rather than an
  empty-network conclusion. The suite reports 107 passed/1 skipped.
- Image-only conversion acceptance used the handwritten APM diagram. A conservative
  visual transcription retained only sections 500/505/510 (267 ft total), explicitly
  defaulted missing area/perimeter and excluded ambiguous approaches, fans and PSD
  branches. Managed plan `20261118T132357Z-cc95e964` produced 77-record draft
  `20261118T132357Z-56135821`. Direct SES produced a 68,210-byte PRN (SHA-256
  `E5E303E05384DCDFD0E4469B13A8E51BF4DFF2C6C28AC5BD35981AD12B67BEBA`), zero input
  errors and `END OF SIMULATION`.
- Assisted topology drafting is exposed through managed catalog list/read, paired-route
  drafting with explicit cross-connections, shared-ID merge/split drafting, SVG preview
  generation and a draft-approval gate. Draft readiness includes graph consistency,
  gradients, SES geometry ranges, area/perimeter consistency and the SES node/section
  relation. Shared-block classifications remain explicit visual-review proposals.
- End-to-end assisted-topology acceptance used PL3 catalog `20261118T132222Z-5224fc62`,
  topology draft `20261118T134500Z-6ceeeb6e`, conversion plan
  `20261118T134500Z-6b0fb189` and generated input `20261118T134500Z-e1216209`.
  Direct SES produced a 189,471-byte PRN (SHA-256
  `1F872A75E03D96C549087C408B22D970195E549536629B689BC12596BB303042`), zero input
  errors and `END OF SIMULATION`.
- Shared-route acceptance used PL3 draft `20261118T153538Z-d0df8270`, plan
  `20261118T153606Z-9f3ca627`, and 578-record input `20261118T153606Z-8eac517e`.
  The 50-node/51-section graph contains three shared blocks and two 32-section routes.
  Run `20261118T155154Z-272e3005` reported zero verification errors, a completion
  marker and no fatal marker. Live discovery reports 60 tools; tests report
  112 passed/1 skipped.
- Reviewed source corrections are accepted as separate, provenance-bearing overrides;
  raw extracted catalogs are not rewritten. The confirmed PL3 duplicate label
  `Seg 128/228 A=249.33ft2 L=773ft` was corrected to paired sections 136/236 in draft
  `20261118T155840Z-0d0d6b20`. Full-route input `20261118T155846Z-c7dffcc5` contains
  99 sections, 97 nodes and two 61-section routes. Run `20261118T160000Z-de6917c4`
  completed with zero verification errors and no fatal marker.
- Immutable catalog-backed topology extension is exposed for visually reviewed passive
  branches. PL3 extension `20261118T160455Z-1f569cb6` added entrance sections 585/587
  and passive shaft 595, producing 99 nodes, 102 sections and one shaft. Generated input
  `20261118T160502Z-d2678c9b` passed managed run `20261118T160518Z-dace81d8` with zero
  verification errors and no fatal marker. Live discovery now contains 61 tools.
- PL3 review confirmed dashed cross-passages as open connections and hexagonal IDs as
  shafts. Exact attachment chainages come from the aligned lower annotations, not
  drawing scale. Draft `20261118T161737Z-f30caf16` adds 20 cross-passage shafts and its
  122-section/21-shaft generated model passed run `20261118T161755Z-54391108` with zero
  verification errors.
- Century City draft `20261118T161836Z-e6a1c7a5` adds catalog-backed shafts 563, 567
  and 575. Its 125-section/24-shaft input `20261118T161842Z-50ac2c75` passed run
  `20261118T161853Z-17dae1c9` with zero verification errors and no fatal marker.
- Reviewed Westwood/UCLA geometry for section 550 and shaft 541 was preserved in draft
  `20261118T163603Z-c9b8b84c`. Together with catalog sections 533, 537, 553, 554 and
  556, it produced a 132-section/29-shaft input. Run `20261118T163619Z-cf098b99`
  completed with zero verification errors; shaft 545 remains explicitly omitted.
- Confirmed shaft 545 geometry completed passive draft `20261118T163910Z-b36865b9`.
  Its 107-node/133-section/30-shaft input `20261118T163916Z-54a48d4c` passed managed
  run `20261118T163928Z-2441c955` with zero verification errors and no fatal marker.
- Immutable route orientation now supports reviewed right-hand running and source-grade
  direction. PL3 draft `20261118T164305Z-c796e523` sends BL toward decreasing chainage,
  BR toward increasing chainage, and corrects route-core gradient signs to the chainage
  arrow. Input `20261118T164401Z-f4ad90f0` includes three scheduled station stops per
  route and passed run `20261118T164423Z-0f33fab0` with zero verification errors.
- The route-profile resolver now begins at the supplied reference node, allowing proper
  signed reverse traversal. Live discovery contains 62 tools; tests report
  113 passed/1 skipped.
- The dedicated Windows-1252 fixed-width writer passed unchanged byte-for-byte round trips for all supplied templates: `R02.inp` (81,302 bytes, SHA-256 `b64f1fabc6c82270308237f0927582af2bbd08cb55199ea25eb43547c94f7323`), `normal.inp` (13,144 bytes, SHA-256 `6be4b334e99637887af61a23f3cc430cbea21621784278a0bfb562a7629f9b6c`), and legacy `inferno.inp` (4,898 bytes, SHA-256 `1caa67480bb5a25b8acddf6cd0d731a7419aaaa35456f23f1503b315f14e77a0`). The writer preserves mixed line endings, records line/Form/field edit provenance, and rejects overflow rather than truncating. Existing scenario edits now use the same field formatter.
- Typed Forms 1D, 2A, 3A-3E, 6A-6B, and 8A-8F builders passed parser round-trip tests without positional drift. The 12 km, 1.5 km-spacing twin-bore preview produces nine chainage markers, 16 interstation sections/segments, 18 nodes, two directional routes, seven intermediate stops per route, and 177 records with SHA-256 `ccd8ceb6a1f3e269a5ad5b29a4397cdc3ce7a9fcacc6a19aa3444599851fd5cc`. The reverse route uses signed section sequence `-2008` through `-2001`. It remains non-executable because station volumes and a complete train/control assembly are not yet generated.
- Form 9 reuse avoids fabricated propulsion data: R02 train type 1 (`TS73 TYPICAL TUBE LINE`) is extracted byte-preserved from lines 1377-1390 as 14 records with SHA-256 `12e7a8811877f06d6f6cd4c9a71b5a48439eec6fc21b24491c396661a75f5950`. Its project suitability remains subject to engineering review.
- The first complete generated draft exposed three SES-only constraints absent from the initial static checks: section IDs are limited to 1-999, node count cannot exceed total sections plus one (requiring the bores to be connected), and Form 1G cannot enable fire simulation without an unsteady heat source. These checks were added to generation/validation. A second SES verification exposed fixed-field rounding at the theoretical minimum perimeter and the Form 12 ±10 deg F temperature-tabulation limit; both were corrected and the Form 12 field label/check was added.
- Experimental draft `20261118T103704Z-d82cd310` contains 211 records, 17 line sections/segments (including one conceptual cross-passage), 18 nodes, two routes, one preserved train type, and two initial trains. Static validation reported zero errors and warnings. Real run `20261118T103722Z-d314b64f` then completed in 0.91 seconds with return code 100, zero SES input-verification errors, `END OF SIMULATION`, and no fatal marker. This proves software/solver acceptance only; stations are scheduled stops rather than modeled station volumes, and ventilation/emergency systems remain absent.
- Enhanced draft `20261118T105357Z-d3d92f47` replaces stop-only geometry with explicit station trackway volumes: nine station segments and eight interstation tunnel segments per bore, plus the conceptual connecting passage. It contains 373 records, 35 sections/segments, 36 nodes, and two 17-section routes while retaining the 12 km center-to-center length. Run `20261118T105423Z-f51e2615` completed in 1.05 seconds with return code 100, zero verification errors, `END OF SIMULATION`, and no fatal marker. Detailed result parsing returned 61 dry-bulb samples at partition `101-101-1`, from 68.000 deg F at 0 seconds to 69.941 deg F at 120 seconds in the first five returned samples. Summary tables were not requested by the generated print controls.

## Current uncertainty

- Whether SES closes consistently without user interaction for every model and failure mode.
- Additional `.PRN` tables and engineering checks to prioritize beyond the supported summary and instantaneous thermodynamic results.

The MCP must report the installation as unready until a real sample completes and its output is verified.
