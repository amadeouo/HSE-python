import hashlib
import os
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'students.db'}")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


class Base(DeclarativeBase):
    pass


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    last_name: Mapped[str] = mapped_column(String)
    first_name: Mapped[str] = mapped_column(String)
    faculty: Mapped[str] = mapped_column(String)
    course: Mapped[str] = mapped_column(String)
    grade: Mapped[int] = mapped_column(Integer)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String, unique=True)
    password_hash: Mapped[str] = mapped_column(String)


class StudentData(BaseModel):
    last_name: str = Field(min_length=1)
    first_name: str = Field(min_length=1)
    faculty: str = Field(min_length=1)
    course: str = Field(min_length=1)
    grade: int = Field(ge=0, le=100)


class StudentResponse(StudentData):
    id: int
    model_config = {"from_attributes": True}


class RegistrationData(BaseModel):
    username: str = Field(min_length=3)
    password: str = Field(min_length=4)


class UserResponse(BaseModel):
    id: int
    username: str

    model_config = {"from_attributes": True}


active_users: set[int] = set()


def make_password_hash(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def get_current_user(x_user_id: int | None = Header(default=None)) -> User:
    if x_user_id is None or x_user_id not in active_users:
        raise HTTPException(status_code=401, detail="Нужно войти в систему")
    with Session(engine) as session:
        user = session.get(User, x_user_id)
        if user is None:
            active_users.discard(x_user_id)
            raise HTTPException(status_code=401, detail="Пользователь не найден")
        return user


auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/register", response_model=UserResponse, status_code=201)
def register(data: RegistrationData):
    with Session(engine) as session:
        if session.scalar(select(User).where(User.username == data.username)):
            raise HTTPException(status_code=409, detail="Такой пользователь уже существует")
        user = User(username=data.username, password_hash=make_password_hash(data.password))
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


@auth_router.post("/login", response_model=UserResponse)
def login(data: RegistrationData):
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.username == data.username))
        if user is None or user.password_hash != make_password_hash(data.password):
            raise HTTPException(status_code=401, detail="Неверный логин или пароль")
        active_users.add(user.id)
        return user


@auth_router.post("/logout")
def logout(user: User = Depends(get_current_user)):
    active_users.discard(user.id)
    return {"message": "Выход выполнен"}


app = FastAPI(title="Students CRUD API with authentication")
app.include_router(auth_router)


@app.get("/students", response_model=list[StudentResponse])
def get_students(_: User = Depends(get_current_user)):
    with Session(engine) as session:
        return list(session.scalars(select(Student).order_by(Student.id)))


@app.get("/students/{student_id}", response_model=StudentResponse)
def get_student(student_id: int, _: User = Depends(get_current_user)):
    with Session(engine) as session:
        student = session.get(Student, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Студент не найден")
        return student


@app.post("/students", response_model=StudentResponse, status_code=201)
def create_student(data: StudentData, _: User = Depends(get_current_user)):
    with Session(engine) as session:
        student = Student(**data.model_dump())
        session.add(student)
        session.commit()
        session.refresh(student)
        return student


@app.put("/students/{student_id}", response_model=StudentResponse)
def update_student(student_id: int, data: StudentData, _: User = Depends(get_current_user)):
    with Session(engine) as session:
        student = session.get(Student, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Студент не найден")
        for field, value in data.model_dump().items():
            setattr(student, field, value)
        session.commit()
        session.refresh(student)
        return student


@app.delete("/students/{student_id}", status_code=204)
def delete_student(student_id: int, _: User = Depends(get_current_user)):
    with Session(engine) as session:
        student = session.get(Student, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Студент не найден")
        session.delete(student)
        session.commit()


Base.metadata.create_all(engine)
