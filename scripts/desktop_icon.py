"""将应用的矢量标志编译为 Windows 多分辨率图标。"""
from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def compile_icon(destination):
    svg = Path(__file__).resolve().parents[1] / 'src/lmu_data_analysis/desktop/assets/lmu.svg'
    renderer = QSvgRenderer(str(svg))
    if not renderer.isValid():
        raise ValueError(f'图标资源不可用 {svg}')
    sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
    directory = bytearray(struct.pack('<HHH', 0, 1, len(sizes)))
    content = bytearray()
    for size in sizes:
        image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            renderer.render(painter)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not image.save(buf, 'PNG'):
            raise RuntimeError('无法生成图标')
        # ICO 的尺寸字段只有一个字节，256 像素以 0 表示。
        edge = size % 256
        offset = 6 + 16 * len(sizes) + len(content)
        directory.extend(struct.pack('<BBBBHHII', edge, edge, 0, 0, 1, 32, buf.size(), offset))
        content.extend(bytes(buf.data()))
    destination.write_bytes(directory + content)


if __name__ == '__main__':
    compile_icon(Path(sys.argv[1]))
