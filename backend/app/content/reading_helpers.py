"""Small helpers that keep the reading tests readable."""

TFNG = ("Do the following statements agree with the information given in the passage? "
        "Choose TRUE if the statement agrees with the information, FALSE if it contradicts it, "
        "or NOT GIVEN if there is no information on this.")
YNNG = ("Do the following statements agree with the views of the writer? Choose YES if the statement agrees with the "
        "writer's views, NO if it contradicts them, or NOT GIVEN if it is impossible to say what the writer thinks.")


def paras(**texts):
    return [{"label": label, "text": text} for label, text in texts.items()]


def q(n, prompt, answer, explanation, options=None):
    item = {"n": n, "prompt": prompt, "answers": answer if isinstance(answer, list) else [answer], "explanation": explanation}
    if options:
        item["options"] = options
    return item


def group(key, type_, instruction, questions, **extra):
    return {"key": key, "type": type_, "instruction": instruction, "questions": questions, **extra}
