"""Does a PowerShell command only look something up?

Such a command runs without a question for the owner's own voice. Everything else still asks. So this has to be strict, not clever:
PowerShell itself takes the command apart, without running any of it, and every single part must be on a list below. Whatever isn't,
or can't be taken apart, counts as changing something.
"""
from __future__ import annotations

import base64
import json
import re

# Commands that only read. Not simply all that start with Get-: some of those write a file, go online or ask for a password.
READS = {name.lower() for name in """
Get-Process Get-Service Get-ChildItem Get-Item Get-ItemProperty Get-ItemPropertyValue Get-Content Get-Location Get-PSDrive Get-Volume Get-Disk
Get-PhysicalDisk Get-Partition Get-Date Get-Culture Get-TimeZone Get-Random Get-Command Get-Member Get-Unique Get-FileHash Get-Acl Get-HotFix
Get-ComputerInfo Get-CimInstance Get-WmiObject Get-Counter Get-EventLog Get-WinEvent Get-NetAdapter Get-NetAdapterStatistics Get-NetIPAddress
Get-NetIPConfiguration Get-NetTCPConnection Get-NetUDPEndpoint Get-NetConnectionProfile Get-NetRoute Get-DnsClientServerAddress Get-NetFirewallProfile
Get-Printer Get-PrintJob Get-PnpDevice Get-ScheduledTask Get-ScheduledTaskInfo Get-AppxPackage Get-StartApps Get-LocalUser Get-MpComputerStatus
Test-Path Resolve-Path Split-Path Select-String Select-Object Where-Object ForEach-Object Sort-Object Group-Object Measure-Object Compare-Object
New-TimeSpan Write-Output Format-Table Format-List Format-Wide Out-String ConvertTo-Json ConvertTo-Csv""".split()}
SHORT = {"ps": "get-process", "gps": "get-process", "gsv": "get-service", "dir": "get-childitem", "ls": "get-childitem", "gci": "get-childitem",
         "gi": "get-item", "gp": "get-itemproperty", "gc": "get-content", "cat": "get-content", "type": "get-content", "pwd": "get-location",
         "gcim": "get-ciminstance", "gwmi": "get-wmiobject", "gcm": "get-command", "gm": "get-member", "gu": "get-unique", "select": "select-object",
         "where": "where-object", "?": "where-object", "foreach": "foreach-object", "%": "foreach-object", "sort": "sort-object", "group": "group-object",
         "measure": "measure-object", "echo": "write-output", "write": "write-output", "ft": "format-table", "fl": "format-list", "fw": "format-wide",
         "sls": "select-string", "compare": "compare-object", "diff": "compare-object"}
# Windows' own programs, only with exactly these words after them.
PROGRAMS = {"ipconfig": ("", "/all"), "hostname": ("",), "whoami": ("",), "systeminfo": ("",), "tasklist": ("",), "getmac": ("",), "nvidia-smi": ("",),
            "powercfg": ("/list", "/l", "/getactivescheme", "/a", "/availablesleepstates"), "netstat": ("", "-an", "-ano"), "driverquery": ("",),
            "netsh": ("wlan show interfaces", "wlan show networks", "wlan show profiles", "interface show interface")}
# What Windows may be asked about itself. Not Win32_Product and what belongs to it: asking for those checks and repairs every installed app.
FACTS = {"win32_" + name for name in """operatingsystem computersystem processor physicalmemory logicaldisk diskdrive diskpartition volume videocontroller battery bios
baseboard process service startupcommand networkadapter networkadapterconfiguration desktopmonitor sounddevice printer printjob pnpentity pnpsigneddriver timezone
quickfixengineering systemenclosure pagefileusage usbcontroller usbhub keyboard pointingdevice share useraccount localtime memorydevice cachememory
perfformatteddata_perfos_processor perfformatteddata_perfos_memory perfformatteddata_perfproc_process perfformatteddata_perfdisk_logicaldisk perfformatteddata_tcpip_networkinterface""".split()}
# Written out in full. Others could reach another PC, wait for ever or keep a result somewhere.
OPTIONS = {name.lower() for name in """
Name Id ProcessName DisplayName Property ExpandProperty ExcludeProperty First Last Skip Unique Index Descending Ascending CaseSensitive Path LiteralPath Recurse
Depth Filter Include Exclude File Directory Hidden System Force ErrorAction ClassName Class LogName MaxEvents FilterHashtable Newest After Before
EntryType Source Sum Average Maximum Minimum Line Word Character AutoSize Wrap HideTableHeaders GroupBy Format UFormat Date DriveLetter AddressFamily
InterfaceAlias InterfaceIndex State LocalPort RemotePort OwningProcess Status Pattern SimpleMatch AllMatches List TotalCount Tail Head Raw Encoding
Year Month Day Hour Minute Second Start End Days Hours Minutes Seconds Compress NoTypeInformation Delimiter Width Leaf Parent Extension PathType
Algorithm Counter SampleInterval MaxSamples NoElement AsHashTable AsString InputObject FilterScript Process Begin PhysicalMediaType Physical
PresentOnly PrinterName TaskName TaskPath CommandType Module MemberType ReferenceObject DifferenceObject PSProvider FileSystem Column
eq ne gt ge lt le like notlike match notmatch contains notcontains in notin ceq cne clike cmatch is isnot not""".split()}
# What may be made into something else, and asked for a value. A StreamWriter, for example, would empty a file.
KINDS = {"int", "int32", "int64", "long", "uint32", "uint64", "double", "float", "single", "decimal", "string", "bool", "math", "datetime", "timespan", "version",
         "pscustomobject", "ordered", "array", "system.math", "system.datetime", "system.string", "system.int32", "system.int64", "system.double"}
