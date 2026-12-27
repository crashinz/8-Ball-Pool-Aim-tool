// Read-only lifecycle, pinned build 4.4.3_8602f. CCNode.isRunning (34487)
// reads this byte; onEnter (34540) sets it and onExit (34537) clears it.
// GameManager.onExit (75085) invokes its superclass exit. The manager/table
// link can remain intact in the lobby, so retained pointers are not enough.
export function readSceneState(engine) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),o=p=>u(u(p));
    const ptr=p=>Number.isInteger(p)&&p>0&&p%4===0&&p+4096<=v.byteLength;
    const manager=u(270408),table=o(20971740),rules=o(20971480),running=o(24862444);
    if(!ptr(engine)||!ptr(manager)||![table,rules,running].every(n=>n>=0&&n<=4096)||
       table%4||rules%4||table-rules!==4||u(manager+table)!==engine)return 'unknown';
    const a=v.getUint8(manager+running),b=v.getUint8(engine+running);
    if(a===0&&b===0)return 'exited';
    if(a===1&&b===1)return 'running';
    return 'unknown';
  }catch{return 'unknown';}
}
