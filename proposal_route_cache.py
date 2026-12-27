"""One search's stationary route geometry shared by proposal threads only."""
import copy,threading


class RouteCache:
    def __init__(self):
        self.lock=threading.Lock();self.values={};self.hits=0;self.misses=0

    def routes(self,finder,table,cue,target,obstacles=(),*,max_banks=3,verified_positions=()):
        obstacles=tuple((k,tuple(p)) for k,p in obstacles)
        verified_positions=tuple(tuple(p) for p in verified_positions)
        key=(finder,tuple(getattr(table,k) for k in ('left','top','right','bottom','radius')),
            tuple(cue),tuple(target),tuple((k,tuple(p)) for k,p in obstacles),max_banks,
            tuple(tuple(p) for p in verified_positions))
        # A second thread waits for the in-flight calculation rather than
        # duplicating it. Return copies so callers never share mutable paths.
        with self.lock:
            if key not in self.values:
                self.values[key]=finder(table,cue,target,obstacles,max_banks=max_banks,
                    verified_positions=verified_positions);self.misses+=1
            else:self.hits+=1
            return copy.deepcopy(self.values[key])

    def report(self):
        with self.lock:return dict(hits=self.hits,calculations=self.misses)
