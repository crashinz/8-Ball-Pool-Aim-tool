// Read-only owned-cue lookup for the pinned 4.4.3_8602f build. Function 44494
// stores UserInfo's explicit selection; 527/710 find IOwnedCuesService, and
// 5208/576 find its stat variant. Missing/default selections remain unknown.
export function readSelectedCue() {
  const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),i=p=>v.getInt32(p,true);
  try {
    const user=u(902932);
    if(!user)return {status:'missing-user'};
    const id=i(user+u(u(23772912)));
    if(id<0)return {status:'default-selection'};
    if(id>10000000)return {status:'invalid-selection'};
    if(!(v.getUint8(822788)&1))return {status:'missing-services',id};
    // std::map<type_index,...> is ordered by the type's name pointer.
    const key=u(1394096+4);let node=u(822776+4),service=0;
    for(let n=0;node&&n<128;n++) {
      const type=u(node+16),name=u(type+4);
      if(name===key){if(type===1394096)service=u(node+20);break;}
      node=u(node+(name<key?4:0));
    }
    if(!service||u(service)!==1393912)return {status:'unsupported-owned-service',id};
    node=u(service+8);
    for(let n=0;node&&n<128;n++) {
      const found=i(node+16);
      if(found===id) {
        const variant=node+20;
        if(i(variant+28)===i(1375724))return {status:'missing-owned-stats',id};
        const [force,spin,aim,time]=[0,4,8,12].map(off=>i(variant+off));
        if(![force,spin,aim,time].every(x=>x>=0&&x<=13))return {status:'invalid-owned-stats',id};
        return {status:'owned-stats',id,force,spin,aim,time};
      }
      node=u(node+(found<id?4:0));
    }
    return {status:'missing-owned-cue',id};
  }catch{return {status:'unreadable-owned-cue'};}
}
