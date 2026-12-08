const { convert, formatEngineering, units } = globalThis.SESConversions;
const { formCatalog, quantityUnits } = globalThis.SESFormCatalog;
const { parseSESInput, sesHourToTime } = globalThis.SESInputParser;

const state = {
  unitSystem: safeGet("ses-unit-system") || "SI",
  canonical: { dryBulb: null, wetBulb: null, pressure: null },
  activeView: "overview",
  activeTool: "select",
  selectedNode: null,
  currentForm: 2,
  form3Selected: 0,
  form3Tab: "general",
  form6Selected: 0,
  form7Selected: 0,
  form7ImpulseSelected: 0,
  form11Selected: 0,
  records: safeJson("ses-form-records", {}),
  nodes: [
    { id: 1, name: "Portal A", type: "Portal", x: 12, y: 67 },
    { id: 2, name: "Station 01", type: "Station", x: 47, y: 32 },
    { id: 3, name: "Portal B", type: "Portal", x: 83, y: 67 },
    { id: 4, name: "Shaft 01", type: "Surface node", x: 47, y: 12 },
  ],
  edges: [{ from: 1, to: 2 }, { from: 2, to: 3 }, { from: 2, to: 4, shaft: true }],
};

function safeGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
function safeSet(key, value) { try { localStorage.setItem(key, value); } catch { /* Editing still works without persistence. */ } }
function safeJson(key, fallback) { try { const value = JSON.parse(safeGet(key) || JSON.stringify(fallback)); return value && typeof value === "object" && !Array.isArray(value) ? value : fallback; } catch { return fallback; } }

const fieldQuantities = {
  dryBulb: "temperature", wetBulb: "temperature", pressure: "pressure",
  morningDryBulb: "temperature", morningWetBulb: "temperature", eveningDryBulb: "temperature", eveningWetBulb: "temperature",
  annualTemperatureAmplitude: "temperatureDelta", tesPropulsionMoving: "percent", tesPropulsionStopped: "percent",
  tesAuxMoving: "percent", tesAuxStopped: "percent", tesMaximumSpeed: "speed",
  averagePatronWeight: "mass",
};
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];

