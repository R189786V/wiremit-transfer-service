from decimal import Decimal
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.database import get_connection
from app.fee import calculate_fee

app = FastAPI(title="Wiremit Transfers Service")

MIN_AMOUNT = Decimal("10")
MAX_AMOUNT = Decimal("1000")
STATUSES = ("PENDING", "PAID", "FAILED", "CANCELLED")
MAX_ID = 2_147_483_647  # largest value of a PostgreSQL INTEGER

PathId = Annotated[int, Path(ge=1, le=MAX_ID)]


class TransferIn(BaseModel):
    customerId: int = Field(ge=1, le=MAX_ID)
    recipientId: int = Field(ge=1, le=MAX_ID)
    amount: Decimal

    @field_validator("amount", mode="before")
    @classmethod
    def amount_from_json(cls, value):
        # JSON numbers arrive as floats. Go through str so 66.67 stays exactly 66.67.
        if isinstance(value, bool):
            raise ValueError("must be a number")
        if isinstance(value, float):
            return Decimal(str(value))
        return value


def to_json(row):
    """Turn a database row into the JSON we return. Money is sent as strings."""
    return {
        "id": row["id"],
        "customerId": row["customer_id"],
        "recipientId": row["recipient_id"],
        "amount": str(row["amount"]),
        "fee": str(row["fee"]),
        "total": str(row["total"]),
        "status": row["status"],
        "createdAt": row["created_at"].isoformat(),
    }


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # FastAPI uses 422 by default. The brief asks for 400 with a clear message.
    messages = []
    for err in exc.errors():
        field = ".".join(str(part) for part in err["loc"] if part != "body")
        messages.append(f"{field}: {err['msg']}" if field else err["msg"])
    return JSONResponse(status_code=400, content={"detail": "; ".join(messages)})


@app.get("/health")
def health():
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ok"}


@app.post("/transfers", status_code=201)
def create_transfer(body: TransferIn):
    amount = body.amount
    if not amount.is_finite():
        raise HTTPException(status_code=400, detail="amount must be a valid number")
    if amount.as_tuple().exponent < -2:
        raise HTTPException(
            status_code=400, detail="amount must have at most 2 decimal places"
        )
    if amount < MIN_AMOUNT or amount > MAX_AMOUNT:
        raise HTTPException(
            status_code=400, detail="amount must be between 10 and 1000 USD"
        )
    amount = amount.quantize(Decimal("0.01"))

    with get_connection() as conn:
        customer = conn.execute(
            "SELECT id FROM customers WHERE id = %s", (body.customerId,)
        ).fetchone()
        if customer is None:
            raise HTTPException(status_code=400, detail="customer does not exist")

        recipient = conn.execute(
            "SELECT customer_id FROM recipients WHERE id = %s", (body.recipientId,)
        ).fetchone()
        if recipient is None:
            raise HTTPException(status_code=400, detail="recipient does not exist")
        if recipient["customer_id"] != body.customerId:
            raise HTTPException(
                status_code=400, detail="recipient does not belong to this customer"
            )

        fee = calculate_fee(amount)
        total = amount + fee
        row = conn.execute(
            """
            INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status)
            VALUES (%s, %s, %s, %s, %s, 'PENDING')
            RETURNING *
            """,
            (body.customerId, body.recipientId, amount, fee, total),
        ).fetchone()
    return to_json(row)


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: PathId):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM transfers WHERE id = %s", (transfer_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="transfer not found")
    return to_json(row)


@app.patch("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: PathId):
    with get_connection() as conn:
        # One atomic statement: only a PENDING row can change, so two requests
        # cancelling at the same time cannot both succeed.
        row = conn.execute(
            """
            UPDATE transfers SET status = 'CANCELLED'
            WHERE id = %s AND status = 'PENDING'
            RETURNING *
            """,
            (transfer_id,),
        ).fetchone()
        if row is not None:
            return to_json(row)
        existing = conn.execute(
            "SELECT status FROM transfers WHERE id = %s", (transfer_id,)
        ).fetchone()
    if existing is None:
        raise HTTPException(status_code=404, detail="transfer not found")
    raise HTTPException(
        status_code=409,
        detail=f"transfer is {existing['status']}; only PENDING transfers can be cancelled",
    )


@app.get("/customers/{customer_id}/transfers")
def list_customer_transfers(customer_id: PathId, status: str | None = None):
    if status is not None:
        status = status.upper()
        if status not in STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"status must be one of: {', '.join(STATUSES)}",
            )

    with get_connection() as conn:
        customer = conn.execute(
            "SELECT id FROM customers WHERE id = %s", (customer_id,)
        ).fetchone()
        if customer is None:
            raise HTTPException(status_code=404, detail="customer not found")

        sql = "SELECT * FROM transfers WHERE customer_id = %s"
        params = [customer_id]
        if status is not None:
            sql += " AND status = %s"
            params.append(status)
        sql += " ORDER BY created_at DESC, id DESC"
        rows = conn.execute(sql, params).fetchall()
    return [to_json(row) for row in rows]
