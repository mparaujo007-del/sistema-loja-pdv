"""Public registration never accepts privilege flags or precomputed hashes."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class UserRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=150, pattern=r"\S")
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)
