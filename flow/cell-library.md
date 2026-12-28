# Why the digital section uses `sg13cmos5l_stdcell`

The netlist is mapped onto the PDK's own library. The program's
[sg13cmos5l-stdcells](https://github.com/2AMLogic/sg13cmos5l-stdcells/blob/654eb245b7247d0b08f1c5dbfb3502d4e79b708c/README.md)
cannot build it at commit `654eb24`:

- **It has no flip-flop.** 214 of the 936 mapped cells are flip-flops
  (`dfrbpq_1`, asynchronous active-low reset), 60 % of the cell area.

This record is a choice of library for now. It changes no spec row.

## What sg13cmos5l-stdcells needs before it can replace it

1. A D flip-flop with asynchronous active-low reset, with layout, LEF and
   three-corner Liberty (setup, hold, recovery, removal and clock-to-Q arcs).
2. `mux2_1`, `xor2_1` and `xnor2_1` placed. The netlist uses all three; they are
   among the five cells that repository has not placed. The other combinational
   functions the netlist uses are in its 40-cell list.
3. For place-and-route: whatever clock buffering, tie, tap and filler support
   the flow needs.
4. Its open DRC/LVS and slow-corner timing items closed, per its own signoff
   record.

The libraries have different row heights (3.78 um here, 3.36 um there), so they
cannot share rows: the digital section moves over whole, not cell by cell.
