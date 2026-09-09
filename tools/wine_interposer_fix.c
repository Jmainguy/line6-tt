#include <windows.h>
#include <stdint.h>
#include <string.h>

static int patch_backend_callback_path(void)
{
    HMODULE module = LoadLibraryW(L"C:\\windows\\SysWOW64\\InterposerBackEnd.dll");
    static const wchar_t needle[] = L"\\InterposerCallbackDevice";
    if (!module)
        return 0;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)module;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)((const char *)module +
                                                            dos->e_lfanew);
    unsigned char *base = (unsigned char *)module;
    for (size_t i = 0; i + sizeof(needle) <= nt->OptionalHeader.SizeOfImage; ++i) {
        if (!memcmp(base + i, needle, sizeof(needle))) {
            DWORD old_protect;
            if (!VirtualProtect(base + i, sizeof(wchar_t), PAGE_READWRITE,
                                &old_protect))
                return 0;
            *(wchar_t *)(base + i) = L'\0';
            VirtualProtect(base + i, sizeof(wchar_t), old_protect,
                           &old_protect);
            return 1;
        }
    }
    return 0;
}

__attribute__((used)) static BOOL __cdecl wine_find_path(void *guid,
                                                         DWORD devinst,
                                                         wchar_t *path)
{
    (void)guid;
    if (devinst != 0)
        return FALSE;
    lstrcpynW(path,
              L"\\\\?\\usb#vid_0e41&pid_5064#512&512&1&8"
              L"#{a5dcbf10-6530-11d2-901f-00c04fb951ed}",
              256);
    return TRUE;
}

__attribute__((naked)) static void wine_find_path_entry(void)
{
    __asm__ volatile("pushl 4(%esp)\n\t"
                     "pushl %edx\n\t"
                     "pushl %ecx\n\t"
                     "call _wine_find_path\n\t"
                     "addl $12, %esp\n\t"
                     "ret");
}

static DWORD WINAPI install_patch(void *unused)
{
    HMODULE module = NULL;
    unsigned char *target;
    DWORD old_protect;
    intptr_t displacement;
    (void)unused;

    for (unsigned attempt = 0; attempt < 600 && !module; ++attempt) {
        module = GetModuleHandleW(L"Interposer.dll");
        if (!module)
            Sleep(100);
    }
    if (!module)
        return 1;

    target = (unsigned char *)module + 0x13310;
    if (!VirtualProtect(target, 6, PAGE_EXECUTE_READWRITE, &old_protect))
        return 2;
    target[0] = 0xe9;
    displacement = (unsigned char *)wine_find_path_entry - (target + 5);
    *(int32_t *)(target + 1) = (int32_t)displacement;
    target[5] = 0x90;
    VirtualProtect(target, 6, old_protect, &old_protect);
    FlushInstructionCache(GetCurrentProcess(), target, 6);
    return patch_backend_callback_path() ? 0 : 3;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, void *reserved)
{
    (void)instance;
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        HANDLE thread = CreateThread(NULL, 0, install_patch, NULL, 0, NULL);
        if (thread)
            CloseHandle(thread);
    }
    return TRUE;
}
