"""Private originals and thumbnails. Only the API has storage credentials."""
import os
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import HTTPException
from PIL import Image, ImageOps

QUOTA = 100 * 1024**2
_decoders = BoundedSemaphore(2)


def encode(raw: bytes):
    """Decode before trusting content. Strip EXIF, comments, profiles and trailing data."""
    with _decoders:
        try:
            with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as img:
                if img.width * img.height > 32_000_000 or getattr(img, "is_animated", False):
                    raise ValueError()
                img.load()
                frame = ImageOps.exif_transpose(img).convert("RGB")
                frame.info.clear()
                full, thumb = BytesIO(), BytesIO()
                frame.save(full, "WEBP", quality=94)
                frame.thumbnail((640, 400))
                frame.save(thumb, "WEBP", quality=82)
                return full.getvalue(), thumb.getvalue()
        except (ValueError, SyntaxError, OSError, Image.DecompressionBombError):
            raise HTTPException(422, "Нужен статичный PNG, JPEG или WebP до 32 Мп.") from None


class Local:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir(parents=True, exist_ok=True)

    def put(self, key, data):
        (self.path / key).write_bytes(data)

    def get(self, key):
        return (self.path / key).read_bytes()

    def delete(self, key):
        (self.path / key).unlink(missing_ok=True)


class S3:
    def __init__(self, bucket):
        import boto3
        from botocore.config import Config
        self.bucket = bucket
        self.client = boto3.client(
            "s3", endpoint_url=os.getenv("S3_ENDPOINT"), region_name=os.getenv("AWS_DEFAULT_REGION"),
            config=Config(connect_timeout=4, read_timeout=15, retries={"max_attempts": 2},
                          request_checksum_calculation="when_required"),
        )

    def args(self, key):
        return dict(Bucket=self.bucket, Key="profiles/" + key)

    def put(self, key, data):
        self.client.put_object(**self.args(key), Body=data, ContentType="image/webp")

    def get(self, key):
        return self.client.get_object(**self.args(key))["Body"].read()

    def delete(self, key):
        self.client.delete_object(**self.args(key))
