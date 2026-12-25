class EntroChatError(Exception):
    """Base exception for EntroChat pipeline failures."""


class CameraUnavailableError(EntroChatError):
    """Camera hardware or a capture stream is unavailable."""


class FrameReadError(EntroChatError):
    """A capture session cannot currently provide a frame."""


class FrameValidationError(EntroChatError):
    """A frame is malformed or inconsistent with the capture session."""


class HealthFailureError(EntroChatError):
    """A source health check suspended processing."""


class PipelineConfigurationError(EntroChatError):
    """A pipeline setting is invalid or unsafe."""
