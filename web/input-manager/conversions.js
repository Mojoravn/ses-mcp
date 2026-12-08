{
// Conversion catalogue for the browser prototype. Values are stored in SI and
// converted only at the display boundary. The source workbook is recorded here
// so each mapping can be audited against Next-In 4.3 during migration.
const CONVERSION_SOURCE = "SES Version 4.1/in and output/Next-In 4.3.xlsm";

const units = {
  temperature: {
    SI: { label: "°C", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "°F", fromCanonical: v => v * 9 / 5 + 32, toCanonical: v => (v - 32) * 5 / 9 },
  },
  temperatureDelta: {
    SI: { label: "°C", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "°F", fromCanonical: v => v * 9 / 5, toCanonical: v => v * 5 / 9 },
  },
  pressure: {
    SI: { label: "kPa", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "in Hg", fromCanonical: v => v / 3.386389, toCanonical: v => v * 3.386389 },
  },
  length: {
    SI: { label: "m", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft", fromCanonical: v => v / 0.3048, toCanonical: v => v * 0.3048 },
  },
  area: {
    SI: { label: "m²", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft²", fromCanonical: v => v / 0.09290304, toCanonical: v => v * 0.09290304 },
  },
  airflow: {
    SI: { label: "m³/s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft³/s", fromCanonical: v => v / 0.028316846592, toCanonical: v => v * 0.028316846592 },
  },
  airflowCfm: {
    SI: { label: "m³/s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "CFM", fromCanonical: v => v / 0.0004719474432, toCanonical: v => v * 0.0004719474432 },
  },
  time: {
    SI: { label: "s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "s", fromCanonical: v => v, toCanonical: v => v },
  },
  speed: {
    SI: { label: "km/h", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "mph", fromCanonical: v => v / 1.609344, toCanonical: v => v * 1.609344 },
  },
  velocity: {
    SI: { label: "m/s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft/s", fromCanonical: v => v / 0.3048, toCanonical: v => v * 0.3048 },
  },
  power: {
    SI: { label: "kW", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "Btu/s", fromCanonical: v => v / 1.05505585262, toCanonical: v => v * 1.05505585262 },
  },
  force: {
    SI: { label: "N", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "lbf", fromCanonical: v => v / 4.4482216152605, toCanonical: v => v * 4.4482216152605 },
  },
  mass: {
    SI: { label: "kg", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "lb", fromCanonical: v => v / 0.45359237, toCanonical: v => v * 0.45359237 },
  },
  density: {
    SI: { label: "kg/m³", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "lb/ft³", fromCanonical: v => v / 16.01846337396, toCanonical: v => v * 16.01846337396 },
  },
  fanPressure: {
    SI: { label: "Pa", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "in. wg", fromCanonical: v => v / 249.08891, toCanonical: v => v * 249.08891 },
  },
  percent: {
    SI: { label: "%", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "%", fromCanonical: v => v, toCanonical: v => v },
  },
  heatRate: {
    SI: { label: "W", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "Btu/hr", fromCanonical: v => v * 3.412141633, toCanonical: v => v / 3.412141633 },
  },
  roughness: {
    SI: { label: "mm", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft", fromCanonical: v => v / 304.8, toCanonical: v => v * 304.8 },
  },
  acceleration: {
    SI: { label: "m/s²", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "mph/s", fromCanonical: v => v * 2.2369362921, toCanonical: v => v / 2.2369362921 },
  },
  diameter: {
    SI: { label: "mm", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "in", fromCanonical: v => v / 25.4, toCanonical: v => v * 25.4 },
  },
  conductivity: {
    SI: { label: "W/(m·K)", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "Btu/(ft·hr·°F)", fromCanonical: v => v * 0.577789318, toCanonical: v => v / 0.577789318 },
  },
  diffusivity: {
    SI: { label: "m²/s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft²/hr", fromCanonical: v => v * 38750.0775, toCanonical: v => v / 38750.0775 },
  },
  specificHeat: {
    SI: { label: "J/(kg·K)", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "Btu/(lb·°F)", fromCanonical: v => v / 4186.8, toCanonical: v => v * 4186.8 },
  },
  specificHeatKJ: {
    SI: { label: "kJ/(kg·K)", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "Btu/(lb·°F)", fromCanonical: v => v / 4.1868, toCanonical: v => v * 4.1868 },
  },
  massTon: {
    SI: { label: "tonne", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "US ton", fromCanonical: v => v * 1.10231131, toCanonical: v => v / 1.10231131 },
  },
  massFlow: {
    SI: { label: "kg/s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "lb/s", fromCanonical: v => v * 2.204622622, toCanonical: v => v / 2.204622622 },
  },
  dischargeVelocity: {
    SI: { label: "m/s", fromCanonical: v => v, toCanonical: v => v },
    IP: { label: "ft/min", fromCanonical: v => v * 196.850394, toCanonical: v => v / 196.850394 },
  },
};

function convert(value, quantity, fromSystem, toSystem) {
  const number = Number(value);
  if (!Number.isFinite(number)) return NaN;
  const definition = units[quantity];
  if (!definition || !definition[fromSystem] || !definition[toSystem]) {
    throw new Error(`Unsupported conversion: ${quantity} ${fromSystem} → ${toSystem}`);
  }
  const canonical = definition[fromSystem].toCanonical(number);
  return definition[toSystem].fromCanonical(canonical);
}

function formatEngineering(value) {
  if (!Number.isFinite(value)) return "";
  const abs = Math.abs(value);
  const digits = abs >= 100 ? 1 : abs >= 10 ? 2 : 3;
  return Number(value.toFixed(digits)).toString();
}

globalThis.SESConversions = { CONVERSION_SOURCE, units, convert, formatEngineering };
}
