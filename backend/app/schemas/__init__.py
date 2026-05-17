from datetime import datetime
from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: int
    name: str
    file_type: str
    status: str
    error_msg: str = ""
    uploaded_at: datetime

    class Config:
        from_attributes = True


class MindMapNode(BaseModel):
    title: str
    children: list["MindMapNode"] = []


class MindMapOut(BaseModel):
    id: int
    doc_id: int
    data: MindMapNode


class QuizQuestion(BaseModel):
    type: str
    question: str
    options: list[str] = []
    answer: str
    explanation: str = ""


class QuizGenerateIn(BaseModel):
    doc_id: int | None = None
    doc_ids: list[int] | None = None
    num_questions: int = 5
    types: list[str] = ["single_choice"]

    def resolved_doc_ids(self) -> list[int]:
        if self.doc_ids:
            return self.doc_ids
        if self.doc_id is not None:
            return [self.doc_id]
        return []


class QuizOut(BaseModel):
    id: int
    doc_id: int
    title: str
    questions: list[QuizQuestion]


class QuizSubmitIn(BaseModel):
    answers: list[str]


class ChatMessageIn(BaseModel):
    content: str

    def user_query_for_retrieval(self) -> str:
        return self.content


class ConversationCreateIn(BaseModel):
    doc_ids: list[int]
    title: str = "新会话"
