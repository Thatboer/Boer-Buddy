"""Fixed fallback for the Windows PowerShell WinRT projection."""
SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$propertyType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await-WinRT($operation, [Type]$resultType) {
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    if (-not $task.Wait(2500)) { throw 'WinRT request timed out' }
    return $task.Result
}
$mgr = Await-WinRT ($managerType::RequestAsync()) $managerType
$sessions = @($mgr.GetSessions())
$session = $null
if ($req.source) { $session = $sessions | Where-Object {$_.SourceAppUserModelId -eq $req.source} | Select-Object -First 1 }
if ($null -eq $session) { $session = $mgr.GetCurrentSession() }
if ($null -eq $session -and $sessions.Count -gt 0) {$session = $sessions[0]}
if ($req.command -eq 'source' -and $sessions.Count -gt 0) {
    $index = 0
    for ($i=0;$i -lt $sessions.Count;$i++) {if ($sessions[$i].SourceAppUserModelId -eq $session.SourceAppUserModelId) {$index = ($i+1) % $sessions.Count; break}}
    $session = $sessions[$index]
}
$out = @{media_ready=$true; backend='Windows media bridge'; playing=$false; track='Nothing playing'; artist='Start a song in your music app'; source=''; sources=$sessions.Count; result=''}
if ($null -ne $session) {
    $info = $session.GetPlaybackInfo()
    $out.playing = ($null -ne $info -and $info.PlaybackStatus.ToString() -eq 'Playing')
    $operation = $null
    switch ($req.command) {
        'toggle' {
            if ($null -ne $info -and -not $info.Controls.IsPlayPauseToggleEnabled) {
                if ($out.playing) {$operation = $session.TryPauseAsync()} else {$operation = $session.TryPlayAsync()}
            } else {$operation = $session.TryTogglePlayPauseAsync()}
        }
        'next' {$operation = $session.TrySkipNextAsync()}
        'previous' {$operation = $session.TrySkipPreviousAsync()}
    }
    if ($null -ne $operation) {
        try { if (Await-WinRT $operation ([bool])) {$out.result='Command accepted'} else {$out.result='Player declined this control'} }
        catch {$out.result='Control not confirmed'}
        Start-Sleep -Milliseconds 180
    }
    $props = Await-WinRT ($session.TryGetMediaPropertiesAsync()) $propertyType
    $info = $session.GetPlaybackInfo()
    $out.playing = ($null -ne $info -and $info.PlaybackStatus.ToString() -eq 'Playing')
    $out.track = if ($props.Title) {$props.Title} else {'Untitled media'}
    $out.artist = if ($props.Artist) {$props.Artist} elseif ($props.AlbumArtist) {$props.AlbumArtist} else {'Windows media'}
    $out.source = $session.SourceAppUserModelId
} elseif ($req.command) {$out.result = 'No active player'}
$out | ConvertTo-Json -Compress
'''