# What may be done with a result. Not Replace: a file has that too, and it overwrites another one.
DOINGS = {"tostring", "substring", "split", "trim", "trimstart", "trimend", "tolower", "toupper", "startswith", "endswith", "contains", "indexof", "padleft",
          "padright", "adddays", "addhours", "addminutes", "addmonths", "addseconds", "addyears", "subtract", "toshortdatestring", "toshorttimestring",
          "tolongdatestring", "tolongtimestring", "tolocaltime", "touniversaltime", "getdatetimeformats"}
KNOWN = {"_", "psitem", "true", "false", "null", "home", "pwd", "psversiontable", "env:userprofile", "env:username", "env:computername", "env:temp",
         "env:tmp", "env:appdata", "env:localappdata", "env:programfiles", "env:programdata", "env:systemdrive", "env:systemroot", "env:windir", "env:onedrive",
         "env:public", "env:number_of_processors", "env:processor_identifier", "env:os"}
RESERVED = re.compile(r"ps\w*|\w*preference|ofs|host|error|home|pwd|pid|profile|args|input|this|matches|null|true|false|_|\w*(?:context|invocation|trace|cultur|event|shellid|exitcode|switch|foreach|sender|maximum)\w*", re.I)
# Parts that are harmless by themselves. Those that need a closer look are in _allows.
PLAIN = {"ScriptBlockAst", "NamedBlockAst", "StatementBlockAst", "PipelineAst", "CommandExpressionAst", "ConstantExpressionAst", "ParenExpressionAst",
         "SubExpressionAst", "ArrayExpressionAst", "ArrayLiteralAst", "HashtableAst", "IndexExpressionAst", "ConvertExpressionAst", "BinaryExpressionAst",
         "IfStatementAst", "ForEachStatementAst", "MergingRedirectionAst"}

# Prints what a command consists of. It only parses it. FindAll also looks inside script blocks and inside "$(...)".
_TAKE_APART = r"""
$source = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('%s')); $tokens = $null; $errors = $null
$tree = [Management.Automation.Language.Parser]::ParseInput($source, [ref]$tokens, [ref]$errors)
$parts = New-Object Collections.ArrayList
foreach ($n in $tree.FindAll({ $true }, $true)) {
  $k = $n.GetType().Name; $d = @()
  switch ($k) {
    'ScriptBlockAst' { $d = @([bool]($n.ParamBlock -or $n.BeginBlock -or $n.ProcessBlock -or $n.DynamicParamBlock -or $n.ScriptRequirements -or $n.UsingStatements.Count)) }
    'NamedBlockAst' { $d = @([bool]$n.Traps.Count) }
    'StatementBlockAst' { $d = @([bool]$n.Traps.Count) }
    'CommandAst' { $d = @([string]$n.GetCommandName(), [string]$n.InvocationOperator) + @($n.CommandElements | ForEach-Object { $_.GetType().Name + '|' + $_.Extent.Text }) }
    'CommandParameterAst' { $d = @([string]$n.ParameterName) }
    'VariableExpressionAst' { $d = @([string]$n.VariablePath.UserPath, [bool]$n.Splatted) }
    'StringConstantExpressionAst' { $d = @([string]$n.Value) }
    'ExpandableStringExpressionAst' { $d = @([string]$n.Value) }
    'TypeConstraintAst' { $d = @([string]$n.TypeName.FullName) }
    'TypeExpressionAst' { $d = @([string]$n.TypeName.FullName) }
    'MemberExpressionAst' { $d = @($n.Member.GetType().Name, [string]$n.Member.Value) }
    'InvokeMemberExpressionAst' { $d = @($n.Member.GetType().Name, [string]$n.Member.Value, ($n.Static -and $n.Expression -is [Management.Automation.Language.TypeExpressionAst])) }
    'AssignmentStatementAst' { $d = @($n.Left.GetType().Name, [string]$n.Left.VariablePath.UserPath) }
    'ForEachStatementAst' { $d = @([string]$n.Variable.VariablePath.UserPath) }
    'UnaryExpressionAst' { $d = @([string]$n.TokenKind) }
    'FileRedirectionAst' { $d = @($n.Location.Extent.Text) }
  }
  [void]$parts.Add(@($k) + $d)
}
$all = @{ errors = $errors.Count; parts = $parts }
[Console]::Out.WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $all -Compress -Depth 5))))
"""


