from fastapi import APIRouter

router = APIRouter(prefix="/api/demo_extension")


@router.get("/ping")
def ping():
    return {"module": "demo_extension"}
