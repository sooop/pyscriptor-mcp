"""
Test MCP client to simulate Claude Desktop communication
"""
import json
import subprocess
import sys
import time

def test_mcp_protocol():
    """Test using actual MCP protocol communication"""
    print("Testing with actual MCP protocol...")

    # Start MCP server as subprocess
    server_process = subprocess.Popen(
        [sys.executable, "main.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    try:
        # Initialize MCP connection
        init_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {}
                },
                "clientInfo": {
                    "name": "test-client",
                    "version": "1.0.0"
                }
            }
        }

        print("Sending initialize request...")
        server_process.stdin.write(json.dumps(init_request) + "\n")
        server_process.stdin.flush()

        # Read response
        response_line = server_process.stdout.readline()
        print(f"Initialize response: {response_line.strip()}")

        # Send initialized notification
        initialized_notification = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized"
        }

        server_process.stdin.write(json.dumps(initialized_notification) + "\n")
        server_process.stdin.flush()

        # Test py_execute tool
        print("\nTesting py_execute tool...")
        start_time = time.time()

        execute_request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "py_execute",
                "arguments": {
                    "code": "print('Hello from MCP!')\nimport time\ntime.sleep(1)\nprint('Done!')",
                    "timeout": 10
                }
            }
        }

        server_process.stdin.write(json.dumps(execute_request) + "\n")
        server_process.stdin.flush()

        # Read response with timeout
        response_line = server_process.stdout.readline()
        elapsed_time = time.time() - start_time

        print(f"Response received in {elapsed_time:.2f} seconds")
        print(f"Execute response: {response_line.strip()}")

        # Test with longer timeout to see if it really times out at 30s
        print("\nTesting with longer sleep...")
        start_time = time.time()

        long_execute_request = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "py_execute",
                "arguments": {
                    "code": "import time; time.sleep(5); print('5 second sleep done')",
                    "timeout": 10
                }
            }
        }

        server_process.stdin.write(json.dumps(long_execute_request) + "\n")
        server_process.stdin.flush()

        # Wait for response
        response_line = server_process.stdout.readline()
        elapsed_time = time.time() - start_time

        print(f"Long response received in {elapsed_time:.2f} seconds")
        print(f"Long execute response: {response_line.strip()}")

    except Exception as e:
        print(f"Error during MCP communication: {e}")

    finally:
        # Clean up
        server_process.terminate()
        try:
            server_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_process.kill()

if __name__ == "__main__":
    test_mcp_protocol()