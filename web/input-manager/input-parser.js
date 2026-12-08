{
const NUMBER_RE = /[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][-+]?\d+)?/g;

function numbers(line) {
  return [...String(line).slice(0, 80).matchAll(NUMBER_RE)].map(match => Number(match[0].replace(/[Dd]/, "E")));
}

function fixedNumbers(line, count, width = 10) {
  const padded = String(line).slice(0, count * width).padEnd(count * width, " ");
  const values = [];
  for (let index = 0; index < count; index += 1) {
    const field = padded.slice(index * width, (index + 1) * width).trim();
    if (!field) { values.push(0); continue; }
    const value = Number(field.replace(/[Dd]/, "E"));
    if (!Number.isFinite(value)) return numbers(line);
    values.push(value);
  }
  return values;
}

function sesHourToTime(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "";
  const hours = Math.trunc(numeric);
  const minutes = Math.round((numeric - hours) * 100);
  if (hours < 0 || hours > 23 || minutes < 0 || minutes > 59) return "";
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
}

function parseSESInput(text, sourceName = "model.inp") {
  const lines = String(text).replace(/^\uFEFF/, "").split(/\r?\n/);
  const firstNumeric = lines.findIndex(line => /^[\s0-9+\-.EeDd]+$/.test(line.slice(0, 80)) && numbers(line).length >= 3);
  if (firstNumeric < 0 || firstNumeric + 5 >= lines.length) throw new Error("The file does not contain complete SES Form 1 records.");
  const records = Array.from({ length: 6 }, (_, offset) => fixedNumbers(lines[firstNumeric + offset], 8));
  if (records.some(record => record.length < 3)) throw new Error("One or more SES Form 1 records are incomplete.");
  const [form1b, form1c, form1d, form1e, form1f, form1g] = records;
  const integer = value => Math.round(value || 0);
  const counts = {
    lineSegments: integer(form1d[0]), sectionsTotal: integer(form1d[1]), ventilationShafts: integer(form1d[2]),
    nodes: integer(form1d[3]), branchedJunctions: integer(form1d[4]), unsteadyHeatSources: integer(form1d[6]),
    fanTypes: integer(form1d[7]), trainRoutes: integer(form1e[0]), trainTypes: integer(form1e[1]),
    environmentalControlZones: integer(form1e[2]), initialTrains: integer(form1e[4]), impulseFanTypes: integer(form1e[5]),
  };
  counts.lineSections = counts.sectionsTotal - counts.ventilationShafts;
  let cursor = firstNumeric + 6;
  const lineSections = [];
  for (let index = 0; index < counts.lineSections; index += 1, cursor += 1) {
    const values = numbers(lines[cursor] || "");
    if (values.length < 4) throw new Error(`Incomplete Form 2A record at line ${cursor + 1}.`);
    lineSections.push({ sectionId: integer(values[0]), fromNode: integer(values[1]), toNode: integer(values[2]), segmentCount: integer(values[3]), initialAirFlowCfm: Number(values[4]) || 0, sourceLine: cursor + 1 });
  }
  const ventSections = [];
  for (let index = 0; index < counts.ventilationShafts; index += 1, cursor += 1) {
    const values = numbers(lines[cursor] || "");
    if (values.length < 3) throw new Error(`Incomplete Form 2B record at line ${cursor + 1}.`);
    ventSections.push({ sectionId: integer(values[0]), fromNode: integer(values[1]), toNode: integer(values[2]), initialAirFlowCfm: Number(values[3]) || 0, sourceLine: cursor + 1 });
  }
  const requireRecord = (minimum, form) => {
    const values = numbers(lines[cursor] || "");
    if (values.length < minimum) throw new Error(`Incomplete Form ${form} record at line ${cursor + 1}.`);
    cursor += 1;
    return values;
  };
  const lineSegments = [], steadyHeatSources = [], initialConditions = [], heatSinks = [];
  const heatSinkEnabled = integer(form1c[3]) > 0;
  let sectionIndex = 0, segmentsInSection = 0;
  for (let index = 0; index < counts.lineSegments; index += 1) {
    while (sectionIndex < lineSections.length && segmentsInSection >= lineSections[sectionIndex].segmentCount) { sectionIndex += 1; segmentsInSection = 0; }
    const sourceLine = cursor + 1;
    const headerText = lines[cursor] || "";
    const header = requireRecord(2, "3A");
    const geometry = requireRecord(2, "3A");
    const perimeters = requireRecord(1, "3B");
    const roughness = requireRecord(1, "3B");
    const operating = requireRecord(7, "3C");
    const segmentId = integer(header[0]);
    const segment = {
      sectionId: lineSections[sectionIndex]?.sectionId || 0, segmentId, segmentType: integer(header[1]),
      title: headerText.slice(20, 80).trim(), lengthFt: geometry[0], areaSqFt: geometry[1],
      stackHeightFt: geometry[2] || 0, fireSegment: integer(geometry[3]) !== 0, perimetersFt: perimeters,
      roughnessFt: roughness, forwardLoss: operating[0], reverseForwardLoss: operating[1],
      backForwardLoss: operating[2], reverseLoss: operating[3], wettedSurface: operating[4],
      subsegments: integer(operating[5]), steadySourceCount: integer(operating[6]), sourceLine,
    };
    lineSegments.push(segment); segmentsInSection += 1;
    for (let sourceIndex = 0; sourceIndex < segment.steadySourceCount; sourceIndex += 1) {
      const values = requireRecord(3, "3D");
      steadyHeatSources.push({ segmentId, from: integer(values[0]), to: integer(values[1]), sourceType: integer(values[2]), sensibleBtuHr: values[3] || 0, latentBtuHr: values[4] || 0, sourceId: integer(values[5]) });
    }
    let lastSubsegment = 0;
    while (lastSubsegment < segment.subsegments) {
      const values = requireRecord(5, "3E"); lastSubsegment = integer(values[1]);
      initialConditions.push({ segmentId, from: integer(values[0]), to: lastSubsegment, wallF: values[2], dryF: values[3], wetF: values[4] });
    }
    if (heatSinkEnabled) {
      const values = requireRecord(7, "3F");
      heatSinks.push({ segmentId, thicknessFt: values[0], additionalThicknessFt: values[1], wallConductivityIp: values[2], wallDiffusivityIp: values[3], soilConductivityIp: values[4], soilDiffusivityIp: values[5], deepSinkF: values[6] });
    }
  }
  const fires = [];
  for (let index = 0; index < counts.unsteadyHeatSources; index += 1) {
    const headerLine = lines[cursor] || "";
    const header = numbers(headerLine.slice(36, 80)); cursor += 1;
    if (header.length < 2) throw new Error(`Incomplete Form 4A record at line ${cursor}.`);
    const values = fixedNumbers(lines[cursor] || "", 6); cursor += 1;
    fires.push({ id: headerLine.slice(0, 36).trim(), segment: integer(header[0]), subsegment: integer(header[1]), sensibleBtuHr: values[0], latentBtuHr: values[1], on: values[2], off: values[3], flameF: values[4], areaSqFt: values[5] });
  }
  const fixedRecord = (count, form) => {
    if (cursor >= lines.length) throw new Error(`Incomplete Form ${form} record at line ${cursor + 1}.`);
    const values = fixedNumbers(lines[cursor] || "", count); cursor += 1;
    if (values.length < count) throw new Error(`Incomplete Form ${form} record at line ${cursor}.`);
    return values;
  };
  const shafts = [];
  for (let index=0; index<counts.ventilationShafts; index+=1) {
    const headerText=lines[cursor]||"", header=requireRecord(2,"5A"), geometry=requireRecord(8,"5B");
    const fan=counts.fanTypes>0?requireRecord(1,"5C"):[];
    const segments=[]; for(let n=0;n<integer(geometry[0]);n+=1) segments.push(requireRecord(7,"5D"));
    shafts.push({id:integer(header[0]),type:integer(header[1]),title:headerText.slice(20,80).trim(),geometry,fan,segments});
  }
  const nodes=[];
  for(let index=0;index<counts.nodes;index+=1){
    const header=requireRecord(3,"6A"), aero=integer(header[1]), thermo=integer(header[2]);
    const junction=aero>=1&&aero<=5?requireRecord(1,"6A junction"):[];
    const thermodynamic=thermo===2?requireRecord(7,"6A thermodynamic type 2"):thermo===3?requireRecord(1,"6B"):[];
    nodes.push({id:integer(header[0]),aero,thermo,junction,thermodynamic});
  }
  const fans=[];
  for(let index=0;index<counts.fanTypes;index+=1){
    const headerText=lines[cursor]||"", header=numbers(headerText.slice(36,80)); cursor+=1;
    if(header.length<4) throw new Error(`Incomplete Form 7A record at line ${cursor}.`);
    const curve=[...fixedRecord(8,"7B"),...fixedRecord(8,"7B")];
    fans.push({type:index+1,title:headerText.slice(0,36).trim(),density:header[0],runup:header[1],lowFlow:header[2],highFlow:header[3],curve});
  }
  const impulseFans=[];
  for(let index=0;index<counts.impulseFanTypes;index+=1) impulseFans.push({type:index+1,values:requireRecord(5,"7C")});
  const routes=[], trainPerformanceOption=integer(form1c[0]);
  for(let index=0;index<counts.trainRoutes;index+=1){
    const title=(lines[cursor]||"").slice(0,68).trim(); cursor+=1;
    const schedule=requireRecord(5,"8A"), groupCount=integer(schedule[1]), trackCount=[1,2].includes(trainPerformanceOption)?integer(schedule[2]):0;
    const groups=[{group:1,count:1,type:integer(schedule[4]),headway:schedule[3]}];
    for(let group=2;group<=groupCount;group+=1){const v=requireRecord(3,"8B");groups.push({group,count:integer(v[0]),type:integer(v[1]),headway:v[2]});}
    const track=[]; for(let section=1;section<=trackCount;section+=1) track.push({section,values:fixedRecord(7,"8C")});
    let originPassengers=0,stops=[],profile=[];
    if(trainPerformanceOption===1){const h=requireRecord(2,"8D");originPassengers=integer(h[1]);for(let n=0;n<integer(h[0]);n+=1)stops.push(requireRecord(3,"8D"));}
    else {const count=integer(requireRecord(1,"8E")[0]);for(let n=0;n<count;n+=1)profile.push(requireRecord(2,"8E"));}
    const sequenceHeader=requireRecord(2,"8F"),sequence=[];for(let n=0;n<integer(sequenceHeader[0]);n+=1)sequence.push(integer(requireRecord(1,"8F")[0]));
    routes.push({route:index+1,title,schedule,groups,track,originPassengers,stops,profile,entryDistance:sequenceHeader[1],sequence});
  }
  const trainTypes=[];
  for(let index=0;index<counts.trainTypes;index+=1){
    const headerText=lines[cursor]||"",header=numbers(headerText.slice(36,80));cursor+=1;
    const aero=fixedRecord(4,"9B"),heat=fixedRecord(6,"9C"),grid=[...fixedRecord(8,"9D"),...fixedRecord(6,"9D")],vehicle=fixedRecord(6,"9E");
    let motor=null,control=null,resistance=[],acceleration=[],flywheel=null;
    if([1,2].includes(trainPerformanceOption)){
      const motorText=lines[cursor]||"",motorHeader=numbers(motorText.slice(36,80));cursor+=1;
      const values=requireRecord(5,"9F"),speeds=requireRecord(4,"9G"),efforts=requireRecord(4,"9G"),currents=requireRecord(4,"9G"),controller=integer(requireRecord(1,"9G")[0]);
      motor={title:motorText.slice(0,36).trim(),header:motorHeader,values,speeds,efforts,currents,controller};let flywheelOption=1;
      if(controller===2){const lineCurrent=requireRecord(1,"9H"),v=requireRecord(5,"9H");control={lineCurrent,values:v};flywheelOption=integer(v[4]);}
      resistance=requireRecord(5,"9I");
      if(trainPerformanceOption===1){acceleration=requireRecord(5,"9J");if(controller===2&&flywheelOption===2)flywheel={values:requireRecord(5,"9K"),loss:fixedRecord(7,"9L")};}
    }
    trainTypes.push({type:index+1,title:headerText.slice(0,36).trim(),header,aero,heat,grid,vehicle,motor,control,resistance,acceleration,flywheel});
  }
  const initialTrains=[];for(let index=0;index<counts.initialTrains;index+=1)initialTrains.push({train:index+1,values:fixedRecord(8,"10")});
  const zones=[];
  for(let index=0;index<counts.environmentalControlZones;index+=1){const values=fixedRecord(6,"11"),ids=[];if(counts.environmentalControlZones>1)for(let n=0;n<Math.ceil(integer(values[1])/8);n+=1)ids.push(...fixedRecord(8,"11").map(integer).filter(Boolean));zones.push({zone:index+1,values,sections:ids.slice(0,integer(values[1]))});}
  const printHeader=fixedRecord(2,"12"),printGroups=[];for(let index=0;index<integer(printHeader[1]);index+=1)printGroups.push({group:index+1,values:fixedRecord(6,"12")});
  const programValues=fixedRecord(4,"13"),program={timeStep:programValues[0]/100,duration:programValues[1],trainMultiplier:integer(programValues[2]),wallSteps:integer(programValues[3])};
  let restart=null;if(integer(form1e[7])!==0){if(cursor>=lines.length)throw new Error(`Incomplete Form 14 record at line ${cursor+1}.`);restart=(lines[cursor]||"").trim();cursor+=1;}
  const designHour = form1b[0];
  return {
    sourceName, lineCount: lines.length, firstNumericLine: firstNumeric + 1, nextUnreadLine: cursor + 1,
    titles: lines.slice(0, firstNumeric).filter(Boolean), counts, lineSections, ventSections, lineSegments, steadyHeatSources, initialConditions, heatSinks, fires, shafts, nodes, fans, impulseFans, routes, trainTypes, initialTrains, zones, printHeader, printGroups, program, restart, parserComplete: lines.slice(cursor).every(line=>!line.trim()),
    general: {
      systemId: lines.slice(0, firstNumeric).join("\n") || sourceName, designHour,
      designMonth: integer(form1b[1]), designYear: integer(form1b[2]),
      options: { trainPerformance: integer(form1c[0]) > 0, humidity: integer(form1c[1]) > 0, environmentalControl: integer(form1c[3]) > 0, heatSink: integer(form1c[4]) > 0 },
      optionValues: { trainPerformance: integer(form1c[0]), temperatureHumidity: integer(form1c[1]), humidityDisplay: integer(form1c[2]), environmentalControlLoad: integer(form1c[3]), heatSinkOutput: integer(form1c[4]), supplementaryOutput: integer(form1c[5]), allowableSimulationErrors: integer(form1c[6]), allowableInputErrors: integer(form1c[7]), restartWrite: integer(form1e[6]), restartRead: integer(form1e[7]) },
      dryBulbF: form1f[0], wetBulbF: form1f[1], pressureInHg: form1f[2],
      morningDryBulbF: form1f[3], morningWetBulbF: form1f[4], eveningDryBulbF: form1f[5], eveningWetBulbF: form1f[6], annualTemperatureAmplitudeF: form1f[7],
      tes: { propulsionStoppedPercent: form1g[1], propulsionMovingPercent: form1g[2], auxiliariesStoppedPercent: form1g[3], auxiliariesMovingPercent: form1g[4], maximumSpeedMph: form1g[5] }, form1g,
    },
  };
}
globalThis.SESInputParser = { numbers, fixedNumbers, sesHourToTime, parseSESInput };
}
