import json
from unittest.mock import MagicMock

import pytest

from src import handler


@pytest.fixture
def mock_table(monkeypatch):
    table = MagicMock()
    monkeypatch.setattr(handler, "table", table)
    return table


def test_add_task(mock_table):
    result = handler.add_task("Complete assignment")

    assert result["statusCode"] == 200
    mock_table.put_item.assert_called_once()


def test_add_empty_task(mock_table):
    result = handler.add_task("")

    assert result["statusCode"] == 400
    mock_table.put_item.assert_not_called()


def test_get_task(mock_table):
    mock_table.get_item.return_value = {
        "Item": {
            "task_id": "123",
            "task_name": "Study Python"
        }
    }

    result = handler.get_task("123")

    assert result["statusCode"] == 200
    assert json.loads(result["body"])["task_name"] == "Study Python"


def test_get_missing_task(mock_table):
    mock_table.get_item.return_value = {}

    result = handler.get_task("123")

    assert result["statusCode"] == 404


def test_update_task(mock_table):
    mock_table.update_item.return_value = {
        "Attributes": {
            "task_id": "123",
            "task_name": "New task"
        }
    }

    result = handler.update_task("123", "New task")

    assert result["statusCode"] == 200
    mock_table.update_item.assert_called_once()


def test_update_empty_task(mock_table):
    result = handler.update_task("123", "")

    assert result["statusCode"] == 400


def test_delete_task(mock_table):
    result = handler.delete_task("123")

    assert result["statusCode"] == 200
    mock_table.delete_item.assert_called_once()


def test_delete_missing_id(mock_table):
    result = handler.delete_task("")

    assert result["statusCode"] == 400


def test_lambda_invalid_action(mock_table):
    result = handler.lambda_handler(
        {"action": "wrong"},
        None
    )

    assert result["statusCode"] == 400
