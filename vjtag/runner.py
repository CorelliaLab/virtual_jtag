import json
from pathlib import Path
from .formats import bsdl, replay
from .importer import load
from .models import Board
from .tap import Chain


def read_spec(path, pcb=None):
    path = Path(path)
    spec = json.loads(path.read_text(encoding='utf8'))
    for i, model in enumerate(spec['chain']):
        if 'bsdl' in model:
            spec['chain'][i] = bsdl((path.parent/model['bsdl']).read_text(), model['ports'])
    if pcb:
        actual = load(pcb)
        missing = set(spec['pins']) - actual.keys()
        if missing:
            raise ValueError('missing pads '+', '.join(sorted(missing)))
        spec['pins'] = {p: actual[p] for p in spec['pins']}
    return spec


def link_test(chain, paths, errors):
    cells = chain.cells()
    n = len(cells)
    outs = [cells.index(['out', a]) for a,b in paths]
    ins = [cells.index(['in', b]) for a,b in paths]
    if not paths or len(set(ins)) != len(paths) or len(set(outs)) != len(paths):
        raise ValueError('require distinct point-to-point paths')
    chain.select('SAMPLE')
    chain.scan('DR', n, 0)
    chain.select('EXTEST')
    mask = sum(1 << j for j in ins)
    bad = set()
    count = 0
    # Unique binary address per wire plus complement detects swaps and stuck lines.
    for shift in range(max(1, (len(paths)-1).bit_length())):
        for invert in (0, 1):
            active = [i for i in range(len(paths)) if ((i >> shift) & 1) ^ invert]
            drive = sum(1 << outs[i] for i in active)
            expected = sum(1 << ins[i] for i in active)
            chain.scan('DR', n, drive)
            diff = chain.scan('DR', n, drive, expected, mask) ^ expected
            bad.update(i for i,j in enumerate(ins) if diff & (1 << j))
            count += 1
    errors.extend(' → '.join(paths[i]) for i in sorted(bad))
    return dict(paths=len(paths), failed_paths=len(bad), patterns=count)


def version_test(chain, host, errors):
    cells = chain.cells()
    n = len(cells)

    def bit(name, kind='out'):
        return 1 << cells.index([kind, host[name]])

    cs, clk, mosi, reset = map(bit, ['CS','CLK','MOSI','RESET_N'])
    miso, irq = bit('MISO','in'), bit('INT_N','in')
    idle = cs | reset
    chain.select('SAMPLE')
    chain.scan('DR', n, idle)
    chain.select('EXTEST')
    if not chain.scan('DR', n, reset, irq, irq) & irq:
        errors.append('INT_N idle low')
    value = 0
    for i in range(32):
        low = reset | (mosi if (0x00390000 >> (31-i)) & 1 else 0)
        chain.scan('DR', n, low)
        chain.scan('DR', n, low | clk)
        # Capture the preceding high phase before committing the falling edge.
        if i >= 24:
            expected = miso if (4 >> (31-i)) & 1 else 0
            sample = chain.scan('DR', n, low, expected, miso)
            value = (value << 1) | int(bool(sample & miso))
        else:
            chain.scan('DR', n, low)
    chain.scan('DR', n, idle)
    if value != 4:
        errors.append(f'VERSIONR expected 0x04, captured 0x{value:02X}')
    return dict(version=f'0x{value:02X}', expected='0x04')


def run(spec, fault='', svf=None):
    board = Board(spec, fault)
    errors = []
    for a,b in spec.get('links', []):
        net = board.pins[a]
        if net is None or net != board.pins[b] or net in board.stuck or list(board.pins.values()).count(net) != 2:
            errors.append(f'JTAG path {a} → {b}')
    report = dict(name=spec['name'], fault=fault, errors=errors, scope='virtual digital model',
                  pads=len(board.pins), nets=len(set(spec['pins'].values())))
    chain = Chain(spec['chain'], board.settle)
    if errors:
        report['skipped'] = 'JTAG connectivity failed'
    elif svf is not None:
        errors.extend(replay(chain, svf))
    else:
        n = len(chain.taps)
        ident = 0
        for tap in chain.taps:
            ident = (ident << 32) | tap.ident
        got = chain.scan('DR', 32*n, 0, ident)
        report['idcodes'] = [f'0x{(got >> (32*i)) & 0xffffffff:08X}' for i in range(n)]
        if got != ident:
            errors.append('IDCODE')
        chain.select('BYPASS')
        if chain.scan('DR', n+1, 1, 1 << n) != 1 << n:
            errors.append('BYPASS')
        if spec['test'] == 'version':
            report.update(version_test(chain, spec['host'], errors))
        elif spec['test'] == 'links':
            report.update(link_test(chain, spec['paths'], errors))
        else:
            raise ValueError('unknown test plan')
        chain.select('BYPASS')
    for part in board.parts:
        if hasattr(part, 'trace'):
            report['trace'] = part.trace
    errors.extend('contention '+net for net in sorted(board.conflicts))
    report.update(passed=not errors, clocks=chain.clocks, scans=sum(
        s.startswith(('SIR','SDR')) for s in chain.log))
    return report, '\n'.join(chain.log)+'\n'


def campaign(spec):
    baseline = run(spec)[0]
    if not baseline['passed']:
        raise ValueError('baseline must pass before fault injection')
    faults = ['open:'+p for p in spec['pins']]
    nets = sorted(set(spec['pins'].values()))
    faults += [mode+':'+n for n in nets for mode in ('low','high')]
    faults += ['bridge:'+a+':'+b for a,b in zip(nets,nets[1:])]
    missed = []
    for fault in faults:
        if run(spec, fault)[0]['passed']:
            missed.append(fault)
    return dict(name=spec['name'], injected=len(faults), detected=len(faults)-len(missed),
                undetected=missed, scope='one open per pad, stuck 0/1 per net, adjacent sorted net pairs only')
