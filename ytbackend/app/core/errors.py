class AppError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code = 404


class ConflictError(AppError):
    status_code = 409


class DownloadError(Exception):
    """Fallo al descargar las partes del vídeo."""


class ProcessingError(Exception):
    """Fallo al reconstruir/procesar el archivo (ffmpeg)."""
