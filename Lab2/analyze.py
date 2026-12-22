import csv
from pathlib import Path
from statistics import mean, median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

LAB = Path(__file__).resolve().parent
WINDOW = 4
SCALE = 3.3 / 4095

def read_data(path):
    original, raw = [], []
    encoding = "utf-16" if path.read_bytes().startswith(b"\xff\xfe") else "utf-8-sig"
    with path.open(encoding=encoding, newline="") as file:
        for row in csv.DictReader(file):
            if int(row["i"]) != len(original):
                raise ValueError("Порушено нумерацію відліків у data.csv")
            original.append(int(row["original"]) * SCALE)
            raw.append(int(row["raw"]) * SCALE)
    if len(raw) != 150:
        raise ValueError(f"Очікується 150 відліків, отримано {len(raw)}")
    return original, raw

def rolling_filter(signal, window, aggregate):
    return [aggregate(signal[max(0, i - window + 1):i + 1])
            for i in range(len(signal))]

def jitter(signal):
    return mean(abs(b - a) for a, b in zip(signal, signal[1:]))

def mae(signal, original):
    return mean(abs(a - b) for a, b in zip(signal, original))

def main():
    original, raw = read_data(LAB / "data.csv")
    average = rolling_filter(raw, WINDOW, mean)
    filtered = rolling_filter(raw, WINDOW, median)

    print(f"Відліків: {len(raw)}    Розмір вікна: {WINDOW}")
    print(f"{'Сигнал':<24} {'Jitter, В':>12} {'MAE, В':>12}")
    for name, data in [("Оригінал", original), ("Зашумлений", raw),
                       ("Ковзне середнє", average), ("Медіана", filtered)]:
        print(f"{name:<24} {jitter(data):12.4f} {mae(data, original):12.4f}")

    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(raw, color="#929dad", lw=1.2, label="Зашумлений сигнал")
    ax.plot(original, color="#162433", lw=1.6, label="Покази АЦП")
    ax.plot(average, color="#d55e00", lw=1.8, label="Ковзне середнє")
    ax.plot(filtered, color="#0072b2", lw=2.2, ls="--", label="Медіана")
    ax.set_title(f"Фільтрація сигналу • Вікно = {WINDOW}", loc="left")
    ax.set_ylabel("Напруга, В")
    ax.set_xlabel("Номер відліку")
    ax.grid(alpha=0.2)
    ax.margins(x=0.01)
    fig.legend(loc="upper center", ncol=4, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(LAB / "filter.png", dpi=160)
    plt.close(fig)
    print("Графік збережено у filter.png")

if __name__ == "__main__":
    main()
