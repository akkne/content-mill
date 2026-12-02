import os
from collections.abc import Iterator
from functools import cached_property
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.domain.knowledge import DocumentStorageError


class S3DocumentStore:
    def __init__(self) -> None:
        self.bucket = os.environ.get("S3_BUCKET", "content-mill")

    @cached_property
    def client(self):
        return self._client(os.environ.get("S3_ENDPOINT_URL"))

    @cached_property
    def public_client(self):
        return self._client(
            os.environ.get("S3_PUBLIC_ENDPOINT_URL")
            or os.environ.get("S3_ENDPOINT_URL")
        )

    def _client(self, endpoint):
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=os.environ.get("S3_REGION", "us-east-1"),
            aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY"),
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def put(self, key: str, content: bytes, content_type: str) -> None:
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=key, Body=content, ContentType=content_type
            )
        except (BotoCoreError, ClientError) as error:
            raise DocumentStorageError("Хранилище документов недоступно") from error

    def iter_bytes(self, key: str) -> Iterator[bytes]:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            with response["Body"] as body:
                while chunk := body.read(256 * 1024):
                    yield chunk
        except (BotoCoreError, ClientError) as error:
            raise DocumentStorageError("Файл недоступен") from error

    def get(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as error:
            raise DocumentStorageError("Документ недоступен") from error

    def get_optional(self, key: str) -> bytes | None:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            with response["Body"] as body:
                return body.read()
        except ClientError as error:
            if error.response["Error"]["Code"] in {"NoSuchKey", "NotFound", "404"}:
                return None
            raise DocumentStorageError("Документ недоступен") from error
        except BotoCoreError as error:
            raise DocumentStorageError("Хранилище документов недоступно") from error

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError) as error:
            raise DocumentStorageError("Не удалось очистить объект") from error

    def upload_url(self, key: str, mime: str, size: int) -> str:
        return self.public_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ContentType": mime,
                "ContentLength": size,
            },
            ExpiresIn=600,
        )

    def download_url(self, key: str, filename: str | None = None) -> str:
        params = {"Bucket": self.bucket, "Key": key}
        if filename:
            params["ResponseContentDisposition"] = (
                "attachment; filename*=UTF-8''" + quote(filename, safe="")
            )
        return self.public_client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=900,
        )

    def read_upload(self, key: str, size: int) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            with response["Body"] as body:
                return body.read(size + 1)
        except (BotoCoreError, ClientError) as error:
            raise DocumentStorageError("Загруженный объект недоступен") from error
