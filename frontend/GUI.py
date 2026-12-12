import os
import sys
import queue
from dotenv import dotenv_values, load_dotenv
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QTextEdit, QStackedWidget, QWidget,
    QVBoxLayout, QHBoxLayout, QPushButton, QFrame, QLabel, QSizePolicy,
    QLineEdit
)
from PyQt5.QtGui import (
    QIcon, QPainter, QMovie, QColor, QTextCharFormat, QFont,
    QPixmap, QTextBlockFormat
)
from PyQt5.QtCore import Qt, QSize, QTimer

load_dotenv()
env_vars = dotenv_values(".env")
Assistantname = env_vars.get("AssistantName") or env_vars.get("Assistantname") or env_vars.get("ASSISTANT_NAME") or "JARVIS"

current_dir = os.getcwd()
TempDirPath = os.path.join(current_dir, "Frontend", "Files")
GraphicsDirPath = os.path.join(current_dir, "Frontend", "Graphics")

os.makedirs(TempDirPath, exist_ok=True)
os.makedirs(GraphicsDirPath, exist_ok=True)

old_chat_message = ""
_user_input_queue = queue.Queue()

def GraphicsDirectoryPath(filename: str) -> str:
    # Direct match
    direct = os.path.join(GraphicsDirPath, filename)
    if os.path.exists(direct):
        return direct
    
    # Case-insensitive or variant match
    lower_target = filename.lower().replace(" ", "").replace("_", "")
    for existing in os.listdir(GraphicsDirPath):
        normalized = existing.lower().replace(" ", "").replace("_", "")
        if normalized == lower_target:
            return os.path.join(GraphicsDirPath, existing)
            
    return direct

def TempDirectoryPath(filename: str) -> str:
    return os.path.join(TempDirPath, filename)

def AnswerModifier(answer: str) -> str:
    lines = [line.strip() for line in str(answer).split("\n") if line.strip()]
    return "\n".join(lines)

def QueryModifier(query: str) -> str:
    new_query = str(query).lower().strip()
    if not new_query:
        return ""
    query_words = new_query.split()
    question_words = ["what", "who", "where", "when", "why", "which", "whose", "whom", "can you", "what's", "where's", "how's"]

    if any(word + " " in new_query for word in question_words):
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "?"
        else:
            new_query += "?"
    else:
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "."
        else:
            new_query += "."

    return new_query.capitalize()

def SetMicrophoneStatus(status: str):
    with open(TempDirectoryPath('Mic.data'), "w", encoding='utf-8') as file:
        file.write(str(status))

def GetMicrophoneStatus() -> str:
    path = TempDirectoryPath('Mic.data')
    if os.path.exists(path):
        with open(path, "r", encoding='utf-8') as file:
            return file.read().strip()
    return "False"

def SetAssistantStatus(status: str):
    with open(TempDirectoryPath('Status.data'), "w", encoding='utf-8') as file:
        file.write(str(status))

def GetAssistantStatus() -> str:
    path = TempDirectoryPath('Status.data')
    if os.path.exists(path):
        with open(path, "r", encoding='utf-8') as file:
            return file.read().strip()
    return "Available"

def ShowTextToScreen(text: str):
    with open(TempDirectoryPath('Responses.data'), "w", encoding='utf-8') as file:
        file.write(str(text))

def SendUserInput(text: str):
    """Save user text input to in-memory queue and file for backend processing"""
    clean_text = str(text).strip()
    if clean_text:
        _user_input_queue.put(clean_text)
        try:
            with open(TempDirectoryPath('UserInput.data'), "w", encoding='utf-8') as f:
                f.write(clean_text)
        except Exception:
            pass

def GetPendingUserInput() -> str:
    """Retrieve and clear pending user text input"""
    # 1. Try memory queue first
    try:
        if not _user_input_queue.empty():
            msg = _user_input_queue.get_nowait()
            try:
                with open(TempDirectoryPath('UserInput.data'), "w", encoding='utf-8') as f:
                    f.write("")
            except Exception:
                pass
            return msg
    except Exception:
        pass

    # 2. Try file storage
    path = TempDirectoryPath('UserInput.data')
    if os.path.exists(path):
        try:
            with open(path, "r", encoding='utf-8') as f:
                content = f.read().strip()
            if content:
                with open(path, "w", encoding='utf-8') as f:
                    f.write("")
                return content
        except Exception:
            pass
    return ""

def HasPendingUserInput() -> bool:
    """Check if any typed text input is waiting to be processed"""
    if not _user_input_queue.empty():
        return True
    path = TempDirectoryPath('UserInput.data')
    if os.path.exists(path):
        try:
            with open(path, "r", encoding='utf-8') as f:
                return bool(f.read().strip())
        except Exception:
            pass
    return False

