"""Unit tests for path-with-spaces extraction in GoalDecomposer."""

from uuid import uuid4

from app.planner.decomposer import TaskDecompositionEngine


def test_decomposer_preserves_quoted_path_with_spaces():
    decomposer = TaskDecompositionEngine()
    tasks = decomposer._decompose_directory_inspection_goal(
        'list folders in "C:\\Program Files\\My App"', uuid4()
    )
    leaf = [t for t in tasks if t.inputs.get("path")][0]
    assert leaf.inputs["path"] == "C:\\Program Files\\My App"


def test_decomposer_preserves_unquoted_path_with_spaces():
    decomposer = TaskDecompositionEngine()
    tasks = decomposer._decompose_directory_inspection_goal(
        "list folders in D:\\My Projects\\Major Work and summarize", uuid4()
    )
    leaf = [t for t in tasks if t.inputs.get("path")][0]
    assert leaf.inputs["path"] == "D:\\My Projects\\Major Work\\"


def test_decomposer_preserves_simple_drive_root():
    decomposer = TaskDecompositionEngine()
    tasks = decomposer._decompose_directory_inspection_goal(
        "list folders in D:\\", uuid4()
    )
    leaf = [t for t in tasks if t.inputs.get("path")][0]
    assert leaf.inputs["path"] == "D:\\"
