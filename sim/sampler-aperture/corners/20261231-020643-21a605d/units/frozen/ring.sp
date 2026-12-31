* sim/sampler-aperture :: ring stimulus -- the starved ring driving the
* sampler cell under test
*
* Imported from 2AMLogic/sg13g2-trng sim/sampler-aperture/testbench/ring.sp
* at ef5495feb9416ab2bfa5562f9a6094fd8bbd57d1. Difference: the ring instance
* also takes na and nt, the ring's noise-equivalent parameters, so the
* jitter phase runs this same stimulus with the calibrated sources on
* (na = 0, the default of every noise-free deck, is the noise-off ring).
*
* The design netlists (the ring bench.json names and design/sampler/sampler.sp)
* are injected ahead of this fragment by sim.harness.sampler_aperture; the
* harness owns models, .temp and vdd_val.
*
* The clock pin is driven by sg13g2-trng's external boundary: rail to rail, a
* 10-90 % slew of at most 1 ns (bench.json clock.slew_10_90_s, the slowest
* edge the boundary allows), into the cell's own CLK pin. One rising edge,
* whose 50 % crossing is t_clk, is the sampling edge. A t_clk beyond t_stop
* parks the clock at 0 V for the whole run: that is the reference deck, the
* same ring and cell without a sampling edge.
*
* The sampler's supply is its own source so the cell's energy is read alone.
* The output is loaded with the boundary's 50 fF.
*
* The .ic line starts the ring (it has no stable state) and starts the
* sampler's slave latch holding the old bit, the state a previous sampling
* edge leaves behind: old = 0 for a rising data edge, 1 for a falling one.
*
* ring_mm and s_mm are the two cells' mm_ok (the PDK's per-instance switch
* that lets a *_mismatch model section draw): both 1 in the nominal bench,
* and in the mismatch mode the ring's is 0 so only the sampler draws; see
* sim/harness/sampler_mismatch.py.
Vvdd vdd 0 dc {vdd_val}
Vvq qvdd 0 dc {vdd_val}
Vclk clk 0 pwl(0 0 {t_clk-t_half} 0 {t_clk+t_half} {vdd_val} {t_clk+t_half+t_high} {vdd_val} {t_clk+3*t_half+t_high} 0 {t_stop} 0)
Xr out vdd sro_ring mm_ok={ring_mm} na={na} nt={nt}
Xs out clk q qvdd sampler mm_ok={s_mm}
Cq q 0 50f
.ic v(out)=0 v(xs.sa)={old*vdd_val} v(xs.sb)={(1-old)*vdd_val} v(xs.sc)={old*vdd_val}
