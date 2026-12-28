class ProtocolError(RuntimeError):
    """The robot timed out, rejected a command, or returned invalid feedback."""


class TransportError(OSError):
    """The USB serial connection failed or the robot was not found."""
