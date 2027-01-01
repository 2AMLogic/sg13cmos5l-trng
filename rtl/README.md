# rtl

Verilog sources, copied unchanged from
[sg13g2-trng](https://github.com/2AMLogic/sg13g2-trng/tree/2a336c4204adcde15fb93da70fcb34f1198edac3/rtl).
Do not edit them here: fix a defect there, then move the pin in
`verification/upstream.json`. `python3 verification/check_upstream.py` fails on
any difference.

| File | Contents |
|---|---|
| `trng_digital.v` | Digital top: synchronizers, RCT, APT, per-ring liveness, retrip policy |
| `trng_conditioner.v` | CRC-32 conditioner |
| `trng_health_test.v` | RCT/APT fixture for the reference models. `trng_digital` does not instantiate it |

The raw tap (`raw_bit`) is never gated by a health test; only the conditioned
output is. It is a core output, not an approved external interface:
[external raw access](../spec/target-spec.md#raw-validation-access) is still
proposed. [DR-0001 §12](../spec/decision-records/DR-0001-target-spec.md#12-ratified-scope)
fixes the conditioner ratio (`K = 4`) and APT window (`W = 1024`). The ring
count (`N = 3` for comparison with sg13g2-trng) and cutoffs are bench values.
