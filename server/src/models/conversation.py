from pydantic import BaseModel, Field, field_validator


class ChatMessage(BaseModel):
    request_id: str = Field(min_length=1, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    message: str = Field(min_length=1, max_length=2000)
    clue_ids: list[str] = Field(default_factory=list, max_length=3)

    @field_validator('message')
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError('请输入消息')
        return value.strip()

    @field_validator('clue_ids')
    @classmethod
    def distinct(cls, value):
        if len(set(value)) != len(value) or any(len(item) > 80 for item in value):
            raise ValueError('请选择不同的已记录证据')
        return value
