$ErrorActionPreference = "Stop"
$env:PYTHONPATH = "src"
$dest = "dist/windows"
.venv/Scripts/python.exe -m PyInstaller --runtime-hook tools/preload-keyboard.py --noconfirm --onefile --windowed --name siftr --specpath .local --distpath $dest --workpath build/windows --paths src --collect-all winrt --collect-all pypdfium2 --collect-all pypdfium2_raw --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 tools/run-studio.py
if ($LASTEXITCODE) { throw "Packaging failed" }
New-Item -ItemType Directory -Force "$dest/examples" | Out-Null
Copy-Item examples/*.csv,examples/*.pdf,examples/*.py "$dest/examples"
Copy-Item README.md,LICENSE $dest
$check = Start-Process "$dest/siftr.exe" -ArgumentList "--check" -WindowStyle Hidden -PassThru -Wait
if ($check.ExitCode) { throw "Desktop check failed" }
Compress-Archive "$dest/siftr.exe","$dest/examples","$dest/README.md","$dest/LICENSE" dist/siftr-windows.zip -Force
