import os
import json
import uuid
import boto3

dynamodb = boto3.resource("dynamodb")

TABLE_NAME = os.environ.get("TABLE_NAME", "TasksTable")
table = dynamodb.Table(TABLE_NAME)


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
