"""Komut satırı araçlarının uçtan uca testi (ayrı süreçlerle).

Neden: "python -m ml.egitim" ile eğitilen model, uygulamanın başka bir süreçte yükleyebileceği
biçimde kaydedilmeli. (6. adımda bulunan hata: model sınıfı "__main__" adıyla kaydediliyordu.)
"""

import os
import subprocess
import sys
from pathlib import Path

PROJE = Path(__file__).resolve().parent.parent


def _calistir(args, ortam):
    return subprocess.run([sys.executable, *args], cwd=PROJE, env=ortam, capture_output=True, text=True,
                          encoding="utf-8", timeout=600)


def test_komutla_egitilen_model_baska_surecte_yuklenir(tmp_path):
    # KBT_GERCEK_TEST_MIN=0: bu test yalnızca model dosyasının başka süreçte yüklenmesini sınar;
    # "gerçek test setinde en az 50 örnek" kuralı test_kaynak_ve_gercek_test.py içinde sınanır.
    ortam = {**os.environ, "PYTHONIOENCODING": "utf-8", "KBT_GERCEK_TEST_MIN": "0",
             "KBT_DATABASE_URL": f"sqlite:///{(tmp_path / 'k.db').as_posix()}", "KBT_MODEL_KLASORU": str(tmp_path / "m")}
    assert _calistir(["-m", "ml.sentetik_veri", "--adet", "600", "--tohum", "8"], ortam).returncode == 0
    egitim = _calistir(["-m", "ml.egitim"], ortam)
    assert egitim.returncode == 0, egitim.stderr
    onay = _calistir(["-m", "ml.dongu", "onayla", "v1", "--kisi", "Test Uzmanı"], ortam)
    assert onay.returncode == 0, onay.stderr
    # Ayrı bir süreçte, uygulama üzerinden öneri iste: model paketi yüklenebilmeli
    betik = (
        "from fastapi.testclient import TestClient\n"
        "from app.main import uygulama_olustur\n"
        "c = TestClient(uygulama_olustur())\n"
        "y = c.post('/oneriler', json=dict(kaynak='sentetik', bolge='Ege', urun='Pamuk', ph=7.4, organik_madde_yuzde=1.8,"
        " toplam_azot_yuzde=0.1, fosfor_mg_kg=14, potasyum_mg_kg=300, nem_yuzde=17, ec_ds_m=0.5, kirec_yuzde=8))\n"
        "assert y.status_code == 201, y.text\n"
        "print(y.json()['model_surumu'])\n"
    )
    oneri = _calistir(["-c", betik], ortam)
    assert oneri.returncode == 0, oneri.stderr
    assert oneri.stdout.strip().endswith("v1")
