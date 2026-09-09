#include <ddk/ntddk.h>
#include <usb.h>
#include <usbioctl.h>
#include <ddk/usbdlib.h>

typedef struct {
    PDEVICE_OBJECT lower;
    UNICODE_STRING interface_name;
    UNICODE_STRING callback_interface_name;
} DEVICE_EXTENSION;

typedef struct {
    ULONG code;
    ULONG input_length;
    ULONG output_length;
    UCHAR input[64];
} IOCTL_LOG_ENTRY;

typedef struct {
    ULONG total;
    IOCTL_LOG_ENTRY entries[32];
} IOCTL_LOG;

static IOCTL_LOG ioctl_log;
static BOOLEAN callback_poll_logged;
static KEVENT simulated_callback_event;
static BOOLEAN simulated_callback_ready;

static const GUID guid_devinterface_usb_device =
    {0xa5dcbf10, 0x6530, 0x11d2,
     {0x90, 0x1f, 0x00, 0xc0, 0x4f, 0xb9, 0x51, 0xed}};

static NTSTATUS complete_irp(PIRP irp, NTSTATUS status)
{
    irp->IoStatus.Status = status;
    irp->IoStatus.Information = 0;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return status;
}

static NTSTATUS submit_vendor_in(PDEVICE_OBJECT lower, UCHAR request,
                                 USHORT value, USHORT index, void *buffer,
                                 ULONG *length)
{
    URB urb;
    KEVENT event;
    IO_STATUS_BLOCK io_status;
    RtlZeroMemory(&urb, sizeof(urb));
    UsbBuildVendorRequest(&urb, URB_FUNCTION_VENDOR_DEVICE,
                          sizeof(struct _URB_CONTROL_VENDOR_OR_CLASS_REQUEST),
                          USBD_TRANSFER_DIRECTION_IN |
                              USBD_SHORT_TRANSFER_OK,
                          0, request, value, index, buffer, NULL, *length, NULL);
    KeInitializeEvent(&event, NotificationEvent, FALSE);
    PIRP request_irp = IoBuildDeviceIoControlRequest(
        IOCTL_INTERNAL_USB_SUBMIT_URB, lower, NULL, 0, NULL, 0, TRUE, &event,
        &io_status);
    if (!request_irp)
        return STATUS_INSUFFICIENT_RESOURCES;
    PIO_STACK_LOCATION next = IoGetNextIrpStackLocation(request_irp);
    next->Parameters.Others.Argument1 = &urb;
    NTSTATUS status = IoCallDriver(lower, request_irp);
    if (status == STATUS_PENDING) {
        KeWaitForSingleObject(&event, Executive, KernelMode, FALSE, NULL);
        status = io_status.Status;
    }
    if (NT_SUCCESS(status))
        *length = urb.UrbControlVendorClassRequest.TransferBufferLength;
    return status;
}

static NTSTATUS submit_vendor_out(PDEVICE_OBJECT lower, UCHAR request,
                                  USHORT value, USHORT index, void *buffer,
                                  ULONG length)
{
    URB urb;
    KEVENT event;
    IO_STATUS_BLOCK io_status;
    RtlZeroMemory(&urb, sizeof(urb));
    UsbBuildVendorRequest(&urb, URB_FUNCTION_VENDOR_DEVICE,
                          sizeof(struct _URB_CONTROL_VENDOR_OR_CLASS_REQUEST),
                          0, 0, request, value, index, buffer, NULL, length,
                          NULL);
    KeInitializeEvent(&event, NotificationEvent, FALSE);
    PIRP request_irp = IoBuildDeviceIoControlRequest(
        IOCTL_INTERNAL_USB_SUBMIT_URB, lower, NULL, 0, NULL, 0, TRUE, &event,
        &io_status);
    if (!request_irp)
        return STATUS_INSUFFICIENT_RESOURCES;
    PIO_STACK_LOCATION next = IoGetNextIrpStackLocation(request_irp);
    next->Parameters.Others.Argument1 = &urb;
    NTSTATUS status = IoCallDriver(lower, request_irp);
    if (status == STATUS_PENDING) {
        KeWaitForSingleObject(&event, Executive, KernelMode, FALSE, NULL);
        status = io_status.Status;
    }
    return status;
}

