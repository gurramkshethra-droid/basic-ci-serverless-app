import os
import json
import re
import uuid
import boto3
from botocore.exceptions import BotoCoreError, ClientError

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")

TABLE_NAME = os.environ.get("TABLE_NAME", "TasksTable")
table = dynamodb.Table(TABLE_NAME)

TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
MISSING_CODES = {"NoSuchKey", "NotFound", "404"}


def add_task(task):
    if not task:
        return {"statusCode": 400, "body": "Task cannot be empty"}

    task_id = str(uuid.uuid4())

    table.put_item(
        Item={
            "task_id": task_id,
            "task_name": task,
            "status": "Pending"
        }
    )

    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": "Task added successfully",
            "task_id": task_id
        })
    }


def get_task(task_id):
    if not task_id:
        return {"statusCode": 400, "body": "Task ID required"}

    response = table.get_item(Key={"task_id": task_id})
    item = response.get("Item")

    if not item:
        return {"statusCode": 404, "body": "Task not found"}

    return {
        "statusCode": 200,
        "body": json.dumps(item)
    }


def update_task(task_id, new_task):
    if not task_id:
        return {"statusCode": 400, "body": "Task ID required"}

    if not new_task:
        return {"statusCode": 400, "body": "Task cannot be empty"}

    response = table.update_item(
        Key={"task_id": task_id},
        UpdateExpression="SET task_name = :name",
        ExpressionAttributeValues={":name": new_task},
        ConditionExpression="attribute_exists(task_id)",
        ReturnValues="ALL_NEW"
    )

    return {
        "statusCode": 200,
        "body": json.dumps(response["Attributes"])
    }


def delete_task(task_id):
    if not task_id:
        return {"statusCode": 400, "body": "Task ID required"}

    table.delete_item(
        Key={"task_id": task_id},
        ConditionExpression="attribute_exists(task_id)"
    )

    return {
        "statusCode": 200,
        "body": "Task deleted successfully"
    }


def _attachment_bucket():
    return os.environ.get("ATTACHMENTS_BUCKET", "").strip()


def _attachment_key(task_id, filename):
    return "{0}/{1}".format(task_id, filename)


def _validate_attachment_names(task_id, filename):
    if not task_id or not str(task_id).strip():
        return {"statusCode": 400, "body": "Task ID required"}
    if not TASK_ID_RE.match(str(task_id)):
        return {"statusCode": 400, "body": "Invalid task ID"}
    if filename is None or not str(filename).strip():
        return {"statusCode": 400, "body": "Filename required"}
    if not FILENAME_RE.match(str(filename)):
        return {"statusCode": 400, "body": "Invalid filename"}
    return None


def _attachment_failure(exc):
    """Return a safe response for an S3 client or connection error."""
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        if code in MISSING_CODES:
            return {"statusCode": 404, "body": "Attachment not found"}
    return {
        "statusCode": 500,
        "body": "Could not complete the attachment request"
    }


def upload_attachment(task_id, filename, content):
    invalid = _validate_attachment_names(task_id, filename)
    if invalid:
        return invalid
    if content is None or content == "" or content == b"":
        return {"statusCode": 400, "body": "Attachment content cannot be empty"}
    if isinstance(content, str):
        body = content.encode("utf-8")
    elif isinstance(content, bytes):
        body = content
    else:
        return {"statusCode": 400, "body": "Invalid attachment content"}

    bucket = _attachment_bucket()
    if not bucket:
        return {"statusCode": 500, "body": "Attachment storage is not configured"}

    key = _attachment_key(task_id, filename)
    try:
        s3.put_object(Bucket=bucket, Key=key, Body=body)
    except (ClientError, BotoCoreError) as exc:
        return _attachment_failure(exc)

    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": "Attachment uploaded successfully",
            "task_id": task_id,
            "filename": filename,
            "key": key
        })
    }


def get_attachment(task_id, filename):
    invalid = _validate_attachment_names(task_id, filename)
    if invalid:
        return invalid

    bucket = _attachment_bucket()
    if not bucket:
        return {"statusCode": 500, "body": "Attachment storage is not configured"}

    key = _attachment_key(task_id, filename)
    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        raw = response["Body"].read()
    except (ClientError, BotoCoreError) as exc:
        return _attachment_failure(exc)

    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        return {
            "statusCode": 500,
            "body": "Could not complete the attachment request"
        }

    return {
        "statusCode": 200,
        "body": json.dumps({
            "task_id": task_id,
            "filename": filename,
            "key": key,
            "content": content
        })
    }


def delete_attachment(task_id, filename):
    invalid = _validate_attachment_names(task_id, filename)
    if invalid:
        return invalid

    bucket = _attachment_bucket()
    if not bucket:
        return {"statusCode": 500, "body": "Attachment storage is not configured"}

    key = _attachment_key(task_id, filename)
    try:
        s3.head_object(Bucket=bucket, Key=key)
        s3.delete_object(Bucket=bucket, Key=key)
    except (ClientError, BotoCoreError) as exc:
        return _attachment_failure(exc)

    return {
        "statusCode": 200,
        "body": "Attachment deleted successfully"
    }


def lambda_handler(event, context):
    action = event.get("action")
    task = event.get("task", "")
    task_id = event.get("task_id", "")

    try:
        if action == "add":
            return add_task(task)

        elif action == "get":
            return get_task(task_id)

        elif action == "update":
            return update_task(task_id, event.get("new_task", ""))

        elif action == "delete":
            return delete_task(task_id)

        elif action == "upload_attachment":
            return upload_attachment(
                task_id,
                event.get("filename", ""),
                event.get("content", "")
            )

        elif action == "get_attachment":
            return get_attachment(task_id, event.get("filename", ""))

        elif action == "delete_attachment":
            return delete_attachment(task_id, event.get("filename", ""))

        return {
            "statusCode": 400,
            "body": "Invalid action"
        }

    except dynamodb.meta.client.exceptions.ConditionalCheckFailedException:
        return {
            "statusCode": 404,
            "body": "Task not found"
        }

    except Exception:
        return {
            "statusCode": 500,
            "body": "Internal server error"
        }
