# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['V1.6.py'],
    pathex=[],
    binaries=[],
    datas=[('icon.ico', '.'), ('fixfolder.ico', '.'), ('settings.ico', '.'), ('exit.ico', '.'), ('password.ico', '.'), ('complete.ico', '.'), ('background.png', '.'), ('arrow_enter.ico', '.'), ('说明.md', '.'), ('说明图', '说明图'), ('tutorial', 'tutorial'), ('文件夹图标\\ICO图标', '文件夹图标\\ICO图标')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='桌面课代表',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
