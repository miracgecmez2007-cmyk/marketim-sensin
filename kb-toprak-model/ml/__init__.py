"""Makine öğrenmesi bileşenleri: sentetik veri, eğitim, değerlendirme, yeniden eğitim döngüsü."""

import os
import warnings

# Windows'ta joblib işlemci çekirdeği sayısını bulamayınca zararsız bir uyarı veriyor; sayıyı açıkça veriyoruz
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 1))
warnings.filterwarnings("ignore", message="Could not find the number of physical cores")
