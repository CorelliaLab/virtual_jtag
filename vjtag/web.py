"""Loopback UI. Only bundled profiles and enumerated faults are accepted."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from .runner import read_spec, run, campaign

ROOT = Path(__file__).resolve().parent.parent
PROFILES = {name: read_spec(ROOT/'examples'/(name+'.json')) for name in ('atlas','orbit144','orbit256')}
CHOICES = {'atlas': {'Healthy board':'', 'Open MISO':'open:U1.27', 'Open MOSI':'open:U2.35',
                     'Open SCK':'open:U2.33', 'Open CS':'open:U2.32', 'Open INT':'open:U1.22',
                     'Open TDI':'open:J3.5', 'CS stuck low':'low:ETH_CS','MOSI + SCK short':'bridge:MOSI:SCK'}}
for name in ('orbit144','orbit256'):
    a,b = PROFILES[name]['paths'][:2]
    pins = PROFILES[name]['pins']
    CHOICES[name] = {'Healthy board':'','Open '+a[1]:'open:'+a[1],
                     'Short first pair':'bridge:'+pins[a[0]]+':'+pins[b[0]],
                     'Stuck high':'high:'+pins[b[0]]}


def page(static=False):
    data = {}
    for name, choices in CHOICES.items():
        data[name] = {label: run(PROFILES[name], fault)[0] if static else None
                      for label, fault in choices.items()}
    payload = dict(cases=data, coverage=campaign(PROFILES['atlas']), static=static)
    return Path(__file__).with_name('index.html').read_text(encoding='utf8').replace(
        '/*PAYLOAD*/null', json.dumps(payload).replace('<', r'\u003c'))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == '/':
            body = self.server.page
            kind = 'text/html'
        elif url.path == '/run':
            q = parse_qs(url.query)
            try:
                name = q['board'][0]
                fault = CHOICES[name][q['case'][0]]
            except KeyError:
                self.send_error(400)
                return
            body = json.dumps(run(PROFILES[name], fault)[0])
            kind = 'application/json'
        else:
            self.send_error(404)
            return
        data = body.encode()
        self.send_response(200)
        self.send_header('Content-Type', kind+'; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)


def serve(port):
    with ThreadingHTTPServer(('127.0.0.1', port), Handler) as server:
        server.page = page()
        print(f'Open http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()
