from fastapi import APIRouter

from babylanguage.api import auth, extraction, learning, profiles, program, vocabulary

router = APIRouter(prefix="/api")
for module in (auth, profiles, vocabulary, extraction, learning, program):
    router.include_router(module.router)
