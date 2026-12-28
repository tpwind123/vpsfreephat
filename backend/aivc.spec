# pyinstaller aivc.spec --distpath ../desktop/src-tauri/resources --workpath build/pyi --noconfirm
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

datas = [
    ("aivc/assets", "aivc/assets"),
    ("aivc/data", "aivc/data"),
    ("aivc/migrations", "aivc/migrations"),
    *collect_data_files("faster_whisper"),
    *collect_data_files("alembic"),
    *copy_metadata("scenedetect"),
]
binaries = [*collect_dynamic_libs("ctranslate2"), *collect_dynamic_libs("onnxruntime")]
hidden = [
    *collect_submodules("aivc"),
    *collect_submodules("uvicorn"),
    *collect_submodules("alembic"),
    "sqlalchemy.dialects.sqlite",
    "logging.config",
]

a = Analysis(
    ["run_backend.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "torch", "transformers", "PIL", "IPython", "pytest", "piper", "tensorflow", "pandas", "scipy"],
)
pyz = PYZ(a.pure)
# console=True: cần stdout để báo cổng; vỏ Tauri mở với CREATE_NO_WINDOW nên không hiện cửa sổ đen.
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="aivc-backend", console=True, upx=False, icon="../desktop/src-tauri/icons/icon.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="backend", upx=False)
