"""RUN_DIR の fitom_hw.dll でプロファイルを開き、最初のインターフェースの最初のスロットを HWPlugin_Reset でリセットする。

    py plugreset.py RUN_DIR PROFILE [--pulse-us 1000]

FMEngineTest は HWPlugin_Reset を呼ばない。RE1 のマザーは開いてもチップをリセットしないので、鳴り続けた音（鍵を離しても
止まらない音色）が次の回の録音の頭に入る。録音を始める前に、これでチップを止める。RE1 の /IC はバスに共通なので、
マザーにつないだどのモジュールのチップもリセットされる。実機に送るので、走らせる前に利用者に一声かける。
"""
import argparse, ctypes, json, sys
from pathlib import Path

HW_RESULT = {0: 'HW_OK', -1: 'HW_ERR_NOT_FOUND', -2: 'HW_ERR_OPEN_FAILED', -3: 'HW_ERR_IO', -4: 'HW_ERR_INVALID_ARG'}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('run_dir')
    ap.add_argument('profile')
    ap.add_argument('--pulse-us', type=int, default=1000)
    a = ap.parse_args()
    run = Path(a.run_dir).resolve()
    profile = run / a.profile
    iface = json.loads(profile.read_text(encoding='utf-8'))['interfaces'][0]
    params = json.dumps({'type': iface['type'], 'slot': iface['slots'][0]['slot']})

    dll = ctypes.CDLL(str(run / 'fitom_hw.dll'))
    dll.HWPlugin_Init.argtypes = [ctypes.c_char_p]
    dll.HWPlugin_Init.restype = ctypes.c_int
    dll.HWPlugin_Open.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    dll.HWPlugin_Open.restype = ctypes.c_int
    dll.HWPlugin_Reset.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    dll.HWPlugin_Reset.restype = ctypes.c_int
    dll.HWPlugin_Close.argtypes = [ctypes.c_void_p]
    dll.HWPlugin_Close.restype = None
    dll.HWPlugin_Shutdown.argtypes = []
    dll.HWPlugin_Shutdown.restype = None

    def name(r):
        return HW_RESULT.get(r, str(r))

    r = dll.HWPlugin_Init(str(profile).encode('utf-8'))
    print(f'HWPlugin_Init({profile.name}) = {name(r)}')
    if r != 0:
        sys.exit(1)
    try:
        h = ctypes.c_void_p()
        r = dll.HWPlugin_Open(params.encode('utf-8'), ctypes.byref(h))
        print(f'HWPlugin_Open({params}) = {name(r)}')
        if r != 0:
            sys.exit(1)
        r = dll.HWPlugin_Reset(h, a.pulse_us)
        print(f'HWPlugin_Reset({a.pulse_us} us) = {name(r)}')
        dll.HWPlugin_Close(h)
        if r != 0:
            sys.exit(1)
    finally:
        dll.HWPlugin_Shutdown()


if __name__ == '__main__':
    main()
