"""Lê dois LM35 ligados a uma ESP32 (firmware esp32_lm35) pela serial USB.

A ESP controla a série: recebe a quantidade de medidas e o intervalo,
mede no tempo certo e devolve cada medida assim que fica pronta.

Uso:
    from lm35_serial import ler_temperaturas
    medidas = ler_temperaturas("/dev/ttyACM0", quantidade=5, intervalo_s=1.0)
    # [{'i': 0, 't_ms': 0,    'S1': {'gpio': 34, 'temp_c': 24.53}, 'S2': {'gpio': 35, 'temp_c': 25.1}},
    #  {'i': 1, 't_ms': 1000, 'S1': {...}, 'S2': {...}}, ...]

Para várias séries seguidas, use a classe e mantenha a porta aberta:
    with LeitorLM35("/dev/ttyACM0") as leitor:
        print(leitor.medir(quantidade=10, intervalo_s=0.5))

Linha de comando:
    python3 lm35_serial.py [porta] [quantidade] [intervalo_s]

Requer: pip install pyserial
"""

import json
import time

import serial

TAXA_SERIAL = 115200
MAX_MEDIDAS = 10000        # mesmos limites do firmware
MAX_INTERVALO_S = 3600.0


class LeitorLM35:
    def __init__(self, porta="/dev/ttyACM0", taxa=TAXA_SERIAL, timeout_s=2.0):
        self.porta_serial = serial.Serial()
        self.porta_serial.port = porta
        self.porta_serial.baudrate = taxa
        self.porta_serial.timeout = timeout_s
        # Evita que DTR/RTS resetem a ESP ao abrir a porta (nem toda placa respeita).
        self.porta_serial.dtr = False
        self.porta_serial.rts = False
        self.porta_serial.open()
        self._aguardar_pronto()

    def _aguardar_pronto(self, tempo_espera_s=3.0):
        """Se a ESP resetou ao abrir a porta, espera o 'READY'.
        Depois confirma a comunicação com PING."""
        prazo = time.monotonic() + tempo_espera_s
        while time.monotonic() < prazo:
            linha_bruta = self.porta_serial.readline()
            if not linha_bruta:
                break  # timeout sem dados: a ESP não resetou
            # O boot manda linhas em branco e um byte nulo antes do READY.
            if "READY" in linha_bruta.decode(errors="ignore"):
                break
        for _ in range(3):
            if self._comando("PING") == "PONG":
                return
        raise RuntimeError("ESP32 não respondeu ao PING")

    def _enviar(self, comando):
        self.porta_serial.reset_input_buffer()
        self.porta_serial.write((comando + "\n").encode())
        self.porta_serial.flush()

    def _ler_linha(self, timeout_s):
        self.porta_serial.timeout = timeout_s
        return self.porta_serial.readline().decode(errors="ignore").strip()

    def _comando(self, comando):
        self._enviar(comando)
        return self._ler_linha(2.0)

    def medir(self, quantidade=1, intervalo_s=0.0):
        """Pede `quantidade` medidas espaçadas de `intervalo_s` segundos.

        Retorna uma lista de dicionários:
            {'i': índice, 't_ms': instante desde a 1ª medida,
             'S1': {'gpio', 'temp_c'}, 'S2': {'gpio', 'temp_c'}}
        Ctrl+C interrompe a série na ESP e devolve o que já chegou.
        """
        if not 1 <= quantidade <= MAX_MEDIDAS:
            raise ValueError(f"quantidade deve estar entre 1 e {MAX_MEDIDAS}")
        if not 0 <= intervalo_s <= MAX_INTERVALO_S:
            raise ValueError(f"intervalo_s deve estar entre 0 e {MAX_INTERVALO_S}")

        intervalo_ms = round(intervalo_s * 1000)
        self._enviar(f"M {quantidade} {intervalo_ms}")
        # Cada linha chega em até um intervalo, mais o tempo da medida.
        timeout_s = intervalo_s + 2.0

        medidas = []
        try:
            while True:
                linha = self._ler_linha(timeout_s)
                if not linha:
                    raise TimeoutError(
                        f"ESP32 parou de responder após {len(medidas)} de {quantidade} medidas")
                resposta = json.loads(linha)
                if "erro" in resposta:
                    raise RuntimeError(f"ESP32 retornou erro: {resposta['erro']}")
                if "fim" in resposta:
                    return medidas
                medidas.append(resposta)
        except KeyboardInterrupt:
            self._parar()
            return medidas

    def _parar(self):
        """Interrompe a série na ESP e descarta o que ainda vier até o 'fim'."""
        self.porta_serial.write(b"STOP\n")
        self.porta_serial.flush()
        prazo = time.monotonic() + 3.0
        while time.monotonic() < prazo:
            linha = self._ler_linha(1.0)
            if not linha or '"fim"' in linha:
                break

    def fechar(self):
        self.porta_serial.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()


def ler_temperaturas(porta="/dev/ttyACM0", quantidade=1, intervalo_s=0.0):
    """Abre a porta, faz `quantidade` medidas espaçadas de `intervalo_s`, fecha e retorna a lista."""
    with LeitorLM35(porta) as leitor:
        return leitor.medir(quantidade, intervalo_s)


if __name__ == "__main__":
    import sys

    porta = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
    quantidade = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    intervalo_s = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    for medida in ler_temperaturas(porta, quantidade, intervalo_s):
        leituras = "  ".join(
            f"{nome} (GPIO{sensor['gpio']}): {sensor['temp_c']:.2f} °C"
            for nome, sensor in medida.items() if isinstance(sensor, dict))
        print(f"#{medida['i']:<3} t={medida['t_ms'] / 1000:7.3f} s  {leituras}")
