import csv
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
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


class StudentData(BaseModel):
    last_name: str = Field(min_length=1)
    first_name: str = Field(min_length=1)
    faculty: str = Field(min_length=1)
    course: str = Field(min_length=1)
    grade: int = Field(ge=0, le=100)


class StudentResponse(StudentData):
    id: int

    model_config = {"from_attributes": True}


class StudentRepository:
    def __init__(self, database_engine):
        self.engine = database_engine

    def get_all(self):
        with Session(self.engine) as session:
            return list(session.scalars(select(Student).order_by(Student.id)))

    def get_by_id(self, student_id):
        with Session(self.engine) as session:
            return session.get(Student, student_id)

    def add(self, data):
        with Session(self.engine) as session:
            student = Student(**data.model_dump())
            session.add(student)
            session.commit()
            session.refresh(student)
            return student

    def update(self, student_id, data):
        with Session(self.engine) as session:
            student = session.get(Student, student_id)
            if student is None:
                return None
            for field, value in data.model_dump().items():
                setattr(student, field, value)
            session.commit()
            session.refresh(student)
            return student

    def delete(self, student_id):
        with Session(self.engine) as session:
            student = session.get(Student, student_id)
            if student is None:
                return False
            session.delete(student)
            session.commit()
            return True

    def load_from_csv(self, file_path):
        with open(file_path, encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            with Session(self.engine) as session:
                for row in reader:
                    session.add(Student(
                        last_name=row["Фамилия"],
                        first_name=row["Имя"],
                        faculty=row["Факультет"],
                        course=row["Курс"],
                        grade=int(row["Оценка"]),
                    ))
                session.commit()


Base.metadata.create_all(engine)
repository = StudentRepository(engine)

with Session(engine) as session:
    has_students = session.scalar(select(Student.id).limit(1)) is not None
if not has_students and (BASE_DIR / "students.csv").exists():
    repository.load_from_csv(BASE_DIR / "students.csv")

app = FastAPI(title="Students CRUD API")


@app.get("/students", response_model=list[StudentResponse])
def get_students():
    return repository.get_all()


@app.get("/students/{student_id}", response_model=StudentResponse)
def get_student(student_id: int):
    student = repository.get_by_id(student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Студент не найден")
    return student


@app.post("/students", response_model=StudentResponse, status_code=201)
def create_student(data: StudentData):
    return repository.add(data)


@app.put("/students/{student_id}", response_model=StudentResponse)
def update_student(student_id: int, data: StudentData):
    student = repository.update(student_id, data)
    if student is None:
        raise HTTPException(status_code=404, detail="Студент не найден")
    return student


@app.delete("/students/{student_id}", status_code=204)
def delete_student(student_id: int):
    if not repository.delete(student_id):
        raise HTTPException(status_code=404, detail="Студент не найден")

