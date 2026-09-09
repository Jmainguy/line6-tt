#include <windows.h>
#include <setupapi.h>
#include <stdio.h>

static const GUID guid_devinterface_usb_device =
    {0xa5dcbf10, 0x6530, 0x11d2, {0x90, 0x1f, 0x00, 0xc0, 0x4f, 0xb9, 0x51, 0xed}};

int wmain(int argc, wchar_t **argv)
{
    static const wchar_t instance_id[] =
        L"USB\\VID_0E41&PID_5064\\512&512&1&8";
    SP_DEVINFO_DATA device = {.cbSize = sizeof(device)};
    SP_DEVICE_INTERFACE_DATA iface = {.cbSize = sizeof(iface)};
    HDEVINFO set = SetupDiCreateDeviceInfoList(NULL, NULL);

    if (set == INVALID_HANDLE_VALUE) {
        fwprintf(stderr, L"SetupDiCreateDeviceInfoList failed: %lu\n", GetLastError());
        return 1;
    }
    if (!SetupDiOpenDeviceInfoW(set, instance_id, NULL, 0, &device)) {
        fwprintf(stderr, L"SetupDiOpenDeviceInfoW(%ls) failed: %lu\n",
                 instance_id, GetLastError());
        SetupDiDestroyDeviceInfoList(set);
        return 2;
    }
    if (!SetupDiCreateDeviceInterfaceW(set, &device,
                                       &guid_devinterface_usb_device, NULL, 0,
                                       &iface)) {
        fwprintf(stderr, L"SetupDiCreateDeviceInterfaceW failed: %lu\n", GetLastError());
        SetupDiDestroyDeviceInfoList(set);
        return 3;
    }
    wprintf(L"registered %ls as GUID_DEVINTERFACE_USB_DEVICE\n", instance_id);
    HDEVINFO present = SetupDiGetClassDevsW(&guid_devinterface_usb_device, NULL,
                                            NULL,
                                            DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (present == INVALID_HANDLE_VALUE) {
        fwprintf(stderr, L"SetupDiGetClassDevsW failed: %lu\n", GetLastError());
    } else {
        for (DWORD index = 0;; ++index) {
            SP_DEVICE_INTERFACE_DATA found = {.cbSize = sizeof(found)};
            if (!SetupDiEnumDeviceInterfaces(present, NULL,
                                             &guid_devinterface_usb_device,
                                             index, &found)) {
                DWORD error = GetLastError();
                if (error != ERROR_NO_MORE_ITEMS)
                    fwprintf(stderr, L"SetupDiEnumDeviceInterfaces failed: %lu\n", error);
                break;
            }
            DWORD bytes = 0;
            SetupDiGetDeviceInterfaceDetailW(present, &found, NULL, 0, &bytes, NULL);
            SP_DEVINFO_DATA owner = {.cbSize = sizeof(owner)};
            PSP_DEVICE_INTERFACE_DETAIL_DATA_W detail =
                HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, bytes);
            if (!detail)
                continue;
            detail->cbSize = sizeof(*detail);
            if (SetupDiGetDeviceInterfaceDetailW(present, &found, detail, bytes,
                                                 NULL, &owner))
                wprintf(L"present[%lu] devinst=%lu %ls\n", index,
                        (unsigned long)owner.DevInst, detail->DevicePath);
            else
                fwprintf(stderr, L"SetupDiGetDeviceInterfaceDetailW failed: %lu\n",
                         GetLastError());
            HeapFree(GetProcessHeap(), 0, detail);
        }
        SetupDiDestroyDeviceInfoList(present);
    }
    if (argc > 1 && wcscmp(argv[1], L"--hold") == 0) {
        wprintf(L"holding SetupAPI device set for 120 seconds\n");
        fflush(stdout);
        Sleep(120000);
    }
    HDEVINFO all = SetupDiGetClassDevsW(&guid_devinterface_usb_device, NULL,
                                        NULL,
                                        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (all != INVALID_HANDLE_VALUE) {
        for (DWORD index = 0;; ++index) {
            SP_DEVINFO_DATA item = {.cbSize = sizeof(item)};
            wchar_t id[512];
            if (!SetupDiEnumDeviceInfo(all, index, &item))
                break;
            if (SetupDiGetDeviceInstanceIdW(all, &item, id,
                                            sizeof(id) / sizeof(id[0]), NULL))
                wprintf(L"devinfo[%lu] devinst=%lu id=%ls\n", index,
                        (unsigned long)item.DevInst, id);
        }
        SetupDiDestroyDeviceInfoList(all);
    }
    SetupDiDestroyDeviceInfoList(set);
    return 0;
}
