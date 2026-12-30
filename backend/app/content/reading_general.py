"""Original General Training Reading Tests 1 and 2."""
try:
    from .reading_helpers import TFNG, group, q
except ImportError:
    from reading_helpers import TFNG, group, q


def para(label, text, heading=""):
    return {"label": label, "text": text, "heading": heading}


GENERAL_1 = {
"key": "reading-general-1", "title": "General Training Reading Test 1", "ielts_type": "general",
"description": "Everyday notices, workplace information, and the story of the wristwatch.",
"sections": [
{"title": "Short courses and a leisure card", "subtitle": "Two everyday texts",
"paragraphs": [
 para("", "Weekend workshops at Millbrook Arts Centre. All workshops take place on Saturdays unless stated otherwise. Book at reception or on our website.", "Millbrook Arts Centre"),
 para("A", "Never held a needle before? In a single morning you will learn to replace a button, shorten trousers and mend a torn pocket. Bring one item of clothing that needs repairing. Everything else is provided.", "Mend It Yourself"),
 para("B", "Spend a day by the river with professional photographer Dana Holt. Participants must have their own camera and know how to use its manual settings. In bad weather the workshop will be held one week later.", "Light on the Water"),
 para("C", "Children aged seven to eleven make a puppet in the morning and perform a short play for their families at three o'clock. Parents need not stay, but must sign their children in and out.", "Puppet Theatre"),
 para("D", "Learn to make three kinds of fresh pasta and two simple sauces, then sit down together to enjoy the results. Please tell us about any allergies when you book.", "Pasta from Scratch"),
 para("E", "Two Sunday afternoons with calligrapher Amir Rahimi. The first session covers basic strokes, and in the second you will design a card. As the second session builds on the first, places cannot be booked separately.", "Beautiful Letters"),
 para("F", "Thinking of selling what you make? This evening talk explains prices, taxes and online shops. It is free of charge for members, but places must be reserved, because the room holds only thirty people.", "From Hobby to Business"),
 para("", "The Greenfield Card gives residents of the town reduced prices at the swimming pool, the sports hall and both tennis centres. It costs £15 a year, or £8 for full-time students and anyone over 65. Applications can be made online or at the pool. You will need proof of your address, such as an electricity bill that is not more than three months old, and a recent photograph. Cards ordered online arrive by post within ten working days, whereas those requested at the pool are printed while you wait.", "The Greenfield Card"),
 para("", "With the card, adults pay £3.20 for a swim instead of £4.80. Up to two children under the age of five may swim free with each cardholder. The discount does not apply to private lessons or to the café. Tennis courts can be booked up to seven days in advance, while people without a card may book only two days ahead. If you are unable to use a court that you have reserved, please cancel at least four hours before the start, or you will be charged the full price. Lost cards can be replaced for £3. The card is personal and may not be lent to anyone else, including members of your family.", "Using your card"),
],
"groups": [
 group("g1", "matching_information", "Look at the six workshops, A-F. For which workshop are the following statements true? You may use any letter more than once.", [
  q(1, "It may be moved to another date.", "B", "B: 'In bad weather the workshop will be held one week later.'"),
  q(2, "You must attend on more than one day.", "E", "E consists of two Sunday afternoons, and 'places cannot be booked separately'."),
  q(3, "It is unsuitable for complete beginners.", "B", "B: participants must know how to use the camera's 'manual settings'."),
  q(4, "Some people do not have to pay.", "F", "F: 'It is free of charge for members.'"),
  q(5, "It ends with a performance.", "C", "C: children 'perform a short play for their families'."),
  q(6, "You should bring something that is damaged.", "A", "A: 'Bring one item of clothing that needs repairing.'"),
  q(7, "Participants eat a meal together.", "D", "D: 'then sit down together to enjoy the results'.")],
  options=["A", "B", "C", "D", "E", "F"]),
 group("g2", "true_false_not_given", TFNG, [
  q(8, "The Greenfield Card is cheaper for pensioners than for other adults.", "TRUE", "It costs '£8 for full-time students and anyone over 65' instead of £15."),
  q(9, "People who apply at the pool receive their card on the same day.", "TRUE", "'Those requested at the pool are printed while you wait.'"),
  q(10, "Cardholders get a discount on swimming lessons.", "FALSE", "'The discount does not apply to private lessons or to the café.'"),
  q(11, "The tennis centres are open every day of the week.", "NOT GIVEN", "The text explains how to book courts but does not mention opening days."),
  q(12, "People without a card can book a tennis court a week in advance.", "FALSE", "Without a card, people 'may book only two days ahead'."),
  q(13, "There is a charge for cancelling a court on the day before the booking.", "FALSE", "You pay only if you cancel less than 'four hours before the start'."),
  q(14, "A cardholder may lend the card to a husband or wife.", "FALSE", "It 'may not be lent to anyone else, including members of your family'.")]),
]},
{"title": "Information for employees", "subtitle": "Two texts about working at Harlow & Finch",
"paragraphs": [
 para("", "Welcome to Harlow & Finch. This page answers the questions that new employees ask most often during their first few weeks.", "Your first month"),
 para("", "On your first morning, please report to the reception desk at 9.15, where your supervisor will meet you. You will be given a security pass, which must be worn at all times inside the building. By the end of the week you should have completed the online safety course. It takes about forty minutes, and you cannot use any machinery until you have passed it. Each new member of staff is also given a mentor, a more experienced colleague from a different department, who can answer informal questions. Your mentor does not report to your manager on your progress.", "Getting started"),
 para("", "Salaries are paid on the 25th of each month. If your bank details reach us after the 10th, your first payment will be made by cheque. Expenses for travel between our offices are refunded, provided that you send in the original receipts within thirty days. Please note that we do not cover the cost of your daily journey to work, but we do offer an interest-free loan for an annual railway ticket, which is repaid in ten monthly instalments.", "Pay and expenses"),
 para("", "The probation period lasts three months. At the end of it, you will have a meeting with your manager to discuss your performance and to agree on goals for the coming year.", "Probation"),
 para("", "Harlow & Finch recognises that employees sometimes need to change their hours, whether because of family duties, study or other commitments. Anyone who has worked for the company for at least six months may apply, and all applications will be considered seriously.", "Asking for flexible hours"),
 para("", "First, talk informally to your manager, who may be able to suggest a solution straight away. If you wish to make a formal application, complete Form F2, which is available from the personnel department. Explain what change you are asking for and when you would like it to begin. You should also describe any effect that the change could have on your colleagues, and how this could be dealt with. You do not have to give the reason for your request.", "How to apply"),
 para("", "Your manager will arrange a meeting within two weeks. You are welcome to bring a colleague with you. A decision will be sent to you in writing no more than ten days after the meeting. If your request is accepted, there will normally be a trial period of eight weeks, after which the arrangement will be reviewed. If it is refused, you will be told why, and you have fourteen days in which to appeal. A second application cannot be made until twelve months have passed.", "What happens next"),
],
"groups": [
 group("g3", "sentence_completion", "Complete the sentences below. Choose NO MORE THAN TWO WORDS AND/OR A NUMBER from the text for each answer.", [
  q(15, "Employees must wear a {} whenever they are in the building.", ["security pass"], "'You will be given a security pass, which must be worn at all times inside the building.'"),
  q(16, "New staff must pass a safety course before they operate any {}.", ["machinery"], "'You cannot use any machinery until you have passed it.'"),
  q(17, "Informal questions can be answered by a {} from another department.", ["mentor"], "Each new member of staff 'is also given a mentor... from a different department'."),
  q(18, "If your bank details arrive late, you will be paid by {} the first time.", ["cheque"], "'If your bank details reach us after the 10th, your first payment will be made by cheque.'"),
  q(19, "To get travel expenses back, you must send in the {}.", ["original receipts", "receipts"], "'...provided that you send in the original receipts within thirty days'."),
  q(20, "The company can lend you money to buy an annual {}.", ["railway ticket"], "'An interest-free loan for an annual railway ticket.'"),
  q(21, "New employees discuss their performance with a manager after {} months.", ["three", "3"], "'The probation period lasts three months. At the end of it, you will have a meeting with your manager.'")]),
 group("g4", "multiple_choice", "Choose the correct letter, A, B or C.", [
  q(22, "Who can apply for flexible hours?", "B", "'Anyone who has worked for the company for at least six months may apply.'", ["A only employees with children", "B employees who have been there for six months", "C employees who have finished their probation"]),
  q(23, "The application form must include", "C", "'You should also describe any effect that the change could have on your colleagues.'", ["A the reason for the request.", "B a letter from your manager.", "C the possible effects on colleagues."]),
  q(24, "At the meeting, an employee may", "A", "'You are welcome to bring a colleague with you.'", ["A be accompanied by a colleague.", "B receive the final decision.", "C ask for a different manager."]),
  q(25, "What usually happens if a request is accepted?", "B", "'There will normally be a trial period of eight weeks.'", ["A The change becomes permanent at once.", "B The new hours are tested for eight weeks.", "C The employee's salary is reviewed."]),
  q(26, "If a request is refused, the employee", "C", "'You have fourteen days in which to appeal. A second application cannot be made until twelve months have passed.'", ["A will not be given a reason.", "B can apply again after two weeks.", "C can appeal within two weeks."])]),
]},
{"title": "A Watch on the Wrist", "subtitle": "How a piece of jewellery became essential equipment",
"paragraphs": [
 para("A", "At the end of the nineteenth century, no respectable man would have been seen with a watch on his wrist. Men carried their watches in a pocket, attached to a chain, and the wristwatch, or 'wristlet', was regarded as a kind of bracelet for ladies. It was also believed to be a poor timekeeper. The mechanism had to be small, and it was exposed to dust, damp and the constant movement of the arm. Watchmakers of the old school predicted that the fashion would soon pass."),
 para("B", "There was one group of men, however, who had good reason to disagree. Soldiers needed to coordinate their actions to the minute, and they found it awkward to open a coat and pull out a watch while riding a horse or holding a weapon. By the 1880s, some officers were strapping small pocket watches to their arms in home-made leather cups. During the Boer War, which began in 1899, the practice became common among British troops in South Africa, and manufacturers were soon using the soldiers' experience in their advertisements."),
 para("C", "Another early supporter was the Brazilian aviator Alberto Santos-Dumont, a celebrity in the Paris of his day. He complained to his friend Louis Cartier that he could not take his hands off the controls of his flying machine in order to check the time. In 1904, Cartier made him a flat, square watch with a leather strap. It was elegant as well as practical, and a version of it is still on sale. When Parisians saw the famous pilot wearing it, some of them began to wonder whether a wristwatch was really so ridiculous."),
 para("D", "It was the First World War that settled the matter. Attacks were planned to begin at an exact moment, and officers had to synchronise their watches beforehand. The conditions in the trenches also led to improvements. Metal grilles were placed over the glass to prevent it from breaking, and the hands and numbers were painted with a substance containing radium, so that they glowed in the dark. The danger of this material was not understood at the time, and many of the young women who painted the dials in factories later became seriously ill. By 1918, millions of men had grown used to wearing a watch on the wrist, and they went on doing so when they returned home."),
 para("E", "In the decades that followed, the technical objections were answered one by one. In 1926, the firm of Rolex introduced a waterproof case called the Oyster, and in the following year it was worn by Mercedes Gleitze during an attempt to swim the English Channel. The watch was still running perfectly after more than ten hours in cold water, and the company bought the whole front page of a newspaper to say so. Self-winding watches, which are powered by the movements of the wearer's arm, appeared at about the same time. What had once been considered a weakness had been turned into a strength."),
 para("F", "The greatest shock came from Japan. On Christmas Day 1969, Seiko began to sell the first quartz wristwatch, which was controlled by a tiny crystal and a battery and was far more accurate than any mechanical watch. It cost as much as a small car, but prices tumbled within a few years. The Swiss industry, which had taken little interest in the new technology although Swiss engineers had helped to develop it, lost around two thirds of its jobs. It recovered partly by producing the cheap and colourful Swatch, and partly by persuading wealthy customers that an old-fashioned mechanical watch was a work of art."),
 para("G", "Today, almost everyone carries a telephone that shows the time, and many people have gone back to keeping their timepiece in a pocket, just as their great-grandfathers did. Yet the wrist has not been abandoned. A new generation of devices counts our steps, measures our heartbeat and delivers our messages. Nobody seems to think that they look like bracelets for ladies."),
],
"groups": [
 group("g5", "matching_headings", "The text has seven paragraphs, A-G. Choose the correct heading for paragraphs B-G from the list of headings below.", [
  q(27, "Paragraph B", "iii", "It is about soldiers who strapped watches to their arms because this was practical."),
  q(28, "Paragraph C", "vi", "Santos-Dumont, a famous pilot, made the wristwatch acceptable in Paris."),
  q(29, "Paragraph D", "i", "The First World War 'settled the matter' and made wristwatches normal for men."),
  q(30, "Paragraph E", "viii", "Waterproof and self-winding watches solved the technical problems 'one by one'."),
  q(31, "Paragraph F", "ii", "Quartz watches from Japan nearly destroyed the Swiss industry."),
  q(32, "Paragraph G", "v", "It describes phones and new devices for the wrist.")],
  options=["i A war that changed men's habits", "ii A new technology threatens an old industry", "iii A practical solution for soldiers", "iv The rising price of gold watches", "v The wristwatch in the age of the phone", "vi A famous pilot starts a trend", "vii Why pocket watches were less accurate", "viii Solving the technical problems"]),
 group("g6", "short_answer", "Answer the questions below. Choose NO MORE THAN THREE WORDS AND/OR A NUMBER from the text for each answer.", [
  q(33, "What were the cups made of in which officers placed their watches?", ["leather"], "Paragraph B: 'home-made leather cups'."),
  q(34, "In what year did Cartier make a watch for Santos-Dumont?", ["1904"], "Paragraph C: 'In 1904, Cartier made him a flat, square watch.'"),
  q(35, "What substance made watches visible in the dark?", ["radium"], "Paragraph D: 'a substance containing radium, so that they glowed in the dark'."),
  q(36, "What was the name of the waterproof case introduced in 1926?", ["the Oyster", "Oyster"], "Paragraph E: 'a waterproof case called the Oyster'."),
  q(37, "What did Mercedes Gleitze try to swim across?", ["the English Channel", "English Channel"], "Paragraph E: 'an attempt to swim the English Channel'.")]),
 group("g7", "multiple_choice", "Choose the correct letter, A, B, C or D.", [
  q(38, "In the nineteenth century, many people thought that wristwatches", "C", "Paragraph A: 'regarded as a kind of bracelet for ladies' and 'a poor timekeeper'.", ["A were too expensive for women.", "B were suitable only for soldiers.", "C did not keep time very well.", "D would soon replace pocket watches."]),
  q(39, "What does the writer say about the first quartz wristwatch?", "A", "Paragraph F: it 'was far more accurate than any mechanical watch'.", ["A It was extremely accurate.", "B It was cheap from the beginning.", "C It was designed in Switzerland.", "D It was sold mainly to pilots."]),
  q(40, "How did the Swiss watch industry recover?", "D", "Paragraph F: partly through the cheap Swatch and partly by selling mechanical watches as works of art.", ["A by copying Japanese watches", "B by moving its factories abroad", "C by producing only expensive watches", "D by selling very different kinds of watch"])]),
]},
]}

