"""The agent’s actions: validate inputs, call storage, and return plain data.

Tools do not generate conversational replies. agent.py sends their result
back to the model, which explains the result in ordinary language.
"""
from datetime import datetime, timezone
from storage import (
    db_add_task,
    db_list_tasks,
    db_complete_task,
    db_save_note,
    db_search_notes,
)


def get_current_time(**kwargs) -> dict:
    """Returns the current server date and time (cloud servers run on UTC).

    Not connected to the agent yet: Lesson 7 wires it into agent.py.
    """
    # UTC is an explicit timezone, not merely a label added to local time.
    # **kwargs accepts the user_id that the dispatcher supplies to every tool.
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return {
        "status": "success",
        "current_time": now
    }


def add_task(title: str, user_id: str = "default_user") -> dict:
    # Reject blank or unexpected input before writing anything to SQLite.
    if not isinstance(title, str) or not title.strip():
        return {
            "status": "error",
            "message": "Task title cannot be empty."
        }

    clean_title = title.strip()
    # storage.py handles SQL; this function handles the tool’s public contract.
    task = db_add_task(title=clean_title, user_id=user_id)
    return {
        "status": "success",
        "message": f"Added task #{task['id']}: '{clean_title}'",
        "task": task
    }


def list_tasks(user_id: str = "default_user") -> dict:
    # The database filters by user_id. Include IDs so a follow-up can target
    # a particular task, even when two tasks have the same title.
    tasks = db_list_tasks(user_id=user_id)
    return {
        "status": "success",
        "count": len(tasks),
        "tasks": tasks
    }


def complete_task(task_id: int, user_id: str = "default_user") -> dict:
    try:
        # A model might provide "3" rather than 3. Convert usable values and
        # return an error for values that cannot be interpreted as an integer.
        target_id = int(task_id)
    except (ValueError, TypeError):
        return {
            "status": "error",
            "message": f"Invalid task_id '{task_id}'. Please provide a valid number."
        }

    # A valid numeric ID may still be missing or belong to a different user.
    updated_task = db_complete_task(task_id=target_id, user_id=user_id)
    if not updated_task:
        return {
            "status": "error",
            "message": f"Task with ID {target_id} was not found."
        }

    return {
        "status": "success",
        "message": f"Completed task #{target_id}: '{updated_task['title']}'",
        "task": updated_task
    }


def save_note(content: str, user_id: str = "default_user") -> dict:
    # A note needs meaningful text; whitespace alone is not a useful record.
    if not isinstance(content, str) or not content.strip():
        return {
            "status": "error",
            "message": "Note content cannot be empty."
        }

    clean_content = content.strip()
    # Return the stored record as well as a readable success message.
    note = db_save_note(content=clean_content, user_id=user_id)
    return {
        "status": "success",
        "message": f"Saved note #{note['id']}.",
        "note": note
    }


def search_notes(query: str = "", user_id: str = "default_user") -> dict:
    # An omitted/empty query lists all notes for this user. The storage layer
    # performs a case-insensitive SQL keyword match for non-empty queries.
    if query is None:
        query = ""
    query_clean = str(query).strip()
    matches = db_search_notes(query=query_clean, user_id=user_id)
    return {
        "status": "success",
        "query": query_clean,
        "count": len(matches),
        "notes": matches
    }