/* Only the three inventory queries needed to recognize a recovery-mode TT.
 * This deliberately cannot forward state changes (enter mode, handshake,
 * begin/end/abort) or image command 7. */
static BOOLEAN is_safe_discovery_write(const UCHAR *setup, const UCHAR *data,
                                       ULONG data_length)
{
    if (setup[1] != 0x68 || *(USHORT *)(setup + 2) != 0 ||
        *(USHORT *)(setup + 4) != 0 || data_length != 4)
        return FALSE;
    if (data[0] != 0xaa || data[1] != 0 || data[2] != 0)
        return FALSE;
    return data[3] == 1 || data[3] == 3 || data[3] == 4;
}

static NTSTATUS dispatch_create_close(PDEVICE_OBJECT device, PIRP irp)
{
    (void)device;
    return complete_irp(irp, STATUS_SUCCESS);
}

static NTSTATUS dispatch_device_control(PDEVICE_OBJECT device, PIRP irp)
{
    DEVICE_EXTENSION *extension = device->DeviceExtension;
    PIO_STACK_LOCATION stack = IoGetCurrentIrpStackLocation(irp);
    ULONG code = stack->Parameters.DeviceIoControl.IoControlCode;
    ULONG output_length = stack->Parameters.DeviceIoControl.OutputBufferLength;
    ULONG input_length = stack->Parameters.DeviceIoControl.InputBufferLength;
    void *buffer = irp->AssociatedIrp.SystemBuffer;
    ULONG information = 0;

    if (code == 0x80002010 && buffer && output_length >= sizeof(ioctl_log)) {
        RtlCopyMemory(buffer, &ioctl_log, sizeof(ioctl_log));
        information = sizeof(ioctl_log);
        irp->IoStatus.Status = STATUS_SUCCESS;
        irp->IoStatus.Information = information;
        IoCompleteRequest(irp, IO_NO_INCREMENT);
        return STATUS_SUCCESS;
    }

    ULONG log_index = ioctl_log.total++ % 32;
    IOCTL_LOG_ENTRY *entry = &ioctl_log.entries[log_index];
    RtlZeroMemory(entry, sizeof(*entry));
    entry->code = code;
    entry->input_length = input_length;
    entry->output_length = output_length;
    if (buffer && input_length) {
        ULONG copy = input_length < sizeof(entry->input)
                         ? input_length
                         : sizeof(entry->input);
        RtlCopyMemory(entry->input, buffer, copy);
    }
    if (code == 0x80002008)
        callback_poll_logged = TRUE;

    if (code == 0x80002008) {
        LARGE_INTEGER timeout;
        timeout.QuadPart = -5LL * 1000 * 1000 * 10;
        if (!simulated_callback_ready)
            KeWaitForSingleObject(&simulated_callback_event, Executive,
                                  KernelMode, FALSE, &timeout);
        if (!simulated_callback_ready || !buffer || output_length < 8)
            return complete_irp(irp, STATUS_NOT_IMPLEMENTED);
        RtlZeroMemory(buffer, output_length);
        *(ULONG *)buffer = 8;
        /* IM_SIMULATE_CALLBACK is used to make clients rescan after callback
         * registration.  The Interposer backend identifies device arrival /
         * reconnect as callback 6; callback 0 is an unrelated L6SPSI frame. */
        *(ULONG *)((UCHAR *)buffer + 4) = 6; /* IM_CALLBACK_CONNECT_RECONNECT */
        simulated_callback_ready = FALSE;
        KeClearEvent(&simulated_callback_event);
        irp->IoStatus.Status = STATUS_SUCCESS;
        irp->IoStatus.Information = 8;
        IoCompleteRequest(irp, IO_NO_INCREMENT);
        return STATUS_SUCCESS;
    }

    if (code == 0x80002000) {
        /* Interposer message 0x207 wraps a USB setup packet at offset 12.
         * For IN transfers the official driver returns a 12-byte message
         * header followed by the control payload. OUT forwarding is limited
         * to fixed four-byte inventory queries and cannot carry image data. */
        UCHAR setup[8];
        if (buffer && input_length >= 24 &&
            *(USHORT *)((UCHAR *)buffer + 4) == 0x0253) {
            simulated_callback_ready = TRUE;
            KeSetEvent(&simulated_callback_event, IO_NO_INCREMENT, FALSE);
        } else if (buffer && input_length >= 20 &&
            *(USHORT *)((UCHAR *)buffer + 4) == 0x0207) {
            RtlCopyMemory(setup, (UCHAR *)buffer + 12, sizeof(setup));
            USHORT requested = *(USHORT *)(setup + 6);
            if ((setup[0] & 0x80) == 0) {
                ULONG data_length = *(USHORT *)(setup + 6);
                const UCHAR *data = (const UCHAR *)buffer + 20;
                if (data_length > input_length - 20 ||
                    !is_safe_discovery_write(setup, data, data_length))
                    return complete_irp(irp, STATUS_ACCESS_DENIED);
                NTSTATUS status = submit_vendor_out(
                    extension->lower, setup[1], *(USHORT *)(setup + 2),
                    *(USHORT *)(setup + 4), (void *)data, data_length);
                if (!NT_SUCCESS(status))
                    return complete_irp(irp, status);
                RtlZeroMemory(buffer, output_length);
                *(ULONG *)buffer = 12;
                *(USHORT *)((UCHAR *)buffer + 4) = 0x0207;
                information = 12;
                entry->output_length = information;
                goto complete;
            }
            ULONG actual = requested;
            if (actual > output_length - 12)
                actual = output_length - 12;
            RtlZeroMemory(buffer, output_length);
            *(ULONG *)buffer = 12;
            *(USHORT *)((UCHAR *)buffer + 4) = 0x0207;
            NTSTATUS status = submit_vendor_in(
                extension->lower, setup[1], *(USHORT *)(setup + 2),
                *(USHORT *)(setup + 4), (UCHAR *)buffer + 12, &actual);
            if (!NT_SUCCESS(status)) {
                entry->output_length = (ULONG)status;
                return complete_irp(irp, status);
            }
            *(ULONG *)buffer += actual;
            information = 12 + actual;
            entry->output_length = information;
            RtlZeroMemory(entry->input, sizeof(entry->input));
            RtlCopyMemory(entry->input, buffer,
                          information < sizeof(entry->input)
                              ? information
                              : sizeof(entry->input));
        } else if (buffer && output_length) {
            RtlZeroMemory(buffer, output_length);
            information = output_length;
        }
    } else if (code == 0x8000200c && buffer && output_length >= sizeof(ULONG)) {
        *(ULONG *)buffer = 0x9c;
        information = sizeof(ULONG);
    } else if (code == 0x80002004 && buffer && output_length >= 0x9c) {
        RtlZeroMemory(buffer, 0x9c);
        *(ULONG *)buffer = 0x9c;
        information = 0x9c;
    } else {
        return complete_irp(irp, STATUS_NOT_IMPLEMENTED);
    }
complete:
    irp->IoStatus.Status = STATUS_SUCCESS;
    irp->IoStatus.Information = information;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return STATUS_SUCCESS;
}