class ChatSection(QWidget):
    def __init__(self, parent=None):
        super(ChatSection, self).__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        self.chat_text_edit = QTextEdit()
        self.chat_text_edit.setReadOnly(True)
        self.chat_text_edit.setTextInteractionFlags(Qt.NoTextInteraction)
        self.chat_text_edit.setFrameStyle(QFrame.NoFrame)
        self.chat_text_edit.setStyleSheet(
            "background-color: #0b0f19; border: 1px solid #1e293b; border-radius: 12px; padding: 15px;"
        )
        layout.addWidget(self.chat_text_edit)

        font = QFont("Nirmala UI", 12)
        self.chat_text_edit.setFont(font)

        # Text input bar in Chat Section
        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 4, 0, 4)
        input_row.setSpacing(10)

        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type a message or command (e.g. 'open notepad', 'who is Iron Man?')...")
        self.input_field.setStyleSheet(
            "QLineEdit {"
            "    background-color: #0b0f19;"
            "    color: #f8fafc;"
            "    border: 1px solid #1e293b;"
            "    border-radius: 10px;"
            "    padding: 10px 16px;"
            "    font-size: 14px;"
            "    selection-background-color: #0284c7;"
            "}"
            "QLineEdit:focus {"
            "    border: 1px solid #38bdf8;"
            "    background-color: #0f172a;"
            "}"
        )
        self.input_field.returnPressed.connect(self.send_chat_message)
        input_row.addWidget(self.input_field, 1)

        self.send_button = QPushButton(" Send")
        self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.setStyleSheet(
            "QPushButton {"
            "    background-color: #0284c7;"
            "    color: #ffffff;"
            "    font-weight: bold;"
            "    font-size: 14px;"
            "    border-radius: 10px;"
            "    padding: 10px 22px;"
            "    border: none;"
            "}"
            "QPushButton:hover { background-color: #0ea5e9; }"
            "QPushButton:pressed { background-color: #0369a1; }"
        )
        self.send_button.clicked.connect(self.send_chat_message)
        input_row.addWidget(self.send_button, 0)

        layout.addLayout(input_row)

        # Status and mini Jarvis animation container
        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)

        self.label = QLabel("Status: Available")
        self.label.setStyleSheet("color: #38bdf8; font-size: 15px; font-weight: bold; border: none;")
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        bottom_row.addWidget(self.label, 1)

        self.gif_label = QLabel()
        self.gif_label.setStyleSheet("border: none; background: transparent;")
        jarvis_gif = GraphicsDirectoryPath('Jarvis.gif')
        if os.path.exists(jarvis_gif):
            self.movie = QMovie(jarvis_gif)
            self.movie.setScaledSize(QSize(220, 130))
            self.gif_label.setAlignment(Qt.AlignRight | Qt.AlignBottom)
            self.gif_label.setMovie(self.movie)
            self.movie.start()
        bottom_row.addWidget(self.gif_label, 0)

        layout.addLayout(bottom_row)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.loadMessages)
        self.timer.timeout.connect(self.SpeechRecogText)
        self.timer.start(50)

    def send_chat_message(self):
        text = self.input_field.text().strip()
        if text:
            self.input_field.clear()
            SendUserInput(text)

    def loadMessages(self):
        global old_chat_message
        resp_file = TempDirectoryPath('Responses.data')
        if os.path.exists(resp_file):
            try:
                with open(resp_file, "r", encoding='utf-8') as file:
                    messages = file.read()
                if messages and messages != old_chat_message:
                    self.addMessage(message=messages, color='#38bdf8' if messages.startswith(Assistantname) else '#ffffff')
                    old_chat_message = messages
            except Exception:
                pass

    def SpeechRecogText(self):
        status_file = TempDirectoryPath('Status.data')
        if os.path.exists(status_file):
            try:
                with open(status_file, "r", encoding='utf-8') as file:
                    status = file.read().strip()
                if status:
                    self.label.setText(f"Status: {status}")
            except Exception:
                pass

    def addMessage(self, message: str, color: str):
        cursor = self.chat_text_edit.textCursor()
        cursor.movePosition(cursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.setCharFormat(fmt)
        cursor.insertText(message + "\n\n")
        self.chat_text_edit.setTextCursor(cursor)
        self.chat_text_edit.ensureCursorVisible()

class InitialScreen(QWidget):
    def __init__(self, parent=None, stacked_widget=None):
        super().__init__(parent)
        self.stacked_widget = stacked_widget
        content_layout = QVBoxLayout(self)
        content_layout.setContentsMargins(40, 25, 40, 25)
        content_layout.setSpacing(15)

        # Main animated Jarvis GIF in center
        self.gif_label = QLabel()
        jarvis_gif = GraphicsDirectoryPath('Jarvis.gif')
        if os.path.exists(jarvis_gif):
            self.movie = QMovie(jarvis_gif)
            self.movie.setScaledSize(QSize(600, 330))
            self.gif_label.setMovie(self.movie)
            self.gif_label.setAlignment(Qt.AlignCenter)
            self.movie.start()
        content_layout.addWidget(self.gif_label, alignment=Qt.AlignCenter)

        # Assistant status text
        self.label = QLabel("Initializing Systems...")
        self.label.setStyleSheet("color: #38bdf8; font-size: 19px; font-weight: bold; letter-spacing: 1px;")
        self.label.setAlignment(Qt.AlignCenter)
        content_layout.addWidget(self.label, alignment=Qt.AlignCenter)

        # Interactive Microphone Button
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(80, 80)
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setCursor(Qt.PointingHandCursor)

        self.toggled = True
        self.update_mic_icon(True)
        self.icon_label.mousePressEvent = self.toggle_mic
        content_layout.addWidget(self.icon_label, alignment=Qt.AlignCenter)

        # Text input bar on InitialScreen for fast typing
        input_container = QWidget()
        input_layout = QHBoxLayout(input_container)
        input_layout.setContentsMargins(30, 5, 30, 5)
        input_layout.setSpacing(12)

        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Type your command or message, Sir (e.g. 'open youtube', 'who is Elon Musk?')...")
        self.text_input.setStyleSheet(
            "QLineEdit {"
            "    background-color: #0b0f19;"
            "    color: #f8fafc;"
            "    border: 1px solid #1e293b;"
            "    border-radius: 12px;"
            "    padding: 12px 18px;"
            "    font-size: 14px;"
            "    selection-background-color: #0284c7;"
            "}"
            "QLineEdit:focus {"
            "    border: 1px solid #38bdf8;"
            "    background-color: #0f172a;"
            "}"
        )
        self.text_input.returnPressed.connect(self.send_text)
        input_layout.addWidget(self.text_input, 1)

        self.send_btn = QPushButton(" Send")
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.setStyleSheet(
            "QPushButton {"
            "    background-color: #0284c7;"
            "    color: #ffffff;"
            "    font-weight: bold;"
            "    font-size: 14px;"
            "    border-radius: 12px;"
            "    padding: 12px 26px;"
            "    border: none;"
            "}"
            "QPushButton:hover { background-color: #0ea5e9; }"
            "QPushButton:pressed { background-color: #0369a1; }"
        )
        self.send_btn.clicked.connect(self.send_text)
        input_layout.addWidget(self.send_btn, 0)

        content_layout.addWidget(input_container)

        self.setStyleSheet("background-color: #030712;")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.SpeechRecogText)
        self.timer.start(50)

    def send_text(self):
        text = self.text_input.text().strip()
        if text:
            self.text_input.clear()
            SendUserInput(text)

    def SpeechRecogText(self):
        status = GetAssistantStatus()
        self.label.setText(status if status else "Systems Online · Ready")

    def update_mic_icon(self, is_on: bool):
        icon_file = "Mic_on.png" if is_on else "Mic_off.png"
        path = GraphicsDirectoryPath(icon_file)
        if os.path.exists(path):
            pixmap = QPixmap(path).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.icon_label.setPixmap(pixmap)

    def toggle_mic(self, event=None):
        self.toggled = not self.toggled
        SetMicrophoneStatus(str(self.toggled))
        self.update_mic_icon(self.toggled)
        if self.toggled:
            SetAssistantStatus("Listening ... ")
        else:
            SetAssistantStatus("Microphone Muted")

