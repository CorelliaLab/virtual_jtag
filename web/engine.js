// Scan-level execution of the bundled Python-generated vectors.
// Inputs and outputs are integer bits. Captures precede updates.
function simulate({spec, vectors}, fault = '') {
  const pins = {...spec.pins}, [mode, a, b] = fault.split(':');
  const stuck = {}, conflicts = new Set(), errors = [], trace = [], scans = [];
  if (mode === 'open') pins[a] = null;
  if (mode === 'bridge') for (const p in pins) if (pins[p] === b) pins[p] = a;
  if (mode === 'low' || mode === 'high') stuck[a] = Number(mode === 'high');
  const result = {fault, errors, trace, scans, clocks:6, failed:[], version:null};
  for (const [x,y] of spec.links || []) {
    const n = pins[x];
    if (!n || n !== pins[y] || n in stuck || Object.values(pins).filter(v=>v===n).length !== 2)
      errors.push('Broken JTAG path '+x+' → '+y);
  }
  if (errors.length) return {...result, blocked:true};
  const cells = spec.chain.slice().reverse().flatMap(t=>t.cells);
  const taps = spec.chain.slice().reverse();
  const inputPaths = new Map((spec.paths || []).map(([x,y])=>[y, x+' → '+y]));
  const failed = new Set();
  const bits = cells.map((_,i)=>1n<<BigInt(i));
  let latch=0n, instruction='IDCODE', previous=0, received=[], version=0;
  const levels = {};
  function settle() {
    const nets = {};
    function drive(pin, value) {
      const n = pins[pin];
      if (!n) return;
      if (n in nets && nets[n] !== value) { conflicts.add(n); nets[n]=0; }
      else nets[n]=value;
    }
    function read(p) {
      const n=pins[p];
      return stuck[n] ?? nets[n] ?? spec.pulls?.[p] ?? 0;
    }
    if (instruction==='EXTEST') cells.forEach(([kind,p],i)=>{
      if (kind==='out') drive(p, Number(Boolean(latch & bits[i])));
    });
    if (spec.test==='version') {
      const p=spec.parts[0].pins;
      const cs=read(p.cs), clk=read(p.clk), reset=read(p.reset), data=read(p.mosi);
      if (cs || !reset) received=[];
      const i=received.length;
      const match=received.slice(0,24).join('')==='000000000011100100000000';
      const out=Number(match && i===29);
      if (!cs && reset) {
        drive(p.miso,out);
        if (clk && !previous) {received.push(data);trace.push([i,data,out,read(spec.host.MISO)]);}
      }
      drive(p.int,1);
      previous=clk;
    }
    for (const p in pins) levels[p]=read(p);
  }
  settle();
  for (const line of vectors.trim().split('\n').slice(1)) {
    const match=/^S(IR|DR) (\d+) TDI \(([\dA-F]+)\)(?: TDO \(([\dA-F]+)\) MASK \(([\dA-F]+)\))?;$/.exec(line);
    if (!match) throw Error('Unexpected vector '+line);
    const [,reg,width,tdi,want,mask]=match;
    const value=BigInt('0x'+tdi);
    let out=0n, offset=0n;
    result.clocks+=Number(width)+(reg==='IR'?6:5);
    const action=reg==='IR'?'Select':instruction;
    if (reg==='IR') {
      for (const tap of taps) {out|=1n<<offset;offset+=BigInt(tap.ir);}
      instruction=Object.keys(taps[0].ops).find(k=>taps[0].ops[k]===Number(value & ((1n<<BigInt(taps[0].ir))-1n)));
    } else if (instruction==='IDCODE') {
      for (const tap of taps) {out|=BigInt(tap.id)<<offset;offset+=32n;}
    } else if (instruction==='BYPASS') {
      out=(value<<BigInt(taps.length)) & ((1n<<BigInt(width))-1n);
    } else {
      cells.forEach(([,p],i)=>{if(levels[p]) out|=bits[i];});
      latch=value;
      if (spec.test==='version' && mask==='8') version=version*2+Number(Boolean(out&8n));
    }
    const diff=want ? (out^BigInt('0x'+want)) & BigInt('0x'+mask) : 0n;
    if (diff) {
      if (spec.test==='links') cells.forEach(([,p],i)=>{if ((diff&bits[i]) && inputPaths.has(p)) failed.add(inputPaths.get(p));});
      else if (mask==='20') errors.push('INT_N idle low');
      else if (mask!=='8') errors.push(action+' mismatch');
    }
    scans.push({action,reg,width,tdi,tdo:out.toString(16).toUpperCase(),want,mask,mismatch:!!diff});
    settle();
  }
  if (spec.test==='version') {
    result.version='0x'+version.toString(16).toUpperCase().padStart(2,'0');
    if (version!==4) errors.push('Expected 0x04, captured '+result.version);
  }
  result.failed=[...failed];
  errors.push(...failed,...[...conflicts].map(n=>'Contention on '+n));
  return result;
}
