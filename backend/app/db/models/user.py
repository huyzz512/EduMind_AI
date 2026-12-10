from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import new_id


class User(Base):
    """Người dùng; Bước 4 mới viết API đăng ký/đăng nhập."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)

    # CHỈ lưu password_hash (bcrypt/argon2), TUYỆT ĐỐI không lưu mật khẩu gốc.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # ROLE do backend quan ly, /register khong duoc tu gan quyen admin.
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="user", server_default="user"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    documents: Mapped[list["Document"]] = relationship(back_populates="owner")
