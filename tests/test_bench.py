import tempfile
import unittest
from pathlib import Path
from vjtag.runner import run, read_spec, campaign
from vjtag.importer import load
from vjtag.formats import bsdl
from vjtag.tap import NEXT, Chain
from vjtag.models import W5500

BASE = Path(__file__).resolve().parents[1]/'examples'


class Bench(unittest.TestCase):
    def setUp(self):
        self.s = read_spec(BASE/'atlas.json')

    def test_reset(self):
        self.assertEqual(len(NEXT), 16)
        for state in NEXT:
            for _ in range(5):
                state = NEXT[state][1]
            self.assertEqual(state, 'RESET')

    def test_pause_resume(self):
        c = Chain(self.s['chain'])
        for b in [1,0,0]:
            c.tick(b)
        out = [c.tick(int(i == 7)) for i in range(8)]
        for b in [0,0,1,0]:
            c.tick(b)
        out += [c.tick(int(i == 23)) for i in range(24)]
        self.assertEqual(sum(v << i for i,v in enumerate(out)), 0x12345679)

    def test_preload(self):
        c = Chain(self.s['chain'], lambda d:d)
        self.assertEqual(c.select('SAMPLE'), 1)
        c.scan('DR', 6, 17)
        self.assertEqual(c.levels, {})
        c.select('EXTEST')
        self.assertEqual(c.levels['U1.25'], 1)
        self.assertEqual(c.scan('DR', 6, 0), 17)
        self.assertEqual(c.levels['U1.25'], 0)

    def test_version(self):
        r, vectors = run(self.s)
        self.assertTrue(r['passed'])
        self.assertEqual(r['version'], '0x04')
        self.assertEqual(len(r['trace']), 32)
        self.assertEqual(vectors, (BASE/'version.svf').read_text())
        self.assertTrue(run(self.s, svf=vectors)[0]['passed'])
        self.assertFalse(run(self.s, 'open:U1.27', vectors)[0]['passed'])

    def test_wrong_address(self):
        part = W5500({k:k for k in ('cs','clk','mosi','miso','int','reset')})
        for word in [0x00380000, 0x00390400, 0x00390000]:
            bits = ''
            for i in range(32):
                for clk in (0,1):
                    d = dict(clk=clk, cs=0, reset=1, mosi=(word >> (31-i)) & 1)
                    result = part.update(d)
                bits += str(result['miso'])
            self.assertEqual(int(bits, 2), 4 if word == 0x00390000 else 0)
            part.update(dict(d, cs=1, clk=0))

    def test_faults(self):
        for fault in ['open:U2.32','open:U2.33','open:U2.34','open:U2.35',
                      'open:U2.36','open:U2.37','open:J3.5','bridge:MOSI:SCK','high:MISO']:
            self.assertFalse(run(self.s, fault)[0]['passed'], fault)
        self.assertIn('low:ETH_CS', campaign(self.s)['undetected'])

    def test_orbit(self):
        for count in (144,256):
            s = read_spec(BASE/f'orbit{count}.json')
            r, v = run(s)
            self.assertEqual(r['idcodes'], ['0x12340003','0x12340001'])
            self.assertTrue(r['passed'])
            self.assertEqual(r['paths'], count)
            self.assertTrue(run(s, svf=v)[0]['passed'])
            a,b = [p[1] for p in s['paths'][:2]]
            self.assertEqual(run(s,'open:'+a)[0]['failed_paths'], 1)
            d = s['pins']
            d[a], d[b] = d[b], d[a]
            self.assertEqual(run(s)[0]['failed_paths'], 2)

    def test_reject(self):
        with self.assertRaises(ValueError):
            run(self.s, 'open:unknown')
        with self.assertRaises(ValueError):
            run(self.s, svf='RUNTEST 10 TCK;')
        with self.assertRaises(ValueError):
            bsdl((BASE/'atlas.bsdl').read_text().replace('output2','output3'), self.s['host'])

    def test_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'board'
            for text in ['(kicad_pcb (footprint "x" (property "Reference" "U1")(pad "1" smd (net "A"))))',
                         '(kicad_pcb (net 1 "A")(module x (fp_text reference U1)(pad 1 smd (net 1 "A"))))',
                         '<export><nets><net name="A"><node ref="U1" pin="1"/></net></nets></export>']:
                p.write_text(text)
                self.assertEqual(load(p), {'U1.1':'A'})
