"""
Simplified Python execution module for PyScriptor MCP server.
Provides fallback functionality for executing Python code when pre-warmed kernel is not available.
"""

import subprocess
import time
import uuid
import json
import threading
from typing import Dict, List, Optional, Any
import sys
import os

# Jupyter imports
from jupyter_client import KernelManager
import queue


class ExecutionResult:
    """Result of a Python code execution."""

    def __init__(self, stdout: str, stderr: str, return_code: int, execution_time: float, debug_info: Optional[Dict[str, Any]] = None):
        self.stdout = stdout
        self.stderr = stderr
        self.return_code = return_code
        self.execution_time = execution_time
        self.debug_info = debug_info or {}

    def to_dict(self, include_debug: bool = False) -> Dict[str, Any]:
        result = {
            "stdout": self.stdout,
            "stderr": self.stderr,
            "return_code": self.return_code,
            "execution_time": self.execution_time,
            "success": self.return_code == 0
        }
        if include_debug and self.debug_info:
            result["debug"] = self.debug_info
        return result


class PythonExecutor:
    """Simplified Python executor with basic subprocess fallback."""

    def __init__(self, timeout: int = 3, debug: bool = False):
        self.timeout = timeout
        self.debug = debug
        self.python_path = sys.executable

    def execute(self, code: str, timeout: Optional[int] = None) -> ExecutionResult:
        """
        Execute Python code using subprocess as fallback method.
        
        Args:
            code: Python code to execute
            timeout: Maximum execution time in seconds
            
        Returns:
            ExecutionResult with stdout, stderr, return_code, execution_time
        """
        if timeout is None:
            timeout = self.timeout

        start_time = time.time()
        debug_info = {
            "python_path": self.python_path,
            "timeout": timeout,
            "code_length": len(code),
            "method": "subprocess_fallback"
        } if self.debug else {}

        try:
            # Simple subprocess execution
            result = subprocess.run(
                [self.python_path, "-u", "-c", code],
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )

            execution_time = time.time() - start_time

            if self.debug:
                debug_info.update({
                    "completed_normally": True,
                    "return_code": result.returncode,
                    "execution_time": execution_time,
                    "stdout_length": len(result.stdout),
                    "stderr_length": len(result.stderr)
                })

            return ExecutionResult(
                stdout=result.stdout,
                stderr=result.stderr,
                return_code=result.returncode,
                execution_time=execution_time,
                debug_info=debug_info if self.debug else None
            )

        except subprocess.TimeoutExpired as e:
            execution_time = time.time() - start_time
            
            if self.debug:
                debug_info.update({
                    "timeout_occurred": True,
                    "timeout_duration": timeout,
                    "actual_duration": execution_time
                })

            return ExecutionResult(
                stdout=getattr(e, 'stdout', '') or '',
                stderr=(getattr(e, 'stderr', '') or '') + f"\nSubprocess execution timed out after {timeout} seconds",
                return_code=-1,
                execution_time=execution_time,
                debug_info=debug_info if self.debug else None
            )

        except Exception as e:
            execution_time = time.time() - start_time
            
            if self.debug:
                debug_info.update({
                    "exception": str(e),
                    "exception_type": type(e).__name__
                })

            return ExecutionResult(
                stdout="",
                stderr=f"Subprocess execution failed: {str(e)}",
                return_code=-1,
                execution_time=execution_time,
                debug_info=debug_info if self.debug else None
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
        # Match escape sequences
        ansi_escape = re.compile(r'\033\[[0-9;]*[mK]|\x1b\[[0-9;]*[mK]')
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
