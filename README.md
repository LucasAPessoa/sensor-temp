# sensor-temp

Leitura de dois sensores de temperatura LM35 com uma ESP32 (DOIT ESP32 DevKit V1), comandada por Python pela serial USB.

O Python envia um comando, a ESP32 faz as medidas no tempo pedido e devolve cada uma em JSON.

## Estrutura

- `esp32_lm35/`: firmware da ESP32 (Arduino).
- `leitor_serial/`: módulo Python que conversa com a ESP32 (projeto uv).

## Ligação

| LM35   | ESP32                |
|--------|----------------------|
| +Vs    | VIN (5 V)            |
| GND    | GND                  |
| Vout S1 | GPIO34              |
| Vout S2 | GPIO35              |

O LM35 precisa de no mínimo 4 V de alimentação. A saída (10 mV/°C, no máximo 1,5 V) vai direto ao GPIO.

## Firmware

Na Arduino IDE, instale o pacote `esp32` da Espressif pelo Boards Manager, escolha a placa **DOIT ESP32 DEVKIT V1** e grave `esp32_lm35/esp32_lm35.ino`.

Ou com `arduino-cli`:

```
arduino-cli compile --fqbn esp32:esp32:esp32doit-devkit-v1 esp32_lm35
arduino-cli upload  --fqbn esp32:esp32:esp32doit-devkit-v1 -p /dev/ttyACM0 esp32_lm35
```

## Python

Requer [uv](https://docs.astral.sh/uv/).

```
cd leitor_serial
uv run lm35_serial.py [porta] [quantidade] [intervalo_s]
```

Sem argumentos, faz 1 medida em `/dev/ttyACM0`:

```
#0   t=  0.000 s  S1 (GPIO34): 24.62 °C  S2 (GPIO35): 25.53 °C
```

Como módulo:

```python
from lm35_serial import ler_temperaturas, LeitorLM35

medidas = ler_temperaturas("/dev/ttyACM0", quantidade=5, intervalo_s=0.5)
medidas[0]["S1"]["temp_c"]

with LeitorLM35("/dev/ttyACM0") as leitor:   # mantém a porta aberta entre séries
    leitor.medir()
```

`medir()` e `ler_temperaturas()` sempre retornam uma lista, mesmo com 1 medida:

```python
[{'i': 0, 't_ms': 0, 'S1': {'gpio': 34, 'temp_c': 24.62}, 'S2': {'gpio': 35, 'temp_c': 25.53}}]
```

`Ctrl+C` durante uma série interrompe as medidas na ESP32 e devolve o que já chegou.

## Protocolo serial

115200 baud, linhas terminadas em `\n`.

| Comando | Resposta |
|---|---|
| `M [n] [intervalo_ms]` | Uma linha JSON por medida, depois `{"fim":n}`. Padrão: 1 medida, intervalo 0. |
| `STOP` | Interrompe a série em andamento e responde `{"fim":k}`. |
| `PING` | `PONG` |

Limites: `n` de 1 a 10000, `intervalo_ms` de 0 a 3600000. Fora disso a resposta é `{"erro":"..."}`.

Cada linha de medida tem o formato:

```
{"i":0,"t_ms":0,"S1":{"gpio":34,"temp_c":24.62},"S2":{"gpio":35,"temp_c":25.53}}
```

`t_ms` é o instante da medida contado a partir da primeira. Cada medida leva cerca de 32 ms; um intervalo menor que isso gera medidas seguidas.

No boot a ESP32 envia `READY`. Abrir a porta serial reinicia a placa, e o módulo Python espera esse sinal antes de enviar comandos.
