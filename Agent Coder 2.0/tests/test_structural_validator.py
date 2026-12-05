"""Unit tests for deterministic structural validator."""

import sys
import os
sys.path.insert(0, os.path.abspath("Agent Coder 2.0"))

import pytest
from structural_validator import validate_trajectory_structure, is_conversational_turn, user_requests_action

SAMPLE_SCHEMAS = [
    {
        "name": "cd",
        "description": "Change directory",
        "parameters": {
            "type": "object",
            "properties": {"folder": {"type": "string"}},
            "required": ["folder"]
        }
    },
    {
        "name": "mkdir",
        "description": "Create directory",
        "parameters": {
            "type": "object",
            "properties": {"dir_name": {"type": "string"}},
            "required": ["dir_name"]
        }
    },
    {
        "name": "tail",
        "description": "Display last lines",
        "parameters": {
            "type": "object",
            "properties": {
                "file_name": {"type": "string"},
                "lines": {"type": "integer"}
            },
            "required": ["file_name"]
        }
    }
]

def test_turn_count_mismatch():
    questions = [[{"role": "user", "content": "List files"}], [{"role": "user", "content": "Move files"}]]
    trajectory = [[{"ls": "{}"}]]  # 1 turn instead of 2
    findings = validate_trajectory_structure("test_1", questions, SAMPLE_SCHEMAS, trajectory)
    assert any(f["check"] == "turn_count" for f in findings)

def test_unexpected_empty_turn():
    questions = [[{"role": "user", "content": "Please create a new folder named workspace"}]]
    trajectory = [[]]  # 0 calls
    findings = validate_trajectory_structure("test_2", questions, SAMPLE_SCHEMAS, trajectory)
    assert any(f["check"] == "no_unexpected_empty_turn" for f in findings)

def test_conversational_turn_allows_empty():
    questions = [[{"role": "user", "content": "Thank you, that was very helpful!"}]]
    trajectory = [[]]  # 0 calls is expected
    findings = validate_trajectory_structure("test_3", questions, SAMPLE_SCHEMAS, trajectory)
    assert not any(f["check"] == "no_unexpected_empty_turn" for f in findings)

def test_invalid_tool_name():
    questions = [[{"role": "user", "content": "Run custom action"}]]
    trajectory = [[[{"unauthorized_tool": "{}"}]]]
    findings = validate_trajectory_structure("test_4", questions, SAMPLE_SCHEMAS, trajectory)
    assert any(f["check"] == "valid_tool_name" for f in findings)

def test_missing_required_parameter():
    questions = [[{"role": "user", "content": "Change folder"}]]
    trajectory = [[[{"cd": "{}"}]]]  # missing 'folder'
    findings = validate_trajectory_structure("test_5", questions, SAMPLE_SCHEMAS, trajectory)
    assert any(f["check"] == "schema_required_param" for f in findings)

def test_parameter_type_mismatch():
    questions = [[{"role": "user", "content": "Show last lines"}]]
    trajectory = [[[{"tail": '{"file_name": "log.txt", "lines": "twenty"}'}]]]  # lines should be int
    findings = validate_trajectory_structure("test_6", questions, SAMPLE_SCHEMAS, trajectory)
    assert any(f["check"] == "schema_param_type" for f in findings)

def test_valid_trajectory_passes():
    questions = [[{"role": "user", "content": "Create workspace and change directory"}]]
    trajectory = [[[{"mkdir": '{"dir_name": "workspace"}'}, {"cd": '{"folder": "workspace"}'}]]]
    findings = validate_trajectory_structure("test_7", questions, SAMPLE_SCHEMAS, trajectory)
    assert len(findings) == 0
