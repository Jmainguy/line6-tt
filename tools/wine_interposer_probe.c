#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int (__cdecl *interposer_init_fn)(void);
typedef int (__cdecl *interposer_cleanup_fn)(void);
typedef int (__cdecl *interposer_get_descriptor_count_fn)(uint32_t *, uint32_t *);
typedef int (__cdecl *interposer_get_descriptors_fn)(void *, uint32_t);
typedef int (__cdecl *interposer_open_pipe_fn)(uint32_t, uint32_t *);
typedef int (__cdecl *interposer_close_pipe_fn)(uint32_t);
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

static int hook_find_path(HMODULE module)
{
    unsigned char *target = (unsigned char *)module + 0x13310;
    DWORD old_protect;
    intptr_t displacement;
    if (!VirtualProtect(target, 6, PAGE_EXECUTE_READWRITE, &old_protect))
        return 0;
    target[0] = 0xe9;
    displacement = (unsigned char *)wine_find_path_entry - (target + 5);
    *(int32_t *)(target + 1) = (int32_t)displacement;
    target[5] = 0x90;
    VirtualProtect(target, 6, old_protect, &old_protect);
    FlushInstructionCache(GetCurrentProcess(), target, 6);
    return 1;
}

/* Wine 11's SETUPAPI CM_Get_Parent is a stub. Interposer uses it only while
 * matching a USB interface devnode to the device devnode it already selected.
 * At that call site ESI holds the selected DEVINST. Returning it as the parent
 * lets the rest of Interposer perform its normal VID/PID/config validation. */
__attribute__((naked)) static DWORD WINAPI interposer_cm_get_parent(
    DWORD *parent, DWORD child, ULONG flags)
{
    (void)parent;
    (void)child;
    (void)flags;
    __asm__ volatile("movl 4(%esp), %eax\n\t"
                     "movl %esi, (%eax)\n\t"
                     "xorl %eax, %eax\n\t"
                     "ret $12");
}

static int patch_cm_get_parent(HMODULE module)
{
    /* Interposer.dll 2.5.0.0 IAT slot, RVA established from its PE imports. */
    void **slot = (void **)((unsigned char *)module + 0x180e4);
    DWORD old_protect;
    if (!VirtualProtect(slot, sizeof(*slot), PAGE_READWRITE, &old_protect))
        return 0;
    *slot = (void *)interposer_cm_get_parent;
    VirtualProtect(slot, sizeof(*slot), old_protect, &old_protect);
    FlushInstructionCache(GetCurrentProcess(), slot, sizeof(*slot));
    return 1;
}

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
    size_t needle_bytes = sizeof(needle);
    for (size_t i = 0; i + needle_bytes <= nt->OptionalHeader.SizeOfImage; ++i) {
        if (!memcmp(base + i, needle, needle_bytes)) {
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

int main(void)
{
    HMODULE module = LoadLibraryW(
        L"C:\\ProgramData\\Line 6\\Interposer\\Interposer.dll");
    if (!module) {
        fprintf(stderr, "LoadLibrary failed: %lu\n", GetLastError());
        return 1;
    }
    if (!patch_cm_get_parent(module)) {
        fprintf(stderr, "CM_Get_Parent compatibility patch failed: %lu\n",
                GetLastError());
        return 3;
    }
    if (!hook_find_path(module)) {
        fprintf(stderr, "find-path trace hook failed: %lu\n", GetLastError());
        return 4;
    }
    /* Wine does not currently resolve a named device-interface reference
     * string on CreateFile.  The callback endpoint is serviced by the same
     * shim device, so make the backend open a second handle to the root path. */
    if (!patch_backend_callback_path()) {
        fprintf(stderr, "backend callback-path compatibility patch failed\n");
        return 5;
    }
    interposer_init_fn init = NULL;
    interposer_cleanup_fn cleanup = NULL;
    interposer_get_descriptor_count_fn get_count = NULL;
    interposer_get_descriptors_fn get_descriptors = NULL;
    interposer_open_pipe_fn open_pipe = NULL;
    interposer_close_pipe_fn close_pipe = NULL;
    FARPROC proc = GetProcAddress(module, "InterposerInit");
    memcpy(&init, &proc, sizeof(init));
    proc = GetProcAddress(module, "InterposerCleanup");
    memcpy(&cleanup, &proc, sizeof(cleanup));
    proc = GetProcAddress(module, "InterposerGetDescriptorCount");
    memcpy(&get_count, &proc, sizeof(get_count));
    proc = GetProcAddress(module, "InterposerGetDescriptors");
    memcpy(&get_descriptors, &proc, sizeof(get_descriptors));
    proc = GetProcAddress(module, "InterposerOpenPipe");
    memcpy(&open_pipe, &proc, sizeof(open_pipe));
    proc = GetProcAddress(module, "InterposerClosePipe");
    memcpy(&close_pipe, &proc, sizeof(close_pipe));
    if (!init || !cleanup || !get_count || !get_descriptors || !open_pipe ||
        !close_pipe) {
        fprintf(stderr, "missing Interposer export\n");
        FreeLibrary(module);
        return 2;
    }

    int status = init();
    printf("InterposerInit=%d\n", status);
    uint32_t count = 0, descriptor_size = 0;
    for (unsigned attempt = 0; attempt < 300; ++attempt) {
        status = get_count(&count, &descriptor_size);
        if (status || count)
            break;
        Sleep(100);
    }
    printf("InterposerGetDescriptorCount=%d count=%lu size=%lu\n", status,
           (unsigned long)count, (unsigned long)descriptor_size);
    if (!status && count && descriptor_size) {
        uint32_t bytes = count * descriptor_size;
        unsigned char *descriptors = calloc(1, bytes);
        if (descriptors) {
            status = get_descriptors(descriptors, bytes);
            printf("InterposerGetDescriptors=%d\n", status);
            for (uint32_t i = 0; i < count; ++i) {
                const unsigned char *item = descriptors + i * descriptor_size;
                printf("descriptor[%lu] first64=", (unsigned long)i);
                for (uint32_t j = 0; j < 64 && j < descriptor_size; ++j)
                    printf("%02x", item[j]);
                putchar('\n');
                printf("descriptor[%lu] full=", (unsigned long)i);
                for (uint32_t j = 0; j < descriptor_size; ++j)
                    printf("%02x", item[j]);
                putchar('\n');
            }
            /* The public record begins with its byte size followed by the
             * scalar key consumed by InterposerOpenPipe.  Passing the record
             * address happens to compile, but cannot match an internal
             * device and returns -103. */
            uint32_t pipe = 0;
            uint32_t device_key = 0;
            if (descriptor_size >= 8)
                memcpy(&device_key, descriptors + 4, sizeof(device_key));
            status = open_pipe(device_key, &pipe);
            printf("InterposerOpenPipe(key=%lu)=%d pipe=%lu\n",
                   (unsigned long)device_key, status,
                   (unsigned long)pipe);
            if (!status && pipe)
                printf("InterposerClosePipe=%d\n", close_pipe(pipe));
            free(descriptors);
        }
    }
    printf("InterposerCleanup=%d\n", cleanup());
    FreeLibrary(module);
    return 0;
}
