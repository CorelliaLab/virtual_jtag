"""Strict subsets used by the examples. No VHDL execution."""
import re


def bsdl(source, ports):
    source = re.sub(r'--[^\n]*', '', source.upper())

    def attr(key):
        match = re.search(r'ATTRIBUTE\s+'+key+r'\s+OF\s+\w+\s*:\s*ENTITY\s+IS\s+([^;]+);', source)
        if not match:
            raise ValueError('missing '+key)
        return re.sub(r'["&\s]', '', match[1])

    ops = {}
    for entry in attr('INSTRUCTION_OPCODE').split(','):
        match = re.fullmatch(r'(\w+)\(([01]+)\)', entry)
        if not match or len(match[2]) != int(attr('INSTRUCTION_LENGTH')):
            raise ValueError('require one binary opcode per instruction')
        ops[match[1]] = int(match[2], 2)
    if 'PRELOAD' in ops and ops['PRELOAD'] != ops.get('SAMPLE'):
        raise ValueError('separate PRELOAD not supported')
    cells = [None] * int(attr('BOUNDARY_LENGTH'))
    for entry in re.split(r'(?<=\)),(?=\d)', attr('BOUNDARY_REGISTER')):
        match = re.fullmatch(r'(\d+)\(\w+,([\w*]+),(INPUT|OUTPUT2|INTERNAL),[X01]\)', entry)
        if not match:
            raise ValueError('unsupported boundary entry '+entry)
        i = int(match[1])
        if i >= len(cells) or cells[i]:
            raise ValueError('invalid cell index')
        kind = dict(INPUT='in', OUTPUT2='out', INTERNAL='internal')[match[3]]
        cells[i] = [kind, ports[match[2]] if kind != 'internal' else None]
    ident = attr('IDCODE_REGISTER')
    if None in cells or not re.fullmatch('[01]{32}', ident):
        raise ValueError('require complete cells and binary IDCODE')
    return dict(cells=cells, ir=int(attr('INSTRUCTION_LENGTH')), ops=ops, id=hex(int(ident, 2)))


def replay(chain, source):
    source = re.sub(r'(!|//)[^\n]*', '', source.upper()).strip()
    if not source.endswith(';'):
        raise ValueError('missing SVF terminator')
    failures = []
    for i, cmd in enumerate(source[:-1].split(';'), 1):
        cmd = ' '.join(cmd.split())
        if cmd == 'STATE RESET IDLE':
            chain.reset()
            continue
        match = re.fullmatch(r'S(IR|DR) (\d+) TDI \(([0-9A-F]+)\)(?: TDO \(([0-9A-F]+)\)(?: MASK \(([0-9A-F]+)\))?)?', cmd)
        if not match:
            raise ValueError('unsupported SVF command '+cmd)
        reg, width, data, want, mask = match.groups()
        n = int(width)
        expected = int(want, 16) if want else None
        m = int(mask, 16) if mask else None
        got = chain.scan(reg, n, int(data, 16), expected, m)
        if expected is not None and (got ^ expected) & (m if m is not None else -1):
            failures.append(dict(command=i, expected=hex(expected), actual=hex(got), mask=mask))
    return failures
