"""Pixel evidence and conservative recording-quality checks, separate from physics."""
import math
import zlib
import cv2
import numpy as np
from cue_visibility import white_occlusion
from cue_center import refine as refine_cue_outline


class RecordingQuality:
    def __init__(self):
        self.times = []
        self.hashes = []
        self.previous = None
        self.start = None
        self.previous_cue = None
        self.motion_at = None
        self.motion_candidate = None
        self.changed_at = None
        self.points = []
        self.moving_duplicates = 0
        self.moving_frames = 0
        self.source_times = []
        self.end_at = None
        self.guide_checked_at = -1.
        self.after_placement = False
        self.table = None
        self.geometry_changed_during_motion = False
        self.pre_shot_realignments = 0

    def observe(self, rgb, state):
        now = state.get('capture_elapsed', state['elapsed'] + state.get('capture_delay', 0))
        self.times.append(now)
        if 'source_timestamp_ticks' in state:
            self.source_times.append(state['source_timestamp_ticks'] / 10_000_000)
        if not state.get('table'):
            return {}
        table = tuple(state['table'])
        if self.table is not None and table != self.table:
            if self.motion_at is not None:
                self.geometry_changed_during_motion = True
                return dict(quality_error='Table alignment changed during the shot',table_settled=False)
            self.pre_shot_realignments += 1
            self.start = self.previous_cue = self.previous = None
            self.motion_candidate = None
            self.points = []
            self.hashes = []
        self.table = table
        x, y, w, h = state['table']; ratio = state['ratio']; ox, oy = state['crop'][:2]
        l, t = max(0, round(x*ratio-ox)), max(0, round(y*ratio-oy))
        r, b = min(rgb.shape[1], round((x+w)*ratio-ox)), min(rgb.shape[0], round((y+h)*ratio-oy))
        cloth = rgb[t:b, l:r]
        if cloth.size == 0:
            return dict(quality_error='Table is outside the captured browser')
        small = cv2.resize(cloth, (660, max(1, round(660*h/w))))
        # OpenCV maps pixel centers, not image edges. Use the actual rounded
        # capture rectangle and each resized axis; the requested float table
        # rectangle can differ by half a pixel at every edge.
        scale = np.array((r-l, b-t), dtype=float) / (small.shape[1], small.shape[0]) / ratio
        origin = (np.array((ox+l, oy+t), dtype=float)-.5)/ratio + .5*scale
        digest = zlib.adler32(small.tobytes())
        duplicate = bool(self.hashes and self.hashes[-1] == digest)
        self.hashes.append(digest)
        changed = bool(self.previous is None or np.count_nonzero(np.max(cv2.absdiff(small, self.previous), axis=2)>12)>15)
        self.previous = small
        if changed:
            self.changed_at = now
        if state.get('cue_placement'):
            if self.motion_at is None:
                self.start=None;self.previous_cue=None;self.points=[]
                self.motion_candidate=None
                self.after_placement=True
            elif self.end_at is None:self.end_at=now
            self.changed_at=now
            return dict(capture_duplicate=duplicate,table_changed=changed,measured_cue=None,
                        shot_motion_started=self.motion_at is not None,table_settled=False)
        radius = state.get('radius', 9)/float(np.mean(scale))
        hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
        mask = ((hsv[:, :, 1]<80)&(hsv[:, :, 2]>155)).astype('uint8')
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5,5)))
        count, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
        candidates = []
        for box, center in zip(stats[1:], centers[1:]):
            if not .52*math.pi*radius**2 < box[4] < 1.3*math.pi*radius**2 or not .72 < box[2]/box[3] < 1.38:
                continue
            if white_occlusion(small, center, radius):
                continue
            world = tuple(float(v) for v in origin+center*scale)
            if any(number != 0 and math.dist(world, ball)<state.get('radius', 9)*1.3 for ball, number in state.get('balls', [])):
                continue
            candidates.append(world)
        reference = self.previous_cue or (None if self.after_placement else state.get('cue'))
        # When the hand covers the tracked cue, the nearest remaining white
        # component can be a remote stripe. Candidate-only checks miss that
        # switch. Preserve the reference until its own pixels are readable.
        reference_occluded = bool(reference and white_occlusion(rgb,
            np.array(reference)*ratio-(ox,oy),state.get('radius',9)*ratio))
        cue = (min(candidates, key=lambda p:math.dist(p, reference)) if candidates and reference
               else candidates[0] if len(candidates)==1 else None)
        if reference_occluded and self.motion_at is None:cue=None
        # Ambiguous or implausible jumps never become calibration observations.
        if cue and reference and math.dist(cue, reference)>w*.3:
            cue = None
        centroid = cue
        measurement_source = 'centroid' if cue else None
        if cue:
            # Refine only the candidate that already passed identity, hand,
            # ambiguity and jump checks. The white component's centroid moves
            # with shading and the returning guideline even at perfect rest.
            raw = np.array(cue)*ratio-(ox,oy)
            outline = refine_cue_outline(rgb,raw,state.get('radius',9)*ratio)
            if outline is not None:
                cue = tuple(float(v) for v in (np.array(outline)+(ox,oy))/ratio)
                measurement_source = 'outline'
            else:
                # A round white component can be a moving stripe or a joined
                # guideline. Keep it as diagnostic data, never as a measured
                # cue or the reference for subsequent frames.
                cue = None
                measurement_source = None
        if cue and reference_occluded:
            # Only a full-resolution outline during already confirmed motion
            # may explain white spill around the previous position. A real
            # hand, a centroid fallback or a remote stripe cannot clear it.
            reference_occluded=white_occlusion(rgb,
                np.array(reference)*ratio-(ox,oy),state.get('radius',9)*ratio,
                exclude_body=np.array(cue)*ratio-(ox,oy))
            if reference_occluded:
                cue=None;measurement_source=None
        if cue:
            if self.start is None:
                # A saved map can be several pixels (or a previous placement)
                # behind the raw frame. Only observed travel can start a shot;
                # a discrepancy against that saved marker is not movement.
                self.start = cue
                self.after_placement=False
            if self.motion_at is None and math.dist(cue, self.start)>state.get('radius', 9)*1.5:
                from aim_detection import detect_aim
                local=tuple((np.array(cue)-origin)/scale)
                # A hand or guideline reappearing at rest must not count as a shot.
                if detect_aim(small,local,radius,known_cue=True) is None:
                    # A single bright guide fragment can briefly replace the
                    # cue. Require continuing travel in distinct captures,
                    # rather than ending the recording on that one outlier.
                    if self.motion_candidate is None:self.motion_candidate=(now,cue,1)
                    else:
                        began,first,count=self.motion_candidate
                        self.motion_candidate=(began,first,count+1)
                        if count+1>=3 and now-began>=.04 and math.dist(cue,first)>state.get('radius',9)*.4:
                            self.motion_at=began;self.motion_candidate=None
                else:self.motion_candidate=None
            elif self.motion_at is None:self.motion_candidate=None
            if (self.motion_at is not None and self.end_at is None and self.previous_cue
                    and math.dist(cue,self.previous_cue)<1.5 and now-self.guide_checked_at>.15):
                from aim_detection import detect_aim
                self.guide_checked_at=now
                local=tuple((np.array(cue)-origin)/scale)
                if detect_aim(small,local,radius,known_cue=True) is not None:self.end_at=now
            if self.end_at is None:
                self.previous_cue = cue
                self.points.append([now, *cue])
        elif self.motion_at is None:self.motion_candidate=None
        if self.motion_at is not None and now-self.changed_at < .25:
            self.moving_frames += 1
            self.moving_duplicates += int(duplicate)
        # The placement hand and rotating guide keep changing pixels after a
        # shot. A returned guideline plus the recovered stationary cue map
        # also establishes completion; input still held must never stop it.
        mapped_rest=(self.end_at is not None and now-self.end_at>=2.
                     and not state.get('stale',True) and state.get('cue') and self.previous_cue
                     and math.dist(state['cue'],self.previous_cue)<state.get('radius',9)*1.5
                     and not state.get('down') and not state.get('active'))
        settled = bool(self.motion_at is not None and now-self.motion_at>2.5
                       and (mapped_rest or (self.changed_at is not None and now-self.changed_at>=2.)))
        return dict(capture_duplicate=duplicate, table_changed=changed, measured_cue=cue,
                    cue_measurement_source=measurement_source, cue_component_centroid=centroid,
                    cue_outline_unconfirmed=centroid is not None and cue is None,
                    cue_reference_occluded=reference_occluded,
                    shot_motion_started=self.motion_at is not None, table_settled=settled)

    def summary(self):
        span = self.times[-1]-self.times[0] if len(self.times)>1 else 0.
        clock = np.array(self.source_times or self.times)
        motion_indices=[i for i,t in enumerate(self.times) if self.motion_at is not None
                        and self.motion_at-.2<=t<=(self.end_at if self.end_at is not None else self.changed_at or t)]
        deltas = np.diff(clock[motion_indices]) if len(motion_indices)>1 else np.array([])
        return dict(captured_fps=(len(self.times)-1)/span if span>0 else 0.,
                    largest_frame_gap_seconds=float(max(deltas, default=0)),
                    motion_fps=float(1/np.mean(deltas)) if len(deltas) and np.mean(deltas)>0 else 0.,
                    moving_frames=self.moving_frames, moving_duplicate_frames=self.moving_duplicates,
                    motion_detected=self.motion_at is not None, measured_cue_points=self.points,
                    pre_shot_realignments=self.pre_shot_realignments,
                    geometry_changed_during_motion=self.geometry_changed_during_motion,
                    timing_suitable=bool(not self.geometry_changed_during_motion and len(deltas)>10 and np.percentile(deltas, 95)<=.06
                                         and max(deltas)<=.125 and self.moving_frames>15
                                         and self.moving_duplicates/max(1,self.moving_frames)<.2),
                    note='Duplicate pixels can mean rest, capture reuse or a rendering stall. This check does not prove continuous game time.')
