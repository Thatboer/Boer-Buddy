$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .\BOER-PC.exe)) { throw 'Keep this script next to BOER-PC.exe in the extracted Windows preview.' }
Write-Host 'PC IPv4 addresses:'
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } | Format-Table InterfaceAlias,IPAddress -AutoSize
$pc = Read-Host 'Your PC private IPv4 address'
$panel = Read-Host 'CrowPanel private IPv4 address (see its Wi-Fi page)'
$key = Read-Host 'Existing pairing key, or press Enter to generate a new one'
if (!$key) {
    $bytes = New-Object byte[] 16
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $key = -join ($bytes | ForEach-Object { $_.ToString('x2') })
}
if ($key -cnotmatch '^[0-9a-f]{32}$') { throw 'The pairing key must contain exactly 32 lowercase hexadecimal characters.' }
$env:BOER_PANEL_KEY = $key
$arguments = @('--bind', $pc, '--allow', $panel, '--port', '8765')
if ((Read-Host 'Allow push-to-talk through the PC microphone? (y/N)') -eq 'y') {
    $arguments += '--windows-voice'
}
if ((Read-Host 'Allow fixed Calculator, Notepad and OBS quick deck tiles? (y/N)') -eq 'y') {
    $arguments += '--deck-apps'
}
if ((Read-Host 'Connect the local LM Studio API at port 1234? (y/N)') -eq 'y') {
    $arguments += @('--boer-api', 'http://127.0.0.1:1234/v1')
}
Write-Host "CrowPanel Companion address: http://${pc}:8765"
Write-Host "Pairing key: $key"
Write-Host 'Use a trusted private LAN only. Keep this window open; Ctrl+C stops the link.'
try { & .\BOER-PC.exe @arguments } finally { Remove-Item Env:BOER_PANEL_KEY -ErrorAction SilentlyContinue }