class MessageScreen(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        chat_section = ChatSection(self)
        layout.addWidget(chat_section)
        self.setStyleSheet("background-color: #030712;")

class CustomTopBar(QWidget):
    def __init__(self, parent, stacked_widget):
        super().__init__(parent)
        self.parent_window = parent
        self.stacked_widget = stacked_widget
        self.draggable = True
        self.offset = None
        self.initUI()

    def initUI(self):
        self.setFixedHeight(54)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 6, 15, 6)
        layout.setSpacing(12)

        title_label = QLabel(f" {Assistantname.upper()} AI")
        title_label.setStyleSheet("color: #38bdf8; font-size: 18px; font-weight: 800; letter-spacing: 2px;")
        layout.addWidget(title_label)
        layout.addStretch(1)

        # Home Navigation Button
        home_button = QPushButton(" Home")
        home_icon = QIcon(GraphicsDirectoryPath("Home.png"))
        home_button.setIcon(home_icon)
        home_button.setIconSize(QSize(20, 20))
        home_button.setStyleSheet(
            "QPushButton { background: #1e293b; color: #f8fafc; font-weight: 600; border-radius: 8px; padding: 8px 16px; border: 1px solid #334155; }"
            "QPushButton:hover { background: #334155; border-color: #38bdf8; }"
        )
        home_button.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        layout.addWidget(home_button)

        # Chat Navigation Button
        chat_button = QPushButton(" Chat")
        chat_icon = QIcon(GraphicsDirectoryPath("Chats.png"))
        chat_button.setIcon(chat_icon)
        chat_button.setIconSize(QSize(20, 20))
        chat_button.setStyleSheet(
            "QPushButton { background: #1e293b; color: #f8fafc; font-weight: 600; border-radius: 8px; padding: 8px 16px; border: 1px solid #334155; }"
            "QPushButton:hover { background: #334155; border-color: #38bdf8; }"
        )
        chat_button.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(1))
        layout.addWidget(chat_button)

        layout.addStretch(1)

        # Minimize Button
        min_btn = QPushButton()
        min_icon = QIcon(GraphicsDirectoryPath("Minimize.png"))
        min_btn.setIcon(min_icon)
        min_btn.setStyleSheet(
            "QPushButton { background: #1e293b; border-radius: 6px; padding: 6px 10px; border: none; }"
            "QPushButton:hover { background: #334155; }"
        )
        min_btn.clicked.connect(self.parent_window.showMinimized)
        layout.addWidget(min_btn)

        # Maximize Button
        self.max_btn = QPushButton()
        self.max_icon = QIcon(GraphicsDirectoryPath("Maximize.png"))
        self.restore_icon = QIcon(GraphicsDirectoryPath("Minimize2.png"))
        self.max_btn.setIcon(self.max_icon)
        self.max_btn.setStyleSheet(
            "QPushButton { background: #1e293b; border-radius: 6px; padding: 6px 10px; border: none; }"
            "QPushButton:hover { background: #334155; }"
        )
        self.max_btn.clicked.connect(self.toggleMaximize)
        layout.addWidget(self.max_btn)

        # Close Button
        close_btn = QPushButton()
        close_icon = QIcon(GraphicsDirectoryPath("Close.png"))
        close_btn.setIcon(close_icon)
        close_btn.setStyleSheet(
            "QPushButton { background: #ef4444; border-radius: 6px; padding: 6px 10px; border: none; }"
            "QPushButton:hover { background: #dc2626; }"
        )
        close_btn.clicked.connect(self.parent_window.close)
        layout.addWidget(close_btn)

        self.setStyleSheet("background-color: #0b0f19; border-bottom: 1px solid #1e293b;")

    def toggleMaximize(self):
        if self.parent_window.isMaximized():
            self.parent_window.showNormal()
            self.max_btn.setIcon(self.max_icon)
        else:
            self.parent_window.showMaximized()
            self.max_btn.setIcon(self.restore_icon)

    def mousePressEvent(self, event):
        if self.draggable and event.button() == Qt.LeftButton:
            self.offset = event.globalPos() - self.parent_window.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.draggable and self.offset and event.buttons() == Qt.LeftButton:
            self.parent_window.move(event.globalPos() - self.offset)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.initUI()

    def initUI(self):
        desktop = QApplication.desktop()
        screen_geom = desktop.availableGeometry()

        width = min(1200, int(screen_geom.width() * 0.85))
        height = min(800, int(screen_geom.height() * 0.85))
        self.resize(width, height)
        self.centerOnScreen()

        stacked_widget = QStackedWidget(self)
        initial_screen = InitialScreen(self, stacked_widget=stacked_widget)
        message_screen = MessageScreen(self)

        stacked_widget.addWidget(initial_screen)
        stacked_widget.addWidget(message_screen)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top_bar = CustomTopBar(self, stacked_widget)
        layout.addWidget(top_bar)
        layout.addWidget(stacked_widget)

        self.setCentralWidget(container)
        self.setStyleSheet("background-color: #030712;")

    def centerOnScreen(self):
        screen = QApplication.primaryScreen().geometry()
        x = (screen.width() - self.width()) // 2
        y = (screen.height() - self.height()) // 2
        self.move(x, y)

def GraphicalUserInterface():
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)
    app.setFont(QFont("Nirmala UI", 10))
    window = MainWindow()
    window.show()
    app.exec_()

if __name__ == "__main__":
    GraphicalUserInterface()
