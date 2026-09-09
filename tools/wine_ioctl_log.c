#include <windows.h>
#include <setupapi.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    uint32_t code;
    uint32_t input_length;
    uint32_t output_length;
    unsigned char input[64];
} ioctl_log_entry;

typedef struct {
    uint32_t total;
    ioctl_log_entry entries[32];
} ioctl_log;

static const GUID usb_guid = {0xa5dcbf10, 0x6530, 0x11d2,
                              {0x90, 0x1f, 0x00, 0xc0, 0x4f, 0xb9, 0x51, 0xed}};

int main(void)
{
    HDEVINFO set = SetupDiGetClassDevsW(&usb_guid, NULL, NULL,
                                        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    SP_DEVICE_INTERFACE_DATA iface = {.cbSize = sizeof(iface)};
    for (DWORD index = 0; SetupDiEnumDeviceInterfaces(set, NULL, &usb_guid,
                                                       index, &iface); ++index) {
        DWORD bytes = 0;
        SetupDiGetDeviceInterfaceDetailW(set, &iface, NULL, 0, &bytes, NULL);
        PSP_DEVICE_INTERFACE_DETAIL_DATA_W detail = calloc(1, bytes);
        detail->cbSize = sizeof(*detail);
        if (!SetupDiGetDeviceInterfaceDetailW(set, &iface, detail, bytes, NULL,
                                              NULL))
            continue;
        if (!wcsstr(detail->DevicePath, L"vid_0e41&pid_5064"))
            continue;
        HANDLE handle = CreateFileW(detail->DevicePath, GENERIC_READ | GENERIC_WRITE,
                                    FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                                    OPEN_EXISTING, 0, NULL);
        ioctl_log log = {0};
        DWORD returned = 0;
        if (!DeviceIoControl(handle, 0x80002010, NULL, 0, &log, sizeof(log),
                             &returned, NULL)) {
            fprintf(stderr, "log query failed: %lu\n", GetLastError());
            return 2;
        }
        printf("total=%lu returned=%lu\n", (unsigned long)log.total,
               (unsigned long)returned);
        uint32_t start = log.total > 32 ? log.total - 32 : 0;
        for (uint32_t sequence = start; sequence < log.total; ++sequence) {
            ioctl_log_entry *entry = &log.entries[sequence % 32];
            printf("%lu code=%08lx in=%lu out=%lu data=",
                   (unsigned long)sequence, (unsigned long)entry->code,
                   (unsigned long)entry->input_length,
                   (unsigned long)entry->output_length);
            uint32_t count = entry->input_length < 64 ? entry->input_length : 64;
            for (uint32_t byte = 0; byte < count; ++byte)
                printf("%02x", entry->input[byte]);
            putchar('\n');
        }
        CloseHandle(handle);
        return 0;
    }
    fprintf(stderr, "TT interface not found\n");
    return 1;
}
