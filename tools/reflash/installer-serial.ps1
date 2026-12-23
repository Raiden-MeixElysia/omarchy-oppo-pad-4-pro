# SPDX-License-Identifier: GPL-2.0-only
# On Windows: run a command in, or upload a small file to, the RAM installer over its USB serial port.
param([Parameter(Mandatory)][string]$Serial, [string]$Cmd, [string]$Upload, [string]$Remote, [int]$Timeout = 60)
$ErrorActionPreference = 'Stop'
if (-not (Get-PnpDevice -PresentOnly | Where-Object InstanceId -eq "USB\VID_1D6B&PID_0104\$Serial")) { throw "installer of $Serial not connected" }
$port = @(Get-PnpDevice -PresentOnly -Class Ports | Where-Object InstanceId -like 'USB\VID_1D6B&PID_0104&MI_00\*')
if ($port.Count -ne 1 -or $port[0].FriendlyName -notmatch '\((COM\d+)\)') { throw "expected one installer port, found $($port.Count)" }
$p = New-Object System.IO.Ports.SerialPort $matches[1], 115200
$p.ReadTimeout = 2000; $p.NewLine = "`n"; $p.Open(); $p.DiscardInBuffer()
function Invoke-Remote([string]$c, [int]$limit) {
  $tok = 'I' + (Get-Random -Minimum 100 -Maximum 99999)
  $p.Write("$tok $c`n"); $t0 = Get-Date; $out = ''; $in = $false
  while (((Get-Date) - $t0).TotalSeconds -lt $limit) {
    try { $l = $p.ReadLine() } catch [TimeoutException] { continue }
    if ($l -match "^END $tok (\d+)") { return [pscustomobject]@{ Code = [int]$matches[1]; Out = $out } }
    if ($in) { $out += $l + "`n" }
    if ($l -match "^BEGIN $tok") { $in = $true }
  }
  throw "timeout; partial output: $out"
}
try {
  if ($Upload) {
    $bytes = [IO.File]::ReadAllBytes($Upload)
    $b64 = [Convert]::ToBase64String($bytes)
    [void](Invoke-Remote ": > $Remote.b64" 30)
    for ($i = 0; $i -lt $b64.Length; $i += 1000) {
      $r = Invoke-Remote "printf %s '$($b64.Substring($i, [Math]::Min(1000, $b64.Length - $i)))' >> $Remote.b64" 30
      if ($r.Code) { throw "chunk $i failed" }
    }
    $r = Invoke-Remote "base64 -d $Remote.b64 > $Remote && unlink $Remote.b64 && sha256sum $Remote" 30
    $want = (Get-FileHash $Upload).Hash.ToLower()
    if (-not $r.Out.StartsWith($want)) { throw "hash mismatch for $Remote" }
    "uploaded $Remote ($($bytes.Length) bytes, hash ok)"
  }
  if ($Cmd) { $r = Invoke-Remote $Cmd $Timeout; $r.Out; "rc=$($r.Code)" }
} finally { $p.Close() }
