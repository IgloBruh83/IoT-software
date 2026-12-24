#include <Arduino.h>
#include <DHTesp.h>
#include <IoT-Lab7-Variant11_inferencing.h>

#define ANOMALY_THRESHOLD 150.0f

DHTesp dht;
constexpr int DHT_PIN = 15;
constexpr size_t WINDOW = EI_CLASSIFIER_RAW_SAMPLE_COUNT;
static_assert(WINDOW == 12 && EI_CLASSIFIER_DSP_INPUT_FRAME_SIZE == WINDOW,
              "Expected 12 temperature readings");

float readings[WINDOW];
float features[WINDOW];
size_t head = 0;
size_t samples = 0;
unsigned long lastRead = 0;

void setup() {
    Serial.begin(115200);
    dht.setup(DHT_PIN, DHTesp::DHT22);
    Serial.println("ESP32 + DHT22 | Edge Impulse K-Means");
}

void loop() {
    if (millis() - lastRead < EI_CLASSIFIER_INTERVAL_MS) return;
    lastRead = millis();

    float t = dht.getTempAndHumidity().temperature;
    if (isnan(t)) {
        Serial.println("DHT22 read error");
        return;
    }

    readings[head] = t;
    head = (head + 1) % WINDOW;
    if (samples < WINDOW) ++samples;
    if (samples < WINDOW) {
        Serial.printf("Warmup %u/%u T=%.1f C\r\n", (unsigned)samples, (unsigned)WINDOW, t);
        return;
    }

    for (size_t i = 0; i < WINDOW; ++i) {
        features[i] = readings[(head + i) % WINDOW];
    }

    signal_t signal;
    if (numpy::signal_from_buffer(features, WINDOW, &signal) != 0) {
        Serial.println("Signal error");
        return;
    }

    ei_impulse_result_t result = {};
    EI_IMPULSE_ERROR err = run_classifier(&signal, &result, false);
    if (err != EI_IMPULSE_OK) {
        Serial.printf("Classifier error: %d\r\n", err);
        return;
    }

    const char *state = result.anomaly > ANOMALY_THRESHOLD ? "ALERT (модель)" : "OK";
    Serial.printf("%s score=%.3f T=%.1f C\r\n", state, result.anomaly, t);
}
