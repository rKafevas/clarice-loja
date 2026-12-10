"""O tema da loja não deve herdar fundos escuros do sistema."""

import pytest


@pytest.mark.parametrize("habilitado", [True, False])
def test_barra_de_rolagem_clara_com_paleta_escura(monkeypatch, habilitado):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QScrollBar

    from loja.ui.tema import aplicar_tema

    app = QApplication.instance() or QApplication([])
    paleta_anterior = app.palette()
    estilo_anterior = app.styleSheet()
    esquema_anterior = app.styleHints().colorScheme()
    barra = None
    try:
        app.setStyleSheet("")
        escura = QPalette()
        for papel in (QPalette.ColorRole.Window, QPalette.ColorRole.Base,
                      QPalette.ColorRole.Button):
            escura.setColor(papel, QColor("#101010"))
        app.setPalette(escura)
        aplicar_tema(app)
        barra = QScrollBar()
        barra.resize(20, 200)
        barra.setEnabled(habilitado)
        barra.show()
        app.processEvents()
        # Verifica a pintura real da área central, sem depender da cor exata do tema.
        imagem = barra.grab().toImage()
        cor = imagem.pixelColor(imagem.width() // 2, imagem.height() // 2)
        assert cor.lightness() > 180
        for grupo in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive,
                      QPalette.ColorGroup.Disabled):
            assert app.palette().color(grupo, QPalette.ColorRole.Window).lightness() > 180
    finally:
        if barra is not None:
            barra.close()
        app.setStyleSheet(estilo_anterior)
        app.styleHints().setColorScheme(esquema_anterior)
        app.setPalette(paleta_anterior)
