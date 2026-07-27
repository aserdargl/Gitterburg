import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");

test("all scalar rulers use one persistent typography source", () => {
  const colorBar = read("../src/presentation/components/ScalarColorBar.tsx");
  const menu = read("../src/presentation/components/ScalarLegendSettingsMenu.tsx");
  const hook = read("../src/presentation/hooks/useScalarLegendTypography.ts");
  assert.match(colorBar, /useScalarLegendTypography|onTypographyChange/);
  assert.match(menu, /ScalarLegendTypographySection/);
  assert.match(hook, /gitterburg\.scalar\.legend\.typography\.v1|localStorage\.setItem/);
});

test("ruler size presets cannot restore the old font-size path", () => {
  const size = read("../src/domain/ScalarLegendSize.ts");
  const sizes = read("../src/presentation/constants/scalarLegendSizes.ts");
  const colorBar = read("../src/presentation/components/ScalarColorBar.tsx");
  assert.doesNotMatch(size + sizes + colorBar, /size\.fontSize|fontSize:\s*\d+[^]*height:/);
  assert.match(colorBar, /--scalar-ruler-font-family|--scalar-ruler-font-size/);
});

