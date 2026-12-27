// Diagnostic only. CCNode 34511/34514 and table updateVisuals 45465.
// Reconstruct dirty axis-aligned transforms locally, never call a game getter
// or write its cache. World-unit correspondence still needs pixel validation.
export function readRenderFrame(engine) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),o=p=>u(u(p)),f=p=>v.getFloat32(p,true),F=Math.fround;
    const slots={parent:24862552,dirty:24862512,transform:24862608,position:24862472,
      anchor:24862484,ignoreAnchor:24862504,rotationX:24862456,rotationY:24862460,
      scaleX:24862468,scaleY:24862464,skewX:24862448,skewY:24862452};
    const offsets=Object.fromEntries(Object.entries(slots).map(([k,p])=>[k,o(p)]));
    if(!Object.values(offsets).every(n=>Number.isInteger(n)&&n>=0&&n<=4096)||offsets.parent%4||offsets.transform%4)
      return {status:'unsupported-render-layout',diagnosticOnly:true};
    const finite=values=>values.every(n=>Number.isFinite(n)&&Math.abs(n)<=1e6);
    const add=(a,b)=>F(F(a)+F(b)),mul=(a,b)=>F(F(a)*F(b));
    function chain(start) {
      const seen=new Set(),nodes=[];let node=start,m=[1,0,0,1,0,0],reconstructed=false;
      for(let depth=0;depth<16;depth++) {
        if(!Number.isInteger(node)||node<=0||node%4||node+Math.max(...Object.values(offsets))+24>v.byteLength||seen.has(node))
          return {status:'invalid-render-chain',nodes};
        seen.add(node);
        const position=[f(node+offsets.position),f(node+offsets.position+4)],
          anchor=[f(node+offsets.anchor),f(node+offsets.anchor+4)],
          scale=[f(node+offsets.scaleX),f(node+offsets.scaleY)],
          rotation=[f(node+offsets.rotationX),f(node+offsets.rotationY)],
          skew=[f(node+offsets.skewX),f(node+offsets.skewY)],
          dirty=v.getUint8(node+offsets.dirty),ignoreAnchor=v.getUint8(node+offsets.ignoreAnchor);
        const detail={position,anchor,scale,rotation,skew,dirty,ignoreAnchor};nodes.push(detail);
        if(!finite([...position,...anchor,...scale,...rotation,...skew])||dirty>1||ignoreAnchor>1)
          return {status:'invalid-render-fields',nodes};
        let t;
        if(dirty) {
          if([...rotation,...skew].some(n=>n!==0))return {status:'unsupported-dirty-rotation',nodes};
          reconstructed=true;
          const p=position.map((n,i)=>ignoreAnchor?add(n,anchor[i]):n);
          t=[scale[0],0,0,scale[1],add(p[0],-mul(anchor[0],scale[0])),add(p[1],-mul(anchor[1],scale[1]))];
        } else t=Array.from({length:6},(_,k)=>f(node+offsets.transform+k*4));
        if(!finite(t)||Math.abs(t[0]*t[3]-t[1]*t[2])<1e-10)return {status:'invalid-render-transform',nodes};
        detail.matrix=t;
        // 2689 rounds each multiply/add to f32, including translation.
        m=[add(mul(t[0],m[0]),mul(t[2],m[1])),add(mul(t[1],m[0]),mul(t[3],m[1])),
           add(mul(t[0],m[2]),mul(t[2],m[3])),add(mul(t[1],m[2]),mul(t[3],m[3])),
           add(add(t[4],mul(t[0],m[4])),mul(t[2],m[5])),add(add(mul(t[1],m[4]),mul(t[3],m[5])),t[5])];
        if(!finite(m))return {status:'invalid-render-transform',nodes};
        node=u(node+offsets.parent);
        if(node===0)return {status:reconstructed?'reconstructed-render-transform':'observed-render-transform',matrix:m,depth:depth+1,nodes};
      }
      return {status:'render-chain-too-deep',nodes};
    }
    const result={...chain(engine),diagnosticOnly:true};
    // updateVisuals indexes mBallSprites and mBalls with the same index.
    try {
      const offset=o(23612920);
      if(offset<0||offset>4096||offset%4)throw Error('layout');
      const list=u(engine+offset),count=u(list+4),data=u(list+12);
      if(!list||count!==16||!data||data%4||data+64>v.byteLength)throw Error('list');
      result.sprites=Array.from({length:16},(_,index)=>({index,...chain(u(data+4*index))}));
    }catch{result.spriteStatus='unavailable';}
    return result;
  }catch{return {status:'unreadable-render-transform',diagnosticOnly:true};}
}
