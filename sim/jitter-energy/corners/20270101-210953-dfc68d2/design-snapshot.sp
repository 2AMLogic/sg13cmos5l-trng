* SG13CMOS5L l053-3s-ob: l050-3s-ob with both starve lengths set to 0.53u.
* Each subcircuit uses the same device geometry in calibration and in the ring.
.subckt sro_cell in out vdd PARAMS: mm_ok=1
XMN  out in sn 0   sg13_lv_nmos w=0.15u l=0.15u ng=1 m=1 mm_ok={mm_ok}
XMSN sn   vdd 0 0 sg13_lv_nmos w=0.15u l=0.53u ng=1 m=1 mm_ok={mm_ok}
XMP  out in sp vdd sg13_lv_pmos w=0.30u l=0.15u ng=1 m=1 mm_ok={mm_ok}
XMSP sp   0 vdd vdd sg13_lv_pmos w=0.15u l=0.53u ng=1 m=1 mm_ok={mm_ok}
.ends sro_cell

*---- ring: three cells in a loop, an output inverter on n3 --------------
* One shunt-current trnoise source per ring node, in series with a 0 V sense
* source, is the bench's calibrated noise equivalent. With na=0 (the default)
* the sources are off and this is the physical, noise-free netlist.
.subckt sro_ring out vdd PARAMS: na=0 nt=2p mm_ok=1
X1 n1   n3   vdd sro_cell mm_ok={mm_ok}
X2 n2   n1   vdd sro_cell mm_ok={mm_ok}
X3 n3   n2   vdd sro_cell mm_ok={mm_ok}
Vsen1 n1   sn1 0
Vsen2 n2   sn2 0
Vsen3 n3   sn3 0
In1 sn1 0 trnoise {na} {nt}
In2 sn2 0 trnoise {na} {nt}
In3 sn3 0 trnoise {na} {nt}
XON out n3 0   0   sg13_lv_nmos w=0.15u l=0.15u ng=1 m=1 mm_ok={mm_ok}
XOP out n3 vdd vdd sg13_lv_pmos w=0.30u l=0.15u ng=1 m=1 mm_ok={mm_ok}
.ends sro_ring
