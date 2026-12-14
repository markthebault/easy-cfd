# Browser OpenFOAM validation

Tested on 13 October 2026. The default browser engine is real OpenFOAM v2512
compiled to WebAssembly, using serial SIMPLE, k–omega SST and double precision.
The retired browser solver and its archived study have been removed.

## Static runtime checks

The production build was served by a file-only HTTP server. The browser test
blocked API and off-origin requests, disabled `navigator.gpu`, imported geometry
through the UI, and checked pressure/velocity fields, wall forces, surface
samples, saved result reopening, and visualization layers. It recorded the
actual browser session. No solver process or backend was used by these runs.

The same production assets also ran on the user's Mac Mini: Apple M1, 8 cores,
16 GiB RAM. All imported models were closed, consistently wound STL assemblies
from `/Volumes/SSD512/persospace/easy-cfd/.easycfd/projects/`. Their geometry was
not modified. Source models remain outside Git and the shipped static app.

| Model / preset | Cells | Iterations | Whole browser run | Cd | Cl |
|---|---:|---:|---:|---:|---:|
| Sample / Quick, Mac M1 | 21,206 | 180 | 27.6 s | 0.498965 | 0.716661 |
| MX-5 NC / Quick, Mac M1 | 21,191 | 180 | 32.6 s | 0.328759 | 0.045242 |
| BMW Z4, full wing assembly / Quick, Mac M1 | 79,321 | 180 | 105.0 s | 0.475858 | 0.227660 |
| Ahmed body / Quick, Mac M1 | 17,476 | 180 | 20.6 s | 0.550699 | 0.536088 |
| Sample / Fast, final compressed build, Mac M1 | 63,442 | 300 | 104.9 s | 0.510035 | 0.714679 |
| Sample / Quick, final compressed build, Linux | 21,206 | 180 | 28.2 s | 0.498965 | 0.716661 |
| Sample / Fast, final compressed build, Linux | 63,442 | 300 | 106.0 s | 0.510035 | 0.714679 |
| Sample / Detailed, Linux | 348,352 | 1,000 | 1699.6 s | 0.489174 | 0.553821 |
| Sample / Detailed, Mac M1 | 348,352 | 1,000 | 1780.6 s | 0.489174 | 0.553821 |
| Sample / Quick, Tailscale HTTPS static directory, Linux | 21,206 | 180 | 32.5 s | 0.498965 | 0.716661 |

Times include meshing, checking, solving, sampling, and loading static assets.
The Detailed checks used a 30-minute test limit; its final default is one hour
to leave room for larger imported models. Both finished all 1,000 iterations,
passed field/force checks and reopened saved results. The Tailscale check used
Serve's static directory mode, with no application server or solver backend.
They are observations on these devices, not runtime guarantees. Imported runs
used 100 km/h, zero yaw and moving road; wheels rotated on the MX-5 and Z4.
The Ahmed case used the imported project's density and reference area, with
fixed wheels and the UI's default 10 mm simulation gap. It is a runtime check,
not a matched physical Ahmed benchmark.

## Native numerical comparison

Captured browser case files, including the generated mesh, were run with stock
native `simpleFoam` from the pinned OpenCFD v2512 image. Conditions, schemes,
iteration limits and the last-50-iteration averaging window were identical.
OpenFOAM's native `forceCoeffs` output was compared to the browser adapter.

| Case | Absolute Cd difference | Absolute Cl difference |
|---|---:|---:|
| Sample Quick | 1.94e-15 | 3.11e-15 |
| Sample Fast | 1.30e-14 | 3.22e-15 |
| MX-5 Quick | 1.72e-15 | 1.67e-16 |
| Z4 Quick | 2.56e-9 | 1.45e-8 |
| Sample Detailed | 2.20e-6 | 3.18e-5 |

All are below the 1e-4 coefficient tolerance. This establishes numerical
agreement with native OpenFOAM on the same browser meshes. It does not establish
physical aerodynamic accuracy or agreement with a much finer native mesh.

## Mesh and feature limits

Quick has a 100,000-cell ceiling and 180 iterations; Fast has a 220,000-cell
ceiling and 300 iterations. Detailed uses finer surface and wake refinement,
a 600,000-cell ceiling and 1,000 iterations, with a 60-minute whole-job limit.
Cell ceilings are limits, not fixed mesh sizes. All presets stop on mesh-check
failure or unresolved car parts. Fast and Detailed request one prism layer,
but actual coverage is reported; the
sample Fast mesh obtained no retained prism layers. The sample Detailed mesh
retained layers on 98.2% of its car wall. Surface, gap, and wall
resolution can materially affect lift, drag and axle loads. A settled force
history and low residuals do not establish grid independence.

