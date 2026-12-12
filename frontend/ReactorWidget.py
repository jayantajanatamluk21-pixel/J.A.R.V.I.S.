"""
frontend/ReactorWidget.py — 3D Holographic Arc Reactor GUI Widget
Wraps reactor_hud.html in a PyQt5 QWebEngineView with dynamic state color switching.
Falls back gracefully to QLabel with QMovie if QWebEngineView is unavailable.
"""

import os
from PyQt5.QtCore import Qt, QUrl, QSize
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QLabel
from PyQt5.QtGui import QMovie

class ReactorWidget(QWidget):
    def __init__(self, parent=None, html_path=None, fallback_gif_path=None, width=600, height=340):
        super().__init__(parent)
        self.setFixedSize(width, height)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web_view = None
        self.gif_label = None

        if html_path is None:
            html_path = os.path.join(os.path.dirname(__file__), "reactor_hud.html")

        # Try initializing QWebEngineView for 3D Holographic WebGL render
        has_webengine = False
        try:
            from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineSettings
            self.web_view = QWebEngineView(self)
            self.web_view.page().setBackgroundColor(Qt.transparent)
            self.web_view.setStyleSheet("background: transparent; border: none;")
            
            # Allow local content
            settings = self.web_view.settings()
            settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
            settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)

            if os.path.exists(html_path):
                self.web_view.load(QUrl.fromLocalFile(os.path.abspath(html_path)))
                layout.addWidget(self.web_view)
                has_webengine = True
        except Exception as e:
            print(f"[ReactorWidget] QWebEngineView fallback: {e}")
            has_webengine = False

        # Fallback to GIF if WebEngine failed or was not available
        if not has_webengine:
            self.gif_label = QLabel(self)
            self.gif_label.setAlignment(Qt.AlignCenter)
            if fallback_gif_path and os.path.exists(fallback_gif_path):
                self.movie = QMovie(fallback_gif_path)
                self.movie.setScaledSize(QSize(width, height))
                self.gif_label.setMovie(self.movie)
                self.movie.start()
            layout.addWidget(self.gif_label)

    def set_state(self, state_text: str):
        """Update reactor dynamic state color: listening, thinking, speaking, alert, idle."""
        if self.web_view:
            safe_text = state_text.replace("'", "\\'").replace('"', '\\"')
            js = f"if (window.setReactorState) {{ window.setReactorState('{safe_text}'); }}"
            try:
                self.web_view.page().runJavaScript(js)
            except Exception:
                pass
