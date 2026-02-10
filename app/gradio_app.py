from __future__ import annotations

import json
import os
import traceback
from datetime import datetime
from typing import List, Tuple

import gradio as gr

from app.coordinator import DroneOpsCoordinator

coordinator: DroneOpsCoordinator | None = None


def _short_traceback(exc: BaseException) -> str:
    lines = traceback.format_exception(type(exc), exc, exc.__traceback__)
    text = "".join(lines).strip()
    return "\n".join(text.splitlines()[-6:])


def _banner(message: str, kind: str) -> str:
    return f"<div class='banner {kind}'>{message}</div>"


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _validate_google_env() -> str:
    use_sheets = os.getenv("USE_GOOGLE_SHEETS", "").lower() == "true"
    if not use_sheets:
        return _banner("CSV mode active (USE_GOOGLE_SHEETS is false).", "neutral")

    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not raw:
        os.environ["USE_GOOGLE_SHEETS"] = "false"
        return _banner(
            "USE_GOOGLE_SHEETS=true but GOOGLE_SERVICE_ACCOUNT_JSON is missing. Falling back to CSV.",
            "warn",
        )

    try:
        json.loads(raw)
    except json.JSONDecodeError:
        os.environ["USE_GOOGLE_SHEETS"] = "false"
        return _banner(
            "GOOGLE_SERVICE_ACCOUNT_JSON is invalid JSON. Falling back to CSV.",
            "warn",
        )

    try:
        import gspread  # noqa: F401
    except Exception:
        os.environ["USE_GOOGLE_SHEETS"] = "false"
        return _banner(
            "Google Sheets mode requested but gspread is not installed. Falling back to CSV.",
            "warn",
        )

    return _banner("Google Sheets mode enabled.", "success")


def _ensure_coordinator() -> None:
    global coordinator
    if coordinator is not None:
        return
    try:
        coordinator = DroneOpsCoordinator()
    except Exception:
        os.environ["USE_GOOGLE_SHEETS"] = "false"
        coordinator = DroneOpsCoordinator()


def _refresh_or_error() -> str | None:
    try:
        _ensure_coordinator()
        coordinator.refresh()
        return None
    except Exception as exc:
        return _short_traceback(exc)


def _append_log(log_text: str, label: str, body: str) -> str:
    entry = f"[{_timestamp()}] {label}\n{body}".strip()
    return f"{log_text}\n\n{entry}".strip()


def _format_lines(lines: List[str]) -> str:
    return "\n".join(lines) if lines else "No results."


def _format_pilots(pilots) -> str:
    return _format_lines(
        [
            f"{p.pilot_id}: {p.name} | {p.status} | {p.current_location} | {p.skill_level}"
            for p in pilots
        ]
    )


def _format_drones(drones) -> str:
    return _format_lines(
        [f"{d.drone_id}: {d.model} | {d.status} | {d.location}" for d in drones]
    )


def _format_conflicts(conflicts: List[str]) -> str:
    if not conflicts:
        return "No conflicts."
    return "\n".join(f"- {c}" for c in conflicts)


def _skill_choices() -> List[str]:
    try:
        _ensure_coordinator()
        coordinator.refresh()
        skills = set()
        for pilot in coordinator.pilots:
            for token in pilot.skill_level.replace("|", ",").split(","):
                token = token.strip()
                if token:
                    skills.add(token)
        return ["Any"] + sorted(skills)
    except Exception:
        return ["Any"]


def _location_choices() -> List[str]:
    try:
        _ensure_coordinator()
        coordinator.refresh()
        locations = {p.current_location for p in coordinator.pilots if p.current_location}
        locations.update({d.location for d in coordinator.drones if d.location})
        return ["Any"] + sorted(locations)
    except Exception:
        return ["Any"]


def _capability_choices() -> List[str]:
    try:
        _ensure_coordinator()
        coordinator.refresh()
        caps = set()
        for drone in coordinator.drones:
            for token in drone.capabilities.replace("|", ",").split(","):
                token = token.strip()
                if token:
                    caps.add(token)
        return ["Any"] + sorted(caps)
    except Exception:
        return ["Any"]


def _handle_find_pilots(skill: str, location: str, log_text: str) -> Tuple[str, str, str]:
    err = _refresh_or_error()
    if err:
        log_text = _append_log(log_text, "find pilots (error)", err)
        return log_text, "Error: " + err, ""

    skill = "" if skill == "Any" else skill
    location = "" if location == "Any" else location
    try:
        pilots = coordinator.query_pilots(skill=skill, cert="", location=location)
        result = _format_pilots(pilots)
        log_text = _append_log(log_text, "find pilots", result)
        return log_text, result, ""
    except Exception as exc:
        err = _short_traceback(exc)
        log_text = _append_log(log_text, "find pilots (error)", err)
        return log_text, "Error: " + err, ""


