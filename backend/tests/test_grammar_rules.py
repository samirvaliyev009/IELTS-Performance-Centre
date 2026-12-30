"""The offline checker must fix typical learner errors and must stay silent on correct English."""
import pytest

from app.content import listening_1, listening_2, reading_academic_1, reading_academic_2, reading_general, speaking_part1, speaking_part2_a, speaking_part2_b
from app.content import writing_task1, writing_task2_a, writing_task2_b
from app.services import grammar_rules

CASES = [
    ("She don't like coffee.", "She doesn't like coffee."),
    ("He is agree with me.", "He agrees with me."),
    ("I am agree with this opinion.", "I agree with this opinion."),
    ("People has many problems.", "People have many problems."),
    ("There is many reasons.", "There are many reasons."),
    ("There have a park near my house.", "There is a park near my house."),
    ("It depend on the weather.", "It depends on the weather."),
    ("One of the main reason is money.", "One of the main reasons is money."),
    ("I have two brother and many friend.", "I have two brothers and many friends."),
    ("He gave me many advices.", "He gave me much advice."),
    ("I am student at a university.", "I am a student at a university."),
    ("Most of people prefer cars.", "Most people prefer cars."),
    ("We discussed about the problem.", "We discussed the problem."),
    ("It depends from the person.", "It depends on the person."),
    ("I like listening music.", "I like listening to music."),
    ("I am good in English.", "I am good at English."),
    ("I am interested about history.", "I am interested in history."),
    ("In the other hand, it is cheap.", "On the other hand, it is cheap."),
    ("I went to home early.", "I went home early."),
    ("We often go to shopping.", "We often go shopping."),
    ("They can to help us.", "They can help us."),
    ("You should going now.", "You should go now."),
    ("He can speaks three languages.", "He can speak three languages."),
    ("I didn't went there.", "I didn't go there."),
    ("I enjoy to read novels.", "I enjoy reading novels."),
    ("I look forward to meet you.", "I look forward to meeting you."),
    ("They decided going abroad.", "They decided to go abroad."),
    ("I want learn Spanish.", "I want to learn Spanish."),
    ("My parents made me to study.", "My parents made me study."),
    ("I came here for learn English.", "I came here to learn English."),
    ("I spend a lot of time for reading.", "I spend a lot of time reading."),
    ("I live here for five years.", "I have lived here for five years."),
    ("I am learning English for three years.", "I have been learning English for three years."),
    ("I have visited Rome last year.", "I visited Rome last year."),
    ("I have went to London.", "I have gone to London."),
    ("I born in Baku.", "I was born in Baku."),
    ("I have 25 years old.", "I am 25 years old."),
    ("The bridge was build in 1990.", "The bridge was built in 1990."),
    ("The accident was happened yesterday.", "The accident happened yesterday."),
    ("If it will rain, we will stay.", "If it rains, we will stay."),
    ("If I would have more time, I would travel.", "If I had more time, I would travel."),
    ("I wish I can fly.", "I wish I could fly."),
    ("He said me the answer.", "He told me the answer."),
    ("Although it is expensive, but people buy it.", "Although it is expensive, people buy it."),
    ("Because of it is cheap, people buy it.", "Because it is cheap, people buy it."),
    ("People which live here are kind.", "People who live here are kind."),
    ("I very like football.", "I really like football."),
    ("This is more better.", "This is better."),
    ("It is cheaper then before.", "It is cheaper than before."),
    ("According to me, it is wrong.", "In my opinion, it is wrong."),
    ("I made many photos and made a photo.", "I made many photos and took a photo."),
    ("There was a strong rain.", "There was a heavy rain."),
    ("It was a honest answer in an university.", "It was an honest answer in a university."),
    ("Everyone have a phone.", "Everyone has a phone."),
    ("My brother work in a bank.", "My brother works in a bank."),
    ("I use to play chess.", "I used to play chess."),
    ("They loose their money.", "They lose their money."),
    ("Prices rose, however they fell later.", "Prices rose; however, they fell later."),
    ("Moreover it is cheap.", "Moreover, it is cheap."),
    ("Yesterday I go to the cinema with my friend.", "Yesterday I went to the cinema with my friend."),
    ("I have been in London last year.", "I was in London last year."),
    ("I have visited there two years ago.", "I visited there two years ago."),
    ("I am studying at the university since three years.", "I have been studying at the university for three years."),
    ("He has lived here since ten years.", "He has lived here for ten years."),
    ("I want that he comes with us.", "I want him to come with us."),
    ("One of my friend lives in Germany.", "One of my friends lives in Germany."),
    ("This are my books.", "These are my books."),
    ("She is married with a doctor.", "She is married to a doctor."),
    ("The traffic are terrible in the city.", "The traffic is terrible in the city."),
    ("Technology help people to communicate.", "Technology helps people to communicate."),
    ("The government should to invest more money.", "The government should invest more money."),
    ("There are a lot of traffic.", "There is a lot of traffic."),
    ("People should spent more time with family.", "People should spend more time with family."),
    ("My city is most beautiful in the country.", "My city is the most beautiful in the country."),
    ("I usually wake up in 7 o'clock.", "I usually wake up at 7 o'clock."),
    ("I was born at 1998.", "I was born in 1998."),
    ("City life is more expensive then village life.", "City life is more expensive than village life."),
    ("Me and my friend go to the gym.", "My friend and I go to the gym."),
    ("A lot of peoples like it.", "A lot of people like it."),
    ("She is more tall than me.", "She is taller than me."),
    ("The internet make life easier.", "The internet makes life easier."),
    ("It is very beautiful city and people is friendly.", "It is a very beautiful city and people are friendly."),
    ("Firstly, young pupils is tired after lessons.", "Firstly, young pupils are tired after lessons."),
    ("He goes to bed late and he sleep badly.", "He goes to bed late and he sleeps badly."),
    ("This are a serious problem for his health.", "This is a serious problem for his health."),
    ("Homework do not always improve results.", "Homework does not always improve results."),
    ("Many researchs show this.", "A lot of research shows this."),
    ("My brother have six lessons every day.", "My brother has six lessons every day."),
    ("It is important problem.", "It is an important problem."),
    ("Mobile phones is expensive.", "Mobile phones are expensive."),
    ("In my city have many parks.", "In my city there are many parks."),
]


