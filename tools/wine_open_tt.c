#include <windows.h>
#include <stdio.h>

int wmain(void)
{
    static const wchar_t path[] =
        L"\\\\?\\usb#vid_0e41&pid_5064#512&512&1&8#{a5dcbf10-6530-11d2-901f-00c04fb951ed}";
    HANDLE handle = CreateFileW(path, GENERIC_READ | GENERIC_WRITE,
                                FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                                OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (handle == INVALID_HANDLE_VALUE) {
        fwprintf(stderr, L"CreateFileW(%ls) failed: %lu\n", path, GetLastError());
        return 1;
    }
    wprintf(L"opened %ls\n", path);
    CloseHandle(handle);
    return 0;
}