function showView(view) {
  state.activeView = view;
  $$(".view").forEach(el => el.classList.toggle("active", el.id === `${view}View`));
  $$(".nav-item[data-view]").forEach(el => el.classList.toggle("active", el.dataset.view === view));
  if (view === "sketch") renderSketch();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function openForm(number) {
  state.currentForm = Number(number);
  state.activeView = "generic";
  $$(".view").forEach(el => el.classList.toggle("active", el.id === "genericView"));
  $$(".nav-item").forEach(el => el.classList.toggle("active", el.dataset.form === String(number)));
  renderCurrentForm();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function recordsFor(sectionId) {
  const key = `${state.currentForm}:${sectionId}`;
  if (!state.records[key]) state.records[key] = [];
  return state.records[key];
}

function renderCurrentForm() {
  const schema = formCatalog[state.currentForm];
  $("#genericEyebrow").textContent = `FORM ${state.currentForm}`;
  $("#genericTitle").textContent = schema.title;
  $("#genericDescription").textContent = schema.description;
  $("#formSourceMapping").textContent = schema.source;
  $("#addRecord").textContent = schema.singleton ? "Reset values" : "+ Add record";
  if (state.currentForm === 3) { renderForm3(schema); return; }
  if (state.currentForm === 6) { renderForm6(schema); return; }
  if (state.currentForm === 7) { renderForm7(schema); return; }
  if (state.currentForm === 11) { renderForm11(schema); return; }
  $("#formSectionIndex").innerHTML = schema.sections.map(section => `<button data-scroll-section="${section.id}"><span>${section.record}</span>${section.title}<em>${recordsFor(section.id).length}</em></button>`).join("");
  $("#formSections").innerHTML = schema.sections.map(section => renderFormSection(section, schema.singleton)).join("");
  $$('[data-scroll-section]').forEach(button => button.onclick = () => document.getElementById(`section-${button.dataset.scrollSection}`).scrollIntoView({ behavior: "smooth", block: "start" }));
  bindFormWorkspace();
}

function renderForm3(schema) {
  const segments = recordsFor("geometry");
  if (segments.length === 0) segments.push({ sectionId: 1, segmentId: 1, segmentType: "1", title: "" });
  state.form3Selected = Math.max(0, Math.min(state.form3Selected, segments.length - 1));
  const segment = segments[state.form3Selected];
  const unit = quantity => quantityUnits[quantity]?.[state.unitSystem] || "";
  const field = (key, label, quantity = "", type = "number") => `<label><span>${label}${quantity ? `<small>${unit(quantity)}</small>` : ""}</span><input data-segment-field="${key}" type="${type}" ${type === "number" ? 'step="any"' : ""} value="${escapeHtml(segment[key] ?? "")}"></label>`;
  const related = section => `<div class="segment-related-heading"><div><span class="record-tag">${section.record}</span><strong>${section.title}</strong></div><button class="text-button" data-add-section="${section.id}">+ Add row</button></div><div class="table-scroll"><table><thead><tr>${section.fields.map(item => `<th>${escapeHtml(item.label)}${item.quantity ? `<small>${unit(item.quantity)}</small>` : ""}</th>`).join("")}<th></th></tr></thead><tbody>${recordsFor(section.id).map((record,row)=>`<tr>${section.fields.map(item=>`<td>${renderCell(section.id,row,item,record[item.key])}</td>`).join("")}<td class="row-actions"><button data-delete-row="${section.id}:${row}">×</button></td></tr>`).join("")}</tbody></table></div>`;
  const panels = {
    general: `<div class="segment-general"><div class="segment-title-row">${field("sectionId","Section")}${field("segmentId","Segment")}${field("title","Identification Title","","text")}</div><div class="segment-card"><h3>General</h3><div class="segment-grid"><label><span>Line Segment Type</span><select data-segment-field="segmentType">${["Tunnel","Station","Portal approach","Other"].map(option=>`<option ${segment.segmentType===option?"selected":""}>${option}</option>`).join("")}</select></label>${field("length","Segment Length","length")}${field("stackHeight","Stack Height","length")}${field("pressureChange","Pressure Change","fanPressure")}<label class="check-field"><input data-segment-field="fireSegment" type="checkbox" ${segment.fireSegment ? "checked" : ""}><span>Fire Segment</span></label>${field("area","Cross-section Area","area")}${field("wettedSurface","Wetted Surface","percent")}${field("subsegments","Number of Subsegments")}${field("steadySourceCount","Number of Steady Heat Sources")}</div></div><div class="segment-card"><h3>Surface portions</h3><div class="table-scroll"><table><thead><tr><th></th>${Array.from({length:8},(_,i)=>`<th>Portion ${i+1}</th>`).join("")}</tr></thead><tbody><tr><th>Perimeter <small>${unit("length")}</small></th>${Array.from({length:8},(_,i)=>`<td>${field(`perimeter${i+1}`,"","length")}</td>`).join("")}</tr><tr><th>Roughness <small>${unit("roughness")}</small></th>${Array.from({length:8},(_,i)=>`<td>${field(`roughness${i+1}`,"","roughness")}</td>`).join("")}</tr></tbody></table></div></div><div class="segment-card"><h3>Head Loss Coefficients</h3><div class="loss-grid"><strong></strong><strong>Positive flow</strong><strong>Reverse flow</strong><span>At forward limit</span>${field("forwardLoss","")}${field("reverseForwardLoss","")}<span>At back limit</span>${field("backForwardLoss","")}${field("reverseLoss","")}</div></div></div>`,
    subsegments: related(schema.sections.find(item => item.id === "initial")),
    ec: related(schema.sections.find(item => item.id === "sink")),
    heat: related(schema.sections.find(item => item.id === "steady")),
  };
  $("#formSections").innerHTML = `<article class="panel segment-editor"><aside class="segment-list"><div class="segment-list-head"><span>Sect</span><span>Seg</span></div>${segments.map((item,index)=>`<button class="${index===state.form3Selected?"active":""}" data-select-segment="${index}"><span>${escapeHtml(item.sectionId ?? "")}</span><strong>${escapeHtml(item.segmentId ?? index+1)}</strong></button>`).join("")}<button class="add-segment" data-new-segment>+ Add segment</button></aside><div class="segment-detail"><div class="segment-tabs">${[["general","General"],["subsegments","Subsegments"],["ec","EC Data"],["heat","Heat Loads"]].map(([id,label])=>`<button class="${state.form3Tab===id?"active":""}" data-segment-tab="${id}">${label}</button>`).join("")}</div><div class="segment-tab-panel">${panels[state.form3Tab]}</div></div></article>`;
  $('[data-segment-field="pressureChange"]')?.closest("label")?.remove();
  const segmentTypeSelect = $('[data-segment-field="segmentType"]');
  if (segmentTypeSelect && ![...segmentTypeSelect.options].some(option=>option.value===String(segment.segmentType))) {
    segmentTypeSelect.add(new Option(`${segment.segmentType} - SES segment type`, String(segment.segmentType)), 0);
    segmentTypeSelect.value = String(segment.segmentType);
  }
  $("#formSectionIndex").innerHTML = `<button data-segment-tab="general"><span>3A–3C</span>General</button><button data-segment-tab="subsegments"><span>3E</span>Subsegments</button><button data-segment-tab="ec"><span>3F</span>EC Data</button><button data-segment-tab="heat"><span>3D</span>Heat Loads</button>`;
  bindFormWorkspace();
  $$('[data-select-segment]').forEach(button => button.onclick = () => { state.form3Selected = Number(button.dataset.selectSegment); renderCurrentForm(); });
  $$('[data-segment-tab]').forEach(button => button.onclick = () => { state.form3Tab = button.dataset.segmentTab; renderCurrentForm(); });
  $('[data-new-segment]').onclick = () => { segments.push({ sectionId: "", segmentId: segments.length + 1, segmentType: "1", title: "" }); state.form3Selected = segments.length - 1; saveRecords(); renderCurrentForm(); };
  $$('[data-segment-field]').forEach(input => input.oninput = () => { segment[input.dataset.segmentField] = input.type === "checkbox" ? input.checked : input.value; saveRecords(); });
}

function renderForm6(schema) {
  const nodes = recordsFor("nodes");
  if (nodes.length === 0) nodes.push({ id: 1, aero: '3 - "T" Junction', thermo: "1 - Mixing Node", branch1: 0, branch2: 0, branch3: 0, aspectRatio: 1 });
  state.form6Selected = Math.max(0, Math.min(state.form6Selected, nodes.length - 1));
  const node = nodes[state.form6Selected];
  if (!Number.isFinite(Number(node.id)) || Number(node.id) < 0) { node.id = 0; saveRecords(); }
  if (node.thermo === "3 - Specified conditions") { node.thermo = "3 - Temp/Humidity Boundary"; saveRecords(); }
  const input = (key,label,quantity="") => `<label><span>${label}${quantity?`<small>${quantityUnits[quantity]?.[state.unitSystem]||""}</small>`:""}</span><input data-node-field="${key}" type="number" step="any" value="${escapeHtml(node[key]??"")}"></label>`;
  const aeroTypes=["0 - Straight Thru","1 - Tunnel to Tunnel Crossover","2 - Dividing Wall Termination",'3 - "T" Junction',"4 - Angled Junction",'5 - "Y" Junction',"6 - Saccardo Nozzle","7 - Zero Total Pressure Change","8 - Platform Screen Doors"];
  const thermoTypes=["1 - Mixing Node","2 - Partially mixed node","3 - Temp/Humidity Boundary"];
  const aeroCode=Number.parseInt(node.aero,10)||0;
  if (aeroCode===0 && Number.parseInt(node.thermo,10)===2) { node.thermo="1 - Mixing Node"; saveRecords(); }
  const marker=(x,y,key)=>`<circle cx="${x}" cy="${y}" r="14"/><text x="${x-5}" y="${y+5}">${escapeHtml(String(key).replace("branch",""))}</text>`;
  const center=`<circle class="node-centre" cx="180" cy="64" r="13"/><text x="175" y="69">X</text>`;
  const crossoverCenter=`<circle class="node-centre" cx="180" cy="64" r="13"/><text x="175" y="69">X</text>`;
  const straightCenter=`<circle class="node-centre" cx="300" cy="64" r="13"/><text x="295" y="69">X</text>`;
  const diagrams={
    0:`<path d="M28 38 H300 M28 88 H300 M300 38 V64"/>${straightCenter}`,
    1:`<path d="M28 25 H332 M28 64 H332 M28 103 H332"/>${crossoverCenter}${marker(105,45,"branch4")}${marker(105,83,"branch1")}${marker(255,45,"branch3")}${marker(255,83,"branch2")}`,
    2:`<path d="M28 28 H332 M28 64 H180 M28 100 H332"/>${center}${marker(120,82,"branch1")}${marker(235,64,"branch2")}${marker(120,46,"branch3")}`,
    3:`<path d="M28 90 H332 M180 90 V24 M150 24 V58 H180 M210 24 V58 H180"/>${center}${marker(90,90,"branch1")}${marker(270,90,"branch2")}${marker(180,28,"branch3")}`,
    4:`<path d="M28 92 H332 M180 92 L260 24 M210 92 L290 24"/>${center}${marker(95,92,"branch1")}${marker(270,92,"branch2")}${marker(255,38,"branch3")}<path class="angle" d="M218 70 A45 45 0 0 1 250 50"/>`,
    5:`<path d="M28 64 H180 M180 64 L275 20 M180 64 L275 108 M210 50 L288 15 M210 78 L288 113"/>${center}${marker(92,64,"branch1")}${marker(255,32,"branch2")}${marker(255,96,"branch3")}`,
    6:`<path d="M28 92 H332 M180 92 L260 24 M215 92 L292 24"/>${center}${marker(95,92,"branch1")}${marker(270,92,"branch2")}${marker(255,38,"branch3")}<path class="angle" d="M218 70 A45 45 0 0 1 250 50"/>`,
    7:`<path d="M28 28 H160 V64 M28 100 H160 V64 M332 18 L180 64 L332 112"/>${center}`,
    8:`<path d="M28 38 H332 M28 90 H332 M145 38 V90 M215 38 V90"/>${center}${marker(82,64,"branch1")}${marker(278,64,"branch2")}${marker(180,25,"branch3")}`,
  };
  const aeroFields=aeroCode===1?`${input("branch1","Branch 1")}${input("branch2","Branch 2")}${input("branch3","Branch 3")}${input("branch4","Branch 4")}${input("aspectRatio","Aspect Ratio")}`:aeroCode===2?`${input("branch1","Branch 1")}${input("branch2","Branch 2")}${input("branch3","Branch 3")}`:[3,4,5].includes(aeroCode)?`${input("branch1","Branch 1")}${input("branch2","Branch 2")}${input("branch3","Branch 3")}${input("aspectRatio","Aspect Ratio")}${[4,5].includes(aeroCode)?input("junctionAngle","Junction Angle"):""}`:aeroCode===6?`${input("branch1","Branch 1")}${input("branch2","Branch 2")}${input("branch3","Branch 3")}${input("junctionAngle","Junction Angle")}${input("momentumExchange","Momentum-exchange Coefficient")}${input("headLoss","Head-loss Coefficient")}`:aeroCode===8?`${input("branch1","Branch 1")}${input("branch2","Branch 2")}${input("branch3","Branch 3")}${input("aspectRatio","Aspect Ratio")}${input("closedHeadLoss","Closed-door Head-loss Coefficient")}`:"";
  const thermoCode=Number.parseInt(node.thermo,10)||1;
  const aerodynamicPanel=aeroFields?`<section><h3>Aerodynamic Data</h3>${aeroFields}</section>`:"";
  const partialInput=key=>`<input aria-label="${key}" data-node-field="${key}" type="number" step="any" value="${escapeHtml(node[key]??0)}">`;
  const thermodynamicPanel=thermoCode===2?`<section class="partial-mixing"><h3>Partial Mixing Node Configuration</h3><div class="partial-head"><strong>Thermal<br>SubNode A</strong><strong>Thermal<br>SubNode B</strong><strong>Thermal<br>SubNode C</strong></div><div class="partial-grid"><div>${partialInput("thermalA1")}${partialInput("thermalA2")}${partialInput("thermalA3")}</div><div>${partialInput("thermalB1")}</div><div>${partialInput("thermalC1")}${partialInput("thermalC2")}${partialInput("thermalC3")}</div></div></section>`:thermoCode===3?`<section><h3>Thermodynamic Data</h3>${input("dry","Boundary Dry-Bulb","temperature")}${input("wet","Boundary Wet-Bulb","temperature")}</section>`:"";
  $("#formSections").innerHTML=`<article class="panel node-editor"><aside class="node-list"><strong>Nodes</strong>${nodes.map((item,index)=>`<button class="${index===state.form6Selected?"active":""}" data-select-node="${index}">${escapeHtml(item.id??index+1)}</button>`).join("")}<button class="node-add" data-new-node>+ Add node</button></aside><div class="node-detail"><div class="node-top"><div><label class="node-id"><span>Node</span><input data-node-field="id" type="number" min="0" step="1" value="${escapeHtml(node.id??"")}"></label><div class="node-diagram"><svg viewBox="0 0 360 128" aria-label="${escapeHtml(aeroTypes.find(item=>item.startsWith(`${aeroCode} -`))||"Node connection diagram")}">${diagrams[aeroCode]||diagrams[0]}</svg></div></div><div class="node-types"><label><span>Aero Type</span><select data-node-field="aero">${aeroTypes.map(option=>`<option ${node.aero===option?"selected":""}>${escapeHtml(option)}</option>`).join("")}</select></label><label><span>Thermo Type</span><select data-node-field="thermo">${thermoTypes.map(option=>`<option ${node.thermo===option?"selected":""} ${aeroCode===0&&option.startsWith("2 -")?"disabled":""}>${escapeHtml(option)}</option>`).join("")}</select>${aeroCode===0?'<small class="compatibility-note">Partial Mixing is unavailable for Straight Thru nodes.</small>':""}</label></div></div>${aerodynamicPanel||thermodynamicPanel?`<div class="node-panels ${aerodynamicPanel&&thermodynamicPanel?"":"single"}">${aerodynamicPanel}${thermodynamicPanel}</div>`:""}</div></article>`;
  $("#formSectionIndex").innerHTML=`<button><span>6A</span>Node types</button><button><span>6B</span>Node data</button>`;
  $$('[data-select-node]').forEach(button=>button.onclick=()=>{state.form6Selected=Number(button.dataset.selectNode);renderCurrentForm();});
  $('[data-new-node]').onclick=()=>{nodes.push({id:nodes.length+1,aero:"0 - Straight Thru",thermo:"1 - Mixing Node",branch1:0,branch2:0,branch3:0,branch4:0,aspectRatio:1,junctionAngle:10});state.form6Selected=nodes.length-1;saveRecords();renderCurrentForm();};
  $$('[data-node-field]').forEach(control=>{control.oninput=()=>{node[control.dataset.nodeField]=control.value;saveRecords();};control.onchange=()=>renderCurrentForm();});
}

function renderForm7(schema) {
  const fans=recordsFor("fans");
  if(!fans.length) fans.push({type:1,title:"",density:"",runup:"",lowFlow:"",highFlow:""});
  state.form7Selected=Math.max(0,Math.min(state.form7Selected,fans.length-1));
  const fan=fans[state.form7Selected],fanType=Number(fan.type)||state.form7Selected+1;
  const curves=recordsFor("curve");
  for(const direction of ["Outflow","Inflow"]) for(let point=1;point<=4;point+=1) if(!curves.some(row=>Number(row.fan)===fanType&&row.direction===direction&&Number(row.point)===point)) curves.push({fan:fanType,direction,point,pressure:"",flow:""});
  const curveRows=direction=>curves.filter(row=>Number(row.fan)===fanType&&row.direction===direction).sort((a,b)=>Number(a.point)-Number(b.point)).slice(0,4);
  const input=(key,label,quantity="")=>`<label><span>${label}${quantity?`<small>${quantityUnits[quantity]?.[state.unitSystem]||""}</small>`:""}</span><input data-fan-field="${key}" type="${key==="title"?"text":"number"}" ${key==="title"?"":'step="any"'} value="${escapeHtml(fan[key]??"")}"></label>`;
  const table=direction=>`<section class="fan-curve-table"><h3>${direction==="Outflow"?"Exhaust Curve":"Supply Curve"}</h3><div class="fan-curve-head"><span>Total Pressure <small>${quantityUnits.fanPressure[state.unitSystem]}</small></span><span>Flow Rate <small>${quantityUnits.airflowCfm[state.unitSystem]}</small></span></div>${curveRows(direction).map(row=>`<div class="fan-curve-row"><input aria-label="${direction} pressure point ${row.point}" data-curve-key="pressure" data-curve-direction="${direction}" data-curve-point="${row.point}" type="number" step="any" value="${escapeHtml(row.pressure??"")}"><input aria-label="${direction} flow point ${row.point}" data-curve-key="flow" data-curve-direction="${direction}" data-curve-point="${row.point}" type="number" step="any" value="${escapeHtml(row.flow??"")}"></div>`).join("")}</section>`;
  const series=direction=>curveRows(direction).map(row=>({x:Number(row.flow),y:Number(row.pressure)})).filter(point=>Number.isFinite(point.x)&&Number.isFinite(point.y));
  const exhaust=series("Outflow"),supply=series("Inflow"),all=[...exhaust,...supply],maxX=Math.max(1,...all.map(point=>Math.abs(point.x))),maxY=Math.max(1,...all.map(point=>Math.abs(point.y)));
  const points=list=>list.map(point=>`${50+(point.x/maxX)*440},${245-(point.y/maxY)*190}`).join(" ");
  const chart=`<div class="fan-chart"><div class="fan-chart-title"><h3>Fan Curve</h3><span><i class="exhaust"></i>Exhaust <i class="supply"></i>Supply</span></div><svg viewBox="0 0 540 290" role="img" aria-label="Pressure versus flow fan curve"><path class="grid" d="M50 55H510M50 102H510M50 150H510M50 197H510M50 245H510M50 55V245M165 55V245M280 55V245M395 55V245M510 55V245"/><path class="axis" d="M50 45V245H520"/>${exhaust.length?`<polyline class="curve exhaust" points="${points(exhaust)}"/>${exhaust.map(p=>`<circle class="exhaust" cx="${50+(p.x/maxX)*440}" cy="${245-(p.y/maxY)*190}" r="4"/>`).join("")}`:""}${supply.length?`<polyline class="curve supply" points="${points(supply)}"/>${supply.map(p=>`<circle class="supply" cx="${50+(p.x/maxX)*440}" cy="${245-(p.y/maxY)*190}" r="4"/>`).join("")}`:""}<text x="265" y="280">Flow rate (${quantityUnits.airflowCfm[state.unitSystem]})</text><text transform="translate(15 190) rotate(-90)">Total pressure (${quantityUnits.fanPressure[state.unitSystem]})</text><text x="45" y="260">0</text><text x="475" y="260">${formatEngineering(maxX)}</text><text x="22" y="60">${formatEngineering(maxY)}</text></svg>${all.length?"":'<p>Enter curve points to display the plot.</p>'}</div>`;
  const policy=(state.records["7:policy"]?.[0]?.failure||"Turn Off Fan");
  const impulses=recordsFor("impulse");if(!impulses.length)impulses.push({type:1,flow:"",pressureEfficiency:"",velocity:"",on:"",off:""});state.form7ImpulseSelected=Math.max(0,Math.min(state.form7ImpulseSelected,impulses.length-1));const impulse=impulses[state.form7ImpulseSelected];
  const impulseInput=(key,label,quantity="")=>`<label><span>${label}${quantity?`<small>${quantityUnits[quantity]?.[state.unitSystem]||""}</small>`:""}</span><input data-impulse-field="${key}" type="number" step="any" value="${escapeHtml(impulse[key]??"")}"></label>`;
  const impulseEditor=`<article class="panel fan-editor impulse-editor" id="section-impulse"><aside class="fan-list"><strong>Impulse Fan Number</strong>${impulses.map((item,index)=>`<button class="${index===state.form7ImpulseSelected?"active":""}" data-select-impulse="${index}">${escapeHtml(item.type??index+1)}</button>`).join("")}<button class="fan-add" data-new-impulse>+ Add impulse fan</button></aside><div class="fan-detail"><div class="impulse-fields">${impulseInput("flow","Flow Rate","airflowCfm")}${impulseInput("pressureEfficiency","Pressure Efficiency")}${impulseInput("velocity","Discharge Velocity","dischargeVelocity")}${impulseInput("on","Switch On Time","time")}${impulseInput("off","Switch Off Time","time")}</div></div></article>`;
  $("#formSections").innerHTML=`<article class="panel fan-editor"><aside class="fan-list"><strong>Fan Number</strong>${fans.map((item,index)=>`<button class="${index===state.form7Selected?"active":""}" data-select-fan="${index}">${escapeHtml(item.type??index+1)}</button>`).join("")}<button class="fan-add" data-new-fan>+ Add fan</button></aside><div class="fan-detail"><div class="fan-top"><div class="fan-fields">${input("title","Fan ID")}${input("density","Air Density","density")}${input("runup","Run-up Time","time")}${input("lowFlow","Lower Flow Limit","airflowCfm")}${input("highFlow","Upper Flow Limit","airflowCfm")}</div><fieldset class="fan-policy"><legend>For all fans</legend><strong>If fans fail:</strong><label><input type="radio" name="fanFailure" value="Turn Off Fan" ${policy==="Turn Off Fan"?"checked":""}> Turn Off Fan</label><label><input type="radio" name="fanFailure" value="Stop Simulation" ${policy==="Stop Simulation"?"checked":""}> Stop Simulation</label></fieldset></div><div class="fan-curves">${table("Outflow")}${table("Inflow")}</div>${chart}</div></article>${impulseEditor}`;
  $("#formSectionIndex").innerHTML=`<button><span>7A–7B</span>Fan editor <em>${fans.length}</em></button><button data-scroll-section="impulse"><span>7C</span>Impulse fans <em>${impulses.length}</em></button>`;
  bindFormWorkspace();
  $$('[data-select-fan]').forEach(button=>button.onclick=()=>{state.form7Selected=Number(button.dataset.selectFan);renderCurrentForm();});
  $('[data-new-fan]').onclick=()=>{const next=Math.max(0,...fans.map(item=>Number(item.type)||0))+1;fans.push({type:next,title:"",density:"",runup:"",lowFlow:"",highFlow:""});state.form7Selected=fans.length-1;saveRecords();renderCurrentForm();};
  $$('[data-fan-field]').forEach(control=>control.oninput=()=>{fan[control.dataset.fanField]=control.value;saveRecords();});
  $$('[data-curve-key]').forEach(control=>{control.oninput=()=>{const row=curves.find(item=>Number(item.fan)===fanType&&item.direction===control.dataset.curveDirection&&Number(item.point)===Number(control.dataset.curvePoint));row[control.dataset.curveKey]=control.value;saveRecords();};control.onchange=()=>renderCurrentForm();});
  $$('[name="fanFailure"]').forEach(control=>control.onchange=()=>{state.records["7:policy"]=[{failure:control.value}];saveRecords();});
  $$('[data-select-impulse]').forEach(button=>button.onclick=()=>{state.form7ImpulseSelected=Number(button.dataset.selectImpulse);renderCurrentForm();});
  $('[data-new-impulse]').onclick=()=>{const next=Math.max(0,...impulses.map(item=>Number(item.type)||0))+1;impulses.push({type:next,flow:"",pressureEfficiency:"",velocity:"",on:"",off:""});state.form7ImpulseSelected=impulses.length-1;saveRecords();renderCurrentForm();};
  $$('[data-impulse-field]').forEach(control=>control.oninput=()=>{impulse[control.dataset.impulseField]=control.value;saveRecords();});
  $$('[data-scroll-section]').forEach(button=>button.onclick=()=>document.getElementById(`section-${button.dataset.scrollSection}`)?.scrollIntoView({behavior:"smooth",block:"start"}));
}

function renderForm11(schema) {
  const zones=recordsFor("zones"),members=recordsFor("members");
  if(!zones.length) zones.push({zone:1,type:"1 - Controlled",morningDry:"",morningWet:"",eveningDry:"",eveningWet:""});
  state.form11Selected=Math.max(0,Math.min(state.form11Selected,zones.length-1));
  const zone=zones[state.form11Selected];
  const legacyTypes={"Line sections":"1 - Controlled","Ventilation sections":"3 - Non-Inertial Vent Shaft"};
  zone.type=legacyTypes[zone.type]||zone.type||"1 - Controlled";
  const zoneNumber=Number(zone.zone)||state.form11Selected+1;
  const zoneType=Number.parseInt(zone.type,10)||1;
  const assigned=members.filter(item=>Number(item.zone)===zoneNumber).sort((a,b)=>(Number(a.order)||0)-(Number(b.order)||0));
  const used=new Set(members.map(item=>Number(item.section)));
  const lines=(state.records["2:line"]||[]).map(item=>({id:Number(item.sectionId),kind:"Line"}));
  const vents=(state.records["2:vents"]||[]).map(item=>({id:Number(item.sectionId),kind:"Vent"}));
  const eligible=(zoneType===1?lines:zoneType===3?vents:[...lines,...vents]).filter(item=>Number.isFinite(item.id)&&(!used.has(item.id)||assigned.some(row=>Number(row.section)===item.id)));
  const available=eligible.filter(item=>!assigned.some(row=>Number(row.section)===item.id));
  const tempUnit=quantityUnits.temperature[state.unitSystem];
  const temperature=(key,label)=>`<label><span>${label}<small>${tempUnit}</small></span><input data-zone-field="${key}" type="number" step="any" value="${escapeHtml(zone[key]??"")}"></label>`;
  const picker=(items,side)=>`<div class="zone-pick-list" data-zone-${side}>${items.length?items.map(item=>{const id=Number(item.id??item.section);const kind=item.kind||(lines.some(line=>line.id===id)?"Line":"Vent");return `<button type="button" data-zone-section="${id}"><strong>${id}</strong><span>${kind} section</span></button>`;}).join(""):`<p>${side==="available"?"No eligible unassigned sections":"No sections assigned to this zone"}</p>`}</div>`;
  const design=zoneType===1?`<section class="zone-temperatures"><h3>Design Temperatures</h3><div><fieldset><legend>Morning Rush Hour</legend>${temperature("morningDry","Dry-bulb")}${temperature("morningWet","Wet-bulb")}</fieldset><fieldset><legend>Evening Rush Hour</legend>${temperature("eveningDry","Dry-bulb")}${temperature("eveningWet","Wet-bulb")}</fieldset></div></section>`:`<section class="zone-type-note"><strong>No design temperatures for this zone type</strong><p>${zoneType===2?"Uncontrolled zones may contain line and ventilation sections.":"Non-inertial zones contain ventilation sections only."}</p></section>`;
  $("#formSections").innerHTML=`<article class="panel ec-zone-editor"><aside class="zone-list"><strong>EC Zones</strong>${zones.map((item,index)=>`<button class="${index===state.form11Selected?"active":""}" data-select-zone="${index}">${escapeHtml(item.zone??index+1)}</button>`).join("")}<button class="zone-add" data-new-zone>+ Add zone</button></aside><div class="zone-detail"><div class="zone-header"><label><span>Zone</span><input data-zone-field="zone" type="number" min="1" step="1" value="${escapeHtml(zone.zone??zoneNumber)}"></label><label><span>Zone Type</span><select data-zone-field="type">${["1 - Controlled","2 - Uncontrolled","3 - Non-Inertial Vent Shaft"].map(option=>`<option ${zone.type===option?"selected":""}>${option}</option>`).join("")}</select></label><button type="button" class="zone-delete" data-delete-zone>Delete zone</button></div><div class="zone-body">${design}<section class="zone-sections"><h3>Zone Sections <span>${assigned.length}</span></h3><div class="zone-transfer"><div><h4>Pick From…</h4>${picker(available,"available")}</div><div class="zone-transfer-actions"><button type="button" data-assign-sections aria-label="Assign selected sections">→</button><button type="button" data-remove-sections aria-label="Remove selected sections">←</button></div><div><h4>Zone Segments</h4>${picker(assigned,"assigned")}</div></div><p class="zone-help">Select one or more sections, then use the arrows to assign or remove them. A section can belong to only one EC zone.</p></section></div></div></article>`;
  $("#formSectionIndex").innerHTML=`<button><span>11A</span>Zone definition <em>${zones.length}</em></button><button><span>11B</span>Zone segments <em>${assigned.length}</em></button>`;
  zone.sectionCount=assigned.length;
  saveRecords();
  $$('[data-select-zone]').forEach(button=>button.onclick=()=>{state.form11Selected=Number(button.dataset.selectZone);renderCurrentForm();});
  $('[data-new-zone]').onclick=()=>{const next=Math.max(0,...zones.map(item=>Number(item.zone)||0))+1;zones.push({zone:next,type:"1 - Controlled",morningDry:"",morningWet:"",eveningDry:"",eveningWet:""});state.form11Selected=zones.length-1;saveRecords();renderCurrentForm();};
  $('[data-delete-zone]').onclick=()=>{if(zones.length===1){zones[0]={zone:1,type:"1 - Controlled",morningDry:"",morningWet:"",eveningDry:"",eveningWet:""};members.length=0;}else{zones.splice(state.form11Selected,1);for(let i=members.length-1;i>=0;i-=1)if(Number(members[i].zone)===zoneNumber)members.splice(i,1);state.form11Selected=Math.max(0,state.form11Selected-1);}saveRecords();renderCurrentForm();};
  $$('[data-zone-field]').forEach(control=>{control.oninput=()=>{const oldZone=zoneNumber;zone[control.dataset.zoneField]=control.value;if(control.dataset.zoneField==="zone")members.filter(item=>Number(item.zone)===oldZone).forEach(item=>item.zone=control.value);saveRecords();};control.onchange=()=>renderCurrentForm();});
  $$('.zone-pick-list button').forEach(button=>button.onclick=()=>button.classList.toggle("selected"));
  $('[data-assign-sections]').onclick=()=>{const selected=$$('[data-zone-available] button.selected').map(button=>Number(button.dataset.zoneSection));selected.forEach(section=>members.push({zone:zoneNumber,order:assigned.length+1+selected.indexOf(section),section}));saveRecords();renderCurrentForm();};
  $('[data-remove-sections]').onclick=()=>{const selected=new Set($$('[data-zone-assigned] button.selected').map(button=>Number(button.dataset.zoneSection)));for(let i=members.length-1;i>=0;i-=1)if(Number(members[i].zone)===zoneNumber&&selected.has(Number(members[i].section)))members.splice(i,1);members.filter(item=>Number(item.zone)===zoneNumber).sort((a,b)=>Number(a.order)-Number(b.order)).forEach((item,index)=>item.order=index+1);saveRecords();renderCurrentForm();};
}

function renderFormSection(section, singleton) {
  const records = recordsFor(section.id);
  if (state.currentForm === 3 && section.id === "geometry") {
    records.push({ sectionId: "", segmentId: records.length + 1, segmentType: "Tunnel", title: "" });
    state.form3Selected = records.length - 1;
    saveRecords(); renderCurrentForm(); return;
  }
  if (state.currentForm === 6 && section.id === "nodes") {
    records.push({ id: records.length + 1, aero: "0 - Straight Thru", thermo: "1 - Mixing Node", branch1: 0, branch2: 0, branch3: 0, branch4: 0, aspectRatio: 1, junctionAngle: 10 });
    state.form6Selected = records.length - 1;
    saveRecords(); renderCurrentForm(); return;
  }
  if (records.length === 0) records.push({});
  const columns = section.fields.map(field => `<th>${escapeHtml(field.label)}${field.quantity ? `<small>${quantityUnits[field.quantity]?.[state.unitSystem] || ""}</small>` : ""}</th>`).join("");
  const empty = records.length === 0 ? `<div class="empty-records"><span>＋</span><strong>No ${section.title.toLowerCase()} yet</strong><p>Add the first record to begin this part of Form ${state.currentForm}.</p><button class="button secondary" data-add-section="${section.id}">Add record</button></div>` : "";
  const rows = records.map((record, row) => `<tr>${section.fields.map(field => `<td>${renderCell(section.id, row, field, record[field.key])}</td>`).join("")}<td class="row-actions">${singleton ? "" : `<button title="Delete record" data-delete-row="${section.id}:${row}">×</button>`}</td></tr>`).join("");
  return `<article class="panel data-section" id="section-${section.id}"><div class="data-section-heading"><div><span class="record-tag">${section.record}</span><h2>${section.title}</h2></div><button class="text-button" data-add-section="${section.id}">${singleton ? "Clear" : "+ Add row"}</button></div>${empty}${records.length ? `<div class="table-scroll"><table><thead><tr>${columns}<th></th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}</article>`;
}

function renderCell(sectionId, row, field, value = "") {
  const attrs = `data-cell="${sectionId}:${row}:${field.key}" ${field.required ? "required" : ""} ${field.readonly ? "readonly" : ""}`;
  if (field.type === "select") { const options=field.values.includes(value)||value===""?field.values:[`${value} - Imported SES value`,...field.values]; return `<select ${attrs}>${options.map(option => `<option ${option === value||option.startsWith(`${value} - Imported`) ? "selected" : ""} value="${escapeHtml(option.startsWith(`${value} - Imported`)?value:option)}">${escapeHtml(option)}</option>`).join("")}</select>`; }
  return `<input ${attrs} type="${field.type === "number" ? "number" : "text"}" value="${escapeHtml(value)}" ${field.integer ? 'step="1"' : 'step="any"'} ${field.min != null ? `min="${field.min}"` : ""} ${field.max != null ? `max="${field.max}"` : ""} ${field.maxLength != null ? `maxlength="${field.maxLength}"` : ""}>`;
}

function addRecord(sectionId) {
  const schema = formCatalog[state.currentForm];
  const section = schema.sections.find(item => item.id === sectionId) || schema.sections[0];
  const records = recordsFor(section.id);
  if (state.currentForm === 11) {
    const next=Math.max(0,...records.map(item=>Number(item.zone)||0))+1;
    records.push({zone:next,type:"1 - Controlled",morningDry:"",morningWet:"",eveningDry:"",eveningWet:""});
    state.form11Selected=records.length-1; saveRecords(); renderCurrentForm(); return;
  }
  if (schema.singleton) records[0] = {};
  else records.push({});
  saveRecords(); renderCurrentForm();
}

function bindFormWorkspace() {
  $$('[data-add-section]').forEach(button => button.onclick = () => addRecord(button.dataset.addSection));
  $$('[data-delete-row]').forEach(button => button.onclick = () => {
    const [sectionId, row] = button.dataset.deleteRow.split(":");
    recordsFor(sectionId).splice(Number(row), 1); saveRecords(); renderCurrentForm();
  });
  $$('[data-cell]').forEach(input => input.oninput = () => {
    const [sectionId, row, key] = input.dataset.cell.split(":");
    recordsFor(sectionId)[Number(row)][key] = input.value;
    input.classList.toggle("invalid", input.required && !input.value.trim());
    saveRecords();
  });
}

function saveRecords() { safeSet("ses-form-records", JSON.stringify(state.records)); }

function validateCurrentForm() {
  let issues = 0;
  $$('[data-cell][required]').forEach(input => { const invalid = !input.value.trim(); input.classList.toggle("invalid", invalid); if (invalid) issues += 1; });
  toast(issues ? `${issues} required field${issues === 1 ? "" : "s"} need attention` : `Form ${state.currentForm} passes current checks`, !issues);
}

function applyImportedModel(model) {
  const form = $("#generalForm");
  form.systemId.value = model.general.systemId;
  form.designHour.value = sesHourToTime(model.general.designHour);
  form.designMonth.value = String(model.general.designMonth);
  form.designYear.value = String(model.general.designYear);
  form.trainPerformance.checked = model.general.options.trainPerformance;
  form.humidity.checked = model.general.options.humidity;
  form.environmentalControl.checked = model.general.options.environmentalControl;
  form.heatSink.checked = model.general.options.heatSink;
  const setGeneral = (name, value) => { const control = form.elements[name]; if (control && value != null) control.value = String(value); };
  setGeneral("trainPerformanceOption", model.general.optionValues?.trainPerformance);
  setGeneral("temperatureHumidityOption", model.general.optionValues?.temperatureHumidity);
  setGeneral("humidityDisplayOption", model.general.optionValues?.humidityDisplay);
  setGeneral("ecLoadOption", model.general.optionValues?.environmentalControlLoad);
  setGeneral("heatSinkPrintOption", model.general.optionValues?.heatSinkOutput);
  setGeneral("supplementaryOutput", model.general.optionValues?.supplementaryOutput);
  setGeneral("allowableSimulationErrors", model.general.optionValues?.allowableSimulationErrors);
  setGeneral("allowableInputErrors", model.general.optionValues?.allowableInputErrors);
  setGeneral("writeInitialization", model.general.optionValues?.restartWrite);
  setGeneral("readInitialization", model.general.optionValues?.restartRead);
  state.canonical.dryBulb = convert(model.general.dryBulbF, "temperature", "IP", "SI");
  state.canonical.wetBulb = convert(model.general.wetBulbF, "temperature", "IP", "SI");
  state.canonical.pressure = convert(model.general.pressureInHg, "pressure", "IP", "SI");
  state.canonical.morningDryBulb = convert(model.general.morningDryBulbF, "temperature", "IP", "SI");
  state.canonical.morningWetBulb = convert(model.general.morningWetBulbF, "temperature", "IP", "SI");
  state.canonical.eveningDryBulb = convert(model.general.eveningDryBulbF, "temperature", "IP", "SI");
  state.canonical.eveningWetBulb = convert(model.general.eveningWetBulbF, "temperature", "IP", "SI");
  state.canonical.annualTemperatureAmplitude = convert(model.general.annualTemperatureAmplitudeF, "temperatureDelta", "IP", "SI");
  state.canonical.tesPropulsionMoving = model.general.tes.propulsionMovingPercent;
  state.canonical.tesPropulsionStopped = model.general.tes.propulsionStoppedPercent;
  state.canonical.tesAuxMoving = model.general.tes.auxiliariesMovingPercent;
  state.canonical.tesAuxStopped = model.general.tes.auxiliariesStoppedPercent;
  state.canonical.tesMaximumSpeed = convert(model.general.tes.maximumSpeedMph, "speed", "IP", "SI");
  state.records["2:line"] = model.lineSections.map(section => ({ sectionId: section.sectionId, fromNode: section.fromNode, toNode: section.toNode, segmentCount: section.segmentCount, initialAirFlow: convert(section.initialAirFlowCfm, "airflowCfm", "IP", state.unitSystem) }));
  state.records["2:vents"] = model.ventSections.map(section => ({ sectionId: section.sectionId, fromNode: section.fromNode, toNode: section.toNode, initialAirFlow: convert(section.initialAirFlowCfm, "airflowCfm", "IP", state.unitSystem) }));
  const display = (value, quantity) => convert(value, quantity, "IP", state.unitSystem);
  state.records["3:geometry"] = (model.lineSegments || []).map(segment => {
    const record = { sectionId: segment.sectionId, segmentId: segment.segmentId, segmentType: String(segment.segmentType), title: segment.title, length: display(segment.lengthFt,"length"), area: display(segment.areaSqFt,"area"), stackHeight: display(segment.stackHeightFt,"length"), fireSegment: segment.fireSegment, wettedSurface: segment.wettedSurface, forwardLoss: segment.forwardLoss, reverseForwardLoss: segment.reverseForwardLoss, backForwardLoss: segment.backForwardLoss, reverseLoss: segment.reverseLoss, subsegments: segment.subsegments, steadySourceCount: segment.steadySourceCount };
    segment.perimetersFt.forEach((value,index)=>record[`perimeter${index+1}`]=display(value,"length"));
    segment.roughnessFt.forEach((value,index)=>record[`roughness${index+1}`]=display(value,"roughness"));
    return record;
  });
  state.records["3:steady"] = (model.steadyHeatSources || []).map(item=>({segmentId:item.segmentId,from:item.from,to:item.to,sourceType:item.sourceType,sensible:display(item.sensibleBtuHr,"heatRate"),latent:display(item.latentBtuHr,"heatRate"),sourceId:item.sourceId}));
  state.records["3:initial"] = (model.initialConditions || []).map(item=>({segmentId:item.segmentId,from:item.from,to:item.to,wall:display(item.wallF,"temperature"),dry:display(item.dryF,"temperature"),wet:display(item.wetF,"temperature")}));
  state.records["3:sink"] = (model.heatSinks || []).map(item=>({segmentId:item.segmentId,thickness:display(item.thicknessFt,"length"),additionalThickness:display(item.additionalThicknessFt,"length"),wallConductivity:display(item.wallConductivityIp,"conductivity"),wallDiffusivity:display(item.wallDiffusivityIp,"diffusivity"),soilConductivity:display(item.soilConductivityIp,"conductivity"),soilDiffusivity:display(item.soilDiffusivityIp,"diffusivity"),deepSinkTemperature:display(item.deepSinkF,"temperature")}));
  state.records["4:sources"] = (model.fires || []).map(item=>({id:item.id,segment:item.segment,subsegment:item.subsegment,sensible:display(item.sensibleBtuHr,"heatRate"),latent:display(item.latentBtuHr,"heatRate"),on:item.on,off:item.off,flame:display(item.flameF,"temperature"),area:display(item.areaSqFt,"area")}));
  state.records["5:shafts"] = (model.shafts||[]).map(item=>({id:item.id,type:String(item.type),title:item.title,segments:item.geometry[0],subsegments:item.geometry[1],grateArea:display(item.geometry[2],"area"),maxVelocity:display(item.geometry[3],"velocity"),wall:display(item.geometry[4],"temperature"),dry:display(item.geometry[5],"temperature"),wet:display(item.geometry[6],"temperature"),stack:display(item.geometry[7],"length"),fanType:item.fan[0]??"",fanOn:item.fan[1]??"",fanOff:item.fan[2]??"",direction:Number(item.fan[3])<0?"Reverse":"Forward"}));
  state.records["5:segments"] = (model.shafts||[]).flatMap(item=>item.segments.map((v,index)=>({shaft:item.id,segment:index+1,length:display(v[0],"length"),area:display(v[1],"area"),perimeter:display(v[2],"length"),forwardPositiveLoss:v[3],forwardReverseLoss:v[4],backPositiveLoss:v[5],backReverseLoss:v[6]})));
  const aeroNames=["0 - Straight Thru","1 - Tunnel to Tunnel Crossover","2 - Dividing Wall Termination",'3 - "T" Junction',"4 - Angled Junction",'5 - "Y" Junction',"6 - Saccardo Nozzle","7 - Zero Total Pressure Change","8 - Platform Screen Doors"];
  const thermoNames=["","1 - Mixing Node","2 - Partially mixed node","3 - Temp/Humidity Boundary"];
  state.records["6:nodes"]=(model.nodes||[]).map(item=>{const j=item.junction,t=item.thermodynamic,record={id:item.id,aero:aeroNames[item.aero]||String(item.aero),thermo:thermoNames[item.thermo]||String(item.thermo)};const junctionKeys=item.aero===1?["branch1","branch2","branch3","branch4","aspectRatio"]:item.aero===2?["branch1","branch2","branch3"]:item.aero===3?["branch1","branch2","branch3","aspectRatio"]:[4,5].includes(item.aero)?["branch1","branch2","branch3","aspectRatio","junctionAngle"]:[];junctionKeys.forEach((key,index)=>{if(j[index]!=null)record[key]=j[index];});if(item.thermo===2)["thermalA1","thermalA2","thermalA3","thermalB1","thermalC1","thermalC2","thermalC3"].forEach((key,index)=>record[key]=t[index]??0);if(item.thermo===3){record.dry=display(t[0]||0,"temperature");record.wet=display(t[1]||0,"temperature");}return record;});
  state.records["7:fans"]=(model.fans||[]).map(item=>({type:item.type,title:item.title,density:display(item.density,"density"),runup:item.runup,lowFlow:display(item.lowFlow,"airflowCfm"),highFlow:display(item.highFlow,"airflowCfm")}));
  state.records["7:curve"]=(model.fans||[]).flatMap(item=>Array.from({length:8},(_,index)=>({fan:item.type,direction:index<4?"Outflow":"Inflow",point:index%4+1,pressure:display(item.curve[index*2],"fanPressure"),flow:display(item.curve[index*2+1],"airflowCfm")})));
  state.records["7:impulse"]=(model.impulseFans||[]).map(item=>({type:item.type,flow:display(item.values[0],"airflowCfm"),pressureEfficiency:item.values[1],velocity:display(item.values[2],"dischargeVelocity"),on:item.values[3],off:item.values[4]}));
  state.records["8:routes"]=(model.routes||[]).map(item=>({route:item.route,title:item.title,origin:display(item.schedule[0],"length"),groups:item.schedule[1],trackSections:item.schedule[2],delay:item.schedule[3],trainType:item.schedule[4],coastSpeed:display(item.schedule[5]||0,"speed"),coastOption:Number(item.schedule[6])?"Coasting enabled":"No coasting"}));
  state.records["8:groups"]=(model.routes||[]).flatMap(item=>item.groups.map(group=>({route:item.route,...group})));
  state.records["8:track"]=(model.routes||[]).flatMap(item=>item.track.map(track=>({route:item.route,section:track.section,end:display(track.values[0],"length"),radius:display(track.values[1],"length"),grade:track.values[2],elevation:display(track.values[3],"length"),speed:display(track.values[4],"speed"),energySector:track.values[5],coastParameter:track.values[6]})));
  state.records["8:stops"]=(model.routes||[]).flatMap(item=>item.stops.map((v,index)=>({route:item.route,originPassengers:index===0?item.originPassengers:"",location:display(v[0],"length"),dwell:v[1],passengers:v[2]})));
  state.records["8:profile"]=(model.routes||[]).flatMap(item=>item.profile.map(v=>({route:item.route,time:v[0],speed:display(v[1],"speed"),accelHeat:v[2]||0,decelHeat:v[3]||0,latentHeat:v[4]||0})));
  state.records["8:sequence"]=(model.routes||[]).flatMap(item=>item.sequence.map((section,index)=>({route:item.route,order:index+1,section,portalDistance:index===0?display(item.entryDistance,"length"):""})));
  state.records["9:physical"]=(model.trainTypes||[]).map(item=>({type:item.type,title:item.title,cars:item.header[0],powered:item.header[1],length:display(item.header[2],"length"),area:display(item.header[3],"area"),perimeter:display(item.aero[0],"length"),skinFriction:item.aero[1],dragArea:display(item.aero[2],"area"),frontDrag:item.aero[3],rearDrag:item.aero[4]||""}));
  state.records["9:heat"]=(model.trainTypes||[]).map(item=>({type:item.type,carSensible:display(item.heat[0],"heatRate"),carLatent:display(item.heat[1],"heatRate"),patronSensible:display(item.heat[2],"heatRate"),patronLatent:display(item.heat[3],"heatRate"),powerPerCar:item.heat[4],powerPerPatron:item.heat[5]}));
  const gridKeys=["accelWeight","decelWeight","accelDiameter","decelDiameter","accelConvectionArea","decelConvectionArea","accelRadiationArea","decelRadiationArea","accelEmissivity","decelEmissivity","accelSpecificHeat","decelSpecificHeat","accelInitialTemperature","decelInitialTemperature"];
  state.records["9:grids"]=(model.trainTypes||[]).map(item=>{const r={type:item.type};gridKeys.forEach((key,index)=>r[key]=item.grid[index]??"");return r;});
  state.records["9:mechanical"]=(model.trainTypes||[]).map(item=>({type:item.type,emptyCarWeight:display(item.vehicle[0],"massTon"),motorsPerCar:item.vehicle[1],rollingC1:item.vehicle[2],rollingC2:item.vehicle[3],rollingC3:item.vehicle[4],equivalentMass:item.vehicle[5]}));
  state.records["9:motor"]=(model.trainTypes||[]).filter(item=>item.motor).map(item=>({type:item.type,motorId:item.motor.title,manufacturerWheel:item.motor.header[0],actualWheel:item.motor.header[1],gearRatio:item.motor.values[0],actualGearRatio:item.motor.values[1],manufacturerVoltage:item.motor.values[2],actualVoltage:item.motor.values[3],terminalVoltage:item.motor.values[4]}));
  state.records["9:tractive"]=(model.trainTypes||[]).filter(item=>item.motor).map(item=>{const r={type:item.type,controllerOption:String(item.motor.controller)};for(let i=0;i<4;i+=1){r[`tractiveSpeed${i+1}`]=display(item.motor.speeds[i],"speed");r[`tractiveEffort${i+1}`]=display(item.motor.efforts[i],"force");r[`motorCurrent${i+1}`]=item.motor.currents[i];}return r;});
  state.records["9:controller"]=(model.trainTypes||[]).filter(item=>item.control).map(item=>{const r={type:item.type};item.control.lineCurrent.forEach((v,i)=>r[`lineCurrent${i+1}`]=v);r.chopperEfficiency=item.control.values[0];r.speedU=display(item.control.values[1],"speed");r.highSpeedChopperEfficiency=item.control.values[2];r.regenEffectiveness=item.control.values[3];r.flywheelOption=Number(item.control.values[4])===2?"Installed":"None";return r;});
  state.records["9:resistance"]=(model.trainTypes||[]).map(item=>({type:item.type,resistanceSpeed1:display(item.resistance[0]||0,"speed"),resistanceSpeed2:display(item.resistance[1]||0,"speed"),resistance1:item.resistance[2],resistance2:item.resistance[3],resistance3:item.resistance[4],maximumAcceleration:display(item.acceleration[0]||0,"acceleration"),decelRate1:display(item.acceleration[1]||0,"acceleration"),decelSpeed1:display(item.acceleration[2]||0,"speed"),decelRate2:display(item.acceleration[3]||0,"acceleration"),decelSpeed2:display(item.acceleration[4]||0,"speed")}));
  state.records["9:flywheel"]=(model.trainTypes||[]).filter(item=>item.flywheel).map(item=>({type:item.type,polarMoment:item.flywheel.values[0],flywheelsPerCar:item.flywheel.values[1],minimumRpm:item.flywheel.values[2],maximumRpm:item.flywheel.values[3],initialRpm:item.flywheel.values[4],trainToFlywheelEfficiency:item.flywheel.loss[0],flywheelToTrainEfficiency:item.flywheel.loss[1],coefficientA:item.flywheel.loss[2],coefficientB:item.flywheel.loss[3],coefficientC:item.flywheel.loss[4],coefficientD:item.flywheel.loss[5],coefficientE:item.flywheel.loss[6]}));
  state.records["10:trains"]=(model.initialTrains||[]).map(item=>({train:item.train,location:display(item.values[0],"length"),speed:display(item.values[1],"speed"),route:item.values[2],type:item.values[3],accelTemp:display(item.values[4],"temperature"),decelTemp:display(item.values[5],"temperature"),remainingDwell:item.values[6],coastIndicator:Number(item.values[7])?"Coasting":"Not coasting"}));
  const zoneTypes={1:"1 - Controlled",2:"2 - Uncontrolled",3:"3 - Non-Inertial Vent Shaft"};
  state.records["11:zones"]=(model.zones||[]).map(item=>({zone:item.zone,type:zoneTypes[Number(item.values[0])]||String(item.values[0]),sectionCount:item.values[1],morningDry:display(item.values[2],"temperature"),morningWet:display(item.values[3],"temperature"),eveningDry:display(item.values[4],"temperature"),eveningWet:display(item.values[5],"temperature")}));
  state.records["11:members"]=(model.zones||[]).flatMap(item=>item.sections.map((section,index)=>({zone:item.zone,order:index+1,section})));
  state.records["12:settings"]=[{temperatureIncrement:display(model.printHeader?.[0]||0,"temperatureDelta")}];
  const summaryNames=["None","Aerodynamic","Thermodynamic","Both"];
  state.records["12:groups"]=(model.printGroups||[]).map(item=>({group:item.group,intervalCount:item.values[0],interval:item.values[1],abbreviated:item.values[2],summary:summaryNames[item.values[3]]||String(item.values[3]),aeroRate:item.values[4],thermoRate:item.values[5]}));
  state.records["13:control"]=[model.program||{}];
  state.records["14:restart"]=model.restart?[{reference:model.restart}]:[];
  const allSections = [...model.lineSections.map(item => ({ ...item, shaft: false })), ...model.ventSections.map(item => ({ ...item, shaft: true }))];
  const nodeIds = [...new Set(allSections.flatMap(section => [section.fromNode, section.toNode]))].sort((a, b) => a - b);
  state.nodes = nodeIds.map((id, index) => ({ id, name: `Node ${id}`, type: "Internal junction", x: 10 + (index % 6) * 16, y: 20 + Math.floor(index / 6) * 24 }));
  state.edges = allSections.map(section => ({ from: section.fromNode, to: section.toNode, shaft: section.shaft, sectionId: section.sectionId }));
  saveRecords(); renderUnits(); renderSketch(); validateGeneral(false);
  $$('.project-switcher strong, .breadcrumbs strong').forEach(element => { element.textContent = model.sourceName.replace(/\.[^.]+$/, ""); });
  showView("form1");
}

async function importInputFile(file) {
  try {
    const text = await file.text();
    const model = parseSESInput(text, file.name);
    applyImportedModel(model);
    toast(`Imported ${file.name}: ${model.counts.sectionsTotal} sections and ${model.counts.nodes} nodes`, true);
  } catch (error) {
    toast(`Import failed: ${error.message}`);
  } finally {
    $("#fileInput").value = "";
  }
}

function setUnitSystem(nextSystem) {
  if (nextSystem === state.unitSystem) return;
  persistVisibleValues();
  convertFormRecords(state.unitSystem, nextSystem);
  state.unitSystem = nextSystem;
  safeSet("ses-unit-system", nextSystem);
  renderUnits();
  if (state.activeView === "generic") renderCurrentForm();
  validateGeneral(false);
  toast(`Display units changed to ${nextSystem === "SI" ? "SI" : "Imperial"}`);
}

function convertFormRecords(fromSystem, toSystem) {
  for (const [formNumber, schema] of Object.entries(formCatalog)) {
    for (const section of schema.sections) {
      const records = state.records[`${formNumber}:${section.id}`] || [];
      for (const record of records) for (const field of section.fields) {
        if (!field.quantity || record[field.key] == null || record[field.key] === "") continue;
        const converted = convert(record[field.key], field.quantity, fromSystem, toSystem);
        if (Number.isFinite(converted)) record[field.key] = String(converted);
      }
    }
  }
  saveRecords();
}

function persistVisibleValues() {
  Object.entries(fieldQuantities).forEach(([name, quantity]) => {
    const input = $(`[name="${name}"]`);
    if (!input || input.value.trim() === "") return;
    const value = Number(input.value);
    if (Number.isFinite(value)) state.canonical[name] = units[quantity][state.unitSystem].toCanonical(value);
  });
}

function renderUnits() {
  $$(".unit-toggle button").forEach(button => button.classList.toggle("active", button.dataset.unit === state.unitSystem));
  $$('[data-unit-label]').forEach(label => label.textContent = units[label.dataset.unitLabel][state.unitSystem].label);
  Object.entries(fieldQuantities).forEach(([name, quantity]) => {
    const input = $(`[name="${name}"]`);
    const value = state.canonical[name];
    input.value = value == null ? "" : formatEngineering(units[quantity][state.unitSystem].fromCanonical(value));
  });
}

function validateGeneral(showToast = true) {
  persistVisibleValues();
  const form = $("#generalForm");
  const issues = [];
  if (!form.systemId.value.trim()) issues.push({ field: "systemId", title: "System identification is required", detail: "Form 1 · Project identity" });
  const bounds = {
    dryBulb: { min: -60, max: 80, title: "Dry-bulb temperature is required" },
    wetBulb: { min: -80, max: 80, title: "Wet-bulb temperature is required" },
    pressure: { min: 67.7, max: 108.4, title: "Barometric pressure is required" },
  };
  Object.entries(bounds).forEach(([name, rule]) => {
    const input = form.elements[name];
    const canonical = state.canonical[name];
    const error = input.closest("label").querySelector(".error");
    let message = "";
    if (canonical == null) message = "Required";
    else if (canonical < rule.min || canonical > rule.max) message = "Outside supported design range";
    if (name === "wetBulb" && canonical != null && state.canonical.dryBulb != null && canonical > state.canonical.dryBulb) message = "Must not exceed dry-bulb temperature";
    error.textContent = message;
    input.classList.toggle("invalid", Boolean(message));
    if (message) issues.push({ field: name, title: rule.title, detail: `Form 1 · ${message}` });
  });
  const requiredRemaining = issues.length;
  $("#formSummary").textContent = requiredRemaining ? `${requiredRemaining} field${requiredRemaining === 1 ? "" : "s"} need attention` : "Form 1 is ready";
  renderIssues(issues.slice(0, 3));
  if (showToast) toast(requiredRemaining ? `Found ${requiredRemaining} issue${requiredRemaining === 1 ? "" : "s"}` : "Form 1 passes current checks", !requiredRemaining);
  return issues;
}

function renderIssues(issues = null) {
  const fallback = [
    { title: "System identification is required", detail: "Form 1 · Project identity" },
    { title: "Ambient design conditions are incomplete", detail: "Form 1 · Design day" },
    { title: "Section geometry has not been defined", detail: "Line sections · 3 sections" },
  ];
  const rows = issues && issues.length ? issues : fallback;
  $("#issueCount").textContent = `${rows.length} issue${rows.length === 1 ? "" : "s"}`;
  $("#issueRows").innerHTML = rows.map((issue, index) => `<button class="issue-row" data-issue-index="${index}"><span class="issue-icon">!</span><span><strong>${escapeHtml(issue.title)}</strong><small>${escapeHtml(issue.detail)}</small></span><i>→</i></button>`).join("");
  $$(".issue-row").forEach(button => button.addEventListener("click", () => showView("form1")));
}

function renderSketch() {
  const canvas = $("#sketchCanvas");
  const edges = state.edges.map(edge => {
    const a = state.nodes.find(n => n.id === edge.from);
    const b = state.nodes.find(n => n.id === edge.to);
    return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" class="${edge.shaft ? "shaft" : "section"}"/>`;
  }).join("");
  const nodes = state.nodes.map(node => `<g class="sketch-node ${state.selectedNode === node.id ? "selected" : ""}" data-id="${node.id}" transform="translate(${node.x} ${node.y})"><circle r="2.4"/><text y="5.4">${escapeHtml(node.name)}</text></g>`).join("");
  canvas.innerHTML = `<svg viewBox="0 0 100 80" preserveAspectRatio="xMidYMid meet"><g class="grid-lines"></g>${edges}${nodes}</svg>`;
  $$(".sketch-node").forEach(node => node.addEventListener("click", event => {
    event.stopPropagation(); selectNode(Number(node.dataset.id));
  }));
  canvas.onclick = event => {
    if (event.target.closest(".sketch-node")) return;
    if (state.activeTool === "node") {
      const rect = canvas.getBoundingClientRect();
      const x = Math.round(((event.clientX - rect.left) / rect.width) * 100);
      const y = Math.round(((event.clientY - rect.top) / rect.height) * 80);
      addNode(x, y);
    } else selectNode(null);
  };
}

