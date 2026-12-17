from typing import Annotated
from pydantic import BaseModel, EmailStr, Field, StringConstraints

class RegisterIn(BaseModel):
    email: EmailStr
    # bcrypt ignores anything past 72 characters and capping it here avoids a surprise
    password: str = Field(min_length=8, max_length=72)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

# trims spaces first so "  " counts as empty
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]

class SupplyIn(BaseModel):
    name: Name
    unit: Unit
