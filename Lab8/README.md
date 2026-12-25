# Практикум 8, ІА-41, варіант 11

ESP32-CAM з MicroPython та umqtt.simple, DHT21 на GPIO15, LED через
470 Ом на GPIO14. Від'єднай ADS1115 від GPIO14 до подачі живлення.
На платі залишаємо secrets.py з Lab6 (WIFI_SSID і WIFI_PASSWORD).

## Перший запуск у PowerShell

```powershell
Set-Location D:\IoT\Software\Lab8
python -m pip install -r requirements.txt
python secure_demo.py test
python secure_demo.py setup
mpremote connect COM5 cp protocol.py lab8_keys.py mosquitto.org.der :
mpremote connect COM5 run main.py
```

Закрий попередній REPL перед запуском. Якщо на ESP32 немає даних Wi-Fi,
перед запуском скопіюй їх командою
`mpremote connect COM5 cp ../Lab6/secrets.py :secrets.py`.
Не показуй вміст secrets.py та lab8_keys.py у відео чи звіті.

Режим test працює без брокера на тимчасових ключах. Режим setup один раз
генерує два різні ключі по 32 байти та завантажує сертифікат CA з
https://test.mosquitto.org/ssl/mosquitto.org.der. Повторний запуск зберігає ключі.
На ПК та ESP32 мають бути однакові lab8_keys.py і правильний час.
Команда run не замінює main.py на платі. Після апаратного скидання
знову запусти її, інакше стартує попередня лаба.

## Демонстрація

1. У першому терміналі дочекайся NTP OK, TLS + MQTT OK і PUB.
2. У другому терміналі з Lab8 виконай `python secure_demo.py listen`.
   RX показує пакет з брокера, HMAC OK — розшифровані дані.
   У MQTT Explorer можна переглянути тему iis/ia-41/node-11/secure.
3. У третьому терміналі з Lab8 виконуй команди по черзі.

```powershell
python secure_demo.py send ON
python secure_demo.py tamper OFF
python secure_demo.py wrong OFF
python secure_demo.py send OFF
```

Після ON LED світиться. Наступні дві команди мають дати REJECT на ESP32,
а LED має залишитися ввімкненим. Остання OFF його вимикає.
Підтвердження брокера саме по собі не означає виконання команди.
Зупинка — Ctrl+C.

## Формат

MQTT через TLS на test.mosquitto.org, порт 8883, з перевіркою сертифіката.
Телеметрія — JSON, команди — ON або OFF з міткою часу через двокрапку
в темі iis/ia-41/node-11/secure/cmd. Обидва типи передаються як
`base64(IV + AES-256-CBC ciphertext).hex(HMAC-SHA256)`.
HMAC обчислюємо від частини перед крапкою. Кожен пакет отримує новий IV.
ESP32 перевіряє тег до розшифрування та зміни LED. Допуск часу — 30 с.
Остання прийнята мітка зберігається в RAM до перезапуску плати.
