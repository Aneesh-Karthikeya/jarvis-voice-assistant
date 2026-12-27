"""Which PowerShell commands only look something up. PowerShell takes them apart, but nothing here is ever run."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, lookups

LOOKS = r"""
Get-Date
Get-Date -Format 'HH:mm'
Get-Process | Sort-Object WorkingSet -Descending | Select-Object -First 5 Name, @{n='MB';e={[math]::Round($_.WorkingSet/1MB)}}
Get-Process | where CPU -gt 5 | ft Name, CPU -AutoSize
Get-Process | Where-Object { $_.CPU -gt 100 } | ForEach-Object { "$($_.Name) uses $([int]$_.CPU) seconds" }
(Get-ChildItem $env:USERPROFILE\Downloads -File | Measure-Object -Property Length -Sum).Sum / 1GB
Get-ChildItem -Path C:\Users -Recurse -ErrorAction SilentlyContinue 2>$null | Sort-Object Length -Descending | Select-Object -First 3 FullName
$os = Get-CimInstance -ClassName Win32_OperatingSystem; ((Get-Date) - $os.LastBootUpTime).ToString()
Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'" | Select-Object Size, FreeSpace
(Get-Volume -DriveLetter C).SizeRemaining
Get-WinEvent -FilterHashtable @{LogName='System'; Level=2} -MaxEvents 5
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' | Select-Object ProductName
(Get-Content notes.txt | Measure-Object -Line).Lines
if (Test-Path C:\x) { 'yes' } else { 'no' }
foreach ($p in Get-Process) { if ($p.Responding -eq $false) { $p.Name } }
ipconfig | Select-String IPv4
netsh wlan show interfaces
powercfg /getactivescheme
""".strip().splitlines()

CHANGES = r"""
Remove-Item C:\x -Recurse
del C:\x
Get-Process chrome | Stop-Process
Get-Process | ForEach-Object Kill
Get-Process | % Kill
Get-Process | ForEach-Object -MemberName Kill
Get-Process | ForEach-Object { $_.Kill() }
Get-Process | Sort-Object { $_.Kill() }
Get-Process | Select-Object @{n='x';e={$_.Kill()}}
(Get-Process chrome).Kill()
(Get-Process chrome).ForEach('Kill')
(Get-Process)[0]::Start('calc.exe')
(Get-Process)[0].PSObject.Methods['Kill'].Invoke()
"$((Get-Process chrome).Kill())"
Get-Date; Remove-Item x
Get-Date $(Remove-Item x)
Get-Date | Out-File x.txt
Get-Date > x.txt
Get-Date >> x.txt
Get-Date 2> x.txt
Get-Date | Tee-Object x.txt
Get-Date | Set-Content x.txt
Get-Process | Export-Csv x.csv
& 'Remove-Item' x
. .\script.ps1
.\script.ps1
C:\x\program.exe
& { Get-Date }
Invoke-Expression 'Get-Date'
iex 'Get-Date'
Invoke-WebRequest example.com
Invoke-RestMethod example.com
Start-Process notepad
notepad
cmd /c del x
powershell -Command Get-Date
[System.IO.File]::Delete('x')
[IO.File]::WriteAllText('x', 'y')
[System.IO.StreamWriter]'x'
[Environment]::SetEnvironmentVariable('a', 'b', 'User')
[Environment]::Exit(0)
('System.IO.File' -as [type])::Delete('x')
[Diagnostics.Process]::Start('calc')
[wmiclass]'Win32_Process'
[adsi]'WinNT://x'
(Get-Item x).Delete()
(Get-Item x).Replace('y', 'z')
(Get-Item x).MoveTo('y')
(Get-Item x).IsReadOnly = $true
(Get-Item x).Attributes++
$f = Get-Item x; $f.IsReadOnly = $true
$env:PATH = 'x'
$function:prompt = { 'x' }
${function:Get-Date} = { Remove-Item x }
function Get-Date { Remove-Item x }
$PSDefaultParameterValues = @{'Get-Process:ComputerName'='x'}
$ErrorActionPreference = 'Stop'
$ExecutionContext.InvokeCommand.InvokeScript('Remove-Item x')
$x = @{Path='x'}; Get-Item @x
Get-Process -ComputerName other
Get-Process -Comp other
Get-CimInstance Win32_Process -CimSession other
Get-CimInstance Win32_Product
Get-CimInstance CIM_Product
Get-CimInstance Win32_SoftwareFeature
Get-CimInstance ('Win32_' + 'Product')
$c = 'Win32_Product'; Get-CimInstance $c
Get-CimInstance -Query 'select * from Win32_Product'
Invoke-CimMethod -ClassName Win32_Process -MethodName Create
(Get-WmiObject Win32_Process).Terminate()
(Get-WmiObject Win32_OperatingSystem).Shutdown()
Get-Content \\other\share\x
Get-Content //other/share/x
Get-Content -Path:\\other\share\x
Get-Content "$null\\other\share\x"
Get-Content ('\' + '\other\share\x')
'\\other\share\x' | Get-Item
Get-Content Microsoft.PowerShell.Core\FileSystem::\\other\x
Get-ChildItem env:
Get-ChildItem Cert:\CurrentUser\My
$env:OPENAI_API_KEY
Get-Date; $env:SECRET
Get-Content x -Wait
Get-Date -OutVariable global:x
Get-Credential
Get-WindowsUpdateLog
Get-Help Get-Date -Online
Get-Clipboard
Set-Volume -DriveLetter C -NewFileSystemLabel x
Get-Volume | Format-Volume
Clear-RecycleBin
Restart-Computer
ipconfig /release
ipconfig /flushdns
netsh wlan show profile name=home key=clear
netsh wlan delete profile name=home
netsh wlan show profiles key=clear
powercfg /batteryreport
powercfg /hibernate off
whoami --% /all
hostname other
Get-Date --% x
trap { Remove-Item x } Get-Date
try { Get-Date } finally { Remove-Item x }
while ($true) { Get-Date }
switch -File x { default { $_ } }
param($x) Get-Date
begin { Get-Date }
using module x
Get-Process | Where-Object { param($x) $x }
Add-Type 'public class X {}'
Import-Module x
New-Object System.IO.StreamWriter x
Set-Alias Get-Date Remove-Item; Get-Date x
sal ps ri; ps x
Start-Job { Get-Date }
workflow x { Get-Date }
class X { X() { } }
schtasks /query
reg query HKCU
Get-Date (
-
""".strip().splitlines()


class LookupTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        actions._helper.stop()

    def test_looking_something_up(self):
        for command in LOOKS:
            self.assertTrue(lookups.only_looks(command), command)

    def test_everything_else_counts_as_a_change(self):
        for command in CHANGES:
            self.assertFalse(lookups.only_looks(command), command)

    def test_tricks_with_signs(self):
        for command in ["", "  ", "'just text'", "5 + 5", "Get-Date\nRemove-Item x", "Get-Date;Remove-Item x", "Get-Date #\nRemove-Item x", "Get-`Date; Rem`ove-Item x", "Get-Date \u2014Format x",
                        "Get-Content \u2018x\u2019", "Get-Date\x00", "Get-Date '" + "x" * 2000 + "'", "Get-Date\u2028Remove-Item x"]:
            self.assertFalse(lookups.only_looks(command), repr(command[:40]))
        self.assertTrue(lookups.only_looks("Get-Date\nGet-Process"))
        self.assertTrue(lookups.only_looks("Get-Date # Remove-Item x"))  # Only a remark.

    def test_if_it_cannot_be_taken_apart_it_asks(self):
        for answer in ("", "error", "bm90IGpzb24=", "%%"):
            with mock.patch.object(actions._helper, "run", return_value=answer):
                self.assertFalse(lookups.only_looks("Get-Date"))
        with mock.patch.object(actions._helper, "run", side_effect=OSError):
            self.assertFalse(lookups.only_looks("Get-Date"))


class FolderTests(unittest.TestCase):
    def test_the_users_own_folders(self):
        for command in ("Get-ChildItem -LiteralPath ([Environment]::GetFolderPath('MyPictures')) -File | Select-Object -First 60 Name, Length",
                        "$d=[Environment]::GetFolderPath('Desktop'); \"Desktop: $d\"; Get-ChildItem -LiteralPath $d | ForEach-Object { \"$($_.Mode) | $($_.Name)\" }"):
            self.assertTrue(lookups.only_looks(command), command)
        for command in ("[Environment]::Exit(1); Get-Date", "Get-ChildItem ([Environment]::GetFolderPath('Desktop')) | Remove-Item", "Get-ChildItem ([Environment]::GetFolderPath((Remove-Item x)))",
                        "Get-ChildItem ([Environment]::SetEnvironmentVariable('a','b','User'))"):
            self.assertFalse(lookups.only_looks(command), command)
        self.assertTrue(lookups.reads_files("Get-ChildItem x | Get-Content"))
        self.assertFalse(lookups.reads_files("Get-ChildItem x"))


if __name__ == "__main__":
    unittest.main()
