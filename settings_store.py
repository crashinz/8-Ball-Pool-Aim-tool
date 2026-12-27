"""Atomic user settings with a last-good recovery copy."""
import json
import os
from pathlib import Path


def valid(data):
    import math
    if not isinstance(data, dict): return False
    rect = data.get('table_rect')
    if not isinstance(rect, list) or len(rect) != 4: return False
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in rect): return False
    if not 120 <= rect[2] <= 20000 or not 80 <= rect[3] <= 20000: return False
    radius = data.get('planner', {}).get('radius', 9)
    return isinstance(radius, (int, float)) and math.isfinite(radius) and 3 <= radius <= 40


def read(path):
    path = Path(path)
    for candidate in (path, path.with_suffix('.json.bak')):
        try:
            data = json.loads(candidate.read_text(encoding='utf-8'))
            if valid(data): return data, candidate != path
        except (OSError, ValueError): pass
    if path.exists(): raise ValueError('Settings and recovery copy could not be read')
    return None, False


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not valid(data): raise ValueError('Refusing to save invalid table settings')
    # Never replace a good backup with damaged or incomplete JSON.
    try:
        previous = path.read_text(encoding='utf-8')
        if valid(json.loads(previous)):
            backup = path.with_suffix('.json.bak')
            temp_backup = path.with_suffix('.json.bak.tmp')
            temp_backup.write_text(previous, encoding='utf-8')
            os.replace(temp_backup, backup)
    except (OSError, ValueError): pass
    temp = path.with_suffix('.json.tmp')
    with temp.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)
