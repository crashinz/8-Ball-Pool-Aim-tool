"""Retain verified HUD geometry, never a previous timer or player reading."""
import copy


class HudTableAnchor:
    def __init__(self):
        self.key=None;self.table=None

    def select(self,key,detected):
        if key!=self.key:
            self.key=copy.deepcopy(key);self.table=None
        if self.table is None:return detected
        old=self.table
        # The independent cloth detector must still find this same table.
        # A cue can shift its fitted inner edge slightly; that cannot move
        # the HUD when window, frame, canvas, transform and rack are unchanged.
        old_edges=(old[0],old[1],old[0]+old[2],old[1]+old[3])
        new_edges=(detected[0],detected[1],detected[0]+detected[2],detected[1]+detected[3])
        if max(abs(a-b) for a,b in zip(old_edges,new_edges))>.04*old[2]:
            self.table=None
            return detected
        return self.table

    def confirm(self,table,player):
        # Call only with a fresh timer read from the current captured image.
        if self.table is None and player in (0,1):self.table=tuple(table)

    def pocket_prompt(self,key,rgb):
        """Fresh six-ring evidence can replace dark-hole cloth detection.

        The game's selection artwork covers the dark pocket openings used by
        detect_tables. Reuse only geometry verified in this exact frame/rack;
        this returns no cached owner and cannot authorize a shot.
        """
        if self.table is None or key!=self.key:return None
        from pocket_prompt import rings
        return self.table if rings(rgb,self.table) is not None else None


def frame_identity(data,handle,bounds,content):
    from tab_shot_bridge import frame_key
    return (data['session'],data['build'],tuple(b['address'] for b in data['balls']),
            handle,tuple(bounds),tuple(content),frame_key(data['controls']['geometry']),
            tuple(data['controls']['renderFrame']['matrix']))
