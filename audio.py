"""Records computer sound and the microphone to files next to the screen recording (Windows, macOS).

Every sample is timed with time.perf_counter(). FFmpeg (-copyts) stamps video frames with the same clock on macOS
and with time.time() on Windows, so a track remembers its start on both.
"""
import array
import shutil
import struct
import subprocess
import sys
import threading
import time

from lang import tr

MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
RATE = 48000
FRAME = 8  # bytes: stereo, 32-bit float
# sizes of 0xFFFFFFFF: the file can be opened even after a crash, nothing has to be patched at the end
WAV_HEADER = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 0xFFFFFFFF, b"WAVE", b"fmt ", 16, 3, 2, RATE, RATE * FRAME,
                         FRAME, 32, b"data", 0xFFFFFFFF)


class Track:
    """A sound file in which the position of a sample always matches its time."""

    def __init__(self, path):
        self.path = path
        self.start, self.wall_start = time.perf_counter(), time.time()
        self.frames = 0
        self.error = None
        self.recorded = False  # whether the source delivered at least one sample
        self.lock = threading.Lock()
        self.file = open(path, "wb")
        self.file.write(WAV_HEADER)

    def write(self, data, when):
        """data: stereo float32 samples, when: time of the first one."""
        with self.lock:
            if self.file.closed:
                return
            gap = round((when - self.start) * RATE) - self.frames
            if abs(gap) > RATE // 20:  # silence without data, a device change or clocks drifting apart
                if gap < 0:
                    data = data[-gap * FRAME:]
                self._silence(gap)
            self.recorded = True
            self.file.write(data)
            self.frames += len(data) // FRAME

    def _silence(self, frames):
        while frames > 0:
            part = min(frames, RATE)
            self.file.write(bytes(part * FRAME))
            self.frames += part
            frames -= part

    def close(self):
        with self.lock:
            self._silence(round((time.perf_counter() - self.start) * RATE) - self.frames)
            self.file.close()


def stereo(left, right):
    out = array.array("f", bytes(len(left) * 8))
    out[0::2], out[1::2] = left, right
    return out.tobytes()


def start(system_audio, microphone, raw):
    """Starts recording the chosen sources to files next to raw."""
    sources = [(SystemAudio, ".system.wav")] * (system_audio and SYSTEM_AUDIO)
    sources += [(Microphone, ".microphone.wav")] * microphone
    return [cls(raw.with_name(raw.name.removesuffix(".raw.mkv") + suffix)) for cls, suffix in sources]


