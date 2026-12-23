"""Native Wayland screen recording via org.freedesktop.portal.ScreenCast + GStreamer pipewiresrc + FFmpeg."""
import os
import re
import shutil
import subprocess
import threading
import traceback
import uuid
from pathlib import Path

import dbus

import dbus_linux
from lang import tr

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
PORTAL_IFACE = "org.freedesktop.portal.ScreenCast"
REQUEST_IFACE = "org.freedesktop.portal.Request"
SESSION_IFACE = "org.freedesktop.portal.Session"
TOKEN_FILE = Path.home() / ".cache" / "dumpy-screencast-token"


def _load_restore_token():
    try:
        tok = TOKEN_FILE.read_text("utf-8").strip()
        return tok or None
    except OSError:
        return None


def _save_restore_token(tok):
    try:
        if tok:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(str(tok), "utf-8")
    except OSError:
        pass


class ScreenCastProcess:
    """Wraps gst-launch-1.0 -> FFmpeg pipeline with the subprocess interface expected by app.finish_recording."""

    def __init__(self, gst, ffmpeg, fd, session_path):
        self.gst = gst
        self.ffmpeg = ffmpeg
        self.fd = fd
        self.session_path = session_path
        self._closed = False

    def poll(self):
        return self.ffmpeg.poll()

    def communicate(self, input=None, timeout=None):
        self._stop()
        return b"", b""

    def wait(self, timeout=None):
        self._stop()
        return self.ffmpeg.returncode

    def _stop(self):
        if self._closed:
            return
        self._closed = True
        if self.gst and self.gst.poll() is None:
            self.gst.terminate()
            try:
                self.gst.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.gst.kill()
                self.gst.wait()
        if self.ffmpeg and self.ffmpeg.poll() is None:
            try:
                if self.ffmpeg.stdin and not self.ffmpeg.stdin.closed:
                    self.ffmpeg.stdin.close()
            except OSError:
                pass
            try:
                self.ffmpeg.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.ffmpeg.kill()
                self.ffmpeg.wait()
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        if self.session_path:
            path = self.session_path
            self.session_path = None

            def close_sess(bus):
                try:
                    sess = bus.get_object(PORTAL_BUS, path)
                    dbus.Interface(sess, SESSION_IFACE).Close()
                except Exception:
                    pass

            dbus_linux.call(close_sess)


def _token(prefix):
    return f"dumpy_{prefix}_{os.getpid()}_{uuid.uuid4().hex[:8]}"


def _open_screencast(timeout=120):
    """Runs ScreenCast CreateSession -> SelectSources -> Start -> OpenPipeWireRemote.

    Returns (fd, node_id, (width, height), session_path) or raises OSError/RuntimeError.
    """
    done = threading.Event()
    result = {}

    def begin(bus):
        obj = bus.get_object(PORTAL_BUS, PORTAL_PATH)
        portal = dbus.Interface(obj, PORTAL_IFACE)
        state = {"session": None}

        def fail(msg):
            result["error"] = msg
            if state["session"]:
                try:
                    dbus.Interface(bus.get_object(PORTAL_BUS, state["session"]), SESSION_IFACE).Close()
                except Exception:
                    pass
            done.set()

        def call_with_response(tok, invoke, cb):
            sender = bus.get_unique_name()[1:].replace(".", "_")
            req_path = f"/org/freedesktop/portal/desktop/request/{sender}/{tok}"
            bus.add_signal_receiver(
                lambda code, res: cb(int(code), res),
                signal_name="Response",
                dbus_interface=REQUEST_IFACE,
                bus_name=PORTAL_BUS,
                path=req_path,
            )
            invoke(tok)

        def on_started(code, res):
            try:
                if code != 0:
                    fail(tr("Screen recording cancelled."))
                    return
                restore = res.get("restore_token")
                if restore:
                    _save_restore_token(str(restore))
                streams = list(res.get("streams") or [])
                if not streams or len(streams[0]) < 2:
                    fail(tr("No screen stream returned by the portal."))
                    return
                node_id = int(streams[0][0])
                props = streams[0][1]
                size = list(props.get("size") or [])
                if len(size) < 2:
                    fail(tr("The portal did not report the screen resolution."))
                    return
                w, h = int(size[0]), int(size[1])
                fd_obj = portal.OpenPipeWireRemote(
                    dbus.ObjectPath(state["session"]),
                    dbus.Dictionary({}, signature="sv"),
                )
                fd = fd_obj.take()
                result["value"] = (fd, node_id, (w, h), state["session"])
                done.set()
            except Exception:
                fail(traceback.format_exc().strip().splitlines()[-1])

        def on_selected(code, res):
            if code != 0:
                fail(tr("Screen recording cancelled."))
                return
            try:
                call_with_response(
                    _token("start"),
                    lambda tok: portal.Start(
                        dbus.ObjectPath(state["session"]),
                        "",
                        dbus.Dictionary({"handle_token": dbus.String(tok)}, signature="sv"),
                    ),
                    on_started,
                )
            except Exception as e:
                fail(str(e))

        def on_created(code, res):
            if code != 0:
                fail(tr("Could not start ScreenCast session."))
                return
            sess = str(res.get("session_handle", ""))
            if not sess:
                fail(tr("Could not start ScreenCast session."))
                return
            state["session"] = sess
            sel_opts = {
                "handle_token": dbus.String(""),
                "types": dbus.UInt32(1),        # MONITOR
                "cursor_mode": dbus.UInt32(2),  # EMBEDDED
                "multiple": dbus.Boolean(False),
                "persist_mode": dbus.UInt32(2), # remember choice permanently
            }
            saved = _load_restore_token()
            if saved:
                sel_opts["restore_token"] = dbus.String(saved)
            try:
                call_with_response(
                    _token("sel"),
                    lambda tok: portal.SelectSources(
                        dbus.ObjectPath(sess),
                        dbus.Dictionary(sel_opts | {"handle_token": dbus.String(tok)}, signature="sv"),
                    ),
                    on_selected,
                )
            except Exception as e:
                fail(str(e))

        try:
            call_with_response(
                _token("cr"),
                lambda tok: portal.CreateSession(
                    dbus.Dictionary(
                        {
                            "handle_token": dbus.String(tok),
                            "session_handle_token": dbus.String(_token("sc")),
                        },
                        signature="sv",
                    )
                ),
                on_created,
            )
        except Exception as e:
            fail(str(e))

    dbus_linux.call(begin)
    if not done.wait(timeout=timeout):
        raise OSError(tr("Timed out waiting for screen recording permission."))
    if "error" in result:
        raise OSError(result["error"])
    return result["value"]


