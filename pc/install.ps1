# Sidedesk for Windows: installs what it needs, starts it, and makes it start with Windows.
# Run it from this folder:  powershell -ExecutionPolicy Bypass -File install.ps1
# To undo:                  powershell -ExecutionPolicy Bypass -File install.ps1 -Remove
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Sidedesk.lnk'

function Stop-Sidedesk {
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object { $_.CommandLine -match '-m sidedesk' } |
        ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }
}

if ($Remove) {
    Stop-Sidedesk
    if (Test-Path $link) { Remove-Item $link }
    Write-Host 'Sidedesk stopped and removed from start-up. Settings stay in %APPDATA%\Sidedesk (delete that folder too if you want).'
    exit
}

# Python 3.10 or newer, with pythonw.exe (the windowless one)
$py = $null
foreach ($c in @((Get-Command py -ErrorAction SilentlyContinue), (Get-Command python -ErrorAction SilentlyContinue))) {
    if (-not $c) { continue }
    try { $exe = & $c.Source -c "import sys; print(sys.executable) if sys.version_info >= (3, 10) else None" 2>$null } catch { continue }
    if ($exe -and (Test-Path $exe)) { $py = $exe.Trim(); break }
}
if (-not $py) {
    Write-Host 'Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH") and run this again.'
    exit 1
}
$pyw = Join-Path (Split-Path $py) 'pythonw.exe'

Write-Host "Using $py"
& $py -m pip install --user --quiet --disable-pip-version-check -r (Join-Path $here 'requirements.txt')

$w = New-Object -ComObject WScript.Shell
$l = $w.CreateShortcut($link)
$l.TargetPath = $pyw
$l.Arguments = '-m sidedesk --boot'
$l.WorkingDirectory = $here
$l.Description = 'Sidedesk'
$l.Save()

Stop-Sidedesk
# Started through WMI, as a fresh process: if this window belongs to a packaged app (some terminals, the Claude app...),
# a Sidedesk started from it would live in that app's private copy of AppData and close when the app updates.
Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = "`"$pyw`" -m sidedesk"; CurrentDirectory = $here} | Out-Null
Write-Host ''
Write-Host 'Sidedesk is running and will start with Windows.'
Write-Host 'Its icon is next to the Windows clock (it may be hidden under the ^ arrow). Right-click it for the menu.'
Write-Host 'If Windows asks whether to allow Python on private networks, say Allow: the tablet connects through it.'
Write-Host 'Now open the Sidedesk app on the tablet.'