if MAC:
    import AVFoundation as AV
    import CoreMedia as CM
    import libdispatch
    import objc
    from Foundation import NSObject

    try:  # ScreenCaptureKit has system sound only since macOS 13
        import ScreenCaptureKit as SC
        SYSTEM_AUDIO = SC.SCStreamConfiguration.instancesRespondToSelector_("setCapturesAudio:")
    except (ImportError, AttributeError):
        SYSTEM_AUDIO = False

    def samples(buffer):
        block = CM.CMSampleBufferGetDataBuffer(buffer)
        status, data = CM.CMBlockBufferCopyDataBytes(block, 0, CM.CMBlockBufferGetDataLength(block), None)
        if status:
            raise OSError(f"CoreMedia {status}")
        return array.array("f", bytes(data)), CM.CMTimeGetSeconds(CM.CMSampleBufferGetPresentationTimeStamp(buffer))

    class SystemOutput(NSObject, protocols=[objc.protocolNamed(name) for name in
                                            ("SCStreamOutput", "SCStreamDelegate") if SYSTEM_AUDIO]):
        def stream_didOutputSampleBuffer_ofType_(self, stream, buffer, kind):
            if kind == 1 and CM.CMSampleBufferGetNumSamples(buffer):  # 1: audio
                data, when = samples(buffer)  # the whole left channel first, then the whole right one
                half = len(data) // 2
                self.track.write(stereo(data[:half], data[half:]), when)

        def stream_didStopWithError_(self, stream, error):
            self.track.error = str(error.localizedDescription())

    class MicrophoneOutput(NSObject, protocols=[objc.protocolNamed("AVCaptureAudioDataOutputSampleBufferDelegate")]):
        def captureOutput_didOutputSampleBuffer_fromConnection_(self, output, buffer, connection):
            if CM.CMSampleBufferGetNumSamples(buffer):
                data, when = samples(buffer)
                self.track.write(stereo(data, data), when)

    class SystemAudio(Track):
        def __init__(self, path):
            super().__init__(path)
            self.stream = None
            self.output = SystemOutput.alloc().init()
            self.output.track = self
            SC.SCShareableContent.getShareableContentWithCompletionHandler_(self._begin)

        def _begin(self, content, error):
            if error or not content.displays():
                self.error = str(error.localizedDescription()) if error else "?"
                return
            config = SC.SCStreamConfiguration.alloc().init()
            config.setCapturesAudio_(True)
            config.setSampleRate_(RATE)
            config.setChannelCount_(2)
            config.setWidth_(2)  # the picture from here is not used
            config.setHeight_(2)
            stream = SC.SCStream.alloc().initWithFilter_configuration_delegate_(
                SC.SCContentFilter.alloc().initWithDisplay_excludingWindows_(content.displays()[0], []),
                config, self.output)
            ok, error = stream.addStreamOutput_type_sampleHandlerQueue_error_(self.output, 1, None, None)
            if not ok:
                self.error = str(error.localizedDescription())
                return
            with self.lock:
                if self.file.closed:  # the recording ended before the system answered
                    return
                self.stream = stream
            stream.startCaptureWithCompletionHandler_(self._started)

        def _started(self, error):
            if error:
                self.error = str(error.localizedDescription())

        def close(self):
            super().close()
            if self.stream and not self.error:
                self.stream.stopCaptureWithCompletionHandler_(lambda error: None)

    class Microphone(Track):
        def __init__(self, path):
            super().__init__(path)
            self.session = None
            status = AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeAudio)
            device = AV.AVCaptureDevice.defaultDeviceWithMediaType_(AV.AVMediaTypeAudio)
            if status != 3 or not device:  # 3: authorized
                self.error = tr("no microphone found") if status == 3 else tr("no permission to use the microphone")
                return
            source, error = AV.AVCaptureDeviceInput.deviceInputWithDevice_error_(device, None)
            if not source:
                self.error = str(error.localizedDescription())
                return
            output = AV.AVCaptureAudioDataOutput.alloc().init()
            output.setAudioSettings_({
                "AVFormatIDKey": int.from_bytes(b"lpcm", "big"), "AVSampleRateKey": RATE, "AVNumberOfChannelsKey": 1,
                "AVLinearPCMBitDepthKey": 32, "AVLinearPCMIsFloatKey": True, "AVLinearPCMIsBigEndianKey": False,
                "AVLinearPCMIsNonInterleaved": False})
            self.output = MicrophoneOutput.alloc().init()
            self.output.track = self
            output.setSampleBufferDelegate_queue_(
                self.output, libdispatch.dispatch_queue_create(b"local.dumpy.microphone", None))
            self.session = AV.AVCaptureSession.alloc().init()
            self.session.addInput_(source)
            self.session.addOutput_(output)
            threading.Thread(target=self.session.startRunning, daemon=True).start()  # takes a moment

        def close(self):
            super().close()
            if self.session:
                self.session.stopRunning()

    def ask_for_microphone(on_denied):
        """Asks for permission; if denied, calls on_denied (from any thread)."""
        AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AV.AVMediaTypeAudio, lambda granted: None if granted else on_denied())

elif LINUX:
    SYSTEM_AUDIO = bool(shutil.which("parec") and shutil.which("pactl"))

    def _default_device(is_monitor):
        cmd = ["pactl", "get-default-sink" if is_monitor else "get-default-source"]
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if r.returncode or not r.stdout.strip():
            return None
        name = r.stdout.strip()
        return f"{name}.monitor" if is_monitor else name

    class PulseCapture(Track):
        IS_MONITOR = False

        def __init__(self, path):
            super().__init__(path)
            self.proc = None
            self.done = threading.Event()
            if not shutil.which("parec"):
                self.error = tr("parec not found (install pipewire-pulse or pulseaudio-utils)")
                return
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

        def _loop(self):
            device = _default_device(self.IS_MONITOR) if shutil.which("pactl") else None
            if self.IS_MONITOR and not device:
                self.error = tr("no speakers or headphones found")
                return
            cmd = ["parec", "--format=float32le", f"--rate={RATE}", "--channels=2", "--latency-msec=50"]
            if device:
                cmd += ["-d", device]
            try:
                self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                             stdin=subprocess.DEVNULL)
            except OSError as e:
                self.error = str(e)
                return
            chunk = RATE // 20 * FRAME  # 50 ms
            try:
                while not self.done.is_set():
                    data = self.proc.stdout.read(chunk)
                    if not data:
                        break
                    self.write(data, time.perf_counter() - len(data) / (RATE * FRAME))
            finally:
                if self.proc and self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                if self.proc and self.proc.returncode and not self.done.is_set():
                    err = self.proc.stderr.read().decode(errors="replace").strip()
                    self.error = err or (tr("no speakers or headphones found") if self.IS_MONITOR
                                         else tr("no microphone found"))

        def close(self):
            self.done.set()
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
            if hasattr(self, "thread"):
                self.thread.join(3)
            super().close()

    class SystemAudio(PulseCapture):
        IS_MONITOR = True

    class Microphone(PulseCapture):
        IS_MONITOR = False

    def ask_for_microphone(on_denied):
        pass  # PipeWire/PulseAudio does not require a separate prompt

