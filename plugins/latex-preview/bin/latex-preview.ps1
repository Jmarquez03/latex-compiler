# latex-preview launcher for PowerShell: find a usable Python (3.9+, not an
# MSYS/MinGW build) and run the plugin's CLI. Override with $env:LATEX_PREVIEW_PYTHON.
$ErrorActionPreference = 'Stop'
$entry = Join-Path $PSScriptRoot '..\scripts\run.py'
# No double quotes here: Windows PowerShell 5.1 strips them from native arguments.
$check = 'import sys,sysconfig;sys.exit(0 if sys.version_info>=(3,9) and not sysconfig.get_platform().startswith((''mingw'',''msys'')) else 1)'

function Test-Py([string[]]$cmd) {
    try {
        $exe = $cmd[0]; $rest = @($cmd | Select-Object -Skip 1)
        & $exe @rest -c $check *> $null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

$py = $null
if ($env:LATEX_PREVIEW_PYTHON -and (Test-Py @($env:LATEX_PREVIEW_PYTHON))) { $py = @($env:LATEX_PREVIEW_PYTHON) }
if (-not $py -and (Get-Command py -ErrorAction SilentlyContinue)) {
    foreach ($v in '3.14', '3.13', '3.12', '3.11', '3.10', '3.9') {
        if (Test-Py @('py', "-$v")) { $py = @('py', "-$v"); break }
    }
}
if (-not $py) {
    foreach ($c in 'python3', 'python') {
        if ((Get-Command $c -ErrorAction SilentlyContinue) -and (Test-Py @($c))) { $py = @($c); break }
    }
}
if (-not $py -and (Get-Command uv -ErrorAction SilentlyContinue)) {
    $found = (& uv python find '>=3.9' 2>$null)
    if ($found -and (Test-Py @($found))) { $py = @($found) }
}
if (-not $py) {
    [Console]::Error.WriteLine('error: latex-preview needs Python 3.9+ (python.org/Homebrew/distro build, not MSYS/MinGW).')
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        [Console]::Error.WriteLine("uv is installed; with the user's OK run: uv python install 3.12")
    }
    exit 3
}

$exe = $py[0]; $pre = @($py | Select-Object -Skip 1)
& $exe @pre -I $entry @args
exit $LASTEXITCODE
