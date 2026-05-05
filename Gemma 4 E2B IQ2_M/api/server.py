import os, time, logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

MODEL_PATH  = os.getenv("MODEL_PATH",  "/app/model/gemma.gguf")
N_CTX       = int(os.getenv("N_CTX",      "2048"))
N_THREADS   = int(os.getenv("N_THREADS",  "4"))
MAX_TOKENS  = int(os.getenv("MAX_TOKENS", "512"))
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")

llm = None

def load_model():
    global llm
    if not Path(MODEL_PATH).exists():
        log.warning("Model not found!")
        return
    from llama_cpp import Llama
    log.info(f"Loading model from {MODEL_PATH} ...")
    llm = Llama(model_path=MODEL_PATH, n_ctx=N_CTX, n_threads=N_THREADS, verbose=False)
    log.info("Model loaded ✅")

@asynccontextmanager
async def lifespan(app: FastAPI):
    load_model()
    yield

app = FastAPI(title="Gemma 4 Chat", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class ChatRequest(BaseModel):
    prompt: str
    max_tokens: int = MAX_TOKENS
    temperature: float = 0.7
    system_prompt: str = "You are a helpful assistant."

@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": llm is not None, "environment": ENVIRONMENT}

@app.get("/info")
def info():
    return {"environment": ENVIRONMENT}

@app.post("/chat")
def chat(req: ChatRequest):
    if llm is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    # Gemma 4 uses chat template via llama_cpp directly
    messages = [
        {"role": "system", "content": req.system_prompt},
        {"role": "user",   "content": req.prompt}
    ]

    try:
        t0 = time.time()
        out = llm.create_chat_completion(
            messages=messages,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            stop=["<end_of_turn>", "<eos>"]
        )
        response = out["choices"][0]["message"]["content"].strip()
        tokens   = out["usage"]["total_tokens"]
        return {"response": response,
                "tokens_used": tokens,
                "latency_ms": round((time.time() - t0) * 1000, 2),
                "environment": ENVIRONMENT}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

app.mount("/static", StaticFiles(directory="/app/ui"), name="static")

@app.get("/")
def ui():
    return FileResponse("/app/ui/index.html")
