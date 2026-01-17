"""
Simple HID communication helper using hidapi.

Dependencies:
- hidapi (pip install hidapi)

Provides list/read/write helpers for debugging HID devices.
"""
import argparse
import binascii
import sys
import time
from typing import List, Optional

import hid


def list_devices() -> None:
    for idx, dev in enumerate(hid.enumerate()):
        print(f"[{idx}] vid=0x{dev['vendor_id']:04X} pid=0x{dev['product_id']:04X} "
              f"path={dev['path'].decode() if isinstance(dev['path'], bytes) else dev['path']}")
        print(f"    manufacturer={dev.get('manufacturer_string')} product={dev.get('product_string')}")
        print(f"    serial={dev.get('serial_number')} usage_page={dev.get('usage_page')} interface={dev.get('interface_number')}")


def open_device(args: argparse.Namespace) -> hid.device:
    device = hid.device()
    if args.path:
        device.open_path(args.path.encode())
    else:
        device.open(args.vid, args.pid, serial_number=args.serial)
    if args.nonblocking:
        device.set_nonblocking(True)
    return device


def parse_data(args: argparse.Namespace) -> List[int]:
    if args.data:
        cleaned = args.data.replace(" ", "")
        if cleaned.startswith("0x"):
            cleaned = cleaned[2:]
        if len(cleaned) % 2 != 0:
            raise ValueError("Hex payload must have even length")
        return list(binascii.unhexlify(cleaned))
    if args.file:
        with open(args.file, "rb") as f:
            return list(f.read())
    raise ValueError("Provide --data <hex> or --file <path>")


def cmd_write(args: argparse.Namespace) -> None:
    payload = parse_data(args)
    if args.report_id is not None:
        payload = [args.report_id] + payload
    with open_device(args) as dev:
        sent = dev.write(payload)
        print(f"wrote {sent} bytes")


def cmd_read(args: argparse.Namespace) -> None:
    with open_device(args) as dev:
        for i in range(args.count):
            data = dev.read(args.report_length, timeout_ms=args.timeout)
            if data:
                hex_str = " ".join(f"{b:02X}" for b in data)
                print(f"[{i}] {hex_str}")
            else:
                print(f"[{i}] <timeout>")
            if args.interval and i + 1 < args.count:
                time.sleep(args.interval)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HID read/write helper")
    parser.add_argument("--vid", type=lambda x: int(x, 0), help="Vendor ID (hex or decimal)")
    parser.add_argument("--pid", type=lambda x: int(x, 0), help="Product ID (hex or decimal)")
    parser.add_argument("--serial", help="Serial number filter", default=None)
    parser.add_argument("--path", help="Device path (overrides vid/pid)", default=None)
    parser.add_argument("--nonblocking", action="store_true", help="Use non-blocking mode")

    sub = parser.add_subparsers(dest="command", required=True)

    list_p = sub.add_parser("list", help="List HID devices")
    list_p.set_defaults(func=lambda a: list_devices())

    read_p = sub.add_parser("read", help="Read reports")
    read_p.add_argument("--report-length", type=int, default=64, help="Expected report length")
    read_p.add_argument("--timeout", type=int, default=1000, help="Timeout in ms")
    read_p.add_argument("--count", type=int, default=1, help="Number of reads")
    read_p.add_argument("--interval", type=float, default=0.0, help="Delay between reads (seconds)")
    read_p.set_defaults(func=cmd_read)

    write_p = sub.add_parser("write", help="Write a report")
    write_p.add_argument("--data", help="Hex string payload, e.g. 00FFA1")
    write_p.add_argument("--file", help="Binary file to send as payload")
    write_p.add_argument("--report-id", type=int, default=None, help="Optional report ID to prepend")
    write_p.set_defaults(func=cmd_write)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "list" and not args.path and (args.vid is None or args.pid is None):
        parser.error("--vid and --pid are required when --path is not used")
    try:
        args.func(args)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # pragma: no cover
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
