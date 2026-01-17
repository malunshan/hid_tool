"""
Qt-based HID helper for listing devices and sending simple payloads.

Dependencies:
- hidapi (pip install hidapi)
- PySide6 (pip install PySide6)
"""
from __future__ import annotations

import binascii
import sys
from dataclasses import dataclass
from typing import List, Optional

import hid
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


@dataclass
class DeviceEntry:
    path: bytes
    label: str
    vid: int
    pid: int


class HidWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("HID GUI")
        self.device: Optional[hid.device] = None
        self.devices: List[DeviceEntry] = []
        self._build_ui()
        self.refresh_devices()

    def _build_ui(self) -> None:
        central = QWidget(self)
        layout = QVBoxLayout(central)

        # Device row
        row = QHBoxLayout()
        self.device_combo = QComboBox()
        self.refresh_btn = QPushButton("Refresh")
        self.connect_btn = QPushButton("Connect")
        self.status_label = QLabel("Disconnected")
        row.addWidget(QLabel("Device"))
        row.addWidget(self.device_combo, 1)
        row.addWidget(self.refresh_btn)
        row.addWidget(self.connect_btn)
        row.addWidget(self.status_label)
        layout.addLayout(row)

        # Report ID row
        rid_row = QHBoxLayout()
        self.report_id_input = QLineEdit()
        self.report_id_input.setPlaceholderText("Optional report ID (decimal)")
        self.report_id_input.setMaximumWidth(200)
        rid_row.addWidget(QLabel("Report ID"))
        rid_row.addWidget(self.report_id_input)
        layout.addLayout(rid_row)

        # Payload row
        payload_row = QHBoxLayout()
        self.payload_edit = QLineEdit()
        self.payload_edit.setPlaceholderText("Payload: hex (e.g. 00FFA1) or text")
        self.radio_hex = QRadioButton("Hex")
        self.radio_text = QRadioButton("UTF-8 text")
        self.radio_hex.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.radio_hex)
        group.addButton(self.radio_text)
        self.send_btn = QPushButton("Send")
        payload_row.addWidget(QLabel("Payload"))
        payload_row.addWidget(self.payload_edit, 1)
        payload_row.addWidget(self.radio_hex)
        payload_row.addWidget(self.radio_text)
        payload_row.addWidget(self.send_btn)
        layout.addLayout(payload_row)

        # Padding row
        pad_row = QHBoxLayout()
        self.pad_len_spin = QSpinBox()
        self.pad_len_spin.setRange(0, 1024)
        self.pad_len_spin.setValue(0)
        self.pad_byte_input = QLineEdit("00")
        self.pad_byte_input.setMaximumWidth(80)
        self.pad_byte_input.setPlaceholderText("00")
        pad_row.addWidget(QLabel("Pad to length (bytes)"))
        pad_row.addWidget(self.pad_len_spin)
        pad_row.addWidget(QLabel("Pad byte (hex)"))
        pad_row.addWidget(self.pad_byte_input)
        layout.addLayout(pad_row)

        # Read row
        read_row = QHBoxLayout()
        self.report_len_spin = QSpinBox()
        self.report_len_spin.setRange(1, 1024)
        self.report_len_spin.setValue(64)
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(0, 10000)
        self.timeout_spin.setValue(1000)
        self.read_btn = QPushButton("Read once")
        read_row.addWidget(QLabel("Report length"))
        read_row.addWidget(self.report_len_spin)
        read_row.addWidget(QLabel("Timeout ms"))
        read_row.addWidget(self.timeout_spin)
        read_row.addWidget(self.read_btn)
        layout.addLayout(read_row)

        # Log
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)

        self.setCentralWidget(central)

        self.refresh_btn.clicked.connect(self.refresh_devices)
        self.connect_btn.clicked.connect(self.toggle_connection)
        self.send_btn.clicked.connect(self.handle_send)
        self.read_btn.clicked.connect(self.handle_read)

    def refresh_devices(self) -> None:
        self.devices = []
        self.device_combo.clear()
        for dev in hid.enumerate():
            path = dev["path"]
            if isinstance(path, str):
                path_bytes = path.encode()
            else:
                path_bytes = path
            label = (
                f"VID 0x{dev['vendor_id']:04X} PID 0x{dev['product_id']:04X} "
                f"{dev.get('manufacturer_string', '')} {dev.get('product_string', '')}"
            ).strip()
            entry = DeviceEntry(path=path_bytes, label=label, vid=dev["vendor_id"], pid=dev["product_id"])
            self.devices.append(entry)
            self.device_combo.addItem(label, path_bytes)
        if not self.devices:
            self.status_label.setText("No devices")
        else:
            self.status_label.setText("Select device")

    def toggle_connection(self) -> None:
        if self.device:
            self._disconnect()
            return
        idx = self.device_combo.currentIndex()
        if idx < 0 or idx >= len(self.devices):
            QMessageBox.warning(self, "HID", "No device selected")
            return
        entry = self.devices[idx]
        try:
            dev = hid.device()
            dev.open_path(entry.path)
            self.device = dev
            self.connect_btn.setText("Disconnect")
            self.status_label.setText(f"Connected to {entry.label}")
            self.append_log(f"Connected to {entry.label}")
        except Exception as exc:  # pragma: no cover
            QMessageBox.critical(self, "HID", f"Failed to open device: {exc}")
            self.device = None

    def _disconnect(self) -> None:
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None
        self.connect_btn.setText("Connect")
        self.status_label.setText("Disconnected")
        self.append_log("Disconnected")

    def handle_send(self) -> None:
        if not self.device:
            QMessageBox.warning(self, "HID", "Not connected")
            return
        text = self.payload_edit.text().strip()
        if not text:
            QMessageBox.warning(self, "HID", "Payload is empty")
            return
        try:
            payload = self._build_payload(text)
            payload = self._apply_padding(payload)
        except ValueError as exc:
            QMessageBox.warning(self, "HID", str(exc))
            return
        try:
            written = self.device.write(payload)
            self.append_log(f"Sent {written} bytes: {self._to_hex(payload)}")
        except Exception as exc:  # pragma: no cover
            QMessageBox.critical(self, "HID", f"Write failed: {exc}")

    def handle_read(self) -> None:
        if not self.device:
            QMessageBox.warning(self, "HID", "Not connected")
            return
        length = self.report_len_spin.value()
        timeout = self.timeout_spin.value()
        try:
            data = self.device.read(length, timeout_ms=timeout)
            if data:
                self.append_log(f"Read: {self._to_hex(data)}")
            else:
                self.append_log("Read timeout")
        except Exception as exc:  # pragma: no cover
            QMessageBox.critical(self, "HID", f"Read failed: {exc}")

    def _build_payload(self, text: str) -> List[int]:
        report_id = self._parse_report_id()
        if self.radio_hex.isChecked():
            cleaned = text.replace(" ", "")
            if cleaned.startswith("0x"):
                cleaned = cleaned[2:]
            if not cleaned:
                raise ValueError("Hex payload is empty")
            if len(cleaned) % 2 != 0:
                raise ValueError("Hex payload must have even length")
            body = list(binascii.unhexlify(cleaned))
        else:
            body = list(text.encode("utf-8"))
        return ([report_id] + body) if report_id is not None else body

    def _apply_padding(self, payload: List[int]) -> List[int]:
        target = self.pad_len_spin.value()
        if target <= 0 or len(payload) >= target:
            return payload
        pad_byte = self._parse_pad_byte()
        return payload + [pad_byte] * (target - len(payload))

    def _parse_report_id(self) -> Optional[int]:
        raw = self.report_id_input.text().strip()
        if not raw:
            return None
        try:
            value = int(raw, 0)
        except ValueError:
            raise ValueError("Report ID must be an integer")
        if value < 0 or value > 255:
            raise ValueError("Report ID must be 0-255")
        return value

    def _parse_pad_byte(self) -> int:
        raw = self.pad_byte_input.text().strip() or "00"
        cleaned = raw.lower().replace("0x", "")
        if len(cleaned) == 0 or len(cleaned) > 2:
            raise ValueError("Pad byte must be 1 byte hex")
        try:
            value = int(cleaned, 16)
        except ValueError:
            raise ValueError("Pad byte must be hex")
        if value < 0 or value > 255:
            raise ValueError("Pad byte must be 0-255")
        return value

    def _to_hex(self, data: List[int]) -> str:
        return " ".join(f"{b:02X}" for b in data)

    def append_log(self, message: str) -> None:
        self.log.appendPlainText(message)
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._disconnect()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    window = HidWindow()
    window.resize(800, 400)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