static NTSTATUS dispatch_power(PDEVICE_OBJECT device, PIRP irp)
{
    DEVICE_EXTENSION *extension = device->DeviceExtension;
    PoStartNextPowerIrp(irp);
    IoSkipCurrentIrpStackLocation(irp);
    return PoCallDriver(extension->lower, irp);
}

static NTSTATUS dispatch_pnp(PDEVICE_OBJECT device, PIRP irp)
{
    DEVICE_EXTENSION *extension = device->DeviceExtension;
    PIO_STACK_LOCATION stack = IoGetCurrentIrpStackLocation(irp);
    if (stack->MinorFunction == IRP_MN_START_DEVICE)
    {
        IoSetDeviceInterfaceState(&extension->interface_name, TRUE);
        IoSetDeviceInterfaceState(&extension->callback_interface_name, TRUE);
    }
    else if (stack->MinorFunction == IRP_MN_REMOVE_DEVICE) {
        IoSetDeviceInterfaceState(&extension->interface_name, FALSE);
        IoSetDeviceInterfaceState(&extension->callback_interface_name, FALSE);
        IoSkipCurrentIrpStackLocation(irp);
        NTSTATUS status = IoCallDriver(extension->lower, irp);
        IoDetachDevice(extension->lower);
        RtlFreeUnicodeString(&extension->interface_name);
        RtlFreeUnicodeString(&extension->callback_interface_name);
        IoDeleteDevice(device);
        return status;
    }
    IoSkipCurrentIrpStackLocation(irp);
    return IoCallDriver(extension->lower, irp);
}

