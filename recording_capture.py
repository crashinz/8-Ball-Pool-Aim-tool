"""Window-specific video frames with source timestamps and bounded buffering."""
import ctypes
from ctypes import wintypes
import queue
import time
import numpy as np


def visible_window_bounds(handle):
    rect = wintypes.RECT()
    result = ctypes.windll.dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(handle), 9, ctypes.byref(rect), ctypes.sizeof(rect))
    if result:
        raise RuntimeError('Cannot locate the visible browser frame')
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


class WindowFrames:
    def __init__(self, handle, fps=30):
        from windows_capture import WindowsCapture
        self.bounds = visible_window_bounds(handle)
        self.frames = queue.Queue(maxsize=4)
        self.dropped = 0
        self.error = ''
        self.closed = False
        self.capture = WindowsCapture(window_hwnd=int(handle), cursor_capture=False,
                                      draw_border=True, minimum_update_interval=round(1000 / fps))

        @self.capture.event
        def on_frame_arrived(frame, control):
            if (frame.width, frame.height) != self.bounds[2:]:
                self.error = 'Browser capture size changed; align and retry'
                control.stop()
                return
            item = (frame.frame_buffer[:, :, :3].copy(), time.monotonic(), frame.timespan)
            if self.frames.full():
                try:
                    self.frames.get_nowait()
                    self.dropped += 1
                except queue.Empty:
                    pass
            self.frames.put_nowait(item)

        @self.capture.event
        def on_closed():
            self.closed = True

        self.control = self.capture.start_free_threaded()

    def read(self, timeout=.1):
        if self.error:
            raise RuntimeError(self.error)
        if self.closed:
            raise RuntimeError('Browser capture closed')
        return self.frames.get(timeout=timeout)

    def close(self):
        if not self.control.is_finished():
            self.control.stop()
        self.control.wait()


def cropped_frame(bgr, bounds, screen):
    x, y, w, h = bounds
    sx, sy, sw, sh = screen
    left, top, right, bottom = max(x, sx), max(y, sy), min(x + w, sx + sw), min(y + h, sy + sh)
    if right <= left or bottom <= top:
        raise RuntimeError('Browser is outside the recording screen')
    rgb = np.ascontiguousarray(bgr[top-y:bottom-y, left-x:right-x, ::-1])
    return rgb, (left-sx, top-sy, right-left, bottom-top)
