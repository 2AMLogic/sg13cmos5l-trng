* sim/sampler-aperture :: bare-ring stimulus -- the starved ring with no
* sampler attached
*
* Imported from 2AMLogic/sg13g2-trng sim/sampler-aperture/testbench/bare.sp
* at ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1. Difference: the ring instance
* also takes na and nt (see ring.sp).
*
* The reference for the loaded period: the same ring, start and deck settings
* as ring.sp without the cell, so the period the sampler's load adds is read
* on one pair of decks. The design netlist (the ring bench.json names) is
* injected ahead of this fragment by sim.harness.sampler_aperture.
Vvdd vdd 0 dc {vdd_val}
Xr out vdd sro_ring mm_ok={ring_mm} na={na} nt={nt}
.ic v(out)=0
*
* ring_mm / s_mm: the cell's mm_ok, 1 (the PDK's default) unless a bench says otherwise.
