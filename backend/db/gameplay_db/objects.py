"""The object store over S3 (RustFS in the compose stack). Keys: `videos/<id>/<filename>` for uploads,
`frames/<video id>/<t>_<size>.jpg` for the frame cache."""

from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


class S3ObjectStore:
    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        public_endpoint_url: str | None = None,
    ):
        self.bucket = bucket
        self.client: Any = self._client(endpoint_url, access_key, secret_key)
        # Signed links are signed for the address in them, so links for the browser need a client on the address
        # the browser reaches (public_endpoint_url), not the one the API uses inside Docker Compose.
        self.public_client: Any = (
            self._client(public_endpoint_url, access_key, secret_key) if public_endpoint_url else self.client
        )

    @staticmethod
    def _client(endpoint_url: str | None, access_key: str | None, secret_key: str | None) -> Any:
        # Path-style addresses (endpoint/bucket/key): RustFS and other self-hosted servers serve only those
        # unless a domain is set up for bucket subdomains. Signature version 4 for signed links (X-Amz-Expires).
        config = Config(signature_version="s3v4", s3={"addressing_style": "path"} if endpoint_url else {})
        return boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=config,
        )

    @classmethod
    def from_settings(cls, settings: Any) -> "S3ObjectStore":
        return cls(
            settings.s3_bucket,
            settings.s3_endpoint_url,
            settings.s3_access_key,
            settings.s3_secret_key,
            settings.s3_public_endpoint_url,
        )

    def ensure_bucket(self, cors_origins: list[str] | None = None, cors_max_age_seconds: int | None = None) -> None:
        """Creates the bucket if missing and lets `cors_origins` PUT to it: the browser uploads straight to the
        bucket with a signed link, from the frontend's address. Any request header is allowed, since the signed link
        already decides what may be written. Playback needs no rule: a `<video>` without `crossorigin` skips CORS.
        `cors_max_age_seconds` is how long the browser may reuse the bucket's answer to its pre-upload check; Railway's
        bucket (Tigris) rejects a rule without one ("Max-age must be greater than zero")."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") not in ("404", "NoSuchBucket", "NotFound"):
                raise
            self.client.create_bucket(Bucket=self.bucket)
        if cors_origins:
            rule: dict[str, Any] = {"AllowedOrigins": cors_origins, "AllowedMethods": ["PUT"], "AllowedHeaders": ["*"]}
            if cors_max_age_seconds:
                rule["MaxAgeSeconds"] = cors_max_age_seconds
            self.client.put_bucket_cors(Bucket=self.bucket, CORSConfiguration={"CORSRules": [rule]})

    def put_file(self, key: str, path: Path) -> None:
        self.client.upload_file(str(path), self.bucket, key)

    def put_fileobj(self, key: str, fileobj: Any) -> None:
        """Streams a file object in multipart chunks, without reading it into memory (large uploads)."""
        self.client.upload_fileobj(fileobj, self.bucket, key)

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get_file(self, key: str, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, key, str(path))

    def get_bytes(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def delete_prefix(self, prefix: str) -> None:
        """Deletes every object under `prefix`, a page of listing at a time (S3 lists and deletes up to 1,000 keys
        per request)."""
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if keys:
                self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True})

    def presigned_get(self, key: str, seconds: int) -> str:
        params = {"Bucket": self.bucket, "Key": key}
        return self.public_client.generate_presigned_url("get_object", Params=params, ExpiresIn=seconds)

    def presigned_put(self, key: str, seconds: int) -> str:
        params = {"Bucket": self.bucket, "Key": key}
        return self.public_client.generate_presigned_url("put_object", Params=params, ExpiresIn=seconds)