GENERAL_2 = {
"key": "reading-general-2", "title": "General Training Reading Test 2", "ielts_type": "general",
"description": "Rented rooms and train travel, advice for office staff, and the story of the allotment.",
"sections": [
{"title": "Rooms and railways", "subtitle": "Two everyday texts",
"paragraphs": [
 para("", "Rooms to let. All prices are per month. Contact the owner directly.", "Accommodation noticeboard"),
 para("A", "Sunny room in a quiet house, ten minutes' walk from the hospital. The owner works nights, so it would suit someone who does not play music during the day. Bills included. £420.", "Alma Road"),
 para("B", "Large room for a couple or two friends in a shared flat above a bakery. Shops and buses on the doorstep. Be prepared for early mornings, as the ovens are switched on at four! £560.", "Market Street"),
 para("C", "Furnished room with its own bathroom, available from June to September only, while our son is travelling. Use of the garden and a parking space. £480.", "Beech Avenue"),
 para("D", "Small room in a friendly house with three students. You will take a turn at cooking for everyone once a week. No smokers. We have two cats. £340.", "Station Parade"),
 para("E", "Room in a family home in exchange for lower rent. In return, you would collect our two children from school on three afternoons a week. References are essential. £200.", "Hill Crescent"),
 para("F", "Newly painted studio flat with a separate entrance and its own small kitchen. One year's contract and a deposit of two months' rent are required. Electricity is paid separately. £650.", "Dock Lane"),
 para("", "Tickets bought in advance are cheaper, but they are valid only on the train shown on the ticket. If you miss that train because of a delay to an earlier one on the same journey, you may take the next service at no extra cost. Ask a member of staff to stamp your ticket. Flexible tickets can be used on any train on the day of travel, although they do not guarantee a seat. Seats can be reserved for £2 until one hour before departure.", "Travelling with Coastline Trains: tickets"),
 para("", "If your train arrives between 30 and 59 minutes late, you can claim back half the price of your ticket. If the delay is an hour or more, you will receive the full amount. Claims must be made within 28 days, either on our website or by using the form that is available at stations. You will need to send us your ticket or a photograph of it. Bicycles travel free, but as there is room for only four on each train, a place must be booked. Folding bicycles can be brought on board without a booking. Hot drinks and snacks are sold on all services except those that leave after 9 p.m.", "Delays, bicycles and refreshments"),
],
"groups": [
 group("g1", "matching_information", "Look at the six advertisements, A-F. For which room are the following statements true? You may use any letter more than once.", [
  q(1, "The room is available for only part of the year.", "C", "C: 'available from June to September only'."),
  q(2, "The rent is low because the tenant helps the family.", "E", "E: lower rent in exchange for collecting the children from school."),
  q(3, "The tenant will have to prepare meals for other people.", "D", "D: 'You will take a turn at cooking for everyone once a week.'"),
  q(4, "There may be noise very early in the day.", "B", "B: 'the ovens are switched on at four'."),
  q(5, "The tenant needs to be quiet in the daytime.", "A", "A: the owner works nights and wants someone 'who does not play music during the day'."),
  q(6, "The tenant must pay for electricity in addition to the rent.", "F", "F: 'Electricity is paid separately.'"),
  q(7, "The tenant can keep a car there.", "C", "C: 'Use of the garden and a parking space.'")],
  options=["A", "B", "C", "D", "E", "F"]),
 group("g2", "true_false_not_given", TFNG, [
  q(8, "Advance tickets can normally be used on any train on the day of travel.", "FALSE", "They 'are valid only on the train shown on the ticket'."),
  q(9, "Passengers with flexible tickets are certain to get a seat.", "FALSE", "Flexible tickets 'do not guarantee a seat'."),
  q(10, "Passengers can reserve a seat on the day they travel.", "TRUE", "'Seats can be reserved for £2 until one hour before departure.'"),
  q(11, "If a train is 45 minutes late, passengers can get 50 per cent of their money back.", "TRUE", "Between 30 and 59 minutes late, 'you can claim back half the price of your ticket'."),
  q(12, "Claims for delays are usually paid within 28 days.", "NOT GIVEN", "Claims must be made within 28 days, but the text does not say how quickly they are paid."),
  q(13, "All bicycles must be booked in advance.", "FALSE", "'Folding bicycles can be brought on board without a booking.'"),
  q(14, "Passengers can buy coffee on a train that leaves at 10 p.m.", "FALSE", "Drinks are sold on all services 'except those that leave after 9 p.m.'")]),
]},
{"title": "Advice for office staff", "subtitle": "Two texts from a staff handbook",
"paragraphs": [
 para("", "Most of our staff spend the greater part of the day at a computer. The following advice will help you to avoid pain and tired eyes.", "Working safely at a screen"),
 para("", "Adjust your chair so that your feet are flat on the floor and your lower back is supported. If your feet do not reach the floor, ask for a footrest. The top of the screen should be level with your eyes and about an arm's length away. Those who use a laptop for more than an hour a day should connect it to a separate keyboard. Place the screen at a right angle to the window to prevent reflections.", "Setting up your desk"),
 para("", "Short, frequent breaks are better than a long one. We recommend five minutes away from the screen every hour. This does not have to be a rest: making a phone call or fetching something from the printer will do just as well. To relax your eyes, look at a distant object from time to time and remember to blink.", "Taking breaks"),
 para("", "Regular users of screens are entitled to a free eye test every two years. If the test shows that you need special glasses for your work, the company will contribute up to £60 to the cost. Report any pain in your wrists, neck or back to your supervisor at once, even if it seems minor. The health adviser visits the office every Thursday, and no appointment is necessary.", "Eye tests and health problems"),
 para("", "The company has set aside money to help employees to develop their skills. Each member of staff may apply for up to £500 a year.", "The Learning Fund"),
 para("", "The fund can be used for courses, examinations and books that are connected with your present job or with a position that you might reasonably hope to hold in the company. It cannot be used for travel or for equipment such as computers. Courses may be taken online or in person. If a course takes place during working hours, you must obtain your manager's agreement before you enrol.", "What it covers"),
 para("", "Applications are considered four times a year, in January, April, July and October. Send in the application form, together with a description of the course, by the first day of the month in question. You will normally hear from us within three weeks. You pay for the course yourself, and the money is refunded when you show us your certificate. Employees who cannot afford to do this may ask for the money in advance. Anyone who leaves the company within six months of completing a course will be asked to pay back half of the amount.", "How it works"),
],
"groups": [
 group("g3", "note_completion", "Complete the notes below. Choose NO MORE THAN TWO WORDS AND/OR A NUMBER from the text for each answer.", [
  q(15, "", ["footrest"], "'If your feet do not reach the floor, ask for a footrest.'"),
  q(16, "", ["eyes"], "'The top of the screen should be level with your eyes.'"),
  q(17, "", ["keyboard", "separate keyboard"], "Laptop users 'should connect it to a separate keyboard'."),
  q(18, "", ["reflections"], "'Place the screen at a right angle to the window to prevent reflections.'"),
  q(19, "", ["five", "5"], "'We recommend five minutes away from the screen every hour.'"),
  q(20, "", ["two", "2"], "'A free eye test every two years.'"),
  q(21, "", ["Thursday", "every Thursday"], "'The health adviser visits the office every Thursday, and no appointment is necessary.'")],
  layout={"title": "Using a computer safely", "lines": ["Short people may need a {15}", "The top of the screen should be at the same height as your {16}", "Regular laptop users need an extra {17}", "The position of the screen should prevent {18} from the window", "Leave the screen for {19} minutes every hour", "Free eye test every {20} years", "The health adviser can be seen on {21} without an appointment"]}),
 group("g4", "multiple_choice", "Choose the correct letter, A, B or C.", [
  q(22, "The Learning Fund can be used to pay for", "B", "It covers 'courses, examinations and books', but not travel or equipment.", ["A a new computer.", "B an examination.", "C train tickets to a course."]),
  q(23, "Employees need their manager's permission if", "A", "'If a course takes place during working hours, you must obtain your manager's agreement.'", ["A the course is held in working time.", "B the course costs more than £500.", "C the course is taken online."]),
  q(24, "When should an application be sent in for the April meeting?", "C", "'By the first day of the month in question', so by 1 April.", ["A in the last week of April", "B at any time in April", "C by 1 April"]),
  q(25, "In most cases, employees receive the money", "B", "'The money is refunded when you show us your certificate.'", ["A before the course begins.", "B after they have finished the course.", "C six months after the course."]),
  q(26, "Employees who leave soon after a course", "A", "They 'will be asked to pay back half of the amount'.", ["A must return some of the money.", "B must return all of the money.", "C can keep the money if they passed."])]),
]},
{"title": "A Little Piece of Land", "subtitle": "The British allotment and its unexpected return",
"paragraphs": [
 para("A", "From the window of a train arriving in almost any British town, you can see them: patches of ground divided into narrow strips, with rows of beans, a few flowers and a collection of sheds that seem to have been built from old doors. These are allotments, pieces of public land that are rented to local people so that they can grow their own food. A full plot measures about 250 square metres, roughly the size of a tennis court, although half plots are now more common. The rent is usually modest, but the waiting list may be several years long."),
 para("B", "The origins of the allotment lie in a loss. For centuries, villagers in England had the right to keep animals and gather firewood on common land. Between about 1750 and 1850, most of this land was divided up by law and passed into private ownership. Large farms became more productive, but many of the rural poor were left with nothing. Some landowners and clergymen began to offer them small plots, partly out of kindness, and partly because they believed that a man with a garden to dig would spend less time in the pub."),
 para("C", "As people moved to the industrial towns, the demand for land moved with them. Workers who lived in crowded streets without gardens wanted somewhere to grow vegetables, and to breathe. A law passed in 1908 placed a duty on local councils to provide allotments wherever there was a demand for them. That duty still exists today, although it does not say how quickly the council must act, which is one reason for the long waiting lists."),
 para("D", "Allotments reached the height of their importance in wartime. During the Second World War, ships that carried food to Britain were under constant attack, and the government launched a campaign with the slogan 'Dig for Victory'. Parks, school playing fields and even the dry moat of the Tower of London were planted with vegetables. The number of allotments rose to about 1.4 million, and it has been estimated that these, together with private gardens, produced more than a million tons of food a year."),
 para("E", "When peace returned and food became plentiful, interest faded. Digging potatoes reminded people of hard times, supermarkets offered peas at all seasons, and councils were glad to sell the land for housing. By the 1970s, fewer than half a million plots remained, and many of those were covered in weeds. The typical allotment holder was thought of as an elderly man in a cap, and few people expected the tradition to outlive him."),
 para("F", "They were wrong. In the past thirty years, the allotment has been discovered by a new generation. Families with young children, office workers and people who have come to Britain from all over the world now dig side by side, and it is not unusual to find Turkish peppers growing next to Yorkshire rhubarb. Their reasons vary. Some want food that has not been treated with chemicals, some are trying to save money, and many say that what they value most is the company. Doctors have taken an interest as well. A Dutch study found that older people with an allotment were healthier and more active than their neighbours who did not have one."),
 para("G", "Whether there will be enough land is another matter. Plots close to a city centre are worth a fortune to builders, and councils are short of money. Some groups have found solutions of their own, planting vegetables on the roofs of car parks or in containers on empty building sites that can be moved when construction begins. These may not look much like the tidy strips beside the railway. But the men who were given a few square metres of a landowner's field two hundred years ago would no doubt have recognised the idea at once."),
],
"groups": [
 group("g5", "matching_information", "The text has seven paragraphs, A-G. Which paragraph contains the following information? Choose the correct letter, A-G.", [
  q(27, "a legal obligation that is still in force", "C", "Paragraph C: the duty of councils under the 1908 law 'still exists today'."),
  q(28, "the physical size of an allotment", "A", "Paragraph A: 'about 250 square metres, roughly the size of a tennis court'."),
  q(29, "examples of unusual places used for growing food in wartime", "D", "Paragraph D: parks, playing fields and 'the dry moat of the Tower of London'."),
  q(30, "evidence that allotments are good for people's health", "F", "Paragraph F: the Dutch study of older people with allotments."),
  q(31, "a period when allotments were unpopular", "E", "Paragraph E: after the war 'interest faded'."),
  q(32, "new ways of dealing with a shortage of land", "G", "Paragraph G: roofs of car parks and movable containers.")],
  options=["A", "B", "C", "D", "E", "F", "G"]),
 group("g6", "sentence_completion", "Complete the sentences below. Choose NO MORE THAN THREE WORDS from the text for each answer.", [
  q(33, "In the past, villagers were allowed to collect {} on common land.", ["firewood"], "Paragraph B: 'the right to keep animals and gather firewood on common land'."),
  q(34, "Some landowners hoped that gardening would keep men away from the {}.", ["pub"], "Paragraph B: a man with a garden 'would spend less time in the pub'."),
  q(35, "During the war, allotments were promoted with the slogan {}.", ["Dig for Victory"], "Paragraph D: 'a campaign with the slogan Dig for Victory'."),
  q(36, "After the war, councils sold land that was needed for {}.", ["housing"], "Paragraph E: 'councils were glad to sell the land for housing'."),
  q(37, "Many of today's allotment holders say that the most important thing is the {}.", ["company"], "Paragraph F: 'what they value most is the company'.")]),
 group("g7", "multiple_choice", "Choose the correct letter, A, B, C or D.", [
  q(38, "Why did the first allotments appear?", "B", "Paragraph B: common land became private and 'many of the rural poor were left with nothing'.", ["A Farms were not producing enough food.", "B Poor villagers had lost the use of common land.", "C The government needed food for soldiers.", "D Factory workers asked for gardens."]),
  q(39, "What did most people in the 1970s expect?", "C", "Paragraph E: 'few people expected the tradition to outlive' the elderly allotment holders.", ["A The price of food would rise.", "B Young families would take over the plots.", "C Allotments would gradually disappear.", "D Councils would create new allotments."]),
  q(40, "What does the writer suggest at the end of the text?", "D", "Paragraph G: the men of two hundred years ago 'would no doubt have recognised the idea at once'.", ["A Modern projects are less useful than old allotments.", "B Builders should give land to gardeners.", "C Allotments belong only in the countryside.", "D New projects continue an old idea."])]),
]},
]}