static NTSTATUS add_device(PDRIVER_OBJECT driver, PDEVICE_OBJECT physical)
{
    PDEVICE_OBJECT device = NULL;
    NTSTATUS status = IoCreateDevice(driver, sizeof(DEVICE_EXTENSION), NULL,
                                     FILE_DEVICE_UNKNOWN, 0, FALSE, &device);
    if (!NT_SUCCESS(status))
        return status;

    DEVICE_EXTENSION *extension = device->DeviceExtension;
    RtlZeroMemory(extension, sizeof(*extension));
    extension->lower = IoAttachDeviceToDeviceStack(device, physical);
    if (!extension->lower) {
        IoDeleteDevice(device);
        return STATUS_NO_SUCH_DEVICE;
    }
    status = IoRegisterDeviceInterface(physical, &guid_devinterface_usb_device,
                                       NULL, &extension->interface_name);
    if (!NT_SUCCESS(status)) {
        IoDetachDevice(extension->lower);
        IoDeleteDevice(device);
        return status;
    }
    UNICODE_STRING callback_reference;
    RtlInitUnicodeString(&callback_reference, L"InterposerCallbackDevice");
    status = IoRegisterDeviceInterface(
        physical, &guid_devinterface_usb_device, &callback_reference,
        &extension->callback_interface_name);
    if (!NT_SUCCESS(status)) {
        RtlFreeUnicodeString(&extension->interface_name);
        IoDetachDevice(extension->lower);
        IoDeleteDevice(device);
        return status;
    }
    device->Flags |= DO_BUFFERED_IO;
    device->Flags &= ~DO_DEVICE_INITIALIZING;
    return STATUS_SUCCESS;
}

static void unload(PDRIVER_OBJECT driver)
{
    (void)driver;
}

NTSTATUS DriverEntry(PDRIVER_OBJECT driver, PUNICODE_STRING registry_path)
{
    (void)registry_path;
    driver->DriverExtension->AddDevice = add_device;
    driver->DriverUnload = unload;
    driver->MajorFunction[IRP_MJ_CREATE] = dispatch_create_close;
    driver->MajorFunction[IRP_MJ_CLOSE] = dispatch_create_close;
    driver->MajorFunction[IRP_MJ_DEVICE_CONTROL] = dispatch_device_control;
    driver->MajorFunction[IRP_MJ_PNP] = dispatch_pnp;
    driver->MajorFunction[IRP_MJ_POWER] = dispatch_power;
    KeInitializeEvent(&simulated_callback_event, NotificationEvent, FALSE);
    return STATUS_SUCCESS;
}