The adapter preserves the complete case between OpenFOAM tools. Layer meshing
can write moved points in `0/polyMesh`; transferring only `constant/polyMesh`
created an invalid reconstructed mesh during development. Both presets passed
OpenFOAM mesh checks after that transfer was corrected.

Advanced meshes and physical-time recordings use the existing connected
OpenFOAM backend. Browser results, comparisons, exports and saved runs retain
the existing viewer contracts. The library reopens OpenFOAM and browser LBM runs. It excludes results from retired solvers.
Browser runs have no numerical fallback.

The four compressed modules total approximately 15.3 MiB, with raw static
fallback chunks for browsers without `DecompressionStream`. Every asset is
at most 8 MiB, below Cloudflare Pages' 25 MiB file limit. The matching GPL source
archive and license are served with the binaries.

Before removal of the retired tests, validation passed 64 unit tests, the browser preset selection/time-limit
checks, the browser results/group/friction and
cancellation checks, native/remote API UI checks, and a real HTTPS-frontend
connection to the existing Docker backend.

Screenshots, unedited MP4 recordings and machine-readable checks are in
[the evidence bundle](../docs/browser-openfoam/README.md). Reproduce the static
browser checks with `node scripts/test-browser-openfoam.mjs`, and native parity
with `python3 scripts/compare-wasm-native.py <captured-run-directory>`.

## Published Docker backend

The remote connection panel displays one copyable `docker run -it --rm` command
for `markthebault/easy-cfd-backend:latest`. Only the saved-data folder is mounted.
OpenCFD v2412 and Open MPI are bundled in the image; meshing and MPI processes
run inside the server container. The image has no Docker CLI and needs no Docker
socket, privileged mode or host-path environment setting. The Tailscale static
preview passed command visibility and real clipboard checks.

The earlier bundled-image validation passed 137 backend tests and 64 frontend unit tests. These include effective
container memory/CPU limits, missing-runtime detection, cancellation of descendant
processes with independent process groups, memory-pressure cleanup and preservation
of the existing API. Three remote connection/clipboard browser tests passed.

Both native GitHub build jobs passed real 300-iteration car simulations using four
MPI ranks, CPU-allocation checks, MPI cancellation with no surviving solver
processes, authentication, CORS, saved-result reopening and token persistence
across restart. Pull requests build and test; main pushes publish the exact tested
images after both architectures pass.

The final image also completed the sample car on Linux (41,417 cells, 300
iterations, four ranks, 29.2 seconds) and the sample with its wing on the Mac Mini
(141,345 cells, 300 iterations, four ranks, 111.3 seconds). The Mac repeat used a
temporary Docker-managed data volume: its home filesystem had less than the
existing 8 GB free-space minimum, and the external-SSD bind stalled Docker Desktop.
The resource check was kept. CPU allocation, MPI cancellation and restart checks
passed on both machines. Published-image startup using the exact frontend command
passed on both architectures, with an automatically-created host data folder.

A completed native result opened in the production frontend and reopened from
browser storage with API requests blocked. A real screenshot is included with
[the Docker evidence](../docs/browser-openfoam/docker-verification.json).

See [Docker setup and publishing](../docs/docker-backend.md). Automatic Docker Hub
publishing activates when the workflow is merged into `main`.

## Retired browser solver removal

The numerical shaders, solver, mesh preprocessing, worker, benchmarks, old build
alias, direct compute typings and compatibility UI are removed. The application
source and built JavaScript contain no retired compute API or solver references.
Shared OpenFOAM domain/display-grid helpers and WebGL rendering remain.

After removal, 49 frontend units and all 137 backend tests passed. The complete
native-enabled browser suite passed 27 checks (7 edition/optional-fixture skips);
the static connection suite passed 5 checks (1 native-edition skip). Actual static
production runs completed the sample Quick/Fast, sample wing and imported MX-5
with backend/off-origin requests blocked, zero compute-API accesses and saved
result reopening. The MPI image passed another four-rank calculation,
cancellation, authentication and persistence/restart check, plus the real remote
frontend run. See [the verification record](../docs/browser-openfoam/removal-verification.json).

Users can rerun saved designs from retired solvers without losing stored data. GitHub
checks the source audit, units, static build, production WASM runs and the full
UI suite, split into four parallel groups. Optional fixture checks retain their
explicit skip conditions.

