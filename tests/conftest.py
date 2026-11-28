import pytest


# How execnet starts a worker of pytest-xdist: the worker runs this line, and the line evaluates the one it reads from its
# standard input, which `gateway_bootstrap.sendexec` writes. Every reader in execnet 2.1.2 evaluates it so (popen, ssh,
# vagrant and its socket server).
EXECNET_WORKER_LINE = "import sys;exec(eval(sys.stdin.readline()))"


def send_execnet_code_as_ascii() -> bool:
    """Have execnet write the code it sends a new worker as ASCII, so that a worker reads it right in any code page.

    `sendexec` writes the `repr` of the code as UTF-8, and the worker reads it from a pipe in the locale encoding. In code
    page 949, the default of Korean Windows, the path of this checkout's `.venv` came out wrong when it held Hangul (the
    Desktop that OneDrive keeps as `바탕 화면`): the worker ended at once with a UnicodeEncodeError, and `pytest -n auto`
    stopped before a test ran (`EOFError: expected 1 bytes, got 0`; execnet 2.1.2, the newest release). Written with
    `ascii`, the line holds escapes in place of those characters, reads the same in every code page and evaluates to the
    same code. For code that is ASCII, as it is under an ASCII path, `ascii` and `repr` write the same bytes: nothing
    changes there. Left alone, returning False, where execnet is not installed or starts its workers with another line.

    Here, with no import of the suite, because `test_timing.py` runs a copy of this file on its own.
    """
    try:
        from execnet import gateway_bootstrap, gateway_io
    except ImportError:
        return False
    if getattr(gateway_io, "popen_bootstrapline", None) != EXECNET_WORKER_LINE or not hasattr(gateway_bootstrap, "sendexec"):
        return False

    def sendexec(io, *sources: str) -> None:
        io.write((ascii("\n".join(sources)) + "\n").encode("ascii"))

    gateway_bootstrap.sendexec = sendexec
    return True


# A failed timing test is run up to twice more, a second apart, and passes if one of the runs does: a stall of the shared CI runner
# fails one run, code that became slow fails all three. Only a timing test, and not one marked `no_rerun` (it starts processes
# or threads and checks how they end): elsewhere a second chance would hide a real bug that shows up only sometimes. At most 10
# reruns in a session: when code that became slow fails many timing tests at once, the rest fail on their first run instead of
# tripling a step that would then run into the job's time limit and lose its report. The failure of every attempt that was run
# again is printed, so a rerun that passed still shows what went wrong (Pinned by: test_timing.py::TestTimingTestsAreRunAgain).
TIMING_RERUNS = 2
TIMING_RERUN_DELAY = 1.0
TIMING_MAX_RERUNS = 10


def pytest_configure(config):
    # Before pytest-xdist starts its workers (`pytest_sessionstart`): their code is sent as ASCII, so that they start
    # under a path that is not ASCII in any code page (Pinned by: test_xdist_workers.py::TestXdistWorkers).
    send_execnet_code_as_ascii()
    if config.pluginmanager.hasplugin("rerunfailures"):
        if config.option.max_suite_reruns is None:
            config.option.max_suite_reruns = TIMING_MAX_RERUNS
        config.option.rerun_show_tracebacks = True


def pytest_collection_modifyitems(config, items):
    if not config.pluginmanager.hasplugin("rerunfailures"):  # switched off (`-p no:rerunfailures`): every run counts
        return
    for item in items:
        if item.get_closest_marker("timing") is not None and item.get_closest_marker("no_rerun") is None:
            item.add_marker(pytest.mark.flaky(reruns=TIMING_RERUNS, reruns_delay=TIMING_RERUN_DELAY))


def run_at_full_speed() -> bool:
    """Ask Windows to run this process at the speed it can, out of EcoQoS; True where it was asked.

    Windows 11 gives a process in the background, such as one whose terminal lost the focus or one started by an editor,
    a low quality of service, and on a hybrid CPU it runs such a process on its efficiency cores. The bounds in seconds of
    the timing tests hold on a performance core, which is what CI's runners have, and lose that much of their margin
    there.
    Measured on an Intel Core Ultra 7 155H, for one case of `test_rtf.py`: 3.3 s on a performance core, 6.6 s on an
    efficiency core and 8.3 s on a low-power one. Left to the scheduler under VS Code it took 6.5 to 7.3 s, moving between
    them, and 3.25 s with the process opted out (`PROCESS_POWER_THROTTLING_EXECUTION_SPEED` controlled and off, as Windows
    documents for a process that is to run at high performance). The whole timing suite took 26 minutes there and 15
    opted out, both passing; the runs in which five tests failed, by 2% to 43%, took 50 and 90 minutes while other work
    ran on the machine.

    It is a request about this process only: no core is reserved, nothing it starts inherits it, and on a CPU of one kind
    of core it changes no placement. It is made in every process of a run, the workers of pytest-xdist too. Elsewhere, and
    where Windows has no such setting (before Windows 10 1709), nothing is done.
    """
    import sys

    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.SetProcessInformation.restype = wintypes.BOOL
        kernel32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        state = PowerThrottling(POWER_THROTTLING_VERSION, EXECUTION_SPEED, 0)   # controlled, and not throttled
        return bool(kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), PROCESS_POWER_THROTTLING,
                                                   ctypes.byref(state), ctypes.sizeof(state)))
    except (OSError, AttributeError):
        return False


PROCESS_POWER_THROTTLING = 4   # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
POWER_THROTTLING_VERSION = 1
EXECUTION_SPEED = 0x1          # PROCESS_POWER_THROTTLING_EXECUTION_SPEED


def pytest_sessionstart(session):
    # Before any test is timed (Pinned by: test_timing.py::TestFullSpeed).
    run_at_full_speed()