def take_apart(command: str) -> list[list] | None:
    """The parts of a command, each as its kind and details. None if it isn't correct PowerShell."""
    from .actions import _helper
    try:
        found = json.loads(base64.b64decode(_helper.run(_TAKE_APART % base64.b64encode(command.encode("utf-8")).decode()), validate=True))
    except (ValueError, OSError):
        return None
    return None if found["errors"] or not found["parts"] else found["parts"]


# Where the user's own folders are. Written exactly like this it only gives a path, so it counts as one.
_FOLDERS = re.compile(r"\[(?:System\.)?Environment\]::GetFolderPath\(\s*(['\"])(?:MyPictures|Desktop|DesktopDirectory|MyDocuments|Personal|MyMusic|MyVideos|UserProfile)\1\s*\)", re.I)


def reads_files(command: str) -> bool:
    """Would it show what is written in files, not only what they are called?"""
    return bool(re.search(r"\b(?:get-content|gc|cat|type|select-string|sls)\b", command, re.I))


def only_looks(command: str) -> bool:
    """True only if every part of the command is known to change nothing."""
    if not 2 < len(command) < 1500 or "--%" in command or re.search(r"[^\x20-\x7e\r\n\t\u0c00-\u0c7f]", command):
        return False
    command = _FOLDERS.sub("$home", command)
    parts = take_apart(command)
    if not parts:
        return False
    own = {part[2].lower() for part in parts if part[0] == "AssignmentStatementAst" and part[1] == "VariableExpressionAst"} | \
          {part[1].lower() for part in parts if part[0] == "ForEachStatementAst"}
    if any(not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", name) or RESERVED.fullmatch(name) for name in own):
        return False
    programs = [part for part in parts if part[0] == "CommandAst" and part[1].lower() in PROGRAMS]
    said = {word for part in programs for word in " ".join(text.split("|", 1)[1] for text in part[4:]).lower().split()}
    return any(part[0] == "CommandAst" for part in parts) and all(_allows(part[0], part[1:], own, said) for part in parts)


def _allows(kind: str, details: list, own: set[str], said: set[str]) -> bool:
    if kind in ("ScriptBlockAst", "NamedBlockAst", "StatementBlockAst"):
        return not (details and details[0])
    if kind in PLAIN:
        return True
    if kind == "CommandAst":
        return _allows_command(*details[:2], details[3:])
    if kind == "ScriptBlockExpressionAst":
        return True  # Only commands that were checked can use it, and what is in it is checked as well.
    if kind == "CommandParameterAst":
        return details[0].lower() in OPTIONS or "-" + details[0].lower() in said
    if kind == "VariableExpressionAst":
        return not details[1] and details[0].lower() in KNOWN | own
    if kind in ("StringConstantExpressionAst", "ExpandableStringExpressionAst"):
        return _allows_text(details[0]) or details[0].lower() in said
    if kind in ("TypeConstraintAst", "TypeExpressionAst"):
        return details[0].lower() in KINDS
    if kind == "MemberExpressionAst":
        return details[0] == "StringConstantExpressionAst"
    if kind == "InvokeMemberExpressionAst":  # The kinds that may be asked are harmless, whatever they are asked.
        return details[0] == "StringConstantExpressionAst" and (bool(details[2]) or details[1].lower() in DOINGS)
    if kind == "AssignmentStatementAst":
        return details[0] == "VariableExpressionAst"
    if kind == "UnaryExpressionAst":  # Not ++ and --, which can change something that belongs to a file.
        return details[0] in ("Not", "Exclaim", "Minus", "Plus", "Join", "Isplit", "Csplit")
    if kind == "FileRedirectionAst":
        return details[0].lower() == "$null"
    return False


def _allows_command(name: str, called_with: str, words: list[str]) -> bool:
    name = name.lower()
    if called_with != "Unknown":  # With & or a dot, which run whatever follows.
        return False
    if name in PROGRAMS:
        return " ".join(word.split("|", 1)[1] for word in words).lower() in PROGRAMS[name]
    name = SHORT.get(name, name)
    if name not in READS:
        return False
    kinds = [word.split("|", 1)[0] for word in words]
    if name == "foreach-object":  # "Get-Process | ForEach-Object Kill" would end every program.
        return bool(kinds) and all(kind in ("ScriptBlockExpressionAst", "CommandParameterAst") for kind in kinds)
    if name in ("get-ciminstance", "get-wmiobject"):  # What is asked for has to be written out.
        asked = [word.split("|", 1)[1].strip("'\"").lower() for word in words if word.startswith("StringConstant")]
        return any(what in FACTS for what in asked) and not any(re.match(r"(?:win32|cim|msft|ms|msi)?_", what) and what not in FACTS for what in asked) \
            and not {"ParenExpressionAst", "SubExpressionAst", "VariableExpressionAst", "ExpandableStringExpressionAst", "ArrayLiteralAst"} & set(kinds)
    return True


def _allows_text(text: str) -> bool:
    """No other PCs, whose names start with two slashes, and no places such as env: or cert:, where passwords and keys can be."""
    text = text.strip().lower()
    return not (text.startswith(("\\", "/")) or re.search(r"[\\/]{2}|::", text) or re.match(r"(?:env|function|alias|variable|cert|wsman|https?|ftp|file):", text))
