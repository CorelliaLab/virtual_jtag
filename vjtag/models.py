"""Peripherals receive pin levels, never expected test results."""


class W5500:
    def __init__(self, pins):
        self.pins = pins
        self.prev = 0
        self.bits = []
        self.trace = []

    def update(self, levels):
        p = self.pins
        cs, clk, data, reset = [levels[p[k]] for k in ('cs','clk','mosi','reset')]
        if cs or not reset:
            self.bits.clear()
        i = len(self.bits)
        # Only a common-block VDM read of VERSIONR has a defined response.
        header = sum(b << (23-j) for j, b in enumerate(self.bits[:24]))
        reply = 4 if header == 0x003900 else 0
        out = (reply >> (31-i)) & 1 if 24 <= i < 32 else 0
        if not cs and reset and clk and not self.prev:
            self.bits.append(data)
            self.trace.append([i, data, out])
        self.prev = clk
        drives = {p['int']: 1}
        if not cs and reset:
            drives[p['miso']] = out
        return drives


PLUGINS = {'w5500': W5500}


class Board:
    def __init__(self, spec, fault=''):
        self.pins = spec['pins'].copy()
        self.pulls = spec.get('pulls', {})
        self.parts = [PLUGINS[m['type']](m['pins']) for m in spec.get('parts', [])]
        self.stuck = {}
        self.conflicts = set()
        if fault:
            kind, *args = fault.split(':')
            if kind == 'open' and len(args) == 1 and args[0] in self.pins:
                self.pins[args[0]] = None
            elif kind == 'bridge' and len(args) == 2 and args[0] != args[1] and all(
                    n in self.pins.values() for n in args):
                self.pins = {p: args[0] if n == args[1] else n for p,n in self.pins.items()}
            elif kind in ('low','high') and len(args) == 1 and args[0] in self.pins.values():
                self.stuck[args[0]] = int(kind == 'high')
            else:
                raise ValueError(f'invalid fault {fault}')

    def resolve(self, drives):
        nets = {}
        for pin, bit in drives.items():
            net = self.pins[pin]
            if net is None:
                continue
            if nets.setdefault(net, bit) != bit:
                self.conflicts.add(net)
                nets[net] = 0
        nets.update(self.stuck)
        return {p: nets.get(n, self.pulls.get(p, 0)) for p,n in self.pins.items()}

    def settle(self, drives):
        levels = self.resolve(drives)
        outputs = drives.copy()
        for part in self.parts:
            outputs.update(part.update(levels))
        return self.resolve(outputs) if self.parts else levels
