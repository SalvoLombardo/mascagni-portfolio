"""Helper condiviso per generare immagini QR in memoria (Track D).

Sia il check-in eventi sia la tessera socio codificano una URL firmata in un QR PNG,
servito poi con send_file (stesso pattern degli export esistenti).
"""
from io import BytesIO

import qrcode


def qr_png(data: str) -> BytesIO:
    """Ritorna un BytesIO contenente il PNG di un QR che codifica `data`."""
    img = qrcode.make(data)
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
