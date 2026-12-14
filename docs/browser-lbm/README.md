# Browser LBM

Choose **Run → LBM · Browser → Run browser LBM**. The first screen shows an illustrative flow preview. The other two show completed runs on the built-in samples.

![GT4 RS with the browser LBM solver selected](solver-picker.png)

![GT4 RS pressure, airflow and force history](gt4-rs.png)

![Classic car with a vertical static pressure slice and force history](classic-pressure.png)

## Pressure comparison

The [results CSV](comparison.csv) reports absolute relative differences as a percentage of the FluidX3D pressure coefficient for each force. The final two columns give the RMS differences between the time-averaged fields over all fluid cells, in pressure coefficient and velocity divided by freestream speed.

Both solvers used the same cell ownership masks, 26 cells per car length, 100 km/h, zero yaw, 2.2 m² reference area and Re = 75. Each coefficient averages steps 551–600. The [validation notes](../../web/VALIDATION.md#browser-lbm) explain the pressure integral and grid sensitivity. This comparison checks the numerical implementation. It cannot establish full-scale accuracy or validate skin friction.

From the web directory with dependencies installed, run `node --test tests/lbm.test.mjs` for the numerical checks and `npm run test:e2e -- tests/e2e/lbm.spec.ts` for the UI checks in Chromium.

## Reproducing the standalone reference

The [reference files](reference/) describe an altered version of [FluidX3D 3.9 by Dr. Moritz Lehmann](https://github.com/ProjectPhysX/FluidX3D/tree/abdc306b573c0869f638def4075667cec3826bd5). See the [upstream license](reference/LICENSE.md). Only the setup and compile-time options changed. The web build does not use this code.

The commands below assume Linux with Git, make, g++, gzip and a working OpenCL runtime. Start in the repository root. The runs use a fresh temporary directory and one device at a time. Each grid file gives the dimensions, origin, spacing, reference area, part count and wheel definitions. Each decompressed mask contains one unsigned byte per site in X-fastest order, with zero for fluid and a one-based part index for solid.

```bash
set -eu
ref="$PWD/docs/browser-lbm/reference"
work=$(mktemp -d)
git clone https://github.com/ProjectPhysX/FluidX3D.git "$work/fx"
cd "$work/fx"
git checkout --detach abdc306b573c0869f638def4075667cec3826bd5
git apply --unidiff-zero "$ref/defines.patch"
cp "$ref/setup.cpp" src/setup.cpp
for car in classic gt4-rs classic-fine; do
  cp "$ref/$car.grid" .
  gzip -dc "$ref/$car.mask.gz" > "$car.mask"
done
make -j2 Linux

for mode in rolling fixed stationary; do
  GRID=classic MODE="$mode" STEPS=600 WINDOW=50 OUT="classic-$mode" ./bin/FluidX3D
done

# Optional grid sensitivity case, about 133 MiB of simulation arrays.
GRID=classic-fine MODE=rolling STEPS=1200 WINDOW=100 OUT=fine ./bin/FluidX3D

# Use 26 cells per length for the longer GT4 RS instead of the classic length.
git apply --unidiff-zero "$ref/gt4-rs.patch"
make -j2 Linux
GRID=gt4-rs MODE=rolling STEPS=600 WINDOW=50 OUT=gt4-rs-rolling ./bin/FluidX3D

for f in classic-*.csv gt4-rs-rolling.csv; do
  awk -F, 'NR>1 {d+=$2; l+=$4} END {print FILENAME, d/(NR-1), l/(NR-1)}' "$f"
done
```

The `rolling` and `fixed` cases use a moving road with rotating and fixed wheels respectively. The `stationary` case fixes both. Use the pressure columns for comparison. The native momentum-exchange force oscillated between alternate steps in this setup and was excluded.
