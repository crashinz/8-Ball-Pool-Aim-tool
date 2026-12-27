"""Bounded independent Python physics validation in separate CPU processes.

Workers receive a copied stationary scene and return data only. They never
receive a window handle, controller, or input adapter. The parent joins every
worker before returning a shot for execution.
"""
import multiprocessing,os,time
from concurrent.futures import ProcessPoolExecutor

_worker_context=None

def close_worker():
    global _worker_context
    if _worker_context is not None:
        _worker_context.__exit__(None,None,None);_worker_context=None

def initialize_worker():
    """Reuse one stateless physics helper per validation worker, per search.

    Every request still sends its complete table/profile/input. No candidate
    result or approval is cached. Multiprocessing finalizers close the helper
    before worker exit (ordinary atexit is not reliable for these workers).
    """
    global _worker_context
    from multiprocessing.util import Finalize
    from search_physics import search_session
    _worker_context=search_session();_worker_context.__enter__()
    Finalize(None,close_worker,exitpriority=10)

def validate_one(data,table,profile,candidate,deadline):
    from strategy_choice import validate
    from search_physics import search_session
    start=time.monotonic()
    with search_session() as session:
        before=session.calls
        checked=validate(data,table,profile,candidate,budget=max(0.,deadline-start),
                         cancel=lambda:time.monotonic()>=deadline)
        helper_pid=session.kernel.process.pid if session.kernel else None
        calls=session.calls-before
    return checked,dict(pid=os.getpid(),start=start,end=time.monotonic(),helper_pid=helper_pid,compiled_calls=calls)

class ValidationPool:
    def __init__(self,workers):
        self.workers=max(1,min(4,workers));self.pool=None;self.failed=False
    def ensure_pool(self):
        if self.pool is None:
            self.pool=ProcessPoolExecutor(max_workers=self.workers,
                mp_context=multiprocessing.get_context('spawn'),initializer=initialize_worker)
        return self.pool
    def warm(self,*,deadline,cancel=lambda:False):
        started=time.monotonic()
        if self.failed or cancel() or started>=deadline:return dict(ready=False,seconds=0.)
        try:
            from strategy_process_proposals import warm_one
            pool=self.ensure_pool()
            jobs=[pool.submit(warm_one) for _ in range(self.workers)]
            rows=[f.result(timeout=max(.01,deadline-time.monotonic())) for f in jobs]
            return dict(ready=not cancel() and time.monotonic()<deadline,pids=sorted({r['pid'] for r in rows}),helpers=rows,
                workers=self.workers,seconds=time.monotonic()-started)
        except Exception:
            self.failed=True
            return dict(ready=False,seconds=time.monotonic()-started,unavailable='Worker startup failed')
    def run(self,data,table,profile,candidates,*,deadline,cancel=lambda:False):
        if self.failed or cancel() or time.monotonic()>=deadline:return {},[]
        try:
            self.ensure_pool()
            futures=[self.pool.submit(validate_one,data,table,profile,c,deadline) for c in candidates]
            rows=[f.result() for f in futures]
            if cancel():return {},[]
            return {id(c):value for c,(value,_) in zip(candidates,rows)},[stats for _,stats in rows]
        except Exception:
            # A helper startup/serialization failure cannot approve a shot.
            # The caller can use the existing serial checker if time remains.
            self.failed=True
            return {},[]
    def close(self):
        if self.pool is not None:self.pool.shutdown(wait=True,cancel_futures=True)
