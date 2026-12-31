# Work Log

Merged pull requests and closed issues recorded by the Guide role.

## Entries

### 2026-12-31

- **Issue #30** (closed): Measure the RATE row on the synthesized digital netlist: import the throughput bench and count words over 10^6 sample periods
- **PR #31**: Measure sustained throughput on the SG13CMOS5L synthesis netlist (status pass)
- **Issue #26** (closed): Sampler mismatch search limit excludes up-direction windows
- **PR #29**: sim: set the sampler mismatch search limit on each side of the delay (#26) (status pass)
- **PR #8**: Propose the target specification and DR-0001 (#1)
- **Issue #19** (closed): Configure and record the sampler mismatch campaign
- **PR #27**: Configure and record the sampler mismatch campaign (status fail)
- **Issue #15** (closed): Run the sampler aperture bench and commit its first records
- **PR #25**: sim: record the first sampler-aperture baseline (status fail)

### 2026-12-30

- **PR #20**: feat: resume sampler aperture fleet runs across sessions
- **Issue #18** (closed): Let a sampler aperture run continue across sessions

### 2026-12-29

- **PR #21**: Simulate the routed digital block with its extracted delays
- **PR #13**: Import the sampler cell and aperture bench, and measure its load on the ring (#4)
- **PR #12**: Measure ring jitter on this pin and propose the ring cell and count (DR-0002)
- **Issue #17** (closed): Simulate the routed digital block with its extracted delays
- **Issue #4** (closed): Measure the sampler window and its load on the ring
- **Issue #3** (closed): Measure ring jitter on this process and choose the ring cell and ring count
- **PR #10**: Place and route the digital section with a checked power grid
- **Issue #6** (closed): Place and route the digital section on the five-metal stack with a checked power grid

### 2026-12-28

- **PR #9**: Import the digital section and synthesize it to sg13cmos5l_stdcell (#5)
- **PR #7**: Connect the sim harness to the pinned SG13CMOS5L PDK and record one smoke run
- **Issue #5** (closed): Import the digital section and synthesize it to the PDK cell library
- **Issue #2** (closed): Connect the simulation harness to the open PDK and record one smoke run
