import {validPlacement} from './tab_placement_request.js';
import {validPocket} from './tab_pocket_request.js';
// Semantic local diagnostic requests only; never accept CDP methods or code.
import {validMatch} from './tab_online_policy.js';
import {validMenu} from './tab_menu_request.js';
import {validShot} from './tab_shot_request.js';
export function validProbeRequest(value,session,now=Date.now()/1000) {
  return !!(value && Object.keys(value).sort().join(',')===(value.action==='place-cue'?'action,expires,id,issued,placement,session':value.action==='nominate-pocket'?'action,expires,id,issued,pocket,session':value.action==='city-menu'?'action,expires,id,issued,menu,session':value.action==='match-shot'?'action,expires,id,issued,match,session,shot':('action,expires,id,issued,session'+(value.action==='practice-shot'?',shot':''))) &&
    ['probe-tab-input','probe-pull-cancel','practice-break','practice-shot','match-shot','city-menu','nominate-pocket','place-cue'].includes(value.action) && value.session===session &&
    (!['practice-shot','match-shot'].includes(value.action)||validShot(value.shot)) &&
    (value.action!=='match-shot'||validMatch(value.match)) &&
    (value.action!=='city-menu'||(validMenu(value.menu)&&value.expires-value.issued<=3)) &&
    (value.action!=='nominate-pocket'||(validPocket(value.pocket)&&value.expires-value.issued<=1.5)) &&
    (value.action!=='place-cue'||(validPlacement(value.placement)&&value.expires-value.issued<=1.5)) &&
    typeof value.id==='string' && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value.id) &&
    Number.isFinite(value.issued) && Number.isFinite(value.expires) &&
    value.issued<=now && now<value.expires && value.expires-value.issued>0 &&
    value.expires-value.issued<=30);
}
