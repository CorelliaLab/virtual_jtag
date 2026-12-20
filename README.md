# CorelliaLab / virtual_jtag

A small offline digital boundary-scan simulator for PCB design experiments. Python 3.10+ with the standard library. Run from the directory containing this README. No account, network service, JTAG probe or package download required.

## [Try Virtual JTAG online](https://corellialab.github.io/virtual_jtag/)

Open the site or double-click index.html locally. Select **Try an open MISO** to compare the W5500 output with the disconnected host input. Move the scan slider to examine raw TDI and TDO. **Export JSON** saves the result and scan log.

The browser executes bundled vectors at scan granularity. It models these three fixtures with shared instructions across TAPs and fixed SPI cell positions. Use the Python engine below for individual clock transitions, custom boards and SVF replay. The online demo has no backend or dependencies. After changing fixtures run `python3 web/build.py` and `node web/test.cjs --full` to regenerate inputs and check fault detection against the Python reports. Publish by fast-forwarding gh-pages to the tested main commit.

## First run

```sh
python3 -m unittest discover -v
python3 -m vjtag serve
```

Open http://127.0.0.1:8765 in a browser on the same computer. On Windows use `py -3` in place of `python3`. Stop the server with Ctrl+C. The server binds to loopback and only accepts the built-in scenarios.

1. Start with Atlas. Look for a captured VERSIONR of 0x04.
2. Select Open MISO. The peripheral still presents its reply while the host sees 0x00. The plotted data is sampled at the peripheral.
3. Select CS stuck low. This escapes the single-transaction test. A second transaction that requires deselection would improve it.
4. Choose Orbit 256 and short the first pair. Inspect the failing endpoints in the JSON.

The companion offline HTML shows saved runs. The local dashboard executes Python on each selection.

## Command line and automation

```sh
python3 -m vjtag run examples/atlas.json --export /tmp/atlas.svf
python3 -m vjtag run examples/atlas.json --svf examples/version.svf
python3 -m vjtag run examples/atlas.json --fault open:U1.27
python3 -m vjtag run examples/orbit256.json --fault 'bridge:/B_A1:/B_A2'
python3 -m vjtag campaign examples/atlas.json
python3 -m vjtag import path/to/board.kicad_pcb > pins.json
python3 -m vjtag run examples/atlas.json --pcb path/to/Atlas.kicad_pcb
```

Commands emit JSON on stdout. A failed scan returns 1. Bad arguments or invalid inputs generally return 2. A completed campaign returns 0 even with missed faults. Inspect `undetected` in CI. Campaigns on large boards can take a minute. A campaign requires a passing baseline.

```python
from vjtag.runner import read_spec, run
board = read_spec("examples/atlas.json")
result, vectors = run(board, fault="open:U2.34")
assert not result["passed"]
print(result["errors"])
```

## What the examples measure

| Profile | Modeled hardware | Baseline | Single faults detected |
| --- | --- | --- | --- |
| Atlas | 22 pads across 5 JTAG and 6 peripheral nets | 105 scans, 1,179 TCK, 0x04 | 50 / 54 |
| Orbit144 | 144 ball-to-header paths | 16 patterns, 9,808 TCK | 719 / 719 |
| Orbit256 | 256 ball-to-header paths | 16 patterns, 17,200 TCK | 1,279 / 1,279 |

See reports/ for machine-readable counts. Each campaign injects one open per modeled pad, low and high per net, then bridges neighboring names in sorted order. This is a limited set of modeled faults. It omits most bridges, simultaneous faults and physical adjacency. Detection includes structural JTAG checks, modeled contention and scan mismatches. It does not imply that a probe could diagnose each fault uniquely.

Atlas uses pad assignments extracted from Atlas.kicad_pcb. A synthetic six-cell TAP stands in for the STM32F469 port. Its five JTAG header links undergo a static direct-pair check. The driver preloads safe values, selects EXTEST, sends 00 39 00 followed by a dummy byte and captures MISO through the serial chain. The W5500 model recognizes only a mode-0 common-block VERSIONR read. It assumes power and clock are present and INT_N is normally high. See the [WIZnet W5500 datasheet](https://docs.wiznet.io/img/products/w5500/W5500_ds_v110e.pdf). The missed cases are CS held low, INT or RESET held high, and a bridge between those two high signals.

Orbit uses assignments from Orbit144.kicad_pcb and Orbit256.kicad_pcb. Expected pairs come from the corresponding map.csv files. Two imaginary scan fixtures contact the BGA site and headers. Unique binary patterns and complements exercise each path at both levels. Matching files may share a design error. Confirm intent independently. The boards are breakout designs and the tests do not exercise FPGA logic or DDR.

**Simulation only.** All TAP IDs, instructions and boundary layouts in this package are synthetic. Never send these vectors to hardware. A pass says nothing about copper continuity, solder, voltage, timing, power integrity, boot, firmware, or the presence of actual boundary cells. No physical adapter backend is included.

## Adding boards and modules

- Copy a JSON example. Keep `pins` as a mapping from reference.pad to net. Use `--pcb` to replace those assignments from a modern KiCad PCB or exported XML netlist. Only the declared pads enter the simulation. Missing pads fail the import. Trace geometry and series components are ignored. Treat unconnected pads explicitly.
- List devices in `chain` from TDI to TDO. Each entry takes an IR width, odd 32-bit ID string, instruction map and ordered cells starting at bit zero. Each cell is an array of direction and pad. Use in, out or internal. Provide one driver per output pin. Use `test` set to links and supply distinct source and destination pairs in `paths`. Keep these expectations separate from the imported connectivity.
- Alternatively specify a relative BSDL path and uppercase port-to-pad bindings as in Atlas. This parser accepts a small attribute subset with binary opcodes and ID, shared SAMPLE/PRELOAD and simple INPUT, OUTPUT2 and INTERNAL cells. No package elaboration, control cells, OUTPUT3, bidirectional enables, don't-care IDs or general VHDL. The example is an attribute fixture. Vendor models require validation and usually additional parser work.
- Add a Python peripheral class to vjtag/models.py and register it in PLUGINS. The constructor receives a signal-to-pad dictionary. The update method receives resolved host levels and returns driven pad levels. All peripherals sample the same first pass. No iterative feedback. Add protocol drivers to runner.py and verify deliberately wrong addresses and disconnected pins.
- Fault strings use open:REF.PAD, low:NET, high:NET or bridge:NET1:NET2. Colons in identifiers are unsupported. Floating inputs default to zero with optional per-pad pulls. A bridge merges nets. Conflicting drives resolve low and record contention. Stuck values override net levels.
- Chain.tick consumes one TMS and TDI bit per clock. Capture, shift and update run on the current state before transition. The high-level scans enter and leave Idle. The last TAP shifts out first. Unknown opcodes select bypass. The model has no timing delays or asynchronous reset input.
- The SVF subset accepts STATE RESET IDLE and explicit SIR/SDR commands with hex TDI, optional TDO and optional MASK on each comparison. Each scan ends in Idle. No sticky fields, padding, frequency or RUNTEST. Replay checks only supplied compares and board errors. Use trusted local inputs.
