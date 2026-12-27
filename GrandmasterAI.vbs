Option Explicit
Dim fso, sh, dir, depsFlag, pywCmd, pyCmd, exitCode, winStyle

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")
dir     = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir

' Cari Python GUI launcher (pyw / pythonw) agar 100% bebas jendela terminal
Function CommandExists(cmdName)
    On Error Resume Next
    Dim rc
    rc = sh.Run("cmd /c where " & cmdName & " >nul 2>nul", 0, True)
    If Err.Number <> 0 Then
        Err.Clear
        CommandExists = False
    Else
        CommandExists = (rc = 0)
    End If
    On Error GoTo 0
End Function

depsFlag = dir & "\.deps_desktop_ok"
If Not fso.FileExists(depsFlag) Then
    If CommandExists("py") Then
        pyCmd = "py"
    ElseIf CommandExists("python") Then
        pyCmd = "python"
    Else
        MsgBox "Python tidak ditemukan di perangkat ini." & vbCrLf & "Silakan install Python 3 terlebih dahulu.", vbCritical, "Grandmaster AI"
        WScript.Quit 1
    End If
    exitCode = sh.Run(pyCmd & " -m pip install -r requirements.txt -r requirements-desktop.txt", 0, True)
    If exitCode <> 0 Then
        MsgBox "Gagal menginstall dependency desktop." & vbCrLf & "Periksa koneksi internet Anda lalu coba lagi.", vbCritical, "Grandmaster AI"
        WScript.Quit 1
    End If
    Dim f
    Set f = fso.CreateTextFile(depsFlag, True)
    f.WriteLine "ok"
    f.Close
End If

' PENTING: pyw & pythonw adalah GUI executable (sudah 0% terminal/CMD!).
' WAJIB pakai winStyle = 1 (SW_SHOWNORMAL) agar jendela aplikasi PyWebView TAMPIL (tidak ikut tersembunyi oleh SW_HIDE!).
If CommandExists("pyw") Then
    pywCmd = "pyw ""run_desktop.py"""
    winStyle = 1
ElseIf CommandExists("pythonw") Then
    pywCmd = "pythonw ""run_desktop.py"""
    winStyle = 1
ElseIf CommandExists("py") Then
    pywCmd = "py ""run_desktop.py"""
    winStyle = 0
ElseIf CommandExists("python") Then
    pywCmd = "python ""run_desktop.py"""
    winStyle = 0
Else
    MsgBox "Python tidak ditemukan!", vbCritical, "Grandmaster AI"
    WScript.Quit 1
End If

sh.Run pywCmd, winStyle, False
