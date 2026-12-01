import model from "../data/model.json";

export type ModelReading = {
  temperatureC: number;
  humidityPct: number;
  illuminanceLux: number;
  noiseDbA: number;
  mq135AdcRaw: number;
  occupied: boolean;
};

const featureOrder = ["temperature_c", "humidity_pct", "illuminance_lux", "noise_dba", "mq135_adc_raw", "occupied"];

function treeProbability(node: Record<string, unknown>, x: number[]): number[] {
  if (Array.isArray(node.counts)) {
    const counts = node.counts as number[];
    const total = counts.reduce((a, b) => a + b, 0) + counts.length;
    return counts.map((n) => (n + 1) / total);
  }
  const feature = Number(node.feature);
  const threshold = Number(node.threshold);
  const next = x[feature] <= threshold ? node.left : node.right;
  return treeProbability(next as Record<string, unknown>, x);
}

export function classifyReading(reading: ModelReading) {
  const values: Record<string, number> = {
    temperature_c: reading.temperatureC,
    humidity_pct: reading.humidityPct,
    illuminance_lux: reading.illuminanceLux,
    noise_dba: reading.noiseDbA,
    mq135_adc_raw: reading.mq135AdcRaw,
    occupied: reading.occupied ? 1 : 0,
  };
  const x = featureOrder.map((key) => values[key]);
  const trees = model.trees as Array<Record<string, unknown>>;
  const probabilities = [0, 0, 0];
  for (const tree of trees) {
    const p = treeProbability(tree, x);
    p.forEach((value, i) => { probabilities[i] += value / trees.length; });
  }
  const index = probabilities.indexOf(Math.max(...probabilities));
  return {
    label: model.classes[index],
    probabilities: Object.fromEntries(model.classes.map((name, i) => [name, Number(probabilities[i].toFixed(4))])),
    warning: "Model is currently trained on simulated scenarios; validate with measured classroom data before use.",
  };
}

