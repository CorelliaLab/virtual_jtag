import argparse
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError

from .importer import load
from .runner import read_spec, run, campaign


def main():
    parser = argparse.ArgumentParser(description='CorelliaLab virtual JTAG • offline simulation only')
    commands = parser.add_subparsers(dest='cmd', required=True)
    commands.add_parser('import', help='extract logical pin map').add_argument('pcb')
    commands.add_parser('serve', help='start loopback dashboard').add_argument('--port', type=int, default=8765)
    for name in ['run','campaign']:
        sub = commands.add_parser(name)
        sub.add_argument('spec')
        sub.add_argument('--pcb', help='replace pad assignments from KiCad PCB or XML')
        if name == 'run':
            sub.add_argument('--fault', default='')
            sub.add_argument('--svf', type=Path, help='replay explicit vectors instead of test plan')
            sub.add_argument('--export', type=Path, help='save simulated vectors')
    args = parser.parse_args()
    try:
        if args.cmd == 'serve':
            from .web import serve
            serve(args.port)
            return 0
        if args.cmd == 'import':
            result = load(args.pcb)
        else:
            spec = read_spec(args.spec, args.pcb)
            if args.cmd == 'campaign':
                result = campaign(spec)
            else:
                result, vectors = run(spec, args.fault, args.svf.read_text() if args.svf else None)
                if args.export:
                    args.export.write_text(vectors)
        print(json.dumps(result, indent=2))
        return int(result.get('passed') is False)
    except (ValueError, KeyError, IndexError, TypeError, OSError, ParseError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
