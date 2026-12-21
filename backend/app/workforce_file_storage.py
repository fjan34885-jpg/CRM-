import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".txt": {"text/plain"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
}
SIGNATURES = {
    ".pdf": b"%PDF-",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}


def storage_root() -> Path:
    configured = os.getenv("WORKFORCE_UPLOAD_DIR", "").strip()
    root = Path(configured) if configured else Path(__file__).resolve().parents[1] / "instance" / "uploads"
    return root.resolve()


def safe_filename(value: str | None) -> str:
    filename = Path((value or "upload").replace("\\", "/")).name
    filename = re.sub(r"[\x00-\x1f\x7f]", "", filename).strip().strip(".")
    if not filename or len(filename) > 255:
        raise HTTPException(status_code=422, detail="A valid filename of at most 255 characters is required.")
    return filename


async def store_upload(upload: UploadFile) -> tuple[str, str, int, str]:
    filename = safe_filename(upload.filename)
    extension = Path(filename).suffix.lower()
    content_type = (upload.content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if extension not in ALLOWED_TYPES or content_type not in ALLOWED_TYPES[extension]:
        raise HTTPException(
            status_code=415,
            detail="Allowed document types are PDF, PNG, JPEG, TXT, and DOCX.",
        )
    contents = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=422, detail="Uploaded files cannot be empty.")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Files must not exceed 10 MB.")
    signature = SIGNATURES.get(extension)
    if signature and not contents.startswith(signature):
        raise HTTPException(status_code=415, detail="File content does not match its declared type.")
    if extension == ".txt":
        try:
            contents.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=415, detail="Text files must use UTF-8 encoding.") from exc
        if b"\x00" in contents:
            raise HTTPException(status_code=415, detail="The uploaded text file is not valid UTF-8 text.")
    if extension == ".docx" and not contents.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=415, detail="File content does not match its declared type.")

    root = storage_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
        key = f"{uuid.uuid4().hex}{extension}"
        destination = (root / key).resolve()
        if destination.parent != root:
            raise RuntimeError("Generated upload path escaped private storage.")
        destination.write_bytes(contents)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Unable to store uploaded document.") from exc
    return key, filename, len(contents), content_type


def delete_stored_file(storage_key: str) -> None:
    root = storage_root()
    path = (root / storage_key).resolve()
    if path.parent != root:
        raise RuntimeError("Stored file key escaped private storage.")
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Unable to clean up uploaded document.") from exc


def stored_path(storage_key: str) -> Path:
    root = storage_root()
    path = (root / storage_key).resolve()
    if path.parent != root:
        raise RuntimeError("Stored file key escaped private storage.")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored document is unavailable.")
    return path
