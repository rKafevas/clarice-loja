"""Leitura e redução de fotos locais de produtos."""

from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader, QImageWriter, QPainter


def preparar_foto(caminho: Path) -> tuple[bytes, bytes]:
    leitor = QImageReader(str(caminho))
    leitor.setAutoTransform(True)
    tamanho = leitor.size()
    if tamanho.isValid() and tamanho.width() * tamanho.height() > 40_000_000:
        raise ValueError("A imagem é grande demais. Escolha uma foto menor.")
    imagem = leitor.read()
    if imagem.isNull():
        raise ValueError("Não foi possível abrir esta imagem. Escolha JPG, PNG ou WebP.")
    if imagem.width() * imagem.height() > 40_000_000:
        raise ValueError("A imagem é grande demais. Escolha uma foto menor.")

    def jpeg(quadrado: int, qualidade: int) -> bytes:
        reduzida = imagem.scaled(
            quadrado, quadrado, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        fundo = QImage(reduzida.size(), QImage.Format.Format_RGB32)
        fundo.fill(Qt.GlobalColor.white)
        pintor = QPainter(fundo)
        pintor.drawImage(0, 0, reduzida)
        pintor.end()
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        gravador = QImageWriter(buffer, b"jpeg")
        gravador.setQuality(qualidade)
        if not gravador.write(fundo):
            raise ValueError("Não foi possível preparar a foto.")
        return bytes(buffer.data().data())

    foto = jpeg(900, 85)
    miniatura = jpeg(96, 80)
    if len(foto) > 2_000_000:
        raise ValueError("A foto ficou maior que 2 MB. Escolha uma imagem menor.")
    return foto, miniatura
