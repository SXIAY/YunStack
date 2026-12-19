import json

from app.agent.quiz_capability import QuizCapabilityService
from app.agent.repositories import InMemoryQuizRepository
from app.schema import CourseQuizGradeRequest, CourseQuizRequest


class FakeTextGenerator:
    def generate_text(self, prompt: str, message: str) -> str:
        return json.dumps(
            {
                "question_type": "single_choice",
                "question": "RPM 中用于列出已安装软件包的选项是什么？",
                "options": {
                    "A": "-qa",
                    "B": "-ivh",
                    "C": "-e",
                    "D": "-Uvh",
                },
                "reference_answer": "A",
                "explanation": "-qa 中的 a 表示 all，可列出所有已安装的软件包。",
            },
            ensure_ascii=False,
        )


def make_quiz_service(monkeypatch):
    repository = InMemoryQuizRepository()
    service = QuizCapabilityService(
        text_generator=FakeTextGenerator(),
        quiz_repository=repository,
    )
    # 单测不访问真实课件检索或模型服务。
    monkeypatch.setattr(service, "_quiz_message", lambda request: "测试课件内容")
    return service, repository


def test_generated_quiz_does_not_expose_answer_or_explanation(monkeypatch):
    service, repository = make_quiz_service(monkeypatch)

    response = service.generate(CourseQuizRequest(topic="RPM"))
    public_payload = response.model_dump(exclude_none=True)
    saved_draft = repository.get(response.quiz_id)

    assert "reference_answer" not in public_payload
    assert "explanation" not in public_payload
    assert "correct_answer" not in public_payload
    assert saved_draft is not None
    assert saved_draft.reference_answer == "A"
    assert saved_draft.explanation.startswith("-qa")


def test_wrong_answer_returns_correct_answer_and_explanation(monkeypatch):
    service, _ = make_quiz_service(monkeypatch)
    quiz = service.generate(CourseQuizRequest(topic="RPM"))

    grade = service.grade(
        CourseQuizGradeRequest(quiz_id=quiz.quiz_id, answer="B")
    )

    assert grade.correct is False
    assert grade.correct_answer == "A"
    assert grade.explanation == "-qa 中的 a 表示 all，可列出所有已安装的软件包。"
    assert grade.model_dump(exclude_none=True) == {
        "quiz_id": quiz.quiz_id,
        "correct": False,
        "correct_answer": "A",
        "explanation": "-qa 中的 a 表示 all，可列出所有已安装的软件包。",
    }


def test_correct_answer_does_not_return_answer_or_explanation(monkeypatch):
    service, _ = make_quiz_service(monkeypatch)
    quiz = service.generate(CourseQuizRequest(topic="RPM"))

    grade = service.grade(
        CourseQuizGradeRequest(quiz_id=quiz.quiz_id, answer="A")
    )

    assert grade.correct is True
    assert grade.model_dump(exclude_none=True) == {
        "quiz_id": quiz.quiz_id,
        "correct": True,
    }
