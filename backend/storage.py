"""Optional private S3 mirror for published audio. Original database bytes remain recoverable."""
import logging
import os
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from dotenv import dotenv_values

settings={**dotenv_values(Path(__file__).resolve().parent.parent/".env"), **os.environ}
logger=logging.getLogger(__name__)


@lru_cache
def client():
    import boto3
    from botocore.config import Config
    endpoint=settings.get("S3_ENDPOINT") or None
    if endpoint and not endpoint.startswith("https://"):
        raise ValueError("S3_ENDPOINT must use HTTPS")
    return boto3.client("s3",endpoint_url=endpoint,
        region_name=settings.get("AWS_REGION") or "us-east-1",
        aws_access_key_id=settings.get("AWS_ACCESS_KEY_ID") or None,
        aws_secret_access_key=settings.get("AWS_SECRET_ACCESS_KEY") or None,
        aws_session_token=settings.get("AWS_SESSION_TOKEN") or None,
        config=Config(connect_timeout=3,read_timeout=6,retries={"total_max_attempts":2}))


def published(data,mime="audio/wav"):
    bucket=settings.get("S3_BUCKET")
    if not bucket:
        return data
    digest=sha256(data).hexdigest()
    target={"Bucket":bucket,"Key":"andaaza/published/"+digest}
    try:
        service=client()
        try:
            result=service.get_object(**target)
        except service.exceptions.NoSuchKey:
            service.put_object(**target,Body=data,ContentType=mime,CacheControl="private, no-store")
            return data
        body=result["Body"]
        try:
            remote=body.read(len(data)+1)
        finally:
            body.close()
        if sha256(remote).hexdigest()==digest:
            return remote
        logger.warning("Audio mirror mismatch. Using database copy.")
    except Exception as exc:
        logger.warning("Audio mirror unavailable (%s). Using database copy.",type(exc).__name__)
    return data
