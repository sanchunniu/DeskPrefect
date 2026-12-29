# -*- coding: utf-8 -*-
"""V1.6 设置改动的自动化验证脚本（临时文件，验证完可删除）。

运行：python 临时测试_V1.6.py
"""
import importlib.util
import inspect
import json
import hashlib
import os
import re
import shutil
import sys
import tempfile
import traceback
import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# 结果写入文件（避免把 Qt 的字体告警和测试结果混在一起）
REPORT_PATH = Path(__file__).resolve().parent / "临时测试_V1.6_结果.txt"
_report_lines = []


class _Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for stream in self.streams:
            try:
                stream.write(text)
            except Exception:
                pass

    def flush(self):
        for stream in self.streams:
            try:
                stream.flush()
            except Exception:
                pass


def _log(text):
    _report_lines.append(text)
    try:
        print(text)
    except UnicodeEncodeError:
        # 控制台是 GBK 时，▶ ▼ ✓ 这类字符打不出来；报告文件里仍然是完整的
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        try:
            print(text.encode(encoding, "replace").decode(encoding, "replace"))
        except Exception:
            pass
    REPORT_PATH.write_text("\n".join(_report_lines), encoding="utf-8")

SRC = Path(__file__).resolve().parent / "V1.6.py"

FAILURES = []
CHECKS = []


def check(name, condition, detail=""):
    CHECKS.append((name, bool(condition), detail))
    if not condition:
        FAILURES.append(f"{name} :: {detail}")
    _log(("  [OK]   " if condition else "  [FAIL] ") + name + (f"  ({detail})" if detail and not condition else ""))


def load_module(tmpdir):
    """把模块的配置文件与忽略文件重定向到临时目录后再导入。"""
    spec = importlib.util.spec_from_file_location("v15_under_test", SRC)
    module = importlib.util.module_from_spec(spec)
    sys.modules["v15_under_test"] = module
    spec.loader.exec_module(module)
    work = Path(tmpdir)
    module.APP_DIR = work
    module.CONFIG_PATH = work / "config.json"
    module.IGNORE_PATH = work / "ignore.txt"
    module.LEGACY_IGNORE_PATH = work / "忽略.txt"
    return module


def main():
    tmpdir = tempfile.mkdtemp(prefix="v15_test_")
    desktop = Path(tmpdir) / "Desktop"
    desktop.mkdir()
    m = load_module(tmpdir)
    _log(f"模块已加载，临时目录：{tmpdir}\n")

    # ---------- 1. 配置层 ----------
    _log("1) 配置层")
    cfg = m.load_config()
    check("默认科目顺序正确",
          [i["name"] for i in cfg["subjects"]] == m.SUBJECTS,
          str([i["name"] for i in cfg["subjects"]]))
    check("默认全部启用", all(i["enabled"] for i in cfg["subjects"]))
    check("默认路径为 D:\\<科目>", cfg["subject_paths"]["语文"] == "D:\\语文")
    check("默认密码未启用", m.password_enabled(cfg) is False)
    check("默认密码作用范围全开", all(cfg["password"]["scopes"].values()))

    # 旧版本 config.json 迁移（password_hash + tutorial_url）
    legacy = {
        "subject_paths": {"语文": "E:/语文", "数学": "E:/数学", "地理": "E:/地理"},
        "password_hash": m.hash_password("2580"),
        "autostart_enabled": True,
        "tutorial_url": "https://example.com/t",
        "check_autostart_on_start": False,
    }
    m.CONFIG_PATH.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
    cfg = m.load_config()
    check("旧配置迁移：科目来自 subject_paths",
          [i["name"] for i in cfg["subjects"]] == ["语文", "数学", "地理"],
          str([i["name"] for i in cfg["subjects"]]))
    check("旧配置迁移：路径保留并规范化", cfg["subject_paths"]["语文"] == "E:\\语文",
          cfg["subject_paths"]["语文"])
    check("旧配置迁移：默认密码视为未启用", m.password_enabled(cfg) is False)
    check("旧配置迁移：tutorial_url 进入 icon_settings",
          cfg["icon_settings"]["tutorial_url"] == "https://example.com/t")
    check("旧配置迁移：自启动开关保留",
          cfg["autostart_enabled"] is True and cfg["check_autostart_on_start"] is False)

    # 旧版本 + 自定义密码 -> 视为已启用
    legacy["password_hash"] = m.hash_password("abcd1234")
    m.CONFIG_PATH.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
    cfg = m.load_config()
    check("旧配置迁移：自定义密码视为已启用", m.password_enabled(cfg) is True)
    check("旧配置迁移：密码校验通过", m.verify_password("abcd1234") is True)

    # “清空图标”的标记要能存盘、读回来
    cfg = m.load_config()
    m.set_subject_icon_disabled(cfg, "语文", True)
    m.set_subject_folder_icon_disabled(cfg, "语文", True)
    m.save_config(cfg)
    _reloaded = m.load_config()
    check("清空标记能存盘读回（软件内）",
          m.subject_icon_disabled(_reloaded, "语文") is True
          and not m.subject_icon_disabled(_reloaded, "数学"),
          str(_reloaded["icon_settings"].get("icon_disabled")))
    check("清空标记能存盘读回（文件夹）",
          m.subject_folder_icon_disabled(_reloaded, "语文") is True
          and not m.subject_folder_icon_disabled(_reloaded, "数学"),
          str(_reloaded["icon_settings"].get("ico_disabled")))
    check("清空标记会阻止自动查找图标",
          m.find_subject_icon_file("语文", _reloaded) is None
          and m.find_subject_ico_file("语文", _reloaded) is None)
    # 重新指定图标要解除“清空”标记
    m.set_subject_override(_reloaded, "语文", str(m.CONFIG_PATH))
    m.set_subject_folder_icon_override(_reloaded, "语文", str(m.CONFIG_PATH))
    check("重新指定图标会解除清空标记",
          m.subject_icon_disabled(_reloaded, "语文") is False
          and m.subject_folder_icon_disabled(_reloaded, "语文") is False,
          f"{_reloaded['icon_settings'].get('icon_disabled')} / "
          f"{_reloaded['icon_settings'].get('ico_disabled')}")
    m.save_config(_reloaded)
    check("重新指定后存盘也不再有清空标记",
          m.subject_icon_disabled(m.load_config(), "语文") is False
          and m.subject_folder_icon_disabled(m.load_config(), "语文") is False,
          str(m.load_config()["icon_settings"].get("icon_disabled")))

    # 非法科目数据
    m.CONFIG_PATH.write_text(json.dumps({
        "subjects": [{"name": "语文"}, {"name": "语文"}, {"name": ""}, "数学",
                     {"name": "坏/名"}, 123, {"name": "英语", "enabled": False}],
        "subject_paths": {},
    }, ensure_ascii=False), encoding="utf-8")
    cfg = m.load_config()
    names = [i["name"] for i in cfg["subjects"]]
    check("非法科目被清洗且去重", names == ["语文", "数学", "坏名", "英语"], str(names))
    check("禁用状态被保留",
          [i["enabled"] for i in cfg["subjects"]] == [True, True, True, False])
    check("启用科目列表过滤禁用项", m.active_subjects(cfg) == ["语文", "数学", "坏名"])

    # 科目数量不设上限
    m.CONFIG_PATH.write_text(json.dumps({
        "subjects": [{"name": f"科目{i}"} for i in range(15)],
        "subject_paths": {},
    }, ensure_ascii=False), encoding="utf-8")
    cfg = m.load_config()
    check("科目数量不设上限（15 个全部保留）", len(cfg["subjects"]) == 15, str(len(cfg["subjects"])))
    check("每个科目都有路径条目",
          all(cfg["subject_paths"].get(f"科目{i}") for i in range(15)))

    # ---------- 2. 网格排布 ----------
    _log("\n2) 主界面网格排布：每行 5 个")
    expected = {
        1: [(1, 1)], 2: [(2, 1)], 3: [(3, 1)], 4: [(4, 1)], 5: [(5, 1)],
        6: [(5, 1), (1, 1)], 7: [(5, 1), (2, 1)], 9: [(5, 1), (4, 1)],
        10: [(5, 1), (5, 1)], 11: [(5, 1), (5, 1), (1, 1)],
        12: [(5, 1), (5, 1), (2, 1)], 17: [(5, 1), (5, 1), (5, 1), (2, 1)],
        25: [(5, 1), (5, 1), (5, 1), (5, 1), (5, 1)],
        26: [(5, 1), (5, 1), (5, 1), (5, 1), (5, 1), (1, 1)],
    }
    for count, plan in expected.items():
        got = m.grid_layout_for(count)
        slots = sum(c * r for c, r in got)
        check(f"{count} 个科目 -> {plan}", got == plan and slots == count, f"得到 {got}")
    check("每行最多 5 个",
          all(per_row <= 5 for count in range(1, 60)
              for per_row, _rows in m.grid_layout_for(count)))
    check("行数按每行 5 个算",
          [m.subject_grid_rows(n) for n in (1, 5, 6, 10, 11, 20, 21)] == [1, 1, 2, 2, 3, 4, 5],
          str([m.subject_grid_rows(n) for n in (1, 5, 6, 10, 11, 20, 21)]))

    # ---------- 3. 即时保存 / 科目增删改 ----------
    _log("\n3) 科目增删改与即时保存（纯逻辑）")
    m.CONFIG_PATH.unlink(missing_ok=True)
    cfg = m.load_config()
    m.save_config(cfg)

    # 默认已有 10 个（达到上限），先删掉一个再添加
    cfg["subjects"] = [i for i in cfg["subjects"] if i["name"] != "其他"]
    cfg["subject_paths"].pop("其他", None)
    cfg["subjects"].append({"name": "信息", "enabled": True})
    cfg["subject_paths"]["信息"] = "D:\\信息"
    m.commit_config(cfg)
    check("删除后添加科目立即写入文件",
          "信息" in [i["name"] for i in m.load_config()["subjects"]])
    check("被删除的科目不再出现",
          "其他" not in [i["name"] for i in m.load_config()["subjects"]])
    check("添加科目后路径写入文件",
          m.load_config()["subject_paths"]["信息"] == "D:\\信息")
    check("此时仍是 10 个科目", len(m.load_config()["subjects"]) == 10)

    # 科目数量不限：再加一个也不会被砍掉
    extra = m.load_config()
    extra["subjects"].append({"name": "溢出科目", "enabled": True})
    extra["subject_paths"]["溢出科目"] = "D:\\溢出科目"
    m.save_config(extra)
    grown = m.load_config()
    check("再加科目不会被截断（11 个）",
          len(grown["subjects"]) == 11 and "溢出科目" in [i["name"] for i in grown["subjects"]],
          str(len(grown["subjects"])))

    for item in cfg["subjects"]:
        if item["name"] == "信息":
            item["name"] = "信息技术"
            break
    cfg["subject_paths"]["信息技术"] = cfg["subject_paths"].pop("信息")
    m.commit_config(cfg)
    reloaded = m.load_config()
    check("改名后名称同步", "信息技术" in [i["name"] for i in reloaded["subjects"]])
    check("改名后路径同步（旧键移除）",
          reloaded["subject_paths"].get("信息技术") == "D:\\信息" and "信息" not in reloaded["subject_paths"])

    cfg["subjects"] = [i for i in cfg["subjects"] if i["name"] != "信息技术"]
    cfg["subject_paths"].pop("信息技术", None)
    m.commit_config(cfg)
    reloaded = m.load_config()
    check("删除科目后从配置移除",
          "信息技术" not in [i["name"] for i in reloaded["subjects"]])

    # 禁用科目
    for item in cfg["subjects"]:
        if item["name"] == "化学":
            item["enabled"] = False
    m.commit_config(cfg)
    reloaded = m.load_config()
    check("禁用科目后仍保留在列表",
          "化学" in [i["name"] for i in reloaded["subjects"]])
    check("禁用科目不出现在启用列表",
          "化学" not in m.active_subjects(reloaded))
    check("禁用科目路径仍保留",
          reloaded["subject_paths"].get("化学") == "D:\\化学", str(reloaded["subject_paths"].get("化学")))

    m.CONFIG_PATH.unlink(missing_ok=True)

    # ---------- 4. 图标查找 ----------
    _log("\n4) 图标设置与查找")
    # 模拟安装目录里的 foldericons
    (Path(tmpdir) / "foldericons").mkdir(exist_ok=True)
    (Path(tmpdir) / "foldericons" / "语文.png").write_bytes(b"x")
    cfg = m.load_config()
    default_png = m.find_bundled_icon_dir()["png"]
    default_ico = m.find_bundled_icon_dir()["ico"]
    check("默认图标目录名为 foldericons",
          default_png.name == "foldericons" and default_png.is_dir(),
          str(default_png))
    check("默认图标目录就是配置里的目录",
          cfg["icon_settings"]["png_dir"] == str(default_png)
          and cfg["icon_settings"]["ico_dir"] == r"D:\foldericons",
          str(cfg["icon_settings"]))
    check("默认教程链接为 B 站主页",
          cfg["icon_settings"]["tutorial_url"] == m.TUTORIAL_URL)

    custom = Path(tmpdir) / "myicons"
    custom.mkdir()
    (custom / "语文.png").write_bytes(b"x")
    # 子目录里的图标不应被扫描到
    sub = custom / "必修一ICO图标"
    sub.mkdir()
    (sub / "地理.ico").write_bytes(b"x")
    (custom / "地理.png").write_bytes(b"x")
    cfg["icon_settings"]["png_dir"] = str(custom)
    cfg["icon_settings"]["ico_dir"] = str(custom)
    # 换图标目录时程序会把“指向旧目录的单科图标”清掉（_drop_overrides_inside），
    # 这里直接改配置，手动做同样的事，模拟用户改目录后的结果
    cfg["icon_settings"]["overrides"] = {}
    m.save_config(cfg)
    found = m.find_subject_icon_file("语文")
    check("自定义图标目录优先", found == custom / "语文.png", str(found))
    check("png 与 ico 同时存在时优先 png",
          m.find_subject_icon_file("地理").suffix == ".png")
    check("不扫描子文件夹",
          m.find_subject_icon_file("地理") == custom / "地理.png"
          and m.find_subject_icon_file("地理") != sub / "地理.ico",
          str(m.find_subject_icon_file("地理")))
    check("只存在于子目录的图标不会被读到",
          m.find_subject_icon_file("历史") is None
          or m.find_subject_icon_file("历史").parent == custom,
          str(m.find_subject_icon_file("历史")))
    check("未知科目返回 None", m.find_subject_icon_file("不存在的科目") is None)
    dirs = m.resolve_icon_search_dirs()
    check("搜索目录含自定义目录", custom in dirs)
    check("文件夹图标不会拿 png 顶替（资源管理器只认 .ico）",
          m.find_subject_ico_file("语文") is None,
          str(m.find_subject_ico_file("语文")))
    # 科目同时有 png 和 ico 时，文件夹图标取 ico
    (custom / "数学.ico").write_bytes(b"x")
    (custom / "数学.png").write_bytes(b"x")
    check("有 ico 时文件夹图标取 ico",
          m.find_subject_ico_file("数学") == custom / "数学.ico",
          str(m.find_subject_ico_file("数学")))

    # 真实打包目录 foldericons 里的图标能被读到
    real_dir = Path(__file__).resolve().parent / "foldericons"
    if real_dir.is_dir():
        real_cfg = m.load_config()
        real_cfg["icon_settings"]["png_dir"] = str(real_dir)
        real_cfg["icon_settings"]["ico_dir"] = str(real_dir)
        m.save_config(real_cfg)
        for subject, suffix in (("语文", ".png"), ("数学", ".png"), ("其他", ".ico")):
            icon = m.find_subject_icon_file(subject)
            check(f"foldericons/{subject}{suffix} 能被读到",
                  icon is not None and icon.parent == real_dir,
                  str(icon))

    # ---------- 4b. desktop.ini 写入 ----------
    _log("\n4b) 学科文件夹图标（desktop.ini）")
    check("默认 ico_dir 是 D:\\foldericons（资源管理器图标）",
          m.default_icon_settings()["ico_dir"] == r"D:\foldericons",
          m.default_icon_settings()["ico_dir"])
    check("软件内图标目录默认在程序自带目录",
          m.default_icon_settings()["png_dir"] == str(default_png),
          m.default_icon_settings()["png_dir"])
    # 旧配置里 ico_dir 指向程序自带目录时，自动迁移成 D:\foldericons
    legacy_icons = {"icon_settings": {"png_dir": str(m.APP_DIR / "foldericons"),
                                      "ico_dir": str(m.APP_DIR / "foldericons")}}
    m.CONFIG_PATH.write_text(json.dumps(legacy_icons, ensure_ascii=False), encoding="utf-8")
    migrated_icons = m.load_config()["icon_settings"]
    check("旧的 ico_dir 自动迁移为 D:\\foldericons",
          migrated_icons["ico_dir"] == r"D:\foldericons", migrated_icons["ico_dir"])
    check("迁移时不动 png_dir（软件内图标目录）",
          migrated_icons["png_dir"] == str(m.APP_DIR / "foldericons"), migrated_icons["png_dir"])
    # 用户自己设过的路径要保留
    m.CONFIG_PATH.write_text(json.dumps(
        {"icon_settings": {"png_dir": r"E:\myicons", "ico_dir": r"F:\myfoldericons"}},
        ensure_ascii=False), encoding="utf-8")
    kept_icons = m.load_config()["icon_settings"]
    check("用户设置过的 ico_dir 不会被覆盖",
          kept_icons["ico_dir"] == r"F:\myfoldericons", kept_icons["ico_dir"])
    m.CONFIG_PATH.unlink(missing_ok=True)

    folders = Path(tmpdir) / "科目文件夹"
    folders.mkdir()
    cfg = m.load_config()
    cfg["subject_paths"] = {name: str(folders / name) for name in m.SUBJECTS}
    cfg["icon_settings"]["png_dir"] = str(custom)
    cfg["icon_settings"]["ico_dir"] = str(custom)
    m.save_config(cfg)
    # 文件夹图标只认 .ico：给两个科目各放一个 ico（语文之前只有 png）
    (custom / "语文.ico").write_bytes(b"x")
    (custom / "地理.ico").write_bytes(b"x")
    (folders / "语文").mkdir()
    (folders / "地理").mkdir()
    done, skipped = m.apply_subject_folder_icons(m.load_config(), only_subjects=["语文", "地理", "没有图标"])
    check("存在文件夹且有图标时写入成功", done == 2, f"done={done} skipped={skipped}")
    check("不存在的科目文件夹被跳过", skipped == 1, f"skipped={skipped}")
    ini = folders / "语文" / "desktop.ini"
    check("desktop.ini 已生成", ini.is_file())
    raw = ini.read_bytes()
    check("desktop.ini 为 UTF-16 LE 带 BOM",
          raw[:2] in (b"\xff\xfe", b"\xfe\xff"), raw[:4].hex())
    text = ini.read_text(encoding="utf-16")
    check("desktop.ini 含 IconResource 指向 ico 图标",
          "IconResource=" in text and "语文.ico" in text, text.replace("\r\n", " | "))
    attrs = ini.stat().st_file_attributes
    check("desktop.ini 是隐藏 + 系统属性",
          bool(attrs & m.FILE_ATTRIBUTE_HIDDEN) and bool(attrs & m.FILE_ATTRIBUTE_SYSTEM),
          hex(attrs))
    check("科目文件夹被标记为系统文件夹",
          bool((folders / "语文").stat().st_file_attributes & m.FILE_ATTRIBUTE_SYSTEM))
    (folders / "没有图标").mkdir()
    m.apply_subject_folder_icons(m.load_config(), only_subjects=["没有图标"])
    check("找不到图标时不写 desktop.ini",
          not (folders / "没有图标" / "desktop.ini").exists())

    # 改图标目录后要能把已有 desktop.ini 改成新路径（带系统属性也要能改写）
    icons_b = Path(tmpdir) / "iconsB"
    icons_b.mkdir()
    (icons_b / "语文.ico").write_bytes(b"x")
    cfg = m.load_config()
    cfg["icon_settings"]["ico_dir"] = str(icons_b)
    m.save_config(cfg)
    again = m.apply_subject_folder_icons(m.load_config(), only_subjects=["语文"])
    text_b = ini.read_text(encoding="utf-16")
    check("已存在的 desktop.ini 可以被再次改写", again[0] == 1, str(again))
    check("改写后指向新的图标目录",
          "iconsB" in text_b and "语文.ico" in text_b,
          [l for l in text_b.splitlines() if l.startswith("IconResource")])
    check("改写后仍是隐藏 + 系统属性",
          bool(ini.stat().st_file_attributes & m.FILE_ATTRIBUTE_SYSTEM))

    # ---------- 4c. 图标目录存盘后也要改写 desktop.ini ----------
    _log("\n4c) 图标目录存盘后也要改写 desktop.ini")
    from PyQt5.QtWidgets import QApplication as _QApp
    _app = _QApp.instance() or _QApp([])
    icons_manual = Path(tmpdir) / "手动输入图标"
    icons_manual.mkdir()
    (icons_manual / "语文.ico").write_bytes(b"x")
    manual_win = m.SettingsWindow(monitor=None)
    if ini.exists():
        os.remove(ini)
    # 现在目录不再有输入框，直接走“快速设置”的收尾路径
    manual_win.config = m.load_config()
    manual_win.config["icon_settings"]["ico_dir"] = str(icons_manual)
    manual_win.persist()
    manual_win.finish_folder_icons(icon_dir=str(icons_manual))
    check("图标目录存盘后 config 立即更新",
          m.load_config()["icon_settings"]["ico_dir"] == str(icons_manual),
          m.load_config()["icon_settings"]["ico_dir"])
    check("图标目录存盘后 desktop.ini 也改了",
          ini.is_file() and "手动输入图标" in ini.read_text(encoding="utf-16"),
          ini.read_text(encoding="utf-16").splitlines()[1] if ini.is_file() else "没有 desktop.ini")
    # 尾部空格和反斜杠也要能处理
    os.remove(ini)
    manual_win.finish_folder_icons(icon_dir=f"  {icons_manual}\\  ")
    check("带空格/反斜杠的路径被规范化",
          m.load_config()["icon_settings"]["ico_dir"] == str(icons_manual),
          m.load_config()["icon_settings"]["ico_dir"])
    check("带空格/反斜杠也能改写 desktop.ini",
          ini.is_file() and "手动输入图标" in ini.read_text(encoding="utf-16"))
    # 状态提示要说清楚用的是哪个图标目录
    real_dir = Path(tmpdir) / "图标目录提示"
    real_dir.mkdir()
    (real_dir / "语文.ico").write_bytes(b"x")
    (real_dir / "地理.ico").write_bytes(b"x")
    manual_win.finish_folder_icons(icon_dir=str(real_dir))
    status = manual_win.status_label.text()
    check("状态提示里带上了使用的图标目录名",
          real_dir.name in status and "已按" in status, status)
    manual_win.close()
    manual_win.deleteLater()
    _app.processEvents()
    # ---------- 5. GUI：设置窗口 ----------
    _log("\n5) GUI：设置窗口标签页与科目管理")
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QFileDialog,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPushButton,
        QWidget,
    )
    app = QApplication.instance() or QApplication([])

    # 测试期间不弹出阻塞式提示框（记录调用即可）
    info_calls = []
    original_information = QMessageBox.information
    original_warning = QMessageBox.warning
    QMessageBox.information = staticmethod(
        lambda *a, **k: (info_calls.append(a[1] if len(a) > 1 else ""), QMessageBox.Ok)[1]
    )
    QMessageBox.warning = staticmethod(
        lambda *a, **k: (info_calls.append(a[1] if len(a) > 1 else ""), QMessageBox.Ok)[1]
    )

    m.CONFIG_PATH.unlink(missing_ok=True)
    win = m.SettingsWindow(monitor=None)

    def buttons_all(window):
        return [b.text() for b in window.findChildren(QPushButton)]

    titles = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    check("标签页齐全且顺序正确",
          titles == ["基本", "文件夹位置", "图标", "科目", "其他", "关于软件"], str(titles))
    check("关于软件是标签页而非独立窗口", isinstance(win.tabs.widget(5), m.AboutTab))
    check("科目表格默认 10 行", win.subject_table.rowCount() == 10, str(win.subject_table.rowCount()))
    check("文件夹位置默认 10 行", len(win.path_rows) == 10, str(len(win.path_rows)))
    check("没有“保存设置”按钮（改动即时保存）",
          not any(
              btn.text() == "保存设置"
              for btn in win.findChildren(__import__("PyQt5.QtWidgets", fromlist=["QPushButton"]).QPushButton)
          ))
    check("密码默认关闭", win.password_checkbox.isChecked() is False)
    check("密码作用范围默认全选且禁用交互",
          all(b.isChecked() for b in win.scope_boxes.values()) and win.scope_box.isEnabled() is False)

    # 改文件夹路径 -> 立即保存
    m.CONFIG_PATH.unlink(missing_ok=True)
    win.path_rows[0]["edit"].setText("E:\\语文新")
    win.on_path_edited("语文", win.path_rows[0]["edit"])
    check("路径修改立即写入 config.json",
          m.load_config()["subject_paths"]["语文"] == "E:\\语文新",
          str(m.load_config()["subject_paths"]["语文"]))
    check("路径自动规范化为反斜杠", "\\" in m.load_config()["subject_paths"]["语文"])

    # 禁用科目
    first_row = win.subject_rows[1]
    first_row["checkbox"].setChecked(False)
    saved = m.load_config()
    disabled = [i["name"] for i in saved["subjects"] if not i["enabled"]]
    check("取消勾选立即保存为禁用", disabled == ["数学"], str(disabled))
    check("禁用的科目仍在列表里", len(saved["subjects"]) == 10, str(len(saved["subjects"])))
    win.refresh_subject_views()  # 真实使用中由事件循环自动完成重建
    check("计数标签显示启用数", "已启用 9" in win.subject_count_label.text(), win.subject_count_label.text())
    check("禁用的科目路径仍保留", saved["subject_paths"].get("数学") == "D:\\数学")
    # 重新启用
    first_row["checkbox"].setChecked(True)
    check("重新启用后恢复", "数学" in m.active_subjects(m.load_config()))
    win.refresh_subject_views()  # 丢弃重建前的旧控件引用，模拟事件循环完成刷新

    # 至少保留一个启用科目
    for row in list(win.subject_rows):
        if row["name"] != "语文":
            row["checkbox"].setChecked(False)
    check("禁用后仅剩一个启用科目",
          m.active_subjects(m.load_config()) == ["语文"], str(m.active_subjects(m.load_config())))
    win.refresh_subject_views()  # 同上：重建后最后一个启用科目的勾选框会被保护
    last_checkbox = win.subject_rows[0]["checkbox"]
    check("最后一个启用科目的勾选框被保护", last_checkbox.isEnabled() is False)
    last_checkbox.setChecked(False)  # 试图禁用最后一个
    check("最后一个启用科目无法被禁用", last_checkbox.isChecked() is True)
    check("最后一个科目仍在启用列表", m.active_subjects(m.load_config()) == ["语文"])
    app.processEvents()  # 处理延后的提示
    info_calls.clear()

    # 上移 / 下移
    before = [i["name"] for i in win.subjects()]
    win.move_subject(before[1], -1)
    after = [i["name"] for i in win.subjects()]
    check("上移改变顺序", after[0] == before[1] and after[1] == before[0], f"{before[:3]} -> {after[:3]}")
    check("顺序变化立即持久化",
          [i["name"] for i in m.load_config()["subjects"]][0] == before[1])
    win.move_subject(after[0], 1)
    check("下移恢复顺序", [i["name"] for i in win.subjects()] == before)

    # 删除科目（直接调用内部逻辑，跳过确认框）
    names_before = [i["name"] for i in win.subjects()]
    target = names_before[-1]
    win.config["subjects"] = [i for i in win.subjects() if i["name"] != target]
    win.config["subject_paths"].pop(target, None)
    win.persist()
    win.refresh_subject_views()
    check("删除科目后表格行数减少", win.subject_table.rowCount() == 9, str(win.subject_table.rowCount()))
    check("删除科目后文件夹位置同步", len(win.path_rows) == 9, str(len(win.path_rows)))
    check("删除科目写盘生效", target not in [i["name"] for i in m.load_config()["subjects"]])

    # 改名（模拟内部逻辑）
    win.config["subjects"][0]["name"] = "语文2"
    win.config["subject_paths"]["语文2"] = win.config["subject_paths"].pop("语文", "D:\\语文")
    win.persist()
    win.refresh_subject_views()
    saved = m.load_config()
    check("改名后配置生效", [i["name"] for i in saved["subjects"]][0] == "语文2")
    check("改名后路径键同步",
          "语文2" in saved["subject_paths"] and "语文" not in saved["subject_paths"])
    check("改名后文件夹位置标签同步", win.path_rows[0]["name"] == "语文2")

    # 密码作用范围即时保存
    win.scope_boxes["exit"].setChecked(False)
    saved = m.load_config()
    check("密码作用范围即时保存", saved["password"]["scopes"]["exit"] is False)

    # 图标页：不再有目录输入框，改为三块可收起的内容
    check("图标页不再有目录输入框",
          not getattr(win, "icon_rows", {}), str(getattr(win, "icon_rows", {})))
    icon_tab_labels = [w.text() for w in win.tabs.widget(2).findChildren(QLabel)]
    check("图标页不再把“软件内文件夹图标”当输入框标签用",
          "软件内文件夹图标" not in icon_tab_labels, str(icon_tab_labels))
    check("图标页保留 ico 提示与界面图标说明",
          any("请将各科目的 ico 图标放在文件夹中" in t for t in icon_tab_labels)
          and any("这里设置每个科目在软件界面里显示的图标" in t for t in icon_tab_labels),
          str([t for t in icon_tab_labels if "图标" in t][:4]))
    check("ico 提示里不再出现括号说明",
          all("（" not in t for t in icon_tab_labels if "请将各科目的 ico 图标" in t),
          str([t for t in icon_tab_labels if "请将各科目的 ico 图标" in t]))
    # 三个可收起区块：文件夹 / 软件内 / 教程
    check("图标页有三块可收起内容",
          set(win.icon_sections) == {"folder", "app", "tutorial"},
          str(sorted(win.icon_sections)))
    check("三块默认都是收起状态",
          all(not s.is_expanded() and not s.body.isVisible()
              for s in win.icon_sections.values()),
          str({k: s.is_expanded() for k, s in win.icon_sections.items()}))
    check("收起时小三角是向右的",
          all(s.toggle_btn.text() == "▶" for s in win.icon_sections.values()),
          str([s.toggle_btn.text() for s in win.icon_sections.values()]))
    win.icon_sections["folder"].toggle()
    check("点小三角可以展开",
          win.icon_sections["folder"].is_expanded()
          and win.icon_sections["folder"].toggle_btn.text() == "▼",
          win.icon_sections["folder"].toggle_btn.text())
    win.icon_sections["folder"].toggle()
    check("再点一次又收起",
          not win.icon_sections["folder"].is_expanded()
          and win.icon_sections["folder"].toggle_btn.text() == "▶",
          win.icon_sections["folder"].toggle_btn.text())
    tutorial_section = win.icon_sections["tutorial"]
    tutorial_section.set_expanded(True)
    check("展开教程区能看到教程按钮",
          any(b.text() == "替换图标教程"
              for b in tutorial_section.body.findChildren(QPushButton)),
          str([b.text() for b in tutorial_section.body.findChildren(QPushButton)]))
    tutorial_section.set_expanded(False)
    # 每科一行：浏览 + 清空（×）
    def _row_buttons(layout):
        found = []
        for i in range(layout.count()):
            widget = layout.itemAt(i).widget()
            if widget is not None:
                found.extend(b.text() for b in widget.findChildren(QPushButton))
        return found

    icon_row_buttons = _row_buttons(win.app_icons_layout) + _row_buttons(win.folder_icons_layout)
    check("每科图标行有“浏览”和“×”，没有“清除”",
          icon_row_buttons and set(icon_row_buttons) == {"浏览", "×"},
          str(sorted(set(icon_row_buttons))))
    check("每科正好一个“×”按钮",
          icon_row_buttons.count("×") == len(win.subjects()) * 2,
          str(icon_row_buttons.count("×")))

    # 两块图标都按科目逐行列出，并且各自上方都有“快速设置”
    check("文件夹图标区按科目逐行列出",
          len(win.folder_icon_overrides) == len(win.subjects())
          and win.folder_icons_layout.count() == len(win.subjects()),
          f"{len(win.folder_icon_overrides)}/{win.folder_icons_layout.count()}")
    check("两块图标各自有“快速设置”按钮",
          win.quick_folder_icons_btn.text() == "快速设置"
          and win.quick_app_icons_btn.text() == "快速设置",
          f"{win.quick_folder_icons_btn.text()} / {win.quick_app_icons_btn.text()}")
    check("两个“快速设置”按钮和“快速修改”同样醒目",
          all(b.minimumHeight() >= 34 and b.minimumWidth() >= 140
              for b in (win.quick_folder_icons_btn, win.quick_app_icons_btn)),
          f"{win.quick_folder_icons_btn.minimumWidth()}x{win.quick_folder_icons_btn.minimumHeight()}")
    # 展开后两块的“快速设置”都在各自科目列表上方
    win.resize(760, 900)
    win.icon_sections["folder"].set_expanded(True)
    win.icon_sections["app"].set_expanded(True)
    app.processEvents()
    win.quick_folder_icons_btn.ensurePolished()
    win.quick_app_icons_btn.ensurePolished()
    _folder_row = win.folder_icons_layout.itemAt(0).widget()
    _app_row = win.app_icons_layout.itemAt(0).widget()
    _folder_btn_y = win.quick_folder_icons_btn.mapTo(
        win.icon_sections["folder"].body, win.quick_folder_icons_btn.rect().topLeft()).y()
    _app_btn_y = win.quick_app_icons_btn.mapTo(
        win.icon_sections["app"].body, win.quick_app_icons_btn.rect().topLeft()).y()
    _folder_row_y = _folder_row.mapTo(
        win.icon_sections["folder"].body, _folder_row.rect().topLeft()).y()
    _app_row_y = _app_row.mapTo(win.icon_sections["app"].body, _app_row.rect().topLeft()).y()
    check("文件夹图标区的“快速设置”在科目列表上方",
          _folder_btn_y < _folder_row_y, f"btn={_folder_btn_y} row={_folder_row_y}")
    check("软件内图标区的“快速设置”在科目列表上方",
          _app_btn_y < _app_row_y, f"btn={_app_btn_y} row={_app_row_y}")
    win.icon_sections["folder"].set_expanded(False)
    win.icon_sections["app"].set_expanded(False)
    check("图标页一共两个“快速设置”按钮",
          [b.text() for b in win.tabs.widget(2).findChildren(QPushButton)].count("快速设置") == 2,
          str([b.text() for b in win.tabs.widget(2).findChildren(QPushButton)].count("快速设置")))

    # 标签页名称（上面已校验一次，这里只保留一条）

    # 文件夹位置页只留浏览，没有“打开”
    folder_buttons = [b.text() for b in win.folders_box.findChildren(QPushButton)]
    check("文件夹位置只留“浏览”按钮",
          folder_buttons and set(folder_buttons) == {"浏览"}, str(sorted(set(folder_buttons))))
    check("文件夹位置不再有“打开”按钮", "打开" not in folder_buttons)

    # 图标页：每个科目一个图标路径
    check("图标页每个科目都有图标路径输入框",
          len(getattr(win, "icon_overrides", {})) == len(win.subjects()),
          str(len(getattr(win, "icon_overrides", {}))))

    # 科目表列与按钮
    headers = [win.subject_table.horizontalHeaderItem(i).text() for i in range(5)]
    check("科目表表头没有“修改名字”“删除”字样",
          headers == ["启用", "科目名称", "", "排序", ""], str(headers))
    check("操作列按钮宽度足够",
          win.subject_table.columnWidth(2) >= 100 and win.subject_table.columnWidth(4) >= 90,
          f"{win.subject_table.columnWidth(2)}, {win.subject_table.columnWidth(4)}")
    row_buttons = [b.text() for b in win.subject_table.findChildren(QPushButton)]
    check("按钮文字为“修改名称”", "修改名称" in row_buttons and "修改名字" not in row_buttons,
          str(sorted(set(row_buttons))))
    check("修改名称按钮不会被截断",
          win.subject_table.columnWidth(2) >= 112, str(win.subject_table.columnWidth(2)))

    # 显眼按钮
    check("快速修改按钮更大更醒目",
          win.quick_btn.minimumHeight() >= 34 and win.quick_btn.minimumWidth() >= 140,
          f"{win.quick_btn.minimumWidth()}x{win.quick_btn.minimumHeight()}")
    tutorial_buttons = [b for b in win.findChildren(QPushButton) if b.text() == "替换图标教程"]
    check("替换图标教程按钮更大更醒目",
          tutorial_buttons and tutorial_buttons[0].minimumHeight() >= 34
          and tutorial_buttons[0].minimumWidth() >= 160,
          str(tutorial_buttons[0].minimumWidth()) if tutorial_buttons else "无")

    # 图标设置简化
    check("图标设置里没有“打开文件夹”按钮", "打开文件夹" not in buttons_all(win))
    check("图标设置里的浏览按钮不带省略号", "浏览…" not in buttons_all(win))

    # 所有“恢复默认”按钮已移除，其他设置里有“恢复默认设置”
    reset_like = [t for t in buttons_all(win) if t.startswith("恢复默认") and t != "恢复默认设置"]
    check("所有单独的“恢复默认”按钮都已删除", not reset_like, str(reset_like))
    check("其他设置里有“恢复默认设置”", "恢复默认设置" in buttons_all(win))

    # 主界面每个科目有细线边框
    cell_cfg = {"icon_settings": dict(m.load_config()["icon_settings"])}
    probe = m.SubjectSelector(str(desktop / "probe.txt"), m.BackgroundWindow(), None)
    probe.show()
    app.processEvents()
    cell_widget = probe.subject_widgets[0]
    cell_style = cell_widget.styleSheet().replace(" ", "")
    check("主界面科目格子用了细线边框",
          "border:1pxsolid" in cell_style and "subjectCell" in cell_style, cell_widget.styleSheet())
    check("图标尺寸调回旧版本大小（180）", m.SUBJECT_ICON_SIZE == 180, str(m.SUBJECT_ICON_SIZE))
    probe.close()
    probe.deleteLater()
    app.processEvents()

    # 图标页：每个科目都能单独设置图标路径
    # 用一份干净的配置重新开始
    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())
    win.config = m.load_config()
    win.refresh_subject_views()
    base_name = win.path_rows[0]["name"]
    base_path = win.config["subject_paths"][base_name]
    custom_icon = Path(tmpdir) / "我的语文图标.png"
    custom_icon.write_bytes(b"x")
    check("图标页有该科目的图标输入框", base_name in win.icon_overrides)
    icon_edit = win.icon_overrides[base_name]
    icon_edit.setText(str(custom_icon))
    win.on_subject_icon_edited(base_name, icon_edit)
    saved = m.load_config()
    check("单独指定图标立即保存",
          saved["icon_settings"]["overrides"].get(base_name) == str(custom_icon),
          str(saved["icon_settings"].get("overrides")))
    check("指定后界面改用该图标",
          m.find_subject_icon_file(base_name, saved) == custom_icon,
          str(m.find_subject_icon_file(base_name, saved)))
    check("文件夹位置页不再有图标输入框",
          all("icon_edit" not in row for row in win.path_rows))

    # 单科“文件夹图标”：即时保存 + 只影响资源管理器图标，不影响界面图标
    folder_icon = Path(tmpdir) / "我的语文文件夹图标.ico"
    folder_icon.write_bytes(b"x")
    folder_edit = win.folder_icon_overrides[base_name]
    folder_edit.setText(str(folder_icon))
    win.on_folder_icon_edited(base_name, folder_edit)
    saved = m.load_config()
    check("单科文件夹图标立即保存",
          saved["icon_settings"]["ico_overrides"].get(base_name) == str(folder_icon),
          str(saved["icon_settings"].get("ico_overrides")))
    check("资源管理器图标改用该文件",
          m.find_subject_ico_file(base_name, saved) == folder_icon,
          str(m.find_subject_ico_file(base_name, saved)))
    check("单科文件夹图标不影响界面图标（两套图标互不干扰）",
          m.find_subject_icon_file(base_name, saved) == custom_icon,
          str(m.find_subject_icon_file(base_name, saved)))
    check("文件夹图标输入框显示的就是这个文件",
          win.folder_icon_overrides[base_name].text() == str(folder_icon),
          win.folder_icon_overrides[base_name].text())

    # 图标快速设置：只录入图标目录，按科目名匹配
    quick_dir = Path(tmpdir) / "快速图标目录"
    quick_dir.mkdir(exist_ok=True)
    quick_dir_text = m.normalize_path(str(quick_dir))
    orig_icon_dialog = m.QuickIconSetDialog
    _created = {}

    class _StubQuickIconDialog:
        """替身：不进模态循环，直接给出对话框的返回值。"""

        result_data = {"icon_dir": "", "subject_names": []}

        def __init__(self, icon_dir, parent=None, subject_names=None, prefer="ico"):
            _created["prefer"] = prefer
            _created["dir"] = icon_dir
            _created["names"] = list(subject_names or [])
            self.result_data = dict(type(self).result_data)

        def exec_(self):
            return m.QDialog.Accepted

        def result(self):
            return m.QDialog.Accepted

    m.QuickIconSetDialog = _StubQuickIconDialog
    try:
        _StubQuickIconDialog.result_data = {
            "icon_dir": str(quick_dir), "subject_names": []}
        win.config = m.load_config()
        before_overrides = dict(
            (m.load_config()["icon_settings"].get("ico_overrides") or {}))
        win.open_quick_folder_icons()
        saved = m.load_config()
        check("快速设置传的是文件夹图标（prefer=ico）", _created.get("prefer") == "ico",
              str(_created.get("prefer")))
        check("快速设置会把科目名传给对话框",
              _created.get("names") == [i["name"] for i in win.subjects()],
              str(_created.get("names")))
        check("快速设置更新文件夹图标目录",
              saved["icon_settings"]["ico_dir"] == quick_dir_text,
              saved["icon_settings"]["ico_dir"])
        check("快速设置清掉各科单独设置（统一用新目录）",
              (saved["icon_settings"].get("ico_overrides") or {}) == {},
              str(saved["icon_settings"].get("ico_overrides")))

        # 快速设置对话框里已经没有“单个图标文件”了（看真正的对话框类，不是替身）
        qs = inspect.getsource(orig_icon_dialog)
        check("快速设置对话框去掉了“单个图标文件”",
              "单个图标文件" not in qs and "one_file" not in qs, qs[:200])
        check("快速设置对话框还保留图标目录输入",
              "图标目录：" in qs and "浏览目录" in qs, qs[:200])

        # 软件内图标快速设置走 PNG 分支
        _StubQuickIconDialog.result_data = {
            "icon_dir": str(quick_dir), "subject_names": []}
        win.config = m.load_config()
        win.open_quick_app_icons()
        saved = m.load_config()
        check("软件内图标快速设置走 prefer=png", _created.get("prefer") == "png",
              str(_created.get("prefer")))
        check("软件内图标快速设置更新 png_dir",
              saved["icon_settings"]["png_dir"] == quick_dir_text,
              saved["icon_settings"]["png_dir"])
    finally:
        m.QuickIconSetDialog = orig_icon_dialog

    # 端到端：快速设置图标目录后，所有科目都要真的换图标、输入框也要同步
    _e2e_backup = json.loads(json.dumps(m.load_config()))
    e2e_root = Path(tmpdir) / "端到端"
    e2e_root.mkdir(exist_ok=True)
    e2e_icons = e2e_root / "图标源"
    e2e_icons.mkdir(exist_ok=True)
    e2e_subjects = [item["name"] for item in win.subjects()]
    for _n in e2e_subjects:
        (e2e_icons / f"{_n}.ico").write_bytes(b"x")
        (e2e_icons / f"{_n}.png").write_bytes(b"x")
        (e2e_root / _n).mkdir(exist_ok=True)
    # 让每个科目都有自己的文件夹，并把其中三个科目标记成“已清空图标”
    win.config = m.load_config()
    for _n in e2e_subjects:
        win.config["subject_paths"][_n] = str(e2e_root / _n)
    for _n in e2e_subjects[:3]:
        m.set_subject_folder_icon_disabled(win.config, _n, True)
        m.set_subject_icon_disabled(win.config, _n, True)
    for _n in e2e_subjects:
        m.write_desktop_ini(e2e_root / _n, e2e_icons / f"{_n}.ico")
    win.persist()

    m.QuickIconSetDialog = _StubQuickIconDialog
    try:
        # ① 文件夹图标快速设置
        _StubQuickIconDialog.result_data = {
            "icon_dir": str(e2e_icons), "subject_names": []}
        win.config = m.load_config()
        win.open_quick_folder_icons()
        saved = m.load_config()
        check("端到端：被清空过的科目也重新启用文件夹图标",
              not any(m.subject_folder_icon_disabled(saved, _n) for _n in e2e_subjects),
              str(saved["icon_settings"].get("ico_disabled")))
        _missing_ini = [_n for _n in e2e_subjects
                        if m.read_desktop_ini_icon(e2e_root / _n) == ""]
        _wrong_ini = [_n for _n in e2e_subjects
                      if m.read_desktop_ini_icon(e2e_root / _n)
                      != m.normalize_path(str(e2e_icons / f"{_n}.ico"))]
        check("端到端：所有科目的 desktop.ini 都指向新目录（一个都不落）",
              not _missing_ini and not _wrong_ini,
              f"缺失={_missing_ini} 不对={_wrong_ini}")
        _stale_rows = [_n for _n in e2e_subjects
                       if win.folder_icon_overrides[_n].text()
                       != m.read_desktop_ini_icon(e2e_root / _n)]
        check("端到端：文件夹图标输入框跟 ini 同步（先写 ini 再刷新）",
              not _stale_rows, str(_stale_rows))

        # ② 软件内图标快速设置
        _StubQuickIconDialog.result_data = {
            "icon_dir": str(e2e_icons), "subject_names": []}
        win.config = m.load_config()
        win.open_quick_app_icons()
        saved = m.load_config()
        check("端到端：被清空过的科目也重新启用界面图标",
              not any(m.subject_icon_disabled(saved, _n) for _n in e2e_subjects),
              str(saved["icon_settings"].get("icon_disabled")))
        _no_app_icon = [_n for _n in e2e_subjects
                        if m.find_subject_icon_file(_n, saved) is None]
        check("端到端：所有科目都能找到界面图标",
              not _no_app_icon, str(_no_app_icon))
        _app_rows_empty = [_n for _n in e2e_subjects
                           if not win.icon_overrides[_n].text()]
        check("端到端：软件内图标输入框都有内容",
              not _app_rows_empty, str(_app_rows_empty))
        _app_wrong = [_n for _n in e2e_subjects
                      if win.icon_overrides[_n].text() != str(e2e_icons / f"{_n}.png")]
        check("端到端：软件内图标输入框指向新目录",
              not _app_wrong, str([win.icon_overrides[_n].text() for _n in _app_wrong]))
    finally:
        m.QuickIconSetDialog = orig_icon_dialog

    # 快速设置之后的单科指定 / 清空 / 再快速设置，两套图标都要各走各的
    _n1, _n2 = e2e_subjects[0], e2e_subjects[1]
    win.config = m.load_config()
    win.refresh_subject_views()

    # ① 单科指定只影响自己
    win.folder_icon_overrides[_n1].setText(str(folder_icon))
    win.on_folder_icon_edited(_n1, win.folder_icon_overrides[_n1])
    saved = m.load_config()
    check("端到端：单科指定后 ini 指向该文件",
          m.read_desktop_ini_icon(e2e_root / _n1) == m.normalize_path(str(folder_icon)),
          m.read_desktop_ini_icon(e2e_root / _n1))
    check("端到端：单科指定不影响别的科目",
          m.read_desktop_ini_icon(e2e_root / _n2) == m.normalize_path(str(e2e_icons / f"{_n2}.ico")),
          m.read_desktop_ini_icon(e2e_root / _n2))

    # ② 清空只影响自己
    win.clear_subject_folder_icon(_n1, win.folder_icon_overrides[_n1])
    saved = m.load_config()
    check("端到端：清空后 ini 被删掉",
          not (e2e_root / _n1 / "desktop.ini").exists())
    check("端到端：清空后输入框为空且是“未设置”",
          win.folder_icon_overrides[_n1].text() == ""
          and win.folder_icon_overrides[_n1].placeholderText() == "未设置",
          repr(win.folder_icon_overrides[_n1].text()))
    check("端到端：清空不影响别的科目",
          m.read_desktop_ini_icon(e2e_root / _n2) == m.normalize_path(str(e2e_icons / f"{_n2}.ico")),
          m.read_desktop_ini_icon(e2e_root / _n2))

    # ③ 再快速设置一次：被清空的科目要重新出图标，单科指定的被统一掉
    win.config = m.load_config()
    win.apply_quick_icons("ico", str(e2e_icons))
    saved = m.load_config()
    check("端到端：再次快速设置后被清空的科目恢复图标",
          m.read_desktop_ini_icon(e2e_root / _n1) == m.normalize_path(str(e2e_icons / f"{_n1}.ico")),
          m.read_desktop_ini_icon(e2e_root / _n1))
    check("端到端：再次快速设置后所有输入框都与 ini 一致",
          all(win.folder_icon_overrides[_n].text() == m.read_desktop_ini_icon(e2e_root / _n)
              for _n in e2e_subjects),
          str([win.folder_icon_overrides[_n].text() for _n in e2e_subjects[:3]]))

    # ④ 软件内图标：清空 → 默认图标 → 再快速设置恢复
    win.clear_subject_icon(_n1, win.icon_overrides[_n1])
    saved = m.load_config()
    check("端到端：清空软件内图标后用默认图标",
          m.find_subject_icon_file(_n1, saved) is None
          and win.icon_overrides[_n1].text() == "",
          str(m.find_subject_icon_file(_n1, saved)))
    win.apply_quick_icons("png", str(e2e_icons))
    saved = m.load_config()
    check("端到端：软件内图标再次快速设置后恢复",
          m.find_subject_icon_file(_n1, saved) == (e2e_icons / f"{_n1}.png")
          and win.icon_overrides[_n1].text() == str(e2e_icons / f"{_n1}.png"),
          f"{m.find_subject_icon_file(_n1, saved)} / {win.icon_overrides[_n1].text()}")

    # ⑤ 目录里只有部分科目的图标时：只有这些科目用得上，
    #    其余科目显示默认图标（绝不能偷偷用程序自带目录的同名图标顶上）
    partial_dir = e2e_root / "只有其他"
    partial_dir.mkdir(exist_ok=True)
    (partial_dir / f"{e2e_subjects[-1]}.png").write_bytes(b"x")
    win.apply_quick_icons("png", str(partial_dir))
    saved = m.load_config()
    _with_icon = [_n for _n in e2e_subjects if m.find_subject_icon_file(_n, saved) is not None]
    check("端到端：目录里没有的科目不会被程序自带图标顶上",
          _with_icon == [e2e_subjects[-1]], str(_with_icon))
    check("端到端：搜索目录只认设置的那个目录",
          [str(p) for p in m.resolve_icon_search_dirs(saved, prefer="png")]
          == [m.normalize_path(str(partial_dir))],
          str([str(p) for p in m.resolve_icon_search_dirs(saved, prefer="png")]))
    _no_icon_rows = [win.icon_overrides[_n].text() for _n in e2e_subjects[:-1]]
    check("端到端：没图标的科目输入框为空（未设置）",
          all(t == "" for t in _no_icon_rows), str(_no_icon_rows))
    _status = win.status_label.text()
    check("端到端：状态栏提示哪些科目没找到图标",
          str(len(e2e_subjects) - 1) in _status and e2e_subjects[0] in _status,
          _status)

    # 端到端测试会改路径/图标目录，恢复回去，别影响后面的用例
    m.save_config(_e2e_backup)
    win.config = m.load_config()
    win.refresh_subject_views()

    # 快速设置对话框本身：只选目录，输入为空时要提示
    real_qs = m.QuickIconSetDialog
    quick_probe = real_qs(str(quick_dir), None, subject_names=["语文"], prefer="ico")
    check("快速设置对话框只有目录输入框",
          hasattr(quick_probe, "path_edit") and not hasattr(quick_probe, "file_edit"))
    check("快速设置对话框的按钮里没有“选择单个图标文件”",
          "选择单个图标文件" not in [b.text() for b in quick_probe.findChildren(QPushButton)],
          str([b.text() for b in quick_probe.findChildren(QPushButton)]))
    quick_probe.path_edit.setText("")
    quick_probe.save()
    check("快速设置没填目录时不保存", quick_probe.result_data is None)
    quick_probe.close()

    # 软件内图标目录（没有输入框了，直接走 config）
    win.config = m.load_config()
    win.config["icon_settings"]["png_dir"] = "H:\\appIcons"
    win.persist()
    saved = m.load_config()
    check("软件内图标目录能修改",
          saved["icon_settings"]["png_dir"] == "H:\\appIcons",
          saved["icon_settings"]["png_dir"])
    check("改软件内图标目录不会碰文件夹图标目录",
          saved["icon_settings"]["ico_dir"] == quick_dir_text,
          saved["icon_settings"]["ico_dir"])

    # “×”按钮：清空该科设置；文件夹图标那侧还要删掉 desktop.ini
    clear_dir = Path(tmpdir) / "清空测试"
    clear_dir.mkdir(exist_ok=True)
    clear_folder = clear_dir / "语文"
    clear_folder.mkdir(exist_ok=True)
    clear_ico = clear_dir / "语文.ico"
    clear_ico.write_bytes(b"x")
    win.config = m.load_config()
    _cfg_backup = json.loads(json.dumps(win.config))
    win.config["subject_paths"]["语文"] = str(clear_folder)
    win.config["icon_settings"]["ico_dir"] = str(clear_dir)
    set_subject_folder_icon_override = m.set_subject_folder_icon_override
    set_subject_folder_icon_override(win.config, "语文", "")
    win.persist()
    # 先写一个 desktop.ini（模拟已经设置过文件夹图标）
    m.write_desktop_ini(clear_folder, clear_ico)
    ini_clear = clear_folder / "desktop.ini"
    check("清空前 desktop.ini 存在", ini_clear.is_file())
    # 先给两个图标都设上单科指定
    set_subject_folder_icon_override(win.config, "语文", str(clear_ico))
    m.set_subject_override(win.config, "语文", str(custom_icon))
    win.persist()
    win.refresh_icons_tab()
    check("清空前两个输入框都有内容",
          win.folder_icon_overrides["语文"].text() == str(clear_ico)
          and win.icon_overrides["语文"].text() == str(custom_icon),
          f"{win.folder_icon_overrides['语文'].text()} / {win.icon_overrides['语文'].text()}")

    win.clear_subject_folder_icon("语文", win.folder_icon_overrides["语文"])
    saved = m.load_config()
    check("× 清空后文件夹图标设置被移除",
          not (saved["icon_settings"].get("ico_overrides") or {}).get("语文"),
          str(saved["icon_settings"].get("ico_overrides")))
    check("× 清空后标记该科目不要文件夹图标",
          m.subject_folder_icon_disabled(saved, "语文") is True,
          str(saved["icon_settings"].get("ico_disabled")))
    check("× 清空后输入框变成空的（显示灰色“未设置”）",
          win.folder_icon_overrides["语文"].text() == ""
          and win.folder_icon_overrides["语文"].placeholderText() == "未设置",
          repr(win.folder_icon_overrides["语文"].text()))
    check("× 清空后删除对应文件夹的 desktop.ini", not ini_clear.exists())
    check("× 清空后该科目不再返回文件夹图标",
          m.find_subject_ico_file("语文", saved) is None,
          str(m.find_subject_ico_file("语文", saved)))
    check("× 清空后界面图标不受影响",
          m.find_subject_icon_file("语文", saved) == custom_icon,
          str(m.find_subject_icon_file("语文", saved)))

    win.clear_subject_icon("语文", win.icon_overrides["语文"])
    saved = m.load_config()
    check("× 清空软件内图标设置",
          not (saved["icon_settings"].get("overrides") or {}).get("语文"),
          str(saved["icon_settings"].get("overrides")))
    check("× 清空后标记该科目用默认图标",
          m.subject_icon_disabled(saved, "语文") is True,
          str(saved["icon_settings"].get("icon_disabled")))
    check("× 清空软件内图标后输入框是空的",
          win.icon_overrides["语文"].text() == ""
          and win.icon_overrides["语文"].placeholderText() == "未设置",
          repr(win.icon_overrides["语文"].text()))
    check("× 清空后该科目改用默认图标（不再自动找）",
          m.find_subject_icon_file("语文", saved) is None,
          str(m.find_subject_icon_file("语文", saved)))
    check("× 清空后文件夹图标输入框也回到“未设置”",
          win.folder_icon_overrides["语文"].placeholderText() == "未设置",
          win.folder_icon_overrides["语文"].placeholderText())

    # 手动把输入框内容删空 = 和点 × 一样
    m.set_subject_icon_disabled(win.config, "语文", False)
    m.set_subject_override(win.config, "语文", str(custom_icon))
    set_subject_folder_icon_override(win.config, "语文", str(clear_ico))
    m.set_subject_folder_icon_disabled(win.config, "语文", False)
    win.persist()
    m.write_desktop_ini(clear_folder, clear_ico)
    win.refresh_icons_tab()
    win.icon_overrides["语文"].setText("")
    win.on_subject_icon_edited("语文", win.icon_overrides["语文"])
    win.folder_icon_overrides["语文"].setText("")
    win.on_folder_icon_edited("语文", win.folder_icon_overrides["语文"])
    saved = m.load_config()
    check("手动删空软件内图标输入框 → 改用默认图标",
          m.subject_icon_disabled(saved, "语文") is True
          and not (saved["icon_settings"].get("overrides") or {}).get("语文"),
          str(saved["icon_settings"].get("icon_disabled")))
    check("手动删空文件夹图标输入框 → 删掉 desktop.ini",
          m.subject_folder_icon_disabled(saved, "语文") is True
          and not ini_clear.exists(),
          f"disabled={m.subject_folder_icon_disabled(saved, '语文')} ini={ini_clear.exists()}")
    check("手动删空后两个输入框都保持空的",
          win.icon_overrides["语文"].text() == ""
          and win.folder_icon_overrides["语文"].text() == "",
          f"{win.icon_overrides['语文'].text()!r} / {win.folder_icon_overrides['语文'].text()!r}")

    # remove_desktop_ini 本身：没有 desktop.ini 时也算成功
    check("remove_desktop_ini 对没有 desktop.ini 的文件夹返回 True",
          m.remove_desktop_ini(clear_folder) is True)
    check("remove_desktop_ini 对不存在的文件夹返回 False",
          m.remove_desktop_ini(clear_dir / "不存在") is False)

    # 触屏滚动：设置窗口用的是支持单指滑动的滚动区
    check("设置窗口用的是触屏可滑动的滚动区",
          isinstance(win.tabs.widget(2).parent(), m.TouchScrollArea)
          or any(isinstance(w, m.TouchScrollArea) for w in win.findChildren(m.TouchScrollArea)),
          str([type(w).__name__ for w in win.findChildren(m.TouchScrollArea)]))
    _touch_scroll = [w for w in win.findChildren(m.TouchScrollArea)]
    check("触屏滚动区有内容可以滚",
          bool(_touch_scroll) and _touch_scroll[0].widget() is not None,
          str(len(_touch_scroll)))
    check("触屏滚动区接受触摸事件",
          bool(_touch_scroll)
          and _touch_scroll[0].viewport().testAttribute(m.Qt.WA_AcceptTouchEvents),
          str(bool(_touch_scroll)))

    # 清空那块测试会临时改路径/图标目录，这里恢复回去，避免影响后面的改名测试
    win.config = m.load_config()
    win.config["subject_paths"] = _cfg_backup["subject_paths"]
    win.config["icon_settings"]["ico_dir"] = _cfg_backup["icon_settings"]["ico_dir"]
    win.persist()
    win.refresh_subject_views()

    # 改名后：文件夹位置和图标都保持原样
    # 先把两套图标都单独指定，验证改名后都不丢
    win.config = m.load_config()
    win.refresh_subject_views()
    win.folder_icon_overrides[base_name].setText(str(folder_icon))
    win.on_folder_icon_edited(base_name, win.folder_icon_overrides[base_name])
    win.icon_overrides[base_name].setText(str(custom_icon))
    win.on_subject_icon_edited(base_name, win.icon_overrides[base_name])
    _before_rename = m.load_config()
    check("改名前提条件：两套单科图标都已指定",
          m.find_subject_icon_file(base_name, _before_rename) == custom_icon
          and m.find_subject_ico_file(base_name, _before_rename) == folder_icon,
          f"{m.find_subject_icon_file(base_name, _before_rename)} / "
          f"{m.find_subject_ico_file(base_name, _before_rename)}")
    (Path(tmpdir) / "foldericons" / "语.png").write_bytes(b"x")
    orig_input = m.text_input_box
    m.text_input_box = lambda *a, **k: "语"
    try:
        win.rename_subject(base_name)
    finally:
        m.text_input_box = orig_input
    saved = m.load_config()
    check("改名后科目名生效", "语" in [i["name"] for i in saved["subjects"]])
    check("改名后文件夹位置不变（仍是原路径）",
          saved["subject_paths"].get("语") == base_path,
          f"{saved['subject_paths'].get('语')} vs {base_path}")
    check("改名后图标不变（仍指向原图标文件）",
          m.find_subject_icon_file("语", saved) == custom_icon,
          str(m.find_subject_icon_file("语", saved)))
    check("改名后不会误用新名字的图标",
          m.find_subject_icon_file("语", saved) != Path(tmpdir) / "foldericons" / "语.png")
    check("改名后文件夹图标也不变",
          m.find_subject_ico_file("语", saved) == folder_icon,
          str(m.find_subject_ico_file("语", saved)))
    check("改名后旧的图标设置键已清理",
          base_name not in (saved["icon_settings"].get("overrides") or {})
          and base_name not in (saved["icon_settings"].get("ico_overrides") or {}),
          f"{saved['icon_settings'].get('overrides')} / {saved['icon_settings'].get('ico_overrides')}")
    win.config = m.load_config()
    win.refresh_subject_views()
    check("文件夹位置页显示改名后的科目",
          win.path_rows[0]["name"] == "语", str(win.path_rows[0]["name"]))
    check("图标页显示改名后的科目",
          "语" in win.icon_overrides, str(list(win.icon_overrides)))
    check("图标页图标框仍是原图标路径",
          win.icon_overrides["语"].text() == str(custom_icon),
          win.icon_overrides["语"].text())
    # 文件夹图标那侧读的是 desktop.ini：写一份 ini，验证设置窗口显示的就是它
    _ini_folder = Path(tmpdir) / "ini读取测试"
    _ini_folder.mkdir(exist_ok=True)
    win.config = m.load_config()
    win.config["subject_paths"]["语"] = str(_ini_folder)
    win.persist()
    m.write_desktop_ini(_ini_folder, folder_icon)
    win.refresh_subject_views()
    check("文件夹图标框读到的是 ini 里记录的文件夹图标",
          win.folder_icon_overrides["语"].text() == str(folder_icon),
          f"{win.folder_icon_overrides['语'].text()!r} vs {folder_icon!r}")
    check("desktop.ini 读取函数本身也对",
          m.read_desktop_ini_icon(_ini_folder) == m.normalize_path(str(folder_icon)),
          m.read_desktop_ini_icon(_ini_folder))
    m.remove_desktop_ini(_ini_folder)
    win.config = m.load_config()
    win.config["subject_paths"]["语"] = str(_ini_folder)
    win.persist()
    win.refresh_subject_views()
    check("没有 desktop.ini 但配置里有单科指定时，显示配置里的路径",
          win.folder_icon_overrides["语"].text() == str(folder_icon),
          f"{win.folder_icon_overrides['语'].text()!r} vs {folder_icon!r}")
    # 两样都没有（没有 ini、没有单科指定）才显示“未设置”
    m.set_subject_folder_icon_override(win.config, "语", "")
    win.persist()
    win.refresh_subject_views()
    check("既没有 desktop.ini 也没有单科指定时显示“未设置”",
          win.folder_icon_overrides["语"].text() == ""
          and win.folder_icon_overrides["语"].placeholderText() == "未设置",
          repr(win.folder_icon_overrides["语"].text()))

    # 恢复默认设置：重写配置文件
    orig_confirm = m.confirm_box
    m.confirm_box = lambda *a, **k: True
    try:
        win.config = m.load_config()
        win.reset_all_settings()
    finally:
        m.confirm_box = orig_confirm
    restored = m.load_config()
    check("恢复默认后科目回到默认 10 个",
          [i["name"] for i in restored["subjects"]] == m.SUBJECTS,
          str([i["name"] for i in restored["subjects"]]))
    check("恢复默认后文件夹位置回到 D:\\科目名",
          restored["subject_paths"]["语文"] == "D:\\语文",
          str(restored["subject_paths"]["语文"]))
    check("恢复默认后图标目录回到 foldericons",
          Path(restored["icon_settings"]["png_dir"]).name == "foldericons",
          restored["icon_settings"]["png_dir"])
    check("恢复默认后自己设的单科图标被清空（只剩 foldericons 里认到的）",
          restored["icon_settings"].get("overrides") == m.detect_subject_icon_overrides(),
          f"{restored['icon_settings'].get('overrides')} / {m.detect_subject_icon_overrides()}")
    check("恢复默认后密码关闭", m.password_enabled(restored) is False)
    check("恢复默认后 config.json 被重写", m.CONFIG_PATH.exists())

    # 真实 foldericons 目录里的图标能画到界面上
    project_dir = Path(__file__).resolve().parent
    real_icons = project_dir / "foldericons"
    if real_icons.is_dir():
        saved_app_dir = m.APP_DIR
        m.APP_DIR = project_dir
        try:
            checker = m.SettingsWindow(monitor=None)
            icon_cfg = dict(m.load_config()["icon_settings"])
            icon_cfg["png_dir"] = str(real_icons)
            icon_cfg["ico_dir"] = str(real_icons)
            # 换目录后只看新目录里的图标（单科指定会被清掉），这里手动模拟
            icon_cfg["overrides"] = {}
            icon_cfg["icon_disabled"] = {}
            drawn = m.load_subject_pixmap("语文", 64, {"icon_settings": icon_cfg})
            check("foldericons 里的图标能画到界面上", not drawn.isNull())
            found_real = m.find_subject_icon_file("语文", {"icon_settings": icon_cfg})
            check("界面用的是 foldericons 里的 PNG",
                  found_real is not None and found_real.parent == real_icons,
                  str(found_real))
            checker.close()
        finally:
            m.APP_DIR = saved_app_dir

    # 基本设置不再显示配置文件路径，其他设置里有打开软件目录
    basic_labels = [w.text() for w in win.tabs.widget(0).findChildren(QLabel)]
    check("基本设置里不再显示 config.json 路径",
          not any(str(m.CONFIG_PATH) in text for text in basic_labels), str(basic_labels[:3]))
    buttons = [b.text() for b in win.findChildren(QPushButton)]
    check("其他设置里有“打开软件目录”", "打开软件目录" in buttons, str(buttons))
    check("图标设置里有“替换图标教程”按钮", "替换图标教程" in buttons)
    about_labels = [w.text() for w in win.tabs.widget(5).findChildren(QLabel)]
    check("关于软件里不再显示程序目录小字",
          not any("程序目录" in text for text in about_labels), str(about_labels))
    about_text = " ".join(about_labels)
    about_buttons = [b.text() for b in win.tabs.widget(5).findChildren(QPushButton)]
    check("关于软件页只有版本和发布日期",
          "版本" in about_text and "发布日期" in about_text
          and "运行方式" not in about_text and "界面框架" not in about_text
          and "配置文件" not in about_text and "忽略名单" not in about_text,
          about_text[:160])
    check("发布日期是今天", m.APP_RELEASE_DATE == datetime.date.today().isoformat(),
          m.APP_RELEASE_DATE)
    check("关于软件页有教程视频 / 仓库 / 说明文档三个按钮",
          m.TUTORIAL_VIDEO_TEXT in about_buttons
          and any("GitHub" in text for text in about_buttons)
          and "打开使用说明" in about_buttons, str(about_buttons))
    check("关于软件页不再有“打开软件目录”", "打开软件目录" not in about_buttons,
          str(about_buttons))
    check("关于软件的简介不夸大、不提“可撤销”",
          "可撤销" not in about_text and "文件" in about_text, about_text[:80])
    check("关于软件页能滚（内容多了也不会挤）",
          isinstance(win.tabs.widget(5).layout().itemAt(0).widget(), m.TouchScrollArea))

    # ---------- 软件改名：桌面课代表 / DeskPrefect ----------
    check("软件名改成了“桌面课代表 / DeskPrefect”",
          m.APP_NAME == "桌面课代表" and m.APP_NAME_EN == "DeskPrefect"
          and m.APP_FULL_NAME == "桌面课代表 DeskPrefect",
          f"{m.APP_NAME} / {m.APP_NAME_EN}")
    check("关于页里中英文名一起写了",
          "桌面课代表" in about_text and "DeskPrefect" in about_text,
          about_text[:80])
    check("窗口标题这些地方只写中文名",
          all(m.APP_NAME in title and m.APP_NAME_EN not in title
              for title in [win.windowTitle(),
                            win.tabs.widget(5).window().windowTitle()]),
          win.windowTitle())
    source_text = Path(m.__file__).read_text(encoding="utf-8")
    old_name_lines = [line.strip() for line in source_text.splitlines()
                      if "桌面文件整理助手" in line]
    check("代码里不再残留旧软件名（只留兼容用的常量）",
          bool(old_name_lines)
          and all(line.startswith("#") or "LEGACY_APP_NAMES" in line
                  for line in old_name_lines),
          str(old_name_lines))
    check("密码盐换成了新软件名",
          m.hash_password("abcd") == hashlib.sha256(
              ("桌面课代表:abcd").encode("utf-8")).hexdigest()
          and m.hash_password_legacy("abcd") == hashlib.sha256(
              ("桌面文件整理助手:abcd").encode("utf-8")).hexdigest(),
          m.hash_password("abcd")[:16])
    # 改名前设过的老密码还能用，而且用一次就升级成新盐
    saved_config = m.load_config()
    try:
        legacy_cfg = m.load_config()
        legacy_cfg["password"]["enabled"] = True
        legacy_cfg["password"]["hash"] = m.hash_password_legacy("我的老密码")
        m.save_config(legacy_cfg)
        check("改名前设的老密码还能验证通过",
              m.verify_password("我的老密码") is True
              and m.verify_password("瞎猜的") is False)
        check("老密码验证后自动升级成新盐（下次就按新盐算）",
              m.load_config()["password"]["hash"] == m.hash_password("我的老密码"))
    finally:
        m.save_config(saved_config)
    check("老名字的自启动快捷方式还能认出来、也会被清掉",
          m.LEGACY_APP_NAMES == ("桌面文件整理助手",)
          and len(m.startup_shortcut_paths()) == 2
          and m.startup_shortcut_paths()[1].name == "桌面文件整理助手.lnk"
          and m.startup_shortcut_paths()[0].name == f"{m.APP_NAME}.lnk",
          str([p.name for p in m.startup_shortcut_paths()]))

    # 关于页上的“打开”按钮：外部链接要先检查有没有待处理的文件；
    # “打开使用说明”是软件内的窗口，不碰文件，所以不拦
    guard_calls = []
    real_guard = win.guard_pending
    real_startfile = os.startfile
    opened = []
    try:
        win.guard_pending = lambda: (guard_calls.append(True), False)[1]
        os.startfile = lambda target: opened.append(str(target))
        about_tab = win.tabs.widget(5)
        docs_win = about_tab.open_docs()
        opened_by_docs = list(opened)
        about_tab.open_link(m.TUTORIAL_URL)
        check("关于页的外部链接会先检查待处理文件（和别处一致）",
              len(guard_calls) == 1, str(guard_calls))
        check("“打开使用说明”弹的是软件内的说明窗口（不再去开目录/外部程序）",
              isinstance(docs_win, m.DocsWindow) and opened_by_docs == [],
              f"{type(docs_win).__name__} {opened_by_docs}")
        check("再点一次还是同一个说明窗口",
              about_tab.open_docs() is docs_win)
        docs_win.close()
        guard_calls.clear()
        opened.clear()
        win.guard_pending = lambda: (guard_calls.append(True), True)[1]
        docs_again = about_tab.open_docs()
        about_tab.open_link(m.TUTORIAL_URL)
        check("有待处理文件时：外部链接被拦，但软件内的说明窗口照常打开",
              len(guard_calls) == 1 and opened == []
              and isinstance(docs_again, m.DocsWindow),
              f"{guard_calls} {opened}")
        docs_again.close()
    finally:
        win.guard_pending = real_guard
        os.startfile = real_startfile

    # ---------- 说明窗口：渲染 说明.md，鼠标/触屏都能上下滑 ----------
    from PyQt5.QtCore import QEvent as _QEvent2, QPointF as _QPointF2, Qt as _Qt2
    from PyQt5.QtGui import (QMouseEvent as _QMouseEvent2, QTextCursor as _QTextCursor2,
                             QPixmap as _QPixmap, QColor as _QColor)
    saved_docs_app_dir = m.APP_DIR
    m.APP_DIR = Path(__file__).resolve().parent      # 说明.md 就在程序目录里
    try:
        docs_text, docs_path = m.read_docs_text()
        check("能读到 说明.md（软件目录里那份）",
              bool(docs_text) and docs_path is not None
              and docs_path.name in ("说明.md", "说明.txt"),
              f"{docs_path} {len(docs_text)} 字")
        docs = m.DocsWindow()
        docs.resize(820, 640)
        docs.show()
        app.processEvents()
        docs_bar = docs.browser.verticalScrollBar()
        docs_body = docs.browser.toPlainText()
        check("说明窗口把 Markdown 渲染出来了（有正文、能滚动）",
              bool(docs_body.strip()) and docs_bar is not None and docs_bar.maximum() > 0,
              f"正文 {len(docs_body)} 字，可滚 {docs_bar.maximum() if docs_bar else None}")
        check("说明窗口标题写清楚了，窗口里不再显示“来源文件”那行",
              "使用说明" in docs.windowTitle()
              and not hasattr(docs, "source_label")
              and docs.source_path is not None,
              f"{docs.windowTitle()} {hasattr(docs, 'source_label')}")
        check("说明窗口打开时停在最上面（不用手动往上拉）",
              docs_bar.value() == 0, str(docs_bar.value()))
        check("说明窗口的正文是只读的（不会误改）",
              docs.browser.isReadOnly() is True)
        first_block = docs.browser.document().begin()
        check("说明窗口的正文行距加大了一点（1.3 倍左右）",
              abs(first_block.blockFormat().lineHeight() - m.DOCS_LINE_HEIGHT) < 1
              and m.DOCS_LINE_HEIGHT > 100,
              f"{first_block.blockFormat().lineHeight()}")

        # 说明窗口里也能看那六张操作动图（整页切换，不和正文挤在一起）
        check("说明窗口里有“查看操作动图”按钮（默认看正文）",
              docs.gif_count == len(m.WELCOME_GIFS)
              and "查看操作动图" in docs.gif_btn.text()
              and docs.showing_gifs() is False
              and docs.browser.isVisible() is True,
              f"{docs.gif_count} / {docs.gif_btn.text()} / {docs.showing_gifs()}")
        docs.gif_btn.setChecked(True)
        app.processEvents()
        playing = [name for name, movie in docs.gif_panel.movies.items()
                   if movie.state() == m.QMovie.Running]
        check("点开动图后整页切到动图（正文让位，不被挤成一条）",
              docs.showing_gifs() is True
              and docs.browser.isVisible() is False
              and docs.gif_panel.isVisible() is True
              and docs.gif_panel.width() >= docs.width() - 60,
              f"正文可见={docs.browser.isVisible()} 动图宽={docs.gif_panel.width()}")
        check("动图页一次只播当前这一张，可以左右翻",
              len(playing) == 1
              and docs.gif_panel.gif_counter.text() == f"第 1 / {len(m.WELCOME_GIFS)} 张"
              and docs.gif_btn.text() == "返回使用说明",
              f"{playing} {docs.gif_panel.gif_counter.text()} {docs.gif_btn.text()}")
        docs.gif_panel.step_gif(1)
        app.processEvents()
        playing = [name for name, movie in docs.gif_panel.movies.items()
                   if movie.state() == m.QMovie.Running]
        check("说明窗口里翻到下一张，只有新那张在播",
              len(playing) == 1 and playing[0] == m.WELCOME_GIFS[1][0]
              and docs.gif_panel.gif_counter.text()
              == f"第 2 / {len(m.WELCOME_GIFS)} 张",
              f"{playing} {docs.gif_panel.gif_counter.text()}")
        docs.gif_btn.setChecked(False)
        app.processEvents()
        check("点“返回使用说明”回到正文，动图也停了（不白占 CPU）",
              docs.showing_gifs() is False and docs.browser.isVisible() is True
              and all(movie.state() != m.QMovie.Running
                      for movie in docs.gif_panel.movies.values())
              and docs.gif_btn.text().startswith("查看操作动图"))

        # 说明文档里插了图：图片在就显示图片，不在就显示“截图待补充”占位框
        check("说明文档里插了必要的截图", docs.image_count == 6, str(docs.image_count))
        check("插图引用的路径都在 说明图 文件夹里",
              all(f"({m.DOCS_IMAGE_DIR_NAME}/" in line or f"]({m.DOCS_IMAGE_DIR_NAME}/" in line
                  for line in docs_text.splitlines() if line.startswith("![")),
              str([l[:40] for l in docs_text.splitlines() if l.startswith("![")]))
        missing = m.docs_missing_image_pixmap("缺图.png")
        check("缺图时给的是占位框（不是破图标）",
              missing.isNull() is False and missing.width() > 100
              and isinstance(docs.browser.loadResource(
                  m.QTextDocument.ImageResource, m.QUrl("说明图/不存在的图.png")),
                  m.QPixmap),
              f"{missing.width()}x{missing.height()}")
        # 真放一张图进去：能读出来，而且会缩到窗口宽度以内
        real_image_dir = Path(__file__).resolve().parent / m.DOCS_IMAGE_DIR_NAME
        probe_image = real_image_dir / "99-测试用图.png"
        made_image = _QPixmap(1600, 400)
        made_image.fill(_QColor("#3b82f6"))
        try:
            probe_image.parent.mkdir(exist_ok=True)
            made_image.save(str(probe_image))
            probe_text = "# 标题\n\n![测试用图](%s/99-测试用图.png)\n\n正文。\n" % m.DOCS_IMAGE_DIR_NAME
            real_read_docs2 = m.read_docs_text
            m.read_docs_text = lambda: (probe_text, probe_image.parent.parent / "说明.md")
            try:
                shot_docs = m.DocsWindow()
                shot_docs.resize(700, 560)
                shot_docs.show()
                app.processEvents()
                shot_docs.fit_images(force=True)
                app.processEvents()
                formats = shot_docs.browser.image_formats()
                loaded = shot_docs.browser.loadResource(
                    m.QTextDocument.ImageResource,
                    m.QUrl(f"{m.DOCS_IMAGE_DIR_NAME}/99-测试用图.png"))
                check("放进去的截图能被读出来，并按窗口宽度缩放显示",
                      len(formats) == 1
                      and not loaded.isNull() and loaded.width() == 1600
                      and formats[0][0].width() <= shot_docs.browser.viewport().width(),
                      f"{[f[0].width() for f in formats]} / 视口 {shot_docs.browser.viewport().width()}")
                shot_docs.close()
            finally:
                m.read_docs_text = real_read_docs2
        finally:
            try:
                probe_image.unlink()
            except OSError:
                pass

        # 说明文字本身：别太长、别让用户去删配置文件
        check("说明文档精简（不超过 13000 字）", len(docs_text) <= 13000,
              f"{len(docs_text)} 字")
        delete_advice = [line for line in docs_text.splitlines()
                         if "config.json" in line and "删" in line]
        check("说明里不再劝用户删掉配置文件",
              delete_advice == [], str(delete_advice[:2]))
        check("说明里写到了说明窗口里的动图查看",
              "查看操作动图" in docs_text)

        # 目录：每个二级标题都有锚点，点目录里的条目能跳过去
        check("说明窗口给每个二级标题加了锚点（目录能跳转）",
              docs.anchor_count >= 8, str(docs.anchor_count))
        toc_numbers = re.findall(r"^\s*(\d+)\.\s*\[[^\]]+\]\(#sec-(\d+)\)\s*$",
                                 docs_text, re.MULTILINE)
        check("说明.md 的目录序号是 1、2、3…（不是全是 1.），每条都带跳转链接",
              len(toc_numbers) == docs.anchor_count
              and [n for n, _sec in toc_numbers] == [str(i) for i in
                                                     range(1, len(toc_numbers) + 1)]
              and [int(sec) for _n, sec in toc_numbers] == list(
                  range(1, len(toc_numbers) + 1)),
              f"{len(toc_numbers)} 条 / 锚点 {docs.anchor_count} / "
              f"{[n for n, _s in toc_numbers][:5]}")
        toc_href, toc_point = None, None
        block = docs.browser.document().begin()
        while block.isValid() and toc_point is None:
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    href = frag.charFormat().anchorHref()
                    if href.startswith("#sec-"):
                        cursor_pos = _QTextCursor2(docs.browser.document())
                        cursor_pos.setPosition(frag.position() + 1)
                        rect = docs.browser.cursorRect(cursor_pos)
                        if rect.top() >= 0:
                            toc_href, toc_point = href, rect.center()
                            break
                it += 1
            block = block.next()
        check("目录里的文字是真的链接（点得到）",
              toc_point is not None and docs.browser.anchorAt(toc_point) == toc_href,
              f"{toc_href} {docs.browser.anchorAt(toc_point) if toc_point else None}")
        docs.browser.mousePressEvent(_QMouseEvent2(
            _QEvent2.MouseButtonPress, _QPointF2(toc_point), _Qt2.LeftButton,
            _Qt2.LeftButton, _Qt2.NoModifier))
        docs.browser.mouseReleaseEvent(_QMouseEvent2(
            _QEvent2.MouseButtonRelease, _QPointF2(toc_point), _Qt2.LeftButton,
            _Qt2.NoButton, _Qt2.NoModifier))
        app.processEvents()
        check("点目录里的条目会跳到那一节",
              docs.browser.verticalScrollBar().value() > 0
              and docs.browser.verticalScrollBar().value() != docs_bar.maximum(),
              f"{toc_href} -> {docs.browser.verticalScrollBar().value()}")

        # 触屏/程序滚动
        docs_bar.setValue(0)
        docs.scroll_by_pixels(150)
        check("说明窗口能按像素上下滚动", docs_bar.value() == 150, str(docs_bar.value()))
        # 鼠标按住拖动上下滑
        docs_bar.setValue(0)
        docs.browser.mousePressEvent(_QMouseEvent2(
            _QEvent2.MouseButtonPress, _QPointF2(30, 260), _Qt2.LeftButton,
            _Qt2.LeftButton, _Qt2.NoModifier))
        docs.browser.mouseMoveEvent(_QMouseEvent2(
            _QEvent2.MouseMove, _QPointF2(30, 140), _Qt2.NoButton,
            _Qt2.LeftButton, _Qt2.NoModifier))
        dragged = docs_bar.value()
        docs.browser.mouseReleaseEvent(_QMouseEvent2(
            _QEvent2.MouseButtonRelease, _QPointF2(30, 140), _Qt2.LeftButton,
            _Qt2.NoButton, _Qt2.NoModifier))
        check("按住鼠标上下拖也能滚动（手指/鼠标都行）",
              dragged == 120 and docs.browser._drag is None, str(dragged))
        check("鼠标拖动用的是抓手光标（看得出来能拖）",
              docs.browser.viewport().cursor().shape() == _Qt2.OpenHandCursor,
              str(docs.browser.viewport().cursor().shape()))
        # 触屏按在正文上也能接管滚动
        check("说明窗口接了单指上下滑（触屏）",
              isinstance(getattr(docs.browser, "_touch", None), m.TouchScrollGesture))
        docs.close()
    finally:
        m.APP_DIR = saved_docs_app_dir

    # 找不到说明文件时：窗口里给内置简介，不至于空白
    real_read_docs = m.read_docs_text
    try:
        m.read_docs_text = lambda: ("", None)
        empty_docs = m.DocsWindow()
        empty_body = empty_docs.browser.toPlainText()
        check("没有 说明.md 时说明窗口显示内置简介",
              "使用说明" in empty_body and "没找到" in empty_body,
              f"{empty_docs.source_path} / {empty_body[:24]!r}")
        empty_docs.close()
    finally:
        m.read_docs_text = real_read_docs

    all_labels = [w.text() for w in win.findChildren(QLabel)]
    check("其他设置里的标题改为“忽略文件”",
          "忽略文件" in all_labels and "文件整理" not in all_labels, str(
              [t for t in all_labels if "文件" in t]))
    # 输入框默认从最左边显示
    win.path_rows[0]["edit"].setText("D:\\" + "很长的路径" * 12)
    win._reset_input_scroll()
    check("路径输入框默认滚到最左边",
          win.path_rows[0]["edit"].cursorPosition() == 0,
          str(win.path_rows[0]["edit"].cursorPosition()))
    # Yes/No 已换成 确定/取消
    src = SRC.read_text(encoding="utf-8")
    check("不再使用 QMessageBox.Yes / No 询问框",
          "QMessageBox.Yes" not in src and "QMessageBox.No" not in src)
    check("有统一的 确定/取消 询问辅助函数", "def confirm_box(" in src)
    # tooltip 相关代码已全部清除，恢复原生外观
    check("tooltip 样式与调色板代码已删干净",
          "QToolTip" not in src and "QPalette" not in src
          and "TOOLTIP_STYLE" not in src and "style_tooltips" not in src
          and "setup_appearance" not in src and "ensure_light_palette" not in src
          and "_subject_tooltip" not in src)
    check("没有全局样式表（按钮/复选框回到系统原生样式）",
          "SETTINGS_STYLE" not in src and "app.setStyleSheet" not in src
          and "app.setStyle(" not in src)
    # 标签页样式改回来了，但只作用于标签页
    check("标签页样式已恢复", "TABS_STYLE" in src and "QTabBar::tab" in src
          and "QTabBar::tab:selected" in src)
    win_style = win.styleSheet()
    tab_rules = win_style.replace(" ", "")
    check("设置窗口只给标签页套样式",
          "QTabBar::tab" in tab_rules and "QTabWidget::pane" in tab_rules
          and "QPushButton" not in tab_rules and "QCheckBox" not in tab_rules
          and "QLineEdit" not in tab_rules and "QTableWidget" not in tab_rules,
          win_style[:80])
    check("按钮/复选框没有单独被套样式",
          not any(w.styleSheet() for w in win.findChildren(QPushButton))
          and not any(w.styleSheet() for w in win.findChildren(QCheckBox)))
    # 忽略文件：不要求先处理待移动文件
    code = m.SettingsWindow.open_ignore_settings.__code__
    consts = [c for c in code.co_names]
    check("设置忽略文件不再检查待处理文件", "guard_pending" not in consts, str(consts))

    # 5b) 密码作用范围：勾选免密码，取消要密码
    cfg = m.load_config()
    cfg["password"]["enabled"] = True
    cfg["password"]["hash"] = m.hash_password("abcd1234")
    cfg["password"]["scopes"] = {key: True for key, _ in m.PASSWORD_SCOPES}
    m.save_config(cfg)
    win.config = m.load_config()
    win.refresh_password_scope_state()

    asked = []
    orig_ask = m.ask_admin_password

    def _deny(parent=None, scope="open", reason=""):
        asked.append(("no", scope, reason))
        return False

    def _allow(parent=None, scope="open", reason=""):
        asked.append(("yes", scope, reason))
        return True

    try:
        win._updating = True
        win.scope_boxes["exit"].setChecked(True)  # 先复位
        win._updating = False
        asked.clear()
        m.ask_admin_password = _deny
        win.scope_boxes["exit"].setChecked(False)  # 取消勾选 → 拒绝
        check("取消作用范围会要求输入管理员密码", len(asked) == 1, str(asked))
        check("取消作用范围验证的是这个范围本身",
              asked and asked[0][1] == "exit" and "退出程序" in asked[0][2], str(asked))
        check("密码验证失败时勾选被还原", win.scope_boxes["exit"].isChecked() is True)
        check("密码验证失败时不写入配置",
              m.load_config()["password"]["scopes"]["exit"] is True)

        asked.clear()
        m.ask_admin_password = _allow
        win.scope_boxes["exit"].setChecked(False)  # 取消勾选 → 同意
        check("密码验证通过后可以取消勾选",
              win.scope_boxes["exit"].isChecked() is False)
        check("取消勾选后配置立刻保存",
              m.load_config()["password"]["scopes"]["exit"] is False)

        asked.clear()
        win.scope_boxes["keep"].setChecked(False)
        win.scope_boxes["keep"].setChecked(True)
        check("重新勾选作用范围不需要密码", len(asked) == 1 and asked[0][0] == "yes",
              str(asked))

        # 关闭密码时不需要任何验证
        asked.clear()
        m.ask_admin_password = _deny
        cfg = m.load_config()
        cfg["password"]["enabled"] = False
        m.save_config(cfg)
        win.config = m.load_config()
        win.refresh_password_scope_state()
        win.scope_boxes["ignore"].setChecked(False)
        check("密码关闭时取消勾选无需验证",
              not asked and win.scope_boxes["ignore"].isChecked() is False, str(asked))
    finally:
        m.ask_admin_password = orig_ask
        cfg = m.load_config()
        cfg["password"]["enabled"] = False
        cfg["password"]["scopes"] = {key: True for key, _ in m.PASSWORD_SCOPES}
        m.save_config(cfg)
        win.config = m.load_config()
        win.refresh_password_scope_state()

    # 科目名称输入框按钮改成 确定 / 取消
    # 注意：offscreen 环境下模态 exec_() 不跑事件循环（QTimer 不会触发），
    # 所以用替换 exec_ 的方式检查对话框内容，不真的进模态循环。
    dlg_src = inspect.getsource(m.text_input_box)
    check("科目名称输入框统一走 text_input_box", "def text_input_box(" in src)
    check("科目名称输入框按钮改成确定/取消",
          'QPushButton("确定")' in dlg_src and 'QPushButton("取消")' in dlg_src, dlg_src[:200])
    held = {}
    orig_run_dialog = m.run_dialog

    def _fake_run_dialog(dialog):
        held["buttons"] = [b.text() for b in dialog.findChildren(QPushButton)]
        held["edits"] = [e.text() for e in dialog.findChildren(QLineEdit)]
        held["title"] = dialog.windowTitle()
        dialog.done(m.QDialog.Accepted)
        return m.QDialog.Accepted

    m.run_dialog = _fake_run_dialog
    try:
        typed = m.text_input_box(None, "修改科目名称", "新的科目名称：", "语文")
    finally:
        m.run_dialog = orig_run_dialog
    check("text_input_box 能正常返回输入的科目名", typed == "语文", str(typed))
    check("科目名称输入框标题为“修改科目名称”", held.get("title") == "修改科目名称", str(held))
    check("科目名称输入框上的按钮写着 确定/取消",
          "确定" in held.get("buttons", []) and "取消" in held.get("buttons", []), str(held))
    check("科目名称输入框自动带上原名", held.get("edits") == ["语文"], str(held))

    win.close()

    # ---------- 6. GUI：主界面网格 + 待处理文件限制 ----------
    _log("\n6) GUI：主界面网格与待处理文件限制")

    class FakeMonitor:
        def __init__(self):
            self.busy = False
            self.pending_paths = []
            self.current_selector = None
            self.refreshed = 0

        def refresh_subject_paths(self):
            self.refreshed += 1

    m.CONFIG_PATH.unlink(missing_ok=True)
    cfg = m.load_config()
    m.save_config(cfg)
    fake = FakeMonitor()

    selector = m.SubjectSelector(str(desktop / "somefile.txt"), m.BackgroundWindow(), fake)
    selector.show()  # 真实场景下文件移动提示窗口是可见的
    check("10 个启用科目渲染 10 个格子", len(selector.subject_widgets) == 10, str(len(selector.subject_widgets)))

    # 通过设置窗口增删科目后主界面同步
    win2 = m.SettingsWindow(monitor=fake)
    win2.show()  # 真实场景下设置窗口是可见的
    app.processEvents()
    fake.current_selector = selector
    win2.config["subjects"] = [i for i in win2.subjects() if i["name"] not in ("历史", "地理", "其他")]
    for name in ("历史", "地理", "其他"):
        win2.config["subject_paths"].pop(name, None)
    win2.persist()
    win2.notify_subjects_changed()
    app.processEvents()
    check("删除 3 个科目后主界面剩 7 格",
          len(selector.subject_widgets) == 7, str(len(selector.subject_widgets)))
    check("磁盘上的科目也同步为 7 个",
          len(m.load_config()["subjects"]) == 7, str(len(m.load_config()["subjects"])))
    check("被删除科目的路径键被清理",
          not any(name in m.load_config()["subject_paths"] for name in ("历史", "地理", "其他")))
    check("主界面网格为 5+2（每行 5 个）",
          selector.scroll_layout.itemAtPosition(0, 0) is not None
          and selector.scroll_layout.itemAtPosition(0, 4) is not None
          and selector.scroll_layout.itemAtPosition(0, 5) is None
          and selector.scroll_layout.itemAtPosition(1, 0) is not None
          and selector.scroll_layout.itemAtPosition(1, 1) is not None
          and selector.scroll_layout.itemAtPosition(1, 2) is None)
    check("监控目标路径已同步", fake.refreshed >= 1)

    # 禁用到只剩 1 个
    for item in win2.subjects():
        item["enabled"] = item["name"] == "语文"
    win2.persist()
    win2.notify_subjects_changed()
    check("只剩 1 个启用科目时主界面 1 格",
          len(selector.subject_widgets) == 1, str(len(selector.subject_widgets)))

    # 全部禁用（模拟异常配置）不应崩溃
    for item in win2.subjects():
        item["enabled"] = False
    win2.persist()
    win2.notify_subjects_changed()
    check("全部禁用时不崩溃并给出提示", len(selector.subject_widgets) == 0)
    selector.close()
    win2.close()

    # 待处理文件限制
    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())
    busy_monitor = FakeMonitor()
    win3 = m.SettingsWindow(monitor=busy_monitor)
    check("无待处理文件时允许操作", win3.has_pending_files() is False and win3.guard_pending() is False)

    busy_monitor.busy = True
    check("监控忙碌时判定为有待处理文件", win3.has_pending_files() is True)

    opened = []
    win3.open_folder_of = lambda path: opened.append(path)
    win3.guard_pending()  # 会弹窗，此处仅确认返回值
    blocked_result = win3.guard_pending()
    check("有待处理文件时 guard_pending 返回 True", blocked_result is True)
    check("有待处理文件时不执行打开动作", opened == [], str(opened))

    # 打开动作被拦截：直接调用公开入口
    win3.open_subject_folder("D:\\语文")
    check("有待处理文件时“打开学科文件夹”被拦截", opened == [], str(opened))

    busy_monitor.busy = False
    busy_monitor.pending_paths = ["x"]
    check("有排队文件时判定为有待处理文件", win3.has_pending_files() is True)
    busy_monitor.pending_paths = []
    check("清空后允许操作", win3.has_pending_files() is False)
    win3.open_subject_folder(str(desktop))
    check("无待处理文件时可以打开文件夹", opened == [str(desktop)], str(opened))
    win3.close()

    # ---------- 7. 密码作用范围 ----------
    _log("\n7) 密码作用范围判定")
    cfg = m.load_config()
    cfg["password"]["enabled"] = True
    cfg["password"]["hash"] = m.hash_password("abcd1234")
    cfg["password"]["scopes"] = {"keep": True, "ignore": False, "exit": True}
    m.save_config(cfg)
    cfg = m.load_config()
    check("启用密码后 keep 需要验证", m.password_scope_enabled(cfg, "keep") is True)
    check("取消勾选的 ignore 不需要验证", m.password_scope_enabled(cfg, "ignore") is False)
    check("exit 需要验证", m.password_scope_enabled(cfg, "exit") is True)
    cfg["password"]["enabled"] = False
    m.save_config(cfg)
    check("密码关闭时全部不需要验证",
          all(not m.password_scope_enabled(m.load_config(), s) for s, _ in m.PASSWORD_SCOPES))
    check("密码校验函数正常",
          m.hash_password("abcd1234") != m.hash_password("abcd12345"))

    # 从无到有设置密码对话框：不要求原密码
    cfg = m.load_config()
    cfg["password"]["enabled"] = False
    m.save_config(cfg)
    dlg = m.AdminPasswordDialog()
    check("未设置密码时不显示原密码输入框", dlg.current_edit is None)
    dlg.close()
    cfg["password"]["enabled"] = True
    cfg["password"]["hash"] = m.hash_password("abcd1234")
    m.save_config(cfg)
    dlg = m.AdminPasswordDialog()
    check("已设置密码时要求输入原密码", dlg.current_edit is not None)
    dlg.close()

    # ---------- 8. --test 模式监控 ----------
    _log("\n8) --test 模式的监控目录与目标目录")
    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())
    test_root = Path(tmpdir) / "测试桌面"
    test_root.mkdir()
    monitor = m.DesktopMonitor(test_dir=str(test_root))
    check("测试模式监控指定目录",
          Path(monitor.desktop_paths[0]) == test_root.resolve(),
          f"{monitor.desktop_paths[0]} vs {test_root.resolve()}")
    check("测试模式目标目录为 <目录>_目标",
          str(monitor.test_dest_root).endswith("测试桌面_目标"), str(monitor.test_dest_root))
    check("测试模式科目与配置一致",
          list(monitor.subject_paths.keys()) == m.SUBJECTS, str(list(monitor.subject_paths.keys())))
    check("测试模式目标是 <目标根>\\科目",
          monitor.subject_paths["语文"] == str(monitor.test_dest_root / "语文"),
          monitor.subject_paths["语文"])
    check("监控已开始收集桌面状态",
          Path(monitor.valid_desktop_paths[0]) == test_root.resolve() if monitor.valid_desktop_paths else False,
          str(monitor.valid_desktop_paths))

    # ---------- 9. 旧版本 V1.4 配置迁移 ----------
    _log("\n9) 从 V1.4 配置升级")
    v14 = {
        "subject_paths": {"语文": "E:\\语文", "数学": "E:\\数学", "英语": "E:\\英语",
                          "物理": "E:\\物理", "化学": "E:\\化学", "生物": "E:\\生物",
                          "政治": "E:\\政治", "历史": "E:\\历史", "地理": "E:\\地理", "其他": "E:\\其他"},
        "password_hash": m.hash_password("2580"),
        "autostart_enabled": False,
        "check_autostart_on_start": True,
        "tutorial_url": "",
    }
    m.CONFIG_PATH.write_text(json.dumps(v14, ensure_ascii=False), encoding="utf-8")
    upgraded = m.load_config()
    check("V1.4 的 10 个科目全部保留",
          [i["name"] for i in upgraded["subjects"]] == m.SUBJECTS,
          str([i["name"] for i in upgraded["subjects"]]))
    check("V1.4 的自定义路径全部保留",
          upgraded["subject_paths"]["语文"] == "E:\\语文" and upgraded["subject_paths"]["其他"] == "E:\\其他")
    check("V1.4 默认密码视为未启用（不会突然要密码）",
          m.password_enabled(upgraded) is False)
    m.migrate_config_paths()
    saved = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))
    check("迁移后配置文件包含 subjects 字段", isinstance(saved.get("subjects"), list))
    check("迁移后配置文件包含 icon_settings 字段", isinstance(saved.get("icon_settings"), dict))
    check("迁移后不再写回旧字段 password_hash", "password_hash" not in saved)
    check("迁移后路径保持 E 盘",
          m.load_config()["subject_paths"]["历史"] == "E:\\历史")

    # ---------- 10. 主界面网格不重叠 ----------
    _log("\n10) 主界面网格：行数、格子、是否重叠")
    for count in range(1, 11):
        cfg = m.load_config()
        for i, item in enumerate(cfg["subjects"]):
            item["enabled"] = i < count
        m.save_config(cfg)
        sel = m.SubjectSelector(str(desktop / "f.txt"), m.BackgroundWindow(), None)
        sel.show()
        app.processEvents()

        plan = m.grid_layout_for(count)
        grid = sel.scroll_layout
        expected_rows = sum(row_count for _, row_count in plan)
        problems = []
        if grid.rowCount() != expected_rows:
            problems.append(f"行数 {grid.rowCount()} != {expected_rows}")
        if len(sel.subject_widgets) != count or grid.count() != count:
            problems.append(f"控件数 {len(sel.subject_widgets)}/{grid.count()} != {count}")
        positions = [grid.getItemPosition(i)[:2] for i in range(grid.count())]
        if len(set(positions)) != count:
            problems.append("有控件被放进同一个格子")

        row_top, row_bottom = {}, {}
        for i in range(grid.count()):
            r = grid.getItemPosition(i)[0]
            geo = grid.itemAt(i).widget().geometry()
            row_top[r] = min(row_top.get(r, geo.top()), geo.top())
            row_bottom[r] = max(row_bottom.get(r, geo.bottom()), geo.bottom())
        ordered = sorted(row_top)
        for a, b in zip(ordered, ordered[1:]):
            if row_bottom[a] >= row_top[b]:
                problems.append(f"行{a}与行{b}重叠")
        for r in ordered:
            spans = sorted(
                (grid.itemAt(i).widget().geometry().left(),
                 grid.itemAt(i).widget().geometry().right())
                for i in range(grid.count()) if grid.getItemPosition(i)[0] == r
            )
            for (_, right_a), (left_b, _) in zip(spans, spans[1:]):
                if right_a >= left_b:
                    problems.append(f"行{r}内左右重叠")

        check(f"{count} 个科目 {plan} 排布正常、无重叠",
              not problems, "; ".join(problems))
        # 一屏能放下时不应出现竖直滚动条
        content_h = sel.scroll_widget.height()
        viewport_h = sel.scroll_area.viewport().height()
        if content_h <= viewport_h:
            check(f"{count} 个科目：全部内容一次显示（无竖直滚动条）",
                  not sel.scroll_area.verticalScrollBar().isVisible(),
                  f"内容{content_h} 视口{viewport_h}")
        if count == 10:
            # 主窗口的提示小字必须存在
            desc = sel._desc_label.text()
            tip = sel._tip_label.text()
            check("文件移动提示窗口保留说明文字",
                  "请选择学科" in desc and "整理桌面" in desc, desc)
            check("文件移动提示窗口保留操作提示",
                  "删除文件" in tip and "保留在桌面" in tip, tip)
            labels = [w.text() for w in sel.findChildren(QLabel)]
            check("说明文字确实在界面上显示（非空）",
                  all(text.strip() for text in (desc, tip))
                  and desc in labels and tip in labels)
            # 细黑框
            frame = getattr(sel, "grid_frame", None)
            frame_style = frame.styleSheet().replace(" ", "") if frame is not None else ""
            check("主界面科目选择区有细黑框",
                  frame is not None and "border:1pxsolid#000000" in frame_style, frame_style)
            check("黑框只包住网格区域（不影响窗口高度自适应）",
                  frame is not None and sel.grid_frame.layout().count() == 1
                  and sel.grid_frame.layout().itemAt(0).widget() is sel.scroll_area)
            # 悬停提示已删除
            cell_labels = sel.subject_widgets[0].findChildren(QLabel)
            check("主界面图标/科目名不再有悬停提示",
                  all(not w.toolTip() for w in cell_labels),
                  str([w.toolTip() for w in cell_labels]))
        sel.close()
        sel.deleteLater()
        app.processEvents()

    # ---------- 11. 移动完成提示 ----------
    _log("\n11) 移动完成提示：文件名与文件夹名过长时中间省略")
    from PyQt5.QtGui import QFontMetrics

    _fm = QFontMetrics(m.QFont("楷体", 13, m.QFont.Bold))

    check("中间省略：短文字原样显示",
          m.elide_middle("a.txt", _fm, 400) == "a.txt")
    _elided = m.elide_middle("这是一个非常非常长的文件名字" * 6 + ".zip", _fm, 300, ".zip")
    check("中间省略：过长时用 … 连接前后两段",
          "…" in _elided
          and _elided.startswith("这是一个")
          and _elided.endswith(".zip"),
          _elided)
    check("中间省略：后缀名完整保留",
          _elided.endswith("zip"), _elided)
    check("中间省略：省略后不超出可用宽度",
          _fm.horizontalAdvance(_elided) <= 300, str(_fm.horizontalAdvance(_elided)))
    _tiny = m.elide_middle("很长很长的名字" * 20 + ".zip", _fm, 30)
    check("中间省略：宽度不够时至少留个省略号",
          "…" in _tiny, _tiny)
    _no_tail = m.elide_middle("这是一个非常非常长的文件名字" * 6 + ".zip", _fm, 300)
    check("中间省略：不指定后缀时也能正常工作",
          "…" in _no_tail and _no_tail.startswith("这是一个")
          and _fm.horizontalAdvance(_no_tail) <= 300,
          _no_tail)

    long_name = "这是一个非常非常长的文件名字" * 6 + ".zip"
    dlg = m.CompletionDialog(long_name, str(Path(tmpdir) / "语文" / long_name))
    dlg.show()
    app.processEvents()
    dlg._fit_texts()
    check("文件名过长时中间省略",
          "…" in dlg.name_label.text() and dlg.name_label.text() != long_name,
          dlg.name_label.text())
    check("省略后仍能看到开头和 .zip 后缀",
          dlg.name_label.text().startswith("这是一个")
          and dlg.name_label.text().endswith(".zip"),
          dlg.name_label.text())
    check("不再使用横向滚动条",
          not hasattr(dlg, "name_scroll")
          and dlg.name_label.width() > 0,
          str(getattr(dlg, "name_scroll", None)))
    check("文件名使用蓝色字",
          "0a58ca" in dlg.name_label.styleSheet().lower(), dlg.name_label.styleSheet())
    check("文件名居中显示",
          dlg.name_label.alignment() & 0x0004,
          str(int(dlg.name_label.alignment())))
    check("完整文件名放在悬停提示里",
          dlg.name_label.toolTip() == long_name, dlg.name_label.toolTip()[:30])

    short_dlg = m.CompletionDialog("a.txt", str(Path(tmpdir) / "语文" / "a.txt"))
    short_dlg.show()
    app.processEvents()
    short_dlg._fit_texts()
    check("文件名不长时原样显示",
          short_dlg.name_label.text() == "a.txt", short_dlg.name_label.text())

    # 已移动到：文件夹名过长时同样中间省略
    _dest_probe = "D:\\" + "\\".join([f"层级比较长的文件夹名字{_i}" for _i in range(16)]) + "\\"
    dest_dlg = m.CompletionDialog("a.txt", _dest_probe + "a.txt")
    dest_dlg.show()
    app.processEvents()
    dest_dlg._fit_texts()
    _full_long_dest = f"已移动到：{_dest_probe.rstrip(chr(92))}"
    check("已移动到：过长时中间省略",
          "…" in dest_dlg.dest_label.text()
          and dest_dlg.dest_label.text() != _full_long_dest,
          dest_dlg.dest_label.text()[:60])
    _tail_bit = dest_dlg.dest_label.text()[-1]
    check("已移动到：省略后仍保留开头和结尾",
          dest_dlg.dest_label.text().startswith("已移动到：D:")
          and _tail_bit in ("…", _full_long_dest[-1]),
          f"{dest_dlg.dest_label.text()} tail={_tail_bit!r}")
    check("已移动到：省略后不超出可用宽度",
          QFontMetrics(dest_dlg.dest_label.font()).horizontalAdvance(dest_dlg.dest_label.text())
          <= dest_dlg._label_space(dest_dlg.dest_label),
          str(QFontMetrics(dest_dlg.dest_label.font()).horizontalAdvance(dest_dlg.dest_label.text())))
    check("已移动到：完整内容放在悬停提示里",
          dest_dlg.dest_label.toolTip() == _full_long_dest, dest_dlg.dest_label.toolTip()[:40])
    dest_dlg.close()

    # 短文件夹名保持原样（不省略）
    short_path = "D:\\语文"
    short_dest_dlg = m.CompletionDialog("a.txt", short_path + "\\a.txt")
    short_dest_dlg.show()
    app.processEvents()
    short_dest_dlg._fit_texts()
    check("已移动到：文件夹名不长时原样显示",
          short_dest_dlg.dest_label.text() == f"已移动到：{short_path}",
          short_dest_dlg.dest_label.text())
    short_dest_dlg.close()

    check("移动完成窗口高度不超过 320",
          dlg.height() <= 320, str(dlg.height()))
    check("完成窗口有撤销按钮", hasattr(dlg, "undo_btn") and dlg.undo_btn.text() == "撤销")
    # 撤销靠左、另外三个靠右，四个在同一行
    _dlg_btns = [dlg.undo_btn, dlg.open_file_btn, dlg.open_dir_btn, dlg.close_btn]
    dlg.adjustSize()
    app.processEvents()
    for _b in _dlg_btns:
        _b.ensurePolished()
    _ys = {_b.mapTo(dlg, _b.rect().center()).y() for _b in _dlg_btns}
    check("四个按钮在同一行", len(_ys) == 1, str(sorted(_ys)))
    xu = dlg.undo_btn.mapTo(dlg, dlg.undo_btn.rect().center()).x()
    xs = [b.mapTo(dlg, b.rect().center()).x()
          for b in (dlg.open_file_btn, dlg.open_dir_btn, dlg.close_btn)]
    check("撤销按钮在最左边",
          xu < min(xs) and dlg.undo_btn.x() < dlg.open_file_btn.x(),
          f"undo={xu} others={xs}")
    check("另外三个按钮靠右排列且顺序不变",
          xs == sorted(xs) and dlg.close_btn.x() + dlg.close_btn.width() >= dlg.width() - 40,
          f"{xs} closeRight={dlg.close_btn.x() + dlg.close_btn.width()} w={dlg.width()}")
    check("撤销按钮和另外三个按钮之间有间隔",
          dlg.open_file_btn.x() - (dlg.undo_btn.x() + dlg.undo_btn.width()) > 10,
          f"gap={dlg.open_file_btn.x() - (dlg.undo_btn.x() + dlg.undo_btn.width())}")
    check("撤销进度默认隐藏",
          not dlg.undo_progress.isVisible() and not dlg.undo_hint.isVisible())
    no_origin_dlg = m.CompletionDialog("x", str(Path(tmpdir) / "x"))
    check("没有原路径时撤销按钮不可用", no_origin_dlg.undo_btn.isEnabled() is False)
    no_origin_dlg.close()

    # 默认高亮的应该是“打开”，不是“撤销”；按钮文字按文件/文件夹自适应
    check("默认按钮是“打开”而不是“撤销”",
          dlg.open_file_btn.isDefault() is True and dlg.undo_btn.isDefault() is False,
          f"open={dlg.open_file_btn.isDefault()} undo={dlg.undo_btn.isDefault()}")
    check("打开按钮自己不是自动默认（不会抢回车）",
          dlg.undo_btn.autoDefault() is False)
    dlg.show()
    app.processEvents()
    check("打开完成后焦点落在“打开”按钮上",
          dlg.focusWidget() is dlg.open_file_btn,
          str(dlg.focusWidget()))
    dlg.close()

    open_file_target = Path(tmpdir) / "语文" / "a.txt"
    open_file_target.parent.mkdir(parents=True, exist_ok=True)
    open_file_target.write_text("x", encoding="utf-8")
    open_file_dlg = m.CompletionDialog("a.txt", str(open_file_target))
    check("移动的是文件时按钮写“打开文件”",
          open_file_dlg.open_file_btn.text() == "打开文件",
          open_file_dlg.open_file_btn.text())
    open_file_dlg.close()
    # 文件已经不在时（罕见）按后缀猜
    gone_dlg = m.CompletionDialog("a.txt", str(Path(tmpdir) / "语文" / "不存在了.txt"))
    check("目标不存在时也能按后缀判断成文件",
          gone_dlg.open_file_btn.text() == "打开文件", gone_dlg.open_file_btn.text())
    gone_dlg.close()
    open_dir_target = Path(tmpdir) / "语文" / "素材夹"
    open_dir_target.mkdir(parents=True, exist_ok=True)
    open_folder_dlg = m.CompletionDialog("素材夹", str(open_dir_target))
    check("移动的是文件夹时按钮写“打开文件夹”",
          open_folder_dlg.open_file_btn.text() == "打开文件夹",
          open_folder_dlg.open_file_btn.text())
    open_folder_dlg.close()
    # 撤销：把文件移回桌面并关闭窗口
    origin_file = Path(tmpdir) / "Desktop" / long_name
    moved_file = Path(tmpdir) / "语文" / long_name
    moved_file.parent.mkdir(parents=True, exist_ok=True)
    origin_file.write_text("data", encoding="utf-8")
    moved_file.write_text("data", encoding="utf-8")
    origin_file.unlink()
    undo_dlg = m.CompletionDialog(long_name, str(moved_file), origin_path=str(origin_file))
    undo_dlg.show()
    app.processEvents()
    undo_dlg.undo_move()
    for _ in range(60):
        app.processEvents()
        if not undo_dlg.undoing:
            break
        __import__("time").sleep(0.05)
    app.processEvents()
    check("撤销后文件回到桌面", origin_file.is_file() and not moved_file.exists(),
          f"桌面存在={origin_file.is_file()} 原位置还在={moved_file.exists()}")
    check("撤销完成后窗口关闭（对话框被接受）", undo_dlg.result() == m.QDialog.Accepted,
          str(undo_dlg.result()))
    dlg.close()
    short_dlg.close()

    # ---------- 12. V1.6：桌面目录 ----------
    _log("\n12) 桌面目录：自动识别、配置读写、界面增删改")
    m.CONFIG_PATH.unlink(missing_ok=True)

    shell_desktop = m._shell_desktop_dir()
    check("能用系统接口识别当前用户桌面",
          bool(shell_desktop) and os.path.isdir(shell_desktop), str(shell_desktop))
    detected = m.default_desktop_paths()
    check("自动识别的桌面目录不为空", bool(detected), str(detected))
    check("自动识别的路径都已规范化",
          all(p == m.normalize_path(p) for p in detected), str(detected))
    check("自动识别结果不重复",
          len({os.path.normcase(p) for p in detected}) == len(detected), str(detected))
    check("自动识别结果包含当前用户桌面",
          os.path.normcase(shell_desktop) in {os.path.normcase(p) for p in detected}, str(detected))

    cfg = m.load_config()
    check("load_config 里有 desktop_paths", bool(cfg.get("desktop_paths")), str(cfg.get("desktop_paths")))
    # 旧配置（没有 desktop_paths）：启动迁移要写回配置文件
    m.CONFIG_PATH.write_text(
        json.dumps({"subjects": [{"name": "语文", "enabled": True}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    m.migrate_config_paths()
    saved = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))
    check("旧配置缺少 desktop_paths 时自动识别并写回",
          isinstance(saved.get("desktop_paths"), list) and bool(saved["desktop_paths"]),
          str(saved.get("desktop_paths")))

    # 多个桌面目录：按顺序保存、去重、去空
    dir_a = Path(tmpdir) / "桌面A"
    dir_b = Path(tmpdir) / "桌面B"
    dir_a.mkdir(exist_ok=True)
    dir_b.mkdir(exist_ok=True)
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(dir_b), str(dir_a), str(dir_b), "", None, 5])
    m.save_config(cfg)
    reread = m.load_config()
    check("桌面目录按顺序保存、自动去重去空",
          reread["desktop_paths"] == [str(dir_b), str(dir_a)], str(reread["desktop_paths"]))
    check("desktop_paths_of 保持配置里的顺序",
          m.desktop_paths_of(reread) == [str(dir_b), str(dir_a)])

    # 12b) 界面：序号 + 输入框 + 更改 + 删除，最下方是居中的“添加路径”
    class FakeDesktopMonitor:
        def __init__(self):
            self.desktop_refresh = 0
            self.busy = False
            self.pending_paths = []
            self.current_selector = None

        def refresh_desktop_paths(self):
            self.desktop_refresh += 1

        def refresh_subject_paths(self):
            pass

    fake_dm = FakeDesktopMonitor()
    desktop_win = m.SettingsWindow(monitor=fake_dm)
    check("基本页按配置渲染桌面目录行",
          len(desktop_win.desktop_rows) == 2, str(len(desktop_win.desktop_rows)))

    row_layout = desktop_win.desktop_layout.itemAt(0).widget().layout()
    row_items = [row_layout.itemAt(i).widget() for i in range(row_layout.count())]
    row_texts = [w.text() if hasattr(w, "text") else type(w).__name__ for w in row_items]
    check("每行是 序号 + 输入框 + 更改 + 删除",
          row_layout.count() == 4
          and row_texts[0] == "1."
          and row_texts[1] == str(dir_b)
          and row_texts[2] == "更改"
          and row_texts[3] == "删除", str(row_texts))
    check("序号按行递增", desktop_win.desktop_layout.itemAt(1).widget().layout().itemAt(0).widget().text() == "2.")
    check("输入框里就是配置里的路径",
          desktop_win.desktop_rows[1]["edit"].text() == str(dir_a),
          desktop_win.desktop_rows[1]["edit"].text())

    check("最下方是“添加路径”按钮", desktop_win.add_desktop_btn.text() == "添加路径")
    check("“添加路径”是长按钮", desktop_win.add_desktop_btn.minimumHeight() >= 36,
          str(desktop_win.add_desktop_btn.minimumHeight()))
    gen_layout = desktop_win.tabs.widget(0).widget().layout()
    order = []
    for i in range(gen_layout.count()):
        widget = gen_layout.itemAt(i).widget()
        if widget is desktop_win.add_desktop_btn:
            order.append("添加路径")
        elif widget is getattr(desktop_win, "desktop_box", None):
            order.append("桌面目录列表")
    check("“添加路径”排在桌面目录列表下方",
          order == ["桌面目录列表", "添加路径"], str(order))

    # 手动改路径 → 立即保存并同步监控
    new_dir = Path(tmpdir) / "桌面C"
    new_dir.mkdir(exist_ok=True)
    edit0 = desktop_win.desktop_rows[0]["edit"]
    edit0.setText(str(new_dir))
    desktop_win.on_desktop_path_edited(0, edit0)
    check("手动改路径后写进配置",
          m.load_config()["desktop_paths"] == [str(new_dir), str(dir_a)],
          str(m.load_config()["desktop_paths"]))
    check("手动改路径后界面同步",
          desktop_win.desktop_rows[0]["edit"].text() == str(new_dir),
          desktop_win.desktop_rows[0]["edit"].text())
    check("桌面目录变化会通知监控刷新", fake_dm.desktop_refresh > 0, str(fake_dm.desktop_refresh))

    # 重复路径：不写入并还原输入框
    edit1 = desktop_win.desktop_rows[1]["edit"]
    edit1.setText(str(new_dir))
    desktop_win.on_desktop_path_edited(1, edit1)
    check("重复路径不会被写入",
          m.load_config()["desktop_paths"] == [str(new_dir), str(dir_a)],
          str(m.load_config()["desktop_paths"]))
    check("重复路径会还原输入框",
          desktop_win.desktop_rows[1]["edit"].text() == str(dir_a),
          desktop_win.desktop_rows[1]["edit"].text())

    # 空输入：还原成原路径，不写空值
    edit1 = desktop_win.desktop_rows[1]["edit"]
    edit1.setText("   ")
    desktop_win.on_desktop_path_edited(1, edit1)
    check("空路径会被还原",
          m.load_config()["desktop_paths"] == [str(new_dir), str(dir_a)]
          and desktop_win.desktop_rows[1]["edit"].text() == str(dir_a),
          str(m.load_config()["desktop_paths"]))

    # 删除一行
    m.confirm_box = lambda *a, **k: True
    try:
        desktop_win.delete_desktop_path(1)
    finally:
        m.confirm_box = orig_confirm
    check("删除后配置里只剩一个目录",
          m.load_config()["desktop_paths"] == [str(new_dir)],
          str(m.load_config()["desktop_paths"]))
    check("删除后界面只剩一行", len(desktop_win.desktop_rows) == 1, str(len(desktop_win.desktop_rows)))
    desktop_win.delete_desktop_path(0)
    check("至少保留一个桌面目录",
          m.load_config()["desktop_paths"] == [str(new_dir)],
          str(m.load_config()["desktop_paths"]))

    # 添加一行（文件对话框选目录）
    orig_getdir = QFileDialog.getExistingDirectory
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(dir_b))
    try:
        desktop_win.add_desktop_path()
    finally:
        QFileDialog.getExistingDirectory = orig_getdir
    check("添加路径后写进配置",
          m.load_config()["desktop_paths"] == [str(new_dir), str(dir_b)],
          str(m.load_config()["desktop_paths"]))
    check("添加路径后界面同步", len(desktop_win.desktop_rows) == 2, str(len(desktop_win.desktop_rows)))

    # 恢复默认设置要把桌面目录一起恢复
    m.confirm_box = lambda *a, **k: True
    try:
        desktop_win.reset_all_settings()
    finally:
        m.confirm_box = orig_confirm
    check("恢复默认后桌面目录回到自动识别结果",
          m.load_config()["desktop_paths"] == m.default_desktop_paths(),
          str(m.load_config()["desktop_paths"]))
    desktop_win.close()

    # 12c) 监控真的按配置里的桌面目录扫描
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(dir_a), str(dir_b)])
    m.save_config(cfg)
    desktop_monitor = m.DesktopMonitor()
    check("监控使用配置里的多个桌面目录",
          desktop_monitor.valid_desktop_paths == [str(dir_a), str(dir_b)],
          str(desktop_monitor.valid_desktop_paths))
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(dir_a)])
    m.save_config(cfg)
    desktop_monitor.refresh_desktop_paths()
    check("刷新后只扫描剩下的目录",
          desktop_monitor.valid_desktop_paths == [str(dir_a)],
          str(desktop_monitor.valid_desktop_paths))
    check("被移除目录的历史记录被清掉",
          str(dir_b) not in desktop_monitor.known_files, str(list(desktop_monitor.known_files)))
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(dir_a), str(dir_b)])
    m.save_config(cfg)
    desktop_monitor.refresh_desktop_paths()
    check("重新加回来的目录会再次扫描",
          desktop_monitor.valid_desktop_paths == [str(dir_a), str(dir_b)],
          str(desktop_monitor.valid_desktop_paths))

    # 配置里的目录全都不可用时：退回自动识别的桌面，并把配置改回来（不直接退出）
    cfg = m.load_config()
    m.set_desktop_paths(cfg, ["Z:\\不存在的桌面"])
    m.save_config(cfg)
    recovered = m.DesktopMonitor()
    usable = [path for path in m.default_desktop_paths() if os.path.isdir(path)]
    check("桌面目录全不可用时自动退回可用目录",
          recovered.valid_desktop_paths == usable, str(recovered.valid_desktop_paths))
    check("退回后的目录写回配置",
          m.load_config()["desktop_paths"] == usable,
          str(m.load_config()["desktop_paths"]))

    # ---------- 12d. V1.6：忽略文件按桌面目录分组 ----------
    _log("\n12d) 忽略文件：按桌面目录分组")
    m.IGNORE_PATH.unlink(missing_ok=True)
    m.IGNORE_PATH.write_text("# 注释\n老文件.txt\n老文件夹\\\n", encoding="utf-8")
    old_files, old_folders, old_scoped = m.parse_ignore_entries()
    check("旧格式（平铺）当作通用规则",
          old_files == {"老文件.txt"} and old_folders == {"老文件夹"} and old_scoped == {},
          f"{old_files} {old_folders} {old_scoped}")

    m.save_ignore_data({
        m.IGNORE_SCOPE_ALL: ["通用文件.txt"],
        str(dir_a): ["只忽略A.txt", "A文件夹\\"],
        str(dir_b): ["B专用.txt"],
    })
    ignore_text = m.IGNORE_PATH.read_text(encoding="utf-8")
    check("ignore.txt 写成分组格式",
          "[通用]" in ignore_text and f"[{dir_a}]" in ignore_text and f"[{dir_b}]" in ignore_text,
          ignore_text[:160])
    data = m.read_ignore_data()
    check("分组内容可以原样读回",
          data.get(m.IGNORE_SCOPE_ALL) == ["通用文件.txt"]
          and data.get(str(dir_a)) == ["只忽略A.txt", "A文件夹\\"]
          and data.get(str(dir_b)) == ["B专用.txt"], str(data))

    # 搭一套真实的文件（夹）来验证匹配
    for folder in (dir_a, dir_b):
        (folder / "通用文件.txt").write_text("x", encoding="utf-8")
        (folder / "只忽略A.txt").write_text("x", encoding="utf-8")
        (folder / "A文件夹").mkdir(exist_ok=True)
    desktop_monitor.load_ignore_list()
    check("通用规则对每个桌面目录都生效",
          desktop_monitor.is_ignored(str(dir_a / "通用文件.txt"))
          and desktop_monitor.is_ignored(str(dir_b / "通用文件.txt")))
    check("分目录规则只对它自己那个目录生效",
          desktop_monitor.is_ignored(str(dir_a / "只忽略A.txt"))
          and not desktop_monitor.is_ignored(str(dir_b / "只忽略A.txt")))
    check("分目录的文件夹规则同理",
          desktop_monitor.is_ignored(str(dir_a / "A文件夹"))
          and not desktop_monitor.is_ignored(str(dir_b / "A文件夹")))

    m.add_ignore_entry("只当文件.txt", str(dir_a))
    (dir_a / "只当文件.txt").mkdir(exist_ok=True)
    desktop_monitor.load_ignore_list()
    check("不带反斜杠的规则不匹配文件夹",
          desktop_monitor.is_ignored(str(dir_a / "只当文件.txt")) is False)
    check("add_ignore_entry 追加到指定目录分组",
          m.read_ignore_data().get(str(dir_a)) == ["只忽略A.txt", "A文件夹\\", "只当文件.txt"],
          str(m.read_ignore_data().get(str(dir_a))))
    m.add_ignore_entry("只当文件.txt", str(dir_a))
    check("重复添加不会写两条",
          m.read_ignore_data()[str(dir_a)].count("只当文件.txt") == 1)

    # “保留在桌面”按钮：只写进文件所属目录的分组
    keep_file = dir_a / "保留我.txt"
    keep_file.write_text("x", encoding="utf-8")
    keep_win = m.SubjectSelector(str(keep_file), m.BackgroundWindow(), desktop_monitor)
    orig_ask = m.ask_admin_password
    m.ask_admin_password = lambda *a, **k: True
    try:
        keep_win.keep_on_desktop()
    finally:
        m.ask_admin_password = orig_ask
    check("“保留在桌面”写进所属桌面目录的分组",
          "保留我.txt" in m.read_ignore_data().get(str(dir_a), []),
          str(m.read_ignore_data()))
    check("“保留在桌面”后监控立刻忽略它",
          desktop_monitor.is_ignored(str(keep_file)) is True)

    # 12e) 忽略设置窗口：一个桌面目录一页
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(dir_a), str(dir_b)])
    m.save_config(cfg)
    ignore_dlg = m.IgnoreSettingsDialog()
    tab_titles = [ignore_dlg.tabs.tabText(i) for i in range(ignore_dlg.tabs.count())]
    check("忽略设置窗口按桌面目录分页",
          len(tab_titles) == 3 and tab_titles[0] == "通用"
          and tab_titles[1].startswith("1.") and tab_titles[2].startswith("2."),
          str(tab_titles))
    check("通用页只显示通用规则",
          ignore_dlg.editors[m.IGNORE_SCOPE_ALL].toPlainText().splitlines() == ["通用文件.txt"],
          ignore_dlg.editors[m.IGNORE_SCOPE_ALL].toPlainText())
    check("目录页只显示该目录的规则",
          "只忽略A.txt" in ignore_dlg.editors[str(dir_a)].toPlainText()
          and "只忽略A.txt" not in ignore_dlg.editors[str(dir_b)].toPlainText())
    ignore_dlg.editors[str(dir_b)].setPlainText("B新规则.txt")
    ignore_dlg.save()
    data = m.read_ignore_data()
    check("分页保存后各自写回自己的分组",
          data.get(str(dir_b)) == ["B新规则.txt"]
          and "只忽略A.txt" in data.get(str(dir_a), [])
          and data.get(m.IGNORE_SCOPE_ALL) == ["通用文件.txt"], str(data))
    check("忽略文件里仍然保留通用分组", "[通用]" in m.IGNORE_PATH.read_text(encoding="utf-8"))

    # 规则里留着已经不再扫描的目录：也要有地方显示，保存时不能悄悄丢掉
    m.save_ignore_data({
        m.IGNORE_SCOPE_ALL: [],
        str(dir_a): ["留下的.txt"],
        "D:\\已经删掉的桌面": ["旧规则.txt"],
    })
    orphan_dlg = m.IgnoreSettingsDialog()
    orphan_titles = [orphan_dlg.tabs.tabText(i) for i in range(orphan_dlg.tabs.count())]
    check("不再扫描的目录也有自己的一页",
          any("已经删掉的桌面" in title for title in orphan_titles), str(orphan_titles))
    orphan_dlg.save()
    check("保存后旧目录的规则不会丢",
          m.read_ignore_data().get("D:\\已经删掉的桌面") == ["旧规则.txt"],
          str(m.read_ignore_data()))
    orphan_dlg.close()
    ignore_dlg.close()

    # 分组名大小写不同也要认成同一个目录（否则界面上会出现两页）
    m.save_ignore_data({m.IGNORE_SCOPE_ALL: [], str(dir_a).upper(): ["大小写.txt"]})
    check("分组名大小写不同也会归到同一个目录",
          m.read_ignore_data().get(str(dir_a)) == ["大小写.txt"],
          str(m.read_ignore_data()))
    upper_dlg = m.IgnoreSettingsDialog()
    upper_titles = [upper_dlg.tabs.tabText(i) for i in range(upper_dlg.tabs.count())]
    check("大小写不同的分组不会多出一页",
          len(upper_titles) == 3, str(upper_titles))
    upper_dlg.close()

    # ---------- 13. 识别模式 ----------
    _log("\n13) 识别模式：实时 / 定时 / 手动")
    _time = __import__("time")
    m.CONFIG_PATH.unlink(missing_ok=True)
    cfg = m.load_config()
    check("默认识别模式是实时模式", m.scan_mode_of(cfg) == "realtime", m.scan_mode_of(cfg))
    check("默认检测间隔就是当前版本的间隔",
          m.scan_interval_ms_of(cfg) == m.DEFAULT_SCAN_INTERVAL_MS,
          str(m.scan_interval_ms_of(cfg)))
    check("默认没有时间点", m.schedule_times_of(cfg) == [], str(m.schedule_times_of(cfg)))
    check("默认不勾选启动时整理", m.organize_on_start_of(cfg) is False)
    check("默认时钟是系统时间", m.clock_source_of(cfg) == "system")
    check("默认 NTP 服务器", m.ntp_server_of(cfg) == m.DEFAULT_NTP_SERVER, m.ntp_server_of(cfg))
    check("密码作用范围里有“切换识别模式”",
          ("mode", "切换识别模式") in m.PASSWORD_SCOPES
          and "mode" in cfg["password"]["scopes"], str(m.PASSWORD_SCOPES))

    # 旧配置里的小数 / 0 会在启动迁移时改写成合法整数
    m.CONFIG_PATH.write_text(json.dumps(
        {"subjects": [{"name": "语文", "enabled": True}], "scan_interval_ms": 250.55},
        ensure_ascii=False), encoding="utf-8")
    m.migrate_config_paths()
    migrated = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8")).get("scan_interval_ms")
    check("启动迁移把小数间隔改成整数", migrated == 251, str(migrated))
    m.CONFIG_PATH.write_text(json.dumps(
        {"subjects": [{"name": "语文", "enabled": True}], "scan_interval_ms": 0},
        ensure_ascii=False), encoding="utf-8")
    m.migrate_config_paths()
    migrated = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8")).get("scan_interval_ms")
    check("启动迁移把 0 抬到 10", migrated == 10, str(migrated))
    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())

    # 检测间隔的输入校验：整数，范围 [10, +∞)
    for text, expect in (("250", "ok"), ("10", "ok"), ("999999999", "ok"),
                         ("9", "invalid"), ("0", "invalid"), ("250.5", "invalid"),
                         ("250.55", "invalid"), ("250.", "invalid"), ("-1", "invalid"),
                         ("abc", "invalid"), ("25 0", "invalid"), ("", "incomplete")):
        status, _value = m.parse_interval_text(text)
        check(f"检测间隔输入 {text!r} → {expect}", status == expect, str(status))
    check("检测间隔只收整数", m.parse_interval_text("250.0")[0] == "invalid")
    check("检测间隔下限是 10",
          m.parse_interval_text("10") == ("ok", 10) and m.parse_interval_text("9")[0] == "invalid")
    check("检测间隔没有上限", m.parse_interval_text("999999999") == ("ok", 999999999))
    check("间隔格式化：整数原样输出", m.format_interval_ms(250) == "250",
          m.format_interval_ms(250))
    check("间隔格式化：旧的小数折算成整数", m.format_interval_ms(250.55) == "251",
          m.format_interval_ms(250.55))
    check("间隔格式化：小于 10 抬到 10", m.format_interval_ms(3) == "10",
          m.format_interval_ms(3))
    check("旧配置的小数间隔会折算", m.scan_interval_ms_of({"scan_interval_ms": 250.55}) == 251,
          str(m.scan_interval_ms_of({"scan_interval_ms": 250.55})))
    check("旧配置的 0 会抬到 10", m.scan_interval_ms_of({"scan_interval_ms": 0}) == 10,
          str(m.scan_interval_ms_of({"scan_interval_ms": 0})))
    check("定时器间隔最小 10", m.timer_interval_ms(0) == 10, str(m.timer_interval_ms(0)))
    check("定时器间隔不超过 32 位上限",
          m.timer_interval_ms(10 ** 12) == m.MAX_TIMER_INTERVAL_MS,
          str(m.timer_interval_ms(10 ** 12)))
    check("时间点规范化为 HH:MM", m.normalize_schedule_time("7:5") == "07:05",
          m.normalize_schedule_time("7:5"))
    check("非法时间点会被丢弃",
          m.normalize_schedule_time("25:00") == "" and m.normalize_schedule_time("abc") == "")
    check("时间点去重且保持顺序",
          m._coerce_schedule_times(["08:00", "07:00", "08:00", "x"]) == ["08:00", "07:00"],
          str(m._coerce_schedule_times(["08:00", "07:00", "08:00", "x"])))

    # 13b) 界面：单选 + 检测间隔 + 时间点 + 时钟设置
    mode_win = m.SettingsWindow(monitor=None)
    mode_win.show()
    app.processEvents()
    check("基本页有实时/定时/手动三个单选项",
          [b.text() for b in mode_win.mode_buttons.values()] == ["实时模式", "定时模式", "手动模式"],
          str([b.text() for b in mode_win.mode_buttons.values()]))
    check("默认选中实时模式", mode_win.mode_buttons["realtime"].isChecked() is True)
    check("实时模式下只显示检测间隔区域",
          mode_win.realtime_box.isVisible() and not mode_win.schedule_box.isVisible()
          and not mode_win.manual_box.isVisible())
    check("检测间隔输入框显示当前间隔",
          mode_win.interval_edit.text() == m.format_interval_ms(m.scan_interval_ms_of(mode_win.config)),
          mode_win.interval_edit.text())
    check("检测间隔有 ▲▼ 微调按钮",
          mode_win.interval_up_btn.text() == "▲" and mode_win.interval_down_btn.text() == "▼")

    # 间隔：合法就保存，不合法只提示红字、不写配置
    mode_win.interval_edit.setText("300")
    check("合法整数间隔立刻写进配置", m.load_config()["scan_interval_ms"] == 300,
          str(m.load_config()["scan_interval_ms"]))
    mode_win.interval_edit.setText("300.5")
    check("带小数的间隔不合法（红字提示）",
          mode_win.interval_hint.isVisible()
          and mode_win.interval_hint.text() == m.INTERVAL_INVALID_TEXT,
          mode_win.interval_hint.text())
    check("小数间隔不写配置文件", m.load_config()["scan_interval_ms"] == 300,
          str(m.load_config()["scan_interval_ms"]))
    mode_win.interval_edit.setText("9")
    check("小于 10 也不合法（红字仍在）",
          mode_win.interval_hint.isVisible() is True
          and m.load_config()["scan_interval_ms"] == 300)
    mode_win.interval_edit.setText("0")
    check("0 也不合法", mode_win.interval_hint.isVisible() is True
          and m.load_config()["scan_interval_ms"] == 300)
    mode_win.interval_edit.setText("abc")
    check("非法文字同样只提示红字", mode_win.interval_hint.isVisible() is True
          and m.load_config()["scan_interval_ms"] == 300)
    mode_win.on_interval_finished()
    check("失去焦点后自动复原（红字消失）",
          mode_win.interval_edit.text() == "300" and mode_win.interval_hint.isVisible() is False,
          mode_win.interval_edit.text())
    mode_win.nudge_interval(1)
    check("▲ 微调 +1 毫秒",
          mode_win.interval_edit.text() == "301" and m.load_config()["scan_interval_ms"] == 301,
          mode_win.interval_edit.text())
    mode_win.nudge_interval(-1)
    check("▼ 微调 -1 毫秒",
          mode_win.interval_edit.text() == "300" and m.load_config()["scan_interval_ms"] == 300,
          mode_win.interval_edit.text())
    mode_win.interval_edit.setText("10")
    check("最小 10 可以保存", m.load_config()["scan_interval_ms"] == 10,
          str(m.load_config()["scan_interval_ms"]))
    mode_win.nudge_interval(-1)
    check("微调不会低于 10",
          mode_win.interval_edit.text() == "10" and m.load_config()["scan_interval_ms"] == 10,
          mode_win.interval_edit.text())
    mode_win.interval_edit.setText("250")

    # 切换模式
    mode_win.mode_buttons["schedule"].setChecked(True)
    app.processEvents()
    check("切换到定时模式会写配置", m.load_config()["scan_mode"] == "schedule",
          str(m.load_config()["scan_mode"]))
    check("定时模式下显示时间点与时钟设置",
          mode_win.schedule_box.isVisible() and not mode_win.realtime_box.isVisible()
          and not mode_win.manual_box.isVisible())
    check("定时模式有“启动软件时整理桌面”（默认不勾选）",
          mode_win.organize_on_start_checkbox.text() == "启动软件时整理桌面"
          and mode_win.organize_on_start_checkbox.isChecked() is False)
    mode_win.mode_buttons["manual"].setChecked(True)
    app.processEvents()
    check("手动模式下只显示“启动软件时整理桌面”",
          mode_win.manual_box.isVisible() and not mode_win.schedule_box.isVisible()
          and not mode_win.realtime_box.isVisible())
    check("手动模式的复选框默认不勾选",
          mode_win.manual_organize_checkbox.isChecked() is False
          and mode_win.manual_organize_checkbox.text() == "启动软件时整理桌面")
    check("手动模式下没有时间点设置", mode_win.schedule_box.isVisible() is False)
    mode_win.mode_buttons["realtime"].setChecked(True)
    app.processEvents()
    check("可以切回实时模式", m.load_config()["scan_mode"] == "realtime")

    # 勾选“启动软件时整理桌面”
    mode_win.mode_buttons["manual"].setChecked(True)
    mode_win.manual_organize_checkbox.setChecked(True)
    check("勾选启动整理会写配置", m.load_config()["organize_on_start"] is True)
    mode_win.manual_organize_checkbox.setChecked(False)
    check("取消勾选也会写配置", m.load_config()["organize_on_start"] is False)

    # 时间点：添加 / 修改 / 去重 / 删除
    mode_win.mode_buttons["schedule"].setChecked(True)
    app.processEvents()
    check("默认没有时间点行", len(mode_win.schedule_rows) == 0, str(len(mode_win.schedule_rows)))
    check("没有时间点时给出提示", "不会执行" in mode_win.schedule_status_label.text(),
          mode_win.schedule_status_label.text())
    mode_win.add_schedule_time()
    check("添加时间点后有 1 行",
          len(mode_win.schedule_rows) == 1 and len(m.load_config()["schedule_times"]) == 1,
          str(m.load_config()["schedule_times"]))
    first_time = m.load_config()["schedule_times"][0]
    check("新时间点默认落在 07:00~22:30 之间", "07:00" <= first_time <= "22:30", first_time)
    mode_win.add_schedule_time()
    times = m.load_config()["schedule_times"]
    check("可以添加多个时间点", len(times) == 2 and len(set(times)) == 2, str(times))
    mode_win.schedule_rows[0]["edit"].setTime(m.QTime(9, 30))
    check("改时间会写进配置", m.load_config()["schedule_times"][0] == "09:30",
          str(m.load_config()["schedule_times"]))
    mode_win.schedule_rows[1]["edit"].setTime(m.QTime(9, 30))
    check("重复的时间点会被还原",
          m.load_config()["schedule_times"][1] != "09:30",
          str(m.load_config()["schedule_times"]))
    mode_win.delete_schedule_time(1)
    check("删除时间点", len(m.load_config()["schedule_times"]) == 1,
          str(m.load_config()["schedule_times"]))

    # 时钟设置
    check("时钟设置有系统时间/网络时间两个选项",
          [b.text() for b in mode_win.clock_buttons.values()] == ["系统时间", "网络时间"],
          str([b.text() for b in mode_win.clock_buttons.values()]))
    check("系统时间下显示当前时间",
          (mode_win._tick_clock() or True)
          and mode_win.clock_now_label.text().startswith("当前系统时间："),
          mode_win.clock_now_label.text())
    check("系统时间下不显示 NTP 设置", mode_win.network_clock_box.isVisible() is False)

    orig_ntp = m.query_ntp_time
    m.query_ntp_time = lambda *a, **k: (_ for _ in ()).throw(OSError("连不上测试服务器"))
    try:
        mode_win.clock_buttons["network"].setChecked(True)
        app.processEvents()
        check("切到网络时间会写配置", m.load_config()["clock_source"] == "network",
              str(m.load_config()["clock_source"]))
        check("网络时间下显示 NTP 服务器输入框", mode_win.network_clock_box.isVisible() is True)
        check("NTP 服务器默认是 ntp.aliyun.com",
              mode_win.ntp_edit.text() == m.DEFAULT_NTP_SERVER, mode_win.ntp_edit.text())
        mode_win.ntp_edit.setText("ntp.example.com")
        mode_win.on_ntp_server_edited()
        check("改 NTP 服务器会写配置",
              m.load_config()["network_time_server"] == "ntp.example.com",
              str(m.load_config()["network_time_server"]))
        for _ in range(80):
            app.processEvents()
            if not mode_win._clock.syncing:
                break
            _time.sleep(0.05)
        check("拿不到网络时间时回退系统时间并提示",
              bool(mode_win._clock.error) and "回退" in mode_win._clock.status_text(),
              mode_win._clock.status_text())
        check("回退时当前时间就是系统时间",
              abs((mode_win._clock.now() - datetime.datetime.now()).total_seconds()) < 60)

        # 校时成功时用网络时间
        clock = m.ClockService()
        m.query_ntp_time = lambda *a, **k: datetime.datetime.now() + datetime.timedelta(hours=1)
        clock.configure("network", "ntp.example.com")
        for _ in range(80):
            app.processEvents()
            if not clock.syncing:
                break
            _time.sleep(0.05)
        check("校时成功后按网络时间走",
              abs((clock.now() - (datetime.datetime.now() + datetime.timedelta(hours=1))).total_seconds()) < 90,
              str(clock.now()))
        check("校时成功的状态文字", "已同步" in clock.status_text(), clock.status_text())
    finally:
        m.query_ntp_time = orig_ntp
    mode_win.clock_buttons["system"].setChecked(True)
    app.processEvents()
    check("可以切回系统时间", m.load_config()["clock_source"] == "system")
    check("切回系统时间后隐藏 NTP 设置", mode_win.network_clock_box.isVisible() is False)

    # 密码作用范围：切换识别模式
    cfg = m.load_config()
    cfg["password"]["enabled"] = True
    cfg["password"]["hash"] = m.hash_password("abcd1234")
    cfg["password"]["scopes"] = {key: True for key, _ in m.PASSWORD_SCOPES}
    cfg["scan_mode"] = "realtime"
    m.save_config(cfg)
    mode_win.config = m.load_config()
    mode_win.refresh_password_scope_state()
    mode_win.refresh_scan_mode_state()
    asked_mode = []
    orig_ask = m.ask_admin_password
    m.ask_admin_password = lambda parent=None, scope="open", reason="": (
        asked_mode.append(scope), False)[1]
    try:
        mode_win.mode_buttons["schedule"].setChecked(True)
    finally:
        m.ask_admin_password = orig_ask
    check("切换识别模式要管理员密码", asked_mode == ["mode"], str(asked_mode))
    check("密码不对时不切换模式", m.load_config()["scan_mode"] == "realtime",
          str(m.load_config()["scan_mode"]))
    check("密码不对时单选项被还原", mode_win.mode_buttons["realtime"].isChecked() is True)
    m.ask_admin_password = lambda parent=None, scope="open", reason="": True
    try:
        mode_win.mode_buttons["schedule"].setChecked(True)
    finally:
        m.ask_admin_password = orig_ask
    check("密码通过后可以切换识别模式", m.load_config()["scan_mode"] == "schedule",
          str(m.load_config()["scan_mode"]))
    cfg = m.load_config()
    cfg["password"]["scopes"]["mode"] = False
    m.save_config(cfg)
    mode_win.config = m.load_config()
    asked_mode.clear()
    m.ask_admin_password = lambda *a, **k: (asked_mode.append("asked"), False)[1]
    try:
        mode_win.mode_buttons["manual"].setChecked(True)
    finally:
        m.ask_admin_password = orig_ask
    check("取消勾选作用范围后切换模式免密码",
          not asked_mode and m.load_config()["scan_mode"] == "manual", str(asked_mode))
    cfg = m.load_config()
    cfg["password"]["enabled"] = False
    m.save_config(cfg)
    mode_win.close()

    # ---------- 13c. 监控线程按模式工作 ----------
    _log("\n13c) 识别模式对监控线程的影响")
    org_a = Path(tmpdir) / "整理A"
    org_b = Path(tmpdir) / "整理B"
    org_a.mkdir(exist_ok=True)
    org_b.mkdir(exist_ok=True)
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(org_a), str(org_b)])
    cfg["schedule_times"] = []
    cfg["organize_on_start"] = False
    cfg["scan_mode"] = "realtime"
    cfg["scan_interval_ms"] = 400
    m.save_config(cfg)
    mode_monitor = m.DesktopMonitor()
    mode_monitor.apply_scan_settings()
    check("实时模式按检测间隔检测",
          mode_monitor.scan_timer.isActive() and mode_monitor.scan_timer.interval() == 400,
          f"{mode_monitor.scan_timer.isActive()} {mode_monitor.scan_timer.interval()}")
    check("实时模式不跑定时检查", mode_monitor.schedule_timer.isActive() is False)
    cfg = m.load_config()
    cfg["scan_mode"] = "schedule"
    cfg["schedule_times"] = ["07:30"]
    m.save_config(cfg)
    mode_monitor.apply_scan_settings()
    check("定时模式不做时刻检测", mode_monitor.scan_timer.isActive() is False)
    check("定时模式启动定时检查", mode_monitor.schedule_timer.isActive() is True)
    cfg = m.load_config()
    cfg["scan_mode"] = "manual"
    m.save_config(cfg)
    mode_monitor.apply_scan_settings()
    check("手动模式不做任何自动检测",
          not mode_monitor.scan_timer.isActive() and not mode_monitor.schedule_timer.isActive())
    check("定时/手动模式平时不扫描桌面", mode_monitor.active_scan_paths() == [],
          str(mode_monitor.active_scan_paths()))

    # 到时间点触发整理：一个目录整理干净了再整理下一个
    cfg = m.load_config()
    cfg["scan_mode"] = "schedule"
    cfg["clock_source"] = "system"
    cfg["schedule_times"] = [datetime.datetime.now().strftime("%H:%M")]
    m.save_config(cfg)
    mode_monitor.apply_scan_settings()
    mode_monitor.check_schedule()
    check("到时间点自动开始整理",
          mode_monitor.organize_active is True and mode_monitor.organize_path == str(org_a),
          f"{mode_monitor.organize_active} {mode_monitor.organize_path}")
    check("整理时只扫正在整理的那个目录",
          mode_monitor.active_scan_paths() == [str(org_a)],
          str(mode_monitor.active_scan_paths()))
    check("空目录会被判定为已经整理干净", mode_monitor.last_scan_found is False)
    fired_before = len(mode_monitor.schedule_fired)
    mode_monitor.check_schedule()
    check("同一分钟不会重复触发", len(mode_monitor.schedule_fired) == fired_before,
          str(mode_monitor.schedule_fired))
    mode_monitor.check_organize_progress()
    check("一个目录整理完后换下一个",
          mode_monitor.organize_active is True and mode_monitor.organize_path == str(org_b),
          str(mode_monitor.organize_path))
    mode_monitor.check_organize_progress()
    check("全部目录整理完后结束整理", mode_monitor.organize_active is False)
    check("整理结束后回到定时模式的定时器状态",
          mode_monitor.scan_timer.isActive() is False and mode_monitor.schedule_timer.isActive() is True)

    # 目录里还有文件时不会跳过
    shown = []

    def fake_show(path):
        shown.append(path)
        mode_monitor.stability_timer.stop()
        mode_monitor.busy = False
        mode_monitor.current_path = None
        mode_monitor.pending_paths = []
        mode_monitor.pending_set.clear()
        mode_monitor.background_window.hide()
        mode_monitor.waiting_hint.hide()

    mode_monitor.show_selector = fake_show
    stray = org_a / "乱七八糟.txt"
    stray.write_text("x", encoding="utf-8")
    mode_monitor.start_organize_run("测试整理")
    check("发现需要整理的文件会排队等提示",
          mode_monitor.current_path == str(stray) and mode_monitor.busy is True,
          f"{mode_monitor.current_path} {mode_monitor.busy}")
    deadline = _time.time() + 6
    while _time.time() < deadline and not shown:
        app.processEvents()
        _time.sleep(0.05)
    check("有需要整理的文件时会弹提示窗口", shown[:1] == [str(stray)], str(shown))
    # 后面的推进逻辑手动驱动，避免后台定时器插队
    mode_monitor.scan_timer.stop()
    mode_monitor.last_scan_found = True
    check("还有文件时不会跳到下一个目录", mode_monitor.organize_path == str(org_a),
          str(mode_monitor.organize_path))
    mode_monitor.check_organize_progress()
    check("文件没处理完时不换目录", mode_monitor.organize_path == str(org_a),
          str(mode_monitor.organize_path))
    stray.unlink()
    mode_monitor.scan_once()
    check("文件处理完后这个目录就算整理干净", mode_monitor.last_scan_found is False)
    mode_monitor.check_organize_progress()
    check("整理干净后自动换到下一个目录", mode_monitor.organize_path == str(org_b),
          str(mode_monitor.organize_path))
    mode_monitor.check_organize_progress()
    check("第二个目录也整理干净后结束", mode_monitor.organize_active is False)

    # 启动软件时整理桌面
    cfg = m.load_config()
    cfg["scan_mode"] = "realtime"
    cfg["organize_on_start"] = True
    m.save_config(cfg)
    realtime_monitor = m.DesktopMonitor()
    realtime_monitor.start()
    cfg = m.load_config()
    cfg["scan_mode"] = "manual"
    cfg["organize_on_start"] = True
    m.save_config(cfg)
    start_monitor = m.DesktopMonitor()
    start_monitor.start()
    check("启动瞬间先不整理（等界面就绪）", start_monitor.organize_active is False)
    deadline = _time.time() + 6
    while _time.time() < deadline and not start_monitor.organize_active:
        app.processEvents()
        _time.sleep(0.05)
    check("勾选后启动软件时自动整理一次",
          start_monitor.organize_active is True and start_monitor.organize_path == str(org_a),
          f"{start_monitor.organize_active} {start_monitor.organize_path}")
    check("实时模式即使勾选也不做启动整理", realtime_monitor.organize_active is False)
    deadline = _time.time() + 5
    while _time.time() < deadline and start_monitor.organize_active:
        app.processEvents()
        _time.sleep(0.05)
    check("启动整理会自己把两个空目录走完", start_monitor.organize_active is False)
    check("启动整理结束后停止轮询（手动模式不再检测）",
          start_monitor.scan_timer.isActive() is False,
          str(start_monitor.scan_timer.isActive()))

    # ---------- 13d. 托盘“立即整理” ----------
    _log("\n13d) 托盘：立即整理（仅非实时模式）")
    cfg = m.load_config()
    cfg["scan_mode"] = "realtime"
    cfg["schedule_times"] = []
    cfg["organize_on_start"] = False
    m.save_config(cfg)
    mode_monitor.apply_scan_settings()
    tray = m.TrayController(mode_monitor)
    messages = []
    tray.show_tray_message = lambda text, timeout=3000: messages.append(text)
    check("托盘菜单里有“立即整理”", tray.organize_action.text() == "立即整理",
          tray.organize_action.text())
    tray.refresh_tray_menu()
    check("实时模式下不显示“立即整理”", tray.organize_action.isVisible() is False)
    cfg = m.load_config()
    cfg["scan_mode"] = "manual"
    m.save_config(cfg)
    tray.refresh_tray_menu()
    check("非实时模式下显示“立即整理”", tray.organize_action.isVisible() is True)
    # 菜单每次弹出前会自动刷新（模式可能刚被改过）
    cfg = m.load_config()
    cfg["scan_mode"] = "realtime"
    m.save_config(cfg)
    tray.tray.contextMenu().aboutToShow.emit()
    check("弹出菜单时会自动刷新（实时模式隐藏）",
          tray.organize_action.isVisible() is False)
    cfg = m.load_config()
    cfg["scan_mode"] = "manual"
    m.save_config(cfg)
    tray.tray.contextMenu().aboutToShow.emit()
    check("弹出菜单时会自动刷新（手动模式显示）",
          tray.organize_action.isVisible() is True)
    check("点“立即整理”会马上开始整理",
          tray.start_organize_now() is True and mode_monitor.organize_active is True,
          str(mode_monitor.organize_active))
    check("开始时给了气泡提示", any("开始整理" in text for text in messages), str(messages))

    messages.clear()
    check("正在整理时再点不会重复启动", tray.start_organize_now() is False)
    check("正在整理时提示等一下",
          any("请等这一次整理完" in text for text in messages), str(messages))
    tray.refresh_tray_menu()
    check("正在整理时菜单项变成不可点的状态提示",
          tray.organize_action.isEnabled() is False and "正在整理" in tray.organize_action.text(),
          tray.organize_action.text())

    # 定时时间刚好撞上手动整理：不报错、不重复跑
    now_hhmm = datetime.datetime.now().strftime("%H:%M")
    cfg = m.load_config()
    cfg["scan_mode"] = "schedule"
    cfg["clock_source"] = "system"
    cfg["schedule_times"] = [now_hhmm]
    m.save_config(cfg)
    mode_monitor.apply_scan_settings()
    mode_monitor.check_schedule()
    check("定时到点撞上正在整理时不报错、不重新开一轮",
          mode_monitor.organize_active is True and mode_monitor.organize_reason == "立即整理",
          f"{mode_monitor.organize_active} {mode_monitor.organize_reason}")
    check("撞上的那个时间点记为已处理",
          any(point == now_hhmm for _day, point in mode_monitor.schedule_fired),
          str(mode_monitor.schedule_fired))
    mode_monitor.check_organize_progress()
    mode_monitor.check_organize_progress()
    check("撞车后手动整理照常跑完", mode_monitor.organize_active is False)
    check("手动整理跑完有完成提示",
          any("立即整理完成" in text for text in messages), str(messages))
    mode_monitor.check_schedule()
    check("同一分钟不会因为撞车再补跑一次", mode_monitor.organize_active is False)
    tray.refresh_tray_menu()
    check("整理结束后菜单项恢复可点",
          tray.organize_action.isEnabled() is True and tray.organize_action.text() == "立即整理")

    # 扩展情况：没有可用桌面目录、实时模式误点，都只提示不报错
    saved_valid = list(mode_monitor.valid_desktop_paths)
    mode_monitor.valid_desktop_paths = []
    messages.clear()
    check("没有可用桌面目录时点立即整理不报错", tray.start_organize_now() is False)
    check("提示没有可用桌面目录",
          any("没有可用的桌面目录" in text for text in messages), str(messages))
    mode_monitor.valid_desktop_paths = saved_valid
    cfg = m.load_config()
    cfg["scan_mode"] = "realtime"
    m.save_config(cfg)
    messages.clear()
    check("实时模式下误点也返回 False 不报错", tray.start_organize_now() is False)
    check("实时模式提示不需要手动整理",
          any("不需要手动整理" in text for text in messages), str(messages))

    # 13e) 菜单外观与顺序、左键也能弹菜单
    menu = tray.tray.contextMenu()
    actions = menu.actions()
    labels = [a.text() for a in actions]
    check("“立即整理”排在最上面",
          actions and actions[0] is tray.organize_action and labels[0] == "立即整理",
          str(labels))
    check("菜单顺序是 立即整理 / 打开设置 / 文件夹修复工具 / 分隔线 / 退出程序",
          labels == ["立即整理", "打开设置", "文件夹修复工具", "", "退出程序"]
          and actions[3].isSeparator(), str(labels))
    check("菜单套了美化样式（圆角、悬停高亮、分隔线）",
          "border-radius" in menu.styleSheet()
          and "QMenu::item:selected" in menu.styleSheet()
          and "QMenu::separator" in menu.styleSheet(),
          menu.styleSheet()[:60])
    check("菜单项带了图标",
          any(not a.icon().isNull() for a in (tray.organize_action,
                                              tray.settings_action,
                                              tray.folder_fix_action, tray.exit_action)),
          str([a.icon().isNull() for a in (tray.organize_action,
                                           tray.settings_action,
                                           tray.folder_fix_action, tray.exit_action)]))
    check("菜单有最小宽度（不会挤成一条）", menu.minimumWidth() >= 160,
          str(menu.minimumWidth()))
    # 菜单弹出前会自动刷新（比如正在整理时把“立即整理”置灰）
    cfg = m.load_config()
    cfg["scan_mode"] = "schedule"
    m.save_config(cfg)
    tray.monitor.organize_active = True
    menu.aboutToShow.emit()
    check("菜单弹出前自动刷新：正在整理时置灰",
          tray.organize_action.isEnabled() is False
          and "正在整理" in tray.organize_action.text(),
          tray.organize_action.text())
    tray.monitor.organize_active = False
    menu.aboutToShow.emit()
    check("菜单弹出前自动刷新：空闲时恢复可点",
          tray.organize_action.isEnabled() is True
          and tray.organize_action.text() == "立即整理",
          tray.organize_action.text())

    # 左键单击：稍等一下弹出菜单
    cfg = m.load_config()
    cfg["scan_mode"] = "manual"
    m.save_config(cfg)
    tray.on_activated(m.QSystemTrayIcon.Trigger)
    check("左键单击后会等一小会儿（先分辨是不是双击）",
          tray._menu_timer.isActive() is True)
    deadline = _time.time() + 4
    while _time.time() < deadline and not menu.isVisible():
        app.processEvents()
        _time.sleep(0.05)
    check("左键单击托盘图标能弹出菜单", menu.isVisible() is True)
    menu.close()
    app.processEvents()

    # 双击：不弹菜单，直接打开设置
    opened = []
    orig_open_settings = tray.open_settings
    tray.open_settings = lambda: opened.append("settings")
    try:
        tray.on_activated(m.QSystemTrayIcon.Trigger)
        tray.on_activated(m.QSystemTrayIcon.DoubleClick)
    finally:
        tray.open_settings = orig_open_settings
        menu.close()
        app.processEvents()
    check("双击会取消待弹出的菜单", tray._menu_timer.isActive() is False)
    check("双击仍然是打开设置", opened == ["settings"], str(opened))
    deadline = _time.time() + 0.4
    while _time.time() < deadline:
        app.processEvents()
        _time.sleep(0.05)
    check("双击之后不会又冒出菜单", menu.isVisible() is False)
    try:
        tray.tray.hide()
    except Exception:
        pass
    realtime_monitor.scan_timer.stop()
    mode_monitor.scan_timer.stop()
    mode_monitor.schedule_timer.stop()
    mode_monitor.organize_watch_timer.stop()
    start_monitor.organize_watch_timer.stop()
    realtime_monitor.focus_watchdog.stop()
    start_monitor.focus_watchdog.stop()
    mode_monitor.focus_watchdog.stop()

    # ---------- 14. 科目不限量 / 每行 5 个 / 触屏防误触 ----------
    _log("\n14) 科目不限量、每行 5 个、触屏防误触")
    from PyQt5.QtCore import QEvent as _QEvent, QPointF as _QPointF, QRect as _QRect, Qt as _Qt
    from PyQt5.QtCore import QSize as _QSize
    from PyQt5.QtGui import QMouseEvent as _QMouseEvent
    from PyQt5.QtGui import QTextCursor as _QTextCursor

    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())

    subj_win = m.SettingsWindow(monitor=None)
    check("默认 10 个科目", len(subj_win.subjects()) == 10, str(len(subj_win.subjects())))
    check("数量提示不再写“最多 10 个”",
          "最多" not in subj_win.subject_count_label.text(), subj_win.subject_count_label.text())
    check("添加科目按钮始终可用", subj_win.add_subject_btn.isEnabled() is True)
    check("重复的科目名不会通过校验", subj_win._validate_new_name("语文") is None)

    orig_input = m.text_input_box
    pending_names = []

    def fake_input(parent, title, label, initial=""):
        return pending_names.pop(0) if pending_names else None

    m.text_input_box = fake_input
    try:
        pending_names.append("语文")
        subj_win.add_subject()
        check("重名不会被加进科目表", len(m.load_config()["subjects"]) == 10,
              str(len(m.load_config()["subjects"])))
        pending_names.append("   ")
        subj_win.add_subject()
        check("空名称不会被加进科目表", len(m.load_config()["subjects"]) == 10,
              str(len(m.load_config()["subjects"])))
        for index in range(1, 6):
            pending_names.append(f"新科目X{index}")
            subj_win.add_subject()
        check("一直加也不拦（10 → 15 个）", len(m.load_config()["subjects"]) == 15,
              str(len(m.load_config()["subjects"])))
        check("新科目都写进了配置",
              all(f"新科目X{i}" in [s["name"] for s in m.load_config()["subjects"]]
                  for i in range(1, 6)))
    finally:
        m.text_input_box = orig_input
    app.processEvents()
    check("科目表跟着刷新到 15 行", subj_win.subject_table.rowCount() == 15,
          str(subj_win.subject_table.rowCount()))
    subj_win.close()

    # 主界面排布：每行 5 个，排满一行再排下一行
    f_path = str(desktop / "f.txt")
    sel_many = m.SubjectSelector(f_path, m.BackgroundWindow(), None)
    sel_many.show()
    app.processEvents()
    check("15 个启用科目渲染 15 个格子", len(sel_many.subject_widgets) == 15,
          str(len(sel_many.subject_widgets)))
    positions = [sel_many.scroll_layout.getItemPosition(i)[:2]
                 for i in range(sel_many.scroll_layout.count())]
    expected_positions = [(0, c) for c in range(5)] + [(1, c) for c in range(5)] + \
                         [(2, c) for c in range(5)]
    check("排满一行再排下一行（每行 5 个）", positions == expected_positions, str(positions))
    check("可视行数最多 2 行", sel_many._visible_grid_rows() == 2,
          str(sel_many._visible_grid_rows()))
    check("超过 10 个时内容比可视区高（需要滑动条）",
          sel_many.scroll_widget.minimumHeight()
          > sel_many._grid_content_height(sel_many._visible_grid_rows()),
          f"{sel_many.scroll_widget.minimumHeight()} vs "
          f"{sel_many._grid_content_height(sel_many._visible_grid_rows())}")

    # 10 个（2 行）刚好，不需要滑动
    cfg = m.load_config()
    for index, item in enumerate(cfg["subjects"]):
        item["enabled"] = index < 10
    m.save_config(cfg)
    sel_ten = m.SubjectSelector(f_path, m.BackgroundWindow(), None)
    sel_ten.show()
    app.processEvents()
    check("10 个科目刚好两行",
          sel_ten._visible_grid_rows() == 2 and m.subject_grid_rows(10) == 2)
    check("10 个科目内容不超过可视高度（不触发滑动条）",
          sel_ten.scroll_widget.minimumHeight()
          <= sel_ten._grid_content_height(sel_ten._visible_grid_rows()) + 1,
          f"{sel_ten.scroll_widget.minimumHeight()} vs "
          f"{sel_ten._grid_content_height(sel_ten._visible_grid_rows())}")

    # 换一个“1080p 屏幕”验证真实滚动条行为
    real_geometry = m.primary_screen_geometry
    m.primary_screen_geometry = lambda: _QRect(0, 0, 1920, 1080)
    try:
        sel_ten._sync_window_height()
        sel_many._sync_window_height()
        app.processEvents()
        check("1080p 屏幕上 10 个科目不出现竖直滚动条",
              sel_ten.scroll_area.verticalScrollBar().isVisible() is False,
              f"窗高{sel_ten.height()} 视口{sel_ten.scroll_area.viewport().height()} "
              f"内容{sel_ten.scroll_widget.minimumHeight()}")
        check("1080p 屏幕上 15 个科目出现竖直滚动条",
              sel_many.scroll_area.verticalScrollBar().isVisible() is True,
              f"窗高{sel_many.height()} 视口{sel_many.scroll_area.viewport().height()} "
              f"内容{sel_many.scroll_widget.minimumHeight()}")
    finally:
        m.primary_screen_geometry = real_geometry
        sel_ten._sync_window_height()
        sel_many._sync_window_height()
        app.processEvents()

    # 防误触：只有“点一下”才算选中
    selected = []
    cell = sel_ten.subject_widgets[0]
    cell_subject = cell.subject
    sel_ten.select_subject = lambda subject: selected.append(subject)

    def _press(x, y):
        return _QMouseEvent(_QEvent.MouseButtonPress, _QPointF(x, y),
                            _Qt.LeftButton, _Qt.LeftButton, _Qt.NoModifier)

    def _move(x, y):
        return _QMouseEvent(_QEvent.MouseMove, _QPointF(x, y),
                            _Qt.NoButton, _Qt.LeftButton, _Qt.NoModifier)

    def _release(x, y):
        return _QMouseEvent(_QEvent.MouseButtonRelease, _QPointF(x, y),
                            _Qt.LeftButton, _Qt.LeftButton, _Qt.NoModifier)

    cell.mousePressEvent(_press(60, 60))
    check("只按下还没抬起时不算选中", selected == [], str(selected))
    cell.mouseReleaseEvent(_release(60, 60))
    check("点一下（按下抬起位置相同）才算选中",
          selected == [cell_subject], str(selected))

    selected.clear()
    cell.mousePressEvent(_press(60, 60))
    cell.mouseMoveEvent(_move(60, 140))
    cell.mouseReleaseEvent(_release(60, 140))
    check("按下后滑走再抬起 → 不选中", selected == [], str(selected))

    selected.clear()
    cell.mousePressEvent(_press(60, 60))
    cell.mouseMoveEvent(_move(60, 300))
    cell.mouseReleaseEvent(_release(60, 60))
    check("中途滑过页面（抬起位置又回到原处）→ 不选中", selected == [], str(selected))

    selected.clear()
    bar = sel_ten.scroll_area.verticalScrollBar()
    cell.mousePressEvent(_press(60, 60))
    bar.setValue(bar.value() + 40)
    cell.mouseReleaseEvent(_release(60, 60))
    check("按下期间页面被滚动过 → 不选中", selected == [], str(selected))

    selected.clear()
    cell.mousePressEvent(_press(60, 60))
    cell.mouseReleaseEvent(_release(60, 200))
    check("抬起时手指已经移出很远 → 不选中", selected == [], str(selected))

    selected.clear()
    cell.mousePressEvent(_press(60, 60))
    cell.mouseReleaseEvent(_release(-30, -30))
    check("抬起位置在格子外面 → 不选中", selected == [], str(selected))

    check("格子上的图标和文字不吃鼠标事件（统一由格子判断）",
          all(child.testAttribute(_Qt.WA_TransparentForMouseEvents)
              for child in cell.findChildren(QLabel)),
          str([child.testAttribute(_Qt.WA_TransparentForMouseEvents)
               for child in cell.findChildren(QLabel)]))
    check("格子是专用控件（能区分点击和滑动）",
          isinstance(cell, m.SubjectCell) and cell.MOVE_TOLERANCE > 0)
    check("触屏上下滑动仍然由滚动区处理",
          isinstance(sel_ten.scroll_area, m.TouchScrollArea))
    # QWidget 子类不开 WA_StyledBackground 的话，样式表里的边框根本不会画出来
    cell_img = sel_ten.subject_widgets[0].grab().toImage()
    check("科目格子的细线边框真的画出来了",
          sel_ten.subject_widgets[0].testAttribute(_Qt.WA_StyledBackground)
          and cell_img.pixelColor(cell_img.width() // 2, 0).name()
          != cell_img.pixelColor(cell_img.width() // 2, cell_img.height() // 2).name(),
          f"边={cell_img.pixelColor(cell_img.width() // 2, 0).name()} "
          f"里={cell_img.pixelColor(cell_img.width() // 2, cell_img.height() // 2).name()}")
    sel_ten.close()
    sel_many.close()

    # ---------- 14b. 弹窗出现时“凭空亮着”的悬停高亮要清掉 ----------
    _log("\n14b) 弹窗出来时残留在光标下面的高亮")
    from PyQt5.QtCore import QPoint as _QPoint
    from PyQt5.QtGui import QCursor as _QCursor

    hl_file = Path(tmpdir) / "高亮测试.txt"
    hl_file.write_text("x", encoding="utf-8")

    def _border_color(cell):
        img = cell.grab().toImage()
        return img.pixelColor(img.width() // 2, 0).name()

    sel_hl = m.SubjectSelector(str(hl_file), m.BackgroundWindow(), None)
    sel_hl.show()
    app.processEvents()
    check("文件移动提示弹出来后开始持续压着高亮",
          sel_hl._watching_highlight is True
          and sel_hl._highlight_timer is not None
          and sel_hl._highlight_timer.isActive() is True
          and sel_hl._highlight_watch_timer is not None
          and 0 < m.HIGHLIGHT_CLEAR_INTERVAL_MS <= m.HIGHLIGHT_WATCH_MS <= 3000
          and m.HIGHLIGHT_MOVE_TOLERANCE >= 2,
          f"{m.HIGHLIGHT_CLEAR_INTERVAL_MS} / {m.HIGHLIGHT_WATCH_MS} / "
          f"{m.HIGHLIGHT_MOVE_TOLERANCE}")
    hover_cell = sel_hl.subject_widgets[0]

    # 弹窗正好出现在光标（触屏时就是手指抬起的位置）下面：系统会补一条“鼠标停在这儿”，
    # 而且可能反复补 —— 这些都要被压掉，不能清一下就算完
    for _round in range(3):
        QApplication.sendEvent(hover_cell, _QMouseEvent(
            _QEvent.MouseMove, _QPointF(20, 20), _QPointF(20, 20), _QPointF(20, 20),
            _Qt.NoButton, _Qt.NoButton, _Qt.NoModifier,
            _Qt.MouseEventSynthesizedBySystem))
        QApplication.sendEvent(hover_cell, _QEvent(_QEvent.Enter))
        QApplication.sendEvent(sel_hl.settings_btn, _QEvent(_QEvent.Enter))
        app.processEvents()
    check("系统反复补的那一处悬停一直被压着（格子和按钮都不亮）",
          hover_cell.testAttribute(_Qt.WA_UnderMouse) is False
          and sel_hl.settings_btn.testAttribute(_Qt.WA_UnderMouse) is False
          and _border_color(hover_cell) != "#0a58ca",
          f"边框={_border_color(hover_cell)}")
    check("压着的时候还在盯着（不是清一次就收手）",
          sel_hl._watching_highlight is True)

    # 定时器每次到点也清一遍（光标没动就一直压）
    cleared = sel_hl.highlight_tick()
    check("定时清理也按“光标没动就继续压”来",
          cleared >= 0 and sel_hl._watching_highlight is True, str(cleared))

    # 光标动过 = 真的在用鼠标：立刻收手，之后不再干涉
    sel_hl._highlight_origin = _QCursor.pos() + _QPoint(120, 120)
    check("光标移开后不再压制", sel_hl.highlight_tick() == 0
          and sel_hl._watching_highlight is False)

    # 收手之后，悬停照常（不影响正常使用）
    QApplication.sendEvent(hover_cell, _QEvent(_QEvent.Enter))
    app.processEvents()
    check("停止压制后，悬停高亮照常出现（蓝色边框）",
          hover_cell.testAttribute(_Qt.WA_UnderMouse) is True
          and _border_color(hover_cell) == "#0a58ca",
          f"边框={_border_color(hover_cell)}")

    removed = sel_hl.clear_stale_highlight()
    app.processEvents()
    check("手动清一次也能把已经亮着的高亮清掉",
          removed >= 1 and hover_cell.testAttribute(_Qt.WA_UnderMouse) is False
          and _border_color(hover_cell) != "#0a58ca",
          f"清理 {removed} 个，边框={_border_color(hover_cell)}")

    # 用户真按下去（触屏点一下也算）：立刻不干涉，按下的效果留给他
    sel_hl3 = m.SubjectSelector(str(hl_file), m.BackgroundWindow(), None)
    sel_hl3.show()
    app.processEvents()
    sel_hl3.eventFilter(sel_hl3.settings_btn, _QMouseEvent(
        _QEvent.MouseButtonPress, _QPointF(5, 5), _Qt.LeftButton,
        _Qt.LeftButton, _Qt.NoModifier))
    check("用户一按下就不再压制（触屏点按钮的高亮保留）",
          sel_hl3._watching_highlight is False)
    sel_hl3.stop_highlight_watch()
    sel_hl3.close()

    sel_hl2 = m.SubjectSelector(str(hl_file), m.BackgroundWindow(), None)
    sel_hl2.show()
    app.processEvents()
    clicked = []
    sel_hl2.select_subject = lambda subject: clicked.append(subject)
    hl_cell = sel_hl2.subject_widgets[0]
    sel_hl2.stop_highlight_watch()
    QApplication.sendEvent(hl_cell, _QEvent(_QEvent.Enter))
    app.processEvents()
    hl_cell.mousePressEvent(
        _QMouseEvent(_QEvent.MouseButtonPress, _QPointF(60, 60),
                     _Qt.LeftButton, _Qt.LeftButton, _Qt.NoModifier))
    hl_cell.mouseReleaseEvent(
        _QMouseEvent(_QEvent.MouseButtonRelease, _QPointF(60, 60),
                     _Qt.LeftButton, _Qt.LeftButton, _Qt.NoModifier))
    check("清理高亮只动外观：点一下格子照样能选中",
          clicked == [hl_cell.subject], str(clicked))

    sel_hl.close()
    sel_hl2.close()
    check("窗口关掉后不再压制、定时器也停了",
          sel_hl._watching_highlight is False
          and (sel_hl._highlight_timer is None
               or sel_hl._highlight_timer.isActive() is False)
          and sel_hl2._watching_highlight is False)

    # ---------- 15. 同名文件（夹）冲突处理 ----------
    _log("\n15) 目标里已有同名文件（夹）时的处理")
    work = Path(tmpdir) / "冲突测试"
    target = work / "语文目标"
    target.mkdir(parents=True, exist_ok=True)

    # 15a) 重命名序号
    (target / "笔记.txt").write_text("old", encoding="utf-8")
    check("同名文件会生成 名字 (2).txt",
          Path(m.unique_destination_path(str(target), "笔记.txt")) == target / "笔记 (2).txt",
          m.unique_destination_path(str(target), "笔记.txt"))
    (target / "笔记 (2).txt").write_text("x", encoding="utf-8")
    check("已经占用就继续往后排",
          Path(m.unique_destination_path(str(target), "笔记.txt")) == target / "笔记 (3).txt")
    check("文件夹重命名不带扩展名",
          Path(m.unique_destination_path(str(target), "视频", True)) == target / "视频 (2)",
          m.unique_destination_path(str(target), "视频", True))

    # 15b) 带箭头 → 的选择框
    probe_dialog = m.CommandLinkDialog(
        None, "测试标题", "说明文字",
        [("a", "合并文件夹", "把内容合并进去"),
         ("b", "重命名后移入", "换个名字再移进去")],
    )
    check("选择框用的是 → 大选项（不是右下角小按钮）",
          len(probe_dialog.link_buttons) == 2
          and all(isinstance(b, m.CommandLinkButton) for b in probe_dialog.link_buttons))
    check("选项带箭头 →",
          all(any(label.text() == "→" for label in btn.findChildren(QLabel))
              for btn in probe_dialog.link_buttons))
    check("每个选项都能写标题 + 说明",
          all(len(btn.findChildren(QLabel)) >= 3 for btn in probe_dialog.link_buttons),
          str([len(btn.findChildren(QLabel)) for btn in probe_dialog.link_buttons]))
    link_probe = m.CommandLinkButton("k", "标题", "说明")
    link_probe.resize(560, 80)
    link_probe.show()
    app.processEvents()
    link_img = link_probe.grab().toImage()
    check("选项框画出了边框（不是一片白）",
          link_probe.testAttribute(m.Qt.WA_StyledBackground)
          and link_img.pixelColor(link_img.width() // 2, 0).name()
          != link_img.pixelColor(link_img.width() // 2, link_img.height() // 2).name(),
          f"边={link_img.pixelColor(link_img.width() // 2, 0).name()} "
          f"里={link_img.pixelColor(link_img.width() // 2, link_img.height() // 2).name()}")
    link_probe.close()
    probe_dialog.link_buttons[1].clicked.emit("b")
    check("点选项会带回对应的 key", probe_dialog.choice == "b", str(probe_dialog.choice))
    probe_dialog.close()
    cancel_dialog = m.CommandLinkDialog(None, "t", "x", [("a", "A", "a")])
    cancel_dialog.reject()
    check("取消时没有选择", cancel_dialog.choice is None)
    cancel_dialog.close()

    # 15c) 冲突时给出的选项
    ask_calls = []
    orig_ask = m.CommandLinkDialog.ask

    def fake_ask(parent, title, text, options, **kwargs):
        ask_calls.append({
            "title": title, "text": text,
            "keys": [opt[0] for opt in options],
            "titles": [opt[1] for opt in options],
        })
        return m.CommandLinkDialog.ask_reply

    m.CommandLinkDialog.ask = staticmethod(fake_ask)

    def conflict_case(name, is_dir, dest_is_dir, reply):
        """造一个“目标里已有同名项”的场景，返回 (decision, 最后一次询问)。"""
        desk = work / "桌面"
        desk.mkdir(exist_ok=True)
        src = desk / name
        if is_dir:
            src.mkdir(parents=True, exist_ok=True)
        else:
            src.write_text("new", encoding="utf-8")
        existing = target / name
        if dest_is_dir:
            existing.mkdir(parents=True, exist_ok=True)
        elif not existing.exists():
            existing.write_text("old", encoding="utf-8")
        selector = m.SubjectSelector(str(src), m.BackgroundWindow(), None)
        selector.config["subject_paths"]["语文"] = str(target)
        selector.selected_subject = "语文"
        ask_calls.clear()
        m.CommandLinkDialog.ask_reply = reply
        decision = selector.resolve_move_conflict(str(target))
        selector.close()
        return decision, (ask_calls[-1] if ask_calls else None)

    try:
        # 文件夹 vs 文件夹
        decision, asked = conflict_case("视频A", True, True, "merge")
        check("文件夹撞名时可以选择合并",
              decision == (str(target / "视频A"), "merge"), str(decision))
        check("合并选项的说明写得多一点（标题 + 长说明）",
              asked and asked["keys"] == ["merge", "rename", "replace"]
              and len(asked["titles"]) == 3, str(asked))
        check("弹窗标题用“文件（夹）”这种说法，不写口语的“东西”",
              asked and "东西" not in asked["title"] and "文件（夹）" in asked["title"]
              and "东西" not in asked["text"], str(asked))
        decision, asked = conflict_case("视频B", True, True, "rename")
        check("文件夹撞名时可以重命名后移入",
              decision == (str(target / "视频B (2)"), "move"), str(decision))
        decision, asked = conflict_case("视频C", True, True, "replace")
        check("文件夹撞名时可以删除并替换",
              decision == (str(target / "视频C"), "replace"), str(decision))
        decision, asked = conflict_case("视频D", True, True, None)
        check("取消时不移动", decision is None, str(decision))
        # 文件 vs 文件
        decision, asked = conflict_case("报告A.txt", False, False, "rename")
        check("文件撞名时可以重命名（保留后缀）",
              decision == (str(target / "报告A (2).txt"), "move"), str(decision))
        check("文件撞名只给“重命名 / 替换”两个选项",
              asked and asked["keys"] == ["rename", "replace"], str(asked))
        decision, asked = conflict_case("报告B.txt", False, False, "replace")
        check("文件撞名时可以替换", decision == (str(target / "报告B.txt"), "replace"),
              str(decision))
        # 类型不一样
        decision, asked = conflict_case("混合A", True, False, "rename")
        check("一个是文件一个是文件夹时也能重命名移入",
              decision == (str(target / "混合A (2)"), "move"), str(decision))
        check("类型不一样时文字说清楚谁是谁、也没有口语词",
              asked and "文件" in asked["text"] and "文件夹" in asked["text"]
              and "东西" not in asked["text"] and "文件夹里已经有同名的文件" in asked["text"],
              str(asked))
        decision, asked = conflict_case("混合B", False, True, "rename")
        check("反过来（桌面是文件、目标里是文件夹）也说得对",
              decision == (str(target / "混合B (2)"), "move")
              and "文件夹里已经有同名的文件夹" in asked["text"], str(asked))
        # 没有冲突
        clean = work / "桌面" / "没冲突.txt"
        clean.write_text("new", encoding="utf-8")
        selector = m.SubjectSelector(str(clean), m.BackgroundWindow(), None)
        decision = selector.resolve_move_conflict(str(target))
        selector.close()
        check("没有同名时直接移动", decision == (str(target / "没冲突.txt"), "move"),
              str(decision))
    finally:
        m.CommandLinkDialog.ask = orig_ask

    # 15d) 真正的移动：四种处理方式
    def run_mover(src, dest, mode="move"):
        results = []
        mover = m.FileMoverThread(str(src), str(dest), mode)
        mover.finished.connect(
            lambda ok, s, d, msg: results.append({"ok": ok, "src": s, "dest": d, "msg": msg}))
        mover.run()
        return mover, (results[0] if results else None)

    # 普通移动
    plain_src = work / "普通.txt"
    plain_src.write_text("hello", encoding="utf-8")
    plain_dest = target / "普通.txt"
    _mover, result = run_mover(plain_src, plain_dest, "move")
    check("普通移动：文件到位、桌面原件消失",
          result["ok"] and plain_dest.read_text(encoding="utf-8") == "hello"
          and not plain_src.exists(), str(result))

    # 替换文件
    keep_dest = target / "替换.txt"
    keep_dest.write_text("OLD", encoding="utf-8")
    replace_src = work / "替换.txt"
    replace_src.write_text("NEW", encoding="utf-8")
    _mover, result = run_mover(replace_src, keep_dest, "replace")
    check("替换文件：内容换成新的、桌面原件消失",
          result["ok"] and keep_dest.read_text(encoding="utf-8") == "NEW"
          and not replace_src.exists(), str(result))
    check("替换后没有留下临时文件",
          not (target / "替换.txt.整理助手临时").exists())

    # 替换文件夹
    old_dir = target / "替换夹"
    old_dir.mkdir(exist_ok=True)
    (old_dir / "旧.txt").write_text("old", encoding="utf-8")
    new_dir = work / "替换夹"
    new_dir.mkdir(exist_ok=True)
    (new_dir / "新.txt").write_text("new", encoding="utf-8")
    _mover, result = run_mover(new_dir, old_dir, "replace")
    check("替换文件夹：旧内容被替换成新内容",
          result["ok"] and (old_dir / "新.txt").is_file() and not (old_dir / "旧.txt").exists()
          and not new_dir.exists(), str(result))
    check("替换文件夹后没有残留临时目录",
          not (target / "替换夹.整理助手临时").exists())

    # 合并文件夹
    merge_target = target / "合并夹"
    merge_target.mkdir(exist_ok=True)
    (merge_target / "都有.txt").write_text("target", encoding="utf-8")
    (merge_target / "只目标有.txt").write_text("t", encoding="utf-8")
    (merge_target / "子夹").mkdir(exist_ok=True)
    (merge_target / "子夹" / "两边都有.txt").write_text("t", encoding="utf-8")
    merge_src = work / "合并夹"
    merge_src.mkdir(exist_ok=True)
    (merge_src / "都有.txt").write_text("source", encoding="utf-8")
    (merge_src / "只来源有.txt").write_text("s", encoding="utf-8")
    (merge_src / "子夹").mkdir(exist_ok=True)
    (merge_src / "子夹" / "两边都有.txt").write_text("s", encoding="utf-8")
    (merge_src / "子夹" / "子夹独有.txt").write_text("s", encoding="utf-8")
    merge_mover, result = run_mover(merge_src, merge_target, "merge")
    check("合并：两边独有的文件都在",
          result["ok"] and (merge_target / "只目标有.txt").is_file()
          and (merge_target / "只来源有.txt").is_file(), str(result))
    check("合并：同名文件不覆盖，自动改名保存",
          (merge_target / "都有.txt").read_text(encoding="utf-8") == "target"
          and (merge_target / "都有 (2).txt").read_text(encoding="utf-8") == "source",
          str(sorted(p.name for p in merge_target.iterdir())))
    check("合并：子文件夹里的同名文件同理",
          (merge_target / "子夹" / "两边都有.txt").read_text(encoding="utf-8") == "t"
          and (merge_target / "子夹" / "两边都有 (2).txt").read_text(encoding="utf-8") == "s"
          and (merge_target / "子夹" / "子夹独有.txt").is_file())
    check("合并：桌面上的原文件夹已删除", not merge_src.exists())
    check("合并：记录了新写进去的路径（失败时用来回滚）",
          len(merge_mover.merged_paths) >= 2, str(merge_mover.merged_paths))

    # 失败回滚：源不存在时不能破坏目标里原有的东西
    safe_dest = target / "安全.txt"
    safe_dest.write_text("KEEP", encoding="utf-8")
    _mover, result = run_mover(work / "根本不存在.txt", safe_dest, "replace")
    check("替换失败时目标里原有的文件不动",
          result["ok"] is False and safe_dest.read_text(encoding="utf-8") == "KEEP",
          str(result))
    check("替换失败时不留临时文件",
          not (target / "安全.txt.整理助手临时").exists())

    # 15e) 选择科目后真的走完整流程（撞名 → 重命名）
    flow_target = work / "流程目标"
    flow_target.mkdir(exist_ok=True)
    (flow_target / "流程.txt").write_text("old", encoding="utf-8")
    flow_src = work / "流程.txt"
    flow_src.write_text("new", encoding="utf-8")
    cfg = m.load_config()
    cfg["subject_paths"]["语文"] = str(flow_target)
    m.save_config(cfg)
    flow_selector = m.SubjectSelector(str(flow_src), m.BackgroundWindow(), None)
    flow_done = []
    flow_selector.show_completion_dialog = \
        lambda dest_path, allow_undo=True: flow_done.append((dest_path, allow_undo))
    m.CommandLinkDialog.ask = staticmethod(lambda *a, **k: "rename")
    try:
        flow_selector.select_subject("语文")
        deadline = _time.time() + 8
        while _time.time() < deadline and not flow_done:
            app.processEvents()
            _time.sleep(0.05)
    finally:
        m.CommandLinkDialog.ask = orig_ask
    check("撞名选“重命名”后文件真的移进去了",
          flow_done and Path(flow_done[0][0]) == flow_target / "流程 (2).txt"
          and (flow_target / "流程 (2).txt").read_text(encoding="utf-8") == "new",
          str(flow_done))
    check("原有的同名文件没有被覆盖",
          (flow_target / "流程.txt").read_text(encoding="utf-8") == "old")
    check("重命名移动仍然可以撤销", flow_done and flow_done[0][1] is True, str(flow_done))
    flow_selector.close()

    merge_dialog = m.CompletionDialog("x", str(flow_target), origin_path=str(flow_src),
                                      allow_undo=False)
    check("合并移动的完成窗口禁用撤销并给出说明",
          merge_dialog.undo_btn.isEnabled() is False
          and "合并" in merge_dialog.undo_btn.toolTip(), merge_dialog.undo_btn.toolTip())
    merge_dialog.close()

    # 15f) 进度条显示总体进度，不是单个文件的进度
    multi_src = work / "多文件"
    multi_src.mkdir(exist_ok=True)
    for index in range(3):
        (multi_src / f"第{index + 1}个.bin").write_bytes(b"x" * (200 * 1024))
    multi_dest = target / "多文件"
    progress_values = []
    multi_mover = m.FileMoverThread(str(multi_src), str(multi_dest), "move")
    multi_mover.progress_update.connect(progress_values.append)
    multi_mover.run()
    check("多文件时进度是总体进度（一路往上、不回头）",
          len(progress_values) > 5 and progress_values == sorted(progress_values),
          str(progress_values[:10]) + " ... " + str(progress_values[-5:]))
    check("进度能走到 100",
          progress_values and progress_values[-1] == 100, str(progress_values[-3:]))
    check("中途进度超过单个文件的比例（说明按总量算，不是按当前文件）",
          any(55 <= value < 100 for value in progress_values),
          str(progress_values[-8:]))
    check("多文件也真的搬完了",
          (multi_dest / "第1个.bin").is_file() and (multi_dest / "第3个.bin").is_file()
          and not multi_src.exists())

    # 撤销时同样按总体进度走
    undo_progress = []
    undo_mover = m.FileMoverThread(str(multi_dest), str(multi_src), "move")
    undo_mover.progress_update.connect(undo_progress.append)
    undo_mover.run()
    check("撤销移动的进度也是总体进度",
          len(undo_progress) > 3 and undo_progress == sorted(undo_progress)
          and undo_progress[-1] == 100, str(undo_progress[:6]))

    # ---------- 16. “科目”设置页触屏上下滑动 ----------
    _log("\n16) 设置里的“科目”页支持触屏上下滑动")
    touch_win = m.SettingsWindow(monitor=None)
    touch_win.show()
    app.processEvents()
    table = touch_win.subject_table
    check("科目表用的是支持触摸的表格控件",
          isinstance(table, m.TouchTableWidget)
          and isinstance(table._touch, m.TouchScrollGesture))
    check("表格的视口接受触摸事件",
          table.viewport().testAttribute(_Qt.WA_AcceptTouchEvents) is True)
    check("表格有可滚动的范围（10 个科目）",
          table.verticalScrollBar().maximum() > 0,
          str(table.verticalScrollBar().maximum()))

    class _FakePoint:
        def __init__(self, y):
            self._y = y

        def pos(self):
            return _QPointF(0, self._y)

    class _FakeTouchEvent:
        def __init__(self, kind, y=None):
            self._kind = kind
            self._y = y
            self.accepted = False

        def type(self):
            return self._kind

        def touchPoints(self):
            return [] if self._y is None else [_FakePoint(self._y)]

        def accept(self):
            self.accepted = True

    bar = table.verticalScrollBar()
    check("表格滚动条是按像素滚动（不是一行一格）",
          table.verticalScrollMode() == table.ScrollPerPixel,
          str(table.verticalScrollMode()))
    bar.setValue(bar.minimum())
    start_value = bar.value()
    check("表格接住了手指按下（开始滑动）",
          table.viewportEvent(_FakeTouchEvent(_QEvent.TouchBegin, 300)) is True)
    table.viewportEvent(_FakeTouchEvent(_QEvent.TouchUpdate, 240))
    moved = bar.value() - start_value
    check("手指滑多少就滚多少（不是一动就到底）",
          55 <= moved <= 65, f"手指滑 60 像素，滚动条动了 {moved}")
    check("一次滑动不会直接冲到最下面",
          bar.value() < bar.maximum(),
          f"value={bar.value()} max={bar.maximum()}")
    start_value = bar.value()
    table.viewportEvent(_FakeTouchEvent(_QEvent.TouchUpdate, 180))
    check("继续滑动继续跟手（再过 60 像素就再多滚 60）",
          55 <= bar.value() - start_value <= 65,
          f"{start_value} -> {bar.value()}")
    table.viewportEvent(_FakeTouchEvent(_QEvent.TouchEnd))
    check("手指抬起后结束滑动", table._touch.scrolling is False)

    # 两根手指（缩放之类）不参与滚动
    bar.setValue(bar.minimum())
    before_multi = bar.value()
    table.viewportEvent(_FakeTouchEvent(_QEvent.TouchBegin, 300))
    table.viewportEvent(_FakeTouchEvent(_QEvent.TouchUpdate, None))
    check("多指触摸不滚动表格", bar.value() == before_multi, str(bar.value()))
    check("多指时状态被清掉", table._touch.scrolling is False)

    # 其它标签页的滚动区也是同一套手势
    general_scroll = touch_win.tabs.widget(0)
    check("其它标签页的滚动区同样支持触摸滑动",
          isinstance(general_scroll, m.TouchScrollArea)
          and isinstance(general_scroll._touch, m.TouchScrollGesture))
    touch_win.close()

    # ---------- 17. 背景图设置 ----------
    _log("\n17) 其他设置最上面的“背景图”")
    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())

    # 17a) 配置层
    cfg = m.load_config()
    check("配置里有 background_image", "background_image" in cfg, str(sorted(cfg)))
    check("默认背景图在配置里只记文件名（打包/换目录都不会失效）",
          cfg["background_image"] == m.default_background_setting() == "background.png",
          cfg["background_image"])
    app_bg = Path(m.APP_DIR) / "background.png"
    app_bg.write_bytes(b"fake-png")
    check("默认背景图解析出来就是软件目录里的 background.png",
          os.path.normcase(m.background_image_of(cfg))
          == os.path.normcase(str(app_bg)),
          m.background_image_of(cfg))
    check("默认背景图就是软件目录下的 background.png",
          os.path.normcase(m.default_background_image())
          == os.path.normcase(str(app_bg)),
          m.default_background_image())

    # 软件目录没有 → 用 exe 内部（临时目录）那张；两处都没有 → 未设置（空串）
    packed_dir = Path(tmpdir) / "假的exe内部目录"
    packed_dir.mkdir(exist_ok=True)
    packed_bg = packed_dir / "background.png"
    packed_bg.write_bytes(b"fake-png")
    app_bg.unlink()
    real_resource_path = m.resource_path
    m.resource_path = lambda name: (packed_bg if name == m.BACKGROUND_IMAGE_NAME
                                    else real_resource_path(name))
    try:
        check("软件目录没有背景图时，用 exe 内部那张",
              os.path.normcase(m.default_background_image())
              == os.path.normcase(str(packed_bg)),
              m.default_background_image())
        packed_bg.unlink()
        check("两处都没有背景图 → 未设置（空串）",
              m.default_background_image() == ""
              and m.background_image_of({"background_image": "background.png"}) == ""
              and m.resolve_background_image({"background_image": "background.png"}) == "",
              repr(m.default_background_image()))
    finally:
        m.resource_path = real_resource_path
    check("常见图片格式都算支持",
          all(m.is_supported_image(f"x{ext}") for ext in
              (".png", ".PNG", ".jpg", ".jpeg", ".jfif", ".bmp", ".gif", ".webp", ".ico", ".tif", ".tiff")),
          str(sorted(m.IMAGE_EXTENSIONS)))
    check("不是图片的扩展名会被挡下",
          not m.is_supported_image("x.txt") and not m.is_supported_image("x.exe")
          and not m.is_supported_image("没有后缀"))
    check("背景图对话框带图片格式过滤",
          "*.png" in m.IMAGE_FILE_FILTER and "*.jpg" in m.IMAGE_FILE_FILTER
          and "*.jpeg" in m.IMAGE_FILE_FILTER, m.IMAGE_FILE_FILTER)

    # 生成几张真图片来测
    bg_dir = Path(tmpdir) / "背景图"
    bg_dir.mkdir(exist_ok=True)
    from PyQt5.QtGui import QPixmap as _QPixmap, QColor as _QColor

    def make_image(path, color="#3366cc"):
        pixmap = _QPixmap(80, 50)
        pixmap.fill(_QColor(color))
        pixmap.save(str(path))

    png_path = bg_dir / "自定义.png"
    jpg_path = bg_dir / "自定义.jpg"
    make_image(png_path, "#cc3333")
    make_image(jpg_path, "#33cc33")
    check("生成的测试图片能读出来",
          m.load_background_pixmap(str(png_path)) is not None
          and m.load_background_pixmap(str(jpg_path)) is not None)
    check("不是图片的文件读不出来",
          m.load_background_pixmap(str(Path(m.__file__))) is None)

    cfg = m.load_config()
    cfg["background_image"] = str(jpg_path)
    m.save_config(cfg)
    reloaded = m.load_config()
    check("背景图路径会写进配置文件并读回来",
          os.path.normcase(reloaded["background_image"]) == os.path.normcase(str(jpg_path)),
          reloaded["background_image"])
    check("解析出来的就是配置的那张",
          os.path.normcase(m.resolve_background_image(reloaded)) == os.path.normcase(str(jpg_path)))

    # 软件目录里有默认 background.png 时：配置那张找不到就退回默认
    make_image(Path(m.APP_DIR) / "background.png", "#cccc33")
    cfg = m.load_config()
    cfg["background_image"] = str(bg_dir / "根本没有这张.png")
    m.save_config(cfg)
    check("配置的图片找不到时退回软件目录里的 background.png",
          os.path.normcase(m.resolve_background_image(m.load_config()))
          == os.path.normcase(m.default_background_image()),
          m.resolve_background_image(m.load_config()))
    os.remove(Path(m.APP_DIR) / "background.png")
    check("连默认图都没有时返回空串（只留半透明遮罩）",
          m.resolve_background_image(m.load_config()) == "",
          m.resolve_background_image(m.load_config()))
    # 旧配置没有这个字段：启动迁移要补上
    m.CONFIG_PATH.write_text(json.dumps(
        {"subjects": [{"name": "语文", "enabled": True}]}, ensure_ascii=False), encoding="utf-8")
    m.migrate_config_paths()
    migrated_bg = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8")).get("background_image")
    check("旧配置迁移时会补上默认背景图",
          migrated_bg == m.default_background_setting(),
          str(migrated_bg))

    # 17b) 界面：在“其他”最上面，能改能预览
    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())
    bg_win = m.SettingsWindow(monitor=None)
    bg_win.show()
    app.processEvents()
    other_tab = bg_win.tabs.widget(4)
    check("背景图在“其他”页里",
          bg_win.background_edit is not None and other_tab is not None)
    other_content = other_tab.widget() if hasattr(other_tab, "widget") else other_tab
    titles = [w.text() for w in other_content.findChildren(QLabel)]
    check("“背景图”排在“管理员密码”上面",
          "背景图" in titles and "管理员密码" in titles
          and titles.index("背景图") < titles.index("管理员密码"),
          str(titles[:6]))
    check("输入框里显示的是当前背景图",
          os.path.normcase(bg_win.background_edit.text())
          == os.path.normcase(m.background_image_of(bg_win.config)),
          bg_win.background_edit.text())
    check("有“浏览”和“用默认图”按钮",
          bg_win.background_browse_btn.text() == "浏览"
          and bg_win.background_reset_btn.text() == "用默认图")
    check("预览区给出了图片尺寸说明（没有图时说未设置）",
          "图片尺寸" in bg_win.background_info_label.text()
          or "未设置" in bg_win.background_info_label.text(),
          bg_win.background_info_label.text())

    # 用“浏览”选一张 png
    orig_get_open = m.QFileDialog.getOpenFileName
    m.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(png_path), ""))
    try:
        bg_win.browse_background()
    finally:
        m.QFileDialog.getOpenFileName = orig_get_open
    check("浏览选图后写进配置",
          os.path.normcase(m.load_config()["background_image"]) == os.path.normcase(str(png_path)),
          m.load_config()["background_image"])
    check("选完图输入框和预览都刷新",
          os.path.normcase(bg_win.background_edit.text()) == os.path.normcase(str(png_path))
          and not bg_win.background_preview.pixmap().isNull(),
          bg_win.background_edit.text())

    # 手动改成 jpg
    bg_win.background_edit.setText(str(jpg_path))
    bg_win.on_background_edited()
    check("手动改路径也能生效",
          os.path.normcase(m.load_config()["background_image"]) == os.path.normcase(str(jpg_path)),
          m.load_config()["background_image"])

    # 非图片格式：拒绝并还原
    bg_win.background_edit.setText(str(bg_dir / "不是图片.txt"))
    (bg_dir / "不是图片.txt").write_text("x", encoding="utf-8")
    bg_win.on_background_edited()
    check("非图片格式会被拒绝",
          os.path.normcase(m.load_config()["background_image"]) == os.path.normcase(str(jpg_path)),
          m.load_config()["background_image"])
    check("被拒绝后输入框还原成原来的图片",
          os.path.normcase(bg_win.background_edit.text()) == os.path.normcase(str(jpg_path)),
          bg_win.background_edit.text())

    # 读不出来的图片（假 png）：也拒绝
    fake_png = bg_dir / "假的.png"
    fake_png.write_text("这不是图片", encoding="utf-8")
    bg_win.background_edit.setText(str(fake_png))
    bg_win.on_background_edited()
    check("内容不是图片的文件也会被拒绝",
          os.path.normcase(m.load_config()["background_image"]) == os.path.normcase(str(jpg_path)),
          m.load_config()["background_image"])

    # 用默认图
    bg_win.reset_background()
    check("“用默认图”会写回默认背景图",
          m.load_config()["background_image"] == m.default_background_setting()
          and os.path.normcase(m.background_image_of(m.load_config()))
          == os.path.normcase(m.default_background_image()),
          m.load_config()["background_image"])
    check("“用默认图”后输入框显示默认路径",
          os.path.normcase(bg_win.background_edit.text())
          == os.path.normcase(m.default_background_image()),
          bg_win.background_edit.text())

    # 留空也等于默认
    bg_win.background_edit.setText("  ")
    bg_win.on_background_edited()
    check("输入框清空 = 用默认背景图",
          m.load_config()["background_image"] == m.default_background_setting())

    # 恢复默认设置也要把背景图还原
    cfg = m.load_config()
    cfg["background_image"] = str(jpg_path)
    m.save_config(cfg)
    bg_win.config = m.load_config()
    bg_win.refresh_background_area()
    m.confirm_box = lambda *a, **k: True
    try:
        bg_win.reset_all_settings()
    finally:
        m.confirm_box = orig_confirm
    check("恢复默认设置会把背景图还原成默认",
          m.load_config()["background_image"] == m.default_background_setting()
          and os.path.normcase(m.background_image_of(m.load_config()))
          == os.path.normcase(m.default_background_image()),
          m.load_config()["background_image"])
    bg_win.close()

    # 17c) 全屏背景窗口会跟着换图 / 换填充模式 / 换亮度
    bg_window = m.BackgroundWindow()
    check("背景窗口能按配置加载背景图",
          bg_window._background_key
          == (m.resolve_background_image(m.load_config()),
              m.background_fill_of(m.load_config()),
              m.background_brightness_of(m.load_config())),
          str(bg_window._background_key))
    bg_window.apply_background("")
    check("传空路径 = 不显示背景图（只留半透明遮罩）",
          bg_window._background_key
          == ("", m.DEFAULT_BACKGROUND_FILL, m.DEFAULT_BACKGROUND_BRIGHTNESS),
          str(bg_window._background_key))
    bg_window.apply_background(str(jpg_path))
    check("换图后背景窗口用的是新图",
          os.path.normcase(bg_window._background_key[0]) == os.path.normcase(str(jpg_path)))
    before_size = bg_window.background_label.pixmap().size()
    bg_window.apply_background(str(jpg_path), "fit")
    check("换填充模式会重新渲染全屏背景",
          bg_window._background_key[:2] == (str(jpg_path), "fit"), str(bg_window._background_key))
    bg_window.apply_background(str(jpg_path), "fit", 60)
    check("换亮度也会重新渲染全屏背景",
          bg_window._background_key == (str(jpg_path), "fit", 60), str(bg_window._background_key))
    check("全屏背景画布就是屏幕大小",
          not bg_window.background_label.pixmap().isNull()
          and bg_window.background_label.pixmap().size() == bg_window.size()
          or before_size == bg_window.size(),
          f"{bg_window.background_label.pixmap().size()} vs {bg_window.size()}")

    # 缩略图和实际渲染用同一套算法：结构一致
    def _structure(canvas, grid=6):
        """把画布按网格取样，标出“有图 / 只有遮罩”，用来比对版式。"""
        image = canvas.toImage()
        width, height = image.width(), image.height()
        cells = []
        for row in range(grid):
            for col in range(grid):
                x = int((col + 0.5) * width / grid)
                y = int((row + 0.5) * height / grid)
                color = image.pixelColor(min(x, width - 1), min(y, height - 1))
                cells.append(1 if color.alpha() > 200 else 0)
        return cells

    square = bg_dir / "正方形.png"
    wide = bg_dir / "宽图.png"
    make_image(square, "#cc3333")
    square_pixmap = _QPixmap(60, 60)
    square_pixmap.fill(_QColor("#cc3333"))
    square_pixmap.save(str(square))
    wide_pixmap = _QPixmap(160, 40)
    wide_pixmap.fill(_QColor("#33cc33"))
    wide_pixmap.save(str(wide))

    for fill_key, _title in m.BACKGROUND_FILL_MODES:
        if fill_key in ("center", "tile"):
            continue      # 这两种本来就不缩放，比例上不可能“看起来一样”
        source = m.load_background_pixmap(str(square))
        small = m.render_background_canvas(source, m.QSize(120, 68), fill_key)
        big = m.render_background_canvas(source, m.QSize(1200, 680), fill_key)
        check(f"“{m.background_fill_title(fill_key)}”：缩略图和全屏版式一致",
              _structure(small) == _structure(big),
              f"{_structure(small)} vs {_structure(big)}")

    # 各种模式的差别确实做出来了（正方形图铺在 16:9 画布上）
    cover_canvas = m.render_background_canvas(m.load_background_pixmap(str(square)),
                                              m.QSize(120, 68), "cover")
    fit_canvas = m.render_background_canvas(m.load_background_pixmap(str(square)),
                                            m.QSize(120, 68), "fit")
    cover_img = cover_canvas.toImage()
    fit_img = fit_canvas.toImage()
    check("填充：整块画布都有图（没有留黑边）",
          cover_img.pixelColor(3, 34).alpha() > 200 and cover_img.pixelColor(116, 34).alpha() > 200,
          f"{cover_img.pixelColor(3, 34).alpha()} {cover_img.pixelColor(116, 34).alpha()}")
    check("适应：左右留黑（中间有图、边上只有遮罩）",
          fit_img.pixelColor(3, 34).alpha() < 200 and fit_img.pixelColor(60, 34).alpha() > 200,
          f"边={fit_img.pixelColor(3, 34).alpha()} 中={fit_img.pixelColor(60, 34).alpha()}")
    stretch_img = m.render_background_canvas(
        m.load_background_pixmap(str(square)), m.QSize(120, 68), "stretch").toImage()
    check("拉伸：整块画布都有图",
          stretch_img.pixelColor(3, 34).alpha() > 200
          and stretch_img.pixelColor(116, 34).alpha() > 200)
    center_img = m.render_background_canvas(
        m.load_background_pixmap(str(wide)), m.QSize(120, 68), "center").toImage()
    check("居中：小图不放大，四周是遮罩",
          center_img.pixelColor(60, 34).alpha() > 200
          and center_img.pixelColor(2, 2).alpha() < 200,
          f"中={center_img.pixelColor(60, 34).alpha()} 角={center_img.pixelColor(2, 2).alpha()}")
    tile_img = m.render_background_canvas(
        m.load_background_pixmap(str(square)), m.QSize(120, 68), "tile").toImage()
    check("平铺：整块画布都被重复铺满",
          tile_img.pixelColor(3, 3).alpha() > 200 and tile_img.pixelColor(116, 64).alpha() > 200,
          f"{tile_img.pixelColor(3, 3).alpha()} {tile_img.pixelColor(116, 64).alpha()}")
    bg_window.close()
    bg_window.deleteLater()
    app.processEvents()
    # 17d) 填充模式下拉框
    check("配置里有 background_fill",
          "background_fill" in m.load_config(), str(sorted(m.load_config())))
    check("默认填充模式是“填充（铺满）”",
          m.background_fill_of(m.load_config()) == "cover"
          and m.DEFAULT_BACKGROUND_FILL == "cover")
    check("不认识的填充模式当默认处理",
          m.background_fill_of({"background_fill": "乱写"}) == "cover")

    m.CONFIG_PATH.unlink(missing_ok=True)
    m.save_config(m.load_config())
    cfg = m.load_config()
    cfg["background_image"] = str(png_path)
    m.save_config(cfg)
    fill_win = m.SettingsWindow(monitor=None)
    fill_win.show()
    app.processEvents()
    combo = fill_win.background_fill_combo
    check("背景图下面有填充模式下拉框",
          combo is not None and combo.count() == len(m.BACKGROUND_FILL_MODES),
          str(combo.count()))
    check("下拉框里的模式和配置对得上",
          [combo.itemData(i) for i in range(combo.count())]
          == [key for key, _text in m.BACKGROUND_FILL_MODES],
          str([combo.itemData(i) for i in range(combo.count())]))
    check("下拉框默认选中“填充”",
          combo.currentData() == "cover", str(combo.currentData()))
    check("切换前缩略图已经画好了",
          fill_win.background_preview.pixmap() is not None)

    # 缩略图就是“全屏渲染缩小版”：改屏幕尺寸/改模式都跟着变，且和实际一模一样
    real_canvas_size = m.background_canvas_size
    m.background_canvas_size = lambda: _QSize(1920, 1080)
    try:
        signatures = {}
        for fill_key, _title in m.BACKGROUND_FILL_MODES:
            cfg = m.load_config()
            cfg["background_fill"] = fill_key
            m.save_config(cfg)
            fill_win.config = m.load_config()
            fill_win.refresh_background_area()
            app.processEvents()

            preview_pixmap = fill_win.background_preview.pixmap()
            full = m.render_background_canvas(
                m.load_background_pixmap(str(png_path)), _QSize(1920, 1080), fill_key
            )
            expected = full.scaled(preview_pixmap.size(), _Qt.KeepAspectRatio,
                                   _Qt.SmoothTransformation)
            same = (preview_pixmap.size() == expected.size()
                    and preview_pixmap.toImage() == expected.toImage())
            check(f"“{m.background_fill_title(fill_key)}”缩略图 = 全屏渲染缩小版",
                  same, f"{preview_pixmap.size()} vs {expected.size()}")
            image = preview_pixmap.toImage()
            signatures[fill_key] = [
                image.pixelColor(int(image.width() * 0.02), int(image.height() * 0.02)).name(),
                image.pixelColor(image.width() // 2, image.height() // 2).name(),
                image.pixelColor(int(image.width() * 0.98), int(image.height() * 0.98)).name(),
            ]
        check("缩略图能看出填充模式的差别（比如“适应”四周留黑）",
              len({tuple(value) for value in signatures.values()}) >= 2,
              str(signatures))
        check("“适应”模式下缩略图四角是遮罩（说明预览按实际效果画）",
              signatures.get("fit") and signatures["fit"][0] != signatures["fit"][1],
              str(signatures.get("fit")))
        check("“填充”模式下缩略图铺满（四角和中间都有图）",
              signatures.get("cover") and len(set(signatures["cover"])) == 1,
              str(signatures.get("cover")))
        check("说明文字里带上了当前填充模式",
              "填充模式" in fill_win.background_info_label.text(),
              fill_win.background_info_label.text())
    finally:
        m.background_canvas_size = real_canvas_size
        fill_win.refresh_background_area()

    cfg = m.load_config()
    cfg["background_fill"] = "stretch"
    m.save_config(cfg)
    fill_win.config = m.load_config()
    fill_win.refresh_background_area()
    combo.setCurrentIndex(combo.findData("cover"))
    app.processEvents()
    check("从下拉框换模式也会保存",
          m.load_config()["background_fill"] == "cover",
          str(m.load_config()["background_fill"]))
    combo.setCurrentIndex(combo.findData("fit"))
    app.processEvents()
    check("再换一次也没问题", m.load_config()["background_fill"] == "fit",
          str(m.load_config()["background_fill"]))

    # 17e) 亮度
    check("配置里有 background_brightness",
          "background_brightness" in m.load_config(), str(sorted(m.load_config())))
    check("默认亮度是 60%（比原图略暗一点）",
          m.background_brightness_of(m.load_config()) == 60
          and m.DEFAULT_BACKGROUND_BRIGHTNESS == 60,
          str(m.background_brightness_of(m.load_config())))
    check("亮度超出范围会被夹住",
          m.background_brightness_of({"background_brightness": -50}) == 0
          and m.background_brightness_of({"background_brightness": 999}) == 200
          and m.background_brightness_of({"background_brightness": "乱写"}) == 60,
          str([m.background_brightness_of({"background_brightness": v})
               for v in (-50, 999, "乱写")]))
    check("旧配置迁移时会补上默认亮度",
          "background_brightness" in json.loads(
              (lambda: (m.CONFIG_PATH.write_text(
                  json.dumps({"subjects": [{"name": "语文", "enabled": True}]},
                             ensure_ascii=False), encoding="utf-8"),
                  m.migrate_config_paths(),
                  m.CONFIG_PATH.read_text(encoding="utf-8"))[-1])()),
          "迁移后配置里没有 background_brightness")

    # 渲染层面：100% 就是原图，往左变暗、往右变亮
    src = m.load_background_pixmap(str(png_path))
    source_color = _QPixmap(str(png_path)).toImage().pixelColor(40, 25)

    def _center_color(brightness):
        canvas = m.render_background_canvas(src, _QSize(120, 68), "cover",
                                            brightness=brightness)
        return canvas.toImage().pixelColor(60, 34)

    def _red(brightness):
        return _center_color(brightness).red()

    check("亮度 100% 就是原图（不盖任何蒙层）",
          _center_color(100).name() == source_color.name(),
          f"画面={_center_color(100).name()} 原图={source_color.name()}")
    check("调暗后画面更暗、调亮后更亮",
          _red(50) < _red(100) < _red(150),
          f"50%={_red(50)} 100%={_red(100)} 150%={_red(150)}")
    check("亮度 0% 全黑", _red(0) <= 2 and _center_color(0).name() == "#000000",
          _center_color(0).name())
    check("亮度 200% 全白（以前这里不是全白）",
          _center_color(200).name() == "#ffffff", _center_color(200).name())
    check("约 61% 就是以前那种“稍微暗一点”的默认效果",
          _center_color(61).red() < source_color.red(),
          f"61%={_center_color(61).name()} 原图={source_color.name()}")

    # 界面：滑块 + 数字 + 同步到预览
    slider = fill_win.background_brightness_slider
    check("“原图”那个点永远是 100%（默认亮度改了它也不能跟着动）",
          m.BRIGHTNESS_NEUTRAL == 100)
    check("有亮度滑块，范围 0~200，默认跟着配置（60）",
          slider is not None
          and slider.minimum() == 0 and slider.maximum() == 200 and slider.value() == 60,
          f"{slider.minimum()}~{slider.maximum()} value={slider.value()}")
    check("亮度数字显示当前值", fill_win.background_brightness_value.text() == "60%",
          fill_win.background_brightness_value.text())

    # 拖亮度滑块时，页面不能跟着上下滚
    class _P:
        def __init__(self, x, y):
            self._x, self._y = x, y

        def pos(self):
            return _QPointF(self._x, self._y)

    class _E:
        def __init__(self, kind, point=None):
            self._kind = kind
            self._point = point
            self.accepted = False

        def type(self):
            return self._kind

        def touchPoints(self):
            return [] if self._point is None else [self._point]

        def accept(self):
            self.accepted = True

    other_scroll = fill_win.tabs.widget(4)
    check("“其他”页是支持触摸的滚动区",
          isinstance(other_scroll, m.TouchScrollArea)
          and isinstance(other_scroll._touch, m.TouchScrollGesture))
    bar_other = other_scroll.verticalScrollBar()
    check("“其他”页有可滚动的高度", bar_other.maximum() > 0, str(bar_other.maximum()))
    slider_center = slider.mapTo(other_scroll.viewport(), slider.rect().center())
    check("滑块在滚动区里的位置算得出来",
          other_scroll.viewport().rect().contains(slider_center), str(slider_center))

    bar_other.setValue(0)
    check("滑块那个位置确实落在亮度滑块上",
          other_scroll.viewport().childAt(slider_center) is slider,
          str(other_scroll.viewport().childAt(slider_center)))
    check("滑块被识别为“要自己拖、不滚页面”的控件",
          other_scroll._touch.point_blocks_scroll(slider_center) is True)
    check("空白处不阻止页面滚动",
          other_scroll._touch.point_blocks_scroll(_QPointF(10, 10)) is False)
    # 按在滑块上：手势不接管（返回 False，让滑块自己处理），页面也不动
    began = other_scroll._touch.handle(
        _E(_QEvent.TouchBegin, _P(slider_center.x(), slider_center.y())))
    other_scroll._touch.handle(
        _E(_QEvent.TouchUpdate, _P(slider_center.x(), slider_center.y() - 60)))
    check("按在亮度滑块上时滚动区不接管这次触摸", began is False)
    check("按在亮度滑块上时页面不跟着上下滚",
          bar_other.value() == 0 and other_scroll._touch.scrolling is False,
          f"value={bar_other.value()} scrolling={other_scroll._touch.scrolling}")
    other_scroll._touch.handle(_E(_QEvent.TouchEnd))

    bar_other.setValue(bar_other.maximum())
    before_value = bar_other.value()
    other_scroll.viewportEvent(_E(_QEvent.TouchBegin, _P(10, 10)))
    other_scroll.viewportEvent(_E(_QEvent.TouchUpdate, _P(10, 200)))
    check("空白处上下滑动照旧能滚页面",
          bar_other.value() < before_value,
          f"{before_value} -> {bar_other.value()}")
    other_scroll.viewportEvent(_E(_QEvent.TouchEnd))
    check("空白处滑动结束后状态复位", other_scroll._touch.scrolling is False)

    m.background_canvas_size = lambda: _QSize(1920, 1080)
    try:
        slider.setValue(40)
        check("拖动滑块时数字马上跟着变",
              fill_win.background_brightness_value.text() == "40%",
              fill_win.background_brightness_value.text())
        deadline = _time.time() + 4
        while _time.time() < deadline and m.load_config()["background_brightness"] != 40:
            app.processEvents()
            _time.sleep(0.05)
        check("停一下之后亮度写进配置", m.load_config()["background_brightness"] == 40,
              str(m.load_config()["background_brightness"]))
        app.processEvents()
        preview_pixmap = fill_win.background_preview.pixmap()
        full = m.render_background_canvas(
            m.load_background_pixmap(str(png_path)), _QSize(1920, 1080),
            m.background_fill_of(m.load_config()), brightness=40
        )
        expected = full.scaled(preview_pixmap.size(), _Qt.KeepAspectRatio,
                               _Qt.SmoothTransformation)
        check("缩略图也跟着用上新亮度（= 全屏渲染缩小版）",
              preview_pixmap.toImage() == expected.toImage())
        check("说明文字里带上了亮度",
              "亮度：40%" in fill_win.background_info_label.text(),
              fill_win.background_info_label.text())
        dimmed = fill_win.background_preview.pixmap().toImage().pixelColor(
            fill_win.background_preview.pixmap().width() // 2,
            fill_win.background_preview.pixmap().height() // 2).red()
        slider.setValue(180)
        deadline = _time.time() + 4
        while _time.time() < deadline and m.load_config()["background_brightness"] != 180:
            app.processEvents()
            _time.sleep(0.05)
        app.processEvents()
        brighter = fill_win.background_preview.pixmap().toImage().pixelColor(
            fill_win.background_preview.pixmap().width() // 2,
            fill_win.background_preview.pixmap().height() // 2).red()
        check("调亮后缩略图确实更亮了", brighter > dimmed, f"{dimmed} -> {brighter}")
    finally:
        m.background_canvas_size = real_canvas_size
        fill_win.refresh_background_area()

    # 恢复默认设置也要还原亮度
    cfg = m.load_config()
    cfg["background_brightness"] = 35
    m.save_config(cfg)
    fill_win.config = m.load_config()
    fill_win.refresh_background_area()
    m.confirm_box = lambda *a, **k: True
    try:
        fill_win.reset_all_settings()
    finally:
        m.confirm_box = orig_confirm
    check("恢复默认设置会把亮度还原成默认的 60%",
          m.load_config()["background_brightness"] == m.DEFAULT_BACKGROUND_BRIGHTNESS,
          str(m.load_config()["background_brightness"]))

    # 恢复默认设置也要把填充模式还原
    cfg = m.load_config()
    cfg["background_fill"] = "tile"
    m.save_config(cfg)
    fill_win.config = m.load_config()
    fill_win.refresh_background_area()
    m.confirm_box = lambda *a, **k: True
    try:
        fill_win.reset_all_settings()
    finally:
        m.confirm_box = orig_confirm
    check("恢复默认设置会把填充模式还原成默认",
          m.load_config()["background_fill"] == "cover",
          str(m.load_config()["background_fill"]))
    fill_win.close()

    # ---------- 18. 打包兼容：图标从 exe 内部取 ----------
    _log("\n18) 打包成 exe 后从内部取图标")
    app_dir = Path(m.APP_DIR)
    project_dir = SRC.parent
    copied = []
    for name in ("icon.ico", "password.ico", "complete.ico", "settings.ico", "exit.ico",
                 "background.png"):
        source = project_dir / name
        if source.is_file():
            shutil.copy2(str(source), str(app_dir / name))
            copied.append(name)
    check("软件目录里的图标文件都在（测试环境准备好）",
          "icon.ico" in copied and "settings.ico" in copied and "exit.ico" in copied,
          str(copied))

    meipass = Path(tmpdir) / "_MEIPASS"
    meipass.mkdir(exist_ok=True)
    for name in ("icon.ico", "settings.ico", "exit.ico", "password.ico", "complete.ico",
                 "background.png"):
        source = project_dir / name
        if source.is_file():
            shutil.copy2(str(source), str(meipass / name))
    (meipass / "foldericons").mkdir(exist_ok=True)

    check("没打包时资源目录就是脚本目录",
          os.path.normcase(str(m.resource_dir())) == os.path.normcase(str(app_dir)),
          str(m.resource_dir()))

    had_meipass = hasattr(sys, "_MEIPASS")
    old_meipass = getattr(sys, "_MEIPASS", None)
    sys._MEIPASS = str(meipass)
    try:
        check("打包后资源目录优先用 exe 内部的 _MEIPASS",
              os.path.normcase(str(m.resource_dir())) == os.path.normcase(str(meipass)),
              str(m.resource_dir()))
        check("图标从 exe 内部取",
              os.path.normcase(str(m.resource_path("icon.ico")))
              == os.path.normcase(str(meipass / "icon.ico")),
              str(m.resource_path("icon.ico")))
        check("背景图优先用软件目录那张，不是 exe 内部那张",
              os.path.normcase(m.default_background_image())
              == os.path.normcase(str(app_dir / "background.png")),
              m.default_background_image())
        check("配置里只写文件名时解析到软件目录那张",
              os.path.normcase(m.background_image_of({"background_image": "background.png"}))
              == os.path.normcase(str(app_dir / "background.png")),
              m.background_image_of({"background_image": "background.png"}))
        real_app_for_bg = m.APP_DIR
        no_bg_app = Path(tmpdir) / "没有背景图的软件目录"
        no_bg_app.mkdir(exist_ok=True)
        try:
            m.APP_DIR = no_bg_app
            check("软件目录没有 background.png 时，才退到 exe 内部那张",
                  os.path.normcase(m.default_background_image())
                  == os.path.normcase(str(meipass / "background.png")),
                  m.default_background_image())
        finally:
            m.APP_DIR = real_app_for_bg
        check("学科图标只认软件目录旁的 foldericons，不去 exe 内部临时目录找",
              os.path.normcase(str(m.find_bundled_icon_dir()["png"]))
              == os.path.normcase(str(app_dir / "foldericons")),
              str(m.find_bundled_icon_dir()["png"]))
        check("默认配置里认到的软件内图标不会指到临时目录",
              all(os.path.normcase(str(meipass)) not in os.path.normcase(path)
                  for path in m.default_icon_settings()["overrides"].values()),
              str(m.default_icon_settings()["overrides"]))
        real_app_for_icons = m.APP_DIR
        empty_app = Path(tmpdir) / "没放 foldericons 的软件目录"
        empty_app.mkdir(exist_ok=True)
        try:
            m.APP_DIR = empty_app
            check("软件目录里没有 foldericons 时，不会退到 exe 内部那份",
                  os.path.normcase(str(m.find_bundled_icon_dir()["png"]))
                  == os.path.normcase(str(empty_app / "foldericons"))
                  and not m.find_bundled_icon_dir()["png"].is_dir(),
                  str(m.find_bundled_icon_dir()["png"]))
        finally:
            m.APP_DIR = real_app_for_icons

        def _same_icon(icon_a, icon_b):
            if icon_a is None or icon_b is None or icon_a.isNull() or icon_b.isNull():
                return False
            return icon_a.pixmap(32, 32).toImage() == icon_b.pixmap(32, 32).toImage()

        check("软件图标能从 exe 内部读出来",
              _same_icon(m.resource_icon("icon.ico"), m.resource_icon("icon.ico"))
              and not m.resource_icon("icon.ico").isNull())
        check("密码图标能从 exe 内部读出来",
              not m.resource_icon("password.ico").isNull())
        check("移动完成图标能从 exe 内部读出来",
              not m.resource_icon("complete.ico").isNull())
        check("托盘用到的 settings / exit 图标也能读出来",
              not m.resource_icon("settings.ico").isNull()
              and not m.resource_icon("exit.ico").isNull())

        # 真实窗口：图标应该来自文件（而不是系统自带图标）
        check("设置窗口用的是 icon.ico",
              _same_icon(m.SettingsWindow(monitor=None).windowIcon(),
                         m.resource_icon("icon.ico")))
        check("密码窗口用的是 password.ico",
              _same_icon(m.AdminPasswordDialog().windowIcon(),
                         m.resource_icon("password.ico")))
        check("移动完成窗口用的是 complete.ico",
              _same_icon(m.CompletionDialog("x", str(meipass / "x")).windowIcon(),
                         m.resource_icon("complete.ico")))

        # 托盘菜单三个图标都来自文件
        tray_monitor = m.DesktopMonitor()
        tray2 = m.TrayController(tray_monitor)
        check("托盘菜单“打开设置”用的是 settings.ico",
              _same_icon(tray2.settings_action.icon(), m.resource_icon("settings.ico")))
        check("托盘菜单“退出程序”用的是 exit.ico",
              _same_icon(tray2.exit_action.icon(), m.resource_icon("exit.ico")))
        check("托盘菜单“立即整理”用专门的图标，没有就用软件图标",
              _same_icon(tray2.organize_action.icon(), m.resource_icon("icon.ico")))
        check("托盘本身的图标也用 icon.ico",
              _same_icon(tray2.tray.icon(), m.resource_icon("icon.ico")))
        tray2.tray.hide()

        # 换成一个没有专门“立即整理”图标、但多了 organize.ico 的情况
        shutil.copy2(str(project_dir / "icon.ico"), str(meipass / "organize.ico"))
        check("多放一个 organize.ico 时会优先用它",
              _same_icon(m.load_icon_or_standard(m.ORGANIZE_ICON_NAMES, None),
                         m.resource_icon("organize.ico")))
        os.remove(meipass / "organize.ico")
    finally:
        if had_meipass:
            sys._MEIPASS = old_meipass
        else:
            try:
                del sys._MEIPASS
            except AttributeError:
                pass

    check("退出打包环境后资源目录回到脚本目录",
          os.path.normcase(str(m.resource_dir())) == os.path.normcase(str(app_dir)),
          str(m.resource_dir()))

    # ---------- 19. 复制识别：不再误判、不再卡死 ----------
    _log("\n19) 复制识别：误判与卡死修复")
    locked_dir = Path(tmpdir) / "锁定测试"
    locked_dir.mkdir(exist_ok=True)
    locked_file = locked_dir / "被占用的文件.txt"
    locked_file.write_text("x" * 1024, encoding="utf-8")

    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(locked_dir)])
    m.save_config(cfg)
    lock_monitor = m.DesktopMonitor()
    lock_monitor.background_window.show_full = lambda: None
    hints = []
    lock_monitor.waiting_hint.show_hint = lambda text: hints.append(text)

    orig_window = m.copy_window_status
    orig_in_use = m.files_in_use
    orig_inspect = m.inspect_item

    def drive(monitor, path, ticks):
        """手动跑稳定性检测；返回第几个 tick 弹出了选择窗口（没弹返回 None）。"""
        shown = []
        hints.clear()
        monitor.show_selector = lambda p: shown.append(p)
        monitor.busy = True
        monitor.current_path = str(path)
        monitor.reset_stability_state()
        for index in range(1, ticks + 1):
            monitor.on_stability_tick()
            if shown:
                return index
        return None

    try:
        # ① 老毛病：文件被别的程序独占占用、内容一直没变，以前会永远等下去
        m.copy_window_status = lambda: (False, None)
        m.files_in_use = lambda paths: True
        ticks = drive(lock_monitor, locked_file, 80)
        check("文件一直被占用但内容没变时不会再卡死（以前永远不弹窗）",
              ticks is not None, "80 个 tick 内都没有弹窗")
        check("“只是被占用”也会先等一下，确认不是刚开始复制",
              ticks is not None and ticks >= m.LOCK_GRACE_TICKS,
              f"第 {ticks} 个 tick 弹出")
        check("等一小会儿之后就正常弹窗，不会拖很久",
              ticks is not None and ticks <= m.LOCK_GRACE_TICKS + 12,
              f"第 {ticks} 个 tick 弹出（宽限 {m.LOCK_GRACE_TICKS}）")

        # ② 已经复制完的文件：提示文字必须只是“正在检测”，而且确认很快
        m.copy_window_status = lambda: (False, None)
        m.files_in_use = lambda paths: False
        normal_ticks = drive(lock_monitor, locked_file, 40)
        check("已经复制完的文件还是很快确认（第 2 个 tick 就弹）",
              normal_ticks == 2, f"第 {normal_ticks} 个 tick 弹出")
        check("已经复制完的文件只提示“正在检测”，不会误报“正在复制”",
              bool(hints) and all("正在复制" not in text for text in hints), str(hints))
        check("已经复制完的文件提示里确实是“正在检测文件状态”",
              any("正在检测文件状态" in text for text in hints), str(hints))

        # ③ 真在复制：大小/文件数一直在涨 → 一直等，而且提示会说“正在复制”
        counter = {"n": 0}

        def _changing(path):
            counter["n"] += 1
            return (counter["n"] * 1024, 1, counter["n"]), []

        m.inspect_item = _changing
        m.copy_window_status = lambda: (True, 50)
        m.files_in_use = lambda paths: False
        changing_ticks = drive(lock_monitor, locked_file, m.MAX_NO_PROGRESS_TICKS * 2)
        check("真在复制（大小一直在涨）时，等多久都不会被强行弹窗（大文件也能复制完）",
              changing_ticks is None,
              f"第 {changing_ticks} 个 tick 就弹窗了")
        check("真在复制时才会提示“文件正在复制到桌面”",
              any("正在复制" in text for text in hints), str(hints[:3]))

        # ④ 只有修改时间在跳、大小/文件数不变：兜底 5 分钟后还是会弹窗
        def _mtime_flapping(path):
            counter["n"] += 1
            return (2048, 1, counter["n"]), []

        m.inspect_item = _mtime_flapping
        m.copy_window_status = lambda: (False, None)
        flapping_ticks = drive(lock_monitor, locked_file, m.MAX_NO_PROGRESS_TICKS + 40)
        check("大小/文件数长时间不涨时，兜底上限会生效",
              flapping_ticks is not None
              and flapping_ticks <= m.MAX_NO_PROGRESS_TICKS + 5,
              f"第 {flapping_ticks} 个 tick 弹出（上限 {m.MAX_NO_PROGRESS_TICKS}）")

        # ⑤ 复制窗口挂了很久、内容毫无变化：不能一直当真
        m.inspect_item = orig_inspect
        m.copy_window_status = lambda: (True, None)
        m.files_in_use = lambda paths: False
        stale_ticks = drive(lock_monitor, locked_file, m.STALE_WINDOW_TICKS + 40)
        check("复制窗口挂了很久但内容没变时，最终还是会弹窗",
              stale_ticks is not None and stale_ticks >= m.STALE_WINDOW_TICKS,
              f"第 {stale_ticks} 个 tick 弹出（门槛 {m.STALE_WINDOW_TICKS}）")

        # ⑥ 连状态都读不到（权限/被独占）：等两秒后也不再死等
        m.inspect_item = lambda path: (None, [])
        m.copy_window_status = lambda: (False, None)
        m.files_in_use = lambda paths: False
        unreadable_ticks = drive(lock_monitor, locked_file, 60)
        check("状态读不到时也不会一直等",
              unreadable_ticks is not None
              and unreadable_ticks <= m.UNREADABLE_GRACE_TICKS + 8,
              f"第 {unreadable_ticks} 个 tick 弹出")
    finally:
        m.copy_window_status = orig_window
        m.files_in_use = orig_in_use
        m.inspect_item = orig_inspect

    # ⑥ files_in_use：普通“被读着”不算占用，被独占写才算
    import win32con as _win32con
    import win32file as _win32file

    reader = open(str(locked_file), "rb")
    try:
        check("别的程序只是读着这个文件时，不算“还在复制”",
              m.files_in_use([str(locked_file)]) is False)
    finally:
        reader.close()
    exclusive = _win32file.CreateFile(
        str(locked_file), _win32con.GENERIC_READ, 0, None,
        _win32con.OPEN_EXISTING, _win32con.FILE_ATTRIBUTE_NORMAL, None)
    try:
        check("文件被独占占用时才判定为“可能还在复制”",
              m.files_in_use([str(locked_file)]) is True)
    finally:
        _win32file.CloseHandle(exclusive)

    # ⑦ 大文件夹不会把界面拖卡：统计有上限
    big_dir = Path(tmpdir) / "大文件夹"
    big_dir.mkdir(exist_ok=True)
    for index in range(30):
        (big_dir / f"f{index}.txt").write_text("x", encoding="utf-8")
    orig_max = m.INSPECT_MAX_FILES
    m.INSPECT_MAX_FILES = 10
    try:
        snapshot, _newest = m.inspect_item(str(big_dir))
        check("文件夹太大时统计会截断，不会一直数下去",
              snapshot is not None and snapshot[1] == 10, str(snapshot))
    finally:
        m.INSPECT_MAX_FILES = orig_max
    snapshot, _newest = m.inspect_item(str(big_dir))
    check("正常大小还是全部数清楚", snapshot is not None and snapshot[1] == 30, str(snapshot))

    # ⑧ 移动前的确认：只被占用、内容没变 → 放行；变了 → 拦下
    keep_selector = m.SubjectSelector(str(locked_file), m.BackgroundWindow(), None)
    m.copy_window_status = lambda: (False, None)
    check("内容没变化时不拦着移动（只是被占用）",
          keep_selector.item_still_copying() is False)
    m.copy_window_status = lambda: (True, None)
    check("有复制窗口时拦下移动", keep_selector.item_still_copying() is True)
    m.copy_window_status = lambda: (False, None)
    keep_selector.open_snapshot = (0, 1, 0)
    check("弹窗之后文件又变了时拦下移动（确实还在复制）",
          keep_selector.item_still_copying() is True)
    m.copy_window_status = orig_window
    keep_selector.close()

    # ⑨ 开始检测新条目时，这些计数要清零
    lock_monitor.wait_ticks = 5
    lock_monitor.quiet_lock_ticks = 3
    lock_monitor.change_ticks = 2
    lock_monitor.reset_stability_state()
    check("开始检测新条目时计数清零",
          lock_monitor.wait_ticks == 0 and lock_monitor.quiet_lock_ticks == 0
          and lock_monitor.change_ticks == 0 and lock_monitor.stable_count == 0)

    # ---------- 20. 设置忽略文件：编辑框支持触屏滑动 ----------
    _log("\n20) 忽略文件编辑框的触屏滑动")
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(locked_dir)])
    m.save_config(cfg)
    ignore_dlg2 = m.IgnoreSettingsDialog()
    ignore_editor = ignore_dlg2.editors.get(m.IGNORE_SCOPE_ALL)
    check("忽略文件的编辑框用的是支持触摸的控件",
          isinstance(ignore_editor, m.TouchPlainTextEdit))
    check("编辑框视口接受触摸事件",
          ignore_editor.viewport().testAttribute(_Qt.WA_AcceptTouchEvents) is True)
    check("编辑框的滑动是“按行”换算的（否则一碰就到底）",
          ignore_editor._touch.unit_size() == float(ignore_editor.fontMetrics().lineSpacing())
          and ignore_editor._touch.unit_size() > 1,
          f"{ignore_editor._touch.unit_size()} / 行高 {ignore_editor.fontMetrics().lineSpacing()}")

    ignore_editor.setPlainText("\n".join(f"第 {i} 行" for i in range(300)))
    ignore_dlg2.show()
    app.processEvents()
    bar2 = ignore_editor.verticalScrollBar()
    bar2.setValue(0)
    line_height = ignore_editor._touch.unit_size()
    # 手指往上滑 3 行的高度 → 大致滚 3 行（而不是滚 3*行高 行）
    drag = int(line_height * 3)
    check("编辑框接住了手指按下",
          ignore_editor.viewportEvent(_E(_QEvent.TouchBegin, _P(30, 400))) is True)
    ignore_editor.viewportEvent(_E(_QEvent.TouchUpdate, _P(30, 400 - drag)))
    moved_lines = bar2.value()
    check("手指滑多少就滚多少（不会一滑到底）",
          abs(moved_lines - 3) <= 1, f"滑了 {drag} 像素（3 行），滚动条动了 {moved_lines} 行")
    check("一次滑动不会直接冲到最下面", bar2.value() < bar2.maximum(),
          f"value={bar2.value()} max={bar2.maximum()}")
    # 慢慢滑（不足一行）也要能滚起来
    bar2.setValue(0)
    ignore_editor.viewportEvent(_E(_QEvent.TouchUpdate, _P(30, 400 - drag - 1)))
    check("慢慢滑（不足一行）也会攒着，够一行就滚",
          bar2.value() == 0, f"value={bar2.value()}")
    ignore_editor.viewportEvent(_E(_QEvent.TouchUpdate, _P(30, 400 - drag - int(line_height) - 1)))
    check("再滑一点就补上这一行", bar2.value() >= 1, f"value={bar2.value()}")
    ignore_editor.viewportEvent(_E(_QEvent.TouchEnd))
    check("手指抬起后结束滑动", ignore_editor._touch.scrolling is False)

    # 点一下（手指没怎么动就抬起）：光标要放到点的位置，不能因为接管了触摸就点不动
    # 上一段滑动的惯性可能还没停（惯性本身是特性），先停掉再测“点一下”
    ignore_editor._touch.stop_animations()
    ignore_editor.setTextCursor(ignore_editor.textCursor())
    cursor = ignore_editor.textCursor()
    cursor.movePosition(_QTextCursor.Start)
    ignore_editor.setTextCursor(cursor)
    ignore_editor.clearFocus()
    bar2.setValue(0)
    app.processEvents()
    focus_before = ignore_dlg2.focusWidget()
    ignore_editor.viewportEvent(_E(_QEvent.TouchBegin, _P(40, 120)))
    ignore_editor.viewportEvent(_E(_QEvent.TouchEnd))
    app.processEvents()
    check("触屏点一下就拿到焦点（不然没法输入）",
          ignore_dlg2.focusWidget() is ignore_editor and focus_before is not ignore_editor,
          f"{focus_before} -> {ignore_dlg2.focusWidget()}")
    check("触屏点一下光标放到点的位置",
          ignore_editor.textCursor().position() > 0,
          f"光标位置={ignore_editor.textCursor().position()}")
    check("点一下不会顺手滚动", bar2.value() == 0,
          f"value={bar2.value()} pending={ignore_editor._touch._pending} "
          f"速度={ignore_editor._touch._fling_speed} "
          f"惯性计时器={ignore_editor._touch._fling_timer.isActive()} "
          f"bounce={ignore_editor._touch._bounce.offset}")

    # 滑动了就不算点击
    tapped = []
    scroll_probe = m.TouchScrollArea()
    scroll_probe._touch.on_tap = tapped.append
    scroll_probe.viewportEvent(_E(_QEvent.TouchBegin, _P(40, 120)))
    scroll_probe.viewportEvent(_E(_QEvent.TouchUpdate, _P(40, 40)))
    scroll_probe.viewportEvent(_E(_QEvent.TouchEnd))
    check("滑动之后抬起不算“点一下”", tapped == [], str(tapped))
    scroll_probe._touch.on_tap = tapped.append
    scroll_probe.viewportEvent(_E(_QEvent.TouchBegin, _P(40, 120)))
    scroll_probe.viewportEvent(_E(_QEvent.TouchUpdate, _P(44, 116)))
    scroll_probe.viewportEvent(_E(_QEvent.TouchEnd))
    check("手指只是抖了一下，还算“点一下”", len(tapped) == 1, str(len(tapped)))
    scroll_probe.viewportEvent(_E(_QEvent.TouchBegin, _P(40, 120)))
    scroll_probe.viewportEvent(_E(_QEvent.TouchCancel))
    check("触摸被取消时不当成点击", len(tapped) == 1, str(len(tapped)))
    scroll_probe.deleteLater()
    ignore_dlg2.close()

    # ---------- 21. 文件夹修复工具 ----------
    _log("\n21) 文件夹修复工具")
    fix_root = Path(tmpdir) / "修复测试"
    fix_root.mkdir(exist_ok=True)
    fix_desktop = Path(tmpdir) / "修复测试桌面"
    fix_desktop.mkdir(exist_ok=True)
    fix_desktop2 = Path(tmpdir) / "修复测试桌面2"
    fix_desktop2.mkdir(exist_ok=True)
    ico_dir = Path(tmpdir) / "修复图标"
    ico_dir.mkdir(exist_ok=True)
    for name in ("语文", "数学", "英语"):
        (ico_dir / f"{name}.ico").write_bytes(
            Path(m.APP_DIR / m.APP_ICON_NAME).read_bytes()
        )

    cfg = m.load_config()
    cfg["subjects"] = [{"name": n, "enabled": True} for n in ("语文", "数学", "英语")]
    cfg["subject_paths"] = {n: str(fix_root / n) for n in ("语文", "数学", "英语")}
    cfg["subject_paths"]["英语"] = str(fix_root / "英语")
    cfg["icon_settings"]["ico_dir"] = str(ico_dir)
    cfg["icon_settings"]["png_dir"] = str(ico_dir)
    cfg["icon_settings"]["overrides"] = {}
    cfg["icon_settings"]["ico_overrides"] = {}
    cfg["icon_settings"]["icon_disabled"] = {}
    cfg["icon_settings"]["ico_disabled"] = {}
    m.set_desktop_paths(cfg, [str(fix_desktop)])
    m.save_config(cfg)

    check("工具栏图标名是 fixfolder.ico", m.FIX_FOLDER_ICON_NAME == "fixfolder.ico")
    check("找不到 fixfolder.ico 时悄悄用软件图标",
          m.fix_folder_tool_icon().isNull() is False)
    check("资源自查里也列上了 fixfolder.ico",
          "fixfolder.ico" in m.resource_report())
    check("资源自查里列出使用说明文件那一行",
          "使用说明文件" in m.resource_report())
    check("每一步都有名字，而且顺序是固定的",
          [m.FIX_TASK_TITLES[key] for key in
           ("folder", "icon", "shortcut", "quick_access", "start_menu")]
          == ["文件夹", "文件夹图标", "桌面快捷方式", "快速访问", "开始菜单"])

    # 21a) 选项整理
    opts_create = m.fix_task_options(create=True, recreate=False)
    check("选了“创建”就只创建",
          opts_create["create"] is True and opts_create["recreate"] is False)
    opts_recreate = m.fix_task_options(create=False, recreate=True)
    check("选了“重新创建”就一定包含创建",
          opts_recreate["create"] is True and opts_recreate["recreate"] is True)
    check("选项里每一项都在",
          set(m.fix_task_options()) == {"create", "recreate", "icon", "shortcut",
                                        "quick_access", "start_menu"},
          str(sorted(m.fix_task_options())))

    # 21b) 创建 / 重新创建
    target = fix_root / "语文"
    ok, message = m.ensure_folder(target)
    check("创建文件夹", ok is True and target.is_dir(), message)
    ok, message = m.ensure_folder(target)
    check("已经存在也算成功", ok is True, message)

    (target / "子文件夹").mkdir(exist_ok=True)
    (target / "子文件夹" / "里面.txt").write_text("x", encoding="utf-8")
    (target / "笔记.txt").write_text("x", encoding="utf-8")
    read_only = target / "只读文件.txt"
    read_only.write_text("x", encoding="utf-8")
    _ctypes = __import__("ctypes")
    _ctypes.windll.kernel32.SetFileAttributesW(str(read_only), 0x1)  # READONLY
    m.write_desktop_ini(target, str(ico_dir / "语文.ico"))
    check("重新创建前，文件夹里确实有东西",
          len(list(target.iterdir())) == 4, str([p.name for p in target.iterdir()]))

    ok, message = m.recreate_folder(target)
    check("重新创建会清空文件夹里的全部内容（含只读、隐藏的 desktop.ini）",
          ok is True and list(target.iterdir()) == [], f"{message} {list(target.iterdir())}")
    check("文件夹本身还在", target.is_dir())
    check("重新创建的说明里会讲清掉了什么", "清掉" in message, message)

    missing = fix_root / "还没有的科目"
    ok, message = m.recreate_folder(missing)
    check("重新创建不存在的文件夹：直接建好",
          ok is True and missing.is_dir(), message)
    check("本来不存在时的说明也对", "新建" in message, message)

    ok, removed, failed = m.clear_folder_contents(fix_root / "根本没有这个目录")
    check("清空不存在的目录不算错", ok is True and removed == 0 and failed == [])

    # 符号链接 / junction 只删链接本身，不跟进去删
    outside = Path(tmpdir) / "修复测试_不许动"
    outside.mkdir(exist_ok=True)
    (outside / "重要文件.txt").write_text("别删我", encoding="utf-8")
    link_parent = fix_root / "带链接的文件夹"
    link_parent.mkdir(exist_ok=True)
    real_junction = False
    try:
        os.system(f'mklink /J "{link_parent / "链接"}" "{outside}" > NUL 2> NUL')
        real_junction = (link_parent / "链接").exists()
    except Exception:
        real_junction = False
    if real_junction:
        ok, removed, failed = m.clear_folder_contents(link_parent)
        check("清空文件夹时会删掉 junction 链接本身",
              ok is True and not (link_parent / "链接").exists(), f"{ok} {failed}")
        check("junction 指过去的文件一个都不能少",
              (outside / "重要文件.txt").is_file())
    else:
        # 建不了 junction 就只验证“判断逻辑”：认定是链接时不许往目录里递归
        real_is_junction = m._is_junction
        try:
            m._is_junction = lambda path: True
            keep = fix_root / "假装是链接"
            keep.mkdir(exist_ok=True)
            (keep / "里面的东西.txt").write_text("x", encoding="utf-8")
            result = m.force_delete_path(keep)
            check("认定是链接时绝不往目录里递归删（孩子还在）",
                  (keep / "里面的东西.txt").is_file(), f"返回值={result}")
        finally:
            m._is_junction = real_is_junction

    # 21c) 图标 / 快捷方式 / 固定：按顺序一步一步来
    calls = []
    real_create_shortcut = m.create_shortcut
    real_pin_quick = m.pin_to_quick_access
    real_pin_start = m.pin_to_start_menu
    real_read_target = m.read_shortcut_target

    def fake_shortcut(lnk, target_path, description="", icon_path=None):
        calls.append(("shortcut", str(lnk), str(target_path)))
        return True, ""

    def fake_quick(folder):
        if not os.path.isdir(str(folder)):
            return "skip", "文件夹不存在，先创建文件夹再固定"
        calls.append(("quick", str(folder)))
        return "ok", "已固定到快速访问"

    def fake_start(folder, subject=None):
        if not os.path.isdir(str(folder)):
            return "skip", "文件夹不存在，先创建文件夹"
        calls.append(("start", str(folder)))
        return "ok", "已固定到开始屏幕"

    notified = []
    real_notify = m.notify_shell_path
    try:
        m.create_shortcut = fake_shortcut
        m.read_shortcut_target = lambda lnk: ""
        m.pin_to_quick_access = fake_quick
        m.pin_to_start_menu = fake_start
        m.notify_shell_path = lambda event, path: (
            notified.append((event, str(path))) or True)

        options = m.fix_task_options(create=True, icon=True, shortcut=True,
                                     quick_access=True, start_menu=True)
        results = m.fix_one_subject("语文", m.load_config(), options, str(fix_desktop))
        check("一个科目的步骤顺序：文件夹 → 图标 → 快捷方式 → 快速访问 → 开始菜单",
              [item["task"] for item in results]
              == ["folder", "icon", "shortcut", "quick_access", "start_menu"],
              str([item["task"] for item in results]))
        check("文件夹已经在了就跳过创建",
              results[0]["status"] == "skip" and "已经有了" in results[0]["message"],
              results[0]["message"])
        check("图标写进了 desktop.ini",
              results[1]["status"] == "ok"
              and m.read_desktop_ini_icon(target) == str(ico_dir / "语文.ico"),
              f"{results[1]['message']} / {m.read_desktop_ini_icon(target)}")
        check("快捷方式指向学科文件夹、名字就是科目名",
              calls[0][0] == "shortcut"
              and Path(calls[0][1]).name == "语文.lnk"
              and Path(calls[0][1]).parent == fix_desktop
              and calls[0][2] == str(target),
              str(calls[0]))
        check("接着才是快速访问、开始菜单",
              [c[0] for c in calls[1:]] == ["quick", "start"], str([c[0] for c in calls]))
        check("固定用的是文件夹路径",
              calls[1][1] == str(target) and calls[2][1] == str(target), str(calls[1:]))
        check("放好快捷方式后马上通知资源管理器（一个一个来）",
              (m.SHCNE_CREATE, str(fix_desktop / "语文.lnk")) in notified
              and (m.SHCNE_UPDATEDIR, str(fix_desktop)) in notified,
              str(notified))
        check("通知资源管理器这个动作本身能用",
              real_notify(m.SHCNE_UPDATEDIR, str(fix_desktop)) is True)

        # 没勾的步骤一步都不做
        calls.clear()
        (fix_root / "数学").mkdir(exist_ok=True)
        only_shortcut = m.fix_task_options(create=False, icon=False, shortcut=True,
                                           quick_access=False, start_menu=False)
        results = m.fix_one_subject("数学", m.load_config(), only_shortcut, str(fix_desktop))
        check("只勾了“桌面快捷方式”就只做这一步",
              [item["task"] for item in results] == ["shortcut"]
              and [c[0] for c in calls] == ["shortcut"], f"{calls} {results}")

        # 文件夹不存在时，后面的步骤都跳过
        calls.clear()
        cfg2 = m.load_config()
        cfg2["subject_paths"]["英语"] = str(fix_root / "还没建的目录" / "英语")
        only_icon = m.fix_task_options(create=False, icon=True, shortcut=True,
                                       quick_access=True, start_menu=True)
        results = m.fix_one_subject("英语", cfg2, only_icon, str(fix_desktop))
        check("文件夹不存在时不硬着头皮设图标 / 放快捷方式",
              all(item["status"] == "skip" for item in results)
              and calls == [], f"{[i['status'] for i in results]} {calls}")

        # 没有桌面目录 / 桌面目录不存在
        status, message = m.place_folder_shortcut("语文", target, "")
        check("没有桌面目录时说明白就行", status == "skip" and "桌面目录" in message, message)
        status, message = m.place_folder_shortcut("语文", target, str(fix_root / "没有这个桌面"))
        check("桌面目录不存在时算失败", status == "fail", message)
    finally:
        m.create_shortcut = real_create_shortcut
        m.pin_to_quick_access = real_pin_quick
        m.pin_to_start_menu = real_pin_start
        m.read_shortcut_target = real_read_target
        m.notify_shell_path = real_notify

    # 21c-2) 桌面快捷方式：一个一个建，不尝试排列图标
    check("一张一张来：每张之间留一点时间",
          m.DESKTOP_NOTIFY_PAUSE_S > 0, str(m.DESKTOP_NOTIFY_PAUSE_S))
    check("程序里不再有“自动摆图标位置”那套东西（改回原来的做法）",
          not hasattr(m, "reorder_desktop_shortcuts")
          and not hasattr(m, "DesktopIconList")
          and not hasattr(m, "desktop_order_note"))

    # 21d) 真的建一个快捷方式（只在临时目录里，验证 pywin32 那条路能走通）
    real_lnk = fix_desktop / "语文（真的）.lnk"
    ok, message = m.create_shortcut(real_lnk, target, description="语文 文件夹")
    if ok:
        check("真的建出了一个桌面快捷方式", real_lnk.is_file(), str(real_lnk))
        check("快捷方式指向学科文件夹（短名/长名也算同一个）",
              m.same_path(m.read_shortcut_target(real_lnk), str(target)),
              f"{m.read_shortcut_target(real_lnk)} vs {target}")
        check("已经指向它的快捷方式不用重写",
              m.place_folder_shortcut("语文", target, str(fix_desktop))[0] == "ok")
        real_lnk.unlink()
    else:
        check("建快捷方式失败时要有说明（缺 pywin32 时会走这里）", bool(message), message)

    check("路径比对：大小写、末尾斜杠、短名都不算差别",
          m.same_path(str(target).upper(), str(target) + os.sep)
          and m.same_path(str(target), str(target).replace("\\", "/"))
          and m.same_path(str(Path(tmpdir)), str(Path(tmpdir)))
          and m.same_path(str(target), str(fix_root / "别的科目")) is False,
          str(target))

    # 21e) “固定”的动词匹配：中英文、Win10 和 Win11 都要认得对
    check("认得中文的“固定到快速访问”",
          m._match_verb(["固定到快速访问(&Q)"], m.PIN_QUICK_ACCESS_HINTS) == "固定到快速访问(Q)")
    check("“固定到快速访问”不会被当成固定到开始屏幕",
          m._match_verb(["固定到快速访问(&Q)"], m.PIN_START_HINTS) == "")
    check("认得中文的“固定到'开始'屏幕”（名字里带引号也要认得）",
          m._match_verb(["固定到“开始”屏幕(&S)"], m.PIN_START_HINTS) == "固定到“开始”屏幕(S)")
    check("认得英文的 Pin to Start",
          m._match_verb(["Pin to &Start"], m.PIN_START_HINTS) == "Pin to Start")
    check("认得英文的 Pin to Quick access",
          m._match_verb(["Pin to Quick access"], m.PIN_QUICK_ACCESS_HINTS)
          == "Pin to Quick access")
    check("别的动词不会误判",
          m._match_verb(["删除(&D)", "重命名(&M)"], m.PIN_START_HINTS) == "")

    verbs = m.folder_shell_verbs(target)
    check("能读出资源管理器给这个文件夹提供的操作", isinstance(verbs, list), str(verbs[:6]))
    if any("快速访问" in (name or "") for name in verbs):
        check("这台系统提供的动词里能找到快速访问",
              bool(m._match_verb(verbs, m.PIN_QUICK_ACCESS_HINTS)), str(verbs))

    status, message = m.pin_to_quick_access(fix_root / "不存在的科目")
    check("文件夹不存在时不发固定命令", status == "skip", f"{status} {message}")

    # 开始菜单：所有版本都先把快捷方式放进“所有应用”，能固定再固定到“开始”屏幕
    real_pin_shell = m.pin_folder_to_shell
    real_confirm = m.start_menu_pin_confirmed
    real_programs = m.add_to_start_menu_programs
    real_programs_dir = m.start_menu_programs_dir
    real_create_shortcut = m.create_shortcut
    # 真的往“开始菜单/学科”里写一个快捷方式（目录换成临时目录，不动用户的开始菜单）
    check("各科快捷方式统一放在开始菜单的“学科”文件夹里",
          m.START_MENU_GROUP_NAME == "学科")
    fake_programs = Path(tmpdir) / "假的开始菜单" / "Programs"
    fake_programs.mkdir(parents=True, exist_ok=True)
    m.start_menu_programs_dir = lambda: fake_programs
    ok, message = real_programs("语文", target)
    lnk_in_menu = fake_programs / "学科" / "语文.lnk"
    check("开始菜单的“学科”文件夹里真的放好了快捷方式",
          ok is True and lnk_in_menu.is_file(), f"{message} {lnk_in_menu}")
    check("开始菜单里的快捷方式指向学科文件夹",
          m.same_path(m.read_shortcut_target(lnk_in_menu), str(target)),
          m.read_shortcut_target(lnk_in_menu))
    check("开始菜单快捷方式的位置算得对（在“学科”文件夹里）",
          m.same_path(m.start_menu_shortcut_path("语文"), lnk_in_menu)
          and m.same_path(m.start_menu_group_dir(), fake_programs / "学科"),
          str(m.start_menu_shortcut_path("语文")))
    ok2, _message2 = real_programs("数学", fix_root / "数学")
    check("同一批科目都放进同一个“学科”文件夹",
          ok2 is True and (fake_programs / "学科" / "数学.lnk").is_file()
          and lnk_in_menu.is_file(),
          str(sorted(p.name for p in (fake_programs / "学科").iterdir())))

    try:
        m.start_menu_pin_confirmed = lambda folder, files=None: False
        m.add_to_start_menu_programs = lambda subject, folder: (
            True, f"已在开始菜单的“学科”文件夹里放好“{subject}”")
        m.pin_folder_to_shell = lambda *a, **k: {
            "status": "ok", "message": "已用“固定到“开始”屏幕(&S)”固定到开始屏幕",
            "verb": "固定到“开始”屏幕(S)", "invoked": True}
        status, message = m.pin_to_start_menu(target, "语文")
        check("Win10：拿得到“固定到开始屏幕”就直接钉上",
              status == "ok" and "已用" in message and "右键" not in message, message)

        # 固定顺序：先文件夹、后快捷方式（钉文件夹以后快捷方式丢了也没事）
        tried = []
        m.pin_folder_to_shell = lambda path, *a, **k: (
            tried.append(str(path)) or {
                "status": "ok", "message": "已发送固定到开始屏幕的命令",
                "verb": "", "invoked": True})
        status, message = m.pin_to_start_menu(target, "语文")
        check("固定先拿文件夹试，再拿快捷方式试",
              len(tried) == 2 and m.same_path(tried[0], target)
              and Path(tried[1]).name == "语文.lnk", str(tried))

        tried.clear()
        m.pin_folder_to_shell = lambda path, *a, **k: (
            tried.append(str(path)) or {
                "status": "ok", "message": "已用“固定到“开始”屏幕(S)”固定",
                "verb": "固定到“开始”屏幕(S)", "invoked": True})
        m.pin_to_start_menu(target, "语文")
        check("文件夹能钉上就不再动快捷方式",
              len(tried) == 1 and m.same_path(tried[0], target), str(tried))

        m.pin_folder_to_shell = lambda *a, **k: {
            "status": "ok", "message": "已发送固定到开始屏幕的命令",
            "verb": "", "invoked": True}
        status, message = m.pin_to_start_menu(target, "语文")
        check("Win11 / Win7：钉不上也一定在开始菜单里放好，并告诉怎么手动钉",
              status == "ok" and "已在开始菜单" in message
              and "右键" in message and "固定到“开始”屏幕" in message, message)

        m.pin_folder_to_shell = lambda *a, **k: {
            "status": "fail", "message": "资源管理器里找不到这个文件夹",
            "verb": "", "invoked": False}
        status, message = m.pin_to_start_menu(fix_root / "不存在", "语文")
        check("文件夹不存在时不往开始菜单塞东西", status == "skip", f"{status} {message}")
    finally:
        m.pin_folder_to_shell = real_pin_shell
        m.start_menu_pin_confirmed = real_confirm
        m.add_to_start_menu_programs = real_programs
        m.start_menu_programs_dir = real_programs_dir
        m.create_shortcut = real_create_shortcut

    # 开始菜单数据库确认（找个假文件来验）
    probe = Path(tmpdir) / "假的开始菜单数据库.bin"
    probe.write_bytes("乱七八糟".encode("utf-16-le") + str(target).encode("utf-16-le"))
    check("能在开始菜单数据库里认出这个文件夹",
          m.start_menu_pin_confirmed(target, files=[probe]) is True)
    other = Path(tmpdir) / "别的数据库.bin"
    other.write_bytes("完全无关的内容".encode("utf-16-le"))
    check("不相干的内容不会误判",
          m.start_menu_pin_confirmed(target, files=[other]) is False)

    # 21f) 窗口
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(fix_desktop), str(fix_desktop2)])
    m.save_config(cfg)
    fix_win = m.FolderFixWindow(None, config=m.load_config())
    check("窗口标题是“文件夹修复工具”", fix_win.windowTitle() == "文件夹修复工具",
          fix_win.windowTitle())
    check("窗口图标不是空的（暂时用软件图标顶着）",
          fix_win.windowIcon().isNull() is False)
    check("默认勾选：创建 + 图标 + 快捷方式 + 快速访问 + 开始菜单",
          fix_win.create_checkbox.isChecked() and fix_win.icon_checkbox.isChecked()
          and fix_win.shortcut_checkbox.isChecked()
          and fix_win.quick_access_checkbox.isChecked()
          and fix_win.start_menu_checkbox.isChecked())
    check("“重新创建”默认不勾（会删文件，默认不能勾）",
          fix_win.recreate_checkbox.isChecked() is False)
    check("默认不包含已禁用的科目",
          fix_win.include_disabled_checkbox.isChecked() is False)
    check("科目按“科目”里的顺序排",
          [row["name"] for row in fix_win.subject_rows] == ["语文", "数学", "英语"],
          str([row["name"] for row in fix_win.subject_rows]))
    check("每一行都默认勾上（可以单独取消）",
          all(fix_win.subject_table.item(row["row"], 0).checkState() == _Qt.Checked
              for row in fix_win.subject_rows))
    check("科目表里的路径就是各科目标文件夹",
          fix_win.subject_table.item(0, 3).text() == str(fix_root / "语文"),
          fix_win.subject_table.item(0, 3).text())

    fix_win.include_disabled_checkbox.setChecked(True)
    cfg = m.load_config()
    cfg["subjects"][1]["enabled"] = False
    m.save_config(cfg)
    fix_win.config = m.load_config()
    fix_win.reload_subjects()
    check("勾上“包含已禁用的科目”就都列出来",
          [row["name"] for row in fix_win.subject_rows] == ["语文", "数学", "英语"])
    check("已禁用的那一行默认不勾",
          fix_win.subject_table.item(1, 0).checkState() == _Qt.Unchecked)
    cfg = m.load_config()
    cfg["subjects"][1]["enabled"] = True
    m.save_config(cfg)
    fix_win.config = m.load_config()
    fix_win.reload_subjects()

    # 多个桌面目录：默认就用第一个，不用手动选；选过之后不能被刷新重置回去
    check("有多个桌面目录时默认用第一个（列表里没有“请选择”这一项）",
          fix_win.desktop_combo.count() == 2
          and all(fix_win.desktop_combo.itemData(index) is not None
                  for index in range(fix_win.desktop_combo.count()))
          and fix_win.selected_desktop() == str(fix_desktop),
          f"{fix_win.desktop_combo.count()} {fix_win.selected_desktop()}")
    options = fix_win.collect_options()
    check("默认选中第一个桌面时可以直接开始",
          fix_win.validate(options, fix_win.selected_subjects()) == "",
          fix_win.validate(options, fix_win.selected_subjects()))
    fix_win.desktop_combo.setCurrentIndex(1)
    check("想换第二个也能换",
          fix_win.selected_desktop() == str(fix_desktop2),
          str(fix_win.selected_desktop()))
    # 这就是原来那个 bug：点“开始执行”时会刷新下拉框，把选择重置回“请选择”
    fix_win.refresh_desktop_picker()
    check("刷新下拉框（按执行时会做）不会把选好的桌面重置",
          fix_win.selected_desktop() == str(fix_desktop2)
          and fix_win.validate(options, fix_win.selected_subjects()) == "",
          str(fix_win.selected_desktop()))
    started = []
    real_start_run = fix_win.start_run
    fix_win.start_run = lambda opts, subs: started.append(
        (opts, subs, fix_win.selected_desktop()))
    try:
        fix_win.on_start()
        check("点“开始执行”真的开跑（不再卡在“请先选择桌面目录”）",
              bool(started) and started[0][2] == str(fix_desktop2)
              and fix_win.error_label.text() == "",
              f"{started} / {fix_win.error_label.text()!r}")
    finally:
        fix_win.start_run = real_start_run
    # 跑完一轮之后下拉框还得能点（这里覆盖 on_thread_finished 会做的事）
    fix_win.config = m.load_config()
    fix_win.on_thread_finished()
    check("执行完成后下拉框还能点，选择也还在",
          fix_win.desktop_combo.isEnabled() is True
          and fix_win.selected_desktop() == str(fix_desktop2),
          f"可用={fix_win.desktop_combo.isEnabled()} "
          f"选中={fix_win.selected_desktop()}")
    fix_win.shortcut_checkbox.setChecked(False)
    check("不勾“桌面快捷方式”时下拉框也能点（想换桌面随时能换）",
          fix_win.desktop_combo.isEnabled() is True)
    fix_win.shortcut_checkbox.setChecked(True)
    fix_win.desktop_combo.setCurrentIndex(0)
    fix_win.subject_table.item(1, 0).setCheckState(_Qt.Unchecked)
    check("取消勾选科目后就不处理它",
          fix_win.selected_subjects() == ["语文", "英语"],
          str(fix_win.selected_subjects()))
    fix_win.subject_table.item(1, 0).setCheckState(_Qt.Checked)

    check("一个都不勾时会拦住",
          "至少勾选一个" in fix_win.validate(m.fix_task_options(
              create=False, recreate=False, icon=False, shortcut=False,
              quick_access=False, start_menu=False), fix_win.selected_subjects()))

    # 重新创建的警告
    fix_win.recreate_checkbox.setChecked(True)
    check("勾了“重新创建”会显示红字警告",
          fix_win.recreate_warning.isVisibleTo(fix_win) is True)
    check("勾了“重新创建”后“创建”跟着勾上且不能取消",
          fix_win.create_checkbox.isChecked() is True
          and fix_win.create_checkbox.isEnabled() is False)
    plan = fix_win.plan_text(fix_win.collect_options(), fix_win.selected_subjects())
    check("确认框里会点名要清空的文件夹",
          str(fix_root / "语文") in plan and "删了就找不回来" in plan, plan)
    fix_win.recreate_checkbox.setChecked(False)
    check("取消“重新创建”后警告收起来、创建可以再改",
          fix_win.recreate_warning.isVisibleTo(fix_win) is False
          and fix_win.create_checkbox.isEnabled() is True)

    # 一个桌面目录时不用选
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(fix_desktop)])
    m.save_config(cfg)
    fix_win.config = m.load_config()
    fix_win.refresh_desktop_picker()
    check("只有一个桌面目录时不用选，直接用",
          fix_win.desktop_combo.count() == 1
          and fix_win.selected_desktop() == str(fix_desktop)
          and fix_win.desktop_combo.isEnabled() is False,
          str(fix_win.selected_desktop()))

    # 桌面目录列表为空时 load_config 会自动补上识别到的桌面，所以正常不会出现“没得选”；
    # 这里直接把下拉框清空，验证兜底提示还在
    fix_win.desktop_combo.clear()
    check("万一没有桌面目录可放，会提示去哪加，而不是卡着不动",
          fix_win.selected_desktop() is None
          and "设置" in fix_win.validate(fix_win.collect_options(),
                                         fix_win.selected_subjects()),
          f"{fix_win.selected_desktop()} "
          f"{fix_win.validate(fix_win.collect_options(), fix_win.selected_subjects())!r}")
    fix_win.refresh_desktop_picker()
    check("刷新后又能选了（自动补回识别到的桌面）",
          fix_win.selected_desktop() is not None,
          str(fix_win.selected_desktop()))
    cfg = m.load_config()
    m.set_desktop_paths(cfg, [str(fix_desktop), str(fix_desktop2)])
    m.save_config(cfg)
    fix_win.config = m.load_config()
    fix_win.refresh_desktop_picker()

    # 21g) 整窗跑一遍（线程 + 按顺序一个一个来），pin 和快捷方式都换成假的
    _log("\n21g) 整窗跑一遍（真的建文件夹、写 desktop.ini，固定/快捷方式用假的）")
    calls = []
    order = []
    real_create_shortcut = m.create_shortcut
    real_pin_quick = m.pin_to_quick_access
    real_pin_start = m.pin_to_start_menu
    real_read_target = m.read_shortcut_target
    real_ask = m.CommandLinkDialog.ask
    try:
        m.create_shortcut = lambda lnk, target_path, description="", icon_path=None: (
            calls.append(("shortcut", Path(lnk).name)) or (True, ""))
        m.read_shortcut_target = lambda lnk: ""
        m.pin_to_quick_access = lambda folder: (
            calls.append(("quick", Path(folder).name)) or ("ok", "已固定到快速访问"))
        m.pin_to_start_menu = lambda folder, subject=None: (
            calls.append(("start", Path(folder).name)) or ("ok", "已固定到开始屏幕"))
        asked = []
        m.CommandLinkDialog.ask = staticmethod(
            lambda *a, **k: asked.append(a[1] if len(a) > 1 else "") or "go")
        fix_win.on_start()
        deadline = _time.time() + 30
        while _time.time() < deadline and (fix_win.thread is None or fix_win.thread.isRunning()):
            app.processEvents()
            _time.sleep(0.02)
        app.processEvents()
        check("没勾“重新创建”时点按钮立刻执行，不弹确认框", asked == [], str(asked))
        check("线程跑完了", fix_win.thread is not None and fix_win.thread.isRunning() is False)
        check("记录里写明了桌面快捷方式顺序由 Windows 决定（不假装会摆）",
              "由 Windows 自己决定" in fix_win.log_view.toPlainText(),
              fix_win.log_view.toPlainText()[:160])
        check("按“科目”里的顺序一个一个来",
              [Path(c[1]).stem for c in calls if c[0] == "shortcut"]
              == ["语文", "数学", "英语"], str(calls))
        check("每个科目都是先快捷方式再固定",
              [c[0] for c in calls if c[0] == "shortcut"] == ["shortcut"] * 3
              and [c[0] for c in calls] == ["shortcut", "quick", "start"] * 3,
              str([c[0] for c in calls]))
        check("三个科目的文件夹都建好了",
              all((fix_root / n).is_dir() for n in ("语文", "数学", "英语")))
        check("三个科目的 desktop.ini 都指向各自的图标",
              all(m.read_desktop_ini_icon(fix_root / n) == str(ico_dir / f"{n}.ico")
                  for n in ("语文", "数学", "英语")),
              str([m.read_desktop_ini_icon(fix_root / n) for n in ("语文", "数学", "英语")]))
        check("进度条走到头了", fix_win.progress_bar.value() == fix_win.progress_bar.maximum(),
              f"{fix_win.progress_bar.value()}/{fix_win.progress_bar.maximum()}")
        log_text = fix_win.log_view.toPlainText()
        check("日志里按顺序写了每个科目", 
              log_text.index("语文") < log_text.index("数学") < log_text.index("英语"),
              log_text[:200])
        check("每个科目在表里都有结果", all(
            fix_win.subject_table.item(row["row"], 4).text() for row in fix_win.subject_rows))
        check("跑完之后“开始执行”又能点了", fix_win.start_btn.isEnabled() is True)

        # 勾了“重新创建”（会删文件）时必须先警告一次：取消就不跑，确认才跑
        calls.clear()
        asked.clear()
        m.CommandLinkDialog.ask = staticmethod(
            lambda *a, **k: asked.append(a[1] if len(a) > 1 else "") or None)
        fix_win.recreate_checkbox.setChecked(True)
        fix_win.on_start()
        app.processEvents()
        check("勾了“重新创建”会先警告一次",
              len(asked) == 1 and "重新创建" in asked[0], str(asked))
        check("警告框里点了取消就什么都不做",
              calls == [] and fix_win.thread.isRunning() is False, str(calls))

        m.CommandLinkDialog.ask = staticmethod(
            lambda *a, **k: asked.append(a[1] if len(a) > 1 else "") or "go")
        fix_win.on_start()
        deadline = _time.time() + 30
        while _time.time() < deadline and fix_win.thread.isRunning():
            app.processEvents()
            _time.sleep(0.02)
        app.processEvents()
        check("确认之后才真的重新创建",
              "重新创建" in fix_win.log_view.toPlainText(),
              fix_win.log_view.toPlainText()[-160:])
        fix_win.recreate_checkbox.setChecked(False)
    finally:
        m.create_shortcut = real_create_shortcut
        m.pin_to_quick_access = real_pin_quick
        m.pin_to_start_menu = real_pin_start
        m.read_shortcut_target = real_read_target
        m.CommandLinkDialog.ask = real_ask
        if fix_win.thread is not None and fix_win.thread.isRunning():
            fix_win.thread.wait(5000)
        fix_win.close()

    # 21h) 入口：托盘菜单 + 设置里的按钮
    tray_cfg = m.load_config()
    m.set_desktop_paths(tray_cfg, [str(fix_desktop)])
    m.save_config(tray_cfg)
    tray3 = m.TrayController(mode_monitor)
    menu_actions = [action.text() for action in tray3.tray.contextMenu().actions()]
    check("托盘菜单里有“文件夹修复工具”", "文件夹修复工具" in menu_actions,
          str(menu_actions))
    check("它在“打开设置”下面、“退出程序”上面",
          menu_actions.index("打开设置") < menu_actions.index("文件夹修复工具")
          < menu_actions.index("退出程序"), str(menu_actions))
    check("托盘里的图标不是空的", tray3.folder_fix_action.icon().isNull() is False)
    tray3.folder_fix_window = None
    window_from_tray = tray3.open_folder_fix_tool()
    check("托盘能打开这个单独窗口",
          isinstance(window_from_tray, m.FolderFixWindow), str(type(window_from_tray)))
    check("再点一次不会开出第二个窗口",
          tray3.open_folder_fix_tool() is window_from_tray)
    if window_from_tray is not None:
        window_from_tray.close()
    app.processEvents()

    settings_win = m.SettingsWindow(monitor=None)
    check("设置里也有“文件夹修复工具”按钮",
          hasattr(settings_win, "folder_fix_btn")
          and settings_win.folder_fix_btn.text() == "文件夹修复工具")
    settings_win.show()
    app.processEvents()
    settings_win.open_folder_fix_tool()
    app.processEvents()
    tool = getattr(settings_win, "folder_fix_window", None)
    check("从设置里能打开单独窗口",
          isinstance(tool, m.FolderFixWindow), str(type(tool)))
    check("打开工具时设置窗口先让开", settings_win.isVisible() is False)
    if isinstance(tool, m.FolderFixWindow):
        tool.close()
    app.processEvents()
    deadline = _time.time() + 3
    while _time.time() < deadline and not settings_win.isVisible():
        app.processEvents()
        _time.sleep(0.05)
    check("关掉工具后设置窗口自己回来", settings_win.isVisible() is True)
    settings_win.close()
    app.processEvents()

    # ---------- 22. 默认配置里的“软件内图标”自动识别 ----------
    _log("\n22) 默认配置：按 软件目录 foldericons → 资源管理器文件夹图标目录 的顺序认图标")
    icon_root = Path(tmpdir) / "默认图标测试"
    icon_root.mkdir(exist_ok=True)
    good_dir = icon_root / "foldericons"
    good_dir.mkdir(exist_ok=True)
    (good_dir / "语文.png").write_bytes(b"png")
    (good_dir / "数学.png").write_bytes(b"png")
    (good_dir / "英语.ico").write_bytes(b"ico")
    (good_dir / "说明.txt").write_text("不是图标", encoding="utf-8")
    (good_dir / "语文.ico").write_bytes(b"ico")     # 有 png 时应该优先 png
    other_dir = icon_root / "foldericons2"
    other_dir.mkdir(exist_ok=True)
    (other_dir / "随便.txt").write_text("x", encoding="utf-8")   # 一个科目图标都没有
    missing_dir = icon_root / "根本没有这个文件夹"
    # 资源管理器“各科文件夹图标”目录（第二顺位）：里面放别的科目
    fallback_dir = icon_root / "资源管理器图标目录"
    fallback_dir.mkdir(exist_ok=True)
    (fallback_dir / "语文.ico").write_bytes(b"ico")     # 软件目录里已经有了，不该用这个
    (fallback_dir / "物理.ico").write_bytes(b"ico")
    (fallback_dir / "化学.png").write_bytes(b"png")
    (fallback_dir / "生物.ico").write_bytes(b"ico")
    (fallback_dir / "生物.png").write_bytes(b"png")     # 这个目录里 ico 优先
    empty_dir = icon_root / "空的图标目录"
    empty_dir.mkdir(exist_ok=True)
    five = ["语文", "数学", "英语", "物理", "化学", "生物", "历史"]

    detected = m.detect_subject_icon_overrides(subjects=five, icon_dir=good_dir,
                                               fallback_dir=fallback_dir)
    check("只认科目名对得上的图标，别的不认",
          set(detected) == {"语文", "数学", "英语", "物理", "化学", "生物"}, str(detected))
    check("先看软件目录的 foldericons",
          Path(detected["语文"]).parent == good_dir
          and Path(detected["物理"]).parent == fallback_dir,
          f"{detected['语文']} / {detected['物理']}")
    check("png 和 ico 都在时优先用 png",
          Path(detected["语文"]).name == "语文.png", detected["语文"])
    check("软件目录里只有 ico 的科目也能认出来",
          Path(detected["数学"]).name == "数学.png"
          and Path(detected["英语"]).name == "英语.ico", detected["英语"])
    check("软件目录里没有的科目，退到资源管理器文件夹图标目录里找",
          Path(detected["物理"]).name == "物理.ico"
          and Path(detected["化学"]).name == "化学.png", str(detected))
    check("退到第二个目录时 ico 优先",
          Path(detected["生物"]).name == "生物.ico", detected["生物"])
    check("两个目录里都没有的科目不设置（未设置）",
          "历史" not in detected, str(detected))
    check("软件目录里一个科目图标都没有 → 全用第二个目录里的",
          set(m.detect_subject_icon_overrides(subjects=five, icon_dir=other_dir,
                                              fallback_dir=fallback_dir))
          == {"语文", "物理", "化学", "生物"},
          str(m.detect_subject_icon_overrides(subjects=five, icon_dir=other_dir,
                                              fallback_dir=fallback_dir)))
    check("软件目录不存在 → 也用第二个目录里的",
          set(m.detect_subject_icon_overrides(subjects=five, icon_dir=missing_dir,
                                              fallback_dir=fallback_dir))
          == {"语文", "物理", "化学", "生物"})
    check("两个目录都没有（不存在 / 空）→ 一个都不设（全未设置）",
          m.detect_subject_icon_overrides(subjects=five, icon_dir=missing_dir,
                                          fallback_dir=missing_dir) == {}
          and m.detect_subject_icon_overrides(subjects=five, icon_dir=empty_dir,
                                              fallback_dir=empty_dir) == {})
    check("可以只查指定的几个科目",
          set(m.detect_subject_icon_overrides(subjects=["语文", "物理"], icon_dir=good_dir,
                                              fallback_dir=fallback_dir))
          == {"语文", "物理"})

    real_bundled = m.find_bundled_icon_dir
    real_ico_default = m.FOLDER_ICON_DIR_DEFAULT
    try:
        m.find_bundled_icon_dir = lambda: {"png": good_dir, "ico": good_dir}
        m.FOLDER_ICON_DIR_DEFAULT = str(fallback_dir)
        defaults = m.default_icon_settings()
        check("默认图标设置：软件目录有的用它、没有的用资源管理器目录",
              Path(defaults["overrides"]["语文"]).parent == good_dir
              and Path(defaults["overrides"]["物理"]).parent == fallback_dir,
              str(defaults["overrides"]))
        check("默认图标设置：两个目录都没有的科目不设置（未设置）",
              "历史" not in defaults["overrides"], str(defaults["overrides"]))
        check("默认图标设置里 ico_dir 还是默认那个目录",
              defaults["ico_dir"] == str(fallback_dir), defaults["ico_dir"])
        check("读已有配置时不做这套自动填充",
              m.default_icon_settings(detect=False)["overrides"] == {})

        # 新装软件：配置文件不存在时写入的默认配置就带这些图标
        m.CONFIG_PATH.unlink(missing_ok=True)
        fresh = m.load_config()
        m.save_config(fresh)
        on_disk = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))
        check("新软件启动创建的配置里就写好了这些图标",
              Path(on_disk["icon_settings"]["overrides"]["语文"]).parent == good_dir
              and Path(on_disk["icon_settings"]["overrides"]["物理"]).parent == fallback_dir
              and "历史" not in on_disk["icon_settings"]["overrides"],
              str(on_disk["icon_settings"]["overrides"]))

        # 已有配置：不会被这套自动填充动到
        m.CONFIG_PATH.write_text(json.dumps({
            "subjects": [{"name": "语文", "enabled": True}, {"name": "数学", "enabled": True}],
            "subject_paths": {"语文": str(icon_root / "语文"), "数学": str(icon_root / "数学")},
            "icon_settings": {"png_dir": str(good_dir), "ico_dir": str(good_dir)},
        }, ensure_ascii=False), encoding="utf-8")
        loaded = m.load_config()
        check("已有配置里的单科图标不会被默认值顶掉",
              loaded["icon_settings"]["overrides"] == {},
              str(loaded["icon_settings"]["overrides"]))

        # “恢复默认设置”重写配置：要带上检测结果
        cfg = m.load_config()
        cfg["icon_settings"]["overrides"] = {"语文": str(missing_dir / "旧图标.png")}
        cfg["subjects"] = [{"name": n, "enabled": True} for n in ("语文", "数学", "物理")]
        cfg["subject_paths"] = {n: str(icon_root / n) for n in ("语文", "数学", "物理")}
        m.save_config(cfg)
        reset_win = m.SettingsWindow(monitor=None)
        real_confirm2 = m.confirm_box
        m.confirm_box = lambda *a, **k: True
        try:
            reset_win.reset_all_settings()
        finally:
            m.confirm_box = real_confirm2
        rewritten = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))
        check("恢复默认设置重写的配置里也带着这些图标",
              Path(rewritten["icon_settings"]["overrides"]["语文"]).parent == good_dir
              and Path(rewritten["icon_settings"]["overrides"]["物理"]).parent == fallback_dir,
              str(rewritten["icon_settings"]["overrides"]))
        check("旧的自定义图标被清掉了（回到默认）",
              "旧图标.png" not in json.dumps(rewritten, ensure_ascii=False))
        check("科目和路径也回到默认",
              [i["name"] for i in rewritten["subjects"]] == m.SUBJECTS
              and rewritten["subject_paths"]["语文"] == "D:\\语文",
              str(rewritten["subject_paths"].get("语文")))
        reset_win.close()
        app.processEvents()

        # 界面：有图标就显示路径，没有就是空的“未设置”
        reset_win2 = m.SettingsWindow(monitor=None)
        reset_win2.refresh_icons_tab()
        app.processEvents()
        rows = getattr(reset_win2, "icon_overrides", {})
        check("图标页里“软件内图标”这一栏有每个科目的输入框",
              isinstance(rows, dict) and "语文" in rows, str(sorted(rows))[:80])
        check("软件目录里有图标的科目显示出了路径",
              "语文.png" in rows["语文"].text(), rows["语文"].text())
        check("软件目录里没有、资源管理器目录里有的科目也显示出了路径",
              Path(rows["物理"].text()).parent == fallback_dir, rows["物理"].text())
        check("两个目录都没有的科目是空的（未设置）",
              rows["历史"].text() == "" and rows["历史"].placeholderText() == "未设置",
              f"{rows['历史'].text()!r} / {rows['历史'].placeholderText()}")
        check("未设置的科目提示也是“灰色单字图标”",
              "灰色单字图标" in rows["历史"].toolTip(), rows["历史"].toolTip())
        default_icon = m.load_subject_pixmap("历史", 32, m.load_config())
        check("未设置的科目画出来的是默认灰色单字图标",
              not default_icon.isNull()
              and default_icon.toImage().pixelColor(1, 1).name() == "#e8e8e8",
              default_icon.toImage().pixelColor(1, 1).name())
        reset_win2.close()
        app.processEvents()

        # 两个目录都没有时：全部未设置
        m.find_bundled_icon_dir = lambda: {"png": missing_dir, "ico": missing_dir}
        m.FOLDER_ICON_DIR_DEFAULT = str(empty_dir)
        m.CONFIG_PATH.unlink(missing_ok=True)
        m.save_config(m.load_config())
        blank_win = m.SettingsWindow(monitor=None)
        blank_win.refresh_icons_tab()
        app.processEvents()
        blank_rows = getattr(blank_win, "icon_overrides", {})
        check("软件目录和资源管理器目录都没有图标时，所有科目都是“未设置”",
              all(edit.text() == "" for edit in blank_rows.values())
              and blank_rows["语文"].placeholderText() == "未设置",
              str([edit.text() for edit in list(blank_rows.values())[:3]]))

        # 换了“软件内图标目录”后，指向旧目录的单科图标要跟着失效
        cfg = m.load_config()
        cfg["icon_settings"]["png_dir"] = str(missing_dir)
        cfg["icon_settings"]["overrides"] = {
            "语文": str(missing_dir / "语文.png"),          # 指向旧目录 → 该失效
            "数学": str(icon_root / "我自己选的.png"),       # 指向别处 → 保留
        }
        m.save_config(cfg)
        move_win = m.SettingsWindow(monitor=None)
        new_dir = icon_root / "换过来的新目录"
        new_dir.mkdir(exist_ok=True)
        (new_dir / "语文.png").write_bytes(b"png")
        # 界面上的目录输入框已经取消（改目录走“快速设置”），这里直接走保留的旧接口
        move_win._save_icon_path("png_dir", str(new_dir), prefer="png")
        app.processEvents()
        saved_icons = m.load_config()["icon_settings"]
        check("换目录后指向旧目录的单科图标自动失效（新目录才对所有科目生效）",
              "语文" not in (saved_icons.get("overrides") or {}),
              str(saved_icons.get("overrides")))
        check("指向别处的单科指定不会被误删",
              (saved_icons.get("overrides") or {}).get("数学")
              == str(icon_root / "我自己选的.png"),
              str(saved_icons.get("overrides")))
        move_win.close()
        app.processEvents()
        blank_win.close()
        app.processEvents()
    finally:
        m.find_bundled_icon_dir = real_bundled
        m.FOLDER_ICON_DIR_DEFAULT = real_ico_default

    # ---------- 23. 打包后在干净虚拟机里的图标行为 ----------
    _log("\n23) 打包后在干净环境：不碰 exe 内部图标、文件夹图标只认 ico")
    pack_root = Path(tmpdir) / "打包干净环境"
    pack_root.mkdir(exist_ok=True)
    disk_app_dir = pack_root / "exe所在目录"          # 干净环境：旁边没有 foldericons
    disk_app_dir.mkdir(exist_ok=True)
    tmp_meipass = pack_root / "_MEI123456"            # exe 解压出来的临时目录
    (tmp_meipass / "foldericons").mkdir(parents=True, exist_ok=True)
    for _name in ("语文", "数学", "英语"):
        (tmp_meipass / "foldericons" / f"{_name}.png").write_bytes(b"png")
    ico_env_dir = pack_root / "D盘foldericons"         # 模拟 D:\foldericons
    ico_env_dir.mkdir(exist_ok=True)
    (ico_env_dir / "数学.ico").write_bytes(b"ico")
    (ico_env_dir / "英语.png").write_bytes(b"png")     # 只有 png，不能拿来当文件夹图标

    real_app_dir2 = m.APP_DIR
    real_ico_default2 = m.FOLDER_ICON_DIR_DEFAULT
    had_meipass2 = hasattr(sys, "_MEIPASS")
    old_meipass2 = getattr(sys, "_MEIPASS", None)
    sys._MEIPASS = str(tmp_meipass)
    try:
        m.APP_DIR = disk_app_dir
        m.FOLDER_ICON_DIR_DEFAULT = str(ico_env_dir)

        # ①+③ 干净环境：软件目录没有 foldericons，D:\foldericons 也没有语文 → 未设置
        m.CONFIG_PATH.unlink(missing_ok=True)
        m.save_config(m.load_config())
        packed = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))
        packed_overrides = packed["icon_settings"]["overrides"]
        check("打包后不会把 exe 内部临时目录里的图标写进配置",
              not any(os.path.normcase(str(tmp_meipass)) in os.path.normcase(p)
                      for p in packed_overrides.values()), str(packed_overrides))
        check("干净环境里没有图标的科目就是“未设置”（语文）",
              "语文" not in packed_overrides, str(packed_overrides))
        check("软件目录没有 foldericons 时，退到“资源管理器文件夹图标目录”找",
              m.same_path(packed_overrides.get("数学", ""), ico_env_dir / "数学.ico"),
              str(packed_overrides))
        check("第二个目录里只有 png 的科目也能当界面图标用（ico 优先，png 兜底）",
              m.same_path(packed_overrides.get("英语", ""), ico_env_dir / "英语.png"),
              str(packed_overrides))
        check("清理临时目录后图标设置依然有效（不再依赖临时目录）",
              tmp_meipass.exists() and
              all(os.path.isfile(p) for p in packed_overrides.values()),
              str(packed_overrides))

        # ① 软件目录旁边的 foldericons 才是第一顺位（打包后放在 exe 旁边）
        (disk_app_dir / "foldericons").mkdir(exist_ok=True)
        (disk_app_dir / "foldericons" / "语文.png").write_bytes(b"png")
        m.CONFIG_PATH.unlink(missing_ok=True)
        m.save_config(m.load_config())
        packed2 = json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))
        check("打包后软件目录旁边的 foldericons 优先",
              m.same_path(packed2["icon_settings"]["overrides"].get("语文", ""),
                          disk_app_dir / "foldericons" / "语文.png"),
              str(packed2["icon_settings"]["overrides"]))
        check("软件目录里没有的科目仍然退到第二个目录",
              m.same_path(packed2["icon_settings"]["overrides"].get("数学", ""),
                          ico_env_dir / "数学.ico"),
              str(packed2["icon_settings"]["overrides"]))

        # ② 资源管理器的文件夹图标：只认 D:\foldericons 里的 .ico，绝不写 png
        pack_folders = pack_root / "学科文件夹"
        pack_folders.mkdir(exist_ok=True)
        cfg_pack = m.load_config()
        cfg_pack["subject_paths"] = {n: str(pack_folders / n) for n in ("语文", "数学", "英语")}
        cfg_pack["icon_settings"]["ico_dir"] = str(ico_env_dir)
        cfg_pack["icon_settings"]["ico_overrides"] = {}
        cfg_pack["icon_settings"]["ico_disabled"] = {}
        m.save_config(cfg_pack)
        for _name in ("语文", "数学", "英语"):
            (pack_folders / _name).mkdir(exist_ok=True)
        m.apply_subject_folder_icons(m.load_config(),
                                     only_subjects=["语文", "数学", "英语"])
        check("只有 ico 的科目写 desktop.ini",
              (pack_folders / "数学" / "desktop.ini").is_file())
        check("desktop.ini 指向的是 .ico",
              "数学.ico" in m.read_desktop_ini_icon(pack_folders / "数学"),
              m.read_desktop_ini_icon(pack_folders / "数学"))
        check("目录里只有 png 的科目不写 desktop.ini（绝不用 png 当文件夹图标）",
              not (pack_folders / "英语" / "desktop.ini").exists())
        check("软件目录 foldericons 里的 png 也不会被拿去当文件夹图标",
              not (pack_folders / "语文" / "desktop.ini").exists()
              and m.find_subject_ico_file("语文", m.load_config()) is None,
              str(m.find_subject_ico_file("语文", m.load_config())))

        # 之前那版程序写下的“指向临时目录的 desktop.ini”不再显示成已设置
        stale_folder = pack_folders / "语文"
        gone_temp = pack_root / "上次运行解压出来的临时目录"
        (gone_temp / "foldericons").mkdir(parents=True, exist_ok=True)
        (gone_temp / "foldericons" / "语文.png").write_bytes(b"png")
        m.write_desktop_ini(stale_folder, str(gone_temp / "foldericons" / "语文.png"))
        stale_ini = m.read_desktop_ini_icon(stale_folder)
        check("指向临时目录的 desktop.ini 能被读到",
              os.path.normcase(str(gone_temp)) in os.path.normcase(stale_ini), stale_ini)
        shutil.rmtree(gone_temp, ignore_errors=True)   # 程序退出，临时目录被删掉
        stale_cfg = m.load_config()
        stale_win = m.SettingsWindow(monitor=None)
        stale_win.config = stale_cfg
        stale_win.refresh_subject_views()
        app.processEvents()
        check("desktop.ini 指的图标文件已经不在了就显示“未设置”",
              stale_win.folder_icon_overrides["语文"].text() == ""
              and stale_win.folder_icon_overrides["语文"].placeholderText() == "未设置",
              repr(stale_win.folder_icon_overrides["语文"].text()))
        stale_win.close()
        app.processEvents()

        # 上一版程序把“软件内图标”写成了临时目录里的 png：那也算“没设置”
        cfg_stale = m.load_config()
        cfg_stale["icon_settings"]["overrides"] = {
            "语文": str(gone_temp / "foldericons" / "语文.png"),   # 指向已消失的临时目录
            "历史": str(gone_temp / "foldericons" / "历史.png"),   # 同上，而且别处也没有
            "数学": str(ico_env_dir / "数学.ico"),                  # 文件还在，正常显示
        }
        m.save_config(cfg_stale)
        stale2 = m.SettingsWindow(monitor=None)
        stale2.refresh_icons_tab()
        app.processEvents()
        check("软件内图标指向已消失的临时文件时，改用真正能找到的那个",
              m.same_path(stale2.icon_overrides["语文"].text(),
                          disk_app_dir / "foldericons" / "语文.png"),
              stale2.icon_overrides["语文"].text())
        check("指向已消失的临时文件、别处也没有时显示“未设置”",
              stale2.icon_overrides["历史"].text() == ""
              and stale2.icon_overrides["历史"].placeholderText() == "未设置",
              repr(stale2.icon_overrides["历史"].text()))
        check("文件还在的单科指定照常显示",
              m.same_path(stale2.icon_overrides["数学"].text(),
                          ico_env_dir / "数学.ico"),
              stale2.icon_overrides["数学"].text())
        stale2.close()
        app.processEvents()
    finally:
        m.APP_DIR = real_app_dir2
        m.FOLDER_ICON_DIR_DEFAULT = real_ico_default2
        if had_meipass2:
            sys._MEIPASS = old_meipass2
        else:
            try:
                del sys._MEIPASS
            except AttributeError:
                pass

    # ---------- 24. 图标页“收起/展开”稳定性 ----------
    _log("\n24) 图标页的收起/展开：点完立刻刷新布局和画面")
    section = m.CollapsibleSection("测试区块", None, expanded=True)
    section.body_layout.addWidget(QLabel("里面的内容"))
    section.resize(400, 200)
    section.show()
    app.processEvents()
    tall = section.sizeHint().height()

    refreshed = []
    real_force_refresh = m.force_layout_refresh
    m.force_layout_refresh = lambda widget: (refreshed.append(widget),
                                            real_force_refresh(widget))[1]
    try:
        section.set_expanded(False)
        app.processEvents()
        check("收起时立刻做了一次布局/重绘刷新",
              bool(refreshed) and refreshed[0] is section, str(refreshed[:1]))
        check("收起后块本身变矮了", section.sizeHint().height() < tall,
              f"{tall} -> {section.sizeHint().height()}")
        check("收起后内容区不可见", section.body.isVisible() is False)
        check("收起后三角变成 ▶", section.toggle_btn.text() == "▶",
              section.toggle_btn.text())

        refreshed.clear()
        section.set_expanded(False)
        check("已经是收起状态时不再重复刷新", refreshed == [], str(refreshed))

        section.set_expanded(True)
        app.processEvents()
        check("展开时也刷新，并且内容区回来了",
              bool(refreshed) and section.body.isVisible() is True
              and section.sizeHint().height() >= tall - 2,
              f"{refreshed[:1]} {section.sizeHint().height()}")
        check("展开后三角变成 ▼", section.toggle_btn.text() == "▼")
    finally:
        m.force_layout_refresh = real_force_refresh
        section.close()
        app.processEvents()

    # 放在滚动区里也要能把高度算对（图标页就是这种结构）
    scroll = m.TouchScrollArea()
    holder = m.QWidget()
    holder_layout = m.QVBoxLayout(holder)
    box = m.CollapsibleSection("滚动区里的区块", holder, expanded=True)
    box.body_layout.addWidget(QLabel("内容"))
    holder_layout.addWidget(box)
    holder_layout.addStretch(1)
    scroll.setWidgetResizable(True)
    scroll.setWidget(holder)
    scroll.resize(360, 160)
    scroll.show()
    app.processEvents()
    height_open = holder.sizeHint().height()
    box.set_expanded(False)
    app.processEvents()
    check("滚动区里的区块收起后高度也跟着变小",
          holder.sizeHint().height() < height_open
          and box.body.isVisible() is False,
          f"{height_open} -> {holder.sizeHint().height()}")
    check("收起动作不会抛异常（force_layout_refresh 对滚动区也安全）", True)
    scroll.close()
    app.processEvents()

    # ---------- 25. 图标来源：内置图标 / 自定义图标 ----------
    _log("\n25) 图标来源：内置图标（教材封面）与自定义图标可以切换")
    _icon_backup = m.CONFIG_PATH.read_text(encoding="utf-8") if m.CONFIG_PATH.exists() else None
    real_icon_root = REPORT_PATH.parent / "文件夹图标"
    m.BUILTIN_ICON_EXTRA_DIRS.append(str(real_icon_root))
    m.clear_builtin_icon_cache()
    try:
        icon_config = m.load_config()
        check("默认图标来源是“自定义图标”",
              m.icon_source_of(icon_config) == m.ICON_SOURCE_CUSTOM
              and m.DEFAULT_ICON_SOURCE == m.ICON_SOURCE_CUSTOM,
              m.icon_source_of(icon_config))
        check("两个选项卡的名字是“内置图标”“自定义图标”",
              [title for _, title in m.ICON_SOURCES] == ["内置图标", "自定义图标"],
              str(m.ICON_SOURCES))
        check("内置图标里有九个科目",
              list(m.builtin_icon_subjects()) == list(m.BUILTIN_ICON_SUBJECTS),
              str(list(m.builtin_icon_subjects())))
        check("物理是粤教版，其余是人教版",
              m.builtin_icon_version_of("物理") == "粤教版"
              and m.builtin_icon_version_of("语文") == "人教版",
              f"{m.builtin_icon_version_of('物理')} / {m.builtin_icon_version_of('语文')}")
        check("册次按教材顺序排（语文没有必修三、必修四）",
              m.builtin_icon_books("语文") == ["必修一", "必修二",
                                              "选择性必修一", "选择性必修二", "选择性必修三"],
              str(m.builtin_icon_books("语文")))
        check("版本与素材对不上时没有册次可选",
              m.builtin_book_choices("语文", "粤教版") == [],
              str(m.builtin_book_choices("语文", "粤教版")))
        check("必修三只有英语、物理、政治",
              sorted(name for name in m.BUILTIN_ICON_SUBJECTS
                     if "必修三" in m.builtin_icon_books(name)) == ["政治", "物理", "英语"],
              str([name for name in m.BUILTIN_ICON_SUBJECTS
                   if "必修三" in m.builtin_icon_books(name)]))

        # 默认选择：高中 + 该科实有的版本 + 该科第一册
        check("默认选高中", m.builtin_icon_choice(icon_config, "语文")["stage"] == "高中",
              str(m.builtin_icon_choice(icon_config, "语文")))
        check("默认版本跟着素材走（物理默认粤教版）",
              m.builtin_icon_choice(icon_config, "物理")["version"] == "粤教版",
              str(m.builtin_icon_choice(icon_config, "物理")["version"]))

        icon_config["icon_settings"]["icon_source"] = m.ICON_SOURCE_BUILTIN
        builtin_ico = m.find_subject_ico_file("语文", icon_config)
        builtin_png = m.find_subject_icon_file("语文", icon_config)
        check("内置模式下语文拿到内置的 ico",
              builtin_ico is not None and Path(builtin_ico).is_file()
              and "必修一" in str(builtin_ico), str(builtin_ico))
        check("内置模式下界面图标也能拿到",
              builtin_png is not None and Path(builtin_png).is_file(), str(builtin_png))
        check("内置模式不和自定义目录混在一起（“其他”没有素材就是空）",
              m.find_subject_ico_file("其他", icon_config) is None
              and m.find_subject_icon_file("其他", icon_config) is None)

        # 换册次
        m.set_builtin_icon_choice(icon_config, "政治", book="必修三")
        political = m.builtin_icon_path(icon_config, "政治")
        check("换了册次就取那一册的图标",
              political is not None and political.parent.name == "必修三ICO图标",
              str(political))
        # 换成还没有素材的学段
        m.set_builtin_icon_choice(icon_config, "政治", stage="初中")
        check("选了还没收录的学段就是“暂无图标”",
              m.builtin_icon_path(icon_config, "政治") is None)
        check("学段没素材时也不会退回去用自定义图标",
              m.find_subject_ico_file("政治", icon_config) is None)
        m.set_builtin_icon_choice(icon_config, "政治", stage="高中")
        # 借别的科目的图标
        m.set_builtin_icon_choice(icon_config, "政治", icon_subject="数学", book="")
        borrowed = m.builtin_icon_path(icon_config, "政治")
        check("可以借别的科目的图标（政治用数学的封面）",
              borrowed is not None and borrowed.stem == "数学", str(borrowed))

        # 存盘再读回
        m.save_config(icon_config)
        reloaded = m.load_config()
        check("图标来源会存盘",
              m.icon_source_of(reloaded) == m.ICON_SOURCE_BUILTIN,
              m.icon_source_of(reloaded))
        check("每个科目的四个下拉会存盘",
              m.builtin_icon_choice(reloaded, "政治")["subject"] == "数学",
              str(m.builtin_icon_choice(reloaded, "政治")))
        # 手改配置写了个不存在的册次：读回来当成“用第一册”，不留空选项
        dirty = m.load_config()
        dirty["icon_settings"]["builtin"]["政治"]["book"] = "不存在的册次"
        m.save_config(dirty)
        cleaned = m.load_config()
        check("配置里写了不存在的册次会被清掉",
              cleaned["icon_settings"]["builtin"]["政治"]["book"] == "",
              str(cleaned["icon_settings"]["builtin"]["政治"]))

        # 改名：内置选择跟着科目走
        rename_cfg = m.load_config()
        renamed = m.rename_subject_in_config(rename_cfg, "政治", "政治2")
        check("改名成功", renamed is True)
        check("改名后内置选择跟着走",
              rename_cfg["icon_settings"]["builtin"].get("政治2", {}).get("subject") == "数学"
              and "政治" not in rename_cfg["icon_settings"]["builtin"],
              str(rename_cfg["icon_settings"]["builtin"]))
        check("改名后还是内置模式，不会把内置图标固化成单科指定",
              m.icon_source_of(rename_cfg) == m.ICON_SOURCE_BUILTIN
              and "政治2" not in rename_cfg["icon_settings"]["overrides"]
              and "政治2" not in rename_cfg["icon_settings"]["ico_overrides"],
              str({k: v for k, v in rename_cfg["icon_settings"]["overrides"].items()
                   if k == "政治2"}))

        # 设置窗口：两个选项卡
        m.save_config(icon_config)
        icon_win = m.SettingsWindow(monitor=None)
        icon_tabs = icon_win.icon_source_tabs
        check("设置里“图标”页有两个选项卡",
              icon_tabs.count() == 2
              and [icon_tabs.tabText(i) for i in range(2)] == ["内置图标", "自定义图标"],
              f"{icon_tabs.count()} {[icon_tabs.tabText(i) for i in range(icon_tabs.count())]}")
        check("按配置停在“内置图标”那一页", icon_tabs.currentIndex() == 0,
              str(icon_tabs.currentIndex()))
        check("每个科目一行（含“其他”）",
              set(icon_win.builtin_rows) == {item["name"] for item in icon_win.subjects()},
              str(sorted(icon_win.builtin_rows)))
        political_row = icon_win.builtin_rows["政治"]
        check("一行四个下拉 + 一个预览",
              all(key in political_row for key in ("stage", "version", "subject", "book", "preview"))
              and political_row["stage"].count() == 2
              and political_row["version"].count() == 2,
              str(sorted(political_row)))
        check("行里显示的就是配置里存的选择",
              political_row["subject"].currentText() == "数学"
              and political_row["stage"].currentText() == "高中",
              f"{political_row['stage'].currentText()}/{political_row['subject'].currentText()}")
        check("册次下拉里是这一科实有的册次",
              [political_row["book"].itemText(i) for i in range(political_row["book"].count())]
              == m.builtin_icon_books("数学"),
              str([political_row["book"].itemText(i)
                   for i in range(political_row["book"].count())]))
        check("自定义页显示的是自定义那一套，不被内置图标串味",
              m.icon_source_of(icon_win._custom_view_config()) == m.ICON_SOURCE_CUSTOM)
        # 改下拉 = 立刻存盘
        language_row = icon_win.builtin_rows["语文"]
        language_row["book"].setCurrentIndex(
            language_row["book"].findText("选择性必修二"))
        app.processEvents()
        saved_icons = m.load_config()["icon_settings"]["builtin"]["语文"]
        check("改册次会立刻写进配置", saved_icons["book"] == "选择性必修二", str(saved_icons))
        # 换图标科目：版本与册次自动跟到新科目
        language_row["subject"].setCurrentIndex(
            language_row["subject"].findText("物理"))
        app.processEvents()
        physics_choice = m.load_config()["icon_settings"]["builtin"]["语文"]
        check("换成物理时版本自动切成粤教版",
              physics_choice["version"] == "粤教版" and physics_choice["subject"] == "物理",
              str(physics_choice))
        check("换科目后册次也是物理的册次",
              physics_choice["book"] in m.builtin_icon_books("物理"),
              str(physics_choice["book"]))
        # 切选项卡 = 切来源
        icon_tabs.setCurrentIndex(1)
        app.processEvents()
        check("切到“自定义图标”就改成自定义来源",
              m.icon_source_of(icon_win.config) == m.ICON_SOURCE_CUSTOM,
              m.icon_source_of(icon_win.config))
        icon_tabs.setCurrentIndex(0)
        app.processEvents()
        check("再切回“内置图标”就改回内置来源",
              m.icon_source_of(icon_win.config) == m.ICON_SOURCE_BUILTIN,
              m.icon_source_of(icon_win.config))
        # 快速设置属于自定义那套：会自动切回自定义
        quick_dir = Path(tmpdir) / "内置图标探针_快速设置"
        quick_dir.mkdir(exist_ok=True)
        sample_ico = (real_icon_root / "ICO图标" / "文件夹图标" / "必修一ICO图标" / "语文.ico")
        if sample_ico.is_file():
            shutil.copyfile(str(sample_ico), str(quick_dir / "语文.ico"))
        # 只验“来源会切回自定义”，不去改真实科目文件夹的 desktop.ini
        real_finish_icons = icon_win.finish_folder_icons
        icon_win.finish_folder_icons = lambda **kwargs: None
        try:
            icon_win.apply_quick_icons("ico", str(quick_dir))
        finally:
            icon_win.finish_folder_icons = real_finish_icons
        app.processEvents()
        check("用“快速设置”后自动切回自定义来源",
              m.icon_source_of(icon_win.config) == m.ICON_SOURCE_CUSTOM
              and icon_tabs.currentIndex() == 1,
              f"{m.icon_source_of(icon_win.config)} / {icon_tabs.currentIndex()}")
        icon_win.close()
        app.processEvents()
        check("资源自查里有“内置图标”一行", "内置图标" in m.resource_report(),
              str([line for line in m.resource_report().splitlines() if "内置图标" in line]))
    finally:
        m.BUILTIN_ICON_EXTRA_DIRS.pop()
        if _icon_backup is None:
            m.CONFIG_PATH.unlink(missing_ok=True)
        else:
            m.CONFIG_PATH.write_text(_icon_backup, encoding="utf-8")
        m.clear_builtin_icon_cache()

    # ---------- 26. 新手向导（第一次运行） ----------
    _log("\n26) 新手向导：第一次运行时引导设置 + 上手教程")
    wizard_root = Path(tmpdir) / "新手向导"
    wizard_root.mkdir(exist_ok=True)

    # 26a) 什么时候算“第一次运行”
    saved_config_text = m.CONFIG_PATH.read_text(encoding="utf-8")
    m.CONFIG_PATH.unlink(missing_ok=True)
    check("没有配置文件时就要走新手向导", m.welcome_wizard_needed() is True)
    m.save_config(m.load_config())
    check("有配置文件后不再走向导", m.welcome_wizard_needed() is False)

    # 26b) 向导收尾：以后不再弹“开机自启动”提示
    cfg = m.load_config()
    cfg["check_autostart_on_start"] = True
    m.save_config(cfg)
    m.finish_welcome(m.load_config())
    check("向导走完后不再提示开机自启动",
          m.load_config()["check_autostart_on_start"] is False,
          str(m.load_config()["check_autostart_on_start"]))

    # 26c) 教程动图的找法：软件目录 → 打包进 exe 的内部目录
    check("还没录的动图返回 None",
          m.tutorial_gif_path("01-选择学科.gif") is None)
    gif_dir = Path(m.APP_DIR) / m.TUTORIAL_DIR_NAME
    gif_dir.mkdir(exist_ok=True)
    names = [name for name, _caption in m.WELCOME_GIFS]
    check("向导要的动图有清单（6 张，托盘菜单那张不用录）",
          len(names) == 6 and not any("托盘" in name for name in names), str(names))
    tiny_gif = bytes.fromhex(
        "47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")
    for name in names:
        (gif_dir / name).write_bytes(tiny_gif)
    check("软件目录 tutorial 里的动图能找到",
          m.tutorial_gif_path(names[0]) == gif_dir / names[0],
          str(m.tutorial_gif_path(names[0])))
    real_resource_dir = m.resource_dir
    packed_dir = wizard_root / "打包内部目录"
    (packed_dir / m.TUTORIAL_DIR_NAME).mkdir(parents=True, exist_ok=True)
    (packed_dir / m.TUTORIAL_DIR_NAME / "从包里读.gif").write_bytes(tiny_gif)
    m.resource_dir = lambda: packed_dir
    try:
        check("动图也能从打包进 exe 的内部目录读",
              m.tutorial_gif_path("从包里读.gif")
              == packed_dir / m.TUTORIAL_DIR_NAME / "从包里读.gif")
    finally:
        m.resource_dir = real_resource_dir

    # 26d) 向导本体：翻页、各页设置
    cfg = m.load_config()
    cfg["subject_paths"] = {name: str(wizard_root / "科目" / name)
                            for name in m.SUBJECTS}
    m.set_desktop_paths(cfg, [str(desktop)])
    cfg["scan_mode"] = "realtime"
    cfg["scan_interval_ms"] = 250
    m.save_config(cfg)

    wiz = m.WelcomeWizard()
    check("向导有 10 页（欢迎 → 桌面 → 科目 → 文件夹位置 → 图标 → 模式 → 自启动 → "
          "密码 → 教程 → 完成）",
          len(wiz.pages) == 10 and wiz.stack.count() == 10
          and m.GUIDE_STEP_COUNT == 8, f"{len(wiz.pages)} {m.GUIDE_STEP_COUNT}")
    check("向导是模态的：走完之前不会往下走",
          wiz.windowModality() == _Qt.ApplicationModal)
    check("第一步是欢迎页，且有“下一步”", wiz.current_index() == 0
          and wiz.next_btn.text() == "下一步"
          and wiz.prev_btn.isEnabled() is False,
          f"{wiz.current_index()} {wiz.next_btn.text()}")
    check("欢迎页脚步写着总步数", wiz.step_label.text() == f"共 {m.GUIDE_STEP_COUNT} 步",
          wiz.step_label.text())
    card_labels = [label.text() for label in wiz.findChildren(QLabel)]
    check("欢迎页有一个小的“使用推荐设置”按钮（放在左下角）",
          hasattr(wiz, "recommended_btn")
          and wiz.recommended_btn.text() == "使用推荐设置"
          and wiz.recommended_btn.isVisibleTo(wiz) is True,
          wiz.recommended_btn.text() if hasattr(wiz, "recommended_btn") else "没有")
    check("“使用推荐设置”是小按钮（不是大选项卡片）",
          wiz.recommended_btn.minimumHeight() <= 30
          and isinstance(wiz.recommended_btn, QPushButton),
          f"{wiz.recommended_btn.minimumHeight()}")
    check("每一步都有“跳过这一步”按钮",
          wiz.skip_step_btn.text() == "跳过这一步", wiz.skip_step_btn.text())
    check("欢迎页不显示“跳过这一步”，只显示“使用推荐设置”",
          wiz.skip_step_btn.isVisibleTo(wiz) is False
          and wiz.recommended_btn.isVisibleTo(wiz) is True)
    check("“下一步”按钮够大，而且带蓝色右箭头图标",
          wiz.next_btn.minimumHeight() >= 44 and wiz.next_btn.minimumWidth() >= 160
          and not wiz.next_btn.icon().isNull(),
          f"{wiz.next_btn.minimumWidth()}x{wiz.next_btn.minimumHeight()} "
          f"图标空={wiz.next_btn.icon().isNull()}")
    welcome_text = "".join(label.text() for label in wiz.pages[0].findChildren(QLabel))
    # 第 3 页（科目清单）和第 4 页（各科文件夹路径）列的是逐科条目，不参与“文字精简”的统计
    explain_text = "".join(label.text() for index, page in enumerate(wiz.pages)
                           if index not in (2, 3) for label in page.findChildren(QLabel))
    check("欢迎页文字精简（不超过 200 字）", len(welcome_text) <= 200,
          f"{len(welcome_text)} 字：{welcome_text}")
    check("向导的说明文字精简（除文件夹清单外合计不超过 1200 字）",
          len(explain_text) <= 1200, f"{len(explain_text)} 字")

    # 页脚步数要和各页标题里的“第N步”是同一套编号，别一个 1/8 一个“第一步”
    step_titles = ["第一步", "第二步", "第三步", "第四步",
                   "第五步", "第六步", "第七步", "第八步"]
    step_pairs = []
    for index, prefix in enumerate(step_titles, start=1):
        wiz.goto_page(index)
        step_pairs.append((index, wiz.step_label.text(),
                           any(label.text().startswith(prefix + " ·")
                               for label in wiz.pages[index].findChildren(QLabel))))
    wiz.goto_page(len(wiz.pages) - 1)
    finish_text = wiz.step_label.text()
    wiz.goto_page(0)
    check("页脚步数和各页标题（第一步…第八步）对得上，最后一页写“设置完成”",
          len(step_titles) == m.GUIDE_STEP_COUNT
          and all(footer == f"第 {index} / {m.GUIDE_STEP_COUNT} 步" and has_title
                  for index, footer, has_title in step_pairs)
          and finish_text == "设置完成",
          f"{step_pairs} 最后一页={finish_text!r}")

    # 推荐设置的内容
    recommended = m.recommended_settings()
    check("推荐设置就是各项默认值",
          recommended["scan_mode"] == m.DEFAULT_SCAN_MODE
          and recommended["scan_interval_ms"] == m.DEFAULT_SCAN_INTERVAL_MS
          and recommended["organize_on_start"] is False
          and recommended["autostart_enabled"] is False
          and recommended["desktop_paths"] == m.default_desktop_paths()
          and recommended["subject_paths"] == m.default_subject_paths(),
          str(recommended))
    check("补默认科目路径时不会覆盖已有设置",
          m.ensure_default_subject_paths({"subject_paths": {"语文": "E:\\我自己的\\语文"}})
          ["subject_paths"]["语文"] == "E:\\我自己的\\语文")
    cfg_probe = {"subjects": [{"name": "语文", "enabled": True}], "subject_paths": {}}
    check("缺的科目路径会补成 D:\\科目名",
          m.ensure_default_subject_paths(cfg_probe)["subject_paths"]["语文"] == "D:\\语文",
          str(cfg_probe))

    wiz.next_page()
    check("翻到第二步（桌面目录）", wiz.current_index() == 1)
    check("第二步列出了当前要扫描的桌面目录",
          [edit.text() for edit in wiz._desktop_rows] == [str(desktop)],
          str([edit.text() for edit in wiz._desktop_rows]))
    wiz.prev_page()
    check("上一步能回去", wiz.current_index() == 0)
    wiz.next_page()
    check("再下一步又回到桌面目录那一步", wiz.current_index() == 1)

    # 打开文件夹修复工具（向导里直接提供）
    tool = wiz.open_folder_fix_tool()
    check("向导里能直接打开“文件夹修复工具”",
          isinstance(tool, m.FolderFixWindow), str(type(tool)))
    check("再点一次还是同一个窗口", wiz.open_folder_fix_tool() is tool)
    tool.close()
    app.processEvents()

    # ---------- 第二步：科目（勾选启用、改名、增删） ----------
    wiz.next_page()
    check("翻到第二步（科目）", wiz.current_index() == 2)
    subject_count = len(m.load_config()["subjects"])
    check("科目这一步把现有科目都列出来",
          wiz.subject_rows_layout.count() == subject_count,
          f"{wiz.subject_rows_layout.count()} / {subject_count}")
    first_row = wiz.subject_rows_layout.itemAt(0).widget()
    row_widgets = first_row.findChildren(QWidget) if first_row is not None else []
    check("每一行都有启用勾选框、名称输入框和删除按钮",
          len(first_row.findChildren(QCheckBox)) == 1
          and len(first_row.findChildren(QLineEdit)) == 1
          and any(b.text() == "删除" for b in first_row.findChildren(QPushButton)),
          str([type(w).__name__ for w in row_widgets]))

    # 改名：路径和图标跟着走
    rename_from = m.load_config()["subjects"][0]["name"]
    rename_to = "物理改名测试"
    wiz.config = m.load_config()
    wiz.config["subject_paths"][rename_from] = rf"E:\{rename_from}"
    check("在科目页改名，文件夹位置跟着改名",
          m.rename_subject_in_config(wiz.config, rename_from, rename_to) is True
          and wiz.config["subject_paths"].get(rename_to) == rf"E:\{rename_from}",
          str(wiz.config["subject_paths"].get(rename_to)))
    check("改名后旧名字不再留着",
          rename_from not in wiz.config["subject_paths"])

    # 至少留一个启用的科目
    only_one = m.load_config()
    only_one["subjects"] = [{"name": "语文", "enabled": True}]
    wiz.config = only_one
    wiz.refresh_subject_rows()
    wiz.on_wizard_subject_toggled("语文", False)
    check("停用最后一个启用科目会被拦下来",
          wiz.config["subjects"][0]["enabled"] is True
          and "至少保留一个" in wiz.subjects_status.text(),
          wiz.subjects_status.text())

    # 删除：只剩一个时不让删
    wiz.remove_wizard_subject("语文")
    check("只剩一个科目时不让删",
          len(wiz.config["subjects"]) == 1 and "至少要留" in wiz.subjects_status.text(),
          wiz.subjects_status.text())
    wiz.config = m.load_config()
    wiz.refresh_subject_rows()

    # ---------- 第三步：文件夹位置 ----------
    wiz.next_page()
    check("翻到第三步（文件夹位置）", wiz.current_index() == 3)
    check("文件夹这一步每科一行路径",
          wiz.path_rows_layout.count() == len(m.all_subject_names(m.load_config())),
          str(wiz.path_rows_layout.count()))
    wiz.create_subject_folders()
    check("一键创建学科文件夹：提示建好了几个",
          "已经建好" in wiz.folders_status.text(), wiz.folders_status.text())
    check("学科文件夹真的建出来了",
          all((Path(m.subject_path_for(m.load_config(), name))).is_dir()
              for name in ("语文", "数学", "英语")))
    check("这一页有“打开文件夹修复工具”按钮（写明了作用）",
          any("文件夹修复工具" in b.text() for b in wiz.pages[3].findChildren(QPushButton)))

    # 改一科的路径
    path_row = wiz.path_rows_layout.itemAt(0).widget()
    path_edit = path_row.findChildren(QLineEdit)[0] if path_row is not None else None
    check("路径行里有一个可编辑的路径框", path_edit is not None)
    if path_edit is not None:
        edit_name = m.all_subject_names(wiz.config)[0]
        path_edit.setText(r"E:\向导测试\语文")
        wiz.on_wizard_path_edited(edit_name, path_edit)
        check("改过的路径写进配置",
              m.load_config()["subject_paths"].get(edit_name) == r"E:\向导测试\语文",
              str(m.load_config()["subject_paths"].get(edit_name)))
        path_edit.setText("")
        wiz.on_wizard_path_edited(edit_name, path_edit)
        check("路径清空后会还原，不会写空值",
              m.load_config()["subject_paths"].get(edit_name) == r"E:\向导测试\语文")

    # ---------- 第四步：图标路径 ----------
    wiz.next_page()
    check("翻到第四步（图标）", wiz.current_index() == 4)
    check("图标这一步同时给出界面图标和文件夹图标两个目录",
          set(wiz.icon_dir_edits) == {"png_dir", "ico_dir"}
          and all(edit.text() for edit in wiz.icon_dir_edits.values()),
          str({k: e.text() for k, e in wiz.icon_dir_edits.items()}))
    wiz.apply_icon_dir("ico_dir", r"E:\我的图标")
    check("改图标目录会写进配置，输入框也跟着变",
          m.load_config()["icon_settings"]["ico_dir"] == r"E:\我的图标"
          and wiz.icon_dir_edits["ico_dir"].text() == r"E:\我的图标",
          str(m.load_config()["icon_settings"].get("ico_dir")))
    wiz.reset_icon_dir("ico_dir")
    check("点“用默认”回到默认目录",
          m.load_config()["icon_settings"]["ico_dir"]
          == m.default_icon_settings(detect=False)["ico_dir"],
          str(m.load_config()["icon_settings"].get("ico_dir")))

    # ---------- 第五步：识别模式 ----------
    wiz.next_page()
    check("翻到第五步（识别模式）", wiz.current_index() == 5)
    check("默认选中实时模式", wiz.current_mode() == "realtime")
    check("实时模式下显示检测间隔", wiz.interval_row.isVisibleTo(wiz) is True)
    check("实时模式下不显示“启动时整理”",
          wiz.organize_on_start_checkbox.isVisibleTo(wiz) is False)

    wiz.interval_edit.setText("abc")
    check("检测间隔填错时给红字提示",
          wiz.interval_error.isVisibleTo(wiz) is True
          and "输入不合法" in wiz.interval_error.text(), wiz.interval_error.text())
    check("检测间隔填错时不让翻页", wiz.next_page() is None
          and wiz.current_index() == 5, str(wiz.current_index()))
    wiz.interval_edit.setText("300")
    wiz.next_page()
    check("改成合法值就能继续，并且存进配置",
          wiz.current_index() == 6
          and m.load_config()["scan_interval_ms"] == 300
          and m.load_config()["scan_mode"] == "realtime",
          f"{wiz.current_index()} {m.load_config()['scan_interval_ms']}")

    wiz.prev_page()
    wiz.mode_buttons["manual"].setChecked(True)
    app.processEvents()
    check("换成手动模式后：间隔藏起来，“启动时整理”露出来",
          wiz.interval_row.isVisibleTo(wiz) is False
          and wiz.organize_on_start_checkbox.isVisibleTo(wiz) is True)
    wiz.organize_on_start_checkbox.setChecked(True)
    wiz.next_page()
    check("手动模式也存进配置",
          m.load_config()["scan_mode"] == "manual"
          and m.load_config()["organize_on_start"] is True,
          f"{m.load_config()['scan_mode']} {m.load_config()['organize_on_start']}")

    # 第六步：开机自启动
    check("翻到第六步（开机自启动）", wiz.current_index() == 6)
    autostart_calls = []
    real_set_autostart = m.set_autostart
    m.set_autostart = lambda enabled: autostart_calls.append(bool(enabled))
    try:
        wiz.autostart_checkbox.setChecked(True)
        wiz.next_page()
        check("勾了开机自启动就真的去设置",
              autostart_calls == [True] and m.load_config()["autostart_enabled"] is True,
              f"{autostart_calls} {m.load_config().get('autostart_enabled')}")
    finally:
        m.set_autostart = real_set_autostart

    # 第六步之后：管理员密码（和“设置 → 其他 → 管理员密码”里的完全一样）
    check("翻到密码这一步", wiz.current_index() == 7)
    scope_labels = [box.text() for box in wiz.scope_boxes.values()]
    check("密码页和设置里一致：启用勾选框 + 四个作用范围 + 设置密码按钮",
          wiz.password_checkbox.text() == "启用管理员密码"
          and scope_labels == [text for _key, text in m.PASSWORD_SCOPES]
          and wiz.password_btn.text() == "设置管理员密码"
          and wiz.scope_box.isEnabled() is False,
          f"{scope_labels} {wiz.password_btn.text()}")
    check("默认不启用管理员密码", m.load_config()["password"]["enabled"] is False)

    # 跳过这一步 = 不启用密码，直接到教程页
    wiz.skip_current_step()
    check("跳过密码这步：保持不启用，直接到教程页",
          m.load_config()["password"]["enabled"] is False
          and wiz.current_index() == 8,
          f"{m.load_config()['password']['enabled']} {wiz.current_index()}")

    # 勾上 = 弹出设置密码窗口；取消则勾选还原、配置不写
    real_run_dialog = m.run_dialog
    real_ask_password = m.ask_admin_password
    try:
        wiz.goto_page(7)
        m.run_dialog = lambda dialog: m.QDialog.Rejected
        wiz.password_checkbox.setChecked(True)
        check("点“启用”会弹出设置密码窗口；取消后勾选还原、配置不写",
              wiz.password_checkbox.isChecked() is False
              and m.load_config()["password"]["enabled"] is False,
              f"{wiz.password_checkbox.isChecked()}")

        m.run_dialog = lambda dialog: m.QDialog.Accepted
        wiz.password_checkbox.setChecked(True)
        cfg_password = m.load_config()["password"]
        check("设好密码后写进配置，四个作用范围默认全选，按钮变“修改管理员密码”",
              cfg_password["enabled"] is True
              and all(cfg_password["scopes"].get(key, False)
                      for key, _text in m.PASSWORD_SCOPES)
              and wiz.password_btn.text() == "修改管理员密码"
              and wiz.scope_box.isEnabled() is True,
              f"{cfg_password['enabled']} {cfg_password['scopes']}")

        # 取消勾选作用范围要输密码
        m.ask_admin_password = lambda *a, **k: False
        wiz.scope_boxes["exit"].setChecked(False)
        check("取消勾选作用范围要密码，验证不过就还原",
              wiz.scope_boxes["exit"].isChecked() is True)

        # 关闭密码也要输密码
        wiz.password_checkbox.setChecked(False)
        check("关闭密码要密码，验证不过就保持启用",
              wiz.password_checkbox.isChecked() is True
              and m.load_config()["password"]["enabled"] is True)

        m.ask_admin_password = lambda *a, **k: True
        wiz.password_checkbox.setChecked(False)
        check("验证通过后能关掉密码",
              wiz.password_checkbox.isChecked() is False
              and m.load_config()["password"]["enabled"] is False)
    finally:
        m.run_dialog = real_run_dialog
        m.ask_admin_password = real_ask_password
        # 别把密码状态留给后面的测试
        restore_cfg = m.load_config()
        restore_cfg["password"]["enabled"] = False
        m.save_config(restore_cfg)
        wiz.config = m.load_config()
        wiz.refresh_password_scope_state()

    # ---------- 26d-2) “跳过这一步”= 写入推荐设置 ----------
    settings_pages = sorted(m.RECOMMENDED_STEP_KEYS)
    skip_visible = []
    for index in settings_pages:
        wiz.goto_page(index)
        skip_visible.append((index, wiz.skip_step_btn.isVisibleTo(wiz)))
    wiz.goto_page(len(wiz.pages) - 2)          # 教程页
    tutorial_skip = wiz.skip_step_btn.isVisibleTo(wiz)
    wiz.goto_page(len(wiz.pages) - 1)          # 最后一页
    finish_skip = wiz.skip_step_btn.isVisibleTo(wiz)
    check("每一步设置都显示“跳过这一步”，教程页和最后一页不显示",
          len(settings_pages) == m.GUIDE_STEP_COUNT - 1
          and all(ok for _index, ok in skip_visible)
          and tutorial_skip is False and finish_skip is False,
          f"{skip_visible} 教程页={tutorial_skip} 最后一页={finish_skip}")
    check("“跳过这一步”在密码那步也会写入推荐值（= 不启用密码）",
          m.RECOMMENDED_STEP_KEYS.get(7) == ("password_enabled",)
          and m.recommended_settings()["password_enabled"] is False,
          str(m.RECOMMENDED_STEP_KEYS.get(7)))

    # 桌面目录那一步：改乱了再跳过，应该回到自动识别到的桌面
    wiz.goto_page(1)
    check("桌面目录这一步显示“跳过这一步”", wiz.skip_step_btn.isVisibleTo(wiz) is True)
    wiz._desktop_rows[0].setText(r"E:\乱写的桌面")
    check("先把桌面目录改乱", wiz._desktop_rows[0].text() == r"E:\乱写的桌面")
    wiz.skip_current_step()
    check("跳过桌面目录这步：写入推荐值（自动识别到的桌面）",
          m.load_config()["desktop_paths"] == m.default_desktop_paths()
          and wiz.current_index() == 2,
          f"{m.load_config()['desktop_paths']} {wiz.current_index()}")
    check("跳过之后界面上的路径也跟着回填",
          [edit.text() for edit in wiz._desktop_rows]
          == [m.normalize_path(p) for p in m.default_desktop_paths()],
          str([edit.text() for edit in wiz._desktop_rows]))

    # ---------- 26d-5) 动画：换页淡入淡出 + 轻微翻页（页面本身不再上下抖） ----------
    wiz.goto_page(1)
    page_now = wiz.pages[1]
    targets = [getattr(item, "targetObject", lambda: None)() for item in wiz._animations]
    overlays = [child for child in wiz.stack.findChildren(QLabel)
                if child.parent() is wiz.stack and not child.pixmap().isNull()]
    pos_ends = [item.endValue() for item in wiz._animations
                if bytes(item.propertyName()) == b"pos"]
    opacity_anims = [item for item in wiz._animations
                     if bytes(item.propertyName()) == b"opacity"]
    check("换页动画：抓上一页的画面盖在新页上淡出（不是把页面上下抖）",
          bool(overlays) and bool(opacity_anims)
          and all(target is not page_now for target in targets),
          f"遮罩={len(overlays)} 淡入={len(opacity_anims)} "
          f"目标={[type(t).__name__ for t in targets]}")
    check("翻页遮罩只横向滑（纵向为 0，不会上下抖）",
          bool(pos_ends) and all(point.y() == 0 for point in pos_ends),
          str([(point.x(), point.y()) for point in pos_ends]))
    # 下一步往左翻、上一步往右翻（方向相反）
    wiz.goto_page(2)
    wiz._animations[:] = []
    wiz.goto_page(3)
    forward_ends = [item.endValue().x() for item in wiz._animations
                    if bytes(item.propertyName()) == b"pos"]
    wiz._animations[:] = []
    wiz.goto_page(2)
    back_ends = [item.endValue().x() for item in wiz._animations
                 if bytes(item.propertyName()) == b"pos"]
    check("下一步：上一页往左翻走",
          bool(forward_ends) and all(x < 0 for x in forward_ends), str(forward_ends))
    check("上一步：上一页往右翻回（和下一步相反）",
          bool(back_ends) and all(x > 0 for x in back_ends), str(back_ends))
    probe_widget = m.QWidget()
    probe_widget.resize(100, 60)
    made = m.animate_fade_slide(probe_widget, keep=[])
    check("动画工具本身能用（返回动画对象、不抛异常）",
          isinstance(made, list) and len(made) >= 1, str(made))
    check("默认只淡入、不移动控件（避免和布局打架）",
          inspect.signature(m.animate_fade_slide).parameters["offset"].default == 0)
    check("动画时长不超过 400 毫秒（太快太慢都不好看）",
          0 < m.WIZARD_ANIM_MS <= 400, str(m.WIZARD_ANIM_MS))
    check("向导打开时会整窗淡入（showEvent 里做了处理）",
          "windowOpacity" in inspect.getsource(m.WelcomeWizard.showEvent))
    probe_widget.deleteLater()

    # 定时模式的时间点：和设置里一致（一行一个，可加可删，能改）
    wiz.goto_page(5)
    check("实时模式下不显示定时时间点", wiz.schedule_box.isVisibleTo(wiz) is False)
    wiz.mode_buttons["schedule"].setChecked(True)
    app.processEvents()
    check("选定时模式后出现时间点设置（和设置里一致）",
          wiz.schedule_box.isVisibleTo(wiz) is True
          and wiz.add_schedule_btn.text() == "添加时间点")
    wiz.add_schedule_time()
    wiz.add_schedule_time()
    app.processEvents()
    times = m.schedule_times_of(m.load_config())
    check("能添加多个时间点，并写进配置",
          len(times) == 2 and len(wiz.schedule_rows) == 2, f"{times}")
    check("时间点默认落在 07:00~22:30 之间", all("07:00" <= t <= "22:30" for t in times),
          str(times))
    # 改一个时间
    first_edit = wiz.schedule_rows[0]["edit"]
    first_edit.setTime(m.QTime.fromString("09:30", "HH:mm"))
    app.processEvents()
    check("改时间点会写进配置",
          m.schedule_times_of(m.load_config())[0] == "09:30",
          str(m.schedule_times_of(m.load_config())))
    # 重复的时间点会被还原
    wiz.schedule_rows[1]["edit"].setTime(m.QTime.fromString("09:30", "HH:mm"))
    app.processEvents()
    check("重复的时间点会被还原（不会写进配置）",
          len(set(m.schedule_times_of(m.load_config()))) == 2
          and m.schedule_times_of(m.load_config())[1] != "09:30",
          str(m.schedule_times_of(m.load_config())))
    wiz.delete_schedule_time(0)
    app.processEvents()
    check("能删除时间点",
          len(m.schedule_times_of(m.load_config())) == 1 and len(wiz.schedule_rows) == 1,
          str(m.schedule_times_of(m.load_config())))
    check("时间点全部删掉时会提示定时整理不会执行",
          (wiz.delete_schedule_time(0), app.processEvents(),
           "不会执行" in wiz.schedule_status.text())[2],
          wiz.schedule_status.text())

    # 换成手动模式：时间点设置藏起来，“启动时整理”露出来
    wiz.mode_buttons["manual"].setChecked(True)
    app.processEvents()
    check("手动模式不显示时间点", wiz.schedule_box.isVisibleTo(wiz) is False)

    # 识别模式那一步：改成手动 + 勾上“启动时整理”，跳过应恢复成实时
    wiz.goto_page(5)
    wiz.mode_buttons["manual"].setChecked(True)
    wiz.organize_on_start_checkbox.setChecked(True)
    app.processEvents()
    wiz.skip_current_step()
    saved_mode = m.load_config()
    check("跳过识别模式这步：写回推荐的实时模式 + 默认间隔",
          saved_mode["scan_mode"] == m.DEFAULT_SCAN_MODE
          and saved_mode["scan_interval_ms"] == m.DEFAULT_SCAN_INTERVAL_MS
          and saved_mode["organize_on_start"] is False,
          f"{saved_mode['scan_mode']} {saved_mode['scan_interval_ms']} "
          f"{saved_mode['organize_on_start']}")
    check("跳过之后界面也回到实时模式",
          wiz.current_mode() == "realtime"
          and wiz.interval_edit.text() == m.format_interval_ms(m.DEFAULT_SCAN_INTERVAL_MS)
          and wiz.organize_on_start_checkbox.isChecked() is False,
          f"{wiz.current_mode()} {wiz.interval_edit.text()}")

    # 开机自启动那一步：跳过 = 不开（但不去动系统的启动项）
    wiz.goto_page(6)
    wiz.autostart_checkbox.setChecked(True)
    autostart_calls.clear()
    m.set_autostart = lambda enabled: autostart_calls.append(bool(enabled))
    try:
        wiz.skip_current_step()
        saved_cfg = m.load_config()
        check("跳过开机自启动这步：配置里记成“不开”，并且不碰系统启动项",
              saved_cfg["autostart_enabled"] is False and autostart_calls == [],
              f"{saved_cfg['autostart_enabled']} {autostart_calls}")
        check("跳过之后勾选框也取消掉",
              wiz.autostart_checkbox.isChecked() is False)
    finally:
        m.set_autostart = real_set_autostart
        autostart_calls.clear()

    # ---------- 26d-3) 欢迎页“使用推荐设置” ----------
    cfg = m.load_config()
    cfg["scan_mode"] = "manual"
    cfg["scan_interval_ms"] = 999
    cfg["organize_on_start"] = True
    cfg["autostart_enabled"] = True
    cfg["check_autostart_on_start"] = True
    m.save_config(cfg)
    wiz.config = m.load_config()
    wiz.goto_page(0)
    wiz.use_recommended()
    app.processEvents()
    recommended_now = m.load_config()
    check("点“使用推荐设置”直接到最后一页",
          wiz.current_index() == len(wiz.pages) - 1
          and wiz.next_btn.text() == "开始使用", str(wiz.current_index()))
    check("“使用推荐设置”把推荐值都写进配置",
          recommended_now["scan_mode"] == m.DEFAULT_SCAN_MODE
          and recommended_now["scan_interval_ms"] == m.DEFAULT_SCAN_INTERVAL_MS
          and recommended_now["organize_on_start"] is False
          and recommended_now["autostart_enabled"] is False
          and recommended_now["desktop_paths"] == m.default_desktop_paths(),
          str({k: recommended_now[k] for k in ("scan_mode", "scan_interval_ms",
                                              "organize_on_start", "autostart_enabled")}))
    check("最后一页有个按钮可以回头看教程",
          any("教程" in b.text() for b in wiz.pages[-1].findChildren(QPushButton)))
    # 26d-4) 动图的尺寸：整屏录的动图要缩到放得下，别撑出横向滚动条
    check("动图缩放的算法：整屏动图会等比缩到上限内",
          m.fit_gif_size(1920, 1080) == (747, 420), str(m.fit_gif_size(1920, 1080)))
    check("动图缩放：小的动图不放大",
          m.fit_gif_size(400, 300) == (400, 300), str(m.fit_gif_size(400, 300)))
    check("动图缩放：尺寸不合法时不乱来",
          m.fit_gif_size(0, 0) == (0, 0) and m.fit_gif_size("x", "y") == (0, 0))

    real_fit = m.fit_gif_size
    m.fit_gif_size = lambda *a, **k: (160, 90)
    try:
        wiz_scale = m.WelcomeWizard()
        gif_labels = [label for label in wiz_scale.pages[len(wiz_scale.pages) - 2]
                      .findChildren(QLabel)
                      if label.movie() is not None]
        check("动图会按算出来的尺寸缩放后再播",
              gif_labels and gif_labels[0].movie().scaledSize() == _QSize(160, 90)
              and gif_labels[0].size() == _QSize(160, 90),
              str([(l.size(), l.movie().scaledSize()) for l in gif_labels[:1]]))
        wiz_scale.close()
        app.processEvents()
    finally:
        m.fit_gif_size = real_fit

    tutorial_index = len(wiz.pages) - 2
    wiz.goto_page(tutorial_index)
    check("从最后一页能回到教程页", wiz.current_index() == tutorial_index)

    # 第六步：教程页
    check("翻到第六步（上手教程）", wiz.current_index() == tutorial_index)
    tutorial_page = wiz.pages[tutorial_index]
    tutorial_text = " ".join(label.text() for label in tutorial_page.findChildren(QLabel))
    check("教程页写了一行三个动作",
          "选学科" in tutorial_text and "撤销" in tutorial_text,
          tutorial_text[:120])
    # 动图改成一张一张看：切到哪张才播哪张
    check("教程页一次只显示一张动图（有上一张/下一张和计数）",
          wiz.gif_counter.text() == f"第 1 / {len(m.WELCOME_GIFS)} 张"
          and wiz.gif_prev_btn.isEnabled() is False
          and wiz.gif_next_btn.isEnabled() is True
          and wiz.gif_caption.text() == m.WELCOME_GIFS[0][1],
          f"{wiz.gif_counter.text()} {wiz.gif_caption.text()}")
    wiz.step_gif(1)
    app.processEvents()
    check("点“下一张”换成第二张",
          wiz.gif_counter.text() == f"第 2 / {len(m.WELCOME_GIFS)} 张"
          and wiz.gif_caption.text() == m.WELCOME_GIFS[1][1],
          f"{wiz.gif_counter.text()} {wiz.gif_caption.text()}")
    wiz.gif_next_btn.click()
    app.processEvents()
    check("点“下一张”按钮也能翻页",
          wiz.gif_counter.text() == f"第 3 / {len(m.WELCOME_GIFS)} 张",
          wiz.gif_counter.text())
    wiz.gif_prev_btn.click()
    app.processEvents()
    check("点“上一张”能翻回去",
          wiz.gif_counter.text() == f"第 2 / {len(m.WELCOME_GIFS)} 张",
          wiz.gif_counter.text())
    wiz.show_gif(len(m.WELCOME_GIFS) - 1)
    app.processEvents()
    check("翻到最后一张时“下一张”变灰",
          wiz.gif_next_btn.isEnabled() is False and wiz.gif_prev_btn.isEnabled() is True)
    check("教程页不再有“打开软件目录”按钮",
          "打开软件目录" not in [b.text() for b in tutorial_page.findChildren(QPushButton)],
          str([b.text() for b in tutorial_page.findChildren(QPushButton)]))

    # 你录好的真实动图：播起来、只播当前这张、不会撑出横向滚动条
    real_gif_dir = Path(SRC.parent) / m.TUTORIAL_DIR_NAME
    real_gif = real_gif_dir / names[1]
    if real_gif.is_file():
        real_finder = m.tutorial_gif_path
        m.tutorial_gif_path = lambda name: (
            real_gif_dir / name if (real_gif_dir / name).is_file() else real_finder(name))
        try:
            wiz_real = m.WelcomeWizard()
            wiz_real.resize(900, 760)
            wiz_real.show()
            wiz_real.goto_page(tutorial_index)
            app.processEvents()
            check("真动图在播",
                  wiz_real.gif_view.movie() is not None
                  and wiz_real.gif_view.movie().state() == m.QMovie.Running,
                  str(wiz_real.gif_view.movie().state()
                      if wiz_real.gif_view.movie() else None))
            first_movie = wiz_real.gif_view.movie()
            wiz_real.step_gif(1)
            app.processEvents()
            check("换到下一张时，上一张停下来、当前这张在播",
                  first_movie.state() != m.QMovie.Running
                  and wiz_real.gif_view.movie() is not first_movie
                  and wiz_real.gif_view.movie().state() == m.QMovie.Running,
                  f"{first_movie.state()} "
                  f"{wiz_real.gif_view.movie().state() if wiz_real.gif_view.movie() else None}")
            check("同时在播的只有一张",
                  len([mv for mv in wiz_real.gif_movies.values()
                       if mv.state() == m.QMovie.Running]) == 1,
                  str({k: v.state() for k, v in wiz_real.gif_movies.items()}))
            size = wiz_real.gif_view.size()
            check("真动图缩小到上限之内（宽 ≤ 760、高 ≤ 420）",
                  size.width() <= m.WELCOME_GIF_MAX_WIDTH
                  and size.height() <= m.WELCOME_GIF_MAX_HEIGHT
                  and size.width() > 100,
                  f"{size.width()}x{size.height()}")
            scroll = wiz_real.pages[tutorial_index].scroll
            check("真动图放进教程页后没有横向滚动条",
                  scroll.horizontalScrollBar().maximum() == 0,
                  str(scroll.horizontalScrollBar().maximum()))
            wiz_real.close()
            app.processEvents()
        finally:
            m.tutorial_gif_path = real_finder
    else:
        check("（你录好的动图不在项目目录里，跳过真图检查）", True)
    buttons = [b.text() for b in tutorial_page.findChildren(QPushButton)]
    check("教程页有教程视频按钮和代码仓库按钮",
          m.TUTORIAL_VIDEO_TEXT in buttons
          and any("GitHub" in text for text in buttons), str(buttons))
    check("仓库还没建好时按钮是灰的",
          all(b.isEnabled() for b in tutorial_page.findChildren(QPushButton)
              if m.TUTORIAL_VIDEO_TEXT in b.text())
          and not all(b.isEnabled() for b in tutorial_page.findChildren(QPushButton)
                      if "GitHub" in b.text()))
    real_github = m.GITHUB_URL
    try:
        m.GITHUB_URL = "https://github.com/example/repo"
        wiz2 = m.WelcomeWizard()
        github_btns = [b for b in wiz2.pages[len(wiz2.pages) - 2].findChildren(QPushButton)
                       if "GitHub" in b.text()]
        check("填好仓库地址后按钮就能点", github_btns and github_btns[0].isEnabled())
        wiz2.close()
        app.processEvents()
    finally:
        m.GITHUB_URL = real_github

    # 第七步：完成
    wiz.goto_page(len(wiz.pages) - 1)
    check("最后一页按钮变成“开始使用”", wiz.next_btn.text() == "开始使用",
          wiz.next_btn.text())
    check("完成页说明了接下来怎么用（托盘、修复工具、恢复默认）",
          "托盘" in " ".join(l.text() for l in wiz.pages[len(wiz.pages) - 1]
                                .findChildren(QLabel)))
    wiz.next_page()
    check("点“开始使用”后向导结束（可以继续正常启动）",
          wiz.result() == m.QDialog.Accepted, str(wiz.result()))
    wiz.close()
    app.processEvents()

    # 26e) 主流程顺序：向导在主流程之前，第一次运行不弹开机自启动提示
    main_src = inspect.getsource(m.main)
    check("向导在启动托盘/监控之前先跑完",
          main_src.index("WelcomeWizard()") < main_src.index("TrayController(")
          and main_src.index("WelcomeWizard()") < main_src.index("DesktopMonitor("),
          "向导位置不对")
    check("第一次运行不弹“开机自启动”提示（向导里已经问过）",
          main_src.index("show_autostart_prompt()") > main_src.index("elif not first_run"),
          "提示框位置不对")
    check("第一次运行会自动创建配置文件", "save_config(config)" in main_src)

    m.CONFIG_PATH.write_text(saved_config_text, encoding="utf-8")

    # ---------- 26f. 软件日志：开关、写入、筛选、查看窗口 ----------
    _log("\n26f) 软件日志")
    check("日志目录就是软件目录下的 log（不是打包临时目录）",
          m.log_dir() == Path(m.APP_DIR) / m.LOG_DIR_NAME
          and m.LOG_DIR_NAME == "log",
          str(m.log_dir()))
    check("日志默认是开的（老配置里没有这一项也按开算）",
          m.log_enabled({"logging_enabled": True}) is True
          and m.log_enabled({}) is True
          and m.log_enabled({"logging_enabled": False}) is False)
    check("配置里能存住日志开关",
          m.load_config().get("logging_enabled") is not None)

    # 先把目录清干净，再写几条不同类型的日志
    for old in m.list_log_files():
        old.unlink(missing_ok=True)
    cfg_log = m.load_config()
    cfg_log["logging_enabled"] = True
    m.save_config(cfg_log)
    m.log_startup(cfg_log)
    m.log_info("桌面“D:\\Desktop”发现新文件：笔记.txt")
    m.log_warn("文件仍在复制，暂不移动：视频.mp4")
    m.log_error("移动失败：作业.docx\n原因：目标被占用")
    log_files = m.list_log_files()
    check("日志写到按日期命名的文件里",
          len(log_files) == 1
          and log_files[0].name == datetime.date.today().isoformat() + ".txt"
          and log_files[0].parent == m.log_dir(),
          str([p.name for p in log_files]))
    log_text = log_files[0].read_text(encoding="utf-8")
    check("日志里记了软件信息、业务事件和报错",
          "软件启动：桌面课代表 DeskPrefect" in log_text
          and "发现新文件：笔记.txt" in log_text
          and "文件仍在复制" in log_text
          and "[错误] 移动失败：作业.docx" in log_text
          and "原因：目标被占用" in log_text,
          log_text[:80])

    entries = m.parse_log_entries(log_text)
    check("日志能拆成一条一条（多行的算一条）",
          len(entries) == 4
          and entries[-1]["level"] == "error"
          and entries[-1]["lines"][0] == "移动失败：作业.docx"
          and "原因：目标被占用" in entries[-1]["lines"],
          f"{len(entries)} 条")
    check("能按类型筛选（只看错误）",
          [e["lines"][0] for e in m.filter_log_entries(entries, level="error")]
          == ["移动失败：作业.docx"])
    check("能按关键词筛选",
          len(m.filter_log_entries(entries, keyword="笔记")) == 1
          and len(m.filter_log_entries(entries, keyword="作业")) == 1
          and m.filter_log_entries(entries, keyword="不存在的东西") == [])
    check("拼回来的文本和原始样子一致",
          re.search(r"\d{2}:\d{2}:\d{2} \[", m.format_log_entries(entries)) is not None
          and "作业.docx" in m.format_log_entries(entries),
          m.format_log_entries(entries)[:40])

    # 关掉就不再写
    before_text = log_files[0].read_text(encoding="utf-8")
    cfg_log["logging_enabled"] = False
    m.save_config(cfg_log)
    m.log_info("这条不该被写进去")
    check("关掉日志后不再写文件",
          log_files[0].read_text(encoding="utf-8") == before_text)
    check("关掉开关时 log_enabled 也是 False", m.log_enabled() is False)

    # 太旧的日志会被清掉
    old_day = datetime.date.today() - datetime.timedelta(days=m.LOG_KEEP_DAYS + 5)
    old_path = m.log_dir() / f"{old_day:%Y-%m-%d}.txt"
    old_path.write_text("00:00:00 [信息] 很久以前的日志\n", encoding="utf-8")
    removed_logs = m.prune_logs()
    check("超过保留天数的日志会被清理",
          removed_logs >= 1 and not old_path.exists()
          and log_files[0].exists(), f"清理 {removed_logs} 个")

    # 查看窗口
    cfg_log["logging_enabled"] = True
    m.save_config(cfg_log)
    log_win = m.LogWindow()
    log_win.resize(820, 620)
    log_win.show()
    app.processEvents()
    check("日志窗口能列出日期和类型",
          log_win.date_combo.count() >= 2
          and log_win.date_combo.itemText(0) == m.LogWindow.ALL_DATES
          and log_win.date_combo.itemText(1) == datetime.date.today().isoformat()
          and [log_win.level_combo.itemText(i)
               for i in range(log_win.level_combo.count())]
          == ["全部类型", "信息", "警告", "错误"],
          f"{[log_win.date_combo.itemText(i) for i in range(log_win.date_combo.count())]}")
    check("日志窗口默认显示全部日志、从新到旧",
          "软件启动" in log_win.browser.toPlainText()
          and log_win.browser.verticalScrollBar().value() == 0
          and "共 4 条" in log_win.status_label.text(),
          log_win.status_label.text())
    log_win.level_combo.setCurrentIndex(3)      # 错误
    app.processEvents()
    check("在窗口里按“错误”筛选只剩报错那条",
          "移动失败" in log_win.browser.toPlainText()
          and "发现新文件" not in log_win.browser.toPlainText()
          and "显示 1 条" in log_win.status_label.text(),
          log_win.status_label.text())
    log_win.level_combo.setCurrentIndex(0)
    log_win.keyword_edit.setText("笔记")
    app.processEvents()
    check("在窗口里按关键词筛选",
          "笔记.txt" in log_win.browser.toPlainText()
          and "移动失败" not in log_win.browser.toPlainText(),
          log_win.browser.toPlainText()[:60])
    log_win.keyword_edit.setText("绝对不存在的关键词")
    app.processEvents()
    check("筛不到时给一句话，不是空白",
          "没有符合当前筛选条件的日志" in log_win.browser.toPlainText(),
          log_win.browser.toPlainText()[:40])
    log_win.keyword_edit.setText("")
    log_win.date_combo.setCurrentIndex(0)
    check("日志窗口只读、能鼠标拖动/触屏滑动、有“打开日志文件夹”",
          log_win.browser.isReadOnly() is True
          and isinstance(log_win.browser, m.MarkdownBrowser)
          and isinstance(getattr(log_win.browser, "_touch", None), m.TouchScrollGesture)
          and log_win.open_dir_btn.text() == "打开日志文件夹")
    log_win.reload()
    check("刷新之后日期列表还在",
          log_win.date_combo.count() >= 2)

    # “打开日志文件夹”也是打开外部窗口，和别处一样要先检查有没有待处理的文件
    log_settings2 = m.SettingsWindow(monitor=None)
    log_settings2.config["logging_enabled"] = True
    log_settings2.persist(silent=True)
    guard_win = log_settings2.open_log_window()
    guard_win.reload()
    real_guard2 = log_settings2.guard_pending
    real_startfile2 = os.startfile
    opened_by_log = []
    try:
        log_settings2.guard_pending = lambda: False
        os.startfile = lambda target: opened_by_log.append(str(target))
        guard_win.open_log_dir()
        check("没有待处理文件时能打开日志文件夹",
              len(opened_by_log) == 1 and str(m.log_dir()) in opened_by_log[0],
              str(opened_by_log))
        opened_by_log.clear()
        guard_calls2 = []
        log_settings2.guard_pending = lambda: (guard_calls2.append(True), True)[1]
        guard_win.open_log_dir()
        check("有待处理文件时“打开日志文件夹”会被拦住（和别处一致）",
              guard_calls2 == [True] and opened_by_log == [],
              f"{guard_calls2} {opened_by_log}")
        check("日志窗口能顺着父窗口找到设置窗口的判断",
              guard_win.guard_pending() is True)

        # 说明窗口里的外部链接同样要拦（窗口内的 #锚点跳转不受影响）
        guard_calls2.clear()
        docs_guard = m.DocsWindow(log_settings2)
        docs_guard.browser.activate_link("https://example.com/")
        check("说明窗口里的外部链接也会先检查待处理文件",
              guard_calls2 == [True] and opened_by_log == [],
              f"{guard_calls2} {opened_by_log}")
        check("说明窗口里点目录锚点不受影响（不查待处理文件）",
              docs_guard.browser.activate_link("#sec-1") is True
              and guard_calls2 == [True],
              f"{guard_calls2}")
        docs_guard.close()
    finally:
        log_settings2.guard_pending = real_guard2
        os.startfile = real_startfile2
        guard_win.close()
        log_settings2.close()
    log_win.close()

    # 设置窗口里的开关和入口
    log_settings = m.SettingsWindow(monitor=None)
    check("设置 → 其他里有日志开关和“查看软件日志”",
          hasattr(log_settings, "logging_checkbox")
          and isinstance(log_settings.logging_checkbox, QCheckBox)
          and "查看软件日志" in buttons_all(log_settings),
          str(buttons_all(log_settings))[:80])
    log_settings.config["logging_enabled"] = True
    log_settings.persist(silent=True)
    opened_log = log_settings.open_log_window()
    check("点“查看软件日志”弹出日志窗口",
          isinstance(opened_log, m.LogWindow)
          and log_settings.open_log_window() is opened_log)
    opened_log.close()
    log_settings.logging_checkbox.setChecked(False)
    app.processEvents()
    check("在设置里关掉日志会写进配置",
          m.load_config()["logging_enabled"] is False)
    log_settings.logging_checkbox.setChecked(True)
    app.processEvents()
    check("再打开又写回来", m.load_config()["logging_enabled"] is True)
    log_settings.close()

    # 向导欢迎页上的开关
    wiz_log = m.WelcomeWizard()
    check("欢迎页上有“记录软件日志”开关，默认跟着配置",
          hasattr(wiz_log, "logging_checkbox")
          and wiz_log.logging_checkbox.text() == "记录软件日志"
          and wiz_log.logging_checkbox.isChecked() is True)
    wiz_log.logging_checkbox.setChecked(False)
    app.processEvents()
    check("欢迎页上关掉也立刻写进配置",
          m.load_config()["logging_enabled"] is False)
    wiz_log.logging_checkbox.setChecked(True)
    app.processEvents()
    check("欢迎页上再打开也写回来", m.load_config()["logging_enabled"] is True)
    check("“使用推荐设置”里日志是开的",
          m.recommended_settings().get("logging_enabled") is True)
    wiz_log.close()

    # 启动/退出/未捕获异常都会记一笔
    check("启动时会记一条软件信息",
          "log_startup" in inspect.getsource(m.main)
          and "install_exception_logger" in inspect.getsource(m.main)
          and "log_shutdown" in inspect.getsource(m.main))
    check("安装异常钩子后 excepthook 被换掉了",
          (m.install_exception_logger() or True)
          and sys.excepthook is not sys.__excepthook__)
    sys.excepthook = sys.__excepthook__

    # ---------- 27. 只能开一个：同名进程检测 ----------
    _log("\n27) 启动时检测同名进程：重启软件 / 关闭提示")
    check("能列出系统里的进程", len(m.iter_process_ids()) > 0)
    check("能查到自己的可执行文件路径",
          os.path.normcase(m.process_image_path(os.getpid()))
          == os.path.normcase(sys.executable),
          m.process_image_path(os.getpid()))

    # 27a) 怎么算“本软件的另一个实例”
    check("源码方式：跑这个脚本的 python 算同一个软件",
          m.is_same_app(sys.executable, f'python "{m.__file__}"') is True)
    check("源码方式：跑别的脚本的 python 不算",
          m.is_same_app(sys.executable, 'python "其他脚本.py"') is False)
    check("源码方式：别的程序不算",
          m.is_same_app(r"C:\Windows\notepad.exe", "notepad") is False)
    check("没有路径时不算", m.is_same_app("", "") is False)

    real_frozen = getattr(sys, "frozen", None)
    real_executable = sys.executable
    try:
        sys.frozen = True
        sys.executable = r"D:\软件\桌面课代表.exe"
        check("打包后：同名的 exe 算同一个软件",
              m.is_same_app(r"E:\别的目录\桌面课代表.exe", "") is True)
        check("打包后：别的 exe 不算",
              m.is_same_app(r"D:\软件\别的程序.exe", "") is False)
        check("打包后：python 进程不算",
              m.is_same_app(r"E:\Python\python.exe", "") is False)
    finally:
        sys.executable = real_executable
        if real_frozen is None:
            del sys.frozen
        else:
            sys.frozen = real_frozen

    check("同名进程列表里不会包含自己",
          all(item["pid"] != os.getpid() for item in m.same_app_processes()),
          str(m.same_app_processes()))

    # 27b) 实例记录文件：源码方式拿不到命令行时也能认出在跑的那个
    pid_path = m.instance_pid_path()
    had_pid_file = pid_path.exists()
    try:
        m.write_instance_pid()
        check("启动时会把自己的进程号记下来", m.read_instance_pid() == os.getpid(),
              str(m.read_instance_pid()))
        check("记下来的进程活着、也像本软件",
              m._looks_like_our_process(os.getpid()) is True
              and all(item["pid"] != os.getpid() for item in m.same_app_processes()))
        pid_path.write_text("999999", encoding="utf-8")
        check("记录里是个已经不存在的进程时，不算重复",
              all(item["pid"] != 999999 for item in m.same_app_processes()))
        m.clear_instance_pid()
        check("记录里是别人的进程号时不乱删（怕是系统回收了进程号）",
              pid_path.exists() is True)
        m.write_instance_pid()
        m.clear_instance_pid()
        check("退出后把自己的记录删掉", pid_path.exists() is False)
    finally:
        if had_pid_file:
            m.write_instance_pid()
        elif pid_path.exists():
            pid_path.unlink()

    # 27c) 弹窗：两个平级按钮（重启软件 / 关闭提示）
    real_same = m.same_app_processes
    real_terminate = m.terminate_process
    real_wait = m.wait_processes_gone
    real_run_dialog = m.run_dialog
    real_warning_dup = QMessageBox.warning
    warnings_shown = []
    captured = {}
    try:
        QMessageBox.warning = staticmethod(
            lambda *a, **k: warnings_shown.append(a[1] if len(a) > 1 else ""))
        m.same_app_processes = lambda: []
        check("没有别的实例时直接继续启动", m.handle_duplicate_instance() is True)

        def fake_run_dialog(dialog):
            """不真的弹窗：把内容记下来，然后按 captured['choice'] 返回。"""
            captured["title"] = dialog.windowTitle()
            captured["labels"] = [label.text() for label in dialog.findChildren(QLabel)]
            captured["buttons"] = [b.text() for b in dialog.findChildren(QPushButton)]
            captured["sizes"] = [(b.minimumSize().width(), b.minimumSize().height())
                                 for b in dialog.findChildren(QPushButton)]
            captured["default"] = [b.text() for b in dialog.findChildren(QPushButton)
                                   if b.isDefault()]
            dialog.done(captured.get("choice", m.QDialog.Rejected))
            return dialog.result()

        m.same_app_processes = lambda: [
            {"pid": 4242, "name": "桌面课代表.exe", "path": r"D:\软件\桌面课代表.exe"}]
        m.run_dialog = fake_run_dialog
        killed = []
        m.terminate_process = lambda pid: killed.append(pid) or True
        m.wait_processes_gone = lambda pids, timeout=5.0: []

        captured["choice"] = m.QDialog.Rejected
        result = m.handle_duplicate_instance()
        check("选“关闭提示”时这次就不启动（也不去杀旧的）",
              result is False and killed == [], f"{result} {killed}")
        check("弹窗标题写的是“已经在运行”", "已经在运行" in captured["title"],
              captured["title"])
        check("弹窗只有两个平级按钮：重启软件 / 关闭提示",
              captured["buttons"] == ["重启软件", "关闭提示"], str(captured["buttons"]))
        check("两个按钮一样大（不是一个大选项 + 一个小按钮）",
              len(set(captured["sizes"])) == 1, str(captured["sizes"]))
        check("回车默认落在“关闭提示”上（避免误杀正在运行的实例）",
              captured["default"] == ["关闭提示"], str(captured["default"]))
        text_all = " ".join(captured["labels"])
        check("弹窗文字很短，只说清两件事",
              len(text_all) < 60 and "重新启动" in text_all, text_all)

        captured["choice"] = m.QDialog.Accepted
        killed.clear()
        result = m.handle_duplicate_instance()
        check("选“重启软件”会结束掉旧的那个，然后继续启动",
              result is True and killed == [4242], f"{result} {killed}")

        killed.clear()
        m.wait_processes_gone = lambda pids, timeout=5.0: [4242]
        result = m.handle_duplicate_instance()
        check("旧的没能结束掉时：提示一下并且这次不启动",
              result is False and killed == [4242]
              and any("没能结束" in text for text in warnings_shown),
              f"{result} {killed} {warnings_shown}")
    finally:
        m.same_app_processes = real_same
        m.terminate_process = real_terminate
        m.wait_processes_gone = real_wait
        m.run_dialog = real_run_dialog
        QMessageBox.warning = real_warning_dup

    # 27d) 主流程：先查重复，再写自己的进程号
    main_src = inspect.getsource(m.main)
    check("启动时第一步就查有没有同名进程",
          main_src.index("handle_duplicate_instance()") < main_src.index("welcome_wizard_needed()")
          and main_src.index("handle_duplicate_instance()") < main_src.index("TrayController("),
          "位置不对")
    check("确认没有重复后再记下自己的进程号",
          main_src.index("write_instance_pid()") > main_src.index("handle_duplicate_instance()")
          and "aboutToQuit.connect(clear_instance_pid)" in main_src)
    check("用户选“关闭提示”时这次直接退出",
          "sys.exit(0)" in main_src.split("handle_duplicate_instance()")[1][:200])

    app.quit()
    QMessageBox.information = original_information
    QMessageBox.warning = original_warning
    try:
        shutil.rmtree(tmpdir, ignore_errors=True)
    except Exception:
        pass

    _log("\n" + "=" * 60)
    total = len(CHECKS)
    failed = len(FAILURES)
    _log(f"共 {total} 项检查，通过 {total - failed} 项，失败 {failed} 项")
    for item in FAILURES:
        _log(f"  [FAIL] {item}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    try:
        _code = main()
    except Exception:
        # 出错也写进结果文件，避免只靠 stderr 看不到原因
        _log("脚本异常终止：")
        _log(traceback.format_exc())
        _code = 2
    # offscreen 下 Qt 有时不退出事件循环，直接结束进程，保证测试脚本能正常收尾
    sys.stdout.flush()
    os._exit(_code)
