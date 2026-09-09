#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

int wmain(int argc, wchar_t **argv)
{
    STARTUPINFOW startup = {.cb = sizeof(startup)};
    PROCESS_INFORMATION process = {0};
    SIZE_T dll_bytes;
    void *remote_path;
    HANDLE thread;
    HMODULE kernel32;
    FARPROC load_library;
    LPTHREAD_START_ROUTINE remote_load_library;
    static const wchar_t interposer_path[] =
        L"C:\\ProgramData\\Line 6\\Interposer\\Interposer.dll";

    if (argc != 3) {
        fwprintf(stderr, L"usage: %ls UPDATER_EXE FIX_DLL\n", argv[0]);
        return 2;
    }
    if (!CreateProcessW(argv[1], NULL, NULL, NULL, FALSE, CREATE_SUSPENDED,
                        NULL, NULL, &startup, &process)) {
        fwprintf(stderr, L"CreateProcess failed: %lu\n", GetLastError());
        return 3;
    }
    dll_bytes = (wcslen(argv[2]) + 1) * sizeof(wchar_t);
    remote_path = VirtualAllocEx(process.hProcess, NULL, dll_bytes,
                                 MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote_path ||
        !WriteProcessMemory(process.hProcess, remote_path, argv[2], dll_bytes,
                            NULL)) {
        fwprintf(stderr, L"write DLL path failed: %lu\n", GetLastError());
        TerminateProcess(process.hProcess, 4);
        return 4;
    }
    kernel32 = GetModuleHandleW(L"kernel32.dll");
    load_library = GetProcAddress(kernel32, "LoadLibraryW");
    memcpy(&remote_load_library, &load_library, sizeof(remote_load_library));
    thread = CreateRemoteThread(process.hProcess, NULL, 0, remote_load_library,
                                remote_path, 0, NULL);
    if (!thread) {
        fwprintf(stderr, L"CreateRemoteThread failed: %lu\n", GetLastError());
        TerminateProcess(process.hProcess, 5);
        return 5;
    }
    WaitForSingleObject(thread, INFINITE);
    CloseHandle(thread);
    dll_bytes = sizeof(interposer_path);
    remote_path = VirtualAllocEx(process.hProcess, NULL, dll_bytes,
                                 MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote_path ||
        !WriteProcessMemory(process.hProcess, remote_path, interposer_path,
                            dll_bytes, NULL)) {
        fwprintf(stderr, L"write Interposer path failed: %lu\n", GetLastError());
        TerminateProcess(process.hProcess, 6);
        return 6;
    }
    thread = CreateRemoteThread(process.hProcess, NULL, 0, remote_load_library,
                                remote_path, 0, NULL);
    if (!thread) {
        fwprintf(stderr, L"load Interposer failed: %lu\n", GetLastError());
        TerminateProcess(process.hProcess, 7);
        return 7;
    }
    WaitForSingleObject(thread, INFINITE);
    CloseHandle(thread);
    Sleep(500);
    ResumeThread(process.hThread);
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD exit_code = 0;
    GetExitCodeProcess(process.hProcess, &exit_code);
    CloseHandle(process.hProcess);
    return (int)exit_code;
}
