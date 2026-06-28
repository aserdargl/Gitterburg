from __future__ import annotations

from ui_components.status_message_dialog_constants import STATUS_MESSAGE_SECTION_SEPARATOR


def format_status_message(message: str) -> str:
    """Place each status section on a separate line for dialog readability."""
    if STATUS_MESSAGE_SECTION_SEPARATOR not in str(message):
        return str(message)
    sections = [section.strip() for section in str(message).split(STATUS_MESSAGE_SECTION_SEPARATOR)]
    return "\n".join(section for section in sections if section)