def start_recording(raw, log, area, ffmpeg_exe):
    """Starts Wayland ScreenCast recording via GStreamer pipewiresrc piped into FFmpeg.

    Uses a dedicated raw-frame pipe (fd=w_raw) so gst-launch-1.0 -v can report the true
    physical stream resolution on stdout (KDE reports logical size in the portal metadata).
    """
    if not shutil.which("gst-launch-1.0"):
        raise OSError(tr("gst-launch-1.0 not found (install gstreamer and gst-plugin-pipewire)."))
    fd, node_id, (portal_w, portal_h), session_path = _open_screencast()
    r_raw, w_raw = os.pipe()
    gst_cmd = [
        "gst-launch-1.0", "-v",
        "pipewiresrc", f"fd={fd}", f"path={node_id}", "do-timestamp=true",
        "!", "videorate", "skip-to-first=true",
        "!", "video/x-raw,framerate=30/1",
        "!", "videoconvert",
        "!", "video/x-raw,format=BGRx",
        "!", "fdsink", f"fd={w_raw}",
    ]
    gst = None
    try:
        gst = subprocess.Popen(
            gst_cmd, stdout=subprocess.PIPE, stderr=log, stdin=subprocess.DEVNULL,
            pass_fds=(fd, w_raw),
        )
        os.close(fd)
        fd = None
        os.close(w_raw)
        w_raw = None

        # Read GStreamer -v caps lines until we see the actual negotiated width/height
        w, h = None, None
        for raw_line in gst.stdout:
            line = raw_line.decode(errors="replace")
            if "pipewiresrc" in line and "width=(int)" in line and "height=(int)" in line:
                mw = re.search(r"width=\(int\)(\d+)", line)
                mh = re.search(r"height=\(int\)(\d+)", line)
                if mw and mh:
                    w, h = int(mw[1]), int(mh[1])
                    break
        if w is None or h is None:
            w, h = portal_w, portal_h

        # Drain gst stdout in a background thread so gst never blocks on a full stdout pipe
        threading.Thread(target=lambda: gst.stdout.read(), daemon=True).start()

        crop = []
        if area:
            x, y, cw, ch = area
            x = max(0, min(x, w - 2))
            y = max(0, min(y, h - 2))
            cw = max(2, min(cw, w - x))
            ch = max(2, min(ch, h - y))
            crop = ["-vf", f"crop={cw}:{ch}:{x}:{y}"]
        ff_cmd = [
            ffmpeg_exe, "-v", "error", "-y",
            "-f", "rawvideo", "-pixel_format", "bgr0",
            "-video_size", f"{w}x{h}", "-framerate", "30",
            "-i", "pipe:0",
            *crop,
            "-c:v", "libx264rgb", "-preset", "ultrafast", "-qp", "0",
            str(raw),
        ]
        ffmpeg = subprocess.Popen(
            ff_cmd, stdin=r_raw, stdout=subprocess.DEVNULL, stderr=log,
        )
        os.close(r_raw)
        r_raw = None
    except Exception:
        for handle in (fd, w_raw, r_raw):
            if handle is not None:
                try:
                    os.close(handle)
                except OSError:
                    pass
        if gst and gst.poll() is None:
            gst.terminate()
        raise
    return ScreenCastProcess(gst, ffmpeg, None, session_path)
