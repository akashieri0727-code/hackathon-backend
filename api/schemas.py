from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    age: int = Field(ge=0, le=150)


class UserResponse(UserCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
