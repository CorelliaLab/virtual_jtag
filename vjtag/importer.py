"""Logical pad connectivity only. Coordinates, traces and zones are ignored."""
import json
import re
from pathlib import Path
from xml.etree import ElementTree


def parse(source):
    stack = [[]]
    for token in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+', source):
        if token == '(':
            stack.append([])
        elif token == ')':
            if len(stack) < 2:
                raise ValueError('unmatched closing parenthesis')
            group = stack.pop()
            stack[-1].append(group)
        else:
            stack[-1].append(json.loads(token) if token.startswith('"') else token)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError('expected one complete S-expression')
    return stack[0][0]


def children(group, key):
    return (v for v in group if isinstance(v, list) and v and v[0] == key)


def load(path):
    source = Path(path).read_text(encoding='utf-8-sig')
    pins = {}

    def add(ref, pin, net):
        if not ref or not pin or not net:
            return
        name = f'{ref}.{pin}'
        if pins.setdefault(name, net) != net:
            raise ValueError(f'conflicting assignments for {name}')

    if source.lstrip().startswith('<'):
        for net in ElementTree.fromstring(source).findall('./nets/net'):
            for node in net.findall('node'):
                add(node.get('ref'), node.get('pin'), net.get('name'))
    else:
        root = parse(source)
        if root[0] != 'kicad_pcb':
            raise ValueError('expected KiCad PCB or XML netlist')
        names = {n[1]: n[2] for n in children(root, 'net') if len(n) == 3}
        for fp in [*children(root, 'footprint'), *children(root, 'module')]:
            ref = next((p[2] for k in ('property', 'fp_text') for p in children(fp, k)
                        if p[1].lower() == 'reference'), None)
            for pad in children(fp, 'pad'):
                for net in children(pad, 'net'):
                    add(ref, pad[1], net[-1] if len(net) == 3 else names.get(net[1], net[1]))
    if not pins:
        raise ValueError('no connected pads found')
    return pins
