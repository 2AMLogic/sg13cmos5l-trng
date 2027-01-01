# Five-ring free-running characterization

Simulation estimates for isolated schematic rings. Coupling, locking, mismatch and
parasitics are not simulated. The entropy column is a model-based planning estimate.

## Measurement records

| Ring | Record | Netlist | Netlist sha256 | Revision | Fleet jobs (cal, sense-a, tran) | Capacity wait (s) |
|---|---|---|---|---|---|---|
| l044-3s-ob | [20270101-181851-5e2deaf](../../jitter-energy/records/20270101-181851-5e2deaf.md) | `design/starved-ring/candidates/l044-3s-ob.sp` | `9b45d3c580ea437224760eaf47c1ded9252675daf390e059ffe5cf4f2997fed5` | `5e2deaf` | `klt-sim-dbeae7fbdaf8`, `klt-sim-d441b023d96b`, `klt-sim-465d214a4445` | 600, 600, 600 |
| l047-3s-ob | [20270101-214921-dfc68d2](../../jitter-energy/records/20270101-214921-dfc68d2.md) | `design/starved-ring/candidates/l047-3s-ob.sp` | `b00dd5a9c4334e1a1ae6f846bae59c40e38940bb9064eaba50bbc5df4f99536c` | `dfc68d2` | `klt-sim-17c3caa133ee`, `klt-sim-1ff73f81bce8`, `klt-sim-f5840241f1a5` | 3600, 3600, 3600 |
| l050-3s-ob | [20270101-214429-dfc68d2](../../jitter-energy/records/20270101-214429-dfc68d2.md) | `design/starved-ring/candidates/l050-3s-ob.sp` | `6c136196284b41851b1bac977852c68fda532ae9bc938a60291c147146a4d401` | `dfc68d2` | `klt-sim-b3956e5668d8`, `klt-sim-f5628bec2d66`, `klt-sim-5c973a7d2aef` | 3600, 3600, 3600 |
| l053-3s-ob | [20270101-210953-dfc68d2](../../jitter-energy/records/20270101-210953-dfc68d2.md) | `design/starved-ring/candidates/l053-3s-ob.sp` | `d553388bbb89547506a220243ff22abb6f4134a32528b11482f065a0648b9dab` | `dfc68d2` | `klt-sim-60b21ac41831`, `klt-sim-5e7baa398803`, `klt-sim-ca77e4dd9c33` | 1800, 1800, 1800 |
| l056-3s-ob | [20270101-214611-dfc68d2](../../jitter-energy/records/20270101-214611-dfc68d2.md) | `design/starved-ring/candidates/l056-3s-ob.sp` | `1460d2ccae2ece4f4036587f4d46b6c79281e7c1f0826ad6784ff7c74e9d915a` | `dfc68d2` | `klt-sim-e0e864f73423`, `klt-sim-aa8a95553f07`, `klt-sim-80a69a05de93` | 3600, 3600, 3600 |
| l050-3s-ob | [20261229-041611-b5d4a45](../../jitter-energy/records/20261229-041611-b5d4a45.md) | `design/starved-ring/candidates/l050-3s-ob.sp` | `6c136196284b41851b1bac977852c68fda532ae9bc938a60291c147146a4d401` | `b5d4a45` | `klt-sim-22d80de09373`, `klt-sim-5fe4c652ae93`, `klt-sim-5e1288c064ed` | 3600, 3600, 3600 |

Pins reported by the fleet workers, over every phase above: IHP-Open-PDK `f7bca32694fe3d58be0cc7d9df4b9f5db7161a14`, ngspice 47.

Load: every ring, the reference included, drives only its own output inverter.
The `out` pin is unloaded and no sampler is attached. Period and jitter are read at
`out`, and the supply current includes the output inverter.

## Screen

`r = max(T_i, T_j) / min(T_i, T_j)` from the pooled mean periods of one tuple. Screened
ratios: 1/1, 5/4, 4/3, 3/2, 5/3, 2/1, 5/2, 3/1, 4/1, 5/1.
Distance `d = abs(r/s - 1)` to the nearest of them. A pair passes if `d >= 0.02`,
graded on unrounded values.

