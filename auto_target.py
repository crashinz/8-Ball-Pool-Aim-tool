"""Responsive geometric target ranking, with explicit legal-group boundaries."""
from PyQt5 import QtCore,QtWidgets
from trajectory import pocket_routes,validate_map,shot


def allowed_numbers(group,missing):
    if group=='practice':return set(range(1,8))|set(range(9,16))
    if group=='open':return set(range(1,8))|set(range(9,16))
    if group not in ('solids','stripes'):return set()
    legal=set(range(1,8) if group=='solids' else range(9,16))
    # Absence from a possibly incomplete scan never establishes an 8-ball shot.
    if legal<=set(missing):return {8}
    return legal


def rank_route(table,cue,target,obstacles,route):
    _,_,exit_path=shot(table,cue,target,route.ghost,obstacles,3)
    scratch=bool(exit_path and exit_path.end=='pocket')
    score=(route.path.banks*50+route.cut+15*table.radius/(max(0.,route.clearance)+table.radius)
           +route.distance/(table.right-table.left)*5)
    return (route.recontact is not None,scratch,score)


class AutoTarget(QtCore.QObject):
    def __init__(self,p,layout):
        super().__init__(p);self.p=p;self.serial=0;self.needs_choice=False;self.hud_groups={}
        self.placement_advice=None;self.placement_used=None
        self.enabled=QtWidgets.QCheckBox('Auto choose target and route')
        self.enabled.setChecked(True);layout.addWidget(self.enabled)
        self.status=QtWidgets.QLabel('Automatic choice ranks clear paths and easier cuts. Next-shot position is not yet reliable.')
        self.status.setWordWrap(True);layout.addWidget(self.status)
        from selection_controls import ChoiceBox,style_choice
        self.group=style_choice(ChoiceBox());self.group.addItems(['Group: read from game','Solids','Stripes','Open table'])
        self.group.setToolTip('Uses the active player’s group in practice, and Player 1’s group in real-match mode. Choose a group only if unreadable; Open table excludes the 8.')
        layout.addWidget(self.group)
        self.group.currentIndexChanged.connect(self.request)
        self.enabled.toggled.connect(self.request)
        p.select_target.clicked.connect(self.manual)
        p.scan_scope.currentIndexChanged.connect(self.request)

    def manual(self):
        self.serial+=1;self.needs_choice=False
        self.status.setText('Manual target kept for this shot. Auto choice resumes after the next scan.')

    def player(self):
        if self.p.scan_scope.currentIndex()==1:return 0
        game=getattr(self.p.overlay,'game_window',None)
        return game.layout.player_turn.active_player if game else None

    @property
    def hud_group(self):return self.hud_groups.get(self.player())

    @hud_group.setter
    def hud_group(self,value):
        if value is None:self.hud_groups.clear()
        elif self.player() is not None:self.hud_groups[self.player()]=value

    def clear_target(self):
        p=self.p
        self.last_strategy_advice=None
        self.status.setText('Finding a legal route for the current player…' if self.enabled.isChecked()
                            else 'Target cleared. Choose a ball for this turn.')
        if p.target is not None:p.obstacles.append(p.target)
        p.target=None;p.changed()

    def turn_changed(self):
        self.serial+=1;self.needs_choice=True
        # Assigned groups survive empty/dim HUD rows and turn changes. Practice
        # changes the active side; real matches retain the user's P1 override.
        if self.p.scan_scope.currentIndex()==0:
            self.group.blockSignals(True);self.group.setCurrentIndex(0);self.group.blockSignals(False)
        self.clear_target()

    def inventory(self,rows):
        previous=self.hud_group
        observed={side:('stripes' if values[0] else 'solids') for side,values in rows.items()}
        if len(observed)==2 and observed[0]==observed[1]:return
        # One verified row establishes the opposite group too. Do not discard
        # assignments when only the opponent's fuller row remains readable.
        if observed:
            side=next(iter(observed));group=observed[side]
            self.hud_groups={side:group,1-side:'solids' if group=='stripes' else 'stripes'}
        if previous!=self.hud_group and self.enabled.isChecked() and self.group.currentIndex()==0:
            self.clear_target();self.request()
        elif self.needs_choice:QtCore.QTimer.singleShot(0,self.begin)

    def group_name(self):
        choice=self.group.currentIndex()
        if choice:return ('solids','stripes','open')[choice-1]
        return self.hud_group

    def key(self):
        p=self.p
        return (p.revision,p.cue,p.target,self.player(),self.group_name(),tuple(sorted(p.missing_numbers)),p.overlay.edit_mode,repr(p.route_scene()))

    def request(self,*args):
        self.needs_choice=True;self.serial+=1
        QtCore.QTimer.singleShot(0,self.begin)

    def begin(self):
        p=self.p
        if getattr(p,'lucky',None) is not None:return
        if not self.needs_choice or not self.enabled.isChecked():return
        if (p.stale or not p.scanned or p.cue is None or p.overlay.edit_mode
                or p.physics.pull.active or p.physics.pull.blocked or not p.active):return
        if hasattr(p.overlay,'game_window') and not p.overlay.game_window.layout.scan_allowed():return
        group=self.group_name()
        if group is None:
            who=f'Player {self.player()+1}' if self.player() is not None else 'Active player'
            self.status.setText(who+' / group unreadable. Choose Solids, Stripes, or Open table below; no target guessed.')
            return
        centers=list(p.obstacles)+([p.target] if p.target is not None else [])
        table,verified=p.route_scene();cue=p.cue
        if validate_map(table,[cue]+centers,verified):
            self.status.setText('Auto target is waiting for a usable ball map.');return
        legal=allowed_numbers(group,p.missing_numbers)
        candidates=[c for c in centers if p.identities.number(c,p.radius.value()) in legal]
        self.needs_choice=False;self.serial+=1;serial=self.serial;key=self.key();results=[]
        self.status.setText('Comparing legal target balls and clear pocket routes…')
        def step():
            if serial!=self.serial or key!=self.key() or p.stale or p.physics.pull.active or not self.enabled.isChecked():return
            if hasattr(p.overlay,'game_window') and not p.overlay.game_window.layout.scan_allowed():return
            if candidates:
                target=candidates.pop(0);obstacles=[(i,c) for i,c in enumerate(centers) if c!=target]
                for route in pocket_routes(table,cue,target,obstacles,verified_positions=verified):
                    results.append((rank_route(table,cue,target,obstacles,route),target,route))
                QtCore.QTimer.singleShot(0,step);return
            if not results:
                from strategy_ui import begin as begin_strategy
                if begin_strategy(self):return
                from physical_target import begin
                if begin(self):return
                self.status.setText('No clear route for an identified legal ball. Check the map or choose a target manually.');return
            rank,target,route=min(results,key=lambda value:value[0])
            p.obstacles=[c for c in centers if c!=target];p.target=target
            live=(p.live_aim,p.live_contact,p.live_at,p.live_once)
            p.changed();p.find_routes()
            selected=next((i for i,r in enumerate(p.routes,1) if r.pocket==route.pocket and r.ghost==route.ghost),1)
            p.choices.setCurrentIndex(selected)
            p.live_aim,p.live_contact,p.live_at,p.live_once=live;p.update_match()
            who=f'Player {self.player()+1} — ' if self.player() is not None else ''
            self.status.setText(who+'suggested '+p.target_name()+': '+route.rail+f', {route.cut:.0f}° cut. '+
                ('Cue path may reach a pocket. ' if rank[1] else '')+
                'Geometric ranking only; next-shot position is uncertain.')
            p.overlay.update()
            from strategy_ui import begin as begin_strategy
            begin_strategy(self)
        step()
