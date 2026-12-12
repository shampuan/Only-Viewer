import os
import shlex
import subprocess
import sys
from collections import OrderedDict
from pathlib import Path

# Force XCB (XWayland) on Wayland/GNOME for stability and consistent window behavior
if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from PyQt6.QtCore import (
    QAbstractListModel,
    QFile,
    QItemSelectionModel,
    QMimeData,
    QMimeDatabase,
    QModelIndex,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QColor,
    QDrag,
    QIcon,
    QImage,
    QImageReader,
    QKeySequence,
    QMovie,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyle,
    QVBoxLayout,
    QWidget,
)

MODERN_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".apng",
    ".svg",
    ".tif",
    ".tiff",
    ".bmp",
    ".avif",
    ".heic",
    ".heif",
}

ANIMATED_EXTENSIONS = {".gif", ".apng", ".webp"}

RIBBON_WINDOW_SIZE = 50
RIBBON_STEP_SIZE = 25
MAX_THUMB_CACHE = 50
MAX_MAIN_IMAGE_CACHE = 5
THUMB_ITEM_SIZE = QSize(92, 78)
THUMB_ICON_SIZE = QSize(72, 54)

APP_DIR = Path(__file__).resolve().parent
APP_ICON_PATH = APP_DIR / "onlyviewer.png"


def get_theme_icon(
    style: QStyle,
    names: list[str],
    fallback: QStyle.StandardPixmap | None = None,
) -> QIcon:
    for name in names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    if fallback is not None:
        return style.standardIcon(fallback)
    return QIcon()


def make_rotate_icon(clockwise: bool, color: QColor) -> QIcon:
    """Draws a crisp rotation icon if the active icon theme does not provide one."""
    size = 24
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    pen = QPen(color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    rect = QRectF(4.5, 4.5, size - 9.0, size - 9.0)
    if clockwise:
        painter.drawArc(rect, 90 * 16, -260 * 16)
        tip = QPointF(rect.center().x() + 1.5, rect.top())
        arrow = QPolygonF(
            [
                tip,
                QPointF(tip.x() - 4.5, tip.y() - 3.0),
                QPointF(tip.x() - 4.5, tip.y() + 3.2),
            ]
        )
    else:
        painter.drawArc(rect, 90 * 16, 260 * 16)
        tip = QPointF(rect.center().x() - 1.5, rect.top())
        arrow = QPolygonF(
            [
                tip,
                QPointF(tip.x() + 4.5, tip.y() - 3.0),
                QPointF(tip.x() + 4.5, tip.y() + 3.2),
            ]
        )

    painter.setBrush(color)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(arrow)
    painter.end()
    return QIcon(pix)


class SideNavButton(QPushButton):
    """Vertical navigation button overlaid on the left/right edges of the stage."""

    def __init__(self, icon: QIcon, tooltip: str, parent=None):
        super().__init__(parent)
        self.setIcon(icon)
        self.setIconSize(QSize(24, 24))
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)


