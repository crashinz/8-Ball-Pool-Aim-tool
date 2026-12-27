"""Remember groups only for the same verified, unchanged companion scene."""
import hashlib
import json
import math
import os
import time
from pathlib import Path
from rack_identity import signature
from exact_measurements import scene


def key(data):
    identity=signature(data)
    if identity is None or not any(b['state']==4 for b in data['balls']):return None
    # Positions, captured objects, numbers, addresses and companion session all
    # participate. A new rack, changed scene or reconnect needs fresh HUD proof.
    return hashlib.sha256(json.dumps((identity,scene(data)),sort_keys=True).encode()).hexdigest()


def valid(groups):
    return isinstance(groups,dict) and set(groups)=={0,1} and set(groups.values())=={'solids','stripes'}


class GroupResume:
    def __init__(self,path=None):
        self.path=Path(path) if path is not None else Path(os.environ.get('LOCALAPPDATA',''))/'8 Ball Pool Aim/group-resume.json'
        self.saved=None
        try:
            if self.path.stat().st_size<=4096:
                record=json.loads(self.path.read_text())
                groups={int(k):v for k,v in record['groups'].items()}
                if (record.get('schema')==1 and isinstance(record.get('key'),str)
                        and len(record['key'])==64 and valid(groups)
                        and type(record.get('at')) in (int,float) and math.isfinite(record['at'])):
                    self.saved=dict(record,groups=groups)
        except (OSError,ValueError,TypeError,AttributeError,KeyError):pass

    def sync(self,data,groups,*,now=None):
        """Called after independent current-map binding, never from raw capture."""
        now=time.time() if now is None else now
        current=key(data)
        if not valid(groups) and current and self.saved:
            saved=self.saved
            try:
                remembered={int(k):v for k,v in saved['groups'].items()}
                if (saved['key']==current and 0<=now-saved['at']<=6*3600
                        and valid(remembered)):
                    groups=remembered
            except (KeyError,TypeError,ValueError,AttributeError):pass
        record=dict(schema=1,key=current,groups=groups,at=now) if current and valid(groups) else None
        if (record is None and self.saved is None or record and self.saved
                and record['key']==self.saved.get('key')
                and {str(k):v for k,v in groups.items()}=={str(k):v for k,v in self.saved.get('groups',{}).items()}
                and 0<=now-self.saved.get('at',0)<60):return groups
        self.saved=record
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            temporary=self.path.with_suffix('.tmp')
            temporary.write_text(json.dumps(record or dict(schema=1,key=None,groups={},at=now)))
            temporary.replace(self.path)
        except OSError:pass # Failed persistence must not block current gameplay.
        return groups
