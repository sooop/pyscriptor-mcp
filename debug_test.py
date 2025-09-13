"""
Debug test for Jupyter kernel functionality
"""

from python_executor import JupyterReplSession
import time

def test_basic_kernel():
    print("Starting basic kernel test...")

    try:
        # Create session
        session = JupyterReplSession("test-session", 30)
        print(f"Session created: {session.session_id}")
        print(f"Kernel alive: {session.is_alive()}")

        # Test simple print
        print("\\nTesting simple print...")
        result1 = session.execute("print('Hello World!')")
        print("Result 1:", result1)

        # Test variable assignment
        print("\\nTesting variable assignment...")
        result2 = session.execute("x = 42")
        print("Result 2:", result2)

        # Test variable retrieval
        print("\\nTesting variable retrieval...")
        result3 = session.execute("x")
        print("Result 3:", result3)

        # Test expression
        print("\\nTesting expression...")
        result4 = session.execute("2 + 3")
        print("Result 4:", result4)

        # Test with print
        print("\\nTesting print with variable...")
        result5 = session.execute("print(f'x = {x}')")
        print("Result 5:", result5)

        # Clean up
        session.kill()
        print("\\nSession killed successfully")

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_basic_kernel()