## Browser LBM

[View the screenshots, numerical comparison and standalone reference setup](../docs/browser-lbm/README.md).

The 3D LBM solver is a qualitative flow preview. It has no validated accuracy
for vehicle loads. At the default settings the simulated Reynolds number is
75, independent of the speed control. Pressure is integrated on voxel faces.
The solver omits skin friction and does not resolve tyre contact patches.

### Classic sample regression, 14 December 2026

At 100 km/h, zero yaw, 2.2 m² reference area, moving road, rotating wheels
and no wing, the original lbm-1 solver reproduced Cd 4.261 and Cl −7.262 at
step 600. Its 50-step means were Cd 4.262 and Cl −7.222. The left and right
wheel masks differed, a single cell separated the body from the road, and
the side coefficient averaged −0.237 despite symmetry. Disregard these loads.

### Boundary conditions and independent comparison

The lbm-4 grid centres the tunnel laterally and classifies cell centres by
majority vote along three rays. Parts with no occupied centres are rejected.
Two-relaxation-time D3Q19 uses even relaxation time 0.578, lattice speed
0.075, and (τ_even − 0.5)(τ_odd − 0.5) = 3/16.

The previous lbm-3 method used paired tangential corrections and an
extrapolated outlet. It gave Cd 0.947 and Cl +0.744 for the classic sample.
In lbm-4 each reflected wheel link uses the velocity at its solid endpoint.
For offsets (x,z) from the axle and road speed Ux, the wheel velocity is
(Ux/R)(−z, 0, x). For mesh cells outside the specified radius, the solver
limits the magnitude to road speed while preserving the tangential direction.
Each incoming link receives 6 wᵢ cᵢ · u_wall at unit
reference density. Incoming populations from outside the tunnel, including
the outlet, use freestream equilibrium. The road takes precedence at edges.
This outlet can distort pressure near a stationary floor or when the wake
reaches a nearby downstream boundary.

Pressure uses the mean outlet density at each step as its reference, with
p/ρ_air = (ρ_lattice − ρ_outlet)(U/0.075)²/3 and q = ρ_air U²/2. This
gauge matters because wheel faces touching the road are excluded from the
exposed pressure integral.

We compared lbm-4 with standalone [FluidX3D 3.9](https://github.com/ProjectPhysX/FluidX3D/tree/abdc306b573c0869f638def4075667cec3826bd5)
using the same voxel masks, D3Q19 TRT, FP32 populations, 26 cells per car
length, Re = 75 and steps 551–600. Both setups used lattice viscosity
0.075 × 26 / 75 = 0.026. The GT4 RS run log confirms 0.02600000.
Both cars used 100 km/h, zero yaw
and a 2.2 m² reference area. Each reference value comes from summing
pressure on the same exposed faces using FluidX3D density fields. Its
native momentum-exchange forces oscillated between alternate steps in
this setup and are excluded. FluidX3D is separate from the web app.

| Car | Road | Wheels | EasyCFD Cd | Reference Cd | EasyCFD Cl | Reference Cl |
|---|---|---|---:|---:|---:|---:|
| Classic, no wing | Moving | Rotating | 1.023701 | 1.023696 | 0.426136 | 0.426167 |
| Classic, no wing | Moving | Fixed | 0.950362 | 0.950356 | 0.741520 | 0.741553 |
| Classic, no wing | Fixed | Fixed | 0.625405 | 0.625392 | 0.350881 | 0.350970 |
| GT4 RS, rear wing | Moving | Rotating | 1.239875 | 1.240446 | 0.921175 | 0.924990 |

The largest absolute relative difference is 0.412% for GT4 RS lift.
The classic sample has two free underfloor layers and a side coefficient
below 0.00001 in magnitude. The close agreement checks the implementation
at this grid spacing. Both solvers share the limitations of that grid.

For example, doubling the standalone classic case to 52 cells per car length
and 1200 steps at the same Re and freestream travel changed the last 100-step
pressure means to Cd 1.699 and Cl +1.144. The loads are sensitive to grid
spacing. The 600-step browser preview always records settled=false.

Run `node --test tests/lbm.test.mjs` from the web directory to check the three
classic cases against these references, wheel rotation, collision mass and
momentum conservation, the analytic velocity profile between parallel plates
(Couette flow), zero-yaw symmetry, integrated forces against the mean pressure
field and the 50-sample statistics. The LBM browser tests check both built-in
cars against a 5% tolerance on each displayed coefficient.
