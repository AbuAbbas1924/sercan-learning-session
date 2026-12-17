import os

from engine import async_engine
from fastapi import FastAPI
from sqlalchemy import text

app = FastAPI()


# simple endpoint test locally + later with fastapi container
@app.get('/')
def test():
    return {"test": "<=|-_-|=>"} 

# test/check env variables
@app.get("/test-env")
def test_env():
    return {"env_test": os.getenv("ENV_TEST", "ENV_TEST is missing")}    

# test db-connection
@app.get("/test-db")
async def test_db():
    async with async_engine.connect() as conn:
        result = await conn.execute(text("SELECT 1"))
        return {"database_ok": result.scalar_one() == 1}