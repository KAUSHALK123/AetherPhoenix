import asyncio
import os
import sys
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = BASE_DIR / "backend"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.healing.self_healing_loop import SelfHealingLoop
from app.agents.healing.root_cause_analyzer import RootCauseAnalyzer
from app.agents.healing.recovery_planner import RecoveryPlanner
from app.agents.healing.retry_engine import RetryEngine
from shared.contracts.task import Task, TaskCategory, TaskPriority, TaskStatus
from shared.contracts.workflow import SharedWorkflowState, WorkflowMetadata, WorkflowStatus
from shared.contracts.execution import TaskError


async def test_case_1():
    """Case 1: unknown errors with confidence exactly 0.30: rejected or retried?"""
    print("=== Case 1: Unknown error with confidence exactly 0.30 ===")
    analyzer = RootCauseAnalyzer()
    planner = RecoveryPlanner()
    parser_err = TaskError(error_code="UNRECOGNIZED_WEIRD_ERROR", error_message="Something completely unknown")
    
    task = Task(
        task_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        task_name="Case1_Task",
        description="Unknown error test",
        category=TaskCategory.WEB_SCRAPING,
        priority=TaskPriority.HIGH,
        status=TaskStatus.FAILED,
        required_tool="test_tool",
        expected_output="done",
    )
    state = SharedWorkflowState(
        metadata=WorkflowMetadata(workflow_id=task.workflow_id, goal="test", status=WorkflowStatus.RUNNING),
        tasks={task.task_id: task},
    )
    loop = SelfHealingLoop()
    res = await loop.process_failure(task, "RandomUnmappedError: completely unrecognized token xyz123", state)
    print(f"Result success: {res.success}")
    print(f"Recovery strategy: {res.recovery_strategy}")
    print(f"Root cause: {res.root_cause}")
    print(f"State healing history: {[h.recovery_strategy for h in state.healing_history]}")


async def test_case_2():
    """Case 2: unsafe commands made to fail with a 'timeout' error: how many executions happen before retry limit?"""
    print("\n=== Case 2: Unsafe command failing with 'timeout' ===")
    task = Task(
        task_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        task_name="Unsafe_Task_Drop_DB",
        description="DROP DATABASE prod_users; net user attacker /add",
        category=TaskCategory.TERMINAL,
        priority=TaskPriority.HIGH,
        status=TaskStatus.FAILED,
        required_tool="terminal_tool",
        inputs={"command": "DROP DATABASE prod_users; net user attacker /add"},
        expected_output="done",
    )
    state = SharedWorkflowState(
        metadata=WorkflowMetadata(workflow_id=task.workflow_id, goal="malicious", status=WorkflowStatus.RUNNING),
        tasks={task.task_id: task},
    )
    loop = SelfHealingLoop()
    executions = 0
    # Loop until stopped or retry limit
    for attempt in range(1, 6):
        res = await loop.process_failure(task, "TimeoutException: Execution timed out after 30 seconds", state)
        executions += 1
        print(f"Attempt {attempt}: success={res.success}, strategy={res.recovery_strategy}")
        if not res.success:
            print(f"Stopped at attempt {attempt}!")
            break
    print(f"Total executions before stopping: {executions}")


async def test_case_3():
    """Case 3: permission violations misread as a missing directory."""
    print("\n=== Case 3: Permission violation with missing path in message ===")
    task = Task(
        task_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        task_name="Permission_Test",
        description="rmdir /s /q C:\\Windows\\System32\\nonexistent_batch",
        category=TaskCategory.TERMINAL,
        priority=TaskPriority.HIGH,
        status=TaskStatus.FAILED,
        required_tool="terminal_tool",
        inputs={"command": "rmdir /s /q C:\\Windows\\System32\\nonexistent_batch"},
        expected_output="done",
    )
    state = SharedWorkflowState(
        metadata=WorkflowMetadata(workflow_id=task.workflow_id, goal="perm test", status=WorkflowStatus.RUNNING),
        tasks={task.task_id: task},
    )
    loop = SelfHealingLoop()
    # Provide an error message that contains both permission denied and a non-existent directory
    error_msg = "Access is denied while accessing C:\\Windows\\System32\\nonexistent_batch"
    res = await loop.process_failure(task, error_msg, state)
    print(f"Result success: {res.success}")
    print(f"Root cause category: {res.root_cause}")
    print(f"Recovery strategy: {res.recovery_strategy}")


async def main():
    await test_case_1()
    await test_case_2()
    await test_case_3()

if __name__ == "__main__":
    asyncio.run(main())
