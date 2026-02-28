"""ROS 2 node for SPR 210 machine communication via Mewtocol protocol."""

import json
import os
import platform
import time
from typing import Optional

import serial
from rclpy.node import Node
from std_msgs.msg import String


class SPR210Node(Node):
    """
    ROS 2 node for SPR 210 machine communication.

    Uses Mewtocol serial protocol (Panasonic FP0R PLC) for reading/writing contacts.
    Publishes IO state changes to /events/spr210_io_change topic.
    """

    def __init__(self):
        super().__init__("spr210_node")

        # Serial configuration from environment
        default_port = "COM4" if platform.system() == "Windows" else "/dev/ttyUSB0"
        self._port = os.environ.get("SPR210_COM_PORT", default_port)
        self._baud_rate = int(os.environ.get("SPR210_BAUD_RATE", "9600"))
        self._station = int(os.environ.get("SPR210_STATION", "0"))

        # Serial connection
        self._serial: Optional[serial.Serial] = None
        self._connected = False

        # IO state tracking (matches RobotNode interface)
        self._io_states: Optional[dict] = None
        self._input_states: dict[int, bool] = {}
        self._output_states: dict[int, bool] = {}
        self._prev_input_states: dict[int, bool] = {}

        # Publisher for IO change events
        self.io_change_pub = self.create_publisher(String, "/events/spr210_io_change", 10)

        # Polling timer (100ms interval by default)
        poll_interval_ms = int(os.environ.get("SPR210_POLL_INTERVAL_MS", "100"))
        self._poll_timer = self.create_timer(
            poll_interval_ms / 1000.0, self._poll_inputs
        )

        # Connect to SPR 210
        self._connect()

        self.get_logger().info(
            f"SPR210Node initialized (port={self._port}, baud={self._baud_rate}, station={self._station})"
        )

    def _connect(self) -> bool:
        """Establish serial connection to SPR 210."""
        try:
            self._serial = serial.Serial(
                port=self._port,
                baudrate=self._baud_rate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_ODD,
                stopbits=serial.STOPBITS_ONE,
                timeout=1.0,
            )
            self._connected = True
            self._io_states = {"inputs": self._input_states, "outputs": self._output_states}
            self.get_logger().info(f"Connected to SPR 210 on {self._port}")
            return True
        except serial.SerialException as e:
            self.get_logger().error(f"Failed to connect to SPR 210: {e}")
            self._connected = False
            self._io_states = None
            return False

    def _disconnect(self) -> None:
        """Close serial connection."""
        if self._serial and self._serial.is_open:
            self._serial.close()
        self._connected = False
        self._io_states = None

    def _calculate_bcc(self, data: str) -> str:
        """
        Calculate BCC (Block Check Character) for Mewtocol frame.

        XOR of all characters in the data.
        """
        bcc = 0
        for char in data:
            bcc ^= ord(char)
        return f"{bcc:02X}"

    def _build_frame(self, command: str) -> bytes:
        """
        Build a complete Mewtocol frame.

        Frame format: %<station><command><BCC><CR>
        """
        station_str = f"{self._station:02d}"
        data = f"%{station_str}{command}"
        bcc = self._calculate_bcc(data)
        frame = f"{data}{bcc}\r"
        return frame.encode("ascii")

    def _parse_response(self, response: bytes) -> Optional[str]:
        """
        Parse Mewtocol response.

        Returns the data portion if valid, None if error.
        """
        if not response:
            return None

        try:
            resp_str = response.decode("ascii").strip()
        except UnicodeDecodeError:
            self.get_logger().warning("Invalid response encoding")
            return None

        # Check minimum length: %<station><data><BCC>
        if len(resp_str) < 5:
            return None

        # Check header
        if not resp_str.startswith("%"):
            return None

        # Extract and verify BCC
        received_bcc = resp_str[-2:]
        data_portion = resp_str[:-2]
        calculated_bcc = self._calculate_bcc(data_portion)

        if received_bcc != calculated_bcc:
            self.get_logger().warning(
                f"BCC mismatch: expected {calculated_bcc}, got {received_bcc}"
            )
            return None

        # Check for error response (station + '!' + error code)
        if len(resp_str) > 3 and resp_str[3] == "!":
            error_code = resp_str[4:-2] if len(resp_str) > 6 else "unknown"
            self.get_logger().warning(f"SPR 210 error response: {error_code}")
            return None

        # Return data after station number (skip %XX)
        return resp_str[3:-2]

    def _send_command(self, command: str) -> Optional[str]:
        """Send command and receive response."""
        if not self._connected or not self._serial:
            self.get_logger().warning("SPR 210 not connected")
            return None

        try:
            # Clear input buffer
            self._serial.reset_input_buffer()

            # Send frame
            frame = self._build_frame(command)
            self._serial.write(frame)

            # Read response (until CR)
            response = self._serial.read_until(b"\r")
            return self._parse_response(response)

        except serial.SerialException as e:
            self.get_logger().error(f"Serial communication error: {e}")
            self._connected = False
            return None

    def read_contact(self, address: str) -> Optional[bool]:
        """
        Read a single contact (X, Y, R, etc.).

        Args:
            address: Contact address (e.g., "X0", "Y5", "R10")

        Returns:
            Contact state (True=ON, False=OFF), or None on error.
        """
        # RCS command: Read Contact Status
        # Format: RCS<contact_type><address>
        command = f"RCS{address}"
        response = self._send_command(command)

        if response is None:
            return None

        # Response format: $RCS<value> where value is 0 or 1
        if response.startswith("$RCS"):
            try:
                value = int(response[4:])
                return value == 1
            except ValueError:
                self.get_logger().warning(f"Invalid RCS response value: {response}")
                return None

        return None

    def write_contact(self, address: str, value: bool) -> bool:
        """
        Write a single contact (Y, R, etc.).

        Args:
            address: Contact address (e.g., "Y5", "R10")
            value: Contact state to write (True=ON, False=OFF)

        Returns:
            True if write successful, False otherwise.
        """
        # WCS command: Write Contact Status
        # Format: WCS<contact_type><address><value>
        value_str = "1" if value else "0"
        command = f"WCS{address}{value_str}"
        response = self._send_command(command)

        if response is None:
            return False

        # Response format: $WCS on success
        return response.startswith("$WCS")

    def read_input(self, pin: int) -> Optional[bool]:
        """Read digital input X{pin}."""
        return self.read_contact(f"X{pin}")

    def read_output(self, pin: int) -> Optional[bool]:
        """Read digital output Y{pin}."""
        return self.read_contact(f"Y{pin}")

    def write_output(self, pin: int, value: bool) -> bool:
        """Write digital output Y{pin}."""
        return self.write_contact(f"Y{pin}", value)

    def _poll_inputs(self) -> None:
        """Poll inputs and publish changes."""
        if not self._connected:
            # Try to reconnect
            if not self._connect():
                return

        # Poll inputs 0-15
        for pin in range(16):
            current = self.read_input(pin)
            if current is None:
                continue

            self._input_states[pin] = current
            prev = self._prev_input_states.get(pin, False)

            # Detect state changes
            if current != prev:
                edge = "rising" if current else "falling"
                self.get_logger().info(f"SPR 210 input X{pin}: {edge} edge")

                event = String()
                event.data = json.dumps({
                    "type": "input",
                    "pin": pin,
                    "address": f"X{pin}",
                    "value": current,
                    "edge": edge,
                    "timestamp": time.time(),
                })
                self.io_change_pub.publish(event)

            self._prev_input_states[pin] = current

    def get_digital_input(self, pin: int) -> Optional[bool]:
        """Get cached digital input state."""
        return self._input_states.get(pin)

    def get_digital_output(self, pin: int) -> Optional[bool]:
        """Read digital output state directly from SPR 210."""
        return self.read_output(pin)

    def set_digital_output(self, pin: int, value: bool) -> bool:
        """Set digital output."""
        success = self.write_output(pin, value)
        if success:
            self._output_states[pin] = value
            self.get_logger().info(f"SPR 210 output Y{pin} set to {value}")
        return success

    def is_connected(self) -> bool:
        """Check if SPR 210 is connected."""
        return self._connected

    def get_state_summary(self) -> dict:
        """Get current SPR 210 state summary."""
        return {
            "timestamp": time.time(),
            "connected": self._connected,
            "port": self._port,
            "inputs": dict(self._input_states),
            "outputs": dict(self._output_states),
        }

    def destroy_node(self):
        """Cleanup on node destruction."""
        self._disconnect()
        super().destroy_node()
