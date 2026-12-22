import questionary


class ConsoleOutput:
    def write(self, line: str) -> None:
        print(line)


class QuestionaryPrompt:
    def confirm(self, message: str) -> bool:
        return bool(questionary.confirm(message, default=False).ask())


class AutoYesPrompt:
    def confirm(self, message: str) -> bool:
        return True
