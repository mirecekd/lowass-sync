' scripts\run-sync-hidden.vbs - runs run-sync.cmd without a console window (a console would steal the focus of the user)
Set shell = CreateObject("WScript.Shell")
folder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WScript.Quit shell.Run("cmd /c """ & folder & "\run-sync.cmd""", 0, True)
