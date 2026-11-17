from bench.questions import QUESTIONS_FILE, build_questions, render


def main() -> None:
    QUESTIONS_FILE.write_text(render(build_questions()))


main()
