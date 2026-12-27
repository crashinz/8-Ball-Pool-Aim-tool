// Observation only, pinned build 4.4.3_8602f. No game calls or memory writes.
// GameManager.isPlayerTurn (12983) and isOpponentTurn (74793) compare
// StateManager.getCurrentStateId (36734) with 4 and 7 respectively.
// StateManager.init (36739) creates NSMutableArray; arrayWithCapacity:
// (26611 -> 9524) creates NSMutableArray_concrete, whose lastObject (26636)
// reads _count and _objects. State.stateId (36778) supplies the final value.
// This reading does NOT authorize input until validated against live turns.
export function readTurnState(engine) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),o=p=>u(u(p));
    const ptr=(p,size=4096)=>Number.isInteger(p)&&p>0&&p%4===0&&p+size<=v.byteLength;
    const offsets=[20971740,20971480,20971308,24591920,25880236,25880244,24591208].map(o);
    if(!offsets.every(n=>n>=0&&n<=4096&&n%4===0))return {status:'unsupported-turn-layout',diagnosticOnly:true};
    const [table,rules,fsm,stackOffset,countOffset,objectsOffset,stateOffset]=offsets;
    if(table-rules!==4||fsm-table!==60||objectsOffset-countOffset!==8)
      return {status:'unsupported-turn-layout',diagnosticOnly:true};
    const manager=u(270408);
    if(!ptr(engine)||!ptr(manager)||u(manager+table)!==engine)
      return {status:'different-turn-table',diagnosticOnly:true};
    const machine=u(manager+fsm);
    if(!ptr(machine))return {status:'missing-turn-machine',diagnosticOnly:true};
    const stack=u(machine+stackOffset);
    if(!ptr(stack))return {status:'missing-turn-stack',diagnosticOnly:true};
    const count=u(stack+countOffset),objects=u(stack+objectsOffset);
    if(count<1||count>32||!ptr(objects,count*4))return {status:'unsupported-turn-stack',diagnosticOnly:true};
    const state=u(objects+(count-1)*4);
    if(!ptr(state))return {status:'missing-turn-state',diagnosticOnly:true};
    const stateId=v.getInt32(state+stateOffset,true);
    if(stateId<0||stateId>64)return {status:'unsupported-turn-state',diagnosticOnly:true};
    return {status:'observed-turn-state',diagnosticOnly:true,stateId,
      role:stateId===4?'local':stateId===7?'opponent':null,stackDepth:count,source:'game-state-stack'};
  }catch{return {status:'unreadable-turn-state',diagnosticOnly:true};}
}