function addNode(x = 60, y = 50) {
  const id = Math.max(0, ...state.nodes.map(n => n.id)) + 1;
  state.nodes.push({ id, name: `Node ${String(id).padStart(2, "0")}`, type: "Internal junction", x, y });
  selectNode(id);
  toast(`Node ${id} added`);
}

function selectNode(id) {
  state.selectedNode = id;
  const node = state.nodes.find(n => n.id === id);
  $("#propertiesEmpty").hidden = Boolean(node);
  $("#propertiesForm").hidden = !node;
  if (node) {
    $("#objectName").value = node.name;
    $("#objectType").value = node.type;
    $("#objectId").value = node.id;
  }
  renderSketch();
}

function deleteSelectedNode() {
  if (!state.selectedNode) return;
  const id = state.selectedNode;
  state.nodes = state.nodes.filter(n => n.id !== id);
  state.edges = state.edges.filter(e => e.from !== id && e.to !== id);
  selectNode(null);
  toast(`Node ${id} removed`);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[char]);
}

let toastTimer;
function toast(message, success = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("success", success);
  element.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 2600);
}

$$('.nav-item[data-view]').forEach(button => button.addEventListener("click", () => showView(button.dataset.view)));
$$('.nav-item[data-form]').forEach(button => button.addEventListener("click", () => openForm(button.dataset.form)));
$$('[data-open-view]').forEach(button => button.addEventListener("click", () => showView(button.dataset.openView)));
$$('.unit-toggle button').forEach(button => button.addEventListener("click", () => setUnitSystem(button.dataset.unit)));
$("#generalForm").addEventListener("input", () => validateGeneral(false));
$("#generalForm").addEventListener("submit", event => { event.preventDefault(); validateGeneral(true); });
$("#validateButton").addEventListener("click", () => { const issues = validateGeneral(false); showView("overview"); toast(issues.length ? `Model has ${issues.length + 1} known issues` : "Current model checks passed", !issues.length); });
$("#importButton").addEventListener("click", () => $("#fileInput").click());
$("#fileInput").addEventListener("change", event => { if (event.target.files[0]) importInputFile(event.target.files[0]); });
$("#reviewIssues").addEventListener("click", () => showView("form1"));
$$('.palette button[data-tool]').forEach(button => button.addEventListener("click", () => { state.activeTool = button.dataset.tool; $$('.palette button').forEach(b => b.classList.toggle("active", b === button)); }));
$("#addNode").addEventListener("click", () => addNode());
$("#fitSketch").addEventListener("click", () => { renderSketch(); toast("Sketch fitted to view"); });
$("#objectName").addEventListener("input", event => { const node = state.nodes.find(n => n.id === state.selectedNode); if (node) { node.name = event.target.value; renderSketch(); } });
$("#objectType").addEventListener("change", event => { const node = state.nodes.find(n => n.id === state.selectedNode); if (node) node.type = event.target.value; });
$("#deleteObject").addEventListener("click", deleteSelectedNode);
$("#addRecord").addEventListener("click", () => addRecord(formCatalog[state.currentForm].sections[0].id));
$("#checkCurrentForm").addEventListener("click", validateCurrentForm);

renderUnits();
renderIssues();
renderSketch();
