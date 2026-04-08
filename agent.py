import os
import logging
import google.cloud.logging
from dotenv import load_dotenv

from google.adk import Agent
from google.adk.agents import SequentialAgent
from google.adk.tools.tool_context import ToolContext

from google.cloud import firestore

# --- Setup Logging and Environment ---

cloud_logging_client = google.cloud.logging.Client()
cloud_logging_client.setup_logging()

load_dotenv()

# ✅ MODEL FIXED HERE
model_name = "gemini-2.5-flash"

# --- Firestore Setup ---
db = firestore.Client()

# =========================
# 🧰 TOOL FUNCTIONS
# =========================

def add_prompt_to_state(tool_context: ToolContext, prompt: str) -> dict:
    """Store user prompt"""
    tool_context.state["PROMPT"] = prompt
    logging.info(f"[STATE] PROMPT saved: {prompt}")
    return {"status": "stored"}


# -------- TASK TOOLS --------

def save_task(tool_context: ToolContext, task: str) -> dict:
    user_id = tool_context.state.get("user_id", "default")

    db.collection("tasks").add({
        "user_id": user_id,
        "task": task,
        "created_at": firestore.SERVER_TIMESTAMP
    })

    logging.info(f"[DB] Task saved: {task}")
    return {"status": "task_saved", "task": task}


def get_tasks(tool_context: ToolContext) -> dict:
    user_id = tool_context.state.get("user_id", "default")

    docs = db.collection("tasks").where("user_id", "==", user_id).stream()
    tasks = [doc.to_dict().get("task") for doc in docs]

    logging.info(f"[DB] Tasks fetched: {tasks}")
    return {"tasks": tasks}


# -------- CALENDAR TOOL (MCP SIMULATION) --------

def create_event(tool_context: ToolContext, title: str, time: str) -> dict:
    logging.info(f"[MCP] Event created: {title} at {time}")
    return {"event": f"{title} scheduled at {time}"}


# -------- NOTES TOOLS --------

def save_note(tool_context: ToolContext, note: str) -> dict:
    user_id = tool_context.state.get("user_id", "default")

    db.collection("notes").add({
        "user_id": user_id,
        "note": note,
        "created_at": firestore.SERVER_TIMESTAMP
    })

    logging.info(f"[DB] Note saved: {note}")
    return {"status": "note_saved", "note": note}


def get_notes(tool_context: ToolContext) -> dict:
    user_id = tool_context.state.get("user_id", "default")

    docs = db.collection("notes").where("user_id", "==", user_id).stream()
    notes = [doc.to_dict().get("note") for doc in docs]

    logging.info(f"[DB] Notes fetched: {notes}")
    return {"notes": notes}


# =========================
# 🤖 SUB-AGENTS
# =========================

# ✅ TASK AGENT
task_agent = Agent(
    name="task_agent",
    model=model_name,
    description="Handles task creation and retrieval",
    instruction="""
    You are a Task Manager Agent.

    - Add tasks using save_task
    - Retrieve tasks using get_tasks

    USER PROMPT:
    { PROMPT }
    """,
    tools=[save_task, get_tasks],
    output_key="task_data"
)


# ✅ CALENDAR AGENT
calendar_agent = Agent(
    name="calendar_agent",
    model=model_name,
    description="Handles scheduling",
    instruction="""
    You are a Calendar Agent.

    - Schedule events using create_event

    USER PROMPT:
    { PROMPT }
    """,
    tools=[create_event],
    output_key="calendar_data"
)


# ✅ NOTES AGENT
notes_agent = Agent(
    name="notes_agent",
    model=model_name,
    description="Handles notes",
    instruction="""
    You are a Notes Agent.

    - Save notes using save_note
    - Retrieve notes using get_notes

    USER PROMPT:
    { PROMPT }
    """,
    tools=[save_note, get_notes],
    output_key="notes_data"
)


# =========================
# 🧠 COORDINATOR AGENT
# =========================

coordinator_agent = Agent(
    name="coordinator_agent",
    model=model_name,
    description="Routes tasks to appropriate agents",
    instruction="""
    You are a Productivity Coordinator.

    Analyze the USER PROMPT and decide:

    - Task-related → task_agent
    - Scheduling → calendar_agent
    - Notes → notes_agent

    If complex:
    - Break into steps
    - Call multiple agents

    USER PROMPT:
    { PROMPT }
    """,
    sub_agents=[task_agent, calendar_agent, notes_agent],
    output_key="final_output"
)


# =========================
# 🔄 WORKFLOW
# =========================

productivity_workflow = SequentialAgent(
    name="productivity_workflow",
    description="Main execution pipeline",
    sub_agents=[
        coordinator_agent
    ]
)


# =========================
# 🎯 ROOT AGENT
# =========================

root_agent = Agent(
    name="productivity_assistant",
    model=model_name,
    description="Entry point for assistant",
    instruction="""
    You are an AI Productivity Assistant.

    - Greet the user
    - Ask how you can help
    - Save input using add_prompt_to_state
    - Pass control to productivity_workflow

    Keep responses helpful and friendly.
    """,
    tools=[add_prompt_to_state],
    sub_agents=[productivity_workflow]
)