' 团子桌宠 - 创建 / 删除快捷方式
' 参数：1=exe 路径  2=是否开机自启(1/0)  3=模式 install/remove
Option Explicit
Dim ws, fso, exePath, autoRun, mode
If WScript.Arguments.Count < 1 Then WScript.Quit 1
exePath = WScript.Arguments(0)
autoRun = "0"
mode = "install"
If WScript.Arguments.Count > 1 Then autoRun = WScript.Arguments(1)
If WScript.Arguments.Count > 2 Then mode = LCase(WScript.Arguments(2))

Set ws = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

If mode = "remove" Then
    KillLink ws.SpecialFolders("Desktop") & "\团子桌宠.lnk"
    KillLink ws.SpecialFolders("Programs") & "\团子桌宠.lnk"
    KillLink ws.SpecialFolders("Startup") & "\团子桌宠.lnk"
    WScript.Echo "  [OK] 快捷方式已删除"
    WScript.Quit 0
End If

MakeLink ws.SpecialFolders("Desktop") & "\团子桌宠.lnk"
MakeLink ws.SpecialFolders("Programs") & "\团子桌宠.lnk"

If autoRun = "1" Then
    MakeLink ws.SpecialFolders("Startup") & "\团子桌宠.lnk"
    WScript.Echo "  [OK] 已加入开机启动"
Else
    KillLink ws.SpecialFolders("Startup") & "\团子桌宠.lnk"
    WScript.Echo "  [OK] 未开启开机启动"
End If

Sub MakeLink(path)
    Dim l
    Set l = ws.CreateShortcut(path)
    l.TargetPath = exePath
    l.WorkingDirectory = fso.GetParentFolderName(exePath)
    l.IconLocation = exePath & ",0"
    l.Description = "桌面猫猫桌宠"
    l.WindowStyle = 1
    l.Save
End Sub

Sub KillLink(path)
    On Error Resume Next
    If fso.FileExists(path) Then fso.DeleteFile path, True
    On Error Goto 0
End Sub
