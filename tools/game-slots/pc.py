"""What game.py needs from Windows: the running processes, starting and ending them, and free memory."""
import ctypes
import os
import signal
import subprocess
from ctypes import wintypes
from dataclasses import dataclass


@dataclass(frozen=True)
class Process:
    pid: int
    parent: int
    name: str           # in lower case, without .exe
    started: int = 0    # with the pid, tells a process from a later one that got the same pid


class Entry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG),
                ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]


class Memory(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD)] + [(n, ctypes.c_ulonglong) for n in (
        "total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "free_extended")]


def kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = k.OpenProcess.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    return k


def times(k, pid):
    """When it started and the CPU seconds it has used, or (0, 0.0) if Windows doesn't tell."""
    handle = k.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0, 0.0
    try:
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(handle, *map(ctypes.byref, t)):
            return 0, 0.0
        created, _, system, user = ((f.dwHighDateTime << 32) + f.dwLowDateTime for f in t)
        return created, (system + user) / 1e7
    finally:
        k.CloseHandle(handle)


class PC:
    def processes(self, names):
        """The running processes with these names."""
        k = kernel()
        snapshot = k.CreateToolhelp32Snapshot(2, 0)     # TH32CS_SNAPPROCESS
        if snapshot in (None, ctypes.c_void_p(-1).value):
            raise ctypes.WinError(ctypes.get_last_error())
        found = []
        try:
            entry = Entry(size=ctypes.sizeof(Entry))
            more = k.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                name = entry.name.lower().removesuffix(".exe")
                if name in names:
                    found.append(Process(entry.pid, entry.parent, name, times(k, entry.pid)[0]))
                more = k.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            k.CloseHandle(snapshot)
        return found

    def cpu(self, pid):
        return times(kernel(), pid)[1]

    def start(self, command, folder, env=None):
        """Returns the pid."""
        return subprocess.Popen(command, cwd=folder, env={**os.environ, **(env or {})}, creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid

    def start_apart(self, command, folder, by_service=False):
        """Starts a program outside the job that this one runs in, so that it outlives the terminal. Returns the pid.

        Mod Organizer starts its own programs with CREATE_BREAKAWAY_FROM_JOB. Inside a job that doesn't allow that, which
        some terminals use, it can start nothing and shows an error window. So this raises PermissionError there instead,
        unless Windows' management service may start it (by_service), which gets around that job."""
        if not by_service:
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_BREAKAWAY_FROM_JOB
            return subprocess.Popen(command, cwd=folder, creationflags=flags, close_fds=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
        script = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
                  "@{CommandLine = $env:SLOTS_COMMAND; CurrentDirectory = $env:SLOTS_FOLDER}; \"$($r.ReturnValue) $($r.ProcessId)\"")
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=60,
                             env={**os.environ, "SLOTS_COMMAND": subprocess.list2cmdline(command), "SLOTS_FOLDER": folder},
                             creationflags=subprocess.CREATE_NO_WINDOW)
        code, _, pid = out.stdout.strip().partition(" ")
        if code != "0" or not pid.isdigit():
            raise OSError(f"Windows didn't start {command[0]}: {out.stdout.strip()} {out.stderr.strip()[:300]}")
        return int(pid)

    def end(self, process):
        """Only if it is still the same process."""
        if process.started and process in self.processes({process.name}):
            try:
                os.kill(process.pid, signal.SIGTERM)    # on Windows this ends it at once
            except OSError:
                pass

    def free_memory(self):
        """In MB."""
        memory = Memory(size=ctypes.sizeof(Memory))
        kernel().GlobalMemoryStatusEx(ctypes.byref(memory))
        return memory.free >> 20

    def graphics(self):
        """GPU load in percent, video memory used and in all in MB, separated by commas."""
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
            return out.splitlines()[0].replace(" ", "")
        except (OSError, IndexError, subprocess.TimeoutExpired):
            return ",,"
