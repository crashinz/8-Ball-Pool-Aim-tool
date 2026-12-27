"""Rack identity is independent of the last screen observation or ball location."""
import copy


def signature(data):
    if not data:return None
    from exact_measurements import numbered_map
    from trajectory import Table
    if numbered_map(data,Table(0,0,254,127,3.800475)) is None:return None
    balls=data['balls'];addresses=[b.get('address') for b in balls]
    if any(type(a) is not int or a<=0 for a in addresses) or len(set(addresses))!=16:return None
    return data.get('session'),tuple(sorted((b['address'],b['number'],b['type']) for b in balls))


class RackIdentity:
    def __init__(self):self.clear()
    def clear(self):
        self.key=None;self.balls={};self.generation=0;self.reason='No confirmed game identities'
    @property
    def active(self):return self.key is not None
    def compatible(self,data):
        key=signature(data)
        if key is None:return False
        if self.key and key[0]==self.key[0] and key!=self.key:
            old=dict((a,n) for a,n,_ in self.key[1]);new=dict((a,n) for a,n,_ in key[1])
            returned=[b for b in data['balls'] if b['number'] and b['state']==1
                      and self.balls.get(b['number'],{}).get('state')==4]
            if set(old)==set(new) and old!=new and len(returned)<2:return False
        return True
    def accept(self,data):
        """Called only for a fresh, independently bound exact map."""
        key=signature(data)
        if key is None:return False
        previous=self.key
        returned={b['number'] for b in data['balls'] if b['number'] and b['state']==1
                  and b['number'] in self.balls and self.balls[b['number']]['state']==4}
        if not self.compatible(data):
            self.reason='Conflicting game identities; keeping the confirmed rack'
            return False
        if key!=previous or returned:self.generation+=1
        self.key=key
        self.balls={b['number']:copy.deepcopy(b) for b in data['balls']}
        self.reason='Game identities retained; current positions verified'
        return True
