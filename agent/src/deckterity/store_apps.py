import re

APP_ID_RE = r"^[A-Za-z0-9.-]{3,50}_[a-z0-9]{13}![A-Za-z0-9._-]{1,64}$"
APP_ID_PATTERN = re.compile(APP_ID_RE)
EXPLORER = "explorer.exe"


def is_app_id(v: str) -> bool:
    return APP_ID_PATTERN.fullmatch(v) is not None


def store_app_command(aid: str) -> list[str]:
    if not is_app_id(aid):
        raise ValueError("not a store app id")
    return [EXPLORER, "shell:AppsFolder\\" + aid]
