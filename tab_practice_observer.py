"""Read practice HUD from the selected Chrome window without activating it."""
import ctypes
import json
import os
import time
from ctypes import wintypes
from pathlib import Path
from ball_inventory import remaining_rows
from open_table_hud import unassigned_rows
from table_detection import detect_tables
from turn_detection import active_turn
from window_capture import capture_window
from spin_target_geometry import content_rect,geometry


def recorded_open_break(data,records):
    """A break pot does not assign groups; require the same observed inventory."""
    from practice_break import fresh_rack
    def inventory(balls):
        return sorted((b['number'],b['address'],b['state']) for b in balls if b['number']!=0)
    for shot in records:
        try:
            launch=shot['launch']
            if (shot['session']==data['session'] and
                launch['cueContext']['opponentCue']['gameMode']==data.get('controls',{}).get('opponentCue',{}).get('gameMode',7) and
                len(shot['settled'])==16 and fresh_rack(dict(balls=launch['balls'])) is not None and
                inventory(shot['settled'])==inventory(data['balls']) and
                next(b for b in shot['settled'] if b['number']==8)['state']==1):return True
        except (KeyError,TypeError,ValueError,StopIteration):continue
    return False


def group_for(rows,player,data,unassigned=False,open_break=False):
    """Require visible inventory to agree with the exact active ball IDs."""
    if player not in (0,1):return None
    active={b['number'] for b in data['balls'] if b['state']==1}
    if unassigned and (active>=set(range(1,16)) or open_break):return 'open'
    if player not in rows:
        other=rows.get(1-player)
        if other:
            striped,numbers=other
            expected=active & set(range(9,16) if striped else range(1,8))
            # The groups are complementary after assignment. A complete,
            # nonempty opposing row can identify an empty endgame row too.
            if numbers and set(numbers)==expected:return 'solids' if striped else 'stripes'
        return None
    striped,numbers=rows[player]
    expected=active & set(range(9,16) if striped else range(1,8))
    if set(numbers)!=expected:return None
    return 'stripes' if striped else 'solids'


def open_group_from_break(data,records,player,rows,groups):
    """An unchanged recorded break inventory remains open behind a covered HUD."""
    if player not in (0,1) or rows or groups:return None
    return 'open' if recorded_open_break(data,records) else None


