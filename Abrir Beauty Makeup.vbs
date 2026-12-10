Option Explicit

Dim arquivos, shell, pasta, executavel
Set arquivos = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
pasta = arquivos.GetParentFolderName(WScript.ScriptFullName)
executavel = arquivos.BuildPath(pasta, ".venv\Scripts\pythonw.exe")

If Not arquivos.FileExists(executavel) Then
    MsgBox "Instale o sistema primeiro pelo arquivo Instalar Beauty Makeup.cmd.", vbExclamation, "Beauty Makeup"
    WScript.Quit 1
End If

shell.CurrentDirectory = pasta
shell.Run Chr(34) & executavel & Chr(34) & " -m loja.main", 1, False
