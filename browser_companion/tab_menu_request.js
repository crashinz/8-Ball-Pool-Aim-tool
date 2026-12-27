import {READ_LAYOUT,layoutSample} from './spin_input.js';
import {allowedTab} from './adapter.js';
export const layoutKey=l=>[l.rect,l.size,l.viewport,l.dpr];
export function validMenu(m) {
  if(!m||Object.keys(m).sort().join(',')!=='city,kind,layout,point'||
    !['London','Sydney','Moscow'].includes(m.city)||!['home','left','right','entry','back'].includes(m.kind))return false;
  if(!Array.isArray(m.layout)||m.layout.length!==4)return false;
  const [r,s,v,d]=m.layout;
  const vec=(a,n)=>Array.isArray(a)&&a.length===n&&a.every(x=>Number.isFinite(x)&&Math.abs(x)<16384);
  return d===1&&vec(r,4)&&vec(s,2)&&vec(v,2)&&vec(m.point,2)&&[...r.slice(2),...s,...v].every(x=>x>0)&&
    m.point.every((x,i)=>x>=0&&x<v[i]&&x>r[i]+2&&x<r[i]+r[i+2]-2);
}
export async function cityMenu(api,request) {
  const report={action:'city-menu',steps:[],held:false};
  try {
    if(!validMenu(request.menu)||!api.alive()||api.now()>=request.expires||!allowedTab((await api.tab()).url))throw Error('Expired or invalid city request');
    const raw=await api.send('Runtime.evaluate',{expression:READ_LAYOUT,returnByValue:true});
    const l=layoutSample(raw.result?.value,api.now());
    if(!l||JSON.stringify(layoutKey(l))!==JSON.stringify(request.menu.layout))throw Error('Game layout changed before menu input');
    api.beforePress?.();
    const [x,y]=request.menu.point;
    if(!api.alive()||api.now()>=request.expires)throw Error('City request expired');
    await api.send('Input.dispatchMouseEvent',{type:'mouseMoved',x,y,button:'none',buttons:0});
    if(!api.alive()||api.now()>=request.expires)throw Error('City request cancelled before press');
    api.beforePress?.();
    report.held=true;
    await api.send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});
    report.held=true;
    await api.send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1});
    report.held=false;report.status='menu-clicked';
  }catch(error){report.status='menu-unconfirmed';report.reason=String(error.message);}
  if(report.held) {
    const [x,y]=request.menu.point;
    try {await api.send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1});report.held=false;}catch{}
  }
  report.finished=api.now();api.publish(report);return report;
}
