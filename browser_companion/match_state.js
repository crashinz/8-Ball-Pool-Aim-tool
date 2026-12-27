// Read-only nomination feedback, pinned build 4.4.3_8602f.
// GameManager.nominatePocket:fromLoading: (74833) calls setter 3052 on
// its rule object. That setter writes +132 only for rule kinds 1 through 4.
// This is feedback only: it does not nominate a pocket or authorize a shot.
export function readMatchState(engine,cue) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),i=p=>v.getInt32(p,true),o=p=>u(u(p));
    const ptr=p=>Number.isInteger(p)&&p>0&&p%4===0&&p+136<=v.byteLength;
    if(!ptr(engine)||!ptr(cue))return {status:'missing-table-context'};
    const manager=u(270408),table=o(20971740),rules=o(20971480),cueTable=o(24174600);
    if(!ptr(manager)||![table,rules,cueTable].every(n=>n%4===0&&n>=0&&n<=4096)||table-rules!==4)
      return {status:'unsupported-match-layout'};
    if(u(manager+table)!==engine||u(cue+cueTable)!==engine)return {status:'different-table'};
    const rule=u(manager+rules);
    if(!ptr(rule))return {status:'missing-rules'};
    // 47845/47846 look up these RTTI keys in the rule registry. Inspect the
    // same bounded tree and concrete vtables; never invoke game functions.
    const lookup=key=>{
      let node=u(rule+12),found=0;const seen=new Set(),name=u(key+4);
      while(node){
        if(!ptr(node)||seen.has(node)||seen.size>=64)throw Error('invalid-rule-tree');
        seen.add(node);const type=u(node+16);
        if(!ptr(type))throw Error('invalid-rule-key');
        const n=u(type+4);
        if(n===name){found=u(node+20);break;}
        node=u(node+(n<name?4:0));
      }
      if(found&&(!ptr(found)||u(found+4)!==rule))throw Error('different-rule-owner');
      return found;
    };
    let pocketRules={status:'unreadable-pocket-rules'};
    try {
      const all=lookup(1940688),eight=lookup(1934932);
      const vtable=all?u(all):0;
      if(!all||![1940708,1951556].includes(vtable)||
         (eight&&u(eight)!==1934952))throw Error('unsupported-pocket-rule');
      pocketRules={status:'observed-pocket-rules',regular:vtable===1940708,
        eight:!!eight,source:'authenticated-rule-registry'};
    }catch{}
    const kind=i(rule+40),nominatedPocket=i(rule+132);
    if(kind<1||kind>4||nominatedPocket< -1||nominatedPocket>5)
      return {status:'unsupported-nomination-state',ruleKind:kind,nominatedPocket,diagnosticOnly:true,pocketRules};
    return {status:'observed-match-state',ruleKind:kind,nominatedPocket,pocketRules};
  }catch{return {status:'unreadable-match-state'};}
}
