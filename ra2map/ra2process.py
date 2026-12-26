"""Narrow Windows reader for the local original RA2 1.006 campaign executable."""
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
from pathlib import Path

IMAGE_HASH = 'fe67fdac5073530a79baec14c4e072b5e7e4c0c462cee9659870c5330e9e6e3e'


def game_image(directory=None):
    if directory is None:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Westwood\Red Alert 2',
                            access=winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as key:
            folder = Path(winreg.QueryValueEx(key, 'InstallPath')[0])
        directory = folder.parent if folder.suffix.lower() == '.exe' else folder
    path = (Path(directory) / 'game.exe').resolve(strict=True)
    if path.name.lower() != 'game.exe' or hashlib.sha256(path.read_bytes()).hexdigest() != IMAGE_HASH:
        raise ValueError('该 game.exe 不是已校准的原版 1.006，未采集')
    return path


class _Entry(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('usage', wt.DWORD), ('pid', wt.DWORD),
                ('heap', ct.c_size_t), ('module', wt.DWORD), ('threads', wt.DWORD),
                ('parent', wt.DWORD), ('priority', wt.LONG), ('flags', wt.DWORD),
                ('name', wt.WCHAR * 260)]


def _windows():
    api = ct.WinDLL('kernel32', use_last_error=True)
    size_ptr = ct.POINTER(ct.c_size_t)
    signatures = {
        'CreateToolhelp32Snapshot': (wt.HANDLE, wt.DWORD, wt.DWORD),
        'Process32FirstW': (wt.BOOL, wt.HANDLE, ct.POINTER(_Entry)),
        'Process32NextW': (wt.BOOL, wt.HANDLE, ct.POINTER(_Entry)),
        'OpenProcess': (wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD),
        'QueryFullProcessImageNameW': (wt.BOOL, wt.HANDLE, wt.DWORD, wt.LPWSTR, wt.LPDWORD),
        'ReadProcessMemory': (wt.BOOL, wt.HANDLE, wt.LPCVOID, wt.LPVOID, ct.c_size_t, size_ptr),
        'GetExitCodeProcess': (wt.BOOL, wt.HANDLE, wt.LPDWORD),
        'CloseHandle': (wt.BOOL, wt.HANDLE),
    }
    for name, (result, *args) in signatures.items():
        function = getattr(api, name)
        function.restype, function.argtypes = result, args
    return api


def _game_ids(api):
    snapshot = api.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if snapshot == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        entry = _Entry()
        entry.size = ct.sizeof(entry)
        ids = []
        ok = api.Process32FirstW(snapshot, ct.byref(entry))
        while ok:
            if entry.name.lower() == 'game.exe':
                ids.append(entry.pid)
            ok = api.Process32NextW(snapshot, ct.byref(entry))
        return ids
    finally:
        api.CloseHandle(snapshot)


class CampaignProcess:
    def __init__(self, api, handle, pid):
        self.api, self.handle, self.pid = api, handle, pid

    @classmethod
    def find(cls, image):
        api = _windows()
        for pid in _game_ids(api):
            # PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ
            handle = api.OpenProcess(0x1010, False, pid)
            if not handle:
                continue
            try:
                buf = ct.create_unicode_buffer(32768)
                size = wt.DWORD(len(buf))
                if (api.QueryFullProcessImageNameW(handle, 0, buf, ct.byref(size))
                        and Path(buf.value) == image and game_image(image.parent) == image):
                    result = cls(api, handle, pid)
                    handle = None
                    return result
            finally:
                if handle:
                    api.CloseHandle(handle)
        return None

    def running(self):
        code = wt.DWORD()
        return bool(self.api.GetExitCodeProcess(self.handle, ct.byref(code))) and code.value == 259

    def close(self):
        self.api.CloseHandle(self.handle)

    def read(self, address, length):
        if not (0x10000 <= address < 0x80000000 and 0 < length <= 65536):
            raise ValueError('对象引用或长度无效')
        data = ct.create_string_buffer(length)
        count = ct.c_size_t()
        if not self.api.ReadProcessMemory(self.handle, address, data, length, ct.byref(count)):
            raise ct.WinError(ct.get_last_error())
        if count.value != length:
            raise ValueError('游戏正在切换场景')
        return data.raw
