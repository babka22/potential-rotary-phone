"""Точка входа веб-сервера (FastAPI): маршруты и валидация."""
import re
 
import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
 
import config
from signal_processor import process_biosignal
 
app = FastAPI(
    title="Universal Bio-Signal Processing Server",
    description="REST API для фильтрации и извлечения параметров физиологических сигналов "
                "(вариант 25: ЭКГ, Баттерворт 0.5-100 Гц + скользящее среднее, R-пики, SDNN/RMSSD).",
)
 
 
@app.get("/", summary="Проверка работоспособности")
def health():
    return {"status": "success", "service": app.title}
 
 
@app.post("/analyze", summary="Обработать загруженный файл сигнала")
async def analyze_signal(
    file: UploadFile = File(..., description="Файл .txt или .csv с отсчётами сигнала"),
    fs: float = Query(config.DEFAULT_FS, description="Частота дискретизации сигнала, Гц"),
    column: int = Query(0, ge=0, description="Номер столбца с сигналом (с 0), если столбцов несколько"),
):
    if not (file.filename or "").lower().endswith(config.ALLOWED_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Неверный формат файла. Разрешены только .txt и .csv")
    if fs <= 2 * config.BANDPASS_HIGH_HZ:
        raise HTTPException(
            status_code=422,
            detail=f"Частота дискретизации fs={fs} Гц слишком мала для фильтра до "
                   f"{config.BANDPASS_HIGH_HZ} Гц (нужно fs > {2 * config.BANDPASS_HIGH_HZ} Гц)")
 
    try:
        contents = await file.read()
        if len(contents) > config.MAX_FILE_SIZE_BYTES:
            raise ValueError("Файл слишком большой")
        lines = contents.decode("utf-8-sig").strip().splitlines()
        raw_signal = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            parts = re.split(r"[;,\s]+", line)
            raw_signal.append(float(parts[column].replace(",", ".")) if len(parts) > column else None)
        if any(v is None for v in raw_signal):
            raise ValueError(f"В файле есть строки без столбца №{column}")
        if not raw_signal:
            raise ValueError("Файл пуст или не содержит числовых данных")
        if len(raw_signal) < config.MIN_SIGNAL_SECONDS * fs:
            raise ValueError(f"Запись слишком короткая: нужно не менее {config.MIN_SIGNAL_SECONDS} с "
                             f"({int(config.MIN_SIGNAL_SECONDS * fs)} отсчётов)")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Ошибка при парсинге файла: {e}")
 
    analysis_result = process_biosignal(raw_signal, fs=fs)
    return {"status": "success", "fs": fs, **analysis_result}
 
 
if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)