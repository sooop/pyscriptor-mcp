"""
Debug test specifically for py-execute functionality
"""

from python_executor import PythonExecutor
import time

def test_py_execute():
    print("=== PY-EXECUTE DEBUG TEST ===")

    # Create executor
    executor = PythonExecutor(timeout=10)  # Shorter timeout for testing

    print(f"Python path detected: {executor.python_path}")
    print()

    # Test 1: Simple print
    print("Test 1: Simple print statement")
    result1 = executor.execute("print('Hello World!')")
    print(f"Result: {result1.to_dict()}")
    print()

    # Test 2: Simple calculation
    print("Test 2: Simple calculation")
    result2 = executor.execute("print(2 + 2)")
    print(f"Result: {result2.to_dict()}")
    print()

    # Test 3: Very quick execution
    print("Test 3: Very quick execution")
    result3 = executor.execute("x = 1")
    print(f"Result: {result3.to_dict()}")
    print()

    # Test 4: With timeout=5
    print("Test 4: With short timeout (5 seconds)")
    result4 = executor.execute("import time; time.sleep(1); print('Done!')", timeout=5)
    print(f"Result: {result4.to_dict()}")
    print()

    # Test 5: Error case
    print("Test 5: Error case")
    result5 = executor.execute("print(undefined_variable)")
    print(f"Result: {result5.to_dict()}")
    print()

    # Test 6: Multi-line code
    print("Test 6: Multi-line code")
    multiline_code = """
for i in range(3):
    print(f"Count: {i}")
"""
    result6 = executor.execute(multiline_code)
    print(f"Result: {result6.to_dict()}")
    print()

if __name__ == "__main__":
    test_py_execute()