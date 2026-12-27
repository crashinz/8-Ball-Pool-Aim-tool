$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        & py -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required for building.' }
    }
    & $python -m pip install --disable-pip-version-check -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    # The existing headless OpenCV provides cv2; avoid installing a second,
    # conflicting OpenCV distribution through windows-capture's dependency.
    & $python -m pip install --disable-pip-version-check --no-deps -r requirements-capture.txt
    if ($LASTEXITCODE -ne 0) { throw 'Video capture dependency installation failed.' }
    & $python build_search_kernel.py
    if ($LASTEXITCODE -ne 0) { throw 'Candidate helper build failed.' }
    & $python -m PyInstaller --noconfirm --clean --windowed --onedir --name '8 Ball Pool Aim' --add-data 'search_kernel\ReferenceSearch.exe;search_kernel' --copy-metadata PyQt5 --copy-metadata PyQt5-Qt5 --copy-metadata PyQt5-sip --copy-metadata opencv-python-headless --copy-metadata numpy launcher.py
    if ($LASTEXITCODE -ne 0) { throw 'Windows app build failed.' }
    $bundle = Join-Path $PSScriptRoot 'dist\8 Ball Pool Aim'
    Copy-Item -LiteralPath LICENSE,'START HERE.txt' -Destination $bundle -Force
    Compress-Archive -LiteralPath $bundle -DestinationPath (Join-Path $PSScriptRoot 'dist\8-Ball-Pool-Aim-Windows.zip') -Force
    Write-Host 'Windows app and portable ZIP are ready in the dist folder.'
} catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
