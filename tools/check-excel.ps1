param([string]$Python = ".venv\Scripts\python.exe")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:PYTHONPATH = (Resolve-Path src).Path
$events = @"
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from siftr.example import Inventory
from siftr.testing import RecordingKeyboard
with TemporaryDirectory() as directory:
    path = Path(directory)/"inventory.csv"
    path.write_text("item,quantity\nPencil,12\nNotebook,3\n", encoding="utf8")
    keyboard = RecordingKeyboard()
    with path.open(newline="", encoding="utf8") as src:
        Inventory(src).write(keyboard, delay=0)
    print(json.dumps(keyboard.events))
"@ | & $Python -
if ($LASTEXITCODE) { throw "Inventory failed" }
$keys = $events | ConvertFrom-Json

# Replay against an isolated worksheet with targeted messages. No global input.
$app = New-Object -ComObject Excel.Application
if ($app.Visible -or $app.Workbooks.Count -ne 0) {throw "Expected isolated empty Excel instance"}
$book = $null
try {
    $book = $app.Workbooks.Add()
    $sheet = $book.Worksheets.Item(1)
    $sheet.Range("B1:B2").Value2 = "unchanged"
    Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WorkbookMessages {
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern IntPtr FindWindowEx(IntPtr parent,IntPtr prev,string cls,string title);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern bool PostMessage(IntPtr hwnd,uint msg,int vk,int l);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsChild(IntPtr parent, IntPtr child);
    public static uint Pid(IntPtr hwnd) {
      uint pid; GetWindowThreadProcessId(hwnd, out pid); return pid;
    }
    public static IntPtr Sheet(IntPtr main) {
      var desk=FindWindowEx(main, IntPtr.Zero, "XLDESK", null);
      if(desk==IntPtr.Zero) throw new Exception("No XLDESK");
      var grid=FindWindowEx(desk, IntPtr.Zero,"EXCEL7",null);
      if(grid==IntPtr.Zero) throw new Exception("No sheet window");
      return grid;
    }
}
"@
    $main=[IntPtr]$app.Hwnd
    $excelPid=[WorkbookMessages]::Pid($main)
    $target=[WorkbookMessages]::Sheet($main)
    if (!$excelPid -or $app.Workbooks.Count -ne 1 -or $app.Visible) { throw "Not isolated" }
    $sheet.Range("A1").Select() | Out-Null
    foreach ($event in $keys) {
        $action,$value = $event
        if ([WorkbookMessages]::Pid($target) -ne $excelPid -or ![WorkbookMessages]::IsChild($main,$target)) {throw "Lost target"}
        if ($action -eq "char") { $msg=258; $vk=[int][char]$value; $flags=1 }
        else {
            $vk = switch ($value) { "Key.enter" {13} "Key.tab" {9} default {throw "Unknown key"} }
            if ($action -eq "press") { $msg=256; $flags=1 }
            else { $msg=257; $flags=-1073741823 }
        }
        if (![WorkbookMessages]::PostMessage($target,$msg,$vk,$flags)) {throw "Post failed"}
        Start-Sleep -Milliseconds 70
    }
    Start-Sleep -Milliseconds 200
    if ($app.ActiveCell.Address() -ne '$A$3') {throw "Unexpected active cell"}
    Write-Output $app.ActiveCell.Address()
    $rows = $sheet.Range("A1:C2").Value2
    foreach ($i in 1,2) {
        $actual = @($rows[$i,1],$rows[$i,2],$rows[$i,3]) -join "|"
        Write-Output $actual
        if ($actual -cne @("Pencil|unchanged|12","Notebook|unchanged|3")[$i-1]) {throw "Mismatch"}
    }
    Write-Output "Excel $($app.Version) native replay passed, $($keys.Count) events."
} finally {
    if ($null -ne $book) { $book.Close($false) }
    if (!$app.Visible -and $app.Workbooks.Count -eq 0) { $app.Quit() }
}
