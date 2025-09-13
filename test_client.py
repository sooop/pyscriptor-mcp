"""
Simple test client for PyScriptor MCP server.
"""

import subprocess
import json
import sys
import time

def test_py_execute():
    """Test the py-execute tool."""
    print("Testing py-execute tool...")

    # Simple calculation
    result = run_mcp_tool("py_execute", {
        "code": "print('Hello from PyScriptor!')\nresult = 2 + 2\nprint(f'2 + 2 = {result}')",
        "timeout": 10
    })

    print("Result:", json.dumps(result, indent=2))
    print()

def test_repl_session():
    """Test REPL session management."""
    print("Testing REPL session...")

    # Start REPL
    print("Starting REPL...")
    session_result = run_mcp_tool("start_repl", {"timeout": 30})
    print("Start REPL result:", json.dumps(session_result, indent=2))

    if not session_result.get("success"):
        print("Failed to start REPL session")
        return

    session_id = session_result["session_id"]

    # Execute code in REPL
    print(f"\\nExecuting code in session {session_id}...")
    exec_result = run_mcp_tool("execute_in_repl", {
        "session_id": session_id,
        "code": "x = 10"
    })
    print("Execute result:", json.dumps(exec_result, indent=2))

    # Execute more code
    print("\\nExecuting more code...")
    exec_result2 = run_mcp_tool("execute_in_repl", {
        "session_id": session_id,
        "code": "y = 20\\nprint(f'x + y = {x + y}')"
    })
    print("Execute result 2:", json.dumps(exec_result2, indent=2))

    # Test expression evaluation
    print("\\nTesting expression evaluation...")
    exec_result3 = run_mcp_tool("execute_in_repl", {
        "session_id": session_id,
        "code": "x * y"  # This should show the result
    })
    print("Execute result 3:", json.dumps(exec_result3, indent=2))

    # List sessions
    print("\\nListing sessions...")
    list_result = run_mcp_tool("list_repls", {})
    print("List result:", json.dumps(list_result, indent=2))

    # Kill session
    print(f"\\nKilling session {session_id}...")
    kill_result = run_mcp_tool("kill_repl", {"session_id": session_id})
    print("Kill result:", json.dumps(kill_result, indent=2))

    print()

def run_mcp_tool(tool_name, args):
    """Run an MCP tool and return the result."""
    try:
        # This is a simple test - in a real client you'd use the MCP protocol
        # For now, we'll just test the functions directly
        import main

        if tool_name == "py_execute":
            return main.py_execute(**args)
        elif tool_name == "start_repl":
            return main.start_repl(**args)
        elif tool_name == "execute_in_repl":
            return main.execute_in_repl(**args)
        elif tool_name == "list_repls":
            return main.list_repls(**args)
        elif tool_name == "kill_repl":
            return main.kill_repl(**args)
        elif tool_name == "kill_all_repls":
            return main.kill_all_repls(**args)
        else:
            return {"error": f"Unknown tool: {tool_name}"}

    except Exception as e:
        return {"error": str(e)}

def main():
    print("PyScriptor MCP Server Test Client")
    print("=" * 40)

    # Test py-execute
    test_py_execute()

    # Test REPL session
    test_repl_session()

    print("All tests completed!")

if __name__ == "__main__":
    main()