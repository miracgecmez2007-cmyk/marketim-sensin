"""API hata iletilerinin Türkçeleştirilmesi.

Pydantic'in İngilizce doğrulama iletileri, sık görülen türler için Türkçeye çevrilir.
Çevrilemeyen ileti olduğu gibi bırakılır (alan adı her zaman belirtilir).
"""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class UTF8JSONResponse(JSONResponse):
    """Karakter kümesini açıkça bildirir: eski istemciler (ör. Windows PowerShell 5.1) Türkçe harfleri bozmasın."""

    media_type = "application/json; charset=utf-8"


def _sayi(x) -> str:
    """10.0 → '10', 0.5 → '0,5' (Türkçe biçim)."""
    if isinstance(x, (int, float)):
        return f"{x:g}".replace(".", ",")
    return str(x)


def _ileti(hata: dict) -> str:
    tur, ctx = hata.get("type", ""), {k: _sayi(v) for k, v in (hata.get("ctx") or {}).items()}
    ceviri = {
        "missing": "zorunlu alan eksik",
        "greater_than_equal": f"en az {ctx.get('ge')} olmalı",
        "less_than_equal": f"en fazla {ctx.get('le')} olmalı",
        "greater_than": f"{ctx.get('gt')} değerinden büyük olmalı",
        "less_than": f"{ctx.get('lt')} değerinden küçük olmalı",
        "string_too_short": f"en az {ctx.get('min_length')} karakter olmalı",
        "string_too_long": f"en fazla {ctx.get('max_length')} karakter olabilir",
        "literal_error": f"şu değerlerden biri olmalı: {ctx.get('expected')}",
        "float_parsing": "sayı olmalı (ondalık ayırıcı olarak nokta kullanın, ör. 7.5)",
        "float_type": "sayı olmalı",
        "int_parsing": "tam sayı olmalı",
        "bool_parsing": "true veya false olmalı",
        "date_from_datetime_parsing": "tarih YYYY-AA-GG biçiminde olmalı",
        "date_parsing": "tarih YYYY-AA-GG biçiminde olmalı",
        "json_invalid": "gövde geçerli JSON değil",
    }.get(tur)
    if ceviri:
        return ceviri
    if tur == "value_error":  # kendi doğrulayıcılarımızın iletileri zaten Türkçe
        return str(hata.get("msg", "")).removeprefix("Value error, ")
    return str(hata.get("msg", "geçersiz değer"))


async def http_hatasi(_istek: Request, hata) -> JSONResponse:
    """401/403/404/409/503 gibi yanıtlar da utf-8 karakter kümesiyle döner."""
    return UTF8JSONResponse(status_code=hata.status_code, content={"detail": hata.detail},
                            headers=getattr(hata, "headers", None))


async def dogrulama_hatasi(_istek: Request, hata: RequestValidationError) -> JSONResponse:
    """422 yanıtı: her hata için alan adı ve Türkçe ileti."""
    hatalar = []
    for h in hata.errors():
        alan = ".".join(str(p) for p in h.get("loc", ()) if p != "body") or "gövde"
        hatalar.append({"alan": alan, "ileti": _ileti(h)})
    ozet = "; ".join(f"{h['alan']}: {h['ileti']}" for h in hatalar)
    return UTF8JSONResponse(status_code=422, content={"detail": f"Girdi hatalı – {ozet}", "hatalar": hatalar})