def _handle_find_drones(capability: str, location: str, log_text: str) -> Tuple[str, str, str]:
    err = _refresh_or_error()
    if err:
        log_text = _append_log(log_text, "find drones (error)", err)
        return log_text, "Error: " + err, ""

    capability = "" if capability == "Any" else capability
    location = "" if location == "Any" else location
    try:
        drones = coordinator.query_drones(capability=capability.lower(), location=location)
        result = _format_drones(drones)
        log_text = _append_log(log_text, "find drones", result)
        return log_text, result, ""
    except Exception as exc:
        err = _short_traceback(exc)
        log_text = _append_log(log_text, "find drones (error)", err)
        return log_text, "Error: " + err, ""


def _handle_conflicts(log_text: str) -> Tuple[str, str, str]:
    err = _refresh_or_error()
    if err:
        log_text = _append_log(log_text, "detect conflicts (error)", err)
        return log_text, "", "Error: " + err

    try:
        conflicts = coordinator.detect_conflicts()
        result = _format_conflicts(conflicts)
        log_text = _append_log(log_text, "detect conflicts", result)
        return log_text, "", result
    except Exception as exc:
        err = _short_traceback(exc)
        log_text = _append_log(log_text, "detect conflicts (error)", err)
        return log_text, "", "Error: " + err


def _handle_assign(project_id: str, confirm: bool, log_text: str) -> Tuple[str, str]:
    if not confirm:
        msg = "Confirmation required for assignment."
        log_text = _append_log(log_text, "assign (blocked)", msg)
        return log_text, msg

    err = _refresh_or_error()
    if err:
        log_text = _append_log(log_text, "assign (error)", err)
        return log_text, "Error: " + err

    project_id = project_id.strip().upper()
    if not project_id:
        msg = "Provide a PROJECT_ID."
        log_text = _append_log(log_text, "assign (blocked)", msg)
        return log_text, msg

    try:
        result = coordinator.assign_project(project_id)
        conflicts = _format_conflicts(coordinator.detect_conflicts())
        combined = f"{result}\n\nConflicts:\n{conflicts}"
        log_text = _append_log(log_text, f"assign {project_id}", combined)
        return log_text, combined
    except Exception as exc:
        err = _short_traceback(exc)
        log_text = _append_log(log_text, "assign (error)", err)
        return log_text, "Error: " + err


def _handle_urgent(project_id: str, confirm: bool, log_text: str) -> Tuple[str, str]:
    if not confirm:
        msg = "Confirmation required for urgent reassignment."
        log_text = _append_log(log_text, "urgent reassign (blocked)", msg)
        return log_text, msg

    err = _refresh_or_error()
    if err:
        log_text = _append_log(log_text, "urgent reassign (error)", err)
        return log_text, "Error: " + err

    project_id = project_id.strip().upper()
    if not project_id:
        msg = "Provide a PROJECT_ID."
        log_text = _append_log(log_text, "urgent reassign (blocked)", msg)
        return log_text, msg

    try:
        result = coordinator.urgent_reassignment(project_id)
        conflicts = _format_conflicts(coordinator.detect_conflicts())
        combined = f"{result}\n\nConflicts:\n{conflicts}"
        log_text = _append_log(log_text, f"urgent reassign {project_id}", combined)
        return log_text, combined
    except Exception as exc:
        err = _short_traceback(exc)
        log_text = _append_log(log_text, "urgent reassign (error)", err)
        return log_text, "Error: " + err


def _parse_command(text: str) -> Tuple[str, str | None]:
    lower = text.strip().lower()
    if lower == "find pilots":
        return "find_pilots", None
    if lower == "find drones":
        return "find_drones", None
    if lower == "detect conflicts":
        return "conflicts", None
    if lower.startswith("assign "):
        return "assign", text.split(maxsplit=1)[1]
    if lower.startswith("urgent reassign "):
        parts = text.split(maxsplit=2)
        return "urgent", parts[2] if len(parts) > 2 else ""
    return "help", None


