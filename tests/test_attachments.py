import json

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from src import handler

BUCKET = "task-attachments"


@pytest.fixture
def attachments(monkeypatch):
    """Provide a Moto S3 bucket and point the handler client at it."""
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        monkeypatch.setenv("ATTACHMENTS_BUCKET", BUCKET)
        monkeypatch.setattr(handler, "s3", client)
        yield client


def test_upload_attachment(attachments):
    result = handler.lambda_handler({
        "action": "upload_attachment",
        "task_id": "task1",
        "filename": "notes.txt",
        "content": "hello from smartci",
    }, None)

    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["key"] == "task1/notes.txt"
    stored = attachments.get_object(Bucket=BUCKET, Key="task1/notes.txt")
    assert stored["Body"].read() == b"hello from smartci"


def test_get_attachment(attachments):
    attachments.put_object(
        Bucket=BUCKET,
        Key="task1/notes.txt",
        Body=b"stored note",
    )

    result = handler.lambda_handler({
        "action": "get_attachment",
        "task_id": "task1",
        "filename": "notes.txt",
    }, None)

    assert result["statusCode"] == 200
    assert json.loads(result["body"])["content"] == "stored note"


def test_delete_attachment(attachments):
    attachments.put_object(
        Bucket=BUCKET,
        Key="task1/notes.txt",
        Body=b"stored note",
    )

    result = handler.lambda_handler({
        "action": "delete_attachment",
        "task_id": "task1",
        "filename": "notes.txt",
    }, None)

    assert result["statusCode"] == 200
    with pytest.raises(ClientError):
        attachments.get_object(Bucket=BUCKET, Key="task1/notes.txt")


def test_missing_attachment(attachments):
    result = handler.get_attachment("task1", "missing.txt")

    assert result["statusCode"] == 404
    assert result["body"] == "Attachment not found"

    deleted = handler.delete_attachment("task1", "missing.txt")
    assert deleted["statusCode"] == 404


def test_invalid_filename(attachments):
    result = handler.upload_attachment("task1", "../secrets.txt", "data")

    assert result["statusCode"] == 400
    assert result["body"] == "Invalid filename"
    listed = attachments.list_objects_v2(Bucket=BUCKET)
    assert listed.get("KeyCount", 0) == 0


def test_empty_attachment(attachments):
    result = handler.upload_attachment("task1", "notes.txt", "")

    assert result["statusCode"] == 400
    assert result["body"] == "Attachment content cannot be empty"
    with pytest.raises(ClientError):
        attachments.head_object(Bucket=BUCKET, Key="task1/notes.txt")


def test_s3_exception(attachments):
    def explode(**kwargs):
        raise ClientError(
            {
                "Error": {
                    "Code": "InternalError",
                    "Message": "hidden-account-detail",
                }
            },
            "PutObject",
        )

    attachments.put_object = explode
    result = handler.upload_attachment("task1", "notes.txt", "data")

    assert result["statusCode"] == 500
    assert "hidden-account-detail" not in result["body"]
    assert "InternalError" not in result["body"]
