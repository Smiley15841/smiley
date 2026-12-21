from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str


class UserOut(BaseModel):
    id: str
    email: str | None = None
