"""
Python execution module for PyScriptor MCP server using Jupyter kernels.
Provides functionality for executing Python code and managing REPL sessions.
"""

import subprocess
import time
import uuid
import json
import asyncio
import threading
from typing import Dict, List, Optional, Any
import sys
import os
from pathlib import Path

# Jupyter imports
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
import queue


class ExecutionResult:
    """Result of a Python code execution."""

    def __init__(self, stdout: str, stderr: str, return_code: int, execution_time: float):
        self.stdout = stdout
        self.stderr = stderr
        self.return_code = return_code
        self.execution_time = execution_time

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stdout": self.stdout,
            "stderr": self.stderr,
            "return_code": self.return_code,
            "execution_time": self.execution_time,
            "success": self.return_code == 0
        }


class PythonExecutor:
    """Handles one-time Python code execution in subprocess."""

    # Class-level cached REPL session
    _cached_repl = None
    _cached_repl_last_used = 0
    _cached_repl_timeout = 300  # 5 minutes cache timeout

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.python_path = self._find_python_path()
        # Pre-verify Python path to avoid repeated checks
        if not os.path.exists(self.python_path):
            raise RuntimeError(f"Python executable not found at: {self.python_path}")

    def _find_python_path(self) -> str:
        """Find the appropriate Python executable path."""
        # First priority: current Python executable (works with virtual environments)
        current_python = sys.executable
        if current_python and os.path.exists(current_python):
            return current_python

        # Second priority: Windows native Python path
        windows_python_paths = [
            "C:\\Python\\Python313\\python.exe",
            "C:\\Python313\\python.exe",
            "C:\\Program Files\\Python313\\python.exe",
            "C:\\Program Files (x86)\\Python313\\python.exe"
        ]

        for path in windows_python_paths:
            if os.path.exists(path):
                return path

        # Third priority: Search in PATH
        import shutil
        python_in_path = shutil.which("python")
        if python_in_path:
            return python_in_path

        python3_in_path = shutil.which("python3")
        if python3_in_path:
            return python3_in_path

        # Fallback to system Python
        return sys.executable

    def _analyze_code_complexity(self, code: str) -> str:
        """Analyze code complexity to determine best execution method."""
        code_lower = code.lower().strip()
        lines = code.split('\n')

        # Check for complex patterns
        complex_patterns = [
            'import ', 'from ', '__import__',  # Module imports
            'subprocess', 'os.system', 'exec(',  # System calls
            'multiprocessing', 'threading',  # Concurrency
            'input(', 'raw_input(',  # User input
            'time.sleep',  # Long running
            'while ', 'for ' if len(lines) > 3 else '',  # Loops (if multi-line)
        ]

        # Check for potentially unsafe patterns
        unsafe_patterns = [
            'eval(', 'exec(', '__import__',
            'globals()', 'locals()', 'vars(',
            'getattr', 'setattr', 'delattr',
            'open(', 'file(',  # File operations
        ]

        # Simple calculation patterns (safe for in-process)
        simple_patterns = [
            # Only basic arithmetic and print
            code_lower.count('print(') <= 2 and
            len(lines) <= 3 and
            all(any(op in line for op in ['+', '-', '*', '/', '=', 'print']) or line.strip() == ''
                for line in lines) and
            not any(pattern in code_lower for pattern in complex_patterns)
        ]

        if any(pattern in code_lower for pattern in unsafe_patterns):
            return "unsafe"
        elif any(pattern in code_lower for pattern in complex_patterns):
            return "complex"
        elif any(simple_patterns):
            return "simple"
        else:
            return "medium"

    def _select_execution_methods(self, code: str):
        """Select execution methods based on code complexity."""
        complexity = self._analyze_code_complexity(code)

        if complexity == "simple":
            # For simple code, prioritize fastest methods
            return [
                ("inprocess", self._execute_in_process),
                ("tempfile", self._execute_with_shell),
                ("repl", self._execute_with_repl),
                ("subprocess", self._execute_with_process),
                ("threading", self._execute_with_tempfile),
            ]
        elif complexity == "unsafe":
            # For potentially unsafe code, use isolated methods only
            return [
                ("tempfile", self._execute_with_shell),
                ("subprocess", self._execute_with_process),
                ("threading", self._execute_with_tempfile),
                ("repl", self._execute_with_repl),
            ]
        else:  # medium or complex
            # For complex code, prioritize reliability
            return [
                ("repl", self._execute_with_repl),
                ("tempfile", self._execute_with_shell),
                ("subprocess", self._execute_with_process),
                ("threading", self._execute_with_tempfile),
                ("inprocess", self._execute_in_process),
            ]

    def execute(self, code: str, timeout: Optional[int] = None) -> ExecutionResult:
        """
        Execute Python code in a new subprocess.

        Uses multiple fallback methods to handle different environments:
        1. Temporary file + subprocess.run (most reliable)
        2. subprocess.Popen with -c flag (original method)
        3. Threading-based execution (timeout handling)

        Args:
            code: Python code to execute
            timeout: Maximum execution time in seconds

        Returns:
            ExecutionResult with stdout, stderr, return_code, and execution_time
        """
        if timeout is None:
            timeout = self.timeout

        start_time = time.time()

        # Smart method selection based on code complexity
        methods = self._select_execution_methods(code)

        last_error = None
        for method_name, method in methods:
            try:
                return method(code, timeout, start_time)
            except Exception as e:
                last_error = f"{method_name}: {str(e)}"
                continue

        # If all methods fail, return error
        execution_time = time.time() - start_time
        return ExecutionResult(
            stdout="",
            stderr=f"All execution methods failed. Last error: {str(last_error)}",
            return_code=-1,
            execution_time=execution_time
        )

    def _execute_with_process(self, code: str, timeout: int, start_time: float) -> ExecutionResult:
        """Execute using subprocess.Popen (original method) with detailed logging."""
        import logging
        import sys

        # Create a logger for debugging
        logger = logging.getLogger(__name__)
        logger.setLevel(logging.DEBUG)
        if not logger.handlers:
            handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(logging.Formatter('%(asctime)s [PY_EXECUTE] %(message)s'))
            logger.addHandler(handler)

        logger.debug("Starting subprocess execution")
        logger.debug(f"Python path: {self.python_path}")
        logger.debug(f"Code length: {len(code)} chars")
        logger.debug(f"Timeout: {timeout}s")

        env = os.environ.copy()
        env.update({
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8"
        })

        logger.debug("Creating subprocess...")

        try:
            process = subprocess.Popen(
                [self.python_path, "-u", "-c", code],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )

            logger.debug(f"Subprocess created with PID: {process.pid}")
            logger.debug("Calling process.communicate()...")

            # Try communicate with shorter timeout for debugging
            stdout, stderr = process.communicate(timeout=timeout)

            logger.debug("process.communicate() returned successfully")
            logger.debug(f"stdout length: {len(stdout)}")
            logger.debug(f"stderr length: {len(stderr)}")

        except subprocess.TimeoutExpired as e:
            logger.debug(f"TimeoutExpired after {timeout}s")
            try:
                process.kill()
                stdout, stderr = process.communicate(timeout=1)
                logger.debug("Process killed successfully")
            except:
                logger.debug("Failed to kill process")
                stdout, stderr = "", f"Process kill failed after timeout"

        execution_time = time.time() - start_time
        logger.debug(f"Total execution time: {execution_time:.3f}s")

        return ExecutionResult(
            stdout=stdout,
            stderr=stderr,
            return_code=process.returncode if process.returncode is not None else -1,
            execution_time=execution_time
        )

    def _execute_with_shell(self, code: str, timeout: int, start_time: float) -> ExecutionResult:
        """Execute using subprocess.run with shell=True."""
        import tempfile
        import os

        # Create a temporary script file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            f.write(code)
            temp_script = f.name

        try:
            result = subprocess.run(
                [self.python_path, temp_script],
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,  # Don't use shell on Windows for security
                env={**os.environ, "PYTHONUNBUFFERED": "1"}
            )

            execution_time = time.time() - start_time

            return ExecutionResult(
                stdout=result.stdout,
                stderr=result.stderr,
                return_code=result.returncode,
                execution_time=execution_time
            )
        finally:
            # Clean up temp file
            try:
                os.unlink(temp_script)
            except:
                pass

    def _execute_with_tempfile(self, code: str, timeout: int, start_time: float) -> ExecutionResult:
        """Execute using a temporary file and direct process creation."""
        import tempfile
        import threading
        import queue

        # Create temp script
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            f.write(code)
            temp_script = f.name

        result_queue = queue.Queue()
        error_queue = queue.Queue()

        def run_process():
            try:
                process = subprocess.Popen(
                    [self.python_path, temp_script],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
                )
                stdout, stderr = process.communicate()
                result_queue.put((stdout, stderr, process.returncode))
            except Exception as e:
                error_queue.put(e)

        thread = threading.Thread(target=run_process)
        thread.daemon = True
        thread.start()
        thread.join(timeout)

        execution_time = time.time() - start_time

        try:
            os.unlink(temp_script)
        except:
            pass

        if thread.is_alive():
            # Timeout occurred
            return ExecutionResult(
                stdout="",
                stderr=f"Execution timed out after {timeout} seconds",
                return_code=-1,
                execution_time=execution_time
            )

        if not result_queue.empty():
            stdout, stderr, return_code = result_queue.get()
            return ExecutionResult(
                stdout=stdout,
                stderr=stderr,
                return_code=return_code,
                execution_time=execution_time
            )

        if not error_queue.empty():
            error = error_queue.get()
            raise error

        raise RuntimeError("Process execution failed unexpectedly")

    def _get_cached_repl(self):
        """Get or create a cached REPL session."""
        import uuid
        current_time = time.time()

        # Check if cached REPL exists and is still valid
        if (self._cached_repl and
            self._cached_repl.is_alive() and
            (current_time - self._cached_repl_last_used) < self._cached_repl_timeout):
            return self._cached_repl

        # Create new cached REPL session
        try:
            if self._cached_repl:
                self._cached_repl.kill()
        except:
            pass

        session_id = f"cached_{uuid.uuid4()}"
        self._cached_repl = JupyterReplSession(session_id, self.timeout)
        self._cached_repl_last_used = current_time
        return self._cached_repl

    def _execute_with_repl(self, code: str, timeout: int, start_time: float) -> ExecutionResult:
        """Execute using a cached REPL session (much faster)."""
        try:
            # Get cached REPL session
            repl_session = self._get_cached_repl()
            self._cached_repl_last_used = time.time()

            # Execute code in cached REPL
            result = repl_session.execute(code)
            execution_time = time.time() - start_time

            # Convert REPL result to ExecutionResult format
            if result['success']:
                return ExecutionResult(
                    stdout=result['output'],
                    stderr=result['error'],
                    return_code=0,
                    execution_time=execution_time
                )
            else:
                return ExecutionResult(
                    stdout=result['output'],
                    stderr=result['error'],
                    return_code=1,
                    execution_time=execution_time
                )

        except Exception as e:
            execution_time = time.time() - start_time
            return ExecutionResult(
                stdout="",
                stderr=f"Cached REPL execution failed: {str(e)}",
                return_code=-1,
                execution_time=execution_time
            )

    def _execute_in_process(self, code: str, timeout: int, start_time: float) -> ExecutionResult:
        """Execute Python code in the same process with namespace isolation."""
        import io
        import sys
        import contextlib
        import signal
        import threading

        def timeout_handler():
            raise TimeoutError(f"In-process execution timed out after {timeout} seconds")

        try:
            # Create isolated namespace
            namespace = {
                '__name__': '__main__',
                '__builtins__': __builtins__.copy() if isinstance(__builtins__, dict) else vars(__builtins__).copy()
            }

            # Redirect stdout and stderr
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            stdout_capture = io.StringIO()
            stderr_capture = io.StringIO()

            # Set up timeout
            timer = None
            if timeout > 0:
                timer = threading.Timer(timeout, timeout_handler)
                timer.start()

            try:
                sys.stdout = stdout_capture
                sys.stderr = stderr_capture

                # Execute the code
                exec(code, namespace)

                execution_time = time.time() - start_time

                return ExecutionResult(
                    stdout=stdout_capture.getvalue(),
                    stderr=stderr_capture.getvalue(),
                    return_code=0,
                    execution_time=execution_time
                )

            except TimeoutError as e:
                execution_time = time.time() - start_time
                return ExecutionResult(
                    stdout=stdout_capture.getvalue(),
                    stderr=str(e),
                    return_code=-1,
                    execution_time=execution_time
                )

            except Exception as e:
                execution_time = time.time() - start_time
                return ExecutionResult(
                    stdout=stdout_capture.getvalue(),
                    stderr=f"Error: {str(e)}\n{stderr_capture.getvalue()}",
                    return_code=1,
                    execution_time=execution_time
                )

            finally:
                # Always restore stdout/stderr
                sys.stdout = old_stdout
                sys.stderr = old_stderr

                # Cancel timeout timer
                if timer:
                    timer.cancel()

        except Exception as e:
            execution_time = time.time() - start_time
            return ExecutionResult(
                stdout="",
                stderr=f"In-process execution setup failed: {str(e)}",
                return_code=-1,
                execution_time=execution_time
            )


