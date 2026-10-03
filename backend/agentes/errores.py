class FalloAgente(Exception):
    """Falla con un código del contrato de errores; la API y la bitácora lo muestran tal cual."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
