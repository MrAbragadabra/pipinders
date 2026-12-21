"""Private originals and thumbnails. Only the API has storage credentials."""
import os
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import HTTPException
from PIL import Image, ImageOps

QUOTA = 100 * 1024**2
_decoders = BoundedSemaphore(1)


def encode(raw: bytes):
    """Decode before trusting content. Strip EXIF, comments, profiles and trailing data."""
    with _decoders:
        try:
            with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as img:
                if getattr(img, "is_animated", False):
                    raise ValueError()
                # Fit the WebP dimension range and bound encoder memory for large captures.
                if img.width * img.height > 40_000_000 or max(img.size) > 16383:
                    scale = min(16383 / max(img.size), (40_000_000 / (img.width * img.height)) ** .5)
                    img.thumbnail(tuple(max(1, int(n * scale)) for n in img.size))
                ImageOps.exif_transpose(img, in_place=True)
                frame = img if img.mode == "RGB" else img.convert("RGB")
                frame.info.clear()
                full, thumb = BytesIO(), BytesIO()
                frame.save(full, "WEBP", quality=90)
                frame.thumbnail((640, 400))
                frame.save(thumb, "WEBP", quality=82)
                return full.getvalue(), thumb.getvalue()
        except (ValueError, SyntaxError, OSError, Image.DecompressionBombError):
            raise HTTPException(422, "Нужен статичный PNG, JPEG или WebP. Не удалось декодировать снимок.") from None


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
                          request_checksum_calculation="when_required", signature_version="s3v4", s3={"addressing_style":"path"}),
        )

    def args(self, key):
        return dict(Bucket=self.bucket, Key="profiles/" + key)

    def put(self, key, data):
        self.client.put_object(**self.args(key), Body=data, ContentType="image/webp", CacheControl="no-store")

    def get(self, key):
        return self.client.get_object(**self.args(key))["Body"].read()

    def delete(self, key):
        self.client.delete_object(**self.args(key))

    def staging_args(self,key):
        return dict(Bucket=self.bucket,Key="staging/"+key)

    def has_staging(self, key):
        from botocore.exceptions import ClientError
        try:
            self.client.head_object(**self.staging_args(key))
        except ClientError as error:
            if str(error.response["Error"]["Code"]) in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
        return True

    def upload_form(self,key,size,ttl):
        return self.client.generate_presigned_post(self.bucket,"staging/"+key,
            Conditions=[["content-length-range",1,size]], ExpiresIn=ttl)

    def read_staging(self,key,size):
        response = self.client.get_object(**self.staging_args(key))
        stream = response["Body"]
        try:
            if response["ContentLength"] != size:
                raise ValueError("Unexpected upload size")
            raw = stream.read(size+1)
            if len(raw) != size:
                raise ValueError("Incomplete upload")
            return raw
        finally:
            stream.close()

    def delete_staging(self,key):
        self.client.delete_object(**self.staging_args(key))

    def download_url(self,key):
        return self.client.generate_presigned_url("get_object",Params={**self.args(key),"ResponseCacheControl":"no-store"},ExpiresIn=30)
