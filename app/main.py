import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import expenses, exports, reimbursements, splits, users
from app.db import init_db


def create_app(db_path: str) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db(db_path)
        yield

    api = FastAPI(title="Expenses", lifespan=lifespan)
    api.state.db_path = db_path
    api.include_router(users.router)
    api.include_router(expenses.router)
    api.include_router(splits.router)
    api.include_router(exports.router)
    api.include_router(reimbursements.router)

    @api.get("/health")
    def health():
        return {"status": "ok"}

    return api


app = create_app(os.environ.get("EXPENSES_DB", "./expenses.db"))
