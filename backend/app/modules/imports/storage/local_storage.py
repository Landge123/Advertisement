
import uuid
from pathlib import Path

from app.core.config import settings


class LocalStorage:
    def __init__(self):
        self.upload_dir = Path(settings.UPLOAD_DIR).resolve()
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def save_file(self, file_content: bytes, extension: str) -> tuple[str, str]:
        """
        Save an uploaded file using a server-generated filename.

        Returns:
            stored_filename, storage_path
        """
        stored_filename = f"{uuid.uuid4().hex}{extension.lower()}"
        file_path = self.upload_dir / stored_filename

        file_path.write_bytes(file_content)

        return stored_filename, str(file_path)

    def delete_file(self, stored_filename: str) -> bool:
        """
        Delete a stored file by its generated filename.
        """
        file_path = (self.upload_dir / stored_filename).resolve()

        if file_path.parent != self.upload_dir:
            raise ValueError("Invalid stored filename")

        if not file_path.exists():
            return False

        file_path.unlink()
        return True


local_storage = LocalStorage()