class JupyterReplSession:
    """Manages a single Jupyter kernel session for REPL interaction."""

    def __init__(self, session_id: str, timeout: int = 30):
        self.session_id = session_id
        self.timeout = timeout
        self.created_at = time.time()
        self.last_used = time.time()

        # Jupyter kernel components
        self.kernel_manager: Optional[KernelManager] = None
        self.kernel_client = None
        self._execution_count = 0

        # Threading for async operations
        self._loop = None
        self._thread = None
        self._message_queue = queue.Queue()

        self._start_kernel()

    def _start_kernel(self):
        """Start a new Jupyter kernel."""
        try:
            # Create kernel manager
            self.kernel_manager = KernelManager()
            self.kernel_manager.start_kernel()

            # Get kernel client
            self.kernel_client = self.kernel_manager.client()
            self.kernel_client.start_channels()

            # Wait for kernel to be ready
            self.kernel_client.wait_for_ready(timeout=self.timeout)

        except Exception as e:
            raise RuntimeError(f"Failed to start Jupyter kernel: {str(e)}")

    def execute(self, code: str) -> Dict[str, Any]:
        """Execute code in the Jupyter kernel."""
        if not self.is_alive():
            raise RuntimeError("Kernel session is not alive")

        self.last_used = time.time()
        self._execution_count += 1

        try:
            # Execute code and get message ID
            msg_id = self.kernel_client.execute(code, store_history=True)

            # Collect output
            output_parts = []
            error_parts = []
            execution_state = 'busy'

            # Wait for all messages
            timeout_time = time.time() + self.timeout

            while time.time() < timeout_time and execution_state != 'idle':
                try:
                    msg = self.kernel_client.get_iopub_msg(timeout=1.0)

                    # Check if this message is related to our execution
                    if msg.get('parent_header', {}).get('msg_id') == msg_id:
                        msg_type = msg.get('msg_type')
                        content = msg.get('content', {})

                        if msg_type == 'stream':
                            text = content.get('text', '')
                            if content.get('name') == 'stdout':
                                output_parts.append(text)
                            elif content.get('name') == 'stderr':
                                error_parts.append(text)

                        elif msg_type == 'execute_result':
                            data = content.get('data', {})
                            if 'text/plain' in data:
                                result_text = data['text/plain']
                                # Add execution count indicator for result
                                output_parts.append(f"Out[{content.get('execution_count', '?')}]: {result_text}")

                        elif msg_type == 'display_data':
                            data = content.get('data', {})
                            if 'text/plain' in data:
                                output_parts.append(data['text/plain'])

                        elif msg_type == 'error':
                            traceback = content.get('traceback', [])
                            # Clean ANSI codes from traceback
                            clean_traceback = []
                            for line in traceback:
                                # Simple ANSI code removal
                                import re
                                clean_line = re.sub(r'\\x1b\\[[0-9;]*[mK]', '', line)
                                clean_traceback.append(clean_line)
                            error_parts.append('\\n'.join(clean_traceback))

                        elif msg_type == 'status':
                            execution_state = content.get('execution_state', 'busy')

                except Exception:
                    # Timeout or other error, continue
                    break

            # Combine outputs and clean ANSI codes
            stdout = self._clean_ansi_codes(''.join(output_parts))
            stderr = self._clean_ansi_codes(''.join(error_parts))

            return {
                "session_id": self.session_id,
                "output": stdout,
                "error": stderr,
                "success": len(error_parts) == 0,
                "timestamp": time.time(),
                "execution_count": self._execution_count
            }

        except Exception as e:
            return {
                "session_id": self.session_id,
                "output": "",
                "error": f"Error executing code: {str(e)}",
                "success": False,
                "timestamp": time.time(),
                "execution_count": self._execution_count
            }

    def is_alive(self) -> bool:
        """Check if the kernel is still alive."""
        if self.kernel_manager is None:
            return False
        return self.kernel_manager.is_alive()

    def _clean_ansi_codes(self, text: str) -> str:
        """Remove ANSI escape codes from text."""
        import re
        # Match escape sequences - using proper escaping
        ansi_escape = re.compile(r'\033\[[0-9;]*[mK]|\x1b\[[0-9;]*[mK]')
        # Also handle other ANSI sequences
        text = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', text)
        return ansi_escape.sub('', text)

    def kill(self):
        """Kill the kernel."""
        try:
            if self.kernel_client:
                self.kernel_client.stop_channels()
                self.kernel_client = None

            if self.kernel_manager:
                self.kernel_manager.shutdown_kernel(now=True)
                self.kernel_manager = None

        except Exception:
            pass  # Ignore errors during cleanup

    def get_info(self) -> Dict[str, Any]:
        """Get information about the kernel session."""
        return {
            "session_id": self.session_id,
            "created_at": self.created_at,
            "last_used": self.last_used,
            "is_alive": self.is_alive(),
            "uptime": time.time() - self.created_at,
            "execution_count": self._execution_count
        }


