Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
AppDir = FSO.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = AppDir

' Start server.py silently only if port 8765 is not already listening
CheckCmd = "powershell -NoProfile -WindowStyle Hidden -Command ""try { $c = New-Object System.Net.Sockets.TcpClient('127.0.0.1', 8765); $c.Close(); exit 0 } catch { exit 1 }"""
IsRunning = WshShell.Run(CheckCmd, 0, True)

If IsRunning <> 0 Then
    WshShell.Run "pythonw server.py", 0, False
    WScript.Sleep 800
End If

' Open as a clean standalone app window in Edge/Chrome if available, otherwise default browser
EdgePath = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
ChromePath = "C:\Program Files\Google\Chrome\Application\chrome.exe"

If FSO.FileExists(ChromePath) Then
    WshShell.Run """" & ChromePath & """ --app=http://127.0.0.1:8765", 1, False
ElseIf FSO.FileExists(EdgePath) Then
    WshShell.Run """" & EdgePath & """ --app=http://127.0.0.1:8765", 1, False
Else
    WshShell.Run "http://127.0.0.1:8765", 1, False
End If
