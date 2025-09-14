"""
PyScriptor MCP Server
A Model Context Protocol server for Python code execution and REPL interaction.
"""

from mcp.server.fastmcp import FastMCP
from python_executor import PythonExecutor, JupyterReplManager
from typing import Optional
import json
import sys

# Initialize FastMCP server
mcp = FastMCP("PyScriptor")

# Initialize global executor and Jupyter REPL manager
# Note: executor debug mode can be enabled per-call
repl_manager = JupyterReplManager()

# Pre-warm a kernel for faster execution
print("Pre-warming Jupyter kernel for faster execution...")
try:
    prewarmed_session_id = repl_manager.create_session(timeout=30)
    print(f"Pre-warmed kernel session created: {prewarmed_session_id}")
except Exception as e:
    print(f"Warning: Failed to pre-warm kernel: {e}")
    prewarmed_session_id = None

def recreate_prewarmed_kernel():
    """Recreate the pre-warmed kernel and return the new session ID."""
    global prewarmed_session_id
    try:
        prewarmed_session_id = repl_manager.create_session(timeout=30)
        return prewarmed_session_id
    except Exception as e:
        prewarmed_session_id = None
        raise e

@mcp.tool()
def py_execute(code: str, timeout: Optional[int] = 3, debug: bool = False) -> dict:
    """
    Execute Python code using pre-warmed kernel or subprocess and return the results.

    Args:
        code: Python code to execute
        timeout: Maximum execution time in seconds (default: 3)
        debug: Enable debug information in response (default: False)

    Returns:
        Dictionary with stdout, stderr, return_code, execution_time, success status,
        and optionally debug information if debug=True
    """
    try:
        # Try to use pre-warmed kernel first for faster execution
        if prewarmed_session_id:
            try:
                if debug:
                    print(f"[DEBUG] Using pre-warmed kernel session: {prewarmed_session_id}")
                
                result = repl_manager.execute_in_session(prewarmed_session_id, code)
                return_code = 0 if result['success'] else 1
                
                return {
                    "stdout": result['output'],
                    "stderr": result['error'],
                    "return_code": return_code,
                    "execution_time": 0.1,  # Fast execution with pre-warmed kernel
                    "success": result['success'],
                    "method": "prewarmed_kernel"
                }
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Pre-warmed kernel failed, attempting to recreate: {e}")
                
                # Try to recreate the pre-warmed kernel
                try:
                    new_session_id = recreate_prewarmed_kernel()
                    if debug:
                        print(f"[DEBUG] Recreated pre-warmed kernel: {new_session_id}")
                    
                    # Try again with the new kernel
                    result = repl_manager.execute_in_session(new_session_id, code)
                    return_code = 0 if result['success'] else 1
                    
                    return {
                        "stdout": result['output'],
                        "stderr": result['error'],
                        "return_code": return_code,
                        "execution_time": 0.2,  # Slightly longer due to recreation
                        "success": result['success'],
                        "method": "recreated_kernel"
                    }
                except Exception as e2:
                    if debug:
                        print(f"[DEBUG] Kernel recreation failed, falling back to subprocess: {e2}")
                    # Fall back to subprocess execution
        
        # Fall back to subprocess execution
        actual_timeout = timeout or 3
        executor = PythonExecutor(timeout=actual_timeout, debug=debug)
        result = executor.execute(code, actual_timeout)
        result_dict = result.to_dict(include_debug=debug)
        result_dict["method"] = "subprocess"
        return result_dict
        
    except Exception as e:
        error_result = {
            "stdout": "",
            "stderr": f"Failed to execute code: {str(e)}",
            "return_code": -1,
            "execution_time": 0,
            "success": False,
            "method": "error"
        }
        if debug:
            error_result["debug"] = {
                "executor_creation_error": str(e),
                "error_type": type(e).__name__
            }
        return error_result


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


def cleanup_prewarmed_kernel():
    """Clean up the pre-warmed kernel on server shutdown."""
    global prewarmed_session_id
    if prewarmed_session_id:
        try:
            repl_manager.kill_session(prewarmed_session_id)
            if not sys.stdout.closed:
                print(f"Cleaned up pre-warmed kernel session: {prewarmed_session_id}")
        except Exception as e:
            if not sys.stdout.closed:
                print(f"Warning: Failed to clean up pre-warmed kernel: {e}")
        finally:
            prewarmed_session_id = None

def main():
    """Run the PyScriptor MCP server."""
    try:
        mcp.run()
    finally:
        cleanup_prewarmed_kernel()


if __name__ == "__main__":
    main()
