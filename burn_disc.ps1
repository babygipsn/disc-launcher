<#
Burn a staged disc.id onto a blank disc as a finalized (Mastered) disc.

    .\burn_disc.ps1 FORTNITE
    .\burn_disc.ps1 FORTNITE -Yes      # skip the confirmation

Finalizes the disc (ForceMediaToBeClosed) so it is read-only with no open
write session - that is what makes it eject instantly. Burns at the slowest
speed the drive offers, which costs nothing for a payload this small.
#>
param(
    [Parameter(Mandatory = $true)][string]$Id,
    [switch]$Yes
)
$ErrorActionPreference = 'Stop'
$Id = $Id.Trim().ToUpper()

$base   = Join-Path $env:USERPROFILE 'DiscLauncher'
$src    = Join-Path (Join-Path $base 'to-burn') $Id
$marker = Join-Path $src 'disc.id'
$cfg    = Join-Path $base 'discs.json'

# ---- pre-flight -----------------------------------------------------------
if (-not (Test-Path $src))    { throw "No staged folder for '$Id' (looked in $src)" }
if (-not (Test-Path $marker)) { throw "No disc.id inside $src" }

$content = ([System.IO.File]::ReadAllText($marker)).Trim().ToUpper()
if ($content -ne $Id) { throw "disc.id contains '$content' but you asked for '$Id'" }

$known = (Get-Content $cfg -Raw | ConvertFrom-Json).discs.PSObject.Properties.Name
if ($known -notcontains $Id) {
    throw "'$Id' is not an entry in discs.json - it would burn an ID that launches nothing"
}

$master = New-Object -ComObject IMAPI2.MsftDiscMaster2
if ($master.Count -lt 1) { throw 'No optical recorder found' }
$rec = New-Object -ComObject IMAPI2.MsftDiscRecorder2
$rec.InitializeDiscRecorder($master.Item(0))

$fmt = New-Object -ComObject IMAPI2.MsftDiscFormat2Data
$fmt.Recorder   = $rec
$fmt.ClientName = 'DiscLauncher'
if (-not $fmt.IsCurrentMediaSupported($rec)) { throw 'No writable disc in the drive' }
if (-not $fmt.MediaHeuristicallyBlank) {
    throw 'That disc is not blank. On write-once media this cannot be undone, so refusing.'
}

Write-Host "Drive   : $($rec.VolumePathNames -join ',')"
Write-Host "Label   : $Id"
Write-Host "Payload : disc.id ($((Get-Item $marker).Length) bytes) = [$content]"

if (-not $Yes) {
    if ((Read-Host 'Type yes to burn') -ne 'yes') { Write-Host 'Nothing burned.'; exit 1 }
}

# ---- pause the watcher so the freshly burned disc does not auto-launch ----
$watchers = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
              Where-Object { $_.CommandLine -like '*disc_launcher.pyw*' })
foreach ($w in $watchers) {
    Write-Host "Pausing watcher (pid $($w.ProcessId))"
    Stop-Process -Id $w.ProcessId -Force
}

try {
    # ---- build the filesystem image --------------------------------------
    $fsi = New-Object -ComObject IMAPI2FS.MsftFileSystemImage
    $fsi.ChooseImageDefaults($rec)
    $fsi.VolumeName = $Id
    $fsi.Root.AddTree($src, $false)
    $image  = $fsi.CreateResultImage()
    $stream = $image.ImageStream

    # ---- slowest supported speed -----------------------------------------
    $speeds = @($fmt.SupportedWriteSpeeds)
    if ($speeds.Count -gt 0) {
        $slow = ($speeds | Measure-Object -Minimum).Minimum
        $fmt.SetWriteSpeed($slow, $false)
        Write-Host ("Speed   : {0} sectors/s (~{1:N1}x DVD)" -f $slow, ($slow / 676.0))
    }

    $fmt.ForceMediaToBeClosed = $true     # finalize -> read-only, instant eject
    Write-Host 'Burning...'
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $fmt.Write($stream)
    $sw.Stop()
    Write-Host ("Burn complete in {0:N0}s" -f $sw.Elapsed.TotalSeconds)

    # ---- verify before ejecting ------------------------------------------
    Start-Sleep -Seconds 4
    $letter = ($rec.VolumePathNames | Select-Object -First 1)
    $v = Get-Volume -DriveLetter $letter.Substring(0,1) -ErrorAction SilentlyContinue
    if ($v) { Write-Host "Label on disc : '$($v.FileSystemLabel)'" }
    $onDisc = Join-Path $letter 'disc.id'
    if (Test-Path $onDisc) {
        Write-Host "disc.id on disc: [$(([System.IO.File]::ReadAllText($onDisc)).Trim())]"
    } else {
        Write-Host 'disc.id not readable yet (disc may still be remounting)'
    }

    $esw = [Diagnostics.Stopwatch]::StartNew()
    $rec.EjectMedia()
    $esw.Stop()
    Write-Host ("Eject took {0:N1}s" -f $esw.Elapsed.TotalSeconds)
}
finally {
    if ($watchers.Count -gt 0) {
        $lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Disc Launcher.lnk'
        Start-Process -FilePath $lnk
        Write-Host 'Watcher restarted.'
    }
}
