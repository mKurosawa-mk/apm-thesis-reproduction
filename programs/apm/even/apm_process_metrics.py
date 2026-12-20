"""Process-local resource counters for bounded research benchmarks."""
import os


if os.name == 'nt':
    import ctypes
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [('size',wintypes.DWORD),('faults',wintypes.DWORD)] + [
            (name,ctypes.c_size_t) for name in ('peak_working_set','working_set','peak_paged','paged',
                                              'peak_nonpaged','nonpaged','pagefile','peak_pagefile')]

    class IoCounters(ctypes.Structure):
        _fields_ = [(name,ctypes.c_uint64) for name in
                    ('read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]

    memory_info = ctypes.WinDLL('psapi').GetProcessMemoryInfo
    memory_info.argtypes = (wintypes.HANDLE,ctypes.POINTER(MemoryCounters),wintypes.DWORD)
    io_info = ctypes.WinDLL('kernel32').GetProcessIoCounters
    io_info.argtypes = (wintypes.HANDLE,ctypes.POINTER(IoCounters))

    def snapshot():
        memory, io = MemoryCounters(), IoCounters()
        memory.size = ctypes.sizeof(memory)
        this_process = wintypes.HANDLE(-1)
        data = {}
        if memory_info(this_process,ctypes.byref(memory),memory.size):
            data.update(working_set_bytes=memory.working_set,process_peak_working_set_bytes=memory.peak_working_set)
        if io_info(this_process,ctypes.byref(io)):
            data.update(process_read_bytes=io.read_bytes,process_write_bytes=io.write_bytes)
        return data
else:
    def snapshot():
        return {}
