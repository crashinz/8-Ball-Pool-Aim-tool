"""Capture the game window without changing any overlay visibility or affinity."""
import ctypes
import os
from ctypes import wintypes
import numpy as np


class BitmapInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('width', wintypes.LONG),
                ('height', wintypes.LONG), ('planes', wintypes.WORD),
                ('bits', wintypes.WORD), ('compression', wintypes.DWORD),
                ('image_size', wintypes.DWORD), ('xppm', wintypes.LONG),
                ('yppm', wintypes.LONG), ('used', wintypes.DWORD),
                ('important', wintypes.DWORD)]


def place_on_screen(rgb, bounds, screen):
    x,y,w,h = bounds
    sx,sy,sw,sh = screen
    result = np.zeros((sh,sw,3), np.uint8)
    left,top = max(x,sx),max(y,sy)
    right,bottom = min(x+w,sx+sw),min(y+h,sy+sh)
    if right <= left or bottom <= top: return None
    result[top-sy:bottom-sy,left-sx:right-sx] = rgb[top-y:bottom-y,left-x:right-x]
    return result


def capture_window(handle, screen):
    # PrintWindow runs in the existing vision worker: an unresponsive browser
    # cannot block menu input. Failed captures never hide windows as a fallback.
    if os.name != 'nt': return None
    user,gdi = ctypes.windll.user32,ctypes.windll.gdi32
    user.GetWindowRect.argtypes = [wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    user.PrintWindow.argtypes = [wintypes.HWND,wintypes.HDC,wintypes.UINT]
    gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi.CreateCompatibleDC.restype = wintypes.HDC
    gdi.CreateDIBSection.argtypes = [wintypes.HDC,ctypes.POINTER(BitmapInfo),wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p),wintypes.HANDLE,wintypes.DWORD]
    gdi.CreateDIBSection.restype = wintypes.HBITMAP
    gdi.SelectObject.argtypes = [wintypes.HDC,wintypes.HANDLE]
    gdi.SelectObject.restype = wintypes.HANDLE
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi.DeleteDC.argtypes = [wintypes.HDC]
    rect = wintypes.RECT()
    if not user.GetWindowRect(handle,ctypes.byref(rect)): return None
    bounds = (rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top)
    _,_,width,height = bounds
    if not 1 <= width <= 16384 or not 1 <= height <= 16384 or width*height > 40_000_000: return None
    dc = gdi.CreateCompatibleDC(None)
    if not dc: return None
    bitmap = old = None
    try:
        info = BitmapInfo(ctypes.sizeof(BitmapInfo),width,-height,1,32,0,0,0,0,0,0)
        bits = ctypes.c_void_p()
        bitmap = gdi.CreateDIBSection(dc,ctypes.byref(info),0,ctypes.byref(bits),None,0)
        if not bitmap or not bits.value: return None
        old = gdi.SelectObject(dc,bitmap)
        if not user.PrintWindow(handle,dc,2): return None  # PW_RENDERFULLCONTENT
        gdi.GdiFlush()
        pixels = np.ctypeslib.as_array((ctypes.c_ubyte*(width*height*4)).from_address(bits.value))
        rgb = pixels.reshape(height,width,4)[:,:,:3][:,:,::-1].copy()
        return place_on_screen(rgb,bounds,screen)
    finally:
        if old: gdi.SelectObject(dc,old)
        if bitmap: gdi.DeleteObject(bitmap)
        gdi.DeleteDC(dc)
