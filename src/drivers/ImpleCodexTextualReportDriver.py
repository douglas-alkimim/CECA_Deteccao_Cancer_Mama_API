"""Text-only Codex adapter, under the revised requester decision of 2026-10-29.

Codex 0.144.5 was exercised against a synthetic loopback provider in a disposable
container without external network or host project/auth mounts. That particular
request had tools=[] and low effort; this does NOT prove tools are universally
unavailable. Temporary cwd, prompt and read-only mode do not isolate host files.
Post-hoc event rejection cannot undo a tool execution. No real account/model
access was tested. Credentials must be injected or provisioned for the worker;
this adapter never discovers or copies personal authentication.

Official references:
https://developers.openai.com/codex/config-reference
https://developers.openai.com/codex/noninteractive
"""

import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

from src.config.PromptConfig import PromptConfig
from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportContentDriverDTO import TextualReportContentDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


class ImpleCodexTextualReportDriver(InterTextualReportDriver):
    MODEL = "gpt-5.6-luna"
    REASONING_EFFORT = "low"
    MAX_EVENT_BYTES = 256 * 1024
    MAX_STDERR_BYTES = 32 * 1024
    DISABLED_FEATURES = (
        "apps", "apps_mcp_path_override", "browser_use", "browser_use_external",
        "browser_use_full_cdp_access", "code_mode", "code_mode_host", "code_mode_only",
        "computer_use", "enable_mcp_apps", "hooks", "image_detail_original", "image_generation",
        "in_app_browser", "multi_agent", "multi_agent_mode", "multi_agent_v2",
        "non_prefixed_mcp_tool_names", "plugin_hooks", "plugin_sharing", "plugins", "remote_plugin",
        "resize_all_images", "search_tool", "shell_snapshot", "shell_tool", "shell_zsh_fork",
        "skill_env_var_dependency_prompt", "skill_mcp_dependency_install", "standalone_web_search",
        "tool_call_mcp_elicitation", "tool_search", "tool_search_always_defer_mcp_tools", "use_agent_identity",
    )

    def __init__(self, *, model: str = MODEL, reasoning_effort: str = REASONING_EFFORT,
                 timeout_seconds: float = 30, prompt_version: str = "v2",
                 api_key: str | None = None, auth_directory: str | Path | None = None) -> None:
        """Require injected invocation key OR an existing dedicated worker home.

        Missing/invalid auth configuration is a startup error. Neither secrets
        nor the dedicated home path belongs in report provenance or snapshots.
        CLI discovery uses PATH only to locate its executable, never to import
        the parent's credentials/configuration into the child environment.
        """
        if model != self.MODEL or reasoning_effort != self.REASONING_EFFORT:
            raise ValueError("codex_invalid_configuration")
        if (type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds)
                or timeout_seconds <= 0 or prompt_version != "v2"):
            raise ValueError("codex_invalid_configuration")
        if api_key is not None and (not isinstance(api_key, str) or not api_key.strip()
                                    or any(character.isspace() or ord(character) < 32 for character in api_key)):
            raise ValueError("codex_invalid_configuration")
        if api_key is not None and auth_directory is not None:
            raise ValueError("codex_invalid_configuration")
        if api_key is None and auth_directory is None:
            raise ValueError("codex_authentication_required")
        if auth_directory is not None:
            try:
                auth_path = Path(auth_directory)
                if (not auth_path.is_absolute() or not auth_path.is_dir()
                        or auth_path.resolve().is_relative_to(Path(__file__).resolve().parents[2])):
                    raise ValueError
            except (ValueError, TypeError, OSError):
                raise ValueError("codex_invalid_configuration") from None
            auth_directory = str(auth_path)
        self._timeout_seconds = float(timeout_seconds)
        self._prompt_version = prompt_version
        self._api_key = api_key
        self._auth_directory = auth_directory
        try:
            self._template = ImpleTemplateTextualReportDriver(prompt_version=prompt_version, timeout_seconds=timeout_seconds)
        except (OSError, ValueError):
            raise ValueError("codex_invalid_configuration") from None
        config = dict(prompt_version=prompt_version, prompt_hash=self._template.prompt_hash,
                      provider_requested="codex", timeout_seconds=self._timeout_seconds,
                      model_requested=self.MODEL, reasoning_effort=self.REASONING_EFFORT)
        self._snapshot = {**config, "llm_version": "v2", "config_hash": self._template.hashConfig(config)}

    def getTextualSnapshot(self) -> dict:
        try:
            if (self._prompt_version != self._snapshot["prompt_version"]
                    or self._timeout_seconds != self._snapshot["timeout_seconds"]
                    or self.MODEL != self._snapshot["model_requested"]
                    or self.REASONING_EFFORT != self._snapshot["reasoning_effort"]
                    or PromptConfig().getPromptHash(self._prompt_version) != self._snapshot["prompt_hash"]):
                raise ValueError
        except (OSError, ValueError):
            raise ValueError("textual_config_snapshot_mismatch") from None
        return dict(self._snapshot)

    def generateReport(self, dto: GenerateTextualReportDriverDTO) -> TextualReportDriverDTO:
        payload = self._serializeInput(dto)
        try:
            return self._runCodex(dto, payload)
        except RuntimeError as error:
            allowed = {"codex_timeout", "codex_unavailable", "codex_process_failed",
                       "codex_output_limit_exceeded", "codex_tools_observed",
                       "codex_invalid_response", "codex_output_policy_failed"}
            reason = str(error) if str(error) in allowed else "codex_process_failed"
            reason = {"codex_tools_observed": "codex_tool_event",
                      "codex_output_policy_failed": "unsafe_content",
                      "codex_output_limit_exceeded": "codex_invalid_response"}.get(reason, reason)
            return self._template.generateFallback(
                dto, provider_requested="codex", model_requested=self.MODEL,
                prompt_hash=self._snapshot["prompt_hash"], config_hash=self._snapshot["config_hash"], reason=reason)

    def _serializeInput(self, dto: GenerateTextualReportDriverDTO) -> str:
        try:
            if type(dto) is not GenerateTextualReportDriverDTO:
                raise ValueError
            if set(dto.__dict__) - set(GenerateTextualReportDriverDTO.model_fields) or dto.__pydantic_extra__:
                raise ValueError
            if dto.llm_version != "v2" or dto.prompt_version != self._prompt_version:
                raise ValueError
            # Pydantic's default serializer warning can reflect invalid nested
            # values. Fail silently instead, before the shared DTO export.
            dto.model_dump(mode="json", warnings="error")
            payload = json.dumps(ImpleTemplateTextualReportDriver.providerInput(dto, self._prompt_version),
                                 ensure_ascii=False, allow_nan=False,
                                 sort_keys=True, separators=(",", ":"))
            return payload
        except (ValueError, TypeError, AttributeError):
            raise ValueError("codex_invalid_input") from None

    def _runCodex(self, dto: GenerateTextualReportDriverDTO, payload: str) -> TextualReportDriverDTO:
        prompt = self._template.prompt
        try:
            executable = shutil.which("codex")
            if executable is None or Path(executable).resolve().is_relative_to(Path(__file__).resolve().parents[2]):
                raise RuntimeError("codex_unavailable")
            with tempfile.TemporaryDirectory(prefix="codex-textual-") as temp_name:
                root = Path(temp_name)
                if root.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
                    raise RuntimeError("codex_unavailable")
                environment = self._buildEnvironment(root)
                system_paths = ([str(Path(environment["SystemRoot"]) / "System32")]
                                if os.name == "nt" and "SystemRoot" in environment else ["/usr/bin", "/bin"])
                # Resolve the CLI with the parent's PATH, then give the child only
                # the binary's directory and standard system executables (Node
                # wrappers may need their sibling runtime). Never copy PATH.
                environment["PATH"] = os.pathsep.join([str(Path(executable).parent), *system_paths])
                instruction_path = root / "instructions.txt"
                instruction_path.write_text(prompt, encoding="utf-8")
                command = self._buildCommand(instruction_path)
                command[0] = executable
                stdout = self._runProcess(command, payload, root, environment)
                body = self._decodeEvents(stdout)
                content = self._parseContent(body, dto)
        except subprocess.TimeoutExpired:
            raise RuntimeError("codex_timeout") from None
        except (OSError, subprocess.SubprocessError, UnicodeError):
            raise RuntimeError("codex_process_failed") from None

        return TextualReportDriverDTO(content=content, report_generation=ReportGenerationDriverDTO(
            llm_version=dto.llm_version, prompt_version=self._prompt_version,
            prompt_hash=self._snapshot["prompt_hash"], config_hash=self._snapshot["config_hash"], provider_requested="codex",
            provider_effective="codex", model_requested=self.MODEL,
            # JSONL does not establish a remote model/snapshot version.
            model_effective=None, fallback=False,
        ))

    def _runProcess(self, command: list[str], payload: str, root: Path, environment: dict[str, str]) -> str:
        """Bound both pipes while reading; never spool raw output to a file.

        Independent pipe readers avoid stdout/stderr deadlocks on Windows too.
        Only stdout is retained (at most MAX_EVENT_BYTES); stderr is counted and
        discarded. The deadline includes writing stdin and draining both pipes.
        This manages the direct child, not an OS sandbox or descendant isolation.
        """
        deadline = time.monotonic() + self._timeout_seconds
        process = subprocess.Popen(command, cwd=str(root), env=environment, shell=False,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   close_fds=True, bufsize=0)
        stdout = bytearray()
        over_limit = threading.Event()
        io_failed = threading.Event()
        wake = threading.Event()

        def readPipe(pipe, limit, retain):
            count = 0
            try:
                while True:
                    chunk = pipe.read(min(4096, limit + 1 - count))
                    if not chunk:
                        break
                    count += len(chunk)
                    if count > limit:
                        over_limit.set()
                        wake.set()
                        break
                    if retain:
                        stdout.extend(chunk)
            except (OSError, ValueError):
                io_failed.set()
                wake.set()
            finally:
                try:
                    pipe.close()
                except (OSError, ValueError):
                    pass
                wake.set()

        def writeInput():
            try:
                data = payload.encode("utf-8")
                offset = 0
                while offset < len(data):
                    written = process.stdin.write(data[offset:offset + 4096])
                    if not written:
                        raise OSError
                    offset += written
            except (OSError, ValueError, UnicodeError):
                io_failed.set()
                wake.set()
            finally:
                try:
                    process.stdin.close()
                except (OSError, ValueError):
                    pass
                wake.set()

        threads = [threading.Thread(target=readPipe, args=(process.stdout, self.MAX_EVENT_BYTES, True),
                                    name="codex-textual-stdout", daemon=True),
                   threading.Thread(target=readPipe, args=(process.stderr, self.MAX_STDERR_BYTES, False),
                                    name="codex-textual-stderr", daemon=True),
                   threading.Thread(target=writeInput, name="codex-textual-stdin", daemon=True)]
        try:
            for thread in threads:
                thread.start()
            while True:
                if over_limit.is_set():
                    raise RuntimeError("codex_output_limit_exceeded")
                if io_failed.is_set():
                    raise RuntimeError("codex_process_failed")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("codex_timeout")
                if process.poll() is not None and not any(thread.is_alive() for thread in threads):
                    if process.returncode != 0:
                        raise RuntimeError("codex_process_failed")
                    try:
                        return stdout.decode("utf-8", errors="strict")
                    except UnicodeError:
                        raise RuntimeError("codex_invalid_response") from None
                wake.wait(min(remaining, 0.02))
                wake.clear()
        finally:
            if process.poll() is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            # Kill/reap the direct child before joining readers, so its pipes
            # reach EOF. A descendant retaining inherited handles is outside
            # this adapter's process-isolation guarantees; daemon readers own
            # those handles and retain no data beyond the limits above.
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
            join_deadline = time.monotonic() + 1
            for thread in threads:
                thread.join(timeout=max(0, join_deadline - time.monotonic()))

    def _parseContent(self, body: str, dto: GenerateTextualReportDriverDTO) -> TextualReportContentDriverDTO:
        try:
            # Use the original JSON, before DTO whitespace normalization.
            return ImpleTemplateTextualReportDriver.parseContent(body, dto)
        except (ValueError, TypeError, AttributeError, RecursionError) as error:
            code = "codex_output_policy_failed" if str(error) == "unsafe_content" else "codex_invalid_response"
            raise RuntimeError(code) from None

    def _buildCommand(self, instruction_path: Path) -> list[str]:
        # This documented option replaces built-in model instructions. 0.144.5
        # was observed sending the exact file text as a developer message before
        # user messages, rather than as a literal system role. Only the static
        # versioned prompt is on disk; the permitted data uses stdin.
        overrides = {
            "model_instructions_file": str(instruction_path),
            "model_reasoning_effort": self.REASONING_EFFORT,
            "approval_policy": "never",
            "web_search": "disabled",
            "project_doc_max_bytes": 0,
            "apps._default.enabled": False,
            "log_dir": str(instruction_path.parent / "logs"),
            "history.persistence": "none",
        }
        overrides.update({f"features.{name}": False for name in self.DISABLED_FEATURES})
        command = ["codex", "exec", "--model", self.MODEL, "--sandbox", "read-only",
                   "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                   "--ignore-rules", "--strict-config", "--json", "--color", "never"]
        for key, value in overrides.items():
            command.extend(["-c", f"{key}={json.dumps(value, ensure_ascii=False)}"])
        # Empty tables are defense in depth, not a guarantee against managed layers.
        for key in ("mcp_servers", "plugins", "hooks"):
            command.extend(["-c", f"{key}={{}}"])
        return [*command, "-"]

    def _buildEnvironment(self, root: Path) -> dict[str, str]:
        # Never inherit user config, keys, proxies, auth or app settings.
        environment = {}
        if os.name == "nt" and os.environ.get("SystemRoot"):
            environment["SystemRoot"] = os.environ["SystemRoot"]
        for names, directory in (
            (("CODEX_HOME",), "codex-home"), (("HOME", "USERPROFILE"), "home"),
            (("APPDATA", "XDG_CONFIG_HOME"), "config"),
            (("LOCALAPPDATA", "XDG_DATA_HOME"), "data"),
            (("XDG_CACHE_HOME",), "cache"), (("TEMP", "TMP", "TMPDIR"), "tmp"),
        ):
            path = root / directory
            path.mkdir()
            environment.update({name: str(path) for name in names})
        if self._api_key is not None:
            environment["CODEX_API_KEY"] = self._api_key
        if self._auth_directory is not None:
            # Explicit dedicated worker home only. --ignore-user-config still
            # suppresses its config; authentication remains owned by the CLI.
            environment["CODEX_HOME"] = self._auth_directory
        return environment

    def _decodeEvents(self, stdout: str) -> str:
        """Reject tools/unknown events; this audit check cannot prevent execution."""
        try:
            if not isinstance(stdout, str) or len(stdout.encode("utf-8")) > self.MAX_EVENT_BYTES:
                raise ValueError
            events = [json.loads(line, object_pairs_hook=self._uniqueObject) for line in stdout.splitlines()]
            if any(not isinstance(event, dict) for event in events):
                raise ValueError
            for event in events:
                item = event.get("item")
                if isinstance(item, dict) and item.get("type") in {
                    "command_execution", "file_change", "mcp_tool_call", "web_search", "function_call",
                    "tool_call", "image", "computer", "collab_tool_call",
                }:
                    raise RuntimeError("codex_tools_observed")
            filtered_events = []
            for index, event in enumerate(events):
                item = event.get("item")
                if isinstance(item, dict) and item.get("type") == "reasoning":
                    # Reasoning is non-executable text. Never return or log it;
                    # only known text-only item shapes may be skipped.
                    if (index <= 1 or index >= len(events) - 1 or set(event) != {"type", "item"}
                            or event["type"] not in {"item.started", "item.updated", "item.completed"}
                            or not {"id", "type"} <= set(item) or set(item) - {"id", "type", "text"}
                            or not isinstance(item["id"], str)
                            or ("text" in item and not isinstance(item["text"], str))):
                        raise ValueError
                    continue
                filtered_events.append(event)
            events = filtered_events
            if len(events) != 4:
                raise ValueError
            first, second, message, completed = events
            if (set(first) != {"type", "thread_id"} or first["type"] != "thread.started"
                    or not isinstance(first["thread_id"], str)
                    or second != {"type": "turn.started"}
                    or set(message) != {"type", "item"} or message["type"] != "item.completed"
                    or set(completed) != {"type", "usage"} or completed["type"] != "turn.completed"):
                raise ValueError
            item = message["item"]
            if (not isinstance(item, dict) or set(item) != {"id", "type", "text"}
                    or item["type"] != "agent_message" or not isinstance(item["id"], str)):
                raise ValueError
            usage = completed["usage"]
            required_usage = {"input_tokens", "cached_input_tokens", "output_tokens"}
            if (not isinstance(usage, dict) or not required_usage <= set(usage)
                    or set(usage) - required_usage - {"reasoning_output_tokens"}
                    or any(type(value) is not int or value < 0 for value in usage.values())):
                raise ValueError
            if not isinstance(item["text"], str):
                raise ValueError
            return item["text"]
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
            raise RuntimeError("codex_invalid_response") from None

    @staticmethod
    def _uniqueObject(pairs: list[tuple]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError
            result[key] = value
        return result