class JupyterReplManager:
    """Manages multiple Jupyter kernel sessions."""

    def __init__(self):
        self.sessions: Dict[str, JupyterReplSession] = {}
        self._lock = threading.Lock()

    def create_session(self, timeout: int = 30) -> str:
        """Create a new Jupyter kernel session and return its ID."""
        session_id = str(uuid.uuid4())

        with self._lock:
            try:
                session = JupyterReplSession(session_id, timeout)
                self.sessions[session_id] = session
                return session_id
            except Exception as e:
                raise RuntimeError(f"Failed to create Jupyter kernel session: {str(e)}")

    def execute_in_session(self, session_id: str, code: str) -> Dict[str, Any]:
        """Execute code in a specific kernel session."""
        with self._lock:
            if session_id not in self.sessions:
                raise ValueError(f"Kernel session {session_id} not found")

            session = self.sessions[session_id]
            if not session.is_alive():
                # Clean up dead session
                del self.sessions[session_id]
                raise RuntimeError(f"Kernel session {session_id} is no longer alive")

            return session.execute(code)

    def list_sessions(self) -> List[Dict[str, Any]]:
        """Get information about all active kernel sessions."""
        with self._lock:
            # Clean up dead sessions first
            dead_sessions = [sid for sid, session in self.sessions.items() if not session.is_alive()]
            for sid in dead_sessions:
                self.sessions[sid].kill()
                del self.sessions[sid]

            return [session.get_info() for session in self.sessions.values()]

    def kill_session(self, session_id: str) -> bool:
        """Kill a specific kernel session."""
        with self._lock:
            if session_id not in self.sessions:
                return False

            session = self.sessions[session_id]
            session.kill()
            del self.sessions[session_id]
            return True

    def kill_all_sessions(self) -> int:
        """Kill all kernel sessions and return the count of killed sessions."""
        with self._lock:
            count = len(self.sessions)
            for session in self.sessions.values():
                session.kill()
            self.sessions.clear()
            return count