class AboutDialog(QDialog):
    """About Only Viewer dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About Only Viewer")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        icon_label = QLabel(self)
        if APP_ICON_PATH.is_file():
            pix = QPixmap(str(APP_ICON_PATH)).scaled(
                56,
                56,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_label.setPixmap(pix)
        else:
            info_icon = get_theme_icon(
                self.style(),
                ["help-about", "dialog-information"],
                QStyle.StandardPixmap.SP_MessageBoxInformation,
            )
            icon_label.setPixmap(info_icon.pixmap(48, 48))
        icon_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        title_label = QLabel("<h2>About Only Viewer</h2>", self)
        title_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

        top_row.addWidget(icon_label)
        top_row.addWidget(title_label, stretch=1)
        layout.addLayout(top_row)

        info_label = QLabel(
            "<p>"
            "<b>Version:</b> 0.0.2 (beta)<br>"
            "<b>License:</b> GNU GPLv3<br>"
            "<b>Programming Language:</b> Python 3<br>"
            "<b>GUI-UX:</b> PyQt6<br>"
            "<b>Developer:</b> A. Serhat KILIÇOĞLU (shampuan)<br>"
            '<b>GitHub:</b> <a href="https://github.com/shampuan">www.github.com/shampuan</a>'
            "</p>"
            "<p>Only Viewer is a fast, lightweight image and photo viewer with minimal "
            "dependencies and no bloat.</p>"
            "<p>This program comes with NO WARRANTY.</p>"
            "<p>Copyright (C): 2026 - A. Serhat KILIÇOĞLU</p>",
            self,
        )
        info_label.setWordWrap(True)
        info_label.setTextFormat(Qt.TextFormat.RichText)
        info_label.setOpenExternalLinks(True)
        info_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(info_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok_btn = QPushButton("OK", self)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)


class FastFolderDialog(QDialog):
    """Lightweight os.scandir folder picker that opens and closes instantaneously."""

    def __init__(self, start_dir: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Open Folder")
        self.resize(680, 460)

        self._current_dir = start_dir if start_dir.is_dir() else Path.home()
        self._selected_dir: Path | None = None
        self._dir_icon = get_theme_icon(
            self.style(),
            ["folder", "inode-directory"],
            QStyle.StandardPixmap.SP_DirIcon,
        )

        root_layout = QVBoxLayout(self)
        root_layout.setSpacing(8)

        top_bar = QHBoxLayout()
        self.up_btn = QPushButton(
            get_theme_icon(self.style(), ["go-up"], QStyle.StandardPixmap.SP_FileDialogToParent),
            "Up",
            self,
        )
        self.up_btn.clicked.connect(self._go_up)

        self.path_edit = QLineEdit(str(self._current_dir), self)
        self.path_edit.returnPressed.connect(self._on_path_entered)

        self.hidden_chk = QCheckBox("Hidden", self)
        self.hidden_chk.toggled.connect(lambda: self._load_dir(self._current_dir))

        top_bar.addWidget(self.up_btn)
        top_bar.addWidget(self.path_edit, stretch=1)
        top_bar.addWidget(self.hidden_chk)
        root_layout.addLayout(top_bar)

        mid_layout = QHBoxLayout()

        self.places_list = QListWidget(self)
        self.places_list.setFixedWidth(165)
        self._populate_places()
        self.places_list.itemClicked.connect(self._on_place_clicked)

        self.dir_list = QListWidget(self)
        self.dir_list.itemDoubleClicked.connect(self._on_dir_double_clicked)

        mid_layout.addWidget(self.places_list)
        mid_layout.addWidget(self.dir_list, stretch=1)
        root_layout.addLayout(mid_layout, stretch=1)

        bottom_bar = QHBoxLayout()
        self.status_label = QLabel("", self)
        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.clicked.connect(self.reject)

        self.open_btn = QPushButton("Open", self)
        self.open_btn.setDefault(True)
        self.open_btn.clicked.connect(self._accept_target)

        bottom_bar.addWidget(self.status_label, stretch=1)
        bottom_bar.addWidget(self.cancel_btn)
        bottom_bar.addWidget(self.open_btn)
        root_layout.addLayout(bottom_bar)

        self._load_dir(self._current_dir)

    def _populate_places(self):
        home = Path.home()
        candidates = [
            ("Home", home),
            ("Desktop", home / "Desktop"),
            ("Desktop", home / "Masaüstü"),
            ("Pictures", home / "Pictures"),
            ("Pictures", home / "Resimler"),
            ("Downloads", home / "Downloads"),
            ("Downloads", home / "İndirilenler"),
            ("Documents", home / "Documents"),
            ("Documents", home / "Belgeler"),
            ("Root (/)", Path("/")),
        ]
        seen: set[Path] = set()
        for label, path in candidates:
            if path in seen or not path.is_dir():
                continue
            seen.add(path)
            item = QListWidgetItem(self._dir_icon, label)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.places_list.addItem(item)

    def _load_dir(self, directory: Path):
        try:
            directory = directory.resolve()
        except OSError:
            pass

        if not directory.is_dir():
            self.status_label.setText("Invalid folder.")
            return

        self._current_dir = directory
        self.path_edit.setText(str(directory))
        self.up_btn.setEnabled(directory.parent != directory)

        show_hidden = self.hidden_chk.isChecked()
        subdirs: list[tuple[str, Path]] = []
        try:
            with os.scandir(directory) as it:
                for entry in it:
                    if not show_hidden and entry.name.startswith("."):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=True):
                            subdirs.append((entry.name.lower(), Path(entry.path)))
                    except OSError:
                        continue
        except OSError as exc:
            self.dir_list.clear()
            self.status_label.setText(f"Could not read: {exc.strerror or exc}")
            return

        subdirs.sort(key=lambda x: x[0])

        self.dir_list.setUpdatesEnabled(False)
        self.dir_list.clear()
        for _, path in subdirs:
            item = QListWidgetItem(self._dir_icon, path.name)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.dir_list.addItem(item)
        self.dir_list.setUpdatesEnabled(True)

        self.status_label.setText(f"{len(subdirs)} subfolders")

    def _target_dir(self) -> Path:
        selected = self.dir_list.selectedItems()
        if selected:
            p = selected[0].data(Qt.ItemDataRole.UserRole)
            if isinstance(p, Path):
                return p
        return self._current_dir

    def _go_up(self):
        parent = self._current_dir.parent
        if parent != self._current_dir:
            self._load_dir(parent)

    def _on_path_entered(self):
        raw = self.path_edit.text().strip()
        if not raw:
            return
        candidate = Path(raw).expanduser()
        if candidate.is_dir():
            self._load_dir(candidate)
        else:
            self.status_label.setText("Path not found.")

    def _on_place_clicked(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(path, Path):
            self._load_dir(path)

    def _on_dir_double_clicked(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(path, Path):
            self._load_dir(path)

    def _accept_target(self):
        self._selected_dir = self._target_dir()
        self.accept()

    def selected_directory(self) -> Path | None:
        return self._selected_dir


class OpenWithDialog(QDialog):
    """XDG MIME and .desktop application chooser dialog."""

    def __init__(self, target_path: Path, parent=None):
        super().__init__(parent)
        self._path = target_path
        self.setWindowTitle("Open With")
        self.resize(470, 520)

        mime_db = QMimeDatabase()
        mime_info = mime_db.mimeTypeForFile(str(target_path))
        self._mime_type = mime_info.name()
        self._mime_ancestors = {self._mime_type, *mime_info.parentMimeTypes()}
        if "/" in self._mime_type:
            self._mime_ancestors.add(self._mime_type.split("/", 1)[0] + "/*")

        self._default_desktop_id = self._query_default_app(self._mime_type)
        self._all_apps = self._discover_desktop_apps()

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        header_label = QLabel(
            f"<b>{target_path.name}</b><br>"
            f"<span style='color: gray;'>MIME Type: {self._mime_type}"
            f"{' — ' + mime_info.comment() if mime_info.comment() else ''}</span>",
            self,
        )
        header_label.setWordWrap(True)
        layout.addWidget(header_label)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Search applications...")
        self.search_edit.textChanged.connect(self._refresh_list)
        layout.addWidget(self.search_edit)

        self.app_list = QListWidget(self)
        self.app_list.setIconSize(QSize(28, 28))
        self.app_list.itemDoubleClicked.connect(lambda _item: self._launch_selected())
        self.app_list.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.app_list, stretch=1)

        self.show_all_chk = QCheckBox("Show all applications", self)
        self.show_all_chk.toggled.connect(self._refresh_list)
        layout.addWidget(self.show_all_chk)

        self.set_default_chk = QCheckBox(
            f"Set as default application for '{self._mime_type}' files",
            self,
        )
        layout.addWidget(self.set_default_chk)

        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel("Custom command:", self))
        self.custom_cmd_edit = QLineEdit(self)
        self.custom_cmd_edit.setPlaceholderText("Optional (e.g. gimp)")
        self.custom_cmd_edit.textChanged.connect(self._on_custom_cmd_changed)
        custom_row.addWidget(self.custom_cmd_edit, stretch=1)
        layout.addLayout(custom_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.clicked.connect(self.reject)
        self.open_btn = QPushButton("Open", self)
        self.open_btn.setDefault(True)
        self.open_btn.clicked.connect(self._launch_selected)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.open_btn)
        layout.addLayout(btn_row)

        self._refresh_list()

    @staticmethod
    def _query_default_app(mime_type: str) -> str:
        try:
            res = subprocess.run(
                ["xdg-mime", "query", "default", mime_type],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            if res.returncode == 0:
                return res.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
        return ""

    def _read_mimeapps_associations(self) -> set[str]:
        associated: set[str] = set()
        if self._default_desktop_id:
            associated.add(self._default_desktop_id)
        mimeapps_paths = [
            Path.home() / ".config/mimeapps.list",
            Path.home() / ".local/share/applications/mimeapps.list",
            Path("/etc/xdg/mimeapps.list"),
            Path("/usr/share/applications/mimeinfo.cache"),
        ]
        for mp in mimeapps_paths:
            if not mp.is_file():
                continue
            try:
                for line in mp.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if "=" not in line or line.startswith("#") or line.startswith("["):
                        continue
                    key, val = line.split("=", 1)
                    if key.strip() in self._mime_ancestors:
                        for desktop_id in val.split(";"):
                            did = desktop_id.strip()
                            if did:
                                associated.add(did)
            except OSError:
                continue
        return associated

    def _discover_desktop_apps(self) -> list[dict]:
        associated_ids = self._read_mimeapps_associations()
        app_dirs = [
            Path.home() / ".local/share/applications",
            Path.home() / ".local/share/flatpak/exports/share/applications",
            Path("/usr/local/share/applications"),
            Path("/usr/share/applications"),
            Path("/var/lib/flatpak/exports/share/applications"),
            Path("/var/lib/snapd/desktop/applications"),
        ]

        seen_ids: set[str] = set()
        apps: list[dict] = []

        for d in app_dirs:
            if not d.is_dir():
                continue
            try:
                desktop_files = sorted(d.glob("*.desktop"))
            except OSError:
                continue

            for df in desktop_files:
                desktop_id = df.name
                if desktop_id in seen_ids:
                    continue
                entry = self._parse_desktop_file(df)
                if entry is None:
                    continue
                seen_ids.add(desktop_id)

                mime_match = bool(entry["mimes"] & self._mime_ancestors) or (
                    desktop_id in associated_ids
                )
                entry["id"] = desktop_id
                entry["is_default"] = desktop_id == self._default_desktop_id
                entry["mime_match"] = mime_match
                apps.append(entry)

        apps.sort(
            key=lambda a: (
                not a["is_default"],
                not a["mime_match"],
                a["name"].lower(),
            )
        )
        return apps

    @staticmethod
    def _parse_desktop_file(df: Path) -> dict | None:
        try:
            lines = df.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return None

        in_entry = False
        data: dict[str, str] = {}
        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                in_entry = line == "[Desktop Entry]"
                continue
            if not in_entry or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            if key not in data:
                data[key] = val.strip()

        if data.get("Type", "Application") != "Application":
            return None
        if data.get("NoDisplay", "").lower() == "true":
            return None
        if data.get("Hidden", "").lower() == "true":
            return None

        name = data.get("Name")
        exec_cmd = data.get("Exec")
        if not name or not exec_cmd:
            return None

        comment = data.get("Comment") or ""
        icon_name = data.get("Icon") or ""
        mimes = {m.strip() for m in data.get("MimeType", "").split(";") if m.strip()}
        terminal = data.get("Terminal", "").lower() == "true"

        return {
            "name": name,
            "comment": comment,
            "exec": exec_cmd,
            "icon": icon_name,
            "mimes": mimes,
            "terminal": terminal,
        }

    def _app_icon(self, icon_name: str) -> QIcon:
        if icon_name:
            if "/" in icon_name and Path(icon_name).is_file():
                return QIcon(icon_name)
            icon = QIcon.fromTheme(icon_name)
            if not icon.isNull():
                return icon
        return self.style().standardIcon(QStyle.StandardPixmap.SP_DesktopIcon)

    def _refresh_list(self):
        query = self.search_edit.text().strip().lower()
        show_all = self.show_all_chk.isChecked() or bool(query)

        self.app_list.clear()
        for app in self._all_apps:
            if not show_all and not app["mime_match"]:
                continue
            if query and query not in app["name"].lower() and query not in app["comment"].lower():
                continue

            label = f"{app['name']} (Default)" if app["is_default"] else app["name"]
            item = QListWidgetItem(self._app_icon(app["icon"]), label)
            item.setData(Qt.ItemDataRole.UserRole, app)
            if app["comment"]:
                item.setToolTip(app["comment"])
            self.app_list.addItem(item)

        if self.app_list.count() > 0:
            self.app_list.setCurrentRow(0)
        self._update_open_enabled()

    def _on_selection_changed(self):
        self._update_open_enabled()

    def _on_custom_cmd_changed(self):
        self._update_open_enabled()

    def _update_open_enabled(self):
        has_choice = (self.app_list.currentItem() is not None) or bool(
            self.custom_cmd_edit.text().strip()
        )
        self.open_btn.setEnabled(has_choice)

    def _launch_selected(self):
        custom = self.custom_cmd_edit.text().strip()
        if custom:
            try:
                cmd_parts = shlex.split(custom) + [str(self._path)]
            except ValueError as exc:
                QMessageBox.warning(self, "Error", f"Could not parse command:\n{exc}")
                return
            self._spawn(cmd_parts, terminal=False)
            return

        item = self.app_list.currentItem()
        if item is None:
            return
        app = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(app, dict):
            return

        if self.set_default_chk.isChecked() and app.get("id"):
            try:
                subprocess.run(
                    ["xdg-mime", "default", app["id"], self._mime_type],
                    timeout=2.0,
                )
            except (OSError, subprocess.SubprocessError):
                pass

        cmd_parts = self._build_exec_args(app["exec"], app.get("name", ""))
        self._spawn(cmd_parts, terminal=bool(app.get("terminal")))

    def _build_exec_args(self, raw_exec: str, app_name: str) -> list[str]:
        try:
            tokens = shlex.split(raw_exec)
        except ValueError:
            tokens = raw_exec.split()

        args: list[str] = []
        inserted_target = False
        file_str = str(self._path)
        uri_str = self._path.as_uri()

        for tok in tokens:
            if tok in ("%f", "%F"):
                args.append(file_str)
                inserted_target = True
            elif tok in ("%u", "%U"):
                args.append(uri_str)
                inserted_target = True
            elif tok in ("%i", "%k"):
                continue
            elif tok == "%c":
                args.append(app_name)
            else:
                args.append(tok)

        if not inserted_target:
            args.append(file_str)
        return args

    def _spawn(self, cmd_parts: list[str], terminal: bool):
        if terminal:
            for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"):
                if subprocess.run(["which", term], capture_output=True).returncode == 0:
                    flag = "--" if term == "gnome-terminal" else "-e"
                    cmd_parts = [term, flag] + cmd_parts
                    break
        try:
            subprocess.Popen(cmd_parts, start_new_session=True)
            self.accept()
        except OSError as exc:
            QMessageBox.warning(self, "Error", f"Could not launch application:\n{exc}")


class ImagePropertiesDialog(QDialog):
    """Displays technical properties of the selected image."""

    def __init__(
        self,
        path: Path,
        width: int,
        height: int,
        depth: int,
        fmt: str,
        animated: bool,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Image Properties")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        size_bytes = path.stat().st_size if path.exists() else 0
        size_text = self._format_size(size_bytes)

        form.addRow("File Name:", QLabel(path.name))
        form.addRow("Folder:", QLabel(str(path.parent)))
        form.addRow("Format:", QLabel(f"{fmt.upper()} {'(Animated)' if animated else ''}"))
        form.addRow("Resolution:", QLabel(f"{width} x {height} pixels"))
        form.addRow("Color Depth:", QLabel(f"{depth}-bit"))
        form.addRow("File Size:", QLabel(size_text))

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok_btn = QPushButton("OK", self)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    @staticmethod
    def _format_size(num_bytes: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if num_bytes < 1024.0:
                return f"{num_bytes:.1f} {unit}" if unit != "B" else f"{num_bytes} B"
            num_bytes /= 1024.0
        return f"{num_bytes:.1f} TB"


class ZoomableImageStage(QScrollArea):
    """Cursor-centered zooming, mouse panning, and side navigation buttons."""

    def __init__(self, on_prev, on_next, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.canvas = QLabel(self)
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWidget(self.canvas)

        style = self.style()
        prev_icon = get_theme_icon(style, ["go-previous"], QStyle.StandardPixmap.SP_ArrowBack)
        next_icon = get_theme_icon(style, ["go-next"], QStyle.StandardPixmap.SP_ArrowForward)

        self.prev_button = SideNavButton(prev_icon, "Previous Image (Left Arrow)", self.viewport())
        self.next_button = SideNavButton(next_icon, "Next Image (Right Arrow)", self.viewport())
        self.prev_button.clicked.connect(on_prev)
        self.next_button.clicked.connect(on_next)

        self._zoom: float = 1.0
        self._fit_to_window: bool = True
        self._base_pixmap: QPixmap | None = None
        self._current_raw_pixmap: QPixmap | None = None
        self._current_path: Path | None = None
        self._movie: QMovie | None = None
        self._rotation_angle: int = 0
        self._panning: bool = False
        self._drag_candidate: bool = False
        self._drag_start_pos: QPoint = QPoint()
        self._last_mouse_pos: QPoint = QPoint()

    def _position_side_buttons(self):
        vp = self.viewport()
        w = vp.width()
        h = vp.height()
        strip_w = 44
        strip_h = max(120, int(h * 0.6))
        y_pos = (h - strip_h) // 2
        self.prev_button.setGeometry(0, y_pos, strip_w, strip_h)
        self.next_button.setGeometry(w - strip_w, y_pos, strip_w, strip_h)
        self.prev_button.raise_()
        self.next_button.raise_()

    def clear_stage(self, message: str = ""):
        self._stop_movie()
        self._base_pixmap = None
        self._current_raw_pixmap = None
        self._current_path = None
        self._rotation_angle = 0
        self._panning = False
        self._drag_candidate = False
        self.canvas.clear()
        if message:
            self.canvas.setText(message)
            self.canvas.adjustSize()
        else:
            self.canvas.resize(0, 0)

    def set_static_pixmap(
        self,
        pixmap: QPixmap,
        rotation_angle: int = 0,
        file_path: Path | None = None,
    ):
        self._stop_movie()
        self._current_path = file_path
        self._rotation_angle = rotation_angle % 360
        self._base_pixmap = pixmap
        self._fit_to_window = True
        self._zoom = 1.0
        self._render_static()

    def set_movie(
        self,
        movie: QMovie,
        rotation_angle: int = 0,
        file_path: Path | None = None,
    ):
        self._stop_movie()
        self._current_path = file_path
        self._base_pixmap = None
        self._rotation_angle = rotation_angle % 360
        self._fit_to_window = True
        self._zoom = 1.0
        self._movie = movie
        self._movie.frameChanged.connect(self._on_movie_frame)
        self._movie.start()
        self._render_movie_frame()

    def set_rotation_angle(self, angle: int):
        self._rotation_angle = angle % 360
        if self._movie is not None:
            self._render_movie_frame()
        elif self._base_pixmap is not None:
            self._render_static()

    def get_current_image_metrics(self) -> tuple[int, int, int]:
        if self._current_raw_pixmap and not self._current_raw_pixmap.isNull():
            img = self._current_raw_pixmap.toImage()
            return img.width(), img.height(), img.depth()
        return 0, 0, 0

    def _stop_movie(self):
        if self._movie is not None:
            try:
                self._movie.frameChanged.disconnect(self._on_movie_frame)
            except RuntimeError:
                pass
            self._movie.stop()
            self._movie = None

    def _on_movie_frame(self):
        self._render_movie_frame()

    def _render_movie_frame(self):
        if self._movie is None:
            return
        frame = self._movie.currentPixmap()
        if frame.isNull():
            return
        if self._rotation_angle != 0:
            transform = QTransform().rotate(self._rotation_angle)
            frame = frame.transformed(transform, Qt.TransformationMode.SmoothTransformation)
        self._current_raw_pixmap = frame
        self._update_display()

    def _render_static(self):
        if self._base_pixmap is None or self._base_pixmap.isNull():
            self.canvas.clear()
            self._current_raw_pixmap = None
            return
        pix = self._base_pixmap
        if self._rotation_angle != 0:
            transform = QTransform().rotate(self._rotation_angle)
            pix = pix.transformed(transform, Qt.TransformationMode.SmoothTransformation)
        self._current_raw_pixmap = pix
        self._update_display()

    def _effective_scale(self) -> float:
        raw = self._current_raw_pixmap
        if raw is None or raw.isNull():
            return 1.0
        if self._fit_to_window:
            avail_w = max(1, self.viewport().width() - 20)
            avail_h = max(1, self.viewport().height() - 20)
            ratio_w = avail_w / raw.width()
            ratio_h = avail_h / raw.height()
            return min(ratio_w, ratio_h, 1.0)
        return self._zoom

    def _update_display(self):
        raw = self._current_raw_pixmap
        if raw is None or raw.isNull():
            return
        scale = self._effective_scale()
        dpr = max(1.0, self.devicePixelRatioF())
        target_w = max(1, int(round(raw.width() * scale * dpr)))
        target_h = max(1, int(round(raw.height() * scale * dpr)))
        scaled = raw.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self.canvas.setPixmap(scaled)
        self.canvas.resize(scaled.deviceIndependentSize().toSize())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_side_buttons()
        if self._fit_to_window:
            self._update_display()

    def wheelEvent(self, event: QWheelEvent):
        raw = self._current_raw_pixmap
        if raw is None or raw.isNull():
            return

        delta_y = event.angleDelta().y()
        if delta_y == 0:
            return

        old_scale = self._effective_scale()
        if self._fit_to_window:
            self._fit_to_window = False
            self._zoom = old_scale

        factor = 1.18 ** (delta_y / 120.0)
        new_zoom = max(0.05, min(20.0, self._zoom * factor))
        if abs(new_zoom - self._zoom) < 1e-6:
            return

        cursor_pos = event.position().toPoint()
        h_bar = self.horizontalScrollBar()
        v_bar = self.verticalScrollBar()

        canvas_pos = self.canvas.mapFrom(self.viewport(), cursor_pos)
        rel_x = canvas_pos.x() / max(1, self.canvas.width())
        rel_y = canvas_pos.y() / max(1, self.canvas.height())

        self._zoom = new_zoom
        self._update_display()

        new_w = self.canvas.width()
        new_h = self.canvas.height()
        h_bar.setValue(int(rel_x * new_w - cursor_pos.x()))
        v_bar.setValue(int(rel_y * new_h - cursor_pos.y()))
        event.accept()

    def _can_pan(self) -> bool:
        return (
            self.horizontalScrollBar().maximum() > 0
            or self.verticalScrollBar().maximum() > 0
        )

    def _is_on_image(self, viewport_pos: QPoint) -> bool:
        if self._current_raw_pixmap is None or self._current_raw_pixmap.isNull():
            return False
        canvas_pos = self.canvas.mapFrom(self.viewport(), viewport_pos)
        return self.canvas.rect().contains(canvas_pos)

    def _start_external_drag(self):
        if self._current_path is None or not self._current_path.is_file():
            return

        mime_data = QMimeData()
        mime_data.setUrls([QUrl.fromLocalFile(str(self._current_path))])

        drag = QDrag(self)
        drag.setMimeData(mime_data)

        if self._current_raw_pixmap is not None and not self._current_raw_pixmap.isNull():
            preview = self._current_raw_pixmap.scaled(
                96,
                96,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            drag.setPixmap(preview)
            drag.setHotSpot(QPoint(preview.width() // 2, preview.height() // 2))

        drag.exec(Qt.DropAction.CopyAction)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            ctrl_held = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)

            if (
                self._current_path is not None
                and self._is_on_image(pos)
                and (not self._can_pan() or ctrl_held)
            ):
                self._drag_candidate = True
                self._drag_start_pos = pos
                event.accept()
                return

            if self._can_pan():
                self._panning = True
                self._last_mouse_pos = pos
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_candidate:
            pos = event.position().toPoint()
            if (pos - self._drag_start_pos).manhattanLength() >= QApplication.startDragDistance():
                self._drag_candidate = False
                self._start_external_drag()
            event.accept()
            return

        if self._panning:
            pos = event.position().toPoint()
            delta = pos - self._last_mouse_pos
            self._last_mouse_pos = pos
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x()
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y()
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._drag_candidate:
                self._drag_candidate = False
                event.accept()
                return
            if self._panning:
                self._panning = False
                self.setCursor(Qt.CursorShape.ArrowCursor)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._fit_to_window:
                self.set_actual_size()
            else:
                self.fit_to_window()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def fit_to_window(self):
        if self._current_raw_pixmap is None or self._current_raw_pixmap.isNull():
            return
        self._fit_to_window = True
        self._zoom = 1.0
        self._update_display()

    def set_actual_size(self):
        if self._current_raw_pixmap is None or self._current_raw_pixmap.isNull():
            return
        self._fit_to_window = False
        self._zoom = 1.0
        self._update_display()

    def zoom_by(self, factor: float):
        raw = self._current_raw_pixmap
        if raw is None or raw.isNull():
            return
        if self._fit_to_window:
            self._fit_to_window = False
            self._zoom = self._effective_scale()
        new_zoom = max(0.05, min(20.0, self._zoom * factor))
        if abs(new_zoom - self._zoom) < 1e-6:
            return
        self._zoom = new_zoom
        self._update_display()


class DirectoryScanSignals(QObject):
    finished = pyqtSignal(int, list, object)  # generation, list[Path], focus_file


class DirectoryScanTask(QRunnable):
    """Scans the directory quickly in the background using os.scandir."""

    def __init__(
        self,
        generation: int,
        directory: Path,
        supported_exts: set[str],
        focus_file: Path | None,
        signals: DirectoryScanSignals,
    ):
        super().__init__()
        self.generation = generation
        self.directory = directory
        self.supported_exts = supported_exts
        self.focus_file = focus_file
        self.signals = signals

    def run(self):
        entries: list[tuple[str, str]] = []
        try:
            with os.scandir(self.directory) as it:
                for entry in it:
                    try:
                        if not entry.is_file():
                            continue
                    except OSError:
                        continue
                    ext = os.path.splitext(entry.name)[1].lower()
                    if ext in self.supported_exts:
                        entries.append((entry.name.lower(), entry.path))
        except OSError:
            self.signals.finished.emit(self.generation, [], self.focus_file)
            return

        entries.sort(key=lambda item: item[0])
        files = [Path(path_str) for _, path_str in entries]
        self.signals.finished.emit(self.generation, files, self.focus_file)


class ImageLoadSignals(QObject):
    loaded = pyqtSignal(int, object, QImage)  # generation, Path, QImage


class ImageLoadTask(QRunnable):
    """Decodes main or neighbor images in a background thread."""

    def __init__(self, generation: int, path: Path, signals: ImageLoadSignals):
        super().__init__()
        self.generation = generation
        self.path = path
        self.signals = signals

    def run(self):
        reader = QImageReader(str(self.path))
        reader.setAutoTransform(True)
        image = reader.read()
        self.signals.loaded.emit(self.generation, self.path, image)


class ThumbnailSignals(QObject):
    thumbnail_ready = pyqtSignal(int, int, QImage)  # generation, local_row, image


class ThumbnailTask(QRunnable):
    def __init__(
        self,
        generation: int,
        local_row: int,
        path: Path,
        size: QSize,
        signals: ThumbnailSignals,
    ):
        super().__init__()
        self.generation = generation
        self.local_row = local_row
        self.path = path
        self.size = size
        self.signals = signals

    def run(self):
        reader = QImageReader(str(self.path))
        reader.setAutoTransform(True)
        orig_size = reader.size()
        if orig_size.isValid() and orig_size.width() > 0 and orig_size.height() > 0:
            scaled_size = orig_size.scaled(
                self.size.width(),
                self.size.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            reader.setScaledSize(scaled_size)
        image = reader.read()
        if not image.isNull():
            self.signals.thumbnail_ready.emit(self.generation, self.local_row, image)


class ThumbnailModel(QAbstractListModel):
    """Lightweight model holding at most 50 items and 50 cached thumbnails."""

    def __init__(self, fallback_icon: QIcon, parent=None):
        super().__init__(parent)
        self._paths: list[Path] = []
        self._cache: OrderedDict[str, QIcon] = OrderedDict()
        self._fallback_icon = fallback_icon

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._paths)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        if not (0 <= row < len(self._paths)):
            return None

        path = self._paths[row]
        if role == Qt.ItemDataRole.DisplayRole:
            return path.name
        if role == Qt.ItemDataRole.DecorationRole:
            key = str(path)
            icon = self._cache.get(key)
            if icon is not None:
                self._cache.move_to_end(key)
                return icon
            return self._fallback_icon
        if role == Qt.ItemDataRole.ToolTipRole:
            return str(path)
        if role == Qt.ItemDataRole.SizeHintRole:
            return THUMB_ITEM_SIZE
        return None

    def set_window_files(self, paths: list[Path]):
        self.beginResetModel()
        self._paths = list(paths)
        self.endResetModel()

    def clear_cache(self):
        self._cache.clear()

    def has_cached_thumbnail(self, path: Path) -> bool:
        return str(path) in self._cache

    def set_thumbnail(self, row: int, pixmap: QPixmap):
        if not (0 <= row < len(self._paths)):
            return
        key = str(self._paths[row])
        self._cache[key] = QIcon(pixmap)
        self._cache.move_to_end(key)
        while len(self._cache) > MAX_THUMB_CACHE:
            self._cache.popitem(last=False)

        model_idx = self.index(row, 0)
        self.dataChanged.emit(model_idx, model_idx, [Qt.ItemDataRole.DecorationRole])

    def invalidate(self, path: Path, row: int | None = None):
        self._cache.pop(str(path), None)
        if row is not None and 0 <= row < len(self._paths):
            model_idx = self.index(row, 0)
            self.dataChanged.emit(model_idx, model_idx, [Qt.ItemDataRole.DecorationRole])


class ThumbnailRibbon(QWidget):
    """Bottom ribbon with controls and a 50-item sliding window of folder images."""

    def __init__(
        self,
        on_select_index,
        on_rotate_left,
        on_rotate_right,
        on_fullscreen,
        on_about,
        parent=None,
    ):
        super().__init__(parent)
        self._on_select_index = on_select_index
        self._collapsed = False
        self._generation = 0
        self._updating_selection = False

        self._all_paths: list[Path] = []
        self._window_start: int = 0
        self._window_end: int = 0
        self._active_global_index: int = -1
        self._queued_rows: set[int] = set()
        self._suppress_scroll_shift = False

        self._thumb_pool = QThreadPool(self)
        self._thumb_pool.setMaxThreadCount(2)

        self._signals = ThumbnailSignals()
        self._signals.thumbnail_ready.connect(self._on_thumbnail_ready)

        self._priority_timer = QTimer(self)
        self._priority_timer.setSingleShot(True)
        self._priority_timer.setInterval(30)
        self._priority_timer.timeout.connect(self._schedule_visible_and_nearby)

        self._scroll_shift_timer = QTimer(self)
        self._scroll_shift_timer.setSingleShot(True)
        self._scroll_shift_timer.setInterval(120)
        self._scroll_shift_timer.timeout.connect(self._maybe_shift_window_on_scroll)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 4, 8, 4)
        header_layout.setSpacing(6)

        self.title_label = QLabel("Images in Folder", header)

        style = self.style()
        text_color = self.palette().windowText().color()

        rot_left_icon = get_theme_icon(style, ["object-rotate-left", "edit-undo"])
        if rot_left_icon.isNull():
            rot_left_icon = make_rotate_icon(clockwise=False, color=text_color)

        rot_right_icon = get_theme_icon(style, ["object-rotate-right", "edit-redo"])
        if rot_right_icon.isNull():
            rot_right_icon = make_rotate_icon(clockwise=True, color=text_color)

        fullscreen_icon = get_theme_icon(
            style,
            ["view-fullscreen"],
            QStyle.StandardPixmap.SP_TitleBarMaxButton,
        )

        about_icon = get_theme_icon(
            style,
            ["help-about", "dialog-information"],
            QStyle.StandardPixmap.SP_MessageBoxInformation,
        )

        self.rot_left_btn = QPushButton(rot_left_icon, "Rotate Left", header)
        self.rot_left_btn.setToolTip("Rotate left 90° (Q)")
        self.rot_left_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rot_left_btn.clicked.connect(on_rotate_left)

        self.rot_right_btn = QPushButton(rot_right_icon, "Rotate Right", header)
        self.rot_right_btn.setToolTip("Rotate right 90° (E)")
        self.rot_right_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rot_right_btn.clicked.connect(on_rotate_right)

        self.fullscreen_btn = QPushButton(fullscreen_icon, "Fullscreen", header)
        self.fullscreen_btn.setToolTip("Toggle fullscreen (F11)")
        self.fullscreen_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fullscreen_btn.clicked.connect(on_fullscreen)

        self.about_btn = QPushButton(about_icon, "About", header)
        self.about_btn.setToolTip("About Only Viewer")
        self.about_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.about_btn.clicked.connect(on_about)

        self.toggle_btn = QPushButton(
            style.standardIcon(QStyle.StandardPixmap.SP_ArrowDown),
            "",
            header,
        )
        self.toggle_btn.setToolTip("Hide / show ribbon")
        self.toggle_btn.setFixedSize(28, 24)
        self.toggle_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle_btn.clicked.connect(self.toggle_collapsed)

        header_layout.addWidget(self.title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.rot_left_btn)
        header_layout.addWidget(self.rot_right_btn)
        header_layout.addWidget(self.fullscreen_btn)
        header_layout.addStretch()
        header_layout.addWidget(self.about_btn)
        header_layout.addWidget(self.toggle_btn)

        fallback_icon = style.standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        self._model = ThumbnailModel(fallback_icon, self)

        self.list_view = QListView(self)
        self.list_view.setModel(self._model)
        self.list_view.setViewMode(QListView.ViewMode.IconMode)
        self.list_view.setFlow(QListView.Flow.LeftToRight)
        self.list_view.setWrapping(False)
        self.list_view.setMovement(QListView.Movement.Static)
        self.list_view.setUniformItemSizes(True)
        self.list_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.list_view.setDragEnabled(False)
        self.list_view.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.list_view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_view.setIconSize(THUMB_ICON_SIZE)
        self.list_view.setFixedHeight(96)
        self.list_view.setSpacing(4)

        self.list_view.selectionModel().currentChanged.connect(self._on_current_changed)
        self.list_view.horizontalScrollBar().valueChanged.connect(self._on_scroll_changed)

        layout.addWidget(header)
        layout.addWidget(self.list_view)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_priority_update()

    def toggle_collapsed(self):
        self._collapsed = not self._collapsed
        self.list_view.setVisible(not self._collapsed)
        icon_enum = (
            QStyle.StandardPixmap.SP_ArrowUp
            if self._collapsed
            else QStyle.StandardPixmap.SP_ArrowDown
        )
        self.toggle_btn.setIcon(self.style().standardIcon(icon_enum))
        if not self._collapsed:
            self._schedule_priority_update()

    def _on_current_changed(self, current: QModelIndex, _previous: QModelIndex):
        if self._updating_selection:
            return
        if current.isValid():
            global_idx = self._window_start + current.row()
            QTimer.singleShot(0, lambda idx=global_idx: self._on_select_index(idx, True))

    def _on_scroll_changed(self, _value: int):
        self._schedule_priority_update()
        if not self._suppress_scroll_shift and len(self._all_paths) > RIBBON_WINDOW_SIZE:
            self._scroll_shift_timer.start()

    def _unsuppress_scroll(self):
        self._suppress_scroll_shift = False

    def set_scanning_state(self):
        self._generation += 1
        self._thumb_pool.clear()
        self._queued_rows.clear()
        self._all_paths = []
        self._window_start = 0
        self._window_end = 0
        self._active_global_index = -1
        self._model.clear_cache()
        self._model.set_window_files([])
        self.title_label.setText("Scanning folder...")

    def populate(self, file_paths: list[Path], active_index: int = 0):
        self._all_paths = list(file_paths)
        self._model.clear_cache()
        self._window_start = 0
        self._window_end = 0
        self._active_global_index = active_index if file_paths else -1

        if not self._all_paths:
            self._generation += 1
            self._thumb_pool.clear()
            self._queued_rows.clear()
            self._model.set_window_files([])
            self._update_header()
            return

        start = self._centered_start(active_index)
        self._set_window(start, active_index, force=True)

    def _centered_start(self, global_idx: int) -> int:
        total = len(self._all_paths)
        if total <= RIBBON_WINDOW_SIZE:
            return 0
        half = RIBBON_WINDOW_SIZE // 2
        return max(0, min(global_idx - half, total - RIBBON_WINDOW_SIZE))

    def _set_window(self, start: int, active_global_idx: int, force: bool = False):
        total = len(self._all_paths)
        if total == 0:
            return

        start = max(0, min(start, max(0, total - RIBBON_WINDOW_SIZE)))
        end = min(total, start + RIBBON_WINDOW_SIZE)

        if not force and start == self._window_start and end == self._window_end:
            self._select_local_if_visible(active_global_idx, do_scroll=True)
            return

        self._suppress_scroll_shift = True
        self._generation += 1
        self._thumb_pool.clear()
        self._queued_rows.clear()
        self._window_start = start
        self._window_end = end

        self._updating_selection = True
        try:
            self._model.set_window_files(self._all_paths[start:end])
        finally:
            self._updating_selection = False

        self._select_local_if_visible(active_global_idx, do_scroll=True)
        self._update_header()
        self._schedule_priority_update()
        QTimer.singleShot(80, self._unsuppress_scroll)

    def _select_local_if_visible(self, global_idx: int, do_scroll: bool):
        sel_model = self.list_view.selectionModel()
        self._updating_selection = True
        try:
            if self._window_start <= global_idx < self._window_end:
                local_row = global_idx - self._window_start
                model_idx = self._model.index(local_row, 0)
                sel_model.setCurrentIndex(
                    model_idx,
                    QItemSelectionModel.SelectionFlag.ClearAndSelect,
                )
                if do_scroll:
                    self.list_view.scrollTo(model_idx, QAbstractItemView.ScrollHint.PositionAtCenter)
            else:
                sel_model.clearSelection()
                sel_model.setCurrentIndex(
                    QModelIndex(),
                    QItemSelectionModel.SelectionFlag.NoUpdate,
                )
        finally:
            self._updating_selection = False
        self.list_view.viewport().update()

    def _update_header(self):
        total = len(self._all_paths)
        if total == 0:
            self.title_label.setText("Images in Folder (0)")
        elif total <= RIBBON_WINDOW_SIZE:
            self.title_label.setText(f"Images in Folder ({total})")
        else:
            self.title_label.setText(
                f"Images in Folder ({total})  [{self._window_start + 1}-{self._window_end}]"
            )

    def _maybe_shift_window_on_scroll(self):
        if self._suppress_scroll_shift:
            return
        total = len(self._all_paths)
        if total <= RIBBON_WINDOW_SIZE:
            return

        h_bar = self.list_view.horizontalScrollBar()
        max_val = h_bar.maximum()
        if max_val <= 0:
            return

        val = h_bar.value()
        if val >= max_val - 4 and self._window_end < total:
            new_start = min(total - RIBBON_WINDOW_SIZE, self._window_start + RIBBON_STEP_SIZE)
            self._set_window(new_start, self._active_global_index)
            self._suppress_scroll_shift = True
            QTimer.singleShot(0, lambda: h_bar.setValue(max(0, h_bar.maximum() // 2)))
            QTimer.singleShot(100, self._unsuppress_scroll)
        elif val <= 4 and self._window_start > 0:
            new_start = max(0, self._window_start - RIBBON_STEP_SIZE)
            self._set_window(new_start, self._active_global_index)
            self._suppress_scroll_shift = True
            QTimer.singleShot(0, lambda: h_bar.setValue(max(0, h_bar.maximum() // 2)))
            QTimer.singleShot(100, self._unsuppress_scroll)

    def set_active_index(self, global_idx: int, auto_scroll: bool = True):
        total = len(self._all_paths)
        if not (0 <= global_idx < total):
            return

        self._active_global_index = global_idx

        if not auto_scroll:
            self._select_local_if_visible(global_idx, do_scroll=False)
            self._schedule_priority_update()
            return

        near_left_edge = global_idx < self._window_start + 3 and self._window_start > 0
        near_right_edge = global_idx >= self._window_end - 3 and self._window_end < total
        outside = not (self._window_start <= global_idx < self._window_end)

        if outside or near_left_edge or near_right_edge:
            self._set_window(self._centered_start(global_idx), global_idx)
        else:
            self._suppress_scroll_shift = True
            self._select_local_if_visible(global_idx, do_scroll=True)
            self._schedule_priority_update()
            QTimer.singleShot(80, self._unsuppress_scroll)

    def invalidate_and_refresh(self, path: Path, global_idx: int):
        local_row = (
            global_idx - self._window_start
            if self._window_start <= global_idx < self._window_end
            else None
        )
        self._model.invalidate(path, row=local_row)
        if local_row is not None:
            self._queued_rows.discard(local_row)
            self._schedule_priority_update()

    def _schedule_priority_update(self, *_args):
        self._priority_timer.start()

    def _schedule_visible_and_nearby(self):
        window_count = self._model.rowCount()
        if window_count == 0 or self._collapsed or not self.list_view.isVisible():
            return

        vp = self.list_view.viewport()
        mid_y = max(1, vp.height() // 2)
        first_row = self.list_view.indexAt(QPoint(5, mid_y)).row()
        last_row = self.list_view.indexAt(QPoint(max(5, vp.width() - 5), mid_y)).row()

        if first_row < 0:
            center = max(0, self.list_view.currentIndex().row())
            visible_span = max(1, vp.width() // (THUMB_ITEM_SIZE.width() + 4))
            first_row = max(0, center - visible_span // 2)
            last_row = min(window_count - 1, first_row + visible_span)
        elif last_row < 0:
            last_row = window_count - 1

        start_row = max(0, first_row - 3)
        end_row = min(window_count - 1, last_row + 3)

        for local_row in range(start_row, end_row + 1):
            if local_row in self._queued_rows:
                continue
            global_idx = self._window_start + local_row
            if not (0 <= global_idx < len(self._all_paths)):
                continue
            path = self._all_paths[global_idx]
            if self._model.has_cached_thumbnail(path):
                continue
            self._queued_rows.add(local_row)
            task = ThumbnailTask(
                self._generation,
                local_row,
                path,
                THUMB_ICON_SIZE,
                self._signals,
            )
            self._thumb_pool.start(task)

    def _on_thumbnail_ready(self, generation: int, local_row: int, image: QImage):
        if generation != self._generation:
            return
        if not (0 <= local_row < self._model.rowCount()):
            return
        pixmap = QPixmap.fromImage(image)
        if not pixmap.isNull():
            self._model.set_thumbnail(local_row, pixmap)


class ImageViewerWindow(QMainWindow):
    def __init__(self, initial_path: str | None = None):
        super().__init__()
        self.setWindowTitle("OnlyViewer")
        self.resize(1100, 740)
        self.setAcceptDrops(True)

        self._files: list[Path] = []
        self._current_index: int = -1
        self._current_path: Path | None = None
        self._rotation_angle: int = 0
        self._has_unsaved_rotation: bool = False
        self._is_animated: bool = False

        self._scan_generation: int = 0
        self._scan_pool = QThreadPool(self)
        self._scan_pool.setMaxThreadCount(1)
        self._scan_signals = DirectoryScanSignals()
        self._scan_signals.finished.connect(self._on_directory_scanned)

        self._image_load_gen: int = 0
        self._image_pool = QThreadPool(self)
        self._image_pool.setMaxThreadCount(1)
        self._image_signals = ImageLoadSignals()
        self._image_signals.loaded.connect(self._on_image_loaded)

        self._prefetch_pool = QThreadPool(self)
        self._prefetch_pool.setMaxThreadCount(1)
        self._prefetch_signals = ImageLoadSignals()
        self._prefetch_signals.loaded.connect(self._on_prefetched)
        self._pixmap_cache: OrderedDict[Path, QPixmap] = OrderedDict()

        self._supported_formats = self._build_supported_formats()

        self._build_ui()
        self._build_shortcuts()

        if initial_path:
            p = Path(initial_path).expanduser().resolve()
            if p.is_dir():
                self.load_directory(p)
            elif p.is_file():
                self.load_directory(p.parent, focus_file=p)

    def _build_supported_formats(self) -> set[str]:
        qt_exts = {
            "." + fmt.data().decode("ascii", errors="ignore").lower()
            for fmt in QImageReader.supportedImageFormats()
            if fmt.data()
        }
        return MODERN_EXTENSIONS | qt_exts

    def _build_ui(self):
        central = QWidget(self)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.stage = ZoomableImageStage(self.prev_image, self.next_image, self)
        self.stage.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.stage.customContextMenuRequested.connect(self._show_context_menu)
        self.stage.clear_stage("Right-click and choose 'Open Folder', or drag and drop an image/folder.")

        self.ribbon = ThumbnailRibbon(
            on_select_index=self._go_to_index,
            on_rotate_left=lambda: self.rotate_by(-90),
            on_rotate_right=lambda: self.rotate_by(90),
            on_fullscreen=self.toggle_fullscreen,
            on_about=self.show_about_dialog,
            parent=self,
        )

        main_layout.addWidget(self.stage, stretch=1)
        main_layout.addWidget(self.ribbon, stretch=0)

        self.setCentralWidget(central)

    def _build_shortcuts(self):
        shortcuts = [
            (QKeySequence.StandardKey.Open, self.open_folder_dialog),
            (QKeySequence.StandardKey.Copy, self.copy_current_image),
            (Qt.Key.Key_Delete, self.trash_current_image),
            (Qt.Key.Key_Left, self.prev_image),
            (Qt.Key.Key_Right, self.next_image),
            (Qt.Key.Key_Q, lambda: self.rotate_by(-90)),
            (Qt.Key.Key_E, lambda: self.rotate_by(90)),
            (Qt.Key.Key_0, self.stage.fit_to_window),
            (Qt.Key.Key_F, self.stage.fit_to_window),
            (Qt.Key.Key_1, self.stage.set_actual_size),
            (Qt.Key.Key_Plus, lambda: self.stage.zoom_by(1.18)),
            (Qt.Key.Key_Equal, lambda: self.stage.zoom_by(1.18)),
            (Qt.Key.Key_Minus, lambda: self.stage.zoom_by(1 / 1.18)),
            (Qt.Key.Key_F11, self.toggle_fullscreen),
            (Qt.Key.Key_Escape, self._exit_fullscreen_if_active),
        ]
        for key, handler in shortcuts:
            act = QAction(self)
            act.setShortcut(key)
            act.triggered.connect(handler)
            self.addAction(act)

    def dragEnterEvent(self, event):
        if event.source() in (self, self.stage, self.stage.viewport(), self.stage.canvas):
            return
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.source() in (self, self.stage, self.stage.viewport(), self.stage.canvas):
            return
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            p = Path(url.toLocalFile()).resolve()
            if p.is_dir():
                if self._confirm_save_if_needed():
                    self.load_directory(p)
                event.acceptProposedAction()
                return
            if p.is_file():
                if self._confirm_save_if_needed():
                    self.load_directory(p.parent, focus_file=p)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _show_context_menu(self, pos: QPoint):
        menu = QMenu(self)
        style = self.style()
        has_image = 0 <= self._current_index < len(self._files)

        open_folder_act = menu.addAction(
            get_theme_icon(style, ["folder-open"], QStyle.StandardPixmap.SP_DirOpenIcon),
            "Open Folder",
        )
        save_as_act = menu.addAction(
            get_theme_icon(style, ["document-save-as"], QStyle.StandardPixmap.SP_DialogSaveButton),
            "Save As",
        )
        open_with_act = menu.addAction(
            get_theme_icon(style, ["system-run", "document-open"], QStyle.StandardPixmap.SP_FileDialogContentsView),
            "Open With",
        )
        copy_act = menu.addAction(
            get_theme_icon(style, ["edit-copy"], QStyle.StandardPixmap.SP_DialogSaveButton),
            "Copy to Clipboard",
        )
        trash_act = menu.addAction(
            get_theme_icon(style, ["user-trash", "edit-delete"], QStyle.StandardPixmap.SP_TrashIcon),
            "Move to Trash",
        )
        menu.addSeparator()
        props_act = menu.addAction(
            get_theme_icon(style, ["document-properties", "dialog-information"], QStyle.StandardPixmap.SP_FileDialogInfoView),
            "Image Properties",
        )
        menu.addSeparator()
        close_act = menu.addAction(
            get_theme_icon(style, ["application-exit", "window-close"], QStyle.StandardPixmap.SP_TitleBarCloseButton),
            "Close",
        )

        save_as_act.setEnabled(has_image)
        open_with_act.setEnabled(has_image)
        copy_act.setEnabled(has_image)
        trash_act.setEnabled(has_image)
        props_act.setEnabled(has_image)

        chosen = menu.exec(self.stage.mapToGlobal(pos))
        if chosen == open_folder_act:
            QTimer.singleShot(0, self.open_folder_dialog)
        elif chosen == save_as_act:
            QTimer.singleShot(0, self.save_as_dialog)
        elif chosen == open_with_act:
            QTimer.singleShot(0, self.open_with_dialog)
        elif chosen == copy_act:
            QTimer.singleShot(0, self.copy_current_image)
        elif chosen == trash_act:
            QTimer.singleShot(0, self.trash_current_image)
        elif chosen == props_act:
            QTimer.singleShot(0, self.show_image_properties)
        elif chosen == close_act:
            self.close()

    def show_about_dialog(self):
        dlg = AboutDialog(self)
        dlg.exec()

    def open_folder_dialog(self):
        if not self._confirm_save_if_needed():
            return
        start_dir = (
            self._files[self._current_index].parent
            if 0 <= self._current_index < len(self._files)
            else Path.home()
        )
        dlg = FastFolderDialog(start_dir, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            chosen = dlg.selected_directory()
            if chosen is not None:
                self.load_directory(chosen)

    def save_as_dialog(self):
        if not (0 <= self._current_index < len(self._files)):
            return
        current_path = self._files[self._current_index]
        target_str, _ = QFileDialog.getSaveFileName(
            self,
            "Save As",
            str(current_path),
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;BMP (*.bmp);;TIFF (*.tif *.tiff);;All Files (*)",
        )
        if not target_str:
            return

        if self.stage._movie is not None:
            frame = self.stage._movie.currentPixmap().toImage()
        else:
            reader = QImageReader(str(current_path))
            reader.setAutoTransform(True)
            frame = reader.read()

        if frame.isNull():
            QMessageBox.warning(self, "Error", "Could not read image data.")
            return

        if self._rotation_angle != 0:
            frame = frame.transformed(
                QTransform().rotate(self._rotation_angle),
                Qt.TransformationMode.SmoothTransformation,
            )

        if frame.save(target_str):
            target_path = Path(target_str).resolve()
            self._pixmap_cache.pop(target_path, None)
            if target_path.parent == current_path.parent:
                self.load_directory(current_path.parent, focus_file=target_path)
        else:
            QMessageBox.warning(self, "Error", "Could not save file.")

    def open_with_dialog(self):
        if not (0 <= self._current_index < len(self._files)):
            return
        path = self._files[self._current_index]
        dlg = OpenWithDialog(path, self)
        dlg.exec()

    def show_image_properties(self):
        if not (0 <= self._current_index < len(self._files)):
            return
        path = self._files[self._current_index]
        width, height, depth = self.stage.get_current_image_metrics()
        fmt = path.suffix.lstrip(".") or "Unknown"
        dlg = ImagePropertiesDialog(
            path=path,
            width=width,
            height=height,
            depth=depth,
            fmt=fmt,
            animated=self._is_animated,
            parent=self,
        )
        dlg.exec()

    def load_directory(self, directory: Path, focus_file: Path | None = None):
        directory = directory.resolve()
        if not directory.is_dir():
            return
        if focus_file is not None:
            focus_file = focus_file.resolve()

        self._scan_generation += 1
        self._scan_pool.clear()
        self._prefetch_pool.clear()
        self._pixmap_cache.clear()
        self.ribbon.set_scanning_state()

        if focus_file is not None and focus_file.is_file():
            self._files = [focus_file]
            self._current_index = 0
            self._display_path(focus_file, reset_rotation=True)
            self.setWindowTitle(f"{focus_file.name} (Scanning...) - OnlyViewer")
        else:
            self._files = []
            self._current_index = -1
            self._current_path = None
            self.stage.clear_stage("Scanning folder...")
            self.setWindowTitle("Scanning folder... - OnlyViewer")

        task = DirectoryScanTask(
            self._scan_generation,
            directory,
            self._supported_formats,
            focus_file,
            self._scan_signals,
        )
        self._scan_pool.start(task)

    def _on_directory_scanned(
        self,
        generation: int,
        files: list[Path],
        focus_file: Path | None,
    ):
        if generation != self._scan_generation:
            return

        self._files = files

        if not self._files:
            self.ribbon.populate([])
            self._current_index = -1
            self._current_path = None
            self.stage.clear_stage("No supported images found in this folder.")
            self.setWindowTitle("OnlyViewer")
            return

        target_idx = 0
        if focus_file is not None:
            try:
                target_idx = self._files.index(focus_file)
            except ValueError:
                target_idx = 0

        self.ribbon.populate(self._files, active_index=target_idx)

        target_path = self._files[target_idx]
        if self._current_path == target_path:
            self._current_index = target_idx
            self.ribbon.set_active_index(target_idx, auto_scroll=True)
            self._update_title(target_path)
            self._schedule_prefetch()
        else:
            self._show_index(target_idx, skip_save_check=True, auto_scroll=True)

    def _go_to_index(self, index: int, from_ribbon: bool = False):
        if index == self._current_index:
            return
        if not self._confirm_save_if_needed():
            self.ribbon.set_active_index(self._current_index, auto_scroll=False)
            return
        self._show_index(index, skip_save_check=True, auto_scroll=not from_ribbon)

    def prev_image(self):
        if not self._files:
            return
        if not self._confirm_save_if_needed():
            return
        new_idx = (self._current_index - 1) % len(self._files)
        self._show_index(new_idx, skip_save_check=True, auto_scroll=True)

    def next_image(self):
        if not self._files:
            return
        if not self._confirm_save_if_needed():
            return
        new_idx = (self._current_index + 1) % len(self._files)
        self._show_index(new_idx, skip_save_check=True, auto_scroll=True)

    def _show_index(self, index: int, skip_save_check: bool = False, auto_scroll: bool = True):
        if not skip_save_check and not self._confirm_save_if_needed():
            return
        if not (0 <= index < len(self._files)):
            return

        self._current_index = index
        path = self._files[index]
        self.ribbon.set_active_index(index, auto_scroll=auto_scroll)
        self._display_path(path, reset_rotation=True)
        self._update_title(path)

    def _display_path(self, path: Path, reset_rotation: bool = True):
        self._current_path = path
        if reset_rotation:
            self._rotation_angle = 0
            self._has_unsaved_rotation = False

        self._image_load_gen += 1
        self._image_pool.clear()

        if path.suffix.lower() in ANIMATED_EXTENSIONS:
            reader = QImageReader(str(path))
            if reader.supportsAnimation() and reader.imageCount() != 1:
                movie = QMovie(str(path), parent=self)
                if movie.isValid():
                    self._is_animated = True
                    self.stage.set_movie(
                        movie,
                        rotation_angle=self._rotation_angle,
                        file_path=path,
                    )
                    self._schedule_prefetch()
                    return

        self._is_animated = False
        cached_pix = self._pixmap_cache.get(path)
        if cached_pix is not None and not cached_pix.isNull():
            self._pixmap_cache.move_to_end(path)
            self.stage.set_static_pixmap(
                cached_pix,
                rotation_angle=self._rotation_angle,
                file_path=path,
            )
            self._schedule_prefetch()
            return

        task = ImageLoadTask(self._image_load_gen, path, self._image_signals)
        self._image_pool.start(task)

    def _on_image_loaded(self, generation: int, path: Path, image: QImage):
        if image.isNull():
            if generation == self._image_load_gen and path == self._current_path:
                self.stage.clear_stage(f"Failed to load image:\n{path.name}")
            return
        pixmap = QPixmap.fromImage(image)
        self._store_main_cache(path, pixmap)

        if generation != self._image_load_gen or path != self._current_path:
            return
        self.stage.set_static_pixmap(
            pixmap,
            rotation_angle=self._rotation_angle,
            file_path=path,
        )
        self._schedule_prefetch()

    def copy_current_image(self):
        pix = self.stage._current_raw_pixmap
        if pix is not None and not pix.isNull():
            QApplication.clipboard().setPixmap(pix)

    def trash_current_image(self):
        if not (0 <= self._current_index < len(self._files)):
            return
        path = self._files[self._current_index]
        reply = QMessageBox.question(
            self,
            "Move to Trash",
            f'Move "{path.name}" to Trash?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if not QFile.moveToTrash(str(path)):
            QMessageBox.warning(self, "Error", "Could not move file to Trash.")
            return

        self._pixmap_cache.pop(path, None)
        idx = self._current_index
        del self._files[idx]
        self._rotation_angle = 0
        self._has_unsaved_rotation = False

        if not self._files:
            self.ribbon.populate([])
            self._current_index = -1
            self._current_path = None
            self.stage.clear_stage("No supported images found in this folder.")
            self.setWindowTitle("OnlyViewer")
            return

        next_idx = min(idx, len(self._files) - 1)
        self.ribbon.populate(self._files, active_index=next_idx)
        self._show_index(next_idx, skip_save_check=True, auto_scroll=True)

    def _store_main_cache(self, path: Path, pixmap: QPixmap):
        self._pixmap_cache[path] = pixmap
        self._pixmap_cache.move_to_end(path)
        while len(self._pixmap_cache) > MAX_MAIN_IMAGE_CACHE:
            self._pixmap_cache.popitem(last=False)

    def _schedule_prefetch(self):
        total = len(self._files)
        if total <= 1 or not (0 <= self._current_index < total):
            return
        self._prefetch_pool.clear()
        for offset in (1, -1):
            neighbor = self._files[(self._current_index + offset) % total]
            if neighbor in self._pixmap_cache:
                continue
            if neighbor.suffix.lower() in ANIMATED_EXTENSIONS:
                continue
            task = ImageLoadTask(self._scan_generation, neighbor, self._prefetch_signals)
            self._prefetch_pool.start(task)

    def _on_prefetched(self, generation: int, path: Path, image: QImage):
        if generation != self._scan_generation or image.isNull():
            return
        self._store_main_cache(path, QPixmap.fromImage(image))

    def rotate_by(self, delta_deg: int):
        if self._current_index < 0:
            return
        self._rotation_angle = (self._rotation_angle + delta_deg) % 360
        self._has_unsaved_rotation = self._rotation_angle != 0
        self.stage.set_rotation_angle(self._rotation_angle)
        self._update_title(self._files[self._current_index])

    def _confirm_save_if_needed(self) -> bool:
        if not self._has_unsaved_rotation or not (0 <= self._current_index < len(self._files)):
            return True

        path = self._files[self._current_index]
        reply = QMessageBox.question(
            self,
            "Save Changes?",
            f'"{path.name}" has been rotated. Do you want to save the changes?',
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )

        if reply == QMessageBox.StandardButton.Cancel:
            return False
        if reply == QMessageBox.StandardButton.Yes:
            self._save_current_rotation(path)
        return True

    def _save_current_rotation(self, path: Path):
        if self._rotation_angle == 0:
            self._has_unsaved_rotation = False
            return

        if self.stage._movie is not None:
            frame = self.stage._movie.currentPixmap().toImage()
        else:
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            frame = reader.read()

        if not frame.isNull():
            rotated = frame.transformed(
                QTransform().rotate(self._rotation_angle),
                Qt.TransformationMode.SmoothTransformation,
            )
            rotated.save(str(path))
            self._pixmap_cache.pop(path, None)
            self.ribbon.invalidate_and_refresh(path, self._current_index)

        self._rotation_angle = 0
        self._has_unsaved_rotation = False

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _exit_fullscreen_if_active(self):
        if self.isFullScreen():
            self.showNormal()

    def _update_title(self, path: Path):
        dirty_mark = " *" if self._has_unsaved_rotation else ""
        self.setWindowTitle(
            f"{path.name}{dirty_mark} ({self._current_index + 1}/{len(self._files)}) - OnlyViewer"
        )

    def closeEvent(self, event):
        if not self._confirm_save_if_needed():
            event.ignore()
            return
        self._scan_pool.clear()
        self._image_pool.clear()
        self._prefetch_pool.clear()
        self.ribbon._thumb_pool.clear()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("OnlyViewer")
    app.setDesktopFileName("onlyviewer")

    if APP_ICON_PATH.is_file():
        app.setWindowIcon(QIcon(str(APP_ICON_PATH)))

    QImageReader.setAllocationLimit(512)
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    win = ImageViewerWindow(initial_path=initial)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()