else:
    import ctypes
    import uuid
    from ctypes import wintypes

    SYSTEM_AUDIO = True
    ole32 = ctypes.OleDLL("ole32")  # OleDLL raises COM errors as OSError
    ole32.CoTaskMemFree.argtypes, ole32.CoTaskMemFree.restype = [ctypes.c_void_p], None

    def guid(text):
        return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)

    ENUMERATOR = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
    IENUMERATOR = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
    IAUDIO_CLIENT = guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
    ICAPTURE_CLIENT = guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
    # WAVEFORMATEX: 32-bit float stereo; Windows converts the device's format to it
    FORMAT = struct.pack("<HHIIHHH", 3, 2, RATE, RATE * FRAME, FRAME, 32, 0)

    class Com(ctypes.c_void_p):
        """Pointer to a COM object; call invokes a method by its index in the table."""

        def call(self, index, *args, types=()):
            table = ctypes.cast(self, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            method = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])
            return method(self, *args)

        def release(self):
            if self:
                table = ctypes.cast(self, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(table[2])(self)
                self.value = None

    P, U32, I64 = ctypes.c_void_p, wintypes.DWORD, ctypes.c_longlong

    class Wasapi(Track):
        def __init__(self, path):
            super().__init__(path)
            self.done = threading.Event()
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

        def _loop(self):
            ole32.CoInitializeEx(None, 0)
            while not self.done.is_set():
                try:
                    self._capture()
                    self.error = None
                except OSError as e:  # unplugged headphones etc.: try again with the new device in a moment
                    self.error = self._explain(e)
                    self.done.wait(0.5)
            ole32.CoUninitialize()

        def _explain(self, e):
            code = e.winerror & 0xFFFFFFFF if e.winerror else 0
            if code == 0x80070005:  # E_ACCESSDENIED
                return tr("no permission to use the microphone")
            if code == 0x80070490:  # E_NOTFOUND
                return tr("no microphone found") if self.FLOW else tr("no speakers or headphones found")
            return str(e)

        def _default(self, enumerator):
            """(default device, its identifier)"""
            device, name = Com(), ctypes.c_void_p()
            enumerator.call(4, self.FLOW, 0, ctypes.byref(device), types=(U32, U32, P))
            try:
                device.call(5, ctypes.byref(name), types=(P,))
                text = ctypes.wstring_at(name)
                ole32.CoTaskMemFree(name)
                return device, text
            except BaseException:
                device.release()
                raise

        def _capture(self):
            """Records until the end or until the default device changes."""
            enumerator, device, client, capture = Com(), Com(), Com(), Com()
            try:
                ole32.CoCreateInstance(ENUMERATOR, None, 23, IENUMERATOR, ctypes.byref(enumerator))
                device, name = self._default(enumerator)
                device.call(3, IAUDIO_CLIENT, 23, None, ctypes.byref(client), types=(P, U32, P, P))
                # shared mode, AUTOCONVERTPCM | SRC_DEFAULT_QUALITY, 1 s buffer
                client.call(3, 0, self.FLAGS | 0x88000000, 10_000_000, 0, FORMAT, None,
                            types=(U32, U32, I64, I64, P, P))
                client.call(14, ICAPTURE_CLIENT, ctypes.byref(capture), types=(P, P))
                client.call(10)
                checked = time.perf_counter()
                while not self.done.wait(0.05):
                    self._read(capture)
                    if time.perf_counter() - checked > 1:
                        checked = time.perf_counter()
                        current, current_name = self._default(enumerator)
                        current.release()
                        if current_name != name:
                            return
                self._read(capture)
                client.call(11)
            finally:
                for obj in (capture, client, device, enumerator):
                    obj.release()

        def _read(self, capture):
            while True:
                data, frames, flags, when = ctypes.c_void_p(), U32(), U32(), ctypes.c_ulonglong()
                capture.call(5, ctypes.byref(frames), types=(P,))  # GetNextPacketSize
                if not frames.value:
                    return
                capture.call(3, ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags), None,
                             ctypes.byref(when), types=(P, P, P, P, P))
                size = frames.value * FRAME
                try:
                    sound = bytes(size) if flags.value & 2 else ctypes.string_at(data, size)  # 2: silence
                finally:
                    capture.call(4, frames.value, types=(U32,))
                # 4: wrong timestamp, samples then follow one another
                self.write(sound, self.start + self.frames / RATE if flags.value & 4 else when.value / 1e7)

        def close(self):
            self.done.set()
            self.thread.join(3)
            super().close()

    class SystemAudio(Wasapi):
        FLOW, FLAGS = 0, 0x20000  # speakers, AUDCLNT_STREAMFLAGS_LOOPBACK

    class Microphone(Wasapi):
        FLOW, FLAGS = 1, 0

    def ask_for_microphone(on_denied):
        pass  # Windows does not prompt for non-Store apps, the permission is in the privacy settings
