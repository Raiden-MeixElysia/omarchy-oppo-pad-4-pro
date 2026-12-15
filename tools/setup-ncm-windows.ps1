# Run as Administrator on Windows to allow port 8088 and assign 192.168.77.10/24 to OPD2409 USB NCM adapter
$ErrorActionPreference = 'Stop'

# 1. Allow TCP 8088 inbound in Windows Firewall (private/public/domain)
if (-not (Get-NetFirewallRule -DisplayName 'Oppomarchy HTTP 8088' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName 'Oppomarchy HTTP 8088' -Direction Inbound -Protocol TCP -LocalPort 8088 -Profile Any -Action Allow | Out-Null
    Write-Output '[OK] Created Windows Firewall rule for TCP 8088'
} else {
    Write-Output '[OK] Windows Firewall rule for TCP 8088 already exists'
}

# 2. Wait up to 30s for OPPO Pad 4 Pro USB NCM adapter (MAC 02-00-00-77-00-01 or UsbNcm/NCM)
$nic = $null
for ($i = 1; $i -le 30; $i++) {
    $nic = Get-NetAdapter | Where-Object {
        $_.MacAddress -eq '02-00-00-77-00-01' -or
        ($_.InterfaceDescription -match 'NCM|USB Ethernet|RNDIS' -and $_.Status -eq 'Up')
    } | Select-Object -First 1
    if ($nic) { break }
    Start-Sleep -Seconds 1
}
if (-not $nic) {
    Write-Output 'ERROR: USB NCM adapter (MAC 02-00-00-77-00-01) not found yet! Current adapters:'
    Get-NetAdapter | Format-Table Name, InterfaceDescription, MacAddress, Status, ifIndex -AutoSize
    exit 1
}

Write-Output "[OK] Found USB NCM adapter: $($nic.Name) ($($nic.InterfaceDescription), MAC=$($nic.MacAddress), ifIndex=$($nic.ifIndex))"
# Remove any existing IPv4 addresses on this USB NCM interface and set 192.168.77.10/24
Get-NetIPAddress -InterfaceIndex $nic.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
Set-NetIPInterface -InterfaceIndex $nic.ifIndex -Dhcp Disabled -ErrorAction SilentlyContinue
New-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress 192.168.77.10 -PrefixLength 24 | Out-Null
Write-Output '[OK] Configured 192.168.77.10/24 on USB NCM adapter!'
Get-NetIPAddress -InterfaceIndex $nic.ifIndex -AddressFamily IPv4 | Format-Table InterfaceAlias, IPAddress, PrefixLength -AutoSize
