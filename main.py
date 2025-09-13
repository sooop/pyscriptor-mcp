"""
PyScriptor MCP Server
A Model Context Protocol server for Python code execution and REPL interaction.
"""

from mcp.server.fastmcp import FastMCP
from python_executor import PythonExecutor, JupyterReplManager
from typing import Optional
import json

# Initialize FastMCP server
mcp = FastMCP("PyScriptor")

# Initialize global executor and Jupyter REPL manager
executor = PythonExecutor()
repl_manager = JupyterReplManager()


@mcp.tool()
def py_execute(code: str, timeout: Optional[int] = 30) -> dict:
    """
    Execute Python code in a new subprocess and return the results.

    Args:
        code: Python code to execute
        timeout: Maximum execution time in seconds (default: 30)

    Returns:
        Dictionary with stdout, stderr, return_code, execution_time, and success status
    """
    try:
        result = executor.execute(code, timeout)
        return result.to_dict()
    except Exception as e:
        return {
            "stdout": "",
            "stderr": f"Failed to execute code: {str(e)}",
            "return_code": -1,
            "execution_time": 0,
            "success": False
        }


@mcp.tool()
def start_repl(timeout: Optional[int] = 30) -> dict:
    """
    Start a new Python REPL session.

    Args:
        timeout: REPL timeout in seconds (default: 30)

    Returns:
        Dictionary with session_id and status
    """
    try:
        session_id = repl_manager.create_session(timeout)
        return {
            "session_id": session_id,
            "success": True,
            "message": f"REPL session {session_id} started successfully"
        }
    except Exception as e:
        return {
            "session_id": None,
            "success": False,
            "message": f"Failed to start REPL session: {str(e)}"
        }


@mcp.tool()
def execute_in_repl(session_id: str, code: str) -> dict:
    """
    Execute code in an existing REPL session.

    Args:
        session_id: ID of the REPL session
        code: Python code to execute

    Returns:
        Dictionary with session_id, output, error, success status, timestamp, and execution_count
    """
    try:
        result = repl_manager.execute_in_session(session_id, code)
        return result
    except Exception as e:
        return {
            "session_id": session_id,
            "output": "",
            "error": f"Error: {str(e)}",
            "success": False,
            "timestamp": None,
            "execution_count": 0
        }


@mcp.tool()
def list_repls() -> dict:
    """
    List all active REPL sessions.

    Returns:
        Dictionary with list of active sessions and their information
    """
    try:
        sessions = repl_manager.list_sessions()
        return {
            "success": True,
            "count": len(sessions),
            "sessions": sessions
        }
    except Exception as e:
        return {
            "success": False,
            "count": 0,
            "sessions": [],
            "error": str(e)
        }


@mcp.tool()
def kill_repl(session_id: str) -> dict:
    """
    Kill a specific REPL session.

    Args:
        session_id: ID of the REPL session to kill

    Returns:
        Dictionary with success status and message
    """
    try:
        success = repl_manager.kill_session(session_id)
        if success:
            return {
                "success": True,
                "message": f"REPL session {session_id} killed successfully"
            }
        else:
            return {
                "success": False,
                "message": f"REPL session {session_id} not found"
            }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to kill REPL session {session_id}: {str(e)}"
        }


@mcp.tool()
def kill_all_repls() -> dict:
    """
    Kill all active REPL sessions.

    Returns:
        Dictionary with success status, count of killed sessions, and message
    """
    try:
        count = repl_manager.kill_all_sessions()
        return {
            "success": True,
            "killed_count": count,
            "message": f"Successfully killed {count} REPL sessions"
        }
    except Exception as e:
        return {
            "success": False,
            "killed_count": 0,
            "message": f"Failed to kill REPL sessions: {str(e)}"
        }


def main():
    """Run the PyScriptor MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
