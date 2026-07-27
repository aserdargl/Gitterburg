import assert from "node:assert/strict";
import test from "node:test";

import { formatScalarLabel } from "../src/presentation/three/scalarLegendLabel.ts";

test("higher ruler precision exposes distinct values hidden by integer labels", () => {
  const values = [-1.41, -1.215, -1.02, -0.825, -0.63];
  const integerLabels = new Set(values.map(value => formatScalarLabel(value, 0)));
  const preciseLabels = new Set(values.map(value => formatScalarLabel(value, 2)));
  assert.equal(integerLabels.size, 1);
  assert.equal(preciseLabels.size, 5);
  assert.deepEqual([...preciseLabels], ["-1.41", "-1.22", "-1.02", "-0.82", "-0.63"]);
});
