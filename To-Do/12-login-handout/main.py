import os

from fastapi import FastAPI

app = FastAPI()


# simple endpoint test locally + later with fastapi container
@app.get('/')
def test():
    return {"test": "<=|-_-|=>"} 

# test/check env variables
@app.get("/test-env")
def test_env():
    return {"env_test": os.getenv("ENV_TEST", "ENV_TEST is missing")}    