def _handle_freeform(
    command: str,
    history: str,
    confirm: bool,
    skill: str,
    capability: str,
    location: str,
) -> Tuple[str, str]:
    action, payload = _parse_command(command)
    if action == "find_pilots":
        return _handle_find_pilots(skill, location, history)[0:2]
    if action == "find_drones":
        return _handle_find_drones(capability, location, history)[0:2]
    if action == "conflicts":
        return _handle_conflicts(history)[0:2]
    if action == "assign":
        return _handle_assign(payload or "", confirm, history)
    if action == "urgent":
        return _handle_urgent(payload or "", confirm, history)

    help_text = (
        "Commands: find pilots | find drones | detect conflicts | assign <ID> | urgent reassign <ID>"
    )
    return _append_log(history, "help", help_text), help_text


def build_demo() -> gr.Blocks:
    banner = _validate_google_env()
    _ensure_coordinator()

    with gr.Blocks(title="Drone Operations Coordinator") as demo:
        gr.HTML(
            """
<style>
  :root { --card:#111827; --muted:#94a3b8; --text:#e5e7eb;
          --accent:#f59e0b; --neutral:#334155;}
  .header {padding: 14px 18px; background: linear-gradient(120deg,#0f172a,#1f2937); border-radius: 16px;}
  .subtitle {color: var(--muted); margin-top: 6px;}
  .panel {background: var(--card); border-radius: 14px; padding: 12px;}
  .banner {padding: 6px 10px; border-radius: 10px; margin-bottom: 8px;}
  .banner.success {background: rgba(34,197,94,0.15); color: #bbf7d0;}
  .banner.warn {background: rgba(245,158,11,0.15); color: #fde68a;}
  .banner.neutral {background: rgba(148,163,184,0.1); color: var(--muted);}
  .read button {background: var(--neutral) !important; color: #e2e8f0 !important;}
  .write button {background: var(--accent) !important; color: #111827 !important;}
</style>
            """
        )

        gr.HTML(
            """
<div class="header">
  <h2>Drone Operations Coordinator</h2>
  <div class="subtitle">Read actions and assignment actions separated for safety</div>
</div>
            """
        )

        status = gr.HTML(banner)
        command = gr.Textbox(
            label="Command (optional)",
            placeholder="find pilots | find drones | detect conflicts | assign PRJ001 | urgent reassign PRJ002",
            lines=1,
        )
        log = gr.Textbox(label="Action Log", lines=10, interactive=False)
        last_action = gr.Textbox(label="Last Action", lines=6, interactive=False)
        conflicts_box = gr.Textbox(label="Conflicts", lines=6, interactive=False)

        with gr.Row():
            with gr.Column(scale=1):
                with gr.Group(elem_classes=["panel"]):
                    gr.Markdown("### Read Actions")
                    skill = gr.Dropdown(choices=_skill_choices(), value="Any", label="Skill")
                    location = gr.Dropdown(choices=_location_choices(), value="Any", label="Location")
                    capability = gr.Dropdown(choices=_capability_choices(), value="Any", label="Capability")
                    with gr.Row(elem_classes=["read"]):
                        btn_pilots = gr.Button("Find Pilots")
                        btn_drones = gr.Button("Find Drones")
                        btn_conflicts = gr.Button("Detect Conflicts")

            with gr.Column(scale=1):
                with gr.Group(elem_classes=["panel"]):
                    gr.Markdown("### Assignment Actions")
                    project_id = gr.Textbox(label="PROJECT_ID", placeholder="PRJ001")
                    confirm = gr.Checkbox(label="Confirm write actions", value=False)
                    with gr.Row(elem_classes=["write"]):
                        btn_assign = gr.Button("Assign Project")
                        btn_urgent = gr.Button("Urgent Reassign")

                    gr.Markdown(
                        "**Assign Project**: schedule resources for a future mission without disrupting active missions. "
                        "Must respect availability, certifications, skills, maintenance, and avoid overlaps. "
                        "**Urgent Reassign**: forced reshuffle only when a high-priority mission cannot proceed."
                    )

        btn_pilots.click(_handle_find_pilots, [skill, location, log], [log, last_action, conflicts_box])
        btn_drones.click(_handle_find_drones, [capability, location, log], [log, last_action, conflicts_box])
        btn_conflicts.click(_handle_conflicts, [log], [log, last_action, conflicts_box])
        btn_assign.click(_handle_assign, [project_id, confirm, log], [log, last_action])
        btn_urgent.click(_handle_urgent, [project_id, confirm, log], [log, last_action])

        command.submit(
            lambda cmd, skill_v, cap_v, loc_v, confirm_v, log_v: _handle_freeform(
                cmd, log_v, confirm_v, skill_v, cap_v, loc_v
            ),
            [command, skill, capability, location, confirm, log],
            [log, last_action],
        )

    return demo


def main() -> None:
    demo = build_demo()
    demo.launch(share=True)


if __name__ == "__main__":
    main()
