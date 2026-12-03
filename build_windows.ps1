$ErrorActionPreference = 'Stop'

# Use the directory containing this script, not the current terminal directory.
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $ProjectRoot

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$Step
    )

    Write-Host "`n[$Step] $Executable $($Arguments -join ' ')" -ForegroundColor Cyan
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE : $Executable $($Arguments -join ' ')"
    }
}

try {
    $requiredFiles = @(
        'main.py',
        'MarketingAnalytics.spec',
        'requirements-app.txt',
        '.env.example',
        'docker-compose.yml'
    )
    foreach ($relativePath in $requiredFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $relativePath))) {
            throw "Required project file was not found: $relativePath. Extract the complete project archive and run this script from its root folder."
        }
    }

    $BasePython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    $PythonLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue

    if (Test-Path -LiteralPath $BasePython) {
        $baseVersion = & $BasePython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
        if ($LASTEXITCODE -ne 0) {
            throw 'The existing .venv Python interpreter cannot be started.'
        }
        if ($baseVersion.Trim() -ne '3.11') {
            Write-Host "Existing .venv uses Python $($baseVersion.Trim()); the build environment must use Python 3.11." -ForegroundColor Yellow
            $BasePython = $null
        }
    }
    else {
        $BasePython = $null
    }

    if (-not $BasePython) {
        if (-not $PythonLauncher) {
            throw 'Python 3.11 was not found. Install Python 3.11 with the Python Launcher, or create .venv with Python 3.11 first.'
        }
        $BasePython = $PythonLauncher.Source
        $launcherVersion = & $BasePython -3.11 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
        if ($LASTEXITCODE -ne 0 -or $launcherVersion.Trim() -ne '3.11') {
            throw 'The Python Launcher is present, but Python 3.11 could not be found. Install Python 3.11 and retry.'
        }
        $CreateVenvArguments = @('-3.11', '-m', 'venv', (Join-Path $ProjectRoot '.venv-build'))
    }
    else {
        $CreateVenvArguments = @('-m', 'venv', (Join-Path $ProjectRoot '.venv-build'))
    }

    $BuildPython = Join-Path $ProjectRoot '.venv-build\Scripts\python.exe'
    if (Test-Path -LiteralPath $BuildPython) {
        $buildVersion = & $BuildPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
        if ($LASTEXITCODE -ne 0 -or $buildVersion.Trim() -ne '3.11') {
            Write-Host 'Removing an incompatible .venv-build environment...' -ForegroundColor Yellow
            Remove-Item -LiteralPath (Join-Path $ProjectRoot '.venv-build') -Recurse -Force
        }
    }

    if (-not (Test-Path -LiteralPath $BuildPython)) {
        Invoke-Checked -Executable $BasePython -Arguments $CreateVenvArguments -Step 'Creating Python 3.11 build environment'
    }

    Invoke-Checked -Executable $BuildPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip') -Step 'Updating pip'
    Invoke-Checked -Executable $BuildPython -Arguments @('-m', 'pip', 'install', '-r', (Join-Path $ProjectRoot 'requirements-app.txt')) -Step 'Installing application dependencies'
    Invoke-Checked -Executable $BuildPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pyinstaller>=6,<7') -Step 'Installing PyInstaller'

    foreach ($outputDirectory in @('build', 'dist')) {
        $outputPath = Join-Path $ProjectRoot $outputDirectory
        if (Test-Path -LiteralPath $outputPath) {
            Remove-Item -LiteralPath $outputPath -Recurse -Force
        }
    }

    Invoke-Checked -Executable $BuildPython -Arguments @('-m', 'PyInstaller', '--noconfirm', '--clean', (Join-Path $ProjectRoot 'MarketingAnalytics.spec')) -Step 'Building Windows application'

    $AppDirectory = Join-Path $ProjectRoot 'dist\MarketingAnalytics'
    $ExecutablePath = Join-Path $AppDirectory 'MarketingAnalytics.exe'
    if (-not (Test-Path -LiteralPath $ExecutablePath)) {
        throw "PyInstaller finished without the expected executable: $ExecutablePath"
    }

    $EnvTarget = Join-Path $AppDirectory '.env'
    if (-not (Test-Path -LiteralPath $EnvTarget)) {
        Copy-Item -LiteralPath (Join-Path $ProjectRoot '.env.example') -Destination $EnvTarget
    }
    New-Item -ItemType Directory -Force -Path (Join-Path $AppDirectory 'exports') | Out-Null

    $instructions = @(
        'Marketing Analytics Workstation - run instructions',
        '',
        '1. Keep the whole MarketingAnalytics folder together; do not copy only the EXE.',
        '2. Start PostgreSQL from the source project with: docker compose up -d',
        '3. Make sure PostgreSQL is available at localhost:5433.',
        '4. Start MarketingAnalytics.exe.',
        '5. If required, edit the .env file located next to MarketingAnalytics.exe.',
        '6. Exported reports are saved to the exports folder or to the path selected in the Save dialog.'
    )
    Set-Content -LiteralPath (Join-Path $AppDirectory 'RUN_INSTRUCTIONS.txt') -Value $instructions -Encoding UTF8

    Write-Host ''
    Write-Host 'BUILD SUCCEEDED' -ForegroundColor Green
    Write-Host "Executable: $ExecutablePath" -ForegroundColor Green
    Write-Host 'Copy the entire dist\MarketingAnalytics folder when distributing the application.' -ForegroundColor Green
    exit 0
}
catch {
    Write-Host ''
    Write-Host 'BUILD FAILED' -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host 'Scroll up and copy the first error message if you need help.' -ForegroundColor Yellow
    exit 1
}
