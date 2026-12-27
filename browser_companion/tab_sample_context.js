// Bind in-memory controller samples to the same authenticated reader context
// used by the native host. Never substitute receipt time for capture time.
import {BUILD} from './adapter.js';
export function inputSnapshot(session,at,balls,controls,sceneStatus) {
  const stationary=Array.isArray(balls)&&balls.length===16&&balls.every(b=>
    b.state===4||(b.state===1&&Array.isArray(b.velocity)&&b.velocity.length===2&&
      b.velocity.every(v=>v===0)&&Array.isArray(b.angular)&&b.angular.length===3&&b.angular.every(v=>v===0)));
  return {session,build:BUILD,at,status:stationary?'stationary':'moving',balls,controls,sceneStatus};
}
