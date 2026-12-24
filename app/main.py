import os

from fastapi import FastAPI


def create_app() -> FastAPI:
    service = FastAPI(title="Local CI/CD Lab")
    version = os.getenv("APP_VERSION", "dev")

    @service.get("/")
    def root():
        return {"message": "Hello from version 1", "version": version}

    @service.get("/health")
    def health():
        return {"status": "ok"}

    @service.get("/version")
    def build_version():
        return {"version": version}

    return service


app = create_app()
