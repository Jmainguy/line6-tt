#include <windows.h>
#include <newdev.h>
#include <stdio.h>

int wmain(int argc, wchar_t **argv)
{
    if (argc != 2) {
        fwprintf(stderr, L"usage: install_driver.exe Z:\\absolute\\driver.inf\n");
        return 2;
    }
    BOOL reboot = FALSE;
    if (!UpdateDriverForPlugAndPlayDevicesW(
            NULL, L"USB\\VID_0E41&PID_5064", argv[1],
            INSTALLFLAG_FORCE, &reboot)) {
        fwprintf(stderr, L"UpdateDriverForPlugAndPlayDevicesW failed: %lu\n",
                 GetLastError());
        return 1;
    }
    wprintf(L"driver installed; reboot=%d\n", reboot);
    return 0;
}