## Array comparison at 8 MHz

One sample interval is 125 ns. Array power is the sum of the five ring powers, and
array energy is that power times 125 ns. Array `Q` is the sum of the five per-ring
`Q` values, which assumes independent white phase increments in every ring. The
reference array is five copies of the DR-0002 reference ring. Planning
`H = 1 - 4 exp(-4 pi^2 Q) / (pi^2 ln 2)` is a model, not a measured entropy.

## tt, 25 °C, 1.20 V

| Ring | Period T (ps) | Period jitter σ₁ (ps) | Energy/cycle (fJ) | Ring power (µW) | Q = σ₁² × 125 ns / T³ (cycles²) |
|---|---:|---:|---:|---:|---:|
| l044-3s-ob | 614.211 | 1.830 | 7.795 | 12.692 | 0.0018062 |
| l047-3s-ob | 636.538 | 1.790 | 7.782 | 12.225 | 0.0015535 |
| l050-3s-ob | 658.229 | 1.877 | 7.770 | 11.804 | 0.0015449 |
| l053-3s-ob | 679.503 | 1.994 | 7.760 | 11.420 | 0.0015835 |
| l056-3s-ob | 700.018 | 2.150 | 7.748 | 11.069 | 0.0016838 |
| l050-3s-ob (DR-0002 reference) | 658.291 | 1.974 | 7.770 | 11.803 | 0.0017070 |

| Rings | Fast/slow | Nearest p/q | Relative detuning | Screen |
|---|---:|---:|---:|---|
| l044-3s-ob, l047-3s-ob | 1.036351 | 1/1 | 3.635% | pass |
| l044-3s-ob, l050-3s-ob | 1.071666 | 1/1 | 7.167% | pass |
| l044-3s-ob, l053-3s-ob | 1.106303 | 1/1 | 10.630% | pass |
| l044-3s-ob, l056-3s-ob | 1.139704 | 5/4 | 8.824% | pass |
| l047-3s-ob, l050-3s-ob | 1.034076 | 1/1 | 3.408% | pass |
| l047-3s-ob, l053-3s-ob | 1.067499 | 1/1 | 6.750% | pass |
| l047-3s-ob, l056-3s-ob | 1.099728 | 1/1 | 9.973% | pass |
| l050-3s-ob, l053-3s-ob | 1.032321 | 1/1 | 3.232% | pass |
| l050-3s-ob, l056-3s-ob | 1.063488 | 1/1 | 6.349% | pass |
| l053-3s-ob, l056-3s-ob | 1.030192 | 1/1 | 3.019% | pass |

| Array at 8 MHz | Ring power (µW) | Energy/125 ns (pJ) | Q (cycles²) | Model-based planning H (bit/sample) | Q / (M·Q_H₀) |
|---|---:|---:|---:|---:|---:|
| Five sizes | 59.210 | 7.401 | 0.0081719 | 0.5765 | 1.376 |
| DR-0002 reference | 59.015 | 7.377 | 0.0085351 | 0.5826 | 1.437 |

## ss, 125 °C, 1.08 V

| Ring | Period T (ps) | Period jitter σ₁ (ps) | Energy/cycle (fJ) | Ring power (µW) | Q = σ₁² × 125 ns / T³ (cycles²) |
|---|---:|---:|---:|---:|---:|
| l044-3s-ob | 1086.384 | 3.997 | 6.114 | 5.627 | 0.0015572 |
| l047-3s-ob | 1129.000 | 4.047 | 6.101 | 5.404 | 0.0014224 |
| l050-3s-ob | 1170.315 | 4.434 | 6.088 | 5.202 | 0.0015328 |
| l053-3s-ob | 1211.222 | 4.382 | 6.077 | 5.017 | 0.0013509 |
| l056-3s-ob | 1250.308 | 4.655 | 6.064 | 4.850 | 0.0013859 |
| l050-3s-ob (DR-0002 reference) | 1170.540 | 4.202 | 6.088 | 5.201 | 0.0013761 |

