const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const load=name=>fs.readFileSync(__dirname+'/'+name+'.js','utf8');
const {fixtures, simulate}=vm.runInNewContext(load('fixtures')+load('engine')+';({fixtures, simulate})');
for (const [name,board] of Object.entries(fixtures)){
 const r=simulate(board);
 assert.equal(r.errors.length,0);
 assert.equal(r.clocks,{atlas:1179,orbit144:9808,orbit256:17200}[name]);
 if(name==='atlas'){
  assert.equal(r.version,'0x04');
  assert.equal(simulate(board,'open:U1.27').version,'0x00');
  assert(simulate(board,'open:J3.5').blocked);
  assert.equal(simulate(board,'low:ETH_CS').errors.length,0);
 } else assert.equal(simulate(board,'open:J1.1').failed.length,1);
 console.log(name, r.clocks, 'TCK • OK');
}
if (process.argv.includes('--full')) for (const [name,board] of Object.entries(fixtures)){
 const pins=board.spec.pins,nets=[...new Set(Object.values(pins))].sort();
 const cases=[...Object.keys(pins).map(p=>'open:'+p),...nets.flatMap(n=>['low:'+n,'high:'+n]),
  ...nets.slice(1).map((n,i)=>'bridge:'+nets[i]+':'+n)];
 const report=JSON.parse(fs.readFileSync(__dirname+'/../reports/'+name+'.json'));
 assert.equal(cases.length,report.injected);
 assert.deepEqual(cases.filter(f=>!simulate(board,f).errors.length).sort(),report.undetected.sort());
 console.log(name, cases.length, 'faults match Python report');
}
