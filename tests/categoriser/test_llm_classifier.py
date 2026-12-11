from paisa_pilot.categoriser import Category, Item
from paisa_pilot.llm_classifier import INSTRUCTIONS, Label, Labels, make_classifier


class FakeStructuredModel:
    """Stands in for ChatOpenAI(...).with_structured_output(Labels). Never calls OpenAI."""

    def __init__(self, reply: Labels):
        self.reply = reply
        self.messages = []

    def invoke(self, messages):
        self.messages = messages
        return self.reply


def test_answers_are_returned_by_id():
    model = FakeStructuredModel(Labels(labels=[Label(id=7, category=Category.FOOD)]))

    answers = make_classifier(model)([Item(7, "debit", "UPI/DR/XXXX1234/TEA STALL")])

    assert answers == {7: Category.FOOD}


def test_ids_the_model_made_up_are_ignored():
    model = FakeStructuredModel(
        Labels(labels=[Label(id=7, category=Category.FOOD), Label(id=99, category=Category.RENT)])
    )

    answers = make_classifier(model)([Item(7, "debit", "TEA STALL")])

    assert answers == {7: Category.FOOD}


def test_the_prompt_lists_every_category_and_every_item():
    model = FakeStructuredModel(Labels(labels=[]))

    make_classifier(model)([Item(1, "debit", "TEA STALL"), Item(2, "credit", "ACME LTD")])

    instructions, lines = (message.content for message in model.messages)
    assert all(f"{category.value}:" in instructions for category in Category)
    assert lines == "1 | debit | TEA STALL\n2 | credit | ACME LTD"


def test_instructions_list_every_category():
    for category in Category:
        assert f"\n{category.value}:" in INSTRUCTIONS
