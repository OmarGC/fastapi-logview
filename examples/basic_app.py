from fastapi import FastAPI

from fastapi_logview import get_log, setup_fastapi_logview
# from fastapi_logview.security import basic_auth_dependency

app = FastAPI(title="FastAPI Logview Example")

setup_fastapi_logview(
    app,
    service_name="payments-api",
    environment="dev",
    mount_path="/logs",
    display_timezone="America/Mexico_City",
    # enable_ui=False,  # useful for production if you only want logging core
    # viewer_auth_dependency=basic_auth_dependency(username="admin", password="secret"),
)

logger = get_log("payments")


@app.get("/health")
def health() -> dict[str, str]:
    logger.info("hello endpoint called")
    logger.info("health check", trace_id="trace-health", user_id=12)
    return {"status": "ok"}


@app.get("/pay/{payment_id}")
def pay(payment_id: str, amount: int = 100) -> dict[str, str | int]:
    logger.info("payment started", payment_id=payment_id, amount=amount)
    if amount > 300:
        logger.error("payment rejected", payment_id=payment_id, amount=amount)
        return {"status": "rejected", "amount": amount}
    logger.info("payment approved", payment_id=payment_id, amount=amount)
    return {"status": "approved", "amount": amount}