def find_open_break(data,root):
    """Find the current rack's break after misses, without accepting an older rack.

    Only the newest break in this session can establish the open inventory.
    Bound disk work; callers cache the result until a new shot or scene arrives.
    """
    from practice_break import fresh_rack
    from practice_rack_continuity import previous_session
    evidence=data;anchor=data
    for path in sorted(root.glob('shot-*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:64]:
        try:
            record=json.loads(path.read_bytes())
            if record.get('session')!=anchor['session']:
                session=previous_session(anchor,record)
                if session is None:return False
                evidence=dict(data,session=session)
            if fresh_rack(dict(balls=record['launch']['balls'])) is not None:
                return recorded_open_break(evidence,[record])
            anchor=dict(session=record['session'],build=record.get('build'),at=record.get('started'),
                status='stationary',balls=record['launch']['balls'],controls=record['launch']['cueContext'])
        except (OSError,ValueError,KeyError,TypeError):return False
    return False



class ChromeObserver:
    def __init__(self,online=False):
        self.online=online
        self.user=ctypes.windll.user32
        self.user.SetProcessDPIAware()
        self.user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
        self.user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
        self.user.IsWindowVisible.argtypes=self.user.IsIconic.argtypes=[wintypes.HWND]
        self.handle=None
        self.rack=None;self.groups={};self.pending={};self.active=set()
        self.memory=Path(os.environ['LOCALAPPDATA'])/('8 Ball Pool Aim/Background Online/group-memory.json' if online else '8 Ball Pool Aim/Background Practice/group-memory.json')
        self.saved_memory=None
        from hud_table_anchor import HudTableAnchor
        self.hud_anchor=HudTableAnchor()

    def escaped(self):return bool(self.user.GetAsyncKeyState(0x1b)&0x8000)

    def remember_group(self,data,rows,player,unassigned=False):
        rack=(data['session'],tuple((b['number'],b['address']) for b in data['balls']))
        active={b['number'] for b in data['balls'] if b['state']==1 and b['number']!=0}
        if rack!=self.rack or not active<=self.active:
            self.rack=rack;self.groups={};self.pending={};self.open_active=None;self.pending_open=None
            path=getattr(self,'memory',None)
            if path:
                try:
                    saved=json.loads(path.read_text())
                    if (saved['session']==rack[0] and saved['bodies']==[list(v) for v in rack[1]] and
                        active<=set(saved['active'])):
                        groups={int(k):v for k,v in saved['groups'].items()}
                        if set(groups)<=set((0,1)) and all(v in ('solids','stripes') for v in groups.values()):
                            self.groups=groups
                except (OSError,ValueError,KeyError,TypeError):pass
        self.active=active
        for side in (0,1):
            seen=group_for(rows,side,data,unassigned)
            if side not in self.groups and seen in ('solids','stripes') and self.pending.get(side)==seen:
                self.groups[side]=seen
            self.pending[side]=seen
        group=group_for(rows,player,data,unassigned)
        # Two complete empty HUD readings establish open-table legality. The
        # disappearing late timer cannot assign groups or change inventory.
        if group=='open' and not self.groups:
            if getattr(self,'pending_open',None)==active:self.open_active=set(active)
            self.pending_open=set(active)
        else:
            self.pending_open=None
        if rows or self.groups or getattr(self,'open_active',None)!=active:
            self.open_active=None
        if group is None and player in (0,1) and not rows and not self.groups and getattr(self,'open_active',None)==active:
            group='open'
        # Assignment is immutable within this exact non-reset rack. A HUD row
        # rejected by the exact engine inventory (e.g. a ghost potted 7) is not
        # evidence of reassignment. A complete opposite-group reading still
        # blocks input and cannot overwrite the established assignment.
        remembered=self.groups.get(player)
        if remembered:
            group=remembered if group is None or group==remembered else None
        path=getattr(self,'memory',None)
        if path:
            saved=dict(session=rack[0],bodies=[list(v) for v in rack[1]],active=sorted(active),groups=dict(self.groups))
            if saved!=self.saved_memory:
                from measurement_host import atomic_json
                path.parent.mkdir(parents=True,exist_ok=True);atomic_json(path,saved);self.saved_memory=saved
        return group

    def read(self,data,save=None,*,turn_only=False,pocket_prompt=False,save_unconfirmed=None):
        try:
            return self._read(data,save,turn_only=turn_only,pocket_prompt=pocket_prompt,
                save_unconfirmed=save_unconfirmed)
        except Exception:
            # A missing cloth/frame or capture error must break engine-backed
            # continuity just as an invalid sample does. Never bridge a failed
            # independent table observation with an old ownership anchor.
            if hasattr(self,'online_engine_turn'):self.online_engine_turn.anchor=None
            raise

    def _read(self,data,save=None,*,turn_only=False,pocket_prompt=False,save_unconfirmed=None):
        if self.escaped():raise InterruptedError('Escape stopped background practice')
        # The engine removes cue controls during turn/result transitions.
        # Treat that as a replaceable reading gap, not an AttributeError that
        # terminates the whole background match worker.
        if (data.get('controls') or {}).get('opponentCue',{}).get('gameMode')!=(5 if getattr(self,'online',False) else 7):
            raise ValueError('Background session requires ordinary practice')
        found=[]
        @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def visit(handle,_):
            title=ctypes.create_unicode_buffer(1024)
            self.user.GetWindowTextW(handle,title,1024)
            if ('8 ball pool' in title.value.lower() and 'chrome' in title.value.lower()
                    and self.user.IsWindowVisible(handle) and not self.user.IsIconic(handle)):
                found.append(handle)
            return True
        self.user.EnumWindows(visit,0)
        if len(found)!=1:raise ValueError('One unminimized pool Chrome window required')
        if self.handle is not None and self.handle!=found[0]:raise ValueError('Bound game window changed')
        self.handle=found[0]
        rect=wintypes.RECT()
        if not self.user.GetWindowRect(self.handle,ctypes.byref(rect)):raise ValueError('Game bounds missing')
        bounds=(rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top)
        content=content_rect(self.handle);g=data['controls']['geometry']
        # Bind the captured HWND to the selected page's independently read size.
        geometry(content,g['layout'],g['canvas'])
        rgb=capture_window(self.handle,bounds)
        if rgb is None:raise ValueError('Background game image unavailable')
        if save:
            # Preserve the actual rejected image too; a failed cloth/HUD read
            # must not erase the evidence explaining an endgame stall.
            import cv2
            Path(save).parent.mkdir(parents=True,exist_ok=True)
            cv2.imwrite(str(save),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
        tables=detect_tables(rgb)
        from hud_table_anchor import frame_identity
        identity=frame_identity(data,self.handle,bounds,content)
        table=(tables[0].rect if len(tables)==1 else
            self.hud_anchor.pocket_prompt(identity,rgb) if not tables and pocket_prompt else None)
        if table is None:
            # Release authorization can lose the cloth before reaching the
            # timer reader. Preserve that exact rejected image as well; the
            # timer-only failure path below used to miss these diagnostics.
            if save_unconfirmed:
                import cv2
                Path(save_unconfirmed).parent.mkdir(parents=True,exist_ok=True)
                cv2.imwrite(str(save_unconfirmed),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
            raise ValueError('One complete practice cloth or unchanged six-ring pocket prompt required')
        x,y,w,h=table
        frame=g['layout']['rect'];ox,oy=content[0]-bounds[0],content[1]-bounds[1]
        if not (ox+frame[0]<x<x+w<ox+frame[0]+frame[2] and oy+frame[1]<y<y+h<oy+frame[1]+frame[3]):
            raise ValueError('Detected cloth does not belong to the selected frame')
        table=self.hud_anchor.select(identity,table)
        player=active_turn(rgb,table)
        self.hud_anchor.confirm(table,player)
        visual_player=player;turn_source='visual'
        if getattr(self,'online',False) and player in (-1,None):
            from urgent_timer import own_turn
            urgent=own_turn(rgb,table,data,self.hud_anchor,identity)
            if urgent==0:player=visual_player=0;turn_source='visual-orange'
        if getattr(self,'online',False):
            from online_engine_turn import OnlineEngineTurn,unopposed_progress
            if not hasattr(self,'online_engine_turn'):self.online_engine_turn=OnlineEngineTurn()
            player,resolved_source=self.online_engine_turn.resolve(data,player,(identity,tuple(table)),time.time(),
                progress=unopposed_progress(rgb,table) if player in (-1,None) else False)
            if resolved_source!='visual':turn_source=resolved_source
        if not getattr(self,'online',False):
            from practice_engine_turn import PracticeEngineTurn
            if not hasattr(self,'practice_engine_turn'):self.practice_engine_turn=PracticeEngineTurn()
            player,turn_source=self.practice_engine_turn.resolve(data,visual_player,
                frame_identity(data,self.handle,bounds,content),time.time())
        if save_unconfirmed and player!=0:
            import cv2
            Path(save_unconfirmed).parent.mkdir(parents=True,exist_ok=True)
            cv2.imwrite(str(save_unconfirmed),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
        if turn_only:return dict(at=time.time(),player=player,group=None,rows={},table=table,handle=self.handle,
            visual_player=visual_player,turn_source=turn_source)
        rows=remaining_rows(rgb,table)
        unassigned=unassigned_rows(rgb,table)
        group=self.remember_group(data,rows,player,unassigned)
        if group is None and not rows and not self.groups:
            root=Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Engine Measurements'
            latest=max((p.name for p in root.glob('shot-*.json')),default=None)
            key=(data['session'],tuple((b['number'],b['address'],b['state']) for b in data['balls'][1:]),latest)
            if getattr(self,'open_break_cache',(None,None))[0]!=key:
                self.open_break_cache=(key,find_open_break(data,root))
            if player in (0,1) and self.open_break_cache[1]:group='open'
        value=dict(at=time.time(),player=player,group=group,rows=rows,table=table,handle=self.handle,
            visual_player=visual_player,turn_source=turn_source)
        if pocket_prompt:
            from pocket_prompt import rings
            value.update(rings=rings(rgb,table),bounds=bounds,content=content)
        return value
