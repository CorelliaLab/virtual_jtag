"""One tick advances one TCK. Shift out bit zero first."""
NEXT = {
    'RESET': ('IDLE', 'RESET'), 'IDLE': ('IDLE', 'SELECT_DR'),
    'SELECT_DR': ('CAPTURE_DR', 'SELECT_IR'), 'SELECT_IR': ('CAPTURE_IR', 'RESET'),
}
for reg in ('IR', 'DR'):
    for state, low, high in [('CAPTURE','SHIFT','EXIT1'), ('SHIFT','SHIFT','EXIT1'),
                             ('EXIT1','PAUSE','UPDATE'), ('PAUSE','PAUSE','EXIT2'),
                             ('EXIT2','SHIFT','UPDATE')]:
        NEXT[state+'_'+reg] = (low+'_'+reg, high+'_'+reg)
    NEXT['UPDATE_'+reg] = ('IDLE', 'SELECT_DR')


class Tap:
    def __init__(self, model):
        self.cells = model['cells']
        self.width = model['ir']
        self.ops = model['ops']
        self.ident = int(model['id'], 0)
        if not (2 <= self.width <= 32 and 0 < self.ident < 2**32 and self.ident & 1
                and self.ops['BYPASS'] == (1 << self.width)-1
                and len({self.ops[x] for x in ('BYPASS','IDCODE','SAMPLE','EXTEST')}) == 4
                and all(0 <= v < 1 << self.width for v in self.ops.values())
                and self.cells and all(c[0] in ('in','out','internal') for c in self.cells)):
            raise ValueError('invalid scan model')
        self.reset()

    def reset(self):
        self.instruction = self.ops['IDCODE']
        self.latch = self.shift = 0

    def drives(self):
        if self.instruction == self.ops['EXTEST']:
            for i, (kind, pin) in enumerate(self.cells):
                if kind == 'out':
                    yield pin, (self.latch >> i) & 1

    def tick(self, state, bit, levels):
        if state == 'CAPTURE_IR':
            self.shift, self.size = 1, self.width
        elif state == 'UPDATE_IR':
            self.instruction = self.shift
        elif state == 'CAPTURE_DR':
            if self.instruction == self.ops['IDCODE']:
                self.shift, self.size = self.ident, 32
            elif self.instruction in (self.ops['EXTEST'], self.ops['SAMPLE']):
                self.size = len(self.cells)
                self.shift = sum(levels.get(pin, 0) << i for i, (kind, pin)
                                 in enumerate(self.cells) if kind != 'internal')
            else:
                self.shift, self.size = 0, 1
        elif state == 'UPDATE_DR' and self.instruction in (self.ops['EXTEST'], self.ops['SAMPLE']):
            self.latch = self.shift
        elif state in ('SHIFT_IR','SHIFT_DR'):
            out = self.shift & 1
            self.shift = (self.shift >> 1) | (bit << (self.size-1))
            return out
        return 0


class Chain:
    def __init__(self, models, settle=lambda drives: {}):
        self.taps = [Tap(m) for m in models]  # TDI nearest first
        if not self.taps:
            raise ValueError('missing TAP')
        self.settle = settle
        self.state = 'RESET'
        self.clocks = 0
        self.log = []
        self.reset()

    def tick(self, tms, tdi=0):
        for tap in self.taps:
            tdi = tap.tick(self.state, tdi, self.levels)
        old = self.state
        self.state = NEXT[old][tms]
        if self.state == 'RESET':
            for tap in self.taps:
                tap.reset()
        if old.startswith('UPDATE') or self.state == 'RESET':
            self.levels = self.settle(dict(pair for t in self.taps for pair in t.drives()))
        self.clocks += 1
        return tdi

    def reset(self):
        self.levels = {}
        for bit in (1,1,1,1,1,0):
            self.tick(bit)
        self.log.append('STATE RESET IDLE;')

    def scan(self, reg, n, value, expected=None, mask=None):
        if self.state != 'IDLE' or reg not in ('IR','DR') or not 1 <= n <= 65536:
            raise ValueError('invalid scan state, type or length')
        for v in (value, expected, mask):
            if v is not None and not 0 <= v < 1 << n:
                raise ValueError('vector exceeds declared width')
        for bit in ([1,1,0,0] if reg == 'IR' else [1,0,0]):
            self.tick(bit)
        result = sum(self.tick(int(i == n-1), (value >> i) & 1) << i for i in range(n))
        self.tick(1)
        self.tick(0)
        line = f'S{reg} {n} TDI ({value:X})'
        if expected is not None:
            mask = (1 << n)-1 if mask is None else mask
            line += f' TDO ({expected:X}) MASK ({mask:X})'
        self.log.append(line+';')
        return result

    def select(self, op):
        value = n = 0
        for tap in self.taps:
            value = (value << tap.width) | tap.ops[op]
            n += tap.width
        return self.scan('IR', n, value)

    def cells(self):
        return [cell for tap in reversed(self.taps) for cell in tap.cells]
