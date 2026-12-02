# lowass_sync/alert.py
"""Windows toast when the scheduled sync fails repeatedly: python -m lowass_sync.alert data\\history.log
Reads the history log (one line per run: 'date time rc=N reason'); run it after a failed run."""
from __future__ import annotations

import base64
import os
import re
import subprocess
import sys
from pathlib import Path

TOAST_PS = """
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text/><text/></binding></visual></toast>')
$text = $xml.GetElementsByTagName('text')
$text.Item(0).InnerText = $env:TOAST_TITLE
$text.Item(1).InnerText = $env:TOAST_BODY
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
"""
RUN = re.compile(r"rc=(\d+)(.*)")


def failure_streak(lines: list[str]) -> tuple[int, str]:
    """(number of failed runs at the end of the log, reason of the last one)."""
    streak, reason = 0, ""
    for line in reversed(lines):
        match = RUN.search(line)
        if match is None:
            continue
        if match.group(1) == "0":
            break
        streak += 1
        reason = reason or match.group(2).strip()
    return streak, reason


def should_notify(streak: int) -> bool:
    """On the 2nd failure in a row, then on every 4th (a toast of a locked screen is easy to miss; no hourly spam)."""
    return streak == 2 or (streak > 2 and streak % 4 == 0)


def toast(title: str, body: str) -> None:
    command = base64.b64encode(TOAST_PS.encode("utf-16-le")).decode()
    env = {**os.environ, "TOAST_TITLE": title, "TOAST_BODY": body}
    subprocess.run(["powershell.exe", "-NoProfile", "-EncodedCommand", command], env=env, check=False,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__)
        return 2
    streak, reason = failure_streak(Path(args[0]).read_text(errors="replace").splitlines()[-50:])
    if should_notify(streak):
        toast("lowass-sync", f"{streak} runs in a row failed. Open Outlook on the calendar. Last: {reason}"[:250])
    return 0


if __name__ == "__main__":
    sys.exit(main())
