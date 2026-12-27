"""Conservative, local-only detection of a top-down, colored pool cloth."""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class TableCandidate:
    # Coordinates are pixels in the original screenshot, not desktop coordinates.
    rect: tuple
    score: float


def detect_tables(rgb):
    """Return likely cloth bounds. Reject plain rectangles without pocket evidence."""
    if rgb is None or rgb.ndim != 3 or rgb.shape[2] != 3:
        return []
    height, width = rgb.shape[:2]
    if min(height, width) < 100:
        return []
    scale = min(1.0, 1400 / max(height, width))
    small = cv2.resize(rgb, (round(width * scale), round(height * scale)))
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    hue, saturation, value = cv2.split(hsv)
    candidates = []
    # Overlapping hue bands cover green, cyan, blue, red, purple and gold cloth.
    for center in range(0, 180, 15):
        delta = np.abs(hue.astype(np.int16) - center)
        delta = np.minimum(delta, 180 - delta)
        mask = ((delta < 13) & (saturation > 65) & (value > 55)).astype(np.uint8)
        # Join cloth separated by a thin cue/aim line without filling pockets.
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        for index in range(1, count):
            x, y, w, h, area = stats[index]
            if w < 180 * scale or h < 90 * scale or not 1.55 < w / h < 2.5:
                continue
            if area < 0.025 * small.shape[0] * small.shape[1] or area / (w * h) < 0.76:
                continue
            # A cropped/covered table cannot yield a dependable full alignment.
            if x < 3 or y < 3 or x + w > small.shape[1] - 3 or y + h > small.shape[0] - 3:
                continue
            component = labels[y:y+h, x:x+w] == index
            # Same-color cushions sometimes join the cloth through pocket edges.
            # Use the dense rows/columns to find the rectangular playing surface.
            rows = np.flatnonzero(component.mean(axis=1) > 0.86)
            cols = np.flatnonzero(component.mean(axis=0) > 0.86)
            if not len(rows) or not len(cols):
                continue
            left, right = x + int(cols[0]), x + int(cols[-1])
            top, bottom = y + int(rows[0]), y + int(rows[-1])
            left, top, right, bottom = _refine_edges(small, (left, top, right, bottom))
            # This game uses a 2:1 playing surface. Same-color horizontal cushions
            # can add a narrow band above/below cloth without changing its width.
            aspect = (right-left)/max(1, bottom-top)
            if 1.8 < aspect < 1.965:
                inset = ((bottom-top)-(right-left)/2)/2
                top, bottom = top+inset, bottom-inset
            left, top, right, bottom = (int(round(v)) for v in (left, top, right, bottom))
            cw, ch = right - left, bottom - top
            if cw < 150 * scale or ch < 75 * scale or not 1.55 < cw / ch < 2.5:
                continue
            # Pockets can sit just outside the cloth. Compare each dark opening
            # with nearby cushion, so a plain dark border does not match.
            cloth_level = float(np.median(value[y:y+h, x:x+w][component]))
            radius = max(4, round(ch * 0.065))
            pockets = [(left, top), ((left+right)//2, top), (right, top),
                       (left, bottom), ((left+right)//2, bottom), (right, bottom)]
            dark_pockets = []
            def darkness(px, py):
                patch = value[max(0,py-radius):min(value.shape[0],py+radius+1),
                              max(0,px-radius):min(value.shape[1],px+radius+1)]
                return float(np.mean(patch < cloth_level * 0.55)) if patch.size else 0.0
            for px, py in pockets:
                dark = darkness(px, py)
                neighbors = [darkness(qx, py) for qx in (px-3*radius, px+3*radius)
                             if left+radius <= qx <= right-radius]
                dark_pockets.append(dark > 0.12 and bool(neighbors) and dark-max(neighbors) > 0.08)
            # A nearly horizontal cue can look like the innermost cloth edge.
            # Recover only one missing middle pocket, with the other five
            # openings already verified. The opposite edge and measured width
            # supply the game's 2:1 surface; the recovered opening must itself
            # pass the same dark-pocket/neighbor test. Never infer both edges.
            if sum(dark_pockets) == 5 and 1.96 < cw/ch < 2.12:
                missing = next(i for i, present in enumerate(dark_pockets) if not present)
                if missing in (1, 4):
                    recovered = round(bottom-cw/2) if missing == 1 else round(top+cw/2)
                    old_edge = top if missing == 1 else bottom
                    if abs(recovered-old_edge) <= cw*.025:
                        middle = (left+right)//2
                        dark = darkness(middle, recovered)
                        neighbors = [darkness(middle+sign*3*radius, recovered) for sign in (-1,1)]
                        if dark > .12 and dark-max(neighbors) > .08:
                            if missing == 1: top = recovered
                            else: bottom = recovered
                            ch = bottom-top
                            dark_pockets[missing] = True
            if sum(dark_pockets) < 5 or not dark_pockets[1] or not dark_pockets[4]:
                continue
            score = 0.6 * area / (w*h) + 0.25 * sum(dark_pockets)/6 + 0.15 * max(0, 1-abs(cw/ch-2))
            rect = (left/scale, top/scale, cw/scale, ch/scale)
            # Suppress duplicates from overlapping hue bands.
            duplicate = next((old for old in candidates if _iou(old.rect, rect) > 0.8), None)
            if duplicate is None:
                candidates.append(TableCandidate(rect, score))
            elif score > duplicate.score:
                candidates.remove(duplicate)
                candidates.append(TableCandidate(rect, score))
    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)


def _refine_edges(rgb, bounds):
    """Find the cushion/cloth transition near the color component's dense area."""
    left, top, right, bottom = bounds
    w, h = right-left, bottom-top
    # Median strips suppress balls, branding, pocket breaks, and thin aim lines.
    row_profile = np.median(rgb[:, left+w//4:right-w//4].astype(float), axis=1)
    col_profile = np.median(rgb[top+h//4:bottom-h//4].astype(float), axis=0)

    def edge(profile, position, radius, inward):
        gradient = np.linalg.norm(np.diff(profile, axis=0), axis=1)
        lo, hi = max(0, position-radius), min(len(gradient), position+radius+1)
        if hi <= lo:
            return position
        strong = np.flatnonzero(gradient[lo:hi] > max(9, float(gradient[lo:hi].max())*0.20)) + lo
        if not len(strong):
            return position
        # The inner transition is on the cloth side of the parallel cushion edges.
        peak = int(strong[-1] if inward > 0 else strong[0])
        return peak+1

    return (edge(col_profile, left, max(3, int(w*0.045)), 1),
            edge(row_profile, top, max(3, int(h*0.07)), 1),
            edge(col_profile, right, max(3, int(w*0.045)), -1),
            edge(row_profile, bottom, max(3, int(h*0.07)), -1))


def _iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    overlap = max(0, min(ax+aw, bx+bw)-max(ax, bx)) * max(0, min(ay+ah, by+bh)-max(ay, by))
    return overlap / max(1, aw*ah + bw*bh - overlap)
