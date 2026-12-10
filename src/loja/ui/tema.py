"""Identidade visual clara da Beauty Makeup para Qt Widgets."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QLabel

ESTILO = """
QWidget {
    color: #3D2933;
    font-family: "Segoe UI";
    font-size: 10pt;
}
QMainWindow, QDialog, QMessageBox, QInputDialog {
    background: #FFF8FA;
}
QWidget#appShell, QWidget#loginSurface {
    background: #FFF8FA;
}
QWidget#sidebar {
    background: #F8E5EC;
    border-right: 1px solid #EBCBD7;
}
QFrame#workspaceCard, QFrame#loginCard {
    background: #FFFFFF;
    border: 1px solid #EFDCE3;
    border-radius: 18px;
}
QLabel[role="brand"] {
    color: #9B315D;
    font-size: 19pt;
    font-weight: 700;
}
QLabel[role="pageTitle"] {
    color: #542B3D;
    font-size: 17pt;
    font-weight: 700;
}
QLabel[role="sectionTitle"] {
    color: #71344F;
    font-size: 12pt;
    font-weight: 700;
}
QLabel[role="subtle"] {
    color: #775C68;
    font-size: 9pt;
}
QLabel[role="field"] {
    color: #583E49;
    font-weight: 600;
}
QLabel[role="total"] {
    color: #8F2D58;
    background: #FFF0F5;
    border: 1px solid #F0C9D8;
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 14pt;
    font-weight: 700;
}
QLabel[role="total"][tone="error"] {
    color: #933C4A;
    background: #FFF0F1;
    border-color: #EEC7CC;
}
QLabel[role="status"] {
    background: #F8EEF2;
    border: 1px solid #EACFD9;
    border-radius: 9px;
    padding: 8px 11px;
}
QLabel[role="status"][tone="success"] {
    color: #245C43;
    background: #ECF7F0;
    border-color: #B9DEC7;
}
QLabel[role="status"][tone="warning"] {
    color: #854A16;
    background: #FFF6E8;
    border-color: #F0D8AD;
}
QLabel[role="status"][tone="error"] {
    color: #933C4A;
    background: #FFF0F1;
    border-color: #EEC7CC;
}
QPushButton {
    background: #F9E8EF;
    color: #823555;
    border: 1px solid #EBC6D4;
    border-radius: 9px;
    padding: 7px 13px;
    min-height: 22px;
    font-weight: 600;
}
QPushButton:hover {
    background: #F4D7E2;
    border-color: #DFA7BB;
}
QPushButton:pressed {
    background: #EFC6D5;
}
QPushButton:disabled {
    background: #F5F0F2;
    color: #9B8D93;
    border-color: #E7DFE2;
}
QPushButton[role="primary"] {
    background: #A63865;
    color: #FFFFFF;
    border-color: #A63865;
}
QPushButton[role="primary"]:hover {
    background: #8E2D55;
    border-color: #8E2D55;
}
QPushButton[role="primary"]:pressed {
    background: #732344;
}
QPushButton[role="primary"]:disabled {
    background: #DDBCC9;
    color: #FFFFFF;
    border-color: #DDBCC9;
}
QPushButton[role="danger"] {
    background: #FFF2F2;
    color: #A34250;
    border-color: #ECC7CC;
}
QPushButton[role="danger"]:hover {
    background: #FCE4E7;
}
QPushButton[nav="true"] {
    background: transparent;
    color: #603A4B;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 10px 13px;
    min-height: 24px;
}
QPushButton[nav="true"]:hover {
    background: #F1D5DF;
}
QPushButton[nav="true"]:checked {
    background: #A63865;
    color: #FFFFFF;
}
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox {
    background: #FFFFFF;
    color: #3D2933;
    border: 1px solid #DCC7D0;
    border-radius: 8px;
    padding: 6px 9px;
    min-height: 22px;
    selection-background-color: #EFC4D3;
}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {
    border: 2px solid #B44972;
    padding: 5px 8px;
}
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QSpinBox:disabled {
    background: #F6F2F3;
    color: #978991;
}
QComboBox::drop-down, QDateEdit::drop-down {
    border: none;
    width: 22px;
}
QTableView, QTableWidget, QListWidget {
    background: #FFFFFF;
    alternate-background-color: #FFF9FB;
    border: 1px solid #EAD8DF;
    border-radius: 9px;
    gridline-color: #F1E7EB;
    selection-background-color: #F2CAD9;
    selection-color: #3D2933;
}
QTableView::item, QTableWidget::item, QListWidget::item {
    padding: 5px 6px;
}
QTableView::item:hover, QTableWidget::item:hover, QListWidget::item:hover {
    background: #FFF0F5;
}
QHeaderView::section {
    background: #FAE9EF;
    color: #64384C;
    border: none;
    border-bottom: 1px solid #E8CFD9;
    padding: 8px 7px;
    font-weight: 700;
}
QTableCornerButton::section {
    background: #FAE9EF;
    border: none;
}
QCheckBox {
    spacing: 7px;
}
QToolTip {
    background: #FFFFFF;
    color: #3D2933;
    border: 1px solid #DBB9C8;
    padding: 5px;
}
"""


def aplicar_tema(app: QApplication) -> None:
    # O QSS é claro; controles sem regras próprias também precisam de cores claras.
    # Fusion sozinho preserva a paleta escura herdada do Windows.
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    paleta = app.style().standardPalette()
    cores = {
        QPalette.ColorRole.Window: "#FFF8FA",
        QPalette.ColorRole.WindowText: "#3D2933",
        QPalette.ColorRole.Base: "#FFFFFF",
        QPalette.ColorRole.AlternateBase: "#FFF9FB",
        QPalette.ColorRole.Text: "#3D2933",
        QPalette.ColorRole.Button: "#F9E8EF",
        QPalette.ColorRole.ButtonText: "#823555",
        QPalette.ColorRole.Highlight: "#F2CAD9",
        QPalette.ColorRole.HighlightedText: "#3D2933",
        QPalette.ColorRole.ToolTipBase: "#FFFFFF",
        QPalette.ColorRole.ToolTipText: "#3D2933",
        QPalette.ColorRole.PlaceholderText: "#775C68",
        QPalette.ColorRole.Accent: "#A63865",
    }
    for papel, cor in cores.items():
        paleta.setColor(papel, QColor(cor))
    for papel in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                  QPalette.ColorRole.ButtonText):
        paleta.setColor(QPalette.ColorGroup.Disabled, papel, QColor("#978991"))
    app.setPalette(paleta)
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(ESTILO)


def definir_tom(rotulo: QLabel, tom: str) -> None:
    rotulo.setProperty("tone", tom)
    estilo = rotulo.style()
    estilo.unpolish(rotulo)
    estilo.polish(rotulo)
