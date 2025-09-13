"""
Simplified MCP test
"""
import json
import subprocess
import sys
import time
import threading

def read_responses(process):
    """Read responses from server in separate thread"""
    try:
        while True:
            line = process.stdout.readline()
            if not line:
                break
            print(f"SERVER: {line.strip()}")
    except Exception as e:
        print(f"Reader error: {e}")

def test_simple():
    """Simple test"""
    print("Starting simple MCP test...")

    # Start server
    server_process = subprocess.Popen(
        [sys.executable, "main.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )

    # Start reader thread
    reader_thread = threading.Thread(target=read_responses, args=(server_process,))
    reader_thread.daemon = True
    reader_thread.start()

    time.sleep(1)

    try:
        # Very simple execute test
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "py_execute",
                "arguments": {
                    "code": "print(123)",
                    "timeout": 5
                }
            }
        }

        print("Sending request...")
        print(json.dumps(request))
        server_process.stdin.write(json.dumps(request) + "\n")
        server_process.stdin.flush()

        # Wait a bit
        time.sleep(10)

    except Exception as e:
        print(f"Error: {e}")
    finally:
        server_process.terminate()

if __name__ == "__main__":
    test_simple()