@pytest.mark.parametrize("wrong, right", CASES)
def test_corrects_learner_error(wrong, right):
    assert grammar_rules.apply_corrections(wrong, grammar_rules.check(wrong)) == right


CORRECT = """She is married with two children. This is a problem that many cities have. I have visited London since then. The indigenous peoples of the region are proud.
The government will have to act. Let the government help people. Will technology help people? Does this make sense? Can education help? It is most important in the end that people vote.
Politicians and the government have promised change. He has worked here since 2010. I have been to London twice. We met in 2010 and have been friends for ten years. People who use technology have more free time.
The effects of pollution are very serious. The noise and the traffic are terrible. Prices stood at 2010 levels. The number remained stable at 2010 units. I want that book. They will have gone by then.
The money spent on education helps. He should be told. This might make a difference. It could have been worse. The information I have is useful. I would rather technology were simpler. In 7 days we leave. That does not help.
He arrives in 10 minutes. What students need is time. Communication between teachers, parents and children is important. Living with friends is cheap. Ten years is a long time. The number of cars is rising. One of the reasons is money.
Learning about other countries is fun. The cost of phones was high. Having two jobs is hard. That is good news. This is good family life. Every student and teacher has a phone. The gap between teachers and students is wide. A job that students like is rare. If it rains and he comes, we stay. Did he sleep well?
He helped her and she passed. I made him laugh and she saw it. My friend, like most students, is busy. The problem with big cities is noise. A family with children is happy. His idea was a good one. What makes a good friend? Homework that schools set is useful. This year is different. It was great fun. The best way to help students is practice. Me and you are friends. The more tall buildings there are, the darker the streets. She has known him for years. One of my friend's cars is red. I have finished the book you gave me last year.""".replace("\n", " ")


def test_silent_on_tricky_correct_sentences():
    alarms = [(f["original"], f["corrected"]) for f in grammar_rules.check(CORRECT)]
    assert alarms == []


def bundled_texts():
    for answers in speaking_part1.PART1.values():
        yield from (model for _, model in answers)
    for cue in speaking_part2_a.CUES_A + speaking_part2_b.CUES_B:
        yield cue["model"]
        yield from (model for _, model in cue["part3"])
    for item in writing_task1.ACADEMIC + writing_task1.GENERAL + writing_task2_a.ESSAYS_A + writing_task2_b.ESSAYS_B:
        yield item["model"]
    for test in (reading_academic_1.ACADEMIC_1, reading_academic_2.ACADEMIC_2, reading_general.GENERAL_1, reading_general.GENERAL_2):
        for section in test["sections"]:
            yield from (p["text"] for p in section["paragraphs"])
    for test in (listening_1.TEST_1, listening_2.TEST_2):
        for section in test["sections"]:
            yield from (line[1] for line in section["script"] if line[0] != "PAUSE")


def test_no_false_alarm_in_correct_english():
    alarms = [(f["original"], f["corrected"]) for text in bundled_texts() for f in grammar_rules.check(text)]
    assert alarms == []


def test_spoken_text_ignores_punctuation_rules():
    assert grammar_rules.check("moreover i think it is good", spoken=True) == []
