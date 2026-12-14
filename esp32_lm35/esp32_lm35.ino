#include <Arduino.h>

struct Sensor {
  const char *nome;
  uint8_t gpio;
};

const Sensor SENSORES[] = {
  {"S1", 34},
  {"S2", 35},
};
const size_t QUANTIDADE_SENSORES = sizeof(SENSORES) / sizeof(SENSORES[0]);

const uint32_t TAXA_SERIAL = 115200;
const int AMOSTRAS_POR_LEITURA = 64;            
const float MILIVOLTS_POR_GRAU_CELSIUS = 10.0f;  

const long MAX_MEDIDAS = 10000;
const long MAX_INTERVALO_MS = 3600000; 

float lerTemperaturaC(uint8_t gpio) {
  uint32_t somaMilivolts = 0;
  for (int amostra = 0; amostra < AMOSTRAS_POR_LEITURA; amostra++) {
    somaMilivolts += analogReadMilliVolts(gpio);  
    delayMicroseconds(200);
  }
  float tensaoMediaMilivolts = (float)somaMilivolts / AMOSTRAS_POR_LEITURA;
  return tensaoMediaMilivolts / MILIVOLTS_POR_GRAU_CELSIUS;
}

void enviarMedida(long indice, uint32_t instanteMs) {
  String json = "{\"i\":";
  json += indice;
  json += ",\"t_ms\":";
  json += instanteMs;
  for (size_t s = 0; s < QUANTIDADE_SENSORES; s++) {
    float temperatura = lerTemperaturaC(SENSORES[s].gpio);
    json += ",\"";
    json += SENSORES[s].nome;
    json += "\":{\"gpio\":";
    json += SENSORES[s].gpio;
    json += ",\"temp_c\":";
    json += String(temperatura, 2);
    json += "}";
  }
  json += "}";
  Serial.println(json);
}

bool pediuParada() {
  if (!Serial.available()) return false;
  String comando = Serial.readStringUntil('\n');
  comando.trim();
  comando.toUpperCase();
  return comando == "STOP";
}

void executarSerie(long quantidade, long intervaloMs) {
  uint32_t inicioMs = millis();
  long medidasEnviadas = 0;
  for (long indice = 0; indice < quantidade; indice++) {
    uint32_t proximaMedidaMs = inicioMs + (uint32_t)((uint64_t)indice * intervaloMs);
    while ((int32_t)(millis() - proximaMedidaMs) < 0) {
      if (pediuParada()) {
        Serial.printf("{\"fim\":%ld}\n", medidasEnviadas);
        return;
      }
      delay(1);
    }
    enviarMedida(indice, millis() - inicioMs);
    medidasEnviadas++;
    if (pediuParada()) break;
  }
  Serial.printf("{\"fim\":%ld}\n", medidasEnviadas);
}

void tratarMedida(const String &comando) {
  long quantidade = 1, intervaloMs = 0;
  char caractereExcedente;
  int camposLidos = sscanf(comando.c_str(), "M %ld %ld %c",
                           &quantidade, &intervaloMs, &caractereExcedente);
  if (comando != "M" && (camposLidos < 1 || camposLidos > 2)) {
    Serial.println("{\"erro\":\"uso: M [n] [intervalo_ms]\"}");
    return;
  }
  if (quantidade < 1 || quantidade > MAX_MEDIDAS) {
    Serial.printf("{\"erro\":\"n deve estar entre 1 e %ld\"}\n", MAX_MEDIDAS);
    return;
  }
  if (intervaloMs < 0 || intervaloMs > MAX_INTERVALO_MS) {
    Serial.printf("{\"erro\":\"intervalo_ms deve estar entre 0 e %ld\"}\n", MAX_INTERVALO_MS);
    return;
  }
  executarSerie(quantidade, intervaloMs);
}

void setup() {
  Serial.begin(TAXA_SERIAL);
  analogReadResolution(12);
  for (size_t s = 0; s < QUANTIDADE_SENSORES; s++) {
    analogSetPinAttenuation(SENSORES[s].gpio, ADC_6db);  
  }
  delay(100);
  Serial.println("READY");
}

void loop() {
  if (!Serial.available()) return;

  String comando = Serial.readStringUntil('\n');
  comando.trim();
  comando.toUpperCase();
  if (comando.length() == 0) return;

  if (comando == "M" || comando.startsWith("M ")) {
    tratarMedida(comando);
  } else if (comando == "PING") {
    Serial.println("PONG");
  } else if (comando == "STOP") {
    Serial.println("{\"fim\":0}"); 
  } else {
    Serial.println("{\"erro\":\"comando desconhecido\"}");
  }
}