| Rings | Fast/slow | Nearest p/q | Relative detuning | Screen |
|---|---:|---:|---:|---|
| l044-3s-ob, l047-3s-ob | 1.039227 | 1/1 | 3.923% | pass |
| l044-3s-ob, l050-3s-ob | 1.077257 | 1/1 | 7.726% | pass |
| l044-3s-ob, l053-3s-ob | 1.114912 | 5/4 | 10.807% | pass |
| l044-3s-ob, l056-3s-ob | 1.150889 | 5/4 | 7.929% | pass |
| l047-3s-ob, l050-3s-ob | 1.036595 | 1/1 | 3.660% | pass |
| l047-3s-ob, l053-3s-ob | 1.072828 | 1/1 | 7.283% | pass |
| l047-3s-ob, l056-3s-ob | 1.107448 | 1/1 | 10.745% | pass |
| l050-3s-ob, l053-3s-ob | 1.034954 | 1/1 | 3.495% | pass |
| l050-3s-ob, l056-3s-ob | 1.068351 | 1/1 | 6.835% | pass |
| l053-3s-ob, l056-3s-ob | 1.032270 | 1/1 | 3.227% | pass |

| Array at 8 MHz | Ring power (µW) | Energy/125 ns (pJ) | Q (cycles²) | Model-based planning H (bit/sample) | Q / (M·Q_H₀) |
|---|---:|---:|---:|---:|---:|
| Five sizes | 26.100 | 3.263 | 0.0072492 | 0.5608 | 1.220 |
| DR-0002 reference | 26.005 | 3.251 | 0.0068803 | 0.5544 | 1.158 |

## ff, -40 °C, 1.32 V

| Ring | Period T (ps) | Period jitter σ₁ (ps) | Energy/cycle (fJ) | Ring power (µW) | Q = σ₁² × 125 ns / T³ (cycles²) |
|---|---:|---:|---:|---:|---:|
| l044-3s-ob | 388.317 | 0.859 | 10.299 | 26.523 | 0.0015740 |
| l047-3s-ob | 401.380 | 0.915 | 10.315 | 25.699 | 0.0016194 |
| l050-3s-ob | 414.076 | 0.984 | 10.327 | 24.939 | 0.0017031 |
| l053-3s-ob | 426.304 | 1.028 | 10.335 | 24.243 | 0.0017042 |
| l056-3s-ob | 438.083 | 1.018 | 10.344 | 23.613 | 0.0015393 |
| l050-3s-ob (DR-0002 reference) | 414.054 | 0.976 | 10.326 | 24.939 | 0.0016779 |

| Rings | Fast/slow | Nearest p/q | Relative detuning | Screen |
|---|---:|---:|---:|---|
| l044-3s-ob, l047-3s-ob | 1.033640 | 1/1 | 3.364% | pass |
| l044-3s-ob, l050-3s-ob | 1.066335 | 1/1 | 6.633% | pass |
| l044-3s-ob, l053-3s-ob | 1.097825 | 1/1 | 9.782% | pass |
| l044-3s-ob, l056-3s-ob | 1.128158 | 5/4 | 9.747% | pass |
| l047-3s-ob, l050-3s-ob | 1.031631 | 1/1 | 3.163% | pass |
| l047-3s-ob, l053-3s-ob | 1.062096 | 1/1 | 6.210% | pass |
| l047-3s-ob, l056-3s-ob | 1.091442 | 1/1 | 9.144% | pass |
| l050-3s-ob, l053-3s-ob | 1.029531 | 1/1 | 2.953% | pass |
| l050-3s-ob, l056-3s-ob | 1.057978 | 1/1 | 5.798% | pass |
| l053-3s-ob, l056-3s-ob | 1.027631 | 1/1 | 2.763% | pass |

| Array at 8 MHz | Ring power (µW) | Energy/125 ns (pJ) | Q (cycles²) | Model-based planning H (bit/sample) | Q / (M·Q_H₀) |
|---|---:|---:|---:|---:|---:|
| Five sizes | 125.017 | 15.627 | 0.0081400 | 0.5760 | 1.370 |
| DR-0002 reference | 124.693 | 15.587 | 0.0083896 | 0.5802 | 1.412 |

## Result

30 of 30 pair grades pass.
