"""Subpixel center of an already validated hollow game contact marker."""
import cv2
import numpy as np


def refine_contact_ring(rgb, center, radius):
    """Decline partial/noisy rings; never discover a new marker or a ball."""
    if radius < 4 or not np.isfinite(center).all():
        return None
    initial = np.asarray(center, dtype=float)
    left, top = np.maximum(0, np.floor(initial - radius * 2)).astype(int)
    right, bottom = np.minimum([rgb.shape[1], rgb.shape[0]],
                               np.ceil(initial + radius * 2)).astype(int)
    hsv = cv2.cvtColor(rgb[top:bottom, left:right], cv2.COLOR_RGB2HSV).astype(float)
    strength = (np.clip((hsv[:, :, 2] - 110) / 100, 0, 1)
                * np.clip((85 - hsv[:, :, 1]) / 35, 0, 1)).astype(np.float32)
    angles = np.arange(96) * 2 * np.pi / 96
    unit = np.column_stack((np.cos(angles), np.sin(angles)))
    distance = np.arange(radius * .65, radius * 1.5, .12)
    center = initial - (left, top)
    for _ in range(3):
        coords = center + unit[:, None, :] * distance[None, :, None]
        values = cv2.remap(strength, coords[:, :, 0].astype(np.float32),
                           coords[:, :, 1].astype(np.float32), cv2.INTER_LINEAR)
        points, sectors = [], []
        for i, row in enumerate(values):
            peak = int(np.argmax(row))
            if row[peak] < .65:
                continue
            a = b = peak
            while a > 0 and row[a - 1] > .4:
                a -= 1
            while b + 1 < len(row) and row[b + 1] > .4:
                b += 1
            # A guideline junction or filled ball has no narrow white band
            # bounded by dark pixels on both sides of this radial sample.
            if a == 0 or b == len(row) - 1 or distance[b] - distance[a] > max(3, radius * .5):
                continue
            position = np.average(distance[a:b + 1], weights=row[a:b + 1])
            points.append(center + unit[i] * position)
            sectors.append(i // 12)
        if len(points) < 72 or min(np.bincount(sectors, minlength=8)) < 4:
            return None
        points = np.asarray(points)
        fit = np.r_[center, radius]
        for _ in range(5):
            offsets = fit[:2] - points
            lengths = np.linalg.norm(offsets, axis=1)
            residual = lengths - fit[2]
            weight = np.sqrt(np.minimum(1, .6 / np.maximum(abs(residual), 1e-9)))
            jacobian = np.column_stack((offsets / lengths[:, None], -np.ones(len(lengths))))
            fit += np.linalg.lstsq(jacobian * weight[:, None], -residual * weight, rcond=None)[0]
        center = fit[:2]
    result = center + (left, top)
    if (not np.isfinite(fit).all() or np.linalg.norm(result - initial) > radius * .25
            or not radius * .8 < fit[2] < radius * 1.45
            or np.median(abs(residual)) > max(.18, radius * .02)):
        return None
    return tuple(result)
