from pydantic import BaseModel, ConfigDict


class APIRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
