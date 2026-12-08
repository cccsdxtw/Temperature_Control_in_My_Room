class RoomFanError(Exception):
    """User-facing failure."""


class ConfigError(RoomFanError):
    pass


class TempError(RoomFanError):
    pass


class PlugError(RoomFanError):
    pass


class SetupError(RoomFanError):
    pass
