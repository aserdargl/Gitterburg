STATUS_NOTIFICATION_HISTORY_LIMIT = 50
STATUS_NOTIFICATION_BLINK_INTERVAL_MS = 450

STATUS_FRAME_STYLE = (
    "QFrame#PanelFrame { background: #DCEED8; border: 1px solid #78A870; "
    "border-radius: 8px; }"
)

STATUS_TEXT_STYLES = {
    "information": "font-weight: 600; color: #18351A; font-size: 12px;",
    "warning": "font-weight: 600; color: #261E08; font-size: 12px;",
    "error": "font-weight: 700; color: #8D261B; font-size: 12px;",
}

STATUS_BUTTON_STYLES = {
    "normal": (
        "QPushButton { background: #F7F4E8; color: #261E08; border: 1px solid #9D8740; "
        "border-radius: 6px; padding: 0px; }"
        "QPushButton:hover { background: #FFF9DC; border: 1px solid #6F5B1E; }"
    ),
    "information_on": (
        "QPushButton { background: #78A870; color: #FFFFFF; border: 2px solid #356032; "
        "border-radius: 6px; padding: 0px; }"
    ),
    "information_dim": (
        "QPushButton { background: #DCEED8; color: #18351A; border: 1px solid #78A870; "
        "border-radius: 6px; padding: 0px; }"
    ),
    "warning_on": (
        "QPushButton { background: #FFE16B; color: #261E08; border: 2px solid #8A6C00; "
        "border-radius: 6px; padding: 0px; }"
    ),
    "warning_dim": (
        "QPushButton { background: #FFF4BD; color: #261E08; border: 1px solid #D4B84E; "
        "border-radius: 6px; padding: 0px; }"
    ),
    "error_on": (
        "QPushButton { background: #D75A4A; color: #FFFFFF; border: 2px solid #8D261B; "
        "border-radius: 6px; padding: 0px; }"
    ),
    "error_dim": (
        "QPushButton { background: #F6B1A8; color: #8D261B; border: 1px solid #B74735; "
        "border-radius: 6px; padding: 0px; }"
    ),
}

STATUS_ERROR_MARKERS = (
    " error",
    "error:",
    " failed",
    "failed:",
    "could not",
    "hata",
)

STATUS_WARNING_MARKERS = (
    " warning",
    "warning:",
    "uyari",
    "unavailable",
    "caution",
)
