"""Sends one server copy's picture: `python3 server_grab.py <folder> <slot> <fps> <quality>`.

Runs on the server, started over SSH by the couch view. Writes a 4-byte little-endian length and a JPEG to stdout for each
picture, like couch_capture.exe on the PC. It ends when its stdin closes, its output breaks or the window goes, and it
changes nothing but where the X server keeps the window's picture, which ends with it. Standard library only, plus libX11,
libXcomposite and libjpeg(-turbo) through ctypes.
"""
import ctypes as C
import os
import struct
import sys
import threading
import time

XAUTHORITY = "/run/claude-x/auth"
DISPLAY = b":1"
FIND_SECONDS = 20       # how long a copy may take to show its window
P, UL, I, U = C.c_void_p, C.c_ulong, C.c_int, C.c_uint


def slot_of(environ, folder):
    """Which slot's game a process is, from the Wine prefix that its environment names. None if it is none of them."""
    start = f"WINEPREFIX={folder.rstrip('/')}/slots/slot-".encode()
    for part in environ.split(b"\0"):
        if part.startswith(start):
            number = part[len(start):].split(b"/")[0]
            return int(number) if number.isdigit() else None
    return None


def environment(pid):
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            return f.read()
    except OSError:
        return b""


def pick(windows, folder, slot, environ=environment):
    """The biggest of [(window, pid, width, height)] that is the slot's, or None."""
    mine = [w for w in windows if w[1] and slot_of(environ(w[1]), folder) == slot]
    return max(mine, key=lambda w: w[2] * w[3], default=None)


def send(out, jpeg):
    out.write(struct.pack("<I", len(jpeg)) + jpeg)
    out.flush()


def follow(grab, out, fps, clock=time.monotonic, sleep=time.sleep):
    """Sends pictures until grab gives none or the reader goes."""
    while True:
        began = clock()
        jpeg = grab()
        if jpeg is None:
            return
        try:
            send(out, jpeg)
        except (OSError, ValueError):
            return
        sleep(max(0, 1 / fps - (clock() - began)))


class Attr(C.Structure):
    _fields_ = [("x", I), ("y", I), ("width", I), ("height", I), ("border", I), ("depth", I), ("visual", P), ("root", UL), ("cls", I),
                ("bit_gravity", I), ("win_gravity", I), ("backing_store", I), ("backing_planes", UL), ("backing_pixel", UL),
                ("save_under", I), ("colormap", UL), ("map_installed", I), ("map_state", I), ("all_event_masks", C.c_long),
                ("your_event_mask", C.c_long), ("do_not_propagate", C.c_long), ("override_redirect", I), ("screen", P)]


class Image(C.Structure):
    _fields_ = [("width", I), ("height", I), ("xoffset", I), ("format", I), ("data", P), ("byte_order", I), ("bitmap_unit", I),
                ("bit_order", I), ("bitmap_pad", I), ("depth", I), ("bytes_per_line", I), ("bits_per_pixel", I)]


def function(library, name, result, *args):
    f = getattr(library, name)
    f.restype, f.argtypes = result, list(args)
    return f


class Screen:
    def __init__(self):
        os.environ["XAUTHORITY"] = XAUTHORITY
        x = C.CDLL("libX11.so.6")
        self.redirect = function(C.CDLL("libXcomposite.so.1"), "XCompositeRedirectWindow", None, P, UL, I)
        self.query = function(x, "XQueryTree", I, P, UL, C.POINTER(UL), C.POINTER(UL), C.POINTER(C.POINTER(UL)), C.POINTER(U))
        self.attributes = function(x, "XGetWindowAttributes", I, P, UL, C.POINTER(Attr))
        self.atom = function(x, "XInternAtom", UL, P, C.c_char_p, I)
        self.property = function(x, "XGetWindowProperty", I, P, UL, UL, C.c_long, C.c_long, I, UL, C.POINTER(UL), C.POINTER(I),
                                 C.POINTER(UL), C.POINTER(UL), C.POINTER(P))
        self.image = function(x, "XGetImage", C.POINTER(Image), P, UL, I, I, U, U, UL, I)
        self.destroy = function(x, "XDestroyImage", I, C.POINTER(Image))
        self.free = function(x, "XFree", I, P)
        self.sync = function(x, "XSync", I, P, I)
        # A window that goes while it is looked at is an X error, and Xlib's own handler would end the program with a message.
        handler = C.CFUNCTYPE(I, P, P)
        self.ignore = handler(lambda display, event: 0)
        function(x, "XSetErrorHandler", P, handler)(self.ignore)
        self.display = function(x, "XOpenDisplay", P, C.c_char_p)(DISPLAY)
        if not self.display:
            raise OSError("no X display")
        self.root = function(x, "XDefaultRootWindow", UL, P)(self.display)

    def pid(self, window):
        kind, form, count, left, data = UL(), I(), UL(), UL(), P()
        name = self.atom(self.display, b"_NET_WM_PID", 0)
        if self.property(self.display, window, name, 0, 1, 0, 0, C.byref(kind), C.byref(form), C.byref(count), C.byref(left), C.byref(data)):
            return None
        found = C.cast(data, C.POINTER(UL))[0] if count.value else None
        if data:
            self.free(data)
        return found

    def size(self, window):
        """(width, height) of a window that is shown, or None."""
        a = Attr()
        if not self.attributes(self.display, window, C.byref(a)) or a.map_state != 2:
            return None
        return a.width, a.height

    def windows(self, window=None):
        root, parent, children, count = UL(), UL(), C.POINTER(UL)(), U()
        if not self.query(self.display, window or self.root, C.byref(root), C.byref(parent), C.byref(children), C.byref(count)):
            return
        found = [children[n] for n in range(count.value)]
        if children:
            self.free(C.cast(children, P))
        for child in found:
            if (size := self.size(child)) and size[0] >= 200:
                yield child, self.pid(child), *size
            yield from self.windows(child)

    def pixels(self, window):
        """(32 bit BGRX pixels, width, height), or None once the window is gone."""
        size = self.size(window)
        if not size:
            return None
        image = self.image(self.display, window, 0, 0, *size, C.c_ulong(-1).value, 2)        # ZPixmap
        if not image:
            return None
        i = image.contents
        raw = C.string_at(i.data, i.bytes_per_line * i.height) if i.bits_per_pixel == 32 else None
        self.destroy(image)
        return raw and (raw, *size)


