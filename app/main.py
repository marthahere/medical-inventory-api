from fastapi import FastAPI

app = FastAPI(title="Medical Inventory API")

# render pings this to check the app is up
@app.get("/health")
def health():
    return {"status": "ok"}