class Jpeg:
    """libjpeg-turbo with the version 8 layout, which is what Ubuntu ships. The offsets are those of jpeg_compress_struct."""

    SIZE = 584

    def __init__(self, quality):
        j = C.CDLL("libjpeg.so.8")
        self.error = C.create_string_buffer(1024)
        self.info = C.create_string_buffer(self.SIZE)
        handler = function(j, "jpeg_std_error", P, P)(self.error)
        C.memmove(self.info, C.byref(P(handler)), C.sizeof(P))
        function(j, "jpeg_CreateCompress", None, P, I, C.c_size_t)(self.info, 80, self.SIZE)
        self.out, self.length = P(), UL()
        function(j, "jpeg_mem_dest", None, P, C.POINTER(P), C.POINTER(UL))(self.info, C.byref(self.out), C.byref(self.length))
        self.quality = quality
        self.defaults = function(j, "jpeg_set_defaults", None, P)
        self.set_quality = function(j, "jpeg_set_quality", None, P, I, I)
        self.start = function(j, "jpeg_start_compress", None, P, I)
        self.write = function(j, "jpeg_write_scanlines", U, P, C.POINTER(P), U)
        self.finish = function(j, "jpeg_finish_compress", None, P)
        self.dest = j.jpeg_mem_dest
        self.release = function(C.CDLL(None), "free", None, P)

    def encode(self, raw, width, height):
        for offset, value in ((48, width), (52, height), (56, 4), (60, 9)):      # size, 4 components, JCS_EXT_BGRX
            C.c_uint.from_buffer(self.info, offset).value = value
        self.out, self.length = P(), UL()
        self.dest(self.info, C.byref(self.out), C.byref(self.length))
        self.defaults(self.info)
        self.set_quality(self.info, self.quality, 1)
        self.start(self.info, 1)
        pixels = C.c_char_p(raw)
        base, stride = C.cast(pixels, P).value, len(raw) // height
        rows = (P * height)(*range(base, base + stride * height, stride))
        done = 0
        while done < height:
            done += self.write(self.info, C.cast(C.byref(rows, done * C.sizeof(P)), C.POINTER(P)), height - done)
        self.finish(self.info)
        jpeg = C.string_at(self.out, self.length.value)
        self.release(self.out)
        return jpeg


def main(argv):
    folder, slot, fps, quality = argv[0], int(argv[1]), float(argv[2]), int(argv[3])

    def reader_gone():      # the couch view closes stdin, or the connection drops; a blocked write must not keep this alive
        while os.read(0, 4096):
            pass
        os._exit(0)

    threading.Thread(target=reader_gone, daemon=True).start()
    screen, encoder = Screen(), Jpeg(quality)
    deadline = time.monotonic() + FIND_SECONDS
    while not (found := pick(screen.windows(), folder, slot)):
        if time.monotonic() > deadline:
            return 1
        time.sleep(0.5)
    window = found[0]
    screen.redirect(screen.display, window, 0)     # automatic: a covered window has a picture too, and the screen looks as before
    screen.sync(screen.display, 0)

    def grab():
        got = screen.pixels(window)
        return got and encoder.encode(*got)

    follow(grab, sys.stdout.buffer, fps)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
